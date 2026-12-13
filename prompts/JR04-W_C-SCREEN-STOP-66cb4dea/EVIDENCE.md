# W_C evidence · JR04 SCREEN scientific stop

Design: 66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc. The preparation draft had 14 terminal fits. This view reconciles all 20 against sealed SCREEN.
Preparation draft SHA-256: 963208658715fc0b858e781b8b642b5b6c9753491f349c3845c9df6f553ac01e.
The coordinator checked the underlying digests, exact sidecar bindings, artifact sizes, cgroups and CSV reconciliation. The mounted review has these checks, byte mirrors of the compact authority and manifests, a per-epoch gate extract, and the mounted code. Full sidecars and large exported CSVs are outside the review mount.

## Sealed fit outcomes by recipe and seed

All rows are fit 100. G0 to G3 counts refer to epochs with PASS. For L0, Best epoch is the legacy raw-objective checkpoint. Diagnostic score is from the last epoch. Terminal selection score is null in all 20 sidecars.

| Recipe | Seed | Epochs | Best epoch | Terminal status | G0 | G1 | G2 | G3 | Fully eligible | Last diagnostic score | Outcome SHA-256 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---|
| L0 | 11 | 49 | 39 | PASS | 49 | — | — | — | — | — | 07ef6c86a338603ef9a0891d5d10b02b20c4fb8688b38e1f2787c72be8020990 |
| L0 | 12 | 111 | 101 | PASS | 111 | — | — | — | — | — | 07b2fab12c3023eccbe1c082f1780b5ab63ebe4e0821e2edc52f81bc138142d4 |
| L0 | 13 | 32 | 22 | PASS | 32 | — | — | — | — | — | ce0788306acb0be6198bdaf3206c89db3559a8631261e0b40de11c6bd3dae76f |
| L0 | 14 | 95 | 85 | PASS | 95 | — | — | — | — | — | cedcd31f052f8b8e79bd2367c6d5d9b329c52d2e4e6957246b547a8b143868f7 |
| L0 | 15 | 63 | 53 | PASS | 63 | — | — | — | — | — | fe407e95d65358dfc25c8e8e052f3ed7af05cc8e604cdae5413ad4ea2380f4e4 |
| T1 | 11 | 200 | — | NO_ELIGIBLE_CHECKPOINT | 200 | 172 | 0 | 0 | 0 | -0.00318558998 | 0aaabfa6a3f5c0e454ba339d8f98f20654e21a98021500e9ecdb1187726fdca8 |
| T1 | 12 | 200 | — | NO_ELIGIBLE_CHECKPOINT | 200 | 184 | 0 | 0 | 0 | -0.00787496928 | e18665e9d4b5954d54ffec1f7c526f6fe6fd1c563901a82fea91c49a0e3b542e |
| T1 | 13 | 200 | — | NO_ELIGIBLE_CHECKPOINT | 200 | 195 | 0 | 0 | 0 | -0.00319826969 | f6ecb86524face65d4cf70107d5c8e767a5d724025e8fcf5d3af3274d099c2b1 |
| T1 | 14 | 200 | — | NO_ELIGIBLE_CHECKPOINT | 200 | 191 | 0 | 0 | 0 | -0.000675110081 | c8faa0f6fe4f644de374b8c9c3de9424ebfd5f9947769cf9b956455102366359 |
| T1 | 15 | 200 | — | NO_ELIGIBLE_CHECKPOINT | 200 | 187 | 0 | 0 | 0 | -0.00370862962 | 1522a1d0c622282c3bfe7d76a4cee91da10bba25f2780b29a26584a9971b1af0 |
| G1 | 11 | 200 | — | NO_ELIGIBLE_CHECKPOINT | 200 | 200 | 127 | 0 | 0 | 0.421619111 | 19f6d1cf9aa3c24a5e96346f143936005e864b24f42fa115a1a226dae88574ca |
| G1 | 12 | 200 | — | NO_ELIGIBLE_CHECKPOINT | 200 | 200 | 111 | 0 | 0 | 0.324053248 | c7520fa604a86cec580b5816a72ebe99ceec9b76d37396b113a1ebb1462bc167 |
| G1 | 13 | 200 | — | NO_ELIGIBLE_CHECKPOINT | 200 | 200 | 89 | 0 | 0 | 0.323937058 | 11cf97cba3854f278f40f5d8f1a9b0a178d05af21d64fb31651f1069909fe088 |
| G1 | 14 | 200 | — | NO_ELIGIBLE_CHECKPOINT | 200 | 200 | 127 | 0 | 0 | 0.501946768 | 6896333c528b3acbacfd8756542474df5d42182644255a9a5fc973da526f36bd |
| G1 | 15 | 200 | — | NO_ELIGIBLE_CHECKPOINT | 200 | 200 | 112 | 0 | 0 | 0.438475795 | d5ed74b421e5b3069097e356613dd020d592d815a1015af424c1a4494f26d729 |
| G2 | 11 | 200 | — | NO_ELIGIBLE_CHECKPOINT | 200 | 200 | 0 | 0 | 0 | -2.9613571 | 2416e399c731e68b3afcc9f89eca7873995513ad887c3deccb7021927c4d7e15 |
| G2 | 12 | 200 | — | NO_ELIGIBLE_CHECKPOINT | 200 | 200 | 0 | 0 | 0 | -1.72656073 | 8af54c28843aefff3f4c24bbe037ec4d9e4fec80e61eb02799645475bd126591 |
| G2 | 13 | 200 | — | NO_ELIGIBLE_CHECKPOINT | 200 | 200 | 0 | 0 | 0 | -1.41588857 | fee706f80e289068888a48ce0ffc02bdd043935b72256efbe2b9f90f06131741 |
| G2 | 14 | 200 | — | NO_ELIGIBLE_CHECKPOINT | 200 | 200 | 0 | 0 | 0 | -4.54516442 | 5d111ab0ddef681f0a2f4fc3bca04edbd346f02b30e99c6bfd70eedc8ea2a01f |
| G2 | 15 | 200 | — | NO_ELIGIBLE_CHECKPOINT | 200 | 200 | 0 | 0 | 0 | -1.1297706 | 57146a2dc277f742a99dc7badc22f0a1f00b1eeee68073d6adb48bf9289fa8a4 |

## Closed job receipts

| Phase | Session | Exit | CPU jobs | Receipt SHA-256 | Phase manifest SHA-256 |
|---|---|---:|---:|---|---|
| PRE_SCREEN | 42db5622-bc20-4f58-a238-2522fbd2f9a1 | 0 | 1 | 7ad397a047f1db2bc9dec45671c7f92b8a4783cd06290c43c3454915f838013f | f1ce1a62fa7b8d153c13c260d438014763b5623724cd8b5ce24fc39967731d2c |
| SCREEN | 957ae906-4ce9-41e2-b439-bbedcafc1ca9 | 75 | 17 | 57f3d059535bb7a4f9fbfa6312b7d5297a2e2625e63f8ebca80e4ea0f86aa0f1 | — |
| SCREEN | 019e9324-c1ee-4e20-92f5-2e087ec326f6 | 0 | 13 | cf55628e0cf36c028fd7cc71fac3cb05e71ac16371bb8f323550ae0d171922aa | 2b2d439ca8425b7638903c00ee9ef4dc3917bd182254761e22f19b2443c88a5e |
| EXPORT | 4b7436f0-c59c-4027-b34c-43c5516d6624 | 0 | 1 | b5adc31b62e116fe49e856f3810bd262d8c5be8179968e90e3688fd6c494ea82 | d7c486754654f373cd7d1975260cae1f2942710d8c3bda6363202d2e0a7a1869 |

All four receipts are CLOSED and drained. SCREEN preserved the 5 L0 and first 3 T1 terminal sidecars across the technical stop. The resumed SCREEN reservation was 13 CPU jobs. Campaign final debit is 32 CPU jobs.

## Authority and sealed exports

### Signed GO · SHA-256 323f80fb34d86d75468cc7270bb78dfccc7eece6005f335a319af3151a9a9528

~~~json
{
  "base_commit": "49ef98eff7201d418b484ef4ba1d16073174495a",
  "budget": {
    "cpu_jobs": 47,
    "cpu_reservation_rule": "Workers times enclosing wall, including the stop grace.",
    "cpu_seconds_total": 4857297,
    "disk_bytes_total": 68719476736,
    "disk_reservation_rule": "Campaign storage and retained scratch plus the next unit reservation. Per-unit reservation covers two checkpoint partitions per worker and the private scratch bound.",
    "gpu_seconds_total": 0,
    "gpus": 0,
    "partition_bytes_max": 1073741824,
    "planned_jobs_by_phase": {
      "ABLACTIONS": 1,
      "DEV_READOUT": 1,
      "EXPORT": 1,
      "FREEZE_RECIPE": 1,
      "FROZEN_JR_EVAL": 1,
      "PRE_SCREEN": 1,
      "REPLICATION": 9,
      "SCREEN": 20
    },
    "planned_run_jobs_including_pool_coordinators": 37,
    "pool_waves_planned": 5,
    "ram_bytes_aggregate": 68719476736,
    "ram_bytes_per_unit": 8589934592,
    "scratch_bytes_per_unit": 268435456,
    "systemd_stop_grace_seconds": 60,
    "technical_retries_reserved": 2,
    "wall_seconds_total": 623699,
    "wall_seconds_unit_by_phase": {
      "ABLACTIONS": 900,
      "DEV_READOUT": 14400,
      "EXPORT": 900,
      "FREEZE_RECIPE": 900,
      "FROZEN_JR_EVAL": 900,
      "PRE_SCREEN": 900,
      "REPLICATION": 86400,
      "SCREEN": 86400
    }
  },
  "config_path": "configs/jr04_train_dev.json",
  "config_sha256": "ab9ad54efec5ab8396d739214eaaccdec6a89ce72e317d4a8c86dc7ca553cdac",
  "continuation": {
    "accounting": {
      "archived_storage_bytes": 16384,
      "carry_forward_retained_scratch_bytes": 4096,
      "cpu_and_wall_caps_rounded_down": true,
      "cpu_jobs_debit": 1,
      "cpu_usage_us_debit": 2087515,
      "disk_rule": "Garder le plafond à 68719476736 octets. Pointer les 4096 octets de scratch retenus comme charge du prédécesseur dans l’enveloppe. Consigner séparément les 16384 octets d’archive et la borne de scratch libérée.",
      "pre_screen_replay_included": true,
      "released_scratch_bound_bytes": 268435456,
      "wall_seconds_debit": 0.04434513859450817
    },
    "matrix_budget_compatibility": {
      "budget_delta_fields": [
        "cpu_jobs",
        "cpu_seconds_total",
        "wall_seconds_total"
      ],
      "exact_budget_equality_required": true,
      "predecessor_matrix": {
        "path": "prompts/MATRIX-JR04-TRAIN-DEV.json",
        "sha256": "bf338f85c4c31d29b42f46d410d289233dd169b2d76cee009aae0fd44e598bb4"
      },
      "replacement_matrix_path": "prompts/MATRIX-JR04-TRAIN-DEV-AMENDMENT.json",
      "rule": "Écrire la matrice de remplacement à un chemin distinct. La matrice de remplacement est identique à la matrice du prédécesseur hors les trois plafonds débités. Le runner vérifie toujours l’égalité intégrale des budgets de la matrice et du descripteur.",
      "strategy": "NEW_MATRIX_PATH_AND_MATCHING_RESIDUAL_BUDGET"
    },
    "original_budget": {
      "cpu_jobs": 48,
      "cpu_reservation_rule": "Workers times enclosing wall, including the stop grace.",
      "cpu_seconds_total": 4857300,
      "disk_bytes_total": 68719476736,
      "disk_reservation_rule": "Campaign storage and retained scratch plus the next unit reservation. Per-unit reservation covers two checkpoint partitions per worker and the private scratch bound.",
      "gpu_seconds_total": 0,
      "gpus": 0,
      "partition_bytes_max": 1073741824,
      "planned_jobs_by_phase": {
        "ABLACTIONS": 1,
        "DEV_READOUT": 1,
        "EXPORT": 1,
        "FREEZE_RECIPE": 1,
        "FROZEN_JR_EVAL": 1,
        "PRE_SCREEN": 1,
        "REPLICATION": 9,
        "SCREEN": 20
      },
      "planned_run_jobs_including_pool_coordinators": 37,
      "pool_waves_planned": 5,
      "ram_bytes_aggregate": 68719476736,
      "ram_bytes_per_unit": 8589934592,
      "scratch_bytes_per_unit": 268435456,
      "systemd_stop_grace_seconds": 60,
      "technical_retries_reserved": 2,
      "wall_seconds_total": 623700,
      "wall_seconds_unit_by_phase": {
        "ABLACTIONS": 900,
        "DEV_READOUT": 14400,
        "EXPORT": 900,
        "FREEZE_RECIPE": 900,
        "FROZEN_JR_EVAL": 900,
        "PRE_SCREEN": 900,
        "REPLICATION": 86400,
        "SCREEN": 86400
      }
    },
    "replacement_budget": {
      "cpu_jobs": 47,
      "cpu_reservation_rule": "Workers times enclosing wall, including the stop grace.",
      "cpu_seconds_total": 4857297,
      "disk_bytes_total": 68719476736,
      "disk_reservation_rule": "Campaign storage and retained scratch plus the next unit reservation. Per-unit reservation covers two checkpoint partitions per worker and the private scratch bound.",
      "gpu_seconds_total": 0,
      "gpus": 0,
      "partition_bytes_max": 1073741824,
      "planned_jobs_by_phase": {
        "ABLACTIONS": 1,
        "DEV_READOUT": 1,
        "EXPORT": 1,
        "FREEZE_RECIPE": 1,
        "FROZEN_JR_EVAL": 1,
        "PRE_SCREEN": 1,
        "REPLICATION": 9,
        "SCREEN": 20
      },
      "planned_run_jobs_including_pool_coordinators": 37,
      "pool_waves_planned": 5,
      "ram_bytes_aggregate": 68719476736,
      "ram_bytes_per_unit": 8589934592,
      "scratch_bytes_per_unit": 268435456,
      "systemd_stop_grace_seconds": 60,
      "technical_retries_reserved": 2,
      "wall_seconds_total": 623699,
      "wall_seconds_unit_by_phase": {
        "ABLACTIONS": 900,
        "DEV_READOUT": 14400,
        "EXPORT": 900,
        "FREEZE_RECIPE": 900,
        "FROZEN_JR_EVAL": 900,
        "PRE_SCREEN": 900,
        "REPLICATION": 86400,
        "SCREEN": 86400
      }
    }
  },
  "decision": "GO",
  "descriptor_path": "prompts/DESCRIPTOR-JR04-TRAIN-DEV.json",
  "descriptor_sha256": "66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc",
  "design_id": "66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc",
  "duration_preparation": {
    "coordination_sha256": "ba48f851218c904fe2631ac3030c866aa9dc4ab82eabff8786a3a194c1ff4cd9",
    "go_path": "/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209/GO-JR04-DURATION-PREP-AMENDMENT-1.json",
    "go_sha256": "a73b25425ca3bf76d195b681bb19f03be4c0a03c992b3c2fd8a6cb4381a809e8",
    "predecessor_accounting": {
      "archived_storage_bytes": 16384,
      "carry_forward_retained_scratch_bytes": 4096,
      "cpu_and_wall_caps_rounded_down": true,
      "cpu_jobs_debit": 1,
      "cpu_usage_us_debit": 2087515,
      "disk_rule": "Garder le plafond à 68719476736 octets. Pointer les 4096 octets de scratch retenus comme charge du prédécesseur dans l’enveloppe. Consigner séparément les 16384 octets d’archive et la borne de scratch libérée.",
      "pre_screen_replay_included": true,
      "released_scratch_bound_bytes": 268435456,
      "wall_seconds_debit": 0.04434513859450817
    },
    "predecessor_design_id": "5a0140dfd42cb88b29a69158eeb9b9f1441c381c85ab5ed349f9ae5b3c1975a9",
    "preflight_attempt_reservation_sha256": "75a34f668623049f7e7454a548e0513284cea83ad866ea799069b7ab771c09be",
    "qualification": {
      "green": {
        "pytest": {
          "errors": 0,
          "failures": 0,
          "skipped": 0,
          "tests": 184
        },
        "receipt_path": "logs/jepa-gaussian-repair/jr04-duration-prep/amendment-1/GREEN/job.receipt.json",
        "receipt_sha256": "1251e5ce4940623e92c9ca14c130b8bb7e9bebe12ed902b25b73f6625295f2ca",
        "session": "0d5a3a8f-2a49-401f-8753-e75f0b530b6f"
      },
      "red": {
        "pytest": {
          "errors": 0,
          "failures": 12,
          "skipped": 0,
          "tests": 18
        },
        "receipt_path": "logs/jepa-gaussian-repair/jr04-duration-prep/amendment-1/RED/job.receipt.json",
        "receipt_sha256": "3fe466d235fd3abec340f0e7708f3be1851a552303bbf29e53adb64bb9d3622e",
        "session": "4b920111-8d30-4164-aa39-aa95e7a62739"
      }
    },
    "reserved_cpu_jobs": 9,
    "scientific_draws": 0,
    "scientific_worker_launches": 0
  },
  "environment_id": "8e0811b9e9ad4274188ed207b47e4c25f8ee1fa14e51493936f359ae6e9cf89a",
  "execution_preconditions": {
    "run_contract": "Use the sealed entry point, reservations, fixed matrix and numerical environment.",
    "scientific_registration": "Separate JR04_TRAIN_DEV_GO signed and registered by C"
  },
  "gate_margins": {
    "G2_gain_id_min": 0.1,
    "G4_full_gain_constant_min": 0.05,
    "G4_masked_gain_id_min": 0.05
  },
  "kind": "JR04_TRAIN_DEV_GO",
  "matrix_path": "prompts/MATRIX-JR04-TRAIN-DEV-AMENDMENT.json",
  "matrix_sha256": "29a864ef7a2f6ef9ef09e72ed0096b8260ce15ee7aadd5ad05de67c00089597c",
  "phase_order": [
    "PRE_SCREEN",
    "SCREEN",
    "ABLACTIONS",
    "FREEZE_RECIPE",
    "REPLICATION",
    "DEV_READOUT",
    "FROZEN_JR_EVAL",
    "EXPORT"
  ],
  "profile_path": "prompts/PROFILE-JR04-TRAIN-DEV.json",
  "profile_sha256": "e83cab516b8a628d9f4a34387cb74f5998846ee85222c9495e59bd3459473094",
  "retry": {
    "aggregate_cap_rule": "Charge closed cgroup CPU and wall, actual launched jobs, retained storage and scratch reservations. Count one coordinator per attempt. Retry only after drainage, by sealed fit outcome and last complete epoch. At most one retry per phase and two across the campaign. The remaining aggregate cap controls retry width and duration.",
    "allow_resume": true,
    "blocking_failures": [
      "G0",
      "BLOCKED_INTEGRITY",
      "BUDGET_EXHAUSTED",
      "UNRECONCILED_RESERVATION"
    ],
    "budgeted_retry_wave_equivalents": 2,
    "exact_pending_rule": "Reserve and launch only fits missing a verified terminal sidecar. A terminal NONFINITE seed is counted once.",
    "integrity_outcome": "BLOCKED_INTEGRITY",
    "max_technical_retries_campaign": 2,
    "max_technical_retries_per_unit": 1,
    "nonfinite_model_outcome": "record failure and stop affected seed without replacement",
    "requires_drained_true": true,
    "requires_same_sources_config_seed_environment": true,
    "reseed": false,
    "resource_outcome": "BUDGET_EXHAUSTED",
    "resume_boundary": "last complete sealed epoch with optimizer, EMA, RNG and batch counter, or sealed phase"
  },
  "review_budget": {
    "auth_route": "CLAUDE_AI_OAUTH_ONLY",
    "effort": "xhigh",
    "fd9": "UNUSED",
    "gateway_sha256": "116cd546b7a79ee5f09415bea44261c335bca359f008ef774a63a100d1baf876",
    "launcher_sha256": "62365c529e66a529e709cec2266bae621524fdd120b54923638a164e9e686dcf",
    "max_units": 6,
    "minimum_oauth_margin_seconds": 7200,
    "mode": "READ_ONLY",
    "model": "claude-opus-5-5",
    "per_unit_wall_seconds": 7200,
    "rate_limit": {
      "consume_per_mission_retries": false,
      "max_rate_limit_waits": 4,
      "maximum_wait_minutes": 330,
      "model_reported_usd": 0,
      "on_http_429_after_fourth_wait": "BLOCKED_DELEGATION",
      "upstream_http_status": 429,
      "wait_minutes": [
        30,
        60,
        120,
        120
      ],
      "worker": {
        "claude_calls": false,
        "codex_polling": false,
        "fd9": "UNUSED",
        "kill_mode": "control-group",
        "launcher": "systemd-run --user",
        "max_concurrent_waits_per_mission": 1,
        "repository_writes": false,
        "wake_command": "codex queue --resume",
        "wake_thread": "01a26862-5380-77b1-bcf4-1e4e099f4f5d"
      }
    }
  },
  "runner": "experiments.jr04_runner",
  "schema": "jepa_gaussian_repair/jr04_train_dev_go/1",
  "scope": {
    "jr05_roles_authorized": false,
    "requires_registered_scientific_go": true,
    "scientifically_executable": true,
    "synthetic_only": true
  },
  "seed_registry_sha256": "af141afcebcf113f7c9e9bffd43c3b895115ee15003d253bde8d89782b4e4bfb",
  "source_manifest_path": "prompts/SOURCE-MANIFEST-JR04-TRAIN-DEV.json",
  "source_manifest_sha256": "b468fcae49a082a93fe1174d516feb6e862fea642f87f66742ae774d75dbc21b",
  "source_seal_path": "prompts/SOURCE-SEAL-JR04-TRAIN-DEV.json",
  "source_seal_sha256": "4ed86c40c1d432f6f155d2f50082e2895f80347639866155ad1176e507545959",
  "upstream": {
    "JR03_B_phase_sha256": "0ef5e2b1d2fe0f607d4783d3f9b8ca18f29d19b5a40202e1197a0cc3002eba70",
    "JR03_B_status": "PRETEXT_FEASIBLE",
    "JR03_EXPORT_manifest_sha256": "35aab509fd4afb3760b0b6cbb462086af55e24aad917b583ae0698cbb36ffb84",
    "JR03_GO_sha256": "143b7b25aa6880f8a474333aa288ab9b7cc19dcfa9dbd7227a2dc3fdcf7b185e",
    "JR03_W_C_receipt_sha256": "38e93148e0918554f9771ba80bab04d969e4c85db2e486d6fd9da512ba0eea3d",
    "JR03_W_C_verdict": "PASS",
    "JR03_design_id": "674bb9e1dacc31e5be82799ccd18b215c41677f113e596e245341369e789e255",
    "JR03_receipt_path": "logs/jepa-gaussian-repair/RECEIPT-JR03.md",
    "JR03_receipt_sha256": "1cce8c6f63d650139a090ec7378b2872fecd276277b3c6d60506eca1f4a1858e"
  },
  "authority": "Demande : enregistre REGISTERED_JR04_TRAIN_DEV_GO pour le design 66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc sur le GO proposé 8ad447d8d3f37bf7ce7078c1698a259c319b50bcac33aabb4b4e35c11f9179cc, en continuité sous 47 jobs CPU, 4 857 297 s CPU et 623 699 s murales, prédécesseur 5a0140df... conservé en archive.",
  "authority_sha256": "041be7ed0cffbbb60f54259de1846fc34e0058c48e54425457c19dc715c69b8e",
  "registered_at_utc": "2026-12-12T19:44:16Z",
  "writer_thread": "01a26860-43e4-7f51-a380-2717128f3e7a",
  "authorized_thread": "01a26862-5380-77b1-bcf4-1e4e099f4f5d",
  "worktree": "/home/m53/JEPA-jepa-gaussian-repair-20261209",
  "branch": "stream-jepa-gaussian-repair-20261209",
  "previous_receipt_path": "logs/jepa-gaussian-repair/jr04-duration-prep/amendment-1/GREEN/job.receipt.json",
  "previous_receipt_sha256": "1251e5ce4940623e92c9ca14c130b8bb7e9bebe12ed902b25b73f6625295f2ca",
  "plan_path": "prompts/plans/plan-jepa-gaussian-repair.md",
  "plan_sha256": "5314a8635caebc72681073537dd9232a3665394d58bf0b6cf7ada35c3a8e8f53",
  "spec_path": "prompts/SPEC-jepa-gaussian-repair.md",
  "spec_sha256": "75ac94a3d356fb7698262d619d44a318a020f6173541c0d729ff4212e8f15cb6",
  "proposal_path": "prompts/GO-JR04-PROPOSED.json",
  "proposal_sha256": "8ad447d8d3f37bf7ce7078c1698a259c319b50bcac33aabb4b4e35c11f9179cc",
  "environment_path": "prompts/ENVIRONMENT-JR03-DIAGNOSTIC.json",
  "seed_registry_path": "prompts/MATRIX-JR04-TRAIN-DEV-AMENDMENT.json",
  "seed_registry_key": "seeds",
  "scientific_stop_exports": {
    "ABLACTIONS": "NO_HEALTHY_MODEL",
    "DEV_READOUT": "NUMERIC_READOUT_UNSAFE",
    "FREEZE_RECIPE": "NO_HEALTHY_MODEL",
    "REPLICATION": "HEALTH_REPLICATION_FAILED",
    "SCREEN": "NO_ELIGIBLE_CHECKPOINT"
  },
  "execution_host": {
    "host": "scw-ia-baremetaliridium1",
    "route": "IA multi-CPU",
    "qualified_route": "C00_JR_LOCAL_CPU",
    "device": "cpu",
    "worktree": "/home/m53/JEPA-jepa-gaussian-repair-20261209",
    "branch": "stream-jepa-gaussian-repair-20261209",
    "concurrent_scientific_units": 8,
    "logical_cpus_per_scientific_unit": 1,
    "threads_per_worker": 1
  },
  "review_missions": [
    "W_C"
  ],
  "restrictions": {
    "seed_replacement": false,
    "gate_changes": false,
    "jr05_roles": [
      "CAL",
      "NULL_PLAN",
      "HOLD",
      "ALT"
    ],
    "jr05_roles_authorized": false,
    "gpu": false,
    "student_t7_extension": false,
    "d6_extension": false
  },
  "c00_receipt": {
    "path": "/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209/RECEIPT-C00-JR.md",
    "sha256": "c2f78550f53f4ebccad85e10823689488ecaa636abc53807b9fde8fb63e6d2e3"
  },
  "predecessor_coordination_snapshot": {
    "path": "/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209/coordination.jr04-pre-continuation-go.json",
    "sha256": "ba48f851218c904fe2631ac3030c866aa9dc4ab82eabff8786a3a194c1ff4cd9"
  },
  "predecessor_campaign": {
    "design_id": "5a0140dfd42cb88b29a69158eeb9b9f1441c381c85ab5ed349f9ae5b3c1975a9",
    "go_path": "/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209/GO-JR04-TRAIN-DEV-5a0140df.json",
    "go_sha256": "bef67e4207e162d824014f50ff8c607990685a86d8136dc4c6d563f100eda4f7",
    "terminal_state": "BLOCKED_DURATION_PREFLIGHT",
    "sealed_pre_screen": {
      "session": "d53f5b63-7e7d-4b40-b638-06ca3f4995a7",
      "receipt_path": "/home/m53/JEPA-jepa-gaussian-repair-20261209/logs/jepa-gaussian-repair/jr04/5a0140dfd42cb88b29a69158eeb9b9f1441c381c85ab5ed349f9ae5b3c1975a9/d53f5b63-7e7d-4b40-b638-06ca3f4995a7/job.receipt.json",
      "receipt_sha256": "ee0bc6c2f887bd6e9bf3fdc6d8af7769d818cdd61b47e89c100245c4170c305b",
      "manifest_path": "/home/m53/JEPA-jepa-gaussian-repair-20261209/results/jr_gaussian/5a0140dfd42cb88b29a69158eeb9b9f1441c381c85ab5ed349f9ae5b3c1975a9/PRE_SCREEN/manifest.json",
      "manifest_sha256": "e53636524b6841b0d5f930bcb54163e65b57c133a68c0d4019ca022028f8e6be",
      "ledger": "CLOSED",
      "drained": true,
      "cpu_jobs": 1,
      "cpu_usage_us": 2087515,
      "wall_seconds": 0.04434513859450817,
      "storage_bytes": 16384,
      "retained_bytes": 4096,
      "released_peak_bound_bytes": 268435456,
      "reservation_sha256": "508b20f527203c5dfd1b462c34af4f663be8a0104d2b07ddffc9af557111f1d1"
    },
    "screen_reservation": {
      "session": "39a2059d-982c-421b-9493-b4ab2dd0f6cc",
      "unit": "jepa-jr04-39a2059d-982c-421b-9493-b4ab2dd0f6cc.service",
      "state": "ABANDONED_AT_PREFLIGHT",
      "exit_reported": 78,
      "reservation_path": "/home/m53/JEPA-jepa-gaussian-repair-20261209/logs/jepa-gaussian-repair/jr04/5a0140dfd42cb88b29a69158eeb9b9f1441c381c85ab5ed349f9ae5b3c1975a9/39a2059d-982c-421b-9493-b4ab2dd0f6cc/reservation.json",
      "reservation_sha256": "be2b54f937a87b5eab021f986cb99afc1afb89b8071d91196cd2907aa1ffb9b5",
      "worker_stderr_path": "/home/m53/JEPA-jepa-gaussian-repair-20261209/logs/jepa-gaussian-repair/jr04-orchestration/5a0140dfd42cb88b29a69158eeb9b9f1441c381c85ab5ed349f9ae5b3c1975a9/39a2059d-982c-421b-9493-b4ab2dd0f6cc/worker.stderr",
      "worker_stderr_sha256": "6251e1e41d8a1b59e36a0a17983863d6bbaf0c70cf4975ef442395b48a3ba94d",
      "preflight_duration": "2d 23h 54min",
      "preflight_runtime_seconds": 258840,
      "fits_started": 0,
      "cpu_jobs_debited": 0,
      "receipt_present": false
    }
  }
}
~~~

### Descriptor · SHA-256 66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc

~~~json
{"base_commit":"49ef98eff7201d418b484ef4ba1d16073174495a","budget":{"cpu_jobs":47,"cpu_reservation_rule":"Workers times enclosing wall, including the stop grace.","cpu_seconds_total":4857297,"disk_bytes_total":68719476736,"disk_reservation_rule":"Campaign storage and retained scratch plus the next unit reservation. Per-unit reservation covers two checkpoint partitions per worker and the private scratch bound.","gpu_seconds_total":0,"gpus":0,"partition_bytes_max":1073741824,"planned_jobs_by_phase":{"ABLACTIONS":1,"DEV_READOUT":1,"EXPORT":1,"FREEZE_RECIPE":1,"FROZEN_JR_EVAL":1,"PRE_SCREEN":1,"REPLICATION":9,"SCREEN":20},"planned_run_jobs_including_pool_coordinators":37,"pool_waves_planned":5,"ram_bytes_aggregate":68719476736,"ram_bytes_per_unit":8589934592,"scratch_bytes_per_unit":268435456,"systemd_stop_grace_seconds":60,"technical_retries_reserved":2,"wall_seconds_total":623699,"wall_seconds_unit_by_phase":{"ABLACTIONS":900,"DEV_READOUT":14400,"EXPORT":900,"FREEZE_RECIPE":900,"FROZEN_JR_EVAL":900,"PRE_SCREEN":900,"REPLICATION":86400,"SCREEN":86400}},"config_path":"configs/jr04_train_dev.json","config_sha256":"ab9ad54efec5ab8396d739214eaaccdec6a89ce72e317d4a8c86dc7ca553cdac","environment_id":"8e0811b9e9ad4274188ed207b47e4c25f8ee1fa14e51493936f359ae6e9cf89a","environment_path":"prompts/ENVIRONMENT-JR03-DIAGNOSTIC.json","execution_preconditions":{"run_contract":"Use the sealed entry point, reservations, fixed matrix and numerical environment.","scientific_registration":"Separate JR04_TRAIN_DEV_GO signed and registered by C"},"gate_margins":{"G2_gain_id_min":0.1,"G4_full_gain_constant_min":0.05,"G4_masked_gain_id_min":0.05},"kind":"JR04_TRAIN_DEV_PRE_DRAW","lineage":{"JR02_profile_sha256":"3e63e3518c9d89cc7ffd6f8e97575e9244f0ab4aa0c116629a2448f9609fed9b","JR02_source_seal_sha256":"55b5634fe50709d56e55a70ea20f432eca38f57c0504cf34a4c77e933b61549b","plan_sha256":"5314a8635caebc72681073537dd9232a3665394d58bf0b6cf7ada35c3a8e8f53","spec_sha256":"75ac94a3d356fb7698262d619d44a318a020f6173541c0d729ff4212e8f15cb6"},"matrix_path":"prompts/MATRIX-JR04-TRAIN-DEV-AMENDMENT.json","matrix_sha256":"29a864ef7a2f6ef9ef09e72ed0096b8260ce15ee7aadd5ad05de67c00089597c","phase_order":["PRE_SCREEN","SCREEN","ABLACTIONS","FREEZE_RECIPE","REPLICATION","DEV_READOUT","FROZEN_JR_EVAL","EXPORT"],"preparation":{"blocked_candidates":[{"blocked_sha256":"219d1a6fa5ce39d7f93d04dd0711a3d1d950115c9d27ba52484294c0a58b6e02","candidate_design_id":"d63bb78bc6c92e54ea615c901862b79db8058390fe4ea8382cd6d16a700523ba","transcript_sha256":"6252d7ade8f199827a4231b9e5b58dc03d0489186ac9918983ebcd76ab880b07","worker_receipt_sha256":"12ee8e23af630eba07e25d0a1f6ce4cfcaa0b75bebc2a68f21759d3c4d54bfe3"},{"blocked_sha256":"5770dd883974dee7aa3fd8eac771e4db4faa283888742ebb6546cc2fbfd01d8c","candidate_design_id":"69068e58ed63b210146aa075e7bfcc4f0382bfa3f5c6885a74deeef1205fa109","transcript_sha256":"685dc2cbbe552019c7723c3149b07b14b7011d1498f1e36e845810dd4b7cf7eb","worker_receipt_sha256":"bceeb4cb328835dbebcd8cb2b9f058cd728d6af50a477fbb9cb1ea5665a9f049"}],"coordination_sha256":"746c2b8c36bd3b8c84dc6a469bfd729439b106267c5090f50db3f1d6217f7eb3","duration_amendment":{"coordination_sha256":"ba48f851218c904fe2631ac3030c866aa9dc4ab82eabff8786a3a194c1ff4cd9","go_path":"/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209/GO-JR04-DURATION-PREP-AMENDMENT-1.json","go_sha256":"a73b25425ca3bf76d195b681bb19f03be4c0a03c992b3c2fd8a6cb4381a809e8","predecessor_accounting":{"archived_storage_bytes":16384,"carry_forward_retained_scratch_bytes":4096,"cpu_and_wall_caps_rounded_down":true,"cpu_jobs_debit":1,"cpu_usage_us_debit":2087515,"disk_rule":"Garder le plafond \u00e0 68719476736 octets. Pointer les 4096 octets de scratch retenus comme charge du pr\u00e9d\u00e9cesseur dans l\u2019enveloppe. Consigner s\u00e9par\u00e9ment les 16384 octets d\u2019archive et la borne de scratch lib\u00e9r\u00e9e.","pre_screen_replay_included":true,"released_scratch_bound_bytes":268435456,"wall_seconds_debit":0.04434513859450817},"predecessor_design_id":"5a0140dfd42cb88b29a69158eeb9b9f1441c381c85ab5ed349f9ae5b3c1975a9","preflight_attempt_reservation_sha256":"75a34f668623049f7e7454a548e0513284cea83ad866ea799069b7ab771c09be","qualification":{"green":{"pytest":{"errors":0,"failures":0,"skipped":0,"tests":184},"receipt_path":"logs/jepa-gaussian-repair/jr04-duration-prep/amendment-1/GREEN/job.receipt.json","receipt_sha256":"1251e5ce4940623e92c9ca14c130b8bb7e9bebe12ed902b25b73f6625295f2ca","session":"0d5a3a8f-2a49-401f-8753-e75f0b530b6f"},"red":{"pytest":{"errors":0,"failures":12,"skipped":0,"tests":18},"receipt_path":"logs/jepa-gaussian-repair/jr04-duration-prep/amendment-1/RED/job.receipt.json","receipt_sha256":"3fe466d235fd3abec340f0e7708f3be1851a552303bbf29e53adb64bb9d3622e","session":"4b920111-8d30-4164-aa39-aa95e7a62739"}},"reserved_cpu_jobs":9,"scientific_draws":0,"scientific_worker_launches":0},"go_sha256":"496d84a54ef0ad71aafd0de8bccbaf99e6c8aa182e87d1ef4e6dfcba7da0dff2","green_receipt_sha256":"97613168df09ef96370a56f9fb99964850dcb7bbb63ee948f2bf12b818da37e1","red_receipt_sha256":"6418dba21ab7eb7395b5949e1a5ac731bf0ddae2b414775adb367fac7b4be7b9","superseded_artifacts":{"prompts/DESCRIPTOR-JR04-TRAIN-DEV.json":"a98785857a4545f0cbfeea48ac52e6e82db50046ccba6d275728d5b744159a06","prompts/GO-JR04-PROPOSED.json":"f7a302e4d30114f00b5511518204fe4911d2a0dbe62037b8b544ed9186eb695d","prompts/MATRIX-JR04-TRAIN-DEV.json":"554acaebdfba8912e4c0d62ae2dcf8497e25387a8042248aa1436e864a3f94fd"}},"profile_path":"prompts/PROFILE-JR04-TRAIN-DEV.json","profile_sha256":"e83cab516b8a628d9f4a34387cb74f5998846ee85222c9495e59bd3459473094","retry":{"aggregate_cap_rule":"Charge closed cgroup CPU and wall, actual launched jobs, retained storage and scratch reservations. Count one coordinator per attempt. Retry only after drainage, by sealed fit outcome and last complete epoch. At most one retry per phase and two across the campaign. The remaining aggregate cap controls retry width and duration.","allow_resume":true,"blocking_failures":["G0","BLOCKED_INTEGRITY","BUDGET_EXHAUSTED","UNRECONCILED_RESERVATION"],"budgeted_retry_wave_equivalents":2,"exact_pending_rule":"Reserve and launch only fits missing a verified terminal sidecar. A terminal NONFINITE seed is counted once.","integrity_outcome":"BLOCKED_INTEGRITY","max_technical_retries_campaign":2,"max_technical_retries_per_unit":1,"nonfinite_model_outcome":"record failure and stop affected seed without replacement","requires_drained_true":true,"requires_same_sources_config_seed_environment":true,"reseed":false,"resource_outcome":"BUDGET_EXHAUSTED","resume_boundary":"last complete sealed epoch with optimizer, EMA, RNG and batch counter, or sealed phase"},"review_budget":{"auth_route":"CLAUDE_AI_OAUTH_ONLY","effort":"xhigh","fd9":"UNUSED","gateway_sha256":"116cd546b7a79ee5f09415bea44261c335bca359f008ef774a63a100d1baf876","launcher_sha256":"62365c529e66a529e709cec2266bae621524fdd120b54923638a164e9e686dcf","max_units":6,"minimum_oauth_margin_seconds":7200,"mode":"READ_ONLY","model":"claude-opus-5-5","per_unit_wall_seconds":7200,"rate_limit":{"consume_per_mission_retries":false,"max_rate_limit_waits":4,"maximum_wait_minutes":330,"model_reported_usd":0,"on_http_429_after_fourth_wait":"BLOCKED_DELEGATION","upstream_http_status":429,"wait_minutes":[30,60,120,120],"worker":{"claude_calls":false,"codex_polling":false,"fd9":"UNUSED","kill_mode":"control-group","launcher":"systemd-run --user","max_concurrent_waits_per_mission":1,"repository_writes":false,"wake_command":"codex queue --resume","wake_thread":"01a26862-5380-77b1-bcf4-1e4e099f4f5d"}}},"runner":"experiments.jr04_runner","schema":"jepa_gaussian_repair/jr04_train_dev_descriptor/1","scope":{"jr05_roles_authorized":false,"requires_registered_scientific_go":true,"scientifically_executable":true,"synthetic_only":true},"seed_registry_sha256":"af141afcebcf113f7c9e9bffd43c3b895115ee15003d253bde8d89782b4e4bfb","source_manifest_path":"prompts/SOURCE-MANIFEST-JR04-TRAIN-DEV.json","source_manifest_sha256":"b468fcae49a082a93fe1174d516feb6e862fea642f87f66742ae774d75dbc21b","source_seal_path":"prompts/SOURCE-SEAL-JR04-TRAIN-DEV.json","source_seal_sha256":"4ed86c40c1d432f6f155d2f50082e2895f80347639866155ad1176e507545959","state":"READY_FOR_JR04_SIGNATURE","upstream":{"JR03_B_phase_sha256":"0ef5e2b1d2fe0f607d4783d3f9b8ca18f29d19b5a40202e1197a0cc3002eba70","JR03_B_status":"PRETEXT_FEASIBLE","JR03_EXPORT_manifest_sha256":"35aab509fd4afb3760b0b6cbb462086af55e24aad917b583ae0698cbb36ffb84","JR03_GO_sha256":"143b7b25aa6880f8a474333aa288ab9b7cc19dcfa9dbd7227a2dc3fdcf7b185e","JR03_W_C_receipt_sha256":"38e93148e0918554f9771ba80bab04d969e4c85db2e486d6fd9da512ba0eea3d","JR03_W_C_verdict":"PASS","JR03_design_id":"674bb9e1dacc31e5be82799ccd18b215c41677f113e596e245341369e789e255","JR03_receipt_path":"logs/jepa-gaussian-repair/RECEIPT-JR03.md","JR03_receipt_sha256":"1cce8c6f63d650139a090ec7378b2872fecd276277b3c6d60506eca1f4a1858e"}}
~~~

### Matrix · SHA-256 29a864ef7a2f6ef9ef09e72ed0096b8260ce15ee7aadd5ad05de67c00089597c

~~~json
{"G2_G4_calibration":{"G2_fraction_of_descriptive_rank8_bound":0.20427353194102163,"G4_fraction_of_descriptive_rank8_bound":0.10213676597051081,"estimated_exact_input_gain_vs_ID":0.69295998846186,"interpretation":"Feasibility benchmarks for the fixed observable masked-target problem. The rank-eight measure mixes a population bound and the empirical ID denominator. EMA and full-view gates keep their prospective SPEC floors.","observed_rank8_gain_vs_ID":0.4254321259772418,"oracle_full_gain_vs_ID":0.734126669252325,"rank8_bound_scaled_by_empirical_ID_gain":0.4895396826490094,"rank8_linear_population_risk_lower_bound":0.5171477390979551,"strict_equivalence_interval90":[-0.014297362210056175,-0.01183868900249374]},"ablations":{"ordered_refit_options":[{"candidate":"T1_UNIT_PRETEXT_DENOMINATORS","included":false},{"candidate":"T1_FULL_ODD_EVEN_REGULARIZATION_ONLY","included":false},{"candidate":"T1_LR_0_001","included":false},{"candidate":"T1_DECAY_BIASES_AND_NORMALIZATIONS","included":false}],"reason":"Retain the zero-additional-fit selection contrast. JR03 does not identify a causal training factor, and the proposed allocation funds screening and independent replication.","selection_only":{"additional_fits":0,"comparison":"best eligible versus best raw MSE checkpoint on observed VALID history","extend_patience":false,"included":true,"test_role_forbidden":"REP_TEST","trajectories":"same completed T1/G1/G2 screen fits"}},"budget":{"cpu_jobs":47,"cpu_reservation_rule":"Workers times enclosing wall, including the stop grace.","cpu_seconds_total":4857297,"disk_bytes_total":68719476736,"disk_reservation_rule":"Campaign storage and retained scratch plus the next unit reservation. Per-unit reservation covers two checkpoint partitions per worker and the private scratch bound.","gpu_seconds_total":0,"gpus":0,"partition_bytes_max":1073741824,"planned_jobs_by_phase":{"ABLACTIONS":1,"DEV_READOUT":1,"EXPORT":1,"FREEZE_RECIPE":1,"FROZEN_JR_EVAL":1,"PRE_SCREEN":1,"REPLICATION":9,"SCREEN":20},"planned_run_jobs_including_pool_coordinators":37,"pool_waves_planned":5,"ram_bytes_aggregate":68719476736,"ram_bytes_per_unit":8589934592,"scratch_bytes_per_unit":268435456,"systemd_stop_grace_seconds":60,"technical_retries_reserved":2,"wall_seconds_total":623699,"wall_seconds_unit_by_phase":{"ABLACTIONS":900,"DEV_READOUT":14400,"EXPORT":900,"FREEZE_RECIPE":900,"FROZEN_JR_EVAL":900,"PRE_SCREEN":900,"REPLICATION":86400,"SCREEN":86400}},"dev_readout":{"alpha":0.05,"checks":{"center_error_max":0.35,"condition_max":10000,"covariance_operator_error_max":0.35},"comparators":["PCA_COMMON8","RANDOM_RES8","PCA_HIST20"],"comparison_policy":"FULL","dev_rmst_used_for_selection":false,"dimension":8,"dimension_fallback":false,"final_calibration":false,"fit_id":200,"horizon":250,"network_seed":21,"readout_order":["D1","D2_001","D2_010","D0"],"required_common_check":["primary","PCA_COMMON8"],"selection_metric":"independent CHECK admissibility","squared_prior":0.0034068772765664954,"tau":1},"device_and_profile":{"budget_basis":"One logical CPU and one thread per scientific worker. Reserve for all planned waves and two retry-wave equivalents.","checkpoint_batch_days":64,"concurrency_basis":"Maximum measured training steps per wall second within 64 GiB; ties use four workers.","concurrent_ram_cap_bytes":68719476736,"concurrent_scientific_scope":"independent fits","concurrent_scientific_units":8,"device":"cpu","disk_scratch_location":"/var/tmp","gpu_fallback":false,"intra_op_threads":1,"logical_cpus_per_scientific_unit":1,"name":"C00_JR_LOCAL_CPU","profile_key_facts":{"N":239,"profiled_worker_levels":[1,4,8],"steps_per_worker":2},"profile_path":"prompts/PROFILE-JR04-TRAIN-DEV.json","profile_sha256":"e83cab516b8a628d9f4a34387cb74f5998846ee85222c9495e59bd3459473094","single_core_affinity":true,"workers_per_unit":1},"epoch_selection":{"L0":"legacy raw objective as an instrumented bridge","T1_G1_G2":"On REP_VALID first require G0 through G3, then maximize gain versus ID.","patience_origin":"first eligible checkpoint","terminal_without_eligible":"NO_ELIGIBLE_CHECKPOINT","tie_rule":"earliest epoch","tie_tolerance":1e-12},"gates":{"G0":{"checks":["finite numbers","data and state hashes","masked-input invariance","parity and FP32 versus FP64","target detached","nonzero bottleneck pretext gradient on a nondegenerate fixture","no role leakage"],"status_on_integrity_failure":"BLOCKED_INTEGRITY"},"G1":{"fraction_over_ratio_min":0.5,"mean_variance_ratio_min":0.1,"median_group_sd_strict_min":1e-06,"median_variance_ratio_min":0.1,"ratio_strict_threshold":0.1},"G2":{"denominator_floor":1e-12,"gain_id_min":0.1,"positive_gain_controls":["constant","latent_zero"],"positive_paired_lower95_controls":["id","shuffle"],"rep_test_interval":{"lower_quantile":0.05,"method":"paired_bootstrap_by_day","quantile_method":"inverted_cdf","replicates":10000},"valid_interval":{"ddof":1,"design_effect":1,"design_effect_basis":"i.i.d. synthetic days conditional on fixed training and mask assignments","method":"normal_paired_by_day","n_min":32,"quantile":1.6448536269514722}},"G3":{"apply_before_readout":true,"mask_gates_required":8,"pr_min":4,"rank":8,"rankme_min":6,"standardized_condition_max":10000},"G4":{"admissible_directions_min":12,"bootstrap_replicates":10000,"directions_per_family":16,"full_gain_constant_min":0.05,"independent_test_directions":true,"masked_gain_id_min":0.05,"median_information_ratio_min":0.5,"paired_lower95_strict_min":0,"required_families":["F0_ISOTROPIC_RESIDUAL","F2_STRUCTURED_RESIDUAL","F_HEAD_RESIDUAL"]},"G5":{"independent_readout_check_required":true,"replication_admissible_min":9,"replication_total":9,"screen_admissible_min":4,"screen_total":5}},"parent_B_status":"PRETEXT_FEASIBLE","parent_design_id":"674bb9e1dacc31e5be82799ccd18b215c41677f113e596e245341369e789e255","parent_export_manifest_sha256":"35aab509fd4afb3760b0b6cbb462086af55e24aad917b583ae0698cbb36ffb84","phase_order":["PRE_SCREEN","SCREEN","ABLACTIONS","FREEZE_RECIPE","REPLICATION","DEV_READOUT","FROZEN_JR_EVAL","EXPORT"],"population":{"law":"iid Gaussian synthetic SPEC section 1","n":239},"recipe_selection":{"eligible_candidates":["T1","G1","G2"],"failed_seed_rank_value":"negative infinity in ranking only","failure_disposition":"NO_HEALTHY_MODEL","fit_id":100,"freeze_before":"REPLICATION and every REP_TEST/PROBE_TEST/READOUT_CHECK","metric":"median masked-probe ID gain on DEV_MODEL over five screen seeds","minimum_admissible_seeds":4,"tie_break":["lower median CPU cost","G1","G2","T1"],"tie_tolerance":1e-12,"total_seeds":5},"recipes":{"G1":{"candidate_primary":true,"loss":"TRAIN-anchored global squared error, one weight per day","prediction":"z_V + A z_V + B mask; zero-init A and B","projection":"bias-free linear 239 to 8, disjoint zero-filled visible and masked observations","regularization_views":["masked_bottleneck","full_odd","masked_view_online_global"],"target":"detached masked-view EMA global d=8"},"G2":{"candidate_primary":true,"loss":"TRAIN-anchored global squared error, one weight per day","prediction":"z_V + A z_V + B mask; zero-init A and B","projection":"239 to 64 to 64 to 8 with GELU between affine layers","regularization_views":["masked_bottleneck","full_odd","masked_view_online_global"],"target":"detached masked-view EMA global d=8"},"L0":{"candidate_primary":false,"covariance_denominator":"d*(d-1)","decay_group":"all online parameters","epoch_selection":"minimum raw VALID token MSE, earliest tie","loss":"raw token MSE","lr":0.001,"model":{"d":8,"d_model":64,"ffn":256,"heads":4,"layers":3,"pred_hidden":128},"patience_origin":"legacy raw validation","projection":"historical context and head","regularization_views":["odd_plus_even_full"],"target":"legacy full-view EMA token","var_epsilon":0.0001},"T1":{"candidate_primary":true,"loss":"TRAIN-anchored token squared error averaged within day, then across days","model":{"d":8,"d_model":64,"ffn":256,"heads":4,"layers":3,"pred_hidden":128},"prediction":"ID4 per-asset predictor to 64 target coordinates","projection":"visible context mean pooling then d=8","regularization_views":["masked_bottleneck","full_odd","target_view_online_tokens"],"target":"detached EMA token, OVERLAPPING_VIEW, hidden positions only"}},"retry":{"aggregate_cap_rule":"Charge closed cgroup CPU and wall, actual launched jobs, retained storage and scratch reservations. Count one coordinator per attempt. Retry only after drainage, by sealed fit outcome and last complete epoch. At most one retry per phase and two across the campaign. The remaining aggregate cap controls retry width and duration.","allow_resume":true,"blocking_failures":["G0","BLOCKED_INTEGRITY","BUDGET_EXHAUSTED","UNRECONCILED_RESERVATION"],"budgeted_retry_wave_equivalents":2,"exact_pending_rule":"Reserve and launch only fits missing a verified terminal sidecar. A terminal NONFINITE seed is counted once.","integrity_outcome":"BLOCKED_INTEGRITY","max_technical_retries_campaign":2,"max_technical_retries_per_unit":1,"nonfinite_model_outcome":"record failure and stop affected seed without replacement","requires_drained_true":true,"requires_same_sources_config_seed_environment":true,"reseed":false,"resource_outcome":"BUDGET_EXHAUSTED","resume_boundary":"last complete sealed epoch with optimizer, EMA, RNG and batch counter, or sealed phase"},"review_budget":{"auth_route":"CLAUDE_AI_OAUTH_ONLY","effort":"xhigh","fd9":"UNUSED","gateway_sha256":"116cd546b7a79ee5f09415bea44261c335bca359f008ef774a63a100d1baf876","launcher_sha256":"62365c529e66a529e709cec2266bae621524fdd120b54923638a164e9e686dcf","max_units":6,"minimum_oauth_margin_seconds":7200,"mode":"READ_ONLY","model":"claude-opus-5-5","per_unit_wall_seconds":7200,"rate_limit":{"consume_per_mission_retries":false,"max_rate_limit_waits":4,"maximum_wait_minutes":330,"model_reported_usd":0,"on_http_429_after_fourth_wait":"BLOCKED_DELEGATION","upstream_http_status":429,"wait_minutes":[30,60,120,120],"worker":{"claude_calls":false,"codex_polling":false,"fd9":"UNUSED","kill_mode":"control-group","launcher":"systemd-run --user","max_concurrent_waits_per_mission":1,"repository_writes":false,"wake_command":"codex queue --resume","wake_thread":"01a26862-5380-77b1-bcf4-1e4e099f4f5d"}}},"schema":"jepa_gaussian_repair/jr04_train_dev_matrix/1","scientific_stop_exports":{"ABLACTIONS":"NO_HEALTHY_MODEL","DEV_READOUT":"NUMERIC_READOUT_UNSAFE","FREEZE_RECIPE":"NO_HEALTHY_MODEL","REPLICATION":"HEALTH_REPLICATION_FAILED","SCREEN":"NO_ELIGIBLE_CHECKPOINT"},"scope":{"jr05_roles_authorized":false,"requires_registered_scientific_go":true,"scientifically_executable":true,"synthetic_only":true},"seeds":{"DEV_READOUT":{"DEV_ALT_allocation":"50 paths per family","fits":[200],"horizon":250,"network_seeds":[21],"roles":{"DEV_ALT":50,"DEV_CAL":399,"DEV_NULL":200},"tau":1},"REPLICATION":{"fits":[200,201,202],"network_seeds":[21,22,23],"roles":{"PROBE_FIT":1000,"PROBE_TEST":1000,"READOUT_CHECK":1000,"READOUT_FIT":1000,"REP_TEST":1000,"REP_TRAIN":1000,"REP_VALID":500}},"SCREEN":{"fits":[100],"network_seeds":[11,12,13,14,15],"roles":{"DEV_MODEL":1000,"PROBE_FIT":1000,"REP_TRAIN":1000,"REP_VALID":500}},"absent_family":"NONE","canonical_key_encoding":"Compact ASCII JSON without terminal LF, SHA-256, eight uint32 little-endian words","canonical_key_fields":["tag","root","stage","role","fit","network","family","ordinal","purpose"],"families":["F0_ISOTROPIC_RESIDUAL","F1_TAIL_RESIDUAL","F2_STRUCTURED_RESIDUAL","F_HEAD_RESIDUAL"],"init_architecture_suffix":{"G1":"G1","G2":"G2","L0":"L0_T1","T1":"L0_T1"},"mask_bank_role":"REP_TRAIN","namespace_word":1246900273,"non_init_purposes":["rows","shift","mask_train","mask_eval","mask_bank","batches","random_axes","shuffle","probe_bootstrap","health_bootstrap"],"primary":{"fit_id":200,"network_seed":21},"roles_rule":"Rows use network 0. For a day block ordinal is 0; for DEV trajectories ordinal is path_id. Direction-only shifts use 0 through 15 in distinct role/family coordinates.","root":2026121003,"seed_sequence_entropy":["namespace_word","root","eight_digest_words"],"shared_network":0,"sharing_rule":"Data and the reference mask bank are common within a fit. Batch and mask streams use fit and network seed without recipe. L0 retains its legacy usage. Replication and model-selection roles remain disjoint.","tag":"jepa-gaussian-repair/1"},"status":"FROZEN_PROPOSED","training":{"T1_G1_G2":{"AMP":false,"TF32":false,"adamw_betas":[0.9,0.999],"adamw_eps":1e-08,"adamw_lr":0.0003,"anchor_days":512,"anchor_floor_median_fraction":0.05,"anchor_floor_min":1e-06,"clipping":false,"covariance_weight":0.04,"decay":0.01,"decay_excluded":["bias","normalization"],"geometry_precision":"FP64","init_bounds":[-0.04,0.04],"init_other_rules":"Zero biases and residual prediction terms; unit LayerNorm scales","init_std":0.02,"precision":"FP32","variance_epsilon":0.0001,"variance_weight":1.0},"batch_days":64,"batch_schedule":"SPEC section 4. Balanced groups and deterministic per-epoch permutation for T1/G1/G2.","ema":{"cosine_steps":3200,"m0":0.996,"m1":0.9995},"epochs_max":200,"gradient_audit":{"diagnostics":["norm","cosine","term_ratio"],"frequency":"first deterministic TRAIN bank batch of each epoch without consuming batch RNG","penalty_direct_predictor_gradient":false,"separate_terms":["pretext","variance","covariance"],"target_gradient":false},"lambda_f":0.001,"mask_bank_share":0.4,"mask_bank_size":8,"mask_share_range":[0.3,0.5],"patience":10,"steps_max_per_1000_days":3200}}
~~~

### PRE_SCREEN manifest · SHA-256 f1ce1a62fa7b8d153c13c260d438014763b5623724cd8b5ce24fc39967731d2c

~~~json
{"counts":{},"design_id":"66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc","files":[{"path":"report.json","schema":"jr04/report.json","sha256":"22a11628fcf05ef49e8ea5204f4b77b71115a0eb4d529ca56e785dd14bb53cf8","size":191}],"phase":"PRE_SCREEN","realization_id":"6fbdebd6890a221a794e7a9e1be21c4a4cf70ed7a4de82ef27aa7ac088f6530a","role":null,"seed_registry_sha256":"af141afcebcf113f7c9e9bffd43c3b895115ee15003d253bde8d89782b4e4bfb","shard":null,"status":"PASS","upstream":{"parent_sha256":null}}
~~~

### SCREEN manifest · SHA-256 2b2d439ca8425b7638903c00ee9ef4dc3917bd182254761e22f19b2443c88a5e

~~~json
{"counts":{},"design_id":"66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc","files":[{"path":"report.json","schema":"jr04/report.json","sha256":"d3dd69e50ec3a4c7b744f30e4e00ebae34a8bac473df470b77cfd27c0b84507f","size":15538598}],"phase":"SCREEN","realization_id":"7c26cf2c0763d4ff62a927ecb8d42cf497f3cb49f3e83c85928aa88f607869f7","role":null,"seed_registry_sha256":"af141afcebcf113f7c9e9bffd43c3b895115ee15003d253bde8d89782b4e4bfb","shard":null,"status":"NO_ELIGIBLE_CHECKPOINT","upstream":{"parent_sha256":"f1ce1a62fa7b8d153c13c260d438014763b5623724cd8b5ce24fc39967731d2c"}}
~~~

### EXPORT manifest · SHA-256 d7c486754654f373cd7d1975260cae1f2942710d8c3bda6363202d2e0a7a1869

