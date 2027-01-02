# Serveur local et interface iPhone

Cahier validé par le mainteneur le 01/01/2027. Unique cahier du pilotage à distance. Rien n'est codé ni essayé. Construction seulement après la fusion de la #26, puis lot par lot.

## En bref

- **Un seul moteur et un seul état.** Le terminal, le serveur et l'interface sont trois façons de commander le même moteur.
- **Le serveur est facultatif.** Sans lui, tout fonctionne comme aujourd'hui.
- **L'interface est une page web** servie par Orchestrator et ajoutée à l'écran d'accueil de l'iPhone. Pas d'application App Store.
- **Rien n'est ouvert sur Internet.** L'iPhone passe par un réseau privé, avec un appareil autorisé.

Place dans le plan :

| Étape | Contenu | Cahier |
|---|---|---|
| 1 | Stabiliser et optimiser le moteur | #26, puis les décisions de la V1.3 |
| 2 | Serveur local Windows | Celui-ci |
| 3 | Interface iPhone | Celui-ci |
| 4 | Automatisation des PR | [V1.6](v1.6-automatisation-github.md) |
| 5 | Interface graphique complète, V2.0 | À écrire le moment venu. Elle étend la même page |

## Règle d'architecture

Le serveur appelle le moteur, jamais l'inverse. Il ne fait que cinq choses : vérifier qui demande, lancer la commande existante, transmettre un ordre, lire l'état, envoyer une alerte.

| Sujet | Seul responsable |
|---|---|
| Plan, développement, contrôles, audit, budget, quota, livraison | Le moteur |
| État, historique, mesures | La base locale actuelle |
| Droits d'un projet | La politique approuvée sur le PC |
| Connexion des appareils, démarrage avec Windows, alertes | Le serveur |
| Affichage | La page |

Un besoin commun, comme la liste ou la suspension, s'ajoute au moteur et sert d'abord au terminal. Si le serveur ou la page doit recopier une décision du moteur, le lot est refusé.

