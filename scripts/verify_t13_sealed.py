"""Audit archived T13 execution, cash flows, candidate decisions and metrics."""

import argparse
import json
from collections import deque
from collections.abc import Sequence
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from scripts.export_t07_candidates import DATA
from scripts.label_t05_candidates import COST, TEST_START
from scripts.run_t13_sealed import METRIC_FIELDS, STRATEGIES
from scripts.t13_inputs import (
    FROZEN_BASELINE, INPUT_FILES, SESSION_COUNT, TEST_END, Row, in_sealed_period, load_inputs,
)
from scripts.verify_t12_accounts import RISK, START_CASH, STOP_ATR, read_csv, require, verify_account

THRESHOLD = Decimal("0.50")
TABLES = ("scores.csv", "decisions.csv", "trades.csv", "daily_valuation.csv", "metrics.csv")


def verify_execution(
    strategy: str, market: Sequence[Row], fills: Sequence[Row], daily: Sequence[Row],
    atrs: dict[str, Decimal], scores: dict[str, Row], decisions: dict[str, Row],
) -> None:
    bars = [row for row in market if in_sealed_period(row["date"])]
    if strategy == "buy_hold":
        first = next(row["date"] for row in bars if row["open"])
        order = [(row["signal_date"], row["fill_date"], row["side"], row["reason"]) for row in fills]
        require(order == [(first, first, "buy", "initial_allocation")], "buy_hold: initial allocation")
        return

    buys = {row["fill_date"]: row for row in fills if row["side"] == "buy"}
    sells = {row["fill_date"]: row for row in fills if row["side"] == "sell"}
    require(len(buys) + len(sells) == len(fills), "Duplicate fill for a side on the same day")
    lows = deque((Decimal(row["low"]) for row in market if row["date"] < TEST_START), maxlen=10)
    entry_signal = channel_signal = None
    stop = Decimal(0)
    expected_buy: tuple[str, int] | None = None
    group = "ai" if strategy == "turtle_ai" else "rule"
    for index, (bar, valuation) in enumerate(zip(bars, daily, strict=True)):
        day = bar["date"]
        context = f"{strategy} {valuation['symbol']} {day}"
        opening = Decimal(bar["open"]) if bar["open"] else None
        low, close = Decimal(bar["low"]), Decimal(bar["close"])
        buy, sell = buys.get(day), sells.get(day)
        actual_buy = (buy["signal_date"], int(buy["quantity"])) if buy else None
        require(actual_buy == expected_buy, f"{context}: next-open buy")
        if buy:
            require(buy["reason"] == "breakout", f"{context}: entry reason")
            entry_signal = buy["signal_date"]
            stop = Decimal(buy["fill_price"]) - STOP_ATR * atrs[entry_signal]

        expected_exit: tuple[str, str, Decimal] | None = None
        if entry_signal is not None:
            if opening is not None and opening <= stop:
                expected_exit = entry_signal, "gap_stop", opening
            elif opening is not None and channel_signal is not None:
                expected_exit = channel_signal, "channel_exit", opening
            elif low <= stop:
                require(opening is not None, f"{context}: unknown stop price with missing open")
                expected_exit = entry_signal, "intraday_stop", stop
        actual_exit = (sell["signal_date"], sell["reason"], Decimal(sell["fill_price"])) if sell else None
        require(actual_exit == expected_exit, f"{context}: exit date, reason or price")
        if sell:
            entry_signal = None
        channel_signal = day if entry_signal is not None and len(lows) == 10 and close < min(lows) else None
        lows.append(low)

        expected_buy = None
        if day not in atrs:
            continue
        shares = int(Decimal(valuation["position_value"]) / close)
        accepted = scores[day]["ai_accept"] == "1"
        scheduled = shares == 0 and (group == "rule" or accepted)
        tomorrow = bars[index + 1] if index + 1 < len(bars) else None
        fill_date, quantity = "", 0
        if shares:
            outcome = "already_held"
        elif not scheduled:
            outcome = "low_score"
        elif tomorrow is None:
            outcome = "end_of_period"
        elif not tomorrow["open"]:
            outcome = "missing_open"
        else:
            cash = Decimal(valuation["cash"])
            next_price = Decimal(tomorrow["open"])
            risk_size = cash * RISK // (STOP_ATR * atrs[day])
            cash_size = cash // (next_price * (1 + COST))
            quantity = int(min(risk_size, cash_size))
            outcome = "filled" if quantity else "zero_quantity"
            if quantity:
                expected_buy = day, quantity
                fill_date = tomorrow["date"]
        fields = ("shares_at_decision", "buy_scheduled", "fill_date", "quantity", "outcome")
        reported = tuple(decisions[day][f"{group}_{field}"] for field in fields)
        require(reported == (str(shares), str(int(scheduled)), fill_date, str(quantity), outcome),
                f"{context}: candidate decision")


