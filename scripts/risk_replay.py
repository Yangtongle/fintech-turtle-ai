"""Apply frozen forecasts to the original engine and record paired, executable decisions."""

import math
from decimal import Decimal
from unittest.mock import patch

import numpy as np

from scripts import run_t09_backtest as engine
from scripts.entry_study import metrics, replay, resize
from scripts.risk_features import HORIZON, PAYOFF, RANGE
from scripts.risk_models import predict_events


MID = Decimal("0.00375")
LOW = Decimal("0.0025")
HIGH = Decimal("0.005")
SIZING = ("mid", "short", "constant", "har", "range", "payoff", "mix", "cheap", "forecast_cheap")
GATES = ("forest_gate", "cost_gate", "forecast_gate")


def risk_budget(log_ratio):
    return min(HIGH, max(LOW, MID / Decimal(str(math.exp(log_ratio)))))


def policy_decisions(panel, inputs, models, selection):
    range_model, payoff_model = models
    risk_name, value_name = selection["range_model"], selection["payoff_model"]
    budgets = {name: {} for name in SIZING}
    gates = {name: {} for name in GATES}
    records = {}
    for symbol, (_, signals, _) in inputs.items():
        asset = panel[symbol]
        points = [asset.index[day] for day in signals]
        if not points:
            continue
        risks = predict_events(asset, points, RANGE, range_model)
        scores = predict_events(asset, points, PAYOFF, payoff_model)
        for i in points:
            k = (symbol, asset.dates[i])
            risk = risks[i]
            value = scores[i][value_name]
            ratio = math.exp(risk[risk_name])
            fee = -scores[i]["low_fee"]
            fee_cut = -payoff_model.medians["low_fee"]
            budgets["mid"][k] = MID
            budgets["short"][k] = risk_budget(risk["recent5"])
            budgets["constant"][k] = risk_budget(risk["constant"])
            budgets["har"][k] = risk_budget(risk["har"])
            budgets["range"][k] = risk_budget(risk[risk_name])
            budgets["payoff"][k] = HIGH if value > payoff_model.medians[value_name] else LOW
            budgets["mix"][k] = (budgets["range"][k] + budgets["payoff"][k]) / 2
            budgets["cheap"][k] = HIGH if fee < fee_cut else LOW
            budgets["forecast_cheap"][k] = HIGH if fee / ratio < fee_cut else LOW
            gates["forest_gate"][k] = value > 0
            gates["cost_gate"][k] = fee <= 0.10
            gates["forecast_gate"][k] = fee / ratio <= 0.10
            records[k] = dict(symbol=symbol, signal_date=asset.dates[i], atr=asset.atr[i],
                              fee_r=fee, forecast_fee_r=fee / ratio, predicted_r=value,
                              **{f"range_{name}": asset.atr[i] * math.exp(pred) for name, pred in risk.items()},
                              **{f"budget_{name}": float(plan[k]) for name, plan in budgets.items()},
                              **{f"accept_{name}": int(gate[k]) for name, gate in gates.items()})
    return budgets, gates, records


def simulate(inputs, budgets, gates, fee_bp):
    """Fee shocks change execution costs only. Price rules and model scores remain fixed."""
    with patch.object(engine, "COST", Decimal(fee_bp) / 10000):
        base = replay(inputs)
        policies = {"full": base}
        for name, amounts in budgets.items():
            policies[name] = resize(inputs, base, amounts)
        for name, decisions in gates.items():
            policies[name] = replay(inputs, decisions)
    return policies


def trade_ledger(asset, account, begin):
    """Reconcile every round trip, retaining open positions at their last close."""
    entry = None
    for fill in account.fills:
        if fill.side == "buy":
            if entry is not None:
                raise ValueError("Unpaired purchase")
            i = asset.index[fill.signal_date]
            if asset.dates[i + 1] != fill.fill_date or fill.fill_price != asset.bars[i + 1].open:
                raise ValueError("Entry is not at the next open")
            balance = account.valuations[i - begin].equity
            entry = dict(symbol=asset.symbol, signal_date=fill.signal_date, entry_date=fill.fill_date,
                         entry_price=float(fill.fill_price), quantity=fill.quantity, pre_equity=float(balance),
                         entry_fee=float(fill.fee))
        else:
            if entry is None or fill.quantity != entry["quantity"]:
                raise ValueError("Unpaired sale")
            net = (float(fill.fill_price) - entry["entry_price"]) * fill.quantity - entry["entry_fee"] - float(fill.fee)
            yield dict(**entry, exit_date=fill.fill_date, exit_price=float(fill.fill_price),
                       exit_fee=float(fill.fee), exit_type=fill.reason, net_usd=net)
            entry = None
    if entry is not None:
        close = float(asset.bars[asset.index[account.valuations[-1].date]].close)
        net = (close - entry["entry_price"]) * entry["quantity"] - entry["entry_fee"]
        yield dict(**entry, exit_date="", exit_price=close, exit_fee=0.0, exit_type="marked_open", net_usd=net)


