# Documentation d'Orchestrator

[AGENTS.md](../AGENTS.md) est l'unique fichier de consignes partagé par les agents. Cet index et les guides sont des références à consulter selon la tâche ; seul le cahier de la PR traitée est nécessaire pour connaître ses critères. Les archives conservent les preuves historiques.

## Chantier actif : PR #22 — skills intelligents

[Le cahier #22](roadmap/22-intelligent-skills.md) prépare la V1.2 : compétences locales, ciblées, vérifiées et économes. [#20](roadmap/20-token-efficiency-autonomy.md) est fusionnée : audit PASS, CI Windows verte, économie native observée de 9 % des tokens, sans preuve durable sur le quota. Les objectifs non atteints et limites demeurent dans son rapport. Windows est l'unique plateforme de livraison et de certification.

## Roadmap des versions

| Version | Périmètre | Condition de livraison |
|---|---|---|
| V1 — PR #17 | Moteur normal Claude + Codex, qualité, simplicité, fiabilité, validation et mesures. Aucune nouvelle extension du runtime. | Toutes les portes V1 obligatoires prouvées ; référence native et baseline reproductible. |
| V1.1 — Outils (#18) | Fait : ast-grep, Gitleaks et Context7 dans le moteur ; les autres outils utiles par les contrôles approuvés du projet. | Gain de contexte mesuré ; gain natif non prouvé. |
| V1.1.1 — Statistiques (#18) | Fait : temps, tokens, cache, quotas, CPU et mémoire par appel, contre-audits, recommandations calculées sans IA. | Valeurs inconnues affichées comme telles. |
| V1 — Certification (#19) | Audit intégral, simplification, campagne native. | Portes V1 prouvées, audit Codex, CI Windows. |
| V1.1 — Économie et autonomie (#20) | Développé, - 9 % de tokens mesurés avec de vraies IA (objectif : - 20 %) : critères partagés, corrections ciblées, contexte Claude réduit, attente de cinq heures, regroupement et pipeline facultatifs ([cahier](roadmap/20-token-efficiency-autonomy.md)). | Comparaison native à qualité égale, aucun recul des protections, gains mesurés. |
| V1.2 — Skills (#22) | Développé, désactivé par défaut, valeur native non prouvée (essai partiel) ([cahier](roadmap/22-intelligent-skills.md)) : dix fiches, sélection locale déterministe, adaptation et évaluation des compétences sans doublon avec le moteur. | Comparaison avec #20, bénéfice net démontré, analyse des risques, aucun chargement global ni perte de validation indépendante. |
| V1.3 — Projets externes | Audit ECC (Everything Claude Code) et autres projets (Doctor, TokenEconomizer, Aider, RTK, Testmon, ReviewBench, etc.) ; récupérer ce qui manque réellement. Évaluer Mindcorpus pour la mémoire intersession et Obsidian comme consultation facultative du Markdown existant ; aucune seconde source de vérité ni collecte généralisée. | Tester et comparer les briques utiles, remplacer les mécanismes moins efficaces, supprimer les doublons, vérifier licences et provenance. |
| V1.4 — Multi-IA | Étendre les fournisseurs natifs au-delà de Claude/Codex : évaluer Gemini, Qwen et autres ; premier adaptateur de modèles locaux (Ollama ou équivalent), choix manuel ou automatique selon tâche, qualité, disponibilité et budget. Réutiliser les interfaces existantes ; ne pas créer un second moteur. | Prouver l'interchangeabilité et les capacités réelles des fournisseurs ; rôles, reprise, quotas et revue indépendante restent cohérents. Mode de base intact ; aucune API payante activée par défaut. |
| V1.5 — IA locales personnalisables | Évaluer les modèles à poids ouverts moins restrictifs et utilisables hors ligne, lorsque leurs licences le permettent ; configuration des modèles, confidentialité et liberté de choix du fournisseur. Réutiliser le backend local de V1.4. | Mesurer qualité du code, fiabilité, temps, RAM/VRAM, autonomie hors ligne et équilibre avec Claude/Codex. Les droits système, limites de ressources et contrôles d'intégrité restent indépendants du modèle. |
| V1.6 — Automatisation GitHub | Développer depuis une PR et son cahier, sans prompt manuel quand les critères sont suffisants ; préserver les instructions et les autorisations du dépôt. | Reprise et livraison sur la PR exacte sans relance de routine ; clarification uniquement pour blocage réel. |
| V1.7 — Gestion multiprojets | Organiser les PR et projets par priorités et dépendances, réutiliser les worktrees et contrôles existants. | Aucun conflit d'écriture ni mélange de contexte ; budget partagé et progression vérifiables. |
| V1.8 — Supervision autonome | Exploiter les statistiques, diagnostiquer les échecs et relances stériles, surveiller la progression et reprendre le travail selon les limites et autorisations. | Reprises utiles prouvées, pas de boucle ni de polling IA inutile ; recommandations factuelles. |
| V1.9 — Maintenance et veille | Surveiller la santé des projets, les nouveaux outils GitHub, modèles et fonctionnalités ; proposer des corrections et des PR testées, y compris pour Orchestrator. | Prioriser les problèmes réels, comparer avant intégration ; pas de modification automatique de la version stable ni d'installation non autorisée. |
| V2.0 — Assistant technique | Interface de pilotage unifiée et interaction naturelle (voix facultative) avec les mécanismes déjà prouvés. | Un seul moteur, état et contrôles partagés ; interface utile, pas de couche redondante. |

V1.3 à V2.0 sont planifiées, non implémentées. Les extensions sont livrées progressivement avant l'assistant technique V2 ; aucune exigence obligatoire de V1 n'est supprimée ni déclarée satisfaite sans preuve. Les cahiers historiques restent des preuves. Chaque version ultérieure traite son propre besoin, sur la version précédente stabilisée ; préciser les lots et critères détaillés au moment de préparer son développement, sans gonfler le périmètre de la V1 actuelle.

Principes communs aux extensions : moteur de base utilisable sans elles, disponibilité permanente après configuration, exécution adaptée au workflow et désactivable, intégrations natives/locales quand adaptées, interfaces simples et partagées, pas de double chargement dans Claude et Codex. Graphify reste code-only local ; Unlazy : tester les validations et la décomposition sans imposer de récursion systématique ; Context7 : documentation de bibliothèques selon le besoin, distinguer son accès réseau et vérifier les limites gratuites avant activation. Aucune dépense hors abonnement ni transfert de code privé non autorisé. Mesurer temps mural, CPU/RAM, appels, tokens d'entrée/cache/sortie, qualité réelle, régressions et reprises sur les mêmes scénarios ; conserver une extension seulement si sa valeur justifie son coût et sa maintenance.

## Maîtrise de la complexité

Dix questions à se poser avant d'ajouter ou de garder un élément. Elles servent à simplifier : elles ne donnent ni score, ni verdict. Le catalogue d'outils est un inventaire, pas une liste d'installations obligatoires.

| Question | Réponse attendue |
|---|---|
| 1. Moteur unique | Un seul chemin d'orchestration, sans seconde boucle de planification, de revue ou de validation ? |
| 2. Interfaces existantes | Un outil lançable par un contrôle approuvé passe-t-il par là, sans adaptateur nouveau ? |
| 3. Responsabilités uniques | Une seule source de vérité pour la configuration, l'état, les preuves et les mesures ? |
| 4. Dépendances minimales | Le mode de base marche-t-il sans extension ni paquet ajouté ? |
| 5. Code minimal et lisible | Code mort, doublons et options inutiles retirés ? |
| 6. Exécution ciblée | Choix local et déterministe, sans appel IA pour choisir, sans exécution répétée ? |
| 7. Configuration simple | Une commande après la configuration, sans choix quotidien ? |
| 8. Échec et reprise | Résultat explicite, délai borné, reprise testée, contrôle obligatoire jamais contourné ? |
| 9. Coût justifié | Bénéfice comparé à qualité égale, ou inconnue écrite comme telle ? |
| 10. Vérification indépendante | Tests positifs et négatifs, et audit en lecture seule du candidat final ? |

Les nombres de fichiers, de lignes et de dépendances aident à repérer ce qui est évitable. Ils n'imposent aucune réduction au détriment de la qualité. Les consignes de l'auditeur sont dans [audit.md](audit.md).

## Suites de l'étude des outils

Les 48 outils étudiés, leur statut et leurs mesures sont dans [le cahier #18](roadmap/18-local-tools-context.md#décision-par-outil). Mindcorpus (bêta sur invitation) et Obsidian sont reportés en V1.3.

### V1.2 — Bibliothèque de skills (#22)

[Le cahier #22](roadmap/22-intelligent-skills.md) centralise les sources étudiées, familles de compétences, sélection locale et déterministe par tâche/rôle/phase, sécurité et évaluation comparative. Aucun catalogue chargé globalement, aucun nouveau sous-agent ni seconde revue, aucune réactivation des extensions natives désactivées par #20. Les dix fiches sont gardées comme expérimentales et désactivées, par exception du mainteneur ; leur bénéfice est à certifier dans #23, avant toute activation par défaut ; ECC reste V1.3.

Pour la mémoire intersession, Git et le stockage existant restent maîtres des exigences, décisions, preuves et état. Étudier l'accès local minimal et borné aux seules données du projet autorisé, avec provenance, horodatage, fraîcheur et séparation stricte entre projets et rôles (en particulier audit Goldfish), exclusion de secrets, suppression/révocation et absence de sync/cloud ou d'API payante. Prouver la réduction des relectures/tokens à qualité égale avant toute adoption ; ne pas conserver les conversations complètes dans le stockage d'Orchestrator par défaut. Obsidian doit pouvoir rester une interface facultative sans duplication ; Mindcorpus ne peut bloquer #18 ni devenir obligatoire. Les autres projets déjà inscrits en V1.3 (dont ECC) gardent leur calendrier.

## Référence native historique : PR #15, 27 décembre 2026

**Usage local et supervisé seulement, sur de petits lots. Économie non démontrée.** Les essais ci-dessous sont ceux de #15, pas une preuve native du moteur #16 ou du candidat #17.

| Sujet | État | Preuve |
|---|---|---|
| Lots réels depuis la refonte S0 à S3 | Livrés, tests cachés réussis | [Rapport, sections 9 et 10](archive/audit-reprise-pr15.md#9-lots-s0-à-s3--résultats) |
| Reprise après une coupure pendant la relecture | Vue une fois en réel | Même section |
| Coût face à Claude seul | 2,5 fois plus long au lot 3, avec une relecture en plus | [Section 10](archive/audit-reprise-pr15.md#10-métrologie-et-comparatif) |
| Coût face à deux IA avec la même relecture | 8,4 s et 19 093 tokens de plus, un seul passage | Même section |
| Relecture à effort bas (`light_audit`) | Désactivée : un défaut vu sur un, avec une remarque fausse | Même section |
| Bascule entre IA, retour après un reset, PR distante, gros projet | Jamais vus en réel | - |

## Décisions en vigueur

- Référence #15 : un développeur, puis une relecture par l'autre IA. #16 rend cette relecture obligatoire, sans option pour l'enlever. L'écriture d'un lot pendant la relecture du précédent (`pipeline`) est disponible mais inactive : le mode séquentiel reste le défaut tant qu'un bénéfice réel n'est pas prouvé.
- Medium par défaut. High seulement avec `efforts` dans la politique.
- Aucun appel réel sans accord explicite, aucune dépense hors abonnement, aucune fusion automatique.
- L'ancien pont MCP et son plugin existent, mais ne sont pas requis.

## Commandes

```powershell
python scripts/parallel_tests.py
python scripts/parallel_tests.py test_routing test_quota_state
python -m compileall -q src scripts
.\scripts\test-launcher.ps1
python -B scripts/benchmark.py --bounded
python -B scripts/benchmark.py --lots pipeline --count 6
python -B scripts/base_context.py
python -B scripts/native_evidence.py ID --bilan
python -B scripts/native_evidence.py ID --avec AUTRE_ID
python -B scripts/native_evidence.py --toutes
```

La première lance tous les tests sur tous les cœurs, la deuxième seulement les modules nommés. Les suivantes mesurent un lot simulé, six lots simulés, ce que chaque CLI envoie avant tout travail, un lot déjà exécuté, puis comparent deux lots déjà exécutés phase par phase, et le coût d'un lot accepté selon le développeur. Aucune n'appelle une IA. `scripts/essai_reel.py lancer`, `defaut` et `comparer` en appellent : accord requis.

## Graphify local (développement du dépôt)

Outil facultatif, indépendant du runtime, de la CI et des fournisseurs. Version vérifiée : `graphifyy==0.9.72` (paquet officiel, CLI `graphify`). Installation manuelle si absente, avec `uv` :

```powershell
uv tool install graphifyy==0.9.72 --python 3.13
graphify --version
```

Depuis la racine du worktree :

```powershell
graphify extract . --code-only --max-workers 4
graphify query "controller" --budget 800
graphify affected "run_batch()" --depth 2
graphify god-nodes --top 15
```

L'extraction AST code-only ne fait aucun appel modèle ; elle est incrémentale. Un rapport local facultatif peut être généré avec `graphify cluster-only . --no-label --no-viz` (aucun nommage IA). Les exclusions complètent `.gitignore` et les résultats restent dans `graphify-out/`, hors Git. Ne pas utiliser les commandes d'installation de skills, le serveur MCP, les hooks, le cloud ou les options sémantiques. Recalculer après modification des sources si une nouvelle analyse est nécessaire. Le graphe oriente les lectures sans remplacer les fichiers sources, les tests ni l'audit indépendant. Les gains de tokens des agents restent à mesurer séparément. Sur Windows avec 0.9.72, la première extraction a indexé 57 fichiers (1 626 nœuds, 3 543 relations) ; les 57 ont été réutilisés au second passage. Le parseur a signalé une extraction partielle de `src/cli_events.py` (ligne 220), malgré `compileall` réussi avec Python 3.13 : lire directement ce fichier si concerné.

## Guides

| Guide | Contenu |
|---|---|
| [Architecture](architecture.md) | Responsabilités de chaque module, limites |
| [Configuration](configuration.md) | Politique, modèles, reprise, publication |
| [Windows](windows.md) | Installation, usage quotidien, essai réel |
| [Exemple MCP](example-complex-task.ru.md) | Tâche complexe avec le pont, en russe |
| [Captures](screenshots/README.md) | Pourquoi il n'y en a pas |

## Archives

[Rapport de la PR #15](archive/audit-reprise-pr15.md) · [Audit structurel](archive/audit-structurel-v1.md) · [Certification](archive/certification-v1.md) · [Audit #14](archive/core14-audit.md) · [Audit V1](archive/audit-v1.md) · [Corrections](archive/audit-corrections.md) · [ECC](archive/ecc-audit.md) · [Remplacement d'ECC](archive/selective-audit.md) · [Cahiers des PR 3 à 15](archive/roadmap/)
