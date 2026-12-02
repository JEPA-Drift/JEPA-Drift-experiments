# Reçu A0/A1 · Stream 32-D6

**A1_READY_FOR_REVIEW** · 2026-11-29 UTC
Le calendrier est faisable sur les métadonnées pré-2020. Le dossier est un projet à signer. La réception complète de T7 sur `main` reste `PENDING_POST_FAST_FORWARD` et relève d'une décision distincte avant A2. La qualification des ressources et l'admissibilité numérique des rendements D3 restent à établir sous les autorisations correspondantes.

## 1. Réception des entrées et état Git

| Pièce ou réf. | Constat |
| --- | --- |
| Worktree D6 | `/home/m53/JEPA-stream-32-D6`, branche `stream-32-d6`, créée depuis `519eaf5f3e229e0ca02e951955e58c804571f10d`. Checkout initial propre. |
| `main` local | `8efc896741377335924dd5d260cd5bb5cc38821c`, parent direct de la base. Modifications indépendantes dans `CLAUDE.md` et `tools/reindex_graphify_jcodemunch.sh`. Les sources du mandat sont non suivies dans ce checkout. Aucun fast-forward, stash, reset ou changement sur `main` par A0/A1. |
| `origin/main` local et distant | `519eaf5f3e229e0ca02e951955e58c804571f10d` dans la référence de suivi et dans `git ls-remote origin refs/heads/main`. |
| Autres worktrees | `JEPA-full-2000` à `1af08624`, `JEPA-stream-23` à `3d0bd207`, `JEPA-stream-32-Student-T7` à `075d62f7`, `JEPA-stream-32-T7-P1-P4` à `519eaf5f`. Consultations ciblées en lecture seule. |
| Verrou et processus | `logs/.jepa_execution.lock` existe sur le checkout principal. Aucun détenteur observé via `lslocks`, aucune unité active `jepa*` ni processus PCA/R11/`make check` correspondant au constat. Le bus systemd utilisateur était présent. |
| Sources du mandat | Lues sous `prompts/` dans le checkout principal. Les mêmes octets ont ensuite été observés sous `prompts/wrapups/`. Empreintes ci-dessous. Le kit auxiliaire et `05_GO_TEMPLATES.md` ne figurent pas dans les emplacements inspectés. Le projet de GO suit §S6 et le précédent de GO T7 pour ses champs. |
| Mémoire canonique | `AGENTS.md` pointe relativement vers `CLAUDE.md`. SHA-256 du texte cible du lien `6ebdb617a8104a7756d0cf36578ab01103dc9f07e4dc6feb751296b9c402faf7`. La mémoire suivie du commit et les consignes actives du chercheur ont servi de référence. |

| Source du mandat | SHA-256 réel |
| --- | --- |
| `prompts/wrapups/00_CONTRAT_D6.md` dans le checkout principal | `82bcf214cdc7e353e909ebf7443bd3d059d4a2988235e1c08478ce1622b593bf` |
| `prompts/wrapups/CODEX-stream-32-d6-PROMPT_01-A0-A1.md` dans le checkout principal | `ce87e792c46704a46fe14859e3045ca2dfa0c094f6066fd854e3825913c3da88` |

`.venv` et `external` sont des liens absolus vérifiés vers les ressources partagées du projet. `data/raw` est un répertoire réel. Son seul lien créé est `data/raw/d3_yf`, vers le cache D3 partagé. Les chemins bruts, logs et les deux préfixes EUROFIDAI sont ignorés. Les hooks installés pointent vers les hooks canoniques, dont les octets concordent avec la base D6. Lecture statique des gardes EUROFIDAI et tailles. Le contrôle explicite de plage avant tout push demeure nécessaire, puisque le hook pre-push vérifie les chemins et que la limite D6 est strictement inférieure à 50 Mio. `make prompts-check` rend 34/34 dans D6. Les nouveaux documents sont hors du registre `prompts/streams/`.

