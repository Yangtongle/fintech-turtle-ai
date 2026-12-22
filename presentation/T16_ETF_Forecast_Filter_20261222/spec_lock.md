<!-- ppt-master-schema: spec-lock/v1 -->
# Execution Lock

## canvas
- viewBox: 0 0 1280 720
- format: PPT 16:9

## communication
- primary_language: en-US
- audience: University instructors and classmates with basic software engineering, finance and machine-learning knowledge
- objective: Explain the two post-breakout AI decisions and separate evidence for risk forecasting and entry filtering
- core_message: Machine learning improves volatility measurement and risk sizing, but payoff-based entry filtering is not a proven source of excess return
- consumption_mode: presentation

## mode
- mode: custom
- mode_references: pyramid, instructional
- mode_behavior: State the headline first, then rebuild the study as a teaching sequence from question and design to model evidence, interpretation and conclusion.

## visual_style
- visual_style: custom
- visual_style_references: swiss-minimal, data-journalism, soft-rounded
- visual_style_behavior: Use strict grid alignment, open paper fields, data-journalism tables and selected soft-rounded panels; navy anchors the deck, teal marks model evidence and amber marks uncertainty.

## colors
- background: #F4F8FB
- secondary_bg: #E5EEF5
- primary: #102A43
- accent: #00A6A6
- secondary_accent: #F2994A
- body_text: #172B3A
- secondary_text: #52667A
- divider: #C5D4E0
- positive: #0B9A6D
- negative: #D64545

## typography
- title_family: Segoe UI, sans-serif
- body_family: Segoe UI, sans-serif
- font_family: Segoe UI, sans-serif
- data_family: Consolas, monospace
- display_family: Segoe UI, sans-serif
- body: 28
- title: 52
- subtitle: 34
- annotation: 20
- footnote: 16
- lead: 32
- data: 24
- display: 76

## icons
- library: none
- inventory: none

## page_visualizations
- P06: table/metric_table
- P07: table/metric_table
- P09: table/metric_table

## page_rhythm
- P01: anchor
- P02: anchor
- P03: dense
- P04: breathing
- P05: dense
- P06: dense
- P07: dense
- P08: breathing
- P09: dense
- P10: dense
- P11: anchor
- P12: dense

## pptx_structure
- mode: flat

## forbidden
- `mask`, `<style>`, `class`, external CSS, `<foreignObject>`, `textPath`, `@font-face`, `<animate*>`, `<set>`, `<script>` / event attributes, `<iframe>`
- HTML named entities in text; write typography as raw Unicode and escape XML reserved characters
