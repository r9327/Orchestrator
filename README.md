# Orchestrator

Orchestrator fait travailler deux IA sur votre code, avec les abonnements que vous avez déjà. L'une développe, vos tests tournent, puis l'autre relit. Rien n'est accepté sans cette relecture.

- **Local** : tout tourne sur votre ordinateur, avec les programmes officiels Claude Code et Codex. Python seul, aucun paquet à ajouter.
- **Borné** : vous fixez une fois le dépôt, la branche, les fichiers et les contrôles autorisés. Une IA ne peut pas en sortir.
- **Sans surprise de facture** : aucune clé API n'est transmise. Si une IA signale un usage payant, le travail s'arrête.
- **Autonome** : quota épuisé, le travail attend et reprend seul. Une tâche interrompue se reprend sans perdre ce qui est fait.

## Installer

Il faut Windows, Python 3.12, Git, PowerShell 7, et les programmes `claude` et `codex` connectés à vos abonnements.

1. Écrire la politique du projet, un fichier JSON gardé hors du dépôt :

   ```json
   {
     "repo": "C:\\Projets\\Exemple",
     "branch": "work/demo",
     "paths": ["src/calcul.py"],
     "commands": [["python", "-m", "unittest", "discover", "-s", "tests"]]
   }
   ```

2. Depuis la copie d'Orchestrator, lier ce fichier une fois :

   ```powershell
   .\Orchestrator.ps1 -Install -Policy C:\Profils\demo.json
   ```

Le détail est dans le [guide d'installation](docs/windows.md).

## Première tâche

Vérifier d'abord sans appeler d'IA, puis lancer :

```powershell
& "$HOME\.agent-orchestrator\Orchestrator.ps1" -DryRun -Prompt "Corriger le calcul des arrondis"
& "$HOME\.agent-orchestrator\Orchestrator.ps1" -Prompt "Corriger le calcul des arrondis"
```

Le résultat validé est indexé dans Git, sans commit ni envoi, sauf si la politique le permet. La suite est dans [usage](docs/usage.md) : suivre, reprendre, enchaîner plusieurs étapes.

## Limites connues

- Windows est la seule plateforme certifiée.
- Orchestrator sert à de petites tâches, sous votre surveillance. Aucune économie n'est démontrée face à une IA seule : la relecture coûte du temps et des tokens.
- Les deux IA sont nécessaires. Si l'une manque, le travail validé attend.
- La bascule entre IA, le retour après un reset, la livraison d'une PR distante et un gros projet n'ont été vérifiés qu'avec des IA simulées.
- Un worktree sépare les fichiers, ce n'est pas un bac à sable : vos commandes de test doivent être fiables.
- Les fiches de conseils sont coupées par défaut : seule celle de diagnostic a montré un gain, sur une tâche.

## Documentation

[Installation](docs/windows.md) · [Usage](docs/usage.md) · [Configuration](docs/configuration.md) · [Architecture](docs/architecture.md) · [Roadmap et archives](docs/README.md) · [Contribuer](CONTRIBUTING.md) · [Sécurité](SECURITY.md) · [Changements](CHANGELOG.md)

## Licence et origine

[MIT](LICENSE), © Alexander Blinov pour le moteur importé d'[agent-orchestrator](UPSTREAM.md). Son pont MCP a été retiré : Orchestrator pilote lui-même Claude Code et Codex.
