# JR02 technical qualification evidence

## Amendment 10 — renewed qualification and independent review

Status is `TECHNICAL_EVIDENCE_SEALED_W_C_PENDING`. The registered source seal `55b5634fe50709d56e55a70ea20f432eca38f57c0504cf34a4c77e933b61549b` binds all 50 inputs under registry SHA-256 `52d41ed7066ee7d74ac502eb8fc560e23953b8785af676d58bb981c6c8a556bf`. The ten reservation pins include the effective SPEC SHA-256 `75ac94a3d356fb7698262d619d44a318a020f6173541c0d729ff4212e8f15cb6`. The historical SPEC, base GO, descriptor, and plan remain pinned. C checked that the only SPEC edit aligns the FD9 interval in §6 with the common contract §0.3.

| Evidence | Result |
| --- | --- |
| RED `3121abec59914561c1beb08221d14a81177f99aa75987e46dfcd2cab08a4b1d7` | 15 expected failures and three passes. The three live wrapper fixtures demonstrated sealed receipt visibility at callback entry and separate notification. |
| GREEN `85d039ec85f88b1b8ad952d426df02a771aeb59dc386d470470d7a2d7f04df18` | 109 passed with zero skips under FD9. Tests exercise full-key source binding, two ALT families sharing a cell, false null statistics, independent allocation and calibration identity, and worker module origins. |
| Isolated T08 `fdc510a19af77bad6d5369f44ef9b02dafc9820068286093b0b4b3a5acd5aea4` | Live SIGTERM and SIGKILL, fail-closed restart, bad manifest, residual member and callback failure. The callback stub acquired the private FD9 fixture lock and observed the already sealed receipt, ledger and terminal marker. |
| Four QUAL pools N=32 | Pool sizes 1, 2, 4 and 8 have identical listing SHA-256 `c9e21c639aece0f8d2bf8aed49ad092b3fefc4d0ebffe9e2578cc5148986a2b1`, moments, and scan results. Each supervisor attested 41 project modules and each worker 37. Eight shards, 59 payloads and 43 role coordinates per run. Pool 1 reconciled one committed shard. D1 CHECK failed on the fixture. |
| PROFILE N=239 | Two T1 steps on 128 training days gave `NO_ELIGIBLE_CHECKPOINT`. The 64-day extraction and eight H250 paths used frozen initial weights. Batch 64 and 128 had identical scores. The profile attested 40 project modules. |

The batch-256 guard computed `2242945024 * 256 // 64 = 8971780096` bytes using the process-lifetime peak RSS observed at the end of batch 64. The reserved cap was 8589934592 bytes. The result is `NOT_MEASURED` with reason `CUMULATIVE_RSS_HEURISTIC_GUARD`. This calculation gives no batch-256 RSS measurement. The T1 profile provides no B throughput estimate.

Cumulative usage for the outer qualification budget is 34 jobs, 4233.890023 CPU seconds and 1372 wall seconds. This includes the infrastructure charge of one slot, 3000 CPU seconds and 375 wall seconds for the first RED submission. Measured outer totals are 33 jobs, 1233.890023 CPU seconds and 997 wall seconds. Isolated T08 cgroups have separate observations. Per-job disk figures are retained apparent bytes at attestation. Peak disk use was unmeasured.

### Amendment 10 sealed run evidence

The qualified read-only launcher receives the following JSON records through this Markdown input. The readable renderings contain the same JSON values as the separately hashed artifacts. The attestation omits private paths to isolated fixtures and callback tokens.

#### ATTESTATION-QUAL-PROFILE.json

SHA-256 `16d5c956a6d6fb0412b877b018cea87b82b88814c989f047d719180c30bac522`.

