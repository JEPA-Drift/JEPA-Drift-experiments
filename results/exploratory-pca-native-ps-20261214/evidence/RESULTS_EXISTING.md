# Résultats existants — qualification historique P02

**SOURCE_LEVEL=VERIFIED_COHORTS. Le dateur MOSUM P02 reste INCONCLUSIVE à T=941 et à T=2 495.**

Le reçu P02 lie le CSV publié et le résultat de qualification. Le résultat lie les 28 cohortes. Les SHA-256, les parents et les populations ont été vérifiés. Les réductions utilisent 3 840 chemins nuls et 192 chemins alternatifs déjà enregistrés. Aucun chemin ni surrogate n’a été généré pour ce dossier. Les lignes citées désignent le CSV original, en comptant l’en-tête. Le détail de provenance et les clés de cohorte sont dans les trois CSV de ce dossier et dans [SOURCES.json](SOURCES.json).

## 12 cellules nulles

Un chemin déclenché contient au moins un événement daté. Le total d’événements peut dépasser le nombre de chemins. Les IC bilatéraux de Clopper–Pearson à 95 % ont été recalculés et concordent avec les IC publiés. La borne supérieure doit être au plus 10 % pour PASS. Une borne inférieure au-dessus de 10 % entraîne FAIL. Les autres cellules restent INCONCLUSIVE. Ce plafond de qualification de 10 % ne démontre pas une exactitude à 5 %.

| T | Code | Modèle | Chemins déclenchés / n | Événements datés | Proportion | IC exact 95 % | Verdict | CSV, ligne |
| -: | -: | --- | -: | -: | -: | ---: | --- | -: |
| 941 | 0 | iid_gaussian | 9/320 | 9 | 2,81 % | [1,29 à 5,27] % | PASS | 2 |
| 941 | 1 | elliptic_t7 | 18/320 | 18 | 5,62 % | [3,37 à 8,74] % | PASS | 3 |
| 941 | 2 | garch_t7 | 14/320 | 14 | 4,38 % | [2,41 à 7,23] % | PASS | 4 |
| 941 | 3 | ar_correlated | 23/320 | 23 | 7,19 % | [4,61 à 10,59] % | INCONCLUSIVE | 5 |
| 941 | 4 | scale_change | 18/320 | 18 | 5,62 % | [3,37 à 8,74] % | PASS | 6 |
| 941 | 5 | covariance_rotation | 20/320 | 20 | 6,25 % | [3,86 à 9,49] % | PASS | 7 |
| 2495 | 0 | iid_gaussian | 20/320 | 20 | 6,25 % | [3,86 à 9,49] % | PASS | 16 |
| 2495 | 1 | elliptic_t7 | 14/320 | 14 | 4,38 % | [2,41 à 7,23] % | PASS | 17 |
| 2495 | 2 | garch_t7 | 12/320 | 13 | 3,75 % | [1,95 à 6,46] % | PASS | 18 |
| 2495 | 3 | ar_correlated | 39/320 | 40 | 12,19 % | [8,81 à 16,28] % | INCONCLUSIVE | 19 |
| 2495 | 4 | scale_change | 11/320 | 12 | 3,44 % | [1,73 à 6,07] % | PASS | 20 |
| 2495 | 5 | covariance_rotation | 10/320 | 11 | 3,12 % | [1,51 à 5,67] % | PASS | 21 |

Le code 3 reste INCONCLUSIVE aux deux longueurs. Les deux verdicts globaux restent inconclusifs. [Données nulles et IC publiés/recalculés](mosum_null.csv)

## 16 cellules alternatives

Le taux a pour dénominateur les événements vrais. Les codes 10 et 13 ont chacun deux onsets par chemin, soit 24 événements vrais sur 12 chemins. Les erreurs sont absolues et décrivent uniquement les appariements, avec une tolérance de 20 séances. ND indique l’absence d’erreur mesurable faute d’appariement. Les faux événements sont les onsets datés non appariés. La cardinalité maximale et l’erreur totale minimale ont été vérifiées sur les positions enregistrées.

