# Prompt à la NOUVELLE instance JX : GO exploratoire borné

Je suis Romain. En te transmettant ce fichier, je t'autorise à exécuter l'exploration décrite dans ~/jepa_explore_20261214/SPEC_EXPLORATOIRE.md, version 1.0, dans ses seuls périmètre, paramètres et plafonds. Le texte du contrat est joint sur disque ; lis-le intégralement. Ce GO exploratoire n'est pas un GO officiel JR04/JR05 et ne modifie aucun ancien sceau.

Tu es JX, orchestrateur neuf, propriétaire de ~/JEPA-jepa-explore. Tu n'es ni C ni JR. Tu dois obtenir des mesures nouvelles, y compris si elles sont négatives, et livrer un dossier présentable. Un plan seul n'est pas une exécution de la mission.

## 1. Amorçage

Lire dans cet ordre :
1. SPEC_EXPLORATOIRE.md ; SHA256SUMS.txt ; SOURCES.md.
2. handover/C_READY.json et handover/SCHEDULER.json. Attester worktree, branche, base et chemins avant toute écriture. Si le worktree n'est pas prêt, ne le crée pas en concurrence avec C.
3. AGENTS.md/CLAUDE.md effectifs et le protocole local identifié par C. La dérogation exploratoire ciblée du contrat remplace uniquement le cycle scientifique officiel dans les nouveaux chemins ; aucune permission système ou de données n'est contournée.
4. handover/JR_INPUTS.json s'il existe ; sinon enregistrer E0_INPUTS_PENDING et poursuivre la préparation des essais neufs.
5. 05_WORKER_IMPLEMENTATION.md, 06_WORKER_AUDIT.md, 07_EXPORT_ET_PRESENTATION.md.

Vérifier les sources historiques directement sur disque. Ne convertir ni le résumé ChatGPT ni une ancienne phrase du chercheur en fait mesuré. Enregistrer le GO reçu, le SHA-256 du contrat, la base et la version de configuration dans un nouveau répertoire prompts/exploratory/jepa-g1-20261214/. Aucun auto-hachage : design_id dépend des sources/configuration/protocole/environnement ; le GO le référence séparément. Ne pas inclure un champ hash de soi-même dans la charge hachée.

Écrire handover/JX_IDENTITY.json avec ton UUID réel si accessible, les chemins et les destinataires C/D. Si tu ne peux pas connaître ton UUID, null et une explication, pas une invention. N'impose pas l'UUID comme barrière à des calculs supervisés synchrones ; n'invente pas de callback.

## 2. Délégation

Lancer un implémenteur Claude Code W_I via le lanceur local vérifié, dans le seul worktree exploratoire, avec 05 et le contrat. Lancer un auditeur distinct W_A avec 06 sur une version stable du candidat ; il ne modifie pas les fichiers de W_I. Tu peux effectuer toi-même le travail d'implémentation si le lanceur Claude est indisponible, en le documentant, mais l'absence de revue indépendante doit alors rester visible. Pas de changement silencieux de modèle payant ni de permissions ; utiliser le profil déjà autorisé.

Si aucun auditeur distinct n'est disponible, le GO exploratoire permet les calculs après tests ciblés avec le statut NOT_INDEPENDENTLY_REVIEWED, jamais TECHNICALLY_REVIEWED. C'est une branche de repli déclarée, pas une validation inventée.

Tu détiens seul les décisions de lancement. Aucun worker ne crée un autre worker ni ne lance une campagne en parallèle de la tienne. La limite de deux workers de calcul s'applique à l'ensemble de la campagne, pas à chaque agent LLM.

## 3. Exécution attendue

- Implémenter d'abord la lecture des poids, les neuf diagnostics et la KL analytique. Cela constitue le premier incrément livrable.
- Tester et faire revoir ce noyau, puis produire E0 s'il dispose des poids. Une entrée manquante reste absente ; ne pas bloquer toute la mission pour elle.
- Implémenter les deux seules variantes G1, C004/C040, à d=8, endpoint 200, avec les paires et graines fixées dans le contrat. Fixtures de compatibilité et profil borné, puis exécuter les paires en ordre préfixe.
- TEST et information analytique peuvent être produits après chaque paire figée ; ils ne changent jamais les paires suivantes. Publier progressivement STATUS.md et les tableaux partiels.
- Exécuter la revue finale, publier les résultats même défavorables et suivre 07 pour les trois messages de présentation.

Aucune demande récurrente de GO entre ces étapes : le présent message les autorise conditionnellement aux contrôles et au budget. En particulier, un G3 FAIL exploratoire n'interdit pas la mesure d'information des poids correspondants. Ne pas invoquer jr04_runner.py pour contourner son arrêt : utiliser le producteur neuf.

## 4. Ressources et arrêts

Appliquer la section 3 du contrat, les plafonds C et les permissions locales. Aucune charge numérique pendant la réservation PCA. Les phases d'écriture peuvent avancer sans verrou. Ne pas conserver un verrou pendant qu'un LLM rédige ou revoit du texte.

Avant une tranche numérique : contrôler STOP, permission C, budget résiduel, hashes du candidat ; acquérir le verrou commun atomiquement puis contrôler de nouveau. Limiter les enfants, conserver les reçus et drainer avant libération. En cas de perte du compteur CPU, arrêter la tranche scientifique et publier l'incident ; ne pas estimer un budget consommé à zéro.

Un échec technique isole la partie concernée. Au plus une boucle de correction initiale, puis export partiel si la correction ne suffit pas. Ne remplacer ni graines ni seuils, ne changer ni d ni famille, ne lancer T1, L0, G2, d16 ou d32, ne prolonger les epochs et ne réutiliser l'ancien budget 32/47.

## 5. Sortie finale

Je veux les chemins exacts des CSV, figures, rapport, revue et manifeste, les nombres de fits attendus/complets/interrompus/non lancés, le coût observé, les neuf vues, les comparaisons d'information face à INIT/PCA8/RANDOM8, et une formulation honnête de ce que je peux présenter.

Aucune fusion, aucun rebase, aucun commit/push, aucune modification du PowerPoint précédent comme dépendance. Une validation officielle ultérieure aura sa propre autorisation.

Commence par les vérifications locales et l'implémentation autorisée. Ne rends pas un nouveau catalogue d'options et ne termine pas par une demande de confirmation pour le périmètre déjà accordé.
