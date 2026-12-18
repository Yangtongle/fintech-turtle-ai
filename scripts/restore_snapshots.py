"""Verify study inputs or restore missing extracts from the course archive or provider.

Only CSV files named in the repository's three manifests are read. Existing prices and
manifests are never overwritten. A changed provider response cannot silently alter a run.
"""

import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from zipfile import ZipFile

from scripts import replication_panel as replication
from scripts import risk_panel as first
from scripts import size_panel as last
from scripts.export_t07_candidates import DATA, INPUT_HASHES


PANELS = {
    "risk-panel": (2025, first.FUNDS, first.RAW),
    "replication": (2026, ("SPY",) + replication.LATER, replication.CACHE),
    "size-validation": (2026, last.FUNDS, last.CACHE),
}


def expected_files():
    """Return a fixed allowlist of paths and input hashes, excluding the two baseline funds."""
    first.read_panel(tuple(INPUT_HASHES))
    result = {}
    for folder, (year, funds, _) in PANELS.items():
        directory = DATA / "market" / folder
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf8"))
        if set(manifest["funds"]) != set(funds):
            raise ValueError(f"Unexpected members in {folder}")
        for symbol in funds:
            if year == 2025 and symbol in INPUT_HASHES:
                continue
            key = (directory / f"{symbol}_2010_{year}.csv").relative_to(DATA.parent).as_posix()
            result[key] = manifest["funds"][symbol]["sha256"]
    return result


def missing_files(root, expected):
    missing = {}
    for key, reference in expected.items():
        path = root / key
        if not path.is_file():
            missing[key] = reference
        elif first.digest(path) != reference:
            raise ValueError(f"Existing data differ from the frozen study. Refusing to replace {key}")
    return missing


def restore(root, expected, read):
    """Verify the entire batch before creating any CSV. Never extract arbitrary ZIP paths."""
    batch = {}
    for key, reference in missing_files(root, expected).items():
        data = read(key)
        if sha256(data).hexdigest() != reference:
            raise ValueError(f"SHA-256 mismatch for {key}. Use the matching course archive.")
        batch[key] = data
    for key, data in batch.items():
        with (root / key).open("xb") as dest:
            dest.write(data)
    return len(batch)


def import_archive(root, expected, archive):
    with ZipFile(archive) as source:
        def read(key):
            if key not in source.NameToInfo:
                raise ValueError(f"Archive lacks {key}")
            if source.getinfo(key).file_size > 2_000_000:
                raise ValueError(f"Unexpected file size for {key}")
            return source.read(key)
        return restore(root, expected, read)


def provider_reader():
    # Optional import keeps the archive and verification paths standard-library only.
    from scripts.prepare_market_data import CSV_FIELDS, read_prices

    dates = replication.expected_dates()
    calendars = {2025: [day for day in dates if day < "2026-01-01"], 2026: dates}

    def read(key):
        path = Path(key)
        folder = path.parent.name
        year, _, cache = PANELS[folder]
        symbol = path.stem.split("_")[0]
        cache.mkdir(parents=True, exist_ok=True)
        query = first.QUERY if year == 2025 else replication.URL_QUERY
        raw = first.download(symbol, cache, query)
        bars = read_prices(raw, symbol, calendars[year], preserve_close_ties=folder == "size-validation")
        out = StringIO(newline="")
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(CSV_FIELDS)
        writer.writerows(bars)
        return out.getvalue().encode("utf8")
    return read


def check_inputs():
    expected = expected_files()
    missing = missing_files(DATA.parent, expected)
    if missing:
        raise FileNotFoundError(
            f"{len(missing)} of {len(expected)} supplementary files missing. "
            "Run python -m scripts.restore_snapshots --archive PATH_TO_ZIP "
            "or python -m scripts.restore_snapshots --fetch before running the study."
        )
    return len(expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--archive", type=Path, help="Local Turtle-AI-final.zip, read without full extraction")
    source.add_argument("--fetch", action="store_true", help="Try provider data, accepting only exact CSV hashes")
    args = parser.parse_args()
    if args.archive:
        print("Restored", import_archive(DATA.parent, expected_files(), args.archive), "files")
    elif args.fetch:
        print("Restored", restore(DATA.parent, expected_files(), provider_reader()), "files")
    print(f"Verified {check_inputs()} supplementary files and {len(INPUT_HASHES)} baseline files")


if __name__ == "__main__":
    main()
