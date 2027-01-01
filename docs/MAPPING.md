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

## PCA robust next financial pilot (D0)

The [producer](../experiments/pca_ia_robust_financial.py) exports two independent public-source tables under [pca_robust_next_8h](../results/pca_robust_next_8h/). The `d0_contract.csv` rows identify the NORM scales, cohort sizes and namespace. In `d0_public_*.csv`, select `role=HOLD` and the endpoint, nuisance scenario, nominal alpha and arm to read `alarm_rate`. Select `role=ALT` and the support and J proxy to read `recall`, `capped_loss_days` and the paired contrast. The D0 report's location summaries at J=0.05 average the three support cells equally. In `d0_attribution_*.csv`, select `at=MAXIMUM` for CAL/HOLD and `at=ON_TARGET_ALARM` for ALT.

The independent extension uses the same columns under [d0_expanded](../results/pca_robust_next_8h/d0_expanded/) via `--expanded`. The two JOINT cutoff readings use nominal 0.05 and the LOCATION and ANY_CHANGE endpoints. Multiply the LOCATION JOINT cutoff by the contract's `HUBER_FULL` scale for the effective Huber cutoff and read the `HUBER_FULL` LOCATION threshold for the standalone comparison. For tail-scale attribution, select `role=ALT,at=ON_TARGET_ALARM,alpha=0.05,endpoint=ANY_CHANGE,scenario=TARGET_VOL`.

## PCA robust next EEG motor cue pilot (D1)

The [producer](../experiments/pca_ia_eegmmidb.py) exports the [split](../results/pca_robust_next_8h/eegmmidb_contract.csv), [FIT geometry counts](../results/pca_robust_next_8h/eegmmidb_fit.csv), [rest risk](../results/pca_robust_next_8h/eegmmidb_quiet_risk.csv) and [event outcomes](../results/pca_robust_next_8h/eegmmidb_events.csv). The report's fixed comparator selects `resolution_s=1,statistic=TWO_WINDOW_MEAN,head=FULL,horizon_s=2`. Select `scope=ALL` for pooled values and the four subject scopes for individual counts. The 16-setting recall range selects all EVAL pooled settings at `horizon_s=2`. `timing_reference_covered_hits` is the within-run uniform timing reference at observed alarm count.

## PCA robust next HAPT and HAI operating frontier (D2)

The [producer](../experiments/pca_ia_policy_frontier.py) writes `d2_hapt_events.csv` and `d2_hai_events.csv` under [pca_robust_next_8h](../results/pca_robust_next_8h/). For the report, select `group=ALL,role=EVAL,alpha=0.05` and horizon 5 s (HAPT) or 60 s (HAI), then the target, statistic and policy specified in the text. Read `matched_covered`, `covered`, `unmatched`, `unmatched_per_elapsed_hour` and the two `*_reference_covered_hits` columns. In `d2_hapt_quiet.csv` and `d2_hai_quiet.csv`, select `stratum=QUIET,group=ALL,role=HOLD,alpha=0.05` and the cited statistic and policy. Read `blocks`, `above_blocks` and `alarmed_blocks`.

## PCA robust next EEG spectral and independent R03 comparisons

The [E0 producer](../experiments/pca_ia_eegmmidb.py) with `--compare` writes [matched spectral metrics](../results/pca_robust_next_8h/e0_spectral/). Select `scope=ALL,role=EVAL,alpha=0.05,mask=HEAD,dimension=4,statistic=TWO_WINDOW_MEAN,horizon_s=2` and the feature/reference pair in the report. The timing references use observed within-run alarm counts.

The [E1 producer](../experiments/pca_ia_eegmmidb_e1.py) writes the [independent R03 metrics](../results/pca_robust_next_8h/e1_r03/). Select `scope=ALL,role=EVAL,horizon_s=2,protocol=FIT_FROZEN` in the events table, and compare `PREFIX_MEDIAN` with the same keys. In the subject maxima table, count supported maxima and sum `group_exceeded` by role, feature and protocol. A group exceedance is computed from the first five fully supported quiet blocks.

## PCA robust next angular finance pilot (F1)

The [producer](../experiments/pca_ia_angular_financial.py) exports the [F1 tables](../results/pca_robust_next_8h/f1_angular/). Use `f1_results_*.csv` at `alpha=0.05`. Select `endpoint=SHAPE,arm=ANGULAR_SHAPE` and the HOLD strata for scale robustness; for ALT tail correlation use `recall` and `late_rate`. Select ALT `scenario=LOCATION,j_proxy=0.05,sign=POOLED` and average the three support cells for the report's location recall. The `f1_thresholds_*.csv` tables identify binding strata. The `f1_attribution_*.csv` tables count first crossings by window and component combination.

## PCA robust next L4 location transfer (F2)

The [producer](../experiments/pca_ia_l4_location_transfer.py) exports [location and threshold tables](../results/pca_robust_next_8h/f2_location/). Select `mode=COMPOSITE_CAL,alpha=0.05,role=ALT,j_proxy=0.05` and the cited support and nuisance to read the paired `loss_diff_vs_huber`. For attained risk select `role=HOLD` and the named stratum. The contract binds the L4 source commit and shared scoring clock.

## PCA robust next EEG covariance pilot (E2)

The [producer](../experiments/pca_ia_eegmmidb_e2.py) exports [E2 tables](../results/pca_robust_next_8h/e2_covariance/). The report's event comparison selects `scope=ALL,horizon_s=2` and the named role, family and mask in `eegmmidb_e2_events.csv`. The conditioning range comes from `eegmmidb_e2_covariance.csv`. The first feature and supported times come from `eegmmidb_e2_support.csv`.

## PCA robust next separate EEG cue-state diagnostic (E3)

The [producer](../experiments/pca_ia_eegmmidb_e3.py) exports [E3 aggregates](../results/pca_robust_next_8h/e3_supervised/). In the events table select `scope=ALL,horizon_s=2` and the role and arm. `circular_reference_covered_hits` reports the count-matched circular reference. The HOLD logit quiet occupancy reads `quiet_occupancy` from the pooled HOLD `FIT_LDA_LOGIT` row of the quiet-risk table. The design table records FIT class counts and the support table records the common clock.

## PCA robust next EEG temporal contrast (P0)

The [producer](../experiments/pca_ia_eegmmidb_contrast.py) exports [P0 aggregates](../results/pca_robust_next_8h/p0_contrast/). The report selects `scope=ALL,alpha=0.05,horizon_s=2` in the events table. Read `matched_covered,covered,unmatched,unmatched_per_elapsed_hour,circular_reference_covered_hits` by role and arm. The contract binds the FIT triplet count, crop size, score offset and L4 pin.

## PCA robust next financial support and dimension (F3)

The [producer](../experiments/pca_ia_financial_dimension.py) exports [F3 aggregates](../results/pca_robust_next_8h/f3_dimension/). In each dimension and source table, the ALT detection denominator is `n_base * n_signs`. Select the arm, scenario and support to read `recall,capped_loss_days`. The worst calibrated HOLD risk is the maximum `alarm_rate` over `role=HOLD,in_calibration=True` for the arm. Shape-target risk uses the clean and diffuse-scale null strata. The threshold tables record stratum cutoffs, strict ranks and binding strata.

## PCA robust next L4 Student factor transfer (F4)

The [producer](../experiments/pca_ia_l4_location_transfer.py) exports [F4 aggregates](../results/pca_robust_next_8h/f4_student/) with `--student-transfer`. Select `role=ALT,support=TAIL,j_proxy=0.05` and the cited nuisance to read `capped_loss_days` and `loss_diff_vs_sign`. Worst attained HOLD risk ranges over the three rows per arm with `role=HOLD,calibrated=True`. The positive offset stress has `nuisance=CENTER_OFFSET`.

## PCA robust next fixed centering-offset calibration (F5)

The same [producer](../experiments/pca_ia_l4_location_transfer.py) exports [F5 aggregates](../results/pca_robust_next_8h/f5_offset/) with `--offset-calibration`. Compare `COMPOSITE_CAL` and `OFFSET_COMPOSITE_CAL` on identical paths. The offset HOLD count is the larger of the two `CENTER_OFFSET_PLUS` and `CENTER_OFFSET_MINUS` alarm counts. Clean weak-tail sensitivity is `role=ALT,nuisance=CLEAN,support=TAIL,j_proxy=0.05`, with 128 signed paths per source.

## PCA robust next HAPT distribution-change comparison (P1)

The [producer](../experiments/pca_ia_policy_frontier.py) exports [P1 aggregates](../results/pca_robust_next_8h/p1_hapt_kernel/) with `HAPT --kernel`. In the events table select `group=ALL,horizon_s=5` and the target, role and statistic. The report reads `covered,matched_covered,unmatched,capped_mean_delay_covered_s,circular_reference_covered_hits`. The quiet table records CAL exceedance and issuance separately.

## PCA robust next HAI distribution-change comparison (P2)

The same [producer](../experiments/pca_ia_policy_frontier.py) exports [P2 aggregates](../results/pca_robust_next_8h/p2_hai_kernel/) with `HAI --kernel`. The EVAL report selects `group=ALL,role=EVAL,horizon_s=60` in the events table. HOLD quiet exposure uses `role=HOLD,group=ALL,stratum=QUIET` and the `alarmed_blocks,blocks,quiet_occupancy` columns.

