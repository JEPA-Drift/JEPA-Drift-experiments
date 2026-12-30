# Synthèse des résultats principaux de la branche `main`

## 1. Objet et périmètre

Ce document recense, par ordre chronologique, les résultats principaux produits sur la branche `main` du dépôt `JEPA-Drift/JEPA-Drift-experiments`, avec leurs fichiers de résultats, leurs rapports et les commits qui les portent. Il a été établi le 2026-12-30.

- **Référence.** `main` locale et `origin/main` pointent toutes deux sur `49ef98eff7201d418b484ef4ba1d16073174495a` (contrôle par `git ls-remote origin main`). La branche compte 129 commits, du 2026-10-16 (`32a55c8d`) au 2026-12-09 (`49ef98ef`).
- **Règle de commit.** Pour chaque résultat est cité le commit de publication sur `main`. Lorsque ce commit est une fusion, le commit de contenu de la branche est indiqué entre parenthèses. Un commit technique postérieur ayant retouché les fichiers de résultats est signalé de la même manière.
- **Lecture des statuts.** `PASS` et `FAIL` désignent une porte mesurée. `CONFIRMED_AT_ATTAINED_COMPARABLE_FPR` désigne une comparaison confirmatoire enregistrée avant l'exécution. Les libellés `DESCRIPTIVE_*` et `EXPLORATORY_*` interdisent toute conclusion inférentielle. `NULL_FAILED` signale un contrôle de faux positifs non satisfait, qui exclut toute revendication de gain de délai.
- **Jeux de données.** D1 ETF-4 ; D2 US-97 (`d2_us97`) ; D3 S&P 500 (`d3_239`, `d3_500`) ; D4 EUROFIDAI ; D5 Monte Carlo synthétique (gaussien i.i.d. ou GARCH(1,1)-t7) ; D6 panneaux réels symétrisés (chaque journée multipliée par un signe de Rademacher) ; D7 BAF synthétique.
- **Période couverte.** Toutes les lectures de données réelles sont antérieures au 2020-01-01 : `configs/FROZEN.json` n'existe pas sur `main`, le garde-fou avant le jalon J4 reste actif.

## 2. Les cinq étapes demandées

| Étape demandée | Présence sur `main` | Dernier résultat (commit de publication) | Premiers résultats | Jeu de données effectif |
| --- | --- | --- | --- | --- |
| 1. Données synthétiques gaussiennes | Présente | PCA-INFO-ONLINE Full Gaussian : `eb89198d` (2026-11-22) | E2, jalon J1 : `320dea7f` (2026-10-16) ; benchmark PCA full 2000 : `87a15adb` (2026-11-01) | D5 gaussien, N = 239 |
| 2. Données synthétiques Student | Présente | Student-t7 P1+P4 Full : `519eaf5f` (2026-11-29) | E2, jalon J1, bras S1 et S2 : `320dea7f` (2026-10-16) ; Student-t7 Full : `075d62f7` (2026-11-25) | D5 GARCH(1,1)-t7 puis Student-t7, N = 32 et 239 |
| 3. Injection de drifts sur données financières réelles (EUROFIDAI en particulier) | Présente, sur un autre jeu qu'EUROFIDAI | Campagne D6 réduite : `bc109c2a` (2026-12-02) | E1 : `77991ac1` (2026-10-29) ; E6 phase 1 : `e33ac1d0` (2026-11-14) | D6 construit sur D3 `d3_239` ; E1 aussi sur D2 `d2_us97` |
| 4. Détection sur données 100 % réelles | Présente | Stream 32-native pré-2020 VI2 : `5357e701` (2026-12-06) | Aucun antérieur : les lignes réelles du benchmark PCA sont `BLOCKED_PRE_J4` | D3 `d3_239`, sans symétrisation ni injection |
| 5. Détection sur données 100 % réelles : autres jeux de données | Absente de `main` | Voir l'annexe (section 6) : branches non fusionnées | Aucun sur `main` | Hors `main` seulement : HAPT, PAMAP2, HAI 22.04, EEGMMIDB, D1 ETF-4 |

## 3. Chronologie complète des résultats principaux

