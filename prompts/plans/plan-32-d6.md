# Plan d'implémentation · Stream 32-D6

**Projet A1.** Cible, hypothèses, défauts et critères normatifs dans la [spécification D6](../SPEC-stream-32-d6.md) et le [draft YAML](../../configs/pca_info_online_d6_draft.yaml). Un producteur D6 adapte des scores à des noyaux existants. Un auditeur indépendant reconstruit la filiation et l'inférence. Le code, les tests et l'exploitation sont des tâches futures sous leurs autorisations respectives.

## Décision GO intégrée

A0/A1 est mandaté. Décision du chercheur sur TECHNICAL_GO, arbitrages et réception T7 séparée en attente. Le projet de décision et ses empreintes figurent dans le [reçu A1](../RECEIPT-stream-32-d6-A1-draft.md). La base dédiée est `519eaf5f3e229e0ca02e951955e58c804571f10d`, branche `stream-32-d6`. Les seuils d'admission, profils et fixtures de ce plan sont des propositions pré-outcomes. Si le calendrier, un axe, une empreinte ou la provenance échoue, consigner le blocage et demander une décision avant toute modification de design.

## Chemins et réutilisation

| Chemin proposé | Rôle |
| --- | --- |
| `experiments/pca_info_online_d6.py`, `tests/test_pca_info_online_d6.py` | Lecteur D3 borné, source/seed, fits, adaptateur scan, phases, exports et tests de contrat. |
| `tools/ops/audit_stream32_d6.py`, `tests/test_stream32_d6_audit.py` | Audit indépendant `--pre-alt` puis `--alt`, fixtures adversariales. |
| `tools/ops/stream32_d6_runtime.py`, `tools/ops/run_stream32_d6.sh`, `tests/test_stream32_d6_runtime.py` | Adaptation prospectivement scellée de R11. Le même script présente `run` et `check-status` et porte le worker FD9. |
| `configs/pca_info_online_d6_qual_synthetic.yaml` | Deux profils de qualification synthétique sous des identités distinctes de D6, avec `authorization: null` dans le YAML scientifique. |
| `docs/sections/pca_info_online_d6.md`, `docs/MAPPING.md`, `docs/DEVIATIONS.md` | Documentation ultérieure de provenance, parcours de chiffres et arbitrages adoptés, sous la porte du lot concerné. |

