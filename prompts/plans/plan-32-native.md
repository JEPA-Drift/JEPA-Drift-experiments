# Stream 32-native — plan natif A1 (mandat 01, étape 4)

> Plan documentaire produit en Phase A, en lecture seule stricte, à partir du seul brief. Il planifie des obligations et des conditions futures. Il n'autorise aucune action. Seul un `TECHNICAL_GO` écrit, signé et borné peut ouvrir A2. Codex audite et enregistre ce plan hors de `docs/superpowers/`.

## 0. Statut, conventions et identités

### 0.1 État à la clôture de ce plan

| Champ | Valeur |
|---|---|
| Mandat actif | 01, A0/A1 documentaire, étape 4 |
| `TECHNICAL_GO` / `NATIVE_PRE2020_GO` | `NOT_GRANTED` / `NOT_GRANTED` |
| T15 et T10 | `critical_domain_status=NOT_ATTESTED`, `reference_status=UNAVAILABLE`, `backend_status=QP_UNAVAILABLE_TECHNICAL`, `mechanical_status=NOT_QUALIFIED`, `screen_status=NOT_RUN_R3_OFF` |
| Mode prospectif | `inference_mode=DESCRIPTIVE_ONLY` (recommandé pour T15, obligatoire pour T10) ; `native_assumptions_status=NOT_ESTABLISHED` |
| Options | R3 `OFF`, Q7 `OFF`, `ALLOW_PARTIAL_L0_WITHOUT_L2` non retenu |
| Livraison | `execution_status=NOT_STARTED`, `DESCRIPTIVE_NO_FPR_CLAIM`, `POST2020_BLOCKED` |
| Pont | `BRIDGE_EXPECTED_ATTESTABLE` (prévisionnel, SPEC) |
| Dettes héritées | T7 `PENDING_POST_FAST_FORWARD` ; J4 inactif (`configs/FROZEN.json` absent au main constaté) |
| Statut documentaire après audit Codex | `A1_READY_FOR_REVIEW`, anomalie I1 levée (§0.3), réserves prospectives en §15 |

Ce plan a été produit sans outil, sans lecture de fichier, sans commande et sans MCP ni Skill. La provenance d'invocation (CLI, modèle, effort, transport) est attestée par Codex et non par ce texte.

### 0.2 Conventions de lecture

- **[F]** : fait attesté par les pièces A0/A1 transmises (contrat, SPEC, reçu, plan préparatoire, projet R2.2). Il est réutilisé sans être rejoué ici.
- **[H]** : hypothèse à établir.
- **[P]** : proposition à accepter ou refuser au GO.
- **[O-xx]** : obligation A2, détaillée au registre §13 (preuve attendue, protocole, autorité, arrêt).

Aucune valeur de rendement, aucun résultat de qualification et aucune date QP native ne sont connus.

### 0.3 Identités à lier ; anomalies

| Pièce | SHA-256 déclaré |
|---|---|
| Contrat v4.1 `2026_12_03_LAUNCH_JEPA_NATIVE_V4_1_QP_J4.md` | `5d3fc2a67752e7c0707b3971349e26e38fd247739df4504264e443c526e38b51` |
| Projet d'amendement R2.2 (non signé) | `06cbf22fd152cf60241595b8c57645036415d9f855c387debdf6101f843ca91d` |
| SPEC A1 | `7e96313f459a7dc33ccd48f851692535503f13211cedf93a61a93cdd0e734599` (I1 levée) |
| Plan préparatoire avant GO | `5738ca37e6abb6bcf5c52e22f90874ea8c1268aa7384c1e6721df45831516c9c` |
| Reçu A1 | `2ffb55c87255ff958376250468f2ae0967faf0de7bc491d09101e3ffddc73ab5` |
| Inventaire d'audit, 84 fichiers | `93ee7f2a83c219f21e902abf90b9b6cdd9a6771d952b651b59dc7660c1b54c90` |
| Extrait L1 scellé | `81be7bfb71535e6fd95b92fe50baa484748a16e7279898c6568f3c4774ea0f1d` |
| Archive CRAN sysbreak 1.1.0 | `01311d3b65505dd91df117f41b827eec8d83fc66c559e6095cefb2f59f93772e` |
| Archives auteur GAUSS / MATLAB | `3793fd8a…067d38` / `af4911b7…ba626` |
| En-tête NPY `ret_wide.npy` | `b912ded578d5347fe8c7eeb345be7f100ac4bc36d8b9eebf01e4fcefbce3e83d` |
| Base / ancêtre D6 | `059a571d416f4f5f2780767e8f7b4da5ca30dc16` / `bc109c2ac683a5a9d1918dad112dd27375416154` |
| Worktree / branche | `/home/m53/JEPA-stream-32-native` / `stream-32-native`, sparse-checkout sans `data/` ni `incoming/` |

**I1 (identité, levée par Codex).** Le libellé de la demande, repris dans le brief, comportait 63 caractères hexadécimaux. Le SHA-256 recalculé avant et après l'invocation est `7e96313f459a7dc33ccd48f851692535503f13211cedf93a61a93cdd0e734599`. Il correspond au reçu A1 et au projet de GO antérieurs, dont les empreintes ont été conservées. La SPEC n'a pas été modifiée.

**I2 (provenance du plan).** Le candidat terminal est conservé dans le journal privé, SHA-256 `39ac5aaaa2d833645b5677744649da83128fa2d73b89fea67849cda88e4bcc1f`. Le présent plan A1 avant GO reprend ce candidat et intègre les corrections de revue Codex en §15. Le futur GO lie l'empreinte de ce document. Le plan avec « Décision GO intégrée » aura une empreinte distincte.

### 0.4 Preuves A0 réutilisées sans rejeu [F]

- **Calendrier, spans et rôles.** Tables de la SPEC.
- **Format du NPY.** En-tête NPY 1.0 de 128 octets, forme (6738, 239), `<f8`, ordre Fortran, 12 883 184 octets.
- **L1.** Onsets 4710 (2018-09-21) et 4775 (2018-12-26), trois variantes concordantes, look-ahead jusqu'en 2025 déclaré.
- **Audit statique de sysbreak 1.1.0 :**
  - licence GPL ≥ 3, R ≥ 4.3, dépendance MASS, aucun code compilé ;
  - blobs `robust`/`linalg`/`tests` identiques au tag ;
  - graphe des appels et comptes Q1/Q1.1 ;
  - domaine critique non attesté à q=20.
- **Environnement hôte :**
  - `Rscript` absent du PATH ; mamba, strace et bwrap présents ;
  - un cœur visible, 187 Gio de mémoire hôte, 312 Gio libres au moment de la sonde ;
  - lien `external/` → `/home/m53/JEPA-Drift-experiments/external` (`m53:m53`, `0755`), préfixe `stream-32-native-r` absent.
- **Seuils COMMON D6 publiés :** INFO `0.04003444717605701`, PREFIX `0.028923155361228643`, FULL_K `0.033722008146644937`.

## 1. Examen indépendant du plan préparatoire

### 1.1 Éléments conservés sans changement

- **Conception scientifique et paramètres SPEC :**
  - N=239, K=20, PC2–PC21, H=250, W=128, gamma_M=504, alpha_ref=1/20, `s2=0.0034068772765664954` ;
  - trois politiques, deux repères, trois lectures ;
  - calendrier et rangs (A : n=151, r=6 ; B : n=189, r=8).
- **Paramètres QP R2 :** T15 primaire (h=141), T10 sensibilité unique (h=94).
- **Règles R5/R6 et Q3–Q8**, sans changement.
- **Garde et règles numériques :**
  - registre R2.1 ;
  - tolérances `rtol=1e-8`, `atol=1e-10` et règle `NUMERIC_DECISION_BOUNDARY` ;
  - périmètre du patch blockwise.
- **Exports et identités :** schémas d'export R7/Q8, canonicalisation JSON.
- **Plafonds de lignes A2** existants.

### 1.2 Constats et corrections proposées

