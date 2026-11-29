# Décision du chercheur — Porte 3C Student-t7 P1+P4

Le 28 novembre 2026 UTC, le chercheur accepte la réception de la Porte 3A, avec 16 `PASS` sur 16 au §4.3 et 10 `PASS` sur 11 au §4.5. Il accepte explicitement l’écart sur le coût d’une reprise native complète à CAL=10 000. La relecture du CAL scellé a pris 11,822 ms, le témoin repris a réutilisé `CAL COMMON`, et la sonde a exercé les deux groupes de 10 000 avec 694,602425 s CPU, un pic cgroup de 3,804340 GiB, zéro événement mémoire et 1 302,046977 s de marge applicative. [Réception 3A](RECEIPT-stream-32-t7-p1-p4-runtime-3A-20261128.md) · [Télémétrie CAL10K](../logs/stream-32-t7-p1-p4/runs/qual-cal10k/invocations/a1f61f55d7ac4c45adb61ba4323b922c.cal10k-telemetry.json)

Le chercheur dispense par écrit le Pilote scientifique `e06eba1fd150d419dd209c0f37759a2634c7cd73cb9c542570c137c8d4418786`. Le Pilote n’a pas été exécuté et aucun résultat Pilote n’est revendiqué. Le `FULL_GO` ouvre uniquement la Porte 3C. `GIT_CLOSEOUT_GO` reste absent. [Mandat §6–11](CODEX-stream-32-t7-p1-p4-PROMPT_03.md#6-porte-3c--full-student-t7-p1p4)

## Identités autorisées

| Élément | Identité ou SHA-256 |
| --- | --- |
| `design_id` | `f80be9468647530d3875c2cf0cd76db4f8db6c7f500906d9ec7c0520fae44c8e` |
| `seed_plan_sha256` | `a358077a5cb8637e28670db4bfaf66d6540126d53c1a93df70507adad1a0da83` |
| Descripteur Full | `24b17841e9340047f73a263993707846fd62bc953fd643aad536069827135f96` |
| YAML brut | `511f13cdbd2a82bb44bb14bb9dbf293a85481260f730f2eb5edd061fcc59a97e` |
| Manifeste de gel, 31 entrées | `117f1ac1ca5865b00e4fedf09bb27ae75a8aba1e16ab5313a6db745761126da8` |

Le YAML brut conserve `authorization: null`. Le GO machine lie les empreintes du code et des outils à l’intent qui référence le YAML dérivé. Le staging et les journaux sont sous `logs/stream-32-t7-p1-p4/runs/full/`, la publication sous `results/pca_info_online/t7-p1-p4-full/`. [Descripteur](../logs/stream-32-t7-p1-p4/a2/r12-describe-full.json) · [Gel](../logs/stream-32-t7-p1-p4/a2/r12-frozen-qualification.sha256) · [GO machine](GO-stream-32-t7-p1-p4-full-20261128.json) · [Intent](INTENT-stream-32-t7-p1-p4-full-20261128.json) · [YAML dérivé](../configs/pca_info_online_t7_p1_p4_full_authorized.yaml)

## Périmètre descriptif

`FITTED_LW_T7`, `FIT_CONDITIONAL`, N=239, `RESIDUAL`, `fit_id=0`, H=250, K=20, T_fit=1 000, I_star=0,25 en proxy gaussien, alpha=0,05, gamma_M=504, marge FPR ±0,01, `eps_v=0.01`, marge HEAD de 10 % et B=10 000. Les quatre familles sont `F0_ISOTROPIC_RESIDUAL`, `F1_TAIL_RESIDUAL`, `F2_STRUCTURED_RESIDUAL` et `F_HEAD_RESIDUAL`. Les trois politiques sont `ONLINE_INFO_MIX_W128`, `ONLINE_PREFIX_MIX_W128` et `FULL_K`. `s2_dev` est sélectionné exclusivement sur DEV parmi les multiplicateurs `{1, 4, 16, 64}`. Un alias conserve trois cellules uniques.

CAL utilise 10 000 observations par cellule effective. Les groupes COMMON et S2_DEV partagent le cohortage `CAL_NULL` et sont scellés séparément si distincts. Le NULL_PLAN utilise 2 000 observations indépendantes, `m=3`, `eta=0.10`, `beta=0.20`, `n_min=2000`, `n_cap=20000`. HOLD est figé avant production et découpé en blocs d’au plus 1 000. ALT utilise 2 000 nouvelles observations par famille. Le périmètre exclut gamma_M=5000, D6 et les lectures confirmatoires.

## Enveloppe d’exécution

Un worker sur un seul CPU vérifié, `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_CBWR=COMPATIBLE`, `PYTHONHASHSEED=42`, `MPLBACKEND=Agg`, `MemoryMax=8 GiB`. Plafond de 2 700 s mur par invocation et 21 600 s CPU cumulées sur le ledger Full. Échéance applicative de 2 000 s issue de la proposition acceptée dans la réception runtime. La réservation initiale du lanceur est de 2 722 s CPU. Les réserves de chaque groupe CAL dans l’intent sont 900 s CPU et 1 000 s mur.

Les invocations se lancent en unité utilisateur détachée, sous le verrou partagé. Toute interruption conserve son préfixe et exige la décision écrite de reprise ou de réconciliation applicable au jeton. Après `FINAL`, l’auditeur scelle `--pre-alt` avant toute lecture ALT par l’auditeur et l’analyse. La réception s’arrête après les deux audits, le rapport scientifique, le point de décision F2 et les mises à jour documentaires. Les décisions Git et D6 restent fermées.
