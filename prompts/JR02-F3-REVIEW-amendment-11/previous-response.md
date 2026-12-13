# W_C independent technical review: JR02 amendment 10

**Scope and method.** I read every listed range in one parallel group and nothing else. I did not write, execute or open any other path. Because I could not execute anything, I checked the SHA-256 values only for consistency across the Markdown, the attestation (`16d5c9…`), `qualification.json` and `resource_profile.json`. I did not recompute any hash. I recomputed the budget arithmetic and the RSS arithmetic by hand.

## Evidence classes

- **Verified runtime evidence** (sealed amendment-10 receipts):
  - Four QUAL pools and one PROFILE run, all under seal `55b563…`, wrapper `66d86b…`, inventory `1c4776…` and coordination `52d41e…`. Each of these equals the `registered` block.
  - The four pools have an identical listing `c9e21c…`, identical moments and identical scans.
  - Attested project modules: 41 in each supervisor, 37 in each worker and 40 in the profile.
  - Every run reports `fd9 HELD_DURING_RUN`, drained, `ledger CLOSED` and a queued notification.
  - Pool 1 reconciled one shard after an injected after-commit interruption.
  - The D1 CHECK failed, the T1 profile gave `NO_ELIGIBLE_CHECKPOINT`, and batch 256 is `NOT_MEASURED`.
- **Live fixture coverage:** the isolated T08 systemd units in GREEN and in the T08 receipt `fdc510…`. These cover SIGTERM, SIGKILL with restart, a replaced manifest, a residual member and a failed callback.
- **Offline fixture coverage:** the export recount (F1), the PRE_HOLD/PRE_ALT calibration rebuild (F6), the refusal of lazy or changed worker modules (F5), and the SPEC ordering test.
- **Future phases, not executed:** CAL, NULL_PLAN, HOLD, PRE_ALT, ALT, any scientific EXPORT, every JR03 DIAG phase, batch-256 RSS, B throughput and any GPU route. None of the evidence above speaks to these.

## F1 — CLOSED (fixture coverage)

- **Full key and exact source schema.**
  - `_recount` requires exactly one `{key,path}` binding per row and refuses duplicate keys (`experiments/jr_gaussian_export.py:209-220`).
  - It builds each row's key from all of `COMMON` plus the table's own keys (`:222`).
  - It requires the sealed manifest schema `jr02/recount/<table>/1`, refuses `AUDIT/audit.json` as a source, re-hashes the source bytes, and requires the source to be exactly `{key,inputs}` with an equal key (`:223-232`).
  - It requires the recount to produce exactly the table's value columns (`:233-235`).
  - `export` applies this to every entry in `TABLES`, including empty tables and the observation-only tables (`:266-270`, `:204`).
- **ALT family key.** `family` is part of the key for `alt_metrics`, `alt_contrasts` and `detection_curves` (`:41-44`). A row aliased to a different family is refused (`tests/test_jr_gaussian_eval.py:349-350`). Two families sharing cell `C` recount independently to 20/3 and 4 (`:377-407`).
- **Independent null recount.**
  - `n` and `k` are recomputed from the sealed first crossings.
  - The CP status is compared with a binomial-tail witness (`export.py:159-165`, `tools/ops/jr_audit.py:83-89`). Tango equivalence is compared with a constrained-score witness (`:177-183`, `jr_audit.py:106-109`).
  - Fixtures with a false status, a false interval or a false pair are all refused (`test_eval:352-362`). The positive fixture checks against a scipy `beta.ppf` oracle (`:385`).

## F2 — CLOSED (live fixture and runtime receipts)

- **Order in `finish()`:**
  1. Drain: `cgroup.procs` must equal `{wrapper}` and no child cgroups may exist (`tools/ops/run_jr_qual.sh:117-137`).
  2. Write `job.drain` (`:139`).
  3. Write the receipt and the `job.exit` marker through the fsync'd atomic rename (`:27-30`, `:157`).
  4. Release FD9 with `exec 9>&-` (`:158`).
  5. Run `codex queue` (`:159-169`).
  6. Write the separate `job.notification` (`:170-172`).
- The payload never inherits FD9 (`:98`), and the lock is taken before any compute starts (`:176-179`).
- **Revised SPEC.** SPEC §6 (`SPEC:148`) contains exactly `_AUDIT_FD9`. The runtime requires the effective SPEC to equal the historical SPEC with that single clause replaced (`experiments/jr_gaussian_runtime.py:1148-1152`, `:1254-1256`).
- **Live evidence.** The callback stub must acquire the fixture lock and see `job.exit` = 0 and a CLOSED, drained receipt. It then hashes that receipt, and the test compares the hash (`tests/test_jr_gaussian_runtime.py:779-786`, `:811-817`). The attestation records this for CALLBACK_FAILED and RESIDUAL_MEMBER (`:632-657`).
- **Scope note.** AUDIT10_RED and AUDIT10_GREEN were run by the C-owned TDD worker (`4d94bf…`); the wrapper only accepts LOT4/QUAL/PROFILE phases (`run_jr_qual.sh:12`). The TDD worker's FD9 ordering is outside the mounted sources.

