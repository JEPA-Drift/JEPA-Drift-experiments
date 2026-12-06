# Réception scientifique pré-2020 du stream 32-native · 6 décembre 2026

## Décision proposée

Recevoir la réalisation VI2 comme livraison observationnelle pré-2020 à résultat négatif. Le catalogue primaire T15 est disponible et valide pour la sélection descriptive sous ses paramètres scellés. Il contient zéro rupture et laisse la comparaison de sensibilité labellisée sans dénominateur. Le pont A donne un contraste de seuils sur des trajectoires identiques. La référence primaire B donne zéro alarme pour les trois politiques, sur une époque H250 et un reliquat de 188 séances.

| Champ publié | Valeur |
|---|---|
| Combinaison primaire | `QP_B_T15 × NATIVE_FROZEN_REFERENCE` |
| `execution_status` | `COMPLETE` |
| `reference_status` | `AVAILABLE_ZERO` |
| `benchmark_status` | `REFERENCE_ZERO_BREAKS` |
| T10 / L1 / pont | `AVAILABLE_ZERO` / `AVAILABLE_NONEMPTY` (2, `DATE_ONLY`) / `AVAILABLE` |
| Domaine / mécanique / inférence | `ATTESTED_MC_CRITICALS` / `QUALIFIED` / `DESCRIPTIVE_ONLY` |
| Hypothèses natives / écran | `NOT_ESTABLISHED` / `NOT_RUN_R3_OFF` |
| Opportunités primaires / Q7 | `point_metrics_available=false`, `loss60_available=false` / `OFF` |
| Portée | `DESCRIPTIVE_NO_FPR_CLAIM` · `POST2020_BLOCKED` |

