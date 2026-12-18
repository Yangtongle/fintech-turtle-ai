"""Interpret the locked range result with simple entry calibration and feature removal."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from threadpoolctl import threadpool_limits

from scripts.replication_panel import read_replication
from scripts.risk_audit import BASE, read_csv, require
from scripts.risk_features import HORIZON, RANGE, WARMUP, build_panel, range_training
from scripts.risk_models import SEED, RangeForecaster, boundaries, entries, write_rows
from scripts.risk_panel import DEVELOPMENT, FUNDS, TRANSFER, digest, read_panel
from scripts.risk_statistics import block_totals


FAMILIES = {
    "range": ("range1", "range3", "range5", "range10", "range22", "range63", "range126", "range252",
              "atr_pct", "std5", "std22", "std63"),
    "trend": ("move1", "move5", "move20", "move63", "dd22", "dd63", "dd252"),
    "shape": ("gap", "abs_gap5", "abs_gap22", "intraday", "close_location"),
    "market": ("market_move1", "market_move5", "market_range5", "market_atr_pct", "market_dd63"),
}
PANELS = ("panel/transfer-2022", "replication/replication-2022", "replication/later-2026", "sizing")


def samples(panel, end):
    x, y = range_training(panel, DEVELOPMENT, end)
    subset = []
    for j, s in enumerate(DEVELOPMENT):
        offset = j*(end - HORIZON - WARMUP) - WARMUP
        subset.extend(offset + i for i in entries(panel[s], 0, end) if WARMUP <= i < end-HORIZON)
    idx = np.asarray(subset, dtype=int)
    low = x[idx, RANGE.index("range5")] < 0
    medians = dict(overall=float(np.median(y[idx])), below=float(np.median(y[idx[low]])),
                   above=float(np.median(y[idx[~low]])), n=len(idx))
    return x, y, medians


def estimates(x, y, medians, query):
    small = query[:, RANGE.index("range5")] < 0
    result = {"atr": np.zeros(len(query)), "entry_median": np.full(len(query), medians["overall"]),
              "two_medians": np.where(small, medians["below"], medians["above"])}
    for name, remove in {"full": (), **{"drop_"+k: v for k, v in FAMILIES.items()}}.items():
        train, test = x.copy(), query.copy()
        ignore = [RANGE.index(field) for field in remove]
        train[:, ignore] = 0.
        test[:, ignore] = 0.
        forecaster = RangeForecaster(train, y)
        result[name] = forecaster.predict(test)["blend"]
    return result


def prediction_rows(root):
    names = [k for columns in FAMILIES.values() for k in columns]
    require(sorted(names) == sorted(RANGE), "Feature groups must partition the forecast inputs")
    old = build_panel(read_panel(FUNDS))
    fresh_rows = read_replication()
    current = build_panel(fresh_rows)
    # The 2022 replication used the first SPY vintage. Match precisely.
    replicate_rows = {s: [r for r in raw if r["date"] < "2026-01-01"]
                      for s, raw in fresh_rows.items() if s not in TRANSFER and s != "SPY"}
    replicate_rows.update(read_panel(("SPY",)))
    second = build_panel(replicate_rows)
    data = defaultdict(list)
    for location in PANELS:
        parent = root / location
        src = old if location == PANELS[0] else (second if location == PANELS[1] else current)
        for r in read_csv(parent / "entries.csv"):
            if not r["target_range"]:
                continue
            day, s = r["signal_date"], r["symbol"]
            fitted_for = int(day[:4]) if location == "sizing" else 2022
            fund = src[s]
            i = fund.index[day]
            lookup = dict(sample=parent.name, symbol=s, day=day, fit_year=fitted_for,
                          below=int(fund.features["range5"][i] < 0), target=float(r["target_range"]),
                          atr=fund.atr[i], reference=float(r["range_blend"]))
            data[fitted_for].append((lookup, [fund.features[k][i] for k in RANGE]))
    rows, training = [], []
    for year, batch in sorted(data.items()):
        end, _ = boundaries(old["SPY"].dates, year, year)
        x, y, med = samples(old, end)
        training.append(dict(year=year, through=old["SPY"].dates[end-1], **med))
        predictions = estimates(x, y, med, np.array([features for _, features in batch]))
        for i, (r, _) in enumerate(batch):
            y_true = np.log(r["target"] / r["atr"])
            np.testing.assert_allclose(r["atr"]*np.exp(predictions["full"][i]), r["reference"],
                                       rtol=1e-11, atol=1e-10)
            rows.append(dict(**r, **{"loss_"+name: abs(y_true-v[i]) for name, v in predictions.items()}))
        print(year, len(batch), "entry forecasts checked", flush=True)
    return rows, training, current["SPY"].dates


def summary(rows, dates):
    output, intervals = [], {}
    for folder in PANELS:
        sample = Path(folder).name
        population = [r for r in rows if r["sample"] == sample]
        start = 2016 if sample == "sizing" else int(sample[-4:])
        end = 2026 if sample in ("sizing", "later-2026") else 2025
        begin, stop = boundaries(dates, start, end)
        days = dates[begin:stop]
        positions = {d: i for i, d in enumerate(days)}
        for state in ("all", "below", "at_least"):
            data = [r for r in population if state == "all" or bool(r["below"]) == (state == "below")]
            losses = {k[5:]: np.array([r[k] for r in data]) for k in data[0] if k.startswith("loss_")}
            means = {k: float(v.mean()) for k, v in losses.items()}
            output.append(dict(sample=sample, recent5_vs_atr=state, n=len(data), **means,
                               gain_vs_atr_pct=100*(1-means["full"]/means["atr"]),
                               gain_vs_two_pct=100*(1-means["full"]/means["two_medians"])))
            if state != "all":
                continue
            day_index = [positions[r["day"]] for r in data]
            n = len(days)
            rng = np.random.default_rng(SEED+start)
            blocks = rng.integers(0, n, (4000, n//20))
            last = rng.integers(0, n, 4000)
            draws = {}
            for k, loss in losses.items():
                event = np.bincount(day_index, weights=loss, minlength=n)
                sums = block_totals(event, 20)[blocks].sum(axis=1)
                if n % 20:
                    sums += block_totals(event, n%20)[last]
                draws[k] = sums
            intervals[sample] = {k: np.quantile(100*(1-draws["full"]/vals), [.025, .975]).tolist()
                                 for k, vals in draws.items() if k != "full"}
    return output, intervals


def run(root, out):
    if out.exists():
        raise FileExistsError(out)
    records, training, calendar = prediction_rows(root)
    table, intervals = summary(records, calendar)
    out.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / "mechanism"
        stage.mkdir()
        for name, data in (("forecasts", records), ("summary", table), ("calibration", training)):
            write_rows(stage / (name+".csv"), data)
        result = dict(plan_sha256=digest(BASE / "research" / "forecast_diagnostics.md"),
                      groups=FAMILIES, relative_gain_intervals=intervals)
        (stage / "details.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                                            encoding="utf-8", newline="\n")
        stage.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("output"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        run(args.root, args.output)
