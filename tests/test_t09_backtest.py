"""T08 hand calculation and execution boundaries for the T09 engine."""

from decimal import Decimal as D
import unittest

from scripts.export_t07_candidates import breakout_candidates
from scripts.run_t09_backtest import Bar, buy_and_hold, turtle


def bar(day, open_price, low, close):
    return Bar(day, None if open_price is None else D(open_price), D(low), D(close))


class TrainingBacktestTest(unittest.TestCase):
    def test_t08_accept_and_reject(self):
        # Twenty prior highs of 99 and true ranges of 2 give the T08 signal at t.
        history = [bar(f"t-{i}", 98, 97, 98) for i in range(20, 0, -1)]
        bars = history + [bar("t", 99, 98, 100), bar("t+1", 101, 99, 100), bar("u", 95, 94, 95)]
        highs = [99] * 20 + [100, 101, 95]
        rows = [dict(symbol="SPY", date=b.date, high=str(high), low=str(b.low), close=str(b.close))
                for b, high in zip(bars, highs)]
        signals = {r["signal_date"]: D(r["atr_20"]) for r in breakout_candidates(rows)}
        self.assertEqual(signals, {"t": D(2)})
        expected = [
            ("t", "t+1", "buy", 62, D(101), D("6.262"), "breakout"),
            ("t", "u", "sell", 62, D(95), D("5.890"), "gap_stop"),
        ]
        for probability in ("0.54", "0.49", "0.50"):
            accounts = (turtle("SPY", bars, signals),
                        turtle("SPY", bars, signals, {"t": D(probability)}))
            for account in accounts:
                with self.subTest(probability=probability, strategy=account.strategy):
                    rejected = account.strategy == "turtle_ai" and probability == "0.49"
                    self.assertEqual([f[2:] for f in account.fills], [] if rejected else expected)
                    buy_day = account.valuations[-2]
                    self.assertEqual(buy_day.cash, D(50000) if rejected else D("43731.738"))
                    self.assertEqual(buy_day.position_value, 0 if rejected else 6200)
                    end = account.valuations[-1]
                    self.assertEqual(end.position_value, 0)
                    self.assertEqual(end.cash, end.equity)
                    self.assertEqual(end.equity, D(50000) if rejected else D("49615.848"))

        # With an open above 97, the T08 position exits exactly when the low reaches 97.
        touch = turtle("SPY", bars[:-1] + [bar("u", 100, 97, 100)], signals)
        self.assertEqual((touch.fills[-1].fill_price, touch.fills[-1].reason),
                         (D(97), "intraday_stop"))
        above = turtle("SPY", bars[:-1] + [bar("u", 100, "97.01", 100)], signals)
        self.assertEqual((len(above.fills), above.shares), (1, 62))

    def test_entry_day_stop_and_cash_cap(self):
        bars = [bar("a", 100, 99, 100), bar("b", 101, "100.98", 101)]
        account = turtle("SPY", bars, {"a": D("0.01")})
        self.assertEqual([(f.quantity, f.fill_price, f.reason) for f in account.fills],
                         [(494, D(101), "breakout"), (494, D("100.98"), "intraday_stop")])
        self.assertGreater(account.cash, 0)

    def test_channel_equality_and_next_open_exit(self):
        history = [bar(str(i), 100, 98, 100) for i in range(10)]
        bars = history + [bar("entry", 100, 98, 98), bar("signal", 99, 96, 97)]
        signals = {"9": D(10)}
        for opening, reason, signal in ((96, "channel_exit", "signal"), (79, "gap_stop", "9")):
            account = turtle("GLD", bars + [bar("exit", opening, 78, 96)], signals)
            self.assertEqual(len(account.fills), 2)
            self.assertEqual(account.fills[-1][2:5], (signal, "exit", "sell"))
            self.assertEqual((account.fills[-1].fill_price, account.fills[-1].reason),
                             (D(opening), reason))

    def test_warmup_lows_enable_early_exit_without_carrying_an_account(self):
        bars = [bar("first", 100, 99, 101), bar("entry", 100, 96, 97),
                bar("exit", 96, 95, 96)]
        account = turtle("GLD", bars, {"first": D(10)}, prior_lows=[D(98)] * 10,
                         record_decisions=True)
        self.assertEqual(account.strategy, "turtle")
        self.assertEqual([value.date for value in account.valuations], ["first", "entry", "exit"])
        self.assertEqual(account.valuations[0].equity, D(50000))
        self.assertEqual(account.entry_decisions, {"first": (0, True)})
        self.assertEqual([fill[2:] for fill in account.fills], [
            ("first", "entry", "buy", 12, D(100), D("1.200"), "breakout"),
            ("entry", "exit", "sell", 12, D(96), D("1.152"), "channel_exit"),
        ])

    def test_missing_open_and_period_end(self):
        bars = [bar("a", 100, 99, 100), bar("b", None, 99, 100), bar("c", 100, 99, 100)]
        with self.assertWarnsRegex(UserWarning, "canceled pending order"):
            account = turtle("GLD", bars, {"a": D(2), "c": D(2)})
        self.assertFalse(account.fills)
        self.assertEqual(len(account.valuations), 3)
        hold = buy_and_hold("GLD", bars[1:])
        self.assertEqual([(f.fill_date, f.quantity) for f in hold.fills], [("c", 499)])
        self.assertEqual(hold.valuations[-1].position_value, 49900)


if __name__ == "__main__":
    unittest.main()
