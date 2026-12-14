# Cloture des amendements 02 et 03 — NATIVE-MOSUM-20261214

Statut scientifique inchange : EXPLORATORY_NATIVE_MOSUM_UNQUALIFIED_REFERENCE.

## Resultat

La reproduction demandee a abouti. Huit empreintes sur huit concordent au bit, ecart absolu maximal 0,0 :
span du panneau, base REF, projection, scores, maxima surrogates, les deux bornes et le catalogue.
Le verdict de reception est `REPRODUCTION_CONFIRMED`, cinq controles sur cinq en PASS.

La trace systeme de l'execution reproduite contient 239 lectures de 30 200 octets et un en-tete de 128
sur `ret_wide.npy`, deux lectures sur `dates.npy`, aucun chemin de donnee EUROFIDAI et aucun chemin
interdit. Les pieces scellees sont invariantes.

Le `TRACE_INVALID` rendu par M03 venait de mon propre mandat, qui exigeait « 240 lectures de 30 200
octets » : 240 est le nombre d'appels, pas de lectures de valeur. Le critere corrige, applique par C,
donne PASS. Defaut de mandat, pas de trace.

## Etat final des cinq NON VERIFIES

| Point | Etat |
|---|---|
| U1 projection et scores depuis les rendements | ferme, reproduction au bit |
| U2 generation des maxima surrogates | ferme, reproduction au bit |
| U3 calendrier vers ordinal | sans objet, catalogue vide |
| U4 exhaustivite des lectures | ferme pour l'execution tracee de M03 ; M01 non retrace |
| U5 execution historique du parent | non fermable |

## Incidents

M04 s'est interrompu sur quota epuise, sans livrable. L'appel reste compte et n'est pas rembourse :
c'est ce qui a conduit a l'amendement 03 et a une seule soumission de plus. M04-C-BIS a livre.

## Comptage et budget

34 -> 41 (campagne 01) -> 43 (amendement 02) -> 44 (amendement 03). Consomme 40, reserve officielle 4,
somme 44, marge nulle. Aucun echec d'appel, une interruption comptee.

CPU des amendements : 14062616 us, dont 3703188 mesures pour M03, 5000000 de provision pour sa
preparation, 195275 pour l'appel interrompu, 2134672 measures pour M04-C-BIS, 3029481 pour DR.
Solde apres : 1311975934 us. Registre officiel FD9 toujours non ecrit.
