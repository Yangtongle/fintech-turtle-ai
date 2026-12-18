"""Paired comparisons for entry-level forecasts and portfolio paths."""

from collections import defaultdict

import numpy as np

from scripts.risk_features import HORIZON, RANGE
from scripts.risk_models import SEED
from scripts.risk_replay import MID, SIZING


def reduction(base, model):
    return 100 * (1 - model / base)


def column(rows, field):
    return np.array([row[field] for row in rows], dtype=float)


def log_errors(records, name):
    return np.abs(np.log(column(records, "range_" + name) / column(records, "target_range")))


def tracking(records, name, field="target_range"):
    actual = 2 * column(records, "q_" + name) * column(records, field)
    target = float(MID) * column(records, "equity_" + name)
    return actual / target


def entry_stats(entries, selected, sizes=SIZING):
    """Enforce the same set of dated entries and complete horizons on every comparison."""
    rows = [r for r in entries if r["target_range"] is not None]
    if not rows:
        raise ValueError("No mature entry forecasts")
    names = [k[6:] for k in rows[0] if k.startswith("range_")]
    losses = {name: float(log_errors(rows, name).mean()) for name in names}
    direct = {}
    for name in names:
        err = column(rows, "range_" + name) / column(rows, "target_range") - 1
        direct[name] = float(np.mean(np.abs(err)))
    summary = {}
    for name in sizes:
        ratio = tracking(rows, name)
        until_exit = tracking(rows, name, "through_exit_range")
        summary[name] = dict(
            mean_abs_deviation=float(np.abs(ratio - 1).mean()),
            root_mean_square_deviation=float(np.sqrt(np.mean((ratio - 1) ** 2))),
            mean_ratio=float(ratio.mean()),
            through_exit_deviation=float(np.abs(until_exit - 1).mean()),
            within_25=int((np.abs(ratio - 1) <= .25).sum()),
            above_125=int((ratio > 1.25).sum()), below_75=int((ratio < .75).sum()),
            above_150=int((ratio > 1.50).sum()),
        )
    return dict(buys=len(entries), matured=len(rows), short_holds=sum(r["sessions_observed"] < HORIZON for r in rows),
                changed_qty=sum(r["q_mid"] != r["q_range"] for r in entries),
                mae_log=losses, mean_abs_pct_error={k: v * 100 for k, v in direct.items()},
                error_reduction_pct=reduction(losses["atr"], losses[selected]),
                tracking=summary,
                tracking_reduction_pct=reduction(summary["mid"]["mean_abs_deviation"],
                                                 summary["range"]["mean_abs_deviation"]))


def by_group(entries, field, selected):
    groups = defaultdict(list)
    for row in entries:
        group = row["symbol"] if field == "symbol" else row["signal_date"][:4]
        groups[group].append(row)
    return {k: entry_stats(group, selected) for k, group in groups.items()}


def daily_scores(panel, symbols, begin, end, forecaster):
    losses = defaultdict(list)
    for symbol in symbols:
        asset = panel[symbol]
        period = slice(begin, end - HORIZON)
        y = np.log(asset.target[period] / asset.atr[period])
        for name, prediction in forecaster.predict(asset.matrix(RANGE)[period]).items():
            losses[name].extend(np.abs(y - prediction))
    return dict(observations=len(losses["atr"]), mae_log={k: float(np.mean(v)) for k, v in losses.items()})


def block_totals(values, width):
    extended = np.concatenate((values, values[:width - 1]))
    prefix = np.r_[0.0, np.cumsum(extended)]
    return prefix[width:] - prefix[:-width]


def paired_block_draw(n, width, seed, repeats=4000):
    """Use the very same sampled blocks for each input series."""
    if not 1 <= width <= n:
        raise ValueError("Block width must be between one and the sample length")
    rng = np.random.default_rng(seed)
    full, remainder = divmod(n, width)
    blocks = rng.integers(0, n, size=(repeats, full))
    extra = rng.integers(0, n, size=repeats)

    def draw(values):
        total = block_totals(values, width)[blocks].sum(axis=1)
        if remainder:
            total += block_totals(values, remainder)[extra]
        return total

    return draw


