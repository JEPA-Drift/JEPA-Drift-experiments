# Byte mirror of GO-JR04-PREP-AMENDMENT-1.json

SHA-256 befbca426900b5918259450d1859d45c7044a4e4ea2987b9cd0a573164659dfc

~~~json
{
  "schema": "jepa_gaussian_repair/go_amendment/1",
  "kind": "JR04_PREP_GO_AMENDMENT",
  "parent_kind": "JR04_PREP_GO",
  "sequence": 1,
  "decision": "GO",
  "identity_class": "TECHNICAL_PREPARATION_ONLY",
  "authority": "Décision explicite du chercheur : autoriser les corrections F1–F5 et porter le plafond de préparation à 48 jobs CPU cumulés pour refaire RED, GREEN et les trois profils QUAL déjà définis par JR04_PREP_GO, à 1, 4 et 8 workers. La préparation se termine au dossier prêt à signer selon JR04_PREP_GO.",
  "authority_sha256": "992ef2641ba62c2807ca795d2aad5ede365980f3cf3bf268f02633fe790bf76b",
  "base_go": {
    "path": "/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209/GO-JR04-PREP.json",
    "sha256": "c23e9d2b6a120e3bc15b2bb0ed09546f1d9c896df5d7c3839368e6305753331e"
  },
  "predecessor_coordination_snapshot": {
    "path": "/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209/coordination.jr04-prep-amendment-1-predecessor.json",
    "sha256": "01d3f8287a5e39be9eafb589a375090c766f2286c623747447362404e5c5ab55"
  },
  "registered_at_utc": "2026-12-12T09:29:33Z",
  "writer_thread": "01a26860-43e4-7f51-a380-2717128f3e7a",
  "authorized_thread": "01a26862-5380-77b1-bcf4-1e4e099f4f5d",
  "worktree": "/home/m53/JEPA-jepa-gaussian-repair-20261209",
  "base_commit": "49ef98eff7201d418b484ef4ba1d16073174495a",
  "scientific_authority": false,
  "review_block": {
    "state": "BLOCKED_REVIEW",
    "verdict": "BLOCKED",
    "candidate_design_id": "d63bb78bc6c92e54ea615c901862b79db8058390fe4ea8382cd6d16a700523ba",
    "candidate_path": "/home/m53/JEPA-jepa-gaussian-repair-20261209/logs/jepa-gaussian-repair/jr04-prep/candidate",
    "candidate_digests": {
      "prompts/DESCRIPTOR-JR04-TRAIN-DEV.json": "d63bb78bc6c92e54ea615c901862b79db8058390fe4ea8382cd6d16a700523ba",
      "prompts/GO-JR04-PROPOSED.json": "83faf9b02e8da4b3a0638fd0dcf1e04490a2f11374bfe40dc2a9c5067ca07269",
      "prompts/MATRIX-JR04-TRAIN-DEV.json": "1d25c8617bd6311bd0becbfd9f1bc6a0dfcdfa0b68d4b7de8375d4732ef19beb",
      "prompts/PROFILE-JR04-TRAIN-DEV.json": "1fc5eb567a3ceb076ced7d4391fb4421e38d1bdf8dbc9f6e9a4e65e651f34a02",
      "prompts/SOURCE-MANIFEST-JR04-TRAIN-DEV.json": "6f3d5332fc20c4830e4ba545c6d15243ef7e0f3ffc828ad392254c8b60572bae",
      "prompts/SOURCE-SEAL-JR04-TRAIN-DEV.json": "ce05143d8c93bab7416187e36a2ab122491b87977167bcf7a1c8fc8a5523d022"
    },
    "blocked_path": "/home/m53/JEPA-jepa-gaussian-repair-20261209/logs/jepa-gaussian-repair/jr04-prep/candidate/W_C.blocked.json",
    "blocked_sha256": "219d1a6fa5ce39d7f93d04dd0711a3d1d950115c9d27ba52484294c0a58b6e02",
    "review_evidence_sha256": "eda23c9a6c53e869a46213e0469e27a58a3921a0934288f8e963e399a2286b9e",
    "review_session": "7ba556f2-71a6-4b38-b9d3-361ca72f551f",
    "worker_receipt_path": "/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209/jobs/7ba556f2-71a6-4b38-b9d3-361ca72f551f/job.receipt.json",
    "worker_receipt_sha256": "12ee8e23af630eba07e25d0a1f6ce4cfcaa0b75bebc2a68f21759d3c4d54bfe3",
    "transcript_sha256": "6252d7ade8f199827a4231b9e5b58dc03d0489186ac9918983ebcd76ab880b07",
    "important_findings": {
      "F1": "Record terminal nonfinite seed outcomes without aborting unaffected fits; keep integrity failures blocking.",
      "F2": "Bind DEV and the frozen evaluation handoff to the verified sealed replication checkpoint, preprocessing and readout.",
      "F3": "Implement the declared DEV comparators and preserve sealed per-path maxima and first-hit vectors.",
      "F4": "Bind CPU reservations to worker concurrency, verify consumption, and make retry and disk reservations consistent with the pool.",
      "F5": "Export the SPEC section 7 training, geometry, gate, probe, comparison and issue tables before sealing."
    },
    "scientific_draws": 0,
    "JR05_roles_opened": 0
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
      "Corrections F1–F5 dans les seules sources JR04 et leurs tests",
      "Mise à jour des références d’autorité et contrôles d’enveloppe du worker de préparation JR04",
      "Production du dossier candidat corrigé et du dossier final après PASS"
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
        "correction": "Enregistrer NONFINITE comme issue terminale de la seule seed affectée, compter cette seed une fois comme échec et laisser continuer les fits indépendants. Conserver les divergences G0 et d’intégrité comme blocages de phase. Ne jamais reseeder.",
        "evidence": "Test de fixture avec une seed NONFINITE et des fits voisins terminés, plus un cas d’intégrité bloquant."
      },
      "F2": {
        "correction": "Vérifier que DEV_READOUT utilise les poids et le prétraitement s,b scellés dans REPLICATION. Lier checkpoint_id, readout_id, calibration_id lorsque applicable et les digests amont dans les preuves DEV. Vérifier la même chaîne avant le gel FROZEN_JR_EVAL. Bloquer toute divergence.",
        "evidence": "Tests positif et négatifs avec substitutions de poids, de prétraitement ou de readout même lorsque les fichiers attendus existent."
      },
      "F3": {
        "correction": "Implémenter les comparateurs matriciels RANDOM_RES8 et PCA_HIST20. Sceller les maxima et les premiers franchissements par trajectoire avec leurs clés d’appariement et la censure, selon les rôles DEV et la matrice existants.",
        "evidence": "Tests de présence des comparateurs et relecture des vecteurs scellés par trajectoire sur fixtures."
      },
      "F4": {
        "correction": "Lier les réservations à la concurrence réelle du pool. Réserver au moins travailleurs × temps mural pour les unités concurrentes, vérifier la consommation cgroup, et inclure unités englobantes, enfants, stockage et scratch. Après incident technique, conserver les fits indépendants scellés et reprendre les seuls travaux autorisés depuis une frontière vérifiée et drainée, dans les soldes CPU, jobs, wall et disque. Documenter les limites de la reprise du dossier prospectif.",
        "evidence": "Tests de sous-réservation, décompte cgroup et disque, et reprise partielle d’un pool avec résultats indépendants déjà scellés."
      },
      "F5": {
        "correction": "Produire et sceller à EXPORT les dix tables JR04 applicables de la SPEC §7 avec les clés communes, échecs et exclusions. Utiliser les primitives FAIR existantes et vérifier le round-trip des CSV sur fixtures.",
        "tables": [
          "training_metrics.csv",
          "target_diagnostics.csv",
          "gradient_diagnostics.csv",
          "representation_diagnostics.csv",
          "readout_comparisons.csv",
          "probe_metrics.csv",
          "shift_sensitivity.csv",
          "health_gates.csv",
          "candidate_selection.csv",
          "issues.csv"
        ]
      }
    },
    "prior_candidate_rule": "Conserver les octets et preuves du candidat bloqué. Produire les nouveaux reçus, preuves de revue et candidat corrigé à des chemins distincts."
  },
  "budget": {
    "cpu_jobs": 48,
    "cpu_seconds_total": 7200,
    "wall_seconds_total": 3600,
    "ram_bytes": 68719476736,
    "disk_bytes_total": 4294967296,
    "gpus": 0,
    "gpu_seconds_total": 0,
    "gpu_memory_bytes": 0
  },
  "prior_prep_usage": {
    "cpu_jobs": 24,
    "cpu_usage_us": 699777861,
    "wall_seconds": 257,
    "memory_peak_bytes": 16601391104,
    "disk_external_retained_bytes": 46299898,
    "disk_external_peak_bytes": 22007939,
    "cpu_jobs_remaining": 24,
    "green_tests": 144,
    "closed_jobs": {
      "GREEN": {
        "phase": "GREEN",
        "session": "01fb088e-3ef4-4b22-b82d-7993c41e2361",
        "cpu_jobs": 7,
        "receipt_sha256": "4dfdb017a0e4ee6a8963bd03a416060132d0106599fe32b03f6cfb79f3ea5b6f",
        "reservation_sha256": "d5a3b8ab9377825ab5dce12b10b57ce17829eba6a7441996d5a589e42fc16d5f"
      },
      "PROFILE_1": {
        "phase": "PROFILE",
        "session": "e9757e69-41c1-4d69-8034-77d42757d68c",
        "cpu_jobs": 2,
        "receipt_sha256": "3dda173a5198ca2137ebdd74312128d25b4b3bee6c72288316fad12da106201b",
        "reservation_sha256": "1e2538679b9983a1a0b5d42c70103aaf0135282e40a6b8d1f50e3a5794ebb6e9"
      },
      "PROFILE_4": {
        "phase": "PROFILE",
        "session": "720bd1c2-7d98-434c-9255-7c8e610fccf8",
        "cpu_jobs": 5,
        "receipt_sha256": "5fd75152ffdc2103ce16d873c45c3d648cd84df6a422f1cc413f5e532a32b8e5",
        "reservation_sha256": "63d6d4059ec0087987e77a6d715bc23b0c5ff80889f70f17f9fd70631acf5af2"
      },
      "PROFILE_8": {
        "phase": "PROFILE",
        "session": "987bd0db-6b02-4610-b2bb-32bf8fc47ba8",
        "cpu_jobs": 9,
        "receipt_sha256": "732d4d861798bee4c730e7c584d1dbbc3365e6216275c2cd93a0009591f13bc9",
        "reservation_sha256": "19ccecc54068e2e1b83667499c39c97e23f6f7dcc6c49f666353e25e148786b7"
      },
      "RED": {
        "phase": "RED",
        "session": "2b86c031-5615-42d2-83df-bf2d9e847f92",
        "cpu_jobs": 1,
        "receipt_sha256": "6aa9eec4816ea3623baac55eba9c866d1152d379905c4d2c4bdaf04667d2c68c",
        "reservation_sha256": "3a773dffe1ab0ab86b224df654de2ab7bd9c1260b9703f0b9114c6243a9f1a40"
      }
    }
  },
  "requalification_cpu_jobs": {
    "RED": 1,
    "GREEN": 7,
    "PROFILE_1": 2,
    "PROFILE_4": 5,
    "PROFILE_8": 9,
    "total": 24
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
    "max_missions": 3,
    "missions_used": 1,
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
    "authorized_when": "Après GREEN des correctifs F1–F5 et scellement des trois profils QUAL. La prochaine W_C vérifie la résolution des cinq constats, en plus des preuves T03, T04, T09, T01 et T08.",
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
    "missions_remaining": 2,
    "remaining_missions_rule": "Deux missions restent dans le plafond de trois. Conserver les paramètres OAuth, le FD9 inutilisé, le réveil asynchrone et les règles 429 du GO initial."
  },
  "worker_registration": {
    "path": "tools/ops/jr04_prep.sh",
    "rule": "JR peut réépingler le chemin et le SHA du GO de préparation actif, le SHA courant du registre, le contrôle du statut d’amendement et la continuité du décompte. Conserver le contrôle de threads.jr, les reçus, FD9 et la notification asynchrone."
  },
  "oauth_expiry_check": {
    "checked_utc": "2026-12-12T09:29:33Z",
    "expires_utc": "2026-12-12T13:48:53Z",
    "margin_seconds": 15559,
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
    "stop_rule": "Arrêter après scellement et remise des empreintes. Avant PRE_SCREEN et tout tirage, un JR04_TRAIN_DEV_GO distinct doit être signé et enregistré par C."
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
