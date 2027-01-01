# Pilotage à distance depuis un iPhone

Étude du 01/01/2027. Rien n'est codé ni essayé sur le PC. Construction seulement après le moteur certifié (#26).

## En bref

- **Recommandation : Remote Control de Claude Code.** Il est inclus dans l'abonnement, et il permet déjà, d'après sa documentation, de lancer, suivre, arrêter, reprendre, répondre et être prévenu.
- **Première étape : un essai sans code** (lot 0). Il dira si quelque chose manque vraiment.
- **Première version, si l'essai le confirme** : trois petites commandes, pour qu'une mission ne dépende plus de la session qui l'a lancée, se retrouve sans son numéro et s'arrête proprement.
- **Pas de bot Telegram ni d'application web** pour l'instant.

## Ce qui est prouvé, ce qui est supposé

« Prouvé » veut dire lu dans le code ou dans une documentation officielle. Cela ne remplace pas un essai sur votre PC.

**Prouvé dans Orchestrator**

- Une mission tourne sur le PC, dans le programme qui l'a lancée. Le téléphone n'y participe pas.
- Si ce programme est fermé, les IA s'arrêtent avec lui. Le travail reste dans son dossier et `-Resume ID` continue. Seule la réponse en cours d'écriture est perdue.
- Reprendre demande le même objectif, mot pour mot, et la même politique (le fichier qui fixe ce que la mission a le droit de faire).
- Le moteur ne pose aucune question. Il s'arrête et dit pourquoi.
- Il manque une liste des missions, une commande d'arrêt et un message de fin. Rien ne redémarre seul après un redémarrage du PC.

**Prouvé dans les documentations**

