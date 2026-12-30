# Orchestrator V1 sous Windows

Utiliser Python 3.12, Git pour Windows et PowerShell 7. Installer les exécutables natifs
Codex et Claude avec les abonnements existants. Vérifier `codex login status` et
`claude auth status --json`. Aucune connexion par clé API. Désactiver les dépenses
supplémentaires de Claude et la recharge automatique de Codex. Vérifier
l’absence de crédits utilisables en débordement avant de définir
`$env:ORCHESTRATOR_CLAUDE_EXTRA_USAGE_DISABLED='1'` et
`$env:ORCHESTRATOR_CODEX_EXTRA_USAGE_DISABLED='1'`. Ces déclarations sont manuelles.
Les deux CLI sont nécessaires : si l'une manque, le travail validé attend sa relecture.

Dans un dépôt propre sur une branche de travail autorisée, préparer un fichier
JSON de confiance hors dépôt. Remplacer les chemins et les contrôles par ceux du projet.

```json
{
  "repo": "C:\\Projets\\Exemple",
  "branch": "work/demo",
  "paths": ["src/calcul.py"],
  "rules": ["AGENTS.md"],
  "commands": [["python","-m","unittest","discover","-s","tests"]],
  "capabilities": {"codex":{"tool:git":{"required":true}}}
}
```

## Installation et prompt unique

Aucun téléchargement ECC, plugin ou moteur Node à installer. Les outils de
compilation et de test dépendent uniquement du projet. Depuis la copie
Orchestrator, lier le fichier de confiance une fois.

```powershell
.\Orchestrator.ps1 -Install -Policy C:\Profils\demo.json
& "$HOME\.agent-orchestrator\Orchestrator.ps1" -Prompt "Corriger le calcul des arrondis"
```

Le relais contient le chemin et le SHA-256 du fichier. Toute modification du
fichier impose de le relire avant de renouveler la liaison par la commande
d’installation. Garder le fichier et les deux copies du lanceur hors du dépôt
cible. Le dépôt et sa branche viennent de la politique. Une option explicite
reste possible pour une autre politique autorisée.

ECC est désactivé par défaut (`"ecc": "off"`) et reporté en V1.3.
Les trois listes de revue restent livrées dans `src/ecc`. Le relais utilise
directement les ressources de la copie source. Pour mettre à jour ou revenir
en arrière, exécuter `-Install` depuis la révision choisie. La liaison est
conservée. La nouvelle version ignore l’ancien fichier `ecc.bundle`. Pour
retirer cette archive de b214b66, utiliser `-Uninstall` depuis cette ancienne
révision avant la mise à jour, puis réinstaller en précisant `-Policy`.

