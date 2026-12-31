# 17 — V1 : fondations fiables, simplification et qualité professionnelle

## Résultat attendu

Une base Orchestrator sûre, lisible, économique et facile à développer, sans régression de la collaboration Claude + Codex. #16 a consolidé le moteur hybride (fusion `920b385`, CI Ubuntu et Windows verte sur `729aa6b`) ; cette fusion ne signifie pas certification. #17 reprend toutes les exigences V1 non prouvées, sans les repousser aux versions ultérieures. Pas de nouvelle fonctionnalité ni d'intégration d'outil au moteur. La [roadmap des versions](../../README.md#roadmap-des-versions) organise toutes les extensions après la livraison V1. La V1 reste non certifiée tant que les portes obligatoires ne sont pas prouvées.

Référence technique : [#16, candidat 729aa6b](https://github.com/r9327/Orchestrator/tree/729aa6ba46a4139da453c9d1f169f502204af79f), [contrat et résultats #16](16-v1-performance-simplicity.md). Ne pas recommencer les travaux démontrés ; ouvrir les preuves pertinentes seulement. Développer à partir du candidat #16 intégré, sans réintroduire l'ancienne branche archivée.

**Périmètre plateforme (décision actuelle)** : Windows est l'unique cible de livraison et de certification V1. La CI Ubuntu est retirée ; aucun test ou benchmark Linux n'est exigé. Les preuves Linux historiques restent valides pour les candidats correspondants ; ne pas supprimer le code portable déjà fonctionnel ni présenter Linux comme certifié. Un défaut spécifique à Linux ne bloque plus la V1 Windows ; tout défaut affectant les garanties Windows reste obligatoire.

## Exécution par lots — un besoin à la fois

Le diagnostic initial, l'inventaire et les corrections déjà prouvées ci-dessous constituent le point de départ. Le candidat de reprise est `a0d59d1` ; reprendre le HEAD réel s'il a avancé. Les lots suivants organisent les portes P0 à P3, sans changer leurs garanties ni ajouter de fonctionnalité V1.1.

**Règle de clôture (décision du 28/12/2026) :** un lot n'est DONE que si l'audit indépendant de Codex donne PASS sur ce lot. Des tests verts ne suffisent pas. Un FAIL est corrigé, puis contre-audité.

| Lot | Besoin et périmètre | Condition de clôture | État initial |
|---|---|---|---|
| L01 | Fiabilité : fermer le dernier constat Codex sur `workspace.interpreter` ; examiner la responsabilité entière (options Python/py/pyw, commandes sans exécution, formes attachées et séparées, probe d'import), puis les échecs et reprises déjà identifiés. | Tests positifs/négatifs et de régression sur les cas pertinents ; contre-audit indépendant ciblé sur la correction et sa responsabilité ; aucun défaut important ouvert. | DONE sur `d8345bc` : Codex PASS, CI Ubuntu et Windows verte. Voir [les preuves](#lot-l01--fiabilité) |
| L02 | Sécurité et isolation : arbre exact, index, worktrees, imports, permissions, liens, fichiers ignorés, secrets et limites du bac à sable. Réutiliser les preuves de L01 et #16. | Garanties d'intégrité et de protection prouvées ; limites explicites ; aucun nouveau contournement confirmé. | DONE sur `8a2fc9f` : Codex PASS, CI Windows verte. Rouvert puis refermé sur `1111b9c` : liens écrits en texte sous Windows, Codex PASS. Voir « Lot L02 » et « Lots L03 à L10 ». |
| L03 | Architecture : responsabilités et interfaces, notamment controller, engine, workspace, routing et store ; cycles, couplages, propriétaire des décisions et des états. | Architecture simple et vérifiée ; corriger seulement les problèmes concrets ; aucun cycle ni source de vérité concurrente. | DONE sur `1111b9c` : Codex PASS, un propriétaire par état, aucun cycle. Voir « Lots L03 à L10 » |
| L04 | Simplicité : code mort, doublons, branches, options, dépendances et abstractions ; vérifier les usages indirects avant retrait. | Aucun doublon/code mort confirmé restant ; chaque complexité conservée a une raison. Le nombre de lignes ou la taille d'un fichier ne constituent pas un défaut en soi. | DONE sur `1111b9c` : Codex PASS, aucun code mort confirmé restant. Voir « Lots L03 à L10 » |
| L05 | Maintenabilité : noms, types, exceptions, contrats et commentaires du code actif ; conventions cohérentes (français ou anglais selon convention choisie, sans traduire les sources tierces). | Code clair et modifiable ; interfaces et erreurs cohérentes ; aucune refonte cosmétique sans bénéfice. | DONE sur `1111b9c` : Codex PASS, code en anglais, contrats MCP inchangés. Voir « Lots L03 à L10 » |
| L06 | Couverture : examiner les tests ignorés, refus de configuration, invariants quotas/reprise/concurrence et chemins de publication ; supprimer uniquement les tests redondants avérés. | Toutes les garanties critiques couvertes et tests de régression probants ; skips justifiés. Pas de pourcentage de couverture artificiel. | DONE sur `1111b9c` : Codex PASS, 41 protections retirées une à une, toutes détectées. Voir « Lots L03 à L10 » |
| L07 | Sobriété IA : appels redondants, contexte, cache, réglages d'isolation réellement appliqués, reprise de session, planification, effort Medium/High selon risque, contre-audits et budget partagé (fenêtres courtes/hebdo, reset et compte inconnu). | Vérifier les économies déterministes et garanties sans appauvrir l'audit indépendant ; aucun appel payant additionnel ; preuves de consommation native réservées à L11. | DONE sur `1111b9c` : Codex PASS, économies déterministes ; tokens natifs réservés à L11. Voir « Lots L03 à L10 » |
| L08 | Performances moteur : Git/SQLite, latence par étape, CPU/RAM du process-tree, démarrage, parallélisme A/B et reprise, Windows. | Mesures comparables alternées et dispersion ; régressions expliquées ou corrigées ; B reste inactif si non prouvé. | DONE sur `1111b9c` : Codex PASS, mesures alternées, écart avec #16 expliqué ; B reste inactif. Voir « Lots L03 à L10 » |
| L09 | Documentation : règles partagées, architecture, configuration, commandes, liens, état et guide utilisateur ; compléter la vérification des documents actifs sans réécrire archives/licences. | Documentation exacte et concise ; une seule source de règles ; aucun objectif non prouvé annoncé terminé. | DONE sur `1111b9c` : Codex PASS, documents actifs exacts, aucun lien mort. Voir « Lots L03 à L10 » |
| L10 | Facilité de développement : tests ciblés rapides, commandes, diagnostics, reproduction et reprise ; Graphify local au besoin. | Workflow simple et exploitable, gain mesuré ou démontré ; pas d'outil runtime supplémentaire. | DONE sur `1111b9c` : Codex PASS, tests ciblés en une commande. Voir « Lots L03 à L10 » |
| L11 | Certification et livraison : comparative native autorisée (Claude seul, Codex seul, paire directe, #15, V1 A/B admissibles), comparatif externe #16, audit indépendant final et CI Windows. | Qualité comparable, mesures natives réelles et preuves sur candidat exact ; toutes les portes obligatoires closes ou V1 non certifiée explicitement. | Clos par non-certification explicite. Audit final du candidat complet : Codex PASS sur `4426adf`. Campagne native exécutée sur les trois lots. **V1 non certifiée** : la campagne finale échoue à un critère fixé d'avance, la durée face à la paire directe. Voir « Lot L11 » |

**Méthode :** un lot actif à la fois, dans cet ordre, sans lancer un nouveau chantier avant d'avoir traité le besoin actif. En début de lot, lire les sources et tests concernés et fixer les critères précis ; conserver les mesures de référence existantes et compléter uniquement celles nécessaires au comparatif. À la fin, consigner le diff/commit, les tests, les preuves, les limites et le statut dans ce tableau ou les sections de preuves existantes. Reprendre uniquement les vérifications invalidées. Les contrôles natifs nécessitant une autorisation restent explicitement NOT_RUN tant qu'ils ne sont pas exécutés ; leur attente n'empêche pas les travaux locaux indépendants, mais interdit la certification. Aucun nouveau constat ne doit disparaître : traiter un défaut important dans son lot avant de poursuivre, ou réouvrir le lot concerné si découvert plus tard.

Claude développe, Codex relit indépendamment les changements qui affectent les garanties/contrats, avec contexte limité au lot et aux interactions pertinentes ; réutiliser les verdicts valides, pas de réaudit général par lot. Les tests locaux ciblés valident les lots ; effectuer la suite intégrale et la campagne CI finale sur le candidat de livraison, sauf besoin démontré entre lots. Avancer sans GO de routine, respecter les autorisations de tests natifs et ne pas fusionner automatiquement. Ne pas imposer un nombre de lignes, une note subjective ni une refonte générale comme condition de clôture.

## Diagnostic initial — référence déjà établie

Le diagnostic initial et l'inventaire ont été établis selon la grille P1 (Graphify local, code, tests, configuration et preuves). Lire `AGENTS.md` et la partie du cahier pertinente pour le lot ; reprendre l'inventaire existant et compléter les vérifications manquantes ou invalidées, sans refaire l'audit global. Pour chaque fichier, identifier sa responsabilité, ses consommateurs, son état initial et les problèmes confirmés ou à vérifier. Grouper seulement les fichiers homogènes explicitement listés. Enregistrer un diagnostic initial factuel et les mesures de référence, puis corriger P0 avant toute refonte structurelle et poursuivre P1, P2, P3. Ne pas relire le dépôt en boucle : reprendre les points et preuves utiles. Ne pas confondre l'inventaire d'un fichier avec sa validation ; aucune priorité ne peut masquer un fichier non vérifié.

## P0 — Corriger les fondations avant toute réorganisation

Trois reproductions indépendantes sur Windows, avec de vrais dépôts Git temporaires et sans fournisseur, réalisées sur `39f7e27` (code identique à la référence #16). Ne pas les traiter comme des cas théoriques :

| Défaut confirmé | Reproduction / cause | Critère obligatoire |
|---|---|---|
| Un fichier modifié masqué par `skip-worktree` n'entre pas dans l'arbre | `workspace.snapshot`, puis `Checkout.holds` : a.py reste ancien dans l'arbre alors que le dossier contient un autre contenu | Refuser proprement un état non prouvable, ou capturer exactement les changements autorisés. Le test et le reviewer voient forcément le même arbre. |
| Modification masquée après snapshot | `assume-unchanged` appliqué après capture ; `Checkout.holds` renvoie True malgré le changement | Même invariant à tous les points critiques : prévalidation, postvalidation, preuve, revue, reprise, intégration et livraison. Pas de simple correctif local au snapshot. |
| Import Python d'un sous-module supprimé dans le worktree | Avec un package namespace encore présent, un editable install permet au test de charger le sous-module du dépôt principal. Fixture `CheckedTree.imported` avec suppression de part.py et maintien d'un autre fichier. | Le test échoue ou refuse avec explication si son code ne provient pas de l'arbre testé ; aucun succès obtenu grâce au dépôt principal. |

Inclure les autres limites restantes du contrat #16 : fichiers ignorés ou externes modifiés pendant les tests/revue, cache de test légitime, lien/symlink, changement de mode, suppression/renommage interrompu, index verrouillé après arrêt, imports personnalisés, réservations et lecture tardive de compte Claude/Codex. Distinguer une menace sur l'intégrité de la validation des limites documentées d'un worktree (pas un bac à sable OS). Préserver le travail utilisateur, refuser en cas de doute, sans scan de la machine ou suppression agressive. Tests de régression qui échouent AVANT le correctif et passent après, avec cas positif. Une source de vérité pour l'arbre et son identité, état et transitions explicites ; ne pas multiplier les vérifications ad hoc à chaque appel.

P0 inclut les régressions #16 qui restent pertinentes : indépendant de tous les auteurs, reçu lié à l'arbre, quotas courts/hebdo, reset et compte inconnu, budget partagé atomique, pas de dépense supplémentaire, verrou, interruption/reprise, arbre source utilisateur intact, validation et publication. Préserver les tests de #16 et vérifier les chemins réels de reprise. Corriger la cause, non seulement le symptôme. Envisager de désactiver ou retirer une option expérimentale si elle ne peut être rendue sobre et fiable ; toute conséquence fonctionnelle doit être expliquée et validée contre le contrat.

## P1 — Audit de chaque fichier et simplification de l'architecture

Inventorier tous les fichiers suivis (`git ls-files`) et tenir un tableau compact par fichier ou groupe homogène explicitement listé : rôle, consommateurs, conformité, problèmes, action, preuve, état. Inclure src, tests, scripts, lanceur, configuration, CI, docs et points d'entrée ; assets, licences et archives : vérifier leur rôle sans réécrire les preuves historiques ou les sources tierces. Aucun fichier ne disparaît de l'inventaire. Examiner les usages indirects (CLI, MCP, imports dynamiques, tests, docs, config) avant de supprimer du code. Ne pas supprimer une API documentée simplement parce que Graphify ne voit aucun appel.

Utiliser Graphify local selon `AGENTS.md` pour orienter les lectures et calculer les dépendances, puis confirmer dans les sources, avec AST/recherche Git et tests. `cli_events.py` est partiellement extrait par le parseur : lecture directe obligatoire. Regrouper les recherches, éviter de charger le graphe entier dans le contexte.

Priorité des zones : controller (789 lignes), engine (705), workspace (515), routing (504), validation, store, process, cli_events, quota_state et quota_sources. Le graphe pointe notamment les fonctions execute, deliver, run_batch, review, choose, progress et run_local ; une forte connectivité ne prouve pas un défaut. Examiner responsabilités, dépendances, données durables vs session, état global, branches de décision, duplication sémantique, paramètres, exceptions, contrat public. Faire une architecture simple en couches, sans cycle, avec un propriétaire par décision, des interfaces courtes et explicites. Mutualiser uniquement une logique réellement commune ; pas de classe, framework, wrapper, helper ou module supplémentaire sans bénéfice mesurable. Ne pas déplacer la complexité d'un fichier vers un autre pour réduire un compteur.

Le code mort confirmé et les doublons injustifiés doivent disparaître. Garder les tests utiles et les compatibilités consommées, même peu connectées. Supprimer dépendances, options et scripts réellement inutilisés après preuve. Documenter les responsabilités et les flux de décision sans recopier le code. Éviter la refonte du runtime entier ou l'import d'un autre orchestrateur.

## P2 — Sobriété, métriques et facilité de développement

Comparer sur la même machine et les mêmes scénarios que #16, baseline #15 et candidat #16 : temps mural et CPU cumulé séparés, pic RAM process-tree, temps d'ouverture, opérations Git/SQLite, appels, taille de contexte, tokens d'entrée/cache/sortie, réessais, latence par étape, qualité et échecs. Au moins trois passages alternés par scénario local utile, médiane et dispersion. Tester Windows. Ne pas attribuer une réduction de tokens du fournisseur à un simple cache ou à la longueur du prompt ; ne pas convertir tokens en quota.

Baseline observée #15 : 4 946 lignes Python src ; #16 : 5 784 lignes, 17 modules ; graphe #16 1 646 nœuds, 3 593 relations (inclut les sources de tests, scripts, symboles et textes techniques extraits par l'analyse statique), aucun cycle d'import détecté. 488 tests locaux rapportés par Claude, 6 ignorés ; CI Ubuntu et Windows de #16 verte sur `729aa6b`, à ne pas réutiliser comme preuve de #17. Sur #16 un lot simulé : 2,44 s -> 1,82 s et 46 -> 31 opérations Git face à #15. Ne pas extrapoler aux appels natifs. Comparer lignes de production et scripts séparément, nombre de fonctions et chemins complexes, dépendances, duplication démontrée et coût des preuves. Les lignes seules ne sont pas un objectif : examiner l'utilité de la logique et les garanties apportées. Réduire les coûts et la complexité injustifiée sans perdre les invariants. Pas de seuil arbitraire ou de score artificiel.

Pour le développement du dépôt : Claude développe par lots cohérents, après l'audit initial ; lecture ciblée des règles et sources concernées ; Codex audite indépendamment en lecture seule le diff exact et les preuves, contre-audit limité aux corrections, pas de relecture intégrale répétée ni de transmission du graphe complet. Utiliser les CLI natives avec les abonnements existants, sans passer par le runtime Orchestrator ni modifier les réglages personnels. Les appels de revue de code ne constituent pas une campagne native de certification. Mesurer le coût réel de ces audits quand disponible. Les nouvelles extensions du runtime restent hors périmètre de #17 ; elles sont réservées aux versions ultérieures dans la roadmap des versions.

## P3 — Validation professionnelle et certification

- Tests ciblés pendant le développement. Rejouer les défauts de P0, contrats du moteur, tests négatifs, concurrence, compatibilité Windows, interruption/reprise et non-régression. Tests sur dépôts temporaires, sans toucher les travaux de l'utilisateur, sans modèle.
- Une fois le candidat cohérent : unittest complet, compileall src/scripts, lanceur PowerShell, diff --check, une CI finale Windows sur le même SHA. Audit indépendant Codex du candidat avec preuves et vérification des axes de qualité ; refaire uniquement les vérifications invalidées par un changement.
- Reprendre P-1/P0/P1/P2/P3/P4 de #16 : comparatif externe encore partiel, sessions natives et modes A/B, coût réel et indépendance non certifiés. Comparatif externe complet si admissible sans pile lourde, sinon expliquer NOT_RUN/BLOCKED ; B reste inactif si non prouvé. Campagne native uniquement après autorisation explicite, plafonds et facturation vérifiés (aucune API payante, aucun appel hors abonnement). Si elle manque, économie/autonomie native NOT_RUN et V1 non certifiée.
- Aucune fusion automatique ; livrer un verdict argumenté et les preuves, pas une déclaration de perfection. 10/10 est l'objectif de qualité sur chaque axe, évalué selon des critères explicites et réfutables : aucun défaut bloquant/important connu, aucune non-conformité non traitée, aucun code mort/doublon confirmé, pas de cycle, performances et sobriété justifiées, couverture des invariants et documentation exacte. Une note n'est pas une preuve. Justifier séparément les axes architecture, simplicité, maintenabilité, fiabilité, sécurité/isolation, performances, sobriété IA, couverture des invariants, documentation et facilité de développement, avec mesures ou critères et preuves. Toute limite, décision ou test manquant reste visible. Ne pas déclarer un fichier, une priorité ou la V1 DONE si partiel, mal implémenté ou non testé.

## Inventaire et audit des fichiers suivis

Chaque fichier de `git ls-files` appartient à une ligne. « Lu » : contenu lu en entier pour ce chantier. « Rôle vérifié » : usage et liens contrôlés, contenu non réécrit (archive, licence, source tierce). Consommateurs confirmés par recherche Git et AST, le graphe n'ayant servi qu'à orienter.

### Moteur (`src`), lu

| Fichier | Rôle et consommateurs | Constat | Action et preuve | État |
|---|---|---|---|---|
| `workspace.py` | Verrou, lecture du dossier, capture, intégration ; tous les flux | Trois défauts P0. `observe` contournable par une marque Git, imports du dépôt principal | Une seule lecture qui refuse, index reconstruit à la capture, `lost_modules`, sonde d'import qui refuse sans réponse ; `test_lock`, `test_boundaries` | DONE : voir le lot L01 |
| `controller.py` | Lots, revue, livraison ; `cli` | `deliver` portait commit, push et CI. Deux lectures directes de `git status`. Contrôle de la PR jamais testé | `commit_lot`, `push`, `remote_head`, `await_ci`, `audit_evidence`, `paid_answer` ; `test_publication`, `test_pipeline` | DONE |
| `engine.py` | Appel d'un fournisseur, contrôles ; `controller`, `agent_orchestrator` | `execute` mélangeait réservation et processus. Une réponse payée était perdue si l'arrêt venait pendant la lecture du quota | `run_cli` extrait, réponse sauvée avant cette lecture, `developed` ; `test_pipeline`, `test_stops` | DONE |
| `routing.py` | Rôles et quotas ; `controller`, `engine`, `cli` | Tuple anonyme à quatre champs, valeur de retour inutilisée | `Signal` nommé ; `test_routing`, `test_signals17` | DONE |
| `validation.py` | Contrôles, reçu, règles ; `controller`, `engine` | Dense mais une règle par fonction, aucune duplication trouvée | Aucune modification : un découpage déplacerait la complexité | DONE |
| `process.py` | Processus et Git ; tous | Lire un dossier pouvait écrire l'index ou interroger un moniteur | Options Git fixées à un seul endroit ; `test_lock` | DONE |
| `cli_events.py` | Flux des CLI ; `engine` | Quatre branches répétées | `_answer` commun ; `test_agent_orchestrator` | DONE |
| `cli.py` | Ligne de commande ; `Orchestrator.ps1` | `main` portait cinq commandes | `read_policy`, `confirm_quota`, `installed` ; `test_cli` | DONE |
| `settings.py` | Configuration, commandes ; `engine`, `routing` | Deux constantes mortes, `effort_args` non documenté | Supprimées, documenté | DONE |
| `agent_orchestrator.py` | Serveur MCP ; hôtes, `codex_plugin_mcp.py` | Deux formes de la même phrase | Une forme ; `test_agent_orchestrator` | DONE |
| `store.py` | État SQLite ; tous | Aucun défaut trouvé | Espacement seulement | DONE |
| `quota_state.py`, `quota_sources.py` | Fenêtres et lecture Codex ; `routing` | Aucun défaut trouvé | Aucune | DONE |
| `capabilities.py`, `metrics.py`, `pipeline.py`, `windows_job.py` | Capacités, coûts, lot en avance, job Windows | `pipeline`, inactif par défaut, recomptait un lot déjà payé | `written` corrigé ; `test_pipeline` | DONE |
| `ecc/architecture.md`, `ecc/queries.md`, `ecc/security.md`, `ecc/LICENSE` | Listes de revue ; `capabilities` | SHA-256 et licence contrôlés par `test_ecc` | Aucune | DONE |
| `README.md` | Chemin d'une demande | Exact | Aucune | DONE |

### Tests

| Fichiers | Constat | État |
|---|---|---|
| `test_lock`, `test_boundaries`, `test_controller`, `test_pipeline`, `test_sobriety`, `test_audit_cost`, `test_blockers16`, `test_stops`, `test_simplification` | Cas P0 et constats d'audit ajoutés, vus en échec avant correction | DONE |
| `test_guarantees`, `test_parallel_tests` (nouveaux) | Refus de relecture, de livraison et de configuration ; lanceur des tests | DONE |
| `test_publication` (nouveau) | 14 refus de publication : chacun retiré à son tour, chaque retrait est détecté | DONE |
| `test_agent_orchestrator`, `test_bilan`, `test_cli`, `test_context14`, `test_core14`, `test_ecc`, `test_entrypoints`, `test_essai_reel`, `test_evidence`, `test_faults`, `test_lot2`, `test_lot3`, `test_metrics`, `test_planning14`, `test_process_tree`, `test_projects`, `test_quota_sources`, `test_quota_state`, `test_resume17`, `test_routing`, `test_signals17`, `test_validation`, `fixtures`, `README.md` | Rôle vérifié, exécutés. Recherche automatique : aucun test sans assertion propre ou par fonction commune, aucune fixture inutilisée | DONE |

Couverture par ligne de `src` dans le processus de test et ses enfants Python : 94 % avant `test_publication`. Les lignes restantes sont surtout des refus de configuration et la sortie d'erreur de la ligne de commande. Le lot L06 couvre les refus importants : 94,9 % avant `test_guarantees`.

### Scripts, lanceur, configuration et CI, lus

| Fichiers | Constat | État |
|---|---|---|
| `scripts/essai_reel.py` | Construisait sa propre preuve d'audit : réutilise maintenant celle du contrôleur | DONE |
| `scripts/native_evidence.py`, `scripts/benchmark.py`, `scripts/codex_plugin_mcp.py`, `scripts/test-launcher.ps1`, `Orchestrator.ps1` | Aucun défaut trouvé | DONE |
| `scripts/parallel_tests.py` (nouveau) | Tous les tests ou les modules nommés, sur tous les cœurs | DONE |
| `scripts/README.md` | `comparer` manquait parmi les commandes qui appellent une IA : corrigé | DONE |
| `.github/workflows/ci.yml`, `mcp.json`, `plugin.json`, `.agents/plugins/marketplace.json`, `.gitignore`, `.gitattributes`, `.graphifyignore`, `.editorconfig` | Cohérents avec le dépôt | DONE |

### Documents, site et fichiers de communauté

| Fichiers | Constat | État |
|---|---|---|
| `docs/configuration.md` | Limites P0 et `effort_args` ajoutés, phrase sur une ancienne réponse retirée | DONE |
| `docs/architecture.md`, `docs/README.md`, `CHANGELOG.md`, `AGENTS.md` | Mis à jour | DONE |
| `CONTRIBUTING.md`, `.github/PULL_REQUEST_TEMPLATE.md` | Demandaient `scripts/housecheck.py`, absent du dépôt : corrigé | DONE |
| `SECURITY.md`, `PRODUCT.md` | Version 0.1.x et interface réseau inexistantes, Codex oublié : corrigé | DONE |
| `README.md`, `docs/windows.md`, `docs/example-complex-task.ru.md`, `docs/screenshots/README.md`, `skills/agent-orchestration/SKILL.md`, `.github/ISSUE_TEMPLATE/bug_report.md`, `config.yml`, `feature_request.md` | Lus. `CLAUDE.md` retiré par `d64735b`. Aucun lien relatif mort dans le dépôt | DONE |
| `DESIGN.md`, `.impeccable/config.json`, `design.json`, `design-full.md`, `surfaces/site-index-html.md`, `site/index.html`, `site/ru/index.html`, `site/assets/style.css` | Site amont, non publié ici. Aucune classe CSS inutilisée. Version russe et fiches de design : rôle vérifié seulement | DONE |
| `LICENSE`, `CODE_OF_CONDUCT.md`, `UPSTREAM.md`, `docs/upstream/automation/dependabot.yml`, `workflows/house-style.yml`, `pages.yml`, `release.yml` | Licence et provenance, rôle vérifié, non modifiés | DONE |
| `docs/archive/*.md`, `docs/archive/benchmarks/14-local.jsonl`, `15-local.jsonl`, `docs/archive/roadmap/*.md`, `docs/roadmap/16-v1-performance-simplicity.md` | Preuves historiques, rôle vérifié, non réécrites | DONE |
| `docs/roadmap/17-code-quality-foundations.md` | Ce contrat | DONE |

## Décisions sur les limites reprises de #16

| Limite | Décision |
|---|---|
| Fichier ignoré changé pendant les tests | Limite documentée. Les caches normaux changent aussi : comparer refuserait des contrôles corrects. Le relecteur reçoit désormais le nom des fichiers ignorés, et un changement ultérieur invalide la preuve |
| Dossier partiel (`sparse-checkout`) | Refusé : même marque Git qu'une modification cachée |
| Lien, changement de mode, suppression ou renommage interrompu | Couverts par l'arbre Git et les tests de #16, conservés |
| Index verrouillé après un arrêt | Retrait manuel documenté. Une lecture n'écrit plus l'index, ce qui réduit le cas |
| Import personnalisé | Refusé s'il nomme le dépôt principal. `uv run`, lanceurs semblables et crochet qui calcule son dossier sans le garder : limite documentée |
| Réservation, lecture tardive d'un compte | Règles de #16 conservées. Une réponse terminée est sauvée avant la lecture du quota ; seul l'instant qui précède cette sauvegarde reste une limite. Un refus tardif de Claude peut bloquer brièvement un nouveau compte, jamais l'inverse |

## Mesures #15, #16 et #17

Même machine Windows, fournisseurs simulés, Git réel, cinq passages alternés. Médiane, puis minimum et maximum. CPU et RAM de tout l'arbre de processus, démarrage de Python compris. Aucune mesure de tokens réels.

| Scénario | Temps (ms) #15 / #16 / #17 | CPU cumulé (ms) | RAM max (Mio) | Commandes Git | Caractères envoyés |
|---|---|---|---|---|---|
| Lot simple | 2 465 [2 441-2 561] / 1 938 [1 849-1 986] / 2 058 [2 011-2 082] | 3 219 / 2 422 / 2 516 | 30,6 / 31,7 / 31,4 | 46 / 31 / 34 | 11 245 / 10 396 / 10 396 |
| Deux fichiers | 2 577 [2 514-2 681] / 1 980 [1 954-2 076] / 2 128 [2 093-2 217] | 3 312 / 2 562 / 2 641 | 30,6 / 31,4 / 31,2 | 46 / 32 / 35 | 19 608 / 10 667 / 10 667 |
| Correction | 3 267 [3 225-3 363] / 2 823 [2 792-2 990] / 3 236 [3 179-3 349] | 3 984 / 3 375 / 3 812 | 32,9 / 33,6 / 33,6 | 59 / 47 / 55 | 19 674 / 10 848 / 10 848 |
| Reprise | 2 723 [2 683-2 823] / 2 216 [2 173-3 212] / 2 322 [2 296-2 381] | 3 266 / 2 797 / 2 875 | 30,8 / 31,6 / 31,2 | 51 / 37 / 40 | 19 120 / 10 293 / 10 293 |
| Prévol | 302 [300-340] / 147 [140-153] / 196 [193-209] | 672 / 562 / 672 | 22,1 / 22,9 / 23,3 | 5 / 2 / 3 | 0 |

Mesuré sur `4426adf`. #17 est plus lent que #16 : 5 à 7 % par lot, 15 % avec une correction, 49 ms au prévol. Il reste 15 à 17 % plus rapide que #15, et 1 % avec une correction. La cause est mesurée : Git prend environ 94 % du temps d'un lot simulé, et la capture relit chaque contenu et vérifie marques et liens (lot L02). Ces garanties sont conservées : l'écart, au plus 0,41 s, est faible devant un appel d'IA.

Par étape, lot simple, #16 puis #17, mesuré après L06 : Git 1,74 et 1,86 s ; SQLite 51 et 53 opérations, 0,08 et 0,09 à 0,17 s ; création du worktree 0,17 et 0,17 s ; validation 0,14 et 0,20 s ; livraison 0,70 et 0,70 s.

Parallélisme, deux lots, trois passages : l'un après l'autre (A) 23,9 s, relecture pendant l'écriture du suivant (B) 19,8 s, mêmes quatre appels. Gain de 17 %, dû aux durées simulées des appels : rien n'est prouvé avec de vraies IA, donc B reste inactif par défaut.

| Volume | #15 | #16 | #17 |
|---|---|---|---|
| Lignes de `src` | 4 946 | 5 784 | 6 126 |
| Fonctions | 286 | 342 | 373 |
| Décisions | 1 744 | 1 979 | 2 081 |
| Lignes de `scripts` | 981 | 1 034 | 1 093 |
| Tests | - | 488 | 563 |

Les lignes ajoutées portent le refus des marques Git, la recherche des modules perdus et l'information du relecteur. Le découpage de `deliver`, `execute` et `main` ajoute des en-têtes de fonction. La sonde d'import et la sauvegarde des réponses payées viennent des constats d'audit. Le volume total n'a pas baissé.

## Audit indépendant de Codex

Codex CLI, abonnement, lecture seule, modèle `gpt-6.2-sol`, effort medium. Trois appels, le dernier autorisé à part.

| Commit | Portée | Verdict | Tokens entrée / cache / sortie |
|---|---|---|---|
| `8c33733` | Diff de `src` et `scripts` depuis `1039167`, donc aussi `39f7e27` jamais relu | FAIL : 3 importants, 3 mineurs, 1 simplification | 383 148 / 320 926 / 5 485 |
| `c43996c` | Corrections seulement | FAIL : 1 point resté ouvert, 2 nouveaux défauts importants | 282 469 / 241 041 / 3 170 |
| `1582d3d` | Les trois corrections de `8ce1982` | FAIL : les trois sont fermées, 1 nouveau défaut important | 152 927 / 135 292 / 1 812 |

| Constat | Suite | Test |
|---|---|---|
| Module unique redirigé par setuptools. Voisins trouvés en corrigeant : `NAMESPACES`, mode strict | Fermé par Codex | `test_an_install_that_cannot_be_redirected_is_refused_only_when_it_is_used` |
| Sonde d'import muette ou expirée acceptée | Fermé par Codex | `test_a_python_that_does_not_say_what_it_imports_proves_nothing` |
| Réponse payée perdue par un arrêt | Corrigé, complété pour un verdict payé avec le dernier quota, puis fermé par Codex | `test_a_stop_while_the_quota_is_read_loses_no_answer`, `test_a_paid_verdict_is_used_even_when_it_took_the_last_quota` |
| Édition locale pendant l'attente de la CI | Contesté, accepté par Codex : la CI juge le commit poussé | - |
| Liste des fichiers ignorés coupée sans le dire | Fermé par Codex | `test_a_cut_list_says_how_many_files_are_missing` |
| Type d'erreur changé | Fermé par Codex | `test_confirmation_command` |
| Comparaison d'un chemin avec lui-même | Fermé par Codex | `test_lock` |
| Contre-audit : écrivain interrompu pris pour terminé, introduit par la correction précédente | Fermé par Codex | `test_an_interrupted_writer_is_not_taken_for_a_finished_one` |
| Contre-audit : `python -mmodule` refusé | Fermé par Codex | `test_the_options_of_python_end_where_its_program_starts` |
| Dernière relecture : `py -V:3.12` pris pour un affichage de version, donc import non vérifié. Introduit par la correction précédente | Fermé par Codex dans L01 | Même test, cas du lanceur Windows |

Chaque test a été vu en échec avant sa correction, sauf la contestation. La suite est dans le lot L01, qui a reçu un PASS limité à son périmètre.

## Lot L01 — Fiabilité

Critère : une commande de test qui lance Python ne peut ni sauter le contrôle des imports, ni faire interroger un autre Python que le sien, ni être refusée sans raison. Un arrêt à n'importe quel moment ne perd ni travail ni réponse déjà sauvée.

**Cause racine.** `interpreter` répondait `None` pour « n'importe rien » et pour « forme inconnue » : tout oubli sautait le contrôle. `python_options` ne répond plus `None` que pour les formes exactes qui affichent une version ou une aide ; une option inconnue est gardée et Python la juge.

| Commande | Avant (`a0d59d1`) | Après |
|---|---|---|
| Programme installé par `pip --user`, `pipx` ou `uv tool` | Contrôle sauté. Vérifié : le code du dépôt principal est validé | Python lu dans le programme |
| `py script.py` avec `#!python3.13`, ou un chemin relatif | Autre Python interrogé. Vérifié : même effet | Même première ligne donnée au lanceur |
| `pythonw`, `python3.13t`, `pypy3`, `graalpy`, script `pip` au chemin long sous Linux | Contrôle sauté | Reconnus |
| `python -bb`, `python -- script` | Refusés à tort | Acceptés |
| Programme trouvé par un `PATH` relatif sous Linux | Cherché depuis le mauvais dossier | Cherché depuis celui de la commande |
| Python lu dans un programme, mais absent ; erreur de disque pendant la sonde | Contrôle sauté | Refusé |

| Preuve | Résultat |
|---|---|
| 752 formes comparées aux vrais `python`, `py` et `pyw` (3.15.3 et 3.13.17), sur `0a84398` | Aucun contrôle sauté, aucun refus injustifié |
| 39 combinaisons de première ligne et d'écriture du script, comparées au vrai lanceur | Même Python à chaque fois |
| Mutation des nouvelles règles | 33 détectées sur 34 ; la dernière ne peut tourner que sous Linux |
| Arrêts réels du programme avant chacun de ses effets, 4 scénarios simulés | 371 arrêts, 371 reprises livrées |

Un appel n'est payé deux fois que si l'arrêt tombe entre sa fin et sa première sauvegarde : limite déjà documentée. Le balayage des arrêts simule les fournisseurs : ce n'est pas une preuve native.

| Codex, Medium, lecture seule | Verdict | Tokens entrée / cache / sortie |
|---|---|---|
| Audit de `0a84398`. Un premier envoi, coupé avant tout verdict, n'a pas donné de compteur | FAIL : `py -V:3.12` fermé, 3 importants | 90 814 / 68 160 / 2 053 |
| Contre-audit de `8751b23` | FAIL : PyPy fermé, 1 mineur, 1 important | 49 604 / 29 716 / 1 724 |
| Second contre-audit, autorisé à part, de `f622113` | FAIL : les deux fermés, 1 nouvel important | 45 161 / 36 900 / 1 290 |
| Dernier contre-audit, autorisé à part, de `d8345bc` | **PASS** : constat fermé, aucun nouveau défaut | 43 017 / 36 283 / 360 |

Les constats du premier contre-audit, corrigés dans `31c87d8`, sont fermés : un programme absent du worktree était lu dans le dossier du contrôleur ; une première ligne relative sans guillemets dans un dossier avec espace est maintenant écrite entre guillemets.

Le dernier constat est traité dans `4133b8e` : sous Linux, `lien/../programme` était simplifié avant de suivre le lien, donc la sonde pouvait lire un autre programme. Introduit par `31c87d8`. La correction est celle que Codex propose ; test vu en échec avant, et cas réel exécuté dans la CI Ubuntu. Fermé par Codex.

[CI](https://github.com/r9327/Orchestrator/actions/runs/52361746018) de `d8345bc` : 516 tests sur Ubuntu et sur Windows, 0 échec. Le PASS de Codex porte sur le choix du Python interrogé, pas sur tout le candidat #17. Le balayage des arrêts et les 752 formes datent de `0a84398` ; `python_options`, le moteur et le contrôleur n'ont pas changé depuis.

Reprise dans L02 : `tools_key` cherchait encore le programme depuis le dossier du contrôleur sous Linux.

## Lot L02 — Sécurité et isolation

Méthode : attaquer chaque garantie sur de vrais dépôts temporaires, puis écrire le test, le voir échouer et corriger. Code : `53adfcf`.

| Garantie attaquée | Avant | Maintenant |
|---|---|---|
| Secrets reçus par un agent | `AWS_SECRET_ACCESS_KEY`, `SECRET_KEY`, `GITHUB_PAT`, `DB_PASS`, `DATABASE_URL` et d'autres passaient | Retirés, selon les mots du nom ou une adresse avec mot de passe |
| Dépôt Git créé dans le travail | Testé, puis livré comme un simple numéro de commit, sans ses fichiers | Refusé, travail conservé |
| Lien ajouté vers l'extérieur (Linux) | Accepté | Refusé, travail conservé |
| Dépôt nommé par l'environnement (crochet ou alias Git) | `GIT_WORK_TREE` faisait capturer un autre dossier | Ignoré pour Git, les agents et les tests |
| Modification de même taille et même date (Windows) | Non capturée | Capturée : Git relit le contenu de chaque fichier |
| Objet masqué par `git replace` | Changement invisible | Ignoré |
| Programme couvert par la preuve (Linux) | Cherché depuis le dossier du contrôleur | Cherché depuis le dossier de la commande |
| Noms de fichiers de clés | `id_ed25519`, `id_ecdsa`, `.p12`, `.netrc`, `.pypirc`, `.gitmodules` modifiables | Protégés |

Preuves : 9 tests ajoutés ou étendus. Vus en échec sous Windows avant la correction, sauf les deux propres à Linux, que seule la CI Ubuntu exécute. 15 règles cassées une par une : 14 détectées ; la dernière révélait un test trop faible, corrigé puis vu en échec. 524 tests locaux, 9 ignorés, 0 échec ; 524 tests sur Ubuntu, dont les deux propres à Linux.

Coût : 34 commandes Git par lot simulé au lieu de 32, plafond du test relevé d'autant. La relecture du contenu prend 1,1 s pour 5 000 fichiers sous Windows, une fois par capture. `src` : 51 lignes de plus, corrections de l'audit comprises. La preuve lit le contenu du programme : 0,4 ms pour `python`, 62 ms pour `node`.

Limites, écrites dans `docs/configuration.md` :
- les réglages et crochets Git de la machine sont de confiance ; un filtre `clean` enregistre un autre contenu que celui que lisent les tests ;
- après la capture, une modification de même taille et même date reste invisible sous Windows ;
- un secret sous un nom inhabituel n'est pas reconnu, et les tests approuvés gardent tout l'environnement ;
- un worktree n'est pas un bac à sable du système.

### Audit indépendant

Codex Medium, lecture seule, `dd998f2` : FAIL, 5 constats importants, 82 422 tokens en entrée dont 57 699 en cache, 2 809 en sortie. Tous retenus et corrigés dans `f3ed149`, 525 tests locaux, 0 échec.

| Constat | Correction |
|---|---|
| Un lien absolu vers le worktree marche pendant les tests, puis casse après livraison | Lien absolu refusé, comme un lien relatif qui sort puis revient par le nom du dossier, cas que Codex n'avait pas cité |
| Les tests et agents voyaient les objets de `git replace`, pas la capture | Désactivé pour tous les programmes lancés |
| `DB_PASSWORD2` arrivait à l'agent | Chiffres acceptés après le mot |
| Un programme remplacé avec la même taille et la même date gardait sa preuve | Contenu lu au lieu de la taille et de la date |
| `.npmrc` et `.git-credentials` modifiables | Protégés |

Chaque test a été vu en échec avant, sauf celui des liens, propre à Linux : il n'est exécuté que par la CI Ubuntu.

Contre-audit Codex Medium, lecture seule, `bff522e` (525 tests verts sur Ubuntu) : FAIL, 50 551 tokens en entrée dont 30 247 en cache, 1 909 en sortie. Quatre constats fermés, celui des liens ouvert, un important et un mineur ajoutés par les corrections. Traités dans `a066746` :

| Constat | Correction |
|---|---|
| Un lien passant par un autre lien pouvait sortir du worktree et y revenir sans être vu | Une seule marche, étape par étape, comme le système |
| `current/../../shared`, qui ne sort jamais, était refusé | Même correction |
| Un programme exécutable mais illisible arrêtait les contrôles (Linux) | Il s'exécute, sans preuve réutilisable |

La marche est comparée à un résolveur écrit à part sur 9 330 liens simulés : aucune différence. La CI Ubuntu, retirée depuis, a refait la comparaison avec de vrais liens : 527 tests, 0 échec, sur `894916b`. 527 tests locaux, 11 ignorés, 0 échec.

Dernier contre-audit Codex Medium, lecture seule, `894916b` : FAIL, 45 802 tokens en entrée dont 38 022 en cache, 1 381 en sortie. Suivi des liens fermé ; deux points propres à Windows, reproduits avec une vraie jonction et une vraie interdiction de lecture, puis traités dans `32bc863` :

| Constat | Correction |
|---|---|
| Important, ajouté par la marche : un lien passant par une jonction pouvait lire hors du worktree | L'emplacement final est résolu, jonctions comprises |
| Un programme interdit de lecture arrêtait encore les contrôles, car `os.access` ignore les droits de Windows | Le fichier est ouvert pour le savoir |

528 tests locaux, 10 ignorés, 0 échec ; de nouveau 9 330 liens simulés sans différence.

Contre-audit suivant, autorisé à part, `62d7250` ([CI Windows](https://github.com/r9327/Orchestrator/actions/runs/52375143322) verte, 528 tests) : FAIL, 60 669 tokens en entrée dont 42 977 en cache, 1 164 en sortie. Droits de lecture fermés. Traités dans `f651459` :

| Constat | Correction |
|---|---|
| Important : une jonction pouvait sortir du worktree, puis une autre y revenir | Cause racine : contrôler l'arrivée ne suffit pas. Une jonction vise toujours un chemin absolu et Git ne la livre pas : un lien ajouté qui la traverse est refusé, comme un lien absolu. Le contrôle final est supprimé |
| Mineur : un Python supprimé pendant la lecture arrêtait les contrôles | Aucune preuve réutilisable, sans arrêt |

529 tests locaux, 10 ignorés, 0 échec, avec de vraies jonctions enchaînées.

Contre-audit suivant, autorisé à part, `2fb039b` ([CI Windows](https://github.com/r9327/Orchestrator/actions/runs/52377969029) verte, 529 tests) : FAIL, 68 993 tokens en entrée dont 48 375 en cache, 1 634 en sortie. Jonctions fermées. Un constat classé important, improbable car il demande une mise à jour de Python entre deux lectures, deux fois de suite : la preuve pouvait rester réutilisable sans le contenu du programme. Traité dans `a2173e0` : le contenu fait partie du résultat que les deux empreintes partagent déjà. 529 tests locaux, 10 ignorés, 0 échec.

Dernier contre-audit, autorisé à part, `8a2fc9f` ([CI Windows](https://github.com/r9327/Orchestrator/actions/runs/52380942207) verte, 529 tests) : **PASS**, constat fermé, aucun nouveau défaut, 59 059 tokens en entrée dont 42 552 en cache, 602 en sortie.

Chaque relecture portait sur les corrections de la précédente : le PASS clôt cette suite, pas le candidat #17 entier, dont l'audit est réservé à L11. Les tests propres à Linux n'ont plus de CI ; leur dernière preuve est `894916b`.

## Lots L03 à L10

Développés ensemble, puis audités par Codex avec un verdict par lot. Code : `1111b9c`.

| Lot | Travail réalisé | Preuve |
|---|---|---|
| L02, rouvert | Sous Windows, Git écrit souvent un lien comme un fichier texte : un lien ajouté vers l'extérieur était accepté. Il est maintenant suivi, sous tous les noms que Windows accepte (casse, point final) | `test_boundaries.Isolation`, vu en échec avant |
| L03 | `quota_state` devient le seul propriétaire des refus de fournisseur, que `routing` écrivait aussi. Fonctions utilisées par d'autres modules rendues publiques. Aucun cycle entre les 17 modules | `docs/architecture.md` nomme les propriétaires ; suite complète |
| L04 | Deux paramètres jamais fournis retirés. Recherche par AST : aucun import, constante ou variable inutilisé, aucun bloc en double | Codex : un paramètre restant, retiré |
| L05 | Commentaires et descriptions MCP russes traduits en anglais. Descriptions MCP : 6 859 à 4 897 octets | Noms et champs des outils inchangés, vérifié par Codex |
| L06 | `test_guarantees` : refus de relecture, de livraison et de configuration. Deux tests de liens ignorés sous Windows y tournent maintenant. Couverture par ligne de 94,9 % avant ces tests | 41 protections retirées une à une : 41 détectées. Deux trous trouvés ainsi, comblés |
| L07 | Les 13 réglages d'isolation de Codex sont reconnus par la CLI installée. Contexte de départ mesuré sans modèle : 68 318 à 51 110 caractères dans ce dépôt | Tokens réels : L11 |
| L08 | Voir « Mesures ». 395 arrêts forcés, un avant chaque effet de 4 scénarios simulés : 395 reprises livrées | Rejoué sur `4426adf` |
| L09 | Propriétaires des états, liens sous Windows, `CODEX_BIN`, commandes de développement | 29 documents actifs : aucun lien ni ancre mort |
| L10 | `scripts/parallel_tests.py` lance tous les tests ou les modules nommés, et échoue si un test demandé n'a pas tourné. La CI l'utilise | Deux modules, 77 tests : 24 s. Suite complète : 233 s |

Suite complète sur `1111b9c` : 553 tests, 8 ignorés, 0 échec. Les 8 sont propres à Linux ou demandent un privilège que Windows refuse à ce compte.

### Audit indépendant de L02 à L10

Codex Medium, lecture seule, abonnement ChatGPT, aucun crédit.

| Audit | Verdict | Tokens en entrée (dont cache) / sortie |
|---|---|---|
| `e15d00d` | FAIL : liens sous une autre casse, liste Git trop longue dans un grand dépôt, commande de test qui pouvait oublier un module. L03, L04, L05, L07, L08, L09 PASS, L06 et L10 FAIL | 1 423 732 (1 312 672) / 8 719 |
| `8cd92f8` | L04 à L10 PASS, liens FAIL | 117 760 (89 511) / 2 936 |
| `1111b9c` | **PASS** | 44 571 (28 807) / 569 |

Points mineurs contestés avec leurs raisons et acceptés par Codex : la réparation d'un audit illisible part d'une nouvelle session, une lecture SQLite de 1 à 2 ms est faite deux fois après un appel, et le dossier est relu après un contrôle facultatif qui n'a pas démarré. Un constat sur les noms accentués ne se reproduit pas : Git enregistre alors un fichier ordinaire. Codex l'a fermé.

## Lot L11 — Certification et livraison

### Audit final du candidat complet

Codex Medium, lecture seule, abonnement ChatGPT, aucun crédit. Le premier appel couvre tout le candidat, les suivants les corrections et leurs interactions. Il cherchait les défauts entre modules, que les audits par lot ne voient pas.

| Commit | Verdict | Tokens en entrée (dont cache) / sortie |
|---|---|---|
| `8edad96` | FAIL : 5 constats importants | 1 333 562 (1 234 932) / 5 919 |
| `773e8b7` | FAIL : 2 fermés, 3 ouverts, 2 nouveaux | 466 617 (408 773) / 4 033 |
| `4426adf` | FAIL : 4 fermés, 1 ouvert | 193 931 (159 217) / 1 923 |
| `4426adf`, point contesté | **PASS** | 86 069 (62 730) / 515 |

| Constat | Suite | Test |
|---|---|---|
| La reprise d'une intégration coupée pouvait écraser une édition faite pendant la reprise | Un index privé décrit le dossier, et Git refuse de remplacer un fichier changé depuis | `test_an_edit_made_during_the_recovery_is_kept` |
| Une correction ou une escalade coupée comptait comme tentée, et l'escalade bloquait la tâche | Seule une tentative terminée compte | `test_an_interrupted_attempt_is_made_again`, `test_only_a_finished_attempt_counts` |
| Un compte Codex sans nom pouvait autoriser un appel | Refusé : rien ne relie la réponse au compte qui travaillera | `test_an_account_that_codex_does_not_name_allows_nothing` |
| Une entrée externe changée pendant les tests recevait une preuve réutilisable | La preuve n'est plus réutilisable. Lecture faite avant les premiers contrôles | `OutsideProof`, deux tests |
| Un contrôle facultatif pouvait changer de résultat entre l'audit et la livraison | La livraison s'arrête avant le commit. Les contrôles initiaux ne sont pas comparés | `OutsideProof`, deux tests |
| Lien vers un dossier pris pour un fichier absent | Corrigé | `test_an_interrupted_deletion_of_a_link_to_a_folder_is_completed`, ignoré sans privilège |

Chaque test a été vu en échec avant sa correction, sauf celui du lien vers un dossier, que ce compte Windows ne peut pas créer. Treize protections retirées une à une : treize détectées.

Deux points contestés, acceptés par Codex. Un fichier supprimé pendant la reprise est recréé, comme avec Git : aucun contenu n'est perdu. Un format d'état propre à `773e8b7` n'est pas relu : ce commit n'a pas été publié avant sa correction.

### Campagne native

Lancée le 29/12/2026 avec de vraies IA. À chaque série, l'utilisateur a confirmé la facturation : usage supplémentaire de Claude désactivé, aucun crédit Codex utilisable. Même machine, mêmes tâches, mêmes tests cachés, un passage par mode. Au plus 4 appels par lot, sauf #15, qui en avait 6 et en a utilisé 4 au plus. L'ordre n'a pas été alterné et l'état du cache n'a pas été noté. Code de #17 : celui de `4426adf`. #15 : `11f1a59`, lancé juste après.

**Défaut volontaire :** le relecteur Codex, à l'effort léger, l'a refusé. Claude l'a corrigé, un second audit complet a donné PASS et la version corrigée a été livrée, en 83 s et 4 appels.

| Lot | Mode | Développeur | Appels | Durée | Entrée neuve | Cache | Sortie | Total de tokens | Résultat |
|---|---|---|---|---|---|---|---|---|---|
| 1, un fichier | Claude seul | Claude | 1 | 18,4 s | 4 267 | 103 195 | 2 144 | 109 606 | Fini, non relu |
| | Codex seul | Codex | 1 | 72,2 s | 15 993 | 103 872 | 2 222 | 122 087 | Fini, non relu |
| | Deux IA sans Orchestrator | Claude | 4 | 76,9 s | 19 795 | 249 175 | 4 555 | 273 525 | **Bloqué** : pas de PASS en 4 appels |
| | #15 | Claude | 4 | 92,2 s | 21 703 | 198 207 | 5 437 | 225 347 | Livré, après une correction |
| | #17 | Codex | 2 | 45,2 s | 6 855 | 78 824 | 2 273 | 87 952 | Livré |
| 2, un fichier | Claude seul | Claude | 1 | 14,7 s | 3 443 | 84 552 | 1 785 | 89 780 | Fini, non relu |
| | Codex seul | Codex | 1 | 65,0 s | 4 745 | 123 232 | 1 839 | 129 816 | Fini, non relu |
| | Deux IA sans Orchestrator | Claude | 2 | 32,1 s | 15 343 | 89 059 | 2 079 | 106 481 | Fini et relu |
| | #15 | Codex | 2 | 47,3 s | 17 751 | 94 132 | 2 316 | 114 199 | Livré |
| | #17 | Codex | 2 | 36,4 s | 16 663 | 68 086 | 1 962 | 86 711 | Livré |
| 3, deux fichiers | Claude seul | Claude | 1 | 16,7 s | 5 378 | 81 346 | 1 751 | 88 475 | Fini, non relu |
| | Codex seul | Codex | 1 | 72,6 s | 5 148 | 124 275 | 1 770 | 131 193 | Fini, non relu |
| | Deux IA sans Orchestrator | Claude | 2 | 35,6 s | 16 770 | 146 939 | 2 525 | 166 234 | Fini et relu |
| | #15 | Codex | 2 | 53,0 s | 17 245 | 62 546 | 2 197 | 81 988 | Livré |
| | #17 | Claude | 2 | 33,1 s | 15 690 | 91 531 | 1 807 | 109 028 | Livré |

Les quinze résultats passent les tests cachés, sans fichier hors périmètre, y compris celui du lot bloqué. « Livré » veut dire relu par l'autre IA, testé et enregistré dans Git par le moteur. L'entrée neuve de Claude comprend l'écriture du cache. Quota : 1 point au plus par appel et par fenêtre, trop peu pour comparer.

**Comparaisons à rôles égaux**, les seules valables pour la durée et les tokens :

| Comparaison | Durée | Tokens |
|---|---|---|
| Lot 3, #17 face à deux IA sans Orchestrator | 33,1 s contre 35,6 s | 109 028 contre 166 234 |
| Lot 2, #17 face à #15 | 36,4 s contre 47,3 s | 86 711 contre 114 199 |

Ce que cela montre :

- #17 livre les 3 lots, relus par l'autre IA, sans correction ni relance. La paire directe en finit 2 sur 3.
- La route fonctionne avec de vraies IA dans les deux sens : Claude relu par Codex, et Codex relu par Claude.
- Une erreur volontaire est arrêtée, puis corrigée.
- À rôles égaux, #17 a été plus rapide et a utilisé moins de tokens dans ces deux passages.

Ce que cela ne montre pas :

- **Une économie.** Un passage par mode ne sépare pas l'effet du moteur du hasard. Les écarts des lignes à rôles différents viennent aussi du choix du développeur.
- Un avantage constant : au lot 2, #17 prend 4,3 s de plus que la paire directe, avec un autre développeur. Au lot 3, il utilise plus de tokens que #15, là aussi avec un autre développeur.
- Un gain face à une IA seule : Claude seul est deux fois plus rapide, mais rien n'est relu.

| Non exécuté avec de vraies IA | Raison |
|---|---|
| Relecture en parallèle (B) | Bénéfice réel non démontré : désactivée par défaut |
| Arrêt puis reprise | Prouvés par 395 arrêts forcés avec des IA simulées |
| Moteurs externes de #16 | Aucun n'a prouvé qu'il respecte l'abonnement seul : pas d'accès aux comptes réels. Comparaison par fonction dans le cahier #16 |

### Verdict indépendant

| Commit | Clôture de L11 | Certification V1 | Tokens en entrée (dont cache) / sortie |
|---|---|---|---|
| `5d06069` | PASS, par non-certification explicite | NON : lots 1 et 2, référence #15 et preuve d'un avantage manquaient | 83 117 (47 708) / 1 280 |
| `f4bf757` | PASS, par non-certification explicite | NON : ordre non alterné, cache non identifié, avantage non établi | 107 801 (76 326) / 1 588 |
| `9c937a3`, après la campagne finale | FAIL : ventilation fausse, régression du lot 3 omise | NON | 121 688 (104 057) / 1 891 |
| `5fab913`, corrections | **PASS** ; phrase sur le cache retirée ensuite | **NON** : critère de durée échoué | 87 358 (61 931) / 1 017 |

Codex a fermé la porte des vérifications locales et de la CI sur `f4bf757`. **La V1 n'est pas certifiée.**

### Campagne finale

Exécutée le 29/12/2026 avec de vraies IA, dans un dossier neuf : les cinq modes sur les trois lots, ordre différent à chaque lot, 6 appels au plus pour chaque mode relu, un passage. Chaque appel a lu du cache (colonne Cache). Ces chiffres ne disent pas si l'état de départ était le même.

Critères fixés avant le lancement :

1. #17 livre au moins autant de lots relus que la paire directe, tests cachés réussis et aucun fichier hors périmètre.
2. Sur les lots livrés à rôles égaux, sa durée totale dépasse celle de la paire de 15 % au plus.
3. Il fait mieux sur au moins une dimension : lots livrés, durée ou tokens. Toute régression est écrite, même sur un seul lot.

Si un critère échoue ou si aucun lot n'a des rôles égaux, la V1 reste non certifiée.

| Départ | Lot | Mode | Développeur | Appels | Durée | Entrée neuve | Cache | Sortie | Total de tokens |
|---|---|---|---|---|---|---|---|---|---|
| 02:00:42 | 1 | #17 | Claude | 4 | 84,9 s | 20 483 | 187 119 | 4 836 | 212 438 |
| 02:03:35 | 1 | #15 | Claude | 6 | 116,9 s | 25 286 | 251 299 | 7 077 | 283 662 |
| 02:05:32 | 1 | Deux IA sans Orchestrator | Claude | 4 | 63,9 s | 17 219 | 140 495 | 3 335 | 161 049 |
| 02:06:36 | 1 | Claude seul | Claude | 1 | 17,3 s | 4 296 | 103 208 | 2 018 | 109 522 |
| 02:06:54 | 1 | Codex seul | Codex | 1 | 78,2 s | 6 102 | 131 205 | 2 675 | 139 982 |
| 02:08:12 | 2 | Deux IA sans Orchestrator | Claude | 2 | 38,0 s | 5 936 | 172 746 | 2 914 | 181 596 |
| 02:35:03 | 2 | Claude seul | Claude | 1 | 18,1 s | 2 524 | 122 554 | 2 063 | 127 141 |
| 02:35:21 | 2 | Codex seul | Codex | 1 | 68,3 s | 16 565 | 114 475 | 1 773 | 132 813 |
| 02:36:30 | 2 | #17 | Codex | 2 | 32,0 s | 16 163 | 56 360 | 1 717 | 74 240 |
| 02:37:02 | 2 | #15 | Claude | 2 | 37,8 s | 5 794 | 120 664 | 2 345 | 128 803 |
| 02:37:40 | 3 | Codex seul | Codex | 1 | 66,2 s | 15 873 | 127 904 | 1 882 | 145 659 |
| 02:38:47 | 3 | #15 | Codex | 2 | 40,3 s | 7 184 | 85 708 | 1 797 | 94 689 |
| 02:39:27 | 3 | #17 | Codex | 2 | 36,0 s | 5 510 | 47 921 | 1 769 | 55 200 |
| 02:40:04 | 3 | Deux IA sans Orchestrator | Claude | 2 | 31,4 s | 16 313 | 107 967 | 2 298 | 126 578 |
| 02:40:35 | 3 | Claude seul | Claude | 1 | 19,1 s | 4 709 | 121 906 | 2 494 | 129 109 |

Les quinze résultats sont finis, passent les tests cachés et ne touchent aucun fichier hors périmètre. La campagne a été coupée à 02:08 par la fermeture du terminal, pendant l'essai de Claude seul sur le lot 2, puis reprise à 02:35 ; les six résultats obtenus ont été gardés et l'essai coupé a été refait. L'utilisateur a confirmé la facturation pour cette campagne.

| Critère | Résultat |
|---|---|
| 1. Lots relus | **Réussi** : 3 pour #17, 3 pour la paire directe |
| 2. Durée à rôles égaux | **Échoué** : lot 1 seulement, 84,9 s contre 63,9 s, soit 33 % de plus pour 15 % permis |
| 3. Une dimension meilleure | À la lettre, réussi : 341 878 tokens contre 469 223 sur les trois lots. Avantage non établi pour autant : le développeur diffère aux lots 2 et 3, et à rôles égaux #17 en utilise 32 % de plus |

Régressions de #17 face à la paire directe : lot 1, 21,0 s et 51 389 tokens de plus, à rôles égaux ; lot 3, 36,0 s contre 31,4 s, avec un autre développeur. Au lot 2, #17 est plus rapide, 32,0 s contre 38,0 s, avec un autre développeur.

**Le critère 2 échoue, donc la V1 reste non certifiée.** Au lot 1, 16,7 s de l'écart viennent de la durée des appels et 4,3 s du reste. Avec le lot 3 de la première campagne, l'autre comparaison à rôles égaux, l'écart total serait encore de 19 %.

Face à #15, à rôles égaux, #17 est plus rapide et utilise moins de tokens : lot 1, 84,9 s contre 116,9 s ; lot 3, 36,0 s contre 40,3 s. Le lot 2 de la première campagne va dans le même sens. Ce sont trois passages isolés, pas une économie démontrée.

## Notes par axe

Notes de l'auteur du code sur `4426adf`, pas de l'auditeur. Critère de 10 : aucun défaut connu ni preuve manquante sur l'axe.

| Axe | Note | Raison |
|---|---|---|
| Architecture | 9 | Aucun cycle, un propriétaire par décision et par état. `controller.py` reste le plus gros module |
| Simplicité | 8 | Aucun code mort ni doublon confirmé, mais 342 lignes de `src` de plus que #16 |
| Maintenabilité | 8 | Une responsabilité par fonction, code en une langue. Certaines règles restent denses |
| Fiabilité | 8 | 395 arrêts forcés tous repris, en simulation. Livraison et correction prouvées avec de vraies IA, pas la reprise |
| Sécurité et isolation | 8 | Marques, imports, liens et secrets contrôlés. Un worktree n'est pas un bac à sable, limites documentées |
| Performances | 6 | Plus rapide que #15, 5 à 15 % plus lent que #16. Avec de vraies IA, 33 % plus lent que la paire directe au seul lot comparable de la campagne finale |
| Sobriété IA | 6 | Contexte réduit et aucune réponse payée rachetée. Tokens réels mesurés sur trois lots, deux passages : économie non démontrée |
| Couverture des invariants | 9 | Chaque protection testée échoue si on la retire. 9 tests ignorés sur ce PC |
| Documentation | 8 | Exacte et sans lien mort. Longue pour un nouvel utilisateur |
| Facilité de développement | 8 | Tests ciblés en une commande. Suite complète : près de quatre minutes |

## Suivi

| Porte | État | Preuve / reste |
|---|---|---|
| P0 arbre, preuve et import exact | DONE | Trois défauts corrigés, testés et fermés par Codex ; le choix du Python interrogé a reçu un PASS dans le lot L01 |
| P0 autres invariants #16 | DONE | Décisions ci-dessus, tests de #16 conservés |
| P1 inventaire et audit intégral | DONE | Tableaux ci-dessus. Le diagnostic initial est celui de la section P0 et de la colonne Constat |
| P1 simplification | DONE | Lots L03 et L04 : Codex PASS |
| P2 métriques | DONE | Windows, SQLite et latence par étape mesurés. Tokens réels mesurés sur trois lots |
| P3 tests locaux | DONE | Sur `4426adf` : 563 tests, 9 ignorés, 0 échec ; compilation, lanceur et `diff --check` réussis |
| P3 audit indépendant | DONE | L01 à L10 : PASS par lot. Candidat complet : PASS sur `4426adf` |
| P3 CI Windows | DONE sur `5c90409` | 563 tests, 6 ignorés, 0 échec. Le test du lien vers un dossier y a tourné. Les commits suivants ne changent que des documents ; leur CI est dans la description de la PR |
| P3 natif, économie et comparatif externe de #16 | PARTIAL | Deux campagnes sur trois lots, défaut volontaire et référence #15 exécutés avec de vraies IA. Critère de durée échoué, économie non démontrée, B et moteurs externes NOT_RUN avec leur raison |

Le rapport final contient l'inventaire intégral, suppressions et corrections justifiées, comparaison avant/après, notes par axe argumentées, tests et CI sur SHA exact, verdict indépendant et liste des travaux restant ouverts. Statuts DONE/PARTIAL/FAIL/NOT_DONE/NOT_RUN/BLOCKED/DEFERRED : mêmes règles de vérité que #16. Mettre à jour ici au fil des travaux. Dev autonome, gros lots selon dépendances, pas de GO intermédiaire, ni micro-commits. Utiliser les rapports existants plutôt que créer une seconde source d'état. Conserver les preuves d'audit au SHA vérifié, jamais les logs bruts, sessions, identifiants ou données privées.