- Remote Control montre sur l'iPhone une session qui tourne sur le PC. Le PC doit rester allumé et la session ouverte. Aucun port n'est ouvert sur le PC ([documentation](https://code.claude.com/docs/en/remote-control)).
- Il envoie une notification quand une longue tâche finit ou quand Claude attend une décision. C'est Claude qui juge du moment : ce n'est pas une garantie.
- Dans une session ouverte au terminal, une commande lancée en arrière-plan n'a pas de limite de durée ([documentation](https://code.claude.com/docs/en/tools-reference)).
- Après une veille ou une coupure, la session se reconnecte seule. Exception : le mode serveur (`claude remote-control`) s'arrête après environ dix minutes sans réseau.

**Supposé, à essayer au lot 0**

- Orchestrator, qui lance lui-même Claude, fonctionne quand il est démarré depuis une session Claude.
- Fermer la session arrête la mission. La documentation dit seulement que ses commandes ne sont pas relancées à la reprise.
- Le coût en quota d'une journée de pilotage. Il n'a pas été mesuré.

## Comparaison

| | Remote Control | Telegram | Application web intégrée |
|---|---|---|---|
| Ce que c'est | L'application Claude affiche la session du PC | Un bot transmet vos messages à une session Claude du PC | Un petit site servi par Orchestrator |
| Sécurité | Compte Claude, et appareils de confiance avec Face ID en option. La conversation est gardée chez Anthropic | Un intermédiaire de plus et une clé de bot à protéger. Les [discussions ordinaires](https://telegram.org/faq) ne sont pas chiffrées de bout en bout | Tout est à construire : connexion, droits, mises à jour. Accès privé possible par un outil comme [Tailscale](https://tailscale.com/docs/features/tailscale-serve) |
| Coût | Inclus dans l'abonnement ; les échanges consomment du quota | Le même quota, plus un bot à gérer | Aucun quota pour suivre, mais un vrai développement à entretenir |
| Complexité | Aucun code | Installer Bun et une extension. Fonction encore en [aperçu](https://code.claude.com/docs/en/channels) | La plus forte : serveur, pages, et notifications qui exigent [l'ajout à l'écran d'accueil](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados) |
| PC en veille | Rien n'avance ; reconnexion au réveil | Rien n'avance, session injoignable | Rien n'avance, site injoignable |
| PC redémarré | Session à rouvrir sur le PC | Session à rouvrir sur le PC | Site à relancer, sauf démarrage automatique à construire |
| Téléphone coupé | Mission intacte | Mission intacte | Mission intacte |
| Réseau du PC coupé | Reconnexion seule, sauf mode serveur | Messages non reçus | Site injoignable |

Aucune solution ne garde une mission en marche pendant la veille, un redémarrage ou une longue coupure du réseau du PC, car les IA elles-mêmes ont besoin d'Internet. Le bon objectif est donc de ne rien perdre et de reprendre.

Telegram n'enlève aucune de ces limites : il demande la même session ouverte. Une solution de secours existe chez OpenAI : l'application ChatGPT pilote aussi un [PC Windows](https://learn.chatgpt.com/docs/remote-connections). Ne pas entretenir les deux.

## Ce qui marche déjà, sans rien coder

À faire une fois sur le PC :

1. Dans les réglages d'alimentation de Windows, mettre la veille sur « Jamais » quand le PC est branché. Régler les heures d'activité de Windows Update pour éviter un redémarrage en pleine mission.
2. Dans le dossier du projet, ouvrir un terminal et lancer `claude --remote-control "Orchestrator"`. Accepter la confirmation. Ne pas utiliser `claude remote-control`, qui s'arrête après une longue coupure.
3. Dans cette session, taper `/config` et activer les deux notifications : « Push when Claude decides » et « Push when actions required ».
4. Sur l'iPhone, installer l'application Claude, se connecter au même compte et autoriser les notifications.
5. Dans les réglages du compte Claude, activer « Require trusted devices ».
6. Laisser le terminal ouvert. Verrouiller l'écran est possible ; fermer la fenêtre ne l'est pas.

Ensuite, depuis l'iPhone, onglet Code, ouvrir « Orchestrator » et écrire en français :

| Besoin | Message à envoyer |
|---|---|
| Lancer | « Lance Orchestrator en arrière-plan avec cet objectif : … Donne-moi le numéro de la mission et préviens-moi à la fin. » |
| Suivre | « Où en est la mission ? » (Claude lit `-Status ID`) |
| Arrêter | « Arrête la mission » |
| Reprendre | « Reprends la mission avec le même objectif » |
| Répondre | Le moteur s'arrête avec sa raison : donner la correction, puis demander la reprise |

**Deux règles de sécurité.** Garder les demandes d'autorisation de Claude actives, sans mode qui les contourne. Ne jamais accepter depuis le téléphone un changement de politique sans l'avoir lu : c'est elle qui protège le projet.

**Limite.** La politique fixe la branche et les fichiers. Depuis l'iPhone, on lance donc facilement une mission déjà préparée. Préparer une mission depuis une PR relève de la [V1.6](../README.md).

## Décisions

1. Un seul canal : Remote Control.
2. Le moteur reste local, sans serveur ni port ouvert.
3. Les commandes ajoutées servent aussi bien au clavier qu'à distance. Aucune ne dépend de Claude ou d'un téléphone.
4. La notification reste celle de l'application Claude. Orchestrator n'en construit pas.
5. Après un redémarrage du PC, la reprise est demandée par vous. La reprise automatique appartient à la V1.8.

## Lots

| Lot | Contenu | Preuve attendue |
|---|---|---|
| 0. Essai sans code | Une vraie petite mission pilotée par l'iPhone, avec votre accord. Mode avion pendant dix minutes, puis arrêt, reprise et notification. À part, sans mission payée : fermeture de la session | Un tableau « marche / ne marche pas » pour chacun des six besoins, et le quota consommé |
| 1. Mission indépendante | Un lancement détaché de la session, et `-Status` sans numéro qui liste les missions récentes. Piste la plus simple : le Planificateur de tâches de Windows | Fermer la session ne change rien à la mission ; un second lancement sur le même dépôt est refusé ; la liste ne montre aucun secret |
| 2. Arrêt propre | `-Stop ID`, nécessaire dès que la mission est détachée | Les IA sont arrêtées, le travail est gardé, `-Resume ID` reprend sans repayer une réponse enregistrée |

Les lots 1 et 2 forment la première version et se livrent ensemble. Leurs tests utilisent de fausses IA, sans consommer de quota.

**Arrêt possible après le lot 0.** Si laisser la session ouverte suffit en pratique, ne pas construire les lots 1 et 2.

## Risques

- **Téléphone volé.** Il donne accès à une session qui agit sur le PC. Réponse : appareils de confiance, code de l'iPhone, et « Log out of all devices » dans le compte Claude.
- **Quota partagé.** La session de pilotage puise dans le même abonnement que les missions. Réponse : demander l'état quand on en a besoin, sans surveillance continue.
- **Service extérieur.** Si Remote Control change ou tombe, la mission continue et les commandes restent utilisables sur le PC.
- **Mission détachée oubliée.** Réponse : la liste des missions et les limites d'appels existantes.

## Hors périmètre

- Bot Telegram, application web, serveur local, accès par Internet.
- Réveil du PC à distance et redémarrage automatique des missions.
- Lecture des PR et correction de la CI (V1.6), gestion de plusieurs projets (V1.7), interface unique (V2.0).

La PR #21, encore ouverte, prévoit un serveur local en V1.7. Cette étude n'en montre pas le besoin : attendre le résultat du lot 0 avant de la fusionner.