def equity_matrix(accounts):
    return np.array([[float(v.equity) for v in a.valuations] for a in accounts])


def performance(accounts):
    result = metrics(accounts)
    equity = equity_matrix(accounts).sum(axis=0)
    prev = np.r_[float(engine.INITIAL_CASH) * len(accounts), equity[:-1]]
    returns = equity / prev - 1
    result["volatility_ann_pct"] = 100 * float(np.std(returns, ddof=1)) * math.sqrt(252)
    result["worst_day_pct"] = 100 * float(returns.min())
    count = math.ceil(0.05 * len(returns))
    result["worst_5pct_mean_pct"] = 100 * float(np.mean(np.sort(returns)[:count]))
    result["max_concurrent"] = int(np.array([[v.position_value != 0 for v in a.valuations]
                                             for a in accounts]).sum(axis=0).max())
    return result


def reconcile_ledger(account, rows):
    mark = account.valuations[-1].equity
    if abs(sum(r["net_usd"] for r in rows) - float(mark - engine.INITIAL_CASH)) > 1e-6:
        raise ValueError("Trade P&L differs from account marks")
    if min(v.cash for v in account.valuations) < 0:
        raise ValueError("Negative cash")


def entry_records(panel, trades, records, end, sizes=SIZING):
    """Outcomes are joined only after all models and orders have been computed."""
    orders = {(r["model"], r["symbol"], r["signal_date"]): r for r in trades}
    entries = []
    for order in trades:
        if order["model"] != "full":
            continue
        symbol, day = order["symbol"], order["signal_date"]
        asset = panel[symbol]
        i = asset.index[day]
        mature = i + HORIZON < end
        target = asset.target[i] if mature else None
        last = asset.index[order["exit_date"]] if order["exit_date"] else end - 1
        observed_end = min(i + HORIZON, last)
        held = float(np.mean(asset.tr[i + 1:observed_end + 1])) if mature else None
        observation = dict(records[symbol, day], entry_date=order["entry_date"],
                           entry_price=order["entry_price"], exit_date=order["exit_date"],
                           exit_type=order["exit_type"], target_range=target, through_exit_range=held,
                           sessions_observed=observed_end - i, full_net_usd=order["net_usd"])
        for name in sizes:
            trade = orders[name, symbol, day]
            if trade["exit_date"] != order["exit_date"] or trade["entry_date"] != order["entry_date"]:
                raise ValueError("Position sizing changed the execution path")
            observation[f"q_{name}"] = trade["quantity"]
            observation[f"equity_{name}"] = trade["pre_equity"]
            observation[f"pnl_{name}"] = trade["net_usd"]
        entries.append(observation)
    return entries


def run_window(panel, symbols, begin, end, models, selection, *, costs=(0, 5, 10, 20)):
    inputs = {s: panel[s].segment(begin, end) for s in symbols}
    budgets, gates, signals = policy_decisions(panel, inputs, models, selection)
    all_costs = []
    for bp in costs:
        accounts_by_model = simulate(inputs, budgets, gates, bp)
        for name, accounts in accounts_by_model.items():
            all_costs.append(dict(model=name, fee_bp=bp, **metrics(accounts)))
        if bp == 10:
            primary = accounts_by_model
    trades, fund_metrics, main_metrics, daily = [], [], [], []
    curves = {}
    for name, accounts in primary.items():
        for account in accounts:
            ledger = list(trade_ledger(panel[account.symbol], account, begin))
            reconcile_ledger(account, ledger)
            trades.extend(dict(model=name, **r) for r in ledger)
            fund_metrics.append(dict(model=name, symbol=account.symbol, **metrics([account])))
        main_metrics.append(dict(model=name, **performance(accounts)))
        curves[name] = equity_matrix(accounts)
        for marks in zip(*(a.valuations for a in accounts), strict=True):
            daily.append(dict(date=marks[0].date, model=name, equity=sum(v.equity for v in marks),
                              invested=sum(v.position_value for v in marks)))
    entries = entry_records(panel, trades, signals, end)
    records = dict(metrics=main_metrics, funds=fund_metrics, costs=all_costs, trades=trades, entries=entries,
                   signals=list(signals.values()), daily=daily)
    return records, curves
