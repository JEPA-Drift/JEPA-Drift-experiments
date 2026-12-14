# AUDIT_PRE.md — W_A, mission 04 (revue avant exécution)

**Statut :** `EXPLORATORY_NOT_CONFIRMATORY` · **Relecteur :** W_A (Claude Code, claude-opus-5-5) · **Rien n'a été exécuté.** J'ai seulement lu le code. Aucun calcul n'a été lancé.

## Périmètre lu
- Fichiers lus : 05_SPEC, les deux PROTOCOL locaux, EXECUTION_NOTE, 04, `review/evidence/{protocol,seed_registry}.json`.
- Producteurs lus en lecture seule : `experiments/jepa_g1_transfer_detect{,_metrics,_scan,_work}.py`, le test, le script de lancement, et les helpers parents (`encode`, `whitener`, `cp_bounds`, `tango_interval`).
- Les sources hashées dans `protocol.json` sont les fichiers que j'ai revus. Le checker ne recalcule pas ces hashes, car il ne lit que `sys.argv[1]`.

## Le checker (ci-dessus, 159 lignes, stdlib seule)
- **Fichier écrit :** il n'écrit que `<argv[1]>/audit_result.json`, même s'il y a des findings.
- **Phases absentes :** elles reçoivent `NOT_EVALUATED_ABSENT`, `PARTIAL_*` ou `NOT_STARTED_RESOURCE`, jamais un PASS.
- **Écarts distingués** par classe : `SPEC_DEVIATION`, `REPRODUCTION_DIFFERENCE`, `INTERNAL_INCONSISTENCY`, `PROVENANCE`, `CLAIM`, `RESOURCE`, `MISSING_EVIDENCE`.
- **Statuts :** chaque statut de phase nomme le relecteur et ses limites.
- **Exécutant :** il enregistre l'exécutant (uid, pid, cgroup, fd 9, variables `JX_*` et threads).
- **Lancement :** il peut être déposé à `tools/ops/audit_jepa_g1_transfer_detect.py`, le chemin que le superviseur attend avec `design/auditor.sha256`. Il peut aussi être lancé seul avec `python -B -I <script> <design>`.

**Ce qu'il recalcule à partir des preuves :**
- **Intégrité :** identifiant du design (sha du JSON canonique) et registre des aléas.
- **Plan d'aléas :** reconstruit depuis la spec. Il cherche aussi les collisions SeedSequence, y compris l'équivalence par zéros de fin, et vérifie que les racines N sont disjointes des racines locales.
- **Masques T1 :** octets du `mask_sha`, 40 masques uniques, loi circulaire 8×95 vérifiée par sa structure.
- **Lecteurs T1 :** `reader_sha` recalculé depuis les pentes enregistrées, interpolation de Hamming reconstruite, et écart PLUGIN contre OLS sur les masques connus.
- **Agrégats T1 :** chaîne by_mask → by_fit → by_panel → summary, poids égaux par masque, baseline commune à tous les lecteurs.
- **Croisement T1-R/T1-N :** banque originale inchangée, nouveaux masques et cohortes disjoints.
- **Seuils T2 :** les 14 seuils recalculés depuis les maxima CAL (rang, `nextafter`, dépassements, `maxima_sha`), plus les sceaux CAL/HOLD/ALT.
- **HOLD et ALT T2 :** chemins bruts communs aux 7 bras, recomptage des hits, CP95 exact par inversion binomiale, diagnostic nul [0,04 ; 0,06], b10/b01, RMST_H et détection, I_Z ≤ I_X.
- **Décisions T2 :** présence des contrastes primaires, règle « six équivalences », absence de colonnes de significativité.
- **Autotests avec traces :** deux noyaux de scan indépendants (sommes cumulées à rebours, différences de préfixes) sur H=1, 13 et 250. Plus le seuil de rang pour n=1000 et 4000, un hit au jour H, le cas sans hit dû au `nextafter`, et les formes fermées de Clopper–Pearson.

## Constats (relecture du code)

| Sév. | Constat |
|---|---|
| IMPORTANT | Aucun manifeste par étape (`MANIFEST.sha256`) n'est écrit dans le design. Les sceaux ne couvrent que la calibration et les bindings de fit. Cela ne répond pas à §5 « manifeste de chaque étape ». |
| IMPORTANT | Les tests du producteur ne gardent que `exit_code`, sans trace. De plus, `scan` et `scalar_scan` sont dans le même module, du même auteur. |
| IMPORTANT | Les blocs HOLD/ALT n'enregistrent pas le seuil appliqué, et les trajectoires ne sont pas stockées. On peut recompter les premiers hits, mais pas les recalculer. |
| IMPORTANT | La règle TOST n'exclut que les diagnostics nuls `FAILED`. Il faut trancher si un `INCONCLUSIVE` compte comme « problème de nul documenté ». |
| IMPORTANT | La correspondance entre indice de famille et nom dépend de `history.FAMILIES`, qui n'est pas monté ici. Le checker vérifie seulement que les quatre noms attendus sont présents. |
| INFO | Le noyau T2 est `NUMPY_PREFIX_GRAM` (le type de v1), pas la différence directe de v2. C'est permis s'il a été profilé. Des écarts de premiers hits près du seuil restent possibles ; dans ce cas la spec impose `D3_REPRODUCTION_FAILED`. |
| MINOR | Les JSON de sortie n'ont pas de `scientific_status`/`review_status`. |
| MINOR | Une phrase du rapport T1 est inexacte : « Les deux panneaux partagent les mêmes poids parent ». |
| MINOR | Les slides contiennent des chiffres parent codés en dur (0,3148 ; 63 refus…) sans provenance dans le design. |
| MINOR | Lancer CAL avec `--panel` ne scelle jamais le seuil. Il faut une passe finale sans `--panel`. |

Points conformes à la lecture :
- PLUGIN suit la formule de la spec, avec intercept FIT ; l'ORACLE n'est qu'un témoin évaluateur.
- MASK_PERM utilise une permutation par jour (4000 lignes par groupe, rôles 4/5).
- L'ordre d'agrégation, le seuil r = ⌊α(n+1)⌋−1 et le `nextafter` sont conformes.
- CP95 et le diagnostic nul sont conformes.
- Le blanchiment est symétrique et vient de TRAIN ; Sigma vraie ne sert qu'au générateur et au KL.
- T1-N ne s'ouvre qu'après la reproduction de T1-R ; T2-N exige une décision d'admission.

## Non évalué par le checker
- Régénération des aléas : FIT/TEST, pseudo-groupes, directions.
- Hashes des sources, des parents et du pack.
- Comparaison directe avec `local_transfer/results` et `results_v2`.
- Reçus cgroup et budgets CPU, permission C, verrou FD9 (seulement enregistré).
- Intervalle de Tango et erreur OLS sur masque inédit (lus dans les artefacts).
- Préflight KL et risque parent.
- Contenu des rapports et figures.

`AUDIT_POST.md` sera écrit à partir du `audit_result.json` produit par JX. Même si tous les contrôles passent, la reproduction à mêmes graines reste un contrôle technique, et les résultats restent `EXPLORATORY_NOT_CONFIRMATORY`.
