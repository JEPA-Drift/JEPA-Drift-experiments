# Stream 32-D6 · Audit 3C · 2 décembre 2026

**`D6_READY_FOR_SCIENTIFIC_RECEPTION`** · profil `D6_REDUCED_DESCRIPTIVE`. Les sept phases sont scellées, les audits indépendants `PRE_ALT` et `ALT` ont donné `PASS`, et `FINAL` est publié. Les trois cellules effectives sont `NULL_FAILED` dans chacun des deux blocs nuls externes. Le statut des contrastes est `NULL_FAILED_NO_GAIN_CLAIM`. Les RMST ci-dessous décrivent les délais aux FPR atteintes. [Publication finale](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/FINAL.json) · [Reçu d’audit ALT](../logs/stream-32-d6/runs/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/FINAL/publication.json)

## 1. Intégrité, périmètre et ressources

- Design `04e606a47c780a00bf4c6beaade2a1d94bb9d0486c95f251f8dee7e1cff8c86e`, réalisation `e6bdd29b5e7c63dfcff6f36f756b3087e779dec11457153766dad44e3b3fd419`, base `519eaf5f3e229e0ca02e951955e58c804571f10d`, plan de graines `2c99f2dc30f1da34e2e8fda6c8ca27da068e5315d8e0a0d55000cbfd8979172e`. La capsule des sept blocs et le calendrier sont respectivement `96a04c514348c06b2174c33f2aec7885bcf44aa64336fe315859529b8df63162` et `99117b3ff427865ed21abba659db35141c5d9cb3db1588f6c208d60297400581`. Les 568 empreintes historiques concordent. `PENDING_POST_FAST_FORWARD` reste ouvert pour T7 sur `main` sous Option A. [Descripteur](../logs/stream-32-d6/runs/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/descriptor.json) · [Inventaire](INVENTORY-stream-32-d6-A0.sha256) · [Option A](DECISION-stream-32-d6-t7-base-qualification-20261129.md)
- `PRE_ALT` a reconstruit les sources, les graines, le bruit, les fits REF et FIT, la grille DEV, les alias, la calibration globale, les deux nuls et leurs appariements. Sceau SHA-256 `aca3d234029a139af35db64fd0320a6a9b107ba88a144f3961cebaf19380e542`. L’audit `ALT` a revalidé ce sceau, vérifié l’identité du bruit avec le préfixe `ALT_NULL`, rejoué le score aux extrémités de chaque partition ALT et reconstruit les statistiques et les tables FAIR. Reçu ALT canonique SHA-256 `d76ee05201f943e0c8b3eab3c7ee514cbd41abbeba8c8020f61cdcf0edb39a11`. [Sceau PRE_ALT](../logs/stream-32-d6/runs/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/PRE_ALT/seal.json) · [Auditeur](../tools/ops/audit_stream32_d6.py)
- Les dix fichiers du candidat publié concordent octet pour octet avec le manifeste et le reçu indépendant. Les huit CSV ont été relus en précision `round_trip`, avec vérification du nombre de lignes, du schéma et des identifiants de filiation. `manifest.json` SHA-256 `84525d9435f5b4ca6b437d6179937af78022cd3d873455b5b3e2497aa90cd221`. `FINAL.json` SHA-256 `eb9ba36bb3fa05c312e5d892de1527393e7eab049e84c5aebe6a3a4451416dd2`. Le journal compte 153 entrées sans artefact orphelin. Sa tête est `370c98e5d67c46de3a13d856aa5728c2f46f66dbe2893b8546f81ea7b77ed459`. [Manifeste](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/manifest.json) · [Tête scellée](../logs/stream-32-d6/runs/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/journal/000152.json)

