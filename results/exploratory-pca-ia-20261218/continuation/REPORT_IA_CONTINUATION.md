# Continuation autonome IA — datation et moniteurs PCA

**Statut PARTIAL.** D est évalué sur quatre jeux. F a mesuré la datation sur deux générateurs, recalibré le risque du bootstrap vectoriel et testé le passage à 97 actifs. Le contrôle N a documenté l’absence du runtime R nécessaire aux comparaisons de référence. Sur SKAB, un contrôle indépendant sur un autre enregistrement normal reste indisponible.

Le parent, clôturé à 01 h 19 UTC, fournit les premiers catalogues natifs, les comparaisons de moniteurs et le pilote SKAB. Les données, résultats et reçus du parent ont servi d’entrées en lecture seule. La continuation utilise de nouveaux réplicats dans F. Les comparaisons de résolution et de taille de panel réutilisent volontairement les mêmes tirages pour l’appariement.

## D — transitions annotées et exposition

| Jeu et horizon | Dénominateur commun | INFO | PREFIX | FULL | FIXED | MEWMA |
|---|---|---:|---:|---:|---:|---:|
| HAS, 10 s | 64 premières transitions isolées, 6 sujets EVAL | 7/64 | 7/64 | 7/64 | 12/64 | 8/64 |
| INSECTS abrupt équilibré, 250 observations | 5 transitions de température dans un flux | 4/5 | 4/5 | 4/5 | 1/5 | 0/5 |
| SKAB, 120 observations | 33 essais à horizon complet | 6/33 | 6/33 | 6/33 | 5/33 | 6/33 |
| SKAB, 250 observations | 32 essais à horizon complet | 6/32 | 6/32 | 6/32 | 5/32 | 6/32 |
| Occupancy, 30 min | 12 arrivées admissibles sur 24 | 7/12 | 6/12 | 6/12 | 2/12 | 7/12 |

