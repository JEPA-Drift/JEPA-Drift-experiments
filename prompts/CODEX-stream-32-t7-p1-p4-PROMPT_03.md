# MANDAT CODEX — Étape 1 Student-t7 P1+P4 — Qualification runtime et campagnes
## 0. INSTRUCTIONS D'ORCHESTRATION (CODEX ↔ CLAUDE CODE OPUS 5.5) ET EXÉCUTION ASYNCHRONE ÉCONOME EN TOKENS

Ces règles priment explicitement sur `prompts/Protocole Codex.md` (référence historique antérieure : ne réutilise JAMAIS son `--dangerously-skip-permissions`, son `--effort max` systématique, son `nohup` sans cgroup/ledger, sa boucle `worktrees/stream-*` ni ses appels Phase A à `claude -p`) ainsi que sur toute mention historique d'interdiction de `claude -p`, de recours à `vibe`/`GLM-5.3`, ou d'usage des anciens scripts de `364e` ou de `JEPA-stream-32-Student-T7` dans le corps du présent prompt :

1. **Outillage qualifié à utiliser en priorité (aucune reprise des scripts Python restaurés incomplets) :**
   - Utilise prioritairement les scripts qualifiés en A2 dans `<stream-worktree>/logs/stream-32-t7-p1-p4/` (`a2/claude-job.sh`, `<lanceur-runtime-R11>` et `<script-check-status>` issus du reçu A2 pour `MANUAL_FALLBACK`), avec le `.venv/bin/python` **absolu** du checkout courant (`<stream-worktree>/.venv/bin/python` en worktree, ou celui du dépôt principal lors du contrôle final sur `main`) pour tout calcul scientifique ou audit — jamais `Trading` seul pour le code scientifique. Conserve ce worktree accessible tant que la clôture Prompt 4 (y compris `make check` éventuel sur `main`) n'est pas terminée, et vérifie lors d'un `make check` sur `main` que le lanceur cible bien le répertoire courant (`main`).
   - Interdiction formelle d'importer, copier ou exécuter les scripts Python incomplets restaurés sous `<historical-student-t7-worktree>/logs/` (`t7-supervisor.py`, `t7-wall-guard.py`, `full-supervisor.py`, `full_wall_guard.py`, `audit-full-gaussian.py`).

2. **Rôle de *Claude Code* (`Opus 5.5`) en Prompt 3 et Prompt 4 :**
   - *Codex* (`xhigh` en Prompt 3, `high` en clôture Git sauf anomalie) reste seul orchestrateur, relecteur statique, vérificateur des SHA/tests/CSV et applicateur (`apply_patch` uniquement après contre-revue statique acceptée).
   - **Prompt 3 (Runtime / Pilote / Full) :** exécute toutes les campagnes `experiments/pca_info_online.py` et les audits via les scripts déterministes qualifiés en A2 (**zéro `claude -p` dans la boucle d'exécution**). Ne sollicite `claude -p` (`--model claude-opus-5-5`) que si un nouveau script d'exploitation/audit ou une correction autorisée s'impose (sans jamais modifier l'auditeur ni aucun fichier de code ou de configuration couvert par `design_id` sous un GO actif sans arrêt préalable, autorisation écrite et nouveau `design_id`).
   - **Prompt 4 (Clôture Git) :** aucune édition de code scientifique/outillage/tests ni appel `claude -p` pour du code (tout échec découvert lors des contrôles `make check` / `make prompts-check` sur `main` impose un arrêt et une demande d'arbitrage) ; *Codex* édite uniquement les pièces documentaires de clôture autorisées, avec recours facultatif à `claude -p` limité à une rédaction documentaire en lecture seule (ex. premier jet du wrap-up).
   - Lorsqu'un appel `claude -p` est effectué : **lecture seule stricte** (`--restricted --safe-mode --setting-sources '' --tools Read,Grep,Glob --allowedTools Read,Grep,Glob --strict-mcp-config --mcp-config '{"mcpServers":{}}' --disable-slash-commands --no-session-persistence`), un `--session-id <nouvel-UUID>` neuf à chaque mission (sans `--resume`, `--continue` ni `--fork-session`), lancement via `a2/claude-job.sh` ou en neutralisant uniquement les variables d'imbrication/surcharge (`env -u CLAUDE_CODE_EFFORT_LEVEL -u CLAUDECODE -u CLAUDE_CODE_ENTRYPOINT -u CLAUDE_CODE_CHILD_SESSION -u CLAUDE_CODE_SESSION_ID`, sans effacer d'éventuels jetons ou profils comme `CLAUDE_CODE_OAUTH_TOKEN` ou `CLAUDE_CONFIG_DIR`), avec `--effort` adapté (`high` par défaut, `xhigh` pour scripts/audits transversaux, `max` uniquement sur anomalie ou invariant complexe) et consignation de l'UUID et de l'effort effectif dans le journal local.

3. **Communication asynchrone économe en tokens (zéro polling) :**
   - **Briefs ciblés sur `stdin` :** ne transmets jamais à `claude -p` des fichiers volumineux entiers ; fournis un brief borné contenant uniquement les signatures, plages de lignes, contrats et formats de sortie attendus.
   - **Lancement détaché + fin de tour immédiate :** interdiction absolue dans *Codex* d'appeler `wait`, `write_stdin`, `sleep` ou de relire les journaux en boucle pour attendre *Claude Code* ou un calcul Python. Côté appelant *Codex*, assure la disponibilité de `XDG_RUNTIME_DIR` et `DBUS_SESSION_BUS_ADDRESS` pour `systemd-run --user` ; à l'intérieur de l'unité `systemd` (via `--setenv` ou wrapper), force un `PATH` explicite incluant en tête le chemin **absolu** de `.venv/bin` du checkout courant ainsi que les répertoires de `git` et `claude`, et passe `$THREAD_ID` (issu de `CODEX_THREAD_ID`, jamais un ancien UUID codé en dur). Pour tout nouveau script ou adaptation des appels `claude -p`, capture avec `--verbose --output-format stream-json` (en préservant son code retour réel via `set -o pipefail` ou `PIPESTATUS[0]`) filtré par `jq` vers `.raw.json` (format **NDJSON**, en conservant `system/init` et `result`) et `stderr` redirigé vers un `.stderr` distinct (les scripts déjà qualifiés en A2 étant réutilisés tels quels s'ils satisfont déjà ce contrat).
   - **Finalisation atomique et réveil borné :** dans le **worker exécuté sous `systemd`**, encapsule la finalisation dans un `trap ... EXIT` capturant `rc=$?` puis exécutant `set +e` en tête de handler selon l'ordre strict : scellement atomique ledger/reçu -> écriture `.exit` -> fermeture/libération du verrou (`exec 9>&-` si FD `9` ouvert) -> `codex queue --resume --thread "$THREAD_ID" --message "..."` (payload `--message` limité aux métadonnées fixes : UUID/jeton, code `.exit` et chemins de reçus, jamais de sortie brute issue de `claude -p` ou des logs ; consigner tout code retour non nul de `codex queue` et s'appuyer sur `<script-check-status>` pour `MANUAL_FALLBACK`).
   - **Portée du verrou partagé :** pour toute exécution soumise à `<main-checkout>/logs/.jepa_execution.lock` (campagnes runtime, sonde `CAL 10 000`, `make check`), faire acquérir le verrou sur le descripteur `9` *à l'intérieur* du worker `systemd` plutôt que par le seul lanceur éphémère, en fermant `9>&-` sur tout sous-processus persistant et via `exec 9>&-` juste avant `codex queue`.
   - **Parcimonie des vérifications :** après lancement détaché, prends **au plus un cliché instantané (<= 15 s)** vérifiant l'unité/PID actif, le préflight SHA et le verrou, consigne dans le journal local, affiche la commande de contrôle puis **TERMINE TON TOUR IMMÉDIATEMENT**. Lors des audits de gros CSV/journaux, inspecte par scripts de synthèse/SHA plutôt que de charger des sorties brutes massives en contexte *Codex*.

