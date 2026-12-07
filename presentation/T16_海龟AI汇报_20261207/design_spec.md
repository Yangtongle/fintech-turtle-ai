<!-- ppt-master-schema: design-spec/v1 -->
# T16 海龟AI汇报 - Design Spec

## I. Project Information

| Item | Value |
| --- | --- |
| Project Name | T16 海龟AI汇报 |
| Canvas Format | PPT 16:9, 1280 × 720 |
| Page Count | 11 |
| Primary Language | en-US |
| Target Audience | Instructors and classmates in the FinTech and AI course; basic finance and machine-learning knowledge, but no project involvement |
| Communication Intent | Explain the research question and evidence chain, then present the three-strategy result and neutral conclusion so the audience understands why AI changed no sealed-period trade |
| Desired Audience Outcome | The audience can recall the three-strategy metrics, identify that all 46 low-score candidates were already held, and explain why drawdown reduction cannot be attributed to AI |
| Core Message / Ask / Action | In this SPY/GLD sealed test, the logistic-regression entry filter changed no trade or portfolio result; all 46 low-score candidates occurred while already holding, and flat-account AI rejections were zero |
| Delivery Context | An eight-minute instructor-led class presentation by Lingfeng Gu, with Q&A; secondary use is a reference file for instructors and teammates |
| Artifact Afterlife | Course submission, internal review evidence, and a reusable base for later research presentations |
| Reading Mode | presentation |
| Content Strategy | Balanced default: preserve all sourced facts, numbers, dates, qualifiers and conclusions; regroup the eight-part T14 outline into a conclusion-first evidence arc without inventing results |
| Design Style | Evidence ledger: Swiss grid discipline + data-journalism evidence hierarchy + editorial rule language |
| AI Image Acquisition Path | Not applicable; all evidence images are user-provided T15 exports |
| Generation Mode | continuous |
| Spec Refinement | disabled |
| Speaker Notes | enabled — final Stage-2 choice; 8-minute presenter-led talk |
| Custom Animations | disabled — final Stage-2 proactive policy |
| Narration Audio | disabled — final Stage-2 proactive policy |
| Created Date | 2026-12-07 |

## II. Canvas Specification

| Property | Value |
| --- | --- |
| Format | PPT 16:9 |
| Dimensions | 1280 × 720 |
| viewBox | `0 0 1280 720` |
| Margins | 64 px horizontal; 48 px vertical |
| Content Area | x=64..1216, y=48..672 |

## III. Visual Theme

### Theme Style

- **Mode**: custom
- **Mode References**: pyramid, briefing
- **Mode Behavior**: Open with the conclusion and develop each body page as a claim followed by evidence, using pyramid for the argument. Use briefing's parallel, scannable structures on method, candidate-funnel and reproducibility pages so the audience can audit each step without a promotional tone.
- **Visual style**: custom
- **Visual Style References**: swiss-minimal, data-journalism, editorial
- **Visual Style Behavior**: Use a strict modular grid and large near-white paper field from swiss-minimal; let charts, hero numbers, sidebars and source lines form the page spine through data-journalism; use editorial hairline rules, kickers and asymmetric column splits for hierarchy. Keep surfaces flat, orphan the AI and rule groups in teal and amber respectively, and avoid repeated rounded cards.
- **Theme**: A financial research ledger that makes a neutral result feel rigorous, legible and auditable.
- **Tone**: Calm, evidence-led, candid and academically credible.

### Color Scheme

| Role | HEX | Purpose |
| --- | --- | --- |
| Background | #F7F5EF | Main warm paper field |
| Secondary background | #E8EEF0 | Method bands, sidebar fields and table striping |
| Primary | #142B43 | Headlines, primary geometry and foreground text on light fields |
| Accent | #0F7C86 | AI path, accepted candidates and key data emphasis |
| Secondary accent | #D48A2C | Risk, low-score and caution states |
| Body text | #1F2933 | Main body copy |
| Secondary text | #5D6670 | Captions, annotations and source lines |
| Divider | #C8D0D4 | Hairline rules, table borders and chart scaffolding |

## IV. Typography System

### Font Plan

