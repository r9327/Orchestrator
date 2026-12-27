# 14 — Moteur autonome : simplification structurelle, routage et contexte (Result First)

## Résultat attendu

Après configuration initiale d'un dépôt, fournir uniquement un prompt. Orchestrator pilote le travail jusqu'à une livraison contrôlée ou un blocage expliqué. Le résultat doit être plus simple à maintenir, plus économe et au moins aussi fiable que le candidat #13, sans ajouter de fonctionnalités périphériques ni de deuxième moteur. Aucun lien obligatoire à Atlas, Doctor ou Graphify ; aucun abonnement supplémentaire, aucune API payante. Codex et Claude Code restent les fournisseurs du contrôleur ; conserver les interfaces historiques utiles du pont MCP.

Base de comparaison : #13, SHA 7028c6ec79a3966d9afd2137341798cd5039200b. Dépendances : #12 puis #13. La certification native de #9/#12 demeure ouverte, ne pas la déclarer acquise. Ce cahier des charges ne justifie ni fusion automatique ni modification de main ou d'un dépôt réel.

## P0 — Audit initial et responsabilités

- Lire les règles et la roadmap pertinentes intégralement, puis examiner le code, les tests et les rapports #10–#13. Vérifier l'état exact des dépendances, sans répéter les audits déjà prouvés.
- Cartographier points d'entrée, responsabilités, états, imports, appels et I/O : agent_orchestrator.py (environ 1 754 lignes, 77 fonctions au départ), controller.py, routing.py, validation.py, capabilities.py, CLI PowerShell/Python, pont MCP, journal SQLite, tests et ECC.
- Identifier duplications sémantiques, branches mortes, compatibilité réellement consommée, conversions/parsing répétés, validations identiques et wrappers sans valeur. Pour chaque changement : preuve, impact, décision conserver/mutualiser/supprimer et test de parité. Ne pas supprimer un fournisseur ou une API historique simplement parce que le contrôleur ne l'utilise pas ; vérifier consommateurs et documentation.
- Mesurer avant modification : lignes opérationnelles, fonctions/complexité décisionnelle, dépendances et cycles, appels Git et agents, lectures/écritures, CPU/RSS arbre, latence, qualité et volume de contexte. Les métriques guident le travail, ne justifient pas un découpage cosmétique ou une baisse de qualité.

## P1 — Simplifier le cœur et mutualiser vraiment