```json
{
  "cumulative_budget_usage": {"cpu_jobs":34,"cpu_usage_us":4233890023,"memory_peak_bytes":2262167552,"wall_seconds":1372},
  "cumulative_measured_outer_worker_usage": {"cpu_jobs":33,"cpu_usage_us":1233890023,"memory_peak_bytes":2262167552,"wall_seconds":997},
  "design_id": "0454887c02d3190d2aa3f275b9b400c5da6e642e9b700a97a8a5d0b04dd0f4be",
  "disk": "apparent retained byte counts per job at attestation; peak disk usage unmeasured",
  "executions": [
    {
      "audit_remediation_amendment_sha256": "f11c278daed4c0462c5b7bf4156ae0de767ddfec6c747b567979c801ca2a37ba",
      "base_go_sha256": "ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303",
      "conservative_charge": {"cpu_jobs":1,"cpu_usage_us":3000000000,"reserved_ram_bytes":4294967296,"wall_seconds":375},
      "coordination_sha256": "2ae1730239a3a6d4a1c2b1714d623ccb676abed8842dd2bc4a581a8beffc4fe1",
      "disk_peak_observed_bytes": null,
      "disk_retained_apparent_bytes": 12147,
      "drained": true,
      "ledger": "CLOSED",
      "measured": {"cpu_usage_us":null,"memory_peak_bytes":null,"wall_seconds":null},
      "outcome": "INFRASTRUCTURE_FAILURE",
      "phase": "AUDIT10_RED",
      "qualification_result": {"accepted":false,"status":"NOT_RUN","terminal_worker_receipt_present":false,"tests_executed":0,"worker_exit":null},
      "receipt_sha256": null,
      "reservation_sha256": "5ace3a28835b3a1b9dd727051895676542037080ec9ba4af732694f7e0be7323",
      "session": "5e252b18-d6a2-4c8c-9c1c-159c02af6c51",
      "source_seal_sha256": null,
      "submission_limits": {
        "cpu_quota_percent": 800,
        "properties": [
          "CPUAccounting=yes",
          "CPUQuota=800%",
          "KillMode=control-group",
          "MemoryAccounting=yes",
          "MemoryMax=4G",
          "RuntimeMaxSec=360s",
          "TimeoutStopSec=15s"
        ],
        "stop_timeout_seconds": 15,
        "submitted_utc": "2026-12-11T23:11:14.153Z",
        "wall_seconds_reserved": 360
      },
      "tdd_worker_sha256": "6eb2082819e77cea7b34bc1b31c9986f01222f9e2e2ef573ceabcd6c1610b28d",
      "wrapper_manifest_sha256": "532f54b81f0c9c84c8b02dd986d669dce26783d14959d3f837b50d88b8378503"
    },
    {
      "audit_remediation_amendment_sha256": "f11c278daed4c0462c5b7bf4156ae0de767ddfec6c747b567979c801ca2a37ba",
      "base_go_sha256": "ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303",
      "caps": {"cpu_jobs":1,"cpu_seconds_reserved":2880,"gpus":0,"ram_bytes":4294967296,"wall_seconds_reserved":360},
      "coordination_sha256": "d9ca60ad7fd12a85f9b358072f2eaf42174263a1cc3c68a59c7b6e52d9e7505e",
      "disk_peak_observed_bytes": null,
      "disk_retained_apparent_bytes": 34192,
      "drained": true,
      "exit": 1,
      "fd9": "HELD_DURING_RUN",
      "ledger": "CLOSED",
      "notification": "QUEUE_REQUESTED",
      "notification_queue_exit": 0,
      "notification_sha256": "019b9e19ffa59ccd44660bb656a53c23fa03592d5573a70ef21f2a3c1a9f1e9c",
      "observed": {"cpu_usage_us":12399292,"memory_peak_bytes":519770112,"wall_seconds":20},
      "parent_receipt_sha256": "5ace3a28835b3a1b9dd727051895676542037080ec9ba4af732694f7e0be7323",
      "phase": "AUDIT10_RED",
      "receipt_sha256": "3121abec59914561c1beb08221d14a81177f99aa75987e46dfcd2cab08a4b1d7",
      "reservation_sha256": "e686429416a846a7029963532eb6eb2b6c7e4a2663c35da2b53c044958325062",
      "runtime_budget": null,
      "session": "f8f973ec-824b-4e20-8d19-a49c8e1f4899",
      "source_seal_sha256": null,
      "task_cost": null,
      "tdd_worker_sha256": "4d94bf5970c0dac374b760a5262c9d79376641138a7ff81b38fb4b0a12557f2a",
      "workers": null,
      "wrapper_manifest_sha256": "532f54b81f0c9c84c8b02dd986d669dce26783d14959d3f837b50d88b8378503",
      "wrapper_sha256": null
    },
    {
      "audit_remediation_amendment_sha256": "f11c278daed4c0462c5b7bf4156ae0de767ddfec6c747b567979c801ca2a37ba",
      "base_go_sha256": "ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303",
      "caps": {"cpu_jobs":1,"cpu_seconds_reserved":2880,"gpus":0,"ram_bytes":4294967296,"wall_seconds_reserved":360},
      "coordination_sha256": "d9ca60ad7fd12a85f9b358072f2eaf42174263a1cc3c68a59c7b6e52d9e7505e",
      "disk_peak_observed_bytes": null,
      "disk_retained_apparent_bytes": 45968,
      "drained": true,
      "exit": 0,
      "fd9": "HELD_DURING_RUN",
      "ledger": "CLOSED",
      "notification": "QUEUE_REQUESTED",
      "notification_queue_exit": 0,
      "notification_sha256": "019b9e19ffa59ccd44660bb656a53c23fa03592d5573a70ef21f2a3c1a9f1e9c",
      "observed": {"cpu_usage_us":171022142,"memory_peak_bytes":2188046336,"wall_seconds":119},
      "parent_receipt_sha256": "3121abec59914561c1beb08221d14a81177f99aa75987e46dfcd2cab08a4b1d7",
      "phase": "AUDIT10_GREEN",
      "receipt_sha256": "85d039ec85f88b1b8ad952d426df02a771aeb59dc386d470470d7a2d7f04df18",
      "reservation_sha256": "9882c28c98d6d53fde234d173e1d9cc115b7cbf5ca14e8dc1733e0031e3c40ad",
      "runtime_budget": null,
      "session": "0bfdc024-ffd3-4474-b0c9-e5552341d16d",
      "source_seal_sha256": null,
      "task_cost": null,
      "tdd_worker_sha256": "4d94bf5970c0dac374b760a5262c9d79376641138a7ff81b38fb4b0a12557f2a",
      "workers": null,
      "wrapper_manifest_sha256": "f6989fb94fec9cc2dc2b231a95953c997a85723bd5d0b38142204ef1b4a13479",
      "wrapper_sha256": null
    },
    {
      "audit_remediation_amendment_sha256": "f11c278daed4c0462c5b7bf4156ae0de767ddfec6c747b567979c801ca2a37ba",
      "base_go_sha256": "ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303",
      "caps": {
        "cpu_jobs": 1,
        "cpu_seconds_reserved": 1940,
        "disk_bytes_total": 134217728,
        "gpus": 0,
        "ram_bytes": 4294967296,
        "runtime_max_seconds": 480,
        "wall_seconds_reserved": 485
      },
      "check": {
        "center_error": 0.5538015116807451,
        "condition": 1.0000000000000062,
        "covariance_error": 1.0277725857012454,
        "readout_id": "622cfc0d009bc3947873dda6f34096f0362d975daae05ae11dfe2c1bbaec674d",
        "sin_theta_max": null,
        "status": "FAIL"
      },
      "coordination_sha256": "52d41ed7066ee7d74ac502eb8fc560e23953b8785af676d58bb981c6c8a556bf",
      "disk_peak_observed_bytes": null,
      "disk_retained_apparent_bytes": 581437,
      "drained": true,
      "exit": 0,
      "fd9": "HELD_DURING_RUN",
      "fit_moments_sha256": "5369f0f0e39967fb89f10038caf7f14db1c5617323fc109153a19c7333d30ecf",
      "ledger": "CLOSED",
      "listing_sha256": "c9e21c639aece0f8d2bf8aed49ad092b3fefc4d0ebffe9e2578cc5148986a2b1",
      "notification": "QUEUE_REQUESTED",
      "notification_queue_exit": 0,
      "notification_sha256": "657a55b8d6c36f882bdd296abb666395360fd355d85003935297913471069fe5",
      "observed": {"cpu_usage_us":27289018,"memory_peak_bytes":507838464,"wall_seconds":27},
      "parent_receipt_sha256": "85d039ec85f88b1b8ad952d426df02a771aeb59dc386d470470d7a2d7f04df18",
      "phase": "QUAL",
      "phase_manifest_sha256": "57f298e38ddf15d533a2cb00ae70525f58ddb980e07fb8940d9177814f3a929e",
      "receipt_sha256": "a06e2bff3ec4e2319fbf2a53138efc59c3c4bc81ff2fd1da040c5aef4541f8b0",
      "reconciled": 1,
      "reservation_sha256": "13c56df5b49cbbe13e6cfcc5fa833934cee4db5369125fc7b8003d40c789bbb9",
      "runtime_budget": {
        "cpu_jobs": 8,
        "cpu_seconds_total": 1920,
        "disk_bytes_total": 134217728,
        "gpus": 0,
        "ram_bytes": 4294967296,
        "wall_seconds_per_unit": 480,
        "wall_seconds_total": 480
      },
      "scans": {
        "FULL": {
          "fixture_hit_count": 1,
          "partition": {"flagged_splits":0,"max_abs":0,"near_threshold_paths":0},
          "rank": {
            "alarms": 0,
            "maxima_sha256": "217c65a47d61e64e3b7b4fe4b70586afb806f2bfd2ec4d9550d2f2f2e30f7b80",
            "n": 24,
            "order_index": 23,
            "order_stat": 0.7468197296338023,
            "r": 0,
            "status": "CALIBRATED",
            "threshold": 0.7468197296338024
          },
          "witness": "MATCH",
          "witness_agreement": {"flagged_splits":0,"max_abs":4.440892098500626e-16,"near_threshold_paths":0},
          "witness_paths": 16
        },
        "INFO": {
          "fixture_hit_count": 1,
          "partition": {"flagged_splits":0,"max_abs":0,"near_threshold_paths":0},
          "rank": {
            "alarms": 0,
            "maxima_sha256": "46c20d2a9677b9392eec9b4eac4be21dd82988359544fdd6e8ae0524ba80c514",
            "n": 24,
            "order_index": 23,
            "order_stat": 0.3844719431663073,
            "r": 0,
            "status": "CALIBRATED",
            "threshold": 0.38447194316630734
          },
          "witness": "MATCH",
          "witness_agreement": {"flagged_splits":0,"max_abs":1.942890293094024e-16,"near_threshold_paths":0},
          "witness_paths": 16
        }
      },
      "session": "4754c2f9-54df-4461-8bec-1da01a6a4540",
      "source_seal_sha256": "55b5634fe50709d56e55a70ea20f432eca38f57c0504cf34a4c77e933b61549b",
      "supervisor_origin_count": 41,
      "supervisor_origins_sha256": "50720ea4d279c55373509f0a17415ef32a3f33c8148f6db3cbd8bda59b21788d",
      "task_cost": {
        "cpu_jobs": 1,
        "cpu_seconds_total": 30,
        "disk_bytes_total": 4194304,
        "gpus": 0,
        "ram_bytes": 536870912,
        "wall_seconds_per_unit": 30,
        "wall_seconds_total": 30
      },
      "tdd_worker_sha256": null,
      "worker_origin_counts": [37],
      "workers": 1,
      "wrapper_manifest_sha256": "1c47766f26226c9506046cd7ddd9175f19f145fcaa39340d8c35cfef3f07399a",
      "wrapper_sha256": "66d86be11476b67634487958625def185da13b11b6346d3b324a996a40d9f4c4"
    },
    {
      "audit_remediation_amendment_sha256": "f11c278daed4c0462c5b7bf4156ae0de767ddfec6c747b567979c801ca2a37ba",
      "base_go_sha256": "ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303",
      "caps": {
        "cpu_jobs": 1,
        "cpu_seconds_reserved": 1940,
        "disk_bytes_total": 134217728,
        "gpus": 0,
        "ram_bytes": 4294967296,
        "runtime_max_seconds": 480,
        "wall_seconds_reserved": 485
      },
      "check": {
        "center_error": 0.5538015116807451,
        "condition": 1.0000000000000062,
        "covariance_error": 1.0277725857012454,
        "readout_id": "622cfc0d009bc3947873dda6f34096f0362d975daae05ae11dfe2c1bbaec674d",
        "sin_theta_max": null,
        "status": "FAIL"
      },
      "coordination_sha256": "52d41ed7066ee7d74ac502eb8fc560e23953b8785af676d58bb981c6c8a556bf",
      "disk_peak_observed_bytes": null,
      "disk_retained_apparent_bytes": 581198,
      "drained": true,
      "exit": 0,
      "fd9": "HELD_DURING_RUN",
      "fit_moments_sha256": "5369f0f0e39967fb89f10038caf7f14db1c5617323fc109153a19c7333d30ecf",
      "ledger": "CLOSED",
      "listing_sha256": "c9e21c639aece0f8d2bf8aed49ad092b3fefc4d0ebffe9e2578cc5148986a2b1",
      "notification": "QUEUE_REQUESTED",
      "notification_queue_exit": 0,
      "notification_sha256": "657a55b8d6c36f882bdd296abb666395360fd355d85003935297913471069fe5",
      "observed": {"cpu_usage_us":27477154,"memory_peak_bytes":762707968,"wall_seconds":17},
      "parent_receipt_sha256": "a06e2bff3ec4e2319fbf2a53138efc59c3c4bc81ff2fd1da040c5aef4541f8b0",
      "phase": "QUAL",
      "phase_manifest_sha256": "dddbf8efef971b44554a136a74ca474ebac88fcb32817ddd27568c0b668fc419",
      "receipt_sha256": "d8d610b34d5fe4c6136e2c1c20d7d52e663a3bbb1fd9a47bdcb163781a90f453",
      "reconciled": 0,
      "reservation_sha256": "8a96e2c54d64e80fe3bb6204fe0b61731e5587003ddaebc012d059680fac58da",
      "runtime_budget": {
        "cpu_jobs": 8,
        "cpu_seconds_total": 1920,
        "disk_bytes_total": 134217728,
        "gpus": 0,
        "ram_bytes": 4294967296,
        "wall_seconds_per_unit": 480,
        "wall_seconds_total": 480
      },
      "scans": {
        "FULL": {
          "fixture_hit_count": 1,
          "partition": {"flagged_splits":0,"max_abs":0,"near_threshold_paths":0},
          "rank": {
            "alarms": 0,
            "maxima_sha256": "217c65a47d61e64e3b7b4fe4b70586afb806f2bfd2ec4d9550d2f2f2e30f7b80",
            "n": 24,
            "order_index": 23,
            "order_stat": 0.7468197296338023,
            "r": 0,
            "status": "CALIBRATED",
            "threshold": 0.7468197296338024
          },
          "witness": "MATCH",
          "witness_agreement": {"flagged_splits":0,"max_abs":4.440892098500626e-16,"near_threshold_paths":0},
          "witness_paths": 16
        },
        "INFO": {
          "fixture_hit_count": 1,
          "partition": {"flagged_splits":0,"max_abs":0,"near_threshold_paths":0},
          "rank": {
            "alarms": 0,
            "maxima_sha256": "46c20d2a9677b9392eec9b4eac4be21dd82988359544fdd6e8ae0524ba80c514",
            "n": 24,
            "order_index": 23,
            "order_stat": 0.3844719431663073,
            "r": 0,
            "status": "CALIBRATED",
            "threshold": 0.38447194316630734
          },
          "witness": "MATCH",
          "witness_agreement": {"flagged_splits":0,"max_abs":1.942890293094024e-16,"near_threshold_paths":0},
          "witness_paths": 16
        }
      },
      "session": "f2bf006a-fdbc-41dd-bde2-68e19adc2e88",
      "source_seal_sha256": "55b5634fe50709d56e55a70ea20f432eca38f57c0504cf34a4c77e933b61549b",
      "supervisor_origin_count": 41,
      "supervisor_origins_sha256": "50720ea4d279c55373509f0a17415ef32a3f33c8148f6db3cbd8bda59b21788d",
      "task_cost": {
        "cpu_jobs": 1,
        "cpu_seconds_total": 30,
        "disk_bytes_total": 4194304,
        "gpus": 0,
        "ram_bytes": 536870912,
        "wall_seconds_per_unit": 30,
        "wall_seconds_total": 30
      },
      "tdd_worker_sha256": null,
      "worker_origin_counts": [37],
      "workers": 2,
      "wrapper_manifest_sha256": "1c47766f26226c9506046cd7ddd9175f19f145fcaa39340d8c35cfef3f07399a",
      "wrapper_sha256": "66d86be11476b67634487958625def185da13b11b6346d3b324a996a40d9f4c4"
    },
    {
      "audit_remediation_amendment_sha256": "f11c278daed4c0462c5b7bf4156ae0de767ddfec6c747b567979c801ca2a37ba",
      "base_go_sha256": "ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303",
      "caps": {
        "cpu_jobs": 1,
        "cpu_seconds_reserved": 1940,
        "disk_bytes_total": 134217728,
        "gpus": 0,
        "ram_bytes": 4294967296,
        "runtime_max_seconds": 480,
        "wall_seconds_reserved": 485
      },
      "check": {
        "center_error": 0.5538015116807451,
        "condition": 1.0000000000000062,
        "covariance_error": 1.0277725857012454,
        "readout_id": "622cfc0d009bc3947873dda6f34096f0362d975daae05ae11dfe2c1bbaec674d",
        "sin_theta_max": null,
        "status": "FAIL"
      },
      "coordination_sha256": "52d41ed7066ee7d74ac502eb8fc560e23953b8785af676d58bb981c6c8a556bf",
      "disk_peak_observed_bytes": null,
      "disk_retained_apparent_bytes": 581199,
      "drained": true,
      "exit": 0,
      "fd9": "HELD_DURING_RUN",
      "fit_moments_sha256": "5369f0f0e39967fb89f10038caf7f14db1c5617323fc109153a19c7333d30ecf",
      "ledger": "CLOSED",
      "listing_sha256": "c9e21c639aece0f8d2bf8aed49ad092b3fefc4d0ebffe9e2578cc5148986a2b1",
      "notification": "QUEUE_REQUESTED",
      "notification_queue_exit": 0,
      "notification_sha256": "657a55b8d6c36f882bdd296abb666395360fd355d85003935297913471069fe5",
      "observed": {"cpu_usage_us":27677415,"memory_peak_bytes":1260683264,"wall_seconds":12},
      "parent_receipt_sha256": "d8d610b34d5fe4c6136e2c1c20d7d52e663a3bbb1fd9a47bdcb163781a90f453",
      "phase": "QUAL",
      "phase_manifest_sha256": "c5cda6aec09762c5e6dbab55797e0331b9d8c83817b59a152c232d425393f709",
      "receipt_sha256": "67c5a8ec46ad4d92653a478f8cca416bd86a8e0206befb8e5de502d39ecb46b1",
      "reconciled": 0,
      "reservation_sha256": "8e1e21d2c8a4d5a2b4dd93cdd6ae52fedc08096eb4f74c371e70a6cc318367df",
      "runtime_budget": {
        "cpu_jobs": 8,
        "cpu_seconds_total": 1920,
        "disk_bytes_total": 134217728,
        "gpus": 0,
        "ram_bytes": 4294967296,
        "wall_seconds_per_unit": 480,
        "wall_seconds_total": 480
      },
      "scans": {
        "FULL": {
          "fixture_hit_count": 1,
          "partition": {"flagged_splits":0,"max_abs":0,"near_threshold_paths":0},
          "rank": {
            "alarms": 0,
            "maxima_sha256": "217c65a47d61e64e3b7b4fe4b70586afb806f2bfd2ec4d9550d2f2f2e30f7b80",
            "n": 24,
            "order_index": 23,
            "order_stat": 0.7468197296338023,
            "r": 0,
            "status": "CALIBRATED",
            "threshold": 0.7468197296338024
          },
          "witness": "MATCH",
          "witness_agreement": {"flagged_splits":0,"max_abs":4.440892098500626e-16,"near_threshold_paths":0},
          "witness_paths": 16
        },
        "INFO": {
          "fixture_hit_count": 1,
          "partition": {"flagged_splits":0,"max_abs":0,"near_threshold_paths":0},
          "rank": {
            "alarms": 0,
            "maxima_sha256": "46c20d2a9677b9392eec9b4eac4be21dd82988359544fdd6e8ae0524ba80c514",
            "n": 24,
            "order_index": 23,
            "order_stat": 0.3844719431663073,
            "r": 0,
            "status": "CALIBRATED",
            "threshold": 0.38447194316630734
          },
          "witness": "MATCH",
          "witness_agreement": {"flagged_splits":0,"max_abs":1.942890293094024e-16,"near_threshold_paths":0},
          "witness_paths": 16
        }
      },
      "session": "c4e1d17b-2fb8-4aec-a709-262a84254ff0",
      "source_seal_sha256": "55b5634fe50709d56e55a70ea20f432eca38f57c0504cf34a4c77e933b61549b",
      "supervisor_origin_count": 41,
      "supervisor_origins_sha256": "50720ea4d279c55373509f0a17415ef32a3f33c8148f6db3cbd8bda59b21788d",
      "task_cost": {
        "cpu_jobs": 1,
        "cpu_seconds_total": 30,
        "disk_bytes_total": 4194304,
        "gpus": 0,
        "ram_bytes": 536870912,
        "wall_seconds_per_unit": 30,
        "wall_seconds_total": 30
      },
      "tdd_worker_sha256": null,
      "worker_origin_counts": [37],
      "workers": 4,
      "wrapper_manifest_sha256": "1c47766f26226c9506046cd7ddd9175f19f145fcaa39340d8c35cfef3f07399a",
      "wrapper_sha256": "66d86be11476b67634487958625def185da13b11b6346d3b324a996a40d9f4c4"
    },
    {
      "audit_remediation_amendment_sha256": "f11c278daed4c0462c5b7bf4156ae0de767ddfec6c747b567979c801ca2a37ba",
      "base_go_sha256": "ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303",
      "caps": {
        "cpu_jobs": 1,
        "cpu_seconds_reserved": 1940,
        "disk_bytes_total": 134217728,
        "gpus": 0,
        "ram_bytes": 4294967296,
        "runtime_max_seconds": 480,
        "wall_seconds_reserved": 485
      },
      "check": {
        "center_error": 0.5538015116807451,
        "condition": 1.0000000000000062,
        "covariance_error": 1.0277725857012454,
        "readout_id": "622cfc0d009bc3947873dda6f34096f0362d975daae05ae11dfe2c1bbaec674d",
        "sin_theta_max": null,
        "status": "FAIL"
      },
      "coordination_sha256": "52d41ed7066ee7d74ac502eb8fc560e23953b8785af676d58bb981c6c8a556bf",
      "disk_peak_observed_bytes": null,
      "disk_retained_apparent_bytes": 581198,
      "drained": true,
      "exit": 0,
      "fd9": "HELD_DURING_RUN",
      "fit_moments_sha256": "5369f0f0e39967fb89f10038caf7f14db1c5617323fc109153a19c7333d30ecf",
      "ledger": "CLOSED",
      "listing_sha256": "c9e21c639aece0f8d2bf8aed49ad092b3fefc4d0ebffe9e2578cc5148986a2b1",
      "notification": "QUEUE_REQUESTED",
      "notification_queue_exit": 0,
      "notification_sha256": "657a55b8d6c36f882bdd296abb666395360fd355d85003935297913471069fe5",
      "observed": {"cpu_usage_us":28272183,"memory_peak_bytes":2262167552,"wall_seconds":9},
      "parent_receipt_sha256": "67c5a8ec46ad4d92653a478f8cca416bd86a8e0206befb8e5de502d39ecb46b1",
      "phase": "QUAL",
      "phase_manifest_sha256": "2f4eec289087a8b0791f1aa8e5f3a76c2e6c3059f1a439dda99bad2fb0e311d6",
      "receipt_sha256": "ffda669aa5415c9369f2fac8a761463bc2a6e27d4b98177d73d215299be9ef94",
      "reconciled": 0,
      "reservation_sha256": "207e77d780cc407e6b8404376ad8ff89e3885b4d8f16d3a26998caa3690a335b",
      "runtime_budget": {
        "cpu_jobs": 8,
        "cpu_seconds_total": 1920,
        "disk_bytes_total": 134217728,
        "gpus": 0,
        "ram_bytes": 4294967296,
        "wall_seconds_per_unit": 480,
        "wall_seconds_total": 480
      },
      "scans": {
        "FULL": {
          "fixture_hit_count": 1,
          "partition": {"flagged_splits":0,"max_abs":0,"near_threshold_paths":0},
          "rank": {
            "alarms": 0,
            "maxima_sha256": "217c65a47d61e64e3b7b4fe4b70586afb806f2bfd2ec4d9550d2f2f2e30f7b80",
            "n": 24,
            "order_index": 23,
            "order_stat": 0.7468197296338023,
            "r": 0,
            "status": "CALIBRATED",
            "threshold": 0.7468197296338024
          },
          "witness": "MATCH",
          "witness_agreement": {"flagged_splits":0,"max_abs":4.440892098500626e-16,"near_threshold_paths":0},
          "witness_paths": 16
        },
        "INFO": {
          "fixture_hit_count": 1,
          "partition": {"flagged_splits":0,"max_abs":0,"near_threshold_paths":0},
          "rank": {
            "alarms": 0,
            "maxima_sha256": "46c20d2a9677b9392eec9b4eac4be21dd82988359544fdd6e8ae0524ba80c514",
            "n": 24,
            "order_index": 23,
            "order_stat": 0.3844719431663073,
            "r": 0,
            "status": "CALIBRATED",
            "threshold": 0.38447194316630734
          },
          "witness": "MATCH",
          "witness_agreement": {"flagged_splits":0,"max_abs":1.942890293094024e-16,"near_threshold_paths":0},
          "witness_paths": 16
        }
      },
      "session": "683de8bb-abf5-451b-8246-c81c1b93d82c",
      "source_seal_sha256": "55b5634fe50709d56e55a70ea20f432eca38f57c0504cf34a4c77e933b61549b",
      "supervisor_origin_count": 41,
      "supervisor_origins_sha256": "50720ea4d279c55373509f0a17415ef32a3f33c8148f6db3cbd8bda59b21788d",
      "task_cost": {
        "cpu_jobs": 1,
        "cpu_seconds_total": 30,
        "disk_bytes_total": 4194304,
        "gpus": 0,
        "ram_bytes": 536870912,
        "wall_seconds_per_unit": 30,
        "wall_seconds_total": 30
      },
      "tdd_worker_sha256": null,
      "worker_origin_counts": [37],
      "workers": 8,
      "wrapper_manifest_sha256": "1c47766f26226c9506046cd7ddd9175f19f145fcaa39340d8c35cfef3f07399a",
      "wrapper_sha256": "66d86be11476b67634487958625def185da13b11b6346d3b324a996a40d9f4c4"
    },
    {
      "audit_remediation_amendment_sha256": "f11c278daed4c0462c5b7bf4156ae0de767ddfec6c747b567979c801ca2a37ba",
      "base_go_sha256": "ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303",
      "caps": {
        "cpu_jobs": 1,
        "cpu_seconds_reserved": 1805,
        "disk_bytes_total": 134217728,
        "gpus": 0,
        "ram_bytes": 8589934592,
        "runtime_max_seconds": 1800,
        "wall_seconds_reserved": 1805
      },
      "coordination_sha256": "52d41ed7066ee7d74ac502eb8fc560e23953b8785af676d58bb981c6c8a556bf",
      "disk_peak_observed_bytes": null,
      "disk_retained_apparent_bytes": 28669,
      "drained": true,
      "exit": 0,
      "fd9": "HELD_DURING_RUN",
      "ledger": "CLOSED",
      "notification": "QUEUE_REQUESTED",
      "notification_queue_exit": 0,
      "notification_sha256": "657a55b8d6c36f882bdd296abb666395360fd355d85003935297913471069fe5",
      "observed": {"cpu_usage_us":92545356,"memory_peak_bytes":2079121408,"wall_seconds":93},
      "parent_receipt_sha256": "ffda669aa5415c9369f2fac8a761463bc2a6e27d4b98177d73d215299be9ef94",
      "phase": "PROFILE",
      "phase_manifest_sha256": "64c1c1d75de34f989d6245c1c4a50684ca52344db440e5389165317d73d25507",
      "qual_reference_manifest_sha256": "57f298e38ddf15d533a2cb00ae70525f58ddb980e07fb8940d9177814f3a929e",
      "qual_reference_receipt_sha256": "a06e2bff3ec4e2319fbf2a53138efc59c3c4bc81ff2fd1da040c5aef4541f8b0",
      "receipt_sha256": "d132da98cb6d5cf1c6144ff63e1276e386f184d325a83cee5b25b9c849ff5b90",
      "reservation_sha256": "decdf4fd761d9e66c3db6bc580ffe2462ed9bb950ec4f36a6484ceb7a3b9001f",
      "runtime_budget": {
        "cpu_jobs": 1,
        "cpu_seconds_total": 1800,
        "disk_bytes_total": 134217728,
        "gpus": 0,
        "ram_bytes": 8589934592,
        "wall_seconds_per_unit": 1800,
        "wall_seconds_total": 1800
      },
      "session": "c1134e5d-83d3-4dc0-b173-5e124e097752",
      "source_seal_sha256": "55b5634fe50709d56e55a70ea20f432eca38f57c0504cf34a4c77e933b61549b",
      "supervisor_origin_count": 40,
      "supervisor_origins_sha256": "ce57c2f9a61d904718397a9ac17a1a326fdef12c5eb4280160445813a12f7c8a",
      "task_cost": {
        "cpu_jobs": 1,
        "cpu_seconds_total": 30,
        "disk_bytes_total": 4194304,
        "gpus": 0,
        "ram_bytes": 536870912,
        "wall_seconds_per_unit": 30,
        "wall_seconds_total": 30
      },
      "tdd_worker_sha256": null,
      "workers": 1,
      "wrapper_manifest_sha256": "1c47766f26226c9506046cd7ddd9175f19f145fcaa39340d8c35cfef3f07399a",
      "wrapper_sha256": "66d86be11476b67634487958625def185da13b11b6346d3b324a996a40d9f4c4"
    }
  ],
  "inner_t08": {
    "green_cases_wall_seconds": {
      "test_remediation_real_signal_and_unreceipted_restart[15]": 5.192,
      "test_remediation_real_signal_and_unreceipted_restart[9]": 4.999,
      "test_remediation_wrapper_integrity_drain_and_callback[callback-failed]": 1.544,
      "test_remediation_wrapper_integrity_drain_and_callback[replaced-manifest]": 0.056,
      "test_remediation_wrapper_integrity_drain_and_callback[residual-member]": 6.122
    },
    "green_receipt_sha256": "85d039ec85f88b1b8ad952d426df02a771aeb59dc386d470470d7a2d7f04df18",
    "included_in_outer_totals": false,
    "junit_sha256": "beedd84bb10f66b0689a9476a10c3de414b5dfa8a27f28e4d07c17cb96a6236f",
    "schema": "jepa_gaussian_repair/jr02_t08_receipt/1",
    "scoped_to": "private isolated test cgroups under /var/tmp",
    "signal_observations": {
      "SIGKILL": {
        "drained": true,
        "final_or_restart_process_cgroup_cpu_us": 2225298,
        "ledger": ["OPEN","RESERVE"],
        "ledger_sha256": ["9d7dc156abaf5a589c75c6101e2621809e30ee220a902dbe44d966b2e2db4307","d1b839503f6fd939093e02b2f57de4c2d17221567280ad5e9f795c3ffbdc2a87"],
        "observed_cpu_us_at_boundary": 2238661,
        "restart_refused_without_receipt": true
      },
      "SIGTERM": {
        "drained": true,
        "final_or_restart_process_cgroup_cpu_us": 4711382,
        "ledger": ["OPEN","RESERVE","INTERRUPT"],
        "ledger_sha256": [
          "735ec51be92b9ddcf07643389551575f998c9d4036bccd200224b12d1a0f881f",
          "ba0d0db5991adb79a8c589cf27d2a7c770fa990e3dee963f3818af1240fe4b80",
          "b344392b8221e99d6a9c3571edb3635d2c126455e2f789b5ee652c3c4092e3de"
        ],
        "observed_cpu_us_at_boundary": 4710531,
        "restart_refused_without_receipt": false
      }
    },
    "status": "PASS_FIXTURES",
    "wrapper_observations": {
      "CALLBACK_FAILED": {
        "callback": "MANUAL_FALLBACK",
        "callback_exit": 42,
        "cpu_usage_us": 1457687,
        "drain_sha256": "6bb530d7ca98f54dd9facfb455636d5672b5c3260de93b8b1726c25858ca959f",
        "memory_peak_bytes": 157741056,
        "notification_sha256": "369e1f158643b12f3d90b973f02b0e621595b94134c1baf5c0fa6ff99d19b279",
        "receipt_sha256": "7908ca3adde63a39be66f3ae56fca4ff9d278756a1e4ff0d104798e57be09ffc",
        "wall_seconds": 2
      },
      "REPLACED_MANIFEST": {
        "receipt_present": false,
        "refused_before_marker": true,
        "reservation_sha256": "7fe31ef89c4eb72dd3b8c8030e3cec42afd12c92c64fe6b1d026d11eb01d4384"
      },
      "RESIDUAL_MEMBER": {
        "callback": "MANUAL_FALLBACK",
        "callback_exit": 42,
        "cpu_usage_us": 1557435,
        "drain_sha256": "e319d2a355786fcd884c14b45861d1cc9e5ad4663cacd572f8b3df39afad75bd",
        "memory_peak_bytes": 157265920,
        "notification_sha256": "369e1f158643b12f3d90b973f02b0e621595b94134c1baf5c0fa6ff99d19b279",
        "receipt_sha256": "474dddd3d6689a59872c8a0b017b2794b81a6a92173079d31716dd774c20a7ea",
        "reserved_marker_sha256": "526f27cad5dbaf1b11b6e3061840bf4c2407759394caeec6c3c4a1419a859327",
        "wall_seconds": 6
      }
    }
  },
  "prior_amendment9_outer_worker_usage": {"cpu_jobs":26,"cpu_usage_us":847207463,"memory_peak_bytes":2242490368,"wall_seconds":700},
  "profile_batch_256": {
    "batch": 256,
    "heuristic_projection_bytes": 8971780096,
    "ram_cap_bytes": 8589934592,
    "reason": "CUMULATIVE_RSS_HEURISTIC_GUARD",
    "reference_batch": 64,
    "reference_lifetime_peak_rss_bytes": 2242945024,
    "status": "NOT_MEASURED"
  },
  "registered": {
    "audit_remediation_amendment_sha256": "f11c278daed4c0462c5b7bf4156ae0de767ddfec6c747b567979c801ca2a37ba",
    "base_go_sha256": "ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303",
    "config_sha256": "87fca658993db736093aebeecba0e9f76dcb5a1e6805ed50b6c13f80dcf38bb0",
    "coordination_sha256": "52d41ed7066ee7d74ac502eb8fc560e23953b8785af676d58bb981c6c8a556bf",
    "descriptor_sha256": "0454887c02d3190d2aa3f275b9b400c5da6e642e9b700a97a8a5d0b04dd0f4be",
    "design_id": "0454887c02d3190d2aa3f275b9b400c5da6e642e9b700a97a8a5d0b04dd0f4be",
    "plan_sha256": "5314a8635caebc72681073537dd9232a3665394d58bf0b6cf7ada35c3a8e8f53",
    "source_manifest_sha256": "d798fc49bd2afd0c0e0b933a5f94856904684457c94861e86f5a65a1c8d2041a",
    "source_seal_sha256": "55b5634fe50709d56e55a70ea20f432eca38f57c0504cf34a4c77e933b61549b",
    "spec_sha256": "75ac94a3d356fb7698262d619d44a318a020f6173541c0d729ff4212e8f15cb6",
    "wrapper_manifest_sha256": "1c47766f26226c9506046cd7ddd9175f19f145fcaa39340d8c35cfef3f07399a",
    "wrapper_sha256": "66d86be11476b67634487958625def185da13b11b6346d3b324a996a40d9f4c4"
  },
  "schema": "jepa_gaussian_repair/jr02_audit10_attestation/1",
  "verified_utc": "2026-12-11T23:54:57+00:00"
}
```

