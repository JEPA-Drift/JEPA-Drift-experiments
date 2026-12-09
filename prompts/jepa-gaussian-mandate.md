## Piece jointe : 01_CONTRAT_COMMUN.md

# Contrat commun d'orchestration - P et J

## C0. Autorité et rôle de Codex

Tu es Codex, superviseur, auditeur et intégrateur. Le mandat remis par le chercheur demande des implémentations ; il ne vaut pas autorisation implicite de campagnes scientifiques.
Lire d'abord, dans le checkout effectivement utilise : `AGENTS.md`, `CLAUDE.md`, `prompts/Protocole Codex.md`, puis les autorités plus recentes applicables au périmètre. `AGENTS.md` est decrit comme un lien relatif vers `CLAUDE.md` : vérifier plutot que supposer.

`SOURCE_VERIFIEE` : le protocole distant inspecté fait déléguer le code applicatif a Claude Code et reserve a Codex la supervision. Respecter ce partage. Ne pas generaliser a tous les chantiers une exception d'ecriture Codex propre a une ancienne mission. Si Claude Code ou les droits nécessaires sont absents, enregistrer `BLOCKED_DELEGATION` ; une autre repartition exige une décision explicite.

Le lancement d'un START autorise l'audit de sources, la préparation documentaire et la demande de worktree ; il permet a Codex de preparer un GO technique et, selon la délégation effective du chercheur/protocole local, de le prononcer après revue contradictoire. Il ne permet pas de s'auto-attribuer un GO scientifique. Ne pas prendre un modèle de GO pour un GO signe.

### Migration v2 (9 décembre)

P v2 remplace la spécification P du 8 décembre ; un GO ancien ne se transfère pas. R (robustesse D6) est une option séparée, aucune exécution via START_01/02. Le contenu scientifique J est inchangé ; un mandat J déjà signé ne doit pas être relancé ni muté du seul fait de cette révision. Si un START ancien a déjà été lancé, auditer état/locks/identités et isoler le nouveau design ; ne jamais écraser les résultats ou les preuves v1. 

## C1. Base et non-régression

Base distante inspectée : `754a14c37831f7ef380fe45fd7506236e5fb60ab`. Au lancement, vérifier le distant et le local ; si la base a avance, produire le diff pertinent et une nouvelle base commune pinnee. Ne pas détruire l'historique pour revenir a cette base. Ne jamais effacer les fichiers non suivis d'un autre agent, faire de reset --hard, clean -fd, force-push ou suppression automatique d'un verrou.

Interdits : modifier les kernels historiques scellés pour faciliter le nouveau protocole ; regenerer les anciennes expériences ; reecrire un CSV historique ; corriger silencieusement les données ou anciennes caractéristiques. Les nouveaux consommateurs utilisent les primitives publiques existantes ou des adaptateurs nouveaux, avec tests de parite.

Conserver notamment les sorties E2/J1 binaires historiques et leurs empreintes ; la valeur e315e537... appartient a une source historique, pas a un hash calculé dans cette session. Calculer et enregistrer les SHA-256 réels sans en inventer.

## C2. Séparation des accès

P : accès natif seulement sous le GO qui definit sources, colonnes, dates, spans physiques et sortie autorisée. Date maximale de nouvelles observations : 2019-12-31. Une lecture complète suivie d'un filtrage en mémoire viole cette borne. NPY Fortran : utiliser le lecteur borne déjà qualifie ou un adaptateur teste avec traces de lectures. Parquet : vérifier les bornes des row groups ; CSV : lire en flux sans ingester le suffixe interdit. Aucun nouveau telechargement de cours ni reconstruction totale via les anciens loaders sans autorisation.

J : aucun accès aux rendements, prix, labels ou caractéristiques réels. Les données sont generees en mémoire depuis une spécification synthétique. Lire des sources de code et rapports est permis ; monter ou ouvrir les matrices réelles ne l'est pas.

`configs/FROZEN.json` ne doit pas être fabrique, affaibli ou contourne pour ouvrir 2020+. Aucune exposition EUROFIDAI. Aucun secret/auth.json/token d'agent dans les logs. Les matrices brutes et exports natifs fins restent locaux tant que leur diffusion n'est pas autorisée.

## C3. Environnement et exécution