## PCA robust next L4 past-direction transfer (F6)

The [producer](../experiments/pca_ia_l4_direction_transfer.py) exports [F6 aggregates](../results/pca_robust_next_8h/f6_direction/). Select `role=ALT,scenario=SCALE_SWITCH` to read `capped_loss_days` and `loss_diff_vs_raw_direction`. Worst attained HOLD risk is the maximum `alarm_rate` over the two scenarios for the named arm and source.

## PCA counter-audit F15-R D1 exposure

The [inventory script](../tools/ops/pca_audit_d1_inventory.py) supplies the aggregate rows in
[EXPOSURE.csv](../results/pca_audit_next_20261220T215208Z/EXPOSURE.csv). Read
`complete_observations`, `disjoint_epoch_375` and `candidate_epoch_375` by role.

## Predictable adaptive direction on IA

The Gaussian runner exports separate width-20 and width-97 bundles. Join `HOLD.csv` and `OUTCOMES.csv` on width, arm and nominal alpha. `OUTCOMES.csv` supplies the useful count, mean capped loss and conditional useful-hit delay for each drift and J. `PAIRED.csv` reports base-averaged signed differences against INFO and PREFIX. `DIAGNOSTICS.csv` gives direction error, projected information and expected increment by window and anchor day. `COST.csv` gives timing by scoring suite. The transfer family was selected from the two `DEV.csv` tables using the documented equal-cell rule. [Gaussian runner](../experiments/pca_info_direction_run.py), [K=20 bundle](../results/pca_info_direction_20261224T212253Z_ia/gaussian_k20/), [K=97 bundle](../results/pca_info_direction_20261224T212253Z_ia/gaussian_k97/), [DEV selection](../results/pca_info_direction_20261224T212253Z_ia/M2_SELECTION.json).

The figure script reads the published aggregate CSVs. The M1 figures select `SPARSE_UNKNOWN`, J = 0.2231435513 and LR-JS against the reference mixtures. The direction plot additionally uses the unshrunk control at window 64. [Figure script](../experiments/pca_info_direction_figures.py), [Gaussian figures](../figures/pca_info_direction_20261224T212253Z_ia/m1/).

The factor transfer runner exports `RISK.csv` by background, geometry, arm, calibration, alpha and stratum. `POWER.csv` adds the target and J and includes the joined stratum risk and worst-stratum risk. `GEOMETRY.csv` records retained Gaussian KL and the information-to-cost ratio by prefix size. `ALIGNMENT.csv` records offline direction diagnostics. GARCH-t7 and bootstrap entries use the Gaussian model as a reference. [Transfer runner](../experiments/pca_info_direction_transfer.py), [Gaussian factor bundle](../results/pca_info_direction_20261224T212253Z_ia/transfer_gaussian/), [GARCH-t7 bundle](../results/pca_info_direction_20261224T212253Z_ia/transfer_garch_t7/), [bootstrap bundle](../results/pca_info_direction_20261224T212253Z_ia/transfer_block_boot_t7/).

The geometry figure reads the Gaussian `GEOMETRY.csv` at `stratum=CLEAN` and J = 0.05. The stress figure reads GARCH-t7 `POWER.csv` at `calibration=COMPOSITE`, `stratum=SCALE_X2` and J = 0.05. Its horizontal axis uses `max_stratum_hold_risk`. [Gaussian geometry figure](../figures/pca_info_direction_20261224T212253Z_ia/m2_gaussian/m2_geometry.pdf), [GARCH-t7 frontier figure](../figures/pca_info_direction_20261224T212253Z_ia/m2_stress/m2_transfer_garch_t7.pdf).

## IA night and day crossed RMS pilot (P2)

The K97 Gaussian runner exports binding cutoffs by arm and alpha in `CALIBRATION.csv`. `HOLD.csv` gives first-hit counts and risk by null stratum. `OUTCOMES.csv` gives useful and capped endpoints by scenario, arm, and alpha. `PAIRED.csv` gives the four factorial edge contrasts over independent bases after sign averaging. `MAPS.csv`, `TARGET.csv`, and `PAST_RMS.csv` supply FIT conditions, exact population and working J, attenuation and the past RMS diagnostics. The design and score timing stay in the same bundle. [Runner](../experiments/ia_day_precondition_run.py) [Pilot report](../results/pca_night_day_20261225T025421Z_ia/REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/p2_gaussian_k97/)

## IA night and day ocd comparison (D1)

The D1 runner records the independent component scales in `NORM.csv` and strict epoch cutoffs in `CALIBRATION.csv`. `HOLD.csv` supplies per-stratum counts. `OUTCOMES.csv` and `PAIRED.csv` supply useful recall and capped loss for the ocd bank and both LR-JS bridges. `PROFILE.csv` and `COST.csv` give projected and measured costs. `PATIENCE.csv` holds only the separate Gaussian patience diagnostic. [Runner](../experiments/ia_day_ocd_run.py) [Report](../results/pca_night_day_20261225T025421Z_ia/OCD_REPORT.md) [K20 bundle](../results/pca_night_day_20261225T025421Z_ia/d1_gaussian_k20/) [K97 bundle](../results/pca_night_day_20261225T025421Z_ia/d1_gaussian_k97/)

## IA night and day nuisance transport pilot (P3)

The P3 runner freezes four Gaussian K97 RAW_FIXED nuisance cells. Read `HOLD.csv` and `HOLD_PAIRED.csv` for attained risk and paired alert differences by stratum. `OUTCOMES.csv` and `PAIRED.csv` give endpoints and the fixed-geometry RMS contrast. `CELL_CONTRASTS.csv` labels single-field and compound comparisons with the fresh anchor. The generator-only `OVERLAP.csv` and `DAILY_J.csv` give physical support energy, timing, and exact Gaussian information. [Runner](../experiments/ia_day_nuisance.py) [Report](../results/pca_night_day_20261225T025421Z_ia/NUISANCE_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/p3_gaussian_k97/)

## IA night and day finite-prior access ladder (I1)

`INFORMATION.csv` gives both terms of the finite-prior identity and their joint Monte-Carlo standard error by cell and horizon. `CALIBRATION.csv` records separate CAL thresholds for each arm and exposure. `OUTCOMES.csv` gives fixed-look power or online first-hit outcomes and the corresponding observed HOLD risk. `CONTRASTS.csv` gives differences across finite-model cells. [Runner](../experiments/ia_day_information_run.py) [Report](../results/pca_night_day_20261225T025421Z_ia/INFORMATION_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/i1_finite_prior/)

## IA night and day tail transport (P4)

`SOURCES.csv` describes latent variance, tails, and volatility dependence by background. `HOLD.csv` and `OUTCOMES.csv` record separate null strata and ALT endpoints. `PAIRED.csv` gives fixed-G0 RMS contrasts within each background and `TRANSPORT.csv` their paired change across backgrounds. `ATTENUATION.csv` distinguishes exact Gaussian KL from the Gaussian covariance reference used under Student and GARCH. [Runner](../experiments/ia_day_tail_transport.py) [Report](../results/pca_night_day_20261225T025421Z_ia/TAIL_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/p4_tail_transport/)

## IA night and day weak support and geometry (D2)

`WORLDS.csv` describes the frozen spectra and how FIT axes spread population PCs. `SUPPORT.csv` records the size and concentration of the shifts in four coordinate frames and their exact retained J. `NORM.csv` and `CALIBRATION.csv` give the ocd component scales and epoch thresholds. `HOLD.csv`, `OUTCOMES.csv` and `PAIRED.csv` give the attained risks, endpoints and comparisons at fixed target or fixed arm. [Runner](../experiments/ia_day_support_comparison.py) [Report](../results/pca_night_day_20261225T025421Z_ia/GEOMETRY_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/d2_support_geometry/)

## IA night and day joint market and residual calibration (C1)

`NORM.csv` traces independent member balancing and `CALIBRATION.csv` traces the common joint cutoff by arm and nominal level. `HOLD.csv` and `OUTCOMES.csv` give per-stratum risks and target-specific recall and capped loss. `PAIRED.csv` gives the same-member raw-bank contrast, `CROSSINGS.csv` attributes first joint alarms, and `FRAME.csv` records clean FIT market alignment and target information shares. [Runner](../experiments/ia_day_joint.py) [Report](../results/pca_night_day_20261225T025421Z_ia/JOINT_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/c1_joint_k97/)

## IA night and day factor rank and eigengap (C2)

`SELECTION.csv` records FIT-only split rank and eigenvalue ratios, and `GEOMETRY.csv` records marginal block information shares in fitted and population frames. `NORM.csv` and `CALIBRATION.csv` record independent scales and per-arm thresholds. `HOLD.csv`, `OUTCOMES.csv`, `PAIRED.csv` and `INTERACTION.csv` trace risks, endpoints, within-design contrasts and between-design changes on shared latent bases. `CROSSINGS.csv` records first-alarm attribution. [Runner](../experiments/ia_day_factor_rank.py) [Report](../results/pca_night_day_20261225T025421Z_ia/FACTOR_RANK_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/c2_factor_rank_k20/)

