"""Independently reconstruct the 60 held-out funds, using only the standard library.

This audit takes the saved range and payoff predictions as inputs. It does not
import the training or trading code. Run from the project root with
python -m scripts.verify_outcomes [--root rerun].
"""

import argparse
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean

from scripts.risk_audit import (
    BASE, MARKET, FundPath, check_result, check_sha, close_enough,
    groupby, portfolio, read_csv, read_json, require,
)


SIZES = ("mid", "range", "neutral", "payoff")
POLICIES = ("full", "forest_gate", *SIZES)


def budgets(r, fits):
    """Use only the score, observed ATR and parameters fitted in prior years."""
    day = r["signal_date"]
    fit = fits[day[:4]]
    require(r["trained_to"] == fit["trained_to"] < day, "Training boundary")
    require(int(fit["trained_to"][:4]) == int(day[:4]) - 1, "Expected annual refit")
    ratio = float(r["range_blend"]) / float(r["atr"])
    require(math.isfinite(ratio) and ratio > 0, "Invalid forecast")

    def limit(value):
        return max(.0025, min(.005, value))

    return dict(budget_mid=.00375, budget_range=limit(.00375/ratio),
                budget_neutral=limit(.00375/(ratio*float(fit["scale"]))),
                budget_payoff=.005 if float(r["predicted_r"]) > float(fit["median_prediction"]) else .0025)


def original():
    rows = read_csv(BASE / "data/backtests/t13-sealed/first-run/decisions.csv")
    veto = [r for r in rows if float(r["p_positive"]) < .5]
    require(all(int(r["rule_shares_at_decision"]) > 0 for r in veto), "Unexpected actionable veto")
    require(all(r["rule_quantity"] == r["ai_quantity"] and r["rule_outcome"] == r["ai_outcome"]
                and r["rule_fill_date"] == r["ai_fill_date"] for r in rows), "Original orders differ")
    buys = sum(int(r["rule_buy_scheduled"]) for r in rows)
    print(f"T13: {len(rows)} breakouts, {len(veto)} low scores, {buys} buys, no changed orders")


def rebuild(root):
    params = root / "size-validation"
    series = read_json(params / "audit.json")
    fits = {row["year"]: row for row in read_csv(params / "fits.csv")}
    sample = {"replication": set(series["previous"]), "size-validation": set(series["additional"])}
    all_funds = set.union(*sample.values())
    require(len(all_funds) == 60 and not (all_funds & set(series["development"])), "Invalid split")
    signals = groupby(read_csv(root / "rolling/continuous/signals.csv") +
                      read_csv(params / "continuous/signals.csv"), "symbol")
    require(set(signals) == all_funds, "Missing or unexpected funds")
    for year_row in read_csv(root / "sizing/scales.csv"):
        close_enough(year_row["neutral"], fits[year_row["year"]]["scale"], "annual calibration")
    paths = {}
    for folder, symbols in sample.items():
        source = MARKET / folder
        manifest = read_json(source / "manifest.json")
        for symbol in sorted(symbols):
            path = source / f"{symbol}_2010_2026.csv"
            check_sha(path, manifest["funds"][symbol]["sha256"])
            for row in signals[symbol]:
                for k, v in budgets(row, fits).items():
                    if k in row:
                        close_enough(row[k], v, k)
                    row[k] = v
            paths[symbol] = FundPath(symbol, read_csv(path), "2016-01-04", "2026-11-30",
                                     signals[symbol], None)
    return paths


