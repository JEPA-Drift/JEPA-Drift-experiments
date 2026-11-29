# Stream 32 Student-t7 P1+P4 — corrective A2 receipt addendum

**2026-11-28 UTC.** Corrective R12 finished at 18:04:40 UTC with exit 0 on branch `stream-32-t7-p1-p4`, base `075d62f78811e7729ebf87ead5ca260e9afde7ca`. The verification and the refreshed 31-entry freeze are complete. Gate 3A remains suspended pending a new written `RUNTIME_GO` at 8 GiB for the qualification identities below. [Initial A2 receipt](RECEIPT-stream-32-t7-p1-p4-tech-A2-20261128.md) · [Suspension record](GO-stream-32-t7-p1-p4-runtime-20261128.md) · [Terminal receipt](../logs/stream-32-t7-p1-p4/a2/r12-corrective.exit)

## Native CLI correction

The native `QUAL_SMOKE` finalizer previously sent only the aggregate summary to the exporter. With the original producer bytes, the new resumed fixture published through the native CLI and the independent `--pre-alt` pass produced its seal. The independent `--alt` pass refused the `aggregates.csv` FAIR schema. Fresh reduced native Pilot and Full fixtures passed the same aggregate schema and each emitted 28 paired descriptive contrasts. [RED log](../logs/stream-32-t7-p1-p4/a2/r11-qual-smoke-cli-red-pytest.log)

