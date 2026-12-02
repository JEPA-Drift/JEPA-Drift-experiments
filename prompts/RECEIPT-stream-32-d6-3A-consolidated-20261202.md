# Stream 32-D6 · Gate 3A consolidated receipt

**Both signed synthetic profiles closed.** The host demonstrated read-only admission, singleton affinity, measured cgroup drain, ledger reconciliation, callbacks, a FINAL-only continuation, and both independent smoke audit passes. The host interruption and continuous-versus-resumed comparison cases listed below remain open. This receipt covers the synthetic qualification.

## Sealed outcomes

- **qual-smoke** closed with exit 0 and 25 journal entries at `426e32862de71468e667a7541c06424385afb34f99301a52d613679e5252ee6c`. Both PRE_ALT and ALT returned PASS. The ALT receipt embedded in the publication intent hashes to `fa3760292b2a816f6b690c6690f8445805427ba536d7546c76182d7e9d3abb5e`. The published realization is `1d0512e5f300d2693e930609f8cf21b4d36734eb2f6012ae46acc8d376dee2f5`. The FINAL SHA-256 is `5ff9f6434b120757a010dce0eb6ecfb1de6aa7d72e58f462a49a7e4a63660e4a`. All 10 payload byte lengths and hashes matched the audit and FINAL. [Published FINAL](../logs/stream-32-d6/qualification/qual-smoke/results/d6-qual-smoke-f2261a7c4afdf739/FINAL.json) · [Publication intent](../logs/stream-32-d6/qualification/qual-smoke/runs/qual-smoke-f2261a7c4afdf739/FINAL/publication.json)
- **qual-cal10k** closed with exit 0 after SETUP, DEV and CAL. Its journal has 90 entries at `63c0de22b289e0e62194df3e471f9753d6001fdddbe1d6c19eac59c5e8362675`. CAL contains 79 contiguous partitions (78 × 128 + 16) with 10,000 shared paths across six cells. DEV selected multiplier 4 on the synthetic fixture, giving two distinct priors across three policies. A read-only check recomputed all six global null ranks, thresholds, input-column hashes and exceedance counts from the sealed maxima. Each cell has rank allowance and exceedance count 499. CAL phase SHA-256 is `27fae79490c01c7df28e9aaea36b3205ccf82e0640f1e8e663c8f3123f9b8780`; derived calibration SHA-256 is `c091e647f33fcc91abd013ce1d6702671518ad36acd2065c78293e63bfe9d484`. The journal ends at CAL. [Phase](../logs/stream-32-d6/qualification/qual-cal10k/runs/qual-cal10k-8e973ab9ac0deec9/CAL/PHASE.json) · [Derived calibration](../logs/stream-32-d6/qualification/qual-cal10k/runs/qual-cal10k-8e973ab9ac0deec9/CAL/DERIVED.json)

## Host measurements

| Invocation | Outcome | CPU s | Wall s | Peak MiB | Affinity observations | Runtime receipt SHA-256 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| [8107868b](../logs/stream-32-d6/qualification/qual-smoke/runtime/qual-smoke-f2261a7c4afdf739/receipts/8107868b-0ac6-4082-8651-93aa287d3d08.json) | Stop before first SETUP partition, fixture files absent | 1.234118 | 2.045951 | 138.39 | 3 | `a780041d2ca06f4a58392ec7c9f6eadce92dd6722c9ba48aa6596ff2788d3178` |
| [1bed4525](../logs/stream-32-d6/qualification/qual-smoke/runtime/qual-smoke-f2261a7c4afdf739/receipts/1bed4525-b576-43a3-83ec-293837aeb03e.json) | Six sealed phases and private candidate, results directory absent | 159.108302 | 160.338420 | 304.56 | 317 | `f9f5f125957d855af32482d2c049a180f265aa4884c5812775184dab27e3a663` |
| [ddf1d718](../logs/stream-32-d6/qualification/qual-smoke/runtime/qual-smoke-f2261a7c4afdf739/receipts/ddf1d718-03c5-4a2b-9dda-17e51439533a.json) | FINAL-only resume, ALT audit PASS and publication | 56.779588 | 57.495996 | 309.86 | 113 | `e2fb8abbc126851578bc7e9c34b48e244c0787be29c47a9a8afac949d5c3eda8` |
| [cd19c6e4](../logs/stream-32-d6/qualification/qual-cal10k/runtime/qual-cal10k-8e973ab9ac0deec9/receipts/cd19c6e4-8c1d-4914-943a-ea214ec550bb.json) | CAL sealed, exit 0 | 412.331259 | 415.428673 | 247.36 | 823 | `d9664eb65c96363e64d005a5fc1eb682a8af4dfc26b5448b796daa7cc3ee9433` |

