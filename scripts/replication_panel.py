"""Freeze a second ETF sample and a later calendar window without replacing the first sample."""

import argparse
import csv
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.risk_panel import DATA, DEVELOPMENT, QUERY, TRANSFER, digest, download, read_panel, source_url


REPLICATION = ("IWF", "IWD", "EWA", "EWC", "EWU", "EWH", "EWY", "EWW",
               "XLB", "XLI", "XLK", "XLP", "XLY", "GDX", "JNK", "MUB", "SHY", "UNG", "DBB", "UUP")
LATER = TRANSFER + REPLICATION
SNAPSHOT = DATA / "market" / "replication"
CACHE = DATA / "local" / "yahoo-replication"
PLAN = DATA.parent / "research" / "replication.md"
URL_QUERY = QUERY.replace("1767225600", "1796083200")  # End exclusive, 2026-12-01 UTC.
CALENDAR_URL = "https://www.nyse.com/trade/hours-calendars"


def expected_dates():
    # NYSE holidays through November. The short November 27 session remains in scope.
    holidays = {"01-01", "01-19", "02-16", "04-03", "05-25", "06-19", "07-03", "09-07", "11-26"}
    original = [r["date"] for r in read_panel(("SPY",))["SPY"]]
    day = date(2026, 1, 1)
    while day <= date(2026, 11, 30):
        if day.weekday() < 5 and day.strftime("%m-%d") not in holidays:
            original.append(day.isoformat())
        day += timedelta(days=1)
    return original


def prepare(output, cache):
    from scripts.prepare_market_data import CSV_FIELDS, read_prices

    if output.exists():
        raise FileExistsError(output)
    cache.mkdir(exist_ok=True, parents=True)
    output.parent.mkdir(exist_ok=True, parents=True)
    sessions = expected_dates()
    details, failures = {}, {}
    with TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp) / "new"
        folder.mkdir()
        for symbol in ("SPY",) + LATER:
            try:
                raw = download(symbol, cache, URL_QUERY)
                rows = read_prices(raw, symbol, sessions)
            except (ValueError, OSError, KeyError, TypeError, ArithmeticError) as exc:
                failures[symbol] = str(exc)
                print(symbol, str(exc)[:200], flush=True)
                continue
            path = folder / f"{symbol}_2010_2026.csv"
            with path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream, lineterminator="\n")
                writer.writerow(CSV_FIELDS)
                writer.writerows(rows)
            retrieved = datetime.fromtimestamp(raw.stat().st_mtime, timezone.utc)
            details[symbol] = dict(source=source_url(symbol, URL_QUERY), file_time_utc=retrieved.isoformat(),
                                   raw_sha256=digest(raw), sha256=digest(path))
            print(symbol, len(rows), flush=True)
        if failures:
            raise ValueError(f"Unresolved series: {list(failures)}")
        manifest = dict(sessions=len(sessions), first=sessions[0], last=sessions[-1],
                        plan_sha256=digest(PLAN), calendar=CALENDAR_URL, funds=details)
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                              encoding="utf-8", newline="\n")
        folder.rename(output)


def read_replication():
    manifest = json.loads((SNAPSHOT / "manifest.json").read_text(encoding="utf-8"))
    if manifest["plan_sha256"] != digest(PLAN) or set(manifest["funds"]) != set(("SPY",) + LATER):
        raise ValueError("Replication plan or membership differs from the data freeze")
    if len(set(DEVELOPMENT + LATER)) != 48:
        raise ValueError("Some ETFs are repeated across groups")
    data = {}
    sessions = expected_dates()
    for symbol, info in manifest["funds"].items():
        path = SNAPSHOT / f"{symbol}_2010_2026.csv"
        if digest(path) != info["sha256"]:
            raise ValueError(f"Unexpected file for {symbol}")
        with path.open(encoding="utf-8", newline="") as stream:
            data[symbol] = list(csv.DictReader(stream))
        if [row["date"] for row in data[symbol]] != sessions:
            raise ValueError(f"Unexpected calendar for {symbol}")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--output", type=Path, default=SNAPSHOT)
    options = parser.parse_args()
    prepare(options.output, options.cache)
