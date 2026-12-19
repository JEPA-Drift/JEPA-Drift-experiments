# PCA Native — rapport scientifique final

**Statut COMPLETE pour le mandat final.** Les deux implémentations R publiées ont été installées et comparées. **hdbinseg** n’a produit aucune date candidate sur l’univers natif présélectionné. Pour **L2hdchange**, le réglage du package a donné des dates sur 96/96 trajectoires nulles. Avec un seuil fixé sur CAL, le dateur n’a localisé aucune des 64 trajectoires à rupture forte. Ces résultats ont motivé l’abstention d’une application native de L2hdchange. D et F sont repris des rapports précédents.

## N — contrôle des implémentations publiées

R 4.5.3, hdbinseg 1.0.3 et L2hdchange 1.0 ont été installés dans le préfixe isolé du run. Les deux packages ont localisé exactement le changement dans les contrôles positif et négatif à 20 séries et 2 495 observations. Sur le contrôle nul AR-Student, hdbinseg a renvoyé zéro date et L2hdchange en a renvoyé 24. Ces trois chemins servent à vérifier l’interface et la convention d’indice. Ils ne sont pas inclus dans les effectifs de puissance. [Documentation hdbinseg](https://cran.r-project.org/web/packages/hdbinseg/refman/hdbinseg.html) · [Documentation L2hdchange](https://cran.r-project.org/web/packages/L2hdchange/refman/L2hdchange.html)

Le pilote de datation réutilise le bootstrap vectoriel stationnaire ajusté sur FIT avant 2013. Les trajectoires font 2 495 observations et représentent 20 coordonnées blanchies FIT. Les changements injectés sont diffus à J=0,008 et 0,125, où J est le proxy gaussien d’information défini dans ces coordonnées. Chaque intensité comprend 32 bases indépendantes et 64 trajectoires signées. Les 64 trajectoires CAL et les 96 trajectoires nulles HOLD sont distinctes. Les mêmes trajectoires servent à tous les dateurs.

| Dateur et calibration | Trajectoires HOLD datées | J=0,008 à ±10 / ±20 | J=0,125 à ±10 / ±20 | Dates parasites à J=0,125, ±10 |
|---|---:|---:|---:|---:|
| hdbinseg, package | 1/96 | 0/64 / 0/64 | 28/64 / 30/64 | 5 |
| hdbinseg, seuil fixe CAL | 2/96 | 0/64 / 0/64 | 46/64 / 51/64 | 22 |
| Double CUSUM Python, par trajectoire | 17/96 | 1/64 / 2/64 | 55/64 / 58/64 | 115 |
| Double CUSUM Python, seuil fixe CAL | 2/96 | 0/64 / 0/64 | 53/64 / 57/64 | 15 |
| L2hdchange, package | 96/96 | 4/64 / 13/64 | 6/64 / 15/64 | 478 |
| L2hdchange, seuil fixe CAL | 7/96 | 0/64 / 0/64 | 0/64 / 0/64 | 2 |
| Two-Way MOSUM Python dense, par trajectoire | 8/96 | 0/64 / 0/64 | 0/64 / 0/64 | 2 |
| Two-Way MOSUM Python dense, seuil fixe CAL | 13/96 | 0/64 / 0/64 | 0/64 / 0/64 | 0 |

Les réglages par trajectoire utilisent 99 tirages internes. hdbinseg applique Double CUSUM aux ruptures de moyenne avec correction temporelle et avec q=0,05. L2hdchange utilise le cas sans voisinage, une demi-fenêtre de 42 séances et alpha=0,05. Le paramètre quantiles détermine les valeurs critiques rapportées. Les taux atteints restent propres aux procédures.

- **hdbinseg.** Au réglage du package, le risque empirique d’au moins une date vaut 1,04 % sur HOLD, avec un intervalle de Wilson à 95 % de 0,18 à 5,67 %. Le Double CUSUM Python recalibré atteint 17,71 % (11,36 à 26,54 %). Avec les deux seuils fixes, les comptes sont identiques sur HOLD, 2/96. À J=0,125 et ±10, l’écart de rappel R moins Python atteint −10,94 points, avec une erreur-type appariée de 5,38 points calculée sur les 32 bases. L’égalité des comptes de risque ne suffit pas à établir une équivalence.
- **L2hdchange.** Le réglage du package donne 884 dates sur les 96 trajectoires nulles. Le seuil fixe ramène ce total à huit dates sur sept trajectoires (7,29 % des trajectoires, intervalle de Wilson de 3,58 à 14,29 %). Aucun appariement n’est observé sous ce seuil à J=0,008 ni à J=0,125. Les appariements obtenus avec le réglage du package s’accompagnent d’un taux d’alerte sur le nul de 100 %. Le nombre de dates parasites et la faible localisation au seuil fixe ne justifient pas de catalogue natif de cette méthode dans ce pilote.

Les précisions, distances absolues, écarts appariés et effectifs complets figurent dans les agrégats SUMMARY.csv, COMPARISONS.csv et CALIBRATION.csv de N/outputs/synthetic/. Les deux comparaisons portent sur un seul générateur à cette géométrie.

## N — passage natif unique

| Réglage figé avant consultation des alarmes | Séances / axes | Dates candidates | Admissibles à H=60 | Capacité exacte | Couverture, délai et perte |
|---|---:|---:|---:|---:|---|
| hdbinseg, Double CUSUM en moyenne avec dépendance temporelle, B=99 | 2 495 / 20 | 0 | 0 | 0 | NA |

Le passage couvre D3-239 de 2010 à 2019. Il utilise PC2–PC21 blanchies dans la base REF antérieure [1256,2006) et le catalogue [2536,5031). Le chargeur borné lit uniquement les rendements autorisés. Le panel natif reste intact. Le test H=60 et la règle de première alarme par époque ont été appliqués aux sept politiques historiques après l’enregistrement du catalogue. Le repère de six événements admissibles n’est pas atteint. Les résultats restent descriptifs sur un panel de survivants, et aucune FPR native n’est estimée. Un catalogue vide à ce réglage ne permet pas de trancher la présence de ruptures dans le marché.

Le passage a pris 4,23 s. Les preuves sont N/NATIVE_PLAN.json, N/outputs/native/SUMMARY.csv et N/outputs/native/PARENT_MATCH.csv.

## D et F — résultats hérités

| Chantier | Résultat conservé | Limite pour le transfert |
|---|---|---|
| D, HAS | INFO 7/64 et FIXED 12/64 transitions admissibles à 10 s | HOLD de 36 essais chez trois sujets avec préfixes stables d’après l’annotation |
| D, INSECTS | INFO associe 4 des 5 transitions de température à une alerte en 250 observations, avec 146 alertes sans association | Un seul flux reconstruit, risque de 4/20 sur les blocs HOLD du régime initial |
| D, SKAB | INFO, PREFIX, FULL et MEWMA alertent sur 25/25 blocs HOLD à H=120 | Même enregistrement normal scindé chronologiquement. Aucun contrôle normal indépendant |
| D, Occupancy | INFO associe 7 des 12 arrivées admissibles, avec 170 alertes sans association | Les périodes inoccupées annotées constituent un proxy du nul |
| F, moniteurs causaux | Bootstrap vectoriel, 2 400 HOLD indépendants sur 20 actifs. Risque INFO 5,08 %, FULL 4,50 % | L’écart apparié vaut +0,58 point, avec une erreur-type de 0,38 point |
| F, passage à un panel plus large | INFO passe de 19,17 % à 8,33 % de rappel à H=125 et J=0,125 entre 20 actifs et 97 actifs projetés sur 20 composantes | Indices de bootstrap appariés. Les sous-espaces FIT et les directions physiques des ruptures diffèrent |

Les sources sont REPORT_IA.md et REPORT_IA_CONTINUATION.md des campagnes précédentes. Les nouveaux calculs se limitent à N. L’installation a pris 32 s, le contrôle à pleine dimension 89 s, la comparaison synthétique initiale 1 014 s et le lot natif avec l’extension HOLD 483 s. Aucun appel Claude ni achat externe.

## Décision de transfert vers JEPA

Commencer la comparaison future sur ruptures simulées à date connue avec deux générateurs, des effets faibles et forts et un témoin de volatilité seule. Geler les représentations sur FIT, régler sur DEV, calibrer sur CAL et mesurer ensuite le risque sur HOLD indépendant. Comparer les pertes sur les mêmes trajectoires et les mêmes horizons, avec incertitude calculée sur les bases indépendantes et non les signes. Réserver la qualification sur données observées aux jeux offrant une calibration et un contrôle de risque défendables.

Le catalogue natif vide de hdbinseg et la calibration de L2hdchange ne fournissent pas, dans cette campagne, de référence financière native pour évaluer un avantage à risque égal. Les contrôles SKAB, INSECTS et Occupancy servent à documenter la sensibilité à l’exposition et à la provenance des annotations. Le protocole exploitable figure dans TRANSFER_JEPA.md. Aucun entraînement JEPA n’a été lancé.
