# Stream 32 Student-t7 P1+P4 — Gate 3A runtime receipt

**2026-11-28 UTC.** Gate 3A executed the reduced qualification, both native recovery paths, the clean reserve stop, the injected CPU measurement loss, the independent audits and the dedicated CAL=10,000 probe. The 31-entry freeze passes, SHA-256 `117f1ac1ca5865b00e4fedf09bb27ae75a8aba1e16ab5313a6db745761126da8`. The runtime decision is limited to Gate 3A. Pilot, Full and Git closeout await separate written authority. [Runtime mandate](CODEX-stream-32-t7-p1-p4-PROMPT_03.md) · [Active GO](GO-stream-32-t7-p1-p4-runtime-20261128.md) · [Freeze](../logs/stream-32-t7-p1-p4/a2/r12-frozen-qualification.sha256)

The reduced runtime satisfies all 16 criteria in §4.3. The dedicated probe supplies measured CAL partition and memory evidence at Full scale. Ten §4.5 criteria pass. The remaining criterion is the end-to-end CAL10K restart cost, for which a verified read-only re-read and the measured reduced restart are available. [Acceptance scope](#acceptance-matrices) · [CAL10K verification](../logs/stream-32-t7-p1-p4/a2/3a-qual-cal10k-verification.json)

## Runtime accounting and gate decisions

The nine invocation receipts are linked to seven native ledgers. All nine record drainage and all ledgers have zero pending reservations. Each invocation reserved 2,722 CPU-s. Settled debit is **11,689.434798 CPU-s** and residual credit is **2,710.565202 CPU-s** against the unchanged **14,400 CPU-s** Gate 3A cap. The root cap stays 7,200 CPU-s. The replacement continuous root was admitted under an effective cap of 4,478 CPU-s, carrying the original 2,722 CPU-s debit in aggregate accounting. All settled receipt digests and current last-receipt inventories were rechecked under the shared lock. [Accounting evidence with complete tokens, receipt paths and hashes](../logs/stream-32-t7-p1-p4/a2/3a-runtime-evidence.json)

| Invocation | Native outcome | Producer CPU, s | Cgroup CPU, s | Debit, CPU-s | Admission-to-receipt wall, s |
| --- | --- | ---: | ---: | ---: | ---: |
| Original continuous `dec0fcd4` | `KILLED` before SETUP, before the affinity correction | — | 0.998780 | 2,722.000000 | — |
| Continuous v2 `574db615` | `COMPLETE` | 56.85 | 57.908622 | 57.908622 | 61.016 |
| CAL COMMON interruption `3bafa5e0` | `KILLED` | 15.08 | 16.219537 | 2,722.000000 | 18.099 |
| CAL COMMON recovery `62f71ec9` | `COMPLETE` | 35.77 | 36.796185 | 36.796185 | 38.266 |
| Pre-CAL reserve stop `7242edc4` | `STOPPED` | 9.32 | 10.354268 | 10.354268 | 12.041 |
| CAL10K `a1f61f55` | `CAL_COMPLETE` | 693.06 | 694.602425 | 694.602425 | 699.914 |
| Publication interruption `64341e1a` | `PUBLISHED_WITHOUT_FINAL` | 50.19 | 51.165095 | 2,722.000000 | 53.404 |
| Publication recovery `1d5b8e8c` | `COMPLETE` | 0.67 | 1.773298 | 1.773298 | 2.977 |
| CPU loss `73c05ae9` | `STOPPED` | 9.27 | null in sealed receipt | 2,722.000000 | 12.080 |

The wall column uses timestamps of the admission record and sealed receipt, including launch and settlement. The producer's monotonic wall for continuous v2 was 58.409919 s and for the CAL COMMON recovery 35.954471 s. The ALT phase record-to-FINAL interval, a filesystem proxy for finalization, was 0.450007 s continuous and 0.436006 s resumed. The dedicated publication recovery measured 1.773298 cgroup CPU-s and retained all 11 published file hashes, including the original manifest. It added FINAL and the status record, and updated the accounting journal. [Timing and publication hashes](../logs/stream-32-t7-p1-p4/a2/3a-runtime-evidence.json) · [Publication recovery receipt](../logs/stream-32-t7-p1-p4/runs/qual-smoke-publication-gap/invocations/receipts/1d5b8e8cb3454b0986864cb238eb983d.json)

Native terminal receipts report null `memory.peak` and `memory.events`. Separate live cgroup records preserve actual measurements from the sampled intervals. Parent RSS is recorded separately. The continuous and resumed parent peaks were 280,682,496 and 277,147,648 bytes respectively. The affected systemd user hierarchy delegates `memory` and `pids`. The active launcher requires the assigned unit, singleton affinity, `cpu.stat`, single-thread BLAS and bounded `memory.max`. The four-thread host control measured 0.996733 CPU-s/s on CPU 0 against 1.05. [Host affinity control](../logs/stream-32-t7-p1-p4/a2/r12-affinity.probe.log)

| Live cgroup evidence | `memory.peak`, bytes | `memory.events` | Evidence |
| --- | ---: | --- | --- |
| CAL COMMON interruption, paused before kill | 213,024,768 | All zero | [Boundary witness](../logs/stream-32-t7-p1-p4/a2/3a-cal-interrupt-3bafa5e0cddc472d8badc9006ece175f.boundary.json) |
| CPU measurement loss, last live sample | 135,041,024 | All zero | [Loss and drainage](../logs/stream-32-t7-p1-p4/runs/qual-smoke-cpu-loss/invocations/73c05ae9142e442c9a0602141f527d21.cpu-loss.json) |
| CAL10K at native return, before cgroup removal | 4,084,879,360 | All zero | [Instrumented telemetry](../logs/stream-32-t7-p1-p4/runs/qual-cal10k/invocations/a1f61f55d7ac4c45adb61ba4323b922c.cal10k-telemetry.json) |

The CPU-loss fault suppressed only the CPU field delivered to native settlement. The witness retains 10.297898 s before the fault and independently records disappearance of the exact live cgroup. Native settlement produced `STOPPED` with a null CPU measurement, no publication and a conservative debit of 2,722 CPU-s. The written `RECONCILIATION_GO` has SHA-256 `4f7fcbe0b4a59bccf932dc9b5c58f64c99fcf19168a8994d68533855c09bfbca`. Native authority and the sealed 27-file inventory passed read-only preflight. The external cap refused a further reservation of 2,722 CPU-s at the remaining credit. The two completed native recoveries already exercise authorized re-entry. The conditional increase to 18,000 CPU-s was left unused. [CPU-loss receipt](../logs/stream-32-t7-p1-p4/runs/qual-smoke-cpu-loss/invocations/receipts/73c05ae9142e442c9a0602141f527d21.json) · [Written reconciliation](RECONCILIATION_GO-stream-32-t7-p1-p4-qual-smoke-cpu-loss-73c05ae9-20261128.json) · [Read-only preflight](../logs/stream-32-t7-p1-p4/a2/3a-cpu-loss-reconciled-preflight.log)

## Scientific inventory and independent audit

`QUAL_SMOKE` exercised fitted Student-t7 SETUP, DEV, both CAL priors, NULL_PLAN, HOLD, ALT and atomic publication. The realized NULL_PLAN was `PLAN_CAPPED_EXPECT_INCONCLUSIVE`, with 400 HOLD rows in four 100-row blocks. The aggregate has one descriptive V-RMST summary and 28 descriptive contrasts. Both regular runs had identical `realization_id` `1d77226c2c2536a6ef06f4c2b81af9499a15d458fc00dc7545423896a125eb07`, eight CSVs, 22 partition sidecars and 22 NPZ files. COMMON retained both exact cut hashes, inode numbers and nanosecond timestamps. The verified frozen CAL path loads the persisted COMMON before choosing missing scan groups. Only S2_DEV was missing at re-entry and both groups were present when the reconstituted global CAL record sealed. [Continuity and equivalence report](../logs/stream-32-t7-p1-p4/a2/3a-qual-smoke-equivalence.json) · [Native CAL reload logic](../experiments/pca_info_online.py#L3090)

Staging used 5,776,074 bytes continuous and 5,776,115 bytes resumed. Publication used 234,666 and 234,661 bytes respectively. Largest staged NPZ was 1,560,256 bytes in both. The gap recovery has the same scientific payload map and realization ID, and distinct authorization metadata. All four historical publication directories match their base file inventories and bytes, including their 20 CSV digests. [Disk, accounting and historical checks](../logs/stream-32-t7-p1-p4/a2/3a-runtime-evidence.json)

| Audited root | `--pre-alt` | `--alt` | Wall and process CPU by pass, s |
| --- | --- | --- | --- |
| Continuous v2 | [PASS seal](../logs/stream-32-t7-p1-p4/a2/3a-qual-smoke-continuous-v2-audit-r2.pre-alt.json) | [PASS report](../logs/stream-32-t7-p1-p4/a2/3a-qual-smoke-continuous-v2-audit-r2.alt.json) | 10.81 wall / 10.30 CPU, then 11.33 wall / 11.11 CPU |
| CAL COMMON recovery | [PASS seal](../logs/stream-32-t7-p1-p4/a2/3a-qual-smoke-resumed-audit-r1.pre-alt.json) | [PASS report](../logs/stream-32-t7-p1-p4/a2/3a-qual-smoke-resumed-audit-r1.alt.json) | 8.65 wall / 8.60 CPU, then 9.25 wall / 9.21 CPU |

Each ALT report binds the exact seal SHA-256, the publication manifest and eight CSV digests. The initial audit launch exited at Python import, and the retained retry evidence reflects the corrected module invocation without changes to the frozen auditor or input bytes. Audit process CPU is reported separately from the ledgered compute invocations. [Initial import error](../logs/stream-32-t7-p1-p4/a2/3a-qual-smoke-continuous-v2-audit.pre-alt.stderr)

## CAL=10,000 resource evidence

The independent CAL10K design `efd67ea782ecb38134d08958406cfd9569810957d8b341c8e98afd517d3816ff` used `FITTED_LW_T7`, N=239, H=250 and K=20. Each CAL group regenerated and projected its 10,000-path cohort using the same `CAL_NULL` keys within this design. Each then ran INFO, PREFIX and FULL_K. All six scan calls used a `10000 × 250 × 20` float64 input of 400,000,000 bytes. The two groups yielded six thresholds and stopped at sealed `CAL.json`, SHA-256 `7f85f49d5594f761225d32b406c72214691a1fff860373b0217f18c7dbfaf250`. The only phase records are SETUP, DEV and CAL. Counters for ALT phase calls, score requests and partition reads were all zero. [CAL10K receipt](../logs/stream-32-t7-p1-p4/runs/qual-cal10k/invocations/receipts/a1f61f55d7ac4c45adb61ba4323b922c.json) · [Sealed read-back](../logs/stream-32-t7-p1-p4/a2/3a-qual-cal10k-verification.json)

| Measured wall component | COMMON | S2_DEV |
| --- | ---: | ---: |
| Group total through verification | 343.095001 s | 342.709083 s |
| Generation and projection | 19.270459 s | 18.968577 s |
| FULL_K scan | 105.228341 s | 105.841683 s |
| INFO scan | 109.475872 s | 109.018260 s |
| PREFIX scan | 109.076306 s | 108.839580 s |
| NPZ serialization, 240,826 bytes per group | 0.392 ms | 0.399 ms |
| NPZ write and file fsync | 0.668 ms | 0.694 ms |
| Post-write partition verification | 0.828 ms | 0.831 ms |
| Partition re-read during CAL seal | 0.734 ms | 0.683 ms |

SETUP took 0.348920 s and the initial DEV call took 9.763255 s. CAL took 686.244605 s including a 0.289434 s verified DEV re-read. CAL record validation and sealing took 10.368 ms including a 0.323 ms `CAL.json` write and file fsync. The final independent read-only re-read of SETUP/DEV lineage and the sealed CAL record took 11.822 ms. The recorded intervals are inclusive. Instrumented native elapsed time was 696.866919 s, with **1,302.046977 s** remaining before the 2,000 s operative deadline. The 2,700 s external wall limit gives a further 700 s from that deadline to its wall limit, subject to the native stop and drainage protections. [All timing spans and monotonic deadline](../logs/stream-32-t7-p1-p4/runs/qual-cal10k/invocations/a1f61f55d7ac4c45adb61ba4323b922c.cal10k-telemetry.json)

The live cgroup peak was **3.804340 GiB**, or **47.55%** of 8 GiB, with **4.195660 GiB** of measured headroom and zero memory events. This is below the A1 80% qualification criterion. Final staging occupied 3,635,798 bytes and the largest NPZ was 1,560,256 bytes, below 50 MiB. The per-group 240,826-byte payload is also the size of its temporary serialized NPZ during the atomic write. A filesystem-wide transient high-water counter was unavailable. The long-partition conclusion uses the dedicated measurement at 10,000. The reduced smoke at 200 supplies interruption, determinism and publication evidence. [CAL10K disk and inventory](../logs/stream-32-t7-p1-p4/a2/3a-qual-cal10k-verification.json) · [A1 resource criteria](plans/plan-32-t7-p1-p4.md)

## Acceptance matrices

### §4.3 reduced runtime

| Criterion | Verdict | Finding |
| --- | --- | --- |
| Cgroup and envelope compliance | PASS | Current R11 launch guard enforced singleton affinity, accounting and 8 GiB bound. Runtime evidence includes the active cgroup counters. The original pre-correction refusal is accounted for separately. |
| Shared lock and descriptor non-inheritance | PASS | Native worker-parent FD 9 check, exclusive admission through settlement, live owner snapshots and a passing child non-inheritance control. |
| Durable ledger and settled reservations | PASS | Nine sealed receipts, all pending fields null, conservation of debits and credit, and no measured-CPU substitution for the fault. |
| Drainage after clean stop and kill | PASS | Reserve stop and CAL COMMON kill both drained. The independent CPU-loss witness records disappearance of its exact cgroup. |
| Restart from a durable prefix | PASS | CAL COMMON recovery reached FINAL; publication-gap recovery completed FINAL against the original publication. |
| Independent recovery of both CAL groups | PASS | Verified COMMON reused, only missing S2_DEV produced, and six thresholds reconstructed and sealed. |
| CAL pairing across priors | PASS | Frozen CAL requests use the same ordered `CAL_NULL` index keys for both priors. CAL manifests and independent replay cover both cohorts. |
| Partition admission guard | PASS | Insufficient COMMON reserve yields `BLOCKED_RESOURCE` after DEV and before either CAL partition. |
| Rejection of invalid authority | PASS | Re-entry attempts without the written decision were refused. Written decisions and current inventories were validated against sealed token, binding and receipt. |
| Continuous/resumed scientific payload identity | PASS | Eight CSVs, 22 sidecars and 22 NPZ files match byte for byte. |
| Realization identity | PASS | The continuous run and both completed recoveries carry the same realization ID. |
| Partition and export integrity | PASS | Last-receipt inventories and FINAL-to-manifest links rechecked. Independent audit validated the aggregate schema and exports. |
| Independent pre-ALT and ALT audit | PASS | Two separately sealed passes on continuous and resumed publications. Each ALT report cites its verified input seal. |
| Descriptive scope | PASS | All three publications have the descriptive summary and 28 descriptive paired contrasts with empty hypothesis fields for contrasts. |
| MANUAL_FALLBACK | PASS | The native reader returned the persisted notification for the interrupted token. The outer callback was separate and delivered after settlement. |
| Historical publication protection | PASS | All four base inventories, file bytes and 20 CSV digests rechecked after qualification. |

### §4.5 dedicated CAL10K probe

| Criterion | Verdict | Finding |
| --- | --- | --- |
| Actual scale of 10,000 | PASS | Two groups of 10,000, six full-shape policy scans. |
| Representative scientific and operational path | PASS | Native fitting, projection, policy scans, serialization, verification, and phase seal. The observer records local function timings and cgroup counters. |
| Zero ALT generation and reading | PASS | All three ALT counters zero and the durable inventory stops at CAL. |
| Disjoint qualification seed domains | PASS | CAL10K seed 323203, Smoke 323204, Pilot 323202 and Full 323201. Distinct frozen seed-plan SHA-256 values. |
| Aggregate memory measured | PASS | Cgroup `memory.peak=4084879360`, 8 GiB `memory.max`, memory events all zero. |
| Partition times measured | PASS | 343.095001 s COMMON and 342.709083 s S2_DEV including persistence and verification. |
| NPZ limits | PASS | Both CAL NPZ files 240,826 bytes, maximum staged NPZ 1,560,256 bytes, strictly below 50 MiB. |
| Restart cost measured | FAIL | Verified sealed-lineage re-read measured 11.822 ms and reduced native recovery measured 35.954471 s producer wall. An end-to-end interrupted native restart at CAL10K was unexercised. |
| Operational margins | PASS | 1,302.046977 s to the operative deadline and 4.195660 GiB measured memory headroom. |
| Admission reserve consistent with evidence | PASS | Native 900 CPU-s and 1,000 wall-s per group both exceed measured group costs and fit the 2,000 s application horizon on the probe. |
| Qualification isolation from Full | PASS | The sealed records belong exclusively to the independent qualification design. The Full root remains unopened. |

## Frozen Full descriptor and proposed operating envelope

The Full descriptor has `design_id` `f80be9468647530d3875c2cf0cd76db4f8db6c7f500906d9ec7c0520fae44c8e` and JSON SHA-256 `24b17841e9340047f73a263993707846fd62bc953fd643aad536069827135f96`. Its exact envelope is `jobs_max=1`, `memory_max_gib=8`, `wall_seconds_per_invocation=2700` and `cpu_hours_max=6.0` (21,600 CPU-s). `cal_reserves` is absent from the Full JSON descriptor. It is an operational field of the launch intent. The executed CAL10K intent supplied exactly `{cpu_seconds: 900, wall_seconds: 1000}` for each of COMMON and S2_DEV, with `application_wall_seconds=2000`. The Full reserves below are proposed values for future written authority. [Frozen Full descriptor](../logs/stream-32-t7-p1-p4/a2/r12-describe-full.json) · [Executed CAL10K intent](INTENT-stream-32-t7-p1-p4-qual-cal10k-20261128.json)

| Frozen Full field | Exact value | Comparison with CAL10K |
| --- | ---: | --- |
| `jobs_max` | 1 | CPU 0 singleton observed. |
| `memory_max_gib` | 8 | Peak 3.804340 GiB; 4.195660 GiB measured headroom. |
| `wall_seconds_per_invocation` | 2,700 | 699.914 s from admission record to sealed probe receipt; the 2,000 s application threshold retained 1,302.046977 s. |
| `cpu_hours_max` | 6.0 | Probe debit 694.602425 CPU-s, about 3.22% of the Full root cap; this covers both CAL groups and the probe's reduced setup and DEV. |
| `cal_reserves` | Absent | The probed reserve of 900 CPU-s and 1,000 wall-s per group exceeded the largest observed group CPU and wall costs, 341.406565 CPU-s and 343.095001 s. |

### Proposal for written Full authority

| Control | Proposal |
| --- | --- |
| Scope | Frozen Full `f80be9468647530d3875c2cf0cd76db4f8db6c7f500906d9ec7c0520fae44c8e`, with its own binding and seed domain |
| CPU and memory | One worker and CPU affinity fixed to one core, single-thread BLAS, CPU accounting, 8 GiB hard `MemoryMax`, 21,600 CPU-s cumulative for the Full root |
| Invocation | 2,700 s external wall, 2,000 s application horizon, 2,722 CPU-s initial reservation, measured drain and sealed receipt before releasing the lock |
| CAL partition admission | At least 900 CPU-s and 1,000 wall-s of residual credit per pending group. Check before production. Preserve COMMON for authorized re-entry when S2_DEV lacks margin. |
| Other Full work | Keep NULL_PLAN, 1,000-row HOLD blocks, ALT families and publication checkpoints in the frozen order. Begin a fresh authorized invocation for a long pending unit when its measured reserve cannot fit. Treat sizing figures below as planning estimates for the unmeasured Full stages. |
| Disk and observability | A1 allocates at least 2 GiB free space and projects about 243.1 MB of raw staged arrays at the HOLD cap. Keep the 50 MiB single-file limit and capture cgroup peak/events before exit as in CAL10K. |

The A1 formula `ceil(1.25 × max measured + 60 s)` gives 487 CPU-s and 489 wall-s for the measured CAL group. The proposed 900/1,000 s reserves retain a larger allowance for verification and timing variability. The frozen Pilot uses 200 CAL rows, 200 ALT rows, one worker, 8 GiB, 2,700 s wall and 7,200 CPU-s. Its workload covers the smaller operational path and its descriptive objectives. As a planning anchor, the measured slowest 10,000-row policy scan gives about 66 s of scan work for six cells on a 1,000-row HOLD block, about 131 s for 2,000 NULL_PLAN rows, and about 525 s for 2,000 ALT rows over four families and six cells. These linear scan-only estimates exclude generation, validation, DEV, serialization, bootstrap and audit, and provide no runtime or memory ceiling. Full DEV, HOLD, ALT, bootstrap and audit durations at their frozen sizes remain unmeasured. [A1 Full sizing](plans/plan-32-t7-p1-p4.md) · [Pilot descriptor](../logs/stream-32-t7-p1-p4/a2/r12-describe-pilot.json)

The measured partition and memory margins support waiving Pilot for the CAL sizing objective if the researcher accepts the remaining restart-cost limitation. A scientific Pilot remains a separate decision for its 200-row descriptive assessment and operational rehearsal. The reduced restart, exact equality and CAL10K re-read address the observed recovery path. A measured end-to-end long restart would require a distinct written qualification mandate before a further invocation. Stop here for the researcher's acceptance, decision on Pilot or written dispensation, and any `FULL_GO`. [Detailed requirement](CODEX-stream-32-t7-p1-p4-PROMPT_03.md#46-décision-de-passage-à-la-porte-suivante)
