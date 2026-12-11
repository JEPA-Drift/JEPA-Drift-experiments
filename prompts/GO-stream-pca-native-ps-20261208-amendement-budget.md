# Amendement proposé du TECHNICAL_GO P02 — qualification synthétique

Décision `PROPOSED_NOT_GRANTED`. Le profil P02 a abouti, mais sa projection avec la marge de 50 % dépasse le GO technique `d621657e4858fbbfcdbf1fc138d57f5de4a0481d57c08e5e45d8c2f05110f9aa`. La revue indépendante W_C confirme le blocage. Cette demande ne porte que sur la capacité de calcul et la reprise de P02.

| Mesure | Valeur |
|---|---:|
| CPU effectivement consommé par les deux essais | 64,111520 s |
| CPU projeté, qualification | 4 441,170 s |
| CPU projeté, marge de 50 % incluse | 6 661,755 s |
| Mural projeté, qualification | 4 465,277 s |
| Mural projeté, marge de 50 % incluse | 6 697,915 s |
| Plafond CPU agrégé proposé, consommation passée incluse | 6 900 s |
| Plafond mural par invocation de qualification proposé | 6 800 s |
| Plafond proposé de l'enfant, 40 s réservées à la finalisation | 6 760 s |

Le profil de référence est `29983401-64e9-4457-9b22-08c3f76cdefa`, reçu SHA-256 `13289c72d341a6f7cd02366efdd97785a0be3acedcffba3ff90e086a320de82b`. Le profil scellé SHA-256 `729cf475796d419ca6dc9998f72514095960d063f394f5eb75b28a262db04894` est lié à `dea26284f80afd9255493118f19344d917de1ad9828275d94080283ec590055b`.

Portée demandée. P-T01..12 et les 3 840 trajectoires nulles ainsi que les 192 alternatives préenregistrées aux longueurs 941/2495, chacune avec 399 surrogats. Un seul job sous `FD 9`, un CPU, 4 Gio sans swap, 128 Mio de disque. Reprendre uniquement les partitions manquantes sous filiation vérifiée, toutes les tentatives comptées. L'amendement permettrait d'ajuster les garde-budgets après revue du diff. Le profil antérieur resterait un reçu d'origine. Ne le réutiliser pour la prévision que si la filiation atteste l'identité des kernels, de l'environnement, des lignes synthétiques et des graines mesurés. Une nouvelle empreinte d'exécution sert à identifier l'enveloppe amendée. Le protocole statistique et le périmètre synthétique restent ceux du GO initial.

Décision chercheur à compléter. Aucun accès aux sources réelles D1/D3, aux données D4 ou aux observations 2020+. Aucune permission d'exécuter P03/P04.
