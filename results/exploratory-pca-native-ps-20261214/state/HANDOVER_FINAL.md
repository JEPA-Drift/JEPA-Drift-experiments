# HANDOVER_FINAL — RECOVERY-20261214

Clôture documentaire par D_R, sous authority/R00_USER.txt et R01. Aucune publication, aucun commit,
aucune intégration Git. Le pipeline officiel P21→P22 reste BLOCKED_CONTRACT_INCOMPATIBILITY.

## Objectifs et statut

Objectif : fournir au point hebdomadaire du lundi 14 décembre 2026 (1) un dossier de résultats tiré de
la qualification MOSUM P02 déjà exécutée, sans nouveau tirage, et (2) un rejeu natif exploratoire
PS_EW + PCA sous identité distincte, sans appeler le runner P22 bloqué.

Statut de clôture : CLOSED_DOCUMENTARY. Statut scientifique du satellite :
EXPLORATORY_PENDING_VALIDATION. Statut de réception : RECEIVED_WITH_LIMITS. Aucune porte officielle
(C.PATCH, D.TESTS, D.PATCH, WC.1) n'a été franchie.

## Séquence réellement exécutée

| Mission | Destinataire | Soumission UTC | Reçu terminal | CPU mesuré |
| --- | --- | --- | --- | ---: |
| R00 | D sortante | 2026-12-13T22:57:22Z (mtime déclaré) | QUIESCENT, 23:13:13Z | 0 |
| R01 | D_R | reçu 23:14Z (horodatage de soumission non transmis) | mandat en vigueur | 0 |
| R02 | C 01a26871-0711-7d03-8fdb-94ddb7777718 | 23:15:40Z | EVIDENCE_READY, 23:24:16Z | 1 354 443 µs |
| R03 | P 01a26b06-2f2d-78c0-b4f2-a82c014101a4 | 23:25:03Z | COMPLETE, 23:37:07Z | 55 206 835 µs |
| R04 | C 01a26871-0711-7d03-8fdb-94ddb7777718 | 23:40:24Z | RECEIVED_WITH_LIMITS, 23:49:45Z | 416 594 µs |
| R05 | D_R (soi-même) | — | appliqué dans ce mandat | 0 |

Chaque mission a été transmise une seule fois. Aucun retry, aucune mission enfant, aucune revue
non planifiée, aucun nouveau Codex, aucune instance Claude Code. Identifiants de messages Codex :
R02 01a271b0-c844-7a83-85f2-5ee3b82fe056, R03 01a271b9-5d78-7fc2-ae41-abd15f6890ea,
R04 01a271c7-6c3f-7df1-9fa8-0af5957456e6. Payloads exacts conservés sous state/dispatch/.

## Environnement vérifié

- D_R : Mistral Vibe CLI 3.2.3, répertoire home:JEPA-Drift-experiments, session neuve sans reprise.
- C : codex-cli, thread 01a26871, cwd home:JEPA-Drift-experiments, sandbox disabled, approval never.
- P : codex-cli, thread 01a26b06, cwd home:JEPA-pca-native-ps-20261208.
- Canal : `codex queue --thread <UUID> --message <payload> --resume -C <dir>` (codex-cli 0.177.1 local,
  démon app-server 0.177.4). Lecture : analyse des rollouts JSONL par offsets d'octets cumulés.
- Paquet de reprise : `sha256sum -c PACKAGE_SHA256SUMS.txt` OK sur 13 fichiers.
- Verrou canonique repo:logs/.jepa_execution.lock : libre à l'ouverture et
  à la clôture (fuser -v), jamais supprimé, recréé ni forcé.

## État Git

- main : HEAD 49ef98eff7201d418b484ef4ba1d16073174495a, arbre propre, aucun commit par la reprise.
- Worktree P : HEAD 89cb4eaffe6efcc7381502aaa272f505fc23afb5, branche stream-pca-native-ps-20261208,
  13 entrées non suivies inchangées, aucune écriture de la reprise.
- Aucun add, commit, merge, push, rebase, stash, reset, ni suppression de worktree.

## Artefacts et empreintes

Inventaire complet : state/ARTIFACT_SHA256SUMS.txt (l'inventaire ne s'auto-hache pas ; son propre
SHA-256 est donné dans le retour final). Pièces structurantes :

| Pièce | Rôle |
| --- | --- |
| evidence/RESULTS_EXISTING.md, mosum_null.csv, mosum_recovery.csv, strong_shift_summary.csv, SOURCES.json | dossier MOSUM livré par C |
| state/C_EVIDENCE_RECEIPT.json, state/C_HANDOFF.md | reçu et passation de C |
| satellite/PROTOCOL.json, SOURCES.json, SOURCE_READS.json, CATALOGUE.json, COMMAND.txt | protocole scellé, sources et lectures attestées |
| satellite/fold-00..09.json + .sha256, fold_thresholds.csv, alarms.csv, event_matches.csv, comparison.csv | partitions, seuils et associations du rejeu |
| satellite/RESULTS.md, RUN_RECEIPT.json, SHA256SUMS.txt | résultats et reçu terminal P |
| review/RECEPTION.md, review/CPU_R04.jsonl | contrôle de réception C |
| meeting/POINT_HEBDO.md, meeting/METRICS_PROVENANCE.csv | dossier de réunion (267 lignes de provenance) |
| state/SUBMISSIONS.jsonl, state/CPU_LEDGER.jsonl | registres append-only |

Identités : exploratory_id 710ae28ff98d83c881d52b7b0e30041a6126c3faf870d2e724cec079563a30e7 ;
realization_id 12d5738a1880e673560c196e3bcf423dd9bd7d0000adf0d18cc0ba20864dab1f. Le design_id
officiel et les reçus A/B ne sont pas modifiés.

