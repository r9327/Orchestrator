# 17 — V1 : fondations fiables, simplification et qualité professionnelle

## Résultat attendu

Une base Orchestrator sûre, lisible, économique et facile à développer, sans régression de la collaboration Claude + Codex. #16 a consolidé le moteur hybride (fusion `920b385`, CI Ubuntu et Windows verte sur `729aa6b`) ; cette fusion ne signifie pas certification. #17 reprend toutes les exigences V1 non prouvées, sans les repousser aux versions ultérieures. Pas de nouvelle fonctionnalité ni d'intégration d'outil au moteur. La [roadmap des versions](../README.md#roadmap-des-versions) fixe V1.1 (outils), V1.2 (skills) et V1.3 (ECC et autres projets) après la livraison V1. La V1 reste non certifiée tant que les portes obligatoires ne sont pas prouvées.

Référence technique : [#16, candidat 729aa6b](https://github.com/r9327/Orchestrator/tree/729aa6ba46a4139da453c9d1f169f502204af79f), [contrat et résultats #16](16-v1-performance-simplicity.md). Ne pas recommencer les travaux démontrés ; ouvrir les preuves pertinentes seulement. Développer à partir du candidat #16 intégré, sans réintroduire l'ancienne branche archivée.

## Démarrage obligatoire : audit maximal avant les corrections

Lire `AGENTS.md` et le présent cahier ; consulter les autres documents uniquement pour les preuves ou sujets concernés. Exécuter un inventaire de tous les fichiers suivis et une première analyse exhaustive selon la grille P1 (Graphify local, code, tests, configuration et preuves). Pour chaque fichier, identifier sa responsabilité, ses consommateurs, son état initial et les problèmes confirmés ou à vérifier. Grouper seulement les fichiers homogènes explicitement listés. Enregistrer un diagnostic initial factuel et les mesures de référence, puis corriger P0 avant toute refonte structurelle et poursuivre P1, P2, P3. Ne pas relire le dépôt en boucle : reprendre les points et preuves utiles. Ne pas confondre l'inventaire d'un fichier avec sa validation ; aucune priorité ne peut masquer un fichier non vérifié.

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

Comparer sur la même machine et les mêmes scénarios que #16, baseline #15 et candidat #16 : temps mural et CPU cumulé séparés, pic RAM process-tree, temps d'ouverture, opérations Git/SQLite, appels, taille de contexte, tokens d'entrée/cache/sortie, réessais, latence par étape, qualité et échecs. Au moins trois passages alternés par scénario local utile, médiane et dispersion. Tester Windows et Ubuntu. Ne pas attribuer une réduction de tokens du fournisseur à un simple cache ou à la longueur du prompt ; ne pas convertir tokens en quota.

Baseline observée #15 : 4 946 lignes Python src ; #16 : 5 784 lignes, 17 modules ; graphe #16 1 646 nœuds, 3 593 relations (inclut les sources de tests, scripts, symboles et textes techniques extraits par l'analyse statique), aucun cycle d'import détecté. 488 tests locaux rapportés par Claude, 6 ignorés ; CI Ubuntu et Windows de #16 verte sur `729aa6b`, à ne pas réutiliser comme preuve de #17. Sur #16 un lot simulé : 2,44 s -> 1,82 s et 46 -> 31 opérations Git face à #15. Ne pas extrapoler aux appels natifs. Comparer lignes de production et scripts séparément, nombre de fonctions et chemins complexes, dépendances, duplication démontrée et coût des preuves. Les lignes seules ne sont pas un objectif : toute augmentation doit être justifiée par une garantie supplémentaire réellement prouvée. Réduire les coûts et le volume de logique sans perdre les invariants. Pas de seuil arbitraire ou de score artificiel.

Pour le développement du dépôt : Claude développe par lots cohérents, après l'audit initial ; lecture ciblée des règles et sources concernées ; Codex audite indépendamment en lecture seule le diff exact et les preuves, contre-audit limité aux corrections, pas de relecture intégrale répétée ni de transmission du graphe complet. Utiliser les CLI natives avec les abonnements existants, sans passer par le runtime Orchestrator ni modifier les réglages personnels. Les appels de revue de code ne constituent pas une campagne native de certification. Mesurer le coût réel de ces audits quand disponible. Les nouvelles extensions du runtime restent hors périmètre de #17 ; elles sont réparties entre V1.1, V1.2 et V1.3 dans la roadmap des versions.

## P3 — Validation professionnelle et certification

- Tests ciblés pendant le développement. Rejouer les défauts de P0, contrats du moteur, tests négatifs, concurrence, compatibilité Windows/Linux, interruption/reprise et non-régression. Tests sur dépôts temporaires, sans toucher les travaux de l'utilisateur, sans modèle.
- Une fois le candidat cohérent : unittest complet, compileall src/scripts, lanceur PowerShell, diff --check, une CI finale Ubuntu/Windows sur le même SHA. Audit indépendant Codex du candidat avec preuves et vérification des axes de qualité ; refaire uniquement les vérifications invalidées par un changement.
- Reprendre P-1/P0/P1/P2/P3/P4 de #16 : comparatif externe encore partiel, sessions natives et modes A/B, coût réel et indépendance non certifiés. Comparatif externe complet si admissible sans pile lourde, sinon expliquer NOT_RUN/BLOCKED ; B reste inactif si non prouvé. Campagne native uniquement après autorisation explicite, plafonds et facturation vérifiés (aucune API payante, aucun appel hors abonnement). Si elle manque, économie/autonomie native NOT_RUN et V1 non certifiée.
- Aucune fusion automatique ; livrer un verdict argumenté et les preuves, pas une déclaration de perfection. 10/10 est l'objectif de qualité sur chaque axe, évalué selon des critères explicites et réfutables : aucun défaut bloquant/important connu, aucune non-conformité non traitée, aucun code mort/doublon confirmé, pas de cycle, performances et sobriété justifiées, couverture des invariants et documentation exacte. Une note n'est pas une preuve. Justifier séparément les axes architecture, simplicité, maintenabilité, fiabilité, sécurité/isolation, performances, sobriété IA, couverture des invariants, documentation et facilité de développement, avec mesures ou critères et preuves. Toute limite, décision ou test manquant reste visible. Ne pas déclarer un fichier, une priorité ou la V1 DONE si partiel, mal implémenté ou non testé.

## Suivi initial (aucun développement déclaré fait)

| Porte | État | Preuve / reste |
|---|---|---|
| P0 arbre/proof et import exact | FAIL | 3 reproductions indépendantes ci-dessus, correction et tests attendus |
| P0 autres invariants #16 | PARTIAL | Reprendre les limites et vérifications non prouvées |
| P1 inventaire et audit intégral | NOT_DONE | Inventaire par fichier + preuve + nettoyage |
| P1 simplification | PARTIAL | Architecture modulaire #16, encore +838 lignes src vs #15 |
| P2 métriques | PARTIAL | Simulations #16, pas de gain réel confirmé |
| P3 tests nouvel état / audit indépendant final / CI | NOT_RUN | Preuves sur le candidat #17 à produire |
| P3 natif/économie et comparatif #16 | PARTIAL / NOT_RUN | Maintenir les portes du contrat #16, pas de certification |

Le rapport final contient l'inventaire intégral, suppressions et corrections justifiées, comparaison avant/après, notes par axe argumentées, tests et CI sur SHA exact, verdict indépendant et liste des travaux restant ouverts. Statuts DONE/PARTIAL/FAIL/NOT_DONE/NOT_RUN/BLOCKED/DEFERRED : mêmes règles de vérité que #16. Mettre à jour ici au fil des travaux. Dev autonome, gros lots selon dépendances, pas de GO intermédiaire, ni micro-commits. Utiliser les rapports existants plutôt que créer une seconde source d'état. Conserver les preuves d'audit au SHA vérifié, jamais les logs bruts, sessions, identifiants ou données privées.