## IA night and day fresh operating matrix (Q0)

`DEV.csv` and `SELECTION.csv` trace finalist screening and the frozen arm list. `DEV_NORM.csv`, `NORM.csv`, `DESIGN.json` and `CALIBRATION.csv` record separate stage roles, normalization and CAL operating points. `HOLD.csv` and `HOLD_PAIRED.csv` give independent stratum risks and paired alarm counts. `OUTCOMES.csv` and `PAIRED.csv` give recall, capped loss and contrasts over the fresh ALT base pairs. [Runner](../experiments/ia_day_finalists.py) [Report](../results/pca_night_day_20261225T025421Z_ia/FINALISTS_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/q0_finalists_k97/)

## IA night and day AR dependence and causal residualization (T0)

`FITS.csv` records fitted coefficients and remaining lag-one FIT dependence. `CALIBRATION.csv` and `HOLD.csv` trace thresholds and risks by background, coefficient and arm. `OUTCOMES.csv` reports onset and later path J with its Gaussian or reference reading. `PAIRED.csv` records residualized-minus-unresidualized effects, and `DEPENDENCE.csv` records changes relative to the zero-AR source on shared bases. [Runner](../experiments/ia_day_dependence.py) [Report](../results/pca_night_day_20261225T025421Z_ia/DEPENDENCE_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/t0_dependence_k20/)

## IA night and day bounded dimension extension (F0)

`PROFILE.csv` and `COST.csv` trace admission, elapsed time and peak process RSS. `DIMENSIONS.csv`, `TARGETS.csv` and `FRAME.csv` trace changes in spectrum, support, FIT geometry and clean target information. `NORM.csv`, `CALIBRATION.csv`, `HOLD.csv` and `OUTCOMES.csv` trace operating points by width and stratum. `PAIRED.csv` compares arms on shared bases in each width, and `DIMENSION_CONTRAST.csv` compares those effects across independent cohorts. [Runner](../experiments/ia_day_large_dimension.py) [Report](../results/pca_night_day_20261225T025421Z_ia/DIMENSION_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/f0_dimension/)

## IA night and day transient duration and first-hit endpoints (Q1)

`OUTCOMES.csv` records first-hit class counts, capped-loss components, useful recall, conditional delay and detection by offset. `SURVIVAL.csv` and `HOLD_SURVIVAL.csv` trace each bin's at-risk count, first hits and all-path survival. `CALIBRATION.csv`, `HOLD.csv` and `HOLD_PAIRED.csv` record shared duration thresholds, observed risks and paired alarm counts. `PAIRED.csv` traces within-duration arm comparisons and within-arm duration contrasts. [Runner](../experiments/ia_day_endpoints.py) [Report](../results/pca_night_day_20261225T025421Z_ia/ENDPOINT_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/q1_transient_k97/)

## IA night and day prediction and RMS interaction (T1)

`FITS.csv` traces AR coefficients and FIT residual diagnostics by arm. `CALIBRATION.csv` and `HOLD.csv` give same-stratum and CLEAN-cutoff transfer readings. `OUTCOMES.csv` traces same-stratum ALT endpoints and scale-conditional J. `PAIRED.csv` records working factorial contrasts, and `ORACLE_DIAGNOSTIC.csv` records contrasts involving the true AR coefficient. [Runner](../experiments/ia_day_innovation_run.py) [Report](../results/pca_night_day_20261225T025421Z_ia/INNOVATION_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/t1_innovation_rms_k20/)

## IA night and day fixed-map information geometry (F1)

`GEOMETRY.csv` traces explained variance, exact conditional-on-covariance Gaussian KL, marginal retention, complementary conditional shares and the historical dimension multiplier. `COVARIANCE.csv` records projected covariance spectra and off-diagonal terms. `JOINED.csv` adds these diagnostics to the intact F0 operating-point rows from the hashed source in `DESIGN.json`. [Runner](../experiments/ia_day_information_geometry.py) [Report](../results/pca_night_day_20261225T025421Z_ia/INFORMATION_GEOMETRY_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/f1_information_geometry/)

## IA night and day evidence export (W1)

`EVIDENCE.csv` traces each numeric cell to an aggregate CSV path, SHA-256, unique row key and metric defined in `REQUESTS.json`. The export also records three evidence markers. [Exporter](../experiments/ia_day_evidence_export.py) [Report](../results/pca_night_day_20261225T025421Z_ia/EVIDENCE_REPORT.md) [Evidence bundle](../results/pca_night_day_20261225T025421Z_ia/w1_evidence/)

## IA night and day prior concentration and mismatch (I2)

`PRIORS.csv` records entropy and held-out alignment. `MATCHED_EVIDENCE.csv` traces mixture KL and index information under the matched laws. `MISMATCHED_EVIDENCE.csv` records the working log-likelihood gain and KL shortfalls under wrong weights and held-out support. `CALIBRATION.csv`, `KNOWN_ONSET.csv`, `SCANNED.csv`, `ORACLES.csv` and `CONTRASTS.csv` trace exposure-specific cutoffs, achieved risk, first-hit counts, access and paired outcomes. [Runner](../experiments/ia_day_prior_mismatch.py) [Report](../results/pca_night_day_20261225T025421Z_ia/PRIOR_MISMATCH_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/i2_prior_mismatch_k97/)

## IA night and day representation and readout factorial (B1)

`BASELINE.csv` traces retained Gaussian KL and the population-centered moment changes by representation, target and sign. `CALIBRATION.csv` and `HOLD.csv` trace the frozen cutoffs and observed risk. `LOC.csv` and `SHAPE.csv` contain separate target outcomes. The three `PAIRED_*.csv` tables trace contrasts at fixed representation or fixed readout on the same cohorts. [Runner](../experiments/ia_day_readout_factorial.py) [Report](../results/pca_night_day_20261225T025421Z_ia/READOUT_FACTORIAL_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/b1_readout_factorial_k20/)

## IA night and day transform order and equivariance (F2)

`FRAMES.csv` traces FIT units and shrinkage. `EXACT_IDENTITIES.csv` and `EMPIRICAL_GAPS.csv` give score path checks on independent DEV_ALT bases. `CALIBRATION.csv` and `HOLD.csv` trace the composite cutoffs and observed risk by stratum. `OUTCOMES.csv` and `PAIRED.csv` trace the common generator KL within each stratum, first-hit counts and frame-minus-original contrasts. [Runner](../experiments/ia_day_equivariance.py) [Report](../results/pca_night_day_20261225T025421Z_ia/EQUIVARIANCE_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/f2_equivariance_k20/)

## IA night and day synthetic donor transport (P5)

`SOURCES.csv` identifies the independent synthetic donor and common FIT draw. `CROSS_SECTION.csv` and `SQUARE_DEPENDENCE.csv` record marginal quantiles and conditional lag diagnostics. `CALIBRATION.csv`, `HOLD.csv` and `OUTCOMES.csv` trace the strict composite cutoffs, stratum risks and first hits. `PAIRED.csv` gives within-rule RMS effects. `RESAMPLING.csv` traces block-minus-iid contrasts and changes in the RMS effect on the same donor. [Runner](../experiments/ia_day_donor_transport.py) [Report](../results/pca_night_day_20261225T025421Z_ia/DONOR_TRANSPORT_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/p5_donor_transport_k20/)

## IA night and day finite-shift angular information (Z1)

`ANGULAR_INFORMATION.csv` traces the exact raw KL, numerical angular KL and conditional radial term, the local Fisher ratio and the observed numerical discrepancies. `DESIGN.json` records the fixed-shift model and bounded Gauss–Legendre refinement. [Runner](../experiments/ia_day_angular_information.py) [Report](../results/pca_night_day_20261225T025421Z_ia/ANGULAR_INFORMATION_REPORT.md) [Diagnostic bundle](../results/pca_night_day_20261225T025421Z_ia/z1_angular_information/)

## IA night and day RMS mean self-attenuation (P6)

`NORMALIZER.csv` traces the fixed-center squared-divisor decomposition and `ATTENUATION.csv` records the corresponding size of the whitened shift. `CALIBRATION.csv` and `HOLD.csv` trace the matched RMS null cutoffs and risks. `OUTCOMES.csv`, `PAIRED.csv` and `EPISODE_CONTRASTS.csv` trace first hits, detection by offset and capped-loss contrasts by stratum and duration. [Runner](../experiments/ia_day_attenuation.py) [Report](../results/pca_night_day_20261225T025421Z_ia/SELF_ATTENUATION_REPORT.md) [Aggregate bundle](../results/pca_night_day_20261225T025421Z_ia/p6_self_attenuation_k20/)

## IA night and day aggregate figures (W0)

