# Origine et périmètre de l’import

- Source : https://github.com/aa-blinov/agent-orchestrator
- Commit amont : `592210510a517ba468bf211e22d7d2e9c7349c31`
- Licence : MIT, copyright Alexander Blinov (2025–2026), conservée dans `LICENSE`.

## Import initial

Le code, les tests, les documentations et le site amont sont conservés sans réécriture. La CI Python existante est conservée. Les automatisations amont propres à son dépôt (Dependabot, house-style, publication Pages et releases) n'ont pas été activées, afin de ne pas activer de services ni de publications non demandés sur le nouveau dépôt.

Validation locale sur Linux/Python 3.12 : 49 tests réussis, compilation de `src` et `scripts` réussie. Aucun appel réel aux deux CLI ni test Windows natif à ce stade.

## Adaptations à réaliser séparément

1. Compatibilité Windows native et arrêt fiable des processus.
2. Verrouillage du développeur unique, validation obligatoire et détection fiable des erreurs CLI.
3. Reprise de session et du worktree après échec.
4. Mesure des quotas réels et choix adaptatif des rôles entre deux lots.
5. Intégration Graphify, Atlas Doctor, tests locaux et CI finale, puis push sur la branche autorisée.

Aucune de ces adaptations n’est déclarée réalisée dans cet import.

## Depuis

La PR #23 a retiré le pont MCP d'origine, son plugin, son site et les CLI autres que Claude Code et Codex. L'historique Git les conserve.
