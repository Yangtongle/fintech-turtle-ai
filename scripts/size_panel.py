"""Freeze an additional fund sample solely for the planned follow-up in size_validation.md."""

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.replication_panel import CALENDAR_URL, LATER, SNAPSHOT, URL_QUERY, expected_dates
from scripts.risk_panel import DATA, DEVELOPMENT, digest, download, source_url


FUNDS = ("IJS", "IJT", "VIG", "VYM", "XBI", "XOP", "KRE", "XHB", "XRT", "IYT",
         "EWT", "EWS", "EWL", "EWP", "EWI", "EZA", "BSV", "BIV", "BLV", "MBB", "IGE", "DBE", "FXE", "FXY")
HISTORY = DATA / "market" / "size-validation"
CACHE = DATA / "local" / "yahoo-size-validation"
PLAN = DATA.parent / "research" / "size_validation.md"
PLAN_SHA = "978e5668df0284c3118c5e7b1f67916f264eef80b8f0bb3026762a80e81fffe2"


def validate_members(funds, excluded):
    if (digest(PLAN) != PLAN_SHA or len(set(DEVELOPMENT + LATER + FUNDS)) != 72
            or set(funds).intersection(excluded) or set(funds).union(excluded) != set(FUNDS)):
        raise ValueError("Unplanned study version or fund membership")
    if len(funds) < 16:
        raise ValueError("Insufficient complete series for group inference")


def prepare(destination=HISTORY):
    from scripts.prepare_market_data import CSV_FIELDS, read_prices

    if destination.exists():
        raise FileExistsError(destination)
    validate_members(FUNDS, ())
    CACHE.mkdir(exist_ok=True, parents=True)
    sessions = expected_dates()
    details, failures = {}, {}
    with TemporaryDirectory(dir=destination.parent) as tmp:
        folder = Path(tmp) / "validated"
        folder.mkdir()
        for symbol in FUNDS:
            raw = download(symbol, CACHE, URL_QUERY)
            try:
                rows = read_prices(raw, symbol, sessions, preserve_close_ties=True)
            except (KeyError, IndexError, ValueError, ArithmeticError, TypeError) as exc:
                failures[symbol] = str(exc)
                print(symbol, "excluded", str(exc)[:200], flush=True)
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
        validate_members(details, failures)
        manifest = dict(sessions=len(sessions), first=sessions[0], last=sessions[-1],
                        plan_sha256=PLAN_SHA, calendar=CALENDAR_URL, funds=details, excluded=failures,
                        spy_sha256=digest(SNAPSHOT / "SPY_2010_2026.csv"))
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                              encoding="utf-8", newline="\n")
        folder.rename(destination)


def load_funds():
    meta = json.loads((HISTORY / "manifest.json").read_text(encoding="utf8"))
    validate_members(meta["funds"], meta["excluded"])
    if meta["plan_sha256"] != PLAN_SHA or meta["spy_sha256"] != digest(SNAPSHOT / "SPY_2010_2026.csv"):
        raise ValueError("Changed study plan or SPY context")
    calendar = expected_dates()
    data = {}
    for symbol, item in meta["funds"].items():
        path = HISTORY / f"{symbol}_2010_2026.csv"
        if digest(path) != item["sha256"]:
            raise ValueError(f"Unexpected file for {symbol}")
        with path.open(encoding="utf8", newline="") as f:
            data[symbol] = list(csv.DictReader(f))
        if [r["date"] for r in data[symbol]] != calendar:
            raise ValueError(f"Calendar mismatch for {symbol}")
    return data


if __name__ == "__main__":
    prepare()