## 1. Autorité et état des portes

Lire le dossier A0/A1, le TECHNICAL_GO, la réception A2 et la dernière décision écrite du chercheur.

Déterminer les portes ouvertes et fermées.

Les états possibles sont :

- A2 accepté, runtime non autorisé ;
- runtime autorisé ;
- runtime reçu, pilote non autorisé ;
- pilote autorisé ;
- pilote reçu, Full non autorisé ;
- Full autorisé ;
- Full reçu, clôture Git non autorisée.

La présente instruction ne constitue aucun GO implicite.

Ne jamais passer d'une étape à la suivante sur la seule base d'un succès technique ou d'un audit PASS.

## 2. Règles permanentes d'orchestration

### 2.1. Économie de tokens

Le rôle de Codex est d'orchestrer, vérifier et recevoir, non de consommer des tokens en surveillant continuellement un processus.

Éviter les agents pendants, les tours d'attente et la lecture répétée de longs journaux.

Interdiction dans les tours interactifs Codex :

- polling périodique ;
- boucles de surveillance ;
- `sleep` d'attente ;
- `wait` bloquant ;
- `write_stdin` répété pour suivre un processus long ;
- `claude -p`.

Le superviseur local peut naturellement gérer le cycle de vie du processus qu'il contrôle. Cette obligation locale ne doit pas se traduire par une attente bloquante de l'orchestrateur.

Une consultation auxiliaire GLM-5.3 via `vibe -p < /dev/null` est facultative. Elle ne doit être utilisée que lorsque son intérêt est explicite et son mandat borné.

Tout livrable auxiliaire doit faire l'objet d'une contre-revue statique Codex avant intégration.

Une réponse auxiliaire n'est jamais une autorisation scientifique.

### 2.2. Lancements asynchrones

Utiliser le dispositif local qualifié fondé sur `systemd-run --user`.

Vérifier les chemins et commandes réels du lanceur reçu avant emploi.

La racine du nouveau design doit être distincte de toutes les campagnes historiques.

Les unités doivent être rattachées à un cgroup permettant de contrôler :

- `MemoryMax` ;
- la comptabilité CPU avec `CPUAccounting` ;
- la mesure de mémoire agrégée ;
- les événements de dépassement mémoire ;
- le temps mur ;
- le drainage complet du groupe.

Si une borne de débit CPU repose sur l'affinité ou une limitation de capacité CPU, en démontrer l'application effective.