| N° | Date | Résultat | Données et nature | Résultat principal et statut | Fichiers de résultats | Rapports | Commit de publication |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-10-16 | E2, jalon J1 : validation des planchers analytiques | D5 synthétique : gaussien i.i.d. (G1, G2), GARCH(1,1)-t7 (S1, S2) ; drift injecté | 46/46 cellules passent, `J1: PASS`. À SR = 1 et gamma = 252, délai mesuré 145,081 jours pour 142,039 prédits (CUSUM, lecture exacte) ; budget 2 815,446 jours pour 2 786,832 | `results/e2/e2_cells.csv`, `results/sec3/sec3_analytic.csv` | `results/e2/J1_report.md`, `docs/MAPPING.md`, `paper/sec3_theory.tex` | `320dea7f` (dépôt du CSV : `67437b31`) |
| 2 | 2026-10-17 | Identité Article B | D1 et D2 réels ; injections R01, R08 et R15 d'Article B | R01, R08 et R15 reproduits : `PASS` | `results/identity/articleB_R01_R08.csv`, `articleB_R15.csv` | `prompts/wrapups/wrapup-04.md`, `logs/identity/` | `d5aa3646` |
| 3 | 2026-10-17 | Construction du panneau EUROFIDAI | D4 réel, sans injection | 498 actifs, 6 541 jours de trading (2001-01-02 à 2026-06-30). Aucune détection ni injection sur ce jeu | `docs/manifests/d4_manifest.json` | `prompts/wrapups/wrapup-10.md` | `21bca0fa` (manifeste : `653ec8b6`) |
| 4 | 2026-10-18 | Audit informationnel de D2 et D3 | D2 et D3 réels, 2005 à 2019 ; placebos par rotation de phase | Symétrie centrale rejetée (test binomial : D2 PC1 et PC3, D3 PC1, PC2, PC3 et `char:rev_21`). SR² du marché lié à la sélection (placebo, p = 0,0010). Gains prédits dominés par le bruit. Descriptif | `results/audit/` (9 fichiers), `figures/audit/` | `prompts/wrapups/wrapup-11.md` | `49748153` (`9a36c2f8`) |
| 5 | 2026-10-23 | E10 : robustesse du stream de signes | D5 et D6 (D2, D3) ; chocs asymétriques injectés | Canal marché, à w = 0,50 : FPR 0,3915 sous null invalide, contre 0,0445 pour le générateur valide apparié ; inflation +0,347 [0,323 ; 0,370]. La variante anytime-valid reste à 0,101 | `results/e10/e10_cells.csv`, `e10_gains.csv`, `figures/e10/` | `prompts/wrapups/wrapup-27.md` | `c2848234` (`57c3a347`) |
| 6 | 2026-10-29 | E1 : mesure du problème de détection | D6 sur `d2_us97` et `d3_239` ; F1, F2 et F3 injectés | J2(i) à J2(iv) : `PASS`. Sous F3 sur D3 à SR = 4, G_ADD,H = 2,082 [2,018 ; 2,152] de P1-C vers P2-C, puis 0,879 [0,863 ; 0,896] de P2-C vers P3-C. F2 n'est détecté par aucun pipeline non oracle | `results/e1/e1_cells.csv`, `e1_slopes.csv`, `e1_null.csv`, `e1_j2_summary.txt`, `figures/e1/` | `prompts/wrapups/wrapup-12.md` | `77991ac1` (`ecf4ab3d`) |
| 7 | 2026-10-29 | E3 : calibration sous H0 | D5 (iid, garch) ; pas de drift | Porte de dépassement D8 : `FAIL` (+5,28 % sur `first_order_d1_l3`, pour un seuil de 5 %). ARL0 des e-détecteurs : 66 lignes `PASS` | `results/e3/e3_overshoot.csv`, `e3_arl0.csv`, `e3_cells.csv`, `figures/e3/` | `prompts/wrapups/wrapup-13.md` | `4811bda0` (`1dcc3928`) |
| 8 | 2026-10-29 | Représentations : CA-T-JEPA et IPCA | D3 réel ; IPCA aussi sur D4 | CA-T-JEPA : noyau et chemin de pré-entraînement `d3_239`, aucun résultat de détection. IPCA : P4-C `PASS`, P4-D `FAIL` en contrôle nul sur `d3_239` ; K = 2 retenu sur D4 | `results/jepa_pretrain/checkpoints/`, `results/ipca/k_selection.csv`, `char_audit.csv` | `prompts/wrapups/wrapup-14.md`, `wrapup-17.md`, `docs/sections/ca_tjepa.md`, `ipca.md` | `779e3fb2` (`30fc19b3`) et `b95f0770` (`6ed8f8a1`) |
| 9 | 2026-11-01 | Benchmark PCA drift, campagne full 2000 | D5 synthétique gaussien et t7, N = 239 ; drift injecté ; partie réelle non exécutée | 716 000 essais, 2 000 par rôle. Décalage de moyenne gaussien : FPR250 de 0,0485 à 0,06 pour `RMST_prefix`. Les lignes réelles portent `BLOCKED_PRE_J4` | `results/pca_drift_benchmark/full_2000_20261101/`, `tables/`, `figures/` | `docs/sections/pca_drift_benchmark.md`, `pca_drift_tables.md`, `pca_drift_figures.md`, `prompts/wrapups/wrapup-30.md`, `wrapup-31.md` | `87a15adb` (figures : `69d56241`) |
| 10 | 2026-11-14 | E4 : campagne complète à information fixée | D5 synthétique gaussien et t7, N de 8 à 500, H = 2000 | Aucune méthode ne passe la qualification prescrite : `WILSON_DETECTION_BELOW_QUALIFICATION`, contrastes `NOT_IDENTIFIED`. 14/84 drapeaux `FPR_ABOVE_NOMINAL` | `results/e4_alignment/full_20261113/` | `docs/audits/stream_19_e4_full_20261114.md`, `prompts/wrapups/wrapup-19-e4-production-20261114.md` | `461f2b13` |
| 11 | 2026-11-14 | E6 phase 1 | D6 `d3_239` en échantillon ; F4 injecté | Moniteurs P1-D et P3-D sous F4 : résultat descriptif, sans intervalle de confiance | `results/e6/e6_cells_phase1.csv`, `figures/e6/` | `prompts/wrapups/wrapup-23-phase1-20261113.md`, `docs/audits/stream_23_phase1_integration_20261114.md` | `e33ac1d0` |
| 12 | 2026-11-22 | PCA-INFO-ONLINE Full Gaussian | D5 gaussien, N = 239 ; F0, F1, F2 et HEAD injectés | H1 à H3 : `CONFIRMED_AT_ATTAINED_COMPARABLE_FPR`. Sous F2, INFO détecte en 86,570 jours, PREFIX en 91,249 (gain >= 4,1163 jours) et FULL_K en 87,579 (gain >= 0,5250 jour). FPR sur HOLD : 5,845 % pour INFO (`NULL_INCONCLUSIVE`), 5,675 % et 5,375 % (`NULL_VALIDATED`) | `results/pca_info_online/full-gaussian/` | `prompts/AUDIT-stream-32-full-gaussian-20261122.md`, `prompts/wrapups/wrapup-32.md`, `docs/sections/pca_info_online.md` | `eb89198d` |
| 13 | 2026-11-25 | Student-t7 Full | D5 Student-t7, N = 32 et 239 | 240 contrastes `DESCRIPTIVE_NOMINAL`, aucun confirmatoire. 87 cellules HOLD : 28 `NULL_VALIDATED`, 59 `NULL_INCONCLUSIVE`, 0 `NULL_FAILED`. INFO est plus lent que PREFIX sous F0 et plus rapide sous les quatre autres familles | `results/pca_info_online/t7-full/` | `prompts/AUDIT-stream-32-t7-full-20261124.md`, `prompts/wrapups/wrapup-32-t7.md` | `075d62f7` |
| 14 | 2026-11-29 | Student-t7 P1+P4 Full | D5 Student-t7, N = 239 ; priors alloués S2 | Sous F2 à prior DEV, INFO met 79,7065 jours et FULL_K 75,6690 : écart +4,0375 jours [3,4160 ; 4,6675]. À prior COMMON l'ordre s'inverse (−1,6470 jours). Équivalence de FPR non établie. `DESCRIPTIVE_NOMINAL` | `results/pca_info_online/t7-p1-p4-full/` | `prompts/AUDIT-stream-32-t7-p1-p4-full-20261129.md`, `prompts/wrapups/wrapup-32-t7-p1-p4.md` | `519eaf5f` (correctifs de tests : `059a571d`) |
| 15 | 2026-12-02 | Campagne D6 réduite | D6 sur D3 `d3_239`, 239 actifs, blocs de 2005 à 2019 ; translations F0, F1, F2 et HEAD injectées | FPR sur HOLD : 9,150 % pour INFO, 31,300 % pour PREFIX, 89,900 % pour FULL_K, pour 5 % visés. `NULL_FAILED_NO_GAIN_CLAIM`. Écart INFO moins FULL_K sous F2 : −29,558 jours [−34,038 ; −24,890], descriptif | `results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/` | `prompts/AUDIT-stream-32-d6-20261202.md`, `POINT-HEBDO-D6-20261202.md`, `docs/sections/pca_info_online_d6.md` | `bc109c2a` |
| 16 | 2026-12-06 | Stream 32-native, pré-2020 VI2 | D3 `d3_239` réel, sans symétrisation ni injection | Zéro rupture dans les catalogues Qu–Perron T15 et T10. Alarmes INFO, PREFIX et FULL_K : 0, 1, 2 sur les ponts A0 et A1 ; 0, 0, 0 sur la référence B. `REFERENCE_ZERO_BREAKS`, `DESCRIPTIVE_NO_FPR_CLAIM`, `POST2020_BLOCKED` | `logs/stream-32-native/pre2020-vi2/publication/` dans le worktree de la branche `stream-32-native` (non versionné) | `POINT-NATIVE-PRE2020-20261206.md`, `prompts/AUDIT-stream-32-native-pre2020.md`, `docs/sections/pca_info_online_native.md` | `5357e701` (correctif de tests : `754a14c3`) |
| 17 | 2026-12-09 | Pilote JEPA gaussien, réception J04 | D5 gaussien, N = 239 ; JEPA odd-8 contre PCA | JEPA est plus lent que PCA : RMST 238,52 contre 119,34 jours sous F0, 248,30 contre 101,52 sous F2, 234,80 contre 66,02 sous HEAD. `DESCRIPTIVE_ONLY_UNDER_NULL_INCONCLUSIVE` | `results/jepa_gaussian/9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba/EXPORT/` | `docs/audits/jepa_gaussian_j04_reception.md`, `docs/sections/jepa_gaussian.md`, `prompts/wrapups/wrapup-J04.md` | `49ef98ef` |

