# Point hebdomadaire

## 1. Objectif

Rechercher des changements de moyenne sur des données réelles non modifiées. L’application au réel du dateur
multivarié était jusque-là suspendue faute de qualification concluante. Cette autorisation exploratoire est
distincte des campagnes avec injections. La qualification synthétique historique reste à 10 PASS et 2 INCONCLUSIVE sous autocorrélation AR(1), avec un plafond de qualification de 10 %.

## 2. Travail réalisé

L’exécution est terminée. Une base PCA ajustée une seule fois sur 750 séances avant l’évaluation fournit 20 axes résiduels pour 2 495 séances réelles. Le dateur utilise des fenêtres de 21, 42 et 63 séances et deux scores, dense et sparse. Les 399 copies à signes servent uniquement à fixer les seuils du dateur. Aucune rupture n’a été injectée. Les sept moniteurs disponibles réutilisent leurs résultats et leurs seuils historiques.

## 3. Résultats

Sur 14 472 combinaisons date–fenêtre–score évaluables, aucun franchissement strict. Avec ce réglage,
aucune date candidate brute ni retenue, aucun événement admissible ni exclu, aucune époque concernée.
Les trois motifs d’exclusion ont chacun un effectif nul. La capacité d’association est de 0 et le plafond
de couverture est NA, faute d’événement. Les diagnostics de franchissement après la première alarme sont
sans objet faute de fenêtre admissible.

| Axes | Politique | Alarmes non associées | Par 250 séances | Associations | Délai moyen | Perte H60 | Couverture |
|---|---|---:|---:|---:|---:|---:|---:|
| PC1_20 | INFO | 2 | 0,200 | 0 | NA | NA | NA |
| PC1_20 | PREFIX | 2 | 0,200 | 0 | NA | NA | NA |
| PC1_20 | FULL20 | 1 | 0,100 | 0 | NA | NA | NA |
| PC2_21 | INFO | 2 | 0,200 | 0 | NA | NA | NA |
| PC2_21 | PREFIX | 2 | 0,200 | 0 | NA | NA | NA |
| PC2_21 | FULL20 | 1 | 0,100 | 0 | NA | NA | NA |
| PC1 | FIXED | 2 | 0,200 | 0 | NA | NA | NA |
| SPY | Indisponible | NA | NA | NA | NA | NA | NA |

À titre de comparaison de structure, le catalogue rétrospectif PS_EW contenait 4 événements bruts,
dont 2 hors exposition et 2 admissibles dans une seule époque. Une époque ne fournit qu’une première
alarme, d’où une capacité de 1 et un plafond de couverture de 50 %. Les deux catalogues ont des règles
de datation différentes.

## 4. Conclusion

L’expérience exploratoire native a été exécutée. Elle permet de décrire les alarmes enregistrées et la structure des catalogues. Avec zéro événement admissible, une comparaison des délais et des pertes est impossible. Le catalogue est construit rétrospectivement sur le même panel de survivants que les données évaluées. La calibration du dateur sous autocorrélation reste inconclusive. Aucune conclusion sur le taux de fausses alertes natif, un gain causal, une dérive supervisée ou la performance future.

Conserver la PCA comme référence. Une étude indépendante par projection ou regroupement demanderait un mandat
distinct et des hypothèses et statistiques dédiées. Les tableaux et le registre de provenance accompagnent le texte.
