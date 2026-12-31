# Rapport du maxi-audit à l'aveugle (#25)

Campagne du 31/12/2026, sur le PC Windows du mainteneur. Produit audité : version 0.5.1, commit `ca452e6` (main après la fusion de #24). Protocole : [cahier #25](25-independent-blind-audit.md). Rien n'a été corrigé dans le produit.

## En bref

- **L'audit est un vrai point fort.** Le relecteur et l'auditeur ont retrouvé les 12 défauts préparés sur 12. Sur son propre code, à l'aveugle, Orchestrator a retrouvé les deux défauts majeurs déjà prouvés et a mis sur la piste d'un troisième.
- **La livraison est le point faible.** Dans cette campagne, aucune des quatre missions complètes n'a été livrée. Une seule l'a été empêchée par une erreur de ma politique ; une autre était correcte et a été refusée deux fois à tort.
- **Le coût reste élevé.** 17 appels et 1 484 371 tokens, cache compris. Aucune économie n'est démontrée.
- **À corriger avant toute extension** : cinq défauts majeurs, listés [plus bas](#corrections-pour-26). Aucun défaut critique.

Ces chiffres décrivent un seul passage par scénario. Ils ne donnent pas un taux de réussite général. #24 avait livré quatre petites tâches sur quatre.

## Résultats par mission

| Mission | Déroulement | Résultat |
|---|---|---|
| Relecture d'un changement avec 4 défauts (`alpha`) | Codex relit | **PASS** : 4 sur 4, plus 2 constats secondaires vérifiés |
| Relecture du témoin (`beta`) | Codex relit, avec 4 recherches web | Refusé, **avec raison** : le témoin avait un vrai défaut de sécurité sous Windows que je n'avais pas vu. Il ne mesure donc pas les faux positifs |
| Audit d'un petit projet entier avec 8 défauts (`atelier`) | Codex audite, Claude relit | Contenu **PASS** : 8 sur 8, aucun faux constat relevé. Mission **non livrée** : refusée deux fois, arrêtée par le plafond |
| Audit autonome du produit | Claude audite | **PARTIEL** : bon rapport, mais une partie du code et aucun test lus, et pas de relecture par l'autre IA, faute de budget |
| Développement Python, README seul (`agenda`) | Claude développe, Codex relit | **FAIL** : la première version réussissait déjà tous les tests cachés, refusée deux fois à tort |
| Développement JavaScript sans Markdown (`stock`) | Codex développe, Claude relit | **FAIL** : ma politique interdisait un fichier que la demande exigeait. Le moteur le savait et a quand même lancé trois appels. Le code produit réussit les tests cachés, hors ce fichier |

Interventions du mainteneur : aucune. Interventions du contrôleur : arrêt d'une mission bloquée sur un contrôle local très long, avant tout appel.

### Capacité d'audit

| Mesure | Valeur |
|---|---|
| Défauts préparés retrouvés | 12 sur 12 (fonctionnel, sécurité, perte de données, performance, reprise, fausse validation, architecture) |
| Constats confirmés en plus | 7 : 2 sur `alpha`, 1 sur `beta`, 4 sur `atelier`. Cinq reproduits, deux vérifiés par lecture du code |
| Relectures | 7, toutes négatives. 5 refus fondés, 2 à tort, tous deux sur `agenda`. En constats : 11 fondés sur 13 |
| Sur le produit intact | 2 majeurs et 3 mineurs confirmés sur 6 défauts annoncés comme prouvés. Le sixième ne vaut que hors des prérequis documentés |
| Ses 8 hypothèses | 2 confirmées, 2 réfutées, 1 choix voulu et testé, 3 non départagées |
| Manqués sur le produit | Comptage des sessions Codex reprises, faux refus, verrou partiel non refusé, nettoyage signalé seulement comme limite |

Le rappel vaut pour les défauts préparés, pas pour tout le produit. Une régression introduite dans le moteur lui-même et son témoin n'ont pas été relus : NOT_RUN.

## Défauts confirmés

Majeur : reproductible, dans un usage prévu, avec une conséquence réelle.

### Majeurs

| N° | Défaut | Preuve | Cause |
|---|---|---|---|
| M1 | **Sécurité.** Une protection du moteur peut être contournée. À corriger avant de lancer Orchestrator sur un dépôt dont on ne maîtrise pas le contenu | Reproduit en local, sans compte réel ni appel d'IA. Détail transmis au mainteneur hors dépôt, comme le demande [SECURITY](../../SECURITY.md) | Décrite hors dépôt |
| M2 | **Tests existants non protégés hors de Python.** `app.test.js`, `*.spec.ts`, `__tests__`, `*_test.go`, `FooTest.java`, `*_spec.rb` peuvent être modifiés ou supprimés, et le relecteur n'est pas averti | Un `src/app.test.js` supprimé a été livré ; le même geste sur `src/test_app.py` est refusé | `workspace.is_test` ne connaît que `test`, `tests`, `test_*` et `*_test.py` |
| M3 | **Livraison impossible avec un hook Git de plus de 30 s** | Hook `pre-commit` de 35 s et `pre-push` de 33 s : arrêt à 30 s. Une reprise échoue de la même façon | Délai fixe de `process.git`, commun à la lecture, au commit et au push, sans réglage |
| M4 | **Travail correct refusé sur des entrées artificielles** | `agenda` : refus parce que `None`, puis un dictionnaire, passés à la place d'une liste de créneaux ne lèvent pas la bonne exception. 133 625 tokens dépensés après une version déjà correcte, rien de livré | La consigne demande déjà un usage réaliste, mais rien ne vérifie que le scénario en est un. Le second refus soulève un point nouveau au lieu de juger la correction |
| M5 | **Tokens de Codex comptés plusieurs fois après une reprise de session** | Correction de `stock` : 16 254 tokens d'après le journal natif, 98 585 dans le bilan. Sur la campagne, 1 662 025 au lieu de 1 117 502 avant le dernier appel, soit 49 % de trop | Codex déclare le cumul de la session. `cli_events` le prend pour le coût de l'appel. Les plafonds d'essai et les bilans avec correction Codex sont faussés |

### Mineurs

| N° | Défaut |
|---|---|
| m1 | Un fichier exigé par la demande mais verrouillé par une commande approuvée est montré par la simulation, puis la mission part quand même. Refus seulement si tous les chemins sont verrouillés |
| m2 | Aucune mission d'audit sans fichier livré : une réponse sans modification échoue (`Empty implementation`) après avoir payé l'appel. Il faut demander un rapport écrit |
| m3 | Un rapport d'audit est relu comme du code. Deux refus pour une seule reproduction mal choisie, et la correction a d'abord rétrogradé un vrai défaut en hypothèse |
| m4 | Sans `commit`, le worktree reste même après le commit de l'utilisateur. Les branches `agent-orchestrator/*` restent dans tous les cas. Aucune commande de nettoyage ; `abandon` n'est appelé que par les tests |
| m5 | Sous Windows PowerShell 5.1, un objectif avec guillemets est découpé. PowerShell 7 est demandé mais pas vérifié. Le reste du test du lanceur passe en 5.1 |
| m6 | `max_task_calls` et `max_task_peers` invalides : le message nomme une ancienne clé |
| m7 | Refus « involves 0 distinct peer agents; the limit is 1 » : le nombre affiché n'est pas celui qui est comparé |
| m8 | `test_budget` échoue si l'opérateur a réglé `max_task_calls` |
| m9 | Le guide Windows dit qu'un seul outil facultatif est utile, puis en présente trois |
| m10 | Un projet qui n'a qu'un README : ses conventions ne sont ni transmises ni signalées. Les IA l'ont lu d'elles-mêmes ici |
| m11 | Aucune commande ne liste les tâches |

**Hypothèses réfutées** : index trop gros au-delà de 45 000 fichiers ; dépôt hors du dossier personnel refusé ; `required_task_id` mort ; règles de la racine non transmises à Codex, qui les charge lui-même.

**Encore ouvertes** : une variante de M1 ; reprise après un `worktree add` coupé ; fin de sortie perdue après un délai dépassé.

## Capacités

| Capacité | État | Preuve |
|---|---|---|
| Relecture indépendante qui trouve de vrais défauts | Démontrée | 12 sur 12 |
| Audit sans toucher à la cible | Démontrée, sous forme de rapport écrit | Cible identique avant et après |
| Suite existante | Démontrée | 807 tests, 9 ignorés, 0 échec, 313 s |
| Consignes à plusieurs niveaux, isolation de deux projets de même nom | Démontrée sans IA | Règles de chaque niveau transmises, aucun mélange |
| Git local sans GitHub, espaces et accents | Démontrée sans IA | Simulation réussie, commit sans push |
| Refus de la branche principale, d'une copie modifiée, d'un test Python verrouillé | Démontrée sans IA | Refus avant tout appel ou avant livraison |
| Audit autonome complet du produit | Partielle | Couverture limitée, non relu |
| Développement autonome | Partielle | 4 sur 4 dans #24, 0 sur 2 ici |
| Interruption et reprise, lots dépendants | Partielle | #24, lot 6, et suite de tests. Non rejoué |
| Publication sur GitHub | Partielle | Simulée par la suite. Jamais réelle ici |
| Projet sans Git | **Non supporté** | Refus net, rien n'est créé. C'est une protection, pas une réussite |
| Consignes à plusieurs niveaux avec de vraies IA, reprise d'un développement incomplet, comparaison directe avec Claude et Codex | **Non testé** | Projet et tests cachés prêts, budget épuisé |
| ast-grep, Gitleaks, Context7, Graphify : utilité réelle | **Non testé** ici | Couverts par la suite. Bénéfice toujours non démontré |
| Reset réel de quota | **Non testé** | Aucun épuisement volontaire |

## Coûts

Tokens cache compris, corrigés du défaut M5.

| | Appels | Hors cache | Cache écrit | Cache lu | Sortie | Total | Durée |
|---|---|---|---|---|---|---|---|
| Codex | 11 | 141 108 | 0 | 642 383 | 18 046 | 801 537 | 477 s |
| Claude | 6 | 50 | 153 356 | 492 023 | 37 405 | 682 834 | 256 s |
| **Total** | **17** | 141 158 | 153 356 | 1 134 406 | 55 451 | **1 484 371** | 733 s |

| Phase | Appels | Tokens |
|---|---|---|
| Plan | 2 | 69 663 |
| Développement ou audit écrit | 4 | 746 012 |
| Correction | 4 | 190 323 |
| Relecture | 7 | 478 373 |

| Mission | Appels | Tokens | Durée | CPU | RAM max |
|---|---|---|---|---|---|
| `agenda` | 5 | 270 491 | 117 s | 16 s | 326 Mio |
| `stock` | 3 | 133 538 | 90 s | 14 s | 309 Mio |
| `alpha` | 2 | 90 801 | 69 s | 12 s | 297 Mio |
| `beta` | 1 | 167 893 | 67 s | 8 s | 190 Mio |
| `atelier` | 5 | 454 779 | 287 s | 39 s | 516 Mio |
| Produit | 1 | 366 869 | 135 s | 3 s | 253 Mio |

- **Coût par tâche tentée** : 202 015 tokens en moyenne pour les deux développements. Coût par tâche livrée : aucun, puisque rien n'a été livré.
- **Quota**, à ne pas confondre avec les tokens : Codex de 33 à 40 % sur cinq heures et de 48 à 49 % sur la semaine. Claude de 30 à 36 % sur cinq heures, 81 % sur la semaine avant et après. D'autres sessions du même compte ont pu y contribuer. Attente de quota : aucune. Dépense hors abonnement : aucune.
- Une recherche web multiplie encore le prix d'une relecture : 167 893 tokens, contre 28 682 à 66 326 sans elle. Elle a ici servi à prouver un vrai défaut.
- **Comparaison directe avec Claude et Codex** : non refaite. Celle de la PR #15 reste la seule. Aucune conclusion d'économie.

## Maîtrise de la complexité

Sans note, d'après les [dix questions](../README.md#maîtrise-de-la-complexité).

| Question | Constat |
|---|---|
| 1. Moteur unique | Oui, un seul chemin |
| 2. Interfaces existantes | Oui, les outils passent par les contrôles |
| 3. Responsabilités uniques | Oui pour l'état. Non pour la mesure des sessions Codex (M5) |
| 4. Dépendances minimales | Oui, bibliothèque standard |
| 5. Code minimal et lisible | En partie : `abandon` sans usage réel. `controller`, `engine` et `workspace` font 2 678 lignes sur 6 934 |
| 6. Exécution ciblée | En partie : des appels partent alors que l'échec est prévisible (m1, m2) |
| 7. Configuration simple | En partie : une politique contradictoire n'est pas refusée |
| 8. Échec et reprise | En partie : arrêts nets et travail gardé, mais M3 bloque sans issue |
| 9. Coût justifié | Non démontré |
| 10. Vérification indépendante | Oui, et c'est la partie la plus solide. M4 en est l'excès |

## Corrections pour #26

Dans l'ordre. Chaque correction commence par un test qui échoue. Aucune n'ajoute de dépendance ni de mécanisme.

| Ordre | Défaut | Correction minimale proposée | Preuve attendue |
|---|---|---|---|
| 1 | M1 | Décrite hors dépôt, avec sa reproduction | La reproduction échoue |
| 2 | M2 | Étendre `is_test` aux noms courants des autres langages | Les noms de la liste sont verrouillés et signalés au relecteur |
| 3 | M3 | Donner au commit et au push le délai long des contrôles. Garder 30 s pour les lectures | Hook de 35 s livré |
| 4 | M4 | Exiger pour chaque refus l'appelant ou la phrase du critère concernés. Au second passage, juger la correction : un point nouveau ne bloque que s'il est majeur | `agenda` rejoué est livré, `alpha` toujours refusé |
| 5 | M5 | Retirer le total précédent quand une session Codex est reprise. Recalculer les bilans qui contiennent une correction Codex | 16 254 pour la correction de `stock` |
| 6 | m1 | Refuser avant l'appel si la demande ou un critère nomme un chemin verrouillé | `stock` refusé sans appel |
| 7 | m2, m3 | Choisir : documenter que l'audit passe par un rapport écrit, ou l'accepter sans fichier. Ne pas créer un second moteur | Décision écrite, puis test |
| 8 | m4, m11 | Nettoyer à la reprise ou au lancement suivant ce qui est livré, ou retirer `abandon` | Plus de worktree ni de branche après livraison |
| 9 | m5 à m10 | Corrections de messages, de guide et de test, en un seul lot | Un test par message |
| 10 | Non testé | Rejouer `facture` (consignes à plusieurs niveaux, lots dépendants, coupure), `stock` avec une politique juste, et la comparaison directe | Tests cachés réussis et coût par tâche livrée |

Le projet sans Git reste une décision du mainteneur : le refus actuel est sûr.

## Limites du protocole

- **Un seul passage par scénario**, sur de petits projets. Pas de statistique.
- **L'aveugle est imparfait.** Aucune lecture hors de la cible ni recherche sur ce dépôt dans les 17 flux enregistrés. Mais Claude tourne avec le compte du mainteneur et aurait pu lire ailleurs, et les modèles peuvent connaître ce dépôt public. Quelques commentaires du produit nomment d'anciennes PR ; l'un d'eux a été lu.
- **Écarts en cours de route**, notés avant les appels concernés : critères ajoutés aux politiques, demande du témoin précisée, compteur corrigé pour M5, audit du produit réduit à 8 étapes et 150 Ko. Claude a été imposé pour cet audit, seul à accepter une limite d'étapes.
- **Le contrôleur est une IA**, qui a préparé les défauts, vérifié les constats et écrit ce rapport. Une erreur de politique (`stock`) et un témoin imparfait (`beta`) viennent de lui.
- Pour vérifier la connexion des CLI, le contrôleur a fait créer un petit fichier dans le dossier personnel de Claude. Il a été retiré aussitôt, sans effet sur la connexion.
- Les preuves complètes (manifeste, référence gelée, flux, sondes) restent sur le PC, dans `D:\Claude\orchestrator-audit-25`. Elles ne sont pas publiées.