## 4. Compléments par étape

### Étape 1 : données synthétiques gaussiennes

Le résultat de référence est la campagne Full Gaussian du stream 32 (`eb89198d`). Elle couvre quatre montages gaussiens au fit 0, 104 partitions locales et 21 294 secondes CPU facturées. Les trois politiques primaires (INFO, PREFIX, FULL_K) utilisent 10 000 chemins de calibration et 20 000 chemins HOLD. Sur HOLD, INFO atteint 5,845 % de faux positifs avec une borne supérieure de Clopper–Pearson à 6,1251 %, au-delà du seuil de 6 % : sa cellule est `NULL_INCONCLUSIVE`. PREFIX et FULL_K sont `NULL_VALIDATED`. Les trois comparaisons enregistrées avant l'exécution sont confirmées : supériorité d'INFO sur PREFIX sous F2 (gain au moins 4,1163 jours), non-infériorité à 10 % sur HEAD, supériorité d'INFO sur FULL_K sous F2 (gain au moins 0,5250 jour). Les 520 autres contrastes restent `DESCRIPTIVE_NOMINAL`. Ces conclusions sont conditionnelles au fit gaussien figé.

Deux résultats antérieurs portent sur le même fond. Le jalon J1 (`320dea7f`) valide les planchers analytiques de la section 3 de l'article : 46 cellules mesurées reproduisent les valeurs de référence, le fichier `e2_cells.csv` est identique au fichier de référence par SHA-256. Le benchmark PCA full 2000 (`87a15adb`) établit la calibration du rang prédictif à N = 239, avec une borne de 0,049975 pour 2 000 chemins de calibration.

