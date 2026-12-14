# Reproduction du complément G1

Utiliser le worktree `/home/m53/JEPA-jepa-explore` à la base scellée et sa `.venv`. Le producteur `describe` vérifie les manifestes du pack et du parent et enregistre le design sans import numérique. Les commandes de calcul ci-dessous dépendent d’une permission C active.

```bash
cd /home/m53/JEPA-jepa-explore
design=$(env -u PYTHONPATH -u PYTHONHOME .venv/bin/python -B -m experiments.jepa_g1_followup describe)
bash tools/ops/run_jepa_g1_followup.sh lock-check "$design"
bash tools/ops/run_jepa_g1_followup.sh tests "$design"
bash tools/ops/run_jepa_g1_followup.sh A "$design"
bash tools/ops/run_jepa_g1_followup.sh B "$design"
bash tools/ops/run_jepa_g1_followup.sh export-ab "$design"
```

Le dossier `ab/` contient les CSV, figures, rapport, présentation et son manifeste propres. Il précède tout fit C. Après contrôle d’un solde d’au moins 900 s CPU pour la phase C, les six ordinaux sont traités dans l’ordre du contrat, puis évalués ensemble.

```bash
for pair in 1 2 3 4 5 6; do
    bash tools/ops/run_jepa_g1_followup.sh C-fit "$design" --pair "$pair" || break
done
bash tools/ops/run_jepa_g1_followup.sh C-evaluate "$design"
bash tools/ops/run_jepa_g1_followup.sh export-final "$design"
```

Chaque unité conserve le verrou physique jusqu’au drainage. Les témoins associés sont sous `logs/jepa_g1_followup/`. Les reçus distinguent les budgets A, B, C et support. Un registre incomplet interdit toute nouvelle dépense.

Le checker indépendant s’exécute sous le même superviseur une fois les CSV présents. Son SHA-256 est enregistré par `describe`.

```bash
bash tools/ops/run_jepa_g1_followup.sh audit "$design"
```

Le dossier livré documente la révision de rendu qui ajoute les moyennes et les étendues des graines par panneau à partir du CSV TEST_C gelé. Les identités, poids, graines et cellules TEST_C proviennent de l’exécution initiale et leurs empreintes sont conservées.
