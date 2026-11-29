Reprends l'orchestration du lot **A2** à partir de **R11** dans `<stream-worktree>` (base `075d62f78811e7729ebf87ead5ca260e9afde7ca`). Les lots **R1 à R10** sont clos et validés (`1 628` tests verts, `pyflakes` vert, quatre publications historiques intactes).

### 1. Documents de référence et prise de contexte (lecture ciblée d'abord)
- `CLAUDE.md`
- `prompts/CODEX-stream-32-t7-p1-p4-PROMPT_02-A2.md` (notamment §0, §1.1–3, §13 Lot A2.9, §14 Non-régression et §15 Réception A2)
- `prompts/SPEC-stream-32-t7-p1-p4.md` et `prompts/plans/plan-32-t7-p1-p4.md`
- `prompts/CODEX-stream-32-t7-p1-p4-PROMPT_03.md` (à titre préparatoire uniquement pour aligner les contrats R11 de qualification `QUAL_SMOKE`, sonde `CAL=10 000`, ledger, verrou `9>&-` et `MANUAL_FALLBACK` — **aucune exécution runtime ou scientifique autorisée dans ce mandat**)
- `logs/stream-32-t7-p1-p4/a2/continuation.md` (lire la section `R10 closeout` et les 80 dernières lignes)
- `logs/stream-32-t7-p1-p4/a2/claude-job.sh`, `logs/stream-32-t7-p1-p4/a2/vibe-job.sh` et `logs/stream-32-t7-p1-p4/a2/r10-audit-pytest-job.sh`
- Références historiques autorisées **exclusivement en lecture seule** pour R11/R12 sous `<historical-student-t7-worktree>/logs/stream-32-t7/` : `run-t7.sh`, `check-t7-status.sh`, `t7-worker.sh` (fermeture `9>&-`), `a2/launcher-counter-review.md`, et `a2/a2_pytest_scope.py` uniquement en R12 si `data/raw/` est incomplet. **Interdiction formelle** d'importer, copier ou exécuter `t7-supervisor.py`, `t7-wall-guard.py` ou tout script sous `logs/stream-32/`.

### 2. Autorité et garde de budget Claude (~3 € restants avant dimanche 2026-11-29 12:00 CET)
- Statut d'entrée : `TECHNICAL_GO = GRANTED` (fin d'A2 : R11–R12 uniquement) ; `RUNTIME_GO`, `PILOT_GO`, `FULL_GO`, `GIT_CLOSEOUT_GO` restent **ABSENTS**.
- **Règle stricte de gestion des modèles (override `PROMPT_02-A2.md` §0) :**
  1. **N'utilise plus `claude-opus-5-5` jusqu'au reset du `2026-11-29 12:00 CET` (`11:00 UTC`).**
  2. Pour le **crochet d'arrêt après `CAL` dans `experiments/pca_info_online.py`** (et uniquement en ultime secours si `vibe-job.sh` échoue après deux essais ciblés sur le superviseur Python R11), adapte minimalement `claude-job.sh` pour accepter `claude-sonnet-5-5` (via argument ou variable `CLAUDE_MODEL`, tout en gardant lecture seule stricte, SHA et logs) et lance avec `--model claude-sonnet-5-5 --effort high`.
  3. **En cas d'erreur de quota Claude avant `2026-11-29 12:00 CET` (`11:00 UTC`), ne relance aucun appel Claude avant cette échéance** : bascule intégralement sur Mistral Vibe.
  4. **Utilise `vibe-job.sh` en priorité pour tout le reste de R11** (tests RED du crochet `CAL`, scripts lanceurs/status/worker, nouveaux superviseur et wall-guard Python R11, projets YAML `QUAL_SMOKE` et `QUAL_CAL10K` avec `authorization: null`, et suite de tests sur fixtures `tests/test_stream32_t7_p1_p4_launcher.py`).
     - Paramètres Vibe obligatoires : `--model deepseek-v4.1-flash --thinking max --max-turns 16 --time-limit 600` (avec `--workdir "$PWD" --trust --agent ask --enabled-tools read_file --output json`, déjà configurés dans `vibe-job.sh`).
     - **Discipline anti-`turn_limit` :** pour éviter tout code retour `3`, fournis toujours dans le brief `stdin` les plages exactes d'ancrage, les signatures ciblées, les imports/exceptions exacts et les clés de schéma sans demander d'exploration aveugle. Applique la contre-revue statique Codex `xhigh` avant tout `apply_patch`.

