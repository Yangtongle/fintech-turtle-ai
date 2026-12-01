"""Attach fixed ten-session training outcomes to upstream breakout candidates."""

import argparse
import csv
import sys
from collections import defaultdict
from collections.abc import Iterable, Iterator
from decimal import Decimal
from enum import Enum
from pathlib import Path

SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples" / "2018H1"
CANDIDATE_FIELDS = ["symbol", "signal_date", "close", "prior_high_20", "atr_20"]
OUTCOME_FIELDS = ["entry_date", "entry_open", "exit_date", "exit_close",
                  "net_profit_per_share", "net_return", "label"]
COST = Decimal("0.001")
HORIZON = 10
TRAIN_START = "2010-01-01"
TEST_START = "2022-01-01"


class OutcomeSkip(Enum):
    OUTSIDE_TRAINING = ("outside_training", "signal outside training period")
    INCOMPLETE_HORIZON = ("incomplete_horizon", "incomplete ten-session window")
    CROSSES_TEST_START = ("crosses_test_start", "exit in sealed test period")

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message


TrainingOutcome = dict[str, str | Decimal | int]


def read_rows(path: Path, required: Iterable[str]) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return parse_rows(stream, path, required)


def parse_rows(stream: Iterable[str], path: Path, required: Iterable[str]) -> list[dict[str, str]]:
    reader = csv.DictReader(stream)
    missing = set(required).difference(reader.fieldnames or [])
    if missing:
        raise ValueError(f"{path}: missing columns {sorted(missing)}")
    return list(reader)


def in_training_period(date: str) -> bool:
    return TRAIN_START <= date < TEST_START


def candidate_sessions(
    candidates: Iterable[dict[str, str]], bars: Iterable[dict[str, str]],
) -> Iterator[tuple[dict[str, str], list[dict[str, str]], int]]:
    sessions: dict[str, list[dict[str, str]]] = defaultdict(list)
    positions: dict[tuple[str, str], int] = {}
    for bar in bars:
        symbol, day = bar["symbol"], bar["date"]
        history = sessions[symbol]
        if history and history[-1]["date"] >= day:
            raise ValueError(f"{symbol} {day}: expected unique, ascending sessions")
        positions[symbol, day] = len(history)
        history.append(bar)

    seen = set()
    for event in candidates:
        symbol, day = key = (event["symbol"], event["signal_date"])
        if key in seen:
            raise ValueError(f"{key}: duplicate candidate")
        seen.add(key)
        if key not in positions:
            raise ValueError(f"{key}: signal missing from market data")
        history = sessions[symbol]
        index = positions[key]
        if Decimal(history[index]["close"]) != Decimal(event["close"]):
            raise ValueError(f"{key}: candidate close differs from market data")
        yield event, history, index


def ten_session_outcome(history: list[dict[str, str]], index: int) -> TrainingOutcome | OutcomeSkip:
    if not in_training_period(history[index]["date"]):
        return OutcomeSkip.OUTSIDE_TRAINING
    if index + HORIZON >= len(history):
        return OutcomeSkip.INCOMPLETE_HORIZON
    entry, exit_bar = history[index + 1], history[index + HORIZON]
    if exit_bar["date"] >= TEST_START:
        return OutcomeSkip.CROSSES_TEST_START

    paid = Decimal(entry["open"]) * (1 + COST)
    received = Decimal(exit_bar["close"]) * (1 - COST)
    profit = received - paid
    return {
        "entry_date": entry["date"], "entry_open": entry["open"],
        "exit_date": exit_bar["date"], "exit_close": exit_bar["close"],
        "net_profit_per_share": profit, "net_return": profit / paid,
        "label": int(profit > 0),
    }


def label_candidates(candidates, bars):
    results = []
    for event, history, index in candidate_sessions(candidates, bars):
        outcome = ten_session_outcome(history, index)
        if isinstance(outcome, OutcomeSkip):
            key = (event["symbol"], event["signal_date"])
            print(f"Skipped {key}: {outcome.message}", file=sys.stderr)
            continue
        results.append({**{name: event[name] for name in CANDIDATE_FIELDS}, **outcome})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=Path, default=SAMPLES / "T05_SPY_candidate.csv")
    parser.add_argument("--bars", type=Path, default=SAMPLES / "SPY_2018H1.csv")
    parser.add_argument("--output", type=Path, default=SAMPLES / "T05_SPY_labeled.csv")
    args = parser.parse_args()
    if args.output.resolve() in {args.candidates.resolve(), args.bars.resolve()}:
        parser.error("Output must be separate from both inputs")
    candidates = read_rows(args.candidates, CANDIDATE_FIELDS)
    bars = read_rows(args.bars, ["symbol", "date", "open", "close"])
    records = label_candidates(candidates, bars)
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, CANDIDATE_FIELDS + OUTCOME_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    print(f"Labeled {len(records)} of {len(candidates)} candidates in {args.output}")


if __name__ == "__main__":
    main()
