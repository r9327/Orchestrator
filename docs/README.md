# Point de reprise

Seul document à lire pour reprendre le travail, avec `AGENTS.md`. Ouvrir les autres selon la tâche. `archive/` garde les preuves : ne l'ouvrir que pour vérifier un fait précis.

## Chantier actif : PR #16 (28 décembre 2026)

[Le cahier V1 unifiée Claude + Codex](roadmap/16-v1-performance-simplicity.md) est le contrat de développement actif sur cette branche. Repartir du moteur #15, reprendre sélectivement les corrections justifiées de [l'ancien candidat](https://github.com/r9327/Orchestrator/tree/archive/pr16-performance-51fe919) et vérifier chaque invariant. Le comparatif P-1 documente les trois candidats externes et les premiers essais Windows : conserver notre moteur, sélectionner seulement les mécanismes supérieurs démontrés, sans empiler les applications. Cette préparation ne contient pas encore d'implémentation V1 unifiée. Les états ci-dessous décrivent la référence #15, pas un résultat du nouveau chantier.

## État au 27 décembre 2026

**V1 : usage local et supervisé, sur de petits lots. Économie non démontrée.**

| Sujet | État | Preuve |
|---|---|---|
| Lots réels depuis la refonte S0 à S3 | Livrés, tests cachés réussis | [Rapport, sections 9 et 10](archive/audit-reprise-pr15.md#9-lots-s0-à-s3--résultats) |
| Reprise après une coupure pendant la relecture | Vue une fois en réel | Même section |
| Coût face à Claude seul | 2,5 fois plus long au lot 3, avec une relecture en plus | [Section 10](archive/audit-reprise-pr15.md#10-métrologie-et-comparatif) |
| Coût face à deux IA avec la même relecture | 8,4 s et 19 093 tokens de plus, un seul passage | Même section |
| Relecture à effort bas (`light_audit`) | Désactivée : un défaut vu sur un, avec une remarque fausse | Même section |
| Bascule entre IA, retour après un reset, PR distante, gros projet | Jamais vus en réel | - |

## Décisions en vigueur

- Référence #15 : un développeur, puis une relecture par l'autre IA. #16 doit tester la collaboration complémentaire parallèle sans sacrifier `independent: true` ni l'audit final de l'arbre exact. Le mode sobre séquentiel reste le défaut tant qu'un bénéfice n'est pas prouvé.
- Medium par défaut. High seulement avec `efforts` dans la politique.
- Aucun appel réel sans accord explicite, aucune dépense hors abonnement, aucune fusion automatique.
- ECC, Graphify, plugins, skills, MCP et sous-agents supplémentaires attendent la V2.

## Commandes

```powershell
python -m unittest discover -s tests
python -m compileall -q src scripts
.\scripts\test-launcher.ps1
python -B scripts/benchmark.py --bounded
python -B scripts/native_evidence.py ID --bilan
```

Les deux dernières mesurent un lot simulé et un lot déjà exécuté. Aucune n'appelle une IA. `scripts/essai_reel.py lancer`, `defaut` et `comparer` en appellent : accord requis.

## Guides

| Guide | Contenu |
|---|---|
| [Architecture](architecture.md) | Responsabilités de chaque module, limites |
| [Configuration](configuration.md) | Politique, modèles, reprise, publication |
| [Windows](windows.md) | Installation, usage quotidien, essai réel |
| [Exemple MCP](example-complex-task.ru.md) | Tâche complexe avec le pont, en russe |
| [Captures](screenshots/README.md) | Pourquoi il n'y en a pas |

## Archives

[Rapport de la PR #15](archive/audit-reprise-pr15.md) · [Audit structurel](archive/audit-structurel-v1.md) · [Certification](archive/certification-v1.md) · [Audit #14](archive/core14-audit.md) · [Audit V1](archive/audit-v1.md) · [Corrections](archive/audit-corrections.md) · [ECC](archive/ecc-audit.md) · [Remplacement d'ECC](archive/selective-audit.md) · [Cahiers des PR 3 à 15](archive/roadmap/)