The figures use nominal alpha 0.05. `p2_risk_loss` joins each P2 capped-loss row to its matching HOLD risk from `OUTCOMES.csv` and `HOLD.csv`. The static G0 and G1 markers coincide in CLEAN and nearly coincide in the scaled stratum. `p2_paired_effects` uses `PAIRED.csv` for capped-loss contrasts and the matching HOLD rows for risk differences. `b1_target_families` uses `LOC.csv`, `SHAPE.csv` and `HOLD.csv` for the two target panels and their shared risk panel. [Renderer](../experiments/ia_day_figures.py) [P2 aggregate tables](../results/pca_night_day_20261225T025421Z_ia/p2_gaussian_k97/) [B1 aggregate tables](../results/pca_night_day_20261225T025421Z_ia/b1_readout_factorial_k20/) [PNG and PDF figures](../figures/pca_night_day_20261225T025421Z_ia/w0/)

## IA generation 2: C0, P7, R0, R1, E0

C0 ([report](../results/pca_night_day_20261225T025421Z_ia/CALIBRATION_VARIATION_REPORT.md)): `HOLD.csv` traces the risk ranges and exceedance shares, `CALIBRATION.csv` the binding stratum, `COMPONENTS.csv` and `DISPERSION.csv` the cutoff variation, `BETA_CONTROL.csv` the scalar control. Seed and sizes are in `DESIGN.json`. [Tables](../results/pca_night_day_20261225T025421Z_ia/c0_calibration_variation_k20/) [Runner](../experiments/ia_day_calibration_variation.py)

P7 ([report](../results/pca_night_day_20261225T025421Z_ia/CENTER_EFFECT_REPORT.md)): `PAIRED.csv` and `HOLD.csv` trace the centring contrasts and attained risks, `CENTERS.csv` and `FIT.csv` the fitted references, `CALIBRATION.csv` the cutoffs. Seed and sizes are in `DESIGN.json`. [Tables](../results/pca_night_day_20261225T025421Z_ia/p7_center_effect_k20/) [Runner](../experiments/ia_day_center_effect.py)

R0 ([report](../results/pca_night_day_20261225T025421Z_ia/SCORE_RISK_REPORT.md)): `GAUSSIAN_MOMENTS.csv` traces the conditional moments, `IDENTITIES.csv` the exact checks, `STUDENT_MOMENTS.csv` the GARCH-t7 cell, `diagnostic_seed_2026122599/` the one diagnostic draw. Seed and sizes are in `DESIGN.json`. [Tables](../results/pca_night_day_20261225T025421Z_ia/r0_score_risk_k20/) [Runner](../experiments/ia_day_score_risk.py)

R1 ([report](../results/pca_night_day_20261225T025421Z_ia/VARIANCE_SCORE_REPORT.md)): `CALIBRATION.csv` traces the binding strata and cutoffs, `HOLD.csv` the attained risks, `PAIRED.csv` the contrasts. Seed and sizes are in `DESIGN.json`. [Tables](../results/pca_night_day_20261225T025421Z_ia/r1_variance_score_k20/) [Runner](../experiments/ia_day_variance_score.py)

E0 ([report](../results/pca_night_day_20261225T025421Z_ia/EVIDENCE_REPORT.md)): `HOLD.csv` traces the crossing risks, `PAIRED.csv` the contrasts, `OUTCOMES.csv` the early and missed counts. Seed and sizes are in `DESIGN.json`. [Tables](../results/pca_night_day_20261225T025421Z_ia/e0_evidence_k20/) [Runner](../experiments/ia_day_evidence.py)

## IA per-background variance-aware calibration (I01)

`DESIGN.json` records the synthetic worlds, independent role seeds, R1 formula and first-hit endpoint. `CALIBRATION.csv` records the binding null stratum and strict cutoff for each background, arm and nominal level. `HOLD.csv` gives attained risks, `OUTCOMES.csv` gives first-hit categories and `PAIRED.csv` gives paired base contrasts. `CAUSALITY.csv` traces the perturbation check, `METRIC.csv` traces the metric diagnostics and `PROFILE.csv` and `COST.csv` record runtimes. [Runner](../experiments/dec26_ia_i01.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i01.md) [Aggregate tables](../results/dec26_ia/i01_r1_background_k20/)

## IA diagonal covariance comparator (I02)

The runner's `--diagonal` mode adds the diagonal of the historical R1 shrunk covariance on shared paths. `DESIGN.json` records the fresh cohort seed and metric formula. `CALIBRATION.csv` and `HOLD.csv` trace the strict within-family cutoffs and attained risks. `OUTCOMES.csv` traces first hits, and `PAIRED.csv` traces diagonal minus identity and full minus diagonal alongside the baseline contrasts. `CAUSALITY.csv`, `METRIC.csv`, `PROFILE.csv` and `COST.csv` preserve the prefix, metric and runtime diagnostics. [Runner](../experiments/dec26_ia_i01.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i02.md) [Aggregate tables](../results/dec26_ia/i02_diagonal_k20/)

## IA coefficient and penalty attribution (I03)

`DESIGN.json` declares the two predictable coefficients, two penalty matrices and staged shrink-and-cap arm. `IDENTITIES.csv` traces equivalence to the original R1 corners and equality of the linear term in each fixed-coefficient contrast. `CAUSALITY.csv` traces the prefix checks. `CALIBRATION.csv` and `HOLD.csv` record strict cutoffs and attained risks. `OUTCOMES.csv` gives first-hit categories, `PAIRED.csv` gives the factorial and staged contrasts, and `PROFILE.csv` and `COST.csv` record timings. [Runner](../experiments/dec26_ia_i03.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i03.md) [Aggregate tables](../results/dec26_ia/i03_attribution_k20/)

## IA selected GARCH-t7 covariance comparison at K97 (I04)

The runner's `--selected` mode fixes the K97 family and three deployable arms. `DESIGN.json` records that selection and the fresh seed. `CALIBRATION.csv` and `HOLD.csv` record within-family cutoffs and attained risks. `OUTCOMES.csv` and `PAIRED.csv` preserve first hits and the full-minus-diagonal comparison. `PROFILE.csv` and `COST.csv` trace the selected workload. `unrestricted_dev_profile/` contains the preceding four-arm, three-family profile, which stopped before CAL. [Runner](../experiments/dec26_ia_i01.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i04.md) [Aggregate tables](../results/dec26_ia/i04_selected_garch_k97/)

## IA covariance exposure to the injected mean (I05)

`DESIGN.json` declares the common coefficient and observed rows, privileged shift-removed historical state, and persistent and 32-day episodes. `CHECKS.csv` traces common null paths, historical R1 identities and causal prefixes. `PENALTY.csv` records signed quadratic differences on DEV. `CALIBRATION.csv`, `HOLD.csv`, `OUTCOMES.csv` and `PAIRED.csv` trace common null thresholds and matched first-hit contrasts, including before-offset recall. [Runner](../experiments/dec26_ia_i05.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i05.md) [Aggregate tables](../results/dec26_ia/i05_covariance_exposure_k20/)
## IA bounded evidence with a fitted or biased centre (I08)

`DESIGN.json` declares a shared frozen map, distinct FIT, CAL, HOLD and ALT roles, and the known, fitted and deliberately offset centre arms. `CENTRES.csv` traces the frozen offsets, `CALIBRATION.csv` traces numeric and empirical thresholds, and `HOLD.csv` records attained risk by stratum and reading. `OUTCOMES.csv` and `PAIRED.csv` trace signed first hits and contrasts at common nominal levels. The Page maximum has only an empirical threshold. [Runner](../experiments/dec26_ia_i08.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i08.md) [Aggregate tables](../results/dec26_ia/i08_fitted_centre_k20/)
## IA conservative raw-tanh centre correction (I09)

`DESIGN.json` traces the exact known-sigma Gaussian FIT radius, raw coefficient, alpha and delta budget, and fixed start mixture. `HOLD.csv` traces total null risk, FIT noncoverage and crossings on covered FIT draws. `OUTCOMES.csv` traces the signed first-hit partition, recall and capped loss, and `PAIRED.csv` compares the corrected and uncorrected fitted-centre arms on common bases. [Runner](../experiments/dec26_ia_i09.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i09.md) [Aggregate tables](../results/dec26_ia/i09_centre_ball_k20/)
## IA calibration tolerance ranks (I06)

`DESIGN.json` declares a fixed DYNAMIC_G0 score, crossed FIT and CAL, nested cohort sizes and strict alarms. `RANKS.csv` traces single-stratum calibration tails and the infeasible CAL256 edge. `CALIBRATION.csv` and `HOLD.csv` trace the maximum of the two frozen stratum cutoffs and the attained risks. `OUTCOMES.csv` and `PAIRED.csv` trace power and first-hit losses at common nominal levels. [Runner](../experiments/dec26_ia_i06.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i06.md) [Aggregate tables](../results/dec26_ia/i06_tolerance_ranks_k20/)
## IA calibration-conditional replication (I07)

The `--conditional-replication` mode of the I06 runner scores fresh crossed FIT/CAL panels on common HOLD and ALT bases. `RANKS.csv`, `CALIBRATION.csv` and `HOLD.csv` trace the theoretical tails, cutoffs and observed risks. `OUTCOMES.csv` and `PAIRED.csv` trace power and first hits. `CONDITIONAL.csv` joins within-FIT risk dispersion, pointwise interval categories and paired power differences over CAL panels. [Runner](../experiments/dec26_ia_i06.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i07.md) [Aggregate tables](../results/dec26_ia/i07_conditional_risk_k20/)
## IA matched-factor sequential aggregation (I11)

