"""Export the T12 model from the approved T10 fitting samples as JSON."""

import argparse
import json
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.special import expit

from scripts.label_t05_candidates import candidate_sessions
from scripts.train_t10 import (
    DATA,
    FEATURE_FIELDS,
    SAMPLES_FILE,
    SNAPSHOT,
    THRESHOLD,
    CsvRow,
    candidate_feature_row,
    feature_matrix,
    fit_model,
    load_frozen_rows,
    score_rows,
)

MODEL_DIR = DATA / "model" / SNAPSHOT
MODEL_PATH = MODEL_DIR / "T12_model.json"
SAMPLES_SHA256 = "cdb4d6c2c51946d1f3831cfb2c3b214344064ca4bb38ea4d4455a26a5994a12d"
SCHEMA_VERSION = 1


@dataclass(frozen=True)
class FrozenModel:
    mean: np.ndarray
    scale: np.ndarray
    coefficients: np.ndarray
    intercept: float
    threshold: float

    def score_candidates(
        self, candidates: Iterable[dict[str, str]], bars: Iterable[dict[str, str]],
    ) -> list[CsvRow]:
        """Score candidates using their signal-day features and the frozen parameters."""
        rows = []
        for event, history, index in candidate_sessions(candidates, bars):
            features = candidate_feature_row(event, history, index)
            if isinstance(features, str):
                key = (event["symbol"], event["signal_date"])
                raise ValueError(f"{key}: cannot compute model features ({features})")
            rows.append(features)
        if not rows:
            return []
        matrix = np.asarray(feature_matrix(rows), dtype=float)
        standardized = (matrix - self.mean) / self.scale
        probabilities = expit(standardized @ self.coefficients + self.intercept)
        return score_rows(rows, probabilities, self.threshold)


def load_frozen_model(path: Path = MODEL_PATH) -> FrozenModel:
    artifact = json.loads(path.read_text(encoding="utf-8"))
    if artifact["schema_version"] != SCHEMA_VERSION or artifact["features"] != list(FEATURE_FIELDS):
        raise ValueError(f"{path}: unsupported model schema or feature order")

    mean, scale, coefficients = (
        np.asarray(artifact[field], dtype=float) for field in ("mean", "scale", "coefficients")
    )
    if any(vector.shape != (len(FEATURE_FIELDS),) or not np.isfinite(vector).all()
           for vector in (mean, scale, coefficients)):
        raise ValueError(f"{path}: expected one finite parameter per feature")
    intercept = float(artifact["intercept"])
    threshold = float(artifact["threshold"])
    if (scale <= 0).any() or not np.isfinite(intercept) or not 0 < threshold < 1:
        raise ValueError(f"{path}: invalid scale, intercept or threshold")
    return FrozenModel(mean, scale, coefficients, intercept, threshold)


def export_model() -> dict[str, object]:
    samples, fingerprint = load_frozen_rows(
        MODEL_DIR / SAMPLES_FILE, SAMPLES_SHA256, (*FEATURE_FIELDS, "label"),
    )
    pipeline = fit_model(samples)
    scaler = pipeline.named_steps["standardscaler"]
    regression = pipeline.named_steps["logisticregression"]
    return {
        "schema_version": SCHEMA_VERSION,
        "training_samples": fingerprint,
        "features": list(FEATURE_FIELDS),
        "mean": scaler.mean_.tolist(),
        "scale": scaler.scale_.tolist(),
        "coefficients": regression.coef_[0].tolist(),
        "intercept": float(regression.intercept_[0]),
        "threshold": THRESHOLD,
    }


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    content = json.dumps(export_model(), indent=2, allow_nan=False) + "\n"
    sys.stdout.buffer.write(content.encode("utf-8"))


if __name__ == "__main__":
    main()
