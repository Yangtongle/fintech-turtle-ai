"""Join the reviewed training scores to T07 signals and audit AI entry decisions."""

import csv
import json
from collections import Counter
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from io import StringIO
from itertools import chain, zip_longest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from scripts import run_t09_backtest as backtest
from scripts.export_t07_candidates import DATA, INPUT_HASHES, SNAPSHOT
from scripts.label_t05_candidates import in_training_period

OUTPUT = DATA / "backtests" / "t11-training"
SCORES_HASH = "9d74c237964dd9019e4f9edb4657922f08f9e5a9392fdd0fde414a7631fe0b21"
BASELINE_HASHES = {
    "trades.csv": "82f6b98d57198a8b1c1f8df8acdd9fb36f50dbce84b36971b09a5dd01fcd2284",
    "daily_valuation.csv": "7e681e5f61bb09876bf176f268f5bccc90b6a8f387bef907b85d91a3a34befe1",
}


class Decision(NamedTuple):
    symbol: str
    signal_date: str
    p_positive: Decimal
    ai_accept: int
    shares_at_decision: int
    buy_scheduled: int
    fill_date: str
    quantity: int
    outcome: str


def index_rows(rows, name, errors):
    index = {}
    duplicates = 0
    for row in rows:
        key = row["symbol"], row["signal_date"]
        if key in index:
            errors.append(f"{key}: duplicate {name}")
            duplicates += 1
        index[key] = row
    return index, duplicates


def match_scores(candidates, scores):
    training_candidates = (row for row in candidates if in_training_period(row["signal_date"]))
    return match_period_scores(training_candidates, scores, period="training")


def match_period_scores(candidates, scores, *, period):
    """Match a caller-selected set of candidates against the entire score table."""
    problems = []
    events, duplicate_events = index_rows(candidates, "candidate", problems)
    scored, duplicate_scores = index_rows(scores, "score", problems)
    missing = events.keys() - scored.keys()
    extra = scored.keys() - events.keys()
    for key in sorted(missing):
        problems.append(f"{key}: missing score")
    for key in sorted(extra):
        problems.append(f"{key}: score without {period} candidate")

    atr = {symbol: {} for symbol in INPUT_HASHES}
    probabilities = {symbol: {} for symbol in INPUT_HASHES}
    accepted = 0
    invalid = mismatches = 0
    for key, row in scored.items():
        symbol, day = key
        try:
            p = Decimal(row["p_positive"])
        except (InvalidOperation, TypeError):
            p = Decimal("NaN")
        if not p.is_finite() or not 0 <= p <= 1:
            invalid += 1
            problems.append(f"{key}: invalid p_positive {row['p_positive']!r}")
            continue
        flag = int(p >= backtest.AI_THRESHOLD)
        if row["ai_accept"] != str(flag):
            mismatches += 1
            problems.append(f"{key}: ai_accept {row['ai_accept']!r} disagrees with {p}")
        if symbol not in INPUT_HASHES:
            problems.append(f"{key}: unknown symbol")
        elif key in events:
            atr[symbol][day] = Decimal(events[key]["atr_20"])
            probabilities[symbol][day] = p
            accepted += flag
    if problems:
        raise ValueError("\n".join(problems))
    counts = dict(candidates=len(events), scores=len(scored), matched=len(events.keys() & scored.keys()),
                  duplicate_candidates=duplicate_events, duplicate_scores=duplicate_scores,
                  missing=len(missing), extra=len(extra), invalid_probability=invalid, threshold_mismatch=mismatches,
                  accepted=accepted, rejected=len(events) - accepted)
    return atr, probabilities, counts