`DESIGN.json` declares the common known-centre E0 factor and the 311-day monitoring clock. `CALIBRATION.csv` traces analytical mixture and SR thresholds and strict empirical cutoffs. `HOLD.csv` separates finite-horizon risk, the SR-only theoretical ARL lower endpoint and truncated null monitoring length. `OUTCOMES.csv` and `PAIRED.csv` trace signed first hits and power contrasts. [Runner](../experiments/dec26_ia_i11.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i11.md) [Aggregate tables](../results/dec26_ia/i11_sequential_aggregation_k20/)
## IA spending across early and late onsets (I12)

`DESIGN.json` traces the common known-centre E0 factor and two prespecified raw-shift onset days. `SCHEDULES.csv` records fixed, uniform and geometric weights on the frozen grid. `HOLD.csv` traces attained risk at the common analytic bound. `OUTCOMES.csv` and `PAIRED.csv` trace the signed first-hit categories, onset-specific power and the paired change in the geometric-minus-uniform effect. [Runner](../experiments/dec26_ia_i12.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i12.md) [Aggregate tables](../results/dec26_ia/i12_onset_sensitivity_k20/)
## IA repeated alarms and refractory period (I13)

`DESIGN.json` traces the first-only product, the repeated policy with a 16-day refractory period, geometric alpha spending and two finite raw-shift episodes. `HOLD.csv` traces null crossing risk and alarm burden. `FIRST_HIT.csv`, `BURDEN.csv`, `EPISODES.csv` and `PAIRED.csv` trace distinct ALT endpoints and whole-policy contrasts. [Runner](../experiments/dec26_ia_i13.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i13.md) [Aggregate tables](../results/dec26_ia/i13_repeated_alarms_k20/)
## IA conditional-symmetry failure controls (I10)

`DESIGN.json` traces scalar known-centre factor readings on IID fair signs, an IID zero-mean skewed law and a stationary Markov sign chain. `LAW.csv` traces exact moments, particularly the two lag-conditioned Markov branches. `HOLD.csv` traces finite-horizon crossing counts at the common numeric threshold, and `MOMENTS.csv` traces independent-base summaries and descriptive conditional moments. [Runner](../experiments/dec26_ia_i10.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i10.md) [Aggregate tables](../results/dec26_ia/i10_symmetry_controls_scalar/)
## IA calibration under an unknown background (I14)

`DESIGN.json` traces one shared Gaussian FIT and unchanged R1 score. `GATE.csv` traces the frozen 64-day classifier and DEV offsets, and `CALIBRATION.csv` traces independent calibration of the broad, gated and known-family thresholds. `HOLD.csv` traces attained risk by family and stratum. `OUTCOMES.csv` and `PAIRED.csv` trace signed first hits and power contrasts at common nominal levels. [Runner](../experiments/dec26_ia_i14.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i14.md) [Aggregate tables](../results/dec26_ia/i14_unknown_background_k20/)

## IA estimated Schur market residual (I15)

`DESIGN.json` traces the causal 64-day covariance fit and four frozen monitor arms. `CALIBRATION.csv` traces strict cutoffs from independent CAL maxima, and `HOLD.csv` traces attained risk by null stratum. `SCHUR.csv` traces prefix diagnostics, the offline population split and the information in the deployed direction. `OUTCOMES.csv` and `PAIRED.csv` trace signed first hits and paired capped-loss and useful-recall contrasts. [Runner](../experiments/dec26_ia_i15.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i15.md) [Aggregate tables](../results/dec26_ia/i15_estimated_schur_k20/)

## IA R1 across fresh factor-rank and eigengap worlds (I16)

`DESIGN.json` records the world and role seeds, the paired population spectra and equal-information shift rules. `SPECTRUM.csv` traces population and fitted eigengaps. `CALIBRATION.csv` and `HOLD.csv` trace strict cutoffs and attained risk by world, spectrum and arm. `OUTCOMES.csv` and `PAIRED.csv` trace first hits and within-world full-minus-diagonal effects at common nominal levels. [Runner](../experiments/dec26_ia_i16.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i16.md) [Aggregate tables](../results/dec26_ia/i16_factor_rank_k20/)

## IA centred observations and fitted AR innovations (I17)

`DESIGN.json` traces shared latent paths and separate observed and innovation shift constructions. `FIT.csv` traces the frozen coefficient and scales. `INFORMATION.csv` traces offline Gaussian path information by shift location and coefficient. `CALIBRATION.csv` and `HOLD.csv` trace cutoffs and attained risk, and `OUTCOMES.csv` and `PAIRED.csv` trace first hits and the filtering-by-score contrasts. [Runner](../experiments/dec26_ia_i17.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i17.md) [Aggregate tables](../results/dec26_ia/i17_fitted_innovations_k20/)

## IA off-design scale schedules (I18)

`DESIGN.json` and `SCHEDULE.csv` trace the six raw scale schedules, keyed support and timing, and common raw shift. `CALIBRATION.csv` and `HOLD.csv` trace frozen reference cutoffs and attained risks. `INFORMATION.csv` traces offline Gaussian path information, and `OUTCOMES.csv` and `PAIRED.csv` trace first hits and paired arm, schedule and pulse-timing effects. [Runner](../experiments/dec26_ia_i18.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i18.md) [Aggregate tables](../results/dec26_ia/i18_off_design_scale_k20/)

## IA before-offset detection in short episodes (I19)

`DESIGN.json` traces identical raw shift amplitude and shared paths over episodes of 32, 64 and 125 days. `CALIBRATION.csv` traces the common duration-independent cutoffs. `HOLD.csv` traces attained epoch risk and shift-free first hits in each episode window. `OUTCOMES.csv` and `PAIRED.csv` trace detection before the signal ends, historical useful recall, capped loss and paired arm and duration effects. [Runner](../experiments/dec26_ia_i19.py) [Report](../prompts/wrapups/wrapup-dec26-ia-i19.md) [Aggregate tables](../results/dec26_ia/i19_short_episodes_k20/)

## IA fresh risk and power of three frozen R1 arms (IA-RISK)

`DESIGN.json` records the fixed arms, separate cohort roles and the strong raw-fixed shift. The DEV and full profiles trace the workload gate. `CALIBRATION.csv` and `HOLD.csv` trace independent composite cutoffs and attained epoch risk. `OUTCOMES.csv` and `PAIRED.csv` trace first hits, capped loss, useful recall and paired risk and power differences at two nominal levels. [Runner](../experiments/dec26_ia_risk.py) [Report](../prompts/wrapups/wrapup-dec26-ia-risk.md) [Aggregate tables](../results/dec26_ia/ia_risk_final_k20/)

## IA covariance-prefix boundary for market conditioning (IA-SCHUR)

`DESIGN.json` records the covariance-step schedules, common score centre and jointly calibrated banks. DEV and full `PROFILE` tables trace the gate. `CALIBRATION.csv` and `HOLD.csv` trace the strict composite cutoffs and attained null risk. `INFORMATION.csv` traces the piecewise Gaussian split and fixed and rolling deployed directions with shifted and unshifted histories. `OUTCOMES.csv` and `PAIRED.csv` trace first hits, capped loss and paired risk and power differences. [Runner](../experiments/dec26_ia_schur.py) [Report](../prompts/wrapups/wrapup-dec26-ia-schur.md) [Aggregate tables](../results/dec26_ia/ia_schur_final_k20/)

## IA projected centre uncertainty and two-sided evidence (IA-CENTER)

`DESIGN.json` records the frozen coefficients, role streams, complete-capital mixture and historical one-sided comparison. `CONSTANTS.csv` and the DEV and full profile tables trace the theoretical multipliers and workload gate. `HOLD.csv` traces unconditional and FIT-conditional alarm risk and coverage. `OUTCOMES.csv` and `PAIRED.csv` trace signed first hits, capped loss, useful recall and paired risk and power contrasts at the common threshold. [Runner](../experiments/dec26_ia_center.py) [Report](../prompts/wrapups/wrapup-dec26-ia-center.md) [Aggregate tables](../results/dec26_ia/ia_center_final_k20/)

## IA matched IID reference reservoir (IA-PAIR)

`DESIGN.json` records the two IID populations, eligible claims, spent reference vectors and exhaustion rule. `LAW.csv` traces the factor-two Gaussian information cost. DEV and full profiles trace the workload gate. `HOLD.csv` records observed risk for matched references, the centre-based baselines and the separate shifted-reference failure control. `OUTCOMES.csv` and `PAIRED.csv` trace signed detection, capped loss, useful delay and paired contrasts. [Runner](../experiments/dec26_ia_pair.py) [Report](../prompts/wrapups/wrapup-dec26-ia-pair.md) [Aggregate tables](../results/dec26_ia/ia_pair_final_k20/)

## IA Article C evidence export (I24)

