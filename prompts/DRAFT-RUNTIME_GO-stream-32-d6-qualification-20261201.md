# Projet de RUNTIME_GO · Stream 32-D6 · qualification synthétique

**DRAFT_UNSIGNED** · 2026-12-01 · Une décision et un jeton distincts par invocation.

```yaml
schema_version: pca_info_online/d6/authority/1
stage: RUNTIME_GO
decision: PROPOSED
state: DRAFT_UNSIGNED
stream: 32-d6
worktree: /home/m53/JEPA-stream-32-D6
base_git: 519eaf5f3e229e0ca02e951955e58c804571f10d
scope: SYNTHETIC_QUALIFICATION
profile: null
design_id: null
seed_plan_sha256: null
phases: null
envelope_sha256: 0f2abfa137462b1b569d9ac0d87e79ac3b9036c60b8b265e416063a2ffef16ee
input_sha256: 98d0e9cca20da8839fa021c5c33ee4c9dd336c435b0d4ddb3fdc08b6802e923a
resume: null
token: null
researcher_signature: null
signed_at_utc: null
```

Le chercheur choisit un profil, renseigne les quatre champs associés et signe une décision séparée. L’intent au format JSON lie les octets du GO signé, du YAML et de la capsule par leurs SHA-256. La branche de l’intent est `refs/heads/stream-32-d6`. La capsule attendue sous `logs/stream-32-d6/qualification/<profile>/fixture/source_freeze.json` a pour SHA-256 `72a359261a8dbd3afbd53248e7d4317b0aceac4a7ac4972347b705a61f80b703`. Le YAML de qualification porte `authorization: null` et le SHA-256 `94f96c85202c1cb89bd33f37f822b7d16ef74fe63ffe31ec0f740973548998e4`. [YAML de qualification](../configs/pca_info_online_d6_qual_synthetic.yaml)

| Profil | `design_id` | `seed_plan_sha256` | Phases |
| --- | --- | --- | --- |
| `qual-smoke` | `f2261a7c4afdf7392cc85936c041620b5bb47cd0bce666667ec73890ff392531` | `68a564b7478ebd5ff5e870e8b75bb4462d548457e75007b5bd0d893bb6899ea3` | `[SETUP, DEV, CAL, HOLD, ALT_NULL, ALT, FINAL]` |
| `qual-cal10k` | `8e973ab9ac0deec928af5b5680d5031d518101619a15bb4d6b02b34fc30c258b` | `1d0c94af0930d6a014b3cd87fa724f0fdc64830853ae5542ee5344b352e4a80c` | `[SETUP, DEV, CAL]` |

## Vérifications proposées après signature

- `qual-smoke` utilise une fixture de 239 actifs, avec `H=250` et `K=20`. Il passe par les deux audits et la publication dans le répertoire privé de qualification. Les cas alias exact et priors distincts sont couverts par les fixtures. Les essais de reprise exigent un `RESUME_GO` lié au reçu et au journal exacts. La comparaison porte sur les SHA du préfixe et des exports.
- `qual-cal10k` exerce deux priors distincts et six cellules sur les mêmes 10 000 chemins de CAL. Le scellement CAL précède la clôture. Les gardes refusent HOLD et ALT pour ce profil.
- Le lanceur mesure le CPU, le wall, le pic et les événements de la mémoire, l’espace disque, le débit et la réconciliation. Il vérifie l’exécution sur un CPU, la conservation des compteurs dans la slice jusqu’au drainage, l’ordre reçu / verrou / rappel et la voie `MANUAL_FALLBACK`. Toute perte de mesure entraîne un arrêt et un débit conservateur.
- L’enveloppe scellée prévoit 21 600 CPU-s au total, une réserve de 2 722 CPU-s par invocation, une deadline application de 2 000 s, une limite systemd de 2 700 s, une grâce de 20 s, 8 GiB de mémoire et au moins 2 GiB libres. La revue d’admission applique un facteur de 1,30 au CPU et au wall observés et exige au moins 20 % de marge mémoire. Les sous-lots ont 128 lignes et les partitions au plus 1 000 lignes. La limite stricte par fichier est inférieure à 50 Mio. [Plan D6](plans/plan-32-d6.md)
