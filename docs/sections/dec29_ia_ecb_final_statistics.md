# ECB exchange-rate comparison | Statistical fragment

## Source and case study

Source: ECB statistics. All detector measures below are derived calculations. The December 2026 archive contains indicative reference rates through 2019. It can include historical revisions and backfills. The retrospective design uses the frozen 2008–2019 roles and the 26 currencies eligible in TRAIN. Reconciliation on IA confirmed 769 common TRAIN returns under the original TARGET calendar, consecutive-session endpoints, role boundaries and 65-open-session embargo after TRAIN. A cross-host comparison requires independent admission of the L4 receive copy and reconciliation of its role-local return digests. [Source admission and reuse conditions](dec28_ia_ecb_admission_corrections.md) [Common contract](../../results/ecb29_ia/i01/ECB_COMMON_READY.json)

TRY and RON were excluded under the registered denomination rule. ILS was outside the submitted freeze. The quoted histories describe one retrieval vintage and provide a retrospective case study. [Source and eligibility](dec28_ia_ecb_pilot.md)

The initial IA–L4 comparison matched all 39 source digests. The six derived role-return digests differed with NumPy 2.4.4 on both hosts. L4 independently matched all 16 IA canonical array digests. Its maximum return differences of $4.44\times10^{-16}$ in absolute terms and $7.96\times10^{-14}$ in frozen TRAIN standard-deviation units passed the prespecified bounds of $10^{-12}$ and $10^{-8}$. This establishes numerical equivalence within those tolerances for the specified ECB comparison while retaining the original bitwise mismatch. L4 admitted ECB for its local workflow using the canonical reference. [Common contract and portability rule](../../results/ecb29_ia/i01/ECB_COMMON_READY.json) [Canonical checksum notice](../../results/ecb29_ia/exchange/ECB_CANONICAL_CHECKSUM.json) [Independent L4 admission](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/07ead3b19ebf57b1dfcf4c493c3a5876bc296fd1/results/ecb29_l4/l01/ADMISSION.json)

## Statistical methods

The pilot used the maximum of three disjoint CAL epoch maxima and a strict exceedance rule. Under joint exchangeability with a further null epoch, the probability of strict exceedance is at most 25%. The historical analysis assumes neither exchangeability of these market epochs nor symmetry of native signs. Each pilot arm recorded zero alarms in two dated HOLD epochs. Those counts describe alarm burden on the observed archive and leave a population 5% false-alarm rate unestablished. [Pilot calibration and exposure](dec28_ia_ecb_pilot.md)

On two sensitivity backgrounds, shifts along TRAIN PC1 produced useful hits in both orientations for PCA8 and none for PCA20 at their respective historical thresholds. Both nested representations contain that injected direction. The comparison combines direction-estimation, covariance-estimation and threshold costs at the attained operating points. An equal-risk dimension comparison would require separate evidence. The two orientations share each market background, which remains the unit of the paired comparison. [Pilot sensitivity and endpoints](dec28_ia_ecb_pilot.md)

The frozen battery applies the same raw-space shifts to each representation. It uses six TRAIN-defined directions, including PC1, PC8, PC12, PC20, a prespecified raw coordinate and a seeded dense direction. The two amplitudes correspond to fitted TRAIN Gaussian information proxies of 0.03125 and 0.125 nats per changed session. Each shift starts at one-based tick 81 and lasts 32 or 64 sessions. Useful delay counts inclusively to the first alarm before the shift ends. The grid has 96 variants across two signs and two historical backgrounds. Those backgrounds are the units for paired summaries. [Common contract](../../results/ecb29_ia/i01/ECB_COMMON_READY.json)

For the original PC1 probe let $\Sigma_T v_1=\lambda_1 v_1$ be the leading TRAIN eigenpair with $\|v_1\|=1$. The shift is $\delta=0.5\sqrt{\lambda_1}v_1$. For two Gaussian laws with the same covariance $\Sigma_T$ and a mean difference $\delta$, the per-session divergence is