def decision_rows(account, bars, probabilities):
    next_session = {today.date: tomorrow for today, tomorrow in zip(bars, bars[1:])}
    buys = {f.signal_date: f for f in account.fills if f.side == "buy"}
    if probabilities.keys() != account.entry_decisions.keys():
        raise ValueError(f"{account.symbol}: candidate dates differ from simulated decision dates")
    for day, (shares, scheduled) in account.entry_decisions.items():
        p = probabilities[day]
        fill = buys.get(day)
        if fill:
            if not scheduled or fill.fill_date != next_session[day].date:
                raise ValueError(f"{account.symbol} {day}: unexpected entry fill")
            outcome = "filled"
        elif shares:
            outcome = "already_held"
        elif not scheduled:
            outcome = "low_score"
        elif day not in next_session:
            outcome = "end_of_period"
        elif next_session[day].open is None:
            outcome = "missing_open"
        else:
            outcome = "zero_quantity"
        yield Decision(account.symbol, day, p, int(p >= backtest.AI_THRESHOLD),
                       shares, int(scheduled), fill.fill_date if fill else "",
                       fill.quantity if fill else 0, outcome)


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def compare_baseline(staged):
    """Compare every archived pure-rule field except the strategy label."""
    comparisons = {symbol: {} for symbol in INPUT_HASHES}
    for name, digest in BASELINE_HASHES.items():
        baseline = [r for r in backtest.frozen_rows(backtest.OUTPUT / name, digest) if r["strategy"] == "turtle"]
        simulated = read_csv(staged / name)
        for r in chain(baseline, simulated):
            del r["strategy"]
        for symbol, report in comparisons.items():
            rule = [r for r in baseline if r["symbol"] == symbol]
            ai = [r for r in simulated if r["symbol"] == symbol]
            report[Path(name).stem + "_equal"] = rule == ai
            for label, rows in (("turtle", rule), ("turtle_ai", ai)):
                metrics = report.setdefault(label, {})
                if name == "trades.csv":
                    metrics["buys"] = sum(r["side"] == "buy" for r in rows)
                    metrics["sells"] = sum(r["side"] == "sell" for r in rows)
                    metrics["fees"] = str(sum(Decimal(r["fee"]) for r in rows))
                else:
                    metrics["days"] = len(rows)
                    metrics["ending_equity"] = rows[-1]["equity"]
            if name == "daily_valuation.csv":
                report["first_valuation_difference"] = next(
                    ((a or b)["date"] for a, b in zip_longest(rule, ai) if a != b), None)
    return comparisons


def main():
    source = DATA / "signals" / SNAPSHOT / "T07_candidates.csv"
    scores = DATA / "model" / SNAPSHOT / "T10_training_scores.csv"
    raw_events, raw_scores = source.read_bytes(), scores.read_bytes()
    atr, probabilities, counts = match_scores(
        csv.DictReader(StringIO(raw_events.decode("utf-8"))),
        csv.DictReader(StringIO(raw_scores.decode("utf-8"))))
    inputs = dict(market_snapshot=SNAPSHOT, market_sha256=INPUT_HASHES,
                  candidate_sha256=sha256(raw_events).hexdigest(), score_sha256=sha256(raw_scores).hexdigest(),
                  t09_baseline_sha256=BASELINE_HASHES)
    if (inputs["candidate_sha256"], inputs["score_sha256"]) != (backtest.CANDIDATE_HASH, SCORES_HASH):
        raise ValueError("T07/T10 inputs differ from the reviewed files")

    fills, valuations, decisions = [], [], []
    for symbol in INPUT_HASHES:
        bars = backtest.training_bars(symbol)
        account = backtest.turtle(symbol, bars, atr[symbol], probabilities[symbol])
        fills.extend(account.fills)
        valuations.extend(account.valuations)
        decisions.extend(decision_rows(account, bars, probabilities[symbol]))

    OUTPUT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT) as temp_dir:
        staged = Path(temp_dir)
        backtest.write_table(staged / "trades.csv", backtest.Fill._fields, fills)
        backtest.write_table(staged / "daily_valuation.csv", backtest.Valuation._fields, valuations)
        backtest.write_table(staged / "decisions.csv", Decision._fields, decisions)
        outcomes = Counter({reason: 0 for reason in ("filled", "already_held", "low_score", "end_of_period",
                                                     "missing_open", "zero_quantity")})
        outcomes.update(r.outcome for r in decisions)
        summary = dict(inputs=inputs, matching=counts, outcomes=outcomes,
                       comparison=compare_baseline(staged))
        summary["outputs_sha256"] = {p.name: sha256(p.read_bytes()).hexdigest()
                                     for p in sorted(staged.glob("*.csv"))}
        (staged / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                             encoding="utf-8", newline="\n")
        for name in ("trades.csv", "daily_valuation.csv", "decisions.csv", "summary.json"):
            (staged / name).replace(OUTPUT / name)
    print(f"Matched {len(decisions)} decisions; wrote {len(fills)} fills and {len(valuations)} valuations.")


if __name__ == "__main__":
    main()
