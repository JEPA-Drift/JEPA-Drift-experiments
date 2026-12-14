# G1. Transfert de lecteur et détection sur poids figés

`EXPLORATORY_NOT_CONFIRMATORY`

- T1-R · `COMPLETE`
- T1-N · `COMPLETE`
- T2-R · `COMPLETE_REPRODUCED`
- T2-N · `COMPLETE`

La campagne repose sur deux panneaux gaussiens, chacun avec trois graines de réseau. Le complément étudié ici réutilise les douze modèles parent à 0,04 et 0,40 et la référence à huit composantes principales ajustée sur chaque panneau.

## Géométrie des modèles parent

Le diagnostic parent observe 63 refus RankMe et 46 refus de participation. Les rangs valent huit. Le blanchiment commun d’apprentissage à 0,04 fait passer 38 vues sur 54 avec une rétention de divergence de Kullback–Leibler (KL) invariante. Les trois coefficients du complément antérieur ont donné zéro, trois et six fits conformes sur six.

[Refus historiques](../../jepa_g1_followup/fb3c76e0459d33f2a228db3fc7c3ad67571f23cd5533f212fd1ca4cb73fcb4a5/historical_failures.csv) · [Blanchiment TRAIN](../../jepa_g1_followup/fb3c76e0459d33f2a228db3fc7c3ad67571f23cd5533f212fd1ca4cb73fcb4a5/whitening_diagnostic.csv) · [Comparaison des coefficients](../../jepa_g1_followup/fb3c76e0459d33f2a228db3fc7c3ad67571f23cd5533f212fd1ca4cb73fcb4a5/coefficient_comparison.csv)

## Transfert du lecteur

T1-R reproduit 2 880 lignes au niveau du masque et 144 agrégats au niveau du fit. L’écart absolu maximal de risque ou score est de 2,01 × 10⁻⁸ pour une tolérance de 2 × 10⁻⁶. La reproduction réutilise les graines de la référence locale.

Sur les 32 masques inédits par panneau de T1-N, le score moyen à 0,40 vaut 0,5196 pour le lecteur appris, 0,5092 pour l’interpolation du contrôle à capacité égale, 0,6959 pour le lecteur par covariance empirique et 0,6966 pour l’oracle d’évaluation. Chaque comparaison conserve l’encodeur, la cible EMA et les échelles des ancres. Le lecteur empirique se calcule sur FIT et équivaut aux moindres carrés appliqués aux projections FIT pour chaque masque. Les 32 masques d’un panneau partagent les mêmes observations et les trois graines partagent le même panneau.

[Reproduction T1-R](T1-R/report.md) · [Extension T1-N](T1-N/report.md) · [Archive T1-R indépendante](T1_R_reproduction.tar.gz) · [Archive T1 complète](T1_transfer_complete.tar.gz) · [Erratum sur les poids des panneaux](T1_ERRATUM.md)

## Détection

T2-R reproduit les 14 seuils CAL de la référence locale v2 à 2,44 × 10⁻¹² près et tous les premiers jours d’alarme sur 14 000 lignes HOLD et 14 336 lignes ALT. Les deux PCA ont la même empreinte que la référence locale. Les douze checkpoints G1 coïncident et les empreintes des cartes G1 reflètent un ordre différent d’opérations flottantes. Les deux campagnes serveur partagent exactement le même sceau des moniteurs ajustés sur TRAIN.

T2-N utilise 4 000 trajectoires CAL, 8 000 HOLD et 512 ALT par famille et panneau. Sur F1, C040 donne un délai moyen restreint de 239,30 jours et une détection avant ou au jour 250 de 13,51 %, contre 245,73 jours et 5,37 % pour PCA8. Sur la moyenne équipondérée des familles, le délai est de 133,97 jours pour C040 et de 127,77 jours pour PCA8. La KL retenue dans cette moyenne est de 0,09588 et 0,11420 nat par jour respectivement, pour 0,25 nat par jour dans l’espace brut.

Les fausses alarmes HOLD à l’horizon de 250 jours ont une moyenne de 5,26 % pour C040 et de 5,24 % pour PCA8. Quatre des six comparaisons appariées satisfont le critère d’équivalence à ±1 point de pourcentage. La comparabilité globale reste `NULL_COMPARABILITY_NOT_ESTABLISHED`. Les contrastes de délai restent descriptifs et conditionnels à ces deux panneaux et poids. La borne prédictive par rang porte sur la probabilité marginale de fausse alarme à l’horizon 250, conditionnellement à l’ajustement TRAIN et en intégrant le tirage de CAL.

[Reproduction T2-R](T2-R/report.md) · [Extension T2-N](T2-N/report.md) · [Taux par cellule](T2-N/hold_summary.csv) · [Équivalence appariée](T2-N/fpr_comparisons.csv)

[Dossier d’audit](audit_report.md) · [Présentation en trois diapositives](presentation_update.md)
