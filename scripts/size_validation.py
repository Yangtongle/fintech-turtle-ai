"""Retrospective evaluation of fixed, tiered and forecast sizing in a new set of ETFs."""

import argparse
import json
import math
from decimal import Decimal
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

import numpy as np
from threadpoolctl import threadpool_limits

from scripts.entry_study import replay, resize
from scripts.replication_panel import LATER, read_replication
from scripts.risk_audit import (
    INITIAL, FundPath, check_result, close_enough, groupby, portfolio, read_csv, require,
)
from scripts.risk_features import build_panel
from scripts.risk_models import SEED, boundaries, fit_models, write_rows
from scripts.risk_panel import DEVELOPMENT, digest, read_panel
from scripts.risk_replay import (
    entry_records, equity_matrix, performance, policy_decisions, reconcile_ledger, risk_budget, trade_ledger,
)
from scripts.risk_sizing import corrections
from scripts.risk_statistics import bootstrap, entry_stats, placebo
from scripts.size_panel import HISTORY, PLAN_SHA, load_funds


SIZE_NAMES = ("mid", "payoff", "range", "neutral")
POLICIES = ("full", "forest_gate", *SIZE_NAMES)


def matched_dollars(positions, returns):
    """Post-hoc exposure comparison using the same mean daily dollars invested."""
    target = min(positions["mid"], positions["payoff"])
    require(target > 0., "No positive common investment")
    scaled = {k: returns[k] * (target / positions[k]) for k in ("mid", "payoff")}
    return dict(mean_dollars=target, **scaled, diff_pp=scaled["payoff"] - scaled["mid"])


def closed_results(trades):
    """Measure final trade losses including both fees, not proxy exposure."""
    closed = [t for t in trades if t["exit_date"]]
    losses = [-10000 * t["net_usd"] / t["pre_equity"] for t in closed if t["net_usd"] < 0.]
    return dict(closed=len(closed), losses=len(losses), loss_gt_50bp=sum(v > 50. for v in losses),
                mean_loss_bp=mean(losses) if losses else None, worst_loss_bp=max(losses, default=None))


def tally_tiers(rows):
    acc = {}
    for name, level in (("high", .005), ("low", .0025)):
        tier = [r for r in rows if r["budget_payoff"] == level]
        realized = [float(r["pnl_mid"] / (2*r["atr"]*r["q_mid"])) for r in tier if r["exit_date"]]
        acc[name] = dict(buys=len(tier), closed=len(realized), wins=sum(v > 0. for v in realized),
                         mean_r=mean(realized) if realized else None)
    require(sum(t["buys"] for t in acc.values()) == len(rows), "Unknown budget tier")
    return acc


def scores(train, panel, symbols):
    """Fit once at each year end. The 2021 models also score two separate later windows."""
    calendar = panel["SPY"].dates
    dated, frozen, fits = {}, {}, []
    for year in range(2016, 2027):
        cutoff = boundaries(train["SPY"].dates, year, year)[0]
        begin, end = boundaries(calendar, year, 2026 if year == 2022 else year)
        expected_day = calendar[begin-1]
        require(expected_day == train["SPY"].dates[cutoff-1], "Different training calendar")
        models = fit_models(train, cutoff)
        scale = corrections(train, cutoff, models[0])["neutral"]
        median = models[1].medians["forest"]
        fits.append(dict(year=year, trained_to=expected_day, scale=scale, median_prediction=median,
                         daily_examples=models[0].n, closed_trades=models[1].n))
        selected = dict(range_model="blend", payoff_model="forest")
        subset = {s: panel[s].segment(begin, end) for s in symbols}
        _, _, predictions = policy_decisions(panel, subset, models, selected)
        for key, row in predictions.items():
            row.update(trained_to=expected_day, median_prediction=median, range_neutral=scale*row["range_blend"])
            row["budget_neutral"] = float(risk_budget(math.log(row["range_neutral"] / row["atr"])))
            require(expected_day < key[1] and row["budget_payoff"] == (.005 if row["predicted_r"] > median else .0025),
                    "Lookahead or tier mismatch")
            if year == 2022:
                frozen[key] = row
            if key[1][:4] == str(year):
                dated[key] = row
        print("Scored", year, "using data to", expected_day, flush=True)
    return dated, frozen, fits


def replay_policies(source, panel, symbols, begin, end, signals):
    inputs = {s: panel[s].segment(begin, end) for s in symbols}
    budgets = {name: {key: Decimal(str(r["budget_" + name])) for key, r in signals.items()}
               for name in SIZE_NAMES}
    gate = {key: bool(row["accept_forest_gate"]) for key, row in signals.items()}
    rule = replay(inputs)
    accounts = dict(full=rule, forest_gate=replay(inputs, gate))
    accounts.update({k: resize(inputs, rule, v) for k, v in budgets.items()})
    dates = panel["SPY"].dates[begin:end]
    by_fund = groupby(signals.values(), "symbol")
    checkers = [FundPath(s, source[s], dates[0], dates[-1], by_fund[s], None) for s in symbols]
    rows, trades, curves, funds, dollars, daily = {}, [], {}, [], {}, []
    for name, books in accounts.items():
        confirm, ledger = [], []
        for path, book in zip(checkers, books, strict=True):
            require(path.symbol == book.symbol, "Book order differs from input")
            subledger = list(trade_ledger(panel[book.symbol], book, begin))
            reconcile_ledger(book, subledger)
            other = path.execute(name)
            for actual, reference in zip(subledger, other[0], strict=True):
                check_result(actual, reference)
            np.testing.assert_allclose([float(v.equity) for v in book.valuations], other[1], atol=1e-7, rtol=0.)
            np.testing.assert_allclose([float(v.position_value) for v in book.valuations],
                                       other[2], atol=1e-7, rtol=0.)
            confirm.append(other)
            ledger.extend(dict(model=name, **row) for row in subledger)
            funds.append(dict(symbol=book.symbol, model=name, **performance([book])))
        trades.extend(ledger)
        basic, extra, equity, invested = portfolio(confirm)
        rows[name] = dict(model=name, **performance(books), **closed_results(ledger))
        check_result(rows[name], {**basic, **extra})
        dollars[name] = mean(invested)
        rows[name]["mean_dollars"] = dollars[name]
        curves[name] = equity_matrix(books)
        daily.extend(dict(date=d, model=name, equity=e, invested=i)
                     for d, e, i in zip(dates, equity, invested, strict=True))
    entries = entry_records(panel, trades, signals, end, SIZE_NAMES)
    return rows, trades, curves, funds, dollars, daily, entries


