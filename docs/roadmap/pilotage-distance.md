# Serveur local et app iPhone

Étude du 01/01/2027, mise à jour le même jour selon le plan définitif du mainteneur. Rien n'est codé ni essayé sur le PC. Construction seulement après le moteur certifié (#26).

## En bref

Un seul produit, livré dans Orchestrator :

- **Étape 2, le serveur.** Il démarre avec Windows, tourne en arrière-plan, garde les missions en marche et reçoit les commandes.
- **Étape 3, l'app iPhone.** Une page servie par ce serveur, ajoutée à l'écran d'accueil : lancer, suivre, arrêter, reprendre, répondre, être prévenu. Elle remplace l'étape 5.
- **Étape 4, les PR automatiques.** Elles sont lancées par ce même serveur et décrites dans [la V1.6](v1.6-automatisation-github.md).

Un seul moteur et un seul état, partagés avec la ligne de commande.

## Source unique

Ce cahier est la seule source pour le serveur et l'app. La PR #21 ne contient pas de cahier : elle change deux lignes de la feuille de route. Ses principes sont solides et repris ici :

- serveur facultatif : le moteur fonctionne sans lui ;
- accès réservé aux appareils autorisés, sur le PC ou un réseau privé ;
- lancer, suivre, arrêter et reprendre les tâches ;
- une interface pour le PC et l'iPhone, branchée sur ce serveur.

Deux points changent :

| PR #21 | Plan définitif |
|---|---|
| Serveur en V1.7, interface en V2.0 | Étapes 2 et 3, avant les PR automatiques |
| Éteint par défaut | Rien n'est installé d'office. Une fois activé par vous, il démarre avec Windows |

La feuille de route ([docs/README.md](../README.md)) montre encore l'ancien ordre. Elle sera mise à jour quand ce plan sera fusionné, et la PR #21 n'aura alors plus d'utilité.

« Séparé du moteur » garde un sens précis : le serveur appelle le moteur, jamais l'inverse. Ce n'est pas un projet séparé.

## Ce qui existe et ce qui manque

« Prouvé » veut dire lu dans le code ou une documentation officielle, pas essayé sur votre PC.

**Prouvé dans Orchestrator**

- L'état des missions est déjà dans une base locale, lisible pendant le travail.
- Un verrou empêche deux missions sur le même dépôt.
- Une mission coupée garde son travail. `-Resume ID` continue sans repayer une réponse enregistrée ; seule une réponse en cours d'écriture est perdue.
- Une mission s'arrête avec le programme qui l'a lancée, et rien ne redémarre seul.
- Seule l'empreinte de l'objectif est gardée, et un objectif changé est refusé. Il faut donc enregistrer l'objectif, et prévoir comment « répondre ».
- Le moteur ne pose pas de question : il s'arrête avec une raison.

**Prouvé dans les documentations**

