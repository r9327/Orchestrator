# Installer Orchestrator sous Windows

Windows est la seule plateforme certifiée. L'usage quotidien est dans [usage](usage.md), les réglages dans [configuration](configuration.md).

## Avant de commencer

Utiliser Python 3.12, Git pour Windows et PowerShell 7. Installer les exécutables natifs
Codex et Claude avec les abonnements existants. Vérifier `codex login status` et
`claude auth status --json`. Aucune connexion par clé API. Garder désactivées l'utilisation
supplémentaire de Claude et la recharge automatique de Codex : rien d'autre à déclarer.
Si une IA signale malgré tout un usage payant, Orchestrator s'arrête et dit quoi couper.
Relancer ensuite la même tâche suffit.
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

## Installation et première tâche

Aucun plugin ni moteur Node à installer. Les outils de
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

Pour mettre à jour ou revenir en arrière, exécuter `-Install` depuis la révision choisie. La liaison, l'état des tâches et les réglages sont conservés. Un retour à une version d'avant 0.5.0 redemande ce que cette version exigeait, comme ses deux variables sur l'usage payant.

`-Uninstall` retire uniquement le relais créé par `-Install`. Le PATH, la configuration MCP et les identifiants ne sont jamais modifiés. Un lanceur tiers déjà présent bloque l'installation.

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

Ruff, Testmon, Playwright et les autres outils d'un projet passent par ses [contrôles approuvés](usage.md#contrôles-dun-projet).

### Documentation de bibliothèques

Context7 est un service distant. Il n'est contacté que si la politique approuvée contient `docs`, avec trois demandes au plus :

```json
{"docs": [{"library": "/pallets/flask", "version": "3.0.0", "topic": "Register a blueprint with a URL prefix"}]}
```

Seuls ces mots sont envoyés : jamais l'objectif, le code, les chemins, un diff ou un compte. Écrire une question publique. `library` est le chemin de la page sur context7.com. Aucune clé n'est utilisée, la limite gratuite du service s'applique. Une redirection est refusée. Avec plusieurs lots, `"batch": 2` réserve une demande au deuxième lot ; sans ce champ, chaque lot la reçoit. Les demandes d'un lot disposent ensemble de 15 secondes. Une réponse vide, coupée, trop longue ou en HTML est refusée. La réponse est gardée sept jours dans `~/.local/share/agent-orchestrator/docs` (ou sous `XDG_DATA_HOME`). Le développeur reçoit au plus 6 000 caractères d'extraits, avec leur origine et leur date, comme des données ; une coupe est signalée. Si le service échoue, une copie plus ancienne est utilisée et signalée, sinon rien n'est ajouté. `--status` montre l'état de chaque demande dans `docs`, y compris celles des lots déjà livrés.

### Gitleaks

Le moteur refuse les fichiers dont le nom annonce un secret, sans lire leur contenu. [Gitleaks](https://github.com/gitleaks/gitleaks) 8.30.1 complète cette protection (MIT, archive `gitleaks_8.30.1_windows_x64.zip`, SHA-256 `d29144deff3a68aa93ced33dddf84b7fdc26070add4aa0f4513094c8332afc4e`). Il s'installe et se désactive comme ast-grep, sous le nom `gitleaks`.

Avant les commandes approuvées, dont la sortie pourrait afficher le secret, avant la relecture par l'autre IA et avant le commit, il lit les seules lignes ajoutées par le lot. Un secret trouvé renvoie le lot au développeur avec le fichier, la ligne et la règle, jamais la valeur. Un secret déjà présent dans le dépôt ne bloque rien, mais il n'est pas masqué : les deux IA lisent le dépôt, et le retirer le montre dans le diff. Le révoquer d'abord.

Gitleaks doit être installé hors du dépôt, sinon la recherche est refusée. Le lot ne peut pas changer les règles qui le jugent : `.gitleaks.toml` du dépôt, `GITLEAKS_CONFIG` et les commentaires `gitleaks:allow` sont ignorés. Pour une fausse alerte, écrire l'exception dans `gitleaks.toml`, à côté du programme, avec `[extend]` et `useDefault = true`. Trois cas à distinguer :

- absent ou désactivé : rien ne change, seuls les noms de fichiers sont contrôlés ;
- demandé dans `config.json` (`"gitleaks": true` ou un chemin) mais absent : le lot s'arrête avant le développement. C'est le réglage à choisir quand Gitleaks sert de porte avant publication ;
- présent mais en échec : le lot s'arrête avant la relecture et le commit, sans nouvel appel d'IA. Le bilan compte `gitleaks failed`. Réparer l'outil ou le désactiver, puis reprendre : seule la validation est refaite.

Un texte UTF-16 avec sa marque de début, comme l'écrit Windows PowerShell, est lu en entier, donc un ancien secret y bloque aussi. Limites : un texte UTF-16 sans cette marque, les vrais fichiers binaires et une partie des secrets sur plusieurs lignes ne sont pas couverts.
