# Certification V1

**V1 terminée dans son périmètre : usage local et supervisé, sur de petits lots.** L'économie et l'usage autonome sur un gros projet ne sont pas démontrés. Le contre-audit indépendant a trouvé deux régressions, F01 et F02, corrigées puis validées.

| Critère | Statut |
|---|---|
| Code et tests locaux, Windows | PASS |
| CI du dernier commit | Voir la description de la PR #15 |
| Usage réel | PARTIEL : trois petits lots livrés sur cinq essais, avant les lots S0 à S3 |
| Usage réel depuis les lots S0 à S3 | PASS : quatre livraisons sur quatre, sur deux petits lots différents |
| Refus réel d'un défaut volontaire | PASS sur deux cas simples, dont un livré après correction simulée |
| Reprise réelle après une coupure pendant la relecture | PASS sur un essai, code non redemandé |
| Bascule réelle, retour après un reset, PR distante | NOT_RUN |
| Économie face à Claude seul | Non démontrée : 2 appels et 59 s contre 1 appel et 13 s |
| Surcoût face à deux IA avec la même relecture, sans Orchestrator | Mesuré une fois : +8,4 s, même nombre d'appels, dont environ 3 s de travail local. Aucune économie |
| Relecture à effort bas des petits lots | Désactivée par défaut. Défaut volontaire détecté une fois sur une, avec une remarque fausse en plus |

