# Contrat unique : G1, diversité et information conservée

Version 1.0, 14 décembre 2026. Proposition prospective à adopter par transmission du prompt 04. Le contenu rédigé par ChatGPT n'est pas, à lui seul, un GO exécuté ou signé.

## 1. Question et portée

Deux questions seulement :

- Q1 : un latent linéaire refusé par le critère de diversité conserve-t-il néanmoins de l'information sur les ruptures gaussiennes du banc d'essai ?
- Q2 : multiplier par dix la pénalité de covariance améliore-t-il la géométrie sans dégrader la prédiction et la rétention d'information ?

Les deux questions doivent recevoir une réponse quantitative même négative. L'objectif n'est pas de trouver à tout prix un PASS. Le coefficient nouveau est un contraste choisi a priori, pas un optimum revendiqué.

Statut de toutes les sorties scientifiques : EXPLORATORY_NOT_CONFIRMATORY. Comparaisons conditionnelles à la population gaussienne choisie. Deux panneaux d'apprentissage seulement ; ne pas annoncer une généralisation statistique aux marchés ou à d'autres populations.

La campagne officielle reste NO_ELIGIBLE_CHECKPOINT. Les seuils de ses portes et ses artefacts restent intacts. Le présent protocole AUTORISE explicitement une lecture aval descriptive des représentations non admissibles, via un producteur exploratoire distinct. Ce n'est pas une modification de la porte officielle, ni un déblocage de son runner.

Aucune donnée financière réelle, aucun panel natif, aucune donnée EUROFIDAI. Aucun entraînement T1, L0 ou G2. Aucun changement de dimension, de seuil, de masque ou de population dans cette campagne. Aucun essai séquentiel, aucune RMST, ADD, ARL ou revendication de fausses alarmes qualifiées.

## 2. Source, isolation et gouvernance

Base immuable : 52fee4cb8eba946ad08ce6df1312ae04e23980ab.
Ancien design : 66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc.
Nouveau worktree : ~/JEPA-jepa-explore.
Nouvelle branche : explore/jepa-g1-20261214.
Pack et communication : ~/jepa_explore_20261214/.

Ne pas partir du HEAD courant de main par commodité. Si la base manque, C récupère l'objet sans fusion et vérifie son SHA. Si une correction de code indispensable a été introduite depuis, elle ne remplace pas silencieusement la base : documenter le besoin, terminer les analyses possibles, demander un amendement distinct pour le reste.

Aucun fichier historique suivi n'est modifié. Ajouter uniquement :
- experiments/jepa_g1_explore.py et experiments/jepa_g1_explore_metrics.py ;
- tests/test_jepa_g1_explore.py ;
- configs/jepa_g1_explore.json ;
- tools/ops/run_jepa_g1_explore.sh et tools/ops/audit_jepa_g1_explore.py si nécessaires ;
- prompts/exploratory/jepa-g1-20261214/, docs/exploratory/jepa-g1-20261214/ ;
- logs/jepa_g1_explore/, results/jepa_g1_explore/, figures/jepa_g1_explore/.

W_I possède implémentation et tests. W_A possède son auditeur indépendant et ses rapports, sans modifier le code testé. JX possède le contrat, le descripteur, l'exécution et l'assemblage. Il n'y a pas de concurrence d'écriture sur un même fichier.

La délégation exploratoire remplace, pour CES nouveaux fichiers seulement, le cycle formel PRE_SCREEN/SCREEN/REPLICATION/DEV_READOUT par les contrôles bornés ci-dessous. Elle ne modifie aucun droit de la campagne historique. Tests ciblés requis et revue indépendante prévue. Si aucun auditeur distinct n’est disponible, les calculs bornés restent autorisés après tests, avec le statut NOT_INDEPENDENTLY_REVIEWED maintenu dans chaque sortie ; aucune auto-revue ne remplace cette preuve. Pas de réindexation générale, pas d'intégration à main, pas de commit/push pendant cette exploration. Les exigences de clôture officielle restent pour une promotion ultérieure.

## 3. Autorisations et ressources

