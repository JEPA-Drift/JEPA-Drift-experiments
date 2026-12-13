# F3-1 sealed documentary evidence

## Authority and original records

- Coordination registry SHA-256 `a4816030820b357f3f3011504336e3dbedca1fc846497446ba2df5396d20029a`.
- Amendment 11 SHA-256 `35afc263a7543f845d379c6d0364487f806784c327eb881de9460fc9c350ef30`.
- Original registered evidence below was verified against amendment 11.

- review `55654f28ec8e6923f43cda1af168495a1485ff794f1db59f77eb8db5c6587859`
- terminal_receipt `aa2abdd926073b0123d628b0c82db8fcfcc165f641479e0e89d1ba8d82334716`
- attestation_supplement `8d360b819d61dc2e44a664e092a7adfab329ca565bde6ba965c1480019971638`
- qualification_supplement `3962d47319900714790bfdbb2ff0a930a3625818c07ada26febc7e06d90a61a6`
- reviewed_attestation `16d5c956a6d6fb0412b877b018cea87b82b88814c989f047d719180c30bac522`
- reviewed_qualification `712ffe0c335d1afdb053495e60e66544c228d9af1e568ffc27643e6b41e38b66`
- response `096d0d6987144ca2f5a5944727bd85312a08a60328317d5679ac9c5354cb2f03`
- source_seal `55b5634fe50709d56e55a70ea20f432eca38f57c0504cf34a4c77e933b61549b`
- effective_spec `75ac94a3d356fb7698262d619d44a318a020f6173541c0d729ff4212e8f15cb6`
- amendment_10 `f11c278daed4c0462c5b7bf4156ae0de767ddfec6c747b567979c801ca2a37ba`
- historical_receipt `272eb2345e25c23aca58a6f1f282e7cd3b1670fd0986d09ea0f37be51b9ee2ec`
- worker_receipt `dae26efad52eaa09070b126562674f4e7a476443554880e3976712cfbca8baa8`

## Historical JUnit witnesses

Each outer receipt pins the JUnit SHA-256 shown below. The listed case outcomes come from the sealed XML. SIGKILL and its restart share one JUnit case. A conservative charge covers each possible isolated service recorded by the supplement.

### Amendment 9, `9f171374-768e-4d40-aed2-fc552c68d131`

- Outer phase `LOT4_RED`, exit `1`, ledger `CLOSED`, drained `True`.
- Outer receipt `59fa33362cfca7c90898981e82fadb484f9fe2226cd25172c997f99dccb0e335`.
- JUnit `f62811839701c7515261f579f2699b5a432c78487199e801026fefb5e6703e0e`.
- `test_remediation_real_signal_and_unreceipted_restart[15]` failure, pytest case elapsed 3.883 s.
- `test_remediation_real_signal_and_unreceipted_restart[9]` passed, pytest case elapsed 5.031 s.
- `test_remediation_wrapper_integrity_drain_and_callback[replaced-manifest]` failure, pytest case elapsed 1.542 s.
- `test_remediation_wrapper_integrity_drain_and_callback[callback-failed]` passed, pytest case elapsed 1.538 s.
- `test_remediation_wrapper_integrity_drain_and_callback[residual-member]` failure, pytest case elapsed 1.539 s.

### Amendment 9, `68a29d74-aaf7-47c2-9e88-62406a4246b0`

- Outer phase `LOT4_RED`, exit `1`, ledger `CLOSED`, drained `True`.
- Outer receipt `6b18dbfe5523ef427fb8fccb20eacb66d7e63c1eed272cc6f908cbf6f66a82ad`.
- JUnit `f246ae8b407d1e03368e0d5c7170dde3cd2fd0d379f1daf40744e15d3f5b6fb8`.
- `test_remediation_real_signal_and_unreceipted_restart[15]` failure, pytest case elapsed 3.862 s.
- `test_remediation_real_signal_and_unreceipted_restart[9]` passed, pytest case elapsed 5.066 s.
- `test_remediation_wrapper_integrity_drain_and_callback[replaced-manifest]` failure, pytest case elapsed 1.542 s.
- `test_remediation_wrapper_integrity_drain_and_callback[callback-failed]` passed, pytest case elapsed 1.548 s.
- `test_remediation_wrapper_integrity_drain_and_callback[residual-member]` failure, pytest case elapsed 4.574 s.

