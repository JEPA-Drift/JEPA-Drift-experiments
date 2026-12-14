# Demande d'amendement 02 — NATIVE-MOSUM-20261214

Emise par DR a la demande du chercheur, 2026-12-14T05:57:56Z. Non effective sans adoption explicite.
Note d'horodatage : horodatage redige a 06:05Z puis 06:08Z alors que l'horloge systeme indiquait 05:57:56Z et 05:58:38Z; corrige sur les mtimes reels avant tout dispatch; aucune autre modification.

Elle n'annule ni ne reecrit l'amendement 01 : elle ouvre deux soumissions supplementaires bornees.

## 1. Pourquoi une demande est necessaire

L'amendement 01 a conduit a C1 = 41. Apres la campagne, 37 soumissions sont consommees et quatre places
officielles restent reservees : 37 + 4 = 41. La marge est nulle. Tout nouvel envoi franchit le plafond
et exige une decision ecrite du chercheur. Aucun envoi n'a eu lieu depuis.

## 2. Ce que l'audit DR laisse ouvert

Sur les cinq NON VERIFIES de la reception M02 :

- U1, projection et scores depuis les rendements : ouvert, DR n'a pas le droit de lire les rendements.
- U2, generation des maxima surrogates : borne au rang 389 reproduite au bit, mais la generation elle-meme
  n'est pas reproductible sans z_ref, qui n'a pas ete conserve.
- U3, calendrier vers ordinal : sans objet pour toute statistique.
- U4, exhaustivite des lectures : ferme au niveau du code, ouvert au niveau systeme faute de trace.
- U5, execution historique du parent : non fermable, definitivement.

Deux points sur cinq sont donc fermables par une seule relecture bornee du panneau, dans les memes
conditions scellees. Un troisieme le devient pour la nouvelle execution si elle est tracee.

## 3. Mission demandee — M03-P, reproduction sous trace

Destinataire : Codex P, UUID 01a26b06-2f2d-78c0-b4f2-a82c014101a4, worktree ~/JEPA-pca-native-ps-20261208.
Request ID : NATIVE-MOSUM-20261214-M03-P. Ecritures limitees a ~/JEPA-mosum-natif-20261214/reproduction/.

Objet : reproduire a l'identique, sous trace systeme exhaustive, les artefacts deja scelles, sans produire
aucun resultat scientifique nouveau.

1. Relire le panneau borne [1256,5031) et le calendrier [0,5031) par les memes lecteurs, meme geometrie,
   memes digests d'en-tete, meme cutoff 5031. Recalculer le digest du span et le comparer a
   a6374aefd109aac63eb7a66f7ea0af116f2e36f64e892fc61c73c2c850485975. Aucune autre lecture.
2. Refitter la base sur REF [1256,2006) avec la meme fonction, projeter le catalogue sur les axes (1,21),
   et comparer : digest de projection contre 9a5fc95a0079f6a2703092d79fc8fa9adfa04930298a499ca47f3d69346a2a63,
   base contre 0017bc5a126be74a249622ebe9560120c2db524284a2dd0527eaa56413cf38b9.
3. Rappeler le noyau une fois, graine SeedSequence(2026120902, spawn_key=(1,2495,0)), memes parametres,
   et comparer au bit : MOSUM_SCORES.npy, SURROGATE_MAXIMA.npy, les deux bornes, le catalogue.
4. Ecrire reproduction/REPRODUCTION.json : par artefact, digest recalcule, digest scelle, egalite au bit
   ou non, ecart absolu maximal, et verdict. Ecrire reproduction/Z_REF.sha256 : digest de z_ref seulement,
   sans aucune valeur, pour rendre l'identite de projection verifiable sans nouvelle lecture.
5. Executer l'ensemble sous strace 6.12, trace limitee aux appels openat, open et pread64, avec suivi des
   descendants, sortie dans reproduction/TRACE_OPEN.txt et son SHA. Fournir le decompte de chemins ouverts
   et la liste des chemins hors du repertoire de donnees autorise, qui doit etre vide ou expliquee.
