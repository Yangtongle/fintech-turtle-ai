"""Run the two T09 baselines on the frozen training period."""

import csv
from collections import deque
from decimal import Decimal
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple
from warnings import warn

if __package__:
    from .export_t07_candidates import DATA, INPUT_HASHES, SNAPSHOT
    from .label_t05_candidates import COST, TEST_START, TRAIN_START
else:
    from export_t07_candidates import DATA, INPUT_HASHES, SNAPSHOT
    from label_t05_candidates import COST, TEST_START, TRAIN_START


INITIAL_CASH = Decimal("50000")
RISK_FRACTION = Decimal("0.005")
AI_THRESHOLD = Decimal("0.50")
EXIT_WINDOW = 10
CANDIDATE_HASH = "e94f3ffda3be500a2fdaf081f69011deabc864ae57451a5c66a053ad2f9e57d7"
OUTPUT = DATA / "backtests" / "t09-training"


class Bar(NamedTuple):
    date: str
    open: Decimal | None
    low: Decimal
    close: Decimal


class Fill(NamedTuple):
    strategy: str
    symbol: str
    signal_date: str
    fill_date: str
    side: str
    quantity: int
    fill_price: Decimal
    fee: Decimal
    reason: str


class Valuation(NamedTuple):
    strategy: str
    symbol: str
    date: str
    cash: Decimal
    position_value: Decimal
    equity: Decimal


class Account:
    def __init__(self, strategy, symbol):
        self.strategy = strategy
        self.symbol = symbol
        self.cash = INITIAL_CASH
        self.shares = 0
        self.fills = []
        self.valuations = []
        self.entry_decisions = {}  # signal date -> (shares at decision, buy queued for next open)

    def affordable_shares(self, price):
        return int(self.cash // (price * (1 + COST)))

    def fill(self, signal, day, side, quantity, price, reason):
        gross = price * quantity
        fee = gross * COST
        if side == "buy":
            self.cash -= gross + fee
            self.shares += quantity
        else:
            self.cash += gross - fee
            self.shares -= quantity
        self.fills.append(Fill(self.strategy, self.symbol, signal, day, side,
                               quantity, price, fee, reason))

    def mark_close(self, bar):
        value = self.shares * bar.close
        self.valuations.append(Valuation(self.strategy, self.symbol, bar.date,
                                         self.cash, value, self.cash + value))


def buy_and_hold(symbol, bars):
    account = Account("buy_hold", symbol)
    awaiting_open = True
    for bar in bars:
        if awaiting_open and bar.open is not None:
            quantity = account.affordable_shares(bar.open)
            if quantity:
                account.fill(bar.date, bar.date, "buy", quantity, bar.open, "initial_allocation")
            awaiting_open = False
        account.mark_close(bar)
    return account


def turtle(symbol, bars, candidates, probabilities=None, *, prior_lows=(), record_decisions=False):
    """Simulate one symbol with optional pre-period lows, oldest first."""
    if probabilities is not None:
        for day in candidates:
            p = probabilities.get(day)
            if p is None or not p.is_finite() or not 0 <= p <= 1:
                raise ValueError(f"{symbol} {day}: missing or invalid entry probability")
    account = Account("turtle" if probabilities is None else "turtle_ai", symbol)
    recent_lows = deque(prior_lows, maxlen=EXIT_WINDOW)
    record_decisions = record_decisions or probabilities is not None
    pending_buy = pending_exit = None
    entry_signal = stop = None
    for bar in bars:
        if bar.open is None and (pending_buy or pending_exit):
            warn(f"{symbol} {bar.date}: missing open, canceled pending order")
        if pending_buy and bar.open is not None:
            # Flat since signal close: cash is the signal-day closing equity.
            distance = 2 * candidates[pending_buy]
            risk_size = int((account.cash * RISK_FRACTION) // distance)
            quantity = min(risk_size, account.affordable_shares(bar.open))
            if quantity:
                account.fill(pending_buy, bar.date, "buy", quantity, bar.open, "breakout")
                entry_signal, stop = pending_buy, bar.open - distance
        pending_buy = None

        if account.shares:
            if bar.open is not None and bar.open <= stop:
                account.fill(entry_signal, bar.date, "sell", account.shares, bar.open, "gap_stop")
            elif pending_exit and bar.open is not None:
                account.fill(pending_exit, bar.date, "sell", account.shares, bar.open, "channel_exit")
            elif bar.low <= stop:
                if bar.open is None:
                    raise ValueError(f"{symbol} {bar.date}: missing open, stop fill price unknown")
                account.fill(entry_signal, bar.date, "sell", account.shares, stop, "intraday_stop")
        pending_exit = None

        if account.shares:
            if len(recent_lows) == EXIT_WINDOW and bar.close < min(recent_lows):
                pending_exit = bar.date
        elif bar.date in candidates:
            if probabilities is None or probabilities[bar.date] >= AI_THRESHOLD:
                pending_buy = bar.date
        if record_decisions and bar.date in candidates:
            account.entry_decisions[bar.date] = (account.shares, pending_buy == bar.date)
        recent_lows.append(bar.low)
        account.mark_close(bar)
    return account


def frozen_rows(path, expected_hash):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected_hash:
        raise ValueError(f"{path.name} differs from the reviewed snapshot")
    return csv.DictReader(StringIO(raw.decode("utf-8")))


def training_bars(symbol):
    source = DATA / "market" / SNAPSHOT / f"{symbol}_2010_2025.csv"
    return [Bar(r["date"], Decimal(r["open"]), Decimal(r["low"]), Decimal(r["close"]))
            for r in frozen_rows(source, INPUT_HASHES[symbol]) if TRAIN_START <= r["date"] < TEST_START]


def training_accounts():
    events = frozen_rows(DATA / "signals" / SNAPSHOT / "T07_candidates.csv", CANDIDATE_HASH)
    signals = {symbol: {} for symbol in INPUT_HASHES}
    for event in events:
        day = event["signal_date"]
        if TRAIN_START <= day < TEST_START:
            signals[event["symbol"]][day] = Decimal(event["atr_20"])
    accounts = []
    for symbol in INPUT_HASHES:
        bars = training_bars(symbol)
        accounts.extend((buy_and_hold(symbol, bars), turtle(symbol, bars, signals[symbol])))
    return accounts


def write_table(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(fields)
        for row in rows:
            writer.writerow(format(v, "f") if isinstance(v, Decimal) else v for v in row)


def main():
    accounts = training_accounts()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT) as staging_dir:
        staged = Path(staging_dir)
        for name, row_type, attribute in (("trades.csv", Fill, "fills"),
                                           ("daily_valuation.csv", Valuation, "valuations")):
            rows = (row for account in accounts for row in getattr(account, attribute))
            write_table(staged / name, row_type._fields, rows)
        for path in staged.iterdir():
            path.replace(OUTPUT / path.name)
    for account in accounts:
        print(f"{account.strategy} {account.symbol}: {len(account.fills)} fills, "
              f"{len(account.valuations)} days, final equity {account.valuations[-1].equity:.2f}")


if __name__ == "__main__":
    main()
