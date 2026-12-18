"""Reproduce the development selection and run the cross-fund trading experiment."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from threadpoolctl import threadpool_limits

from scripts.entry_study import ARCHIVE, METRIC_FIELDS, METRIC_HASH
from scripts.risk_features import build_panel
from scripts.risk_models import FOLDS, boundaries, development_run, fit_models, write_rows
from scripts.risk_panel import DEVELOPMENT, TRANSFER, PANEL, digest, read_panel
from scripts.risk_replay import run_window
from scripts.risk_statistics import summarize
from scripts.run_t09_backtest import frozen_rows


RESEARCH = Path(__file__).resolve().parents[1] / "research"


def verify_selection(selection):
    saved = json.loads((RESEARCH / "selection.json").read_text(encoding="utf-8"))
    for field in ("development", "final_development_session", "range_model", "payoff_model", "panel_manifest_sha256"):
        if selection[field] != saved[field]:
            raise ValueError(f"Selection mismatch for {field}")
    for metric in ("mean_abs_log_error", "payoff_rank_correlation"):
        for name, value in saved["pooled"][metric].items():
            np.testing.assert_allclose(selection["pooled"][metric][name], value, atol=1e-9, rtol=0)


def original_check(rows):
    reference = next(r for r in frozen_rows(ARCHIVE / "metrics.csv", METRIC_HASH) if r["strategy"] == "turtle")
    result = next(r for r in rows if r["model"] == "full")
    for field in METRIC_FIELDS:
        if result[field] != float(reference[field]):
            raise ValueError(f"Original baseline mismatch: {field}")


def save_window(location, panel, symbols, begin, end, models, selection):
    location.mkdir()
    records, curves = run_window(panel, symbols, begin, end, models, selection)
    if location.name == "original-2022":
        original_check(records["metrics"])
    report = summarize(panel, symbols, begin, end, models[0], selection["range_model"], records, curves)
    for name, rows in records.items():
        write_rows(location / (name + ".csv"), rows)
    (location / "diagnostics.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n",
                                                 encoding="utf-8", newline="\n")
    scores = report["scores"]
    print(location.name, scores["matured"], "entries, relative reductions (%)",
          round(scores["error_reduction_pct"], 3), round(scores["tracking_reduction_pct"], 3), flush=True)


def run_to(output):
    if output.exists():
        raise FileExistsError(f"Please choose a new output path: {output}")
    if set(DEVELOPMENT) & set(TRANSFER):
        raise ValueError("Development and transfer panels overlap")
    selection, validation = development_run()
    verify_selection(selection)
    data = read_panel(DEVELOPMENT + TRANSFER)
    panel = build_panel(data)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        staged = Path(temp) / "study"
        staged.mkdir()
        write_rows(staged / "validation.csv", validation)
        audit = {"method": selection, "design_sha256": digest(RESEARCH / "design.md"),
                 "data_sha256": digest(PANEL / "manifest.json"), "windows": {}}
        for first, last in (*FOLDS, (2022, 2025)):
            begin, end = boundaries(panel["SPY"].dates, first, last)
            models = fit_models(panel, begin)
            audit["windows"][str(first)] = dict(
                training_end=panel["SPY"].dates[begin - 1], first=panel["SPY"].dates[begin],
                last=panel["SPY"].dates[end - 1], sessions=end - begin, daily_fit=models[0].n,
                payoff_fit=models[1].n, median_payoff=models[1].medians, constant_log_ratio=models[0].constant,
            )
            sets = {"development": DEVELOPMENT, "transfer": TRANSFER}
            if first == 2022:
                sets["original"] = ("SPY", "GLD")
            for group, symbols in sets.items():
                location = staged / f"{group}-{first}"
                save_window(location, panel, symbols, begin, end, models, selection)
        (staged / "audit.json").write_text(json.dumps(audit, indent=2, allow_nan=False) + "\n",
                                            encoding="utf-8", newline="\n")
        staged.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    with threadpool_limits(limits=1):
        run_to(parser.parse_args().output)