def verify_metrics(valuations: Sequence[Row], fills: Sequence[Row], metrics: Sequence[Row]) -> None:
    require([row["strategy"] for row in metrics] == [*STRATEGIES, "ai_minus_turtle"], "Metric rows")
    start = START_CASH * 2
    for strategy, reported in zip(STRATEGIES, metrics):
        portfolios: dict[str, list[Decimal]] = {}
        for row in valuations:
            if row["strategy"] == strategy:
                equity, capital = portfolios.setdefault(row["date"], [Decimal(0), Decimal(0)])
                portfolios[row["date"]] = [equity + Decimal(row["equity"]), capital + Decimal(row["position_value"])]
        running_peak = start
        drawdowns, exposures = [], []
        for day in sorted(portfolios):
            equity, capital = portfolios[day]
            running_peak = max(running_peak, equity)
            drawdowns.append((running_peak - equity) / running_peak)
            exposures.append(capital / equity)
        ending = portfolios[max(portfolios)][0]
        transactions = [row for row in fills if row["strategy"] == strategy]
        expected = (ending, 100 * (ending / start - 1), 100 * max(drawdowns),
                    100 * sum(exposures) / len(exposures),
                    sum(row["side"] == "buy" for row in transactions),
                    sum(row["side"] == "sell" for row in transactions),
                    sum(Decimal(row["fee"]) for row in transactions))
        require(tuple(Decimal(reported[field]) for field in METRIC_FIELDS) == expected, f"{strategy}: metrics")
    rule, ai, difference = metrics[1:]
    for field in METRIC_FIELDS:
        require(Decimal(difference[field]) == Decimal(ai[field]) - Decimal(rule[field]), f"AI difference: {field}")


def verify_summary(summary: dict, decisions: Sequence[Row], fills: Sequence[Row], daily: Sequence[Row]) -> None:
    require(summary["frozen_baseline"] == FROZEN_BASELINE, "Summary: frozen baseline")
    require(summary["signal_date_range"] == [TEST_START, TEST_END], "Summary: date range")
    expected_hashes = {file.relative_to(DATA.parent).as_posix(): digest for file, digest in INPUT_FILES.items()}
    require(summary["inputs_sha256"] == expected_hashes, "Summary: input hashes")

    by_symbol: dict[str, dict[str, int]] = {}
    for symbol in sorted({row["symbol"] for row in decisions}):
        rows = [row for row in decisions if row["symbol"] == symbol]
        accepted = sum(row["ai_accept"] == "1" for row in rows)
        by_symbol[symbol] = {
            "candidates": len(rows), "accepted": accepted, "rejected": len(rows) - accepted,
            "rule_entries": sum(row["rule_outcome"] == "filled" for row in rows),
            "ai_entries": sum(row["ai_outcome"] == "filled" for row in rows),
            "ai_held_low_score": sum(row["ai_accept"] == "0" and row["ai_outcome"] == "already_held" for row in rows),
            "ai_flat_low_score": sum(row["ai_outcome"] == "low_score" for row in rows),
        }
    require(summary["by_symbol"] == by_symbol, "Summary: per-symbol counts")
    matching = {
        "candidates": len(decisions), "scores": len(decisions), "matched": len(decisions),
        "duplicate_candidates": 0, "duplicate_scores": 0, "missing": 0, "extra": 0,
        "invalid_probability": 0, "threshold_mismatch": 0,
        "accepted": sum(counts["accepted"] for counts in by_symbol.values()),
        "rejected": sum(counts["rejected"] for counts in by_symbol.values()),
    }
    require(summary["matching"] == matching, "Summary: matching counts")

    comparison = summary["comparison"]
    for label, table in (("trades_equal", fills), ("valuations_equal", daily)):
        rule = [{k: v for k, v in row.items() if k != "strategy"} for row in table if row["strategy"] == "turtle"]
        ai = [{k: v for k, v in row.items() if k != "strategy"} for row in table if row["strategy"] == "turtle_ai"]
        require(comparison[label] == (rule == ai), f"Summary: {label}")

    ordered = sorted(decisions, key=lambda row: (row["signal_date"], row["symbol"]))
    for label, fields in (
        ("first_entry_order_difference", ("buy_scheduled",)),
        ("first_entry_fill_difference", ("fill_date", "quantity")),
    ):
        first = next((row for row in ordered if any(row[f"rule_{field}"] != row[f"ai_{field}"]
                                                    for field in fields)), None)
        reported = comparison[label]
        if reported is not None:
            reported = {key: str(value) for key, value in reported.items()}
        if first is not None and reported is not None:
            reported["p_positive"] = format(Decimal(reported["p_positive"]), "f")
        require(reported == first, f"Summary: {label}")


