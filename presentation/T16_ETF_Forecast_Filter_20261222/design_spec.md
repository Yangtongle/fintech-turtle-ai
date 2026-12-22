<!-- ppt-master-schema: design-spec/v1 -->
# T16 ETF Forecast and Filter - Design Spec

## I. Project Information

| Item | Value |
| --- | --- |
| Project Name | T16 ETF Forecast and Filter |
| Canvas Format | PPT 16:9, 1280 × 720 |
| Page Count | 12 |
| Primary Language | en-US |
| Target Audience | University instructors and classmates with basic software engineering, finance and machine-learning knowledge |
| Communication Intent | Explain a fresh study of two AI decisions after a Turtle breakout, then separate evidence for range forecasting and position calibration from evidence about payoff-based entry filtering |
| Desired Audience Outcome | The audience can state that range forecasts improve risk estimation, that calibrated sizing improves exposure tracking, and that payoff filtering does not show a stable return advantage because every return-confidence interval includes zero |
| Core Message / Ask / Action | Machine learning can improve volatility measurement and risk sizing, but a better range forecast is not a proven source of excess return |
| Delivery Context | Live English class presentation, approximately eight minutes for P01–P11, followed by Q&A; P12 is a reproducibility appendix |
| Artifact Afterlife | Course submission, team review and reusable summary of the prediction-to-decision study |
| Reading Mode | presentation |
| Content Strategy | Balanced: preserve every quantitative result and limitation while presenting the work as a standalone new study with no reference to earlier versions |
| Design Style | Decision lab: a crisp research dashboard with dark data panels, teal model accents and warm signals for uncertainty |
| AI Image Acquisition Path | Not applicable; no images are required |
| Generation Mode | continuous |
| Spec Refinement | disabled |
| Speaker Notes | enabled — final Stage-2 choice; simple English presenter notes |
| Custom Animations | disabled — final Stage-2 proactive policy |
| Narration Audio | disabled — final Stage-2 proactive policy |
| Created Date | 2026-12-22 |

## II. Canvas Specification

| Property | Value |
| --- | --- |
| Format | PPT 16:9 |
| Dimensions | 1280 × 720 |
| viewBox | `0 0 1280 720` |
| Margins | 64 px horizontal; 44 px vertical |
| Content Area | x=64..1216, y=44..676 |

## III. Visual Theme

### Theme Style

- **Mode**: custom
- **Mode References**: pyramid, instructional
- **Mode Behavior**: State the headline first, then rebuild the study as a short teaching sequence: question, design, two model tasks, evidence, interpretation. Each body page starts with its answer before showing the supporting details.
- **Visual style**: custom
- **Visual Style References**: swiss-minimal, data-journalism, soft-rounded
- **Visual Style Behavior**: Use Swiss-grid alignment and broad quiet space, data-journalism tables and sidebars, and select soft-rounded panels only for key metrics or repeated model stages. Navy fields hold anchors; bright teal marks forecasts and calibrated actions; amber marks uncertainty. The result should feel like a modern research decision dashboard, not a finance trading terminal.
- **Theme**: A compact "decision lab" that connects model outputs to concrete trading decisions.
- **Tone**: Clear, candid, analytical and encouraging for a non-specialist audience.

### Color Scheme

| Role | HEX | Purpose |
| --- | --- | --- |
| Background | #F4F8FB | Cool paper field |
| Secondary background | #E5EEF5 | Panels, table headers and quiet bands |
| Primary | #102A43 | Titles, navy anchor fields and main body contrast |
| Accent | #00A6A6 | Model outputs, positive forecast evidence and calibrated actions |
| Secondary accent | #F2994A | Uncertainty, caution and unresolved returns |
| Body text | #172B3A | Main body text |
| Secondary text | #52667A | Captions, labels and source notes |
| Divider | #C5D4E0 | Table rules and structural hairlines |
| Positive | #0B9A6D | Positive differences and improvements |
| Negative | #D64545 | Negative differences where polarity matters |

## IV. Typography System

### Font Plan

| Role | Character (Reference) | Primary | English if non-English | Fallback tail |
| --- | --- | --- | --- | --- |
| Title | Strong humanist sans | Segoe UI | Segoe UI | sans-serif |
| Body | Clear humanist sans | Segoe UI | Segoe UI | sans-serif |
| Data | Tabular monospace | Consolas | Consolas | monospace |

