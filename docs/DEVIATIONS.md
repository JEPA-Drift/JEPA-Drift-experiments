# DEVIATIONS — JEPA-Drift (Article C)

Écarts au plan ou à l'Article B, consignés sous un identifiant `C-<topic>`.

## C-push-policy — politique de push (2026-10-16)

Le plan initial (« aucun `git push` avant l'accord de propriété intellectuelle LUSIS CIFRE »,
mémoire projet) est amendé par le chercheur le 2026-10-16 : après chaque stream traité, l'agent
qui le termine exécute `tools/reindex_graphify_jcodemunch.sh`, `make check`, un commit explicite
(Conventional Commits) puis `git push origin <branche courante>`. Condition : l'adresse du dépôt
n'est ni partagée publiquement ni liée à une publication — le dépôt est le compagnon anonymisé
d'une soumission anonyme (« anonymous submission »), les commits restent anonymisés (identité
`JEPA-Drift Authors <jepa.drift@gmail.com>`, aucun nouvel identifiant d'auteur ou d'institution).
Les gardes EUROFIDAI sont inchangées : les données propriétaires ne quittent jamais la machine,
`data/raw/eurofidai/` et `data/derived/d4_eurofidai/` restent ignorées et bloquées, et aucun push
ne doit les contenir (aucun fichier de plus de 50 Mo non plus).

Vérification 2026-10-16 : `https://github.com/JEPA-Drift/JEPA-Drift-experiments` répond HTTP 200
(dépôt public, soumission anonyme) ; l'alias SSH `github-jepa-drift` pointe vers `github.com` ;
aucune donnée EUROFIDAI suivie par git ; la plage `origin/main..HEAD` ne contient aucun chemin
eurofidai. Le push est effectué conformément à l'amendement, la condition portant sur le partage
de l'adresse (et non sur l'accessibilité du dépôt, voulue pour la soumission anonyme).

**Amendement 2026-12-02.** La condition de publicité et la limite de 50 Mo sont retirées : un commit
ordinaire et un `git push` n'exigent plus ni autorisation de publication distincte ni qualification
systématique. `make check` demeure la porte de qualification des protocoles expérimentaux et de la
fin de stream. Les gardes EUROFIDAI sont inchangées. `tools/pre-commit` refuse désormais un commit
ordinaire sur `main` lorsque `refs/remotes/origin/main` est absente, invalide ou n'est pas un ancêtre
de `HEAD` ; ce garde ne lit que la référence distante locale et n'effectue aucun accès réseau.
`pull.ff=only` est configuré localement pour empêcher les fusions implicites.

## C-eos-protocol — protocole de fin de stream (amendement complémentaire, 2026-10-16)

Complément de `C-push-policy`. Avant **chaque** commit, l'instance chargée de l'implémentation
(Mistral Vibe ou Claude Code) invoque sa directive de wrapup et enregistre le résumé produit dans
`prompts/wrapups/wrapup-[XX].md` ([XX] = numéro ou référence du stream ; fichier rafraîchi à chaque
commit). Chronologie exacte en fin de stream : (1) wrapup + enregistrement ; (2) réindexation via
`tools/reindex_graphify_jcodemunch.sh` ; (3) `make check` puis commit unique — ou multiples si les
travaux sont hétérogènes et risquent des erreurs sur une partie des livrables — ; (4)
`git push origin <branche>`. Le chercheur a confirmé le 2026-10-16 que le dépôt GitHub, public,
n'est connu de personne : l'instruction de push après chaque stream ne souffre aucune exception.
Les rôles des répertoires sont désormais décrits dans AGENTS.md (« Repository layout »), notamment
`prompts/streams/` (prompts des streams planifiés) et `prompts/wrapups/` (résumés des traitements
des streams).

## C-plan-recording — enregistrement des plans de stream (2026-10-16)

Nouvelle règle du projet (amendement 2026-10-16) : lorsqu'un plan d'implémentation est créé pour
un stream [XX] (demande textuelle explicite de l'utilisateur, ou appel direct de la directive
`/plan`), il est enregistré dans `prompts/plans/plan-[XX].md` AVANT son exécution. Le rôle du
répertoire `prompts/plans/` est documenté dans AGENTS.md (« Repository layout »).

## C-D2-survivor — périmètre des données (2026-10-16)

D2 est le panel des 97 actions américaines survivantes du dépôt B (R15 : 5154 jours × 97 titres,
2005-01-04 à 2025-06-30). Échantillon biaisé par la survie, réutilisé tel quel et sans re-filtrage :
le panel est la population de l'Article B, et tout re-filtrage romprait l'identité bit à bit avec le
code de référence.

## C-interface-f64 — interface (2026-10-16)

`ret` est stocké et retourné en float64 (et non float32) : lu avec `float_precision='round_trip'`,
il est identique bit à bit aux séries CSV de l'Article B (chaîne SHA-256 des entrées et des sorties
dans `data/derived/MANIFEST.json`).

## C-D3-no239 — liste des 239 titres CD-DFM absente (2026-10-16)

Le dépôt `alexouadi/CD-DFM` (cloné dans `external/cd-dfm/`, commit épinglé dans le manifeste) ne
contient pas la liste explicite des 239 titres du S&P 500 utilisés par Alouadi & Lehalle
(arXiv:2607.24410) : le README indique « We cannot redistribute the panel » (caractéristiques
RavenPack/Compustat sous licence). Règle de repli déterministe appliquée : parmi les 503
constituants actuels du S&P 500 (Wikipedia), les 239 titres retenus sont ceux ayant le plus grand
nombre de jours de trading depuis 2000-01-01 (ex æquo : ordre alphabétique). La sélection est
enregistrée dans `data/derived/d3_239/selection.json` et vérifiée par le test
`test_d3_239_selection`.

## C-D3-survivor — constituants actuels du S&P 500 (2026-10-16)

`d3_500` est construit à partir des constituants actuels du S&P 500 (table Wikipedia « List of
S&P 500 companies », 503 titres au 2026-10-16), et non d'une sélection par survie. Contrairement
à D2 (97 survivants biaisés par la survie), D3 n'a pas de biais de survie : les titres sont les
constituants actuels, et l'historique individuel de chaque titre peut être partiel (géré par
`in_universe`). 503/503 titres téléchargés avec succès depuis Yahoo Finance.

## C-D3-gics-static — secteur GICS statique (2026-10-16)

Le secteur GICS utilisé dans `chars.parquet` est le secteur actuel (table Wikipedia), non une
classification point-in-time. Un titre ayant changé de secteur au cours de la période conserve
son secteur actuel sur toute la période. Les 11 secteurs GICS sont encodés en one-hot
(`c_gics_<sector>`).

## C-D3-provenance — provenance et reproductibilité (2026-10-16)

Les cours ajustés proviennent de Yahoo Finance via yfinance 1.7.0 (installé dans `.venv`, figé
dans `requirements.lock`). Les hashes SHA-256 des bruts Yahoo (`data/raw/d3_yf/`, gitignoré) sont
une provenance à date fixe : Yahoo révise l'historique ajusté, un re-téléchargement n'est pas
garanti bit-identique. L'ancrage reproductible est le panneau dérivé commité
(`data/derived/d3_239/`, `data/derived/d3_500/`) + hash de sortie dans le manifeste. Le test de
reconstruction depuis le cache (`test_reconstruction_from_cache`) vérifie que `ret_wide.npy` est
bit-identique à la reconstruction depuis les caches bruts. Le déterminisme bit-à-bit du parquet
repose sur pyarrow 26.0.0 épinglé + codec fixé (snappy par défaut) + pas de timestamp embarqué.
Tous les fichiers dérivés sont sous la limite de 50 Mo (plus grand : `d3_500/panel.parquet` à
45,97 Mo) : pas de compression zstd ni de sharding nécessaires, aucun écart C-D3-shard requis.

## C-D3-manifest-merge — préservation des entrées D3 dans le manifeste (2026-10-16)

`articleB.build()` (exécuté par le fixture de test de `test_data_d1_d2.py`) recrée le manifeste
et préserve désormais les entrées des autres builders (`datasets`, `results`, `sources` non
D1/D2) : sans ce mécanisme, le rebuild D1/D2 écrasait les entrées D3 (`d3_239`, `d3_500`,
`sources.d3`) ajoutées par `sp500._update_manifest`.

## C-R01-parse — lecture des CSV dérivés par R01 (2026-10-16)

R01 (`exp_R01_real_world_backtest.py` l.249) lit `data/derived_firstrate/R01_daily_<ETF>.csv` avec
le convertisseur flottant par défaut de pandas, alors que D1 (prompt 2) lit les mêmes fichiers avec
`float_precision='round_trip'`. Les deux lectures diffèrent sur 6258 des 6414 rendements SPY,
jusqu'à 7356 ulp, sous pandas 2.3.2 comme sous 3.0.6. Effet sur la réplication de R01 depuis le
chargeur D1 (`results/identity/articleB_R01_R08.csv`, entrée `d1_loader`, identique dans les deux
environnements) : `omega` ≤ 2.64e-14 et `sigma_unc` ≤ 1.32e-14 en relatif (4 cellules chacune),
`S_over_thr_Data` ≤ 1.97e-14 (220 cellules sur 253). Les sorties discrètes (α, β, Γ̂, q̂, alarmes
2020, délais, taux, IC, ADD, SEM) sont bit-identiques. Avec le lecteur de R01 (entrée diagnostique
`articleB_csv`, seule exception délibérée à `round_trip`), ces colonnes sont bit-identiques.

## C-R01-env — environnements de contrôle R01 (2026-10-16)

Les contrôles d'identité tournent dans `.venv` (numpy 2.4.4, scipy 1.17.1, pandas 3.0.6,
statsmodels 0.15.0) et dans `external/articleB-venv` (créé par `~/miniforge3/envs/Trading/bin/python
-m venv`, puis `pip install -r` des requirements de l'Article B : numpy 1.26.4, scipy 1.16.2,
pandas 2.3.2, statsmodels 0.14.5 ; PyYAML 6.0.3 ajouté pour importer le chargeur D1, sans rôle
numérique). Résultat identique dans les deux : 1401 cellules R01 et 32 cellules R08 conformes ;
SLSQP (`fit_garch_qmle`) bit-identique sous scipy 1.16.2 et 1.17.1. Seul écart d'environnement :
`lb_pvalue_warmup`, 4 cellules à 4.63e-15 en relatif. Cause établie : `acorr_ljungbox` appelle
`acf(fft=False)`, donc `np.correlate`, dont le résultat dépend de la BLAS liée à numpy ; les roues
PyPI (openblas64) donnent Q = 0x1.8a1ef17b13742p+4 pour SPY, la build conda-forge de
l'environnement `Trading` (versions de l'Article B) donne 0x1.8a1ef17b13749p+4 et reproduit le CSV
de l'Article B bit à bit (1401/1401 cellules `articleB_csv`, exécution diagnostique non écrite) ;
`chi2.sf` est identique partout. Les versions de paquets n'épinglent pas la build BLAS : le test
diagnostique exige la bit-identité de l'entrée `articleB_csv` hors `lb_pvalue_warmup`, colonne qui
reste soumise au seuil de 1e-12.

## C-garch-pyflakes — exclusion de `jepadrift/stats/garch.py` de pyflakes (2026-10-16)

`fit_garch_qmle` est porté sans modification (R01 l.84–100) et lie une exception inutilisée
(`except (TypeError, np.linalg.LinAlgError) as e`, R01 l.99), que pyflakes signale. Modifier la ligne
romprait l'identité octet par octet exigée par le prompt 04. La cible `check` du `Makefile` exclut
donc ce seul fichier de pyflakes ; `tests/test_identity_articleB.py::test_ported_sources_byte_identical`
fige son contenu sur la source de l'Article B.

## C-lattice-midpoint — seuil flottant des CUSUM calibrés sur le treillis (2026-10-16)

`select_threshold` (`jepadrift/monitors/lattice.py`) renvoie le point du treillis λ = L·u et le seuil
opérationnel `threshold` = (L + ½)·u (règle stricte) ou (L − ½)·u (règle large), à comparer en
flottant par `S > threshold`. L'Article B compare au point du treillis lui-même ; l'accumulation
flottante des pas +0.4/−0.6 y fait alors appliquer la règle large sur une partie des trajectoires
(écart B `R08-delivered-level-above-nominal`). Le seuil au milieu laisse une marge d'une demi-unité ;
l'équivalence avec la règle exacte est vérifiée trajectoire par trajectoire
(`test_midpoint_threshold_reproduces_lattice_rule`). Valeurs inchangées : à H = 5000 et 5 %, L = 57
(λ = 11.4, niveau exact 0.043428228893176074) ; le seuil flottant vaut 11.5.

## C-e2-sim — déplacement du générateur GARCH d'E2 vers `jepadrift/sim.py` (2026-10-16)

`NU`, `T_SCALE`, `t_innov` et `Garch` quittent `experiments/e2_floor_validation.py` pour
`jepadrift/sim.py`, copiés octet par octet depuis `3e3a804` ; les SHA-256 des segments source sont
épinglés par `tests/test_injection.py::test_e2_uses_moved_generator`. Le prompt 05 dit qu'E2 « les
importe » : E2 importe `NU`, `T_SCALE` et `Garch`, mais pas `t_innov`, appelé seulement par `Garch`.
L'importer créerait un import inutilisé, que pyflakes rejette dans `make check`. La ligne d'import ne
porte aucun `# noqa` (revue GO : inerte, pyflakes n'implémentant pas E402). `results/e2/e2_cells.csv`
est inchangé : SHA-256 `e315e537ead0f656e4bcd3897e6ff04075f3780a8fbe642e258864739b570823` avant et
après le déplacement (`make j1`) ; seule la durée change dans `results/e2/e2_j1_summary.txt` et
`logs/e2/run.log`, qui sont restaurés. `experiments.e2_floor_validation.Garch` reste importable pour le
contrôle GARCH du stream 04.

## C-inject-F2-norm — normalisation de F2 sur la moyenne de calibration (2026-10-16)

Le prompt 05 normalise F2 « sur la moyenne de calibration ». Lecture retenue (confirmée au GO) :
½·moyenne_{t ∈ calib}(Δ_tᵀΣ̂⁻¹Δ_t) = I_target, soit la moyenne des informations journalières, et non
l'information ½·Δ̄ᵀΣ̂⁻¹Δ̄ de la dérive moyenne. Motifs : I est une KL par jour (glossaire AGENTS.md) ;
l'information s'additionne jour par jour (Lemme 1) ; la Prop. « Latent delay floors » (c) écrit
SR² = 252·E[Δμ_tᵀΣ_t⁻¹Δμ_t]. Sur la calib de `d3_239` (K = 11, trois directions tirées), l'information
de la dérive moyenne vaut 73 à 95 % de la moyenne des informations journalières, et l'information
journalière varie de −17 % à +26 % autour de cette moyenne (sondes de `prompts/plans/plan-05.md`).
Après τ*, l'information réalisée suit C_t ; elle n'est pas renormalisée, faute de quoi l'échelle
dépendrait des lignes surveillées.

## C-inject-F2-nan — caractéristiques manquantes de F2 (2026-10-16)

Une caractéristique NaN compte comme une exposition nulle, soit le rang centré neutre 0 pour les rangs
de D3 dans [−0.5 ; 0.5]. Le nombre d'entrées imputées est consigné dans `meta["c_nan_imputed"]` ;
±inf déclenche une `ValueError`. Motif : sur `d3_239`, `c_beta_252`, `c_vol_63` et `c_mom_12_1`
manquent sur 8 jours de pretrain et 24 jours de calib où le rendement existe ; refuser les NaN rendrait
F2 inutilisable sur D3. Lecture retenue au GO ; `test_f2_nan_characteristics_imputed` vérifie
l'équivalence avec des zéros explicites.

## C-inject-conv-b — convention (b), amplitude par titre (2026-10-16)

Le prompt 05 définit la convention (b) comme une « amplitude par titre fixée » et κ comme le rapport
entre la dispersion transversale orthogonale aux chargements et la dérive de marché ; le prompt 19 fixe
le « SR de marché par titre » à 1. Lecture retenue (confirmée au GO) : l'amplitude par titre est la
moyenne quadratique, sur les titres et, pour F2, sur les jours de calib, des Sharpe annualisés
√252·Δ_i/σ̂_i, avec σ̂_i² = Σ̂_ii. Elle vaut `SR_ASSET_B` = 1 pour F1 et F3, et κ·`SR_ASSET_B` pour F2,
κ ∈ {0.25 ; 0.5 ; 1}. Sous le modèle équicorrélé à un facteur du plan v4 (volatilités égales,
chargements de PC1 proportionnels à 1), cette définition redonne κ = dispersion / dérive de marché et
le rapport d'information κ²(1 + (N − 1)ρ)/(1 − ρ) entre largeur et marché.

## C-inject-lw-test — correction du contrôle de shrinkage Ledoit–Wolf (2026-10-16)

Le plan du stream 05 attendait un coefficient de shrinkage inférieur à 0,05 sur données gaussiennes
isotropes (4000 × 5). C'est l'inverse : la cible de Ledoit–Wolf est l'identité, donc le shrinkage est
élevé sur données isotropes (mesuré ≈ 0,6–0,9) et faible sur covariance anisotrope (≈ 0,001). Le
contrôle porte désormais sur des données anisotropes (shrinkage < 0,05), et le cas isotrope 40 × 7
sert à vérifier l'écrêtage à 1 de la formule de référence. Correction apportée par l'instance du
stream 05 (règles tranchées 4 et 5 de `prompts/wrapups/wrapup-05.md`), revérifiée numériquement lors
du pass de fix post-stream.

## C-repr-mp-K — K au bord de Marčenko–Pastur (2026-10-16)

Le prompt 06 fixe K « au bord de Marčenko–Pastur λ₊ = σ²(1 + √(N/T))² sur la corrélation ». Lecture retenue
(confirmée au GO, H1) : σ² = 1, trace/N d'une matrice de corrélation ; n₊ = nombre de valeurs propres de la
corrélation empirique de la calib au-dessus de λ₊, PC1 compris ; K = n₊ − 1, car PC1 est le canal marché et le
résiduel factoriel est PC2..PC(K+1). Sur les fenêtres de calib : K = 5 pour `d2_us97` (N/T = 0,1031,
λ₊ = 1,7452, six valeurs au-dessus) et K = 10 pour `d3_239` (N/T = 0,254, λ₊ = 2,2619, onze valeurs au-dessus),
soit les « marché plus dix facteurs » du prompt 18. La variante σ² = 1 − λ₁/N [Laloux et al., 2000], qui retire
le mode de marché de la variance de bruit, donnerait K = 9 (λ₊ = 1,1752) et K = 15 (λ₊ = 1,6256) ; elle n'est pas
retenue. K ≤ 0 déclenche une `ValueError` (sondes 2 et 8 de `prompts/plans/plan-06.md`).

## C-repr-whiten-lw — blanchiment par la covariance Ledoit–Wolf (2026-10-16)

Le prompt 06 demande des sorties « blanchies » et propose `shrinkage="ledoit_wolf"|None`. Défaut retenu (GO, H2) :
blanchiment par Σ̂_LW de la calib, la covariance de l'injecteur (`injection.fit_background`). Pour toute dérive δ,
en mode full, ½‖z(δ)‖² = ½δᵀΣ̂⁻¹δ, l'information journalière visée par `inject` (écart relatif 1,7e-16 sur la
calib de `d3_239`, sonde 5). Contrepartie : la variance de calib de chaque coordonnée vaut λ_S/λ_LW, entre 0,49 et
1,03 sur `d3_239`, et non 1 ; avec `shrinkage=None`, elle vaut 1 exactement.

