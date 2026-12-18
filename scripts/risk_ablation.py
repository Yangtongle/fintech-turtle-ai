"""Post hoc ablations with common warm-up and fixed probability and payoff thresholds."""

import argparse
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from scripts import run_t09_backtest as engine
from scripts.entry_study import ARCHIVE, SCORE_HASH, metrics, replay
from scripts.replication_panel import LATER, REPLICATION, read_replication
from scripts.risk_audit import check_result, read_csv
from scripts.risk_features import PAYOFF, WARMUP, build_panel, completed_trades
from scripts.risk_models import FOLDS, boundaries, forest, ridge, write_rows
from scripts.risk_panel import DEVELOPMENT, TRANSFER, read_panel


def training_rows(panel, symbols, end):
    result = []
    for symbol in symbols:
        asset = panel[symbol]
        bars, signals, lows = asset.segment(0, end)
        account = engine.turtle(symbol, bars, signals, prior_lows=lows)
        bought = {f.signal_date for f in account.fills if f.side == "buy"}
        realized = dict(completed_trades(asset, 0, end))
        matrix = asset.matrix(PAYOFF)
        for day in signals:
            i = asset.index[day]
            sign = None
            if i + 10 < end:
                cost = bars[i+1].open * (1 + engine.COST)
                sign = int(bars[i+10].close * (1 - engine.COST) > cost)
            result.append((i, matrix[i], day in bought, sign, realized.get(i)))
    return result


def fit_variants(panel, cutoff):
    for n, symbols in ((2, ("SPY", "GLD")), (12, DEVELOPMENT)):
        data = training_rows(panel, symbols, cutoff)
        for warm, width in ((20, 3), (WARMUP, 3), (WARMUP, len(PAYOFF))):
            for target, learner in (("all_10", "logit"), ("flat_10", "logit"), ("exit_sign", "logit"),
                                    ("exit_sign", "forest"), ("exit_payoff", "ridge"), ("exit_payoff", "forest")):
                if warm < WARMUP and target != "all_10":
                    continue
                x, y = [], []
                for i, row, flat, fixed, payoff in data:
                    if i < warm or (target != "all_10" and not flat):
                        continue
                    if target.endswith("_10"):
                        label = fixed
                    elif payoff is None:
                        label = None
                    else:
                        label = int(payoff > 0) if target == "exit_sign" else payoff
                    if label is not None:
                        x.append(row[:width])
                        y.append(label)
                if learner == "logit":
                    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
                elif learner == "ridge":
                    model = ridge(10 if width == 3 else 100)
                else:
                    model = forest()
                model.fit(np.asarray(x), np.asarray(y))
                config = dict(fit_funds=n, warmup=warm, features=width, target=target, learner=learner,
                              n_fit=len(y))
                yield config, model


def evaluate(location, panel, symbols, start, end, fitted):
    inputs = {s: panel[s].segment(start, end) for s in symbols}
    keys, rows = [], []
    for s, (_, signals, _) in inputs.items():
        x = panel[s].matrix(PAYOFF)
        for day in signals:
            keys.append((s, day))
            rows.append(x[panel[s].index[day]])
    matrix = np.array(rows)
    reference = {row["model"]: row for row in read_csv(location / "metrics.csv")}
    rules = float(reference["full"]["cumulative_return_pct"])
    outputs = []
    for spec, model in fitted:
        width = spec["features"]
        x = matrix[:, :width]
        pred = model.predict_proba(x)[:, 1] if spec["learner"] == "logit" else model.predict(x)
        accepted = pred > 0 if spec["target"] == "exit_payoff" else pred >= .5
        decisions = dict(zip(keys, accepted, strict=True))
        accounts = replay(inputs, decisions)
        result = metrics(accounts)
        if spec["warmup"] == 20 and spec["fit_funds"] == 2 and location.name == "original-2022":
            original = {(r["symbol"], r["signal_date"]): float(r["p_positive"])
                        for r in engine.frozen_rows(ARCHIVE / "scores.csv", SCORE_HASH)}
            np.testing.assert_allclose(pred, [original[k] for k in keys], rtol=0., atol=1e-8)
            check_result(reference["full"], result)
        if (spec["target"], spec["learner"], width, spec["fit_funds"]) == ("exit_payoff", "forest", 20, 12):
            check_result(reference["forest_gate"], result)
            scores = {(r["symbol"], r["signal_date"]): float(r["predicted_r"])
                      for r in read_csv(location / "signals.csv")}
            np.testing.assert_allclose(pred, [scores[k] for k in keys], atol=1e-12, rtol=0.)
        flat_vetoes = sum(shares == 0 and not scheduled for account in accounts
                          for shares, scheduled in account.entry_decisions.values())
        outputs.append(dict(window=location.name, **spec, signals=len(keys), rejected=int((~accepted).sum()),
                            flat_vetoes=flat_vetoes, **result, gain_pp=result["cumulative_return_pct"] - rules))
    return outputs


def run(root):
    panel = build_panel(read_panel(DEVELOPMENT + TRANSFER))
    output = []
    for first, last in (*FOLDS, (2022, 2025)):
        begin, end = boundaries(panel["SPY"].dates, first, last)
        fitted = list(fit_variants(panel, begin))
        groups = dict(development=DEVELOPMENT, transfer=TRANSFER)
        if first == 2022:
            groups["original"] = ("SPY", "GLD")
        for label, symbols in groups.items():
            folder = root / "panel" / f"{label}-{first}"
            output.extend(evaluate(folder, panel, symbols, begin, end, fitted))
        print(first, len(fitted), "comparators", flush=True)
    extra = read_replication()
    new = {s: [r for r in extra[s] if r["date"] < "2026-01-01"] for s in REPLICATION}
    new.update(read_panel(("SPY",)))
    folder = root / "replication"
    output.extend(evaluate(folder / "replication-2022", build_panel(new), REPLICATION, begin, end, fitted))
    later = build_panel(extra)
    output.extend(evaluate(folder / "later-2026", later, LATER, end, len(later["SPY"].dates), fitted))
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("output"))
    parser.add_argument("--save", type=Path, required=True)
    args = parser.parse_args()
    if args.save.exists():
        raise FileExistsError(args.save)
    with threadpool_limits(limits=1):
        results = run(args.root)
    args.save.parent.mkdir(exist_ok=True, parents=True)
    write_rows(args.save, results)
    print(len(results), "policy and window combinations checked")