- Décomposer le gros fichier seulement selon des responsabilités stables, par exemple transport/protocole MCP, fournisseurs et exécution CLI, journal/état, garanties Git/worktree et validation. Réutiliser les modules existants ; ne pas créer un module par fonction ni une façade qui ne fait que transférer les appels. Un seul sens de dépendance ; éviter imports circulaires et état global caché.
- Un seul propriétaire de chaque responsabilité partagée par le contrôleur et le pont : politique/permissions, budget, sessions, exécution locale et parsing (préserver #13), inventaire, preuve de l'arbre, verrou Git, validation, journal et reprise. Les points d'entrée ne doivent pas recréer leur propre moteur.
- Réduire les lectures, commandes et conversions déterministes réellement redondantes. Réutiliser uniquement des informations encore valides ; l'intégrité, le SHA, les règles, les changements externes et la fraîcheur priment sur le gain. Aucun nouveau cache ou état persistant sans preuve d'un besoin impossible à satisfaire avec l'état existant.
- Simplifier les contrats internes et les erreurs ; supprimer code mort, compatibilité non consommée prouvée, paramètres inutiles et duplications. Préserver les migrations et reprises des états existants, les formats externes et la sécurité. Documenter toute rupture explicitement, ne pas la livrer sans autorisation.
- Préserver Python standard, l'installation locale, les commandes existantes et la possibilité d'utiliser le pont MCP indépendamment. Pas de framework, serveur, nouvelle base, moteur de règles, graphe ou système d'agents parallèle.

## P2 — Routage intelligent et appels IA sobres

- Déterminer le chemin minimal à partir des exigences, du risque et des preuves disponibles (pas d'IA supplémentaire rien que pour classer la tâche). Sur une tâche bornée, claire et vérifiable, intégrer le plan bref à la demande du développeur au lieu d'imposer un appel distinct, si le contrat et les critères de validation sont déjà figés avant modification. Sinon conserver une planification distincte.
- Cible expérimentale : deux appels en cas simple (développement + audit indépendant), contre trois aujourd'hui ; aucune obligation artificielle si la qualité ou les garanties régressent. Pour une tâche complexe, planification ciblée, développeur unique, audit indépendant. Conserver l'audit final obligatoire sur les sept axes même avec CI verte ; conserver le refus si la politique exige une indépendance indisponible.
- Corrections précises dans la session confirmée si contexte valide ; transmettre uniquement défauts/action attendue et preuves pertinentes. Réévaluer rôles et contexte lorsque nécessaire ; éviter de replanifier ou relancer automatiquement sur un blocage externe, une permission ou un quota non réinitialisé.
- Exploiter les capacités natives disponibles et vérifiées, y compris les ressources ECC réellement pertinentes, sans copier leurs moteurs, les exécuter implicitement ou déclencher des appels non comptabilisés. Un seul budget et une seule chaîne de décision ; aucune délégation récursive, aucun changement de modèle/effort autorisé ou facturation automatique.
- Utiliser des règles déterministes simples ; si une optimisation de routage n'est pas sûre, revenir au chemin complet. Aucun seuil arbitraire utilisé comme preuve de qualité, aucune promesse de parallélisme d'écriture sur un worktree.

## P3 — Contexte : objectif 70–80 % de réduction de lecture, à mesurer

- Fixer les règles obligatoires du dépôt et les fichiers candidats au prévol ; charger intégralement les règles pertinentes une fois par version/contexte, jamais les ignorer pour gagner des tokens. Ne pas charger un historique arbitraire ni des dossiers entiers sans besoin.
- Mutualiser une description compacte et structurée de la tâche : objectif, critères, périmètre, SHA de référence, règles applicables, plan utile, état et résultats de validation. Exploiter la session native réellement observée et le journal existant ; ne pas retransmettre les éléments inchangés déjà acquis dans une session valide. Un nouvel agent ou une session perdue doit recevoir le contexte nécessaire. Séparer lecture locale, caractères transmis, tokens d'entrée non cachés/cachés et sortie, compteur manquant et zéro.
- Détecter changements de règles, fichiers, branche, environnement, profil, permissions, outils, fournisseur ou session ; invalider précisément la réutilisation lorsque concernée et refuser le contexte obsolète. La sélection des fichiers/règles et les contrôles ne doivent pas éliminer une dépendance pertinente.
- Préserver la qualité du travail et les preuves complètes accessibles, sans conserver de journaux bruts, transcriptions, secrets ni base vectorielle ajoutée. Utiliser Graphify uniquement si le profil l'exige et si sa fraîcheur le nécessite ; aucune dépendance nouvelle.
- Mesurer par phase orchestration/planification/développement/correction/audit, par fournisseur et modèle, les appels, reprises, lectures, caractères et tokens rapportés. Distinguer coûts du moteur et coûts des CLI. Ne pas additionner deux fois les tokens cachés, ne pas déduire un quota d'une mesure de tokens. Le résultat de 70–80 % est une cible explicite sur la lecture de contexte évitable, jamais une affirmation sans preuve réelle.

## P4 — Configuration, documentation et exploitation

- Un profil de confiance et une commande prompt unique après installation. Garder les contrôles, chemins autorisés, commandes et paramètres indispensables explicites ; ne pas inférer automatiquement des permissions ou commandes risquées. Éliminer les doublons de configuration seulement si la compatibilité est démontrée.
- Documenter démarrage, reprise, mode secours, statuts et limites ; séparer clairement le mode contrôleur autonome du pont MCP historique et les notes historiques des instructions actives. Un seul état de suivi de la roadmap, avec résultats et gates de certification. Vérifier les exemples.
- Rapports concis mais exploitables : résultat, blocage et cause, preuve, appels/tokens disponibles, gains mesurés. Pas de nouvelles interfaces, GUI ou tableaux de bord.

## P5 — Validation et livraison

- Benchmarks reproductibles avant/après sur le même hôte, la même version des outils, les mêmes dépôts jetables, règles, tâches, états de cache, critères et résultats attendus. Couvrir : tâche simple, complexe/multi-fichiers, correction, reprise/interruption, quota ou fournisseur indisponible, session expirée, règle/HEAD modifié, technologie inconnue, outils facultatifs absents. Utiliser au moins deux stacks dont une non-Python.
- Comparer #13 et #14, et si possible le workflow direct avec les mêmes CLI pour évaluer la valeur ajoutée. Plusieurs répétitions, médiane et dispersion ; séparer mesures synthétiques, CLI simulées, Git/test réels et essais fournisseurs réels. Publier mesures CPU/RAM du processus et descendants, temps, nombres d'appels, lectures de règles, commandes Git, volume de code et contexte, tokens disponibles et qualité du résultat. Expliquer chaque régression et éviter les micro-optimisations sans bénéfice. Ne pas sacrifier l'audit, les tests ni les protections pour gagner des chiffres.
- Tests ciblés pendant le développement ; tests de parité des points d'entrée, budget partagé, reprise, migration de preuves, Git verrou/permissions/base, audit des sept axes, contrôles d'invalidation, contextes multi-langages et erreurs CLI structurées. Conserver au minimum la couverture comportementale #13, sans imposer un nombre de tests artificiel. Vérifier absence de doublons et de code mort après le refactor.
- Essai natif Windows avec Codex/Claude connectés aux abonnements sans crédits d'appoint si environnement autorisé disponible. Tester prompt unique, qualité, livrable, retour de session, secours autorisé et compteurs réels. Ne pas épuiser artificiellement un quota. Si indisponible, publier NOT_RUN et la procédure manquante ; seule la validation locale peut être déclarée acquise.
- Audit indépendant final sur objectif, conformité, régressions, code mort, doublons, complexité et performances, lié à l'arbre et aux preuves, avec correction des constats bloquants avant livraison. Compilation, suite locale complète et une campagne CI finale Ubuntu/Windows sur le SHA livré ; CI verte seule insuffisante. Pas de CI intermédiaire globale ni micro-commits.
- Actualiser ce document avec verdict par critère, comparatif et limites. Ne pas fusionner automatiquement, ne pas toucher main ou les dépôts cibles. Demander intervention externe seulement pour une impossibilité réelle de certification.

## Critères d'acceptation

- [ ] Responsabilités recensées et mutualisées ; réduction nette de complexité réelle démontrée, pas de simple déplacement du gros fichier.
- [ ] Un seul mécanisme pour chaque garantie commune au pont et au contrôleur ; aucun comportement utile perdu.
- [ ] Route courte testée ou écartée sur preuve ; audit final intact ; route complexe et reprise fiables.
- [ ] Contexte réutilisé sans perte de règles ni information obsolète ; gains de lectures et appels mesurés, tokens natifs prouvés ou explicitement NOT_RUN.
- [ ] Comparatif reproductible avec #13, qualité et sécurité au moins équivalentes ; toute régression justifiée.
- [ ] Contrats, installation, profil, prompt unique et documentation cohérents ; pas de dépendance ou infrastructure superflue.
- [ ] Suite complète locale, CI finale exacte et audit final sans blocage. Certification native distinguée du périmètre local.


## État du candidat développé

Voir [audit, responsabilités et mesures](../core14-audit.md).
Le périmètre local est développé. La note technique de 9/10 et la certification
native restent non établies. Aucun nouveau module d’exécution, cache persistant,
fournisseur ou moteur n’a été ajouté.

| Critère | Verdict étayé |
|---|---|
| Responsabilités et réduction de complexité | PARTIAL. Carte des propriétaires, douze lignes et huit décisions retirées du cœur. Le total opérationnel augmente légèrement pour le contrat de critères et le routage. Couplage différé maintenu. |
| Garanties partagées MCP/contrôleur | PASS local. Exécution, budget, état SQLite, worktree et validation existants restent uniques. Les contrats distincts de revue MCP/autonome sont conservés. |
| Route courte et complexe | PASS simulé. Deux appels sur contrat borné, trois sur multi-fichiers, publication ou secours. Critères exacts dans les deux prompts. Indépendance imposée à la route courte même après quota du relecteur. |
| Contexte | PASS local. Ancêtres et chemins résolus dédupliqués par préparation, session confirmée réutilisée. Tokens et 70–80 % NOT_RUN. |
| Comparaison #13/#14 | PASS pour les lots simulés et les données locales. Régressions de médianes de temps/RSS publiées. Un appel et une transmission de règles économisés en route courte. |
| Contrats et exploitation | PASS local. Critères facultatifs et planning=full, mêmes commandes, profil et relais. Python, JS et extension inconnue exercés. |
| Suite, audit et CI | Suite locale et audit indépendant documentés dans la PR. Consulter les checks GitHub du SHA livré pour la campagne finale Windows/Ubuntu. Recette native NOT_RUN. |

Suite dans la PR #15, lot 3 : voir [résultat par objectif](../audit-reprise-pr15.md#lot-3--résultat-par-objectif).
La réduction nette de complexité n'est pas atteinte.

Les cases composites ci-dessus restent ouvertes lorsqu’elles demandent une
réduction architecturale globale ou une preuve fournisseur encore absente.
