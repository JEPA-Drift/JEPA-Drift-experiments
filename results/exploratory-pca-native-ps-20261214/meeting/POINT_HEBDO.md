# Point hebdomadaire — 14 décembre 2026

## 1. MOSUM synthétique — qualification P02

- **4 032 trajectoires exécutées** et vérifiées, dont 3 840 sur les 12 cellules nulles et 192 sur les alternatives.
- Le plafond de qualification est **10 %** sur la borne supérieure de l’IC exact à 95 %. Dix cellules nulles sont PASS. Les deux cellules AR(1) sont INCONCLUSIVE.

| Cellule AR(1) | Chemins déclenchés | IC exact à 95 % | Verdict |
| --- | ---: | --- | --- |
| T=941 | 23/320 | [4,61 à 10,59] % | INCONCLUSIVE |
| T=2495 | 39/320 | [8,81 à 16,28] % | INCONCLUSIVE |

Un chemin déclenché contient au moins un événement daté. Les deux verdicts globaux P02 restent INCONCLUSIVE.

## 2. Récupération des ruptures injectées

| T | Récupérés / événements vrais, codes 6–13 | Sous-ensemble 6–8 |
| ---: | ---: | ---: |
| 941 | 25/120 | 22/36 |
| 2495 | 21/120 | 12/36 |

Les cellules à deux onsets ont **24 événements vrais sur 12 chemins**. Le sous-ensemble des codes 6–8 a été agrégé après la campagne. Ce contraste descriptif ne mesure aucun effet causal de la longueur.

## 3. Satellite natif — exploration PS_EW

**COMPLETE, REFERENCE_SMALL.** Dix plis et **2 495 séances** communes, du 3 février 2010 au 31 décembre 2019. Deux onsets admissibles sur quatre. Les deux tombent dans le même pli.

| Cellule | Politique | Associés / admissibles | Couverture | Retard associé | Perte H60 | Alarmes non associées | /250 séances | PRETRIGGERED |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| PC1_20 | INFO | 0/2 | 0 % | NA | 60 | 2 | 0,200 | 0 |
| PC1_20 | PREFIX | 0/2 | 0 % | NA | 60 | 2 | 0,200 | 0 |
| PC1_20 | FULL20 | 0/2 | 0 % | NA | 60 | 1 | 0,100 | 0 |
| PC2_21 | INFO | 0/2 | 0 % | NA | 60 | 2 | 0,200 | 0 |
| PC2_21 | PREFIX | 0/2 | 0 % | NA | 60 | 2 | 0,200 | 0 |
| PC2_21 | FULL20 | 0/2 | 0 % | NA | 60 | 1 | 0,100 | 0 |
| PC1 | FIXED | 0/2 | 0 % | NA | 60 | 2 | 0,200 | 0 |

SPY reste UNAVAILABLE. Le catalogue mensuel PS_EW est rétrospectif et partage D3-239 avec les moniteurs. Le panel est constitué de survivants et les fenêtres de calibration historique se chevauchent entre plis. Le satellite mesure ici l’exposition, la couverture et les alarmes enregistrées. La FPR native, un gain causal, un changement de P(Y|X) et la validation de P21/P22 restent hors des conclusions. PS_EW n’est pas une preuve indépendante.

[Provenance des métriques](METRICS_PROVENANCE.csv)
