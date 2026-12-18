"""Choose pooled range and payoff models using the development funds only."""

import argparse
import csv
import json
from bisect import bisect_left
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from scripts.risk_features import (
    HAR, HORIZON, ORIGINAL, PAYOFF, RANGE, build_panel, completed_trades,
    payoff_training, range_training,
)
from scripts.risk_panel import DEVELOPMENT, PANEL, digest, read_panel
from scripts.run_t09_backtest import turtle


SEED = 20261218
FOLDS = ((2016, 2018), (2019, 2021))
RANGE_MODELS = ("har", "ridge", "boost", "blend")
PAYOFF_MODELS = ("original3", "ridge", "forest", "blend")


def boundaries(dates, first, last):
    return bisect_left(dates, f"{first}-01-01"), bisect_left(dates, f"{last+1}-01-01")


def ridge(penalty):
    return make_pipeline(StandardScaler(), Ridge(alpha=penalty))


def forest():
    return RandomForestRegressor(
        n_estimators=300, max_depth=4, min_samples_leaf=25, max_features=0.7,
        random_state=SEED, n_jobs=1,
    )


def columns(all_names, selected):
    return [all_names.index(k) for k in selected]


class RangeForecaster:
    """Predict log(mean next-five-session true range / today's ATR)."""

    def __init__(self, x, y):
        self.n = len(y)
        self.har_cols = columns(RANGE, HAR)
        self.har = ridge(0.01).fit(x[:, self.har_cols], y)
        self.ridge = ridge(100).fit(x, y)
        self.boost = HistGradientBoostingRegressor(
            max_iter=110, learning_rate=0.06, max_leaf_nodes=9, min_samples_leaf=150,
            l2_regularization=10, early_stopping=False, random_state=SEED,
        ).fit(x, y)
        self.constant = float(np.median(y))

    def predict(self, x):
        linear = self.ridge.predict(x)
        boost = self.boost.predict(x)
        return {
            "atr": np.zeros(len(x)),
            "recent5": x[:, RANGE.index("range5")],
            "constant": np.full(len(x), self.constant),
            "har": self.har.predict(x[:, self.har_cols]),
            "ridge": linear, "boost": boost, "blend": (linear + boost) / 2,
        }


class PayoffForecaster:
    """Predict the actual rule payoff in units of initial stop risk."""

    def __init__(self, x, y):
        self.n = len(y)
        self.three = columns(PAYOFF, ORIGINAL)
        self.basic = ridge(10).fit(x[:, self.three], y)
        self.rich = ridge(100).fit(x, y)
        self.forest = forest().fit(x, y)
        self.medians = {name: float(np.median(p)) for name, p in self.predict(x).items()}

    def predict(self, x):
        linear = self.rich.predict(x)
        forest = self.forest.predict(x)
        return {
            "original3": self.basic.predict(x[:, self.three]),
            "ridge": linear, "forest": forest, "blend": (linear + forest) / 2,
            "low_fee": -x[:, PAYOFF.index("fee_r")],
        }


def fit_models(panel, begin):
    return (RangeForecaster(*range_training(panel, DEVELOPMENT, begin)),
            PayoffForecaster(*payoff_training(panel, DEVELOPMENT, begin)))


def entries(asset, begin, end):
    bars, signals, prior = asset.segment(begin, end)
    account = turtle(asset.symbol, bars, signals, prior_lows=prior)
    return [asset.index[f.signal_date] for f in account.fills if f.side == "buy"]


def predict_events(asset, indices, fields, model):
    matrix = asset.matrix(fields)[indices]
    if not np.isfinite(matrix).all():
        raise ValueError(f"{asset.symbol}: incomplete signal-day features")
    predictions = model.predict(matrix)
    return {i: {name: float(scores[j]) for name, scores in predictions.items()}
            for j, i in enumerate(indices)}


def development_fold(panel, first, last):
    begin, end = boundaries(panel["SPY"].dates, first, last)
    range_model, payoff_model = fit_models(panel, begin)
    rows = []
    for symbol in DEVELOPMENT:
        asset = panel[symbol]
        points = entries(asset, begin, end)
        ranges = predict_events(asset, points, RANGE, range_model)
        payoffs = predict_events(asset, points, PAYOFF, payoff_model)
        realized = dict(completed_trades(asset, begin, end))
        for i in points:
            future = None
            if i + HORIZON < end:
                future = float(np.log(asset.target[i] / asset.atr[i]))
            rows.append(dict(fold=first, symbol=symbol, date=asset.dates[i],
                             realized_range_log_ratio=future, realized_r=realized.get(i),
                             **{f"range_{k}": v for k, v in ranges[i].items()},
                             **{f"payoff_{k}": v for k, v in payoffs[i].items()}))
    return rows


def validation_stats(rows):
    matured = [r for r in rows if r["realized_range_log_ratio"] is not None]
    closed = [r for r in rows if r["realized_r"] is not None]
    errors = {}
    correlations = {}
    for name in rows[0]:
        if name.startswith("range_"):
            errors[name[6:]] = float(np.mean([abs(r["realized_range_log_ratio"] - r[name]) for r in matured]))
        if name.startswith("payoff_"):
            correlation = spearmanr([r["realized_r"] for r in closed], [r[name] for r in closed])
            correlations[name[7:]] = float(correlation.statistic)
    return dict(matured=len(matured), closed=len(closed), mean_abs_log_error=errors,
                payoff_rank_correlation=correlations)


def development_run():
    data = read_panel(DEVELOPMENT)
    panel = build_panel({s: [r for r in rows if r["date"] < "2022-01-01"] for s, rows in data.items()})
    records = []
    by_window = {}
    for first, last in FOLDS:
        fold = development_fold(panel, first, last)
        records.extend(fold)
        by_window[str(first)] = validation_stats(fold)
    stats = validation_stats(records)
    selected_range = min(RANGE_MODELS, key=stats["mean_abs_log_error"].get)
    selected_payoff = max(PAYOFF_MODELS, key=stats["payoff_rank_correlation"].get)
    selection = dict(development=list(DEVELOPMENT), final_development_session=panel["SPY"].dates[-1],
                     panel_manifest_sha256=digest(PANEL / "manifest.json"), range_model=selected_range,
                     payoff_model=selected_payoff, pooled=stats, windows=by_window)
    return selection, records


def write_rows(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        selection, records = development_run()
    args.output.mkdir(parents=True, exist_ok=False)
    write_rows(args.output / "development.csv", records)
    result = json.dumps(selection, indent=2, allow_nan=False)
    (args.output / "selection.json").write_text(result + "\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