def audit_accounts(root, paths):
    saved = groupby(read_csv(root / "pooled/daily.csv"), "model")
    metrics = {r["model"]: r for r in read_csv(root / "pooled/metrics.csv")}
    require(set(saved) == set(metrics) == set(POLICIES), "Unexpected policies")
    dates = next(iter(paths.values())).dates
    require(all(p.dates == dates for p in paths.values()), "Inconsistent fund calendars")
    days = dates[dates.index("2016-01-04"):]
    ledgers = {}
    for name in POLICIES:
        books = [path.execute(name) for path in paths.values()]
        basic, extra, values, investments = portfolio(books)
        for day, eq, pos, row in zip(days, values, investments, saved[name], strict=True):
            check_result(row, dict(date=day, equity=eq, invested=pos))
        trades = [r for book in books for r in book[0]]
        ledgers[name] = {(t["symbol"], t["signal_date"]): t for t in trades}
        closed = [t for t in trades if t["exit_date"]]
        losses = [t for t in closed if t["net_usd"] < 0]
        beyond = sum(-t["net_usd"] > .005*t["pre_equity"] for t in losses)
        checks = dict(closed=len(closed), losses=len(losses), loss_gt_50bp=beyond, mean_dollars=mean(investments))
        for k, v in {**basic, **extra}.items():
            if k in metrics[name]:
                checks[k] = v
        check_result(metrics[name], checks)
        print(f"{name:12} buys {len(trades):4}   net {basic['cumulative_return_pct']:.3f}%"
              f"   drawdown {basic['max_drawdown_pct']:.3f}%   losses over 0.5% {beyond}")
    print(len(POLICIES)*len(days), "combined daily account values verified")
    return ledgers


def audit_forecasts(root, paths, ledgers):
    rows = read_csv(root / "sizing/entries.csv") + read_csv(root / "size-validation/continuous/entries.csv")
    index = {(s, p.dates[e.index]): e for s,p in paths.items() for e in p.events}
    seen, labels, exposure = set(), defaultdict(list), defaultdict(list)
    by_fund, by_year = defaultdict(list), defaultdict(list)
    changed = 0
    for row in rows:
        s, day = key = (row["symbol"], row["signal_date"])
        require(key not in seen, "Repeated order")
        seen.add(key)
        path, event = paths[s], index[key]
        bars = path.ranges[event.index+1:event.index+6]
        require(len(bars) == 5, "Immature label")
        future = mean(bars)
        close_enough(row["target_range"], future, "Forward range")
        losses = {}
        for field in ("atr", "range_blend"):
            estimate = float(event.signal[field])
            close_enough(row[field], estimate, field)
            losses[field] = abs(math.log(future/estimate))
            labels[field].append(losses[field])
        delta = losses["atr"] - losses["range_blend"]
        by_fund[s].append(delta)
        by_year[day[:4]].append(delta)
        for name in SIZES:
            trade = ledgers[name][key]
            check_result(row, {k: trade[k] for k in ("entry_date", "exit_date", "entry_price", "exit_type")})
            for prefix, field in (("q_", "quantity"), ("equity_", "pre_equity"), ("pnl_", "net_usd")):
                close_enough(row[prefix+name], trade[field], prefix+name)
            exposure[name].append(2*future*trade["quantity"]/(.00375*trade["pre_equity"]))
        changed += ledgers["mid"][key]["quantity"] != ledgers["neutral"][key]["quantity"]
    require(all(seen == set(ledgers[k]) for k in ("full", *SIZES)), "Entry set changed")
    info = read_json(root / "pooled/diagnostics.json")
    check_result(info, dict(improved_funds=sum(sum(x) > 0 for x in by_fund.values()),
                            improved_years=sum(sum(x) > 0 for x in by_year.values()), changed_neutral=changed))
    gain = 100*(1 - mean(labels["range_blend"])/mean(labels["atr"]))
    check_result(info["scores"], dict(buys=len(rows), matured=len(rows), error_reduction_pct=gain))
    for name, values in exposure.items():
        check_result(info["scores"]["tracking"][name],
                     dict(within_25=sum(.75 <= v <= 1.25 for v in values), above_125=sum(v > 1.25 for v in values),
                          mean_abs_deviation=mean(abs(v-1) for v in values)))
    print(f"PASS: {len(rows)} five-day targets, {gain:.2f}% lower error, {changed} recalibrated share counts")


def verify(root):
    original()
    paths = rebuild(root)
    ledgers = audit_accounts(root, paths)
    audit_forecasts(root, paths, ledgers)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=BASE / "output")
    verify(parser.parse_args().root)
