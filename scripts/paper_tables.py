"""Create the financial sensitivity appendix from the evaluation CSVs without manual rounding."""

import argparse
from pathlib import Path

from scripts.risk_audit import groupby, read_csv


SETS = ("panel/transfer-2022", "replication/replication-2022", "panel/original-2022", "replication/later-2026")
NAMES = {
    "full": r"Rule, 0.50\%", "mid": r"Midpoint, 0.375\%", "short": "Five-session mean",
    "constant": "Median adjustment", "har": "Three-horizon model", "range": "Direct range forecast",
    "payoff": "Payoff tiers", "mix": "Range and payoff mix", "cheap": "Fee tiers, ATR",
    "forecast_cheap": "Fee tiers, forecast", "forest_gate": "Payoff filter",
    "cost_gate": "Fee filter, ATR", "forecast_gate": "Fee filter, forecast",
}
CHANGES = (
    (2, 20, 3, "all_10", "logit"), (12, 20, 3, "all_10", "logit"),
    (12, 252, 20, "all_10", "logit"), (12, 252, 20, "flat_10", "logit"),
    (12, 252, 20, "exit_sign", "logit"), (12, 252, 20, "exit_sign", "forest"),
    (12, 252, 20, "exit_payoff", "ridge"), (2, 252, 20, "exit_payoff", "forest"),
    (12, 252, 20, "exit_payoff", "forest"),
)
LABELS = {"all_10": "Ten-day sign", "flat_10": "Ten-day sign, flat", "exit_sign": "Exit sign",
          "exit_payoff": "Exit payoff"}
PREAMBLE = r"""\section{Additional policy comparisons}
\label{app:controls}
\begin{table}[h]
\centering
\caption{All 13 planned policies at 10 basis points per side. Net returns and maximum drawdowns (DD) are in percent. All columns except the last cover 2022--2025. The last column covers January through November 2026 with the same 2021 fit.}
\small
\begin{tabular}{@{}lrrrrrr@{}}
\toprule
& \multicolumn{2}{c}{Panel A} & \multicolumn{2}{c}{Panel B} & SPY, GLD & A+B\\
\cmidrule(lr){2-3}\cmidrule(lr){4-5}
Policy & Net & DD & Net & DD & Net & 2026 net\\
\midrule"""
SECOND = r"""\bottomrule
\end{tabular}
\end{table}

\begin{table}[h]
\centering
\caption{Selected follow-up comparisons. Values are cumulative return changes relative to the 0.50\% rule, in percentage points. SPY and GLD form a descriptive subset of the training universe. The first two rows use three features and a 20-session warm-up. All remaining rows use 20 features and a 252-session warm-up.}
\small
\begin{tabular}{@{}lrrlrrrr@{}}
\toprule
Training target & Funds & Rows & Learner & Pair & A & B & 2026\\
\midrule"""
END = r"""\bottomrule
\end{tabular}
\end{table}

\paragraph{Reading the comparisons.}
The three-feature logistic model uses 20-day return, breakout distance in ATR units and ATR relative to price. Expanding its training set had opposite effects in A and B. With the same 20 features and forest settings, predicting payoff magnitude improved returns in both panels relative to predicting a win. Fitting the forest to SPY and GLD alone left only 95 trades. These exploratory comparisons did not enter model selection.

\paragraph{Calendar and replacement checks.}
For A+B, refitting through 2025 and starting in cash in January 2026 reduced the filter's shortfall from 0.083 to 0.025 points. Over the continuous history, a filter allowed to trade only when a parallel, unfiltered account was flat earned 2.48\%. Allowing the usual later breakouts raised that result to 3.19\%. Both fell short of the rule's 4.50\%.

\paragraph{Does a simple range adjustment explain the gain?}
In A+B, the two-median rule reduced continuous loss from 0.2601 to 0.2326. The richer forecast reached 0.2193, a further 5.71\% reduction [3.33, 8.02]. Its gain over the two-median rule was 6.47\% and 6.61\% in A and B in 2022--2025. Removing SPY information raised continuous loss to 0.2243. Omitting trend and drawdown measures gave 0.2227, omitting local range and dispersion gave 0.2222, and omitting gaps and bar shape gave 0.2188. The last group added little in this analysis.
"""


def number(x):
    return "$" + format(float(x), ".3f") + "$"


def create(root, dest):
    tables = [{r["model"]: r for r in read_csv(root / f / "metrics.csv")} for f in SETS]
    lines = [PREAMBLE]
    for k, title in NAMES.items():
        if k == "forest_gate":
            lines.append(r"\midrule")
        cells = [number(d[k][field]) for d in tables[:2] for field in ("cumulative_return_pct", "max_drawdown_pct")]
        cells.extend(number(d[k]["cumulative_return_pct"]) for d in tables[2:])
        lines.append(" & ".join([title, *cells]) + r"\\")
    lines.append(SECOND)
    groups = groupby(read_csv(root / "checks" / "ablation.csv"), "window")
    labels = [Path(k).name for k in (SETS[2], SETS[0], SETS[1], SETS[3])]
    fields = ("fit_funds", "warmup", "features", "target", "learner")
    for i, key in enumerate(CHANGES):
        if i == 2:
            lines.append(r"\midrule")
        chosen = [next(x for x in groups[name] if tuple(x[k] for k in fields) == tuple(map(str, key)))
                  for name in labels]
        row = [LABELS[key[3]], str(key[0]), format(int(chosen[0]["n_fit"]), ","), key[4].capitalize()]
        lines.append(" & ".join(row + [number(x["gain_pp"]) for x in chosen]) + r"\\")
    lines.append(END)
    dest.parent.mkdir(exist_ok=True, parents=True)
    dest.write_text("\n".join(lines), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("output"))
    parser.add_argument("--dest", type=Path, default=Path("output/final/comparisons.tex"))
    args = parser.parse_args()
    create(args.root, args.dest)