La réception concerne les artefacts et la conclusion portée par cette combinaison primaire. Le GO impose T15 avec `delivery_without_T15=NON`. Une panne numérique admissible de T10 aurait donné `SENSITIVITY_UNAVAILABLE` sous R2.1. Les deux datations sont disponibles. Le domaine natif laisse ouvertes la taille et la puissance du dateur ainsi que la capacité des trois politiques à détecter une rupture réelle. [Pièces acceptées par le GO](DRAFT-NATIVE_PRE2020_GO-stream-32-native-VI2.md#L29) · [Statut global](../logs/stream-32-native/pre2020-vi2/publication/benchmark_completeness.json) · [Provenance](../logs/stream-32-native/pre2020-vi2/publication/reference_backend_provenance.json)

## Calendrier, population et exposition

Univers D3 de 239 constituants S&P 500 actuels sélectionnés pour leur historique disponible, avec biais de survivance. Les deux repères gardent PC2 à PC21, sur des axes estimés séparément. A reprend le FIT historique D6 et un centre de surveillance nul. B utilise le FIT natif et son centre estimé puis figé. La datation est rétrospective sur les vingt axes complets B et concerne les changements de moyenne entre régimes adjacents. La surveillance séquentielle reste ancrée sur FIT. Les dates L1 viennent d'un témoin financier historique SPY connu rétrospectivement, avec exposition jusqu'en 2025 déclarée dans la SPEC.

| Rôle | Indices absolus, fin exclusive | Séances | Dates incluses |
|---|---|---:|---|
| FIT A | [1821,2571) | 750 | 2007-04-03 au 2010-03-24 |
| FIT B | [3275,4025) | 750 | 2013-01-10 au 2015-12-31 |
| CAL historique A | [3366,3766) | 400 | 2013-05-22 au 2014-12-19 |
| HOLD historique A | [4090,4490) | 400 | 2016-04-07 au 2017-11-03 |
| ALT historique A | [4555,4955) | 400 | 2018-02-09 au 2019-09-12 |
| A long et cadre rétrospectif des catalogues | [4090,5031) | 941 | 2016-04-07 au 2019-12-31 |
| CAL B | [4090,4528) | 438 | 2016-04-07 au 2017-12-29 |
| Embargo B 2018 inclus dans A et le cadre de datation | [4528,4593) | 65 | 2018-01-02 au 2018-04-05 |
| EVAL B | [4593,5031) | 438 | 2018-04-06 au 2019-12-31 |

Les 438 séances EVAL B et les 438 séances CAL B appartiennent aussi à A long, tout comme l'embargo de 2018. L'embargo de 2016 compte 65 séances avant CAL B. CAL et EVAL B sont disjoints, tandis que le cadre de datation contient les deux. Chaque politique dispose au maximum de deux premières alarmes opérationnelles dans B et de quatre dans A, reliquats compris. Les fenêtres à froid chevauchantes ne modifient pas ces plafonds. [Calendrier](../logs/stream-32-native/pre2020-vi2/publication/calendar.csv) · [SPEC](SPEC-stream-32-native.md)

## Qu–Perron sous HAC et valeurs critiques 1A

Backend privé `QP_SYSBREAK_COMPAT_BLOCKWISE_MC_CRITICALS` P1+P2, version `1.1.0.9003`, dérivé de `sysbreak` `1.1.0` sous GPL. P1 remplace l'action de la matrice dense par blocs dans la mécanique de calcul. Parité A2 sur trois fixtures, écart absolu maximal de 1,201 × 10⁻⁹ aux tolérances consignées, avec contrôles séparés du chemin de sélection et des poids WDmax. P2 active exclusivement la deuxième colonne R, au niveau nominal .05, sur la grille gaussienne discrète conservatrice T941, q=20, m=5. Les 48 bornes supérieures simultanées Clopper–Pearson de la validation R22 respectent .05 sur le substitut gaussien. La configuration de datation réelle utilise HAC, sans préblanchiment. R3 est OFF et les hypothèses natives restent non établies. La portée de l'écart rapporté est arithmétique, entre la statistique HAC observée et le seuil 1A scellé. [Décision backend](DECISION-stream-32-native-backend-p1p2-20261205.md) · [Dossier 1A](BACKEND_SEAL-stream-32-native-r22-1a.md) · [Qualification A2](RECEIPT-stream-32-native-A2-FINAL.md)

Valeurs exactes des exports. L'écart correspond à critique moins observé, arrondi à six décimales.

| Test | T15 observé / critique | Écart T15 | T10 observé / critique | Écart T10 |
|---|---|---:|---|---:|
| SupF 1 | 14.947980923202405 / 43.170686071187674 | 28.222705 | 14.947980923202405 / 44.059605854762054 | 29.111625 |
| SupF 2 | 24.871553449957116 / 77.488237949639256 | 52.616684 | 25.04987592792753 / 80.086041453996543 | 55.036166 |
| SupF 3 | 55.028331760724242 / 107.87688377629793 | 52.848552 | 55.028331760724242 / 112.99689578590021 | 57.968564 |
| SupF 4 | 86.223491957842498 / 133.69083800704533 | 47.467346 | 66.240549314240781 / 143.79447516780937 | 77.553926 |
| SupF 5 | 110.41371737612997 / 151.64597794150544 | 41.232261 | 114.17179704704327 / 171.82102478928749 | 57.649228 |
| WDmax | 31.432656477288084 / 45.66552854784662 | 14.232872 | 29.276768566545297 / 46.256656378596752 | 16.979888 |
| SEQ 1 | 26.621985354472816 / 77.488237949639256 | 50.866253 | 28.447124595450493 / 80.086041453996543 | 51.638917 |
| SEQ 2 | 26.621985354472816 / 107.87688377629793 | 81.254898 | 29.066487053177656 / 112.99689578590021 | 83.930409 |
| SEQ 3 | 0 / 107.87688377629793 | — | 21.203674126520998 / 112.99689578590021 | 91.793222 |
| SEQ 4 | 0 / 107.87688377629793 | — | 34.631739023399668 / 112.99689578590021 | 78.365157 |

SupF 5 est le SupF relativement le plus proche du seuil dans les deux résolutions, à 72,810 % du critique T15 et 66,448 % en T10. WDmax atteint 68,832 % et 63,292 % du critique, laissant 31,168 % et 36,708 % de marge. Les dix lignes par trim portent `NOT_REJECTED`. Toutes les étapes SEQ ont `reached=False` après la porte globale. Les zéros SEQ 3 et 4 de T15 portent `NO_ADMISSIBLE_INSERTION`. L'enveloppe conservatrice partage un seuil SEQ pour les étapes 2 à 4 et peut réduire la sensibilité. Aucun contrefactuel sans HAC ni p-value n'est estimé dans cette réception. Les supports d'onset inclusifs sont [4231,4890] pour T15 (h=141) et [4184,4937] pour T10 (h=94). La stabilité de résolution est `AVAILABLE` avec zéro paire et zéro événement de part et d'autre. [Tests exacts](../logs/stream-32-native/pre2020-vi2/publication/reference_tests.csv) · [Catalogues](../logs/stream-32-native/pre2020-vi2/publication/reference_catalog_status.csv)

Le témoin `SPY_LEGACY_TURNING_POINTS` annotait deux retournements SPY. La transition `bull → bear` va de la frontière 2018-09-20 à l'onset **2018-09-21**, indice absolu 4710. La transition `bear → bull` va de la frontière 2018-12-24 à l'onset **2018-12-26**, indice 4775. Les indices relatifs publiés sont 620 et 685. `lt_spy`, `strict_ps` et `symmetric` concordent sur les deux dates. Les deux IC de date sont NA. Les 65 séances entre onsets sont inférieures à la longueur minimale d'un régime pour T15 (141) et T10 (94). Cette contrainte empêche de représenter les deux frontières L1 ensemble aux mêmes dates, indépendamment du non-franchissement observé de WDmax. Les deux dates L1 sont dans A long et EVAL B. [Dates scellées](../logs/stream-32-native/pre2020-vi2/publication/reference_changepoints.csv) · [Extrait L1](../logs/stream-32-native/a0/spy-turns.csv)

## Seuils et résultats des trois politiques

A0 désigne `BRIDGE_D6_THRESH`, A1 `BRIDGE_NATIVE_THRESH` et B `NATIVE_FROZEN_REFERENCE`. INFO et PREFIX désignent les deux politiques `ONLINE_*_MIX_W128`. Les maxima opérationnels comprennent les scores shadow. Les alarmes ci-dessous sont les premiers franchissements par époque.

| Lecture | Politique | Maximum par époques | Jour du maximum | Seuil exact | Alarmes et dates |
|---|---|---:|---|---:|---|
| A0 | INFO | 0.015052586765656618 | 2018-10-29 | 0.04003444717605701 | 0 |
| A1 | INFO | 0.015052586765656618 | 2018-10-29 | 0.12249717701382341 | 0 |
| A0 | PREFIX | 0.11132699518833039 | 2016-11-11 | 0.028923155361228643 | 1 · 2016-11-09 |
| A1 | PREFIX | 0.11132699518833039 | 2016-11-11 | 0.026921215252678973 | 1 · 2016-11-09 |
| A0 et A1 | FULL_K | 0.11217818635885153 | 2016-11-10 | 0.033722008146644937 | 2 chacune · 2016-06-27, 2018-10-26 |
| B | INFO | 0.65365195807333354 | 2018-09-12 | 2.471489821050711 | 0 |
| B | PREFIX | 1.3738564683644656 | 2018-12-20 | 3.5066431769134425 | 0 |
| B | FULL_K | 1.6041686399386008 | 2018-09-12 | 4.3863113621685779 | 0 |

Les rangs sont A1 n=151, r=6 et B n=189, r=8, sur maxima de CAL à froid. Le seuil est le float64 suivant la borne b, le franchissement utilise `score >= seuil`. Les dépassements en CAL sont des comptes en échantillon.

| Lecture | Politique | Borne b exacte | Dépassements | Égalités à b | Maxima distincts |
|---|---|---:|---:|---:|---:|
| A1 | INFO | 0.1224971770138234 | 6/151 | 1 | 44 |
| A1 | PREFIX | 0.02692121525267897 | 6/151 | 14 | 14 |
| A1 | FULL_K | 0.03372200814664493 | 0/151 | 21 | 21 |
| B | INFO | 2.4714898210507106 | 8/189 | 1 | 181 |
| B | PREFIX | 3.5066431769134421 | 8/189 | 1 | 171 |
| B | FULL_K | 4.386311362168577 | 7/189 | 15 | 79 |

[Seuils et rangs](../logs/stream-32-native/pre2020-vi2/publication/reference_thresholds.csv) · [Preuve du seuil D6 et maxima CAL](../logs/stream-32-native/pre2020-vi2/publication/monitor.json)

### Époques

Chaque cellule numérique indique le maximum de l'époque. Un jour de premier hit est compté depuis le départ, avec le premier jour égal à 1. Les maxima de A0 et A1 sont identiques.

| Lecture | Époque [a,b), dates incluses | INFO | PREFIX | FULL_K | Premier hit |
|---|---|---:|---:|---:|---|
| A0/A1 | [4090,4340), 2016-04-07 au 2017-04-03 | 0.012635145289858384 | 0.11132699518833039 | 0.11217818635885153 | PREFIX J152, FULL_K J57 |
| A0/A1 | [4340,4590), 2017-04-04 au 2018-04-02 | 0.0090392241303312824 | −0.00055055978142928841 | 0.012850989014286027 | Aucun |
| A0/A1 | [4590,4840), 2018-04-03 au 2019-03-29 | 0.015052586765656618 | 0.015052586765656618 | 0.1099252250068378 | FULL_K J146 |
| A0/A1 | [4840,5031), 2019-04-01 au 2019-12-31 | 0.00067811406257007982 | 0.00067811406257007722 | −0.0070799485962821235 | Aucun, 191 séances |
| B | [4593,4843), 2018-04-06 au 2019-04-03 | 0.65365195807333354 | 1.3738564683644656 | 1.6041686399386008 | Aucun |
| B | [4843,5031), 2019-04-04 au 2019-12-31 | 0.1162886272125393 | 0.69656054768332742 | 0.51763973900940785 | Aucun, 188 séances |

Époques H250 avec hit dans l'ordre INFO/PREFIX/FULL_K, A0 et A1 chacune 0/3, 1/3 et 2/3, B 0/1 pour chaque politique. Le reliquat de chaque volet est exclu de ces dénominateurs. Jours avec score au seuil ou au-dessus, A0 et A1 chacune 0/941, 5/941, 6/941 en incluant la trajectoire shadow. B donne 0/438 pour chaque politique. [Époques](../logs/stream-32-native/pre2020-vi2/publication/epoch_results.csv) · [Séries journalières](../logs/stream-32-native/pre2020-vi2/publication/daily_monitor.csv)

### Fenêtres H250 à froid

Les lignes donnent les départs par politique, le nombre de fenêtres avec premier hit et le maximum parmi les fenêtres. La publication contient 6 531 lignes de fenêtre, dont 2 982 par lecture A et 567 pour B. Elle atteste 1 221 fenêtres distinctes en incluant CAL et 2 649 chemins d'évaluation distincts par `score_id`. Les maxima CAL alimentent les rangs et figurent dans `monitor.json`. Les 151 fenêtres de HOLD et les 151 d'ALT par politique sont réutilisées à l'intérieur des 692 départs A long. Les pourcentages de fenêtres ne sont pas des taux sur répétitions indépendantes.

| Rôle | Départs | INFO, hits A0 → A1 / maximum | PREFIX, hits A0 → A1 / maximum | FULL_K, hits A0 → A1 / maximum |
|---|---:|---|---|---|
| A long | 692 | 17 → 0 / 0.05381721913634023 | 137 → 138 / 0.11132699518833042 | 414 → 414 / 0.11217818635885156 |
| HOLD historique | 151 | 7 → 0 / 0.05323203531385251 | 112 → 112 / 0.11132699518833042 | 151 → 151 / 0.11217818635885156 |
| ALT historique | 151 | 0 → 0 / 0.017156645378474021 | 0 → 0 / 0.020037276494146147 | 151 → 151 / 0.10992522500683785 |
| EVAL B | 189 | 0 / 1.5215853806944613 | 0 / 2.2187284515936656 | 0 / 1.6041686399386008 |

Jointure A0/A1 contrôlée sur 12 lignes d'époque, 2 982 lignes de fenêtre et 2 823 lignes journalières par lecture. `score_id` et maxima ou scores concordent sur toutes ces clés. Les 26 discordances de date de premier hit des fenêtres se décomposent en 17 suppressions INFO dans A long, 7 dans HOLD (mêmes départs comptés sous un autre rôle), une nouvelle fenêtre PREFIX avec hit et une date PREFIX déplacée dans A long. FULL_K conserve le même seuil float64. Les alarmes opérationnelles A0/A1 restent identiques. Les valeurs de score A et B sont propres à leurs repères et calibrations. [Fenêtres](../logs/stream-32-native/pre2020-vi2/publication/window_metrics.csv) · [Provenance du pont](../logs/stream-32-native/pre2020-vi2/publication/monitor.json)

### Sélection des axes

| Lecture | Politique | Dimension quotidienne moyenne | Axes utilisés au moins une fois | Commutations d'appartenance par axe, somme |
|---|---|---:|---:|---:|
| A0/A1, 941 jours | INFO | 1,1095 | 17 | 195 |
| A0/A1 | PREFIX | 5,1828 | 20 | 1 026 |
| A0/A1 | FULL_K | 20 | 20 | 0 |
| B, 438 jours | INFO | 4,2991 | 20 | 361 |
| B | PREFIX | 15,0365 | 20 | 506 |
| B | FULL_K | 20 | 20 | 0 |

INFO utilise une seule dimension sur 848/941 journées du pont, avec PC2 sur 656/941, PC18 sur 110 et PC7 sur 73. Dans B, les axes INFO les plus retenus sont PC16 (191/438), PC10 (190/438), PC5 (162/438), PC9 (158/438) et PC8 (156/438). PREFIX conserve PC2 tout au long de A et B, PC3 et PC4 sur 285/941 jours de A et 418/438 jours de B. Il atteint la dimension 20 sur 26/941 jours de A et 76/438 jours de B. FULL_K conserve PC2 à PC21 chaque jour. Les commutations comptent les entrées/sorties de chaque axe à l'intérieur des époques. Un jour peut contribuer plusieurs commutations. [Sélections](../logs/stream-32-native/pre2020-vi2/publication/selection_summary.csv)

Les figures locales ont été tracées uniquement depuis `daily_monitor.csv`, après vérification de son empreinte dans `STAGE.json`. Elles montrent les scores, les seuils et premiers hits, puis les dimensions actives. Les redémarrages sont les frontières d'époque préétablies. Les figures détaillées restent dans la zone privée, hors du dossier de publication scellé.

| Figure | SHA-256 |
|---|---|
| [Scores PNG](../logs/stream-32-native/pre2020-vi2-reception/score.png) | `9cd4e5265335af8c71e4568fec58f1110a72e4a703d36e2f54eaaccd50cf649f` |
| [Scores PDF](../logs/stream-32-native/pre2020-vi2-reception/score.pdf) | `fd7f459c6ed43745f1d9a3eac71430602c15455ba1a491901565bd79ffd15af7` |
| [Dimensions PNG](../logs/stream-32-native/pre2020-vi2-reception/dimension.png) | `4b95b4c667dedf82f5207567928d86005d35ce6e001f45debdef35040806e1d1` |
| [Dimensions PDF](../logs/stream-32-native/pre2020-vi2-reception/dimension.pdf) | `80bf513c8709d0c925785eb62db03e473739abc71bcefa9656d2f8637ffb1b49` |

## Associations R5 et fenêtres R6/Q5/Q6

- **Primaire T15 × B.** 0 événement, 0 dans le périmètre et 0 opportunité H60 par politique. Couverture, perte H60 et écarts de lags sont NA. T10 donne le même état de disponibilité et le même compte, avec un support plus large. Les trois alarmes opérationnelles de chaque lecture du pont figurent comme `UNMATCHED_ALARM` dans chacun des deux catalogues QP. B n'a aucune alarme à attribuer.
- **Témoin L1.** 2 événements dans le périmètre et 2 opportunités calendaires H60 pour chaque politique et lecture. Sur A0 et A1, FULL_K associe l'alarme du 2018-10-26 au premier onset avec un lag de 25 séances selon la convention `alarme − onset` et classe le second onset `PRETRIGGERED` dans la même époque. Perte H60 moyenne 42,5 et couverture 1/2. Les deux événements sont `NO_HIT_FULL_WINDOW` pour INFO/PREFIX du pont et pour les trois politiques de B, perte 60 et couverture 0/2 par politique. Les 18 lignes de contraste concernent L1. Aucun contraste de lag à double association n'est disponible. Les sorties FULL_K du 2016-06-27 et PREFIX du 2016-11-09 restent sans association L1 dans chaque lecture du pont.
- **Q5.** Sensibilité ±20 disponible pour T15 et T10 sur catalogue vide, sans événement à déplacer, voisin à réassocier ni cohorte H60 commune. Les tables `reference_date_sensitivity.csv` et `reference_match_stability.csv` gardent seulement leurs en-têtes. La variante CI est NA pour les deux trims en mode descriptif. L1 utilise la date ponctuelle. Les cas non triviaux de réassociation relèvent des fixtures A2.

[Lags](../logs/stream-32-native/pre2020-vi2/publication/reference_detection_lags.csv) · [Contrastes](../logs/stream-32-native/pre2020-vi2/publication/reference_contrasts.csv) · [Alarmes sans association](../logs/stream-32-native/pre2020-vi2/publication/reference_unmatched_alarms.csv)

Q6 applique un tampon de 20 séances autour de H250. Pour un catalogue QP vide, les cohortes ponctuelles et ±20 coïncident. Les cohortes CI restent NA. Les numérateurs ci-dessous sont dans l'ordre INFO/PREFIX/FULL_K.

| Catalogue / rôle | Total | Hors support | Date proche | Quiet | Alarmes parmi quiet |
|---|---:|---:|---:|---:|---|
| T15 A long | 692 | 321 | 0 | 371 | A0 4/10/141, A1 0/10/141 |
| T15 EVAL B | 189 | 160 | 0 | 29 | 0/0/0 |
| T10 A long | 692 | 227 | 0 | 465 | A0 5/27/235, A1 0/27/235 |
| T10 EVAL B | 189 | 113 | 0 | 76 | 0/0/0 |
| L1 A long, ponctuel | 692 | 40 | 321 | 331 | A0 5/98/146, A1 0/98/146 |
| L1 EVAL B, ponctuel | 189 | 20 | 169 | 0 | Fractions NA |

Les fractions quiet portent sur ces fenêtres historiques chevauchantes et sur le support d'un catalogue rétrospectif. La géométrie B limite la cohorte primaire à 29 départs, dont aucun avec alarme. Le besoin de comparaison labellisée demeure ouvert. [Fractions et dénominateurs](../logs/stream-32-native/pre2020-vi2/publication/reference_alarm_fractions.csv) · [Disponibilité par variante](../logs/stream-32-native/pre2020-vi2/publication/benchmark_completeness.json)

Le calcul indépendant sur les seuls CSV scellés concorde pour les 18 associations, 16 lignes d'alarmes sans association et 18 contrastes R5. Il concorde également pour les 14 157 fenêtres quiet ponctuelles, 9 438 sous rayon20 et 45 lignes de dénominateurs et fractions. Aucun tirage, accès aux rendements ou rescan de moniteur n'est impliqué par ces réductions de réception.

## Intégrité, chronologie et périmètre du contrôle

Le registre effectif est `journal.jsonl`, désigné par l'intent signé. `journal.json` est absent. Le contrôle documentaire retrouve 32 lignes canoniques, 16 couples ADMITTED/TERMINAL, 16 `PASS`, 16 identifiants d'unités distincts et aucune reprise. L'ordre, les parents de chaque étape, le checkpoint, le reste de séquence, le design, la réalisation, les budgets unitaires et le drainage ont été vérifiés. Les 16 empreintes STAGE correspondent au journal et les 16 `usage.json` concordent avec ses terminaux. L'inventaire de publication contient exactement les 41 fichiers annoncés, hors `STAGE.json` lui-même, pour 31 518 880 octets. Chaque taille et chaque SHA-256 a été recalculé. Les 26 entrées de FINAL sont reprises à l'identique, avec contrôle du nombre de lignes et du schéma des CSV. Le staging de production comprend 60 autres entrées inventoriées, dont les tailles et les SHA des JSON/CSV ont été contrôlés. Les blocs de valeurs et les matrices privées du staging sont restés fermés. [Registre](../logs/stream-32-native/pre2020-vi2/journal.jsonl) · [Manifeste](../logs/stream-32-native/pre2020-vi2/publication/STAGE.json) · [FINAL](../logs/stream-32-native/pre2020-vi2/publication/final_audit.json)

| Ordre | Étape | SHA-256 du scellé |
|---:|---|---|
| 1 | ADMISSION_ENV | `0b27f40869e287481fd9c14a4549b2a141dad2fb6c8c93fd4af8ca983b16df88` |
| 2 | SOURCE_VERIFY | `8ff3b47665cd395eb8b171144d2728caa372fdf73a7664825e677b99138981c3` |
| 3 | FIT_CAL_AND_PROJECTIONS | `5b0f6a0c5db73d1c6a7687dcf32503c9a8ed5a5ee8cbd293ae568c161cb8ef59` |
| 4 | QP_T15 | `1757c0477c3a595fb1f2d231f4e20f628968c78bdef0d5ee74bf682cd4b16a88` |
| 5 | QP_T10 | `1ecd1c9c1101964292fe26cc1df8e010fc49fb0b2ba593bc1bdad46b9a8727e4` |
| 6 | REFERENCE_ASSEMBLY_SEAL | `fe168501583aa0ed132301a660a4597e76e3a5956c3d2d6fcaf0dbebdbd545fe` |
| 7 | SOURCE_VERIFY_AUDIT | `22b14956544cbbd998fa3d2ec5d83f15f1c1058b3148585f92186e994c9d95a9` |
| 8 | FIT_CAL_AUDIT | `5720473ddf78db5a644e81c42d28b56699cd8584e5f0b6394802df52df5f29ac` |
| 9 | QP_T15_AUDIT | `1e95b2535414cba7fefe7ae31106341be2398be5df93e250c0c374f74fe4aa9d` |
| 10 | QP_T10_AUDIT | `aacbf4b6d417b51ed40e054a17998de165799f909929a69e34784bc44aca6ef3` |
| 11 | PRE_EVAL | `57a547bfdb6a2ac2129528a8675f89f020c056c4f3f6fef79520a6e7dd04457c` |
| 12 | BRIDGE_PRIMARY_REPLAY_L0_SEAL | `f6397f044b6c041347e5e06367d64c5a8f18dda8753beeced6483886a257bbd5` |
| 13 | ASSOCIATIONS_Q5_Q6 | `b256cc81a188a826fd1140127ffb6f83c7cef73bfb3cd3822434cfa1e93cedce` |
| 14 | FINAL_AUDIT_OUTSIDE_DATING | `3bf755aff910f4d313de8f167cf683aa5b5bf52dccbf8d86c15612e7f708c198` |
| 15 | ATOMIC_PUBLICATION | `a3e212e3dada2c78528054520ccb61d6674f5611a1aa1e5942428942f5142afd` |
| 16 | DRAIN_AND_TERMINAL | `3083d9059404935cd26202243651517af1b08c77a9c7b4ddce0b5e22db18307c` |

- **SOURCE_VERIFY et POST2020_BLOCKED.** Les deux attestations concordent pour les dix rôles, noms/ordre des actifs, en-tête, calendrier, splits et spans physiques [1821,2571), [3275,4025), [4090,5031). Chacun des deux passages atteste 717 appels positionnés et 4 667 192 octets de valeurs. Le descripteur lie les limites `index < 5031` et `date < 2020-01-01`. Le maximum exporté est 5030, le 2019-12-31. La preuve porte sur les attestations et les exports scellés. La réception n'a ouvert ni le NPY de D3 ni les fichiers EUROFIDAI.
- **PRE_EVAL.** Les étapes séparées auditeur reproduisent la source, le FIT/CAL, la projection et les deux datations avant le replay. Les deux couples QP producteur/auditeur sont identiques octet pour octet sur les résultats bruts de datation et liés au même hash de projection dans les reçus wire. PRE_EVAL lie REFERENCE_SEAL et l'autorité. Le scellé L0 est postérieur à PRE_EVAL et antérieur à Q5/Q6. Le code de montage du producteur L0 exclut le catalogue et le témoin L1 de ses entrées.
- **C2.1.** Le pont scellé `AVAILABLE` lie le manifeste D6 et les deux ancrages historiques FIT, avec orientation et valeurs propres contrôlées dans le FIT attesté. Les jointures A0/A1 et les trois seuils hérités réussissent le contrôle des exports. Le contraste de seuil exclut les différences de FIT entre A et B.
- **FINAL_AUDIT.** Le code auditeur reconstruit indépendamment le replay, compare scores, masques et longueurs, puis recalcule les réductions et vérifie les 26 exports FAIR avant publication. FINAL et Q5/Q6 partagent le réducteur d'export. Le réappariement et les cohortes ont donc également été contrôlés en réception par les règles R5/R6 appliquées séparément aux CSV. Les 13 usages précédant l'admission de FINAL figurent dans son reçu et concordent avec le journal.
- **Ressources.** Somme des usages journalisés 11 084,928472 s CPU et 11 143,657293 s mur, sous 18 547 / 18 656 s réservées. Pic unitaire 424 792 064 octets sous 4 Gio. Le dossier privé de production occupe 73 910 538 octets de fichiers au constat, sous une enveloppe de 2 Gio. Mesure actuelle distincte d'un pic disque historique. Les contrôles de budget du contrôleur ont précédé chacun des 16 `PASS`.

[SOURCE](../logs/stream-32-native/pre2020-vi2/publication/source.json) · [PRE_EVAL](../logs/stream-32-native/pre2020-vi2/publication/pre_eval.json) · [L0](../logs/stream-32-native/pre2020-vi2/publication/BRIDGE_PRIMARY_REPLAY_L0_SEAL.json) · [Contrat de production](PRODUCTION-stream-32-native-VI2.md)

Les 24 CSV présents satisfont leurs clés uniques déclarées et la borne de date pré-2020. Les 30 maxima et premiers hits d'époque ont été redérivés à partir des scores exportés, ainsi que les six rangs, seuils et comptes CAL à partir des maxima scellés. Les octets du manifeste D6 et du CSV de calibration correspondent aux empreintes et les seuils COMMON aux trois float64 du pont. Les inventaires de l'exécuteur, de la vérification factice et de la qualification VI2 ont été contrôlés avec succès sur leurs chemins respectifs.

### Identités recalculées

La branche `stream-32-native` est à la base `059a571d416f4f5f2780767e8f7b4da5ca30dc16` avec des pièces d'implémentation et de recherche encore locales. Le descripteur de conception est le premier hash ci-dessous. Le contrôleur calcule la réalisation à partir du design et du triplet d'autorité, sérialisés en JSON canonique UTF-8 avec LF final. Le contrat C3 décrit une réalisation liée aux états obtenus. Dans VI2, leur liaison est assurée par les scellés descendants, en particulier le manifeste final et ses parents. La réception lie explicitement ces deux identités et leurs scellés.

| Pièce | SHA-256 ou identité |
|---|---|
| `DESIGN_DESCRIPTOR.json` / `design_id` | `1774bb08cb0a7b927b9238a4816c95f93d966ff4d42e6c84988030b11f970579` |
| `realization_id` | `1e109b90bf84c00f2c337d2e10d4bc353c2bb9c17fa4d09a26e14aac5077970f` |
| Contrat autonome v4.1 | `5d3fc2a67752e7c0707b3971349e26e38fd247739df4504264e443c526e38b51` |
| SPEC effective | `7e96313f459a7dc33ccd48f851692535503f13211cedf93a61a93cdd0e734599` |
| Plan intégré | `535464f892f77a71cf17c491f123cdb618096503447f3bcc78cb754f6ef85434` |
| GO technique | `bd272fbdf6f5cff40c0991b7ce1fe287cc9400b109ed10b3fdb49a519bbb5585` |
| `PRODUCTION-stream-32-native-VI2.md` | `bdf0a5d7c50c38034af83d392138ca87773c65cb4182b47594088d07596caa8d` |
| Intent / vecteur argv | `71e2574230b063239faa8f1709daff4e418c14c46b753750795e74ebae7b9d2b` / `77f0ee8545843b232cfbb88a0e9ec4180c58687ba746061f1c65eb328a8424d4` |
| Configuration native | `3c5455d15fa2d193441db1762ca1d9b8c0ee69843c22dd9fcbd3eabadb7b3501` |
| GO scientifique, JSON / texte | `4912f61a20c6af56bc22c6e1d8b11d91eb82b6dcdc86d2cb16b26f03ca8b1eef` / `b0f8acc8b2749e06c2dfbef138f7361f2f75909d9816f99fdb4bdbe6194b7472` |
| Avenant d'exécution du 6 décembre | `06932640e1a96ba9a48bc9ee3dc184054f8892bdce3d35c835e94aeae0ebb8f1` |
| Attestation d'exécuteur / manifeste | `2253295e121d625634a45ed95966163088aa8ad820a383405bd3a0d955a36601` / `e5a224c7f27f609f515c3c14a6466fcb7f1a9d7808fdcb6ed0b71c5dc86dd4d8` |
| Scellé de vérification factice / autorité | `1ddef183df5bdaf751c1c6baf1aa1b4c9e77fcdc68dfe49b1f6156eab78e2a1f` / `9f175ac89a8e1b0cf24e5453bb27dd6734ad83e09f8420ce04b3d4deb2847e17` |
| Scellé / descripteur de qualification VI2 | `df46ac06a1691434ebad43381b556cf71067803f502fa0609f63c03a25eebc8a` / `04de3c34875100a2884d78c289203d43107fc3fc8b17d7e612e52857b8772625` |
| Reçu A2 historique / reçu VI2 synthétique final | `2c35ca6b26768e4517d2c5a53a7475a61cd2ffbc841b457bb170b04c830cdbe3` / `55ec884e5ed193bec7e2605da4dd08b48d768dfc75abbcfd961066cbe55126f1` |
| Backend, identité / adaptateur R | `0b751243441afe8a1704f23aff49441c38b05f2e2d71d60169f64d7c0a44f169` / `95dea60486d2d607eb5aa26c93af5ff6004e63de3de446760cfa0c093ac51264` |
| Attestation source A2 / extrait date-only L1 | `0240b367d7c39a15e24c14fd951c2ec28f6d265ad40b1a60cb39c6122e16d8c0` / `81be7bfb71535e6fd95b92fe50baa484748a16e7279898c6568f3c4774ea0f1d` |
| Manifeste D6 / CSV de calibration D6 | `84525d9435f5b4ca6b437d6179937af78022cd3d873455b5b3e2497aa90cd221` / `1edfab8952dc5e57b7e6ea110d44653f694000c0fb7d5630c235e2807b57fe6f` |
| `source.json` / `labels.json` | `673b9878d360293e663d2e49694389fa3342b78e7f106207c1cdb367e5bc14e2` / `0b46e73e11d894e11c32602ba34bc345cadba533ed8cfc310ec5cdb4eb71ae1d` |
| `pre_eval.json` / `final_audit.json` | `10ea6f12af10f36b8c462d1701eb8437c6d050859ec8ad637e288396a7041254` / `a650fb29574290cba9f1d66377e2dbead7b6b0ef9e8293cfbcaecc7a3c8fed85` |
| `benchmark_completeness.json` / `control.json` | `eeaa3c6ce7ff1df0af45c6892ece28f8d74c5ec4578baba5d4bd7430d76cff99` / `cbd2aa725b85fe9eddd52ec830fe318cc05d0f85e4eb429307def02ea9e091f6` |
| Journal / manifeste de publication | `253246d5e18fdae1bcbe18d769112f84134eb24db9a2375aee172f0ea13f4242` / `a3e212e3dada2c78528054520ccb61d6674f5611a1aa1e5942428942f5142afd` |

### Réserves documentaires et qualification différée

- VI2 publie localement sous `logs/…/publication` avec `STAGE.json` et `final_audit.json`, selon le contrat de production signé. `issues.csv` est à en-têtes seuls. `background_diagnostics.csv` et `policy_contrasts.csv` le sont également. Les diagnostics de fond par rôle C6 manquent. `reference_segments.csv` couvre le segment QP unique de 941 séances pour chaque trim, avec agrégats identiques. La trace de covariance est 18.529451718926737, le RMS des corrélations hors diagonale 0.10738978082636692, les quantiles d'énergie p10/p50/p90 6.5066986273336456 / 13.977258516118669 / 33.29964022264916, les valeurs lag-1 des scores et de l'énergie −0.0089262021770499609 et 0.21195438323244703. Les discordances A0/A1 ci-dessus proviennent des jointures des exports scellés. Les tables QP à événements vides sont cohérentes avec T15/T10 à zéro. L1 est date-only et Q7 est OFF. [Segments](../logs/stream-32-native/pre2020-vi2/publication/reference_segments.csv)
- B-12 VI2 est une qualification historique bornée avec 26 + 201 tests, zéro échec/erreur/skip/désélection dans ce périmètre et `prompts-check` 34/34. Le reçu A2 historique reste en échec sur le premier passage non borné (22 tests réussis, 3 échecs et 12 erreurs avec sources absentes). L'avenant signé diffère 15 cas originaux, les cas exclus de quatre modules partiellement qualifiés et 39 modules entiers. La dette T7 `PENDING_POST_FAST_FORWARD` reste distincte et ouverte. Le `make check` intégral de clôture et sa validation sur `main` restent à effectuer dans le périmètre autorisé. [Avenant A2](ADDENDUM-stream-32-native-a2-b12-closeout-20261205.md) · [Périmètre exact](DIAGNOSTIC-stream-32-native-a2-closeout-20261205.md#L5) · [Reçu VI2](RECEIPT-stream-32-native-VI2-FINAL-20261205.md)
- L'audit de réception n'a rejoué ni les fits, ni le backend R, ni le replay des moniteurs, ni les tests. Les synthèses au-dessus agrègent uniquement des exports scellés. Aucun score n'a été publié hors de la zone privée, aucun état R ou panneau source n'a été ouvert, aucun accès 2020+, aucun changement de paramètre ni activation J4. Le protocole est observationnel. Il ne justifie aucune vraie FPR, ARL0, puissance, ADD, RMST sur vraie rupture, comparaison iso-FPR, attribution causale, conclusion H1–H3 ou performance comparative PCA/JEPA.

## Contre-revue indépendante Opus 5.5

L'avis remis conclut à une réception descriptive avec réserves. Il retrouve le non-rejet de WDmax, les étapes SEQ non atteintes, les deux dates L1, les comptes d'alarmes des trois lectures et les concordances de filiation visibles dans ses extraits. Les rapports pondérés `(c₁/c₅) × SupF(5)` donnent le maximum WDmax pour les deux trims. Cette configuration de l'argmax ne permet pas de diagnostiquer une dérive graduelle. Les écarts aux critiques décrivent le résultat de sélection sous la grille scellée et le modèle HAC. [Avis intégral](../logs/stream-32-native/pre2020-vi2-reception/opus-5-5-review.md)

Les appels en lecture seule `64d6996c-a5ee-4d6f-9de9-cd8bffb7e3c5` avant midi CET et `c082220b-e2ef-403b-bcab-3e92cae150c0` après réinitialisation ont atteint chacun 600 s, code 124, sans avis. Le deuxième a appelé les 12 lectures demandées et quatre lectures de scellés complémentaires. L'avis final vient de `a1e64bf3-e2e0-49c2-af86-8295e89b6178`, démarré à 11:10:42 UTC. Il a reçu des extraits de ces mêmes fichiers et un résumé de `window_metrics.csv` par stdin, sans outil, avec modèle `claude-opus-5-5`, effort `xhigh`, durée rapportée 406,845 s et sortie 0. SHA-256 de l'avis archivé `b5aac1829a7b1444e2864db1ffd1ea763f8fca81e5859d7e6933b491852ef8c8`.

| Point soulevé par Opus | Vérification sur les pièces complètes |
|---|---|
| Valeurs critiques SEQ conservatrices | Réutilisation de valeurs critiques SupF et seuil commun aux étapes SEQ 2 à 4 préspécifiés par 1A, autorisés dans la décision P1+P2. Effet possible sur la sensibilité, avec zéro étape SEQ atteinte dans les deux résolutions. Le nominal .05, le HAC quadratique spectral Andrews et `prewhit=FALSE` sont documentés dans la SPEC et l'adaptateur. La largeur de bande effective n'est pas chiffrée dans les extraits. |
| Seuils et sélection FULL_K | A1 FULL_K a 21 égalités à b et 0/151 dépassement avec `nextafter`. B a 15 égalités et 7/189. La règle borne les dépassements en CAL. FULL_K active les vingt axes par définition. Les intersections de toutes les fenêtres HOLD [4240,4340) et ALT [4705,4805) contiennent chacune le pic de l'époque correspondante, indices 4242 et 4736. La présence de ces pics dans les intersections explique la répétition des maxima des fenêtres. La contre-revue ne fournit aucun élément positif de fuite. |
| Trois axes INFO jamais choisis dans le pont | PC3, PC6 et PC10 ont zéro jour sélectionné sur 941 jours éligibles. Les 20 axes figurent dans `selection_summary.csv`. Le champ `switches` compte les changements d'appartenance par axe au sein des époques. |
| `loss60_available=false` malgré un contraste L1 de 35 | Le booléen qualifie le primaire T15 × B. Le contraste de 35 est R5 pour L1, entre un lag de 25 et une perte de 60. Q7 OFF qualifie le diagnostic assisté, et L1 n'a que la variante de date ponctuelle. |
| Seuils D6 hors `reference_thresholds.csv` | Cette table donne les rangs CAL natifs A1 et B. Les trois seuils hérités de A0 sont scellés dans `monitor.json` et dans les lignes A0 des époques/fenêtres. La réception a vérifié les octets du CSV D6 historique et les trois float64 COMMON selon C2.1. |
| Portée des hashes, ordre L0/Q5/Q6 et indépendance | L'avis ne disposait pas de l'inventaire intégral ni du journal. Les 41 empreintes et le journal complet ont été vérifiés localement. Le scellé d'associations prend L0 comme parent et figure après lui dans le registre. Les appels QP d'audit sont des processus indépendants sur le même cadre et le même backend. Ils apportent une preuve de reproductibilité, avec les limites d'un seul modèle de datation. |

[Décision 1A/P1+P2](DECISION-stream-32-native-backend-p1p2-20261205.md) · [SPEC HAC](SPEC-stream-32-native.md#L35) · [Sélection et axes](../logs/stream-32-native/pre2020-vi2/publication/selection_summary.csv) · [Registre complet](../logs/stream-32-native/pre2020-vi2/journal.jsonl)