Le prompt 04, transmis par Romain, autorise : préparation, implémentation, tests synthétiques bornés, profilage borné, réinférence de G1, douze fits neufs, mesures analytiques, revue et exports. JX enregistre le texte reçu et sa provenance réelle, pas une signature inventée. C accorde seulement la disponibilité de ressource ; il ne remplace pas le GO scientifique exploratoire.

Plafonds maximaux proposés et adoptés par 04 :
- CPU total des calculs/tests/profilages/audits locaux : 7 200 secondes processeur, descendants inclus ;
- deux workers numériques au plus ; un thread BLAS/Torch par worker ;
- 300 secondes CPU au plus par tentative de fit ;
- 600 secondes murales au plus par invocation numérique, attente du verrou exclue ; ce sont des limites, pas des prévisions ;
- 8 Gio de mémoire agrégée et 2 Gio de sorties nouvelles ;
- douze identités de fits scientifiques au maximum. Une reprise conserve l'identité, les RNG et les consommations ; aucune graine de remplacement ;
- fixtures de compatibilité : deux fits de deux epochs au plus en dimension d'entrée 32 ; profil : un fit de cinq epochs au plus avec 239 variables, 1 000/500 jours et une graine technique distincte ;
- deux agents Claude Code au maximum : W_I et W_A. Une revue initiale, au plus une boucle corrective ciblée puis une revue finale des résultats. Les corrections scientifiques après consultation des résultats constituent une autre expérience.

C peut imposer des plafonds plus bas avant calcul, sans que cela autorise à changer la question scientifique. En cas de plafond insuffisant, exécuter le préfixe de la matrice dans l'ordre fixé, publier PARTIAL_BUDGET et conserver les cas non exécutés. Ne pas réduire epochs ou tailles silencieusement.

Le verrou est le verrou PHYSIQUE commun relevé par C, normalement ~/JEPA-Drift-experiments/logs/.jepa_execution.lock, et non un verrou homonyme dans le nouveau worktree. FD 9 est le descripteur utilisé localement par le lanceur ; il ne constitue pas un identifiant global suffisant.

Tant que C indique une réservation PCA active, aucun calcul, test numérique ni profilage. Après permission de C, acquisition atomique par le superviseur, vérification de la permission de nouveau sous verrou, puis lancement. Pas de test de liberté suivi d'un lancement non verrouillé. Pas de réacquisition par les enfants si le superviseur détient déjà le verrou. Détenir le verrou tant qu'un enfant numérique vit ; libérer seulement après drainage.

Recontrôler la priorité PCA avant chaque nouvelle paire de fits ou phase d'analyse. C peut retirer la permission dans handover/SCHEDULER.json avant de réserver une prochaine tranche. Le marqueur STOP du pack interdit toute nouvelle tranche et provoque un arrêt propre aux frontières d'epoch. Aucun agent ne supprime le fichier de verrou ni ne tue un processus étranger.

Avant tout import numérique, fixer OMP_NUM_THREADS=1, MKL_NUM_THREADS=1, OPENBLAS_NUM_THREADS=1, MKL_CBWR=COMPATIBLE, PYTHONHASHSEED=42 et PYTHONDONTWRITEBYTECODE=1. Fixer Torch à un thread et activer ses algorithmes déterministes dans chaque worker, selon le helper historique. Documenter les versions réellement chargées. Le code/docstrings est en anglais ; la communication au chercheur et les prompts sont en français.

Réutiliser l'environnement et le superviseur existants identifiés par C. Ne pas installer de paquet et ne pas modifier la .venv partagée. Vérifier la provenance des modules importés : répertoire du NOUVEAU worktree pour le code, environnement existant pour les bibliothèques. Ne pas laisser un PYTHONPATH pointer sur le code de l'ancien worktree.

## 4. Expérience E0 : poids historiques, sans nouvel entraînement

Priorité de diagnostic, mais non dépendance bloquante des essais neufs. Lire handover/JR_INPUTS.json. Pour les graines G1 11-15, chercher le poids terminal et le poids best_raw effectivement conservés ; ne pas supposer que tous les epochs existent. S'ils sont identiques, ne pas les compter comme deux répétitions.

