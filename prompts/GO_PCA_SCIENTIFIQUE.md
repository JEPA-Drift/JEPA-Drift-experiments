# Demande de GO scientifique P v2 — PS marché et MOSUM résiduel

**`PROPOSED_NOT_GRANTED` — brouillon opérationnel suspendu à `BLOCKED_BUDGET`.** P01 est relu. P02 a exécuté les fixtures et le profil synthétique. La campagne sur les modèles enregistrés n'a pas démarré. Aucune branche native n'est actuellement autorisable sur ce reçu. Le statut `READY_FOR_NATIVE_REFERENCE_GO` exige les derniers reçus de qualification et les droits énumérés ci-dessous.

## Identités et preuves déjà disponibles

| Pièce | Valeur ou SHA-256 |
|---|---|
| Base, branche | `754a14c37831f7ef380fe45fd7506236e5fb60ab`, `stream-pca-native-ps-20261208` |
| Plan P02 | `25e9cef3994ba2da12b7006487d8db4c46cc18bd19dad9f218f7b7d6098489a6` |
| DATING_SPEC_PS | `0ccd15556721d0cd721331cb9a1a92a6649799a72be65977d1ca555e76665cdd` |
| DATING_SPEC_MOSUM | `d6ace9d3027fef93679fa2ad74a6fe93a404aa4b1b2a6c93fcb51945c49c7d56` |
| Design du profil synthétique | `dea26284f80afd9255493118f19344d917de1ad9828275d94080283ec590055b` |
| Environnement C00 utilisé | `ec18d8f916a088576a1717bc841920085427b419223911cb2534912d387397d9`, Python 3.12.9, NumPy 2.4.4, SciPy 1.17.1 |
| Manifeste du code et des imports chargés par le profil (`design.json`) | `557a112f5399ef9ddc1af6da1063684ff5bcb06a0a741f6d6a5c619f826a9610` |
| Reçu profil isolé, 27 tests passés | `13289c72d341a6f7cd02366efdd97785a0be3acedcffba3ff90e086a320de82b` |
| Reçu W_C | `f8095841d576c829e1f6e0881ed8863bc551c501b41680b0c708a0aadb857bd5` |
| Identité finale native et reçu de qualification | En attente. Le `design_id` synthétique fait foi pour le profil seul. |

## Spans, calendrier et autorité à signer

D3 candidat `data/derived/d3_239/ret_wide.npy`. Snapshot historique NPY 1.0, `<f8`, ordre Fortran, 6 738 lignes et 239 colonnes de survivants actuels. En-tête de 128 octets SHA-256 `b912ded578d5347fe8c7eeb345be7f100ac4bc36d8b9eebf01e4fcefbce3e83d`. Pour chaque colonne `j=0..238`, `[a,b)` s'obtient par `pread` de `8*(b-a)` octets à `128+8*(j*6738+a)`. Exclure la ligne 5031 et tout suffixe physiquement. Aucun hash du fichier de données entier.

| Design | Rôles en indices absolus, fin exclusive | Spans et blocs de calcul de référence |
|---|---|---|
| BRIDGE_VI2 | REF/FIT `[3275,4025)`, catalogue `[4090,5031)`, CAL `[4090,4528)`, EVAL `[4593,5031)` en époques 250 et 188, reset à 4843. EVAL du 2018-04-06 au 2019-12-31. | Deux spans `[3275,4025)` et `[4090,5031)`, 478 lectures de valeurs, 3 233 192 octets. Trois cellules PC2–PC21 `INFO/PREFIX/FULL_K`. |
| EXPANDED_PRE2020 | Calendrier `[1256,5031)`, 2005-01-03 au 2019-12-31. REF `[1256,2006)`, catalogue MOSUM et EVAL `[2536,5031)`. Dix plis, neuf de 250 et un de 245. FIT 750, CAL 400, deux embargos de 65 par pli. | Span `[1256,5031)`, 239 lectures de 30 200 octets, total 7 217 800. Huit cellules prévues, sept candidates hors SPY si D1 absent, soit 70 cellules-pli potentiellement autorisables. |

