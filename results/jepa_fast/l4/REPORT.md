# Rapport JEPA Fast v3.1 sur L4

`EXPLORATORY_NOT_CONFIRMATORY` · état `COMPLETE`

[Tables comparatives G et F](COMPARAISON_GLOBALE.md) · [métadonnées et effectifs](STATUS.json) · [décisions DEV](decisions.json)

## Banc gaussien

Population épinglée p239, J=.25 nat/jour, rupture au jour 1 et H250. Le rapport comparatif présente le délai RMST jour inclus, la puissance, les écarts de risque appariés et la rétention analytique de KL pour les cartes linéaires. Les cartes non linéaires ont des proxies de moyenne distincts.

Le témoin choisi sur DEV `RANDOM_WHITE20` atteint 115.37 j en FINAL. Les recettes présélectionnées donnent L_ADD 127.73 j, RMLP_GATE_SIG 129.70 j, T_MEAN 155.23 j.

Aucune recette promue ne réduit le RMST moyen face au témoin à couverture élargie. Les rappels à H250, le proxy local et la KL linéaire figurent séparément dans les agrégats.

Pour RMLP_GATE_SIG, les deux intervalles appariés de différence FPR tiennent dans ±1 pp, une marge descriptive.

## Finance simulée

Comparaison primaire FULL à p20,d8 avec seuil CAL par rang, risque HOLD sur 375 jours et traduction de J=.002/.008/.125 dans les rendements. Le temps de premier hit produit trois horizons post-rupture. Le critère principal moyenne les pertes à H125 sur DIFFUSE et TAIL aux deux intensités faibles.

| Générateur | Recette | Témoin DEV | Δ perte faible (j), IC descriptif | Δ par panneau (j) | Risque |
| --- | --- | --- | --- | --- | --- |
| F1_SYNTH_PARAM | L_ADD | PCA_TOP | +0.190 [-0.117, +0.497] | +0.30, +0.08 | FPR_ALERT |
| F1_SYNTH_PARAM | RMLP_GATE_SIG | PCA_TOP | +0.078 [-0.210, +0.365] | +0.08, +0.07 | FPR_ALERT |
| F1_SYNTH_PARAM | T_MEAN | PCA_TOP | +0.294 [-0.058, +0.645] | +0.35, +0.23 | FPR_ALERT |
| F2_SBOOT_SYNTH | L_ADD | RANDOM_FULL | +0.229 [+0.006, +0.453] | +0.14, +0.32 | FPR_ALERT |
| F2_SBOOT_SYNTH | RMLP_GATE_SIG | RANDOM_FULL | +0.127 [-0.098, +0.352] | +0.11, +0.14 | FPR_ALERT |
| F2_SBOOT_SYNTH | T_MEAN | RANDOM_FULL | +0.393 [+0.171, +0.616] | +0.33, +0.46 | FPR_ALERT |

La perte faible augmente pour chaque recette et chaque panneau face au témoin gelé. Les rappels faibles à H125 restent proches de 1 à 3 %. Plusieurs comparaisons présentent un écart de FPR excessif ou insuffisamment précis. Une répétition EXTRA de calibration seule est écartée, les écarts de perte observés ne justifiant pas cette prolongation.

## Ablations DEV

| Générateur | RMLP_GATE_SIG | Alertes VOL | FPR HOLD |
| --- | --- | --- | --- |
| F1_SYNTH_PARAM | FULL → INFO | 9.00 % → 7.00 % | 5.12 % → 4.94 % |
| F1_SYNTH_PARAM | CONT → EWMA_CONT | 9.00 % → 4.67 % | 5.12 % → 6.12 % |
| F2_SBOOT_SYNTH | FULL → INFO | 14.33 % → 5.67 % | 5.19 % → 3.81 % |
| F2_SBOOT_SYNTH | CONT → EWMA_CONT | 14.33 % → 2.67 % | 5.19 % → 4.62 % |

INFO change le choix des axes à carte fixe. L’EWMA réduit les alertes VOL pour les trois cartes et les deux générateurs dans ces cohortes. La perte faible RMLP_GATE_SIG après EWMA évolue en sens opposés entre les deux générateurs. Le capteur signé a ses propres seuils et conserve le centre théorique nul. Le tableau comparatif sépare les politiques et capteurs.

L’extension p97 emboîtée préserve les vingt rendements et leur translation. La dégradation appariée de perte faible pour la carte dense est plus faible que celle de PCA_TOP en F1 et plus forte en F2. L’effet relatif change de sens entre générateurs.

## Périmètre historique

Les travaux PCA Native restent clos. Le résumé documentaire fourni dans `09_NOTE_INTEGRATION.md` rapporte sous F historique et à H125/J=.02 TAIL des rappels INFO/FULL de 2,00/2,125 % sur F1 et 1,50/3,375 % sur F2, avec des risques HOLD différents. Ce sont des repères historiques sans nouvelle estimation, et aucune référence native valide n’est disponible pour H60.

La campagne emploie `F1_SYNTH_PARAM` et `F2_SBOOT_SYNTH`. L’état paramétrique historique F1 est indisponible ou sans autorisation d’export. `F2_SBOOT_REAL_LOCAL_ONLY_NOT_RUN`. Les analogues synthétiques partagent un mécanisme GJR-Student et ne constituent pas deux validations sur marchés indépendants. La performance sur les générateurs historiques et sur les marchés reste ouverte.

## Exécution et vérifications