def verify_results(output: Path) -> None:
    market, candidates = load_inputs()
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    hashes = {name: sha256((output / name).read_bytes()).hexdigest() for name in TABLES}
    require(hashes == summary["outputs_sha256"], "Output hashes differ")
    scores, decisions, fills, daily, metrics = (read_csv(output / name) for name in TABLES)
    atrs = {(row["symbol"], row["signal_date"]): Decimal(row["atr_20"]) for row in candidates}
    for rows, label in ((scores, "score"), (decisions, "decision")):
        keys = [(row["symbol"], row["signal_date"]) for row in rows]
        require(len(keys) == len(set(keys)) and set(keys) == atrs.keys(), f"{label}: candidate key coverage")
    by_key = {(row["symbol"], row["signal_date"]): row for row in scores}
    for key, score in by_key.items():
        probability = Decimal(score["p_positive"])
        require(probability.is_finite() and 0 <= probability <= 1, f"{key}: probability")
        require(score["ai_accept"] == str(int(probability >= THRESHOLD)), f"{key}: acceptance flag")
    for decision in decisions:
        key = decision["symbol"], decision["signal_date"]
        score = by_key[key]
        require(Decimal(decision["p_positive"]) == Decimal(score["p_positive"])
                and decision["ai_accept"] == score["ai_accept"],
                f"{key}: decision score differs from handoff")
    require(len(daily) == len(STRATEGIES) * len(market) * SESSION_COUNT, "Daily valuation count")
    for row in fills:
        require(row["strategy"] in STRATEGIES and row["symbol"] in market, "Unexpected fill account")
    for strategy in STRATEGIES:
        for symbol, history in market.items():
            bars = [row for row in history if in_sealed_period(row["date"])]
            trades = [row for row in fills if (row["strategy"], row["symbol"]) == (strategy, symbol)]
            valuations = [row for row in daily if (row["strategy"], row["symbol"]) == (strategy, symbol)]
            verify_account(strategy, symbol, bars, trades, valuations, atrs, period="sealed")
            verify_execution(
                strategy, history, trades, valuations,
                {day: atr for (ticker, day), atr in atrs.items() if ticker == symbol},
                {day: row for (ticker, day), row in by_key.items() if ticker == symbol},
                {row["signal_date"]: row for row in decisions if row["symbol"] == symbol},
            )
    verify_metrics(daily, fills, metrics)
    verify_summary(summary, decisions, fills, daily)
    print(f"Verified {len(scores)} scores, {len(decisions)} decisions, {len(fills)} fills "
          f"and {len(daily)} valuations across {len(STRATEGIES)} strategies.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True, help="Archived T13 run directory")
    args = parser.parse_args()
    verify_results(args.results)


if __name__ == "__main__":
    main()