#### qualification.json

SHA-256 `712ffe0c335d1afdb053495e60e66544c228d9af1e568ffc27643e6b41e38b66`.

```json
{
  "attestation_sha256": "16d5c956a6d6fb0412b877b018cea87b82b88814c989f047d719180c30bac522",
  "device": "cpu",
  "fixture": {
    "listing_sha256": "c9e21c639aece0f8d2bf8aed49ad092b3fefc4d0ebffe9e2578cc5148986a2b1",
    "n": 32,
    "payloads": 59,
    "pools": [
      {
        "audit_remediation_amendment_sha256": "f11c278daed4c0462c5b7bf4156ae0de767ddfec6c747b567979c801ca2a37ba",
        "base_go_sha256": "ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303",
        "caps": {
          "cpu_jobs": 1,
          "cpu_seconds_reserved": 1940,
          "disk_bytes_total": 134217728,
          "gpus": 0,
          "ram_bytes": 4294967296,
          "runtime_max_seconds": 480,
          "wall_seconds_reserved": 485
        },
        "check": {
          "center_error": 0.5538015116807451,
          "condition": 1.0000000000000062,
          "covariance_error": 1.0277725857012454,
          "readout_id": "622cfc0d009bc3947873dda6f34096f0362d975daae05ae11dfe2c1bbaec674d",
          "sin_theta_max": null,
          "status": "FAIL"
        },
        "coordination_sha256": "52d41ed7066ee7d74ac502eb8fc560e23953b8785af676d58bb981c6c8a556bf",
        "disk_peak_observed_bytes": null,
        "disk_retained_apparent_bytes": 581437,
        "drained": true,
        "exit": 0,
        "fd9": "HELD_DURING_RUN",
        "fit_moments_sha256": "5369f0f0e39967fb89f10038caf7f14db1c5617323fc109153a19c7333d30ecf",
        "ledger": "CLOSED",
        "listing_sha256": "c9e21c639aece0f8d2bf8aed49ad092b3fefc4d0ebffe9e2578cc5148986a2b1",
        "notification": "QUEUE_REQUESTED",
        "notification_queue_exit": 0,
        "notification_sha256": "657a55b8d6c36f882bdd296abb666395360fd355d85003935297913471069fe5",
        "observed": {"cpu_usage_us":27289018,"memory_peak_bytes":507838464,"wall_seconds":27},
        "parent_receipt_sha256": "85d039ec85f88b1b8ad952d426df02a771aeb59dc386d470470d7a2d7f04df18",
        "phase": "QUAL",
        "phase_manifest_sha256": "57f298e38ddf15d533a2cb00ae70525f58ddb980e07fb8940d9177814f3a929e",
        "receipt_sha256": "a06e2bff3ec4e2319fbf2a53138efc59c3c4bc81ff2fd1da040c5aef4541f8b0",
        "reconciled": 1,
        "reservation_sha256": "13c56df5b49cbbe13e6cfcc5fa833934cee4db5369125fc7b8003d40c789bbb9",
        "runtime_budget": {
          "cpu_jobs": 8,
          "cpu_seconds_total": 1920,
          "disk_bytes_total": 134217728,
          "gpus": 0,
          "ram_bytes": 4294967296,
          "wall_seconds_per_unit": 480,
          "wall_seconds_total": 480
        },
        "scans": {
          "FULL": {
            "fixture_hit_count": 1,
            "partition": {"flagged_splits":0,"max_abs":0,"near_threshold_paths":0},
            "rank": {
              "alarms": 0,
              "maxima_sha256": "217c65a47d61e64e3b7b4fe4b70586afb806f2bfd2ec4d9550d2f2f2e30f7b80",
              "n": 24,
              "order_index": 23,
              "order_stat": 0.7468197296338023,
              "r": 0,
              "status": "CALIBRATED",
              "threshold": 0.7468197296338024
            },
            "witness": "MATCH",
            "witness_agreement": {"flagged_splits":0,"max_abs":4.440892098500626e-16,"near_threshold_paths":0},
            "witness_paths": 16
          },
          "INFO": {
            "fixture_hit_count": 1,
            "partition": {"flagged_splits":0,"max_abs":0,"near_threshold_paths":0},
            "rank": {
              "alarms": 0,
              "maxima_sha256": "46c20d2a9677b9392eec9b4eac4be21dd82988359544fdd6e8ae0524ba80c514",
              "n": 24,
              "order_index": 23,
              "order_stat": 0.3844719431663073,
              "r": 0,
              "status": "CALIBRATED",
              "threshold": 0.38447194316630734
            },
            "witness": "MATCH",
            "witness_agreement": {"flagged_splits":0,"max_abs":1.942890293094024e-16,"near_threshold_paths":0},
            "witness_paths": 16
          }
        },
        "session": "4754c2f9-54df-4461-8bec-1da01a6a4540",
        "source_seal_sha256": "55b5634fe50709d56e55a70ea20f432eca38f57c0504cf34a4c77e933b61549b",
        "supervisor_origin_count": 41,
        "supervisor_origins_sha256": "50720ea4d279c55373509f0a17415ef32a3f33c8148f6db3cbd8bda59b21788d",
        "task_cost": {
          "cpu_jobs": 1,
          "cpu_seconds_total": 30,
          "disk_bytes_total": 4194304,
          "gpus": 0,
          "ram_bytes": 536870912,
          "wall_seconds_per_unit": 30,
          "wall_seconds_total": 30
        },
        "tdd_worker_sha256": null,
        "worker_origin_counts": [37],
        "workers": 1,
        "wrapper_manifest_sha256": "1c47766f26226c9506046cd7ddd9175f19f145fcaa39340d8c35cfef3f07399a",
        "wrapper_sha256": "66d86be11476b67634487958625def185da13b11b6346d3b324a996a40d9f4c4"
      },
      {
        "audit_remediation_amendment_sha256": "f11c278daed4c0462c5b7bf4156ae0de767ddfec6c747b567979c801ca2a37ba",
        "base_go_sha256": "ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303",
        "caps": {
          "cpu_jobs": 1,
          "cpu_seconds_reserved": 1940,
          "disk_bytes_total": 134217728,
          "gpus": 0,
          "ram_bytes": 4294967296,
          "runtime_max_seconds": 480,
          "wall_seconds_reserved": 485
        },
        "check": {
          "center_error": 0.5538015116807451,
          "condition": 1.0000000000000062,
          "covariance_error": 1.0277725857012454,
          "readout_id": "622cfc0d009bc3947873dda6f34096f0362d975daae05ae11dfe2c1bbaec674d",
          "sin_theta_max": null,
          "status": "FAIL"
        },
        "coordination_sha256": "52d41ed7066ee7d74ac502eb8fc560e23953b8785af676d58bb981c6c8a556bf",
        "disk_peak_observed_bytes": null,
        "disk_retained_apparent_bytes": 581198,
        "drained": true,
        "exit": 0,
        "fd9": "HELD_DURING_RUN",
        "fit_moments_sha256": "5369f0f0e39967fb89f10038caf7f14db1c5617323fc109153a19c7333d30ecf",
        "ledger": "CLOSED",
        "listing_sha256": "c9e21c639aece0f8d2bf8aed49ad092b3fefc4d0ebffe9e2578cc5148986a2b1",
        "notification": "QUEUE_REQUESTED",
        "notification_queue_exit": 0,
        "notification_sha256": "657a55b8d6c36f882bdd296abb666395360fd355d85003935297913471069fe5",
        "observed": {"cpu_usage_us":27477154,"memory_peak_bytes":762707968,"wall_seconds":17},
        "parent_receipt_sha256": "a06e2bff3ec4e2319fbf2a53138efc59c3c4bc81ff2fd1da040c5aef4541f8b0",
        "phase": "QUAL",
        "phase_manifest_sha256": "dddbf8efef971b44554a136a74ca474ebac88fcb32817ddd27568c0b668fc419",
        "receipt_sha256": "d8d610b34d5fe4c6136e2c1c20d7d52e663a3bbb1fd9a47bdcb163781a90f453",
        "reconciled": 0,
        "reservation_sha256": "8a96e2c54d64e80fe3bb6204fe0b61731e5587003ddaebc012d059680fac58da",
        "runtime_budget": {
          "cpu_jobs": 8,
          "cpu_seconds_total": 1920,
          "disk_bytes_total": 134217728,
          "gpus": 0,
          "ram_bytes": 4294967296,
          "wall_seconds_per_unit": 480,
          "wall_seconds_total": 480
        },
        "scans": {
          "FULL": {
            "fixture_hit_count": 1,
            "partition": {"flagged_splits":0,"max_abs":0,"near_threshold_paths":0},
            "rank": {
              "alarms": 0,
              "maxima_sha256": "217c65a47d61e64e3b7b4fe4b70586afb806f2bfd2ec4d9550d2f2f2e30f7b80",
              "n": 24,
              "order_index": 23,
              "order_stat": 0.7468197296338023,
              "r": 0,
              "status": "CALIBRATED",
              "threshold": 0.7468197296338024
            },
            "witness": "MATCH",
            "witness_agreement": {"flagged_splits":0,"max_abs":4.440892098500626e-16,"near_threshold_paths":0},
            "witness_paths": 16
          },
          "INFO": {
            "fixture_hit_count": 1,
            "partition": {"flagged_splits":0,"max_abs":0,"near_threshold_paths":0},
            "rank": {
              "alarms": 0,
              "maxima_sha256": "46c20d2a9677b9392eec9b4eac4be21dd82988359544fdd6e8ae0524ba80c514",
              "n": 24,
              "order_index": 23,
              "order_stat": 0.3844719431663073,
              "r": 0,
              "status": "CALIBRATED",
              "threshold": 0.38447194316630734
            },
            "witness": "MATCH",
            "witness_agreement": {"flagged_splits":0,"max_abs":1.942890293094024e-16,"near_threshold_paths":0},
            "witness_paths": 16
          }
        },
        "session": "f2bf006a-fdbc-41dd-bde2-68e19adc2e88",
        "source_seal_sha256": "55b5634fe50709d56e55a70ea20f432eca38f57c0504cf34a4c77e933b61549b",
        "supervisor_origin_count": 41,
        "supervisor_origins_sha256": "50720ea4d279c55373509f0a17415ef32a3f33c8148f6db3cbd8bda59b21788d",
        "task_cost": {
          "cpu_jobs": 1,
          "cpu_seconds_total": 30,
          "disk_bytes_total": 4194304,
          "gpus": 0,
          "ram_bytes": 536870912,
          "wall_seconds_per_unit": 30,
          "wall_seconds_total": 30
        },
        "tdd_worker_sha256": null,
        "worker_origin_counts": [37],
        "workers": 2,
        "wrapper_manifest_sha256": "1c47766f26226c9506046cd7ddd9175f19f145fcaa39340d8c35cfef3f07399a",
        "wrapper_sha256": "66d86be11476b67634487958625def185da13b11b6346d3b324a996a40d9f4c4"
      },
      {
        "audit_remediation_amendment_sha256": "f11c278daed4c0462c5b7bf4156ae0de767ddfec6c747b567979c801ca2a37ba",
        "base_go_sha256": "ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303",
        "caps": {
          "cpu_jobs": 1,
          "cpu_seconds_reserved": 1940,
          "disk_bytes_total": 134217728,
          "gpus": 0,
          "ram_bytes": 4294967296,
          "runtime_max_seconds": 480,
          "wall_seconds_reserved": 485
        },
        "check": {
          "center_error": 0.5538015116807451,
          "condition": 1.0000000000000062,
          "covariance_error": 1.0277725857012454,
          "readout_id": "622cfc0d009bc3947873dda6f34096f0362d975daae05ae11dfe2c1bbaec674d",
          "sin_theta_max": null,
          "status": "FAIL"
        },
        "coordination_sha256": "52d41ed7066ee7d74ac502eb8fc560e23953b8785af676d58bb981c6c8a556bf",
        "disk_peak_observed_bytes": null,
        "disk_retained_apparent_bytes": 581199,
        "drained": true,
        "exit": 0,
        "fd9": "HELD_DURING_RUN",
        "fit_moments_sha256": "5369f0f0e39967fb89f10038caf7f14db1c5617323fc109153a19c7333d30ecf",
        "ledger": "CLOSED",
        "listing_sha256": "c9e21c639aece0f8d2bf8aed49ad092b3fefc4d0ebffe9e2578cc5148986a2b1",
        "notification": "QUEUE_REQUESTED",
        "notification_queue_exit": 0,
        "notification_sha256": "657a55b8d6c36f882bdd296abb666395360fd355d85003935297913471069fe5",
        "observed": {"cpu_usage_us":27677415,"memory_peak_bytes":1260683264,"wall_seconds":12},
        "parent_receipt_sha256": "d8d610b34d5fe4c6136e2c1c20d7d52e663a3bbb1fd9a47bdcb163781a90f453",
        "phase": "QUAL",
        "phase_manifest_sha256": "c5cda6aec09762c5e6dbab55797e0331b9d8c83817b59a152c232d425393f709",
        "receipt_sha256": "67c5a8ec46ad4d92653a478f8cca416bd86a8e0206befb8e5de502d39ecb46b1",
        "reconciled": 0,
        "reservation_sha256": "8e1e21d2c8a4d5a2b4dd93cdd6ae52fedc08096eb4f74c371e70a6cc318367df",
        "runtime_budget": {
          "cpu_jobs": 8,
          "cpu_seconds_total": 1920,
          "disk_bytes_total": 134217728,
          "gpus": 0,
          "ram_bytes": 4294967296,
          "wall_seconds_per_unit": 480,
          "wall_seconds_total": 480
        },
        "scans": {
          "FULL": {
            "fixture_hit_count": 1,
            "partition": {"flagged_splits":0,"max_abs":0,"near_threshold_paths":0},
            "rank": {
              "alarms": 0,
              "maxima_sha256": "217c65a47d61e64e3b7b4fe4b70586afb806f2bfd2ec4d9550d2f2f2e30f7b80",
              "n": 24,
              "order_index": 23,
              "order_stat": 0.7468197296338023,
              "r": 0,
              "status": "CALIBRATED",
              "threshold": 0.7468197296338024
            },
            "witness": "MATCH",
            "witness_agreement": {"flagged_splits":0,"max_abs":4.440892098500626e-16,"near_threshold_paths":0},
            "witness_paths": 16
          },
          "INFO": {
            "fixture_hit_count": 1,
            "partition": {"flagged_splits":0,"max_abs":0,"near_threshold_paths":0},
            "rank": {
              "alarms": 0,
              "maxima_sha256": "46c20d2a9677b9392eec9b4eac4be21dd82988359544fdd6e8ae0524ba80c514",
              "n": 24,
              "order_index": 23,
              "order_stat": 0.3844719431663073,
              "r": 0,
              "status": "CALIBRATED",
              "threshold": 0.38447194316630734
            },
            "witness": "MATCH",
            "witness_agreement": {"flagged_splits":0,"max_abs":1.942890293094024e-16,"near_threshold_paths":0},
            "witness_paths": 16
          }
        },
        "session": "c4e1d17b-2fb8-4aec-a709-262a84254ff0",
        "source_seal_sha256": "55b5634fe50709d56e55a70ea20f432eca38f57c0504cf34a4c77e933b61549b",
        "supervisor_origin_count": 41,
        "supervisor_origins_sha256": "50720ea4d279c55373509f0a17415ef32a3f33c8148f6db3cbd8bda59b21788d",
        "task_cost": {
          "cpu_jobs": 1,
          "cpu_seconds_total": 30,
          "disk_bytes_total": 4194304,
          "gpus": 0,
          "ram_bytes": 536870912,
          "wall_seconds_per_unit": 30,
          "wall_seconds_total": 30
        },
        "tdd_worker_sha256": null,
        "worker_origin_counts": [37],
        "workers": 4,
        "wrapper_manifest_sha256": "1c47766f26226c9506046cd7ddd9175f19f145fcaa39340d8c35cfef3f07399a",
        "wrapper_sha256": "66d86be11476b67634487958625def185da13b11b6346d3b324a996a40d9f4c4"
      },
      {
        "audit_remediation_amendment_sha256": "f11c278daed4c0462c5b7bf4156ae0de767ddfec6c747b567979c801ca2a37ba",
        "base_go_sha256": "ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303",
        "caps": {
          "cpu_jobs": 1,
          "cpu_seconds_reserved": 1940,
          "disk_bytes_total": 134217728,
          "gpus": 0,
          "ram_bytes": 4294967296,
          "runtime_max_seconds": 480,
          "wall_seconds_reserved": 485
        },
        "check": {
          "center_error": 0.5538015116807451,
          "condition": 1.0000000000000062,
          "covariance_error": 1.0277725857012454,
          "readout_id": "622cfc0d009bc3947873dda6f34096f0362d975daae05ae11dfe2c1bbaec674d",
          "sin_theta_max": null,
          "status": "FAIL"
        },
        "coordination_sha256": "52d41ed7066ee7d74ac502eb8fc560e23953b8785af676d58bb981c6c8a556bf",
        "disk_peak_observed_bytes": null,
        "disk_retained_apparent_bytes": 581198,
        "drained": true,
        "exit": 0,
        "fd9": "HELD_DURING_RUN",
        "fit_moments_sha256": "5369f0f0e39967fb89f10038caf7f14db1c5617323fc109153a19c7333d30ecf",
        "ledger": "CLOSED",
        "listing_sha256": "c9e21c639aece0f8d2bf8aed49ad092b3fefc4d0ebffe9e2578cc5148986a2b1",
        "notification": "QUEUE_REQUESTED",
        "notification_queue_exit": 0,
        "notification_sha256": "657a55b8d6c36f882bdd296abb666395360fd355d85003935297913471069fe5",
        "observed": {"cpu_usage_us":28272183,"memory_peak_bytes":2262167552,"wall_seconds":9},
        "parent_receipt_sha256": "67c5a8ec46ad4d92653a478f8cca416bd86a8e0206befb8e5de502d39ecb46b1",
        "phase": "QUAL",
        "phase_manifest_sha256": "2f4eec289087a8b0791f1aa8e5f3a76c2e6c3059f1a439dda99bad2fb0e311d6",
        "receipt_sha256": "ffda669aa5415c9369f2fac8a761463bc2a6e27d4b98177d73d215299be9ef94",
        "reconciled": 0,
        "reservation_sha256": "207e77d780cc407e6b8404376ad8ff89e3885b4d8f16d3a26998caa3690a335b",
        "runtime_budget": {
          "cpu_jobs": 8,
          "cpu_seconds_total": 1920,
          "disk_bytes_total": 134217728,
          "gpus": 0,
          "ram_bytes": 4294967296,
          "wall_seconds_per_unit": 480,
          "wall_seconds_total": 480
        },
        "scans": {
          "FULL": {
            "fixture_hit_count": 1,
            "partition": {"flagged_splits":0,"max_abs":0,"near_threshold_paths":0},
            "rank": {
              "alarms": 0,
              "maxima_sha256": "217c65a47d61e64e3b7b4fe4b70586afb806f2bfd2ec4d9550d2f2f2e30f7b80",
              "n": 24,
              "order_index": 23,
              "order_stat": 0.7468197296338023,
              "r": 0,
              "status": "CALIBRATED",
              "threshold": 0.7468197296338024
            },
            "witness": "MATCH",
            "witness_agreement": {"flagged_splits":0,"max_abs":4.440892098500626e-16,"near_threshold_paths":0},
            "witness_paths": 16
          },
          "INFO": {
            "fixture_hit_count": 1,
            "partition": {"flagged_splits":0,"max_abs":0,"near_threshold_paths":0},
            "rank": {
              "alarms": 0,
              "maxima_sha256": "46c20d2a9677b9392eec9b4eac4be21dd82988359544fdd6e8ae0524ba80c514",
              "n": 24,
              "order_index": 23,
              "order_stat": 0.3844719431663073,
              "r": 0,
              "status": "CALIBRATED",
              "threshold": 0.38447194316630734
            },
            "witness": "MATCH",
            "witness_agreement": {"flagged_splits":0,"max_abs":1.942890293094024e-16,"near_threshold_paths":0},
            "witness_paths": 16
          }
        },
        "session": "683de8bb-abf5-451b-8246-c81c1b93d82c",
        "source_seal_sha256": "55b5634fe50709d56e55a70ea20f432eca38f57c0504cf34a4c77e933b61549b",
        "supervisor_origin_count": 41,
        "supervisor_origins_sha256": "50720ea4d279c55373509f0a17415ef32a3f33c8148f6db3cbd8bda59b21788d",
        "task_cost": {
          "cpu_jobs": 1,
          "cpu_seconds_total": 30,
          "disk_bytes_total": 4194304,
          "gpus": 0,
          "ram_bytes": 536870912,
          "wall_seconds_per_unit": 30,
          "wall_seconds_total": 30
        },
        "tdd_worker_sha256": null,
        "worker_origin_counts": [37],
        "workers": 8,
        "wrapper_manifest_sha256": "1c47766f26226c9506046cd7ddd9175f19f145fcaa39340d8c35cfef3f07399a",
        "wrapper_sha256": "66d86be11476b67634487958625def185da13b11b6346d3b324a996a40d9f4c4"
      }
    ],
    "role_coordinates": 43,
    "shards": 8
  },
  "green_passes": 109,
  "green_receipt_sha256": "85d039ec85f88b1b8ad952d426df02a771aeb59dc386d470470d7a2d7f04df18",
  "jr03_proposal_status": "WITHHELD_PENDING_W_C",
  "profile": {
    "audit_remediation_amendment_sha256": "f11c278daed4c0462c5b7bf4156ae0de767ddfec6c747b567979c801ca2a37ba",
    "base_go_sha256": "ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303",
    "caps": {
      "cpu_jobs": 1,
      "cpu_seconds_reserved": 1805,
      "disk_bytes_total": 134217728,
      "gpus": 0,
      "ram_bytes": 8589934592,
      "runtime_max_seconds": 1800,
      "wall_seconds_reserved": 1805
    },
    "coordination_sha256": "52d41ed7066ee7d74ac502eb8fc560e23953b8785af676d58bb981c6c8a556bf",
    "disk_peak_observed_bytes": null,
    "disk_retained_apparent_bytes": 28669,
    "drained": true,
    "exit": 0,
    "fd9": "HELD_DURING_RUN",
    "ledger": "CLOSED",
    "n": 239,
    "notification": "QUEUE_REQUESTED",
    "notification_queue_exit": 0,
    "notification_sha256": "657a55b8d6c36f882bdd296abb666395360fd355d85003935297913471069fe5",
    "observed": {"cpu_usage_us":92545356,"memory_peak_bytes":2079121408,"wall_seconds":93},
    "parent_receipt_sha256": "ffda669aa5415c9369f2fac8a761463bc2a6e27d4b98177d73d215299be9ef94",
    "phase": "PROFILE",
    "phase_manifest_sha256": "64c1c1d75de34f989d6245c1c4a50684ca52344db440e5389165317d73d25507",
    "qual_reference_manifest_sha256": "57f298e38ddf15d533a2cb00ae70525f58ddb980e07fb8940d9177814f3a929e",
    "qual_reference_receipt_sha256": "a06e2bff3ec4e2319fbf2a53138efc59c3c4bc81ff2fd1da040c5aef4541f8b0",
    "receipt_sha256": "d132da98cb6d5cf1c6144ff63e1276e386f184d325a83cee5b25b9c849ff5b90",
    "reservation_sha256": "decdf4fd761d9e66c3db6bc580ffe2462ed9bb950ec4f36a6484ceb7a3b9001f",
    "resource_profile_sha256": "3e63e3518c9d89cc7ffd6f8e97575e9244f0ab4aa0c116629a2448f9609fed9b",
    "runtime_budget": {
      "cpu_jobs": 1,
      "cpu_seconds_total": 1800,
      "disk_bytes_total": 134217728,
      "gpus": 0,
      "ram_bytes": 8589934592,
      "wall_seconds_per_unit": 1800,
      "wall_seconds_total": 1800
    },
    "session": "c1134e5d-83d3-4dc0-b173-5e124e097752",
    "source_seal_sha256": "55b5634fe50709d56e55a70ea20f432eca38f57c0504cf34a4c77e933b61549b",
    "supervisor_origin_count": 40,
    "supervisor_origins_sha256": "ce57c2f9a61d904718397a9ac17a1a326fdef12c5eb4280160445813a12f7c8a",
    "task_cost": {
      "cpu_jobs": 1,
      "cpu_seconds_total": 30,
      "disk_bytes_total": 4194304,
      "gpus": 0,
      "ram_bytes": 536870912,
      "wall_seconds_per_unit": 30,
      "wall_seconds_total": 30
    },
    "tdd_worker_sha256": null,
    "workers": 1,
    "wrapper_manifest_sha256": "1c47766f26226c9506046cd7ddd9175f19f145fcaa39340d8c35cfef3f07399a",
    "wrapper_sha256": "66d86be11476b67634487958625def185da13b11b6346d3b324a996a40d9f4c4"
  },
  "red_expected_failures": 15,
  "red_receipt_sha256": "3121abec59914561c1beb08221d14a81177f99aa75987e46dfcd2cab08a4b1d7",
  "registered": {
    "audit_remediation_amendment_sha256": "f11c278daed4c0462c5b7bf4156ae0de767ddfec6c747b567979c801ca2a37ba",
    "base_go_sha256": "ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303",
    "config_sha256": "87fca658993db736093aebeecba0e9f76dcb5a1e6805ed50b6c13f80dcf38bb0",
    "coordination_sha256": "52d41ed7066ee7d74ac502eb8fc560e23953b8785af676d58bb981c6c8a556bf",
    "descriptor_sha256": "0454887c02d3190d2aa3f275b9b400c5da6e642e9b700a97a8a5d0b04dd0f4be",
    "design_id": "0454887c02d3190d2aa3f275b9b400c5da6e642e9b700a97a8a5d0b04dd0f4be",
    "plan_sha256": "5314a8635caebc72681073537dd9232a3665394d58bf0b6cf7ada35c3a8e8f53",
    "source_manifest_sha256": "d798fc49bd2afd0c0e0b933a5f94856904684457c94861e86f5a65a1c8d2041a",
    "source_seal_sha256": "55b5634fe50709d56e55a70ea20f432eca38f57c0504cf34a4c77e933b61549b",
    "spec_sha256": "75ac94a3d356fb7698262d619d44a318a020f6173541c0d729ff4212e8f15cb6",
    "wrapper_manifest_sha256": "1c47766f26226c9506046cd7ddd9175f19f145fcaa39340d8c35cfef3f07399a",
    "wrapper_sha256": "66d86be11476b67634487958625def185da13b11b6346d3b324a996a40d9f4c4"
  },
  "schema": "jepa_gaussian_repair/jr02_qualification/1",
  "scientific_authority": false,
  "status": "TECHNICAL_EVIDENCE_SEALED_W_C_PENDING",
  "t08_receipt_sha256": "fdc510a19af77bad6d5369f44ef9b02dafc9820068286093b0b4b3a5acd5aea4",
  "technical_budget_usage": {"cpu_jobs":34,"cpu_usage_us":4233890023,"memory_peak_bytes":2262167552,"wall_seconds":1372},
  "threads_per_worker": 1
}
```

