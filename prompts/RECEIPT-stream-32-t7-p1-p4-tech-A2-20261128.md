# Stream 32 Student-t7 P1+P4 — A2 technical receipt

R12 finished with exit 0. The five-file regression replay and `make check` passed on the available worktree perimeter. The 72 dependency-driven skips leave full-data coverage open. The elapsed `make check` time also exceeded the repository's five-minute budget.

The worktree branch is `stream-32-t7-p1-p4` at base `075d62f78811e7729ebf87ead5ca260e9afde7ca`. The researcher's technical decision covers R1–R12. `RUNTIME_GO`, `PILOT_GO`, `FULL_GO`, and `GIT_CLOSEOUT_GO` are absent. This receipt carries no launch authority. [A2 mandate](CODEX-stream-32-t7-p1-p4-PROMPT_02-A2.md) · [R11 handoff](amorcage-32-Pilote-Priorite_3_4_A2_R11.md)

## Qualification drafts

All four YAML files retain `authorization: null`. The native producer emitted the descriptors via `--describe` without opening staging or generating scientific output. The producer source SHA is part of each design identity. The qualification seed domains are distinct from each other and from Pilot and Full. [Artifact verification log](../logs/stream-32-t7-p1-p4/a2/r12-reception.artifacts.log)

| Draft | Design ID | Descriptor |
| --- | --- | --- |
| QUAL_SMOKE | `6614e987f784704b5e2e439f7b2cdb83289048637ad4e9248863150b3831aef9` | [JSON](../logs/stream-32-t7-p1-p4/a2/r12-describe-qual_smoke.json) |
| QUAL_CAL10K | `c08001521e476aec6ece28d417303a358046ade50cc643e29a85ad438edd2d1d` | [JSON](../logs/stream-32-t7-p1-p4/a2/r12-describe-qual_cal10k.json) |
| Pilot | `ac2cc84b8f9d7c2717692d24b9cd41202dc0e1e20409c4aff527475ad49fa560` | [JSON](../logs/stream-32-t7-p1-p4/a2/r12-describe-pilot.json) |
| Full | `0b79f8fa178a9817537621a7ea133b9ef3488205cde3608d801766e3a01d45ae` | [JSON](../logs/stream-32-t7-p1-p4/a2/r12-describe-full.json) |

The 31-entry freeze manifest has SHA-256 `59ac77beae3793bb6f24117cc5a26d1f24e131a48a3c71bc16049f4ab41da4ed`. It covers the descriptor code, both audit modules, all dedicated runtime entrypoints, the environment lock files, the four raw YAML files and their emitted descriptors. The verification input manifest pins the fixture and validation files separately. [Qualification manifest](../logs/stream-32-t7-p1-p4/a2/r12-frozen-qualification.sha256) · [Verification inputs](../logs/stream-32-t7-p1-p4/a2/r12-reception.inputs.sha256)

### Qualification scenarios for a future written RUNTIME_GO

| Scenario | Acceptance evidence |
| --- | --- |
| Continuous QUAL_SMOKE | SETUP, DEV, grouped CAL, applicable NULL_PLAN, HOLD in 100-row blocks, ALT, atomic publication and FINAL. |
| Interrupted then resumed QUAL_SMOKE | Distinct output root with the same design and seeds. Interrupt after a committed CAL group. Verify the prefix before resume and retain the first group's partition bytes and scan count. Compare scientific CSV and sidecar bytes and realization identity with the continuous run. |
| Clean resource stop | Enforce the approved pre-partition reserve, preserve the committed prefix, and link the producer stop marker to a post-drain receipt for the invocation token. |
| Forced interruption | Terminate the compute service after a committed partition and exercise the gap between publication rename and FINAL on a separate fixture. Verify the receipts and operator authority before resuming. |
| Lost CPU accounting | Prove drainage independently. Record missing measured CPU, debit the conservative reservation and require written reconciliation bound to the receipt, inventory, debit and residual credit. |
| Independent audit | Run the pre-ALT audit over the staged prefix and verify its seal before the ALT/publication audit. Use separate report paths and preserve the input inventory. |
| QUAL_CAL10K | Use `FITTED_LW_T7`, N=239, H=250, K=20, and CAL=10,000. Measure grouped calibration, sealing and reread, cgroup CPU and memory, and deadline margin. Stop at the verified CAL record. HOLD and ALT have zero rows. |

The launcher expects canonical JSON intent and a written decision binding the same full scope, with the decision and both YAML SHA-256 values pinned. A resume requires a separate pinned `RESUME_GO` or `RECONCILIATION_GO` tied to the previous receipt. The command line, reviewed lifecycle and synthetic cgroup fixtures do not provide native cgroup capacity measurements. [R11 fixture log](../logs/stream-32-t7-p1-p4/a2/r11-entrypoints-green.pytest.log) · [Qualification mandate](CODEX-stream-32-t7-p1-p4-PROMPT_03.md)

## Reproduction and evidence

