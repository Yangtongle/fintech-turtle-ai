# 01_cover
A Turtle strategy looks for a breakout. That tells us when to look at a trade. But we still have two questions. How much should we buy? And should we buy at all? This study gives each question its own AI model. One model predicts the next five-day range. It helps set position size. The other model predicts the payoff of a completed trade. It decides whether to accept an entry.

---

# 02_findings
Here is the main result. The range model works well as a risk tool. Its mean absolute log error is 15.10 percent lower than ATR. It improves in 55 of 60 funds and in all 11 years. Calibrated sizing also improves risk targeting. The count of entries above the target range falls from 381 to 331. The payoff filter is different. Its return difference is positive in one window, negative in another, and negative in the long replay. Every 95 percent interval includes zero. Accuracy is not the same as decision value.

---

# 03_dataset
We used 72 US-listed ETFs. We trained and selected the models on 12 funds and evaluated them on the other 60. The continuous simulation covers 3,180 entries from January 2016 through November 2026. Each January, we refit both models using all eligible observations from the 12 development ETFs through the previous December. For two separate tests, we kept the models fitted through 2021 fixed. Those tests cover 2022 through 2025 and January through November 2026. Each ETF starts with its own $50,000 account.

---

# 04_engine
The trading engine stays fixed. A close above the prior 20-day high creates an entry for the next open. The initial stop is two ATRs below the entry. A close below the prior 10-day low schedules an exit. Each side pays a 0.10 percent simulated cost. Then we add one AI decision at a time. The range model changes only the number of shares. The payoff model changes only whether a valid entry is accepted. This keeps the two experiments separate.

---

# 05_range_model
The range model does not predict price direction. It predicts whether the next five days may move more or less than the current ATR. The target is the log ratio of the future five-session mean true range to current ATR. The model uses information known at the signal close. Two learners are blended on the log scale: ridge regression and gradient-boosted trees. The model is selected on development folds. The forecast then points in the opposite direction to share size: a smaller range forecast allows more shares, subject to fixed limits.

---

# 06_range_results
Across 3,180 simulated entries, the mean absolute log error was 0.2535 for ATR, 0.2436 for the simple HAR benchmark and 0.2152 for the blend. The blend reduced error by 15.10 percent relative to ATR. The paired 95 percent interval for the reduction was 11.15 to 19.15 percent. The blend also beat ATR in 55 of the 60 funds and in each of the 11 annual comparisons. The 2026 comparison covers January through November.

---

# 07_sizing_results
Did better forecasts help us size positions? To measure exposure, we multiply the number of shares by twice the average daily true range over the next five trading sessions. Our target is 0.375 percent of the ETF account’s equity just before entry. The band runs from 75 to 125 percent of that target. With fixed sizing, 932 entries fell below the band, 1,867 were inside it and 381 exceeded it. After calibration on training data alone, the counts were 893, 1,956 and 331. That puts 89 more entries inside the band and 50 fewer above it. Even so, 122 entries exceeded 150 percent of the target. This measure of exposure cannot tell us the maximum possible loss.

---

# 08_payoff_model
The second model answers a different question. It looks at completed Turtle trades. The target is net profit or loss divided by the loss if the initial stop is hit. This measures payoff per unit of initial risk. A 300-tree random forest learns to rank this payoff. The gate accepts a new entry only when predicted payoff is above zero. We must be careful here. On development data, the tree forest's rank correlation is only 0.0434. The model was still fixed before the held-out evaluation, but the signal is weak.

---

# 09_filter_results
Now look at net returns after fees. In 2022 through 2025, Rule only earns 0.423 percent. The forest gate earns 0.866 percent. The difference is positive 0.443 percentage points. In January through November 2026, the difference is negative 0.081 points. In the rolling 2016 to 2026 replay, it is negative 1.009 points. The paired 95 percent interval includes zero in all three cases. The gate does change exposure. In the rolling run, buys fall from 3,180 to 2,415. Maximum drawdown falls from 1.733 to 1.205 percent, and capital use also falls. This is less activity and less risk, not reliable alpha.

---

# 10_interpretation
The two branches teach two different lessons. The range branch gives us better risk information. It measures volatility better and helps size positions toward a target. But a volatility target is not a loss limit, and better error does not guarantee profit. The payoff branch does not give a stable return advantage. Its difference changes sign across windows, and every confidence interval includes zero. A lower drawdown may simply mean lower exposure. We also must respect the study limits. The funds are selected retrospectively, many assets share market risks, the windows overlap, and there is no live trading.

---

# 11_conclusion
So the conclusion has two parts. Use the learned range model to measure and size risk. The evidence is broad across funds and years. Do not yet claim stable alpha from the payoff gate. The evidence is weak, the rank correlation is low, and the return differences are uncertain. The next step is a prospective paper-trading test with frozen models, new assets or periods, and cost stress tests. Forecast risk to size it. Do not claim alpha without stable evidence.

---

# 12_reproducibility
The study is also built for replay. With full data, 47 tests pass. Fourteen stages produce 177 files with checked SHA-256 values. Independent checks reconcile 16,458 portfolio daily values and 3,180 five-day labels. The full price files are in the course replication package. The repository keeps the manifests, models, code and summary results. In a clean checkout, 45 checks run without market data, and two data-dependent checks are clearly marked as skipped.
