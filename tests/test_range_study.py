import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from scripts.risk_features import (
    HORIZON, PAYOFF, RANGE, WARMUP, build_panel, forward_range, payoff_training, range_training,
)
from scripts.risk_panel import DEVELOPMENT, TRANSFER, read_panel
from scripts.replication_panel import LATER, expected_dates
from scripts.risk_audit import BASE, price_signal
from scripts.risk_controls import capital_match
from scripts.risk_mechanism import FAMILIES
from scripts.risk_replay import HIGH, LOW, MID, risk_budget
from scripts.risk_sizing import budget_scale
from scripts.risk_statistics import block_totals
from scripts.turtle_model import leaf, predict_as_of


class RiskStudyTests(unittest.TestCase):
    def test_horizon_is_strictly_forward(self):
        values = np.array([999., 1., 2., 3., 4., 5., 11.])
        result = forward_range(values)
        np.testing.assert_allclose(result[:2], [3., 5.])
        self.assertTrue(np.isnan(result[2:]).all())

    def test_changing_future_ohlc_cannot_change_inputs_or_fitting(self):
        raw = read_panel(("SPY", "GLD"))
        sample = {s: rows[:1000] for s, rows in raw.items()}
        cutoff = 950
        original = build_panel(sample)
        for rows in sample.values():
            for row in rows[cutoff:]:
                for field in ("open", "high", "low", "close"):
                    row[field] = str(2 * float(row[field]))
        altered = build_panel(sample)
        for symbol in sample:
            for fields in (RANGE, PAYOFF):
                np.testing.assert_array_equal(original[symbol].matrix(fields)[:cutoff],
                                              altered[symbol].matrix(fields)[:cutoff])
            self.assertNotEqual(original[symbol].target[cutoff - 1], altered[symbol].target[cutoff - 1])
            old = {d: a for d, a in original[symbol].signals.items() if d < original[symbol].dates[cutoff]}
            new = {d: a for d, a in altered[symbol].signals.items() if d < original[symbol].dates[cutoff]}
            self.assertEqual(old, new)
        for fit in (range_training, payoff_training):
            x, y = fit(original, sample, cutoff)
            u, v = fit(altered, sample, cutoff)
            np.testing.assert_array_equal(x, u)
            np.testing.assert_array_equal(y, v)
            if fit == range_training:
                self.assertEqual(len(y), len(sample) * (cutoff - WARMUP - HORIZON))

    def test_sample_split(self):
        self.assertEqual(len(set(DEVELOPMENT)), 12)
        self.assertEqual(len(set(TRANSFER)), 16)
        self.assertFalse(set(DEVELOPMENT).intersection(TRANSFER))

    def test_inverse_budget_clipping(self):
        self.assertEqual(risk_budget(0.), MID)
        self.assertEqual(risk_budget(np.log(2)), LOW)
        self.assertEqual(risk_budget(np.log(.3)), HIGH)
        self.assertGreater(risk_budget(-.10), MID)
        self.assertLess(risk_budget(.10), MID)

    def test_circular_blocks(self):
        x = np.array([1., 2., 3., 4.])
        np.testing.assert_array_equal(block_totals(x, 1), x)
        np.testing.assert_array_equal(block_totals(x, 3), [6., 9., 8., 7.])
        np.testing.assert_array_equal(block_totals(x, 4), [10.] * 4)

    def test_feature_ablation_is_a_partition(self):
        self.assertCountEqual([f for group in FAMILIES.values() for f in group], RANGE)

    def test_second_panel_and_calendar(self):
        self.assertEqual(len(set(LATER)), 36)
        self.assertFalse(set(LATER) & set(DEVELOPMENT))
        sessions = expected_dates()
        self.assertEqual(sessions[4024], "2026-01-02")
        self.assertEqual(sessions[-1], "2026-11-30")
        self.assertNotIn("2026-11-26", sessions)
        self.assertIn("2026-11-27", sessions)
        self.assertEqual(len(sessions), 4253)

    def test_budget_calibration_handles_both_caps(self):
        ratios = np.array([.15, .38, .85, .9, 1., 1.1, 2.7])
        scale = budget_scale(ratios)
        budgets = np.clip(.00375 / (scale*ratios), .0025, .005)
        self.assertAlmostEqual(float(budgets.mean()), .00375)
        self.assertEqual(budgets.min(), .0025)
        self.assertEqual(budgets.max(), .005)

    def test_gap_precedes_pending_exit(self):
        op = [100.]*14
        op[13] = 88.
        lows = [99.]*12+[96.,85.]
        cl = [100.]*12+[97.,89.]
        trade = price_signal(11, op, lows, cl, 10., {})
        self.assertEqual((trade.reason, trade.sell), ("gap_stop", 88.))
        op[13] = 97.
        trade = price_signal(11, op, lows, cl, 10., {})
        self.assertEqual((trade.reason, trade.sell), ("channel_exit", 97.))

    def test_entry_day_exit_and_terminal_mark(self):
        trade = price_signal(10, [100.]*12, [99.]*11+[91.], [100.]*12, 5., {})
        self.assertEqual((trade.reason, trade.end, trade.sell), ("intraday_stop", 11, 95.))
        trade = price_signal(10, [100.]*12, [99.]*12, [100.]*11+[103.], 5., {})
        self.assertEqual((trade.reason, trade.end, trade.sell), ("marked_open", 12, 103.))

    def test_cash_matching_has_no_leverage(self):
        self.assertIsNone(capital_match([110.], [55.], 100., 51.))
        result = capital_match([110.], [55.], 100., 25.)
        self.assertAlmostEqual(result["mean_capital_pct"], 25.)
        self.assertAlmostEqual(result["invested_weight"], 25 / 52.5)

    def test_frozen_tree_threshold_tie_goes_left(self):
        tree = [[0, .5, 1, 2], [-1.], [2.]]
        self.assertEqual(leaf(tree, [.5]), -1.)
        self.assertEqual(leaf(tree, [.51]), 2.)
        with self.assertRaises(ValueError):
            leaf([[0, .5, 0, 0]], [.5])

    def test_archived_example_uses_prefix_and_account_state(self):
        model = BASE / "output" / "model"
        a = predict_as_of(model, "SPY", "2022-03-22")
        b = predict_as_of(model, "SPY", "2022-03-25")
        c = predict_as_of(model, "SPY", "2022-03-25", occupied=True)
        self.assertAlmostEqual(a["predicted_r"], -.1659549691)
        self.assertEqual(a["entry_action"], "skip")
        self.assertAlmostEqual(b["predicted_r"], .1231567693)
        self.assertEqual(b["entry_action"], "eligible_next_open")
        self.assertEqual(c["entry_action"], "already_held")
        self.assertEqual(b["predicted_r"], c["predicted_r"])
        with self.assertRaises(ValueError):
            predict_as_of(model, "SPY", "2021-12-31")

    def test_modified_snapshot_rejected(self):
        with TemporaryDirectory() as folder:
            target = Path(folder)
            original = BASE / "output" / "model"
            (target / "manifest.json").write_bytes((original / "manifest.json").read_bytes())
            (target / "turtle-2021.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
                predict_as_of(target, "SPY", "2022-03-22")


if __name__ == "__main__":
    unittest.main()