## C-repr-layout — disposition des colonnes de l'ACP et règle tail10 (2026-10-16)

La colonne 0 de `z_odd` est le canal marché v₁ᵀx/√λ₁ dans les trois modes de `PCAOrthogonal`, y compris
« tail10 », et `channels` déclare la disposition (GO, H3) : PC1 n'est jamais écarté en silence (AGENTS.md), et
P3-KF lit le seul bloc résiduel. Pas de centrage : un décalage constant rendrait la transformation affine, donc non
impaire. « tail10 » (GO, H4) : m = plus grand nombre de dernières composantes dont la somme des valeurs propres
reste ≤ 10 % de tr Σ̂, sur les valeurs propres de la Σ̂ utilisée (Ledoit–Wolf par défaut) ; m = 46 sur `d2_us97`
et 123 sur `d3_239` (48 et 130 avec les valeurs propres empiriques, sonde 4).

## C-repr-even-heads — têtes paires (2026-10-16)

Le prompt définit la tête paire de l'ACP (carrés des coordonnées blanchies), pas celles des représentations de
degré 0. Décision (GO, H5) : z_even = z_odd² pour `PCAOrthogonal` et `CenteredRanks` ; z_even = [‖Px‖] pour
`DegreeZero`, une tête paire homogène de degré 1. Motifs : la mise prévisible de P3-CS (b) (prompt 07) lit
σ̂ = moyenne exponentielle de ‖Px_{t−1}‖, que Z fournit alors ; en mode full, Σ z_k² = 1, et les carrés de
`DegreeZero` seraient dégénérés.

## C-repr-rows — lignes extraites (2026-10-16)

Le prompt décrit `Z_odd` comme une matrice T × D. Décision (GO, H7) : la représentation est ajustée sur les lignes
de calib de `splits.yaml` et transforme les lignes allant du premier jour de pretrain à la fin du panel ; une valeur
non finie déclenche une `ValueError`. Sur `d3_239`, les lignes 0–1255 (2000–2004) n'appartiennent à aucun segment
et la ligne 0 n'a pas de rendement : `Z_odd` compte 5482 lignes, datées par `dates`, et le JSON déclare
`rows = [1256, 6738]`. Sur `d2_us97`, les 5154 lignes sont transformées. `d3_500` (13 % de NaN) n'est pas proposé
par la CLI : l'appelant y choisit un sous-panel complet.

## C-BAF-synthetic — dérive native d'un jeu synthétique (2026-10-16)

Le jeu D7 (BAF — Bank Account Fraud, Jesus et al., NeurIPS 2022 Datasets and Benchmarks) est
un jeu **synthétique** : les demandes d'ouverture de compte sont générées à partir de données
réelles, mais le jeu lui-même est artificiel. La dérive observée (augmentation du taux de
fraude de 0,87 % au mois 2 à 1,47 % au mois 7) est une **dérive native d'un jeu synthétique**.
Ne jamais décrire cette dérive comme « in-the-wild » ou « réelle » : les données sont
synthétiques, générées par un processus connu des auteurs du jeu.

## C-pipe-delay — convention de délai des pipelines (2026-10-16)

`alarms.csv` (stream 07) définit `delay = alarm_index − tau_star + 1` : le nombre de jours surveillés jusqu'à l'alarme
incluse, soit T_γ du Lemme 1 (convention d'E2 et de `jepadrift/floors.py`), la seule comparable aux planchers. Les
délais de l'Article B (`bilateral_delay`, `strict_cusum`, course de R15) comptent à partir de 0 : délai Article B =
`delay − 1`. Les portages de R15 gardent leur convention en interne (GO H1, `prompts/GO-stream-07.md`).

## C-pipe-null-targets — garanties sous H₀ et cibles des tests (2026-10-16)

Le prompt 07 demande un FPR sous H₀ « dans l'IC binomial à 99 % de la cible » pour P3-C, P3-CS (pari) et la lecture
anytime-valid de P2-C. Les lectures anytime-valid sont des e-détecteurs CUSUM (P2-C, P3-C, P3-CS b ; Prop. « floors »
(a), ARL₀ ≥ γ), un e-processus (P3-CS a, Ville : P₀(sup ≥ γ) ≤ 1/γ) et le CUSUM du LLR gaussien de P7 (borne seule)
(GO H2). Un e-détecteur à γ = 20 dépasse 1/γ sur 750 jours (FPR 0,71 pour P3-C, 0,29 pour P2-C, sonde 4 du plan) sans
violer sa garantie. Cibles retenues (GO H3) : borne de Lorden min(1, H/γ) testée à γ = 20H pour les e-détecteurs, 1/γ à
γ = 20 pour l'e-processus, niveau exact du treillis canal par canal pour P3-C (test net du Lemme 2 sur D6), α pour les
lectures calibrées. Région à 99 % : p ± z√(p(1 − p)(1/n + 1/n_cal)), z = 2,5758, où 1/n_cal (N_cal ou B tirages nuls)
porte le bruit du quantile empirique ; le recouvrement des fenêtres est ignoré. L'ARL₀ des e-détecteurs revient à E3.

## C-P2C-port — portage de R15 dans P2-C (2026-10-16)

`composition_for`, `worker_null_window_real` et `worker_race_h1_real` sont recopiés de
`exp_R15_cross_sectional_b.py` (segments AST identiques à l'octet). Adaptations (GO H4, H5) : (1) les fenêtres nulles du
bootstrap sont tirées dans les lignes antérieures au segment de surveillance (2005–2019 avant J4), alors que R15 lisait
le panel complet ; (2) une `SeedSequence` par tirage, clé `key + [1, i]`, au lieu des clés MD5 de R15 ;
`composition_for` garde la graine MD5 % 2³² de R15, car elle fixe la composition (sur D2, les titres agrégés sont ceux
de R15) ; (3) la lecture anytime-valid porte sur les signes bruts exacts (zéros tranchés par pièce : 2864 rendements
nuls sur D2 avant 2020), sans recentrage par médiane ; (4) pour les fonds D6, le seuil se calibre sur une symétrisation
(λ_boot = 33,25 contre 20,05 sur le brut à K = 20, sonde 7). L'identité R15 (`results/identity/articleB_R15.csv`)
reproduit ρ̂, K_eff, λ_boot, FPR_boot et la course à c = 0,25 avec les graines de R15 ; le panel 2005–2025 n'y sert qu'à
cette reproduction (`C-identity-R15`).

## C-P3D-windows — fenêtres nulles de P3-D (2026-10-16)

Le seuil de P3-D est le λ minimal dont le FPR à l'horizon H est ≤ α sur toutes les fenêtres de longueur H du segment de
calib, énumérées (GO H8) ; λ_iid vient de trajectoires i.i.d. (χ²_D − D)/√(2D) et Γ_z^op = λ_req/λ_iid. L'énergie
blanchie n'est pas stationnaire entre 2005 et 2019 : moyenne de q_t de 0,469 (factor) et 9,47 (full) sur le pretrain
contre 0,024 et −0,332 sur la calib, d'où Γ^op ≈ 191 et 2346 sur des fenêtres 2005–2019, contre 7,64 et 25,19 sur la
calib (H = 500). La calib compte 941 jours : un horizon plus long lève une `ValueError`, et l'horizon de 2000 jours
d'E1 demande une décision au stream 12 (`null_rows="pre_monitor"` reste disponible).

## C-P3CS-design — mises et calibration de P3-CS (2026-10-16)

(a) Les pivots s_{t,k} = u_kᵀPx_t/‖Px_t‖ sont petits dans les directions de faible variance (médiane |p| = 0,057 en full
sur D2) : l'e-processus de pari utilise les mises ±{0,1 ; 0,25 ; 0,5 ; 0,9}, jusqu'à la borne de validité |λ| < 1,
et le CUSUM « à design fixe » divise chaque pivot par son RMS de calib (poids figés), puis retient le maximum sur
directions et côtés ; seuil par inversion de signe, B = 2000, un signe par jour commun aux directions (GO H9). Avec
les mises |λ| ≤ 0,4 du stream 04 et sans standardisation, une F2 de SR = 8 n'était détectée qu'à 35 % et 17,5 %
(H = 2000), contre 100 %. (b) σ̄ = médiane de calib de ‖Px_t‖, c_j = 2η₀_j·σ̄, σ̂ repart de σ̄ au premier jour surveillé
puis suit une moyenne exponentielle de demi-vie 20 ; λ_{t,j} = min(0,5 ; c_j/σ̂_{t|t−1}) (GO H10). La variante « rangs »
est reportée (GO H14).

## C-P3C-mixture-gate — test d'indépendance de l'option mélange (2026-10-16)

L'option mélange sous-gaussien de P3-C n'est autorisée que si |ρ̂| < 3/√T sur toutes les paires de flux de signe
résiduels de la calib (règle littérale du prompt, GO H7) ; un échec lève `ValueError`, sans repli. Sur D2 le test
échoue dans les deux modes : factor, 1 paire sur 10 (max |ρ̂| = 0,1308 contre 0,0978) ; full, 13 paires sur 4560. En
full, il échouerait même sous indépendance, par multiplicité (P ≈ 0,9973^4560 ≈ 4e-6) : une correction de multiplicité
serait un changement de spécification.

## C-identity-R15 — périmètre de l'identité R15 (2026-10-16)

Le prompt 07 demande ρ̂ et K_eff pour K ∈ {5, 10, 20} à 1e-12. L'identité les étend (GO H12) aux compositions, à
K_eff_ana, à λ_boot et FPR_boot, et au DetRate et à l'ADD de la course à c = 0,25, avec les graines de R15
(`get_deterministic_seed`, recopié). Résultat : 56 cellules, toutes dans la porte de 1e-12, dont 54 identiques au bit ;
ρ̂ et K_eff_ana à K = 10 diffèrent d'un ulp (2,1e-16 et 1,5e-16, ordre de sommation de `np.corrcoef`). Le panel D2
complet (2005–2025) n'y sert qu'à reproduire les valeurs publiées de l'Article B, comme l'identité R01 du stream 04 ;
aucun choix de conception n'en dépend.

## C-audit-debias — débiaisage du SR² de dérive et IC bootstrap (2026-10-17)

La formule du prompt 11, SR²_S = 252·[Δμ̂ᵀΣ̂⁻¹Δμ̂ − d(1/n₁ + 1/n₂)]·(n − d − 1)/n, garde un biais de
252·d·c·(d + 1)/ν, avec c = 1/n₁ + 1/n₂ et Σ̂ la covariance intra-phase poolée à ν = n₁ + n₂ − 2 degrés de liberté
(E[Σ̂⁻¹] = ν/(ν − d − 1)·Σ⁻¹) : 3,8 en SR² à d = 30 et n₁ = n₂ = 250. Décision (GO H8) : `sr2_debiased` =
252·[D̂²(ν − d − 1)/ν − d·c], sans biais sous normalité, sert aux IC, aux médianes, à la part du budget et aux gains
prévus ; la formule littérale reste dans `sr2_spec`. `test_debiased_sr2_unbiased` (2000 réplications) vérifie l'absence
de biais et chiffre celui de `sr2_spec`. IC : chaque réplique bootstrap rajoute le bruit d'échantillonnage à la
différence de moyennes observée, si bien que les répliques se placent environ 252·d·c au-dessus de l'estimation
débiaisée (exécution rapide sur D2, `lt_spy` : médiane `idio` de 16,6 pour un IC percentile brut de [175 ; 582]).
L'IC retenu est l'intervalle percentile à 95 % décalé du biais bootstrap, moyenne(répliques) − estimation
[Efron & Tibshirani, 1993, An Introduction to the Bootstrap, ch. 10] ; `test_drift_ci_brackets_the_estimate` échoue
avec le percentile brut et passe avec le décalage. Le GO H9 disait « IC percentile » ; le prompt dit seulement « IC par
bootstrap par blocs mobiles ».

## C-audit-subspaces — sous-espaces de dimension ≤ 30 et caractéristiques (2026-10-17)

Le prompt demande le « résiduel complet » (96 dimensions sur D2, 238 sur D3) avec d_S ≤ 30. Décision (GO H7) :
PC2..PC(K+1) forment `factor` ; le bloc idiosyncratique PC(K+2)..PCN est découpé en blocs d'au plus 30 PC consécutives
(`idio:b1`, …) ; `idio` est la somme des blocs et `residual_full` = `factor` + `idio`. Les covariances entre blocs
sont ignorées : la somme est exacte si les blocs sont non corrélés dans les phases. Caractéristiques (GO H4) : D3
seulement (D2 n'a pas de caractéristiques), les 15 colonnes de `chars.parquet`, NaN → 0 (lecture de
`C-inject-F2-nan`), projection euclidienne sur le sous-espace idiosyncratique (I − V_fV_fᵀ, V_f = PC1..PC(K+1)),
normalisée chaque jour ; le sous-espace `chars` est ainsi disjoint du marché et des facteurs. Les directions F2 de N2
suivent en revanche la construction de `inject` (résidu GLS sur les chargements).

## C-audit-transitions — transitions des datations SPY (2026-10-17)

(GO H6) Lignes SPY des trois `phases_*.csv`. La phase k regroupe les jours datés dans (début_k, fin_k], convention de
`T_days` ; la frontière fin_k appartient à [2005-01-01, 2019-12-31) ; les phases sont découpées à la fenêtre ; une
transition est gardée si n₁ et n₂ ≥ 20 (un bloc de bootstrap). Sur SPY, `lt_spy` et `symmetric` sont identiques
(30 phases) : les deux sont traités, sans déduplication. Transitions gardées : 9 (`lt_spy`, `symmetric`) et 10
(`strict_ps`) ; `lt_spy` perd 2008-10-27, 2008-11-04 et 2008-11-20 (phases de 6 et 12 jours). Mise en garde : les
frontières sont des points de retournement de SPY datés ex post ; le débiaisage du bruit ne corrige pas cette
sélection, qui gonfle le SR² du sous-espace marché.

## C-audit-ceilings — lectures de N1, N2 et N3 (2026-10-17)

N1 (GO H10) : s²_t = moyenne des carrés des coordonnées blanchies du bloc PC(K+2)..PCN (blanchiment Ledoit–Wolf de
la calib) ; N1 = moyenne(s²)·moyenne(1/s²) sur 2005–2019, brute et corrigée de la loi χ² (facteur (d − 2)/d). N2
(GO H11) : Σ_t = Ledoit–Wolf des 60 lignes précédentes ; directions F1 = colonnes de B (`fit_background(X_calib,
K + 1)`, PC1 compris), F2 = résidus GLS des caractéristiques ; Σ̄ et ā sont moyennés sur les mêmes jours, d'où un
rapport ≥ 1 exactement. Ce rapport contient aussi l'écart de Jensen dû au bruit d'estimation de Σ_t (60 jours pour
97 ou 239 titres) : il majore le gain du canal. N3 (GO H12) : loi t multivariée de localisation nulle ajustée par
ECME [Liu & Rubin, 1995, Statistica Sinica 5, 19–39] ; variante citée `mvt_static` (bloc blanchi par la calib, lecture
littérale) ; `mvt_garch` (chaque coordonnée divisée par son σ̂_{t|t−1} GARCH) et `t_garch` (loi t univariée par
direction) restent dans le CSV.

## C-audit-gains — gains prévus (2026-10-17)

(GO H14) Les formules du tableau « Gains prévus » du plan v4 (§2.4) sont évaluées sur ρ̂ (corrélation moyenne des
rendements sur 2005–2019), ρ̂_signe, N, K et les médianes des SR² débiaisés : G(1→2) = N/(1 + (N − 1)ρ̂), et sa
version en signes ; G(2→3, F1) = SR²_factor/SR²_market, taxe M(1)/M(K) ; κ̂² = (SR²_idio/SR²_market)(1 − ρ̂)/
(1 + (N − 1)ρ̂), d'où G(2→3, F2) = SR²_idio/SR²_market, taxe M(1)/M(N − 1) ; G(1→3) = N/(1 + (N − 1)ρ̂) + κ̂²N/(1 − ρ̂),
sans taxe. M = `floors.mixture_multiplier`. Une médiane ≤ 0 (R9) donne NaN, sans substitution des valeurs de
planification ; `test_planning_table_reproduced` redonne les valeurs du tableau (2,46 ; 3,74 ; 16,4 ; 42,9 pour
N = 97 et κ = 0,5).

## C-worktree-data-raw — `data/raw/` dans les worktrees de stream (2026-10-17)

La recette d'AGENTS.md (un lien absolu unique `data/raw` vers l'arbre principal) fait échouer
`tests/test_data_eurofidai.py::test_gitignore_blocks_eurofidai` dans tout worktree : `git check-ignore` refuse un
chemin situé au-delà d'un lien symbolique (« pathspec 'data/raw/eurofidai/x' is beyond a symbolic link », y compris
avec `--no-index`). Le worktree du stream 11 utilise un répertoire `data/raw/` réel qui contient des liens absolus vers
`d3_yf` et `baf` seulement : aucune donnée EUROFIDAI n'y est exposée, et les trois tests EUROFIDAI sur données réelles
y sont sautés (D4 absent). Le partage par liens absolus reste celui d'AGENTS.md, un niveau plus bas.

## C-audit-n2-noise — bruit d'estimation de N2 : fond permuté et valeur nette (2026-10-18)

