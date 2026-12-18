"""Retrospective entry-filter study. Run from the repository root with -m scripts.entry_study."""

import argparse
import csv
import json
from collections import defaultdict
from decimal import Decimal
from itertools import chain
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from scripts import run_t09_backtest as engine
from scripts import train_t10 as learning
from scripts.label_t05_candidates import candidate_sessions, ten_session_outcome
from scripts.run_t13_sealed import METRIC_FIELDS, portfolio_metrics
from scripts.t13_inputs import CANDIDATES_FILE, DATA, load_inputs


WINDOWS = ((2016, 2018), (2019, 2021), (2022, 2025))
ARCHIVE = DATA / "backtests" / "t13-sealed" / "first-run"
SCORE_HASH = "4f33e6ff6a07f958c49eb8765f19958e2b7826623e5eefda4eb5f8a3614b5244"
METRIC_HASH = "d0589b6d206c980fbbfbee6a194c14a81f3f9e8e3c2bdbe03f19852fd648a2f5"
SEED = 20261218
REPEATS = 500


def key(row):
    return row["symbol"], row["signal_date"]


def get_features(market, events):
    rows = []
    for event, history, index in candidate_sessions(events, chain.from_iterable(market.values())):
        row = learning.candidate_feature_row(event, history, index)
        if isinstance(row, str):
            raise ValueError(f"{key(event)}: {row}")
        row["atr"] = Decimal(event["atr_20"])
        rows.append(row)
    return rows


def prepare_period(market, features, start, end):
    inputs = {}
    for symbol, history in market.items():
        lows = [Decimal(row["low"]) for row in history if row["date"] < start]
        bars = [engine.Bar(row["date"], Decimal(row["open"]), Decimal(row["low"]), Decimal(row["close"]))
                for row in history if start <= row["date"] <= end]
        atr = {row["signal_date"]: row["atr"] for row in features
               if row["symbol"] == symbol and start <= row["signal_date"] <= end}
        inputs[symbol] = bars, atr, lows[-engine.EXIT_WINDOW:]
    return inputs


def replay(inputs, accepted=None):
    accounts = []
    for symbol, (bars, atr, prior) in inputs.items():
        # The archive engine accepts probabilities. Encode the already decided action as 0 or 1.
        gate = None if accepted is None else {day: Decimal(int(accepted[symbol, day])) for day in atr}
        accounts.append(engine.turtle(symbol, bars, atr, gate, prior_lows=prior, record_decisions=True))
    return accounts


def closed_returns(accounts, features):
    """Pair actual fills, including channel exits whose signal date is the exit trigger."""
    atr = {key(row): row["atr"] for row in features}
    returns = {}
    for account in accounts:
        entry = None
        for fill in account.fills:
            if fill.side == "buy":
                if entry is not None:
                    raise ValueError("Overlapping positions")
                entry = fill
                continue
            if entry is None or entry.quantity != fill.quantity:
                raise ValueError("Unpaired exit")
            event = (account.symbol, entry.signal_date)
            net = (fill.fill_price - entry.fill_price) * entry.quantity - entry.fee - fill.fee
            returns[event] = float(net / (2 * atr[event] * entry.quantity))
            entry = None
    return returns


def train_sets(market, events, features, start):
    # Both the feature histories and the baseline path stop before this fold.
    history = [r for r in chain.from_iterable(market.values()) if r["date"] < start]
    earlier = [r for r in events if r["signal_date"] < start]
    training = [r for r in features if r["signal_date"] < start]
    lookup = {key(row): row for row in training}
    inputs = prepare_period(market, training, "2010-01-01", max(r["date"] for r in history))
    baseline = replay(inputs)
    eligible = {(a.symbol, day) for a in baseline for day, (shares, _) in a.entry_decisions.items()
                if shares == 0}
    all_ten = []
    for event, bars, index in candidate_sessions(earlier, history):
        outcome = ten_session_outcome(bars, index)
        if isinstance(outcome, dict):
            all_ten.append(dict(lookup[key(event)], label=outcome["label"]))
    flat_ten = [row for row in all_ten if key(row) in eligible]
    realized = closed_returns(baseline, training)
    closed = [dict(lookup[k], label=int(value > 0), risk_return=value) for k, value in realized.items()]
    common = [r for r in flat_ten if key(r) in realized]
    info = dict(all_ten=len(all_ten), eligible_ten=len(flat_ten), closed=len(closed),
                wins=sum(r["label"] for r in closed), common=len(common),
                sign_disagreements=sum(r["label"] != int(realized[key(r)] > 0) for r in common),
                mean_r=float(np.mean(list(realized.values()))))
    return all_ten, flat_ten, closed, info


