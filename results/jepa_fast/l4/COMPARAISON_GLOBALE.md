# Comparaison JEPA Fast v3.1 sur L4

`EXPLORATORY_NOT_CONFIRMATORY`

## Banc gaussien

Vague `g-final`, d8, p239, J=.25 et rupture au jour 1. CAL/HOLD/ALT par panneau et famille ALT donnent 4000/8000/512 chemins. Le témoin DEV est `RANDOM_WHITE20`. Les méthodes aléatoires sont moyennées sur quatre tirages par panneau.

| Méthode | RMST global (j) | F0 | F1 | F2 | HEAD | FPR, plage des panneaux | KL exacte retenue | Proxy local / J | Risque apparié |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| L_ADD | 127.73 | 108.4 j / 96.4 % | 242.2 j / 10.8 % | 102.1 j / 99.7 % | 58.3 j / 100.0 % | 4.45 % à 5.17 % | 42.61 % | 42.84 % | RISK_INCONCLUSIVE |
| PCA_SPREAD20 | 119.82 | 119.3 j / 94.6 % | 122.1 j / 90.5 % | 137.8 j / 93.2 % | 100.1 j / 100.0 % | 4.76 % à 5.08 % | 39.87 % | 40.01 % | COMMON_NOMINAL_ALPHA_ONLY |
| PCA_TOP | 126.37 | 107.3 j / 97.4 % | 244.7 j / 6.9 % | 98.3 j / 99.9 % | 55.2 j / 100.0 % | 4.84 % à 5.12 % | 45.18 % | 45.33 % | COMMON_NOMINAL_ALPHA_ONLY |
| RANDOM_FULL | 145.60 | 145.8 j / 88.4 % | 201.5 j / 54.3 % | 132.0 j / 94.3 % | 103.2 j / 97.2 % | 4.73 % à 4.91 % | 27.80 % | 27.88 % | RISK_INCONCLUSIVE |
| RANDOM_WHITE20 | 115.37 | 115.3 j / 95.4 % | 123.1 j / 93.5 % | 113.0 j / 97.0 % | 110.1 j / 97.0 % | 5.07 % à 5.26 % | 38.89 % | 39.01 % | — |
| RMLP_GATE_SIG | 129.70 | 111.8 j / 96.5 % | 233.9 j / 20.9 % | 107.8 j / 99.0 % | 65.3 j / 100.0 % | 4.95 % à 5.09 % | — | 39.01 % | COMMON_NOMINAL_ALPHA_ONLY |
| T_MEAN | 155.23 | 151.3 j / 85.5 % | 211.5 j / 46.4 % | 164.3 j / 77.8 % | 93.7 j / 99.9 % | 4.47 % à 4.83 % | — | 24.75 % | RISK_INCONCLUSIVE |

Les cellules des quatre familles combinent RMST jour inclus et rappel à H250. La KL exacte est calculable pour les cartes linéaires. La sensibilité locale des cartes non linéaires est un proxy de moyenne. Les rapports du proxy fini figurent dans les CSV lorsque calculés.

### Ablation SIGReg

| Recette | RMST global (j) | Rappel | FPR |
| --- | --- | --- | --- |
| RMLP_GATE | 131.60 | 80.66 % | 4.59 % |
| RMLP_GATE_SIG | 125.98 | 87.50 % | 4.39 % |

