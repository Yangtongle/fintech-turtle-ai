"""Exercise T13 boundaries with synthetic sessions before opening the sealed results."""

from datetime import date, timedelta
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.freeze_t12_model import load_frozen_model
from scripts.run_t13_sealed import run_backtest, simulate_symbol
from scripts.score_t13 import score_sealed_candidates


class SealedScoringTest(unittest.TestCase):
    def test_scores_final_signal_from_past_history(self):
        end = date(2025, 12, 31)
        history = [
            dict(symbol="SPY", date=str(end - timedelta(days=offset)), close="100")
            for offset in range(20, 0, -1)
        ] + [dict(symbol="SPY", date=str(end), close="101")]
        training = dict(symbol="SPY", signal_date="2021-12-31", close="101",
                        prior_high_20="100", atr_20="2")
        final = dict(training, signal_date=str(end))
        model = load_frozen_model()

        scores = score_sealed_candidates(model, [training, final], history)
        self.assertEqual(len(scores), 1)
        score = scores[0]
        self.assertEqual(tuple(score), ("symbol", "signal_date", "p_positive", "ai_accept"))
        self.assertEqual((score["symbol"], score["signal_date"]), ("SPY", "2025-12-31"))
        self.assertTrue(0 <= float(score["p_positive"]) <= 1)
        self.assertEqual(score["ai_accept"], int(float(score["p_positive"]) >= 0.5))

        future = dict(symbol="SPY", date="2026-01-02", close="10000")
        self.assertEqual(scores, score_sealed_candidates(model, [training, final], history + [future]))


class SealedBacktestTest(unittest.TestCase):
    def test_strategies_have_independent_decisions_and_stop_at_test_end(self):
        closing_prices = {
            "2021-12-31": "100", "2022-01-03": "101", "2022-01-04": "102",
            "2022-01-05": "103", "2025-12-31": "104", "2026-01-02": "105",
        }
        market = [dict(date=day, open=close, low=close, close=close)
                  for day, close in closing_prices.items()]
        atrs = {"2022-01-03": D(2), "2022-01-04": D(2), "2025-12-31": D(2)}
        probabilities = {"2022-01-03": D("0.49"), "2022-01-04": D("0.49"), "2025-12-31": D("0.50")}

        (hold, rule, ai), decisions = simulate_symbol("SPY", market, atrs, probabilities)
        self.assertEqual([(fill.fill_date, fill.quantity, fill.fee) for fill in hold.fills],
                         [("2022-01-03", 494, D("49.894"))])
        self.assertEqual([(fill.fill_date, fill.quantity) for fill in rule.fills], [("2022-01-04", 62)])
        self.assertEqual(ai.fills, [])
        self.assertEqual(rule.valuations[0].equity, D(50000))
        self.assertEqual(rule.valuations[-1].position_value, D(6448))
        for account in (hold, rule, ai):
            self.assertEqual([row.date for row in account.valuations], list(closing_prices)[1:-1])
        self.assertEqual([(row.rule.outcome, row.ai.outcome, row.ai.buy_scheduled) for row in decisions],
                         [("filled", "low_score", 0), ("already_held", "low_score", 0),
                          ("already_held", "end_of_period", 1)])

    def test_incomplete_score_handoff_leaves_no_run_directory(self):
        with TemporaryDirectory() as directory:
            output = Path(directory) / "first-run"
            scores = Path(directory) / "scores.csv"
            scores.write_text("symbol,signal_date,p_positive,ai_accept\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "expected SHA-256"):
                run_backtest(scores, output, scores_sha256="0" * 64)
            self.assertFalse(output.exists())
            with self.assertRaisesRegex(ValueError, "missing score"):
                run_backtest(scores, output, scores_sha256=sha256(scores.read_bytes()).hexdigest())
            self.assertFalse(output.exists())