#### resource_profile.json

SHA-256 `3e63e3518c9d89cc7ffd6f8e97575e9244f0ab4aa0c116629a2448f9609fed9b`.

```json
{
  "batches": [
    {
      "batch": 64,
      "horizon": 250,
      "max_batch_abs_error": 0,
      "paths": 8,
      "scores_sha256": "b6de23b0507862e2da37109a14e3165c25dec7eac2bfc668cb83fa21db892819",
      "status": "MEASURED"
    },
    {
      "batch": 128,
      "horizon": 250,
      "max_batch_abs_error": 0,
      "paths": 8,
      "scores_sha256": "b6de23b0507862e2da37109a14e3165c25dec7eac2bfc668cb83fa21db892819",
      "status": "MEASURED"
    },
    {
      "batch": 256,
      "heuristic_projection_bytes": 8971780096,
      "ram_cap_bytes": 8589934592,
      "reason": "CUMULATIVE_RSS_HEURISTIC_GUARD",
      "reference_batch": 64,
      "reference_lifetime_peak_rss_bytes": 2242945024,
      "status": "NOT_MEASURED"
    }
  ],
  "cpu_usage_us": 88612030,
  "extract_days": 64,
  "extract_weights": "FROZEN_INIT_FIXTURE",
  "n": 239,
  "readout_id": "c4bdfe02093124167297fb8d27519ac44d176fe036b4538bd8366c22d9c13598",
  "recipe": "T1",
  "status": "PROFILED_TECHNICAL_CPU",
  "threads": 1,
  "timings": {
    "anchors": {"cpu_ns":2723341365,"rss_peak_bytes":577413120,"wall_ns":2735355190},
    "draw_extract": {"cpu_ns":543315,"rss_peak_bytes":401129472,"wall_ns":544224},
    "draw_paths": {"cpu_ns":12228920,"rss_peak_bytes":2242945024,"wall_ns":12299142},
    "draw_train": {"cpu_ns":217826903,"rss_peak_bytes":401129472,"wall_ns":218788508},
    "extract64": {"cpu_ns":852111440,"rss_peak_bytes":2242945024,"wall_ns":855824753},
    "paths128": {"cpu_ns":26613129514,"rss_peak_bytes":2242945024,"wall_ns":26729270204},
    "paths64": {"cpu_ns":26641860879,"rss_peak_bytes":2242945024,"wall_ns":26758552493},
    "scan128": {"cpu_ns":26757311,"rss_peak_bytes":2242945024,"wall_ns":26868512},
    "scan64": {"cpu_ns":26757498,"rss_peak_bytes":2242945024,"wall_ns":26879359},
    "train": {"cpu_ns":29613879270,"rss_peak_bytes":2242945024,"wall_ns":29745498525}
  },
  "total_wall_ns": 89008751406,
  "train_days": 128,
  "train_status": "NO_ELIGIBLE_CHECKPOINT",
  "train_steps": 2
}
```