Copier seulement les fichiers listés, vers une zone inputs du nouveau worktree ; pas de hardlink ni lien inscriptible vers les sources. Vérifier les SHA-256 avant et après copie. Ne pas modifier les permissions ni le contenu des sources. Respecter les formats de checkpoint existants et ne pas désérialiser un pickle arbitraire.

Pour chaque poids utilisable :
1. Identifier epoch, type de poids, prétraitement, masque, code et panneaux exacts. Si la reconstruction des panneaux est possible via les générateurs déterministes, enregistrer leurs empreintes. Ne pas assimiler un panneau neuf au panneau historique.
2. Calculer les quatre critères de forme ET le garde d'échelle sur FULL_ODD et les huit contextes. Les seuils restent ceux de geometry(). Stocker le plancher brut, le minimum sd/plancher, les deux spectres et les raisons de tous les refus, pas seulement le premier.
3. Recalculer le score prédictif au MÊME poids si toutes les ancres sont disponibles. Sinon G2_RECOMPUTE_UNAVAILABLE ; ne pas recopier le score du dernier epoch à côté d'une géométrie best_raw comme s'ils étaient contemporains.
4. Calculer la rétention d'information de la vue complète selon la section 7.

Si les poids, ancres ou liens de provenance manquent : marquer précisément NOT_AVAILABLE / UNVERIFIED, sans attendre une recherche exhaustive. Enregistrer E0_PARTIAL ou E0_SKIPPED_MISSING_WEIGHTS et poursuivre E1. Aucun réentraînement du design historique pour reconstituer des poids perdus.

## 5. Expérience E1 : contraste apparié, dimension inchangée

Deux variantes seulement, toutes deux le linéaire G1 :

| Identifiant exploratoire | Dimension latente | Coefficient variance | Coefficient covariance |
|---|---:|---:|---:|
| XG1_C004 | 8 | 1 | 0.04 |
| XG1_C040 | 8 | 1 | 0.40 |

Perte : mean(pretext) + variance + lambda_cov * covariance. Réutiliser les termes, ancres et normalisations du code épinglé, dont la division de covariance par d. Ne pas substituer une pénalité sur la corrélation ou une perte spectrale. AdamW, initialisation, EMA, prédicteur additif, neutralisation et masques inchangés.

Deux panneaux TRAIN indépendants, data_id = 0 et 1. Trois graines de réseau par panneau, network_seed = 101, 102, 103. Douze fits = 2 variantes x 2 panneaux x 3 initialisations. Les deux variantes d'une paire partagent exactement les poids initiaux, le prétraitement, les panneaux, les ordres des mini-lots, la banque de masques et les masques successifs.

Source de population : experiments/jepa_gaussian_data.py:population(239) au commit de base, avec ses dépendances de configuration hachées. Utiliser uniquement le générateur synthétique. Ne pas substituer une covariance de marché réelle ni une loi Student.

Racine RNG exploratoire nouvelle : 2026121401. Namespace texte : JEPA_G1_EXPLORE_V1. Utiliser SeedSequence et un encodage stable documenté des adresses, jamais hash() de Python. Les clés des panneaux ne dépendent ni du coefficient de perte ni de la graine réseau. Les clés de réseau/mini-lots ne dépendent pas du coefficient de perte. Le nombre de workers ne change aucun tirage. Matrice d'adresses sauvegardée avant calcul.

Par data_id : TRAIN = 1 000 jours, VALID = 500 jours, TEST = 2 000 jours. Trois rôles disjoints et iid dans le simulateur. TEST est nouveau, non réutilisé d'une campagne officielle. Chaque jour a 239 variables. Les lots d'au plus 64 jours sont mélangés : aucune fenêtre temporelle glissante dans cet apprentissage.

Banque fixe de huit masques, construction et taille comme jr04_training.bank, fixée par data_id et commune aux variantes/graines. Masques d'entraînement tirés comme gaussian_adapter.draw_masks, avec la convention originale. Ne pas transformer la banque fixe d'évaluation en huit seuls masques d'entraînement. Les ancres sont apprises sur TRAIN selon le mécanisme d'origine, y compris le sous-échantillon initial de 512 jours ; conserver la logique qui distingue ancres et banque d'entraînement complète.

