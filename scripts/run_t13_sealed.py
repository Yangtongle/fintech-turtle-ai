"""Run and archive the three T13 strategies with the validated sealed scores."""

import argparse
import json
from collections.abc import Sequence
from decimal import Decimal
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from scripts import run_t09_backtest as backtest
from scripts.label_t05_candidates import TEST_START, parse_rows
from scripts.run_t11_training import Decision, decision_rows, match_period_scores
from scripts.t13_inputs import (
    FROZEN_BASELINE, INPUT_FILES, TEST_END, Row, in_sealed_period, load_inputs, score_counts,
)
from scripts.train_t10 import SCORE_FIELDS

STRATEGIES = ("buy_hold", "turtle", "turtle_ai")
DECISION_FIELDS = (
    *Decision._fields[:4],
    *(f"{group}_{field}" for group in ("rule", "ai") for field in Decision._fields[4:]),
)
METRIC_FIELDS = (
    "ending_equity", "cumulative_return_pct", "max_drawdown_pct", "average_capital_use_pct",
    "buy_count", "sell_count", "total_fees",
)


class PairedDecision(NamedTuple):
    rule: Decision
    ai: Decision

    def as_row(self) -> tuple[object, ...]:
        return (*self.ai[:4], *self.rule[4:], *self.ai[4:])


def simulate_symbol(
    symbol: str, market: Sequence[Row], atrs: dict[str, Decimal], probabilities: dict[str, Decimal],
) -> tuple[tuple[backtest.Account, backtest.Account, backtest.Account], list[PairedDecision]]:
    prior_lows = [Decimal(row["low"]) for row in market if row["date"] < TEST_START][-backtest.EXIT_WINDOW:]
    bars = [
        backtest.Bar(row["date"], Decimal(row["open"]) if row["open"] else None,
                     Decimal(row["low"]), Decimal(row["close"]))
        for row in market if in_sealed_period(row["date"])
    ]
    hold = backtest.buy_and_hold(symbol, bars)
    rule = backtest.turtle(symbol, bars, atrs, prior_lows=prior_lows, record_decisions=True)
    ai = backtest.turtle(symbol, bars, atrs, probabilities, prior_lows=prior_lows)
    pairs = [
        PairedDecision(rule_row, ai_row)
        for rule_row, ai_row in zip(
            decision_rows(rule, bars, probabilities), decision_rows(ai, bars, probabilities), strict=True,
        )
    ]
    return (hold, rule, ai), pairs


def portfolio_metrics(accounts: Sequence[backtest.Account]) -> tuple[Decimal | int, ...]:
    initial = backtest.INITIAL_CASH * len(accounts)
    peak = ending = initial
    max_drawdown = capital_use = Decimal(0)
    days = 0
    for valuations in zip(*(account.valuations for account in accounts), strict=True):
        ending = sum((row.equity for row in valuations), Decimal(0))
        position = sum((row.position_value for row in valuations), Decimal(0))
        peak = max(peak, ending)
        max_drawdown = max(max_drawdown, (peak - ending) / peak)
        capital_use += position / ending
        days += 1
    fills = [fill for account in accounts for fill in account.fills]
    buys = sum(fill.side == "buy" for fill in fills)
    return (ending, 100 * (ending / initial - 1), 100 * max_drawdown, 100 * capital_use / days,
            buys, len(fills) - buys, sum((fill.fee for fill in fills), Decimal(0)))


def compare_strategies(
    decisions: Sequence[PairedDecision], rule: Sequence[backtest.Account], ai: Sequence[backtest.Account],
) -> dict[str, object]:
    first_order = next((row for row in decisions if row.rule.buy_scheduled != row.ai.buy_scheduled), None)
    first_fill = next((row for row in decisions
                       if (row.rule.fill_date, row.rule.quantity) != (row.ai.fill_date, row.ai.quantity)), None)
    return {
        "trades_equal": all([fill[1:] for fill in left.fills] == [fill[1:] for fill in right.fills]
                            for left, right in zip(rule, ai, strict=True)),
        "valuations_equal": all([row[1:] for row in left.valuations] == [row[1:] for row in right.valuations]
                                for left, right in zip(rule, ai, strict=True)),
        "first_entry_order_difference": dict(zip(DECISION_FIELDS, first_order.as_row())) if first_order else None,
        "first_entry_fill_difference": dict(zip(DECISION_FIELDS, first_fill.as_row())) if first_fill else None,
    }


