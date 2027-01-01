# L4 R5 audit of the frozen B3 queue

Eight prospective pairs, 16 fits and 16 calibration readings completed and were reconciled locally. The principal calibration supports a lower centered L125 for TARGET_ONLY in **two of seven risk-eligible pairs**. Three eligible pairs favor FULL_ROW and two intervals include zero. The eighth pair fails the absolute risk limit. With the sensitivity calibration all eight pairs pass both centered risk criteria and the loss intervals favor TARGET_ONLY in two, FULL_ROW in four and neither direction in two. Effects conditional on these fits vary in sign under fixed private inputs.

## Centered L125 for each fit pair

The difference is TARGET_ONLY minus FULL_ROW, in ticks. Brackets give pointwise paired 95% intervals. Negative values favor TARGET_ONLY. CAL-0 and CAL-1 are the first and second calibrations in the frozen runner. The reported centered reading is X2. CLEAN gives identical centered inputs, scores, alarms, counts and losses and contributes one copy to the export.

| Matrix | Pair | CAL-0 principal | CAL-1 sensitivity | Centered risk gate |
| --- | --- | --- | --- | --- |
| 0 | 000 | +1.75 [−1.66, +5.16] | +2.35 [−1.07, +5.78] | Both readings pass |
| 0 | 001 | +17.21 [+13.65, +20.78] | +16.56 [+12.99, +20.12] | Both readings pass |
| 0 | 010 | −4.31 [−7.49, −1.14] | −4.10 [−7.27, −0.92] | Both readings pass |
| 0 | 011 | +3.29 [+0.57, +6.02] | +4.34 [+1.53, +7.14] | Both readings pass |
| 1 | 100 | +10.04 [+7.24, +12.85] | +13.29 [+10.43, +16.14] | Both readings pass |
| 1 | 101 | +0.94 [−1.93, +3.81] | −0.37 [−3.28, +2.54] | Both readings pass |
| 1 | 110 | −18.66 [−21.49, −15.83] | −18.97 [−21.82, −16.12] | Both readings pass |
| 1 | 111 | +27.21 [+24.07, +30.35] | +29.40 [+26.22, +32.59] | CAL-0 fails the absolute bound, CAL-1 passes |

All 16 centered Tango 90% intervals are strictly within ±1 percentage point. Pair 111 is the only centered failure. Its CAL-0 one-sided upper bound for TARGET_ONLY is 6.0576%, above 6%. Its FULL_ROW upper bound is 5.5822%. No pooled loss estimate was formed across risk-selected fits.

## Unchanged inputs and matched intervention contrast

All unchanged-input absolute bounds pass in both strata and both calibrations. In CLEAN, three pairs demonstrate Tango equivalence and five intervals are wholly beyond the margin at each calibration. In X2, the principal calibration has five equivalent pairs, one interval wholly beyond the margin and two intervals excluding zero while failing the margin. The sensitivity calibration has seven equivalent pairs and one interval excluding zero while failing the margin. The two-condition gate for unchanged inputs passes in CAL-0 for `001` and `100`, and in CAL-1 for `001`, `011` and `100`. The paired absolute limits, complete 90% and 95% Tango intervals, discordant counts and explicit failure categories are in the table.

The predeclared within-base interaction is the centered teacher difference minus the unchanged X2 teacher difference, with separate normalizations and recalibration. The principal interaction ranges from −10.88 to +16.76 ticks across the eight pairs. The jointly risk-eligible pairs show opposite directions. `001` is +7.16 [4.18, 10.14] and `100` is −3.72 [−6.90, −0.54]. The sensitivity interaction ranges from −10.54 to +17.29 ticks. Its jointly eligible readings are `001` +5.39 [2.37, 8.40], `011` +3.38 [0.26, 6.51], and `100` −1.92 [−4.93, 1.09]. The CSV retains the paired interaction for every reading, both teachers' matched false-alarm changes and all risk gate dispositions. Fixed inputs can be atypical, and the contrast includes recalibration.

## Variation within the frozen design

The `L4_R5_NESTED.csv` table gives matched CAL-1 minus CAL-0 changes within fit, initialization 1 minus 0 within draw, and draw 1 minus 0 within matrix after averaging the two fitted initializations on each common base. Centered CAL changes across pairs range from −1.31 to +3.24 ticks. Centered initialization contrasts range from −13.66 to +48.37 ticks across the two readings. The centered draw contrasts range from −9.99 to −1.21 ticks across matrices and readings. The paired intervals use common path identities and describe the observed fits. The two matrices are displayed separately in the main table and figure. Between-matrix point differences by matching ordinal labels use disjoint evaluation bases and have no paired intervals. The figure's panel axes are labeled in ticks and fitted to the displayed intervals.

## Custody and scope

The read-only audit rechecked the frozen plan, end receipts, ordered masks from the actual loss calls, 20- and 64-column teacher roles, 1,280 updates per fit, weight and checkpoint digests, within-pair initialization and schedule identity, distinct final states, training-row nesting, all rank cuts and all held-out hit-based outcomes. Both calibration slots appear for every pair. The 48 comparison rows retain centered C once per reading and both unchanged strata. The 16 useful-flag counts, exhaustive first-alarm partitions and counts excluding either twin hit are present. Original test and CUDA-canary receipts are engineering provenance.

B2 is `B2_UNAVAILABLE` because all six authenticated historical checkpoint files remain unavailable. `B2_ARCHIVE.md` records their basenames, accepted trained-state digests and custody requirements. B4 is `UNQUALIFIED_NO_LIVE_MANDATE`. Its original discrepancy of 0.0001320174135 exceeds the unchanged 0.0001 criterion. The archived W151 diagnostic and 33 prior CPU checks were recorded separately from a production qualification. Full four-fit custody, an independent production-shaped CUDA canary and the unchanged W151/W152 grid remain required. No training or tangent CAL, HOLD or ALT was carried out by the audit.

The frozen paper's `tab:teacherall` and `tab:teachercontrols` contain the original three matched comparisons. R5 is a local supplement with a new prospective fixed-center intervention and no edits to the frozen article. Manuscript interpretation and caveats are in `L4_R5_LIMITATIONS.md`. The 48-row source table, 84-row descriptive contrasts, paired plot, methods and local evidence manifest accompany this report.
