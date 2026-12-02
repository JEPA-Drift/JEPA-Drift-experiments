# Projet de RESUME_GO · Stream 32-D6 · ALT

**DRAFT_UNSIGNED** · 2026-12-02 · Profil `D6_REDUCED_DESCRIPTIVE`.

La signature proposée autorise expressément le worker `[ALT]` à exécuter l’audit indépendant `PRE_ALT` dans cette invocation, sous verrou et avec mesure cgroup. Le worker doit enregistrer et vérifier le sceau `PASS` avant tout tirage ou partition `ALT`. La demande scellée porte le SHA-256 `c811f13b3e684f2a0622291df524fbe571713f1df3edf4fdcf71438e4dbeb309`. Le préfixe `ALT_NULL` apparié porte le SHA-256 `9a48983301d25aa49f2dc6f9daf8e66bf19a7ca05f9ea163bdf3443a413b968c`. [Reçu au sceau ALT_NULL](RECEIPT-stream-32-d6-run-reduced-alt-null-1600cfb3-20261202.md)

```yaml
schema_version: pca_info_online/d6/authority/1
stage: RESUME_GO
decision: PROPOSED
state: DRAFT_UNSIGNED
stream: 32-d6
worktree: /home/m53/JEPA-stream-32-D6
base_git: 519eaf5f3e229e0ca02e951955e58c804571f10d
scope: D6_CAMPAIGN
profile: D6_REDUCED_DESCRIPTIVE
design_id: 04e606a47c780a00bf4c6beaade2a1d94bb9d0486c95f251f8dee7e1cff8c86e
seed_plan_sha256: 2c99f2dc30f1da34e2e8fda6c8ca27da068e5315d8e0a0d55000cbfd8979172e
envelope_sha256: 0f2abfa137462b1b569d9ac0d87e79ac3b9036c60b8b265e416063a2ffef16ee
input_sha256: 627fa2d743c6ac49ff11b102ca0d51db929ccb3ab766f401614e642222afb322
phases: [ALT]
resume:
  journal_sha256: 4b7c8301439f129cca1df200f2f6c7898386ebc3d8052f8cacb32fe048fe0504
  journal_entries: 119
token: 4094c18c-7cc9-49d3-8758-b5da9da7c711
researcher_signature: null
signed_at_utc: null
```

Le nouvel intent lie la preuve suivante au GO signé.

```yaml
receipt_sha256: bd9939d02aa61af24ace0789d1072fedbf4235e2c1729bfcf5ac62031135810d
token: 1600cfb3-0ff8-4c90-8292-797b147842f3
debit_us: 161839780
remaining_us: 21221634835
journal_sha256: 4b7c8301439f129cca1df200f2f6c7898386ebc3d8052f8cacb32fe048fe0504
journal_entries: 119
```

Les contrôles nuls préliminaires sont tous `NULL_FAILED`. Après un `PRE_ALT PASS`, la collecte d’ALT reste descriptive aux FPR atteintes, avec 1 000 injections par famille et les seuils `CAL` scellés. L’autorisation s’arrête au sceau `ALT`.