Code scientifique via `.venv/bin/python` après vérification de son origine et de ses versions ; jamais le Python Trading seul. Avant imports numériques : `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_CBWR=COMPATIBLE`, `PYTHONHASHSEED=42`. Pour Torch, vérifier le pont existant vers l'environnement pinne et la disponibilité effective ; pas d'installation/mise a jour dans un environnement utilise par l'autre chantier.

`jepadrift/monitors/` reste NumPy-only ; `jepadrift/jepa/` n'importe ni moniteurs ni injection. Eviter une modification commune de `pipelines.py` : entraînement/extraction et évaluation peuvent communiquer par artefacts types ; les nouveaux runners consomment les kernels historiques sans les modifier. Toute nouvelle exception d'architecture doit être proposée, pas supposee.

Générateurs aléatoires locaux, namespaces distincts (chantier, rôle, fit, seed apprentissage, trajectoire). Pas de hash Python non stable pour dériver les graines. Les résultats ne doivent pas dependre de jobs/chunk_size. Partager les identités de trajectoire entre méthodes comparees, jamais entre rôles indépendants.

## C4. Machine d'état

`DISCOVERED -> PLAN_DRAFT -> PLAN_REVIEWED -> TECHNICAL_GO -> IMPLEMENTED -> QUALIFIED -> AWAITING_SCIENTIFIC_GO -> SCIENTIFIC_GO -> RUNNING -> AUDITED -> RECEIVED -> INTEGRATED`.

États d'arrêt explicites : `BLOCKED_DATA`, `BLOCKED_DELEGATION`, `BLOCKED_SOURCE`, `BLOCKED_BUDGET`, `BLOCKED_INTEGRITY`, `REFERENCE_ZERO`, `REFERENCE_SMALL`, `REFERENCE_UNAVAILABLE`, `NULL_FAILED`, `MODEL_DEGENERATE`. Un arrêt scientifique n'efface pas un succès technique ; un succès technique ne vaut pas succès scientifique.

La qualification peut exécuter des fixtures et un profilage synthétique borne sans lecture du test scientifique. Tout Monte Carlo de qualification au-delà des fixtures/profilage doit être expressément borné et autorisé ; distinguer strictement ces fixtures d'un pilote scientifique et ne pas publier leurs performances comme résultats.

## C5. Revue puis délégation

Phase A Claude Code : session propre, lecture seule et mode Plan natif ; desactiver Skill et commandes slash comme le prescrit le protocole du dépôt. Injecter explicitement le périmètre, les interdictions de données et les fichiers possédés. Examiner `claude --version`, `claude --help` et les options disponibles avant d'utiliser model/effort. Ne pas inventer une version ou remplacer silencieusement un modèle indisponible.

Codex capture le plan a `prompts/plans/plan-<reference>.md`, fait une revue contradictoire documentee, puis enregistre le GO technique applicable. Phase B : sous-agent d'implémentation dans le worktree propre, TDD et ecritures bornées par chemins. Le contrôle de processus inclut un reçu d'exit code ; un simple fichier .status_done n'est pas une preuve de succès scientifique.

Une revue indépendante doit recalculer au moins une petite fixture et les reductions finales sans importer les décisions finales du producteur. Utiliser un second contexte de revue, pas une simple relecture de son propre statut PASS. Ne pas citer des tests qui n'ont pas été exécutés.

## C6. Gel scientifique et reprises

Avant GO scientifique, figer : périmètre ; estimands ; cohortes ; géométrie ; détecteurs ; règles de calibration ; référence de labels ; dates ; seeds ; code/imports transitifs ; environnements ; compte des cellules ; plafonds CPU/GPU/mémoire/disque/temps mural ; règles d'arrêt. Hacher le descripteur canonique, sans le GO lui-même, les chemins locaux ou une empreinte future.

Le GO reprend `design_id`, le hash du plan, le hash de la spécification et le budget observé/projete, sans circularite. Les budgets des templates sont null tant qu'ils ne sont pas renseignes a partir du profilage. Une enveloppe non chiffrée interdit RUNNING.

`AUTO_RESUME_WITHIN_ENVELOPE` : une fois approuve, Codex peut reprendre uniquement les partitions manquantes sous même design, mêmes sources, même recette et budget résiduel positif. Recalculer les vérifications de filiation et enregistrer la reprise. Ne pas demander une nouvelle signature pour chaque tranche. Changement de code scientifique, de seuil, de fréquence, de filtre, de données, de famille de ruptures ou de budget : nouvel amendement/GO avant poursuite.

