# 01_cover
We begin with one narrow question. When the Turtle rule has already confirmed a breakout and the account is flat, should a logistic-regression model get one more chance to veto the entry? The experiment changes only that condition. The original rule, next-open execution, position sizing, costs, and exits stay the same. We apply the same process to SPY and GLD, train on 2010 through 2021, and evaluate on a sealed test from 2022 through 2025. The final answer may be counterintuitive, but every step follows the same data and a traceable trading record.

---

# 02_zero_delta
Start with the answer: during the sealed test, Rule plus AI and Rule only produced zero trade differences. There were 262 sealed candidates. Two hundred sixteen reached the 0.50 threshold, and 46 scored below it. The important fact is not the 46 by itself. Every low score appeared when the account already held the relevant ETF. The model produced different judgments, but those judgments never became flat-account rejections. As a result, trades, daily valuations, and portfolio metrics match item by item.

---

# 03_design
The design changes only one factor. We use 2010 through 2021 for training and fitting, and 2022 through 2025 as the sealed test. Each strategy starts with 100,000 US dollars, split into 50,000 for SPY and 50,000 for GLD, with independent sub-accounts. Buy and hold provides a market reference, Rule only provides the strategy baseline, and Rule plus AI adds only one flat-account entry condition. All three use the same prices, the same 0.10 percent cost on each side, close-based signals, and fills no earlier than the next open. This setup lets us attribute any difference to the AI filter itself.

---

# 04_rule_model
The trading rule owns the complete trade. A close above the prior 20-day high creates an entry for the next open. The risk budget is 0.5 percent of sub-account equity, and position size is constrained by a stop two ATRs away. A close below the prior 10-day low schedules a next-open exit. The model reads only three features known on the signal date: 20-day return, breakout distance divided by ATR, and ATR divided by close. It predicts the probability of a positive ten-day return after costs and uses a fixed 0.50 threshold. We fit 705 samples, with 427 positive and 278 negative cases. Four candidates whose label window crossed into the test period were scored but excluded from fitting.

---

# 05_performance
The sealed test shows a clear exposure trade-off. Buy and hold earned 92.4823 percent, with an 18.0863 percent maximum drawdown and 99.5909 percent average capital use. Both Turtle strategies earned 5.1275 percent, with a 2.0605 percent maximum drawdown and 10.1983 percent average capital use. The green and orange Turtle curves overlap every day. Buy and hold earned more, but it remained exposed to the market almost all the time. The Turtle rule reduced both return and market exposure. That risk difference comes from the trading rule, not from AI, because Rule plus AI is identical to Rule only.

---

# 06_candidate_funnel
This funnel explains the zero difference. Of the 262 candidates, 216 reached the threshold and 46 scored below it. SPY contributed 5 low scores and GLD contributed 41. When every one of those 46 signals appeared, the corresponding account already held the ETF. The Turtle rule ignores new entry signals while holding a position, so the model's approval or rejection could not change that day's order. The real sample contains zero flat-account low-score rejections and zero trade differences. This is the key distinction: model output can change without any change in an executable order.

---

# 07_gld_trade
This GLD trade shows the complete path. On January 19, 2022, GLD closed at 172.08, above the prior 20-day high of 171.04, with a signal-day ATR of 1.5441538701. The AI probability was 0.6155, above the threshold. The next day, both strategies bought 80 shares at the open of 172.3099975586. The initial stop was 169.2216898184. On January 27, the open had fallen to 168.0200042725, below the stop, so both strategies sold at the open. Buy and sell fees were about 13.78 and 13.44 dollars, leaving a net loss of 370.43 dollars. Approval is not a profit guarantee. The execution rule determined the outcome.

---

# 08_diagnostic
We also ran a post-hoc ten-day diagnostic, but it cannot replace an actual order path. Forty-four of the 46 low scores had complete windows. Twenty-six of those later returns were positive and 18 were negative. The mean was positive 0.4596 percent and the median was positive 0.5679 percent. Two GLD candidates had incomplete windows at period end. Because all 46 signals appeared while a position was already open, the sealed test produced no real counterfactual order. We therefore cannot estimate whether a rejection would have avoided a loss or missed a gain. The diagnostic is mixed, so the conclusion must remain restrained.

---

# 09_conclusion
This project did not produce the attractive result that AI improved the strategy. It produced a reproducible neutral result and identified why the design did not activate the filter. That does not mean AI is useless in every trend strategy. The evidence chain runs from market data and candidates through scores, decisions, valuations, and an independent replay. Any new threshold or scope should enter a new pre-registered test rather than revise this sealed experiment. No effect is still a finding.

---

# 10_metrics_table
This table preserves the exact values for follow-up questions. Buy and hold ended at 192,482.29 dollars. Rule only and Rule plus AI both ended at 105,127.53 dollars. Their cumulative return, drawdown, capital use, trade counts, and fees are identical, and the AI-minus-rule difference is zero. The independent replay matches 262 decisions, 178 fills, and 6,018 valuation rows. Nine probabilities differ only at machine precision and do not change any threshold decision.

---

# 11_qa_control
Finally, the control example shows that the rejection branch itself works. In a synthetic flat-account case with ATR equal to two, a probability of 0.54 leads to a purchase of 62 shares and a later gap stop. If we change only the probability to 0.49, the AI group does not place the order, while Rule only still buys. In the real sealed sample, GLD had a low score of 0.4760 on March 4, 2022, but the account already held 79 shares, so neither group placed a new buy. This page prepares answers on thresholds, data leakage, post-hoc tuning, and comparison with buy and hold.
