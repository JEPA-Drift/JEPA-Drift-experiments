# Reproduire l’exploration G1

Le descripteur fixe le commit `52fee4cb8eba946ad08ce6df1312ae04e23980ab`, la branche `explore/jepa-g1-20261214`, le contrat v1.0, les sources et les versions de l’environnement. Le worktree se trouve dans `/home/m53/JEPA-jepa-explore`. Il utilise la `.venv` existante. Les dossiers `data`, `external` et `incoming` sont exclus.

Le producteur `describe` calcule le répertoire du design sans import numérique. Les métadonnées du GO et du design se trouvent dans `protocol.json`. Les adresses RNG sont dans `seed_registry.json`. Les clés de panneaux et de masques fixes omettent la graine réseau. Les clés des mini-lots, des masques d’entraînement et de l’initialisation omettent le coefficient. L’évaluateur utilise une adresse dédiée pour les directions.

```bash
cd /home/m53/JEPA-jepa-explore
design=$(env -u PYTHONPATH -u PYTHONHOME .venv/bin/python -B -m experiments.jepa_g1_explore describe)
bash tools/ops/run_jepa_g1_explore.sh lock-check
bash tools/ops/run_jepa_g1_explore.sh technical-check "$design"
bash tools/ops/run_jepa_g1_explore.sh historical "$design"
bash tools/ops/run_jepa_g1_explore.sh profile "$design"
```

Le superviseur exige une permission de C et le verrou physique pour chaque invocation numérique. Il vérifie la même permission sous verrou et conserve les compteurs cgroup v2 et la preuve de drainage dans `logs/jepa_g1_explore/tranches/`. Le transfert historique requiert la liste `/home/m53/jepa_explore_20261214/handover/JR_INPUTS.json` et ses sources autorisées. Cette liste désigne les poids d’origine à vérifier avant et après copie.

Une paire se lance par son ordinal avec `train-pair`. La phase `evaluate` exige les deux checkpoints de l’epoch 200 et les digests d’appariement. La matrice avance par préfixe, dans l’ordre `(0,101), (1,101), (0,102), (1,102), (0,103), (1,103)`. Toute nouvelle exécution dépend de la permission de ressource et du budget restant.

```bash
bash tools/ops/run_jepa_g1_explore.sh train-pair "$design" 1
bash tools/ops/run_jepa_g1_explore.sh evaluate "$design" 1
bash tools/ops/run_jepa_g1_explore.sh export "$design"
```

Les traces d’epoch sont liées aux poids par SHA-256. La reprise utilise le dernier état atomique avec les mêmes identités, états RNG et paramètres. Les snapshots sont aux epochs 0, 50, 100 et 200. La reprise d’une tentative interrompue consomme le budget du design. Le registre de l’exécution livrée précise les phases effectivement exécutées.

Le dossier livré comporte une filiation des versions. La qualification a exécuté exactement deux fits de deux epochs en dimension d’entrée 32. Le profil de cinq epochs utilise aussi le descripteur initial. Le design intermédiaire a produit E0 et les deux premiers checkpoints de l’epoch 200. Le dossier final reprend ces fichiers avec les empreintes documentées dans `lineage.json`.

La revue numérique lit les sorties gelées. Elle s’exécute après l’export avec le même superviseur et le SHA-256 de `tools/ops/audit_jepa_g1_explore.py` enregistré dans `audit_source.sha256`.

```bash
bash tools/ops/run_jepa_g1_explore.sh audit "$design"
```
