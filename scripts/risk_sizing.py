"""Measure how range information affects a continuous strategy with realistic integer share limits."""

import argparse
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from threadpoolctl import threadpool_limits

from scripts.entry_study import replay, resize
from scripts.replication_panel import LATER, read_replication
from scripts.risk_audit import (
    BASE, FundPath, check_result, close_enough, groupby, portfolio, read_csv, require,
)
from scripts.risk_features import HORIZON, RANGE, WARMUP, build_panel, range_training
from scripts.risk_models import SEED, boundaries, entries, fit_models, write_rows
from scripts.risk_panel import DEVELOPMENT, digest, read_panel
from scripts.risk_replay import (
    SIZING, entry_records, equity_matrix, performance, policy_decisions, risk_budget, trade_ledger,
)
from scripts.risk_statistics import bootstrap, entry_stats, placebo


SIZES = SIZING + ("smear", "neutral")


def budget_scale(ratios):
    """Match the in-sample mean planned stop budget to the midpoint after clipping."""
    low, high = 0., 10. / np.min(ratios)
    for _ in range(70):
        mid = .5 * (low + high)
        budget = np.clip(.00375 / (mid * ratios), .0025, .005)
        if budget.mean() > .00375:
            low = mid
        else:
            high = mid
    close_enough(np.clip(.00375 / (high*ratios), .0025, .005).mean(), .00375, "budget matching")
    return high


def corrections(train, cutoff, risk):
    x, y = range_training(train, DEVELOPMENT, cutoff)
    preds = risk.predict(x)["blend"]
    smear = float(np.exp(y - preds).mean())
    points = []
    for symbol in DEVELOPMENT:
        fund = train[symbol]
        ix = [i for i in entries(fund, 0, cutoff) if WARMUP <= i < cutoff - HORIZON]
        points.append(fund.matrix(RANGE)[ix])
    ratios = np.exp(risk.predict(np.vstack(points))["blend"])
    return dict(smear=smear, neutral=float(budget_scale(ratios)), eligible_fit=len(ratios))


def plans(train, panel, reference):
    all_budgets = {name: {} for name in SIZES}
    records, scales = {}, []
    for year in range(2016, 2027):
        begin, end = boundaries(panel["SPY"].dates, year, year)
        cutoff, _ = boundaries(train["SPY"].dates, year, year)
        models = fit_models(train, cutoff)
        factors = corrections(train, cutoff, models[0])
        scales.append(dict(year=year, trained_to=train["SPY"].dates[cutoff-1], **factors))
        inputs = {s: panel[s].segment(begin, end) for s in LATER}
        selection = dict(range_model="blend", payoff_model="forest")
        budgets, _, signals = policy_decisions(panel, inputs, models, selection)
        for name in SIZING:
            all_budgets[name].update(budgets[name])
        for key, row in signals.items():
            for col in ("range_blend", "atr", "predicted_r"):
                close_enough(row[col], reference[key][col], col)
            for name in ("smear", "neutral"):
                estimate = row["range_blend"] * factors[name]
                budget = risk_budget(math.log(estimate / row["atr"]))
                row["budget_" + name] = float(budget)
                row["range_" + name] = estimate
                all_budgets[name][key] = budget
        records.update(signals)
        print(year, len(signals), "forecasts verified", flush=True)
    require(set(reference) == set(records), "rolling signal set changed")
    return all_budgets, records, scales


def run(root, output):
    if output.exists():
        raise FileExistsError(output)
    history = root / "rolling" / "continuous"
    reference = {(r["symbol"], r["signal_date"]): r for r in read_csv(history / "signals.csv")}
    train = build_panel(read_panel(DEVELOPMENT))
    source = read_replication()
    panel = build_panel(source)
    begin, end = boundaries(panel["SPY"].dates, 2016, 2026)
    dates = panel["SPY"].dates[begin:end]
    budgets, signals, scales = plans(train, panel, reference)
    inputs = {s: panel[s].segment(begin, end) for s in LATER}
    full = replay(inputs)
    split = groupby(signals.values(), "symbol")
    checks = [FundPath(s, source[s], dates[0], dates[-1], split[s], None) for s in LATER]
    trades, summaries, curves = [], {}, {}
    for name in ("full",) + SIZES:
        accounts = full if name == "full" else resize(inputs, full, budgets[name])
        summaries[name] = performance(accounts)
        curves[name] = equity_matrix(accounts)
        independent = []
        for path, book in zip(checks, accounts, strict=True):
            ledger = list(trade_ledger(panel[book.symbol], book, begin))
            other = path.execute(name)
            for actual, expected in zip(ledger, other[0], strict=True):
                check_result(actual, expected)
            np.testing.assert_allclose([float(v.equity) for v in book.valuations], other[1], atol=1e-7, rtol=0.)
            independent.append(other)
            trades.extend(dict(model=name, **row) for row in ledger)
        basic, extra, _, _ = portfolio(independent)
        check_result(summaries[name], {**basic, **extra})
    baseline = next(r for r in read_csv(history / "metrics.csv") if r["model"] == "full")
    check_result(baseline, summaries["full"])
    records = entry_records(panel, trades, signals, end, SIZES)
    seed = SEED + 2016
    diagnostics = dict(
        plan_sha256=digest(BASE / "research" / "position_check.md"),
        scores=entry_stats(records, "blend", SIZES),
        years={k: entry_stats(v, "blend", SIZES) for k, v in groupby(
            (dict(r, year=r["signal_date"][:4]) for r in records), "year").items()},
        funds={k: entry_stats(v, "blend", SIZES) for k, v in groupby(records, "symbol").items()},
        intervals={str(w): bootstrap(records, curves, dates, "blend", w, seed, extra_sizes=("range","smear","neutral"))
                   for w in (5, 20, 60)},
        shuffled={name: placebo(records, name, seed, summaries[name]["ending_equity"], len(LATER), risk=True)
                  for name in ("range", "neutral", "smear", "payoff")},
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "sizing"
        stage.mkdir()
        write_rows(stage / "scales.csv", scales)
        write_rows(stage / "metrics.csv", [dict(model=k, **v) for k, v in summaries.items()])
        write_rows(stage / "entries.csv", records)
        values = {k: matrix.sum(axis=0) for k, matrix in curves.items()}
        write_rows(stage / "equity.csv", [dict(date=day, **{k: v[i] for k, v in values.items()})
                                          for i, day in enumerate(dates)])
        (stage / "diagnostics.json").write_text(json.dumps(diagnostics, indent=2, allow_nan=False) + "\n",
                                                encoding="utf-8", newline="\n")
        stage.rename(output)
    print(len(records), "purchases. All daily valuations checked", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("output"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        run(args.root, args.output)