Les sorties utilisent un nouveau repertoire par design ; ecriture atomique, journaux de phase, schémas et hashes. Relecture CSV en float_precision="round_trip" lorsque des float64 sont scellés. L'absence de fichier distinguee d'une table valide vide. Zero n'est jamais remplace par NA, ni NA par zero.

## C7. Concurrence et verrouillage

Coordination unique pour la reservation des noms, l'environnement et l'intégration. Deux worktrees, deux index, deux journaux, deux namespaces de sorties. Code/plan peuvent avancer en parallèle, sous budgets de sous-agents fixes.

Par défaut, **un seul calcul scientifique lourd par hote** avec le verrou global canonique du dépôt principal ; ne pas creer deux verrous indépendants ayant le même nom dans deux worktrees. Le contrôleur detient le lock pendant toute la vie du job et de ses descendants. Pas de re-acquisition du même flock dans l'enfant : transmettre l'autorité/FD ou interdire la prise imbriquee. Vérifier le drainage avant liberation.

Le superviseur LLM ne garde pas ce verrou pendant qu'il attend un GO humain ou qu'il génère un plan. Les tests numériques coûteux et reindexations partages sont eux aussi coordonnes. Parallélisme scientifique sur deux quotas isoles seulement après preuve de reservation conjointe CPU/RAM/GPU et amendement explicite. Pas de time estimates inventees ; utiliser les mesures.

## C8. Clôture

Reprendre les règles courantes de CLAUDE.md : wrap-up, reindexation appropriee, qualification, staging explicite, commit anonymise sans identifiant personnel, rebase/push série vers main et vérification distante. Les règles inspectées n'imposent plus make check avant chaque commit ni un nouveau GO de publication ; ne pas reintroduire ces contraintes historiques.

Cependant make check reste la qualification finale. Si certains tests lisent des données non autorisées, NE PAS les lancer ni appeler leur absence un PASS complet : demander/appliquer une qualification bornée explicitement approuvee, lister les tests reportes et séparer la dette historique des nouveaux défauts. Une insuffisance ancienne n'est ni corrigee en cachette ni oubliee.

Les changements de `docs/MAPPING.md`, `docs/DEVIATIONS.md`, `prompts/streams/INDEX.md`, du master de prompts, de Makefile et des environnements sont integres par la seule coordination depuis des fragments propres a chaque branche. Une qualification peut ne pas necessiter de modification de tous ces fichiers ; pas d'ajouts de ceremonie sans usage.

Un résultat négatif conforme peut être reçu. Une violation d'intégrité ne peut pas l'être. Le reçu final indique ce qui a été code, exécuté, vérifié, observé, laisse non teste, et les chemins/hashes réellement produits.

---
## Piece jointe : specs/JEPA_GAUSSIEN.md

# Spécification J - premier pipeline JEPA gaussien

## J0. But et limites

**DECISION_DE_CADRAGE.** Implémenter un comparatif propre qui isole la representation : PCA versus JEPA, sur les mêmes observations gaussiennes, avec le même détecteur de changement de moyenne, des calibrations indépendantes et des trajectoires appairees. Le gain JEPA est une hypothèse, pas un critère de réception du code.

Aucune dépendance aux dates Pagan-Sossounov ou aux rendements réels. Aucun accès aux fichiers de données réelles, aux anciennes matrices de campagnes D1-D7, a 2020+, EUROFIDAI ou aux tableaux de labels natifs. La réutilisation du code des générateurs synthétiques D5 et la lecture des rapports sont permises ; les nouveaux tirages restent propres au chantier J.

Sur une loi gaussienne linéaire, une representation neurale n'a aucune supériorité universelle attendue. La PCA et une prédiction linéaire des variables masquees sont des comparateurs nécessaires. Les observations sont i.i.d. dans le temps : le prétexte principal est **transversal au même jour**, non une prédiction de demain.

Ce chantier livre d'abord code + qualification + pilote descriptif sous GO. Une campagne complète et une conclusion confirmatoire nécessitent une extension distincte.

## J1. Réutilisation du socle existant

SOURCE_VERIFIEE : `ca_tjepa.py` fournit token MLP, trois couches d'attention de largeur64, quatre têtes, FFN256, goulot d=2/4/8/16, prédicteur cache128 vers64, cible EMA, vues impaire/paire, neutralisation du marché sur les actifs visibles et perte variance/covariance. Le chemin financier d'apprentissage utilise des dates de validation et quatre caractéristiques qui n'existent pas dans une simulation gaussienne brute.

