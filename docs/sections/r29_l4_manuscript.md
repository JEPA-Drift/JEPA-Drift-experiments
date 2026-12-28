# Repairing frozen representations for nuisance-aware sequential monitoring

## Abstract

Frozen representations can concentrate the signal relevant to a sequential detector. We test how reflection and the choice of detector affect useful detection on synthetic streams with nuisance changes. In the published comparisons, the effect of odd projection depends on the detector, and the ordering of matched neural controls varies across worlds. We report detection before episode offset and measure false alarms on held-out null bases. The R29 comparisons examine whether any advantage over equally repaired controls depends on nonlinear features of the frozen encoder. Native financial deployment remains outside the evidence base.

## Introduction and questions

Sequential monitoring requires a representation, a score and a calibration procedure. We ask when nuisance repair changes the evidence available to a particular score, and whether a frozen JEPA encoder contributes beyond a tangent-linear projection of the same encoder. Secondary questions concern marginal normal scores, combined raw and odd views under one alarm budget, and prequential direction learning.

## Information and calibration

For a fixed measurable representation, the data-processing inequality bounds encoded KL by input KL. Representation changes may redirect useful variation into monitored channels. Reflection studies require explicit center and symmetry assumptions. Report empirical fixed-horizon alarm rates separately from guarantees derived under a stated null and filtration. Label Gaussian score increments by their working model.

## Experimental design

Freeze FIT, DEV, NORM and CAL before HOLD and ALT. Use an independent base as the statistical unit. Reflected signs share a base. The positive orientation is primary, with a separately calibrated any-orientation endpoint where available. Report attained HOLD risks, first-hit partitions, useful recall before offset, and the legacy 125-tick loss cap. Add an episode-length-capped loss when comparing durations. Separate the variation due to worlds, FIT initializations and calibration panels. Record center, regime, inverse transform, covariance, direction and onset access for each arm.

## Claim and evidence matrix