`-DryRun -Prompt "Vérifier la pagination"` permet d’inspecter la sélection sans
écriture ni IA. `-Status ID` expose `ecc_review` après revue. ADVISORY atteste
la transmission du texte au contrôle de revue, sans prouver son interprétation
par le modèle. Voir [configuration](configuration.md#ecc) et [audit](archive/selective-audit.md).

## Outils locaux facultatifs

Le moteur fonctionne sans eux. Rien n'est téléchargé ni installé automatiquement. Un seul binaire est utile, ast-grep (MIT), version testée 0.51.4 :

```powershell
$dossier = "$HOME\.local\share\agent-orchestrator\tools"
New-Item -ItemType Directory -Force $dossier | Out-Null
gh release download 0.51.4 --repo ast-grep/ast-grep --pattern "*x86_64-pc-windows-msvc.zip" --dir $env:TEMP
Get-FileHash "$env:TEMP\app-x86_64-pc-windows-msvc.zip"
Expand-Archive "$env:TEMP\app-x86_64-pc-windows-msvc.zip" "$env:TEMP\ast-grep" -Force
Copy-Item "$env:TEMP\ast-grep\ast-grep.exe" $dossier
```

L'empreinte attendue est `815abb95d923b4468dc5cae419b8e5af337de2622711cff51545539294114295`. Ce dossier n'est pas dans le PATH : seul Orchestrator voit l'outil. `winget install ast-grep.ast-grep` convient aussi, l'outil est alors trouvé par le PATH. La simulation (`-DryRun`) affiche ensuite `"tools": {"ast-grep": "AVAILABLE"}`.

Le moteur cherche dans ce dossier, puis dans le PATH. L'objet `tools` de `config.json` désactive un outil ou donne son chemin :

```json
{"tools": {"ast-grep": "D:/tools/ast-grep.exe", "context7": false}}
```

| Outil | Apport | Sans lui |
|---|---|---|
| [ast-grep](https://github.com/ast-grep/ast-grep) | Le relecteur reçoit les lignes exactes qui utilisent une définition modifiée. Un nom très utilisé est localisé par sa définition, sans appel de planification | Recherche des noms de fichiers, puis petits fichiers voisins |
| [Gitleaks](https://github.com/gitleaks/gitleaks) | Un secret dans les lignes ajoutées arrête le lot avant la relecture et le commit | Seuls les noms de fichiers sont contrôlés |
| [Context7](https://context7.com) | Documentation publique d'une bibliothèque nommée par la politique | Rien n'est envoyé ni reçu |

ast-grep ne reçoit que des chemins de fichiers, travaille hors du dépôt, ne réécrit rien et dispose de 20 secondes. En cas d'échec, le moteur reprend sa propre recherche et le bilan compte `ast-grep failed`, ou `ast-grep skipped` au-delà de 80 fichiers. Les lignes viennent d'une recherche de texte : un usage indirect n'y figure pas. Si une définition est importée ou exportée sous un autre nom, le moteur ne la suit pas : il demande au relecteur de chercher lui-même.

### Documentation de bibliothèques

Context7 est un service distant. Il n'est contacté que si la politique approuvée contient `docs`, avec trois demandes au plus :

```json
{"docs": [{"library": "/pallets/flask", "version": "3.0.0", "topic": "Register a blueprint with a URL prefix"}]}
```

Seuls ces mots sont envoyés : jamais l'objectif, le code, les chemins, un diff ou un compte. Écrire une question publique. `library` est le chemin de la page sur context7.com. Aucune clé n'est utilisée, la limite gratuite du service s'applique. Une redirection est refusée. Avec plusieurs lots, `"batch": 2` réserve une demande au deuxième lot ; sans ce champ, chaque lot la reçoit. Les demandes d'un lot disposent ensemble de 15 secondes. Une réponse vide, coupée, trop longue ou en HTML est refusée. La réponse est gardée sept jours dans `~/.local/share/agent-orchestrator/docs` (ou sous `XDG_DATA_HOME`). Le développeur reçoit au plus 6 000 caractères d'extraits, avec leur origine et leur date, comme des données ; une coupe est signalée. Si le service échoue, une copie plus ancienne est utilisée et signalée, sinon rien n'est ajouté. `--status` montre l'état de chaque demande dans `docs`, y compris celles des lots déjà livrés.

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

### Autres contrôles d'un projet

Tout outil qui se lance en ligne de commande passe par les contrôles approuvés : le moteur n'a pas de code pour lui et n'installe rien. Un outil absent donne NOT_RUN, un dépassement TIMEOUT. Un contrôle obligatoire bloque alors le lot. Un contrôle facultatif (`"required": false`) ne le bloque jamais, même s'il trouve un défaut : le relecteur reçoit sa sortie et doit le nommer et dire si le défaut vient du changement, sinon son approbation est refusée. L'approbation porte aussi sur sa sortie exacte : si ses données changent avant la livraison et que cette sortie change, même d'une durée, le lot est relu, ou arrêté s'il est déjà intégré. Remettre les données d'origine suffit alors pour reprendre. Une sortie coupée, au-delà de 2 Mio, compte toujours comme différente. Les valeurs exactes des variables secrètes, à partir de huit caractères, sont masquées dans la sortie avant tout envoi à une IA. Une variable est secrète d'après les mots de son nom (`TOKEN`, `SECRET`, `PASSWORD`, `KEY`, `_AUTH`, `CONNECTION_STRING`, `WEBHOOK`...) ou si sa valeur est une adresse avec identifiants : un secret sous un autre nom n'est pas reconnu. Si le moteur est mis à jour au milieu d'un lot, garder ces variables jusqu'à sa fin : le journal déjà écrit est masqué avec les valeurs présentes à la reprise. Lancer depuis la racine du projet un script dont la première ligne choisit un autre Python. Pour un contrôle qui doit empêcher la livraison, garder `required`. Un changement de fichier de configuration (`.yml`, `.toml`, `.json`...) sélectionne tous les contrôles, y compris `final`. Exemples essayés sur Windows avec un cas valide et un défaut :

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

### Gitleaks

Le moteur refuse les fichiers dont le nom annonce un secret, sans lire leur contenu. [Gitleaks](https://github.com/gitleaks/gitleaks) 8.30.1 complète cette protection (MIT, archive `gitleaks_8.30.1_windows_x64.zip`, SHA-256 `d29144deff3a68aa93ced33dddf84b7fdc26070add4aa0f4513094c8332afc4e`). Il s'installe et se désactive comme ast-grep, sous le nom `gitleaks`.

Avant les commandes approuvées, dont la sortie pourrait afficher le secret, avant la relecture par l'autre IA et avant le commit, il lit les seules lignes ajoutées par le lot. Un secret trouvé renvoie le lot au développeur avec le fichier, la ligne et la règle, jamais la valeur. Un secret déjà présent dans le dépôt ne bloque rien, mais il n'est pas masqué : les deux IA lisent le dépôt, et le retirer le montre dans le diff. Le révoquer d'abord.

Gitleaks doit être installé hors du dépôt, sinon la recherche est refusée. Le lot ne peut pas changer les règles qui le jugent : `.gitleaks.toml` du dépôt, `GITLEAKS_CONFIG` et les commentaires `gitleaks:allow` sont ignorés. Pour une fausse alerte, écrire l'exception dans `gitleaks.toml`, à côté du programme, avec `[extend]` et `useDefault = true`. Quatre cas à distinguer :

- absent ou désactivé : rien ne change, seuls les noms de fichiers sont contrôlés ;
- demandé dans `config.json` (`"gitleaks": true` ou un chemin) mais absent : le lot s'arrête avant le développement. C'est le réglage à choisir quand Gitleaks sert de porte avant publication ;
- présent mais en échec : le lot s'arrête avant la relecture et le commit, sans nouvel appel d'IA. Le bilan compte `gitleaks failed`. Réparer l'outil ou le désactiver, puis reprendre : seule la validation est refaite ;
- secret trouvé, ou échec, avec le pont MCP : ni le diff ni la réponse ne sont montrés.

Un texte UTF-16 avec sa marque de début, comme l'écrit Windows PowerShell, est lu en entier, donc un ancien secret y bloque aussi. Limites : un texte UTF-16 sans cette marque, les vrais fichiers binaires et une partie des secrets sur plusieurs lignes ne sont pas couverts.

## Invocation explicite

```powershell
.\Orchestrator.ps1 -Repo C:\Projets\Exemple -Branch work/demo -Policy C:\Profils\demo.json -Prompt "Corriger le calcul des arrondis"
```

- Ajouter `-DryRun` pour contrôler Git et la configuration sans appel IA, écriture Git
  ou publication. L'authentification reste NOT_RUN durant ce contrôle.
- `-Status ID` affiche le dernier état. Pour reprendre, ajouter `-Resume ID`
  à la commande initiale avec le même objectif et le même profil.
  Après un arrêt, le rapport d'erreur donne la phase enregistrée (`phase`) et la
  commande de reprise (`resume`). Y remplacer SAME OBJECTIVE par l'objectif initial.
- `-Install` crée ou actualise un relais dans
  `$HOME\.agent-orchestrator\Orchestrator.ps1`. Conserver la copie source.
  `-Uninstall` retire uniquement le relais géré. Aucun changement de PATH,
  de configuration MCP ou des identifiants. Un lanceur tiers existant bloque l'installation.
- Codes de sortie 0 pour l'étape demandée réussie, 1 pour CI rouge,
  2 pour syntaxe invalide, 3 pour blocage, 130 pour interruption Python.
- Par défaut, les modifications validées restent indexées. Activer explicitement les
  commits et la livraison selon [configuration](configuration.md). Le statut STAGED
  n'atteste aucune CI distante. Aucun push vers main.
- Les budgets sont ceux de config.json. Un lot demande deux appels, trois si le plan
  est séparé. Un nouvel essai conserve le budget. Après refus de quota, relancer avec
  le même identifiant à partir de retry_at. Aucun ordonnanceur permanent.
- Pour enchaîner plusieurs tâches sans intervention, lister les étapes dans `batches`,
  avec `commit: true`, `quota_wait_seconds` (21600 au maximum, soit une fenêtre de cinq heures). Sans
  `max_task_calls`, le plafond suit le nombre d'étapes. `-DryRun` indique les appels nécessaires (`budget_needed`) et refuse un
  plafond trop bas. Une attente plus longue s'arrête proprement et reprend avec `-Resume ID`.
- Après un refus de Claude sur cinq heures ou la semaine, reçu avant son échéance connue, un appel par tâche en cours est permis 30 secondes après cette échéance (sauf refus enregistré par une version antérieure).
  Dans les autres cas, vérifier `/usage` dans Claude Code puis lancer
  `-ConfirmQuota claude:FENETRE`, avec le nom affiché par le blocage ou le statut.
  Seule cette fenêtre est levée. Une échéance future ou un signal de facturation reste bloquant.
- Limiter capabilities aux noms utiles, préfixés par tool:, mcp:, plugin: skill:, agent:, command: ou hook:.
  Seul un exécutable résolu est AVAILABLE. Un plugin configuré ou un skill installé
  reste à vérifier. Une capacité obligatoire non vérifiée bloque le lot.
  Aucune installation ni transmission des réglages entre les IA.
- Les commandes de test et les CLI doivent être fiables. Un worktree ne cloisonne
  pas les processus. Garder les secrets hors des règles, sorties, objectifs et plans.

## Essai réel comparatif

`python scripts/essai_reel.py preparer` crée des dépôts jetables hors de cette copie,
puis `verifier` contrôle les CLI et les profils sans appel génératif.
`lancer --lot 1` exécute le premier lot. Aucune question n'est posée : vérifier avant, dans
les deux comptes, les réglages de facturation décrits en haut de cette page. `lancer --lot tous --mode deux` compare avec Claude Code seul.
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

## Audit avant livraison

Le statut affiche le reçu technique, le relecteur et l'arbre. Une réponse
ACCEPT seule est refusée. L'IA qui a écrit une partie de la livraison ne peut pas
l'approuver. Une correction après audit rouge ajoute deux appels. Le plafond configuré reste
impératif. Une reprise avec reçu intact ne consomme aucun appel de plus.
Le prévol à blanc vérifie les chemins configurés et les capacités obligatoires
sans contacter les fournisseurs. Un code zéro de prévol n'atteste aucune session.