~~~json
{"counts":{"omitted_sections":{},"omitted_tables":{"probe_metrics.csv":"NO_ELIGIBLE_CHECKPOINT","readout_comparisons.csv":"NO_ELIGIBLE_CHECKPOINT","shift_sensitivity.csv":"NO_ELIGIBLE_CHECKPOINT"},"skipped_phases":["ABLACTIONS","FREEZE_RECIPE","REPLICATION","DEV_READOUT","FROZEN_JR_EVAL"]},"design_id":"66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc","files":[{"path":"candidate_selection.csv","schema":"jr04/candidate_selection.csv","sha256":"dba7ab40a92ce1d307c374478df96e490cefac4ebb87922e02297496a57731b9","size":3428},{"path":"gradient_diagnostics.csv","schema":"jr04/gradient_diagnostics.csv","sha256":"16d38f18c3c895272bd0fd5b5a5980e6a19b8f9295f84a236ea9cb60c3b5083b","size":38234752},{"path":"health_gates.csv","schema":"jr04/health_gates.csv","sha256":"02872b83c32586c877ed26fa53832f7d56cb88ff875378dfc6ab813b898c7b7a","size":1716771},{"path":"issues.csv","schema":"jr04/issues.csv","sha256":"12a614365dd9fb11b5647f90ab09e03c4fda663940b267fa878f920fcb4380fd","size":3502},{"path":"report.json","schema":"jr04/report.json","sha256":"e4840c313901facfde623c520f137c9c50ea0219a2e95ef3fb0757f72c0039a0","size":351},{"path":"representation_diagnostics.csv","schema":"jr04/representation_diagnostics.csv","sha256":"92294c3960ba06474bafd1331f53f7324bc4db0767594e972def15f7aa762c02","size":334505},{"path":"target_diagnostics.csv","schema":"jr04/target_diagnostics.csv","sha256":"d01f469114f8bd8fa003c32ad4465cc89e1272eddf84fb8d7591edebe974c931","size":20842651},{"path":"training_metrics.csv","schema":"jr04/training_metrics.csv","sha256":"5f0d45e29785e8c0485162a3ad0b82525e99e1115241ef74310da076aa3d27a2","size":1873831}],"phase":"EXPORT","realization_id":"1fa3b57658f2cbfcc4a97e21c9f3859c2d65640aa02e531a0dfd757959669a55","role":null,"seed_registry_sha256":"af141afcebcf113f7c9e9bffd43c3b895115ee15003d253bde8d89782b4e4bfb","shard":null,"status":"NO_ELIGIBLE_CHECKPOINT","upstream":{"parent_sha256":"2b2d439ca8425b7638903c00ee9ef4dc3917bd182254761e22f19b2443c88a5e","phase_sha256":{"PRE_SCREEN":"f1ce1a62fa7b8d153c13c260d438014763b5623724cd8b5ce24fc39967731d2c","SCREEN":"2b2d439ca8425b7638903c00ee9ef4dc3917bd182254761e22f19b2443c88a5e"}}}
~~~

### EXPORT report

~~~json
{"fits":20,"omitted_sections":{},"omitted_tables":{"probe_metrics.csv":"NO_ELIGIBLE_CHECKPOINT","readout_comparisons.csv":"NO_ELIGIBLE_CHECKPOINT","shift_sensitivity.csv":"NO_ELIGIBLE_CHECKPOINT"},"skipped_phases":["ABLACTIONS","FREEZE_RECIPE","REPLICATION","DEV_READOUT","FROZEN_JR_EVAL"],"status":"NO_ELIGIBLE_CHECKPOINT","terminal_phase":"SCREEN"}
~~~

### SCREEN receipt, exit 0 · SHA-256 cf55628e0cf36c028fd7cc71fac3cb05e71ac16371bb8f323550ae0d171922aa

~~~json
{"cgroup":"/sys/fs/cgroup/user.slice/user-1004.slice/user@1004.service/app.slice/jepa-jr04-019e9324-c1ee-4e20-92f5-2e087ec326f6.service","cpu_jobs":13,"cpu_usage_us":76478158924,"drained":true,"exit":0,"failure":null,"fd9":"HELD_DURING_RUN","ledger":"CLOSED","memory_limit_bytes":68719476736,"memory_peak_bytes":10579750912,"phase":"SCREEN","phase_sha256":"2b2d439ca8425b7638903c00ee9ef4dc3917bd182254761e22f19b2443c88a5e","reservation_sha256":"6718a6d50482dd90d014565639f17a8af53fc710a5d81b5cdec81ce271ff94e6","scratch":{"method":"reserved private directory; no writes below scientific scratch","path":"/var/tmp/jepa-jr04-019e9324-c1ee-4e20-92f5-2e087ec326f6","peak_bound_bytes":268435456,"retained_bytes":4096},"session":"019e9324-c1ee-4e20-92f5-2e087ec326f6","storage_bytes":68886528,"wall_seconds":38113.94208695367}
~~~

### PRE_SCREEN receipt, exit 0 · SHA-256 7ad397a047f1db2bc9dec45671c7f92b8a4783cd06290c43c3454915f838013f

~~~json
{"cgroup":"/sys/fs/cgroup/user.slice/user-1004.slice/user@1004.service/app.slice/jepa-jr04-42db5622-bc20-4f58-a238-2522fbd2f9a1.service","cpu_jobs":1,"cpu_usage_us":2102318,"drained":true,"exit":0,"failure":null,"fd9":"HELD_DURING_RUN","ledger":"CLOSED","memory_limit_bytes":8589934592,"memory_peak_bytes":243896320,"phase":"PRE_SCREEN","phase_sha256":"f1ce1a62fa7b8d153c13c260d438014763b5623724cd8b5ce24fc39967731d2c","reservation_sha256":"de8766be832d3e1012e9a9e755464391464a13888dfb79f2cbe460686e8d7273","scratch":{"method":"reserved private directory; no writes below scientific scratch","path":"/var/tmp/jepa-jr04-42db5622-bc20-4f58-a238-2522fbd2f9a1","peak_bound_bytes":268435456,"retained_bytes":4096},"session":"42db5622-bc20-4f58-a238-2522fbd2f9a1","storage_bytes":16384,"wall_seconds":0.044741472229361534}
~~~

### EXPORT receipt, exit 0 · SHA-256 b5adc31b62e116fe49e856f3810bd262d8c5be8179968e90e3688fd6c494ea82

~~~json
{"cgroup":"/sys/fs/cgroup/user.slice/user-1004.slice/user@1004.service/app.slice/jepa-jr04-4b7436f0-c59c-4027-b34c-43c5516d6624.service","cpu_jobs":1,"cpu_usage_us":10504894,"drained":true,"exit":0,"failure":null,"fd9":"HELD_DURING_RUN","ledger":"CLOSED","memory_limit_bytes":8589934592,"memory_peak_bytes":1098092544,"phase":"EXPORT","phase_sha256":"d7c486754654f373cd7d1975260cae1f2942710d8c3bda6363202d2e0a7a1869","reservation_sha256":"83885d58e839d97817c006eddf2c701ae9b6ebdf67a8611fc2ccda81b880242d","scratch":{"method":"reserved private directory; no writes below scientific scratch","path":"/var/tmp/jepa-jr04-4b7436f0-c59c-4027-b34c-43c5516d6624","peak_bound_bytes":268435456,"retained_bytes":4096},"session":"4b7436f0-c59c-4027-b34c-43c5516d6624","storage_bytes":63037440,"wall_seconds":8.515823064371943}
~~~

### SCREEN receipt, exit 75 · SHA-256 57f3d059535bb7a4f9fbfa6312b7d5297a2e2625e63f8ebca80e4ea0f86aa0f1

~~~json
{"cgroup":"/sys/fs/cgroup/user.slice/user-1004.slice/user@1004.service/app.slice/jepa-jr04-957ae906-4ce9-41e2-b439-bbedcafc1ca9.service","cpu_jobs":17,"cpu_usage_us":124114843071,"drained":true,"exit":75,"failure":"interrupted by signal 15","fd9":"HELD_DURING_RUN","ledger":"CLOSED","memory_limit_bytes":68719476736,"memory_peak_bytes":19058384896,"phase":"SCREEN","phase_sha256":null,"reservation_sha256":"a7512b3fea60ede9409eed55bc04318cd94cc9cc538800730d5003efe3a715fe","scratch":{"method":"reserved private directory; no writes below scientific scratch","path":"/var/tmp/jepa-jr04-957ae906-4ce9-41e2-b439-bbedcafc1ca9","peak_bound_bytes":268435456,"retained_bytes":4096},"session":"957ae906-4ce9-41e2-b439-bbedcafc1ca9","storage_bytes":50470912,"wall_seconds":37734.6278907489}
~~~

## Exported issues

~~~csv
design_id,phase_id,fit_id,network_seed,recipe,role,checkpoint_id,readout_id,calibration_id,stage,unit,code,severity,detail
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,100,11,G1,NaN,NaN,NaN,NaN,SCREEN,fit,NO_ELIGIBLE_CHECKPOINT,SEED_FAILURE,NO_ELIGIBLE_CHECKPOINT
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,100,11,G2,NaN,NaN,NaN,NaN,SCREEN,fit,NO_ELIGIBLE_CHECKPOINT,SEED_FAILURE,NO_ELIGIBLE_CHECKPOINT
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,100,11,T1,NaN,NaN,NaN,NaN,SCREEN,fit,NO_ELIGIBLE_CHECKPOINT,SEED_FAILURE,NO_ELIGIBLE_CHECKPOINT
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,100,12,G1,NaN,NaN,NaN,NaN,SCREEN,fit,NO_ELIGIBLE_CHECKPOINT,SEED_FAILURE,NO_ELIGIBLE_CHECKPOINT
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,100,12,G2,NaN,NaN,NaN,NaN,SCREEN,fit,NO_ELIGIBLE_CHECKPOINT,SEED_FAILURE,NO_ELIGIBLE_CHECKPOINT
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,100,12,T1,NaN,NaN,NaN,NaN,SCREEN,fit,NO_ELIGIBLE_CHECKPOINT,SEED_FAILURE,NO_ELIGIBLE_CHECKPOINT
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,100,13,G1,NaN,NaN,NaN,NaN,SCREEN,fit,NO_ELIGIBLE_CHECKPOINT,SEED_FAILURE,NO_ELIGIBLE_CHECKPOINT
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,100,13,G2,NaN,NaN,NaN,NaN,SCREEN,fit,NO_ELIGIBLE_CHECKPOINT,SEED_FAILURE,NO_ELIGIBLE_CHECKPOINT
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,100,13,T1,NaN,NaN,NaN,NaN,SCREEN,fit,NO_ELIGIBLE_CHECKPOINT,SEED_FAILURE,NO_ELIGIBLE_CHECKPOINT
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,100,14,G1,NaN,NaN,NaN,NaN,SCREEN,fit,NO_ELIGIBLE_CHECKPOINT,SEED_FAILURE,NO_ELIGIBLE_CHECKPOINT
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,100,14,G2,NaN,NaN,NaN,NaN,SCREEN,fit,NO_ELIGIBLE_CHECKPOINT,SEED_FAILURE,NO_ELIGIBLE_CHECKPOINT
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,100,14,T1,NaN,NaN,NaN,NaN,SCREEN,fit,NO_ELIGIBLE_CHECKPOINT,SEED_FAILURE,NO_ELIGIBLE_CHECKPOINT
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,100,15,G1,NaN,NaN,NaN,NaN,SCREEN,fit,NO_ELIGIBLE_CHECKPOINT,SEED_FAILURE,NO_ELIGIBLE_CHECKPOINT
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,100,15,G2,NaN,NaN,NaN,NaN,SCREEN,fit,NO_ELIGIBLE_CHECKPOINT,SEED_FAILURE,NO_ELIGIBLE_CHECKPOINT
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,100,15,T1,NaN,NaN,NaN,NaN,SCREEN,fit,NO_ELIGIBLE_CHECKPOINT,SEED_FAILURE,NO_ELIGIBLE_CHECKPOINT
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,NaN,NaN,NaN,NaN,NaN,NaN,NaN,SCREEN,campaign,NO_ELIGIBLE_CHECKPOINT,SCIENTIFIC_STOP,Export limited to evidence from sealed phases
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,NaN,NaN,NaN,NaN,NaN,NaN,NaN,SCREEN,probe_metrics.csv,NO_ELIGIBLE_CHECKPOINT,OMITTED_TABLE,No measurements in the verified prefix for this table
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,NaN,NaN,NaN,NaN,NaN,NaN,NaN,SCREEN,readout_comparisons.csv,NO_ELIGIBLE_CHECKPOINT,OMITTED_TABLE,No measurements in the verified prefix for this table
66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc,SCREEN,NaN,NaN,NaN,NaN,NaN,NaN,NaN,SCREEN,shift_sensitivity.csv,NO_ELIGIBLE_CHECKPOINT,OMITTED_TABLE,No measurements in the verified prefix for this table
~~~

## Per-epoch gate extract

All 12350 exported gate verdicts reconcile to this SCREEN history. Score is the gate diagnostic and is distinct from terminal selection.