## Amendment 10 profile memory rule

Each measured batch reports its own outcome alongside process-lifetime peak RSS observations. The prospective guard uses a heuristic projection equal to the process-lifetime peak RSS observed at the end of the batch-64 extraction multiplied by the requested batch size and divided by 64 using integer division. This input can include an earlier training peak and shared pages. A skipped batch is recorded as `NOT_MEASURED` with its reference observation, projection formula inputs and RAM cap. In amendment 9 the projection for batch 256 was 8,838,103,040 bytes against an 8,589,934,592-byte cap. That execution yielded no batch-256 RSS measurement. The amendment 9 measurements and review inputs remain historical.

## Amendment 9 remediation and renewed W_C

Status is `TECHNICAL_EVIDENCE_SEALED_W_C_PENDING`. C registered the prospective source seal before any renewed QUAL or PROFILE reservation. Registry SHA-256 `e0f167a45c05676e048b963d53f73d5a460093e8c897ac67479e192bec7a12b9`. Remediation amendment SHA-256 `ea387b9087bdf36c30bc204195faa3966a3e7e91d0692742eba93c3e80d364a0`. The seal `5af40bccdaa8fc05d9882582d8bf2729afc96d663802db76ca37e45a66231287` covers 50 source and configuration entries, including the wrapper. The SHA-256 of its canonical source map is `ebb72416841a14b2138631b8ca3b12172d532fbfc37bc67c1d8957d58811c792`. The wrapper manifest SHA-256 is `4394b63fcc036c25c05f6e7ea20a6ad1ad5dd4e20c845f38da020451a3d387a5`, the executed wrapper SHA-256 is `5701f3f28103cad1cf5fc6e6a1abdc9d15c558593f0a5a404ab451427a09596f`, and the config SHA-256 is `87fca658993db736093aebeecba0e9f76dcb5a1e6805ed50b6c13f80dcf38bb0`. C checked the 47 static closure entries and three additional signed pins against the GREEN and signed inputs. The prior blocked receipt is preserved with SHA-256 `272eb2345e25c23aca58a6f1f282e7cd3b1670fd0986d09ea0f37be51b9ee2ec`. The E2 CSV and the baseline Git blob both retain SHA-256 `e315e537ead0f656e4bcd3897e6ff04075f3780a8fbe642e258864739b570823`.