### Amendment 9, `2cfc2013-1da8-482b-98b2-40913c7502b8`

- Outer phase `LOT4_GREEN`, exit `1`, ledger `CLOSED`, drained `True`.
- Outer receipt `b3069736b762cc10de963d073df0d06133f95427237c2295ac376861eb835c0c`.
- JUnit `446be34c51f006a597b741d10bb5da397c2bf7802a503e755ab622ed934deb71`.
- `test_remediation_real_signal_and_unreceipted_restart[15]` passed, pytest case elapsed 5.223 s.
- `test_remediation_real_signal_and_unreceipted_restart[9]` passed, pytest case elapsed 5.078 s.
- `test_remediation_wrapper_integrity_drain_and_callback[replaced-manifest]` passed, pytest case elapsed 0.057 s.
- `test_remediation_wrapper_integrity_drain_and_callback[callback-failed]` passed, pytest case elapsed 3.812 s.
- `test_remediation_wrapper_integrity_drain_and_callback[residual-member]` passed, pytest case elapsed 8.492 s.

### Amendment 9, `93221a7d-e117-4d74-8484-ba026f2f1ec9`

- Outer phase `LOT4_GREEN`, exit `0`, ledger `CLOSED`, drained `True`.
- Outer receipt `7f3cc996555e07ee954f0aff8d3f24910bd65b2b04a43703ff7f2b99eade2309`.
- JUnit `d76d9e2d3635c37a706bccc512ba91934736857f330a1fbc4f60768ccb91734a`.
- `test_remediation_real_signal_and_unreceipted_restart[15]` passed, pytest case elapsed 5.199 s.
- `test_remediation_real_signal_and_unreceipted_restart[9]` passed, pytest case elapsed 5.036 s.
- `test_remediation_wrapper_integrity_drain_and_callback[replaced-manifest]` passed, pytest case elapsed 0.057 s.
- `test_remediation_wrapper_integrity_drain_and_callback[callback-failed]` passed, pytest case elapsed 1.557 s.
- `test_remediation_wrapper_integrity_drain_and_callback[residual-member]` passed, pytest case elapsed 6.113 s.

### Amendment 10, `f8f973ec-824b-4e20-8d19-a49c8e1f4899`

- Outer phase `AUDIT10_RED`, exit `1`, ledger `CLOSED`, drained `True`.
- Outer receipt `3121abec59914561c1beb08221d14a81177f99aa75987e46dfcd2cab08a4b1d7`.
- JUnit `f7bab605ff20b2ef43b91bd605f4b58b413a8ce7d4c13cc595f2e055273c2119`.
- `test_remediation_wrapper_integrity_drain_and_callback[replaced-manifest]` passed, pytest case elapsed 0.058 s.
- `test_remediation_wrapper_integrity_drain_and_callback[callback-failed]` passed, pytest case elapsed 1.554 s.
- `test_remediation_wrapper_integrity_drain_and_callback[residual-member]` passed, pytest case elapsed 6.121 s.

### Amendment 10, `0bfdc024-ffd3-4474-b0c9-e5552341d16d`

- Outer phase `AUDIT10_GREEN`, exit `0`, ledger `CLOSED`, drained `True`.
- Outer receipt `85d039ec85f88b1b8ad952d426df02a771aeb59dc386d470470d7a2d7f04df18`.
- JUnit `beedd84bb10f66b0689a9476a10c3de414b5dfa8a27f28e4d07c17cb96a6236f`.
- `test_remediation_real_signal_and_unreceipted_restart[15]` passed, pytest case elapsed 5.192 s.
- `test_remediation_real_signal_and_unreceipted_restart[9]` passed, pytest case elapsed 4.999 s.
- `test_remediation_wrapper_integrity_drain_and_callback[replaced-manifest]` passed, pytest case elapsed 0.056 s.
- `test_remediation_wrapper_integrity_drain_and_callback[callback-failed]` passed, pytest case elapsed 1.544 s.
- `test_remediation_wrapper_integrity_drain_and_callback[residual-member]` passed, pytest case elapsed 6.122 s.


