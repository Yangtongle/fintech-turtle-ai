"""Annual expanding estimates on development funds and an uninterrupted trading history."""

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

from threadpoolctl import threadpool_limits

from scripts.entry_study import metrics, replay
from scripts.replication_panel import LATER, read_replication
from scripts.risk_audit import BASE, INITIAL, FundPath, check_result, close_enough, portfolio, read_csv, require
from scripts.risk_features import PAYOFF, RANGE, build_panel
from scripts.risk_models import boundaries, fit_models, predict_events, write_rows
from scripts.risk_panel import DEVELOPMENT, digest, read_panel
from scripts.risk_replay import performance, trade_ledger


def rolling_scores(train, panel):
    by_fund = {s: [] for s in LATER}
    audits = []
    for year in range(2016, 2027):
        start, end = boundaries(panel["SPY"].dates, year, year)
        cutoff, _ = boundaries(train["SPY"].dates, year, year)
        trained_to = train["SPY"].dates[cutoff-1]
        require(trained_to == panel["SPY"].dates[start-1], "Mismatched training calendar")
        risk, payoff = fit_models(train, cutoff)
        audits.append(dict(year=year, trained_to=trained_to, daily_fit=risk.n, payoff_fit=payoff.n))
        for s in LATER:
            fund = panel[s]
            points = [fund.index[d] for d in fund.signals if start <= fund.index[d] < end]
            if not points:
                continue
            scores = predict_events(fund, points, PAYOFF, payoff)
            ranges = predict_events(fund, points, RANGE, risk)
            for i in points:
                pred = scores[i]["forest"]
                by_fund[s].append(dict(symbol=s, signal_date=fund.dates[i], trained_to=trained_to,
                                       predicted_r=pred, accept_forest_gate=int(pred > 0),
                                       atr=fund.atr[i], range_blend=fund.atr[i]*math.exp(ranges[i]["blend"])))
        print("fit through", trained_to, payoff.n, "closed trades", flush=True)
    return by_fund, audits


def annual_metrics(series, entries):
    forecasts = defaultdict(list)
    for r in entries:
        if r["target_range"] is not None:
            forecasts[r["signal_date"][:4]].append(r)
            forecasts["all"].append(r)
    result = []
    for year in sorted(forecasts):
        group = forecasts[year]
        before = mean(abs(math.log(x["atr"]/x["target_range"])) for x in group)
        after = mean(abs(math.log(x["range_blend"]/x["target_range"])) for x in group)
        row = dict(year=year, matured=len(group), atr_error=before, forecast_error=after,
                   error_reduction_pct=100 * (1 - after/before))
        for model, values in series.items():
            prior = INITIAL * len(LATER)
            for day in values:
                if year == "all" or day["date"][:4] >= year:
                    break
                prior = day["equity"]
            end = [r for r in values if year == "all" or r["date"][:4] == year][-1]["equity"]
            row[model+"_pct"] = 100*(end/prior-1)
        row["forest_gain_pp"] = row["forest_gate_pct"] - row["full_pct"]
        row["skip_gain_pp"] = row["skip_gate_pct"] - row["full_pct"]
        result.append(row)
    return result


def simulate(panel, source, by_fund, year, target):
    target.mkdir()
    begin, end = boundaries(panel["SPY"].dates, year, 2026)
    inputs = {s: panel[s].segment(begin, end) for s in LATER}
    base = replay(inputs)
    gate, shadow, events = {}, {}, []
    paths = []
    for a in base:
        s = a.symbol
        fund = panel[s]
        rows = [r for r in by_fund[s] if fund.index[r["signal_date"]] >= begin]
        paths.append(FundPath(s, source[s], fund.dates[begin], fund.dates[end-1], rows, None))
        for r in rows:
            day = r["signal_date"]
            i = fund.index[day]
            free = a.entry_decisions[day][0] == 0
            gate[s, day] = bool(r["accept_forest_gate"])
            shadow[s, day] = free and gate[s, day]
            target_range = fund.target[i] if free and i+5 < end else None
            events.append(dict(**r, rule_flat=int(free), target_range=target_range))
    accounts = dict(full=base, forest_gate=replay(inputs, gate), skip_gate=replay(inputs, shadow))
    daily, trades, summaries, by_asset = {}, [], [], []
    for name, books in accounts.items():
        summary = performance(books)
        summaries.append(dict(model=name, **summary))
        check = []
        for path, a in zip(paths, books, strict=True):
            by_asset.append(dict(model=name, symbol=a.symbol, **metrics([a])))
            ledger = list(trade_ledger(panel[a.symbol], a, begin))
            trades.extend(dict(model=name, **t) for t in ledger)
            mask = None
            if name == "skip_gate":
                eligible = {r["signal_date"] for r in path.execute("full", marks=False)[0]}
                mask = [r["signal_date"] in eligible and int(r["accept_forest_gate"]) for r in path.scores]
            other = path.execute(name, rotated=mask)
            for derived, raw in zip(ledger, other[0], strict=True):
                check_result(derived, raw)
            check.append(other)
        basic, extra, eq, asset = portfolio(check)
        check_result(summary, {**basic, **extra})
        daily[name] = []
        for marks, value, exposed in zip(zip(*(b.valuations for b in books), strict=True), eq, asset, strict=True):
            actual = float(sum(v.equity for v in marks))
            close_enough(actual, value, "rolling balance")
            daily[name].append(dict(model=name, date=marks[0].date, equity=actual, invested=exposed))
    valid = [r for r in events if r["rule_flat"]]
    require(len(valid) - summaries[0]["buy_count"] == sum(r["signal_date"] == panel["SPY"].dates[-1]
                                                           for r in valid), "rolling purchase count mismatch")
    annual = annual_metrics(daily, valid)
    for file, rows in (("metrics", summaries), ("funds", by_asset), ("signals", events), ("trades", trades),
                       ("daily", [r for group in daily.values() for r in group]), ("annual", annual)):
        write_rows(target / (file + ".csv"), rows)
    print(year, "through November 2026", annual[-1], flush=True)
    return summaries


def run(root, output):
    if output.exists():
        raise FileExistsError(output)
    train = build_panel(read_panel(DEVELOPMENT))
    source = read_replication()
    panel = build_panel(source)
    by_fund, fits = rolling_scores(train, panel)
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as scratch:
        stage = Path(scratch) / "rolling"
        stage.mkdir()
        write_rows(stage / "fits.csv", fits)
        simulate(panel, source, by_fund, 2016, stage / "continuous")
        latest = simulate(panel, source, by_fund, 2026, stage / "refreshed")
        baseline = next(r for r in read_csv(root / "replication" / "later-2026" / "metrics.csv")
                        if r["model"] == "full")
        check_result(baseline, latest[0])
        info = dict(plan_sha256=digest(BASE / "research" / "continuity.md"), symbols=list(LATER),
                    development=list(DEVELOPMENT), first="2016-01-04", last=panel["SPY"].dates[-1])
        (stage / "audit.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8", newline="\n")
        stage.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("output"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        run(args.root, args.output)
