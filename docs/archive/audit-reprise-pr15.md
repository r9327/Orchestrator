# Audit transversal indépendant et plan de reprise — PR #15

Date : 27 décembre 2026. Candidat audité : `a5ad4961820ee0efac1471b53ac3f17bd79817b7` (#15), référence #14 `8a67c02bae6d6d1589d18242859458a329f53b7f`. Ce document complète [le cahier des charges #15](roadmap/15-multi-window-quotas.md) et constitue le plan de reprise prioritaire. Les exigences de sécurité précédentes restent applicables. Il ne valide pas la V1.

## 1. Verdict et méthode

**CHANGES_REQUIRED.** La suite actuelle est verte mais plusieurs contrats fonctionnels ne sont pas respectés. Audit croisé indépendant par responsabilité (moteur/Git/MCP, quotas/identité, contrôleur/validation/capacités), confrontation aux feuilles de route #1–#15 et aux 24 constats historiques de #11, reproduction de cas limites avec fixtures locales sans appel IA, vérification des preuves GitHub et des mesures.

- 96 fichiers du candidat récupérés du GitHub tree et contrôlés individuellement par empreinte de blob Git ; exécution dans une copie locale reconstruite.
- Python 3.12 : **163/163 tests PASS en 38,228 s** ; compilation de src et scripts PASS. CI GitHub [52017679168](https://github.com/r9327/Orchestrator/actions/runs/52017679168) PASS sur Ubuntu et Windows pour le SHA de code audité. Les CLI et comptes des tests sont simulés. Pas de test authentifié Windows réalisé par cet audit ; aucun quota utilisateur consommé par les reproductions.
- Le verdict porte sur le SHA de code ci-dessus. L'ajout documentaire ne constitue ni une correction ni une nouvelle certification, ni une campagne CI finale.
- Les anomalies ci-dessous sont distinguées en défaut reproduit, défaut constaté par lecture du chemin de code, limite d'exploitation/proof gap ou amélioration mesurable. Les numéros de ligne se réfèrent au candidat exact, pas aux futures éditions.

### État par PR (mis à jour au lot 4)

Ce tableau prévaut sur les cases à cocher des feuilles de route, conservées comme historique.

| PR | Périmètre | État | Preuve ou limite |
|---|---|---|---|
| #1 | Import MIT et pont MCP | FAIT | Licence, attribution et outils historiques conservés (`ProtocolTests`). |
| #2 | Validation stricte | FAIT | Commandes imposées, verdict refusé si un test échoue (`AcceptanceTests`, `LaunchBudget`). |
| #3 | Windows, processus, annulation | FAIT en local | Arrêt des descendants testé sous Windows. Interruption d'une vraie IA : NOT_RUN. |
| #4 | Verrou Git, isolation | FAIT | `LockTests`, `Scope`. Essai réel : deux fichiers modifiés, aucun hors périmètre. Un worktree n'isole pas les processus. |
| #5 | Reprise, sessions, correction | PARTIEL | Correction réelle dans la même tâche PASS. Reprise après coupure : simulée seulement. |
| #6 | Quotas et secours | PARTIEL | Compteurs réels lus avant et après chaque appel. Bascule entre IA et reset : simulés seulement. |
| #7 | Validation générique, Graphify | FAIT en local | `Graph`, `CheckDependencies`, `ProjectTests`. Graphify reste facultatif, non exercé dans l'essai. |
| #8 | Boucle autonome, livraison, CI | PARTIEL | Commit local réel PASS. Push, PR et attente de CI par le pilote : simulés seulement. |
| #9 | Lanceur Windows, certification | PARTIEL | Vraies IA exercées sous Windows par `cli.py`. Le lanceur PowerShell n'est testé qu'en CI, avec des IA simulées. |
| #10 | Audit à sept axes | FAIT | Deux audits réels par une autre IA, dont un refus suivi d'une correction. La justesse du jugement n'est pas garantie. |
| #11 | Fiabilisation des 24 constats | FAIT en local | Points rouverts traités par A01 à A17, avec leurs tests. |
| #12 | ECC sélectif | REPORTÉ en V2 | Désactivé par défaut, listes conservées. Aucun travail dans ce lot. |
| #13 | Décodage unique | FAIT | Mutualisation conservée (`SimplificationTests`). |
| #14 | Route courte, simplification | PARTIEL | Route courte exercée en réel. Réduction nette du code non atteinte. |
| #15 | Quotas multi-fenêtres, modèles | PARTIEL | Réalisé et testé. Il manque les essais réels cités en section 8. |

#1–#8, #10 et #11 sont fusionnées. #9, #12, #13 et #14 sont fermées, leur contenu est dans #15.

### Suivi des corrections

DONE en local signifie : corrigé et testé avec des fournisseurs simulés. Aucune preuve native, aucune campagne CI finale.

| Constat | Statut | Test | Risque restant |
|---|---|---|---|
| A05 | DONE en local | `test_resume17.Interrupted` | Remarques limitées à 4 000 caractères |
| A06 | DONE en local | `test_lot2.LaunchBudget`, `test_lot3.Cancelled` | Un appel annulé avant le lancement du processus ne coûte rien. Un appel lancé puis annulé reste compté |
| A07 | DONE en local | `test_resume17.Recheck` | Attente automatique limitée à `quota_wait_seconds` (3 600 s). Claude exige toujours une confirmation après reset |
| A08 | DONE en local | `test_lot2.OutsideProof`, `test_lot3.SharedProof` | Même contrôle pour le contrôleur et le pont MCP. Une preuve invérifiable relance les contrôles locaux, sans appel IA. Limites : contenu de `PYTHONPATH` et des paquets de l'utilisateur non relevé, dépendance externe non citée et utilisée par un interpréteur Python reconnu non vue |
| A09 | DONE en local | `test_signals17.LongOutput` | Une ligne JSON de plus de 2 Mio est ignorée |
| A10 | DONE en local | `test_signals17.Order` | Sans date dans l'événement, un refus peut bloquer plus longtemps que nécessaire |
| A11 | DONE en local | `test_lot2.Graph` | Générateurs simulés. Sans `paths` sur Graphify, tout changement d'arbre relance la génération |
| A12 | DONE en local | `test_lot2.CheckDependencies` | Aucun connu |
| A13 | DONE en local | `test_lot2.Capabilities` | Seuls les exécutables (`tool:`) peuvent être prouvés. Un plugin, serveur MCP ou skill obligatoire bloque toujours |
| A14 | DONE en local | `test_lot2.Audit` | Le contrôle prouve que les références existent, pas que le jugement est vrai. Un audit imprécis est refusé et son appel reste dépensé |
| A15 | DONE en local | `test_resume17.Diagnostics`, `test_lot2.Scope`, `test_lot2.BatchBudget`, `test_lot3.NaturalScope` | Sans fichier cité, tout le `perimeter` approuvé est ouvert, jamais plus. Un périmètre large donne donc un droit d'écriture large |
| A17 | DONE en local | `test_signals17.Wording` | Un texte inconnu sans mot de limite reste classé `cli` |
| B01 | DONE en local | `test_signals17.Order.test_real_claude_event_gives_each_window_counter` | Forme relevée sur Claude Code 2.1.358 uniquement |

### Lot 3 : résultat par objectif

Tests ciblés avec fournisseurs simulés. Aucun appel IA, aucune CI. Lot 4 (A18, B06, certification) non commencé.

| Objectif | Statut | Résultat et test | Reste ou limite |
|---|---|---|---|
| A16, B02 | DONE en local | Contrôles de connexion par lot : 6 à 10 avant, 2 après. Un audit mal formé ne relance que l'audit, une fois par lancement, jamais le développement (`test_lot3.Technical`, `AuditRepair`) | La réparation d'un audit coûte un appel |
| B03, profils minimaux | PARTIAL | Codex : 73 199 → 52 883 caractères de contexte initial dans ce dépôt, et 18 → 7 outils, mesuré sur ce poste avec `codex debug prompt-input`, règles du dépôt conservées. Claude : réglages personnels, plugins, skills, MCP et agents non chargés d'après les options documentées (`test_lot3.Launch`) | Les serveurs MCP écrits directement dans `config.toml` de Codex restent chargés. Pour Claude, l'absence des extensions n'est pas prouvée : seul l'événement `init` d'un vrai appel le montrera. Ses compteurs sont enregistrés |
| B03, contexte | PARTIAL | Diff jusqu'à 12 000 caractères, fichiers modifiés et fichiers liés (Git ou graphe Graphify frais) fournis au relecteur (`test_lot3.AuditContext`) | Les messages d'Orchestrator grossissent d'environ 215 caractères sur le lot simulé. Le gain attendu, moins de lectures par le relecteur, est NOT_RUN |
| B04, §4 | DONE en local | Modèle et effort par phase, relus au routage et au lancement. High et plus refusés sans `efforts` dans la politique. Un modèle refusé cède la place à la seule alternative approuvée. Une escalade par constat si `escalate` est accordé, puis arrêt expliqué (`test_lot3.Models`, `Launch`) | Accès réel aux modèles NOT_RUN. Aucune CLI ne confirme l'effort appliqué : il est noté inconnu. Fable n'est jamais choisi seul |
| B05 | PARTIAL | Compteurs datés avant et après chaque appel, variation inconnue distincte de zéro. Développement refusé si le relecteur a moins de 5 points de marge. Un appel Claude qui signale un usage payant est arrêté et le fournisseur bloqué (`test_lot3.Launch`, `Reserve`) | La réserve vaut pour le contrôleur, pas pour un appel MCP direct. Un compteur Claude ancien ou absent ne prouve pas la marge. L'arrêt intervient après le signal : seul le réglage du compte empêche toute dépense |
| Route courte (#14) | DONE en local | Plan intégré jusqu'à 3 fichiers exacts avec critères, soit 2 appels au lieu de 3. Dossier, `complex`, plusieurs lots ou publication : plan séparé (`test_planning14`) | Avant ce lot, la limite était d'un fichier |
| Code mort et doublons (#13, #14) | PARTIAL | Retirés : `load_settings`, `TOOLS`, `ValidationExpired`, paramètre `refresh`, deuxième contrôle de preuve, lectures répétées de la politique et de la liste des commandes | Voir la taille ci-dessous |
| Réduction nette de complexité (#14) | NON RÉALISÉ | `src` : 4 232 → 4 642 lignes, 1 482 → 1 670 décisions depuis `20fce48` | Les fonctions demandées pèsent plus que les retraits. Fournisseurs historiques et protections conservés |
| 70–80 % de tokens en moins (#14) | NON RÉALISÉ | Aucune mesure native | À mesurer au lot 4 ou à abandonner |

Mesure des appels techniques : même script et mêmes fausses CLI sur `20fce48` et sur ce lot.

| Lot simulé | Appels IA | Contrôles de connexion | Lectures du compte Codex | Commandes Git |
|---|---:|---:|---:|---:|
| Court | 2 → 2 | 6 → 2 | 1 → 1 | 68 → 69 |
| Standard | 3 → 3 | 7 → 2 | 1 → 1 | 68 → 69 |
| Avec une correction | 4 → 4 | 10 → 2 | 1 → 1 | 87 → 87 |

Un lot long peut ajouter une lecture du compte Codex après un appel. La décision de routage suivante la réutilise.

### Décision de périmètre V1 (27 décembre 2026)

Cette décision de l'utilisateur prévaut sur les exigences historiques d'extensions de ce document. Le socle V1 est générique, fiable, simple et économique, avec les abonnements existants et sans supplément. ECC, les nouvelles intégrations de skills, plugins et MCP, et les agents spécialisés sont reportés en V2, après certification. ECC est donc désactivé par défaut (`"ecc": "off"`), son intégration reste disponible. Graphify reste facultatif et local. Le lot 4 couvre A18, B06 et la certification.

## 2. Constats à traiter dans #15

### P0 — Bloquants de fiabilité, indépendance et absence de dépenses imprévues

**A01 — FAIL : faux audit indépendant après changement du développeur.**  
`src/agent_orchestrator.py:1466–1468,1551–1553` conserve le worktree mais remplace `state.agent`. `src/controller.py:119–122,292–296,346–355` ne compare le relecteur qu'au dernier développeur. Cas : Codex écrit, quota atteint, Claude poursuit, Codex revient et peut être déclaré indépendant de Claude, même s'il a contribué au diff. Reproduction ciblée : `review_provider({"agent":"claude","authors":["codex","claude"]},{"availability":{"codex":"ready","claude":"ready"}},True)` renvoie Codex ; la propriété authors n'est pas consultée. Le suivi existant n'enregistre même pas l'ensemble des auteurs.  
Correction : lier au reçu de l'arbre la provenance conservatrice des fournisseurs qui ont effectivement modifié le lot, préserver sur correction/reprise, refuser une fausse indépendance. Si les deux ont contribué et aucun relecteur indépendant autorisé n'existe, conserver et bloquer la livraison indépendante, ou reprendre depuis un arbre dont la provenance a été réétablie par une stratégie explicitement autorisée. Un changement de modèle au sein d'un même fournisseur ne constitue pas un troisième agent indépendant. Test end-to-end refus + bascule + retour + audit ; migration d'anciens reçus sans prétendre une indépendance inconnue. Pas de troisième fournisseur imposé.

**A02 — FAIL local / PARTIAL natif : blocage Claude après reset sans chemin de reprise sûr.**  
`routing.py:150–164,180–197`, `cli.py:43–54`. La fenêtre rejetée subsiste malgré reset ; retry calculé seulement pour Codex ; Claude n'a pas de relevé hors génération disponible dans le code et son CLI bloqué ne peut produire de nouveau signal. Fixture confirmée : fenêtre seven_day observée à t=100, reset=200, vérifiée t=201 → ('quota', None, None, False). La prudence est justifiée, le blocage indéfini sans procédure ne l'est pas (prévu #6).  
Correction : si lecture native officielle disponible, l'utiliser sans appel génératif supplémentaire ; sinon signaler reset connu mais disponibilité non vérifiée, prévoir reprise opérateur explicite fondée sur une vérification réelle du compte/de la fenêtre et n'effaçant que les blocages concernés. N'inventer aucun compteur, ne réarmer ni sur login seul ni après simple délai, ne pas forcer de requête IA de sonde. Test cinq heures réinitialisées / semaine encore bloquée, reset inconnu, compte changé, reprise exacte.

**A03 — PARTIAL / condition d'exploitation : zéro achat et zéro débordement à garantir.**  
`routing.py:20–51,172–205` exige déclaration opérateur et refuse marqueurs API, mais sur lecture native Codex en échec sans refus antérieur retourne ready après authentification. Fixture confirmée : _probe avec prévol ready, aucune fenêtre et read_codex RuntimeError, check retourne ('ready', None). `quota_sources.py:75–87,280` traite les crédits rapportés, vérifier que les paramètres de lecture ne masquent aucun signal pertinent. Les limitations de l'interface actuelle ne démontrent pas des dépenses effectives ; elles empêchent une garantie absolue par logiciel seul.  
Correction : contrat abonnement strict par défaut pour le contrôleur, vérifier réglages réels extra usage/recharge/crédits et mode de compte côté fournisseur, refuser mode payé ou preuve contraire, ne jamais passer à API/credits/Fast/Ultrafast implicitement, distinguer disponibilité quota UNKNOWN et preuve de facturation UNKNOWN. Si la sécurité de facturation ne peut pas être établie, bloquer ou demander confirmation opérateur documentée du réglage officiel (pas de lecture de secrets ni endpoint privé). Identifier sorties, tests et limites natives séparément ; aucune infrastructure de dépenses. Les fournisseurs historiques MCP restent disponibles seulement via leurs configurations explicitement autorisées, pas en secours automatique du contrôleur.

**A04 — FAIL local : compteur Claude contradictoire à 100 % considéré ready.**  
`quota_sources.py:148–153` transforme allowed + utilization=1 en unknown, puis `routing.py:154–164` ne bloque que rejected ; la route renvoie ('ready', None, 100, False). Faire respecter la distinction UNKNOWN/READY et empêcher un lancement lorsque le dernier signal applicable est contradictoire à 100 %. Ne pas assimiler toute donnée absente à un refus systématique : route de secours prudente selon politique et preuve de facturation. Tester à 0 %, 100 %, nulle, warning, refus, et changement de fenêtre.

### P1 — Défauts reproductibles ou de continuité à corriger avant livraison

**A05 — FAIL : findings d'audit perdus au redémarrage.**  
`controller.py:143–152,327,357–359,373–374`. Les findings précis ne sont pas inclus dans le reçu, uniquement detail en RAM et feedback « Inspect stored audit evidence ». Arrêt/quota entre audit FAIL et correction : prompt de reprise perd les corrections actionnables. Stocker un résumé borné et sûr des défauts dans l'état existant, le transmettre à la reprise au même budget/sur même arbre, sans réclamer la transcription complète, sans refaire l'audit rouge pour le relire. Test audit rouge → interruption → reprise → correction.

**A06 — FAIL : le pont MCP consomme des slots d'appel sans IA lancée.**  
`agent_orchestrator.py:1113,1548–1549,1678` réserve avant la porte `execute:1048–1059` qui refuse quota/auth/annulation. Le contrôleur utilise reserve=True à la porte réelle ; les routes MCP contournent cette mutualisation et peuvent épuiser le budget par refus. Unifier prévol, réservation et lancement ; préserver atomicité des consultations de groupe et limite de concurrence, distinguer tentative technique échouée avant lancement d'un appel réellement parti, ne pas rembourser fictivement une génération lancée. Tests consultation/recherche/implémentation, refus 126/130, budgets et course entre processus.

**A07 — FAIL : attente automatique Codex abandonnée au reset lorsque la cadence interdit encore une lecture.**  
`routing.py:155–160,182–184`, `quota_state.py:174–187`. Reproduction : reset t=100, dernier claim t=95, cadence minimale 30 s, _windows à t=100 → quota sans échéance et zéro lecture native ; contrôleur bloque alors qu'un relevé à t=125 est possible. Programmer prochaine vérification technique bornée distincte du reset, sans verrou Git, en tenant compte du temps restant autorisé ; pas de réveil immédiat en boucle, aucun lancement IA sans revalidation. Tester relance après reset et interruptions.

**A08 — FAIL de contrat de preuve : entrées hors Git pas vérifiées sur toutes les reprises.**  
`agent_orchestrator.py:1320–1338,1357–1367`, `controller.py:106–114`. validation_key désactive réutilisation si fichiers ignorés, mais preuves du contrôleur/review/intégration reposent principalement sur arbre et stat des exécutables/environnement. Une dépendance ignorée, venv, script externe approuvé ou graphe peut changer sans changer l'arbre ni variables. Garantir que la preuve couvre précisément les entrées pertinentes : empreinte déterministe de celles autorisées lorsque fiable, sinon revalidation locale conservatrice avant réemploi. Ne pas scanner toute la machine, pas de secrets, ne pas refaire les IA si les preuves restent valides. Test altération d'une entrée externe/ignorée après validation, restauration et reprise.

**A09 — FAIL reproduit : événements quota/session perdus lorsque sortie volumineuse.**  
`agent_orchestrator.py:981–1022,1067–1079,1305–1313`. Ring buffer conserve la fin (2 MiB), puis le décodage des quotas, du résultat et des sessions est fait sur cette fin. Fixture : rate_limit_event Claude warning semaine 95 %, plus de 2 MiB de stdout, résultat success → exit 0 mais aucun événement quota décodé. Même risque thread.started Codex et session Claude si interruption avant result (init non lu). Corriger collecte des événements essentiels au fil du flux avec une mémoire bornée et décodage mutualisé (#13), sans stockage brut, préserver identifiant réellement observé, dernières fenêtres, comptes et statut terminal. Tester flux volumineux, lignes partielles/malformées, annulation, timeout, résultats et compteurs, décodage unique.

**A10 — FAIL : ordre temporel des événements et refus terminal.**  
`routing.py:103–116`, `quota_state.py:123–141`. Les événements tamponnés d'un appel ont tous le même timestamp début ; une succession rejected puis allowed sur la même fenêtre conserve rejected, même si une récupération explicitement valide survient. En concurrence un snapshot pris après début peut masquer un refus terminal ultérieur du CLI. Reproduction SQLite isolée : rejected puis allowed même fenêtre/même timestamp, rejet persistant. Utiliser horodatage fournisseur documenté ou ordre intra-flux fiable, sans prétendre connaître l'ordre de deux flux en cas d'incertitude ; conserver refus terminal prudent, seule preuve affirmative valide de portée correspondante peut lever. Tester ordre inverse, snapshots concurrents, changement compte, 5 h/semaine indépendantes.

**A11 — FAIL reproduit : ancien graphe Graphify peut être déclaré frais.**  
`validation.py:49–62,154–168`. Une ancienne graph.json non vide avec nodes + check de génération no-op sur nouvel arbre → preflight PASS et graph_key calculée contre le nouvel arbre, sans preuve source. Reproduction avec graphe factice et commande python -c pass. Associer graphe à l'arbre/entrées pertinentes et au succès du générateur approuvé, ne pas attribuer ancien graphe au nouvel arbre sans preuve ; relancer uniquement si pertinent et requis. Si outil non capable de fournir preuve, NOT_RUN/UNVERIFIED ou fallback approuvé. Graphify reste facultatif sauf profil. Test graphe ancien, no-op, changement hors périmètre, absence et cache valide.

**A12 — FAIL reproduit : sélection des checks cible ignore dépendances.**  
`validation.py:100–115,118–128`. A cible a.py, B cible b.py et needs A ; lot b.py sélectionne B uniquement → B NOT_RUN malgré profil syntaxiquement valide. Fermer transitivement la sélection des dépendances autorisées dans l'ordre existant, sans exécuter des checks non pertinents ; valider compatibilité des stages et cas impossible avant édition. Test dépendance directe/transitive, optionnelle, échec et changement de configuration.

**A13 — FAIL / NOT_RUN : capacité requise pas revérifiée pour relecteur effectif.**  
`controller.py:40–42,127–137,347–356`. Manifeste du plan et capacités du couple initial, mais relecteur peut être choisi à nouveau après changement de rôle et ne subit pas le contrôle requis au moment de l'audit. Vérifier capacités requises du fournisseur effectivement appelé dans le worktree réel (plan/dev/audit/correction), blocage ou alternative autorisée ; un nom configuré n'est pas une capacité exécutée. Garder inventaire compact, réutiliser résultat uniquement avec fraîcheur identique. Pour MCP/skill/plugin natifs, test témoin autorisé et observation ; pas d'activation implicite, pas de copie des configurations, pas d'intégration ECC complète. Corriger le filtrage par rôle avant d'appeler une IA.

**A14 — PARTIAL : preuve des sept axes trop facilement satisfaite par du texte générique.**  
`controller.py:75–96,135–152`. valid_observations vérifie les axes, longueur et diversité, mais sept phrases distinctes sans fichier/check sont acceptées (fixture locale avec « Unverified generic placeholder » + numéro → True). Ce garde-fou structurel n'établit pas la vérité des observations. Exiger référence concrète au fichier/check/arbre, distinguer PASS/FAIL/NOT_RUN réellement étayé, rattacher identité réelle du relecteur au reçu et à la provenance (§A01), maintenir une seule revue consolidée. Contrôles déterministes de références et de reçus quand possibles, ne pas transformer une validation de format en prétention de vérifier chaque jugement sémantique. Les critères non démontrés bloquants empêchent PASS ; tests reçu générique, incomplet, autre arbre, relecteur non indépendant.

**A15 — PARTIAL : prompt unique, budget multi-lots et diagnostics.**  
`cli.py:56–77,105–123`, `controller.py:36–67,306–324,417–438`, guide Windows. Un prompt seul fonctionne après installation **dans un périmètre exact déjà préapprouvé** ; nouvelles tâches qui dépassent ce périmètre nécessitent approbation. Ne pas promettre une liberté universelle. Prévoir une sélection déterministe des chemins à l'intérieur d'un périmètre de confiance plus large explicitement approuvé, puis fixer critères et contrôles sans permission implicite ; si trop risqué, conserver le refus et afficher l'action exacte. Budget global par task_id par défaut 4 : parcours complet + correction + réaudit peut en demander 5 ; plusieurs lots demandent davantage. Réserver assez pour la validation/audit avant action irréversible, signaler le plafond et mécanisme de configuration existant (ne pas augmenter ni changer task_id automatiquement). Certains RuntimeError/ValueError deviennent un message générique « Check local policy, CLI and Git state » ; produire un motif précis et sûr, phase sauvegardée et commande de reprise. Test deux prompts différents même profil, lot hors périmètre, correction/multi-lots, audit indisponible, diagnostic expurgé.

### P2 — Qualité, robustesse et optimisation mesurée, sans refonte

**A16 — PARTIAL : complexité et vérifications redondantes.** `routing.py:176,243`, `agent_orchestrator.py:1052` : auth native interrogée au routage puis à execute ; collecteur quota peut ne pas être rafraîchi après plan long avant l'étape suivante. Mettre en commun le relevé technique frais dans le chemin existant et revalider seulement à la frontière utile en tenant compte de changements externes et de l'identité ; aucun cache persistant supplémentaire. Conserver garde-fous facturation et quota à la porte. Mesurer I/O, appels techniques, lectures et CPU ; si impossible de supprimer une lecture sans risque, justifier. Ne pas sacrifier l'audit.

**A17 — FAIL/robustesse : classificatie des signaux nouveaux ou ambigus.** `routing.py:61–65` ne reconnaît pas « You've hit your usage limit. » comme quota (fixture : cli). `quota_sources.py:75–79` attribue tout rateLimitReachedType inconnu à billing : risque d'un blocage permanent mal classé. Traiter les refus texte reconnus sans refaire du parsing mélangeant résultat utilisateur et erreur fournisseur ; type inconnu explicite, refus prudent si nécessaire, pas de faux motif facturation ni échéance inventée. Tests anciens CLI/versions et champs nouveaux.

**A18 — PARTIAL : documentation, CI comparatif et preuves natives.** `.github/workflows/ci.yml:38` exécute le comparatif selon le nom de branche #12/#14 mais pas #15 ; les résultats #15 sont un comparatif local sur 3 répétitions, CPU/RSS du contrôleur sans descendants. La CI #15 teste Python et lanceur simulé Windows, elle ne valide pas cette comparaison ni les quotas réels. Aligner la campagne finale sur les scénarios #15 utiles (sans multiplier le nombre de CI), vérifier exact SHA, résultats natifs séparés ; ne pas gonfler les tests ni prétendre une réduction de tokens sur données caractères. Mettre à jour README, guide Windows, architecture et configuration : rôles/politique de modèles §4, limites de reprise, paramètres approuvés, véritable installation et conditions de compte. Les feuilles de route historiques ne sont pas des preuves et les anciennes cases non cochées ne prouvent pas à elles seules une absence de code. La PR #15 ne doit plus se présenter comme un cahier des charges seul.

## 3. Architecture, performance et maintenabilité (verdict sept axes)

- Objectif : PARTIAL ; contrôleur déterministe réel, simulation fonctionnelle, mais bugs A01–A15 et natif non certifié.
- Conformité : PARTIAL ; pas de nouveau framework ni API, mais absence de preuve facturation/quotas et indépendance.
- Régressions : FAIL ciblé ; cas ci-dessus à rendre reproductibles en tests qui échouent avant correction. Ne pas réécrire les protections Git, tests et points d'entrée historiques.
- Code mort : aucun bloc majeur prouvé comme supprimable par le seul nombre de lignes ; distinguer migrations, interfaces MCP et fournisseurs historiques réellement consommés. Nettoyer branches devenues inaccessibles seulement avec preuve de parité.
- Doublons : mutualisation locale #13 à conserver ; authentification/réservations/contrôles de preuves à réconcilier ; pas de deuxième base/routeur/moteur de tests.
- Complexité : #14 2 695 lignes opérationnelles, 923 décisions AST → #15 3 525 lignes, 1 226 décisions (+830 lignes, +30,8 % ; +303 décisions, +32,8 %). Diff net : quota_sources +311, quota_state +187, routing +161, controller +94, agent_orchestrator +57, cli +2 et windows_job +18. Les 498 lignes liées au protocole et à la persistance ont une responsabilité légitime. Les conserver si nécessaires ; supprimer redondances concrètes, éviter de déplacer le couplage vers de nouvelles façades. Mesurer avec le même comptage #14/#15 ; ne pas imposer une diminution arbitraire au détriment de la sécurité.
- Performances : aucun gain global #15 établi. Médiane simulation lot simple 709 → 775 ms, CPU 143 → 170 ms, RSS contrôleur 21 092 → 21 488 Kio ; correction 1 026 → 1 292 ms, CPU 205 → 267 ; 2 commandes Git de plus par tentative ; même nombre d'appels et de caractères. Les plages se chevauchent, mesures 3 répétitions et sans descendants. Déterminer si les contrôles ajoutés justifient le coût ; tester gain sur les appels refusés évités, les reprises et la réduction des I/O. #13 point fort ciblé ; #14 une économie d'appel sur lot borné et 46 % de caractères transmis, pas 46 % de tokens. Objectif historique 70–80 % à démontrer ou réviser sur preuves, jamais à annoncer sans mesure native.

## 4. Politique de modèles et d'effort — priorité quota / qualité / zéro dépense supplémentaire

**Nouvelle exigence utilisateur, à implémenter dans #15.** Les abonnements existants exclusivement, vitesse Standard. Python orchestre et exécute la logique déterministe ; pas d'appel IA pour piloter des scripts, classer les risques simples, suivre un quota, valider Git, lancer des tests, CI ou Graphify non génératif. Une lecture ciblée de contexte par scripts d'abord ; IA seulement si réellement nécessaire.

| Phase | Préférence par défaut | Escalade exceptionnelle, uniquement si autorisée/disponible |
|---|---|---|
| Prévol, collecte quota, statut, commandes, Git, Graphify, tests, CI, comptabilité | Python/scripts approuvés | Jamais IA pour la seule exécution déterministe |
| Sélection/analyse de contexte et petites synthèses | GPT-6.2 Sol Low si Python ne suffit pas | Sol Medium si ambigu |
| Planification et orchestration raisonnée d'un lot complexe | GPT-6.2 Sol Medium | Astra vérifié Low puis Medium pour difficulté concrète ; ne pas imposer de plan distinct pour route courte |
| Développement courant | Claude Sonnet 5.6 Medium | Opus 5.6 Medium si difficulté réelle ; correction simple Sonnet Low |
| Développement complexe | Claude Opus 5.6 Medium | Effort supérieur seulement après échec motivé et autorisé ; alternative Codex Sol Medium selon quota, sans perte de contexte |
| Audit courant / régression / code mort | GPT-6.2 Sol Medium | Astra 6.3 Low si accessible dans abonnement ; Medium si justifié |
| Audit critique / architecture / quota / Git | GPT-6.3 Astra Low ou Medium si accessible | Sol High en secours si justifié et autorisé, pas High systématique |
| Audit global exceptionnel indépendant | Claude Fable 5.2 Low puis Medium si réellement nécessaire et supporté | High uniquement pour difficulté non résolue, explicitement autorisé ; pas d'audit Fable à chaque PR. Si Claude a développé, choisir un GPT indépendant ou humain autorisé ; Fable n'est pas un relecteur indépendant de Sonnet/Opus pour le même diff. |

Disponibilité et tarifs indicatifs des éditeurs (27/12/2026) : [GPT-6.2 Sol/Astra](https://openai.com/index/introducing-gpt-6-2-astra-sol/), [GPT-6 usages inclus](https://help.openai.com/en/articles/20001275-agentic-tools-in-chatgpt), [tarifs crédits OpenAI](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business), [Sonnet/Opus 5.6](https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6), [Fable 5.2](https://www.anthropic.com/claude/fable), [réglage modèle/effort Claude Code](https://code.claude.com/docs/en/agent-view). Les tarifs API ne sont pas des mesures du quota d'abonnement. Aucun achat ni API demandé. Les noms et niveaux ci-dessus sont un profil de préférence, **pas** des capacités constatées sur le poste, ni une obligation d'inscrire en dur des identifiants mouvants. Si un modèle/effort est absent ou incompatible, rester sur une alternative approuvée ou bloquer ; aucune substitution silencieuse. Sol Medium et Sonnet Medium constituent le binôme normal. Fable est exceptionnel, Low ou Medium en premier. Éviter les modèles lourds pour répétitions, tests et vérifications mécaniques.

Exigences d'implémentation minimales :
1. Réutiliser les profils/configuration existants (bridge.load_config, agent_model, cli_command, policy et routing.choose). Actuellement la config sépare seulement research/implement et le contrôleur ne transmet pas de profil spécifique aux étapes ; effort et vitesse ne sont pas pilotés par défaut. Ajouter un contrat mince par phase : modèle/alias, effort autorisé, fournisseur, vitesse Standard, alternatives autorisées et déclencheur d'escalade. Pas de nouveau moteur de classification, pas d'IA qui choisit son prix ou son modèle.
2. Choisir la paire disponible avec marge sur fenêtres 5h/jour/semaine/modèle et réserve pour audit indépendant, à partir de mesures fraîches. Résoudre le modèle réellement utilisé au routage ET à la porte execute, y compris si profil nommé ou changement de rôle. Les enveloppes distinctes d'un même fournisseur ne sont pas interchangeables ; ne pas additionner des fenêtres partagées. Ne pas permuter si continuité du même modèle/session et marge comparable. Aucune montée High/XHigh/Max/Ultracode/fast/ultrafast automatique sans autorisation et justification.
3. Conserver un plan court + dev dans un seul appel pour lot borné lorsque critères approuvés et audit indépendant possible (2 appels). Lot complexe : plan + dev + audit (3 appels). Corrections ciblées avec session/état réel et contexte inchangé, réaudit nécessaire après changement. Aucun appel de contrôle en double, aucun nouveau task_id pour éviter plafond, aucun sous-agent génératif caché. Réserve de budget pour l'audit obligatoire ; pas de livraison faute de quota.
4. Si l'audit ou test échoue, traiter la cause précise, pas de relance lourde par défaut. Approche Low/Medium avant High ; escalade autorisée une seule fois par constat si nécessaire et compatible avec marge/politique, puis blocage expliqué plutôt que boucle coûteuse. Ne pas changer automatiquement d'effort/modèle au milieu d'une écriture.
5. Les paramètres CLI réellement supportés par versions installées doivent être vérifiés ; produire un statut clair requested/applied/unknown pour modèle, effort et vitesse sans lire credentials ; journaliser seulement métadonnées et compteurs natifs disponibles, phase, raison de sélection/escalade, marge d'audit, appels techniques/génératifs, reprise et preuve du résultat. Identité/approbation est source de vérité, pas le texte émis par l'agent. Statistiques séparées par modèle et fournisseur : pas de calcul artificiel de quota ni somme trompeuse de tokens cachés. Ne pas confondre nombre d'appels d'agent, appels techniques et consommation d'abonnement.
6. Mesurer sur le même lot et la même qualité : route courte/complexe/correction, direct vs orchestré, Sol Medium vs alternative, Sonnet/Opus, si disponible Astra/Fable, coût en quota natif observé avant/après, tokens réellement rapportés, temps et qualité. Ne pas organiser une campagne consommant volontairement tout le quota ou imposant tous les modèles : fixtures pour la totalité de la matrice, échantillon natif minimal approuvé pour preuve, signaler NOT_RUN si impossible. Aucun gain garanti, aucune tarification API extrapolée en quota d'abonnement.

Tests spécifiques : résolution des paramètres par phase, alias inconnu, effort unsupported, absence de modèle, autorisation refusée, quota spécifique d'un modèle alors qu'un autre est disponible, maintien du relecteur indépendant après changements, fenêtre partagée et fallback inter-fournisseur, budget interne suffisant, simplicité à deux appels, pas de génération pour sondes, aucune montée en coût implicite, absence de frais supplémentaires selon réglages réellement attestés.

## 5. Ordre de reprise et critères de clôture (Claude)

### Lot 1 — Corrections de sécurité et continuité
A01–A10 (indépendance, zéro paiement, multi-fenêtres, reprise, preuves et budget). Priorité aux reproductions réelles avec Git/SQLite et fausses CLI, puis corrections de cause racine. Enregistrer des critères/résultats, ne pas lancer de CI intermédiaire globale. Préserver migrations et anciens comptes sans faux PASS.

### Lot 2 — Exécution, validation et audit
A11–A15, A17 : Graphify fiable/facultatif, dépendances de checks, capacités réelles du relecteur, audit sept axes et provenance, promesse de prompt unique cadrée, diagnostics et budget. Rejouer uniquement les tests pertinents pendant le développement. Maintenir une preuve de l'arbre, règles, sessions, permissions et vérification Git. Ne pas supprimer tests pour obtenir du vert.

### Lot 3 — Modèles et économie de quota
Développer §4, traiter A16/A18 avec instrumentation existante et mesures avant/après. Pas de nouvelle infrastructure, API, GUI, ordonnanceur, système de crédits ni dépendance ; conserver l'architecture local-first, interfaces historiques autorisées et ECC trois checklists. Préserver intégralement les garanties existantes. Si une évolution dépasse le périmètre ou dépend d'un fournisseur inaccessible, laisser un blocage exact et la solution la plus mince possible, pas de faux DONE.

### Lot 4 — Recette finale
- Rejouer suite complète et compilation, vérifier diff/proof Git. Les 163 tests d'origine doivent toujours passer (ou adaptations justifiées), plus les régressions directes ci-dessus. Tester états concurrency, redémarrage, ancien profil/base, refus, stale proof, changements de compte, absence d'outil, sécurité de facturation et interruption. Dépôts jetables Python + non-Python + stack inconnue.
- Une seule campagne CI finale Ubuntu/Windows sur le **SHA de code livré** ; vérifier exact SHA et jobs, section comparatif utile. Aucune fusion automatique, aucune modification de main ou d'Atlas. Ne pas prendre une CI simulée ou un audit générique pour une validation native. L'audit technique indépendant final à sept axes doit être fait après correction et sur l'arbre exact, avec preuve concrète par axe.
- Recette native Windows autorisée avec les deux CLI connectées aux abonnements sans API/extra usage ; prévol statut, versions, modèle/effort effectivement appliqués, quotas 5 h/jour/semaine/modèles si exposés, récupération après quota (ne pas épuiser artificiellement), changement de rôle, reprise, preuve d'audit indépendante, capacités MCP/skill témoins, interruption réelle, livraison d'une PR jetable, mesure CPU/RAM du processus et descendants, comparaison tokens/qualité/quotas réels. Graphify seulement si requis. Aucun secret, pas de test sur Atlas réel sans autorisation.
- Si une lecture/recette est impossible : PARTIAL/BLOCKED/UNKNOWN/NOT_RUN avec raison et condition de résolution. La V1 reste non certifiée ; ne pas attribuer PASS natif au moindre test avec fournisseur simulé.
- Tenir le tableau de suivi en temps réel : identifiant A01–A18 et §4, DONE/PARTIAL/FAIL/NOT_RUN/BLOCKED, fichier et test, résultat, risque restant. Les défauts critiques doivent être traités ou explicitement bloquants. Remplacer les statuts historiques devenus obsolètes ; pas de compte-rendu redondant.
- Restituer code réellement modifié, tests, métriques avant/après au même périmètre, audit avec sept verdicts, résultats natifs séparés, SHA, limitations. Push uniquement branche #15, aucun commit intermédiaire inutile, aucune fusion. En cas de défaut/complexité non résolu, le signaler au moment de sa découverte et ne jamais revendiquer une livraison terminée.

## 6. Prompt de reprise

Reprends la PR #15 de r9327/Orchestrator depuis son HEAD GitHub, lis AGENTS.md, ce rapport et les roadmaps pertinentes intégralement. Tu disposes des constats et des fixtures à reproduire : travaille sur leurs causes racines, pas sur les anciens rapports verts. Traite les lots 1–3 de manière autonome et intelligente, en parallélisant seulement les travaux indépendants, puis valide selon le lot 4. Applique une politique économique de modèles/effort, zéro crédit payant, pas de refonte ni de dépendance supplémentaire. Maintiens un verdict exact par constat et par critère, ne masque aucun écart, et poursuis les travaux réalisables jusqu'à un vrai blocage. Une seule CI finale sur le commit livré et audit indépendant. Ne touche ni main ni Atlas. Ne fusionne pas.


## 7. Contre-audit de l'essai réel du 27 décembre 2026 — pièces JSON et logs

Source : six rapports JSON et six journaux transmis par le propriétaire (trois lots Python, chacun en Claude direct et en Orchestrator). Les résultats ci-dessous sont recalculés à partir des reçus, et non déduits d'une CI verte. Les logs bruts, identifiants de session et chemins locaux ne sont pas publiés. Le code de la branche #15 a aussi été relu sur les points de mesure et de quota.

| Mesure | Claude direct | Orchestrator |
|---|---:|---:|
| Tests visibles/cachés PASS et périmètre respecté | 3/3 | 3/3 |
| Appels IA | 3 | 12 (5 Claude, 7 Codex) |
| Durée cumulée | 56,9 s | 497,4 s (×8,74) |
| Tokens Claude (cache inclus) | 717 926 | 1 442 730 (×2,01) |
| Tokens Codex (cache inclus une seule fois) | 0 | 903 861 |
| Total brut de tokens | 717 926 | 2 346 591 (×3,27) |
| Revue indépendante déclarée | Non | 3/3 |

Le calcul de `scripts/essai_reel.py:summary` distingue correctement les compteurs d'entrée Codex (cache déjà inclus) et Claude (cache séparé). Ces tokens ne sont pas des points de quota, ni une facture. Les lots sont minuscules, un seul essai par modalité, et le contrôle de qualité n'est pas équivalent (pas de revue indépendante côté direct). Aucune revendication d'économie de quota ni conclusion sur gros projet ne peut en être déduite.

### Constats complémentaires à traiter avant certification

- **B01 — CRITIQUE — quota Claude incomplet, démontré par événement natif.** Les événements `rate_limit_event.rate_limit_info` contiennent `unifiedWindows.five_hour` et `unifiedWindows.seven_day`, chacune avec `utilization`, `resetsAt`, `status` ; le compteur cinq heures observé va de 17 % à 24 %, l'hebdomadaire est à 3 % dans les logs directs. Orchestrator n'affiche que `five_hour`, et `used/remaining=null`. Cause confirmée dans `src/quota_sources.py:claude_event` (~L126–153) : seul `utilization` au premier niveau est lu, jamais `unifiedWindows`. Corriger le parseur existant, préserver les fenêtres indépendantes et leurs resets, gérer les conflits conservativement, le refus même sans compteur, les observations périmées et le statut inconnu. Fixture minimale anonymisée avec deux fenêtres et overage désactivé ; tests multi-fenêtres, saturation, reset et événements dans le désordre. Ne pas inventer de quota quotidien si absent.
- **B02 — ÉLEVÉ — reprise coûteuse.** Lots 1 et 2 : 2 appels de développement chacun malgré `acceptance_status=passed` dès le premier ; le lot 1 est explicitement bloqué sur « Incomplete or inconsistent technical audit » avant reprise, et les deux passent par `failed`. Ne pas relancer l'implémentation pour un reçu d'audit invalide ou incomplet sans défaut de code identifié ; conserver le travail validé, distinguer défaut concret, preuve incomplète et erreur de protocole ; relancer uniquement l'étape nécessaire, avec le diff et les preuves, budget borné. Le contenu exact des critiques n'est pas présent dans les fichiers fournis : ne pas présumer que toutes les reprises étaient injustifiées.
- **B03 — ÉLEVÉ — contexte surdimensionné.** Les trois logs directs Claude indiquent 375 outils, 34 serveurs MCP, 173 skills, 18 plugins et 10 agents déclarés ; Opus 5.6 et vitesse standard, aucun sous-agent lancé. Les lectures du cache Claude sont 560 224 tokens en direct et 1 261 965 via Orchestrator, écritures 152 460/168 239 ; sorties 5 216/12 476. Codex consomme 893 068 entrées, dont 799 334 en cache, 10 793 sorties et 340,6 s sur sept appels. Le contexte exact et le modèle d'Orchestrator ne sont pas exposés ; ne pas attribuer arbitrairement tout le surcoût aux plugins. Charger uniquement capacités/outils nécessaires par tâche, via réglages natifs compatibles, sans désinstaller les outils globaux de l'utilisateur ni casser ECC ; mesurer avant/après. Réutiliser instructions et contexte minimal (diff, fichiers et règles pertinents), éviter relecture et duplication. Pas de nouveau framework.
- **B04 — ÉLEVÉ — sélection économique non vérifiable.** Claude direct a utilisé Opus 5.6 ; aucun des six rapports ne prouve effort de raisonnement, et les rapports orchestrés ne listent pas les modèles réellement utilisés. Le troisième lot fait une planification Codex distincte puis développement et revue, pour une petite tâche à deux fichiers. Appliquer §4 sur les capacités effectivement disponibles : Python déterministe d'abord ; un développeur et planification intégrée sur tâche simple ; medium/low par défaut, montée justifiée uniquement ; audit indépendant global sur livrable/risque, ciblé après correctif, jamais contourné si requis. Enregistrer modèle/effort demandés et constatés, mode vitesse, rôle/étape, motif et fallback ; UNKNOWN si non exposé. Pas d'appel IA pour décider systématiquement du routage simple.
- **B05 — ÉLEVÉ — vraie mesure de quota et facturation non démontrées.** Codex : snapshots observés primaire 0 → 1 → 3 %, secondaire 4 → 4 → 5 % ; le lot 3 réutilise un snapshot daté de la fin du lot 2, ce qui empêche d'attribuer le delta par lot. Claude direct : événements 17→19 %, 20→21 %, 23→24 % (les premiers événements ne sont pas forcément des mesures avant appel), hebdomadaire 3 %. Les événements directs indiquent `overageStatus=rejected`, `isUsingOverage=false`, `apiKeySource=none` ; le rapport orchestré ne présente pas la même preuve. Le coût USD de référence affiché par Claude n'est pas une facture. Capturer avant/après chaque lot avec fraîcheur/horodatage, fenêtre et modèle si exposés, distinguer delta inconnu et zéro, et conserver les preuves de mode abonnement sans surcoût ; blocage si impossibilité de garantir la politique. Réutiliser les lectures natives sans multiplier inutilement les probes (A16).
- **B06 — ÉLEVÉ — benchmark non comparable en qualité.** Comparer (1) un développeur direct, (2) direct + mêmes contrôles et même revue indépendante, (3) Orchestrator économique, chacun sur mêmes tâches, mêmes modèles/efforts et mêmes conditions cache/configuration, plusieurs répétitions raisonnables selon quota. Ajouter un lot représentatif de plusieurs modifications liées, sans utiliser Atlas réel sans autorisation. Mesurer par étape temps, appels, tokens non cachés/cache/écritures/sortie, fenêtres de quota réelles, qualité cachée, régressions et anomalies de revue détectées, et résultat exact du contrôle de périmètre (incluant commits éventuels). Tracer les échecs et reprises, y compris les appels directs interrompus/repris. Ne jamais présenter le nombre de tokens comme équivalent de quota, ni imposer d'économie chiffrée non vérifiée. Les reports orchestrés portent `checks=[]` : distinguer tests du harnais après livraison et contrôles réellement réalisés avant intégration.

**Verdict : NON CERTIFIÉ sur le critère économie de quota.** L'orchestrateur termine les trois cas avec revue indépendante déclarée, mais aucun gain d'économie démontré. B01–B06 complètent et précisent A01–A18, sans créer une nouvelle PR ni dupliquer les mécanismes. Priorité B01/B02/B04, puis B03/B05/B06 ; préserver les protections et l'audit indépendant final, simplifier plutôt qu'ajouter des couches. Ne pas fusionner avant preuve proportionnée et verdict explicite sur tous les écarts. 

## 8. Lot 4 : résultats

### Corrections

- **B03** : les serveurs MCP personnels de Codex sont coupés pour chaque appel, sans toucher à la configuration. Limite : ceux du `.codex/config.toml` d'un dépôt restent chargés.
- **B05, réserve** : les 5 points gardés portent sur le modèle prévu pour l'audit.
- **Substitution** : un appel Claude est arrêté si un autre modèle que celui approuvé répond. Codex n'indique pas le modèle qui a répondu, donc une substitution y serait invisible.
- **A18** : l'étape de CI liée aux branches fermées #12 et #14 est retirée.
- **Preuve de test transmise au relecteur** : défaut trouvé par le premier essai réel, détaillé ci-dessous.

### Essai réel (Windows, 27 décembre 2026, lot 3 : deux fichiers)

Claude Sonnet 5.6 développe, GPT-6.2 Sol Medium relit. Côté Claude : 0 serveur MCP, 0 skill, 7 modules intégrés à la CLI.

| Mesure | Essai 1, avant correction | Essai 2, après correction | Claude seul, même modèle |
|---|---:|---:|---:|
| Livraison | Bloquée, travail conservé | Commit local | Fichiers modifiés |
| Tests cachés | PASS sur la copie de travail | PASS | PASS |
| Appels IA | 6 (plafond) | 4 | 1 |
| Durée | 208,8 s | 141,0 s | 19,7 s |
| Tokens Claude, cache inclus | 212 217 | 178 687 | 130 588 |
| Tokens Codex, cache inclus | 263 173 | 179 859 | 0 |
| CPU | 50,3 s | 34,5 s | 2,7 s |
| RAM maximale | 298 Mio | 260 Mio | 345 Mio |
| Relecture par une autre IA | 3 refus | Oui, PASS | Non |

Essai 1 : le relecteur recevait seulement « python.exe, code 0 », et son bac à sable ne peut pas lancer Python. Il refusait donc un code correct. Il reçoit maintenant la commande approuvée et l'indication que l'Orchestrator l'a exécutée. Il peut toujours refuser.

Essai 2 : le premier audit a demandé la prise en charge de durées de plus de 4 300 chiffres. La demande suit le texte de l'objectif à la lettre, mais elle a coûté deux appels.

Essai 3 (lot 1, un arrondi dans un fichier) : **bloqué au plafond de 6 appels**, 226,7 s, 183 274 tokens Claude et 307 228 Codex. Les tests visibles passaient dès le premier jet et la copie de travail finale passe les tests cachés. Le relecteur a signalé à chaque tour un nouveau cas extrême, comme un taux de `1E-100000000`. La consigne d'audit fixe maintenant un seuil : un critère non respecté dans un usage plausible, une régression, une faille ou une perte de données bloquent ; une limite purement théorique est signalée sans bloquer. Ce seuil n'a pas suffi.

Essai 4 (même lot, avec ce seuil) : livré avec les tests cachés PASS et une revue indépendante, mais au sixième et dernier appel, en 242,5 s, avec 169 726 tokens Claude et 258 663 Codex. La consigne disait que les entrées extérieures sont hostiles : le relecteur a donc exigé des protections que l'objectif ne demandait pas. Le code livré compte 50 lignes ajoutées pour corriger un arrondi. La consigne lie maintenant un refus à un critère approuvé, une règle, un test ou un appelant du dépôt, ou à un risque concret.

Essai 5 (lot 2, un export CSV, avec la consigne actuelle) : livré en **2 appels** et 67,9 s, tests cachés PASS, revue indépendante PASS au premier audit, 73 753 tokens Claude et 79 878 Codex. Le même lot avait demandé 4 appels et 159,4 s le matin, avec 480 549 et 283 808 tokens et d'autres réglages. C'est un seul essai. Il ne montre pas que le relecteur refuse encore un vrai défaut avec cette consigne plus souple. Aucun des cinq essais n'a été interrompu puis repris.

**Économie : non démontrée.** Sur ce petit lot, l'Orchestrator utilise 4 fois plus d'appels, 2,7 fois plus de tokens et 7 fois plus de temps que Claude seul. Il apporte en échange une relecture indépendante, un périmètre imposé et une reprise. Les points de quota sont arrondis à l'unité : ils bougent de 0 à 2 points par appel et ne permettent pas de comparaison fine.

Par rapport à l'essai du matin sur le même lot, un appel Claude passe de 406 971 à environ 89 000 tokens et un appel Codex d'environ 111 000 à 90 000. Le réglage du modèle a changé en même temps : le gain ne peut pas être attribué au seul profil minimal.

### Dépenses

Codex : aucun crédit, solde nul, usage inclus autorisé (lecture du compte). Claude : `overageStatus=rejected`, `org_level_disabled`, `isUsingOverage=false`, `apiKeySource=none` dans les journaux de l'essai 2. L'opérateur a confirmé les deux réglages avant chaque lancement.

### Audit indépendant du code

GPT-6.2 Sol Medium a relu la PR en lecture seule (`47bdd5a`, 27 décembre 2026, un appel, 157 s). Verdict : FAIL, 7 remarques. Toutes ont été vérifiées dans le code puis corrigées. Six tests les couvrent et échouent sur l'ancien code.

| Remarque | Correction |
|---|---|
| Un appel Codex pouvait partir pendant qu'un autre processus lisait encore le compte | Une lecture non terminée n'autorise rien |
| Un modèle sans effort défini perdait le choix de sa phase | Le modèle vérifié est toujours celui lancé |
| Un hook Git pouvait laisser un commit local non approuvé | Le commit est annulé, les fichiers restent, rien n'est publié |
| Une reprise juste avant le commit ne revérifiait pas les entrées des tests | Les tests sont relancés sans appel IA |
| Un contrôle fait avant le travail était présenté comme preuve finale | Il est séparé et ne compte plus comme preuve |
| La consigne d'audit oubliait les interfaces publiques | Elles sont ajoutées aux motifs de refus |
| L'inventaire des capacités était calculé deux fois | Une seule fois |

Ces corrections n'ont pas été relues par une autre IA ni rejouées dans un essai réel.

### Non démontré

- Reprise après une vraie coupure, bascule réelle entre IA, retour après un vrai reset.
- Push, PR et CI pilotés par l'Orchestrator sur un vrai dépôt distant.
- Trois livraisons réelles réussies sur cinq essais, dont une seule avec la consigne d'audit actuelle, sur de petits lots. Rien n'est prouvé pour un gros projet.
- Réduction nette du code : `src` compte 4 764 lignes, contre 4 232 avant le lot 3.

## 9. Lots S0 à S3 : résultats

Suite de l'[audit structurel](audit-structurel-v1.md). Référence mesurée : `354ae3d`. Les essais réels, tous lancés par l'opérateur, sont plus bas.

### S0, sécurité : terminé en local

Cinq nouveaux tests échouent sur l'ancien code et passent sur le nouveau.

| Point | Correction |
|---|---|
| S0.1 | Des compteurs Codex sans réponse explicite sur les crédits n'autorisent plus rien (`billing_unverified`) |
| S0.2 | Un ancien reçu sans provenance n'autorise plus une nouvelle livraison. Une livraison déjà faite reste lisible |
| S0.3 | Une fenêtre Claude pleine reste bloquée après son reset tant qu'aucune preuve plus récente n'existe |

### S1, moteur : terminé, cible de taille non atteinte

| Point | Correction |
|---|---|
| S1.1 | `run_batch` passe de 127 à environ 59 lignes, `implement_locked` de 219 à environ 156 |
| S1.2 | Une lecture d'état ne prend plus de verrou et ne crée plus de table |
| S1.3 | Une consultation lance exactement le modèle admis |
| S1.4 | Le profil est revérifié à la frontière de lancement, plus à chaque étape interne |
| S1.5 | Les paquets Python sont listés une fois par exécutable et par observation, sans réutilisation entre deux contrôles |
| S1.6 | Un seul chemin de tests locaux pour la CLI, le MCP et la reprise. Une revalidation seule ne construit plus de contexte IA |
| S1.7 | Sous Windows, plus de processus Python intermédiaire par commande. Windows arrête la commande si l'Orchestrator est tué |

### S2, appels et contexte : terminé en simulation

| Point | Résultat |
|---|---|
| S2.1 | Une demande sans chemin mais qui nomme un fichier ou une fonction est située par Git, sans IA. Trois fichiers au plus, sinon plan séparé. Les droits d'écriture ne changent pas |
| S2.2 | Les règles des fichiers situés sont envoyées en entier. Les autres règles du périmètre sont nommées, avec l'ordre de les lire avant de modifier. Le relecteur reçoit celles des fichiers réellement modifiés |
| S2.3 à S2.5 | Comportements déjà présents et couverts, conservés |
| S2.6 | Aucun autre code mort confirmé. `cleanup_task`, ECC et les anciennes tables sont conservés |

### Mesures

`scripts/benchmark.py`, Windows, IA simulées, deux passages alternés, médianes. Pour les quatre scénarios de l'audit et le plan séparé :

| Scénario | Durée ms | CPU ms | RSS Kio | Commandes Git | Appels | Caractères |
|---|---:|---:|---:|---:|---:|---:|
| 1 fichier | 13136 → 3396 | 992 → 617 | 34576 → 32184 | 70 → 46 | 2 → 2 | 10852 → 10874 |
| 2 fichiers | 13462 → 3500 | 1602 → 734 | 34392 → 32392 | 70 → 46 | 2 → 2 | 11300 → 11323 |
| Correction | 16073 → 4733 | 1289 → 906 | 35104 → 32086 | 88 → 59 | 3 → 3 | 11406 → 11428 |
| Relance livrée | 14780 → 3894 | 1094 → 618 | 34512 → 32278 | 82 → 51 | 2 → 2 | 10852 → 10874 |
| Plan séparé | 12800 → 3142 | 1024 → 570 | 34918 → 32186 | 70 → 46 | 3 → 3 | 18727 → 18749 |

Demande naturelle qui nomme une fonction, dans un dépôt avec six règles imbriquées : 3 → 2 appels et 21693 → 4894 caractères. Demande qui ne situe rien : 3 appels et 21687 → 21726 caractères, sans gain.

Les 22 caractères de plus par audit viennent du champ `rules`. Le gain de durée est local et propre à Windows : le temps de réponse des IA n'en dépend pas. Les caractères ne se convertissent pas en quota.

| Code `src` | Référence | Maintenant |
|---|---:|---:|
| Lignes | 4764 | 4657 |
| Fonctions | 244 | 266 |
| Décisions | 1714 | 1664 |

La cible indicative de 4232 lignes n'est pas atteinte. S1 seul descend à 4594 lignes, puis S2 ajoute 55 lignes. Le reste porte les quotas par fenêtre, les reçus, la reprise et les interfaces publiques MCP. Descendre plus bas demanderait d'en retirer.

### Suppressions justifiées

- Processus intermédiaire de `windows_job.py` : remplacé par un objet de tâche Windows créé avant le démarrage de la commande.
- `counter_text` et `group_line` : mises en forme en double, regroupées dans le rapport d'usage.
- Validations internes du même profil : la frontière de lancement et la CLI les font toujours.
- Second chemin de tests locaux : remplacé par `run_checks`.

### Scénarios simulés

| Scénario | Test |
|---|---|
| Succès, puis reprise sans nouvel appel | `test_controller` : `correct_then_resume` |
| Échec de tests | `red_repeated`, `correct_then_resume` |
| Refus par le relecteur | `red_audit_requires_new_validation` |
| Audit mal formé | `test_lot3` : `only_the_audit_runs_again` |
| Interruption et remarques conservées | `test_resume17` : `findings_survive_an_interruption_without_a_second_audit` |
| Une IA sans quota | `test_controller` : `quota`. `test_planning14` : `inline_reviewer_quota_preserves_work_until_independent_resume` |
| Deux IA sans quota, reset connu ou incertain | `automatic_quota_wait_is_bounded_and_unlocked`, `unknown_or_out_of_budget_reset_preserves_task` |
| Fenêtres 5 h et semaine | `test_quota_state`, `test_signals17` : `real_claude_event_gives_each_window_counter` |
| Reset sans preuve | `test_routing` : `full_claude_window_needs_evidence_after_its_reset` |
| Environnement modifié | `changed_validation_environment_revalidates_saved_tree_before_audit` |
| Écriture hors périmètre | `test_lot2` : `edit_outside_the_named_file_is_refused` |
| Ancien reçu | `old_receipt_without_provenance_never_authorizes_a_new_delivery` |
| Annulation | `test_lot2` : `cancelled_group_costs_nothing`. `test_lot3` : `Cancelled` |
| Arrêt brutal de l'Orchestrator | `test_simplification` : `command_dies_with_a_killed_orchestrator` |
| Publication simulée | `publish`, `ci_failure_does_not_trigger_second_push`, `remote_moved_before_push` |
| Aucune dépense | `test_routing`, `test_quota_sources`, `paid_usage_stops_the_running_call` |
| Demande naturelle sans chemin | `test_lot3` : `a_precise_request_without_a_path_needs_two_calls` |

### Essais réels du défaut volontaire (27 décembre 2026)

**Premier essai (`6ecfc85`) : détecté, non livré.**

Développeur simulé par le script, relecteur réel GPT-6.2 Sol Medium. Trois appels réels, 126 s d'audit, 195 131 tokens d'entrée dont 153 074 en cache, 4 493 de sortie. Fenêtre Codex de 5 h : 24 % à 29 %.

| Audit | Code | Résultat |
|---|---|---|
| 1 | Refus des valeurs négatives oublié | FAIL : l'oubli est signalé, plus un second point sur la précision des décimaux |
| 2 | Oubli corrigé, second point non traité | FAIL sur ce second point |
| 3 | Code identique à l'audit 2 | FAIL. Dernier appel du plafond, rien n'est livré |

- **Démontré** : le relecteur a vu une erreur volontaire que les tests visibles ne voyaient pas, et le code refusé n'a pas été livré. C'est un seul cas, simple.
- **Défaut du moteur, corrigé** : l'audit 3 portait sur un code déjà refusé. Une correction qui ne change rien arrête maintenant le lot, sans nouvel audit. La reprise relance une correction.
- **Défaut du script, corrigé** : sa correction était figée et ne pouvait pas traiter une seconde remarque. Le défaut porte maintenant sur l'export CSV du lot 2.
- **Limite** : le second point ne se produit que si l'appelant réduit la précision des décimaux. L'audit reste donc strict sur ce type de calcul. La consigne n'a pas été assouplie.

**Second essai (`f0e1830`) : détecté, puis corrigé et livré.** Deux appels Codex réels, 115 s au total, tests cachés PASS, commit local, aucun fichier hors périmètre. Entrée 326 506 tokens dont 273 994 en cache, sortie 3 385. Fenêtre Codex de 5 h : 30 % à 32 %.

- L'audit 1 signale l'erreur volontaire : le mot `None` écrit au lieu d'une cellule vide. Il ajoute une remarque fausse sur le retour chariot, que Python met déjà entre guillemets (vérifié en 3.13 et 3.15).
- L'audit 2 abandonne cette remarque et accepte. Les tests cachés confirment.
- L'arrêt sur correction sans effet n'a pas servi ici : il reste vérifié en simulation seulement.
- Le développeur était simulé. La correction par une vraie IA après un refus n'est pas démontrée par cet essai.

### Essais réels de lots complets (27 décembre 2026, moteur `f0e1830`)

Claude Sonnet 5.6 développe, GPT-6.2 Sol Medium relit. Un seul essai par ligne.

| Mesure | Lot 2, Orchestrator | Lot 2, Claude seul | Lot 3, Orchestrator |
|---|---:|---:|---:|
| Tests cachés | PASS | PASS | PASS |
| Fichiers hors périmètre | 0 | 0 | 0 |
| Appels IA | 2 | 1 | 2 |
| Durée | 59,3 s | 13,3 s | 43,9 s |
| Dont travail local | 5,0 s | 0,3 s | 2,8 s |
| Tokens Claude, cache inclus | 94 259 | 71 224 | 113 156 |
| Tokens Codex, cache inclus | 66 055 | 0 | 39 452 |
| CPU | 11,1 s | 1,4 s | 7,2 s |
| Relecture indépendante | PASS | Non | PASS |

- **Lot 3** : 4 appels et 141,0 s à l'essai 2 de la section 8, 2 appels et 43,9 s ici. La consigne d'audit et le code ont changé entre les deux, et le modèle peut répondre autrement : le gain n'est pas attribuable à une seule cause.
- **Économie non démontrée** : sur le lot 2, l'Orchestrator prend 4,5 fois plus de temps et 2,3 fois plus de tokens que Claude seul, pour le même résultat aux tests cachés. Il ajoute une relecture indépendante. L'essentiel de l'écart est l'appel de relecture (38,0 s).
- **Quota** : 0 à 1 point par appel, trop arrondi pour comparer.
- **Lot 3, second passage** : livré en 2 appels et 58,7 s, tests cachés PASS, 92 497 tokens Claude et 69 416 Codex.

### Essai réel de reprise après coupure (27 décembre 2026, `2659397`)

Lot 3 avec `--coupure` : le script tue l'Orchestrator cinq secondes après le lancement de la relecture, puis reprend la même tâche.

| Contrôle | Résultat |
|---|---|
| Code demandé à Claude | 1 fois |
| Appels lancés | 3 : développement, relecture coupée, relecture complète |
| Budget | L'appel coupé reste compté |
| Livraison | Commit local, tests cachés PASS, relecture indépendante PASS, 0 fichier hors périmètre |
| Durée | 65,1 s, coupure et reprise comprises |
| Processus restants | Aucun |

Tokens : 111 615 Claude et 97 054 Codex, sans la relecture coupée, dont la consommation est inconnue. Un seul essai, avec une coupure pendant la relecture. Une coupure pendant l'écriture du code reste vérifiée en simulation seulement.

### Protocole réel

Les points 1 à 3 ont été exécutés, résultats ci-dessus. Le point 4 ne l'a pas été. Chaque commande demande de confirmer les réglages de facturation, sauf `preparer`, `verifier` et `bilan`, qui n'appellent aucune IA. Le dossier doit être neuf. Plafond : 6 appels par lot.

```powershell
$essai = "D:\claude\orchestrator-essai-s3"
python scripts/essai_reel.py --dossier $essai preparer
python scripts/essai_reel.py --dossier $essai verifier
python scripts/essai_reel.py --dossier $essai defaut
python scripts/essai_reel.py --dossier $essai lancer --lot 2 --mode deux
python scripts/essai_reel.py --dossier $essai lancer --lot 3 --coupure
python scripts/essai_reel.py --dossier $essai bilan
```

1. **Défaut volontaire** (`defaut`). Le script écrit lui-même un code qui passe les tests visibles mais oublie un critère. Seul le relecteur est réel : 2 appels si le défaut est vu. Réussite : `DETECTE`, puis livraison de la version corrigée.
2. **Lot normal** (lot 2). Orchestrator, puis Claude seul avec le même modèle et les mêmes tests cachés. Attendu : 2 appels contre 1.
3. **Reprise** (lot 3). Le script tue l'Orchestrator pendant la relecture, puis reprend la même tâche. Réussite : `reprise réussie`, 3 appels lancés, code demandé une fois, tests cachés réussis. Si le lot 3 est déjà fait, lancer d'abord `preparer --recommencer 3`.
4. **Bascule entre IA**. Seulement si une vraie limite se présente. Ne pas vider un quota exprès.

Comparer les appels, la durée, les tokens séparés, les fenêtres avant et après et les tests cachés, échecs compris. Le défaut volontaire est un cas unique et simple : le réussir ne mesure pas la qualité générale de l'audit.

### Contre-audit indépendant de `8f9d318`

[Rapport de GPT](https://github.com/r9327/Orchestrator/pull/15#issuecomment-8129655905) : deux régressions du lot S1, corrigées. Chaque test échoue sur `8f9d318`.

| Constat | Correction | Test |
|---|---|---|
| F01 : une revalidation interrompue bloquait la reprise si l'environnement revenait à l'état initial | Seule une validation encore valide est réutilisée. Sinon les tests locaux sont relancés, sans appel IA de développement | `test_controller` : `interrupted_revalidation_resumes_when_the_environment_is_back` |
| F02 : le verrou visait l'ancien dépôt après `git worktree repair` | Le chemin n'est plus gardé en mémoire pour un worktree lié | `test_lock` : `lock_follows_a_repaired_worktree` |

Ces deux corrections ont été validées depuis.

### Non démontré

- Bascule réelle entre IA, retour après un vrai reset, livraison par l'Orchestrator sur une PR distante.
- Correction par une vraie IA après un refus : vue aux essais 2 et 4 de la section 8, pas depuis S0.
- Coupure réelle pendant l'écriture du code.
- Gros projet, publication, lots multiples et demandes sans chemin avec de vraies IA.
- Économie face à Claude seul. Les deux comparaisons réelles sont défavorables.
- Codex n'indique pas quel modèle a répondu.

## 10. Métrologie et comparatif

Les faits réels ci-dessous viennent des journaux du 27 décembre 2026.

### Ce que les anciens essais démontrent

| Fait | Preuve |
|---|---|
| La relecture domine la durée | 37,4 s sur 58,0 s au lot 3, contre 15,6 s de développement et environ 5 s de travail local |
| Chaque étape de Claude renvoie son contexte | 7 étapes, premier contexte de 16 701 tokens |
| Le comparatif défavorisait Claude seul | 3 refus de permission sur la commande de test, qu'il avait pourtant reçue |
| Claude donne ses tokens de raisonnement | 431 dans le journal, affichés « inconnu » par un défaut de lecture |
| Git fait presque tout le travail local | 46 commandes, 2,9 s sur 3,1 s, sur un lot simulé |

Hypothèse : le relecteur Codex a fait environ 6 allers-retours pour lire de très petits fichiers. Codex n'expose pas ses étapes.

### Ce qui change

- **Mesures** : chaque appel garde sa durée, son premier signe, la taille de la demande, les étapes, les outils utilisés et les fichiers lus ou relus. Chaque exécution garde ses opérations locales, son CPU et sa mémoire. Ni contenu, ni chemin. Une valeur absente reste UNKNOWN.
- **Bilan** : phases, opérations locales et recommandations, calculés sans IA. Chaque recommandation donne cause, preuve, priorité, gain, risque et action.
- **Relecture** : les petits fichiers sont fournis d'emblée, pour éviter des allers-retours.
- **`light_audit`** : relecture à effort bas des petits changements ordinaires. Désactivée par défaut.
- **Comparatif** : quatre stratégies, dont Claude et Codex avec la même relecture mais sans Orchestrator. Claude seul peut maintenant lancer ses tests.

### Avant et après, IA simulées, Windows

| Mesure | `e78c4d0` | Maintenant |
|---|---:|---:|
| Durée locale, médiane de 3, lot simple | 3 077 ms | 3 017 ms |
| Durée locale, médiane de 3, lot complexe | 3 219 ms | 3 006 ms |
| Commandes Git / appels | 46 / 2 | 46 / 2 |
| Caractères transmis, lot simple | 10 874 | 11 080 |
| Mémoire maximale, médiane, lot simple | 35,4 Mio | 36,6 Mio |
| `src` : lignes / fonctions / décisions | 4 657 / 266 / 1 664 | 4 929 / 285 / 1 732 |

Les écarts de durée sont dans le bruit. La simulation ne montre aucun gain : la relecture reçoit un peu plus de texte pour faire moins d'étapes. Le moteur a grossi de 272 lignes.

### Essai réel des quatre stratégies (27 décembre 2026, `6b45a61`)

8 appels réels. Lot 3, même dépôt de départ, mêmes tests cachés, Sonnet 5.6 Medium et Sol. Aucune correction, aucune relance.

| Stratégie | Relecture | Appels | Durée | Tokens Claude | Tokens Codex | CPU | Tests cachés |
|---|---|---:|---:|---:|---:|---:|---|
| Claude seul | Aucune | 1 | 15,5 s | 88 769 | 0 | 2,8 s | PASS |
| Codex seul | Aucune | 1 | 74,6 s | 0 | 144 538 | 41,9 s | PASS |
| Claude et Codex sans Orchestrator | Sol Low | 2 | 29,8 s | 127 788 | 12 219 | 3,7 s | PASS |
| Orchestrator | Sol Low | 2 | 38,2 s | 134 631 | 24 469 | 7,0 s | PASS |

- **Surcoût d'Orchestrator : 8,4 s.** Environ 3 s de travail local (4,8 s contre 1,8 s), surtout Git. Le reste vient des appels IA, dont la durée varie d'un passage à l'autre.
- **Face à Claude seul** : 2,5 fois plus long, avec un appel de plus pour la relecture.
- **Relecture** : 15,4 s et 24 469 tokens Codex, contre 37,4 s et 82 175 au passage précédent. L'effort et les fichiers fournis ont changé ensemble : la part de chacun est inconnue. Codex a lancé une commande, et aucune dans la stratégie sans Orchestrator.
- **Quota** : Codex passe de 60 à 63 % sur tout l'essai. La fenêtre de 5 h de Claude reste à 12 %. L'arrondi ne permet pas de départager les stratégies.
- **Code livré** : 17 lignes ajoutées et 4 décisions pour les trois stratégies où Claude développe, 20 et 5 pour Codex.

**Défaut volontaire à effort bas : détecté, mais pas livré.** Low a vu que `None` était mal écrit. Il a aussi affirmé à tort que `\r` n'était pas protégé. La relecture Medium de la version corrigée l'a ensuite refusée pour un défaut de CPython 3.11.8, alors que le projet tourne sous 3.15, où la sortie est correcte. Le plafond de 4 appels a arrêté le lot, sans rien livrer. La consigne demande maintenant de juger avec les versions qui ont lancé les tests. Cette correction n'est vérifiée qu'en simulation.

### Contre-audit de `c1c7e2f`

| Constat | Correction | Test, en échec sur `c1c7e2f` |
|---|---|---|
| F03 : un fichier non suivi ou un lien pouvait être envoyé au relecteur | Seuls les fichiers ordinaires de l'arbre validé et les règles approuvées sont envoyés | `untracked_and_linked_files_are_never_sent` |
| F04 : un résultat raté pouvait entrer dans la comparaison | Il faut une livraison, des tests réussis, le périmètre respecté et une relecture par l'autre IA | `overhead_needs_the_same_roles_and_two_deliveries` |
| F05 : le relecteur devait juger selon une version qu'il ne connaissait pas | La version de l'interpréteur accompagne chaque test. UNKNOWN pour un autre programme, jamais lancé pour le demander | `evidence_names_the_version_that_ran_the_tests` |

### Reproduire l'essai

```powershell
python scripts/essai_reel.py --dossier D:\claude\orchestrator-comparatif-v2 comparer
```

Dans un dossier neuf. Au plus 14 appels : 4 pour le défaut volontaire, 1 pour chaque IA seule, 4 pour chaque stratégie avec relecture. Environ 8 si rien n'est refusé. Relancer la commande reprend les stratégies non terminées, avec de nouveaux appels.

### Limites du comparatif

- Un seul passage sur un petit lot ne prouve pas une économie.
- Les stratégies passent dans un ordre fixe, Orchestrator en dernier : il peut profiter du cache des précédentes.
- Les quotas sont arrondis au point. Les tokens ne mesurent pas le quota.
- La stratégie sans Orchestrator est enchaînée par le script : elle ne compte pas le temps d'une personne.
- Codex n'indique ni le modèle qui a répondu, ni ses étapes, ni les fichiers lus.
