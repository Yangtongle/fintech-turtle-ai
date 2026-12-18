"""Evaluate an additional ETF set and subsequent calendar period with the same through-2021 fits."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from threadpoolctl import threadpool_limits

from scripts.replication_panel import LATER, PLAN, REPLICATION, SNAPSHOT, read_replication
from scripts.risk_features import build_panel
from scripts.risk_models import boundaries, fit_models
from scripts.risk_panel import DEVELOPMENT, PANEL, digest, read_panel
from scripts.run_risk_study import RESEARCH, save_window


def frozen_fit():
    selection = json.loads((RESEARCH / "selection.json").read_text(encoding="utf-8"))
    if selection["panel_manifest_sha256"] != digest(PANEL / "manifest.json"):
        raise ValueError("Changed fitting data manifest")
    if selection["range_model"] != "blend" or selection["payoff_model"] != "forest":
        raise ValueError("Unexpected model choices")
    data = read_panel(DEVELOPMENT)
    history = build_panel({s: [r for r in rows if r["date"] < "2022-01-01"] for s, rows in data.items()})
    if selection["final_development_session"] != history["SPY"].dates[-1]:
        raise ValueError("Wrong estimation cutoff")
    models = fit_models(history, len(history["SPY"].dates))
    if (models[0].n, models[1].n) != (33168, 623):
        raise ValueError("Unexpected training sample")
    return models, selection


def run_to(output):
    if output.exists():
        raise FileExistsError(output)
    models, selection = frozen_fit()
    data = read_replication()
    output.parent.mkdir(exist_ok=True, parents=True)
    audit = dict(plan_sha256=digest(PLAN), data_sha256=digest(SNAPSHOT / "manifest.json"),
                 selection_sha256=digest(RESEARCH / "selection.json"), fit_end="2021-12-31",
                 range_n=models[0].n, payoff_n=models[1].n, windows={})
    with TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp) / "replication"
        staged.mkdir()
        for first, last, name, symbols in ((2022, 2025, "replication-2022", REPLICATION),
                                            (2026, 2026, "later-2026", LATER)):
            if first == 2022:
                source = {s: [r for r in data[s] if r["date"] < "2026-01-01"] for s in symbols}
                source.update(read_panel(("SPY",)))
            else:
                source = data
            panel = build_panel(source)
            dates = panel["SPY"].dates
            begin, end = boundaries(dates, first, last)
            audit["windows"][name] = dict(first=dates[begin], last=dates[end-1], sessions=end-begin,
                                          symbols=list(symbols))
            save_window(staged / name, panel, symbols, begin, end, models, selection)
        (staged / "audit.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8", newline="\n")
        staged.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    with threadpool_limits(limits=1):
        run_to(parser.parse_args().output)
