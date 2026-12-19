# Campagne exploratoire IA — PCA et datation de ruptures

**Statut PARTIAL.** Les trois chantiers ont produit des résultats. Les implémentations R de référence, une évaluation indépendante de la calibration SKAB et l’extension aux jeux INSECTS et HAS restent à réaliser. Le pilote de datation F couvre un seul générateur. Les résultats décrivent les réglages exécutés.

## N — datation financière native

D3-239, 239 constituants survivants, 2 495 séances de catalogue de 2010 à 2019, 10 époques et sept politiques historiques. Les représentations sont ajustées sur REF. Les catalogues sont des références candidates et les rapprochements sont calculés dans la fenêtre historique H=60.

| Dateur | Configurations avec événement admissible, pilote | Maximum admissible par configuration | Sensibilité, configurations avec événement admissible |
|---|---:|---:|---:|
| Double CUSUM inspiré de Cho | 1/12 | 1 | 0/4 |
| Two-Way MOSUM dense | 2/36 | 1 | 1/12 |
| Two-Way MOSUM groupé | 7/36 | 1 | 2/12 |
| Regroupement de MOSUM univariés | 1/72 | 1 | 0/24 |
| Pagan–Sossounov, groupes statistiques synchronisés | 1/2 | 2 | 1/2 |

Aucune association avec les alarmes historiques sur les 1 106 couples catalogue-politique du pilote et les 378 couples de sensibilité, catalogues vides compris. Ces couples partagent le même panel et ne constituent pas des répétitions indépendantes. Les catalogues vides ont une couverture indéfinie. Le bootstrap sauvage par blocs utilise 199 répliques au pilote et 999 en sensibilité. Sous le nul synthétique AR(1)-Student, le seuil fixe calibré sur le nul i.i.d. donnait au moins une date sur 21/32 trajectoires pour Double CUSUM et 32/32 pour MOSUM dense à G=42. La recalibration globale par trajectoire ramenait ces proportions à 2/32 pour les deux méthodes. La recalibration locale donnait 10/32 et 3/32. Calcul détaché de 271 s.

Sources locales incluses dans l’archive. `N/outputs/{pilot,deepen}/NATIVE_CATALOGUES.csv`, `PARENT_MATCH.csv` et `N/outputs/pilot/SYNTH_VALIDATION.csv`.

## F — simulations multivariées et puissance de datation

Données d’ajustement antérieures à 2013, validation historique après 65 séances d’embargo et limite au 31 décembre 2019. Les moniteurs INFO, PREFIX, FULL et FIXED sont comparés sur 20 composantes avec W=128. Les seuils ciblent 5 % de fausses alertes sur l’époque entière.

| Étude et condition | Effectifs | Résultat |
|---|---|---|
| Facteurs GJR-GARCH Student, nul | 400 CAL, 2 000 HOLD | INFO 4,70 %, PREFIX 4,50 %, FULL 5,00 %, FIXED 5,25 % |
| Bootstrap vectoriel stationnaire, nul | 400 CAL, 2 000 HOLD | INFO 5,70 %, PREFIX 6,95 %, FULL 7,50 %, FIXED 6,45 % |
| Rupture sur les derniers axes, J=0,02, H=125 | 400 bases, signes appariés par générateur | Rappel INFO 2,0 % contre 2,0 % pour PREFIX sous Student. INFO 1,5 % contre 3,4 % pour FULL sous bootstrap |
| Nuisance de volatilité seule, bootstrap vectoriel, H=125 | 400 trajectoires | Franchissement sous moyenne constante de 5,8 % pour INFO et 12,2 % pour FULL après le changement |
| Datation hors ligne, faible rupture J=0,002 | 39 CAL, 32 HOLD, 32 bases et 64 trajectoires signées | Aucun appariement à ±10 séances pour les trois dateurs, sous calibration fixe ou par trajectoire |
| Datation hors ligne, J=0,125, seuil fixe | 64 trajectoires signées, 32 bases | Double CUSUM 33/64 et 57 dates parasites, MOSUM P02 1/64, Two-Way MOSUM groupé 3/64 |
| Datation hors ligne, J=0,125, recalibration par trajectoire | 64 trajectoires signées, 32 bases | Double CUSUM 31/64 et 71 dates parasites, MOSUM P02 0/64, Two-Way MOSUM groupé 6/64 |

J est un proxy gaussien d’information. Les risques HOLD diffèrent sous bootstrap vectoriel et les comparaisons de délai restent descriptives. Le générateur factoriel, retenu pour la datation sur la base de l’écart aux statistiques de validation, ne couvre qu’un régime simulé. Sur les 32 trajectoires nulles du pilote de datation, Double CUSUM a produit au moins une date sur 4/32 trajectoires en seuil fixe et 5/32 avec recalibration. Avec 0/32 franchissement, la borne supérieure de Wilson à 95 % est encore de 10,7 %. Durées détachées de 172 s pour les moniteurs et 7 s pour la datation.

Sources locales incluses dans l’archive. `F/outputs/{pilot,complement,deep}/SUMMARY.csv`, `F/outputs/pilot/GENERATOR_DIAGNOSTICS.csv` et `F/outputs/dater/POWER_DATER.csv`.

## D — essais SKAB à défaut annoté

SKAB est un banc instrumenté de circulation d’eau. Le début du groupe de lignes annoté « anomalie » constitue la référence. Les 33 essais admissibles sont les mêmes pour les trois réglages. Le tableau utilise W=32.

| Préfixe FIT / exposition CAL | CAL et alertes de calibration | Préalarmes INFO | Détections H=250 | Perte plafonnée à H=120 |
|---|---:|---:|---:|---|
| 120 / 240 lignes | 2/26 | 17/33 | INFO 13/33, MEWMA 16/33 | Minimum MEWMA, 88,21 lignes |
| 240 / 240 lignes, pilote | 1/19 | 3/33 | INFO 20/33, PREFIX et FULL 19/33, MEWMA 13/33 | Minimum MEWMA, 90,12 lignes |
| 360 / 180 lignes | 1/17 | 2/33 | INFO 23/33, MEWMA 15/33 | Minimum MEWMA, 87,97 lignes |

La calibration vient d’un jour différent, sans jeu normal indépendant de contrôle. Le préfixe de 120 lignes augmente aussi la durée d’exposition aux préalarmes. Le réglage à 360 lignes change le préfixe et l’exposition de calibration. Le classement à H=250 dépend du réglage. Durées détachées de 5 s pour le pilote et 13 s pour la sensibilité.

Sources locales incluses dans l’archive. `D/out/{pilot,sens_f0_120,sens_f0_360}/SUMMARY.csv` et `run_meta.json`.

## Exécution et priorités de validation

Trois appels Claude initialement autorisés ont terminé. Les durées signalées par la CLI étaient 533 s, 411 s et 254 s pour N, F et D, exécutés en parallèle. La CLI a estimé leur coût combiné à 6,39 USD. Le montant facturé n’est pas établi. Les calculs numériques ont été lancés séparément. Une incompatibilité de syntaxe jq a empêché la publication des trois premiers reçus. Le lanceur a été corrigé et les calculs ont utilisé les livrables d’implémentation existants. Tous les calculs retenus dans les tableaux ont des reçus concordants.

Priorité à une calibration et un contrôle de risque sur des essais normaux indépendants sur D, puis à l’évaluation de la datation sur des intensités réalistes et d’autres générateurs sur F. Pour N, vérifier les méthodes R de référence et mesurer la stabilité des catalogues avant toute interprétation native. Les sorties privées à l’échelle des événements restent sur IA.
