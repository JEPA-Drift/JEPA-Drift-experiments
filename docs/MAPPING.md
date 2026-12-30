# Number mapping

Project rule (CLAUDE.md): every reported number traces to a CSV and a script. This file lists only verified references: the six Entries at base `69d562419be77b17af9e56711a6ae069caa6bfc4` and the nine Source entries at base `1440927b49463c13bdd0c819fcd73f30d6a32c31` (lot 21-rest P, 2026-11-07). Stream 21 created it on 2026-11-06 without a repository checking tool. A one-off read-only check, which is not a tracked source or tool, verified the six correspondences (audit §3). The census, the unmapped classes and the gaps are in `docs/audits/stream_21_trace_scope_2026_11_06.md`.

## Coverage of `paper/*.tex` at the base

| Quantity | Count |
|---|---|
| Tagged numbers (`\E{}` macros) | 0 |
| Numeric tokens enumerated (`sec3_theory.tex` 222, `appA_proofs.tex` 285) | 507 |
| Result-bearing occurrences (manual classification, all in `sec3_theory.tex`) | 19 |
| Entries: mapped to a single cell of the sealed J1 CSV, status `READ_MATCH` | 6 of 19 |
| Source entries: mapped to a single cell of the Section 3 analytic CSV, status `READ_MATCH` | 9 of 19 |
| Not mapped: 4 range endpoints without an identified source (l. 111: `13`, `16`, `8`, `11`), status `UNSOURCED` | 4 of 19 |

`READ_MATCH` means only one thing: the LaTeX literal equals the source cell rounded by the rule below. It certifies no scientific conclusion, no ARL0, FPR or ADD reading beyond the column definitions, and no other sentence of the paper. It also does not claim that the current code reproduces the J1 CSV: neither lot 21 nor lot 21-rest P reran the J1 producer. For the Source entries, a test checks that a fresh run of the analytic producer rewrites the committed CSV byte for byte.

## Source of entries 1–6

- **CSV.** `results/e2/e2_cells.csv`, SHA-256 `e315e537ead0f656e4bcd3897e6ff04075f3780a8fbe642e258864739b570823` (disk and Git index). It has 47 lines (header plus 46 rows) in native CRLF and is marked `-text`. It was written by the J1 run (`results/e2/J1_report.md`: `make j1`, master seed 20261018), added in `320dea7` and given its exact-path line-ending attribute in `67437b3`. It is read-only and never re-exported or normalised.
- **Producer script.** `experiments/e2_floor_validation.py`, function `arm_g1`, which evaluates the analytic formulas of `jepadrift/floors.py`.
- **LaTeX.** `paper/sec3_theory.tex`, SHA-256 `6bfebdd022d55ca37abb0e695b946bd61b8d9e44012cea5165bac6bebf7c4013`. Line 52 is the paragraph after Proposition `prop:floor`, in subsection `sec:floor`. Line numbers are valid for this file hash only.
- **Rounding rule.** `{,}` is removed from the LaTeX literal; then `Decimal(cell).quantize(Decimal(1), rounding=ROUND_HALF_EVEN)` must equal the literal at 0 decimals. None of the six cells sits on a tie. An empty, NaN or infinite cell is never mapped, and never as 0.

## Column definitions

The six entries come from analytic columns of the G1 arm: Gaussian i.i.d., known direction, D = 1, SR = 1, so I = SR²/504 nats/day. None of them is a measurement.

- **`first_order`** = ln(γ)/I, computed by `floors.first_order_floor`. It is numerically the evidence budget τ_γ of Lemma 1: **budget** reading. The value depends only on (γ, I), so the `onset`, `cusum_t` and `cusum_x` rows hold the same text. The key fixes `mode=onset` to select exactly one row.
- **`pred_delay`** is the analytic delay predicted for the row's detector:
  - mode `cusum_x`: `floors.cusum_exact`, the CUSUM whose threshold is calibrated to ARL0 = γ.
    - **exact** names this reading (ARL0 calibrated to γ), not the precision of the stored value.
    - The stored value is Φ(γI)/I, the diffusion approximation that `C-e1-readings` (`docs/DEVIATIONS.md`) reports as `add_diffusion_approx`. It is not an exact ADD at finite γ.
    - It certifies no attained ARL0: the CSV holds the Monte Carlo ARL0 separately, in `arl0_mc`.
  - mode `cusum_t`: `floors.cusum_threshold`, the CUSUM e-detector stopped at ln γ, with h' = ln γ + 2ρθ. This is the **anytime-valid** reading.
- **`mean_delay`** is the Monte Carlo mean over the replicates of each row, a measurement. It is not the source of any number in this file.
  - For entry 1 it rounds to the same literal (J1 report: measured 16.730, predicted 16.715). That entry is tied to `pred_delay` by the sentence ("Φ gives Lorden-optimal delays"), not by the rounded value.
  - For entries 2–6 the two columns round to different integers.

## Check inputs

`tools/trace_numbers.py` reads this table, the Entries table and, when both exist, the Sources and Source entries tables at the end of this file. It refuses, before any read, a CSV path outside `results/`, a LaTeX path outside `paper/` and a CSV declared twice, and it parses every CSV strictly. It exits 0 only when every SHA-256 value matches, every key names each Key column of its source once (in any order), each table holds exactly the declared number of rows and every entry is `READ_MATCH`. In the Entries table literals must be integers: the rounding rule covers 0 decimals, and a decimal literal is refused. Source entries are rounded half-even at the exponent of their literal. On its LaTeX line, a literal counts only as a complete unsigned numeral: digits inside a signed (`-`, `+`, `−`), exponent (`e`, `^`), leading-dot or comma-grouped number do not count. `tests/test_trace_numbers.py` runs the check at every `make check`. Its success covers only the verified subset, Entries plus Source entries of Result-bearing occurrences, and certifies no more than `READ_MATCH` does.

| Input | Value |
|---|---|
| CSV | `results/e2/e2_cells.csv` |
| CSV SHA-256 | `e315e537ead0f656e4bcd3897e6ff04075f3780a8fbe642e258864739b570823` |
| Key columns | `arm, mode, background, dim, sr_annual, gamma` |
| LaTeX | `paper/sec3_theory.tex` |
| LaTeX SHA-256 | `6bfebdd022d55ca37abb0e695b946bd61b8d9e44012cea5165bac6bebf7c4013` |
| Entries | 6 |
| Result-bearing occurrences | 19 |

## Entries

| # | LaTeX location | Literal | Reading | Full key | Column | Source text | Rounded | Status |
|---|---|---|---|---|---|---|---|---|
| 1 | `paper/sec3_theory.tex:52` | `17` | exact | arm=G1, mode=cusum_x, background=gauss, dim=1, sr_annual=1.0, gamma=20 | `pred_delay` | `16.71475236584297` | 17 | `READ_MATCH` |
| 2 | `paper/sec3_theory.tex:52` | `142` | exact | arm=G1, mode=cusum_x, background=gauss, dim=1, sr_annual=1.0, gamma=252 | `pred_delay` | `142.0388135314031` | 142 | `READ_MATCH` |
| 3 | `paper/sec3_theory.tex:52` | `1{,}510` | budget | arm=G1, mode=onset, background=gauss, dim=1, sr_annual=1.0, gamma=20 | `first_order` | `1509.849065871212` | 1510 | `READ_MATCH` |
| 4 | `paper/sec3_theory.tex:52` | `2{,}787` | budget | arm=G1, mode=onset, background=gauss, dim=1, sr_annual=1.0, gamma=252 | `first_order` | `2786.832260105758` | 2787 | `READ_MATCH` |
| 5 | `paper/sec3_theory.tex:52` | `1{,}066` | anytime-valid | arm=G1, mode=cusum_t, background=gauss, dim=1, sr_annual=1.0, gamma=20 | `pred_delay` | `1066.2595750101377` | 1066 | `READ_MATCH` |
| 6 | `paper/sec3_theory.tex:52` | `2{,}322` | anytime-valid | arm=G1, mode=cusum_t, background=gauss, dim=1, sr_annual=1.0, gamma=252 | `pred_delay` | `2321.684670063548` | 2322 | `READ_MATCH` |

Verification: a read-only standard-library check, run on 2026-11-06 with exit 0; the CSV SHA-256 was identical before and after. The command, its output and three negative witnesses are in section 3 of the audit.

A new entry gives:
- the LaTeX file, line and file SHA-256, and the exact literal;
- the CSV path relative to the repository, with its SHA-256;
- a key that selects exactly one row, the column and the source text;
- the rounding rule, the reading and the producer script.
- the updated Entries count of Check inputs; the key names exactly its Key columns.

## Section 3 analytic values

Lot 21-rest P traces nine analytic values of `paper/sec3_theory.tex` to `results/sec3/sec3_analytic.csv` (SHA-256 in Sources), written by `experiments/sec3_analytic_values.py` through `save_fair_csv`. The producer evaluates `jepadrift/floors.py` only: no estimation, Monte Carlo arm or PRNG, and no read of `results/e2`. Its `--out` refuses an existing file. Each row is keyed by `quantity, parameters` and carries the `id`, `reading`, `approximation` and `anchor` that bind it to one occurrence.

- `mixture_multiplier`, D = 1, 10, 64, 500 and 128 at γ = 504 (l. 80): M(D, γ) of Proposition 3 (`floors.mixture_multiplier`), the fluid delay multiplier of the isotropic Gaussian mixture e-process stopped at the e-value threshold γ. Reading **anytime-valid**, approximation **fluid**, anchor `$M=`. The D = 128 row is the trunk multiplier of the sentence; the design bound `D\le16` stays outside the mapping.
- `absorption_ratio`, τ_a/τ_γ = 2.5, 4 and 8 (l. 105): the fluid absorption delay over τ_γ, −(r/2) ln(1 − 2/r) (`floors.absorption_delay(1, r)`). Reading **budget** (a ratio to τ_γ), approximation **fluid**, anchor `\tau_a/\tau_\gamma=`.
- `arl0_over_add_diffusion`, γ = 252 and SR = 1 (l. 52): γ over Φ(γI)/I with I = SR²/504 (`floors.cusum_exact`), the calibrated ARL0 over the diffusion approximation of the delay of the CUSUM calibrated to ARL0 = γ. Reading **exact** (the ARL0 calibration), approximation **diffusion**: not an exact ADD at finite γ. Its denominator equals the `pred_delay` cell of entry 2, which a test checks.

Rounding is half-even at the exponent of the literal, on the cell text: two decimals for `2.01`, one for `5.2` and `1.8`.

The literal `2.01` occurs twice: M at D = 10 on l. 80 and the absorption ratio at τ_a/τ_γ = 2.5 on l. 105. Both cells round to 2.01, so the value alone cannot tell the two occurrences apart. Their anchors are disjoint (`$M=` is absent from l. 105, `\tau_a/\tau_\gamma=` from l. 80), and the selected row must carry the ID, anchor, reading and approximation of the entry. Exchanging the two keys gives `BINDING_MISMATCH`; exchanging all their references gives `ANCHOR_ABSENT` (both tested). An anchor shows only that a text stands on the declared line; it certifies no sentence.

These entries certify that literal, analytic cell and rounding agree. They certify no measured delay, ARL0 or FPR and no reproduction of a measurement. The four range endpoints of l. 111 stay `UNSOURCED`.

## Sources

`tools/trace_numbers.py` reads this table and the Source entries table only when both are present. Each source is a CSV under `results/`, distinct from the CSV of Check inputs, with its SHA-256, its own Key columns and the number of Source entries that use it. Its header must hold the columns `id`, `anchor`, `reading` and `approximation`.

A Source entry gives:
- an occurrence ID, its source, the LaTeX location and literal (integer or decimal) and the anchor of its quantity;
- its reading (`budget`, `anytime-valid` or `exact`) and approximation (`fluid` or `diffusion`);
- a key that names exactly the Key columns of its source, the column, the source text and the rounded value.

The anchor must stand on the LaTeX line, and the selected row must carry the ID, anchor, reading and approximation of the entry.

| Source | CSV | CSV SHA-256 | Key columns | Entries |
|---|---|---|---|---|
| sec3_analytic | `results/sec3/sec3_analytic.csv` | `de6217be14498bb486458257f0d615261b818fea58e18dcfe94c910d4bf0921a` | `quantity, parameters` | 9 |

## Source entries