| # | Constat | Correction proposée |
|---|---|---|
| E1 | Le tableau des ressources A2 omet le provisionnement R : solveur, téléchargements, installation, construction des forks, attestations. | Ajouter une ligne P0 bornée, avec réseau conda-forge autorisé seulement dans cette ligne (§5) [P]. |
| E2 | Le solveur conda/mamba peut écrire hors du préfixe : cache global de paquets, `environments.txt`, fichiers rc. | Rediriger cache et HOME, attester les écritures par traces sur fixture, arrêter si une écriture externe est inévitable [O-02]. |
| E3 | 10 000 réplications par bloc et des IC exacts simultanés dans [4 %, 6 %] donnent une forte probabilité de suspension à tort, même pour des valeurs critiques exactes (§4.6) [H]. | Fixer les effectifs avant tout tirage par une règle de caractéristique opérationnelle, avec 10 000 comme plancher. Suspendre pour budget plutôt que réduire les marges [P]. |
| E4 | Pour SEQ au trimming commun, les quantiles requis sont élevés (jusqu'à 0,95^{1/5}=0,989794). Les estimer avec la famille DP conjointe est imprécis et coûteux. | Créer une famille dédiée à rupture unique, peu coûteuse (O(nq)), à grand effectif (§4) [P]. |
| E5 | L'ordre d'évaluation entre surfaces officielles et jeu MC n'est pas fixé, d'où un risque de sélection sur la validation. | Construire et sceller le jeu MC avant toute validation, puis ouvrir une seule fois le bloc de validation pour les deux jeux. Ordre de décision préenregistré (§4.5) [P]. |
| E6 | Le plan préparatoire ne distingue pas la statistique effective (Wald HAC à la partition datée) du supremum limite. | Ajouter le lemme candidat de domination et ses conséquences : nominal pour la fonctionnelle, unilatéral pour la statistique effective (§3) [H]. |
| E7 | Facteur de degrés de liberté : `(T-(k+1)q)/T` avec q=1 ou q=20 change la statistique d'environ 13 % à T941. Sous SEQ, `(L_j-2q)/L_j` va de 0,858 à 0,993 pour L_j=282. | Identifier q* depuis le code avant toute conclusion sur la taille finie [O-07]. |
| E8 | Arrondi : h/T = 0,149841 (T15) et 0,099894 (T10), légèrement sous trm. Le domaine fini est donc marginalement plus large que Λ(trm). | Ajouter un diagnostic d'arrondi déclaré à l'avance, non décisionnel [P]. |
| E9 | Géométries sans insertion admissible : à T15 elles n'existent que pour l ∈ {3,4} (dont les partitions équilibrées). Aucune n'existe à T10 pour l ≤ 4. | Traiter cette famille hors des taux de rejet, uniquement par R2.1 (§4.3). |
| E10 | La mesure de taille finie HAC à T941 exige le fork blockwise : l'original est dense et irréaliste à T941. | Mesurer après la parité P1, sur les sondes déjà budgétées (§5) [P]. |
| E11 | Le noyau Wiener, le générateur de tables R, le script de provisionnement et les tests R ne sont pas listés dans les lots. | Les ajouter au lot B (§9). Patches GPL conservés hors Git par défaut. |
| E12 | Q7 : borne de 300 jours par politique (5 onsets × 60). Or au plus 3 onsets T15 sont admissibles dans B. | Conserver la borne prudente du contrat pour le budget. Signaler la borne géométrique 3×60. |
| E13 | Les deux onsets L1 tombent dans la même époque, en A comme en B. | Au plus un MATCHED L1 par lecture et politique dans chaque replay. Plafond à publier avant interprétation (§2.7). |
| E14 | Le plan préparatoire suppose une conversion d'échelle « qF ⇒ ×k ». | La reclasser en [H] et l'identifier par discrimination entre facteurs candidats {1, k, q, kq} sur cellules historiques [O-11]. |

## 2. Contrats mathématiques et temporels

### 2.1 Calendrier, rôles et plafonds dérivés

Indices absolus 0-based, intervalles [a,b). Calendrier repris de la SPEC [F] :

| Rôle | [a,b) | Jours | Départs H250 |
|---|---|---:|---|
| FIT_old A | [1821,2571) | 750 | — |
| HISTORICAL_CAL A | [3366,3766) | 400 | 151 (3366–3516) |
| HISTORICAL_HOLD A | [4090,4490) | 400 | 151 (4090–4240) |
| HISTORICAL_ALT_BUNDLE A | [4555,4955) | 400 | 151 (4555–4705) |
| A long | [4090,5031) | 941 | 692 (4090–4781) |
| FIT_NATIVE B | [3275,4025) | 750 | — |
| Embargo 2016 (déjà inclus) | [4025,4090) | 65 | — |
| CAL_NATIVE B | [4090,4528) | 438 | 189 |
| Embargo B 2018 | [4528,4593) | 65 | — |
| EVAL_PRE2020 B | [4593,5031) | 438 | 189 (4593–4781) |
| REFERENCE_SPAN | [4090,5031) | 941 | — |

**Époques**

- A long : frontières 4090, 4340, 4590, 4840, 5031 (250/250/250/191).
- B : frontières 4593, 4843, 5031 (250/188).

**Fenêtres et couples à calculer** (vérifié depuis la SPEC)

- A : 843 fenêtres uniques (151 CAL + 692, dont 302 réemployées HOLD/ALT).
- B : 378 fenêtres uniques (189 + 189). Total : 1 221.
- Six époques, dont quatre complètes identiques à une fenêtre à froid (4090, 4340, 4590, 4593).
- 3 681 couples chemin/politique avant réemploi, 3 669 après.

**Rangs**

| Volet | n | r=(n+1)//20−1 | Fraction maximale |
|---|---:|---:|---:|
| A | 151 | 6 | 6/151 = 3,97351 % |
| B | 189 | 8 | 8/189 = 4,23280 % |

**Plafonds opérationnels**

- Alarmes par politique et lecture : 4 sur A long, 2 sur B.
- L1 : 4710 et 4775 sont dans l'époque [4590,4840) en A et dans [4593,4843) en B.
  - Fin d'opportunité de 4710 : min(4769, 4774, …) = 4769, exposition 60.
  - Fin d'opportunité de 4775 : 4834, exposition 60.
  - Au plus un MATCHED L1 par replay, lecture et politique.
- Onsets L2 admissibles (inclusifs) : T15 [4231,4890], T10 [4184,4937]. Au plus 3 onsets T15 dans EVAL B.

**Fenêtres quiet maximales** (A/B, avant labels)

| Catalogue | A | B |
|---|---:|---:|
| L1 | 652 | 169 |
| T15 | 371 | 29 |
| T10 | 465 | 76 |

Ce sont des fenêtres chevauchantes, pas des réplications.

### 2.2 FIT et projection

- **Covariance.** Sur le FIT : `Σ_LW = (1−δ̂)S + δ̂ μ̂ I`, avec S centrée sur le FIT (Ledoit–Wolf historique).
- **Décomposition.** `eigh` décroissante, orientation selon la convention D6 [H : règle de signe exacte établie par parité].
- **Poids.** `W = V[:,1:21] / sqrt(λ[1:21])` (PC2..PC21). Garde : SPD, et écart relatif ≥ 1e-10 sur les 22 premières valeurs propres, sinon arrêt avant scoring.
- **Projections.**
  - A : `Y = X @ W_old`, centre de surveillance nul.
  - B : `Y = (X − μ_F) @ W_F`, μ_F calculée sur le seul FIT puis figée.
- **Interdits.** Ni refit, ni recentrage, ni standardisation sur CAL, EVAL ou REFERENCE_SPAN.

### 2.3 Sélection, masques et scan

- **Prior.** `s2 = 2·log(H/alpha_ref)/(H·K) = 2·log(5000)/5000 = 0.0034068772765664954` (convention float64 du noyau), H250 y compris sur les reliquats.
- **Heuristique qhat.** Au jour local t ≥ 2 : `qhat_{t,i} = ½·max(0, ȳ_{t,i}² − 1/m_t)`, avec `m_t = min(W, t−1)` et ȳ sur les m_t observations précédant strictement t. C'est une heuristique historique, pas un estimateur KL.
- **Masques M_t :**
  - INFO : tri décroissant de qhat, stable par index ;
  - PREFIX : ordre PCA ;
  - nombre d'axes d choisi par l'objectif historique de `online_masks` avec coût `cost_vectors(504,20)["MIX"]`, plus petit d en cas d'égalité ;
  - FULL_K : les 20 axes ;
  - jour 1 : {PC2} pour les sélecteurs.
  - Prévisibilité : M_t est une fonction de y_1..y_{t−1} seulement, sans backfill.
- **Statistique de scan** (oracle scalaire du plan préparatoire, à confronter au noyau `masked_scan` [H]) :
  `S_t = max_{1≤τ≤t} Σ_{i∈M_t} [ −½·log1p(n·s2) + s2·D_i²/(2(1+n·s2)) ]`, avec `n=t−τ+1` et `D_i=Σ_{u=τ}^{t} y_{u,i}`.

### 2.4 Seuil de rang (C4)

- U[p,a] = max_{1≤t≤H} S[p,a,t] sur les n=L−H+1 départs à froid.
- `r=(n+1)//20−1` ; exiger 0 ≤ r < n, sinon arrêt.
- `b=np.sort(U)[n−r−1]`, `h=np.nextafter(b,+inf)`. Exiger h fini et `sum(U>=h) ≤ r`.
- Franchissement : `S ≥ h`.
- Publier n, r, b, h, ex aequo, nombre de maxima distincts et dépassements réalisés.
- Aucun jitter, aucun IC, aucune revendication de FPR.

### 2.5 Contrat temporel du replay (C5)

- **Époques.** 250 séances contiguës, frontières fixées au premier jour du bloc. Réinitialisation à froid de tout l'état par époque et par fenêtre secondaire. Pas de padding.
- **Première alarme.** `FH = min{t : S_t ≥ h}` (1-based), ou −1. Puis trajectoire shadow, sans alarme répétée.
- **Reliquat.** H_obs < 250, avec prior et seuil H250 et horizon réel. Exclu des dénominateurs H250.
- **Horodatage `as_of`.**
  - Moniteur : date du jour t (information jusqu'à t incluse, masque jusqu'à t−1).
  - Résumé de fenêtre : date de fin.
  - Sorties QP et diagnostics Q4 : 2019-12-31, jamais la date de rupture estimée.
- **Invariance de préfixe.** Un suffixe empoisonné ne change aucune sortie jusqu'à t.

### 2.6 Modèle L2 et conventions d'indices

- **Modèle de travail.** `Z_t = μ_j + e_t` pour t dans le régime j, Z ∈ R^{941×20}. Dates communes, axes affectés inconnus. Ce modèle n'est pas un oracle.
- **Trimming.** `h = round(trm·941)` : 141 (T15), 94 (T10). m=5 est une capacité, pas un nombre imposé.
- **Partitions admissibles.** `Λ_k^T(h) = {1 ≤ T_1 < … < T_k : T_1 ≥ h, T_j − T_{j−1} ≥ h, 941 − T_k ≥ h}`.
- **Conversions.** Pour un indice backend b (1-based, fin de l'ancien régime) :
  - fin de l'ancien régime : 4089+b (absolu) ;
  - onset : 4090+b ;
  - date : `dates[4090+b]` ;
  - b ∈ [h, 941−h].

### 2.7 Associations et sensibilités

**R5 (par catalogue, lecture et politique)**

- Pour l'onset u dans le périmètre et l'époque e contenant u :
  `end = min(u+59, next_onset−1, last(e), 5030)`, `exposure = end−u+1`.
- Statuts :
  - FH absolu < u : `PRETRIGGERED` ;
  - FH ∈ [u, end] : `MATCHED`, lag = FH−u ;
  - sinon `NO_HIT_FULL_WINDOW` (exposition 60) ou `NO_HIT_TRUNCATED`.
- Appariement un-à-un.
- Perte H60 : lag si MATCHED, 60 sinon, sur la cohorte d'opportunité calendaire commune. NA si la cohorte est vide.

**R6 (quiet)**

- La fenêtre [s, s+249] est éligible si [s−20, s+269] est inclus dans le support et ne contient aucun onset du catalogue.
- Support L2 des onsets : [4090+h, 5030−h+1] ; support L1 : REFERENCE_SPAN.

**Q3** : appariement biparti exact. Maximiser d'abord le nombre de paires à ±20, puis minimiser la somme des distances, puis appliquer l'ordre lexicographique des identifiants.

**Q5**

- Déplacer un seul événement j : `u'_j ∈ [u_j−20, u_j+20]`, dans les onsets admissibles du catalogue, avec segments adjacents ≥ h [P : lecture de « trimming/order » à figer au GO].
- Réappliquer intégralement R5 à tous les événements et à toutes les politiques.
- Au plus 205 scénarios par trim.

**Q6** : variantes ponctuelle, enveloppe ±20 et IC. La variante IC est NA dès qu'un IC manque ou que le mode est descriptif.

**Q7 (OFF)** : départ à froid à l'onset, T15 × B, horizon ≤ min(u+59, next_onset−1, 5030).

### 2.8 Non-fuite

- **Isolation des modules.**
  - Le module moniteur (lot A) n'importe aucun module de référence (vérification par AST).
  - Ses fonctions n'acceptent aucun argument de catalogue.
- **Entrée du dateur.** Il ne reçoit que Z (941×20, B), les indices, la configuration et les identités. Il ne reçoit ni seuils, ni masques, ni alarmes.
- **Tests d'invariance L0** au bit près :
  - face à des catalogues canaris modifiés ;
  - face à Q7 ON/OFF ;
  - face à l'absence de catalogue.

## 3. W1 — Objectif de datation, statistique de test et fonctionnelle Wiener

### 3.1 Trois objets distincts

**(a) Objectif de datation optimisé par sysbreak** [F partiel, H sur la forme exacte]

- Chemin d'appel : `unrm → est → dating_MLE → mlef → fgls/fixed_point`, avec redatation `rresid → dating_M2`. Cinq initialisations sont exécutées avant la sélection, même si WDmax retient zéro.
- Forme attendue avec `brv=FALSE` : alternance entre deux étapes.
  - À Σ fixée, coût GLS additif `c_Σ(a,b) = Σ_{t=a+1}^{b} (z_t − z̄_{a,b})' Σ^{-1} (z_t − z̄_{a,b})`, minimisé par programmation dynamique.
  - Puis mise à jour de Σ jusqu'au point fixe (`max_outer`), ce qui vise argmin log det Σ̂(T).
- Le reçu signale des log-déterminants par régime dans `dating_M2`. L'objectif effectif est donc à établir [O-08].
- Avec des régresseurs identiques (intercepts), les moyennes par régime ne dépendent pas de Σ. La partition retenue, elle, en dépend.

**(b) Statistique de test** [F amendement, H sur q*]

- `Wald_k = (Rδ̂)'(R V̂_HAC R')^{-1}(Rδ̂) · (T−(k+1)q*)/T`, évaluée à la partition T̂_k issue de (a). Ce n'est pas un supremum sur toutes les partitions.
- Noyau QS Andrews, `prewhit=FALSE`, `hetq=FALSE`. Pas de division par k ni par q.
- `WDmax = max_k w_k·Wald_k`, avec `w_k = cvlr(1,q,trm)/cvlr(k,q,trm)`.
- `SEQ(l+1|l) = max_j sup_{s∈[h, L_j−h]} Wald_j(s)·(L_j−2q*)/L_j`, sans correction de Bartlett. Les segments avec L_j < 2h sont sans insertion.

**(c) Fonctionnelle Wiener du Wald.** W est un mouvement brownien standard de dimension q=20.

- Sur Λ_k(ε) : `F_k(λ) = Σ_{j=1}^{k+1} ‖W(λ_j)−W(λ_{j−1})‖²/(λ_j−λ_{j−1}) − ‖W(1)‖²`.
  - À λ fixé, F_k(λ) suit une loi χ²_{kq}.
  - `S_k(ε) = sup_{λ∈Λ_k(ε)} F_k(λ)`.
- Rupture unique : `F_1(λ) = ‖W(λ)−λW(1)‖²/(λ(1−λ))`, de loi G_ε pour le supremum.
- `WD(ε) = max_k (c_1/c_k)·S_k(ε)`.
- SEQ au trimming commun η sous H0_l : maximum de l+1 copies indépendantes de S_1(η). La valeur critique attendue est `G_η^{-1}(0.95^{1/(l+1)})`, aux niveaux 0,974679, 0,983048, 0,987259 et 0,989794.

### 3.2 Lien entre (b) et (c) : lemme candidat de domination [H, O-09]

- **Énoncé.** Si T̂_k ∈ Λ_k^T(h), alors `Wald_k(T̂_k) ≤ sup_{T∈Λ_k^T(h)} Wald_k(T)` de façon déterministe, à traitement de V̂ identique ou V̂(T) explicite.
- **Limite.** Sous H0 et sous convergence uniforme de V̂ sur Λ, le supremum converge vers S_k(trm).
- **Conséquence pour la taille.** `P(Wald_k(T̂_k) > c_k) ≤ P(S_k > c_k) + o(1)`.
- **Cas d'égalité.** Il n'y a égalité que si T̂_k maximise asymptotiquement le Wald métrisé par Ω.
  - C'est le cas notamment si Σ ∝ Ω (par exemple une autocorrélation scalaire commune).
  - Sinon, la limite vaut F_k(λ̂_A) avec A = Σ^{-1/2}Ω^{1/2}. Elle n'est pas pivotale mais reste dominée.
- **Conclusion.** Les cellules Wiener valident c_k comme quantile de S_k (équivalence nominale). La conformité de la statistique effective est au mieux unilatérale (≤ 5 % asymptotiquement). Les mêmes arguments valent pour WDmax et SEQ.

### 3.3 Normalisation

- **Échelle effective.** Elle est « Wald brut × facteur de degrés de liberté ». Le facteur tend vers 1 et n'affecte pas la limite, mais affecte T941 [O-07].
- **Tables historiques (Bai–Perron).** Leur normalisation (1/(kq), 1/k ou autre) est inconnue [H-scale]. Le facteur de conversion s ∈ {1, k, q, kq} est identifié empiriquement :
  - la bonne valeur est l'unique facteur cohérent sur les cellules q ∈ {5,10}, k ∈ {1,5} ;
  - aucun facteur cohérent, ou plusieurs : suspension [O-11].
- **Poids WDmax.** Ils sont invariants si toutes les c_k sont sur la même échelle : un facteur commun q se reporte sur la valeur critique du maximum. Si les poids s'appliquent à une autre échelle, la vérification est faite cellule par cellule.

### 3.4 Nuisances et covariances

| Grandeur | Contenu |
|---|---|
| Σ | Covariance de travail QML commune, sert à la datation. |
| Ω | Covariance de long terme, estimée par HAC QS Andrews (bande AR(1) plug-in par composante [H]). |
| Q | Moments du design : intercept, donc Q=1 et `hetq` sans effet [H]. |

Établir ensuite :

- si V̂ est calculé sur les résidus de la partition alternative ou sur ceux du nul ;
- les rangs et le traitement `pinv`/`sqrm` (coupure relative 1e-14) ;
- la non-dégénérescence de Ω.

Hors du modèle de travail, aucune couverture n'est revendiquée : covariance structurellement variable (N3/N4), queues, dépendances non stationnaires.

### 3.5 Conventions de partitions

| Domaine | Définition |
|---|---|
| Continu | λ_1 ≥ ε, λ_k ≤ 1−ε, écarts ≥ ε |
| Réseau n=1000 | λ=i/n, écart minimal εn (150 ou 100, entiers) |
| Réseau n=2000 | Emboîté (300 ou 200). Λ^{1000} ⊂ Λ^{2000}, donc sup_2000 ≥ sup_1000 trajectoire par trajectoire |
| Fini T941 | h=141 ou 94, Λ_k^T(h). h/T < trm, donc domaine légèrement plus large que Λ(trm) |
| SEQ fini | Positions [h, L_j−h] ; trimming relatif h/L_j > trm toujours, car L_j ≤ 941−l·h < h/trm = 940 |

### 3.6 Témoins et invariances

**Témoins**

- oracle exhaustif sur petit réseau ;
- moyenne et variance χ²_{kq} à λ fixé ;
- monotonie réseau emboîté et monotonie en trim (Λ(.15) ⊂ Λ(.10)) ;
- invariance par retournement du temps de S_k (Λ_k symétrique) ;
- cohérence entre la famille conjointe (k=1) et la famille à rupture unique ;
- cellules Bai–Perron (2003) à q ≤ 10 ;
- surfaces officielles à q ≤ 10 ;
- témoin candidat : table d'Andrews (1993) pour la rupture unique à p=20, si la source couvre les deux trims [H, à attester].

**Invariances de la statistique effective**

| Transformation | Attendu |
|---|---|
| Translation | Exacte (intercepts) |
| Permutation d'axes | Exacte au réordonnancement de sommation près |
| Transformation orthogonale | Wald équivariant à bande fixée. Bande d'Andrews non invariante : documenter, tolérer, ne pas exiger d'égalité |
| Datation | Invariante sous les applications linéaires non singulières (log det décalé d'une constante), aux arrondis près |

### 3.7 Obligation A2 de correspondance

**Établir et sceller :**

1. la table code ↔ formule (lignes de `supft`, `seqf`, `brsel`, `cvlr`/`cvwd`/`supseq`, `est`/`dating_*`), avec q* et l'échelle ;
2. l'objectif de datation effectif ;
3. l'appartenance de T̂ à Λ_k^T(h) et le traitement de V̂ (domination) ;
4. la forme SEQ `G^{-1}(0.95^{1/(l+1)})` et l'inclusion des domaines ;
5. l'identification d'échelle sur les cellules historiques ;
6. les écarts d'arrondi et de discrétisation.

**Conditions de refus.** L'un des cas suivants donne `R22_CORRESPONDENCE_NOT_ESTABLISHED`, et le domaine reste `NOT_ATTESTED` :

- facteur d'échelle non unique ;
- T̂ hors du domaine de recherche du supremum, ou V̂ empêchant la domination ;
- cellules historiques incohérentes sans explication documentée ;
- SEQ non conforme à la forme attendue sans alternative établie ;
- poids WDmax sur une autre échelle ;
- budget insuffisant.

**À A1, la correspondance n'est pas acquise.**

## 4. W2 — Cellules, niveaux, grilles, RNG, construction et validation

### 4.1 Deux jeux candidats, une seule famille préspécifiée

- **OFF** : surfaces officielles `cvlr/cvwd/supseq` évaluées à (k, 20, trm).
- **MC** : `QP_SYSBREAK_MC_CRITICALS`, construit sur bloc dédié.

Les deux jeux sont validés sur le même bloc, ouvert une seule fois. La famille principale de Bonferroni couvre les cellules N et C des deux jeux. Son effectif F (≤ 104 pour les géométries proposées) et son allocation d'erreur conjointe avec le contrôle de grille sont figés avant tout tirage (§15).

### 4.2 Famille N : équivalence nominale, bilatérale, [4 %, 6 %]

| Cellule (par trim, par jeu) | Statistique simulée | Valeur critique testée |
|---|---|---|
| `SUPF_k`, k=1..5 | S_k(trm), réseau 1000, famille conjointe | c_k |
| `WDMAX_M5` | max_k (c_1/c_k)·S_k, mêmes trajectoires | c_WD |
| `SEQ_COMMON_l`, l=1..4 (borne asymptotique au trimming commun trm) | max de l+1 copies indépendantes de S_1(trm), famille dédiée | c_SEQ,l |

- 10 cellules par trim, 20 par jeu.
- Test : la borne inférieure et la borne supérieure de l'IC de Clopper–Pearson bilatéral au niveau 1 − α_principal/F sont toutes deux dans [4 %, 6 %].
- Taux : `p̂ = #{stat > c}/n_v`, avec comparaison stricte `>` comme dans `brsel`.

### 4.3 Famille C : partitions finies de `seqf()`, strictement conservatrices

- **Géométries.** Pour chaque (trim, l), au plus 4 vecteurs de longueurs, calculés de façon déterministe depuis (941, h, l) et figés avant tirage :
  - G1 : équilibrée, si admissible ;
  - G2 : l segments de longueur h et un segment de 941−l·h ;
  - G3 : un segment de longueur 2h (position unique), les autres au mieux ;
  - G4 : un segment de longueur 2h−1 (sans insertion) et au moins un autre admissible.
- **Statistique.** Réseau fini T941, incréments gaussiens i.i.d. de covariance identité. Maximum, sur les seuls segments admissibles, du supremum sur [h, L_j−h], multiplié par le facteur effectif (L_j−2q*)/L_j. Le même statistique sans facteur est publié en diagnostic.
- **Valeur critique.** c_SEQ,l du jeu candidat.
- **Test.** Unilatéral, `U95` simultané (1 − α_principal/F) ≤ 5 %. Pas de borne inférieure.
- **Tirages.** Une seule trajectoire de 941×20 par réplication, découpée selon toutes les géométries (segments disjoints, donc indépendants).

### 4.4 Famille Z : absence d'insertion admissible (hors taux)

- **Inventaire analytique** (toutes les L_j < 2h) :
  - T15 : l ∈ {3,4} possibles, y compris équilibrées (235,25 < 282 ; 188,2 < 282) ;
  - T15 : l ∈ {1,2} impossibles ;
  - T10 : aucune pour l ≤ 4 (5×187 = 935 < 941).
- **Traitement.** Ni statistique ni taux. Tests R2.1 : `seqf` rend son zéro structurel avec warning, statut `NO_ADMISSIBLE_INSERTION`.
- **Interdits.** Ce zéro n'est pas assimilé à un non-rejet informatif. Aucune recherche alternative.
- **Comptabilité.** Exclu des dénominateurs, publié en compte.

### 4.5 Séparation des phases et règle de décision préenregistrée

1. **Phase 0, pilote.** Clés réservées. Mesure des coûts aux réseaux 1000 et 2000. Aucune statistique utilisée.
2. **Calcul des caractéristiques opérationnelles et dimensionnement** (§4.6). Effectifs figés.
3. **Phase 1, construction MC.** Quantile par statistique d'ordre `ĉ = sort(S)[ceil(level·n)−1]`, sans interpolation, avec les niveaux 0,95 et 0,95^{1/(l+1)}. Poids `w_k = ĉ_1/ĉ_k` puis ĉ_WD sur les mêmes trajectoires. Scellé `R22_CONSTRUCTION_SEAL` avant toute validation.
4. **Phase 2, validation.** Ouverture unique pour OFF et MC.
5. **Décision préenregistrée :**
   1. OFF retenu si toutes ses cellules N et C passent pour les deux trims ;
   2. sinon MC retenu s'il passe pour les deux trims ;
   3. sinon, et seulement si `T10_UNAVAILABLE_ALLOWED` est signé au GO [P, défaut non signé] : un jeu unique (OFF d'abord, puis MC) passant toutes les cellules T15 est retenu pour T15, et T10 devient `SENSITIVITY_UNAVAILABLE` ;
   4. sinon L2 bloqué.
   - Jamais de mélange de jeux, ni entre trims, ni entre familles.
6. **Interdits après ouverture.** Aucune extension de n, aucun nouveau tirage, aucun changement de marge, de famille ou de niveau. Aucune promotion inférentielle.

### 4.6 Caractéristiques opérationnelles et dimensionnement [H calcul approché, P règle]

Approximation normale, F≈104, z≈3,49 :

| n par bloc (conjointe) | Demi-largeur CP | P(passe) cellule MC exacte | P(passe) cellule OFF exacte |
|---:|---:|---:|---:|
| 10 000 | ≈ 0,76 point | ≈ 0,56 | ≈ 0,73 |
| 20 000 | ≈ 0,54 point | ≈ 0,97 | ≈ 0,997 |
| 40 000 | ≈ 0,38 point | > 0,9999 | > 0,9999 |

**Règle proposée**

- Avant tout tirage de construction, recalculer ces probabilités en binomial exact.
- Pour les cellules N, retenir le plus petit échelon de {10 000, 20 000, 40 000, 80 000} (famille conjointe) tel que Σ_cellules P(échec | nominal exact) ≤ 0,05. Traiter séparément la puissance des cellules C (§15).
- Faire de même pour la famille à rupture unique. Proposition : 200 000 en construction et 100 000 n-uplets en validation, car la sensibilité vaut ≈ (l+1) fois l'erreur sur une queue de 1 %.
- Si le coût projeté (× 1,5) dépasse les sous-plafonds : `R22_SUSPENDED_RESOURCE_LIMIT` avant construction, et demande écrite d'amendement du plafond.
- Jamais de réduction des marges ni de la famille.
- Si le GO refuse cette règle, 10 000 est conservé et la caractéristique opérationnelle ci-dessus est déclarée.

### 4.7 Grilles et discrétisation

- **Réseau principal n=1000.** Sous-ensemble de validation préspécifié (identifiants de réplication) réévalué au réseau 2000 emboîté.
- **Bascule.** sup_2000 ≥ sup_1000, donc `p_2000 = p_1000 + p_flip`. Le verdict au réseau fin est l'enveloppe [L_1000, U_1000 + U_flip].
  - Si le verdict au réseau 1000 est « passe » et l'enveloppe échoue : la discrétisation change le verdict, donc suspension.
- **Diagnostics non décisionnels, publiés :**
  - extrapolation vers le continu sous un taux n^{-1/2} (facteur ≈ 3,41 × U_flip) [H] ;
  - diagnostic d'arrondi au réseau T941 avec h.

### 4.8 Témoins historiques (étape préalable bloquante)

- **Cellules.** q ∈ {1,5,10} × trim ∈ {.15,.10} × {SupF k=1, SupF k=5, WDmax M=5, SEQ l=1, SEQ l=4}, soit 30 cellules.
- **Valeurs cibles.** Tabulées et figées avant tirage, avec leur source, leur précision et leur nombre de réplications documenté R_tab.
- **Critère de cohérence.** `|p̂ − 0,05| ≤ z_F·sqrt(0,0475·(1/n_hist + 1/R_tab))`, avec z_F de Bonferroni sur la famille historique.
  - Si R_tab est inconnu : critère [4 %, 6 %] par défaut ; un échec vaut écart inexpliqué.
- Les surfaces officielles à q ≤ 10 sont comparées aux tables (écart déterministe) et à la simulation.
- Tout écart inexpliqué ou toute échelle non identifiée entraîne la suspension, sans passage à q=20.

### 4.9 RNG

- **Générateur.** `np.random.Generator(PCG64(SeedSequence([42, 32, 22, phase, family, replicate(, copy)])))`, en float64.
- **Phases.** 0 pilote, 1 construction, 2 validation, 3 historique, 4 fixtures de test.
- **Familles.** 1 conjointe q20, 2 rupture unique q20, 3 fini T941, 100+q conjointe historique, 200+q rupture unique historique.
- **Trajectoires.** W = [0, cumsum(N(0,I_q))]/√n. Trajectoires partagées entre trims et entre k au sein d'un bloc.
- **Propriétés.** Clés disjointes entre phases. Pas de dépendance à l'ordre des jobs ni de nouveau tirage sélectif.
- **Statistiques de précision.** Clopper–Pearson exact. deff = 1 : réplications indépendantes au sein de chaque cellule ; les corrélations entre cellules sont couvertes par Bonferroni.

## 5. W3 — Enveloppe A2 proposée, provisionnement R inclus

### 5.1 Lignes (exécution séquentielle, un cœur, aucun transfert entre lignes)

| Ligne | Contenu | CPU s | Mur s | RAM Gio | Disque Gio |
|---|---|---:|---:|---:|---:|
| P0 Provisionnement R | Résolution mamba, verrou explicite, installation depuis le verrou, `R CMD INSTALL` officiel et forks, `sessionInfo`, traces | 1 200 | 2 400 | 4 | 4 |
| LA | Lot A, TDD, replay L0 synthétique, reprise, attestation des spans par hash seul | 900 | 1 200 | 4 | 2 |
| LB1 | PRE_EVAL/FINAL indépendants, associations, exports sur fixtures, `make check` final | 1 800 | 2 400 | 4 | 2 |
| LB2 | Provenance et isolement, témoins officiels, parité P1, tests P2/combiné en petite taille | 1 800 | 2 400 | 8 | 2 |
| S15 | Sonde T15, ≤ 2 fits | 7 200 | 8 400 | 8 | 2 |
| S10 | Sonde T10, ≤ 2 fits | 7 200 | 8 400 | 8 | 2 |
| R22 | Qualification R2.2 (§5.2) | 7 200 | 9 000 | 4 | 2 |
| R3 | OFF | 0 | 0 | 0 | 0 |
| **Total proposé** | | **27 300** | **34 200** | **8 (pic)** | **16 (cumulé)** |

- Réseau : uniquement en P0, vers conformément à la configuration conda-forge en HTTPS, ≤ 1,5 Gio téléchargés. Aucun réseau ailleurs.
- LA et LB1 sont des réserves L0 et audit irrévocables : non consommables par S15, S10 ou R22.

### 5.2 Sous-plafonds R22 (plafond de 7 200 s CPU proposé)

| Sous-ligne | Contenu | CPU s | Mur s |
|---|---|---:|---:|
| R22-a | Dossier de correspondance, tests oracle du noyau | 150 | 300 |
| R22-b | Témoins historiques q ≤ 10 | 1 300 | 1 600 |
| R22-c | Profilage pilote borné des réseaux 1000/2000 (≤ 64 trajectoires conjointes par réseau, ≤ 10 000 à rupture unique, pic RSS ≤ 2 Gio) | 300 | 400 |
| R22-d | Construction q=20 (conjointe et rupture unique), après admission | 2 000 | 2 500 |
| R22-e | Validation OFF et MC (familles N et C), sous-ensemble de discrétisation | 2 300 | 2 800 |
| R22-f | Audit indépendant (voir ci-dessous) | 900 | 1 100 |
| R22-g | Contrôle et drainage, réserve non transférable | 250 | 300 |

Contenu de l'audit R22-f :

- recalcul des quantiles et des bornes CP depuis les tableaux scellés ;
- régénération bit à bit d'un sous-ensemble de clés préspécifié ;
- disjonction des clés ;
- aller-retour exact des tables ;
- égalité octet à octet entre littéraux R et CSV.

Contraintes communes :

- RAM ≤ 4 Gio par sous-ligne ;
- taille de lot bornée pour que les matrices de gains au réseau 2000 (≈ 32 Mio chacune) restent ≤ 2 Gio ;
- disque ≤ 0,5 Gio par sous-ligne.

**Taille finie HAC.** Diagnostic tiré des fits nuls des sondes (fit 1 par trim) et des témoins officiels en petite taille (LB2). Aucun crédit pour R3. Son absence par manque de budget suspend R2.2, conformément à l'amendement.

### 5.3 Ordre et sondes

Ordre :

1. P0 ;
2. témoins officiels ;
3. parité P1 ;
4. fit 1 (nul synthétique) S15 et S10 ;
5. R22 ;
6. décision sur le backend ;
7. fit 2 (alternative multi-régimes) S15 et S10, sur le backend retenu.

Si R22 ne retient aucun jeu, le fit 2 n'est pas lancé. Son budget n'est ni consommé ni transféré, et le statut devient `A2_REFERENCE_IMPLEMENTATION_BLOCKED`.

Contraintes :

- l'original dense n'est jamais lancé à T941 ;
- chaque fit est plafonné à 3 600 s CPU et 4 200 s mur, drainage compris, sur sa ligne de trim ; le solde d'un fit n'augmente pas le plafond de l'autre ;
- une extrapolation depuis de petites tailles est étiquetée comme telle ;
- le catalogue synthétique du fit 2 alimente le test d'intégration de bout en bout, sans coût supplémentaire.

### 5.4 Méthodes de borne et d'arrêt avant dépassement

- **Contrôle d'admission.** Registre en ajout seul `logs/stream-32-native/a2/budget-ledger.jsonl`. Une unité n'est lancée que si coût projeté (pilote × n) × 1,5 ≤ résiduel de la ligne.
- **Bornes noyau par invocation :**
  - `timeout -k 30 <résiduel mur>` ;
  - `prlimit --cpu=<résiduel CPU> --fsize=<cap fichier>`.
- **Mémoire.** Préférer un cgroup v2 utilisateur (`systemd-run --user --scope -p MemoryMax=… -p CPUQuota=100%`), si sa disponibilité est vérifiée sans réglage global. Sinon `RLIMIT_AS` avec marge mesurée, choix consigné.
- **Mesures.** `getrusage(RUSAGE_CHILDREN)` (CPU utilisateur + système, maxrss), horloge monotone, `du -sb` aux bornes sur les répertoires possédés. Aucun polling ni démon.
- **Dépassement ou arrêt noyau.** `<LIGNE>_STOPPED_BUDGET`, nombre d'unités exécutées consigné, état non qualifié, aucun remplacement de protocole.
- **Drainage.** Chaque enfant dans son propre groupe de processus (`setsid`). Le parent attend jusqu'à l'extinction, vérifie l'absence de descendants restants et ne tue aucun processus étranger. Nettoyage de ses seuls fichiers temporaires, après conservation des preuves.
- **Verrou.** Verrou canonique `/home/m53/JEPA-Drift-experiments/logs/.jepa_execution.lock`, existence et propriétaire vérifiés. `( flock -n -E 75 9 || exit 75; … 9>&- ) 9>>"$LOCK"`. Jamais deux calculs sous le verrou.

### 5.5 Provisionnement R (P0)

1. **Revérification juste avant écriture :** cible du lien, propriété, droits, absence du préfixe, identité d'écriture.
2. **Création** de `external/stream-32-native-r/`, avec les sous-répertoires `env/`, `pkgs/` (cache privé), `lib-official/`, `lib-p1/`, `lib-p2/`, `lib-p1p2/`, `src/` (archive, patches, arbres construits), `locks/`, `attest/`, `tmp/`.
3. **Variables :** `CONDA_PKGS_DIRS=<préfixe>/pkgs`, HOME et `TMPDIR` privés le temps de P0. Options mamba vérifiées sur la version installée, sans option imaginaire.
4. **Verrouillage :** `r-base` (≥ 4.3, build épinglé), `r-mass`, `libblas`/OpenBLAS épinglés, puis export explicite (avec md5). Installation depuis ce verrou.
5. **sysbreak.** `R CMD INSTALL --library=<préfixe>/lib-official` depuis l'archive locale, SHA vérifié avant installation.
6. **Attestation.** `Rscript --vanilla`, avec `R_LIBS_USER` privé, `R_LIBS_SITE` vide et `OPENBLAS_NUM_THREADS=1`. Capture de `sessionInfo()`, `La_library()`, `La_version()` et `extSoftVersion()`.
7. **Trace.** `strace -f -e trace=%file,%network` sur P0. Toute écriture hors du préfixe et de `/tmp` privé (cache global, `~/.conda`, `environments.txt`, fichiers rc) entraîne l'arrêt et une demande d'autorisation.
8. **Ensuite.** R est lancé sous `bwrap` sans réseau (`--unshare-net`), préfixe en lecture seule, sans montage du dépôt, de D3, de HOME ni des secrets, si les espaces de noms utilisateur fonctionnent. Sinon, isolation logique seulement, déclarée comme telle.

## 6. W4 — Identités des backends

| Identité | Contenu | Fichiers changés (dans l'arbre externe) | Preuves | Scellé |
|---|---|---|---|---|
| `QP_SYSBREAK_OFFICIAL_1_1_0` | Archive CRAN intacte | Aucun | Témoins GAUSS `data1/mbr-out.out`, `test-gauss.R`, fixtures en petite taille | `OFFICIAL_WITNESS_SEAL` |
| `QP_SYSBREAK_COMPAT_BLOCKWISE` (P1), Version `1.1.0.9001` | Remplace `pinv(sqrm(kronecker(diag(bigt),sigma)))` et ses produits par une action par blocs de n lignes contiguës (`obs_rows`) avec `pinv(sqrm(sigma))` | `R/robust.R` (`supft`, `suprft`, helper interne au fichier) ; `DESCRIPTION` (Version) ; `inst/MODIFICATIONS` (avis GPL §5a, date) | Parité de chaîne complète contre l'original (stats, CV, n_selected, dates, coefficients, IC, warnings) ; ordre temps/équation ; absence d'allocation TK×TK (profilage mémoire R à T=330) ; `NUMERIC_DECISION_BOUNDARY` | `P1_PARITY_SEAL` |
| `QP_SYSBREAK_MC_CRITICALS` (P2), Version `1.1.0.9002`, petite taille seulement | `cvlr`, `cvwd`, `supseq` lisent des tables littérales scellées (%.17g), et refusent tout tuple hors {q=20 ; trim .15/.10 ; k 1..5 ; M=5 ; l 1..4} avec l'erreur `QP_MC_CRITICALS_UNSUPPORTED_TUPLE`. L'adaptateur impose α=.05 (§15) | `R/tests.R` (corps des trois fonctions) ; `DESCRIPTION` ; `inst/MODIFICATIONS` | SupF et SEQ bruts identiques au bit à mécanique et partition fixées, valeurs critiques à 5 % identiques aux tables (comparaison hexadécimale), WDmax et décisions re-dérivés par oracle indépendant, R2.1 (§15) | `R22_VALIDATION_SEAL` + `P2_SEAL` |
| `QP_SYSBREAK_COMPAT_BLOCKWISE_MC_CRITICALS` (P1+P2), Version `1.1.0.9003` | Union de P1 et P2 sur fichiers scientifiques disjoints, avec métadonnées générées pour le backend combiné | Union des précédents | Arbre identique quel que soit l'ordre des patches ; stats(P1+P2) = stats(P1) au bit et CV(P1+P2) = tables sur fixtures ; R2.1 ; construction reproductible | `BACKEND_COMBINED_SEAL` |

**Construction du backend**

- **Combinaison.** Le backend de production est P1 avec surfaces officielles si R2.2 retient OFF, P1+P2 s'il retient MC, et aucun sinon.
- **Identifiant.** `backend_id = SHA-256(canonique{archive officielle, patch P1, patch P2|null, tables|null, arbre construit, verrou d'environnement, build BLAS})`.
- **Bibliothèques.** Une bibliothèque par identité, processus R distincts : le nom de paquet est inchangé pour limiter le diff.
- **Interdits pour P1 :** pas de modification de `est`, `dating_MLE`, `dating_M2`, `seqf`, du HAC, des surfaces, des IC, des limites d'itération ni de l'égalité.
- **Interdits pour P2 :** pas de modification de la mécanique de datation, et R2.1 s'applique.
- **Fichiers du dépôt (lot B).** Noyau Wiener et générateur des littéraux : `experiments/native_reference_qp_wiener.py`. Tests : `tests/test_native_reference_qp_wiener.py`, `tests/r/native_reference_qp_parity.R`.

**Licence.** Les patches et arbres dérivés (GPL ≥ 3) restent hors Git dans `<préfixe>/src/`. Le dépôt contient leurs SHA et le code générateur propre au projet. Un audit de licence décide de tout versionnement ultérieur [O-33].

**Autorités**

| Étape | Autorité requise |
|---|---|
| P1 | Autorisation explicite du GO technique (chemins, portée du diff, tests, licence) |
| P2 | Acceptation explicite de R2.2 au GO technique ; retenu uniquement par la règle §4.5 |
| Production | `NATIVE_PRE2020_GO` nommant `backend_id` et ses scellés |

L'auditeur rejoue le même `backend_id` dans un processus indépendant, et non une autre méthode de datation.

## 7. Interfaces et graphe d'appels

### 7.1 Lot A — `experiments/pca_info_online_native.py`

```text
inspect_panel(npy_path, dates_path, assets_path, splits_path) -> PanelMetadata
build_calendar(metadata, design) -> Calendar
read_span(handle, span, mode, authority) -> SpanAttestation | ndarray   # A2: mode="hash_only" only
fit_reference(frame, fit_kind, provenance) -> FitState                  # fit_kind in {"A_OLD_ZERO_CENTER","B_NATIVE_FIT_MEAN"}
project(frame, state) -> ndarray
score_paths(y, policy, s2, horizons) -> ScorePaths                      # wraps cost_vectors/online_masks/masked_scan
first_hit(scores, threshold) -> int
replay(calendar, frame_id, policies, thresholds, score_cache) -> ReplayTables
```

Ce module réutilise depuis `experiments/pca_info_online.py`, sans modification :

- `cost_vectors` ;
- `online_masks` ;
- `masked_scan` ;
- Ledoit–Wolf et `eigh_desc` historiques (localisés après lecture en A2).

### 7.2 Lot B

```text
# experiments/native_reference_qp.py
rank_threshold(maxima) -> RankRecord
load_bridge_thresholds(manifest_path, csv_path) -> BridgeThresholds
build_catalog(z, calendar, qp_config, backend) -> CatalogCandidate     # private temp input, isolated Rscript child
validate_qp(raw, config, calendar) -> Catalog                          # R2.1 guard
resolution_stability(cat_t15, cat_t10) -> StabilityTable               # Q3
label_quality(catalog, z_diagnostics) -> LabelQualityTable             # Q4 pre-seal
associate(catalog, epoch_hits, reading) -> AssociationTables           # R5
date_sensitivity(catalog, epoch_hits, reading, variant) -> SensitivityTables  # Q5
quiet(catalog, window_hits, variant) -> QuietTables                    # R6/Q6
onset_assisted(catalog, frame, thresholds) -> OnsetAssistedTable       # Q7, OFF

# experiments/native_reference_qp_wiener.py
wiener_path(key, n_grid, q) -> ndarray
segment_gains(path, min_gap) -> ndarray
sup_by_k(gains, k_max) -> ndarray
single_break_sup(path, trims) -> ndarray
finite_seq_stat(path_t941, geometry, h, dof_factor) -> float
build_criticals(stats, spec) -> CriticalTable
validate_criticals(stats, table, family) -> ValidationTable
render_r_criticals(table) -> str

# tools/ops/audit_stream32_native.py
audit_pre_eval(...), audit_final(...), audit_r22(...), audit_backend(...)
```

- **Entrée R.** Fichier privé (mode 0600) contenant un en-tête JSON canonique et les octets float64 LE C-order 941×20, lus par `readBin`.
- **Sortie R.** Statistiques, CV, poids, décisions, `breaks_by_m`, `estimation`, IC, `y_rows`, warnings/erreurs (classe, message, site d'appel) et convergence. Flottants en `sprintf("%a")`, relus par `float.fromhex`. Pas de dépendance JSON supplémentaire.

### 7.3 Graphes

**Production (mandat 03, exercé sur fixtures en A2)**

```text
run_stream32_native.sh [verrou FD9]
→ SOURCE_VERIFY (inspect_panel, read_span)
→ FIT (A, B)
→ CAL (score_paths, rank_threshold ; seuils D6)
→ REFERENCE_BUILD (project REFERENCE_SPAN → build_catalog T15/T10 → validate_qp ; L1 ; Q3/Q4)
→ REFERENCE_SEAL
→ PRE_EVAL (processus auditeur indépendant)
→ BRIDGE_REPLAY / PRIMARY_REPLAY (score_paths, first_hit, réemploi score_id)
→ L0_SEAL
→ ASSOCIATIONS (R5/R6/Q5/Q6)
→ Q7 si ON
→ FINAL_AUDIT
→ export save_fair_csv, manifest, FINAL, publication atomique
```

**A2**

```text
provision → témoins officiels → P1 + parité → fit 1 des sondes
→ R22 (oracle → historique → pilote → construction → scellé → validation → décision)
→ P2 / combiné si applicable → fit 2 des sondes
→ intégration de bout en bout sur fixtures et catalogue de sonde
→ descripteur de design → reçu A2
```

## 8. Schémas et scellés dans l'ordre de production

### 8.1 Canonicalisation

- **JSON** : UTF-8, clés triées, séparateurs `(",",":")`, flottants en repr round-trip, non-finis refusés.
- **Tableaux** : fichiers binaires `<f8` accompagnés d'un en-tête canonique {dtype, shape, order}. Digest = SHA-256 de (en-tête ‖ 0x00 ‖ octets).
- `design_tag` = 12 premiers caractères hexadécimaux de `design_id`.

### 8.2 Scellés A2

| Ordre | Scellé | Lie | Dépend de |
|---|---|---|---|
| 1 | `ENV_SEAL` | Verrou explicite, `sessionInfo`, arbres de bibliothèques, traces P0 | GO technique |
| 2 | `SPAN_ATTESTATION_SEAL` (si autorisé) | Digests par rôle, protocole, [a,b), hash calendrier/actifs/en-tête, trace des lectures | GO technique |
| 3 | `OFFICIAL_WITNESS_SEAL` | Résultats des témoins | 1 |
| 4 | `P1_PARITY_SEAL` | Diff, tests, tolérances, frontières | 1, 3 |
| 5 | `PROBE_SEAL_T15/T10_FIT1` | Ressources mesurées, statistiques des nuls | 4 |
| 6 | `R22_CONSTRUCTION_SEAL` | Clés, effectifs, tableaux, tables MC, poids | Dossier R22-a et R22-b, R22-c |
| 7 | `R22_VALIDATION_SEAL` | Bornes CP, bascule, décision, statut du domaine par trim | 6 |
| 8 | `BACKEND_SEAL` (+ `P2_SEAL` / `BACKEND_COMBINED_SEAL`) | `backend_id` retenu | 4, 7 |
| 9 | `PROBE_SEAL_*_FIT2` | Ressources du backend retenu | 8 |
| 10 | `QUALIFICATION_SEAL` | Journaux RED/GREEN, tests, skips (zéro attendu), reprise | Lots |
| 11 | `DESIGN_DESCRIPTOR` → `design_id` | Voir ci-dessous | 1–10 |

Contenu du descripteur de design :

- inclus : contrat v4.1, R2.2, SPEC, plan reçu avant GO, code et dépendances, environnement, configuration, sources et spans, calendrier et fenêtres, règles, seuils D6, statut de pont attendu, protocole L1/L2, `backend_id`, statut de domaine, règles de mode, de déclassement, de livraison partielle et de T10, Q7, budgets ;
- exclus : le GO, les horodatages, les chemins non scientifiques et toute date QP.

### 8.3 Scellés de production (mandat 03)

Ordre : `SOURCE_VERIFY` → `fit_id` (A, B) → `calibration_id` (A natif, B) → catalogues L1, T15, T10, stabilité et Q4 → `REFERENCE_SEAL` (`reference_catalog_id`) → `pre_eval_seal` → `l0_seal` → `association_seal` → `realization_id` → manifest → FINAL.

Le descripteur d'identité, sans cycle, enchaîne : plan reçu → GO technique → plan intégré → design → GO scientifique → états. Les tables R7/Q8 et les schémas de sortie sont ceux du plan préparatoire et de la SPEC, conservés.

## 9. Chemins possédés (deux lots, séquentiels)

### Lot A (lecteur, FIT, replay, causalité)

- `experiments/pca_info_online_native.py`
- `tests/test_pca_info_online_native.py`

### Lot B (rang, QP, Wiener, associations, exports, audit, runtime)

**Dépôt**

- `configs/pca_info_online_native.yaml`
- `experiments/native_reference_qp.py`
- `experiments/native_reference_qp.R`
- `experiments/native_reference_qp_wiener.py`
- `tools/ops/audit_stream32_native.py`
- `tools/ops/run_stream32_native.sh`
- `tools/ops/provision_stream32_native_r.sh`
- `tests/test_native_reference_qp.py`
- `tests/test_native_reference_qp_wiener.py`
- `tests/test_stream32_native_audit.py`
- `tests/r/native_reference_qp_parity.R`
- `docs/DEVIATIONS.md` : ajout seul, en français, entrées `C-native-qp-blockwise`, plus `C-native-qp-criticals` si MC est retenu.

**Hors Git (sous GO)**

- `/home/m53/JEPA-Drift-experiments/external/stream-32-native-r/`
- `logs/stream-32-native/a2/` (zone ignorée)
- Résultats synthétiques R22 sous `results/pca_info_online/native-r22-criticals-<tag>/` (nouveau répertoire, atomique, données synthétiques uniquement)

**Interdits.** Aucune modification de :

- `experiments/pca_info_online.py`, des noyaux, des producteurs D6/T7 ;
- `prompts/streams/`, `INDEX`, `master`, `EXPECTED_IDS`, `tools/check_prompts.py` ;
- `configs/FROZEN.json`.

Les fichiers `prompts/*` (SPEC, plan, GO, reçus, wrap-up) appartiennent à Codex. Le lot B importe le lot A ; l'inverse est interdit.

## 10. Séquence TDD RED/GREEN et commandes proposées

### 10.1 Gabarit de commande (proposé, non exécuté)

Variables : `S32N_ENV="OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 MPLBACKEND=Agg"`.

```bash
( flock -n -E 75 9 || exit 75
  timeout -k 30 <mur> prlimit --cpu=<cpu> -- env $S32N_ENV \
    .venv/bin/python -m pytest <tests> -q -p no:cacheprovider \
    --basetemp=/tmp/s32n-bt-<uuid4> \
    > logs/stream-32-native/a2/tdd/<step>-<red|green>.log 2>&1 9>&-
  echo $? > logs/stream-32-native/a2/tdd/<step>-<red|green>.rc ) 9>>"$LOCK"
```

- **RED** : code de sortie non nul sur les tests ciblés. Journal et SHA consignés avant toute implémentation.
- **GREEN** : code 0, sans skip.
- Après la construction du lanceur (B-06), cette commande est relancée via `tools/ops/run_stream32_native.sh tdd --lot <A|B> --step <id> --phase <red|green>`.
- Tests R : `run_stream32_native.sh r-test --lib <official|p1|p2|p1p2> --case <id>`, qui exécute `Rscript --vanilla tests/r/native_reference_qp_parity.R` sous bwrap.

### 10.2 Lot A

| Étape | RED (exemples) | GREEN |
|---|---|---|
| A-01 | `test_read_span_trace_within_authorized_offsets` (C et Fortran, coupure en milieu de colonne, lecture courte, remplacement ou troncature, lien symbolique, refus ≥ 2020, faux gel, aucune extraction globale) | Trace exacte des appels `pread` ⊂ intervalles autorisés |
| A-02 | `test_calendar_matches_spec` (starts, époques, 65 séances d'embargo non doublées, intersections A/B, plafonds §2.1) | Valeurs SPEC exactes |
| A-03 | `test_fit_invariance` (modifier CAL/EVAL ne change pas le FIT, modifier EVAL ne change pas CAL), SPD, écarts, orientation, projection D6 à signes unitaires | — |
| A-04 | Parité `online_masks`/`masked_scan` avec l'oracle scalaire : H ∈ {1, 128, 129, 188, 191, 249, 250}, ex aequo, zéro et constant, B=0 refusé, non-fini refusé, suffixe empoisonné, prior H250 sur le reliquat | Égalité ; noyaux historiques identiques à l'octet |
| A-05 | `first_hit` au jour 1, au jour H_obs, -1 ; continuation shadow ; réinitialisations à froid ; partage de `score_id` entre les deux seuils du pont sans nouveau scan | — |
| A-06 | Test de non-importation (AST) et invariance L0 à des catalogues canaris | — |

### 10.3 Lot B

| Étape | RED (exemples) | GREEN |
|---|---|---|
| B-01 | Rangs n=18 refusé, n=19 r=0, 151/6, 189/8, tous ex aequo, `nextafter` non fini ; seuils D6 au bit près via le manifeste | — |
| B-02 | R2.1 sur sorties brutes synthétiques : WDmax fini avec CV NA ; WDmax NA ; SEQ atteint NA, absent ou avec CV NA ; sélection NA avec `estimation=NULL` ; vrai zéro ; `y_rows` erroné ; rupture au bord ; `no_room` ; non-convergence ; mauvaise partition ; warning inconnu | Verdicts du registre |
| B-03 | R5/R6/Q3–Q6 : contre-exemple où l'appariement glouton échoue ; bascule PRETRIGGERED/MATCHED ; changement d'époque ; entrée dans le périmètre ; voisin `next_onset` ; IC manquant ; T15 zéro et T10 non vide ; cohorte H60 vide ; dénominateur 0 ; isolation Q7 ON/OFF | — |
| B-04 | Exports via `save_fair_csv`, aller-retour exact, clés uniques, NA et sentinelles, tables vides avec en-tête | — |
| B-05 | Auditeurs PRE_EVAL/FINAL indépendants, falsification (seuils, dates, scores, identités, compteurs), GO ou scellé étranger, cycle d'identité | — |
| B-06 | Lanceur : verrou 75, FD9 fermé chez les enfants, drainage, registre de budget, admission refusée au-delà du résiduel, reprise d'une unité scellée, refus de tuning ; essai à blanc du provisionnement dans `/tmp` | — |
| B-07 | Noyau Wiener : oracle exhaustif (n ≤ 16, q=2), χ² ponctuel, monotonies réseau et trim, retournement temporel, cohérence conjointe et rupture unique, quantile par statistique d'ordre, CP exact recalculé, aller-retour du générateur de littéraux R | — |
| B-08 | Opération P0, puis adaptateur R et témoins officiels | — |
| B-09 | P1 : Kronecker de petite taille contre action par blocs, transpositions, singularité et tolérance, parité de chaîne, absence de TK×TK | — |
| B-10 | Opérations fit 1 des sondes, puis R22 (B-07 au vert requis), puis décision, puis P2 et combiné (tests de commutation), puis fit 2 des sondes | — |
| B-11 | Intégration de bout en bout sur fixtures N239/K20/H250 : deux FIT, deux CAL, trois politiques, pont à deux seuils, trois états QP (vide, avec ruptures, indisponible), plus le catalogue de sonde ; interruption et reprise | — |
| B-12 | `make check` complet (< 5 min), descripteur, reçu A2 | — |

## 11. Phases, autorités et signatures

| Phase | Autorité | Ouvre | N'ouvre pas |
|---|---|---|---|
| Mandat 01 (actuel) | Transmission du prompt | Ce plan, audit et enregistrement par Codex, reçu A1, projet de GO technique non signé | Toute écriture applicative, R, simulation, lecture de valeurs, commit/push, J4 |
| Mandat 02 / A2 | `TECHNICAL_GO` écrit, signé et borné | §5–§10 et attestation par hash seul des 3 spans | FIT, scores, CAL réels, QP natif, valeurs ≥ 2020 |
| Mandat 03 | `NATIVE_PRE2020_GO` liant `design_id` | Chaîne de production unique, sans GO par tranche | Post-2019 |
| Mandat 04 | Réception écrite | Wrap-up (anglais, six sections), commit et push selon les règles | — |
| Mandat 05 | Demande documentaire distincte | Audit documentaire J4 | Gel, activation J4, valeurs ≥ 2020 |

### Champs du projet de TECHNICAL_GO

1. **Acceptation explicite** : « J'accepte le projet d'amendement R2.2 [chemin], SHA-256 `06cbf22fd152cf60241595b8c57645036415d9f855c387debdf6101f843ca91d`, et autorise sa qualification exclusivement en A2, sans préjuger de son issue. »
2. **Identités** : contrat v4.1 (SHA), SPEC (SHA recalculé, I1 levée), plan A1 avant intégration (digest), reçu A1, base et worktree.
3. **Lots** : chemins possédés §9.
4. **Exception R** : préfixe externe, réseau P0 conda-forge borné, bwrap ou isolation logique déclarée.
5. **Patch** : P1 autorisé (diff limité à `supft`/`suprft` et aux avis GPL). P2 conditionné à la règle §4.5 et à son contrat quatre colonnes (§15).
6. **Spans hash seul** :

   | Span | Octets au plus |
   |---|---:|
   | [1821,2571) | 1 434 000 |
   | [3275,4025) | 1 434 000 |
   | [4090,5031) | 1 799 192 |
   | Total | 4 667 192 |

   Protocole de lecture par colonne avec offsets, et trace.
7. **Enveloppe** §5, sous-plafonds R22, réserves LA et LB1 irrévocables, pas de transfert.
8. **R2.2** : règle de dimensionnement §4.6 (acceptée ou refusée), famille F, marges, règle de discrétisation, décision §4.5, choix `T10_UNAVAILABLE_ALLOWED` (défaut non signé).
9. **Seuils de parité** `rtol=1e-8`, `atol=1e-10` et `NUMERIC_DECISION_BOUNDARY`.
10. **Registre R2.1.**
11. **R3 OFF. Schémas R7/Q8. Fixtures Q5/Q6/Q7. Mode par catalogue** (DESCRIPTIVE_ONLY ; T10 descriptif). Pont prévisionnel.
12. **Mention** : `TECHNICAL_GO = GRANTED` pour ce seul périmètre (signature du chercheur).

### Champs prévus du futur GO scientifique (préparés en A2)

- `reference_requirement=REQUIRED_FOR_BENCHMARK`
- `resolution_sensitivity=TRIM10`
- `date_sensitivity=LOCAL_PLUS_MINUS_20 + MODEL_INTERVAL_IF_QUALIFIED`
- `event_aligned_diagnostic=OFF`. ON est recommandé si son coût est mesuré et réservé : ≤ 120 s CPU, 180 s mur, 1 Gio, 0,1 Gio, audit inclus.
- `ALLOW_PARTIAL_L0_WITHOUT_L2` : décision explicite distincte.

## 12. États et arrêts

| Condition | État ou action |
|---|---|
| I1 non levée, identité non attestée | `A1_BLOCKED` |
| Plan audité, L2 planifiable via R2.2 | `A1_READY_FOR_REVIEW` (proposé) |
| GO manquant ou étranger, lecture interdite, écart d'intégrité, budget dépassé, conflit de propriétaire, audit d'intégrité FAIL | Arrêt fail-closed C9, preuves conservées, reçu |
| Écriture P0 hors préfixe | Arrêt P0, demande d'autorisation |
| Témoin officiel ou parité P1 en échec | `mechanical_status=FAIL`, puis `QP_UNAVAILABLE_TECHNICAL` |
| Correspondance W1 non établie, historique incohérent, discrétisation qui change le verdict, budget R22 insuffisant | `R22_SUSPENDED_*`, domaine `NOT_ATTESTED` |
| Aucun jeu retenu | `A2_REFERENCE_IMPLEMENTATION_BLOCKED`, plan de réparation borné ou demande explicite de livraison partielle |
| T15 qualifié et mesuré, T10 qualifié ou indisponible par règle signée | `A2_READY_FOR_PRE2020_GO` |
| Autre défaut A2 | `A2_BLOCKED` |
| Production : panne QP isolable | Livraison partielle L0/L1 seulement si préautorisée, sinon point sûr et reçu |
| Zéro rupture valide, absence d'alarme, classement défavorable, peu d'époques | Résultat recevable, aucun arrêt ni tuning |

## 13. Registre des obligations A2

Abréviations : TG = `TECHNICAL_GO` ; NPG = `NATIVE_PRE2020_GO`.

| ID | Obligation | Preuve attendue | Protocole | Autorité | Arrêt |
|---|---|---|---|---|---|
| O-01 | Identités | SHA recalculés (SPEC, plan, reçu) | Codex, avant GO | Codex | `A1_BLOCKED` |
| O-02 | Confinement P0 | Trace strace, verrou explicite, `sessionInfo` | §5.5 | TG | Arrêt P0 |
| O-03 | Témoins officiels | Égalité à la précision publiée | GAUSS `data1`, `test-gauss.R` | TG | `QP_UNAVAILABLE_TECHNICAL` |
| O-04 | Graphe et allocations Q1/Q1.1 | Inventaire des appels, profil mémoire, aucun autre TK×TK | Lecture du code et profilage mémoire R à T=330 | TG | Pas de fit T941 |
| O-05 | Parité P1 | Tableau des écarts, frontières | Q2.3 | TG | Mécanique FAIL |
| O-06 | Garde R2.1 | Tests RED/GREEN B-02 et R | §10 | TG | Catalogue inadmissible |
| O-07 | Échelle et q* | Table code ↔ formule | §3.3 | TG | R22 suspendu |
| O-08 | Objectif de datation | Formule effective, rôle de `dating_M2` | Lecture et témoin | TG | R22 suspendu |
| O-09 | Lemme de domination | Démonstration et test T̂ ∈ Λ, traitement de V̂ | §3.2 | TG | R22 suspendu |
| O-10 | Forme SEQ, inclusion, arrondis | Démonstration et cellules C/Z | §4.3–4.4 | TG | R22 suspendu |
| O-11 | Historique et identification d'échelle | 30 cellules cohérentes, facteur unique | §4.8 | TG | R22 suspendu |
| O-12 | Noyau Wiener | Tests oracle verts | B-07 | TG | Aucun tirage |
| O-13 | Pilote et dimensionnement | Coûts mesurés, caractéristique opérationnelle exacte, effectifs figés | §4.6, §5.2 | TG | `R22_SUSPENDED_RESOURCE_LIMIT` |
| O-14 | Scellé de construction avant validation | `R22_CONSTRUCTION_SEAL` | §4.5 | TG | Validation interdite |
| O-15 | Validation unique et décision | Bornes CP, verdicts | §4.5 | TG | L2 bloqué |
| O-16 | Discrétisation | U_flip, enveloppe | §4.7 | TG | Suspension |
| O-17 | Taille finie HAC | Statistiques des nuls de sonde | §5.2 | TG | Suspension si absente |
| O-18 | Seuils du backend | `backend_id`, P2/combiné | §6 | TG, puis NPG | Pas de L2 |
| O-19 | Sondes par trim | CPU, mur, RSS, disque mesurés | §5.3 | TG | T15 non mesuré : bloqué |
| O-20 | Statut du domaine par trim | `ATTESTED_OFFICIAL`, `ATTESTED_MC_CRITICALS` ou `NOT_ATTESTED` | Reçu R22 | TG | — |
| O-21 | Lecteur et spans | Trace et digests par rôle | A-01, §11 | TG | Arrêt C9 |
| O-22 | Noyaux historiques | Identité à l'octet, parité | A-04 | TG | Arrêt |
| O-23 | Rang | Tests B-01 | §2.4 | TG | Arrêt |
| O-24 | Non-fuite | Invariance L0 au bit près | A-06, B-03 | TG | Arrêt |
| O-25 | Indépendance des audits | Rejeu, tests de falsification | B-05 | TG | Arrêt |
| O-26 | Identités sans cycle | Descripteur, tests | §8 | TG | Arrêt |
| O-27 | Runtime | Verrou, drainage, reprise | B-06 | TG | Arrêt |
| O-28 | Exports | Aller-retour, schémas | B-04 | TG | Arrêt |
| O-29 | Pont | `BRIDGE_EXPECTED_ATTESTABLE` ou `BRIDGE_UNAVAILABLE_PREGO`, sans FIT | Chaîne de provenance des témoins | TG | B continue |
| O-30 | Droits de diffusion des scores | Preuve, ou sorties locales seulement | Inventaire | NPG | Publication réduite |
| O-31 | Absence de skip, `make check` | Journaux | B-12 | TG | Pas de `READY` |
| O-32 | Projet de GO scientifique | Descripteur, `design_id`, budgets mesurés × 1,5 | §8 | NPG | — |
| O-33 | Licence des patches | Avis GPL, hors Git | §6 | TG | Pas de versionnement |

## 14. Hors périmètre et garde-fous

- **Aucune activité post-2019.** Aucune valeur ni empreinte ≥ 2020, y compris par hash du fichier complet.
- **J4.** Pas de `FROZEN.json` de façade, pas de `--write`, pas de gel projet. L'audit J4 relève du mandat 05.
- **D6 et T7.** D6, T7 et le gaussien restent intacts.
- **Registre historique.** Pas d'ajout au registre ni de `prompt-*.md`.
- **Exclusions de méthode.** Pas d'EUROFIDAI, pas de nouveau D6, pas de CAL10k ni d'écran R3.
- **Isolation.** Aucune mutation des autres worktrees, environnements (Trading, `.venv`, R système, `conda-torch.lock`) ou configurations globales.
- **Phase B.** Uniquement après GO écrit et revue contradictoire. Agents Claude Code sur fichiers possédés, `apply_patch` après lecture, résultats vérifiés. Code et chaînes d'audit en anglais, sans attribution IA.

## 15. Audit contradictoire Codex intégré

La réception documentaire couvre les contrats et la séquence A2 proposés. Les points suivants complètent le plan avant toute décision technique.

- **Paramètres et invariants.** Reprendre la SPEC intacte, les schémas R7/Q8 et les témoins détaillés du plan préparatoire archivé. Le seul appel QP admissible à terme est `sysbreak(cbind(z01,…,z20) ~ 1, data=dat, m=5, coef_breaks="all", brv=FALSE, robust="hac", prewhit=FALSE, hetq=FALSE, restart="none", test_level=.05, ci_level=.95, verbose=FALSE)`, avec `trim=.15/.10`, h=141/94 et garde externe R2.1. Fixer la provenance du champ q* dans le Wald à partir du code avant qualification. Conserver les bits des trois seuils D6 et tous les rôles, notamment les dates et intersections attestées dans la SPEC. Les spans hash-only, tests, installation et sondes n'ont aucune autorité en A1.
- **W1.** Une domination conditionnelle du Wald à la partition retenue par un supremum candidat ne suffit pas à identifier sa loi ou à attester le domaine des surfaces. Avant toute attestation, prouver le lien dans le conventionnement effectif, avec l'objectif effectivement optimisé par `dating_MLE` et les redatations `dating_M2`, les limites uniformes pertinentes, la normalisation et les hypothèses SEQ. Distinguer égalité et simple borne. Si la preuve n'établit qu'une borne pour des cellules appelant l'équivalence, suspendre R2.2 et soumettre toute proposition de régime conservateur distinct à une décision écrite. Une fixture ne solde pas cette obligation.
- **W2.** Figer avant ouverture des blocs la famille exacte, y compris les verdicts de grille. Allouer α_principal + α_grille ≤ 0,05 aux intervalles utilisés pour les verdicts principaux et les bornes de bascule. Annoncer la puissance nominale pour N seulement. Pour C, la règle supérieure simultanée `U95 <= 5 %` demeure la seule condition statistique. Une analyse de puissance C éventuelle doit utiliser des probabilités strictement sous 5 % déclarées avant validation. Les familles Z, ou cas L_j < 2h d'une partition mixte, restent des tests d'admissibilité hors taux pour les segments concernés. Conserver les cas limites 2h−1, 2h et 2h+1 dans les fixtures. Traiter séparément les diagnostics HAC finis et les bornes Wiener.
- **W3.** Les plafonds CPU de §5 sont des propositions. Inscrire les deux grilles, témoins, construction, validations, audit, drainage et versements P0 au registre avant GO. P0 peut être découpé en un provisionnement initial et une tranche réservée au build conditionnel P2/combiné après le sceau R2.2, dans son enveloppe et sans nouveau réseau pour ce build. Les plafonds mur couvrent le drainage. Les limites par processus et par fichier ne suffisent pas à borner tout l'arbre ni le disque cumulé. Démontrer les bornes agrégées du groupe et de la zone écrivable ou refuser l'admission. Aucun transfert entre lignes ou sous-plafonds.
- **W4.** Dans sysbreak 1.1.0, `cvlrmat()` et `wdmax()` exigent quatre colonnes, avec 95 % en position 2. P2 conserve cette forme. Fournir exclusivement la colonne 95 % attestée et rendre indisponibles les trois autres dans ce backend privé, sous réserve de tests du chemin complet `cvlr`/`cvwd`/`supseq` → `wdmax` → `brsel` → `tcols`. L'adaptateur refuse tout niveau hors .05 avant le dateur. R2.1 valide la colonne active et la sélection explicite, sans seuil de substitution, publication hors domaine, ni mélange avec les surfaces officielles. La parité du combiné porte sur les statistiques brutes à mécanique et partitions identiques. WDmax pondéré, décisions et estimation au nombre retenu sont vérifiés séparément dans leur convention. Sceller l'arbre, ses métadonnées et ses avis GPL selon le diff réellement autorisé. Toute extension du patch doit être spécifiée et approuvée avant écriture.

Ces corrections documentaires ne constituent ni une preuve A2 ni un GO. Conserver `critical_domain_status=NOT_ATTESTED` et `reference_status=UNAVAILABLE` pour T15 et T10, `DESCRIPTIVE_ONLY`, `native_assumptions_status=NOT_ESTABLISHED`, R3 OFF, Q7 OFF et T7 `PENDING_POST_FAST_FORWARD`. `TECHNICAL_GO = NOT_GRANTED` et `NATIVE_PRE2020_GO = NOT_GRANTED`.

## 16. Décision GO intégrée

Le §1 de `prompts/amorcage-32-native_A2.md` accorde `TECHNICAL_GO = GRANTED` pour le seul mandat A2. La décision signée est reproduite dans `prompts/GO-stream-32-native.md`. Le §0 de l’amorçage régit l’orchestration A2. Les statuts d’autorisation des sections précédentes décrivent la clôture A1.

SHA-256 du plan A1 accepté avant intégration `fb189f7b8e23a43b981e805d3b73e1d4d9a3f7649f0245f1ef02827aff7ec194`. L’empreinte après intégration est enregistrée dans `prompts/RECEIPT-stream-32-native-A2.md`.

Le préflight A2 constate une empreinte directe de 63 caractères pour la SPEC dans l’amorçage signé. Le reçu A2 lie les empreintes signées et recalculées et consigne l’arrêt pour confirmation écrite de l’empreinte complète et indisponibilité de la contre-revue Claude Code.

La décision accepte l’amendement R2.2 et le dimensionnement du §4.6, fixe `T10_UNAVAILABLE_ALLOWED = TRUE` et confirme les lots, plafonds, tolérances, exceptions R et spans hash-only consignés dans le GO. A2 doit encore produire les preuves pour chacun des trims. `NATIVE_PRE2020_GO = NOT_GRANTED`.

END_OF_NATIVE_PLAN