| Role | Character (Reference) | Primary | English if non-English | Fallback tail |
| --- | --- | --- | --- | --- |
| Title | Academic editorial serif | SimSun | Cambria | serif |
| Body | Clean high-legibility sans | Microsoft YaHei | Arial | sans-serif |
| Annotation | Precise monospace data label | Consolas | Consolas | monospace |
| Data | Lining-figure tabular numbers | Consolas | Consolas | monospace |
| Display | Oversized title or hero numerals | SimSun | Cambria | serif |

- **Title stack**: SimSun, Cambria, serif
- **Body stack**: Microsoft YaHei, Arial, sans-serif
- **Annotation stack**: Consolas, monospace
- **Data stack**: Consolas, monospace
- **Display stack**: SimSun, Cambria, serif
- **Role rationale**: Annotation and data use a dedicated monospace stack for dates, model probabilities and tabular figures.

### Font Size Hierarchy

| Purpose | Anchor Size (px) |
| --- | ---: |
| Body | 30 |
| Title | 56 |
| Subtitle | 36 |
| Annotation | 22 |
| Footnote | 18 |
| Lead | 34 |
| Data | 26 |
| Display | 88 |

## V. Layout Principles

### Deck-wide Direction

- **Hierarchy direction**: Kicker → assertion title → primary evidence → one-line interpretation → source footer.
- **Composition tendency**: Large paper field, asymmetric evidence columns and a chart or oversized number as the page spine; avoid a uniform card grid.
- **Cross-page continuity**: Hairline grid, small section index, teal AI path, amber risk markers and source footer recur with page-specific weight.
- **Spacing posture**: Tight but orderly on evidence pages; generous on the cover, conclusion and large-chart moments.
- **Spacing anchors**: Page margin 64 px; block gap 28 px; column gutter 24 px; corner radius 0 px; body leading 42 px.

## VI. Icon Usage Specification

- **Primary bundled library**: none

| Icon Path | Suitable Scenarios |
| --- | --- |

## VII. Visualization Reference List

| Page | Family | Template | Usage |
| --- | --- | --- | --- |
| P10 | table | metric_table | Reproduce the three-strategy performance comparison with exact values and differences |

## VIII. Image Resource List

| Filename | Dimensions | Ratio | Purpose | Type | Image pattern | Crop Policy | Acquire Via | Status | Reference | text_policy | page_role |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| en-t15-performance.png | 1925×1268 | 1.52 | Show three-strategy net value and drawdown evidence | Evidence chart | Dominant evidence field in a wide left column with a narrow interpretation rail | no-crop | user | Existing | English T15 verified performance chart | embedded | local |
| en-t15-candidate-funnel.png | 1925×988 | 1.95 | Show the 262 → 216 pass → 46 low-score path | Evidence chart | Full-width evidence band beneath a decisive one-line claim | no-crop | user | Existing | English T15 verified candidate funnel | embedded | local |
| en-t15-gld-gap-stop.png | 1925×988 | 1.95 | Explain the GLD open, stop and gap-exit decision path | Evidence chart | Large chart with a compact thesis and annotated decision rail | no-crop | user | Existing | English T15 verified GLD January case | embedded | local |
| en-t15-ten-day-diagnostic.png | 1925×988 | 1.95 | Test whether low-score candidates were systematically negative | Evidence chart | Full-width diagnostic field paired with a restrained limitations column | no-crop | user | Existing | English T15 ten-day post-hoc diagnostic | embedded | local |
| en-t15-gld-case.png | 1925×988 | 1.95 | Provide the held-position low-score example for Q&A | Evidence chart | Q&A evidence field with a short interpretive caption | no-crop | user | Existing | English T15 GLD February–April held-position case | embedded | local |

## IX. Content Outline

### Part 1: Result-first evidence

#### Slide 01 - 当规则允许买入，AI 是否应该否决

- **Audience move**: Unfamiliar with the project → recognizes one narrow question: an AI filter placed after an existing breakout rule.
- **Relationships**: Existing breakout rule → optional AI gate → next-day fill; contrast between AI acceptance and rejection.
- **Composition**: Oversized question on the left, strong three-step rule–AI–trade line on the right.
- **Cover impact**: Use the binding hook “When the rule says buy, should AI veto?” and let the three-step line preview the experiment.
- **Title**: Turtle Strategy × AI Entry Filter
- **Core message**: The project tests one narrow intervention: whether a logistic-regression score should be allowed to veto otherwise valid empty-position breakout entries.
- **Content**: SPY + GLD · 2010–2021 train / 2022–2025 sealed · three portfolios · gavel-free neutral-result study.