| ID | Source | LaTeX location | Literal | Anchor | Reading | Approximation | Full key | Column | Source text | Rounded | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ARL0ADD-G252-SR1 | sec3_analytic | `paper/sec3_theory.tex:52` | `1.8` | `expected run to a false alarm` | exact | diffusion | quantity=arl0_over_add_diffusion, parameters=gamma=252; sr_annual=1.0 | `value` | `1.7741629469770654` | 1.8 | `READ_MATCH` |
| M-D1-G504 | sec3_analytic | `paper/sec3_theory.tex:80` | `1.22` | `$M=` | anytime-valid | fluid | quantity=mixture_multiplier, parameters=D=1; gamma=504 | `value` | `1.2239421009676335` | 1.22 | `READ_MATCH` |
| M-D10-G504 | sec3_analytic | `paper/sec3_theory.tex:80` | `2.01` | `$M=` | anytime-valid | fluid | quantity=mixture_multiplier, parameters=D=10; gamma=504 | `value` | `2.0057517760705341` | 2.01 | `READ_MATCH` |
| M-D64-G504 | sec3_analytic | `paper/sec3_theory.tex:80` | `3.91` | `$M=` | anytime-valid | fluid | quantity=mixture_multiplier, parameters=D=64; gamma=504 | `value` | `3.905601272609708` | 3.91 | `READ_MATCH` |
| M-D500-G504 | sec3_analytic | `paper/sec3_theory.tex:80` | `9.64` | `$M=` | anytime-valid | fluid | quantity=mixture_multiplier, parameters=D=500; gamma=504 | `value` | `9.6426581917156557` | 9.64 | `READ_MATCH` |
| M-D128-G504 | sec3_analytic | `paper/sec3_theory.tex:80` | `5.2` | `$M=` | anytime-valid | fluid | quantity=mixture_multiplier, parameters=D=128; gamma=504 | `value` | `5.2252126569106583` | 5.2 | `READ_MATCH` |
| ABS-R2.5 | sec3_analytic | `paper/sec3_theory.tex:105` | `2.01` | `\tau_a/\tau_\gamma=` | budget | fluid | quantity=absorption_ratio, parameters=tau_a/tau_gamma=2.5 | `value` | `2.0117973905426254` | 2.01 | `READ_MATCH` |
| ABS-R4 | sec3_analytic | `paper/sec3_theory.tex:105` | `1.39` | `\tau_a/\tau_\gamma=` | budget | fluid | quantity=absorption_ratio, parameters=tau_a/tau_gamma=4 | `value` | `1.3862943611198906` | 1.39 | `READ_MATCH` |
| ABS-R8 | sec3_analytic | `paper/sec3_theory.tex:105` | `1.15` | `\tau_a/\tau_\gamma=` | budget | fluid | quantity=absorption_ratio, parameters=tau_a/tau_gamma=8 | `value` | `1.1507282898071236` | 1.15 | `READ_MATCH` |

## Stream 19 E4 cost-pilot sources (measured, 2026-11-12)

These files are the sources of the numbers reported in `docs/audits/stream_19_e4_cost_pilot_20261112.md`. They hold
CPU/RSS measurements, conditional `ESTIMATE` scenarios, schema arithmetic and a deterministic analytic diagnostic, and no
detection performance; the scientific full campaign was not executed. Producer: `experiments/e4_alignment.py` (SHA-256
`e457ebae9011a5f1d1b0b9bc43d38f2ab97a70bccd64069dba07ad51996efd01`, configuration `configs/e4_alignment.yaml`
`5b9086948f3d7a49753a64d5b2ff01616ecaa1e02e2574777f45db51a3b3d1f2`); aggregation command
`logs/stream_19_e4_code/cost-report-command-20261112.md` (ignored log). The SHA-256 of each per-partition `cost.csv`,
`partition.json` and `session.json` is listed in `source_manifest.csv`.

| Reported quantity | File | SHA-256 | Status |
|---|---|---|---|
| Analytic one-atom clocks (report section 6) | `results/e4_alignment/precheck_20261112/partitions/precheck/analytic_precheck.csv` | `afe7164dee6e331d1ae132991a5514ad137671cac6ac9163636a9bcb7611e012` | `DETERMINISTIC_ANALYTIC` |
| Per-attempt external CPU, wall time, RSS (section 3) | `results/e4_alignment/cost_report_20261112/external_attempts.csv` | `45b79711c50eac4b286cfc9d8326b64dc241f2033c75cd07d0d83b4099b66925` | `MEASURED` |
| Consumed CPU, peak RSS, attempt counts (section 3) | `results/e4_alignment/cost_report_20261112/resource_summary.csv` | `afdd2ee23d1d8ca4f328d0f5d8e4f7a8de9bdbb8ecf3b87988aaa82ad1c2b4ce` | `MEASURED` |
| Stage and in-process invocation rows (sections 3, 8) | `results/e4_alignment/cost_report_20261112/cost_rows.csv` | `478238fb1471e18b7b043197a24d66b3a709618d5e724ef8beab07bc3235c5da` | `MEASURED` |
| Forecast scenarios (section 4) | `results/e4_alignment/cost_report_20261112/forecast_scenarios.csv` | `b3267d0c8d43bde1e5c27e4748d0654c3d44dab3cd60e768c1d1d1aec63da4a3` | `ESTIMATE` |
| Unmeasured overhead (section 5) | `results/e4_alignment/cost_report_20261112/unmeasured_assumptions.csv` | `05830ac6f0b3d54700158eaa5fbb8a2c03f23de9fc0ca3afce8a406c68c8ee5e` | `UNMEASURED_ASSUMPTION` |
| Planned row counts (section 5) | `results/e4_alignment/cost_report_20261112/planned_output_volume.csv` | `fc55a907d82bb95f8c9ac367e7ff3990b010ae6be0d4c2b7c2c881ef1a98e835` | `SCHEMA_MAXIMUM_IF_NO_REFUSAL` |
| Source and partition fingerprints (section 1) | `results/e4_alignment/cost_report_20261112/source_manifest.csv` | `dd7895b29b4b97d4300e4956559b4c10cd881f1ba525a2cf7061cb34a2346598` | `IDENTITY` |
| Report table digests and labels | `results/e4_alignment/cost_report_20261112/manifest.json` | `54f407aad07db8de12dd51af752b1f513070d5c943daeae4ebec54d1c0ac84f0` | `IDENTITY` |

## Stream 19 E4 full sources (terminal campaign, 2026-11-14)

Report: `docs/audits/stream_19_e4_full_20261114.md`, including all-cell appendices. The earlier cost-pilot section
above describes its historical cutoff; the full campaign is now executed. Publication root below is
`results/e4_alignment/full_20261113/`. Producer: `experiments/e4_production.py`, SHA-256
`402d23bf09a76c51f9dbcddaf4cd5edb3cbc476b14b42685871502e8b0826980`; scientific kernels and analysis:
`experiments/e4_alignment.py`, SHA-256 `e457ebae9011a5f1d1b0b9bc43d38f2ab97a70bccd64069dba07ad51996efd01`.
Frozen configuration: `configs/e4_alignment.yaml`, SHA-256
`5b9086948f3d7a49753a64d5b2ff01616ecaa1e02e2574777f45db51a3b3d1f2`.

| Quantity / report location | File relative to publication root | SHA-256 | Keys and scope |
|---|---|---|---|
| All holdout FPRs and Wilson intervals, sections 5/7 and appendices | `analysis/holdout_fpr.csv` | `20968b0bde02d9024f123e0f394d482dbd42ef2dfe21bff0e02ed84b426c117b` | background,N,method,reading; 168 rows, n_hold=2000 |
| Primary RMST, SE, normal intervals, detection/Wilson, FPR and flags; sections 5/7, appendix A | `analysis/cells_predictive_rank.csv` | `8ffa3c931f5e526addfb46732b9a5c87c4661454b3cb12462f69fd60e857c38b` | background,N,method,reading; 84 cells; n=2000,deff=1 |
| Secondary metrics; section 5, appendix B | `analysis/cells_anytime_valid_horizon.csv` | `961b97111f97347bb7357b992ac1cee632fe29d66f3a9742dae16b45ffb11324` | background,N,method,reading; 84 cells; n=2000,deff=1 |
| Primary local slopes, paired intervals, full-grid qualification and FPR comparability; section 6 | `analysis/contrasts_predictive_rank.csv` | `3270152cfd5573e67b984109ed5c8c73581212b9be58afde2ee5d359bc00a6bb` | background,reading,contrast; 6 rows, all NOT_IDENTIFIED |
| Secondary local slopes and qualifications; section 6 | `analysis/contrasts_anytime_valid_horizon.csv` | `68addf59cb8defb1db12bf038d3c844bf5c8f338e74101f7a369dcb480aa4afe` | background,reading,contrast; 6 rows, all NOT_IDENTIFIED |
| Primary integrity warnings, distinct from FPR flags | `analysis/warnings_predictive_rank.csv` | `34c9998eb17be1f89bbdd921a10e835043f325ee31e7e4a446dd2d6aca3f4f41` | Empty, schema retained |
| Secondary integrity warnings | `analysis/warnings_anytime_valid_horizon.csv` | `34c9998eb17be1f89bbdd921a10e835043f325ee31e7e4a446dd2d6aca3f4f41` | Empty, schema retained |
| Actual raw-table counts, schemas and fragment CSV hashes; section 4 | `manifest.json` | `b7514d600af40dc5e10ac8738333c25059218bd184c4a49008adbe2b5de6d69c` | 672000 trials,84000 maxima,28000 diagnostics,3948000 axes |
| File bytes/SHA, source identity, activation and accounting snapshot; sections 1/4/9 | `PUBLISHED.json` | `5c318af8768b7f1b83e08e30a20dd57067010ad05bf7b70a0cb31d3c03fd544d` | 91 declared files, including manifest; ledger cutoff A0000747 |

The 560 lineage blocks and 354 partitions trace to `lineage.json` and `campaign_plan.json`, bound by PUBLISHED.
All fourteen fit states, thresholds and the shared scalar calibration remain under `records/`; compressed
`trials/`, `calibration_maxima/`, `diagnostics/` and `diagnostics_axes/` preserve every cell and refusal status.
The portable audit reconstructs the blocks and recalculates 42 dictionary calibrations. It checks analysis hashes,
not a complete independent statistical recomputation; scientific source/result review supplies the latter scope
only for the quantities explicitly checked.

RMST is the mean of min(first-hit,H), with H for no alarm. Cell intervals are NORMAL_DEFF1; contrast intervals are
paired-bootstrap percentiles with B_boot=2000 and shared index SHA-256
`0cf0285bad70251a457cb83cc8b69c485677cfadc69e78a798861debba38ed30`. Section 6 estimates are slopes of log-RMST
ratios on log(N), not Lorden ADD or universal exponents. All twelve qualifications fail the prespecified Wilson
detection criterion on the whole grid; estimates and DESCRIPTIVE labels remain visible. Delta_1+Delta_2=Delta
is descriptive, without causal decomposition.

Report rate/count summaries and appendix C are direct selections, counts or subtractions of these cell/FPR tables.
ORACLE_DIRECTION and ORACLE_SCORE1 remain oracle claims; INFO_GAUSS_PROXY_T7 is not exact t7 KL. The fourteen
FPR_ABOVE_NOMINAL flags are pointwise dependent diagnostics. COMMON_NOMINAL_ALPHA_ONLY and the secondary
COMPARABLE_FPR margin diagnostic do not certify equal attained FPR or calibration.

Resource statements have separate cutoffs: the published ledger stops at A0000747; the retained host terminal
receipt reaches A0000749 (34995.28 CPU_s), and its own A0000750 adds 1.43 measured CPU_s. The resulting
34996.71 CPU_s exclude unmeasured infrastructure. The last whole-service snapshot overlaps this ledger and must
not be added to it. The conditional 51150.388723 CPU_s envelope and its uncovered UNKNOWN terms are documented
in `prompts/STOP-stream-19-e4-closeout-accounting-20261114.md`. The explicit researcher disposition is
`prompts/GO-stream-19-e4-finalization-accounting-reserve-20261114.md`: finalization without a global-cap certificate.
Subsequent closeout/hook time, exit and command receipts remain separately retained in the host run journal.
No cost estimate or UNKNOWN entry is converted to a measured value.

## Stream 32 Gaussian pilot