`EVIDENCE.csv` preserves cohort denominators, endpoints and source table and line references for I02, IA-RISK, IA-SCHUR, I19, IA-CENTER and IA-PAIR. The R1 and Schur market figures use the displayed arms' observed HOLD risk and ALT recall and capped loss at the original thresholds. [Matrix](../results/dec26_ia/i24_evidence/EVIDENCE.csv) [Figures](../figures/dec26_ia/i24_evidence/) [Runner](../experiments/dec26_ia_i24.py) [Article synthesis](sections/dec26_ia_evidence.md) [Report](../prompts/wrapups/wrapup-dec26-ia-i24.md)

## IA window response and reference memory (C04)

`CLOCK.csv`, `LANDMARKS.csv` and `RESPONSE.csv` trace the member clocks, analytic mean contrast and covariance trace. The separate `CUTOFFS.csv` and `HOLD.csv` tables trace independently chosen strict thresholds and attained risk. `OUTCOMES.csv`, `ESTIMATES.csv` and `PAIRED.csv` trace signed first hits, capped loss and detections through each episode offset. [Runner](../experiments/dec27_ia_c04.py) [Scientific report](sections/dec27_ia_c04.md) [Wrapup](../prompts/wrapups/wrapup-dec27-ia-c04.md) [Aggregates](../results/dec27_ia/c04_window_pilot/)

## IA simultaneous covariance and mean step (C05)

`DESIGN.json` traces the day-126 step and the two CAL scopes. `CALIBRATION.csv` and `HOLD.csv` trace the scope-specific strict cutoffs, binding schedules and attained risk. `OUTCOMES.csv` and `PAIRED.csv` retain the sign-resolved prealarms and first hits, and `INFORMATION.csv` reports the separate generator-side diagnostic. [Runner](../experiments/dec27_ia_c05.py) [Scientific report](sections/dec27_ia_c05.md) [Wrapup](../prompts/wrapups/wrapup-dec27-ia-c05.md) [Aggregates](../results/dec27_ia/c05_synchronous_pilot/)

## IA scored bridge fixture and peer metadata (C09)

`inputs.csv` and `scores.csv` retain the ordered toy paths and scores with validity. The manifest binds the generator, C02 scoring code and analytical day-65 checks. The report pins the peer bridge metadata, CAL seal and HOLD denominators. [Generator](../experiments/dec27_ia_c09.py) [Report](sections/dec27_ia_c09.md) [Wrapup](../prompts/wrapups/wrapup-dec27-ia-c09.md) [Toy fixture](../results/dec27_ia/c09_bridge_fixture/)

## IA lagged Schur adaptation (C06)

`DESIGN.json` traces lagged fit availability and the frozen comparison. `CAL.csv` and `HOLD.csv` trace the strict composite cutoffs and attained risk. `INFORMATION.csv` traces coefficient error and projected information for shifted and unshifted histories. `OUTCOMES.csv` and `PAIRED.csv` trace risk-linked contrasts, prealarms and sign-resolved detections. [Runner](../experiments/dec27_ia_c06.py) [Scientific report](sections/dec27_ia_c06.md) [Wrapup](../prompts/wrapups/wrapup-dec27-ia-c06.md) [Aggregates](../results/dec27_ia/c06_lagged_pilot/)

## IA finite-prior direction bank (C07)

`DESIGN.json` and `GEOMETRY.csv` bind the onset and whitening inputs. `PROFILE.csv` and `GATE.csv` retain the pilot gate, with separate standalone DEV artifacts. `CUTOFFS.csv` and `HOLD.csv` retain the empirical cutoffs, prealarms and attained risk. `SELECTIONS.csv` preserves signed direction membership. `OUTCOMES.csv`, `ESTIMATES.csv` and `PAIRED.csv` retain signed and pooled denominators and base-paired contrasts. [Runner](../experiments/dec27_ia_c07_run.py) [Scientific report](sections/dec27_ia_c07_pilot.md) [Wrapup](../prompts/wrapups/wrapup-dec27-ia-c07-run.md) [Aggregates](../results/dec27_ia/c07_finite_prior_pilot/)

## IA author-source kernel scan (C08)

The exact binary fixture and direct Gaussian test trace the author normalization, fixed reference indices and both monitored outputs. [NumPy score](../jepadrift/monitors/online_kernel_cusum.py) [Fixtures](../tests/test_online_kernel_cusum.py) [Provenance and scope](sections/dec27_ia_c08.md) [Wrapup](../prompts/wrapups/wrapup-dec27-ia-c08.md)

## IA simultaneous projected-centre corrections (C10)

The fixtures trace the IA-CENTER single-direction limit, general known-covariance half-widths and ellipsoid, and the complete sign, direction and start capital. The regression fixtures trace the unsigned start boundary and direct survival tails. [Implementation](../experiments/dec27_ia_c10.py) [Fixtures](../tests/test_dec27_ia_c10.py) [Assumptions and scope](sections/dec27_ia_c10.md) [Wrapup](../prompts/wrapups/wrapup-dec27-ia-c10.md)

## IA exact K239 R1 workload (C12)

`DESIGN.json` binds the I04 design and width extension. `SETUP.csv` and `CAUSALITY.csv` record FIT setup and future-perturbation checks. `PROFILE.csv` and `COST.csv` retain the measured role and operator times. `PROJECTION.csv` and `SUMMARY.csv` trace the separate final-role workloads and the observed peak RSS. [Profile driver](../experiments/dec26_ia_c12.py) [Fixtures](../tests/test_dec26_ia_c12.py) [Profile report](sections/dec27_ia_c12_profile.md) [DEV tables](../results/dec27_ia/c12_k239_dev_profile/)

`CALIBRATION.csv` and `HOLD.csv` retain the frozen composite cutoffs, independent false-alarm risks and the first-hit classes. `SIGNED.csv`, `OUTCOMES.csv` and `PAIRED.csv` preserve sign, base and pooled denominators and all full-versus-diagonal contrasts. `RESOURCES.csv` and `COST.csv` trace measured time and memory. [Pilot driver](../experiments/dec26_ia_c12_pilot.py) [Pilot report](sections/dec27_ia_c12_pilot.md) [Pilot tables](../results/dec27_ia/c12_k239_pilot/)

## IA information-access diagnostic (C13)

`DESIGN.json`, `GEOMETRY.csv` and `INPUTS.csv` bind the existing C07 keys and access assumptions. `REFERENCE.csv` traces the exact expectation and closing onset cost. `ARMS.csv` and `CONTRASTS.csv` retain signed and base-average log-capital changes and the working increment sums. [Runner](../experiments/dec27_ia_c13_dev.py) [Report](sections/dec27_ia_c13_dev.md) [DEV tables](../results/dec27_ia/c13_dev_access_ladder/)

## IA calibration scope and noise families (C14)

`DESIGN.json` binds the common FIT, the C02 code hash, fresh role keys and the frozen CAL grid. `PROFILE.csv` traces the DEV references and projected sizes and times by final role, background and stratum. [Runner](../experiments/dec27_ia_c14_calibration_scope.py) [Profile report](sections/dec27_ia_c14_profile.md) [DEV tables](../results/dec27_ia/c14_calibration_scope_profile/)

`CALIBRATION.csv` retains strict CAL ranks, cell cutoffs and all binding cells. `HOLD.csv` and `ALT.csv` preserve observed risk and first hits with their original base and sign denominators. The scope and ordering tables trace paired calibration-scope effects and descriptive arm orders. [Pilot report](sections/dec27_ia_c14_pilot.md) [Pilot tables](../results/dec27_ia/c14_calibration_scope_pilot/)

## IA Article C detector evidence (C19)

`EVIDENCE.csv` retains source pins, timing and privileges, HOLD counts, signed first-hit denominators, and empirical risk and outcome measures for C05, C14 and B03. The two figures draw their points and intervals from the matrix. [Matrix](../results/dec27_ia/c19_evidence/EVIDENCE.csv) [Figures](../figures/dec27_ia/c19_evidence/) [Exporter](../experiments/dec27_ia_c19.py) [Article section](sections/dec27_ia_c19.md) [Wrapup](../prompts/wrapups/wrapup-dec27-ia-c19.md)

## IA physical RMS and fixed Schur factorial (C15)

`DESIGN.json` binds the fresh role keys, fixed FIT centre, causal RMS and nuisance clock. `CENTRE.csv` traces the C05 prefix-centre replay and the current centre configuration. `PROFILE.csv` retains the separate DEV-based CAL, HOLD and ALT projections. [Runner](../experiments/dec27_ia_c15.py) [Profile report](sections/dec27_ia_c15_profile.md) [DEV tables](../results/dec27_ia/c15_rms_schur_profile/) [Wrapup](../prompts/wrapups/wrapup-dec27-ia-c15-profile.md)

`CALIBRATION.csv` retains the four composite cutoffs and binding schedules. `HOLD.csv` and `OUTCOMES.csv` trace the observed arm risks and signed first-hit counts. The paired tables preserve risk, recall and capped-loss interaction estimates with all four contributing totals. [Pilot report](sections/dec27_ia_c15_pilot.md) [Pilot tables](../results/dec27_ia/c15_rms_schur_pilot/) [Pilot wrapup](../prompts/wrapups/wrapup-dec27-ia-c15-pilot.md)

## IA reference dependence and budget (C11)