Ne pas lui fournir des caractéristiques réelles ni des dates synthétiques presentant artificiellement un vrai split 2014/2016. Réutiliser les primitives numériques/backbone, creer un adaptateur synthétique par indices de rôles et une provenance `synthetic:gaussian-pca-info`. Les anciennes fonctions et leurs hashes restent inchanges. `jepadrift/jepa/gaussian_adapter.py` ne doit importer ni injection ni moniteurs.

## J2. Observations et ruptures

**PROPOSITION_A_GELER.** Pilote N=239 ; vérification technique N=32. Réutiliser la construction spectrale gaussienne des expériences PCA : frame orthonormal V, spectre lambda et source exacte du générateur pinnees. Générer des bruits i.i.d. G_t~N(0,I_N), puis X_t=V sqrt(Lambda) G_t (convention lignes/colonnes vérifiée dans le code). Aucun paramètre de population n'est fourni a l'encodeur, au choix des axes, a l'arrêt precoce ou aux seuils.

Saut permanent : X_t^alt=X_t+Delta pour t>=tau. Primaire tau=1 et H=250 pour compatibilite historique. Delta est tire une fois par trajectoire et maintenu jusqu'a la fin. Il est injecte dans les observations, jamais directement dans le latent.

Quatre familles, enumerees avec leurs vrais supports de population :

| Nom humain              | Support              | Construction                                      |
| ----------------------- | -------------------- | ------------------------------------------------- |
| Diffuse                 | PC2-PC21             | Direction uniforme sur la sphere, norme sqrt(0.5) |
| Faible variance         | PC18-PC21            | Quatre coefficients +/-sqrt(0.5/4)                |
| Non consécutive         | PC3, PC9, PC17, PC21 | Mêmes modules, signes indépendants                |
| Premiers axes résiduels | PC2-PC5              | Mêmes modules, signes indépendants                |

b est le vecteur du saut en coordonnées de population standardisees ; Delta=V sqrt(Lambda)b. Force totale 0.5*||b||^2=0.25 nat/observation sous ce modèle gaussien. Ce n'est ni 0.25 de rendement ajoute a chaque actif ni la KL du latent non linéaire. Les informations oracle sont reservees aux diagnostics offline etiquetes comme tels.

La variante tau>1 et les changements de covariance sont hors pilote primaire ; livrer les interfaces/test-unitaires qui les rendent possibles sans publier de performance non mesurée.

## J3. Rôles et tailles proposés

Toutes les lignes sont synthétiques et les tirages indépendants entre rôles. Les différentes representations recoivent les mêmes observations d'un rôle, et les détecteurs partagent les mêmes trajectoires d'évaluation.

| Rôle        |                              Pilote propose | Fonction                                                           |
| ----------- | ------------------------------------------: | ------------------------------------------------------------------ |
| REP_TRAIN   |                   1 000 observations i.i.d. | Apprentissage réseau, RMS/facteur, PCA et autres representations   |
| REP_VALID   |                     500 observations i.i.d. | Choix de l'époque uniquement par perte prétexte, pas par délai ALT |
| READOUT_FIT |                   1 000 observations i.i.d. | Moyennes/échelles des sorties latentes et PCA, après gel du réseau |
| DEV_NULL    |                       200 trajectoires x250 | Diagnostics de developpement ; aucun reglage sur CAL/HOLD/ALT      |
| DEV_ALT     |            20 trajectoires x250 par famille | Vérification du fonctionnement, non comparaison finale             |
| CAL         | 199 trajectoires x250 par cellule effective | Seuil empirique par rang visant5%                                  |
| HOLD_NULL   |                       399 trajectoires x250 | Vérification externe des fausses alarmes                           |
| ALT         |            50 trajectoires x250 par famille | Délai/censure appaires, lecture descriptive                        |

Pilote : un fit et une seed d'apprentissage, d=8, un prior fixe. Ces effectifs servent a rendre le premier pilote borne, pas a prouver une equivalence FPR de précision +/-1 point. Si le profilage montre un depassement, reviser le plan et le GO **avant** de lire HOLD/ALT ; ne pas diminuer les effectifs en cours de campagne ni s'arreter quand le résultat convient.

Les fixtures techniques sont encore plus petites (N=32, 2 époques maximum, quelques trajectoires H<=32) et ne portent aucune conclusion scientifique.

