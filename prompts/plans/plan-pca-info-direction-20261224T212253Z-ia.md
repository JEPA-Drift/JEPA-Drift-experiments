# Campagne IA — concentration d’information et direction adaptative

## Décision GO intégrée

Branche `explore/pca-info-direction-20261224T212253Z-ia`, base `3a568cef014506f3442946332246044df16fa27e`. Mode `EXPLORATORY_NOT_CONFIRMATORY`. Fin des admissions à 04:59 UTC et arrêt à 05:14 UTC le 25 décembre. Publication des lots exploitables sur cette branche et clôture dès épuisement de la file. Claude Code Opus écrit le code et les tests à partir de snapshots de code en lecture seule. Codex intègre, vérifie, exécute et publie.

## M1 — apprendre la direction

Commencer par le noyau causal et ses tests, puis un pilote gaussien iid à géométrie connue. L’incrément prévisible est `hatθ'Y − ||hatθ||²/2`. Mesurer le coût d’apprentissage `||hatθ−θ||²/2` sur les alternatives, séparément des mesures en ligne. Tester les fenêtres 16, 32, 64 et 128 avec moyenne complète, James–Stein positive-part, seuil doux et masque INFO. Traiter les fenêtres comme banques conjointement calibrées ou les fixer sur DEV. Évaluer les références historiques INFO, PREFIX, FULL, têtes et queues fixes, INFO_TOPD, et l’oracle séparé. Fixer les comparaisons avant HOLD et ALT.

Dimensions 20 et 97, KL par jour 0,05 et 0,2231435513, quatre familles et deux signes par base. Fenêtre de 375 jours, première accumulation jour 65, rupture jour 126, succès premier signal jours 126 à 250. Première passe à 128 CAL, 256 HOLD, 64 bases ALT et niveaux 0,025 et 0,05. Les références fixes appariées à une famille disposent d’un avantage de support. Le critère principal associe risque HOLD, rappel utile et perte plafonnée à 125 jours. Chaque seuil strict provient des maxima CAL indépendants. Les écarts de risque restent visibles.

## M2 et M3 — transfert

Figer une ou deux familles directionnelles sur DEV avant observation de HOLD et ALT. Comparer géométrie financière ajustée sur FIT, projection pleine et retrait du facteur. Pour le gaussien, normaliser les ruptures dans la covariance de génération et calculer la KL retenue par sous-espace fixe. Pour GARCH-t7 et bootstrap de vecteurs complets, utiliser la KL gaussienne comme référence de génération. Mesurer l’effet d’un saut d’échelle avec calibration CLEAN et composite et garder le centrage de FIT. Vérifier l’accès borné pré-2020 du donneur avant toute lecture. Si aucune voie autorisée ne matérialise cette partition seule, employer un spectre synthétique de taille 97. Les alternatives bootstrap sont indépendantes conditionnellement au donneur FIT.

## M4 — synthèse

Consolider la conservation d’information, le coût de dimension, le support inconnu, les nuisances et l’exposition native. Utiliser les rapports et agrégats déjà publiés pour les comparaisons historiques. Réserver les figures aux contrastes renseignés par les nouveaux résultats. Enregistrer les décisions et limites dans `REPORT.md`, `NEXT.csv` et le wrapup.