$$
I_G=\tfrac12\delta^{\mathsf T}\Sigma_T^{-1}\delta=\tfrac12(0.5)^2=0.125\text{ nats}.
$$

This value is exact in the fitted Gaussian model and serves as a proxy on the native backgrounds. The three nested PCA widths considered here contain PC1 and retain the same proxy for this injected direction. [Pilot probe](dec28_ia_ecb_pilot.md) [Retained information diagnostics](../../results/ecb29_ia/i02/DIAGNOSTICS.json)

## Results and limitations

The width comparison sealed CAL before scoring the final roles. PCA4, PCA8 and PCA20 each recorded zero alarms on two HOLD epochs, covering 232 scored sessions per width. The inherited TRAIN conditioning rule excluded width 26. The two earlier widths recovered their published pilot cutoffs within numerical precision. These are historical alarm counts at attained cutoffs. The pilot has already exposed HOLD and SENSITIVITY, so reuse is retrospective. [Calibration and native burden](../../results/ecb29_ia/i02/ECB_DIMENSION_READY.json)

Across the 16 registered settings for PC1, PCA4 had 12 useful hits, PCA8 had eight and PCA20 had zero. All three kept essentially the entire fitted Gaussian proxy for that direction. PCA8 made three useful PC8 hits on one background. PC12 and PC20 had negligible retained information in PCA4 and PCA8 and essentially complete retention in PCA20, with zero useful hits in all three widths. The comparison therefore distinguishes discarded directions from retained directions that still missed at their historical cutoffs. The per-window alignment, positive-part shrinkage and metric diagnostics describe possible mechanisms at these operating points. A population risk or causal mechanism attribution would require separate evidence. [Paired outcomes and mechanisms](../../results/ecb29_ia/i02/ECB_DIMENSION_READY.json)

The calibration sensitivity retained the historical cutoffs and used the same registered endpoints. It drew 1,024 shared surrogate 180-session epochs from CAL alone, resampling whole multivariate return vectors. The block length had nominal mean 21 and realized mean 18.53 after boundary restarts and truncation. Conditional on CAL, strict exceedance of rank 974 gives a rank bound of 51/1,025 for a further draw from the empirical resampling law, averaging over the simulation used to fit the cutoff. The surrogates add no market histories. [Typed calibration policies](../../results/ecb29_ia/i03/ECB_CALIBRATION_READY.json)

The secondary cutoffs increased by 42.8%, 63.5% and 11.1% for PCA4, PCA8 and PCA20 on their respective score scales. Both policies recorded zero alarms on the two dated HOLD epochs at every width. In the paired sensitivity comparison, useful PC1 hits fell from 12 to six for PCA4 and from eight to five for PCA8. PCA8 useful PC8 hits fell from three to zero. PCA20 recorded zero useful hits under either policy. These changes apply to the two reused market backgrounds. [Paired calibration sensitivity](../../results/ecb29_ia/i03/ECB_CALIBRATION_READY.json)

| Width | Historical cutoff | CAL bootstrap cutoff | HOLD epochs alarmed, historical / bootstrap | Useful PC1 variants, historical / bootstrap |
|---|---:|---:|---:|---:|
| PCA4 | 6.311 | 9.010 | 0/2 / 0/2 | 12/16 / 6/16 |
| PCA8 | 5.294 | 8.655 | 0/2 / 0/2 | 8/16 / 5/16 |
| PCA20 | 38.698 | 42.994 | 0/2 / 0/2 | 0/16 / 0/16 |

Cutoffs are rounded on each score's own scale. The table reuses the same two HOLD epochs and two SENSITIVITY backgrounds across widths and policies. The 16 PC1 variants span two levels, two durations, two signs and two backgrounds. [Threshold and endpoint comparison](../../results/ecb29_ia/i03/COMPARISON.json) [Exposure and inference audit](dec29_ia_ecb_exposure_audit.md)