- **HAS.** Trois axes d’accélération communs aux 250 essais. Le gyroscope est incomplet dans 144 essais. Les 15 personnes sont distinguées par la paire groupe-sujet. Les préfixes stables d’après l’annotation fournissent 94 essais CAL et 36 essais HOLD chez trois autres sujets. FIXED alerte sur 1/36 essais HOLD. Les autres méthodes alertent sur 0/36. INFO compte une alerte avant transition et FIXED deux sur les 64 essais admissibles. La petite taille du groupe HOLD limite l’estimation du risque. [Source HAS](https://github.com/patrickzib/human_activity_segmentation_challenge)
- **INSECTS.** Les cinq positions sont celles du protocole de température appliqué à des mesures réordonnées. INFO alerte sur 4/20 blocs HOLD issus du régime initial et produit 146 alertes sans transition associée dans la partie évaluée. Les 52 848 observations constituent un seul flux, et les classes d’insectes restent séparées des références temporelles. [Souza et al., tableau 2](https://arxiv.org/html/2005.00113)
- **SKAB.** CAL et HOLD sont des blocs chronologiques disjoints de la même série normale et ont une exposition de longueur H. À H=120, INFO, PREFIX, FULL et MEWMA alertent sur 25/25 blocs HOLD, FIXED sur 15/25. À H=250, ces comptes sont 12/12 et 8/12. Un essai manque de support à H=250. Pour cet essai, la censure est effective pour les cinq méthodes. L’exposition aux préalarmes des essais de défaut reste variable et distincte de l’exposition CAL. Le risque constaté varie fortement dans l’enregistrement normal. Aucun second enregistrement normal compatible n’a été établi. [Source SKAB](https://github.com/waico/SKAB)
- **Occupancy.** Sur 52 fenêtres annotées inoccupées d’un enregistrement distinct et antérieur au FIT, INFO, PREFIX, FULL et MEWMA sont à 2/52 alertes. FIXED est à 1/52. Dans l’enregistrement d’évaluation postérieur, INFO produit 177 alertes, dont 170 sans correspondance avec une arrivée admissible. Les fenêtres annotées inoccupées sont un proxy du nul. [Source UCI](https://doi.org/10.24432/C5X01N)

Les pertes plafonnées, délais et dénominateurs sont dans `D/outputs/{has,insects,skab,additional}/SUMMARY.csv` et dans `D/RESULTS.md`.

## F — datation, risque indépendant et changement de panel

Les dateurs ont été évalués sur des trajectoires simulées de 2 495 observations. Le pilote dispose de 199 CAL, 100 HOLD et 48 bases indépendantes par alternative, soit 96 trajectoires avec signes appariés. J exprime l’intensité projetée en coordonnées blanchies FIT comme proxy gaussien d’information.

| Résultat | Configuration | Mesure |
|---|---|---|
| Localisation faible à ±10 | J=0,002 et 0,008 dans les cellules étudiées | 0/96 dans chaque cellule |
| Double CUSUM inspiré, J=0,125 à ±10 | Seuil fixe, bootstrap TAIL et Student DIFFUSE | 49/96 et 64/96 |
| Même dateur, sensibilité du risque | Recalibration par trajectoire, 39 / 199 / 399 surrogats, mêmes chemins F2 | 17 / 21 / 22 trajets sur 100 avec date sous le nul |
| Même sensibilité à J=0,125 | 96 trajectoires F2 par réglage apparié | 50 / 51 / 51 appariements, 129 / 137 / 143 dates parasites |
| Risque séquentiel F2, 20 actifs | 1 600 CAL, 2 400 HOLD, époque entière | INFO 5,08 %, PREFIX 4,71 %, FULL 4,50 %, FIXED 4,54 % |
| Risque séquentiel F2, 97 actifs projetés | Même géométrie CAL/HOLD, 20 axes FIT | INFO 4,63 %, PREFIX 5,33 %, FULL 5,25 %, FIXED 4,75 % |
| Transfert INFO, TAIL J=0,125, H=125 | 480 bases appariées, 960 trajectoires signées, 20 puis 97 actifs | Rappel 19,17 % puis 8,33 %. Écart −10,83 points, intervalle apparié approximatif à 95 % [−13,63 ; −8,03] |
| Transfert INFO, TAIL J=0,002, H=125 | Même plan | Rappel 1,77 % puis 1,46 %. Perte plafonnée moyenne 123,99 puis 124,03 séances |

Les risques nominaux et mesurés sont distincts. Sur 20 actifs, l’écart de risque INFO–FULL vaut +0,58 point, avec une erreur-type appariée de 0,38 point. Dans la nuisance de volatilité seule, INFO franchit après le changement sur 3,96 % des trajectoires contre 5,83 % pour FULL. Dans le passage à 97 actifs, les indices de bootstrap sont partagés mais les sous-espaces FIT et les directions physiques des ruptures diffèrent. Sous risque comparable, une extension à d’autres régimes et sources de données reste nécessaire avant tout jugement général sur le transfert.

Sources dans `F/outputs/{dater-cont,dater-B199,dater-B399}/POWER_DATER.csv`, les agrégats `risk-cont`, `large-cont` et `F/outputs/large-cont/PANEL_COMPARISON.csv`.

## N — méthodes publiées

| Méthode | Résultat du contrôle | Décision |
|---|---|---|
| Double CUSUM, `hdbinseg` | Rscript absent des installations locales vérifiées | Comparaison bloquée |
| Two-Way MOSUM, `L2hdchange` | Même blocage | Comparaison bloquée |
| Catalogues natifs du parent | Disponibles en lecture seule | Aucun nouveau passage natif. L’absence de comparaison de référence demeure |

Les catalogues natifs restent des références candidates et les rapprochements du parent sont dépendants. Les anomalies et activités annotées de D et les ruptures injectées de F ont une provenance différente. Source du contrôle : `N/outputs/reference/R_STATUS.json`.

## Clôture et transfert

Les travaux numériques ont mobilisé 28 s pour le pilote de datation F, 114 s pour la sensibilité et le nouveau contrôle du risque F, et 34 s pour le panel à 97 actifs. Les services D ont exécuté l’acquisition et les pilotes en quelques secondes chacun. Aucun nouvel appel Claude ni dépense externe. Les deux sorties partielles de D ont été conservées. Le registre final associe chaque objectif à une preuve et à un statut.

Le passage à JEPA peut commencer dans un mandat distinct sur trajectoires simulées avec HOLD indépendant, effet faible, témoin fort et nuisance de volatilité. La datation native et le contrôle SKAB ne fournissent pas, dans ce mandat, un critère d’avantage à risque égal. Un nouveau stress natif serait conditionnel au même arrière-plan et ne lèverait ni le blocage des méthodes publiées ni le défaut de contrôle de risque. Aucun entraînement lourd n’a été lancé. Les interfaces sont détaillées dans `TRANSFER_JEPA.md`.