L’adaptation conserve enseignant EMA et cible masquée. Elle remplace la pénalité variance-covariance par un écart de fonctions caractéristiques sur 64 projections. La quadrature symétrique utilise 17 nœuds entre 0 et 5 et un facteur commun de 32 observations pour les trois vues. Le coefficient .5 a été contrôlé sur trois mini-lots d’initialisation. Le code est écrit à partir de la statistique publiée. [Balestriero et LeCun, §4–5](https://arxiv.org/html/2511.08544v1)

## Générateurs financiers synthétiques

Primaire FULL continu à p20,d8. Le premier hit est mesuré pendant T375 avec rupture au jour 126. À H125, `loss_H0` vaut le lag à partir de zéro aux hits post-rupture et 125 aux préalarmes ou censures. Le bras VOL multiplie la variance par 1,5 et mesure les alertes de nuisance. J est un proxy de translation construit avec REF, sans interprétation KL ou Sharpe dans ces générateurs.

Vague `f-final`, 1600/2400/480 CAL/HOLD/bases ALT par générateur et panneau. Les deux signes partagent leur base. Les risques et intervalles F2 sont conditionnels aux banques synthétiques d’évaluation.

### F1_SYNTH_PARAM

Témoin iso-d choisi sur DEV selon la perte moyenne des quatre cellules faibles et les deux panneaux `PCA_TOP`.

| Méthode | Perte faible (j) | Rappel faible | Préalarme faible | Rappel J=.125 | VOL | FPR par panneau (plage) | Δ perte faible appariée (j), IC descriptif | Risque apparié |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| L_ADD | 123.83 | 2.10 % | 0.61 % | 18.89 % | 9.32 % | 4.10 % à 5.52 % | +0.190 [-0.117, +0.497] | FPR_ALERT |
| PCA_TOP | 123.64 | 2.27 % | 0.78 % | 9.01 % | 8.23 % | 3.88 % à 4.62 % | — | — |
| RMLP_GATE_SIG | 123.71 | 2.19 % | 0.62 % | 14.93 % | 9.06 % | 4.17 % à 5.44 % | +0.078 [-0.210, +0.365] | FPR_ALERT |
| T_MEAN | 123.93 | 2.04 % | 0.47 % | 13.02 % | 7.24 % | 4.31 % à 5.12 % | +0.294 [-0.058, +0.645] | FPR_ALERT |

| Support | J_ref | L_ADD | PCA_TOP | RMLP_GATE_SIG | T_MEAN |
| --- | --- | --- | --- | --- | --- |
| DIFFUSE | 0.002 | 124.2 j / 1.6 % | 123.8 j / 2.2 % | 124.1 j / 1.8 % | 123.9 j / 2.2 % |
| DIFFUSE | 0.008 | 123.7 j / 2.3 % | 123.9 j / 1.7 % | 123.2 j / 2.7 % | 124.3 j / 1.8 % |
| DIFFUSE | 0.125 | 115.8 j / 29.6 % | 119.2 j / 16.7 % | 116.3 j / 27.7 % | 118.6 j / 19.2 % |
| TAIL | 0.002 | 123.5 j / 2.3 % | 123.1 j / 3.0 % | 123.4 j / 2.3 % | 123.8 j / 2.0 % |
| TAIL | 0.008 | 123.9 j / 2.2 % | 123.8 j / 2.2 % | 124.1 j / 1.9 % | 123.8 j / 2.2 % |
| TAIL | 0.125 | 122.2 j / 8.2 % | 124.1 j / 1.4 % | 123.9 j / 2.2 % | 122.6 j / 6.8 % |
| VOL | ×1,5 variance | 9.32 % | 8.23 % | 9.06 % | 7.24 % |

| Support secondaire | J_ref | L_ADD | PCA_TOP | RMLP_GATE_SIG | T_MEAN |
| --- | --- | --- | --- | --- | --- |
| HEAD | 0.008 | 123.3 j / 2.6 % | 123.1 j / 3.2 % | 123.1 j / 2.7 % | 123.5 j / 2.7 % |
| HEAD | 0.125 | 106.6 j / 55.8 % | 96.5 j / 80.6 % | 103.6 j / 63.5 % | 116.7 j / 26.8 % |
| FACTOR | 0.125 | 124.5 j / 1.0 % | 124.7 j / 0.9 % | 124.6 j / 1.0 % | 124.2 j / 1.4 % |

### F2_SBOOT_SYNTH

Témoin iso-d choisi sur DEV selon la perte moyenne des quatre cellules faibles et les deux panneaux `RANDOM_FULL`.

| Méthode | Perte faible (j) | Rappel faible | Préalarme faible | Rappel J=.125 | VOL | FPR par panneau (plage) | Δ perte faible appariée (j), IC descriptif | Risque apparié |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| L_ADD | 124.27 | 1.48 % | 0.22 % | 10.76 % | 7.66 % | 4.35 % à 4.60 % | +0.229 [+0.006, +0.453] | FPR_ALERT |
| RANDOM_FULL | 124.04 | 1.92 % | 0.15 % | 14.89 % | 10.10 % | 4.36 % à 5.44 % | — | — |
| RMLP_GATE_SIG | 124.17 | 1.65 % | 0.14 % | 5.90 % | 7.24 % | 3.79 % à 5.38 % | +0.127 [-0.098, +0.352] | FPR_ALERT |
| T_MEAN | 124.43 | 1.30 % | 0.08 % | 7.94 % | 3.59 % | 3.90 % à 4.04 % | +0.393 [+0.171, +0.616] | FPR_ALERT |

| Support | J_ref | L_ADD | RANDOM_FULL | RMLP_GATE_SIG | T_MEAN |
| --- | --- | --- | --- | --- | --- |
| DIFFUSE | 0.002 | 124.1 j / 1.6 % | 123.8 j / 2.3 % | 123.9 j / 2.1 % | 124.7 j / 1.0 % |
| DIFFUSE | 0.008 | 124.4 j / 1.6 % | 124.4 j / 1.5 % | 124.7 j / 1.1 % | 124.2 j / 2.0 % |
| DIFFUSE | 0.125 | 119.8 j / 17.5 % | 120.4 j / 14.9 % | 122.1 j / 9.1 % | 121.5 j / 13.2 % |
| TAIL | 0.002 | 124.3 j / 1.4 % | 123.8 j / 2.1 % | 123.9 j / 2.0 % | 124.4 j / 1.0 % |
| TAIL | 0.008 | 124.3 j / 1.4 % | 124.1 j / 1.6 % | 124.2 j / 1.5 % | 124.5 j / 1.2 % |
| TAIL | 0.125 | 123.6 j / 4.0 % | 120.4 j / 14.9 % | 123.8 j / 2.7 % | 123.9 j / 2.7 % |
| VOL | ×1,5 variance | 7.66 % | 10.10 % | 7.24 % | 3.59 % |

| Support secondaire | J_ref | L_ADD | RANDOM_FULL | RMLP_GATE_SIG | T_MEAN |
| --- | --- | --- | --- | --- | --- |
| HEAD | 0.008 | 124.1 j / 1.8 % | 123.7 j / 2.7 % | 124.3 j / 1.6 % | 123.9 j / 2.7 % |
| HEAD | 0.125 | 118.3 j / 22.5 % | 115.0 j / 32.8 % | 115.0 j / 34.3 % | 104.6 j / 63.2 % |
| FACTOR | 0.125 | 124.0 j / 2.0 % | 124.0 j / 1.7 % | 123.8 j / 2.5 % | 124.1 j / 2.0 % |

Dans l’intervalle apparié de perte, la moyenne des erreurs-types au sein d’une cellule borne l’erreur-type de la moyenne des ajustements partageant les chemins. La combinaison quadratique porte sur les cellules support × intensité × panneau, conditionnellement aux paramètres et banques. La marge de risque ±1 pp en FINAL est descriptive et peut rester non résolue.

### Politiques, capteur et dimension

| Générateur | Vague | Carte | Politique | Capteur | Perte faible (j) | Rappel faible | VOL | FPR |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F1_SYNTH_PARAM | f-causal | PCA_TOP | FULL | CONT | 123.20 | 2.58 % | 9.33 % | 6.00 % |
| F1_SYNTH_PARAM | f-causal | PCA_TOP | FULL | EWMA_CONT | 124.07 | 2.08 % | 2.00 % | 4.87 % |
| F1_SYNTH_PARAM | f-causal | PCA_TOP | FULL | EWMA_SIGN | 124.35 | 1.42 % | 1.33 % | 4.62 % |
| F1_SYNTH_PARAM | f-causal | RMLP_GATE_SIG | FULL | CONT | 123.40 | 2.75 % | 9.00 % | 5.12 % |
| F1_SYNTH_PARAM | f-causal | RMLP_GATE_SIG | FULL | EWMA_CONT | 123.15 | 3.12 % | 4.67 % | 6.13 % |
| F1_SYNTH_PARAM | f-causal | RMLP_GATE_SIG | FULL | EWMA_SIGN | 124.08 | 1.79 % | 2.00 % | 4.44 % |
| F1_SYNTH_PARAM | f-causal | T_MEAN | FULL | CONT | 123.56 | 2.42 % | 6.33 % | 5.25 % |
| F1_SYNTH_PARAM | f-causal | T_MEAN | FULL | EWMA_CONT | 124.02 | 1.88 % | 2.67 % | 4.50 % |
| F1_SYNTH_PARAM | f-causal | T_MEAN | FULL | EWMA_SIGN | 123.86 | 2.17 % | 1.33 % | 3.81 % |
| F1_SYNTH_PARAM | f-nested | L_ADD | FULL | CONT | 123.80 | 2.17 % | 6.67 % | 5.31 % |
| F1_SYNTH_PARAM | f-nested | PCA_TOP | FULL | CONT | 123.93 | 1.88 % | 8.00 % | 5.31 % |
| F1_SYNTH_PARAM | f-nested | RMLP_GATE_SIG | FULL | CONT | 123.76 | 2.42 % | 8.33 % | 5.62 % |
| F1_SYNTH_PARAM | f-policy | PCA_TOP | FIXED | CONT | 124.14 | 1.67 % | 4.67 % | 4.63 % |
| F1_SYNTH_PARAM | f-policy | PCA_TOP | FULL | CONT | 123.20 | 2.58 % | 9.33 % | 6.00 % |
| F1_SYNTH_PARAM | f-policy | PCA_TOP | INFO | CONT | 124.32 | 1.29 % | 4.00 % | 4.19 % |
| F1_SYNTH_PARAM | f-policy | PCA_TOP | PREFIX | CONT | 123.60 | 2.46 % | 7.67 % | 4.87 % |
| F1_SYNTH_PARAM | f-policy | RMLP_GATE_SIG | FIXED | CONT | 123.78 | 2.21 % | 3.33 % | 5.06 % |
| F1_SYNTH_PARAM | f-policy | RMLP_GATE_SIG | FULL | CONT | 123.40 | 2.75 % | 9.00 % | 5.12 % |
| F1_SYNTH_PARAM | f-policy | RMLP_GATE_SIG | INFO | CONT | 123.43 | 2.42 % | 7.00 % | 4.94 % |
| F1_SYNTH_PARAM | f-policy | RMLP_GATE_SIG | PREFIX | CONT | 123.47 | 2.92 % | 7.67 % | 5.69 % |
| F1_SYNTH_PARAM | f-policy | T_MEAN | FIXED | CONT | 124.27 | 1.42 % | 1.33 % | 3.25 % |
| F1_SYNTH_PARAM | f-policy | T_MEAN | FULL | CONT | 123.56 | 2.42 % | 6.33 % | 5.25 % |
| F1_SYNTH_PARAM | f-policy | T_MEAN | INFO | CONT | 123.59 | 2.46 % | 4.33 % | 5.81 % |
| F1_SYNTH_PARAM | f-policy | T_MEAN | PREFIX | CONT | 123.74 | 2.25 % | 3.67 % | 5.19 % |
| F2_SBOOT_SYNTH | f-causal | PCA_TOP | FULL | CONT | 123.83 | 2.17 % | 13.33 % | 5.81 % |
| F2_SBOOT_SYNTH | f-causal | PCA_TOP | FULL | EWMA_CONT | 123.71 | 2.12 % | 3.00 % | 5.00 % |
| F2_SBOOT_SYNTH | f-causal | PCA_TOP | FULL | EWMA_SIGN | 123.64 | 2.46 % | 3.67 % | 5.69 % |
| F2_SBOOT_SYNTH | f-causal | RMLP_GATE_SIG | FULL | CONT | 124.00 | 1.88 % | 14.33 % | 5.19 % |
| F2_SBOOT_SYNTH | f-causal | RMLP_GATE_SIG | FULL | EWMA_CONT | 124.22 | 1.50 % | 2.67 % | 4.62 % |
| F2_SBOOT_SYNTH | f-causal | RMLP_GATE_SIG | FULL | EWMA_SIGN | 123.37 | 2.79 % | 3.00 % | 5.75 % |
| F2_SBOOT_SYNTH | f-causal | T_MEAN | FULL | CONT | 123.91 | 2.04 % | 3.33 % | 4.31 % |
| F2_SBOOT_SYNTH | f-causal | T_MEAN | FULL | EWMA_CONT | 123.98 | 2.17 % | 1.33 % | 4.56 % |
| F2_SBOOT_SYNTH | f-causal | T_MEAN | FULL | EWMA_SIGN | 123.33 | 3.00 % | 1.00 % | 5.25 % |
| F2_SBOOT_SYNTH | f-nested | L_ADD | FULL | CONT | 124.62 | 0.96 % | 10.67 % | 3.25 % |
| F2_SBOOT_SYNTH | f-nested | PCA_TOP | FULL | CONT | 124.19 | 1.42 % | 10.33 % | 4.19 % |
| F2_SBOOT_SYNTH | f-nested | RMLP_GATE_SIG | FULL | CONT | 124.52 | 1.17 % | 9.00 % | 3.75 % |
| F2_SBOOT_SYNTH | f-policy | PCA_TOP | FIXED | CONT | 123.82 | 2.08 % | 7.33 % | 4.50 % |
| F2_SBOOT_SYNTH | f-policy | PCA_TOP | FULL | CONT | 123.83 | 2.17 % | 13.33 % | 5.81 % |
| F2_SBOOT_SYNTH | f-policy | PCA_TOP | INFO | CONT | 123.89 | 1.67 % | 9.33 % | 5.81 % |
| F2_SBOOT_SYNTH | f-policy | PCA_TOP | PREFIX | CONT | 123.93 | 1.96 % | 10.33 % | 4.63 % |
| F2_SBOOT_SYNTH | f-policy | RMLP_GATE_SIG | FIXED | CONT | 123.57 | 2.08 % | 5.67 % | 5.19 % |
| F2_SBOOT_SYNTH | f-policy | RMLP_GATE_SIG | FULL | CONT | 124.00 | 1.88 % | 14.33 % | 5.19 % |
| F2_SBOOT_SYNTH | f-policy | RMLP_GATE_SIG | INFO | CONT | 123.95 | 1.88 % | 5.67 % | 3.81 % |
| F2_SBOOT_SYNTH | f-policy | RMLP_GATE_SIG | PREFIX | CONT | 123.90 | 1.92 % | 11.33 % | 4.44 % |
| F2_SBOOT_SYNTH | f-policy | T_MEAN | FIXED | CONT | 123.60 | 2.71 % | 3.67 % | 4.75 % |
| F2_SBOOT_SYNTH | f-policy | T_MEAN | FULL | CONT | 123.91 | 2.04 % | 3.33 % | 4.31 % |
| F2_SBOOT_SYNTH | f-policy | T_MEAN | INFO | CONT | 124.37 | 1.29 % | 3.67 % | 4.06 % |
| F2_SBOOT_SYNTH | f-policy | T_MEAN | PREFIX | CONT | 124.02 | 2.00 % | 4.00 % | 5.06 % |

| Générateur | Carte | Δ p97−p20 apparié (j) |
| --- | --- | --- |
| F1_SYNTH_PARAM | L_ADD | +0.453 [-0.356, +1.263] |
| F1_SYNTH_PARAM | PCA_TOP | +0.721 [-0.138, +1.580] |
| F1_SYNTH_PARAM | RMLP_GATE_SIG | +0.355 [-0.430, +1.139] |
| F2_SBOOT_SYNTH | L_ADD | +0.673 [+0.080, +1.266] |
| F2_SBOOT_SYNTH | PCA_TOP | +0.358 [-0.306, +1.021] |
| F2_SBOOT_SYNTH | RMLP_GATE_SIG | +0.524 [-0.006, +1.055] |

L’extension emboîtée préserve les vingt rendements et leurs translations et ajoute des nuisances indépendantes. Les politiques partagent la carte ajustée sur le nul. Les variantes EWMA utilisent la variance passée et un bornage TRAIN, le signe utilise un centre théorique nul. L’expérience ne fournit aucune garantie d’indépendance multivariée des signes.