Exécution de l'audit avec Python 3.12.9 du worktree, NumPy 2.4.4, SciPy 1.17.1, pandas 3.0.6, PyArrow 26.0.0, PyYAML 6.0.3, statsmodels 0.15.0 et BLAS scipy-openblas 0.3.31.188.0. pytest 9.1.1, pyflakes 4.0.3 et Torch 2.14.1 conda-forge sont visibles dans la venv. Git 2.51.1 et systemd 252. Les contrôles de documentation et de métadonnées ont utilisé la venv avec les réglages déterministes du projet et `MPLBACKEND=Agg`. Aucune installation. La suite complète, dont les gardes Torch, n'a pas été exécutée dans ce lot.

## 2. T7 · preuve acquise et porte séparée

Le [wrapup T7](wrapups/wrapup-32-t7-p1-p4.md), l'[audit scientifique](AUDIT-stream-32-t7-p1-p4-full-20261129.md), le [reçu Full](RECEIPT-stream-32-t7-p1-p4-full-20261129.md), la [SPEC T7](SPEC-stream-32-t7-p1-p4.md), l'[addendum A2](ADDENDUM-RECEIPT-stream-32-t7-p1-p4-tech-A2-20261128.md) et le [reçu 3A](RECEIPT-stream-32-t7-p1-p4-runtime-3A-20261128.md) sont inventoriés. La réception scientifique Full était acquise avec 19/19 contrôles d'intégrité. Le contrôle Git complet de `main` constitue une porte différente.

Dans `JEPA-stream-32-T7-P1-P4/logs/stream-32-t7-p1-p4/a2/`, le reçu `closeout-postbase.receipt` indique exit 128 et `closeout-rebased-check.receipt` exit 1 au reindex. Le retry `closeout-rebased-retry.receipt` atteste ensuite exit 0 sur le worktree rebasé à `519eaf5f`. SHA-256 `392461ce326a6776e4f96fad4d606730307ef494f03aa8b0e5869caf862d92cf`. Il lie le reindex, le contrôle 34/34 et `closeout-rebased-retry.make-check.log` (SHA-256 `59686b4a405b5d11a705e2cadf9d1e59444cf583dd503d7285c7c1250024d400`). Le journal rapporte 37 + 3 059 passés, 72 skips et un temps global de 1 262,48 s. Le reçu ne porte aucun contrôle complet sur `main`.

**Vérification manquante.** Attestation sur le commit effectivement intégré au checkout `main`, avec identité du code testé et `make check` complet sur les données et dépendances locales autorisées, basetemp externe et journal séparé. Le périmètre réduit T7 documentait 66 tests d'anciens lanceurs, cinq tests liés à D4 et le témoin Full2000 en lecture seule comme skips de dépendance. Le contrôle final doit tracer dépendance par dépendance ce qui est devenu exécutable, les skips résiduels acceptés, les quatre gardes Torch, le stress post-2019 et le dépassement de 300 s. La fixture historique Torch charge le tableau D3 complet avant découpe. Elle reste hors lecture A0/A1 et hors fixture réelle pour le replay D6 synthétique proposé. Le Full T7 déjà reçu et le push ne valent pas ce contrôle.

**Option propre soumise à décision séparée.** Sur le checkout D6 dédié à la base exacte, accepter un contrôle d'intégration borné aux empreintes historiques, au registre, aux gardes §18/J1/Article B et aux replays synthétiques Torch/post-2019, avec résultats et exclusions détaillés. Cette option peut qualifier la base D6 pour A2 si le chercheur l'accepte par écrit. Le statut `PENDING_POST_FAST_FORWARD` de la réception complète de `main` resterait ouvert. L'autre option est de recevoir le contrôle complet de `main` lors d'une intervention explicitement autorisée qui préserve les modifications indépendantes. Les travaux complets T7 sur les dépendances locales sont hors périmètre D6.

## 3. Périmètre figé et audit R11 en lecture seule

L'[inventaire A0](INVENTORY-stream-32-d6-A0.sha256) contient **568 chemins réguliers**. Chaque SHA-256 vient des octets du worktree, comparés au blob exact de la base, avec vérification du bit exécutable. Répartition exclusive des entrées mesurées, 43 fichiers des publications, 99 de PCA /2 publié, 139 de configs/docs/sources/tests PCA et Stream 32, 26 de J1/Article B et scellés historiques, 24 de contrats/métadonnées et 237 autres entrées retenues de l'inventaire T7 précédent. `sha256sum --strict --quiet -c` réussit depuis D6. Les 117 chemins supprimés par `879daa479d3d744b7e5b2e0a8a9695dde2bfcee3` restent absents à la base. La protection comprend les configurations, plans, audits, GO et sources encore présents, les gardes §18 ainsi que la référence Article B locale.