def score_models(training, testing, first):
    all_ten, flat_ten, closed, info = training
    x = learning.feature_matrix(testing)
    scores = {}
    for name, samples in (("original", all_ten), ("flat10", flat_ten), ("exit", closed)):
        scores[name] = learning.fit_model(samples).predict_proba(x)[:, 1]
    if first == 2022:
        archived = {key(r): float(r["p_positive"]) for r in engine.frozen_rows(ARCHIVE / "scores.csv", SCORE_HASH)}
        old = np.array([archived[key(r)] for r in testing])
        np.testing.assert_allclose(old, scores["original"], atol=1e-10, rtol=0)
        np.testing.assert_array_equal(old >= 0.5, scores["original"] >= 0.5)
        scores["original"] = old
        if (info["all_ten"], info["eligible_ten"], len(old)) != (705, 103, 262):
            raise ValueError("Training or evaluation sample changed")
    ridge = make_pipeline(StandardScaler(), Ridge(alpha=10.0))
    ridge.fit(learning.feature_matrix(closed), [r["risk_return"] for r in closed])
    scores["ridge"] = ridge.predict(x)
    median = float(np.median(ridge.predict(learning.feature_matrix(closed))))
    by_event = {name: {key(r): float(p) for r, p in zip(testing, values, strict=True)}
                for name, values in scores.items()}
    return by_event, median


def metrics(accounts):
    row = dict(zip(METRIC_FIELDS, portfolio_metrics(accounts), strict=True))
    return {name: float(val) if isinstance(val, Decimal) else val for name, val in row.items()}


def inspect_policy(inputs, test, name, scores, period, records):
    gate = None
    if scores is not None:
        gate = {k: v > 0 if name == "ridge" else v >= 0.5 for k, v in scores.items()}
    accounts = replay(inputs, gate)
    summary = metrics(accounts)
    summary["asset_return_pct"] = {a.symbol: metrics([a])["cumulative_return_pct"] for a in accounts}
    decisions = {(a.symbol, day): state for a in accounts for day, state in a.entry_decisions.items()}
    entries = {(a.symbol, f.signal_date) for a in accounts for f in a.fills if f.side == "buy"}
    vetoes = 0
    for event in test:
        k = key(event)
        shares, scheduled = decisions[k]
        allow = gate is None or gate[k]
        if scheduled != (shares == 0 and allow):
            raise ValueError(f"Unexpected action for {name} {k}")
        vetoes += int(shares == 0 and not allow)
        records.append(dict(period=period, model=name, symbol=k[0], signal_date=k[1],
                            score="" if scores is None else scores[k], pass_gate=int(allow),
                            shares=shares, scheduled=int(scheduled), bought=int(k in entries)))
    summary["flat_vetoes"] = vetoes
    summary["low_scores"] = 0 if gate is None else sum(not v for v in gate.values())
    return summary, accounts, gate, entries


def random_comparison(inputs, gate, observed, seed):
    """Conditional placebo. Preserve counts by instrument and year, not actual fills."""
    rng = Random(seed)
    groups = defaultdict(list)
    for k in gate:
        groups[k[0], k[1][:4]].append(k)
    returns = []
    for _ in range(REPEATS):
        shuffled = {}
        for keys in groups.values():
            actions = [gate[k] for k in keys]
            rng.shuffle(actions)
            shuffled.update(zip(keys, actions, strict=True))
        returns.append(metrics(replay(inputs, shuffled))["cumulative_return_pct"])
    return dict(repetitions=REPEATS, seed=seed, median_pct=float(np.median(returns)),
                interval_pct=np.quantile(returns, [0.05, 0.95]).tolist(),
                at_least_observed=sum(value >= observed for value in returns))