| API relue à la base | Décision et garde |
| --- | --- |
| `sp500.load_splits(subset)`, `sp500.load_d3_239()`, `sp500._load_wide(out_dir)` | Reprendre la convention de splits et d'alignement. Le loader wide fait deux `np.load` complets. Un lecteur exact par tranches NPY remplace ce seul chemin d'I/O pour D6. |
| `pca_drift_benchmark.read_pre2020_panel(cfg, expected, load=np.load)`, `check_pre_j4(days)` | Le lecteur /2 hache des fichiers entiers, matérialise le calendrier entier et hérite d'une exclusion de jour. Reprendre la garde de borne supérieure comme défense supplémentaire, avec index et lecture exacte D6. |
| `ledoit_wolf(X)`, `eigh_desc(sigma)` | Reprendre ces estimations et l'orientation une fois par bloc de fit. `fit_record(X_fit,K)` applique T22 et retourne seulement V/lam/mean, sans Sigma ni shrinkage. Vérifier l'équivalence des sorties V/lam/mean et de T22 sur fixture, sans doubler le fit D6. |
| `population_drift(V,lam,application,eligible,family,I_star,draws)` | Réutiliser avec `RESIDUAL`, liste PC2..PC21 et tirages fournis sur REF. Son `q` est celui du repère d'injection. Utiliser un petit diagnostic D6 pour `beta`, q moniteur et I_joint. |
| `injection.symmetrize(X,rng)`, `injection.inject(X,family,tau_star,I_target,params,rng)` | `symmetrize` fournit le témoin de multiplication d'une ligne entière et le codage des signes. `inject` impose d'autres familles, un fit de fond et une origine zéro-based. D6 ajoute le Delta produit en espace des rendements au jour 1. |
| `cost_vectors(gamma,K)`, `online_masks(Y,window,cost,order)`, `nonoracle_masks(Y,policy)`, `masked_scan(Y,M,s2,h=None)` | Noyaux directs pour trois masques, réutilisés entre priors, et scan inchangé. `nonoracle_scan(Y,bundle,h=None)` accepte le bundle réduit `{label,application,status,s2,policy}`, avec K=20. L'utiliser comme témoin. |
| `common_prior(desc)`, `calibrate_nonoracle(Y,bundle,alpha)`, `rank_threshold(maxima,alpha,rule)` | Adapter seulement les paramètres de `common_prior`. Calibrer les lots réduits témoin via `calibrate_nonoracle` et les CAL globales via `rank_threshold(...,"GE")`. |
| `cp_bounds(k,n,tail)`, `tango_interval(b,c,n,tail)`, `save_fair_csv(df,path)` | Réutiliser les primitives. Construire les paires, les strates, J et les portes avec le schéma D6. Relire en round_trip. |
| `_check_cfg`, `_setup_parameters`, `projection_diagnostics(frame,fit,eligible,deltas,arm)`, `dev_choices(desc,Y_null,Y_alt_by_family,*,primary=False)` | Bras et filiation historiques fermés, projection rejetant D6, DEV imposant le parcours de profondeur. D6 a son schéma, sa géométrie proxy et son agrégation DEV. Conserver les gardes confirmatoires §18, `pca_info_online/1`, `pca_info_online/t7_p1_p4/1` et PCA /2. |
| T7 `audit_stream32_t7_p1_p4.py` | Reprendre l'ordre des passes, le contrôle des partitions, les vérifications d'entrées et les tests de tamper comme patrons. Ses statuts, ses tailles adaptatives et ses identifiants sont propres à T7. |

## Arbitrages soumis à revue

| Décision | Motif | Test futur |
| --- | --- | --- |
| REF commence le 2005-01-03, calendrier par indices du YAML | Premier jour canonique de PRETRAIN. L'exclusion PCA /2 citée dans le reçu est un choix de son propre protocole. | R1 calcule dates, tampons et starts et refuse l'offset déplacé d'un jour. |
| Masques partagés par prior et images du bruit préprojetées, témoins en retours | Évite deux sélections et les répétitions du produit matrice. | R2 change le présent/futur, change le prior et reconstruit l'injection côté retours. |
| Somme entière DEV et alias exact, CP unilatérales, TOST strict | L'égalité est déterministe, la parité historique demeure une lecture distincte. | R3 ties et bords rang, R5 bords des statuts et marges, cas alias. |
| Deux paires PREFIX−FULL_K secondaires ajoutées aux sept prévues | Même calcul et même export. Les quatre paires d'interaction F2 restent préfixées. | R5 exige neuf paires logiques par bloc et famille, et distingue les quatre portes de J. |
| Départs en quatre strates égales à un départ près, ACF et équivalence sur les 32 premières répliques pertinentes | Diagnostics temporels déterministes sans nouvelles clés ni sélection à partir des performances. | R4 contrôle min/max, aucune concaténation, intervalles d'indices et déterminisme des strates. |
| Hash des sept tranches, clause écrite de scellement applicable après TECHNICAL_GO | Le design exige une identité avant D6_RUN_GO. Les cycles A2 restent sur fixtures. La clause proposée autorise seulement le hash après vérification du lecteur. Le manifeste entier reste une référence de provenance. | R1/R6 altèrent un octet autorisé, l'ordre de colonnes et un en-tête. Une fixture piège tout accès non autorisé. |
| 128 lignes par sous-lot et ≤1 000 par partition, audits avant renommage public | Bornes de capacité et égalité des sorties après reprise. | R6/R7 compare des ordres de découpe, teste seuil de taille, crash/renommage et intégrité du préfixe. |
| Deux profils de tailles, primaire par défaut | Le réduit exige incompatibilité technique démontrée et décision écrite avant campagne. | R3/R6 refuse toute substitution de profil, n adaptatif ou GO visant l'autre variante. |