### Étape 2 : données synthétiques Student

Le résultat de référence est la campagne Student-t7 P1+P4 (`519eaf5f`). À N = 239, sous F2 et avec le prior sélectionné sur DEV, FULL_K détecte plus tôt qu'INFO de 4,0375 jours, l'intervalle nominal à 95 % étant entièrement au-dessus de zéro. Les FPR atteintes sont de 5,575 % pour INFO et 4,780 % pour FULL_K, soit un écart apparié de +0,795 point de pourcentage dont les deux intervalles d'équivalence dépassent la marge de +1 point : l'équivalence de FPR n'est pas établie. Avec le prior COMMON, l'ordre s'inverse. Aucune conclusion confirmatoire n'est revendiquée.

La campagne Student-t7 Full antérieure (`075d62f7`) compare INFO et PREFIX à N = 32 et 239 sur les familles F0, F1, F2, F3 et HEAD. INFO est plus lent sous F0 (+1,718 jours à N = 239) et plus rapide sous F1 (−11,876 jours), F2 (−4,076 jours), F3 (−15,184 jours) et HEAD (−7,115 jours). Chaque paire compte au moins une cellule HOLD `NULL_INCONCLUSIVE`.

### Étape 3 : injection de drifts sur données financières réelles

Le résultat de référence est la campagne D6 réduite (`bc109c2a`). Le panneau est celui de D3 : les 239 constituants actuels du S&P 500 aux historiques les plus longs, avec le biais de survie correspondant. Les chemins de 250 séances sont symétrisés et portent des translations injectées dans les rendements antérieurs à 2020. Les contrôles nuls externes échouent pour les trois politiques : sur HOLD, INFO atteint 9,150 % de faux positifs, PREFIX 31,300 % et FULL_K 89,900 %. Les délais restent publiés à titre descriptif aux FPR atteintes : sous F2, INFO détecte en 101,861 jours, PREFIX en 134,763 et FULL_K en 131,419. Aucun gain de délai n'est revendiqué.

