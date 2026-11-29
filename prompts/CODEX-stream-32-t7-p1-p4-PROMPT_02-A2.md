# MANDAT CODEX — Étape 1 Student-t7 P1+P4 — A2
## 0. COMPLÉMENT D'ORCHESTRATION — CLAUDE CODE (OPUS 5.5) ET EXÉCUTION ASYNCHRONE ÉCONOME EN TOKENS

Ces règles priment explicitement sur `prompts/Protocole Codex.md` (référence historique antérieure : ne réutilise JAMAIS son `--dangerously-skip-permissions`, son `--effort max` systématique, son `nohup` sans cgroup/ledger, son boucle `worktrees/stream-*` ni ses appels Phase A à `claude -p`) ainsi que sur toute mention historique d'interdiction de `claude -p` ou de recours à `vibe`/`GLM-5.3` dans les prompts suivants :

1. **Références locales à inspecter en lecture seule en A0 (si encore présentes sur disque) :**
   Dans un nouveau worktree tiré de `main`, `logs/` est initialement vide. Tu es autorisé en lecture seule à inspecter (sans jamais les modifier ni les exécuter directement) :
   - `<historical-codex-worktree>/logs/stream-32/run-phase-b-B3f-red.sh` (modèle de lancement asynchrone détaché de `claude -p` avec préflight SHA, capture `stream-json` et rappel `codex queue --resume`) ;
   - `<historical-student-t7-worktree>/logs/stream-32-t7/` (`run-t7.sh`, `check-t7-status.sh`, `t7-worker.sh`, `t7-wall-guard.py`, `t7-supervisor.py` : modèle de superviseur `systemd-run --user`, ledger transactionnel en deux temps, non-héritage `9>&-` du verrou `<main-checkout>/logs/.jepa_execution.lock`, et mode `MANUAL_FALLBACK`).
   Si l'un de ces répertoires locaux n'est plus présent sur disque, applique directement les règles ci-dessous et celles des reçus committés (`prompts/RECEIPT-stream-32-t7-tech-A2-20261122.md` et `prompts/RECEIPT-stream-32-t7-runtime-20261124.md`) en adaptant tous les chemins au nouveau worktree et en utilisant `.venv/bin/python` (jamais `Trading` seul pour le code scientifique).

2. **Rôle de *Claude Code* (`Opus 5.5`) pour l'implémentation (actif dès A2 ; non requis en A0/A1) :**
   - *Codex* (`xhigh`) reste seul orchestrateur, relecteur statique, vérificateur des SHA/tests et applicateur (`apply_patch` uniquement après contre-revue statique acceptée). En A0/A1 (`Prompt 1`), *Codex* exécute le diagnostic et les projets documentaires directement sans lancer `claude -p`.
   - À partir de l'implémentation (**A2**, puis tout correctif/script autorisé ultérieurement), délègue la production des patches code/tests/auditeur à *Claude Code* (`--model claude-opus-5-5`) en **lecture seule stricte** (`--restricted --safe-mode --setting-sources '' --tools Read,Grep,Glob --allowedTools Read,Grep,Glob --strict-mcp-config --mcp-config '{"mcpServers":{}}' --disable-slash-commands --no-session-persistence`), avec un `--session-id <nouvel-UUID>` neuf à chaque mission (sans `--resume`, `--continue` ni `--fork-session` sur une session précédente).
   - Adapte explicitement le niveau d'effort CLI (`--effort`) à la difficulté de la sous-tâche : `high` par défaut pour les tranches RED/GREEN bornées et tests standards, `xhigh` pour les adaptations transversales (`allocation`, fractionnement `CAL`, `NULL_PLAN` multi-priors, découpage `HOLD`, auditeur deux passes), et `max` réservé uniquement aux invariants mathématiques/architecture particulièrement complexes ou après rejet statique difficile. Consigne chaque UUID et l'effort effectif dans le journal de continuation local.