Ne pas supposer qu'un plafond CPU est garanti par la simple présence de CPUAccounting.

Après lancement, produire un seul cliché initial de durée maximale 15 secondes couvrant :

- identifiant de l'unité ;
- design_id ;
- jeton d'invocation ;
- décision d'admission ;
- réservation CPU ;
- état du ledger ;
- phase de départ ;
- chemin du staging ;
- chemin de publication ;
- commande exacte du script de statut vérifié.

Terminer immédiatement le tour Codex après ce cliché.

Ne pas déclarer la campagne achevée.

Les reprises de consultation se font à la demande du chercheur, au moyen du script de statut qualifié.

### 2.3. Verrou partagé

Utiliser exclusivement le verrou :

`<main-checkout>/logs/.jepa_execution.lock`

Le superviseur doit posséder le verrou sur tout le cycle de l'invocation, jusqu'au drainage du cgroup et à la persistance du reçu.

Respecter le mécanisme `9>&-` sur les lancements des descendants qui ne doivent pas hériter du descripteur de verrou.

Ne pas fermer prématurément le verrou détenu par le superviseur lui-même.

Ne pas dépendre d'un descripteur détenu uniquement par le shell interactif Codex, qui disparaîtrait à la fin du tour.

Tester et vérifier l'absence de fuite du verrou vers les workers.

Si le verrou est occupé, refuser le lancement. Ne pas attendre en boucle.

### 2.4. Ledger transactionnel

Le lancement comporte deux temps distincts.

Temps 1, admission durable :

- préflight scientifique et technique ;
- vérification de la décision positive du chercheur ;
- vérification du crédit restant ;
- réservation prudente ;
- enregistrement du jeton et de l'état RUNNING ;
- persistance du ledger par écriture atomique, fsync et fsync du parent ;
- lancement seulement après engagement durable de la réservation.

Temps 2, réception durable :

- constater l'arrêt du groupe ;
- vérifier l'inventaire produit ;
- lire les mesures cgroup ;
- distinguer CPU mesuré et CPU débité ;
- sceller le reçu par jeton ;
- régler la réservation ;
- persister le ledger ;
- libérer le verrou uniquement après drainage et réception.

Aucune réservation ne peut excéder le crédit CPU disponible.

Un arrêt propre ne signifie pas publication complète.

Un kill ou une perte de mesure ne permet pas de débiter zéro.

En cas de crash, interruption, état d'admission ambigu ou perte de mesure, utiliser la borne conservatrice prévue dans le protocole qualifié, puis bloquer toute reprise jusqu'à réconciliation écrite.

L'autorité de réconciliation doit citer le jeton, le reçu, l'inventaire, le débit et le crédit résiduel réels.

### 2.5. Suivi manuel

Employer le chemin de statut local `MANUAL_FALLBACK` lorsque requis.

Le statut `MANUAL_FALLBACK_VERIFIED` ne peut être attribué qu'après preuve sur le nouveau dispositif.

Ne pas transférer automatiquement le verdict historique du lanceur T7 au lanceur P1+P4.

À chaque tour de suivi :

1. Consulter une fois le statut.
2. Relever les faits vérifiés.
3. Rapporter un état explicite.
4. Terminer le tour.

Si le processus est encore actif, aucune autre opération de campagne n'est engagée.

## 3. Contrôle systématique avant toute invocation

Vérifier :

- HEAD et diff du worktree ;
- code scientifique gelé ;
- SHA des fichiers scientifiques ;
- SHA des outils de lancement, garde et audit ;
- SHA du YAML scientifique ;
- SHA du YAML autorisé ;
- design_id recalculé ;
- seed_plan_sha256 recalculé ;
- stage ;
- contenu positif du GO écrit ;
- go_reference et son SHA-256 ;
- conformité des jobs ;
- disponibilité du verrou ;
- crédit CPU restant ;
- enveloppe mémoire/mur ;
- chemins réels du staging et de publication.

Les YAML scientifiques reçus restent des projets sans autorisation jusqu'à la décision correspondante.

L'activation doit utiliser une configuration d'exécution dérivée conformément à la procédure historique.

Ne pas éditer les YAML des anciennes campagnes.

Ne jamais renseigner un GO futur, un SHA futur ou une identité fictive.

Un champ d'autorisation valide syntaxiquement ne vaut pas décision du chercheur.

## 4. Porte 3A — Qualification runtime

### Préconditions

La réception A2 a été acceptée.

Un RUNTIME_GO écrit désigne :

- le design réduit de qualification ;
- les SHA du code et du lanceur ;
- les limites de ressources ;
- les scénarios de qualification ;
- les modalités d'arrêt et de reprise.

Sans cet acte, produire seulement un projet de qualification.

### 4.1. Exécution de la qualification réduite

Utiliser des données synthétiques réduites.

La qualification ne sert pas à évaluer les gains de RMST ni à sélectionner un hyperparamètre scientifique.

Elle doit exercer le chemin alloué T7, y compris :

- DEV et choix S2_DEV ;
- CAL groupé ;
- NULL_PLAN applicable ;
- HOLD découpé ;
- ALT ;
- exports supplémentaires ;
- publication atomique ;
- FINAL ;
- audit indépendant.

Prévoir une exécution continue et une exécution reprise avec le même design, les mêmes graines et des racines de sortie distinctes.

