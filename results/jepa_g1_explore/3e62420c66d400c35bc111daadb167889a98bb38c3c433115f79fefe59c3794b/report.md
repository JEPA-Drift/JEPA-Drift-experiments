# Géométrie du latent G1 et rétention de KL

EXPLORATORY_NOT_CONFIRMATORY · PARTIALLY_REVIEWED

7 états historiques refusés par G3 conservent entre 31,9 % et 38,4 % de la KL, en donnant le même poids aux quatre familles. La KL brute vaut 0,25 nat par observation.

Les six paires passent de 0 à 9 vues conformes sur 9 à 0,40. Les écarts moyens de score prédictif sont de −0,040 dans le panneau 0 et de −0,147 dans le panneau 1. Les écarts de rétention à poids égaux sont respectivement de +2,54 et +2,87 points de pourcentage.

Deux panneaux TRAIN gaussiens i.i.d. indépendants de 1 000 jours, VALID de 500 jours et TEST de 2 000 jours. Trois graines de réseau par panneau. Le latent linéaire a huit dimensions. Chaque comparaison de TEST utilise les deux poids gelés à l’epoch 200. Les scores prédictifs portent sur les cibles apprises propres à chaque variante. L’information est comparée sur les mêmes 304 ruptures de moyenne et la même covariance vraie, réservée à l’évaluateur.

## États historiques

Les sept états proviennent de cinq graines. Les contrôles ont été recalculés au poids correspondant à chaque ligne. Les 63 diagnostics donnent un refus. La vue complète a le RankMe médian normalisé le plus bas (0,588). Le tableau donne la rétention moyenne en pourcentage.

| Graine | Epoch | Isotrope | Queue | Structurée | Tête | Poids égaux |
|---:|---:|---:|---:|---:|---:|---:|
| 11 | 199 | 29,3 | 2,7 | 37,1 | 63,9 | 33,2 |
| 11 | 200 | 29,3 | 4,0 | 40,4 | 62,7 | 34,1 |
| 12 | 200 | 31,9 | 4,8 | 36,0 | 80,8 | 38,4 |
| 13 | 200 | 30,6 | 2,7 | 27,2 | 67,0 | 31,9 |
| 14 | 200 | 32,2 | 5,1 | 36,1 | 78,4 | 38,0 |
| 15 | 198 | 31,7 | 5,3 | 27,0 | 71,6 | 33,9 |
| 15 | 200 | 31,4 | 4,9 | 30,8 | 72,9 | 35,0 |

[Inventaire des états et verdicts](historical_checkpoint_inventory.csv) · [Détail des neuf vues](historical_geometry.csv) · [Spectres historiques](../../../figures/jepa_g1_explore/3e62420c66d400c35bc111daadb167889a98bb38c3c433115f79fefe59c3794b/historical_geometry_spectra.pdf)

## Fits enregistrés et TEST

Les valeurs de participation et de RankMe sont divisées par huit. Leurs minima et le conditionnement maximal portent sur les neuf vues. L’échelle indique le plus petit écart-type divisé par son plancher brut. La rétention est en pourcentage. Les tirets signalent une valeur manquante ou indéfinie.

| Panneau / graine | Pénalité | Score | Vues /9 | Participation | RankMe | Condition max. | Échelle min. | Iso. | Queue | Struct. | Tête | CPU s | Statut |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0 / 101 | 0,04 | 0,377 | 0 | 0,499 | 0,624 | 4971 | 837832 | 33,4 | 4,3 | 34,0 | 74,8 | 62,04 | FIT_COMPLETE |
| 0 / 101 | 0,40 | 0,299 | 9 | 0,967 | 0,995 | 2 | 944064 | 39,1 | 3,8 | 40,0 | 75,9 | 62,58 | FIT_COMPLETE |
| 1 / 101 | 0,04 | 0,335 | 0 | 0,492 | 0,616 | 3972 | 968988 | 32,6 | 4,1 | 27,9 | 62,7 | 62,13 | FIT_COMPLETE |
| 1 / 101 | 0,40 | 0,202 | 9 | 0,965 | 0,995 | 2 | 1029347 | 38,8 | 1,7 | 33,1 | 73,8 | 63,14 | FIT_COMPLETE |
| 0 / 102 | 0,04 | 0,464 | 0 | 0,489 | 0,603 | 3074 | 1041743 | 32,9 | 4,4 | 33,7 | 77,0 | 62,32 | FIT_COMPLETE |
| 0 / 102 | 0,40 | 0,447 | 9 | 0,966 | 0,995 | 2 | 979598 | 39,0 | 1,0 | 34,6 | 86,8 | 62,15 | FIT_COMPLETE |
| 1 / 102 | 0,04 | 0,376 | 0 | 0,489 | 0,585 | 6135 | 1003314 | 34,5 | 5,4 | 32,6 | 69,4 | 62,69 | FIT_COMPLETE |
| 1 / 102 | 0,40 | 0,307 | 9 | 0,857 | 0,913 | 128 | 940800 | 37,4 | 4,8 | 39,5 | 70,6 | 62,33 | FIT_COMPLETE |
| 0 / 103 | 0,04 | 0,426 | 0 | 0,470 | 0,593 | 3718 | 916472 | 31,1 | 2,9 | 35,7 | 67,8 | 62,87 | FIT_COMPLETE |
| 0 / 103 | 0,40 | 0,401 | 9 | 0,964 | 0,995 | 2 | 911472 | 38,4 | 1,0 | 36,4 | 66,5 | 62,34 | FIT_COMPLETE |
| 1 / 103 | 0,04 | 0,465 | 0 | 0,493 | 0,610 | 5643 | 1065883 | 34,6 | 1,6 | 34,8 | 85,9 | 63,28 | FIT_COMPLETE |
| 1 / 103 | 0,40 | 0,228 | 9 | 0,949 | 0,993 | 2 | 977784 | 39,2 | 2,6 | 32,7 | 86,4 | 62,68 | FIT_COMPLETE |

