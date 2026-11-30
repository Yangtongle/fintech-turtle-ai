"""Export the single SPY breakout used for the T05 handoff."""

import csv
from decimal import Decimal
from pathlib import Path


SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples" / "2018H1"
SIGNAL_DATE = "2018-05-10"
WINDOW = 20


def candidate(bars):
    """Calculate one candidate from a single symbol's history up to signal close."""
    if len(bars) <= WINDOW:
        raise ValueError("Need 20 previous sessions to evaluate the breakout")

    # The first bar supplies a previous close for the second bar's true range.
    ranges = []
    for previous, current in zip(bars, bars[1:]):
        high = Decimal(current["high"])
        low = Decimal(current["low"])
        previous_close = Decimal(previous["close"])
        ranges.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))

    atr = sum(ranges[:WINDOW]) / WINDOW
    for true_range in ranges[WINDOW:]:
        atr = (atr * (WINDOW - 1) + true_range) / WINDOW

    signal = bars[-1]
    prior_high = max(Decimal(bar["high"]) for bar in bars[-WINDOW - 1:-1])
    if Decimal(signal["close"]) <= prior_high or atr <= 0:
        raise ValueError(f"No valid breakout on {signal['date']}")
    return {
        "symbol": signal["symbol"],
        "signal_date": signal["date"],
        "close": signal["close"],
        "prior_high_20": format(prior_high, ".10f"),
        "atr_20": format(atr, ".10f"),
    }


def main():
    with (SAMPLES / "SPY_2018H1.csv").open(encoding="utf-8", newline="") as stream:
        bars = [row for row in csv.DictReader(stream) if row["date"] <= SIGNAL_DATE]
    dates = [row["date"] for row in bars]
    if not dates or dates[-1] != SIGNAL_DATE or dates != sorted(set(dates)):
        raise ValueError("Expected ordered, unique dates ending on the T05 signal date")
    if any(row["symbol"] != "SPY" for row in bars):
        raise ValueError("Expected only SPY history in the T05 input")

    record = candidate(bars)
    output = SAMPLES / "T05_SPY_candidate.csv"
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=record.keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerow(record)
    print(f"Exported {record['symbol']} {record['signal_date']} to {output.name}")


if __name__ == "__main__":
    main()