def publish_run(staged: Path, output_dir: Path) -> None:
    files = sorted(staged.glob("*.csv")) + [staged / "summary.json"]
    output_dir.mkdir()
    published = []
    try:
        # Readers can verify a complete run once the summary appears.
        for path in files:
            target = output_dir / path.name
            target.hardlink_to(path)
            published.append(target)
    except (OSError, KeyboardInterrupt):
        for target in published:
            target.unlink()
        output_dir.rmdir()
        raise


def run_backtest(scores_path: Path, output_dir: Path, *, scores_sha256: str) -> None:
    if output_dir.exists() or output_dir.is_symlink():
        raise FileExistsError(f"Use a new output directory: {output_dir}")
    market, candidates = load_inputs()
    raw_scores = scores_path.read_bytes()
    digest = sha256(raw_scores).hexdigest()
    if digest != scores_sha256:
        raise ValueError(f"{scores_path}: expected SHA-256 {scores_sha256}, got {digest}")
    scores = parse_rows(StringIO(raw_scores.decode("utf-8"), newline=""), scores_path, SCORE_FIELDS)
    atrs, probabilities, matching = match_period_scores(candidates, scores, period="sealed")
    accounts: dict[str, list[backtest.Account]] = {strategy: [] for strategy in STRATEGIES}
    decisions = []
    for symbol, history in market.items():
        simulations, pairs = simulate_symbol(symbol, history, atrs[symbol], probabilities[symbol])
        for account in simulations:
            accounts[account.strategy].append(account)
        decisions.extend(pairs)
    decisions.sort(key=lambda row: (row.ai.signal_date, row.ai.symbol))

    metrics = {strategy: portfolio_metrics(group) for strategy, group in accounts.items()}
    diff = tuple(ai - rule for ai, rule in zip(metrics["turtle_ai"], metrics["turtle"], strict=True))
    by_symbol = score_counts(probabilities)
    for symbol, counts in by_symbol.items():
        symbol_decisions = [pair for pair in decisions if pair.ai.symbol == symbol]
        counts.update(
            rule_entries=sum(pair.rule.outcome == "filled" for pair in symbol_decisions),
            ai_entries=sum(pair.ai.outcome == "filled" for pair in symbol_decisions),
            ai_held_low_score=sum(not pair.ai.ai_accept and pair.ai.outcome == "already_held"
                                  for pair in symbol_decisions),
            ai_flat_low_score=sum(pair.ai.outcome == "low_score" for pair in symbol_decisions),
        )
    summary = {
        "frozen_baseline": FROZEN_BASELINE,
        "signal_date_range": [TEST_START, TEST_END],
        "inputs_sha256": {path.relative_to(backtest.DATA.parent).as_posix(): digest
                          for path, digest in INPUT_FILES.items()},
        "matching": matching,
        "by_symbol": by_symbol,
        "comparison": compare_strategies(decisions, accounts["turtle"], accounts["turtle_ai"]),
        "metrics_delta": "ai_minus_turtle (percentage metrics differ in percentage points)",
    }
    with TemporaryDirectory(dir=output_dir.parent) as directory:
        staged = Path(directory) / "results"
        staged.mkdir()
        (staged / "scores.csv").write_bytes(raw_scores)
        for filename, fields, attribute in (
            ("trades.csv", backtest.Fill._fields, "fills"),
            ("daily_valuation.csv", backtest.Valuation._fields, "valuations"),
        ):
            rows = (row for group in accounts.values() for account in group for row in getattr(account, attribute))
            backtest.write_table(staged / filename, fields, rows)
        backtest.write_table(staged / "decisions.csv", DECISION_FIELDS, (row.as_row() for row in decisions))
        backtest.write_table(staged / "metrics.csv", ("strategy", *METRIC_FIELDS),
                             [*((strategy, *values) for strategy, values in metrics.items()), ("ai_minus_turtle", *diff)])
        summary["outputs_sha256"] = {path.name: sha256(path.read_bytes()).hexdigest()
                                      for path in sorted(staged.glob("*.csv"))}
        (staged / "summary.json").write_text(json.dumps(summary, indent=2, default=str) + "\n",
                                             encoding="utf-8", newline="\n")
        publish_run(staged, output_dir)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores", type=Path, required=True, help="Validated T13 scores CSV")
    parser.add_argument("--scores-sha256", required=True, help="Published SHA-256 from the scoring handoff")
    parser.add_argument("--output-dir", type=Path, required=True, help="New directory for the complete run")
    args = parser.parse_args()
    run_backtest(args.scores, args.output_dir, scores_sha256=args.scores_sha256)


if __name__ == "__main__":
    main()