| Phase | Couverts par le sceau | SHA-256 de `PHASE.json` |
| --- | --- | --- |
| SETUP | Deux repères indépendants, REF pour l’injection et FIT pour la surveillance | `b1a860364af4ee7624c66fd3e3f625a0f2e64771cf316e26488730b38b047787` |
| DEV | 1 000 nuls et 200 injections par famille, 16 partitions | `d13a6618fb21ba06282d4fe811408a08bb0a06be1ff68e1e5aa45b521e7fde33` |
| CAL | 4 000 chemins communs aux trois cellules, 32 partitions | `4943abb96efa3ec3c95ac5e7c07a5508f376adc5ef5ecba9878aa3f3fa5df73f` |
| HOLD | 4 000 chemins, 32 partitions | `813b64fbd2e208ac2c4bf0f66c20ccd890b6767a419228132e55cbdfbf0cf7f8` |
| ALT_NULL | 4 000 chemins, 32 partitions et préfixe de 1 000 chemins appariés | `98058a4e810e900049eacfcdb46571f5f638eebf409555b0a771ffd7e22bae3f` |
| ALT | 1 000 injections par famille, quatre familles et 32 partitions | `23565685cb1741fcef30781569b95873bb3b9ea947106ab1ddaca443ca011bf0` |
| FINAL | Publication atomique du candidat audité | `6aca7b8c74f51e212b0b6d3ea7e27b8abc20909144deef6a05afcf4d57da3a8d` |

| CSV FAIR | Lignes | SHA-256 |
| --- | ---: | --- |
| `calibration.csv` | 18 | `1edfab8952dc5e57b7e6ea110d44653f694000c0fb7d5630c235e2807b57fe6f` |
| `dev_summary.csv` | 48 | `d5872c0d16e094e33055aebde2295af1b59625b50c0dfaca81a3e9adec86b517` |
| `null_checks.csv` | 90 | `7fd47fdb69c3d03155e18d7dd4e68722ecc514d5d0e644d4e0888e8ba12d8ed2` |
| `null_pairs.csv` | 18 | `4f972009afea2966a8679d83dc55b2d655e91f5bc54bf9b76acb0677799894c3` |
| `alt_metrics.csv` | 24 | `ff6cd7eb6f69383064e6b3d7c2278b318bcf6cee26e9d7915f344cd2ac248b66` |
| `alt_contrasts.csv` | 42 | `d42dc7d7154aa5a817dc6c78567b381e238002e157832080997052cb6a3c1128` |
| `detection_curves.csv` | 15 000 | `332570a41afd78031a82ed0661f0b3b9f12fb8db6c523012e21d6ad68ca7927c` |
| `diagnostics.csv` | 6 961 | `d76dde9492de38759e90571d2b309ebc933ec6236b1736edd62a96017b083bcd` |

| Invocation | CPU (s) | Mur (s) | Pic cgroup (Mio) | Vérifications d’affinité |
| --- | ---: | ---: | ---: | ---: |
| [SETUP, DEV, CAL](../logs/stream-32-d6/runtime/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/receipts/d57a7b46-c45e-473e-8775-6dd095fb6ae7.json) | 216,525385 | 217,828936 | 253,03 | 431 |
| [HOLD, ALT_NULL](../logs/stream-32-d6/runtime/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/receipts/1600cfb3-0ff8-4c90-8292-797b147842f3.json) | 161,839780 | 163,373586 | 277,66 | 323 |
| [ALT](../logs/stream-32-d6/runtime/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/receipts/4094c18c-7cc9-49d3-8758-b5da9da7c711.json) | 464,324882 | 467,813728 | 311,42 | 927 |
| [FINAL](../logs/stream-32-d6/runtime/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/receipts/5875205f-d391-4319-9216-898324c394e5.json) | 427,094049 | 430,539718 | 398,09 | 853 |

Les quatre invocations ont terminé avec `rc=0`, une réservation de 2 722 s CPU, une affinité singleton, un reçu `MEASURED` au drainage `POPULATED_0`, zéro perte de compteur et zéro événement mémoire. Total **1 269,784096 s CPU**, **1 279,555968 s murales cumulées**, solde **20 330,215904 s CPU**. Le plus grand fichier du staging fait 959 512 octets et le plus grand fichier publié 3 580 300 octets, sous le plafond de 52 428 800 octets. L’enveloppe limite chaque invocation à 2 000 s applicatives et 2 700 s sous systemd, avec 8 Gio de mémoire. Les deux arrêts de qualification synthétique sont consignés séparément. [Enveloppe](../configs/pca_info_online_d6_draft.yaml) · [Bilan 3A](RECEIPT-stream-32-d6-3A-consolidated-20261202.md)

## 2. Fond empirique, calendrier et transport

