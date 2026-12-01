"""Check score alignment, close-time decisions and the archived training handoff."""

import csv
from collections import Counter, defaultdict
from decimal import Decimal as D
import json
import unittest

from scripts import run_t09_backtest as bt
from scripts import run_t11_training as t11


class TrainingIntegrationTest(unittest.TestCase):
    def test_join_reports_bad_keys_and_scores(self):
        event = dict(symbol="SPY", signal_date="2020-01-02", atr_20="2")
        score = dict(symbol="SPY", signal_date="2020-01-02", p_positive="0.50", ai_accept="1")
        _, probabilities, counts = t11.match_scores([event], [score])
        self.assertEqual(probabilities["SPY"][event["signal_date"]], D("0.50"))
        self.assertEqual(counts["accepted"], 1)
        for candidates, scores, message in (
            ([event, event], [score], "duplicate candidate"), ([event], [score, score], "duplicate score"),
            ([event], [], "missing score"), ([], [score], "score without training candidate"),
            ([event], [dict(score, p_positive="NaN")], "invalid p_positive"),
            ([event], [dict(score, p_positive="1.01")], "invalid p_positive"),
            ([event], [dict(score, ai_accept="0")], "disagrees"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, f"SPY.*2020-01-02.*{message}"):
                t11.match_scores(candidates, scores)

    def test_queued_and_unfilled_reasons(self):
        bars = [bt.Bar(str(i), opening, D(99), D(100))
                for i, opening in enumerate((D(100), D(100), None, D(100), D(100)))]
        signals = {b.date: D(2) for b in bars}
        signals["2"] = D(1000)  # Flat and accepted, but risk budget buys zero shares.
        probabilities = {day: D("0.50") for day in signals}
        probabilities.update({"0": D("0.49"), "3": D("0.49")})
        with self.assertWarnsRegex(UserWarning, "missing open"):
            account = bt.turtle("SPY", bars, signals, probabilities)
        rows = list(t11.decision_rows(account, bars, probabilities))
        self.assertEqual([(r.buy_scheduled, r.outcome) for r in rows], [
            (0, "low_score"), (1, "missing_open"), (1, "zero_quantity"),
            (0, "low_score"), (1, "end_of_period")])
        self.assertTrue(all(r.shares_at_decision == 0 and r.quantity == 0 and not r.fill_date for r in rows))

    def test_reconstruct_all_decisions_from_inputs_and_fills(self):
        data = bt.DATA
        model = data / "model" / bt.SNAPSHOT
        events = t11.read_csv(data / "signals" / bt.SNAPSHOT / "T07_candidates.csv")
        expected_keys = {(r["symbol"], r["signal_date"]) for r in events if r["signal_date"] < "2022"}
        scores = {(r["symbol"], r["signal_date"]): r for r in t11.read_csv(model / "T10_training_scores.csv")}
        decisions = t11.read_csv(t11.OUTPUT / "decisions.csv")
        keys = {(r["symbol"], r["signal_date"]) for r in decisions}
        self.assertEqual((len(decisions), len(keys)), (709, 709))
        self.assertEqual(keys, expected_keys)
        self.assertEqual(keys, scores.keys())
        excluded = json.loads((model / "T10_summary.json").read_text(encoding="utf-8"))["excluded_from_fit"]
        self.assertEqual(len(excluded), 4)
        self.assertTrue(all((r["symbol"], r["signal_date"]) in keys for r in excluded))

        trades = t11.read_csv(t11.OUTPUT / "trades.csv")
        by_fill_date = defaultdict(list)
        buys = {}
        for f in trades:
            by_fill_date[f["symbol"], f["fill_date"]].append(f)
            if f["side"] == "buy":
                buys[f["symbol"], f["signal_date"]] = f
        closing_shares = {}
        next_day = {}
        for symbol in bt.INPUT_HASHES:
            bars = bt.training_bars(symbol)
            next_day.update({(symbol, a.date): b.date for a, b in zip(bars, bars[1:])})
            shares = 0
            for bar in bars:
                for f in by_fill_date[symbol, bar.date]:
                    shares += int(f["quantity"]) * (1 if f["side"] == "buy" else -1)
                closing_shares[symbol, bar.date] = shares
        low = Counter()
        for r in decisions:
            key = r["symbol"], r["signal_date"]
            self.assertEqual(r["p_positive"], scores[key]["p_positive"])
            accepted = D(r["p_positive"]) >= D("0.50")
            self.assertEqual(int(r["ai_accept"]), int(accepted))
            held = closing_shares[key]
            self.assertEqual(int(r["shares_at_decision"]), held)
            self.assertEqual(int(r["buy_scheduled"]), int(held == 0 and accepted))
            if not accepted:
                low[key[0]] += 1
                self.assertGreater(held, 0)
            if key in buys:
                self.assertEqual((r["outcome"], r["fill_date"], r["quantity"]),
                                 ("filled", next_day[key], buys[key]["quantity"]))
                self.assertEqual(r["fill_date"], buys[key]["fill_date"])
            else:
                self.assertEqual((r["outcome"], r["fill_date"], r["quantity"]), ("already_held", "", "0"))
        self.assertEqual(low, {"SPY": 9, "GLD": 47})

    def test_training_baseline_equal_except_strategy(self):
        for name, count in (("trades.csv", 208), ("daily_valuation.csv", 6042)):
            with (bt.OUTPUT / name).open(encoding="utf-8", newline="") as stream:
                header, *rows = csv.reader(stream)
            with (t11.OUTPUT / name).open(encoding="utf-8", newline="") as stream:
                ai_header, *ai = csv.reader(stream)
            self.assertEqual(header, ai_header)
            self.assertEqual(len(ai), count)
            self.assertTrue(all(row[0] == "turtle_ai" for row in ai))
            self.assertEqual([r[1:] for r in rows if r[0] == "turtle"], [r[1:] for r in ai])


if __name__ == "__main__":
    unittest.main()
