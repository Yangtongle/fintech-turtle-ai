"""Freeze and use the 2021 payoff gate and range forecast. No live order routing."""

import argparse
import json
import math
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

import numpy as np
from threadpoolctl import threadpool_limits

from scripts.replication_panel import LATER, REPLICATION, read_replication
from scripts.risk_audit import check_sha, close_enough, read_csv, read_json, require
from scripts.risk_features import PAYOFF, RANGE, build_panel, payoff_training
from scripts.risk_panel import DEVELOPMENT, FUNDS, PANEL, digest, read_panel
from scripts.size_panel import FUNDS as ADDITIONAL, load_funds


def encode(models):
    risk, payoff = models
    # sklearn 1.9.1 histogram trees use double comparisons and already scaled leaf values.
    # Store only numeric splits and leaf values, never pickled executable objects.
    boosting = []
    for (tree,) in risk.boost._predictors:
        nodes = []
        for n in tree.nodes:
            require(not n["is_categorical"], "Unexpected categorical branch")
            nodes.append([float(n["value"])] if n["is_leaf"] else
                         [int(n["feature_idx"]), float(n["num_threshold"]), int(n["left"]), int(n["right"])])
        boosting.append(nodes)
    scaler, linear = risk.ridge.steps[0][1], risk.ridge.steps[1][1]
    ridge = dict(mean=scaler.mean_.tolist(), scale=scaler.scale_.tolist(),
                 intercept=float(linear.intercept_), weights=linear.coef_.tolist())
    forest = []
    for estimator in payoff.forest.estimators_:
        tree = estimator.tree_
        nodes = []
        for k in range(tree.node_count):
            nodes.append([float(tree.value[k, 0, 0])] if tree.children_left[k] == -1 else
                         [int(tree.feature[k]), float(tree.threshold[k]),
                          int(tree.children_left[k]), int(tree.children_right[k])])
        forest.append(nodes)
    return dict(version=2, trained_to="2021-12-31", funds=list(DEVELOPMENT),
                payoff_threshold=payoff.medians["forest"],
                data_manifest_sha256=digest(PANEL / "manifest.json"),
                range_fields=list(RANGE), payoff_fields=list(PAYOFF), ridge=ridge,
                boost_initial=float(risk.boost._baseline_prediction[0,0]), boost=boosting, forest=forest)


def leaf(tree, features):
    node = tree[0]
    for _ in range(64):
        if len(node) == 1:
            return node[0]
        field, limit, left, right = node
        node = tree[left if features[field] <= limit else right]
    raise ValueError("Invalid tree depth")


def score(model, asset, i):
    require(asset.dates[i] > model["trained_to"], "Use a date after training")
    require(list(PAYOFF) == model["payoff_fields"] and list(RANGE) == model["range_fields"], "Field mismatch")
    x = [float(asset.features[k][i]) for k in RANGE]
    # Tree regressors compare a float32 input against double thresholds.
    z = [float(np.float32(asset.features[k][i])) for k in PAYOFF]
    require(all(map(math.isfinite, x+z)), "Invalid input features")
    ridge = model["ridge"]
    linear = ridge["intercept"] + sum((value - mu) * w / scale for value, mu, w, scale in
                                      zip(x, ridge["mean"], ridge["weights"], ridge["scale"], strict=True))
    boost = model["boost_initial"] + sum(leaf(t, x) for t in model["boost"])
    forest = sum(leaf(t, z) for t in model["forest"]) / len(model["forest"])
    ratio = math.exp((linear + boost) * .5)
    return dict(predicted_r=forest, accept_forest_gate=int(forest > 0), atr=float(asset.atr[i]),
                budget_payoff=.005 if forest > model["payoff_threshold"] else .0025,
                budget_neutral=max(.0025, min(.005, .00375/(ratio*model["adjustment"]))),
                range_blend=float(asset.atr[i] * ratio), budget_range=max(.0025, min(.005, .00375/ratio)))


def check_panel(model, panel, path):
    rows = read_csv(path / "signals.csv")
    for row in rows:
        asset = panel[row["symbol"]]
        day = row["signal_date"]
        require(day in asset.signals, "Unexpected decision date")
        values = score(model, asset, asset.index[day])
        for name, result in values.items():
            if name != "budget_neutral" or name in row:
                close_enough(result, row[name], name)
    return len(rows)


