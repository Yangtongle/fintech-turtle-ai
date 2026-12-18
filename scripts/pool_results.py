"""Descriptive aggregation of the two disjoint groups over the same 2,743 dates.

The fund groups share calendar shocks. Never average confidence intervals, splice
windows or count the standalone tests again in the continuous totals.
"""
import argparse
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from scripts.risk_audit import INITIAL, close_enough, groupby, read_csv, read_json, require
from scripts.risk_models import SEED, write_rows
from scripts.risk_statistics import block_totals, bootstrap, entry_stats, paired_block_draw
from scripts.portfolio_paths import FIXED, MODELS, portfolio_returns
from scripts.size_validation import POLICIES, SIZE_NAMES, closed_results, matched_dollars


def paired_closed_losses(entries, dates, *, repeats=4000, width=20):
    """Differences in closed-trade loss frequencies. Pair all ETFs by signal date."""
    n = len(dates)
    index = {date: i for i, date in enumerate(dates)}
    closed = [r for r in entries if r["exit_date"]]
    slots = [index[r["signal_date"]] for r in closed]
    rng = np.random.default_rng(SEED + 2016)
    k, left = divmod(n, width)
    blocks = rng.integers(0, n, size=(repeats, k))
    final = rng.integers(0, n, size=repeats)

    def draws(values):
        daily = np.bincount(slots, values, minlength=n)
        total = block_totals(daily, width)[blocks].sum(axis=1)
        if left:
            total += block_totals(daily, left)[final]
        return total

    def loss_flags(model):
        return np.asarray([-r["pnl_"+model]/r["equity_"+model] > .005 for r in closed], dtype=int)
    counts = draws(np.ones(len(closed)))
    valid = counts > 0
    ref = loss_flags("mid")
    out = {}
    for model in ("neutral", "range", "payoff"):
        flag = loss_flags(model)
        change = 100 * draws(flag - ref)[valid] / counts[valid]
        out[model] = dict(closed=len(closed), base=int(ref.sum()), count=int(flag.sum()),
                          diff_pp=float(100*np.mean(flag-ref)),
                          interval_pp=np.quantile(change, [.025, .975]).tolist(),
                          newly_above=int(((ref == 0) & (flag == 1)).sum()),
                          no_longer_above=int(((ref == 1) & (flag == 0)).sum()))
    return out


def aggregate_paths(first, extra):
    """Add only same-date account values. Check the timeline before combining."""
    dates = [r["date"] for r in first]
    require(dates == sorted(set(dates)) and dates == [r["date"] for r in extra], "Calendar mismatch")
    curves = {}
    for key in ("equity", "invested"):
        curves[key] = np.asarray([float(a[key])+float(b[key]) for a, b in zip(first, extra, strict=True)])
    return dates, curves


def summarize(day, policy, n, reports):
    money = day["equity"]
    position = day["invested"]
    start = INITIAL*n
    path = np.r_[start, money]
    returns = money / path[:-1] - 1.
    acc = dict(model=policy, cumulative_return_pct=100*(money[-1]/start-1),
               max_drawdown_pct=100*float(np.max(1-path/np.maximum.accumulate(path))),
               mean_dollars=float(position.mean()), average_capital_use_pct=100*float((position/money).mean()),
               volatility_ann_pct=100*float(returns.std(ddof=1))*math.sqrt(252),
               worst_day_pct=100*float(returns.min()),
               worst_5pct_mean_pct=100*float(np.sort(returns)[:math.ceil(.05*len(returns))].mean()))
    for key in ("buy_count", "closed", "losses", "loss_gt_50bp"):
        acc[key] = sum(int(r[key]) for r in reports)
    acc["total_fees"] = sum(float(r["total_fees"]) for r in reports)
    close_enough(money[-1], sum(float(r["ending_equity"]) for r in reports), "Pooled equity")
    return acc


def typed_records(rows):
    keep = ["symbol", "signal_date", "entry_date", "exit_date"]
    numeric = ["range_atr", "range_har", "range_blend", "target_range", "through_exit_range"]
    for name in SIZE_NAMES:
        numeric.extend(["equity_"+name, "pnl_"+name])
    for row in rows:
        require(row["target_range"] != "", "Pooled headline needs all five-day labels to be mature")
        out = {key: row[key] for key in keep}
        out.update({key: float(row[key]) for key in numeric})
        out["sessions_observed"] = int(row["sessions_observed"])
        out.update({"q_"+name: int(row["q_"+name]) for name in SIZE_NAMES})
        yield out


