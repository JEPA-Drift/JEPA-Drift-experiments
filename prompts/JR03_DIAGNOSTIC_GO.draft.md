# JR03_DIAGNOSTIC_GO

**Décision `PROPOSED_NOT_GRANTED`**. Projet non signé destiné à C et au chercheur. Le reçu JR02 établit `READY_FOR_JR03_GO`. L’exécution scientifique exige un GO distinct signé et enregistré par C.

## Ancrages vérifiés

| Pièce | Empreinte |
| --- | --- |
| Commit de base JR | `49ef98eff7201d418b484ef4ba1d16073174495a` |
| Reçu terminal JR02, SHA-256 | `a5fd9555c8ed35585c2bd5c9faf3599bc1644de2ad20d212b998db7b8e09d354` |
| Qualification terminale JR02, SHA-256 | `327f1f54ab1b0f610d24257a9d2a174385f723f802aab8256d5620311fdfca0b` |
| Plan JR01, SHA-256 | `5314a8635caebc72681073537dd9232a3665394d58bf0b6cf7ada35c3a8e8f53` |
| SPEC effective, SHA-256 | `75ac94a3d356fb7698262d619d44a318a020f6173541c0d729ff4212e8f15cb6` |
| Scellé des sources JR02, SHA-256 | `55b5634fe50709d56e55a70ea20f432eca38f57c0504cf34a4c77e933b61549b` |
| Profil CPU JR02 à N=239, SHA-256 | `3e63e3518c9d89cc7ffd6f8e97575e9244f0ab4aa0c116629a2448f9609fed9b` |
| Reçu C00, SHA-256 | `c2f78550f53f4ebccad85e10823689488ecaa636abc53807b9fde8fb63e6d2e3` |
| Checkpoint primaire J03, SHA-256 config puis poids | `5237806462681d66304c8e57ae18fae1d169f6b856e899a92530ac378f658a43` |
| Manifeste J03 TRAIN, SHA-256 | `a143ba55a2d768621726bc9bb896e0bb3a0e6ed12b19d75579a6c1553ad9d611` |
| Manifeste J03 READOUT, SHA-256 | `9669c49505fef97868bbadcc67e9c316673b488726a5aa3685093c43eac2559a` |

## Périmètre et valeurs proposées

Population gaussienne historique à **N=239**, horizon 250, rupture à 1, `I*=0,25`, W128, `alpha=0,05`, `gamma_M=504`, `s²=0,0034068772765664954` et `λ_f=0,001`. Les quatre familles de trajectoires sont `F0_ISOTROPIC_RESIDUAL`, `F1_TAIL_RESIDUAL`, `F2_STRUCTURED_RESIDUAL` et `F_HEAD_RESIDUAL`. Les comparaisons partagent les mêmes trajectoires et masques au sein de chaque rôle.

| Phase | Allocation exacte proposée | Usage |
| --- | --- | --- |
| A · `DIAG_FROZEN_FIT` | 1 000 journées | Ajuster les paramètres de readout D0/D1/D2 et les probes sur checkpoint gelé |
| A · `DIAG_FROZEN_CHECK` | 1 000 journées indépendantes | Contrôler stabilité, parité, précision et géométrie hors échantillon |
| A · `DIAG_CAL_DEV` | 399 trajectoires nulles indépendantes à H=250 | Calibrer les seuils exploratoires par cellule |
| A · `DIAG_FROZEN_DEV` | 200 trajectoires nulles et 20 par famille de dérive, à H=250 | Comparer les readouts sur trajectoires appariées, à titre exploratoire |
| B · `DIAG_TRAIN` | 1 000 journées par régime | Fixer le prétraitement, les ancres et les témoins d=8 |
| B · `DIAG_VALID` | 500 journées par régime | Choisir le ridge selon la SPEC et sceller les témoins |
| B · `DIAG_TEST` | 1 000 journées par régime | Mesurer gains, plafonds et contrôles sur des journées tenues à part |

