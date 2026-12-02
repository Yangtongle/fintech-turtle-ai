import csv
import json
import subprocess
import sys
import unittest
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.freeze_t12_model import load_frozen_model
from scripts.label_t05_candidates import OutcomeSkip, ten_session_outcome

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = "t06-20261130"
CANDIDATES = ROOT / "data" / "signals" / SNAPSHOT / "T07_candidates.csv"
MARKET = ROOT / "data" / "market" / SNAPSHOT


def signal_key(row):
    return row["symbol"], row["signal_date"]


def run_t10(output_dir, *args, expect_failure=False):
    result = subprocess.run(
        [sys.executable, "-m", "scripts.train_t10", "--output-dir", str(output_dir), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode and not expect_failure:
        raise AssertionError(result.stderr)
    return result


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        return reader.fieldnames, list(reader)


class TrainT10Test(unittest.TestCase):
    def test_frozen_model_reproduces_approved_training_scores(self):
        _, candidates = read_csv(CANDIDATES)
        _, spy = read_csv(MARKET / "SPY_2010_2025.csv")
        _, gld = read_csv(MARKET / "GLD_2010_2025.csv")
        _, approved = read_csv(ROOT / "data" / "model" / SNAPSHOT / "T10_training_scores.csv")
        approved_by_key = {signal_key(row): row for row in approved}
        training_candidates = [row for row in candidates if signal_key(row) in approved_by_key]
        training_bars = [row for row in spy + gld if row["date"] < "2022-01-01"]

        actual = load_frozen_model().score_candidates(training_candidates, training_bars)

        self.assertEqual(len(actual), 709)
        self.assertEqual({signal_key(row) for row in actual}, approved_by_key.keys())
        for row in actual:
            expected = approved_by_key[signal_key(row)]
            self.assertAlmostEqual(row["p_positive"], float(expected["p_positive"]), delta=1e-14)
            self.assertEqual(row["ai_accept"], int(expected["ai_accept"]))

    def test_label_allows_training_end_but_excludes_test_day_and_incomplete_window(self):
        first = date(2021, 12, 21)
        history = [
            {"date": (first + timedelta(days=offset)).isoformat(), "open": "999", "close": "1001"}
            for offset in range(12)
        ]

        last_training_exit = ten_session_outcome(history, 0)
        self.assertEqual(last_training_exit["exit_date"], "2021-12-31")
        self.assertEqual(last_training_exit["net_profit_per_share"], 0)
        self.assertEqual(last_training_exit["label"], 0)
        self.assertIs(ten_session_outcome(history, 1), OutcomeSkip.CROSSES_TEST_START)
        self.assertIs(ten_session_outcome(history, 2), OutcomeSkip.INCOMPLETE_HORIZON)

    def test_exports_features_and_ten_session_labels_from_frozen_inputs(self):
        with TemporaryDirectory() as temp:
            output_dir = Path(temp)
            run_t10(output_dir)
            _, samples = read_csv(output_dir / "T10_training_samples.csv")

        self.assertEqual(Counter(row["label"] for row in samples), {"1": 427, "0": 278})
        self.assertTrue(all(row["exit_date"] < "2022-01-01" for row in samples))
        sample = next(
            row for row in samples
            if signal_key(row) == ("SPY", "2018-05-10")
        )
        self.assertEqual(sample["entry_date"], "2018-05-11")
        self.assertEqual(sample["exit_date"], "2018-05-24")
        self.assertEqual(sample["net_profit_per_share"], "0.0836118008011")
        self.assertEqual(sample["label"], "1")
        self.assertAlmostEqual(float(sample["return_20"]), 0.02290063433302007)
        self.assertAlmostEqual(float(sample["breakout_atr"]), 0.19269891287690144)
        self.assertAlmostEqual(float(sample["atr_ratio"]), 0.013734499192412264)

    def test_scores_all_training_candidates_and_reports_cross_period_exclusions(self):
        with TemporaryDirectory() as temp:
            output_dir = Path(temp)
            run_t10(output_dir)
            headers, scores = read_csv(output_dir / "T10_training_scores.csv")
            _, samples = read_csv(output_dir / "T10_training_samples.csv")
            summary = json.loads((output_dir / "T10_summary.json").read_text(encoding="utf-8"))

        _, candidates = read_csv(CANDIDATES)
        training_keys = {signal_key(row) for row in candidates if row["signal_date"] < "2022-01-01"}
        score_keys = {signal_key(row) for row in scores}
        self.assertEqual(headers, ["symbol", "signal_date", "p_positive", "ai_accept"])
        self.assertEqual(len(scores), 709)
        self.assertEqual(score_keys, training_keys)
        self.assertEqual(score_keys - {signal_key(row) for row in samples}, {
            ("SPY", "2021-12-27"), ("GLD", "2021-12-27"),
            ("GLD", "2021-12-30"), ("GLD", "2021-12-31"),
        })
        self.assertEqual(summary["counts"]["positive"], 427)
        self.assertEqual(summary["counts"]["negative"], 278)
        self.assertEqual(summary["counts"]["crosses_test_start"], 4)
        self.assertGreater(len({row["p_positive"] for row in scores}), 1)
        self.assertEqual({row["ai_accept"] for row in scores}, {"0", "1"})
        for row in scores:
            probability = float(row["p_positive"])
            self.assertTrue(0.0 <= probability <= 1.0)
            self.assertEqual(int(row["ai_accept"]), int(probability >= 0.50))

    def test_rejects_changed_frozen_market_data_before_writing(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            path = MARKET / "SPY_2010_2025.csv"
            changed_path = root / path.name
            changed_path.write_bytes(b"".join(
                line for line in path.read_bytes().splitlines(keepends=True)
                if not line.startswith(b"2018-05-14,")
            ))
            output = root / "changed"
            result = run_t10(output, "--bars", str(changed_path),
                             str(MARKET / "GLD_2010_2025.csv"), expect_failure=True)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("differs from the frozen snapshot", result.stderr)
            self.assertFalse(output.exists())

    def test_unwritable_output_target_preserves_prior_samples(self):
        with TemporaryDirectory() as temp:
            output = Path(temp)
            samples = output / "T10_training_samples.csv"
            samples.write_bytes(b"previous output\n")
            (output / "T10_training_scores.csv").mkdir()
            result = run_t10(output, expect_failure=True)

            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(samples.read_bytes(), b"previous output\n")

    def test_t05_sample_still_reproduces_byte_for_byte(self):
        with TemporaryDirectory() as temp:
            output = Path(temp) / "T05_SPY_labeled.csv"
            subprocess.run(
                [sys.executable, "scripts/label_t05_candidates.py", "--output", str(output)],
                cwd=ROOT,
                check=True,
                capture_output=True,
            )
            original = ROOT / "data" / "samples" / "2018H1" / output.name
            self.assertEqual(output.read_bytes(), original.read_bytes())