## A2 proposé · ordre minimal des cycles TDD

Après signature A2 et décision T7 séparée, conserver les journaux RED et GREEN, codes retour et SHA, et faire la revue technique de chaque patch. Commande de base pour les cibles synthétiques ci-dessous depuis la racine du worktree.

```bash
env OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 MPLBACKEND=Agg \
  .venv/bin/python -m pytest -q tests/test_pca_info_online_d6.py -k 'd6_r1'
```

- [ ] **R1 — Source, partition, seed, fit et proxy.** Rouge puis vert sur `d6_r1`. En-tête NPY/cutoff en type, forme, ordre et offsets bornés, piège de toute lecture après 2019, actifs dupliqués/inversés, split absent, jour quelconque ajouté, intersections et double embargo. Vérifier bornes des starts, `H=L`, `H>L`, unicité canonique de clés et rôles, reprise monotone, invariance au découpage. Tester NaN/Inf, colonne constante, SPD, gap, orientation, centre estimé vs centre nul, orthonormalité de chaque repère, invariance du fit quand seules les entrées REF changent et proxy REF `0.25` sur quatre supports.
- [ ] **R2 — Scan et prévisibilité.** Rouge puis vert sur `d6_r2`. Témoin scalaire masqué sur petite fixture, score identique au chemin existant, premier axe, timings `t=1,128,129,130,250`, nul/deux ties stables, sans look-ahead ni backfill. Invariance des masques aux priors et post-alarme. Comparaison `symmetrize` et projection directe, translation identique sous signes opposés, rejet des masques non booléens et des mauvais axes.
- [ ] **R3 — DEV, CAL, alias.** Rouge puis vert sur `d6_r3`. Candidats DEV tous scorés, seuil par candidat/politique, égalité exacte et séparations de rôles. `GE/nextafter`, ties, rang trop faible, seuil overflow, maxima invalides, même CAL entre priors et concaténation de maxima de partitions avant rang. Alias sans nouvelle calibration ni scan et arrêt avant HOLD si CAL incomplète.
- [ ] **R4 — HOLD, ALT_NULL, ALT.** Rouge puis vert sur `d6_r4`. Rejets d'indices dupliqués/manquants, de départ, signe, famille, fit, seuil ou prefix SHA altéré. CAL et HOLD disjoints. DEV_ALT et ALT appariés au niveau bruit, ALT_NULL scellé avant ALT, quatre translations indépendantes et F0/HEAD correctement orientés. Tester (T=H), `-1` et counts fixes, lags contigus et strates.
- [ ] **R5 — Inférence et exports.** Rouge puis vert sur `d6_r5`. CP avec (k=0,n) et égalités 0.06. Tango dégénéré, orientation b/c, TOST strict vs parité, refus de claim sous FAIL dans l'un des deux blocs. RMST, fractions, courbes, médiane vide, bootstrap commun et J à quatre temps, alias identité. HEAD 16 profils, seuils 0.8/200 et D_NI. Résumés de projection/corrélations, round-trip FAIR, stabilité des ordres, refus de données quotidiennes et identifiantes à l'export.
- [ ] **R6 — Staging, autorité, audit.** Rouge puis vert avec `tests/test_stream32_d6_audit.py`. Autorité absente, étranger design/stage/GO, hash/digest modifié, prévision sans side effects. Append-only, fichiers strictement <50 Mio, tailles/cellules/phase et clés fermées. Seals et deux passes, tamper de toute filiation, inversions HOLD/ALT_NULL, validateurs indépendants, publication atomique, gap et vérification de sceau.
- [ ] **R7 — Lanceur et sentinelles.** Rouge puis vert avec `tests/test_stream32_d6_runtime.py`. Rejouer le contrat R11 sur fixtures uniquement. Tests de cgroup non drainé, CPU ou mémoire manquants, calcul de réserve, commande, réconciliation, affinité descendante, lock portable FD9, codes retour et notification. Vérifier les tests historiques synthétiques du §18, le CRLF J1, l'identité statique des ports Article B, les quatre gardes Torch et `tests/test_pca_drift_contracts.py::test_post2019_rows_never_reach_fit_thresholds_stress` sur les données permises par les autorités correspondantes.

