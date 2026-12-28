# Retrospective ECB exchange-rate pilot

Source: ECB statistics. We used one sealed December 2026 retrieval of the 1999–2019 euro reference-rate series and evaluated the frozen 2008–2019 chronological design. These indicative quotations may include backfilled or revised history. The data do not establish point-in-time historical availability. TRY and RON were excluded before evaluation because of denomination ambiguity. ILS was outside the submitted freeze. Of 27 documentary candidates, 26 passed the TRAIN-only eligibility rule. ISK failed the minimum 99% TRAIN coverage requirement. [Source admission and documentary corrections](dec28_ia_ecb_admission_corrections.md) [Frozen protocol](../../results/r29_ia/ecb/PROTOCOL.json)

We computed multivariate log returns between common consecutive open TARGET sessions. We applied the 65-open-session embargo to every role after TRAIN and refused any interval with an absent or invalid endpoint. Neither endpoint crosses a role boundary. TRAIN provided 769 common returns. Its sample covariance supported both PCA8 and PCA20, with retained condition ratios of 14.61 and 67.40. PCA20 was the registered width for the full-covariance and lagged RMS comparisons. The RMS denominator used the preceding 32 squared standardized PCA observations, with NORM mean-square values supplying the initial history and a variance floor of \(10^{-8}\). Preprocessing was fixed before CAL. The detector started scoring at tick 65 and reset at every epoch.

| Role | Open sessions | Embargoed | Eligible intervals | Refused intervals | 180-session epochs | 180-session tail intervals | 375-session capacity |
|---|---:|---:|---:|---:|---:|---:|---:|
| TRAIN | 770 | 0 | 769 | 0 | 4 | 49 | 2 |
| DEV | 257 | 65 | 191 | 0 | 1 | 11 | 0 |
| NORM | 256 | 65 | 190 | 0 | 1 | 10 | 0 |
| CAL | 766 | 65 | 700 | 0 | 3 | 160 | 1 |
| HOLD | 512 | 65 | 446 | 0 | 2 | 86 | 1 |
| SENSITIVITY | 510 | 65 | 444 | 0 | 2 | 84 | 1 |

Refused-session counts for absent, published missing and other invalid rows were all zero in the usable intervals of the frozen universe. The first usable date of each role supplies an endpoint only. The table counts exposure separately from intervals left in incomplete tails. Capacity at 375 sessions was diagnostic. All scored results below use the 180-session horizon. [Exposure and refusal accounting](../../results/r29_ia/ecb/pilot/EXPOSURE.json)

For each arm we archived the maximum of three disjoint CAL epoch maxima and used strict exceedance. The conservative rank resolution under joint exchangeability is \(1/(3+1)=0.25\), including ties. No exchangeability assumption was made for these chronological market epochs. In unchanged HOLD replay each arm recorded zero first alarms across two epochs, zero above-cutoff sessions among 232 scored sessions, and zero crossing clusters. The measured kernel scoring step took roughly 12–15 ms per arm for the two HOLD epochs in this run. [Archived calibration](../../results/r29_ia/ecb/pilot/CALIBRATION.json) [HOLD burden and cost](../../results/r29_ia/ecb/pilot/REPLAY.json)

For SENSITIVITY we reused each of two disjoint background epochs under unchanged, positive and negative variants. At ticks 81–144 inclusive, the injected variants shifted raw log returns by half a TRAIN PC1 standard deviation along the signed TRAIN PC1 loading. An epoch contributes one paired contrast after averaging the two signs. Prealarms, late hits and misses incur the 64-session loss cap. A first hit in the injected interval incurs its one-based delay within that interval.

| Arm | Useful hits, positive | Useful hits, negative | Mean loss, positive | Mean loss, negative | Mean paired loss difference vs unchanged |
|---|---:|---:|---:|---:|---:|
| PCA8 diagonal | 2/2 | 2/2 | 19.5 | 39.5 | −34.5 |
| PCA20 diagonal | 0/2 | 0/2 | 64 | 64 | 0 |
| PCA20 full covariance | 0/2 | 0/2 | 64 | 64 | 0 |
| PCA20 diagonal with lagged RMS | 0/2 | 0/2 | 64 | 64 | 0 |

All unchanged sensitivity backgrounds missed. The injected runs had zero prealarms and zero late hits. All injected PCA20 runs missed, while the mean useful delay for PCA8 was 19.5 sessions in the positive direction and 39.5 in the negative direction. PCA20 diagonal minus PCA8 diagonal was +34.5 capped-loss sessions after sign averaging on each background and then averaging the two paired differences. At width 20 the full covariance and lagged RMS comparisons both had zero paired difference from diagonal. [Sensitivity partitions, paired contrasts and costs](../../results/r29_ia/ecb/pilot/SENSITIVITY.json)

| Limitation | Implication |
|---|---|
| Three CAL and two HOLD epochs from one vintage | The threshold is descriptive. Population false-alarm risk and lifetime validity are unestablished. |
| Two paired sensitivity backgrounds and one fixed axis and amplitude | The paired differences describe these injections. Equal-risk dominance and detector performance under other shifts are unestablished. |
| Indicative reference rates and TRAIN-selected currencies | The panel describes this retained universe and retrieval vintage. Historical information sets and deployment readiness remain unestablished. |
| Fixed classical PCA and LR-JS arms | This pilot supplies no estimate of native KL or of JEPA financial performance. |

The pilot demonstrates feasibility of the fixed chronology and its aggregate comparison on this archive. The PCA8 result concerns the two prespecified injected backgrounds and their attained descriptive thresholds. [Run receipt](../../results/r29_ia/ecb/pilot/STATUS.json)
