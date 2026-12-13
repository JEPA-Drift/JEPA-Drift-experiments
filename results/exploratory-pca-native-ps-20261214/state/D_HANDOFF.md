# D_HANDOFF — stream PCA-Native PS v3

- Statut : QUIESCENT
- Horodatage UTC de rédaction : 2026-12-13T23:15Z (voir D_STOP_RECEIPT.json pour la valeur exacte)
- Directeur sortant : D, session Vibe 492b400b-a9bc-6e22-881e-14c41bdddf73, titre « PCA-Native »
- Mandat : authority/R00_USER.txt, SHA-256 66e32d573725cef5fc939f93733a9db0569ed5859242abd5ef9d171d1f37c12e, mtime source 2026-12-13T22:57:22Z. Aucune signature cryptographique, conformément au mandat.

## Compteurs

- Soumissions administratives : 26, réconciliées comme 16 lignes REVIEW du registre + 10 reportées par les avenants signés. La fonction claude_used() du lanceur vivant utilise CLAUDE_CARRIED = 9 et calcule donc 25 : écart de 1 non expliqué par les traces disponibles (voir Inconnues).
- Plafond : 38 depuis R00 (était 30), sans remise à zéro du compteur. Sur les 12 places restantes, 8 sont affectées à la reprise (celle-ci incluse) et 4 restent réservées à C.PATCH, D.TESTS, D.PATCH et WC.1, qui demeurent bloquées.
- CPU FD 9 : 1 530 307 590 µs facturés sur un plafond de 1 800 000 000 µs augmenté d'une restitution signée de 1 200 000 000 µs, soit 1 469 692 410 µs disponibles.
- Dépense hors abonnement : 0 USD. Aucun achat, aucune bascule vers une API facturée.

## Jobs

Aucun job PENDING, aucune unité active, verrou libre. Dix derniers jobs du registre run-direct-p :

| Seq | Label | État | Type | Facturé µs | UUID |
| --- | --- | --- | --- | --- | --- |
| 15 | B.RED | BLOCKED_RESOURCE | LOCAL | 1 200 000 000 | b63442e8-20c4-4513-9c42-bf3a97f27838 |
| 16 | B.RED | COMPLETE | LOCAL | 43 929 685 | a0505a9c-f489-4cf6-beca-1208be9f2796 |
| 17 | B.PATCH | COMPLETE | REVIEW | 0 | ed603080-ddfd-4670-91b3-d6be1f5adb76 |
| 18 | B.PATCH.r2 | COMPLETE | REVIEW | 0 | 3250bc65-fb7b-4889-a50a-d29362ea3b60 |
| 19 | B.PATCH.r3 | COMPLETE | REVIEW | 0 | adfcc655-acad-40ce-a1bf-9a761e29d93f |
| 20 | B.PATCH.r4 | COMPLETE | REVIEW | 0 | 8d4808bf-d19f-4e6a-b1fa-46ed111301c8 |
| 21 | B.GREEN | COMPLETE | LOCAL | 59 818 726 | 7fccb463-3c14-409a-b38f-6365ace916a7 |
| 22 | C.TESTS | ANOMALY (INTERNAL_WALL_DEADLINE) | REVIEW | 0 | f5a6f683-17a8-4726-a679-27d5ebb43125 |
| 23 | C.TESTS.r2 | RATE_LIMIT_429 | REVIEW | 0 | 2a2d808a-e51a-4756-9fb0-fa0f3d992370 |
| 24 | C.TESTS.r3 | COMPLETE, diff rejeté en contre-revue | REVIEW | 0 | 41a50d2d-2bac-468f-8537-8b5d43ed1083 |

Le job de remplacement B.RED 7bffb71f et les lots A/B antérieurs figurent dans le registre complet. Aucun PID n'est attribué par ressemblance de nom : les seules unités observées sont des unités systemd terminées, listées par systemd.

## Chemins