**Dépendances.** Le moteur n'en a aucune et n'en gagne aucune. Le serveur commence avec Python seul et la page sans framework. Le petit serveur web de Python [n'est pas prévu pour un usage public](https://docs.python.org/3.12/library/security_warnings.html) : il n'écoute donc que sur le PC, derrière le réseau privé. Une dépendance n'entre que si un essai montre qu'elle est nécessaire.

## Ce que le moteur fait déjà, ce qui manque

Lu dans le code, pas essayé pour cet usage.

| Besoin | Aujourd'hui | À ajouter |
|---|---|---|
| Pas de double exécution | Un verrou par mission et un par dépôt, libérés si le programme meurt | Rien |
| Ne pas repayer un appel | Une réponse finie est enregistrée et réutilisée. Le budget survit aux reprises | Rien |
| Quota | Attente automatique, six heures au plus par lancement | Le serveur relance à l'heure prévue |
| Reprise | `-Resume ID` avec le même objectif. Seule son empreinte est gardée | Enregistrer l'objectif, sur le PC seulement |
| Historique | État et coût de chaque appel | La liste et la date des missions |
| Journaux | Étapes affichées dans le terminal, non conservées | Conserver ces étapes courtes |
| Quotas, tokens, statistiques | Déjà enregistrés | Les afficher, sans nouveau calcul |
| Arrêt | Fermer le programme | Ordres « suspendre » et « arrêter » |
| Questions des IA | Aucune : la mission s'arrête avec une raison | Voir « Répondre » |

**Limite à accepter.** Si le PC tombe pendant qu'une IA écrit, cet appel est perdu et sera refait. Aucun programme ne peut récupérer une réponse jamais reçue. Il compte dans le budget.

## Étape 2 : le serveur

- **Installation.** Une commande l'active, une autre le retire. Rien n'est installé d'office.
- **Démarrage.** Le Planificateur de tâches le lance à l'ouverture de la session Windows, et le relance s'il tombe.
- **Missions.** Chacune tourne dans son propre programme, avec la commande existante. Si le serveur tombe, la mission continue.
- **Reprise.** Au démarrage, il reprend les missions coupées par un crash, un redémarrage ou le réseau. Il laisse celles que vous avez suspendues ou arrêtées, et celles qui attendent une réponse.
- **Arrêt voulu du serveur.** Il refuse les nouvelles demandes, suspend proprement la mission, puis la reprend au démarrage suivant.
- **Pas de boucle.** Après deux reprises sans progrès, il s'arrête et vous prévient.
- **Une mission à la fois** au début. Les autres demandes attendent leur tour, sans doublon.
- **Veille.** Il [empêche la veille automatique](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setthreadexecutionstate) seulement pendant une mission. Fermer le capot l'emporte toujours.
- **Mise à jour.** Elle attend la fin de la mission en cours.

| Coupure | Effet attendu |
|---|---|
| iPhone éteint ou sans réseau | Aucun |
| Internet coupé sur le PC | Les IA distantes s'arrêtent ; reprise au retour. Terminal et état restent utilisables |
| PC en veille | Pause, puis reprise au réveil |
| PC redémarré | Reprise après l'ouverture de la session |

## Déploiement cible : mini-serveur Lenovo (homelab)

Décision du 02/01/2027 : utiliser le petit PC Lenovo du mainteneur comme hôte dédié, disponible 24 h/24, indépendamment du PC principal. L'objectif est de centraliser le développement, les automatisations et les services personnels ; ce choix d'hébergement ne modifie ni le moteur, ni l'ordre des versions, ni la prise en charge exclusive de Windows par Orchestrator.

### Inventaire préalable et choix de l'hôte

Le modèle exact, le processeur, le stockage et la quantité de RAM ne sont pas encore connus ; DDR5 et 8 ou 16 Go sont indiqués par le mainteneur, à confirmer. Relever le modèle Lenovo, CPU et nombre de coeurs/threads, virtualisation matérielle, RAM installée/maximale et emplacements libres, SSD et état SMART, réseau Ethernet, consommation au repos, état du refroidissement, compatibilité Windows et licence. Sauvegarder les données existantes avant toute réinstallation ; aucun achat ni effacement sans décision du mainteneur.

| Configuration constatée | Orientation, à valider par mesure |
|---|---|
| 8 Go | Windows natif et Orchestrator en priorité ; éviter la coexistence de plusieurs VM |
| 16 Go | Proxmox envisageable si les tests Windows et un Linux léger tiennent sans pagination excessive ; sinon Windows natif |
| 32 Go ou plus | Cible confortable pour une VM Windows et une VM Linux, si CPU, SSD et consommation le permettent |

Proxmox est une option d'infrastructure, pas une dépendance d'Orchestrator. Choisir Windows natif si la virtualisation n'apporte pas de bénéfice ou compromet les tests, les outils natifs, la licence ou les performances. Ne pas imposer une augmentation de RAM ni promettre une capacité IA locale sans connaître le matériel.

### Architecture envisagée

- Lenovo relié en Ethernet, alimenté en permanence, avec accès local de secours. Si Proxmox est retenu, démarrer automatiquement la VM Windows et, plus tard, la VM Linux ; sinon garder Windows sur le matériel.
- Windows (natif ou invité) : Orchestrator, CLI officielles Claude/Codex, Git, PowerShell, Python, dépôts et worktrees autorisés, état et journaux locaux. Une seule instance active et une seule source de vérité pour les missions. L'iPhone et le PC principal utilisent la même interface privée ; aucune duplication de moteur, de base ou de quota.
- Linux facultatif, isolé de Windows : Docker et services auxiliaires. Aucun accès aux secrets, au stockage des missions ou aux comptes IA par défaut. L'administration de l'hyperviseur n'est pas exposée publiquement.
- Tailscale (ou réseau privé équivalent) : accès depuis iPhone et PC principal, sans redirection de ports ; association et révocation d'appareils selon la section Sécurité. Aucun accès public ni commande système arbitraire depuis Orchestrator.
- Stockage persistant local et sauvegardes chiffrées sur un support distinct de l'hôte ; prévoir restauration testée, conservation bornée et exclusion des secrets des exportations. Ne jamais synchroniser une base de missions active, un worktree en cours ou les identifiants IA comme de simples fichiers partagés.

### Usages prévus et ordre d'installation

| Priorité | Usage du Lenovo | Limites et dépendances |
|---|---|---|
| 1 | Inventaire, système hôte, accès distant privé, sauvegarde et restauration | Aucun achat ou réinstallation avant validation du matériel et sauvegarde |
| 2 | Orchestrator permanent : missions, tests locaux, suivi, journaux, quotas, tokens et statistiques | Étapes 2 et 3 après la #26 ; même moteur et mêmes contrôles |
| 3 | Lancer les PR et audits autorisés de Dofus Atlas ou d'autres projets depuis l'iPhone, puis automatiser les PR | V1.6 pour les PR, V1.7 pour les priorités multiprojets, V1.8/V1.9 pour la supervision et la maintenance ; pas de fusion automatique ni de dépense supplémentaire |
| 4 | Supervision de l'hôte (Uptime Kuma ou équivalent), sauvegardes, Docker et synchronisation de fichiers choisis (Syncthing) | Facultatif ; ne pas concurrencer les tests ni créer un nouveau stockage de l'état Orchestrator |
| 5 | Atlas Holding, cloud personnel (Nextcloud), coffre de mots de passe, DNS filtrant (Pi-hole), multimédia (Jellyfin), domotique (Home Assistant) | Projets et services indépendants, à installer un par un seulement si utiles ; aucune obligation de les développer ni de les intégrer à Orchestrator |
| 6 | IA locales (Ollama ou équivalent) | Étudier en V1.4/V1.5 selon RAM, VRAM, CPU, qualité et vitesse mesurées ; modèles locaux non requis pour le moteur actuel |

### Exploitation et critères d'acceptation du déploiement

- Vérifier le retour après panne électrique et redémarrage (option BIOS de reprise d'alimentation si disponible, démarrage VM le cas échéant). Le démarrage de Windows ne suffit pas : la session utilisateur Windows requise par les CLI doit être ouverte ; ne pas contourner l'authentification ni activer de connexion automatique non approuvée. Tant que ce point n'est pas résolu, annoncer clairement « session requise » plutôt que promettre une reprise totalement autonome.
- Désactiver la veille automatique du Lenovo lorsqu'il est utilisé comme serveur permanent, avec un réglage d'exploitation explicite et réversible ; la règle de veille du programme reste inchangée pour les PC ordinaires. Planifier les mises à jour hors mission et vérifier la reprise après ouverture de session.
- Prouver qu'une mission simulée continue lorsque le PC principal et l'iPhone sont éteints, puis que le suivi et les commandes redeviennent disponibles depuis l'iPhone en 4G. Tester perte réseau, crash, redémarrage, révocation d'appareil et restauration sans lancement, appel ou publication en double.
- Mesurer consommation électrique au repos et en mission, RAM, CPU, espace disque, températures, pagination et durée des mêmes tests Windows sur le Lenovo. Appliquer les objectifs du lot 2B au seul serveur Orchestrator ; distinguer la consommation de l'hôte, de la VM, des services auxiliaires et des IA. Ajuster ou retirer les services concurrents avant d'ajouter du matériel.
- Vérifier que les sauvegardes permettent de restaurer un état cohérent sur un hôte de secours, sans réactiver automatiquement des missions déjà terminées ni exposer de secrets. Une seule machine exécute les missions d'un dépôt à la fois, y compris pendant une migration.
- Avant utilisation réelle, vérifier sur Windows les CLI et abonnements autorisés, la disponibilité des droits GitHub, les tests locaux, l'audit indépendant et la CI finale prévue. Aucun appel IA réel sans l'accord prévu par les règles du dépôt.

Tout reste à préparer et à tester sur le Lenovo. Le homelab est un scénario de déploiement du serveur facultatif, pas un nouveau lot du moteur : ni Proxmox, ni Docker, ni les services personnels ne deviennent des dépendances ou des conditions de certification. La PR #26 reste prioritaire et son développement local ne doit pas être reconstruit.

## Étape 3 : l'interface iPhone

| Fonction | Comportement |
|---|---|
| Créer une mission | Choisir un projet approuvé, écrire le prompt, voir la simulation sans IA, confirmer |
| Suspendre | L'appel en cours se termine et sa réponse est gardée, puis la mission attend |
| Arrêter | Arrêt immédiat. Le travail est gardé, l'appel en cours peut être perdu |
| Reprendre | Un bouton, sans retaper l'objectif |
| Répondre | La question s'affiche ; la réponse relance la mission |
| Suivre | Action en cours, étapes, contrôles, audits |
| Journaux | Étapes courtes, secrets masqués. Ni code source, ni conversation complète |
| Quotas, tokens, statistiques | Les chiffres déjà enregistrés. Un compteur absent s'affiche « inconnu » |
| PR GitHub | Liste et choix d'une PR. Le lancement arrive à l'étape 4 |
| Historique | Missions passées et résultat |
| Notifications | Fin, blocage, question |

**Répondre.** Le moteur gagne un état « question », réservé aux quatre cas permis : dépense, perte de données, publication, vrai choix de produit. La réponse est ajoutée à l'objectif, gardée dans l'historique et montrée à l'auditeur. Elle ne change jamais les droits, les fichiers, les contrôles ou le budget. Elle n'autorise pas à elle seule une dépense ou une fusion.

**Notifications.** Elles passent par Apple, qui les accepte pour une page [ajoutée à l'écran d'accueil](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados). Leur texte est fixe : « Une mission demande votre attention ». Elles doivent être signées, ce que Python seul ne sait pas faire. Essayer d'abord le chiffrement fourni par Windows, puis une bibliothèque seulement si cela échoue.

## Sécurité

- Le serveur écoute seulement sur le PC. Aucun port public, aucune redirection de la box.
- Chaque iPhone est associé par un code à usage unique affiché sur le PC, puis possède sa propre clé. Vous pouvez retirer un appareil depuis le PC.
- Être sur le réseau privé ne suffit pas : sans appareil associé, aucune lecture ni action.
- Actions fixes seulement, jamais de commande libre. Une demande répétée ne part qu'une fois. Les demandes venant d'un autre site sont refusées.
- L'interface ne peut ni créer ni modifier une politique.
- Les clés et les journaux restent hors du dépôt. Pas de mot de passe ni de clé d'IA dans la page.

**Limite.** Ces barrières protègent contre l'extérieur et les accidents. Un programme malveillant déjà installé sur le PC, sous votre compte, n'est pas arrêté.

### Tailscale, vérifié le 01/01/2027

| Point | Résultat |
|---|---|
| Compatibilité | [Windows 10 et plus](https://tailscale.com/docs/install/windows), [iOS 16 et plus](https://tailscale.com/docs/install/ios) |
| Prix | [Offre Personal](https://tailscale.com/pricing) gratuite, appareils illimités |
| Condition | **Usage non commercial seulement.** Pour un usage professionnel, l'offre payante commence à 8 dollars par mois |
| Accès privé chiffré | Oui, avec [Serve](https://tailscale.com/docs/features/tailscale-serve) |
| À couper | « Funnel », qui rend une adresse publique et qui est permis par défaut |
| Vie privée | Le nom du PC est [publié dans un registre public](https://tailscale.com/docs/how-to/set-up-https-certificates) : lui donner un nom neutre |

Prix et conditions sont à relire juste avant l'étape 3. Le serveur ne dépend pas de Tailscale : un autre réseau privé chiffré peut le remplacer.

## Lots

| Lot | Contenu | Preuve attendue |
|---|---|---|
| 2A. Moteur | Objectif et étapes enregistrés, liste, suspendre, arrêter, état « question » | Utilisable au terminal, sans serveur. Suspendre puis reprendre ne repaie aucun appel. Une réponse n'élargit aucun droit |
| 2B. Serveur | Démarrage, file, reprise, veille, installation et retrait | Crash à chaque étape, double demande, réseau coupé : rien de perdu ni lancé deux fois. Désinstallé, le terminal est inchangé |
| 3A. Page | Association, missions, suivi, journaux, chiffres, historique | Actions réussies en 4G. Appareil inconnu ou retiré, site étranger et ancien code refusés |
| 3B. Alertes et PR | Notifications, liste des PR | Alerte reçue écran verrouillé, sans détail privé |

Chaque lot est une PR qui attend la précédente. Les tests utilisent de fausses IA ; un essai réel par étape, avec votre accord. L'audit vérifie aussi qu'aucune décision du moteur n'est recopiée.

**Ressources.** Au repos, le serveur n'appelle aucune IA. Objectif à mesurer au lot 2B : moins de 1 % de processeur et moins de 100 Mo de mémoire. Une mission lancée par le serveur ne doit pas être plus lente qu'au terminal.

## Risques

- **Trop de fonctions d'un coup.** Chaque écran affiche une donnée existante. Une donnée absente ne justifie pas un nouveau calcul.
- **Base lue par plusieurs programmes.** Le moteur seul écrit l'état d'une mission ; le serveur passe par ses fonctions.
- **Service extérieur en panne.** Sans Tailscale ou Apple, l'iPhone perd l'accès ou les alertes, jamais la mission.

## Hors périmètre

- Accès public, plusieurs utilisateurs, application App Store, Telegram.
- Réveil du PC à distance, démarrage avant l'ouverture de la session Windows ; configuration du BIOS, de l'hyperviseur et services personnels hors du code d'Orchestrator.
- Priorités entre projets (V1.7), diagnostic des échecs (V1.8), voix (V2.0).

## Reprise de la PR #21

La PR #21 modifiait deux lignes de la feuille de route, sans cahier. Tout est repris ici :

| Objectif de la #21 | Où |
|---|---|
| Service local facultatif, séparé du moteur, moteur utilisable sans lui | Règle d'architecture |
| Lancer, suivre, arrêter et reprendre | Étape 3 |
| Tâches de tous les projets | Tout projet approuvé, une mission à la fois. Les priorités restent en V1.7 |
| Éteint par défaut | Rien n'est installé d'office |
| Appareils autorisés, PC ou réseau privé | Sécurité |
| Interface PC et iPhone branchée sur ce serveur en V2.0 | Étapes 3 et 5 |

**Changement justifié :** le serveur passe avant la V1.6, parce que l'iPhone et les PR automatiques en ont besoin.

## En attendant

[Remote Control](https://code.claude.com/docs/en/remote-control) de Claude Code permet déjà de piloter depuis l'iPhone une session ouverte sur le PC, avec `claude --remote-control`. C'est une solution provisoire, sans code, qui consomme du quota et demande de laisser la fenêtre ouverte.
