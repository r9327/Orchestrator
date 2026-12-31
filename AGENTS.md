# AGENTS.md — Orchestrator

## Mission et qualité
- Construire un orchestrateur local-first, fiable, sobre et générique. Préférer la solution la plus simple qui satisfait réellement le besoin.
- Corriger la cause racine. Responsabilités claires, dépendances acycliques, interfaces explicites et une seule source de vérité par décision. Mutualiser la logique réellement commune.
- Supprimer le code mort, les doublons et les dépendances inutiles après vérification des usages directs et indirects. Éviter les abstractions, options et fichiers sans bénéfice démontré. Préserver les comportements et contrats utiles.
- Porte de livraison de chaque PR, sans note : aucun défaut majeur ouvert, chaque défaut prouvé, contrôles verts. Un défaut majeur est reproductible, dans un usage prévu, avec une conséquence réelle. Une dégradation confirmée (qualité, durée, tokens) se corrige avant la fusion.
- La présence d'un élément dans le dépôt ne prouve pas qu'il est utile. Avant d'ajouter une capacité, se poser les [dix questions de complexité](docs/README.md#maîtrise-de-la-complexité) et préférer les commandes et profils existants.
- Écrire du code lisible, testable et maintenable ; les commentaires expliquent le pourquoi. Code, commentaires et messages en anglais ; cahiers et suivi en français. Optimiser sur des mesures, jamais au détriment de la fiabilité.

## Contexte et méthode
- Lire le cahier de la PR concernée dans [docs/roadmap](docs/roadmap/) : périmètre, critères et suivi. [docs/README.md](docs/README.md) indique le chantier actif ; architecture, configuration et archives se consultent uniquement selon le besoin.
- Reprendre l'état réel de Git et les preuves existantes. Travailler de façon autonome par lots cohérents, paralléliser ce qui est indépendant, éviter les relectures et appels IA superflus. Adapter l'effort au risque.
- Claude et Codex partagent ces règles. Claude développe, Codex audite indépendamment en lecture seule le candidat exact, sans passer par le runtime ni installer d'extension.
- Adapter l'audit au risque : un audit par lot cohérent, puis un audit transversal du candidat final. Un contre-audit porte seulement sur les corrections de défauts majeurs ou critiques. Regrouper les défauts mineurs, sans nouvelle relecture pour eux. Donner à l'auditeur le diff, les critères du lot et [ses consignes](docs/audit.md), pas le cahier entier.
- Un constat d'audit n'est pas un ordre : le vérifier dans le code, corriger s'il est vrai, le réfuter avec une preuve sinon.
- Si deux contre-audits de suite trouvent des défauts dans le même mécanisme, le simplifier ou le retirer au lieu de le corriger encore.
- Pour le développement de ce dépôt, Graphify reste un outil facultatif local, indépendant du moteur. Pour un audit transversal, actualiser si nécessaire avec `graphify extract . --code-only --max-workers 4`, puis cibler les lectures. Vérifier ses conclusions dans les sources et tests ; aucun modèle, cloud, hook, skill ou MCP, aucun graphe commité.

## Repères techniques
- `src/` : moteur, contrôleur, espace de travail Git, routage, configuration, stockage. `src/agent_orchestrator.py` : ancien pont MCP JSON-RPC, distinct du moteur CLI ; `agy --print=<texte>` dans ce pont.
- Les worktrees partent de HEAD sans copier les changements non commités et ne sont pas un bac à sable OS. Préserver le travail utilisateur et ses branches ; ne pas modifier les permissions ni fusionner automatiquement.
- Ne pas exposer secrets, réglages personnels, journaux ou données privées ; aucune dépense hors abonnement. La campagne native réelle nécessite un accord explicite.
- Si `src/ecc/` est modifié, vérifier provenance, licence MIT et SHA-256 ; ne pas installer les plugins ni exécuter les hooks ECC. Une fiche de `src/skill_cards/` est un texte original : mettre à jour son empreinte dans `src/skills.py`, son cas positif et négatif dans `tests/skill_cases.json`, et sa ligne dans le cahier #22. Pas d'emoji dans les fichiers.

## Validation et livraison
- Tester les changements et les invariants sur des dépôts temporaires, sans modèle. Vérifier les cas négatifs, les régressions et les limites de plateforme lorsque concernés.
- Avant livraison, selon le périmètre : `python scripts/parallel_tests.py` (ou `python -m unittest discover -s tests`, en série), `python -m compileall -q src scripts`, `.\scripts\test-launcher.ps1` (Windows), `git diff --check`. Regrouper la CI finale Windows sur le candidat exact ; Windows est la seule plateforme certifiée. Ne pas lancer de CI Ubuntu.
- Relire le diff et les preuves avec un regard critique. Actualiser le cahier actif, distinguer fait, partiel, non testé et bloqué. Aucun DONE ni certification sans preuve ; une simulation ne prouve pas une exécution native.
