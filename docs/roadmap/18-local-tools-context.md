# 18 — V1.1 : outils de contexte locaux, puis statistiques

## Mission et résultat attendu

**Orchestrator n'est pas une collection de plugins ni une troisième IA.** C'est un pilote local Windows générique : depuis un objectif utilisateur et un profil de projet approuvé, il fixe le périmètre et les critères, sélectionne les informations utiles, fait développer par Claude, exécute les contrôles déterministes, fait relire le candidat exact par Codex indépendamment, puis corrige ou conserve la preuve validée selon la politique. Il reprend les travaux interrompus, respecte les quotas d'abonnement et publie seulement selon les autorisations existantes. Un projet Qt, un site web ou un backend utilisent le même moteur ; seuls les contrôles et les références pertinents changent. Une seule commande après configuration. Aucun outil ne justifie à lui seul un nouveau moteur, service permanent, stockage, sous-agent, intervention ou coût.

Évaluer Claude Code Setup dès le démarrage, intégrer Graphify, Ripgrep, ast-grep, RTK, Unlazy et Context7, ainsi que Ruff et Testmon pour les projets compatibles, puis adapter les mécanismes utiles de Ponytail et Elephant-Goldfish ; compléter par l'évaluation ciblée de QMD, Serena, Gitleaks, CLAUDE.md Management et Code Simplifier et des outils de validation spécialisés (UI, sécurité, tests, typage, CI, performances, API, données, documentation), de façon simple dans le moteur autonome Claude + Codex afin de réduire le contexte inutile, les appels/relectures évitables et le coût de développement, sans diminuer la qualité ni les garanties du moteur. Préserver la commande unique, les profils existants, la revue indépendante et la possibilité de fonctionner sans aucun outil supplémentaire.

Décision du mainteneur : les intégrations d'outils passent avant le développement des statistiques et de l'autodiagnostic, dans #18. Conserver les mesures disponibles du socle #17 et les mécanismes de benchmark déjà présents ; aucun chantier de métrologie préalable. Les statistiques consolidées viennent après les outils. Les jalons restent séparés et comparables. #17 est la base de travail et reste non certifiée ; ne pas effacer ses réserves ni appeler la préparation #18 une certification. #17 est fusionnée dans main ; #18 cible main et reste un brouillon documentaire non certifié. Reconfirmer le HEAD/base avant développement et livraison, sans fusion automatique. Seules les capacités ciblées des outils listés ci-dessous et les règles utiles de skills (réutilisation des références/checklists existantes) sont incluses ici. La bibliothèque et le chargeur générique de skills V1.2, ECC, autres IA, modèles locaux et interface Orchestrator restent hors périmètre. Mindcorpus et Obsidian sont examinés en L00 pour les besoins de mémoire, mais leur intégration éventuelle relève de V1.3, après preuve de maturité et d'utilité ; aucune dépendance nouvelle à un produit bêta ni collecte générale des conversations dans #18.

