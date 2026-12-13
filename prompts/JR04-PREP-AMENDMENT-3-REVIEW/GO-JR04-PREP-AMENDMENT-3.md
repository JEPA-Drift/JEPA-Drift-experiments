# Byte mirror of GO-JR04-PREP-AMENDMENT-3.json

SHA-256 496d84a54ef0ad71aafd0de8bccbaf99e6c8aa182e87d1ef4e6dfcba7da0dff2

~~~json
{
  "schema": "jepa_gaussian_repair/go_amendment/1",
  "kind": "JR04_PREP_GO_AMENDMENT",
  "parent_kind": "JR04_PREP_GO",
  "sequence": 3,
  "supersedes_amendment_sequence": 2,
  "decision": "GO",
  "identity_class": "TECHNICAL_PREPARATION_ONLY",
  "authority": "Décision explicite du chercheur. Avant RED, GREEN, les profils QUAL et W_C, la remédiation F5 couvre aussi l’arrêt scientifique NUMERIC_READOUT_UNSAFE à DEV_READOUT. Le transcript scellé conserve F1, F5 et N1 comme constats ouverts. L’amendement nº 2 s’applique pour toutes les autres dispositions et le scellement après PASS s’arrête à READY_FOR_JR04_SIGNATURE.",
  "authority_sha256": "94fdf6d9793fb1d349ad13a2ccce3c2f9c85acd0a2171fe223d6668595f2e3f0",
  "base_go": {
    "path": "/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209/GO-JR04-PREP.json",
    "sha256": "c23e9d2b6a120e3bc15b2bb0ed09546f1d9c896df5d7c3839368e6305753331e"
  },
  "predecessor_amendment": {
    "path": "/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209/GO-JR04-PREP-AMENDMENT-2.json",
    "sha256": "09c30431361fa409174ae2bae027c1e845c2e4d8f589ed9bbe8cb9410447dd2c",
    "sequence": 2
  },
  "predecessor_coordination_snapshot": {
    "path": "/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209/coordination.jr04-prep-amendment-3-predecessor.json",
    "sha256": "d1ff22824068319dcf2e973c9fc442425d01408dc41fce806bc71abe41559c7b"
  },
  "registered_at_utc": "2026-12-12T16:10:16Z",
  "writer_thread": "01a26860-43e4-7f51-a380-2717128f3e7a",
  "authorized_thread": "01a26862-5380-77b1-bcf4-1e4e099f4f5d",
  "worktree": "/home/m53/JEPA-jepa-gaussian-repair-20261209",
  "base_commit": "49ef98eff7201d418b484ef4ba1d16073174495a",
  "scientific_authority": false,
  "review_block": {
    "state": "BLOCKED_REVIEW",
    "verdict": "BLOCKED",
    "candidate_design_id": "69068e58ed63b210146aa075e7bfcc4f0382bfa3f5c6885a74deeef1205fa109",
    "candidate_path": "/home/m53/JEPA-jepa-gaussian-repair-20261209/logs/jepa-gaussian-repair/jr04-prep/amendment-1/candidate",
    "candidate_digests": {
      "prompts/DESCRIPTOR-JR04-TRAIN-DEV.json": "69068e58ed63b210146aa075e7bfcc4f0382bfa3f5c6885a74deeef1205fa109",
      "prompts/GO-JR04-PROPOSED.json": "20f9bdc3715afa2c4890b3715a980dad60a653763ae8a3046c0ddf56c163df5c",
      "prompts/MATRIX-JR04-TRAIN-DEV.json": "6aa807df77b792ad3860331b9bd4879fab2334007995b126a029034941496e3c",
      "prompts/PROFILE-JR04-TRAIN-DEV.json": "ed6006e0cd6f59c46fc359e3567787d88fc8904087711f83bed3daa23d07d33e",
      "prompts/SOURCE-MANIFEST-JR04-TRAIN-DEV.json": "2cc9b8d9fdd66ac0202961d9a9b423b13e703a4af88cac8a2258b028afb51344",
      "prompts/SOURCE-SEAL-JR04-TRAIN-DEV.json": "2836b2bd598c29fe889335e7499ee987f93182199e5d7e6f02ab1dd916f70f41"
    },
    "blocked_path": "/home/m53/JEPA-jepa-gaussian-repair-20261209/logs/jepa-gaussian-repair/jr04-prep/amendment-1/candidate/9253368b-b2ed-44ee-8ba8-8fc31f2715d2.BLOCKED_REVIEW.json",
    "blocked_sha256": "5770dd883974dee7aa3fd8eac771e4db4faa283888742ebb6546cc2fbfd01d8c",
    "review_evidence_sha256": "b687ffd1f567fdc9bfb7a39eb4a1b7bc752550b9adeba3e0ccdbc884559a6b0d",
    "review_session": "9253368b-b2ed-44ee-8ba8-8fc31f2715d2",
    "worker_receipt_path": "/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209/jobs/9253368b-b2ed-44ee-8ba8-8fc31f2715d2/job.receipt.json",
    "worker_receipt_sha256": "bceeb4cb328835dbebcd8cb2b9f058cd728d6af50a477fbb9cb1ea5665a9f049",
    "transcript_path": "/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209/jobs/9253368b-b2ed-44ee-8ba8-8fc31f2715d2/job.raw.json",
    "transcript_sha256": "685dc2cbbe552019c7723c3149b07b14b7011d1498f1e36e845810dd4b7cf7eb",
    "resolved_findings": [
      "F2",
      "F3",
      "F4"
    ],
    "open_findings": [
      "F1",
      "F5",
      "N1"
    ],
    "green_tests": 157,
    "scientific_draws": 0,
    "JR05_roles_opened": 0,
    "gpu_jobs": 0
  },
  "scope": {
    "order": [
      "TDD_RED",
      "TDD_GREEN",
      "QUAL_PROFILE",
      "W_C",
      "SEAL_PRE_DRAW_DOSSIER"
    ],
    "authorized_changes": [
      "Corrections F1, F5 et N1 dans les sources, tests et pièces JR04",
      "Mise à jour des références d’autorité et contrôles d’enveloppe des nouveaux workers et de la revue JR04",
      "Production du dossier candidat corrigé à un chemin distinct et scellement final après PASS"
    ],
    "recipes": [
      "L0",
      "T1",
      "G1",
      "G2"
    ],
    "gates": [
      "G0",
      "G1",
      "G2",
      "G3",
      "G4",
      "G5"
    ],
    "scientific_seed_root": 2026121003,
    "immutable_scientific_inputs": [
      "Graine et registre de graines",
      "Recettes L0/T1/G1/G2",
      "Seuils et règles de décision G0–G5"
    ],
    "blocked_campaign_roles": [
      "REP_TRAIN",
      "REP_VALID",
      "DEV_MODEL",
      "REP_TEST"
    ],
    "all_campaign_draws_authorized": false,
    "jr05_roles_authorized": false,
    "gpu_authorized": false,
    "real_data_authorized": false,
    "worker_from_c": false,
    "protected_sources_rule": "Réutiliser en lecture seule toutes les sources scellées JR02/JR03. Ajouter la configuration, les modules et les adaptateurs JR04 à côté des sources scellées.",
    "remediation": {
      "F1": {
        "correction": "Dans REPLICATION, traiter NONFINITE, NO_ELIGIBLE_CHECKPOINT et les autres échecs terminaux de fit ou de seed avec la même isolation que dans SCREEN. Enregistrer et compter l’échec une seule fois. Laisser terminer les fits et seeds indépendants. Construire le résultat HEALTH_REPLICATION_FAILED sans exiger readout_check d’un fit terminal sans checkpoint. Les défauts G0 et d’intégrité restent bloquants. Aucun remplacement de seed.",
        "evidence": "RED puis GREEN sur REPLICATION avec une seed terminale sans readout_check et des voisins terminés, plus un cas où une divergence G0 ou d’intégrité bloque la phase."
      },
      "F5": {
        "correction": "Après un arrêt scientifique autorisé, ouvrir EXPORT sur les frontières scellées disponibles. Produire et sceller les tables SPEC §7 alimentées avec le véritable statut scientifique. Consigner dans issues.csv et manifest.json les tables aval absentes et la cause de leur absence. Lier les digests amont vérifiés. Ne pas exécuter les phases aval pour compléter les tables.",
        "phase_scope": [
          "SCREEN",
          "ABLATIONS",
          "REPLICATION",
          "DEV_READOUT"
        ],
        "terminal_statuses": [
          "NO_ELIGIBLE_CHECKPOINT",
          "NO_HEALTHY_MODEL",
          "HEALTH_REPLICATION_FAILED",
          "NUMERIC_READOUT_UNSAFE"
        ],
        "evidence": "RED puis GREEN des chemins d’arrêt scientifique autorisés, avec export des preuves disponibles, round-trip CSV octet pour octet et contrôle des tables aval consignées."
      },
      "N1": {
        "correction": "Unifier la référence au profil dans prompts/MATRIX-JR04-TRAIN-DEV.json, le descripteur et leurs nouveaux miroirs Markdown. Lier uniquement le profil JR04_PREP actif issu des trois profils QUAL de cette reprise. Les champs qui doivent coexister portent le même chemin et le même SHA-256. Si le profil JR02 est cité, le rattacher seulement à la lineage historique. Recalculer les SHA du dossier et le design_id sur le descripteur final.",
        "evidence": "Comparer le SHA-256 des octets du profil actif aux références du dossier et aux miroirs examinés par W_C."
      }
    },
    "prior_candidate_rule": "Préserver les octets et preuves des deux candidats bloqués ainsi que leurs miroirs d’audit. Émettre les nouveaux reçus, preuves de revue et miroirs à des chemins distincts."
  },
  "budget": {
    "cpu_jobs": 96,
    "cpu_seconds_total": 14400,
    "wall_seconds_total": 7200,
    "ram_bytes": 68719476736,
    "disk_bytes_total": 4294967296,
    "gpus": 0,
    "gpu_seconds_total": 0,
    "gpu_memory_bytes": 0
  },
  "prior_prep_usage": {
    "cpu_jobs": 48,
    "cpu_usage_us": 1403116919,
    "wall_seconds": 518,
    "memory_peak_bytes": 16692948992,
    "disk_external_retained_bytes": 92880542,
    "disk_external_peak_bytes": 22007939,
    "cpu_jobs_remaining": 48,
    "closed_jobs": {
      "BASE:GREEN": {
        "phase": "GREEN",
        "session": "01fb088e-3ef4-4b22-b82d-7993c41e2361",
        "receipt_sha256": "4dfdb017a0e4ee6a8963bd03a416060132d0106599fe32b03f6cfb79f3ea5b6f",
        "reservation_sha256": "d5a3b8ab9377825ab5dce12b10b57ce17829eba6a7441996d5a589e42fc16d5f",
        "cpu_jobs": 7
      },
      "BASE:PROFILE_1": {
        "phase": "PROFILE",
        "session": "e9757e69-41c1-4d69-8034-77d42757d68c",
        "receipt_sha256": "3dda173a5198ca2137ebdd74312128d25b4b3bee6c72288316fad12da106201b",
        "reservation_sha256": "1e2538679b9983a1a0b5d42c70103aaf0135282e40a6b8d1f50e3a5794ebb6e9",
        "cpu_jobs": 2
      },
      "BASE:PROFILE_4": {
        "phase": "PROFILE",
        "session": "720bd1c2-7d98-434c-9255-7c8e610fccf8",
        "receipt_sha256": "5fd75152ffdc2103ce16d873c45c3d648cd84df6a422f1cc413f5e532a32b8e5",
        "reservation_sha256": "63d6d4059ec0087987e77a6d715bc23b0c5ff80889f70f17f9fd70631acf5af2",
        "cpu_jobs": 5
      },
      "BASE:PROFILE_8": {
        "phase": "PROFILE",
        "session": "987bd0db-6b02-4610-b2bb-32bf8fc47ba8",
        "receipt_sha256": "732d4d861798bee4c730e7c584d1dbbc3365e6216275c2cd93a0009591f13bc9",
        "reservation_sha256": "19ccecc54068e2e1b83667499c39c97e23f6f7dcc6c49f666353e25e148786b7",
        "cpu_jobs": 9
      },
      "BASE:RED": {
        "phase": "RED",
        "session": "2b86c031-5615-42d2-83df-bf2d9e847f92",
        "receipt_sha256": "6aa9eec4816ea3623baac55eba9c866d1152d379905c4d2c4bdaf04667d2c68c",
        "reservation_sha256": "3a773dffe1ab0ab86b224df654de2ab7bd9c1260b9703f0b9114c6243a9f1a40",
        "cpu_jobs": 1
      },
      "AMENDMENT_1:GREEN": {
        "phase": "GREEN",
        "session": "cca98d84-2817-4cd6-bb40-a66bd001c0d3",
        "receipt_sha256": "8fc93c56fb68abb83eca63b51bd8968f85b13a25e50141e54c6337adb80066fa",
        "reservation_sha256": "89501227d979f7cc6c233b6f5616723837cf562d206109c750e1b6fb67221fc1",
        "cpu_jobs": 7
      },
      "AMENDMENT_1:PROFILE_1": {
        "phase": "PROFILE",
        "session": "fdfc6046-6d92-40e6-8ef3-1457d278e4e5",
        "receipt_sha256": "32055df05655a3d4ba228308f5a6f4a6e9d1c9c7681b0a8de9f014f402b5d326",
        "reservation_sha256": "8313e9c0575c5607e668a32c8aa82ad7bb7aa4c93012b76f7a5c38bed69c9c93",
        "cpu_jobs": 2
      },
      "AMENDMENT_1:PROFILE_4": {
        "phase": "PROFILE",
        "session": "bec3071c-352a-4586-ac6f-4d2f9c4b9b66",
        "receipt_sha256": "cf384cf6abb3c525e75561958bf3e41bbde31d3aaef770c81a01ae7a9af52638",
        "reservation_sha256": "a93b770c2d034954b68fe9f1b09011fa506f0868e79d90f0d0ea1f8b17a27d7d",
        "cpu_jobs": 5
      },
      "AMENDMENT_1:PROFILE_8": {
        "phase": "PROFILE",
        "session": "6ab2294b-26ad-428a-89b9-2f2df8e501b9",
        "receipt_sha256": "d2b510594d437007ebb8696117dd3cdf8d0f77035362320ff3255584eff42d5b",
        "reservation_sha256": "352fc8f0d8769844464ff984c9e8e8f2fba0228a6ea52e7008381792ad84fac7",
        "cpu_jobs": 9
      },
      "AMENDMENT_1:RED": {
        "phase": "RED",
        "session": "136cb4c3-27a0-4fbf-906c-1c8a501b61aa",
        "receipt_sha256": "24e935202582e7c64b42671234211e1eb188734bad75daad2b8ed0d3c6d30de4",
        "reservation_sha256": "de3a0b1e19100b07944680eabab09063c524a9157ce0acd92531dc3588d98655",
        "cpu_jobs": 1
      }
    },
    "review_attempts": {
      "7ba556f2-71a6-4b38-b9d3-361ca72f551f": {
        "receipt_sha256": "12ee8e23af630eba07e25d0a1f6ce4cfcaa0b75bebc2a68f21759d3c4d54bfe3",
        "transcript_sha256": "6252d7ade8f199827a4231b9e5b58dc03d0489186ac9918983ebcd76ab880b07",
        "exit": 0
      },
      "756b0ba1-075e-469a-ad68-b97dc5e54caf": {
        "receipt_sha256": "e62a10a3f3d163aa71823eaa9385f72029683310a585333d69da0e4a35daebff",
        "transcript_sha256": "1253f46ccb223dd1a5fbb7e2f2c7fb0c9bdc43e538dbc11bd31646c628b3c8ae",
        "exit": 1
      },
      "9253368b-b2ed-44ee-8ba8-8fc31f2715d2": {
        "receipt_sha256": "bceeb4cb328835dbebcd8cb2b9f058cd728d6af50a477fbb9cb1ea5665a9f049",
        "transcript_sha256": "685dc2cbbe552019c7723c3149b07b14b7011d1498f1e36e845810dd4b7cf7eb",
        "exit": 0
      }
    },
    "review_missions_used": 2,
    "rate_wait_unit": "jepa-jr-wc-jr04-prepa1-wait-1"
  },
  "requalification_cpu_jobs": {
    "RED": 1,
    "GREEN": 7,
    "PROFILE_1": 2,
    "PROFILE_4": 5,
    "PROFILE_8": 9,
    "recovery_reserve": 24,
    "total": 48
  },
  "budget_accounting": "Comptabiliser TDD, non-régressions, micro-profil et toutes leurs reprises dans le plafond de préparation, y compris les unités englobantes et enfants. Inclure tout scratch externe dans le plafond disque. W_C relève du budget de revue distinct.",
  "tdd": {
    "fixture_n": 32,
    "sequence": [
      "RED",
      "GREEN"
    ],
    "full_non_regression": true,
    "fd9": "HELD_THROUGH_COMPUTE_DRAIN_AND_RECEIPT_SEAL",
    "basetemp": "Chemin absolu inédit et privé hors des worktrees, sous /var/tmp.",
    "epoch_resume": {
      "boundary": "SEALED_COMPLETE_EPOCH",
      "state": [
        "model",
        "optimizer",
        "EMA",
        "RNG",
        "batch_counter"
      ],
      "require_prior_cgroup_drained": true,
      "rule": "Reprendre après vérification des octets, de la frontière et de l’identité sources/config/environnement/seed, dans le budget restant. Tester la reprise effective sur fixture."
    },
    "rules": "Tester au point d’entrée le refus avant toute écriture ou tout tirage de campagne en l’absence du GO scientifique JR04. Sceller RED ciblé et GREEN complet avec non-régressions JR02/JR03. Mesurer le pic de scratch /var/tmp pour T08."
  },
  "micro_profile": {
    "route": "IA multi-CPU",
    "device": "cpu",
    "fixture_namespace": "QUAL",
    "n": 239,
    "steps_per_worker": 2,
    "parallel_worker_levels": [
      1,
      4,
      8
    ],
    "blas_threads_per_worker": 1,
    "torch_threads_per_worker": 1,
    "logical_cpus_per_worker": 1,
    "oversubscription_allowed": false,
    "fd9": "SINGLE_OWNER_THROUGH_ALL_CHILD_DRAIN_AND_RECEIPT_SEAL",
    "measurements": [
      "peak_aggregate_ram_bytes",
      "peak_external_scratch_bytes",
      "wall_seconds",
      "aggregate_cpu_seconds",
      "throughput"
    ],
    "matrix_field": "concurrent_scientific_units",
    "allowed_selected_values": [
      4,
      8
    ],
    "selection_rule": "Fixer 4 ou 8 d’après RAM et débit effectivement mesurés. Conserver les preuves pour chacun des trois niveaux. Si aucun niveau autorisé ne satisfait les mesures et plafonds, signaler le blocage avant scellement.",
    "rule": "Utiliser des fixtures QUAL et des espaces indépendants. Attribuer des CPU distincts et garder un seul propriétaire FD9. Les enfants n’acquièrent pas le verrou et n’en conservent pas le descripteur. Aucun appel Claude dans les workers."
  },
  "targeted_review": {
    "mission": "W_C",
    "mode": "READ_ONLY",
    "model": "claude-opus-5-5",
    "effort": "xhigh",
    "fd9": "UNUSED",
    "max_missions": 5,
    "missions_used": 2,
    "per_unit_wall_seconds": 7200,
    "auth_route": "CLAUDE_AI_OAUTH_ONLY",
    "minimum_oauth_margin_seconds": 7200,
    "launcher_sha256": "62365c529e66a529e709cec2266bae621524fdd120b54923638a164e9e686dcf",
    "gateway_sha256": "116cd546b7a79ee5f09415bea44261c335bca359f008ef774a63a100d1baf876",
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
    },
    "authorized_when": "Après GREEN des correctifs F1, F5 et N1 et scellement des trois profils QUAL. La prochaine W_C vérifie ces trois constats et les preuves de non-régression déjà exigées.",
    "coverage": [
      "T03",
      "T04",
      "T09",
      "T01",
      "T08"
    ],
    "evidence": [
      "Preuve de reprise à une frontière d’époque pour T04",
      "Mesure du pic de scratch externe sous /var/tmp pour T08"
    ],
    "source_manifest_rule": "Tout JSON examiné est présenté au moyen d’un miroir Markdown sous prompts/. Épingler le SHA-256 des octets JSON et du miroir. Monter uniquement les sources admissibles dans la vue en lecture seule du lanceur qualifié.",
    "missions_remaining": 3,
    "remaining_missions_rule": "Trois missions restent dans le plafond de cinq. Un retry technique de la même mission exige un reçu drained=true. Au plus deux retries techniques par mission. Les attentes automatiques HTTP 429 restent dans la même mission et ne consomment pas de retry technique.",
    "max_technical_retries": 2,
    "requires_drained_true": true
  },
  "worker_registration": {
    "path": "tools/ops/jr04_prep.sh",
    "rule": "JR peut réépingler le GO actif et le SHA courant du registre, actualiser la sélection d’amendement et poursuivre les compteurs cumulés sur les reçus scellés. Réserver les nouveaux travaux dans des destinations distinctes. Conserver threads.jr, FD9, les reçus et le réveil asynchrone."
  },
  "oauth_expiry_check": {
    "checked_utc": "2026-12-12T15:43:05Z",
    "expires_utc": "2026-12-12T23:38:53Z",
    "margin_seconds": 28548,
    "minimum_margin_seconds": 7200,
    "state": "SUFFICIENT_MARGIN",
    "recheck_before_each_review": true
  },
  "pre_draw_dossier": {
    "authorized_after": [
      "TDD_GREEN",
      "QUAL_PROFILE_SEALED",
      "W_C_PASS"
    ],
    "updated_matrix": "prompts/MATRIX-JR04-TRAIN-DEV.json",
    "descriptor_path": "prompts/DESCRIPTOR-JR04-TRAIN-DEV.json",
    "go_proposal_path": "prompts/GO-JR04-PROPOSED.json",
    "required_descriptor_fields": [
      "source_manifest_sha256",
      "source_seal_sha256"
    ],
    "proposed_cpu_jobs": 48,
    "allowed_concurrent_scientific_units": [
      4,
      8
    ],
    "design_id_rule": "Recalculer le design_id sur le SHA-256 des octets définitifs du descripteur. Lier le manifeste source complet, le scellé source, la configuration, le profil mesuré et la matrice mise à jour. La proposition complète reste extérieure au hash du descripteur.",
    "proposal_decision": "PROPOSED_NOT_GRANTED",
    "placeholders_allowed": false,
    "output_state": "READY_FOR_JR04_SIGNATURE",
    "stop_rule": "Arrêter après scellement et remise des empreintes. Avant PRE_SCREEN et tout tirage, un JR04_TRAIN_DEV_GO distinct doit être signé et enregistré par C.",
    "final_artifacts": [
      "prompts/MATRIX-JR04-TRAIN-DEV.json",
      "prompts/DESCRIPTOR-JR04-TRAIN-DEV.json",
      "prompts/GO-JR04-PROPOSED.json",
      "prompts/SOURCE-MANIFEST-JR04-TRAIN-DEV.json",
      "prompts/SOURCE-SEAL-JR04-TRAIN-DEV.json",
      "prompts/PROFILE-JR04-TRAIN-DEV.json"
    ]
  },
  "reservation": {
    "state": "RESERVED",
    "owner_thread": "01a26862-5380-77b1-bcf4-1e4e099f4f5d",
    "scope": "TECHNICAL_PREPARATION_ONLY",
    "host": "scw-ia-baremetaliridium1",
    "route": "IA multi-CPU",
    "qualified_local_route": "C00_JR_LOCAL_CPU",
    "device": "cpu",
    "exclusive_compute_lock": "/home/m53/JEPA-Drift-experiments/logs/.jepa_execution.lock",
    "release": "Verified cgroup drainage and sealed preparation receipt. Timeouts alone do not release the reservation."
  }
}
~~~