Exercer également :

- un arrêt propre à une frontière durable ;
- une interruption forcée ;
- une reprise refusée avec autorité inadéquate ;
- une réconciliation prudente ;
- une reprise autorisée ;
- les cas d'interruption de publication approuvés.

Ne pas utiliser une ancienne publication comme destination de test.

Vérifier les cas avec s2_dev distinct et aliasés déjà couverts en A2, sans imposer artificiellement un choix de prior dans les campagnes scientifiques.

### 4.2. Qualification du fractionnement CAL

Exercer la nouvelle séparation des partitions COMMON et S2_DEV.

Vérifier sur le design de qualification :

1. La production et le scellement du groupe COMMON.
2. Un arrêt ou une interruption avant le groupe S2_DEV.
3. La reprise avec vérification du groupe COMMON.
4. L'absence de nouvelle exécution des scans déjà commités.
5. La production du groupe S2_DEV manquant.
6. La reconstruction des seuils.
7. Le scellement du record global CAL.
8. L'identité des résultats scientifiques continu/repris.

Vérifier que les groupes de prior distincts utilisent exactement les mêmes observations CAL_NULL.

Vérifier que la garde d'admission opérationnelle peut refuser une partition lorsqu'il ne reste pas suffisamment de temps pour sa production, sa vérification et sa persistance.

Ne pas assimiler le succès de cette qualification à tailles réduites à une preuve que les partitions de 10 000 simulations tiendront dans l'enveloppe Full.

### 4.3. Critères d'acceptation de la qualification réduite

- Conformité des cgroup et enveloppes : PASS/FAIL.
- Verrou et absence d'héritage indu : PASS/FAIL.
- Ledger durable et réservations réglées : PASS/FAIL.
- Drainage après arrêt propre et kill : PASS/FAIL.
- Reprise sur préfixe durable : PASS/FAIL.
- Reprise indépendante des deux groupes CAL : PASS/FAIL.
- Appariement CAL des deux priors : PASS/FAIL.
- Garde d'admission des partitions : PASS/FAIL.
- Refus des autorités invalides : PASS/FAIL.
- Identité des payloads scientifiques continu/repris : PASS/FAIL.
- Identité du realization_id : PASS/FAIL.
- Intégrité des partitions et exports : PASS/FAIL.
- Audit indépendant pré-ALT/ALT : PASS/FAIL.
- Absence de revendication confirmatoire : PASS/FAIL.
- MANUAL_FALLBACK vérifié si requis : PASS/FAIL.
- Publications historiques protégées : PASS/FAIL.

Les différences de télémétrie et de ressources doivent être séparées des différences de payload scientifique.

### 4.4. Réception de la qualification réduite

Présenter les ressources mesurées :

- CPU du producteur ;
- CPU cgroup ;
- CPU débité ;
- réservations ;
- temps mur ;
- memory.peak ;
- memory.events ;
- taille disque ;
- taille maximale des NPZ ;
- coût de reprise ;
- coût de finalisation ;
- coût de l'audit.

Actualiser les projections Pilote et Full.

Vérifier explicitement si la qualification réduite a couvert une échelle suffisamment représentative pour les partitions CAL longues.

Un smoke réduit à quelques dizaines ou centaines de simulations par rôle ne reproduit pas nécessairement :

- le tenseur de scores CAL de 10 000 × 250 × 20 ;
- les 400 000 000 octets du tenseur float64 principal ;
- les temporaires associés aux scans ;
- le coût réel de génération ;
- la durée d'une partition de 30 000 scans ;
- les coûts de vérification et de persistance.

Ne pas déduire une borne de mémoire maximale ou de durée maximale à partir de la seule extrapolation linéaire du nombre de simulations.

### 4.5. Sonde dédiée CAL=10 000, si nécessaire

Si la qualification réduite ne permet pas d'établir une borne suffisamment crédible du pic mémoire agrégé et du temps nécessaire à une partition CAL de 10 000 simulations, proposer obligatoirement une sonde de qualification à cette échelle.

Cette proposition doit précéder :

- toute dispense éventuelle du Pilote scientifique ;
- le gel définitif de l'enveloppe Full ;
- toute demande de FULL_GO.

La sonde constitue un mandat runtime distinct ou une extension explicitement autorisée du RUNTIME_GO.

Ne pas la lancer sans autorisation écrite couvrant ses paramètres et ressources.

#### Périmètre de la sonde

Utiliser un design de qualification dédié et indépendant des campagnes scientifiques :

- `FITTED_LW_T7` ;
- N=239 ;
- H=250 ;
- K=20 ;
- le chemin de génération et de projection pertinent ;
- une cohorte CAL de 10 000 simulations ;
- les politiques INFO, PREFIX et FULL_K ;
- des domaines de graines exclusivement réservés à la qualification.

Reproduire le chemin de production prévu pour une partition CAL Full, y compris les validations, écritures, sidecars et relectures.

Exercer les groupes COMMON et S2_DEV, ou fournir une démonstration explicite que les témoins retenus couvrent leurs coûts pertinents.

Ne pas utiliser un benchmark isolé du noyau numérique comme substitut à la mesure du chemin complet d'une partition CAL.

