# Demande de GO pilote JEPA gaussien

**`PROPOSED_NOT_GRANTED` · `AWAITING_SCIENTIFIC_GO`**  
Décision proposée au chercheur pour un pilote synthétique N=239. Le registre C00 conserve `scientific_go_j: null` et `J_real_inputs: false`. [Reçu technique](../logs/jepa_gaussian/READY_FOR_JEPA_GO.md)

## Identité figée

| Élément | Identifiant ou SHA-256 |
|---|---|
| Branche | `stream-jepa-gaussian-20261208` |
| Base et HEAD | `754a14c37831f7ef380fe45fd7506236e5fb60ab` |
| Mandat START | `2fbabd9a4894f34161ce4fda01fb319d07bbb4d1a9c460eaca9e694eaebff07c` |
| Spécification J0–J11 | `74fe8adceca6574b599297fc1f65e0fee544f3a84644b091317f6e1b4517ee78` |
| Plan J01 | `61b34d9c44fd28e3a5928b2458689ef4b3b19c6fca3702b37a8726bc4e3bc9d2` |
| Config B4 | `98eb4d8e15a043187a0fcaa6ae6ecc599524349f7f31f2b9419d1836b6ba452a` |
| Code et imports transitifs, 46 fichiers | `ce17a8adad411cb67d0be4529be88cdd72bcf9baf7487fa31a32c6caa29434fb` |
| Environnement CPU | `8264c9ee760430070ac6885b64ad92d4b85d3c0afe51837cdd29e373427cb3d1` |
| `design_id` | `9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba` |
| [Descripteur canonique](../logs/jepa_gaussian/J02-B4c-pilot.descriptor.json) | `c604fe99fbac5260e92d90898ec6571990ec4e6a63b510ec3c91ac4cf845360a` |
| Registre des 1 372 clés de seed | `f968e269d8ba230c9341532cbfaf07de89961545f6c15b6ccfb52e784411f077` |
| [Reçu C00 de W_C](../../JEPA-Drift-experiments/logs/.jepa-coordination-20261209/jobs/21743dd7-f4e5-4ee7-acfe-c33167f12257/job.receipt.json) | `3b104bf3804bb17bc3fa95402d95d59cd68fbf12bd9b6d91e676fa3d5e112262` |
| [Reçu du profil N=239](../logs/jepa_gaussian/qualification.93Vq6tCH/job.receipt.json) | `857e6adb8b9b676557cc1cadd5885d81e137347aee2b69fba6bb794ad550b004` |
| [Reçu consolidé](../logs/jepa_gaussian/qualification.VUgCrxja/job.receipt.json) | `49693caf5e88496a80df236d9cf628e53d11e34d55a78e57cbb9bbdf1da31cbe` |
| [Profil à lier au budget](../logs/jepa_gaussian/resource_profile.json) | `0c9340d692223dafbb09d86ac87885278d4527975bf6022771a78ee53f6efaae` |

## Périmètre du pilote

- Observations gaussiennes i.i.d. de dimension 239, cadre spectral issu de `pca_info_online.population_frame` et de `configs/pca_info_online.yaml`. Périmètre limité aux données générées. Racine PRNG `2026120902`, espace `0x4A455041`, fit primaire `0`, seed réseau `1`. Le contrôle diagnostique sans couplage a ses propres poids et clés. Il y a un seul fit pour les comparaisons de détection.
- Encodeur ID4, latent `d=8`, facteur calculé sur les visibles pour le contexte et la cible EMA. Lots cibles de 64 jours répartis en 8 lots de 63 et 8 de 62. Maximum 200 époques par bras, patience 10. Ajuster le réseau, le prétraitement et les comparateurs sur REP_TRAIN. L'époque est choisie par la seule perte prétexte de REP_VALID. Geler les poids, puis ajuster le centrage et l'échelle sur READOUT_FIT. DEV est diagnostique. CAL fixe les seuils, HOLD les contrôle, ALT suit la règle d'ouverture.

| Rôle | Effectif |
|---|---:|
| REP_TRAIN | 1 000 observations |
| REP_VALID | 500 observations |
| READOUT_FIT | 1 000 observations |
| DEV_NULL | 200 trajectoires |
| DEV_ALT | 20 par famille, 80 au total |
| CAL | 199 trajectoires |
| HOLD_NULL | 399 trajectoires |
| ALT | 50 par famille, 200 au total |

Les sept cellules partagent les mêmes trajectoires et les mêmes `Delta`. Les supports de population et les paramètres oracle restent réservés au générateur et aux diagnostics. Injection permanente dans l'espace des rendements à `tau=1`, horizon `H=250`, `I_X=0.25` nat par observation.

| Famille | Support de population |
|---|---|
| `F0_ISOTROPIC_RESIDUAL` | PC2–PC21, direction uniforme sur la sphère |
| `F1_TAIL_RESIDUAL` | PC18–PC21, quatre signes indépendants |
| `F2_STRUCTURED_RESIDUAL` | PC3, PC9, PC17, PC21, quatre signes indépendants |
| `F_HEAD_RESIDUAL` | PC2–PC5, quatre signes indépendants |

Cellules `JEPA_ODD8_FULL`, `JEPA_ODD8_INFO`, `PCA_COMMON8_FULL`, `PCA_COMMON8_INFO`, `RANDOM_RES8_FULL`, `PCA_HIST20_INFO`, `PCA_HIST20_FULL`.

## Estimands et règles d'arrêt

