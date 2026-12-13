# Byte mirror of GO-JR03-DIAGNOSTIC.json

SHA-256 143b7b25aa6880f8a474333aa288ab9b7cc19dcfa9dbd7227a2dc3fdcf7b185e

~~~json
{
  "base_commit": "49ef98eff7201d418b484ef4ba1d16073174495a",
  "budget": {
    "cpu_jobs": 16,
    "cpu_seconds_total": 43200,
    "disk_bytes_total": 17179869184,
    "gpu_memory_bytes": 0,
    "gpu_seconds_total": 0,
    "gpus": 0,
    "ram_bytes": 34359738368,
    "wall_seconds_per_unit": 14400,
    "wall_seconds_total": 28800
  },
  "config_sha256": "34274747327af4302b9f443d4956e03252981d8d745f3ff00364572142bca405",
  "decision": "GO",
  "descriptor_path": "prompts/DESCRIPTOR-JR03-DIAGNOSTIC.json",
  "descriptor_sha256": "674bb9e1dacc31e5be82799ccd18b215c41677f113e596e245341369e789e255",
  "design_id": "674bb9e1dacc31e5be82799ccd18b215c41677f113e596e245341369e789e255",
  "disk_rule": "Mesurer ou établir une borne explicite du pic disque intégrant tout scratch externe sous /var/tmp. Enregistrer séparément les volumes retenus. Appliquer le plafond de 16 GiB à l’ensemble.",
  "environment_id": "8e0811b9e9ad4274188ed207b47e4c25f8ee1fa14e51493936f359ae6e9cf89a",
  "kind": "JR03_DIAGNOSTIC_GO",
  "mechanical_transitions": {
    "after_A": {
      "BLOCKED_HISTORICAL_INTEGRITY": "STOP",
      "HISTORICAL_CHECKPOINT_UNAVAILABLE": "B_TRAIN",
      "otherwise": "B_TRAIN"
    },
    "order": [
      "PRE_DIAG",
      "A",
      "B_TRAIN",
      "B_VALID",
      "B_TEST"
    ],
    "parents": {
      "A": "PRE_DIAG",
      "B_TEST": "B_VALID",
      "B_TRAIN": "A",
      "B_VALID": "B_TRAIN",
      "PRE_DIAG": null
    },
    "required_predecessor": "verified_sealed_manifest",
    "terminal": [
      "B_TEST",
      "A:BLOCKED_HISTORICAL_INTEGRITY"
    ]
  },
  "retry": true,
  "retry_policy": {
    "max_technical_retries": 3,
    "requires_drained_true": true,
    "requires_sealed_boundary": true,
    "same_sources_config_environment_and_seed": true,
    "within_budget": true
  },
  "review_budget": {
    "auth_route": "CLAUDE_AI_OAUTH_ONLY",
    "fd9": "UNUSED",
    "gateway_sha256": "116cd546b7a79ee5f09415bea44261c335bca359f008ef774a63a100d1baf876",
    "launcher_sha256": "62365c529e66a529e709cec2266bae621524fdd120b54923638a164e9e686dcf",
    "max_units": 6,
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
  "schema": "jepa_gaussian_repair/jr03_go/1",
  "scientific_unit_cpu_allocation": {
    "intra_op_threads": 1,
    "logical_cpus": 1,
    "single_core_affinity": true
  },
  "scope": {
    "checkpoint": "J03_PRIMARY_READ_ONLY",
    "gradient_authorized": false,
    "mode": "DIAG",
    "post_diagnostic_phases_authorized": false,
    "roles": {
      "DIAG_CAL_DEV": 399,
      "DIAG_FROZEN_CHECK": 1000,
      "DIAG_FROZEN_DEV": {
        "families": 4,
        "null": 200,
        "per_family": 20
      },
      "DIAG_FROZEN_FIT": 1000,
      "DIAG_TEST": 1000,
      "DIAG_TRAIN": 1000,
      "DIAG_VALID": 500
    },
    "synthetic_only": true
  },
  "seed_plan_sha256": "f8815b34aa406e7642c59687dea9a4d5ebc1f2bbdbad781fdaf18d53308e1cba",
  "source_manifest_sha256": "5969e0584c27d9a98ccd83ef340014fd93e4328b4e10b55d229466b9ad6602f7",
  "source_seal_sha256": "cec5507e481ab76999aaa122caa5446abbbb0d8e2058e2488583dad2cce7ad63",
  "wall_seconds_by_phase": {
    "A": 14400,
    "B_TEST": 3600,
    "B_TRAIN": 3600,
    "B_VALID": 3600
  },
  "authority": "Je donne `JR03_DIAGNOSTIC_GO` pour le design exact de diagnostic `674bb9e1dacc31e5be82799ccd18b215c41677f113e596e245341369e789e255` reçu à `JR03_PREP` (`logs/jepa-gaussian-repair/RECEIPT-JR03-PREP.json`, SHA-256 `2abdd1b275586ecc5e68aa43a14c6cc9d329544c9b287565eca9096a70dc47d5`), avec sources, configuration, plan de graines, environnement, allocations et plafonds ci-dessous (`prompts/GO-JR03-PROPOSED.json`).\n\nJ'autorise :\n- `A` en lecture seule sur le checkpoint `J03` authentifié (`5237806462681d66304c8e57ae18fae1d169f6b856e899a92530ac378f658a43`, `TRAIN` `a143ba55...`, `READOUT` `9669c495...`) s'il est intègre ; en l'absence de l'archive authentifiée (`HISTORICAL_CHECKPOINT_UNAVAILABLE`), `B` seul poursuit selon `mechanical_transitions` ; aucune reproduction ni modification de `J03`, aucun calcul de gradient ;\n- `B` (`DIAG_TRAIN`, `DIAG_VALID`, `DIAG_TEST`) sur les nouvelles cohortes synthétiques `N=239`, `root=2026121002` ;\n- les transitions mécaniques autonomes `PRE_DIAG -> A -> B_TRAIN -> B_VALID -> B_TEST` et les retries techniques bornés (`retry=true`, max 3 retries sur `drained=true` + frontière scellée) dans l'enveloppe (`16` `cpu_jobs`, `43 200` CPU-s, `28 800 s` wall total, `14 400 s` pour `A`, `3 600 s` par unité `B`, `32 GiB` RAM, `16 GiB` disque incluant tout scratch `/var/tmp`, `0` GPU, 1 CPU / 1 thread par unité scientifique) ;\n- les revues `W_A` / `W_C` lecture seule dans `review_budget` (`max_units=6`, `claude-opus-5-5`, `per_unit_wall_seconds=7200`, `FD9=UNUSED`, `CLAUDE_AI_OAUTH_ONLY`, règles `429` automatiques, `wake_thread = 01a26862-5380-77b1-bcf4-1e4e099f4f5d`).\n\nAucun entraînement `JR04`, aucune cohorte `CAL`/`HOLD`/`ALT` finale, aucun GPU, aucune donnée réelle ni extension de distribution.\n\nEmpreintes vérifiées du dossier `JR03` à sceller :\n- `base_commit`: `49ef98eff7201d418b484ef4ba1d16073174495a`\n- `previous_receipt`: `logs/jepa-gaussian-repair/RECEIPT-JR03-PREP.json`, SHA-256 `2abdd1b275586ecc5e68aa43a14c6cc9d329544c9b287565eca9096a70dc47d5`\n- `plan`: `prompts/plans/plan-jepa-gaussian-repair.md`, SHA-256 `5314a8635caebc72681073537dd9232a3665394d58bf0b6cf7ada35c3a8e8f53`\n- `spec`: `prompts/SPEC-jepa-gaussian-repair.md`, SHA-256 `75ac94a3d356fb7698262d619d44a318a020f6173541c0d729ff4212e8f15cb6`\n- `descriptor` (`design_id`): `prompts/DESCRIPTOR-JR03-DIAGNOSTIC.json`, SHA-256 `674bb9e1dacc31e5be82799ccd18b215c41677f113e596e245341369e789e255`\n- `go_proposal`: `prompts/GO-JR03-PROPOSED.json`, SHA-256 `7ca210a83e2f2d6d3d6387351645e88dcc99476a6595a5e06e7edae34793768e`\n- `config`: `configs/jr03_diagnostic.json`, SHA-256 `34274747327af4302b9f443d4956e03252981d8d745f3ff00364572142bca405`\n- `source_manifest`: `prompts/SOURCE-MANIFEST-JR03-DIAGNOSTIC.json`, SHA-256 `5969e0584c27d9a98ccd83ef340014fd93e4328b4e10b55d229466b9ad6602f7`\n- `source_seal`: `prompts/SOURCE-SEAL-JR03-DIAGNOSTIC.json`, SHA-256 `cec5507e481ab76999aaa122caa5446abbbb0d8e2058e2488583dad2cce7ad63`\n- `seed_plan`: `prompts/SEED-PLAN-JR03-DIAGNOSTIC.json`, SHA-256 `f8815b34aa406e7642c59687dea9a4d5ebc1f2bbdbad781fdaf18d53308e1cba`\n- `environment_id`: `8e0811b9e9ad4274188ed207b47e4c25f8ee1fa14e51493936f359ae6e9cf89a`",
  "authority_sha256": "cfa76e3ea3b3dd06ef9aac1aa25d44dd742f88300275b0ace06d361619e1071a",
  "registered_at_utc": "2026-12-12T05:46:15Z",
  "writer_thread": "01a26860-43e4-7f51-a380-2717128f3e7a",
  "authorized_thread": "01a26862-5380-77b1-bcf4-1e4e099f4f5d",
  "worktree": "/home/m53/JEPA-jepa-gaussian-repair-20261209",
  "branch": "stream-jepa-gaussian-repair-20261209",
  "previous_receipt_path": "logs/jepa-gaussian-repair/RECEIPT-JR03-PREP.json",
  "previous_receipt_sha256": "2abdd1b275586ecc5e68aa43a14c6cc9d329544c9b287565eca9096a70dc47d5",
  "plan_path": "prompts/plans/plan-jepa-gaussian-repair.md",
  "plan_sha256": "5314a8635caebc72681073537dd9232a3665394d58bf0b6cf7ada35c3a8e8f53",
  "spec_path": "prompts/SPEC-jepa-gaussian-repair.md",
  "spec_sha256": "75ac94a3d356fb7698262d619d44a318a020f6173541c0d729ff4212e8f15cb6",
  "proposal_path": "prompts/GO-JR03-PROPOSED.json",
  "proposal_sha256": "7ca210a83e2f2d6d3d6387351645e88dcc99476a6595a5e06e7edae34793768e",
  "config_path": "configs/jr03_diagnostic.json",
  "source_manifest_path": "prompts/SOURCE-MANIFEST-JR03-DIAGNOSTIC.json",
  "source_seal_path": "prompts/SOURCE-SEAL-JR03-DIAGNOSTIC.json",
  "seed_plan_path": "prompts/SEED-PLAN-JR03-DIAGNOSTIC.json",
  "environment_path": "prompts/ENVIRONMENT-JR03-DIAGNOSTIC.json",
  "profile_path": "/home/m53/JEPA-jepa-gaussian-repair-20261209/logs/jepa-gaussian-repair/qual/0454887c02d3190d2aa3f275b9b400c5da6e642e9b700a97a8a5d0b04dd0f4be/W_C-amendment-10/resource_profile.json",
  "profile_sha256": "3e63e3518c9d89cc7ffd6f8e97575e9244f0ab4aa0c116629a2448f9609fed9b",
  "historical_checkpoint": {
    "design_id": "9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba",
    "environment_artifacts": [
      {
        "path": "logs/jepa_gaussian/J02-B4c-pilot.descriptor.json",
        "sha256": "c604fe99fbac5260e92d90898ec6571990ec4e6a63b510ec3c91ac4cf845360a"
      },
      {
        "path": "logs/jepa_gaussian/qualification.VUgCrxja/environment.log",
        "sha256": "40c28fa517af47f864484e9b8c00a8e59b0714d653014772e52a8543d5ece240"
      },
      {
        "path": "logs/jepa_gaussian/qualification.93Vq6tCH/environment.log",
        "sha256": "40c28fa517af47f864484e9b8c00a8e59b0714d653014772e52a8543d5ece240"
      }
    ],
    "environment_id": "8264c9ee760430070ac6885b64ad92d4b85d3c0afe51837cdd29e373427cb3d1",
    "export_manifest_sha256": "8f2e76ce10039134f94644992005f46414223bdc98931a5d14f6655e2e817cb6",
    "job_receipt_sha256": "548765653bf0771ede5960de39d6b9c6a23fed6b4bbc334795229b4d1855569e",
    "primary_checkpoint_sha256": "5237806462681d66304c8e57ae18fae1d169f6b856e899a92530ac378f658a43",
    "primary_config_sha256": "8f376a5030cfa0d0b01b8fe86c728459ff59d344f6b0d9bec69b5de4716869c5",
    "primary_weights_sha256": "357883e9c0a7b45beb3eb5157a083bc6b990e6d5af6c3c8667158bf45d43898a",
    "readout_manifest_sha256": "9669c49505fef97868bbadcc67e9c316673b488726a5aa3685093c43eac2559a",
    "stage_root": "/home/m53/JEPA-jepa-gaussian-20261208/results/jepa_gaussian/9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba",
    "status": "AVAILABLE_HASH_VERIFIED",
    "train_manifest_sha256": "a143ba55a2d768621726bc9bb896e0bb3a0e6ed12b19d75579a6c1553ad9d611",
    "worktree": "/home/m53/JEPA-jepa-gaussian-20261208"
  },
  "historical_checkpoint_preflight": "AVAILABLE_HASH_VERIFIED",
  "historical_checkpoint_reproduction_authorized": false,
  "dataset": {
    "synthetic_only": true,
    "n": 239,
    "seed_root": 2026121002
  },
  "review_missions": [
    "W_A",
    "W_C"
  ],
  "execution_host": {
    "host": "scw-ia-baremetaliridium1",
    "route": "C00_JR_LOCAL_CPU",
    "device": "cpu",
    "worktree": "/home/m53/JEPA-jepa-gaussian-repair-20261209",
    "branch": "stream-jepa-gaussian-repair-20261209"
  },
  "restrictions": {
    "jr04_training": false,
    "final_cohorts": false,
    "gpu": false,
    "real_data": false,
    "distribution_extension": false
  },
  "c00_receipt": {
    "path": "/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209/RECEIPT-C00-JR.md",
    "sha256": "c2f78550f53f4ebccad85e10823689488ecaa636abc53807b9fde8fb63e6d2e3"
  },
  "predecessor_coordination_snapshot": {
    "path": "/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209/coordination.jr03-pre-diagnostic-go.json",
    "sha256": "ed6b488853a8725ee2347aa4363bded24e1fd5593ce8971f6da72c6b997ed0c3"
  }
}
~~~
