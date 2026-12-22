# 01_cover
A Turtle strategy looks for a breakout. That tells us when to look at a trade. But we still have two questions. How much should we buy? And should we buy at all? This study gives each question its own AI model. One model predicts the next five-day range. It helps set position size. The other model predicts the payoff of a completed trade. It decides whether to accept an entry.

---

# 02_findings
Here is the main result. The range model works well as a risk tool. Its mean absolute log error is 15.10 percent lower than ATR. It improves in 55 of 60 funds and in all 11 years. Calibrated sizing also improves risk targeting. The count of entries above the target range falls from 381 to 331. The payoff filter is different. Its return difference is positive in one window, negative in another, and negative in the long replay. Every 95 percent interval includes zero. Accuracy is not the same as decision value.

---

# 03_dataset
The study uses 72 US-listed ETFs. Twelve development funds are used to fit and select the models. The other 60 funds are only used to check the result. This keeps the final evaluation separate from model fitting. The continuous replay runs from January 2016 to November 2026 and contains 3,180 simulated entries. It refreshes the models once a year using prior-year development data only. We also report two fixed windows: 2022 through 2025 and January through November 2026. Each ETF has its own 50,000 dollar sub-account.

---

# 04_engine
The trading engine stays fixed. A close above the prior 20-day high creates an entry for the next open. The initial stop is two ATRs below the entry. A close below the prior 10-day low schedules an exit. Each side pays a 0.10 percent simulated cost. Then we add one AI decision at a time. The range model changes only the number of shares. The payoff model changes only whether a valid entry is accepted. This keeps the two experiments separate.

---

# 05_range_model
The range model does not predict price direction. It predicts whether the next five days may move more or less than the current ATR. The target is the log ratio of the future five-session mean true range to current ATR. The model uses information known at the signal close. Two learners are blended on the log scale: ridge regression and gradient-boosted trees. The model is selected on development folds. The forecast then points in the opposite direction to share size: a smaller range forecast allows more shares, subject to fixed limits.

---

# 06_range_results
On 3,180 actual entries, ATR has a mean absolute log error of 0.2535. A simple HAR benchmark reaches 0.2436. The selected blend reaches 0.2152. That is a 15.10 percent reduction against ATR. The paired 95 percent interval for the gain is 11.15 to 19.15 percent. The result is broad. The forecast improves in 55 of the 60 funds. It also improves in every year from 2016 through 2026. This is strong evidence that the model measures volatility better than the ATR benchmark.

---

# 07_sizing_results
Better range error matters only if it changes share counts in a useful way. We measure the five-day dollar range as a share of pre-entry equity. The target band is within 25 percent of 0.375 percent of equity. With the fixed midpoint, 932 entries are below target, 1,867 are inside the band, and 381 are above target. Training-only calibration changes these counts to 893, 1,956, and 331. So over-target positions fall by 50, and more trades land inside the band. Still, 122 entries exceed 150 percent of target. The forecast is a volatility proxy, not a maximum loss.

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
