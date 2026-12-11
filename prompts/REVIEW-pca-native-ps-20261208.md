# Revue contradictoire du plan PCA native P v2

État `PLAN_REVIEWED`. Reçu de Phase A `8c6ccc8c-55fc-4c3b-ada1-3b7fee6b7a74`, SHA-256 `d1501b71dc86113e8f1b6af458c163b3d3c6c16eced03c32917576daaecbd556`. Les quatre empreintes du reçu ont été recomputées. Exit 0, `FD9=UNUSED`, modèle `claude-opus-5-5`, outils `Glob,Grep,Read`, coût déclaré USD 1,174221. Les écarts ci-dessous ont été corrigés dans le plan révisé.

| Constat | Preuve et effet | Décision proposée |
|---|---|---|
| `CRITICAL` Admission après rejeu, fenêtre tronquée à l'époque | Reçu §5, §8 T11. En conflit avec P6. Réduit la cohorte selon l'époque et peut déplacer le gel des critères après calcul d'alarmes. | Admission H60 avant PRE_EVAL; traversée documentée, sans raccourcir la fenêtre primaire. Le runner causal ne reçoit ni catalogue ni admission. |
| `IMPORTANT` D2 suggéré comme second univers, t0 inconnu, D3 log non attesté | Reçu §2.3 et §4. START §P4, `RECEIPT-stream-32-d6-A1-draft.md:79-93`, `sp500.py:208-219,693-708` résolvent les trois points. | D3 PC1–PC20 et PC2–PC21 pour un même FIT, t0=1256, 10 plis, log-rendements. Les droits restent indépendants de ces faits. |
| `IMPORTANT` Familiale MOSUM, tie D et dégénérescence | Reçu §3 propose un tri `−D`, qui peut favoriser S ou une autre échelle et ne représente pas D avant S. Une borne nulle peut être propre à un modèle. | Ordre `(-score,u,G,famille)` avec D avant S et blocage `MODEL_DEGENERATE` par design. Le calcul contrôlé garde l'indice 389. |
| `IMPORTANT` Convention PS mensuelle et licence | Reçu §2 confond exception sur chute à un mois et amplitude de phase; R16 applique une autre recette et dépend du suffixe historique. | L'annexe prime pour l'exception de phase explicite, schéma complet des mois et ties, seuils asymétriques en % avec dépassement strict, aucun portage R16. Le choix reste indépendant des dates. |
| `IMPORTANT` Critères non signés pour 12 000 nuls et incohérence rang VI2 | Reçu §10 trop large sans mesure; la règle `nextafter` en GE est partagée avec `historical_rank_threshold`, même si les fenêtres sont différentes. | Effectifs et plafonds inscrits au GO technique, mêmes B et G que la proposition scientifique. Un contrôle brut fait partie de P-T12. CAL conservé 189/151 sur fixtures. |
| `IMPORTANT` Surface proposée à sept modules d'expérience | Reçu §6. Risque de contrats redondants entre plan, YAML, code, tests. | Deux modules scientifiques, un lecteur dédié si la frontière I/O le demande, un outil de qualification, schémas et tests possédés. Aucun changement de noyau ni des fichiers C00/C90. |

## Identités inspectées côté Article B

Commit `a05f0d9c654b6692e626080c298acebc0f0a0b5c`. Empreintes des fichiers source, sans ouverture des entrées R01/R16.

| Chemin relatif | SHA-256 |
|---|---|
| `experiments/R16_regime_census/exp_R16_regime_census_a.py` | `4e8fbbd0c51034e8b1ff98d99b9663de22490dabd184f820a20985deefd84825` |
| `data/reference/R16/Priorite_16_regime_census.py` | `1be83da8396da19a2afa892044a5ef4f82ef45005c4a3249ffec4abe3544c2ca` |
| `docs/DEVIATIONS.md` | `a90aae60439544ad9d566e4caf02ebd0e1c76d766a1b2797ceadd83794b8f881` |

## Révision contradictoire et arbitrages

La mission `332fd8b4-28b9-46f5-a467-70e9c19c2931` a été arrêtée à la limite de 480 s, exit 143, sans résultat final. SHA-256 du reçu `70951c4264197f0b01ff76f041b182025c2a33ee7d91687d020c3e5ce4f9e9f9`. La relance à effort `high`, `ab770fa5-0289-4520-a9a8-bc1a3d7afc97`, exit 0 et SHA-256 du reçu `3fadc3a12f53f115423ed59a0574b9a558300c838a60df51d9fc4a75e8d5c3e3`, a livré ses recalculs et un verdict `REVISE`. Aucun FD9 pris. Les quatre empreintes des deux reçus ont été recomputées.

- B1, B2. Le déséquilibre d'opportunité lié à la prochaine époque est réel. P6 impose une fenêtre primaire H60 entière, y compris si elle traverse une frontière. L'exemple du relecteur garde PRETRIGGERED et reçoit l'alarme à 2790, lag 20, depuis l'onset 2770. Un shadow ne produit pas d'alarme admissible. Les plafonds 2/10 et les dénominateurs qui traversent sont publiés. Aucun changement de cible primaire ou sensibilité activée.
- B3. L'objection de span supposait un préchauffage absent de VI2. `online_masks` L80–98 initialise l'axe 0 et utilise les `min(128,t)` lignes strictement antérieures dans le chemin courant. `score_paths` L486–521 découpe avant cet appel. Le reset et l'absence de lecture embargo sont écrits et testés.
- B4. Le préfixe physique du calendrier historique est nommé, avec cutoff attesté à 5031 et contrôle du seul dernier jour permis. `fstat` est un accès de métadonnée. Aucun recours à la ligne 5031 ou à un calendrier téléchargé.
- B5. Augmentation préenregistrée à n=320 par modèle et longueur, soit 3840 nuls et 192 alternatives. Clopper–Pearson et caractéristiques opératoires définis dans DATING_SPEC_MOSUM. Aucun tirage déjà réalisé.
- C1–C6 et PS. Config renseignée, seed native fixée, conventions de phase et de bord testables, portée limitée de T01, vérification des imports et des deux fichiers de tests, hash limité aux trois agrégats E2 nommés, positions des alternatives et covariance AR fixées.

## Contrôle final

`PLAN_REVIEWED`, job `7442a4d6-bd25-4603-a6ea-058720d06f4f`, SHA-256 du reçu `aad34f211cf8134a07e80ff42e8af0595795639d9b4a3e5fad1f194a0b99373c`, exit 0. Recalcul des quatre empreintes et du manifeste des cinq documents. Claude Opus 5.5 en lecture seule, `FD9=UNUSED`, coût déclaré USD 0,2462672. Aucun défaut de mandat bloquant. Les deux précisions éditoriales demandées sont appliquées au plan et à la configuration, fermeture explicite sous FAIL et appariement par onset croissant. Le plan du GO intègre les arbitrages ci-dessus.
