# T16 Presentation Outline — ETF Range Forecast and Payoff Filter

This outline is a standalone presentation of the current study.

## Main Story

After a Turtle breakout, two decisions remain: how many shares to buy and whether to accept the trade. The study evaluates these decisions separately. A learned range forecast improves risk sizing. A payoff forest does not provide a stable return advantage.

## Slide Plan

1. **Predict Range. Predict Payoff.**
   Introduce the two decisions after a breakout: position size and entry approval.

2. **Accuracy Is Not Decision Value.**
   State the result first: range error falls by 15.10%, over-target exposures fall from 381 to 331 after calibration, and all payoff-filter return intervals include zero.

3. **72 Funds. One Strict Split.**
   Describe 12 development ETFs, 60 evaluation ETFs, the 2016–2026 continuous replay with 3,180 simulated entries, and the two fixed windows.

4. **One Engine. Two AI Decisions.**
   Keep Turtle timing, stop, exit, and costs fixed. The range model changes share size; the payoff model changes accept or reject.

5. **Forecast Range, Not Direction.**
   Define the five-session future range relative to current ATR. Explain the ridge plus gradient-boosted blend and the inverse relation between forecast range and position size.

6. **Range Forecasts Beat ATR.**
   Compare ATR 0.2535, simple HAR 0.2436, and the blend 0.2152. Show −15.10%, the 95% interval 11.15% to 19.15%, improvement in 55/60 funds, and improvement in 11/11 years.

7. **Calibration Tightens Exposure.**
   Compare exposure-band counts: 932 / 1,867 / 381 before calibration and 893 / 1,956 / 331 after calibration. Note that 122 entries still exceed 150% of target.

8. **Can a Forest Rank Payoff?**
   Explain net payoff per unit initial risk, the 300-tree random forest, the positive-payoff gate, and its low development rank correlation of 0.0434.

9. **Payoff Filtering Is Unstable.**
   Show return differences of +0.443, −0.081, and −1.009 percentage points. All paired 95% intervals include zero. The continuous run reduces buys from 3,180 to 2,415 and lowers drawdown and capital use.

10. **Risk Control Is Not Alpha.**
    Separate better risk measurement from return generation. Explain why fewer trades can lower drawdown without demonstrating selection skill.

11. **Forecast Risk, Not Alpha.**
    Use the range model to size risk. Treat the payoff gate as unproven until a prospective, cost-stressed test gives stable evidence.

12. **Evidence Can Be Replayed.**
    Report 47 full-data tests, 177 checksummed outputs, 16,458 reconciled daily valuations, 3,180 checked labels, and the clean-checkout test behavior.

## Source Files

- `README.md`
- `research/design.md`
- `research/continuity.md`
- `research/forecast_diagnostics.md`
- `research/position_check.md`
- `research/replication.md`
- `research/size_validation.md`
- `research/selection.json`
- `output/model/manifest.json`
- `output/pooled/metrics.csv`
- `output/pooled/fixed.csv`
- `output/pooled/years.csv`
- `output/pooled/diagnostics.json`