Si le mécanisme CLI standard ne permet pas un arrêt à CAL, utiliser le dispositif de qualification borné reçu en A1/A2.

La sonde doit s'arrêter à CAL au plus tard.

Interdictions :

- génération ALT ;
- lecture de données ALT ;
- analyse de puissance ;
- comparaison scientifique des délais ;
- sélection post hoc des paramètres scientifiques Full ;
- transfert des seuils ou maxima de qualification dans le Full.

La sonde ne constitue ni un nouveau Pilote scientifique, ni une première tranche de la campagne Full.

#### Mesures à obtenir

Mesurer, au minimum :

- durée de génération et projection des 10 000 simulations ;
- durée de chacun des scans ;
- durée totale du groupe CAL ;
- CPU producteur ;
- CPU cgroup ;
- pic mémoire agrégé ;
- événements mémoire ;
- coût de sérialisation du NPZ ;
- coût des vérifications ;
- coût du scellement ;
- coût de relecture après reprise ;
- espace disque transitoire et persistant ;
- marge disponible avant l'échéance applicative.

Le tenseur de 400 Mo est une composante du coût mémoire, non une borne du pic RAM.

Si les groupes sont produits séparément, intégrer le coût éventuel de régénération du tenseur de scores.

#### Vérification des marges opérationnelles

Comparer la durée mesurée aux enveloppes proposées.

Vérifier la cohérence entre :

- plafond mur ;
- échéance applicative ;
- temps réservé au drainage ;
- temps réservé à la persistance ;
- marge prudente d'admission d'une nouvelle partition.

Le dispositif historique utilisait un plafond mur de 2 700 s et une échéance applicative de l'ordre de 2 000 s. Ces valeurs ne doivent pas être reprises automatiquement si la nouvelle mesure impose une autre enveloppe.

Fixer une borne prudente de durée par type de partition pour empêcher son admission lorsque le temps restant est insuffisant.

Si une partition CAL de 30 000 scans ne tient pas dans l'enveloppe :

1. Ne pas lancer le Full.
2. Préserver la preuve de qualification.
3. Identifier le goulet.
4. Proposer une adaptation du fractionnement ou de l'enveloppe.
5. Soumettre cette adaptation au chercheur.
6. Requalifier le chemin concerné sous une autorité appropriée.

Ne pas modifier rétroactivement un design scientifique autorisé pour contourner une insuffisance de ressources.

#### Critères d'acceptation de la sonde

- Échelle CAL de 10 000 effectivement exercée : PASS/FAIL.
- Chemin scientifique et opérationnel représentatif : PASS/FAIL.
- Absence de génération et lecture ALT : PASS/FAIL.
- Domaines de qualification disjoints : PASS/FAIL.
- Mémoire agrégée mesurée : PASS/FAIL.
- Durée de partition mesurée : PASS/FAIL.
- Limites NPZ respectées : PASS/FAIL.
- Coût de reprise mesuré : PASS/FAIL.
- Marges opérationnelles suffisantes : PASS/FAIL.
- Garde d'admission cohérente avec les mesures : PASS/FAIL.
- Absence de réutilisation des résultats de qualification dans le Full : PASS/FAIL.

Une sonde non réalisée ne peut être déclarée PASS.

Si elle est jugée inutile, documenter précisément les preuves alternatives déjà disponibles qui permettent de borner les mêmes risques.

### 4.6. Décision de passage à la porte suivante

Préparer une décision argumentée sur la nécessité du Pilote scientifique.

Distinguer :

- qualification fonctionnelle réussie ;
- qualification des ressources à l'échelle CAL=10 000 ;
- nécessité d'un Pilote scientifique ;
- enveloppe Full proposée.

Un Pilote scientifique réduit ne constitue pas, à lui seul, une preuve de faisabilité de la partition CAL longue.

La dispense éventuelle du Pilote n'est recevable que si :

- le dispositif runtime est accepté ;
- le fractionnement CAL est qualifié ;
- les ressources à l'échelle pertinente sont suffisamment établies ;
- l'auditeur indépendant est qualifié ;
- les risques de timeout et de reprise sont maîtrisés dans l'enveloppe proposée ;
- le chercheur accorde une dispense écrite.

ARRÊT OBLIGATOIRE après réception de la qualification runtime.

Si une sonde complémentaire est nécessaire, attendre son autorisation écrite avant toute exécution.

Ne lancer ni Pilote ni Full au titre du RUNTIME_GO.

## 5. Porte 3B — Pilote, seulement si le chercheur le requiert

### Préconditions

Le chercheur a accepté la qualification runtime et a rendu une décision écrite PILOT_GO.

La décision cite le design du pilote, les tailles, le budget et les empreintes.

En l'absence de PILOT_GO, ne rien lancer.

Une décision explicite de dispense de pilote doit également être reçue avant de préparer le passage au Full.

Cette dispense ne peut être proposée sur la seule base du succès d'un smoke réduit.

Si les preuves relatives à CAL=10 000 sont insuffisantes, la sonde dédiée prévue en §4.5 doit avoir été réalisée et reçue avant la dispense éventuelle du Pilote et le gel de l'enveloppe Full.

### Périmètre

Appliquer exactement le design pilote approuvé.

Si le pilote est non alloué, conserver NULL_PLAN=NOT_APPLICABLE, mais activer le chemin descriptif S2_DEV approuvé.