| Publication protégée | Fichiers / CSV recoupés | SHA-256 du manifeste |
| --- | ---: | --- |
| `full-gaussian` | 8 / 5 | `16f5fdcfca5c08a97d8a6ff01a0cdf807b614b0d2321bf17b0abb0d9d86e0cbf` |
| `pilot-gaussian` | 8 / 5 | `325b3f406296fdededd429d3515953a52b18158d9024a923c00049ef2c2648b8` |
| `t7-full` | 8 / 5 | `30afa8dcd5c688fbcead107fc0efe44443892a1bf8aaee9e5137ff3a7345c172` |
| `t7-pilot` | 8 / 5 | `9269b97739f145ee38c2dbfc2b1e5c3a88cae5378ac4d648075fc58b2c310dea` |
| `t7-p1-p4-full` | 11 / 8 | `22919e2be3d157b09f749dc56e20e10a797468d2ad94d9b6c125fecbfc907ee8` |

J1, `results/e2/e2_cells.csv` contient 47 CRLF pour 47 LF, attribut Git `-text`, SHA-256 `e315e537ead0f656e4bcd3897e6ff04075f3780a8fbe642e258864739b570823`. Référence Article B au commit `a05f0d9c654b6692e626080c298acebc0f0a0b5c`. Les 16 définitions portées concordent textuellement et l'AST de `strict_cusum` concorde entre R01 et R15. SHA-256 des sources, dans l'ordre R01, R15, R09 et `common/fair_harness.py` `8a0745390ca482affbaa34166610646770023005bf32f0aff66f93b688c3ed72`, `beb39f69082b64ea6c4089212cd9e6621718cc9e503637f91e2502cbdc8144d0`, `ae912b64ae0d20e25a931abbbecb130748a21cbcc7094a348e5bac4f36183301`, `53f67da992bef524da3bf4ce1483fb27b744bc4d72c94fec00c3399376eaa02a`. Le `docs/DEVIATIONS.md` d'Article B a pour SHA-256 `a90aae60439544ad9d566e4caf02ebd0e1c76d766a1b2797ceadd83794b8f881`.

| Fichier R11 sous `JEPA-stream-32-T7-P1-P4/logs/stream-32-t7-p1-p4/` | SHA-256 observé et recoupé avec les deux intents qualifiés |
| --- | --- |
| `run-t7-p1-p4.sh` | `e2124cd70647940d046f01627dfc214220ae53d9fd4717af87d09a33fdb64800` |
| `t7-p1-p4-worker.sh` | `70d9e6fd0ed8f1b3a58362b0d8717a92f160e39ecff0c39b587316196c22fb7d` |
| `t7-p1-p4-supervisor.py` | `b9316cbd859e67f8cfd04f222bff6b52a71e7288714877d7fe56aced3bf9fed0` |
| `t7-p1-p4-wall-guard.py` | `2e1ea82ff0d6a386098c296c74d2a9b61c94f406ba60d39eeb3a54ce6682ca53` |
| `check-t7-p1-p4-status.sh` | `b66acc43bdcbe3e7cc37ff3bead7cafc7fee8498a936f19050d85951ef0cb21f` |

L'audit statique identifie FD9, lancement systemd, contrôle d'affinité, accounting, admission, réserve, inventaire, drainage et notification de fallback. Le reçu 3A distingue les mesures CAL10K des essais d'interruption et de perte CPU. Le Full T7 conserve deux mesures mémoire terminales non disponibles. La reprise D6 proposée adapte l'identité de design, les phases et les chemins, exige le scellement des métriques manquantes avant suppression du cgroup et complète `OOMPolicy=stop`, espace disque et `.exit`. Les anciens scripts restaurés Student-T7 sont exclus de cette source.

## 4. D3 · preuve de calendrier sur métadonnées

