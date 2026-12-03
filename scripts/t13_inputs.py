"""Frozen inputs and date coverage shared by the T13 entry points."""

from collections import Counter
from decimal import Decimal
from hashlib import sha256

from scripts import run_t09_backtest as backtest
from scripts.export_t07_candidates import DATA, INPUT_HASHES, SNAPSHOT
from scripts.label_t05_candidates import TEST_START

TEST_END = "2025-12-31"
FIRST_SESSION = "2022-01-03"
SESSION_COUNT = 1003
FROZEN_BASELINE = "8cd8a759bfb5f30e3edd67da79da35b945ddb22d"
CANDIDATE_COUNTS = {"SPY": 130, "GLD": 132}
MARKET_FILES = {symbol: DATA / "market" / SNAPSHOT / f"{symbol}_2010_2025.csv"
                for symbol in INPUT_HASHES}
CANDIDATES_FILE = DATA / "signals" / SNAPSHOT / "T07_candidates.csv"
MODEL_FILE = DATA / "model" / SNAPSHOT / "T12_model.json"
MODEL_HASH = "c128174bdbff7e1b869a5e01d26bcbc733340cb19f16e96d3ed68f24a3090b22"
INPUT_FILES = {
    **{file: INPUT_HASHES[symbol] for symbol, file in MARKET_FILES.items()},
    CANDIDATES_FILE: backtest.CANDIDATE_HASH,
    MODEL_FILE: MODEL_HASH,
}

Row = dict[str, str]


def in_sealed_period(day: str) -> bool:
    return TEST_START <= day <= TEST_END


def load_inputs() -> tuple[dict[str, list[Row]], list[Row]]:
    """Validate frozen bytes, dates and candidate keys before simulation."""
    market = {symbol: list(backtest.frozen_rows(path, INPUT_HASHES[symbol]))
              for symbol, path in MARKET_FILES.items()}
    events = list(backtest.frozen_rows(CANDIDATES_FILE, backtest.CANDIDATE_HASH))
    if sha256(MODEL_FILE.read_bytes()).hexdigest() != MODEL_HASH:
        raise ValueError(f"{MODEL_FILE}: SHA-256 differs from the frozen model")

    calendar: list[str] = []
    for symbol, rows in market.items():
        dates = [row["date"] for row in rows]
        if any(row["symbol"] != symbol for row in rows) or dates != sorted(set(dates)):
            raise ValueError(f"{symbol}: expected unique, ascending market dates")
        test_days = [day for day in dates if in_sealed_period(day)]
        if (len(test_days) != SESSION_COUNT or test_days[0] != FIRST_SESSION
                or test_days[-1] != TEST_END or (calendar and test_days != calendar)):
            raise ValueError(f"{symbol}: unexpected sealed market calendar")
        calendar = test_days

    candidates = [row for row in events if in_sealed_period(row["signal_date"])]
    sessions = set(calendar)
    keys = set()
    for row in candidates:
        key = row["symbol"], row["signal_date"]
        if key in keys or key[0] not in market or key[1] not in sessions:
            raise ValueError(f"{CANDIDATES_FILE.name}: unexpected or duplicate key {key}")
        keys.add(key)
    counts = Counter(symbol for symbol, _ in keys)
    if counts != CANDIDATE_COUNTS:
        raise ValueError(f"{CANDIDATES_FILE.name}: unexpected candidate counts {dict(counts)}")
    return market, candidates


def score_counts(probabilities: dict[str, dict[str, Decimal]]) -> dict[str, dict[str, int]]:
    counts = {}
    for symbol, by_date in probabilities.items():
        accepted = sum(probability >= backtest.AI_THRESHOLD for probability in by_date.values())
        counts[symbol] = dict(candidates=len(by_date), accepted=accepted, rejected=len(by_date) - accepted)
    return counts
