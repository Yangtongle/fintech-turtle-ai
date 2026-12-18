"""Create a self-contained Chinese evidence viewer from the reconciled ledgers."""

import argparse
import json
from pathlib import Path

from scripts.risk_audit import BASE, groupby, read_csv, read_json


def gate_data(root, folder, label):
    path = root / folder
    metrics = {r["model"]: r for r in read_csv(path / "metrics.csv")}
    trades = read_csv(path / "trades.csv")
    funds = len(set(t["symbol"] for t in trades))
    daily = groupby(read_csv(path / "daily.csv"), "model")
    curves = [[a["date"], *(round(100 * (float(x["equity"])/(50000*funds)-1), 5) for x in (a,b))]
              for a, b in zip(daily["full"], daily["forest_gate"], strict=True)]
    summary = [[float(metrics[m][k]) for k in ("cumulative_return_pct", "max_drawdown_pct", "buy_count",
                                               "average_capital_use_pct", "total_fees")]
               for m in ("full", "forest_gate")]
    data = dict(label=label, funds=funds, curves=curves, summary=summary)
    if folder.startswith("rolling"):
        return data
    detail = root / "controls" / path.name
    ctrl = read_json(detail / "controls.json")
    sample = ctrl["controls"]["matched_count"]
    data["rotations"] = [sample["at_least_observed"], ctrl["controls"]["samples"]]
    data["contrib"] = ctrl["contributions"]
    data["ci"] = read_json(path / "diagnostics.json")["intervals"]["20"]["forest_gate_minus_full_pp"]
    lookup = {(t["symbol"], t["signal_date"], t["model"]): t for t in trades}
    ledger = []
    for row in read_csv(detail / "decisions.csv"):
        key = row["symbol"], row["signal_date"]
        a, b = (lookup.get((*key, m)) for m in ("full", "forest_gate"))
        def value(t):
            return None if t is None else round(float(t["net_usd"]), 2)
        item = a or b or {}
        ledger.append([*key, round(float(row["score_r"]), 6), int(row["accepted"]),
                       int(row["rule_invested"]), int(row["forest_invested"]), value(a), value(b),
                       item.get("entry_date", ""), item.get("exit_date", "")])
    data["ledger"] = sorted(ledger, key=lambda r: (r[1], r[0]))
    return data


def cohort(root, sub, label):
    path = root / sub
    info = read_json(path / "diagnostics.json")
    records = info["scores"]
    metrics = {m["model"]: m for m in read_csv(path / "metrics.csv")}
    return dict(label=label, names=info["funds"] if isinstance(info["funds"], list) else None,
                n=records["matured"], change=records["error_reduction_pct"],
                before=records["mae_log"]["atr"], after=records["mae_log"]["blend"],
                band=records["tracking"], profits=metrics, ci=info["intervals"]["forecast_gain_pct"],
                return_ci=info["intervals"]["neutral_minus_mid_pp"],
                tracking_ci=info["intervals"]["neutral_tracking_gain_pct"])


def sample_orders(root):
    history = {}
    for sub in ("sizing", "size-validation/continuous"):
        for r in read_csv(root / sub / "entries.csv"):
            history.setdefault(r["symbol"], []).append([
                r["signal_date"], r["entry_date"], r["exit_date"],
                *(round(float(r[k]), 7) for k in ("atr", "range_blend", "target_range", "entry_price")),
                *[[int(r["q_"+m]), round(float(r["equity_"+m]), 4), round(float(r["pnl_"+m]), 4)]
                  for m in ("mid", "range", "neutral")]])
    return history


def build(root, filename):
    sizing = root / "sizing"
    results = read_json(sizing / "diagnostics.json")
    annual = read_csv(root / "rolling" / "continuous" / "annual.csv")
    score = results["scores"]
    data = dict(annual=annual, ci=results["intervals"]["20"]["forecast_gain_pct"],
                improved=sum(v["error_reduction_pct"] > 0 for v in results["funds"].values()),
                changed=score["changed_qty"], tracking=score["tracking"],
                profit={r["model"]: r for r in read_csv(sizing / "metrics.csv")})
    sets = (("panel/transfer-2022", "16 只 · 第一组 · 2022–2025"),
            ("replication/replication-2022", "20 只 · 复核组 · 2022–2025"),
            ("panel/original-2022", "SPY + GLD · 2022–2025"),
            ("replication/later-2026", "36 只 · 2026 年 1–11 月"),
            ("rolling/continuous", "36 只 · 连续 · 2016–2026"),
            ("panel/transfer-2016", "16 只 · 对照 · 2016–2018"),
            ("panel/transfer-2019", "16 只 · 对照 · 2019–2021"))
    data["gates"] = [gate_data(root, path, label) for path, label in sets]
    labels = (("pooled", "全部 60 只"), ("size-validation/prior", "前两组 36 只"),
              ("size-validation/continuous", "追加复核 24 只"))
    data["panels"] = [cohort(root, s, title) for s, title in labels]
    data["sampleOrders"] = sample_orders(root)
    if sum(map(len, data["sampleOrders"].values())) != data["panels"][0]["n"]:
        raise ValueError("Missing simulated orders")
    template = (BASE / "research" / "explorer.html").read_text(encoding="utf-8")
    embed = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    filename.parent.mkdir(parents=True, exist_ok=True)
    filename.write_text(template.replace("<!--EVIDENCE-->", embed), encoding="utf-8", newline="\n")
    print(filename, filename.stat().st_size, "bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=BASE / "output")
    parser.add_argument("--save", type=Path, default=BASE / "output" / "研究结果.html")
    args = parser.parse_args()
    build(args.root, args.save)
