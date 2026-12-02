"""Build T10 training samples and scores from the T06 and T07 handoffs."""

import argparse
import csv
import json
import platform
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from hashlib import file_digest, sha256
from importlib.metadata import version
from io import StringIO
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory

from filelock import FileLock
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from scripts.export_t07_candidates import DATA, INPUT_HASHES, SNAPSHOT, WINDOW
from scripts.label_t05_candidates import (
    CANDIDATE_FIELDS,
    COST,
    HORIZON,
    OUTCOME_FIELDS,
    TEST_START,
    TRAIN_START,
    OutcomeSkip,
    candidate_sessions,
    in_training_period,
    parse_rows,
    ten_session_outcome,
)

MARKET = DATA / "market" / SNAPSHOT
CANDIDATE_HASH = "e94f3ffda3be500a2fdaf081f69011deabc864ae57451a5c66a053ad2f9e57d7"
FEATURE_FIELDS = ("return_20", "breakout_atr", "atr_ratio")
SCORE_FIELDS = ("symbol", "signal_date", "p_positive", "ai_accept")
SAMPLES_FILE = "T10_training_samples.csv"
SCORES_FILE = "T10_training_scores.csv"
SUMMARY_FILE = "T10_summary.json"
OUTPUT_FILES = (SAMPLES_FILE, SCORES_FILE, SUMMARY_FILE)
THRESHOLD = 0.50
SOLVER = "lbfgs"
MAX_ITER = 1000
INSUFFICIENT_HISTORY = "insufficient_history"
NONPOSITIVE_ATR = "nonpositive_atr"
CsvRow = dict[str, str | Decimal | int | float]


@dataclass
class TrainingData:
    feature_rows: list[CsvRow] = field(default_factory=list)
    samples: list[CsvRow] = field(default_factory=list)
    exclusions: list[dict[str, str]] = field(default_factory=list)


def candidate_feature_row(
    event: dict[str, str], history: list[dict[str, str]], index: int,
) -> CsvRow | str:
    close = Decimal(event["close"])
    atr = Decimal(event["atr_20"])
    if index < WINDOW:
        return INSUFFICIENT_HISTORY
    if atr <= 0:
        return NONPOSITIVE_ATR
    prior_close = Decimal(history[index - WINDOW]["close"])
    if close <= 0 or prior_close <= 0:
        key = (event["symbol"], event["signal_date"])
        raise ValueError(f"{key}: close and 20-session prior close must be positive")
    return {
        "symbol": event["symbol"],
        "signal_date": event["signal_date"],
        "return_20": close / prior_close - 1,
        "breakout_atr": (close - Decimal(event["prior_high_20"])) / atr,
        "atr_ratio": atr / close,
    }


def build_training_data(
    candidates: list[dict[str, str]], bars: Iterable[dict[str, str]],
) -> TrainingData:
    training_candidates = (event for event in candidates if in_training_period(event["signal_date"]))
    data = TrainingData()
    for event, history, index in candidate_sessions(training_candidates, bars):
        key = {"symbol": event["symbol"], "signal_date": event["signal_date"]}
        features = candidate_feature_row(event, history, index)
        if isinstance(features, str):
            data.exclusions.append({**key, "reason": features})
            continue
        data.feature_rows.append(features)
        outcome = ten_session_outcome(history, index)
        if isinstance(outcome, OutcomeSkip):
            data.exclusions.append({**key, "reason": outcome.code})
            continue
        data.samples.append({**{name: event[name] for name in CANDIDATE_FIELDS}, **features, **outcome})
    return data


def feature_matrix(rows: Iterable[Mapping[str, str | Decimal | int | float]]) -> list[list[float]]:
    return [[float(row[name]) for name in FEATURE_FIELDS] for row in rows]


def fit_model(samples: Sequence[Mapping[str, str | Decimal | int | float]]) -> Pipeline:
    labels = [int(row["label"]) for row in samples]
    if set(labels) != {0, 1}:
        raise ValueError("Training requires both positive and negative examples")

    model = make_pipeline(StandardScaler(), LogisticRegression(solver=SOLVER, max_iter=MAX_ITER))
    model.fit(feature_matrix(samples), labels)
    return model


def score_rows(
    rows: list[CsvRow], probabilities: Iterable[float], threshold: float,
) -> list[CsvRow]:
    return [
        {"symbol": row["symbol"], "signal_date": row["signal_date"],
         "p_positive": float(probability), "ai_accept": int(probability >= threshold)}
        for row, probability in zip(rows, probabilities, strict=True)
    ]


def fit_and_score(data: TrainingData) -> list[CsvRow]:
    model = fit_model(data.samples)
    positive_column = list(model.classes_).index(1)
    probabilities = model.predict_proba(feature_matrix(data.feature_rows))[:, positive_column]
    return score_rows(data.feature_rows, probabilities, THRESHOLD)


def fingerprint(path: Path) -> dict[str, str]:
    with path.open("rb") as stream:
        return {"file": path.name, "sha256": file_digest(stream, "sha256").hexdigest()}


def load_frozen_rows(
    path: Path, expected_hash: str, required: Iterable[str],
) -> tuple[list[dict[str, str]], dict[str, str]]:
    raw = path.read_bytes()
    actual_hash = sha256(raw).hexdigest()
    if actual_hash != expected_hash:
        raise ValueError(f"{path} differs from the frozen snapshot (SHA-256 {actual_hash})")
    rows = parse_rows(StringIO(raw.decode("utf-8"), newline=""), path, required)
    return rows, {"file": path.name, "sha256": actual_hash}


