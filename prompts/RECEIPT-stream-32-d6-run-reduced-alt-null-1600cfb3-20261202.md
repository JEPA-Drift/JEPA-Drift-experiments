# Stream 32-D6 · Reduced campaign · Receipt at ALT_NULL

**CLOSED at ALT_NULL with exit 0.** HOLD and ALT_NULL each sealed 4,000 paths in 32 partitions. The three effective cells retain their CAL thresholds and DEV-to-COMMON aliases. The journal verified through entry `000118.json`, with five closed phases and zero orphans. [Signed RESUME_GO](GO-stream-32-d6-resume-reduced-hold-alt-null-1600cfb3-20261202.md)

| Binding | SHA-256 |
| --- | --- |
| Intent | `725df1f72c2e79110de71ab3f5716dc5ba11822070f64ef53f7e0f2c77794e8c` |
| Runtime receipt | `bd9939d02aa61af24ace0789d1072fedbf4235e2c1729bfcf5ac62031135810d` |
| Journal head, 119 entries | `4b7c8301439f129cca1df200f2f6c7898386ebc3d8052f8cacb32fe048fe0504` |
| HOLD phase | `813b64fbd2e208ac2c4bf0f66c20ccd890b6767a419228132e55cbdfbf0cf7f8` |
| ALT_NULL phase | `98058a4e810e900049eacfcdb46571f5f638eebf409555b0a771ffd7e22bae3f` |
| PRE_ALT request | `c811f13b3e684f2a0622291df524fbe571713f1df3edf4fdcf71438e4dbeb309` |
| ALT_NULL prefix for 1,000 injections per family | `9a48983301d25aa49f2dc6f9daf8e66bf19a7ca05f9ea163bdf3443a413b968c` |

The invocation debited **161.839780 CPU-s**, ran for **163.373586 s** wall time and reached **291,143,680 bytes (277.66 MiB)** peak cgroup memory. The receipt recorded `MEASURED` through `POPULATED_0`, 323 affinity observations and zero lost counters or memory events. The callback was acknowledged and the ledger closed without a receipt gap. The campaign balance is **21,221.634835 CPU-s**, above the 2,722 CPU-s reserve. [Exact runtime receipt](../logs/stream-32-d6/runtime/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/receipts/1600cfb3-0ff8-4c90-8292-797b147842f3.json) · [Journal head record](../logs/stream-32-d6/runs/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/journal/000118.json)

## Descriptive null checks

Read-only counts use the sealed first alarms and check agreement with the sealed maxima and thresholds in every partition. Bounds are the two one-sided 95% Clopper–Pearson bounds, conditional on the realized fit, threshold and block. The descriptive transport criterion is 6%. The independent integrity audit is pending. [HOLD phase](../logs/stream-32-d6/runs/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/HOLD/PHASE.json) · [ALT_NULL phase](../logs/stream-32-d6/runs/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/ALT_NULL/PHASE.json)

| Block | Effective policy | Alarms | FPR | CP lower | CP upper | Status |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| HOLD | INFO | 366/4,000 | 9.150% | 8.410% | 9.935% | NULL_FAILED |
| HOLD | PREFIX | 1,252/4,000 | 31.300% | 30.092% | 32.528% | NULL_FAILED |
| HOLD | FULL_K | 3,596/4,000 | 89.900% | 89.082% | 90.674% | NULL_FAILED |
| ALT_NULL | INFO | 1,522/4,000 | 38.050% | 36.782% | 39.331% | NULL_FAILED |
| ALT_NULL | PREFIX | 2,102/4,000 | 52.550% | 51.238% | 53.859% | NULL_FAILED |
| ALT_NULL | FULL_K | 2,817/4,000 | 70.425% | 69.215% | 71.613% | NULL_FAILED |

All six lower bounds exceed 6%. Mandate 03 excludes gain claims for the affected comparisons and permits descriptive ALT collection after an independent integrity PASS. Thresholds, cells and cohort sizes stay fixed.

## Mechanical delegation gate

The PRE_ALT directory holds the bound request and awaits the independent seal. The qualified worker computes and installs the seal inside the ALT invocation, before the first ALT partition. The standalone auditor writes outside staging and has no separate measured, ledger-backed invocation in the qualified launcher. The amendment requires the seal before submission, so its stop clause applies. No ALT worker was submitted. [PRE_ALT request](../logs/stream-32-d6/runs/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/PRE_ALT/request.json) · [Qualified phase driver](../tools/ops/stream32_d6_runtime.py#L847) · [Amendment](AMENDMENT-stream-32-d6-mechanical-resume-20261202.md)

The unsigned proposal binds a new ALT-only invocation to the 119-entry journal and explicitly places the independent audit at the qualified worker's pre-draw gate. [Proposed RESUME_GO](DRAFT-RESUME_GO-stream-32-d6-reduced-alt-20261202.md)