The accepted RED ran on unchanged production sources and recorded 15 behavioral failures and 22 passes. The accepted GREEN ran the four JR modules and one frozen adapter case under FD9, with 93 passes and zero skips. Earlier RED and GREEN attempts are sealed and charged to the cumulative budget. The first RED contained three fixture issues. The first GREEN exposed a four-second spawn timeout after a bytecode-cache redirect and a precision check mixing batching error with sign parity. The final GREEN keeps the normal pinned-environment import cache and evaluates same-batch sign symmetry and independent cross-batch FP32/FP64 errors.

| ID | New evidence |
| --- | --- |
| T01 | Production Python entry refuses changed source and config bytes and the superseded authority. Wrapper refuses a replacement manifest before a start marker. Malformed expiration gives a typed refusal. Sealed shards include 43 role coordinates and their actual seed-key digests. A corrupt coordinate fails recovery. |
| T02/T03 | Original Gaussian, visible-only mask, anchors, gradients and EMA contract tests ran in the cumulative GREEN. |
| T04 | A new Python process resumed a G1 fit after an abrupt exit leaving an unfinished epoch directory. Its selected outcome, model tensors, optimizer tensors, RNG and step agree with the uninterrupted fixture. Retention and unexpected sealed files are checked, as are intermediate directory and payload fsync calls. |
| T05 | Large-offset moments, readout spectrum, rotation, sensitivity and independent CHECK fixtures remain in GREEN. The technical N=32 D1 fit failed its independent CHECK. |
| T06 | The production gate and independent scalar audit agreed on a positive synthetic PRE_ALT fixture, with discordance counts (3, 3) and equivalence. Prior CAL/HOLD fixtures cover the negative and capped paths. These are isolated synthetic records. |
| T07 | Each policy uses its own null rank and nextafter threshold. The scalar witness covers all 16 shifted paths per policy and partition checks use the signed 1e-10 tolerance. GREEN exercises exact GE equality, the last hit at H and rejection of an injected score error. |
| T08 | A live SIGTERM stopped progression after the first commit. A live SIGKILL left an unreceipted reservation which a new process refused. The wrapper held FD9 and withheld its terminal receipt while an isolated cgroup member remained, then closed after drain. A failed isolated callback observed the sealed receipt hash and recorded MANUAL_FALLBACK. |
| T09 | GREEN checks FP32 against an independently evaluated FP64 clone on batch sizes 1 and 64, and rejects an injected small-batch divergence. Profile batches 64 and 128 had identical extraction rows and score digests on the frozen initialization fixture. |
| T10 | A sealed synthetic AUDIT parent exercised the end-to-end typed FAIR export with NaN, integer, boolean and floating point cells, and exact file/parent hashes. An altered RMST with the correct counts and sealed source was refused. |

The four N=32 QUAL pools have identical shard and moments SHA-256 and exact scan outcomes across 1, 2, 4 and 8 processes. The 8 shards contain 59 payloads. The pool 1 injection reconciled exactly one committed shard on attempt 1. FULL and INFO used thresholds 0.7468197296338024 and 0.38447194316630734. The D1 CHECK failed the fixture eligibility gate. The profile chains to the accepted pool 1 receipt and ran two T1 optimization steps at N=239 with 128 TRAIN days. It returned `NO_ELIGIBLE_CHECKPOINT`, and the extraction used the frozen initialization fixture. Batches 64 and 128 matched, using eight paths of H=250. Batch 256 was excluded by its projected process RSS. CPU profile evidence covers T1 and establishes no B throughput estimate. The cumulative outer-worker totals are 26 jobs, 847.207463 CPU seconds, 700 wall seconds and a maximum cgroup peak of 2242490368 bytes. The isolated T08 receipts carry their own counter observations. No scientific cohorts or trained checkpoint were promoted.

### Sealed technical artifacts

The qualified C00 review route mounts Markdown and source files in a read-only view. This section carries the JSON evidence for that view. It includes the complete qualification and profile payloads and the review projections of the worker receipts.

Exact canonical `qualification.json` bytes, SHA-256 `a51c11c7897fd46917c5cc88a58b40615d19efda51aef165d2831b3192d6493e`.

