"""Verify frozen training costs and position sizes from the T09/T11 ledgers."""

import csv
import json
from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
from pathlib import Path


DATA = Path(__file__).resolve().parents[1] / "data"
SNAPSHOT = "t06-20261130"
START_CASH = Decimal("50000")
COST = Decimal("0.001")
RISK = Decimal("0.005")
STOP_ATR = Decimal("2")


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_account(strategy, symbol, bars, fills, valuations, atrs, *, period="training"):
    cash, shares, fees = START_CASH, 0, Decimal(0)
    fills_by_day = defaultdict(list)
    for fill in fills:
        fills_by_day[fill["fill_date"]].append(fill)

    previous_day = None
    for bar, valuation in zip(bars, valuations, strict=True):
        day = bar["date"]
        context = f"{strategy} {symbol} {day}"
        require(valuation["date"] == day, f"{context}: valuation date")
        for fill in fills_by_day.pop(day, []):
            price = Decimal(fill["fill_price"])
            quantity = int(fill["quantity"])
            gross = price * quantity
            fee = gross * COST
            require(quantity > 0 and fee == Decimal(fill["fee"]), f"{context}: fill cost")
            fees += fee
            if fill["side"] == "buy":
                require(shares == 0 and price == Decimal(bar["open"]), f"{context}: entry")
                limit = int(cash // (price * (1 + COST)))
                if strategy != "buy_hold":
                    require(fill["signal_date"] == previous_day, f"{context}: signal date")
                    limit = min(limit, int((cash * RISK) // (STOP_ATR * atrs[symbol, previous_day])))
                require(quantity == limit, f"{context}: entry size {quantity} != {limit}")
                cash -= gross + fee
                shares = quantity
            else:
                require(fill["side"] == "sell" and quantity == shares, f"{context}: exit size")
                cash += gross - fee
                shares = 0
        value = shares * Decimal(bar["close"])
        actual = tuple(Decimal(valuation[k]) for k in ("cash", "position_value", "equity"))
        require(cash >= 0 and actual == (cash, value, cash + value), f"{context}: valuation")
        previous_day = day
    require(not fills_by_day, f"{strategy} {symbol}: fills outside {period} calendar")
    return fees


def main():
    summary_path = DATA / "backtests/t11-training/summary.json"
    raw = summary_path.read_bytes()
    require(sha256(raw).hexdigest() == "146a9b8eb5892258dabd539d2df16391f3eaac2ee9eb06dcd829dd88fb192f00",
            "T11 summary differs from the signed baseline")
    summary = json.loads(raw)
    inputs = summary["inputs"]
    files = {DATA / "signals" / SNAPSHOT / "T07_candidates.csv": inputs["candidate_sha256"]}
    for symbol, digest in inputs["market_sha256"].items():
        files[DATA / "market" / SNAPSHOT / f"{symbol}_2010_2025.csv"] = digest
    for name in ("daily_valuation.csv", "trades.csv"):
        files[DATA / "backtests/t09-training" / name] = inputs["t09_baseline_sha256"][name]
        files[DATA / "backtests/t11-training" / name] = summary["outputs_sha256"][name]
    for path, digest in files.items():
        require(sha256(path.read_bytes()).hexdigest() == digest, f"{path.name}: snapshot mismatch")
    candidates = read_csv(DATA / "signals" / SNAPSHOT / "T07_candidates.csv")
    atrs = {(r["symbol"], r["signal_date"]): Decimal(r["atr_20"]) for r in candidates
            if r["signal_date"] < "2022-01-01"}
    for stage, strategies in (("t09-training", ("buy_hold", "turtle")),
                              ("t11-training", ("turtle_ai",))):
        directory = DATA / "backtests" / stage
        fills = read_csv(directory / "trades.csv")
        valuations = read_csv(directory / "daily_valuation.csv")
        for strategy in strategies:
            for symbol in ("SPY", "GLD"):
                market = DATA / "market" / SNAPSHOT / f"{symbol}_2010_2025.csv"
                bars = [r for r in read_csv(market) if "2010-01-01" <= r["date"] < "2022-01-01"]
                trades = [r for r in fills if (r["strategy"], r["symbol"]) == (strategy, symbol)]
                daily = [r for r in valuations if (r["strategy"], r["symbol"]) == (strategy, symbol)]
                require(len(bars) == 3021, f"{symbol}: training calendar")
                fees = verify_account(strategy, symbol, bars, trades, daily, atrs)
                print(f"{strategy} {symbol}: {len(trades)} fills, {len(daily)} days, fees {fees}")


if __name__ == "__main__":
    main()