## Originally reviewed outer accounting

```json
{
  "cumulative_budget_usage": {
    "cpu_jobs": 34,
    "cpu_usage_us": 4233890023,
    "memory_peak_bytes": 2262167552,
    "wall_seconds": 1372
  },
  "cumulative_measured_outer_worker_usage": {
    "cpu_jobs": 33,
    "cpu_usage_us": 1233890023,
    "memory_peak_bytes": 2262167552,
    "wall_seconds": 997
  },
  "disk": "apparent retained byte counts per job at attestation; peak disk usage unmeasured",
  "prior_amendment9_outer_worker_usage": {
    "cpu_jobs": 26,
    "cpu_usage_us": 847207463,
    "memory_peak_bytes": 2242490368,
    "wall_seconds": 700
  }
}
```

## Originally reviewed partial isolated counters

```json
{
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
      "ledger": [
        "OPEN",
        "RESERVE"
      ],
      "ledger_sha256": [
        "9d7dc156abaf5a589c75c6101e2621809e30ee220a902dbe44d966b2e2db4307",
        "d1b839503f6fd939093e02b2f57de4c2d17221567280ad5e9f795c3ffbdc2a87"
      ],
      "observed_cpu_us_at_boundary": 2238661,
      "restart_refused_without_receipt": true
    },
    "SIGTERM": {
      "drained": true,
      "final_or_restart_process_cgroup_cpu_us": 4711382,
      "ledger": [
        "OPEN",
        "RESERVE",
        "INTERRUPT"
      ],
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
}
```

## Attestation supplement readable rendering