Le premier résultat de cette étape est E1 (`77991ac1`), sur D6 construit à partir de D2 et D3 avec les familles F1, F2 et F3. Les quatre critères J2 passent. Sous F3, le passage du moniteur univarié au moniteur regroupé divise le délai restreint par environ deux (G_ADD,H proche de 2). Sous F2, seuls les pipelines oracle détectent le drift.

EUROFIDAI (D4) n'entre dans aucun de ces résultats. Le panneau y est construit (`21bca0fa`) et utilisé pour l'ajustement IPCA (K = 2 retenu), sans injection ni surveillance.

### Étape 4 : détection sur données 100 % réelles

Le résultat de référence est la livraison observationnelle pré-2020 du stream 32-native (`5357e701`). Le panneau est D3 `d3_239`, sans symétrisation ni injection. Les catalogues Qu–Perron T15 et T10 ne retiennent aucune rupture entre 2016 et 2019 : le test le plus proche de son seuil critique, SupF 5, atteint 72,810 % de celui-ci. La référence B ne produit aucune alarme pour les trois politiques. Sur les ponts A0 et A1, PREFIX alarme une fois et FULL_K deux fois. Le témoin SPY fournit deux dates de retournement (21 septembre et 26 décembre 2018) ; FULL_K associe son alarme du 26 octobre 2018 à la première, avec un retard conventionnel de 25 séances. Le résultat est un zéro de référence, sans lecture de FPR.

Les fichiers de publication de ce résultat se trouvent sous `logs/stream-32-native/pre2020-vi2/publication/` dans le worktree de la branche `stream-32-native`, et non dans l'extraction de `main`. Le dossier `logs/` est ignoré par Git : ces fichiers ne sont ni versionnés ni sur GitHub. Les rapports cités dans le tableau, eux, sont versionnés.

### Étape 5 : autres jeux de données

Aucun résultat de détection sur données réelles autres que D2 et D3 ne figure sur `main`. Les résultats existants sont exploratoires et portés par des branches non fusionnées ; ils sont décrits en annexe (section 6).

## 5. Écarts par rapport aux étapes demandées