[Inventaire et SHA-256 exact de chaque checkpoint](fit_inventory.csv) · [TEST et verdicts](test_metrics.csv) · [Géométrie par vue](geometry_by_view.csv) · [Trajectoires VALID](training_metrics.csv)

## Contraste apparié à 0,40 moins 0,04

Chaque cellule indique la moyenne suivie de l’étendue des différences observées. Les graines sont imbriquées dans les panneaux. Les 304 directions sont communes aux fits.

| Panneau | Paires | Score TEST | Vues conformes | RankMe minimal | Rétention à poids égaux, points |
|---:|---:|---:|---:|---:|---:|
| 0 | 3 | -0,040 [-0,079 à -0,017] | +9,0 [+9,0 à +9,0] | +0,389 [+0,372 à +0,402] | +2,54 [+1,20 à +3,33] |
| 1 | 3 | -0,147 [-0,237 à -0,069] | +9,0 [+9,0 à +9,0] | +0,363 [+0,328 à +0,383] | +2,87 [+0,99 à +5,05] |

Pour la famille de queue, les écarts moyens à 0,40 sont de -1,92 et -0,69 points dans les panneaux 0 et 1.

À l’échelle des six paires, le tableau donne la KL retenue par famille en pourcentage. X brut sert de témoin d’information. PCA8 est ajustée sur les résidus TRAIN. RANDOM8 utilise huit lignes orthonormales. Chaque référence PCA8 et RANDOM8 est commune aux trois graines de son panneau. INIT reprend les poids initiaux des paires.

| Famille | 0,04 | 0,40 | INIT | PCA8 | RANDOM8 | X brut |
|---|---:|---:|---:|---:|---:|---:|
| Isotrope | 33,2 | 38,7 | 26,8 | 39,8 | 26,0 | 100,0 |
| Queue | 3,8 | 2,5 | 11,5 | 0,1 | 10,6 | 100,0 |
| Structurée | 33,1 | 36,0 | 26,9 | 44,1 | 24,3 | 100,0 |
| Tête | 72,9 | 76,7 | 44,2 | 99,4 | 51,2 | 100,0 |
| Moyenne à poids égaux | 35,8 | 38,5 | 27,4 | 45,9 | 28,0 | 100,0 |

| Panneau | Coefficient | Écart vs INIT | Écart vs PCA8 | Écart vs RANDOM8 |
|---:|---:|---:|---:|---:|
| 0 | 0,04 | +8,02 | -9,25 | +5,60 |
| 0 | 0,40 | +10,56 | -6,71 | +8,15 |
| 1 | 0,04 | +8,76 | -10,95 | +9,85 |
| 1 | 0,40 | +11,63 | -8,08 | +12,72 |

Les écarts face aux références sont en points de pourcentage. L’agrégat accorde un quart à chaque famille. Les résultats décrivent les deux panneaux gaussiens retenus et les ruptures de ce banc d’essai. La vitesse de détection et la calibration séquentielle sont hors du périmètre mesuré.

[KL par direction](information_retention.csv) · [Moyennes et quantiles](family_summary.csv) · [Comparaisons par famille et paire](paired_comparisons.csv) · [Graphique de rétention](../../../figures/jepa_g1_explore/3e62420c66d400c35bc111daadb167889a98bb38c3c433115f79fefe59c3794b/information_by_family.pdf) · [Score prédictif et diversité](../../../figures/jepa_g1_explore/3e62420c66d400c35bc111daadb167889a98bb38c3c433115f79fefe59c3794b/prediction_geometry.pdf)

## Exécution et revue

Fits attendus 12, complets 12, interrompus 0, non lancés 0. Le registre fermé totalise 868,09 s CPU cgroup et un pic mémoire de 627 Mio. Les reçus incluent les tests, le profil, l’analyse historique, les invocations de la matrice, les exports et le recalcul d’audit. Un seul worker numérique a été utilisé à la fois.

Le lancement Claude Code de l’implémentation a atteint sa limite locale de 20 minutes sans modification livrée. JX a complété le producteur. Le premier appel d’évaluation s’est arrêté avant l’ouverture de TEST. La correction est scellée et l’évaluation a repris aux mêmes poids. Le registre d’incidents mentionne cet arrêt.

JX a recalculé 1 216 valeurs de KL et huit vues pour les quatre modèles des première et dernière paires. L’écart maximal de KL est de 1,14 × 10⁻¹⁴ nat. Les contrôles d’ensemble couvrent 13 072 lignes de KL, 21 708 vues E1 et les empreintes des 1 200 epochs appariés. Aucune direction n’a été signalée comme numériquement sensible. W_A a rendu un avis partiel après lecture des sources et des résultats. Les états E0 et les références ont reçu des contrôles de bornes, d’identité et d’agrégation.

[Revue](audit_report.md) · [Reçus](execution_receipts.jsonl) · [Incidents](issues.csv) · [Filiation](lineage.json) · [Reproduction](REPRODUCTION.md)
