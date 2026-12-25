# Certification V1 — décision suspendue

La paire réelle sous Windows n’a pas été exécutée. Ne pas employer ce pilote
en livraison autonome sur Atlas Doctor avant d’avoir établi les preuves manquantes.
Aucun fichier Atlas n’a été modifié. Ne pas copier de jeton ou de configuration
personnelle vers GitHub Actions.

## Comparaison contrôlée Linux

Référence 5362e4e et révision ced0f29. Cinq répétitions alternées par version
et par scénario sous Python 3.12. Le même dépôt jetable, la même consigne, le même
test, la même réponse finale et le même contenu de fichier sont utilisés. La fixture
ControllerTests simule les services, dont une session conservée. L’ancienne revue
répond ACCEPT et la nouvelle fournit ses sept observations. Les règles synthétiques
contiennent 8 000 caractères supplémentaires. Durées entre entrée et sortie du
contrôleur, CPU du processus et de ses enfants, pic RSS du processus Python sur
sa durée de vie. Les chiffres ci-dessous sont les médianes observées.
Les mesures de latence sont sensibles à la charge de la machine.

| Scénario | Temps ms | CPU ms | RSS Kio | Commandes Git | Appels simulés | Caractères transmis |
|---|---:|---:|---:|---:|---:|---:|
| Vert avant | 649 | 468 | 24 008 | 76 | 3 | 17 576 |
| Vert après | 575 | 413 | 20 616 | 66 | 3 | 17 374 |
| Correction avant | 956 | 692 | 24 020 | 114 | 4 | 26 292 |
| Correction après | 931 | 645 | 20 616 | 90 | 4 | 17 828 |

En correction, la règle passe de trois transmissions à deux. Le volume
de caractères baisse de 32,2 % dans ce scénario. La lecture native des fichiers,
les caches et les tokens du fournisseur ne sont pas inclus. Aucune conclusion
sur un gain de 70–80 % de tokens. Le faible écart de latence sur la correction
ne suffit pas à démontrer une accélération générale.

## Accès aux services

- Codex Linux 0.172.0-alpha.2 — FAIL. Le statut signale ChatGPT. Un essai
  éphémère en lecture seule dans un dépôt jetable a quitté avec le code 1,
  HTTP 451, erreur d’authentification puis turn.failed. Aucun solde déduit.
- Claude Code, Graphify et PowerShell absents de l’environnement Linux.
  Inventaire des runners privés refusé par GitHub avec HTTP 403. Cela n’établit
  pas l’absence de tels runners. Aucun poste Windows authentifié accessible.
- NOT_RUN pour la paire réelle Windows, le basculement et les resets réels,
  la reprise native après coupure brutale, Graphify réel, les témoins MCP/skills,
  la livraison par le pilote sur une PR réelle et les mesures comparatives
  Windows de CPU, RAM et tokens. Les simulations ne remplissent pas ces critères.

## Recette encore nécessaire sur un poste autorisé

1. Vérifier les deux sessions par abonnement sans crédits d’appoint. Utiliser
   les exécutables natifs, un dépôt jetable et des règles sans secrets.
2. Exécuter le prévol, le profil local Graphify avec preuve de fraîcheur et un
   contrôle obligatoire qui échoue sur le premier essai. Consigner le SHA de
   départ, les versions et les critères avant toute intervention.
3. Vérifier le retour au même worktree après interruption, l’absence de double
   intégration, la correction et le reçu indépendant sur l’arbre validé.
4. Vérifier le comportement de secours par indisponibilité contrôlée. Pour
   les quotas réels, attendre un signal du fournisseur sans provoquer de dépense.
5. Contrôler une PR de test autorisée avec base et tête figées. Vérifier le
   refus d’une base déplacée et le résultat des checks requis sur le SHA livré.
6. Refaire la tâche de référence avec les mêmes versions, état du cache,
   critères et contenu. Relever les compteurs d’entrée, de cache et de sortie
   réellement fournis et les durées. Distinguer une valeur absente de zéro.

Le dossier de corrections détaille les limites résiduelles par numéro d’audit.

## Reproduction et collecte

Depuis la racine du pilote, exécuter `python -B scripts/benchmark.py`, puis
`python -B scripts/benchmark.py --correction`. Le script portable présente
le CPU du contrôleur seul, à distinguer du CPU cumulé du premier tableau.
Les deux charges sont également exécutées sur la référence dans la CI de #12.
Les données sont simulées, la valeur provider_tokens reste nulle.

Pour chaque exécution native autorisée suivant le [guide Windows](windows.md),
`python -B scripts/native_evidence.py ID` lit le journal en lecture seule et
affiche les compteurs rapportés par appel sans sorties brutes. RECORDED indique
l'existence d'un journal, pas une certification. Les appels sans compteur gardent
une valeur absente. Ne pas additionner les tokens de cache en double. Les appels
interrompus avant journalisation peuvent manquer. Vérifier la provenance du poste
et les reçus indépendamment avant de conclure.
