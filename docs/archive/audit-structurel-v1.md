# V1 — Audit structurel indépendant et plan de simplification (PR #15)

27 décembre 2026. Code audité : `354ae3d263b8739ac46b4a7601df38a67254ad0b`. Référence initiale PR #15 : `a5ad4961820ee0efac1471b53ac3f17bd79817b7`. Ce document complète [l'audit de reprise](audit-reprise-pr15.md), [l'audit #14](core14-audit.md) et [les corrections indépendantes après livraison](https://github.com/r9327/Orchestrator/pull/15#issuecomment-8126094981). Les constats vérifiés ne sont pas à recommencer. Priorité utilisateur : V1 réellement utilisable, sans supplément et sans extensions nouvelles. Aucun élargissement V2.

> **Suivi.** S0, S1 et S2 sont faits et testés en local. S3 est fait pour les lots, le défaut volontaire et la reprise. La bascule réelle n'est pas testée, faute de vraie limite. La cible de 4232 lignes n'est pas atteinte. Détail par point, mesures et protocole : [section 9 du rapport](audit-reprise-pr15.md#9-lots-s0-à-s3--résultats). Le texte ci-dessous décrit le code audité, avant ces lots.

## 1. Verdict

**NON PRÊT pour l'objectif autonome et économique.** Le précédent verdict « prêt local supervisé sur petits lots » ne prouve pas cet objectif. Le moteur fonctionne dans les tests, mais a grossi, enchaîne encore des vérifications et des appels coûteux, et les garanties natives restent partielles. Ne pas supprimer de protections pour obtenir de meilleurs chiffres.

Preuves indépendantes : 104 blobs Git du candidat reconstruits et vérifiés ; 289 tests exécutés sous Linux, 288 PASS et 1 test Windows ignoré, 122,576 s ; compilation src/scripts PASS. [CI du code exact](https://github.com/r9327/Orchestrator/actions/runs/52140682117) verte Ubuntu et Windows, lanceur PowerShell compris. Aucun appel natif supplémentaire pendant cet audit. Les derniers correctifs n'ont pas été rejoués avec les vraies IA.

Le rapport Claude compte 3 livraisons réelles sur 5, dernière réussite en 2 appels ; le seul comparatif déclaré est 4 appels/141 s contre 1 appel/20 s en direct. Les tokens bruts incluent du cache et ne constituent pas une mesure de quota. L'appel direct ne bénéficie pas du même audit indépendant : comparer aussi à qualité et garanties équivalentes. Les échecs et corrections font partie du coût total.

## 2. Taille et complexité

Les chiffres ci-dessous comptent les lignes physiques des neuf fichiers Python de src, fonctions et méthodes (imbriquées incluses), décisions syntaxiques AST. Les décisions comptent If, IfExp, For, AsyncFor, While, ExceptHandler, compréhension, chaque opérateur booléen supplémentaire et chaque cas Match. Ce n'est pas une mesure McCabe/Radon officielle. Tests, scripts, docs et listes ECC exclus du code opérationnel.

| Fichier | Lignes initiales | Finales | Fonctions initiales → finales | Décisions initiales → finales |
|---|---:|---:|---:|---:|
| agent_orchestrator.py | 1798 | 2287 | 85 → 115 | 631 → 841 |
| capabilities.py | 154 | 167 | 5 → 7 | 61 → 65 |
| cli.py | 127 | 176 | 3 → 6 | 44 → 60 |
| controller.py | 438 | 737 | 18 → 39 | 184 → 283 |
| quota_sources.py | 311 | 368 | 15 → 18 | 113 → 141 |
| quota_state.py | 187 | 215 | 10 → 12 | 50 → 55 |
| routing.py | 294 | 513 | 14 → 30 | 141 → 258 |
| validation.py | 168 | 253 | 8 → 14 | 94 → 134 |
| windows_job.py | 48 | 48 | 3 → 3 | 10 → 10 |
| Total | 3525 | 4764 | 161 → 244 | 1228 → 1747 |

- +35,1 % de lignes, +51,6 % de fonctions, +42,3 % de décisions depuis le début de #15.
- Référence #14 : 2695 lignes (rapport historique) ; +76,8 %. Avant lot 3 : 4232 lignes (suivi Claude) ; +12,6 %.
- Bridge, contrôleur et routing : 3537 lignes, 74,2 % du moteur. Tests : 4346 lignes ; scripts : 598 lignes. Ne pas supprimer des tests pour embellir la métrique.
- Fonctions critiques : `implement_locked` 219 lignes/C100 ; `load_config` 102/C64 ; `run_batch` 127/C63 ; `choose` 80/C58 ; `execute` 92/C46 ; `cli.main` 96/C42 ; `deliver` 81/C40 ; `freeze` 40/C37 ; `inventory` 58/C35. C = 1 + décisions lexicales, y compris les fonctions imbriquées.
- Couplage : bridge importe controller/routing/validation/capabilities/quota_sources/quota_state ; ces modules réutilisent bridge au moyen d'imports directs ou différés. Ce n'est pas en soi un bogue, mais les propriétaires des opérations et les frontières sont flous. Ne pas multiplier les modules ou interfaces seulement pour effacer les cycles visuels.
- Détection prudente : aucun nom de fonction de premier niveau sans référence nominale dans src/tests/scripts (les tests, collisions de noms et callbacks faussent ce signal). Aucun bloc exact de quatre instructions AST consécutives dupliqué entre corps de fonctions de premier niveau. Cela ne prouve ni l'absence de code mort ni l'absence de doublons fonctionnels. Suppression seulement après vérification des points d'entrée et usages, notamment MCP, CLI, scripts, Windows et reprises anciennes.
- Graphify, Radon, Vulture, Ruff, Pylint et Coverage non disponibles dans l'environnement de cet audit ; pas de dépendance installée. L'inventaire AST complet figure en annexe. Il n'est pas une preuve d'exécution ou une validation manuelle exhaustive de chacune des 244 fonctions.

## 3. Mesures réelles du moteur local (IA simulées)

24 exécutions, trois répétitions alternées par version et scénario, Linux, même outil `scripts/benchmark.py`, Git/SQLite et assertions locales réels, appels simulés. Médianes. `--complex` désigne ici deux fichiers simples, pas un vrai lot complexe. `--resume` vérifie la relance d'un lot livré, pas une interruption native. CPU et RSS du processus Python seulement, non de l'arbre. Les caractères sont les prompts transmis au faux execute, sans contexte implicite des CLI.

| Scénario | Durée ms initial → final | CPU ms | RSS Kio | Commandes Git | Appels | Caractères |
|---|---:|---:|---:|---:|---:|---:|
| 1 fichier | 419 → 635 | 119 → 268 | 24120 → 24764 | 61 → 70 | 2 → 2 | 9216 → 10850 |
| 2 fichiers | 519 → 788 | 134 → 319 | 24120 → 25916 | 61 → 70 | 3 → 2 | 17454 → 11297 |
| Correction | 637 → 808 | 150 → 326 | 24252 → 24640 | 79 → 88 | 3 → 3 | 9591 → 11306 |
| Relance livrée | 462 → 642 | 146 → 266 | 24120 → 24764 | 71 → 82 | 2 → 2 | 9216 → 10850 |

Tous les lots terminés avec résultat attendu. Le gain de 1 appel sur deux fichiers est réel en simulation ; la charge locale augmente dans les quatre cas, les prompts augmentent d'environ 18 % hors cas deux fichiers. Ne pas attribuer toute augmentation à un doublon : les nouvelles protections font une partie du travail. Le coût natif domine potentiellement, ne pas promettre 70–80 % sans mesure.

Reproduction depuis chaque checkout : `python scripts/benchmark.py --bounded`, puis ajouter respectivement `--complex`, `--correction`, `--resume`. Refaire au moins trois passages alternés par candidat et référence sur le même Windows ou Linux, conserver les résultats bruts. Instrumenter localement les appels de progress, freeze, context, require_proof, environment_key, outside_key, python_packages, preflight, _probe, Git et tests, et le temps cumulé, sans appeler de vraie IA. Profiler avant toute optimisation supposée.

## 4. Travaux ordonnés — une seule PR, quatre lots, pas de refonte

### Lot S0 — Refermer les trois défauts de sécurité et certifier les limites

1. **S0.1/A03** (routing.check/preflight, quota_sources) : un signal Codex ordinaire autorisé avec compteurs mais sans preuve suffisante concernant les crédits ne prouve pas l'absence de dépenses. Respecter l'attestation opérateur et les réglages du compte, expliciter la preuve inconnue, refuser un signal payant ou contradictoire. Pas de nouvelle requête IA pour vérifier. Reproduire les cas absent/autorisé/interdit/crédits actifs/API key ; ne pas inventer une garantie via une variable d'environnement.
2. **S0.2/A01/A14** (controller.audit_passed, needs_independence, receipt_proof) : ancien reçu sans champ independent peut contourner la vérification des contributeurs sur un état ancien/non intégré. Refuser toute nouvelle livraison sans preuve explicite, liée à l'arbre et aux auteurs. Conserver l'état historique déjà intégré, sans le transformer en nouveau PASS. Régression : reçu incomplet, deux auteurs, mauvais arbre, reprise, reçu valide.
3. **S0.3/A04** (routing._saturated, _needs_confirmation, unverified) : un signal Claude autorisé mais utilisé à 100 % peut redevenir ready au reset sans preuve fraîche. Blocage prudent, confirmation opérateur si aucune lecture native fiable, dernier refus explicite prioritaire selon A10. Régression avant/après reset, lecture récente/ancienne, contradictions, confirmation.
4. Préserver A05–A17 et B02–B06 déjà corrigés ; si un test rouge révèle un autre défaut, corriger la cause et tracer le test. Ne pas relancer tous les travaux historiques.

### Lot S1 — Un moteur simple, une décision et une preuve par frontière

| ID | Zone | Constat et action | Validation |
|---|---|---|---|
| S1.1 | bridge.implement_locked (1913), controller.run_batch (569) | Deux longues fonctions mêlent état, plan, lancement, validation, journal, erreurs et reprise. Clarifier propriétaires : controller = workflow ; bridge = exécution/Git/session ; validation = contrôles ; routing = admission/quotas. Réduire branches et répétitions de façon incrémentale, dans les modules existants ; pas de nouvelle machine à états, base, façade ou couche d'abstraction générique. | Succès, correction, arrêt, reprise, audit bloqué et livraison identiques ou plus sûrs ; mesure AST avant/après. |
| S1.2 | bridge.progress (1648) | Toute lecture fait BEGIN IMMEDIATE et CREATE TABLE IF NOT EXISTS sur SQLite ; verrou d'écriture même sans changement. Distinguer lecture de mise à jour atomique et initialiser/migrer le schéma au bon moment. Ne pas sacrifier cohérence interprocessus ou compatibilité des données. | Lecture concurrente, première ouverture, ancien DB, écrivains, interruption et reprise ; mesurer transactions. |
| S1.3 | routing.choose/check, bridge.execute/consult/model_options | Choix de route/phase/modèle et lecture de politique dispersés ; consult préadmet puis execute peut resélectionner. Propager une décision cohérente au lancement, revalider seulement les éléments qui peuvent changer à cette frontière. L'admission et le budget réels avant lancement restent obligatoires, compteurs à jour, pas de cache de refus obsolète. | Modèle exact, effort, changement quota/login/politique, annulation et refus sans appel ; aucun double comptage. |
| S1.4 | CLI main, controller.run_batch, validation.freeze | Validation répétée du même profil dans des phases inchangées. Éviter les revalidations identiques prouvées, tout en réévaluant la politique de confiance à chaque frontière de sécurité et après changement. Un seul format de profil. | Politique modifiée entre phases, commande non approuvée, profil incompatible refusé avant écriture. |
| S1.5 | bridge.require_proof/environment_key/tools_key/outside_key, python_packages | Empreintes coûteuses et inventaire Python potentiellement répété pour chaque commande dans tools_key/outside_key. Mutualiser la collecte au sein d'une même observation, dédupliquer par exécutable, aucune réutilisation périmée entre frontières. Mesurer avant de décider. | Fichier ignoré, package, exécutable, commande, dépendance externe changés ; au doute relancer seulement tests locaux. |
| S1.6 | controller.recheck, bridge.revalidate/implement_locked, validation.run | Deux chemins de validation et de reprise. Centraliser les invariants et le travail local commun sans fusionner des contrats distincts au prix de conversions inutiles. Ne pas reconstruire le contexte IA pour une revalidation pure si aucune règle de sécurité ne le nécessite. | Pont MCP et CLI mêmes garanties ; tests dépendants, prévol, arbre, preuve, règle changée ; 0 nouvel appel pour revalidation locale. |
| S1.7 | Agent streaming, journal, Windows, quotas | Conserver flux borné et extraction incrémentale de session/quota/fin (A09), dernière indication explicite (A10), erreurs authentiques, arrêt des descendants, verrous, worktrees, migration. Rechercher doublons de décodage sans réintroduire plusieurs parseurs. | Tests flux >2 Mio, sortie contradictoire, annulation Windows, limites mémoire, reprise. |

### Lot S2 — Réduire les appels et le contexte, sans réduire la qualité

| ID | Zone | Action | Critère |
|---|---|---|---|
| S2.1 | controller.short_plan/call_needs/hold_budget, bridge.scope_paths | Un prompt naturel précis et de faible risque doit pouvoir déclencher plan intégré + dev + audit indépendant, même si les noms de fichiers ne sont pas cités. Déduire localement un périmètre étroit si prouvable, sinon demander/planifier. Ne jamais élargir les droits d'écriture approuvés. Ne pas imposer un troisième appel uniquement parce que chemins non cités. | Lot simple cohérent = 2 appels, sans obligation de fichiers énumérés ; tâche complexe = plan seulement si nécessaire ; budget calculé honnêtement avant lancement. |
| S2.2 | validation.context/related, bridge.implement_locked | Pour une demande imprécise, éviter lecture/transmission de toutes les règles d'un grand périmètre. Résoudre le contexte pertinent via Git, règles applicables et Graphify local existant seulement s'il est frais et utile. Ne jamais omettre une règle applicable ; si le périmètre fin n'est pas encore connu, conserver les règles nécessaires. Aucun énorme catalogue, scan machine, résumé IA préalable. | Mesurer caractères, règles distinctes/copies, fichiers lus ; test règle imbriquée et changement de périmètre. |
| S2.3 | controller.review, audit_references, read_audit | Audit indépendant unique par livraison cohérente (pas par micro-changement), diff et preuves de tests ciblées, ne pas joindre tout le dépôt ni listes inutiles. Conserver 7 axes, références concrètes, critères, diff pertinent. Une réponse invalide ne relance que l'audit, un défaut réel déclenche une correction puis nouvelle revue. | PASS valable et défaut intentionnel détecté, faux PASS rejeté, mauvais arbre, retour d'audit sauvegardé ; mesurer coût par résultat livré. |
| S2.4 | routing, capacités, modes et profils | Utiliser modèles/efforts par phase déjà configurés : faible/medium selon tâche ; High uniquement sur autorisation explicite, pas de Fable/High imposé. Aucune classification IA préalable. Utiliser uniquement CLI d'abonnement ; vérifier quelles extensions sont réellement chargées ; désactiver par mécanismes natifs vérifiés si possible, sans modifier la configuration globale de l'utilisateur. Si preuve impossible, signaler plutôt que promettre isolation. | Commandes et paramètres testés, absence d'API payante, preuve native de chargement ou NOT_RUN. |
| S2.5 | controller.run_batch/wait_for_quota, routing.choose | Bascule avant écriture ou entre checkpoints indépendamment audités ; conserver sessions et remarques lors de coupure. Avec seulement deux fournisseurs, si les deux contribuent au même diff il n'existe plus de relecteur IA indépendant : bloquer/reprendre à un checkpoint sûr, ne pas déclarer PASS indépendant à tort. Attente du quota et reprise sans boucle de tentatives coûteuse. | Quota 5h/semaine/modèle, deux épuisés, reset et confirmation, interruption, bascule, budget. |
| S2.6 | Repo entier | Examiner imports, fonctions, wrappers, paramètres, configurations, scripts/lanceurs et docs réellement utilisés. Retirer seulement les doublons et code mort prouvés ; conserver interfaces publiques et données anciennes utiles. ECC dormant : ne pas le développer ni le charger ; Graphify facultatif existant, pas de nouveau graphe sur sources inchangées. Nettoyer la doc divergente, pas de nouvelle feature. | Diff net et liste de suppressions justifiées ; tests des points d'entrée, absence de nouvelles dépendances. |

### Lot S3 — Validation finale de la V1

- Après chaque lot : tests ciblés du changement et des invariants associés ; petit ensemble de commits cohérents ; pas de CI intermédiaire. Ne pas rendre les tests permissifs simplement pour les passer.
- Suite complète une fois sur candidat final, compileall src/scripts, test-launcher.ps1 Windows selon AGENTS et workflow. Une seule CI finale sur le code final, PR #15 maintenue brouillon, aucun merge automatique. En cas d'échec, corriger la cause, déclarer la CI supplémentaire.
- Comparer S1/S2 au SHA de cet audit, même matériel, mêmes tâches, mêmes preuves. Objectif : baisse nette des responsabilités en double, décisions et lignes du moteur ; pas de nombre arbitraire de lignes ni de déplacement dans des scripts pour tricher. Cible indicative et non promesse : revenir vers 4232 lignes si faisable sans perdre de garanties ; expliquer chaque dépassement. Sur les cas simples, viser deux appels, moins de caractères et de commandes Git à résultat égal, CPU/temps local en baisse ; signaler toute régression et justification. RAM mesurée et bornée, pas de cache global non invalidable.
- Scénarios simulés : succès, échec de tests, refus réel du code par relecteur, audit mal formé, interruption/reprise avec remarques, chacun des deux quotas vide, les deux vides, fenêtre hebdo et 5h, reset incertain, changement d'environnement, périmètre modifié, ancien reçu, annulation signalée, publication simulée, aucune dépense. Inclure un prompt naturel sans chemin.
- Préparer sans appel IA un protocole natif court et comparable : petit lot normal, lot à défaut intentionnel contrôlé, reprise après interruption, bascule uniquement si une vraie limite est disponible, tests d'acceptation indépendants. Dof-Atlas seulement sur copie locale et périmètre étroit lors du pilote ultérieur ; aucune modification de vrai projet ici. Ne pas provoquer artificiellement l'épuisement des quotas.
- **Ne pas lancer les vraies IA pour cette phase sans accord utilisateur sur les réglages de dépenses, modèles et plafond d'appels.** Pas d'API, crédits, extra usage, ni High automatiques. Si l'accord et les quotas le permettent plus tard, comparer également à un agent seul avec tâches et tests cachés équivalents, enregistrer appels, temps, tokens entrée/cache/sortie séparés quand disponibles, fenêtres avant/après et qualité, échecs inclus. Aucune extrapolation des caractères ou tokens en % de quota sans preuve.
- Statuts distincts : code/test local PASS ; CI PASS ; usage natif PASS/PARTIEL/NOT_RUN ; économie démontrée ou non. Ne pas donner un verdict autonome/économique sur tests simulés seuls. V2 bloquée tant que la V1 n'est pas réellement viable pour l'utilisateur.

## 5. Consignes de reprise pour Claude

Lire AGENTS.md, les documents de suivi et les constats référencés. Ne pas repartir du début, ni refaire le rapport historique. Vérifier les lignes sur la branche courante avant correction. Enchaîner S0 → S1 → S2 → S3 sans attente intermédiaire sauf verrou réel ou autorisation de dépenses. Prioriser la cause racine et les économies d'appels ; réduire le code utilement, sans réécriture globale. Pas de développement ECC, skills, nouveaux plugins/MCP, fournisseurs, nouvelle app ou intégration Graphify V2. Aucun changement de main. Un test ou une preuve par constat, tracer fait/partiel/non fait et raisons. Mettre à jour la description PR et le rapport de suivi, pousser normalement sur la branche #15. Livrer résultat vs référence, liste des protections conservées, limites et prochaine action minimale, sans déclarer la V1 certifiée prématurément.

## Annexe — Inventaire statique complet des 244 fonctions

L = ligne au SHA audité ; N = nombre de lignes physiques entre def et dernière instruction ; C = complexité syntaxique estimée (les fonctions imbriquées contribuent aussi à leur parent). Les entrées non citées dans S0–S2 sont à préserver par défaut, pas déclarées mortes ou validées par cet inventaire. C >= 20 signale une priorité de lecture, pas une obligation de découpage.

### agent_orchestrator.py

| Fonction | L | N | C |
|---|---:|---:|---:|
| `load_config` | 127 | 102 | 64 |
| `check_phases` | 231 | 15 | 21 |
| `available_agents` | 254 | 2 | 2 |
| `resolve_task_id` | 257 | 6 | 5 |
| `required_task_id` | 264 | 5 | 4 |
| `required_session_id` | 270 | 5 | 4 |
| `open_db` | 276 | 3 | 2 |
| `reserve_agent_calls` | 281 | 3 | 1 |
| `ensure_agent_budget` | 286 | 3 | 1 |
| `release_agent_call` | 291 | 10 | 1 |
| `_slot_counts` | 303 | 3 | 1 |
| `_agent_budget` | 308 | 31 | 6 |
| `ensure_usage_columns` | 353 | 37 | 4 |
| `store_usage` | 392 | 37 | 6 |
| `record_outcome` | 431 | 39 | 20 |
| `outcome_summary` | 472 | 19 | 10 |
| `agent_binary` | 492 | 8 | 5 |
| `agent_model` | 501 | 7 | 5 |
| `trusted_policy` | 509 | 3 | 2 |
| `approved_commands` | 514 | 2 | 2 |
| `model_options` | 518 | 13 | 9 |
| `work_profile` | 533 | 5 | 6 |
| `profile_schema` | 540 | 3 | 1 |
| `tool` | 544 | 2 | 1 |
| `session_limit_phrase` | 547 | 4 | 2 |
| `tools_for_host` | 553 | 30 | 3 |
| `rpc_error` | 585 | 5 | 2 |
| `write_packet` | 591 | 4 | 1 |
| `result` | 596 | 2 | 1 |
| `text_result` | 599 | 2 | 1 |
| `validate_args` | 602 | 20 | 15 |
| `validate_acceptance` | 624 | 19 | 13 |
| `validate_acceptance_timeout` | 645 | 6 | 5 |
| `run_local` | 660 | 45 | 20 |
| `run_local.watch` | 674 | 3 | 2 |
| `run_acceptance_commands` | 707 | 36 | 10 |
| `personal_mcp_off` | 745 | 8 | 4 |
| `cli_command` | 755 | 24 | 10 |
| `cli_command.expand` | 763 | 9 | 3 |
| `json_events` | 780 | 21 | 9 |
| `normalized_usage` | 802 | 26 | 13 |
| `agent_parser` | 829 | 2 | 1 |
| `extract_usage` | 833 | 42 | 27 |
| `agent_exit_status` | 876 | 28 | 30 |
| `register_child` | 905 | 5 | 2 |
| `unregister_child` | 911 | 10 | 4 |
| `launch` | 926 | 18 | 9 |
| `signal_child_group` | 946 | 10 | 4 |
| `escalate_child_group` | 957 | 5 | 2 |
| `cancel_request` | 963 | 13 | 3 |
| `usage_summary` | 981 | 5 | 3 |
| `counter_groups` | 987 | 21 | 6 |
| `counter_text` | 1009 | 10 | 3 |
| `group_line` | 1020 | 3 | 1 |
| `session_budget_line` | 1024 | 13 | 5 |
| `detail_texts` | 1038 | 15 | 11 |
| `usage_report` | 1055 | 66 | 31 |
| `answering_models` | 1122 | 6 | 7 |
| `substitute` | 1130 | 10 | 5 |
| `EventStream.__init__` | 1150 | 9 | 1 |
| `EventStream.feed` | 1160 | 7 | 2 |
| `EventStream._extend` | 1168 | 6 | 3 |
| `EventStream._decode` | 1175 | 21 | 6 |
| `EventStream._essential` | 1198 | 15 | 10 |
| `EventStream.essentials` | 1214 | 3 | 2 |
| `EventStream.events` | 1218 | 7 | 4 |
| `read_bounded_stream` | 1227 | 46 | 10 |
| `read_bounded_stream.collect` | 1236 | 27 | 9 |
| `read_bounded_stream.text` | 1264 | 7 | 2 |
| `drain_reader` | 1275 | 9 | 3 |
| `launch_refusal` | 1289 | 14 | 6 |
| `call_facts` | 1305 | 10 | 8 |
| `execute` | 1317 | 92 | 46 |
| `execute.observe` | 1354 | 3 | 3 |
| `git` | 1411 | 6 | 4 |
| `repo_root` | 1418 | 2 | 1 |
| `requested_profile` | 1421 | 5 | 3 |
| `consult` | 1428 | 38 | 21 |
| `developer_lock` | 1468 | 16 | 3 |
| `approved_policy` | 1486 | 11 | 7 |
| `check_paths` | 1499 | 14 | 10 |
| `scope_paths` | 1515 | 29 | 19 |
| `in_scope` | 1546 | 3 | 3 |
| `check_ignored` | 1551 | 11 | 7 |
| `integrate_tree` | 1564 | 11 | 4 |
| `checkout_status` | 1577 | 7 | 6 |
| `clean_head` | 1586 | 5 | 3 |
| `snapshot` | 1593 | 23 | 12 |
| `implement` | 1618 | 28 | 7 |
| `implement.run_git` | 1621 | 2 | 1 |
| `progress` | 1648 | 12 | 3 |
| `session_command` | 1662 | 10 | 6 |
| `observed_session` | 1674 | 10 | 11 |
| `fingerprint` | 1686 | 2 | 1 |
| `file_digest` | 1690 | 3 | 1 |
| `python_packages` | 1695 | 15 | 9 |
| `tools_key` | 1712 | 12 | 5 |
| `outside_key` | 1726 | 35 | 24 |
| `require_proof` | 1767 | 6 | 6 |
| `environment_key` | 1775 | 4 | 2 |
| `validation_key` | 1781 | 3 | 2 |
| `revalidate` | 1786 | 13 | 3 |
| `finish_task` | 1801 | 43 | 23 |
| `cleanup_task` | 1846 | 4 | 1 |
| `cleanup_locked` | 1852 | 17 | 11 |
| `prepare_checkout` | 1871 | 22 | 7 |
| `supplemental_checks` | 1895 | 16 | 8 |
| `implement_locked` | 1913 | 219 | 100 |
| `implement_locked.record_usage` | 1962 | 17 | 9 |
| `call_tool` | 2133 | 39 | 21 |
| `run_tool_request` | 2173 | 12 | 5 |
| `handle` | 2186 | 50 | 22 |
| `stop_active_children` | 2237 | 22 | 7 |
| `main` | 2261 | 27 | 7 |
| `main.stop_children` | 2265 | 5 | 1 |

### capabilities.py

| Fonction | L | N | C |
|---|---:|---:|---:|
| `read_config` | 12 | 5 | 2 |
| `_catalog` | 20 | 15 | 9 |
| `inventory` | 37 | 58 | 35 |
| `describe` | 97 | 13 | 5 |
| `missing` | 112 | 6 | 6 |
| `manifest` | 120 | 5 | 2 |
| `review_checks` | 139 | 29 | 13 |

### cli.py

| Fonction | L | N | C |
|---|---:|---:|---:|
| `cause` | 17 | 10 | 4 |
| `resume_command` | 29 | 11 | 6 |
| `stopped` | 42 | 9 | 3 |
| `summary` | 53 | 22 | 9 |
| `main` | 77 | 96 | 42 |
| `main.available` | 136 | 6 | 3 |

### controller.py

| Fonction | L | N | C |
|---|---:|---:|---:|
| `research` | 30 | 12 | 5 |
| `short_plan` | 44 | 7 | 8 |
| `work_phase` | 53 | 12 | 6 |
| `audit_phase` | 67 | 2 | 2 |
| `call_needs` | 71 | 4 | 2 |
| `check_budget` | 77 | 7 | 3 |
| `hold_budget` | 86 | 7 | 2 |
| `capability_reason` | 95 | 3 | 2 |
| `plan` | 100 | 24 | 11 |
| `plan.prepare` | 101 | 22 | 11 |
| `contributors` | 130 | 6 | 3 |
| `audit_references` | 138 | 15 | 4 |
| `audit_references.names` | 145 | 3 | 3 |
| `early_checks` | 155 | 2 | 2 |
| `cites` | 159 | 4 | 2 |
| `audit_answer` | 165 | 15 | 4 |
| `flat` | 182 | 7 | 5 |
| `read_audit` | 191 | 28 | 17 |
| `valid_observations` | 221 | 5 | 6 |
| `audit_passed` | 228 | 8 | 10 |
| `needs_independence` | 238 | 3 | 3 |
| `receipt_proof` | 243 | 5 | 3 |
| `expire_validation` | 250 | 4 | 2 |
| `renew_audit` | 256 | 7 | 4 |
| `check_statuses` | 265 | 2 | 2 |
| `audit_key` | 269 | 9 | 4 |
| `review` | 280 | 94 | 29 |
| `ci_verdict` | 376 | 14 | 20 |
| `pull_request` | 392 | 28 | 12 |
| `pull_request.gh` | 393 | 5 | 2 |
| `recheck` | 422 | 29 | 11 |
| `deliver` | 453 | 81 | 40 |
| `deliver.git` | 462 | 2 | 1 |
| `wait_for_quota` | 536 | 16 | 6 |
| `review_provider` | 554 | 6 | 4 |
| `review_retry` | 562 | 5 | 3 |
| `run_batch` | 569 | 127 | 63 |
| `advance` | 698 | 14 | 5 |
| `run` | 714 | 24 | 13 |

### quota_sources.py

| Fonction | L | N | C |
|---|---:|---:|---:|
| `NativeReadError.__init__` | 28 | 4 | 1 |
| `identifier` | 34 | 2 | 3 |
| `number` | 38 | 2 | 3 |
| `epoch` | 42 | 3 | 1 |
| `quota_window` | 47 | 3 | 1 |
| `codex_bucket` | 52 | 42 | 30 |
| `codex_snapshot` | 96 | 34 | 22 |
| `claude_event` | 132 | 42 | 23 |
| `paid` | 176 | 10 | 7 |
| `written_at` | 188 | 7 | 3 |
| `latest` | 197 | 14 | 7 |
| `events` | 213 | 20 | 14 |
| `read_packets` | 235 | 20 | 9 |
| `send_packet` | 257 | 8 | 3 |
| `result_packet` | 267 | 19 | 11 |
| `account_key` | 288 | 8 | 3 |
| `read_subscription` | 298 | 14 | 8 |
| `read_codex` | 314 | 55 | 10 |

### quota_state.py

| Fonction | L | N | C |
|---|---:|---:|---:|
| `storage_scope` | 19 | 11 | 3 |
| `_exists` | 32 | 2 | 1 |
| `_open` | 37 | 9 | 3 |
| `_migrate` | 48 | 15 | 2 |
| `_number` | 65 | 3 | 3 |
| `_normalized` | 70 | 12 | 10 |
| `_account` | 84 | 18 | 10 |
| `save` | 104 | 47 | 16 |
| `read` | 153 | 21 | 8 |
| `forget` | 176 | 12 | 4 |
| `claimed` | 190 | 5 | 2 |
| `claim` | 197 | 19 | 5 |

### routing.py

| Fonction | L | N | C |
|---|---:|---:|---:|
| `_login_files` | 47 | 10 | 6 |
| `preflight` | 59 | 33 | 18 |
| `classify` | 94 | 17 | 8 |
| `provider_errors` | 113 | 13 | 10 |
| `record` | 128 | 31 | 14 |
| `_rejection` | 161 | 3 | 1 |
| `observe` | 166 | 28 | 24 |
| `_failures` | 196 | 18 | 9 |
| `_applies` | 216 | 9 | 6 |
| `usable` | 227 | 7 | 6 |
| `_windows` | 236 | 25 | 30 |
| `_saturated` | 263 | 3 | 5 |
| `_needs_confirmation` | 268 | 7 | 5 |
| `unverified` | 277 | 7 | 5 |
| `confirm` | 286 | 13 | 8 |
| `_fresh` | 301 | 3 | 3 |
| `_awaits_reading` | 306 | 4 | 6 |
| `_next_reading` | 312 | 5 | 6 |
| `_probe` | 319 | 15 | 8 |
| `_reading_result` | 336 | 5 | 4 |
| `_read_account` | 343 | 14 | 4 |
| `snapshot` | 359 | 2 | 3 |
| `measure` | 363 | 5 | 4 |
| `consumption` | 370 | 16 | 12 |
| `check` | 388 | 7 | 2 |
| `_local_time` | 397 | 7 | 3 |
| `status` | 406 | 19 | 12 |
| `_keeps_reserve` | 427 | 5 | 7 |
| `choose` | 434 | 80 | 58 |
| `choose.allowed` | 470 | 2 | 5 |

### validation.py

| Fonction | L | N | C |
|---|---:|---:|---:|
| `context` | 12 | 39 | 20 |
| `related` | 53 | 22 | 14 |
| `preflight` | 77 | 23 | 14 |
| `preflight.execute` | 88 | 2 | 1 |
| `freeze` | 102 | 40 | 37 |
| `selected` | 144 | 19 | 20 |
| `selected.matches` | 146 | 2 | 2 |
| `selected.chosen` | 152 | 5 | 7 |
| `run` | 165 | 30 | 17 |
| `passed` | 197 | 2 | 2 |
| `build_graph` | 201 | 27 | 6 |
| `build_graph.stamp` | 209 | 4 | 2 |
| `graph_sources` | 230 | 6 | 4 |
| `graph_key` | 238 | 16 | 10 |

### windows_job.py

| Fonction | L | N | C |
|---|---:|---:|---:|
| `main` | 10 | 35 | 10 |
| `main.forward` | 24 | 11 | 4 |
| `main.parent_closed` | 39 | 3 | 2 |