Tests use worktree `.venv/bin/python`, `.venv/bin/pytest`, and `.venv/bin/pyflakes`. The observed versions are Python 3.12.9, NumPy 2.4.4, pytest 9.1.1 and Torch 2.14.1 from the pinned conda-forge prefix. OMP, MKL and OpenBLAS thread limits are one, with `MKL_CBWR=COMPATIBLE`, `PYTHONHASHSEED=42` and `MPLBACKEND=Agg`. The shared execution lock covers the deterministic job. [Environment receipt](../logs/stream-32-t7-p1-p4/a2/r12-reception.environment.log)

```bash
make prompts-check
.venv/bin/python -m pytest -q tests/test_pca_info_online.py \
  tests/test_pca_info_online_t7_p1_p4.py tests/test_stream32_t7_native.py \
  tests/test_stream32_t7_audit.py tests/test_stream32_t7_p1_p4_audit.py
make check
```

Both pytest invocations in `make check` and the five-file replay receive `PYTEST_ADDOPTS=--basetemp=/tmp/jepa-stream-32-t7-p1-p4-A2.M51qgHH5 -ra --tb=short -p r12_pytest_evidence`. The report-only plugin SHA-256 is `106bec11790a7920c19f93626472ceae7e778746e6f3d9b6b1729791ced38625`. It records exact skipped/deselected node IDs, the individual Torch and post-2019 guard results, and T7 suite counts. It makes no changes to collection or skip conditions. `make check` applies its standard `--ignore=external` and splits contract and decoupling tests into the first of two pytest invocations. [Job script](../logs/stream-32-t7-p1-p4/a2/r12-reception-job.sh) · [Evidence plugin](../logs/stream-32-t7-p1-p4/a2/r12_pytest_evidence.py)

| Check | Exit | Passed | Failed | Skipped | Deselected | Elapsed |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `make prompts-check` | 0 | 34 registered prompts | 0 | 0 | 0 | 0.04 s wall |
| Five-file R10 replay after the final R11 producer patch | 0 | 1,632 tests | 0 | 0 | 0 | 598.94 s pytest, 599.39 s wall |
| `make check` on the available worktree perimeter | 0 | 3,073 tests | 0 | 72 | 0 | 1,219.67 s wall |

The five-file replay passed 1,080 original producer, 361 P1+P4 producer, 21 historical native T7, 4 legacy auditor and 166 independent P1+P4 auditor tests. Compared with the R10 closeout, the replay includes four additional cases and took 1.54 s longer in pytest. `make check` passed lint, then 37 contract and decoupling tests in 37.23 s and 3,036 remaining tests in 1,174.33 s. All 70 dedicated P1+P4 launcher tests passed. The repository check exceeded its 300 s budget by 919.67 s. [Five-file replay](../logs/stream-32-t7-p1-p4/a2/r12-reception.r10.log) · [Repository log](../logs/stream-32-t7-p1-p4/a2/r12-reception.make-check.log)

All four Torch guards executed and passed. They cover evaluation buffer stability, BatchNorm and training-state exclusion, absence of temporal normalization and EMA target inactivity. `tests/test_pca_drift_contracts.py::test_post2019_rows_never_reach_fit_thresholds_stress` also passed with the external basetemp and unchanged assertion. The job reported an empty supervisor stderr, an exit 0 and a queued notification. Both SHA manifests matched after execution. [Guard and suite evidence](../logs/stream-32-t7-p1-p4/a2/r12-reception.make-check.log)

| Repository skip reason | Count | Scope |
| --- | ---: | --- |
| D4 is unavailable in this worktree | 5 | `test_chars.py::test_d4_shape`, `test_chars.py::test_load_universe_matches_finite_returns[d4_eurofidai]`, and `test_data_eurofidai.py` tests `test_d4_loader_contract`, `test_d4_panel_layout`, `test_d4_splits`. |
| `PCA_FULL2000_TRIALS` unset or path absent | 1 | `tests/test_pca_drift_contracts.py::test_full2000_trials_read_only`. |
| Historical launcher fixtures outside Git and absent from this worktree | 66 | Module-owned skip in `tests/test_stream32_t7_launcher.py`. The `R12 SKIPPED` lines enumerate all 66 node IDs. |

The reporting plugin added no exclusions. The worktree has the public derived D3 panel and the pinned Article B checkout. Full-data `make check` remains due on `main` after a separately authorized fast-forward with the required data and fixture evidence. The later wrap-up must carry that obligation. [Exact skip inventory](../logs/stream-32-t7-p1-p4/a2/r12-reception.make-check.log)