- Même prior par coordonnée `s²=0.0034068772765664954`, passé strict pour INFO avec `W=128` et `gamma=504`. Calibration empirique par cellule à `alpha=0.05`, rang supérieur `r=9` sur 199 maxima, index croissant 189 en base zéro, seuil `nextafter(b,+inf)` et alarme `GE`.
- Lire FPR à H, bornes unilatérales Clopper–Pearson à 95 %, discordances et contrastes appariés, RMST à H et taux de détection par famille. Une alarme à 250 compte comme détection et contribue 250 à la RMST. HOLD valide à 15 alarmes ou moins sur 399, échoue à partir de 33 et reste inconclusif entre les deux. À FPR conditionnelle fixée à 0,05, les probabilités par cellule sont 0,1525091 pour la validation et 0,0036285 pour l'échec. Les cellules partagent les trajectoires. Les résultats restent descriptifs, conditionnels au fit et à sa calibration. Un état `NULL_INCONCLUSIVE` permet la lecture descriptive prévue.
- Colonnes de readout finies, écart-type empirique `ddof=1` strictement supérieur à `1e-8` et d'au moins `1e-4` du plus grand. Rang complet sur scores centrés et standardisés, singularités comptées au-dessus de `1e-6 × sigma_max`. `RankMe < 4` est descriptif. Parité à `1e-6` absolu. Invariance des lots d'inférence `atol=1e-6`, `rtol=1e-5`. Écart maximal mesuré `3.5762786865234375e-7`.
- Arrêt sur dégénérescence, extraction non finie, défaut d'intégrité ou épuisement du budget. `ALLOW_DESCRIPTIVE_ALT_ON_NULL_FAILED=false`. `NULL_FAILED` ferme ALT. Les contrôles constant, ID4 seul, ridge et sans couplage sont diagnostiques. Toute campagne multi-fits, donnée financière, label PS, variante Student-t7 ou modification du design exige une autorisation distincte.

## Enveloppe soumise à décision

Profil N=239 sous Torch 2.14.1 CPU, Python 3.12.9, un CPU, `cuda: false`. Le profil a mesuré 4 000 vues-jours en 64 appels contexte. Deux vues d'une trajectoire de 250 jours ont coûté 3,577287 s CPU et 3,592930 s murales. Génération, deux vues, readouts et sept scans ont coûté 3,631095 s CPU et 3,647248 s murales. Les deux vues des 1 000 jours READOUT_FIT ont coûté 14,066190 s CPU et 14,124416 s murales. Une époque avec validation et contrôles a coûté 44,463977 s CPU et 44,653641 s murales. Pic RSS du processus de 1 882 570 752 octets et espace de travail mesuré de 2 674 688 octets.

Le pilote projette `1 078 × 250 × 2 = 539 000` vues-jours de trajectoires, auxquelles s'ajoutent 2 000 vues-jours de READOUT_FIT, soit **541 000 vues-jours et 8 656 appels contexte**. La projection inclut les deux bras d'apprentissage et les coûts de scan, d'archive et d'export. Les plafonds de temps CPU, de temps mural, de RAM et de disque sont arrondis au supérieur après marge de 50 %.

| Ressource | Projection | Plafond |
|---|---:|---:|
| CPU (s) | 17 470,268515 | **26 206** |
| Temps mural (s) | 17 544,755743 | 26 318 |
| RAM (octets) | 1 886 323 936 | 2 829 485 904 |
| Disque (octets) | 8 705 079,168 | 13 057 619 |
| Jobs CPU | 1 | 1 |
| GPU | 0 | 0 |

Exécution sous le verrou canonique `FD 9` et environnement partagé gelé. `AUTO_RESUME_WITHIN_ENVELOPE` est proposé pour les partitions manquantes, avec mêmes empreintes et seeds, mêmes poids scellés et budget résiduel positif. C00 conserve les empreintes des phases originales pour vérifier toute reprise, car une réécriture manuelle suivie d'un nouveau scellement pourrait contourner une nouvelle vérification de HOLD. C00 contrôle la preuve du chercheur et inscrit les octets exacts du GO canonique dans le registre en lecture seule pour le lanceur du pilote.

## Décision du chercheur

Décision actuelle `PROPOSED_NOT_GRANTED`. Choix du chercheur `GO` / `REVISE` / `REJECT`. Signataire, date et preuve d'approbation du `design_id` à renseigner par le chercheur. En cas de GO, C00 enregistre `{design_id, sha256}` dans `data_permissions.scientific_go_j`. Le canevas ci-dessous fixe les champs à signer, sous forme JSON canonique avec une fin de ligne lors de la signature.

```json
{
  "alt_on_null_failed": false,
  "budget": {
    "cpu_jobs": 1,
    "cpu_seconds": 26206,
    "disk_bytes": 13057619,
    "gpus": 0,
    "profile_sha256": "0c9340d692223dafbb09d86ac87885278d4527975bf6022771a78ee53f6efaae",
    "ram_bytes": 2829485904,
    "wall_seconds": 26318
  },
  "config_sha256": "98eb4d8e15a043187a0fcaa6ae6ecc599524349f7f31f2b9419d1836b6ba452a",
  "date": null,
  "decision": "PROPOSED_NOT_GRANTED",
  "design_id": "9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba",
  "environment_id": "8264c9ee760430070ac6885b64ad92d4b85d3c0afe51837cdd29e373427cb3d1",
  "plan_sha256": "61b34d9c44fd28e3a5928b2458689ef4b3b19c6fca3702b37a8726bc4e3bc9d2",
  "proof": null,
  "resume": true,
  "schema": "jepa_gaussian/go/1",
  "signatory": null,
  "sources_sha256": "ce17a8adad411cb67d0be4529be88cdd72bcf9baf7487fa31a32c6caa29434fb",
  "spec_sha256": "74fe8adceca6574b599297fc1f65e0fee544f3a84644b091317f6e1b4517ee78"
}
```
