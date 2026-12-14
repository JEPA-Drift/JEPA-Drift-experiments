# Prédiction et information à encodeur figé

## La géométrie se répare à 0,40

Les six paires passent de zéro à neuf vues conformes. Les douze ajustements franchissent la porte prédictive.

| variant | fits | gate_predictive | views_passing |
| --- | --- | --- | --- |
| XG1_C004 | 6 | 6 | 0 |
| XG1_C040 | 6 | 6 | 54 |

---

## Géométrie, prédiction et rupture

Le score prédictif relatif, la diversité des coordonnées et la KL, divergence de Kullback–Leibler sur les ruptures, mesurent des propriétés distinctes.

| variant | before | after |
| --- | --- | --- |
| XG1_C004 | 0 | 38 |
| XG1_C040 | 54 | 54 |

Un blanchiment appris sur la vue complète TRAIN et appliqué aux neuf vues change les diagnostics de diversité. La rétention de KL reste identique à la tolérance numérique.

---

## Un lecteur par masque est testé à encodeur figé

Les scores de l’oracle gaussien décrivent un potentiel sous covariance connue. Le tableau présente les scores empiriques sur TEST_R. La rétention d’information du latent reste identique.

| encoder | reader | mean |
| --- | --- | --- |
| XG1_C004 | LEARNED | 0,4026 |
| XG1_C004 | MASK_OLS | 0,6518 |
| XG1_C004 | SHARED_OLS | 0,5017 |
| XG1_C040 | LEARNED | 0,3148 |
| XG1_C040 | MASK_OLS | 0,5998 |
| XG1_C040 | SHARED_OLS | 0,3813 |

Les lecteurs par masque s’appliquent aux huit masques de cette banque.

---

## Annexe. Trois coefficients sur TEST_C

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
