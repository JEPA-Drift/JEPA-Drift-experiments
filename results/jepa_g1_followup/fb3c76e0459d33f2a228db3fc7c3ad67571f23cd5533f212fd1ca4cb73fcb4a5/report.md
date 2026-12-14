# Complément G1 à encodeur figé

`EXPLORATORY_NOT_CONFIRMATORY` · [Revue et périmètre des vérifications](audit_report.md).

Pour les couples diagonaux et en moyenne sur les deux panneaux, le lecteur par masque obtient sur TEST_R un score proche de celui de l’oracle gaussien, à encodeur et cible figés. Sur TEST_C, le coefficient 0,12 satisfait la règle de diversité dans trois fits sur six. Il se situe entre 0,04 et 0,40 pour les moyennes du score prédictif et de la KL retenue.

## Mesures du parent

| variant | fits | gate_predictive | views_passing | score |
| --- | --- | --- | --- | --- |
| XG1_C004 | 6 | 6 | 0 | 0,4074 |
| XG1_C040 | 6 | 6 | 54 | 0,3140 |

La rétention moyenne de la divergence de Kullback–Leibler (KL), à poids égaux par famille, vaut 35,8 % à 0,04, 38,5 % à 0,40 et 45,9 % pour la PCA8, analyse en composantes principales à huit axes.

[Mesures parent par fit](parent_test_metrics.csv). Deux panneaux gaussiens et trois graines par panneau.

## Calculs gaussiens sur les poids figés

