# AUDIT_POST.md — W_A, mission 04

**Statut :** `EXPLORATORY_NOT_CONFIRMATORY` · **Relecteur :** W_A · **Exécuté par :** JX (C v6, FD9, cgroup).

**Bilan du checker :** `NO_FAIL_ON_EVALUATED_CHECKS`. Les sept phases ont été évaluées, sans `FAIL` ni `CHECKER_ERROR`. Ce bilan ne vaut pas PASS scientifique.

**Recomptés et passés :**
- plan d'aléas et collisions ;
- masques : octets et loi 8×95 ;
- pentes enregistrées et interpolation de Hamming ;
- PLUGIN contre OLS sur les masques connus ;
- chaîne d'agrégats T1 ;
- disjonction des cohortes R/N ;
- les 14 seuils CAL de chaque campagne ;
- hits, CP95, diagnostic nul, b10/b01, RMST_H et détection ;
- les deux noyaux de scan (H = 1, 13, 250).

**Non évalué :**
- hashes des sources, parents et pack ;
- intervalles de Tango.

Les trajectoires, les scores de scan et les aléas n'ont pas été régénérés. Les reçus n'ont pas été lus par le checker. Selon `resource_summary`, ils sont tous drainés, avec un échec `profile` `CHILD_FAILED`.

**Comparabilité :** `NULL_COMPARABILITY_NOT_ESTABLISHED`. Selon le rapport, quatre paires sur six sont équivalentes. La règle « six équivalences » est respectée, mais les intervalles de Tango n'ont pas été recalculés.

**Réponses de JX aux constats de la pré-revue** (déclarées, non vérifiées par le checker) :
- manifestes par phase et par tranche ;
- trace des tests dans un log ;
- liaison des seuils dans les enregistrements d'ouverture ;
- règle `INCONCLUSIVE` ;
- registre des familles ;
- statuts JSON ;
- erratum T1 ;
- provenance des chiffres parent ;
- CAL scellé sur les deux panneaux.

Le noyau prefix-Gram reste un point d'information. La reproduction à mêmes graines est un contrôle technique, pas une confirmation.
