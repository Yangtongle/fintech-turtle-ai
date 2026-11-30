"""Export the single SPY breakout used for the T05 handoff."""

import csv
from pathlib import Path

if __package__:
    from .export_t07_candidates import WINDOW, breakout_candidates
else:
    from export_t07_candidates import WINDOW, breakout_candidates


SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples" / "2018H1"
SIGNAL_DATE = "2018-05-10"


def candidate(bars):
    """Calculate one candidate from a single symbol's history up to signal close."""
    if len(bars) <= WINDOW:
        raise ValueError("Need 20 previous sessions to evaluate the breakout")

    signal_date = bars[-1]["date"]
    for record in breakout_candidates(bars):
        if record["signal_date"] == signal_date:
            return record
    raise ValueError(f"No valid breakout on {signal_date}")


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
