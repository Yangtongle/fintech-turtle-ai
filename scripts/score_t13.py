"""Score T13 candidates using the committed T12 model and frozen market inputs."""

import argparse
import csv
import json
from collections.abc import Iterable
from hashlib import sha256
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import run_t09_backtest as backtest
from scripts.freeze_t12_model import FrozenModel, load_frozen_model
from scripts.run_t11_training import match_period_scores
from scripts.t13_inputs import MODEL_FILE, MODEL_HASH, Row, in_sealed_period, load_inputs, score_counts
from scripts.train_t10 import CsvRow, SCORE_FIELDS, write_csv


def score_sealed_candidates(
    model: FrozenModel, candidates: Iterable[Row], market: Iterable[Row],
) -> list[CsvRow]:
    if model.threshold != float(backtest.AI_THRESHOLD):
        raise ValueError("The frozen model and backtest thresholds disagree")
    return model.score_candidates(
        (row for row in candidates if in_sealed_period(row["signal_date"])), market,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New CSV path for the sealed scores")
    args = parser.parse_args()
    market, candidates = load_inputs()
    model = load_frozen_model(MODEL_FILE, expected_sha256=MODEL_HASH)
    scores = score_sealed_candidates(model, candidates, chain.from_iterable(market.values()))
    output: Path = args.output
    with TemporaryDirectory(dir=output.parent) as directory:
        staged = Path(directory) / "scores.csv"
        write_csv(staged, SCORE_FIELDS, scores)
        with staged.open(encoding="utf-8", newline="") as stream:
            _, probabilities, _ = match_period_scores(candidates, csv.DictReader(stream), period="sealed")
        digest = sha256(staged.read_bytes()).hexdigest()
        output.hardlink_to(staged)
    print(json.dumps({"scores_sha256": digest, "by_symbol": score_counts(probabilities)}, indent=2))


if __name__ == "__main__":
    main()
