# Audit DR des cinq NON VERIFIES — NATIVE-MOSUM-20261214

Audit conduit par DR sur les pieces sauvegardees, sans nouvelle soumission, sans lecture des rendements
ni du calendrier. Les cinq points de `review/RECEPTION.md` sont repris un par un. Aucun n'est converti en
PASS par analogie : chacun recoit un verdict explicite et la portee exacte de ce qui a ete etabli.

Pieces utilisees : `production/LOCAL/THRESHOLDS.json` (33afc3b055c66db6...),
`SURROGATE_MAXIMA.npy` (af52810448ca71cb...),
`MOSUM_SCORES.npy` (4405618d70103cbd...),
`SOURCE_READS.json` (d47f726fa4000f24...),
code `pca_native_ps_reference.py`, `pca_native_ps_source.py`, `pca_info_online_native.py`
(empreinte 540279804090b95a1051b2ba93bd1087f2fb81df29124d652e46eaf9fc57d9ab).

## U1 — Projection et scores recalcules depuis les rendements : STRUCTURELLEMENT OUVERT POUR DR

Le mandat interdit a DR l'acces aux rendements ; aucun audit de cette piece n'est possible ici et aucun
contournement n'est autorise. Trois elements reduisent toutefois la portee du doute.
Le noyau `pca_native_ps_reference.py` ne contient aucune entree/sortie fichier : ni `open`, ni `np.load`,
ni `Path` ; il ne peut lire que l'objet `z` qu'on lui passe. La geometrie de lecture est imposee par le
code, pas seulement declaree. Enfin, l'ecart qu'il faudrait pour produire un franchissement est chiffre :
le maximum observe devrait etre multiplie par 1.53 en D et 1.84
en S, soit une inflation uniforme du contraste studentise d'environ 1.24 a
1.36. Une erreur d'arrondi ou d'ordre d'axe ne produit pas cet effet.
Verdict : ouvert, borne et sans effet plausible sur le zero observe.

## U2 — Generation de chaque maximum surrogate : PARTIELLEMENT FERME

Ferme : les deux bornes scellees se reproduisent **exactement au bit** comme element d'indice 389 du tri
croissant : 87.60136742596981 et 41.52762421106277. Le maximum de D sur les surrogates est superieur a son propre
maximum observe, la coherence `D >= S` tient sur les 399 lignes, et le compte de franchissements stricts
reste nul au recalcul.
Ouvert : la generation de chaque maximum depuis z_ref suppose les projections, indisponibles a DR. Le
fichier ne peut donc pas etre regenere. C'est la limite que la reception signalait, inchangee.

## U2b — Constat nouveau, absent de la reception : atomes de maxima

Les maxima surrogates ne sont pas continus. En decimales significatives, 160 valeurs distinctes sur 399
pour D et 120 pour S ; le plus gros atome groupe 28 surrogates (D, 71,78) et 38 surrogates (S, 29,55).
Le seuil tombe **a l'interieur de l'atome terminal** : 9 maxima depassent b_D et 2 lui sont
egaux au bit ; 9 depassent b_S et 1 lui est egal. Les depassements le sont d'environ 1e-12,
c'est-a-dire a l'echelle de l'erreur d'accumulation d'une somme de 2 495 carres.
Consequence : le taux familial empirique de 9/399 = 2.2556% n'est pas resolu par les
donnees. Selon le traitement des excedents non separables, la queue haute se situe entre 2/399 et 28/399,
soit 0,5 % a 7,0 %. Cela ne change rien au verdict du jour — le maximum observe est au percentile
21.8% (D) et 48.1% (S) des maxima surrogates — mais cela interdit de presenter le seuil comme une
calibration fine. Le statut INCONCLUSIVE de la qualification synthetique s'en trouve renforce, pas adouci.
Cause structurelle plausible : un maximum atteint a une date dont le contraste est porte par peu de blocs,
si bien que les retournements qui conservent les signes utiles reproduisent la meme valeur.