Across both ledgers, the four invocations used **629.453267 CPU-s** and **635.309040 s** of measured invocation wall time. Every receipt recorded `MEASURED`, drainage at `POPULATED_0`, zero lost counters and zero memory events. The two terminal ledger balances were 21,382.877992 CPU-s for smoke and 21,187.668741 CPU-s for CAL. Each invocation reserved 2,722 CPU-s.

The CAL invocation delivered **145.51 path–cell pairs per CPU-s** and **144.43 per wall second**, charging SETUP, DEV and runtime overhead to the 60,000 CAL pairs. The file timestamps between the DEV seal and CAL seal differ by 387.787716 s, an approximate CAL interval equivalent to 154.72 pairs per wall second. The cgroup receipt measures CPU and `memory.peak` for the whole invocation. Phase-specific CPU allocation is unavailable. The largest staged files were 3,555,337 bytes in smoke and 959,512 bytes in CAL, below the strict 52,428,800-byte ceiling. The highest observed cgroup peak was 309.86 MiB. Multiplying that observed peak by 1.30 gives 402.81 MiB and 95.08% headroom under 8 GiB. Campaign peak memory remains unmeasured.

## Campaign resource estimate

Use the invocation-level CAL rates above and six effective cells for both profiles. Let P be the producer path–cell count across DEV, CAL, HOLD, ALT_NULL and ALT, and U the same count through ALT_NULL. DEV uses all four multipliers across three policies. Charge P for production, U for PRE_ALT, and P for the independent FINAL pass. FINAL fully rescans the upstream cohorts and samples the endpoints of ALT partitions for score replay. Charging a full ALT scan in the FINAL proxy gives an allowance for that work. Multiply every time estimate by 1.30.

| Profile | Producer (P) | Upstream (U) | Total charged pairs (2P+U) | CPU s ×1.30 | Summed wall s ×1.30 |
| --- | ---: | ---: | ---: | ---: | ---: |
| D6_PRIMARY_DESCRIPTIVE | 249,600 | 201,600 | 700,800 | 6,261 | 6,308 |
| D6_REDUCED_DESCRIPTIVE | 117,600 | 93,600 | 328,800 | 2,937 | 2,960 |

| Proposed invocation group | Primary wall s ×1.30 | Reduced wall s ×1.30 |
| --- | ---: | ---: |
| SETUP, DEV, CAL | 734 | 410 |
| HOLD, ALT_NULL | 1,080 | 432 |
| ALT, including PRE_ALT | 2,247 | 1,059 |
| FINAL independent replay proxy | 2,247 | 1,059 |

The estimated scan and replay workload fits 21,600 CPU-s for either profile. Under the 2,000 s application wall limit, the primary proxy exceeds the limit by 247 s in the long groups. The reduced proxy leaves about 941 s in each long group. Candidate generation, background diagnostics, publication, restart costs and the 10,000-resample bootstrap at campaign scale have no separate measured allowance. The FINAL replay proxy includes no separate charge for building the candidate. These figures support proposing the reduced profile with phase boundaries and retaining the signed runtime gates. They leave the full-size CPU, wall, disk and peak-memory admission unverified. [Plan and envelope](plans/plan-32-d6.md)

Both metadata-only campaign descriptors reproduced the A2 fingerprints on the unchanged base. Primary descriptor-line SHA-256 `1bae1bce2f48af991f1f78a89e2f7aeedc574b0548b3cf9d5ec01668659bb620`. Reduced descriptor-line SHA-256 `4bbd8d494932f3de57580d53679d0117e6042d90573e70968449c1b737ad0ebb`. The scientific capsule was read as metadata and no campaign data were scored. T7 `PENDING_POST_FAST_FORWARD` remains open on main under Option A. [A2 receipt](RECEIPT-stream-32-d6-tech-A2-20261201.md) · [Option A decision](DECISION-stream-32-d6-t7-base-qualification-20261129.md)

## Remaining host resume checks

**Additional host exercises are needed to close the planned resume qualification.** The smoke chain exercised recovery from the empty prefix and FINAL continuation of a sealed candidate on the actual host. R6/R7 fixture tests cover exact prefix and export comparison, boundary pauses, measurement loss and publication-gap recovery. The host still needs a same-fixture uninterrupted reference and an interruption sequence at the CAL and ALT_NULL boundaries, with matching prefix and export SHA-256. Forced reserve exhaustion, loss of a counter and a stop after rename before FINAL still lack native-host evidence. These exercises require separate authority.

The populated campaign draft proposes the reduced design and the first bounded group SETUP, DEV, CAL. Its UUIDv4 awaits signature. Later groups require their own receipt-bound resume authority. [Unsigned campaign draft](DRAFT-D6_RUN_GO-stream-32-d6-reduced-20261202.md)