Provenance `jepadrift.data_loader.sp500`, Wikipedia au 2026-10-16 (SHA-256 `494a809d434e28f55624ee1d67b13e9f235e603d069cb8a71838f451443ed8fa`), Yahoo Finance via yfinance 1.7.0 et référence CD-DFM en lecture seule à `37a1dfb39974884df822aa2994854bbf1270e381`. Le panel n'est pas une composition de l'indice à chaque date. Il cumule biais de survivants et sélection des historiques longs. L'ordre des colonnes, celui du panneau parent après sélection, est conservé. Les 239 identités sont uniques et le jeu d'identités concorde avec `selection.json`, dont la liste sert à tracer la sélection et non à réordonner le tableau.

Le mandat établit le périmètre de recherche locale après les GO pertinents, avec export D3 limité aux dates des blocs et agrégats autorisés. Le dépôt trace la provenance et le contrat fixe le périmètre, sans attestation indépendante des droits tiers de redistribution. Avant un export externe, vérifier les conditions applicables au titulaire et à la distribution envisagée. Cette réserve n'affecte pas la revue technique sur fixtures. [Conditions par pays et accès aux termes Yahoo](https://help.yahoo.com/kb/yahoo-finance-plus/yahoo-terms-service-information-sln7179.html)

| Métadonnée contrôlée | SHA-256 / constat |
| --- | --- |
| `data/derived/MANIFEST.json` | `7bf9f22d6e091281b9a1020c575f020437ce849073bf568baab9d23676a4c543` |
| `assets.json`, octets | `15fd5f1210876ee1952b10b15bf7eae965bea48da2a03811765207969b9bfee5`, égal au manifeste |
| Liste des actifs dans leur ordre canonique, JSON ASCII compact | `13bc71b904f763e9397bab660d9890777bd78eadb23ce6e0dcdce1b18d0ca123` |
| `selection.json` | `e7cea56e8ed022ee62bd167b04b6d117ef7e8256e170ec7627d6f02dd776e17a` |
| `splits.yaml` | `3f3a65babba2f2cdf11172ab1d9b0665f8559bab05dbb652ae7dd364240d4bd8`, égal au manifeste |
| En-têtes NPY v1.0 | Offset données 128 octets pour les deux. Calendrier `<M8[D]`, shape `(6738,)`. Retours `<f8`, shape `(6738,239)`, ordre Fortran. |
| Dates précalculées jusqu'au dernier jour de calib | Dates de la tranche `[0,5031)` strictement croissantes et sans NaT. Le dernier jour lu est le 2019-12-31. SHA-256 ISO par lignes `23063886dfa4084895642e9ef893bc53ccec8ddd2c9b53719b7950ee5a12e9f6`. |

Empreintes de provenance **déclarées** par le manifeste source, pour les fichiers entiers `ret_wide.npy` `a266fbab1d62c2562b7ff59a6bac33b0c9fa909efbae2a17205a0f45ce6a8f9a` et `dates.npy` `c0ebc462baaf80ac545e7790f488e72f1ee013e1ac97846f3b96764e45ac4bd0`. Elles ne sont pas les hashes de l'entrée autorisée à geler. A0 a vérifié les en-têtes et lu les seuls octets du calendrier avant 2020. Finitude, variance, matrices, projections et SHA des valeurs restent futurs.

Bornes en lignes source zéro-based `[a,b)`, dates affichées inclusives. SHA de chaque suite de dates calculé sur les dates `YYYY-MM-DD` en ASCII, une date par ligne LF avec LF final. Les starts sont `L-H+1`. Les deux blocs d'estimation utilisent toutes leurs lignes.

| Rôle | Lignes | Dates | Séances | Starts H=250 | SHA-256 des dates |
| --- | --- | --- | ---: | ---: | --- |
| REF | `[1256,1756)` | 2005-01-03 – 2006-12-26 | 500 | — | `c3beec24d86fc2492db23339af78814ea9ee0a7450a1199dca88260cb2c6d980` |
| FIT | `[1821,2571)` | 2007-04-03 – 2010-03-24 | 750 | — | `0ec2ee0a6918e32c5915edc5ea37a24b1e333fe5047ea45eea42a27283271601` |
| DEV_NULL | `[2636,2936)` | 2010-06-28 – 2011-09-01 | 300 | 51 | `687d7d385c8756d4550d29c8edcdf4266a84fe0b38e2f447a9625238263c2ac9` |
| DEV_ALT | `[3001,3301)` | 2011-12-06 – 2013-02-15 | 300 | 51 | `19c886aa0b344816b1c4b5c9183bf88b9777c209b0acaf290bd1e87929304a99` |
| CAL | `[3366,3766)` | 2013-05-22 – 2014-12-19 | 400 | 151 | `931a49d8be53b77045093d28d8774c53c79ef5d3ddd0714ef5477fd7bf99e630` |
| HOLD | `[4090,4490)` | 2016-04-07 – 2017-11-03 | 400 | 151 | `830137316aa928f8e1e34bbe33a2e75d881edcdcb825755129be8c94e79e1392` |
| ALT_BUNDLE | `[4555,4955)` | 2018-02-09 – 2019-09-12 | 400 | 151 | `68f8f4e02a61d7cfd330eaab03c4d7b56904fd8efd26e5d5dca06e300bd98a16` |