```json
{
  "bound_basis": {
    "cpu_accounting": "every isolated T08 service charged at full bound once; partial observations excluded from the charge",
    "fixture_runtime_max_seconds": 40,
    "fixture_source": "tests/test_jr_gaussian_runtime.py:_isolated_service",
    "fixture_stop_timeout_seconds": 5,
    "host_possible_cpus": 48,
    "positive_and_negative_test_evidence": "included from each TDD run's sealed JUnit outcomes"
  },
  "cumulative_accounting": {
    "all_services_if_counted_as_separate_jobs": 67,
    "amendment_10_isolated_charge": {
      "charge_cpu_us": 19440000000,
      "isolated_services": 9,
      "standalone_wall_bound_seconds": 405
    },
    "amendment_9_isolated_charge": {
      "charge_cpu_us": 51840000000,
      "isolated_services": 24,
      "standalone_wall_bound_seconds": 1080
    },
    "infrastructure_reserved_ram_bytes": 4294967296,
    "job_count_convention": "registered outer runs are the existing C ledger unit; isolated service count supplied separately for C",
    "outer_and_one_isolated_service_reserved_memory_bound_bytes": 6442450944,
    "outer_budget_usage_from_reviewed_attestation": {
      "cpu_jobs": 34,
      "cpu_usage_us": 4233890023,
      "memory_peak_bytes": 2262167552,
      "wall_seconds": 1372
    },
    "outer_measured_cgroup_peak_bytes": 2262167552,
    "registered_outer_jobs": 34,
    "separate_isolated_services": 33,
    "signed_cpu_limit_seconds": 115200,
    "signed_outer_job_cap": 64,
    "total_conservative_cpu_usage_us": 75513890023,
    "wall_charge_basis": "isolated units ran during the outer elapsed intervals; the standalone upper bound is reported separately"
  },
  "disk_note": "apparent retained bytes include both job directory and any retained /var/tmp tree; peak disk was not measured",
  "isolated_t08_by_outer_run": [
    {
      "amendment": 9,
      "external_scratch_retained_apparent_bytes": 1345151,
      "isolated_service_bound_count": 6,
      "isolated_services": [
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_receipt_sha256": "7540fe98607b34cc83247223e2ee43f0e8ef0570739f36a1a0f87ae92d8954f7",
            "fixture_reservation_sha256": "8797fab3dcf4747bc3d93b85dfa28ec7c5c3c902407d5c3d0c0e070b5a9c9d90",
            "pre_notification_cgroup_memory_peak_bytes": 156065792,
            "pre_notification_cpu_us": 1455508,
            "unit": "jepa-jr-qual-b213b748-7572-4f2a-b75e-f181609b5444.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "REPLACED_MANIFEST",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_receipt_sha256": "ab025b2f82d4a1071f5c41b55300a9f2bbf756003ba5a0347cc8c88b8d3bd4c0",
            "fixture_reservation_sha256": "24edca78bbe39b63ab42ce07cde5d16c8305b7603c4eed1c08b9e0fe9bb0fdc4",
            "pre_notification_cgroup_memory_peak_bytes": 156086272,
            "pre_notification_cpu_us": 1446593,
            "unit": "jepa-jr-qual-13042101-0262-47c1-8651-426c01f77838.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "CALLBACK_FAILED",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_receipt_sha256": "45226b9ebf48dd4a55e8c3e10092b6fb08639a950210a32be9ff1a895eff2cc7",
            "fixture_reservation_sha256": "d03efc7056223abf2c1e17bcf4173f2d2a0c2c04029f805c5ba9df969cd240c9",
            "pre_notification_cgroup_memory_peak_bytes": 155119616,
            "pre_notification_cpu_us": 1453369,
            "unit": "jepa-jr-qual-b5f627da-2a3c-4db9-829a-670a33fc3758.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "RESIDUAL_MEMBER",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "cpu_us_at_last_sample": 3401449,
            "cpu_us_at_signal_boundary": 2419367,
            "unit": "jepa-jr-fixture-13707eda-4bf1-4c0c-9381-b83508fd7df2.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "SIGTERM",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "cpu_us_at_signal_boundary": 2226884,
            "unit": "jepa-jr-fixture-2b392ec6-c1cb-4c77-9ab0-a0d3acebca2e.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "SIGKILL",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "cpu_us_at_last_sample": 2234329
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "RESTART",
          "wall_bound_seconds": 45
        }
      ],
      "junit_sha256": "f62811839701c7515261f579f2699b5a432c78487199e801026fefb5e6703e0e",
      "outer_receipt_sha256": "59fa33362cfca7c90898981e82fadb484f9fe2226cd25172c997f99dccb0e335",
      "outer_session": "9f171374-768e-4d40-aed2-fc552c68d131"
    },
    {
      "amendment": 9,
      "external_scratch_retained_apparent_bytes": 1350359,
      "isolated_service_bound_count": 6,
      "isolated_services": [
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_receipt_sha256": "f8cc6f196536cb30b11c6732d537c1e6911c803eae5a6fa582a2497d78cb703c",
            "fixture_reservation_sha256": "14c3efbf6341390191147090df064fefe6f357327b831e9892c511421adde8cf",
            "pre_notification_cgroup_memory_peak_bytes": 156188672,
            "pre_notification_cpu_us": 1459886,
            "unit": "jepa-jr-qual-690b0afb-0372-4a56-9319-6be27c9dc782.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "REPLACED_MANIFEST",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_receipt_sha256": "2f1760ef32a5f156f7330332ca08f5f84069d29fd533530de379948f90710ea9",
            "fixture_reservation_sha256": "40a80d5bfcced97c11c38805b989dddb7a62a88c9e15140b074a647b25f74771",
            "pre_notification_cgroup_memory_peak_bytes": 155734016,
            "pre_notification_cpu_us": 1465516,
            "unit": "jepa-jr-qual-e3cd9bfa-2746-4fdc-ac6e-8e32aabdc5ab.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "CALLBACK_FAILED",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_receipt_sha256": "cfcb4b0d856fd4780794970d3259a0579e7f61ae558dc2b10c3481375555f153",
            "fixture_reservation_sha256": "14f216487f743fff7d63d0d8cb2034c5c26c16e586e691c6a2ee9382a2d904ec",
            "pre_notification_cgroup_memory_peak_bytes": 155746304,
            "pre_notification_cpu_us": 1512566,
            "unit": "jepa-jr-qual-630efcf3-9d85-412b-a244-9f91955a4396.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "RESIDUAL_MEMBER",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "cpu_us_at_last_sample": 3389526,
            "cpu_us_at_signal_boundary": 2403979,
            "unit": "jepa-jr-fixture-47704a5e-ae42-419e-811f-544d9c31c7f1.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "SIGTERM",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "cpu_us_at_signal_boundary": 2244924,
            "unit": "jepa-jr-fixture-cbb36dd1-1cd2-46af-8703-43f1e00239e6.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "SIGKILL",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "cpu_us_at_last_sample": 2242169
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "RESTART",
          "wall_bound_seconds": 45
        }
      ],
      "junit_sha256": "f246ae8b407d1e03368e0d5c7170dde3cd2fd0d379f1daf40744e15d3f5b6fb8",
      "outer_receipt_sha256": "6b18dbfe5523ef427fb8fccb20eacb66d7e63c1eed272cc6f908cbf6f66a82ad",
      "outer_session": "68a29d74-aaf7-47c2-9e88-62406a4246b0"
    },
    {
      "amendment": 9,
      "external_scratch_retained_apparent_bytes": 215326,
      "isolated_service_bound_count": 6,
      "isolated_services": [
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_reservation_sha256": "5a16dd550f5e7499bdbb783b79bc5eab07d37b0147d4c354110ecee23bc9613c",
            "unit": "jepa-jr-qual-1ef5d71a-420d-4116-8427-e5ee31052968.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "REPLACED_MANIFEST",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_receipt_sha256": "3777fc4f85305ea0cf564f80487ef4cd7250cb016b2626aa6cde28b6d9b0c899",
            "fixture_reservation_sha256": "e81c275acfc9b17c1185b79da1d1df06fffeacc9d8916b4588b48eef0987bad3",
            "pre_notification_cgroup_memory_peak_bytes": 164626432,
            "pre_notification_cpu_us": 3720662,
            "unit": "jepa-jr-qual-a52c0c75-c02c-4edb-9574-0bdc3d9406da.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "CALLBACK_FAILED",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_receipt_sha256": "53de93cdc08a8fec288e10e14eb24c92839c5322417fe5852da0f68473f379e7",
            "fixture_reservation_sha256": "695b51f59d3f07afdd58203091b5de535cdf0da25e0ba5329261ee9df77848cb",
            "pre_notification_cgroup_memory_peak_bytes": 164569088,
            "pre_notification_cpu_us": 3882117,
            "unit": "jepa-jr-qual-222a7ccd-0e88-4923-abb0-97a0e1d658ff.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "RESIDUAL_MEMBER",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "cpu_us_at_last_sample": 4753897,
            "cpu_us_at_signal_boundary": 4753222,
            "unit": "jepa-jr-fixture-8f772f12-7a80-45f9-b3b7-99c8c36b9bbc.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "SIGTERM",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "cpu_us_at_signal_boundary": 2270549,
            "unit": "jepa-jr-fixture-2be9735c-96d0-442b-8103-d85287573d54.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "SIGKILL",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "cpu_us_at_last_sample": 2230515
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "RESTART",
          "wall_bound_seconds": 45
        }
      ],
      "junit_sha256": "446be34c51f006a597b741d10bb5da397c2bf7802a503e755ab622ed934deb71",
      "outer_receipt_sha256": "b3069736b762cc10de963d073df0d06133f95427237c2295ac376861eb835c0c",
      "outer_session": "2cfc2013-1da8-482b-98b2-40913c7502b8"
    },
    {
      "amendment": 9,
      "external_scratch_retained_apparent_bytes": 1365586,
      "isolated_service_bound_count": 6,
      "isolated_services": [
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_reservation_sha256": "ab59dcc8a4fff9b99dcab0b887c0f2a81469bd0b1ba1ab1f3511bc8f76b3c0c9",
            "unit": "jepa-jr-qual-0ee3df0a-8d90-4fa2-9031-b2899936c38c.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "REPLACED_MANIFEST",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_receipt_sha256": "b4efa6a6caa3c0ff2fe2ceff7c6768a3a03db8571f1531e0794d7e0dc36c3a85",
            "fixture_reservation_sha256": "dc965e1d9132c8a98b529ff34f27685980997d21fb9bf332e3d18234e8ea68bb",
            "pre_notification_cgroup_memory_peak_bytes": 156135424,
            "pre_notification_cpu_us": 1471494,
            "unit": "jepa-jr-qual-57ad929f-1552-48de-9d60-14d1e458b19b.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "CALLBACK_FAILED",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_receipt_sha256": "6ef6618ca78927508d51a691c3189ac78cc26ef701c1b079748606a80dc4cb16",
            "fixture_reservation_sha256": "a8b7a5e07e8786059e2aee8329b447b7713c761f700e1bd35633b742836ef9a7",
            "pre_notification_cgroup_memory_peak_bytes": 155750400,
            "pre_notification_cpu_us": 1555748,
            "unit": "jepa-jr-qual-3c8c63a7-c583-4c22-ad9a-03db2d3ee4c5.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "RESIDUAL_MEMBER",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "cpu_us_at_last_sample": 4723564,
            "cpu_us_at_signal_boundary": 4722992,
            "unit": "jepa-jr-fixture-c2821c67-fbef-4a81-b39c-00fb8eccdf3c.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "SIGTERM",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "cpu_us_at_signal_boundary": 2231759,
            "unit": "jepa-jr-fixture-bbb6c938-e002-46f6-855c-e6908c228bfa.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "SIGKILL",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "cpu_us_at_last_sample": 2233395
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "RESTART",
          "wall_bound_seconds": 45
        }
      ],
      "junit_sha256": "d76d9e2d3635c37a706bccc512ba91934736857f330a1fbc4f60768ccb91734a",
      "outer_receipt_sha256": "7f3cc996555e07ee954f0aff8d3f24910bd65b2b04a43703ff7f2b99eade2309",
      "outer_session": "93221a7d-e117-4d74-8484-ba026f2f1ec9"
    },
    {
      "amendment": 10,
      "external_scratch_retained_apparent_bytes": 155482,
      "isolated_service_bound_count": 3,
      "isolated_services": [
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_reservation_sha256": "5a289a35f75cff6616ca47eb1d6ba61ad3ddf8ca561a88e197ed9f86188eae5a",
            "unit": "jepa-jr-qual-c2da63e9-1f68-44df-a4cc-1229b0f1c3e1.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "REPLACED_MANIFEST",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_receipt_sha256": "e19c7df10b7a5cf11ca37c751c06f4b5e2b5bd05296692ffbe956cb6974e47a4",
            "fixture_reservation_sha256": "e58c57f690525ab95070117c879da05aa0a4a8de691e7dade2ca5853a5cdf75b",
            "pre_notification_cgroup_memory_peak_bytes": 155729920,
            "pre_notification_cpu_us": 1467951,
            "unit": "jepa-jr-qual-2804ad3c-523a-4103-a27c-374a61a8af73.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "CALLBACK_FAILED",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_receipt_sha256": "a99bd0f87f199cd8c1c37eff16b893fc4106e87a33bd6569a3228506724be5c7",
            "fixture_reservation_sha256": "7eae85243486ce82a1d6b8a5a11cc9e085588589c08ac3ba9122549e276bff6e",
            "pre_notification_cgroup_memory_peak_bytes": 156504064,
            "pre_notification_cpu_us": 1558723,
            "unit": "jepa-jr-qual-542c0357-d888-4882-bf9e-223f76302dea.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "RESIDUAL_MEMBER",
          "wall_bound_seconds": 45
        }
      ],
      "junit_sha256": "f7bab605ff20b2ef43b91bd605f4b58b413a8ce7d4c13cc595f2e055273c2119",
      "outer_receipt_sha256": "3121abec59914561c1beb08221d14a81177f99aa75987e46dfcd2cab08a4b1d7",
      "outer_session": "f8f973ec-824b-4e20-8d19-a49c8e1f4899"
    },
    {
      "amendment": 10,
      "external_scratch_retained_apparent_bytes": 1418963,
      "isolated_service_bound_count": 6,
      "isolated_services": [
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_reservation_sha256": "7fe31ef89c4eb72dd3b8c8030e3cec42afd12c92c64fe6b1d026d11eb01d4384",
            "unit": "jepa-jr-qual-fb08748c-21b2-40e6-9d57-fe8bf12e0b56.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "REPLACED_MANIFEST",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_receipt_sha256": "7908ca3adde63a39be66f3ae56fca4ff9d278756a1e4ff0d104798e57be09ffc",
            "fixture_reservation_sha256": "6fc9e910fe3ba972d621a62d19b95bd02731628ad3fe63ecc551e947af4645c2",
            "pre_notification_cgroup_memory_peak_bytes": 157741056,
            "pre_notification_cpu_us": 1457687,
            "unit": "jepa-jr-qual-65031084-636d-4d58-a0f1-f106efb15128.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "CALLBACK_FAILED",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "fixture_receipt_sha256": "474dddd3d6689a59872c8a0b017b2794b81a6a92173079d31716dd774c20a7ea",
            "fixture_reservation_sha256": "bee857b331f953090928eadffb8e9687efbeb36007a9a3c2cdf404e0d2d2f244",
            "pre_notification_cgroup_memory_peak_bytes": 157265920,
            "pre_notification_cpu_us": 1557435,
            "unit": "jepa-jr-qual-ef8cff34-6543-4657-a954-7e266e2c67ea.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "RESIDUAL_MEMBER",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "cpu_us_at_last_sample": 4711382,
            "cpu_us_at_signal_boundary": 4710531,
            "unit": "jepa-jr-fixture-39713400-080e-402c-9775-ac9b7021b7bd.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "SIGTERM",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "cpu_us_at_signal_boundary": 2238661,
            "unit": "jepa-jr-fixture-540edd1f-9d54-4d55-9fd4-658439082519.service"
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "SIGKILL",
          "wall_bound_seconds": 45
        },
        {
          "charge_cpu_us": 2160000000,
          "observed_partial_counters": {
            "cpu_us_at_last_sample": 2225298
          },
          "reserved_memory_bytes": 2147483648,
          "scenario": "RESTART",
          "wall_bound_seconds": 45
        }
      ],
      "junit_sha256": "beedd84bb10f66b0689a9476a10c3de414b5dfa8a27f28e4d07c17cb96a6236f",
      "outer_receipt_sha256": "85d039ec85f88b1b8ad952d426df02a771aeb59dc386d470470d7a2d7f04df18",
      "outer_session": "0bfdc024-ffd3-4474-b0c9-e5552341d16d"
    }
  ],
  "retained_disk_snapshot": [
    {
      "combined_retained_apparent_bytes": 12147,
      "external_scratch_directory_apparent_bytes": null,
      "job_directory_apparent_bytes": 12147,
      "peak_disk_bytes": null,
      "session": "5e252b18-d6a2-4c8c-9c1c-159c02af6c51"
    },
    {
      "combined_retained_apparent_bytes": 189674,
      "external_scratch_directory_apparent_bytes": 155482,
      "job_directory_apparent_bytes": 34192,
      "peak_disk_bytes": null,
      "session": "f8f973ec-824b-4e20-8d19-a49c8e1f4899"
    },
    {
      "combined_retained_apparent_bytes": 1464931,
      "external_scratch_directory_apparent_bytes": 1418963,
      "job_directory_apparent_bytes": 45968,
      "peak_disk_bytes": null,
      "session": "0bfdc024-ffd3-4474-b0c9-e5552341d16d"
    },
    {
      "combined_retained_apparent_bytes": 1579380,
      "external_scratch_directory_apparent_bytes": 997943,
      "job_directory_apparent_bytes": 581437,
      "peak_disk_bytes": null,
      "session": "4754c2f9-54df-4461-8bec-1da01a6a4540"
    },
    {
      "combined_retained_apparent_bytes": 1579141,
      "external_scratch_directory_apparent_bytes": 997943,
      "job_directory_apparent_bytes": 581198,
      "peak_disk_bytes": null,
      "session": "f2bf006a-fdbc-41dd-bde2-68e19adc2e88"
    },
    {
      "combined_retained_apparent_bytes": 1579142,
      "external_scratch_directory_apparent_bytes": 997943,
      "job_directory_apparent_bytes": 581199,
      "peak_disk_bytes": null,
      "session": "c4e1d17b-2fb8-4aec-a709-262a84254ff0"
    },
    {
      "combined_retained_apparent_bytes": 1579141,
      "external_scratch_directory_apparent_bytes": 997943,
      "job_directory_apparent_bytes": 581198,
      "peak_disk_bytes": null,
      "session": "683de8bb-abf5-451b-8246-c81c1b93d82c"
    },
    {
      "combined_retained_apparent_bytes": 1026612,
      "external_scratch_directory_apparent_bytes": 997943,
      "job_directory_apparent_bytes": 28669,
      "peak_disk_bytes": null,
      "session": "c1134e5d-83d3-4dc0-b173-5e124e097752"
    }
  ],
  "review_input_qualification_sha256": "712ffe0c335d1afdb053495e60e66544c228d9af1e568ffc27643e6b41e38b66",
  "schema": "jepa_gaussian_repair/jr02_f3_1_attestation_supplement/1",
  "status": "EVIDENCE_SUPPLIED_INDEPENDENT_ACCEPTANCE_PENDING",
  "underlying_attestation_sha256": "16d5c956a6d6fb0412b877b018cea87b82b88814c989f047d719180c30bac522",
  "w_c_receipt_sha256": "dae26efad52eaa09070b126562674f4e7a476443554880e3976712cfbca8baa8",
  "w_c_response_sha256": "096d0d6987144ca2f5a5944727bd85312a08a60328317d5679ac9c5354cb2f03"
}
```

