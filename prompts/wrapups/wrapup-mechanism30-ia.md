# Mechanism IA · MI02 reference checkpoint

## Context

MI02 compares the same LR-JS Page bank at nested widths 20 and 8. The 26-dimensional synthetic law uses independent standard normal ticks, known center and scale, and signed shifts of magnitude 0.5 along coordinate 1 from tick 81 through tick 144. The first eligible score is at tick 65 and the horizon is 180. The preferred count tier was selected using an excluded 64-base timing pilot before final draws.

## Validated results

- Independent bases comprised 16,384 CAL, 16,384 HOLD and 1,024 ALT. Both signs were averaged within each ALT base before paired inference. No invalid paths appeared in the primary tables.
- At nominal α = .05, both cuts used ascending rank 15,566 and marginal rank bound 819/16,385. HOLD alarm rates were 5.164% at width 20 and 5.176% at width 8. The paired counts were 213 both, 633 width-20 only, 635 width-8 only and 14,903 neither. The 90% pointwise Tango interval for the risk difference was [−0.370, 0.346] percentage points, within the prespecified ±1-point margin for this fitted contrast.
- The estimated width-20 minus width-8 difference in L64 was 5.312 ticks, with 95% paired interval [4.657, 5.967]. The useful-alarm probability difference was −20.166 percentage points, with 95% paired interval [−22.365, −17.967]. These estimates condition on one calibration draw.
- The 18 focused tests in `tests/test_mechanism30_ia_mi02.py` passed. Source and clock pins are in `results/mechanism30_ia/mi02_reference/DESIGN.json`. The output digest manifest is `results/mechanism30_ia/mi02_reference/SHA256SUMS`.

## Errors and dead ends

The reference bundle contains only the unchanged adaptive-diagonal positive-part JS procedure. No native fit was executed.

## Current state

`experiments/mechanism30_ia_mi02.py` generates the primary and secondary contrasts, complete ALT alarm partitions and descriptive changed-window diagnostics. The remote payload commit is `97a42a3237d6c28242e9ba40f2bed0d86c694079`. The separate READY pointer identifies the payload paths and the incomplete MI02 controls.

## Vigilance points

The rank bound is marginal over calibration. The Tango and loss intervals describe the fixed cuts and this specified path law. The axis-1 reference receives direction privilege and uses a different dimension. The results are exploratory and apply to one signal, horizon and score family.

## Recommendations

Retain the matched risk and loss reporting when adding the specified metric and shrinkage contrasts. An unchanged ALT twin and a radial benchmark are pending.

## MI01 analytical checkpoint

The finite-episode theory fragment derives retained information, the signed Gaussian envelope, radial power under fixed or random retention, and the penalty identity. The signed fixed-sample oracle reaches power .8 at 99 or 25 changed ticks for per-tick information 0.03125 or 0.125. The analogous retained one-dimensional unsigned radial test requires 126 or 32 ticks. The finite-episode bounds use the probability space of the null-risk guarantee. The individual Neyman–Pearson envelopes are unattainable jointly for more than one positive-information look.

The generator `experiments/mechanism30_ia_mi01.py` and 17 focused tests cover the power, crossover and envelope calculations. The derived tables and figure are in `results/mechanism30_ia/mi01/`, with a SHA-256 manifest. The tables consume no observed data.

## MI09 incremental statistics checkpoint

The statistics fragment traces the historical simulation and the separate paired audit to the released aggregates, then reports the fresh reference contrast with the whole-path rank guarantee and the conditional paired equivalence reading. The two comparisons use the same standardized Gaussian law in exact arithmetic and independent calibration draws. The fragment attributes the historical TRAIN provenance to ECB statistics and documents direction privilege, reused retrospective histories and the pending controls. The cross of metric and gain remains the next scientific lot.

The READY pointer identifies the cumulative payload at `28039c2ba9065fc6a94f582a90c934796e89fc0f` and retains the distinct primary MI02 result commit.

## MI02 factorial checkpoint

The eight-arm design crossed width (20 or 8), metric (adaptive diagonal or identity) and gain (positive-part James–Stein or ordinary mean). All arms retained the same Page bank, cap, clock and shifted coordinate. Independent streams used 16,384 CAL, 16,384 HOLD and 1,024 ALT bases, with both signs and one unchanged twin per ALT base. This draw used a distinct seed from the published reference. Twenty-eight focused tests passed.

