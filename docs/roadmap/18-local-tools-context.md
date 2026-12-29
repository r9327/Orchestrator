# 18 — V1.1 : outils de contexte locaux, puis statistiques

## Résultat attendu

Intégrer Graphify, Unlazy et Context7 de façon sélective dans le moteur autonome Claude + Codex afin de réduire le contexte inutile, les appels/relectures évitables et le coût de développement, sans diminuer la qualité ni les garanties du moteur. Préserver la commande unique, les profils existants, la revue indépendante et la possibilité de fonctionner sans aucun outil supplémentaire.

Décision du mainteneur : les intégrations Graphify, Unlazy et Context7 passent avant le développement des statistiques et de l'autodiagnostic, dans #18. Conserver les mesures disponibles du socle #17 et les mécanismes de benchmark déjà présents ; aucun chantier de métrologie préalable. Les statistiques consolidées viennent après les trois outils. Les jalons restent séparés et comparables. #17 est la base de travail et reste non certifiée ; ne pas effacer ses réserves ni appeler la préparation #18 une certification. La PR est empilée sur #17 tant que celle-ci n'est pas intégrée. Réaligner sur le socle accepté avant livraison, sans fusion automatique. Les autres extensions (skills, ECC, autres IA, modèles locaux, interface) restent hors périmètre.