- **Title stack**: Segoe UI, sans-serif
- **Body stack**: Segoe UI, sans-serif
- **Data stack**: Consolas, monospace
- **Role rationale**: Data uses a dedicated monospace face for aligned returns, errors and confidence intervals.

### Font Size Hierarchy

| Purpose | Anchor Size (px) |
| --- | ---: |
| Body | 28 |
| Title | 52 |
| Subtitle | 34 |
| Annotation | 20 |
| Footnote | 16 |
| Lead | 32 |
| Data | 24 |
| Display | 76 |

## V. Layout Principles

### Deck-wide Direction

- **Hierarchy direction**: Small stage label → short assertion title → one dominant number or table → one interpretation line → source footer.
- **Composition tendency**: Alternate a navy anchor field with airy evidence pages; use unequal columns and section planes rather than a uniform card grid.
- **Cross-page continuity**: Teal paths identify the range model; amber paths identify the payoff filter; neutral rules connect them to the same Turtle engine.
- **Spacing posture**: Open on anchors and conclusion pages; structured but readable on evidence pages.
- **Spacing anchors**: Page margin 64 px; block gap 24 px; column gutter 24 px; corner radius 12 px only for metric panels; body leading 38 px.

## VI. Icon Usage Specification

- **Primary bundled library**: none

| Icon Path | Suitable Scenarios |
| --- | --- |

## VII. Visualization Reference List

| Page | Family | Template | Usage |
| --- | --- | --- | --- |
| P06 | table | metric_table | Compare forecast error for ATR, a simple benchmark and the selected blend model |
| P07 | table | metric_table | Compare exposure-band counts for the fixed-risk and calibrated-forecast sizing policies |
| P09 | table | metric_table | Compare rule-only and forest-gate returns with paired confidence intervals across three test windows |

## VIII. Image Resource List

| Filename | Dimensions | Ratio | Purpose | Type | Image pattern | Crop Policy | Acquire Via | Status | Reference | text_policy | page_role |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

## IX. Content Outline

### Part 1: The two decisions

#### Slide 01 - A Breakout Creates Two Decisions

- **Audience move**: Sees a familiar technical setup → understands that this study asks two new questions after the breakout.
- **Relationships**: Breakout → position size; breakout → entry approval; range forecast serves the first decision and payoff forecast serves the second.
- **Composition**: Navy title field with a two-branch decision motif; one branch leads to a large range symbol, the other to an entry/no-entry gate.
- **Cover impact**: Bind “A breakout tells us when to look. Two models answer how much and whether.” and use the two-branch decision field.
- **Title**: Predict Range. Predict Payoff.
- **Core message**: After a Turtle breakout, model one helps decide the number of shares and model two asks whether to take the trade at all.
- **Content**: Turtle breakout strategy · learned range forecast · learned payoff filter · 72 US ETFs · English course presentation.

#### Slide 02 - Accuracy Is Not Decision Value

- **Audience move**: Expects the project to declare AI good or bad → receives a two-part verdict tied to different decision tasks.
- **Relationships**: Range forecast performs well on error and calibration; payoff filter has uncertain return effects that change sign by window.
- **Composition**: Three unequal metric panels across a navy-to-ice field, with the middle panel larger because it links forecast accuracy to sizing quality.
- **Title**: Accuracy Is Not Decision Value
- **Core message**: A model can improve risk measurement without proving a profitable entry rule.
- **Content**: −15.10% mean absolute log error vs ATR · over-target exposures 381 → 331 after calibration · payoff-filter return differences +0.443 / −0.081 / −1.009 percentage points; every 95% interval includes zero.

### Part 2: Sample and machine

#### Slide 03 - 72 Funds. One Strict Split.

- **Audience move**: Wonders whether the result is a narrow two-asset accident → sees a broad cross-fund study with clear separation between development and evaluation funds.
- **Relationships**: 12 development ETFs → fit and selection; 60 non-development ETFs → historical evaluation; continuous 2016–2026 window plus fixed 2022–2025 and 2026 windows.
- **Composition**: Large 12 / 60 split numeral on the left; horizontal 2016–2026 timeline with fixed-window brackets on the right.
- **Title**: 72 Funds. One Strict Split.
- **Core message**: The final dataset trains only on 12 development funds and evaluates 60 other ETFs across market and industry exposures.
- **Content**: 72 US-listed ETFs total · 12 development funds fit models · 60 evaluation funds never enter fitting · 3,180 simulated entries in the continuous 2016-01-04 to 2026-11-30 replay · fixed windows are separate and are not compounded.