D3 contient les 239 historiques les plus longs parmi les constituants actuels du S&P 500. Le biais de survivants conditionne le périmètre. Les sept blocs contiennent 3 050 dates distinctes, toutes antérieures à 2020. Les chemins de 250 séances tirent un départ uniforme avec remise, puis un signe indépendant par séance, commun à tous les actifs. Les répliques Monte-Carlo peuvent réutiliser les mêmes dates. L’évaluation porte uniquement sur des translations injectées dans les rendements. REF et FIT utilisent deux covariances centrées Ledoit–Wolf estimées séparément. La transformation moniteur garde un centre nul et surveille PC2 à PC21 dans FIT. [Calendrier et graines](../configs/pca_info_online_d6_draft.yaml) · [Producteur](../experiments/pca_info_online_d6.py)

| Rôle | Dates incluses | Séances distinctes | Départs admissibles | Répliques |
| --- | --- | ---: | ---: | ---: |
| REF | 2005-01-03 au 2006-12-26 | 500 | — | — |
| FIT | 2007-04-03 au 2010-03-24 | 750 | — | — |
| DEV_NULL | 2010-06-28 au 2011-09-01 | 300 | 51 | 1 000 |
| DEV_ALT | 2011-12-06 au 2013-02-15 | 300 | 51 | 200 par famille |
| CAL | 2013-05-22 au 2014-12-19 | 400 | 151 | 4 000 |
| HOLD | 2016-04-07 au 2017-11-03 | 400 | 151 | 4 000 |
| ALT_BUNDLE | 2018-02-09 au 2019-09-12 | 400 | 151 | 4 000 nuls et les mêmes 1 000 premiers bruits injectés par famille |

La symétrisation conserve les amplitudes, les énergies et les produits extérieurs instantanés. Les 32 chemins témoins de chaque bloc donnent zéro écart projeté sur 3 200 000 composantes et zéro défaut de signe de carré unitaire sur 8 000 séances. Le signe commun modifie les ACF signées et efface le levier signé. Les ACF d’énergie gardent leur valeur exacte après changement de signe. Les quantiles de score absolu sont eux aussi invariants à ce changement. [Diagnostics avant et après symétrisation](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/diagnostics.csv)

| Bloc | Trace covariance FIT | Corrélation hors diagonale RMS | Q95 / Q99 / Q99,9 de \|score\| | ACF énergie brute aux lags 1 / 5 / 20 | ACF énergie résiduelle aux lags 1 / 5 / 20 |
| --- | ---: | ---: | --- | --- | --- |
| CAL | 3,033 | 0,208 | 0,764 / 1,127 / 1,693 | 0,215 / 0,220 / −0,022 | 0,120 / 0,027 / 0,051 |
| HOLD | 3,725 | 0,257 | 0,856 / 1,321 / 2,293 | 0,327 / 0,145 / 0,008 | 0,338 / 0,108 / −0,021 |
| ALT_NULL | 5,007 | 0,259 | 1,019 / 1,469 / 2,218 | 0,282 / 0,120 / 0,112 | 0,365 / 0,204 / 0,071 |

La médiane sur les 20 axes de l’ACF signée en valeur absolue, au lag 1, passe de 0,048 à 0,011 sur CAL, de 0,051 à 0,008 sur HOLD et de 0,047 à 0,007 sur ALT_NULL après symétrisation. Les distances de Frobenius entre covariances centrées des scores sont 0,774 entre CAL et HOLD, 1,103 entre CAL et ALT_NULL et 0,903 entre HOLD et ALT_NULL. Elles sont calculées à partir des variances et corrélations des blocs complets dans le même repère. La dispersion change entre périodes et la garantie marginale par rang est limitée à un nouveau chemin du bloc CAL, en intégrant le tirage de CAL. Les FPR externes décrivent le transport calendaire aux seuils réalisés. [Variances, corrélations et ACF par bloc et strate](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/diagnostics.csv)

## 3. DEV, CAL et contrôles nuls