| T | Code | Modèle | Chemins | Récupérés / vrais | Taux | Médiane / p90 (séances) | Faux événements | CSV, ligne |
| -: | -: | --- | -: | -: | -: | ---: | -: | -: |
| 941 | 6 | dense_permanent | 12 | 7/12 | 58,33 % | 0,00 / 1,80 | 0 | 8 |
| 941 | 7 | pc17_positive | 12 | 6/12 | 50,00 % | 0,00 / 2,00 | 0 | 9 |
| 941 | 8 | pc21_negative | 12 | 9/12 | 75,00 % | 0,00 / 3,00 | 0 | 10 |
| 941 | 9 | dense_weak | 12 | 0/12 | 0,00 % | ND / ND | 0 | 11 |
| 941 | 10 | pc21_transient | 12 | 0/24 | 0,00 % | ND / ND | 0 | 12 |
| 941 | 11 | left_boundary | 12 | 1/12 | 8,33 % | 0,00 / 0,00 | 0 | 13 |
| 941 | 12 | right_boundary | 12 | 2/12 | 16,67 % | 0,00 / 0,00 | 0 | 14 |
| 941 | 13 | opposing_pc17 | 12 | 0/24 | 0,00 % | ND / ND | 0 | 15 |
| 2495 | 6 | dense_permanent | 12 | 4/12 | 33,33 % | 0,00 / 1,40 | 0 | 22 |
| 2495 | 7 | pc17_positive | 12 | 5/12 | 41,67 % | 0,00 / 1,00 | 0 | 23 |
| 2495 | 8 | pc21_negative | 12 | 3/12 | 25,00 % | 3,00 / 3,00 | 0 | 24 |
| 2495 | 9 | dense_weak | 12 | 0/12 | 0,00 % | ND / ND | 0 | 25 |
| 2495 | 10 | pc21_transient | 12 | 2/24 | 8,33 % | 0,00 / 0,00 | 0 | 26 |
| 2495 | 11 | left_boundary | 12 | 3/12 | 25,00 % | 0,00 / 0,00 | 0 | 27 |
| 2495 | 12 | right_boundary | 12 | 1/12 | 8,33 % | 0,00 / 0,00 | 0 | 28 |
| 2495 | 13 | opposing_pc17 | 12 | 3/24 | 12,50 % | 1,00 / 6,60 | 0 | 29 |

[Données alternatives](mosum_recovery.csv)

## Contraste descriptif préfixé — codes 6, 7 et 8

Somme des numérateurs et des dénominateurs sur ces trois codes fixés à l’avance.

| T | Récupérés / vrais | Proportion | CSV, lignes |
| -: | -: | -: | --- |
| 941 | 22/36 | 61,11 % | 8, 9, 10 |
| 2495 | 12/36 | 33,33 % | 22, 23, 24 |

Aucun IC apparié. Ce contraste descriptif ne permet pas d’attribuer un effet causal à la longueur. [Agrégats préfixés](strong_shift_summary.csv)

## Portée

P02 évalue un **dateur rétrospectif** sur des trajectoires synthétiques entières. Ses déclenchements nuls mesurent la présence d’au moins un événement daté dans une trajectoire. Les récupérations et erreurs localisent des ruptures après observation du chemin. Un **moniteur séquentiel** consomme uniquement l’information disponible au fil du temps et demande une mesure distincte de première alarme, de délai et de fausse alarme. Une **FPR native** demanderait un protocole et des résultats sur les données natives. Ce dossier n’évalue ni la performance séquentielle ni la FPR native. Les gates A/B actuels sont techniques.

Profil P02 archivé. Le replay synthétique historique est décrit dans `p02_profile.value.replay[EXPANDED_PRE2020].cpu_s` (CPU publié 54,08 s). Il ne réserve aucun CPU pour la reprise et ne certifie pas le coût d’un calcul natif.
