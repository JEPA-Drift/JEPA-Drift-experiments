# Correctif de maintenance de la qualification post-fast-forward

## Décision GO intégrée

Base `5357e701b683694c2a06b16717593b6efe0ca8aa`, branche isolée `fix/post-ff-main-check`. Le chercheur autorise le correctif des outils et des tests associés, puis un commit local anonymisé. Les worktrees existants, les données, les cinq publications PCA et les scellés historiques sont préservés. L’intégration et le push attendent une autorisation séparée.

Le chercheur a accepté le diagnostic et les résultats ciblés. Il autorise `make check` intégral, y compris les contrôles d’intégrité D1–D3 en lecture seule et la reconstruction D3 en mémoire. Les deux groupes pytest utilisent des répertoires temporaires externes distincts. EUROFIDAI reste hors des montages de test. L’autorisation ne comprend aucun nouveau calcul expérimental Stream 32.

## Constats à la base

Les deux `make check` sur `main` ont reproduit les quatre échecs suivants. Les chemins ci-dessous sont relatifs à la racine du checkout qui importe les modules.

| Test | Cause |
| --- | --- |
| `test_dual_fences_and_positioned_syscalls` | `fixture_expected()` ouvre le `pre_eval_input.json` absent sous `main`. |
| `test_backend_and_mini_r_witness` | `verify_backend()` ouvre le `criticals.csv` absent sous `main`. |
| `test_scoped_chain_resumes_and_publishes` | Le même `fixture_expected()` échoue avant le lancement de la chaîne. |
| `test_vi2_native_configuration_refused_before_admission` | `verify_tree` exige `stream-32-native` et `059a571d416f4f5f2780767e8f7b4da5ca30dc16`. La garde retourne `78` avec `stderr` vide. Le test exige `VI2_AUTHORITY_REFUSED`. |

| Artefact absent sous `main` | SHA-256 vérifié dans le worktree historique `JEPA-stream-32-native` |
| --- | --- |
| `logs/stream-32-native/a2/b11-qualification.cAcrc8AQ/pre_eval_input.json` | `c5e374855f7fbc4f9962b6f52e39a35793d7d309749335df3283d0ed785c5f87` |
| `logs/stream-32-native/a2/r22-d-1a-b9754f64-a020-4884-b097-b99cef98436f/output/criticals.csv` | `d195f8e01a45bf5fa3fc9e7d9ff4298d85c9a6639dd802c35af261f036b989f3` |

## Exécution

- [x] Reproduire les quatre échecs sur la base isolée sous FD9.
- [x] Émettre le diagnostic VI2 au refus de la garde de checkout. Maintenir les contrôles historiques de branche, de SHA et d’autorité signée avant toute exécution autorisée.
- [x] Rendre autonomes les tests de production avec des entrées synthétiques et des empreintes contrôlées. Conserver les contrôles du lecteur positionné, du catalogue, de l’admission, des montages, des reprises et de l’intégrité de publication. Les artefacts privés historiques restent dans leurs emplacements.
- [x] Exécuter le GREEN ciblé, vérifier le diff et les invariants de préservation, puis lancer la réindexation AST `--diff` et `make prompts-check` dans le worktree isolé. Conserver les preuves d’exécution hors du dépôt et du `--basetemp`.
- [x] Exécuter `make check` intégral après clarification de la portée de l’interdiction D3. La reconstruction D3 en mémoire est passée. Les deux groupes ont respectivement 37 réussites et 3 523 réussites avec 71 skips documentés. La commande a retourné `0`.
- Rédiger le wrapup, réindexer et vérifier le registre avant le commit local. Le commit reste sur la branche isolée en attente de l’autorisation d’intégration.