Les sept états historiques donnent 63 diagnostics. RankMe refuse les 63 vues et la participation en refuse 46. Le rang vaut huit partout. RankMe mesure le rang effectif à partir des valeurs singulières. [Garrido et al., ICML 2023](https://proceedings.mlr.press/v202/garrido23a.html).

Les scores oracle utilisent la covariance vraie du simulateur et le prédicteur optimal du modèle gaussien conditionnel. [Conditionnement gaussien, Data 140](https://data140.org/textbook/content/chapter-25/multivariate-normal-conditioning/).

| variant | overlap | f0_expectation |
| --- | --- | --- |
| XG1_C004 | 0,6668 | 0,3357 |
| XG1_C040 | 0,7309 | 0,3884 |

| variant | learned_population_score | shared_oracle_score | mask_oracle_score |
| --- | --- | --- | --- |
| XG1_C004 | 0,4051 | 0,5054 | 0,6530 |
| XG1_C040 | 0,3167 | 0,3835 | 0,6023 |

[Motifs historiques](historical_failures.csv) · [Angles](principal_angles.csv) · [Leviers](information_leverage.csv) · [Risques](population_risk_decomposition.csv) · [Blanchiment](whitening_diagnostic.csv).

## Lecteurs ajustés à poids figés

TEST_R contient 4 000 observations gaussiennes neuves par panneau. Les moindres carrés ordinaires (OLS) sont ajustés sur PROBE_FIT, séparé de TEST_R. Les comparaisons entre encodeurs tiennent la cible fixe. Les intercepts, témoins et permutations de contrôle suivent les huit masques de la banque.

| data_id | encoder | reader | mean | min | max |
| --- | --- | --- | --- | --- | --- |
| 0 | XG1_C004 | LEARNED | 0,4203 | 0,3771 | 0,4593 |
| 0 | XG1_C004 | MASK_OLS | 0,6669 | 0,6494 | 0,6792 |
| 0 | XG1_C004 | SHARED_OLS | 0,5378 | 0,4680 | 0,5750 |
| 0 | XG1_C040 | LEARNED | 0,3820 | 0,3103 | 0,4426 |
| 0 | XG1_C040 | MASK_OLS | 0,6223 | 0,5926 | 0,6666 |
| 0 | XG1_C040 | SHARED_OLS | 0,4347 | 0,3838 | 0,4804 |
| 1 | XG1_C004 | LEARNED | 0,3848 | 0,3297 | 0,4426 |
| 1 | XG1_C004 | MASK_OLS | 0,6366 | 0,6140 | 0,6508 |
| 1 | XG1_C004 | SHARED_OLS | 0,4655 | 0,4252 | 0,5008 |
| 1 | XG1_C040 | LEARNED | 0,2476 | 0,2067 | 0,2940 |
| 1 | XG1_C040 | MASK_OLS | 0,5774 | 0,5628 | 0,6052 |
| 1 | XG1_C040 | SHARED_OLS | 0,3279 | 0,2845 | 0,3761 |

| encoder | reader | mean |
| --- | --- | --- |
| XG1_C004 | LEARNED | 0,4026 |
| XG1_C004 | MASK_OLS | 0,6518 |
| XG1_C004 | SHARED_OLS | 0,5017 |
| XG1_C040 | LEARNED | 0,3148 |
| XG1_C040 | MASK_OLS | 0,5998 |
| XG1_C040 | SHARED_OLS | 0,3813 |

[Matrice croisée 60 cellules](readout_test_metrics.csv) · [Comparaisons à cible ou couple fixes](readout_crossed_comparisons.csv) · [Moyennes et étendues des lecteurs croisés](readout_panel_summary.csv).

Le tableau croisé compare les deux encodeurs dans chaque ligne, à cible fixée. À cible 0,40 fixée, le score du lecteur par masque est plus élevé avec l’encodeur 0,40 dans les deux panneaux. À cible 0,04 fixée, il est plus élevé avec l’encodeur 0,04.

| Panneau | Cible figée | Encodeur 0,04 | Encodeur 0,40 |
|---|---:|---:|---:|
| 0 | 0,04 | 0,6669 | 0,6531 |
| 0 | 0,40 | 0,5415 | 0,6223 |
| 1 | 0,04 | 0,6366 | 0,6211 |
| 1 | 0,40 | 0,5414 | 0,5774 |

[Scores croisés par panneau](readout_panel_summary.csv).

## Troisième coefficient sur TEST_C

La comparaison porte sur 18 checkpoints à l’epoch 200 et 4 000 nouvelles observations par panneau sur TEST_C. Les 18 franchissent la porte prédictive. Le score relatif rapporte le risque du modèle au risque du témoin `id`, qui prédit la moyenne de la cible sur l’échantillon d’apprentissage pour chaque masque. Le risque du témoin constant figure aussi dans le CSV. Le contrôle par permutation décale les observations au sein de chaque masque. Les valeurs de KL ci-dessous donnent le même poids aux quatre familles.

| Coefficient | Fits à 9/9 vues conformes | Score prédictif moyen | KL retenue |
|---|---:|---:|---:|
| 0,04 | 0/6 | 0,4027 | 35,75 % |
| 0,12 | 3/6 | 0,3551 | 36,59 % |
| 0,40 | 6/6 | 0,3141 | 38,46 % |

À 0,12, les trois autres fits obtiennent 0, 2 et 6 vues conformes. Les positions intermédiaires des scores et de la KL concernent les moyennes. Selon la graine, ces mesures peuvent sortir de l’intervalle entre les deux autres coefficients. Les trois coefficients ont été fixés avant le calcul. [Moyennes et étendues par panneau](coefficient_panel_summary.csv).

| data_id | network_seed | coefficient | predictive_score | views_pass | equal_family |
| --- | --- | --- | --- | --- | --- |
| 0 | 101 | 0,0400 | 0,3863 | 0 | 0,3661 |
| 0 | 101 | 0,1200 | 0,3966 | 9 | 0,3849 |
| 0 | 101 | 0,4000 | 0,3027 | 9 | 0,3970 |
| 1 | 101 | 0,0400 | 0,3152 | 0 | 0,3181 |
| 1 | 101 | 0,1200 | 0,1620 | 6 | 0,3328 |
| 1 | 101 | 0,4000 | 0,2011 | 9 | 0,3685 |
| 0 | 102 | 0,0400 | 0,4632 | 0 | 0,3702 |
| 0 | 102 | 0,1200 | 0,4509 | 9 | 0,3569 |
| 0 | 102 | 0,4000 | 0,4565 | 9 | 0,4036 |
| 1 | 102 | 0,0400 | 0,3842 | 0 | 0,3547 |
| 1 | 102 | 0,1200 | 0,3341 | 0 | 0,3718 |
| 1 | 102 | 0,4000 | 0,2982 | 9 | 0,3805 |
| 0 | 103 | 0,0400 | 0,4251 | 0 | 0,3439 |
| 0 | 103 | 0,1200 | 0,3826 | 2 | 0,3503 |
| 0 | 103 | 0,4000 | 0,3960 | 9 | 0,3560 |
| 1 | 103 | 0,0400 | 0,4421 | 0 | 0,3922 |
| 1 | 103 | 0,1200 | 0,4047 | 9 | 0,3986 |
| 1 | 103 | 0,4000 | 0,2298 | 9 | 0,4020 |

[Comparaison et empreintes des 18 endpoints](coefficient_comparison.csv).

## Portée

Résultats descriptifs de deux panneaux gaussiens. Les graines sont imbriquées dans chaque panneau. Les 304 translations servent à la mesure de KL. La portée du lecteur dépendant du masque est limitée à la banque testée.

Le complément a consommé 438,82 s CPU, dont 404,57 s pour les six fits et leur évaluation. Les 17 tranches ont été drainées. Les moyennes et étendues de TEST_C ont été calculées dans une révision d’export à partir du CSV gelé, après l’évaluation initiale. [Reçus cgroup](execution_receipts.jsonl) · [Filiation de l’export](report_revision.json).