```json
{"base_commit":"49ef98eff7201d418b484ef4ba1d16073174495a","design_id":"0454887c02d3190d2aa3f275b9b400c5da6e642e9b700a97a8a5d0b04dd0f4be","device":"cpu","fixture":{"check":{"center_error":0.5538015116807451,"condition":1.0000000000000062,"covariance_error":1.0277725857012454,"readout_id":"622cfc0d009bc3947873dda6f34096f0362d975daae05ae11dfe2c1bbaec674d","sin_theta_max":null,"status":"FAIL"},"fit_moments_sha256":"5369f0f0e39967fb89f10038caf7f14db1c5617323fc109153a19c7333d30ecf","input_counts":{"QUAL_CHECK":1,"QUAL_SCAN_NULL":24,"QUAL_SCAN_SHIFT":16,"QUAL_TRAIN":1,"QUAL_VALID":1},"listing_sha256":"3d610689453a82546d172d1a044b624b6512d0ab2a72bdde9a91c8e556d974d4","n":32,"payloads":59,"pools":[{"cpu_usage_us":27031978,"manifest_sha256":"8216cb64c093abc54ddf4988ed655ef6ad980c380f954556528a8f926978f0e2","memory_peak_bytes":496340992,"receipt_sha256":"b5e2cec9cdc52b26b442265fabd4de7c7048ba4bf48f4f878f15c074305bdf2f","reconciled_shards":1,"session":"5a6df634-5f49-4905-a167-662a18843d9e","wall_seconds":27,"workers":1},{"cpu_usage_us":27144115,"manifest_sha256":"2d29e4713de8300276c51d1443bfda5a0f3aaba83745b9dc9b16d830b0856c77","memory_peak_bytes":738754560,"receipt_sha256":"505dbd7c9f274071c6a47af5c9f532be8e580c805ebea36b64ac0674ab3223b3","reconciled_shards":0,"session":"2adcc308-08dc-4dbf-8d20-2a08fcef52f4","wall_seconds":17,"workers":2},{"cpu_usage_us":27437509,"manifest_sha256":"4668b916f42f1be1b89dbc1e72d8a7ba31b7621abe13dd51dcf9fc7e0a288c6f","memory_peak_bytes":1217466368,"receipt_sha256":"2f2ded4b3b1ecb712b09896b88c0494475de141960bc9d8b398305a073323b43","reconciled_shards":0,"session":"0efe9ac6-5feb-46f2-b708-65d16ea47f98","wall_seconds":12,"workers":4},{"cpu_usage_us":28157111,"manifest_sha256":"705e0654cb4f7056f28e7116cce1aa85b8e6bba36d478f0a02b18ce27ad2cd4f","memory_peak_bytes":2177585152,"receipt_sha256":"55dafda76c8f034cd040e62bb1c0f53590baa8092ed9efc8a41fd226618b04ce","reconciled_shards":0,"session":"2f46aa4a-3174-49dc-b57b-3a13c1f7cb96","wall_seconds":9,"workers":8}],"role_coordinates":43,"scans":{"FULL":{"fixture_hit_count":1,"partition":{"flagged_splits":0,"max_abs":0.0,"near_threshold_paths":0},"rank":{"alarms":0,"maxima_sha256":"217c65a47d61e64e3b7b4fe4b70586afb806f2bfd2ec4d9550d2f2f2e30f7b80","n":24,"order_index":23,"order_stat":0.7468197296338023,"r":0,"status":"CALIBRATED","threshold":0.7468197296338024},"witness":"MATCH","witness_agreement":{"flagged_splits":0,"max_abs":4.440892098500626e-16,"near_threshold_paths":0},"witness_paths":16},"INFO":{"fixture_hit_count":1,"partition":{"flagged_splits":0,"max_abs":0.0,"near_threshold_paths":0},"rank":{"alarms":0,"maxima_sha256":"46c20d2a9677b9392eec9b4eac4be21dd82988359544fdd6e8ae0524ba80c514","n":24,"order_index":23,"order_stat":0.3844719431663073,"r":0,"status":"CALIBRATED","threshold":0.38447194316630734},"witness":"MATCH","witness_agreement":{"flagged_splits":0,"max_abs":1.942890293094024e-16,"near_threshold_paths":0},"witness_paths":16}},"shards":8},"gpu_jobs":0,"jr03_proposal_status":"WITHHELD_PENDING_W_C","profile":{"batches":[{"batch":64,"horizon":250,"max_batch_abs_error":0.0,"paths":8,"scores_sha256":"b6de23b0507862e2da37109a14e3165c25dec7eac2bfc668cb83fa21db892819","status":"MEASURED"},{"batch":128,"horizon":250,"max_batch_abs_error":0.0,"paths":8,"scores_sha256":"b6de23b0507862e2da37109a14e3165c25dec7eac2bfc668cb83fa21db892819","status":"MEASURED"},{"batch":256,"reason":"projected reference RSS exceeds cap","status":"NOT_ADMISSIBLE"}],"cpu_usage_us":98977041,"manifest_sha256":"01c45a1a9e88b4e586bf601a919dc612eaf8ce7123b0841d9692d25b6de8c9e0","memory_peak_bytes":2057134080,"n":239,"qual_reference_manifest_sha256":"8216cb64c093abc54ddf4988ed655ef6ad980c380f954556528a8f926978f0e2","receipt_sha256":"39622573a2ace2657100cfcfdeb88f11413c27906051e392368af22c117b5c10","resource_profile_sha256":"6ef9b4d5815eaf86f6d5ebfb52cbccb564ed9c0cd6dfef77284eabb9917aa8df","session":"89c17a0e-edd0-4000-a9f0-e8104a3ef374","train_status":"NO_ELIGIBLE_CHECKPOINT","wall_seconds":100},"readiness":"W_C_PENDING","schema":"jepa_gaussian_repair/jr02_qualification/1","scientific_authority":false,"source_binding":{"base_go_sha256":"ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303","config_sha256":"87fca658993db736093aebeecba0e9f76dcb5a1e6805ed50b6c13f80dcf38bb0","coordination_sha256":"e0f167a45c05676e048b963d53f73d5a460093e8c897ac67479e192bec7a12b9","descriptor_sha256":"0454887c02d3190d2aa3f275b9b400c5da6e642e9b700a97a8a5d0b04dd0f4be","plan_sha256":"5314a8635caebc72681073537dd9232a3665394d58bf0b6cf7ada35c3a8e8f53","remediation_amendment_sha256":"ea387b9087bdf36c30bc204195faa3966a3e7e91d0692742eba93c3e80d364a0","seal_sha256":"5af40bccdaa8fc05d9882582d8bf2729afc96d663802db76ca37e45a66231287","source_manifest_sha256":"ebb72416841a14b2138631b8ca3b12172d532fbfc37bc67c1d8957d58811c792","spec_sha256":"6837e863899c45fb4f82c1c3d5d63e986bc953b4b17cae552da34973f70867b4","wrapper_manifest_sha256":"4394b63fcc036c25c05f6e7ea20a6ad1ad5dd4e20c845f38da020451a3d387a5","wrapper_sha256":"5701f3f28103cad1cf5fc6e6a1abdc9d15c558593f0a5a404ab451427a09596f"},"status":"TECHNICAL_EVIDENCE_SEALED_W_C_PENDING","technical_usage":{"cpu_jobs":26,"cpu_usage_us":847207463,"memory_peak_bytes":2242490368,"wall_seconds":700},"tests":{"green":{"passes":93,"receipt_sha256":"7f3cc996555e07ee954f0aff8d3f24910bd65b2b04a43703ff7f2b99eade2309","skips":0},"red":{"expected_failures":15,"passes":22,"receipt_sha256":"6b18dbfe5523ef427fb8fccb20eacb66d7e63c1eed272cc6f908cbf6f66a82ad"},"t08_receipt_sha256":"755e30f14a35a4385ae0405b24db4714f73adee1cab9aebc081ddee511ed140a"},"threads_per_worker":1}
```

Exact canonical `resource_profile.json` bytes, SHA-256 `6ef9b4d5815eaf86f6d5ebfb52cbccb564ed9c0cd6dfef77284eabb9917aa8df`.

```json
{"batches":[{"batch":64,"horizon":250,"max_batch_abs_error":0.0,"paths":8,"scores_sha256":"b6de23b0507862e2da37109a14e3165c25dec7eac2bfc668cb83fa21db892819","status":"MEASURED"},{"batch":128,"horizon":250,"max_batch_abs_error":0.0,"paths":8,"scores_sha256":"b6de23b0507862e2da37109a14e3165c25dec7eac2bfc668cb83fa21db892819","status":"MEASURED"},{"batch":256,"reason":"projected reference RSS exceeds cap","status":"NOT_ADMISSIBLE"}],"cpu_usage_us":95005988,"extract_days":64,"extract_weights":"FROZEN_INIT_FIXTURE","n":239,"readout_id":"c4bdfe02093124167297fb8d27519ac44d176fe036b4538bd8366c22d9c13598","recipe":"T1","status":"PROFILED_TECHNICAL_CPU","threads":1,"timings":{"anchors":{"cpu_ns":2575272713,"rss_peak_bytes":637030400,"wall_ns":2584376835},"draw_extract":{"cpu_ns":525548,"rss_peak_bytes":400322560,"wall_ns":526347},"draw_paths":{"cpu_ns":12177355,"rss_peak_bytes":2209525760,"wall_ns":12230719},"draw_train":{"cpu_ns":217381689,"rss_peak_bytes":400322560,"wall_ns":218137151},"extract64":{"cpu_ns":853425849,"rss_peak_bytes":2209525760,"wall_ns":856402171},"paths128":{"cpu_ns":31876013808,"rss_peak_bytes":2222358528,"wall_ns":32013663053},"paths64":{"cpu_ns":26665207034,"rss_peak_bytes":2209525760,"wall_ns":26758150410},"scan128":{"cpu_ns":27841065,"rss_peak_bytes":2222358528,"wall_ns":27953450},"scan64":{"cpu_ns":27369810,"rss_peak_bytes":2209525760,"wall_ns":27483208},"train":{"cpu_ns":30864185055,"rss_peak_bytes":2209525760,"wall_ns":30977001916}},"total_wall_ns":95376214584,"train_days":128,"train_status":"NO_ELIGIBLE_CHECKPOINT","train_steps":2}
```

T08 sealed receipt projection, with the scratch path omitted. The complete receipt SHA-256 is `755e30f14a35a4385ae0405b24db4714f73adee1cab9aebc081ddee511ed140a`.

```json
{"cases_wall_seconds":{"test_remediation_real_signal_and_unreceipted_restart[15]":5.199,"test_remediation_real_signal_and_unreceipted_restart[9]":5.036,"test_remediation_wrapper_integrity_drain_and_callback[callback-failed]":1.557,"test_remediation_wrapper_integrity_drain_and_callback[replaced-manifest]":0.057,"test_remediation_wrapper_integrity_drain_and_callback[residual-member]":6.113},"green_receipt_sha256":"7f3cc996555e07ee954f0aff8d3f24910bd65b2b04a43703ff7f2b99eade2309","green_session":"93221a7d-e117-4d74-8484-ba026f2f1ec9","junit_sha256":"d76d9e2d3635c37a706bccc512ba91934736857f330a1fbc4f60768ccb91734a","schema":"jepa_gaussian_repair/jr02_t08_receipt/1","signal":{"SIGKILL":{"drained":true,"final_or_restart_cpu_us":2233395,"ledger_kinds":["OPEN","RESERVE"],"ledger_sha256":["e8d30fe8b6b7ed431d0b909799611a9387a708bad0098d17f588fb4cff2f0402","f7a605b0f55076248bb3f3832908e5c745f746e34044316bf996a99008e8075c"],"lock_free_after_drain":true,"observed_cpu_us":2231759,"restart_refused_without_receipt":true},"SIGTERM":{"drained":true,"final_or_restart_cpu_us":4723564,"ledger_kinds":["OPEN","RESERVE","INTERRUPT"],"ledger_sha256":["de4c8204499b72d53bd02ddacfeb2461d305eaf72bc685932f212ed36793b31a","c3c67eb9aa838d8c6fe3990b5f1ac49e7d4a5a35e81f626b626d367edb2a8c6e","f9819b56a9a38e8719cad6cd6449d0ee743997d2a8b67aae892fc0decd6f3d6e"],"lock_free_after_drain":true,"observed_cpu_us":4722992,"restart_refused_without_receipt":false}},"status":"PASS_FIXTURES","test_locks":"PRIVATE_UNDER_VAR_TMP","wrapper":{"CALLBACK_FAILED":{"callback":"MANUAL_FALLBACK","callback_exit":42,"cpu_usage_us":1471494,"drain_sha256":"dff148b812e7028e7046fe1aa76a203b5af6873076a5e97fb90fea1311997568","memory_peak_bytes":156135424,"notification_sha256":"369e1f158643b12f3d90b973f02b0e621595b94134c1baf5c0fa6ff99d19b279","receipt_sha256":"b4efa6a6caa3c0ff2fe2ceff7c6768a3a03db8571f1531e0794d7e0dc36c3a85"},"REPLACED_MANIFEST":{"refused_before_marker":true,"reservation_sha256":"ab59dcc8a4fff9b99dcab0b887c0f2a81469bd0b1ba1ab1f3511bc8f76b3c0c9"},"RESIDUAL_MEMBER":{"callback":"MANUAL_FALLBACK","callback_exit":42,"cpu_usage_us":1555748,"drain_sha256":"e6566d73fe69143584300fa295e3c6622f49b26a3f4c7f71da0193f02470086e","memory_peak_bytes":155750400,"notification_sha256":"369e1f158643b12f3d90b973f02b0e621595b94134c1baf5c0fa6ff99d19b279","receipt_sha256":"6ef6618ca78927508d51a691c3189ac78cc26ef701c1b079748606a80dc4cb16","reserved_evidence_sha256":"3deb3c91a018e203e455634b48e1be16e71c504b1be6fe04a27b6f01a3753c7a"}}}
```