Métadonnées D3 candidates `dates.npy` (en-tête 128 octets, `<M8[D]`, préfixe `[0,5031)` de 40 248 octets, date finale 2019-12-31), `assets.json` (SHA-256 historique des octets `15fd5f1210876ee1952b10b15bf7eae965bea48da2a03811765207969b9bfee5`) et `splits.yaml` (`3f3a65babba2f2cdf11172ab1d9b0665f8559bab05dbb652ae7dd364240d4bd8`). Le témoin historique du calendrier encodé en lignes ISO vaut `23063886dfa4084895642e9ef893bc53ccec8ddd2c9b53719b7950ee5a12e9f6`. L'empreinte binaire du préfixe et celle de l'en-tête calendaire requises par le lecteur doivent être inscrites par la coordination dans l'autorité bornée avant toute ouverture de rendements. Le GO doit lier la source, son lecteur et ces empreintes, résoudre les dates civiles des frontières EXPANDED à partir du préfixe permis, et approuver séparément l'extension. Pas de modification ou reconstruction du snapshot. La diffusion des séries, des identités et des détails natifs reste exclue de cette demande.

## Statuts et décisions par catalogue

| Catalogue | BRIDGE_VI2 | EXPANDED_PRE2020 |
|---|---|---|
| PS quotidien historique R16 | `REFERENCE_UNAVAILABLE` pour P v2 | `REFERENCE_UNAVAILABLE` pour P v2 |
| PS_SPY_MONTHLY, primaire marché | `REFERENCE_UNAVAILABLE`, aucune source ajustée et autorité exacte D1. Au plus deux onsets mensuels dans EVAL. | `REFERENCE_UNAVAILABLE` tant que chemin, colonnes, droits, ajustement, empreinte et plage physique du préfixe D1 sont absents. |
| PS_EW, secondaire | Fixtures réussies. Au plus deux onsets mensuels dans EVAL, branche petite fermée. | Fixtures réussies. Dépend du GO des spans D3, des droits et du calendrier signé. Pas de promotion à primaire en cas d'absence de SPY. |
| MOSUM_RES_MEAN | Rang, surrogats et supports vérifiés sur fixtures. Statut de campagne pour `T=941` en attente. | Rang, surrogats et supports vérifiés sur fixtures. Statut de campagne pour `T=2495` en attente. |

Convention PS mensuelle. Fenêtre ±8 mois complets, censure six mois, cycle minimal 16, phase minimale 4 sauf hausse >20 % ou baisse >20 %, égalités exclues de l'exception. Date de retournement au mois, onset à la prochaine séance signée et plage d'incertitude conservée. EW utilise les log-rendements d'un portefeuille rebalancé quotidiennement, calculés par `logsumexp(r)-log(N)`.

Convention MOSUM. REF fixe PC2–PC21, G 21/42/63, studentisation avec plancher 0,1. Surrogats 399 par signes communs aux 20 axes en blocs de 10, deux maxima globaux, rang 389 par famille, franchissement strict et union. Asymétrie et dépendance natives ne sont pas qualifiées par ce calibrage. Suppression ±20 inclusive. Entropie native proposée `2026120902` avec namespaces `0` BRIDGE, `1` EXPANDED.

Rejeu froid par origine CAL et par époque EVAL, W128 et H250, règle stricte `score ≥ nextafter(b,+inf)`, maximum aux rangs BRIDGE `n=189, r=8, i=180`, EXPANDED `n=151, r=6, i=144`. `s²=0,0034068772765664954`. Première alarme et shadow. Admission H60 avant rejeu, fenêtre `[u,u+60)` complète sans autre onset, traversées signalées. `N_min=6`, deux sommets et deux creux pour PS seulement. Zéro donne couverture et délai NA; FAIL et INCONCLUSIVE ferment MOSUM à sa longueur. `AUTO_EVAL_IF_ANY_ADMITTED`, replay petite référence, replay sans événements et `AUTO_RESUME_WITHIN_ENVELOPE` restent `false` sans décision signée. Aucune sensibilité activée. Aucune FPR native. Aucun D4, J4 ou 2020+.

## Budget et signature encore requis

Profil mesuré. BRIDGE 3 cellules, 6 lignes époque/politique, 3,370 s CPU et 3,387 s mur. EXPANDED synthétique 80 cellules-pli dont 10 SPY, 54,081 s CPU et 54,299 s mur. MOSUM synthétique B399 par chemin 0,786 s CPU / 0,790 s mur pour 941, et 1,417 / 1,425 pour 2 495. Pic agrégé 197 881 856 octets. Ces mesures renseignent une enveloppe prévisionnelle et ne réservent aucune ressource native.

Il reste à renseigner le SHA de la table de qualification, les verdicts indépendants par longueur, les plafonds de production chiffrés et les autorisations exactes de spans et de diffusion. La décision scientifique doit lier le `design_id` natif final à son code, son environnement, ses sources et son budget. Choix possibles `GO`, `REVISE` ou `REJECT`, signataire, date et preuve. Aucune signature enregistrée.