def bootstrap(entries, curves, dates, selected, width, seed, repeats=4000, extra_sizes=(),
              *, initial_accounts=None):
    """Resample dates jointly. Keep all funds and all entries on the same date together."""
    n = len(dates)
    draw = paired_block_draw(n, width, seed, repeats)

    def interval(values):
        return np.quantile(values, [.025, .975]).tolist()

    rows = [r for r in entries if r["target_range"] is not None]
    locate = {d: i for i, d in enumerate(dates)}
    positions = np.array([locate[r["signal_date"]] for r in rows])

    def paired_gain(left, right):
        left_draw = draw(np.bincount(positions, weights=left, minlength=n))
        right_draw = draw(np.bincount(positions, weights=right, minlength=n))
        valid = left_draw > 0
        return interval(reduction(left_draw[valid], right_draw[valid]))

    intervals = {
        "forecast_gain_pct": paired_gain(log_errors(rows, "atr"), log_errors(rows, selected)),
        "forecast_vs_har_pct": paired_gain(log_errors(rows, "har"), log_errors(rows, selected)),
        "tracking_gain_pct": paired_gain(abs(tracking(rows, "mid") - 1), abs(tracking(rows, "range") - 1)),
    }
    for name in extra_sizes:
        intervals[f"{name}_tracking_gain_pct"] = paired_gain(
            abs(tracking(rows, "mid") - 1), abs(tracking(rows, name) - 1))
        intervals[f"{name}_squared_loss_gain_pct"] = paired_gain(
            (tracking(rows, "mid") - 1) ** 2, (tracking(rows, name) - 1) ** 2)
        x, y = tracking(rows, "mid"), tracking(rows, name)
        counts = draw(np.bincount(positions, minlength=n))
        for key, criterion in (("within25", lambda x: np.abs(x - 1) <= .25),
                               ("above125", lambda x: x > 1.25), ("above150", lambda x: x > 1.5)):
            changes = criterion(y).astype(float) - criterion(x)
            summed = draw(np.bincount(positions, weights=changes, minlength=n))
            keep = counts > 0
            intervals[f"{name}_{key}_change_pp"] = interval(100 * summed[keep] / counts[keep])
    returns = {}
    for model, paths in curves.items():
        total = paths.sum(axis=0)
        accounts = len(paths) if initial_accounts is None else initial_accounts
        log_return = np.diff(np.log(np.r_[50000.0 * accounts, total]))
        returns[model] = np.expm1(draw(log_return)) * 100
    for model in returns:
        ref = "full" if model.endswith("_gate") else "mid"
        intervals[f"{model}_minus_{ref}_pp"] = interval(returns[model] - returns[ref])
    return intervals


def placebo(entries, name, seed, observed, n_funds, repeats=2000, *, risk=False):
    """Shuffle budgets within ETF, recomputing cash, share floors, fees and terminal marks."""
    groups = defaultdict(list)
    for row in entries:
        groups[row["symbol"]].append(row)
    rng = np.random.default_rng(seed)
    totals = np.zeros(repeats)
    abs_loss = np.zeros(repeats + 2)
    mature = 0
    reconstructed, matched = 0., 0.
    for group in groups.values():
        group.sort(key=lambda r: r["signal_date"])
        budgets = column(group, f"budget_{name}")
        shuffled = rng.permuted(np.tile(budgets, (repeats, 1)), axis=1)
        # Two extra paths check the original and the ex post per-fund mean budget.
        all_budgets = np.vstack((shuffled, budgets, np.full(len(group), budgets.mean())))
        cash = np.full(repeats + 2, 50000.)
        for j, event in enumerate(group):
            cost = event["entry_price"] * 1.001
            limit = np.minimum(cash / cost, cash * all_budgets[:, j] / (2 * event["atr"]))
            shares = np.floor(limit)
            if np.any(shares < 1):
                raise ValueError("Placebo changed eligibility")
            if risk and event["target_range"] is not None:
                abs_loss += np.abs(2 * shares * event["target_range"] / (float(MID) * cash) - 1)
                mature += 1
            payoff = event["pnl_mid"] / event["q_mid"]
            cash += shares * payoff
        totals += cash[:-2]
        reconstructed += cash[-2]
        matched += cash[-1]
    idle = (n_funds - len(groups)) * 50000.
    original = n_funds * 50000.
    if abs(reconstructed + idle - observed) > 0.01:
        raise ValueError(f"Reordered-account reconstruction differs for {name}")
    returns = 100 * ((totals + idle) / original - 1)
    result = dict(shuffles=repeats, at_least_observed=int((totals + idle >= observed - 1e-6).sum()),
                  median_pct=float(np.median(returns)), interval_pct=np.quantile(returns, [.025, .975]).tolist(),
                  average_budget_pct=100 * ((matched + idle) / original - 1))
    if risk:
        losses = abs_loss / mature
        rows = [r for r in entries if r["target_range"] is not None]
        np.testing.assert_allclose(losses[-2], np.mean(np.abs(tracking(rows, name)-1)), atol=1e-10, rtol=0.)
        result["tracking"] = dict(observed=float(losses[-2]), matched_constant=float(losses[-1]),
                                  median=float(np.median(losses[:-2])),
                                  interval=np.quantile(losses[:-2], [.025, .975]).tolist(),
                                  at_least_as_good=int((losses[:-2] <= losses[-2] + 1e-10).sum()))
    return result


def summarize(panel, symbols, begin, end, model, selected, records, curves):
    entries = records["entries"]
    days = panel["SPY"].dates[begin:end]
    seed = SEED + int(days[0][:4])
    prices = {r["model"]: r["ending_equity"] for r in records["metrics"]}
    return dict(
        scores=entry_stats(entries, selected),
        daily=daily_scores(panel, symbols, begin, end, model),
        funds=by_group(entries, "symbol", selected),
        years=by_group(entries, "year", selected),
        intervals={str(width): bootstrap(entries, curves, days, selected, width, seed)
                   for width in (5, 20, 60)},
        shuffled={k: placebo(entries, k, seed, prices[k], len(symbols))
                  for k in ("range", "payoff", "mix", "cheap", "forecast_cheap")},
    )
