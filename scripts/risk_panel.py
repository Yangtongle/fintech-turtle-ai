"""Download, validate and freeze the supplemental ETF panel for the sizing study."""

import argparse
import csv
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from scripts.export_t07_candidates import DATA, INPUT_HASHES, SNAPSHOT


DEVELOPMENT = ("SPY", "GLD", "QQQ", "IWM", "EFA", "EEM", "TLT", "HYG", "LQD", "VNQ", "DBC", "SLV")
TRANSFER = ("DIA", "MDY", "EWG", "EWJ", "FXI", "EWZ", "IEF", "TIP", "AGG", "EMB",
            "XLE", "XLF", "XLU", "XLV", "USO", "DBA")
FUNDS = DEVELOPMENT + TRANSFER
PANEL = DATA / "market" / "risk-panel"
ORIGINAL = DATA / "market" / SNAPSHOT
RAW = DATA / "local" / "yahoo-risk-panel"
QUERY = "period1=1262304000&period2=1767225600&interval=1d&events=div%2Csplits&includeAdjustedClose=true"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_url(symbol, query=QUERY):
    return f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?{query}"


def read_panel(symbols):
    """Check frozen bytes without requiring network access or data-preparation packages."""
    manifest = json.loads((PANEL / "manifest.json").read_text(encoding="utf-8"))
    if set(manifest["funds"]) != set(FUNDS):
        raise ValueError("Panel membership differs from study plan")
    data = {}
    for symbol in symbols:
        root = ORIGINAL if symbol in INPUT_HASHES else PANEL
        path = root / f"{symbol}_2010_2025.csv"
        sha = digest(path)
        if sha != manifest["funds"][symbol]["sha256"] or sha != INPUT_HASHES.get(symbol, sha):
            raise ValueError(f"Snapshot mismatch for {symbol}")
        with path.open(encoding="utf-8", newline="") as stream:
            data[symbol] = list(csv.DictReader(stream))
        if len(data[symbol]) != manifest["sessions"]:
            raise ValueError(f"Unexpected session count for {symbol}")
    return data


def download(symbol, cache, query=QUERY):
    snapshot = cache / f"{symbol}.json"
    if snapshot.exists():
        return snapshot
    request = Request(source_url(symbol, query), headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                                 "AppleWebKit/537.36 Chrome/133.0"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=35) as response:
                content = response.read()
            if not json.loads(content)["chart"].get("result"):
                raise ValueError("Source returned no chart")
            with snapshot.open("xb") as stream:
                stream.write(content)
            return snapshot
        except (HTTPError, URLError, TimeoutError) as error:
            if attempt == 2:
                raise
            print(f"{symbol}: {error}, retrying", flush=True)
            time.sleep(2 ** (attempt + 1))


def prepare(cache, output):
    from scripts.prepare_market_data import CSV_FIELDS, read_prices

    if output.exists():
        raise FileExistsError(f"Choose a new snapshot directory: {output}")
    cache.mkdir(exist_ok=True, parents=True)
    output.parent.mkdir(exist_ok=True, parents=True)
    details = {}
    for symbol, sha in INPUT_HASHES.items():
        path = ORIGINAL / f"{symbol}_2010_2025.csv"
        if digest(path) != sha:
            raise ValueError(f"Unexpected original input for {symbol}")
        details[symbol] = {"source": SNAPSHOT, "sha256": sha}
    with (ORIGINAL / "SPY_2010_2025.csv").open(encoding="utf-8", newline="") as stream:
        sessions = [r["date"] for r in csv.DictReader(stream)]
    failures = {}
    with TemporaryDirectory(dir=output.parent) as temp:
        folder = Path(temp) / "validated"
        folder.mkdir()
        for symbol in FUNDS:
            if symbol in INPUT_HASHES:
                continue
            try:
                raw = download(symbol, cache)
                rows = read_prices(raw, symbol, sessions)
            except (ValueError, OSError, KeyError, TypeError, ArithmeticError) as error:
                failures[symbol] = str(error)
                print(symbol, str(error)[:200], flush=True)
                continue
            path = folder / f"{symbol}_2010_2025.csv"
            with path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream, lineterminator="\n")
                writer.writerow(CSV_FIELDS)
                writer.writerows(rows)
            retrieved = datetime.fromtimestamp(raw.stat().st_mtime, timezone.utc)
            details[symbol] = {"source": source_url(symbol), "raw_sha256": digest(raw),
                               "sha256": digest(path), "file_time_utc": retrieved.isoformat()}
            print(symbol, len(rows), flush=True)
        if failures:
            raise ValueError(f"Unresolved series: {list(failures)}")
        manifest = {"sessions": len(sessions), "first": sessions[0], "last": sessions[-1], "funds": details}
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        folder.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=RAW)
    parser.add_argument("--output", type=Path, default=PANEL)
    args = parser.parse_args()
    prepare(args.cache, args.output)