Scoped RED receipt projection. The complete receipt SHA-256 is `6b18dbfe5523ef427fb8fccb20eacb66d7e63c1eed272cc6f908cbf6f66a82ad`.

```json
{"schema":1,"session":"68a29d74-aaf7-47c2-9e88-62406a4246b0","unit":"jepa-jr-qual-68a29d74-aaf7-47c2-9e88-62406a4246b0.service","phase":"LOT4_RED","reservation_sha256":"985a8786a909eee07fda9c83bc62cca4e4616f157a3905e28ae0e33f98bc7785","fd9":"HELD_DURING_RUN","ledger":"CLOSED","exit":1,"drained":true,"cpu_usage_us":65984648,"memory_peak_bytes":776691712,"wall_seconds":60,"sha256":{"sources.sha256":"3aea100e2dbef80864d809b7df61fa80bab4e9aece90668272a89b84ffa31e20","command.txt":"d8e55d3c6a30bb1ab93ce76450eb1f2e35097fcb68a5a0c4c9a73406fd97b2ae","environment.log":"94f1f021ad03b03c3abf8a4c4e62594c1ccafe6a0cb4c757db565e4edf81e915","pytest.log":"ac5c02fca3bfd2f36b01a7fd4d6d0acb12935bc4fc3d158b0d33cab0a3dc0df3","junit.xml":"f246ae8b407d1e03368e0d5c7170dde3cd2fd0d379f1daf40744e15d3f5b6fb8","job.preflight":"6cc393f6d8e5dfcc6a938893b47c1646db54f590b6d08ed64c845bf32fe25136","job.drain":"dd9f10412b3e4f563d5e1d2e058fe5e6fc1c240c828e7d7f804b98e86a13a191"}}
```

Scoped GREEN receipt projection. The complete receipt SHA-256 is `7f3cc996555e07ee954f0aff8d3f24910bd65b2b04a43703ff7f2b99eade2309`.

```json
{"schema":1,"session":"93221a7d-e117-4d74-8484-ba026f2f1ec9","unit":"jepa-jr-qual-93221a7d-e117-4d74-8484-ba026f2f1ec9.service","phase":"LOT4_GREEN","reservation_sha256":"317f2dd26a36ea632da52a6f80513902f6a6b327503e7fb7157a397d44f80561","fd9":"HELD_DURING_RUN","ledger":"CLOSED","exit":0,"drained":true,"cpu_usage_us":163729403,"memory_peak_bytes":2187247616,"wall_seconds":110,"sha256":{"sources.sha256":"276d10fe96c3f47617105165b15e3fb8bc748972ebb35b94c981a2009abfcfd7","command.txt":"f9d55ba7274e6d65f5e067d050ca7ec68a54e05371055bfe6f29feeb0ff0f412","environment.log":"94f1f021ad03b03c3abf8a4c4e62594c1ccafe6a0cb4c757db565e4edf81e915","pytest.log":"3ace5819f1439867532849350020f9b998f0e5db18321bdf9db7a21ecb738495","junit.xml":"d76d9e2d3635c37a706bccc512ba91934736857f330a1fbc4f60768ccb91734a","job.preflight":"efa7624ecedce2bc9a46ae98ad30fb4219dceed037629b670ca1d75d6329cfdf","job.drain":"eec5b6ecaa7d64ad7827b3a1cc20680316e043d1a620dcbfcba13186890cdfed"}}
```

## Historical amendment 8 evidence

Status is `TECHNICAL_EVIDENCE_SEALED_W_C_PENDING`. The base is `49ef98eff7201d418b484ef4ba1d16073174495a`. Technical design SHA-256 is `0454887c02d3190d2aa3f275b9b400c5da6e642e9b700a97a8a5d0b04dd0f4be`. The signed JR02 GO is `ff51b479d2d5c527ceea3a32a2eaa3676783a16eac26aead418056a6da139303`. Amendments 5, 7 and 8 govern compute budgets, reviews and continuation respectively. Qualification uses the registered reference CPU with Python 3.12.9, NumPy 2.4.4, SciPy 1.17.1 and Torch 2.14.1 CPU. Each numerical worker uses one thread. All generated arrays are synthetic fixtures. JR03 authority, scientific namespaces, publication and GPU use remain outside this GO.

## TDD receipts

| Lot | RED receipt SHA-256 | Expected failures | Accepted GREEN receipt SHA-256 | Passed |
| --- | --- | ---: | --- | ---: |
| 1 | `f3b7be9d48cdb87cded8308785453e30171894da501e44b25aa18e79a2b49c55` | 17 | `ff8d26b9974f6d3a1491427344cb94d9215a91e2e587e74387cbe5be7ddbda37` | 21 |
| 2 | `c3e4b0755429c46114afff3fa2a69b7f08d0988b4c6be8da937b982e2f1a97f9` | 20 | `7f592e4f7422959f04be89e32c2d09dffcd23042deff808ad2737a096bbd8099` | 38 |
| 3 | `cbd02664a02d54cc320b2907e29b90ffe354052bab587ee7ae930f4cdf8f4ebb` | 18 | `ca0402df6542ce02beb6f7e4c67cf60fa1fb6770544bc92fd4884e0a39b41328` | 56 |
| 4 | `6411bb566520c23143e684a0868813172f7c92ee5d055ab5c70594e5eb6d959d` | 17 | `8677e9f2d4e85a5aa8c1d7f4ec22f77f3f489a6df039a899fb7ddda57568fc14` | 73 |

Accepted tests ran with attested FD9 and private external basetemp. The final GREEN covered 72 JR cases and one frozen adapter case, with no skips. The first Lot 4 GREEN had 73 passing tests and false `drained=false` due to a wrapper comparison with a literal dollar sign. C closed its reservation after separately attesting host drainage. The corrected finalizer observed two members initially and only the wrapper at the next sample. It did not send a signal. Tests stayed byte-identical across the correction.

| Review | Accepted receipt SHA-256 | Application scope |
| --- | --- | --- |
| W_B-1 | `51a9c36906cf4522c55162a559105d73bccffe6c6f9731c9e732963a2df55df5` | Gaussian fixture contracts, train-only covariance, full-space selection maps |
| W_B-2 | `3596a80561c12ef9f6a9da5f03f83b709765fd9b454f3fe5d8d38a842c919bcc` | Targets, gradient routes, L0 bridge, numerical and checkpoint tests |
| W_B-3 | `bfc00c46f6390ea600be0864d0e93ae824a426e0d2a387c204a7f5e0712fb200` | Readout, independent CHECK, scan witnesses, allocation and FAIR schemas |
| W_B-4 | `356d85777bbc343dca0f88323774b1f3c5a856d00f73fdaf7e1608cc631b70e8` | Parent-only ledger, technical shards, numeric checkpoint codec and reference CPU runtime |

All four accepted reviews attest read-only Opus 5.5, unused FD9 and closed reservations. Their source manifests and full assistant text were checked against the terminal results. JR02 used 11 reviews before W_C. W_B proposals were reviewed and selectively applied by JR.

## T01–T10 review map

| ID | Test modules | Evidence and limits |
| --- | --- | --- |
| T01 | `test_jr_gaussian_data.py`, `test_jr_gaussian_eval.py` | Seed/role pairing, authority refusal, source drift, route isolation |
| T02 | `test_jr_gaussian_data.py` | Gaussian fixtures and masks at N=32/239, visible poison, exact-input Schur complement and rank |
| T03 | `test_jr_gaussian_models.py` | Train-only anchors, gradient routes, latent bypass and collapse |
| T04 | `test_jr_gaussian_models.py`, `test_jr_gaussian_runtime.py` | L0 parity, in-memory interrupted model fit with identical resumed tensors and RNG, separate on-disk checkpoint round trip and corruption refusal |
| T05 | `test_jr_gaussian_models.py`, `test_jr_gaussian_eval.py` | Large-offset central moments, readout spectrum and rotation, probe and sensitivity controls |
| T06 | `test_jr_gaussian_eval.py` | Daily averaging, paired bootstrap, rank/ties, CP/Tango, allocation and pre-ALT primitives using in-memory fixtures |
| T07 | `test_jr_gaussian_eval.py` | Independent scalar scan, predictability under future poisoning, exact GE crossing and partition equivalence |
| T08 | `test_jr_gaussian_runtime.py` | Owner and cgroup guards, stale ledger writer, resume after commit, corrupt shard, disk budget and refused worker receipts. The killed-worker exit is a receipt fixture. Real systemd evidence covers drain and callback, with an in-process interruption at the shard commit boundary. |
| T09 | `test_jr_gaussian_models.py`, `test_jr_gaussian_runtime.py` | Pool 1/2/4/8 equality, small-signal precision, near-threshold differences and explicit CPU route |
| T10 | `test_jr_gaussian_eval.py` | FAIR CSV round trip, duplicate rejection, payload size, no-follow paths and phase lineage on fixtures |

## N=32 qualification

| Processes | Receipt SHA-256 | CPU seconds | Wall seconds | Cgroup peak bytes |
| ---: | --- | ---: | ---: | ---: |
| 1 | `cd3a15ec219458adf8aafcb368bd0f4d826e5820c0574d412a5c1c11ae74e43d` | 25.834218 | 26 | 505192448 |
| 2 | `afde61d12b452e02453f4194abdf1ca6d20c1dce64243442da8e496240295b9f` | 26.197164 | 16 | 754913280 |
| 4 | `d707fe6f0263de27203be4fb301938ccf338be48a63a67dac4621f8426c20bc6` | 26.311866 | 11 | 1253916672 |
| 8 | `2e3db53d1c24cbc3092f791d37c9c9b5de48e73c7534b6ce09908993f576d1ed` | 26.979347 | 9 | 2242490368 |

Each run sealed eight shard manifests and 59 payloads. The common listing SHA-256 is `7f92f7b5874d46a7130c6fb3f335efbc05ed38d03a844b9326f1f15602486c80`. The FIT-moments SHA-256 is `5369f0f0e39967fb89f10038caf7f14db1c5617323fc109153a19c7333d30ecf`. The reference run reconciled the first committed shard on attempt 1 after the injected interruption. Its eight reservations match its eight closures. The three other pools needed no reconciliation. All four units drained and queued a callback with exit 0.

The rank witness matched on 24 null paths with predictive rank 0. FULL and INFO scalar witnesses matched and the corresponding partition comparisons had zero absolute error. The independent CHECK rejected the synthetic D1 readout, with covariance error 1.0277725857012454 and center error 0.5538015116807451 exceeding 0.35. The scan comparison exercised the kernels on this synthetic fixture. The CHECK result leaves this readout ineligible for a scientific run.

## N=239 CPU micro-profile

The profile receipt SHA-256 is `af915e9ea70043dd32ad38bcadd83405de83fc9353df88c66a28b08c4d369119`. Profile manifest SHA-256 is `bc7b48206f85aff757a5e42c3976ded800547cd7dee35f11634612105c300123`. The profile payload SHA-256 is `847459cc5952111935ec64089c5739ec9031a6a0bfb318cb627016c5a4b12314`. Its chain binds reference QUAL manifest `35409fc7e02c37f426a13e7cfdb4fdb0fc47f119f710b181ce3b7f0c9c08c117`.

T1 used 128 TRAIN days and two CPU optimization steps. It returned `NO_ELIGIBLE_CHECKPOINT`. The 64 extraction days and eight fixed 250-day paths used the frozen initialization fixture. Extraction and scan at batch sizes 64 and 128 had identical score SHA-256 `b6de23b0507862e2da37109a14e3165c25dec7eac2bfc668cb83fa21db892819` and zero maximum absolute difference in extracted rows. The predeclared RSS scaling rejected batch 256. The measured reference process peak RSS was 2,259,759,104 bytes for batch 64. The linear projection at batch 256 was 9,039,036,416 bytes against the reserved 8,589,934,592-byte cap. No batch 256 measurement was taken.

Measured wall times were 24.104 s for both training steps, 0.858 s for the 64-day extraction, 26.787 s for the eight paths in batch 64 and 26.775 s in batch 128. Scan time was 0.027 s per batch. The outer worker used 85.904774 CPU s and 86 wall s, with a cgroup memory peak of 2,093,420,544 bytes. Apparent retained disk usage was 59,815 bytes for the profile job at receipt verification. The worker drained and queued a callback with exit 0.

Cumulative accepted and failed CPU usage before W_C comprises 17 reserved jobs, 275.459366 CPU s, 227 wall s and maximum cgroup peak 2,242,490,368 bytes. Apparent retained disk usage across the technical job tree was 2,848,220 bytes at verification. These are technical measurements, without scientific health, calibration or detection conclusions. No trained checkpoint was promoted.