| Metric and gain | Width 20 minus 8, L64, pointwise 95% interval | Paired HOLD risk difference, 90% interval in percentage points | Equivalence within ±1 point |
| --- | ---: | ---: | --- |
| Adaptive diagonal, James–Stein | +5.85 [5.24, 6.46] | [−1.56, −0.85] | Unestablished |
| Identity, James–Stein | +5.89 [5.28, 6.50] | [−1.51, −0.79] | Unestablished |
| Adaptive diagonal, ordinary mean | +5.34 [4.68, 6.00] | [−0.52, +0.20] | Established |
| Identity, ordinary mean | +5.40 [4.74, 6.06] | [−0.54, +0.18] | Established |

Within-width metric and gain contrasts met the risk-equivalence criterion. Adaptive diagonal minus identity raised mean loss by 0.12 to 0.20 ticks. James–Stein minus ordinary mean lowered mean loss by 0.47 to 0.99 ticks. All six L64 interaction intervals included zero. These paired estimates are conditional on this calibration draw and support no additive attribution. In the adaptive-diagonal James–Stein arms, changed minus unchanged twin loss was −5.12 ticks at width 20 and −10.61 at width 8. The aggregate bundle also records all pre-Page increment terms, observed increments and complete alarm partitions. The radial sequential benchmark and estimated-covariance extension are pending.

The cumulative READY pointer identifies factorial payload `8208c7b88be1e1a92e8b3a989b6b019bfaaf90fc` and preserves the earlier reference result commit.

## MI06 local linear access checkpoint

The variational argument covers singular covariance and shows when true-center reflection improves local linear access to an odd location score. At the true center the cubic has location access 0.6 despite its zero point derivative. For the quadratic log-scale code, reflection reduces access from 2 to 0. With a frozen center error of 0.3 standard deviations, the cubic has bias −1.008, location access 0.622 and log-scale access 0.161. An intercept removes constant bias on the reference law and leaves the even component. The independent FIT/HOLD probe reports conditional uncertainty on the variational value. The analytic note and 24-row synthetic table are in `results/mechanism30_ia/mi06/`. All 34 focused tests passed.

The cumulative READY pointer also identifies MI06 payload `fb7def983415458e823fe5a6e95b0bffa97a18b1`. Its conditional linear-access quantities are separate from the sequential MI02 findings.

## MI03 synthetic transport checkpoint

The 26-dimensional synthetic test used 4,096 FIT rows, 256 shared CAL bases, a separate 256-base CAL redraw, 256 HOLD bases and 128 ALT bases. The map, transported center and metric, orthogonal rotation after whitening and projected Gaussian information met their numerical tolerances. The covariant score variants differed by at most 2.14 × 10⁻¹³. With shared CAL, full isotropic whitening, the full adaptive whitened metric and the transported PCA8 projection gave the same alarm classifications and first ticks on the tested paths.

At nominal α = .05, replacing shared CAL with a separate CAL draw changed the transported PCA8 cutoff from 4.2010 to 3.8746 and changed five HOLD alarm classifications. Under shared CAL, fitting a new PCA8 plane changed nine of 256 HOLD classifications and lowered retained information share from 0.3348 to 0.2917. Extracting the diagonal after rotation changed scores and cutoffs, with no HOLD classification change in this sample at α = .05. Shrinking before whitening changed 17 HOLD alarm classifications at the same α. These are diagnostic counts from one synthetic configuration.

The generator is `experiments/mechanism30_ia_mi03.py`. All 15 focused tests and the numerical transport checks passed. The seven tables and their hash manifest are in `results/mechanism30_ia/mi03/`.

The cumulative READY pointer identifies MI03 diagnostics at `5601e27dd51f28eca6be290f9642e1cb0661d4c0`.

## MI05 nuisance calibration checkpoint

The width-8 LR-JS score stayed fixed across all three policies. A multiplier of 1.5 acted on ticks 81–144 before adding the same raw shift. Calibration used 16,384 bases, with 8,127 nuisance selections in the independently labeled mixture. HOLD used 16,384 paired bases; ALT used 1,024 paired bases, both signs and unchanged twins. The nominal changed-tick information for the raw shift is 0.125 nats in clean paths and 0.05556 in nuisance paths. The scale-adjusted comparison is secondary.

