"""Attribute order-path changes, estimate cash-matched comparisons and rotate gate decisions."""

import argparse
import json
import random
from pathlib import Path
from statistics import mean, median, quantiles
from tempfile import TemporaryDirectory

from scripts.risk_audit import (
    BASE, INITIAL, close_enough, groupby, locations, read_csv, require, window_paths,
)
from scripts.risk_models import SEED, write_rows


def rotations(path):
    """Shift all signal labels, including a final score with no subsequent open."""
    decisions = [int(r["accept_forest_gate"]) for r in path.scores]
    shifts = []
    for k in range(len(decisions)):
        mask = decisions[k:] + decisions[:k]
        trades, _, _, end, _ = path.execute("forest_gate", rotated=mask, marks=False)
        shifts.append((len(trades), end))
    return shifts


def rotated_controls(paths, baseline, observed, seed, repeats=10000):
    all_shifts = [rotations(path) for path in paths]
    exact = [[pair for pair in shifts if pair[0] == shifts[0][0]] for shifts in all_shifts]
    initial = INITIAL * len(paths)
    close_enough(sum(s[0][1] for s in exact), observed, "rotation identity")
    support = {p.symbol: dict(shifts=len(a), same_count=len(b), distinct_same_count=len(set(b)))
               for p, a, b in zip(paths, all_shifts, exact, strict=True)}
    result = dict(support=support, samples=repeats)
    for label, outcomes in (("all_rotations", all_shifts), ("matched_count", exact)):
        rng = random.Random(seed)
        totals, counts = [], []
        for _ in range(repeats):
            selection = [rng.choice(items) for items in outcomes]
            totals.append(sum(p[1] for p in selection))
            counts.append(sum(p[0] for p in selection))
        increments = [100 * (total - baseline) / initial for total in totals]
        cutoffs = quantiles(increments, n=1000, method="inclusive")
        result[label] = dict(
            distinct_totals=len(set(totals)), median_buys=median(counts),
            median_gain_pp=median(increments), interval_pp=[cutoffs[24], cutoffs[974]],
            at_least_observed=sum(t >= observed - .000001 for t in totals),
            funds_with_variation=sum(len(set(x)) > 1 for x in outcomes),
        )
    return result


def capital_match(equity, position, initial, desired):
    """Combine a fixed share of the reference account with uninvested cash ex post."""
    def mixed(weight):
        return [initial + weight * (v - initial) for v in equity]

    def exposure(weight):
        return 100 * sum(weight * p / v for p, v in zip(position, mixed(weight), strict=True)) / len(equity)

    if exposure(1) + 1e-9 < desired:
        return None
    left, right = 0., 1.
    for _ in range(50):
        mid = .5 * (left + right)
        if exposure(mid) < desired:
            left = mid
        else:
            right = mid
    close_enough(exposure(right), desired, "matched capital")
    series = mixed(right)
    peak, dd = initial, 0.
    for value in series:
        peak = max(value, peak)
        dd = max(dd, 1 - value / peak)
    return dict(invested_weight=right, mean_capital_pct=exposure(right),
                cumulative_return_pct=100 * (series[-1] / initial - 1), max_drawdown_pct=100 * dd)


def benchmark(paths, daily, target):
    initial = INITIAL * len(paths)
    eq = [float(d["equity"]) for d in daily["full"]]
    pos = [float(d["invested"]) for d in daily["full"]]
    balances, cash = [], 0.
    for path in paths:
        q = int(INITIAL / (1.001 * path.first_open))
        cash += INITIAL - q * path.first_open * 1.001
        balances.append([q * price for price in path.close[path.begin:]])
    value = [sum(day) for day in zip(*balances, strict=True)]
    hold = [cash + val for val in value]
    return dict(rule_cash=capital_match(eq, pos, initial, target),
                passive_cash=capital_match(hold, value, initial, target),
                passive_return_pct=100 * (hold[-1] / initial - 1))


def calendar_returns(daily, initial):
    eq = {model: {row["date"][:4]: float(row["equity"]) for row in daily[model]}
          for model in ("full", "forest_gate")}
    result = {}
    start_a = start_b = initial
    for year, a in eq["full"].items():
        b = eq["forest_gate"][year]
        result[year] = dict(rule_pct=100 * (a / start_a - 1), forest_pct=100 * (b / start_b - 1),
                            gain_contribution_pp=100 * ((b - start_b) - (a - start_a)) / initial)
        start_a, start_b = a, b
    return result


def is_invested(day, trades):
    return any(t["entry_date"] <= day and (not t["exit_date"] or day < t["exit_date"]) for t in trades)


