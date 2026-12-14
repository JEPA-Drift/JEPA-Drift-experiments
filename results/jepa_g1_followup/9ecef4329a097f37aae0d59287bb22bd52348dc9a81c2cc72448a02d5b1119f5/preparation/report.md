# Complément G1. Dossier de préparation

`EXPLORATORY_NOT_CONFIRMATORY` · Calculs du complément en attente de permission C.

Le commit parent est `44df70dbc4cccdc50e667a5ed57aff961a3fcf23`. Le design parent et son manifeste ont été vérifiés. Les nombres ci-dessous proviennent du parent scellé.

| Mesure du parent | Coefficient 0,04 | Coefficient 0,40 |
|---|---:|---:|
| Vues TEST conformes, sur 54 | 0 | 54 |
| Fits franchissant la porte prédictive, sur 6 | 6 | 6 |
| Rétention moyenne de KL, à poids égaux | 35,75 % | 38,46 % |

La rétention moyenne de la PCA8, analyse en composantes principales à huit axes, vaut 45,85 %. La famille de queue passe de 3,78 % à 2,48 %. La KL désigne la divergence de Kullback–Leibler entre les distributions avec et sans rupture. Ces mesures concernent deux panneaux gaussiens.

A prévoit le recalcul sur les poids figés. B fixe la matrice croisée de 60 cellules sur des panneaux distincts PROBE_FIT et TEST_R. Le lecteur empirique ajuste ses coefficients sans la covariance vraie. C fixe six fits de 200 epochs à 0,12, après l’export autonome de A+B.

À la préparation, aucun test numérique, aucun lecteur B et aucun fit à 0,12 n’a été exécuté. La permission C v4 rend la priorité à PCA. L’analyse post hoc du pack donne des valeurs oracle à reproduire sous admission. Elles sont absentes du tableau empirique.

[Descripteur](../protocol.json) · [Graines](../seed_registry.json) · [Liaison parent](../parent_bindings.json)