| Policy | Cutoff | Clean HOLD | Nuisance HOLD | Equal-weight HOLD | Equal-weight raw-shift L64 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Clean only | 4.1483 | 4.71% | 29.34% | 17.02% | 47.82 |
| 50/50 mixture | 6.1103 | 0.57% | 9.58% | 5.08% | 56.91 |
| Maximum of stratum cuts | 7.1708 | 0.16% | 5.06% | 2.61% | 59.51 |

The nuisance cut binds the composite rule. At nominal α = .05, the rank guarantee is marginal over CAL draws under the clean law for the clean-only cut, under the mixture law for the mixture cut, and under each specified stratum for the composite cut. Observed HOLD and ALT summaries condition on the realized cuts. The mixture-minus-composite equal-weight raw-shift loss contrast is −2.60 ticks, with 95% paired interval [−2.85, −2.35], across policies with different risk targets. Under the composite cut within nuisance paths, the raw-shift loss relative to its unchanged twin is −4.70 ticks [−5.27, −4.13].

The generator is `experiments/mechanism30_ia_mi05.py`. The 30 focused and reference tests passed. Twelve aggregate outputs and their digest manifest are in `results/mechanism30_ia/mi05/`. Past-only RMS and context-oracle variants remain pending.

The cumulative READY pointer identifies MI05 calibration payload `7e330baa30cc9471999adeeb74ec188f3d2270bf`.

## MI04 direction prior checkpoint

Seven procedures used one CAL draw of 2,048 bases, 4,096 HOLD bases and 256 sign-paired ALT bases per direction law. The first-eight direction law retained all of the 0.125 nats of per-tick information in eight coordinates. The full-sphere law retained a mean share of 0.308. Each ALT base used one fresh direction per law and shared innovations across laws and arms.

The weighted-minus-isotropic Gaussian mixture scan reached an L64 difference of −5.29 ticks [−6.37, −4.22] for first-eight shifts and +0.73 [−0.23, +1.69] for full-sphere shifts. Its HOLD risks were 4.44% and 4.66%, with a paired pointwise 90% interval [−0.85, +0.41] percentage points, within the prespecified equivalence margin. Full-minus-truncated radial and LR-JS loss contrasts changed sign across the two direction laws, with risk equivalence unestablished for those width contrasts. The one-coordinate law is unmeasured, so the coordinate-maximum comparator supplies no sparse-shift performance claim. The 12 focused tests passed. Tables and digests are in `results/mechanism30_ia/mi04/`.

## MI07 calibration spread checkpoint

The strict maximum of three exchangeable calibration maxima gives a 25% marginal upper bound. With continuous independent maxima the realized-cut risk follows Beta(1,3). The standard 5% rule instead uses an infinite cutoff at that sample size. The theoretical table also gives exact continuous-law reference quantiles at 512, 2,048, 8,192 and 16,384 bases.

Two disjoint 2,048-base CAL draws for one fixed width-8 LR-JS score yielded cutoffs 4.0647 and 4.2125. On the shared 4,096 HOLD bases, observed risks were 5.005% and 4.321%. Their paired difference was +0.684 percentage points, with an asymptotic pointwise 90% interval [+0.502, +0.930] and one-sided discordance. On the same 256 ALT bases for both cuts, pairing the two signs within base gave an A-minus-B L64 estimate of −0.576 ticks [−0.835, −0.317]. This measures sensitivity to the two thresholds. The training-size extension is unmeasured. The 11 focused tests passed. Results and digests are in `results/mechanism30_ia/mi07/`.

The cumulative READY pointer identifies MI04 and MI07 at `6e0962cd4ebcc9e440164904606b6ba441b7e4cc`.

## MI08 conditional scale checkpoint

Two bilateral Page scores used the same revealed predictable state and axis. One arm used exact state scales and the other used scales estimated from one independent 769-row FIT sample. The strict joint cuts used 2,048 CAL bases. On 4,096 common HOLD bases, observed fitted and exact alarm risks were 4.224% and 4.028%, with a paired pointwise 90% interval [−0.010, +0.419] percentage points within the equivalence margin. On 256 sign-paired ALT bases, fitted-minus-exact L64 was +0.574 ticks [0.256, 0.892]. The experiment conditions on one FIT and one CAL draw and the specified revealed-state law.

