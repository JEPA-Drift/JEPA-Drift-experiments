# Détection sur poids figés

`EXPLORATORY_NOT_CONFIRMATORY` · T2-R · `COMPLETE_REPRODUCED`

Deux panneaux gaussiens, trois graines de réseau par panneau, dimension huit. L’horizon est de 250 jours et l’intensité d’injection brute est de 0,25 nat. La moyenne entre familles leur donne des poids égaux.

La calibration par rang donne une borne marginale avant réalisation de CAL, sous échangeabilité conditionnellement à l’ajustement. Les taux de fausse alarme observés viennent du HOLD indépendant. Le temps moyen restreint compte la censure au jour 250.

| variant | family | rmst | power | I_Z |
| --- | --- | --- | --- | --- |
| PCA8_RESIDUAL_TRAIN | F0_ISOTROPIC_RESIDUAL | 108,9531 | 0,9746 | 0,0999 |
| PCA8_RESIDUAL_TRAIN | F1_TAIL_RESIDUAL | 244,4785 | 0,0684 | 0,0003 |
| PCA8_RESIDUAL_TRAIN | F2_STRUCTURED_RESIDUAL | 97,0117 | 0,9980 | 0,1102 |
| PCA8_RESIDUAL_TRAIN | F_HEAD_RESIDUAL | 55,6562 | 1,0000 | 0,2485 |
| XG1_C004 | F0_ISOTROPIC_RESIDUAL | 123,1582 | 0,9447 | 0,0855 |
| XG1_C004 | F1_TAIL_RESIDUAL | 234,0299 | 0,2064 | 0,0095 |
| XG1_C004 | F2_STRUCTURED_RESIDUAL | 119,7663 | 0,9707 | 0,0828 |
| XG1_C004 | F_HEAD_RESIDUAL | 71,2018 | 1,0000 | 0,1823 |
| XG1_C040 | F0_ISOTROPIC_RESIDUAL | 109,6497 | 0,9746 | 0,0987 |
| XG1_C040 | F1_TAIL_RESIDUAL | 238,4824 | 0,1543 | 0,0062 |
| XG1_C040 | F2_STRUCTURED_RESIDUAL | 113,6055 | 0,9779 | 0,0901 |
| XG1_C040 | F_HEAD_RESIDUAL | 68,1595 | 1,0000 | 0,1917 |
| PCA8_RESIDUAL_TRAIN | EQUAL_FAMILY | 126,5249 | 0,7603 | 0,1147 |
| XG1_C004 | EQUAL_FAMILY | 137,0391 | 0,7804 | 0,0900 |
| XG1_C040 | EQUAL_FAMILY | 132,4743 | 0,7767 | 0,0967 |

## Contrastes primaires descriptifs C040 moins PCA8

| panel | family | delta_delay | delta_power |
| --- | --- | --- | --- |
| 0 | EQUAL_FAMILY | 4,8366 | 0,0114 |
| 0 | F1_TAIL_RESIDUAL | -3,7422 | 0,0664 |
| 1 | EQUAL_FAMILY | 7,0622 | 0,0215 |
| 1 | F1_TAIL_RESIDUAL | -8,2500 | 0,1055 |

Comparabilité des fausses alarmes. `NULL_COMPARABILITY_NOT_ESTABLISHED`.

[FPR par méthode, panel et graine](hold_summary.csv) · [Comparaisons appariées des nuls](fpr_comparisons.csv) · [Contrastes des ruptures](paired_summary.csv) · [Seuils et maxima](calibration.csv)