Le GO 11b demandait de mesurer le bruit de N2 sur des fonds D6 (`injection.symmetrize`) et de rapporter
`value − bruit`. Décision du chercheur (2026-10-18) : le fond « bruit seul » est une **permutation aléatoire des jours
entiers** de 2005–2019. D6 multiplie chaque jour par un signe de Rademacher : |x_t|, les corrélations transversales et
le clustering de volatilité survivent, donc la dynamique de Σ_t aussi ; une sonde le confirme (rapport N2 de PC1 :
5,44 sur D6 contre 5,54 sur D2, 11,2 contre 11,33 sur D3). La permutation garde la coupe de chaque jour et efface la
dynamique temporelle : chaque fenêtre Ledoit–Wolf de 60 jours estime le même Σ̄, et le rapport y mesure l'écart de
Jensen pur de l'estimation. Seules les lignes de X sont permutées ; les directions F1 et F2 gardent l'ordre du
calendrier. B = 2000 fonds, graines `SeedSequence([11, 11, crc32(jeu), b])`, calcul parallèle indépendant du nombre de
processus. Valeur nette : `lw60_net` = `lw60` / `lw60_shuffle` (écart de Jensen multiplicatif ; vaut 1 sous le nul et
annule le facteur de variation des directions F2, qui ne dépend pas de l'ordre des jours), et non la différence du
GO. Schéma inchangé : variantes `lw60_shuffle` (médiane du rapport sur les fonds) et `lw60_net` dans
`channel_ceilings.csv`. Borne documentée : sur données i.i.d. gaussiennes, le rapport « bruit » n'est pas proche de 1
aux dimensions réelles (3 à 8 à N = 97/239 et 60 jours), puisqu'il mesure le bruit lui-même ; sous un Σ constant, la
valeur nette vaut 1 (`test_n2_noise_null_and_workers`), et elle dépasse 1,5 avec des régimes de volatilité
(`test_n2_noise_volatility_regimes`).

## C-audit-placebo — frontières placebo par rotation circulaire et facteur de sélection (2026-10-18)

Décision du chercheur (2026-10-18) : chaque jeu placebo est une **rotation circulaire** de la chaîne réelle des phases
SPY dans la fenêtre (départ uniforme, retour au début de la fenêtre) ; le multiset des (n₁, n₂) et le nombre de
transitions sont ceux de la datation réelle, et la phase qui enjambe le joint rassemble ses deux segments de lignes.
P = 2000 rotations, graines `SeedSequence([11, 12, crc32(jeu), crc32(datation)])` ; IC de la médiane placebo par
bootstrap i.i.d. des P médianes (B tirages, `SeedSequence([11, 13, …])`). Constat d'exécution : les médianes placebo du
SR² de marché débiaisé sont négatives (l'estimateur débiaisé a une loi asymétrique dont la médiane est négative près de
0), si bien que le rapport réel/placebo du GO n'a pas de sens. `selection_factor` vaut donc NaN quand la médiane
placebo est ≤ 0, et le CSV dédié `placebo_selection.csv` rapporte aussi `selection_excess` = réel − placebo (unités de
SR²) et `p_placebo` = (1 + #{placebo ≥ réel})/(1 + P). Les tests suivent : contrôle positif (frontières sur les vrais
changements de moyenne : excès > 0, p < 0,05) et nul (panel sans structure : p dans [0,025 ; 0,975]) dans
`test_placebo_controls` ; sur les données réelles, excès > 0 et p < 0,05 pour les deux jeux et les trois datations
(`test_placebo_selection_committed`), à la place de « rapport > 1 ». Niveau `placebo` ajouté à
`drift_sharpe_transitions.csv` (colonnes inchangées).

## C-D3-survivor-correction — biais de survie de D3 (2026-10-18)

Correction de `C-D3-survivor`. Un univers formé des constituants actuels du S&P 500, projeté en
arrière jusqu'en 2000, est biaisé par la survie : un titre n'y figure que parce qu'il a survécu et a
rejoint l'indice. `d3_239` (les 239 plus longs historiques parmi ces constituants, `C-D3-no239`) l'est
doublement. Portée : les expériences sur fonds symétrisés D6 avec dérives injectées en dépendent peu ;
les mesures sur données brutes (recensement, E8, placebos) héritent du biais et servent d'appui, jamais
de preuve de détectabilité. Aucune donnée n'est modifiée.

## C-D4-survivor — sélection de D4 (2026-10-18)

D4 contient 498 titres EUROFIDAI retenus pour au moins 5 000 observations entre 2001 et 2026 (places
AMS, BRU, EPA, LSE, MIL, XET). Cette sélection sur la longueur d'historique est une sélection par la
survie ; l'export ne fournit ni date de radiation ni statut (radiations inférées par l'absence de
données), et MIL n'a pas de données pour 2024–2026. `in_universe` couvre 91 % des cellules : les
appelants choisissent des sous-panels complets sur leur fenêtre (`inject` exige un panel fini). D4 n'a
pas de secteur GICS : F2 n'y utilise que les quatre caractéristiques continues.

## C-stats-drift — statistiques de dérive partagées dans `jepadrift/stats/drift.py` (2026-10-22)

Stream 8b. `debiased_sr2`, `mbb_indices`, `transitions` et `rotate_phases` quittent
`experiments/audit_information.py` sans modification de corps, et `_ci` y est exportée sous le nom
`shifted_percentile_ci` (seule la ligne `def` change). Le transfert verbatim impose de déplacer aussi le helper `_sr2`
(appelé par `debiased_sr2` et par `drift_rows`) et les constantes `WINDOW`, `MIN_PHASE` et `BLOCK` que lisent ces corps :
`transitions` reste donc borné à la fenêtre 2005–2019 dans le module partagé, et une expérience postérieure à J4 (E8)
devra le paramétrer. L'audit importe ces noms et garde les anciens (`tests/test_audit.py` inchangé). Contrôles : les
SHA-256 des segments `ast.get_source_segment` des neuf nœuds égalent ceux de `5048a96` (figés dans
`tests/test_drift_stats.py`), le reste de l'AST de l'audit est inchangé, et les neuf CSV de
`audit_information.py --datasets d2_us97 d3_239 --quick` sont identiques au SHA-256 avant et après le déplacement.

## C-e10-backgrounds — E10 backgrounds: D5 grid, local GJR and shock generator, matched null, raw placebo (2026-10-22)

Stream 27, E10 linear stage (`prompts/plans/plan-27.md`, GO `prompts/GO-stream-27.md`). D5: each replicate is an
independent path of 941 calib rows (the D2 calib length) followed by H = 750 monitored rows, around the base
`sim.garch_panel(alpha = 0.08, beta = 0.90, nu = 7, factor_rho = 0.40, N = 97)`, one factor varied at a time:
t_nu with nu in {3, 4, 5, 7}; GJR leverage gamma in {0.05, 0.10} with alpha = 0.08 - gamma/2 and beta = 0.90
(persistence 0.98, unit variance), the indicator being the sign of the previous cross-sectional mean; a compensated
common negative jump in the factor, g_t = sqrt(1 - w) N(0, 1) + sqrt(w) (p - 1{U < p}) / sqrt(p (1 - p)) with
w in {0.25, 0.50} and p = 0.05 (mean 0, variance 1; q of the factor 0.525 and 0.561, which brackets the raw PC1 rates);
zero returns by rounding to a tick 2 Q_p0(|x|) estimated on a 20,000-day pilot path of the base generator, applied after
the F1 injection (p0 in {2 %, 5 %}). Decision B3: the GJR and shock terms live in a local generator
(`experiments/e10_robustness.py::d5_panel`), which reproduces `sim.garch_panel` bit for bit when gjr = 0 and no shock
(test), so that `jepadrift/sim.py` stays untouched while stream 13 may extend it. P3-C on D5 uses an integer K = 5:
the one-factor panel has a single eigenvalue above the Marchenko-Pastur edge, where `K = "mp"` would give 0. On D6, every
replicate fits P3-C with K fixed at the MP value of the raw calib basis (5 on d2_us97, 10 on d3_239): a symmetrization
changes the centring, and an eigenvalue near the edge could otherwise change the number of channels between replicates.
Reference null levels: each valid D5 generator (base, t_nu, GJR, zeros) is its own attained level by direct simulation;
only the shock receives a matched valid generator, the same generator with one Rademacher sign per day shared by all
assets applied in the loop (its recursion reads past magnitudes only, so it equals the post-hoc symmetrized path bit
for bit, test), with the state and q_hat refitted. GJR is not re-symmetrized: keeping the magnitudes would not
reproduce a generator in which the past sign drives future volatility. Raw placebo: every 750-day window of the pretrain
rows, fitted on the later calib rows (retrospective, descriptive); the `half` arm is referred to the same window
symmetrized with fresh daily signs and the same state; the `qhat` and `zero_neg` arms keep the raw calib rates and form
descriptive contrasts, without fpr_ref nor inflation.

## C-e10-streams — E10 streams: shared bits, recentred arms, zero = negative arm, P1-C outside the registry (2026-10-22)

Both arms of a pipeline use the same realized bits B = 1{y > 0}, every tie y = 0 broken by an independent fair coin
of a local PRNG; `half` centres B at 1/2 and `qhat` at q_hat_u, the calib mean of B under the same coin convention,
frozen in [0, 1]. The anytime-valid input is x = (B - c) / max(c, 1 - c) in [-1, 1], never 2 (B - q_hat); the exact
reading of a recentred stream keeps the lattice threshold 9.1 and claims no exactness (a recentred stream is not a
two-point +-1/2 stream). Article B's zero = negative rule is a distinct arm (`zero_neg_half`, `zero_neg_qhat`), on
P1-C only and on backgrounds with zeros: its sign-stream null is invalid (P(B0 = 1) = (1 - p0)/2 under symmetry) and it
carries no FPR guarantee. P1-C reuses the monitors core (`cusum.P1["P1-C/C"]`, `streams`, `lattice`, `eprocess`)
without a registry entry, on 20 assets (D5: columns 0-19; D6 and raw: drawn once per dataset with
SeedSequence([27, crc32(dataset), 1])). The P3-C `half` arm runs through `pipelines.run_pipeline` on a Z input; its
exact state is the anytime-valid state with the lattice keys of `_cal_p3c` (equal to `fit_pipeline` on the exact spec,
test), and the `qhat` arm reuses the bits drawn with run_pipeline's coin convention SeedSequence([*seed, 7]) (bit
identity, test).

## C-e10-readings — E10 readings, references, intervals and gains (2026-10-22)

H = 750, gamma_H = `pipelines.horizon_gamma(750)` = 15,000, alpha = 0.05; exact reading at the lattice level 0.043947
(L = 45, threshold 9.1); F1 at SR in {4, 8, 16} (convention a), anytime-valid reading only. Every cells row carries
`null_valid`, `design` (prospective, symmetrized, retrospective, iid_scenario) and `reference_kind` (level_exact,
self_valid, matched_valid_generator, symmetrized_window, descriptive_contrast, none). `fpr_iid_mc` is a Monte Carlo
estimate on independent fair coins (design iid_scenario): it estimates the exact law only for the `half` arm of a single
stream under a valid null, and its `half` exact value must lie within the 99 % binomial region of 0.043947 (test and
log); for `qhat` and the P3-C dictionary it is an iid reference scenario only. `fpr_pred_iid` = lattice exceedance at
the observed mean bit rate is an iid-bit reference, reported as `pred_gap` without any conformity criterion. Intervals:
Wilson 95 % per unit on independent replicates (D6 replicates are i.i.d. conditionally on the panel); paired bootstrap
for the shock inflation and the gains; Wilson on symmetrized raw windows is conditional on the state and the magnitudes
and approximate (`ci_kind = wilson_conditional_approx`); on overlapping raw windows, deff = `gamma_spectral(series,
L = H - 1)`, with an interval only if deff is finite and 1 <= n_eff = n / deff <= n (an estimated deff below 1 also gives
NA), and the raw-minus-symmetrized inflation interval is NA whenever the raw rate interval is. Gains: RMST_P1 / RMST_P3
is a ratio of delays restricted to H, a lower bound of the ADD ratio only when P3-C is never censored
(`bounds_add_ratio`); the ratio of median delays is reported when both detection rates exceed 1/2; the median asset is
the rank (m - 1) // 2 by F1 RMST (selected on F1 without aiming at the best), the best asset is an exploratory oracle;
each gain carries the H0 FPR of the same asset and of the P3-C dictionary with their paired difference. No equal false
alarm is claimed (decision B2).

## C-e1-window — strict real window of E1 (2026-10-28)

E1 reads only the rows dated 2005-01-04..2019-12-31 and raises `ValueError` on any other date (`check_window`), with
no silent truncation; `--include-test-window` is refused while `configs/FROZEN.json` is absent (stream 21). D2 keeps
its rows [0, 3774); D3 drops 2005-01-03 and reads the absolute rows [1257, 5031). The calib rows are unchanged
(2016-04-07..2019-12-31, 941 days); the D3 index conventions agree: absolute [4090, 5031) = pre_monitor-relative
[2834, 3775) (E6) = E1-relative [2833, 3774). P2-C bootstrap onsets satisfy tau* >= H_ref = 500, so its prefix stays in
the window; its R15 calibration reads the cut pre_monitor rows (retrospective). Arm C, D3: the first SPY phase loses one
day (697 -> 696); the transition counts are unchanged.

Loader guard (correction before closure): `load_window` first takes the official pre_monitor rows of the dataset's
splits.yaml (first pretrain day to last calib day; D2 2005-01-04, D3 2005-01-03), removes only the declared exclusions
`EXCLUDED = {"d3_239": ("2005-01-03",)}` (an exclusion absent from the source raises), then applies `check_window` to
every remaining row and requires source-contiguous, strictly increasing dates with calendar gaps of at most 7 days (the
longest gap on both panels is 5 days, the October 2012 closure). Any other date in the pre-monitor source raises
(`test_load_window_rejects_an_inserted_pre_monitor_date`); monitor rows visible to the source loader are never selected
and never rejected. The selected rows and arrays are byte-identical to the former date filter on both datasets (SHA-256
of X, dates and rows: d2_us97 55013c90..., d3_239 9047dfb6...), so the full run of 2026-10-28 was not repeated.

## C-e1-titles — P1-C assets of E1 (2026-10-28)

J2(i) monitors `pipelines.composition_for(5, N)`, the five assets of E3: D2 [24, 71, 56, 46, 75] (COST, SHW, SO, MDLZ,
PSA), D3 [60, 177, 141, 116, 184] (CASY, KEY, GPC, ERIE, LRCX), frozen as literals in `tests/test_e1.py`. Arms A, S, G
and C use the frozen R15 composition `composition_for(20, N)`, disjoint from the former. The P1-C baseline is the median
asset, rank 10 of 20 by add_h; the best asset is a post hoc oracle on the same replicates.

## C-e1-inject-cache — cached background fit and per-asset amplitude in `inject` (2026-10-28)

`injection.inject` accepts `params["fit"]`, a `fit_background` result reused per (dataset, window, K) as the prompt
requires (shape checked: sigma (N, N), B with K columns for F1/F2; X[calib] is then not read, F2 still reads C on the
calib rows), and `params["sr_asset"]`, the per-asset RMS Sharpe of convention (b) (default `SR_ASSET_B`). Without these
keys the outputs are bit-identical (`test_inject_fit_cache_and_sr_asset`).

## C-e1-holm-gate — Holm gate of the P3-C mixture (2026-10-28)

Amends C-P3C-mixture-gate as the E1 prompt requires: `cross_independence` now computes the two-sided p-values of
sqrt(T) rho for every pair of residual sign streams and applies Holm at family level 1 %; the gate passes iff no pair is
rejected (min p > 0.01 / pairs). A non-rejection does not demonstrate independence. On D2 factor the gate still fails
(1 pair of 10, p_min = 6.0e-5): the mixture reading is absent there and reported as `gate_failed`.

## C-e1-drift-move — second consumer of the audit's phase and subspace helpers (2026-10-28)

`spy_phases`, `char_directions`, `projections`, `subspaces`, `N_PC` and `MAX_DIM` moved verbatim from
`experiments/audit_information.py` to `jepadrift/stats/drift.py` (SHA-256 of the segments frozen in
`tests/test_drift_stats.py`); the audit re-exports the five names it uses, and `test_char_directions` now calls the
shared function. The nine CSVs of `audit_information.py --quick` are byte-identical before and after the move.

## C-e1-readings — readings and paired H0 arm of E1 (2026-10-28)

Each cell of arms A and S carries a paired H0 arm (same symmetrization and onset, no drift): the attained FPR of every
reading and unit is measured on the cell's own replicates (1000 per cell instead of 1000 per dataset). Gains are
"at common nominal alpha"; "equal false alarm" is reserved to G_ADD,ex (exact readings at the same lattice level) when
the paired 95 % interval of the H0 difference lies within +-0.01. P3-CS (a) runs at gamma = 1/alpha = 20 (Ville, Q4).
P7 has no H0 arm (it needs the drift direction). Phi(gamma I) / I is reported as `add_diffusion_approx`, a diffusion
approximation, never an exact ADD bound at finite gamma; add_h = mean(min(T, H)) is a restricted delay.

## C-e1-amplitude-grid — amplitude grid of arm B (2026-10-28)

A pilot on disjoint keys (50 onsets x 5 chains x N grid) keeps the prompt amplitudes (F3: per-asset SR 2 and 4; F2:
kappa 1 and 2) if the median delay of the measured pipeline (P2-C on F3, P3-C full on F2) lies in [20, 1600] days with
detection > 1/2 over the whole N grid; otherwise the closest consecutive pair of the declared scales {1, 2, 4, 8} and
{0.5, 1, 2, 4} that satisfies it; otherwise the prompt amplitudes, marked out of rule. This choice is a degree of
freedom; the pilot medians and the retained grid are in `e1_slopes.csv`.

## C-e1-j2i — J2(i) primary analysis (2026-10-28)

54 controls (P1-C on the five assets x 2 datasets x H in {750, 2000}; the exact P3-C factor channels, 6 + 11, x 2 H),
2000 replicates each, keys `[12, crc32("full|j2i|<dataset>|<H>")]` fixed before any draw. Rule of the prompt: a control
passes iff |FPR - lattice level| <= 0.01; J2(i) passes iff all 54 pass. Under exactness a control fails with probability
0.0293 (H = 750) or 0.0319 (H = 2000), so P(J2(i) = FAIL | 54 exact streams) = 0.813 a priori. The verdict is reported
as drawn, without rerun, reseeding or change of size; exact binomial p-values with Holm at 1 % and the 99 % region are
diagnostics without effect on the verdict.

The P3-C controls monitor the frozen factor basis fitted on the raw calib rows (6 and 11 channels, checked against the
committed sidecar), with the loop of `pipelines.null_check` but without its refit: `null_check` refits each spec on a
symmetrization of the window, whose Marchenko-Pastur count yields 10 factor channels on d3_239 instead of 11, which would
leave 52 controls instead of the 54 of the GO (found by the first quick run, before any primary draw). Key lineage:
group key G = `[12, crc32("<label>|j2i|<dataset>|<H>")]`; P3-C channel k, replicate r: window start and day signs from
SeedSequence(G + [2, k, r]) (`pipelines._null_block`), tie coins from SeedSequence(G + [2, k, r, 7])
(`pipelines._coins`); P1-C asset j: G + [3, j, r] and G + [3, j, r, 7]. No entropy tuple is shared between two
replicates or two controls; the panel and the frozen basis are shared but deterministic. Under Lemma 2 each replicate's
bits are i.i.d. Bernoulli(1/2) given the panel, the basis and the window start, so each alarm indicator is
Bernoulli(level) whatever the shared quantities, and the 54 counts are independent Binomial(2000, level) under
exactness, up to the usual assumption that SeedSequence streams of distinct entropy are independent. The joint
probability 0.813 is therefore a model computation under exactness, not a measured quantity; the expected number of
false FAILs is 1.65.

## C-e1-predictions — design predictions on D6 (2026-10-28)

Predicted delays use the injected drift: I_x = 1/2 Delta' Sigma^-1 Delta (Ledoit-Wolf calib sigma), never called the
exact KL of D6; channel energies in the frozen P3 basis, a_max, and the sign efficiency e = 4 f(0)^2 by a Gaussian
kernel with Silverman's bandwidth on the calib rows. The smoothing biases e downward by the factor 1 / (1 + h^2) under
normality (about 7 % at 941 days). Predictions sit next to measurements only when both cells are censored at most 5 %;
otherwise `not_directly_interpretable`.

## C-e1-local-helpers — local delay helpers (2026-10-28)

The delay and interval helpers of E1 (`restricted`, `delay_summary`, `wilson`, `coin_bits`) mirror those of E10 with
the same formulas; their move to `jepadrift/` waits for the merges of streams 12, 13 and 23.

## C-e1-f2-chars — characteristics of the injected F2 (2026-10-28)

F2 injected in arms A, B and G uses the four continuous causal characteristics `c_beta_252`, `c_vol_63`, `c_mom_12_1`
and `c_rev_21` (Q10), not the 15 columns of `load_chars_tensor`: D4 has no GICS, the static GICS is not point-in-time
(C-D3-gics-static), and P4/P5 see these columns only. NaN are read as 0 and counted (`c_nan_imputed`). Arm C keeps the
audit construction (15 columns), labelled retrospective.

## C-worktree-d4 — D4 in stream worktrees (2026-10-23)

Stream 17 (GO Q1). A worktree that needs D4 exposes it without any link under `data/raw/`: the link
`data/raw/eurofidai` fails `test_gitignore_blocks_eurofidai` (`git check-ignore` refuses a path beyond a symbolic
link, `C-worktree-data-raw`), and no stream reads the raw EUROFIDAI exports. `data/derived/d4_eurofidai/` is a real
directory holding one absolute link per derived file of the main tree (`assets.json`, `chars.parquet`, `dates.npy`,
`flags.csv`, `panel.parquet`, `ret_wide.npy`, `splits.yaml`): the `data/derived/d4_eurofidai/` pattern of
`.gitignore` matches that directory, so nothing under it can be staged, and the pre-commit hook still blocks the
path. Nothing is rebuilt and `docs/manifests/d4_manifest.json` is unchanged. The EUROFIDAI tests on real data then
run in the worktree instead of being skipped. Files a stream writes there (the local D4 extraction) stay in that
worktree.

