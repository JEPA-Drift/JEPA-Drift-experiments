# Point hebdomadaire D6 · 2 décembre 2026

**Campagne réduite terminée.** `PRE_ALT` et `ALT` ont donné `PASS`. Les six contrôles nuls externes sont `NULL_FAILED`. Les délais restent publiés à titre descriptif aux FPR atteintes. Toute revendication de gain de délai est exclue. [Audit 3C](prompts/AUDIT-stream-32-d6-20261202.md)

## 1. Fond empirique et split

239 constituants S&P 500 actuels parmi les historiques les plus longs. Les résultats sont conditionnels à ce panel de survivants, aux blocs et aux fits fixés. Les chemins de 250 séances tirent un départ avec remise, puis un signe indépendant par séance, commun aux actifs. Le périmètre couvre des translations injectées dans les rendements antérieurs à 2020. [Calendrier et provenance](configs/pca_info_online_d6_draft.yaml)

| Bloc | Dates incluses | Séances | Départs | Répliques |
| --- | --- | ---: | ---: | ---: |
| REF / FIT | 2005-01-03–2006-12-26 / 2007-04-03–2010-03-24 | 500 / 750 | — | — |
| DEV_NULL / DEV_ALT | 2010-06-28–2011-09-01 / 2011-12-06–2013-02-15 | 300 / 300 | 51 / 51 | 1 000 / 200 par famille |
| CAL | 2013-05-22–2014-12-19 | 400 | 151 | 4 000 |
| HOLD | 2016-04-07–2017-11-03 | 400 | 151 | 4 000 |
| ALT_BUNDLE | 2018-02-09–2019-09-12 | 400 | 151 | 4 000 nuls, 1 000 injections appariées par famille |

La trace de covariance des scores dans le repère FIT passe de **3,033** sur CAL à **3,725** sur HOLD et **5,007** sur ALT_NULL. Les produits extérieurs instantanés sont conservés par la symétrisation. La garantie marginale par rang couvre le bloc CAL. [Diagnostics de fond](results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/diagnostics.csv)

## 2. Faux positifs aux seuils CAL gelés

4 000 chemins communs aux politiques par bloc. Bornes CP unilatérales à 95 %, conditionnelles au bloc, au fit et au seuil réalisés. DEV a retenu le multiplicateur 1, ce qui donne trois cellules et deux priors logiques identiques. [Contrôles nuls](results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/null_checks.csv)

| Politique | HOLD · FPR % [bornes CP] | ALT_NULL · FPR % [bornes CP] |
| --- | --- | --- |
| INFO | 9,150 [8,410 ; 9,935] | 38,050 [36,782 ; 39,331] |
| PREFIX | 31,300 [30,092 ; 32,528] | 52,550 [51,238 ; 53,859] |
| FULL_K | 89,900 [89,082 ; 90,674] | 70,425 [69,215 ; 71,613] |

Toutes les bornes inférieures dépassent 6 %. Les comparaisons entre politiques échouent aux TOST Tango dans les deux blocs. [Paires appariées](results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/null_pairs.csv)

## 3. F2 aux FPR atteintes

RMST à 250 séances, avec IC bootstrap apparié nominal à 95 %, conditionnel aux 1 000 injections F2 sur les mêmes bruits. Les valeurs sous COMMON et DEV sont identiques par construction. [Métriques ALT](results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/alt_metrics.csv)

| Politique | COMMON · RMST [IC] | DEV · RMST [IC] | Censures par prior |
| --- | --- | --- | ---: |
| INFO | 101,861 [98,622 ; 105,191] | 101,861 [98,622 ; 105,191] | 30/1 000 |
| PREFIX | 134,763 [130,696 ; 138,753] | 134,763 [130,696 ; 138,753] | 133/1 000 |
| FULL_K | 131,419 [127,358 ; 135,343] | 131,419 [127,358 ; 135,343] | 110/1 000 |

INFO−FULL_K vaut −29,558 séances [−34,038 ; −24,890] dans chaque prior. L’interaction entre priors vaut 0 [0 ; 0] par identité. Statut `NULL_FAILED_NO_GAIN_CLAIM`. [Contrastes F2](results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/alt_contrasts.csv)

### Contrôles F0, F1 et HEAD

RMST en séances / censures sur 1 000 injections appariées par famille. Les deux priors partagent les mêmes cellules. [Métriques et censure](results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/alt_metrics.csv)

| Famille | INFO | PREFIX | FULL_K |
| --- | ---: | ---: | ---: |
| F0 diffuse | 107,940 / 79 | 134,306 / 153 | 132,143 / 152 |
| F1 tail | 157,984 / 290 | 162,704 / 357 | 149,581 / 282 |
| HEAD | 55,367 / 0 | 78,161 / 2 | 79,755 / 0 |

HEAD manque le seuil de géométrie (`f_E` minimal 0,217 pour 0,8). La borne PREFIX satisfait le critère de détectabilité (80,502 séances pour un plafond de 200). HEAD reste descriptif. Le Stream 32-T7 constitue un repère historique non apparié. [Contrôles HEAD](results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/alt_contrasts.csv) · [Audit T7](prompts/AUDIT-stream-32-t7-p1-p4-full-20261129.md)