def paired_interval(base, alternative, rng):
    # Re-sample the same circular blocks of paired portfolio returns.
    def daily(accounts):
        values = [100000.0] + [float(sum(v.equity for v in day))
                               for day in zip(*(a.valuations for a in accounts), strict=True)]
        return np.diff(values) / values[:-1]

    left, right = daily(base), daily(alternative)
    n = len(left)
    differences = []
    for _ in range(20):
        starts = rng.integers(0, n, size=(100, (n + 19) // 20, 1))
        indices = ((starts + np.arange(20)) % n).reshape(100, -1)[:, :n]
        differences.extend(100 * (np.prod(1 + right[indices], axis=1) - np.prod(1 + left[indices], axis=1)))
    return np.quantile(differences, [0.025, 0.975]).tolist()


def resize(inputs, reference, budgets, *, mark=True):
    """Fixed entry and exit prices allow exact resizing if every entry remains affordable."""
    accounts = []
    for source in reference:
        symbol = source.symbol
        bars, atr, _ = inputs[symbol]
        target = engine.Account("sizing", symbol)
        fills = defaultdict(list)
        for fill in source.fills:
            fills[fill.fill_date].append(fill)
        for bar in bars:
            for fill in fills.get(bar.date, ()):
                size = target.shares
                if fill.side == "buy":
                    risk = target.cash * budgets[symbol, fill.signal_date]
                    size = min(int(risk // (2 * atr[fill.signal_date])), target.affordable_shares(fill.fill_price))
                    if target.shares or size < 1:
                        raise ValueError("Sizing changed entry eligibility, full replay required")
                target.fill(fill.signal_date, bar.date, fill.side, size, fill.fill_price, fill.reason)
                if target.cash < 0:
                    raise ValueError("Negative cash")
            if mark or bar is bars[-1]:
                target.mark_close(bar)
        accounts.append(target)
    return accounts


def sizing_study(inputs, base, scores, median, seed, period, records, paths):
    keys = [(a.symbol, f.signal_date) for a in base for f in a.fills if f.side == "buy"]
    full = dict.fromkeys(keys, engine.RISK_FRACTION)
    for a, b in zip(base, resize(inputs, base, full), strict=True):
        if [v[1:] for v in a.valuations] != [v[1:] for v in b.valuations]:
            raise ValueError("Sizing reconstruction differs from rule-only daily values")
    tiers = {k: Decimal("0.005") if scores[k] > median else Decimal("0.0025") for k in keys}
    fixed = resize(inputs, base, dict.fromkeys(keys, Decimal("0.00375")))
    adaptive = resize(inputs, base, tiers)
    for name, accounts in (("rule", base), ("fixed", fixed), ("adaptive", adaptive)):
        for day in zip(*(a.valuations for a in accounts), strict=True):
            paths.append(dict(period=period, model=name, date=day[0].date,
                              equity=sum(v.equity for v in day), invested=sum(v.position_value for v in day)))
    for a, b in zip(fixed, adaptive, strict=True):
        for left, right in zip(a.fills, b.fills, strict=True):
            if left.side == "buy":
                k = (left.symbol, left.signal_date)
                records.append(dict(period=period, symbol=k[0], signal_date=k[1], score=scores[k],
                                    train_median=median, budget=tiers[k], fixed_qty=left.quantity,
                                    adaptive_qty=right.quantity, entry_price=left.fill_price))
    rng = Random(seed)
    groups = [[k for k in keys if k[0] == symbol] for symbol in inputs]
    matched = {}
    for group in groups:
        if group:
            mean_budget = sum(tiers[k] for k in group) / len(group)
            matched.update(dict.fromkeys(group, mean_budget))
    matched_control = metrics(resize(inputs, base, matched))
    shuffled_returns = []
    for _ in range(REPEATS):
        shuffled = {}
        for group in groups:
            amounts = [tiers[k] for k in group]
            rng.shuffle(amounts)
            shuffled.update(zip(group, amounts, strict=True))
        placebo = resize(inputs, base, shuffled, mark=False)
        total = sum(a.valuations[-1].equity for a in placebo)
        shuffled_returns.append(float(100 * (total / (len(placebo) * engine.INITIAL_CASH) - 1)))
    observed = metrics(adaptive)["cumulative_return_pct"]
    asset_delta = {a.symbol: metrics([a])["cumulative_return_pct"] - metrics([b])["cumulative_return_pct"]
                   for a, b in zip(adaptive, fixed, strict=True)}
    return dict(median=median, full_count=sum(tiers[k] == full[k] for k in keys),
                fixed=metrics(fixed), adaptive=metrics(adaptive), asset_delta_pp=asset_delta,
                matched_ex_post=matched_control,
                delta_interval_pp=paired_interval(fixed, adaptive, np.random.default_rng(seed)),
                shuffled_median_pct=float(np.median(shuffled_returns)),
                shuffled_at_least_observed=sum(r >= observed for r in shuffled_returns)), tiers


def evaluate(market, events, features, first, last, records, sizing_records, paths):
    period = f"{first}-{last}"
    start, end = f"{first}-01-01", f"{last}-12-31"
    test = [r for r in features if start <= r["signal_date"] <= end]
    inputs = prepare_period(market, features, start, end)
    training = train_sets(market, events, features, start)
    scores, median = score_models(training, test, first)
    results = {}
    policies = {}
    for name, values in {"rule": None, **scores}.items():
        result, accounts, gate, entries = inspect_policy(inputs, test, name, values, period, records)
        if name == "rule":
            base_entries = entries
        result.update(skipped_base=len(base_entries - entries), new_entries=len(entries - base_entries))
        results[name] = result
        policies[name] = accounts, gate
    if first == 2022:
        reference = {r["strategy"]: r for r in engine.frozen_rows(ARCHIVE / "metrics.csv", METRIC_HASH)}
        for policy, strategy in (("rule", "turtle"), ("original", "turtle_ai")):
            for field in METRIC_FIELDS:
                if results[policy][field] != float(reference[strategy][field]):
                    raise ValueError(f"Archive mismatch: {policy} {field}")
        if results["original"]["low_scores"] != 46 or results["original"]["flat_vetoes"] != 0:
            raise ValueError("Unexpected archived gate behavior")
    base, _ = policies["rule"]
    ridge, gate = policies["ridge"]
    observed = results["ridge"]["cumulative_return_pct"]
    placebo = random_comparison(inputs, gate, observed, SEED + first)
    sizing, tiers = sizing_study(inputs, base, scores["ridge"], median, SEED + first,
                                period, sizing_records, paths)
    exit_placebo = random_comparison(inputs, policies["exit"][1],
                                     results["exit"]["cumulative_return_pct"], SEED + first)
    costs = {}
    for bps in (5, 10, 20):
        with patch.object(engine, "COST", Decimal(bps) / 10000):
            costs[bps] = {name: metrics(replay(inputs, policies[name][1]))["cumulative_return_pct"]
                          for name in ("rule", "exit", "ridge")}
            fixed_budget = dict.fromkeys(tiers, Decimal("0.00375"))
            for name, budgets in (("fixed", fixed_budget), ("adaptive", tiers)):
                costs[bps][name] = metrics(resize(inputs, base, budgets))["cumulative_return_pct"]
    return dict(period=period, training=training[-1], strategies=results,
                ridge_delta_interval_pp=paired_interval(base, ridge, np.random.default_rng(SEED + first)),
                placebo=placebo, exit_placebo=exit_placebo, sizing=sizing, cost_returns_pct=costs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="A new study directory")
    out = parser.parse_args().output
    if out.exists():
        parser.error("Choose a new output directory")
    market, _ = load_inputs()
    events = list(engine.frozen_rows(CANDIDATES_FILE, engine.CANDIDATE_HASH))
    features = get_features(market, events)
    records = []
    sizing_records = []
    paths = []
    reports = [evaluate(market, events, features, first, last, records, sizing_records, paths)
               for first, last in WINDOWS]
    out.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        staged = Path(temp) / "entry-study"
        staged.mkdir()
        (staged / "results.json").write_text(json.dumps(reports, indent=2) + "\n", encoding="utf-8")
        for name, rows in (("decisions.csv", records), ("sizing.csv", sizing_records), ("equity.csv", paths)):
            with (staged / name).open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
        staged.rename(out)
    print(f"Saved {len(reports)} windows and {len(records)} decisions in {out}")


if __name__ == "__main__":
    main()
