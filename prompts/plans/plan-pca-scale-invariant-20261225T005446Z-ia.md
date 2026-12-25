# IA · Détection de déplacements de moyenne sous variation d’échelle

## Décision GO intégrée

Branche exploratoire `explore/pca-scale-invariant-20261225T005446Z-ia`, base `aa9530e5cabd28df08b9634c725d1570af21732c`. L’admission ferme à 08:30 UTC le 25 décembre 2026 et l’arrêt est fixé à 08:45 UTC. Claude Code `claude-opus-5-6` produit le code et les tests. Codex tient le plan, examine et intègre les diffs, exécute les vérifications, publie et réconcilie les reçus. En cas de quota, seul un réessai à l’heure annoncée par le service est autorisé avant la fermeture des admissions.

## S1 · Séparer information et calibration

Commencer avec K=20, puis K=97, pour le gaussien d’identité et factoriel. Comparer les alternatives CLEAN, RAW_FIXED et SNR_FIXED sur des tirages et signes appariés. Utiliser J∈{0,05, 0,2231435513142}, avec une échelle commune doublée au jour 126. Conserver les seuils CLEAN et composites à 0,025 et 0,05. Séparer FIT, DEV, CAL, HOLD et ALT. Fixer la première accumulation au jour 65, l’apparition au jour 126 et la fin de la fenêtre utile au jour 250. Compter la première alarme jusqu’au jour 375 et plafonner la perte à 125 jours. Distinguer le diagnostic LR qui connaît la direction et l’échelle de la borne de Neyman–Pearson qui connaît aussi le signe et la date.

## S2 · Evidence angulaire

Figer le blanchiment et comparer centre exact et centre FIT. Appliquer la transformation spatiale à l’estimation passée et à la projection courante. Comparer LR-JS brut, RMS retardée, JS spatial gaussien, moyenne spatiale sans retrait, facteur de symétrie et pari de signe. Tester les identités de chemin à centre exact et leurs limites sous erreur de centrage. Rapporter séparément Fisher locale, KL gaussienne projetée, incertitude sur le risque HOLD et délai observé. Utiliser DEV pour arrêter la liste des bras transférés au GARCH-t7 et au bootstrap de vecteurs entiers. Ajouter une perturbation diagonale physique si la liste transférée reste petite.

## S3 et S4 · Canaux conjoints et portée de l’article

Comparer PCA pleine, résiduelle, PC1 et leur banque conjointe avec attribution d’alarme. Les alternatives marché, résiduelle parcimonieuse, résiduelle diffuse et mixte partagent la même KL gaussienne totale à intensité fixée. Ajouter un seul témoin parcimonieux multirésolution si les résultats précédents justifient ce contraste. Documenter les résultats négatifs et séparer les résultats empiriques des garanties conditionnelles. Le pilote utilise uniquement des sources synthétiques.
