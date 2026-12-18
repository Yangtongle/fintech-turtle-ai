"""Independent, signal-by-signal reconstruction. Uses only the standard library.

The scored forecasts are inputs. This code never calls the forecasting or trading
engine. It prices each possible breakout separately before replaying a policy.
"""

import argparse
import csv
import hashlib
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, stdev


BASE = Path(__file__).resolve().parents[1]
MARKET = BASE / "data" / "market"
SIZING = ("mid", "short", "constant", "har", "range", "payoff", "mix", "cheap", "forecast_cheap")
GATES = ("forest_gate", "cost_gate", "forecast_gate")
POLICIES = ("full",) + SIZING + GATES
INITIAL = 50000.


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_sha(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Checksum mismatch for {path.name}")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def close_enough(actual, expected, item):
    if not math.isclose(float(actual), float(expected), rel_tol=2e-11, abs_tol=1e-8):
        raise ValueError(f"{item}: {actual} vs {expected}")


def groupby(rows, field):
    groups = defaultdict(list)
    for row in rows:
        groups[row[field]].append(row)
    return groups


@dataclass
class Opportunity:
    index: int
    end: int
    buy: float
    sell: float
    distance: float
    reason: str
    signal: dict


def price_signal(i, op, lo, cl, distance, score):
    buy = op[i + 1]
    stop = buy - distance
    for j in range(i + 1, len(cl)):
        if op[j] <= stop:
            return Opportunity(i, j, buy, op[j], distance, "gap_stop", score)
        if j > i + 1 and cl[j-1] < min(lo[j-11:j-1]):
            return Opportunity(i, j, buy, op[j], distance, "channel_exit", score)
        if lo[j] <= stop:
            return Opportunity(i, j, buy, stop, distance, "intraday_stop", score)
    return Opportunity(i, len(cl), buy, cl[-1], distance, "marked_open", score)


def confirm_scores(row, atr, prev_five, price, fit):
    for field in ("atr", "range_atr"):
        close_enough(row[field], atr, field)
    close_enough(row["range_recent5"], prev_five, "five-day range")
    close_enough(row["range_constant"], atr * math.exp(fit["constant_log_ratio"]), "constant")
    predicted = math.sqrt(float(row["range_ridge"]) * float(row["range_boost"]))
    close_enough(row["range_blend"], predicted, "forecast mixture")
    fee, est_fee = .001 * price / atr, .001 * price / predicted
    close_enough(row["fee_r"], fee, "ATR fee proxy")
    close_enough(row["forecast_fee_r"], est_fee, "forecast fee proxy")
    payoff = float(row["predicted_r"])
    choices = (payoff > 0, fee <= .1, est_fee <= .1)
    for name, take in zip(GATES, choices, strict=True):
        require(int(row["accept_" + name]) == take, name)
    medians = fit["median_payoff"]
    threshold = -medians["low_fee"]
    budgets = dict(mid=.00375, payoff=.005 if payoff > medians["forest"] else .0025,
                   cheap=.005 if fee < threshold else .0025, forecast_cheap=.005 if est_fee < threshold else .0025)
    for policy, field in (("short", "recent5"), ("constant", "constant"), ("har", "har"), ("range", "blend")):
        budgets[policy] = max(.0025, min(.005, .00375 * atr / float(row["range_" + field])))
    budgets["mix"] = (budgets["payoff"] + budgets["range"]) / 2
    for name, budget in budgets.items():
        close_enough(row["budget_" + name], budget, name)


class FundPath:
    def __init__(self, symbol, raw, start, last, decisions, fit):
        self.symbol = symbol
        bars = [r for r in raw if r["date"] <= last]
        self.dates = [r["date"] for r in bars]
        require(self.dates == sorted(set(self.dates)) and self.dates[-1] == last, "calendar")
        self.begin = self.dates.index(start)
        op, hi, lo, cl = ([float(r[k]) for r in bars] for k in ("open", "high", "low", "close"))
        self.first_open = op[self.begin]
        self.close = cl
        self.ranges = [0.]
        self.events = []
        self.scores = []
        table = {r["signal_date"]: r for r in decisions}
        require(len(table) == len(decisions), "duplicate signal")
        atr = 0.
        for i, row in enumerate(bars):
            require(row["symbol"] == symbol and 0 < lo[i] <= min(op[i], cl[i])
                    <= max(op[i], cl[i]) <= hi[i] and int(row["volume"]) > 0, "invalid bar")
            if i == 0:
                continue
            tr = max(hi[i] - lo[i], abs(hi[i] - cl[i - 1]), abs(lo[i] - cl[i - 1]))
            self.ranges.append(tr)
            if i < 20:
                continue
            atr = mean(self.ranges[1:21]) if i == 20 else atr + (tr - atr) / 20
            if i < self.begin or cl[i] <= max(hi[i-20:i]):
                continue
            score = table.pop(self.dates[i])
            if fit is not None:
                confirm_scores(score, atr, mean(self.ranges[i-4:i+1]), cl[i], fit)
            else:
                close_enough(score["atr"], atr, "rolling ATR")
                require(int(score["accept_forest_gate"]) == (float(score["predicted_r"]) > 0), "rolling veto")
            self.scores.append(score)
            if i + 1 < len(bars):
                self.events.append(price_signal(i, op, lo, cl, 2 * round(atr, 10), score))
        require(not table, "spurious breakouts")

    def execute(self, policy, bp=10, *, rotated=None, marks=True):
        cash, earliest, fees = INITIAL, self.begin, 0.
        rate = bp / 10000
        eq, invested, trades = [], [], []
        for k, signal in enumerate(self.events):
            i, j = signal.index, signal.end
            if i < earliest:
                continue
            if rotated is not None:
                if not rotated[k]:
                    continue
            elif policy in GATES and not int(signal.signal["accept_" + policy]):
                continue
            budget = float(signal.signal["budget_" + policy]) if policy in SIZING + ("neutral", "smear") else .005
            q = int(min(cash * budget / signal.distance, cash / (signal.buy * (1 + rate))))
            if not q:
                continue
            open_at_end = j == len(self.close)
            entry_fee = rate * signal.buy * q
            exit_fee = 0. if open_at_end else rate * signal.sell * q
            net = q * (signal.sell - signal.buy) - entry_fee - exit_fee
            if marks:
                idle = i + 1 - self.begin - len(eq)
                require(idle >= 0, "overlapping positions")
                eq.extend([cash] * idle)
                invested.extend([0.] * idle)
                uninvested = cash - signal.buy * q - entry_fee
                require(uninvested >= -1e-8, "negative cash")
                for price in self.close[i + 1:j]:
                    eq.append(uninvested + q * price)
                    invested.append(q * price)
            trades.append(dict(symbol=self.symbol, signal_date=self.dates[i], entry_date=self.dates[i+1],
                               entry_price=signal.buy, quantity=q, pre_equity=cash, entry_fee=entry_fee,
                               exit_date="" if open_at_end else self.dates[j], exit_price=signal.sell,
                               exit_fee=exit_fee, exit_type=signal.reason, net_usd=net))
            fees += entry_fee + exit_fee
            cash += net
            earliest = j
        if marks:
            remaining = len(self.close) - self.begin - len(eq)
            eq.extend([cash] * remaining)
            invested.extend([0.] * remaining)
            close_enough(eq[-1], cash, "final equity")
        return trades, eq, invested, cash, fees


def check_result(saved, computed):
    for key, expected in computed.items():
        if isinstance(expected, str):
            require(expected == saved[key], f"{key} differs for {saved}")
        else:
            close_enough(saved[key], expected, key)


def portfolio(books):
    curves = [b[1] for b in books]
    values = [sum(day) for day in zip(*curves, strict=True)]
    daily = list(zip(*(b[2] for b in books), strict=True))
    balances = [sum(day) for day in daily]
    trades = [t for b in books for t in b[0]]
    previous = peak = initial = INITIAL * len(books)
    dd, changes, use = 0., [], []
    for value, position in zip(values, balances, strict=True):
        peak = max(peak, value)
        dd = max(dd, 1 - value / peak)
        changes.append(value / previous - 1)
        use.append(position / value)
        previous = value
    summary = dict(ending_equity=values[-1], cumulative_return_pct=100 * (values[-1] / initial - 1),
                   max_drawdown_pct=100 * dd, average_capital_use_pct=100 * mean(use), buy_count=len(trades),
                   sell_count=sum(bool(r["exit_date"]) for r in trades), total_fees=sum(b[4] for b in books))
    extended = dict(volatility_ann_pct=100 * math.sqrt(252) * stdev(changes),
                    worst_day_pct=100 * min(changes),
                    worst_5pct_mean_pct=100 * mean(sorted(changes)[:math.ceil(len(changes) * .05)]),
                    max_concurrent=max(sum(v != 0 for v in day) for day in daily))
    return summary, extended, values, balances


def window_paths(root, location):
    audit = read_json(root / "panel" / "audit.json")
    name = location.name
    year = name[-4:]
    replication = location.parent.name == "replication"
    if replication:
        window = read_json(location.parent / "audit.json")["windows"][name]
    else:
        window = audit["windows"][year]
    fitting = audit["windows"]["2022" if replication else year]
    require(fitting["training_end"] < window["first"], "invalid fitting boundary")
    folder = MARKET / ("replication" if replication else "risk-panel")
    manifest = read_json(folder / "manifest.json")
    info = read_json(location.parent / "audit.json")
    check_sha(folder / "manifest.json", info["data_sha256"])
    decisions = groupby(read_csv(location / "signals.csv"), "symbol")
    if replication:
        symbols = window["symbols"]
    elif name.startswith("transfer"):
        symbols = [s for s in manifest["funds"] if s not in audit["method"]["development"]]
    elif name.startswith("original"):
        symbols = ["SPY", "GLD"]
    else:
        symbols = audit["method"]["development"]
    require(set(symbols) == set(decisions), "changed membership")
    result = []
    for symbol in symbols:
        entry = manifest["funds"][symbol]
        directory = MARKET / entry["source"] if symbol in ("SPY", "GLD") and not replication else folder
        source = directory / f"{symbol}_2010_{2026 if replication else 2025}.csv"
        check_sha(source, entry["sha256"])
        result.append(FundPath(symbol, read_csv(source), window["first"], window["last"], decisions[symbol], fitting))
    return result


def verify_labels(location, paths, ledgers):
    entries = read_csv(location / "entries.csv")
    index = {(p.symbol, p.dates[e.index]): (p, e) for p in paths for e in p.events}
    paid = {name: {(r["symbol"], r["signal_date"]): r for r in rows} for name, rows in ledgers.items()}
    require(len(entries) == len(paid["full"]), "wrong number of entries")
    err, dev = defaultdict(list), defaultdict(list)
    seen = set()
    for row in entries:
        key = (row["symbol"], row["signal_date"])
        require(key not in seen, "repeated entry")
        seen.add(key)
        path, signal = index[key]
        check_result(row, signal.signal)
        close_enough(paid["full"][key]["net_usd"], row["full_net_usd"], "base net")
        i = signal.index
        for name in SIZING:
            trade = paid[name][key]
            for col, raw in (("q_", "quantity"), ("equity_", "pre_equity"), ("pnl_", "net_usd")):
                close_enough(row[col + name], trade[raw], col + name)
        if i + 5 >= len(path.close):
            require(row["target_range"] == row["through_exit_range"] == "", "unmatured label")
            continue
        target = mean(path.ranges[i+1:i+6])
        held = mean(path.ranges[i+1:min(signal.end, i+5)+1])
        close_enough(target, row["target_range"], "future target")
        close_enough(held, row["through_exit_range"], "through exit")
        for field in ("atr", "blend"):
            err[field].append(abs(math.log(target / float(row["range_" + field]))))
        for name in ("mid", "range"):
            trade = paid[name][key]
            dev[name].append(abs(2 * target * trade["quantity"] / (.00375 * trade["pre_equity"]) - 1))
    scores = read_json(location / "diagnostics.json")["scores"]
    check_result(scores, dict(buys=len(entries), matured=len(err["atr"]),
                              error_reduction_pct=100 * (1 - mean(err["blend"]) / mean(err["atr"])),
                              tracking_reduction_pct=100 * (1 - mean(dev["range"]) / mean(dev["mid"]))))
    return len(err["atr"])


def verify_window(root, location):
    paths = window_paths(root, location)
    days = paths[0].dates[paths[0].begin:]
    main = {r["model"]: r for r in read_csv(location / "metrics.csv")}
    funds = {(r["model"], r["symbol"]): r for r in read_csv(location / "funds.csv")}
    trades = groupby(read_csv(location / "trades.csv"), "model")
    daily = groupby(read_csv(location / "daily.csv"), "model")
    costs = {(r["model"], int(r["fee_bp"])): r for r in read_csv(location / "costs.csv")}
    require(set(main) == set(POLICIES) and len(costs) == 4 * len(main), "missing policy")
    ledgers = {}
    for name in main:
        for bp in (0, 5, 10, 20):
            books = [p.execute(name, bp) for p in paths]
            cols, extra, values, balances = portfolio(books)
            check_result(costs[name, bp], cols)
            if bp != 10:
                continue
            check_result(main[name], {**cols, **extra})
            ledgers[name] = [r for book in books for r in book[0]]
            for saved, raw in zip(trades[name], ledgers[name], strict=True):
                check_result(saved, raw)
            for path, book in zip(paths, books, strict=True):
                check_result(funds[name, path.symbol], portfolio([book])[0])
            for saved, day, value, position in zip(daily[name], days, values, balances, strict=True):
                check_result(saved, dict(date=day, equity=value, invested=position))
    matured = verify_labels(location, paths, ledgers)
    return dict(policies=len(main), fee_scenarios=len(costs), funds=len(paths), sessions=len(days),
                breakout_signals=sum(len(p.scores) for p in paths), matured=matured,
                purchases=sum(len(book) for book in ledgers.values()),
                daily_portfolio_rows=sum(len(group) for group in daily.values()))


def locations(root):
    return [p for folder in ("panel", "replication") for p in sorted((root / folder).glob("*-*")) if p.is_dir()]


def verify(root):
    panel_audit = read_json(root / "panel" / "audit.json")
    second = read_json(root / "replication" / "audit.json")
    check_sha(BASE / "research" / "design.md", panel_audit["design_sha256"])
    check_sha(BASE / "research" / "replication.md", second["plan_sha256"])
    check_sha(BASE / "research" / "selection.json", second["selection_sha256"])
    original = read_csv(BASE / "research" / "development.csv")
    for a, b in zip(original, read_csv(root / "panel" / "validation.csv"), strict=True):
        for field, value in a.items():
            if field in ("date", "symbol", "fold") or not value:
                require(value == b[field], f"Changed development sample: {field}")
            else:
                close_enough(value, b[field], f"development {field}")
    results = {}
    for location in locations(root):
        results[location.name] = verify_window(root, location)
        print(location.name, "verified", flush=True)
    require(len(results) == 9, "expected nine windows")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=BASE / "output")
    parser.add_argument("--save", type=Path)
    options = parser.parse_args()
    result = verify(options.root)
    if options.save:
        options.save.parent.mkdir(parents=True, exist_ok=True)
        with options.save.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(result, indent=2) + "\n")
    print("PASS", sum(r["purchases"] for r in result.values()), "purchases and",
          sum(r["daily_portfolio_rows"] for r in result.values()), "portfolio days across policies")