Exécuter exactement 200 epochs, sans arrêt anticipé scientifique. Le choix fixe de l'epoch 200 est une différence explicite avec le protocole historique, commune aux deux variantes. Ne pas présenter XG1_C004 comme une reproduction bit-à-bit de l'ancienne campagne. Utiliser une fixture courte pour vérifier l'équivalence des mises à jour de base, indépendamment de la règle d'arrêt.

Conserver les poids initiaux, ceux des epochs 50, 100, 200 et le dernier état de reprise atomique. Aucun choix opportuniste de meilleur epoch pour le résultat principal. Si interruption avant 200, marquer FIT_INCOMPLETE et ne pas le comparer comme un fit complet. Les points 50/100 sont une trajectoire descriptive préspécifiée, pas des candidats à choisir a posteriori.

À chaque epoch sur VALID : perte, composantes de perte, risques des cinq témoins, G0/G1/G2 et les neuf géométries chiffrées. Différencier le verdict historique en cascade de GEOMETRY_DIAGNOSTIC, calculé même lorsque G2 refuse. Une géométrie mesurée n'est pas le passage de la cascade.

Après gel des poids de chaque paire, évaluer TEST une fois et exporter les mêmes diagnostics à l'epoch 200. TEST ne modifie jamais poids, hyperparamètres, epochs, masques ou coefficients. Les contrôles utilisent les statistiques TRAIN correspondantes, pas des moyennes apprises sur TEST. Un échec prédictif/géométrique n'interdit PAS la mesure analytique d'information de cette représentation.

Ordre des paires : (data_id=0, seed=101), (1,101), (0,102), (1,102), (0,103), (1,103). Dans chaque paire, ordre C004 puis C040, ou exécution simultanée autorisée à deux workers avec le même budget. Aucun tri des calculs en fonction des résultats.

## 6. Tests et références de comparaison

Références sans apprentissage JEPA, toutes en dimension 8 et sur le même prétraitement TRAIN :
- INIT_G1 : encodeur G1 de la paire avant entraînement ;
- PCA8_RESIDUAL_TRAIN : huit directions dominantes de la covariance empirique centrée des résidus TRAIN ;
- RANDOM8 : huit lignes orthonormales obtenues par QR d'une matrice gaussienne indépendante, graine fixée avant évaluation.

Le prétraitement et la PCA n'utilisent ni TEST, ni les ruptures, ni la covariance vraie. La covariance vraie est réservée à l'ÉVALUATEUR de section 7. PCA8 n'est pas la politique séquentielle PCA-INFO-ONLINE : ne pas confondre ces comparaisons.

Afficher le témoin d'information du vecteur brut X. Une famille peut être défavorable à toute représentation : conserver cette famille et ses chiffres.

Tests ciblés minimaux :
1. Baseline C004 : même mise à jour que les primitives historiques sur une fixture bornée, avec toutes les RNG et options identiques. Une différence expliquée par la règle d'arrêt n'autorise pas une différence inexpliquée de gradient.
2. Appariement : poids initiaux, panneaux, masques et mini-lots byte-identiques entre les deux variantes ; indépendance des clés TRAIN/VALID/TEST et data_id ; invariance aux workers.
3. Porte : sortie chiffrée sur neuf vues, R et C distincts, RankMe sur les valeurs SINGULIÈRES, seuils historiques inchangés, garde brut et non-finis fidèles.
4. Linéarité : sortie G1 complète de l'extracteur comparée à Lx. Tester b quelconque, deux tailles de batch et la parité impaire. Tolérance de départ fixée avant les essais scientifiques : atol=1e-6 et rtol=1e-5 pour la comparaison float32/float64. Les critères de sécurité numérique historiques ne sont pas affaiblis par cette fixture.
5. KL : identité en espace complet, représentation nulle, rang déficient, invariance sous transformation inversible de la sortie, invariance aux permutations d'actifs appliquées à toutes les quantités, bornes 0 <= I_Z <= I_X à tolérance numérique fixée.
6. Calcul d'information : deux formulations indépendantes, SVD et covariance projetée, concordent sur des fixtures bien conditionnées ; singularité signalée, jamais comblée par une ridge choisie après observation.
7. Reprise/exports : pas de doublon de fit, checkpoint et métriques liés par hash, fichiers partiels correctement marqués, paramètres inchangés au redémarrage.
8. Isolation : imports depuis le worktree neuf, aucun changement des fichiers historiques, aucune lecture des données réelles ; deux tentatives concurrentes ne peuvent pas calculer sous le même verrou.