The third chronological CAL epoch alone set the historical cutoff at each available width. The gaps to the next-largest CAL maximum were 4.19 for PCA4, 3.58 for PCA8 and 36.68 for PCA20, each on its own score scale. The three omit-one boundaries quantify the influence of individual reference epochs. The primary historical cutoff remains the maximum over all three epochs. [Archived CAL maxima](../../results/ecb29_ia/i02/CALIBRATION.json)

For the fixed PCA20 PC1 case, omitting the third CAL epoch lowered the diagnostic cutoff from 38.70 to 2.01 on the same score traces. The four injected variants then had useful alarms, and one of the two unchanged twins also alarmed in that window. At the original PCA20 cutoff, the PCA8 width swap, the privileged PC1-only mean and the identity working metric each gave zero useful hits. These readings quantify threshold influence and score sensitivity in the fixed case. The primary policy and population-risk interpretation remain as above. [CAL influence and PC1 attribution](../../results/ecb29_ia/i04/ECB_INFLUENCE_READY.json)

The native record supports descriptive epoch counts and paired sensitivity on two backgrounds. Its conditional bootstrap calibration has a different reference law. An average run length or anytime guarantee requires its own null and validity conditions. The larger width's missed PC12 and PC20 shifts persist despite their fitted-model retention. These findings bound the case-study claims about detectability and deployment. [Exposure and inference audit](dec29_ia_ecb_exposure_audit.md) [Sequential risk and detector comparisons](dec29_ia_r29_statistics.md)

### Fitted-Gaussian and covariance nuisance controls

Under one Gaussian fit to TRAIN, the fixed 64-session PC1 shift retains exactly 0.125 nats per changed session in PCA8, PCA20 and the privileged PC1 reference. Independent FIT, CAL, HOLD and ALT streams used 128, 512, 1,024 and 128 bases. FIT checked the clock and numerical round trip. CAL sealed the strict rank-488 cutoff before either final role. On fresh simulated HOLD, PCA8, PCA20 and the reference recorded 32, 54 and 32 alarms out of 1,024. The reference receives the TRAIN axis while the score operates without the shift sign, onset or amplitude. [Fitted-Gaussian design and risk](../../results/ecb29_ia/i05/ECB_GAUSSIAN_READY.json)

At these attained cutoffs, mean 64-capped loss was 56.11 sessions for PCA8, 58.34 for PCA20 and 39.61 for the privileged reference. The PCA20 minus PCA8 contrast was 2.22 sessions, with a standard error of 0.90 over 128 independent simulated bases after averaging both signs within each base. The window-wise diagnostics show a larger zero-gain share for PCA20 in each of the four registered windows. The fitted-model HOLD rates and the score scales differ across arms. The comparison leaves the individual effects of direction estimation, scoring and threshold choice unresolved. [Paired loss](../../results/ecb29_ia/i05/ALT.json) [Estimator diagnostics](../../results/ecb29_ia/i05/ESTIMATION.json)

The covariance nuisance control keeps the I02 historical cutoffs and the fixed raw PC1 shift. It applies a common return multiplier of 1.5 or a 30° rotation of TRAIN PCs 2 and 3 to the two historical backgrounds and their matched copies. The separate PC4–PC5 stretch changes a TRAIN variance ratio that the two nuisances preserve. The identity replay matches the I02 native HOLD aggregates and the registered PC1 endpoints. At width eight, common scaling changes the sign-averaged loss-minus-twin contrast from −27.5 to −49.0 sessions on B1 and from −41.5 to −29.0 on B2. The shape treatment missed in all 12 arm-by-nuisance-by-background cases. These are conditional outcomes on two reused backgrounds. The TRAIN separation and descriptive covariance changes leave future covariance transport and the transformed null status unresolved. [Nuisance design and archive reconciliation](../../results/ecb29_ia/i06/ECB_NUISANCE_READY.json) [Matched outcomes](../../results/ecb29_ia/i06/SENSITIVITY.json)