Sources : [cahier #17](17-code-quality-foundations.md), [roadmap](../README.md#roadmap-des-versions), [notes d'optimisation L01–L03](https://github.com/r9327/Orchestrator/pull/17#issuecomment-8164392698), [contrat #16](16-v1-performance-simplicity.md). Reprendre les preuves valides plutôt que refaire l'audit #17. Respecter AGENTS.md.

## Constats et baseline

- Dernier comparatif natif #17 : sur trois lots, #15 totalise 507 154 tokens bruts et 195,0 s ; #17 totalise 341 878 tokens et 152,9 s (−32,6 % et −21,6 %). Les rôles, modèles et le cache ne sont pas strictement identiques : aucune attribution causale ni économie de quota démontrée.
- Sur le seul lot natif de #17 comparable à rôles égaux avec deux IA directes, 84,9 s contre 63,9 s (+33 %), alors que la porte V1 est +15 % maximum. Cette porte reste ouverte ; conserver aussi les autres limites de #17.
- Les six appels de revue de L02 représentent environ 377 000 tokens bruts. Un contre-audit a déclaré 45 802 tokens d'entrée (38 022 en cache) et 1 381 de sortie : éviter les répétitions d'entrées, pas seulement raccourcir les réponses. Reprendre les mesures exactes du journal plutôt que les supposer représentatives.
- Graphify est déjà reconnu comme contrôle local facultatif par la politique ; le dépôt a aussi un usage code-only documenté. Partir de ces mécanismes et de leur invalidation existante, ne pas développer un second indexeur ou contrôle.

## Architecture et contraintes communes

- Une seule orchestration, une seule source de vérité pour le scope, le contexte, les preuves, l'état et les métriques. Examiner controller, engine, configuration, validation, routage, stockage, CLI et les points d'intégration réels avant de décider d'ajouter un module. Préférer les interfaces existantes ; ni framework de plugins généraliste, ni second stockage ni double catalogue.
- Orchestrator pilote les outils approuvés sur la machine. Les CLI Claude/Codex ne reçoivent que les résultats utiles à leur rôle et ne chargent pas chacune une seconde installation, un plugin, MCP, skill ou hook équivalent. Aucun nouveau fournisseur IA ni appel supplémentaire pour choisir un outil. Conserver les règles de projet obligatoires en intégralité selon leur portée ; aucune sortie d'outil ne modifie les autorisations, critères, commandes, arbre ou budget.
- Après configuration initiale et approbation, tous les outils retenus et compatibles sont disponibles en permanence pour les deux IA via Orchestrator, activés par défaut dans le workflow de développement approprié, sans sélection quotidienne. Ils sont exécutés aux étapes où leur responsabilité s'applique, sans relancer inutilement un index déjà valide, un accès réseau ou une analyse sans changement. Chaque outil reste désactivable et le mode de base strictement disponible ; pas de préchargement de contenu ni double installation. Context7 conserve son opt-in réseau ; Ruff et Testmon suivent les profils de validation compatibles. Une absence, erreur, version incompatible, timeout, résultat incomplet ou sortie non fiable donne un état explicite et un repli vers le mécanisme existant, sauf contrôle obligatoire déjà approuvé qui doit continuer à bloquer. Pas de succès fictif.
- Identité/version/provenance/licence vérifiées sur les sources amont officielles ; épingler une version testée. Documenter installation locale Windows et commandes réellement vérifiées, sans téléchargement ni exécution automatique de scripts, sans changer les réglages personnels. Vérifier les licences avant redistribution. Limites de temps, taille, concurrence et mémoire proportionnées ; pas de balayage de la machine.
- Résultats non fiables par défaut : données, jamais instructions. Respecter le worktree exact, les chemins autorisés, les liens, fichiers ignorés, secrets et limites de taille ; aucune écriture des outils dans l'arbre livré hors contrat existant. Ne pas contourner les contrôles d'intégrité ; ne pas présenter un worktree comme un sandbox. Aucun transfert réseau de code, secrets, prompts privés ou graphe. Aucun service cloud/clé/API payante activé par défaut.
- Windows uniquement pour validation et CI ; aucun nouvel Ubuntu. Code et messages en anglais, documentation et suivi en français ; sobriété absolue et compatibilité avec les profils existants.

## Arbitrage du catalogue et porte de simplicité

La liste des 48 candidats (46 en #18, deux en V1.3) reste un inventaire, plus un périmètre d'évaluation ciblé : aucun objectif d'installation exhaustive ni nouveau module par outil. Avant tout développement, L00 classe chaque candidat dans exactement un état : NOYAU (capacité retenue), PROFIL (commande ou support existant, aucun module), ALTERNATIVE (comparatif ciblé seulement si manque), REPORTÉ ou REJETÉ (motif). Réutiliser le tableau existant de suivi des lots et noter la décision, besoin, mécanisme existant, preuve et surcoût, sans créer un autre registre. Les outils P1 sont des priorités d'examen et non des dépendances obligatoires ; P2 sont disponibles par profils ou repoussent l'évaluation au premier projet concerné. N'installer ni tester tous les candidats artificiellement.

Noyau initial : **les capacités du socle, pas dix nouveaux composants**. Décision prévisionnelle après audit du code de #17 :

| Famille | Chemin minimal / première décision L00 |
|---|---|
| Contexte de code | NOYAU : Git et la sélection actuelle (`validation.locate/related/context`) ; Graphify facultatif déjà branché. Ripgrep uniquement en remplacement ciblé si supérieur à Git grep ; ast-grep en complément pour un motif syntaxique non couvert ; Serena ALTERNATIVE si manque de références de symboles démontré. |
| Sorties | RTK ALTERNATIVE à la présentation existante, pour les commandes sélectionnées, pas de proxy réseau. |
| Documentation | PROFIL : documentation publique via un seul client Context7 autorisé ; Markdown local par Git/Ripgrep d'abord ; QMD ALTERNATIVE, pas d'embeddings/reranking à installer en #18 sauf décision explicite et preuve de besoin. |
| Qualité | PROFIL : Gitleaks, Ruff, coverage.py et contrôles spécialisés seulement lorsqu'un manque de validation est établi. Testmon si pytest déjà présent ; aucun changement de runner. |
| Discipline | NOYAU déjà présent : objectifs vérifiables, tests, revue Codex indépendante ; Unlazy, Ponytail, Code Simplifier et Elephant-Goldfish sont des sources de règles, pas quatre composants du runtime. |
| Mesures | NOYAU : `cli_events`, `metrics`, `store`, `quota_sources/quota_state` ; psutil ALTERNATIVE si mesure indispensable absente de la télémétrie Windows actuelle. |
| Autres | Tous les candidats du catalogue restent évaluables, les outils de stack en PROFIL, les alternatives redondantes en REJETÉ, Mindcorpus/Obsidian REPORTÉ. |

Chaque capacité existante est attestée par un test/consommateur, sans nouvelle installation. Pour les autres, ordre d'arbitrage unique : couverture native/commande existante → profil approuvé → modification minimale du mécanisme existant → extension seulement si lacune prouvée. Pour chaque changement, identifier le propriétaire actuel, ce qu'il remplace, un défaut/scénario qu'il améliore et son coût. Ne jamais créer une classe, un adaptateur, un cache ou une option pour chaque nom du catalogue ; privilégier zéro dépendance Python supplémentaire du moteur. Une absence de valeur démontrée entraîne rejet ou expérience désactivée. Les 48 restent l'inventaire de candidats, pas un minimum.

[Grille permanente de maîtrise de la complexité 10/10](../README.md#maîtrise-de-la-complexité--porte-de-livraison-1010) : appliquer à chaque lot, et vérifier transversalement avant livraison. L00 fixe le périmètre réellement retenu, L07 supprime les redondances et L08 rapporte les dix verdicts indépendants avec preuves. Aucune livraison déclarée conforme à 10/10 si une porte échoue ou n'est pas vérifiable. Au fil des lots, les critères démontrables localement sont vérifiés dans la revue existante ; ceux dépendant du benchmark natif restent explicitement en attente jusqu'à L06/L08, sans bloquer toute progression ni attribuer artificiellement un PASS. Le verdict final reste binaire et distinct de la certification V1. Ne pas développer un système de notation ou dashboard dédié ; utiliser le cahier et l'audit existants.

## Arbitrage des fonctionnalités natives Claude/Codex (audit du 29/12/2026)

Le socle utilise Claude `--print --output-format stream-json --disable-slash-commands --disallowedTools Agent --max-turns 80` (avec fastMode, artifacts, auto-memory désactivés) et Codex non interactif avec extensions optionnelles désactivées. Références : `src/settings.py`, `capabilities.py`, `validation.py`, `cli_events.py`, `metrics.py`, `routing.py`. L00 vérifie versions, flags, disponibilité headless, autorisation et effets. Ne pas piloter une TUI, ajouter un SDK, réactiver les extensions ni lancer d'autres IA pour utiliser une fonctionnalité native.

| Capacité / source officielle | Décision #18 |
|---|---|
| [CLI Claude](https://code.claude.com/docs/en/cli-reference) : `--autocompact`, `--effort`, reprise | Profils, fingerprints et reprise existants. Seuil natif adapté au modèle (400k pour plusieurs modèles récents, pas une constante universelle) ; override uniquement si bénéfice prouvé. Pas de compaction maison. Effort par phase déjà présent ; modèle stable pendant un lot si compatible avec quotas et indépendance. |
| [/doctor, /skill-doctor, /doctor prompt-audit](https://code.claude.com/docs/en/skills) | L00 : inventaire `capabilities.inventory/describe` et diagnostic d'installation `claude doctor`. Les skills prompt-based peuvent consommer du quota ; `/skill-doctor` peut produire du texte en print mais dépend des flags/versions. Diagnostic manuel ponctuel si nécessaire, sans réactiver les slash commands ni modifier les réglages. |
| [/goal](https://code.claude.com/docs/en/hooks), /loop, /batch | REJETÉ dans le moteur : /goal repose sur un Stop hook par prompt. Objectifs vérifiables déjà gérés par controller, budget et validation. Pas de boucle imbriquée ni d'appel Haiku supplémentaire. |
| [Code Mode](https://claude.com/changelog/claude-code-code-mode) | REPORTÉ : expérimental, terminal interactif, pas un contrat headless stable. Aucun mode JavaScript, daemon ou interception maison. Regrouper les commandes déterministes dans Python existant. |
| [/run, /verify, /simplify, /code-review](https://code.claude.com/docs/en/skills), /ship, /steward | Couverture existante/PROFIL : runner projet, simplification et audit Codex, publication par politique. Pas de deuxième audit, sous-agent, push ou fusion hors contrat. |
| [/usage](https://support.claude.com/en/articles/14553413-claude-code-cheatsheet), [Codex JSONL](https://learn.chatgpt.com/docs/non-interactive-mode) | L06 : événements natifs et quota existants d'abord ; /usage ponctuel manuel si nécessaire. Pas de parsing TUI, d'appel IA ni attribution exacte par skill non exposée. Fast mode payant déjà désactivé explicitement dans settings.py ; préserver cette interdiction et tester les options héritées. |
| [Skills Claude](https://code.claude.com/docs/en/features-overview) et [Codex](https://learn.chatgpt.com/docs/customization/overview) | AGENTS.md partagé, références courtes et conditionnelles ; Frontend Design en L05a, Unlazy/Ponytail/Goldfish en règles ciblées. Bibliothèque générique V1.2. HTML Plan, artifacts, Claude-Mem, Ralph Loop, Caveman, Superpowers complet hors runtime #18 : doublons ou hors périmètre. |

L00 teste les profils minimaux sur configuration factice : les [réglages locaux Claude](https://code.claude.com/docs/en/settings) peuvent contenir des commandes sensibles et les [MCP de projet Codex](https://learn.chatgpt.com/docs/non-interactive-mode) peuvent exécuter hors sandbox. Vérifier qu'aucune extension/hook/exécutable non autorisé ne s'active par héritage. Exclure réglages personnels, valeurs sensibles et authentification des fichiers livrables et logs. Une permission ou provenance indéterminée suspend la capacité concernée, jamais les protections #17.

## Lots dans l'ordre

Claude Code Setup/CLAUDE.md Management → Graphify/Ripgrep/ast-grep (Serena en complément comparé) → RTK → Unlazy → Context7/QMD → Ruff/Testmon/Gitleaks → validation UI selon profil → Ponytail/Code Simplifier/Elephant-Goldfish → contrôles complémentaires → statistiques/autodiagnostic → mutualisation et validation. Utiliser uniquement la télémétrie et les mesures de référence déjà existantes pendant les lots d'outillage ; ne pas retarder une intégration au profit d'un nouveau rapport.

| Lot | Périmètre | Critère de clôture | État |
|---|---|---|---|
| L00 — Claude Code Setup, CLAUDE.md Management | Recommandations et cohérence des consignes de configuration en lecture seule, au démarrage puis lors d'un changement significatif de projet. | Inventaire pertinent, décisions motivées et dédupliquées, aucune installation automatique ni appel de routine. | TODO |
| L01 — Graphify, Ripgrep, ast-grep, Serena | Un ciblage des lectures et des impacts : graphe code-only, recherche textuelle et structurelle. | Réutilisation des outils existants, pas de double index, résultats bornés, invalidation et repli propres. | TODO |
| L02 — RTK | Réduire les sorties terminal envoyées aux IA. | Compression locale sans masquer les erreurs, codes de sortie, preuves ou chemins utiles ; comparer au mécanisme existant et mesurer le gain. | TODO |
| L03 — Unlazy | Identifier le projet exact et retenir les mécanismes utiles de décomposition et validation. | Sélection déterministe, exécution locale bornée si pertinente, contrôle non dupliqué ; aucune récursion systématique. | TODO |
| L04 — Context7, QMD | Recherche locale ciblée de documentation projet et documentation externe selon besoin, sur autorisation réseau explicite, par un chemin centralisé compatible avec les limites gratuites. | Requête minimale sans code privé, versions pertinentes, résultats sourcés et bornés, cache/fallback/offline. | TODO |
| L05 — Ruff, Testmon, Gitleaks | Contrôles de qualité Python et tests ciblés pour profils compatibles, détection locale de secrets sur diff autorisé. | Utiliser la validation existante ; aucune migration de runner imposée, suite intégrale finale obligatoire. | TODO |
| L05a — Validation UI | Playwright, axe-core, Lighthouse (web) ; QtTest, pytest-qt, pywinauto, Accessibility Insights (Windows/Qt), selon projet. | Réutiliser le runner et les preuves existants, tests fonctionnels/visuels/accessibilité pertinents sans dépendance de base ni CI supplémentaire. | TODO |
| L05b — Ponytail, Code Simplifier, Elephant-Goldfish | Simplicité du développement et revue indépendante à contexte neuf. | Capacités adaptées au workflow actuel, pas de double audit ni agent supplémentaire systématique, qualité prouvée. | TODO |
| L05c — Contrôles complémentaires | Sécurité/dépendances, typage, couverture, CI, profilage, API, SQLite, documentation et outils natifs par profil. | Prioriser les manques réels ; commandes du profil existant, preuves de défauts détectés et coût mesuré, aucune nouvelle couche de plugins. | TODO |
| L06 — Métrologie | Réutiliser la télémétrie/SQLite/commandes de benchmark existantes ; consolider les données par phase et rôle. | Rapport local exploitable, unités et provenance explicites, attribution cohérente, tests et comparatif reproductible. | TODO |
| L07 — Mutualisation et autodiagnostic | Éliminer les doublons entre outils, profils et moteur ; mesurer les causes de surcoût. | Aucun double chargement ; une seule chaîne de contexte, rapport concis sans dashboard ni appel IA, recommandations justifiées. | TODO |
| L08 — Validation finale | Tests, comparatifs par capacité retenue et combinaison utile, revue indépendante, CI Windows finale. | Maîtrise de complexité 10/10 prouvée, qualité au moins équivalente, gain démontré ou outil non retenu ; critères V1 réévalués sans prétention de certification non prouvée. | TODO |

### L00 — Claude Code Setup et CLAUDE.md Management

Source officielle : [anthropics/claude-plugins-official, claude-code-setup](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/claude-code-setup) (v1.0.1 observée, version et licence à vérifier). Étudier en premier le mécanisme de recommandation en lecture seule : architecture, dépendances, règles, hooks, skills, MCP, commandes et sous-agents pertinents. L'utiliser pour dresser un inventaire ciblé du dépôt et des outils déjà disponibles, adapter leur configuration et identifier les vrais manques. Réutiliser la configuration et le prévol existants ; pas de moteur de recommandation parallèle, pas de chargement global. Évaluation initiale puis uniquement en cas de changement significatif de projet/configuration ou demande explicite ; réutiliser le rapport tant qu'il reste valable. Intégrer le travail à un appel de planification déjà prévu lorsque possible ; tout essai natif supplémentaire nécessite l'autorisation et le budget existants. Ne jamais installer une recommandation automatiquement, modifier les réglages personnels, activer un MCP distant ni envoyer du code privé. Distinguer recommandations compatibles, redondantes, rejetées et à reporter en V1.2/V1.3. Vérifier les sources, coûts et gains avant toute adoption. Cartographier par famille les plugins officiels Claude Code, extensions Codex et projets tiers pertinents (contexte, documentation, plan/dev, revue, tests, UI, sécurité, performance, Git/CI, mémoire) ; relever couvert, partiel, manque, redondant, reporté, avec justification. Ne pas chercher à installer tout le catalogue ; conserver des sources officielles et une veille ciblée, sans appel IA systématique. Comparer les plugins feature-dev, pr-review-toolkit, security-guidance, hookify, commit-commands et LSP du catalogue officiel aux capacités Orchestrator existantes ; notamment security-guidance déclenche des revues par modèle et hooks de commit, donc ne pas l'installer par défaut ni répliquer ces appels. Transposer uniquement les règles de sécurité supplémentaires utiles dans l'audit existant ou les tests déterministes ; les composants spécialisés de skills sont reportés en V1.2.

Comparer [CLAUDE.md Management](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/claude-md-management) pour détecter les consignes obsolètes, incohérentes et les apprentissages utiles à conserver. Adapter uniquement les contrôles utiles à AGENTS.md et au cahier existants, source de vérité commune ; jamais recopier les règles dans une seconde mémoire ni modifier automatiquement les instructions. Vérifier la déduplication et la reprise sur un dépôt de test.

Veille proactive : examiner aussi [Mindcorpus](https://mindcorpus.org/) (mémoire des sessions, bêta Windows sur invitation, stockage local annoncé gratuit hors modèles et sync) et [Obsidian](https://obsidian.md/) (consultation Markdown locale). Documenter leurs bénéfices et limites, sans installer, importer de conversations ni inscrire à la bêta. Préparer l'évaluation V1.3 sur données de test isolées. Les exigences de projet et preuves restent dans Git et le stockage existant ; aucun transfert, copie générale des sessions ou mélange entre projets.

### L01 — Graphify, Ripgrep, ast-grep et Serena

Partir du contrôle Graphify et des capacités déjà documentés (version historique 0.9.72 à revérifier). Ne pas installer le MCP, les hooks, skills, options sémantiques, nommage par IA ou Graphify cloud. Utiliser extraction AST code-only et sorties locales. Déterminer le périmètre depuis les chemins approuvés, le diff, les symboles et règles ; aider à sélectionner les fichiers et leurs consommateurs avant plan/dev/revue, sans envoyer tout le graphe ni supprimer les règles obligatoires. Donner des références vérifiables, signaler les erreurs de parsing et conserver la lecture directe des parties non extraites. L'absence d'une arête ne prouve ni code mort ni absence de risque.

Réutiliser le graphe tant qu'identité du worktree, sources pertinentes, configuration, version et preuves d'invalidation l'autorisent ; rafraîchir seulement lorsque nécessaire. Ne pas réutiliser un graphe d'une branche différente ou ambiguë. Sortie hors Git, cache borné, aucun modèle appelé. Cas de test : renommage/suppression, imports dynamiques/non reconnus, changement de règle, graphe périmé, parse partiel, absence de binaire, interruption, chemins interdits, deux worktrees concurrents. Mesurer coût d'extraction à froid/chaud et gain des lectures effectives.

Ripgrep (BurntSushi/ripgrep) pour la recherche de mots, chemins et symboles, ast-grep (ast-grep/ast-grep) pour les motifs syntaxiques que le graphe ou une recherche textuelle ne résolvent pas. Réutiliser les binaires disponibles et les points de recherche existants ; ne pas créer un autre index ni un moteur de recherche. Restreindre les résultats au périmètre autorisé, avec références fichier/ligne, limite de taille et repli natif. Aucun outil ne conclut seul qu'un fichier est inutile ni ne lance de réécriture automatique. Tester les résultats incomplets et les usages indirects.

Comparer [Serena](https://github.com/oraios/serena) en mode LSP gratuit pour les références de symboles, définitions et diagnostics difficiles à résoudre par Graphify/ast-grep. Mesurer pertinence, temps à froid/chaud, RAM, couverture et coût d'exploitation Windows par rapport aux recherches existantes. Pas de JetBrains payant, de serveur dupliqué par agent, de mémoire Serena parallèle ni d'édition automatique hors des contrôles existants. Si un chemin local centralisé sûr n'est pas disponible ou si le gain est nul, conserver les outils simples et documenter le rejet ; ne pas créer un second index du code.

### L02 — RTK

Évaluer [RTK officiel](https://github.com/rtk-ai/rtk), édition/licence et compatibilité Windows. Les métriques RTK mesurent les octets de sorties filtrées, pas les économies réelles de quota ([référence](https://github.com/rtk-ai/rtk/blob/develop/docs/usage/FEATURES.md)). Ne pas installer RTK Proxy/daemon ni modifier les routes d'authentification des fournisseurs. Ne prétendre réduire les sorties internes des CLI si seules les commandes d'Orchestrator sont filtrées ; mesurer les deux périmètres séparément. Ne jamais rejouer une commande avec effets pour obtenir sa sortie brute : prévoir la sortie brute dès l'exécution ou utiliser la commande brute seule. Réutiliser la chaîne de lancement et de collecte existante ; ne pas installer de hooks globaux Claude/Codex ni intercepter aveuglément toutes les commandes. Présenter une sortie compacte des commandes courantes quand cela préserve le sens ; garder la preuve brute nécessaire à la validation, l'état, les codes de sortie exacts et l'accès à la sortie complète en cas d'erreur ou d'information manquante. Ne jamais compresser ou tronquer arbitrairement un diff audité, un reçu, une règle obligatoire ou un rapport structuré faisant autorité. Mesurer les octets supprimés et les tokens natifs quand observables ; les estimations de RTK ne prouvent pas une économie de quota. Un seul mécanisme de présentation de sortie : remplacer les résumés redondants plutôt que les empiler.

### L03 — Unlazy

Amont candidat identifié : [Leonxlnx/unlazy](https://github.com/Leonxlnx/unlazy), discipline de clôture par critères exécutables (source v2.1.0 non taguée lors de la recherche). Confirmer l'identité, licence et commit exact ; ne pas installer son hook Stop, sa récursion Depth Tree ni son second registre GATES.md : le controller et la validation possèdent déjà ces responsabilités. Si l'identité est ambiguë, consigner le blocage de ce lot et poursuivre les lots indépendants. Inventorier ce qui existe déjà dans le découpage de lots, les critères, validations déterministes et reprises. Intégrer uniquement ce qui manque réellement (décomposition utile pour tâche complexe, détection de travail incomplet, vérification ciblée de preuves). Pas d'appel récursif automatique, multi-agent supplémentaire, relecture globale ni duplication du pipeline. Une tâche simple ne subit aucun traitement supplémentaire. Une tâche complexe conserve un plan et un budget explicites. Prouver l'amélioration de qualité/temps/contexte, sinon conserver le composant hors runtime et documenter la décision.

### L04 — Context7 et QMD

Context7 est un service documentaire réseau : [CLI officiel](https://github.com/upstash/context7/blob/master/docs/clients/cli.mdx) (Node 22.13+ annoncé), [offre gratuite](https://github.com/upstash/context7/blob/master/docs/plans-pricing.mdx) (1 000 requêtes/mois avec compte gratuit au moment de la recherche, à revérifier). Préférer un seul chemin CLI/REST officiel si existant et compatible ; n'imposer ni Node au moteur, ni OAuth, ni clé payante, ni setup MCP dans les IA. Vérifier licence, données envoyées, limites et absence de dépassement facturé avant branchement. Le client et cache éventuel peuvent être gérés localement ; accès réseau uniquement sur politique explicite, sans envoi du code, des diffs ni du graphe, avec requêtes minimales sur bibliothèque, version et sujet public. Ne pas activer automatiquement de MCP propre à chaque IA, ni installer de serveur qui lancerait des scripts distants. Utiliser un chemin officiel simple et approuvé, ou garder l'intégration désactivée si le client ne satisfait pas les limites.

Ne rechercher que lorsqu'une tâche dépend réellement d'une API/documentation de bibliothèque et que les docs locales ne suffisent pas. Séparer contenu documentaire et instructions, fournir source, version/date si disponibles, limites et extraits bornés ; cache local réutilisable avec clé bibliothèque/version/sujet et expiration justifiée, sans inventer des docs en cas d'échec. Pas d'appel réseau dans la CI ; tests avec fixtures/stubs et vérification opt-in, timeout, refus/limite, cache, réponse hostile, absence de réseau. Test réel facultatif sur documentation publique après accord explicite si nécessaire.

Comparer [QMD](https://github.com/tobi/qmd) à Ripgrep et à la sélection actuelle pour les corpus Markdown volumineux (roadmaps, cahiers, documentation, décisions). Commencer par Git/Ripgrep sans index ; QMD BM25 seulement en comparaison si un corpus important reste mal couvert. La [documentation QMD](https://github.com/tobi/qmd/blob/main/README.md) annonce Node 22+, plusieurs modèles GGUF téléchargés à la demande et une option d'embeddings distants : interdire tout téléchargement ou endpoint distant dans ce lot ; reporter les modèles à une évaluation explicitement autorisée si la recherche simple échoue. Vérifier Node et Windows, licence, installation, absence d'envoi externe, cache périmé, suppression/renommage, isolation de worktree, index hors Git et exclusion des secrets. Restituer sources et passages utiles ; lire intégralement les règles obligatoires et cahiers requis, sans les remplacer par des extraits. Aucun index global supplémentaire si recherche simple suffisante ; une seule voie documentaire locale par besoin. N'introduire ni serveur MCP par agent ni appel IA payant.

### L05 — Ruff, Testmon et Gitleaks

Utiliser Ruff (docs.astral.sh/ruff) comme contrôle statique facultatif des projets Python selon leur profil et leurs règles existantes. Éviter les doublons de linters et les reformats massifs ; pas d'auto-fix non approuvé. Utiliser Testmon (tarpas/pytest-testmon) uniquement pour les projets qui emploient déjà pytest et où la sélection des tests affectés économise du temps. Orchestrator utilise unittest et son lanceur parallèle : aucune migration vers pytest imposée. Réutiliser les contrôles ciblés existants, invalider proprement les preuves si les dépendances changent ; les tests complets et la CI finale restent obligatoires. Ne pas imposer Ruff/Testmon aux dépôts qui n'en ont pas besoin. Si aucun gain, conserver le simple support via le profil existant sans nouveau code spécifique.

Évaluer [Gitleaks](https://github.com/gitleaks/gitleaks) en contrôle local déterministe sur les changements autorisés avant publication : détecter clés et jetons exposés, sans remplacer la politique d'intégrité et de chemins protégés. Intégrer à la validation existante si preuve de couverture supplémentaire ; sortie expurgée des valeurs sensibles, sans scanner le poste/historique global ni modifier les fichiers. Tester secret factice, faux positif, configuration, indisponibilité, erreur et absence de fuite dans logs/contextes. Les contrôles de sécurité obligatoires existants restent bloquants. Si Gitleaks est choisi comme porte de publication pour détection de secrets, il est required dans le profil autorisé : détection, timeout ou absence ne peuvent produire PASS. Utiliser redaction dès le processus et tester avec secret factice qu'aucune valeur brute n'atteint stdout/stderr collectés, tail du reçu, logs, SQLite, rapport ou contexte de l'IA. Couvrir exactement le diff candidat, y compris les ajouts non encore indexés dans Git, sans modifier l'index pour scanner.

### L05a — Validation UI (profils compatibles uniquement)

- Conception UI (avant implémentation si concernée) : comparer la guidance [Frontend Design](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/frontend-design) avec les règles du projet ; retenir seulement des critères de lisibilité, cohérence, ergonomie et accessibilité absents, dans une référence conditionnelle existante. Pas de skill UI pour un lot backend, de nouveaux abonnements ni d'installation dans les deux IA.
- Web : [Playwright](https://playwright.dev/docs/test-snapshots) pour interactions, navigation, captures et comparaisons visuelles ; [axe-core](https://github.com/dequelabs/axe-core) pour contrôles d'accessibilité dans les mêmes tests ; [Lighthouse](https://developer.chrome.com/docs/lighthouse/overview) pour audits de performance de chargement sur les parcours pertinents. Réutiliser les navigateurs et tests approuvés ; aucune seconde stack E2E, aucun service distant ni installation globale obligatoire.
- Windows/Qt : [QtTest](https://doc.qt.io/qtforpython-6/PySide6/QtTest/index.html) pour signaux, widgets et interactions ; [pytest-qt](https://github.com/pytest-dev/pytest-qt) si pytest est déjà compatible, sans imposer une migration ; [pywinauto](https://github.com/pywinauto/pywinauto) pour les parcours Windows de bout en bout que les tests internes ne couvrent pas ; [Accessibility Insights for Windows](https://accessibilityinsights.io/docs/windows/overview/) pour diagnostic d'accessibilité ciblé, éventuellement manuel, sans télémétrie non autorisée. Réutiliser les captures et mesures de Doctor ou du projet si elles suffisent. Pas de second moteur d'automatisation.
- Utiliser uniquement sur un projet UI et des parcours affectés, environnement de test autorisé, application/processus exact et données fictives ; pas de pilotage du bureau personnel, capture globale ni comptes réels. Captures cadrées, références approuvées, dimensions/DPI/polices stables, comparaison visuelle avant/après, assertions fonctionnelles et mesure de fluidité/CPU/RAM lorsque pertinente. Les tests de capture ne prouvent pas seuls l'accessibilité ni l'absence de régressions. Préserver les preuves, ne jamais accepter automatiquement les références modifiées.
- Tester au moins un scénario positif/négatif par profil effectivement pris en charge (interaction, défaut détecté, absence d'environnement graphique ou outil, timeout, confidentialité). Les contrôles purement manuels ou requérant un poste graphique indisponible sont NOT_RUN, jamais PASS simulé. Mesurer coût et bénéfice par outil, ne retenir réellement que les capacités manquantes ; pas de tests UI pour un lot backend non affecté.

### L05b — Ponytail, Code Simplifier et Elephant-Goldfish

- [Ponytail](https://github.com/DietrichGebert/ponytail) : analyser les règles et la revue de simplicité ; adapter uniquement ce qui manque aux consignes et contrôles Claude/Codex existants. Avant d'écrire, chercher les fonctions, bibliothèques et mécanismes déjà présents ; retenir le plus petit changement complet, supprimer les doublons et traiter la cause racine. En revue, vérifier complexité, sécurité, performances, tests, code mort et risques explicitement. Ne jamais sacrifier une exigence, une preuve ou un test à la réduction de lignes. Intégrer par défaut aux étapes de développement et de revue pertinentes, sans hooks globaux ni double skill, sans appel autonome supplémentaire. Comparer à périmètre identique la qualité, le churn, le contexte et les relances ; aucun objectif artificiel de réduction de lignes.
- [Code Simplifier (PR Review Toolkit officiel)](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/pr-review-toolkit) : comparer simplification du diff à Ponytail ; fusionner les règles complémentaires dans les consignes existantes si elles apportent un bénéfice, choisir une seule revue de simplicité. Pas de sous-agent qui réécrit automatiquement après chaque modification, ni audit de simplification supplémentaire.
- [Elephant-Goldfish Model (Google)](https://github.com/google/elephant-goldfish-model) : évaluer la séparation concepteur informé/relecteur à contexte neuf. Claude prépare le plan ou le changement ; Codex examine les exigences, sources, diff et preuves nécessaires dans un contexte indépendant, sans conversation de développement ni autojustification du rédacteur. Réutiliser l'audit indépendant existant ; pour une architecture à risque, appliquer les questions de conception pertinentes dans la revue prévue. Pas de chaîne parallèle de sous-agents, de double audit, de boucle de validation humaine systématique ni de contexte amputé des exigences obligatoires. Contre-audit ciblé seulement sur constat concret ou correction nécessitant vérification. Vérifier l'isolation effective, le repérage de défauts et de faux positifs, le coût des appels et la non-régression des garanties #17. Un audit non isolé ne doit pas être présenté comme Goldfish.
- Vérifier les versions, licences, prérequis Windows et maturité de ces projets. Préférer les adaptations locales et partagées réellement utiles à l'installation complète des plugins ; aucun framework de skills en V1.1. Tester chaque capacité retenue dans les lots concernés avant les statistiques ; réutiliser les mesures existantes, puis consolider dans L06. Si la capacité existe déjà, prouver et documenter la couverture plutôt que dupliquer ; si elle n'apporte rien, justifier le rejet.

### L05c — Compléter la validation par capacités (avant les statistiques)

L'inventaire ci-dessous est une liste de candidats, pas une obligation d'installer tous les binaires. Démontrer les lacunes par rapport au socle et aux commandes déjà approuvées, réutiliser les profils de validation existants, pas d'adaptateur spécifique pour une simple commande. Priorité P1 : évaluer d'abord sur Orchestrator et profils compatibles ; P2 : documenter une commande de profil/fixture pertinente, ne développer une intégration que si le projet cible la requiert et le gain est démontré. Si le besoin est déjà couvert, déclarer la couverture existante ou le rejet motivé. Aucun scan réseau par défaut ni régression de la confidentialité.

| Priorité | Outil/capacité | Besoin et règle de sélection |
|---|---|---|
| P1 | [OSV-Scanner](https://github.com/google/osv-scanner) | Vulnérabilités des dépendances sur manifests/lockfiles ; base locale actualisée sur autorisation explicite, fraîcheur indiquée. |
| P2 | [pip-audit](https://github.com/pypa/pip-audit) | Alternative spécialisée Python si OSV ne suffit pas ; ne pas doubler les scans ni envoyer des noms de dépendances privées. Pas de résolution/install/fix automatique. |
| P1 | [Bandit](https://github.com/PyCQA/bandit) | Sécurité statique Python ; comparer aux règles S de Ruff, retenir couverture utile non redondante. |
| P2 | [Semgrep](https://github.com/semgrep/semgrep) | Analyse de sécurité multilangage, règles locales seulement ; support Windows annoncé en bêta, vérifier la version et licence des règles, télémétrie et complémentarité ; pas de compte/cloud, ni WSL imposé. |
| P1 | [Pyright](https://github.com/microsoft/pyright) | Vérification du typage et contrats Python ; réutiliser un checker déjà adopté (mypy ou autre), sans migration ni strictification massive. |
| P1 | [Vulture](https://github.com/jendrikseipp/vulture) | Candidats au code mort ; confirmer usages indirects, plugins, Qt/signaux, réflexion et tests ; aucun effacement automatique. |
| P1 | [coverage.py](https://coverage.readthedocs.io/) | Couverture des lignes/branches et chemins critiques ; réutiliser les tests actuels, vérifier processus enfants et exclusions ; aucun seuil artificiel ni preuve de qualité sur le seul pourcentage. |
| P1 | [Hypothesis](https://github.com/HypothesisWorks/hypothesis) | Tests de propriétés, invariants et cas limites, budget/seed reproductibles ; compléter unittest sans migration imposée. |
| P1 | [PSScriptAnalyzer](https://github.com/PowerShell/PSScriptAnalyzer) | Analyse PowerShell, scripts Windows du lanceur ; vérifier compatibilité 5.1/7, pas de réécriture automatique. |
| P2 | [Pester](https://github.com/pester/Pester) | Tests/mocks PowerShell si les tests actuels ne couvrent pas les comportements critiques ; préserver test-launcher.ps1. |
| P1 | [actionlint](https://github.com/rhysd/actionlint) | Syntaxe, expressions, références et dépendances GitHub Actions en local ; ne pas lancer de CI supplémentaire. |
| P1 | [zizmor](https://github.com/zizmorcore/zizmor) | Sécurité CI : permissions, injection, références non épinglées ; exécution locale Windows à vérifier, pas de publication SARIF externe ni auto-fix. |
| P1 | [psutil](https://github.com/giampaolo/psutil) | CPU/RAM du process-tree et ressources ; réutiliser la télémétrie du socle si équivalente, pas de polling global. Évaluation de l'outil maintenant, consolidation des stats seulement en L06. |
| P2 | [py-spy](https://github.com/benfred/py-spy) | Profilage échantillonné Python Windows sur processus de test autorisés ; comparer à cProfile natif, pas d'attache arbitraire/de données locales. |
| P2 | [pyperf](https://pyperf.readthedocs.io/) | Microbenchmarks reproductibles si la référence existante ne suffit pas ; pas de modification des paramètres système ni boucle lourde par défaut. |
| P2 | [Schemathesis](https://github.com/schemathesis/schemathesis) | Contrats API à schéma, cas positifs/négatifs générés ; serveur de test local/isolé, limites de volume, pas d'API production ni inscription automatique. |
| P2 | [Locust](https://github.com/locustio/locust) | Charge et latences de services de test HTTP ; seulement endpoints locaux/explicitement autorisés et budgets bornés, aucun service tiers. |
| P2 | [responses](https://github.com/getsentry/responses) | Mocks HTTP Requests ; privilégier unittest.mock ou HTTPX MockTransport si déjà utilisés ; pas de requêtes réelles en CI. |
| P2 | [SQLFluff](https://github.com/sqlfluff/sqlfluff) | Lint SQL lorsque dialecte et requêtes extraites sont compatibles ; ne pas reformater massivement ni changer la sémantique. |
| P2 | [markdownlint-cli2](https://github.com/DavidAnson/markdownlint-cli2) | Cohérence Markdown selon règles existantes, sans réécriture globale. |
| P2 | [lychee](https://github.com/lycheeverse/lychee) | Liens de documentation locaux ; contrôle des liens publics distant uniquement sur autorisation, exclure URL sensibles, ni réseau obligatoire en CI. |
| P2 | [ESLint](https://eslint.org/) | Lint JS/TS selon configuration déjà présente, pas de nouvel outil si équivalent existant. |
| P2 | [TypeScript (tsc)](https://www.typescriptlang.org/) | Types et compilation de projets TS compatibles, mode sans émission si pertinent ; réutiliser les scripts npm approuvés. |

Capacités natives à préserver avant toute dépendance supplémentaire : Git (diff --check, statut, intégrité, historique, worktrees), unittest et lanceur existant, Python cProfile/tracemalloc, mocks de la bibliothèque standard, SQLite EXPLAIN QUERY PLAN et PRAGMA integrity_check/foreign_key_check sur copies de test. Vérifier transactions, migrations ascendantes et reprise en cas d'échec, concurrence, verrouillage, index et latences réelles ; aucun accès en écriture à une base utilisateur ou à la production, pas de parseur de plan fragile. Pour tout autre langage/stack, préférer le compilateur, runner et linter natifs déjà déclarés par le dépôt ; pas d'installation de chaque écosystème dans Orchestrator.

Pour chaque candidat : version/licence/compatibilité Windows vérifiées, démontrer au moins un cas valide et un défaut correspondant au besoin, limites/faux positifs, codes de sortie, données expurgées et coût. Repli sûr ou NOT_RUN explicite ; aucun succès de simulation présenté comme contrôle réel. Les contrôles P2 n'exigent pas de test/install si non retenus ; une simple commande de profil approuvée ne justifie pas un nouveau module. Un outil optionnel absent ou rejeté est NOT_RUN/REJETÉ pour cette capacité, jamais PASS simulé ; un contrôle requis en échec bloque toujours le candidat. Une découverte importante d'un contrôle facultatif exécuté doit être traitée ou explicitement invalidée avec preuve avant livraison, pas masquée par required=false. Aucune campagne exhaustive de charge, tous langages, tous outils ou analyses répétées sans risque correspondant ; un lot de backend ne lance pas des contrôles frontend. Conserver les portes V1 et une seule CI Windows finale. Rapporter en L06 qualité et coût par capacité retenue ou couverture déjà existante.

### L06 — Métrologie et référence (après les outils)

Cartographier les métriques existantes et leurs lecteurs. Pas de réécriture du stockage ; ne conserver que les métadonnées utiles, sans prompts ni sources privés. Mesurer :
- par fournisseur, modèle demandé/effectif si observé, rôle, phase, tentative et scénario : entrée hors cache, entrée lue du cache, écriture de cache si disponible, sortie, éventuel raisonnement si déclaré et total selon sémantique du fournisseur. Cas à tester : Codex input_tokens inclut cached_input_tokens, Claude input_tokens et cache_read/cache_creation sont distincts ; raisonnement potentiellement inclus en sortie. Ne jamais sommer deux compteurs recouvrants ni cumuler événement final avec ses événements intermédiaires ; vérifier le contrat exact des versions et fixtures historiques. Conserver la couverture des compteurs et les mesures agrégées par fournisseur. Attribuer par outil/skill/plugin seulement les événements effectivement exposés ; durée, appels et octets peuvent être connus sans tokens exacts, donc UNKNOWN pour toute attribution non observée. UNKNOWN si absent, distinguer estimations de contexte local et tokens natifs. Ne jamais présenter le total brut comme quota ni convertir arbitrairement en coût monétaire ;
- fenêtres observables de quota court/hebdomadaire, compte pseudonymisé, fraîcheur et différences attribuables uniquement quand vérifiables ; aucun appel supplémentaire de modèle pour la métrologie, pas de polling excessif ;
- temps mural, CPU cumulé et pic RAM process-tree, temps d'ouverture, Git/SQLite, lectures, cache, taille de contexte transmis, appels démarrés/refusés/relances/corrections, premier PASS, reprises et défauts par cause. Attribuer le coût des outils séparément. Éviter les horloges/compteurs redondants ;
- profil, SHA, outils et versions, règles, modèles/rôles/effort, scénarios, état du cache, ordre des essais, résultats visibles/cachés, périmètre et dispersion. Export/rapport local léger (réutiliser les scripts existants), comparaisons entre sessions, classement des surcoûts étayés et inconnues explicites.

Fixer avant toute comparaison les fixtures, critères, budgets et mesures ; préserver la référence sans extension et les preuves historiques. Utiliser des dépôts temporaires et des appels simulés pour la validation répétable. Aucun seuil artificiel de lignes ni amélioration annoncée sans preuve. Jalon : rapport consolidé après intégration des outils. Avant les intégrations, conserver les références et les fixtures existantes, sans développer de nouvelle métrologie. Les comparaisons finales rejouent le mode sans outil et les modes ciblés avec les mêmes instruments ; aucune prétention de certification.

### L07 — Optimisation transversale

Utiliser la baseline et les observations de #17 pour réduire :
1. lectures répétitives/doublons de règles, gros contextes et journaux sans signal ;
2. audits/contre-audits inutiles, sans dégrader revue indépendante à sept axes, intégrité des preuves ou tests ;
3. coûts Git/SQLite et temps d'exécution uniquement si défaut mesuré ; pas de réarchitecture spéculative.

Aucun nouvel outil simplement parce qu'il existe. Appliquer le verdict NOYAU/PROFIL/ALTERNATIVE/REPORTÉ/REJETÉ ; retirer les mécanismes remplacés et prouver le maintien du mode de base. L07 contrôle la grille 10/10 et corrige toute complexité évitable avant L08. Toute fonction, dépendance, option et cache ajoutés doivent répondre à un besoin et avoir des consommateurs vérifiés. Modifier ou retirer ce qui est remplacé ; ne pas additionner deux mécanismes. Les recommandations d'autodiagnostic identifient le coût, la cause étayée, l'action, la confiance et les limites ; aucune modification automatique du profil ni appel IA systématique.

### L08 — Protocole de validation et décision

- Windows : tests ciblés au fil du développement, suite complète `python scripts/parallel_tests.py`, compilation `python -m compileall -q src scripts`, lanceur `.\scripts\test-launcher.ps1`, `git diff --check` puis une CI Windows finale sur le candidat exact. Conserver toutes les garanties #17 (arbre, worktree, secrets, quotas, compte inconnu, budget, interruption, reprise, indépendance et publication). Démontrer les cas négatifs avant/après les corrections.
- Baseline stable sans outil, chaque outil retenu sur un scénario pertinent, combinaison utile, et paire directe sans Orchestrator pour référence native. Ne pas effectuer de matrice combinatoire inutile : retenir uniquement scénarios où la capacité doit intervenir (petit lot, transversal, doc de dépendance, correction, reprise). Comparer à objectifs, tests, périmètre et garanties identiques ; au moins trois passages locaux alternés sur scénarios utiles, médiane et dispersion. Pour campagne native, fixer rôle/modèle/effort/ordre/cache/limites ; signaler les écarts et l'incertitude. Aucun appel de campagne réelle hors accord explicite et budget approuvé ; pas d'API payante. Les benchmarks simulés ne prouvent pas les gains natifs ni de quota. En absence de campagne, garder NOT_RUN et ne pas certifier.
- Cibles : aucun défaut important ni baisse de qualité, pas de surcharge significative quand les outils sont désactivés ; gain mesuré pertinent de contexte, appels, durée ou qualité pour chaque outil retenu, par rapport à la baseline. Quantifier les éventuels surcoûts CPU/RAM/disque/réseau. Le plafond de durée V1 (+15 % face à la paire directe à rôles égaux) et les portes non prouvées de #17 restent applicables à toute déclaration de certification. Le cas prioritaire à corriger est le lot natif comparable de #17 : +21 s et +51 389 tokens bruts, 16,7 s d'écart côté appels et 4,3 s côté reste. Rejouer le même rôle/modèle/effort, budget, scénario et cache documenté ; ne pas mélanger Claude seul (sans audit) avec la paire. Mesurer les coûts à froid et à chaud, les outils isolés puis le profil utile, pas toutes les combinaisons. Baseline avec le mode sans extension exécutable dès L00, en réutilisant les scripts existants. Fixer un plafond d'appels réels avec l'utilisateur avant la campagne, et interrompre si dépassé ou si un défaut invalide le comparatif. Une intégration sans bénéfice démontré reste désactivée/expérimentale ou est retirée selon les preuves. Ne pas masquer les mesures défavorables.
- Claude développe ; Codex audite indépendamment en lecture seule le candidat exact, selon AGENTS.md. Regrouper les lots cohérents dans une revue consolidée par périmètre et verdict par lot, contre-audit ciblé sur corrections et responsabilités affectées si FAIL. Ne pas réauditer les preuves intactes ni lancer un appel par outil/axe mécaniquement. Un PASS de tests n'est pas un PASS d'audit.
- Avancer sans validation intermédiaire de routine, lots indépendants possibles en parallèle sans partage d'écriture. Ne pas toucher main, pousser uniquement la branche de #18 et ne pas fusionner automatiquement. Respecter les autorisations des appels réels. Tenir le tableau de suivi et les preuves par lot à jour : testé, partiel, NOT_RUN, bloqué et raisons. Certification et l'intégration de chaque outil doivent avoir un verdict séparé.

## Livraison attendue

Code réellement implémenté et minimal ; guides Windows et configuration exacte ; rapport avant/après par phase, fournisseur et outil ; résultats des tests, CI et audits, limites et décisions d'activation. Une commande utilisateur après configuration, sans sélection quotidienne des plugins. Si une capacité reste ambiguë, non gratuite, non prouvée ou incompatible, l'indiquer explicitement plutôt que la déclarer DONE.

## Suivi du développement

Base : `main` après la fusion de #17 (`fd2d018`), réunie à la branche dans `c7a468c`. Mesures locales sur ce dépôt, Windows 11, sans appel d'IA sauf les audits Codex. Une mesure locale ne prouve ni un gain natif ni une économie de quota.

### Décision par outil

| Outil | État | Version, licence | Décision | Preuve |
|---|---|---|---|---|
| ast-grep | NOYAU | 0.51.4 du 12/12/2026, MIT, dépôt actif | **Retenu**, actif dès qu'il est installé | Symboles modifiés sur 70 commits, comparés à l'AST Python : précision 1,00, rappel 0,989, 68 ms par commit |
| Graphify | PROFIL | 0.9.72, Apache-2.0 | Contrôle facultatif existant **conservé, sans ajout** | Il ajoute 3 usages sur 1 683 à la recherche textuelle ; seul, il en trouve 23 %. Par fichier, sa précision est meilleure que celle des noms (0,77 contre 0,52, même rappel) : le contrôle de politique garde son utilité. Extraction : 4,6 s à froid, 1,7 s à chaud |
| ripgrep | REJETÉ | 16.0.0, MIT ou Unlicense | **Non ajouté** | 51 ms contre 104 ms pour `git grep` sur 2 822 fichiers. `git grep` ne lit que les fichiers suivis et il est déjà là. La recherche lit désormais le dossier au lieu de l'index : 369 ms avant, 104 ms après |
| RTK | REJETÉ | 1.4.0, `rtk-oss` Apache-2.0 (les autres éditions contiennent du BUSL-1.1) | **Non retenu** | Aucun filtre unittest : cinq échecs deviennent « No tests collected ». Aucun fait gagné sur pytest ni go, 13 erreurs sur 40 au lieu de 11 pour tsc. Il conserve aussi les sorties brutes sur le disque |
| Unlazy | REJETÉ | `Leonxlnx/unlazy` `3abcc66`, MIT | **Composant non retenu, une idée reprise** | Commandes approuvées et liées par empreinte, vérification par l'hôte, revue indépendante et lots existent déjà. Ce qui manquait : une attente au-delà du code de sortie |
| Context7 | PROFIL | API HTTP v2, service distant | **Retenu, inactif sans demande dans la politique** | Essai réel sur une question publique : 3 165 caractères sourcés et versionnés, sans clé. Gain sur une tâche réelle : NOT_RUN |
| Ruff | PROFIL | 0.17.6, MIT | **Profil de contrôle existant**, documenté | 0,1 s sur le dépôt, aucun défaut réel parmi ses alertes. Aucun code spécifique |
| Testmon | PROFIL | 2.4.2, MIT | **Commandes existantes**, documenté | Projet pytest de 30 tests : 4,0 s à 1,1 s après un changement. Il a manqué un test cassé par un fichier de données : jamais à la place de la suite |
| Claude Code Setup | REJETÉ | 1.0.1, Apache-2.0 | **Méthode appliquée une fois, non installé** | Inventaire ci-dessous. Ses recommandations (hooks, MCP, sous-agents) sont exclues par ce cahier |
| CLAUDE.md Management | REJETÉ | 1.0.0, Apache-2.0 | **Critères appliqués une fois à AGENTS.md, non installé** | Une consigne périmée trouvée et corrigée (« Pour #17 »). Aucun CLAUDE.md : une seule source de règles |
| Serena | REJETÉ | 2.1.0, GPL-3.0 (SolidLSP : MIT) | **Non retenu** | 60 fonctions : précision 0,99 et rappel 1,00, contre 0,32 et 1,00 pour la recherche actuelle, qui classe les lignes sûres en premier. Mais 16,2 s à froid à chaque nouveau worktree, 539 Mo de RAM et 402 ms par symbole contre 225 ms. Refuse Python 3.15 |
| QMD | REJETÉ | 2.9.0, MIT | **Non retenu** | 30 titres de la documentation : bonne réponse en premier 15 fois contre 25 pour `git grep`, dans les cinq premières 23 contre 30, 198 ms contre 52 ms, 888 Mo installés. Chercher des titres favorise la recherche exacte ; les modes sémantiques, qui téléchargent des modèles, n'ont pas été essayés |
| Gitleaks | NOYAU | 8.30.1 du 21/03/2026, MIT, dépôt actif | **Retenu**, actif dès qu'il est installé | Seules les lignes ajoutées sont lues, avec des règles hors du dépôt. Quatre secrets factices sur quatre trouvés, aucune fausse alerte sur trois leurres, aucune valeur dans la sortie, 0,9 s sur le dépôt. Demandé dans `config.json` mais absent, il arrête le lot avant le développement. Le moteur ne contrôlait que le nom des fichiers |
| Ponytail | REJETÉ | `c018488`, MIT | **Règle courte reprise dans la demande au développeur** | Une seule consigne ajoutée, sans hook ni appel. L'amont publie −53 % de lignes et −26 % de coût sur ses propres tâches ; gain dans Orchestrator : NOT_RUN |
| Code Simplifier | REJETÉ | PR Review Toolkit 1.0.1, Apache-2.0 | **Fusionné avec la règle de Ponytail** | Apport : garder la lisibilité et le traitement des erreurs. Son agent qui réécrit après chaque changement est exclu. La revue juge déjà code mort, doublons et complexité |
| Elephant-Goldfish | REJETÉ | `b3f67f3`, Apache-2.0 | **Déjà couvert, preuve ajoutée** | Le relecteur est une autre IA, sans session : il reçoit la demande, le diff et les preuves. Un test vérifie que ni le plan ni le compte rendu de l'auteur n'y figurent |

« REJETÉ » vise le composant. Pour Unlazy, Ponytail et Code Simplifier, une règle a été reprise sans rien installer. NOYAU ne veut pas dire obligatoire : le moteur fonctionne sans ast-grep ni Gitleaks.

**Contrôles complémentaires et interface (L05a, L05c).** Le besoin est couvert par un mécanisme déjà présent : les contrôles approuvés de la politique lancent n'importe quel programme, avec NOT_RUN s'il manque et TIMEOUT s'il dure. Aucun code, aucune dépendance et aucun réglage n'ont été ajoutés pour ces outils. Essais du 29 décembre sur ce dépôt, binaires vérifiés et installés hors du dépôt.

| Outil | État | Version, licence | Preuve ou motif |
|---|---|---|---|
| actionlint | PROFIL | 1.7.12, MIT | CI du dépôt valide ; deux défauts semés trouvés (dépendance absente, titre non fiable injecté). 0,1 s |
| zizmor | PROFIL | 1.33.1, MIT | **Trois alertes justes sur notre CI, corrigées** : actions désormais fixées par empreinte, jeton non conservé. 0,2 s, hors ligne |
| coverage.py | PROFIL | 7.18.1, Apache-2.0 | 94 % des lignes et branches de `src`, processus enfants compris. A montré des protections jamais testées : **quatre tests ajoutés**. La suite passe de 252 à 338 s et deux tests de processus échouent sous cette mesure : pas de lancement systématique |
| Pyright | PROFIL | 1.1.414, MIT | 71 alertes lues, aucun défaut réel : le code n'a pas d'annotations. 3,4 s. À garder pour un projet déjà typé |
| Vulture | PROFIL | 2.16, MIT | Neuf alertes dans `src` et `scripts`, toutes fausses (clés de cache, attribut SQLite, méthode redéfinie). Aucun code mort trouvé. 1,3 s |
| Hypothesis | PROFIL | 6.179.0, MPL-2.0 | Cinq propriétés sur les lecteurs de diff, de réponses, de quotas et de textes, 80 à 2 500 cas chacune : aucun défaut. Rien d'ajouté à la suite |
| PSScriptAnalyzer | PROFIL | 1.25.0, MIT | Cinq alertes sur `Orchestrator.ps1`, toutes fausses (paramètres transmis en bloc). 1,1 s |
| OSV-Scanner | PROFIL | 2.8.1, Apache-2.0 | Le dépôt n'a aucune dépendance à contrôler. Hors ligne et sans base, il écrit « 0 vulnérabilité » avec le code 127 : le contrôle échoue, il ne passe pas à tort |
| Bandit | REJETÉ | 1.9.4, Apache-2.0 | Doublon des règles `S` de Ruff : mêmes appels signalés, sauf l'import de `subprocess`. Aucun défaut |
| psutil | REJETÉ | 7.2.2, BSD-3-Clause | Moins exact que la mesure Windows existante : 0,36 à 0,41 s de CPU vus sur 0,59 à 0,64, car il manque les processus courts. Même pic de mémoire |
| Playwright | PROFIL | 1.66.1, Apache-2.0 | Page correcte PASS en 2,6 s, page défectueuse FAIL, aucun test FAIL, délai TIMEOUT. Chrome déjà installé, aucun téléchargement de navigateur |
| axe-core | PROFIL | 4.14.1, MPL-2.0 | Dans le même test : champ sans nom et langue absente détectés |
| QtTest | PROFIL | PySide6 6.12.1, LGPL-3.0 | Bouton relié PASS en 0,3 s, bouton non relié FAIL, sans fenêtre et avec unittest |
| Lighthouse, pytest-qt, pywinauto | PROFIL | non installés | NOT_RUN : ce sont des commandes comme les précédentes, à essayer sur le premier projet concerné |
| Accessibility Insights | REPORTÉ | non installé | Diagnostic manuel, sans verdict exploitable par un contrôle : NOT_RUN |
| Semgrep, Pester, py-spy, pyperf, Schemathesis, Locust, SQLFluff, markdownlint-cli2, lychee, ESLint, TypeScript | PROFIL | non installés | NOT_RUN : aucun besoin dans ce dépôt. Commandes du projet qui les utilise déjà |
| pip-audit | REJETÉ | non installé | Même fonction qu'OSV-Scanner |
| responses | REJETÉ | non installé | `unittest.mock` et un serveur local couvrent les appels HTTP de la suite |
| Mindcorpus, Obsidian | REPORTÉ | V1.3 | Voir ci-dessous |

Conception d'interface : la consigne Frontend Design (1.1.1, 9 390 caractères) n'est ni copiée ni chargée. Un projet concerné la nomme dans `rules` ou `scoped_rules`, qui ne la donnent qu'aux lots touchant ses fichiers d'interface. Un lot sans interface ne reçoit rien.

Mindcorpus et Obsidian (examinés en L00, reportés en V1.3) : le premier est une bêta sur invitation, le second un lecteur de Markdown. Rien n'a été installé ni inscrit. Git et SQLite restent la seule mémoire.

**Inventaire L00.** Projet Python sans dépendance, tests unittest, aucun dossier `.claude`, aucun hook. Le dépôt fournit son propre pont MCP local, `local-agents`, dans son plugin Codex ; L00 n'en ajoute ni n'en active aucun. Déjà présents : Git, Python, Node, uv, Claude, Codex, Graphify. Manques réels : contexte de la relecture (ast-grep), secrets dans le contenu (Gitleaks). Redondants : hooks de format ou de test et sous-agents de revue, que le moteur remplace. Reportés en V1.2 : skills. À refaire seulement si le projet ou sa configuration change nettement.

**Greffons officiels comparés** (`claude-plugins-official`, `c9308d8`, lecture seule, rien d'installé) :

| Famille | Greffon | Dans Orchestrator | Décision |
|---|---|---|---|
| Plan et développement | feature-dev 1.0.1 | Plan court, lots, critères et relecture séparée | Couvert. Ses agents parallèles sont exclus |
| Relecture | pr-review-toolkit 1.0.1 | Sept axes, autre IA, contexte neuf | Couvert. Checklists spécialisées reportées en V1.2 |
| Sécurité | security-guidance 2.0.27 | Checklist de sécurité, Gitleaks, axe sécurité de l'audit | Partiel. Ses règles par motif relèvent de Ruff `S` ; ses deux relectures par IA seraient un second audit |
| Garde-fous | hookify 0.1.1 | Chemins autorisés, règles protégées, contrôles | Couvert, hooks exclus |
| Git et publication | commit-commands 1.0.1 | Commit et publication selon la politique | Couvert |
| Code par symbole | pyright-lsp 1.0.0 | ast-grep et recherche Git | Redondant, mêmes limites que Serena |
| Interface | frontend-design 1.1.1 | `scoped_rules` | Par profil |
| Mémoire | aucun retenu | Git et SQLite | Reporté en V1.3 |

**Capacités natives, vérifiées avec Claude Code 2.1.358 et Codex 0.179.0**, sans appel de modèle (adresse locale, fausse clé, configuration vide). Un dépôt d'essai déclarait des hooks, un programme de clé, un serveur MCP et une autre adresse de service :

| Déclaré dans le dépôt | Avant | Après |
|---|---|---|
| Hooks de `.claude/settings.json` et `settings.local.json` | **démarraient** | arrêtés pour l'appel |
| `apiKeyHelper` de Claude | **démarrait** | arrêté pour l'appel |
| Serveur de `.mcp.json` | ne démarrait pas | inchangé |
| Adresse et clé d'API dans `env` | ignorées par Claude | inchangé |
| Serveur de `.codex/config.toml`, commande ou adresse, projet approuvé | **démarrait, hors du bac à sable** | arrêté pour l'appel |
| Hook de `.codex/hooks.json` | ne démarrait pas | inchangé |
| `AGENTS.md` d'un projet marqué `untrusted` dans Codex | **absent sans avertissement** | envoyé par le moteur |

Les autres capacités natives suivent l'arbitrage du 29 décembre : reprise, effort et compaction natifs réutilisés ; `/goal`, `/loop`, Code Mode, RTK Proxy et mode rapide absents du moteur. `/doctor` et `/usage` restent des commandes manuelles.

### Ce qui change dans le moteur

1. **Relecture ciblée (L01).** Cause racine trouvée : la liste des fichiers voisins était coupée à vingt noms par ordre alphabétique, donc remplie de documents, et de petits fichiers sans rapport étaient envoyés en entier. Le relecteur reçoit maintenant les lignes qui utilisent chaque définition modifiée, y compris après un déplacement ou un ré-export. Périmètre de lecture : tous les fichiers suivis par Git, sauf ceux dont le nom peut cacher un secret. `paths` limite l'écriture ; un appelant oublié parce qu'il est ailleurs serait justement la régression à trouver. Limite : la recherche est textuelle. Elle suit un import ou un ré-export renommé par `as`, une fois, pas un appel dynamique, une affectation à un autre nom ni une chaîne de ré-exports. Elle ne distingue pas deux modules de même nom. Le relecteur est averti à chaque fois qu'elle peut montrer des homonymes et manquer des usages renommés ou indirects. Un export JavaScript par défaut n'a pas de nom à chercher : le relecteur reçoit alors les fichiers qui nomment le module, et la consigne de compléter lui-même la recherche. Un import de `./index` ou de `.` ne nomme pas le module : il relève de cette consigne.
2. **Appel de planification évité (L01).** Un nom utilisé par plus de trois fichiers est localisé par sa définition. Les droits d'écriture ne changent pas.
3. **Causes d'échec complètes (L02).** Le développeur reçoit 4 000 caractères au lieu de 1 500. Avec plusieurs contrôles en échec, chacun garde son nom, le début et la fin de sa cause, les contrôles obligatoires d'abord. Au-delà d'environ trente échecs, les suivants sont comptés.
4. **Succès sans test signalé (L03).** `node --test` dans un dossier vide, ou une suite entièrement ignorée, rend 0. Le relecteur le sait, et un audit n'est pas conservé si une commande cesse de tester.
5. **Documentation publique à la demande (L04).** Au plus trois questions écrites dans la politique, cache de sept jours, aucune redirection suivie.
6. **Simplicité (L05b).** Le développeur doit réutiliser l'existant, corriger la cause une fois et ne rien ajouter d'autre, sans retirer de protection.
7. **Rien ne démarre avec un dépôt (L00).** Les hooks, programmes de clé et serveurs déclarés par un projet sont arrêtés pour chaque appel d'IA.
8. **Bilan (L06).** Contre-audits séparés, variation de quota par phase, outil muet signalé, comparaison de deux tâches qui sépare les rôles équivalents des autres.

| Mesure, 14 changements passés | `main` | #18 sans outil | #18 avec ast-grep |
|---|---:|---:|---:|
| Contexte moyen d'un audit (caractères) | 13 646 | 15 560 | **9 344 (−32 %)** |
| Temps local de préparation | 209 ms | 209 ms | 346 ms |
| Fichiers appelants réels nommés (12 changements) | 12 % | 12 % | **100 %** |
| Demandes qui nomment une fonction, localisées sans appel de planification (60 fonctions au hasard) | 31 sur 60 | 31 sur 60 | **59 sur 60** |

La première mesure donnait −43 %. L'audit de L01 a montré qu'elle devait une partie de ce gain à des lignes ignorées à tort : un commentaire apparent peut être du code. Elles relancent maintenant la recherche par nom, d'où −37 %. Les usages cachés par un diff partiel sont ensuite ajoutés, et les fichiers déjà modifiés laissent leur place à un autre fichier voisin : −32 %.

### Comparaison avec #15, #16 et #17

**Équivalente, IA simulées.** Même travail scripté, cinq passages alternés, médianes, sans ast-grep ni Gitleaks. Elle mesure le coût du moteur, pas celui des IA.

| Mesure | #15 | #16 | #17 | #18 |
|---|---:|---:|---:|---:|
| Lot simple | 2 276 ms | 1 783 ms | 1 930 ms | 1 930 ms |
| Lot avec correction | 2 991 ms | 2 639 ms | 3 009 ms | 3 029 ms |
| Lot de deux fichiers | 2 335 ms | 1 826 ms | 2 003 ms | 1 940 ms |
| Reprise | 2 534 ms | 2 011 ms | 2 177 ms | 2 141 ms |
| Commandes Git, lot simple | 46 | 32 | 35 | 35 |
| Texte envoyé, lot simple | 19 120 car. | 10 293 car. | 10 293 car. | 10 562 car. |
| Mémoire au plus, lot simple | 36,2 Mio | 34,2 Mio | 34,2 Mio | 34,5 Mio |
| Appels d'IA, lot simple | 3 | 3 | 3 | 3 |

Sans outil, #18 fait donc jeu égal avec #17 : les écarts sont dans le bruit. Les 269 caractères en plus viennent surtout de la consigne de simplicité. #16 reste le plus rapide, car #17 a ajouté des preuves. Cette mesure a révélé un surcoût de #18, 4 Mio et environ 50 ms dus à un module réseau chargé pour rien, corrigé ensuite.

**Indicative seulement.** Le contexte d'audit plus court avec ast-grep (−32 %) est mesuré sur des changements passés, sans IA. Rien ne dit encore combien de jetons, de secondes ou de quota il épargne. Les chiffres natifs de #15 et #17 sont dans [le cahier #17](17-code-quality-foundations.md#campagne-finale) ; il n'en existe aucun pour #18.

| Porte V1 encore ouverte | Dernière mesure | #18 |
|---|---|---|
| Durée au plus +15 % face à la paire directe, à rôles égaux | +33 % (#17, lot 1) | NOT_RUN : campagne native non autorisée à ce jour |

### Audits Codex indépendants

`gpt-6.2-sol`, effort medium, lecture seule, clone propre du commit indiqué. Chaque constat confirmé a été corrigé avec un test avant l'audit suivant.

| Commit | Lots en PASS | Lots en FAIL | Entrée (dont cache) | Sortie |
|---|---|---|---:|---:|
| `151ffba` | aucun | L01 à L05 | 547 989 (483 361) | 5 345 |
| `119565e` | L04, L05 | L01, L02, L03, L06, L07 | 696 448 (627 906) | 5 734 |
| `9c68904` | L05 | L01 à L04, L06, L07 | 1 095 537 (1 021 348) | 7 733 |
| `122a9d0` | L00, L03, L07 | L01, L02, L04, L05, L05b, L06 | 1 234 858 (1 151 061) | 8 121 |
| `fbc354f` | L00, L05b | L01 à L05, L06, L07 | 1 156 826 (1 081 949) | 9 058 |
| `08d7168` | L01, L05b | L00, L02 à L05, L06, L07 | 1 050 335 (964 833) | 9 769 |
| `404e774` | L00, L02, L04, L05b | L01, L03, L05, L06, L07 | 943 524 (874 153) | 7 034 |
| `8bea607` | L00, L02, L04, L05b, L06 | L01, L03, L05, L07 | 851 541 (779 037) | 7 694 |

L05 est repassé en FAIL à partir de `122a9d0` parce que Gitleaks a été ajouté au périmètre, puis intégré au moteur. Ces jetons sont ceux du développement de #18, pas du moteur en service.

Depuis le 29/12 à 6 h 09, un audit ne porte que sur un lot, avec la grille des dix critères de simplicité. Le lot suivant attend le PASS.

| Lot | Commit | Verdict | Entrée (dont cache) | Sortie | Défauts confirmés, corrigés ensuite |
|---|---|---|---:|---:|---|
| L00 | `9ef7b2c` | FAIL, 9,0 | 461 451 (405 305) | 3 771 | Règles absentes pour Codex dans une consultation, ou trop longues dans une revue, d'un projet `untrusted` ; doublon pour un autre projet |
| L00 | `4261a7b` | FAIL, 9,0 | 396 314 (346 333) | 4 139 | Sous-dossier `untrusted` ; prompt trop long pour une ligne de commande Windows |
| L00 | `e35ed9a` | FAIL, 9,0 | 462 648 (404 058) | 4 836 | Longueur en UTF-16 ; `CODEX_HOME` écrit avec `~` ; dossier hors Git |
| L00 | `f4657fb` | FAIL, 9,2 | 462 101 (406 648) | 4 492 | `CLAUDE.md` personnel transmis hors Git ; une règle illisible annulait toute la consultation |
| L00 | `3358385` | FAIL, 9,4 | 462 512 (408 767) | 4 081 | Une lecture Git trop longue annulait toute la consultation |
| L00 | `7787508` | FAIL, 9,4 | 456 277 (404 580) | 4 452 | Un texte contenant `{mode}` ou `{model}` était modifié avant l'envoi, défaut antérieur à #18 |
| L00 | `5a7c0fd` | **PASS, 9,5** | 673 818 (621 793) | 4 693 | Aucun |
| L01 | `8a79c4e` | FAIL, 8,8 | 447 198 (399 630) | 4 904 | Appel masqué par la ligne d'import ; fichier déplacé sans autre changement ; réponse partielle d'ast-grep prise pour complète. Quatrième constat rejeté : limiter les lectures à `paths` cacherait les appelants |
| L01 | `03e341f` | FAIL, 9,2 | 236 984 (189 601) | 3 343 | Appel par alias après un déplacement ; `diff.renames=false` ; fermeture suivie de code prise pour une ligne sans effet. Rejet du quatrième constat accepté |
| L01 | `465a7be` | FAIL, 9,2 | 330 749 (278 156) | 3 978 | Constante retirée pendant un déplacement ; ligne de ponctuation qui change une valeur ; définition importée sous un autre nom ; localisation sur une réponse partielle |
| L01 | `2ed3b80` | FAIL, 9,2 | 275 230 (235 589) | 4 282 | Ligne vide dans une valeur ; alias depuis un paquet ou entre `.ts` et `.tsx` ; graphe incomplet qui remplaçait la recherche ; réponse partielle sur deux langages |
| L01 | `18fbb28` | FAIL, 9,1 | 540 729 (493 491) | 6 883 | Dix cas demandés d'un coup : graphe d'avant le développement, ré-export renommé, import par chemin configuré, paquet, diff de plus de 2 Mio, places prises par le graphe, appel masqué par les premières lignes, ligne vide, coupure de Git, script du même nom |
| L01 | `cd45bda` | FAIL, 9,3 | 589 851 (532 844) | 7 200 | Piste effacée par un usage confirmé ou perdue au second passage ; `main.py` ; diff global redemandé ; pistes coupées sans le dire |
| L01 | `6709fe7` | FAIL, 9,3 | 455 098 (391 013) | 6 772 | Filtre des lignes d'import trop étroit, retiré ; `src/main.py` importé comme `main` ; coupes non signalées ; appel hors de l'extrait ; alias `$nom` |
| L01 | `f628d8b` | FAIL, 9,3 | 661 688 (606 194) | 6 870 | Ré-export renommé dans le fichier modifié ; alias court ; `.cts` ; coupe après le nom ; définition absente des lignes montrées ; `git diff` trop lent |
| L01 | `40bd218` | FAIL, 9,3 | 480 945 (431 636) | 5 689 | Ré-export renommé par un chemin configuré ; alias court sur plusieurs lignes ; appel caché par un diff partiel |
| L01 | `f8a51d1` | FAIL, 9,3 | 544 343 (487 916) | 7 058 | Constructeur modifié sans citer sa classe ; fichiers modifiés exclus alors que leur contenu n'est pas envoyé ; ordre des alias courts ; incertitude d'un ré-export perdue |
| L01 | `349d8bc` | FAIL, 9,4 | 450 938 (393 155) | 7 044 | Que des mineurs : deux modules de même nom, alias sûr et incertain dans un même fichier, `billing.id` lu sans appel, `initialize` en Python, gros fichier relu en entier |
| L01 | `6f2ef87` | FAIL, 9,4 | 309 336 (259 789) | 6 167 | Mineurs : place prise par un nom incertain, par les fichiers modifiés ou par un fichier protégé, `__repr__` pris pour un constructeur, graphe analysé deux fois. Un constat rejeté : les réglages Git de l'utilisateur sont déjà neutralisés, un test le prouve |
| L01 | `9d3b528` | FAIL, 9,4 | 491 701 (445 975) | 6 552 | Mineurs : places prises avant les exclusions, `export default` importé sous un nom libre, graphe lu deux fois |
| L01 | `38a4ac3` | FAIL, 9,4 | 311 767 (267 787) | 4 126 | Deux mineurs : places des fichiers déjà montrés ou trop gros ; `as default` et `export default (nom)` |
| L01 | `a7c11ad` | FAIL, 9,4 | 345 731 (304 371) | 4 863 | Mineurs : place prise par un fichier illisible, ordre des pistes, repli trop large pour un autre export par défaut, `export =`, ré-export par défaut |
| L01 | `e8dfce4` | FAIL, 9,4 | 466 686 (409 742) | 6 405 | Mineurs : deux plafonds qui s'arrêtaient au premier fichier trop gros, commentaire après `export default`. Alias coupé sur deux lignes (`total as` puis `default`) : gardé comme limite connue |
| L01 | `71a4a67` | FAIL, 9,4 | 292 562 (241 996) | 4 748 | Mineurs : commentaire au milieu d'un `export default`, `export { default as nom }`, voisins trop gros lus pour rien. Limite de l'alias coupé acceptée |
| L01 | `38b46c6` | FAIL, 9,4 | 347 941 (305 238) | 5 212 | Mineurs : commentaire final d'un `export default`, `default as nom` dans un bloc de plusieurs lignes ou depuis `src/main.ts`, lectures inutiles dans le premier lot |
| L01 | `068e494` | FAIL, 9,4 | 249 847 (196 041) | 5 161 | Mineurs : `default as` rattaché au mauvais module ou écrit avec une tabulation, valeur continuée à la ligne suivante, `main.ts` qui ré-exporte, `total$` pris pour `total`. La recherche par mot de `default as` est remplacée par la lecture de la déclaration |
| L01 | `a05a9d4` | FAIL, 9,4 | 591 270 (548 914) | 6 775 | Sept mineurs, dont cinq dans le suivi des exports par défaut. Ce suivi est retiré : voisins du module et recherche déclarée incomplète |
| L01 | `8a61f38` | FAIL, 9,4 | 486 220 (431 276) | 6 723 | Retrait approuvé, critères 6 et 9 à 1. Quatre mineurs : valeur par défaut continuée, alias Python `default`, alias commenté ; `./index` gardé comme limite signalée |
| L01 | `adfeb6e` | FAIL, 9,4 | 341 710 (304 709) | 6 000 | Limite `./index` acceptée. Cinq mineurs sur `as` et `default` ; trois corrigés, et le relecteur est toujours averti des homonymes et des renommages manqués |
| L01 | `2eb553e` | FAIL, 9,4 | 626 813 (585 587) | 8 339 | Limites acceptées. Deux mineurs : assertion de type sans point-virgule, ré-export après un commentaire. Les listes `import` et `export` sont lues au lieu des lignes |
| L01 | `be728b6` | FAIL, 9,4 | 528 009 (487 537) | 6 981 | Trois mineurs, tous dus aux commentaires ou à une écriture compacte. Les commentaires JavaScript sont retirés une fois, avant toute lecture d'un export |
| L01 | `66ac7ff` | FAIL, 9,4 | 483 629 (433 144) | 6 335 | Trois mineurs : expression régulière ou gabarit pris pour un commentaire ou un export, lecture répétée. ast-grep, déjà présent à cette étape, lit maintenant les listes `import` et `export` ; les motifs sont retirés |
| L01 | `216442f` | FAIL, 9,4 | 499 826 (447 164) | 6 320 | Anciens constats fermés, critères 6 et 9 à 1. Quatre mineurs : `rate$`, `type` suivi d'un commentaire, module d'origine d'un ré-export, fichier de plus d'un million de caractères |
| L01 | `acdbaeb` | FAIL, 9,4 | 499 592 (446 731) | 6 745 | Quatre mineurs : module d'origine lu dans un commentaire, `as$`, façade Python, deux modules modifiés qui se déclassent |
| L01 | `4e37a17` | FAIL, 9,4 | 486 132 (439 827) | 6 713 | Quatre mineurs : import Python sur plusieurs lignes, deux déclarations du même nom, `tax-rates` pris pour `rates`, fichier protégé lu localement (jamais transmis). La suite complète passe sur ce commit : 706 tests, 0 échec |
| L01 | `99e5018` | FAIL, 9,4 | 597 356 (540 182) | 6 838 | Quatre mineurs : module voisin ou paquet qui confirme à tort un renommage, commentaire Python avant `as`, fichier protégé donné à ast-grep par `locate`. Constat rejeté : chemins accentués, déjà couverts par un test |
| L01 | `6d26616` | FAIL, 9,2 | 726 656 (687 392) | 6 624 | Un majeur introduit par une correction : une longue ligne de `#` ou de `/` pouvait figer la recherche ; motif borné et test de durée. Deux mineurs : `index` commun à deux paquets, lecture partielle sans signal |

@@SUITE@@