def attribution(path):
    rule = path.execute("full", marks=False)[0]
    forest = path.execute("forest_gate", marks=False)[0]
    by_rule = {t["signal_date"]: t for t in rule}
    by_forest = {t["signal_date"]: t for t in forest}
    decisions, orders = [], []
    for row in path.scores:
        day = row["signal_date"]
        held = is_invested(day, forest)
        passed = int(row["accept_forest_gate"])
        a, b = by_rule.get(day), by_forest.get(day)
        status = ("both" if a else "forest_only") if b else ("rule_only" if a else "neither")
        decisions.append(dict(symbol=path.symbol, signal_date=day, score_r=row["predicted_r"],
                              accepted=passed, rule_invested=int(is_invested(day, rule)), forest_invested=int(held),
                              forest_veto_while_flat=int(not held and not passed), order=status))
        if not (a or b):
            continue
        require(bool(b) == (not held and bool(passed)), "order disagrees with held state")
        if a and b:
            require(a["exit_date"] == b["exit_date"], "common dates with different exits")
        pa = a["net_usd"] if a else 0.
        pb = b["net_usd"] if b else 0.
        trade = a or b
        orders.append(dict(symbol=path.symbol, signal_date=day, entry_date=trade["entry_date"],
                           exit_date=trade["exit_date"], exit_type=trade["exit_type"],
                           predicted_r=row["predicted_r"], accepted=passed, order=status,
                           rule_net_usd=pa, forest_net_usd=pb, change_usd=pb-pa))
    return decisions, orders


def analyze(root, location, output):
    paths = window_paths(root, location)
    initial = INITIAL * len(paths)
    decisions, orders = [], []
    for path in paths:
        scores, fills = attribution(path)
        decisions.extend(scores)
        orders.extend(fills)
    metrics = {r["model"]: r for r in read_csv(location / "metrics.csv")}
    daily = groupby(read_csv(location / "daily.csv"), "model")
    a, b = metrics["full"], metrics["forest_gate"]
    saved = float(a["total_fees"]) - float(b["total_fees"])
    change = float(b["ending_equity"]) - float(a["ending_equity"])
    close_enough(sum(r["change_usd"] for r in orders), change, "attribution")
    by_order = groupby(orders, "order")
    attribution_rows = {}
    for label, fills in by_order.items():
        delta = sum(r["change_usd"] for r in fills)
        attribution_rows[label] = dict(count=len(fills), net_change_usd=delta, net_change_pp=100 * delta/initial,
                                       rule_net_usd=sum(r["rule_net_usd"] for r in fills),
                                       forest_net_usd=sum(r["forest_net_usd"] for r in fills))
    by_symbol = groupby(orders, "symbol")
    leave_one = []
    gains = []
    for path in paths:
        diff = sum(row["change_usd"] for row in by_symbol[path.symbol])
        gains.append(diff)
        leave_one.append(dict(symbol=path.symbol, gain_pp=100 * diff/INITIAL,
                              excluding_this_fund_pp=100 * (change-diff)/(initial-INITIAL)))
    result = dict(
        gain_pp=100 * change/initial, fee_savings_usd=saved, gross_change_usd=change-saved,
        positive_funds=sum(x > 1e-8 for x in gains), unchanged_funds=sum(abs(x) <= 1e-8 for x in gains),
        total_funds=len(paths), leave_one_out_pp=[min(r["excluding_this_fund_pp"] for r in leave_one),
                                                  max(r["excluding_this_fund_pp"] for r in leave_one)],
        decisions=dict(total=len(decisions), raw_rejections=sum(1-r["accepted"] for r in decisions),
                       vetoes_flat=sum(r["forest_veto_while_flat"] for r in decisions),
                       rejected_rule_buys=sum(not r["accepted"] for r in by_order["rule_only"])),
        contributions=attribution_rows, years=calendar_returns(daily, initial),
        benchmarks=benchmark(paths, daily, float(b["average_capital_use_pct"])),
        controls=rotated_controls(paths, float(a["ending_equity"]), float(b["ending_equity"]),
                                  SEED + int(location.name[-4:])),
    )
    folder = output / location.name
    folder.mkdir()
    for filename, rows in (("decisions", decisions), ("attribution", orders), ("sensitivity", leave_one)):
        write_rows(folder / (filename + ".csv"), rows)
    (folder / "controls.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                                          encoding="utf-8", newline="\n")
    matched = result["controls"]["matched_count"]
    print(location.name, round(result["gain_pp"], 3), "pp,", matched["at_least_observed"],
          "of", result["controls"]["samples"], "count-matched draws at least as high", flush=True)


def run_to(root, output):
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "controls"
        stage.mkdir()
        for location in locations(root):
            analyze(root, location, stage)
        stage.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=BASE / "output")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run_to(args.root, args.output)