The [R2 receipt](../prompts/RECEIPT-stream-32-pilot-gaussian-20261120.md) records the Gaussian pilot only. The [manifest](../results/pca_info_online/pilot-gaussian/manifest.json) binds the five CSV SHA-256 values for realization `ede212c81c5cd7f98475f271ae56499e47af1d03a4132bd4f3ae715c427c672d`. The producer is [pca_info_online.py](../experiments/pca_info_online.py). The [audit script](../logs/stream-32/audit-pilot-gaussian.py) joins published rows and verified committed phases. Its [compact output](../logs/stream-32/pilot-gaussian.audit.json) records the evidence below.

| Receipt quantities | Source or selector |
| --- | --- |
| Payload row counts and pilot labels | Five CSVs in `results/pca_info_online/pilot-gaussian/`. In `aggregates.csv`, `record_kind=DESCRIPTIVE_CONTRAST` selects the 520 pilot contrasts. `status=DESCRIPTIVE_V_RMST` selects the eight diagnostic groups. |
| Null status counts and four failures | `trials_summary.csv`, `role=HOLD_NULL`, keyed by `calibration_id`. The four failed calibration IDs are in the receipt. `issues.csv` records issue rows. The auditor verifies the first-hit recount, intervals and family roles against HOLD and CAL. |
| Primary alarm and discordance counts, HOLD forecast | The HOLD_NULL partition for FITTED_LW_GAUSSIAN N239, fit 0, RESIDUAL. Use the three PRIMARY calibration IDs in the receipt and the same path indices. Recount paired indicators from the verified partition, then apply `plan_holdout` at the proposed full bounds. |
| Four HEAD geometries and prefix bound | The SETUP `applications.RESIDUAL.head` metadata holds the 16 profiles per setup. The primary HEAD ALT partition, its PREFIX calibration and the frozen bootstrap key supply the descriptive bound. |
| CPU, time, memory and disk | `telemetry.json`, staging `resources.json`, and `logs/stream-32/pilot-gaussian-attempt-1.*` and `pilot-gaussian.disk.*`. The receipt separates observed values from §17 scan-rate forecasts. |
| Calibration and resource projections | The audit script applies predictive rank/Beta variance to the three proposed CAL counts and uses the measured pilot CPU and allocated bytes per §17 nominal scan. The memory estimates are array components derived from the projected cohort sizes. |

## Stream 32 Full Gaussian

The [Full receipt](../prompts/RECEIPT-stream-32-full-gaussian-20261120.md) and [independent audit](../prompts/AUDIT-stream-32-full-gaussian-20261122.md) cover the four Gaussian setups with fit 0. The [manifest](../results/pca_info_online/full-gaussian/manifest.json) and [FINAL](../logs/stream-32/full-gaussian-staging/staging/8a4af3ecd7864f16/phases/FINAL.json) bind the five published CSVs and 104 staged partitions to realization `d574db30705b7257567131dd5fdf3c26c4308b4de32f7a5382b34b853457646a`. The producer is [pca_info_online.py](../experiments/pca_info_online.py). The sealed [independent auditor](../logs/stream-32/audit-full-gaussian.py) supplied the [pre-ALT](../logs/stream-32/full-gaussian-audit-pre-alt.json) and [ALT](../logs/stream-32/full-gaussian-audit-alt.json) reports in that order.

| Full Gaussian quantities | Source or selector |
| --- | --- |
| CAL ranks, thresholds, maxima hashes and sizes | `calibration.csv`, keyed by `calibration_id`, and the verified CAL NPZs. The three primary RESIDUAL `P_CONF` cells use 10,000 paths and the other 176 cells use 2,000. |
| Realized HOLD size and cap status | `NULL_PLAN.json` and its bool alarm NPZ. The pre-ALT report reproduces `plan_id` and `n_hold`; `issues.csv` retains `PLAN_CAPPED_EXPECT_INCONCLUSIVE`. |
| HOLD null counts, bounds and qualifications | `trials_summary.csv`, `role=HOLD_NULL`. Use each cell's own `n` and `k` with its ordered partition keys and SHA. `issues.csv` contains the 106 inconclusive cells. |
| Descriptive pairing, nominal contrasts and selection data | `aggregates.csv`, `record_kind=DESCRIPTIVE_CONTRAST`, carries `candidate_n_hold`, `reference_n_hold`, `n_hold`, `hold_pairing` and `hold_phase_digest` in `inference_json`. `selections.csv` binds each row to `alt_payload_sha256`. Eight `DESCRIPTIVE_V_RMST` rows bind both CSV input hashes. |
| H1–H3 and HEAD | `aggregates.csv`, `record_kind=CONFIRMATORY`, keyed by `hypothesis`. The `bootstrap_key`, HOLD/ALT digests and individual calibration IDs bind the paired FPR and RMST results. The independent ALT report recalculates bootstrap bounds, the HEAD geometry and prefix controls, and the final statuses. |
| CPU, wall and aggregate memory | `logs/stream-32/full-gaussian-supervisor/ledger.json` and its ten invocation receipts. Sum `cpu_scope_seconds` for measured CPU and use `cpu_charged_seconds` for the budget. Wall and memory come from `elapsed_to_stop_seconds` and `receipt.memory_peak`. |

## Stream 32 Student-t7 pilot

The [pilot receipt](../prompts/RECEIPT-stream-32-t7-pilot-20261124.md) covers `PILOT_ONLY` realization `d46eeb91029a69fc29574a322924cd202c3edf71541de8f34876cab7b7d914e2` for design `2ac79300374b99ba1842c2d501c4a1d03ce890c623018ab9cc0f7a9cc20e1ddf`. The [manifest](../results/pca_info_online/t7-pilot/manifest.json) binds the five CSV hashes and 40 staged partitions from [pca_info_online.py](../experiments/pca_info_online.py). [FINAL](../logs/stream-32/t7/pilot/2ac79300374b99ba/run/staging/2ac79300374b99ba/phases/FINAL.json) binds the manifest hash. The [independent auditor](../tools/ops/audit_stream32_t7.py) supplied the sealed [pre-ALT report](../logs/stream-32/t7/pilot/2ac79300374b99ba/audit-pre-alt.json) and then the [ALT report](../logs/stream-32/t7/pilot/2ac79300374b99ba/audit-alt.json).

| Pilot evidence | Source or selector |
| --- | --- |
| CAL rank, threshold and maxima | [calibration.csv](../results/pca_info_online/t7-pilot/calibration.csv), keyed by `calibration_id`. Use `h`, `r`, `n_cal`, `alarms` and `maxima_sha256`. The pre-ALT report binds the CAL NPZs and reconstructs all 87 thresholds. |
| HOLD counts, Clopper–Pearson bounds and statuses | [trials_summary.csv](../results/pca_info_online/t7-pilot/trials_summary.csv), `role=HOLD_NULL`. Group by `setup_id`, `application` and `null_status`. Use `n`, `k`, `null_lo`, `null_hi` and the staged HOLD first-hit vectors. The pre-ALT replay maps each setup ID to N and the application. |
| Inconclusive and failed cells | [issues.csv](../results/pca_info_online/t7-pilot/issues.csv), `phase=HOLD`, joined to HOLD by `calibration_id`. The failed ID is `251e4bb7d7d40c8b`. |
| ALT outcomes | [trials_summary.csv](../results/pca_info_online/t7-pilot/trials_summary.csv), `role=ALT`. Key by setup, application, family and calibration ID. Read `rmst_h`, `k`, `n_censored` and `median_detected_h`. The ALT report recounts these from the linked partition first hits. |
| Proxy information and HEAD geometry | [selections.csv](../results/pca_info_online/t7-pilot/selections.csv) binds `ORACLE_DIAGONAL_GAUSSIAN_PROXY` diagnostics to `alt_payload_sha256`. Staged [SETUP](../logs/stream-32/t7/pilot/2ac79300374b99ba/run/staging/2ac79300374b99ba/phases/SETUP.json) and its partition metadata record the `GAUSSIAN_PROXY` basis. The pre-ALT report's `head` object carries the 16 sign profiles per setup. |
| Paired contrasts and diagnostics | [aggregates.csv](../results/pca_info_online/t7-pilot/aggregates.csv), `record_kind=DESCRIPTIVE_CONTRAST` and `status=PILOT_ONLY`, carries the candidate and reference calibration IDs and null statuses in `inference_json`. The ALT report's `not_claimable` array marks every affected contrast `NULL_FAILED — NOT_CLAIMABLE`. The four `DESCRIPTIVE_V_RMST` rows bind the selections and trials SHA-256 values. |
| CPU, wall, cgroup peak and disk | [Ledger](../logs/stream-32/t7/pilot/2ac79300374b99ba/supervisor/ledger.json), [invocation receipt](../logs/stream-32/t7/pilot/2ac79300374b99ba/supervisor/1e440a92db4841259b024cba7cb36d49.receipt.json), [sample](../logs/stream-32/t7/pilot/2ac79300374b99ba/supervisor/1e440a92db4841259b024cba7cb36d49.sample.json) and [producer telemetry](../results/pca_info_online/t7-pilot/telemetry.json). The pilot receipt records allocated disk from `du -B1 -s` on the retained staging, publication and supervisor directories and gives the scan-count and phase-timestamp forecast for Full. |

## Stream 32 Student-t7 Full

The [Full receipt](../prompts/RECEIPT-stream-32-t7-full-20261124.md) and [analysis](../prompts/AUDIT-stream-32-t7-full-20261124.md) cover `DESCRIPTIVE_NOMINAL` realization `bc986fbd5d508a4d2acecb9c536a83c724690c6b93393be6e047d3720a0d1e35`, design `03abb171a86076e1eaab777cc5d789d7e556646b09eb3c26c9cfa8f5094b1f96`. The [manifest](../results/pca_info_online/t7-full/manifest.json) and [FINAL](../logs/stream-32/t7/full/03abb171a86076e1/run/staging/03abb171a86076e1/phases/FINAL.json) bind five FAIR CSVs and 40 partitions from [pca_info_online.py](../experiments/pca_info_online.py). The [auditor](../tools/ops/audit_stream32_t7.py) produced the sealed [pre-ALT report](../logs/stream-32/t7/full/03abb171a86076e1/audit-pre-alt.json) and the [ALT report](../logs/stream-32/t7/full/03abb171a86076e1/audit-alt.json). The receipt records both report hashes. The reports, staging and receipts under `logs/` are retained locally.

| Full T7 quantities | Source or selector |
| --- | --- |
| CAL rank, GE thresholds and predictive bound | [calibration.csv](../results/pca_info_online/t7-full/calibration.csv), keyed by `calibration_id`. `n_cal`, `r`, `alarms`, `h` and `maxima_sha256` bind each threshold and its 2,000-path cohort. Compute the marginal rank bound as `(r+1)/(n_cal+1)`. The pre-ALT report reconstructs all 87 thresholds. |
| Achieved FPR and null uncertainty | [trials_summary.csv](../results/pca_info_online/t7-full/trials_summary.csv) with `role=HOLD_NULL`. Group by `setup_id`, `application` and `null_status` and read `k`, `n`, `null_lo`, `null_hi`. Join [issues.csv](../results/pca_info_online/t7-full/issues.csv), `phase=HOLD`, by `calibration_id` for the 59 inconclusive and zero failed cells. Pre-ALT `replay` maps each calibration to N. The [NULL_PLAN record](../logs/stream-32/t7/full/03abb171a86076e1/run/staging/03abb171a86076e1/phases/NULL_PLAN.json) is `NOT_APPLICABLE`. |
| ALT outcomes and ranges | [trials_summary.csv](../results/pca_info_online/t7-full/trials_summary.csv), `role=ALT`, keyed by setup, application, family and calibration. Group `rmst_h` and `alarm_rate` for the ranges. Use `k`, `n_censored` and `median_detected_h` for the complete detection and censoring data. `partition_key` and `partition_sha256` identify the verified first-hit arrays. |
| Paired RMST and FPR contrasts | [aggregates.csv](../results/pca_info_online/t7-full/aggregates.csv), `record_kind=DESCRIPTIVE_CONTRAST`, `status=DESCRIPTIVE_NOMINAL`. Group by setup and family and classify `inference_json.rmst_ci` relative to zero. Select the INFO–PREFIX comparison by the candidate and reference policy labels `ONLINE_INFO_MIX_W128` and `ONLINE_PREFIX_MIX_W128`. `fpr_b`, `fpr_c`, `fpr_delta` and `fpr_ci` trace the deployable FPR contrasts. `ORACLE_SEPARATE` carries individual oracle and reference FPRs. |
| Null qualification of contrasts | Join `inference_json.candidate_calibration_id` and `reference_calibration_id` to the two HOLD rows, including the family of any oracle. The ALT report's `not_claimable` array marks any implicated contrast `NULL_FAILED — NOT_CLAIMABLE` and is empty for Full T7. |
| Proxy geometry and information–RMST diagnostics | [SETUP](../logs/stream-32/t7/full/03abb171a86076e1/run/staging/03abb171a86076e1/phases/SETUP.json) partition metadata labels the information `GAUSSIAN_PROXY`. Pre-ALT `head` contains 16 sign profiles per RESIDUAL setup. [selections.csv](../results/pca_info_online/t7-full/selections.csv) records `ORACLE_DIAGONAL_GAUSSIAN_PROXY`, `ANALYTIC_PROXY`, `V_bar` and `V_joint_bar`, bound by `alt_payload_sha256`. The four `DESCRIPTIVE_V_RMST` rows in `aggregates.csv` contain the Spearman coefficients and both CSV hashes. |
| CPU, wall, memory and disk | [Ledger](../logs/stream-32/t7/full/03abb171a86076e1/supervisor/ledger.json) and its five token receipts and cgroup samples. Sum measured CPU, charged CPU and `elapsed_to_stop_seconds` separately. Take the maximum sampled cgroup `memory_peak`. [Telemetry](../results/pca_info_online/t7-full/telemetry.json) gives application CPU and final-invocation wall. The analysis reports retained allocation from `du -B1`, with independent audit timings from `/usr/bin/time`. |