3. **Communication asynchrone économe en tokens (zéro polling) :**
   - **Briefs ciblés sur `stdin` :** ne transmets jamais à `claude -p` des fichiers volumineux entiers (comme tout `tests/test_pca_info_online.py` ou l'historique complet d'un `continuation.md`) ; fournis un brief borné contenant uniquement les signatures, plages de lignes, contrats et formats de patch attendus.
   - **Lancement détaché + fin de tour immédiate :** interdiction absolue dans *Codex* d'appeler `wait`, `write_stdin`, `sleep` ou de relire les journaux en boucle pour attendre *Claude Code* ou un calcul Python. Lance chaque appel `claude -p` (capture `--output-format stream-json` filtrée par `jq` vers `.raw.json`, sortie `.exit`) et chaque exécution runtime via `systemd-run --user` détaché, avec notification de fin utilisant la variable d'environnement courante `CODEX_THREAD_ID` (jamais un ancien UUID codé en dur) :
     `codex queue --resume --thread "$THREAD_ID" --message "..."` (doublé d'un script `check-status` qualifié pour `MANUAL_FALLBACK` si `codex queue` ne réveille pas la session).
   - **Parcimonie des vérifications :** après lancement détaché, prends **au plus un cliché instantané (<= 15 s)** vérifiant l'unité/PID actif, le préflight SHA et le verrou, consigne dans le journal local, affiche la commande de contrôle puis **TERMINE TON TOUR IMMÉDIATEMENT**. De même, lors des audits de gros CSV/journaux, inspecte par scripts de synthèse/SHA plutôt que de charger des sorties brutes massives en contexte *Codex*.

## 1. Autorité

Reprendre le dossier A0/A1 reçu et la décision écrite du chercheur.

Vérifier que le TECHNICAL_GO autorise précisément :

- le schéma approuvé de la nouvelle campagne ;
- l'extension minimale du producteur ;
- les tests déterministes ;
- les nouveaux exports FAIR ;
- l'auditeur indépendant ;
- l'adaptation et les tests sur fixtures du lanceur.

Statuts :

- `TECHNICAL_GO = GRANTED`, dans le périmètre écrit reçu ;
- `RUNTIME_GO = ABSENT` ;
- `PILOT_GO = ABSENT` ;
- `FULL_GO = ABSENT` ;
- `GIT_CLOSEOUT_GO = ABSENT`.

Si une de ces décisions manque, arrêter avant édition.

Enregistrer le plan reçu avec la section « Décision GO intégrée », conformément à CLAUDE.md.

Le présent lot n'autorise ni smoke runtime réel, ni campagne scientifique, ni commit, ni push.

## 2. DÉCISION ÉCRITE DU CHERCHEUR (RÉCEPTION A0/A1 + TECHNICAL_GO A2) ET PROTOCOLE CLAUDE CODE ASYNCHRONE

1. **Décisions d'arbitrage A1 et octroi du `TECHNICAL_GO` (A2 uniquement) :**
   - J'accepte le dossier A0/A1 (`prompts/plans/plan-32-t7-p1-p4.md`, `prompts/AMENDMENT-stream-32-t7-p1-p4.md`, `prompts/SPEC-stream-32-t7-p1-p4.md`) et j'accorde le **`TECHNICAL_GO` limité exclusivement au lot A2** (`R1–R12`) dans `<stream-worktree>` (base `075d62f78811e7729ebf87ead5ca260e9afde7ca`). **`RUNTIME_GO`, `PILOT_GO`, `FULL_GO` et `GIT_CLOSEOUT_GO` restent ABSENTS.**
   - **Convention de graines retenue : `Convention B`** (nouveau repère de population + nouveau `FIT_NULL` pour `N=239, fit_id=0`, avec domaines frais pour tous les rôles et `FIT_CONDITIONAL`). Remplace `setup_seed_convention: null` par `B` dans les configurations/schémas A2 (tout en gardant `authorization: null` et le suffixe non-draft uniquement selon le schéma A2 validé).
   - **Schéma, exports et Pilote :** j'approuve le schéma `pca_info_online/t7_p1_p4/1`, le fractionnement `CAL` (`COMMON`/`S2_DEV`), `NULL_PLAN` `m=3`, les trois lectures Tango (`0.025`, `0.05`, `0.05/3`), les contrastes directs `S2_DEV` et les trois nouveaux CSV (`dev_summary.csv`, `null_plan_summary.csv`, `selection_dynamics.csv`). Implémente le support A2 du chemin Pilote réduit non alloué avec `s2_dev`, de la sonde `CAL=10 000` et du Full alloué ; le choix d'exécuter ou de dispenser le Pilote scientifique sera tranché après qualification runtime.
   - **Registre sur `main` (`879daa47...`) et `make check` :** le défaut constaté sur `main` (`prompt-32-pca-T7-STEP1_PROMPT_01.md` et `prompt-32-pca-info-online.md`) reste hors périmètre d'A2 : ne touche pas à `main`, ne modifie ni `tools/check_prompts.py` ni `EXPECTED_IDS` (`make prompts-check` reste `34/34` dans ce worktree). Pour `make check`, utilise le répertoire externe `/tmp/jepa-stream-32-t7-p1-p4-A2.M51qgHH5` via `PYTEST_ADDOPTS` (sans écrire de logs dans ce basetemp) et vérifie Torch conda-forge ; si des tests non-T7 manquent localement (`D4` non monté, anciens scripts absents), documente les exclusions/skips exacts selon §13.3/§13.4 sans affaiblir aucun test.

2. **Protocole d'implémentation (*Claude Code Opus 5.5*) et orchestration asynchrone économe en tokens (prime sur `prompts/Protocole Codex.md`) :**
   - *Codex* (`xhigh`) reste seul orchestrateur, relecteur statique, vérificateur des SHA/tests et applicateur (`apply_patch` uniquement après contre-revue statique acceptée). Ne réutilise jamais le `--dangerously-skip-permissions`, le `nohup`, la boucle `worktrees/stream-*` ni les appels Phase A de `prompts/Protocole Codex.md`.
   - Délègue la production des patches code, tests, auditeur et scripts lanceurs à *Claude Code* (`--model claude-opus-5-5`) en **lecture seule stricte** (`--restricted --safe-mode --setting-sources '' --tools Read,Grep,Glob --allowedTools Read,Grep,Glob --strict-mcp-config --mcp-config '{"mcpServers":{}}' --disable-slash-commands --no-session-persistence`) avec un `--session-id <nouvel-UUID>` neuf à chaque mission (sans `--resume`, `--continue` ni `--fork-session`).
   - Adapte explicitement `--effort` à la difficulté de la sous-tâche : `high` par défaut pour les tranches RED/GREEN bornées, `xhigh` pour les adaptations transversales (`allocation`, fractionnement `CAL`, `NULL_PLAN` multi-priors, découpage `HOLD`, auditeur deux passes), et `max` réservé aux invariants mathématiques/architecture les plus complexes ou après rejet statique difficile. Consigne chaque UUID et effort dans le journal local.
   - **Zéro polling et parcimonie :** envoie à `claude -p` uniquement des briefs ciblés sur `stdin` (jamais tout `tests/test_pca_info_online.py` ni tout `continuation.md`). Interdiction d'appeler `wait`, `write_stdin`, `sleep` ou de relire les logs en boucle dans *Codex*. Lance chaque appel `claude -p` en unité détachée `systemd-run --user` (ou runner borné équivalent sous `logs/stream-32-t7-p1-p4/`) avec capture `stream-json` filtrée par `jq`, sortie `.exit` et rappel `codex queue --resume --thread "$THREAD_ID"` lié au `CODEX_THREAD_ID` courant (et `MANUAL_FALLBACK` documenté), prends au plus un cliché instantané (<= 15 s) au lancement, puis **TERMINE TON TOUR IMMÉDIATEMENT**. Les anciens scripts locaux de `364e` et `JEPA-stream-32-Student-T7` étant absents, construis proprement les nouveaux scripts lanceurs T7-P1-P4 sous `logs/stream-32-t7-p1-p4/` avec `.venv/bin/python` (jamais `Trading` seul pour le code scientifique), verrou `<main-checkout>/logs/.jepa_execution.lock` non hérité par `9>&-`, ledger deux temps (`RUNNING` + double `fsync`) et contrôle de drainage cgroup (`R11`).

## 3. Préflight et invariants de protection

Travailler exclusivement dans le worktree dédié créé en A0.

Vérifier les octets du producteur et des sources d'audit à l'entrée, l'état Git et la conformité aux fichiers approuvés.

Rejouer l'inventaire de protection A0 pour les quatre publications historiques et leurs pièces de décision.

Tout fichier absent, modifié, étranger ou non expliqué est un motif d'arrêt.

Conserver la configuration historique des graines, des identités et des exports lorsqu'un ancien design ne demande pas explicitement la nouvelle extension.

Ne pas modifier :

- les quatre répertoires de résultats historiques ;
- leurs manifestes et CSV ;
- leurs configurations d'exécution ;
- leurs GO, audits et reçus ;
- les textes historiques du §18 ;
- les conclusions gaussiennes H1–H3 ;
- les qualifications du Full et du Pilote T7 historiques.

N'ajouter que les nouvelles entrées documentaires autorisées.

Utiliser `.venv/bin/python`, jamais le Python Trading seul.

Fixer avant import NumPy :

`OMP_NUM_THREADS=1`

`MKL_NUM_THREADS=1`

`OPENBLAS_NUM_THREADS=1`

`MKL_CBWR=COMPATIBLE`

`PYTHONHASHSEED=42`

`MPLBACKEND=Agg`

Respecter le verrou partagé pour les exécutions de tests et les opérations qui le requièrent.

## 4. Discipline TDD

Procéder par lots fonctionnels courts.

Pour chaque lot :

1. Écrire les témoins déterministes du nouveau comportement.
2. Obtenir un RED dont la cause est le défaut fonctionnel attendu.
3. Faire une contre-revue statique du test et de la modification projetée.
4. Appliquer la correction minimale.
5. Obtenir GREEN sur les nouveaux témoins.
6. Exécuter les tests historiques directement concernés.
7. Conserver les journaux RED/GREEN et leurs SHA-256.
8. Mettre à jour la matrice de réception.

Un échec causé par un import, une erreur de fixture ou un mauvais chemin n'est pas un témoin RED satisfaisant.

Ne pas affaiblir, supprimer ou réécrire un test historique pour obtenir GREEN.

Toute évolution d'un contrat scientifique ou d'un schéma historique non couverte par le GO déclenche un arrêt et une demande d'arbitrage.

## 5. Lot A2.1 — Nouveau design descriptif alloué

Implémenter la séparation approuvée entre :

- applicabilité du plan nul ;
- allocation de CAL/HOLD ;
- applicabilité du développement S2_DEV ;
- autorisation confirmatoire.

Intervenir aux points identifiés dans A0/A1, notamment `_check_cfg`, `_check_allocation`, `seed_plan`, `design_descriptor`, `_plan_applies` et les fonctions de planification.

Les anciens descripteurs ne doivent pas recevoir automatiquement les nouveaux champs scientifiques.

Le nouveau design doit être explicitement reconnaissable, y compris par l'auditeur indépendant.

Vérifier par RED/GREEN :

- admission du nouveau scope T7 alloué ;
- refus d'un T7 alloué sans activation explicite de l'extension ;
- refus des setups, dimensions, applications ou variantes hors scope ;
- refus d'une allocation invalide ;
- refus d'un NULL_PLAN incohérent ;
- refus d'un descripteur altéré ;
- conservation des anciens comportements gaussien et T7 non alloué ;
- refus d'une exécution sans autorité, avant tirage et écriture.

### Convention de graines

Implémenter exclusivement la convention de graines approuvée en A1.

Pour la Convention A :

- conserver exactement le repère et le FIT_NULL du Full T7 historique ;
- vérifier l'identité du fit et de ses paramètres PCA ;
- employer des domaines primitifs frais pour DEV_LIB, DEV_NULL, DEV_ALT, CAL_NULL, NULL_PLAN, HOLD_NULL et ALT ;
- employer de nouvelles clés bootstrap liées aux nouvelles cohortes ALT ;
- ne réutiliser aucune des 2 000 simulations ALT historiques ;
- ne réutiliser aucun préfixe historique de CAL ou HOLD.

Pour la Convention B :

- générer un nouveau FIT_NULL ;
- respecter la décision A1 relative au repère de population ;
- employer également des domaines frais pour tous les rôles postérieurs à SETUP.

Dans les deux cas, vérifier par des témoins déterministes :

- absence de collision des entropies primitives entre campagnes ;
- séparation de la qualification, du pilote éventuel et du Full ;
- séparation entre rôles indépendants ;
- appariement des politiques au sein de chaque rôle ;
- appariement des deux groupes CAL sur les mêmes observations ;
- invariance des tirages lors des reprises ;
- invariance des tirages selon le nombre de workers ;
- absence de modification du comportement historique des graines.

La distinction des chaînes de caractères représentant les clés ne suffit pas. Vérifier les entropies effectivement consommées par les générateurs.

Un changement de design_id ou de répertoire ne constitue pas une preuve de fraîcheur des tirages.

Si le fit historique est conservé, vérifier son identité par les empreintes effectivement obtenues, sans inventer de SHA.

Tout échec d'identification du SETUP historique dans la Convention A constitue un motif d'arrêt. Ne pas basculer silencieusement vers la Convention B.

## 6. Lot A2.2 — DEV et prior commun

Réutiliser `dev_choices`, `_dev_choice_check`, `_dev_derived` et `_dev_reload`.

Activer S2_DEV pour la nouvelle configuration sans activer GAMMA_M.

Conserver exactement :

`s2_common = 2*ln(H/alpha)/(H*K)`

et la grille multiplicative `{1,4,16,64}`.

Le choix reste commun à INFO, PREFIX et FULL_K et utilise les quatre familles résiduelles avec poids égaux.

Les seuils DEV sont provisoires et ne doivent jamais être transférés en CAL.

Témoins obligatoires :

- chacune des quatre valeurs de grille peut être sélectionnée sur une fixture construite ;
- égalité du critère : plus petite valeur retenue ;
- égalité entre s2_dev et s2_common : alias explicite, absence de double cellule ;
- valeurs distinctes : trois nouvelles identités effectives ;
- relecture du DEV identique à son calcul initial ;
- modification d'une valeur DEV, d'une politique ou d'un ID : refus ;
- absence de lecture CAL, HOLD ou ALT lors du choix ;
- absence d'émission GAMMA_M ;
- export exact du prior et de son facteur.

Ne pas remplacer les critères DEV par un choix fondé sur les résultats Full Gaussien ou T7 historiques.

## 7. Lot A2.3 — Allocation CAL de tous les priors et fractionnement des partitions

Construire les cellules effectives et les groupes CAL à partir des identités approuvées et vérifiées de DEV.

Ne pas coder en dur l'existence de six identités distinctes.

En cas de s2_dev différent, les six cellules principales reçoivent chacune la cohorte CAL longue.

En cas d'égalité, les trois cellules uniques reçoivent la cohorte longue et les variantes sont documentées comme alias.

### 7.1. Partitionnement opérationnel

Implémenter, uniquement pour le nouveau design, le fractionnement approuvé en A1 :

- groupe COMMON : trois politiques, 10 000 simulations par politique ;
- groupe S2_DEV : trois politiques, 10 000 simulations par politique, lorsque le prior DEV est distinct.

Chaque groupe correspond à 30 000 scans.

Ne pas regrouper les six cellules dans une unique partition de 60 000 scans.

Réutiliser le mécanisme de production par clé de partition, `guarded_partition`, `partition` et la vérification des sidecars.

Chaque groupe doit être indépendamment checkpointable et reprenable.

Préserver le mécanisme historique `P_CONF` / `OTHER` pour les anciens designs.

Adapter les points de passage effectivement nécessaires :

- `_cal_keys` ;
- `_expected_rows` ;
- `partition_plan` ;
- les contrôles du plan de partitions ;
- `cal_phase` ;
- les validations des groupes de cellules ;
- la reconstruction des seuils ;
- les vérifications de l'auditeur indépendant.

Les noms et formes exacts des nouvelles clés doivent correspondre au schéma A1 approuvé.

En présence d'un alias `S2_DEV_EQUALS_COMMON`, ne produire qu'un seul ensemble effectif de trois calibrations longues.

Si le plan exige une partition sentinelle pour conserver un inventaire prédéfini, vérifier que cette partition n'exécute aucun scan supplémentaire et ne crée aucune calibration supplémentaire.

### 7.2. Appariement des deux groupes

Les deux groupes CAL doivent consommer exactement les mêmes observations nulles.

Préserver :

- mêmes clés primitives CAL_NULL ;
- mêmes indices ;
- mêmes innovations ;
- même repère ;
- même fit ;
- même blanchiment.

L'identité du groupe de prior est une identité de partition, pas un nouveau domaine de tirage.

Tester l'identité des scores produits pour les deux groupes à partir des mêmes clés.

Une régénération déterministe des scores est acceptable.

Une optimisation de cache ne doit pas introduire de dépendance à l'ordre des exécutions, ni augmenter inutilement la mémoire résidente.

### 7.3. Reprise et admission opérationnelle

Tester explicitement :

1. Production et scellement de CAL COMMON.
2. Interruption avant CAL S2_DEV.
3. Reprise avec le même design.
4. Relecture vérifiée du groupe COMMON, sans réexécution de ses scans.
5. Production du seul groupe manquant.
6. Reconstruction des six calibrations effectives.
7. Publication du record global CAL.
8. Identité des payloads scientifiques par rapport à une exécution continue.

Ajouter également les témoins :

- groupe COMMON corrompu avant reprise ;
- groupe S2_DEV manquant ;
- clé de groupe incorrecte ;
- taille de groupe incorrecte ;
- identité de prior incorrecte ;
- sidecar incohérent ;
- tentative de scellement global CAL avant complétude.

Implémenter ou préparer, conformément au GO A2, la garde d'admission opérationnelle spécifiée en A1.

Cette garde doit empêcher le lancement d'une nouvelle partition lorsque le temps restant ne permet plus raisonnablement sa production, sa vérification et sa persistance.

Les paramètres numériques de durée devront être établis lors de la qualification runtime. En A2, tester le mécanisme sur des fixtures déterministes avec des bornes de temps contrôlées.

Ne pas présenter une vérification de budget avant partition comme une garantie de terminaison de cette partition.

### 7.4. Calibration statistique

Préserver :

- le groupe CAL ordinaire des anciens designs ;
- la logique d'appariement par indices primitifs ;
- les seuils GE par rang prédictif échangeable ;
- la validation des maxima, des rangs et des alarmes CAL.

Témoins :

- n_cal = 10 000 et r = 499 pour chaque cellule effective du Full ;
- deux groupes longs de trois cellules en cas de priors distincts ;
- un seul groupe effectif en cas d'alias ;
- bornes réduites sur fixtures ;
- mêmes indices de simulation pour toutes les cellules longues ;
- absence de doublon de calibration ;
- `nextafter` correctement orienté en présence d'égalité ;
- refus de tout rang, maximum, seuil ou hash incohérent ;
- refus de CAL sans DEV gelé.

Exercer le contrat nominal 10 000 par vérification statique et fixtures ciblées.

Ne pas lancer une vraie campagne de 10 000 simulations en A2.

La mesure du pic mémoire et de la durée d'une partition CAL à cette échelle relève exclusivement de la qualification runtime autorisée.

## 8. Lot A2.4 — NULL_PLAN sur les deux priors

Réutiliser `_null_plan_counts` et `plan_holdout`.

Le nouveau NULL_PLAN doit contenir les indicateurs d'alarme des cellules effectives, à leurs seuils CAL définitivement gelés.

Construire des identités de politique non ambiguës permettant de distinguer les deux priors.

Calculer les besoins de taille pour :

- INFO/PREFIX, prior commun ;
- INFO/FULL_K, prior commun ;
- INFO/PREFIX, prior DEV ;
- INFO/FULL_K, prior DEV ;
- validation individuelle de toutes les cellules effectives.

Dédupliquer les comparaisons lorsque les priors coïncident.

### Paramètres obligatoires du dimensionnement Full

Fixer explicitement :

- `alpha = 0.05`
- `m = 3`
- `eps = 0.01`
- `eps_v = 0.01`
- `beta = 0.20`
- `eta = 0.10`
- `n_plan = 2000`
- `n_min = 2000`
- `n_cap = 20000`

L'appel à `plan_holdout` doit utiliser `m=3`, indépendamment du nombre de politiques ou de paires T7 distinctes.

Ne pas remplacer m par 4 lorsque les quatre paires sont présentes.

Ne pas remplacer m par 2 lorsque les priors coïncident et que les comparaisons sont dédupliquées.

Conserver exactement les quantiles historiques :

- `z_a = norm.isf(alpha/3)` ;
- `z_eq = norm.isf(beta/2)` ;
- `z_b = norm.isf(beta)` ;
- `z_v = norm.isf(0.05)`.

Les plug-ins conservateurs CP et Tango du NULL_PLAN utilisent `eta=0.10`, conformément au §10 historique.

La queue `0.05/3` intervient dans le quantile normal de dimensionnement du TOST. Elle ne remplace pas `eta=0.10` dans l'estimation des plug-ins.

Ce choix assure la parité de la règle numérique de dimensionnement avec le Full Gaussien.

Il ne garantit ni l'identité du n_hold réalisé, ni une puissance familiale globale de 80 %, ni un contrôle confirmatoire de multiplicité sur les quatre paires T7.

### Plan commun

Calculer le maximum des besoins de taille de toutes les paires et politiques effectives, avec le minimum 2 000, puis tronquer au plafond 20 000.

Conserver les qualifications historiques du plan :

- `PLAN_ADEQUATE`
- `PLAN_CAPPED_EXPECT_INCONCLUSIVE`

Exporter les comptes primitifs, les discordances, les bornes conservatrices, les besoins de taille, le maximum retenu, la cause d'un éventuel plafonnement et le plan_id.

La forme exacte des nouveaux records doit respecter le schéma A1 approuvé.

Témoins RED/GREEN :

- parité numérique avec le noyau historique pour des comptes identiques ;
- contrôle explicite de `m=3` et des quantiles associés ;
- distinction entre `eta=0.10`, `alpha/3` et la queue individuelle 0.05 ;
- plan adéquat à n_min ;
- plan intermédiaire non multiple de la taille d'un bloc ;
- plafonnement à n_cap ;
- besoin infini lorsque la marge n'est pas franchissable selon les plug-ins ;
- prior DEV imposant à lui seul une taille supérieure au besoin du prior commun ;
- alias des deux priors ;
- conservation de m=3 en cas d'alias ;
- incohérence entre discordances et marges d'alarme ;
- changement du seuil CAL après planification : refus ;
- HOLD avant plan nul commité : refus ;
- tentative de lecture ALT pendant NULL_PLAN : refus par canari.

Le n_hold réalisé ne peut dépendre d'aucune observation HOLD ou ALT.

## 9. Lot A2.5 — HOLD alloué, blocage de taille et reconstruction

Réutiliser les blocs HOLD existants.

Les cellules COMMON et S2_DEV effectives doivent toutes disposer de n_hold simulations.

Vérifier les points de passage :

`_hold_spans`, `_hold_plan_keys`, `_scheduled_keys`, `_expected_rows`, `hold_phase`, `_hold_valid`, `_hold_checks`, `_staged_hold_cells`.

Aucun groupe long ne doit être réduit accidentellement à la taille ordinaire.

Les tableaux primitifs restent des premiers hits entiers et des masques `uint32` de H jours.

Les blocs portent leurs indices explicites.

Contrôler les cas :

- taille de bloc 1 ;
- taille maximale de bloc autorisée ;
- dernier bloc incomplet ;
- indices non contigus ;
- doublon d'indice ;
- bloc absent ;
- bloc étranger ;
- ordre lexicographique différent de l'ordre numérique ;
- reprise après un bloc commité ;
- reprise après plusieurs blocs ;
- reprise à la frontière entre taille ordinaire et taille allouée.

La reconstruction des premiers hits et masques doit donner exactement les tableaux de la référence déterministe.

Exercer la limite de taille au moyen de fixtures où le plafond est réduit :

- juste en dessous de la limite : accepté ;
- à la limite : refusé ;
- au-dessus : refusé ;
- mêmes comportements à l'écriture et à la relecture ;
- aucune écriture partielle validée en cas de refus.

Vérifier la limite sur toutes les phases, pas uniquement HOLD.

Conserver les contrôles de SHA, de taille, de forme, de type et de filiation.

## 10. Lot A2.6 — Interdiction confirmatoire et nouveaux contrastes

Découpler explicitement le lancement de `confirmatory_from_staging` de l'applicabilité de NULL_PLAN.

Le code historique gaussien doit toujours produire ses trois lignes confirmatoires lorsqu'il est exécuté dans ses conditions autorisées.

Le nouveau design T7 ne doit jamais appeler cette logique de décision.

Ajouter des gardes contre les appels directs inappropriés et contre l'injection d'un rapport confirmatoire T7 dans `export_payloads`.

Témoins :

- T7 + NULL_PLAN applicable + mode full : zéro appel confirmatoire ;
- rapport confirmatoire injecté dans la nouvelle publication T7 : refus ;
- ancien Gaussien Full : comportement historique préservé ;
- ancien T7 non alloué : comportement historique préservé ;
- zéro statut CONFIRMED_* dans la nouvelle publication ;
- zéro ligne CONFIRMATORY ;
- hypothèse vide pour les nouveaux contrastes descriptifs.

Étendre `descriptive_contrasts` ou son orchestration selon le choix A1, sans casser les paires historiques.

Produire les paires directes de chaque prior :

- INFO/PREFIX ;
- INFO/FULL_K.

Produire les comparaisons COMMON/DEV à politique fixée.

Vérifier exactement :

- l'orientation candidat moins référence ;
- les deux calibration_id ;
- les deux policy_id ;
- les variantes de prior ;
- les tailles HOLD complètes et leur préfixe commun ;
- l'identité des simulations ALT ;
- les IC bootstrap appariés ;
- les discordances HOLD ;
- les IC Tango ;
- les statuts CP des deux cellules ;
- le taux de détection, la censure et la médiane conditionnelle.

### 10.1. Trois niveaux d'intervalles Tango obligatoirement distincts

Pour chaque paire non oracle pertinente, définir :

`delta_FPR = FPR_candidate - FPR_reference`

à partir des indicatrices HOLD appariées.

Exporter séparément les trois lectures suivantes.

**Lecture 1 — Intervalle nominal à 95 %.**

Utiliser :

`tango_interval(b, c, n_hold, 0.025)`

Cet intervalle décrit l'incertitude nominale à 95 % de la différence de FPR.

Il ne constitue pas l'intervalle associé au TOST à 5 %.

**Lecture 2 — Examen TOST nominal à 5 % par paire.**

Utiliser :

`tango_interval(b, c, n_hold, 0.05)`

Les deux bornes unilatérales sont calculées chacune au niveau de confiance de 95 %, ce qui correspond à un intervalle bilatéral à 90 %.

L'examen de l'équivalence nominale repose sur l'inclusion de ces bornes dans la marge :

`[-0.01, +0.01]`.

Appliquer la convention de frontière explicitement figée en A1, en cohérence avec les comparaisons historiques.

Documenter le caractère descriptif, par paire et asymptotique de cette lecture.

**Lecture 3 — Parité numérique avec les bornes confirmatoires historiques.**

Utiliser :

`tango_interval(b, c, n_hold, 0.05/3)`

Les deux bornes correspondent à un intervalle bilatéral d'environ 96,6667 %.

Cette lecture sert uniquement à reproduire le niveau numérique employé dans le protocole gaussien historique.

Elle ne constitue pas une nouvelle procédure confirmatoire T7 ni une garantie de contrôle familial sur les quatre paires principales.

### 10.2. Qualification des exports

Pour chaque lecture, exporter sans ambiguïté :

- queue utilisée ;
- niveau bilatéral correspondant ;
- borne inférieure ;
- borne supérieure ;
- méthode `TANGO_SCORE_ASYMPTOTIC` ;
- qualification `NONE_FINITE` ;
- effectif HOLD apparié ;
- discordances b et c ;
- différence observée.

Pour les lectures 2 et 3, exporter séparément le résultat de l'examen d'inclusion dans la marge ±0,01.

Ne pas écraser une lecture par une autre.

Ne pas interpréter l'IC nominal à 95 % comme le résultat du TOST nominal à 5 %.

Ne pas présenter une différence non significative comme une preuve d'équivalence.

Ne pas interpréter une inclusion dans l'intervalle de parité historique comme une confirmation H1–H3 sous T7.

Toutes les lectures doivent conserver les statuts individuels CP des deux cellules.

Si un NULL_FAILED est impliqué, conserver le résultat numérique et l'identité de la cellule, sans conclusion positive exploitable.

La mention `NULL_FAILED — NOT_CLAIMABLE` doit rester explicite.

### 10.3. Témoins déterministes supplémentaires

Vérifier :

- calcul exact des trois queues ;
- distinction entre les IC à 90 %, 95 % et 96,6667 % ;
- orientation candidat moins référence ;
- symétrie par inversion des deux politiques ;
- inclusion dans la marge avec l'IC à 90 %, mais non avec l'IC à 95 %, sur un témoin approprié ;
- inclusion dans la marge avec l'IC nominal, mais non avec les bornes de parité historique ;
- cas limites de la marge ;
- comptes discordants nuls ou extrêmes ;
- conservation des statuts NULL_INCONCLUSIVE ;
- qualification NOT_CLAIMABLE lorsqu'un NULL_FAILED est impliqué ;
- reconstruction indépendante des trois lectures par l'auditeur.

Ne pas transformer ces lectures en une famille confirmatoire H1–H3 ou une garantie globale sur toutes les paires.

## 11. Lot A2.7 — HEAD, sélection et exports FAIR

Implémenter les diagnostics approuvés en A1.

### HEAD

Pour chaque prior, exporter sur F_HEAD_RESIDUAL :

- RMST INFO et PREFIX ;
- D_NI ;
- borne supérieure appariée de D_NI ;
- U_PREFIX ;
- fractions géométriques HEAD ;
- seuils de contrôle ;
- queues bootstrap ;
- provenance et qualification descriptive.

Utiliser des témoins manuels pour la normalisation du vecteur `10*T_INFO - 11*T_PREFIX`.

Tester explicitement les simulations censurées et les alarmes au jour H.

Ne pas confondre un IC de différence simple avec la borne de non-infériorité.

### Dynamique de sélection

Réutiliser `selection_telemetry` et la lecture vérifiée des masques.

Étendre la couverture aux cellules statiques et aux variantes de prior prévues par le nouveau design.

Pour un masque constant FULL_K, les fréquences doivent être toutes égales à un et le switching rate nul.

Tester :

- masque constant ;
- changement d'un seul axe ;
- changement complet ;
- fréquence connue manuellement ;
- histogramme de dimension connu ;
- H=1, taux de commutation non applicable ;
- ordre des PC réel ;
- agrégation de blocs HOLD ;
- Jaccard égal à zéro ou un ;
- Jaccard intermédiaire ;
- oracle proxy constant pour chaque simulation ALT ;
- absence de Jaccard oracle sous H0.

Le Jaccard et les diagnostics de rupture ne doivent jamais alimenter INFO, PREFIX, FULL_K ou CAL.

L'oracle géométrique ALT est calculé exclusivement hors ligne.

### Exports

Exporter la valeur numérique exacte du prior retenu et son multiplicateur.

Respecter les formats FAIR, les identifiants textuels et la lecture `float_precision="round_trip"`.

Vérifier les nouveaux fichiers dans le manifeste, le realization_id et le FINAL.

Les nouveaux exports sont conditionnels à l'extension approuvée. Préserver les schémas des anciennes publications.

Vérifier l'absence de fichiers bruts, de masques complets ou de données privées dans les fichiers destinés à Git.

## 12. Lot A2.8 — Auditeur indépendant

Privilégier un nouvel auditeur dédié, sous `tools/ops/`, ou une extension strictement rétrocompatible du module historique.

Nom proposé si un nouveau fichier est retenu :

`tools/ops/audit_stream32_t7_p1_p4.py`

Conserver l'auditeur historique et ses tests comme références.

Au commit reçu, `tools/ops/audit_stream32_t7.py` impose :

- un descripteur T7 non alloué dans `_design_plan` ;
- `null_plan is None` ;
- un inventaire de phases sans partition NULL_PLAN ;
- une représentation de réalisation où plan_id et n_hold sont nuls ;
- les cinq CSV historiques.

Ces hypothèses ne peuvent pas être assouplies silencieusement. Le nouveau chemin doit vérifier explicitement le nouveau schéma.

L'auditeur ne doit pas importer le producteur pour déléguer les calculs de décision à ses propres fonctions.

### Passe --pre-alt

Reconstruire indépendamment :

- le descripteur et les clés primitives ;
- le plan des partitions ;
- les empreintes et SHA des entrées ;
- les paramètres SETUP et les labels proxy ;
- les résultats DEV et le choix du multiplicateur ;
- les identités des politiques et leurs alias ;
- tous les rangs et seuils CAL ;
- le plan NULL_PLAN sur les deux priors ;
- le n_hold retenu ;
- la couverture des blocs HOLD ;
- les alarmes individuelles ;
- les statuts CP ;
- les discordances et intervalles Tango ;
- les diagnostics de sélection HOLD ;
- la géométrie HEAD.

Le plan de rejeu doit être fixé avant la lecture d'ALT et couvrir toutes les classes de politiques, variantes et cellules applicables.

Rejouer exactement les masques et premiers hits sur les indices témoins.

Déclarer les tolérances numériques avant l'exécution. Réutiliser les tolérances historiques si elles restent justifiées :

- relative : 5e-10 ;
- absolue : 1e-11 ;
- exactitude des masques, premiers hits et frontières GE.

Utiliser une liste d'autorisation des entrées.

Ne lire ni record ALT, ni NPZ ALT, ni publication finale pendant cette passe.

Sceller le rapport et son SHA-256.

### Passe --alt

Refuser avant toute lecture ALT si :

- le sceau est absent ;
- son SHA-256 diffère ;
- son verdict n'est pas PASS ;
- une entrée pré-ALT a changé ;
- le design_id ne correspond pas ;
- l'auditeur utilisé n'est pas celui autorisé.

Reconstruire ensuite :

- les premiers hits et masques témoins ;
- toutes les RMST, censures et fractions détectées ;
- les matrices bootstrap ;
- les contrastes directs sous chaque prior ;
- les contrastes de sensibilité au prior ;
- les bornes D_NI et U_PREFIX ;
- les diagnostics information/coût ;
- les fréquences, switching rates et Jaccard ;
- les statuts NULL_FAILED — NOT_CLAIMABLE ;
- les exports FAIR ;
- les SHA, le manifeste et le realization_id.

Tester les altérations volontaires de chacun des nouveaux diagnostics et les canaris garantissant l'aveuglement pré-ALT.

Un audit PASS signifie intégrité et conformité du calcul. Il ne signifie pas validation individuelle de toutes les FPR.

## 13. Lot A2.9 — Adaptation du lanceur, fixtures uniquement

Inspecter les scripts locaux réellement employés lors de la qualification T7 précédente.

Préparer des copies ou extensions dédiées au nouveau périmètre.

Ne pas réutiliser leur autorisation historique.

Le lanceur doit vérifier, avant tout effet :

- la portée de l'autorité ;
- le stage ;
- le design_id ;
- le GO et son SHA ;
- les YAML autorisé et scientifique ;
- le code et les outils effectivement employés ;
- les chemins de sortie ;
- le plan de graines ;
- l'enveloppe ;
- le nombre de workers ;
- l'absence de collision avec les publications protégées.

Tester sur fixtures :

- verrou concurrent refusé ;
- absence de fuite du descripteur de verrou vers le worker ;
- écriture atomique du ledger ;
- réservation avant lancement ;
- reçus liés aux jetons ;
- perte de mesure CPU ;
- drainage du groupe ;
- débit conservateur ;
- reprise avec et sans autorité correcte ;
- kill après partition ;
- kill après publication avant FINAL ;
- modification d'inventaire entre deux reprises ;
- `MANUAL_FALLBACK_VERIFIED`, si ce chemin est requis.

Ne pas déclarer un comportement cgroup réel qualifié sur la seule base de ces fixtures.

## 14. Non-régression obligatoire

Rejouer les tests historiques, notamment les familles existantes relatives :

- à l'allocation R3 ;
- au dimensionnement NULL_PLAN ;
- aux blocs HOLD ;
- à la télémétrie de sélection ;
- à la dépendance non oracle ;
- aux labels T7 proxy ;
- à la publication confirmatoire ;
- aux reprises ;
- à l'identité des résultats selon le nombre de workers ;
- aux audits T7 ;
- à la limite de 50 Mio.

Utiliser notamment les tests existants suivants comme points de départ de la revue :

`test_full_r3_cal_allocation_plan_declares_group_sizes_and_seed_boundaries`

`test_full_r3_hold_plan_witness_and_block_allocation`

`test_full_r3_integration_confirmatory_reads_realized_hold`

`test_full_r3_integration_descriptive_rows_pair_realized_hold`

`test_full_r3_integration_trials_summary_collapses_hold_blocks`

`test_full_r3_integration_hold_selection_telemetry_numeric_order`

`test_full_r3_integration_jobs_one_and_three_publish_identical_outputs`

`test_b3i_selection_telemetry_counts_axes_sizes_switches_and_theoretical_units_on_hand_witnesses`

`test_b4u_nonoracle_dependency_ast`

`test_projection_diagnostics_return_received_gaussian_numbers_labelled_as_a_t7_proxy`

`test_export_selections_round_trips_the_t7_gaussian_proxy_label_in_the_received_schema`

Ces tests existent au commit reçu. Ne pas supposer que cette liste est exhaustive.

Les tests déterministes doivent distinguer :

- identité de comportement scientifique des anciens chemins ;
- changement attendu d'identité d'un nouveau descripteur lorsque les fichiers de code hachés sont modifiés ;
- identité octet pour octet des anciennes publications archivées.

Ne pas falsifier les empreintes pour préserver artificiellement un ancien design_id.

### 14.1. Contrôle du registre des prompts

Exécuter `make prompts-check` dans l'environnement Python du dépôt.

Le résultat attendu reste 34/34, conformément au registre historique.

Les nouveaux documents situés sous `prompts/plans/`, `prompts/` et `prompts/wrapups/` ne constituent pas de nouveaux prompts enregistrés dans `prompts/streams/`.

Ne modifier ni :

- `EXPECTED_IDS` de `tools/check_prompts.py` ;
- les motifs de découverte des prompts ;
- le master `prompts/Prompts_Claude_Code_v5.md` ;
- les prompts historiques enregistrés.

Toute nécessité apparente de modifier le registre doit être examinée comme un écart non autorisé au périmètre de l'extension.

### 14.2. Exécution de make check en worktree

Lire et appliquer le dispositif documenté dans :

- `prompts/RECEIPT-stream-32-t7-tech-A2-20261122.md` ;
- `prompts/wrapups/wrapup-32-t7.md`.

Utiliser `.venv/bin/python` et les exécutables pytest, pyflakes et Python du même environnement.

Vérifier que le PATH utilisé par `make check` sélectionne effectivement ces exécutables.

Fixer les variables BLAS et les graines conformément à CLAUDE.md.

Exécuter les contrôles sous le verrou partagé.

Utiliser impérativement un répertoire `--basetemp` absolu extérieur au worktree et à la racine logique du producteur.

Exemple de principe, après réservation d'un répertoire temporaire externe propre à cette session :

`PYTEST_ADDOPTS="${PYTEST_ADDOPTS:+$PYTEST_ADDOPTS }--basetemp=$BASE_TEMP" make check`

Vérifier préalablement que `BASE_TEMP` désigne un emplacement autorisé et non partagé, et qu'aucune autre option `--basetemp` contradictoire n'est présente.

Cette méthode doit transmettre l'option aux deux invocations pytest de `make check`.

Ne pas modifier le Makefile, le test historique ou les assertions relatives aux identités de panels pour contourner le défaut de chemin documenté.

En particulier, vérifier :

`tests/test_pca_drift_contracts.py::test_post2019_rows_never_reach_fit_thresholds_stress`

dont l'assertion de la ligne 1193 a échoué artificiellement lors de l'A2 T7 historique lorsque les répertoires temporaires étaient internes au worktree.

Si ce test échoue encore avec un répertoire temporaire extérieur, ne pas classer automatiquement l'échec comme historique : examiner et documenter sa cause réelle.

### 14.3. Validation en deux temps si les données locales sont indisponibles

Si le worktree dispose de toutes les données et références requises, exécuter `make check` sur son périmètre complet.

Si `data/raw/` ou les données dérivées nécessaires sont absentes ou partielles, appliquer, après autorisation explicite, le dispositif de validation en deux temps documenté au closeout T7 :

**Temps 1 — Validation synthétique dans le worktree.**

Utiliser une sélection de tests tracée, éventuellement au moyen d'un plugin pytest local dédié.

Documenter :

- son contenu ;
- son SHA-256 ;
- ses critères de sélection ;
- tous les ignores ;
- toutes les deselections ;
- tous les skips ;
- les raisons de chaque exclusion.

Les tests de la nouvelle extension et les non-régressions synthétiques ne doivent pas être exclus.

Ne pas réutiliser automatiquement un plugin historique sans vérifier son périmètre et sa compatibilité avec les nouveaux tests.

Un résultat positif doit être qualifié `make check — périmètre synthétique`, et non `make check complet`.

**Temps 2 — Validation complète sur main.**

Prévoir l'exécution de `make check` complet sur `main` après intégration fast-forward, dans l'environnement disposant des données locales requises.

Cette obligation doit être inscrite dans la réception A2, puis dans le wrapup.

L'acceptation de la validation synthétique A2 ne vaut pas validation complète du dépôt.

### 14.4. Réception des contrôles

Publier pour chaque exécution :

- commande exacte ;
- environnement ;
- périmètre ;
- SHA des éventuels plugins locaux ;
- chemin temporaire externe ;
- code de retour ;
- nombre de tests passés ;
- nombre de tests échoués ;
- nombre de skips ;
- nombre de deselections ;
- durée ;
- écarts au budget historique de tests.

Distinguer clairement :

- `PROMPTS_CHECK_PASS` : registre historique 34/34 ;
- résultat de la validation synthétique ;
- résultat de la validation complète, si exécutée ;
- validation complète différée sur main, si nécessaire.

Documenter les éventuelles limitations de données locales ou de fixtures historiques.

Ne pas masquer un échec par une exclusion non autorisée.

Toute validation différée doit apparaître comme une obligation restante et non comme un PASS déjà acquis.

## 15. Réception A2 et préparation de la qualification

Préparer le projet de configuration de qualification runtime, à tailles réduites, avec `authorization: null`.

Produire les descripteurs prévisionnels via le chemin `--describe`, sans exécution scientifique.

Geler les SHA réels des fichiers de code et d'outillage nécessaires à la qualification.

Le projet de qualification doit prévoir :

- une exécution continue ;
- une exécution interrompue puis reprise ;
- un arrêt propre ;
- une interruption forcée ;
- une réconciliation en cas de mesure perdue ;
- un audit indépendant en deux passes ;
- l'égalité des sorties scientifiques sur fixture runtime continue/reprise.

Préparer également les projets Pilote et Full reçus, sans activation.

Fournir au chercheur une matrice PASS/FAIL contenant au minimum :

- TDD RED/GREEN ;
- non-régression Gaussien ;
- non-régression T7 historique ;
- nouveau design T7 alloué ;
- S2_DEV et alias ;
- allocation des variantes ;
- NULL_PLAN multi-priors ;
- HOLD et intégrité des blocs ;
- tailles inférieures à 50 Mio ;
- absence confirmatoire ;
- diagnostics HEAD ;
- diagnostics de sélection ;
- audit deux passes sur fixtures ;
- refus des corruptions ;
- lanceur sur fixtures ;
- make prompts-check ;
- make check ;
- préservation des publications protégées.

Joindre la liste des fichiers modifiés, les SHA réels, les preuves des tests et les réserves restantes.

ARRÊT OBLIGATOIRE.

Ne lancer ni runtime, ni pilote, ni Full.

Attendre la réception A2 et un RUNTIME_GO écrit portant sur le design et l'enveloppe de qualification.