| Écart | Constat | Source |
| --- | --- | --- |
| EUROFIDAI attendu pour l'étape 3 | Sur `main`, EUROFIDAI sert à la construction du panneau et à l'ajustement IPCA. Les campagnes d'injection (E1, E6, D6) utilisent D2 et D3. Les ordres de marche des streams 32 prescrivent « zéro EUROFIDAI » | `prompts/wrapups/wrapup-10.md`, `results/ipca/k_selection.csv`, `prompts/GO-stream-32-native-PRE2020-VI2.md` |
| Étape 5 absente de `main` | Aucun dossier de résultats de `main` ne porte sur un jeu réel autre que D2, D3 et le panneau D4 non surveillé | `results/` à `49ef98ef` |
| Publication native non versionnée | Les tableaux du stream 32-native sont sous `logs/`, ignoré par Git, dans le worktree de la branche `stream-32-native` | `.gitignore`, ligne 10 |
| Dernier commit postérieur aux campagnes | `49ef98ef` intègre le pilote JEPA gaussien, résultat négatif d'un seul fit | `docs/audits/jepa_gaussian_j04_reception.md` |

## 6. Annexe : résultats hors `main`

Les éléments ci-dessous n'existent que sur des branches locales non fusionnées dans `main` au 2026-12-30. Certaines sont poussées vers `origin` comme branches, aucune n'est dans `main`. Ils portent tous un statut exploratoire et ne fondent aucune conclusion confirmatoire. Les commits sont ceux de la branche indiquée. Les chemins de la première colonne sont relatifs à la racine de cette branche et absents de l'extraction de `main`.

| Dossier de résultats | Branche | Commit | Jeu de données | Statut | Résultat |
| --- | --- | --- | --- | --- | --- |
| `results/pca_ia_real_next/` | `explore/pca-ia-real-next-20261219-1901` | `9eaafdd95` (2026-12-19) | HAPT, PAMAP2, HAI 22.04 (capteurs, événements annotés) | `EXPLORATORY_NOT_CONFIRMATORY` | HAPT à 5 s : INFO apparie 5 des 108 transitions et alarme sur 2 des 87 blocs calmes de HOLD. HAI à 60 s : 4 des 58 déclenchements appariés, 10 des 4 136 blocs calmes alarmés. PAMAP2 : 2 des 8 déclenchements |
| `results/pca_ia_risk_next_13h/` | `explore/pca-ia-risk-next-20261219-2243` | `beac51922` (2026-12-19) | HAPT, HAI ; D1 ETF-4 pour le transport financier | `EXPLORATORY_NOT_CONFIRMATORY` | D1 : le résultat natif s'arrête au risque sur HOLD (FULL sort avant le jour 126 sur 22 des 48 fenêtres) ; aucun transport stable du risque sur 375 séances |
| `results/pca_robust_next_8h/` | `explore/pca-robust-next-20261220-0346` | `c7a521c54` (2026-12-20) | EEGMMIDB (EEG, 24 sujets) | Exploratoire | À l'horizon 2 s : 25 des 180 indices HOLD couverts appariés (précision 32,1 %), 1 des 180 en évaluation |
| `results/jepa_info_transfer_13h/`, `jepa_robust_jepa_8h/`, `jepa_task_robust_8h/`, `jepa_transfer_closure_l4_20261225T010550Z/` | `explore/ecb-final-l4-20261229T012044Z` | `4e95c82e9`, `4e9d3a4dd`, `d62ffa2a2` (2026-12-19 et 2026-12-20), `d5bc30b72` (2026-12-25) | HAPT | Exploratoire | Transfert d'encodeurs JEPA vers les transitions posturales de HAPT, comparé à des références PCA. BAF : bloqué après inspection des métadonnées, sans résultat |

Trois dossiers complètent l'étape 4 sur D3, sans concerner d'autres jeux : le datationnaire MOSUM natif (`native-mosum-20261214`, `ec9ff9bb8` : aucun franchissement sur 14 472 frontières), le stress semi-natif R08-R09 (`recovery-20261214`, `72bae3682`) et la qualification synthétique P02 (`stream-pca-native-ps-20261208`, `12b1c839d` : `INCONCLUSIVE`).

## 7. Retrouver une référence

- Dernier commit ayant touché un fichier ou un dossier sur `main` : `git log -1 --format='%h %ad %s' --date=short main -- <chemin>`.
- Identifiant courant de `main` sur GitHub : `git ls-remote origin main`.
- Appartenance d'un commit à `main` : `git merge-base --is-ancestor <hash> main`.
- Contenu d'un dossier de l'annexe sans extraire la branche : `git show <branche>:<chemin>`.
- Traçabilité des chiffres par stream : `docs/MAPPING.md`.
