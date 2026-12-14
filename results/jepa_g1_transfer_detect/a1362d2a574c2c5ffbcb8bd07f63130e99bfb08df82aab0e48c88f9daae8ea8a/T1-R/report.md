# Transfert à encodeur et cible figés

`EXPLORATORY_NOT_CONFIRMATORY` · T1-R · `COMPLETE`

T1-R reprend la graine locale. T1-N utilise des observations et des masques préspécifiés distincts. Les deux panneaux partagent les mêmes poids parent. Le score de chaque fit est calculé sur le risque moyen et le risque témoin moyen, à poids égaux par masque.

Le contrôle permute les groupes jour par jour, avec huit pentes et les moyennes du vrai masque. Le lecteur par covariance empirique est équivalent aux moindres carrés ordinaires sur les observations d’ajustement projetées pour le masque. Il utilise un nouvel estimateur du lecteur à poids figés sur la même information latente.

| variant | domain | reader | mean | min | max |
| --- | --- | --- | --- | --- | --- |
| XG1_C004 | KNOWN | LEARNED | 0,4024 | 0,3237 | 0,4605 |
| XG1_C004 | KNOWN | MASK_LOOKUP | 0,6504 | 0,6101 | 0,6763 |
| XG1_C004 | KNOWN | MASK_PERM | 0,5020 | 0,4227 | 0,5736 |
| XG1_C004 | KNOWN | ORACLE_EVAL_ONLY | 0,6513 | 0,6110 | 0,6772 |
| XG1_C004 | KNOWN | PLUGIN | 0,6504 | 0,6101 | 0,6763 |
| XG1_C004 | KNOWN | SHARED_OLS | 0,5029 | 0,4238 | 0,5746 |
| XG1_C004 | NOVEL | LEARNED | 0,5200 | 0,4670 | 0,5916 |
| XG1_C004 | NOVEL | MASK_INTERP | 0,5043 | 0,4569 | 0,5398 |
| XG1_C004 | NOVEL | MASK_PERM_INTERP | 0,5197 | 0,4714 | 0,5720 |
| XG1_C004 | NOVEL | ORACLE_EVAL_ONLY | 0,6830 | 0,6445 | 0,7337 |
| XG1_C004 | NOVEL | PLUGIN | 0,6824 | 0,6437 | 0,7331 |
| XG1_C004 | NOVEL | SHARED_OLS | 0,5196 | 0,4713 | 0,5720 |
| XG1_C040 | KNOWN | LEARNED | 0,3129 | 0,2027 | 0,4498 |
| XG1_C040 | KNOWN | MASK_LOOKUP | 0,5982 | 0,5567 | 0,6713 |
| XG1_C040 | KNOWN | MASK_PERM | 0,3780 | 0,2762 | 0,4837 |
| XG1_C040 | KNOWN | ORACLE_EVAL_ONLY | 0,5992 | 0,5577 | 0,6722 |
| XG1_C040 | KNOWN | PLUGIN | 0,5982 | 0,5567 | 0,6713 |
| XG1_C040 | KNOWN | SHARED_OLS | 0,3790 | 0,2773 | 0,4846 |
| XG1_C040 | NOVEL | LEARNED | 0,5271 | 0,4978 | 0,5886 |
| XG1_C040 | NOVEL | MASK_INTERP | 0,5184 | 0,4667 | 0,5995 |
| XG1_C040 | NOVEL | MASK_PERM_INTERP | 0,5124 | 0,4590 | 0,5947 |
| XG1_C040 | NOVEL | ORACLE_EVAL_ONLY | 0,6964 | 0,6738 | 0,7434 |
| XG1_C040 | NOVEL | PLUGIN | 0,6957 | 0,6730 | 0,7428 |
| XG1_C040 | NOVEL | SHARED_OLS | 0,5122 | 0,4588 | 0,5946 |

[Par panneau](by_panel.csv) · [Par fit](by_fit.csv) · [Par masque](by_mask.csv) · [Comparaisons](comparisons.csv) · [Contrôles des lecteurs](fit_checks.csv) · [Paramètres et empreintes](fit_bindings.json) · [Génération](cohorts.json)
