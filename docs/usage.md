# Utiliser Orchestrator

Orchestrator fait développer une demande par une IA, lance les contrôles du projet, puis fait relire le résultat par l'autre IA. L'[installation](windows.md) est à faire une fois. Les réglages sont dans [configuration](configuration.md).

## Lancer une tâche

Avec le relais installé, une seule commande suffit. Le fichier de confiance donne le dépôt, la branche, les fichiers et les contrôles.

```powershell
& "$HOME\.agent-orchestrator\Orchestrator.ps1" -Prompt "Corriger le calcul des arrondis"
```

Pour une autre politique autorisée, tout indiquer :

```powershell
.\Orchestrator.ps1 -Repo C:\Projets\Exemple -Branch work/demo -Policy C:\Profils\demo.json -Prompt "Corriger le calcul des arrondis"
```

- Ajouter `-DryRun` pour contrôler Git et la configuration sans appel IA, écriture Git
  ou publication. L'authentification reste NOT_RUN durant ce contrôle.
- `-Status ID` affiche le dernier état. Pour reprendre, ajouter `-Resume ID`
  à la commande initiale avec le même objectif et le même profil.
  Après un arrêt, le rapport d'erreur donne la phase enregistrée (`phase`) et la
  commande de reprise (`resume`). Y remplacer SAME OBJECTIVE par l'objectif initial.
- `-Version` affiche le numéro de la version, `-Help` les options.
- Codes de sortie 0 pour l'étape demandée réussie, 1 pour CI rouge,
  2 pour syntaxe invalide, 3 pour blocage, 130 pour interruption Python.
- Par défaut, les modifications validées restent indexées. Activer explicitement les
  commits et la livraison selon [configuration](configuration.md). Le statut STAGED
  n'atteste aucune CI distante. Aucun push vers main.
- Les budgets sont ceux de config.json. Un lot demande deux appels, trois si le plan
  est séparé. Une reprise garde le budget de la tâche. Aucun ordonnanceur permanent.