| Claim or question | Evidence | Manuscript treatment |
|---|---|---|
| Detector choice changes the effect of odd projection | F28-L09, W101 X2 location, historical any-orientation endpoint. Odd minus raw useful loss is −59.64 ticks for Page and +20.35 for C08. The interaction is +79.99 ticks, with pointwise paired interval [69.50, 90.47]. HOLD alarms out of 1,024 are 45 raw and 49 odd for Page, and 49 raw and 59 odd for C08. `f937bbe36d1a7cf2b4867cf3797e3662c97a215f`, `results/dec28_l4_f28_l09/ALT.csv`. | Report the detector interaction at the attained risks and retain the separate orientation endpoints. |
| The matched neural ordering depends on the world | F28-L04, X2 known-center useful hits out of 128. JEPA and reconstruction record 42 and 50 in W121, then 102 and 77 in W122. HOLD counts out of 1,024 are 43 and 52, then 43 and 60. `25dce6e1c70accf9a9426841b783beef682e15bc`, `results/dec28_l4_f28_l04/WORLDS.csv`. | Report both worlds and label known center as privileged. Identify PCA4 as dimension-unmatched. |
| A private sketch trades shared-target for private-target performance | F28-L05/L06, W101 X2. The joint threshold accounts for the shared-target loss in the reported attribution. The added sketch improves private recall at that threshold. `71ac4e4a3dd3187080c958cfc3c56c6da3cd11a3`, `results/dec28_l4_f28_l06/ATTRIBUTION.csv`. | Retain PCA16 and distinguish the privileged known-axis diagnostic. |
| Fitted direction limits useful detection | F28-L07, W101. Fitted 17-direction Page arms yield 4–7 useful hits out of 128, against 48–59 with known direction. All three primary pointwise paired loss intervals include zero. `93284618b0a21f32b5552de949128d28faa2788c`, `results/dec28_l4_f28_l07/ALT.csv`. | Label direction access and retain each arm's HOLD risk. The latency experiment did not pass its admission gate. |
| Center estimation and temporal filtering have limits | F28-L02 produced eight failed and eight inconclusive promotion outcomes. F28-L12 found filtering improved useful loss under the AR null at higher attained risks and worsened it for both usable martingale-difference neural arms. F28-L13 found a near-zero PCA8 interaction. `b3eba354cf73bbc8a178aa7b3c919e61f278c43e`, `17028ff88b71b08918f03ca318cdd13061565bb8`, `ad18002b5aee1936883c44d90fcb303c952b4b26`. | Carry adverse and unavailable arms, the known-center privilege and the two-pass cost. |
| Calibration realization changes the comparison | F28-L14 reuses HOLD and ALT for two independently realized calibrations. W101 X2 paired useful-loss differences are +10.70 and +5.34 ticks. The panel B interval includes zero. `1d6ae1a30756ae2bd1c1f766c561b1613994f399`, `results/dec28_l4_f28_l14/ALT_RANKING.csv`. | Report both achieved risks. Keep the CLEAN loss and X2 HOLD risk point-estimate reversals. |
| Odd JEPA versus its frozen tangent-linear control | At operational FIT1024, R29-L01 records a relative RMS gap of 1.179 for JEPA8 at effective Jacobian rank 3.56. In R29-L02, odd/tangent JEPA8 achieve 103/105 CLEAN and 108/104 X2 before-offset hits out of 128, at 51/44 CLEAN and 54/42 X2 HOLD alarms out of 1,024. The X2 paired useful-loss contrast is −4.84 ticks [−9.41, −0.27] for odd minus tangent. `results/dec28_l4_r29_l01/TANGENT_DIAGNOSTICS.csv`, `results/dec28_l4_r29_l02/ALT.csv` and `HOLD.csv`. | Treat the DEV gap as geometry. The screen leaves nonlinear necessity unsupported at the attained operating points. Include the reconstruction tangent's gains, the shuffled-target odd arm's higher recall and risk, and the width-unmatched PCA4 benchmark. |
| Marginal normal-score PCA in the nonlinear world | R29-L03 awaits the IA transform contract. | Separate the baseline's fitted state from final evaluation. Treat the nonlinear transform of a world as paired with that world. |
| Raw C08 and odd Page under one alarm budget | R29-L04, W101 X2 JEPA8. The joint tail maximum and alpha-allocation union both detect 104 of 128 location episodes before offset. They detect 7 and 8 covariance episodes, with 54 and 58 HOLD alarms out of 1,024. C08 alone triggers six of the joint rule's seven useful covariance hits. `results/dec28_l4_r29_l04/ALT.csv` and `HOLD.csv`. | Report the member contributions at the observed risks and the similar joint and allocation outcomes. The fixed screen closes expansion of the joint rule. |
| Sensitivity to the operating point | At nominal 0.05, R29-L06 odd/tangent JEPA8 produce 191/203 useful hits in CLEAN and 205/199 in X2 out of 256. HOLD counts are 154/194 in CLEAN and 167/190 in X2 out of 4,096. Paired useful-loss differences are +5.55 ticks [1.05, 10.06] in CLEAN and −3.28 [−7.54, 0.98] in X2. `results/dec28_l4_r29_l06/HOLD.csv` and `ALT.csv`. | Report the risk reversal relative to R29-L02 and the different conclusions by condition. Treat 0.01 and 0.10 as descriptive coordinates and retain unequal attained risks. |
| Transfer across worlds and learned directions | R29-L07/L08 conditional. | Include completed results with the locked rule, calibration and access budgets. |
| Native financial deployment | `FINANCE_TRANSFER_BLOCKED`. The D3 fixture establishes the reader's fixture behavior only. | Restrict empirical claims to synthetic evidence. |

## Discussion and limitations

The historical results support detector-specific and world-specific conclusions. A claim of neural advantage requires an equally repaired comparator at a documented operating point. Estimation of the nuisance center, calibration variation, orientation, reference memory and privileged direction access all constrain interpretation. Disclose missing arms and failed promotion gates with their original labels.

## Release record

The opening draft, LaTeX source, core text and evidence map are preserved in the verified F28 handoff checkpoint. The R29 main evidence cutoff is 2026-12-29 16:30 UTC, and draft delivery is 2026-12-29 20:00 UTC. Use reconciled results available by the evidence cutoff. Record late completions in a dated addendum. The opening published commit is `ad18002b5aee1936883c44d90fcb303c952b4b26`.