## 7. Mesure nouvelle principale : KL analytique retenue

Hypothèses : X suit une loi gaussienne, covariance vraie Sigma définie positive, rupture de moyenne Delta à covariance inchangée. Les poids et le prétraitement sont figés avant évaluation. Le calcul est analytique sous ce simulateur, pas une KL estimée sur données réelles.

Notations : s est le vecteur d'échelles TRAIN ; D_s = diag(s) ; b est le loading TRAIN du facteur ; lambda_f est le régularisateur de neutralisation original ; W est la matrice online de G1. Avec des observations en colonnes :

```text
P = I - b b^T / (b^T b + lambda_f)
L = W P D_s^(-1)
z = L x
I_X(Delta) = 0.5 Delta^T Sigma^(-1) Delta
I_Z(Delta) = 0.5 (L Delta)^T (L Sigma L^T)^+ (L Delta)
retention = I_Z / I_X
```

`+` désigne la pseudo-inverse de Moore-Penrose. Sigma positive définie implique que le changement projeté appartient au support de sa covariance ; la formule reste valable si L est de rang déficient. L n'est PAS W seul. Ne pas perdre les échelles ni la neutralisation. Comme lambda_f est positif, P n'est pas exactement le projecteur orthogonal I-bb^T, même si b est unitaire.

Vérifier l'égalité z=Lx contre l'extracteur original avant toute lecture de la KL. Pour PCA8 et RANDOM8, remplacer W par leur matrice de projection en espace résiduel, garder le même P D_s^(-1). Le centrage fixe de PCA n'affecte pas le saut ni la covariance, mais doit apparaître dans le test de sortie.

Calcul stable : si Sigma = V diag(lambda) V^T, poser M=L V diag(sqrt(lambda)) et a=diag(1/sqrt(lambda)) V^T Delta. La KL vaut 0.5 fois la norme carrée de la projection de a sur l'espace engendré par les lignes de M. Utiliser la SVD de M pour construire cet espace, plutôt qu'inverser explicitement une matrice mal conditionnée. Tolérance relative SVD primaire = 1e-12 ; diagnostics de sensibilité = 1e-10 et 1e-14, fixés avant calcul. Un rang ou un résultat sensible à ces tolérances est NUMERICALLY_SENSITIVE, pas un meilleur score à choisir. Une troncature numérique est documentée comme telle ; ne pas baptiser exacte une approximation non résolue.

Réutiliser les quatre familles résiduelles du générateur historique, avec I_X=0.25 nat par observation :
- F0_ISOTROPIC_RESIDUAL : 256 directions nouvelles avec la loi du générateur, graine d'évaluation fixée ;
- F1_TAIL_RESIDUAL : les 16 combinaisons de signes des quatre axes, avec les amplitudes originales ;
- F2_STRUCTURED_RESIDUAL : idem, 16 combinaisons ;
- F_HEAD_RESIDUAL : idem, 16 combinaisons.

Lire les supports exacts et la convention 1-based/0-based dans la source ; ne pas les reconstituer de mémoire. Tous les modèles reçoivent les MÊMES 304 directions. Figer leur génération avant les nouveaux fits ; leur matrice peut être générée au moment de l'évaluation, jamais transmise à l'optimiseur ni utilisée pour choisir les poids. Vérifier I_X à tolérance absolue 1e-10 et la rétention dans [0,1] à 1e-8. Publier les valeurs brutes ; un dépassement ne se répare pas par clipping silencieux.

Exports : I_X, I_Z, rétention, famille, direction_id, data_id, network_seed, variante, checkpoint_sha, rang et diagnostics SVD. Moyennes/quantiles par famille ; agrégat global avec poids 1/4 par famille, jamais 256/304 pour F0 par accident. Comparer les différences appariées C040-C004, entraîné-INIT, entraîné-PCA8 et entraîné-RANDOM8.