DEV minimise la moyenne à poids égaux des 12 RMST des trois politiques et quatre familles, avec un seuil DEV propre à chaque politique et multiplicateur. Pour les multiplicateurs 1, 4, 16 et 64, les J sont respectivement **175,565**, **194,699**, **218,515** et **197,768** séances. La sélection fixe `s²_DEV = s²_COMMON = 0,0034068772765664954`. Les trois cellules DEV sont des alias exacts des cellules COMMON. Les comptages et seuils ci-dessous s’appliquent aux deux priors logiques. [Grille DEV](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/dev_summary.csv) · [Seuils CAL et identifiants](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/calibration.csv)

| Politique | Seuil gelé h | CAL k / 4 000 | CAL % | HOLD k / 4 000 · FPR % · CP % | ALT_NULL k / 4 000 · FPR % · CP % |
| --- | ---: | ---: | ---: | --- | --- |
| INFO | 0,04003444717605701 | 199 | 4,975 | 366 · 9,150 · [8,410 ; 9,935] | 1 522 · 38,050 · [36,782 ; 39,331] |
| PREFIX | 0,028923155361228643 | 199 | 4,975 | 1 252 · 31,300 · [30,092 ; 32,528] | 2 102 · 52,550 · [51,238 ; 53,859] |
| FULL_K | 0,03372200814664494 | 34 | 0,850 | 3 596 · 89,900 · [89,082 ; 90,674] | 2 817 · 70,425 · [69,215 ; 71,613] |

CAL compte les franchissements en échantillon, avec un rang maximal de 199. Pour FULL_K, 542 maxima sont ex æquo au bord avant `nextafter`. Les six bornes CP inférieures sur HOLD et ALT_NULL dépassent 6 %. Chaque paire entre politiques a échoué au TOST dans les deux blocs, avec la même lecture sous DEV par alias. Les bornes CP du tableau sont les deux bornes unilatérales à 95 %, conditionnelles au bloc, au fit et au seuil réalisés. [Contrôles par bloc et par quart de départ](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/null_checks.csv)

| Paire A−B | HOLD · écart et Tango 90 % (points) | ALT_NULL · écart et Tango 90 % (points) |
| --- | --- | --- |
| INFO−PREFIX | −22,150 [−23,411 ; −20,905] | −14,500 [−15,949 ; −13,052] |
| INFO−FULL_K | −80,750 [−81,792 ; −79,657] | −32,375 [−34,031 ; −30,701] |
| PREFIX−FULL_K | −58,600 [−59,956 ; −57,219] | −17,875 [−19,434 ; −16,312] |

Les intervalles Tango sont appariés et le TOST exige que l’intervalle soit strictement à l’intérieur de ±1 point. La lecture historique à queue 0,05/3 échoue également entre politiques. Pour DEV−COMMON à politique fixe, `b=c=0` et l’écart nul découlent de l’identité des cellules. Les seuils CAL portent les mêmes identifiants sur HOLD, ALT_NULL et ALT. [Paires, comptes discordants et lectures Tango](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/null_pairs.csv)

## 4. ALT descriptif aux FPR atteintes

La RMST est la moyenne de `min(T, 250)` en séances, jour d’alarme inclus. Une alarme à la séance 250 compte comme détection. Les intervalles nominaux à 95 % utilisent 10 000 rééchantillonnages appariés de réplications entières par famille. Ils quantifient l’incertitude Monte-Carlo conditionnelle. Les identités de bruit sont communes aux politiques et priors, et chaque famille ALT reprend exactement les 1 000 premiers chemins de son nul apparié. [Métriques et censure](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/alt_metrics.csv) · [Courbes par séance](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/detection_curves.csv)

| F2 | COMMON · RMST [IC] | DEV · RMST [IC] | Censures dans chaque prior |
| --- | --- | --- | ---: |
| INFO | 101,861 [98,622 ; 105,191] | 101,861 [98,622 ; 105,191] | 30/1 000 |
| PREFIX | 134,763 [130,696 ; 138,753] | 134,763 [130,696 ; 138,753] | 133/1 000 |
| FULL_K | 131,419 [127,358 ; 135,343] | 131,419 [127,358 ; 135,343] | 110/1 000 |
| INFO−FULL_K | −29,558 [−34,038 ; −24,890] | −29,558 [−34,038 ; −24,890] | — |