The exact likelihood-ratio factor and the bounded odd bet have null conditional mean one under their stated assumptions. The fitted factor can differ from one, and both Page statistics use rank calibration. All 16 focused tests passed. Proof, tables and digests are in `results/mechanism30_ia/mi08/`.

The cumulative READY pointer identifies MI08 payload `03642c7f9188d67c5afb1c2a955bd24250a6d79c`.

## MI09 synthesis checkpoint

The [MI09 addendum](../../results/mechanism30_ia/MI09_ADDENDUM.md) summarizes the accepted direction, width, calibration, transport and conditional-scale evidence. Its 17 links and numerical claims were checked against the released artifacts. The original statistics fragment links to the addendum. The synthesis retains the adverse cells and separates pathwise risk equivalence, nominal rank bounds and useful-alarm loss.

The dedicated MI02 radial sequential and estimated-covariance extensions, the MI04 one-coordinate law, the MI05 RMS and oracle extensions, the MI07 TRAIN-size comparison and native reruns remain outside the completed evidence.

The combined MI01–MI08 targeted suite passed 145 tests. All nine result manifests passed SHA-256 verification.

The cumulative READY pointer identifies the IA synthesis payload at `4849458ad1afda31b97aff0cd5f78f24c242000c`.

## MI04-R independent replication checkpoint

The locked primary contrast is the within-base interaction D(full sphere) minus D(first eight), where D is weighted minus isotropic L64 after averaging the two signs. Two independent 16,384-base CAL draws shared a disjoint 16,384-base HOLD and 1,024-base ALT. CAL_A gave +6.527 ticks [6.067, 6.987], with components +1.276 and −5.251. The paired HOLD difference was −0.696 percentage points, with 90% Tango interval [−1.013, −0.380]. Risk equivalence is unestablished for CAL_A. CAL_B sensitivity gave +6.560 ticks [6.099, 7.021] and attained risk equivalence.

The separate one-coordinate block used 2,048 CAL, 4,096 HOLD and 256 ALT bases. The coordinate maximum minus multiscale radial contrast was −6.543 ticks [−7.809, −5.277], with equivalent paired HOLD risk. The weighted minus isotropic contrast was +0.357 ticks [−0.573, 1.287] across all coordinates. Stratum counts, fixed-64-row scores at tick 144 and the fixed-share companion are in the result bundle.

The focused suite passed 23 tests. Verification covered the full and primary manifests, executed source digests, role keys, signed partitions, rank calibration and paired intervals derived from the exported sums. See [the evidence note](../../results/mechanism30_ia/MI04_R_ARTICLE_FRAGMENT.md). The CAL_B sensitivity reuses HOLD and ALT and does not add independent replicates. The fixed-window results have no pathwise ordering claim.

The READY pointer names MI04-R payload `a978288d968a73e2c45a692387b018178c86e064` and marks the primary risk gate as unestablished. It preserves the preceding MI09 synthesis pointer independently.

## MI02 fixed-window radial checkpoint

The fixed score is the squared norm of the inclusive 64-row sum divided by 64 at ticks 65–180. The comparison uses the unchanged predictable diagonal LR-JS Page bank at the same widths of 8 and 20. Both use common fresh Gaussian bases with shifts of ±0.5 on the first coordinate at ticks 81–144. Calibration uses an arm-specific rank of whole-path maxima. The excluded 64-base timing pilot selected 16,384 CAL, 16,384 HOLD and 1,024 ALT bases before the final draws.

At nominal .05, the radial HOLD risks were 4.987% and 4.620% for widths 8 and 20. The JS risks were 4.498% and 5.103%. Both width contrasts and both within-width radial-versus-JS contrasts met the ±1-point equivalence criterion with pointwise 90% Tango intervals. The arm-level rank bounds are marginal over CAL draws.