## U3 — Correspondance calendrier vers ordinal : SANS OBJET POUR LES STATISTIQUES

Le catalogue est vide (`events: []`, `n_retained: 0`). Aucune conversion indice absolu vers date n'a ete
executee, aucun evenement ne porte de date : le point n'affecte aucun chiffre publie, ni les seuils, ni
les franchissements, ni l'admission, ni la capacite, ni les associations.
Il conserve une portee descriptive : les libelles de periode (2010-02-03 a 2019-12-31) reposent sur le
prefixe calendrier declare, dont le digest ddf034e400a391d7... egale le pin.
Verdict : sans objet pour toute statistique, residuel pour les seuls libelles.

## U4 — Exhaustivite des lectures : PARTIELLEMENT FERME, NIVEAU CODE

Declare contre autorise : 240 etendues de panneau (1 en-tete + 239 colonnes de 30 200 octets)
et 2 etendues de calendrier. La formule d'offset se verifie pour les
239 colonnes : 128 + 8*(j*6738 + 1256), soit 10 176 pour j=0 et 12 839 328 pour j=238. Conforme : oui.
Calendrier conforme : oui. Digest du span egal au pin parent : oui.
Niveau code : `_value_extents` refuse toute etendue dont l'arret depasse 5 031 ; `_bound_file` ouvre par
descripteurs de repertoire en `O_NOFOLLOW`, exige un fichier regulier a un seul lien et rejette `..` ;
`_verify_source` recontrôle l'identite avant et apres chaque etendue ; `_pread_exact` impose la taille.
La lecture hors [0, 5 031) est donc impossible par ce chemin. Ce qui reste ouvert est le niveau systeme :
sans trace exhaustive (strace, auditd), un autre processus ou un contournement du module ne laisserait
aucune trace. Verdict : ferme au niveau du code scelle, ouvert au niveau systeme, definitivement.

## U5 — Execution historique du parent : NON FERMABLE

Aucun audit present ne peut etablir comment le parent a produit ses sorties en decembre 2026. Ce qui est
etabli est plus etroit : 63 fichiers du commit 67d04d6 sont epingles par manifeste, les 70 premieres
alarmes se recalculent depuis les partitions sauvegardees, et les digests cites par ce dossier egalent
ceux du parent. Cela lie ce qui a ete utilise, pas la facon dont cela a ete produit. Limite permanente,
heritee, sans remede dans ce mandat.

## Robustesse du zero, hors des cinq points

Le maximum observe de D vaut 57.1800 contre un seuil de 87.6014 (rapport 0.6527) ; celui de S
22.5686 contre 41.5276 (rapport 0.5435). Par echelle :
- G=21 : D max 57.1800 (rapport 0.6527, 2454 positions), S max 22.5686 (rapport 0.5435)
- G=42 : D max 54.4580 (rapport 0.6217, 2412 positions), S max 20.4039 (rapport 0.4913)
- G=63 : D max 40.8414 (rapport 0.4662, 2370 positions), S max 14.5937 (rapport 0.3514)

Les 14472 combinaisons annoncees se recalculent depuis l'arithmetique des supports, et les masques NaN
(41, 83, 125) coincident exactement avec la garde de bord G <= u <= T-G pour chaque echelle. Le maximum
observe se situe au percentile 21.8% (D) et 48.1% (S) de la distribution des maxima surrogates :
les donnees observees sont **moins extremes qu'une copie a signes aleatoires typique**. Le zero n'est donc
pas tangent, il est franc.

## Ce que cet audit ne fait pas

Il ne ferme aucun des deux points structurels (U1, U5) et ne pretend pas avoir verifie la generation des
maxima. Il ajoute une limite que la reception n'avait pas relevee (U2b) et retire a U3 sa portee
statistique sans la convertir en PASS. Aucune qualification, aucune FPR native, aucun ADD.
