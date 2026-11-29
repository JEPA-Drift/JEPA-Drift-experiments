# MANDAT CODEX — Étape 1 Student-t7 P1+P4 — Clôture Git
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

## 1. Autorité et périmètre

La réception scientifique et technique de la nouvelle campagne Full a été acceptée par le chercheur.

Vérifier la présence d'une décision positive écrite de clôture Git.

Ce mandat autorise exclusivement la clôture du travail reçu, conformément à CLAUDE.md.

Il n'autorise :

- aucune nouvelle simulation ;
- aucun nouvel ajustement du détecteur ;
- aucune modification des paramètres scientifiques ;
- aucune relance gaussienne ;
- aucune campagne D6 ;
- aucune implémentation OUTER_FIT, F0-uniforme ou estimation robuste.

Le futur arbitrage de la feuille de route reste une décision du chercheur.

## 2. Contrôle préalable de l'état Git

Vérifier :

- branche courante ;
- HEAD ;
- état du worktree ;
- état réel de main et origin/main ;
- base commune ;
- fichiers suivis et non suivis ;
- modifications appartenant au présent mandat ;
- état du verrou partagé ;
- absence d'exécution active.

Ne pas intervenir dans un autre worktree sans autorité correspondante.

Ne jamais utiliser git stash, checkout ou reset dans un worktree appartenant à une autre instance.

Toute divergence non expliquée entraîne un arrêt.

## 3. Préservation des publications historiques

Rejouer l'inventaire A0 des publications :

- `results/pca_info_online/full-gaussian/`
- `results/pca_info_online/pilot-gaussian/`
- `results/pca_info_online/t7-full/`
- `results/pca_info_online/t7-pilot/`

Comparer leur inventaire, leurs tailles et leurs octets au commit :

`075d62f78811e7729ebf87ead5ca260e9afde7ca`

Vérifier également :

- configurations historiques ;
- GO historiques ;
- reçus et audits historiques ;
- manifestes ;
- wrapups ;
- plans et amendements historiques.

Les ajouts de nouvelles sections à DEVIATIONS.md et MAPPING.md ne doivent pas réécrire les décisions anciennes.

La porte historique §18 demeure inchangée.

Aucune correction a posteriori des résultats historiques n'est autorisée.

Un seul fichier historique altéré sans mandat spécifique implique un refus de clôture.

## 4. Vérification de la nouvelle publication

Vérifier l'inventaire complet des nouveaux fichiers FAIR.

Pour chaque publication autorisée, contrôler :

- design_id ;
- realization_id ;
- SHA-256 du manifeste ;
- SHA-256 de tous les payloads ;
- statut FINAL=PUBLISHED ;
- SHA-256 des rapports d'audit ;
- SHA-256 du code et des outils employés ;
- références des GO ;
- filiation des reprises ;
- inventaire terminal.

Vérifier les colonnes et qualifications des nouveaux diagnostics.

Les exports T7 alloués ne doivent contenir aucune ligne confirmatoire H1–H3.

Conserver les NULL_INCONCLUSIVE et les éventuels NULL_FAILED.

Les verdicts défavorables ne doivent être ni supprimés ni reformulés comme des succès.

Les fichiers binaires de staging restent locaux et ignorés par Git.

Ne commiter ni NPZ de staging, ni rapports volumineux, ni données quotidiennes brutes, ni journaux d'exploitation locaux.

Les références aux preuves locales doivent être accompagnées d'empreintes réellement calculées.

## 5. Finalisation documentaire

Vérifier que le plan A1, les décisions GO successives, la spécification A2, les reçus et l'analyse Full sont présents et cohérents.

Vérifier la nouvelle entrée DEVIATIONS.md et la cartographie MAPPING.md.

Préparer ou actualiser :

`prompts/wrapups/wrapup-32-t7-p1-p4.md`

Le wrapup doit être rédigé en anglais conformément à CLAUDE.md.

Il doit couvrir :

- objectif initial ;
- base Git ;
- lots A0/A1 et A2 ;
- décisions d'autorisation ;
- modifications de schéma et de code ;
- preuves TDD ;
- non-régressions ;
- qualification runtime ;
- pilote ou dispense écrite ;
- Full ;
- enveloppes et mesures ;
- reprises et réconciliations ;
- audits indépendants ;
- résultats scientifiques ;
- réserves ;
- SHA des principaux livrables ;
- état du point de décision sur s2_dev.

Documenter les différences entre :

- résultat numérique ;
- qualification du nul ;
- équivalence FPR ;
- conclusion descriptive ;
- confirmation historique gaussienne.

Indiquer explicitement que D6 n'a pas été ouvert.

Si le chercheur a déjà rendu son arbitrage pour l'Étape 2, le référencer sans l'exécuter.

## 6. Ordre obligatoire des opérations de clôture

Appliquer l'ordre de CLAUDE.md :

