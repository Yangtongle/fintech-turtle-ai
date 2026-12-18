"""Build the T06 daily CSV files from saved Yahoo Finance chart responses."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo


SYMBOLS = ("SPY", "GLD")
START = "2010-01-01"
END = "2025-12-31"
PRICE_FIELDS = ("open", "high", "low", "close")
CSV_FIELDS = ("date", "symbol", *PRICE_FIELDS, "volume")
MARKET_TIMEZONE = ZoneInfo("America/New_York")


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_prices(path, symbol, sessions, *, preserve_close_ties=False):
    chart = json.loads(path.read_bytes(), parse_float=Decimal)["chart"]
    if chart["error"] is not None or len(chart.get("result") or []) != 1:
        raise ValueError(f"{symbol}: expected one successful Yahoo Finance result")

    result = chart["result"][0]
    meta = result["meta"]
    if (meta["symbol"], meta["currency"], meta["exchangeTimezoneName"]) != (
        symbol, "USD", MARKET_TIMEZONE.key
    ):
        raise ValueError(f"{symbol}: unexpected symbol, currency or exchange timezone")

    timestamps = result["timestamp"]
    dates = [datetime.fromtimestamp(ts, MARKET_TIMEZONE).date().isoformat() for ts in timestamps]
    duplicates = sorted(day for day, count in Counter(dates).items() if count > 1)
    if duplicates:
        raise ValueError(f"{symbol}: duplicate dates: {duplicates}")
    if dates != sorted(dates):
        raise ValueError(f"{symbol}: dates are out of order")
    missing = sorted(set(sessions) - set(dates))
    extra = sorted(set(dates) - set(sessions))
    if missing or extra:
        raise ValueError(f"{symbol}: missing sessions {missing}; unexpected sessions {extra}")

    quote = result["indicators"]["quote"][0]
    fields = ("open", "high", "low", "close", "volume", "adjclose")
    columns = [quote[field] for field in fields[:-1]]
    columns.append(result["indicators"]["adjclose"][0]["adjclose"])
    if any(len(column) != len(dates) for column in columns):
        raise ValueError(f"{symbol}: quote columns do not match the date count")

    rows = []
    for day, *values in zip(dates, *columns, strict=True):
        missing_fields = [field for field, value in zip(fields, values) if value is None]
        if missing_fields:
            raise ValueError(f"{symbol} {day}: missing fields {missing_fields}")
        opening, high, low, close, volume, adjusted_close = values
        if any(not Decimal(price).is_finite() or price <= 0 for price in (
            opening, high, low, close, adjusted_close
        )):
            raise ValueError(f"{symbol} {day}: invalid price")
        if not low <= min(opening, close) <= max(opening, close) <= high:
            raise ValueError(f"{symbol} {day}: OHLC prices are inconsistent")
        if type(volume) is not int or volume <= 0:
            raise ValueError(f"{symbol} {day}: invalid volume")

        factor = Decimal(adjusted_close) / Decimal(close)
        # Equal raw prices should remain equal even at an exact half tick. The
        # optional path avoids double rounding while preserving legacy snapshots.
        adjusted = [format(adjusted_close if preserve_close_ties and price == close
                           else Decimal(price) * factor, ".10f") for price in (opening, high, low)]
        rows.append((day, symbol, *adjusted, format(adjusted_close, ".10f"), volume))
    return rows


def main():
    import exchange_calendars

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="directory containing SPY.json and GLD.json")
    parser.add_argument("output", type=Path, help="directory for the two validated CSV files")
    args = parser.parse_args()

    calendar = exchange_calendars.get_calendar("XNYS", start=START, end=END)
    sessions = [session.date().isoformat() for session in calendar.sessions]
    inputs = {symbol: args.source / f"{symbol}.json" for symbol in SYMBOLS}
    try:
        data = {symbol: read_prices(path, symbol, sessions) for symbol, path in inputs.items()}
    except (OSError, KeyError, IndexError, TypeError, ValueError, ArithmeticError) as exc:
        parser.exit(1, f"Data validation failed: {exc}\n")

    args.output.mkdir(parents=True, exist_ok=True)
    for symbol, rows in data.items():
        output = args.output / f"{symbol}_2010_2025.csv"
        with output.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(CSV_FIELDS)
            writer.writerows(rows)
        training = sum(day < "2022-01-01" for day, *_ in rows)
        print(f"{symbol}: {len(rows)} rows ({rows[0][0]} to {rows[-1][0]})")
        print(f"  training: {training}; test: {len(rows) - training}")
        print(f"  source SHA-256: {sha256(inputs[symbol])}")
        print(f"  CSV    SHA-256: {sha256(output)}")


if __name__ == "__main__":
    main()
