"""Close-of-session features and matured labels for the extended Turtle study."""

from dataclasses import dataclass
from decimal import Decimal

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from scripts import run_t09_backtest as engine
from scripts.export_t07_candidates import breakout_candidates


HORIZON = 5
WARMUP = 252
HAR = ("range1", "range5", "range22")
ORIGINAL = ("return20", "breakout", "atr_pct")
RANGE = (
    "range1", "range3", "range5", "range10", "range22", "range63", "range126", "range252",
    "atr_pct", "gap", "abs_gap5", "abs_gap22", "intraday", "std5", "std22", "std63",
    "move1", "move5", "move20", "move63", "dd22", "dd63", "dd252", "close_location",
    "market_move1", "market_move5", "market_range5", "market_atr_pct", "market_dd63",
)
PAYOFF = ORIGINAL + (
    "fee_r", "move1", "move5", "move63", "move126", "move252", "dd252",
    "range5", "range22", "range63", "range252", "close_location", "gap",
    "market_move5", "market_move63", "market_dd63", "market_range5",
)


def lag(values, n):
    result = np.full(len(values), np.nan)
    result[n:] = values[:-n]
    return result


def rolling(values, n, function=np.mean):
    result = np.full(len(values), np.nan)
    result[n - 1:] = function(sliding_window_view(values, n), axis=1)
    return result


def forward_range(tr):
    """Label at t uses exactly t+1 through t+5. Trailing rows cannot have this label."""
    target = np.full(len(tr), np.nan)
    target[:-HORIZON] = sliding_window_view(tr[1:], HORIZON).mean(axis=1)
    return target


def compute_features(rows):
    op, high, low, close = (np.array([float(r[field]) for r in rows])
                            for field in ("open", "high", "low", "close"))
    prev = lag(close, 1)
    tr = np.maximum(high, prev) - np.minimum(low, prev)
    atr = np.full(len(rows), np.nan)
    atr[20] = tr[1:21].mean()
    for i in range(21, len(rows)):
        atr[i] = (19 * atr[i - 1] + tr[i]) / 20
    gap = op - prev
    dr = close / prev - 1
    features = {
        "atr_pct": atr / close,
        "fee_r": float(engine.COST) * close / atr,
        "return20": close / lag(close, 20) - 1,
        "breakout": (close - lag(rolling(high, 20, np.max), 1)) / atr,
        "gap": gap / atr,
        "intraday": (close - op) / atr,
        "close_location": (close - low) / np.maximum(high - low, close * 1e-10),
    }
    for n in (1, 3, 5, 10, 22, 63, 126, 252):
        features[f"range{n}"] = np.log(np.maximum(rolling(tr, n) / atr, 1e-6))
    for n in (1, 5, 20, 63, 126, 252):
        features[f"move{n}"] = (close - lag(close, n)) / (np.sqrt(n) * atr)
    for n in (22, 63, 252):
        features[f"dd{n}"] = (close - rolling(high, n, np.max)) / atr
    for n in (5, 22):
        features[f"abs_gap{n}"] = rolling(np.abs(gap), n) / atr
    for n in (5, 22, 63):
        features[f"std{n}"] = rolling(dr, n, np.std) * close / atr
    return features, tr, atr


@dataclass
class Instrument:
    symbol: str
    dates: list[str]
    index: dict[str, int]
    bars: list[engine.Bar]
    signals: dict[str, Decimal]
    features: dict[str, np.ndarray]
    tr: np.ndarray
    atr: np.ndarray
    target: np.ndarray

    def matrix(self, fields):
        return np.column_stack([self.features[k] for k in fields])

    def segment(self, begin, end):
        days = self.bars[begin:end]
        events = {date: atr for date, atr in self.signals.items() if begin <= self.index[date] < end}
        prior = [bar.low for bar in self.bars[max(0, begin - engine.EXIT_WINDOW):begin]]
        return days, events, prior


def build_panel(data):
    """All instruments share the SPY trading calendar, including market-context features."""
    dates = [row["date"] for row in data["SPY"]]
    if dates != sorted(set(dates)):
        raise ValueError("Calendar must have unique increasing dates")
    index = {d: i for i, d in enumerate(dates)}
    context, _, _ = compute_features(data["SPY"])
    panel = {}
    for symbol, rows in data.items():
        if [r["date"] for r in rows] != dates or any(r["symbol"] != symbol for r in rows):
            raise ValueError(f"Unexpected calendar or identity for {symbol}")
        fields, tr, atr = compute_features(rows)
        for name in ("move1", "move5", "move63", "range5", "atr_pct", "dd63"):
            fields[f"market_{name}"] = context[name]
        if not all(np.isfinite(values[WARMUP:]).all() for values in fields.values()):
            raise ValueError(f"Invalid feature on {symbol}")
        bars = [engine.Bar(r["date"], Decimal(r["open"]), Decimal(r["low"]), Decimal(r["close"]))
                for r in rows]
        signals = {r["signal_date"]: Decimal(r["atr_20"]) for r in breakout_candidates(rows)}
        for day, frozen in signals.items():
            if abs(float(frozen) - atr[index[day]]) > 1e-8:
                raise ValueError(f"{symbol} {day}: ATR disagrees with T07")
        panel[symbol] = Instrument(symbol, dates, index, bars, signals, fields, tr, atr, forward_range(tr))
    return panel


def range_training(panel, symbols, cutoff):
    """Cutoff is exclusive. A final training signal needs five strictly earlier outcomes."""
    inputs, labels = [], []
    selection = slice(WARMUP, cutoff - HORIZON)
    for symbol in symbols:
        asset = panel[symbol]
        inputs.append(asset.matrix(RANGE)[selection])
        labels.append(np.log(asset.target[selection] / asset.atr[selection]))
    return np.vstack(inputs), np.concatenate(labels)


def completed_trades(asset, begin, end):
    """Pair fills in chronological order since a channel sell carries its own signal date."""
    bars, signals, prior = asset.segment(begin, end)
    base = engine.turtle(asset.symbol, bars, signals, prior_lows=prior)
    entry = None
    for fill in base.fills:
        if fill.side == "buy":
            if entry is not None:
                raise ValueError("Unexpected second entry")
            entry = fill
            continue
        if entry is None or fill.quantity != entry.quantity:
            raise ValueError("Unpaired exit")
        initial_risk = 2 * signals[entry.signal_date] * entry.quantity
        pnl = (fill.fill_price - entry.fill_price) * entry.quantity - entry.fee - fill.fee
        i = asset.index[entry.signal_date]
        if i >= WARMUP:
            yield i, float(pnl / initial_risk)
        entry = None


def payoff_training(panel, symbols, cutoff):
    inputs, labels = [], []
    for symbol in symbols:
        asset = panel[symbol]
        matrix = asset.matrix(PAYOFF)
        for i, outcome in completed_trades(asset, 0, cutoff):
            inputs.append(matrix[i])
            labels.append(outcome)
    return np.vstack(inputs), np.asarray(labels)
