# Plan — Synthèse chronologique des résultats de la branche `main`

> Enregistrement tardif. Ce plan a été approuvé puis exécuté le 2026-12-30 avant d'être copié ici lors de la demande de commit, contrairement à la règle qui impose l'enregistrement sous `prompts/plans/` avant exécution. L'écart est consigné dans [wrapup-synthesis-main-results.md](../wrapups/wrapup-synthesis-main-results.md). Seuls le chemin absolu de la machine et les préfixes réservés aux données EUROFIDAI ont été retirés de la copie.

Date : 2026-12-30. Dépôt GitHub `JEPA-Drift/JEPA-Drift-experiments`, branche `main`.
Nature de la tâche : investigation en lecture seule puis rédaction d'un unique document Markdown. Aucun code, test ou configuration n'est modifié.

## Décision GO intégrée

| Décision | Choix retenu |
| --- | --- |
| Emplacement du livrable | `docs/SYNTHESIS_MAIN_RESULTS.md` (nouveau fichier) |
| Langue | Français ; chemins, identifiants, libellés de statut et sujets de commits conservés tels quels |
| Étape 5 absente de `main` | Annexe « hors `main` », séparée du tableau `main` |
| Commit et push | Non demandés lors de la rédaction ; demandés ensuite explicitement par le chercheur |

## 1. État de l'environnement

- Branche `main` locale = `origin/main` = `49ef98eff7201d418b484ef4ba1d16073174495a` (vérifié par `git ls-remote origin main`).
- 129 commits, du 2026-10-16 (`32a55c8d`) au 2026-12-09 (`49ef98ef`).
- `configs/FROZEN.json` n'existe pas sur `main` : aucune expérience ne lit des lignes postérieures au 2020-01-01.
- Arbre de travail : quatre fichiers modifiés étrangers à la tâche (`.gitignore`, `CLAUDE.md`, `tests/test_claude_surveillance.py`, `tools/ops/monitor_claude_sessions.py`), laissés intacts.
- `logs/` est gitignoré (`.gitignore`, ligne 10) : la publication du stream 32-native n'existe que sur la machine locale.
- Graphify et jCodeMunch n'ont pas été utilisés (règle d'invocation explicite seule).

## 2. Constat principal à valider

1. **Étape 3 (injection sur données réelles, EUROFIDAI en particulier).** Sur `main`, toutes les campagnes d'injection sur données réelles utilisent le S&P 500 `d3_239` (D3) et, pour E1 et E10, les 97 actions US `d2_us97` (D2). EUROFIDAI (D4) y est construit (498 actifs, 6 541 jours, 2001-01-02 à 2026-06-30) et sert à l'ajustement IPCA (K = 2), mais aucune détection ni injection de drift n'y est exécutée. Les GO des streams 32 imposent « zéro EUROFIDAI ».
2. **Étape 5 (données 100 % réelles, autres jeux).** Aucun résultat de ce type n'est sur `main`. Il n'existe que sur des branches locales non fusionnées de décembre 2026, au statut exploratoire (`EXPLORATORY_NOT_CONFIRMATORY`).

## 3. Correspondance jalons et commits (contenu à reporter dans le document)

Règle : pour chaque résultat, le commit de publication sur `main`, suivi entre parenthèses du commit de contenu en cas de fusion et du dernier commit technique ayant retouché les fichiers.