#### Slide 04 - One Engine. Two AI Decisions.

- **Audience move**: Knows the data boundary → can distinguish the fixed trading engine from the two model interventions.
- **Relationships**: Common Turtle timing and exits → range branch changes share count; payoff branch changes entry approval; both remain separate experiments.
- **Composition**: Central engine block with two branch lanes: teal range branch above, amber payoff branch below.
- **Title**: One Engine. Two AI Decisions.
- **Core message**: Timing, stops, exits and fees remain fixed; each model changes a different decision.
- **Content**: 20-day breakout · next-open entry · initial stop at two ATRs · exit below prior 10-day low · 0.10% cost per side · range model changes quantity · payoff forest changes accept or reject.

### Part 3: Range forecast and position sizing

#### Slide 05 - Forecast Range, Not Direction

- **Audience move**: May confuse predicting returns with predicting risk → sees a clear target and a transparent model family.
- **Relationships**: Future five-session mean true range ÷ current ATR → log error target; ridge and boosted trees are averaged on log scale; forecast determines share count.
- **Composition**: Left model-target equation in large typography; right vertical sequence from target to blend to sizing.
- **Title**: Forecast Range, Not Direction
- **Core message**: The range model predicts how large the next five days may move, not whether price will rise, and the forecast is used only to set position size.
- **Mathematical content**: `y = log( mean_true_range(next 5 sessions) / ATR_20(signal day) )`
- **Content**: Features use information available through signal close · ridge regression and gradient-boosted trees are blended on the log scale · selected on development folds before evaluation · size ∝ 1 / forecast range, subject to locked limits.

#### Slide 06 - Range Forecasts Beat ATR

- **Audience move**: Uncertain whether a learned forecast adds practical information → sees lower error, broad fund coverage and year-by-year consistency.
- **Relationships**: Current ATR and simple benchmark are controls; blend forecast is the selected model; lower error is better.
- **Composition**: Headline delta on the left; native metric table and two compact coverage cards on the right.
- **Title**: Range Forecasts Beat ATR
- **Core message**: The selected blend lowers mean absolute log error by 15.10% versus ATR and improves in 55 of 60 funds and all 11 years.
- **Content**: ATR 0.2535 · simple benchmark 0.2436 · selected blend 0.2152 · relative improvement 15.10% · paired 95% interval for gain versus ATR 11.15% to 19.15% · 55 / 60 funds improve · 11 / 11 years improve.
- **Visualization**: forecast-error=yes; native metric table comparing controls and selected model.

#### Slide 07 - Calibration Tightens Exposure

- **Audience move**: Sees forecast accuracy → asks whether better error changes actual share counts and risk.
- **Relationships**: Fixed ATR-based midpoint budget versus calibrated forecast policy; three disjoint exposure bands sum to 3,180 entries.
- **Composition**: Main exposure-band table on the left; large −50 overshoot callout and a short trade-off note on the right.
- **Title**: Calibration Tightens Exposure
- **Core message**: Training-only calibration reduces over-target range exposure from 381 to 331 entries and increases the share inside the ±25% target band from 1,867 to 1,956.
- **Content**: Range target is a volatility proxy, not a loss limit · below 75% of target: 932 → 893 · within ±25%: 1,867 → 1,956 · above 125%: 381 → 331 · 122 entries still exceed 150% of target after calibration · range calibration does not by itself prove higher profit.
- **Visualization**: exposure-bands=yes; native table of counts across the three exposure bands.

### Part 4: Payoff prediction and entry filtering

#### Slide 08 - Can a Forest Rank Payoff?

- **Audience move**: Understands how range changes position size → learns a different model with a different target and decision.
- **Relationships**: Completed Turtle trade → realized net payoff per unit initial stop risk → random-forest score → accept only when predicted payoff is positive.
- **Composition**: Three-step vertical decision chain ending in a binary accept/reject gate; low development rank correlation highlighted honestly in the margin.
- **Title**: Can a Forest Rank Payoff?
- **Core message**: The payoff forest predicts relative net payoff per unit initial stop risk and is used as a binary entry gate, not as a return forecast for sizing.
- **Content**: Unit of risk `R` is loss if the initial stop is hit · target is realized net trade P&L divided by initial risk · 300-tree random forest · dev rank correlation 0.0434 · predicted payoff > 0 = accept · chosen before held-out evaluation.

