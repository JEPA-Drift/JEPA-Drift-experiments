# M04 — C : reception de la reproduction, sans relancer le noyau

Destinataire : Codex C, UUID `01a26871-0711-7d03-8fdb-94ddb7777718`, worktree `~/JEPA-Drift-experiments/` en lecture seule.
Request ID : `NATIVE-MOSUM-20261214-M04-C`. Apres recu terminal M03 seulement.
Lire `authority/GO_EFFECTIVE.json`, `authority/AMENDMENT_02_ADOPTED.json`, `authority/AMENDMENT_REQUEST_02.md`,
`review/RECEPTION.md`, `review/RECEIPT.json`, `state/DR_AUDIT_UNVERIFIED.md` et les sorties de `reproduction/`.

Plafond 30 000 000 us, verrou FD9 canonique, mesure arborescente. Aucune lecture des rendements ni du
calendrier, aucun appel au noyau, aux surrogates ou a un moniteur, aucun FIT. Ecrire uniquement dans
`~/JEPA-mosum-natif-20261214/review2/`. Si `review2/RECEIPT.json` existe, le retourner sans refaire.

## Controles

1. Preflight : decompte (37 avant M03, 38 apres, C2 = 43), reservation, slot, recu terminal M03.
2. Digests : recalculer les SHA de `reproduction/` et les comparer a son manifeste ; verifier que chaque
   digest recalcule par M03 egale le digest scelle correspondant, et que l'egalite au bit revendiquee porte
   sur les octets et non sur un arrondi.
3. Trace : verifier la presence des 240 + 2 lectures positionnees attendues, la coherence des tailles et
   offsets avec la geometrie autorisee, l'absence de chemin interdit, et la classification des chemins.
   Une trace vide ou muette sur ces lectures est `UNVERIFIED`, jamais un PASS par defaut.
4. Invariance : `production/`, `review/`, `meeting/`, `state/` inchanges pendant M03 (comparer aux manifestes).
5. Portee scientifique : M03 n'a produit ni catalogue, ni date, ni seuil, ni sensibilite. Le verifier dans
   ses sorties et non sur sa parole.
6. Mettre a jour, sans les convertir en PASS : U1 et U2 selon le resultat, U4 pour la seule execution
   reproduite, U3 sans objet, U5 toujours non fermable.

## Sorties

`review2/REPORT.md`, `review2/CHECKS.csv` (statuts PASS, FAIL, UNVERIFIED, NOT_APPLICABLE), `review2/RECEIPT.json`.
Statut terminal `REPRODUCTION_CONFIRMED`, `REPRODUCTION_CONTRADICTED` ou `DOCUMENTARY_BLOCKED`. Cout mesure,
plafond, FD9 libere, slot restant, places officielles intactes. Aucune publication, aucun push, aucune
troisieme revue.

## Critere de verdict sur la trace, corrige par DR avant dispatch

Verifie a la source : `jepadrift/data_loader/eurofidai.py` n'execute aucune entree/sortie au niveau module ;
ses seules ouvertures sont dans `_sha256` et `_update_manifest`, non appelees a l'import. L'ouverture de ce
fichier est un import de code, pas une lecture de donnees.

Le critere n'est donc pas une recherche de sous-chaine mais une classification de chemin :
1. zero chemin sous `data/raw/eurofidai/` ni `data/derived/d4_eurofidai/` ;
2. l'ensemble des fichiers de donnees ouverts egale `{ret_wide.npy, dates.npy}` plus les fichiers ecrits par
   la mission dans `reproduction/` ;
3. tout autre fichier de donnees ouvert est liste et justifie individuellement ;
4. comptes exacts attendus : `ret_wide.npy` 239 lectures de 30 200 octets plus 1 en-tete de 128 octets ;
   `dates.npy` 1 en-tete de 128 octets plus 1 lecture de 40 248 octets. La formulation de M03, « 240
   lectures de 30 200 octets », etait erronee : 240 est le nombre d'appels, pas de lectures de valeur ;
5. un `.py` du depot dont le nom contient `eurofidai` n'est pas une violation.

Point de vigilance supplementaire : l'import de `eurofidai.py` force `OMP_NUM_THREADS`,
`MKL_NUM_THREADS`, `OPENBLAS_NUM_THREADS` a 1 et `MKL_CBWR` a COMPATIBLE au chargement. Tout controle
d'environnement doit etre fait avant cet import, sinon il est tautologique. Verifier que le protocole de
M03 respecte cet ordre ; si le controle est posterieur, le declarer `UNVERIFIED` et non `PASS`.

Si M03 a prononce un verdict de trace, ne pas l'accepter par deference : le reevaluer avec le critere
ci-dessus et consigner l'ecart.