| # | Date | Étape demandée | Jeu de données et nature | Résultat principal et statut | Fichiers de résultats | Rapports | Commit |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-10-16 | Étapes 1 et 2, premiers résultats | D5 synthétique : gaussien i.i.d. (G1, G2), GARCH(1,1)-t7 (S1, S2) ; drift injecté | E2, jalon J1 : 46/46 cellules passent, `J1: PASS` | `results/e2/e2_cells.csv`, `results/sec3/sec3_analytic.csv` | `results/e2/J1_report.md`, `docs/MAPPING.md`, `paper/sec3_theory.tex` | `320dea7f` (dépôt du CSV : `67437b31`) |
| 2 | 2026-10-17 | Identité Article B | D1 ETF-4, D2 US-97 réels ; injections R01, R08, R15 d'Article B | R01/R08 et R15 reproduits, verdict `PASS` | `results/identity/articleB_R01_R08.csv`, `articleB_R15.csv` | `prompts/wrapups/wrapup-04.md` | `d5aa3646` |
| 3 | 2026-10-17 | Construction EUROFIDAI | D4 réel, sans injection | Panneau D4 construit : 498 actifs, 6 541 jours ; aucune détection | `docs/manifests/d4_manifest.json` | `prompts/wrapups/wrapup-10.md` | `653ec8b6` (construction : `21bca0fa`) |
| 4 | 2026-10-18 | Audit informationnel | D2, D3 réels 2005-2019, placebos par rotation de phase | Symétrie centrale rejetée sur les canaux principaux ; SR² du marché lié à la sélection ; gains prédits dominés par le bruit | `results/audit/*.csv` (9 fichiers) | `prompts/wrapups/wrapup-11.md` | `49748153` (`9a36c2f8`) |
| 5 | 2026-10-23 | E10 robustesse | D5 et D6 (D2, D3) ; chocs asymétriques injectés | FPR du stream de signes 0,3915 sous null invalide à w = 0,50 ; la variante anytime-valid reste à 0,101 | `results/e10/e10_cells.csv`, `e10_gains.csv` | `prompts/wrapups/wrapup-27.md` | `c2848234` (`57c3a347`) |
| 6 | 2026-10-29 | Étape 3, premier résultat | D6 : D2 et D3 symétrisés ; F1, F2, F3 injectés | E1 : J2(i) à J2(iv) `PASS` ; G_ADD,H = 2,082 pour P1-C vers P2-C sous F3 sur D3 ; F2 non détecté par les pipelines non oracle | `results/e1/e1_cells.csv`, `e1_slopes.csv`, `e1_null.csv`, `e1_j2_summary.txt` | `prompts/wrapups/wrapup-12.md` | `77991ac1` (`ecf4ab3d`) |
| 7 | 2026-10-29 | Calibration H0 | D5 (iid, garch) ; pas de drift | E3 : porte de dépassement D8 `FAIL` (+5,28 % sur `first_order_d1_l3`) ; ARL0 des e-détecteurs `PASS` | `results/e3/e3_overshoot.csv`, `e3_arl0.csv`, `e3_cells.csv` | `prompts/wrapups/wrapup-13.md` | `4811bda0` (`1dcc3928`) |
| 8 | 2026-10-29 | Représentations | D3 réel ; IPCA aussi sur D4 | CA-T-JEPA : noyau et pré-entraînement `d3_239`, aucun résultat de détection ; IPCA : P4-C `PASS`, P4-D `FAIL` en null sur `d3_239` | `results/jepa_pretrain/checkpoints/`, `results/ipca/k_selection.csv`, `char_audit.csv` | `prompts/wrapups/wrapup-14.md`, `wrapup-17.md` | `779e3fb2` (`30fc19b3`), `b95f0770` (`6ed8f8a1`) |
| 9 | 2026-11-01 | Benchmark PCA drift | D5 synthétique gaussien et t7, N = 239 ; partie réelle non exécutée (`BLOCKED_PRE_J4`) | Full 2000 : 716 000 essais, FPR250 de 0,0485 à 0,06 pour RMST_prefix sous décalage de moyenne gaussien | `results/pca_drift_benchmark/full_2000_20261101/` | `docs/sections/pca_drift_benchmark.md`, `pca_drift_tables.md`, `prompts/wrapups/wrapup-30.md`, `wrapup-31.md` | `87a15adb` (figures : `69d56241`) |
| 10 | 2026-11-14 | E4 à information fixée | D5 synthétique gaussien et t7, N de 8 à 500, H = 2000 | Aucune méthode ne passe la qualification prescrite (`WILSON_DETECTION_BELOW_QUALIFICATION`) ; 14/84 drapeaux `FPR_ABOVE_NOMINAL` | `results/e4_alignment/full_20261113/` | `docs/audits/stream_19_e4_full_20261114.md`, `prompts/wrapups/wrapup-19-e4-production-20261114.md` | `461f2b13` |
| 11 | 2026-11-14 | E6 phase 1 | D6 `d3_239` en échantillon ; F4 injecté | P1-D et P3-D sous F4 : descriptif, sans IC | `results/e6/e6_cells_phase1.csv`, `figures/e6/` | `prompts/wrapups/wrapup-23-phase1-20261113.md` | `e33ac1d0` |
| 12 | 2026-11-22 | Étape 1, dernier résultat | D5 gaussien, N = 239 ; F0, F1, F2, HEAD injectés | PCA-INFO-ONLINE Full Gaussian : H1 à H3 `CONFIRMED_AT_ATTAINED_COMPARABLE_FPR` ; F2, INFO 86,570 jours contre PREFIX 91,249 (gain >= 4,1163 jours) et FULL_K 87,579 (gain >= 0,5250 jour) ; FPR 5,845 % (INFO, `NULL_INCONCLUSIVE`), 5,675 %, 5,375 % | `results/pca_info_online/full-gaussian/` | `prompts/AUDIT-stream-32-full-gaussian-20261122.md`, `prompts/wrapups/wrapup-32.md` | `eb89198d` |
| 13 | 2026-11-25 | Étape 2, résultat intermédiaire | D5 Student-t7, N = 32 et 239 | T7 Full : 240 contrastes `DESCRIPTIVE_NOMINAL`, zéro `NULL_FAILED` | `results/pca_info_online/t7-full/` | `prompts/AUDIT-stream-32-t7-full-20261124.md`, `prompts/wrapups/wrapup-32-t7.md` | `075d62f7` |
| 14 | 2026-11-29 | Étape 2, dernier résultat | D5 Student-t7, N = 239 ; priors alloués S2 | T7 P1+P4 Full : sous F2 à prior DEV, INFO 79,7065 jours contre FULL_K 75,6690 (+4,0375 jours) ; équivalence de FPR non établie ; `DESCRIPTIVE_NOMINAL` | `results/pca_info_online/t7-p1-p4-full/` | `prompts/AUDIT-stream-32-t7-p1-p4-full-20261129.md`, `prompts/wrapups/wrapup-32-t7-p1-p4.md` | `519eaf5f` (correctifs de tests : `059a571d`) |
| 15 | 2026-12-02 | Étape 3, dernier résultat | D6 : D3 `d3_239` symétrisé, 239 actifs, blocs 2005 à 2019 ; translations F0, F1, F2, HEAD injectées | Campagne D6 réduite : FPR HOLD 9,150 % (INFO), 31,300 % (PREFIX), 89,900 % (FULL_K) ; `NULL_FAILED_NO_GAIN_CLAIM` | `results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/` | `prompts/AUDIT-stream-32-d6-20261202.md`, `POINT-HEBDO-D6-20261202.md`, `docs/sections/pca_info_online_d6.md` | `bc109c2a` |
| 16 | 2026-12-06 | Étape 4 | D3 `d3_239` réel, sans symétrisation ni injection, avant 2020 | Stream 32-native VI2 : zéro rupture dans les catalogues Qu–Perron T15 et T10 ; alarmes INFO/PREFIX/FULL_K = 0/1/2 (ponts A0, A1) et 0/0/0 (référence B) ; `REFERENCE_ZERO_BREAKS`, `DESCRIPTIVE_NO_FPR_CLAIM`, `POST2020_BLOCKED` | publication locale du worktree `stream-32-native` (non versionnée) | `POINT-NATIVE-PRE2020-20261206.md`, `prompts/AUDIT-stream-32-native-pre2020.md`, `docs/sections/pca_info_online_native.md` | `5357e701` (correctif : `754a14c3`) |
| 17 | 2026-12-09 | Dernier commit de `main` | D5 gaussien, N = 239 ; JEPA odd-8 contre PCA | Pilote JEPA J04 : JEPA plus lent que PCA ; `DESCRIPTIVE_ONLY_UNDER_NULL_INCONCLUSIVE` | `results/jepa_gaussian/9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba/EXPORT/` | `docs/audits/jepa_gaussian_j04_reception.md`, `docs/sections/jepa_gaussian.md`, `prompts/wrapups/wrapup-J04.md` | `49ef98ef` |