Le stress post-2019 historique dispose d'une fixture synthétique. Les quatre gardes Torch appellent `d3_char_data()`, qui matérialise les fichiers D3 complets avant découpe. Pour A2, les rejouer avec substitution de fixture synthétique dans le harnais D6, sans éditer les tests historiques, et qualifier le résultat de replay synthétique. Un contrôle historique complet avec fixture originale relève de la réception T7 distincte. `make check` complet ne figure pas dans A0/A1 et sa portée future doit respecter ces contraintes.

L'audit R11 A0 relève une correspondance des cinq fichiers locaux avec les intents T7 de `qual-cal10k` et du Full. Réutiliser `worker_with_lock`, les primitives `reserve`/`settle`/`require_resume`/écriture atomique et la capture `read_cgroup`/`wait_for_unit` comme base d'adaptation. Isoler la résolution du scope, les chemins, les phases et autorités propres à D6. Le Full T7 ne donne pas de mesures cgroup mémoire terminales. Exiger les métriques D6 avant leur disparition et enregistrer l'échec de collecte avec débit conservateur. Ajouter le contrôle explicite `OOMPolicy=stop`, disque, état RUNNING et fichier terminal `.exit`. Les anciens scripts du worktree Student-T7 ne constituent pas une source de reprise.

En A2, vérifier le modèle `claude-opus-5-5` et les options réelles avant de lancer les missions bornées. Flags `--restricted --safe-mode --setting-sources '' --tools Read,Grep,Glob --allowedTools Read,Grep,Glob --strict-mcp-config --mcp-config '{"mcpServers":{}}' --disable-slash-commands --no-session-persistence --session-id <UUID> --model claude-opus-5-5`. Utiliser un UUID neuf pour chaque mission. Capture stdout `--verbose --output-format stream-json` filtrée en init/result NDJSON et stderr distinct avec vrai code retour. Codex applique les patches revus. Aucun appel Claude pendant A0/A1, aucun LLM dans le runtime scientifique.

## Qualification future sous RUNTIME_GO

La qualification utilise uniquement des fixtures synthétiques avec N=239, H=250 et K=20. Profil `qual-smoke` proposé à 200 sur DEV_NULL, CAL, HOLD et ALT_NULL, 40 par famille pour DEV_ALT/ALT et 200 rééchantillonnages de test. Exiger les deux chemins alias et distinct en fixture. Le profil `qual-cal10k` doit exercer les deux priors distincts, six cellules sur les 10 000 mêmes chemins de CAL, une lecture par cellule, 10 partitions de 1 000 idéalement, scellement global et refus de lecture HOLD et ALT. Mesurer débit, CPU, wall, cgroup, RAM, disque et lecture du sceau. Rejouer sur profil réduit de qualification les entrées continues, reprise après CAL, arrêt faute de réserve, perte de métrique, gap de publication et reprise après ALT_NULL. Le préfixe et les exports scientifiques de la même fixture doivent être identiques après reprise. Ces profils techniques produisent des reçus hors campagnes publiques.

Commandes prévues, après implémentation et uniquement avec intents synthétiques signés. Chaque lancement fait l'objet d'une autorité distincte liée au profil et aux SHA. Utiliser `export JEPA_D6_WORKTREE=/home/m53/JEPA-stream-32-D6` avant les commandes suivantes.

