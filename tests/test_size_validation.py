import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from scripts.replication_panel import LATER
from scripts.pool_results import aggregate_paths, paired_closed_losses
from scripts.portfolio_paths import portfolio_returns
from scripts.risk_statistics import paired_block_draw
from scripts.risk_audit import BASE
from scripts.turtle_model import predict_as_of
from scripts.risk_panel import DEVELOPMENT
from scripts.restore_snapshots import expected_files
from scripts.size_panel import FUNDS, load_funds, validate_members
from scripts.size_validation import closed_results, matched_dollars, tally_tiers


needs_snapshots = unittest.skipUnless(
    any((BASE / key).exists() for key in expected_files()),
    "Supplementary ETF data absent. Run python -m scripts.restore_snapshots --archive PATH_TO_ZIP.",
)


class SizeValidationTests(unittest.TestCase):
    def test_panel_is_new_and_locked(self):
        self.assertEqual(len(set(FUNDS)), 24)
        self.assertTrue(set(FUNDS).isdisjoint(DEVELOPMENT + LATER))
        with self.assertRaises(ValueError):
            validate_members(FUNDS[1:] + ("SPY",), ())
        with self.assertRaises(ValueError):
            validate_members(FUNDS[:15], FUNDS[15:])

    @needs_snapshots
    def test_snapshot_preserves_exact_close_high_tie(self):
        raw = load_funds()
        self.assertEqual(tuple(raw), FUNDS)
        row = next(r for r in raw["MBB"] if r["date"] == "2019-12-20")
        self.assertEqual(row["high"], row["close"])
        self.assertEqual(row["high"], "87.5737304688")
        for data in raw.values():
            for r in data:
                lo, op, cl, hi = (float(r[k]) for k in ("low", "open", "close", "high"))
                self.assertTrue(0 < lo <= min(op, cl) <= max(op, cl) <= hi)

    def test_dollar_matching_shrinks_only_the_larger_exposure(self):
        a = matched_dollars({"mid": 120, "payoff": 150}, {"mid": 2., "payoff": 3.})
        self.assertEqual(a["mid"], 2.)
        self.assertAlmostEqual(a["payoff"], 2.4)
        self.assertAlmostEqual(a["diff_pp"], .4)
        b = matched_dollars({"mid": 200, "payoff": 100}, {"mid": -3., "payoff": -.2})
        self.assertAlmostEqual(b["diff_pp"], 1.3)
        with self.assertRaises(ValueError):
            matched_dollars({"mid": 0, "payoff": 1}, {"mid": 3., "payoff": 2.})

    def test_summing_groups_checks_calendar(self):
        x = [dict(date="2021-01-06", equity=500., invested=30.)]
        y = [dict(date="2021-01-06", equity=250., invested=18.)]
        _, totals = aggregate_paths(x, y)
        self.assertEqual(totals["equity"].tolist(), [750.])
        self.assertEqual(totals["invested"].tolist(), [48.])
        y[0]["date"] = "2021-01-07"
        with self.assertRaises(ValueError):
            aggregate_paths(x, y)

    def test_fixed_portfolio_uses_capital_weights_and_checks_both_policies(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, full, gate in (("one", 55000, 48000), ("two", 95000, 105000)):
                (root / name).mkdir()
                (root / name / "daily.csv").write_text(
                    f"model,date,equity\nfull,2022-01-03,{full}\nforest_gate,2022-01-03,{gate}\n",
                    encoding="utf8",
                )
            days, result = portfolio_returns(root, ["one", "two"], funds=3)
            self.assertEqual(days, ["2022-01-03"])
            self.assertAlmostEqual(result["full"][0], 0)
            self.assertAlmostEqual(result["forest_gate"][0], 2)
            other = root / "two/daily.csv"
            other.write_text(other.read_text(encoding="utf8").replace("forest_gate,2022-01-03",
                                                                    "forest_gate,2022-01-04"), encoding="utf8")
            with self.assertRaises(ValueError):
                portfolio_returns(root, ["one", "two"], funds=3)

    def test_fixed_comparison_resamples_identical_dates_and_partial_blocks(self):
        draw = paired_block_draw(17, 5, seed=12, repeats=30)
        base = np.arange(17.)
        np.testing.assert_allclose(draw(base + 3.) - draw(base), np.full(30, 51.))
        with self.assertRaises(ValueError):
            paired_block_draw(5, 6, seed=12)

    def test_loss_threshold_counts_transitions_on_same_trades(self):
        dates = ["2022-01-03", "2022-01-04"]
        orders = [dict(signal_date=dates[0], exit_date=dates[1], pnl_mid=m, pnl_neutral=n,
                       pnl_range=m, pnl_payoff=n, equity_mid=100., equity_neutral=100.,
                       equity_range=100., equity_payoff=100.)
                  for m,n in [(-.6,-.7),(-.6,-.5),(-.4,-.7),(-.6,-.2)]]
        changes = paired_closed_losses(orders, dates, width=2, repeats=8)["neutral"]
        self.assertEqual((changes["base"],changes["count"]), (3,2))
        self.assertEqual((changes["no_longer_above"],changes["newly_above"]), (2,1))
        self.assertEqual(changes["interval_pp"], [-25.,-25.])

    @needs_snapshots
    def test_frozen_fit_on_new_etf(self):
        r = predict_as_of(BASE / "output/model", "IJS", "2022-01-03")
        self.assertEqual(r["budget_payoff"], .005)
        self.assertAlmostEqual(r["budget_neutral"], .0040025076703)
        self.assertAlmostEqual(r["range_blend"], 1.54235837349)

    def test_realized_losses_exclude_terminal_marks(self):
        rows = [{"exit_date": "2021-04-16", "net_usd": v, "pre_equity": 50_000.}
                for v in [-251., -250., 400.]]
        rows.append(dict(exit_date="", net_usd=-900., pre_equity=50_000.))
        r = closed_results(rows)
        self.assertEqual(r["closed"], 3)
        self.assertEqual(r["losses"], 2)
        self.assertEqual(r["loss_gt_50bp"], 1)
        self.assertAlmostEqual(r["mean_loss_bp"], 50.1)

    def test_per_unit_payoff_does_not_depend_on_shares(self):
        rows = [dict(budget_payoff=b, atr=np.float64(1.5), q_mid=q, pnl_mid=-3.*q, exit_date="2021-04-16")
                for b, q in [(.005, 10), (.005, 20), (.0025, 15)]]
        rows.append(dict(budget_payoff=.005, atr=1.5, q_mid=10, pnl_mid=40., exit_date=""))
        levels = tally_tiers(rows)
        self.assertEqual(json.loads(json.dumps(levels)), levels)
        self.assertEqual(levels["high"]["buys"], 3)
        self.assertEqual(levels["high"]["closed"], 2)
        self.assertEqual(levels["high"]["mean_r"], -1.)
        self.assertEqual(levels["low"]["mean_r"], -1.)


if __name__ == "__main__":
    unittest.main()