PRETRAIN utilisable `[1256,4025)` (2 769 séances). CALIB utilisable `[4090,5031)` (941 séances). L'embargo de split est `[4025,4090)` (65 séances), déjà exclu. Tampons de 65 séances `[1756,1821)`, `[2571,2636)`, `[2936,3001)`, `[3301,3366)` et `[4490,4555)`. Surplus inutilisés de 259 et 76 séances. Aucun recouvrement, 3 050 dates distinctes pour 3 050 lignes affectées. SHA-256 du calendrier de design `99117b3ff427865ed21abba659db35141c5d9cb3db1588f6c208d60297400581`, sur le tableau JSON ASCII compact des lignes ordonnées `[rôle,segment,a,b,date_première,date_dernière,n,n_starts_ou_null,dates_sha256]`, sans LF terminal.

Le lecteur canonique charge D3 en entier. Le chemin PCA /2 hache l'ensemble du fichier avant un slice et exclut spécifiquement le 2005-01-03. La proposition D6 préserve la borne canonique de PRETRAIN et scelle les tranches autorisées par lecture exacte colonne par colonne après la clause écrite de §6. Elle n'utilise ni remplacement, ni reconstitution, ni imputation. Les garde-fous de finitude, rang, SPD et gap restent à appliquer pendant les phases autorisées.

## 5. Décisions, tests et coût

Le [plan](plans/plan-32-d6.md), la [spécification](SPEC-stream-32-d6.md) et le [YAML draft](../configs/pca_info_online_d6_draft.yaml) fixent REF et FIT disjoints, l'origine nulle, les quatre familles, COMMON/DEV, l'appariement avec les 2 000 premières répliques ALT_NULL du primaire, les deux nuls de transport, les tailles fixes, l'interaction F2 et les limites conditionnelles. Les choix de l'agent soumis à signature portent notamment sur les deux paires secondaires PREFIX−FULL_K, les quarts de départ, les témoins sur 32 chemins, le départ canonique REF, la précision des identités numériques et les tailles de sous-lot. R1–R7 couvre lecteur, fit et proxy, prévisibilité, DEV/CAL, parties appariées, inférence, autorité/audit et lanceur. Les tests futurs et commandes de qualification sont rattachés à ces décisions dans le plan.

La racine prospective 323601 n'apparaît pas dans les sources/configs suivies de la base explorée. Les entropies à huit mots sont toutes distinctes et les deux variantes se séparent structurellement. Inventaire sans appel de PRNG, 111 200 clés primaires et 71 200 réduites. Ces hashes caractérisent des domaines prospectifs. Les fits, multiplicateur DEV, seuils, mesures, `design_id` et `realization_id` demeurent à produire sous autorité.

Budget **non mesuré pour D6**. Repère T7 Full 2 765,66 CPU-s. Hypothèse de 80–100 couples (chemin, cellule) par CPU-s, soit jusqu'à 499 200 scans en incluant l'auditeur primaire, environ 5 000–6 240 CPU-s de scan et 6 500–8 120 CPU-s après marge de 30 % sur le scan seul. Le total avec I/O, bootstrap, audits, cgroup et reprises reste à mesurer. Proposition 21 600 CPU-s cumulées, une affinité CPU singleton, 8 GiB, 2 700 s systemd et 2 000 s application. Le réduit a son domaine propre et reste une option écrite avant toute observation, conditionnée à une incompatibilité de ressources mesurée. Aucun pilote scientifique. Rapport d'état prévu deux heures avant le point hebdomadaire et avant clôture Git.