- Pour enchaîner plusieurs tâches sans intervention, lister les étapes dans `batches`,
  avec `commit: true`. L'attente du quota est automatique, six heures au plus par lancement
  (`quota_wait_seconds`, 0 pour s'arrêter tout de suite). Sans
  `max_task_calls`, le plafond suit le nombre d'étapes. `-DryRun` indique les appels nécessaires (`budget_needed`) et refuse un
  plafond trop bas. Une attente plus longue s'arrête proprement et reprend avec `-Resume ID`.
- Les commandes de test et les CLI doivent être fiables. Un worktree ne cloisonne
  pas les processus. Garder les secrets hors des règles, sorties, objectifs et plans.

## Quota épuisé ou usage payant

- **Quota épuisé** : rien à faire. Après un refus daté, le travail reprend seul 30 secondes après l'échéance. Sans date, ou si le refus est d'un type inconnu, un seul appel réessaie une heure plus tard. Aucune question n'est posée. `-Status ID` donne la prochaine date (`retry_at`).
- **Attente trop longue** : au-delà de `quota_wait_seconds`, la tâche s'arrête proprement. La reprendre avec `-Resume ID`.
- **Usage payant signalé par une IA** : l'appel est arrêté et sa réponse refusée. Couper le réglage que le message indique, puis relancer la même tâche.

## Quand une tâche s'arrête

Le travail est toujours gardé dans son worktree. Le message dit pourquoi, `-Status ID` donne le détail et `-Resume ID` continue sans repayer une réponse déjà enregistrée.

| Arrêt | Que faire |
|---|---|
| Limite d'appels atteinte | Augmenter `max_task_calls` dans `config.json`, puis reprendre |
| Contrôle du projet rouge après correction | Lire la sortie dans l'état, corriger la demande ou le projet |
| Une autre tâche tourne dans ce dépôt | Attendre sa fin, ou l'arrêter |
| `.git/index.lock` présent | Vérifier qu'aucun Git ne tourne, supprimer ce fichier, reprendre |
| Relecteur indisponible | Attendre : personne n'approuve son propre travail |

## Contrôles d'un projet

### Ruff et pytest-testmon

Ils passent par les commandes et contrôles approuvés, le moteur n'a pas de code pour eux. Aucun n'est nécessaire.

Ruff convient aux projets Python qui ont déjà leurs règles. Le contrôle ne doit rien réécrire, même si le projet le demande :

```json
{"name":"ruff","stage":"always","paths":["*.py"],"argv":["ruff","check","--no-fix","--no-cache","."]}
```

Un contrôle `always` tourne à chaque lot : son champ `paths` ne le limite pas. `target` permet de l'éviter dans un lot intermédiaire, selon la règle de `paths` donnée plus bas ; le dernier lot le lance toujours.

Testmon convient aux projets qui utilisent déjà pytest et dont la suite est lente. Le placer avant la suite complète, jamais à sa place : les commandes s'arrêtent au premier échec, une correction échoue donc plus tôt.

```json
{"commands":[["python","-m","pytest","-q","--testmon"],["python","-m","pytest","-q"]]}
```

Testmon ne suit que le code Python. Dans notre essai, il a manqué un test cassé par un fichier de données, trouvé par la suite complète. `.testmondata` doit être ignoré par Git. S'il ne choisit aucun test, il réussit quand même, et le relecteur en est averti. Les résumés de unittest, pytest, Playwright, Node, Mocha, Jest, Vitest, Cargo, Go et du lanceur de ce dépôt sont reconnus, y compris quand tous les tests sont ignorés. Go n'indique un test ignoré qu'avec `-v` : ce cas n'est pas signalé.

### Autres outils

Tout outil qui se lance en ligne de commande passe par les contrôles approuvés : le moteur n'a pas de code pour lui et n'installe rien. Un outil absent donne NOT_RUN, un dépassement TIMEOUT. Un contrôle obligatoire bloque alors le lot. Un contrôle facultatif (`"required": false`) ne le bloque pas, même s'il trouve un défaut, sauf si un contrôle obligatoire en dépend (`needs`) : le relecteur reçoit sa sortie et doit le nommer et dire si le défaut vient du changement, sinon son approbation est refusée. L'approbation porte aussi sur sa sortie exacte : si ses données changent avant la livraison et que cette sortie change, même d'une durée, le lot est relu, ou arrêté s'il est déjà intégré. Remettre les données d'origine suffit alors pour reprendre. Une sortie coupée, au-delà de 2 Mio, compte toujours comme différente. Les valeurs exactes des variables secrètes, à partir de huit caractères, sont masquées dans la sortie avant tout envoi à une IA. Une variable est secrète d'après les mots de son nom (`TOKEN`, `SECRET`, `PASSWORD`, `KEY`, `_AUTH`, `CONNECTION_STRING`, `WEBHOOK`...) ou si sa valeur est une adresse avec identifiants : un secret sous un autre nom n'est pas reconnu. Si le moteur est mis à jour au milieu d'un lot, garder ces variables jusqu'à sa fin : le journal déjà écrit est masqué avec les valeurs présentes à la reprise. Lancer depuis la racine du projet un script dont la première ligne choisit un autre Python. Pour un contrôle qui doit empêcher la livraison, garder `required`. Un changement de fichier de configuration (`.yml`, `.toml`, `.json`...) sélectionne tous les contrôles, y compris `final`. Exemples essayés sur Windows avec un cas valide et un défaut :

```json
{"checks":[
  {"name":"ci","stage":"target","paths":[".github/workflows/*"],"argv":["actionlint","-no-color"]},
  {"name":"ci-securite","stage":"target","paths":[".github/workflows/*"],"argv":["zizmor","--offline","--no-progress",".github/workflows"]},
  {"name":"web","stage":"final","argv":["node","node_modules/@playwright/test/cli.js","test","--update-snapshots=none"],"timeout":300},
  {"name":"qt","stage":"final","argv":["python","-m","unittest","tests.test_ui"]}
]}
```

- Web : Playwright pilote un navigateur déjà installé (`channel: "chrome"`), axe-core se charge dans les mêmes tests. Garder `--update-snapshots=none` : sans lui, Playwright écrit une image de référence absente. Une référence se modifie à la main.
- Qt : QtTest fonctionne avec unittest. `QT_QPA_PLATFORM=offscreen` évite d'ouvrir une fenêtre.
- `paths` ne trie que les lots intermédiaires, avec `targeted`, et si chaque fichier modifié correspond à un contrôle `target`. Sinon, et à la validation finale, tous sont lancés. N'écrire `ci` et `ci-securite` que dans la politique d'une tâche qui touche les workflows, `web` et `qt` que si elle touche l'interface.
- Si le programme démarre mais qu'un module ou le navigateur manque, l'état est FAIL et non NOT_RUN. Une suite entièrement ignorée réussit : le relecteur en est averti et ne peut pas la citer comme preuve.
- OSV-Scanner a besoin d'une base téléchargée. Hors ligne et sans elle, il annonce zéro vulnérabilité, mais son code de sortie 127 fait échouer le contrôle.
- Un outil lancé par un script `.cmd` ou `.ps1` est refusé : nommer son programme, comme `node` ci-dessus.

## Essai réel comparatif

`python scripts/essai_reel.py preparer` crée des dépôts jetables hors de cette copie,
puis `verifier` contrôle les CLI et les profils sans appel génératif.
`lancer --lot 1` exécute le premier lot. Aucune question n'est posée. `lancer --lot tous --mode deux` compare avec Claude Code seul.
`lancer --lot 3 --coupure` coupe l'Orchestrator pendant la relecture, puis reprend le même lot.
`defaut` fait relire une erreur volontaire par la vraie IA de relecture.
Les reçus et réglages de l'essai restent séparés de l'installation normale. Les tests
cachés jugent les deux résultats de la même façon. `bilan` affiche le tableau.

`comparer` enchaîne tout l'essai dans un dossier neuf, sans rien demander : défaut
volontaire relu à effort bas, puis Claude seul, Codex seul, Claude et Codex sans Orchestrator,
et Orchestrator sur le même lot. Au plus 14 appels par lancement. L'effort bas ne sert à la
comparaison que s'il a trouvé le défaut. `bilan.md` donne les coûts par phase, les opérations
locales et des recommandations calculées sans IA. `UNKNOWN` : aucun appel ne donne ce compteur.
`>= n (a/b)` : seuls a appels sur b le donnent. Pour une tâche normale :
`python -B scripts/native_evidence.py ID --bilan`.

`stabiliser` lance une fois les quatre tâches de l'étape S3 de la #24 : un ajout avec un test existant à compléter,
un bug avec cas limites, un changement sur quatre fichiers, puis deux étapes coupées et reprises.
Plafond : 16 appels et 800 000 tokens. Un appel ne part pas si son IA a dépassé 80 % de son quota hebdomadaire (`stabiliser --semaine` pour changer ce seuil), ou si celui
de Codex est illisible. Celui de Claude n'est connu qu'après son premier appel : le vérifier avant avec `/usage`.
Le premier blocage arrête l'essai.

Tout essai a un plafond de tokens pour son dossier, un million par défaut (`--tokens`, et `--appels` pour les appels,
à écrire avant la commande). Le total est relu avant chaque appel, qui ne part pas s'il risque de dépasser. L'estimation
de chaque rôle est le plus haut coût vu sur 74 vrais appels, relectures avec recherche web à part. **Ce n'est pas un plafond exact** : un seul appel peut encore
dépasser, surtout une relecture de Codex avec recherche web, qui a déjà coûté 224 000 tokens.

## Audit avant livraison

Le statut affiche le reçu technique, le relecteur et l'arbre. Une réponse
ACCEPT seule est refusée. L'IA qui a écrit une partie de la livraison ne peut pas
l'approuver. Une correction après audit rouge ajoute deux appels. Le plafond configuré reste
impératif. Une reprise avec reçu intact ne consomme aucun appel de plus.
Le prévol à blanc vérifie les chemins configurés et les capacités obligatoires
sans contacter les fournisseurs. Un code zéro de prévol n'atteste aucune session.
