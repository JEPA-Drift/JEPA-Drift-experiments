# TECHNICAL_GO — P02 PCA native PS / MOSUM

**Décision `TECHNICAL_GO` du 9 décembre 2026.** Délégation établie par le mandat START_01 confirmé par le chercheur. Prononcé par Codex après revue contradictoire `PLAN_REVIEWED` et contrôle des preuves. Autorité limitée à P02 dans la branche `stream-pca-native-ps-20261208`, à la base `754a14c37831f7ef380fe45fd7506236e5fb60ab`. Statut scientifique `PROPOSED_NOT_GRANTED`.

| Pièce gelée | SHA-256 |
|---|---|
| Plan P02 | `25e9cef3994ba2da12b7006487d8db4c46cc18bd19dad9f218f7b7d6098489a6` |
| DATING_SPEC_PS | `0ccd15556721d0cd721331cb9a1a92a6649799a72be65977d1ca555e76665cdd` |
| DATING_SPEC_MOSUM | `d6ace9d3027fef93679fa2ad74a6fe93a404aa4b1b2a6c93fcb51945c49c7d56` |
| Revue contradictoire | `cc569403337544a6a15c6642844f7bf54403eb32970ae21268caeddd87eec1f2` |
| Configuration P v2 | `884518063410c4835f07e4f41367405e11294d5193f8e66c5c2cbab319464f9a` |
| Reçu du contrôle final | `aad34f211cf8134a07e80ff42e8af0595795639d9b4a3e5fad1f194a0b99373c` |

## Portée et limites

Implémentation en lots test-first, tests ciblés P-T01..12 sur fixtures, audit indépendant et qualification synthétique préfixée. Aucun accès aux prix, rendements, phases, caractéristiques ou scores D1/D3 réels, aux données D4 ou J4, ni aux archives de détails. Les seuls témoins historiques à hacher sont les trois agrégats E2 nommés dans C00 et les sources de code. Aucune réindexation, qualification `make check`, installation, production de références, ouverture native ni intégration Git sous ce GO. Claude Opus 5.5 propose des patchs et reconstitutions dans la vue en lecture seule du lanceur C00 sans FD 9. Codex applique les changements après revue.

Les entrées synthétiques sont les deux longueurs 941/2495, les 3840 trajectoires nulles, les 192 alternatives et les 399 surrogats de chaque test de dateur, plus les fixtures déterministes. Seules deux trajectoires de profil, une par longueur, sont autorisées avec leur namespace isolé, avec un rejeu complet synthétique par design. Le profil de référence doit mesurer les durées, CPU agrégé, RSS, disque et projection par modèle sans sélectionner les paramètres ni augmenter les tailles. Appliquer le profil et une marge d'au moins 50 % pour établir si les runs suivants tiennent dans l'enveloppe, sinon `BLOCKED_BUDGET`. Les verdicts FAIL et INCONCLUSIVE ferment la production, sans reprise par changement de dateur ou de seuil.

| Ressource | Plafond technique |
|---|---:|
| Jobs scientifiques simultanés sur l'hôte | 1, aucun GPU |
| CPU agrégé P02, profil et qualifications | 6000 s CPU et quota 100 % d'un CPU |
| Temps mural profil, par invocation | 300 s |
| Temps mural qualification synthétique, par invocation | 5400 s |
| Temps mural d'un processus de tests coûteux | 180 s |
| RAM agrégée du cgroup, sans swap | 4 Gio |
| Disque des sorties P02, staging inclus | 128 Mio |

Variables numériques C00 `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_CBWR=COMPATIBLE`, `PYTHONHASHSEED=42`, `MPLBACKEND=Agg`. Python `.venv/bin/python` absolu du worktree, aucune dépendance ajoutée. Utiliser un `--basetemp` neuf sous `/var/tmp/` par processus pytest et limiter la collecte aux deux fichiers P02. Exécuter profils, qualifications et tests coûteux dans un worker `systemd --user` détaché. FD 9 réservé au verrou canonique de calcul, tenu jusqu'au drainage des sous-processus. Le worker scelle unités, budget consommé, statuts et reçus avant le rappel du thread. La reprise éventuelle ne concerne que les partitions manquantes sous code, graines et empreintes inchangés, dans le budget restant. Plus de trois tentatives d'infrastructure sont interdites.

Arrêt P02 à `AWAITING_SCIENTIFIC_GO` avec paquet `READY_FOR_NATIVE_REFERENCE_GO` renseigné ou état de blocage motivé par catalogue. La qualification ne confère aucun droit d'ouvrir une source réelle et ne vaut aucune garantie de FPR natif.