## F3 — OPEN (see F3-1 below)

What is closed:

- **Per-run pins.** Every execution carries base GO `ff51b4…` and amendment `f11c27…`. Every QUAL and PROFILE run carries the registered seal, wrapper, inventory and coordination. PROFILE refuses a predecessor whose sources differ (`runtime:1287-1291`).
- **Dependency chain.** `5ace3a…` (reservation) → `3121ab` (RED) → `85d039` (GREEN) → `a06e2b` → `d8d610` → `67c5a8` → `ffda66` (QUAL pools 1, 2, 4, 8) → `d132da` (PROFILE). PROFILE also binds the pool-1 QUAL manifest `57f298…` and receipt `a06e2b…`.
- **Arithmetic.**
  - The seven measured runs sum to 386,682,560 µs and 297 s.
  - Adding amendment 9's 26 jobs, 847,207,463 µs and 700 s gives 33 jobs, 1,233,890,023 µs and 997 s, which matches.
  - Adding the infrastructure charge (1 job, 3,000,000,000 µs, 375 s) gives 34 jobs, 4,233,890,023 µs and 1372 s, which matches.
  - The charge equals 800 % CPU × (360 s runtime + 15 s stop timeout), which is a conservative bound for the submitted properties (`:51-65`).
- **Disk.** Retained apparent bytes and peak disk are explicitly separated, and every run reports peak disk as `null` (`:32`).

## F4 — CLOSED (runtime evidence)

- For every batch other than 64, the guard projects ru_maxrss after `paths64` × batch // 64 (`runtime:1083-1091`).
  - Batch 128 projects to 4,485,890,048 bytes and was measured.
  - Batch 256 projects to 8,971,780,096 bytes, above the 8,589,934,592-byte cap. It is recorded as `NOT_MEASURED` with its reason, reference value, projection and cap (`:661-669`, `:1228-1236`).
- The reference value of 2,242,945,024 bytes was already reached during `train` (`:1256`), so it is a cumulative lifetime figure. The memory rule (`:1267`) and Markdown `:15` both say this.
- No batch-256 RSS and no B throughput are claimed.

## F5 — CLOSED (runtime and fixture)

- **Supervisor.** It attests loaded modules:
  - at entry (`runtime:1325-1326`);
  - before every shard commit (`:667`);
  - after its lazy imports, into the sealed `module-origins.json` (`:1018`, `:1130`).
- **Workers.**
  - Each worker attests before and after its kernel, so lazy imports are covered (`:551-559`).
  - The supervisor refuses any receipt that lacks the runtime and data modules, or that reports a module not matching the seal (`:214-226`, `:354-355`).
  - `commit_shard` re-verifies and stores the module list (`:425-427`).
  - Recovery re-verifies the stored worker modules before a reconciled CLOSE (`:395`, `:632-643`).
- **Origin rules.** Every module must resolve inside the source view with the exact path, file and seal digest, and a namespace package must map exactly to the view (`:186-205`).
- **Fixtures.** Lazy-import and changed-source workers are refused (`test_runtime:845-882`).

## F6 — CLOSED (fixture)

- **Calibration identity rebuild.** `_verified_calibrations` (`experiments/jr_gaussian_eval.py:272-300`):
  1. finds the sealed QUAL manifest by digest;
  2. re-hashes the maxima file;
  3. checks design, cell, readout and alpha;
  4. rebuilds the rank and `calibration_id` from the maxima, checked against `rank_witness` (`:247-269`);
  5. compares both the id and the threshold.
- **Placement before downstream gates.** `plan_hold` runs this before counting hits (`:365-374`). `pre_alt` runs it for every cell before the hit, CP and Tango steps (`:406-412`).
- **Independent PRE_HOLD comparison.** `plan_hold` refuses any disagreement with `plan_witness` on status or n_hold (`:390-392`). The witness is independent: it inverts the binomial with brentq/ppf and computes its own TOST (`jr_audit.py:112-136`).
- **Fixtures.** Mutated maxima, a mutated identity and a mutated witness are all refused (`test_eval:436-463`).

## Historical and effective SPEC in the live authority checks

The relationship holds.

- `_read_authority` requires (`runtime:1209-1215`):
  - the amendment's SPEC path to equal the SPEC path;
  - the baseline copy, the amendment's base SPEC and the registry binding's base SPEC to agree;
  - the registry's effective SPEC to equal the seal's.
- `_launch_inputs` requires (`:1241-1256`):
  - the historical SPEC's hash to equal the base GO's `spec_sha256`;
  - the seal to equal the recomputed expectation;
  - all 10 reservation pins to match the seal;
  - the effective bytes to equal the historical bytes with exactly one clause replaced.