| Evidence log | SHA-256 |
| --- | --- |
| `r12-reception.prompts.log` | `2dda1fb1ed38584d280d3a13919d95bd2d3f9e14972a57622250fcbc8296108c` |
| `r12-reception.r10.log` | `3aacc9194224044e3adbe0d167b19c7d1cbc918dc51549136b813d283bee915f` |
| `r12-reception.make-check.log` | `60fc0036aa9bd4daacc7c4e7f5cd7011899c5cd7e6816f7fe0c18a853d2014f6` |
| `r12-reception.artifacts.log` | `b9e995af37d3d500a36481642d9b34b1d8e5c96269a94065fc4864116fa6a9cc` |
| `r12-reception.environment.log` | `2780205c7ddeb010de351997cb0ce1112fcd7cbc73cca9f5e4592973159e980a` |

## Acceptance matrix

| Control | Result | Evidence |
| --- | --- | --- |
| TDD RED/GREEN | PASS | Recorded expected failures and scoped passes through R11 in the continuation journal. |
| Historical Gaussian non-regression after R11 | PASS | Five-file replay passed after the final R11 producer patch, including the original producer controls. |
| Historical Student-t7 producer and audit non-regression after R11 | PASS | The replay passed 21 native and 4 legacy auditor tests. Historical launcher coverage is listed below. |
| Allocated P1+P4 design and seed lineage | PASS | R1–R2 descriptor, entropy and consumed-cohort fixtures. |
| S2_DEV and aliases | PASS | R3 scalar/serialized choices and R4 alias scheduling. |
| Variant allocation and paired groups | PASS | R4 distinct/alias partition witnesses, R7 pairings, and CAL reserve fixture. |
| Multi-prior NULL_PLAN | PASS | R5 common size, discordances, infinite/finite and exact-cap fixtures. |
| HOLD inventory and block integrity | PASS | R6 realized keys, numeric order, partial blocks, semantic replay and refusal witnesses. |
| Strict sub-50 MiB bound | PASS | R6 staged NPZ, metadata and publication boundary witnesses. |
| Confirmatory path refusal | PASS | R8 direct, staged and summary-level refusal witnesses. |
| HEAD diagnostics | PASS | R8 geometric/detection controls and R10 independent replay. |
| Selection diagnostics and FAIR exports | PASS | R9 selection/Jaccard/T48 fixtures and R10 FAIR CSV checks. |
| Independent two-pass audit | PASS | R10 pre-ALT seal, ALT verification and publication identity on fixtures. All 166 independent audit cases passed in R12. |
| Corruption refusal | PASS | R3–R11 resealed-content, input-path, inventory and receipt mutation witnesses. |
| P1+P4 launcher on fixtures | PASS | All 70 tests passed in R12. They cover FD 9 contention/non-inheritance, transactional admission and settlement, kill windows, conservative CPU debit, approved re-entry, fallback, cgroup counter parsing and CAL-only stop. |
| Prompt registry | PASS | Exit 0, 34/34, 0.04 s, registry source untouched. |
| `make check` on the available worktree perimeter | PASS | Exit 0, 3,073 passes, 72 skips, no failures or deselections. |
| Torch and post-2019 guards | PASS | All five required guards ran and passed. |
| Protected historical publications | PASS | Four exact base file inventories and bytes, including all 20 published CSV digests. The separate A0 list matches 474 protected entries and records the approved producer change. |
| Complete historical launcher coverage | FAIL | 66 dependency-driven skips. The fixture files remain outside the authorized R11/R12 worktree scope. |
| Full-data repository coverage | FAIL | D4 and the Full 2,000-trial input were unavailable. Full-data verification remains due on `main`. |
| Five-minute `make check` budget | FAIL | Observed wall time 1,219.67 s against 300 s. |

[R1–R11 evidence journal](../logs/stream-32-t7-p1-p4/a2/continuation.md) · [Prompt registry log](../logs/stream-32-t7-p1-p4/a2/r12-reception.prompts.log) · [Archive byte audit](../logs/stream-32-t7-p1-p4/a2/r12-reception.artifacts.log)

## Changed deliverables and protection

- Producer `experiments/pca_info_online.py` and independent auditor `tools/ops/audit_stream32_t7_p1_p4.py`. Their exact bytes are covered by the qualification manifest. The legacy auditor and benchmark code were checked against the intended lineage.
- Four `configs/pca_info_online_t7_p1_p4_*.yaml` drafts, three dedicated test modules (`tests/test_pca_info_online_t7_p1_p4.py`, `tests/test_stream32_t7_p1_p4_audit.py`, and `tests/test_stream32_t7_p1_p4_launcher.py`), and the five launch, worker, wall, supervision, and status files under `logs/stream-32-t7-p1-p4/`.
- R11–R12 operational receipts, briefs, job wrappers and deterministic verification files under `logs/stream-32-t7-p1-p4/a2/`. The repository also contains the pre-existing A0/A1 specifications and local watchdog changes, which the R11–R12 verification did not alter.

The four protected publications are `full-gaussian`, `pilot-gaussian`, `t7-full`, and `t7-pilot`. Their manifest SHA-256 values and all 20 CSV hash checks are listed in the archive audit. No external runtime qualification, CAL10K probe, Pilot, Full, commit or push was performed in A2 R11–R12.
