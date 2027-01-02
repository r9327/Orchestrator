# Configuration

Deux fichiers, deux rôles :

- la **politique** est le fichier de confiance d'un projet : dépôt, branche, fichiers, contrôles et livraison autorisés. Elle reste hors du dépôt ([installation](windows.md)) ;
- `~/.config/agent-orchestrator/config.json` contient vos préférences : modèles, limites, outils. Il est facultatif et relu à chaque lancement. `XDG_CONFIG_HOME` change son dossier.

## Les champs de la politique

| Champ | Effet | Défaut |
|---|---|---|
| `repo`, `branch` | Dépôt et branche de travail autorisés | Obligatoires |
| `commands` | Commandes de validation, dans l'ordre | Obligatoire |
| `paths` ou `perimeter` | [Fichiers que la tâche peut changer](#fichiers-autorisés) | Obligatoire |
| `rules`, `scoped_rules` | [Consignes du projet](#consignes-du-projet) | Celles du dépôt seulement |
| `checks`, `targeted` | [Contrôles supplémentaires](#contrôles-locaux) | Aucun |
| `criteria`, `planning` | [Critères et plan](#plan-et-critères) | `auto` |
| `batches`, `batch_paths`, `pipeline` | [Plusieurs étapes](#plusieurs-étapes) | Une seule étape |
| `commit`, `publish`, `ci_wait_seconds` | [Livraison](#livraison) | Modifications indexées, sans commit |
| `profile`, `complex`, `critical`, `light_audit`, `escalate`, `efforts` | [Modèles et efforts](#modèles-et-efforts-par-phase) | Profil économique |
| `quota_wait_seconds` | [Attente du quota](#quota-et-abonnements) | 21600, soit six heures |
| `skills` | [Fiches de conseils](#fiches-de-conseils) | `off` |
| `capabilities` | [Capacités exigées](#capacités-exigées) | Aucune |
| `docs` | [Documentation publique](windows.md#documentation-de-bibliothèques) | Rien n'est demandé |

## Modèles

Chaque IA peut avoir son modèle pour `research` (plan et relecture) et `implement` (écriture). Un profil nommé peut les remplacer, et la politique le choisit avec `profile` :

```json
{
  "default_profile": "balanced",
  "profiles": {
    "balanced": {"description": "Use the preferred model of each agent", "models": {}},
    "strong": {"description": "Use selected models for harder tasks", "models": {"claude": "sonnet", "codex": "MODEL_NAME"}}
  },
  "agents": {
    "claude": {"preferred_models": {"research": "opus", "implement": "sonnet"}}
  }
}
```

Un modèle du profil passe avant `preferred_models`. `preferred_model` sert de repli pour les deux rôles. Sans réglage, la CLI prend son propre défaut. `native` et `economical` existent toujours. Sans `profile`, `default_profile` s'applique et doit nommer un profil existant.

Seuls `claude` et `codex` se configurent : un autre nom est refusé au lancement, sauf avec `"enabled": false`. Pour chacun, `command`, `label`, `args`, `task_args`, `model_args` et `effort_args` remplacent les valeurs intégrées, avec les repères `{task}`, `{model}`, `{effort}`, `{agent}` et `{mode}`. Chaque élément d'une liste reste un seul argument, sans shell. `CODEX_BIN` et `CLAUDE_BIN` donnent le chemin absolu d'un exécutable natif : `.cmd`, `.bat` et `.ps1` sont refusés. L'ancien réglage `parser` est refusé s'il nomme un autre format, car la réponse est toujours lue au format de la CLI.

Les tokens annoncés par les CLI sont gardés dans `~/.local/share/agent-orchestrator/usage.sqlite3` (ou sous `XDG_DATA_HOME`), sans demande ni réponse. Un compteur absent n'est pas un zéro.

### Modèles et efforts par phase

Un profil peut contenir `phases`. Chaque phase donne, pour chaque IA, ses choix `[modèle, effort]` approuvés, par ordre de préférence :

```json
{"profiles": {"mine": {"phases": {
  "implement": {"claude": [["sonnet", "medium"]], "codex": [["gpt-6.2-sol", "medium"]]},
  "audit": {"codex": [["gpt-6.2-sol", "medium"]], "claude": [["sonnet", "medium"]]}
}}}}
```

Les phases sont `plan`, `implement`, `complex`, `correction`, `escalation`, `audit`, `light_audit` et `critical_audit`. Le profil intégré `economical` les remplit avec des efforts bas et moyens. Il s'applique, sauf si la politique donne `profile`, ou si `config.json` donne un autre profil par défaut que `native` ou un modèle préféré.

Ces champs de la politique décident. Aucun modèle ne classe le travail :

| Champ | Effet |
|---|---|
| `complex` | `true` utilise la phase `complex` et un plan séparé |
| `critical` | `true` utilise la phase `critical_audit` |
| `light_audit` | `true` laisse la phase `light_audit`, à effort bas, relire un petit changement ordinaire. `false` par défaut : elle a trouvé le défaut volontaire dans un essai réel, ce qui ne prouve pas sa qualité générale |
| `escalate` | `true` permet un essai plus fort quand une correction laisse le même échec. La tâche s'arrête ensuite avec une explication. Toutes les relectures refusées comptent comme un seul échec |
| `efforts` | Efforts permis, `["low", "medium"]` par défaut. Ajouter `"high"` ou plus pour l'autoriser |

Un choix n'est sauté que si son modèle est refusé ou sans quota. S'il n'en reste aucun, l'appel ne part pas. Un modèle refusé est réessayé après 24 heures. `CLAUDE_CODE_EFFORT_LEVEL` est retiré des appels dont l'effort est approuvé, car il le remplacerait. Le journal garde l'effort demandé, et le modèle observé quand la CLI l'annonce. Aucune CLI ne confirme l'effort appliqué.

### Limites d'appels

Une tâche lance au plus quatre appels, ou trois par étape de la politique si c'est davantage. Dans `config.json`, `max_task_calls` et `max_task_peers` changent la limite d'appels et celle d'IA distinctes. Une limite que vous fixez n'est jamais modifiée. Un appel dure au plus 7200 secondes.

### Ce que chaque IA charge

Les appels ne chargent pas les extensions facultatives. Les règles du dépôt et les outils pour lire, modifier et tester restent. Vos réglages personnels ne sont jamais changés.

- **Codex** reçoit des options `-c` qui coupent plugins, applications, skills, hooks, mémoires et sous-agents.
- **Claude** reçoit `--tools` avec les seuls outils pour lire, modifier, chercher et lancer des commandes, `--strict-mcp-config`, `--setting-sources project,local`, `--disable-slash-commands`, `--disallowedTools Agent`, et des réglages qui coupent tous les hooks et `apiKeyHelper` : un programme déclaré par le dépôt ne démarre pas avec une IA. Les définitions des autres outils faisaient 59 % de ce que chaque étape envoie avant tout travail (`python scripts/base_context.py` le mesure sans IA).
- **Web.** Claude n'a aucun outil web. Codex garde le sien, car son bac à sable ne peut pas toujours lire les bibliothèques installées sur le PC : une relecture a trouvé ainsi un vrai défaut. Les relectures avec recherche web ont coûté deux à six fois plus que la relecture médiane. Le relecteur a donc pour consigne de n'y recourir que pour un fait dont dépend son verdict. L'option `-c web_search="disabled"` dans ses `args` le coupe.
- Pour recharger ou couper quelque chose, écrire les listes `args` complètes de cette IA dans `config.json`.
- Les serveurs MCP de votre `config.toml` de Codex et ceux du `.codex/config.toml` d'un dépôt sont coupés par leur nom à chaque appel. Si un projet est marqué `untrusted` dans Codex, celui-ci ignore son `AGENTS.md` : le moteur envoie alors les règles lui-même.

Quand une IA n'envoie rien pendant une minute, un message dit depuis combien de temps, puis se répète chaque minute. L'appel n'est ni coupé ni relancé : un silence n'est pas une panne, et la réponse peut déjà être payée. Le plus long silence est gardé avec les mesures de l'appel.

Un appel de Claude s'arrête après 80 tours (`--max-turns`). Codex n'a pas cette option. Pour les deux, la même action qui échoue six fois sans changement de fichier arrête l'appel. Un arrêt a un nom, garde la session et le worktree, et ne relance jamais un appel seul. Un appel de Claude est aussi arrêté si un autre modèle que celui approuvé répond. Codex ne dit pas quel modèle a répondu : une substitution n'y est pas visible.

### Secrets et environnement

Une IA ne reçoit pas les variables de l'ordinateur qui portent un réglage de facturation, dont le nom contient un mot comme TOKEN, SECRET, PASSWORD, CREDENTIALS, KEY, PASS ou PAT, ni dont la valeur est une adresse avec mot de passe, comme `DATABASE_URL`. Un proxy garde son adresse, nécessaire à la connexion. Un secret sous un autre nom n'est pas reconnu. Les contrôles approuvés gardent tout l'environnement, et les valeurs exactes de ces variables, à partir de 8 caractères, sont masquées dans leur sortie avant qu'une IA la lise.

`ORCHESTRATOR_REPO` peut nommer un dépôt ou un worktree, en chemin absolu, hors du dossier personnel : il s'ajoute à ce dossier. Sous Windows, le moteur doit pouvoir créer un « Job Object » imbriqué, sans quoi rien ne démarre, et un développement par Codex est refusé avant l'appel si son bac à sable ne peut lancer aucun programme. Une sortie de Git de plus de 2 Mio est refusée.

## Fichiers autorisés

`paths` donne les fichiers exacts. Pour réutiliser une politique avec plusieurs objectifs, la remplacer par `perimeter`, une liste de fichiers exacts et de dossiers finissant par une barre oblique, comme `["src/", "setup.cfg"]`.

- Si l'objectif ou les étapes nomment des fichiers par leur chemin, seuls ceux-là sont autorisés, même s'ils sont seulement cités.
- S'ils n'en nomment aucun, tout le périmètre est autorisé, jamais plus. Le garder aussi étroit que possible.
- Un chemin hors du périmètre est refusé avant tout appel. Commandes, contrôles, critères et fichiers protégés ne changent jamais avec l'objectif.

**Tests existants.** Ils sont verrouillés, pour qu'une IA ne puisse pas faire passer son travail en changeant ce qui le vérifie.

- Pour en laisser modifier un, écrire son chemin exact, comme `"paths": ["src/calcul.py", "tests/test_calcul.py"]`. Un dossier comme `tests/` ne suffit pas : il permet seulement d'ajouter de nouveaux tests.
- Avec `perimeter`, le nommer dans l'objectif. Son chemin exact dans le périmètre suffit seulement si l'objectif ne nomme aucun fichier. Avec `batch_paths`, l'écrire dans la liste de l'étape qui le modifie.
- Aucun ne peut être supprimé ni renommé. Un test dont une commande ou un contrôle donne le chemin, et `conftest.py`, restent protégés dans tous les cas.
- La simulation montre dans `existing_tests` ceux qui sont modifiables, et le développeur reçoit la même liste. La relecture nomme chaque test existant modifié et doit vérifier qu'aucune vérification n'a été retirée ou affaiblie. C'est alors la protection principale : ne nommer que les tests à changer.
- Un travail qui touche un test verrouillé est refusé avant les contrôles. Le message nomme le fichier, et l'appel reste compté. Remettre ce fichier dans son état d'origine puis reprendre la tâche : le développement n'est pas payé une seconde fois. Exception : une étape écrite en avance avec `pipeline` est alors développée de nouveau à son tour.

**Fichiers toujours protégés.** Aucune tâche ne peut les changer, même si `paths` les nomme :

- les règles du projet et ce qu'elles importent, et tout fichier nommé par une commande ou un contrôle approuvé ;
- `conftest.py`, `pytest.ini`, `pyproject.toml`, `.gitignore`, `.gitattributes`, `.gitmodules`, les fichiers `.env*`, les clés et les identifiants ;
- le contenu de `.github`, `.claude`, `.codex`, `.venv`, `node_modules`, `build` et `dist`.

Le développeur reçoit cette liste. La simulation montre dans `locked_paths` les chemins approuvés qui sont protégés. Si tous le sont, la tâche est refusée avant tout appel.

Un objectif peut aussi nommer son sujet sans chemin. Un mot qui est le nom d'un fichier (`prices` pour src/prices.py), ou écrit comme du code (`total_price`, `TotalPrice`, `total()`), est cherché localement dans les dossiers ouverts. S'il donne un à trois fichiers, la demande est tenue pour étroite ([plan](#plan-et-critères)). Les règles de ces fichiers sont envoyées en entier, et les autres règles du périmètre sont nommées, avec l'ordre de lire chacune avant de modifier ce qu'elle régit. Si rien ou trop est trouvé, toutes les règles sont envoyées. Cette recherche ne coûte aucun appel et ne change jamais ce qui peut être écrit. La simulation la montre dans `located`.

## Consignes du projet

Les règles qui s'appliquent aux fichiers sont incluses d'office : `AGENTS.md`, ou `AGENTS.override.md` à côté, `CLAUDE.md` et `.claude/CLAUDE.md`, à la racine et dans chaque dossier. Les imports `@fichier` d'un `CLAUDE.md` sont suivis dans le projet. Un import absent, ignoré, extérieur ou qui est un lien est nommé à l'IA, jamais lu.

Les consignes propres à une technologie s'ajoutent dans la politique :

```json
{
  "rules": ["docs/contracts.md"],
  "scoped_rules": {
    "*.ts": "docs/typescript.md",
    "db/*.sql": "docs/database.md"
  }
}
```

Les fichiers sont relatifs au dépôt, en UTF-8. Les motifs suivent `fnmatch` de Python : casse respectée, barres obliques, et une étoile peut traverser les dossiers. Les règles trouvées rejoignent le contexte du plan et du développeur. Une règle qui est un lien ou que Git ignore est refusée. Ne pas y mettre d'identifiants.

Aucune IA ne peut modifier ces fichiers, même inactifs, ni leurs imports, `.claude` ou `.codex`. Le `AGENTS.md` de la racine n'est pas renvoyé à Codex, qui le charge lui-même avec une limite portée à 1 Mio. Il l'est quand un `AGENTS.override.md` le remplace, ou si vos `args` de Codex ne contiennent pas `project_doc_max_bytes=1048576`. Claude le reçoit toujours.

## Contrôles locaux

`commands` reste obligatoire. `checks` ajoute des contrôles. Chacun a un nom unique, une étape (`stage`), des arguments exacts (`argv`), et si besoin un dossier (`cwd`) dans le dépôt, un délai en secondes (`timeout`, 1 à 3600), `required` (vrai par défaut) et `needs`, les noms de contrôles précédents. Le code de sortie décide. Si le programme écrit son verdict en JSON, ajouter `"json": true` : `{"status": "PASS"}` est alors exigé en plus du code 0 (READY convient aussi pour un contrôle nommé `plan`). Sans ce champ, le JSON n'est pas lu. Un contrôle ne répète pas une commande de `commands` : la politique serait refusée. Choisir un contrôle lance aussi ceux dont il a besoin, dans l'ordre approuvé. Un contrôle `before` ne peut pas dépendre d'un plus tardif : un tel profil est refusé avant toute modification.

```json
{"checks":[
  {"name":"env","stage":"before","argv":["python","-m","pip","check"]},
  {"name":"module","stage":"target","paths":["app/*"],"argv":["python","-m","unittest","tests.test_app"]},
  {"name":"rapport","stage":"final","argv":["python","outils/verifier.py"],"json":true}
]}
```

Par défaut, tous les contrôles choisis et finaux tournent. Pour les étapes intermédiaires seulement, `targeted: true` se limite aux contrôles `target` concernés et aux `always`. Un fichier inconnu ou un changement de dépendance ou de configuration élargit la sélection. Le profil final tourne toujours avant la livraison. Les résultats avec des commandes ajoutées ne sont pas réutilisés. La fin d'une sortie sert au diagnostic, jamais d'autorisation. Un outil facultatif absent donne NOT_RUN. Un contrôle obligatoire qui n'est pas PASS empêche l'acceptation.

Utiliser l'interpréteur absolu d'un environnement virtuel, et un contrôle `before` obligatoire pour sa version et ses dépendances. Sous Windows, `["py","-3.13","-X","utf8","-m","unittest","discover","-s","tests"]` convient à un projet Python, après vérification de l'interpréteur. Aucun identifiant ni cache n'est copié. Des exemples pour les outils courants sont dans [usage](usage.md#contrôles-dun-projet).

**Graphe de code.** Un contrôle `before` nommé Graphify peut lancer un générateur approuvé, sans IA. Il faut un `graphify-out/graph.json` valide avec des nœuds pour obtenir PASS. `refresh_graph: true` sert aux changements de structure. Le générateur doit écrire le graphe pendant son exécution : s'il laisse l'ancien intact, il est relancé une fois sans lui, puis le résultat est UNVERIFIED. Sans `paths` sur ce contrôle, tout changement périme le graphe. Avec `paths`, seul un fichier concerné, le générateur ou le graphe le fait. Aucun outil de graphe n'est installé.

### Paquets Python installés en mode modifiable

Une telle installation pointe vers le dépôt principal : les tests d'un worktree pourraient importer l'ancien code. Avant les contrôles, le Python de chaque commande approuvée dit, avec ses propres options, depuis quels dossiers il importe. Les commandes reçoivent alors un `PYTHONPATH` qui commence par les mêmes dossiers du worktree. Si la racine contient un `pyproject.toml` ou un `setup.py`, `src` suit, ou la racine sans dossier `src`, puis votre propre `PYTHONPATH`.

Certaines installations ne peuvent pas être déplacées ainsi : paquet installé sous un autre nom que son dossier, mode strict de setuptools, commande avec `-E` ou `-I`, ou autre outil dont le crochet d'import nomme le dépôt principal. Un module retiré ou renommé par le travail est aussi refusé si Python le trouverait encore là : un dossier sans `__init__.py` est complété par celui du dépôt principal. Un Python qui ne répond pas en 20 secondes ne prouve rien non plus. La tâche s'arrête alors au début des contrôles et garde le travail. Installer le projet sans `--editable` pour ce Python, puis reprendre : un développement terminé est seulement contrôlé.

Le Python d'un programme installé par pip, pipx ou uv est lu dans ce programme, où qu'il soit. Les lanceurs qui cachent leur Python, comme `uv run`, un script shell ou `make`, et un crochet qui calcule son dossier sans le stocker ne sont pas reconnus : nommer le bon dossier dans la commande.

### Modifications cachées à Git

`git update-index --assume-unchanged` et `--skip-worktree` disent à Git d'ignorer les modifications d'un fichier : les tests pourraient lire autre chose que ce qui est relu. À la capture, Git lit le contenu de chaque fichier du worktree, quels que soient sa marque, sa taille ou sa date. Ensuite, ou dans votre propre dépôt, chaque étape refuse une telle marque et nomme le fichier. Un « sparse checkout » utilise la même marque, il est donc refusé aussi. Un moniteur de fichiers n'est jamais interrogé.

### Ce qui ne peut pas être livré

Une capture est refusée, et le travail gardé, si elle contient un autre dépôt Git, ou un nouveau lien absolu, qui sort du worktree ou qui passe par une jonction Windows. Un lien que Git écrit comme un fichier texte, sa forme habituelle sous Windows, est suivi de la même façon. Les contrôles liraient sinon des fichiers absents de la livraison. Un dépôt nommé par l'environnement, comme dans un hook ou un alias Git, est ignoré. Les objets remplacés par `git replace` ne sont pas suivis.

La configuration Git de la machine et du dépôt est tenue pour fiable, ses hooks aussi. Un filtre `clean`, comme celui de Git LFS, enregistre un autre contenu que celui lu par les contrôles. Après la capture, une modification qui garde la taille et la date d'un fichier n'est pas vue sous Windows.

### Données hors de Git

Une validation enregistrée couvre aussi le contenu des exécutables approuvés, la liste des paquets Python à côté d'un interpréteur avec la taille et la date de leurs fiches, le contenu de chaque fichier ou dossier nommé par un chemin absolu dans une commande, et les fichiers ignorés du worktree. Si l'un change, les contrôles sont refaits localement. Une relecture réussie est gardée si l'arbre et les résultats restent les mêmes : aucun appel n'est dépensé. Si un contrôle, même facultatif, donne un autre résultat une fois le travail intégré, rien n'est enregistré dans Git : remettre sa donnée, puis reprendre. Une donnée nommée dans une commande et modifiée pendant les contrôles n'est pas prouvée non plus.

Au-delà de 5 000 fichiers ou de 64 Mio, l'empreinte n'est pas calculée. Les dépendances d'un outil autre que Python ne sont pas connues non plus. Dans ces cas, les contrôles tournent de nouveau avant toute réutilisation. Nommer chaque autre donnée extérieure par un chemin absolu : rien d'autre n'est inspecté sur la machine.

Les fichiers ignorés par Git peuvent aider un test et ne sont jamais livrés : le relecteur reçoit les 30 premiers noms et le nombre des autres, sauf les caches. Un fichier ignoré changé par un autre programme pendant un test n'est pas remarqué, car les caches normaux des tests changent aussi.

### Capacités exigées

Limiter `capabilities` aux noms utiles, préfixés par `tool:`, `mcp:`, `plugin:`, `skill:`, `agent:`, `command:` ou `hook:`. Une capacité marquée `required` doit être AVAILABLE pour l'IA qui va travailler, dans son dépôt du moment. C'est vérifié avant chaque plan, développement et relecture. Une IA qui ne l'a pas ne reçoit aucun rôle. L'autre est utilisée si le profil le permet, sinon la tâche s'arrête et nomme ce qui manque. Seules les entrées `tool:` peuvent être prouvées. Un plugin, un serveur MCP ou un skill configuré n'est pas une preuve : l'exiger bloque toujours. Rien n'est installé ni transmis d'une IA à l'autre.

## Plan et critères

```json
{
  "criteria": ["Export the constant 42 and pass the approved assertion"],
  "planning": "auto"
}
```

Avec un à trois fichiers connus, des critères, une seule étape, aucune publication et les deux IA prêtes, `auto` réunit un plan court et le développement dans un même appel. L'autre IA fait la relecture obligatoire. Des critères vides ou mal formés bloquent avant tout appel.

Les fichiers sont connus quand `paths` les donne, ou quand l'objectif les situe dans un dossier ouvert. Un plan séparé reste nécessaire sans critères, avec un dossier sans fichier trouvé, avec plus de fichiers, plusieurs étapes sans `batch_paths`, `complex` ou une publication. `planning: "full"` l'impose pour une tâche complexe ou risquée, même sur peu de fichiers. La voie dépend du contrat approuvé et des disponibilités, pas de la difficulté réelle, et aucun modèle n'est appelé pour classer. L'état montre `planning` : `inline` ou `separate`. Relecture, validation, périmètre et budget sont identiques sur les deux voies.

## Plusieurs étapes

`batches` contient des consignes ordonnées pour un même objectif. Une étape demande deux appels (développement avec plan court, relecture), trois avec un plan séparé. Sans `max_task_calls`, la limite est de trois appels par étape, quatre au moins. Corrections et nouveaux essais puisent dans ce même budget.

Un nouveau lancement, ou sa simulation, est refusé si la limite est sous le nombre d'appels nécessaires sans correction. Le message donne ce nombre, celui avec une correction et la ligne `max_task_calls` à écrire. Avant chaque plan et chaque relecture, le contrôleur vérifie que la suite peut être payée : une étape n'est pas enregistrée si les suivantes ne peuvent pas finir. Un appel jamais lancé ne coûte rien.

`batch_paths` donne à chaque étape sa part des fichiers. Une étape de un à trois fichiers n'a alors pas besoin de plan séparé.

```json
{
  "batches": ["Fix the rounding", "Fix the export"],
  "batch_paths": [["src/price.py"], ["src/export.py"]],
  "commit": true,
  "pipeline": true
}
```

`pipeline` affirme que ces étapes ne dépendent pas l'une de l'autre. Le développeur écrit alors la suivante pendant que l'autre IA relit la première. Les appels sont les mêmes, seule l'attente est plus courte. Les fichiers ne doivent pas se recouvrir et les commits doivent être permis, sinon la politique est refusée. Coupé par défaut : le gain n'est mesuré que sur des appels simulés. Dans le doute sur une dépendance, le laisser coupé. Si un fichier existant de l'étape suivante nomme un module de l'étape en cours, les deux se suivent.

Deux petits changements qui partagent les mêmes contrôles coûtent un développement et une relecture s'ils forment une seule étape : les y écrire tous les deux, avec un critère chacun, sur trois fichiers au plus. Ils partagent alors un commit, et un refus retient les deux.

## Relecture obligatoire

L'IA qui n'a rien écrit relit l'arbre validé, avec l'objectif et les preuves locales. Toute IA qui a changé une partie de la livraison, à cette étape ou avant, en est exclue, et une seconde ne peut pas continuer le travail de la première. Rien ne permet de l'éviter : `"independent": false` est refusé. Si le relecteur n'est pas disponible, le travail validé attend.

La relecture donne des constats séparés sur sept sujets : objectif, conformité, régressions, code mort, doublons, complexité et performance. PASS exige que chacun nomme un fichier du dépôt ou un contrôle réussi, et qu'un au moins nomme un fichier modifié. Un sujet NOT_RUN empêche l'approbation. C'est la référence qui est vérifiée, pas la vérité du propos.

Le relecteur reçoit le diff sous 12 000 caractères, sinon le nom des fichiers modifiés. Les petits fichiers y sont montrés en entier. Les petits fichiers de règles et les fichiers voisins sont envoyés aussi, 12 000 octets en tout : règles approuvées et fichiers normaux suivis par Git seulement, jamais un lien ni un nom qui annonce un secret. Les voisins qui ne tiennent pas, parmi les 20 premiers, sont nommés. Il peut ouvrir tout autre fichier. Chaque test indique la version de son Python ou de son Node, sinon UNKNOWN.

Une réponse mal formée fait refaire la seule relecture, une fois par lancement, puis bloque. Un refus renvoie la même tâche en correction, validation et nouvelle relecture. Le développeur reçoit les constats, et le relecteur les trois derniers refus avec le nom des fichiers changés depuis. Le changement complet est donné de nouveau et rejugé : une relecture précédente n'approuve rien. Une relecture refusée suivie d'une correction réussie demande normalement cinq appels, plan compris.

La relecture légère (`light_audit`) garde les sept sujets et le même reçu. Elle demande trois fichiers texte et 60 lignes modifiées au plus, une étape et aucune publication. Elle ne juge jamais une tâche complexe ou critique, un sujet sensible, une correction, ni un arbre dont la première relecture était inutilisable.

Le reçu est lié à l'arbre, aux contrôles, au relecteur appelé et à son indépendance.

## Livraison

Par défaut, le résultat est STAGED : modifications indexées, sans commit. `commit: true` permet les commits locaux et il est obligatoire avec plusieurs étapes.

`publish` est facultatif. Il demande `url` (adresse exacte de push de `origin`), `checks` (noms exigés) et `base_sha` (base de la PR, figée). `base_branch` vaut `main` par défaut. `head_sha` ne sert que si la branche distante part d'un autre commit que la première étape. Sans `checks` ni `base_sha`, ou avec une autre adresse, la tâche est refusée avant tout appel, et par la simulation aussi. Seules une branche de travail existante et une PR du même dépôt sont acceptées. Le dépôt distant doit être celui de la CLI GitHub et permettre le push. Une information de PR absente ou périmée bloque le push.

Plusieurs étapes font un seul push, du dernier commit, sans jamais forcer, et refusé si la branche a bougé. Aucune PR n'est fusionnée. Seuls comptent un SHA et une base identiques, avec des contrôles réussis. `ci_wait_seconds`, de 0 à 3600, règle l'attente de la CI (165 par défaut, 0 lit le dernier résultat). Le verrou du dépôt est libéré entre deux lectures. Un contrôle en attente se relit en reprenant la même tâche. Un contrôle exigé en échec termine la livraison par `FAIL`, et une correction demande une autre tâche approuvée.

Après le commit, les worktrees temporaires inchangés sont retirés sans forcer. Relire à la main ceux qui restent. Un fichier ignoré sans rapport est permis, un chemin ignoré en conflit est refusé.

## Reprise d'une tâche

Reprendre avec la même tâche, le même objectif, le même dépôt et la même politique. L'objectif est à redonner, car seule son empreinte est gardée, avec les références Git, l'identifiant de session et la phase.

Le worktree est gardé. Une session native n'est reprise que si la CLI a donné son identifiant. Une session perdue efface cet identifiant pour l'essai suivant. Un changement d'IA commence une nouvelle conversation dans le même worktree. La réponse d'une IA est enregistrée dès la fin de son programme, avant la lecture de son quota, et une reprise l'utilise sans nouvel appel. Seul un arrêt pendant que l'IA travaille, ou juste avant cet enregistrement, perd une réponse. Trois échecs de suite avec le même arbre et les mêmes codes bloquent la suite. Le budget d'origine s'applique d'un lancement à l'autre. Un commit de base changé demande une relecture humaine.

Un worktree livré n'est retiré que s'il est propre et que son arbre est celui du commit. Une intégration interrompue continue à la reprise, sous la politique d'origine, et n'indexe que l'arbre validé. Si Git a été tué pendant l'écriture des fichiers, la reprise les complète, sauf si l'un contient autre chose que son ancien ou son nouveau contenu : elle le nomme alors et ne change rien. Un Git tué peut aussi laisser `.git/index.lock`. Orchestrator ne le retire jamais, car un autre Git pourrait en être propriétaire.

## Quota et abonnements

Utiliser seulement des comptes d'abonnement, avec l'usage supplémentaire de Claude et la recharge automatique de Codex coupés. Rien n'est à déclarer et rien n'est jamais demandé.

**Protection contre un usage payant.** Les clés API et les fournisseurs de remplacement sont retirés de l'environnement des IA, et une clé qui pourrait payer arrête le lancement. Un appel qui signale un usage payant, des crédits utilisés ou un compte qui permet le dépassement est arrêté aussitôt et sa réponse refusée. Le message dit quoi couper. Ensuite, relancer la même tâche suffit : l'ancien refus est oublié et le compte relu. Orchestrator ne change jamais les réglages de facturation.

**Attente automatique.** `quota_wait_seconds` borne l'attente d'un lancement : 21600 par défaut, le maximum, ce qui couvre une fenêtre de cinq heures ; 0 arrête tout de suite. Une échéance plus lointaine, comme celle d'une semaine le plus souvent, arrête la tâche. Le verrou du dépôt est libéré pendant l'attente et les disponibilités sont relues après.

| Situation | Ce qui se passe |
|---|---|
| Refus de Claude avec une date | Appels permis 30 secondes après la date, un par tâche en cours. Un nouveau refus donne la nouvelle date |
| Refus sans date, reçu après sa propre date ou de type inconnu | Un seul appel d'essai une heure plus tard, pour toutes les tâches de l'ordinateur |
| Message de limite non reconnu | `unrecognized_limit`, sans parler de facturation ni inventer de date, réessayé une heure plus tard |
| Refus de Codex | Réglé par la lecture suivante de son compte |
| Compte Codex illisible ou sans nom | `unverified` : indisponible jusqu'à une lecture réussie, retentée toutes les 30 secondes au moins |

L'essai est réservé avant de partir et tant qu'il tourne : un programme tué pendant l'essai laisse une attente normale, jamais une boucle. Un appel accepté met fin au refus. Un essai refusé sans aucun travail, pas même une action, ne compte pas dans les appels de la tâche. `--status` donne la prochaine date (`retry_at`). Les fenêtres enregistrées par une version plus ancienne suivent la même règle.

**Lecture des compteurs.** Entre deux phases, le contrôleur vérifie la connexion et lit les fenêtres de Codex par son serveur local, au plus toutes les cinq minutes. Claude n'offre pas de lecture sans appel : ses fenêtres et sa facturation viennent des événements du travail demandé. Ces événements sont lus pendant l'appel, une longue réponse ne peut donc pas les cacher. Dans un même flux, le dernier signal clair d'une fenêtre s'applique. Entre deux flux dont l'ordre est incertain, le refus s'applique. Une fenêtre annoncée permise avec un compteur plein bloque aussi. Les observations sont partagées entre les dépôts qui utilisent le même profil. Des dossiers `CODEX_HOME` ou `CLAUDE_CONFIG_DIR` distincts sont suivis à part, même sur un même abonnement.

**Choix de l'IA.** Le développement ne commence pas si une fenêtre récente laisse moins de 5 points au relecteur. Le développeur précédent est gardé quand les marges récentes diffèrent de moins de dix points, sur la fenêtre la plus serrée, sans additionner les quotas. Un avertissement peut changer la préférence sans exclure une IA. Chaque appel garde les compteurs d'avant et d'après avec leurs dates. La variation est inconnue, et non nulle, sans deux lectures récentes de la même fenêtre, et d'autres sessions peuvent y contribuer.

**Comptes.** Les preuves de chaque compte sont séparées, sous une empreinte et jamais son adresse. Une nouvelle connexion de Codex fait relire le compte aussitôt. Si l'état de Claude ne nomme aucun compte, son dernier refus reste valable après un changement. L'état est local et peut être en retard sur un usage hors d'Orchestrator.

## Fiches de conseils

`"skills": "auto"` envoie de courtes fiches de ce dépôt (`src/skill_cards/`) avec le travail qui leur correspond : sécurité, diagnostic et lenteur, limites et erreurs, et quatre fiches propres à une technologie : SQLite, Qt, Windows, interface web. Coupé par défaut (`off`) : [les essais](#quand-les-activer) ne prouvent pas encore un gain général. À activer pour une tâche qui s'y prête. Les fiches s'adressent de la même façon à Claude et à Codex.

Des règles locales choisissent, sans appel : de courtes listes de mots français et anglais, un indice et non une analyse. `CARDS` dans `src/skills.py` contient les listes exactes. Une fiche utile peut être manquée, et le travail continue comme sans `skills`. Seule une négation juste avant le mot, comme « ne pas optimiser », est comprise.

- Le **développeur** reçoit celles qui correspondent à la demande et à ses fichiers. Le **relecteur**, celles qui correspondent à la demande, aux fichiers et lignes modifiés, et aux lignes montrées qui les utilisent. L'IA qui planifie n'en reçoit pas.
- Deux fiches au plus chacun, 4 000 octets en tout, envoyées entières. Un travail dont tous les fichiers connus sont de la documentation n'en reçoit aucune.
- SQLite et Qt demandent deux choses. Le sujet : un mot de base de données dans la demande, un appel de base ou une instruction SQL principale en majuscules dans les lignes modifiées, un mot de Qt, ou un fichier Python ou Qt. Et la preuve de la technologie : la demande la nomme, ou un fichier nommé dans `paths` ou modifié l'utilise. Un dossier entier ou un fichier deviné ne prouve rien.
- Avec plusieurs étapes, le développeur n'en reçoit que si `batch_paths` donne les fichiers de chacune, et seul le texte de l'étape choisit, pour les deux rôles.
- Le choix est gardé pour toute l'étape et pour chaque version relue : une reprise ne repaie jamais un appel parce qu'une fiche a changé.

Une fiche est un texte vérifié par une empreinte dans le code. Elle n'ouvre ni outil ni permission, et la demande et les règles du projet passent avant. Une fiche modifiée, absente, en ligne seulement ou qui est un lien n'est pas envoyée, et le travail continue.

`-DryRun` montre `skills` pour chaque étape : nom, version, taille, raison et fiches écartées. `-Status ID` garde le reçu du développeur dans `skills` et celui de la dernière relecture dans `review_skills`. Avec plusieurs étapes, `skills_by_batch` garde les deux pour chacune. ADVISORY atteste l'envoi du texte, pas son effet. Les sources et la décision pour chaque fiche sont dans le [cahier #22](archive/roadmap/22-intelligent-skills.md#fiches-retenues).

### Quand les activer

`auto` vaut pour les sept : on ne choisit pas une fiche. Vérifier avec `-DryRun` que celle attendue part. Les notes sont sur 20, avec très peu de sessions : elles orientent, elles ne prouvent pas.

| Fiche | Essayer quand | Essais, sans puis avec la fiche |
|---|---|---|
| `diagnosis` | La cause d'un bug ou d'une lenteur n'est pas connue | 14 puis 18, sur une tâche. Encourageant |
| `security` | Une valeur venue d'un tiers atteint une commande, un chemin, une requête ou une page | 15,7 puis 20, sur une paire. Encourageant. Ses mots manquent [des demandes web](README.md#défauts-connus-non-corrigés) |
| `limits` | Des bornes, des arrondis, des reprises ou des échecs partiels comptent | 20 puis 20. Tâche trop facile, utilité à démontrer |
| `sqlite` | Écritures simultanées, migration ou sauvegarde | 20 puis 20. Tâche trop facile, utilité à démontrer |
| `qt` | Threads, fermeture de fenêtre ou longues listes | Réussie sans la fiche, utilité à démontrer |
| `windows` | Script PowerShell, encodage, remplacement ou suppression de fichiers | Réussie sans la fiche, utilité à démontrer |
| `web_ui` | États de chargement et d'erreur, clavier, réponses tardives | Réussie sans la fiche, utilité à démontrer |

L'ancienne option `ecc` est retirée : les fiches contiennent ses conseils. `"ecc": "off"` reste accepté, une autre valeur est refusée et renvoie à `skills`.