Ne pas appeler le pilote une confirmation du nouveau NULL_PLAN à grande échelle.

Le pilote est `PILOT_ONLY`, y compris ses résultats ALT et son analyse.

Le pilote n'autorise aucune modification post hoc des familles, de la fenêtre, des coûts, des priors candidats ou de la marge FPR.

Les graines primitives du pilote doivent rester disjointes de celles du Full, de la qualification runtime et de la sonde CAL éventuelle.

Le SETUP éventuellement commun relève exclusivement de la convention de graines reçue.

### Réception

Appliquer le protocole asynchrone, les reprises écrites et l'audit indépendant en deux passes.

Préserver toutes les cellules inconclusives et échouées.

Les éventuels NULL_FAILED ne doivent pas être masqués par une suppression de ligne.

Distinguer :

- erreur de conception ou d'implémentation ;
- erreur de filiation ;
- défaut de calibration constaté ;
- variabilité d'échantillonnage compatible avec le pilote.

Ne pas réutiliser automatiquement la porte historique §18.

Soumettre au chercheur les constats et les options, sans transformer un audit PASS en autorisation Full.

Le pilote sert à la réception technique, à l'examen des nulls et à la projection des ressources. Les observations ALT du pilote ne doivent pas choisir la configuration scientifique Full.

Le budget Full et son descripteur définitif seront proposés après cette revue.

### Vérification finale de la représentativité des ressources

Avant de soumettre le FULL_GO, réunir les preuves issues :

- de la qualification runtime réduite ;
- de la sonde CAL=10 000, si nécessaire ;
- du pilote scientifique, s'il a été exécuté.

Un pilote réduit à 200 simulations par rôle ne démontre pas à lui seul :

- que le tenseur de scores CAL de 400 Mo peut être traité avec les temporaires du scan ;
- qu'un groupe de trois politiques sur 10 000 simulations peut terminer dans l'enveloppe ;
- que sa relecture et sa reprise respectent les marges opérationnelles.

Si ces propriétés demeurent insuffisamment établies, ne pas soumettre un FULL_GO exécutable.

Proposer une qualification complémentaire, puis attendre l'autorisation correspondante.

Documenter toute révision de ressources. Une modification d'enveloppe ou de code entraînant une nouvelle identité exige le recalcul du design et une nouvelle autorité.

ARRÊT OBLIGATOIRE après réception du pilote.

Ne pas lancer le Full sans FULL_GO écrit distinct.

## 6. Porte 3C — Full Student-t7 P1+P4

### Préconditions

Le chercheur a reçu positivement le runtime.

Le pilote a été reçu ou explicitement dispensé.

Un FULL_GO distinct cite les paramètres, le design_id, le seed_plan_sha256, les SHA du code et des outils, les chemins, le budget et le caractère exclusivement descriptif du nouveau Full.

Le GO Full ne doit pas être préparé comme déjà accordé.

### Design scientifique

Setup unique :

`FITTED_LW_T7`, N=239, RESIDUAL, fit_id=0.

Familles :

- F0_ISOTROPIC_RESIDUAL ;
- F1_TAIL_RESIDUAL ;
- F2_STRUCTURED_RESIDUAL ;
- F_HEAD_RESIDUAL.

Politiques :

- ONLINE_INFO_MIX_W128 ;
- ONLINE_PREFIX_MIX_W128 ;
- FULL_K.

Conserver :

- H=250 ;
- K=20 ;
- T_fit=1000 ;
- I_star=0.25 en proxy gaussien ;
- alpha=0.05 ;
- gamma_M=504 ;
- marge FPR ±0.01 ;
- marge individuelle eps_v=0.01 ;
- marge descriptive HEAD de 10 % ;
- B=10000.

Le prior commun et la grille DEV sont inchangés.

CAL = 10000 par cellule effective.

NULL_PLAN = 2000 simulations indépendantes.

HOLD = taille commune déterminée avant HOLD par le plan reçu, entre 2000 et 20000.

ALT = 2000 simulations par famille.

Aucune variante gamma_M=5000.

Aucun autre setup, aucune autre application, aucun D6, aucun nouveau fit hors convention approuvée.

### Exécution par phases

SETUP : vérifier et geler la représentation, conformément à la convention de graines reçue.

DEV : sélectionner le multiplicateur commun aux trois politiques sur les nouvelles cohortes DEV. Figer les variantes effectives.

CAL : calculer et geler les seuils des deux priors, en dédupliquant les alias.

Lorsque les priors sont distincts, produire :

1. La partition COMMON, trois politiques et 10 000 simulations par politique.
2. La partition S2_DEV, trois politiques et 10 000 simulations par politique.

Les deux partitions doivent consommer les mêmes observations CAL_NULL, mais rester indépendamment checkpointables et reprenables.

Avant l'admission de chaque groupe, vérifier le crédit CPU et le temps mur restant, conformément à la garde qualifiée.

Ne pas engager un groupe si le temps restant est insuffisant au regard de la borne prudente de sa durée, augmentée de la réserve de vérification, de persistance et de drainage.

Après production d'un groupe, vérifier et sceller sa partition.

Le record global CAL ne peut être déclaré complet que lorsque toutes les partitions requises sont présentes et vérifiées.