`EXACT.csv` traces the two-day capital expectations and `INFORMATION.csv` holds the full Gaussian trajectory comparisons. `DEV_COST.csv` and `PROFILE.csv` record distinct reference draws, uses and role-specific projected workloads. The seal binds the reviewed profile to the frozen design. [Runner](../experiments/dec27_ia_c11.py) [DEV report](sections/dec27_ia_c11_profile.md) [DEV tables](../results/dec27_ia/c11_reference_dependence_profile/) [Wrapup](../prompts/wrapups/wrapup-dec27-ia-c11-profile.md)

`CALIBRATION.csv` identifies the separate empirical and fresh analytic readings. The HOLD and ALT first-hit tables preserve the independent bases and both injected signs. `PAIRED.csv` traces the conditional risk and outcome contrasts, and `COST.csv` counts distinct vectors and scheduled reads. [Pilot report](sections/dec27_ia_c11_pilot.md) [Pilot tables](../results/dec27_ia/c11_reference_dependence_pilot/) [Pilot wrapup](../prompts/wrapups/wrapup-dec27-ia-c11-pilot.md)

## IA finite-window Gaussian oracle (C16)

`DESIGN.json` binds the known Gaussian law, both amplitude scopes, the FIT-only residual coefficient rule and C04 member clocks. `PROFILE.csv`, `PROJECTION.csv` and `RUN.json` trace the DEV-based work and carry the reviewed fingerprint. [Runner](../experiments/dec27_ia_c16.py) [DEV report](sections/dec27_ia_c16_profile.md) [DEV tables](../results/dec27_ia/c16_gaussian_oracle_profile/) [Wrapup](../prompts/wrapups/wrapup-dec27-ia-c16-profile.md)

`INFORMATION.csv` and the analytic window tables trace exact path and local contrast information. `HOLD.csv`, `OUTCOMES.csv` and `PAIRED.csv` retain the attained risks, signed denominators and fitted-residual effects. `ORACLE.csv` records privileged likelihood diagnostics by onset and sign access. [Pilot report](sections/dec27_ia_c16_pilot.md) [Pilot tables](../results/dec27_ia/c16_gaussian_oracle_pilot/) [Pilot wrapup](../prompts/wrapups/wrapup-dec27-ia-c16-pilot.md)

## IA conditional Bernoulli crossing horizons (C18)

`CAPITAL.csv` records start-mixture deposits and SR capital. `CUTOFFS.csv` and `HOLD.csv` separate lifetime, epoch and uncapped ARL readings and their attained risks. `LONG_HOLD.csv` retains first events, censoring and path-day exposure. `OUTCOMES.csv` and `PAIRED.csv` preserve the signed and paired denominators. [Runner](../experiments/dec27_ia_c18.py) [Report](sections/dec27_ia_c18.md) [DEV profile](../results/dec27_ia/c18_bernoulli_horizons_profile/) [Pilot tables](../results/dec27_ia/c18_bernoulli_horizons/) [Wrapup](../prompts/wrapups/wrapup-dec27-ia-c18.md)

## IA matched private rescue channel (C17)

`CALIBRATION.csv`, `SEARCH_COST.csv` and `HOLD_PAIRED.csv` locate the joint maximum's null search cost at matched thresholds. `OUTCOMES.csv`, `PAIRED.csv` and the HOLD and ALT first-hit tables preserve signed and paired denominators under the before-offset rule. `COST.csv` records the independent reference budget. [Runner](../experiments/dec27_ia_c17.py) [Report](sections/dec27_ia_c17.md) [DEV profile](../results/dec27_ia/c17_private_rescue_profile/) [Pilot tables](../results/dec27_ia/c17_private_rescue/) [Wrapup](../prompts/wrapups/wrapup-dec27-ia-c17.md)

## IA C08 empirical operating points (F28-I01)

`FIT.csv` records the frozen C08 bandwidth, reference budget and active clock. `CALIBRATION.csv`, `HOLD.csv` and `HOLD_PAIRED.csv` trace the strict empirical operating points. `OUTCOMES.csv` and `PAIRED.csv` retain the signed and pooled first-hit endpoints. `READY.json` binds the L4 typed contract to the source, FIT, reviewed DEV profile and aggregate outputs. [Runner](../experiments/dec28_ia_f28_i01.py) [Report](sections/dec28_ia_f28_i01.md) [DEV profile](../results/dec28_ia/f28_i01_c08_profile/) [Pilot tables](../results/dec28_ia/f28_i01_c08_pilot/) [Wrapup](../prompts/wrapups/wrapup-dec28-ia-f28-i01.md)

## IA joint-channel tail units and member allocation (F28-I04)

`SCORE_FIT.csv`, `CALIBRATION.csv`, `RAW_CUTOFFS.csv` and `SEAL.json` trace the independent null map and frozen strict thresholds. `HOLD.csv`, `HOLD_TIES.csv` and `HOLD_PAIRED.csv` preserve attained risk and finite-resolution diagnostics. `OUTCOMES.csv` and `PAIRED.csv` preserve signed and pooled detection counts, prealarms, capped delay and attained risk. `READY.json` identifies the portable kernel and its epoch contract. [Kernel](../jepadrift/monitors/epoch_tail_bank.py) [Runner](../experiments/dec28_ia_f28_i04.py) [Report](sections/dec28_ia_f28_i04.md) [DEV profile](../results/dec28_ia/f28_i04_tail_bank_profile/) [Pilot tables](../results/dec28_ia/f28_i04_tail_bank_pilot/) [Wrapup](../prompts/wrapups/wrapup-dec28-ia-f28-i04.md)

## IA RMS and Schur on fresh frames (F28-I03)

`FRAMES.csv` binds each frame, FIT, map and shift independently. `CALIBRATION.csv`, `HOLD.csv`, `HOLD_CONTRASTS.csv` and `HOLD_SCOPE.csv` retain the strict broad and subset operating points, paired null contrasts and attained risks. `OUTCOMES.csv`, `ALT_CONTRASTS.csv`, `ALT_SCOPE.csv` and `DURATION.csv` retain both signs, durations, prealarms, capped losses and paired effects. `SIGNAL.csv` reports delivered shift in static G0 units and generator-truth KL separately. [Runner](../experiments/dec28_ia_f28_i03.py) [Report](sections/dec28_ia_f28_i03.md) [DEV profile](../results/dec28_ia/f28_i03_rms_schur_profile/) [Pilot tables](../results/dec28_ia/f28_i03_rms_schur_pilot/) [Wrapup](../prompts/wrapups/wrapup-dec28-ia-f28-i03.md)

## IA finite prior with estimated null geometry (F28-I05)

`GEOMETRY.csv` and `TARGETS.csv` identify the frozen maps, true Gaussian KL and signed prior coverage. `CUTOFFS.csv`, `CAL_RULES.json` and `HOLD.csv` connect the strict independent calibration to attained risks. `OUTCOMES.csv` retains first-hit counts, prealarms, capped loss and conditional delay by sign and access scope. `PAIRED_MAIN.csv` compares the two fitted-bank sizes, and `PAIRED_ACCESS.csv` records the separately labeled known-null contrasts. [Runner](../experiments/dec28_ia_f28_i05.py) [Report](sections/dec28_ia_f28_i05.md) [DEV profile](../results/dec28_ia/f28_i05_finite_prior_profile/) [Pilot tables](../results/dec28_ia/f28_i05_finite_prior_pilot/) [Wrapup](../prompts/wrapups/wrapup-dec28-ia-f28-i05.md)

## IA bounded odd-feature capital (F28-I06)

`WITNESS.csv` and `CAPITAL.csv` trace the conditional reflection means and complete unit-capital accounting. `CALIBRATION.csv`, `SEAL.json`, `CAL_MAXIMA.csv`, `HOLD.csv` and `HOLD_MAXIMA.csv` distinguish the lifetime and epoch rules with the maximum atoms and attained risks. `HOLD_PAIRED.csv`, `OUTCOMES.csv` and `PAIRED.csv` retain the first-hit clock, prealarms, signed counts and paired results. [Kernel](../jepadrift/monitors/odd_feature_bet.py) [Runner](../experiments/dec28_ia_f28_i06.py) [Report](sections/dec28_ia_f28_i06.md) [DEV profile](../results/dec28_ia/f28_i06_odd_factor_profile/) [Pilot tables](../results/dec28_ia/f28_i06_odd_factor_pilot/) [Wrapup](../prompts/wrapups/wrapup-dec28-ia-f28-i06.md)

## IA conditional-symmetry boundary (F28-I07)

`WITNESS.csv`, `INFORMATION.csv` and `SCOPES.csv` preserve the reflection and mean-zero controls, equal conditional Gaussian KL and procedure-specific validity. `FIT.csv`, `RESPONSE.csv` and `SEAL.json` bind the estimated center and the clock to the strict CAL rules. `HOLD.csv`, `OUTCOMES.csv` and `PAIRED.csv` retain the attained risks, signed counts, prealarms and loss contrasts at matched innovation information. [Runner](../experiments/dec28_ia_f28_i07.py) [Report](sections/dec28_ia_f28_i07.md) [DEV profile](../results/dec28_ia/f28_i07_conditional_boundary_profile/) [Pilot tables](../results/dec28_ia/f28_i07_conditional_boundary_pilot/) [Wrapup](../prompts/wrapups/wrapup-dec28-ia-f28-i07.md)

