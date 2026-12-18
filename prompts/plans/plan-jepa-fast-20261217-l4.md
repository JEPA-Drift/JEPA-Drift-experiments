# JEPA Fast v3.1 sur L4

## Décision GO intégrée

La campagne unique enchaîne G i.i.d. puis F synthétique sur la branche dédiée issue de `61d66c4`. Le budget démarre le 18 décembre 2026 à 05:36:14 UTC, réception de fin du microjob initial. Plafond nominal à 11:36:14 UTC, avec au plus une heure de finition pour un calcul déjà engagé. La dernière heure nominale est réservée à FINAL et au rapport. Les paramètres et codes communs proviennent du pack v3.1. F1 emploie `F1_SYNTH_PARAM`. F2 emploie `F2_SBOOT_SYNTH` avec banques disjointes par panneau et usage.

1. Vérifier les primitives livrées, le GPU et le chemin de réveil. Utiliser le worker livré derrière une session POSIX détachée, le bus utilisateur étant absent. Le reçu, `.exit` et le callback du microjob ont abouti.
2. Cribler les sept recettes G à d8, 1 000 observations TRAIN, deux panneaux et graine 101 avec 800 mises à jour. Comparer les cartes iso-d sur DEV commun. Prolonger seulement les recettes informatives et conserver un modèle non linéaire valide pour F.
3. Réentraîner à p20,d8 sur 4 096 observations normales de chaque générateur et panneau. Comparer FULL continu sur cohortes indépendantes et appariées, avec DIFFUSE et TAIL à J=.002/.008/.125 et nuisance VOL. H125 est primaire. Le risque porte sur les 375 jours. La décision sur les recettes est gelée avant FINAL.
4. Si le primaire et l'horloge le permettent, fixer les cartes pour comparer les politiques du moniteur, puis tester le traitement causal et l'extension emboîtée p97. Conserver les effectifs communs lors des réductions et indiquer les essais omis ou incomplets.
5. Publier les petits agrégats synthétiques et leur code sur `explore/jepa-fast-20261217-l4`. Rapport distinct pour chaque régime. Aucun jeu de données réel, donneur, poids ou journal de mission dans Git.

## Décisions après le criblage

- Les sorties originales `g-dev` conservent le défaut de rang T_QUERY sous BF16. Le calcul du latent impair passe en FP32 avant la différence. `g-repair` réutilise les autres checkpoints et remplace ce seul bras par `T_QUERY_FP32`.
- L’ablation `RMLP_GATE_SIG` conserve le lecteur GATE et l’enseignant EMA. Elle rejoint les candidats du criblage sur les mêmes cohortes avant la promotion. Le classement priorise les alertes de risque, puis le RMST moyen équipondéré et le rappel. Promotion de L_ADD, L_GATE, RMLP_GATE_SIG et T_MEAN à 3 200 mises à jour avec la graine 102.
- Choix gelé après la promotion, avant toute ouverture FINAL. `L_ADD`, `RMLP_GATE_SIG` et `T_MEAN` passent en G FINAL et en F DEV. Le témoin gaussien choisi en DEV est `RANDOM_WHITE20`.
- En F DEV, le témoin de perte faible est `PCA_TOP` pour F1 et `RANDOM_FULL` pour F2. FINAL conserve les trois recettes, avec répétition de graine 102 et témoins inchangés. Les supports HEAD et FACTOR restent secondaires. Les ablations de politique et de capteur utilisent les deux cartes non linéaires et `PCA_TOP`. L’extension p97 emploie la référence linéaire et la carte dense retenue, avec les mêmes témoins iso-d qu’à p20.
