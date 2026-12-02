# Projet de RESUME_GO · Stream 32-D6 · HOLD et ALT_NULL

**DRAFT_UNSIGNED** · 2026-12-02 · Profil `D6_REDUCED_DESCRIPTIVE`.

La reprise démarre au journal scellé après `CAL`. Elle couvre 4 000 chemins `HOLD` et 4 000 chemins `ALT_NULL` pour les trois cellules effectives, avec les seuils `CAL` scellés. L’autorisation s’arrête au sceau `ALT_NULL`. [Reçu au sceau CAL](RECEIPT-stream-32-d6-run-reduced-cal-d57a7b46-20261202.md)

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
phases: [HOLD, ALT_NULL]
resume:
  journal_sha256: 6151838adfba01d8ab923c992f58b06141aa7e207e97cced0d563f688523f021
  journal_entries: 53
token: 1600cfb3-0ff8-4c90-8292-797b147842f3
researcher_signature: null
signed_at_utc: null
```

Le nouvel intent lie la preuve suivante au GO signé. Le solde couvre la réserve de 2 722 s CPU.

```yaml
receipt_sha256: 244aafb0533688551c5bfdf276b9f03580d0254fbf483624aa5a3b2a503599d5
token: d57a7b46-c45e-473e-8775-6dd095fb6ae7
debit_us: 216525385
remaining_us: 21383474615
journal_sha256: 6151838adfba01d8ab923c992f58b06141aa7e207e97cced0d563f688523f021
journal_entries: 53
```

Le SHA-256 de `CAL/PHASE.json` est `4943abb96efa3ec3c95ac5e7c07a5508f376adc5ef5ecba9878aa3f3fa5df73f`. Celui de `CAL/DERIVED.json` est `8dcee1cda7ef6ed8f77d45f40b1409e18eecf232a6ca62a91d01361040370673`. Le YAML et la capsule des sept blocs gardent les empreintes signées au lancement. [D6_RUN_GO initial](GO-stream-32-d6-run-reduced-d57a7b46-20261202.md)