Extension préparée mais non lancee automatiquement : plusieurs fits indépendants et plusieurs seeds par fit, d=2/4/8/16, CAL/HOLD renforces dimensionnes prospectivement et limites explicites. Une multiplication de trajectoires du même fit ne remplace pas plusieurs fits. Definir alors l'inférence hierarchique et les contrastes avant production. Les résultats historiques a 10k/20k/2k ne sont pas convertis automatiquement en budget JEPA.

## J4. Les quatre entrées auxiliaires synthétiques

**PROPOSITION_A_GELER : identité de coordonnée, pas caractéristiques financières.** Pour l'actif synthétique i=0..N-1, theta_i=2*pi*i/N, C_i=(sin(theta_i),cos(theta_i),sin(2theta_i),cos(2theta_i)). C est fixe pour tous les jours et rôles, derive seulement de l'identifiant de coordonnée, sans vraie covariance, label de rupture, amplitude, signe ni information du futur.

Raison : le backbone existant sans encodage positionnel doit pouvoir distinguer les variables ; fournir quatre zeros indistinguables a tous les actifs changerait implicitement le probleme. Une identité fixe n'est pas une information privilegiee sur la rupture : la PCA connait déjà l'identité/ordre de ses colonnes.

Nommer la variante `JEPA_GAUSSIAN_ID4`, jamais "quatre caractéristiques financières". Le masquage synthétique principal est uniforme aléatoire parmi 30-50% des actifs presents, sans groupes pretendument causaux ou sectoriels. Comparer les cibles a un prédicteur utilisant seulement l'identité C, afin de detecter une solution qui apprendrait surtout les identifiants.