## 4. Annexe hors `main` (étape 5)

Sélection à l'exécution : un dossier n'entre dans l'annexe que si son rapport indique des données réelles d'un jeu autre que D3 et D2 et un résultat de détection. Lecture par `git show <branche>:<chemin>`, sans checkout.

| Candidat | Branche | Commit retenu | Jeu de données |
| --- | --- | --- | --- |
| Transfert PCA vers capteurs | `explore/pca-ia-real-next-20261219-1901` | `9eaafdd95` (2026-12-19) | HAPT, PAMAP2, HAI 22.04 |
| Risque continu et transport financier | `explore/pca-ia-risk-next-20261219-2243` | `beac51922` (2026-12-19) | D1 ETF-4, HAI |
| EEG et bootstrap ETF-4 | `explore/pca-robust-next-20261220-0346` | dernier commit touchant le rapport EEG (`c7a521c54`, 2026-12-20) | EEGMMIDB, D1 ETF-4 |
| Transferts JEPA vers données réelles | `explore/ecb-final-l4-20261229T012044Z` | à relever à l'exécution | HAPT |
| Mentions : natif exploratoire sur D3 | `native-mosum-20261214`, `recovery-20261214`, `stream-pca-native-ps-20261208` | `ec9ff9bb8`, `72bae3682`, `12b1c839d` | D3 uniquement |

## 5. Structure du document `docs/SYNTHESIS_MAIN_RESULTS.md`

1. Objet et périmètre.
2. Tableau 1 : les cinq étapes demandées.
3. Tableau 2 : chronologie complète des résultats principaux de `main`.
4. Texte complémentaire par étape.
5. Écarts par rapport aux étapes demandées.
6. Annexe hors `main`.
7. Comment retrouver chaque référence.

## 6 à 10. Exécution, vérification, risques

Les sections 6 à 10 du plan approuvé (fichiers ciblés, dépendances, séquence d'exécution, vérification, risques et retour arrière) sont appliquées telles quelles. Le seul fichier du dépôt créé pour le livrable est `docs/SYNTHESIS_MAIN_RESULTS.md`. La vérification contrôle l'appartenance de chaque commit cité à `main`, l'existence des chemins cités, la régularité des tableaux et l'absence de tout chemin sous les répertoires réservés aux données EUROFIDAI et de tout chemin absolu de la machine. Le retour arrière est la suppression du fichier.