1. Wrapup écrit et actualisé.
2. Réindexation jCodeMunch et Graphify avec `tools/reindex_graphify_jcodemunch.sh`.
3. `make prompts-check`.
4. `make check`, selon le périmètre effectivement disponible et la procédure reçue.
5. Commit ou série de commits autorisée.
6. Contrôles de la plage à intégrer et à pousser.
7. Intégration fast-forward de la branche sur main.
8. Validation complète sur main, si la validation du worktree a dû être limitée au périmètre synthétique.
9. Réception définitive de la clôture.

Avant chaque commit, actualiser le wrapup et vérifier que `make check` a été exécuté conformément au contrat applicable.

Exécuter les vérifications requises sous le verrou partagé.

### 6.1. Conservation du registre historique des prompts

Exécuter `make prompts-check`.

Le résultat attendu reste 34/34.

Les nouveaux documents de l'extension sont situés sous `prompts/plans/`, `prompts/` et `prompts/wrapups/`, et ne constituent pas de nouveaux prompts enregistrés dans `prompts/streams/`.

Ne modifier ni `EXPECTED_IDS`, ni les motifs de découverte de `tools/check_prompts.py`, ni le master `prompts/Prompts_Claude_Code_v5.md`.

Tout écart au registre historique constitue un motif d'arrêt, sauf décision écrite spécifique.

### 6.2. Validation avant commit dans le worktree

Utiliser les exécutables de `.venv`, les variables BLAS requises et le verrou partagé.

Exécuter pytest avec un `--basetemp` extérieur au worktree et à la racine logique du producteur.

Cette disposition est nécessaire pour prévenir l'échec artificiel de chemin relatif documenté lors de l'A2 T7 historique pour :

`tests/test_pca_drift_contracts.py::test_post2019_rows_never_reach_fit_thresholds_stress`

notamment son assertion à la ligne 1193.

Appliquer l'option aux deux invocations pytest effectuées par `make check`, par exemple au moyen de `PYTEST_ADDOPTS`.

Ne pas modifier le test, ses assertions ou le producteur pour contourner ce problème.

Si le test échoue malgré l'utilisation d'un répertoire temporaire externe, examiner la cause réelle de l'échec.

### 6.3. Validation en deux temps

Lorsque toutes les données et références requises sont disponibles dans le worktree, exécuter `make check` complet avant commit.

Lorsque `data/raw/` ou les données dérivées nécessaires sont absentes ou partielles, appliquer la procédure en deux temps documentée dans :

- `prompts/RECEIPT-stream-32-t7-tech-A2-20261122.md` ;
- `prompts/wrapups/wrapup-32-t7.md`.

Cette procédure nécessite une autorisation explicite couvrant la validation différée.

#### Temps 1 — Validation synthétique tracée

Exécuter `make check` dans le worktree avec le périmètre synthétique approuvé.

Consigner :

- commande ;
- environnement ;
- chemin `--basetemp` ;
- SHA des éventuels plugins locaux ;
- critères de sélection ;
- liste des ignores ;
- liste des deselections ;
- liste des skips ;
- résultats ;
- durée ;
- codes de retour.

Inclure l'ensemble des tests pertinents du nouveau producteur, des nouveaux exports, de l'auditeur, des mécanismes CAL/HOLD et des reprises.

Ne pas exclure un test nouveau en raison de son échec.

Le wrapup doit préciser :

`make check — périmètre synthétique : PASS`

et, si elle n'a pas encore été exécutée :

`make check complet sur main : PENDING_POST_FAST_FORWARD`.

La qualification synthétique ne doit jamais être présentée comme un PASS complet.

#### Temps 2 — Validation complète après intégration fast-forward

Après intégration fast-forward sur main, exécuter `make check` complet dans l'environnement disposant des données locales nécessaires.

Ne pas réutiliser les options de deselection du périmètre synthétique.

Conserver l'utilisation d'un répertoire pytest temporaire extérieur à la racine logique du producteur.

Vérifier le commit exact testé.

Lorsque cela est opérationnellement possible et autorisé, privilégier une intégration fast-forward locale sur main suivie du contrôle complet avant le push.

Si la procédure d'intégration autorisée implique d'abord le fast-forward du main distant, la validation complète reste une obligation de réception post-intégration.

Dans ce second cas, ne pas déclarer la clôture entièrement validée tant que ce contrôle n'a pas été reçu.

Si main appartient à une autre instance active ou si les données nécessaires restent indisponibles, arrêter et signaler l'obligation pendante.

Ne pas intervenir dans un autre worktree pour achever artificiellement cette validation.

### 6.4. Gestion des échecs et réception des contrôles

En cas de test échoué, distinguer un défaut nouveau d'un incident historique reproduit, fournir les preuves et attendre une décision écrite si nécessaire.

Un échec non résolu ne permet pas un push de clôture.