## Stream 32 allocated Student-t7 P1+P4 Full

The [producer](../experiments/pca_info_online.py) writes the dedicated [Full publication](../results/pca_info_online/t7-p1-p4-full/manifest.json), design `f80be9468647530d3875c2cf0cd76db4f8db6c7f500906d9ec7c0520fae44c8e`, realization `67209899bffeed67b55fcf2f799ab9cc77d38f3fb623c79b27b0803d5d403265` and manifest SHA-256 `22919e2be3d157b09f749dc56e20e10a797468d2ad94d9b6c125fecbfc907ee8`. The independent [auditor](../tools/ops/audit_stream32_t7_p1_p4.py), SHA-256 `ecd8da9530e27be7b0ee6875196aeafb1f0d1dd0edb56c1e99839d531c4a0373`, produced the separate [pre-ALT seal](../logs/stream-32-t7-p1-p4/a2/3c-full-audit.pre-alt.json) and [ALT report](../logs/stream-32-t7-p1-p4/a2/3c-full-audit.alt.json). Their SHA-256 hashes are `043057c352052fc3a71e52d89611e3fb0e4482be9ff8847d276b000187a79e6f` and `1e74ec10e92bc0038bfbeb07802a42ca63143c61e9676ccbec6a391117220cc9`. [Scientific report](../prompts/AUDIT-stream-32-t7-p1-p4-full-20261129.md) · [Full receipt, all CSV hashes and acceptance matrix](../prompts/RECEIPT-stream-32-t7-p1-p4-full-20261129.md)

| Quantity or identity | Producer, source and selection |
| --- | --- |
| Authority, allocation and seeds | [Runtime receipt](../prompts/RECEIPT-stream-32-t7-p1-p4-runtime-3A-20261128.md), [FULL_GO and Pilot waiver](../prompts/GO-stream-32-t7-p1-p4-full-20261128.md), [machine decision](../prompts/GO-stream-32-t7-p1-p4-full-20261128.json), [intent](../prompts/INTENT-stream-32-t7-p1-p4-full-20261128.json) and [RESUME_GO](../prompts/RESUME_GO-stream-32-t7-p1-p4-full-b97e7514-20261129.json). The [raw YAML](../configs/pca_info_online_t7_p1_p4_full.yaml) retains `authorization: null`. The [descriptor](../logs/stream-32-t7-p1-p4/a2/r12-describe-full.json) freezes Convention B, seed 323201 and seed plan `a358077a5cb8637e28670db4bfaf66d6540126d53c1a93df70507adad1a0da83`. The [31-entry freeze](../logs/stream-32-t7-p1-p4/a2/r12-frozen-qualification.sha256) has SHA-256 `117f1ac1ca5865b00e4fedf09bb27ae75a8aba1e16ab5313a6db745761126da8`. |
| Prior diagnostics and calibrated cells | [dev_summary.csv](../results/pca_info_online/t7-p1-p4-full/dev_summary.csv), `candidate_kind=S2_MULTIPLIER`, gives multiplier, J, per-family outcome, thresholds and DEV keys. Join the six calibrated cells by `policy_id,calibration_id` using the prior and policy labels in [selection_dynamics.csv](../results/pca_info_online/t7-p1-p4-full/selection_dynamics.csv). [calibration.csv](../results/pca_info_online/t7-p1-p4-full/calibration.csv) records `n_cal,h,r,alarms,maxima_sha256`. |
| HOLD allocation and status | [null_plan_summary.csv](../results/pca_info_online/t7-p1-p4-full/null_plan_summary.csv) gives input, component and frozen sizing records. [issues.csv](../results/pca_info_online/t7-p1-p4-full/issues.csv) preserves `PLAN_CAPPED_EXPECT_INCONCLUSIVE`. [trials_summary.csv](../results/pca_info_online/t7-p1-p4-full/trials_summary.csv), `role=HOLD_NULL`, gives realized `k,n,alarm_rate,null_lo,null_hi,null_status` and phase-bound data lineage for each calibration. |
| RMST, detection and censoring | Same trials file with `role=ALT`, setup `58c34e887d2af9de`, `application=RESIDUAL`, family and calibration. Use `rmst_h,alarm_rate,k,n_censored,n`. The report computes relative differences as 100 × (candidate/reference − 1). |
| Paired priors and policies, F2 decision and HEAD | [aggregates.csv](../results/pca_info_online/t7-p1-p4-full/aggregates.csv), `record_kind=DESCRIPTIVE_CONTRAST`. Read `inference_json` candidate/reference labels and priors, RMST point and interval, bootstrap key, FPR discordances and `tango_intervals`. F2 decision selects family `F2_STRUCTURED_RESIDUAL`, both priors `S2_DEV`, INFO candidate and FULL_K reference. HEAD uses each same-prior INFO-minus-PREFIX row's `head.geometry_summary,head.d_ni,head.bounds`. The pre-ALT `head` object records the 16 individual sign profiles. |
| Selection and Gaussian proxies | In [selection_dynamics.csv](../results/pca_info_online/t7-p1-p4-full/selection_dynamics.csv) select `phase, family, prior, policy_label`. Read `axis_frequencies,d_counts,mean_dimension,switch_rate,jaccard_mean` and their denominators. [selections.csv](../results/pca_info_online/t7-p1-p4-full/selections.csv) carries `ORACLE_DIAGONAL_GAUSSIAN_PROXY` and `ANALYTIC_PROXY`. The `DESCRIPTIVE_V_RMST` row in aggregates binds the optional information–RMST diagnostic to the selections and trials CSV hashes. |
| Historical comparison | [Gaussian trials](../results/pca_info_online/full-gaussian/trials_summary.csv) and [aggregates](../results/pca_info_online/full-gaussian/aggregates.csv) at setup `56cf383b01e70dee`. [Historical T7 trials](../results/pca_info_online/t7-full/trials_summary.csv) and [aggregates](../results/pca_info_online/t7-full/aggregates.csv) at setup `2c0071747a35050c`. Follow the COMMON policy IDs and historical calibration IDs in the scientific report. Gaussian F2 DEV uses calibrations `254dd8f4b989b41d` and `bb847f8dc7f3cf97`. |
| Execution and durable state | [Ledger](../logs/stream-32-t7-p1-p4/runs/full/invocations/ledger.json), [first sealed receipt](../logs/stream-32-t7-p1-p4/runs/full/invocations/receipts/b97e7514ad734fdbb52ebb663cbd7d84.json), [second sealed receipt](../logs/stream-32-t7-p1-p4/runs/full/invocations/receipts/6eefd57d08c740c19441fa081344ec9d.json), [STOPPED prefix](../logs/stream-32-t7-p1-p4/a2/3c-full-b97e7514ad734fdbb52ebb663cbd7d84.prefix.json), [reentry verification](../logs/stream-32-t7-p1-p4/a2/3c-full-reentry-verification.json), [FINAL](../logs/stream-32-t7-p1-p4/runs/full/staging/f80be9468647530d/phases/FINAL.json) and [telemetry](../results/pca_info_online/t7-p1-p4-full/telemetry.json). The retained [verification transcript](../logs/stream-32-t7-p1-p4/a2/3c-full-delivery-verification.log) records the publication and protected archive checks. |

## Stream 32-D6 reduced descriptive campaign

The D6 producer writes the eight FAIR tables. The independent auditor binds the tables to the signed PRE_ALT seal and to the realization. Each row carries `design_id` and `realization_id`. The manifest records raw SHA-256, byte count, row count and ordered columns. `FINAL.json` binds the manifest, realization and tables. [Producer](../experiments/pca_info_online_d6.py) · [Auditor](../tools/ops/audit_stream32_d6.py) · [Manifest](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/manifest.json) · [FINAL](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/FINAL.json)

