# Projet de plan — Stream 32 Student-t7 P1+P4

`A0_A1_AUTHORIZED` · Révision de travail au commit `075d62f78811e7729ebf87ead5ca260e9afde7ca`. [Amendement prospectif](../AMENDMENT-stream-32-t7-p1-p4.md) · [Audit du producteur, schéma et TDD](../SPEC-stream-32-t7-p1-p4.md)

## Décision GO intégrée

Le chercheur reçoit A0/A1 et accorde `TECHNICAL_GO = GRANTED` pour A2 (`R1–R12`) dans le worktree dédié au commit de référence. Il retient la convention B, le schéma `pca_info_online/t7_p1_p4/1`, les groupes CAL `COMMON` et `S2_DEV`, `NULL_PLAN` à `m=3`, les trois queues Tango (`0.025`, `0.05`, `0.05/3`), les contrastes directs `S2_DEV` et les trois exports `dev_summary.csv`, `null_plan_summary.csv` et `selection_dynamics.csv`. Le périmètre comprend le Pilote réduit non alloué, la sonde CAL à 10 000 et le Full alloué, sur des projets de configuration avec `authorization: null`. La décision d’exécuter le Pilote est reportée après la qualification runtime.

Le mandat reçoit le contrôle du worktree sous verrou avec l’environnement `.venv` et le basetemp externe indiqué ci-dessous. Le défaut du registre sur `main` reste hors périmètre, avec 34/34 attendu sur le worktree. Les exclusions et skips éventuels hors T7 sont tracés individuellement. `RUNTIME_GO`, `PILOT_GO`, `FULL_GO` et `GIT_CLOSEOUT_GO` restent absents. La réception A2 précède l’arrêt obligatoire. [Décision écrite et mandat A2](../CODEX-stream-32-t7-p1-p4-PROMPT_02-A2.md#2-décision-écrite-du-chercheur-réception-a0a1--technical_go-a2-et-protocole-claude-code-asynchrone)

## A0 — Réception des entrées

Le worktree `<stream-worktree>` est sur `stream-32-t7-p1-p4` au commit exact demandé. À l’ouverture, `main`, la référence locale `origin/main` et la référence distante `refs/heads/main` lue par `git ls-remote` concordaient à `879daa479d3d744b7e5b2e0a8a9695dde2bfcee3`. Les autres worktrees étaient main, JEPA-full-2000, JEPA-stream-23 et JEPA-stream-32-Student-T7. `AGENTS.md` est un lien relatif vers `CLAUDE.md` dans les deux arbres. `lslocks`, `fuser -v` et `/proc/locks` n’ont montré aucun détenteur du verrou partagé (inode 8211343) au moment de l’observation. Le verrou à acquérir aux phases ultérieures est celui de l’arbre principal.

`.venv` et `external` sont des liens absolus vers les ressources vérifiées de main. `data/raw/` est un répertoire réel avec seulement `d3_yf` et `baf` en liens absolus. Les exclusions des deux chemins protégés et des liens ont été contrôlées par `git check-ignore -v`, sur des chemins témoins. Aucune donnée EUROFIDAI n’a été lue ni exposée. Le worktree n’a reçu aucun staging scientifique.

L’inventaire ignoré `logs/stream-32-t7-p1-p4/a0/protected.tsv` donne chemin, taille, mode Git, objet Git, deux SHA-256 de contenu et la comparaison octet à octet avec les blobs. Il couvre toutes les configurations et tous les prompts du commit figé, les sources d’audit, les contrats d’entrée et les quatre publications. 475 entrées concordantes, dont 443 hors publications. SHA-256 de l’inventaire `8e9e0673f8a53ee75bd542b39cd3f0fa797b1d9650f0e5ad94eeca4e8893f5f9`.

| Publication protégée | Fichiers | Octets |
| --- | ---: | ---: |
| `full-gaussian/` | 8 | 1 448 392 |
| `pilot-gaussian/` | 8 | 1 273 918 |
| `t7-full/` | 8 | 606 943 |
| `t7-pilot/` | 8 | 596 513 |

Les deux références locales de lancement indiquées dans le mandat sont absentes. Les reçus A2, runtime, pilote, Full et les spécifications historiques servent donc de preuves documentaires du comportement déclaré. Aucun script historique n’a été exécuté. Les notices `docs/DEVIATIONS.md`, `docs/MAPPING.md`, les plans §7–§10, §13–§18, l’amendement v2.1, les YAML reçus et les contrats de tests situent ces preuves. Les points d’entrée et plages de code figés sont dans la [matrice d’audit](../SPEC-stream-32-t7-p1-p4.md#1-contrat-de-configuration-et-audit-du-producteur).

### Registre et validations futures

Au commit figé, l’inspection statique des deux globs de `tools/check_prompts.py:15–19,30–32` et des textes du maître donne 34 fichiers, 34 titres attendus, 34 correspondances. Les cinq nouveaux chemins restent hors globs, `EXPECTED_IDS` et le maître sont intacts. Sur main `879daa4`, l’inspection statique trouve 35 fichiers et 33 correspondances au maître. Le mandat `prompt-32-pca-T7-STEP1_PROMPT_01.md` est déjà pris par `prompt-*.md` sans titre de registre et `prompt-32-pca-info-online.md` a divergé du maître. Il faut une décision de résolution avant tout contrôle d’intégration sur cette base. Aucune correction du registre n’est dans A0/A1.

Le répertoire temporaire A2 réservé est `/tmp/jepa-stream-32-t7-p1-p4-A2.M51qgHH5`, extérieur au worktree et à la racine logique du producteur. Réserver un répertoire distinct au closeout et à une validation ultérieure sur main. Écrire les logs hors du basetemp puisque pytest peut le nettoyer. Réutiliser le cas `test_post2019_rows_never_reach_fit_thresholds_stress` à `tests/test_pca_drift_contracts.py:1183–1209` sans modifier le producteur, le fixture ni l’assertion 1193. Hors racine, les deux fichiers de même basename obtiennent les mêmes clés de manifeste. [Reçu A2](../RECEIPT-stream-32-t7-tech-A2-20261122.md) · [Clôture T7](../wrapups/wrapup-32-t7.md)

Les répertoires publics dérivés D1/D2/D3/BAF sont présents. Les liens publics pointent vers 505 fichiers D3 et 6 BAF au premier niveau à l’inventaire. L’entrée brute `electricity` n’est pas disponible au chemin prévu et aucune référence Electricity n’a été trouvée parmi les tests inspectés. Article B local est présent à `a05f0d9c654b6692e626080c298acebc0f0a0b5c`, avec son venv externe. Le préfixe Torch conda-forge est présent. Confirmer la disponibilité de Torch et l’exécution de ses gardes lors des contrôles autorisés. Les données D4 ne sont pas montées dans ce worktree. Les trois tests de données D4 sont déclarés sautés si les dérivés sont absents. Le test d’exclusion et les cas synthétiques D4 restent dans le périmètre. Le module du lanceur peut sauter si ses scripts historiques manquent. Exécuter les nouvelles suites sur des fixtures indépendantes de ces scripts.

Après GO de vérification, exécuter les témoins ciblés et les deux invocations pytest de `make check` avec la .venv. Exemple de commande future avec `JEPA_MAIN_ROOT` égal au chemin absolu du dépôt principal. Le verrou englobe aussi `make prompts-check`.

```bash
PATH="$PWD/.venv/bin:$PATH" MPLBACKEND=Agg PYTHONHASHSEED=42 MKL_CBWR=COMPATIBLE \
  OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  PYTEST_ADDOPTS="--basetemp=/tmp/jepa-stream-32-t7-p1-p4-A2.M51qgHH5 -ra" \
  flock -n "$JEPA_MAIN_ROOT/logs/.jepa_execution.lock" \
  bash -eu -o pipefail -c 'make prompts-check && make check'
```

Si des données/références effectivement nécessaires manquent, soumettre le périmètre exact au chercheur avant une passe synthétique réduite. Lister les node IDs désélectionnés, modules ignorés et raisons des skips, le cas échéant le chemin, la version et le SHA du plugin de sélection. Ni les fixtures synthétiques de producteur/auditeur/allocation/reprise T7 ni la vérification de la ligne 1193 ne sont exclues. Journaliser commandes, environnement, basetemp, nombres exécutés/réussis/échoués/sautés/désélectionnés, les codes de retour et la durée pour les deux passes et pyflakes. Une passe réduite impose une validation complète ultérieure par `make check` sur main après fast-forward, avec données autorisées effectivement disponibles, sous verrou et nouveau basetemp. Informer le chercheur du périmètre résiduel si une donnée manque sur main. Les décisions et résultats doivent figurer au wrapup de clôture. Aucun pytest, `make check` ou `make prompts-check` n’a été exécuté en A0/A1.

## Graines — décision à rendre

Le plan historique calcule les mots `[32, root, CRC32(campaign), CRC32(kind), *encode(parts)]`, chaînes UTF-8 via CRC32, indices et dimensions en uint32, puis la canonicalisation de `pdb.entropy_words`. La campagne historique est `mode.upper()`, pas le nom de destination ou design_id. SETUP utilise une clé de repère et une clé FIT_NULL par coordonnée (sauf EXACT). Le FIT_NULL est un seul générateur pour T_fit lignes. Les clés PATH, DEV_LIB, META et BOOT utilisent les formes suivantes. `s` désigne (arm,N,fit_id), `a` l’application, `f` la famille. La qualification ancienne a `SMOKE,3232`. Les nouvelles campagnes ont toutes un unique s=(FITTED_LW_T7,239,0).

| Rôle | Suffixe après campagne et kind | Ancien Full T7, `FULL/3232` | Ancien pilote T7, `PILOT/3232` | Qualification ancienne `SMOKE/3232` | Nouveau Full, A/B | Nouveau pilote |
| --- | --- | --- | --- | --- | --- | --- |
| Repère, frame | N | 32 et 239 | idem | idem | A reprend FULL/3232 pour 239, B nouveau | nouveau |
| FIT_NULL, fit | s | fit 0, N=32/239, 1 000 lignes | idem | idem | A reprend la clé N=239, B nouvelle | nouveau |
| DEV_LIB, devlib | s, f, i | 100/famille | 100/famille | 8/famille | 100/famille, nouveau | 100/famille |
| DEV_NULL, path | s, rôle, i | 1 000 | 200 | 39 | 1 000, nouveau | 200 |
| DEV_ALT, path + meta | s, rôle, i / s, rôle, f, i | 200, meta/famille | 50, meta/famille | 4, meta/famille | 200, meta/famille, nouveaux | 50 |
| CAL_NULL, path | s, rôle, i | 2 000 | 200 | 39 | 10 000 communs aux groupes, nouveaux | 200, appariés |
| NULL_PLAN, path | s, rôle, i | absent | absent | absent | 2 000, nouveaux | absent |
| HOLD_NULL, path | s, rôle, i | 2 000 | 200 | 60 | jusqu’à 20 000, nouveaux | 200 |
| META de CAL/HOLD | s, rôle, f, i | clé historique par famille/indice | idem | idem | aucun oraculaire, aucun tirage correspondant | aucun |
| ALT, path + meta | s, rôle, i / s, rôle, f, i | 2 000, meta/famille | 200, meta/famille | 6, meta/famille | 2 000 par famille, nouveaux | 200 |
| Bootstrap, boot | s, a, f | un générateur par clé app/famille | idem | idem | une clé par famille ALT, nouvelle | une clé par famille ALT |

Dans le tableau, les indices de chaque cohorte vont de 0 à n−1. Les préfixes META, DEV_LIB et BOOT couvrent directions, signes, géométrie et rééchantillonnage. Le groupe de prior, le nombre de jobs et la reprise n’entrent pas dans les mots. Pour les anciens manifestes, recenser aussi les bras EXACT et gaussien, les deux dimensions, les deux applications, les clés BOOT prévues et les plafonds NULL_PLAN/HOLD du primaire historique. Pour B, retenir explicitement un nouveau repère de population selon la même construction et le même spectre, puis un FIT_NULL frais. La variation du repère et du fit est une composante supplémentaire de la comparaison historique. A et B restent `FIT_CONDITIONAL` avec un seul fit.

| Design proposé | Racine et campagne | Rôles nouveaux |
| --- | --- | --- |
| Full | `323201 / T7_P1_P4_FULL` | Tous après SETUP. Sous B, SETUP aussi. |
| Pilote | `323202 / T7_P1_P4_PILOT` | Tous, SETUP compris, sous A comme sous B. |
| Sonde CAL 10 000 | `323203 / T7_P1_P4_QUAL_CAL10K` | SETUP, DEV_LIB/NULL/ALT à 8/39/4, CAL_NULL 10 000. Aucun NULL_PLAN/HOLD/ALT ni bootstrap ALT. |
| Smoke réduit | `323204 / T7_P1_P4_QUAL_SMOKE` | SETUP, DEV_LIB/NULL/ALT 8/39/4, CAL 200, NULL_PLAN 200, HOLD 200 à 400, ALT 6 et bootstrap propre. Séparation de la sonde. |

Contrôle statique effectué par énumération des entropies et comparaison exacte des mots sans PRNG. Les quatre `seed_plan_sha256` des publications historiques ont été retrouvés. Les nouveaux inventaires comptent 44 406 clés Full, 2 256 pilote, 10 093 sonde et 927 smoke selon ces périmètres de qualification. A ne partage que les deux mots complets SETUP autorisés avec le Full T7. Son repère N=239 partage aussi l’entropie historique du Full gaussien, puisque son kind est indépendant du bras. B n’a aucun chevauchement. Aucun chevauchement non autorisé avec les quatre publications, l’ancienne qualification v2, entre nouveaux designs ou entre rôles d’un design. Vérifier de nouveau contre les consommateurs effectifs en A2, avec indépendance du nombre de workers, invariance du préfixe et refus des collisions CRC sur le vocabulaire combiné.

Sous A, le repère historique N=239 utilise `[32,3232,3605674260,3052944589,239]` et FIT_NULL utilise `[32,3232,3605674260,1347160907,1887253533,239,0]`. Les partitions et le `setup_id` de l’extension sont liés au nouveau design. Le descripteur consigne les domaines et atteste les empreintes de repère et de fit. Les répertoires locaux référencés dans le reçu Full et les rapports locaux de scellement n’ont pas été retrouvés aux emplacements inspectés. La preuve committée est le digest SETUP `dd7de6254b92c742310637ca6e341cecb6889c37bdbfd083f41a92a8ee53feeb` du manifeste historique lié au design `03abb171a86076e1eaab777cc5d789d7e556646b09eb3c26c9cfa8f5094b1f96`. Le digest canonique (producteur 567–570) engage les quatre SHA de NPZ et les métadonnées dérivées, dont `basis_sha` et `fit_hash`. La preuve par reproduction future exige les deux tailles historiques 32 et 239, les deux applications de métadonnées, la version figée du code et de ses dépendances et la sérialisation ordonnée des quatre NPZ. Elle doit reproduire le digest sous l’ancien design_id, puis attester les empreintes du repère et du fit de 239, leurs valeurs propres, vecteurs, centrage et blanchiment. Comparer aussi à tout reçu SETUP unitaire récupéré. Refuser tout écart. A0/A1 n’autorise pas ce replay. **Soumettre B** à ce stade et laisser l’arbitrage nul dans les YAML. A reste possible après preuve et décision distinctes.

## A1 — Ressources et qualification proposée

Dans le code historique, `P_CONF/OTHER` réserve l’effectif long au seul primaire alloué. Déplacer les six cellules dans P_CONF ferait une seule partition de 60 000 scans. La voie prévue crée deux partitions indépendamment reçues de trois cellules, chacune de 30 000 scans, ou une seule en cas d’alias. Le tableau donne les effectifs au plafond Full. Pour n_hold inférieur, remplacer 20 000 par la taille scellée, pour chaque cellule.

| Phase | Partition(s) | Priors distincts | Alias |
| --- | --- | ---: | ---: |
| SETUP | 1 repère + 1 fit | 0 | 0 |
| DEV | 4 DEV_LIB + 1 DEV_NULL + 4 DEV_ALT, puis choix | 6×(1 000+4×200) + 12×(1 000+4×200) = 32 400 | 32 400 |
| CAL COMMON | 3×10 000 | 30 000 | 30 000 |
| CAL S2_DEV | 3×10 000 si distinct | 30 000 | 0 |
| NULL_PLAN | 1 partition, 3/6 colonnes × 2 000 | 12 000 | 6 000 |
| HOLD | 20 blocs, 6 000/3 000 scans par bloc plein | 120 000 | 60 000 |
| ALT | 4 partitions, 12 000/6 000 scans par famille | 48 000 | 24 000 |
| Sans DEV |  | 240 000 | 120 000 |
| Total |  | 272 400 | 152 400 |

DEV effectue 10 800 scans de profondeur et 21 600 scans de prior au scellement, soit 32 400. Un pilote à 200 CAL/HOLD/ALT, 200 DEV_NULL et 50 DEV_ALT utilise 7 200 scans DEV, 600 par groupe CAL, 600 par prior HOLD et 600 par prior et famille ALT, donc 14 400 si distinction et 10 800 si alias. Il n’exécute pas de NULL_PLAN scientifique. La qualification allouée reste exigée même si le pilote est dispensé.

Le Full historique rapporte 10 224,92 s CPU producteur et le plan nominal prévoit 705 600 scans, soit 0,014491 s CPU/scan. Ce ratio donne 469,51 s CPU pour DEV, 434,73 s par groupe CAL, 869,47 s pour 60 000 scans et 1 338,98 s pour DEV+CAL. Le Full est estimé à 3 477,86 s CPU hors DEV et à 3 947,38 s avec DEV, ou 2 208,44 s avec DEV en cas d’alias. Ces extrapolations ne mesurent pas le temps mur. Deux groupes distincts entraînent 20 000 générations T7 appariées. Les relectures, la persistance et les durées propres aux politiques doivent être mesurées. [Télémétrie](../../results/pca_info_online/t7-full/telemetry.json) · [Projection historique](../RECEIPT-stream-32-t7-pilot-20261124.md#full-t7-resource-forecast)

### RAM, NPZ et disque

Un tenseur principal CAL float64 `10000×250×20×8` occupe 400 000 000 octets (381,47 Mio), dans chaque groupe. `score_path_batch` 1858–1894 accumule une liste plus la pile. `online_masks` 80–98 alloue le cumul float64 de 401 600 000 octets, les fenêtres/indexations et un masque booléen de 50 000 000 octets. Tri INFO et coûts intermédiaires s’ajoutent. `masked_scan` 101–119 alloue deux cumuls int64/float64 de 401 600 000 octets chacun, W `(10000,250)` de 20 000 000 octets, et, au dernier jour, n et d de 400 000 000 octets chacun, plus les temporaires de log, carré, division et cumul. Les allocations ne sont pas toutes simultanées, et leur somme partielle n’est pas un pic. En qualification, mesurer leur effet sur le cgroup, confirmer que deux lots CAL ne cohabitent pas et mesurer l’impact de la libération sur le RSS et le cache.

| Partition ou allocation | Tableaux bruts, hors en-têtes/copies |
| --- | --- |
| SETUP, par repère ou fit | `239×(239+2)×8 = 460 792` octets, plus matrices transitoires du fit et son échantillon `1000×239×8`. |
| DEV_LIB / DEV_NULL / DEV_ALT | 16 000 octets par bibliothèque, 40 000 000 pour le bloc nul, 8 000 000 par famille ALT DEV. Environ 72,1 Mo permanents, avec relectures et candidats en RAM. |
| CAL, par groupe | 240 000 octets de maxima float64 à trois cellules, plus en-têtes. Le grand tenseur principal n’est pas persisté. |
| NULL_PLAN | 12 000 booléens au maximum, score transitoire de 80 Mo et ordre de colonnes scellé. |
| HOLD, par bloc plein | `6×1000×(250×4+8)=6 048 000` octets, plus 8 000 d’indices int64. Masques uint32 et hits int64 sur l’hôte. Au plafond, 121 120 000 octets tous blocs. |
| ALT, par famille | 12 096 000 octets de masques/hits à six cellules, plus 16 000 pour I_joint float64 et jusqu’à 16 000 pour les indices explicites. Quatre familles, environ 48,5 Mo au total. |
| Bootstrap/finalisation et audit | Matrice `10000×2000` int64 de 160 000 000 octets (152,59 Mio) et tableau indexé de taille comparable. Traiter une famille à la fois. Relire et agréger HOLD par bloc en gardant hits, comptes et indices utiles. L’audit indépendant doit qualifier ses propres copies et réutiliser le même découpage. |

Projection brute de staging au plafond, environ 243,1 Mo décimaux avant les métadonnées, en-têtes ZIP/NPY, copies `BytesIO`, hachage et orphelins temporaires. Le cumul HOLD n’est pas un fichier unique. Chaque NPZ et sortie proposée reste strictement sous 52 428 800 octets, à contrôler. Réserver provisoirement au moins 2 Gio libres par design et davantage si runs concurrents autorisés sur le même volume. L’espace disponible observé était d’environ 371 Go. Relever séparément contenu brut, taille NPZ effective, coût des reprises, pic RSS du parent, `memory.peak` du cgroup producteurs/auditeurs et disque permanent/transitoire. Le plus grand NPZ historique non alloué faisait 58 479 972 octets, hors limite du nouveau design. Le pic cgroup historique 1 403,42 Mio et le RSS parent 1 390 112 768 octets ne bornent pas la nouvelle RAM. [Ressources historiques](../AUDIT-stream-32-t7-full-20261124.md)

### Admission, qualification et reprise

Hypothèse initiale à qualifier. Un job, 8 Gio cgroup, 6 h CPU cumulées Full, 2 h pilote, 2 700 s mur externes par invocation, échéance applicative 2 000 s depuis une origine monotone liée à l’invocation, et réserve d’arrêt de 700 s entre les deux. Reprendre la borne de réservation historique 2 702 CPU-s par admission seulement sous un cœur vérifié, une durée et une comptabilisation équivalentes. Le futur GO qualifie les enveloppes de smoke et de sonde séparément. Le journal applicatif CPU et les mesures cgroup ne s’échangent pas. `require_budget` vérifie aujourd’hui un crédit positif et un mur nominal non échu. `guarded_partition` n’est pas un estimateur de durée. Une partition admise peut dépasser l’échéance, notamment en scan ou sérialisation. Les 2 000 s sont attestés par le reçu de qualification du lanceur disparu, non par une inspection du script.

Pour chaque partition manquante, charger une borne de coût qualifiée liant clé, dimensions, jobs, traitements, validation et persistance au hash d’autorité. Au point d’admission après relecture du préfixe, exiger des crédits mur et CPU au moins égaux à leurs réserves. Projet de réserve par groupe CAL à fixer dans le GO, `ceil(1.25×max_mesuré+60 s)` pour chaque unité concernée, et une marge de cgroup avec pic ≤ 80 % de MemoryMax, zéro OOM/kill. Inclure coût de relecture restant et drainage sans compter deux fois la fenêtre externe. Si ce seuil n’est pas tenu, arrêter au checkpoint, produire un reçu et conserver le préfixe. Les limites externes s’appliquent aussi en cas d’exception. Une borne qui ne tient pas dans une invocation fraîche ou un pic qui ne respecte pas la réserve imposent une décision de fractionnement supplémentaire, avant tout Full, avec même ordre des maxima et calibration à 10 000.

La preuve initiale prévoit **une sonde dédiée CAL à 10 000**. Le smoke réduit n’exerce ni le lot 400 Mo ni le temps long. La sonde emploie N=239, K=20, H=250, Student-t7 et le même chemin production, sélection, scan, vérification et persistance que le Full. Couvrir COMMON et S2_DEV, la génération séparée, un arrêt propre après COMMON et la vérification de reprise. Si le DEV de qualification donne l’alias, un témoin de coût distinct ne peut être employé qu’avec un prior de qualification fixé au préalable dans le GO et lié à son descripteur. Aucun résultat de sonde ne se transfère au calcul scientifique. Mesurer par groupe génération, scan par politique, sérialisation, lecture, persistance, replay de reprise et marges à l’échéance. Relever CPU de cgroup, RSS parent, mémoire agrégée, événements OOM, débit et mur. Le contrôleur doit être autorisé à s’arrêter après CAL, avant tout accès à la phase ALT, et laisser des témoins locaux sans publication scientifique. `DEV_ALT` est un rôle de développement distinct de la phase ALT. La sonde requiert un RUNTIME_GO dédié ou amendé. Un pilote réduit ne suffit pas à établir la preuve de ressources.

En reprise, vérifier et réutiliser SETUP (repère, fit, métadonnées), DEV (bibliothèque, lots et choix), puis CAL COMMON et CAL S2_DEV séparément (maxima/sidecars et h recomposés). Revalider NULL_PLAN avant les blocs HOLD manquants, puis ALT par famille et la finalisation. Après kill ou mesure perdue, démontrer drainage, débiter une borne conservatrice, obtenir réconciliation écrite et reprendre le même design et inventaire. Les chemins seront réservés par phase/design après GO. Les références historiques prescrivent `systemd-run --user` détaché, ledger transactionnel, verrou partagé non hérité par le worker (fermeture FD 9), post-stop avec mesure cgroup et reçus liés au jeton, puis notification au `CODEX_THREAD_ID` courant ou `MANUAL_FALLBACK` vérifié. En A2, briefs bornés et patches de Claude Code en lecture seule selon les options du mandat, nouvelle session et effort consignés, contrôle statique par Codex, application uniquement après revue. Un lancement autorisé ultérieur permet un seul cliché ≤15 s, puis retourne par notification ou contrôle manuel. [Reçu runtime](../RECEIPT-stream-32-t7-runtime-20261124.md)

## Séquence conditionnelle

- [x] Le chercheur retient B et émet le `TECHNICAL_GO` limité à A2. Il maintient l’écart du registre sur `main` hors périmètre et reporte la décision d’exécuter le Pilote après la qualification runtime.
- [ ] A2 par tranches RED, revue et GREEN, R1–R12. Séparer schéma et garde, domaines, DEV, CAL, NULL_PLAN, HOLD, diagnostics et validation en deux passes. Respecter le périmètre synthétique de l’autorisation.
- [ ] RUNTIME_GO pour smoke alloué et sonde CAL représentative. Mesurer avant de fixer admission et enveloppes définitives. Arrêter en cas de refus.
- [ ] PILOT_GO distinct si le pilote est retenu. FULL_GO distinct après qualification suffisante et décision documentée sur le pilote.
- [ ] Après publication autorisée, audit indépendant pré-ALT/ALT, traçabilité, puis clôture selon le GIT_CLOSEOUT_GO et le contrôle complet du dépôt.

## Réception binaire A0/A1

PASS désigne la vérification statique ou la présence d’une spécification. Aucun PASS de cette réception ne constate une exécution scientifique.

| Critère | Verdict |
| --- | --- |
| HEAD exact, publications historiques inchangées, zéro édition de production et zéro calcul scientifique | PASS |
| YAML non autorisés, allocation/prior/confirmation séparés, T7 descriptif | PASS |
| Contrastes S2_DEV directs, limites NPZ, groupes CAL, reprise indépendante, appariement CAL et refus d’admission tardive spécifiés | PASS |
| Convention A, identité SETUP effective | FAIL — engagement historique connu, preuve effective absente. Convention B soumise. |
| Fraîcheur de tous les rôles postérieurs à SETUP et absence de réutilisation ALT | PASS — vérification des domaines proposés |
| NULL_PLAN m=3, queues 0,025 / 0,05 / 0,05÷3, qualification représentative CAL | PASS — spécification |
| Registre des 34 prompts au commit figé, aucun fichier A1 pris par les globs historiques | PASS |
| Registre du main actuel en vue d’une intégration | FAIL — anomalie antérieure au worktree A1 |
| Basetemp externe et modalités de validation en deux temps prévues | PASS |

Les cinq fichiers déposés en A1 sont ce plan, [l’amendement](../AMENDMENT-stream-32-t7-p1-p4.md), [la spécification](../SPEC-stream-32-t7-p1-p4.md), [le YAML Full](../../configs/pca_info_online_t7_p1_p4_full.yaml) et [le YAML pilote](../../configs/pca_info_online_t7_p1_p4_pilot.yaml). L’inventaire reste ignoré. Les FAIL ci-dessus décrivent la réception A1 avant l’arbitrage écrit intégré en tête du plan.