#### Slide 09 - Payoff Filtering Is Unstable

- **Audience move**: Expects filtering to improve return because it skips trades → sees sign reversals, intervals crossing zero and lower activity.
- **Relationships**: Rule-only versus forest gate across three windows; continuous replay also shows fewer buys, lower drawdown and lower capital use.
- **Composition**: Three-period native table as the central evidence; three supporting callouts below for activity, drawdown and capital use.
- **Title**: Payoff Filtering Is Unstable
- **Core message**: The forest gate does not show a reliable return advantage; its effect changes sign by window and every paired 95% interval contains zero.
- **Content**: Fixed 2022–2025: 0.423% vs 0.866%, difference +0.443 pp, 95% CI −0.339 to +1.253 pp · fixed 2026 Jan–Nov: 0.028% vs −0.053%, difference −0.081 pp, 95% CI −0.355 to +0.184 pp · continuous annual refit: 3.749% vs 2.740%, difference −1.009 pp, 95% CI −2.778 to +0.628 pp · continuous buys 3,180 → 2,415 · max drawdown 1.733% → 1.205% · capital use 12.20% → 9.76%.
- **Visualization**: filter-results=yes; native table comparing both policies and intervals.

#### Slide 10 - Risk Control Is Not Alpha

- **Audience move**: Has two model verdicts → can explain why risk accuracy and investment return are separate outcomes.
- **Relationships**: Range accuracy → better risk targeting, not guaranteed payoff; payoff filter → less exposure in the continuous run, but unstable return difference; strong claims are bounded by retrospective fund overlap and market regimes.
- **Composition**: Two-column evidence contrast with a bottom risk-boundary strip.
- **Title**: Risk Control Is Not Alpha
- **Core message**: The evidence supports better risk measurement and calibration; it does not support claiming a stable alpha source from payoff filtering.
- **Content**: Range target is a volatility proxy, not realized loss · lower drawdown or capital use can simply mean less risk and fewer trades · test funds share market, sector and country factors · evaluation is retrospective and overlapping windows cannot be added · no live or prospective trading is simulated.

#### Slide 11 - Forecast Risk, Not Alpha

- **Audience move**: Has enough evidence → leaves with a clear, defensible answer to both questions.
- **Relationships**: Range branch → positive forecast and calibration evidence; payoff branch → weak and unstable return evidence; future work follows from the unresolved boundary.
- **Composition**: Split conclusion with two model lanes converging into one next-step statement.
- **Closing impact**: Bind “Forecast risk to size it. Do not claim alpha without stable evidence.” and use the converging two-lane composition.
- **Title**: Forecast Risk, Not Alpha
- **Core message**: Use the learned range model as a risk-sizing tool; treat the payoff gate as an exploratory filter until a prospective test gives stronger and stable evidence.
- **Content**: What works: lower range error and tighter exposure tracking · what is unproven: stable excess return from filtering · next step: prospective paper trading with frozen models, independent assets or periods, and cost stress tests.

### Appendix

#### Slide 12 - Evidence Can Be Replayed

- **Audience move**: Wants to know whether the results are trustworthy → sees deterministic checks and can locate exact files and hashes.
- **Relationships**: Input manifest → frozen models → 14-stage pipeline → 177 checksummed outputs → independent accounting checks.
- **Composition**: Compact audit ledger with large counts and a provenance footer.
- **Title**: Evidence Can Be Replayed
- **Core message**: The study includes tests, hashes, frozen models and an independent check of daily account values and entry labels.
- **Content**: Full-data suite: 47 tests pass · 14 stages produce 177 files with checked SHA-256 values · 16,458 portfolio daily valuations reconciled · 3,180 five-day labels checked · frozen model manifest · clean checkout runs 45 independent tests and marks 2 data-dependent tests as skipped.

## X. Speaker Notes Requirements

- **Generation**: enabled
- **Filename**: match each SVG filename under `notes/`
- **Content**: Simple English prose grounded in the final slides and the current study. Use short sentences, define specialist terms at first use, preserve all numerical qualifiers, and never mention earlier versions of the project.
- **Total duration**: P01–P11 target 8 minutes; P12 is an appendix and is not part of the timed talk.
- **Notes style**: Calm explanatory classroom narration with short sentences and explicit transitions.
- **Presentation purpose**: Explain the two model decisions, the evidence for range forecasting and calibration, and why payoff filtering is not a reliable return claim.