The one-line producer change routes the exact `T7_P1_P4_QUAL_SMOKE` campaign through the existing descriptive contrast builder. The staged records, export and checkpoint contracts are shared with Pilot and Full. `QUAL_CAL10K` still exits before publication after sealing `CAL`. Independent Codex `xhigh` static review passed before application. After the change the native Smoke publication contains one `DESCRIPTIVE_V_RMST` summary and 28 paired descriptive rows, seven per family. The real `--pre-alt` and `--alt` entrypoints pass with separate reports, and the fixture verifies the input seal SHA-256, realization identity, publication manifest and CSV hashes. The fixture publishes through the CLI without adding contrast rows outside it. [Producer](../experiments/pca_info_online.py#L5730) · [Fixture](../tests/test_stream32_t7_p1_p4_audit.py#L3901) · [GREEN log](../logs/stream-32-t7-p1-p4/a2/r11-qual-smoke-cli-green-pytest.log)

## Verification under the shared execution lock

The job used `.venv/bin/python` 3.12.9 and Torch 2.14.1 from conda-forge. Pytest used `--basetemp=/tmp/jepa-stream-32-t7-p1-p4-A2.M51qgHH5` for the six-file replay and both invocations in `make check`. The supervisor recorded empty stderr and `QUEUE_REQUESTED`. [Job](../logs/stream-32-t7-p1-p4/a2/r12-corrective-job.sh) · [Environment](../logs/stream-32-t7-p1-p4/a2/r12-corrective.environment.log)

| Check | Result | Evidence |
| --- | --- | --- |
| Targeted GREEN | 7 passed, 0 failed, 0 skipped, 523 deselected by the targeted selector, 64.82 s pytest | [GREEN](../logs/stream-32-t7-p1-p4/a2/r11-qual-smoke-cli-green-pytest.log) |
| `make prompts-check` | Exit 0, 34/34, 0.04 s wall | [Registry](../logs/stream-32-t7-p1-p4/a2/r12-corrective.prompts.log) |
| Five R10 files plus `tests/test_stream32_t7_p1_p4_launcher.py` | Exit 0, 1,705 passed, 0 failed, 0 skipped, 0 deselected, 639.92 s pytest, 640.37 s wall | [Six-file replay](../logs/stream-32-t7-p1-p4/a2/r12-corrective.replay.log) |
| `make check` on the available worktree | Exit 0, lint passed, 3,076 passed, 0 failed, 72 skipped, 0 deselected, 1,254.08 s wall | [Repository check](../logs/stream-32-t7-p1-p4/a2/r12-corrective.make-check.log) |
| Historical publications | Exact file inventory and byte identity with the base for `full-gaussian`, `pilot-gaussian`, `t7-full` and `t7-pilot`. All 20 CSV digests match their manifests. The A0 inventory matches for 474 entries and records the approved producer change for the remaining entry. | [Artifact checks](../logs/stream-32-t7-p1-p4/a2/r12-corrective.artifacts.log) |
| Native `--describe` and refreshed freeze | Exit 0, four descriptors, 31/31 manifest SHA-256 checks pass | [Artifact checks](../logs/stream-32-t7-p1-p4/a2/r12-corrective.artifacts.log) |

The six-file replay covers 1,080 original producer, 361 P1+P4 producer, 21 historical native T7, 4 historical auditor, 169 independent P1+P4 auditor and 70 dedicated P1+P4 launcher tests. All four Torch guards and `test_post2019_rows_never_reach_fit_thresholds_stress` ran and passed in `make check`. [Suite counts](../logs/stream-32-t7-p1-p4/a2/r12-corrective.replay.log) · [Guard evidence](../logs/stream-32-t7-p1-p4/a2/r12-corrective.make-check.log)

| Open criterion from the initial receipt | Corrective result |
| --- | --- |
| Complete historical launcher coverage | FAIL, 66 skips for historical launcher fixtures outside this worktree. |
| Complete data-backed coverage | FAIL, 5 D4 skips and 1 `PCA_FULL2000_TRIALS` skip. Coverage for the unavailable fixtures and data is due on `main` after the separately authorized Prompt 4 fast-forward. |
| `make check` within 300 s | FAIL, 1,254.08 s wall, 954.08 s over budget. The prior written deviation covered the original 1,219.67 s observation. Record the corrective measurement alongside it in `docs/DEVIATIONS.md` at Git closeout. |

## Refreshed design identities and SHA-256

The four raw YAML files match their initial SHA-256 values and retain `authorization: null`. In each descriptor, the producer SHA-256 is the sole changed field. The four seed plans, science settings and envelopes match the initial descriptors. The two qualification descriptors each specify one worker, 8 GiB, 7,200 CPU seconds per root and 2,700 wall seconds per invocation. The prior Gate 3A aggregate ceiling was 14,400 CPU seconds. [Archived initial descriptors](../logs/stream-32-t7-p1-p4/a2/initial-freeze/) · [Fresh artifact receipt](../logs/stream-32-t7-p1-p4/a2/r12-corrective.artifacts.log)

| Draft | New `design_id` | Descriptor JSON SHA-256 | Raw YAML SHA-256 |
| --- | --- | --- | --- |
| [QUAL_SMOKE](../logs/stream-32-t7-p1-p4/a2/r12-describe-qual_smoke.json) | `82f1d3d0d6913dce28ad2eaf3c9854648818bb718b9e89bbb36e7631e96072d9` | `fa56815846ff85a5a3f392e679e70bed7695dde3a950374fff9e82c61c8b05a5` | `e766ea62ed07fe0e4193c786c5afff8554fb9e804462f6a82b4b82f00485a941` |
| [QUAL_CAL10K](../logs/stream-32-t7-p1-p4/a2/r12-describe-qual_cal10k.json) | `efd67ea782ecb38134d08958406cfd9569810957d8b341c8e98afd517d3816ff` | `5544189be75e8d8ba00616a2186271ad368a184ddd16d47437c0fba7320aca9d` | `e26f4f1b5cb62ef6b39204fd9528e84b4bd298faf01f2659a90b84ce27650b83` |
| [Pilot](../logs/stream-32-t7-p1-p4/a2/r12-describe-pilot.json) | `e06eba1fd150d419dd209c0f37759a2634c7cd73cb9c542570c137c8d4418786` | `05a93dfa0f397eff13a9833dd40809da4c5252f8b357927e277249b0644ca686` | `425944b800898da7be33d84c77230bf6edcbdcbbabccea61d77dd444be1f35a5` |
| [Full](../logs/stream-32-t7-p1-p4/a2/r12-describe-full.json) | `f80be9468647530d3875c2cf0cd76db4f8db6c7f500906d9ec7c0520fae44c8e` | `24b17841e9340047f73a263993707846fd62bc953fd643aad536069827135f96` | `511f13cdbd2a82bb44bb14bb9dbf293a85481260f730f2eb5edd061fcc59a97e` |

The refreshed freeze SHA-256 is `f181aa8917a3c7b776697a9003cb32d2f32de3d2eb6c4bdd0c1f8cf125d82b03`. The path inventory matches the original 31 entries. Five entries have new hashes, covering the producer and the four JSON descriptors. The original manifest is archived with SHA-256 `59ac77beae3793bb6f24117cc5a26d1f24e131a48a3c71bc16049f4ab41da4ed`. [Refreshed freeze](../logs/stream-32-t7-p1-p4/a2/r12-frozen-qualification.sha256) · [Initial freeze](../logs/stream-32-t7-p1-p4/a2/initial-freeze/r12-frozen-qualification.sha256)

| Evidence | SHA-256 |
| --- | --- |
| `experiments/pca_info_online.py` | `09a88d3c8946ab68d6612735ba93c0c8dd10a80f2c101d07f40f11a4406bc20f` |
| `tests/test_stream32_t7_p1_p4_audit.py` | `61eb40b4dadcc464d264270b4732998353771c5fdf9e2881ae00814492da53da` |
| [Corrective inputs](../logs/stream-32-t7-p1-p4/a2/r12-corrective.inputs.sha256) | `0be6148aba482845ddd2cc7706c113c9adeb29fa7c93affa4dfee995bc66ad9e` |
| [RED log](../logs/stream-32-t7-p1-p4/a2/r11-qual-smoke-cli-red-pytest.log) | `5edaacd1d2c2e2ed604933e642ca504db0631ed5381f049a85451397cdc2fc5d` |
| [GREEN log](../logs/stream-32-t7-p1-p4/a2/r11-qual-smoke-cli-green-pytest.log) | `c61319be74055b1408eb15e0e9d15f7199d5769d9e152ae250afaefe10432f30` |
| [Prompt registry log](../logs/stream-32-t7-p1-p4/a2/r12-corrective.prompts.log) | `1e1c3c03717aeb83b3c99177facf50ad2e0f9b52e30e20bf25114b681eab5c0d` |
| [Six-file replay log](../logs/stream-32-t7-p1-p4/a2/r12-corrective.replay.log) | `d0fb707f7e67a3697bc1a07faf544e8a32c6d8f673ed7cff65009cbe40740618` |
| [Repository check log](../logs/stream-32-t7-p1-p4/a2/r12-corrective.make-check.log) | `bd4a2acb118c4749dad5858c64d592d3750632f3f341667ae86a1f3df7202730` |
| [Artifact log](../logs/stream-32-t7-p1-p4/a2/r12-corrective.artifacts.log) | `8795cfc926d2c890fcf4ead37e6943c5235b27757ec167f5e7002ccbd989e8a5` |

The three prior machine decisions still read `RUNTIME_GO_SUSPENDED`. The correction exercised synthetic test fixtures and `--describe` only. Runtime qualification and the actual CAL 10,000 resource measurements remain pending. The next gate requires a new written `RUNTIME_GO` at 8 GiB binding the two refreshed qualification IDs, their raw YAML digests and the refreshed manifest. Pilot, Full and Git closeout require separate authority. [Gate 3A mandate](CODEX-stream-32-t7-p1-p4-PROMPT_03.md)
