# Décision du chercheur — Porte 3A Student-t7 P1+P4

Le 28 novembre 2026, le chercheur a accepté le re-gel R11 et renouvelé le `RUNTIME_GO` limité à la Porte 3A. Il a également accordé le `RECONCILIATION_GO` du jeton `dec0fcd48cf74e8caa64c1aa00ee8c29`. `PILOT_GO`, `FULL_GO` et `GIT_CLOSEOUT_GO` sont absents. [Addendum A2](ADDENDUM-RECEIPT-stream-32-t7-p1-p4-tech-A2-20261128.md) · [Mandat d’exécution](CODEX-stream-32-t7-p1-p4-PROMPT_03.md)

## Arbitrages A2

- Les 66 sauts du lanceur historique et les six sauts faute de données (cinq D4 et un `PCA_FULL2000_TRIALS`) sont acceptés pour la Porte 3A. La validation complète sur `main` reste due après l’intégration fast-forward prévue au Prompt 4.
- Le chercheur accepte les trois mesures de `make check` au regard du budget de 300 s. Le relevé initial donne 1 219,67 s pour 3 073 réussites, le correctif A2 1 254,08 s pour 3 076 réussites, et le correctif R11 1 348,02 s pour 3 091 réussites. Les trois mesures seront consignées ensemble dans `docs/DEVIATIONS.md` lors de la clôture Git. [Vérification R11](../logs/stream-32-t7-p1-p4/a2/r12-affinity.make-check.log)

## Périmètre initial de la Porte 3A, avant correctif

| Design | Identifiant approuvé | SHA-256 du YAML brut |
| --- | --- | --- |
| QUAL_SMOKE | `6614e987f784704b5e2e439f7b2cdb83289048637ad4e9248863150b3831aef9` | `e766ea62ed07fe0e4193c786c5afff8554fb9e804462f6a82b4b82f00485a941` |
| QUAL_CAL10K | `c08001521e476aec6ece28d417303a358046ade50cc643e29a85ad438edd2d1d` | `e26f4f1b5cb62ef6b39204fd9528e84b4bd298faf01f2659a90b84ce27650b83` |

Les deux YAML bruts restent à `authorization: null`. Seules les configurations dérivées sont destinées à l’exécution. Le premier manifeste A2 comptait 31 entrées et portait le SHA-256 `59ac77beae3793bb6f24117cc5a26d1f24e131a48a3c71bc16049f4ab41da4ed`. [Manifeste initial](../logs/stream-32-t7-p1-p4/a2/initial-freeze/r12-frozen-qualification.sha256)

L’enveloppe retenue fixe un worker, `MemoryMax=8 GiB`, un plafond de 7 200 s CPU par ledger de racine, un plafond mur par invocation de 2 700 s et un budget global Porte 3A de 14 400 s CPU à suivre à chaque admission sur l’ensemble des racines. Les variables sont `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_CBWR=COMPATIBLE`, `PYTHONHASHSEED=42` et `MPLBACKEND=Agg`.

1. Exécuter QUAL_SMOKE en continu de SETUP à FINAL, avec CAL groupé, NULL_PLAN applicable, HOLD en blocs de 100, ALT et publication atomique.
2. Interrompre et reprendre QUAL_SMOKE sur une racine distincte, avec le même design et les mêmes graines. Vérifier la réutilisation du premier groupe CAL sans nouveau scan, puis l’égalité des CSV, sidecars et `realization_id` avec le continu.
3. Exercer l’arrêt propre avant partition faute de réserve, le kill après une partition commitée et la coupure entre le renommage de la publication et FINAL sur une fixture distincte.
4. Exercer la perte de mesure CPU avec drainage cgroup prouvé et débit prudent. Soumettre au chercheur le jeton, le reçu, l’inventaire et le crédit résiduel pour la décision écrite de reprise ou de réconciliation requise.
5. Exécuter les audits indépendants `--pre-alt` et `--alt` avec deux rapports et vérification du sceau. Contrôler `MANUAL_FALLBACK`.
6. Exercer QUAL_CAL10K sur `FITTED_LW_T7` avec N=239, H=250, K=20 et CAL=10 000. Mesurer les durées des phases, scans, sérialisation et relecture, le pic mémoire cgroup et la marge avant échéance. Arrêter après le scellement de `CAL.json` avec zéro génération et lecture ALT.

L’orchestration prévoit un lancement détaché `systemd-run --user`, un seul cliché de 15 s maximum et la fin du tour. Aucun appel Claude n’est autorisé dans la boucle. En cas de défaut bloquant avant le 29 novembre 2026 à 11:00 UTC, l’exécution s’arrête, les sources gelées restent intactes et Vibe requiert une autorisation préalable. La réception runtime doit documenter les mesures cgroup, les critères des §4.3 et §4.5, la suffisance de la sonde et l’enveloppe Full proposée. Le Pilote et le Full restent fermés.