## C-IPCA-design — IPCA representation (2026-10-28)

Stream 17 implements the restricted IPCA x_t = C_t Γ f_t + e_t [Kelly, Pruitt & Su, 2019, Characteristics are
covariances] with these choices (`jepadrift/representations/ipca.py`, `docs/sections/ipca.md`). (1) No intercept
block Γ_α. (2) Two segments instead of one full-sample fit: Γ_k by ALS on the pretrain rows for every candidate k, K
and the whitening on the calib rows. (3) P = 4 characteristics, the rank-transformed `sp500.CONTINUOUS_CHARS`; a NaN
characteristic of an observed cell reads 0 and is counted (`C-inject-F2-nan`); the static GICS dummies enter only the
retrospective sensitivity rows of `k_selection.csv`. (4) Absent returns are never imputed: f_t is regressed on the
assets observed on day t; a day is used iff rank(C̃_t) = P (numpy SVD tolerance), and an unusable day gives z = 0.
(5) ALS starts from the K leading right singular vectors of [y_t / N_t], stops when the projector change is
≤ 1e-10 (`RuntimeError` after 10,000 iterations) and normalizes Γ'Γ = I, (1/T) Σ f f' diagonal decreasing, largest
|entry| of each column positive. (6) Whitening W = M^(-1/2), symmetric root of the uncentred calib second moment of f,
so z(0) = 0 and the odd head stays odd. (7) Option `cash_neutral="constant"`: C and x centred by their observed means
each day, market channel m_t / s_m. P4-C and P4-D reuse the streams, detectors and calibrations of P3-C and P3-D
unchanged.

## C-IPCA-K — K by a cross-sectional held-out R² on calib (2026-10-28)

K* maximizes the uncentred R² of x̃_B predicted by C̃_B Γ f_A, with f_A estimated on the observed assets of one
index-parity fold A only, both directions summed over the used calib days; ties within 1e-12 go to the smallest K;
candidates 1..min(K_max, P). Γ comes from pretrain (65-day embargo), so the split is temporal for Γ and
cross-sectional for f_t: this is not the time-series out-of-sample R² of Kelly, Pruitt & Su. Results
(`results/ipca/k_selection.csv`, `experiments/ipca_k_selection.py`, rows before 2020): target returns, K* = 2 on
`d3_239` (R²_ho 0.0606), 3 on `d3_500` (0.0688), 2 on D4 (0.0266); target relative returns (cash-neutral), K* = 2,
4 and 2 (0.0825, 0.0875, 0.0278). R² of different targets are not comparable. The retrospective static GICS rows
(P = 15, K_max = 6, D3 only) select K* = 6 = K_max on both panels (0.3147, 0.3119): that selection is censored at the
bound and uses sector labels unknown at the time. The in-sample R² grows with K by construction and selects nothing.
K = P = 4 converges in one ALS iteration (Γ spans R^P). No fold was skipped; D4 excludes 2 pretrain days (N_t = 0).
The selected `d3_239` and `d3_500` states are those of the committed extractions (`55a11b…`, `183a37…`). Every row
inherits `C-D3-beta-denominator` and, on `d3_500` and D4, `C-D3-chars-phantom`: rerun after a data correction.

## C-D3-beta-denominator — faulty denominator of `c_beta_252` (2026-10-28)

In `sp500._compute_chars`, `sx, sy, sxy, sx2, cnt = _rolling_xy_sums(y, mkt, valid, 252)` binds `sx` to the asset sum
Σr, so the denominator is Σm² − (Σr)²/n instead of Σm² − (Σm)²/n (the numerator is right). `eurofidai.build` reuses
the function: D4 is affected too. Per GO Q2, `c_beta_252` is used as is and the correction belongs to another stream.
Audit (`results/ipca/char_audit.csv`, rows before 2020): the faulty formula reproduces the stored ranked
`c_beta_252` bit for bit on `d3_239`, `d3_500` and D4 (`beta_reproduction_mismatch = 0`;
`test_beta_denominator_reproduces_stored`). Against the OLS beta on `d3_239` (pretrain / calib): relative error median
0.0048 / 0.0064, p99 0.146 / 0.220, max 231 / 104; 71.1 % / 75.6 % of the ranks change, by at most 0.636 / 0.707. The
NaN created by the formula equal the negative faulty denominators: 8 / 24 (`d3_239`), 60 / 26 (`d3_500`),
4502 / 2231 (D4). The relative error excludes the cells whose OLS beta is exactly 0 (zero covariance: both formulas
give 0): none on D3, 9487 / 96 on D4 (`beta_ols_zero_cells`); before this exclusion the D4 median, p99 and max were
NaN (0/0).

## C-D3-chars-phantom — characteristics ranked without a return (2026-10-28)

`_compute_chars` ranks a characteristic over every asset where it is finite, in the universe or not that day; the
momentum and reversal sums treat invalid days as zeros and need no minimum count, so assets outside the universe
receive finite values and enter the ranks. Per GO Q9 the ranks are used as is. Counts (`results/ipca/char_audit.csv`,
pretrain / calib): `d3_239`, no phantom cell; `d3_500`, 219,639 / 27,945 phantom cells for `c_mom_12_1` and
`c_rev_21`, none for beta and volatility; D4, phantom cells on the four characteristics (beta 26,704 / 13,118,
volatility 27,733 / 11,430, momentum and reversal 55,889 / 44,896). The largest daily |mean rank of the observed
assets| reaches 0.094 / 0.031 (momentum) and 0.097 / 0.033 (reversal) on `d3_500` and up to 0.189 (reversal, calib)
on D4, against the 1/(2N_t) offset of the rank convention (rank / count − 0.5) on `d3_239` (0.0021 = 1/478). IPCA
estimates on `d3_500` and D4 inherit these ranks.

## C-P4D-null-insample — the D6 null check of P3-D and P4-D re-reads its calibration windows (2026-10-28)

The CLI null check of P4-D on `d3_239` (500 D6 replicates, H = 750, `null_rows = "calib"`;
`results/ipca/runs_P4-D_d3_239_null.json`, `logs/ipca/null_P4-D_d3_239.log`) is FAIL: 0 alarms in 500 against the
`~ 0.05` target (99 % region [0.0249, 0.0751]), λ = 57.464158024122, λ_iid = 12.305, Γ^op = 4.670. Stream 17 stopped
(D3) without tuning. A read-only replay (GO addendum `prompts/GO-stream-17-D3.md`; script `/tmp/s17diag/diag.py`,
SHA-256 `0874e319fca9345daf0dfe63ff4aa21686e87b6fc7beabefd0a58a8fc8a3185e`, output `/tmp/s17diag/diag.jsonl`,
SHA-256 `76e9bf6e23f707d0c2f54da3cf6bcb625c43a8a583ecf573e826788638fe1e3f`, outside the repository) found no
code/artifact mismatch: the spec, the 35 saved state fields, the threshold, the 500 saved starts (175 distinct, all in
[2834, 3025]) and the 500 alarm flags replay exactly, and the 18 checked artifacts, Git status and HEAD were unchanged.
Mechanism, from the code: `_cal_p3d` sets λ on all 941 − 750 + 1 = 192 windows of the calib rows, `null_check` draws
its windows among the same rows, and the D6 signs multiply z_odd only, while z_even = z_odd² is invariant (replayed
max |q_fit − q_raw| = 0). The check therefore re-reads the windows that set its threshold, with no fresh randomness in
the even energy channel. Measured: all 192 windows share one CUSUM peak, P4-D 57.46415799519721 on 2019-01-30
(excursion from 2018-10-05) and P3-D 175.53069329064513 on 2019-01-31 (from 2018-10-02); λ exceeds it by the bisection
tolerance (2.9e-8, 5.6e-8), so no window exceeds λ (0 of 192 for both). This control cannot estimate an
out-of-sample FPR: P4-D's FPR is uncalibrated and P4-D is not a calibrated J4 comparator; the P3-D D6 window
diagnostic is not an out-of-sample FPR estimate either. The result establishes neither the true D3 FPR nor a failure of
IPCA. The FAIL stays recorded; H, α, `ENERGY_DELTA`, `null_rows`, `N_cal`, the thresholds, seeds, windows and
`null_target` are unchanged, and no new null control was run. A future independent control needs a separate written
GO fixing its data source, independence unit, calibration/evaluation split, sample size, target, uncertainty interval
and verdict rule before any result is observed; a synthetic D5 control would certify its own model only. P4-C's
saved null check (fresh D6 signs, analytic thresholds) is unaffected: PASS.

## C-torch-conda-forge — torch from a conda-forge explicit lock in `.venv/torch-cf` (2026-10-29)

The stream 14 prompt asked for a pinned CPU torch; pip cannot install conda-forge artifacts and the shared `.venv` is
not a conda prefix. torch 2.14.1 `cpu_generic_py312_h29917d7_0` and its dependencies come from `conda-torch.lock`, an
`@EXPLICIT` serialization of the validated solve record (65 conda-forge URLs with SHA-256), verified against the
archives with `sha256sum` and against an offline dry-run before an offline `--copy` install into `.venv/torch-cf`.
Project code reaches it through a `PYTHONPATH` shim that appends its site-packages after the venv (numpy, scipy and
pandas still resolve from `.venv`); the parent `.pth` bridge stays deferred while another stream uses `.venv`.
`requirements.txt` and `requirements.lock` are unchanged.

## C-jepa-v2 — CA-T-JEPA v2 design (2026-10-29)

Per the v2 directive imposed by the researcher (stream 14 GO-A, GO-B, GO-B2): the predictor sees only the native
d-dimensional context summary z_ctx (d ∈ {2, 4, 8, 16} fixed before training) and the characteristics of the masked
asset; the PCA-whitened readout of the first design is an ablation, not implemented. Training uses an EMA target
encoder; extraction uses the frozen context encoder on the full present set (Q5 revised). Market neutralization is
visible-only with one frozen factor (PC1 of pretrain, identity weights, ridge λ_f = 1e-3); the market column of z_odd is
f̂(P). Early stopping uses an internal pretrain validation (from 2014-01-01, 65-day embargo); calib is never used for
weights, epoch choice or masks. The representation fits nothing on calib (`CALIB_FREE` in the contract tests). A
real-data checkpoint binds the SHA-256 of its ordered asset IDs; a direct Z-1 call on arrays cannot verify column labels.

## C-jepa-char-group-mask — masking by causal characteristic groups (2026-10-29)

The primary mask is not a published scheme: each present asset gets the code Σ_k 2^k 1{C_k > m_k} over the four
continuous characteristics (16 codes; a tie gives bit 0; any NaN characteristic gives `nochar`), with the medians m_k
estimated on the internal training part of pretrain and frozen in the checkpoint; whole groups are masked in a seeded
random order up to a share drawn in [0.3, 0.5], skipping oversized groups and filling uniformly when groups fall short.
Uniform random masking is a diagnostic. No static GICS sector enters the main variant (`C-D3-gics-static`).

## C-jepa-d3-reader — pretrain rows read from the filtered Parquet row group (2026-10-29)

`data/derived/d3_239/ret_wide.npy` is stored in Fortran order (npy 1.0, float64, (6738, 239)), so a C-order prefix
read is impossible. `experiments/jepa_pretrain.py` reads `ret` and `in_universe` from `panel.parquet` and C from
`chars.parquet`, opening only the row groups that start before 2016-01-01 and refusing any selected row group that
reaches 2020-01-01 (on `d3_239`: row group 0 only; its calib rows are dropped in Arrow before any array, hash or
checkpoint). `ret_wide.npy` is never opened. Gates before training: exact unique date × asset coverage (2,769 pretrain
dates × 239 assets = 661,791 keys in each file), no infinity, no NaN return inside the universe, C-order SHA-256 of the
pretrain returns `3115d872421e2df0dc6d58d9093e4a8703b5b314cfcb4c9f1333f54e086c4830` (equal bit for bit to the
`ret_wide.npy` rows), 8 NaN characteristics, all in `c_beta_252`.

## C-jepa-inherited-chars — CA-T-JEPA inherits the D3 characteristic defects (2026-10-29)

`c_beta_252` enters both the CA-T-JEPA tokens and its group dictionary, so every `d3_239` checkpoint inherits
`C-D3-beta-denominator` (used as is, not corrected); `C-D3-chars-phantom` reports no phantom cell on `d3_239` but
applies to `d3_500` and D4. Stream 14 real-data smokes (200 days, 2 epochs) establish engineering feasibility only.
P4-D and any bootstrap FPR reading of a P5-D even head on `d3_239` with H = 750 stay outside calibrated J4 comparisons
(`C-P4D-null-insample`).

## C-e3-design — E3 design: strict real window, E1 tickers, scope, shared draws (2026-10-28)

Real rows are the pre-monitor rows dated 2005-01-04..2019-12-31. Rows before 2005-01-04 are excluded only as declared
in `EXCLUDED_DAYS` (none on d2_us97; 2005-01-03 on d3_239), counted in the run log; any other early row raises,
then `check_window` raises on any row outside the window, so nothing is truncated silently. Both panels keep 3,774
rows and 941 calib days. The P1 readings use the five J2 (i) titles of E1, `pipelines.composition_for(5, N)`: d2_us97
[24, 71, 56, 46, 75] = COST, SHW, SO, MDLZ, PSA and d3_239 [60, 177, 141, 116, 184] = CASY, KEY, GPC, ERIE, LRCX,
frozen as literals in `tests/test_e3.py` as in `tests/test_e1.py`. D5 covers the univariate P1 readings, the overshoot
and the encoders (`sim.py` unchanged: t7 paths by `sim.Garch`, Gaussian paths by `garch_panel(nu=None)`). P3-C, P3-D
and P3-CS run in factor mode; D6 fits fix K at the raw MP edge (5, 10), as E10. The mixture cell waits for the Holm gate
of stream 12. Every local CUSUM restarts at S_0 = 0 at the start of its window or path (tests against the scalar
Article B ports, prefix invariance, non-vacuity); E3 imports only `symmetrize` from `injection` and every record carries
family H0. Cells share draws (fit symmetrizations and panels, P1-C replicates across tickers and arms, D5 paths across
H, ARL0 paths across gamma and types, overshoot paths across statistics, encoder draws across L): intervals and regions
are marginal, and counts over cells are descriptive, without binomial law, p-value or joint probability under
independence; only the expectation by linearity and the union bound, valid under any dependence, are reported.
`wilson` moved verbatim from E10 to `jepadrift/stats/intervals.py` (AST identity with `c284823`, `tests/test_e10.py`
unchanged).

## C-e3-readings — E3 readings, calibration samples and intervals (2026-10-28)

P1-C: exact arm (ties by an independent coin) at the lattice threshold `select_threshold(0.05, H=H)["threshold"]` (9.1
at H = 750, 10.3 at H = 2,000; exact levels 0.0439467 and 0.0456695), and the Article B label arm 1{y > 0} - q_hat
with q_hat from the calib rows of one fit symmetrization (D6) or from the clean days (D5), a reference without
exactness. P1-D on D5: the 941 clean days give mu = mean(r^2), sigma = std(r^2) and Gamma_hat (R01 QMLE); lambda_req
and lambda_iid (global permutation of the monitored energies) are calibrated on 20,000 calibration paths, and the FPR at
lambda_req, lambda_iid * Gamma_hat_r, lambda_iid and 65 * Gamma_hat_r is measured on 20,000 independent evaluation
paths (SeedSequence roles `d5|<background>|cal` and `d5|<background>|eval`), with a Wilson interval (deff = 1) and the
columns `n_cal` and `n_eval`; P1-C on D5 is read on the evaluation paths. Real P1-D (five tickers), P3-D and the raw
placebos calibrate on their own sample or read overlapping windows of one trajectory: `ci_kind = na`, descriptive,
outside any gate. The P2-C bootstrap (R15, H = 750; H_ref + H = 1,250 exceeds the 941 calib days, hence an explicit
`null_rows = pre_monitor`) is calibrated on the fit symmetrization and read on fresh symmetrizations of the same panel:
its Wilson interval is conditional on the panel and on the threshold (`calibrated_conditional`), and 1/n_cal
understates its calibration noise. Encoders: lambda_iid from independent i.i.d. N(0, 1) paths (`n_cal`), FPR on
independent replicates. e-detectors read at gamma_H = H/alpha; the P3-CS (a) e-process at gamma = 1/alpha = 20 by
Ville's inequality is an FPR(H) reading, distinct from the ARL0 gamma = 20. `fpr_threshold` sorts precomputed CUSUM
peaks instead of bisecting (`required_threshold`); both agree to 1e-6 (test). `e3_j2_check.txt` is a secondary
calibration check of prompt 13 item 7 at 20,000 replicates, without J2 verdict: the primary J2 (i) verdict is E1's
(stream 12) at 2,000 replicates.

## C-e3-arl0 — E3 ARL0 of the e-detectors (2026-10-28)

Backgrounds: fair coins (one +-1 coin per monitored column; P3-CS (b) with constant stakes 2 eta0_j), circular D6
(uniform start, rows (s + t) mod n, a fresh Rademacher sign every day, the registry stream built on one unrolled record
so that the detector and the EWMA continue at the seam; base fitted on one symmetrization) and raw starts (descriptive,
censored at the end of the rows). One path of 60 * max(gamma) steps per replicate is read at gamma in {20, 100, 252}
for both types (common random numbers). Restricted mean mu_R = mean of min(T, 60 gamma), SE with deff = 1 and lb99 =
mu_R - 2.326 SE: PASS iff lb99 >= gamma, else INDETERMINATE, never FAIL, since E3 has no valid bound on the tail
E[(T - 60 gamma)+]; the restricted-mean deficit gamma - mu_R and its 99 % interval are descriptive. Tail-free check at
the bounded stopping time sigma = min(T, 60 gamma): E[M_sigma] <= E[sigma] (equality for the SR type). The per-row 99 %
lower bound of mean(M_sigma - sigma) is descriptive: under the exact SR equality it exceeds 0 in 1 % of the rows (one
coin row of 33 SR rows did so in the first --quick run, z = 3.04). A violation is certified only when the Bonferroni
lower bound over the m classified rows, at family-wise level 1 % (union bound, valid under any dependence), is above 0
(`ineq_lb_fw`, `ineq_violated`). This replaces the per-row rule of plan 13 (H14); the change was made after that quick
run and before the full run, and it does not touch any FPR, ARL0 or overshoot reading.

## C-e3-overshoot — E3 overshoot penalty reproduction (2026-10-28)

Primary gate: replicates 0..1,999 of each cell, |ARL0_MC/ref - 1| <= 5 % against the Monte Carlo references of plan v1
(2,587, 889, 1,894, 669, 213, 214), seeds fixed in `configs/e3.yaml` (`seed_labels`) before any run, one full run, no
rerun. The exact i.i.d. ARL0 (Brook-Evans with m = 2,000: 2,553.1 and 1,962.8; lattice: 213.09) differ from the
references by -1.3 % and +3.6 %, the attribution of any i.i.d. FAIL. A censored primary cell is INDETERMINATE unless its
restricted mean already exceeds the band. Under `--quick` the first 200 trajectories are labelled `quick_diagnostic`
and carry no gate; the pre-specified D8 decision uses the first 2,000 trajectories of the full run. SE = sd /
sqrt(n_eff) with n_eff = n / deff and deff = 1 (independent replicates), as for the ARL0 rows. Diagnostics: all 20,000 replicates, Gamma^spec of x, and lambda_req of the
GARCH paths at the exact i.i.d. ARL0 (an upper bound under censoring), hence Gamma^op.

