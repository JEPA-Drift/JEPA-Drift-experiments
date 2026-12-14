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