### 3. Périmètre technique à exécuter maintenant (R11 puis R12)
1. **R11 — Chemin d'arrêt après `CAL` (`QUAL_CAL10K`) :**
   - Ajoute via RED/GREEN le mécanisme borné permettant à la sonde `QUAL_CAL10K` (`N=239`, `H=250`, `K=20`, `FITTED_LW_T7`, `CAL=10 000`) de s'arrêter proprement juste après le scellement de `CAL.json` avant d'entrer dans `HOLD`/`ALT` (plan inapplicable avec zéro ligne `HOLD`/`ALT`), sans altérer le comportement des chemins Full, Pilote ou historiques.
2. **R11 — Lanceur `systemd-run`, garde-fou temps mur, ledger et configs de qualification :**
   - Dérive indépendamment sous `logs/stream-32-t7-p1-p4/` le lanceur, le worker (`.venv/bin/python` absolu, variables BLAS=1, verrou `<main-checkout>/logs/.jepa_execution.lock` acquis dans le worker sur FD `9` et fermé par `9>&-` vers les descendants puis `exec 9>&-` avant `codex queue --resume --thread "$CODEX_THREAD_ID"`), le ledger transactionnel en deux temps (double `fsync`), la comptabilité cgroup (`MemoryMax`, `CPUAccounting`, `memory.peak`, `memory.events`), le wall-guard, la logique de réconciliation sur perte CPU, et le script `check-status` (`MANUAL_FALLBACK`).
   - Prépare les projets YAML de qualification `QUAL_SMOKE` et `QUAL_CAL10K` avec `authorization: null`.
   - Couvre par RED/GREEN sur fixtures l'ensemble des cas de `PROMPT_02-A2.md` §13 (verrou concurrent, non-fuite FD 9, ledger atomique, réservation avant lancement, reçus par jeton, perte de mesure CPU, drainage, débit conservateur, reprise avec/sans autorité, kill après partition et avant FINAL, modification d'inventaire, `MANUAL_FALLBACK`).
3. **R12 — Non-régression complète et réception A2 (`PROMPT_02-A2.md` §14–15) :**
   - Zéro appel Claude/Vibe pendant R12 (exécution déterministe et vérifications uniquement, via scripts détachés de type `r10-audit-pytest-job.sh` sous verrou partagé).
   - Vérifie `make prompts-check` (résultat exigé : `34/34` sans modifier `tools/check_prompts.py` ni `EXPECTED_IDS`).
   - Exécute `make check` avec `PYTEST_ADDOPTS="${PYTEST_ADDOPTS:+$PYTEST_ADDOPTS }--basetemp=/tmp/jepa-stream-32-t7-p1-p4-A2.M51qgHH5"` (en vérifiant que les gardes `torch` conda-forge et `test_post2019_rows_never_reach_fit_thresholds_stress` s'exécutent). Si `data/raw/` est absent ou partiel, applique explicitement la validation synthétique en deux temps documentée en §14.3 sans exclure aucun test T7/nouveau.
   - Si `experiments/pca_info_online.py` a été modifié en R11, rejoue impérativement toute la suite à 5 fichiers de R10 après le dernier patch R11.
   - Produis les sorties `--describe` des 4 configurations (`QUAL_SMOKE`, `QUAL_CAL10K`, `Pilot`, `Full`), le manifeste complet des SHA-256 réels gelés pour la qualification, la vérification octet pour octet des 4 publications historiques, et la matrice binaire PASS/FAIL complète de §15 dans la réception A2.

4. **ARRÊT OBLIGATOIRE à la livraison de la réception A2.** Ne lance ni runtime réel, ni sonde `CAL=10 000`, ni Pilote, ni Full, ni commit Git sans mon `RUNTIME_GO` écrit.