- `authorize` then binds the effective and base SPEC pins (`experiments/jr_gaussian.py:171-175`).
- The plan stays pinned to the base GO.

## D1 rejection and missing checkpoint: fixture results, separate from JR03

- **What happened.**
  - The D1 CHECK FAIL and `NO_ELIGIBLE_CHECKPOINT` are fixture outcomes.
  - The QUAL summary records the CHECK result but sets `checkpoint: None` (`runtime:1014`).
  - The profile discards the fitted model and extracts with the initial weights (`:1072-1079`), so the `FROZEN_INIT_FIXTURE` label is accurate.
- **Separation from JR03.**
  - `qualification.json` carries `scientific_authority: false` and `WITHHELD_PENDING_W_C`.
  - `phase_grant` only opens QUAL and PROFILE (`jr_gaussian.py:217-222`).
  - Shard paths only allow QUAL and PROFILE (`runtime:380`).
  - `seed_words` refuses any non-QUAL root (`experiments/jr_gaussian_data.py:58`).
  - No readout ID or threshold from these runs is an input to JR03.

## T01–T10 regressions

- **No regression in the ranges I read.** RED's composition is consistent: the 15 audit10 parametrised cases (1 + 3 + 6 + 1 + 4) plus the 3 wrapper cases make 18.
- **Outside the mounted ranges:** the T01 GO-refusal tests and the T03/L0 parity tests. For these I rely on GREEN's 109 passes with 0 skips.

## Open finding

**F3-1 (IMPORTANT): the isolated T08 resource accounting is incomplete.**

- **Cause.**
  - `_isolated_service` starts `systemd-run --user` units (`test_runtime:600-609`). These units sit beside the job's cgroup, not inside it.
  - Their usage therefore appears in neither the job receipt nor the outer totals.
  - They have no CPUQuota, so there is no CPU cap from which to derive a conservative bound.
  - The attestation records isolated observations only for GREEN (`inner_t08`, `:595-659`, `included_in_outer_totals: false`).
- **Missing evidence.**
  - RED `3121ab…` ran the three live wrapper fixtures as isolated units (Markdown `:9`, and the 15 + 3 composition above). No observation or charge for those units exists anywhere. RED's 12,399,292 µs (`:83`) covers only RED's own cgroup.
  - In GREEN, REPLACED_MANIFEST has no CPU or memory figure (`:642-646`).
  - The SIGKILL unit's CPU is a pre-kill boundary value (`:614`), not a final total.
  - The signal units have no memory peak.
- **Consequence.**
  - The sealed statement "Isolated T08 cgroups have separate observations" (Markdown `:17`) is not true for RED.
  - Usage under the GO is understated by an unbounded amount. Judging by GREEN's ≈1.5 CPU-s per wrapper case, it is probably a few CPU-seconds.
  - This is the same kind of gap the infrastructure charge was added to close.
- **Minimal check.** Look in the attestation for any RED isolated observation: there is none, and `inner_t08` is keyed only to the GREEN receipt `85d039…`.
- **Fix (evidence only).**
  - Add RED's three units, from the units' accounting if it was retained. Otherwise charge them conservatively, for example host CPUs × 45 s and 2 GiB per unit.
  - Complete or bound the GREEN gaps.
  - State whether isolated usage counts against the GO's CPU-seconds envelope, and give the total.
  - State whether the retained-disk figure includes the `/var/tmp/jepa-jr-<session>` trees. The wrapper creates these (`run_jr_qual.sh:206`, `:217-222`) and `finish()` never removes them. The QUAL figure of about 581 kB looks like the job directory alone.
  - Then re-seal the attestation and `qualification.json`. No QUAL or PROFILE rerun is needed.

## Minor items (non-blocking)

- **Labels and records in the evidence.**
  - RED's `parent_receipt_sha256` is the failed attempt's reservation hash (`:84` vs `:48`), not a receipt.
  - `job.notification` contains no session or token, so its hash is identical across runs (`657a55…` five times).
  - The cumulative `memory_peak` leaves out the 4 GiB conservative reservation.
  - The RED/GREEN caps of 2880 s / 360 s leave out the 15 s stop window that the infrastructure charge includes.
  - The evidence should state that GREEN's inventory `f6989f…` matches the seal on every shared file.
- **To carry forward to JR05 review.**
  - Export compares `lo`/`hi` against the producer's own functions.
  - Export does not check that the `inputs` dict has exactly the expected keys.
  - Export copies the `alt_contrasts` decision from its inputs instead of recomputing it.
  - Export takes `n` from `len(first)` without checking it against the declared allocation.
  - `pre_alt` neither calls `pre_alt_witness` nor binds `records["plan"]` to a sealed PRE_HOLD output.

F1, F2, F4, F5 and F6 are closed. F3 stays open because of F3-1. I am not preparing a JR03 proposal.

**Readiness verdict: NEEDS_FIX. A finding is open: F3-1 (IMPORTANT).**