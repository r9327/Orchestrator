# Certification V1 — décision suspendue

La paire réelle sous Windows n’a pas été exécutée. Ne pas employer ce pilote
en livraison autonome sur Atlas Doctor avant d’avoir établi les preuves manquantes.
Aucun fichier Atlas n’a été modifié. Ne pas copier de jeton ou de configuration
personnelle vers GitHub Actions.

## Lot ECC sur la branche de certification

**V1 non certifiée.** Le classement local ECC fonctionne. Les CLI natives en
binôme, les hooks approuvés et la réduction des tokens restent à démontrer.
Voir [l’audit et les limites](ecc-audit.md).

Les 102 tests Linux passent avec ORCH_TEST_ECC_ZIP, ainsi que compileall.
PowerShell 7.7.1 sous Linux a exécuté le parcours installation, mise à jour,
prompt unique, secours simulé, reprise sans appel supplémentaire, rejet du
profil modifié et désinstallation. Le ZIP officiel a été téléchargé, vérifié
et utilisé localement. Un témoin Codex 0.172.0-alpha.2 sur dépôt jetable a
échoué (code 1, HTTP 451, authentification), malgré un état ChatGPT connecté.
Le premier relevé a échoué à afficher les compteurs absents. Une seconde
tentative a confirmé l’échec, aucun compteur exploitable. Claude et Graphify
sont absents de cet hôte. Windows avec abonnements, exécution native des
plugins, quotas, basculement réel, Graphify et livraison cible restent NOT_RUN.

### Mesures par rapport à daeda77

Cinq répétitions alternées par version et scénario sous Linux, Python 3.12.14,
Git 2.56.1, Node 24.22.3. Chaque exécution démarre un processus neuf et le
même script candidat dans le répertoire de la version mesurée. Utiliser
`python -B scripts/benchmark.py`, puis `--correction` et `--preflight`
séparément. Catalogue déjà installé dans un HOME isolé, sans téléchargement.
Classement ECC réel, services simulés, même règle de 8 000 caractères plus
suffixe, même commande d’acceptation, même résultat Git vérifié. Les 30
exécutions ont abouti. Les hooks et sous-agents sont désactivés.

| Médianes avant / après | Simple | Correction | Prévol avec sortie de 2 048 caractères |
|---|---:|---:|---:|
| Temps du contrôleur (ms) | 608 / 831 | 959 / 1132 | 639 / 943 |
| CPU contrôleur (ms) | 139 / 294 | 243 / 339 | 154 / 304 |
| CPU total avec enfants (ms) | 760 / 925 | 1024 / 1242 | 786 / 1079 |
| Pic RSS Python (Kio) | 26012 / 26940 | 25332 / 26928 | 25332 / 26928 |
| Caractères dans les prompts | 17374 / 17228 | 17828 / 17603 | 19632 / 17376 |
| Appels simulés | 3 / 3 | 4 / 4 | 3 / 3 |
| Commandes Git | 66 / 66 | 90 / 90 | 69 / 69 |
| Copies de la règle | 2 / 2 | 2 / 2 | 2 / 2 |

CPU total par différence de RUSAGE_CHILDREN autour de chaque processus entier,
préparation et nettoyage inclus. Le pic RSS exclut les enfants. Le ZIP évite
le balayage séquentiel du prototype tar.gz. Le contrôle d’intégrité et Node
restent un surcoût. Les gains de texte viennent du raccourcissement des prompts
et de la suppression des journaux bruts au prévol. Aucune mesure des lectures
internes, des tokens d’entrée, de cache ou de sortie, ni de la qualité réelle
des modèles. L’objectif de 70–80 % n’est pas démontré.

## Historique antérieur à ECC

### Comparaison contrôlée Linux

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