Pas de preuve de vitesse de détection : une rétention supérieure ne valide ni un lecteur, ni sa calibration. La covariance et les ruptures vraies sont utilisées par l'évaluateur seulement ; signaler EVALUATOR_KNOWS_POPULATION.

## 8. Réduction, publication et anti-sélection

Publier tous les fits programmés, réussis, refusés, interrompus ou non lancés. Ne jamais présenter seulement la meilleure graine. Les trois graines d'un panneau ne sont pas trois jeux de données indépendants. Les 304 directions ne sont pas 304 réplications d'entraînement. Aucun p-value ou intervalle confirmatoire fondé sur cette pseudoréplication.

Table principale par data_id et network_seed, deux variantes côte à côte : score prédictif TEST, nombre de vues conformes /9, pire participation/d, pire RankMe/d, plus mauvais conditionnement, garde brut, rétention moyenne pour chacune des quatre familles, CPU et statut. Les scores prédictifs portent sur des cibles apprises propres aux variantes ; ce ne sont pas des risques sur une cible externe commune. La KL évaluée sur les mêmes ruptures donne la comparaison commune recherchée.

Résumés : moyenne des différences appariées dans chaque panneau, puis affichage séparé des deux panneaux ; moyenne et étendue descriptives seulement. Ne pas remplacer une non-finitude par zéro. Aucun nouveau coefficient si C040 est moins bon. Aucun changement de d pour obtenir un PASS.

Fichiers attendus dans results/jepa_g1_explore/<design_id>/ :
- protocol.json, seed_registry.json, source_manifest.json, execution_receipts.jsonl ;
- historical_checkpoint_inventory.csv et historical_geometry.csv si disponibles ;
- training_metrics.csv, geometry_by_view.csv, test_metrics.csv, fit_inventory.csv ;
- information_retention.csv, family_summary.csv, paired_comparisons.csv ;
- issues.csv, audit_report.md, report.md, presentation_3_slides.md ;
- MANIFEST.sha256 et instructions de reproduction.

Les figures sont générées exclusivement depuis les CSV : spectre des neuf vues / pire vue identifiée ; G2 versus diversité aux points préspécifiés ; rétention par famille face aux références. Aucun dessin faisant passer une hypothèse pour une mesure. Pas de modification du PowerPoint existant comme condition de livraison : livrer un complément de trois slides en Markdown et les figures.

## 9. Décisions automatiques autorisées

JX peut enchaîner sans nouveau GO humain : lecture -> code -> tests ciblés -> revue technique -> profil -> calcul E0 disponible -> paires E1 -> KL et TEST -> revue finale -> export, sous le même plafond et les permissions C. Les sorties intermédiaires sont publiées progressivement. L'absence de poids E0 ne bloque pas E1.

Arrêt de la partie touchée si corruption, fuite TEST, divergence inexpliquée de baseline, erreur de prétraitement, violation du verrou, dépassement de budget ou source indisponible. Garder les parties valides et produire une sortie partielle. Pour un problème numérique isolé, conserver la cellule en erreur ; ne pas changer sa graine. Si une correction touche des chiffres déjà produits, versionner la tentative, garder l'ancienne, hacher le correctif et n'effectuer qu'un rejeu borné si la règle scientifique reste strictement identique et que le budget le permet.

Une admission géométrique exploratoire est nommée EXPLORATORY_RULE_PASS ; une revue de calcul TECHNICALLY_REVIEWED. Aucun de ces libellés ne devient CONFIRMED, OFFICIAL_PASS ou GAIN_AT_COMPARABLE_FPR.

## 10. Provenance des choix

Les sources et les liens épinglés sont dans SOURCES.md. Sont nouveaux dans ce mandat : le coefficient 0.40, les deux panneaux, les trois graines 101-103, le TEST de 2 000 jours, l'endpoint fixe 200, les comparaisons analytiques et le budget. Ils ne sont pas attribués à une prescription préexistante du dépôt.
