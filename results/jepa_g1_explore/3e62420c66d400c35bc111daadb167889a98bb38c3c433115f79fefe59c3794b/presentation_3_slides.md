# Complément exploratoire

EXPLORATORY_NOT_CONFIRMATORY

## 1. Où la géométrie se dégrade

**Les sept états historiques échouent dans les neuf vues. La vue complète a le RankMe médian le plus bas.**

![Spectres des neuf vues historiques](../../../figures/jepa_g1_explore/3e62420c66d400c35bc111daadb167889a98bb38c3c433115f79fefe59c3794b/historical_geometry_spectra.png)

Chaque vue doit satisfaire sd > plancher, rang R = 8, conditionnement R <= 10^4, participation/d >= 0.50 et RankMe/d >= 0.75. [Inventaire et empreintes des poids](historical_checkpoint_inventory.csv) · [Neuf vues](historical_geometry.csv)

---

## 2. Renforcer la décorrélation : quel compromis ?

**À 0,40, davantage de vues sont conformes dans les deux panneaux, avec un score prédictif TEST plus bas.**

| Panneau | Paires | Écart de vues /9 | Écart de score sur TEST |
|---:|---:|---:|---:|
| 0 | 3 | +9,0 | -0,040 |
| 1 | 3 | +9,0 | -0,147 |

0,04 et 0,40 · d = 8 · deux panneaux · trois graines par panneau · epoch 200. [Scores TEST par fit](test_metrics.csv)

---

## 3. Quelle information sur les ruptures reste dans le latent ?

**À 0,40, le latent conserve 38,5 % de la KL à poids égaux, face à 27,4 % pour INIT, 28,0 % pour RANDOM8 et 45,9 % pour PCA8.**

![Rétention de KL par famille et référence](../../../figures/jepa_g1_explore/3e62420c66d400c35bc111daadb167889a98bb38c3c433115f79fefe59c3794b/information_by_family.png)

Covariance vraie réservée à l’évaluation. La rétention mesure une part de la KL sur ce simulateur. La vitesse et la calibration restent à mesurer dans un protocole distinct.

Suite proposée. Tester sur de nouveaux panneaux indépendants si le compromis entre score prédictif, géométrie et KL se maintient. [Références et contrastes](paired_comparisons.csv)