Blocages de stades futurs, décision T7 séparée, signature A2, qualification et autorisation de données, puis gel et GO D6. Une violation de calendrier/provenance, de la borne 2019, de la finitude, de SPD/gaps, de filiation ou de budget est bloquante au stade concerné. Les écarts de standardisation, le biais de survivants, la portée conditionnelle des IC, l'absence de transport d'échangeabilité, l'inconclusif nul et un HEAD non aligné sont des limites à publier ou des déclassements de lecture prévus. Ils ne déclenchent pas un réglage de rattrapage.

Vérifications A0/A1, registre 34/34, empreintes de l'inventaire, cohérence des dates et des clés, comparaison des SHA historiques, audit statique des API et de R11. Aucun code de production ou de test modifié. Aucun calcul scientifique D3, tirage, lancement Claude, accès EUROFIDAI, staging Git, commit ou push.

## 6. Projet de TECHNICAL_GO à signer

Projet sans effet. La décision écrite accepte les choix marqués proposés et lie le périmètre A2 aux octets ci-dessous. Elle prend effet après réception T7 distincte ou acceptation écrite de la qualification propre de base. Les fichiers sources et les drafts demeurent vérifiables avant entrée en A2. Les champs de décision et de signature sont réservés au chercheur.

```yaml
stage: TECHNICAL_GO
decision: null
state: DRAFT_UNSIGNED
stream: 32-d6
base_git: 519eaf5f3e229e0ca02e951955e58c804571f10d
branch: stream-32-d6
worktree: /home/m53/JEPA-stream-32-D6
scope_if_signed: A2_R1_TO_R7_CODE_SYNTHETIC_FIXTURES_STATIC_HISTORICAL_REPLAY
review_inputs_sha256:
  contract_00: 82bcf214cdc7e353e909ebf7443bd3d059d4a2988235e1c08478ce1622b593bf
  mandate_01: ce87e792c46704a46fe14859e3045ca2dfa0c094f6066fd854e3825913c3da88
  prompts/plans/plan-32-d6.md: 996cb9bbb5e3dbabbc1f282729e65153732efb860246f30ae3059b69866ddebe
  prompts/SPEC-stream-32-d6.md: 73f6050907811943d15aaf11717ddfa993d8ff98a47d4bc880b3bda10329f429
  configs/pca_info_online_d6_draft.yaml: 425fbd19a8e9893dd97737acbf29f17bb662206116214343afc583dbccaea101
  prompts/INVENTORY-stream-32-d6-A0.sha256: 4a4e55d1f29c3083d67f08acb53f5a34511209bfc207e1b18557374c039a91b7
  calendar: 99117b3ff427865ed21abba659db35141c5d9cb3db1588f6c208d60297400581
  seed_plan_primary: 725a6364032743e1461b0d36801301d9002c04aca4427b404ec358da6e36e011
  seed_plan_reduced: 2c99f2dc30f1da34e2e8fda6c8ca27da068e5315d8e0a0d55000cbfd8979172e
t7_reception_decision_reference: null
pre_runtime_data_freeze:
  researcher_decision: null
  proposed_scope: HASH_ONLY_SEVEN_PRE2020_D3_239_BLOCKS_AFTER_READER_FIXTURE
campaign_profile_proposed: D6_PRIMARY_DESCRIPTIVE
runtime_go: null
d6_run_go: null
resume_go: null
reception_go: null
git_closeout_go: null
researcher_signature: null
signed_at_utc: null
```

Si la clause de scellement est acceptée expressément, elle s'applique uniquement après TECHNICAL_GO et qualification sur fixture du lecteur borné. Elle autorise le calcul des SHA des octets pré-2020 des sept tranches, à conserver localement. Les essais A2 restent synthétiques. `RUNTIME_GO` reste requis pour lancer la qualification détachée et `D6_RUN_GO` pour tout fit, score, tirage ou résultat D6 sur données réelles.

Décision séparée à référencer dans `t7_reception_decision_reference`, choix du contrôle complet T7 sur `main` ou de la qualification bornée de la base D6 décrite en §2. Les preuves et signatures de cette décision se conservent séparément du TECHNICAL_GO. Fin du lot A0/A1 à ce reçu.
