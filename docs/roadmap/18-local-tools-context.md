# 18 — V1.1 : outils de contexte locaux, puis statistiques

## Résultat attendu

Évaluer Claude Code Setup dès le démarrage, intégrer Graphify, Ripgrep, ast-grep, RTK, Unlazy et Context7, ainsi que Ruff et Testmon pour les projets compatibles, puis adapter les mécanismes utiles de Ponytail et Elephant-Goldfish ; compléter par l'évaluation ciblée de QMD, Serena, Gitleaks, CLAUDE.md Management et Code Simplifier, de façon simple dans le moteur autonome Claude + Codex afin de réduire le contexte inutile, les appels/relectures évitables et le coût de développement, sans diminuer la qualité ni les garanties du moteur. Préserver la commande unique, les profils existants, la revue indépendante et la possibilité de fonctionner sans aucun outil supplémentaire.

Décision du mainteneur : les intégrations d'outils passent avant le développement des statistiques et de l'autodiagnostic, dans #18. Conserver les mesures disponibles du socle #17 et les mécanismes de benchmark déjà présents ; aucun chantier de métrologie préalable. Les statistiques consolidées viennent après les outils. Les jalons restent séparés et comparables. #17 est la base de travail et reste non certifiée ; ne pas effacer ses réserves ni appeler la préparation #18 une certification. La PR est empilée sur #17 tant que celle-ci n'est pas intégrée. Réaligner sur le socle accepté avant livraison, sans fusion automatique. Seules les capacités ciblées des outils listés ci-dessous sont incluses ici ; le système générique de skills, ECC, autres IA, modèles locaux et interface restent hors périmètre. Mindcorpus et Obsidian sont examinés en L00 pour les besoins de mémoire, mais leur intégration éventuelle relève de V1.3, après preuve de maturité et d'utilité ; aucune dépendance nouvelle à un produit bêta ni collecte générale des conversations dans #18.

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

## Lots dans l'ordre

Claude Code Setup/CLAUDE.md Management → Graphify/Ripgrep/ast-grep (Serena en complément comparé) → RTK → Unlazy → Context7/QMD → Ruff/Testmon/Gitleaks → Ponytail/Code Simplifier/Elephant-Goldfish → statistiques/autodiagnostic → mutualisation et validation. Utiliser uniquement la télémétrie et les mesures de référence déjà existantes pendant les lots d'outillage ; ne pas retarder une intégration au profit d'un nouveau rapport.

| Lot | Périmètre | Critère de clôture | État |
|---|---|---|---|
| L00 — Claude Code Setup, CLAUDE.md Management | Recommandations et cohérence des consignes de configuration en lecture seule, au démarrage puis lors d'un changement significatif de projet. | Inventaire pertinent, décisions motivées et dédupliquées, aucune installation automatique ni appel de routine. | TODO |
| L01 — Graphify, Ripgrep, ast-grep, Serena | Un ciblage des lectures et des impacts : graphe code-only, recherche textuelle et structurelle. | Réutilisation des outils existants, pas de double index, résultats bornés, invalidation et repli propres. | TODO |
| L02 — RTK | Réduire les sorties terminal envoyées aux IA. | Compression locale sans masquer les erreurs, codes de sortie, preuves ou chemins utiles ; comparer au mécanisme existant et mesurer le gain. | TODO |
| L03 — Unlazy | Identifier le projet exact et retenir les mécanismes utiles de décomposition et validation. | Sélection déterministe, exécution locale bornée si pertinente, contrôle non dupliqué ; aucune récursion systématique. | TODO |
| L04 — Context7, QMD | Recherche locale ciblée de documentation projet et documentation externe selon besoin, sur autorisation réseau explicite, par un chemin centralisé compatible avec les limites gratuites. | Requête minimale sans code privé, versions pertinentes, résultats sourcés et bornés, cache/fallback/offline. | TODO |
| L05 — Ruff, Testmon, Gitleaks | Contrôles de qualité Python et tests ciblés pour profils compatibles, détection locale de secrets sur diff autorisé. | Utiliser la validation existante ; aucune migration de runner imposée, suite intégrale finale obligatoire. | TODO |
| L05b — Ponytail, Code Simplifier, Elephant-Goldfish | Simplicité du développement et revue indépendante à contexte neuf. | Capacités adaptées au workflow actuel, pas de double audit ni agent supplémentaire systématique, qualité prouvée. | TODO |
| L06 — Métrologie | Réutiliser la télémétrie/SQLite/commandes de benchmark existantes ; consolider les données par phase et rôle. | Rapport local exploitable, unités et provenance explicites, attribution cohérente, tests et comparatif reproductible. | TODO |
| L07 — Mutualisation et autodiagnostic | Éliminer les doublons entre outils, profils et moteur ; mesurer les causes de surcoût. | Aucun double chargement ; une seule chaîne de contexte, rapport concis sans dashboard ni appel IA, recommandations justifiées. | TODO |
| L08 — Validation finale | Tests, comparatifs par outil et combinaison utile, revue indépendante, CI Windows finale. | Qualité au moins équivalente, gain démontré ou outil non retenu ; critères V1 réévalués sans prétention de certification non prouvée. | TODO |