Mesures, limites et protocole de recette : [rapport, section 9](audit-reprise-pr15.md#9-lots-s0-à-s3--résultats). Métrologie et comparatif : [section 10](audit-reprise-pr15.md#10-métrologie-et-comparatif).

Tout ce qui suit est historique et décrit des versions antérieures.

## Candidat universel à sélection locale

**Décision en attente de recette native.** [Audit des suppressions et garanties](selective-audit.md).
Le contrôleur ne requiert ni Node, ni Graphify, ni Doctor. Le profil de
confiance fournit les chemins, les règles par technologie et les commandes.

103 tests réussis sous Linux, compilation Python réussie. Trois dépôts Git
jetables ont été pilotés par `cli.main(["--prompt", objectif])` après
configuration. Chaque exécution a conservé la branche et produit le contenu
attendu dans l’index. Un contrôle facultatif absent a produit NOT_RUN. Le plan,
le développeur et l’audit étaient simulés, le dépôt, le worktree et les
commandes de validation étaient réels.

| Projet | Validation | Contexte observé |
|---|---|---|
| Python | import et assertion Python avec -B | Règles communes et Python, liste sécurité en revue |
| JavaScript | require et assert.strictEqual sous Node | Règles communes et JS, aucune liste ECC |
| Extension .xyzzy inconnue | git grep --cached | Règles communes seules, aucune liste ECC |

La vérification réelle Codex a reconnu la session ChatGPT, puis échoué
avec code 1 et HTTP 451 lors de la lecture de la liste de sécurité en dépôt
jetable. Aucun compteur de tokens. Claude Code absent et prévol de facturation
non satisfait. Windows avec les deux abonnements, basculement réel, quotas,
Graphify, livraison distante du projet exercé et économie de tokens restent
NOT_RUN. Les tests de basculement, verrou, refus, correction et reprise avec
fournisseurs simulés ne remplacent pas cette campagne.

### Coût initial

Trois installations hors ligne par version sous PowerShell 7.7.1 Linux, ordre
tournant, profils temporaires neufs, puis désinstallation et vérification du
répertoire géré vide. L’ancien ZIP était fourni localement. Temps et CPU
incluent le démarrage PowerShell. Taille mesurée hors copie source, variable
selon la longueur du chemin du relais.

| Version | Temps ms médiane [min–max] | CPU avec enfants ms médiane [min–max] | Octets installés |
|---|---:|---:|---:|
| daeda77 | 908 [781–1030] | 923 [794–1017] | 327 |
| b214b66 | 1631 [1573–1781] | 1630 [1617–1835] | 41304561 |
| Sélectif | 820 [819–1052] | 858 [809–1071] | 685 |

### Essai contrôlé sous Linux

Chaque essai utilise le même scénario ControllerTests et le script `scripts/benchmark.py` de b214b66 exécuté par Python 3.12.14 avec `-B` depuis chaque arbre isolé (Sélectif = src 72e320ffe751b62accb0158792aeebad412ddd4d). Scénarios sans option, `--correction` et `--preflight`. Le quatrième scénario utilise le lot simple en remplaçant seulement l’objectif de `ControllerTests.go` par « Review authentication security and write answer ». Cinq passages par scénario et révision, ordre alterné et tournant. Processus et dépôt temporaires neufs, cache système non purgé, même HOME, catalogue déjà installé pour b214b66. Médiane [minimum–maximum], valeur seule si constante.

| Scénario | Version | Durée du lot ms | CPU arbre ms | RSS arbre Kio | Appels simulés | Caractères | Copies règle | Lectures règle | Octets lus Python |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| simple | daeda77 | 839 [793–1114] | 1046 [1022–1476] | 31984 [31416–32044] | 3 | 17374 | 2 | 1 | 3662020 |
| simple | b214b66 | 1112 [1019–1312] | 1459 [1333–1626] | 64464 [60648–65004] | 3 | 17228 | 2 | 1 | 46608620 |
| simple | Sélectif | 777 [652–953] | 1082 [866–1218] | 31992 [31084–32032] | 3 | 17043 | 2 | 1 | 3665069 |
| correction | daeda77 | 1178 [1033–1665] | 1432 [1137–1558] | 32484 [31932–32652] | 4 | 17828 | 2 | 2 | 3839483 |
| correction | b214b66 | 1523 [1247–1991] | 1732 [1392–2087] | 64500 [61552–64772] | 4 | 17603 | 2 | 2 | 46786083 |
| correction | Sélectif | 1158 [915–1405] | 1289 [1136–1666] | 32588 [32200–32600] | 4 | 17418 [17417–17418] | 2 | 2 | 3842532 |
| prévol | daeda77 | 930 [848–1361] | 1217 [1069–1538] | 32364 [31408–32584] | 3 | 19632 | 2 | 1 | 3686796 |
| prévol | b214b66 | 1369 [1289–1578] | 1629 [1496–1819] | 64752 [60008–65084] | 3 | 17376 [17375–17376] | 2 | 1 | 46633396 |
| prévol | Sélectif | 918 [879–997] | 1164 [1072–1310] | 32172 [31940–32460] | 3 | 17191 [17190–17191] | 2 | 1 | 3689845 |
| sécurité | daeda77 | 939 [747–1185] | 1275 [1106–1509] | 31792 [30800–31804] | 3 | 17479 [17478–17479] | 2 | 1 | 3656323 |
| sécurité | b214b66 | 1223 [940–1704] | 1650 [1231–2028] | 63748 [60320–64504] | 3 | 17425 | 2 | 1 | 46602923 |
| sécurité | Sélectif | 842 [747–1169] | 1229 [958–1484] | 31684 [30896–31800] | 3 | 17427 | 2 | 1 | 3659629 |

Les 60 lots ont atteint COMMITTED avec le fichier attendu. Chaque correction impose un échec puis une reprise. Le prévol imprime 2 048 caractères. La durée couvre uniquement le contrôleur. Le CPU total utilise la différence de `RUSAGE_CHILDREN` autour du processus complet, préparation, enfants et nettoyage compris. Le pic mémoire est le maximum observé de la somme des RSS du processus et de ses descendants (psutil, pause de 5 ms entre mesures). Les pages partagées peuvent être comptées plusieurs fois et les processus très courts peuvent échapper à la mesure.

Une exécution additionnelle séparée par cellule avec `strace -qq -yy -s 0 -e trace=read,readv,pread64,preadv` mesure les lectures non vides d’AGENTS.md et le total des octets lus sur fichiers par le contrôleur Python, modules et préparation inclus. Hors descendants, pages mappées et I/O physiques. Les copies de règle dans les prompts sont comptées séparément. CLI simulées, aucun appel fournisseur, hook ou sous-agent natif. Tokens d’entrée, de cache, de sortie, lectures internes et qualité des modèles NOT_RUN. Le nombre de caractères ne mesure pas les tokens.

Les commandes Git passent de 66 à 60 en simple et sécurité, de 90 à 79
avec correction et de 69 à 62 au prévol. Les traces montrent 42 321 537
octets lus sur les fichiers ECC de b214b66 par lot, contre zéro en sélection
neutre et 257 en sécurité. Une règle de 8 015 octets est transmise au plan et
au développeur. La correction relit le fichier pour contrôler les instructions
mais ne le retransmet pas dans la session confirmée.

Les médianes de temps, CPU et RSS baissent dans les quatre scénarios face à
b214b66. Le cas sécurité transmet deux caractères supplémentaires pour donner
les six contrôles complets au lieu d’une phrase isolée. Face à daeda77, le CPU
du lot simple augmente de 36 ms et le RSS observé augmente de 8 Kio en simple
et 104 Kio en correction. Les plages se chevauchent. Aucun gain systématique
face à cette référence ne peut être conclu. Sur ces mêmes cas, le nombre de
commandes Git et le volume de texte diminuent. Le nombre d’appels et les
lectures de règles restent identiques. La cible de 70–80 % n’est pas démontrée.

## Historique du candidat ZIP b214b66

### Lot ECC sur la branche de certification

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

Pour chaque exécution native autorisée suivant le [guide Windows](../windows.md),
`python -B scripts/native_evidence.py ID` lit le journal en lecture seule et
affiche les compteurs rapportés par appel sans sorties brutes. RECORDED indique
l'existence d'un journal, pas une certification. Les appels sans compteur gardent
une valeur absente. Ne pas additionner les tokens de cache en double. Les appels
interrompus avant journalisation peuvent manquer. Vérifier la provenance du poste
et les reçus indépendamment avant de conclure.
