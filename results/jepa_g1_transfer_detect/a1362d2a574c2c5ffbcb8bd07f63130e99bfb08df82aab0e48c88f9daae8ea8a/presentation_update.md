# Trois observations sur des poids figés

## 1. La géométrie des vues répond au coefficient

À 0,40, les 54 vues du parent satisfont la règle de diversité. Le blanchiment appris à 0,04 rend 38 vues conformes, avec la même divergence de Kullback–Leibler (KL) retenue.

| Coefficient | Fits à 9 vues conformes sur 9 | Score prédictif moyen | KL retenue |
| --- | ---: | ---: | ---: |
| 0,04 | 0/6 | 0,4027 | 35,75 % |
| 0,12 | 3/6 | 0,3551 | 36,59 % |
| 0,40 | 6/6 | 0,3141 | 38,46 % |

Notes orateur. Rappeler les 63 refus RankMe, les 46 refus de participation et le rang huit. Expliquer le changement de coordonnées. Les trois valeurs de coefficient fixées couvrent un contraste descriptif. Environ trois minutes. [Refus historiques](../../jepa_g1_followup/fb3c76e0459d33f2a228db3fc7c3ad67571f23cd5533f212fd1ca4cb73fcb4a5/historical_failures.csv) · [Blanchiment TRAIN](../../jepa_g1_followup/fb3c76e0459d33f2a228db3fc7c3ad67571f23cd5533f212fd1ca4cb73fcb4a5/whitening_diagnostic.csv) · [Comparaison des coefficients](../../jepa_g1_followup/fb3c76e0459d33f2a228db3fc7c3ad67571f23cd5533f212fd1ca4cb73fcb4a5/coefficient_comparison.csv)

---

## 2. Le transfert dépend du lecteur sur les masques inédits

Score moyen à 0,40 sur les 32 masques inédits par panneau · T1-N.

| reader | mean | min | max |
| --- | --- | --- | --- |
| LEARNED | 0,5196 | 0,4972 | 0,5659 |
| MASK_INTERP | 0,5142 | 0,4713 | 0,5774 |
| MASK_PERM_INTERP | 0,5092 | 0,4636 | 0,5746 |
| ORACLE_EVAL_ONLY | 0,6966 | 0,6733 | 0,7433 |
| PLUGIN | 0,6959 | 0,6726 | 0,7426 |
| SHARED_OLS | 0,5091 | 0,4634 | 0,5746 |

![Lecteurs et masques inédits](T1-N/readers_novel.png)

Notes orateur. Dans TEST_R du complément antérieur, à couple fixé à 0,40, le score passe de 0,3148 à 0,5998, avec une baisse du risque relatif de 41,6 % et un oracle à 0,6023. Dans les comparaisons croisées, l’encodeur qui obtient le meilleur score suit le coefficient de la cible maintenue fixe, dans chacun des deux panneaux. Distinguer la cible EMA des ancres initiales. Le lecteur par covariance empirique correspond à des moindres carrés sur les projections de FIT pour chaque masque. Le contrôle par permutation quotidienne maintient le nombre de pentes et les moyennes du vrai masque. Environ trois minutes. [TEST_R](../../jepa_g1_followup/fb3c76e0459d33f2a228db3fc7c3ad67571f23cd5533f212fd1ca4cb73fcb4a5/readout_test_metrics.csv) · [Décomposition des risques](../../jepa_g1_followup/fb3c76e0459d33f2a228db3fc7c3ad67571f23cd5533f212fd1ca4cb73fcb4a5/population_risk_decomposition.csv) · [Comparaison à cible figée](../../jepa_g1_followup/fb3c76e0459d33f2a228db3fc7c3ad67571f23cd5533f212fd1ca4cb73fcb4a5/readout_panel_summary.csv) · [Transfert T1-N](T1-N/summary.csv)

---

## 3. La détection et la rétention varient selon la famille

La matrice compare les représentations à huit dimensions, avec un horizon de 250 jours et une rupture de 0,25 nat par jour dans l’espace brut · T2-N.

| variant | family | rmst | power | I_Z |
| --- | --- | --- | --- | --- |
| PCA8_RESIDUAL_TRAIN | F0_ISOTROPIC_RESIDUAL | 112,3779 | 0,9551 | 0,0978 |
| PCA8_RESIDUAL_TRAIN | F1_TAIL_RESIDUAL | 245,7314 | 0,0537 | 0,0003 |
| PCA8_RESIDUAL_TRAIN | F2_STRUCTURED_RESIDUAL | 96,1914 | 0,9980 | 0,1102 |
| PCA8_RESIDUAL_TRAIN | F_HEAD_RESIDUAL | 56,7803 | 1,0000 | 0,2485 |
| XG1_C004 | F0_ISOTROPIC_RESIDUAL | 127,2731 | 0,9310 | 0,0827 |
| XG1_C004 | F1_TAIL_RESIDUAL | 234,5456 | 0,2025 | 0,0095 |
| XG1_C004 | F2_STRUCTURED_RESIDUAL | 120,8910 | 0,9710 | 0,0828 |
| XG1_C004 | F_HEAD_RESIDUAL | 72,9587 | 1,0000 | 0,1823 |
| XG1_C040 | F0_ISOTROPIC_RESIDUAL | 114,6976 | 0,9531 | 0,0955 |
| XG1_C040 | F1_TAIL_RESIDUAL | 239,2972 | 0,1351 | 0,0062 |
| XG1_C040 | F2_STRUCTURED_RESIDUAL | 112,8281 | 0,9808 | 0,0901 |
| XG1_C040 | F_HEAD_RESIDUAL | 69,0524 | 1,0000 | 0,1917 |
| PCA8_RESIDUAL_TRAIN | EQUAL_FAMILY | 127,7703 | 0,7517 | 0,1142 |
| XG1_C004 | EQUAL_FAMILY | 138,9171 | 0,7761 | 0,0893 |
| XG1_C040 | EQUAL_FAMILY | 133,9688 | 0,7673 | 0,0959 |

![Délais restreints par famille](T2-N/rmst_by_family.png)

Notes orateur. Deux panneaux, trois graines de réseau par panneau. Distinguer les 4 000 trajectoires CAL, les 8 000 HOLD et les 512 ALT par famille et panneau. C040 présente un délai restreint plus court sur F1, où seuls 13,51 % des chemins donnent une alarme avant ou au jour 250. En moyenne équipondérée des quatre familles, son délai est plus long que celui de PCA8. Les FPR HOLD moyennes valent 5,26 % pour C040 et 5,24 % pour PCA8. Quatre comparaisons appariées sur six passent le critère de ±1 point de pourcentage. Le statut global est `NULL_COMPARABILITY_NOT_ESTABLISHED`. Le score prédictif et la KL retenue répondent à deux questions distinctes. Environ trois minutes. [FPR par cellule](T2-N/hold_summary.csv) · [Comparaisons appariées](T2-N/paired_summary.csv) · [Équivalence des FPR](T2-N/fpr_comparisons.csv) · [Familles T2-R](T2-R/family_summary.csv)
