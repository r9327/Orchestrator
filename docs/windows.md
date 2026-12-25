# Orchestrator V1 sous Windows

Utiliser Python 3.12, Git pour Windows et PowerShell 7. Installer les exécutables natifs
Codex et Claude avec les abonnements existants. Vérifier `codex login status` et
`claude auth status --json`. Aucune connexion par clé API. Désactiver les dépenses
supplémentaires du compte Claude avant de définir
`$env:ORCHESTRATOR_CLAUDE_EXTRA_USAGE_DISABLED='1'`. Cette déclaration est manuelle.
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

Depuis la copie Orchestrator, exécuter une seule commande pour lancer la tâche.

```powershell
.\Orchestrator.ps1 -Repo C:\Projets\Exemple -Branch work/demo -Policy C:\Profils\demo.json -Prompt "Corriger le calcul des arrondis"
```

- Ajouter `-DryRun` pour contrôler Git et la configuration sans appel IA, écriture Git
  ou publication. L'authentification reste NOT_RUN durant ce contrôle.
- `-Status ID` affiche le dernier état. Pour reprendre, ajouter `-Resume ID`
  à la commande initiale avec le même objectif et le même profil.
- `-Install` crée ou actualise un relais dans
  `$HOME\.agent-orchestrator\Orchestrator.ps1`. Conserver la copie source.
  `-Uninstall` retire uniquement le relais identifié. Aucun changement de PATH,
  de configuration MCP ou des identifiants. Un lanceur tiers existant bloque l'installation.
- Codes de sortie 0 pour l'étape demandée réussie, 1 pour CI rouge,
  2 pour syntaxe invalide, 3 pour blocage, 130 pour interruption Python.
- Par défaut, les modifications validées restent indexées. Activer explicitement les
  commits et la livraison selon [configuration](configuration.md). Le statut STAGED
  n'atteste aucune CI distante. Aucun push vers main.
- Les budgets sont ceux de config.json. La paire nécessite normalement trois appels
  par lot. Un nouvel essai conserve le budget. Après refus de quota, relancer avec
  le même identifiant à partir de retry_at. Aucun ordonnanceur permanent.
- Limiter capabilities aux noms utiles, préfixés par tool:, mcp:, plugin: ou skill:.
  Seul un exécutable résolu est AVAILABLE. Un plugin configuré ou un skill installé
  reste à vérifier. Une capacité obligatoire non vérifiée bloque le lot.
  Aucune installation ni transmission des réglages entre les IA.
- Les commandes de test et les CLI doivent être fiables. Un worktree ne cloisonne
  pas les processus. Garder les secrets hors des règles, sorties, objectifs et plans.

## Audit avant livraison

Le statut affiche le reçu technique, le relecteur et l'arbre. Une réponse
ACCEPT seule est refusée. En secours, un troisième appel distinct effectue
l'audit sans prétendre à une revue indépendante. Une correction après audit
rouge nécessite normalement cinq appels au total. Le plafond configuré reste
impératif. Une reprise avec reçu intact ne consomme aucun appel de plus.
Le prévol à blanc vérifie les chemins configurés et les capacités obligatoires
sans contacter les fournisseurs. Un code zéro de prévol n'atteste aucune session.
