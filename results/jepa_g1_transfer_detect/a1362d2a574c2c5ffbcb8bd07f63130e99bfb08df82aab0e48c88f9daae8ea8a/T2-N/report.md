# Détection sur poids figés

`EXPLORATORY_NOT_CONFIRMATORY` · T2-N · `COMPLETE`

Deux panneaux gaussiens, trois graines de réseau par panneau, dimension huit. L’horizon est de 250 jours et l’intensité d’injection brute est de 0,25 nat. La moyenne entre familles leur donne des poids égaux.

La calibration par rang donne une borne marginale avant réalisation de CAL, sous échangeabilité conditionnellement à l’ajustement. Les taux de fausse alarme observés viennent du HOLD indépendant. Le temps moyen restreint compte la censure au jour 250.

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

## Contrastes primaires descriptifs C040 moins PCA8

| panel | family | delta_delay | delta_power |
| --- | --- | --- | --- |
| 0 | EQUAL_FAMILY | 4,6462 | 0,0119 |
| 0 | F1_TAIL_RESIDUAL | -5,2734 | 0,0638 |
| 1 | EQUAL_FAMILY | 7,7510 | 0,0192 |
| 1 | F1_TAIL_RESIDUAL | -7,5951 | 0,0990 |

Comparabilité des fausses alarmes. `NULL_COMPARABILITY_NOT_ESTABLISHED`.

[FPR par méthode, panel et graine](hold_summary.csv) · [Comparaisons appariées des nuls](fpr_comparisons.csv) · [Contrastes des ruptures](paired_summary.csv) · [Seuils et maxima](calibration.csv)