## Premier préflight mémoire et arbitrage

Les descripteurs initiaux recalculés et les deux YAML bruts concordaient avec les SHA-256 et les identifiants initiaux. Chaque descripteur contient une enveloppe de 8 GiB, 2 h CPU, 2 700 s mur et un worker. Le lanceur exige l’identité de l’enveloppe avec le GO et applique cette valeur à `MemoryMax`. Le calcul à blanc ci-dessous ne change que la mémoire. Les empreintes des plans de graines restent identiques. [Descripteur QUAL_SMOKE initial](../logs/stream-32-t7-p1-p4/a2/initial-freeze/r12-describe-qual_smoke.json) · [Descripteur QUAL_CAL10K initial](../logs/stream-32-t7-p1-p4/a2/initial-freeze/r12-describe-qual_cal10k.json)

| Design | Identifiant calculé lors du premier préflight à 32 GiB |
| --- | --- |
| QUAL_SMOKE | `8a88c6319ffaa6bfc7dfee2b50a587a6676e7345317765f3a6b55327e5f1a5b8` |
| QUAL_CAL10K | `6a93cae7cc5ada1211ccd817412115cce0ed00cbfc032d9b906c4d8b1769763b` |

L’arbitrage écrit retient 8 GiB et les deux identifiants du manifeste A2. Les variantes à 32 GiB ci-dessus appartiennent au premier préflight.

## Chemins des décisions et de l’admission

Les chemins ci-dessous accueillent les décisions, les intents et les configurations dérivées d’exécution. Les trois racines sont distinctes. L’échéance applicative reprend les 2 000 s du plan A1. Les réserves de départ par groupe CAL sont de 180 s CPU et mur pour QUAL_SMOKE et de 900 s CPU et 1 000 s mur pour QUAL_CAL10K. Ces valeurs restent à qualifier par les mesures. [Plan A1](plans/plan-32-t7-p1-p4.md) · [Préflight initial archivé](../logs/stream-32-t7-p1-p4/a2/3a-runtime-intents-preflight.log)

| Racine | GO JSON | Intent | YAML dérivé |
| --- | --- | --- | --- |
| QUAL_SMOKE continu, racine v2 | [GO](GO-stream-32-t7-p1-p4-qual-smoke-continuous-v2-20261128.json) | [Intent](INTENT-stream-32-t7-p1-p4-qual-smoke-continuous-v2-20261128.json) | [YAML](../configs/pca_info_online_t7_p1_p4_qual_smoke_continuous_v2_authorized.yaml) |
| QUAL_SMOKE interrompu et repris | [GO](GO-stream-32-t7-p1-p4-qual-smoke-resumed-20261128.json) | [Intent](INTENT-stream-32-t7-p1-p4-qual-smoke-resumed-20261128.json) | [YAML](../configs/pca_info_online_t7_p1_p4_qual_smoke_resumed_authorized.yaml) |
| QUAL_CAL10K | [GO](GO-stream-32-t7-p1-p4-qual-cal10k-20261128.json) | [Intent](INTENT-stream-32-t7-p1-p4-qual-cal10k-20261128.json) | [YAML](../configs/pca_info_online_t7_p1_p4_qual_cal10k_authorized.yaml) |

## Défaut bloquant reproduit avant lancement

Le CLI producteur en mode `smoke` appelle `export_payloads` avec l’argument `descriptive_rows` par défaut. Le témoin exécuté sur les entrées FAIR synthétiques produit une seule ligne dans `aggregates.csv`, sans colonne `record_kind`. Le lecteur indépendant refuse cet en-tête. Sa vérification attend également 28 lignes de contrastes, soit sept paires pour chacune des quatre familles, en plus de l’agrégat. La fixture A2 positive construisait explicitement ces lignes hors du CLI. [Témoin du refus](../logs/stream-32-t7-p1-p4/a2/3a-qual-smoke-cli-audit-witness.log)

La suspension est intervenue avant la première admission. Le débit global et les réservations étaient nuls. Le chercheur a autorisé la correction A2, suivie du re-gel. Les trois GO JSON sont passés à `RUNTIME_GO_SUSPENDED` jusqu’au mandat écrit ci-dessous.

## Mandat actif après le re-gel R11