### L00 — Claude Code Setup et CLAUDE.md Management

Source officielle : [anthropics/claude-plugins-official, claude-code-setup](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/claude-code-setup) (v1.0.1 observée, version et licence à vérifier). Étudier en premier le mécanisme de recommandation en lecture seule : architecture, dépendances, règles, hooks, skills, MCP, commandes et sous-agents pertinents. L'utiliser pour dresser un inventaire ciblé du dépôt et des outils déjà disponibles, adapter leur configuration et identifier les vrais manques. Réutiliser la configuration et le prévol existants ; pas de moteur de recommandation parallèle, pas de chargement global. Évaluation initiale puis uniquement en cas de changement significatif de projet/configuration ou demande explicite ; réutiliser le rapport tant qu'il reste valable. Intégrer le travail à un appel de planification déjà prévu lorsque possible ; tout essai natif supplémentaire nécessite l'autorisation et le budget existants. Ne jamais installer une recommandation automatiquement, modifier les réglages personnels, activer un MCP distant ni envoyer du code privé. Distinguer recommandations compatibles, redondantes, rejetées et à reporter en V1.2/V1.3. Vérifier les sources, coûts et gains avant toute adoption.

Comparer [CLAUDE.md Management](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/claude-md-management) pour détecter les consignes obsolètes, incohérentes et les apprentissages utiles à conserver. Adapter uniquement les contrôles utiles à AGENTS.md et au cahier existants, source de vérité commune ; jamais recopier les règles dans une seconde mémoire ni modifier automatiquement les instructions. Vérifier la déduplication et la reprise sur un dépôt de test.