6. Ne modifier aucun fichier de production/, review/, meeting/, state/ ni aucun scelle. Verifier leurs
   digests avant et apres. En cas de divergence au bit : ne rien ajuster, declarer FAILED_DIVERGENCE,
   documenter l'ecart et s'arreter. Une reproduction qui diverge est un resultat, pas un incident a corriger.

## 4. Mission demandee — M04-C, reception de la reproduction

Destinataire : Codex C, UUID 01a26871-0711-7d03-8fdb-94ddb7777718, worktree ~/JEPA-Drift-experiments.
Request ID : NATIVE-MOSUM-20261214-M04-C. Ecritures limitees a ~/JEPA-mosum-natif-20261214/review2/.

Verifier, sur les seules sorties sauvegardees : la conformite des digests recalcules, l'egalite au bit
revendiquee, l'absence de chemin ouvert hors autorisation dans la trace, l'invariance des scelles, le
cout mesure, et le fait que M03 n'a produit aucune sortie scientifique nouvelle. Produire review2/REPORT.md
et review2/CHECKS.csv avec statuts PASS, FAIL, UNVERIFIED, NOT_APPLICABLE. Mettre a jour la portee des
cinq NON VERIFIES sans convertir U5 en PASS.

## 5. Conditions administratives demandees

- Option A, recommandee : m' = 2, C2 = max(41, 37 + 4 + 2) = 43. Deux soumissions, quatre reserves intactes.
- Option B : m' = 1, C2 = max(41, 37 + 4 + 1) = 42, M03 seule, DR verifie les sorties texte de M03,
  sans reception independante.
- Enveloppe CPU : 140 000 000 us preleves sur le solde de 1 326 038 550 us, soit 90 000 000 pour P,
  30 000 000 pour C, 20 000 000 pour DR. Solde apres reservation complete : 1 186 038 550 us.
  Aucune addition de credit, aucune regularisation retroactive, registre officiel FD9 non ecrit.
- Autorisation scientifique : relecture bornee du meme span, une fois, dans le seul but de reproduire des
  artefacts deja scelles. Aucune nouvelle injection, aucun nouveau seuil, aucun nouveau catalogue, aucune
  nouvelle date. La qualification historique reste 10 PASS / 2 INCONCLUSIVE. Le pipeline officiel reste
  BLOCKED_CONTRACT_INCOMPATIBILITY. Aucune publication Git.

## 6. Ce que cet amendement ne fait pas

Il ne ferme pas U5, qui ne se ferme pas. Il ne retrace pas l'execution du 2026-12-14 : U4 ne sera ferme
que pour la nouvelle execution. Il ne change pas le statut scientifique du dossier, qui reste
EXPLORATORY_NATIVE_MOSUM_UNQUALIFIED_REFERENCE. Il ne consomme aucune des quatre places officielles.
Il ne vaut pas validation du pipeline officiel.

## 7. Risque assume

Si la reproduction diverge au bit, le zero du catalogue devient suspect et le dossier doit etre repris.
C'est l'issue informative, pas un echec de la mission : elle renseigne davantage qu'une absence de controle.

## 8. Texte d'adoption, si le chercheur choisit l'option A

> J'adopte l'amendement AMENDMENT-NATIVE-MOSUM-20261214-02, option A. J'autorise M03-P puis M04-C,
> m' = 2, plafond de soumissions porte a C2 = 43, quatre places officielles reservees intactes.
> J'autorise la relecture bornee de ret_wide.npy [1256,5031) et dates.npy [0,5031) par M03, une fois,
> aux seules fins de reproduction des artefacts scelles, sous trace strace. Enveloppe CPU 140 000 000 us
> preleves sur le solde existant. Statut scientifique inchange, pipeline officiel inchange, aucune
> publication. Applique le mandat par l'intermediaire de DR.
