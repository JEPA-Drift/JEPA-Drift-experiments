# M04-C-BIS — C : reception de la reproduction (mandat court, tolerance a l'arret)

Destinataire : Codex C, UUID `01a26871-0711-7d03-8fdb-94ddb7777718`.
Request ID : `NATIVE-MOSUM-20261214-M04-C-BIS`. Tous les artefacts existent deja : ne rien recalculer,
ne relire aucune donnee, n'appeler ni noyau, ni moniteur, ni FIT. Ecrire uniquement dans
`~/JEPA-mosum-natif-20261214/review2/`.

## Premiere action, avant toute analyse

Ecrire immediatement `review2/RECEIPT.json` avec `{"status": "IN_PROGRESS"}`. Si la mission s'interrompt,
ce fichier atteste l'etat. Le remplacer a la fin par le statut terminal.

## Cinq controles, dans `review2/CHECKS.csv`

Colonnes : check_id, status (PASS/FAIL/UNVERIFIED/NOT_APPLICABLE), evidence, reason.

1. `DIGESTS` : pour chaque artefact de `reproduction/REPRODUCTION.json`, verifier que `recomputed_sha256`
   egale `sealed_sha256`, et que `sealed_sha256` egale le digest du fichier scelle quand il en existe un
   (`production/LOCAL/MOSUM_SCORES.npy`, `SURROGATE_MAXIMA.npy`, `CATALOGUE.json`). Verifier aussi que
   `Z_REF.sha256` egale le digest de projection scelle.
2. `TRACE_COUNTS` : `reproduction/TRACE_AUDIT.json` doit donner 239 lectures de 30 200 octets plus 1 en-tete
   de 128 sur `ret_wide.npy`, et 2 lectures sur `dates.npy` (128 puis 40 248). Verifier ces valeurs par
   `grep` sur `TRACE_OPEN.txt`, pas sur la seule parole de P.
3. `TRACE_PATHS` : aucun chemin sous `data/raw/eurofidai/` ni `data/derived/d4_eurofidai/` ; aucun fichier
   de donnees ouvert hors `{ret_wide.npy, dates.npy}` et hors des pieces scellees comparees. Un `.py` du
   depot dont le nom contient `eurofidai` n'est pas une violation : le critere porte sur la classe de
   chemin et l'extension, pas sur une sous-chaine.
4. `INVARIANCE` : `reproduction/SEALED_INVARIANCE.json` doit montrer `before_sha256 == after_sha256` et
   `changed_paths` vide pour `production`, `review`, `meeting`.
5. `PORTEE` : verifier que M03 n'a produit ni catalogue alternatif, ni date, ni seuil, ni sensibilite.

## Verdict

`reproduction/RUN_RECEIPT.json` porte `trace_status: TRACE_INVALID` avec `literal_request_criteria: false`
parce que le mandat M03 exigeait « 240 lectures de 30 200 octets », chiffre errone : 240 est le nombre
d'appels, non de lectures de valeur. Reevaluer avec le critere ci-dessus et consigner l'ecart. Ne pas
accepter le verdict de P par deference, ne pas le renverser par principe.

## Sorties

`review2/CHECKS.csv`, `review2/REPORT.md` (10 lignes maximum, en francais), et `review2/RECEIPT.json`
reecrit avec `status` = `REPRODUCTION_CONFIRMED`, `REPRODUCTION_CONTRADICTED` ou `DOCUMENTARY_BLOCKED`,
le cout mesure, et la portee mise a jour des cinq NON VERIFIES : U1 et U2 selon le resultat, U4 pour la
seule execution reproduite, U3 sans objet, U5 non fermable. Plafond 25 000 000 us, verrou FD9.
Aucune publication, aucun push.