Veille proactive : examiner aussi [Mindcorpus](https://mindcorpus.org/) (mémoire des sessions, bêta Windows sur invitation, stockage local annoncé gratuit hors modèles et sync) et [Obsidian](https://obsidian.md/) (consultation Markdown locale). Documenter leurs bénéfices et limites, sans installer, importer de conversations ni inscrire à la bêta. Préparer l'évaluation V1.3 sur données de test isolées. Les exigences de projet et preuves restent dans Git et le stockage existant ; aucun transfert, copie générale des sessions ou mélange entre projets.

### L01 — Graphify, Ripgrep, ast-grep et Serena

Partir du contrôle Graphify et des capacités déjà documentés (version historique 0.9.72 à revérifier). Ne pas installer le MCP, les hooks, skills, options sémantiques, nommage par IA ou Graphify cloud. Utiliser extraction AST code-only et sorties locales. Déterminer le périmètre depuis les chemins approuvés, le diff, les symboles et règles ; aider à sélectionner les fichiers et leurs consommateurs avant plan/dev/revue, sans envoyer tout le graphe ni supprimer les règles obligatoires. Donner des références vérifiables, signaler les erreurs de parsing et conserver la lecture directe des parties non extraites. L'absence d'une arête ne prouve ni code mort ni absence de risque.

Réutiliser le graphe tant qu'identité du worktree, sources pertinentes, configuration, version et preuves d'invalidation l'autorisent ; rafraîchir seulement lorsque nécessaire. Ne pas réutiliser un graphe d'une branche différente ou ambiguë. Sortie hors Git, cache borné, aucun modèle appelé. Cas de test : renommage/suppression, imports dynamiques/non reconnus, changement de règle, graphe périmé, parse partiel, absence de binaire, interruption, chemins interdits, deux worktrees concurrents. Mesurer coût d'extraction à froid/chaud et gain des lectures effectives.

Ripgrep (BurntSushi/ripgrep) pour la recherche de mots, chemins et symboles, ast-grep (ast-grep/ast-grep) pour les motifs syntaxiques que le graphe ou une recherche textuelle ne résolvent pas. Réutiliser les binaires disponibles et les points de recherche existants ; ne pas créer un autre index ni un moteur de recherche. Restreindre les résultats au périmètre autorisé, avec références fichier/ligne, limite de taille et repli natif. Aucun outil ne conclut seul qu'un fichier est inutile ni ne lance de réécriture automatique. Tester les résultats incomplets et les usages indirects.

Comparer [Serena](https://github.com/oraios/serena) en mode LSP gratuit pour les références de symboles, définitions et diagnostics difficiles à résoudre par Graphify/ast-grep. Mesurer pertinence, temps à froid/chaud, RAM, couverture et coût d'exploitation Windows par rapport aux recherches existantes. Pas de JetBrains payant, de serveur dupliqué par agent, de mémoire Serena parallèle ni d'édition automatique hors des contrôles existants. Si un chemin local centralisé sûr n'est pas disponible ou si le gain est nul, conserver les outils simples et documenter le rejet ; ne pas créer un second index du code.

### L02 — RTK

Évaluer le projet officiel rtk-ai/rtk, son édition/licence et sa compatibilité Windows. Réutiliser la chaîne de lancement et de collecte existante ; ne pas installer de hooks globaux Claude/Codex ni intercepter aveuglément toutes les commandes. Présenter une sortie compacte des commandes courantes quand cela préserve le sens ; garder la preuve brute nécessaire à la validation, l'état, les codes de sortie exacts et l'accès à la sortie complète en cas d'erreur ou d'information manquante. Ne jamais compresser ou tronquer arbitrairement un diff audité, un reçu, une règle obligatoire ou un rapport structuré faisant autorité. Mesurer les octets supprimés et les tokens natifs quand observables ; les estimations de RTK ne prouvent pas une économie de quota. Un seul mécanisme de présentation de sortie : remplacer les résumés redondants plutôt que les empiler.

### L03 — Unlazy

Le nom seul ne spécifie pas un dépôt/version. Vérifier l'amont attendu, sa licence et capacités ; ne pas substituer un projet homonyme ni exécuter un hook opaque. Si l'identité est ambiguë, consigner le blocage de ce lot et poursuivre les lots indépendants. Inventorier ce qui existe déjà dans le découpage de lots, les critères, validations déterministes et reprises. Intégrer uniquement ce qui manque réellement (décomposition utile pour tâche complexe, détection de travail incomplet, vérification ciblée de preuves). Pas d'appel récursif automatique, multi-agent supplémentaire, relecture globale ni duplication du pipeline. Une tâche simple ne subit aucun traitement supplémentaire. Une tâche complexe conserve un plan et un budget explicites. Prouver l'amélioration de qualité/temps/contexte, sinon conserver le composant hors runtime et documenter la décision.

### L04 — Context7 et QMD

Context7 n'est pas supposé hors ligne : vérifier les interfaces officielles, la licence, les exigences d'authentification, limites gratuites et modalités de confidentialité avant branchement. Le client et cache éventuel peuvent être gérés localement ; accès réseau uniquement sur politique explicite, sans envoi du code, des diffs ni du graphe, avec requêtes minimales sur bibliothèque, version et sujet public. Ne pas activer automatiquement de MCP propre à chaque IA, ni installer de serveur qui lancerait des scripts distants. Utiliser un chemin officiel simple et approuvé, ou garder l'intégration désactivée si le client ne satisfait pas les limites.

Ne rechercher que lorsqu'une tâche dépend réellement d'une API/documentation de bibliothèque et que les docs locales ne suffisent pas. Séparer contenu documentaire et instructions, fournir source, version/date si disponibles, limites et extraits bornés ; cache local réutilisable avec clé bibliothèque/version/sujet et expiration justifiée, sans inventer des docs en cas d'échec. Pas d'appel réseau dans la CI ; tests avec fixtures/stubs et vérification opt-in, timeout, refus/limite, cache, réponse hostile, absence de réseau. Test réel facultatif sur documentation publique après accord explicite si nécessaire.

Comparer [QMD](https://github.com/tobi/qmd) à Ripgrep et à la sélection actuelle pour les corpus Markdown volumineux (roadmaps, cahiers, documentation, décisions). Commencer par recherche textuelle BM25 locale ; n'évaluer embeddings/reranking locaux que sur besoin mesuré et avec modèles téléchargés explicitement/ressources bornées. Vérifier Node et Windows, licence, installation, absence d'envoi externe, cache périmé, suppression/renommage, isolation de worktree, index hors Git et exclusion des secrets. Restituer sources et passages utiles ; lire intégralement les règles obligatoires et cahiers requis, sans les remplacer par des extraits. Aucun index global supplémentaire si recherche simple suffisante ; une seule voie documentaire locale par besoin. N'introduire ni serveur MCP par agent ni appel IA payant.

### L05 — Ruff, Testmon et Gitleaks

Utiliser Ruff (docs.astral.sh/ruff) comme contrôle statique facultatif des projets Python selon leur profil et leurs règles existantes. Éviter les doublons de linters et les reformats massifs ; pas d'auto-fix non approuvé. Utiliser Testmon (tarpas/pytest-testmon) uniquement pour les projets qui emploient déjà pytest et où la sélection des tests affectés économise du temps. Orchestrator utilise unittest et son lanceur parallèle : aucune migration vers pytest imposée. Réutiliser les contrôles ciblés existants, invalider proprement les preuves si les dépendances changent ; les tests complets et la CI finale restent obligatoires. Ne pas imposer Ruff/Testmon aux dépôts qui n'en ont pas besoin. Si aucun gain, conserver le simple support via le profil existant sans nouveau code spécifique.

Évaluer [Gitleaks](https://github.com/gitleaks/gitleaks) en contrôle local déterministe sur les changements autorisés avant publication : détecter clés et jetons exposés, sans remplacer la politique d'intégrité et de chemins protégés. Intégrer à la validation existante si preuve de couverture supplémentaire ; sortie expurgée des valeurs sensibles, sans scanner le poste/historique global ni modifier les fichiers. Tester secret factice, faux positif, configuration, indisponibilité, erreur et absence de fuite dans logs/contextes. Les contrôles de sécurité obligatoires existants restent bloquants.

### L05b — Ponytail, Code Simplifier et Elephant-Goldfish

- [Ponytail](https://github.com/DietrichGebert/ponytail) : analyser les règles et la revue de simplicité ; adapter uniquement ce qui manque aux consignes et contrôles Claude/Codex existants. Avant d'écrire, chercher les fonctions, bibliothèques et mécanismes déjà présents ; retenir le plus petit changement complet, supprimer les doublons et traiter la cause racine. En revue, vérifier complexité, sécurité, performances, tests, code mort et risques explicitement. Ne jamais sacrifier une exigence, une preuve ou un test à la réduction de lignes. Intégrer par défaut aux étapes de développement et de revue pertinentes, sans hooks globaux ni double skill, sans appel autonome supplémentaire. Comparer à périmètre identique la qualité, le churn, le contexte et les relances ; aucun objectif artificiel de réduction de lignes.
- [Code Simplifier (PR Review Toolkit officiel)](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/pr-review-toolkit) : comparer simplification du diff à Ponytail ; fusionner les règles complémentaires dans les consignes existantes si elles apportent un bénéfice, choisir une seule revue de simplicité. Pas de sous-agent qui réécrit automatiquement après chaque modification, ni audit de simplification supplémentaire.
- [Elephant-Goldfish Model (Google)](https://github.com/google/elephant-goldfish-model) : évaluer la séparation concepteur informé/relecteur à contexte neuf. Claude prépare le plan ou le changement ; Codex examine les exigences, sources, diff et preuves nécessaires dans un contexte indépendant, sans conversation de développement ni autojustification du rédacteur. Réutiliser l'audit indépendant existant ; pour une architecture à risque, appliquer les questions de conception pertinentes dans la revue prévue. Pas de chaîne parallèle de sous-agents, de double audit, de boucle de validation humaine systématique ni de contexte amputé des exigences obligatoires. Contre-audit ciblé seulement sur constat concret ou correction nécessitant vérification. Vérifier l'isolation effective, le repérage de défauts et de faux positifs, le coût des appels et la non-régression des garanties #17. Un audit non isolé ne doit pas être présenté comme Goldfish.
- Vérifier les versions, licences, prérequis Windows et maturité de ces projets. Préférer les adaptations locales et partagées réellement utiles à l'installation complète des plugins ; aucun framework de skills en V1.1. Tester chaque capacité retenue dans les lots concernés avant les statistiques ; réutiliser les mesures existantes, puis consolider dans L06. Si la capacité existe déjà, prouver et documenter la couverture plutôt que dupliquer ; si elle n'apporte rien, justifier le rejet.

### L06 — Métrologie et référence (après les outils)

Cartographier les métriques existantes et leurs lecteurs. Pas de réécriture du stockage ; ne conserver que les métadonnées utiles, sans prompts ni sources privés. Mesurer :
- par fournisseur, modèle demandé/effectif si observé, rôle, phase, tentative et scénario : entrée hors cache, entrée lue du cache, écriture de cache si disponible, sortie, éventuel raisonnement si déclaré et total selon sémantique du fournisseur ; éviter le double comptage. UNKNOWN si absent, distinguer estimations de contexte local et tokens natifs. Ne jamais présenter le total brut comme quota ni convertir arbitrairement en coût monétaire ;
- fenêtres observables de quota court/hebdomadaire, compte pseudonymisé, fraîcheur et différences attribuables uniquement quand vérifiables ; aucun appel supplémentaire de modèle pour la métrologie, pas de polling excessif ;
- temps mural, CPU cumulé et pic RAM process-tree, temps d'ouverture, Git/SQLite, lectures, cache, taille de contexte transmis, appels démarrés/refusés/relances/corrections, premier PASS, reprises et défauts par cause. Attribuer le coût des outils séparément. Éviter les horloges/compteurs redondants ;
- profil, SHA, outils et versions, règles, modèles/rôles/effort, scénarios, état du cache, ordre des essais, résultats visibles/cachés, périmètre et dispersion. Export/rapport local léger (réutiliser les scripts existants), comparaisons entre sessions, classement des surcoûts étayés et inconnues explicites.

Fixer avant toute comparaison les fixtures, critères, budgets et mesures ; préserver la référence sans extension et les preuves historiques. Utiliser des dépôts temporaires et des appels simulés pour la validation répétable. Aucun seuil artificiel de lignes ni amélioration annoncée sans preuve. Jalon : rapport consolidé après intégration des outils. Avant les intégrations, conserver les références et les fixtures existantes, sans développer de nouvelle métrologie. Les comparaisons finales rejouent le mode sans outil et les modes ciblés avec les mêmes instruments ; aucune prétention de certification.

### L07 — Optimisation transversale

Utiliser la baseline et les observations de #17 pour réduire :
1. lectures répétitives/doublons de règles, gros contextes et journaux sans signal ;
2. audits/contre-audits inutiles, sans dégrader revue indépendante à sept axes, intégrité des preuves ou tests ;
3. coûts Git/SQLite et temps d'exécution uniquement si défaut mesuré ; pas de réarchitecture spéculative.

Aucun nouvel outil simplement parce qu'il existe. Toute fonction, dépendance, option et cache ajoutés doivent répondre à un besoin et avoir des consommateurs vérifiés. Modifier ou retirer ce qui est remplacé ; ne pas additionner deux mécanismes. Les recommandations d'autodiagnostic identifient le coût, la cause étayée, l'action, la confiance et les limites ; aucune modification automatique du profil ni appel IA systématique.

### L08 — Protocole de validation et décision

- Windows : tests ciblés au fil du développement, suite complète `python scripts/parallel_tests.py`, compilation `python -m compileall -q src scripts`, lanceur `.\scripts\test-launcher.ps1`, `git diff --check` puis une CI Windows finale sur le candidat exact. Conserver toutes les garanties #17 (arbre, worktree, secrets, quotas, compte inconnu, budget, interruption, reprise, indépendance et publication). Démontrer les cas négatifs avant/après les corrections.
- Baseline stable sans outil, chaque outil retenu sur un scénario pertinent, combinaison utile, et paire directe sans Orchestrator pour référence native. Ne pas effectuer de matrice combinatoire inutile : retenir uniquement scénarios où la capacité doit intervenir (petit lot, transversal, doc de dépendance, correction, reprise). Comparer à objectifs, tests, périmètre et garanties identiques ; au moins trois passages locaux alternés sur scénarios utiles, médiane et dispersion. Pour campagne native, fixer rôle/modèle/effort/ordre/cache/limites ; signaler les écarts et l'incertitude. Aucun appel de campagne réelle hors accord explicite et budget approuvé ; pas d'API payante. Les benchmarks simulés ne prouvent pas les gains natifs ni de quota. En absence de campagne, garder NOT_RUN et ne pas certifier.
- Cibles : aucun défaut important ni baisse de qualité, pas de surcharge significative quand les outils sont désactivés ; gain mesuré pertinent de contexte, appels, durée ou qualité pour chaque outil retenu, par rapport à la baseline. Quantifier les éventuels surcoûts CPU/RAM/disque/réseau. Le plafond de durée V1 (+15 % face à la paire directe à rôles égaux) et les portes non prouvées de #17 restent applicables à toute déclaration de certification. Une intégration sans bénéfice démontré reste désactivée/expérimentale ou est retirée selon les preuves. Ne pas masquer les mesures défavorables.
- Claude développe ; Codex audite indépendamment en lecture seule le candidat exact, selon AGENTS.md. Regrouper les lots cohérents dans une revue consolidée par périmètre et verdict par lot, contre-audit ciblé sur corrections et responsabilités affectées si FAIL. Ne pas réauditer les preuves intactes ni lancer un appel par outil/axe mécaniquement. Un PASS de tests n'est pas un PASS d'audit.
- Avancer sans validation intermédiaire de routine, lots indépendants possibles en parallèle sans partage d'écriture. Ne pas toucher main, pousser uniquement la branche de #18 et ne pas fusionner automatiquement. Respecter les autorisations des appels réels. Tenir le tableau de suivi et les preuves par lot à jour : testé, partiel, NOT_RUN, bloqué et raisons. Certification et l'intégration de chaque outil doivent avoir un verdict séparé.

## Livraison attendue

Code réellement implémenté et minimal ; guides Windows et configuration exacte ; rapport avant/après par phase, fournisseur et outil ; résultats des tests, CI et audits, limites et décisions d'activation. Une commande utilisateur après configuration, sans sélection quotidienne des plugins. Si une capacité reste ambiguë, non gratuite, non prouvée ou incompatible, l'indiquer explicitement plutôt que la déclarer DONE.

## Suivi du développement

Base : `main` après la fusion de #17 (`fd2d018`), réunie à la branche dans `c7a468c`. Mesures locales sur ce dépôt, Windows 11, sans appel d'IA sauf les audits Codex. Une mesure locale ne prouve ni un gain natif ni une économie de quota.

### Décision par outil

| Outil | Version, licence | Décision | Preuve |
|---|---|---|---|
| ast-grep | 0.51.4, MIT | **Retenu**, actif dès qu'il est installé | Symboles modifiés sur 70 commits, comparés à l'AST Python : précision 1,00, rappel 0,989, 68 ms par commit |
| Graphify | 0.9.72, Apache-2.0 | Contrôle facultatif existant **conservé, sans ajout** | Il ajoute 3 usages sur 1 683 à la recherche textuelle ; seul, il en trouve 23 %. Par fichier, sa précision est meilleure que celle des noms (0,77 contre 0,52, même rappel) : le contrôle de politique garde son utilité. Extraction : 4,6 s à froid, 1,7 s à chaud |
| ripgrep | 16.0.0, MIT ou Unlicense | **Non ajouté** | 51 ms contre 104 ms pour `git grep` sur 2 822 fichiers. `git grep` ne lit que les fichiers suivis et il est déjà là. La recherche lit désormais le dossier au lieu de l'index : 369 ms avant, 104 ms après |
| RTK | 1.4.0, `rtk-oss` Apache-2.0 (les autres éditions contiennent du BUSL-1.1) | **Non retenu** | Aucun filtre unittest : cinq échecs deviennent « No tests collected ». Aucun fait gagné sur pytest ni go, 13 erreurs sur 40 au lieu de 11 pour tsc. Il conserve aussi les sorties brutes sur le disque |
| Unlazy | `Leonxlnx/unlazy` `3abcc66`, MIT | **Composant non retenu, une idée reprise** | Commandes approuvées et liées par empreinte, vérification par l'hôte, revue indépendante et lots existent déjà. Ce qui manquait : une attente au-delà du code de sortie |
| Context7 | API HTTP v2, service distant | **Retenu, inactif sans demande dans la politique** | Essai réel sur une question publique : 3 165 caractères sourcés et versionnés, sans clé. Gain sur une tâche réelle : NOT_RUN |
| Ruff | 0.17.6, MIT | **Profil de contrôle existant**, documenté | 0,1 s sur le dépôt, aucun défaut réel parmi ses alertes. Aucun code spécifique |
| Testmon | 2.4.2, MIT | **Commandes existantes**, documenté | Projet pytest de 30 tests : 4,0 s à 1,1 s après un changement. Il a manqué un test cassé par un fichier de données : jamais à la place de la suite |
| Claude Code Setup | 1.0.1, Apache-2.0 | **Méthode appliquée une fois, non installé** | Inventaire ci-dessous. Ses recommandations (hooks, MCP, sous-agents) sont exclues par ce cahier |
| CLAUDE.md Management | 1.0.0, Apache-2.0 | **Critères appliqués une fois à AGENTS.md, non installé** | Une consigne périmée trouvée et corrigée (« Pour #17 »). Aucun CLAUDE.md : une seule source de règles |
| Serena | 2.1.0, GPL-3.0 (SolidLSP : MIT) | **Non retenu** | 60 fonctions : précision 0,99 et rappel 1,00, contre 0,32 et 1,00 pour la recherche actuelle, qui classe les lignes sûres en premier. Mais 16,2 s à froid à chaque nouveau worktree, 539 Mo de RAM et 402 ms par symbole contre 225 ms. Refuse Python 3.15 |
| QMD | 2.9.0, MIT | **Non retenu** | 30 titres de la documentation : bonne réponse en premier 15 fois contre 25 pour `git grep`, dans les cinq premières 23 contre 30, 198 ms contre 52 ms, 888 Mo installés. Chercher des titres favorise la recherche exacte ; les modes sémantiques, qui téléchargent des modèles, n'ont pas été essayés |
| Gitleaks | 8.30.1, MIT | **Retenu**, actif dès qu'il est installé | Seules les lignes ajoutées sont lues, avec des règles hors du dépôt. Quatre secrets factices sur quatre trouvés, aucune fausse alerte sur trois leurres, aucune valeur dans la sortie, 0,9 s sur le dépôt. Le moteur ne contrôlait que le nom des fichiers |
| Ponytail | `c018488`, MIT | **Règle courte reprise dans la demande au développeur** | Une seule consigne ajoutée, sans hook ni appel. L'amont publie −53 % de lignes et −26 % de coût sur ses propres tâches ; gain dans Orchestrator : NOT_RUN |
| Code Simplifier | PR Review Toolkit 1.0.1, Apache-2.0 | **Fusionné avec la règle de Ponytail** | Apport : garder la lisibilité et le traitement des erreurs. Son agent qui réécrit après chaque changement est exclu. La revue juge déjà code mort, doublons et complexité |
| Elephant-Goldfish | `b3f67f3`, Apache-2.0 | **Déjà couvert, preuve ajoutée** | Le relecteur est une autre IA, sans session : il reçoit la demande, le diff et les preuves. Un test vérifie que ni le plan ni le compte rendu de l'auteur n'y figurent |

Mindcorpus et Obsidian (examinés en L00, reportés en V1.3) : le premier est une bêta sur invitation, le second un lecteur de Markdown. Rien n'a été installé ni inscrit. Git et SQLite restent la seule mémoire.

**Inventaire L00.** Projet Python sans dépendance, tests unittest, aucun dossier `.claude`, aucun hook. Le dépôt fournit son propre pont MCP local, `local-agents`, dans son plugin Codex ; L00 n'en ajoute ni n'en active aucun. Déjà présents : Git, Python, Node, uv, Claude, Codex, Graphify. Manques réels : contexte de la relecture (ast-grep), secrets dans le contenu (Gitleaks). Redondants : hooks de format ou de test et sous-agents de revue, que le moteur remplace. Reportés en V1.2 : skills. À refaire seulement si le projet ou sa configuration change nettement.

### Ce qui change dans le moteur

1. **Relecture ciblée (L01).** Cause racine trouvée : la liste des fichiers voisins était coupée à vingt noms par ordre alphabétique, donc remplie de documents, et de petits fichiers sans rapport étaient envoyés en entier. Le relecteur reçoit maintenant les lignes qui utilisent chaque définition modifiée, y compris après un déplacement ou un ré-export.
2. **Appel de planification évité (L01).** Un nom utilisé par plus de trois fichiers est localisé par sa définition. Les droits d'écriture ne changent pas.
3. **Causes d'échec complètes (L02).** Le développeur reçoit 4 000 caractères au lieu de 1 500. Avec plusieurs contrôles en échec, chacun garde son nom, le début et la fin de sa cause, les contrôles obligatoires d'abord. Au-delà d'environ trente échecs, les suivants sont comptés.
4. **Succès sans test signalé (L03).** `node --test` dans un dossier vide, ou une suite entièrement ignorée, rend 0. Le relecteur le sait, et un audit n'est pas conservé si une commande cesse de tester.
5. **Documentation publique à la demande (L04).** Au plus trois questions écrites dans la politique, cache de sept jours, aucune redirection suivie.
6. **Simplicité (L05b).** Le développeur doit réutiliser l'existant, corriger la cause une fois et ne rien ajouter d'autre, sans retirer de protection.
7. **Bilan (L06).** Contre-audits séparés, variation de quota par phase, outil muet signalé, comparaison de deux tâches qui sépare les rôles équivalents des autres.

| Mesure, 14 changements passés | `main` | #18 sans outil | #18 avec ast-grep |
|---|---:|---:|---:|
| Contexte moyen d'un audit (caractères) | 13 646 | 13 567 | **7 747 (−43 %)** |
| Temps local de préparation | 209 ms | 209 ms | 346 ms |
| Fichiers appelants réels nommés (12 changements) | 12 % | 12 % | **100 %** |
| Demandes qui nomment une fonction, localisées sans appel de planification (60 fonctions au hasard) | 31 sur 60 | 31 sur 60 | **59 sur 60** |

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

@@SUITE@@