Pour F2, l’interaction par réplication `(INFO−FULL_K)_DEV − (INFO−FULL_K)_COMMON` vaut **0,000 [0,000 ; 0,000]** par identité. Les deux comparaisons intra-prior touchent des cellules `NULL_FAILED` et échouent aux deux TOST. Les deux comparaisons cross-prior INFO et FULL_K sont des zéros structurels et touchent également des cellules `NULL_FAILED`. Le contraste à quatre termes reste `NULL_FAILED_NO_GAIN_CLAIM`. [Contrastes et qualification FPR](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/alt_contrasts.csv)

| Contrôle · COMMON = DEV | INFO · RMST / censures | PREFIX · RMST / censures | FULL_K · RMST / censures |
| --- | --- | --- | --- |
| F0 diffuse | 107,940 / 79 | 134,306 / 153 | 132,143 / 152 |
| F1 tail | 157,984 / 290 | 162,704 / 357 | 149,581 / 282 |
| HEAD | 55,367 / 0 | 78,161 / 2 | 79,755 / 0 |

HEAD atteint un minimum `f_E=0,2165` sur les 16 profils, sous le seuil 0,8. La borne unilatérale PREFIX est 80,502 séances, sous le seuil de détectabilité de 200. Le contraste de non-infériorité calculé aux FPR atteintes vaut −30,610 séances, avec une borne supérieure −28,421 à queue 0,05/3. L’échec de géométrie et les nuls échoués laissent HEAD `HEAD_DESCRIPTIVE_NOT_ALIGNED` et excluent un verdict de non-infériorité. Le Stream 32-T7 P1+P4 fournit un repère historique non apparié, avec multiplicateur 4 et six cellules HOLD validées. La différence de fond, de repères et de calibration empêche une attribution causale au changement de loi. [Contrôles HEAD et ALT](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/alt_contrasts.csv) · [Audit T7](AUDIT-stream-32-t7-p1-p4-full-20261129.md)

## 5. Sélection et stabilité des repères

Sur F2, INFO sélectionne en moyenne 3,400 axes par séance et change de masque sur 31,116 % des transitions. PREFIX sélectionne 15,908 axes et change sur 10,647 % des transitions. FULL_K conserve les 20 axes. Les fréquences de sélection des axes moniteur PC3/9/17/21 sont 0,030 % / 36,112 % / 49,385 % / 32,420 % pour INFO et 93,246 % / 91,924 % / 77,255 % / 30,688 % pour PREFIX. Ces fréquences décrivent des axes du moniteur, tandis que le support injecté est défini dans REF. Les masques sont partagés entre priors et diagnostiqués sur toutes les séances. [Dynamique des masques](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/diagnostics.csv)

| Famille | Rétention euclidienne E | Proxy joint E / I* | Proxy joint P4 / I* | Fuite euclidienne PC1 |
| --- | ---: | ---: | ---: | ---: |
| F0 | 38,330 % | 48,251 % | 10,724 % | 0,455 % |
| F1 | 18,530 % | 24,523 % | 2,535 % | 0,298 % |
| F2 | 37,558 % | 40,199 % | 5,951 % | 0,145 % |
| HEAD | 60,554 % | 84,698 % | 33,566 % | 0,804 % |

Les fractions sont des moyennes sur les injections, dans le sous-espace résiduel E ou ses quatre premiers axes P4. Pour F2, la somme diagonale des `q_k` représente 17,825 % du proxy REF, tandis que le proxy joint E vaut 40,199 %. La covariance REF projetée dans le repère blanchi FIT a des diagonales de 0,098 à 0,443 et une valeur hors diagonale maximale en module de 0,137. Cela documente le changement de géométrie entre les deux repères. Sur les témoins, l’écart moyen sur axes entre variance conditionnelle de la moyenne et correction nominale `1/m` est de −0,0214 sur CAL, −0,0207 sur HOLD et −0,0200 sur ALT_NULL. `qhat` et `M` gardent leur rôle d’heuristiques gaussiennes sous D6. Les masques portent sur la statistique d’évidence et les 20 scores restent accessibles. [Projections, covariance REF/FIT et correction nominale](../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/diagnostics.csv)

La campagne réduite est disponible pour réception descriptive. `RECEPTION_GO` et `GIT_CLOSEOUT_GO` restent absents. [Projet de réception](DRAFT-RECEPTION_GO-stream-32-d6-20261202.md)