#### Slide 02 - 封存期里，AI 一次也没有改变交易

- **Audience move**: Expects either an AI win or an AI loss → sees the zero-difference result immediately.
- **Relationships**: Core conclusion → 262 candidates → 216 accepted / 46 low-score → 0 actual entry differences.
- **Composition**: Result-first typographic hero: one dominant zero, three supporting counts and a single sentence.
- **Title**: AI Filter Changed Zero Orders
- **Core message**: Rule plus AI and pure rule produced identical trades, daily valuations and portfolio metrics.
- **Content**: 262 candidates · 216 accepted · 46 low-score · 46 already held · 0 empty-position AI rejections · 0 trade differences.

### Part 2: Method and evidence

#### Slide 03 - 三组账户只差一个入场条件

- **Audience move**: From headline to mechanism → understands what was controlled and what was changed.
- **Relationships**: Shared data/date accounts → three strategies; AI and pure rule share every rule except the extra probability gate.
- **Composition**: A three-column comparison with a timeline band and shared assumptions below.
- **Title**: One Controlled Change
- **Core message**: Comparability comes from identical data, capital, costs and fills; only the empty-position entry condition differs between rule and AI.
- **Content**: 2010–2021 training / 2022–2025 sealed · SPY and GLD each start at USD 50,000 · 0.10% per fill · buy hold / pure rule / rule+AI · close signal, earliest next-open fill.

#### Slide 04 - 规则负责交易，模型只负责一次放行

- **Audience move**: Knows the comparison exists → can follow exactly where the model sits in the trade sequence.
- **Relationships**: Candidate → three features → probability → threshold → next-open order → ATR sizing/stop → ten-day-low exit.
- **Composition**: Horizontal decision rail with a compact rule stack and a separate model card, connected by one line.
- **Title**: Model Decides, Rules Trade
- **Core message**: The model predicts positive ten-day return but the portfolio result is still governed by position sizing, costs and exits.
- **Content**: Features `return_20` · `breakout_atr` · `atr_ratio`; label 10-session positive after costs; fixed 0.50 threshold; risk budget 0.5%; stop 2 ATR; exit below prior 10-day low.

#### Slide 05 - 趋势规则降低暴露，却没有跑赢买入持有

- **Audience move**: Sees the zero delta → distinguishes market return from risk exposure.
- **Relationships**: Three strategies compared on return, drawdown and capital use; pure rule and AI overlap exactly.
- **Composition**: T15 performance chart as dominant evidence field in the left 68%, three interpretation rows in the right rail.
- **Title**: Lower Return, Lower Exposure
- **Core message**: Buy hold returned 92.4823% with 99.5909% capital use; both turtle portfolios returned 5.1275% at 10.1983% capital use and 2.0605% maximum drawdown.
- **Content**: Buy hold / pure rule / AI metrics · chart shows performance and drawdown · AI line coincides with pure rule · lower exposure cannot be attributed to AI.
- **Visualization**: Three-strategy net value and drawdown chart supplied by T15.
- **Images**: `t15-performance.png`.

### Part 3: Why the filter did not bind

#### Slide 06 - 46 条低分全部撞上了“已经持仓”

- **Audience move**: May think “rejected signals” must mean “avoided trades” → understands that model output and order impact are different.
- **Relationships**: Candidate funnel: 262 all candidates → 216 accepted / 46 low-score → all 46 already held → zero active rejection.
- **Composition**: Full-width funnel evidence with one oversized zero and a compact SPY/GLD comparison rail.
- **Title**: AI Rejected Signals, Not Orders
- **Core message**: The filter only applies while the account is flat; every low-score candidate occurred while the account already held the ETF.
- **Content**: SPY 130 candidates / 125 pass / 5 low / 5 held · GLD 132 / 91 / 41 / 41 held · 0 empty-position rejections · 45 entries in each rule portfolio.
- **Images**: `t15-candidate-funnel.png`.

#### Slide 07 - GLD 案例：模型放行，止损仍然接管交易