## Résultats

1. Qualification MOSUM P02 (historique, 4 032 trajectoires : 3 840 nulles, 192 alternatives).
   12 cellules nulles : 10 PASS au plafond de 10 %, 2 INCONCLUSIVE (AR(1) à T=941 et T=2495).
   Le plafond de qualification est 10 %, pas une preuve de calibration à 5 %.
2. Récupération des ruptures injectées (16 cellules alternatives). Codes 6–8 agrégés après campagne :
   22/36 à T=941 et 12/36 à T=2495, descriptif et non causal. Cellules à deux onsets : 24 événements
   vrais sur 12 chemins.
3. Satellite natif PS_EW, COMPLETE, REFERENCE_SMALL. Dix plis, 2 495 séances communes,
   du 2010-02-03 au 2019-12-31. Catalogue PS_EW : 4 tournants, 2 admissibles, tous deux dans le même
   pli. Sept cellules comparables sur les mêmes 10 plis et les mêmes événements : 0 association sur
   2 onsets admissibles, retard conditionnel NA, perte H60 = 60, 1 à 2 premières alarmes non associées
   par cellule (0,100 à 0,200 pour 250 séances), PRETRIGGERED 0. SPY reste UNAVAILABLE (10 cellule-plis
   sans scores). Lectures natives attestées sur [1256,5031) uniquement, calendrier [0,5031).

## Contrôles exécutés

- Réintégrité du paquet, digest R00, mise au repos de C (dernier task_complete 22:22:54Z), absence
  d'unité active, file de messages vide avant chaque envoi.
- Preuve de livraison par trois voies : consommation de la file (queued_items vidée), croissance des
  rollouts, événements task_started horodatés.
- Recalcul indépendant par D_R : verdicts nuls (10 PASS, 2 INCONCLUSIVE) et sommes codes 6–8
  (22/36, 12/36) depuis evidence/*.csv.
- Réception C : 42 fichiers scellés, empreintes protégées avant/après, sceaux de plis, recalcul des
  premiers franchissements sur 70 cellule-plis, associations H60 en 1:1, réconciliation CPU.

## Contrôles non exécutés

WC.1 ; qualification de bout en bout de l'adaptateur externe ; estimation de FPR native ; ADD de
Lorden ; bootstrap ou inférence par randomisation ; correspondance date→indice indépendante pour le
satellite (calendrier non réouvert). Aucune conclusion de gain causal ni de preuve indépendante via
PS_EW n'est autorisée par ces pièces.

## Incidents et écarts

- Premier lancement satellite arrêté avant toute lecture native : le service utilisateur délègue la
  mémoire mais pas `cpu.max` ; le lanceur a été corrigé (affinité à un CPU logique, compteur
  arborescent `cpu.stat`) avant le gel EVAL, ce qui a changé l'exploratory_id. Aucune valeur EVAL lue
  avant ce correctif.
- Réserve de 60 000 000 µs inscrite deux fois dans CPU_LEDGER.jsonl (réservation initiale puis
  rappel) : une seule enveloppe, entrée CLARIFY ajoutée, aucun crédit supplémentaire.
- Écart historique de 1 entre le décompte administratif 26 et le calcul du lanceur (25,
  CLAUDE_CARRIED = 9) : non résolu, reporté sans remise à zéro.
- Le superviseur FD9 officiel n'a pas intégré les débits de la reprise : solde corrigé consigné ici,
  interdiction de reprise maintenue jusqu'à réconciliation.

## Budgets et compteurs

- CPU : B = 600 000 000 µs prélevés sur le solde existant (1 469 692 410 µs déclarés, non attestés).
  Débits mesurés : R02 1 354 443 µs, R03 55 206 835 µs, R04 416 594 µs, total 56 977 872 µs.
  Réserve non mesurée encore ouverte : 5 000 000 µs (arrêt de mise en place). Solde corrigé après
  débits mesurés : 1 412 714 538 µs ; après réserve de mise en place : 1 407 714 538 µs.
- Soumissions : 26 administratives préexistantes (+5 de reprise, dont R00 et R01) = 31 sur un plafond
  de 38 sans remise à zéro. Reliquat de reprise : 3. Créneaux officiels réservés : 4.
- Hors abonnement : 0 USD. Aucune installation, aucun nouvel environnement.

## Commandes de reproduction

```sh
# soumission identique, une seule fois par mission
codex queue --thread 01a26871-0711-7d03-8fdb-94ddb7777718 \
  --message "$(cat state/dispatch/R02_C_payload.txt)" --resume -C home:JEPA-Drift-experiments
codex queue --thread 01a26b06-2f2d-78c0-b4f2-a82c014101a4 \
  --message "$(cat state/dispatch/R03_P_payload.txt)" --resume -C home:JEPA-pca-native-ps-20261208
codex queue --thread 01a26871-0711-7d03-8fdb-94ddb7777718 \
  --message "$(cat state/dispatch/R04_C_payload.txt)" --resume -C home:JEPA-Drift-experiments
# lecture sans interrogation de modèle : offsets d'octets sur les rollouts JSONL
```

Le lecteur par offsets utilisé (script volatil /tmp/dr_watch.py) n'est pas conservé ; sa règle est
reproductible : lecture incrémentale du rollout JSONL du thread, extraction des événements
task_started, exec_command_begin, messages assistant et task_complete.

## Prochaines décisions (hors mandat)

1. Réconcilier le débit CPU de la reprise dans le superviseur FD9 officiel (interdiction maintenue).
2. Trancher l'écart de comptage 26/25 avant toute nouvelle soumission.
3. Décider du sort de l'adaptateur exploratoire : nouvelle validation ou abandon.
4. Voie de réparation P21/P22 non tranchée : lot B, producteur P21, ou réécriture du plan.