def calculate(root, stage):
    location = root / "size-validation"
    groups = [location / name for name in ("prior", "continuous")]
    symbols = [set(read_json(p / "diagnostics.json")["funds"]) for p in groups]
    n = sum(map(len, symbols))
    require(not symbols[0].intersection(symbols[1]) and n == 60, "Duplicate or unexpected fund")
    panel = [groupby(read_csv(p / "daily.csv"), "model") for p in groups]
    metrics = [{r["model"]: r for r in read_csv(p / "metrics.csv")} for p in groups]
    samples = [list(typed_records(read_csv(p/"entries.csv"))) for p in (root/"sizing", groups[1])]
    for records, members in zip(samples, symbols, strict=True):
        require(set(t["symbol"] for t in records) == members, "Unexpected entry file")
    orders = samples[0] + samples[1]
    require(len({(r["symbol"], r["signal_date"]) for r in orders}) == len(orders), "Repeated order")
    days, curves, stats, daily = None, {}, {}, []
    for name in POLICIES:
        dates, paths = aggregate_paths(panel[0][name], panel[1][name])
        if days is None:
            days = dates
        require(days == dates, "Portfolios do not share the same calendar")
        stats[name] = summarize(paths, name, n, [m[name] for m in metrics])
        if name in SIZE_NAMES:
            closed = closed_results([dict(exit_date=r["exit_date"], net_usd=r["pnl_"+name],
                                          pre_equity=r["equity_"+name]) for r in orders])
            require(all(closed[k] == stats[name][k] for k in ("closed", "losses", "loss_gt_50bp")),
                    "Loss count discrepancy")
            close_enough(sum(r["pnl_"+name] for r in orders),
                         paths["equity"][-1]-n*INITIAL, "Ledger profit")
        # The common bootstrap needs only total equity and starting account count.
        curves[name] = paths["equity"][None, :]
        daily.extend(dict(model=name, date=d, equity=eq, invested=pos)
                     for d, eq, pos in zip(dates, paths["equity"], paths["invested"], strict=True))
    by_symbol, by_year = [], []
    for field, groupset, out in (("symbol", groupby(orders, "symbol"), by_symbol),
                                  ("year", groupby((dict(r, year=r["signal_date"][:4]) for r in orders),
                                                   "year"), by_year)):
        for key, rows in sorted(groupset.items()):
            info = entry_stats(rows, "blend", sizes=SIZE_NAMES)
            out.append({field: key, "n": len(rows), "atr_error": info["mae_log"]["atr"],
                        "forecast_error": info["mae_log"]["blend"], "gain_pct": info["error_reduction_pct"]})
    overall = entry_stats(orders, "blend", sizes=SIZE_NAMES)
    intervals = bootstrap(orders, curves, days, "blend", 20, SEED+2016, extra_sizes=("range","neutral"), initial_accounts=n)
    investments = {k: v["mean_dollars"] for k,v in stats.items()}
    returns = {k: v["cumulative_return_pct"] for k,v in stats.items()}
    matched = {}
    for name in ("range", "neutral", "payoff"):
        paired = matched_dollars(dict(mid=investments["mid"], payoff=investments[name]),
                                 dict(mid=returns["mid"], payoff=returns[name]))
        matched[name] = dict(mid_pct=paired["mid"], adjusted_pct=paired["payoff"],
                             mean_dollars=paired["mean_dollars"], difference_pp=paired["diff_pp"])
    checks = dict(funds=n, sessions=len(days), begin=days[0], end=days[-1],
                  improved_funds=sum(r["gain_pct"] > 0 for r in by_symbol),
                  improved_years=sum(r["gain_pct"] > 0 for r in by_year),
                  changed_neutral=sum(r["q_neutral"] != r["q_mid"] for r in orders),
                  scores=overall, intervals=intervals, matched=matched,
                  loss_threshold=paired_closed_losses(orders, days),
                  by_panel={p.name: paired_closed_losses(sample, days)
                            for p, sample in zip(groups, samples, strict=True)})
    for filename, results in (("metrics", list(stats.values())), ("daily", daily),
                              ("funds", by_symbol), ("years", by_year)):
        write_rows(stage / (filename + ".csv"), results)
    (stage / "diagnostics.json").write_text(json.dumps(checks, indent=2, allow_nan=False) + "\n",
                                            encoding="utf8", newline="\n")
    print(n, "funds", len(orders), "purchases", len(days), "sessions")


def fixed_summary(root):
    """Treat each fresh-start 60-fund period separately from the continuous replay."""
    results = []
    for year, folders in FIXED.items():
        dates, paths = portfolio_returns(root, folders)
        reports = [read_csv(root / folder / "metrics.csv") for folder in folders]
        draw = paired_block_draw(len(dates), 20, SEED + year)
        row = dict(begin=dates[0], end=dates[-1], sessions=len(dates), funds=60)
        simulations = {}
        for model in MODELS:
            records = [next(x for x in group if x["model"] == model) for group in reports]
            path = np.r_[1., 1. + np.asarray(paths[model])/100]
            close_enough(sum(float(r["ending_equity"]) for r in records),
                         path[-1]*60*INITIAL, f"Fixed-window total for {model}")
            row[model + "_buys"] = sum(int(r["buy_count"]) for r in records)
            row[model + "_net_pct"] = paths[model][-1]
            row[model + "_drawdown_pct"] = 100*float(np.max(1-path/np.maximum.accumulate(path)))
            simulations[model] = np.expm1(draw(np.diff(np.log(path)))) * 100
        row["difference_pp"] = row["forest_gate_net_pct"] - row["full_net_pct"]
        paired = simulations["forest_gate"] - simulations["full"]
        row["lower_pp"], row["upper_pp"] = np.quantile(paired, [.025, .975]).tolist()
        results.append(row)
    return results


def run(root, output):
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp)/"pooled"
        stage.mkdir()
        calculate(root, stage)
        write_rows(stage / "fixed.csv", fixed_summary(root))
        stage.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("output"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    run(args.root, args.output)