En cas d'alias des priors, ne produire qu'un seul ensemble de trois calibrations effectives.

NULL_PLAN : dimensionner HOLD sur les deux blocs de prior, uniquement à partir des nouvelles simulations nulles indépendantes et des seuils CAL.

Conserver `m=3`, `eta=0.10`, `beta=0.20`, `n_plan=2000`, `n_min=2000` et `n_cap=20000`, conformément au protocole reçu.

HOLD : exécuter la nouvelle cohorte réalisée par blocs.

ALT : appliquer les mêmes seuils et politiques gelées aux nouvelles simulations alternatives.

Aucune des simulations ALT historiques ne peut être réutilisée.

Finalisation : produire les résultats descriptifs, les trois lectures Tango prévues, les exports FAIR et le manifeste.

Aucun retour en arrière entre phases pour ajuster un résultat.

### Reprises bornées

Chaque invocation est soumise à son enveloppe autorisée.

Ne pas dépasser le plafond mur ou CPU pour achever artificiellement une partition.

Ne pas démarrer une partition simplement parce que le plafond n'est pas encore atteint : appliquer la garde d'admission qualifiée.

Si l'invocation atteint une limite ou ne dispose plus d'une marge suffisante pour la prochaine partition :

- conserver le dernier préfixe commité ;
- distinguer arrêt propre et arrêt forcé ;
- vérifier les empreintes du préfixe ;
- établir le reçu ;
- calculer le crédit résiduel ;
- présenter une proposition de reprise ;
- attendre la décision écrite prévue.

Si CAL COMMON est déjà commité et que CAL S2_DEV reste à produire, vérifier et réutiliser le groupe COMMON sans recalculer ses 30 000 scans.

Ne pas confondre l'absence du record global CAL.json avec l'absence de partitions CAL déjà commités.

La reprise porte sur le même design, avec le même code et les mêmes graines.

Ne jamais supprimer ou recalculer silencieusement une partition déjà commitée.

Ne pas agrandir l'enveloppe scientifique d'un design en cours sans décision nouvelle.

Si une partition ne peut pas tenir dans l'enveloppe malgré la qualification reçue, préserver les preuves et arrêter.

Si un changement de configuration, de fractionnement ou de code est requis, soumettre un nouveau protocole avant exécution.

## 7. Audit Full indépendant en deux passes

### Passe pré-ALT

Exécuter l'auditeur avec le mandat `--pre-alt`.

Il doit vérifier, sans lecture d'ALT ni de la publication :

- tous les inputs SETUP → HOLD ;
- les résultats et empreintes de DEV ;
- le prior numérique sélectionné ;
- les cellules et seuils CAL ;
- les rangs GE ;
- le plan nul ;
- la couverture des blocs HOLD ;
- les FPR ;
- les statuts individuels ;
- les discordances et intervalles Tango ;
- les diagnostics HOLD ;
- la géométrie HEAD.

Enregistrer le SHA-256 du rapport obtenu, vérifié indépendamment, dans le nouveau reçu.

Le scellé doit être constitué avant la première lecture ALT par l'auditeur et par l'analyse scientifique de réception.

Ne pas prétendre que le CLI historique garantit un arrêt du producteur après HOLD : `run_phases` enchaîne les contrôleurs jusqu'à ALT.

Si le producteur a déjà généré ALT, documenter la chronologie exacte. Cela ne permet ni à l'auditeur pré-ALT ni à l'analyste d'ouvrir les résultats ALT avant scellement.

Si une séparation physique avant génération ALT a été approuvée dans A1/A2, vérifier en plus son respect.

### Passe ALT

Vérifier le sceau pré-ALT et les hashes correspondants avant toute lecture ALT.

Exécuter la passe `--alt` de l'auditeur reçu.

Reconstituer indépendamment :

- le contenu des exports ;
- les RMST ;
- les fractions détectées et censurées ;
- les contrastes ;
- les IC bootstrap ;
- les diagnostics HEAD ;
- les diagnostics de sélection ;
- les identités de publication et de réalisation.

Préserver les deux rapports, leurs SHA et leurs inventaires d'entrée.

En cas de refus, conserver les preuves et arrêter la réception scientifique. Ne pas modifier rétroactivement les CSV pour rendre l'audit positif.

## 8. Rapport scientifique obligatoire

Produire une analyse autonome, sourcée aux nouveaux CSV, au Full Gaussien et au T7 historique.

Distinguer trois comparaisons :

A. Full Gaussien historique contre nouveau T7 alloué, au prior commun.

B. Nouveau T7, prior commun contre prior DEV, à politique fixée.

C. INFO contre PREFIX et INFO contre FULL_K, au sein de chaque prior.

Le rapport doit comprendre, pour chacune des quatre familles :

- RMST des trois politiques ;
- taux de détection ;
- censure ;
- gains relatifs et absolus ;
- différences appariées et IC nominaux ;
- calibration_id et policy_id ;
- FPR HOLD ;
- statuts CP ;
- différences FPR et intervalles Tango ;
- qualifications d'équivalence et de comparabilité ;
- tailles effectivement utilisées.

Présenter les résultats avec et sans possibilité de revendiquer une équivalence FPR observée, en distinguant la conclusion statistique du résultat numérique.