| Design | `design_id` | SHA-256 du descripteur JSON | SHA-256 du YAML brut |
| --- | --- | --- | --- |
| QUAL_SMOKE | `82f1d3d0d6913dce28ad2eaf3c9854648818bb718b9e89bbb36e7631e96072d9` | `fa56815846ff85a5a3f392e679e70bed7695dde3a950374fff9e82c61c8b05a5` | `e766ea62ed07fe0e4193c786c5afff8554fb9e804462f6a82b4b82f00485a941` |
| QUAL_CAL10K | `efd67ea782ecb38134d08958406cfd9569810957d8b341c8e98afd517d3816ff` | `5544189be75e8d8ba00616a2186271ad368a184ddd16d47437c0fba7320aca9d` | `e26f4f1b5cb62ef6b39204fd9528e84b4bd298faf01f2659a90b84ce27650b83` |

Le manifeste actif compte 31 entrées et porte le SHA-256 `117f1ac1ca5865b00e4fedf09bb27ae75a8aba1e16ab5313a6db745761126da8`. Les quatre YAML bruts restent à `authorization: null`. L’enveloppe de 8 GiB et les six scénarios ci-dessus s’appliquent. L’interruption du témoin repris intervient après le commit de `CAL COMMON` et avant celui de `S2_DEV`. La réception runtime s’arrête à la décision écrite sur la dispense de Pilote et le `FULL_GO`. [Manifeste actif](../logs/stream-32-t7-p1-p4/a2/r12-frozen-qualification.sha256) · [Descripteur QUAL_SMOKE](../logs/stream-32-t7-p1-p4/a2/r12-describe-qual_smoke.json) · [Descripteur QUAL_CAL10K](../logs/stream-32-t7-p1-p4/a2/r12-describe-qual_cal10k.json)

Sur l’hôte sans délégation `cpu`, le lanceur vérifie l’affinité monocœur et `cpu.stat`. La sonde acceptée a mesuré 0,996733 CPU-s/s sur quatre threads, pour une limite de 1,05, avec `memory.max = 8589934592` et zéro événement mémoire. [Sonde](../logs/stream-32-t7-p1-p4/a2/r12-affinity.probe.log)

## Réconciliation et crédit de la racine continue

Le `RECONCILIATION_GO` couvre le reçu de SHA-256 `ecbc69441f08bc8460a2ec5f58449e89d6ec30dd218d7e1dde506140eda2ec9b` sous le binding `9d04818ff9ceb03cd4028c233fd77f63e60d9b707e61834b92c45386d6d5759b`. Le cgroup est drainé, l’état est `KILLED`, l’inventaire staging/publication est vide, et le débit de 2 722 s CPU est entériné pour 0,998780 s mesurée. Le ledger, le reçu, l’intent et l’ancien binding restent intacts. [Décision de réconciliation](RECONCILIATION_GO-stream-32-t7-p1-p4-qual-smoke-continuous-20261128.json) · [Reçu scellé](../logs/stream-32-t7-p1-p4/runs/qual-smoke-continuous/invocations/receipts/dec0fcd48cf74e8caa64c1aa00ee8c29.json)

La racine propre `qual-smoke-continuous-v2` utilise son nouvel intent, avec un plafond d’admission effectif de 4 478 s CPU lié à ce nouvel intent. Le garde d’admission sous le verrou partagé déduit les écritures du ledger natif de ce crédit et compte l’ancien débit dans l’enveloppe globale. Avant la nouvelle admission, celle-ci dispose de 11 678 s CPU. Chaque nouvelle invocation requiert une réservation de 2 722 s CPU. [Ancien intent](INTENT-stream-32-t7-p1-p4-qual-smoke-continuous-20261128.json)

Les trois intents actualisés passent le préflight natif. Le garde vérifie les crédits de racine et global avant de transmettre l’invocation au superviseur gelé sous le même verrou. Le ledger du superviseur conserve le plafond du descripteur de 7 200 s. Le garde applique le plafond effectif de 4 478 s à chaque admission sur `qual-smoke-continuous-v2` et le consigne avec l’empreinte de l’intent. [Garde d’admission](../logs/stream-32-t7-p1-p4/a2/3a-admission.py) · [Préflight signé R11](../logs/stream-32-t7-p1-p4/a2/3a-runtime-intents-affinity-preflight.log)

## Clôture 3A et décision suivante

Le chercheur accepte la réception runtime et l’écart restant sur le coût d’une reprise complète à CAL=10 000. La dispense de Pilote et l’ouverture limitée de la Porte 3C figurent dans le mandat Full distinct. Les ledgers 3A restent clos avec un débit cumulé de 11 689,434798 s CPU. [Réception 3A](RECEIPT-stream-32-t7-p1-p4-runtime-3A-20261128.md) · [FULL_GO](GO-stream-32-t7-p1-p4-full-20261128.md)
