"""Equal-initial-capital return paths used in the ETF payoff comparison."""

from collections import defaultdict
import csv

from scripts.risk_audit import INITIAL


FIXED = {
    2022: ("panel/transfer-2022", "replication/replication-2022", "size-validation/fixed-2022"),
    2026: ("replication/later-2026", "size-validation/fixed-2026"),
}
MODELS = ("full", "forest_gate")


def portfolio_returns(root, folders, funds=60):
    """Pool all sleeves in dollars, matching dates before computing cumulative returns."""
    dates = None
    curves = {name: [] for name in MODELS}
    for folder in folders:
        panel = defaultdict(list)
        with (root / folder / "daily.csv").open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                if row["model"] in MODELS:
                    panel[row["model"]].append((row["date"], float(row["equity"])))
        for name in MODELS:
            calendar = [d for d, _ in panel[name]]
            if not calendar or calendar != sorted(set(calendar)) or (dates is not None and dates != calendar):
                raise ValueError(f"Missing or inconsistent trading dates in {folder} for {name}")
            dates = calendar
            curves[name].append([v for _, v in panel[name]])
    if not dates:
        raise ValueError("No portfolio data")
    result = {name: [100 * (sum(day) / (funds * INITIAL) - 1) for day in zip(*prices, strict=True)]
              for name, prices in curves.items()}
    return dates, result