def build_summary(
    data: TrainingData, scores: list[CsvRow], candidate_count: int, inputs: list[dict[str, str]],
) -> dict[str, object]:
    labels = Counter(row["label"] for row in data.samples)
    exclusions = Counter(row["reason"] for row in data.exclusions)
    return {
        "inputs": inputs,
        "training_start": TRAIN_START,
        "sealed_test_start": TEST_START,
        "features": FEATURE_FIELDS,
        "label_horizon_sessions": HORIZON,
        "cost_per_fill": str(COST),
        "model": {
            "preprocessing": "StandardScaler",
            "estimator": "LogisticRegression",
            "solver": SOLVER,
            "max_iter": MAX_ITER,
            "threshold": THRESHOLD,
        },
        "runtime": {"python": platform.python_version(), **{
            name: version(name) for name in ("scikit-learn", "numpy", "scipy")
        }},
        "counts": {
            "input_candidates": candidate_count,
            "training_candidates": len(data.samples) + len(data.exclusions),
            "outside_training": candidate_count - len(data.samples) - len(data.exclusions),
            "fitted": len(data.samples),
            "positive": labels[1],
            "negative": labels[0],
            OutcomeSkip.CROSSES_TEST_START.code: exclusions[OutcomeSkip.CROSSES_TEST_START.code],
            OutcomeSkip.INCOMPLETE_HORIZON.code: exclusions[OutcomeSkip.INCOMPLETE_HORIZON.code],
            INSUFFICIENT_HISTORY: exclusions[INSUFFICIENT_HISTORY],
            NONPOSITIVE_ATR: exclusions[NONPOSITIVE_ATR],
            "scored": len(scores),
            "accepted": sum(int(row["ai_accept"]) for row in scores),
        },
        "excluded_from_fit": data.exclusions,
    }


def write_csv(path: Path, fields: Iterable[str], rows: Iterable[Mapping[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(fields), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def publish_outputs(staged: Path, output_dir: Path) -> None:
    with FileLock(output_dir / ".t10.lock", timeout=30):
        backup = staged / "previous"
        backup.mkdir()
        for name in OUTPUT_FILES:
            target = output_dir / name
            if target.is_symlink() or (target.exists() and not target.is_file()):
                raise OSError(f"Output target must be a regular file: {target}")
            if target.exists():
                copy2(target, backup / name)

        replaced = []
        try:
            # Publish the summary last so readers can detect an interrupted run by hash.
            for name in OUTPUT_FILES:
                (staged / name).replace(output_dir / name)
                replaced.append(name)
        except (OSError, KeyboardInterrupt):
            for name in reversed(replaced):
                previous = backup / name
                if previous.exists():
                    previous.replace(output_dir / name)
                else:
                    (output_dir / name).unlink()
            raise


def write_deliverables(
    output_dir: Path, data: TrainingData, scores: list[CsvRow], summary: dict[str, object],
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_dir) as temp_dir:
        staged = Path(temp_dir)
        write_csv(staged / SAMPLES_FILE, (*CANDIDATE_FIELDS, *FEATURE_FIELDS, *OUTCOME_FIELDS),
                  data.samples)
        write_csv(staged / SCORES_FILE, SCORE_FIELDS, scores)
        summary["outputs"] = [fingerprint(staged / name) for name in (SAMPLES_FILE, SCORES_FILE)]
        (staged / SUMMARY_FILE).write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8", newline="\n")
        publish_outputs(staged, output_dir)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=Path, help="Path to a copy of the frozen T07 CSV",
                        default=DATA / "signals" / SNAPSHOT / "T07_candidates.csv")
    parser.add_argument("--bars", type=Path, nargs=2, metavar=("SPY", "GLD"),
                        help="Paths to copies of the frozen T06 CSVs, in SPY then GLD order",
                        default=[MARKET / f"{symbol}_2010_2025.csv" for symbol in INPUT_HASHES])
    parser.add_argument("--output-dir", type=Path, default=DATA / "model" / SNAPSHOT)
    args = parser.parse_args()

    inputs = [args.candidates, *args.bars]
    input_paths = {path.resolve() for path in inputs}
    if any((args.output_dir / name).resolve() in input_paths for name in OUTPUT_FILES):
        parser.error("T10 output files must be separate from the inputs")

    try:
        candidates, candidate_fingerprint = load_frozen_rows(args.candidates, CANDIDATE_HASH,
                                                              CANDIDATE_FIELDS)
        bars, fingerprints = [], [candidate_fingerprint]
        for path, expected_hash in zip(args.bars, INPUT_HASHES.values(), strict=True):
            rows, bar_fingerprint = load_frozen_rows(path, expected_hash, ("symbol", "date", "open", "close"))
            bars.extend(rows)
            fingerprints.append(bar_fingerprint)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    data = build_training_data(candidates, bars)
    scores = fit_and_score(data)
    summary = build_summary(data, scores, len(candidates), fingerprints)
    try:
        write_deliverables(args.output_dir, data, scores, summary)
    except OSError as error:
        parser.error(str(error))
    print(f"Fitted {len(data.samples)} samples and scored {len(scores)} candidates in {args.output_dir}")


if __name__ == "__main__":
    main()