J01 peut proposer une adaptation plus fidele (par exemple un embedding d'identité), mais toute modification change la spécification avant le GO ; pas d'usage silencieux des vraies charges factorielles du simulateur comme caractéristiques.

## J5. Pretraitement, architecture et cible

RMS s_i=sqrt(mean_{REP_TRAIN}(X_i^2)), pas une volatilité recalibree chaque jour. u_i=X_i/s_i. b est l'axe principal de second moment des u d'entraînement, estime sans la covariance oracle. Toutes les échelles et b sont figés avant REP_VALID/READOUT_FIT.

Pour le sous-ensemble visible V d'une journee : f_V=(sum_{i in V} b_i*u_i)/(sum_{i in V} b_i^2+lambda_f), lambda_f=1e-3. e_i=u_i-b_i*f_V. Le contexte ne doit pas voir un facteur calculé avec les valeurs masquees. La cible utilise le **même f_V**, mais son encodeur voit tous les actifs presents.

- Entrée d'un token : [e_i,C_i1,C_i2,C_i3,C_i4], soit5 scalaires par actif, 239x5 avant masquage.
- Encodeur contexte : MLP5->64->64, puis 3 blocs self-attention, 4 têtes, FFN256, dropout0, GELU, normalisations historiques.
- Chaque actif visible a64 valeurs ; moyenne des tokens visibles ->64 ; projection64->d -> z_ctx. Au pilote d=8.
- Prédicteur d+4->128->64 : concatene z_ctx et l'identité du token masque i ; predit yhat_i.
- Cible y_i : embedding64 du token i produit par l'encodeur cible EMA, sans gradient, initialement copie du contexte.
- Perte prétexte : moyenne sur tokens masques et64 dimensions de (yhat_i-y_i)^2.
- EMA du contexte suivant la recette existante0.996->0.9995 ; les mises a jour de l'EMA suivent l'optimiseur, jamais le test.
- Regularisations anti-effondrement : variance et covariance des résumés impair/pair de la vue sans masque, coefficients1 et0.04, lambda_market=0 comme la configuration historique.
- AdamW lr1e-3, weight_decay0.01, lots de64 jours, maximum200 époques, patience10 sur REP_VALID. Un lot de64 jours n'est pas un encodeur temporel.

Les valeurs historiques ci-dessus sont des choix fixes repris, pas une recherche d'hyperparametres effectuee ici. J01 doit vérifier exactement les signatures dans le code pinne et enumerer les adaptations nécessaires au split par indices.

## J6. Extraction et signaux

Geler les poids avant toute calibration. Encoder une coupe du jour a la fois, sans fenêtre temporelle dans le réseau et sans mises a jour online. Pour tous les actifs presents, recalculer le facteur avec les poids b fixes ; g(u,C) est le résumé d dimensions du contexte sans masque.

o=(g(u,C)-g(-u,C))/2 ; e=(g(u,C)+g(-u,C))/2. C est identique dans les deux évaluations. Facteur de marché f conserve dans une colonne séparée.

Primaire de ce pilote de translations résiduelles : **o seul**, d dimensions. Les signaux pairs et le marché sont exportes/diagnostiques mais ne sont pas combines tacitement avec o. Une tête paire n'est pas exclusivement un capteur de covariance et une tête impaire n'est pas exclusivement un capteur de moyenne.

Sur READOUT_FIT, estimer puis figer le centre et l'écart-type de chaque coordonnée du readout. Appliquer le même type de normalisation aux representations comparees. Refuser les coordonnées numériquement dégénérées selon une tolerance absolue/relative gelée, plutot que leur ajouter du jitter. Pas de blanchiment/PCA aval du JEPA par défaut : une rotation changerait la signification de la sélection coordonnée.

La representation non linéaire n'est pas gaussienne par simple heritage du bruit X. La calibration empirique porte le contrôle a horizon fini sous la loi simulee conditionnelle au fit ; le score gaussien et qhat restent des modèles de travail. Ne pas annoncer une KL latente exacte ou une martingale gaussienne simplement parce que X est gaussien.

## J7. Comparateurs et séparation des effets

**PROPOSITION_A_GELER.** Tous les comparateurs utilisent REP_TRAIN et READOUT_FIT, et aucun n'utilise la direction Delta de test.

Comparaison primaire de representation a dimension egale : `JEPA_ODD8_FULL` versus `PCA_COMMON8_FULL`.

PCA_COMMON utilise le **même** pretraitement u et retrait du facteur estime que JEPA (tous actifs visibles a l'extraction), puis apprend une PCA du résidu sur REP_TRAIN. Conserver les huit axes de plus grande variance résiduelle. Ne pas appeler ce comparateur "PCA historique" : le pretraitement partage definit une nouvelle comparaison appariee.

Autres cellules proposées : `JEPA_ODD8_INFO`, `PCA_COMMON8_INFO`, `RANDOM_RES8_FULL`, puis deux ancrages historiques `PCA_HIST20_INFO` et `PCA_HIST20_FULL` sur la PCA des rendements avec PC2-PC21. Ces deux derniers reproduisent la **méthode** precedente sur les nouveaux tirages, pas ses valeurs numériques anciennes. Soit sept cellules détecteur dans le pilote.

Random : projection orthonormale de huit directions du résidu, fixee par seed sans Delta. Les comparaisons principales servent a séparer representation et sélection. Aucun PREFIX applique arbitrairement a un latent JEPA non ordonne comme s'il s'agissait d'un ordre spectral.

Diagnostic d'apprentissage : prédicteur constant et prédicteur identité-seule sur les mêmes cibles figées ; prédiction linéaire/ridge des variables masquees sur train/validation comme contrôle de structure gaussienne. Contrôle sans couplage résiduel pour mesurer le gain provenant uniquement des cibles EMA qui voient aussi le contexte. Les fixtures de contrôle ne deviennent pas des familles alternatives supplementaires de l'etude principale.

## J8. Détecteur, prior et calibration

Réutiliser `online_masks`/`masked_scan` generiques en K, sans modifier les wrappers historiques imposant 20. Le prior de travail est fixe a **0.0034068772765664954 par coordonnée dans toutes les cellules** du pilote pour eviter une modification cachee avec d ; un futur reglage par dimension sera une ablation distincte. Coût M(d,504) pour INFO, passé strict, fallback coordonnee0, W128. Scan sur toutes les origines de l'episode H250. Le réseau, sa normalisation, le prior et le seuil restent fixes pendant les trajectoires.

Pas de re-sélection du meilleur checkpoint sur les délais. Le jeu DEV ne choisit pas c dans ce premier pilote. Les anciens multiplicateurs1/4/16/64 ne sont pas reutilises comme un optimum connu du JEPA.

Par cellule, maxima CAL sur 199 trajectoires indépendantes du fit ; rang r=floor(alpha*(n+1))-1, h=nextafter(b,+inf), règle GE, alpha=.05. HOLD est nouveau et ne change aucun seuil. Le contrôle par rang suppose que CAL et la nouvelle trajectoire sont de même loi conditionnelle au fit ; c'est le cas vise par les rôles i.i.d. generes, pas une garantie sur le marché réel.

Rapporter FPR_H et bornes Clopper-Pearson ; qualification historique proposée : valide si borne superieure unilaterale95% <=.06, echec si borne inferieure>.06, sinon inconclusif. Rapporter les discordances et intervalles Tango apparies pour les paires predefinies. Avec 399 HOLD, l'inconclusion est attendue et ne se corrige pas en rajoutant des tirages après lecture.

RMST_H=mean(min(T,H)), censure, taux de détection par famille ; pas une moyenne conditionnelle aux seuls hits. Les délais sont en jours surveilles, première alarme1..H, -1 signifie absence, et une alarme au jour250 est une détection avec contribution250. Contrastes apparies et IC nominaux, strictement descriptifs et conditionnels au fit/seed. Pas de test multi-fits avec des répétitions internes traitees comme autant de réseaux indépendants.

La porte vers ALT est définie dans le GO : par défaut, echec de contrôle d'intégrité ou modèle dégénéré bloque ; `NULL_FAILED` bloque une revendication de gain. Un replay ALT diagnostique malgre NULL_FAILED n'est permis que s'il a été explicitement autorise avant HOLD et reste etiquete non revendicable. `NULL_INCONCLUSIVE` peut laisser continuer le pilote descriptif, sans confirmation a FPR comparables.

## J9. Tests d'apprentissage et non-fuite

J-T01 : covariance/moyenne du générateur dans des tolerances justifiees, séparation des seeds/rôles, injection persistante au bon instant, I_X=0.25 sur la covariance oracle uniquement en diagnostic.
J-T02 : apprentissage ne recoit ni Delta, ni famille ALT, ni vrais axes V, ni indices de labels PS ; C fixe sans dépendance a ces objets.
J-T03 : alteration des rendements masques ne change pas la sortie contexte (masque et C fixes) ; elle peut changer la cible. Facteur visible-only identique des deux côtés.
J-T04 : stop-gradient cible, EMA correcte, dimensions5/64/d/d+4/64, moyenne seulement des visibles, quantite masquee dans les bornes, lots avec moins de2 jours refuses.
J-T05 : parite o(-u,C)=-o(u,C), e(-u,C)=e(u,C) a tolerance fixee ; extraction deterministe et checkpoint round-trip.
J-T06 : empoisonner CAL/HOLD/ALT -> poids, s_i, b, normalisation READOUT_FIT et époques identiques ; empoisonner futur d'une trajectoire -> score/masque du prefixe inchanges.
J-T07 : colonne constante ou variance minuscule -> état explicite, pas de division par zero ni jitter clandestin ; diagnostics rang effectif/variance/energie hors diagonale sans assimiler absence d'effondrement a utilite de détection.
J-T08 : parite numérique du scan historique K20 ; generalisation testee K2,3,7,8,16,20, cas n=1/128/129/250 ; sous-ensembles et ties ; K1 statique si exposé.
J-T09 : seuils/calibration/HOLD indépendants, GE/nextafter, censure et alarme a l'horizon, cellules incompletes.
J-T10 : mêmes X/Delta par méthode, feature order/IDs cohérents ; aucun double comptage de seed comme fit. A poids figés, vérifier l'invariance de l'extraction aux lots d'inférence/jobs selon une tolerance numérique gelée, et l'identité des tirages selon jobs/chunk_size. La taille des mini-lots d'apprentissage reste fixe dans le design : la changer peut changer l'optimisation et n'est PAS une invariance requise.
J-T11 : reprise/checkpoint/manifest corruption et ressources/locks ; aucun import interdit depuis monitors/jepa.
J-T12 : les contrôles constant/identité-seule et sans couplage sont effectivement calculés ; la perte prétexte seule ne suffit pas a revendiquer une representation informative.

## J10. Architecture de fichiers proposée

`experiments/jepa_gaussian_data.py` : génération et artefacts par rôle.
`jepadrift/jepa/gaussian_adapter.py` : backbone/entraînement synthétique et extraction, sans moniteurs/injection.
`experiments/jepa_gaussian_train.py` : orchestration des fits/checkpoints.
`experiments/jepa_gaussian_eval.py` : lecture de representations/materialisations et scan/calibration, sans Torch obligatoire.
`experiments/jepa_gaussian.py` : commande de campagne delegant les étapes, sans creer un nouvel import croise interdit.
Tests, configuration et auditeur propres. Preferer un sous-ensemble plus petit de fichiers si l'architecture reste claire ; les fichiers et les contrats sont figés en J01.

CLI attendue : `--describe`, `--mode qualification|pilot`, `--config`, `--output-dir`, `--resume`, référence au GO. Un lancement sans GO scientifique ne doit pouvoir produire que des fixtures autorisées. Les sorties scellées distinguent rôle, outer_fit_id, train_seed, repr_id, policy_id, calibration_id, family, path_id et hash de trajectoire.

Exports : `training_metrics.csv`, `representation_diagnostics.csv`, `calibration.csv`, `null_checks.csv`, `null_pairs.csv`, `alt_metrics.csv`, `alt_contrasts.csv`, `detection_curves.csv`, `resource_profile.json`, `issues.csv`, `manifest.json`, `audit.json`. Les poids/checkpoints peuvent rester locaux ; leur existence et leurs SHA sont attestes, pas remplaces par un nom presume.

## J11. Profilage, budgets et réception

Avant GO pilote, mesurer coût de génération, entraînement, deux vues par jour, normalisation et scans. Projeter le coût sur le nombre réel de jours a encoder : **nombre de trajectoires x250**, pas seulement le nombre de trajectoires. Mutualiser les latents entre détecteurs et les sorties constantes, pas entre rôles indépendants. Batcher l'inférence sans attention temporelle. Evaluer le pic RAM des descendants et l'espace des partitions.

Un budget CPU/GPU/mémoire/disque/temps mural chiffré est obligatoire ; ne pas utiliser l'enveloppe de l'ancien PCA comme preuve de faisabilite Torch. Pas de campagne complète implicite. Ne pas modifier le pont Torch tant qu'un autre chantier utilise l'environnement.

Réception possible : pipeline techniquement qualifie ; pilote descriptif positif, négatif, inconclusif ou bloque sur dégénérescence/calibration. Aucune conclusion generique sur tous les fits. La prochaine demande de GO doit proposer une replication multi-fits et un reglage equitable des comparateurs, pas une recherche de configuration effacant un résultat defavorable.

---
## Piece jointe : prompts/J01_PLAN_ET_AUDIT_ARCHITECTURE.md

# J01 - Plan natif et audit d'architecture JEPA gaussien

Sources a inspecter exactement : `ca_tjepa.py`, `representation.py`, `configs/ca_tjepa.yaml`, `docs/sections/ca_tjepa.md`, `experiments/jepa_pretrain.py`, générateurs PCA/INFO, primitives de score et tests existants. Aucun accès aux observations réelles.

## Plan a déléguer

Faire produire par le sous-agent en mode Plan : graphe d'appels et dépendances ; toutes formes de tenseurs ; séparations train/valid/readout/cal/hold/alt ; seed plan ; definitions d'ID4 et du masquage uniforme ; traitement du facteur visible-only et cibles EMA ; diagnostics anti-effondrement et controls ; readouts et sept cellules ; méthode de calibration ; fonctions a réutiliser et adapteurs nouveaux.

Vérifier que la fonction train historique datee n'est pas utilisee en lui faisant passer de fausses dates pour contourner les contrôles. Vérifier que les caractéristiques du générateur synthétique de demonstration ne codent pas les charges factorielles/ruptures ; notre générateur d'évaluation est la famille PCA gaussienne, pas une demonstration JEPA sans rapport.

## Revue Codex

Attaquer explicitement : fuite de facteur par les actifs masques ; identités/ordre des colonnes ; cibles triviales ; perte d'information dans les axes de faible variance ; non-normalite latente ; readout/normalisation appris sur CAL ; sélection de seed/époque sur ALT ; coût cache de millions d'encodages ; confusion entre variabilite des trajectoires et variabilite des fits.

Le plan doit definir la tolerance de dégénérescence et les comportements d'arrêt avant test. Il doit expliquer quelles parties sont reprises et quelles parties sont nouvelles (ID4, split synthétique, comparateurs communs, posterior readout).

## Sorties

Plan en `prompts/plans/plan-<reference-J>.md`, revue, proposition de config sans autorisation, schémas, fichiers possédés, tests J-T01..12 et enveloppe de qualification technique. Demander un amendement si l'adaptation exige une modification d'un fichier commun ; ne pas la faire clandestinement. Prononcer le GO technique selon la délégation effective, pas le GO pilote.

---