~~~csv
recipe,seed,epoch,G0,G1,G2,G3,admissible,diagnostic_score
L0,11,1,PASS,-,-,-,-,-
L0,11,2,PASS,-,-,-,-,-
L0,11,3,PASS,-,-,-,-,-
L0,11,4,PASS,-,-,-,-,-
L0,11,5,PASS,-,-,-,-,-
L0,11,6,PASS,-,-,-,-,-
L0,11,7,PASS,-,-,-,-,-
L0,11,8,PASS,-,-,-,-,-
L0,11,9,PASS,-,-,-,-,-
L0,11,10,PASS,-,-,-,-,-
L0,11,11,PASS,-,-,-,-,-
L0,11,12,PASS,-,-,-,-,-
L0,11,13,PASS,-,-,-,-,-
L0,11,14,PASS,-,-,-,-,-
L0,11,15,PASS,-,-,-,-,-
L0,11,16,PASS,-,-,-,-,-
L0,11,17,PASS,-,-,-,-,-
L0,11,18,PASS,-,-,-,-,-
L0,11,19,PASS,-,-,-,-,-
L0,11,20,PASS,-,-,-,-,-
L0,11,21,PASS,-,-,-,-,-
L0,11,22,PASS,-,-,-,-,-
L0,11,23,PASS,-,-,-,-,-
L0,11,24,PASS,-,-,-,-,-
L0,11,25,PASS,-,-,-,-,-
L0,11,26,PASS,-,-,-,-,-
L0,11,27,PASS,-,-,-,-,-
L0,11,28,PASS,-,-,-,-,-
L0,11,29,PASS,-,-,-,-,-
L0,11,30,PASS,-,-,-,-,-
L0,11,31,PASS,-,-,-,-,-
L0,11,32,PASS,-,-,-,-,-
L0,11,33,PASS,-,-,-,-,-
L0,11,34,PASS,-,-,-,-,-
L0,11,35,PASS,-,-,-,-,-
L0,11,36,PASS,-,-,-,-,-
L0,11,37,PASS,-,-,-,-,-
L0,11,38,PASS,-,-,-,-,-
L0,11,39,PASS,-,-,-,-,-
L0,11,40,PASS,-,-,-,-,-
L0,11,41,PASS,-,-,-,-,-
L0,11,42,PASS,-,-,-,-,-
L0,11,43,PASS,-,-,-,-,-
L0,11,44,PASS,-,-,-,-,-
L0,11,45,PASS,-,-,-,-,-
L0,11,46,PASS,-,-,-,-,-
L0,11,47,PASS,-,-,-,-,-
L0,11,48,PASS,-,-,-,-,-
L0,11,49,PASS,-,-,-,-,-
L0,12,1,PASS,-,-,-,-,-
L0,12,2,PASS,-,-,-,-,-
L0,12,3,PASS,-,-,-,-,-
L0,12,4,PASS,-,-,-,-,-
L0,12,5,PASS,-,-,-,-,-
L0,12,6,PASS,-,-,-,-,-
L0,12,7,PASS,-,-,-,-,-
L0,12,8,PASS,-,-,-,-,-
L0,12,9,PASS,-,-,-,-,-
L0,12,10,PASS,-,-,-,-,-
L0,12,11,PASS,-,-,-,-,-
L0,12,12,PASS,-,-,-,-,-
L0,12,13,PASS,-,-,-,-,-
L0,12,14,PASS,-,-,-,-,-
L0,12,15,PASS,-,-,-,-,-
L0,12,16,PASS,-,-,-,-,-
L0,12,17,PASS,-,-,-,-,-
L0,12,18,PASS,-,-,-,-,-
L0,12,19,PASS,-,-,-,-,-
L0,12,20,PASS,-,-,-,-,-
L0,12,21,PASS,-,-,-,-,-
L0,12,22,PASS,-,-,-,-,-
L0,12,23,PASS,-,-,-,-,-
L0,12,24,PASS,-,-,-,-,-
L0,12,25,PASS,-,-,-,-,-
L0,12,26,PASS,-,-,-,-,-
L0,12,27,PASS,-,-,-,-,-
L0,12,28,PASS,-,-,-,-,-
L0,12,29,PASS,-,-,-,-,-
L0,12,30,PASS,-,-,-,-,-
L0,12,31,PASS,-,-,-,-,-
L0,12,32,PASS,-,-,-,-,-
L0,12,33,PASS,-,-,-,-,-
L0,12,34,PASS,-,-,-,-,-
L0,12,35,PASS,-,-,-,-,-
L0,12,36,PASS,-,-,-,-,-
L0,12,37,PASS,-,-,-,-,-
L0,12,38,PASS,-,-,-,-,-
L0,12,39,PASS,-,-,-,-,-
L0,12,40,PASS,-,-,-,-,-
L0,12,41,PASS,-,-,-,-,-
L0,12,42,PASS,-,-,-,-,-
L0,12,43,PASS,-,-,-,-,-
L0,12,44,PASS,-,-,-,-,-
L0,12,45,PASS,-,-,-,-,-
L0,12,46,PASS,-,-,-,-,-
L0,12,47,PASS,-,-,-,-,-
L0,12,48,PASS,-,-,-,-,-
L0,12,49,PASS,-,-,-,-,-
L0,12,50,PASS,-,-,-,-,-
L0,12,51,PASS,-,-,-,-,-
L0,12,52,PASS,-,-,-,-,-
L0,12,53,PASS,-,-,-,-,-
L0,12,54,PASS,-,-,-,-,-
L0,12,55,PASS,-,-,-,-,-
L0,12,56,PASS,-,-,-,-,-
L0,12,57,PASS,-,-,-,-,-
L0,12,58,PASS,-,-,-,-,-
L0,12,59,PASS,-,-,-,-,-
L0,12,60,PASS,-,-,-,-,-
L0,12,61,PASS,-,-,-,-,-
L0,12,62,PASS,-,-,-,-,-
L0,12,63,PASS,-,-,-,-,-
L0,12,64,PASS,-,-,-,-,-
L0,12,65,PASS,-,-,-,-,-
L0,12,66,PASS,-,-,-,-,-
L0,12,67,PASS,-,-,-,-,-
L0,12,68,PASS,-,-,-,-,-
L0,12,69,PASS,-,-,-,-,-
L0,12,70,PASS,-,-,-,-,-
L0,12,71,PASS,-,-,-,-,-
L0,12,72,PASS,-,-,-,-,-
L0,12,73,PASS,-,-,-,-,-
L0,12,74,PASS,-,-,-,-,-
L0,12,75,PASS,-,-,-,-,-
L0,12,76,PASS,-,-,-,-,-
L0,12,77,PASS,-,-,-,-,-
L0,12,78,PASS,-,-,-,-,-
L0,12,79,PASS,-,-,-,-,-
L0,12,80,PASS,-,-,-,-,-
L0,12,81,PASS,-,-,-,-,-
L0,12,82,PASS,-,-,-,-,-
L0,12,83,PASS,-,-,-,-,-
L0,12,84,PASS,-,-,-,-,-
L0,12,85,PASS,-,-,-,-,-
L0,12,86,PASS,-,-,-,-,-
L0,12,87,PASS,-,-,-,-,-
L0,12,88,PASS,-,-,-,-,-
L0,12,89,PASS,-,-,-,-,-
L0,12,90,PASS,-,-,-,-,-
L0,12,91,PASS,-,-,-,-,-
L0,12,92,PASS,-,-,-,-,-
L0,12,93,PASS,-,-,-,-,-
L0,12,94,PASS,-,-,-,-,-
L0,12,95,PASS,-,-,-,-,-
L0,12,96,PASS,-,-,-,-,-
L0,12,97,PASS,-,-,-,-,-
L0,12,98,PASS,-,-,-,-,-
L0,12,99,PASS,-,-,-,-,-
L0,12,100,PASS,-,-,-,-,-
L0,12,101,PASS,-,-,-,-,-
L0,12,102,PASS,-,-,-,-,-
L0,12,103,PASS,-,-,-,-,-
L0,12,104,PASS,-,-,-,-,-
L0,12,105,PASS,-,-,-,-,-
L0,12,106,PASS,-,-,-,-,-
L0,12,107,PASS,-,-,-,-,-
L0,12,108,PASS,-,-,-,-,-
L0,12,109,PASS,-,-,-,-,-
L0,12,110,PASS,-,-,-,-,-
L0,12,111,PASS,-,-,-,-,-
L0,13,1,PASS,-,-,-,-,-
L0,13,2,PASS,-,-,-,-,-
L0,13,3,PASS,-,-,-,-,-
L0,13,4,PASS,-,-,-,-,-
L0,13,5,PASS,-,-,-,-,-
L0,13,6,PASS,-,-,-,-,-
L0,13,7,PASS,-,-,-,-,-
L0,13,8,PASS,-,-,-,-,-
L0,13,9,PASS,-,-,-,-,-
L0,13,10,PASS,-,-,-,-,-
L0,13,11,PASS,-,-,-,-,-
L0,13,12,PASS,-,-,-,-,-
L0,13,13,PASS,-,-,-,-,-
L0,13,14,PASS,-,-,-,-,-
L0,13,15,PASS,-,-,-,-,-
L0,13,16,PASS,-,-,-,-,-
L0,13,17,PASS,-,-,-,-,-
L0,13,18,PASS,-,-,-,-,-
L0,13,19,PASS,-,-,-,-,-
L0,13,20,PASS,-,-,-,-,-
L0,13,21,PASS,-,-,-,-,-
L0,13,22,PASS,-,-,-,-,-
L0,13,23,PASS,-,-,-,-,-
L0,13,24,PASS,-,-,-,-,-
L0,13,25,PASS,-,-,-,-,-
L0,13,26,PASS,-,-,-,-,-
L0,13,27,PASS,-,-,-,-,-
L0,13,28,PASS,-,-,-,-,-
L0,13,29,PASS,-,-,-,-,-
L0,13,30,PASS,-,-,-,-,-
L0,13,31,PASS,-,-,-,-,-
L0,13,32,PASS,-,-,-,-,-
L0,14,1,PASS,-,-,-,-,-
L0,14,2,PASS,-,-,-,-,-
L0,14,3,PASS,-,-,-,-,-
L0,14,4,PASS,-,-,-,-,-
L0,14,5,PASS,-,-,-,-,-
L0,14,6,PASS,-,-,-,-,-
L0,14,7,PASS,-,-,-,-,-
L0,14,8,PASS,-,-,-,-,-
L0,14,9,PASS,-,-,-,-,-
L0,14,10,PASS,-,-,-,-,-
L0,14,11,PASS,-,-,-,-,-
L0,14,12,PASS,-,-,-,-,-
L0,14,13,PASS,-,-,-,-,-
L0,14,14,PASS,-,-,-,-,-
L0,14,15,PASS,-,-,-,-,-
L0,14,16,PASS,-,-,-,-,-
L0,14,17,PASS,-,-,-,-,-
L0,14,18,PASS,-,-,-,-,-
L0,14,19,PASS,-,-,-,-,-
L0,14,20,PASS,-,-,-,-,-
L0,14,21,PASS,-,-,-,-,-
L0,14,22,PASS,-,-,-,-,-
L0,14,23,PASS,-,-,-,-,-
L0,14,24,PASS,-,-,-,-,-
L0,14,25,PASS,-,-,-,-,-
L0,14,26,PASS,-,-,-,-,-
L0,14,27,PASS,-,-,-,-,-
L0,14,28,PASS,-,-,-,-,-
L0,14,29,PASS,-,-,-,-,-
L0,14,30,PASS,-,-,-,-,-
L0,14,31,PASS,-,-,-,-,-
L0,14,32,PASS,-,-,-,-,-
L0,14,33,PASS,-,-,-,-,-
L0,14,34,PASS,-,-,-,-,-
L0,14,35,PASS,-,-,-,-,-
L0,14,36,PASS,-,-,-,-,-
L0,14,37,PASS,-,-,-,-,-
L0,14,38,PASS,-,-,-,-,-
L0,14,39,PASS,-,-,-,-,-
L0,14,40,PASS,-,-,-,-,-
L0,14,41,PASS,-,-,-,-,-
L0,14,42,PASS,-,-,-,-,-
L0,14,43,PASS,-,-,-,-,-
L0,14,44,PASS,-,-,-,-,-
L0,14,45,PASS,-,-,-,-,-
L0,14,46,PASS,-,-,-,-,-
L0,14,47,PASS,-,-,-,-,-
L0,14,48,PASS,-,-,-,-,-
L0,14,49,PASS,-,-,-,-,-
L0,14,50,PASS,-,-,-,-,-
L0,14,51,PASS,-,-,-,-,-
L0,14,52,PASS,-,-,-,-,-
L0,14,53,PASS,-,-,-,-,-
L0,14,54,PASS,-,-,-,-,-
L0,14,55,PASS,-,-,-,-,-
L0,14,56,PASS,-,-,-,-,-
L0,14,57,PASS,-,-,-,-,-
L0,14,58,PASS,-,-,-,-,-
L0,14,59,PASS,-,-,-,-,-
L0,14,60,PASS,-,-,-,-,-
L0,14,61,PASS,-,-,-,-,-
L0,14,62,PASS,-,-,-,-,-
L0,14,63,PASS,-,-,-,-,-
L0,14,64,PASS,-,-,-,-,-
L0,14,65,PASS,-,-,-,-,-
L0,14,66,PASS,-,-,-,-,-
L0,14,67,PASS,-,-,-,-,-
L0,14,68,PASS,-,-,-,-,-
L0,14,69,PASS,-,-,-,-,-
L0,14,70,PASS,-,-,-,-,-
L0,14,71,PASS,-,-,-,-,-
L0,14,72,PASS,-,-,-,-,-
L0,14,73,PASS,-,-,-,-,-
L0,14,74,PASS,-,-,-,-,-
L0,14,75,PASS,-,-,-,-,-
L0,14,76,PASS,-,-,-,-,-
L0,14,77,PASS,-,-,-,-,-
L0,14,78,PASS,-,-,-,-,-
L0,14,79,PASS,-,-,-,-,-
L0,14,80,PASS,-,-,-,-,-
L0,14,81,PASS,-,-,-,-,-
L0,14,82,PASS,-,-,-,-,-
L0,14,83,PASS,-,-,-,-,-
L0,14,84,PASS,-,-,-,-,-
L0,14,85,PASS,-,-,-,-,-
L0,14,86,PASS,-,-,-,-,-
L0,14,87,PASS,-,-,-,-,-
L0,14,88,PASS,-,-,-,-,-
L0,14,89,PASS,-,-,-,-,-
L0,14,90,PASS,-,-,-,-,-
L0,14,91,PASS,-,-,-,-,-
L0,14,92,PASS,-,-,-,-,-
L0,14,93,PASS,-,-,-,-,-
L0,14,94,PASS,-,-,-,-,-
L0,14,95,PASS,-,-,-,-,-
L0,15,1,PASS,-,-,-,-,-
L0,15,2,PASS,-,-,-,-,-
L0,15,3,PASS,-,-,-,-,-
L0,15,4,PASS,-,-,-,-,-
L0,15,5,PASS,-,-,-,-,-
L0,15,6,PASS,-,-,-,-,-
L0,15,7,PASS,-,-,-,-,-
L0,15,8,PASS,-,-,-,-,-
L0,15,9,PASS,-,-,-,-,-
L0,15,10,PASS,-,-,-,-,-
L0,15,11,PASS,-,-,-,-,-
L0,15,12,PASS,-,-,-,-,-
L0,15,13,PASS,-,-,-,-,-
L0,15,14,PASS,-,-,-,-,-
L0,15,15,PASS,-,-,-,-,-
L0,15,16,PASS,-,-,-,-,-
L0,15,17,PASS,-,-,-,-,-
L0,15,18,PASS,-,-,-,-,-
L0,15,19,PASS,-,-,-,-,-
L0,15,20,PASS,-,-,-,-,-
L0,15,21,PASS,-,-,-,-,-
L0,15,22,PASS,-,-,-,-,-
L0,15,23,PASS,-,-,-,-,-
L0,15,24,PASS,-,-,-,-,-
L0,15,25,PASS,-,-,-,-,-
L0,15,26,PASS,-,-,-,-,-
L0,15,27,PASS,-,-,-,-,-
L0,15,28,PASS,-,-,-,-,-
L0,15,29,PASS,-,-,-,-,-
L0,15,30,PASS,-,-,-,-,-
L0,15,31,PASS,-,-,-,-,-
L0,15,32,PASS,-,-,-,-,-
L0,15,33,PASS,-,-,-,-,-
L0,15,34,PASS,-,-,-,-,-
L0,15,35,PASS,-,-,-,-,-
L0,15,36,PASS,-,-,-,-,-
L0,15,37,PASS,-,-,-,-,-
L0,15,38,PASS,-,-,-,-,-
L0,15,39,PASS,-,-,-,-,-
L0,15,40,PASS,-,-,-,-,-
L0,15,41,PASS,-,-,-,-,-
L0,15,42,PASS,-,-,-,-,-
L0,15,43,PASS,-,-,-,-,-
L0,15,44,PASS,-,-,-,-,-
L0,15,45,PASS,-,-,-,-,-
L0,15,46,PASS,-,-,-,-,-
L0,15,47,PASS,-,-,-,-,-
L0,15,48,PASS,-,-,-,-,-
L0,15,49,PASS,-,-,-,-,-
L0,15,50,PASS,-,-,-,-,-
L0,15,51,PASS,-,-,-,-,-
L0,15,52,PASS,-,-,-,-,-
L0,15,53,PASS,-,-,-,-,-
L0,15,54,PASS,-,-,-,-,-
L0,15,55,PASS,-,-,-,-,-
L0,15,56,PASS,-,-,-,-,-
L0,15,57,PASS,-,-,-,-,-
L0,15,58,PASS,-,-,-,-,-
L0,15,59,PASS,-,-,-,-,-
L0,15,60,PASS,-,-,-,-,-
L0,15,61,PASS,-,-,-,-,-
L0,15,62,PASS,-,-,-,-,-
L0,15,63,PASS,-,-,-,-,-
T1,11,1,PASS,PASS,FAIL,NOT_EVALUABLE,False,-26.191521924971543
T1,11,2,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,3,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,4,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,5,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,6,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,7,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,8,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,9,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,10,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,11,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,12,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,13,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,14,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,15,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,16,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,17,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,18,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,19,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,20,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,21,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,22,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,23,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,24,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,25,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,26,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,27,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,28,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,29,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,11,30,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1365351668781889
T1,11,31,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.11926045512239858
T1,11,32,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.11236769138969982
T1,11,33,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.10776027300945779
T1,11,34,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.10258937325652706
T1,11,35,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.09709710201852828
T1,11,36,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.09395187276754546
T1,11,37,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.08654350983589598
T1,11,38,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0825202409979009
T1,11,39,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.08244636907644365
T1,11,40,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.10937635116563138
T1,11,41,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0710686752776104
T1,11,42,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.06397689018802821
T1,11,43,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.06912698209860557
T1,11,44,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.06063204919372289
T1,11,45,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.051510354763975474
T1,11,46,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04283539141027903
T1,11,47,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04375270026554623
T1,11,48,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03751553687507303
T1,11,49,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03562722270955221
T1,11,50,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.02844124059455777
T1,11,51,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.024374853681534248
T1,11,52,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.025181231813782512
T1,11,53,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.02334723524261806
T1,11,54,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.02077197718682311
T1,11,55,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.02056290211777445
T1,11,56,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.015703066721990178
T1,11,57,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.015613262693562557
T1,11,58,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012267763164571122
T1,11,59,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012538570013650663
T1,11,60,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.014426443579091064
T1,11,61,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012554367373499131
T1,11,62,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009112007556862922
T1,11,63,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00876449995161721
T1,11,64,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.008905560865424489
T1,11,65,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.007682114466279977
T1,11,66,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.008586495918569748
T1,11,67,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006731319035151895
T1,11,68,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00668192875287521
T1,11,69,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0073215822375087836
T1,11,70,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.008841741322755947
T1,11,71,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006115915292650431
T1,11,72,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.007217707799955564
T1,11,73,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005882092308549192
T1,11,74,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011196003302382573
T1,11,75,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005740044100839059
T1,11,76,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.008793148524156136
T1,11,77,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.008343097512358622
T1,11,78,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006615528477031063
T1,11,79,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006168682768537215
T1,11,80,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0068002410806684566
T1,11,81,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00775200936744791
T1,11,82,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005800558738364936
T1,11,83,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005974461102313144
T1,11,84,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0063747167205872035
T1,11,85,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009555751938311818
T1,11,86,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006567306625336888
T1,11,87,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006257992109427901
T1,11,88,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006398228223067237
T1,11,89,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006259182269100938
T1,11,90,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.015993213370874892
T1,11,91,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005525841422636013
T1,11,92,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0051679827658450694
T1,11,93,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004514048515735114
T1,11,94,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004534864009624995
T1,11,95,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00425912679480156
T1,11,96,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0042810192362947586
T1,11,97,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004501926191143868
T1,11,98,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0037563584140165585
T1,11,99,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0036436912134096833
T1,11,100,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004126720320077659
T1,11,101,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003308530850643976
T1,11,102,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003589934862393118
T1,11,103,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004176986478940048
T1,11,104,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0042721889722785455
T1,11,105,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00408613362209409
T1,11,106,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0029976568850793583
T1,11,107,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004874147239927629
T1,11,108,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.008394419946287535
T1,11,109,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004259951745867907
T1,11,110,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002689124088099515
T1,11,111,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0021532256105056824
T1,11,112,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00195950969096903
T1,11,113,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0018529639950271015
T1,11,114,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0021664994556549466
T1,11,115,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002859171648535108
T1,11,116,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0030131684671792502
T1,11,117,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0018729048602443843
T1,11,118,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0017739740134159465
T1,11,119,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003068848921605971
T1,11,120,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004056935190646538
T1,11,121,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.001444250844683248
T1,11,122,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0016462552578766498
T1,11,123,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0030512535414142228
T1,11,124,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0024334640829388743
T1,11,125,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0029774880894137823
T1,11,126,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004665687295338783
T1,11,127,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0021550395388776344
T1,11,128,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002481401462400168
T1,11,129,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0011735338711913457
T1,11,130,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0051396232177736145
T1,11,131,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0016326085896276599
T1,11,132,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0012895936021144472
T1,11,133,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0020824041170770524
T1,11,134,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0013898737819248996
T1,11,135,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.001573322976577085
T1,11,136,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0015021033789124338
T1,11,137,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0012917766673192776
T1,11,138,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0028961562737206403
T1,11,139,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0011703929650688227
T1,11,140,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002504398198485358
T1,11,141,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.001763053863083952
T1,11,142,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00044986068068375573
T1,11,143,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0015411952139159357
T1,11,144,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00283290660898472
T1,11,145,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002723279138878265
T1,11,146,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0029207989971165027
T1,11,147,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0066068200677225075
T1,11,148,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0020003222780822227
T1,11,149,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004051274871041954
T1,11,150,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0025668498185604793
T1,11,151,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002243722341031207
T1,11,152,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.001081041063851984
T1,11,153,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00033467996934399835
T1,11,154,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0007956332807947941
T1,11,155,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0019218565474843352
T1,11,156,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0030273917096210745
T1,11,157,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.000507284281986653
T1,11,158,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0010151984278405912
T1,11,159,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0014423309647753069
T1,11,160,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0006577581379036967
T1,11,161,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.001190217113950398
T1,11,162,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0014715800671076806
T1,11,163,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0007990084881737136
T1,11,164,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0025449608327481332
T1,11,165,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0024800718606281524
T1,11,166,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0021073069768027253
T1,11,167,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0028110225869240058
T1,11,168,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00045728350324991673
T1,11,169,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0017524070014907078
T1,11,170,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0002015283733438622
T1,11,171,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0014843665474035816
T1,11,172,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.000634291654276975
T1,11,173,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0010606471160448105
T1,11,174,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.001238528613932477
T1,11,175,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0025532563886481174
T1,11,176,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0011963022978513926
T1,11,177,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0008289400513814549
T1,11,178,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0022170564009338367
T1,11,179,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006414533591707183
T1,11,180,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0007530430422566514
T1,11,181,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0002481295488916402
T1,11,182,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0005456335384033117
T1,11,183,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0006816055731169168
T1,11,184,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0015666886203102859
T1,11,185,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.702711237454139e-05
T1,11,186,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0011472362638031974
T1,11,187,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0027137416018270244
T1,11,188,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0013317727260453438
T1,11,189,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002111018930035069
T1,11,190,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0007912998942323224
T1,11,191,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002539544079271705
T1,11,192,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0002659479491138317
T1,11,193,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0017915299913957572
T1,11,194,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0010047551414360534
T1,11,195,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.052051309689906455
T1,11,196,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0024739667703188584
T1,11,197,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004736648051080206
T1,11,198,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0030896299852356535
T1,11,199,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.001071681521109813
T1,11,200,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003185589976790526
T1,12,1,PASS,PASS,FAIL,NOT_EVALUABLE,False,-59.371406975864126
T1,12,2,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,12,3,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,12,4,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,12,5,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,12,6,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,12,7,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,12,8,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,12,9,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,12,10,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,12,11,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,12,12,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,12,13,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,12,14,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,12,15,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,12,16,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,12,17,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,12,18,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.48274743422891375
T1,12,19,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.47653749356773556
T1,12,20,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.46317243770455296
T1,12,21,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4614979369794492
T1,12,22,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.45629045524789036
T1,12,23,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4457694307144464
T1,12,24,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.43464648382718907
T1,12,25,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.42585874336067
T1,12,26,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.41975411418808406
T1,12,27,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.40912326517122977
T1,12,28,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.39488268109450786
T1,12,29,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.37743900376570916
T1,12,30,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.359018800974247
T1,12,31,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.34201239757915425
T1,12,32,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.32367690251083703
T1,12,33,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3181447530474186
T1,12,34,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3021034245936043
T1,12,35,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.27336595499492633
T1,12,36,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.25852655208926834
T1,12,37,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.24341142828503015
T1,12,38,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.22979912112560452
T1,12,39,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.22105769695912403
T1,12,40,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.21346811938307053
T1,12,41,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.20216335040247535
T1,12,42,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.19705181204495825
T1,12,43,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.19447538472737858
T1,12,44,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1895878380127407
T1,12,45,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1843552016329495
T1,12,46,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.17942337705965938
T1,12,47,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.17524636359784873
T1,12,48,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1704609866439133
T1,12,49,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.16754332038065156
T1,12,50,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.16863941294128804
T1,12,51,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.16017467226396764
T1,12,52,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.15558703523098139
T1,12,53,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.15772090421034557
T1,12,54,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.15085948897597024
T1,12,55,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1453168029530192
T1,12,56,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1434746659197501
T1,12,57,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.13846083145088106
T1,12,58,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.13960654324265032
T1,12,59,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.13458300873356177
T1,12,60,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.13124207307721747
T1,12,61,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.12435196251078762
T1,12,62,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1219841435319653
T1,12,63,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.11452323689381116
T1,12,64,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.11189278105917921
T1,12,65,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.10141812787324467
T1,12,66,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.09668078838321525
T1,12,67,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.09329133710676385
T1,12,68,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.08751565463388666
T1,12,69,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.08290126786850416
T1,12,70,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.07557523733498117
T1,12,71,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.07092003535522928
T1,12,72,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.07150569741592583
T1,12,73,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0658489336834076
T1,12,74,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.061515327264042075
T1,12,75,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.057864211172288016
T1,12,76,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.05857797997825309
T1,12,77,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.056829774840619685
T1,12,78,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.05335265818509605
T1,12,79,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.05112469769424144
T1,12,80,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0491274936303816
T1,12,81,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04788889759874193
T1,12,82,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.044810943425511285
T1,12,83,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04446714463750179
T1,12,84,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.042029350144264344
T1,12,85,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.041143429136348164
T1,12,86,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.040407288988886236
T1,12,87,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03787712679328181
T1,12,88,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03642312896365718
T1,12,89,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03559664894820713
T1,12,90,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03569035952472133
T1,12,91,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03644429433180685
T1,12,92,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03377264665089608
T1,12,93,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03300588955571615
T1,12,94,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.034619606760146304
T1,12,95,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.031780322017771034
T1,12,96,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03172395532260208
T1,12,97,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03162072924925052
T1,12,98,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03382509595540961
T1,12,99,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.02946139777933432
T1,12,100,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.030450948884792384
T1,12,101,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.028916435457488898
T1,12,102,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.028783897874346653
T1,12,103,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.02755826939520145
T1,12,104,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.030469814551681962
T1,12,105,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.026411954320604725
T1,12,106,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.026112863473729098
T1,12,107,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.025535033625395887
T1,12,108,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.024193783059134333
T1,12,109,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.023162782702060625
T1,12,110,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.024912396320850627
T1,12,111,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.02436056751150617
T1,12,112,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.023703365493598527
T1,12,113,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.022234353268274942
T1,12,114,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.024678078441172202
T1,12,115,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.020509025980204543
T1,12,116,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.022005297012710034
T1,12,117,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.019652545130936616
T1,12,118,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.019945695965791987
T1,12,119,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.023640954960241434
T1,12,120,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.021326944802432912
T1,12,121,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.020781980259904298
T1,12,122,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.018467634597072236
T1,12,123,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.017312931665566467
T1,12,124,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01773292339865673
T1,12,125,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01665393128282866
T1,12,126,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.017785681539918885
T1,12,127,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.016138914466950816
T1,12,128,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.019797542805254587
T1,12,129,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.015495382786220091
T1,12,130,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.017627049297830766
T1,12,131,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.017716716425845602
T1,12,132,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.016545999505489517
T1,12,133,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.014572703571312795
T1,12,134,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01688495331485118
T1,12,135,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.016843193131974576
T1,12,136,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01612946374940316
T1,12,137,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.016148623764742354
T1,12,138,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.013286325721412195
T1,12,139,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.016476939509141975
T1,12,140,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.016258335040840066
T1,12,141,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.014249005715659013
T1,12,142,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.013682180254153131
T1,12,143,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.014022177823000526
T1,12,144,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012368760677816226
T1,12,145,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.013135374704089209
T1,12,146,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.013522203361749918
T1,12,147,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.013011698841912889
T1,12,148,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.014400585723851167
T1,12,149,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012561052253252658
T1,12,150,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012507355763349493
T1,12,151,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012321651874009687
T1,12,152,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.013088111030078453
T1,12,153,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01480994887912912
T1,12,154,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012837415048483347
T1,12,155,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.013570945272184831
T1,12,156,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01210724030516852
T1,12,157,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.013630950612292025
T1,12,158,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011419538581598276
T1,12,159,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012871617082931497
T1,12,160,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.013118371758477743
T1,12,161,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011705593131750236
T1,12,162,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01432606335509834
T1,12,163,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.014523221029533406
T1,12,164,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012749441023575336
T1,12,165,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010453413331499961
T1,12,166,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011760013343154796
T1,12,167,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01299865380783971
T1,12,168,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011069657532968957
T1,12,169,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012228446826394013
T1,12,170,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011343892219196627
T1,12,171,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0102363142776416
T1,12,172,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010091541735647969
T1,12,173,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009691838408496745
T1,12,174,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011422460132802792
T1,12,175,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01079824566737031
T1,12,176,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009736141752953564
T1,12,177,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011384807691211751
T1,12,178,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01409727833840968
T1,12,179,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010860783846788014
T1,12,180,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010296911965868683
T1,12,181,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010794767106292902
T1,12,182,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010070311207261762
T1,12,183,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010638967267681432
T1,12,184,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011816567380489307
T1,12,185,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010588568400298426
T1,12,186,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010127041125011393
T1,12,187,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009568811734085303
T1,12,188,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.008570216970550826
T1,12,189,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.008355805704396868
T1,12,190,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009535239999065137
T1,12,191,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00940742087237334
T1,12,192,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009728300168899029
T1,12,193,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00889377437658001
T1,12,194,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.007164852790647602
T1,12,195,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009295065281585524
T1,12,196,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.008385204717983763
T1,12,197,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.008204594286493672
T1,12,198,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.007322137138737084
T1,12,199,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00772314651744499
T1,12,200,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00787496928276954
T1,13,1,PASS,PASS,FAIL,NOT_EVALUABLE,False,-26.591821527629214
T1,13,2,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,13,3,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,13,4,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,13,5,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,13,6,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,13,7,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.1383365638499434
T1,13,8,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.692211673220338
T1,13,9,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1031868845013753
T1,13,10,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8440210616617358
T1,13,11,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7532643499730194
T1,13,12,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6841872091103232
T1,13,13,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.633429968567214
T1,13,14,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5822240391343447
T1,13,15,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5520606656015281
T1,13,16,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5463780824183138
T1,13,17,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5359750822501503
T1,13,18,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5540899045897272
T1,13,19,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5406870848626082
T1,13,20,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5394161266060988
T1,13,21,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5334742855402235
T1,13,22,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.52821906968606
T1,13,23,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.508465628417782
T1,13,24,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.48676346043156804
T1,13,25,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4594796757924944
T1,13,26,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.44470926889816265
T1,13,27,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3919372742624265
T1,13,28,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.35933917282760763
T1,13,29,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3277347584499337
T1,13,30,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.30276423071738945
T1,13,31,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2710319746357881
T1,13,32,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2393375583027859
T1,13,33,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2130344758509768
T1,13,34,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1928873827156108
T1,13,35,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.17132324765496287
T1,13,36,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.15631334882369896
T1,13,37,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.13714152532234425
T1,13,38,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.140044922161352
T1,13,39,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.11068742903731077
T1,13,40,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.10123329252520286
T1,13,41,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0929215333638096
T1,13,42,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.08367547645412321
T1,13,43,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0773327339169303
T1,13,44,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.07091100077528756
T1,13,45,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0697859383510826
T1,13,46,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.060890458922318036
T1,13,47,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.061665444641280986
T1,13,48,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.05571003971056965
T1,13,49,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.05122448049141615
T1,13,50,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.052716468888404755
T1,13,51,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04899754746828244
T1,13,52,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04731071587864899
T1,13,53,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.049469011644520444
T1,13,54,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04608528458736738
T1,13,55,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04524621579918975
T1,13,56,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04506863427293539
T1,13,57,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.042892767194600445
T1,13,58,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03962707132547649
T1,13,59,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0384790305310343
T1,13,60,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03521298997534705
T1,13,61,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03567175436236325
T1,13,62,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03135245801918285
T1,13,63,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.02790852018190293
T1,13,64,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.027994329490596215
T1,13,65,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.02383799753028626
T1,13,66,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.022565830169802625
T1,13,67,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.021380955077967778
T1,13,68,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.021360991784044048
T1,13,69,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.02147519852609525
T1,13,70,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01915540295583318
T1,13,71,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01872551007096801
T1,13,72,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.018305527878273997
T1,13,73,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01904881172052386
T1,13,74,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.017434192247802738
T1,13,75,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01770606938778463
T1,13,76,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.015716184470850214
T1,13,77,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.019396339014726927
T1,13,78,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.017101108366473827
T1,13,79,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.014952529989140873
T1,13,80,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.013808334644465958
T1,13,81,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01281050421393326
T1,13,82,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.013661578311547018
T1,13,83,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012062660353363786
T1,13,84,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012443327025656759
T1,13,85,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012908751855470246
T1,13,86,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01157339011817582
T1,13,87,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01198968531433775
T1,13,88,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011538078081084313
T1,13,89,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010421056630501635
T1,13,90,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009523677421896082
T1,13,91,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009564189849352145
T1,13,92,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01016112816867687
T1,13,93,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009118267663637658
T1,13,94,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.008290390626302324
T1,13,95,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010240543776761202
T1,13,96,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.007556480970679846
T1,13,97,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00831375961354297
T1,13,98,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.008074110237404675
T1,13,99,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.007561860538607412
T1,13,100,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009090625009439579
T1,13,101,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006770116612228705
T1,13,102,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.007172046603009186
T1,13,103,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0063849154192539
T1,13,104,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006465596696039855
T1,13,105,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00641453032121464
T1,13,106,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006588985148918258
T1,13,107,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00543498805563436
T1,13,108,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006407665757872882
T1,13,109,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005860671069856771
T1,13,110,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005714381516266354
T1,13,111,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006192928923349994
T1,13,112,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004913036864577114
T1,13,113,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004583423947639664
T1,13,114,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0047382546028027495
T1,13,115,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0045181746488689445
T1,13,116,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004999091246253418
T1,13,117,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00454572154559818
T1,13,118,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005630235788300464
T1,13,119,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004904561800904483
T1,13,120,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005303244738942503
T1,13,121,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004579597795621337
T1,13,122,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0044202419037540075
T1,13,123,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004278688838124989
T1,13,124,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004600270403807283
T1,13,125,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004211831882411143
T1,13,126,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004856541633950107
T1,13,127,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004432305250320567
T1,13,128,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003956005244421856
T1,13,129,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003760247436376263
T1,13,130,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005174541016563561
T1,13,131,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004448398512126639
T1,13,132,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0047153395705143986
T1,13,133,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005370874935608283
T1,13,134,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004012651381115395
T1,13,135,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00505630492896314
T1,13,136,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0045400045048524795
T1,13,137,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004339573617343051
T1,13,138,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004431888289400332
T1,13,139,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0037236906130502234
T1,13,140,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003877865121168167
T1,13,141,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0037732359454270004
T1,13,142,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003871173189464505
T1,13,143,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003774596303736555
T1,13,144,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0035717686020464434
T1,13,145,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0037764511666720235
T1,13,146,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005560831868407501
T1,13,147,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003606606689045666
T1,13,148,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0042358303528324814
T1,13,149,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003448249403256165
T1,13,150,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0034394311331911176
T1,13,151,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0036876237760474773
T1,13,152,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003627397393507037
T1,13,153,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003121100874520888
T1,13,154,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004629635405640764
T1,13,155,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003640040727018512
T1,13,156,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003368388457080096
T1,13,157,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0035041027673090586
T1,13,158,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0034425225298888584
T1,13,159,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004726741729866646
T1,13,160,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0035330181792339044
T1,13,161,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003270655446135917
T1,13,162,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003388545825356193
T1,13,163,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0035983952410838516
T1,13,164,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003429049642476256
T1,13,165,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003096930622424221
T1,13,166,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0028677396557394985
T1,13,167,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0030915066332768415
T1,13,168,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0031570167483994105
T1,13,169,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0033643477148679324
T1,13,170,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0032468336529163366
T1,13,171,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0032895438705071722
T1,13,172,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0035509859415081557
T1,13,173,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0029276587213429295
T1,13,174,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0030215830156479218
T1,13,175,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0035900532851416145
T1,13,176,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0028513844710438274
T1,13,177,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00308974476317192
T1,13,178,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0031000423493241502
T1,13,179,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0028064056523062764
T1,13,180,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0030890971347889984
T1,13,181,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003099303522199337
T1,13,182,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003266622812751363
T1,13,183,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0029228938817840167
T1,13,184,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004324861125700741
T1,13,185,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0029161646084141513
T1,13,186,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0028686809617028963
T1,13,187,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0028873478301627564
T1,13,188,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0028810215220507196
T1,13,189,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0039627569882947355
T1,13,190,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0027993519124314137
T1,13,191,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002729291409547585
T1,13,192,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002899977245033991
T1,13,193,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0028459612587263816
T1,13,194,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003269200094567548
T1,13,195,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0026522826395798393
T1,13,196,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002719313450499472
T1,13,197,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003351900016534737
T1,13,198,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003723633704700857
T1,13,199,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002644056404442763
T1,13,200,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0031982696932331134
T1,14,1,PASS,PASS,FAIL,NOT_EVALUABLE,False,-35.119167738887505
T1,14,2,PASS,PASS,FAIL,NOT_EVALUABLE,False,-104.99044804724096
T1,14,3,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,14,4,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,14,5,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,14,6,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,14,7,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,14,8,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,14,9,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,14,10,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,14,11,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,14,12,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8360691228574086
T1,14,13,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6413252964599196
T1,14,14,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4090808696979007
T1,14,15,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3118347824670209
T1,14,16,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2548153064588803
T1,14,17,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2226129538073991
T1,14,18,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.17012641902853232
T1,14,19,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.14932597148681914
T1,14,20,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.13726583464361597
T1,14,21,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.16256356094023916
T1,14,22,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1099265202418942
T1,14,23,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.09995008624626678
T1,14,24,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.09322471820081257
T1,14,25,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1064711700519878
T1,14,26,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0896961173152433
T1,14,27,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.10099590238835354
T1,14,28,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.09938677655478356
T1,14,29,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.08567142233662839
T1,14,30,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.08654014516045883
T1,14,31,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.08352293018442203
T1,14,32,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.10196788132893708
T1,14,33,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0840292358742496
T1,14,34,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.07665761545825855
T1,14,35,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.08896537565346119
T1,14,36,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.07778121525992487
T1,14,37,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.07768164347170892
T1,14,38,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.07416925246663242
T1,14,39,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.08445070451675352
T1,14,40,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.06885675013551262
T1,14,41,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.07170014286054527
T1,14,42,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.06901784280742262
T1,14,43,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.06669961099861177
T1,14,44,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0664480999289443
T1,14,45,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0623169537420456
T1,14,46,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.05747453480763931
T1,14,47,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.056759569276372046
T1,14,48,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04995307846745445
T1,14,49,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04895767333025236
T1,14,50,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.05286915422291516
T1,14,51,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.044546579172224376
T1,14,52,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.039791918049448816
T1,14,53,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04233038649145926
T1,14,54,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03738523829970375
T1,14,55,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03566464305182948
T1,14,56,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03574538003608074
T1,14,57,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04304195703687719
T1,14,58,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03352202442956709
T1,14,59,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03468110622631393
T1,14,60,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.032051719641243315
T1,14,61,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03249338186783701
T1,14,62,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03310366883570626
T1,14,63,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.036673186670639346
T1,14,64,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03690982747163196
T1,14,65,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.037371515818523715
T1,14,66,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.034256742113652816
T1,14,67,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03476180092081327
T1,14,68,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04051682714438409
T1,14,69,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03866296299861238
T1,14,70,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03569742630207551
T1,14,71,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03528500337138363
T1,14,72,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03640068991478684
T1,14,73,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0367958142670215
T1,14,74,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03563045089787553
T1,14,75,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03579515510163711
T1,14,76,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0365585129787398
T1,14,77,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03642872014771559
T1,14,78,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.036283800486612394
T1,14,79,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03659136258708595
T1,14,80,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.036594134576140025
T1,14,81,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03579872047620003
T1,14,82,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03342740249589937
T1,14,83,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.032747371150473326
T1,14,84,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03218658114087214
T1,14,85,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03159961659997923
T1,14,86,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03191087165765927
T1,14,87,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.028790820624816638
T1,14,88,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.028023630389571785
T1,14,89,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.027255104667279095
T1,14,90,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.026122818962308836
T1,14,91,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.024925870044730125
T1,14,92,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.024792804248365385
T1,14,93,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.022997735999797042
T1,14,94,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.022447357692723324
T1,14,95,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0216309472174554
T1,14,96,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.021132649443185603
T1,14,97,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01871744984575896
T1,14,98,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.018689859038893752
T1,14,99,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.015993514135598907
T1,14,100,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.016213231939881334
T1,14,101,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.014118972773534244
T1,14,102,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.013977632428742393
T1,14,103,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011898497428591392
T1,14,104,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011985820906636802
T1,14,105,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010657362350788624
T1,14,106,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010460496392215912
T1,14,107,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009924947640691295
T1,14,108,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011922433161522639
T1,14,109,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00870885531402621
T1,14,110,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.007235418828728468
T1,14,111,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009458241224660213
T1,14,112,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.007651045813704682
T1,14,113,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006780393570135823
T1,14,114,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.007308824992670271
T1,14,115,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.007419202723075502
T1,14,116,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005305636087127752
T1,14,117,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006171329201548392
T1,14,118,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006419666965248982
T1,14,119,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005925613095707494
T1,14,120,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005068099760064282
T1,14,121,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003782568599916214
T1,14,122,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004115760360400289
T1,14,123,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004117182822244825
T1,14,124,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004128326039675612
T1,14,125,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003606196821953178
T1,14,126,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003186703767368959
T1,14,127,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0028560898362051113
T1,14,128,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0032406823529076423
T1,14,129,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005147389562992544
T1,14,130,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006355942658662572
T1,14,131,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004196793366825435
T1,14,132,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004317961083837085
T1,14,133,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004581779704348143
T1,14,134,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006603628777788417
T1,14,135,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002358084147400019
T1,14,136,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002511229311451979
T1,14,137,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003083157885847676
T1,14,138,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004288731392197764
T1,14,139,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00376809133247491
T1,14,140,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0034020926105402527
T1,14,141,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0021979239846250387
T1,14,142,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003953576167501138
T1,14,143,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0022091794829361966
T1,14,144,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004818720222678374
T1,14,145,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002024763101875937
T1,14,146,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.001797744646566013
T1,14,147,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0021017744133655647
T1,14,148,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003584131177012617
T1,14,149,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00270951747595638
T1,14,150,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0021016160951865537
T1,14,151,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0018869093091111733
T1,14,152,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002736314377981053
T1,14,153,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0013135533876724725
T1,14,154,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0033012018882467853
T1,14,155,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0024923511187393554
T1,14,156,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0025147894244126334
T1,14,157,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0024188219621599227
T1,14,158,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0019529461032981033
T1,14,159,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002610257132906746
T1,14,160,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005047849182567843
T1,14,161,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0014784676027652655
T1,14,162,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0022558603388151965
T1,14,163,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002469647894293159
T1,14,164,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0016887111251522313
T1,14,165,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0031277339221491562
T1,14,166,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0011770921777134458
T1,14,167,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.001679297494149079
T1,14,168,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.000418728454412598
T1,14,169,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0018509902555787772
T1,14,170,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0019227062030835462
T1,14,171,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0023065144899785395
T1,14,172,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0005616912346786407
T1,14,173,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0019160877064363646
T1,14,174,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0026531306633283958
T1,14,175,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0026834541469076267
T1,14,176,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0014011101793767189
T1,14,177,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0030178109526051156
T1,14,178,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0018897299125186784
T1,14,179,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0028759280591226233
T1,14,180,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00435557195172076
T1,14,181,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0013068212712541438
T1,14,182,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0024399781952810784
T1,14,183,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0009594104210763899
T1,14,184,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0008879374065606793
T1,14,185,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0006227572628245692
T1,14,186,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0037379700318505016
T1,14,187,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0007506125001668362
T1,14,188,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0005731354527069854
T1,14,189,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002003409297526071
T1,14,190,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0012676665523740915
T1,14,191,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.001457239769386609
T1,14,192,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0016238004627679992
T1,14,193,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0001881281616677999
T1,14,194,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.000341061106485796
T1,14,195,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0003003389880835705
T1,14,196,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00028645592299914036
T1,14,197,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00017245519155029143
T1,14,198,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00022826082881888254
T1,14,199,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0011789745411283636
T1,14,200,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0006751100807766974
T1,15,1,PASS,PASS,FAIL,NOT_EVALUABLE,False,-26.529649667970226
T1,15,2,PASS,PASS,FAIL,NOT_EVALUABLE,False,-63.68048044226552
T1,15,3,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,15,4,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,15,5,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,15,6,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,15,7,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,15,8,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,15,9,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,15,10,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,15,11,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,15,12,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,15,13,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,15,14,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,15,15,PASS,FAIL,NOT_EVALUABLE,NOT_EVALUABLE,False,None
T1,15,16,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.45447265626591404
T1,15,17,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4313432509560926
T1,15,18,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4233626113313522
T1,15,19,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4116746148076278
T1,15,20,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.422488455621846
T1,15,21,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.42101461205124413
T1,15,22,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.42196932224882167
T1,15,23,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4296851032186728
T1,15,24,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.43100506242254855
T1,15,25,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.43549596013944236
T1,15,26,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.46155742611850537
T1,15,27,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.44495835488126656
T1,15,28,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.43372764547869314
T1,15,29,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.426590904586414
T1,15,30,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.41571722021502366
T1,15,31,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.40632213090876346
T1,15,32,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.39361908742672336
T1,15,33,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3766278895870292
T1,15,34,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.35544809680927325
T1,15,35,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.33593375741106346
T1,15,36,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.312373455917631
T1,15,37,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.29288456412338215
T1,15,38,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.27110455616215523
T1,15,39,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.26491854943894233
T1,15,40,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.22088503680568206
T1,15,41,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.19607964326952576
T1,15,42,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1777195132492866
T1,15,43,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.16333993021584203
T1,15,44,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.14347087226051425
T1,15,45,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1182470706699772
T1,15,46,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.10038764290528657
T1,15,47,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.08734318151223674
T1,15,48,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0773593048698944
T1,15,49,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.07262171805662287
T1,15,50,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.06039808406820546
T1,15,51,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.05555569568148733
T1,15,52,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.05419109541576894
T1,15,53,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04569144155063465
T1,15,54,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.048290625761857386
T1,15,55,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04330275691022156
T1,15,56,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.045372721721100184
T1,15,57,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.041401105022335294
T1,15,58,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03609472562674099
T1,15,59,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03631112084749777
T1,15,60,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.037939129837001095
T1,15,61,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03787851815029808
T1,15,62,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03781696620551589
T1,15,63,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03748184035336699
T1,15,64,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03618026469587532
T1,15,65,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.038757117372250516
T1,15,66,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03602578578235871
T1,15,67,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03642440776953859
T1,15,68,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.035582893642815305
T1,15,69,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.035434921795507446
T1,15,70,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03375881907891953
T1,15,71,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03269851036500815
T1,15,72,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.032376652470096356
T1,15,73,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03270721350099581
T1,15,74,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03147831296580139
T1,15,75,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03333883246639169
T1,15,76,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.028677748793862312
T1,15,77,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.026319616091419862
T1,15,78,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.025684509184652038
T1,15,79,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.02606637316532523
T1,15,80,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.022473279881097596
T1,15,81,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.029216537822818633
T1,15,82,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.02370547869406825
T1,15,83,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.017516602783914648
T1,15,84,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.019553742862082224
T1,15,85,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0189642829239971
T1,15,86,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.016527621455254105
T1,15,87,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01433298180468201
T1,15,88,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.015963936479231
T1,15,89,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.013120253892416
T1,15,90,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.013700239008099135
T1,15,91,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011609291123868992
T1,15,92,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011216274331242282
T1,15,93,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010647082778173722
T1,15,94,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009419288354558075
T1,15,95,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.014168246994689326
T1,15,96,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01015484330722427
T1,15,97,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.015264841960145104
T1,15,98,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.015232464555310132
T1,15,99,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009629881192718237
T1,15,100,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012383071855412764
T1,15,101,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010369713818224824
T1,15,102,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010647459805090742
T1,15,103,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010643498841459653
T1,15,104,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01037825148103777
T1,15,105,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009052447283875997
T1,15,106,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009143845383894122
T1,15,107,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011136611577569733
T1,15,108,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012859079907863835
T1,15,109,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010241348869977074
T1,15,110,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011436225422178481
T1,15,111,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012718918733490181
T1,15,112,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.014764545919881744
T1,15,113,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011659509871007279
T1,15,114,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011727850596068068
T1,15,115,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.013095980543971653
T1,15,116,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010778965353237968
T1,15,117,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.008873718002044173
T1,15,118,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.012432770108847357
T1,15,119,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009210483479101583
T1,15,120,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.016123085567677498
T1,15,121,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009474949790715614
T1,15,122,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00800129081376233
T1,15,123,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009146165220333291
T1,15,124,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.007894450949497145
T1,15,125,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.008221170650652532
T1,15,126,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010058873905224974
T1,15,127,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011169131744123595
T1,15,128,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.007146075602794566
T1,15,129,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009370488775964247
T1,15,130,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00895337592762302
T1,15,131,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006143179784935171
T1,15,132,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.008924696152755152
T1,15,133,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.008864560827971601
T1,15,134,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006534365303596301
T1,15,135,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.009119580945345263
T1,15,136,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005942780573338302
T1,15,137,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005939012228551421
T1,15,138,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006449241688771368
T1,15,139,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005551716344719404
T1,15,140,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.007207697332706875
T1,15,141,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005397779571419958
T1,15,142,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006104381495961153
T1,15,143,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006361905265376944
T1,15,144,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004180625512873348
T1,15,145,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004831900024483193
T1,15,146,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0056948699540377845
T1,15,147,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004661028284468793
T1,15,148,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.007406919367462628
T1,15,149,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00464509963321702
T1,15,150,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005478094973696779
T1,15,151,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0038705960785283544
T1,15,152,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006130674228124633
T1,15,153,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004905374851188471
T1,15,154,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004459260426456613
T1,15,155,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004053291344250587
T1,15,156,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005105413208983611
T1,15,157,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004595416530149166
T1,15,158,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006375791292090316
T1,15,159,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0033620963682226
T1,15,160,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.007392602144582039
T1,15,161,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003290362699811311
T1,15,162,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0037971207343605595
T1,15,163,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0035095443730064346
T1,15,164,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005658503985389141
T1,15,165,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0042785197640173855
T1,15,166,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002727419966299882
T1,15,167,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003967451014041501
T1,15,168,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006278350845738689
T1,15,169,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0028675478418722644
T1,15,170,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0032627657541908217
T1,15,171,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005146970973663123
T1,15,172,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0033123027103452163
T1,15,173,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0037060195516935845
T1,15,174,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0039145510081022294
T1,15,175,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0029613638263426
T1,15,176,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002760836711788839
T1,15,177,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005021267259429196
T1,15,178,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0051738652003519014
T1,15,179,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002878813451607787
T1,15,180,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0034084667327745066
T1,15,181,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004457010281388785
T1,15,182,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0025889311112341495
T1,15,183,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0026985729130106773
T1,15,184,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0022444431933823505
T1,15,185,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006026913631558051
T1,15,186,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0021942198826030435
T1,15,187,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0052118285671398645
T1,15,188,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0032906150469833584
T1,15,189,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0027886395057399316
T1,15,190,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.002911474185480989
T1,15,191,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003838787812261435
T1,15,192,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005536334614170801
T1,15,193,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0025904672217689217
T1,15,194,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0014944858087173607
T1,15,195,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0037854646938095815
T1,15,196,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0034586006898815747
T1,15,197,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0034207536192822907
T1,15,198,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0036644537052137327
T1,15,199,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.003440595338291441
T1,15,200,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0037086296193609147
G1,11,1,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.3232460481412684
G1,11,2,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2030311365767576
G1,11,3,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1399770172529262
G1,11,4,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0676824754412357
G1,11,5,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0307650986616026
G1,11,6,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9962687144938511
G1,11,7,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9649368689850242
G1,11,8,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9506035981547669
G1,11,9,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8812830752906384
G1,11,10,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8489802758909857
G1,11,11,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8567169685759253
G1,11,12,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8493327436364111
G1,11,13,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8401181150818788
G1,11,14,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8501245049020874
G1,11,15,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8758282849765384
G1,11,16,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8874530603893689
G1,11,17,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8747391452464999
G1,11,18,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8627716694347647
G1,11,19,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8853445113988136
G1,11,20,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8803151811150449
G1,11,21,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9001886358241968
G1,11,22,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9226303679167616
G1,11,23,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9132377005005945
G1,11,24,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8710977170341425
G1,11,25,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8709117372464086
G1,11,26,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8741857982427044
G1,11,27,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8614065233246782
G1,11,28,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8638054023231767
G1,11,29,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7981874432589224
G1,11,30,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8038939869367545
G1,11,31,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.774271158335692
G1,11,32,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7382070512086258
G1,11,33,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7222352008287749
G1,11,34,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6895139268320725
G1,11,35,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6491716741610838
G1,11,36,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6133294250128558
G1,11,37,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5681961518424599
G1,11,38,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.527209845883797
G1,11,39,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5191571926410448
G1,11,40,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4914233913242503
G1,11,41,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4443224029962811
G1,11,42,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4081452809091073
G1,11,43,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3857358375637616
G1,11,44,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3632777451653202
G1,11,45,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.33522923578903097
G1,11,46,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.31647327498073397
G1,11,47,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.29655052741735655
G1,11,48,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2836387801080993
G1,11,49,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2774070813229581
G1,11,50,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.24562374429704703
G1,11,51,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2063264783556431
G1,11,52,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.19016905862968358
G1,11,53,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.17586229179833612
G1,11,54,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.15676247489152306
G1,11,55,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.14228342644946856
G1,11,56,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.11431914439040791
G1,11,57,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.09994038243523296
G1,11,58,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.07223915473902864
G1,11,59,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.05206745398826862
G1,11,60,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03547849973041717
G1,11,61,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01892484925451532
G1,11,62,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01950259849514757
G1,11,63,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.005456943487167187
G1,11,64,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.017427863055901494
G1,11,65,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.0333961143004321
G1,11,66,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.0473507978786305
G1,11,67,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.05166798706265141
G1,11,68,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.06406808444155199
G1,11,69,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.07543374695149951
G1,11,70,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.08598314296108223
G1,11,71,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.08735666341517812
G1,11,72,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.08209675804618255
G1,11,73,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.09935538914536135
G1,11,74,PASS,PASS,PASS,FAIL,False,0.10674760384218296
G1,11,75,PASS,PASS,PASS,FAIL,False,0.10338665936092306
G1,11,76,PASS,PASS,PASS,FAIL,False,0.11050164319738975
G1,11,77,PASS,PASS,PASS,FAIL,False,0.12269691580539754
G1,11,78,PASS,PASS,PASS,FAIL,False,0.12566720352896843
G1,11,79,PASS,PASS,PASS,FAIL,False,0.11977184454975043
G1,11,80,PASS,PASS,PASS,FAIL,False,0.13134606580917108
G1,11,81,PASS,PASS,PASS,FAIL,False,0.1409405110888945
G1,11,82,PASS,PASS,PASS,FAIL,False,0.1544136370271959
G1,11,83,PASS,PASS,PASS,FAIL,False,0.16513655475639666
G1,11,84,PASS,PASS,PASS,FAIL,False,0.17779992771542374
G1,11,85,PASS,PASS,PASS,FAIL,False,0.18706991557479613
G1,11,86,PASS,PASS,PASS,FAIL,False,0.21188517364194792
G1,11,87,PASS,PASS,PASS,FAIL,False,0.21764625474490318
G1,11,88,PASS,PASS,PASS,FAIL,False,0.2194721651844308
G1,11,89,PASS,PASS,PASS,FAIL,False,0.21146089531839696
G1,11,90,PASS,PASS,PASS,FAIL,False,0.22336075726393578
G1,11,91,PASS,PASS,PASS,FAIL,False,0.22845804667433567
G1,11,92,PASS,PASS,PASS,FAIL,False,0.22876988372282925
G1,11,93,PASS,PASS,PASS,FAIL,False,0.2223196912713219
G1,11,94,PASS,PASS,PASS,FAIL,False,0.22118678924284307
G1,11,95,PASS,PASS,PASS,FAIL,False,0.23769231644073585
G1,11,96,PASS,PASS,PASS,FAIL,False,0.23944887819828398
G1,11,97,PASS,PASS,PASS,FAIL,False,0.23212566666837953
G1,11,98,PASS,PASS,PASS,FAIL,False,0.2324480273163727
G1,11,99,PASS,PASS,PASS,FAIL,False,0.23941595669161597
G1,11,100,PASS,PASS,PASS,FAIL,False,0.2385784234467514
G1,11,101,PASS,PASS,PASS,FAIL,False,0.24207038270121817
G1,11,102,PASS,PASS,PASS,FAIL,False,0.24177988104250792
G1,11,103,PASS,PASS,PASS,FAIL,False,0.24150892899998933
G1,11,104,PASS,PASS,PASS,FAIL,False,0.24360766064003148
G1,11,105,PASS,PASS,PASS,FAIL,False,0.246965289503718
G1,11,106,PASS,PASS,PASS,FAIL,False,0.24698359257976876
G1,11,107,PASS,PASS,PASS,FAIL,False,0.2655611269074075
G1,11,108,PASS,PASS,PASS,FAIL,False,0.27185075301277195
G1,11,109,PASS,PASS,PASS,FAIL,False,0.24781719112866152
G1,11,110,PASS,PASS,PASS,FAIL,False,0.28070556065975294
G1,11,111,PASS,PASS,PASS,FAIL,False,0.27380931831330146
G1,11,112,PASS,PASS,PASS,FAIL,False,0.27150712232191454
G1,11,113,PASS,PASS,PASS,FAIL,False,0.2783913429129272
G1,11,114,PASS,PASS,PASS,FAIL,False,0.27830195450388395
G1,11,115,PASS,PASS,PASS,FAIL,False,0.2778592529155256
G1,11,116,PASS,PASS,PASS,FAIL,False,0.28745800600604043
G1,11,117,PASS,PASS,PASS,FAIL,False,0.2859119954064172
G1,11,118,PASS,PASS,PASS,FAIL,False,0.27532456128155347
G1,11,119,PASS,PASS,PASS,FAIL,False,0.2924889086907104
G1,11,120,PASS,PASS,PASS,FAIL,False,0.2852733862887823
G1,11,121,PASS,PASS,PASS,FAIL,False,0.2909160725671148
G1,11,122,PASS,PASS,PASS,FAIL,False,0.29538798920411835
G1,11,123,PASS,PASS,PASS,FAIL,False,0.3028115592037305
G1,11,124,PASS,PASS,PASS,FAIL,False,0.3127244939387164
G1,11,125,PASS,PASS,PASS,FAIL,False,0.3194162614754773
G1,11,126,PASS,PASS,PASS,FAIL,False,0.31649644139372535
G1,11,127,PASS,PASS,PASS,FAIL,False,0.3132531042687061
G1,11,128,PASS,PASS,PASS,FAIL,False,0.3265371825145216
G1,11,129,PASS,PASS,PASS,FAIL,False,0.3283273985210249
G1,11,130,PASS,PASS,PASS,FAIL,False,0.3450639169694334
G1,11,131,PASS,PASS,PASS,FAIL,False,0.33895161603308777
G1,11,132,PASS,PASS,PASS,FAIL,False,0.33315726811710855
G1,11,133,PASS,PASS,PASS,FAIL,False,0.3334664195351723
G1,11,134,PASS,PASS,PASS,FAIL,False,0.32356633573392324
G1,11,135,PASS,PASS,PASS,FAIL,False,0.31847244195446456
G1,11,136,PASS,PASS,PASS,FAIL,False,0.33008121262985723
G1,11,137,PASS,PASS,PASS,FAIL,False,0.3443630070256338
G1,11,138,PASS,PASS,PASS,FAIL,False,0.34008084686539064
G1,11,139,PASS,PASS,PASS,FAIL,False,0.34833343727655386
G1,11,140,PASS,PASS,PASS,FAIL,False,0.34622183124236827
G1,11,141,PASS,PASS,PASS,FAIL,False,0.35237222579123373
G1,11,142,PASS,PASS,PASS,FAIL,False,0.36217857381729457
G1,11,143,PASS,PASS,PASS,FAIL,False,0.3648602839375077
G1,11,144,PASS,PASS,PASS,FAIL,False,0.36047564762692474
G1,11,145,PASS,PASS,PASS,FAIL,False,0.3543291323192911
G1,11,146,PASS,PASS,PASS,FAIL,False,0.3670244124009924
G1,11,147,PASS,PASS,PASS,FAIL,False,0.34956477710339995
G1,11,148,PASS,PASS,PASS,FAIL,False,0.3693826125075166
G1,11,149,PASS,PASS,PASS,FAIL,False,0.35415370430287985
G1,11,150,PASS,PASS,PASS,FAIL,False,0.37023661083543724
G1,11,151,PASS,PASS,PASS,FAIL,False,0.3694134722584771
G1,11,152,PASS,PASS,PASS,FAIL,False,0.36283117421578504
G1,11,153,PASS,PASS,PASS,FAIL,False,0.36707688764266777
G1,11,154,PASS,PASS,PASS,FAIL,False,0.36428233858641357
G1,11,155,PASS,PASS,PASS,FAIL,False,0.3572719722550477
G1,11,156,PASS,PASS,PASS,FAIL,False,0.35540532616266296
G1,11,157,PASS,PASS,PASS,FAIL,False,0.35066038238552033
G1,11,158,PASS,PASS,PASS,FAIL,False,0.35280942603857746
G1,11,159,PASS,PASS,PASS,FAIL,False,0.3604565040303621
G1,11,160,PASS,PASS,PASS,FAIL,False,0.37044850480421176
G1,11,161,PASS,PASS,PASS,FAIL,False,0.3544098319562712
G1,11,162,PASS,PASS,PASS,FAIL,False,0.3625415358566687
G1,11,163,PASS,PASS,PASS,FAIL,False,0.36068530935065124
G1,11,164,PASS,PASS,PASS,FAIL,False,0.3768427472712227
G1,11,165,PASS,PASS,PASS,FAIL,False,0.38693097734765525
G1,11,166,PASS,PASS,PASS,FAIL,False,0.3894166995859343
G1,11,167,PASS,PASS,PASS,FAIL,False,0.39151825566586296
G1,11,168,PASS,PASS,PASS,FAIL,False,0.39798125162720743
G1,11,169,PASS,PASS,PASS,FAIL,False,0.39812694298512197
G1,11,170,PASS,PASS,PASS,FAIL,False,0.3900214355625101
G1,11,171,PASS,PASS,PASS,FAIL,False,0.4061453367330232
G1,11,172,PASS,PASS,PASS,FAIL,False,0.40330574380511697
G1,11,173,PASS,PASS,PASS,FAIL,False,0.40581260452181644
G1,11,174,PASS,PASS,PASS,FAIL,False,0.40603693896303616
G1,11,175,PASS,PASS,PASS,FAIL,False,0.3960878280755262
G1,11,176,PASS,PASS,PASS,FAIL,False,0.3996716786975668
G1,11,177,PASS,PASS,PASS,FAIL,False,0.4021314429426758
G1,11,178,PASS,PASS,PASS,FAIL,False,0.3803124250246649
G1,11,179,PASS,PASS,PASS,FAIL,False,0.38860604430006906
G1,11,180,PASS,PASS,PASS,FAIL,False,0.37439885337703427
G1,11,181,PASS,PASS,PASS,FAIL,False,0.38208185869252587
G1,11,182,PASS,PASS,PASS,FAIL,False,0.3877745175968753
G1,11,183,PASS,PASS,PASS,FAIL,False,0.39106055158935915
G1,11,184,PASS,PASS,PASS,FAIL,False,0.3759603500865921
G1,11,185,PASS,PASS,PASS,FAIL,False,0.3871161032961612
G1,11,186,PASS,PASS,PASS,FAIL,False,0.3886020511807714
G1,11,187,PASS,PASS,PASS,FAIL,False,0.38639195147871586
G1,11,188,PASS,PASS,PASS,FAIL,False,0.3816699765983328
G1,11,189,PASS,PASS,PASS,FAIL,False,0.3933126954178735
G1,11,190,PASS,PASS,PASS,FAIL,False,0.3995575208720411
G1,11,191,PASS,PASS,PASS,FAIL,False,0.3943123892302448
G1,11,192,PASS,PASS,PASS,FAIL,False,0.40512034922152496
G1,11,193,PASS,PASS,PASS,FAIL,False,0.4158555059172162
G1,11,194,PASS,PASS,PASS,FAIL,False,0.41733159582417423
G1,11,195,PASS,PASS,PASS,FAIL,False,0.4133699490199634
G1,11,196,PASS,PASS,PASS,FAIL,False,0.4167346606959298
G1,11,197,PASS,PASS,PASS,FAIL,False,0.4104621860074785
G1,11,198,PASS,PASS,PASS,FAIL,False,0.41790927133467004
G1,11,199,PASS,PASS,PASS,FAIL,False,0.4241053137772324
G1,11,200,PASS,PASS,PASS,FAIL,False,0.421619110877545
G1,12,1,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2552768870689515
G1,12,2,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1290142611474492
G1,12,3,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0417778570676401
G1,12,4,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9644751051777629
G1,12,5,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.899434138691591
G1,12,6,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.853588350708639
G1,12,7,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8213595292600822
G1,12,8,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8160903218821263
G1,12,9,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7537554384340204
G1,12,10,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7269369530146044
G1,12,11,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7298586732260657
G1,12,12,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7401641231522571
G1,12,13,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.758224610758508
G1,12,14,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7430874117550992
G1,12,15,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7819240668853535
G1,12,16,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7952633360284749
G1,12,17,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7484195633792996
G1,12,18,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7304325993250183
G1,12,19,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7030746689799958
G1,12,20,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6690674650823951
G1,12,21,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6873376244842437
G1,12,22,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.722027208845341
G1,12,23,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7239784730576015
G1,12,24,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.746107781400501
G1,12,25,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.714547012175965
G1,12,26,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7100651228107937
G1,12,27,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6992118298971117
G1,12,28,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6813187274266412
G1,12,29,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6374464281154357
G1,12,30,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6436992313301939
G1,12,31,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.595178311093165
G1,12,32,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5675070107156324
G1,12,33,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5473217387063019
G1,12,34,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5286336934951463
G1,12,35,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5186414476483281
G1,12,36,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5205000713186836
G1,12,37,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.45668648867662665
G1,12,38,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.440787790563659
G1,12,39,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.42554961734688423
G1,12,40,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.39262686279646464
G1,12,41,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3667693448707374
G1,12,42,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.34193850731773057
G1,12,43,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3106466518189699
G1,12,44,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3039694163679163
G1,12,45,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2832680630277551
G1,12,46,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.26361461428617816
G1,12,47,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.23402491423813432
G1,12,48,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.22901945628516152
G1,12,49,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.21343638615858795
G1,12,50,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.18184459457561308
G1,12,51,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.18512893882576464
G1,12,52,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.175472177951284
G1,12,53,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.15085564824957642
G1,12,54,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1417081742620696
G1,12,55,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.13916555602862535
G1,12,56,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1267657843626282
G1,12,57,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.11177969532501741
G1,12,58,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.09605633885613507
G1,12,59,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.09685770492061563
G1,12,60,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.08540963338934282
G1,12,61,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.08783662245784041
G1,12,62,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.06367746144774822
G1,12,63,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04520007009386062
G1,12,64,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.046174691535591394
G1,12,65,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04137614581114901
G1,12,66,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.06322599789822414
G1,12,67,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03407694600144984
G1,12,68,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.028604726717526008
G1,12,69,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.033048342017720556
G1,12,70,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.01655281231419159
G1,12,71,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004873114057518002
G1,12,72,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0016331595471330562
G1,12,73,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.0021283634586861666
G1,12,74,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.011598389812436993
G1,12,75,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.00015945879274370522
G1,12,76,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.00745263815993269
G1,12,77,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.009561696875034165
G1,12,78,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.028050638309940812
G1,12,79,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.024654419558835516
G1,12,80,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.02897550888984668
G1,12,81,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.019270842054148862
G1,12,82,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.033284930848407446
G1,12,83,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.028578897965086503
G1,12,84,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.033650388270699105
G1,12,85,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.062244653904312774
G1,12,86,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.06262077055905813
G1,12,87,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.06984244604498135
G1,12,88,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.08599963546291167
G1,12,89,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.09916590144491777
G1,12,90,PASS,PASS,PASS,FAIL,False,0.11037553772104214
G1,12,91,PASS,PASS,PASS,FAIL,False,0.11440818955806731
G1,12,92,PASS,PASS,PASS,FAIL,False,0.12120638613899559
G1,12,93,PASS,PASS,PASS,FAIL,False,0.13302349578768125
G1,12,94,PASS,PASS,PASS,FAIL,False,0.13854747336572948
G1,12,95,PASS,PASS,PASS,FAIL,False,0.14746120031443233
G1,12,96,PASS,PASS,PASS,FAIL,False,0.15663308771633677
G1,12,97,PASS,PASS,PASS,FAIL,False,0.15782680902603685
G1,12,98,PASS,PASS,PASS,FAIL,False,0.16988650717425424
G1,12,99,PASS,PASS,PASS,FAIL,False,0.1881427318457235
G1,12,100,PASS,PASS,PASS,FAIL,False,0.1896805460467339
G1,12,101,PASS,PASS,PASS,FAIL,False,0.2002686587255843
G1,12,102,PASS,PASS,PASS,FAIL,False,0.20386209837936564
G1,12,103,PASS,PASS,PASS,FAIL,False,0.19384254612803498
G1,12,104,PASS,PASS,PASS,FAIL,False,0.21843548885098962
G1,12,105,PASS,PASS,PASS,FAIL,False,0.225462448840968
G1,12,106,PASS,PASS,PASS,FAIL,False,0.23165069204824895
G1,12,107,PASS,PASS,PASS,FAIL,False,0.2287767614399917
G1,12,108,PASS,PASS,PASS,FAIL,False,0.2279684652464059
G1,12,109,PASS,PASS,PASS,FAIL,False,0.24164721901226627
G1,12,110,PASS,PASS,PASS,FAIL,False,0.24788753172985323
G1,12,111,PASS,PASS,PASS,FAIL,False,0.2532096824207949
G1,12,112,PASS,PASS,PASS,FAIL,False,0.25403306022816907
G1,12,113,PASS,PASS,PASS,FAIL,False,0.25988511400616854
G1,12,114,PASS,PASS,PASS,FAIL,False,0.26228420920550977
G1,12,115,PASS,PASS,PASS,FAIL,False,0.2715598331490664
G1,12,116,PASS,PASS,PASS,FAIL,False,0.2748265227506994
G1,12,117,PASS,PASS,PASS,FAIL,False,0.2827774000910698
G1,12,118,PASS,PASS,PASS,FAIL,False,0.282863123016849
G1,12,119,PASS,PASS,PASS,FAIL,False,0.28746059870189444
G1,12,120,PASS,PASS,PASS,FAIL,False,0.28126141936039806
G1,12,121,PASS,PASS,PASS,FAIL,False,0.28794821696201456
G1,12,122,PASS,PASS,PASS,FAIL,False,0.28291136842707687
G1,12,123,PASS,PASS,PASS,FAIL,False,0.2796115406676015
G1,12,124,PASS,PASS,PASS,FAIL,False,0.2850123243214975
G1,12,125,PASS,PASS,PASS,FAIL,False,0.2867166023094124
G1,12,126,PASS,PASS,PASS,FAIL,False,0.28270166159555266
G1,12,127,PASS,PASS,PASS,FAIL,False,0.28137830118134954
G1,12,128,PASS,PASS,PASS,FAIL,False,0.28259603720941184
G1,12,129,PASS,PASS,PASS,FAIL,False,0.2726180283007126
G1,12,130,PASS,PASS,PASS,FAIL,False,0.27246329781868917
G1,12,131,PASS,PASS,PASS,FAIL,False,0.276234636086246
G1,12,132,PASS,PASS,PASS,FAIL,False,0.27393400140769875
G1,12,133,PASS,PASS,PASS,FAIL,False,0.2772373179704277
G1,12,134,PASS,PASS,PASS,FAIL,False,0.2695593301255519
G1,12,135,PASS,PASS,PASS,FAIL,False,0.2705214448704564
G1,12,136,PASS,PASS,PASS,FAIL,False,0.28001533392369804
G1,12,137,PASS,PASS,PASS,FAIL,False,0.2869030700477342
G1,12,138,PASS,PASS,PASS,FAIL,False,0.29386029504896594
G1,12,139,PASS,PASS,PASS,FAIL,False,0.27567240988802766
G1,12,140,PASS,PASS,PASS,FAIL,False,0.2686073712259135
G1,12,141,PASS,PASS,PASS,FAIL,False,0.2575797705565942
G1,12,142,PASS,PASS,PASS,FAIL,False,0.2710562622365871
G1,12,143,PASS,PASS,PASS,FAIL,False,0.2659742399893509
G1,12,144,PASS,PASS,PASS,FAIL,False,0.2742704957447696
G1,12,145,PASS,PASS,PASS,FAIL,False,0.28091352712478757
G1,12,146,PASS,PASS,PASS,FAIL,False,0.28028447283980984
G1,12,147,PASS,PASS,PASS,FAIL,False,0.283576855027607
G1,12,148,PASS,PASS,PASS,FAIL,False,0.2864084066450122
G1,12,149,PASS,PASS,PASS,FAIL,False,0.2919491563886415
G1,12,150,PASS,PASS,PASS,FAIL,False,0.282711930992922
G1,12,151,PASS,PASS,PASS,FAIL,False,0.2762337592247581
G1,12,152,PASS,PASS,PASS,FAIL,False,0.2817428301309818
G1,12,153,PASS,PASS,PASS,FAIL,False,0.28754154313290803
G1,12,154,PASS,PASS,PASS,FAIL,False,0.2884710399257141
G1,12,155,PASS,PASS,PASS,FAIL,False,0.28231816319682257
G1,12,156,PASS,PASS,PASS,FAIL,False,0.2782658158988355
G1,12,157,PASS,PASS,PASS,FAIL,False,0.29024028232303545
G1,12,158,PASS,PASS,PASS,FAIL,False,0.2983768693847154
G1,12,159,PASS,PASS,PASS,FAIL,False,0.2994297821800429
G1,12,160,PASS,PASS,PASS,FAIL,False,0.29441325331040524
G1,12,161,PASS,PASS,PASS,FAIL,False,0.28356739029160527
G1,12,162,PASS,PASS,PASS,FAIL,False,0.29125204823234563
G1,12,163,PASS,PASS,PASS,FAIL,False,0.28459562616335876
G1,12,164,PASS,PASS,PASS,FAIL,False,0.27860323635363693
G1,12,165,PASS,PASS,PASS,FAIL,False,0.2839479078297581
G1,12,166,PASS,PASS,PASS,FAIL,False,0.2721602525278882
G1,12,167,PASS,PASS,PASS,FAIL,False,0.27644155896935807
G1,12,168,PASS,PASS,PASS,FAIL,False,0.2814203621520375
G1,12,169,PASS,PASS,PASS,FAIL,False,0.2871838174868515
G1,12,170,PASS,PASS,PASS,FAIL,False,0.2800259018485064
G1,12,171,PASS,PASS,PASS,FAIL,False,0.28727640734589666
G1,12,172,PASS,PASS,PASS,FAIL,False,0.29277871181136084
G1,12,173,PASS,PASS,PASS,FAIL,False,0.2852134124793877
G1,12,174,PASS,PASS,PASS,FAIL,False,0.2913518416861366
G1,12,175,PASS,PASS,PASS,FAIL,False,0.29933285569488155
G1,12,176,PASS,PASS,PASS,FAIL,False,0.30284155107103816
G1,12,177,PASS,PASS,PASS,FAIL,False,0.30234944897304616
G1,12,178,PASS,PASS,PASS,FAIL,False,0.31297862210335925
G1,12,179,PASS,PASS,PASS,FAIL,False,0.3101007782563425
G1,12,180,PASS,PASS,PASS,FAIL,False,0.2994552461171417
G1,12,181,PASS,PASS,PASS,FAIL,False,0.2945103739568329
G1,12,182,PASS,PASS,PASS,FAIL,False,0.29314629304341877
G1,12,183,PASS,PASS,PASS,FAIL,False,0.2949270272259079
G1,12,184,PASS,PASS,PASS,FAIL,False,0.2919891961396782
G1,12,185,PASS,PASS,PASS,FAIL,False,0.29935722519485053
G1,12,186,PASS,PASS,PASS,FAIL,False,0.30160302786558146
G1,12,187,PASS,PASS,PASS,FAIL,False,0.299296214213834
G1,12,188,PASS,PASS,PASS,FAIL,False,0.30035906679270585
G1,12,189,PASS,PASS,PASS,FAIL,False,0.29592664675714697
G1,12,190,PASS,PASS,PASS,FAIL,False,0.2945606714996234
G1,12,191,PASS,PASS,PASS,FAIL,False,0.28690347826263773
G1,12,192,PASS,PASS,PASS,FAIL,False,0.28511252835219125
G1,12,193,PASS,PASS,PASS,FAIL,False,0.29690991236550834
G1,12,194,PASS,PASS,PASS,FAIL,False,0.2992119147811586
G1,12,195,PASS,PASS,PASS,FAIL,False,0.29831301489547213
G1,12,196,PASS,PASS,PASS,FAIL,False,0.306345372327138
G1,12,197,PASS,PASS,PASS,FAIL,False,0.31437613989294744
G1,12,198,PASS,PASS,PASS,FAIL,False,0.29981814902240767
G1,12,199,PASS,PASS,PASS,FAIL,False,0.3173988730524224
G1,12,200,PASS,PASS,PASS,FAIL,False,0.3240532484296679
G1,13,1,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.4112437625393426
G1,13,2,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.25194824729361
G1,13,3,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1618004889512266
G1,13,4,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1118122262512524
G1,13,5,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0154753957717428
G1,13,6,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9869961533504257
G1,13,7,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9757897781920684
G1,13,8,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9769466893914558
G1,13,9,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9454854112742159
G1,13,10,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9078040904730487
G1,13,11,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9111298529449923
G1,13,12,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9234044331681048
G1,13,13,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9115838320763852
G1,13,14,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9450926338395789
G1,13,15,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9760378786949846
G1,13,16,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9952886866513477
G1,13,17,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9731271369215178
G1,13,18,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9828363513111973
G1,13,19,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0321273394360886
G1,13,20,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0268187146648646
G1,13,21,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0514835934875935
G1,13,22,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0521089780699158
G1,13,23,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.045507266697539
G1,13,24,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.128764741150369
G1,13,25,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.079965892266881
G1,13,26,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1016533541459004
G1,13,27,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0912830509071245
G1,13,28,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.043366395826966
G1,13,29,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0427146121678224
G1,13,30,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.035905306614168
G1,13,31,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0186674214114633
G1,13,32,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0190427529310755
G1,13,33,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9934887613433827
G1,13,34,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9459774221669517
G1,13,35,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9233724003231156
G1,13,36,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8558920192416177
G1,13,37,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8632785704154904
G1,13,38,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8415478681591828
G1,13,39,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7901393173091684
G1,13,40,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7524121024087096
G1,13,41,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7254994601342575
G1,13,42,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7085298688555854
G1,13,43,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6995086720766193
G1,13,44,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6634250625724565
G1,13,45,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6490281456363245
G1,13,46,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6301960272403977
G1,13,47,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6032097094576769
G1,13,48,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5850854787853743
G1,13,49,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.569239681570364
G1,13,50,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5447316799233608
G1,13,51,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5174998076057067
G1,13,52,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.46838639826785156
G1,13,53,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4698578470358592
G1,13,54,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4642615061093327
G1,13,55,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4269343502023897
G1,13,56,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.42277578779949687
G1,13,57,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4093620452498028
G1,13,58,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.40578779654216524
G1,13,59,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4098165623133774
G1,13,60,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3782488515576585
G1,13,61,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3681252765837215
G1,13,62,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3512322417880849
G1,13,63,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3360049158681786
G1,13,64,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.30736521381711057
G1,13,65,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2970585902724854
G1,13,66,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2907108737924282
G1,13,67,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2929962045141865
G1,13,68,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2864323080271567
G1,13,69,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.26421020262665285
G1,13,70,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.251781181153361
G1,13,71,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.23237572936730766
G1,13,72,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.23024293413387675
G1,13,73,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2179225066063133
G1,13,74,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.20618009838157936
G1,13,75,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1872184964660566
G1,13,76,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.17805840296461284
G1,13,77,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.15940410136883387
G1,13,78,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.16181760826462122
G1,13,79,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.15507065397815234
G1,13,80,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.16593905911823548
G1,13,81,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1625055986975681
G1,13,82,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.13672024898096935
G1,13,83,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1235767510225092
G1,13,84,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.12007470440114076
G1,13,85,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.11511186911398341
G1,13,86,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0956754988132611
G1,13,87,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.08255825258087568
G1,13,88,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.061616466937171044
G1,13,89,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.056422080515065254
G1,13,90,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.06429089808810606
G1,13,91,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.037563008987487434
G1,13,92,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.02319773355462673
G1,13,93,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.016640860128202206
G1,13,94,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010259536225117216
G1,13,95,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.010662255197815718
G1,13,96,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.004115437046805948
G1,13,97,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.006412286548746482
G1,13,98,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.005524975715264557
G1,13,99,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.018417920065480153
G1,13,100,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.014324101960520585
G1,13,101,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.02778114567986989
G1,13,102,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.03145482205216854
G1,13,103,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.037521546670257644
G1,13,104,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.05770207027465901
G1,13,105,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.056479531094099866
G1,13,106,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.06355800455407035
G1,13,107,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.04696890343346227
G1,13,108,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.07248943390882445
G1,13,109,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.09101763543260266
G1,13,110,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.073489323045554
G1,13,111,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.09019941141477517
G1,13,112,PASS,PASS,PASS,FAIL,False,0.11257954633852119
G1,13,113,PASS,PASS,PASS,FAIL,False,0.11835745168550027
G1,13,114,PASS,PASS,PASS,FAIL,False,0.10422832514225044
G1,13,115,PASS,PASS,PASS,FAIL,False,0.12095328927346494
G1,13,116,PASS,PASS,PASS,FAIL,False,0.14031949136904398
G1,13,117,PASS,PASS,PASS,FAIL,False,0.1372969734715267
G1,13,118,PASS,PASS,PASS,FAIL,False,0.13313944386934096
G1,13,119,PASS,PASS,PASS,FAIL,False,0.13733057927036696
G1,13,120,PASS,PASS,PASS,FAIL,False,0.14932921040979652
G1,13,121,PASS,PASS,PASS,FAIL,False,0.146355511677551
G1,13,122,PASS,PASS,PASS,FAIL,False,0.14715613816214035
G1,13,123,PASS,PASS,PASS,FAIL,False,0.1643202356338953
G1,13,124,PASS,PASS,PASS,FAIL,False,0.16688346148506028
G1,13,125,PASS,PASS,PASS,FAIL,False,0.1547169837638943
G1,13,126,PASS,PASS,PASS,FAIL,False,0.1556342648402459
G1,13,127,PASS,PASS,PASS,FAIL,False,0.170844555132459
G1,13,128,PASS,PASS,PASS,FAIL,False,0.1772132072486029
G1,13,129,PASS,PASS,PASS,FAIL,False,0.1814370646219189
G1,13,130,PASS,PASS,PASS,FAIL,False,0.18339576084818576
G1,13,131,PASS,PASS,PASS,FAIL,False,0.1731736832469516
G1,13,132,PASS,PASS,PASS,FAIL,False,0.1810905175372578
G1,13,133,PASS,PASS,PASS,FAIL,False,0.1714014217338954
G1,13,134,PASS,PASS,PASS,FAIL,False,0.19151705889705117
G1,13,135,PASS,PASS,PASS,FAIL,False,0.20173796527595478
G1,13,136,PASS,PASS,PASS,FAIL,False,0.19794177316373973
G1,13,137,PASS,PASS,PASS,FAIL,False,0.19946023697135085
G1,13,138,PASS,PASS,PASS,FAIL,False,0.2196781091083544
G1,13,139,PASS,PASS,PASS,FAIL,False,0.22327788637094503
G1,13,140,PASS,PASS,PASS,FAIL,False,0.2177344863969013
G1,13,141,PASS,PASS,PASS,FAIL,False,0.223549190696537
G1,13,142,PASS,PASS,PASS,FAIL,False,0.22893669961245988
G1,13,143,PASS,PASS,PASS,FAIL,False,0.22119241701897507
G1,13,144,PASS,PASS,PASS,FAIL,False,0.23113890738664644
G1,13,145,PASS,PASS,PASS,FAIL,False,0.2315630311793283
G1,13,146,PASS,PASS,PASS,FAIL,False,0.22514336671230784
G1,13,147,PASS,PASS,PASS,FAIL,False,0.23305389380836838
G1,13,148,PASS,PASS,PASS,FAIL,False,0.23772768831553803
G1,13,149,PASS,PASS,PASS,FAIL,False,0.24598949103306267
G1,13,150,PASS,PASS,PASS,FAIL,False,0.2522881745721337
G1,13,151,PASS,PASS,PASS,FAIL,False,0.2579492170569361
G1,13,152,PASS,PASS,PASS,FAIL,False,0.27171520665918125
G1,13,153,PASS,PASS,PASS,FAIL,False,0.26256000068547203
G1,13,154,PASS,PASS,PASS,FAIL,False,0.2613262382243531
G1,13,155,PASS,PASS,PASS,FAIL,False,0.27605575191983245
G1,13,156,PASS,PASS,PASS,FAIL,False,0.2542568803884564
G1,13,157,PASS,PASS,PASS,FAIL,False,0.25592018373191094
G1,13,158,PASS,PASS,PASS,FAIL,False,0.25964537233568374
G1,13,159,PASS,PASS,PASS,FAIL,False,0.2451897661171003
G1,13,160,PASS,PASS,PASS,FAIL,False,0.246428559725267
G1,13,161,PASS,PASS,PASS,FAIL,False,0.2572033947449264
G1,13,162,PASS,PASS,PASS,FAIL,False,0.25789974240062175
G1,13,163,PASS,PASS,PASS,FAIL,False,0.2584502941028278
G1,13,164,PASS,PASS,PASS,FAIL,False,0.26689891656266596
G1,13,165,PASS,PASS,PASS,FAIL,False,0.2771456520461614
G1,13,166,PASS,PASS,PASS,FAIL,False,0.28110110256766285
G1,13,167,PASS,PASS,PASS,FAIL,False,0.28065207315358065
G1,13,168,PASS,PASS,PASS,FAIL,False,0.2836119951483017
G1,13,169,PASS,PASS,PASS,FAIL,False,0.26463906168050744
G1,13,170,PASS,PASS,PASS,FAIL,False,0.2711173351929277
G1,13,171,PASS,PASS,PASS,FAIL,False,0.2881059197624918
G1,13,172,PASS,PASS,PASS,FAIL,False,0.2925167783568341
G1,13,173,PASS,PASS,PASS,FAIL,False,0.2977657758551153
G1,13,174,PASS,PASS,PASS,FAIL,False,0.2924724542160496
G1,13,175,PASS,PASS,PASS,FAIL,False,0.2875229691978768
G1,13,176,PASS,PASS,PASS,FAIL,False,0.2965797166108336
G1,13,177,PASS,PASS,PASS,FAIL,False,0.3036434969668499
G1,13,178,PASS,PASS,PASS,FAIL,False,0.3003326929031064
G1,13,179,PASS,PASS,PASS,FAIL,False,0.30970652951334865
G1,13,180,PASS,PASS,PASS,FAIL,False,0.30301835153281054
G1,13,181,PASS,PASS,PASS,FAIL,False,0.2972115519908862
G1,13,182,PASS,PASS,PASS,FAIL,False,0.3122235817506134
G1,13,183,PASS,PASS,PASS,FAIL,False,0.3066369698826735
G1,13,184,PASS,PASS,PASS,FAIL,False,0.306269229368905
G1,13,185,PASS,PASS,PASS,FAIL,False,0.3109425876299554
G1,13,186,PASS,PASS,PASS,FAIL,False,0.3085941269307291
G1,13,187,PASS,PASS,PASS,FAIL,False,0.31431351664209795
G1,13,188,PASS,PASS,PASS,FAIL,False,0.3182199051515546
G1,13,189,PASS,PASS,PASS,FAIL,False,0.32073937370557914
G1,13,190,PASS,PASS,PASS,FAIL,False,0.32115008918564514
G1,13,191,PASS,PASS,PASS,FAIL,False,0.31151159061223777
G1,13,192,PASS,PASS,PASS,FAIL,False,0.3225552137755676
G1,13,193,PASS,PASS,PASS,FAIL,False,0.3182322314851507
G1,13,194,PASS,PASS,PASS,FAIL,False,0.30771505493562
G1,13,195,PASS,PASS,PASS,FAIL,False,0.32126486286500433
G1,13,196,PASS,PASS,PASS,FAIL,False,0.3198490675539932
G1,13,197,PASS,PASS,PASS,FAIL,False,0.2954528711841755
G1,13,198,PASS,PASS,PASS,FAIL,False,0.2825741486827056
G1,13,199,PASS,PASS,PASS,FAIL,False,0.3126998789717752
G1,13,200,PASS,PASS,PASS,FAIL,False,0.32393705809922313
G1,14,1,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2241085154445859
G1,14,2,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1098623817162125
G1,14,3,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.009852888583303
G1,14,4,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9527924749991763
G1,14,5,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9176768763642316
G1,14,6,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8759946795979852
G1,14,7,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8352766783912464
G1,14,8,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8047231844778369
G1,14,9,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7946172416893369
G1,14,10,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7646278941514104
G1,14,11,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.716285179526414
G1,14,12,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7216129810051857
G1,14,13,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7493273081674912
G1,14,14,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7203253810013042
G1,14,15,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7549037907514997
G1,14,16,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7122753786799061
G1,14,17,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6695734718052826
G1,14,18,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7010966567304668
G1,14,19,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.713227075803236
G1,14,20,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6949095184850391
G1,14,21,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6862871984358518
G1,14,22,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6476748168818804
G1,14,23,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6589203297984447
G1,14,24,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6430771645742335
G1,14,25,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6348432651148816
G1,14,26,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6041650268435719
G1,14,27,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6032140204336343
G1,14,28,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.571886747337943
G1,14,29,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5621350459008405
G1,14,30,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5410081167345397
G1,14,31,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5433554714553506
G1,14,32,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5330676044527938
G1,14,33,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.495291232323972
G1,14,34,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4893972007834131
G1,14,35,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.46058295131079774
G1,14,36,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4170575248025308
G1,14,37,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.39388530774620945
G1,14,38,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.37902833560775506
G1,14,39,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3570719590826046
G1,14,40,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3486750432596506
G1,14,41,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3170401094403119
G1,14,42,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.29629361058165715
G1,14,43,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2565555477890604
G1,14,44,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2348607461434864
G1,14,45,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2020225015611763
G1,14,46,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.19629423125690382
G1,14,47,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.18352176705833112
G1,14,48,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.18871524864423717
G1,14,49,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.16827436787262928
G1,14,50,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.13075407507465275
G1,14,51,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.12145118564814461
G1,14,52,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.10750058419996944
G1,14,53,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.10430828976355366
G1,14,54,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0847714506869568
G1,14,55,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.05181619683227945
G1,14,56,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04868211978171044
G1,14,57,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0475342891162871
G1,14,58,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.03489471167835867
G1,14,59,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.024552661522299957
G1,14,60,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.024512494075608737
G1,14,61,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006046925497657174
G1,14,62,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.006220202858347346
G1,14,63,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.00816389532884676
G1,14,64,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.005284335200412604
G1,14,65,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.017724905687979464
G1,14,66,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.01951614218463027
G1,14,67,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.04208138337049894
G1,14,68,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.05530343037338237
G1,14,69,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.06982387212751429
G1,14,70,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.07591609900637597
G1,14,71,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.07415547867272365
G1,14,72,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.07471196894673526
G1,14,73,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.08194356042055495
G1,14,74,PASS,PASS,PASS,FAIL,False,0.10213055975666152
G1,14,75,PASS,PASS,PASS,FAIL,False,0.11018369547803153
G1,14,76,PASS,PASS,PASS,FAIL,False,0.12334461489555049
G1,14,77,PASS,PASS,PASS,FAIL,False,0.1227608815720187
G1,14,78,PASS,PASS,PASS,FAIL,False,0.12676745606233308
G1,14,79,PASS,PASS,PASS,FAIL,False,0.1331453806580425
G1,14,80,PASS,PASS,PASS,FAIL,False,0.15511709390649697
G1,14,81,PASS,PASS,PASS,FAIL,False,0.16187925852010576
G1,14,82,PASS,PASS,PASS,FAIL,False,0.1722300781266458
G1,14,83,PASS,PASS,PASS,FAIL,False,0.17902108803771022
G1,14,84,PASS,PASS,PASS,FAIL,False,0.17643096255034896
G1,14,85,PASS,PASS,PASS,FAIL,False,0.17940745386074974
G1,14,86,PASS,PASS,PASS,FAIL,False,0.18942272230408908
G1,14,87,PASS,PASS,PASS,FAIL,False,0.19843295949051531
G1,14,88,PASS,PASS,PASS,FAIL,False,0.2055511339949565
G1,14,89,PASS,PASS,PASS,FAIL,False,0.21824325979532544
G1,14,90,PASS,PASS,PASS,FAIL,False,0.23638640980041137
G1,14,91,PASS,PASS,PASS,FAIL,False,0.2443238359462062
G1,14,92,PASS,PASS,PASS,FAIL,False,0.23593990690998246
G1,14,93,PASS,PASS,PASS,FAIL,False,0.2572857460142258
G1,14,94,PASS,PASS,PASS,FAIL,False,0.2605484004664329
G1,14,95,PASS,PASS,PASS,FAIL,False,0.263643172016781
G1,14,96,PASS,PASS,PASS,FAIL,False,0.2704837415647422
G1,14,97,PASS,PASS,PASS,FAIL,False,0.2743443974646338
G1,14,98,PASS,PASS,PASS,FAIL,False,0.2854776107867971
G1,14,99,PASS,PASS,PASS,FAIL,False,0.291738178521289
G1,14,100,PASS,PASS,PASS,FAIL,False,0.3006802751233816
G1,14,101,PASS,PASS,PASS,FAIL,False,0.2951030449873904
G1,14,102,PASS,PASS,PASS,FAIL,False,0.30117968656061256
G1,14,103,PASS,PASS,PASS,FAIL,False,0.30669544870783394
G1,14,104,PASS,PASS,PASS,FAIL,False,0.31846557538359044
G1,14,105,PASS,PASS,PASS,FAIL,False,0.31776779628471996
G1,14,106,PASS,PASS,PASS,FAIL,False,0.31499846873276616
G1,14,107,PASS,PASS,PASS,FAIL,False,0.32546306075787823
G1,14,108,PASS,PASS,PASS,FAIL,False,0.33279102107228176
G1,14,109,PASS,PASS,PASS,FAIL,False,0.3337465746619166
G1,14,110,PASS,PASS,PASS,FAIL,False,0.3503009630411482
G1,14,111,PASS,PASS,PASS,FAIL,False,0.34462116506609775
G1,14,112,PASS,PASS,PASS,FAIL,False,0.34747869472582105
G1,14,113,PASS,PASS,PASS,FAIL,False,0.36985534715479795
G1,14,114,PASS,PASS,PASS,FAIL,False,0.3700810566314927
G1,14,115,PASS,PASS,PASS,FAIL,False,0.365975047439587
G1,14,116,PASS,PASS,PASS,FAIL,False,0.37006045151765066
G1,14,117,PASS,PASS,PASS,FAIL,False,0.38372383178704217
G1,14,118,PASS,PASS,PASS,FAIL,False,0.3826122471536323
G1,14,119,PASS,PASS,PASS,FAIL,False,0.3817522027230521
G1,14,120,PASS,PASS,PASS,FAIL,False,0.38661114584113854
G1,14,121,PASS,PASS,PASS,FAIL,False,0.38031389744114485
G1,14,122,PASS,PASS,PASS,FAIL,False,0.3802269834226868
G1,14,123,PASS,PASS,PASS,FAIL,False,0.3994501585691942
G1,14,124,PASS,PASS,PASS,FAIL,False,0.395529762452122
G1,14,125,PASS,PASS,PASS,FAIL,False,0.3978271270612104
G1,14,126,PASS,PASS,PASS,FAIL,False,0.3979232245523342
G1,14,127,PASS,PASS,PASS,FAIL,False,0.40772391454492807
G1,14,128,PASS,PASS,PASS,FAIL,False,0.40697116524314525
G1,14,129,PASS,PASS,PASS,FAIL,False,0.41000918859506175
G1,14,130,PASS,PASS,PASS,FAIL,False,0.413261058133657
G1,14,131,PASS,PASS,PASS,FAIL,False,0.4096941871002515
G1,14,132,PASS,PASS,PASS,FAIL,False,0.41442031827762515
G1,14,133,PASS,PASS,PASS,FAIL,False,0.41281440901157973
G1,14,134,PASS,PASS,PASS,FAIL,False,0.42046114520791467
G1,14,135,PASS,PASS,PASS,FAIL,False,0.4215643816513819
G1,14,136,PASS,PASS,PASS,FAIL,False,0.42062172525642816
G1,14,137,PASS,PASS,PASS,FAIL,False,0.4307609882856851
G1,14,138,PASS,PASS,PASS,FAIL,False,0.4317253826103721
G1,14,139,PASS,PASS,PASS,FAIL,False,0.43684512422522237
G1,14,140,PASS,PASS,PASS,FAIL,False,0.4350898912089539
G1,14,141,PASS,PASS,PASS,FAIL,False,0.44026422460134385
G1,14,142,PASS,PASS,PASS,FAIL,False,0.43566686892532047
G1,14,143,PASS,PASS,PASS,FAIL,False,0.44401948300484206
G1,14,144,PASS,PASS,PASS,FAIL,False,0.44981631760424445
G1,14,145,PASS,PASS,PASS,FAIL,False,0.4580055573659585
G1,14,146,PASS,PASS,PASS,FAIL,False,0.45200951412298096
G1,14,147,PASS,PASS,PASS,FAIL,False,0.45373469931241517
G1,14,148,PASS,PASS,PASS,FAIL,False,0.4522168770007152
G1,14,149,PASS,PASS,PASS,FAIL,False,0.4410076059588953
G1,14,150,PASS,PASS,PASS,FAIL,False,0.4487897793734489
G1,14,151,PASS,PASS,PASS,FAIL,False,0.44705763467066295
G1,14,152,PASS,PASS,PASS,FAIL,False,0.4485230179669425
G1,14,153,PASS,PASS,PASS,FAIL,False,0.46061126945403974
G1,14,154,PASS,PASS,PASS,FAIL,False,0.46049300027824325
G1,14,155,PASS,PASS,PASS,FAIL,False,0.4589685603527024
G1,14,156,PASS,PASS,PASS,FAIL,False,0.4708122735914714
G1,14,157,PASS,PASS,PASS,FAIL,False,0.4655287639928245
G1,14,158,PASS,PASS,PASS,FAIL,False,0.46867122485676915
G1,14,159,PASS,PASS,PASS,FAIL,False,0.47476659405678456
G1,14,160,PASS,PASS,PASS,FAIL,False,0.4645177141430815
G1,14,161,PASS,PASS,PASS,FAIL,False,0.4680330856328305
G1,14,162,PASS,PASS,PASS,FAIL,False,0.46781077313761077
G1,14,163,PASS,PASS,PASS,FAIL,False,0.45850799955616095
G1,14,164,PASS,PASS,PASS,FAIL,False,0.46678864535126463
G1,14,165,PASS,PASS,PASS,FAIL,False,0.4575260688965893
G1,14,166,PASS,PASS,PASS,FAIL,False,0.4738434367859826
G1,14,167,PASS,PASS,PASS,FAIL,False,0.473442254720588
G1,14,168,PASS,PASS,PASS,FAIL,False,0.47344378353311356
G1,14,169,PASS,PASS,PASS,FAIL,False,0.4795418533996513
G1,14,170,PASS,PASS,PASS,FAIL,False,0.4741931603747037
G1,14,171,PASS,PASS,PASS,FAIL,False,0.46977251919043206
G1,14,172,PASS,PASS,PASS,FAIL,False,0.4751873497202307
G1,14,173,PASS,PASS,PASS,FAIL,False,0.4744440564835398
G1,14,174,PASS,PASS,PASS,FAIL,False,0.47757982572949953
G1,14,175,PASS,PASS,PASS,FAIL,False,0.47906320752617015
G1,14,176,PASS,PASS,PASS,FAIL,False,0.48090871120489775
G1,14,177,PASS,PASS,PASS,FAIL,False,0.4772956321863725
G1,14,178,PASS,PASS,PASS,FAIL,False,0.4730115886226067
G1,14,179,PASS,PASS,PASS,FAIL,False,0.4670203146284565
G1,14,180,PASS,PASS,PASS,FAIL,False,0.4703445215028239
G1,14,181,PASS,PASS,PASS,FAIL,False,0.4749342311739042
G1,14,182,PASS,PASS,PASS,FAIL,False,0.48023433766403356
G1,14,183,PASS,PASS,PASS,FAIL,False,0.47752469591107116
G1,14,184,PASS,PASS,PASS,FAIL,False,0.4844538834396538
G1,14,185,PASS,PASS,PASS,FAIL,False,0.4849187319923799
G1,14,186,PASS,PASS,PASS,FAIL,False,0.4864363781218598
G1,14,187,PASS,PASS,PASS,FAIL,False,0.4925188193424608
G1,14,188,PASS,PASS,PASS,FAIL,False,0.49057357683808633
G1,14,189,PASS,PASS,PASS,FAIL,False,0.4903347066341186
G1,14,190,PASS,PASS,PASS,FAIL,False,0.49613552491439894
G1,14,191,PASS,PASS,PASS,FAIL,False,0.4912279890309418
G1,14,192,PASS,PASS,PASS,FAIL,False,0.48944242964165396
G1,14,193,PASS,PASS,PASS,FAIL,False,0.48603324204501697
G1,14,194,PASS,PASS,PASS,FAIL,False,0.488687319065751
G1,14,195,PASS,PASS,PASS,FAIL,False,0.4936859469414546
G1,14,196,PASS,PASS,PASS,FAIL,False,0.48555889954522913
G1,14,197,PASS,PASS,PASS,FAIL,False,0.48453519643570164
G1,14,198,PASS,PASS,PASS,FAIL,False,0.484556636272543
G1,14,199,PASS,PASS,PASS,FAIL,False,0.49179211577927484
G1,14,200,PASS,PASS,PASS,FAIL,False,0.501946768000693
G1,15,1,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.41050290359955
G1,15,2,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2817672844545704
G1,15,3,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1720388065406588
G1,15,4,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1065463619533826
G1,15,5,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.06059363053481
G1,15,6,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0181537976985826
G1,15,7,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9721268305598796
G1,15,8,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.973989151385604
G1,15,9,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9447039155725001
G1,15,10,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8797103737243179
G1,15,11,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.88491768817509
G1,15,12,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9036766174996931
G1,15,13,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9143614705609397
G1,15,14,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9212893430871498
G1,15,15,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8924338159358507
G1,15,16,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9096245025813983
G1,15,17,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9262666224492182
G1,15,18,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9157594481038427
G1,15,19,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9027145831457557
G1,15,20,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9762364501340353
G1,15,21,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9198086077512682
G1,15,22,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9250626882412678
G1,15,23,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9900238203246658
G1,15,24,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9492935196986623
G1,15,25,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9153937039351951
G1,15,26,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9153430085462402
G1,15,27,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8905798988689095
G1,15,28,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8862737121360909
G1,15,29,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8510094602377245
G1,15,30,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8473074674890928
G1,15,31,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8583809392880932
G1,15,32,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8142311901669403
G1,15,33,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7690714053304004
G1,15,34,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7835580323197631
G1,15,35,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.739557669474638
G1,15,36,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7261016835412526
G1,15,37,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7334238735755378
G1,15,38,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6976371926479834
G1,15,39,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6612384022748865
G1,15,40,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6220901491495678
G1,15,41,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5920600017248188
G1,15,42,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5601000089201595
G1,15,43,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.554137010116811
G1,15,44,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.522759975358686
G1,15,45,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4998649240945021
G1,15,46,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4642564506009337
G1,15,47,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4581577129526688
G1,15,48,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4274540369064803
G1,15,49,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.39885764590572936
G1,15,50,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3899362914496407
G1,15,51,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.35370305876324104
G1,15,52,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3323555902680586
G1,15,53,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3248543703477118
G1,15,54,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3020437305026866
G1,15,55,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.29461203167959527
G1,15,56,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2655123148076133
G1,15,57,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.23570877604370022
G1,15,58,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.2203562977175162
G1,15,59,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.18295203341293798
G1,15,60,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.17544215513108918
G1,15,61,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.19062900971535823
G1,15,62,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.1659493532087113
G1,15,63,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.14698705539588652
G1,15,64,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.13232991861070476
G1,15,65,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.12601284456492334
G1,15,66,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.13825937509077457
G1,15,67,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.11929171139455685
G1,15,68,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.11339781952924843
G1,15,69,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.095567559814278
G1,15,70,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.09741243354661555
G1,15,71,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.08760212561953407
G1,15,72,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0671296836067583
G1,15,73,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0564842991994956
G1,15,74,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.05135972665675337
G1,15,75,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.04020400546049574
G1,15,76,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.027253232694581353
G1,15,77,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0324794060775373
G1,15,78,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.016198146450202566
G1,15,79,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.00801334723404512
G1,15,80,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.0014618255656586587
G1,15,81,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.007170571828813754
G1,15,82,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.011309786939013633
G1,15,83,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.012241334479422439
G1,15,84,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.028765811582144973
G1,15,85,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.047931643265596846
G1,15,86,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.06083537427331376
G1,15,87,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.07726799408195228
G1,15,88,PASS,PASS,FAIL,NOT_EVALUABLE,False,0.08876764758668321
G1,15,89,PASS,PASS,PASS,FAIL,False,0.10576391114453854
G1,15,90,PASS,PASS,PASS,FAIL,False,0.1116575078528057
G1,15,91,PASS,PASS,PASS,FAIL,False,0.11340995465887771
G1,15,92,PASS,PASS,PASS,FAIL,False,0.11465126444862284
G1,15,93,PASS,PASS,PASS,FAIL,False,0.10469519293532559
G1,15,94,PASS,PASS,PASS,FAIL,False,0.12860716460938204
G1,15,95,PASS,PASS,PASS,FAIL,False,0.1438965695478328
G1,15,96,PASS,PASS,PASS,FAIL,False,0.1532264128574603
G1,15,97,PASS,PASS,PASS,FAIL,False,0.16224679159973143
G1,15,98,PASS,PASS,PASS,FAIL,False,0.175719090830061
G1,15,99,PASS,PASS,PASS,FAIL,False,0.20032192826329676
G1,15,100,PASS,PASS,PASS,FAIL,False,0.18727639506355676
G1,15,101,PASS,PASS,PASS,FAIL,False,0.20961634319099443
G1,15,102,PASS,PASS,PASS,FAIL,False,0.2053277747261919
G1,15,103,PASS,PASS,PASS,FAIL,False,0.2215544173397851
G1,15,104,PASS,PASS,PASS,FAIL,False,0.22904816771808756
G1,15,105,PASS,PASS,PASS,FAIL,False,0.2341609176132351
G1,15,106,PASS,PASS,PASS,FAIL,False,0.25076006090535796
G1,15,107,PASS,PASS,PASS,FAIL,False,0.24692882413643313
G1,15,108,PASS,PASS,PASS,FAIL,False,0.26052971288854343
G1,15,109,PASS,PASS,PASS,FAIL,False,0.26111396405616805
G1,15,110,PASS,PASS,PASS,FAIL,False,0.2747752416415643
G1,15,111,PASS,PASS,PASS,FAIL,False,0.2695019282005898
G1,15,112,PASS,PASS,PASS,FAIL,False,0.2700470512185529
G1,15,113,PASS,PASS,PASS,FAIL,False,0.2785208049654876
G1,15,114,PASS,PASS,PASS,FAIL,False,0.28844408973940694
G1,15,115,PASS,PASS,PASS,FAIL,False,0.29266619664408966
G1,15,116,PASS,PASS,PASS,FAIL,False,0.2866780514333547
G1,15,117,PASS,PASS,PASS,FAIL,False,0.2862148531715526
G1,15,118,PASS,PASS,PASS,FAIL,False,0.29598951745691415
G1,15,119,PASS,PASS,PASS,FAIL,False,0.30645587308760613
G1,15,120,PASS,PASS,PASS,FAIL,False,0.3121954899125008
G1,15,121,PASS,PASS,PASS,FAIL,False,0.3105904240439328
G1,15,122,PASS,PASS,PASS,FAIL,False,0.3076560004933815
G1,15,123,PASS,PASS,PASS,FAIL,False,0.3213849474128685
G1,15,124,PASS,PASS,PASS,FAIL,False,0.3142255298084249
G1,15,125,PASS,PASS,PASS,FAIL,False,0.3175243513311674
G1,15,126,PASS,PASS,PASS,FAIL,False,0.313040555035627
G1,15,127,PASS,PASS,PASS,FAIL,False,0.3262762791990651
G1,15,128,PASS,PASS,PASS,FAIL,False,0.3329875717440932
G1,15,129,PASS,PASS,PASS,FAIL,False,0.342427911279959
G1,15,130,PASS,PASS,PASS,FAIL,False,0.34343457706739333
G1,15,131,PASS,PASS,PASS,FAIL,False,0.3428458499065362
G1,15,132,PASS,PASS,PASS,FAIL,False,0.3359362757558254
G1,15,133,PASS,PASS,PASS,FAIL,False,0.34540989863005345
G1,15,134,PASS,PASS,PASS,FAIL,False,0.3513744051785801
G1,15,135,PASS,PASS,PASS,FAIL,False,0.3546694579867977
G1,15,136,PASS,PASS,PASS,FAIL,False,0.3597114844733985
G1,15,137,PASS,PASS,PASS,FAIL,False,0.3531847519883219
G1,15,138,PASS,PASS,PASS,FAIL,False,0.36059092672547943
G1,15,139,PASS,PASS,PASS,FAIL,False,0.3586567448836997
G1,15,140,PASS,PASS,PASS,FAIL,False,0.37432438798433265
G1,15,141,PASS,PASS,PASS,FAIL,False,0.3782157848485911
G1,15,142,PASS,PASS,PASS,FAIL,False,0.374123958754092
G1,15,143,PASS,PASS,PASS,FAIL,False,0.3685265646652294
G1,15,144,PASS,PASS,PASS,FAIL,False,0.3699359302427875
G1,15,145,PASS,PASS,PASS,FAIL,False,0.3552859905736352
G1,15,146,PASS,PASS,PASS,FAIL,False,0.3618768371357989
G1,15,147,PASS,PASS,PASS,FAIL,False,0.35524534428996446
G1,15,148,PASS,PASS,PASS,FAIL,False,0.3704008926025226
G1,15,149,PASS,PASS,PASS,FAIL,False,0.37349191540277527
G1,15,150,PASS,PASS,PASS,FAIL,False,0.38143122188728573
G1,15,151,PASS,PASS,PASS,FAIL,False,0.37845091810620846
G1,15,152,PASS,PASS,PASS,FAIL,False,0.3670155386741223
G1,15,153,PASS,PASS,PASS,FAIL,False,0.3700065190957492
G1,15,154,PASS,PASS,PASS,FAIL,False,0.3792593703930055
G1,15,155,PASS,PASS,PASS,FAIL,False,0.3811110174318155
G1,15,156,PASS,PASS,PASS,FAIL,False,0.3778043871780945
G1,15,157,PASS,PASS,PASS,FAIL,False,0.3822015756581997
G1,15,158,PASS,PASS,PASS,FAIL,False,0.38495906491473997
G1,15,159,PASS,PASS,PASS,FAIL,False,0.38934200759051896
G1,15,160,PASS,PASS,PASS,FAIL,False,0.3805088808029071
G1,15,161,PASS,PASS,PASS,FAIL,False,0.3913981847272424
G1,15,162,PASS,PASS,PASS,FAIL,False,0.38725867589074137
G1,15,163,PASS,PASS,PASS,FAIL,False,0.3884271949607211
G1,15,164,PASS,PASS,PASS,FAIL,False,0.365846521149514
G1,15,165,PASS,PASS,PASS,FAIL,False,0.37578511761405753
G1,15,166,PASS,PASS,PASS,FAIL,False,0.38328061737402286
G1,15,167,PASS,PASS,PASS,FAIL,False,0.38194820869832047
G1,15,168,PASS,PASS,PASS,FAIL,False,0.39361724953247235
G1,15,169,PASS,PASS,PASS,FAIL,False,0.4016686309635885
G1,15,170,PASS,PASS,PASS,FAIL,False,0.39849738125507017
G1,15,171,PASS,PASS,PASS,FAIL,False,0.3917269767268735
G1,15,172,PASS,PASS,PASS,FAIL,False,0.4066050315573757
G1,15,173,PASS,PASS,PASS,FAIL,False,0.41831900566369995
G1,15,174,PASS,PASS,PASS,FAIL,False,0.4074507518934434
G1,15,175,PASS,PASS,PASS,FAIL,False,0.40933171108859046
G1,15,176,PASS,PASS,PASS,FAIL,False,0.4163609743134076
G1,15,177,PASS,PASS,PASS,FAIL,False,0.4141752267869172
G1,15,178,PASS,PASS,PASS,FAIL,False,0.4232774320387842
G1,15,179,PASS,PASS,PASS,FAIL,False,0.410610576895144
G1,15,180,PASS,PASS,PASS,FAIL,False,0.3758059489290374
G1,15,181,PASS,PASS,PASS,FAIL,False,0.418850431813915
G1,15,182,PASS,PASS,PASS,FAIL,False,0.41722536317603753
G1,15,183,PASS,PASS,PASS,FAIL,False,0.4142173759750164
G1,15,184,PASS,PASS,PASS,FAIL,False,0.4229761023945161
G1,15,185,PASS,PASS,PASS,FAIL,False,0.4009096195625864
G1,15,186,PASS,PASS,PASS,FAIL,False,0.4072872185302536
G1,15,187,PASS,PASS,PASS,FAIL,False,0.4087320999823204
G1,15,188,PASS,PASS,PASS,FAIL,False,0.41502778645055505
G1,15,189,PASS,PASS,PASS,FAIL,False,0.4191354080735563
G1,15,190,PASS,PASS,PASS,FAIL,False,0.42414153621192907
G1,15,191,PASS,PASS,PASS,FAIL,False,0.3999050839235958
G1,15,192,PASS,PASS,PASS,FAIL,False,0.4030316410231075
G1,15,193,PASS,PASS,PASS,FAIL,False,0.42425750689912434
G1,15,194,PASS,PASS,PASS,FAIL,False,0.4264146461027991
G1,15,195,PASS,PASS,PASS,FAIL,False,0.4370804464265041
G1,15,196,PASS,PASS,PASS,FAIL,False,0.43092371952950426
G1,15,197,PASS,PASS,PASS,FAIL,False,0.4326486839464643
G1,15,198,PASS,PASS,PASS,FAIL,False,0.4384394209083149
G1,15,199,PASS,PASS,PASS,FAIL,False,0.4247379798030675
G1,15,200,PASS,PASS,PASS,FAIL,False,0.4384757952792766
G2,11,1,PASS,PASS,FAIL,NOT_EVALUABLE,False,-95.47106533741929
G2,11,2,PASS,PASS,FAIL,NOT_EVALUABLE,False,-30.254367157495533
G2,11,3,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.527796880991037
G2,11,4,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.436096767782145
G2,11,5,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.3217011128315566
G2,11,6,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.2634784796756047
G2,11,7,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2153648967132735
G2,11,8,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1898765461626137
G2,11,9,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.4381688497889722
G2,11,10,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7826626926273468
G2,11,11,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.4024738505712966
G2,11,12,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.4472910996556574
G2,11,13,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.845323383454563
G2,11,14,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0756170750512792
G2,11,15,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1220593861159438
G2,11,16,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.569038682379249
G2,11,17,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1791782621114701
G2,11,18,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0148012124141093
G2,11,19,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.411206532066355
G2,11,20,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.172240849451725
G2,11,21,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.4806097484317315
G2,11,22,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2051248276800228
G2,11,23,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.3838691711399842
G2,11,24,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.134699491443831
G2,11,25,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.6113694951463677
G2,11,26,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.091133183599667
G2,11,27,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.027902904717297
G2,11,28,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.0841911752823576
G2,11,29,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.805643592275694
G2,11,30,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.0790603007030444
G2,11,31,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.064918317096533
G2,11,32,PASS,PASS,FAIL,NOT_EVALUABLE,False,-73.67153879667221
G2,11,33,PASS,PASS,FAIL,NOT_EVALUABLE,False,-18.541788615718964
G2,11,34,PASS,PASS,FAIL,NOT_EVALUABLE,False,-17.64737002599775
G2,11,35,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.252868205832675
G2,11,36,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.597524761857105
G2,11,37,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.277613933793609
G2,11,38,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.15549197470722
G2,11,39,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.55113156880049
G2,11,40,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.4045925246666027
G2,11,41,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.3002225396138343
G2,11,42,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.539632281757449
G2,11,43,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.6649811901186995
G2,11,44,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.218100212151862
G2,11,45,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.821579286283323
G2,11,46,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.741904116435654
G2,11,47,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.688155874675127
G2,11,48,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.1927966480231453
G2,11,49,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.8284284906949533
G2,11,50,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.9768831368827366
G2,11,51,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.435231298053485
G2,11,52,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.8041542322696746
G2,11,53,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.5217266958374096
G2,11,54,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.017676424663382
G2,11,55,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.6706455468921986
G2,11,56,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.645257913212982
G2,11,57,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.9438428621097215
G2,11,58,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.804636122307817
G2,11,59,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.975122758932351
G2,11,60,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.16579529095654
G2,11,61,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.747757295273495
G2,11,62,PASS,PASS,FAIL,NOT_EVALUABLE,False,-72.60084097960733
G2,11,63,PASS,PASS,FAIL,NOT_EVALUABLE,False,-13.959477208131789
G2,11,64,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.175276049984165
G2,11,65,PASS,PASS,FAIL,NOT_EVALUABLE,False,-11.212398201553937
G2,11,66,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.496709176825142
G2,11,67,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.340722125821687
G2,11,68,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.700066494624729
G2,11,69,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.521883869146027
G2,11,70,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.946697315521134
G2,11,71,PASS,PASS,FAIL,NOT_EVALUABLE,False,-19.78357122409219
G2,11,72,PASS,PASS,FAIL,NOT_EVALUABLE,False,-36.81545772187712
G2,11,73,PASS,PASS,FAIL,NOT_EVALUABLE,False,-52.242323959602146
G2,11,74,PASS,PASS,FAIL,NOT_EVALUABLE,False,-199.1105848442259
G2,11,75,PASS,PASS,FAIL,NOT_EVALUABLE,False,-28.840288510598267
G2,11,76,PASS,PASS,FAIL,NOT_EVALUABLE,False,-20.635828552647297
G2,11,77,PASS,PASS,FAIL,NOT_EVALUABLE,False,-18.594245765557346
G2,11,78,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.933885235439816
G2,11,79,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.862051502572081
G2,11,80,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.245190695201772
G2,11,81,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.6592349647770335
G2,11,82,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.6192465995511007
G2,11,83,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.930099337787219
G2,11,84,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.8590423167046581
G2,11,85,PASS,PASS,FAIL,NOT_EVALUABLE,False,-17.863830884260075
G2,11,86,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.606952103815887
G2,11,87,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.623902399594508
G2,11,88,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.8017994993643605
G2,11,89,PASS,PASS,FAIL,NOT_EVALUABLE,False,-34.535931026069086
G2,11,90,PASS,PASS,FAIL,NOT_EVALUABLE,False,-24.70013521693333
G2,11,91,PASS,PASS,FAIL,NOT_EVALUABLE,False,-8.996707338578391
G2,11,92,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.0899465974953633
G2,11,93,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.1330323840122807
G2,11,94,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.6873893002431037
G2,11,95,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.7257404773720575
G2,11,96,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.2248075748689256
G2,11,97,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.5241192863090545
G2,11,98,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.05522150035019
G2,11,99,PASS,PASS,FAIL,NOT_EVALUABLE,False,-31.705887522212095
G2,11,100,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.6908872405389217
G2,11,101,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.6324698599773533
G2,11,102,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0110905599486393
G2,11,103,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.5349170041643436
G2,11,104,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.6509346365815514
G2,11,105,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.9781180589918623
G2,11,106,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.6445078708165974
G2,11,107,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2079749930252932
G2,11,108,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2657375980486765
G2,11,109,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.259442091996906
G2,11,110,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.6197213257360095
G2,11,111,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.5794758770789494
G2,11,112,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.8908741276699557
G2,11,113,PASS,PASS,FAIL,NOT_EVALUABLE,False,-14.085540096495082
G2,11,114,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.02781929800207
G2,11,115,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.531965585435547
G2,11,116,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.9119632941860134
G2,11,117,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.6626630983479878
G2,11,118,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.4372849055316457
G2,11,119,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7718212880613775
G2,11,120,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.5253164580687004
G2,11,121,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.812355232307217
G2,11,122,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.149495523604553
G2,11,123,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.3693260816138384
G2,11,124,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.3965540319582477
G2,11,125,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.9096250661182155
G2,11,126,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.63200768618704
G2,11,127,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.451076015998526
G2,11,128,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.916865737902837
G2,11,129,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.08811501746217
G2,11,130,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.921685562512015
G2,11,131,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.071255895722704
G2,11,132,PASS,PASS,FAIL,NOT_EVALUABLE,False,-11.773180526721891
G2,11,133,PASS,PASS,FAIL,NOT_EVALUABLE,False,-27.565730926315705
G2,11,134,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.358672802478319
G2,11,135,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.455156425407785
G2,11,136,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.500527170567624
G2,11,137,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.837522788897234
G2,11,138,PASS,PASS,FAIL,NOT_EVALUABLE,False,-42.159003603344594
G2,11,139,PASS,PASS,FAIL,NOT_EVALUABLE,False,-11.358095430438611
G2,11,140,PASS,PASS,FAIL,NOT_EVALUABLE,False,-15.855112775284116
G2,11,141,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.112386330366427
G2,11,142,PASS,PASS,FAIL,NOT_EVALUABLE,False,-65.73291914136558
G2,11,143,PASS,PASS,FAIL,NOT_EVALUABLE,False,-76.65744758392536
G2,11,144,PASS,PASS,FAIL,NOT_EVALUABLE,False,-54.586243810863465
G2,11,145,PASS,PASS,FAIL,NOT_EVALUABLE,False,-54.58802400081969
G2,11,146,PASS,PASS,FAIL,NOT_EVALUABLE,False,-28.197703873949642
G2,11,147,PASS,PASS,FAIL,NOT_EVALUABLE,False,-45.54571677320005
G2,11,148,PASS,PASS,FAIL,NOT_EVALUABLE,False,-20.17266992512765
G2,11,149,PASS,PASS,FAIL,NOT_EVALUABLE,False,-16.898708818075274
G2,11,150,PASS,PASS,FAIL,NOT_EVALUABLE,False,-17.046564990957737
G2,11,151,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.8268590302734715
G2,11,152,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.14341264524572
G2,11,153,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.6035118615943054
G2,11,154,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.036690016579324
G2,11,155,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.446825779022759
G2,11,156,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.7971876373785705
G2,11,157,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.656788585678173
G2,11,158,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.3709401263614525
G2,11,159,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.655124422952183
G2,11,160,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.0750864420760973
G2,11,161,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1649965524064698
G2,11,162,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.862941334274323
G2,11,163,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2156480623446577
G2,11,164,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9193871545707655
G2,11,165,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5740934118590277
G2,11,166,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.7820308447491513
G2,11,167,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.855495340717368
G2,11,168,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6522618939670899
G2,11,169,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7393128175861003
G2,11,170,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8298481043208705
G2,11,171,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0065390609983496
G2,11,172,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1826972922861394
G2,11,173,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.391794228430097
G2,11,174,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.844895140861178
G2,11,175,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.3558981102038845
G2,11,176,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0940539061257413
G2,11,177,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.686572623293721
G2,11,178,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.9000143481581966
G2,11,179,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.202000172488226
G2,11,180,PASS,PASS,FAIL,NOT_EVALUABLE,False,-118.56596186504353
G2,11,181,PASS,PASS,FAIL,NOT_EVALUABLE,False,-28.116707118721404
G2,11,182,PASS,PASS,FAIL,NOT_EVALUABLE,False,-24.534823199597266
G2,11,183,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.222254358820401
G2,11,184,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.475259683213912
G2,11,185,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.8244674153484457
G2,11,186,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.167554065281456
G2,11,187,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7104772773496713
G2,11,188,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.3911155875839922
G2,11,189,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.8866588263460446
G2,11,190,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0957584019710667
G2,11,191,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.842924076784867
G2,11,192,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.187841337545514
G2,11,193,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7966131859382681
G2,11,194,PASS,PASS,FAIL,NOT_EVALUABLE,False,-20.136681725125648
G2,11,195,PASS,PASS,FAIL,NOT_EVALUABLE,False,-11.932119989597124
G2,11,196,PASS,PASS,FAIL,NOT_EVALUABLE,False,-14.245851069188493
G2,11,197,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.8691553940273677
G2,11,198,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.4892500942433022
G2,11,199,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2604861361318584
G2,11,200,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.961357103464837
G2,12,1,PASS,PASS,FAIL,NOT_EVALUABLE,False,-54.57824446922091
G2,12,2,PASS,PASS,FAIL,NOT_EVALUABLE,False,-26.35923292490034
G2,12,3,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.445180744177007
G2,12,4,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.2750888930513646
G2,12,5,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.9039760309993197
G2,12,6,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1871842482631236
G2,12,7,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9964323887628075
G2,12,8,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0263850552968319
G2,12,9,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.642644080662298
G2,12,10,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8892843387591722
G2,12,11,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1389184350522181
G2,12,12,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0000043618796268
G2,12,13,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9880070586968328
G2,12,14,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1123494853827545
G2,12,15,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.133847763258065
G2,12,16,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.879156128177299
G2,12,17,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.660970575431822
G2,12,18,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7030727016828768
G2,12,19,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.008580921876828
G2,12,20,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.8699489146553576
G2,12,21,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.5757175039123856
G2,12,22,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.0767597416822703
G2,12,23,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.534729107832105
G2,12,24,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.333518991543051
G2,12,25,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.2427204018400664
G2,12,26,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.0169984515519226
G2,12,27,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.361133837476724
G2,12,28,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.5440979232832994
G2,12,29,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.433976125016896
G2,12,30,PASS,PASS,FAIL,NOT_EVALUABLE,False,-18.869395143355334
G2,12,31,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.656033790709994
G2,12,32,PASS,PASS,FAIL,NOT_EVALUABLE,False,-21.744456961163902
G2,12,33,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.927816580594336
G2,12,34,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.564980845267388
G2,12,35,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.503484076700632
G2,12,36,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.7539191806211925
G2,12,37,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.246093163076546
G2,12,38,PASS,PASS,FAIL,NOT_EVALUABLE,False,-13.581700514426128
G2,12,39,PASS,PASS,FAIL,NOT_EVALUABLE,False,-36.79173527409597
G2,12,40,PASS,PASS,FAIL,NOT_EVALUABLE,False,-15.571417038399368
G2,12,41,PASS,PASS,FAIL,NOT_EVALUABLE,False,-15.845641071817013
G2,12,42,PASS,PASS,FAIL,NOT_EVALUABLE,False,-69.16753367738087
G2,12,43,PASS,PASS,FAIL,NOT_EVALUABLE,False,-25.165005911810344
G2,12,44,PASS,PASS,FAIL,NOT_EVALUABLE,False,-16.535640504897188
G2,12,45,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.230355685156649
G2,12,46,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.2845720039431336
G2,12,47,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.003780186837587
G2,12,48,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.8016139830684392
G2,12,49,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.5728029411234363
G2,12,50,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.9772668009381658
G2,12,51,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.108291318301353
G2,12,52,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.779497497513905
G2,12,53,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.1259167467630045
G2,12,54,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.097633776337788
G2,12,55,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.387309680557921
G2,12,56,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.38092309779705
G2,12,57,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.206844510946385
G2,12,58,PASS,PASS,FAIL,NOT_EVALUABLE,False,-22.893385515714236
G2,12,59,PASS,PASS,FAIL,NOT_EVALUABLE,False,-30.35491589799904
G2,12,60,PASS,PASS,FAIL,NOT_EVALUABLE,False,-71.66295394120426
G2,12,61,PASS,PASS,FAIL,NOT_EVALUABLE,False,-29.74466968871025
G2,12,62,PASS,PASS,FAIL,NOT_EVALUABLE,False,-47.3907398363575
G2,12,63,PASS,PASS,FAIL,NOT_EVALUABLE,False,-125.36369198497817
G2,12,64,PASS,PASS,FAIL,NOT_EVALUABLE,False,-83.94541478281167
G2,12,65,PASS,PASS,FAIL,NOT_EVALUABLE,False,-33.38682887316225
G2,12,66,PASS,PASS,FAIL,NOT_EVALUABLE,False,-47.218448324167795
G2,12,67,PASS,PASS,FAIL,NOT_EVALUABLE,False,-19.189670951795843
G2,12,68,PASS,PASS,FAIL,NOT_EVALUABLE,False,-51.4513796324093
G2,12,69,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.831546200508404
G2,12,70,PASS,PASS,FAIL,NOT_EVALUABLE,False,-23.407359700219374
G2,12,71,PASS,PASS,FAIL,NOT_EVALUABLE,False,-25.19638783633122
G2,12,72,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.604644498506853
G2,12,73,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.388503285907244
G2,12,74,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.120747781862332
G2,12,75,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.8158157921638742
G2,12,76,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.686466180041302
G2,12,77,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.818472916467372
G2,12,78,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.065462172697534
G2,12,79,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.533564961763309
G2,12,80,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.4954086223716905
G2,12,81,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.3739430975338225
G2,12,82,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.834991444676337
G2,12,83,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.786819387390356
G2,12,84,PASS,PASS,FAIL,NOT_EVALUABLE,False,-11.349246729612473
G2,12,85,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.1503524190486125
G2,12,86,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.456977371424176
G2,12,87,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.0996523406238365
G2,12,88,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.209852478131444
G2,12,89,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.4948087936224312
G2,12,90,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.731421449476922
G2,12,91,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.8301814488890091
G2,12,92,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.6956525202825903
G2,12,93,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7206201223760402
G2,12,94,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.548351490307069
G2,12,95,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.6308511060001178
G2,12,96,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.342333854316437
G2,12,97,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.416100770353668
G2,12,98,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7364930278175637
G2,12,99,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7261558370026742
G2,12,100,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.140777267759033
G2,12,101,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.706208880370627
G2,12,102,PASS,PASS,FAIL,NOT_EVALUABLE,False,-20.300724578376546
G2,12,103,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.73023364054787
G2,12,104,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.702847862456552
G2,12,105,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.5676958017015536
G2,12,106,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.6324674840594344
G2,12,107,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.103382337527323
G2,12,108,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.1711399934169426
G2,12,109,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.12013057061287
G2,12,110,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.799429143865677
G2,12,111,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7920020591461028
G2,12,112,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.2708004955275802
G2,12,113,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.116934422685588
G2,12,114,PASS,PASS,FAIL,NOT_EVALUABLE,False,-20.266636174984985
G2,12,115,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.6036969861236816
G2,12,116,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.2632558604219217
G2,12,117,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.3033604053485934
G2,12,118,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7688990815686094
G2,12,119,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7566162605226459
G2,12,120,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.431986532879077
G2,12,121,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.165865386428127
G2,12,122,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.4998465372676
G2,12,123,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1405493155305466
G2,12,124,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.6730791402054117
G2,12,125,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0591777672944431
G2,12,126,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.1355596019237604
G2,12,127,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.208182495440664
G2,12,128,PASS,PASS,FAIL,NOT_EVALUABLE,False,-15.682023579950243
G2,12,129,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.420067978035947
G2,12,130,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.91600027107307
G2,12,131,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.0753985782198927
G2,12,132,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.487946344405902
G2,12,133,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.636347730632314
G2,12,134,PASS,PASS,FAIL,NOT_EVALUABLE,False,-8.059713355042264
G2,12,135,PASS,PASS,FAIL,NOT_EVALUABLE,False,-32.353601659803054
G2,12,136,PASS,PASS,FAIL,NOT_EVALUABLE,False,-125.80590333381342
G2,12,137,PASS,PASS,FAIL,NOT_EVALUABLE,False,-79.73115670274669
G2,12,138,PASS,PASS,FAIL,NOT_EVALUABLE,False,-33.58418033931225
G2,12,139,PASS,PASS,FAIL,NOT_EVALUABLE,False,-15.477193035542424
G2,12,140,PASS,PASS,FAIL,NOT_EVALUABLE,False,-11.847710887796346
G2,12,141,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.34545160552077
G2,12,142,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.223280675042282
G2,12,143,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.084917207104439
G2,12,144,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.5241713262522545
G2,12,145,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.1443348988225743
G2,12,146,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.8441671400130075
G2,12,147,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.526132140889422
G2,12,148,PASS,PASS,FAIL,NOT_EVALUABLE,False,-18.759204161680405
G2,12,149,PASS,PASS,FAIL,NOT_EVALUABLE,False,-16.308094572225524
G2,12,150,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.193287011367552
G2,12,151,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.545750969635033
G2,12,152,PASS,PASS,FAIL,NOT_EVALUABLE,False,-19.485476485414868
G2,12,153,PASS,PASS,FAIL,NOT_EVALUABLE,False,-30.9827278018026
G2,12,154,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.4316763441572515
G2,12,155,PASS,PASS,FAIL,NOT_EVALUABLE,False,-15.458696097237784
G2,12,156,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.0723931437486485
G2,12,157,PASS,PASS,FAIL,NOT_EVALUABLE,False,-11.343432244217956
G2,12,158,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.8935111345617766
G2,12,159,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.1716201738960157
G2,12,160,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.6627262870458543
G2,12,161,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8753572895461128
G2,12,162,PASS,PASS,FAIL,NOT_EVALUABLE,False,-16.160061242319596
G2,12,163,PASS,PASS,FAIL,NOT_EVALUABLE,False,-220.7863494836793
G2,12,164,PASS,PASS,FAIL,NOT_EVALUABLE,False,-552.9340855598964
G2,12,165,PASS,PASS,FAIL,NOT_EVALUABLE,False,-159.98375823828863
G2,12,166,PASS,PASS,FAIL,NOT_EVALUABLE,False,-54.066728069548184
G2,12,167,PASS,PASS,FAIL,NOT_EVALUABLE,False,-24.882356872216658
G2,12,168,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.227886951873203
G2,12,169,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.057317851603347
G2,12,170,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.18940367141187
G2,12,171,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.9612308298491006
G2,12,172,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.8230697130995086
G2,12,173,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.330133098718615
G2,12,174,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7718211090720912
G2,12,175,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0822725133012487
G2,12,176,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8963853590468156
G2,12,177,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5622660651517477
G2,12,178,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.8617947231775087
G2,12,179,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7304258039739757
G2,12,180,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1596228366270598
G2,12,181,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7202994057781646
G2,12,182,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5365954727287714
G2,12,183,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.49131447677363926
G2,12,184,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5388667487170942
G2,12,185,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7424296762422746
G2,12,186,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9461895590310898
G2,12,187,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9798439756075097
G2,12,188,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9949456847581735
G2,12,189,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9945559571016243
G2,12,190,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.6764223491169288
G2,12,191,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8918413829772858
G2,12,192,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.6316657074656615
G2,12,193,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.6749370178281189
G2,12,194,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.29773183866518
G2,12,195,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1196528339952745
G2,12,196,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8371906687028317
G2,12,197,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.790073300578386
G2,12,198,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8438447072923709
G2,12,199,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.019187160055516
G2,12,200,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7265607295323635
G2,13,1,PASS,PASS,FAIL,NOT_EVALUABLE,False,-17.936199171381148
G2,13,2,PASS,PASS,FAIL,NOT_EVALUABLE,False,-15.13212798667018
G2,13,3,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.104072933857263
G2,13,4,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.4688458818362156
G2,13,5,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.3548850561327934
G2,13,6,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2281425491661664
G2,13,7,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1628367111434272
G2,13,8,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8312262011253131
G2,13,9,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8738965163923307
G2,13,10,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1023843987119317
G2,13,11,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9138686553333542
G2,13,12,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2768705803928855
G2,13,13,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.983821253553268
G2,13,14,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8696187047379835
G2,13,15,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.494795903529294
G2,13,16,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.4485488182660138
G2,13,17,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.884415806934061
G2,13,18,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.5445359377881953
G2,13,19,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.2884722389391485
G2,13,20,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.836914838000037
G2,13,21,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.9103048937908884
G2,13,22,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7589109677152175
G2,13,23,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.205691572198649
G2,13,24,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.376649479439405
G2,13,25,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.9772011975829238
G2,13,26,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.798126696613728
G2,13,27,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.003803871346876
G2,13,28,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.789216049506024
G2,13,29,PASS,PASS,FAIL,NOT_EVALUABLE,False,-8.05750623890835
G2,13,30,PASS,PASS,FAIL,NOT_EVALUABLE,False,-23.15459335414139
G2,13,31,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.682661994050317
G2,13,32,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.8564699733207415
G2,13,33,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.611278316162917
G2,13,34,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.7788380947602667
G2,13,35,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.7105240724011
G2,13,36,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.102000828505248
G2,13,37,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.517798458967445
G2,13,38,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.909674952567783
G2,13,39,PASS,PASS,FAIL,NOT_EVALUABLE,False,-13.923406300062222
G2,13,40,PASS,PASS,FAIL,NOT_EVALUABLE,False,-23.97465532815692
G2,13,41,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.798885320634886
G2,13,42,PASS,PASS,FAIL,NOT_EVALUABLE,False,-30.991941271792363
G2,13,43,PASS,PASS,FAIL,NOT_EVALUABLE,False,-23.278640843189134
G2,13,44,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.794960643294314
G2,13,45,PASS,PASS,FAIL,NOT_EVALUABLE,False,-8.555947974857364
G2,13,46,PASS,PASS,FAIL,NOT_EVALUABLE,False,-8.655433641938593
G2,13,47,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.6816119867605845
G2,13,48,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.415561262586345
G2,13,49,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.437740972956412
G2,13,50,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.0991855959399013
G2,13,51,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.654465354736172
G2,13,52,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.9159224794144842
G2,13,53,PASS,PASS,FAIL,NOT_EVALUABLE,False,-14.578262722956001
G2,13,54,PASS,PASS,FAIL,NOT_EVALUABLE,False,-11.544270694893203
G2,13,55,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.55504460013119
G2,13,56,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.384964255046252
G2,13,57,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.749857508093816
G2,13,58,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.9379994040983854
G2,13,59,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.6784778780054657
G2,13,60,PASS,PASS,FAIL,NOT_EVALUABLE,False,-16.260629317557957
G2,13,61,PASS,PASS,FAIL,NOT_EVALUABLE,False,-53.44691225117676
G2,13,62,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.723379701179919
G2,13,63,PASS,PASS,FAIL,NOT_EVALUABLE,False,-17.822192222206123
G2,13,64,PASS,PASS,FAIL,NOT_EVALUABLE,False,-13.524090833564705
G2,13,65,PASS,PASS,FAIL,NOT_EVALUABLE,False,-19.214057857972225
G2,13,66,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.053285792126831
G2,13,67,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.3018615182658646
G2,13,68,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.6701726882821943
G2,13,69,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.240165976374383
G2,13,70,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.8637304151231078
G2,13,71,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.7327798799910212
G2,13,72,PASS,PASS,FAIL,NOT_EVALUABLE,False,-8.483954413602422
G2,13,73,PASS,PASS,FAIL,NOT_EVALUABLE,False,-138.5745595117732
G2,13,74,PASS,PASS,FAIL,NOT_EVALUABLE,False,-62.481880410911806
G2,13,75,PASS,PASS,FAIL,NOT_EVALUABLE,False,-44.141393009622504
G2,13,76,PASS,PASS,FAIL,NOT_EVALUABLE,False,-23.498341232465457
G2,13,77,PASS,PASS,FAIL,NOT_EVALUABLE,False,-16.324710496412553
G2,13,78,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.739690411651949
G2,13,79,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.808237400931382
G2,13,80,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.720217777556142
G2,13,81,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.494652930563602
G2,13,82,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.178623832675968
G2,13,83,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.288221258240862
G2,13,84,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.0107395651947746
G2,13,85,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.3115216433587515
G2,13,86,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.8287707294062758
G2,13,87,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.6861404684641164
G2,13,88,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1670137198157615
G2,13,89,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0848376437430365
G2,13,90,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.11895565108098
G2,13,91,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1332967543960346
G2,13,92,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.157325499584187
G2,13,93,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7761180224277209
G2,13,94,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.404575401514158
G2,13,95,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.8719800378476155
G2,13,96,PASS,PASS,FAIL,NOT_EVALUABLE,False,-32.90647195361267
G2,13,97,PASS,PASS,FAIL,NOT_EVALUABLE,False,-21.994359817648526
G2,13,98,PASS,PASS,FAIL,NOT_EVALUABLE,False,-67.40823018887384
G2,13,99,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.443074923352118
G2,13,100,PASS,PASS,FAIL,NOT_EVALUABLE,False,-15.100312579640391
G2,13,101,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.193970720064308
G2,13,102,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.1931425599612955
G2,13,103,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0269626048464349
G2,13,104,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.1790885175761714
G2,13,105,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7664231938061952
G2,13,106,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2106581943957218
G2,13,107,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1997151892670987
G2,13,108,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.924983000113764
G2,13,109,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9045196507458917
G2,13,110,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.5374065347968622
G2,13,111,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.110161073127466
G2,13,112,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2601205077719784
G2,13,113,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.61883559343881
G2,13,114,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.5605024165631054
G2,13,115,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.3992329951170346
G2,13,116,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.782873908068008
G2,13,117,PASS,PASS,FAIL,NOT_EVALUABLE,False,-23.491607635337566
G2,13,118,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.4929336216434814
G2,13,119,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.586342897055024
G2,13,120,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.06898713342502
G2,13,121,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.947055845745675
G2,13,122,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.338092248088965
G2,13,123,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2074081540535655
G2,13,124,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.441918832895616
G2,13,125,PASS,PASS,FAIL,NOT_EVALUABLE,False,-8.520036742081396
G2,13,126,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.3024095884852045
G2,13,127,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.079413640886468
G2,13,128,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.054624752324843
G2,13,129,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.613221909390342
G2,13,130,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.0004565487097525
G2,13,131,PASS,PASS,FAIL,NOT_EVALUABLE,False,-37.99531948419583
G2,13,132,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.34421141024337
G2,13,133,PASS,PASS,FAIL,NOT_EVALUABLE,False,-18.977225970792762
G2,13,134,PASS,PASS,FAIL,NOT_EVALUABLE,False,-16.55405494512876
G2,13,135,PASS,PASS,FAIL,NOT_EVALUABLE,False,-32.747868294841716
G2,13,136,PASS,PASS,FAIL,NOT_EVALUABLE,False,-251.38608906174707
G2,13,137,PASS,PASS,FAIL,NOT_EVALUABLE,False,-37.75006088691702
G2,13,138,PASS,PASS,FAIL,NOT_EVALUABLE,False,-19.557678625597962
G2,13,139,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.184397032534847
G2,13,140,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.652289581190332
G2,13,141,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.801153947067123
G2,13,142,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.709036515862017
G2,13,143,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.7000077270492886
G2,13,144,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.659243168860137
G2,13,145,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.629793849400917
G2,13,146,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6841093589041154
G2,13,147,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.49014275978204025
G2,13,148,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7985148937898079
G2,13,149,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2938375836709013
G2,13,150,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1699578977215865
G2,13,151,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9672616839127657
G2,13,152,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.3537869029192646
G2,13,153,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.092895689296556
G2,13,154,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7742441686637256
G2,13,155,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7280385177959026
G2,13,156,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6109258449223334
G2,13,157,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4086484946271798
G2,13,158,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7883802050789186
G2,13,159,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4635324344096745
G2,13,160,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.3398540656703626
G2,13,161,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5334593760876556
G2,13,162,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0392965695802179
G2,13,163,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.3047676011491074
G2,13,164,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.2967711270761715
G2,13,165,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.917207653901179
G2,13,166,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.383444039245636
G2,13,167,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.196538453567456
G2,13,168,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.8080442645148045
G2,13,169,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.490592862074613
G2,13,170,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2751669902567535
G2,13,171,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7245170181443878
G2,13,172,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.3710475689582924
G2,13,173,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.3493987889089
G2,13,174,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.48632441856254
G2,13,175,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.5483904367908967
G2,13,176,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.1862376985314578
G2,13,177,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.683948740993266
G2,13,178,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.6569452117315646
G2,13,179,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.346646282918087
G2,13,180,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1916840314728447
G2,13,181,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5051981159587224
G2,13,182,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5775662103873551
G2,13,183,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.646255719008261
G2,13,184,PASS,PASS,FAIL,NOT_EVALUABLE,False,-42.49401144336092
G2,13,185,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.217723845590243
G2,13,186,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.847726651795414
G2,13,187,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.508778281220911
G2,13,188,PASS,PASS,FAIL,NOT_EVALUABLE,False,-17.17914022915581
G2,13,189,PASS,PASS,FAIL,NOT_EVALUABLE,False,-74.00971801756224
G2,13,190,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.179090164882155
G2,13,191,PASS,PASS,FAIL,NOT_EVALUABLE,False,-50.82763865473596
G2,13,192,PASS,PASS,FAIL,NOT_EVALUABLE,False,-16.631016087345166
G2,13,193,PASS,PASS,FAIL,NOT_EVALUABLE,False,-14.578663611304428
G2,13,194,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.954526813018264
G2,13,195,PASS,PASS,FAIL,NOT_EVALUABLE,False,-13.405203635724595
G2,13,196,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.105490729917325
G2,13,197,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.046342788902423
G2,13,198,PASS,PASS,FAIL,NOT_EVALUABLE,False,-11.417957751464193
G2,13,199,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.168355823330371
G2,13,200,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.41588857369833
G2,14,1,PASS,PASS,FAIL,NOT_EVALUABLE,False,-66.78801492364619
G2,14,2,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.972574273616852
G2,14,3,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.291777755779519
G2,14,4,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.365409151518749
G2,14,5,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.5886627943876008
G2,14,6,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0057692579635442
G2,14,7,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.815888077114356
G2,14,8,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8493802784048095
G2,14,9,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7645394257579949
G2,14,10,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7474647655592865
G2,14,11,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6040713314927868
G2,14,12,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8192335161715862
G2,14,13,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8731533594219347
G2,14,14,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6553841554282005
G2,14,15,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.117485287447074
G2,14,16,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0418018852154929
G2,14,17,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9532763107240516
G2,14,18,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.8531205609120343
G2,14,19,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.427848317989471
G2,14,20,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1726876861686941
G2,14,21,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.322710336019413
G2,14,22,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2582357187065072
G2,14,23,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.1428451493731466
G2,14,24,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.4763323172194225
G2,14,25,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.5948488882170997
G2,14,26,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.4137089804817347
G2,14,27,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.9670809043832058
G2,14,28,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.728938534747524
G2,14,29,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.8256995866833208
G2,14,30,PASS,PASS,FAIL,NOT_EVALUABLE,False,-18.151476989815386
G2,14,31,PASS,PASS,FAIL,NOT_EVALUABLE,False,-20.825074556584266
G2,14,32,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.921174310465322
G2,14,33,PASS,PASS,FAIL,NOT_EVALUABLE,False,-13.173448177422854
G2,14,34,PASS,PASS,FAIL,NOT_EVALUABLE,False,-13.992010330646266
G2,14,35,PASS,PASS,FAIL,NOT_EVALUABLE,False,-36.89725702232006
G2,14,36,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.978707773801771
G2,14,37,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.855195404064517
G2,14,38,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.077125625475063
G2,14,39,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.997133311615612
G2,14,40,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.5688050356948575
G2,14,41,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.367804923424118
G2,14,42,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.180858763676018
G2,14,43,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.261865926710673
G2,14,44,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.238291693630741
G2,14,45,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2555432768315127
G2,14,46,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.404910652845172
G2,14,47,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.4513762288988725
G2,14,48,PASS,PASS,FAIL,NOT_EVALUABLE,False,-17.28128240593319
G2,14,49,PASS,PASS,FAIL,NOT_EVALUABLE,False,-21.109423354008047
G2,14,50,PASS,PASS,FAIL,NOT_EVALUABLE,False,-21.991782427379764
G2,14,51,PASS,PASS,FAIL,NOT_EVALUABLE,False,-13.971368233024375
G2,14,52,PASS,PASS,FAIL,NOT_EVALUABLE,False,-16.14233619186796
G2,14,53,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.4054669699827285
G2,14,54,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.2670032099123354
G2,14,55,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.0893318390950277
G2,14,56,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.113087491410299
G2,14,57,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.661537503911288
G2,14,58,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.4133734058064307
G2,14,59,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2512421253945418
G2,14,60,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.192936696171212
G2,14,61,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.1343160370822125
G2,14,62,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.015428528042934
G2,14,63,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.6219501246585364
G2,14,64,PASS,PASS,FAIL,NOT_EVALUABLE,False,-89.42050573489259
G2,14,65,PASS,PASS,FAIL,NOT_EVALUABLE,False,-20.257681146394425
G2,14,66,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.823492447864895
G2,14,67,PASS,PASS,FAIL,NOT_EVALUABLE,False,-39.17535388067314
G2,14,68,PASS,PASS,FAIL,NOT_EVALUABLE,False,-56.77701415063039
G2,14,69,PASS,PASS,FAIL,NOT_EVALUABLE,False,-38.35418386089999
G2,14,70,PASS,PASS,FAIL,NOT_EVALUABLE,False,-22.229845072229523
G2,14,71,PASS,PASS,FAIL,NOT_EVALUABLE,False,-18.293959541336307
G2,14,72,PASS,PASS,FAIL,NOT_EVALUABLE,False,-109.62860200527157
G2,14,73,PASS,PASS,FAIL,NOT_EVALUABLE,False,-49.865429280000704
G2,14,74,PASS,PASS,FAIL,NOT_EVALUABLE,False,-124.39353698389118
G2,14,75,PASS,PASS,FAIL,NOT_EVALUABLE,False,-45.22558777329337
G2,14,76,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.23959701027681
G2,14,77,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.3435051879011306
G2,14,78,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.0883287730465083
G2,14,79,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.4759615971292748
G2,14,80,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1184567049169432
G2,14,81,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.5891230458441679
G2,14,82,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1226615046961603
G2,14,83,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1217793879812032
G2,14,84,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9818089597774062
G2,14,85,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7902733561420554
G2,14,86,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9695743034796924
G2,14,87,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.145199463861074
G2,14,88,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.166683790521356
G2,14,89,PASS,PASS,FAIL,NOT_EVALUABLE,False,-8.191368115562662
G2,14,90,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.9575879773646037
G2,14,91,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7909606705708601
G2,14,92,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.606766012723169
G2,14,93,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6011349840403972
G2,14,94,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5706433334401593
G2,14,95,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7161982080750375
G2,14,96,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8978810993732596
G2,14,97,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.5458951774714893
G2,14,98,PASS,PASS,FAIL,NOT_EVALUABLE,False,-11.216549782669775
G2,14,99,PASS,PASS,FAIL,NOT_EVALUABLE,False,-17.05615588910207
G2,14,100,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.31672173441182
G2,14,101,PASS,PASS,FAIL,NOT_EVALUABLE,False,-8.579250368777657
G2,14,102,PASS,PASS,FAIL,NOT_EVALUABLE,False,-20.923991357145617
G2,14,103,PASS,PASS,FAIL,NOT_EVALUABLE,False,-24.327685800205966
G2,14,104,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.9601475134763988
G2,14,105,PASS,PASS,FAIL,NOT_EVALUABLE,False,-14.688250026122754
G2,14,106,PASS,PASS,FAIL,NOT_EVALUABLE,False,-14.442316748981431
G2,14,107,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.900819325508278
G2,14,108,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9570097302243064
G2,14,109,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8570929398784675
G2,14,110,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9302718059016994
G2,14,111,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.876203153235507
G2,14,112,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.0457052654436603
G2,14,113,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2099487191538052
G2,14,114,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.112115165027197
G2,14,115,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.469865612357347
G2,14,116,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.663541991912503
G2,14,117,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2677145068923652
G2,14,118,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7043989564240625
G2,14,119,PASS,PASS,FAIL,NOT_EVALUABLE,False,-42.362776651690695
G2,14,120,PASS,PASS,FAIL,NOT_EVALUABLE,False,-277.14966078478767
G2,14,121,PASS,PASS,FAIL,NOT_EVALUABLE,False,-31.250681374062964
G2,14,122,PASS,PASS,FAIL,NOT_EVALUABLE,False,-13.834910226120742
G2,14,123,PASS,PASS,FAIL,NOT_EVALUABLE,False,-13.916854841809982
G2,14,124,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.76635637260559
G2,14,125,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.3339333541053513
G2,14,126,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.5693333286213904
G2,14,127,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.852917670803338
G2,14,128,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7304526281679466
G2,14,129,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8362994002965334
G2,14,130,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8862064717409082
G2,14,131,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0697314716808366
G2,14,132,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.362816334757178
G2,14,133,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7917077753249324
G2,14,134,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.31675624758003207
G2,14,135,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5601842027933379
G2,14,136,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.735636835491644
G2,14,137,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.7408786500190514
G2,14,138,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.701221088639025
G2,14,139,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.8651580945628896
G2,14,140,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.673934612528319
G2,14,141,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.2689870077306384
G2,14,142,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.328481727000296
G2,14,143,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.19372602124283
G2,14,144,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.011521834144495
G2,14,145,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.605052916259169
G2,14,146,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.193580380646843
G2,14,147,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.356908364307552
G2,14,148,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.568094065338504
G2,14,149,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.3487812342370908
G2,14,150,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.5290121996742325
G2,14,151,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6551128438895131
G2,14,152,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.0299898631368256
G2,14,153,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2821444165344933
G2,14,154,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.1820360846430806
G2,14,155,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.6425223295578086
G2,14,156,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.9552502304826738
G2,14,157,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7826850752817205
G2,14,158,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4312925960509473
G2,14,159,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.6448619984522073
G2,14,160,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.49248069722458565
G2,14,161,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1607739991367034
G2,14,162,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.217387853963328
G2,14,163,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.0073440806991103
G2,14,164,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.296394828987414
G2,14,165,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.814616024825871
G2,14,166,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.4283002141651715
G2,14,167,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0405553386549884
G2,14,168,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.1263971801713932
G2,14,169,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.612709938805559
G2,14,170,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.4494285744125595
G2,14,171,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.9739980337766934
G2,14,172,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.7071970543868695
G2,14,173,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.4519591663161484
G2,14,174,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.474933866433711
G2,14,175,PASS,PASS,FAIL,NOT_EVALUABLE,False,-21.51983303011674
G2,14,176,PASS,PASS,FAIL,NOT_EVALUABLE,False,-45.43924942056455
G2,14,177,PASS,PASS,FAIL,NOT_EVALUABLE,False,-13.364496804915937
G2,14,178,PASS,PASS,FAIL,NOT_EVALUABLE,False,-43.633316518107904
G2,14,179,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.745645219507018
G2,14,180,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.255027989526471
G2,14,181,PASS,PASS,FAIL,NOT_EVALUABLE,False,-24.734531327722742
G2,14,182,PASS,PASS,FAIL,NOT_EVALUABLE,False,-29.056474524991096
G2,14,183,PASS,PASS,FAIL,NOT_EVALUABLE,False,-20.129546453570395
G2,14,184,PASS,PASS,FAIL,NOT_EVALUABLE,False,-35.90176857930158
G2,14,185,PASS,PASS,FAIL,NOT_EVALUABLE,False,-40.244109882067974
G2,14,186,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.399453479700737
G2,14,187,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.1748931563508265
G2,14,188,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.4124602180424244
G2,14,189,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.930511545262287
G2,14,190,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.7834960671373636
G2,14,191,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.0310855923401965
G2,14,192,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.978613575693289
G2,14,193,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.964571995407644
G2,14,194,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5255984433441168
G2,14,195,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.47878366898801406
G2,14,196,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.0124943382155305
G2,14,197,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8010697666868463
G2,14,198,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.062017063117016
G2,14,199,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.424782936403063
G2,14,200,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.545164419824942
G2,15,1,PASS,PASS,FAIL,NOT_EVALUABLE,False,-94.74837543161622
G2,15,2,PASS,PASS,FAIL,NOT_EVALUABLE,False,-19.04544392380126
G2,15,3,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.876046519730485
G2,15,4,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.208187566267788
G2,15,5,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.479691539888028
G2,15,6,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7143853214382205
G2,15,7,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1997288647455777
G2,15,8,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.9429954579456392
G2,15,9,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.15657890361665
G2,15,10,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8418566626046349
G2,15,11,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.4317225977307584
G2,15,12,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.376219586455489
G2,15,13,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.320996103196422
G2,15,14,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.9001207008229435
G2,15,15,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.5069177452003886
G2,15,16,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.2771236272204227
G2,15,17,PASS,PASS,FAIL,NOT_EVALUABLE,False,-13.452224610198142
G2,15,18,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.848585900880132
G2,15,19,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.0352470637489146
G2,15,20,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.151805483938883
G2,15,21,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.29287685236888
G2,15,22,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.778079957991048
G2,15,23,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7519184861677974
G2,15,24,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.071231846342803
G2,15,25,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.148543519119768
G2,15,26,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.3099994166596676
G2,15,27,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.374561036052283
G2,15,28,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.032199491303023
G2,15,29,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.048623766182594
G2,15,30,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.049974171890673
G2,15,31,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.703867572618524
G2,15,32,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.360665849046164
G2,15,33,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.2129317086011766
G2,15,34,PASS,PASS,FAIL,NOT_EVALUABLE,False,-13.499677031826984
G2,15,35,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.887651983526015
G2,15,36,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.8836617576683903
G2,15,37,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.368759573645217
G2,15,38,PASS,PASS,FAIL,NOT_EVALUABLE,False,-13.0020205292374
G2,15,39,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.144595155420502
G2,15,40,PASS,PASS,FAIL,NOT_EVALUABLE,False,-27.962781670335033
G2,15,41,PASS,PASS,FAIL,NOT_EVALUABLE,False,-37.1562057018893
G2,15,42,PASS,PASS,FAIL,NOT_EVALUABLE,False,-31.96726969028358
G2,15,43,PASS,PASS,FAIL,NOT_EVALUABLE,False,-21.61278226609135
G2,15,44,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.098159427850899
G2,15,45,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.78388044696528
G2,15,46,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.563196399520202
G2,15,47,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.631707597740357
G2,15,48,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.086829754211243
G2,15,49,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.283953350894743
G2,15,50,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.360872636702016
G2,15,51,PASS,PASS,FAIL,NOT_EVALUABLE,False,-11.926383569165125
G2,15,52,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.344042484481141
G2,15,53,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.444180822053918
G2,15,54,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.117223103500228
G2,15,55,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.9105730688922375
G2,15,56,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.6273893163366906
G2,15,57,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.495475507779271
G2,15,58,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.558354418160877
G2,15,59,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.22074826102972
G2,15,60,PASS,PASS,FAIL,NOT_EVALUABLE,False,-8.799800695909825
G2,15,61,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.85669284388148
G2,15,62,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.8837064221218194
G2,15,63,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.0433902863940805
G2,15,64,PASS,PASS,FAIL,NOT_EVALUABLE,False,-15.992247617821722
G2,15,65,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.3025764383751
G2,15,66,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.215973794800854
G2,15,67,PASS,PASS,FAIL,NOT_EVALUABLE,False,-8.323680558891594
G2,15,68,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.9495099660911137
G2,15,69,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.772929103470635
G2,15,70,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.5713499771521384
G2,15,71,PASS,PASS,FAIL,NOT_EVALUABLE,False,-27.387944775155933
G2,15,72,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.609120878928389
G2,15,73,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.6495643795609665
G2,15,74,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.7983324298392365
G2,15,75,PASS,PASS,FAIL,NOT_EVALUABLE,False,-59.990086573543834
G2,15,76,PASS,PASS,FAIL,NOT_EVALUABLE,False,-83.43778094373826
G2,15,77,PASS,PASS,FAIL,NOT_EVALUABLE,False,-56.45693273557445
G2,15,78,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.48060379388549
G2,15,79,PASS,PASS,FAIL,NOT_EVALUABLE,False,-8.126965587480125
G2,15,80,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.670028045677842
G2,15,81,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.8238411727689
G2,15,82,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.884493215611155
G2,15,83,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.41298644370783
G2,15,84,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.286054251812627
G2,15,85,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.020751848562554
G2,15,86,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.860132146934919
G2,15,87,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.327949863787152
G2,15,88,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.650617126943162
G2,15,89,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.960284477883162
G2,15,90,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.8298648202005516
G2,15,91,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.396965106791357
G2,15,92,PASS,PASS,FAIL,NOT_EVALUABLE,False,-8.655259373208638
G2,15,93,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.097518087410495
G2,15,94,PASS,PASS,FAIL,NOT_EVALUABLE,False,-8.415803136685835
G2,15,95,PASS,PASS,FAIL,NOT_EVALUABLE,False,-19.606748311591286
G2,15,96,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.9695771556784947
G2,15,97,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.559373024829648
G2,15,98,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.446861432050264
G2,15,99,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.824590644014759
G2,15,100,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.342111116247969
G2,15,101,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.2037329025304837
G2,15,102,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.9534220090880448
G2,15,103,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.791887816643362
G2,15,104,PASS,PASS,FAIL,NOT_EVALUABLE,False,-13.279776647800286
G2,15,105,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.663253449856634
G2,15,106,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.792720123897511
G2,15,107,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.979106807948588
G2,15,108,PASS,PASS,FAIL,NOT_EVALUABLE,False,-13.044742881540957
G2,15,109,PASS,PASS,FAIL,NOT_EVALUABLE,False,-8.531821679360265
G2,15,110,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.5852310448712474
G2,15,111,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.326851531445186
G2,15,112,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.7436354420841016
G2,15,113,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.68898087695931
G2,15,114,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.219939915395397
G2,15,115,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.8154442635975334
G2,15,116,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.190159990806569
G2,15,117,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.649524166088234
G2,15,118,PASS,PASS,FAIL,NOT_EVALUABLE,False,-8.406599575703689
G2,15,119,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.5990954840822695
G2,15,120,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.612784381531597
G2,15,121,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.428798576929852
G2,15,122,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.3450470208407315
G2,15,123,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.9533060382051644
G2,15,124,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.237940459974778
G2,15,125,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.711172789552508
G2,15,126,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.089226737186997
G2,15,127,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.299738491943771
G2,15,128,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.5788276707968043
G2,15,129,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.581122727080527
G2,15,130,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.7956141998076873
G2,15,131,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.6430105013673897
G2,15,132,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.692172086663477
G2,15,133,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.036896783408961
G2,15,134,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.421752133608203
G2,15,135,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.421300403882423
G2,15,136,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.705736102044064
G2,15,137,PASS,PASS,FAIL,NOT_EVALUABLE,False,-15.37563043161196
G2,15,138,PASS,PASS,FAIL,NOT_EVALUABLE,False,-45.95203047828371
G2,15,139,PASS,PASS,FAIL,NOT_EVALUABLE,False,-88.35505039079968
G2,15,140,PASS,PASS,FAIL,NOT_EVALUABLE,False,-23.848348158536275
G2,15,141,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.646739321492444
G2,15,142,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.121989807848377
G2,15,143,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.2171380847853235
G2,15,144,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.862747877798155
G2,15,145,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.00414769155649
G2,15,146,PASS,PASS,FAIL,NOT_EVALUABLE,False,-37.47763554081546
G2,15,147,PASS,PASS,FAIL,NOT_EVALUABLE,False,-17.830820139960128
G2,15,148,PASS,PASS,FAIL,NOT_EVALUABLE,False,-15.132509122622398
G2,15,149,PASS,PASS,FAIL,NOT_EVALUABLE,False,-27.488543948911335
G2,15,150,PASS,PASS,FAIL,NOT_EVALUABLE,False,-12.699086983676333
G2,15,151,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.354188310731937
G2,15,152,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.284651512272498
G2,15,153,PASS,PASS,FAIL,NOT_EVALUABLE,False,-57.09759447118708
G2,15,154,PASS,PASS,FAIL,NOT_EVALUABLE,False,-75.67521769304822
G2,15,155,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.228137840729142
G2,15,156,PASS,PASS,FAIL,NOT_EVALUABLE,False,-27.58378670388175
G2,15,157,PASS,PASS,FAIL,NOT_EVALUABLE,False,-39.128775117842125
G2,15,158,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.11193219040978
G2,15,159,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.48480684372705
G2,15,160,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.165113407319761
G2,15,161,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.804686153528152
G2,15,162,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.6762744471526654
G2,15,163,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.130099758012142
G2,15,164,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.4394616513834375
G2,15,165,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.18918065671683
G2,15,166,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.264705175200198
G2,15,167,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.3552714031918445
G2,15,168,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.074172462779539
G2,15,169,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.3103024703553974
G2,15,170,PASS,PASS,FAIL,NOT_EVALUABLE,False,-11.108779563866651
G2,15,171,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.593636272442919
G2,15,172,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.8465301744759
G2,15,173,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.144403913322626
G2,15,174,PASS,PASS,FAIL,NOT_EVALUABLE,False,-71.255818427374
G2,15,175,PASS,PASS,FAIL,NOT_EVALUABLE,False,-52.66630046095531
G2,15,176,PASS,PASS,FAIL,NOT_EVALUABLE,False,-10.819983947431663
G2,15,177,PASS,PASS,FAIL,NOT_EVALUABLE,False,-31.101056869724836
G2,15,178,PASS,PASS,FAIL,NOT_EVALUABLE,False,-11.15394400025665
G2,15,179,PASS,PASS,FAIL,NOT_EVALUABLE,False,-7.196766443349896
G2,15,180,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.8039808958889845
G2,15,181,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.0741517649087955
G2,15,182,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1179560147737542
G2,15,183,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.5903732953167751
G2,15,184,PASS,PASS,FAIL,NOT_EVALUABLE,False,-0.8817176183042827
G2,15,185,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.488674691809476
G2,15,186,PASS,PASS,FAIL,NOT_EVALUABLE,False,-5.396042741993718
G2,15,187,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.2607066909277744
G2,15,188,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.5924415332072224
G2,15,189,PASS,PASS,FAIL,NOT_EVALUABLE,False,-51.955083811928674
G2,15,190,PASS,PASS,FAIL,NOT_EVALUABLE,False,-4.756894946079848
G2,15,191,PASS,PASS,FAIL,NOT_EVALUABLE,False,-36.715215121426716
G2,15,192,PASS,PASS,FAIL,NOT_EVALUABLE,False,-14.192931447014885
G2,15,193,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.8387226839575925
G2,15,194,PASS,PASS,FAIL,NOT_EVALUABLE,False,-9.85470853786376
G2,15,195,PASS,PASS,FAIL,NOT_EVALUABLE,False,-2.784291784301043
G2,15,196,PASS,PASS,FAIL,NOT_EVALUABLE,False,-3.8426854328292546
G2,15,197,PASS,PASS,FAIL,NOT_EVALUABLE,False,-6.496361009652462
G2,15,198,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.5716308485768682
G2,15,199,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.8878842002461171
G2,15,200,PASS,PASS,FAIL,NOT_EVALUABLE,False,-1.1297706033143604
~~~
