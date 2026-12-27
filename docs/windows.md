# Orchestrator V1 sous Windows

Utiliser Python 3.12, Git pour Windows et PowerShell 7. Installer les exécutables natifs
Codex et Claude avec les abonnements existants. Vérifier `codex login status` et
`claude auth status --json`. Aucune connexion par clé API. Désactiver les dépenses
supplémentaires de Claude et la recharge automatique de Codex. Vérifier
l’absence de crédits utilisables en débordement avant de définir
`$env:ORCHESTRATOR_CLAUDE_EXTRA_USAGE_DISABLED='1'` et
`$env:ORCHESTRATOR_CODEX_EXTRA_USAGE_DISABLED='1'`. Ces déclarations sont manuelles.
Une CLI absente autorise le secours, sauf si une revue indépendante est imposée.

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

ECC est désactivé par défaut (`"ecc": "off"`) et reporté en V2.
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
- Les budgets sont ceux de config.json. La paire nécessite normalement trois appels
  par lot. Un nouvel essai conserve le budget. Après refus de quota, relancer avec
  le même identifiant à partir de retry_at. Aucun ordonnanceur permanent.
- Pour enchaîner plusieurs tâches sans intervention, lister les étapes dans `batches`,
  avec `commit: true`, `quota_wait_seconds` (3600 au maximum) et un `max_task_calls`
  suffisant. `-DryRun` indique les appels nécessaires (`budget_needed`) et refuse un
  plafond trop bas. Une attente plus longue s'arrête proprement et reprend avec `-Resume ID`.
- Après un refus de Claude, vérifier `/usage` dans Claude Code puis lancer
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
`lancer --lot 1` exécute le premier lot depuis un terminal, après confirmation des
réglages de facturation. `lancer --lot tous --mode deux` compare avec Claude Code seul.
`lancer --lot 3 --coupure` coupe l'Orchestrator pendant la relecture, puis reprend le même lot.
`defaut` fait relire une erreur volontaire par la vraie IA de relecture, avec la même confirmation.
Les reçus et réglages de l'essai restent séparés de l'installation normale. Les tests
cachés jugent les deux résultats de la même façon. `bilan` affiche le tableau.

`comparer` enchaîne tout l'essai dans un dossier neuf, après une seule confirmation : défaut
volontaire relu à effort bas, puis Claude seul, Codex seul, Claude et Codex sans Orchestrator,
et Orchestrator sur le même lot. Au plus 14 appels par lancement. L'effort bas ne sert à la
comparaison que s'il a trouvé le défaut. `bilan.md` donne les coûts par phase, les opérations
locales et des recommandations calculées sans IA. `UNKNOWN` : aucun appel ne donne ce compteur.
`>= n (a/b)` : seuls a appels sur b le donnent. Pour une tâche normale :
`python -B scripts/native_evidence.py ID --bilan`.

## Audit avant livraison

Le statut affiche le reçu technique, le relecteur et l'arbre. Une réponse
ACCEPT seule est refusée. En secours, un troisième appel distinct effectue
l'audit sans prétendre à une revue indépendante. Une correction après audit
rouge nécessite normalement cinq appels au total. Le plafond configuré reste
impératif. Une reprise avec reçu intact ne consomme aucun appel de plus.
Le prévol à blanc vérifie les chemins configurés et les capacités obligatoires
sans contacter les fournisseurs. Un code zéro de prévol n'atteste aucune session.