## Qualification supplement fields relevant to F3-1

```json
{
  "attestation_sha256": "16d5c956a6d6fb0412b877b018cea87b82b88814c989f047d719180c30bac522",
  "green_receipt_sha256": "85d039ec85f88b1b8ad952d426df02a771aeb59dc386d470470d7a2d7f04df18",
  "jr03_proposal_status": "WITHHELD_OPEN_FINDING",
  "readiness": "NEEDS_FIX",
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
  "review": {
    "closed": [
      "F1",
      "F2",
      "F4",
      "F5",
      "F6"
    ],
    "f3_supplement_sha256": "8d360b819d61dc2e44a664e092a7adfab329ca565bde6ba965c1480019971638",
    "initial_read_group": 31,
    "model": "claude-opus-5-5",
    "open": [
      "F3-1"
    ],
    "receipt_sha256": "dae26efad52eaa09070b126562674f4e7a476443554880e3976712cfbca8baa8",
    "reported_usd": 2.8732484000000005,
    "response_sha256": "096d0d6987144ca2f5a5944727bd85312a08a60328317d5679ac9c5354cb2f03",
    "session": "e92892a2-b291-494f-bd43-d09b81339fb9",
    "verdict": "NEEDS_FIX",
    "worker_exit": 0
  },
  "schema": "jepa_gaussian_repair/jr02_qualification/1",
  "scientific_authority": false,
  "status": "BLOCKED_AUDIT_PENDING_F3_INDEPENDENT_ACCEPTANCE",
  "t08_receipt_sha256": "fdc510a19af77bad6d5369f44ef9b02dafc9820068286093b0b4b3a5acd5aea4",
  "technical_budget_usage": {
    "cpu_jobs": 34,
    "cpu_usage_us": 4233890023,
    "memory_peak_bytes": 2262167552,
    "wall_seconds": 1372
  }
}
```
