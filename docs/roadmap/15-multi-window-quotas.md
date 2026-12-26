# 15 — Quotas multi-fenêtres et routage préventif

## Résultat attendu
Orchestrator connaît toutes les fenêtres de quota effectivement exposées par les abonnements locaux Codex et Claude, les suit séparément et choisit ses rôles sans attendre systématiquement un refus. Le prompt unique, la simplicité, le budget d'appels et l'audit indépendant de #14 restent intacts. Base #14 (8a67c02bae6d6d1589d18242859458a329f53b7f), dépendances #12–#14. Aucune API payante, aucun accès direct aux credentials, aucun crédit d'appoint ni modification d'abonnement.

## Sources natives à vérifier
- Codex : vérifier selon la version installée la méthode documentée account/rateLimits/read du processus local app-server et ses événements ; examiner rateLimits et rateLimitsByLimitId, fenêtres primary/secondary, identifiant, durée, usedPercent, resetsAt et type de limite. Utiliser uniquement la lecture du compte connecté et fermer proprement le processus ; pas de changement du transport d'exécution existant par principe. Référence : https://learn.chatgpt.com/docs/app-server et https://github.com/openai/codex/blob/main/codex-rs/app-server-protocol/schema/json/v2/GetAccountRateLimitsResponse.json.
- Claude Code : exploiter les événements JSON rate_limit_event / rate_limit_info déjà reçus, et rechercher un moyen natif documenté de consulter le quota sans génération si disponible pour la version et l'abonnement. Vérifier les champs status, rateLimitType, utilization, resetsAt, et variantes documentées de la représentation. Référence : https://code.claude.com/docs/en/agent-sdk/python. Pas d'ajout de SDK si le CLI fournit les données ; pas de scraping d'interface, d'endpoint privé, de lecture des jetons OAuth ni de requête de test IA pour remplir un compteur.
- Distinguer quota général, 5 heures, quotidien si fourni, 7 jours, limites par modèle et toute autre fenêtre déclarée (pas de durée déduite d'un texte ambigu). Ne pas inventer une limite quotidienne si absente. Ne pas traiter les crédits supplémentaires comme un quota utilisable.
- Données absentes : UNKNOWN. Dernière observation expirée : STALE. Un reset prévu ne garantit pas la disponibilité ; relecture native si possible. Ne pas confondre tokens de contexte, tokens consommés et pourcentage de quota d'abonnement.

## État partagé et collecte
- Remplacer la disponibilité à une ligne par fournisseur par un suivi des fenêtres distinctes (fournisseur, identité de compte non sensible si disponible, groupe de quota/modèle, identifiant de fenêtre, durée, statut, utilisation, reset, date/source de mesure). Réutiliser SQLite et les migrations existantes, sans stockage parallèle ni journal brut. Préserver la compatibilité des reprises ; migrer un blocage historique sans effacer une restriction encore active. Isoler les changements de compte ; ne jamais stocker de secret.
- Maintenir indépendamment disponibilité technique, auth, réseau, facturation et limites de quota. Un succès dans une fenêtre ou un signal plus récent d'une autre fenêtre ne peut pas effacer un blocage hebdomadaire. Traiter les mises à jour partielles, dates manquantes, incohérences, événements périmés et ordre inversé. Conserver les fenêtres inconnues ou non exposées avec prudence.
- Réutiliser le décodage unique et les événements de chaque appel (#13). Actualisation au prévol et aux frontières des lots si nécessaire, après un signal de quota et près d'un reset, avec cadence bornée, TTL justifié et anti-polling. Pas de service permanent, dépendance ni requête de génération supplémentaire. Ne pas annoncer une actualisation temps réel si les sources ne le permettent pas.

## Routage et reprise
- Distinguer allowed, allowed_warning, rejected ; une alerte ne doit pas être assimilée à un refus. Pondérer la disponibilité selon la fenêtre applicable la plus contraignante, l'heure de reset, la fraîcheur, le rôle et la charge attendue. Ne pas moyenner les fenêtres, ne pas compter deux fois une enveloppe partagée. Les quotas de modèles non sélectionnés ne bloquent pas les modèles autorisés qui n'en dépendent pas. Aucun changement de modèle/effort non autorisé.
- Prioriser un fournisseur ayant de la marge sans épuiser artificiellement l'autre. Préserver un relecteur indépendant quand obligatoire, notamment sur la route courte. Éviter les permutations et pertes de contexte inutiles. Si la marge est inconnue, politique conservatrice explicite, pas de fausse précision.
- Si une limite applicable est atteinte, basculement autorisé au prochain point sûr ; préserver session, preuves et worktree, ne pas interrompre un travail validable simplement sur une alerte. Si une IA a plusieurs blocages, elle ne redevient éligible qu'après vérification de toutes les fenêtres applicables ; si les deux sont indisponibles, état reprise et prochaine échéance pertinente (ou inconnue). Aucun appel en boucle, aucun contournement de limite.
- Exposer dans les commandes de statut existantes un résumé compact de chaque fenêtre : utilisé/restant si fourni ou calcul exact à partir d'une mesure native, reset, fraîcheur et état ; motif du routage et de l'attente. Pas de GUI ou moteur de décision IA supplémentaire.

## Validation
- Tests de fixtures conformes aux versions des CLI, multi-fenêtres simultanées, 5h expirée avec hebdomadaire encore épuisée, quota quotidien présent/absent, limites par modèle et partagées, warning vs rejet, événements mixtes/partiels/périmés, reset absent, changement de compte, perte de réseau, deux fournisseurs bloqués, reprise et migration, absence de facturation et de génération pour lecture. Tester aussi les rôles et audit indépendant de #14.
- Mesurer coût réel de collecte (appels techniques, CPU/RAM, latence, lectures). Pas de surcoût systématique injustifié ; comparer avec #14. Vérifier par essai natif Windows authentifié quand accessible, sans forcer l'épuisement du quota. Toute donnée ou capacité non prouvée doit rester NOT_RUN/UNKNOWN, pas PASS par simulation.
- Audit indépendant final sept axes, tests locaux complets, compilation, une CI finale Ubuntu/Windows sur le bon SHA ; rapport avant/après documentant versions, sources et limites. Pas de fusion automatique, aucune modification de main ou d'Atlas.


## Cas limites obligatoires et critères de non-régression (addendum)

### Exactitude des compteurs et identité
- Tenir compte de la consommation hors Orchestrator (terminal, IDE, autre dépôt, appareil ou produit partageant réellement la même enveloppe) via les observations natives du compte ; les compteurs locaux ne sont qu'un historique partiel. Une réinitialisation ne doit pas être extrapolée à partir du dernier appel ni des tokens cumulés. Signaler l'ancienneté de la donnée et le périmètre réellement observé.
- Garder les dates en UTC/epoch, afficher en heure locale avec date explicite, tester changement de fuseau, heure d'été, horloge décalée, unités secondes/millisecondes selon contrat documenté. Détecter chiffres hors plage, valeur nulle, 0 % réel, 100 %, arrondis et schéma inconnu ; ne jamais interpréter null comme zéro. Distinguer quota d'abonnement, limitation temporaire de débit/concurrence, surcharge du serveur et restriction du compte.
- Détecter versions et capacités des CLI ; accepter les champs inconnus sans casser les autres fenêtres. Tester anciennes versions, données partielles, signal natif contradictoire, lecture refusée/auth expirée et réponse trop lente. Priorité aux observations valides et récentes selon leur portée ; aucune mise à jour périmée ne débloque une limite active.

### Continuité et anticipation
- Réserver une marge raisonnable pour l'audit indépendant sans prétendre connaître le coût futur d'une tâche. Si l'historique natif pertinent permet une estimation, la distinguer explicitement des mesures et l'utiliser seulement pour départager les routes sûres. Aucun seuil magique ni changement de modèle/effort non autorisé. Si les deux fournisseurs disposent de marge comparable, privilégier la continuité de la session/du rôle plutôt qu'une rotation permanente. Mesurer le surcoût de chaque basculement.
- Contrôler le quota et la disponibilité avant chaque appel IA significatif en réutilisant l'état frais, notamment plan, développement, correction et audit ; ne jamais supprimer une validation ou un audit pour économiser un quota. Cas critique : quota atteint après édition, pendant tests, entre validation et audit ou pendant audit. Conserver l'état exact et réutiliser seulement les preuves valides ; ne jamais appliquer, valider ou soumettre une modification non certifiée par les contrôles requis. Aucun double appel, commit ou push lors de la reprise. Ne pas traiter la perte de quota comme un échec du code.
- En cas d'épuisement simultané, proposer une attente/réactivation automatique bornée dans le processus déjà lancé quand un reset fiable est connu et la politique l'autorise, sans retenir de verrou Git pendant l'attente. Après échéance, contrôler les fenêtres applicables, l'état Git et la validité des preuves avant de repartir. Si processus fermé, échéance inconnue, compte déconnecté ou attente maximale atteinte, enregistrer un point de reprise et indiquer précisément l'action nécessaire. Respecter l'interruption utilisateur. Aucun service en arrière-plan ni boucle infinie.
- Plusieurs instances ou dépôts peuvent utiliser le même compte : mutualiser l'observation et la limitation locale des rafraîchissements au niveau compte dans SQLite, transactions courtes et atomiques ; ne pas tenir de verrou pendant les I/O réseau ou attente de quota. Éviter les démarrages simultanés contradictoires à l'intérieur du périmètre déjà géré, sans construire de système de réservation distribué ni prétendre maîtriser les usages externes. Traiter les courses et modifications de compte sans réutiliser les données de l'ancien abonnement.
- Affichage compact : pour chaque fenêtre, statut, utilisation connue, heure de reset si connue et heure du dernier relevé ; cause du choix, phase sauvegardée et heure de prochaine vérification. Pas de pourcentage de quota inventé, ni collecte de secrets ou de journal de conversation. Les statistiques existantes détaillent les basculements, appels évités, temps d'attente et reprises sans ajouter de second système de télémétrie.

### Scénarios de recette exigés
| Scénario | Verdict attendu |
|---|---|
| 5 h réinitialisée, semaine toujours épuisée | Fournisseur bloqué pour la portée concernée |
| Quota hebdomadaire proche de la limite, 5 h disponible | Anticipation raisonnée sans bloquer abusivement ni perdre le relecteur |
| Utilisation externe après dernier relevé | Actualisation native si accessible ; abandon de la confiance dans la mesure périmée |
| Avertissement non bloquant puis refus pendant développement | Préservation du worktree, basculement au point sûr, validation complète |
| Relecteur indisponible après validation | Pas de livraison si audit indépendant requis ; reprise de l'audit quand disponible |
| Deux fournisseurs épuisés, échéances différentes | Attente jusqu'à la prochaine disponibilité réellement vérifiable, pas de relances IA en boucle |
| Reset manquant, ancien CLI ou lecture en échec | UNKNOWN/STALE explicite, secours permis seulement selon les garanties existantes |
| Interruption avant/après reset, reprise d'un autre processus | Pas de perte d'état, double livraison ou appel déjà comptabilisé normalisé à tort |
| Deux dépôts, compte partagé, mises à jour concurrentes | Pas d'écrasement de blocage plus récent, I/O de quota regroupées si possible |
| Changement de compte, fuseau/heure système, valeurs 0/100/null | État isolé, échéances cohérentes et aucune fausse disponibilité |
| Crédits d'appoint proposés ou facturation inconnue | Aucun achat ou appel payant implicite ; blocage selon politique |

## Périmètre strict
Tout ajout doit réutiliser les capacités existantes et résoudre un scénario prouvé. Pas de refonte du contrôleur, de nouvelle dépendance, de service, d'interface graphique, de moteur d'estimation IA, de scraping ou de système de facturation. Si un mécanisme n'est pas accessible via la version native et l'abonnement, consigner la limitation au lieu de créer un contournement fragile. Ne pas modifier le plan de #14 ni main. Certifier séparément la logique locale et sa compatibilité native en conditions réelles.


## Vérification transversale avant livraison — périmètre minimal

Revue documentaire et statique des PR #1–#15 sur le candidat #14 8a67c02b ; ce constat ne remplace pas un test natif. #1–#8 et #10–#11 fusionnées ; chaîne #9 → #12 → #13 → #14 → #15 encore en brouillon. Ne pas prendre main pour le candidat complet. Les critères non cochés dans les anciens plans ne prouvent pas à eux seuls une absence de code. Se référer aux preuves actuelles.

| Écart / preuve | Action proportionnée |
|---|---|
| #6 : routing.observe / choose ne mémorisent qu'un état/reset par fournisseur, avertissement assimilé à quota, pas de réactivation automatique | Périmètre principal #15. Réutiliser la disponibilité et le journal existants. |
| #5/#6/#8 : réserve globale par tâche de 4 appels par défaut (reserve_agent_calls), alors qu'un parcours complet + correction + audit ou deux lots en demandent davantage | Vérifier le budget avant de consommer une étape irréversible ; distinguer explicitement plafond interne configurable et quota fournisseur. Documenter/configurer un budget de tâche réaliste dans le mécanisme existant, préserver les réservations et le plafond approuvé ; jamais créer un ID ou relever le plafond automatiquement. Tester une correction multi-lots et un relecteur perdu/revenu. |
| #7/#8/#9 : cli.main et controller.run exigent les chemins exacts, critères éventuels et lots approuvés en amont ; un profil installé pour un fichier n'est pas un profil générique capable de déduire tous les chemins d'un nouveau prompt | Tester la promesse de prompt unique sur des tâches différentes du même dépôt. Expliciter périmètre de confiance et possibilité de planifier à l'intérieur de ce périmètre sans réapprobation systématique. Ne pas autoriser des chemins hors politique, ne pas introduire un moteur de planification. Si la correction exige une refonte, consigner le blocage séparément au lieu d'élargir #15. |
| #8 : deliver interroge la CI 12 fois à 15 s d'intervalle, puis rend PENDING/NOT_RUN et impose une reprise ; une CI réelle peut être bien plus longue | Vérifier la reprise de CI sans refaire le développement ni pousser deux fois. Si nécessaire, réutiliser l'attente bornée et un délai raisonnable configurable, différencier attente/échec ; aucune deuxième CI ni boucle infinie. |
| #9/#12 : capabilities.inventory/manifest lit les noms configurés, seul tool résolu devient AVAILABLE ; MCP et skill natifs restent à certifier | Essayer un MCP lecture seule et un skill témoin par CLI réelle. Ne pas copier ECC/skills ou créer un catalogue ; conserver UNVERIFIED et blocage requis si la preuve n'existe pas. |
| #3/#5/#7/#8/#9/#12/#14 : CLI natives Windows, interruption réelle, Graphify natif si requis, publication cible réelle, consommation/tokens et comparaison au workflow direct NOT_RUN ; Codex Linux réel FAIL HTTP 451 | Regrouper en une recette native de bout en bout, d'abord dépôt jetable Python et un non-Python ; puis chantier Atlas Doctor distinct après autorisation. Ne pas simuler un PASS. |
| #14 : complexité globale non réduite (2686 → 2695 lignes opérationnelles, 913 → 923 décisions AST), contexte -46 % de caractères sur routes courtes, pas -70–80 % de tokens démontrés | Vérifier l'absence de nouvelle complexité injustifiée dans #15 ; ne pas relancer une refonte structurelle ou imposer un gain fictif. Mesurer les vrais appels, lectures, tokens disponibles et qualité. |

Priorité : terminer les quotas et les petits correctifs de continuité directement nécessaires ; conserver les protections de facturation déjà existantes, aucun système de gestion des dépenses. Un contrôle existant avec preuve est suffisant : ne pas réimplémenter. Pas de nouveau module de télémétrie, gestionnaire de jobs, ordonnanceur, cache ou dépendance. Pour chaque écart, distinguer code manquant, preuve native manquante, limite acceptée ou vrai défaut ; ne corriger que les défauts reproductibles et les lacunes directement nécessaires à l'autonomie. Reporter tout chantier indépendant coûteux en backlog explicite, sans créer de PR préventive. Un seul audit consolidé final et une CI finale.


## Suivi de réalisation obligatoire pendant le développement

Tenir à jour les critères dans ce document (ou un unique tableau de suivi déjà présent) **au moment de la réalisation de chaque lot**, sans attendre la livraison. Pour chaque objectif et chaque scénario de recette, indiquer : DONE / PARTIAL / NOT_DONE / BLOCKED / NOT_RUN / FAIL, preuve (fichier, test ou mesure), limite et action restante. Une simulation peut valider la logique locale, jamais la compatibilité fournisseur. Un test vert ne suffit pas si le résultat fonctionnel est incomplet, fragile, non conforme, inutilement complexe ou moins bon que la référence.

Tout écart constaté doit être signalé immédiatement dans le suivi et traité dans la même session si réalisable et dans le périmètre, avant de passer au lot suivant. Continuer les travaux indépendants sans demander de validation intermédiaire. Si une correction est non réalisable ou hors périmètre, préciser la cause, l'impact, ce qui a réellement été fait et la condition/étape exacte restant à effectuer. Ne pas masquer les régressions derrière une CI verte et ne pas cocher un critère composite partiellement satisfait. Si aucun compteur ou reset natif n'est exploitable, garder UNKNOWN et permettre une nouvelle vérification explicitement autorisée à la reprise via les commandes existantes ; ne pas assimiler un login valide à une réinitialisation de quota ni inventer de reset.

Le verdict final récapitule tous les critères et les limites encore ouvertes, avec le SHA testé et les preuves locales/CI/natives séparées. Toute lacune bloquante empêche de déclarer la PR terminée ou la V1 certifiée. Ne pas gonfler le code ou la documentation pour remplir un indicateur. 

### Reprise depuis 5c12cb7

| Objectif | État au départ | Preuve et action |
|---|---|---|
| Base de reprise et audit | PARTIAL | Le diff #15 est exclusivement documentaire. #14 fournit budget atomique, identité de tâche, reprise du worktree, validation et audit à sept axes. Vérifier leurs interactions avec le quota avant livraison. |
| Collecte native et normalisation | NOT_DONE | `routing.observe` traite deux formats de refus, sans fenêtre persistée ni relevé de compte. Lire les schémas publics et ajouter des fixtures sans génération. |
| État partagé et migration | NOT_DONE | `availability` ne garde qu’une raison par fournisseur. Séparer blocages techniques et fenêtres, migrer les refus, tester les mises à jour concurrentes et l’identité. |
| Routage et statut | FAIL | Un avertissement Claude devient un refus. Le passage de l’échéance réadmet le fournisseur sur simple contrôle de connexion. Décider d’après les fenêtres applicables, et exposer leur fraîcheur. |
| Continuité et livraison | PARTIAL | Les frontières Git et les preuves existent. Examiner refus pendant édition et audit, attente, budget et reprise de CI. |
| Recette, mesures et audit final | NOT_RUN | Mesurer depuis #14. Les preuves Windows avec abonnements, MCP, skill et Graphify restent à établir sur un environnement authentifié. |

Les onze scénarios de recette ci-dessus sont `NOT_RUN` au début de la reprise.

### Écarts relevés pendant les travaux

| Écart et cause | Traitement |
|---|---|
| Un refus après édition pouvait faire passer la tâche en échec de code et compter dans le plafond des échecs identiques. Une réservation suivait parfois le contrôle de quota trop tard. | Conserver l’arbre et la session dans une phase de reprise fournisseur. Vérifier la disponibilité et la capacité du budget au point d’appel. Tester un refus après édition et un relecteur perdu après validation. |
| Le choix initial ne garantissait pas la disponibilité du relecteur au moment de l’audit. Le rôle d’origine reste nécessaire à l’indépendance. | Reprendre la validation locale d’un appel déjà terminé et vérifier le relecteur depuis l’identité du développeur enregistrée. |
| L’attente CI occupait le verrou Git et s’arrêtait à une durée fixe. L’échec vérifié pouvait déclencher automatiquement une nouvelle livraison. | Rendre l’attente bornée et reprendre le suivi du SHA publié sans répéter le push. Vérifier la politique de relivraison sur échec. |
| Claude Code et PowerShell sont absents de l’environnement Linux. Codex local annonce 0.172.0-alpha.2. | Séparer preuves protocolaires, mesures locales, CI Windows et authentification Windows. |
| Un relevé sans identité pouvait disparaître au premier compte identifié. Un long appel pouvait traiter ses événements après un relevé plus récent. | Rattacher les refus anonymes au premier compte connu avec prudence et utiliser le début d’appel pour ordonner les événements tamponnés sans horodatage fournisseur. |
| Le format Claude `json` livre le résultat final. Les événements de limite sont documentés dans le flux structuré. Les crédits Codex peuvent prendre le relais automatiquement et le schéma de quota ne prouve pas l’état de recharge. | Activer `stream-json --verbose` sur les commandes Claude par défaut et conserver le décodage unique. Exiger une déclaration opérateur pour écarter les usages payants Codex et bloquer sur preuves natives contraires. La vérification Windows reste ouverte. |
| Les avertissements horodatés à la fin d'un appel tamponné pouvaient supplanter un relevé plus récent. La reprise après journalisation d'un appel pouvait créer une deuxième ligne de métriques. | Ordonner les événements non horodatés par démarrage d'appel. Réutiliser une clé d'appel dans le journal existant et conserver les compteurs entre exécution et validation. L'arrêt brutal entre la fin du processus fournisseur et la capture durable de son arbre reste une fenêtre de récupération non certifiée. |
| Le suivi de livraison conservait l'option d'une correction et d'un nouveau push après un vrai échec CI. | Un échec vérifié termine la livraison. Une reprise d'attente consulte le SHA déjà poussé. Aucun push de correction automatique. |
| Codex est connecté sur cet hôte, mais son app-server échoue avant l'initialisation avec SQLite en lecture seule. Des répertoires d'état et de log autorisés séparés n'ont pas résolu le démarrage. | BLOCKED pour les mesures natives authentifiées ici. Le processus en échec mesuré a duré 487 ms et consommé 180 ms de CPU utilisateur, 115 ms de CPU système et 22 000 Kio de RSS maximal enfant. Cette mesure ne décrit pas un relevé réussi. |
| Le coût local augmente dans les scénarios mesurés. Les contrôles de preuve et le choix du relecteur ajoutent des opérations Git et SQLite. | Réduire les lectures répétées et sortir les sondes du parcours de validation purement local. Publier les mesures et la limite de la comparaison sans revendiquer de gain de temps. |

### Recette et limites connues

| Scénario | Verdict et preuve |
|---|---|
| 5 h réinitialisée, semaine épuisée | DONE en local. `test_latest_applicable_reset_and_unverified_expiry` conserve le blocage jusqu'à un relevé utilisable de la semaine. |
| Semaine proche de la limite | DONE en local. `test_warning_changes_preference_but_keeps_independent_reviewer` garde deux rôles et change la préférence. Le seuil de continuité de 10 points sert à départager des observations, sans estimation du coût futur. |
| Consommation extérieure depuis le dernier relevé | PARTIAL. Relevés périodiques, ancienneté et claim concurrent testés. Mesure native de la consommation extérieure BLOCKED sur l'hôte. |
| Avertissement puis refus pendant développement | DONE en local. Les fixtures de routage et de continuité distinguent les deux signaux, conservent l'arbre et imposent validation et audit avant intégration. |
| Relecteur indisponible après validation | DONE en local. `test_inline_reviewer_quota_preserves_work_until_independent_resume` prouve la reprise de l'audit indépendant avec le même arbre. |
| Deux comptes épuisés, échéances différentes | PARTIAL. Les fixtures couvrent l'échéance maximale des fenêtres d'un fournisseur, la reprise bornée et un refus qui reste incertain. Avec un reset Claude connu sans moyen sûr de relire sa disponibilité, ce fournisseur reste bloqué. |
| Reset manquant, ancien CLI ou lecture en échec | DONE en local. Les fixtures couvrent export partiel, absence de reset, délai d'attente et déni d'authentification. Un déni natif reste en vigueur jusqu'à une lecture affirmative. |
| Interruption avant/après reset | PARTIAL. L'attente enregistre la phase, et les reprises de validation, de métriques et de CI sont testées. La coupure réelle du processus fournisseur puis la reprise avec un abonnement réel restent NOT_RUN. |
| Deux dépôts, compte partagé, mises à jour concurrentes | DONE en local pour un profil commun. `test_quota_state.py` exerce les mises à jour concurrentes SQLite, la cadence et l'ordre des observations. |
| Compte, fuseau, horloge, 0/100/null | PARTIAL. Tests de fixture pour identité Codex, visites croisées et absence d'identité, nombres et horloge. Contrôle Linux du changement d'heure à New York. Changement de compte natif Windows et identité Claude NOT_RUN. |
| Crédits d'appoint ou facturation inconnue | DONE en local pour les garde-fous. Déclarations opérateur, refus d'identifiants API et refus d'indicateurs natifs d'appoint. Réglages d'auto-recharge réels NOT_RUN. |

- **Collecte et état · PARTIAL.** Collecte Codex par lecture documentée, partage SQLite et migration testés sur fixtures. Le compte composite Codex doit être établi par la lecture native. Sans identité explicite, l'état reste prudent. Les événements Claude sont traités à partir des appels existants. La capacité Claude de relever un compte sans génération reste UNKNOWN. Les processus MCP directs consultent les fenêtres enregistrées, et le collecteur natif est lancé aux frontières du contrôleur.
- **Routage et continuité · PARTIAL.** Sélection par modèle approuvé, avertissement, marge, preuve indépendante et attente bornée vérifiés localement. Un refus sans relecture sûre demande une vérification à la reprise et peut rester bloquant. Le second contrôle effectué à l'exécution ne lance pas un app-server sous verrou Git. Si un plan prend plus que le TTL, le prochain relevé natif est reporté à la frontière de routage suivante, avec conservation des refus déjà connus.
- **Budget et périmètre historique · PARTIAL.** La capacité interne est vérifiée avant le plan/édition, sans augmenter le plafond. Deux tâches avec des prompts distincts utilisent un seul périmètre préapprouvé dans un même dépôt (`test_two_prompts_with_one_approved_repository_profile`). L'inférence et l'autorisation de chemins hors périmètre restent hors chantier.
- **CI longue · DONE en local.** Reprise sur le SHA déjà publié, sans reprendre les appels ou relancer automatiquement la CI après un échec. La CI GitHub finale Ubuntu/Windows et son SHA figurent dans les checks de la PR.
- **Certification transversale · NOT_RUN.** MCP et skill natifs, Graphify, interruption réelle, recette Windows Claude/Codex et comparaison des tokens au workflow direct nécessitent des démonstrations natives. La branche ne certifie pas la V1. La protection des paramètres du compte repose aussi sur une configuration CLI approuvée, notamment les éventuels endpoints personnalisés configurés hors Orchestrator.

Les schémas validés sur fixtures s'appuient sur le serveur local Codex 0.172.0-alpha.2
et la documentation d'utilisation des deux fournisseurs. La recharge et la consommation
automatique de crédits Codex sont documentées par l'éditeur. [Protocole Codex](https://learn.chatgpt.com/docs/app-server)
· [Claude Code en mode headless](https://code.claude.com/docs/en/headless)
· [Crédits Codex](https://help.openai.com/en/articles/12642688-using-credits-for-flexible-usage-in-chatgpt-freegopluspro-sora)

### Audit technique indépendant

| Axe | Résultat et réserve |
|---|---|
| Objectif | Fenêtres et continuité vérifiées en simulation et avec Git/SQLite réels. Certification des fournisseurs PARTIAL. |
| Conformité | Le lecteur fait des lectures natives documentées, sans demande de génération. L'accès repose sur l'authentification normale de la CLI et les réglages de facturation vérifiés par l'opérateur. |
| Régressions | Constats corrigés sur les refus historiques, la portée des modèles, l'expiration des dénis de facturation, la reprise de métriques, le statut en lecture seule et la CI à livraison unique. |
| Code mort | Le chemin de lecture de l'ancien état reste nécessaire à la migration. Suppression du déclenchement automatique d'un deuxième cycle après échec CI. |
| Doublons | Une lecture de sortie et un journal communs. La réservation du contrôleur intervient à la porte d'exécution. Suppression d'une lecture SQLite redondante lors du choix Codex. |
| Complexité | Même comptage que #14, 2 695 → 3 525 lignes opérationnelles et 923 → 1 226 décisions AST. L'élargissement du modèle de quota et les contrôles de reprise augmentent la surface à maintenir. |
| Performances | Mesures locales ci-dessous. La latence, les tokens et les coûts d'un basculement réel restent NOT_RUN. |

Une bascule de compte entre la dernière vérification observable et le lancement
du CLI reste possible. Le protocole d'exécution existant ne lie pas atomiquement
un appel au compte relu. Deux répertoires de profil distincts utilisant le même
abonnement ne mutualisent pas leur cadence. Un refus historique sans échéance
ni portée vérifiable reste bloquant sans preuve ultérieure appropriée.

Le test d'installation PowerShell de #14 avait un faux login sans déclaration
de mode abonnement et sans processus de quotas. La fixture de la campagne
Windows fournit maintenant les deux et vérifie l'affichage d'une fenêtre de
5 h à 0 %. Son protocole local simulé ne constitue pas un essai d'abonnement.

### Comparaison locale avec #14

Trois répétitions alternées par version et scénario sur le même hôte Linux
(Python 3.12.14, Git 2.56.1). Versions #14 `8a67c02b` et #15 avec les sources à
livrer. Le benchmark existant exerce Git, les worktrees, SQLite et la
validation locale. Les appels, lectures de quota et audits fournisseurs sont
simulés. Les valeurs sont des médianes, avec minimum et maximum pour la durée.
Le CPU et le RSS mesurent le processus du contrôleur, sans ses descendants.
[Mesures brutes](../benchmarks/15-local.jsonl)

| Scénario | Version | Durée ms | CPU ms | RSS Kio | Commandes Git | Appels simulés | Caractères |
|---|---:|---:|---:|---:|---:|---:|---:|
| Simple | 14 | 709 [671–858] | 143 | 21 092 | 59 | 2 | 9 217 |
| Simple | 15 | 775 [734–813] | 170 | 21 488 | 61 | 2 | 9 217 |
| Complexe | 14 | 789 [742–836] | 155 | 20 288 | 59 | 3 | 17 456 |
| Complexe | 15 | 762 [745–867] | 169 | 21 384 | 61 | 3 | 17 456 |
| Correction | 14 | 1 026 [1 013–1 103] | 205 | 21 124 | 77 | 3 | 9 593 |
| Correction | 15 | 1 292 [996–1 396] | 267 | 21 308 | 79 | 3 | 9 593 |
| Reprise | 14 | 886 [706–999] | 188 | 20 284 | 69 | 2 | 9 217 |
| Reprise | 15 | 877 [805–937] | 192 | 21 256 | 71 | 2 | 9 217 |

Deux commandes Git de plus vérifient la preuve de base au passage vers l'audit.
Le CPU médian augmente dans les quatre cas. Les plages de durée se recoupent,
avec une médiane en hausse sur le parcours simple et la correction. Le nombre
d'appels simulés et les caractères transmis sont identiques. Aucun gain global
de temps, de mémoire ou de tokens n'est établi.

Une mesure indépendante de SQLite sur 3 000 lectures alternées en cache local
donne 107 µs en médiane pour les deux lignes historiques, 195 µs pour six
fenêtres et 375 µs pour six fenêtres suivies d'un contrôle de cadence. Le fichier
de fixture passe de 12 288 à 28 672 octets. L'essai ne mesure pas un disque froid,
la consommation sur un compte distant ni le coût d'un basculement réel.

Validation locale finale du candidat à livrer `163 tests PASS`,
`compileall -q src scripts` et `git diff --check`. Le résultat de la campagne
GitHub sur le commit livré est visible dans les [checks de la PR #15](https://github.com/r9327/Orchestrator/pull/15/checks).