## C-e3-encoders — E3 window encoders (2026-10-28)

z_t = mean of u'x over L days, L in {1 (daily control), 5, 20, 60}; the L - 1 earlier days are an input delay and the
CUSUMs restart at the first monitored day. Backgrounds: D5 i.i.d. N(0, 1) (Gamma_z = L exactly) and the market channel
of SYM-d2_us97. Gamma_z^spec is reported at the default Bartlett bandwidth of the prompt and at 10 L (diagnostic): the
expected value L is reached only with a bandwidth of order L.

## C-e3-sizes — E3 sizes and cost (2026-10-28)

Full run: 20,000 replicates per sign cell and per `null_check` spec, 20,000 D5 calibration paths and 20,000 D5
evaluation paths per background, 20,000 ARL0 paths per structure, 2,000 primary overshoot replicates within 20,000, and
20,000 encoder replicates; `--quick` uses 500 / 500 / 200 / 200 with every real unit. The `--quick` CPU time projects
the full run at about 7.4 CPU hours, under one wall hour at `--jobs 24`: no size reduction is applied. The script
writes the CPU seconds of each block to its run log.

## C-e3-d8-fail — E3 overshoot gate D8 fails on iid/first_order_d1_l3, archived without rerun (2026-10-29)

Observed (established): the single full run of 2026-10-28 (`results/e3/e3_overshoot.csv`, SHA-256 1ca7c3ae..., the
hash recorded in `logs/e3/run.log`) fails the pre-specified primary gate D8 (replicates 0..1,999 of each cell,
|ARL0_MC/ref - 1| <= 0.05 for every cell) on `iid/first_order_d1_l3`, the one-sided strict first-order CUSUM with
delta = 1 and lambda = 3 on i.i.d. N(0, 1) paths: ARL0_MC = 1,994.0665 (SE 43.592, deff = 1, n_eff = 2,000) against the
reference 1,894, relative gap +0.0528334213 > 0.05, with no censored path (T_max = 40,000). It is a FAIL by excess,
not an INDETERMINATE cell, and D8 fails as a whole. The five other primary cells pass, all uncensored: relative gaps
-0.0124 and +0.0349 (i.i.d. first order delta = 0.5 and sign), -0.0367, -0.0382 and -0.0234 (GARCH first order
delta = 0.5, delta = 1 and sign). The plan required a stop before commit on a D8 FAIL (`prompts/STOP-stream-13-D8.md`);
the researcher's archive GO of 2026-10-29 (`prompts/GO-stream-13-archive.md`) lifts only that stop. The result is
committed as a FAIL: no E3 or `--quick` run, new draw, selective rerun, threshold, tolerance or reference change, and
no reinterpretation of the primary gate.

Attribution (plan D8 and section 15; descriptive, it does not change the gate outcome). Established: the reference
1,894 is a Monte Carlo value of plan v1 with unknown seeds and unknown Monte Carlo error; it lies 3.50 % below the
Brook-Evans i.i.d. value 1,962.7935 (m = 2,000), and the band [1,799.3, 1,988.7] leaves that value 25.9 units, 0.59
primary SE, under its upper edge. Plan 13 section 6 put the marginal probability of a FAIL of this cell under correct
code at about 27 % (normal approximation; 0.276 with the measured SE) and bounded the probability of at least one FAIL
among the six cells, whose statistics share paths within a background, by 0.27 <= P <= 0.83. Descriptive: the primary
mean lies +0.72 SE above the Brook-Evans value and +2.30 SE above the reference, and its 95 % interval
[1,908.6, 2,079.5] contains the first and excludes the second; the 20,000-path diagnostic, a superset of the primary
paths and not an independent sample, gives 1,964.2627 (SE 13.93), +0.11 SE from the Brook-Evans value. Hypothesis (not
established): the FAIL combines the Monte Carlo deficit of the reference with a +0.72 SE deviation of the primary
sample. Insufficient evidence: the absence of a defect in the overshoot simulation. `tests/test_e3.py` checks the
overshoot run lengths against the scalar Article B port `strict_cusum` on the same paths and the Brook-Evans values
against the tables; no test compares a Monte Carlo ARL0 with its Brook-Evans value. The GARCH first-order references
(889, 669) have no exact value: their passes are relative to Monte Carlo references of unknown error.

Consequence: E3 does not reproduce the plan v1 overshoot references within the pre-specified tolerance, so the
overshoot table is not a reproduction of plan v1. Replacing the reference by the Brook-Evans value, widening the
tolerance or reading the 20,000-path diagnostic as the gate after seeing the result would reinterpret the primary
gate; none is done. D8 covers the overshoot cells only (`e3_overshoot.csv`); the other E3 files carry their own
classifications.

## C-pca-benchmark-design — conception du runner PCA du stream 28 (2026-10-30)

Écarts de conception par rapport au prompt 28 (`prompts/streams/28_STREAM_PCA_DRIFT_RUNNER.md`), fixés par le plan v2
et le GO (`prompts/plans/plan-28.md`, `prompts/GO-stream-28.md`). Schéma : `docs/sections/pca_drift_benchmark.md`.

**Sorties et interface**
- Répertoires `results/pca_drift_benchmark/{smoke_predictive_v2,full}/`, sept fichiers, `trials.csv` normalisé. Un
  `trials.csv` de plus de 50 Mo reste local et non suivi, son hachage figurant au manifest.
- `--mode smoke|full` remplace `--quick`. Le smoke ne change que les quatre effectifs (40) ; il n'y a pas de `--jobs`.

**Détecteurs**
- Le détecteur de covariance est un scan, `COV_QUADRATIC_VECH_SCAN`, et non le CUSUM additif `COV_QUADRATIC_CUSUM` du
  prompt. Il s'applique au flux vech centré par un rôle de nuisance indépendant (`centering`) : jamais par les
  trajectoires de calibration, ni par le fit, dont la variance du haut du spectre est biaisée.
- Le flux vech n'est pas présumé gaussien isotrope : quasi-vraisemblance calibrée, tous les tau évalués, aucun GLR ni
  fenêtre tronquée.
- Prior fixé ex ante : s2(p) = 2 ln(H/alpha)/(H p).
- L'énergie est mesurée sur l'indice équipondéré (comparateur `ENERGY_INCREASE_CUSUM`), et non par l'énergie P3-D
  (`C-P4D-null-insample`).

**Objectifs et scénarios**
- Objectif moyenne : q plug-in Ledoit-Wolf additif. La KL jointe de population est rapportée à part, sans équivalence
  des optima.
- A est normalisé sous la population (SR projeté de 4, KL marginale 16/504).
- C a des coefficients égaux sur les axes 10..20, avec I = 3 sous Sigma0.
- Le balayage B 15°/45° est différé.

**Sélection et coûts**
- La recherche covariance est exhaustive (nmax <= 20). Chaque sous-ensemble est évalué une fois, par lots de (lot, d, d)
  d'au plus min(20 000, mémoire disponible) sous-ensembles. Les contrôles de durée et de mémoire ont lieu entre tous
  les lots ; un dépassement donne BLOCKED_RESOURCE, jamais une recherche approchée.
- Le coût affine est la corde de M entre d = 1 et d = 20. M reste un substitut fluide, jamais un délai exact.

**Données réelles**
- Le nul réel est D6 pré-2020 (fenêtres chevauchantes, part dans le fit).
- La bibliothèque de stress équipondère [2008-09-15, 2008-11-20] et [2011-07-25, 2011-10-03], sans remplissage.
- La lecture se fait par memmap limité aux lignes antérieures au 2020-01-01.

