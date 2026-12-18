"""Offline, end-to-end reproduction from the frozen market snapshots.

Invoke from the project root with 'python -m scripts.reproduce_study --output rerun'.
The output path must not already exist. Earlier published outputs are never overwritten.
"""

import argparse
import json
import platform
import subprocess
import sys
import time
from importlib.metadata import version
from pathlib import Path

from scripts.restore_snapshots import check_inputs


BASE = Path(__file__).resolve().parents[1]


def stages(out):
    root = ["--root", str(out)]
    for task, destination in [("entry_study", "experiment"), ("run_risk_study", "panel"),
                              ("run_replication", "replication")]:
        yield task, ["--output", str(out / destination)]
    yield "risk_audit", root + ["--save", str(out / "checks" / "reconciliation.json")]
    yield "risk_controls", root + ["--output", str(out / "controls")]
    yield "risk_ablation", root + ["--save", str(out / "checks" / "ablation.csv")]
    yield "risk_continuity", root + ["--output", str(out / "rolling")]
    yield "risk_sizing", root + ["--output", str(out / "sizing")]
    yield "risk_mechanism", root + ["--output", str(out / "mechanism")]
    yield "size_validation", root + ["--output", str(out / "size-validation")]
    yield "pool_results", root + ["--output", str(out / "pooled")]
    yield "turtle_model", ["export", *root, "--output", str(out / "model")]
    yield "build_explorer", root + ["--save", str(out / "研究结果.html")]
    yield "paper_tables", root + ["--dest", str(out / "final" / "comparisons.tex")]


def reproduce(output):
    check_inputs()
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    runtime = dict(python=platform.python_version(), platform=platform.system(),
                   versions={m: version(m) for m in ("numpy", "scikit-learn", "scipy", "threadpoolctl",
                                                     "filelock", "joblib")}, seconds={})
    for module, arguments in stages(output):
        print("Running", module, flush=True)
        start = time.perf_counter()
        cmd = [sys.executable, "-B", "-X", "utf8", "-m", f"scripts.{module}", *arguments]
        subprocess.run(cmd, cwd=BASE, check=True)
        runtime["seconds"][module] = round(time.perf_counter()-start, 2)
    (output / "checks" / "runtime.json").write_text(json.dumps(runtime, indent=2) + "\n",
                                                   encoding="utf-8", newline="\n")
    print("Reproduced results in", output, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    reproduce(parser.parse_args().output)