def export(root, destination):
    from scripts.run_replication import frozen_fit
    from scripts.risk_sizing import corrections

    if destination.exists():
        raise FileExistsError(destination)
    models, _ = frozen_fit()
    panel = build_panel(read_panel(FUNDS))
    cutoff = panel["SPY"].index["2022-01-03"]
    export_data = encode(models)
    export_data["adjustment"] = corrections(panel, cutoff, models[0])["neutral"]
    serialized = json.dumps(export_data, allow_nan=False, separators=(",", ":")) + "\n"
    model = json.loads(serialized)
    _, y = payoff_training(panel, DEVELOPMENT, cutoff)
    n = {}
    for label in ("development-2022", "transfer-2022"):
        n[label] = check_panel(model, panel, root / "panel" / label)
    extra = read_replication()
    new = {s: [r for r in extra[s] if r["date"] < "2026-01-01"] for s in REPLICATION}
    new.update(read_panel(("SPY",)))
    n["replication-2022"] = check_panel(model, build_panel(new), root / "replication" / "replication-2022")
    n["later-2026"] = check_panel(model, build_panel(extra), root / "replication" / "later-2026")
    last_panel = build_panel({"SPY": extra["SPY"], **load_funds()})
    for window in ("fixed-2022", "fixed-2026"):
        n[window] = check_panel(model, last_panel, root / "size-validation" / window)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as scratch:
        stage = Path(scratch) / "model"
        stage.mkdir()
        filename = stage / "turtle-2021.json"
        filename.write_text(serialized, encoding="utf-8", newline="\n")
        summary = dict(trained_to=model["trained_to"], file=filename.name, sha256=digest(filename),
                       training=dict(daily_fit=models[0].n, trades=len(y), winners=int((y > 0).sum()),
                                     average_win=float(mean(y[y>0])), average_nonwin=float(mean(y[y<=0])),
                                     mean_net_r=float(mean(y))),
                       payoff_trees=len(model["forest"]), payoff_nodes=sum(map(len, model["forest"])),
                       boost_trees=len(model["boost"]), boost_nodes=sum(map(len, model["boost"])),
                       signals_checked=n)
        (stage / "manifest.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
        stage.rename(destination)
    print(json.dumps(summary, indent=2))


def predict_as_of(directory, symbol, day, occupied=False):
    manifest = read_json(directory / "manifest.json")
    path = directory / "turtle-2021.json"
    check_sha(path, manifest["sha256"])
    model = read_json(path)
    if day <= model["trained_to"]:
        raise ValueError("Date must be after 2021-12-31")
    if symbol in ADDITIONAL:
        data = {"SPY": read_replication()["SPY"], symbol: load_funds()[symbol]}
    elif day >= "2026-01-01":
        require(symbol in LATER, "The 2026 experiment covers the 36 evaluation funds")
        extra = read_replication()
        data = {s: extra[s] for s in ("SPY", symbol)}
    elif symbol in REPLICATION:
        data = read_panel(("SPY",))
        data[symbol] = read_replication()[symbol]
    else:
        require(symbol in FUNDS, "Symbol not in the frozen panel")
        data = read_panel(set(("SPY", symbol)))
    asset = build_panel({s: [r for r in raw if r["date"] <= day] for s, raw in data.items()})[symbol]
    require(asset.dates[-1] == day, "Day is not a session in the snapshot")
    decision = dict(symbol=symbol, as_of=day, trained_to=model["trained_to"], occupied=occupied,
                    breakout=day in asset.signals)
    if day not in asset.signals:
        return dict(**decision, entry_action="no_breakout")
    values = score(model, asset, len(asset.dates)-1)
    action = "eligible_next_open" if values["accept_forest_gate"] else "skip"
    return dict(**decision, **values, entry_action="already_held" if occupied else action)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="mode", required=True)
    create = actions.add_parser("export")
    create.add_argument("--root", type=Path, default=Path("output"))
    create.add_argument("--output", type=Path, required=True)
    score_cli = actions.add_parser("score")
    score_cli.add_argument("--model", type=Path, default=Path("output/model"))
    score_cli.add_argument("--symbol", required=True)
    score_cli.add_argument("--date", required=True)
    score_cli.add_argument("--occupied", action="store_true", help="Mark the sleeve as already holding the ETF")
    args = cli.parse_args()
    with threadpool_limits(limits=1):
        if args.mode == "export":
            export(args.root, args.output)
        else:
            print(json.dumps(predict_as_of(args.model, args.symbol.upper(), args.date, args.occupied), indent=2))
