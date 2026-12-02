# Projet de D6_RUN_GO · Stream 32-D6 · profil réduit

**DRAFT_UNSIGNED** · 2026-12-02 · Première invocation `[SETUP, DEV, CAL]`.

Le profil réduit est proposé sur la base de l’extrapolation avec marge de 30 %. Le bloc le plus long est estimé à 1 059 s de scan et de relecture, pour une limite applicative de 2 000 s. Le calcul du candidat, les diagnostics et le bootstrap à l’échelle de la campagne restent à mesurer. La signature engage explicitement ce design réduit. Les exercices hôte de reprise aux frontières `CAL` et `ALT_NULL` et de comparaison des empreintes restent ouverts. [Bilan 3A](RECEIPT-stream-32-d6-3A-consolidated-20261202.md)

```yaml
schema_version: pca_info_online/d6/authority/1
stage: D6_RUN_GO
decision: PROPOSED
state: DRAFT_UNSIGNED
stream: 32-d6
worktree: /home/m53/JEPA-stream-32-D6
base_git: 519eaf5f3e229e0ca02e951955e58c804571f10d
scope: D6_CAMPAIGN
profile: D6_REDUCED_DESCRIPTIVE
design_id: 04e606a47c780a00bf4c6beaade2a1d94bb9d0486c95f251f8dee7e1cff8c86e
seed_plan_sha256: 2c99f2dc30f1da34e2e8fda6c8ca27da068e5315d8e0a0d55000cbfd8979172e
phases: [SETUP, DEV, CAL]
envelope_sha256: 0f2abfa137462b1b569d9ac0d87e79ac3b9036c60b8b265e416063a2ffef16ee
input_sha256: 627fa2d743c6ac49ff11b102ca0d51db929ccb3ab766f401614e642222afb322
resume: null
token: d57a7b46-c45e-473e-8775-6dd095fb6ae7
researcher_signature: null
signed_at_utc: null
```

| Pièce liée par l’intent ou par le descripteur | SHA-256 |
| --- | --- |
| `configs/pca_info_online_d6_draft.yaml` | `425fbd19a8e9893dd97737acbf29f17bb662206116214343afc583dbccaea101` |
| `logs/stream-32-d6/a2/hash-only-source-freeze.json` | `96a04c514348c06b2174c33f2aec7885bcf44aa64336fe315859529b8df63162` |
| Calendrier des sept blocs | `99117b3ff427865ed21abba659db35141c5d9cb3db1588f6c208d60297400581` |
| Descripteur réduit, sortie CLI complète | `4bbd8d494932f3de57580d53679d0117e6042d90573e70968449c1b737ad0ebb` |
| `experiments/pca_info_online_d6.py` | `a0144d1205b66b752ff130c5d1cb90929f7e484c284d002b10bf2c52e0f06468` |
| `tools/ops/audit_stream32_d6.py` | `0afb9b8c6dbcd4ed706b0c7bfa965828145076e69431bbce5141485ce783988c` |
| `tools/ops/stream32_d6_runtime.py` | `165590c706e60dd30dc98366a298818f976dcfb75b990c355ef9ab2ffc9e2135` |
| `tools/ops/run_stream32_d6.sh` | `d6e0fc5af8fd0297c6c0c069012c6cdd79a53a4103597c3c63fcb2b1a68046ed` |
| Reçu technique A2 du 2026-12-01 | `20d7c61c412f833e98859915a5bd98a27273ea42dfde4d92c08d543c4e50977e` |
| Décision Option A | `3fdfdc99249a06de188c9f6b9beea06de1d2bef9513a184d92751ecae840747f` |

Le profil fixe `DEV_NULL=1000`, `DEV_ALT=200` par famille, `CAL=HOLD=ALT_NULL=4000`, `ALT=1000` par famille et 10 000 rééchantillonnages par famille. La première invocation s’arrête au sceau `CAL`. Les groupes suivants `[HOLD, ALT_NULL]`, `[ALT]` et `[FINAL]` exigent chacun un `RESUME_GO` lié au reçu et au journal alors disponibles. L’enveloppe conserve 2 722 s CPU de réserve par invocation, 21 600 s CPU au total, 2 000 s de limite applicative, 2 700 s sous systemd et 8 Gio de mémoire.

La décision sur la recevabilité du worktree pour la campagne doit garder visible le statut `PENDING_POST_FAST_FORWARD` de T7 sur `main`. Les autorités `RECEPTION_GO` et `GIT_CLOSEOUT_GO` sont absentes.