- Registre : repo:logs/coordination/pca-native-ps-v3-20261209/technical-p20-p21/run-direct-p/ledger.json
- Jobs et reçus : .../technical-p20-p21/run-direct-p/<UUID>/{job.json,job.raw.json,receipt.json,gateway.events,brief.txt}
- Autorisations signées : .../pca-native-ps-v3-20261209/authorizations/
- Demandes et outils : .../technical-p20-p21/
- Verrou de calcul : repo:logs/.jepa_execution.lock
- Fils C et P (rollouts, append-only) : home:.codex/sessions/2026/12/12/rollout-2026-12-12T04-09-27-01a26871-0711-7d03-8fdb-94ddb7777718.jsonl et rollout-2026-12-12T16-11-37-01a26b06-2f2d-78c0-b4f2-a82c014101a4.jsonl
- Stream voisin, clos : home:JEPA-jepa-gaussian-repair-20261209/logs/jepa-gaussian-repair/RECEIPT-JR04.md
- Outils de lecture de D : /tmp/rollout_watch.py et son registre d'offsets /tmp/rollout_offsets.json. Volatils, à recréer.

## Canal réellement utilisé vers C et P

- Envoi : codex queue --thread <UUID> --message '<texte>' --resume, exécuté depuis home:JEPA-pca-native-ps-20261208 pour P et depuis home: pour C. Chaque envoi déclenche un tour du destinataire et compte comme mission.
- Lecture : parsing des rollouts JSONL par offsets d'octets cumulés, sans interrogation d'un modèle.
- Aucun autre canal. Aucune injection directe dans une session Vibe n'existe.

## Environnement de D

- Répertoire courant : home:
- Binaire : home:.local/bin/vibe, version 3.2.3
- Modèle et profil : alias deepseek-v4.1-flash, modèle servi deepseek-v4-1-flash-1017, agent et politique d'approbation par défaut
- Route de facturation : abonnement Mistral via la CLI Vibe ; aucun secret consigné
- FRESH_D_COMMAND : vibe --workdir home: --model deepseek-v4.1-flash (sans --resume ni -c)

## Faits connus

- JR04 (stream voisin) est clos : EXPORT scellé, W_C PASS, verrou rendu à 17:05Z, reçu RECEIPT-JR04.md.
- Le lot A et le lot B sont validés et scellés ; B.PATCH.r4 appliqué, empreintes d49ad21368ab4627cdb24fe45e5a0668e3d49d4f8d1cde4ec83377e549afdb58 (YAML), f64f9bc0cdb275ba94dbb1f4997f9a9a6d361765fcd2643ba8f4fcffd41103bb (audit), 9d14702f14fde274fd004c0a27aaa6fb887289849d45c771abc59a3341595e2a (qualify) ; B.GREEN a passé 130 tests.
- Le pipeline officiel P21 vers P22 reste BLOCKED_CONTRACT_INCOMPATIBILITY : le brief C.TESTS est insatisfiable dans LOTS["C"], et replay_profile_manifest exige des onsets absents du manifeste produit par design_inputs(), dont l'ajout changerait test_manifest_sha256 donc design_id. Un GREEN historique ne prouve pas la compatibilité P21 vers P22.
- D n'a lancé depuis R00 aucune réparation, aucune revue, aucune expérience, et n'a contacté ni C ni P.

## Inconnues

- Voie de réparation du contrat P21/P22 : corriger côté lot B, côté producteur P21, ou arrêter et réécrire le plan. Non tranchée.
- Écart de 1 entre le décompte administratif 26 et le calcul du lanceur 25 (CLAUDE_CARRIED = 9 contre base 10 des avenants). À réconcilier avant toute nouvelle soumission.
- État réel du quota fournisseur au moment de la passation : non mesurable depuis cette machine sans appel.
- Faisabilité d'un C.TESTS conforme au brief sans changer l'identité de design.

## Contraintes de comptabilisation transmises

Toute tentative interrompue, rejetée ou répétée reste comptée à sa soumission ; une notification qui relance une mission compte aussi ; aucune mission enfant non déclarée. Aucune nouvelle fixture de qualification. 0 USD hors abonnement. Le verrou ne doit être ni supprimé, ni recréé, ni forcé. Un worker portant le verrou s'arrête à son prochain point sûr, jamais brutalement.
