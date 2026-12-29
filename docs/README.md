# Documentation d'Orchestrator

[AGENTS.md](../AGENTS.md) est l'unique fichier de consignes partagé par les agents. Cet index et les guides sont des références à consulter selon la tâche ; seul le cahier de la PR traitée est nécessaire pour connaître ses critères. Les archives conservent les preuves historiques.

## Chantier actif : PR #18 — outils locaux, puis statistiques

[Le cahier #18](roadmap/18-local-tools-context.md) prépare Claude Code Setup/CLAUDE.md Management en amont, Graphify, Ripgrep, ast-grep, Serena, RTK, Unlazy, Context7, QMD, Ruff/Testmon/Gitleaks, validation UI adaptée au profil, contrôles complémentaires de sécurité, typage, tests, CI, performances, API, données, documentation et Ponytail/Code Simplifier/Elephant-Goldfish, puis statistiques/autodiagnostic et validation finale. Décision du mainteneur : les outils précèdent le chantier de statistiques ; la référence historique #17 et les mesures existantes sont conservées. #18 repose sur #17 fusionnée mais non certifiée ; ne pas assimiler fusion, préparation ou simulation à une certification. [Arbitrage des capacités natives et du catalogue](roadmap/18-local-tools-context.md#arbitrage-des-fonctionnalités-natives-claudecodex-audit-du-29122026) : privilégier les propriétaires existants (contexte, profils, contrôle, métriques) ; aucune nouvelle boucle /goal, Code Mode interactif ou proxy réseau dans le runtime. Les portes V1 restent applicables à toute déclaration de certification.

## Socle précédent : PR #17 — fondations et qualité du code

[Le cahier #17](roadmap/17-code-quality-foundations.md) reprend le moteur hybride de #16 et toutes ses exigences V1 non prouvées. Priorité aux défauts confirmés de validation, puis à l'audit de chaque fichier, à la simplification, à la sobriété et à la certification. Le [contrat #16](roadmap/16-v1-performance-simplicity.md) conserve les preuves et limites du candidat précédent : ne pas relire les archives sans besoin. **V1 non certifiée** ; aucune fusion ou simulation ne constitue une certification. La campagne native exige toujours une autorisation explicite.

Windows est l'unique plateforme de livraison et de certification actuelle ; la CI Ubuntu est retirée. Les preuves Linux historiques sont conservées et ne constituent pas une certification actuelle.

## Roadmap des versions

| Version | Périmètre | Condition de livraison |
|---|---|---|
| V1 — PR #17 | Moteur normal Claude + Codex, qualité, simplicité, fiabilité, validation et mesures. Aucune nouvelle extension du runtime. | Toutes les portes V1 obligatoires prouvées ; référence native et baseline reproductible. |
| V1.1 — Outils (#18, en premier) | Claude Code Setup et CLAUDE.md Management (configuration/consignes), Graphify local, Ripgrep, ast-grep, Serena (comparatif LSP), RTK, Unlazy, Context7, QMD (documentation locale) ; Ruff/Testmon/Gitleaks et validation UI Web (Playwright, axe-core, Lighthouse) ou Windows/Qt (QtTest, pytest-qt, pywinauto, Accessibility Insights) et contrôles spécialisés (sécurité, typage, couverture, CI, performance, API/SQL, documentation) via profils compatibles ; Ponytail/Code Simplifier (une seule approche de simplicité) et Elephant-Goldfish (revue indépendante). Outils disponibles en permanence après configuration, exécution intégrée au workflow sans répétitions inutiles. | Comparaison avec la référence #17 sans outil puis avec chaque outil et combinaison utile ; bénéfice démontré, pas de régression. |
| V1.1.1 — Statistiques et autodiagnostic (#18, après outils) | Après les intégrations, exploiter ses métriques et son stockage existants : temps par rôle/phase, tokens avec cache séparé, quotas observables, appels, premières validations, reprises et défauts. Mesurer aussi CPU/RAM, opérations Git/SQLite, lectures répétées, coût du contexte, décisions de routage, causes d'échec, gains ou régressions entre versions et configurations ; n'enregistrer que les métadonnées utiles à une décision. Rapport local simple et recommandations fondées sur les mesures ; aucun dashboard lourd, appel IA systématique ni nouveau stockage si inutile. | Baseline reproductible sans extension issue de #17 et des mesures existantes ; valeurs inconnues explicites, attribution par rôle et modèle, comparaison à qualité égale. Détecter les répétitions, surcoûts, régressions et blocages, expliquer les causes étayées et proposer des actions classées par impact, preuve et confiance, sans modifier automatiquement les réglages. Rapport de session et historique comparatif simples ; aucune métrique d'intervention humaine imposée. |
| V1.2 — Skills | Sélection, adaptation et chargement à la demande des skills complémentaires, communs aux agents quand possible. | Comparaison avec V1.1, coût du contexte et qualité mesurés ; aucun chargement global inutile. |
| V1.3 — Projets externes | Audit ECC (Everything Claude Code) et autres projets (Doctor, TokenEconomizer, Aider, RTK, Testmon, ReviewBench, etc.) ; récupérer ce qui manque réellement. Évaluer Mindcorpus pour la mémoire intersession et Obsidian comme consultation facultative du Markdown existant ; aucune seconde source de vérité ni collecte généralisée. | Tester et comparer les briques utiles, remplacer les mécanismes moins efficaces, supprimer les doublons, vérifier licences et provenance. |
| V1.4 — Multi-IA | Étendre les fournisseurs natifs au-delà de Claude/Codex : évaluer Gemini, Qwen et autres ; premier adaptateur de modèles locaux (Ollama ou équivalent), choix manuel ou automatique selon tâche, qualité, disponibilité et budget. Réutiliser les interfaces existantes ; ne pas créer un second moteur. | Prouver l'interchangeabilité et les capacités réelles des fournisseurs ; rôles, reprise, quotas et revue indépendante restent cohérents. Mode de base intact ; aucune API payante activée par défaut. |
| V1.5 — IA locales personnalisables | Évaluer les modèles à poids ouverts moins restrictifs et utilisables hors ligne, lorsque leurs licences le permettent ; configuration des modèles, confidentialité et liberté de choix du fournisseur. Réutiliser le backend local de V1.4. | Mesurer qualité du code, fiabilité, temps, RAM/VRAM, autonomie hors ligne et équilibre avec Claude/Codex. Les droits système, limites de ressources et contrôles d'intégrité restent indépendants du modèle. |
| V1.6 — Automatisation GitHub | Développer depuis une PR et son cahier, sans prompt manuel quand les critères sont suffisants ; préserver les instructions et les autorisations du dépôt. | Reprise et livraison sur la PR exacte sans relance de routine ; clarification uniquement pour blocage réel. |
| V1.7 — Gestion multiprojets | Organiser les PR et projets par priorités et dépendances, réutiliser les worktrees et contrôles existants. | Aucun conflit d'écriture ni mélange de contexte ; budget partagé et progression vérifiables. |
| V1.8 — Supervision autonome | Exploiter les statistiques, diagnostiquer les échecs et relances stériles, surveiller la progression et reprendre le travail selon les limites et autorisations. | Reprises utiles prouvées, pas de boucle ni de polling IA inutile ; recommandations factuelles. |
| V1.9 — Maintenance et veille | Surveiller la santé des projets, les nouveaux outils GitHub, modèles et fonctionnalités ; proposer des corrections et des PR testées, y compris pour Orchestrator. | Prioriser les problèmes réels, comparer avant intégration ; pas de modification automatique de la version stable ni d'installation non autorisée. |
| V2.0 — Assistant technique | Interface de pilotage unifiée et interaction naturelle (voix facultative) avec les mécanismes déjà prouvés. | Un seul moteur, état et contrôles partagés ; interface utile, pas de couche redondante. |

V1.1 à V2.0 sont planifiées, non implémentées ni certifiées. Les extensions sont livrées progressivement avant l'assistant technique V2 ; aucune exigence obligatoire de V1 n'est supprimée ni déclarée satisfaite sans preuve. Les cahiers historiques restent des preuves. #18 regroupe exceptionnellement les outils puis les statistiques, avec jalons séparés et conservation des preuves #17. Chaque version ultérieure traite son propre besoin, sur la version précédente stabilisée ; préciser les lots et critères détaillés au moment de préparer son développement, sans gonfler le périmètre de la V1 actuelle.

Principes communs aux extensions : moteur de base utilisable sans elles, disponibilité permanente après configuration, exécution adaptée au workflow et désactivable, intégrations natives/locales quand adaptées, interfaces simples et partagées, pas de double chargement dans Claude et Codex. Graphify reste code-only local ; Unlazy : tester les validations et la décomposition sans imposer de récursion systématique ; Context7 : documentation de bibliothèques selon le besoin, distinguer son accès réseau et vérifier les limites gratuites avant activation. Aucune dépense hors abonnement ni transfert de code privé non autorisé. Mesurer temps mural, CPU/RAM, appels, tokens d'entrée/cache/sortie, qualité réelle, régressions et reprises sur les mêmes scénarios ; conserver une extension seulement si sa valeur justifie son coût et sa maintenance.

## Maîtrise de la complexité — porte de livraison 10/10

Le catalogue est un inventaire de capacités et alternatives, pas une liste de dépendances obligatoires. La note est un verdict binaire par critère (1 = prouvé, 0 = échec ou preuve manquante). Objectif : 10/10, sans compensation entre critères. Les exigences de fiabilité, sécurité, performance et les portes V1 restent distinctes et toutes obligatoires. Une note n'est pas une certification.

| Critère | Preuve attendue |
|---|---|
| 1. Moteur unique | Un seul chemin d'orchestration autonome ; aucune seconde boucle de planification, revue ou validation. |
| 2. Interfaces existantes | Un outil lançable par le profil de validation approuvé utilise cette interface ; aucun adaptateur, plug-in manager ou abstraction sans manque démontré. |
| 3. Responsabilités uniques | Une source de vérité pour configuration, contexte, état, preuves et métriques ; pas de stockage, index de même fonction, règle ni audit dupliqué. |
| 4. Dépendances minimales | Mode de base opérationnel sans extension ; aucun paquet ajouté au moteur pour un outil facultatif exécutable séparément. Licence, version, maintenance et consommateurs vérifiés. |
| 5. Code minimal et lisible | Audit du diff et des consommateurs, code mort/doublons retirés, pas de réarchitecture spéculative, callbacks ou options inutiles. |
| 6. Exécution ciblée | Sélection déterministe selon scope, langage, risque et phase ; aucune IA supplémentaire pour choisir un outil ; aucun chargement global, double exécution ou indexation répétée sans invalidation. |
| 7. Configuration simple | Une commande après configuration et politiques existantes ; pas de configuration obligatoire par outil ni choix quotidien ; outils de profil uniquement quand pertinents. |
| 8. Échec et reprise maîtrisés | Résultats explicites, délais bornés, repli sûr pour outil facultatif ; contrôles obligatoires jamais contournés, preuves exactes et reprise testée. |
| 9. Coût justifié | Bénéfice retenu comparé à la baseline à qualité égale, coût et empreinte documentés ; aucune surcharge inutile du mode de base ni conservation d'un outil sans bénéfice démontré. |
| 10. Vérification indépendante | Tests positifs/négatifs concernés et audit Codex en lecture seule du candidat final ; verdict par critère avec références code/tests/mesures, aucune régression importante, suivi des inconnues. |

Appliquer la grille à chaque lot selon ses responsabilités, puis à l'ensemble du dépôt en audit final. Les preuves nécessitant les mesures consolidées/native restent en attente jusqu'aux jalons de métrologie et validation ; aucune note 10/10 provisoire ni audit supplémentaire de notation. Un échec ou une absence de preuve impose correction, réduction de périmètre, ou statut non validé ; jamais de 10/10 automatique. Les compteurs de fichiers, lignes, dépendances, interfaces et coûts servent à identifier la complexité évitable, pas à imposer une réduction arbitraire au détriment de la qualité. Aucun appel de notation séparé : intégrer cette grille aux audits et rapports existants.

## Priorité des outils étudiés (#18 et V1.3)

Classement établi avant les essais, conservé pour mémoire. Résultat de #18 : ast-grep et Gitleaks sont intégrés, Context7 s'active par la politique, Graphify, Ruff, Testmon et la plupart des contrôles spécialisés restent des commandes de profil, sans code dans le moteur ; les autres sont rejetés ou reportés. Les mesures sont dans [le cahier #18](roadmap/18-local-tools-context.md#décision-par-outil) ; aucun gain natif n'est prouvé. Les 16 premiers outils généralistes et les sept outils UI conditionnels ci-dessous relèvent de #18 ; Mindcorpus et Obsidian sont examinés en L00 mais reportés en V1.3 pour leur intégration éventuelle. Un outil comparé n'est retenu que s'il couvre un manque démontré.

| Priorité | Outil | Fonction et périmètre |
|---:|---|---|
| 1 | Graphify | Cartographie du code et impacts, local/code-only. |
| 2 | Ripgrep | Recherche textuelle rapide et déterministe. |
| 3 | RTK | Compression des sorties terminal, preuves intactes. |
| 4 | Ponytail | Simplicité, mutualisation et suppression de code inutile. |
| 5 | Elephant-Goldfish | Audit indépendant à contexte neuf, réutiliser Claude/Codex. |
| 6 | Claude Code Setup | Configuration initiale/veille ciblée, exécutée en premier. |
| 7 | ast-grep | Recherche de motifs syntaxiques. |
| 8 | Context7 | Documentation de bibliothèques, accès public autorisé. |
| 9 | QMD | Recherche locale ciblée des docs Markdown, comparer à Ripgrep. |
| 10 | Serena | Références de symboles via LSP, comparer aux outils de code existants. |
| 11 | Gitleaks | Détection locale des secrets dans les changements autorisés. |
| 12 | Ruff | Contrôles statiques Python compatibles. |
| 13 | Unlazy | Décomposition et preuve d'achèvement, identité amont à vérifier. |
| 14 | CLAUDE.md Management | Cohérence des règles, adapter à AGENTS.md sans deuxième mémoire. |
| 15 | Testmon | Sélection de tests pytest affectés, sans remplacer la suite finale. |
| 16 | Code Simplifier | Comparatif Ponytail ; mutualiser sans seconde revue. |
| 17 | Mindcorpus (V1.3, candidat) | Mémoire locale intersession, bêta Windows sur invitation ; tester seulement après accès autorisé, sur corpus isolé. |
| 18 | Obsidian (V1.3, facultatif) | Lire/organiser les notes Markdown existantes, sans dépendance d'exécution ou synchronisation payante. |

Outils UI conditionnels (#18, lot L05a), par priorité dans leur environnement d'application :

| Outil | Fonction |
|---|---|
| Playwright | Parcours web réels, captures et régressions visuelles. |
| QtTest | Tests natifs Qt, widgets, signaux et événements. |
| pytest-qt | Tests Qt si le projet utilise déjà pytest. |
| pywinauto | Parcours de bout en bout des applications Windows. |
| axe-core | Accessibilité automatisée des interfaces web. |
| Lighthouse | Mesures de chargement/performance web sur scénarios choisis. |
| Accessibility Insights for Windows | Inspection et diagnostic de l'accessibilité native, tests manuels signalés. |

Ces outils complètent (sans remplacer) les règles de conception UI/UX. #18 peut adapter une référence Frontend Design ciblée sans framework de skills ; la bibliothèque générique reste V1.2. Ne pas imposer de dépendance graphique aux projets backend ; analyser et réutiliser les outils/runner déjà présents. Le classement général de 18 outils est complété par ces sept candidats ciblés (25 dans l'inventaire initial avant les contrôles complémentaires).

### Contrôles complémentaires (#18, lot L05c)

10 candidats prioritaires d'évaluation : OSV-Scanner (dépendances vulnérables), Bandit (sécurité Python), Pyright (typage), Vulture (code mort potentiel), coverage.py (couverture), Hypothesis (invariants), PSScriptAnalyzer (PowerShell), actionlint (CI), zizmor (sécurité CI), psutil (ressources).

13 candidats uniquement via profils compatibles existants, sans nouveau moteur : pip-audit (alternative OSV), Semgrep (sécurité multilangage), Pester (PowerShell), py-spy (profilage), pyperf (benchmarks), Schemathesis (contrats API), Locust (charge), responses (mocks HTTP), SQLFluff (lint SQL), markdownlint-cli2 (documentation), lychee (liens), ESLint (JS/TS), TypeScript/tsc (types). Réutiliser d'abord les outils natifs Git, unittest, profiling Python, SQLite et les commandes de projet ; consulter le cahier #18 pour les sources et critères individuels.

Bilan : 48 candidats recensés (23 déjà planifiés en #18, 10 nouveaux prioritaires, 13 conditionnels par profil, 2 mémoire V1.3). Ce n'est pas 48 installations ni 46 modules : les alternatives sont comparées et les capacités déjà couvertes ne sont pas dupliquées. Les profils non concernés ne chargent rien de plus.

### V1.2 — Bibliothèque de skills (préparation future, hors runtime #18)

Évaluer les sources [Superpowers](https://github.com/obra/superpowers), [PR Review Toolkit](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/pr-review-toolkit), [Anthropic Skills](https://github.com/anthropics/skills), [Trail of Bits Skills](https://github.com/trailofbits/skills), [UI/UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill), [Impeccable](https://github.com/pbakaus/impeccable) et [Frontend Design](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/frontend-design). Adapter les agents/checklists en compétences communes uniquement si utiles : débogage cause racine, vérification avant achèvement, TDD, planification et exécution, traitement des retours, revues des erreurs silencieuses, couverture, types/invariants, sécurité différentielle, architecture/refactoring/code mort, performance, documentation, gestion du contexte, conception UI/UX et accessibilité, régression visuelle, frontend web, Windows/Qt, Python, PowerShell, SQL et contrats API. Prévoir un skill de création/évaluation des skills. Vérifier chaque compétence face aux capacités déjà présentes en #18 ; pas de second audit, pas de réimplémentation du moteur de planification ni de validation, pas de sous-agent par skill. Charger automatiquement uniquement les compétences pertinentes pour le rôle et la phase, centralisées localement, versionnées, désactivables ; comparer coût/qualité, conflits, non-régression et taux d'activation. Ne jamais modifier les autorisations ni les consignes obligatoires du projet. Les outils de sécurité, UI et mesures restent pilotés par la chaîne de validation existante. ECC garde sa V1.3.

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
- Les nouvelles intégrations sont limitées au périmètre de #18 et aux extensions ultérieures de la roadmap. Graphify est déjà utilisable comme outil local de développement de ce dépôt ; #18 évalue son intégration au moteur sans double chargement. L'ancien pont MCP et son plugin existent mais ne sont pas requis pour développer #17.

## Commandes

```powershell
python scripts/parallel_tests.py
python scripts/parallel_tests.py test_routing test_quota_state
python -m compileall -q src scripts
.\scripts\test-launcher.ps1
python -B scripts/benchmark.py --bounded
python -B scripts/benchmark.py --lots pipeline
python -B scripts/native_evidence.py ID --bilan
python -B scripts/native_evidence.py ID --avec AUTRE_ID
```

La première lance tous les tests sur tous les cœurs, la deuxième seulement les modules nommés. Les suivantes mesurent un lot simulé, deux lots simulés, un lot déjà exécuté, puis comparent deux lots déjà exécutés phase par phase. Aucune n'appelle une IA. `scripts/essai_reel.py lancer`, `defaut` et `comparer` en appellent : accord requis.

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