## IA useful-window information (F28-I09)

`INFORMATION.csv` reconciles cumulative raw Gaussian KL at onset, the last useful day and full follow-up using the pinned C16 and B12 sources. The report traces the different matching endpoints and summarizes the corresponding attained risks and capped loss. [Endpoint audit](../results/dec28_ia/f28_i09_useful_window/INFORMATION.csv) [Report](sections/dec28_ia_f28_i09.md) [Wrapup](../prompts/wrapups/wrapup-dec28-ia-f28-i09.md)

## IA independent local bridge review (F28-I10)

`SIGN_RISK.csv` traces selected signed ALT counts, base-any and sign-average HOLD risk, useful endpoints and capped loss to the frozen B03 tables. The report traces B07 interactions to the four sealed B03 terms and records the local scope of I21. [Selected rows](../results/dec28_ia/f28_i10_bridge_review/SIGN_RISK.csv) [Report](sections/dec28_ia_f28_i10.md) [Wrapup](../prompts/wrapups/wrapup-dec28-ia-f28-i10.md)

## IA manuscript fragment (F28-I14)

The fragment traces selected empirical operating points to the reviewed experiment reports and their signed tables. It links the exact analytic assumptions and useful-window KL accounting. [Fragment](sections/dec28_ia_f28_i14.md) [Wrapup](../prompts/wrapups/wrapup-dec28-ia-f28-i14.md)

## IA nuisance–target identifiability (F28-I12)

`GAUSSIAN_LAWS.csv` records the exact overlapping private-variance and nuisance laws and the distinct common covariance case. The audit traces the hybrid and type-blind target dictionaries and their access to committed source. [Exact laws](../results/dec28_ia/f28_i12_identifiability/GAUSSIAN_LAWS.csv) [Audit](sections/dec28_ia_f28_i12.md) [Wrapup](../prompts/wrapups/wrapup-dec28-ia-f28-i12.md)

## IA C08 calibration transport and equal-moment alternative (F28-I02)

`MOMENTS.csv` traces the exact AR covariance and innovation mixture. `CALIBRATION.csv`, `HOLD.csv` and `HOLD_PAIRED.csv` distinguish matched AR calibration, the IID sanity panel and descriptive cutoff transport. `OUTCOMES.csv` and `PAIRED.csv` preserve both orientations, prealarms, useful and late counts, capped loss and conditional delay. [Runner](../experiments/dec28_ia_f28_i02.py) [Report](sections/dec28_ia_f28_i02.md) [Wrapup](../prompts/wrapups/wrapup-dec28-ia-f28-i02.md)

## IA historical finance readiness

The access manifest records source provenance, the bounded-reader and rights gates, the proposed calendar and the blocked readiness decision. The report traces historical D1 exposure to the existing aggregates and specifies unexecuted historical and shadow protocols. [Manifest](manifests/FINANCE_ACCESS_MANIFEST.json) [Report](sections/dec28_ia_finance_readiness.md) [Wrapup](../prompts/wrapups/wrapup-dec28-ia-fin-ready.md)

## IA covariance rotation after causal RMS (F28-I13)

`INFORMATION.csv` traces the common raw shift and frame-specific generator-law KL. `GEOMETRY.csv` traces the raw, static-map and conditional post-RMS covariance changes. `CALIBRATION.csv`, `HOLD.csv`, `OUTCOMES.csv` and `PAIRED.csv` preserve the matched calibration scopes, attained risks, both orientations and the rotation-by-metric loss contrast. [Runner](../experiments/dec28_ia_f28_i13.py) [Report](sections/dec28_ia_f28_i13.md) [Wrapup](../prompts/wrapups/wrapup-dec28-ia-f28-i13.md)

## IA bounded D3 reader preparation

The preparation record traces the proposed role ranges and synthetic offset qualification. The report records historical reader scope and the remaining native admission gates. [Record](manifests/FIN_READY_D3_PREPARATION.json) [Report](sections/dec28_ia_fin_ready_d3_preparation.md) [Wrapup](../prompts/wrapups/wrapup-dec28-ia-fin-ready-d3.md)

## IA delivered noncommuting covariance stress (R29-I01)

`GEOMETRY.csv` and `GATE.json` trace the geometry decision before power. `INFORMATION.csv` traces the same-frame generator KL for both directions. `CALIBRATION.csv`, `HOLD.csv`, `OUTCOMES.csv` and `PAIRED.csv` record separate FIT cutoffs, attained risk, positive-orientation first hits and both capped losses. `STATUS.json` records the aggregate digests. [Aggregates](../results/r29_ia/i01/) [Runner](../experiments/r29_ia_i01.py) [Report](sections/dec28_ia_r29_i01.md) [Wrapup](../prompts/wrapups/wrapup-r29-ia-i01.md)

## IA frozen marginal normal scores (R29-I02)

`NORMAL_SCORE_READY.json` records the NumPy API, source and test digests, frozen TRAIN convention, synthetic input/output example, clipping counts and measured cost. The nonlinear-source detection comparison uses this contract as a baseline for a separate experiment. [READY contract](../results/r29_ia/i02/NORMAL_SCORE_READY.json) [Implementation](../jepadrift/representations/normal_scores.py) [Focused fixtures](../tests/test_r29_ia_i02.py)

## IA past-reveal Bernoulli alternative (R29-I03)

`PREQUENTIAL_READY.json` records the fixed update, reveal clock, access tags, proof assumptions, complete-capital fixture and synthetic cost. Its 16-path tree exercises delayed and absent labels, a predictable conditional null and three fixed starts. [READY contract](../results/r29_ia/i03/PREQUENTIAL_READY.json) [Implementation](../jepadrift/monitors/prequential_bernoulli.py) [Focused fixtures](../tests/test_r29_ia_i03.py)

## IA true-null-probability direction-learning gate (R29-I04)

`READY.json` traces the prespecified DEV decision to `CUTS.csv`, `RISK.csv`, `OUTCOMES.csv` and `PAIRED.csv`. `ORDER.csv` records the draws and file order. The runner implements the frozen bank and reports the learner and direction reference at the realized DEV operating points. [DEV aggregates](../results/r29_ia/i04/dev/) [Report](sections/dec28_ia_r29_i04.md) [Runner](../experiments/r29_ia_i04.py)

## IA independent ECB EXR pre-2020 source admission

`ADMISSION.json` records the archive counts, retrieval month, publication proxy, the two denomination exclusions, the pinned verifier and fixture hashes, and the scoped IA admission. Its producer is the independently reviewed and executed `tools/ops/r29_ecb_admission.py` in the archived Opus patch identified by `opus_patch_sha256`. The accompanying note records the ILS omission, rank correction, chronology limitations and attribution. [Admission evidence](../results/r29_ia/ecb/ADMISSION.json) [Report](sections/dec28_ia_ecb_admission_corrections.md)

## Revision 4 IA shared Student scale

The consolidated CSV traces the shared-scale primary comparison, the independent-scale and variance controls, and the retrospective Student archive estimates. The threshold bundles bind each realized cutoff to the synthetic seed registry and the evaluated code. [Results and checksums](../results/revision4_ia/) [Evaluation driver](../experiments/r4_ia_student_eval.py) [Archive verifier](../experiments/r4_ia_archive.py) [English supplement](../results/revision4_ia/IA_R4_METHODS.tex)

## Revision 5 IA unknown onset and signed US replay

`IA_R5_TABLES.csv` traces the CAL1 and CAL2 cutoffs, paired risks, episode counts and capped losses in C2, exposure and first-alarm contrasts in C3, and chronological transport in C4. The table identifies each study, background, policy and comparison. `PROVENANCE.json` binds the scientific implementations and the sealed local receipts by digest. [Report](../results/revision5_ia/IA_R5_REPORT.md) · [Aggregate CSV](../results/revision5_ia/IA_R5_TABLES.csv) · [Synthetic evaluation](../experiments/r5_ia_student_eval.py) · [Paired summaries](../experiments/r5_ia_student_summary.py) · [Volatility diagnostic](../experiments/r5_ia_variance.py) · [Signed replay adapter](../experiments/r5_ia_signed.py) · [Provenance](../results/revision5_ia/PROVENANCE.json)

## IA bounded ECB EXR pre-2020 pilot

`EXPOSURE.json` records fixed TRAIN attrition, interval denominators, refusals and disjoint capacities at 180 and 375 sessions. `CALIBRATION.json` records TRAIN conditioning, archived thresholds, and the exchangeability-only rank resolution. `REPLAY.json` records chronological HOLD burden, clustering and cost. `SENSITIVITY.json` records first-hit partitions, capped losses, background-level paired contrasts and costs. `STATUS.json` records stage order and output hashes. [Aggregates](../results/r29_ia/ecb/pilot/) [Runner](../experiments/r29_ia_ecb_pilot.py) [Focused fixtures](../tests/test_r29_ia_ecb_pilot.py) [Manuscript fragment](sections/dec28_ia_ecb_pilot.md)