On ALT, the 20-minus-8 L64 contrasts were +4.667 ticks [4.136, 5.199] for radial and +5.555 [4.931, 6.179] for JS. The within-base interaction, radial width contrast minus JS width contrast, was −0.888 ticks [−1.551, −0.225]. The L125 interaction was −0.113 ticks [−2.042, 1.815]. The useful-probability interaction was −1.270 percentage points [−3.701, 1.162]. Within widths, radial had higher useful probability and higher L64 than JS, while its L125 was lower. These summaries condition on one CAL draw and the specified synthetic design. The score families differ in accumulation and window search as well as metric and shrinkage.

The 32 focused tests passed. Verification matched the result manifest, four executed source digests, exact arm counts, the declared clock and the paired interval arithmetic. Tables are in `results/mechanism30_ia/mi02_radial64/`. The superseded 32-tick candidate remained private and did not contribute to any estimate.

The cumulative READY pointer names radial-control payload `ffec75b6d4f7dab5cea650b82d68693943e40f29` and preserves the MI04-R and MI09 payload references.

## MI05 causal RMS and stratum-oracle checkpoint

The fixed design used 16,384 CAL, 16,384 HOLD and 1,024 ALT bases, paired across arms and strata within roles. The scalar RMS uses up to 64 strictly preceding raw rows with a startup factor of one and floor of 1e-12. Neither ordinary arm receives the stratum. Both use a composite threshold bound by the higher nuisance cutoff. The oracle uses the original score and a separately calibrated cutoff selected from the revealed stratum. The stress window moves the scale nuisance to ticks 65–128, keeping the shift at 81–144 and reusing the original frozen thresholds.

For the raw shift, RMS minus the original composite procedure gave L64 contrasts of −2.505 ticks [−2.794, −2.216] in CLEAN, −0.180 [−0.557, 0.198] in NUISANCE, and −1.343 [−1.589, −1.097] under equal weights. The marginal increment over paired unchanged twins was −1.083 [−1.343, −0.822]. The two stratum-level paired HOLD contrasts met pointwise risk equivalence. The marginal risk difference was +0.372 percentage points, with 95% paired interval [+0.238, +0.506]. Marginal equivalence was unassessed. For the adjusted shift the NUISANCE contrast was +0.136 ticks [−0.206, +0.478]. Under shifted nuisance timing the raw contrast was +1.162 ticks [+0.838, +1.485], a stress diagnostic outside the calibration law.

The oracle lowered CLEAN L64 by 8.909 ticks [8.358, 9.460], while CLEAN HOLD risk rose from 0.171% to 4.944%. The paired 90% interval for the increase was [+4.506, +5.054] percentage points, a mismatch. The oracle and the original composite procedure coincide under NUISANCE because they use the same cutoff. This comparison measures a benefit of access to the stratum and of using more of the CLEAN risk budget. The two effects are not separated. No divisor hit the floor. The observed mean HOLD divisor reached 1.25 after 29 ticks in both nuisance windows. Its fall lag was 36 ticks for shifted timing, and the divisor remained above 1.25 at the end of the aligned horizon.

The focused suite passed 25 tests. Verification matched 15 result digests, five executed source digests, the calibration policies, partitions, paired contrast arithmetic and the recorded divisor lags. Tables are in `results/mechanism30_ia/mi05_nuisance_controls/`.

The cumulative READY pointer names MI05 controls payload `799c7a0a2f3b88dc6dfd674c4f23fd53d0568b27` and marks the oracle's CLEAN risk mismatch and the exploratory offset result.

## MI02 and MI07 known-center covariance checkpoint

The fixed comparison held the raw shift at ±0.5 on coordinate one and used nested widths 8 and 20 with known center zero. The static JS gain, cap norm and increment use the same precision. The empirical estimate uses XᵀX/n, and Ledoit–Wolf shrinks it toward the scalar identity target. The oracle uses identity precision. The original adaptive diagonal score is a separate reference. CAL used 16,384 bases, HOLD used 16,384 and ALT used 1,024. The designs share these evaluation bases across fits and arms.

At the locked 769-row fit, the 20-minus-8 paired L64 estimates in ticks were +5.999 [5.359, 6.638] with empirical covariance, +5.856 [5.252, 6.461] with Ledoit–Wolf, +5.907 [5.306, 6.508] with identity precision and +5.944 [5.337, 6.550] with adaptive diagonal JS. All four pointwise paired HOLD intervals were within ±1 percentage point. Ledoit–Wolf minus empirical L64 at widths 8 and 20 was +0.164 [−0.057, 0.384] and +0.021 [−0.255, 0.298]. Both intervals include zero. The fitted shrinkage weights were 1.000 at width 8 and 0.920 at width 20.

