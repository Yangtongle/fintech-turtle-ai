"""Export all T07 breakout candidates from the frozen T06 daily bars."""

import csv
from collections import deque
from decimal import Decimal
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory


DATA = Path(__file__).resolve().parents[1] / "data"
SNAPSHOT = "t06-20261130"
INPUT_HASHES = {
    "SPY": "1b36e7147c3bc087e785516ced7d868a21e9578910ab543fd03136d99bdb0c19",
    "GLD": "a8abba7c90dce76c7cbfb864931e87fb72e8474c852b2e9601ab0aac62628703",
}
WINDOW = 20
FIELDS = ("symbol", "signal_date", "close", "prior_high_20", "atr_20")


def breakout_candidates(bars):
    """Yield signals in date order for one symbol, using bars through signal close."""
    previous_highs: deque[Decimal] = deque(maxlen=WINDOW)
    previous_close = None
    first_ranges: list[Decimal] = []
    atr: Decimal | None = None
    for bar in bars:
        high = Decimal(bar["high"])
        low = Decimal(bar["low"])
        close = Decimal(bar["close"])
        if previous_close is not None:
            true_range = max(high - low, abs(high - previous_close), abs(low - previous_close))
            if atr is None:
                first_ranges.append(true_range)
                if len(first_ranges) == WINDOW:
                    atr = sum(first_ranges, Decimal(0)) / WINDOW
            else:
                atr = (atr * (WINDOW - 1) + true_range) / WINDOW

        # Today's range enters ATR, but today's high enters the window only after the test.
        if atr is not None and atr > 0:
            prior_high = max(previous_highs)
            if close > prior_high:
                yield {
                    "symbol": bar["symbol"],
                    "signal_date": bar["date"],
                    "close": bar["close"],
                    "prior_high_20": format(prior_high, ".10f"),
                    "atr_20": format(atr, ".10f"),
                }
        previous_highs.append(high)
        previous_close = close


def main():
    records = []
    for symbol, expected_hash in INPUT_HASHES.items():
        source = DATA / "market" / SNAPSHOT / f"{symbol}_2010_2025.csv"
        raw = source.read_bytes()
        if sha256(raw).hexdigest() != expected_hash:
            raise ValueError(f"{source.name} differs from the frozen T06 snapshot")
        candidates = list(breakout_candidates(csv.DictReader(StringIO(raw.decode("utf-8")))))
        records.extend(candidates)
        print(f"{symbol}: {len(candidates)} candidates; first {WINDOW} bars used for warm-up")

    output = DATA / "signals" / SNAPSHOT / "T07_candidates.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp_dir:
        temp_path = Path(temp_dir) / output.name
        with temp_path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)
        temp_path.replace(output)
    print(f"Wrote {len(records)} rows to {output.relative_to(DATA.parent).as_posix()}")


if __name__ == "__main__":
    main()