### Dated numeraire reserve

Under the invertible EUR–USD change of coordinates, full Gaussian information remained 0.125 nats per changed session for the two transported shifts. With TRAIN-refitted PCA8 and frame-specific historical cutoffs, the PC8 direction produced two useful variants in EUR coordinates and four in USD coordinates, on the same two backgrounds. All four frame-by-width arms recorded zero alarms on the same two dated HOLD epochs. The dated addendum reports the retained-information and paired loss contrasts. [Numeraire addendum, 29 December 2026](dec29_ia_ecb_reserve_20261229.md)

## Related financial work and continuity

Mahns, Balestriero and Assran (ICML 2026) report a temporal JEPA with a permutation-invariant daily-asset tokenizer for U.S. equities. Their abstract describes stronger links to volatility and other second-moment features than to market direction. They report predictive value for gradual recovery and limited utility for abrupt stress onset. The citation uses the results described in their published abstract. The present case study evaluates causal alarm decisions and their calibration scope on the ECB archive. [Mahns et al., ICML 2026](https://proceedings.mlr.press/v306/mahns26a.html)

The earlier R29-I04 synthetic direction-learning study closed at its prespecified true-null-probability DEV gate. The learner recorded eight useful hits in 128 positive-orientation bases and the fixed bank recorded two. The gain of 4.6875 percentage points fell below the five-point continuation threshold. That decision remains part of the evidence record. [R29-I04 closure](dec28_ia_r29_i04.md)

## Evidence pins

- Source admission and original pilot at `2c774b6bddbf2d67550cadaa091a3d3c53126d13` and `2460645edcbeffe88505e42d8599b699a3d3725b`. [Admission](../../results/r29_ia/ecb/ADMISSION.json) [Pilot](../../results/r29_ia/ecb/pilot/STATUS.json)
- I01 contract and I02 dimension comparison at `4a909c7b1c913ce758253aee6edfd2834b9e84ed` and `92cb8ad3d78d81222543a735ed73731485d5014a`. [I01](../../results/ecb29_ia/i01/ECB_COMMON_READY.json) [I02](../../results/ecb29_ia/i02/ECB_DIMENSION_READY.json)
- I03 calibration and I04 attribution at `ec5c9fdd860973b079d89d241ee3b07c1c749a11` and `33449f14d1265ac070d5638f31cb0c126ef5d39c`. [I03](../../results/ecb29_ia/i03/ECB_CALIBRATION_READY.json) [I04](../../results/ecb29_ia/i04/ECB_INFLUENCE_READY.json)
- I05 fitted-Gaussian control and I06 covariance nuisance control at `8faed1c09f3f2f236f269d3881a6664eee40b59d` and `0285ef08d1a4f8f04103a56041d1501ea4b80a4c`. [I05](../../results/ecb29_ia/i05/ECB_GAUSSIAN_READY.json) [I06](../../results/ecb29_ia/i06/ECB_NUISANCE_READY.json)
- Revised I08 exposure audit at `052631484150afb2a724431bb8fd015152ba5300`. R29-I04 closure at `c486ca19bb3e095d379426bb08e042468c8281b0`. [I08](dec29_ia_ecb_exposure_audit.md) [R29-I04](../../results/r29_ia/i04/dev/READY.json)
- IA canonical checksum notice at `c1857c5a971841103d827bbd12c4fb28fd050961`. L4 admission at `07ead3b19ebf57b1dfcf4c493c3a5876bc296fd1`. [Authenticated metadata](../../results/ecb29_ia/exchange/ECB_CANONICAL_CHECKSUM.json) [Independent L4 admission](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/07ead3b19ebf57b1dfcf4c493c3a5876bc296fd1/results/ecb29_l4/l01/ADMISSION.json)
- I07 numeraire reserve at `82834f09d51143b8ce90a84e723c73493bd06cbd`. [I07](../../results/ecb29_ia/i07/ECB_NUMERAIRE_READY.json)