| Quantity | Source and selection |
| --- | --- |
| Calendar, seeds and fitted scope | The YAML fixes the seven role windows, seed plan and profile. The audit gives inclusive dates, eligible starts and cohort sizes. [Configuration](../configs/pca_info_online_d6_draft.yaml) · [Audit](../prompts/AUDIT-stream-32-d6-20261202.md#2-fond-empirique-calendrier-et-transport) |
| DEV multiplier, aliases and CAL rank | Read `multiplier,j_dev,chosen,alias` in DEV. Select global CAL rows and use `cell_id,alias_of,calibration_id,h,r,exceedances` to follow thresholds across periods. [DEV summary](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/dev_summary.csv) · [Calibration](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/calibration.csv) |
| HOLD and ALT_NULL FPR | Select aggregate and start-quartile rows by `null_role,scope,stratum`; read `n,k,fpr,cp_lower,cp_upper,status`. In the paired table, `b,c,delta,tango_lo_0_05,tango_hi_0_05,tost_90` identify the paired nominal reading. Use `parity_0_05_3` for the historical convention. [Null checks](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/null_checks.csv) · [Paired nulls](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/null_pairs.csv) |
| RMST, censoring and F2 interaction | Select `family,prior,policy`; read `rmst,rmst_lo,rmst_hi,hits_at_horizon,censored`. In contrasts, use the two F2 INFO−FULL_K comparisons and the interaction row with `structural_zero,fpr_reading,fpr_reason`. Read cumulative detection by `day`. [ALT metrics](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/alt_metrics.csv) · [ALT contrasts](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/alt_contrasts.csv) · [Detection curves](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/detection_curves.csv) |
| HEAD, REF/FIT geometry and background | Follow `geometry_status,prefix_upper,prefix_status` on HEAD contrast rows. Diagnostics identify the block, family, policy, rank and lag in `role,family,policy,metric,axis_a,axis_b,lag,index` and give values and denominators. [ALT contrasts](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/alt_contrasts.csv) · [Diagnostics](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/diagnostics.csv) |
| Execution and signed reception | The audit records phase and table hashes, the terminal receipt and ledger evidence. The signed reception binds the audit, brief and frozen publication. The runtime receipts, journal and partition payloads are local. [Audit 3C](../prompts/AUDIT-stream-32-d6-20261202.md) · [Weekly brief](../POINT-HEBDO-D6-20261202.md) · [Signed decisions](../prompts/GO-stream-32-d6-closeout-20261202.md) |

## Stream 32-native VI2 observational pre-2020

The production controller seals the source, fits, references and online replay before publishing the local inventory. The signed reception binds the audit, brief, journal, inventory and benchmark. The table names below identify entries in the sealed local publication. The detailed exports and states remain private. [Controller](../tools/ops/run_stream32_native_production.py) · [Stage implementations](../tools/ops/stream32_native_production_ops.py) · [Exact values and hashes](../prompts/AUDIT-stream-32-native-pre2020.md) · [Signed reception](../prompts/RECEPTION-stream-32-native-20261206.md)

| Quantity | Source and selection |
| --- | --- |
| Calendar and exposure | `calendar.csv` by `role,index_abs`, and `epoch_results.csv` by `reading,policy,start`. Use `stop-start` to distinguish full epochs from remainders. |
| CAL rank and bridge thresholds | `reference_thresholds.csv` by `reading,policy` gives n, r, b, h, ties and exceedances for A1 and B. `monitor.json` contains the pinned historical D6 calibration thresholds for A0. |
| First alarms, maxima and selection | `epoch_results.csv`, `window_metrics.csv` and `daily_monitor.csv` distinguish operational first hits from cold-window statistics and shadow days. Join the bridge readings by role, policy and epoch or window interval to verify shared `score_id`. `selection_summary.csv` holds axis-level days and switches. |
| Reference tests, timestamps and status | `reference_tests.csv` gives statistic, critical value and reached status by catalogue, test and step. `reference_changepoints.csv` gives the two L1 onsets. `reference_catalog_status.csv` and `benchmark_completeness.json` distinguish available zero events from unavailable metrics. |
| Associations and quiet windows | `reference_detection_lags.csv`, `reference_contrasts.csv` and `reference_unmatched_alarms.csv` trace the L1 first hit and pretrigger. `reference_alarm_fractions.csv` gives the quiet counts by catalogue, role, reading, policy and variant. |
| Publication and qualification | The signed audit records 16 terminal PASS entries, 41 files and the 26 files bound by FINAL. It also distinguishes B-12's 26 + 201 synthetic checks from the historical tests deferred to `main`. |
| Two-stage closeout qualification | The signed amendment extends the bounded run to 26 + 225 cases, including all 201 B-12 group 2 node IDs and 24 native cases. The closeout wrap-up records the test log and extended node ID manifest hashes. Full validation on `main` remains `PENDING_POST_FAST_FORWARD`. [Wrap-up](../prompts/wrapups/wrapup-32-native.md) |

## Gaussian JEPA pilot (J04)

The J04 reception records the synthetic design, independent phase checks and scientific disposition. The export manifest SHA-256 is `8f2e76ce10039134f94644992005f46414223bdc98931a5d14f6655e2e817cb6`. The local J03 job receipt SHA-256 is `548765653bf0771ede5960de39d6b9c6a23fed6b4bbc334795229b4d1855569e`. [Producer](../experiments/jepa_gaussian.py) · [J04 reception](audits/jepa_gaussian_j04_reception.md) · [Export manifest](../results/jepa_gaussian/9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba/EXPORT/manifest.json)

| Quantity | Source |
| --- | --- |
| TRAIN and READOUT | `training_metrics.csv` and `representation_diagnostics.csv` in the sealed export contain the epoch selection, controls, rank and scale diagnostics. |
| CAL and HOLD | `calibration.csv`, `null_checks.csv` and `null_pairs.csv` trace the frozen thresholds, false-alarm fractions, intervals and paired discordances. |
| ALT | `alt_metrics.csv`, `alt_contrasts.csv` and `detection_curves.csv` trace detections, censoring, RMST and paired contrasts by family. With HOLD at `NULL_INCONCLUSIVE`, the ALT reading is descriptive and conditional on the single fit. |

## JEPA information and transfer

The exploratory L0–L5 report links each risk, exposure, loss and retention result to its aggregate table. Its producer table records the generating script and exact run revision. [Campaign report](../results/jepa_info_transfer_13h/REPORT.md#campaign-disposition)

## Robust signed monitoring and predictive objectives

The exploratory R0–R5 report identifies the clocks, evaluation roles, source pins, producers and aggregate tables for each completed comparison. [Campaign report](../results/jepa_robust_jepa_8h/REPORT.md)

## L4 parity transfer closure and physical nuisance

| Quantity | Producer and aggregate reading |
| --- | --- |
| T2A auxiliary and target transfer | `DIAGNOSTIC` rows give independent edge gains and plane errors. `POLICY` and `CONTRAST` give attained risks and paired first-hit results by world, PRETRAIN prefix, target budget and readout. [Producer](../experiments/conditional_l4_transfer_t2a.py) · [Six cell aggregates](../results/jepa_transfer_closure_l4_20261225T010550Z/REPORT.md#t2-transfer-controls) |
| T2B objective and readout intervention | Join each `DIAGNOSTIC` forecast with `POLICY` and `CONTRAST` by world, initialization, objective, start and probe input. [Producer](../experiments/conditional_l4_transfer_t2b.py) · [Five cell aggregates](../results/jepa_transfer_closure_l4_20261225T010550Z/REPORT.md#t2b-matched-neural-bottleneck) |
| G3 scale nuisance and state diagnostic | `RISK` gives HOLD by stratum, `ALT` gives recall and capped loss, and `PAIRED` gives base-level contrasts aggregated over signs. The Student-t7 file reports Gaussian reference KL. [Producer](../experiments/conditional_l4_predictive_g3.py) · [Gaussian aggregate](../results/jepa_transfer_closure_l4_20261225T010550Z/G3_RANDOM_PHYSICAL_NUISANCE.csv) · [GARCH-t7 aggregate](../results/jepa_transfer_closure_l4_20261225T010550Z/G3_RANDOM_PHYSICAL_NUISANCE_GARCH_T7.csv) |

## L4 masked-feature representation screen

| Quantity | Producer and aggregate reading |
| --- | --- |
| Paired MTAB representation diagnostics | E0 reports fit status, matched update budget, selected epoch and PRE_DEV and NORM embedding rank by arm. Objective losses are scale-specific. [Producer](../experiments/masked_night_run.py) · [Linear aggregate](../results/masked_night_l4_20261225T023500Z/E0_LINEAR.csv) · [Nonlinear aggregate](../results/masked_night_l4_20261225T023500Z/E0_NONLINEAR.csv) |
| Paired MTAB sequential operating points | R0 `ARM` rows contain strict CAL boundaries, HOLD false alarms, useful ALT recall and capped loss. `CONTRAST` rows pair ALT capped loss against controls at the same nominal level. Compare attained HOLD risks alongside each contrast. [Producer](../experiments/masked_night_monitor_run.py) · [Linear aggregate](../results/masked_night_l4_20261225T023500Z/R0_LINEAR.csv) · [Nonlinear aggregate](../results/masked_night_l4_20261225T023500Z/R0_NONLINEAR.csv) |
| Paired MTAB conditional-drift operating points | Y2 `HEAD` rows report supervised fit diagnostics. `ARM` and `CONTRAST` rows report separate `FIXED_SHARED` and `JOINT` designs, CAL boundaries, HOLD alarms and ALT endpoints. `NO_HEAD` identifies the X-only and privileged oracle measurements. [Producer](../experiments/masked_night_conditional_screen.py) · [Linear aggregate](../results/masked_night_l4_20261225T023500Z/Y2_LINEAR.csv) · [Nonlinear aggregate](../results/masked_night_l4_20261225T023500Z/Y2_NONLINEAR.csv) |
| Matched private target and shared nuisance | S0 `ARM` and `CONTRAST` rows label the observed, source, factor and endpoint KL spaces. The private target has useful recall and capped loss. The shared nuisance has task-irrelevant flags. Both retain attained CLEAN HOLD risk. [Producer](../experiments/masked_night_counterexamples.py) · [Aggregate](../results/masked_night_l4_20261225T023500Z/S0_LINEAR.csv) |
| Attained-risk and detection figures | V0 `source_sha256`, `source_line` and `row_key` identify each plotted point in its R0 or Y2 producer table. The metadata records the display settings, omitted arms and output hashes. [Producer](../experiments/masked_night_figures.py) · [Points](../figures/masked_night_l4_20261225T023500Z/points.csv) · [Metadata](../figures/masked_night_l4_20261225T023500Z/metadata.json) |
| Offline local-score diagnostic | I0 `CONTROL`, `ARM` and `CONTRAST` rows share independent DIAG bases and fold assignments within each cell. `normalized` divides the signed explained-score proxy by full analytic Fisher information. `delta` compares each JEPA proxy with its paired reference. [Producer](../experiments/masked_night_information.py) · [Linear aggregate](../results/masked_night_l4_20261225T023500Z/I0_LINEAR.csv) · [Nonlinear aggregate](../results/masked_night_l4_20261225T023500Z/I0_NONLINEAR.csv) |
| Matched mask geometry | `A1_HELDOUT` `ARM` and `CONTRAST` rows screen whole-group, random-column and mask-free encoders on shared R0 cohorts; `A1_PREDEV` rows hold the PRE_DEV diagnostics. [Report](../results/masked_night_l4_resume_20261225T181147Z/A1.md) · [Producer](../experiments/masked_night_mask_ablation.py) |
| Identity-biased predictor | `A2_HELDOUT` `ARM` and `CONTRAST` rows screen both predictors and the controls on shared R0 cohorts; `A2_PREDEV` rows hold selected and last-epoch diagnostics. [Report](../results/masked_night_l4_resume_20261225T181147Z/A2.md) · [Producer](../experiments/masked_night_predictor_ablation.py) |
| Epoch-40 against selected checkpoints | `CK1_HELDOUT` `ARM` and `CONTRAST` rows screen selected and epoch-40 encoders and the controls on shared R0 cohorts; `CK1_PREDEV` rows hold their PRE_DEV diagnostics. [Report](../results/masked_night_l4_resume_20261225T181147Z/CK1.md) · [Producer](../experiments/masked_night_checkpoint_ablation.py) |
| Continuation evidence matrix | Operating points quoted from `CK1_HELDOUT` `ARM` rows; claims cite the A1, A2, CK1 and common-dimension reports. Nothing refitted. [Report](../results/masked_night_l4_resume_20261225T181147Z/REPORT.md) |
| Common-dimension readout | Values quoted from published R0 `ARM`/`CONTRAST` rows and I0 `normalized`; nothing refitted. [Report](../results/masked_night_l4_resume_20261225T181147Z/COMMON_DIMENSION.md) |
| Local-score information of the CK1 encoders | `CK2` `CONTROL` and `ARM` rows give `normalized` per encoder and checkpoint, `CONTRAST` rows `delta_normalized`; DIAG rows, labels and folds are those of I0. [Report](../results/masked_night_l4_resume_20261226T002337Z/CK2.md) · [Producer](../experiments/masked_night_checkpoint_information.py) · [Linear aggregate](../results/masked_night_l4_resume_20261226T002337Z/CK2_LINEAR.csv) · [Nonlinear aggregate](../results/masked_night_l4_resume_20261226T002337Z/CK2_NONLINEAR.csv) |
| Readout intervention on the frozen encoders | `A3` `ARM` and `CONTRAST` rows give the local-score share per encoder and readout; `A3_HELDOUT` `ARM` and `CONTRAST` rows screen both readouts on the CK1 R0 cohorts. [Report](../results/masked_night_l4_resume_20261226T002337Z/A3.md) · [Producer](../experiments/masked_night_readout_ablation.py) · [Linear information](../results/masked_night_l4_resume_20261226T002337Z/A3_LINEAR.csv) · [Linear screen](../results/masked_night_l4_resume_20261226T002337Z/A3_HELDOUT_LINEAR.csv) · [Nonlinear information](../results/masked_night_l4_resume_20261226T002337Z/A3_NONLINEAR.csv) · [Nonlinear screen](../results/masked_night_l4_resume_20261226T002337Z/A3_HELDOUT_NONLINEAR.csv) |
| Held-out smooth task transfer | `T0` `ARM` rows give `excess_log_loss` per task and, at `task` `AVERAGE`, over the six tasks; `CONTRAST` rows give `delta` and `delta_se`. Per-task win counts compare `log_loss` of `ARM` rows task by task. [Report](../results/masked_night_l4_resume_20261226T002337Z/T0.md) · [Producer](../experiments/masked_night_task_transfer.py) · [Linear aggregate](../results/masked_night_l4_resume_20261226T002337Z/T0_LINEAR.csv) · [Nonlinear aggregate](../results/masked_night_l4_resume_20261226T002337Z/T0_NONLINEAR.csv) |
| Detection with absent columns | `S1` `ARM` rows give `n_useful`, `mean_loss` and the `HOLD` `n_alarm` per arm, with `absent_columns` naming the pattern or `NO_ABSENCE`; `CONTRAST` `LOSS` rows give `delta`, `lo95` and `hi95`. [Report](../results/masked_night_l4_resume_20261226T002337Z/S1.md) · [Producer](../experiments/masked_night_missing_stress.py) · [Linear aggregate](../results/masked_night_l4_resume_20261226T002337Z/S1_LINEAR.csv) · [Nonlinear aggregate](../results/masked_night_l4_resume_20261226T002337Z/S1_NONLINEAR.csv) |
| Predictor-token views | `A3B` `ARM` rows give `normalized` per arm and view; `A3B_HELDOUT` `ARM` rows give `n_useful`, `mean_loss` and the `HOLD` `n_alarm`, and its `CONTRAST` `LOSS` rows give `delta`, `lo95` and `hi95`. [Report](../results/masked_night_l4_resume_20261226T002337Z/A3B.md) · [Producer](../experiments/masked_night_predictor_view.py) · [Linear information](../results/masked_night_l4_resume_20261226T002337Z/A3B_LINEAR.csv) · [Linear screen](../results/masked_night_l4_resume_20261226T002337Z/A3B_HELDOUT_LINEAR.csv) · [Nonlinear information](../results/masked_night_l4_resume_20261226T002337Z/A3B_NONLINEAR.csv) · [Nonlinear screen](../results/masked_night_l4_resume_20261226T002337Z/A3B_HELDOUT_NONLINEAR.csv) |
| Continuation matrix update | Claims cite CK1, CK2, A3, T0, S1 and A3B; nothing refitted. [Report](../results/masked_night_l4_resume_20261226T002337Z/REPORT.md) |

The [masked-feature evidence matrix](../results/masked_night_l4_20261225T023500Z/REPORT.md) links the main comparisons, access assumptions and negative results to these aggregates and the published parity closure.

### L4 prospective L03 pilot

The [paired pilot report](../results/dec26_l4_pilot/REPORT.md) traces its summary to the two 823-row CSVs, the [frozen protocol](../experiments/dec26_l4_l01.py) and the [runner](../experiments/dec26_l4_l03.py). The `FIT` rows give the checkpoint, update budget and representation dimension. The `ARM` rows give the realized HOLD and first-hit ALT outcomes. The `CONTRAST` rows pair arms on each shared cohort and retain the attained risks used in the report.

### L4 L04 readout factorial

The [factorial report](../results/dec26_l4_factorial/REPORT.md) traces the same-encoder and same-readout contrasts to both 2,051-row CSVs and the [runner's factorial mode](../experiments/dec26_l4_l03.py). The two sides of each `CONTRAST` row retain their state and normalization digests, roles, first-hit difference and attained HOLD risks.

### L4 L05 primary risk synthesis

The [L05 report](../results/dec26_l4_core/REPORT.md) draws from the [unit operating points](../results/dec26_l4_core/points.csv), [paired contrasts](../results/dec26_l4_core/contrasts.csv) and [equal-world synthesis](../results/dec26_l4_core/synthesis.csv). The [manifest](../results/dec26_l4_core/metadata.json) identifies the twelve inputs and their hashes. The [producer](../experiments/dec26_l4_l05.py) writes both figure sets directly from the operating points.

### L4 L06 conditional-drift pilot

The [L06 report](../results/dec26_l4_conditional/REPORT.md) traces the oracle and X-only controls and the fitted residual arms to the [linear](../results/dec26_l4_conditional/W101_I0_LINEAR.csv) and [nonlinear](../results/dec26_l4_conditional/W101_I0_NONLINEAR.csv) aggregates. The [producer](../experiments/dec26_l4_l06.py) records frozen encoder and readout digests in `FIT` rows, matched label counts in `HEAD` rows, and attained HOLD risk and first-hit ALT outcomes in `ARM` and paired `CONTRAST` rows.

### L4 L07 private-endpoint pilot

The [L07 report](../results/dec26_l4_private_endpoint/REPORT.md) traces private-target detection and task-irrelevant shared nuisance flags to the [linear aggregate](../results/dec26_l4_private_endpoint/W101_I0_LINEAR.csv). The [producer](../experiments/dec26_l4_l07.py) uses the frozen L04 fits, adds the privileged coordinate comparator, and reports paired `CONTRAST` rows and attained HOLD risks at all three nominal levels.

### L4 L08 known-mask interactions

The [L08 report](../results/dec26_l4_known_mask/REPORT.md) takes its nominal 5% summaries from `INTERACTION` rows in the [linear](../results/dec26_l4_known_mask/W101_I0_LINEAR.csv) and [nonlinear](../results/dec26_l4_known_mask/W101_I0_NONLINEAR.csv) aggregates. The [producer](../experiments/dec26_l4_l08.py) preserves the paired first hits and all four capped losses in `BASE` rows, the four attained HOLD risks in `INTERACTION` rows and the frozen model and readout lineage in `FIT` rows.

### L4 L09 time-varying mask

The [L09 report](../results/dec26_l4_time_varying_mask/REPORT.md) traces the threshold comparison to `CAL_STRATUM`, `ARM` and paired `BASE` rows in the [linear](../results/dec26_l4_time_varying_mask/W101_I0_LINEAR.csv) and [nonlinear](../results/dec26_l4_time_varying_mask/W101_I0_NONLINEAR.csv) aggregates. The [producer](../experiments/dec26_l4_l09.py) records the first missing tick, paired first hits, alarm phase, attained HOLD risk and capped ALT loss with a continuous score per condition.

### L4 L10 observed-X Bayes benchmark

The [L10 report](../results/dec26_l4_observed_bayes/REPORT.md) draws from the [linear DIAG aggregate](../results/dec26_l4_observed_bayes/W101_LINEAR.csv). The [producer](../experiments/dec26_l4_l10.py) records observed-X and privileged latent `BAYES_RISK` rows, a paired expected regret per task, and the change in observed probabilities at successive quadrature orders.

### L4 L11 fixed-representation label efficiency

The [L11 report](../results/dec26_l4_sample_efficiency/REPORT.md) uses family `AVERAGE` head rows from the [linear aggregate](../results/dec26_l4_sample_efficiency/W101_LINEAR.csv). The [producer](../experiments/dec26_l4_l11.py) records matched label digests, fit identities, coefficient counts, expected DIAG risks, observed-X excess risk and paired conditional contrasts.

### L4 L13 supervised projection on frozen tokens

The [L13 report](../results/dec26_l4_supervised_readout/REPORT.md) pairs supervised and TOKEN_PCA HEAD and CONTRAST rows from the [linear aggregate](../results/dec26_l4_supervised_readout/W101_LINEAR.csv). The [producer](../experiments/dec26_l4_l13.py) records the fixed encoder and readout hashes, label use, output and head dimensions, observed-input excess risk and paired conditional intervals.

### L4 L12 compression dimension frontier

The [L12 report](../results/dec26_l4_compression/REPORT.md) uses ARM and CONTRAST rows from the [linear aggregate](../results/dec26_l4_compression/W101_LINEAR.csv). The [producer](../experiments/dec26_l4_l12.py) records nested projection identities, CAL thresholds, achieved HOLD risks, ALT first-hit partitions and conditional paired losses at each matched width.

### L4 L14 scale-normalized checkpoint selection

The [L14 report](../results/dec26_l4_normalized_selection/REPORT.md) uses EPOCH and RULE rows from the [world 104](../results/dec26_l4_normalized_selection/W104_LINEAR.csv) and [world 105](../results/dec26_l4_normalized_selection/W105_LINEAR.csv) PRE_DEV aggregates. The [producer](../experiments/dec26_l4_l14.py) records selection and assessment digests, checkpoint rules and state hashes, normalized skill and teacher covariance diagnostics.

### L4 L15 offline score-probe capacity

The [L15 report](../results/dec26_l4_probe_capacity/REPORT.md) reads the [linear aggregate](../results/dec26_l4_probe_capacity/W101_LINEAR.csv). The [producer](../experiments/dec26_l4_l15.py) records probe capacity, independent split provenance, signed score objectives, both analytic controls and paired adjacent-rung differences.

### L4 L16 observed factor recovery

The [L16 report](../results/dec26_l4_factor_recovery/REPORT.md) uses PROBE, CONTROL and family CONTRAST rows from the [linear aggregate](../results/dec26_l4_factor_recovery/W101_LINEAR.csv). The [producer](../experiments/dec26_l4_l16.py) records frozen view lineage, diagnostic splits, shared and private recovery, analytic posterior risk and paired conditional SEMs.

### L4 L17 private-scale nuisance transport

The [L17 report](../results/dec26_l4_scale_transport/REPORT.md) uses CUT, ARM and CONTRAST rows from the [linear aggregate](../results/dec26_l4_scale_transport/W101_LINEAR.csv). The [producer](../experiments/dec26_l4_l17.py) records both threshold sets, causal scale conditions, attained HOLD risks, first-hit outcomes and paired conditional intervals.

### L4 L18 temporal-dependence transport

The [L18 report](../results/dec26_l4_temporal_transport/REPORT.md) uses ARM and CONTRAST rows from the [linear aggregate](../results/dec26_l4_temporal_transport/W101_LINEAR.csv). The [producer](../experiments/dec26_l4_l18.py) records the historical cutoff seal, causal background recurrences, unchanged shift, attained HOLD risks and paired first-hit outcomes.

### L4 L19 pretraining sample-size curve

The [L19 report](../results/dec26_l4_pretrain_size/REPORT.md) uses FIT, ARM and CONTRAST rows from the [8,192](../results/dec26_l4_pretrain_size/W101_N8192_LINEAR.csv), [32,768](../results/dec26_l4_pretrain_size/W101_N32768_LINEAR.csv) and [65,536](../results/dec26_l4_pretrain_size/W101_N65536_LINEAR.csv) linear aggregates. The [producer](../experiments/dec26_l4_l19.py) records nested PRETRAIN cohorts, checkpoint budgets, matched controls, attained risks and paired first-hit outcomes.

### L4 L20 REG token control

The [L20 report](../results/dec26_l4_reg_toggle/REPORT.md) uses FIT, REG_OFF_TRAJECTORY, ARM and CONTRAST rows from the [linear aggregate](../results/dec26_l4_reg_toggle/W101_LINEAR.csv). The [producer](../experiments/dec26_l4_l20.py) records the verified L13 anchor, common initialization, fixed REG-off budget, separate CAL cutoffs and paired first-hit outcomes.

### L4-RISK common calibration target

The [L4-RISK report](../results/dec26_l4_risk/REPORT.md) uses FIT, CUT, ARM and CONTRAST rows from the [linear aggregate](../results/dec26_l4_risk/W101_LINEAR.csv) and the linked [synthetic base first hits](../results/dec26_l4_risk/W101_LINEAR_BASES.csv). The [producer](../experiments/dec26_l4_risk.py) records the frozen world-101 anchor, two fixed banks, fresh NORM and CAL, sealed composite cutoffs, independent final cohorts, attained risks and paired first-hit outcomes.

### L4-TEMP temporal null calibration

The [L4-TEMP report](../results/dec26_l4_temp/REPORT.md) uses FIT, CUT, MAXIMUM_LAW, ARM and CONTRAST rows from the [linear aggregate](../results/dec26_l4_temp/W101_LINEAR.csv). The [producer](../experiments/dec26_l4_temp.py) records exact L18 source laws, historical and matched score references, matched and source-blind cutoffs, raw Gaussian block KL, attained risks and paired outcomes.

### L4-INNOV causal AR filtering

The [L4-INNOV report](../results/dec26_l4_innov/REPORT.md) uses FIT, IDENTITY, CUT, ARM and CONTRAST rows from the [linear aggregate](../results/dec26_l4_innov/W101_LINEAR.csv). The [producer](../experiments/dec26_l4_innov.py) records independent causal filter fits, exact identity diagnostics, matched per-view cutoffs, paired alternative constructions, attained risks and finite Gaussian block information.

### L25 article evidence and figures

The [article decision report](../results/dec26_l4_l25/REPORT.md) uses the [evidence matrix](../results/dec26_l4_l25/evidence.csv), which carries a source line and digest for every projected record. The [producer](../experiments/dec26_l4_l25.py) records panel coverage and figure digests in the [manifest](../results/dec26_l4_l25/metadata.json). The figures retain the CK1 gate, attained-risk operating points and separate temporal alternatives.

### L24 frozen synthetic view interface

The [interface report](../results/dec26_l4_l24/REPORT.md) and [metadata export](../results/dec26_l4_l24/W101_INTERFACE.csv) identify each verified view, its PRETRAIN lineage, and the recorded perturbation checks. The [producer](../experiments/dec26_l4_l24.py) exposes the local callables and writes the metadata.

### L4-ACCESS conditional-score diagnostic

The [L4-ACCESS report](../results/dec26_l4_access/REPORT.md) uses HEAD, CUT, ARM and CONTRAST rows and separate PROBE and CONTROL rows in the [linear aggregate](../results/dec26_l4_access/W101_LINEAR.csv). The [producer](../experiments/dec26_l4_access.py) records the shared fitted head, true-probability and direction access, the exact ALT twin gate and the disjoint offline diagnostic.

### L23 fixed label availability

The [L23 report](../results/dec26_l4_l23/REPORT.md) uses FIT, HEAD, CUT, ARM and CONTRAST rows from the [linear aggregate](../results/dec26_l4_l23/W101_LINEAR.csv). The [producer](../experiments/dec26_l4_l23.py) records event-row scoring, matured-label exposure, distinct event and alarm clocks, separately calibrated cutoffs and paired outcomes.

### L21 matched SIGReg objective and L22 feasibility

The [L21 report](../results/dec26_l4_l21/REPORT.md) uses TRAINING and FIT rows for objective and geometry diagnostics, and CUT, ARM and CONTRAST rows for the sequential comparisons in the [linear aggregate](../results/dec26_l4_l21/W101_LINEAR.csv). The [producer](../experiments/dec26_l4_l21.py) records the verified frozen controls, separate projection streams, fixed training budget and composite null seal. The [L22 feasibility report](../results/dec26_l4_l22/REPORT.md) traces the deferred variational interface to the full paper and to the existing L24 interface.

### B01 frozen bridge DEV cache

The [B01 report](../results/dec27_l4_b01/REPORT.md) and [public DEV manifest](../results/dec27_l4_b01/READY_DEV.json) link the common input digest, frozen view identities and exact DEV generator keys to the [cache producer](../experiments/dec27_l4_b01.py). The manifest contains metadata for L4-local arrays only.

### B02 fixed geometry checks and B04 conditional accumulation

The [B02 report](../results/dec27_l4_b02/REPORT.md) traces the diagonal and full transforms through the NORM-only role, disjoint DEV prefix fixture and independently audited spectral diagnostics in the [geometry aggregate](../results/dec27_l4_b02/W101_GEOMETRY.csv). The [producer](../experiments/dec27_l4_b02.py) uses verified B01 code identities.

The [B04 report](../results/dec27_l4_b04/REPORT.md) and [pilot aggregate](../results/dec27_l4_b04/W101_LINEAR.csv) record each empirical cutoff, attained HOLD risk, original first-hit endpoint and paired loss contrast. The [producer](../experiments/dec27_l4_b04.py) keeps ACCESS probability modes, conditional twins and clocks paired while changing the accumulation statistic.

### B03 representation by accumulator

The [B03 report](../results/dec27_l4_b03/REPORT.md) and [CAL seal](../results/dec27_l4_b03/SEAL.json) identify the source version, NORM transforms, paired CAL inputs and 24 fixed composite cutoffs. The [runner](../experiments/dec27_l4_b03.py) separately verifies the seal, scores HOLD and requires its verified risk table before reading ALT arrays. Its [R1 adapter](../experiments/dec27_l4_b03_scores.py) records the exact IA input commit and predictable score formulas.

The B03 [HOLD](../results/dec27_l4_b03/HOLD.csv) and [ALT](../results/dec27_l4_b03/ALT.csv) aggregates retain the absolute and paired risks and first-hit outcomes for all fixed scores, views and levels. The ALT rows carry the checked HOLD and local base-hit digests.

### B05 covariance lift DEV qualification

The [B05 report](../results/dec27_l4_b05/REPORT.md) links the fixed NORM-centred product definitions, active ranks and prefix checks to the [DEV aggregate](../results/dec27_l4_b05/DEV.csv) and [producer](../experiments/dec27_l4_b05.py). The table records the historical Frobenius comparator, both lifted Page scores and small-batch runtime.

The B05 [CAL seal](../results/dec27_l4_b05/SEAL.json) and [HOLD aggregate](../results/dec27_l4_b05/HOLD.csv) link the three fixed arms to their separately validated cutoffs and both attained null risks. The [runner](../experiments/dec27_l4_b05_run.py) checks this conditioning before opening covariance alternatives.

The B05 [ALT aggregate](../results/dec27_l4_b05/ALT.csv) contains all sign-level first-hit counts, base-paired contrasts and the associated seal and HOLD digest for the fixed strong covariance alternative.

### C04 reference access and matched memory on W101

The [report](../results/dec27_l4_c04/REPORT.md) and [CAL seal](../results/dec27_l4_c04/SEAL.json) trace the fixed windows, score clocks and extra reference budgets to the [score adapter](../experiments/dec27_l4_c04_scores.py) and [reservoir writer](../experiments/dec27_l4_c04_reference.py). The [outcome runner](../experiments/dec27_l4_c04_outcomes.py) carries attained risks, first-hit counts, capped loss and paired contrasts in the [HOLD](../results/dec27_l4_c04/HOLD.csv) and [ALT](../results/dec27_l4_c04/ALT.csv) tables. Both aggregates link to their private paired first-hit digests.

### B12 temporal bridge on Gaussian AR

The [report](../results/dec27_l4_b12/REPORT.md) traces the raw KL matched construction, separate filter fits and unchanged input clock to the [DEV aggregate](../results/dec27_l4_b12/DEV.csv) and [producer](../experiments/dec27_l4_b12.py). The [outcome runner](../experiments/dec27_l4_b12_outcomes.py) verifies the [CAL seal](../results/dec27_l4_b12/SEAL.json) and carries the [HOLD risks](../results/dec27_l4_b12/HOLD.csv) into the [ALT outcomes](../results/dec27_l4_b12/ALT.csv) and their paired contrasts. [HOLD manifest](../results/dec27_l4_b12/HOLD.json), [ALT manifest](../results/dec27_l4_b12/ALT.json).

### B11 type-blind joint bank

The [report](../results/dec27_l4_b11/REPORT.md) maps the scaled joint maximum to the [DEV scale artifact](../results/dec27_l4_b11/SCALES.json), [CAL seal](../results/dec27_l4_b11/SEAL.json) and [score implementation](../experiments/dec27_l4_b11.py). The [runner](../experiments/dec27_l4_b11_run.py) verifies these inputs and the original matched-type thresholds. The [HOLD](../results/dec27_l4_b11/HOLD.csv) and [ALT](../results/dec27_l4_b11/ALT.csv) aggregates retain the exact attained risks, useful hits, and paired comparisons for persistent MEAN and COVARIANCE.

### R29 frozen tangent controls on W101

The R29-L01 FIT1024 gap and Jacobian rank appear in `gap_relative` and `jacobian_effective_rank` in the [diagnostic CSV](../results/dec28_l4_r29_l01/TANGENT_DIAGNOSTICS.csv). The [qualification source](../experiments/dec28_l4_tangent.py) generates that table and its [manifest](../results/dec28_l4_r29_l01/TANGENT_READY.json).

The R29-L02 W101 manuscript counts use `n_useful` in the `ARM` rows of the [ALT CSV](../results/dec28_l4_r29_l02/ALT.csv) and `risk_n_alarm_base` in the `ARM` rows of the [HOLD CSV](../results/dec28_l4_r29_l02/HOLD.csv), with the matching arm and condition. The X2 loss contrast uses `delta`, `lo95` and `hi95` in the `PRIMARY` odd-versus-tangent JEPA8 `USEFUL_LOSS` row of ALT. Code costs use `cost.views` in the [CAL record](../results/dec28_l4_r29_l02/CAL.json). The [outcome source](../experiments/dec28_l4_tangent_power.py) produces all three files.

### R29 raw C08 and odd Page combination on W101

The R29-L04 [ALT CSV](../results/dec28_l4_r29_l04/ALT.csv) records the mean and covariance `n_useful` counts and the `n_useful_c08_only` attribution in `ARM` rows, indexed by view, condition, target and rule. Use `CONTRAST` rows for paired loss estimates and `WORST_TARGET` rows for the worse of the two target means. The [HOLD CSV](../results/dec28_l4_r29_l04/HOLD.csv) supplies `risk_n_alarm_base` and `risk_n_base` by view, condition and rule. Rule cost uses `seconds_per_path` in the arm rows. The [outcome source](../experiments/dec28_l4_r29_l04.py) records the associated [FIT](../results/dec28_l4_r29_l04/FIT.json) and [CAL](../results/dec28_l4_r29_l04/CAL.json) gates.

### R29 locked operating-point frontier on W101

For R29-L06, the fixed levels and ranks are in the [protocol lock](../results/dec28_l4_r29_l06/LOCK.json) and the [CAL record](../results/dec28_l4_r29_l06/CAL.json). The [HOLD CSV](../results/dec28_l4_r29_l06/HOLD.csv) records condition-specific `risk_n_alarm_base`, `risk_n_base` and `hold_risk_max`. Use `ARM` rows in the [ALT CSV](../results/dec28_l4_r29_l06/ALT.csv) for useful hits and `USEFUL_LOSS` contrast rows for `delta`, `lo95` and `hi95`, indexed by `alpha`, arm and condition. The [frontier source](../experiments/dec28_l4_frontier.py) produces the tables, and CAL's `cost.views` records the timing scope.

### R29 paired W101 normal-score baseline

Use the `NONLINEAR_SHARED`, `MEAN`, `PRIMARY`, `USEFUL_LOSS` contrast rows in the [ALT CSV](../results/dec28_l4_r29_l03/ALT.csv) for `delta`, `lo95` and `hi95` in the manuscript. Match `arm` and `reference_arm` by condition to `risk_n_alarm_base` and `risk_n_base` in the [HOLD CSV](../results/dec28_l4_r29_l03/HOLD.csv). The ALT `ARM` rows contain the useful-hit and prealarm partitions, with `access` marking the privileged inverse reference. The [saturation CSV](../results/dec28_l4_r29_l03/SATURATION.csv) records clipping counts and denominators by coordinate and role. The [experiment source](../experiments/dec28_l4_normal_score_baseline.py) generates these tables under the [published lock](../results/dec28_l4_r29_l03/LOCK.json).

### R29 local remainder and finite response on W101

In the [code diagnostics](../results/dec28_l4_r29_l10/CODES.csv), use `gap_relative` for `ODD_TO_TANGENT`, `NO_SHIFT`, `EPISODE_126_189` by view and condition. The `NO_SHIFT_TO_MEAN_SHIFT` contrasts provide `gap_mean_norm` and `cov_change_norm` by code kind. The [score diagnostics](../results/dec28_l4_r29_l10/SCORES.csv) record `drift`, `level` and their intervals with the same phase and condition fields. The [experiment source](../experiments/dec28_l4_mechanism.py) writes these tables under the [published lock](../results/dec28_l4_r29_l10/LOCK.json), and the [run receipt](../results/dec28_l4_r29_l10/RUN.json) binds the NORM transforms and private path digest.

### R29 fixed tangent comparison on W151 and W152

In each world's ALT CSV, use the `USEFUL_LOSS` contrast from `TANGENT_JEPA8` to `ODD_JEPA8`, with `reading_role` equal to `PRIMARY` for X2 and `COMPANION` for CLEAN. Use `delta`, `lo95` and `hi95` for the paired interval and the matched HOLD arm rows for `risk_n_alarm_base` and `risk_n_base`. The ALT arm rows provide the useful-hit and prealarm partitions, and CAL's `cost.JEPA` supplies code-generation times. [W151 ALT](../results/dec28_l4_r29_l07/w151/ALT.csv), [W151 HOLD](../results/dec28_l4_r29_l07/w151/HOLD.csv), [W152 ALT](../results/dec28_l4_r29_l07/w152/ALT.csv), [W152 HOLD](../results/dec28_l4_r29_l07/w152/HOLD.csv) and [experiment source](../experiments/dec28_l4_r29_l07.py).

### Published IA ECB pilot cited in the L4 draft

At commit `2460645edcbeffe88505e42d8599b699a3d3725b`, `CALIBRATION.json` supplies `rule` and `arms.*.cal_epochs`. The `arms` entries of `REPLAY.json` supply `epochs`, `epochs_alarmed` and `scored_sessions`. The `outcomes` entries of `SENSITIVITY.json` supply the `PLUS` and `MINUS` partitions for `PCA8_DIAGONAL` and `PCA20_DIAGONAL`. These are the aggregate records from the original historical pilot. [Aggregate records](https://github.com/JEPA-Drift/JEPA-Drift-experiments/tree/2460645edcbeffe88505e42d8599b699a3d3725b/results/r29_ia/ecb/pilot) and [producer](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/2460645edcbeffe88505e42d8599b699a3d3725b/experiments/r29_ia_ecb_pilot.py).

For the L4 receiving check, the `contract.digests.source` and `contract.digests.derived` maps define the published inventory. The private audit receipt `ECB_L4_ADMISSION_BLOCKED.json`, produced from the L4 role validator's aggregate record, records `role_comparison.source_digest_matches` and `role_comparison.derived_digest_mismatches`. [Common IA READY](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/4a909c7b1c913ce758253aee6edfd2834b9e84ed/results/ecb29_ia/i01/ECB_COMMON_READY.json) and [IA digest producer](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/4a909c7b1c913ce758253aee6edfd2834b9e84ed/experiments/r29_ia_ecb_contract.py).

The L4 admission aggregate gives the digest counts, the roles with differing local return hashes, both measured errors and their prespecified tolerances. The private admission and canonical receiver records bind the earlier archive attestation, common role comparator and fitted identities. The public IA notice binds the exact archive used for this check. [L4 admission aggregate](../results/ecb29_l4/l01/ADMISSION.json) and [canonical checksum notice](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/c1857c5a971841103d827bbd12c4fb28fd050961/results/ecb29_ia/exchange/ECB_CANONICAL_CHECKSUM.json).

### L4 ECB matched TRAIN fit

The L4 matched TRAIN counts and scope come from `rows`, `input_columns`, `epochs_per_trained_state` and `initializations`. The two JEPA and shuffled-control skill values use the corresponding `states.*.in_sample_score.skill` fields. Code ranks and timings use `states.*.codes` and `linear`. The aggregate pins the private scientific manifest and the reviewed `experiments/ecb29_l02_fit.py` producer by SHA-256. [L4 TRAIN aggregate](../results/ecb29_l4/l02/TRAIN_FIT.json).

### L4 ECB historical alarm burden

The L4 historical comparison uses `exposure.HOLD.epochs` and `exposure.HOLD.scored_sessions_per_epoch`. Read `arms.*.epochs[].outcome`, `first_alarm_tick` and `above_cutoff_sessions` for every arm on the same exposure. The L03 aggregate pins the verified CAL seal, the producer `experiments/ecb29_l03_replay.py` and the IA score kernel by SHA-256. [L4 historical HOLD replay](../results/ecb29_l4/l03/HOLD_REPLAY.json).

### L4 ECB common injection battery

For each target, count `outcome == "useful"` in `arms.*.variants`, grouped by `background` and `target`. The two mean capped-loss changes at initialization 0 use all 48 `loss_minus_twin` entries on each background. The unchanged epoch crossings use `arms.*.native_burden[].first_alarm_tick`. The `pca_comparison` fields verify exact I02 endpoint and twin correspondence, and `l03_seal_sha256` links the frozen threshold policy. `sources` records the SHA-256 of the producer `experiments/ecb29_l04_injection.py` and its accepted IA kernels. [L4 injection aggregate](../results/ecb29_l4/l04/SENSITIVITY.json).

### L4 ECB calibration-policy comparison

The L05 table uses `policies.*.HOLD.*.burden.epochs_alarmed` and counts `outcome == "useful"` in each policy's `SENSITIVITY.*.variants`, grouped by `background`. For raw JEPA on B2, average `capped_loss` and `twin.capped_loss` over the same 48 bootstrap variant rows. Read unchanged alarm ticks from `native_burden`. The registered rank, surrogate count and draw digest are in `design`, and the four endpoint reproduction checks are in `references`. [L4 calibration-policy aggregate](../results/ecb29_l4/l05/POLICY_COMPARISON.json).

### L4 ECB DEV pretext

The DEV comparison uses `states.*.mse` and the corresponding `states.*.masks`, with TRAIN and DEV exposure in `counts`. One-time Jacobian replay cost and the sealed derivative agreement use `tangents.*.construction_seconds` and `tangents.*.replay`. [DEV pretext aggregate](../results/ecb29_l4/l06/DEV_PRETEXT.json).

### L4 ECB paired geometry

For each initialization and background, align the PC1 odd and tangent `response` rows by target, strength, duration, sign and background. Take the median of the eight ratios of `rms_response` values in their common odd-code scale. Use `first_hit.useful_counts` for the registered detection readout and the L03 replay for the corresponding HOLD count. Code-generation timings use `arms.*.code_seconds` on the 98-epoch batch. [Geometry aggregate](../results/ecb29_l4/l06/GEOMETRY.json) and [HOLD replay](../results/ecb29_l4/l03/HOLD_REPLAY.json).

### L4 ECB evidence figure

The native HOLD column counts `ALARM` outcomes among the two L03 epochs for each displayed arm. The two background panels count `useful` outcomes among the eight L04 settings per target and background. The renderer writes the 156 verified counts to CSV and reads that table to draw both exports. The manifest records the input, source and export hashes. [Figure table](../results/ecb29_l4/l09/ecb29_l09_evidence.csv), [figure manifest](../figures/ecb29_l4_l09/manifest.json) and [renderer](../experiments/figures/plot_ecb29_l09.py).

### L4 ECB third-initialization reserve

Count HOLD alarms in `hold.*.epochs` and unchanged-background alarms in `sensitivity.*.native_burden`. Count `useful` in `sensitivity.*.variants` by background, with the PC1 reading restricted to `target == "PC1"`. Average `loss_minus_twin` within each background over its 48 registered variants. The aggregate pins the accepted L02 through L04 sources, the private reserve producer `experiments/ecb29_l07_reserve.py`, and the primary and reserve CAL seals. [Reserve aggregate](../results/ecb29_l4/l07/RESERVE.json) and [dated addendum](sections/r29_l4_ecb_reserve_20261229.md).

### L4 ECB common volatility multiplier

The identity arm counts come from L03 HOLD and L04 SENSITIVITY. Their treated counterparts come from `hold_arms.*.epochs`, `sensitivity_arms.*.variants` and `sensitivity_arms.*.unchanged_twin_burden`. For each background, count useful rows and average `loss_minus_twin` across its 48 settings. Use `conditional_counts` for prealarm-adjusted denominators and useful hits without a useful unchanged twin. The geometry uses `movement.SENSITIVITY.codes.*[].mean_displacement` in frozen TRAIN units, and `movement.*.raw[].covariance_trace_ratio` for the raw treatment witness. The aggregate pins the I06 source, private producer `experiments/ecb29_l08_nuisance.py`, qualification and both CAL seals. [Nuisance aggregate](../results/ecb29_l4/l08/NUISANCE.json) and [dated addendum](sections/r29_l4_ecb_reserve_20261229.md#common-volatility-multiplier).

### IA ECB dimension and calibration-policy comparison

For each width and target, count `outcome == "useful"` in `arms.*.variants` of the I02 `SENSITIVITY.json`. The corresponding I03 `COMPARISON.json` fields are `arms.*.sensitivity.variants[].historical.outcome` and `.bootstrap.outcome`, grouped by `target`. Use `exposure.epochs`, `exposure.scored_sessions` and `arms.*.epochs_alarmed` from I02 `HOLD.json` and I03 `BOOTSTRAP_HOLD.json`. `BOOTSTRAP_POLICY.json` gives `support.surrogate_epochs`. The I02 `DIAGNOSTICS.json` entries under `arms.PCA20.retained_information` give the TRAIN proxy shares by `target`. [I02 aggregate records](https://github.com/JEPA-Drift/JEPA-Drift-experiments/tree/92cb8ad3d78d81222543a735ed73731485d5014a/results/ecb29_ia/i02), [I02 producer](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/92cb8ad3d78d81222543a735ed73731485d5014a/experiments/r29_ia_ecb_dimension.py), [I03 aggregate records](https://github.com/JEPA-Drift/JEPA-Drift-experiments/tree/ec5c9fdd860973b079d89d241ee3b07c1c749a11/results/ecb29_ia/i03) and [I03 producer](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/ec5c9fdd860973b079d89d241ee3b07c1c749a11/experiments/r29_ia_ecb_calibration.py).

### IA ECB influence and control comparisons

The PCA20 cutoffs and useful partitions come from `primary` and the third `omit_one` record in I04. [Boundary influence](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/33449f14d1265ac070d5638f31cb0c126ef5d39c/results/ecb29_ia/i04/BOUNDARY_INFLUENCE.json) and [I04 producer](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/33449f14d1265ac070d5638f31cb0c126ef5d39c/experiments/r29_ia_ecb_influence.py).

I05 gives `conditional_hold_risk` and `conditional_alt_paired_contrasts.PCA20_MINUS_PCA8.sign_paired_loss` in READY. The mean losses average the two signed `mean_capped_loss` outcomes per arm in ALT. [Gaussian READY](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/8faed1c09f3f2f236f269d3881a6664eee40b59d/results/ecb29_ia/i05/ECB_GAUSSIAN_READY.json), [ALT](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/8faed1c09f3f2f236f269d3881a6664eee40b59d/results/ecb29_ia/i05/ALT.json) and [I05 producer](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/8faed1c09f3f2f236f269d3881a6664eee40b59d/experiments/r29_ia_ecb_fitted_gaussian.py).

I06 gives the paired PC1 outcomes in `arms.PCA8.rows[].loss_minus_twin.PC1_SIGN_AVERAGED` for identity and common scaling on each background. READY records `shape_conditional_misses` by arm. [Sensitivity](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/0285ef08d1a4f8f04103a56041d1501ea4b80a4c/results/ecb29_ia/i06/SENSITIVITY.json), [nuisance READY](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/0285ef08d1a4f8f04103a56041d1501ea4b80a4c/results/ecb29_ia/i06/ECB_NUISANCE_READY.json) and [I06 producer](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/0285ef08d1a4f8f04103a56041d1501ea4b80a4c/experiments/r29_ia_ecb_nuisance.py).

I07 records full-coordinate information in `information.full_raw_nats`, PCA retention in `information.retained_by_frame`, useful counts in `conditional_useful_hits` and common HOLD exposure in `native_hold`. The frame comparison preserves the transported EUR target and its unchanged twin. [Numeraire READY](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/82834f09d51143b8ce90a84e723c73493bd06cbd/results/ecb29_ia/i07/ECB_NUMERAIRE_READY.json) and [dated addendum](sections/r29_l4_ecb_reserve_20261229.md#ia-numeraire-diagnostic).

## Mechanism L4 predictor diagnostics

ML04 reports paired DEV prediction MSE contrasts in `contrasts.csv`, per-arm MSE and normalized skill in `arms.csv`, fit counts and timing in `work.csv`, and fit trajectories in `trajectory.csv`. The release manifest records the experiment revision and sample counts. [Diagnostic report](../results/mechanism30_l4/ml04/REPORT.md), [CSV contrasts](../results/mechanism30_l4/ml04/contrasts.csv), [release manifest](../results/mechanism30_l4/ml04/READINGS.json), and [producer](../experiments/dec29_l4_ml04.py).

ML01-P reports paired losses and useful alarms in `alt_contrasts.csv`, pointwise paired risk intervals in `hold_contrasts.csv`, and strict composite thresholds in `cal_cuts.csv`. The two world blocks and the second calibration sensitivity are shown separately. [Pairing report](../results/mechanism30_l4/ml01p/REPORT.md), [release manifest](../results/mechanism30_l4/ml01p/READINGS.json), and [producer](../experiments/dec29_l4_ml01p.py).

ML03-R reports the fixed-code geometry and held-out diagnostic access in `geometry.csv`, calibrated losses and first alarms in `alt_contrasts.csv`, and observed risks in `hold_contrasts.csv`. The descriptive scope is one frozen W151 cell. [Geometry report](../results/mechanism30_l4/ml03r/REPORT.md), [release manifest](../results/mechanism30_l4/ml03r/READINGS.json), and [producer](../experiments/dec29_l4_ml03r.py).

ML05 reports the W153 AE/VAE training diagnostics in `fit_diagnostics.csv`, strict rank cuts in `cal_cuts.csv`, and conditional paired risk and loss in the HOLD and ALT tables. [AE/VAE report](../results/mechanism30_l4/ml05/REPORT.md), [release manifest](../results/mechanism30_l4/ml05/READINGS.json), and [producer](../experiments/dec29_l4_ml05_run.py).