**Durcissements mesurés de l'avenant P1**
- Encadrement de `mixture_cost` par doublement, avec contrôles de finitude et échec explicite.
- Contrôle de la dimension p = d(d+1)/2 du flux quadratique.
- Plan de graines vérifié avant tout tirage :
  - codes CRC32 distincts sur le vocabulaire fini du run, sinon refus, sans changement de graine ni garantie
    universelle prêtée au CRC32 ;
  - entropies SeedSequence canoniques uniques (mots uint32 complétés par des zéros jusqu'à 4) ;
  - graine dans [0, 2^32).

## C-pca-predictive-rank — seuil par rang prédictif échangeable, schéma /2 (2026-10-30)

**Origine.** Avenant du chercheur `prompts/GO-stream-28-amendment-P0-P1.md` (P0), prioritaire sur la règle du plan v2
§5.4. Le seuil de calibration ne suit plus le budget empirique r = floor(alpha n), mais
r = floor(alpha (n + 1)) - 1, avec alpha décimal exact. Si r < 0, la calibration échoue (InsufficientCalibration,
statut `CALIBRATION_FAILED`, issue explicative), sans seuil ni garantie. À alpha = 0,05, il faut au moins 19 maxima.
Sinon b = sorted(maxima)[n - r - 1] ; le seuil est b en GT et nextafter(b, +inf) en GE (un seul pas). Un seuil non
fini donne `CALIBRATION_FAILED`.

**Garantie et portée.** Sous échangeabilité des n maxima de calibration et du maximum d'une nouvelle trajectoire,
P(max_nouveau > b) <= (r + 1)/(n + 1) <= alpha, les égalités étant conservatrices. La borne vaut 2/41 à n = 40
(r = 1) et 100/2001 à n = 2 000 (r = 99).
- La garantie est marginale (calibration et nouvelle trajectoire), conditionnelle aux choix figés sur le fit et la
  nuisance indépendants.
- Elle n'est ni conditionnelle à un seuil réalisé, ni une propriété d'e-processus : `anytime_valid` reste False.
- Elle s'applique aux trajectoires synthétiques indépendantes (`EXCHANGEABLE_SYNTHETIC_PATH_MAXIMA`). Elle n'est
  pas établie pour les fenêtres historiques D6 chevauchantes (`NOT_ESTABLISHED_HISTORICAL_WINDOWS`,
  `predictive_bound` NA), ni pour une trajectoire réelle.
- Le FPR holdout reste une observation indépendante, rapportée telle quelle, sans ajustement vers 5 %.

**Schéma.** `pca_drift_benchmark/2` remplace /1 pour tout nouvel artefact.
- `calibration.csv` ajoute `threshold_rule`, `predictive_bound` et `guarantee_basis`.
- `calibration_fraction` reste la fréquence empirique des alarmes de calibration.
- Le discriminant des `null_calibration_id` devient `predictive_exchangeable_rank_v2`. Les contrats de
  réutilisation E1/E2 et MIX E3/E2 à k = 20 sont inchangés.

**Résultats et tests antérieurs.**
- Le smoke /1 de `results/pca_drift_benchmark/smoke/` (36,5 s, 0,308 Gio, 358 partitions) précède l'avenant. Il est
  conservé octet pour octet, non scellé, et n'est pas une preuve de la règle prédictive ; aucune cellule /1 n'est
  mêlée aux sorties /2.
- Les petites fixtures de test devenues insuffisantes sont adaptées sans changer alpha : n_cal 8 → 19, n_null réel
  factice 6 → 19. Le test n = 5 à alpha = 0,05, qui acceptait un seuil, attend désormais `CALIBRATION_FAILED`.

## C-pca-covid-retrospective — cohorte rétrospective Covid sans embargo (2026-10-30)

**Pourquoi une cohorte dédiée.** Le découpage standard (calib jusqu'au 2019-12-31, embargo de 65 séances, surveillance
dès le 2020-04-06) rend la fenêtre aiguë Covid [2020-02-24, 2020-03-23] non évaluable
(`NOT_EVALUABLE_STANDARD_SPLIT`). Une cohorte distincte, `cohort_retrospective_covid`, est donc déclarée. Elle est
gelée au 2019-12-31, armée à la première séance >= 2020-01-01, sans embargo, de portée
`REAL_RETROSPECTIVE_EXPLORATORY`, avec des identifiants disjoints de la cohorte standard.

**Règles R1–R5.**
- R1 : surveillance continue ; chaque alarme est enregistrée, avec redémarrage (S = 0) le lendemain.
- R2 : les alarmes antérieures à l'onset sont conservées et ne comptent jamais comme détections.
- R3 : la détection est la première alarme dans [onset, fin] ; sans alarme, la fenêtre est censurée.
- R4 : lecture H = 250 séparée après l'onset ; `PATH_TOO_SHORT` si la trajectoire est trop courte.
- R5 : une seule trajectoire, donc ni intervalle ni FPR, et aucune garantie prédictive (`C-pca-predictive-rank`).

**Statut avant J4.** Les deux cohortes restent bloquées (`BLOCKED_PRE_J4`), faute de `configs/FROZEN.json` (stream
21). Elles ne lisent aucun rendement postérieur au 2019-12-31 ; leurs lignes sont émises avec des métriques NA. Il
s'agit d'un diagnostic exploratoire, jamais d'un test confirmatoire.

## C-pca-tables-design — conception de l'assembleur de tableaux du stream 29 (2026-10-31)

**Pourquoi.** L'assembleur `experiments/pca_drift_tables.py` lit un artefact `/2` scellé de
`results/pca_drift_benchmark/smoke_predictive_v2_closeout/` et produit les tableaux `Tableau_PCA_1/2/3` sans jamais
relancer le runner, lire un rendement réel, recalculer un RMST/FPR ou réajuster une PCA. Les écarts retenus :

- **H1** : `--input-dir` est obligatoire et désigne un répertoire de run contenant `manifest.json` ; `--output-dir`
  vaut par défaut `results/pca_drift_benchmark/tables/<basename(input-dir)>/`.
- **H2** : import en lecture seule `from experiments import pca_drift_benchmark as pdb` (pas de déplacement de code
  vers `jepadrift/`, qui modifierait le `code_hash` et le `run_fingerprint` de la preuve /2).
- **H3** : q_k moyenne = recette vérifiée `pdb.q_plugin(beta_nonzero, lambda_lw[:nmax])` (contrôle L18 bloquant :
  `sum(q[S]) == I_plugin_lw` à l'égalité exacte et `rank_order` exact) ; ce n'est pas le KL joint de population,
  affiché à part sans équivalence d'optima.
- **H4** : q_k^cov par axe reste NA (`NOT_EXPORTED_SCHEMA_2`) ; la colonne voisine affiche le cumul source
  `I_cov_marginal_sum` (diagnostic, jamais le KL joint) ; aucune révision /3 du runner.
- **H6** : la ligne énergie E1 (k, S, d NA) ne figure pas dans le Tableau 1 ; elle apparaît dans le Tableau 3 (copie
  E3) et dans les compteurs de validation.
- **H7** : les lignes (1) et (2) « oracle q » de la rotation B sont des lignes explicites `UNSUPPORTED`, sans
  métrique, de lignée `RULE`.
- **H8** : types d'information affichés : `MEAN_GAUSSIAN_PROXY` (q plug-in LW, deux fonds), `MEAN_GAUSSIAN_EXACT`
  (seulement `I_pop_joint` sur fond gaussien), `COV_GAUSSIAN_MARGINAL_PROXY` ; l'`info_kind` du runner est recopié
  tel quel dans sa colonne de provenance.
- **H10** : les 7 fichiers du run, `trials.csv` compris, sont toujours obligatoires sur disque avec un SHA-256 égal
  au manifest (`TRIALS_LOCAL_ONLY` = non suivi par Git, pas dispensé) ; `--strict` ajoute seulement le recalcul
  `pdb.identity_block(config, inputs) == manifest.identity`.
- **H11** : pas de Parquet ; forme longue et lignée dans `table_lineage.csv`.
- **H14** : horizon H = 250 imposé partout (manifest, agrégats, calibrations) ; sinon refus
  `HORIZON_INCOMPATIBLE`. Aucune conversion ni libellé variable.
- **H15** : sous le schéma /2, toute ligne `REAL_EVENT_PATH` n'est admise qu'à l'état NOT_EXECUTED avec tous ses
  champs empiriques et R1–R5 à NA, quel que soit `pre_j4.frozen_json_present` ; les deux cohortes Covid restent
  distinctes (identifiants de sélection/métrique/split/calibration disjoints ; les empreintes de contenu peuvent
  être égales) et bloquées.
- **Libellé « substitut fluide »** : M(d, γ_M) est un substitut fluide de mélange, jamais un délai exact, RMST ou
  ARL0 ; en covariance, V = I_cov_joint / coût est un substitut heuristique (`COV_HEURISTIC_SURROGATE`), I_cov_joint
  n'est pas additif et le classement marginal n'est pas l'oracle covariance.

**Conséquence.** Les tableaux du smoke (N = 239, H = 250, 40 trajectoires par rôle) sont présentés avec leur statut
(bannière `SMOKE_NO_CLAIMS`) et ne fondent aucune conclusion à n = 2000 ni aucune évaluation réelle post-2019. Le
contrat de sortie est `pca_drift_tables/1` (`docs/sections/pca_drift_tables.md`) : `row_id`/`block_id`, lignée par
cellule, manifest et `verify_output_dir(path)` pour les streams 30 et 31.

## C-pca-tables-audit1 — corrections ciblées après l'audit 1 du stream 29 (2026-10-31)

**Pourquoi.** L'audit indépendant `docs/audits/stream-29-implementation-review.md` (verdict WITH_FIXES) a reproduit 13
défauts du premier candidat malgré 45 tests verts. La correction a été faite dans le périmètre du plan, sans
re-architecture ni nouveau plan, avec un test de régression RED par défaut puis le correctif minimal (75 tests au
total). Aucun run, simulation, recalibration, refit PCA ou lecture de rendements réels n'a été effectué ; les fixtures
full/n=1/D6 sont factices et en mémoire.

- **Inventaire des essais** : l'ensemble attendu des groupes d'essais est exactement les calibrations OK (rôle
  `calibration`, effectif `n_cal`) plus les agrégats ALT/HOLDOUT OK (rôles `alternative`/`holdout_null`, effectif `n`) ;
  tout groupe attendu absent est refusé (`TRIALS_GROUP_MISSING`), y compris `trials.csv` vide ; rôle erroné ou orphelin
  refusé (`TRIALS_COUNT_MISMATCH`/`ORPHAN_TRIALS`).
- **Coût affine** : T3 affiche désormais `M_cost` (coût fluide de mélange), `C_affine` (corde affine) et
  `V_denominator` (colonne de coût qui divise I dans le `V_star` source) ; V n'est jamais recalculé. Exemple gaussien C
  à k = 20 : I = 1,5890738650928768, M = 2,0649289783052449, C = 1,9023780573443245, V = 0,83530918523691711 = I/C.
  Le diagnostic marginal covariance (D3) conserve à côté la quantité jointe `I_cov_joint` du même S.
- **Mode réel** : les en-têtes rendent le `run_mode` effectif et chaque effectif de rôle ; le texte « smoke » /
  « complet prévu, non exécuté » n'apparaît qu'en mode smoke.
- **Échec de calibration** : contrôle dans les deux directions (les lignes/agrégats en échec doivent référencer une
  calibration en échec) ; l'exception D6 réelle documentée est conservée : une calibration D6 réelle en échec ne
  requiert pas la cascade synthétique et les lignes réelles bloquées gardent leur statut du runner.
- **Horizon** : H doit être présent et exactement 250 (manifest, agrégats ALT/HOLDOUT/REAL, calibrations) ; une valeur
  fractionnaire (250,5) ou un NA est refusé.
- **Provenance** : les identifiants (`metric_id`, `selection_id`, sous-ensembles) restent renseignés quand la source
  les contient, y compris sur les 60 lignes réelles bloquées de T2 ; la provenance de calibration D6 (n_cal, règle de
  seuil, base de garantie) n'est plus effacée par l'absence de métrique holdout.
- **Filtres** : `--dataset/--scenario/--detector-family` s'appliquent à chaque ligne de chaque sortie, au
  sous-tableau T3R et à la lignée.
- **Identité stricte** : `--strict` recalcule `pdb.identity_block` depuis la config et l'ensemble d'entrées
  **déclarés** par l'artefact (avec contrôle de chemin relatif et de hash), au lieu de recharger la config par défaut ;
  les artefacts custom légitimes sont acceptés, la dérive refusée.
- **Lignée** : une seule ligne de provenance par cellule (les 40 doublons de la copie T3 ligne (2) supprimés) ;
  les chemins MANIFEST sont des chemins exacts résolubles (plus d'ellipse) ; `validate_lineage` vérifie unicité,
  complétude et résolution de chaque pointeur SOURCE/MANIFEST.
- **Fingerprint** : `tables_fingerprint` hache désormais l'objet `input` **complet** du manifest (chemin, empreinte
  de run, schéma, mode, SHA-256 des 7 fichiers) ; la recette est documentée et recomputable depuis le manifest seul.
- **Markdown** : ordre des colonnes principales de T3 conforme au plan (RMST250, puis d*, puis FPR250) ; les
  intervalles de FPR holdout de T1 utilisent les vraies bornes source `fpr_lo`/`fpr_hi`.
- **Parsing contrôlé** : les hash des fichiers sont vérifiés avant tout parsing numérique ; un CSV bien hashé mais
  malformé est refusé proprement (`CSV_PARSE_FAILED`, exit 2).
- **n = 1** : SD/SEM/intervalles et `deff`/`n_eff` sont des champs optionnels (NA légitimes à n = 1, jamais non
  finis) ; les mesures core (rmst, det_rate, censored_share, alarms, n, fpr…) restent exigées finies.

**Conséquence.** Le contrat `pca_drift_tables/1` est mis à jour en conséquence (colonnes finales de T3, recette de
fingerprint, règles de lignée, codes de refus, rendu des en-têtes selon le mode) pour le futur consommateur 30 ; aucun
fichier du stream 30 ni le runner n'a été modifié.

## C-pca-tables-rereview — trois corrections restantes après la re-revue du stream 29 (2026-10-31)

**Pourquoi.** La re-revue indépendante `docs/audits/stream-29-implementation-rereview.md` (verdict WITH_FIXES, 75
tests verts) a retenu trois écarts fonctionnels plus la conformité mécanique de style. Correction ciblée dans le
périmètre du plan (`prompts/REPAIR-stream-29-vibe-audit2.md`), sans toucher au runner ni à son producteur : 10 tests
de régression ajoutés, chacun RED réellement exécuté avant le correctif minimal puis GREEN (85 tests au total,
`tests/test_pca_drift_tables.py`). Aucun run, simulation, recalibration ou lecture de rendement réel ; les fixtures
dates/n=1 sont factices.

- **Dates /2** : `fit_first_day` et `fit_last_day` de spectra sont des champs textuels de dates déclarés par le
  schéma /2 (fenêtres pré-2020 possibles) ; un CSV de métadonnées factices portant `2016-04-07`/`2019-12-31` est
  accepté en lecture (`read_run_csv` et `load_run`). La détection des véritables colonnes numériques corrompues
  reste active : un texte dans une colonne numérique -> `CSV_PARSE_FAILED` (exit 2).
- **Finitude selon effectif** : pour ALT et HOLDOUT exécutés, `deff`/`n_eff` restent présents et finis à tout
  effectif (le producteur `_rmst_fields` donne `deff` = 1, `n_eff` = n et des bornes de Wilson définies, même à n = 1,
  idem pour le holdout) ; seuls `rmst_sd`, `rmst_se`, `rmst_lo`, `rmst_hi` sont indéfinis à n = 1 (NA) et exigés
  finis à n > 1 ; aucun champ n'est jamais non fini. La fixture n = 1 qui supprimait abusivement
  `deff`/`n_eff`/`det_lo`/`det_hi` est corrigée ; des refus de champs applicables manquants (`NON_FINITE_METRIC`)
  sont ajoutés aux effectifs 1 et > 1, ainsi que le positif n = 1 avec seulement les quatre champs réellement
  indéfinis à NA. Mesures source conservées telles quelles ; aucun nouvel estimateur de SEM/CI.
- **Filtres/lignée** : aucun `put()` de provenance pour une ligne écartée par le filtre (dans T3, le filtre
  `--detector-family` est appliqué avant toute émission de lignée) ; `validate_lineage` exige désormais l'égalité
  exacte des ensembles de clés `(table, row_id, column)` des cellules exportées (T1/T2/T3/T3R) et des lignes de
  lignée : manquants -> `LINEAGE_INCOMPLETE`, doublons -> `LINEAGE_DUPLICATE`, supplémentaires -> `LINEAGE_ORPHAN`.
  Régressions COV (8 clés orphelines avant la correction) et ENERGY (56 avant), plus une entrée orpheline injectée.
  Tous les autres pointeurs SOURCE/MANIFEST, source hashes et fingerprints restent vérifiés.
- **Style mécanique** : commentaires de section ordinaires supprimés des fichiers Python possédés du stream 29
  (seuls les `# ponytail:` sont permis) et docstrings publiques réduites à une ligne, sans test dédié.

**Conséquence.** Contrat `pca_drift_tables/1` mis à jour (champs textuels de dates, règle de finitude selon
l'effectif, code `LINEAGE_ORPHAN`, égalité exacte lignée, filtres avant émission de provenance). Deux rendus neufs
`--strict` (primaire `results/pca_drift_benchmark/tables/smoke_predictive_v2_closeout/`, répétition
`logs/pca_drift_tables/repeat/`) : les neuf fichiers sont identiques octet par octet entre les deux répertoires,
`tables_fingerprint` `8c6524e3f294fd5c7a693bbc44fe666b6de8da4ccb8ece16b698f5ba8572e2f1` recomputé indépendamment
depuis les champs du manifest ; lignée 25 888 clés = 25 888 cellules exportées ; tableaux 180/220/44 lignes,
48/65/58 colonnes. Les sept fichiers d'entrée du runner, le runner, sa configuration et les archives
audit1/audit-fix1 restent intacts ; aucun fichier d'un autre stream n'est modifié.

## C-pca-figures-design — conception du traceur de figures du stream 30 (2026-10-31)

**Pourquoi.** `experiments/figures/plot_figure_1.py` lit un artefact `/2` scellé et ses tableaux
`pca_drift_tables/1` et produit `Figure_1_mean`, `Figure_1_cov`, `Figure_1_mean_t7` (SVG + PDF + PNG + CSV source +
légende) sans jamais relancer le runner ni l'assembleur, relire un rendement réel ou recalculer une cellule tracée :
chaque cellule est résolue par `table_lineage.csv` en un pointeur `SOURCE` du runner et comparée bit à bit (texte
`%.17g` du même artefact). Les écarts retenus :

- **H2** : `--tables-dir` est ajouté, avec pour défaut `results/pca_drift_benchmark/tables/<basename(input-dir)>/` ;
  `--output-dir` vaut par défaut `results/pca_drift_benchmark/figures/<basename(input-dir)>/` — le chemin
  `results/…/figures/` du prompt remplace `figures/<stream>/`, et le SVG vient s'ajouter au PNG/PDF.
- **H3** : registre prédéclaré de trois entrées (`mean`, `cov` PRIMARY sur fond gaussien ; `mean_t7` ROBUSTNESS) ;
  `--figure mean` produit `mean` et `mean_t7`. Aucune figure réelle sous le schéma /2 (`D3_239` ou toute cohorte ->
  `REAL_FIGURE_NOT_EXECUTED_SCHEMA_2`) et aucune figure vide (`EMPTY_SERIES`).
- **H4** : les options `--dataset-id/--event-id/--cohort-id/--detector-family/--objective-kind` sont des sélecteurs
  dans le registre, validés contre `pdb.ENUMS` ; hors registre -> `NOT_PREDECLARED`.
- **H5** : tout l'axe droit de la covariance porte l'étiquette `EXPLORATORY HEURISTIC` avec la phrase encadrée
  « mean-mixture M is not a covariance detector cost » ; `V_cov = I_cov_joint/M` avec la table de coût M du manifest
  évaluée à la dimension propre de chaque ligne (`M_cost == costs["M"][d-1]`, V jamais recalculé) ; Σq^cov n'est
  jamais tracé.
- **H6** : incertitude = intervalles marginaux du producteur (`rmst_lo/hi` `NORMAL_DEFF1`, Wilson pour le FPR) ; aucune
  incertitude appariée n'est exportée (recalculer depuis `trials.csv` serait une statistique hors périmètre).
- **H7** : comparabilité FPR calculée par le code (protocole P + chevauchement de Wilson W, filtre descriptif) ;
  marqueur `FPR mismatch` et phrase d'interprétation non interprétable aux k non comparables.
- **H8** : bornes d'axes sans troncature (gauche [0, 100] %, droite [0, max], bas [min(0, min lo), max(250, max hi)]
  plus marge) ; test dédié.
- **H10** : `--strict` ajoute le recalcul `pdb.identity_block(config, inputs) == manifest.identity`,
  `table_manifest.strict == true` et l'égalité des SHA-256 du runner et de `pca_drift_tables.py` avec
  `table_manifest.code`.
- **H11** : l'inspection visuelle n'est jamais écrite dans un fichier déterministe ; `FIGURE_CHECK.md` liste les
  contrôles automatiques en processus et les commandes externes dont les résultats vont dans `logs/` et le wrapup.
- **H13/H14** : format 3,5 × 5,4 in (1050 × 1620 px à 300 dpi), DejaVu Sans livrée avec matplotlib (nom de base et
  SHA-256 de la police dans le manifest, aucun chemin absolu), bannière `SMOKE_NO_CLAIMS` sur chaque page, chaque
  légende et chaque enregistrement du manifest.
- **Lignes longues des légendes** : à 3,5 in de large, la phrase « model-based, not observed detection speed » et le
  bloc textuel sont conservés sur une seule ligne quand c'est possible (légende du panneau V, ancrée dynamiquement
  dans le cadre) et wrappés sinon ; les contrôles de cadre portent sur les étendues rendues.
- **Mise en page** (corrigée deux fois après inspection visuelle) : deux panneaux verticaux empilés avec x partagé,
  le panneau haut en axe Y double pleine largeur (`ax_v = ax_cpv.twinx()`, CPV en bleu à gauche, V à droite), au lieu
  d'une grille 2×2 étroite ; à la place de `constrained_layout` (qui échoue à réserver les légendes sous les axes à
  3,5 in sous matplotlib 3.11), des marges de grille explicites (`left=0.21, right=0.815, bottom=0.36, top=0.91,
  hspace=0.55`) ; une seule légende fusionnée CPV+V dans l'espace inter-panneaux ; poignées de la légende RMST prises
  sur les `ErrorbarContainer` retournés par `_errbar` (et non sur `ax_r.get_lines()`, qui les manque) ; légende du
  panneau bas ancrée sous le label X (`bbox_to_anchor=(0.5, -0.28)`, `labelpad=2`) ; bloc textuel en `fig.text` ancré
  en bas (6 pt), avec la phrase H5 complète sur une ligne ; annotation CPV90 en haut à droite du panneau plein ;
  encadré H5 wrappé en bas à gauche du panneau haut (`(0.04, 0.08)`, wrap 24), hors de contact avec l'axe et les
  graduations ; marge haute de l'axe V à `vmax * 1.20` pour séparer la courbe de l'annotation CPV90. `render_checks`
  vérifie en processus l'absence de chevauchement légende/axes, légende/label-X et texte-figure/légende, en plus du
  cadre, de la police >= 6 pt et des bornes ; résultats consignés dans `FIGURE_CHECK.md`.

## C-e4-fixed-info — information gaussienne fixée pour la famille résiduelle E4 (stream 19, 2026-11-12)

**Origine.** GO scientifique conditionnel `prompts/GO-stream-19-e4-science-20261112.md` ; protocole
`docs/audits/stream_19_protocol_proposal_20261112.md` (§3 et §12) ; plan `prompts/plans/plan-19-e4-code-20261112.md`.

**Écart.** Pour la seule famille synthétique `SYNTH_RESIDUAL_ISOTROPIC_FIXED_INFO`, le lot E4 quitte la convention
d'amplitude par actif (C-inject-conv-b). La dérive résiduelle c·u_N, de direction isotrope dans l'orthogonal de 1, porte
une information gaussienne I* constante en N, fixée analytiquement avant tout tirage par ln(gamma_H)/I* = H/40, avec
c = sqrt(2 (1 − rho) I*). La convention (b) reste inchangée pour toutes les autres expériences.

**Portée.** Simulation synthétique uniquement. Sous t7, I* est un proxy gaussien étiqueté `INFO_GAUSS_PROXY_T7`, jamais un
KL t7. I* n'est jamais réajusté sur les effets observés. Code : `experiments/e4_alignment.py` (`i_star`, `drift_scale`,
`residual_direction`), `configs/e4_alignment.yaml` ; témoins : `tests/test_e4_alignment.py`.

## C-e4-eigen-canonical — convention locale des vecteurs propres E4, `eigh_desc` inchangé (2026-11-12)

**Origine.** Arbitrage C du GO scientifique ; plan D2.

**Écart.** `jepadrift.stats.covariance.eigh_desc` (inversion de l'ordre de `numpy.linalg.eigh`, signe par somme
positive) reste inchangé pour tous ses appelants. E4 applique localement, à la base issue de `pdb.fit_basis` :
- une tolérance d'écart de 64·eps_float64·max(1, lambda_max), fixée avant tout tirage ; un bloc d'écart inférieur ou égal
  est refusé sous le statut `EIGENVALUE_TIE_UNRESOLVED`, sans base canonique ni orientation arbitraire ;
- un contrôle d'ordre décroissant stable ;
- un signe fixé par la première coordonnée de valeur absolue maximale.

Les états du registre (W de PCAOrthogonal, U de DegreeZero) sont recopiés avec ces signes. `basis_hash_e4` décrit la
base effectivement utilisée ; `basis_hash_legacy` ne sert qu'à la provenance.

**Portée.** Un refus porte sur la base (fond, N) : SPEC-prefix8, SPEC-full, P3-CS(b) et O-score1 sont refusés, EW et
O-dir restent calculés, et tout contraste dont la grille contient une cellule refusée est `NOT_IDENTIFIED`. Aucune règle
numérique n'identifie statistiquement des axes individuels dans un sous-espace dégénéré.

## C-e4-scalar-calibration — seuil scalaire commun à EW, O-dir et O-score1 (2026-11-12)

**Origine.** Arbitrage B du GO scientifique ; plan D1 et précision 1 de sa « Décision GO intégrée ».

**Écart.** Au lieu d'une calibration par cellule, un seuil unique de rang prédictif est calculé une seule fois sur n_cal
chemins indépendants de signes équitables 2B − 1 (domaine de graines `scalar_cal`). Ces chemins passent au même
e-détecteur CUSUM scalaire (huit mises, même règle de franchissement). Le seuil est gelé puis appliqué au holdout et aux
alternatives des trois méthodes, pour tous les N et les deux fonds. Les trajectoires de calibration, de holdout et
d'alternative sont disjointes.

**Portée.** Hypothèse du Lemme 2 : projection fixée indépendamment du chemin, nul centralement symétrique. Le FPR
holdout reste mesuré séparément par méthode, fond et N ; les trois dictionnaires restent calibrés par cellule.

## C-e4-rank-log — lecture principale par rang prédictif en espace log (2026-11-12)

**Origine.** Plan D4 ; arbitrage Q5 (a) du NO-GO technique v0.

**Écart.** Le registre ne fournit aucune lecture par rang. E4 applique `pdb.rank_threshold` (règle
`predictive_exchangeable_rank_v2`, scellée, ni déplacée ni modifiée) aux maxima des chemins log de l'e-détecteur. La
règle GE fixe le seuil à nextafter(b, +inf) en espace log, sans aller-retour exp/log. Les jours d'alarme suivent un
contrat unique, 1..H ou −1, pour les deux lectures : `predictive_rank`, et `anytime_valid_horizon` (décalage de
`first_alarm` plus un).

**Portée.** Garantie marginale de rang prédictif ; la lecture par rang n'est jamais étiquetée anytime-valid.

## C-e4-registry-adapter — adaptateur local au lieu de `run_pipeline` (2026-11-12)

**Origine.** Plan D3 ; groupe 7 du NO-GO technique v0.

**Écart.** La règle du projet veut que les expériences appellent `pipelines.run_pipeline` avec un état ajusté sans
dérive. E4 ne l'appelle pas : ses lignes portent `reading="anytime-valid"` et n'exposent pas le chemin log nécessaire à
la lecture par rang. E4 réutilise `fit_pipeline` sur des lignes de fit sans dérive, les constructeurs de flux du registre
(`PIPELINES[p][1]`) et les noyaux `eprocess` de `PIPELINES[p][2]`.