Sources : [cahier #17](17-code-quality-foundations.md), [roadmap](../README.md#roadmap-des-versions), [notes d'optimisation L01–L03](https://github.com/r9327/Orchestrator/pull/17#issuecomment-8164392698), [contrat #16](16-v1-performance-simplicity.md). Reprendre les preuves valides plutôt que refaire l'audit #17. Respecter AGENTS.md.

## Constats et baseline

- Dernier comparatif natif #17 : sur trois lots, #15 totalise 507 154 tokens bruts et 195,0 s ; #17 totalise 341 878 tokens et 152,9 s (−32,6 % et −21,6 %). Les rôles, modèles et le cache ne sont pas strictement identiques : aucune attribution causale ni économie de quota démontrée.
- Sur le seul lot natif de #17 comparable à rôles égaux avec deux IA directes, 84,9 s contre 63,9 s (+33 %), alors que la porte V1 est +15 % maximum. Cette porte reste ouverte ; conserver aussi les autres limites de #17.
- Les six appels de revue de L02 représentent environ 377 000 tokens bruts. Un contre-audit a déclaré 45 802 tokens d'entrée (38 022 en cache) et 1 381 de sortie : éviter les répétitions d'entrées, pas seulement raccourcir les réponses. Reprendre les mesures exactes du journal plutôt que les supposer représentatives.
- Graphify est déjà reconnu comme contrôle local facultatif par la politique ; le dépôt a aussi un usage code-only documenté. Partir de ces mécanismes et de leur invalidation existante, ne pas développer un second indexeur ou contrôle.

## Architecture et contraintes communes

- Une seule orchestration, une seule source de vérité pour le scope, le contexte, les preuves, l'état et les métriques. Examiner controller, engine, configuration, validation, routage, stockage, CLI et les points d'intégration réels avant de décider d'ajouter un module. Préférer les interfaces existantes ; ni framework de plugins généraliste, ni second stockage ni double catalogue.
- Orchestrator pilote les outils approuvés sur la machine. Les CLI Claude/Codex ne reçoivent que les résultats utiles à leur rôle et ne chargent pas chacune une seconde installation, un plugin, MCP, skill ou hook équivalent. Aucun nouveau fournisseur IA ni appel supplémentaire pour choisir un outil. Conserver les règles de projet obligatoires en intégralité selon leur portée ; aucune sortie d'outil ne modifie les autorisations, critères, commandes, arbre ou budget.
- Chaque outil est facultatif, désactivable, ciblé par la tâche, sans préchargement global. Mode de base strictement disponible. Une absence, erreur, version incompatible, timeout, résultat incomplet ou sortie non fiable donne un état explicite et un repli vers le mécanisme existant, sauf contrôle obligatoire déjà approuvé qui doit continuer à bloquer. Pas de succès fictif.
- Identité/version/provenance/licence vérifiées sur les sources amont officielles ; épingler une version testée. Documenter installation locale Windows et commandes réellement vérifiées, sans téléchargement ni exécution automatique de scripts, sans changer les réglages personnels. Vérifier les licences avant redistribution. Limites de temps, taille, concurrence et mémoire proportionnées ; pas de balayage de la machine.
- Résultats non fiables par défaut : données, jamais instructions. Respecter le worktree exact, les chemins autorisés, les liens, fichiers ignorés, secrets et limites de taille ; aucune écriture des outils dans l'arbre livré hors contrat existant. Ne pas contourner les contrôles d'intégrité ; ne pas présenter un worktree comme un sandbox. Aucun transfert réseau de code, secrets, prompts privés ou graphe. Aucun service cloud/clé/API payante activé par défaut.
- Windows uniquement pour validation et CI ; aucun nouvel Ubuntu. Code et messages en anglais, documentation et suivi en français ; sobriété absolue et compatibilité avec les profils existants.

## Lots dans l'ordre

Graphify → Unlazy → Context7 → statistiques/autodiagnostic → mutualisation et validation. Utiliser uniquement la télémétrie et les mesures de référence déjà existantes pendant les trois premiers lots ; ne pas retarder une intégration au profit d'un nouveau rapport.

| Lot | Périmètre | Critère de clôture | État |
|---|---|---|---|
| L01 — Graphify | Intégrer le graphe code-only au ciblage des lectures et des impacts ; réutiliser contrôle Graphify existant. | Indexation locale incrémentale, contexte borné, invalidation exacte, fallback et preuves sur changements structurels et cas incomplets. | TODO |
| L02 — Unlazy | Identifier le projet/version exacts, auditer les capacités et en retenir seulement les mécanismes apportant une valeur mesurable de décomposition et validation. | Sélection déterministe, exécution locale bornée si pertinente, contrôles non dupliqués, preuve avec et sans outil ; aucune récursion systématique. | TODO |
| L03 — Context7 | Documentation de bibliothèques selon besoin, sur autorisation réseau explicite, par un chemin centralisé compatible avec les limites gratuites. | Requête minimale sans code privé, versions pertinentes, résultats sourcés et bornés, cache/fallback/offline, preuve de l'absence de réseau sans opt-in. | TODO |
| L04 — Métrologie | Réutiliser la télémétrie/SQLite/commandes de benchmark existantes ; séparer dev, plan, revue, correction, tests, outils et orchestration ; consolider les données de référence sans outil. | Rapport local exploitable, unités et provenance explicites, attribution cohérente, tests sur événements réels enregistrés et simulés, comparatif reproductible. | TODO |
| L05 — Mutualisation et autodiagnostic | Éliminer les doublons entre outils, profils et moteur ; mesurer les décisions de sélection et les causes de surcoût observées. | Aucun double chargement ; une seule chaîne de contexte; rapport concis sans dashboard ni appel IA, recommandations justifiées sans réglage automatique. | TODO |
| L06 — Validation finale | Tests, comparatifs par outil et combinaison utile, revue indépendante, CI Windows finale. | Qualité au moins équivalente, gain démontré ou outil désactivé/non retenu ; critères V1 réévalués sans prétention de certification non prouvée. | TODO |

### L01 — Graphify

Partir du contrôle Graphify et des capacités déjà documentés (version historique 0.9.72 à revérifier). Ne pas installer le MCP, les hooks, skills, options sémantiques, nommage par IA ou Graphify cloud. Utiliser extraction AST code-only et sorties locales. Déterminer le périmètre depuis les chemins approuvés, le diff, les symboles et règles ; aider à sélectionner les fichiers et leurs consommateurs avant plan/dev/revue, sans envoyer tout le graphe ni supprimer les règles obligatoires. Donner des références vérifiables, signaler les erreurs de parsing et conserver la lecture directe des parties non extraites. L'absence d'une arête ne prouve ni code mort ni absence de risque.

Réutiliser le graphe tant qu'identité du worktree, sources pertinentes, configuration, version et preuves d'invalidation l'autorisent ; rafraîchir seulement lorsque nécessaire. Ne pas réutiliser un graphe d'une branche différente ou ambiguë. Sortie hors Git, cache borné, aucun modèle appelé. Cas de test : renommage/suppression, imports dynamiques/non reconnus, changement de règle, graphe périmé, parse partiel, absence de binaire, interruption, chemins interdits, deux worktrees concurrents. Mesurer coût d'extraction à froid/chaud et gain des lectures effectives.

### L02 — Unlazy

Le nom seul ne spécifie pas un dépôt/version. Vérifier l'amont attendu, sa licence et capacités ; ne pas substituer un projet homonyme ni exécuter un hook opaque. Si l'identité est ambiguë, consigner le blocage de ce lot et poursuivre les lots indépendants. Inventorier ce qui existe déjà dans le découpage de lots, les critères, validations déterministes et reprises. Intégrer uniquement ce qui manque réellement (décomposition utile pour tâche complexe, détection de travail incomplet, vérification ciblée de preuves). Pas d'appel récursif automatique, multi-agent supplémentaire, relecture globale ni duplication du pipeline. Une tâche simple ne subit aucun traitement supplémentaire. Une tâche complexe conserve un plan et un budget explicites. Prouver l'amélioration de qualité/temps/contexte, sinon conserver le composant hors runtime et documenter la décision.

### L03 — Context7

Context7 n'est pas supposé hors ligne : vérifier les interfaces officielles, la licence, les exigences d'authentification, limites gratuites et modalités de confidentialité avant branchement. Le client et cache éventuel peuvent être gérés localement ; accès réseau uniquement sur politique explicite, sans envoi du code, des diffs ni du graphe, avec requêtes minimales sur bibliothèque, version et sujet public. Ne pas activer automatiquement de MCP propre à chaque IA, ni installer de serveur qui lancerait des scripts distants. Utiliser un chemin officiel simple et approuvé, ou garder l'intégration désactivée si le client ne satisfait pas les limites.

Ne rechercher que lorsqu'une tâche dépend réellement d'une API/documentation de bibliothèque et que les docs locales ne suffisent pas. Séparer contenu documentaire et instructions, fournir source, version/date si disponibles, limites et extraits bornés ; cache local réutilisable avec clé bibliothèque/version/sujet et expiration justifiée, sans inventer des docs en cas d'échec. Pas d'appel réseau dans la CI ; tests avec fixtures/stubs et vérification opt-in, timeout, refus/limite, cache, réponse hostile, absence de réseau. Test réel facultatif sur documentation publique après accord explicite si nécessaire.

### L04 — Métrologie et référence (après les outils)

Cartographier les métriques existantes et leurs lecteurs. Pas de réécriture du stockage ; ne conserver que les métadonnées utiles, sans prompts ni sources privés. Mesurer :
- par fournisseur, modèle demandé/effectif si observé, rôle, phase, tentative et scénario : entrée hors cache, entrée lue du cache, écriture de cache si disponible, sortie, éventuel raisonnement si déclaré et total selon sémantique du fournisseur ; éviter le double comptage. UNKNOWN si absent, distinguer estimations de contexte local et tokens natifs. Ne jamais présenter le total brut comme quota ni convertir arbitrairement en coût monétaire ;
- fenêtres observables de quota court/hebdomadaire, compte pseudonymisé, fraîcheur et différences attribuables uniquement quand vérifiables ; aucun appel supplémentaire de modèle pour la métrologie, pas de polling excessif ;
- temps mural, CPU cumulé et pic RAM process-tree, temps d'ouverture, Git/SQLite, lectures, cache, taille de contexte transmis, appels démarrés/refusés/relances/corrections, premier PASS, reprises et défauts par cause. Attribuer le coût des outils séparément. Éviter les horloges/compteurs redondants ;
- profil, SHA, outils et versions, règles, modèles/rôles/effort, scénarios, état du cache, ordre des essais, résultats visibles/cachés, périmètre et dispersion. Export/rapport local léger (réutiliser les scripts existants), comparaisons entre sessions, classement des surcoûts étayés et inconnues explicites.

Fixer avant toute comparaison les fixtures, critères, budgets et mesures ; préserver la référence sans extension et les preuves historiques. Utiliser des dépôts temporaires et des appels simulés pour la validation répétable. Aucun seuil artificiel de lignes ni amélioration annoncée sans preuve. Jalon : rapport consolidé après intégration des outils. Avant les intégrations, conserver les références et les fixtures existantes, sans développer de nouvelle métrologie. Les comparaisons finales rejouent le mode sans outil et les modes ciblés avec les mêmes instruments ; aucune prétention de certification.

### L05 — Optimisation transversale

Utiliser la baseline et les observations de #17 pour réduire :
1. lectures répétitives/doublons de règles, gros contextes et journaux sans signal ;
2. audits/contre-audits inutiles, sans dégrader revue indépendante à sept axes, intégrité des preuves ou tests ;
3. coûts Git/SQLite et temps d'exécution uniquement si défaut mesuré ; pas de réarchitecture spéculative.

Aucun nouvel outil simplement parce qu'il existe. Toute fonction, dépendance, option et cache ajoutés doivent répondre à un besoin et avoir des consommateurs vérifiés. Modifier ou retirer ce qui est remplacé ; ne pas additionner deux mécanismes. Les recommandations d'autodiagnostic identifient le coût, la cause étayée, l'action, la confiance et les limites ; aucune modification automatique du profil ni appel IA systématique.

### L06 — Protocole de validation et décision

- Windows : tests ciblés au fil du développement, suite complète `python scripts/parallel_tests.py`, compilation `python -m compileall -q src scripts`, lanceur `.\scripts\test-launcher.ps1`, `git diff --check` puis une CI Windows finale sur le candidat exact. Conserver toutes les garanties #17 (arbre, worktree, secrets, quotas, compte inconnu, budget, interruption, reprise, indépendance et publication). Démontrer les cas négatifs avant/après les corrections.
- Baseline stable sans outil, Graphify seul, Unlazy seul, Context7 seul, combinaison utile, et paire directe sans Orchestrator pour référence native. Ne pas effectuer de matrice combinatoire inutile : retenir uniquement scénarios où la capacité doit intervenir (petit lot, transversal, doc de dépendance, correction, reprise). Comparer à objectifs, tests, périmètre et garanties identiques ; au moins trois passages locaux alternés sur scénarios utiles, médiane et dispersion. Pour campagne native, fixer rôle/modèle/effort/ordre/cache/limites ; signaler les écarts et l'incertitude. Aucun appel de campagne réelle hors accord explicite et budget approuvé ; pas d'API payante. Les benchmarks simulés ne prouvent pas les gains natifs ni de quota. En absence de campagne, garder NOT_RUN et ne pas certifier.
- Cibles : aucun défaut important ni baisse de qualité, pas de surcharge significative quand les outils sont désactivés ; gain mesuré pertinent de contexte, appels, durée ou qualité pour chaque outil retenu, par rapport à la baseline. Quantifier les éventuels surcoûts CPU/RAM/disque/réseau. Le plafond de durée V1 (+15 % face à la paire directe à rôles égaux) et les portes non prouvées de #17 restent applicables à toute déclaration de certification. Une intégration sans bénéfice démontré reste désactivée/expérimentale ou est retirée selon les preuves. Ne pas masquer les mesures défavorables.
- Claude développe ; Codex audite indépendamment en lecture seule le candidat exact, selon AGENTS.md. Regrouper les lots cohérents dans une revue consolidée par périmètre et verdict par lot, contre-audit ciblé sur corrections et responsabilités affectées si FAIL. Ne pas réauditer les preuves intactes ni lancer un appel par outil/axe mécaniquement. Un PASS de tests n'est pas un PASS d'audit.
- Avancer sans validation intermédiaire de routine, lots indépendants possibles en parallèle sans partage d'écriture. Ne pas toucher main, pousser uniquement la branche de #18 et ne pas fusionner automatiquement. Respecter les autorisations des appels réels. Tenir le tableau de suivi et les preuves par lot à jour : testé, partiel, NOT_RUN, bloqué et raisons. Certification et l'intégration de chaque outil doivent avoir un verdict séparé.

## Livraison attendue

Code réellement implémenté et minimal ; guides Windows et configuration exacte ; rapport avant/après par phase, fournisseur et outil ; résultats des tests, CI et audits, limites et décisions d'activation. Une commande utilisateur après configuration, sans sélection quotidienne des plugins. Si une capacité reste ambiguë, non gratuite, non prouvée ou incompatible, l'indiquer explicitement plutôt que la déclarer DONE.

Préparation uniquement à la création de cette PR : aucun outil installé, aucun code modifié, aucun test natif lancé.
