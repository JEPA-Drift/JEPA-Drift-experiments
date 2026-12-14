# Prédiction et information à encodeur figé

## La géométrie se répare à 0,40

À 0,40, les six paires passent de zéro à neuf vues conformes. Les douze ajustements franchissent la porte prédictive.

| Coefficient | Fits | Porte prédictive franchie | Vues conformes sur 54 |
| --- | --- | --- | --- |
| 0,04 | 6 | 6 | 0 |
| 0,40 | 6 | 6 | 54 |

---

## Géométrie, prédiction et rupture

Le score prédictif relatif, la diversité des coordonnées et la KL, divergence de Kullback–Leibler sur les ruptures, mesurent des propriétés distinctes.

| Coefficient | Vues conformes avant blanchiment | Vues conformes après blanchiment |
| --- | --- | --- |
| 0,04 | 0 | 38 |
| 0,40 | 54 | 54 |

Un blanchiment ajusté sur la vue complète d’apprentissage change les diagnostics de diversité des neuf vues. La rétention de KL reste identique à la tolérance numérique. RankMe mesure le rang effectif à partir des valeurs singulières. [Garrido et al., 2023](https://proceedings.mlr.press/v202/garrido23a.html).

Sur le jeu commun des trois coefficients, 0,12 donne neuf vues conformes dans trois fits sur six, face à zéro sur six à 0,04 et six sur six à 0,40.

---

## Un lecteur par masque est testé à encodeur figé

À encodeur 0,40 et cible 0,40 figés, le lecteur par masque passe de 0,3148 à 0,5998 sur de nouvelles observations. L’oracle sous covariance connue vaut 0,6023. La rétention de KL est conservée à encodeur figé. [Conditionnement gaussien, Data 140](https://data140.org/textbook/content/chapter-25/multivariate-normal-conditioning/).

| Coefficient de l’encodeur et de la cible | Lecteur | Score empirique moyen |
| --- | --- | --- |
| 0,04 | Appris | 0,4026 |
| 0,04 | Par masque | 0,6518 |
| 0,04 | Commun recalibré | 0,5017 |
| 0,40 | Appris | 0,3148 |
| 0,40 | Par masque | 0,5998 |
| 0,40 | Commun recalibré | 0,3813 |

Les lecteurs par masque sont ajustés par moindres carrés ordinaires sur des observations distinctes du test. Ils s’appliquent aux huit masques de cette banque.

---

## Annexe. Trois coefficients sur TEST_C

| Panneau | Graine | Coefficient | Score prédictif | Vues conformes sur 9 | Part de KL à poids égaux |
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