- Windows permet à un programme [d'empêcher la veille automatique](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setthreadexecutionstate) pendant un travail. Fermer le capot ou choisir « Veille » l'emporte toujours.
- [Tailscale](https://tailscale.com/docs/features/tailscale-serve) donne une adresse privée et chiffrée à un programme local. Il peut [rester connecté](https://tailscale.com/docs/how-to/run-unattended) après un redémarrage de Windows.
- L'iPhone accepte les notifications d'une page [ajoutée à l'écran d'accueil](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados), sans compte développeur Apple.
- Le petit serveur web fourni avec Python [n'est pas conçu pour un usage en production](https://docs.python.org/3.12/library/security_warnings.html).

**Supposé, à essayer**

- Claude et Codex fonctionnent quand la mission est lancée par le serveur, y compris avant l'ouverture de votre session Windows.
- Signer une notification demande une bibliothèque de chiffrement, absente de Python seul. Ce serait la première dépendance d'Orchestrator, limitée au serveur.

## Étape 2 : le serveur

- **Démarrage.** Le Planificateur de tâches de Windows le lance. Première version : à l'ouverture de votre session, car les connexions de Claude et Codex sont liées à votre compte. Après une mise à jour de Windows, il faut donc ouvrir la session. Le démarrage avant l'ouverture sera ajouté seulement si l'essai le prouve.
- **Missions.** Chacune tourne dans son propre programme, avec la commande existante. Si le serveur tombe, la mission continue.
- **Un seul état.** Le serveur lit et écrit dans la base actuelle. Une mission lancée au clavier apparaît dans l'app, et l'inverse. L'objectif y est ajouté et reste sur le PC.
- **Reprise.** Après une coupure, le serveur reprend les missions qui étaient en marche. Une perte de réseau ou un redémarrage compte comme une coupure. Il ne reprend ni une mission arrêtée par vous, ni une mission qui attend votre réponse. Deux reprises sans progrès : il arrête et vous prévient.
- **Veille.** Il empêche la veille automatique tant qu'une mission travaille, jamais en dehors.
- **Une mission à la fois** dans la première version. Une seconde demande est refusée avec une explication. Les priorités entre projets restent en V1.7.
- **Ligne de commande.** Elle fonctionne sans le serveur. Elle gagne la liste des missions et l'arrêt, que l'app utilise aussi.

## Étape 3 : l'app iPhone

| Besoin | Dans l'app |
|---|---|
| Lancer | Choisir un projet approuvé, écrire l'objectif, confirmer. Plus tard, choisir une PR |
| Suivre | Étape en cours, appels utilisés, attente de quota, résultat |
| Arrêter | Un bouton. Le travail est gardé |
| Reprendre | Un bouton, sans retaper l'objectif |
| Répondre | La raison de l'arrêt s'affiche ; écrire une précision, puis reprendre |
| Être prévenu | Fin, blocage ou réponse attendue |

**Répondre demande un petit ajout au moteur.** La précision est ajoutée à l'objectif, gardée dans l'historique et montrée à l'auditeur. Elle ne change jamais les droits, les fichiers, les contrôles ou le nombre d'audits.

Les notifications passent par Apple. Elles disent seulement « Mission terminée » ou « Réponse attendue », sans code, nom de projet ni détail.

La même page s'ouvre sur le PC. Il n'y a pas d'application App Store.

## Coupures

| Situation | Effet attendu |
|---|---|
| iPhone éteint ou sans réseau | Aucun : la mission continue. L'état s'affiche au retour |
| Réseau du PC coupé | Les IA ne répondent plus. La mission s'arrête au pire, puis reprend au retour du réseau |
| Veille choisie ou capot fermé | Tout est en pause, et l'app est injoignable. Reprise au réveil |
| PC redémarré | Reprise à l'ouverture de la session |
| Serveur tombé | La mission continue ; Windows relance le serveur |

## Sécurité

- Le serveur écoute seulement sur le PC. L'iPhone passe par un réseau privé, jamais par une adresse publique. Avec Tailscale, désactiver sa fonction d'accès public, « Funnel ».
- Un iPhone s'associe avec un code à usage unique affiché sur le PC. Chaque appareil peut être retiré depuis le PC.
- L'app propose des actions fixes. Elle n'exécute jamais une commande libre.
- Elle utilise seulement des projets dont la politique a été approuvée sur le PC. Elle ne peut ni la voir en entier ni la modifier.
- Le serveur refuse les demandes venant d'un autre site web, et une action répétée ne part qu'une fois.
- Aucun secret, journal complet ni code source dans l'app.

## Décisions

1. Serveur et app sont livrés avec Orchestrator, dans le même dépôt et la même version.
2. Une page web ajoutée à l'écran d'accueil, pas d'application App Store.
3. Pas de Telegram : un intermédiaire et une clé de plus pour le même service.
4. Remote Control de Claude Code sert seulement en attendant. Il est retiré des habitudes quand l'app est prouvée.
5. Le serveur n'appelle aucune IA lui-même. Suivre une mission ne coûte aucun quota.

## En attendant l'app, sans rien coder

[Remote Control](https://code.claude.com/docs/en/remote-control) permet déjà de piloter une session Claude du PC :

1. Régler la veille du PC branché sur « Jamais ».
2. Dans le dossier du projet, lancer `claude --remote-control "Orchestrator"` et laisser la fenêtre ouverte.
3. Avec `/config`, activer les deux notifications. Activer « Require trusted devices » dans les réglages du compte Claude.
4. Dans l'application Claude de l'iPhone, onglet Code, ouvrir la session et demander en français de lancer, suivre, arrêter ou reprendre.

Garder les demandes d'autorisation actives. Limites : fermer la fenêtre peut arrêter la mission, et les échanges consomment du quota.

## Lots

| Lot | Contenu | Preuve attendue |
|---|---|---|
| 2A. Missions | Objectif enregistré, liste, arrêt propre, mission indépendante de la fenêtre | Fenêtre fermée : la mission continue. Arrêt puis reprise sans repayer une réponse. Un second lancement est refusé |
| 2B. Serveur | Démarrage avec Windows, réception des commandes, reprise, veille | Serveur tué, PC redémarré, réseau coupé : rien n'est perdu ni lancé deux fois. Ligne de commande inchangée sans serveur |
| 3A. App | Association de l'iPhone, lancer, suivre, arrêter, reprendre | Les actions réussissent depuis l'iPhone en 4G. Un appareil inconnu ou retiré et un site étranger sont refusés |
| 3B. Répondre et prévenir | Précision ajoutée à la mission, notifications | Une précision ne peut élargir aucun droit. Notification reçue écran verrouillé, sans détail privé |

Ordre : 2A, 2B, 3A, 3B, puis l'étape 4. Les tests utilisent de fausses IA. Un seul essai réel à la fin de chaque étape, avec votre accord.

## Risques

- **Accès au PC.** Un serveur permanent est une porte de plus. C'est pourquoi le lot 3A n'est livré qu'après ses essais de refus.
- **Service extérieur.** Sans Tailscale ou Apple, l'iPhone perd l'accès ou les alertes, mais les missions continuent.
- **Reprises en boucle.** Réponse : la limite de deux reprises sans progrès et le nombre d'appels déjà plafonné.
- **Mise à jour d'Orchestrator.** Elle attend la fin de la mission en cours.

## Hors périmètre

- Accès public par Internet, plusieurs utilisateurs, commande vocale.
- Réveil du PC à distance.
- Lecture des PR et CI rouge ([V1.6](v1.6-automatisation-github.md)), priorités entre projets (V1.7), diagnostic des échecs (V1.8).
