# Revue indépendante P02 — PCA native PS / MOSUM

État `BLOCKED_BUDGET`. Revue `W_C` détachée `d31263f1-2ed1-4ab2-ad05-0d1578332495`, Claude Opus 5.5, effort `xhigh`, sortie `0`, préflight `FD9=UNUSED`. Reçu SHA-256 `f8095841d576c829e1f6e0881ed8863bc551c501b41680b0c708a0aadb857bd5`. Les quatre empreintes du reçu et les treize sources du manifeste concordent. La revue a inspecté le code et recalculé des exemples à la main. Aucun accès aux données ni exécution par le relecteur.

## Constats contrôlés

- MOSUM sur les quatre lignes `[0,2,4,6]` d'un axe et 19 axes nuls, `G=2`, donne une seule frontière admissible `u=2` et `D=S=8`. Le surrogate aux signes de blocs `(+1,−1)` donne `D=S=0`. Codex a reproduit les scores sous Python 3.12.9. Le rang strict vaut 389 parmi 399 surrogats. La lecture en termes de p-value requiert l'échangeabilité et n'est pas revendiquée sur données natives.
- Exemple indépendant H60 avec époques `[0,250)`, `[250,500)`, onsets 10/230/380, premières alarmes 10/285. Codex a reproduit une couverture de `2/3`, un délai moyen de `27,5`, une perte moyenne de `115/3` et deux événements pré-déclenchés. La première alarme de l'époque suivante peut être associée à un onset dont le H60 traverse la frontière.
- Le scan utilise les masques avant accumulation des nombres d'activations et des sommes de scores. Jeter la copie du masque après le calcul ne modifie pas les franchissements. Le contrôle exact Clopper–Pearson `k≤21` pour PASS et `k≥44` pour FAIL à `n=320` est couvert par P-T12.
- À vingt séances de distance, la suppression MOSUM empêche de retenir simultanément les deux frontières exactes. L'intervalle de tolérance de récupération permet toutefois deux estimations décalées, donc la récupération à ±20 ne porte pas de plafond de 50 %.
- Le budget est le seul blocage relevé pour la qualification. En comptant les deux reçus techniques, le CPU consommé est `64,111520 s` (65 s arrondies au contrôle). Les budgets résiduels du contrôleur sont donc 5 935 s CPU et 5 360 s murales pour l'enfant. Le tableau d'amendement reprend la projection et la marge mesurées.

## Points à traiter avant production native

- Le chemin de reprise des profils intermédiaires ne vérifie pas leur `design_id`. Ici, le profil est celui du premier calcul effectif et son manifeste de code correspond à la revue. Une future reprise doit vérifier la filiation de chaque artefact ou refuser son réemploi. Aucun reçu ne peut être renommé pour faire apparaître une autre identité.
- `match_alarms` refuse une époque dupliquée ou explicitement indisponible. Un consommateur qui omettrait des lignes d'époque pourrait néanmoins produire une perte imputée. Vérifier la couverture de toutes les époques pour chaque cellule avant le rejeu natif. La campagne de profil fournissait toutes les lignes.
- Le plafond mur de l'unité et celui de son enfant sont volontairement différents pour permettre le drainage et le reçu. Le contrôle agrégé doit continuer à charger les deux tentatives. Une réservation conservatrice est requise si une future tentative est tuée sans reçu.
- Un éventuel changement de disposition mémoire conserve l'ordre des sommes NumPy ou démontre la parité binaire des maxima, des seuils et des événements avant adoption. Modifier seulement le découpage des surrogats ne doit pas changer leurs signes pré-générés ni leurs identités.