def compare(source, panel, symbols, predictions, first, last, output, root, *, prior=False):
    calendar = panel["SPY"].dates
    begin, end = boundaries(calendar, first, last)
    dates = calendar[begin:end]
    symbols = tuple(symbols)
    sigs = {key: row for key, row in predictions.items()
            if key[0] in symbols and dates[0] <= key[1] <= dates[-1]}
    rows, trades, curves, funds, dollars, daily, entries = replay_policies(
        source, panel, symbols, begin, end, sigs)
    if prior:
        reference = {r["model"]: r for r in read_csv(root / "sizing" / "metrics.csv")}
        reference.update({r["model"]: r for r in read_csv(root / "rolling" / "continuous" / "metrics.csv")})
        for model in POLICIES:
            check_result(rows[model], {k: float(v) for k, v in reference[model].items() if k != "model"})
        lookup = {(t["symbol"], t["signal_date"]): t for t in read_csv(root / "sizing" / "entries.csv")}
        require(len(lookup) == len(entries), "Different reference sample")
        for row in entries:
            other = lookup[row["symbol"], row["signal_date"]]
            for k in ("q_mid", "q_payoff", "q_range", "q_neutral", "predicted_r", "range_blend"):
                close_enough(row[k], other[k], k)
    net = {k: r["cumulative_return_pct"] for k, r in rows.items()}
    n = len(symbols)
    gains = {}
    for symbol, group in groupby(funds, "symbol").items():
        by_model = {r["model"]: r["cumulative_return_pct"] for r in group}
        gains[symbol] = by_model["payoff"] - by_model["mid"]
    diff = net["payoff"] - net["mid"]
    close_enough(diff, mean(gains.values()), "Fund averaging")
    leave = [(sum(gains.values())-v)/(n-1) for v in gains.values()]
    seed = SEED + first
    ci = bootstrap(entries, curves, dates, "blend", 20, seed, extra_sizes=("neutral",))
    shuffle = placebo(entries, "payoff", seed, rows["payoff"]["ending_equity"], n)
    details = dict(first=dates[0], last=dates[-1], funds=list(symbols), sessions=len(dates),
                   annual_refit=first == 2016, tier_gain_pp=diff,
                   tier_minus_full_pp=net["payoff"]-net["full"],
                   rule_gate_gain_pp=net["forest_gate"]-net["full"],
                   exposure_matched=matched_dollars(dollars, net),
                   mean_budget_gain_pp=net["payoff"] - shuffle["average_budget_pct"],
                   shuffled=shuffle, tier_stats=tally_tiers(entries), intervals=ci,
                   tier_share_changes=sum(r["q_mid"] != r["q_payoff"] for r in entries),
                   fund_gains_pp=gains, improved=sum(v > 0 for v in gains.values()),
                   leave_one_out_range_pp=[min(leave), max(leave)],
                   scores=entry_stats(entries, "blend", sizes=SIZE_NAMES))
    output.mkdir()
    write_rows(output / "metrics.csv", list(rows.values()))
    write_rows(output / "funds.csv", funds)
    write_rows(output / "daily.csv", daily)
    if not prior:
        for filename, data in (("signals", list(sigs.values())), ("entries", entries), ("trades", trades)):
            write_rows(output / (filename + ".csv"), data)
    (output / "diagnostics.json").write_text(json.dumps(details, indent=2, allow_nan=False) + "\n",
                                             encoding="utf-8", newline="\n")
    print(output.name, len(entries), "tier - midpoint (pp)", round(diff, 4),
          "CI", ci["payoff_minus_mid_pp"], flush=True)


def run(root, output):
    if output.exists():
        raise FileExistsError(output)
    new = load_funds()
    symbols = tuple(new)
    source = {**read_replication(), **new}
    panel = build_panel(source)
    train = build_panel(read_panel(DEVELOPMENT))
    dated, frozen, fits = scores(train, panel, LATER + symbols)
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "size-validation"
        stage.mkdir()
        write_rows(stage / "fits.csv", fits)
        compare(source, panel, LATER, dated, 2016, 2026, stage / "prior", root, prior=True)
        compare(source, panel, symbols, dated, 2016, 2026, stage / "continuous", root)
        compare(source, panel, symbols, frozen, 2022, 2025, stage / "fixed-2022", root)
        compare(source, panel, symbols, frozen, 2026, 2026, stage / "fixed-2026", root)
        checks = dict(plan_sha256=PLAN_SHA, price_manifest_sha256=digest(HISTORY / "manifest.json"),
                      development=DEVELOPMENT, previous=LATER, additional=symbols, fee_bp=10,
                      cash_per_fund=INITIAL, resamples=4000, block_length=20, shuffles=2000)
        (stage / "audit.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf8", newline="\n")
        stage.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("output"))
    parser.add_argument("--output", type=Path, required=True)
    opts = parser.parse_args()
    with threadpool_limits(limits=1):
        run(opts.root, opts.output)