L'indisponibilité documentée de tests data-backed, dans le cadre d'une procédure en deux temps explicitement autorisée, ne doit pas être confondue avec un test exécuté et échoué.

Si un échec apparaît lors de la validation complète post-intégration :

- conserver les journaux et le commit testé ;
- ne pas modifier les publications scientifiques ;
- ne pas réécrire l'historique Git ;
- ne pas utiliser force-push ;
- déclarer la clôture en attente de résolution ;
- soumettre une correction ou un nouveau mandat au chercheur.

La réception finale doit distinguer trois résultats :

- `PROMPTS_CHECK_PASS` : 34/34 ;
- validation synthétique du worktree ;
- validation complète sur main.

La clôture Git et la validation complète du dépôt constituent deux faits distincts.

Ne pas attribuer de PASS à une vérification encore pendante.

## 7. Contrôle de la plage Git

Indexer uniquement les chemins explicitement autorisés.

Ne pas utiliser un ajout global susceptible d'inclure des fichiers étrangers.

Contrôler :

- absence de modification des quatre publications historiques ;
- absence de données EUROFIDAI ;
- absence de fichier sous `data/raw/eurofidai/` ;
- absence de fichier sous `data/derived/d4_eurofidai/` ;
- absence de logs, caches, NPZ ou preuves locales ;
- absence de fichier dépassant la limite du dépôt ;
- respect de la limite stricte de 50 Mio applicable aux payloads du nouveau design ;
- absence de chemins machine privés inutilement publiés ;
- absence de données d'identification du chercheur ;
- absence de secret ;
- identité Git anonymisée conforme au dépôt ;
- messages Conventional Commits, en anglais, sans trailers ni watermark.

Les contrôles doivent porter sur la plage réellement destinée à être poussée, et pas uniquement sur le dernier diff du worktree.

Si le contrôle pré-commit a été effectué sur un périmètre synthétique réduit, appliquer la procédure de validation en deux temps autorisée en §6.

Après rebase éventuel, rejouer les contrôles du worktree sur la nouvelle base.

La validation complète devra ensuite être réalisée sur main après intégration fast-forward, avec les données locales disponibles et sans les deselections propres au worktree.

Vérifier que le code testé sur main correspond au commit effectivement intégré.

Ne pas présenter l'intégration Git comme une réception complète du dépôt tant que ce contrôle est pendant.

Privilégier, lorsque cela est possible sans interférer avec une autre instance, le contrôle complet sur main local après fast-forward et avant push.

Si l'intégration distante doit précéder ce contrôle conformément à la procédure approuvée, consigner explicitement l'état `PENDING_POST_FAST_FORWARD` jusqu'à réception du résultat complet.

Ne pas ouvrir D6 tant que la clôture technique reste incomplète, sauf décision écrite distincte du chercheur.

## 9. Réception finale

Fournir :

- commit(s) créé(s) ;
- SHA de HEAD final ;
- SHA de origin/main vérifié ;
- liste des nouveaux fichiers publiés ;
- SHA des nouvelles publications ;
- comparaison finale avec l'inventaire historique ;
- résultat de make prompts-check ;
- résultat de make check sur le périmètre synthétique, si applicable ;
- résultat de make check complet ;
- commit exact testé lors de chaque validation ;
- références des journaux de contrôle ;
- résultat des contrôles de confidentialité ;
- références du wrapup et des audits ;
- état du verrou ;
- état des preuves locales.

Si la validation en deux temps a été appliquée, fournir explicitement :

- la décision ayant autorisé cette procédure ;
- le périmètre synthétique exécuté ;
- la liste des exclusions ;
- le résultat pré-commit ;
- le résultat complet post-fast-forward ;
- les éventuels écarts restant à résoudre.

Matrice finale PASS/FAIL :

- réception scientifique respectée ;
- aucune nouvelle expérience ;
- wrapup complet ;
- réindexation exécutée ;
- registre des prompts préservé, 34/34 ;
- contrôles Git exécutés ;
- tests synthétiques requis positifs ;
- validation complète du dépôt positive ;
- publications historiques inchangées ;
- nouvelle publication intègre ;
- confidentialité et anonymisation conformes ;
- intégration fast-forward conforme ;
- aucune ouverture D6.

Si une vérification complète reste pendante, ne pas lui attribuer un verdict PASS. Employer explicitement un statut d'attente accompagné de sa cause.

Le rapport final doit distinguer clairement :

1. Clôture locale.
2. Intégration effectivement vérifiée sur origin/main.
3. Validation complète du dépôt après intégration.

Ne pas annoncer un push si seul un commit local a été créé.

Ne pas annoncer une validation complète si seul le périmètre synthétique a été exécuté.

Ne pas annoncer une campagne supplémentaire.

ARRÊT FINAL après réception Git et contrôle des obligations de validation.

La prochaine phase de recherche dépend exclusivement de l'arbitrage du chercheur sur le résultat INFO contre FULL_K avec s2_dev.