**Garde-fous.**
- Le registre partagé n'est pas modifié et aucun runner générique n'est ajouté.
- Un test exige l'égalité binaire des décalages `first_alarm(kernel_log_path(spec, x)) == PIPELINES[p][2](spec, state,
  x)` pour SPEC-full, SPEC-prefix8 et P3-CS(b).
- Les labels de lecture restent distincts.

## C-e4-production-blocks — blocs de réplicats, barrière globale des seuils et writer imbriqué (2026-11-13)

**Origine.** Plan canonique `prompts/plans/plan-19-e4-production-20261112.md` (§3, §4, §6) et précisions 3, 4, 5, 6 et
9 de sa « Décision GO intégrée » ; GO technique `prompts/GO-stream-19-e4-production-20261112.md`.

**Écart.** Le prototype calcule chaque cellule d'un seul tenant (`_cell`, `run_cells`) et garde toutes les lignes en
mémoire. `experiments/e4_production.py` réexécute les mêmes noyaux du prototype, importé sans modification, par blocs de
réplicats [s, min(s + bloc, n)) aux indices globaux, avec la configuration complète et les clés de graines inchangées.
- Le fit nul est reconstruit dans chaque bloc et confronté aux empreintes de sa partition `fit`.
- La partition globale `thresholds` gèle tous les seuils, à partir des maxima rangés par réplicat, avant toute
  simulation de holdout ou d'alternative.
- Le writer local `run_production_partition` inventorie les fichiers imbriqués. Le writer plat du prototype ne gère pas
  les sous-répertoires de la fusion.
- La campagne est sérielle, sans worker, sous limite CPU native de 1700 s (souple) et 1750 s (dure).

**Garde-fous.**
- Sur fixtures, les octets des tables et de l'analyse sont identiques à ceux du prototype et invariants à la taille et
  à l'ordre des blocs ainsi qu'à trois processus.
- Un bloc absent, chevauchant ou étranger est un travail incomplet (code 5), jamais une cellule `NOT_IDENTIFIED` ni une
  alarme fabriquée.
- Toute phase productrice scientifique est refusée sans activation dont les preuves sont revérifiées (code 3).

## C-e4-production-storage — fragments FAIR compressés par cellule et lignage publié (2026-11-13)

**Origine.** Plan canonique (§5, §9) et précisions 1, 2, 5, 7 et 8 de sa « Décision GO intégrée ».

**Écart.** Au lieu d'un CSV par table, les tables longues (essais, diagnostics, axes J_k, maxima de calibration) sont
publiées en fragments gzip par cellule, sans nom ni horodatage dans l'en-tête gzip.
- Les octets décompressés sont ceux de `save_fair_csv`. Le SHA-256 canonique porte sur ces octets.
- `sha256_whole` porte sur « un en-tête + les corps » ; il est égal au SHA-256 du CSV unique du prototype.
- Les axes J_k sont fusionnés ligne à ligne en flux : leurs corps, produits par `save_fair_csv` dans les blocs, sont
  concaténés sans être rechargés ni réécrits.
- Les blocs restent dans la racine de travail ignorée par Git. La publication contient les fragments, `lineage.json`
  (enregistrements des partitions productrices et correspondance bloc → fragment), les petites charges utiles
  scalaire, fit et seuils telles quelles, le registre des tentatives et, en full, l'activation et ses reçus.

**Portée.** Un fichier publié de plus de 45 Mio est refusé. Les volumes, l'empreinte disque et les objets Git restent
des ESTIMATE jusqu'au pilote technique.

**Complément du 13 novembre 2026 (réception Codex, corrections R1–R7).** Annexe
`prompts/plans/plan-19-e4-production-corrections-20261113.md`. Ce complément s'applique aux deux entrées ci-dessus sans
en réécrire le texte.
- C-e4-production-blocks :
  - la boucle hôte du §9 devient un seul script, `tools/run_e4_production.sh`, testé avec un producteur stub. Il exige
    un K décimal, lance au plus K + 1 `next`, sort en code 9 si la borne est épuisée et ne réussit qu'après 10, `verify`
    et `publish` ;
  - chaque invocation full prévue porte une borne de contrôle déclarée, qui couvre la revérification des preuves, les
    coûts restants et la lecture du registre. Avant l'activation, une mesure sur preuve candidate technique, au volume
    de registre projeté, confirme cette borne ; aucune activation n'est écrite ni aucune partition science produite ;
  - la séquence scalaire comprend une production (partition `scalar_cal`) et deux audits (publication et audit
    autonome) ;
  - l'activation exige que le CPU mesuré jusqu'à elle, plus la projection et la réserve, reste sous 86 400 s.
- C-e4-production-storage :
  - l'audit autonome recalcule l'identité depuis son corps canonique. Il contrôle le mode, le domaine, le plan de
    graines et les sources, et réconcilie le plan, le manifeste, le lignage et les enregistrements producteurs ;
  - une publication full porte exactement quatre reçus, dont les faits normalisés se vérifient sans les journaux bruts ;
  - le rapport du pilote est un ensemble fermé, décrit par un manifeste. Il contient le registre des tentatives sans
    perte, les coûts par source et par étape, et les volumes mesurés, séparés des volumes prévisionnels ;
  - les coûts mesurés hors registre sont importés avec leur provenance SHA-256 ; aucun coût inconnu n'est mis à zéro.

## C-legacy-global-check-scope — portée des anciens tests globaux et frontière pré-2020 (2026-11-13)

**Origine.** Revue du plan 27-F2, puis audit ciblé des sources et du journal R0009. Trace détaillée :
`docs/audits/legacy_global_checks_data_scope_20261113.md`.

**Établi.** R0009 a exécuté `make check` sans exclusion de D3 : 37 puis 1 308 PASS, cinq seuls skips D4.
La suite historique comprend des tests d'intégration de données réelles. `test_data_d3.py` vérifie explicitement
l'univers en 2020, la reconstruction du panel complet et un profil incluant monitor/2022–2024. La liste de douze
fichiers issue d'un grep n'est pas douze violations prouvées : `test_e4_alignment.py` est synthétique et intercepte
les lecteurs. Les indices absolus 4000/4250 de `test_chars.py` ne prouvent pas des dates 2020+ ; ses sélections sont
pré-2020, mais ses chargeurs lisent des fichiers complets avant filtrage.

**Correction de portée.** L'affirmation initiale « aucune donnée réelle » était trop large pour toute la vérification.
Elle s'applique aux tests spécifiques E4, aux pilotes P1/P2 et au producteur scientifique E4 ; elle ne s'applique pas
au contrôle global historique. Un PASS global n'est pas une preuve de frontière d'I/O pré-2020.

**Limite et suite.** Les futurs contrôles concernés restent bloqués avant intégration tant que leur traitement
conforme n'est pas établi, sans saut silencieux ni dérogation implicite par délégation à Codex. L'exception existante
de reproduction d'identité Article B est distinguée des autres calculs. Aucun résultat de test n'autorise une
nouvelle lecture réelle ou une adaptation scientifique.

**Portée E4.** Son chemin scientifique demeure entièrement synthétique, avec sources/configuration figées avant
R0009 et aucun choix scientifique modifié à partir de ces contrôles. La campagne synthétique autorisée continue.
Cette entrée ne modifie aucun noyau, graine, calibration, scellé ou feuille d'activation et ne signale pas un échec
de reproduction E4. Elle ne règle pas les deux arbitrages F2 encore ouverts.

**Autorisation ultérieure du chercheur (13 novembre).** Réponse explicite « Autorisations accordées pour toutes
tes questions. Vérifie le stream 27 en particulier. » Consignée dans
`prompts/GO-legacy-global-check-access-20261113.md`. La baseline locale et son hook sont désormais autorisés pour
intégrité/non-régression dans le périmètre limité demandé, périodes complètes comprises. Les constats historiques
restent tracés. Les nouvelles vérifications attendent le créneau sérialisé après E4 ; aucune fenêtre scientifique,
donnée privée ou activation J4 n'est ajoutée. La configuration F2 reste à préciser entre les alternatives proposées.

## C-E6-phase1 — E6 phase 1: in-sample D6, external D5 control, readings of P1-D and P3-D (2026-10-22)

Stream 23 (`experiments/e6_second_order.py`; GO `prompts/GO-stream-23.md`, plan `prompts/plans/plan-23.md`).

(a) **D6 is in-sample and descriptive.** The energies are even, so one Rademacher sign per day leaves q_t
unchanged bit for bit (`test_energy_streams_invariant_to_day_signs`). D6 therefore uses the raw calib rows of
`d3_239` (941 days, 2016-04-07 to 2019-12-31) with no sign-flip pseudo-sample. Representation, P1-D moments, thresholds
and evaluation share these days. Each window start s is an equivalent counterfactual onset: F4 is injected once from
the first calib day with the matrix M fitted on the clean calib rows, and M does not depend on the onset
(`test_cell_injection_rows_match_per_onset_injection`); F4 and both energy streams act day by day, and the CUSUM
restarts from 0 at s. The window [s, s + H) therefore sees the rows and stream values of a clean injection at s, up
to floating-point rounding.

- The threshold, the smallest λ with FPR(H) ≤ 0.05 over all 692 (H = 250) or 442 (H = 500) windows, is the peak of
  the dominant volatility episode, identical at both H: 36.09 (P1-D), 172.49 (P3-D factor), 182.87 (P3-D full).
- The attained in-sample FPR is 0. The next attainable level is 0.24 to 0.28 at H = 250 and 0.50 to 0.57 at H = 500,
  so 5 % is not attainable.
- Under drift, detections fall in that tie block. P1-D's detection rate equals the next level (0.277, 0.566), and
  all its alarms lie within 7 days of 2019-01-04. P3-D's modal alarm dates lie between 2018-12-24 and 2019-02-07,
  with 75 to 100 % of its alarms within 7 days of them.
- Every D6 drift cell is labelled exploratory. The D6 FPR carries no CI. The D6 G_ADD has `IC=NA` under the
  conservative prespecified reporting criterion of the protocol (plan-23, Q5, approved by the GO): no D6 CI below 10
  blocks of length ≥ H, and the windows hold 2.77 (H = 250) and 0.88 (H = 500) such blocks. The criterion is not a
  general requirement of a block bootstrap or a deff: block-resampling theory [Künsch, 1989; Lahiri, 2003, *Resampling
  Methods for Dependent Data*] sets asymptotic conditions on the block length and the number of blocks, not a minimum
  of 10. ⌊941/H⌋ is not used as an effective size.

(b) **P1-D follows the Article B energy stream.** q_t = (r_t² − μ̂)/σ̂ of the equal-weighted index, with μ̂ = mean(r²)
and σ̂ = std(r²) (ddof 0, R01 l.271–273) on the fit rows. It uses `monitors/cusum.py` and has no `PIPELINES` entry.
σ̂/(√2 μ̂) = 1.76 on the D6 calib and 1.60 on the D5 fit panel.

(c) **D5 is the external control.**
- Thresholds come from 2000 independent calibration panels (seed role 1); FPR and delays are measured on 2000
  disjoint test panels (role 2). Γ_z^op = λ_D5/λ_iid with this final threshold.
- The attained FPR lies in the 99 % region of α for every monitor and both H: 0.048 to 0.0575, all PASS.
- Representation and P1-D moments come from a single fit panel (role 0, 941 days), and the results are conditional on
  it. With the planning probe's fit panel (seeds `[23, 99, …]`), λ_D5 at H = 250 was 88.8 (P1-D), 28.8 (factor K = 10)
  and 4953 (full), against 26.6, 9.86 and 2867 in the delivered run.
- The whitening is out of sample on the test panels: the null mean of q is −1.64 (factor K = 10), −0.59 (K = 1) and
  +3.69 (full) at H = 250. The P3-D stream is not recentred (GO, Q2).
- The D6 in-sample rule, applied to the fit panel, does not transfer to the test panels. Its FPR there is 0 for
  factor K = 10 and K = 1, 0.457 and 0.731 for full, 0.040 and 0.080 for P1-D (H = 250 and 500).

(d) **K on D5.** The Marchenko–Pastur rule gives K = 0 on an equicorrelated panel. Factor mode is therefore run at
K = 10, labelled conditional, and at K = 1 as a sensitivity: the residual is PC2 alone, while the true model has no
residual factor beyond PC1 (GO, Q3).

(e) **Cells.**
- Deformation of PC2–PC4, r ∈ {1.25, 1.5, 2}.
- Rotations θ ∈ {15°, 30°, 45°} of PC2–PC3, the negative control declared before execution: exploratory on D6 (seen
  by the probe) and prespecified on D5.
- Rotations of PC1–PC2 and PC2–PC12, chosen after the D6 probe: exploratory on both backgrounds.
- The information is `meta["info"]` (`I_target=None`), labelled `gaussian_design`. It is joint for a rotation, and
  given per direction only for a deformation. τ_budget = ln(H/α)/I (`floors.evidence_budget`) is a design reference,
  not a bound on the delay of the energy CUSUM.
- The sector-factor deformation is deferred; `injection.py` is unchanged.

(f) **Censoring rules, fixed before execution.**
- A delay lies in [1, H]; a run without alarm is censored.
- RMST_H counts censored runs as H, so it is a lower bound of the ADD once a run is censored.
- G_ADD = RMST_H(P1-D)/RMST_H(P3-D), labelled `exact`, `lower_bound` (P1-D censored only) or `undetermined` (P3-D
  censored).
- The D5 CI is the 95 % paired percentile bootstrap over test panels (B = 2000).
- Unequal attained FPRs, all inside the 99 % region, move G_ADD off 1 on weak drifts. On the PC2–PC3 control, P3-D
  full gives 0.995 [0.991, 0.999] at H = 250 (attained FPR 0.055 against 0.048 for P1-D).

## C-E6-phase1-io — intégration de E6 phase 1 et lecture D6 bornée avant 2020 (stream 23, 2026-11-14)

**Provenance.** Ports historiques `7e4c7a1`, puis `3d0bd20`, matérialisés sans altération des références, puis
réconciliation sur `461f2b13894be2cca954676dc3aab10e0b640a2b` après publication E4. Le préfixe DEVIATIONS de
main et les 66 lignes de C-E6-phase1 ci-dessus sont conservés verbatim. Le worktree historique reste intact.

**Correction I/O.** Le lecteur historique chargeait ret_wide.npy entièrement avant découpage et main hachait
le panneau complet. Le nouveau lecteur refuse tout nom autre que d3_239, date NaT ou >=2020, calendrier non
unidimensionnel/vide/NaT/non strictement croissant, bornes invalides et forme incohérente avant toute copie
de rendements. Il ouvre le panneau en memmap lecture seule, puis copie uniquement la tranche pré-2020 avec
son dtype en ordre C. Le journal hache ces seules lignes consommées ; le hachage du panneau complet est retiré.
dates.npy et splits.yaml restent lus en entier comme métadonnées de calendrier, selon H-cal explicitement reçu.
Ce contrat n'est pas une promesse sur les pages que le système d'exploitation conserve en cache.

**Trois registres.** Source historique `072b7b0c03754b41c8a489359a46de26e3597f208c07f5dd2623e92dd098c750` ;
patch technique `5af91240df658f8ec7e8f45139cf74144ed9c6665d52bc6f8aec67da42902855` ; tests reçus
`39d706c0e11658f47a87283cc7e73a236c68e2919b97af25c9e77576d5ebedfc`. Les empreintes scientifiques attendues
C3 restent celles de l'historique, distinctes des nouvelles identités du code et des lignes réellement lues.
Les noyaux, paramètres, graines, configuration, cohortes, dates, colonnes et wilson restent inchangés.

**Témoins et reproduction.** Quatorze échecs RED observés sur le source historique avant lecture ; quatorze cas
synthétiques GREEN après P-IO ; mutant d'ouverture pleine refusé par les deux témoins C/F ; fichier entier :
27 tests réussis, dont les treize tests historiques conservés. Quick jobs=1 : SHA-256
`874be21275625e7f160a8ee351ee05811f71dc5673107ee7e2f54998b409a1e2`. Full jobs=48 : CSV SHA-256
`4101c867bd3e6bc885d8d03845cda6ac033aa60e02ca94d4d45948166c59d249` et quatre figures exactement conformes
aux références archivées. R6 confirme 3775 x 239 rendements consommés jusqu'au 2019-12-31, dont les 941 lignes
calib [2834,3775) du 2016-04-07 au 2019-12-31. Leur empreinte de traçabilité est
`d18ddc3b541ea3037ae9a817b40bd43ee9568c71e62eeeb095fda8c2bd2a4b6c`. Aucun réglage pour obtenir ces hashes.

**Incident d'enveloppe.** Le premier full atteint la limite agrégée de 8 Gio choisie par Codex : OOM, pas de
sortie scientifique à comparer. STOP conservé ; coût récupéré du scope 280.250667 CPU_s. Amendement technique
distinct : un seul nouvel essai à 64 Gio, jobs=48 et tout paramétrage scientifique inchangés. Cet essai passe en
44.89 s, pic agrégé 14849028096 octets, aucun OOM ; coût GNU time 815.51 CPU_s. Le compteur agrégé préservé
du scope (815.577751 CPU_s, à ce cutoff) chevauche cette mesure : ne pas les additionner. La mémoire agrégée
est distincte du RSS maximal d'un processus. Aucune divergence scientifique ni relance supplémentaire.

**Qualification inchangée.** D6 reste descriptif/in-sample : FPR sans IC, 72 cellules de dérive sans IC G_ADD.
D5 utilise calibrations et tests indépendants, conditionnellement à un unique fit. Les indices E6 sont en base
0, ceux du benchmark PCA en base 1. Pas de Lorden ADD, gain JEPA, P4-D/P5-D, phase 2 ou contribution J4.
Les comparaisons de gains ne sont pas présentées comme ayant des FPR atteints égaux.

**Portée administrative.** Une lecture de transcript JSONL par le worker a utilisé /usr/bin/python3 hors de
l'environnement prescrit, sans import projet ni résultat scientifique. L'écart est conservé ; Codex a imposé
la .venv pour la suite et aucune répétition de calcul scientifique n'a été faite pour cet écart administratif.
La vérification globale de clôture, avec ses accès historiques limités, relève du GO QA distinct ; son résultat
doit être rapporté après exécution, sans être déduit des reproductions ciblées ci-dessus.

## C-pca-info-online-A-integration-deferrals — couverture reçue des noyaux A (2026-11-14)

Le GO A du stream32, SHA-256 `8f9724545e15a0f1fbf2f952e8da74d4d272fd12482945d4810d8098fc380de7`,
active les noyaux et la matrice T1–T22. Il reporte explicitement enB les refus de fit, de schéma et d'orchestration ;
il n'autorise pas explicitement le report intégral de T16, ni ne détaille tous les raccordements T10/T15/T19/T21.
Le bilan A reçoit seulement les noyaux numériques :45tests ciblés passent, sans couverture intégrale T1–T22.
T10 (wrappers et politiques statiques), T15 (prior commun transmis par les politiques), T16 (vrais exports),
T19/T21 (échecs de conception, cohortes indépendantes et taille figée) et les refus T22 d'intégration restent dus.

L'ordonnancement de ces témoins d'intégration enB est un écart explicite à la sortie complète initialement attribuée àA,
en particulier pour T16. Le chercheur l'accepte par `prompts/16_CODEX_GO_STREAM32_B_TDD_REVIEW_20261114.md` :
ces obligations sont transférées à la sortie **bloquante** deB. Le GO A et les réceptions historiques ne sont pas réécrits.
Aucun test n'est supprimé, aucun seuil de test n'est abaissé et aucun résultat scientifique n'est ajusté.
La matrice T1–T68 doit distinguer les noyaux reçus des raccordements non exécutés et des vérifications runtime deC.

La même notification corrige la proposition documentaire vers `docs/sections/pca_info_online.md`, conforme au plan.
L'activation B reste une décision écrite distincte, limitée aux fixtures déterministes ; runtime, smoke, pilote/full,
données réelles, JEPA et producteurs scellés restent hors périmètre. Ce constat ne vaut pas réception deB.

## C-pca-info-online-C4-profile-envelope — plafond du profilage (2026-11-20)

Le YAML scellé du lot B fixe `envelope.jobs_max=8`, tandis que le plan §17 et l’amendement v2.1 §5 demandent un profil à 12 workers. C1–C3 ont utilisé le plafond de 8. Après réception de C3, un YAML dérivé a porté ce seul plafond à 12 pour les quatre profils C4. Sous verrou, `--describe` a confirmé l’égalité du reste du descripteur et du plan de graines. Les paramètres scientifiques et le YAML source conservent leurs empreintes.

Le nouveau design a reçu un GO distinct avant calcul. Les quatre profils ont produit la même réalisation et les mêmes cinq empreintes CSV au sein de ce design. Les deux identités de design, l’empreinte du YAML dérivé et les mesures sont consignées dans les pièces de réception. [GO C4](../prompts/GO-stream-32-C4-20261120.md), [réception du lot C](../prompts/RECEIPT-stream-32-C-20261120.md)

## C-pca-info-online-full-r3-allocation — allocation R3-A et partitions HOLD

Le Full gaussien utilise deux groupes CAL pour le RESIDUAL primaire. Les trois P_CONF reçoivent 10 000 trajectoires CAL et les autres cellules en reçoivent 2 000. Le §10 fixe l’effectif HOLD des P_CONF selon NULL_PLAN, entre 2 000 et 20 000. Les autres cellules restent à 2 000. Les groupes partagent leurs indices préfixes et les contrastes HOLD d’effectifs mixtes utilisent seulement les chemins communs vérifiés. Les bornes Clopper–Pearson et l’inférence confirmatoire conservent leurs effectifs propres.

Les partitions HOLD sont générées et persistées par blocs de 1 000 chemins au plus. Les lecteurs vérifient les indices et le contenu des blocs puis les assemblent en ordre numérique. Le résumé HOLD publie la liste des blocs contribuants et son empreinte de filiation. La limite stricte de 50 Mio s’applique aux NPZ et à la publication du design alloué. Les choix R4 Tango asymptotique et R5 `FIT_CONDITIONAL` fixent la portée à quatre setups gaussiens et au fit 0. La campagne T7 reste fermée. [Amorçage R3–R5](../prompts/amorcage-32-Pilote-Priorite_3_4_revised.md) · [Configuration Full](../configs/pca_info_online_full.yaml)

## C-pca-info-online-gaussian-closeout — clôture du Stream 32 (2026-11-22)

La clôture porte sur le Pilote et le Full gaussiens. Les quatre `NULL_FAILED` non-oracles du Pilote ont bloqué l’ouverture de T7 au §18. Le Pilote conserve ses statuts et sa qualification `PILOT_ONLY`. Le Full autorisé séparément porte sur quatre setups gaussiens au fit 0. H1–H3 sont confirmées aux FPR atteints comparables, et la cellule INFO primaire conserve le statut individuel `NULL_INCONCLUSIVE`. Les décisions, les sorties reçues et les preuves historiques restent inchangées. [Plan §18](../prompts/plans/plan-32.md#18-lots-et-portes) · [Audit du Pilote](../prompts/AUDIT-stream-32-pilot-null-20261120.md) · [Audit du Full](../prompts/AUDIT-stream-32-full-gaussian-20261122.md)

## C-pca-info-online-t7-prospective — extension descriptive Student-t7 (2026-11-22)

Le chercheur approuve explicitement l’extension prospective synthétique Student-t7. Le §18 historique reste fermé et les réalisations, statuts, résultats et autorisations du Pilote et du Full gaussiens sont conservés. Le périmètre T7 couvre `FITTED_LW_T7` à N = 32 et 239 au fit 0, avec `FIT_CONDITIONAL`, sans allocation ni plan nul dimensionné. Les sorties éventuelles portent `PILOT_ONLY` ou `DESCRIPTIVE_NOMINAL`, avec information et coût proxy et conservation des statuts HOLD. Un contraste impliquant un `NULL_FAILED` porte la mention d’analyse `NULL_FAILED — NOT_CLAIMABLE`. Les violations de conception bloquent l’audit ou la réalisation et conservent leur motif. [Amendement approuvé](../prompts/AMENDMENT-stream-32-t7-20261122.md)

Le `T7_TECHNICAL_GO` couvre l’A2 sur fixtures déterministes. La qualification runtime et chacune des campagnes T7 exigent une décision écrite distincte. [Décision A2](../prompts/GO-stream-32-t7-tech-20261122.md)

L’A2 a vérifié sur fixtures les deux modes natifs, le scellement pré-ALT et les reprises sur préfixe durable. Le périmètre synthétique de son premier contrôle a signalé un échec historique lié à l’emplacement des répertoires temporaires de pytest. Le contrôle ciblé a réussi avec une racine distincte, sans changement du producteur. Les tests du lanceur requièrent ses scripts d’exploitation locaux sous `logs/stream-32-t7/`. [Reçu A2](../prompts/RECEIPT-stream-32-t7-tech-A2-20261122.md)

La qualification runtime autorisée séparément a publié deux exécutions `SMOKE_NO_CLAIMS` de même réalisation et de mêmes empreintes FAIR. Une admission interrompue et un arrêt forcé après la reprise du CAL ont exigé une réconciliation écrite. Seules la télémétrie et les mesures de ressources diffèrent entre les inventaires terminaux. Les preuves et les sorties de qualification restent locales. [Reçu de qualification](../prompts/RECEIPT-stream-32-t7-runtime-20261124.md)

Le Pilote autorisé a conservé 39 cellules HOLD validées, 47 indécises et un échec sur l’oracle non déployable. Son unique contraste affecté porte `NULL_FAILED — NOT_CLAIMABLE`. Le Full autorisé a conservé 28 cellules validées, 59 indécises et zéro échec. Les deux publications restent descriptives à fit figé et comptent chacune 240 contrastes et zéro ligne confirmatoire. Les audits indépendants pré-ALT et ALT des deux campagnes ont rendu `PASS`. [Pilote](../prompts/RECEIPT-stream-32-t7-pilot-20261124.md) · [Full](../prompts/RECEIPT-stream-32-t7-full-20261124.md) · [Clôture T7](../prompts/wrapups/wrapup-32-t7.md)

## C-pca-info-online-t7-p1-p4-allocation — extension prospective allouée (2026-11-29)

Le nouveau Full Student-t7 P1+P4 est exclusivement descriptif et conditionnel à l’ajustement 0 de `FITTED_LW_T7` (N = 239, `RESIDUAL`). L’allocation dimensionne HOLD en amont sur NULL_PLAN. Les intervalles de RMST et les trois lectures Tango décrivent les FPR atteints à ce fit. Le calcul utilise des intervalles nominaux sans couverture simultanée. La lecture dite de parité historique reprend la queue 0,05/3 à titre de comparaison descriptive. Une cellule HOLD individuellement validée ne suffit pas à établir l’équivalence des FPR entre deux politiques. Aucun test confirmatoire n’est ouvert pour ce Full. [Mandat Full](../prompts/GO-stream-32-t7-p1-p4-full-20261128.md) · [Rapport scientifique](../prompts/AUDIT-stream-32-t7-p1-p4-full-20261129.md)

La convention B utilise la graine 323201 et des domaines explicites pour les tirages de SETUP, DEV, CAL, NULL_PLAN, HOLD, ALT et bootstrap. Les cohortes d’évaluation sont nouvelles. CAL COMMON et CAL S2_DEV partagent les trajectoires CAL, avec des partitions distinctes. La grille DEV {1, 4, 16, 64} retient le multiplicateur 4 sur DEV seul et produit six cellules effectives, sans alias. NULL_PLAN utilise 2 000 trajectoires indépendantes et fige HOLD à 20 000 par cellule. ALT utilise 2 000 trajectoires partagées par les six cellules de chaque famille. L’information, le coût et la géométrie HEAD gardent leur qualification de proxies gaussiens. Les fréquences de sélection des PC, les dimensions, les changements de sélection et le Jaccard sont empiriques. [Cartographie des cohortes et diagnostics](MAPPING.md#stream-32-allocated-student-t7-p1p4-full) · [Audit pré-ALT](../logs/stream-32-t7-p1-p4/a2/3c-full-audit.pre-alt.json) · [Audit ALT](../logs/stream-32-t7-p1-p4/a2/3c-full-audit.alt.json)

Le chercheur a dispensé par écrit le Pilote. Il a accepté l’absence de mesure d’une reprise native complète à CAL = 10 000, sur la base de la relecture scellée à cette échelle et de la reprise effective du groupe CAL COMMON sur la qualification réduite. Le Full a utilisé deux invocations sous la même enveloppe. La reprise autorisée a conservé les 68 fichiers scientifiques du préfixe. Les reçus Full conservent les deux charges CPU et le budget résiduel. Les champs de pic et d’événements mémoire cgroup du Full sont indisponibles. Les écarts de durée et les skips A2 déjà acceptés restent à consigner lors de la clôture Git au Prompt 4. [Réception runtime](../prompts/RECEIPT-stream-32-t7-p1-p4-runtime-3A-20261128.md) · [Reçu Full](../prompts/RECEIPT-stream-32-t7-p1-p4-full-20261129.md)

Pour la clôture (§3), le chercheur accepte les 117 suppressions du nettoyage `879daa479d3d744b7e5b2e0a8a9695dde2bfcee3`, toujours absentes sur `8efc896741377335924dd5d260cd5bb5cc38821c` : 86 reçus historiques du stream 32 (lots A et B1 à B4) et 31 fichiers de pilotage ou de session. Les trois pointeurs textuels historiques de `DEVIATIONS.md` (lignes 860 et 1077) et de `MAPPING.md` (ligne 184) sont conservés. Les quatre publications historiques et les autres catégories protégées par la décision restent soumises au contrôle d’identité des octets. [Clôture P1+P4](../prompts/wrapups/wrapup-32-t7-p1-p4.md)

## C-pca-info-online-d6-reduced — périmètre et reprises du profil D6 (2026-12-02)

Après la qualification synthétique 3A, le chercheur a fixé le profil réduit avant le premier tirage de campagne. CAL, HOLD et ALT_NULL comptent chacun 4 000 chemins, et ALT compte 1 000 injections appariées par famille. DEV conserve 1 000 nuls et 200 injections par famille. L’autorisation 3B accepte la couverture sur fixtures des reprises aux frontières CAL et ALT_NULL qui restaient à exercer en qualification synthétique sur l’hôte. L’amendement et son rectificatif placent le sceau indépendant `PRE_ALT` dans le worker ALT, avant son premier tirage, et lient la reprise FINAL au reçu et au journal d’ALT. [Qualification 3A](../prompts/RECEIPT-stream-32-d6-3A-consolidated-20261202.md) · [GO du profil réduit](../prompts/GO-stream-32-d6-run-reduced-d57a7b46-20261202.md) · [GO FINAL](../prompts/GO-stream-32-d6-resume-reduced-final-5875205f-20261202.md)

## C-pca-info-online-d6-transport — seuils CAL et portée descriptive (2026-12-02)

Le choix DEV du multiplicateur 1 donne deux priors logiques et trois cellules effectives. L’interaction F2 est nulle par identité. Le rang CAL couvre marginalement un nouveau chemin du même bloc. Les seuils gelés donnent six statuts `NULL_FAILED` sur les deux fenêtres de transport, et toutes les comparaisons entre politiques échouent aux TOST Tango. Les délais sont rapportés aux FPR atteintes sous `NULL_FAILED_NO_GAIN_CLAIM`. HEAD reste non alignée dans le repère du moniteur. La lecture est conditionnelle au fit et au panel D3 de survivants, avec transport calendaire descriptif sur des rendements symétrisés. [Audit 3C](../prompts/AUDIT-stream-32-d6-20261202.md) · [GO de réception](../prompts/GO-stream-32-d6-closeout-20261202.md)

## C-t7-launcher-fixtures — résolution de `T7_LAUNCHER_FIXTURES_EXTERNAL_DEPENDENCY` (2026-12-03)

Les 85 tests de `tests/test_stream32_t7_p1_p4_launcher.py` chargeaient le superviseur, le garde-fou et le worker depuis `logs/stream-32-t7-p1-p4/`, répertoire exclu par `logs/` dans `.gitignore`. Une installation propre ou une extraction de `HEAD` ne pouvait donc pas exécuter la suite. Les trois scripts de la version Full sont désormais figés sous `tests/fixtures/stream32_t7_p1_p4/`, et le test distingue le chemin physique de la fixture du chemin logique de production.

Le chargement lit la fixture ; `MODULE_NAME` reste la chaîne `logs/stream-32-t7-p1-p4/t7-p1-p4-supervisor.py` utilisée par l’assertion de `build_compute_command`. Le superviseur définit `ROOT = Path(__file__).resolve().parents[2]`, qui vaudrait `tests/` depuis son nouvel emplacement : le chargeur réaffecte `module.ROOT` à la racine du dépôt, valeur de déploiement historique, sans qu’aucune assertion ne lise cette constante. Aucune assertion n’est modifiée.

Deux fixtures ne sont pas byte-à-byte. Trois lignes portaient des chemins absolus locaux identifiant le compte et la machine de l’opérateur ; elles sont remplacées par les placeholders `/__REDACTED_REPO_ROOT__` et `/__REDACTED_HOME__` (superviseur lignes 445 et 646, worker ligne 20). Aucun test n’atteint ces lignes : `LOCK_PATH` n’est lu que par la sous-commande `held`, le chemin du binaire local que par `notify`, et le worker n’exécute son bloc principal que lorsqu’il est lancé directement, alors que le test le source. Le garde-fou reste byte-à-byte. Les originaux sous `logs/` sont intacts et conservent les empreintes pinnées par les trois GO signés du 2026-11-28. Le `README.md` des fixtures consigne les deux séries de SHA-256 et les substitutions par fichier et numéro de ligne, que `diff` reproduit ; `bash -n` et pyflakes passent sur les fixtures.

Qualification : 85 tests sous `.venv` depuis une extraction de `git archive HEAD` privée de `logs/stream-32-t7-p1-p4/`, avant le push de la maintenance. L’archive conserve les 14 journaux historiques suivis sous `logs/` ; aucun n’est un script T7, et le contrôle négatif porte donc sur l’absence de tout `t7-p1-p4-*` sous `logs/`. [Wrap-up](../prompts/wrapups/wrapup-32-t7-p1-p4-fixtures-maintenance.md)

## C-native-qp-blockwise — mécanique Qu–Perron par blocs (2026-12-04)

La variante privée `QP_SYSBREAK_COMPAT_BLOCKWISE` 1.1.0.9001 remplace le produit par la matrice dense de dimension nT par nT par l’application du même bloc de dimension n à chaque période dans `supft` et `suprft`. Le reste du calcul utilise les fonctions du paquet officiel `sysbreak` 1.1.0. La bibliothèque privée est construite à partir de cette bibliothèque scellée, avec un chargeur, des métadonnées et un avis GPL propres à la variante. [GO technique](../prompts/GO-stream-32-native.md)

La parité sur trois fixtures couvre les statistiques HAC, les décisions, les dates, les estimations et les avertissements. Le plus grand écart absolu est de 1,201 × 10⁻⁹ et les comparaisons respectent `atol=1e-10` et `rtol=1e-8`. À T = 330 et n = 20, la plus grande allocation enregistrée par R est de 2 112 048 octets, pour 348 480 000 octets au seuil de la matrice dense. Le scellé `P1_PARITY_SEAL` vaut `b5d499a8bf948e200f31fa7ccb78ea73a5b94b0a959aba739901d0ef4019f6d8`. Le domaine des valeurs critiques à q = 20 conserve l’état `NOT_ATTESTED`. [Journal B-09](../logs/stream-32-native/a2/b09-p1-a54303b0-1831-4a7d-81dd-84cdeb5f3439/job.log)

## C-native-qp-criticals — valeurs critiques discrètes conservatrices (2026-12-05)

Le package privé `QP_SYSBREAK_COMPAT_BLOCKWISE_MC_CRITICALS` 1.1.0.9003 combine P1 et les tables R22 pour `T=941`, `q=20`, `m=5`, T15 (`h=141`) et T10 (`h=94`). La deuxième des quatre colonnes R porte le niveau actif `.05`. Les trois autres contiennent `NA`. La garde R2.1 vérifie les valeurs critiques actives et les décisions strictes, dont WDmax recalculé avec les poids scellés. Les deux ordres d’assemblage donnent le même arbre. [Décision signée](../prompts/DECISION-stream-32-native-backend-p1p2-20261205.md) · [Scellé combiné](../logs/stream-32-native/a2/b10-p2-green-7feb6f80-a2f2-47f5-9967-a9fffe042467/BACKEND_COMBINED_SEAL.sha256)

Les 48 bornes supérieures Clopper–Pearson satisfont le plafond de 5 % sur le substitut gaussien discret. Le diagnostic HAC reste descriptif. L’enveloppe SEQ `S_min(l+1, 3)` partage la valeur critique pour `l=2,3,4` et peut réduire la sensibilité de la datation. Les catalogues admissibles conservent `DESCRIPTIVE_ONLY` et `native_assumptions_status=NOT_ESTABLISHED`. [Dossier R22 et limites](../prompts/BACKEND_SEAL-stream-32-native-r22-1a.md)

## C-native-vi2-reception — réception et portée des exports (2026-12-06)

La publication VI2 reste locale. Le registre `journal.jsonl` et les scellés `STAGE.json` et `final_audit.json` correspondent au contrat d'exécution signé. L'identifiant de réalisation est dérivé du design et de l'autorité. Les scellés descendants lient les états et les sorties. Les tables `issues.csv`, `background_diagnostics.csv` et `policy_contrasts.csv` sont à en-têtes seuls. L'audit reconstitue les discordances de seuil du pont à partir des exports scellés. Les diagnostics de fond par rôle attendus dans C6 restent indisponibles. [Audit](../prompts/AUDIT-stream-32-native-pre2020.md) · [Réception signée](../prompts/RECEPTION-stream-32-native-20261206.md)

T15 et T10 sont disponibles avec zéro rupture. La réception accepte le résultat descriptif `REFERENCE_ZERO_BREAKS` et les réserves du dossier. B-12 atteste 26 + 201 tests dans sa portée synthétique. Les 15 cas originaux, le complément des quatre modules partiellement qualifiés et les 39 modules entiers restent différés dans le périmètre signé. La dette T7 `PENDING_POST_FAST_FORWARD` reste ouverte et `POST2020_BLOCKED` s'applique. [Périmètre B-12](../prompts/DIAGNOSTIC-stream-32-native-a2-closeout-20261205.md) · [Mandat 04 signé](../prompts/GO-stream-32-native-closeout-20261206.md)

## C-native-vi2-two-stage-closeout — qualification en deux temps (2026-12-06)

L'avenant signé accepte la qualification bornée avant intégration et diffère la recette complète sur `main` avec `PENDING_POST_FAST_FORWARD`. Le temps 1 a passé 26 + 225 cas, dont les 201 cas B-12 du groupe 2 et 24 cas natifs supplémentaires. Les deux groupes enregistrent zéro échec, erreur, skip et désélection. `make prompts-check` donne 34/34. Le contrôle de diffusion reste une condition de clôture distincte. [Avenant signé](../prompts/ADDENDUM-stream-32-native-closeout-twostage-20261206.md)

## C-jepa-gaussian-phase-audits — contrôles indépendants avant CAL et ALT (2026-12-09)

Le lanceur opérationnel local a exécuté les contrôles indépendants avant CAL et ALT à partir des états scellés. La mission Claude en lecture seule a servi à la revue finale. Les sources scientifiques, graines, cohortes, seuils et règles de sélection d'époque sont restés ceux du GO. HOLD a donné `NULL_INCONCLUSIVE` et la lecture ALT est descriptive pour l'ajustement unique. [Réception J04](audits/jepa_gaussian_j04_reception.md)

## C-pca-ia-f9-blocked — transfert de correlation non admis, source L4 absente (2026-12-20)

F9 devait transférer les scores signe et angulaire du banc de covariance L4 publié, module `experiments/task_robust_covariance_bank.py` au commit `142a92936c1df4deff34928c82aa478c57d91a66`. Ce module et ce commit ne sont présents sur aucune copie locale : la recherche ne trouve ni `task_robust_covariance_bank.py` ni `robust_signed.py` sous `/home/m53`, et le pin n'est référencé par aucun fichier du dépôt. Les contrats de transfert F1 et F6 citent des pins L4 sans disposer du checkout correspondant.

F9 n'a donc pas été admis. Une mission Claude en lecture seule aurait dû reconstituer les définitions de score faute de source, ce qui produit des nombres non traçables. Aucun banc de paires de substitution n'a été introduit : L4 développe cet algorithme et la fenêtre interdit une nouvelle direction sélectionnée. Le bras de contrôle aligné sur le support et la paire d'écart prédéterminée restent non exécutés. Le brief pré-écrit est conservé dans l'état de campagne pour une fenêtre où le checkout L4 est disponible.

## C-ia-day-p2-local-diagnostics — sorties locales différées (2026-12-25)

Le quota Claude de cinq heures a refusé la correction P2-R1 avant la production d'un diff. Le pilote factoriel gaussien K97 a été exécuté avec le lanceur P2 testé, ses cohortes et ses effectifs prévus. Les tables conservent les classes de première alarme, les contrastes appariés et les résumés des moyennes FIT transformées. Les jours de première alarme par trajectoire et les vecteurs de moyennes FIT restent à ajouter aux exécutions suivantes. [Rapport P2](../results/pca_night_day_20261225T025421Z_ia/REPORT.md)
