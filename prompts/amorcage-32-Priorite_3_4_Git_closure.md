# AMORÇAGE NOUVELLE INSTANCE CODEX — CLÔTURE GIT STREAM 32 T7 P1+P4 (PROMPT 4)

Tu prends le relais dans une nouvelle session propre pour exécuter **exclusivement** le mandat de clôture Git défini dans `CODEX-stream-32-t7-p1-p4-PROMPT_04.md` (règles d'exécution ci-dessous + sections 1 à 9 de `PROMPT_04`), dans le worktree existant :
- Worktree : `<stream-worktree>`
- Branche : `stream-32-t7-p1-p4` (base de départ attendue : `075d62f78811e7729ebf87ead5ca260e9afde7ca`)

## 1. DÉCISIONS ÉCRITES DU CHERCHEUR (AUTORITÉ D'ENTRÉE)

1. **Réception Gate 3C et `GIT_CLOSEOUT_GO = GRANTED` :**
   - J'accepte la réception scientifique et technique du Full Student-t7 P1+P4 (`prompts/AUDIT-stream-32-t7-p1-p4-full-20261129.md`, `prompts/RECEIPT-stream-32-t7-p1-p4-full-20261129.md`, `docs/DEVIATIONS.md`, `docs/MAPPING.md`).
   - J'accorde formellement le **`GIT_CLOSEOUT_GO`** pour exécuter `CODEX-stream-32-t7-p1-p4-PROMPT_04.md`.

2. **Arbitrage Étape 2 (à référencer dans `wrapup-32-t7-p1-p4.md` sans rien ouvrir ni exécuter) :**
   - Au vu du contraste F2 sous `s2_dev` (`D = +4,0375 j`, IC 95 % `[3,4160 ; 4,6675]`, équivalence FPR non établie, pas de `NULL_FAILED`), ma décision d'orientation pour l'Étape 2 est d'engager ensuite **D6 avec les deux priors (`s2_common` et `s2_dev`)** afin d'évaluer l'effet sur données financières réelles.
   - **Interdiction stricte d'ouvrir, préparer, modifier du code ou exécuter D6 durant ce mandat.**

3. **Validation `make check` en deux temps (autorisée si nécessaire) :**
   - Si `data/raw/` ou les données dérivées nécessaires à la suite complète sont absentes ou partielles dans le worktree, j'autorise explicitement la procédure de validation en deux temps (§6.3 de `PROMPT_04`) : validation synthétique tracée dans le worktree avec `--basetemp` externe dédié, puis validation complète sur `main` après intégration fast-forward (avant push si `main` est libre localement, sinon marquée `PENDING_POST_FAST_FORWARD` si le push doit précéder).
   - N'invente ni ne réutilise le répertoire temporaire A2 déjà fermé : réserve un `--basetemp` absolu neuf sous `/tmp/` extérieur au worktree et au dépôt principal, et passe-le via `PYTEST_ADDOPTS`.

4. **Dérogation outillage — ZÉRO appel `claude -p` (crédit épuisé jusqu'à 12:00 CET) :**
   - En application stricte du §0.2 de `PROMPT_04`, **n'invoque JAMAIS `claude -p`** durant cette clôture.
   - Rédige directement `prompts/wrapups/wrapup-32-t7-p1-p4.md` en anglais dans Codex (ou, si tu souhaites uniquement un avis auxiliaire de lecture/relecture, tu peux éventuellement utiliser `vibe -p` avec `GLM-5.3` en mode lecture seule, mais cela reste totalement facultatif et soumis à ta revue directe).
   - Interdiction absolue d'éditer du code scientifique, des tests ou l'auditeur.

## 2. LECTURE OBLIGATOIRE SUR DISQUE EN DÉBUT DE SESSION (NE RIEN SUPPOSER)

Avant toute action d'écriture ou commande Git :
1. Lis intégralement `CLAUDE.md`, `CODEX-stream-32-t7-p1-p4-PROMPT_04.md` (ou son exemplaire local), `docs/DEVIATIONS.md` (notamment `C-pca-info-online-t7-p1-p4-allocation`), `docs/MAPPING.md` (`Stream 32 allocated Student-t7 P1+P4 Full`).
2. Lis les pièces de traçabilité de cette campagne sur disque :
   - le reçu A2 (`prompts/RECEIPT-stream-32-t7-p1-p4-tech-A2-*.md`),
   - `prompts/RECEIPT-stream-32-t7-p1-p4-runtime-3A-20261128.md`,
   - `prompts/GO-stream-32-t7-p1-p4-full-20261128.md`,
   - `prompts/RECEIPT-stream-32-t7-p1-p4-full-20261129.md`,
   - `prompts/AUDIT-stream-32-t7-p1-p4-full-20261129.md`,
   - le journal de continuation sous `logs/stream-32-t7-p1-p4/` (notamment pour récupérer la liste exacte des skips A2 et des écarts de durée déjà acceptés à consigner dans le wrap-up).
3. Vérifie l'état réel de `git status`, `HEAD`, `main`, `origin/main`, `git merge-base HEAD main` et du verrou `<main-checkout>/logs/.jepa_execution.lock`.
   - **Point de vigilance sur `main` :** vérifie si `main` ou `origin/main` a avancé au-delà de `075d62f78811e7729ebf87ead5ca260e9afde7ca` (notamment vers un éventuel commit `879daa47...` présentant un échec préexistant de `make prompts-check`). Si un rebase sur `main` ou `origin/main` risque de casser `make prompts-check` (34/34), ou si un contrôle `make check` / `make prompts-check` échoue, **ARRÊTE immédiatement avant tout commit/rebase/push** et demande mon arbitrage écrit avec les preuves exactes.

## 3. EXÉCUTION DU MANDAT `PROMPT_04`

Applique exactement l'ordre du §6 de `CODEX-stream-32-t7-p1-p4-PROMPT_04.md` :
1. Rédige et mets à jour `prompts/wrapups/wrapup-32-t7-p1-p4.md` en anglais (couvrant tous les points du §5, y compris les écarts A2, l'indisponibilité `memory.peak`/`memory.events` cgroup du Full, la dispense Pilote, la reprise à 68 fichiers, les 19/19 PASS, `D = +4,0375 j`, l'absence d'ouverture D6 et l'arbitrage Étape 2 ci-dessus).
2. Contrôle l'intégrité octet pour octet des 4 publications historiques (`full-gaussian`, `pilot-gaussian`, `t7-full`, `t7-pilot`) et de la nouvelle publication `results/pca_info_online/t7-p1-p4-full/`.
3. Exécute `tools/reindex_graphify_jcodemunch.sh`.
4. Exécute `make prompts-check` (attendu 34/34) et `make check` sous le verrou partagé avec le `.venv/bin/python` absolu, les variables BLAS/seed de `CLAUDE.md`, et `--basetemp` externe.
5. Vérifie strictement la plage Git (aucun `logs/`, aucun staging NPZ, aucun fichier > 50 Mio, aucune donnée EUROFIDAI, aucun chemin machine privé inutilement publié, identité Git anonymisée `JEPA-Drift Authors <jepa.drift@gmail.com>`, Conventional Commits sans trailers ni watermark), commite uniquement les chemins autorisés, intègre sur `main` en fast-forward, exécute la validation complète sur `main` si la validation worktree était synthétique, et livre la réception finale (§9 de `PROMPT_04`).