- **Audience move**: From process explanation → sees one auditable position from signal to loss.
- **Relationships**: 2022-01-19 signal and score → 2022-01-20 80-share fill → 169.2216898184 stop → 2022-01-27 gap exit at 168.0200042725 → −370.425863034488 USD.
- **Composition**: Large annotated price-path evidence chart with dates, score and loss paraphrased in a narrow decision rail.
- **Title**: Model Approves; Stop Takes Over
- **Core message**: A qualifying model score allowed entry, but the fixed stop and next-open execution determined the actual loss.
- **Content**: Close 172.08 > prior high 171.04 · probability 0.6155 · buy 80 at 172.3099975586 · stop 169.2216898184 · gap exit 168.0200042725 · net −370.425863034488 USD.
- **Images**: `t15-gld-gap-stop.png`.

### Part 4: Interpretation and close

#### Slide 08 - 十日诊断说明，低分并不等于必然亏损

- **Audience move**: May infer the model saved losses because it rejected 46 signals → recognizes the diagnostic's mixed evidence and the unresolved causal question.
- **Relationships**: 46 low-score signals → 44 complete windows → 26 positive / 18 negative; actual order impact remains zero.
- **Composition**: Diagnostic distribution chart across a wide field; a three-row limitation ledger on the right.
- **Title**: Low Scores Were Mixed
- **Core message**: The ten-day diagnostic is mixed and post-hoc; because all 46 signals occurred while held, the sealed run provides no actual counterfactual trading impact.
- **Content**: Mean +0.4596% · median +0.5679% · 2 incomplete windows · path dependence · fixed threshold and costs · only-empty-entry scope.
- **Images**: `t15-ten-day-diagnostic.png`.

#### Slide 09 - 中性结果也是可复现的研究结果

- **Audience move**: Has seen the result and explanation → accepts the conclusion and knows what the project actually contributed.
- **Relationships**: Data → candidate → score → decision → valuation → independent rerun → neutral conclusion.
- **Composition**: One-line evidence chain across the page, ending in a large conclusion block.
- **Closing impact**: Bind the takeaway “没有效果，不等于没有发现” and recommend the evidence-chain composition.
- **Title**: No Effect, Still a Finding
- **Core message**: The sealed test gives a reproducible neutral answer and identifies the exact design boundary that prevented the AI filter from changing orders.
- **Content**: zero difference · transparent cause · audit trail · pre-register any new filter scope rather than tune this sealed run.

### Appendix: reproduction and Q&A

#### Slide 10 - 复跑证据：结果相同，末位浮点差异不改变决定

- **Audience move**: Trusts the narrative → can verify the exact performance values and reproduction boundary.
- **Relationships**: Three-strategy metrics table; frozen inputs and outputs → same decisions and byte-identical trades/valuations.
- **Composition**: Native metric table as the primary evidence object; a compact audit checklist below.
- **Title**: Evidence Can Be Replayed
- **Core message**: Independent reproduction matched all 262 decisions, 178 fills, 6,018 valuation rows and portfolio metrics; nine probabilities differed only at machine precision.
- **Content**: Exact metric table · four frozen inputs · six archived outputs · nine probabilities at ≤2e−16 · all thresholds unaffected · source footer.
- **Visualization**: metric-table=yes; exact three-strategy comparison table.

#### Slide 11 - 问答备用：AI 拒绝分支与关键口径

- **Audience move**: Has the main answer → can inspect the control case and the held-position low-score example during Q&A.
- **Relationships**: Synthetic flat-account control (0.54 accept / 0.49 reject) contrasted with real GLD held-position low score.
- **Composition**: Left control-case sequence; right GLD held-position chart and four short Q&A prompts.
- **Title**: Rejection Works in Control
- **Core message**: A controlled test confirms the filter can stop an order from a flat account; the sealed sample simply never presented that real combination.
- **Content**: 0.54 → 62 shares / gap-stop · 0.49 → 0 shares · 2022-03-04 GLD low score with 79 shares already held · threshold / leakage / post-hoc tuning / buy-hold comparison prompts.
- **Images**: `t15-gld-case.png`.

## X. Speaker Notes Requirements

- **Generation**: enabled
- **Filename**: match each SVG filename under `notes/`
- **Content**: Presenter-led Chinese narration sourced from T13, T14, T15 and T17; preserve all quantitative claims, distinguish sealed results from post-hoc diagnostics, and state when a path was not observed.
- **Total duration**: 8 minutes for P01–P09; P10–P11 are appendix pages and excluded from the timed talk.
- **Notes style**: Calm academic narration with conclusion-first transitions and explicit verbal comparisons.
- **Presentation purpose**: Explain the neutral AI result, its causal design boundary and the reproducibility of the evidence chain.