```bash
cd "$JEPA_D6_WORKTREE"
export PATH="$JEPA_D6_WORKTREE/.venv/bin:$PATH"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 MPLBACKEND=Agg
tools/ops/run_stream32_d6.sh run --intent logs/stream-32-d6/qualification/qual-smoke/intent.json
tools/ops/run_stream32_d6.sh run --intent logs/stream-32-d6/qualification/qual-cal10k/intent.json
tools/ops/run_stream32_d6.sh check-status --intent logs/stream-32-d6/qualification/qual-cal10k/intent.json
```

Lancer séparément les deux commandes `run`, après clôture signée de la précédente. L'appel détaché prend `XDG_RUNTIME_DIR`, `DBUS_SESSION_BUS_ADDRESS`, PATH explicite et `CODEX_THREAD_ID` de la session courante. Sous `systemd-run --user`, le worker verrouille `/home/m53/JEPA-Drift-experiments/logs/.jepa_execution.lock` sur FD9, avec `9>&-` chez les descendants. La fin du worker via trap EXIT conserve rc, passe en `set +e`, scelle reçu, ledger et `.exit` après drainage, libère FD9 puis demande `codex queue --resume --thread "$THREAD_ID" --message ...` avec métadonnées fixes uniquement. Enregistrer l'échec de notification et `MANUAL_FALLBACK` via check-status. Au plus un cliché dans les 15 s après lancement. Fin du tour sans wait, sleep, write_stdin ni polling côté Codex. Réouverture sur reçu ou mandat.

Repère T7 observé sur CAL10K H=250 K=20, environ 105–109 s muraux par 10 000 chemins/cellule de scan, environ 92–95 couples (chemin, cellule) par seconde. Estimation D6, **non mesurée**, 80–100 couples (chemin, cellule) par CPU-s. DEV est 21 600 couples chemin/cellule scannés. À six cellules, CAL/HOLD/ALT_NULL et ALT portent le total primaire producteur à 249 600, le réduit à 117 600. Avec alias, 135 600 ou 69 600. Avec une relecture complète indépendante, jusqu'à 499 200 ou 235 200, soit environ 5 000–6 240 CPU-s de scan pour le primaire et 2 350–2 940 pour le réduit. Prévision primaire 6 500–8 120 CPU-s après 30 % de marge sur le scan seul. Mesurer à part I/O, bootstrap, publication, consommation cgroup et éventuelles reprises. Les 2 765,66 CPU-s T7 Full sont un repère historique, hors extrapolation comme preuve D6.

Admission primaire seulement si projection mesurée avec facteur 1.30 sur CPU/wall, coût de l'audit et de la reprise compris, reste sous 21 600 CPU-s et dans la fenêtre 2 000 s par invocation. Vérifier la réserve conservatrice de 2 722 CPU-s par invocation avec limite systemd de 2 700 s, marge mémoire mesurée d'au moins 20 % sous 8 GiB et espace de staging ≥2 GiB. Un tenseur interne `128×250×20×8` occupe 5 120 000 octets avant intermédiaires. Mesurer le pic réel et les temporaires. Un fichier de 52 428 800 octets est refusé. Conserver l'enveloppe signée à la reprise, repartir seulement des lots non scellés. Si l'enveloppe primaire échoue avant données de campagne, soumettre le profil réduit et son propre GO.

## Réception et point hebdomadaire

Jalon interne proposé, remettre l'état écrit deux heures avant le point hebdomadaire et dans tous les cas avant la clôture Git. En absence de résultat, fournir le dernier reçu signé et le blocage. Le temps disponible ne modifie ni l'échantillon ni les preuves. Traiter la validation T7 sur main sous autorité séparée. Sous GIT_CLOSEOUT_GO, appliquer le workflow CLAUDE.md, rejouer les gardes et les hashes, consigner skips, tests par périmètre, dépassements et `PYTEST_ADDOPTS` avec basetemp externe et journaux ailleurs. Sortie scientifique et publication D3 suivent la portée de la spécification. A1 s'arrête au reçu draft.