Afficher `NULL_FAILED — NOT_CLAIMABLE` pour toute paire concernée.

Afficher systématiquement les NULL_INCONCLUSIVE.

Ne jamais utiliser l'expression « confirmation H1–H3 sous T7 ».

### Diagnostic spécifique au prior

Publier exactement :

- la valeur de s2_common ;
- la valeur de s2_dev ;
- le multiplicateur ;
- les critères DEV des quatre candidats ;
- les identités des six cellules ou des trois cellules uniques en cas d'alias.

Présenter les contrastes directement appariés INFO_DEV − FULL_K_DEV, en particulier sur F2.

Ne pas utiliser des différences calculées contre INFO_COMMON comme substitut à ce contraste direct.

### Diagnostics complémentaires

Publier pour chaque prior :

- U_PREFIX ;
- D_NI ;
- borne supérieure de D_NI ;
- géométrie HEAD ;
- fréquences de sélection des PC sous H0 et ALT ;
- switching rate ;
- dimension moyenne et histogramme de dimension ;
- Jaccard ALT avec l'oracle proxy.

Les valeurs T7 restent des proxys gaussiens ou des statistiques empiriques de sélection, selon leur nature.

L'extension ne démontre aucune garantie martingale/e-process sous T7.

## 9. Point de décision du chercheur

La comparaison centrale pour l'arbitrage est, sur F2_STRUCTURED_RESIDUAL :

`RMST_FULL_K_S2_DEV` contre `RMST_INFO_S2_DEV`.

La direction du contraste retenu est :

`D = RMST_INFO_S2_DEV - RMST_FULL_K_S2_DEV`.

D positif signifie un avantage ponctuel pour FULL_K.

Fournir une lecture distinguant :

- D positif avec IC nominal entièrement positif ;
- D positif mais IC contenant zéro ;
- D négatif avec IC entièrement négatif ;
- résultat indéterminé ;
- cas où l'équivalence FPR n'est pas établie ;
- cas comportant NULL_FAILED.

Si les deux priors sont égaux, ne pas présenter le résultat comme une sensibilité à un nouveau prior : documenter l'alias et la conséquence pour le point de décision.

Comparer au résultat gaussien historique de 63,893 jours pour FULL_K et 66,441 jours pour INFO avec prior DEV, sans présumer de sa reproductibilité sous T7.

Le chercheur décidera ensuite :

- D6 avec les deux priors ;
- ou avance de la Priorité 3 avant D6.

Ne prendre aucune de ces décisions à sa place.

Ne pas implémenter ni lancer l'Étape 2 ou l'Étape 3.

## 10. Mise à jour documentaire et réception

Ajouter une nouvelle entrée dans `docs/DEVIATIONS.md`, sans réécrire les anciennes.

Elle doit documenter :

- l'extension prospective allouée ;
- son caractère descriptif ;
- la séparation allocation/confirmation ;
- les nouvelles cohortes ;
- la convention de graines ;
- l'extension S2_DEV ;
- les diagnostics ;
- les réserves de multiplicité et FIT_CONDITIONAL ;
- les éventuels écarts techniques reçus.

Mettre à jour `docs/MAPPING.md` avec :

- nouveaux fichiers ;
- producteurs ;
- identités ;
- sélecteurs CSV ;
- empreintes ;
- références du GO ;
- audits ;
- reçus ;
- provenance des diagnostics ;
- chemins locaux des preuves conservées.

Rédiger les nouveaux reçus de qualification, pilote éventuel et Full.

Joindre les SHA réels du manifeste, des CSV, de l'auditeur et des deux rapports scellés.

Rejouer l'inventaire des publications protégées après chaque réception.

## 11. Critères binaires de réception Full

- Périmètre scientifique autorisé : PASS/FAIL.
- Rôles et graines conformes : PASS/FAIL.
- s2_dev choisi sur DEV uniquement : PASS/FAIL.
- CAL 10000 pour chaque cellule effective : PASS/FAIL.
- NULL_PLAN indépendant, 2000 simulations : PASS/FAIL.
- HOLD figé avant exécution et <= 20000 : PASS/FAIL.
- HOLD complet pour les deux priors : PASS/FAIL.
- ALT 2000 par famille : PASS/FAIL.
- NPZ et fichiers publiés conformes à la limite : PASS/FAIL.
- Contrastes directs S2_DEV : PASS/FAIL.
- Diagnostics HEAD et sélection : PASS/FAIL.
- Aucune ligne confirmatoire : PASS/FAIL.
- Qualifications proxy conservées : PASS/FAIL.
- Audit pré-ALT : PASS/FAIL.
- Audit ALT : PASS/FAIL.
- Intégrité ledger et enveloppe : PASS/FAIL.
- Manifest et FINAL concordants : PASS/FAIL.
- Publications historiques inchangées : PASS/FAIL.
- Cartographie documentaire : PASS/FAIL.

La présence d'un NULL_INCONCLUSIVE ou l'absence de gain d'INFO n'est pas en soi un FAIL d'intégrité.

Un résultat scientifique défavorable doit être reçu comme tel, sans être transformé en anomalie technique.

ARRÊT OBLIGATOIRE après livraison de l'analyse, des preuves et du point de décision.

Ne pas commiter, pousser ou ouvrir D6 avant la décision écrite du chercheur.
