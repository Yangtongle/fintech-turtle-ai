<!-- ppt-master-schema: spec-lock/v1 -->
# Execution Lock

## canvas
- viewBox: 0 0 1280 720
- format: PPT 16:9

## communication
- primary_language: en-US
- audience: Instructors and classmates in the FinTech and AI course
- objective: Explain why the AI filter did not change sealed-period orders and let the audience verify the evidence
- core_message: All 46 low-score candidates occurred while already holding, so the logistic filter changed no order or portfolio result
- consumption_mode: presentation

## mode
- mode: custom
- mode_references: pyramid, briefing
- mode_behavior: Open with the conclusion and support each body page with evidence; use parallel scannable structures on method, funnel and reproducibility pages.

## visual_style
- visual_style: custom
- visual_style_references: swiss-minimal, data-journalism, editorial
- visual_style_behavior: Strict modular grid, warm paper field, editorial hairline rules and asymmetric evidence columns; charts and oversized numbers lead while flat surfaces avoid repeated rounded-card decoration.

## colors
- background: #F7F5EF
- secondary_bg: #E8EEF0
- primary: #142B43
- accent: #0F7C86
- secondary_accent: #D48A2C
- body_text: #1F2933
- secondary_text: #5D6670
- divider: #C8D0D4

## typography
- title_family: SimSun, Cambria, serif
- body_family: Microsoft YaHei, Arial, sans-serif
- font_family: Microsoft YaHei, Arial, sans-serif
- annotation_family: Consolas, monospace
- data_family: Consolas, monospace
- display_family: SimSun, Cambria, serif
- body: 30
- title: 56
- subtitle: 36
- annotation: 22
- footnote: 18
- lead: 34
- data: 26
- display: 88

## icons
- library: none
- inventory: none

## images
- performance: images/en-t15-performance.png | source=user | crop=no-crop
- funnel: images/en-t15-candidate-funnel.png | source=user | crop=no-crop
- gld-gap-stop: images/en-t15-gld-gap-stop.png | source=user | crop=no-crop
- ten-day-diagnostic: images/en-t15-ten-day-diagnostic.png | source=user | crop=no-crop
- gld-case: images/en-t15-gld-case.png | source=user | crop=no-crop

## page_visualizations
- P10: table/metric_table

## page_rhythm
- P01: anchor
- P02: breathing
- P03: dense
- P04: dense
- P05: dense
- P06: dense
- P07: breathing
- P08: dense
- P09: anchor
- P10: dense
- P11: dense

## pptx_structure
- mode: flat

## forbidden
- `mask`, `<style>`, `class`, external CSS, `<foreignObject>`, `textPath`, `@font-face`, `<animate*>`, `<set>`, `<script>` / event attributes, `<iframe>`
- HTML named entities in text; write typography as raw Unicode and escape XML reserved characters
