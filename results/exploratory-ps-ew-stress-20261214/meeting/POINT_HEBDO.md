# Point hebdomadaire — audit R09

## A. Qualification MOSUM historique

**10 PASS et 2 INCONCLUSIVE** sur les 12 cellules nulles au plafond de qualification de **10 %**. Les deux cellules AR(1) ont déclenché 23/320 et 39/320 chemins. Les bornes supérieures des IC exacts sont 10,59 % et 16,28 %. Le dossier ne mesure pas une FPR native à 5 %. Les 4 032 trajectoires sont celles de P02, dont 3 840 nulles et 192 alternatives. Le sous-ensemble des codes 6–8 donne **22/36** à T=941 et **12/36** à T=2495 après agrégation descriptive postérieure à la campagne.

## B. PS_EW natif

Deux événements admissibles dans la même époque, avec H60 entier à l’intérieur de cette époque. Une méthode ne peut associer qu’une première alarme dans cette époque, soit une **couverture maximale de 50 %**. Couverture observée **0/2** dans les sept cellules sur 2 495 séances. La perte est 60 et le retard observé est NA. SPY reste indisponible. Le catalogue mensuel est rétrospectif, construit sur le même panel de survivants que les moniteurs.

## C. Diagnostic des scores sauvegardés — POST HOC

Aucune première alarme au seuil enregistré sur le pli des événements de 2011. Sur les scores déjà sauvegardés de PC2_21/INFO, la sensibilité à 0,10 fois le seuil donne 1 association et 0 prétrigger, avec 8 premières alarmes. À 0,05 fois le seuil, 9 premières alarmes donnent 0 association et 1 prétrigger. Ces seuils post hoc ne constituent pas une performance calibrée ou validée.

## D. Protocole semi-natif R08

Dix fonds empiriques réutilisés, mêmes seuils et même onset connu à J+64 dans chaque pli. Quatre directions du FIT (MARKET PC1, HEAD PC2–5, TAIL PC18–21, DIFFUSE PC2–21), deux intensités J=0,125 et 0,25 et deux signes opposés. Les 160 variantes et 1 120 couples cellule–variante ne sont pas des répétitions indépendantes. J est un proxy gaussien d’intensité dans le FIT. La KL native réelle reste inconnue.

## E. R08 COMPLETE — pertes descriptives

Chaque entrée cellule est la **perte moyenne H125 / H60** en séances, moyenne des deux signes dans chaque pli puis moyenne des dix plis. Les prétriggers à droite comptent des couples cellule–variante, sur 140 par famille et intensité. Une perte égale à l’horizon peut être une censure ou un prétrigger.

| Famille | J | PC1_20 INFO | PC1_20 PREFIX | PC1_20 FULL20 | PC2_21 INFO | PC2_21 PREFIX | PC2_21 FULL20 | PC1 FIXED | Pré-déclenchements |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| MARKET | 0.125 | 75,50 / 49,25 | 78,25 / 50,55 | 95,70 / 59,15 | 123,30 / 60,00 | 125,00 / 60,00 | 125,00 / 60,00 | 43,30 / 30,25 | 14/140 |
| MARKET | 0.25 | 59,95 / 43,40 | 60,90 / 43,65 | 71,35 / 50,05 | 123,30 / 60,00 | 125,00 / 60,00 | 125,00 / 60,00 | 37,50 / 24,55 | 14/140 |
| HEAD | 0.125 | 88,50 / 56,45 | 87,20 / 56,70 | 92,65 / 59,35 | 85,30 / 54,45 | 80,05 / 51,40 | 91,25 / 58,50 | 120,90 / 60,00 | 14/140 |
| HEAD | 0.25 | 70,40 / 49,90 | 65,85 / 47,50 | 70,35 / 49,65 | 69,15 / 48,60 | 61,35 / 43,40 | 70,00 / 49,20 | 120,90 / 60,00 | 14/140 |
| TAIL | 0.125 | 100,55 / 58,50 | 120,45 / 60,00 | 106,95 / 59,55 | 96,00 / 57,35 | 112,05 / 60,00 | 95,65 / 57,95 | 120,90 / 60,00 | 14/140 |
| TAIL | 0.25 | 79,70 / 54,75 | 98,15 / 59,80 | 78,65 / 53,60 | 75,30 / 52,85 | 87,65 / 56,95 | 71,00 / 50,25 | 120,90 / 60,00 | 14/140 |
| DIFFUSE | 0.125 | 106,70 / 59,40 | 113,60 / 60,00 | 95,05 / 58,25 | 105,20 / 58,60 | 100,75 / 57,35 | 93,85 / 58,25 | 120,90 / 60,00 | 14/140 |
| DIFFUSE | 0.25 | 87,25 / 56,35 | 84,85 / 57,75 | 71,80 / 50,15 | 84,40 / 55,40 | 76,35 / 52,30 | 70,10 / 49,35 | 120,90 / 60,00 | 14/140 |

Contrôles **Delta=0** : 70/70 couples reproduisent les scores et premières alarmes du parent. Pré-déclenchements aux pseudo-onsets par cellule : PC1_20/INFO 1/10, PC1_20/PREFIX 1/10, PC1_20/FULL20 1/10, PC2_21/INFO 1/10, PC2_21/PREFIX 1/10, PC2_21/FULL20 1/10, PC1/FIXED 1/10.

Contraste cible TAIL, J=0,25, PC2_21, H125. Différence de perte INFO moins comparateur. Valeur négative favorable à INFO.

| Comparateur | Ensemble | Fonds | Moyenne | Médiane | Min à max |
| --- | --- | ---: | ---: | ---: | ---: |
| PREFIX | ALL_FOLDS | 10 | -12.35 | -11.75 | -27.00 à +2.00 |
| PREFIX | COMMON_RISK | 9 | -13.72 | -12.00 | -27.00 à +2.00 |
| FULL20 | ALL_FOLDS | 10 | +4.30 | +1.00 | -11.50 à +22.00 |
| FULL20 | COMMON_RISK | 9 | +4.78 | +1.00 | -11.50 à +22.00 |

Comparaison à dose et horizon identiques, sur les dix fonds. MARKET contre PREFIX -1.70, MARKET contre FULL20 -1.70, HEAD contre PREFIX +7.80, HEAD contre FULL20 -0.85, TAIL contre PREFIX -12.35, TAIL contre FULL20 +4.30, DIFFUSE contre PREFIX +8.05, DIFFUSE contre FULL20 +14.30.

## F. Décision

Le plafond de couverture natif est d’abord une limite de mesure liée à deux événements dans une seule époque. Les faibles scores au seuil enregistré sur 2011 localisent un problème de sensibilité dans ces fenêtres. La sensibilité post hoc montre le coût possible en pré-déclenchements. Dans le stress, le contraste cible s’inverse quand FULL20 remplace PREFIX : ces résultats ne justifient pas de sélectionner une politique ni de recalibrer un seuil. La FPR native, la causalité des gains, le concept drift supervisé et la performance future restent inconnus. P21 et P22 restent bloqués.

[Provenance des métriques](METRICS_PROVENANCE.csv)