Pour B, appliquer les régimes de la SPEC §2. Les deux lectures du contrôle iid, avec et sans neutralisation, réutilisent les mêmes journées. Les témoins comprennent constante TRAIN, moyenne TRAIN par ID, latent nul et shuffle à masque fixé, oracle conditionnel, ridge à entrée exacte et goulot partagé d=8. L’oracle réserve la covariance vraie au diagnostic. La porte exige `G_ID≥0,10`, des bornes basses strictement positives pour les différences de MSE journalière face à ID et à la constante, et `Δ_shuffle>0` avec borne basse positive sur la banque. Utiliser 10 000 rééchantillonnages appariés par journée et la queue à 5 %. Sous contrôle strict, l’IC d’équivalence à 90 % de `G_const` doit tenir dans `(−0,02;0,02)`. La grille ridge est `{10⁻⁴, 10⁻³, 10⁻²}` avec tie `10⁻¹²` vers le plus grand ridge. Les décisions et arrêts suivent la SPEC §2.

Pour A, authentifier à nouveau le checkpoint, sa chaîne TRAIN/READOUT et les ancres avant utilisation. Gel des poids. D0 diagonal, D1 ZCA exact si la garde de stabilité passe, D2 en corrélation régularisée sur la grille `{0,01, 0,10}` et bras centre zéro de D0/D1. Si la dimension pleine est numériquement inadmissible, la règle D3 de la SPEC §3 fixe la dimension du contraste recalibré. Comparer les extractions en FP32 et clone FP64 sur des lots de 1 et 64 journées. L’absence de l’archive donne `HISTORICAL_CHECKPOINT_UNAVAILABLE` et B peut suivre sa chaîne indépendante si le GO le confirme. Une corruption majeure bloque A et B. Les gradients locaux nécessitent une autorisation distincte.

Graines fixées par la SPEC §1. Racine `2026121002`, tag `jepa-gaussian-repair/1`, étapes `DIAG_A` et `DIAG_B`, fits `1` et `2`, sentinelle `network=0`. Pour `DIAG_B` et l’usage `rows`, les ordinaux `0, 1, 2, 3, 4` identifient le primaire, l’innovation PC1 appariée, les innovations avec et sans couplage, puis l’indépendance stricte. Les chemins utilisent `ordinal=path_id`. Les usages distincts du bootstrap, des masques et des shuffles suivent la clé canonique de la SPEC. Le registre de graines final doit être scellé avant la première cohorte.

## Route, enveloppe et conditions d’inscription

Route proposée `C00_JR_LOCAL_CPU`, `.venv/bin/python` 3.12.9, NumPy 2.4.4, SciPy 1.17.1, Torch 2.14.1 CPU, un thread et une unité scientifique à la fois, sans GPU. Unité A plafonnée à 7 200 s et chacune de B_TRAIN, B_VALID et B_TEST à 1 800 s, délai d’arrêt inclus. Plafonds proposés de **4 unités, 12 600 secondes CPU, 12 600 secondes wall, 8 Gio RAM par unité et 4 Gio disque au total**. Ces plafonds sont des réservations à ratifier. Le profil de deux steps et huit trajectoires guide la route et les tailles de lots.

Enchaînements `PRE_DIAG → A` et `PRE_DIAG → B_TRAIN → B_VALID → B_TEST`. Chaque unité scelle son reçu et ses sorties avant consommation par la suivante. Reprise seulement à partir d’une frontière scellée, avec drainage attesté, mêmes ancrages et solde ratifié. Une interruption sans reçu reste réservée jusqu’à réconciliation par C. Le pic disque ou sa borne explicite couvre aussi tout scratch externe, avec un relevé distinct du volume retenu. FD9 couvre le calcul, le drainage et le scellement durable jusqu’à sa libération avant notification.

La configuration `configs/jr_gaussian.yaml` et l’entrée `experiments/jr_gaussian.py` qualifiées à JR02 sont dédiées à `QUAL`. Pour rendre le projet enregistrable, il reste à établir le dossier exécutable JR03 et à sceller son descripteur pré-tirage, le manifeste des sources du worker A/B, la configuration DIAG, le registre de graines et l’identité de l’environnement d’exécution. Leurs empreintes et le `design_id` JR03 restent à établir. Les empreintes JR02 ci-dessus attestent la qualification de référence.
