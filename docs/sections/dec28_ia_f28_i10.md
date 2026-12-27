# Independent bridge and endpoint review (F28-I10)

B03 and B07 complete the local synthetic I21 bridge. Both use the same four frozen views, one fixed NORM fit per view, and one shared split of independent bases on linear MTAB world 101, initialization 0. Native financial transfer remains unavailable.

## Selected evidence

| Detector | ALT useful, JEPA +/− | ALT useful, reconstruction +/− | HOLD alarms on either orientation, JEPA / reconstruction | Mean capped loss, JEPA / reconstruction |
|---|---:|---:|---:|---:|
| MEAN_BANK | 68 / 61 | 18 / 13 | 44 / 42 | 89.55 / 117.55 |
| RAW_LR_JS | 21 / 10 | 31 / 29 | 47 / 46 | 123.54 / 121.92 |
| DIAGONAL_LR_JS | 7 / 7 | 43 / 38 | 37 / 44 | 124.68 / 120.46 |

These are the PRIVATE_SCALE_X2 cells at nominal 5%. Each orientation has 128 ALT paths, making 256 signed paths from 128 independent bases. All six cells have zero ALT prealarms. The null count uses 1,024 HOLD bases per view and detector. Sign-average risk uses 2,048 signed paths, with the two orientations paired. For JEPA MEAN_BANK, 34 positive and 22 negative HOLD alarms give 56 of 2,048 signed paths and 44 of 1,024 bases with at least one alarm. The CSV preserves both readings and conditional delay, including the number of bases contributing a useful hit.

At nominal 5% under PRIVATE_SCALE_X2, the B07 capped-loss interaction for JEPA versus reconstruction is +29.63 days for identity Page (pointwise 95% interval [24.43, 34.82]) and +32.22 for predictable diagonal Page ([26.79, 37.66]). B07 takes the JEPA-minus-reconstruction difference for Page and subtracts the corresponding difference for MEAN_BANK. It averages both signs per base before calculating paired contrasts over 128 bases. These two interactions quantify the loss of JEPA's observed advantage when replacing the adjacent-window accumulator on the frozen views.

## Scope ledger for the manuscript

| Claim | Scope supported by the audit |
|---|---|
| Representation ordering | The capped-loss and useful-hit ordering changes with the accumulator in the selected synthetic nuisance cell. The operating point belongs to the complete view-and-detector pipeline. |
| Risk calibration | CAL uses 512 independent base maxima over both orientations, all score ticks and all member windows, with strict crossings. The broad cutoff is the maximum of the two stratum cutoffs. The rank levels are 25/513 and 12/513 for the nominal 5% and 2.5% settings, on the 375-day base-any event. B07's separate attained HOLD risks do not support equal-risk or lifetime claims. |
| Useful window | Monitoring starts on day 65 with no onset reset. For a first hit on days 126–250, the loss equals the hit day minus 125. A prealarm, late hit or miss has loss 125. Conditional delay averages useful hits within each base and then averages contributing bases. The aggregate table keeps the first-hit partitions and denominators. |
| Reflection and input access | B01 first applies the stratum, then multiplies the whole observation path by −1 for the negative orientation. This uses the known zero of the synthetic generator. The monitor receives the fixed NORM-transformed codes, with no stratum, target, label, sign, onset or true-center input. Use this evidence within that centered synthetic design. |
| Detector identity | B03 and B07 share the sealed score-source digest and cutoffs. B03 adapts the historical IA R1 LR-JS Page family at `b7cbfc8d0a2aa582f9338a0e747c2e5c63e1251c`. Both R1 arms use 16/32/64/128 past rows and a common NORM map. The diagonal arm uses the last 64 prior rows for covariance. MEAN_BANK uses adjacent 16/32/64 windows. C09 supplies a separate cutoff-free C02 fixture with a distinct source pin. Reuse the C09 fixture for its score contract and B03/B07 for local transfer evidence. |

The audit matched the six source digests in the B03 seal, the first-hit and risk fields in 48 ALT and 48 HOLD arm rows, and all 72 B07 interaction point estimates against the four B03 terms. B07's pointwise intervals use the producer-audited first hits and condition on the frozen world, views and CAL. The independent review uses the published aggregates and code contracts.

## Sources

- [B03 ALT](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/6866f9280289ba08ac99cc6cb862445f9871603e/results/dec27_l4_b03/ALT.csv) [B03 HOLD](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/6866f9280289ba08ac99cc6cb862445f9871603e/results/dec27_l4_b03/HOLD.csv) [B03 seal](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/6866f9280289ba08ac99cc6cb862445f9871603e/results/dec27_l4_b03/SEAL.json)
- [B07 interactions](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/6866f9280289ba08ac99cc6cb862445f9871603e/results/dec27_l4_b07/INTERACTION.csv) [C09 local fixture](dec27_ia_c09.md)
- [Selected signed counts, risk and clocks](../../results/dec28_ia/f28_i10_bridge_review/SIGN_RISK.csv)
