"""Reconcile the frozen T13 portfolio and generate the T15 figures and diagnostic."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import mean, median

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib import font_manager

D = Decimal
START = D("100000")
COST = D("0.001")
THRESHOLD = D("0.50")
PERIOD = ("2022-01-03", "2025-12-31")
STRATEGIES = ("buy_hold", "turtle", "turtle_ai")
SYMBOLS = ("SPY", "GLD")
ARCHIVE = Path("data/backtests/t13-sealed/first-run")
MARKET = Path("data/market/t06-20261130")
CANDIDATES = Path("data/signals/t06-20261130/T07_candidates.csv")
HASHES = {
    ARCHIVE / "scores.csv": "4f33e6ff6a07f958c49eb8765f19958e2b7826623e5eefda4eb5f8a3614b5244",
    ARCHIVE / "decisions.csv": "d00f144a70542f001f856530222b97bb71b16e3750f0dfb117484e13c0f32061",
    ARCHIVE / "trades.csv": "f6ba76e0cdee5c02f02fc3d368f90d9125eb0dabf98d37be00ee8f7bb06e395a",
    ARCHIVE / "daily_valuation.csv": "b1528289d5893069e984fc03244fb489db9a2c4db7cabd9c833c0e3df29c72ca",
    ARCHIVE / "metrics.csv": "d0589b6d206c980fbbfbee6a194c14a81f3f9e8e3c2bdbe03f19852fd648a2f5",
    ARCHIVE / "summary.json": "2df6d265ba9861b13aec3169eeb881cad171459ab20cdf95c799e43f4176885c",
    MARKET / "SPY_2010_2025.csv": "1b36e7147c3bc087e785516ced7d868a21e9578910ab543fd03136d99bdb0c19",
    MARKET / "GLD_2010_2025.csv": "a8abba7c90dce76c7cbfb864931e87fb72e8474c852b2e9601ab0aac62628703",
    CANDIDATES: "e94f3ffda3be500a2fdaf081f69011deabc864ae57451a5c66a053ad2f9e57d7",
}
COLORS = {
    "buy_hold": ("#52637d", "-", "Buy and hold"),
    "turtle": ("#08766d", "-", "Rule only"),
    "turtle_ai": ("#cf620d", (0, (3, 4)), "Rule + AI"),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def indexed(rows, fields):
    result = {}
    for row in rows:
        key = tuple(row[field] for field in fields)
        require(key not in result, f"Duplicate key {key}")
        result[key] = row
    return result


def compare_metrics(row, reference):
    for name, value in row.items():
        require(abs(D(value) - D(reference[name])) <= D("1e-22"), f"{reference['strategy']}: {name}")


def reconcile(archive, market):
    valuation = indexed(read_csv(archive / "daily_valuation.csv"), ("strategy", "symbol", "date"))
    trades = read_csv(archive / "trades.csv")
    references = {row["strategy"]: row for row in read_csv(archive / "metrics.csv")}
    calendar = {symbol: [row["date"] for row in market[symbol] if PERIOD[0] <= row["date"] <= PERIOD[1]]
                for symbol in SYMBOLS}
    days = calendar["SPY"]
    require(days == calendar["GLD"] and len(days) == 1003 and (days[0], days[-1]) == PERIOD,
            "Unexpected test calendar")
    require(set(valuation) == {(s, t, day) for s in STRATEGIES for t in SYMBOLS for day in days},
            "Missing or extra strategy/account/date")
    require(len(trades) == 178, "Unexpected fill count")
    grouped = defaultdict(list)
    for fill in trades:
        require((fill["strategy"], fill["symbol"], fill["fill_date"]) in valuation, "Fill outside test calendar")
        require(fill["side"] in ("buy", "sell") and int(fill["quantity"]) > 0, "Invalid fill")
        require(D(fill["fee"]) == int(fill["quantity"]) * D(fill["fill_price"]) * COST, "Fee mismatch")
        grouped[fill["strategy"]].append({key: value for key, value in fill.items() if key != "strategy"})
    require(grouped["turtle"] == grouped["turtle_ai"], "The turtle fills differ")

    series, metrics = {}, {}
    for strategy in STRATEGIES:
        balance, gaps, capital_use = [], [], []
        peak = START
        for day in days:
            accounts = [valuation[strategy, symbol, day] for symbol in SYMBOLS]
            if strategy == "turtle_ai":
                require(all(account[field] == valuation["turtle", account["symbol"], day][field]
                            for account in accounts for field in ("cash", "position_value", "equity")),
                        f"The turtle valuations differ on {day}")
            require(all(D(account["equity"]) == D(account["cash"]) + D(account["position_value"])
                        for account in accounts), f"{strategy} {day}: equity reconciliation")
            equity = sum(D(account["equity"]) for account in accounts)
            position = sum(D(account["position_value"]) for account in accounts)
            peak = max(peak, equity)
            balance.append(equity)
            gaps.append(100 * (peak - equity) / peak)
            capital_use.append(position / equity)

        fills = grouped[strategy]
        buys = sum(fill["side"] == "buy" for fill in fills)
        metrics[strategy] = {
            "ending_equity": balance[-1],
            "cumulative_return_pct": 100 * (balance[-1] / START - 1),
            "max_drawdown_pct": max(gaps),
            "average_capital_use_pct": 100 * sum(capital_use) / len(days),
            "buy_count": buys,
            "sell_count": len(fills) - buys,
            "total_fees": sum(D(fill["fee"]) for fill in fills),
        }
        series[strategy] = (balance, gaps)
        compare_metrics(metrics[strategy], references[strategy])
    compare_metrics({k: metrics["turtle_ai"][k] - metrics["turtle"][k] for k in metrics["turtle"]},
                    references["ai_minus_turtle"])
    return days, series, metrics, grouped["turtle"]


def rejected_diagnostics(archive, market, candidates):
    scores = indexed(read_csv(archive / "scores.csv"), ("symbol", "signal_date"))
    decisions = indexed(read_csv(archive / "decisions.csv"), ("symbol", "signal_date"))
    test_candidates = {key for key in candidates if PERIOD[0] <= key[1] <= PERIOD[1]}
    require(len(scores) == 262 and set(scores) == set(decisions) == test_candidates, "Score keys differ")
    positions = {symbol: {row["date"]: i for i, row in enumerate(market[symbol])} for symbol in SYMBOLS}
    total = Counter()
    low = []
    for (symbol, day), score in sorted(scores.items()):
        probability = D(score["p_positive"])
        decision = decisions[symbol, day]
        flag = str(int(probability >= THRESHOLD))
        require(0 <= probability <= 1 and score["ai_accept"] == decision["ai_accept"] == flag
                and decision["p_positive"] == score["p_positive"], f"Score/decision mismatch for {symbol} {day}")
        total[symbol, flag] += 1
        if flag == "1":
            continue

        require(int(decision["rule_shares_at_decision"]) == int(decision["ai_shares_at_decision"]) > 0
                and decision["rule_buy_scheduled"] == decision["ai_buy_scheduled"] == "0",
                f"Low score had a different order path for {symbol} {day}")
        history = market[symbol]
        i = positions[symbol][day]
        row = {
            "symbol": symbol, "signal_date": day, "p_positive": probability,
            "ai_shares_at_decision": decision["ai_shares_at_decision"],
            "ai_buy_scheduled": decision["ai_buy_scheduled"], "entry_date": "", "entry_open": "",
            "exit_date": "", "exit_close": "", "net_return_pct": "", "diagnostic_status": "incomplete_horizon",
        }
        if i + 10 < len(history) and history[i + 10]["date"] <= PERIOD[1]:
            entry, exit_bar = history[i + 1], history[i + 10]
            paid = D(entry["open"]) * (1 + COST)
            received = D(exit_bar["close"]) * (1 - COST)
            row.update(entry_date=entry["date"], entry_open=entry["open"], exit_date=exit_bar["date"],
                       exit_close=exit_bar["close"], net_return_pct=100 * (received - paid) / paid,
                       diagnostic_status="observed")
        low.append(row)
    require(len(low) == 46, "Unexpected number of below-threshold scores")
    return total, low


def setup_plotting(font):
    target = "Arial"
    if font:
        font_manager.fontManager.addfont(font)
        target = font_manager.FontProperties(fname=font).get_name()
    plt.rcParams.update({
        "font.family": target, "font.size": 12, "text.color": "#142238",
        "axes.labelcolor": "#334966", "axes.titlecolor": "#142238",
        "axes.edgecolor": "#d9e2eb", "axes.axisbelow": True,
        "xtick.color": "#52637d", "ytick.color": "#52637d",
        "axes.unicode_minus": False, "savefig.facecolor": "white",
    })


def style_axis(axis):
    for side in ("top", "right"):
        axis.spines[side].set_visible(False)
    axis.grid(axis="y", color="#e2e9f0", linewidth=0.8)
    axis.tick_params(length=0, pad=8)


def plot_performance(output, days, series):
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(11, 7.25), sharex=True)
    fig.subplots_adjust(left=.10, right=.955, top=.81, bottom=.13, hspace=.30)
    fig.text(.10, .94, "Net Value and Drawdown: Three Strategies", fontsize=23, weight="bold")
    fig.text(.10, .893, "SPY + GLD | 2022–2025 sealed test | USD 100,000 starting equity per strategy", color="#52637d")
    # Show the initial equity before the first close so the chart and the drawdown peak share a base.
    x = [date(2022, 1, 1)] + [date.fromisoformat(day) for day in days]
    for strategy, (values, gaps) in series.items():
        color, pattern, label = COLORS[strategy]
        width = 2.65 if strategy == "turtle" else 1.65
        top.plot(x, [1] + [float(v / START) for v in values],
                 color=color, linestyle=pattern, linewidth=width, label=label)
        bottom.plot(x, [0] + [-float(v) for v in gaps],
                    color=color, linestyle=pattern, linewidth=width)
    top.set_ylabel("Net value (start = 1)")
    bottom.set_ylabel("Drawdown (%)")
    top.legend(loc="upper left", frameon=False, ncols=3, fontsize=11)
    bottom.xaxis.set_major_locator(mdates.YearLocator())
    bottom.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    bottom.set_xlim(date(2022, 1, 1), date(2025, 12, 31))
    for axis in (top, bottom):
        style_axis(axis)
    fig.text(.10, .042, "Rule only and Rule + AI overlap every day. Source: first T13 sealed archive.", color="#52637d", fontsize=11)
    fig.savefig(output / "en-t15-performance.png", dpi=175)
    plt.close(fig)


def plot_case(output, gld, trades, candidates, low):
    buy, sell = [fill for fill in trades if fill["symbol"] == "GLD"
                 and fill["fill_date"] in ("2022-02-14", "2022-04-26")]
    signal = candidates["GLD", buy["signal_date"]]
    case = next(row for row in low if (row["symbol"], row["signal_date"]) == ("GLD", "2022-03-04"))
    by_day = {row["date"]: row for row in gld}
    exit_signal = by_day[sell["signal_date"]]
    stop = D(buy["fill_price"]) - 2 * D(signal["atr_20"])
    require(buy["side"] == "buy" and sell["reason"] == "channel_exit"
            and int(buy["quantity"]) == int(sell["quantity"]) == int(case["ai_shares_at_decision"]),
            "Unexpected trade in the GLD case")

    window = [row for row in gld if "2022-02-08" <= row["date"] <= "2022-04-28"]
    x = [date.fromisoformat(row["date"]) for row in window]
    entry_day = date.fromisoformat(buy["fill_date"])
    exit_day = date.fromisoformat(sell["fill_date"])
    fig, axis = plt.subplots(figsize=(11, 5.65))
    fig.subplots_adjust(left=.09, right=.96, top=.77, bottom=.16)
    fig.text(.09, .92, "Low Score While Holding GLD", fontsize=22, weight="bold")
    fig.text(.09, .856, "February–April 2022 | Rule only and Rule + AI share every fill and exit", color="#52637d")
    axis.axvspan(entry_day, exit_day, color="#dbeee9", alpha=.64, linewidth=0)
    axis.plot(x, [float(row["close"]) for row in window], color="#1c415d", linewidth=2, label="Daily close")
    axis.hlines(float(stop), entry_day, exit_day, color="#a2474b", linewidth=1.45, linestyle="--",
                label=f"Initial stop {stop:.2f}")
    items = [
        (signal["signal_date"], signal["close"], "02-11 breakout", (3, 37), "D", "#2b607d"),
        (buy["fill_date"], buy["fill_price"], "02-14 open: buy 79", (17, -35), "^", "#08766d"),
        ("2022-03-04", by_day["2022-03-04"]["close"], "03-04 probability 0.4760\n79 shares already held; no new order",
         (3, 68), "o", "#b9530f"),
        (exit_signal["date"], exit_signal["close"], "04-25 close below exit channel", (-142, 82), "D", "#2b607d"),
        (sell["fill_date"], sell["fill_price"], "04-26 open: sell 79", (-142, -19), "v", "#08766d"),
    ]
    for day, value, label, offset, marker, color in items:
        point = (date.fromisoformat(day), float(value))
        axis.scatter(*point, color=color, marker=marker, s=45, zorder=4)
        axis.annotate(label, point, xytext=offset, textcoords="offset points", color=color, fontsize=10,
                      arrowprops={"arrowstyle": "-", "color": color, "linewidth": .8}, zorder=5)
    style_axis(axis)
    axis.set_ylim(167.6, 198.3)
    axis.set_ylabel("Adjusted price (USD)")
    axis.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=mdates.MO, interval=2))
    axis.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d"))
    axis.legend(loc="upper right", bbox_to_anchor=(1, 1.14), frameon=False, ncols=2, fontsize=10)
    fig.text(.09, .046, "Shaded area is the holding period. Fills use transaction prices; signal markers use closes.",
             fontsize=11, color="#52637d")
    fig.savefig(output / "en-t15-gld-case.png", dpi=175)
    plt.close(fig)


def plot_funnel(output, counts, low, summary):
    groups = ("SPY", "GLD", "Total")
    by_symbol = Counter(row["symbol"] for row in low)
    for symbol in SYMBOLS:
        archived = summary["by_symbol"][symbol]
        require((counts[symbol, "1"], counts[symbol, "0"], by_symbol[symbol], 0)
                == (archived["accepted"], archived["rejected"], archived["ai_held_low_score"],
                    archived["ai_flat_low_score"]), f"{symbol}: candidate totals differ from archive")
    passed = [counts[symbol, "1"] for symbol in SYMBOLS]
    rejected = [counts[symbol, "0"] for symbol in SYMBOLS]
    for values in (passed, rejected):
        values.append(sum(values))
    fig, axis = plt.subplots(figsize=(11, 5.65))
    fig.subplots_adjust(left=.13, right=.96, top=.70, bottom=.21)
    fig.text(.13, .92, "Sealed Candidate Funnel", fontsize=23, weight="bold")
    fig.text(.13, .851, "262 candidates → 216 accepted, 46 low score → all already held → 0 flat rejections",
             color="#52637d", fontsize=12)
    levels = range(len(groups))
    axis.barh(levels, passed, height=.46, color="#08766d", label="At or above 0.50")
    axis.barh(levels, rejected, height=.46, left=passed, color="#ac500d", label="Low score, already held")
    axis.set_yticks(list(levels), groups)
    axis.invert_yaxis()
    axis.set_xlim(0, 310)
    axis.set_xlabel("Candidates")
    for i, (ok, low_count) in enumerate(zip(passed, rejected)):
        axis.text(ok / 2, i, str(ok), ha="center", va="center", color="white", weight="bold")
        axis.text(ok + low_count + 3, i, f"{ok + low_count} total ({low_count} low)",
                  va="center", fontsize=10, color="#334966")
    style_axis(axis)
    axis.grid(False, axis="y")
    axis.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.035), ncols=2)
    fig.text(.13, .075, "SPY and GLD both have 0 flat low-score rejections. Accepted signals still need a flat account.",
             color="#52637d", fontsize=11)
    fig.savefig(output / "en-t15-candidate-funnel.png", dpi=175)
    plt.close(fig)


def plot_gap_stop(output, gld, trades, candidates):
    buy, sell = [fill for fill in trades if fill["symbol"] == "GLD" and fill["signal_date"] == "2022-01-19"]
    signal = candidates["GLD", buy["signal_date"]]
    stop = D(buy["fill_price"]) - 2 * D(signal["atr_20"])
    require(stop == D("169.2216898184") and buy["quantity"] == sell["quantity"] == "80"
            and sell["reason"] == "gap_stop" and D(sell["fill_price"]) <= stop, "Unexpected GLD gap-stop record")
    window = [row for row in gld if "2022-01-14" <= row["date"] <= "2022-01-28"]
    date_index = {row["date"]: i for i, row in enumerate(window)}
    x = list(range(len(window)))
    entry, exit_day = date_index[buy["fill_date"]], date_index[sell["fill_date"]]
    fig, axis = plt.subplots(figsize=(11, 5.65))
    fig.subplots_adjust(left=.09, right=.96, top=.76, bottom=.17)
    fig.text(.09, .92, "GLD Breakout Entry and Gap Stop", fontsize=22, weight="bold")
    fig.text(.09, .856, "January 2022 | Both strategies buy and sell 80 shares", color="#52637d")
    axis.axvspan(entry, exit_day, color="#dbeee9", alpha=.64, linewidth=0)
    axis.vlines(x, [float(r["low"]) for r in window], [float(r["high"]) for r in window],
                color="#9bb0c2", linewidth=1.4, label="Daily high–low")
    axis.plot(x, [float(r["close"]) for r in window], color="#1c415d", marker=".", linewidth=2,
              label="Daily close")
    axis.hlines(float(stop), entry, exit_day, color="#a2474b", linewidth=1.45, linestyle="--",
                label="Initial stop 169.2217")
    points = [
        (date_index[signal["signal_date"]], signal["close"], "01-19 breakout close 172.08\nScore 0.6155",
         (-64, 34), "D", "#2b607d"),
        (entry, buy["fill_price"], "01-20 open: buy 172.31", (10, 29), "^", "#08766d"),
        (exit_day, sell["fill_price"], "01-27 open below stop\nSell at 168.02", (-117, 70), "v", "#a2474b"),
    ]
    for pos, price, label, offset, marker, color in points:
        point = (pos, float(price))
        axis.scatter(*point, color=color, marker=marker, s=50, zorder=4)
        axis.annotate(label, point, xytext=offset, textcoords="offset points", color=color, fontsize=10,
                      arrowprops={"arrowstyle": "-", "color": color, "linewidth": .8}, zorder=5)
    axis.set_xticks(x, [row["date"][5:] for row in window])
    axis.set_ylabel("Adjusted price (USD)")
    axis.set_ylim(166, 176.3)
    axis.legend(frameon=False, loc="upper right", bbox_to_anchor=(1, 1.16), ncols=3, fontsize=10)
    style_axis(axis)
    fig.text(.09, .055, "Shaded area is the holding period. A gap through the stop fills at the simulated open.",
             fontsize=11, color="#52637d")
    fig.savefig(output / "en-t15-gld-gap-stop.png", dpi=175)
    plt.close(fig)


def plot_diagnostics(output, low):
    observed = sorted((row for row in low if row["diagnostic_status"] == "observed"),
                      key=lambda row: row["net_return_pct"])
    missing = len(low) - len(observed)
    positive = sum(row["net_return_pct"] > 0 for row in observed)
    negative = sum(row["net_return_pct"] < 0 for row in observed)
    fig, axis = plt.subplots(figsize=(11, 5.65))
    fig.subplots_adjust(left=.095, right=.96, top=.78, bottom=.18)
    fig.text(.095, .92, "Low-Score Candidates: Ten-Day Returns", fontsize=22, weight="bold")
    fig.text(.095, .856, f"{len(low)} low-score signals | {len(observed)} observed: {positive} positive, {negative} negative | {missing} incomplete",
             color="#52637d")
    colors = {"SPY": "#ac500d", "GLD": "#08766d"}
    for symbol in SYMBOLS:
        points = [(i, float(row["net_return_pct"])) for i, row in enumerate(observed, start=1)
                  if row["symbol"] == symbol]
        axis.scatter(*zip(*points), s=43, marker="D" if symbol == "SPY" else "o",
                     label=symbol, color=colors[symbol], zorder=3)
    axis.axhline(0, color="#70859b", linewidth=1.0, linestyle="--")
    axis.set_xlim(.2, len(observed) + .8)
    axis.set_xlabel("Observed candidates, sorted by ten-day net return")
    axis.set_ylabel("Ten-day net return (%)")
    axis.legend(frameon=False, ncols=2, loc="upper left")
    style_axis(axis)
    fig.text(.095, .055, "Post-hoc diagnostic: next-open entry and tenth-close exit. Every signal was already held.",
             color="#52637d", fontsize=11)
    fig.savefig(output / "en-t15-ten-day-diagnostic.png", dpi=175)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--font", help="Optional local font file")
    args = parser.parse_args()
    root, output = args.repo_root, args.output_dir
    for relative_path, expected in HASHES.items():
        path = root / relative_path
        require(hashlib.sha256(path.read_bytes()).hexdigest() == expected, f"Archive or input changed: {path}")
    market = {symbol: read_csv(root / MARKET / f"{symbol}_2010_2025.csv") for symbol in SYMBOLS}
    candidates = indexed(read_csv(root / CANDIDATES), ("symbol", "signal_date"))
    days, series, metrics, trades = reconcile(root / ARCHIVE, market)
    counts, low = rejected_diagnostics(root / ARCHIVE, market, candidates)
    output.mkdir(parents=True, exist_ok=True)
    with (output / "t15-low-score-diagnostic.csv").open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=list(low[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(low)
    setup_plotting(args.font)
    plot_performance(output, days, series)
    plot_case(output, market["GLD"], trades, candidates, low)
    summary = json.loads((root / ARCHIVE / "summary.json").read_text(encoding="utf-8"))
    plot_funnel(output, counts, low, summary)
    plot_gap_stop(output, market["GLD"], trades, candidates)
    plot_diagnostics(output, low)
    for name, metrics_row in metrics.items():
        print(name, metrics_row)
    print("Score counts:", dict(counts))
    for symbol in (*SYMBOLS, "ALL"):
        sample = [r for r in low if r["symbol"] == symbol or symbol == "ALL"]
        returns = [r["net_return_pct"] for r in sample if r["diagnostic_status"] == "observed"]
        print(symbol, "total, observed, positive, negative, mean, median:",
              len(sample), len(returns), sum(r > 0 for r in returns), sum(r < 0 for r in returns),
              mean(returns), median(returns))


if __name__ == "__main__":
    main()
