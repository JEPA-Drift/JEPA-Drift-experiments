# Transfert à encodeur et cible figés

`EXPLORATORY_NOT_CONFIRMATORY` · T1-N · `COMPLETE`

T1-R reprend la graine locale. T1-N utilise des observations et des masques préspécifiés distincts. Les deux panneaux partagent les mêmes poids parent. Le score de chaque fit est calculé sur le risque moyen et le risque témoin moyen, à poids égaux par masque.

Le contrôle permute les groupes jour par jour, avec huit pentes et les moyennes du vrai masque. Le lecteur par covariance empirique est équivalent aux moindres carrés ordinaires sur les observations d’ajustement projetées pour le masque. Il utilise un nouvel estimateur du lecteur à poids figés sur la même information latente.

| variant | domain | reader | mean | min | max |
| --- | --- | --- | --- | --- | --- |
| XG1_C004 | KNOWN | LEARNED | 0,4016 | 0,3284 | 0,4611 |
| XG1_C004 | KNOWN | MASK_LOOKUP | 0,6504 | 0,6150 | 0,6767 |
| XG1_C004 | KNOWN | MASK_PERM | 0,5008 | 0,4265 | 0,5721 |
| XG1_C004 | KNOWN | ORACLE_EVAL_ONLY | 0,6511 | 0,6158 | 0,6776 |
| XG1_C004 | KNOWN | PLUGIN | 0,6504 | 0,6150 | 0,6767 |
| XG1_C004 | KNOWN | SHARED_OLS | 0,5015 | 0,4274 | 0,5726 |
| XG1_C004 | NOVEL | LEARNED | 0,5207 | 0,4802 | 0,5664 |
| XG1_C004 | NOVEL | MASK_INTERP | 0,5027 | 0,4640 | 0,5377 |
| XG1_C004 | NOVEL | MASK_PERM_INTERP | 0,5203 | 0,4926 | 0,5521 |
| XG1_C004 | NOVEL | ORACLE_EVAL_ONLY | 0,6864 | 0,6503 | 0,7298 |
| XG1_C004 | NOVEL | PLUGIN | 0,6857 | 0,6496 | 0,7292 |
| XG1_C004 | NOVEL | SHARED_OLS | 0,5203 | 0,4927 | 0,5521 |
| XG1_C040 | KNOWN | LEARNED | 0,3101 | 0,2060 | 0,4472 |
| XG1_C040 | KNOWN | MASK_LOOKUP | 0,5967 | 0,5585 | 0,6692 |
| XG1_C040 | KNOWN | MASK_PERM | 0,3762 | 0,2790 | 0,4822 |
| XG1_C040 | KNOWN | ORACLE_EVAL_ONLY | 0,5974 | 0,5593 | 0,6700 |
| XG1_C040 | KNOWN | PLUGIN | 0,5967 | 0,5585 | 0,6692 |
| XG1_C040 | KNOWN | SHARED_OLS | 0,3772 | 0,2803 | 0,4829 |
| XG1_C040 | NOVEL | LEARNED | 0,5196 | 0,4972 | 0,5659 |
| XG1_C040 | NOVEL | MASK_INTERP | 0,5142 | 0,4713 | 0,5774 |
| XG1_C040 | NOVEL | MASK_PERM_INTERP | 0,5092 | 0,4636 | 0,5746 |
| XG1_C040 | NOVEL | ORACLE_EVAL_ONLY | 0,6966 | 0,6733 | 0,7433 |
| XG1_C040 | NOVEL | PLUGIN | 0,6959 | 0,6726 | 0,7426 |
| XG1_C040 | NOVEL | SHARED_OLS | 0,5091 | 0,4634 | 0,5746 |

[Par panneau](by_panel.csv) · [Par fit](by_fit.csv) · [Par masque](by_mask.csv) · [Comparaisons](comparisons.csv) · [Contrôles des lecteurs](fit_checks.csv) · [Paramètres et empreintes](fit_bindings.json) · [Génération](cohorts.json)