The size study uses prefixes of 256, 769 and 4,096 rows within each of eight independently generated TRAIN draws. The 48 fitted width contrasts had positive L64 estimates and met the pointwise HOLD equivalence criterion. The observed between-fit SDs of the L64 width estimates were 0.486, 0.503 and 0.191 ticks for empirical covariance, and 0.171, 0.133 and 0.018 for Ledoit–Wolf. These distributions reuse one set of CAL, HOLD and ALT paths. The between-fit spread is descriptive and includes the response of each fit's calibrated cutoff. No independent CAL redraw or training-population variance decomposition was run.

All 40 focused tests passed. The audit matched twelve output digests and four executed source pins, independently recomputed 96 fitted covariances and spectra, and checked rank, signed partitions, paired contrast arithmetic and spread summaries. The aggregate bundle is in `results/mechanism30_ia/mi02_mi07_covariance/`.

The cumulative READY pointer names joint covariance payload `6300caf2a1fddd5eb779ab9b6fa55b7ac94726ba`. MI04-R and all six amended synthetic extensions have final aggregates. The paper review and delivery remain separate checkpoints.

## MI09 amendment synthesis checkpoint

The independent review checked the scope of first-alarm capped loss, the CAL_A gate, sign pairing, fixed-window calculations, and shared evaluation at varying TRAIN sizes. The public MI09 addendum now includes the approved replication and six extensions. MI08's opening summarizes its already measured revealed-state result. The scalar estimates and scientific CSVs are preserved. The private reviewer output and manuscript remain in the IA handover.

The public synthesis payload is `1a79c0f996ca1b81a039f2809e573ad3eaf8a0b2`. The update checks all 25 addendum links and the MI08 result manifest. The READY pointer keeps the original synthesis and covariance payloads traceable.

## MI04 and paired-risk targeted audits

The targeted work starts at `09d4e515887985bafc90b28f716c1079c5b387ca`. It replays the original MI04 and MI04-R ALT bases with the published cuts, replays the published MI05 composite-cut HOLD bases, and reconstructs the MI02 radial-risk interaction from the published paired histogram. No new base, fit, or cut enters these estimates.

The isotropic scan's window norm and strict first alarm are invariant under a common orthogonal rotation of the entire path. This yields equality of the isotropic alarm distributions under the two shift-direction laws. The paired replay compares different shifts under the same unrotated noise. For the weighted arm, the full-sphere minus first-eight L64 contrasts in ticks were +5.969 [5.118, 6.820] in original MI04, +6.587 [6.155, 7.019] at CAL_A and +6.598 [6.167, 7.029] at CAL_B. The MI04-R primary interaction remains +6.527 [6.067, 6.987] at CAL_A. Its 90% paired HOLD risk interval [−1.013, −0.380] percentage points crosses the −1-point equivalence margin.

The MI05 marginal RMS risk contrast is +0.372 [0.238, 0.506] percentage points. The MI02 radial-minus-JS width interaction is −0.970 [−1.462, −0.479] percentage points. Both use paired 95% intervals over 16,384 bases in separate HOLD namespaces. The added 90% intervals are descriptive. All previously reported quantities reconciled at the published cuts.

The focused groups passed 45 MI04 and 37 paired-risk tests. The 13 aggregate members, replayed inputs, paired support counts, and interval arithmetic were checked independently. The respective manifest SHA-256 digests are `fc3b594c2405df5880ce347f9ec435a6f7197440b344a14dea60ff3bcec2e7d0` and `97496f9cf8da3139b29271316cda4a591a2cc3fcfd9509dbe704e817bae3e332`. The adapters are `experiments/mechanism30_ia_mi04_replay_audit.py` and `experiments/mechanism30_ia_paired_risk_audit.py`. The English paper fragments and derivation sit alongside the aggregate manifests in `results/mechanism30_ia/`. The private review package remains under the existing delivery clock.

The remote payload `5f85177be6c618c092c2ef136e98d37608d19a4c` contains the verified audits and English fragments. The combined test run passed 82 tests. The separate READY pointer adds 21 approved paths and retains the prior amended synthesis reference.