Python 3.12.9 dans `.venv/bin/python`, NumPy 2.4.4, SciPy 1.17.1, PyTorch 2.6.0+cu124 et NVIDIA L4. Le bus systemd utilisateur était absent. Le worker livré a été soumis dans une session détachée via `setsid`, avec le même fichier d’environnement privé, le reçu atomique, `.exit` puis `codex queue --resume`. Le microjob a effectivement réveillé le fil. La publication sur la branche dédiée s’effectue avec les hooks de confidentialité.

Les smokes ciblés contrôlent régressions OLS, rang, parité CPU/CUDA du scan, absence de fuite des valeurs masquées, causalité des états, séparation des cohortes, emboîtement et injection en espace brut. Le défaut d’extraction impaire T_QUERY en BF16 est conservé dans `g-dev` et sa reprise FP32 dans `g-repair`.

| Microprofil | Appareil | Débit par seconde |
| --- | --- | --- |
| L_ADD | cpu | 414.0 |
| L_ADD | cuda | 243.4 |
| RMLP_GATE | cpu | 250.3 |
| RMLP_GATE | cuda | 182.4 |
| T_QUERY | cpu | 0.6 |
| T_QUERY | cuda | 78.0 |
| FULL_SCAN | cpu | 957.8 |
| FULL_SCAN | cuda | 35285.3 |

Les relevés ponctuels d’utilisation GPU pendant T_MEAN donnent 78–79 % en G et 21–22 % en F. Ces mesures ponctuelles ne donnent pas la moyenne sur les vagues.

Les expérimentations optionnelles d4/d16, p97 naturel, p239 financier, F0_MATCHED et modèles temporels ne sont pas incluses. Le signal de nuisance motive surtout une qualification séparée du capteur causal sur des cohortes nouvelles. Les écarts de localisation ne motivent pas une qualification confirmatoire de l’encodeur.

| Vague | État | Temps (s) | CAL/HOLD/ALT bases |
| --- | --- | --- | --- |
| g-dev | PARTIAL | 64.5 | 512/512/128 |
| g-repair | COMPLETE | 102.6 | 512/512/128 |
| g-sig | COMPLETE | 16.6 | 512/512/128 |
| g-promote | COMPLETE | 155.5 | 512/512/128 |
| g-final | COMPLETE | 275.8 | 4000/8000/512 |
| f-dev | COMPLETE | 82.1 | 400/800/150 |
| f-policy | COMPLETE | 982.1 | 400/800/150 |
| f-causal | COMPLETE | 57.2 | 400/800/150 |
| f-nested | COMPLETE | 72.4 | 400/800/150 |
| f-final | COMPLETE | 220.3 | 1600/2400/480 |

Les CSV publics contiennent les agrégats synthétiques et les comparaisons appariées des recettes, du risque et des ablations. Les comparaisons de délai entre deux témoins et les vecteurs de premiers hits restent dans les sorties locales de vague. Les signes d’une même base y sont rangés dans l’ordre − puis +.

## Reproduction

La consolidation à partir des sorties locales se régénère directement avec `experiments.jepa_fast.report`. Les commandes de calcul ci-dessous utilisent le code corrigé pour la précision. Elles ne reproduisent pas l’extraction BF16 défectueuse archivée sous `g-dev`. En G FINAL et en F, les cartes ont été ajustées ou évaluées avec la correction.

```bash
PY="$PWD/.venv/bin/python"
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
"$PY" -m experiments.jepa_fast.smoke
"$PY" -m experiments.jepa_fast.run_grid g-dev --recipes L_ADD L_GATE L_ANALYTIC RMLP_ADD RMLP_GATE T_MEAN T_QUERY --seeds 101 --steps 800
"$PY" -m experiments.jepa_fast.run_grid g-repair --recipes L_ADD L_GATE L_ANALYTIC RMLP_ADD RMLP_GATE T_MEAN T_QUERY_FP32 --seeds 101 --steps 800
"$PY" -m experiments.jepa_fast.run_grid g-sig --recipes RMLP_GATE RMLP_GATE_SIG --seeds 101 --steps 800
"$PY" -m experiments.jepa_fast.decide G logs/jepa_fast/l4/stages/g-repair logs/jepa_fast/l4/g-screen-selection.json --additional-dev logs/jepa_fast/l4/stages/g-sig
"$PY" -m experiments.jepa_fast.run_grid g-promote --recipes L_ADD RMLP_GATE_SIG T_MEAN L_GATE --seeds 102 --steps 3200
"$PY" -m experiments.jepa_fast.decide G logs/jepa_fast/l4/stages/g-promote logs/jepa_fast/l4/g-promotion-selection.json
"$PY" -m experiments.jepa_fast.run_grid g-final --recipes L_ADD RMLP_GATE_SIG T_MEAN --seeds 102 --steps 3200 --finite-g-proxy
"$PY" -m experiments.jepa_fast.run_grid f-dev --recipes L_ADD RMLP_GATE_SIG T_MEAN --seeds 101 --steps 800
"$PY" -m experiments.jepa_fast.decide F logs/jepa_fast/l4/stages/f-dev logs/jepa_fast/l4/f-selection.json
"$PY" -m experiments.jepa_fast.run_grid f-policy --recipes RMLP_GATE_SIG T_MEAN --seeds 101 --steps 800
"$PY" -m experiments.jepa_fast.run_grid f-causal --recipes RMLP_GATE_SIG T_MEAN --seeds 101 --steps 800
"$PY" -m experiments.jepa_fast.run_grid f-nested --recipes L_ADD RMLP_GATE_SIG --seeds 101 --steps 800
"$PY" -m experiments.jepa_fast.run_grid f-final --recipes L_ADD RMLP_GATE_SIG T_MEAN --seeds 101 102 --steps 800 --extra-supports
"$PY" -m experiments.jepa_fast.report
```
