# M03 — P : reproduction sous trace des artefacts scelles

Destinataire : Codex P, UUID `01a26b06-2f2d-78c0-b4f2-a82c014101a4`, worktree `~/JEPA-pca-native-ps-20261208/` en lecture seule.
Request ID : `NATIVE-MOSUM-20261214-M03-P`.
Racines : mandat `~/JEPA-mosum-mandat-20261214/`, execution `~/JEPA-mosum-natif-20261214/`.
Lire `01_GO_CHERCHEUR.md`, `02_PROTOCOLE_COMMUN.md`, `REFERENCE_PINS.json`, `authority/GO_EFFECTIVE.json`,
`authority/AMENDMENT_02_ADOPTED.json` et `authority/AMENDMENT_REQUEST_02.md`. La presente mission est une
**reproduction**, pas une nouvelle experience.

## 0. Preflight

Budget 90 000 000 us, dont 15 000 000 reserves a la cloture ; verrou FD9 canonique ; mesure arborescente.
Verifier le decompte (37 consommees, C2 = 43, quatre places officielles intactes), la reservation et
l'absence de conflit. Si un recu `reproduction/RUN_RECEIPT.json` existe deja : le retourner sans recalcul.
Aucun retry de production. Aucun delegue, aucun appel modele.

## 1. Ce qui doit etre reproduit, et contre quoi

Les artefacts scelles du 2026-12-14 restent la reference. Vous ne produisez aucun resultat nouveau :
vous re-executez et vous comparez. Digests de reference :

- span panneau : `a6374aefd109aac63eb7a66f7ea0af116f2e36f64e892fc61c73c2c850485975`
- base REF : `0017bc5a126be74a249622ebe9560120c2db524284a2dd0527eaa56413cf38b9`
- projection : `9a5fc95a0079f6a2703092d79fc8fa9adfa04930298a499ca47f3d69346a2a63`
- scores : `4405618d70103cbd8f6983d9e9a66a09f3a0fc6e31c8f65df577417e77b77795`
- maxima surrogates : `af52810448ca71cb29be0f7367f1f865afeca800292e60864a3260d7d4d9326c`
- catalogue : `dfc40d604301de8bd73558b2bcf8dbe696dfef13fa824b09e8c36f8c4e53a1b9`
- bornes : D = `87.60136742596981`, S = `41.52762421106277`

## 2. Relecture bornee, une seule fois

Meme span autorise qu'en M01 : `ret_wide.npy` [1256,5031) par `read_panel`, `dates.npy` [0,5031) par
`read_calendar_prefix`, en-tete compris, cutoff 5031, memes digests d'en-tete, memes identites de fichier.
Aucune autre lecture de donnees. Recalculer le digest du span et le comparer a la reference. Si le digest
du span diverge : `BLOCKED_SOURCE`, arret avant tout calcul.

## 3. Reproduction

Refitter la base sur REF [1256,2006) avec `fit_pca` inchange, projeter le catalogue sur les axes (1,21)
avec `project_pca`, puis appeler une seule fois `date_mean_mosum` avec la section `reference` v2 et la
graine `np.random.SeedSequence(2026120902, spawn_key=(1,2495,0))`. Memes parametres, aucun reglage.
Comparer, pour chaque artefact, egalite au bit ou non et ecart absolu maximal. Ne rien ajuster : une
divergence se declare, elle ne se corrige pas.

## 4. Trace systeme

Executer la reproduction sous `strace` 6.12 avec suivi des descendants et affichage des chemins de
descripteurs, par exemple :

    strace -f -qq -y -e trace=openat,open,pread64 -o reproduction/TRACE_OPEN.txt -- <commande de reproduction>

Exigences de validite, verifiees apres coup par vous :
- la trace contient les 240 lectures positionnees de 30 200 octets sur `ret_wide.npy` et les 2 sur `dates.npy` ;
- sinon la trace est `TRACE_INVALID` et ne prouve rien : le dire, ne pas conclure a l'absence de lecture ;
- classer tous les chemins ouverts : donnees autorisees, stdlib, site-packages, `/proc`, `/sys`, `/dev`, outil ;
- signaler tout chemin ouvert hors de ces classes, et tout chemin correspondant a `eurofidai`, `d4_`, `spy`,
  prix ou fichier posterieur a 2019, qui doivent etre absents.
Fournir le decompte par classe, le SHA de la trace et sa taille.

## 5. Sorties, dans `~/JEPA-mosum-natif-20261214/reproduction/` uniquement

`REPRODUCTION.json` (par artefact : digest recalcule, digest scelle, egalite au bit, ecart maximal, verdict),
`Z_REF.sha256` (digest de la projection seule, aucune valeur), `TRACE_OPEN.txt` et son SHA,
`PROTOCOL_REPRO.json`, `SOURCE_READS_REPRO.json`, `RUN_RECEIPT.json`, `SHA256SUMS.txt`,
`RESULTS_REPRODUCTION.md` commencant par le statut technique.

Interdit : ecrire dans `production/`, `review/`, `meeting/`, `state/` ou ailleurs ; modifier un scelle ;
produire un catalogue alternatif, une date, un seuil ou une sensibilite. Verifier les digests des repertoires
scelles avant et apres et montrer leur invariance.

## 6. Etats et recu terminal

`COMPLETE_REPRODUCED` si tout coincide au bit et si la trace est valide ; `COMPLETE_DIVERGENT` si un artefact
diverge (documenter sans corriger) ; `PARTIAL` si une phase est scellee et une autre non ; `BLOCKED_*` ou
`FAILED_*` selon la cause. Le recu donne : cout arborescent mesure, plafond, provisions distinctes, codes de
sortie, SHA des pieces, invariance des scelles, FD9 libere, absence de jobs, compte de soumissions et slot C
restant. Ne pas dispatcher C : c'est DR qui le fait, une seule fois.
