# Audit V1 — certification partielle

## Mesures Linux, Python 3.12

Cinq lancements par cas avec `python scripts/benchmark.py`, dépôt temporaire,
sans fournisseur. Les temps sont locaux et sensibles à la charge de la machine.
Le chargement du contrôleur a été différé pour l'aide.

| Commande | Médiane avant / après (ms) | CPU moyen avant / après (ms) | RSS max avant / après (Kio) |
|---|---:|---:|---:|
| Aide | 143,8 / 82,1 | 125,3 / 76,4 | 13 184 / 11 904 |
| Prévol | 180,0 / 179,7 | 170,9 / 186,9 | 13 312 / 13 440 |

Le prévol ne montre pas de gain établi. RSS est le maximum des enfants observé
par getrusage, pas la somme simultanée. Le test native_process_loop, depuis
le démarrage de Python jusqu'à la reprise incluse, a pris 1,332 s dont
1,129 s CPU, RSS max 21 344 Kio. Trois processus de CLI simulées, zéro
appel supplémentaire à la reprise. Le scénario de correction locale utilise
un appel supplémentaire. Temps de validation par contrôle dans les preuves du profil.

## Preuves et limites

- Tests d'intégration Git sur dépôts isolés, reprise SQLite, concurrence, annulation,
  validations et CI simulée. La branche de travail doit être propre et approuvée.
  L'hôte doit contrôler l'origine et les commandes. Les filtres de noms ne garantissent
  pas la détection de secrets. Les plans et extraits de diagnostic restent locaux.
- Codex Linux réel FAIL. Le statut indique ChatGPT mais l'essai isolé en lecture seule
  a échoué avec HTTP 451 puis refus de renouvellement. Solde et reset inconnus.
  `codex mcp list --json` a retourné un catalogue vide dans le dépôt temporaire.
- Claude Code absent. Claude réel, reprise native réelle, quotas réels, témoin MCP
  en lecture seule et skill exécuté pour chaque IA, tests réels Windows avec
  abonnements, ressources Windows, Graphify réel et livraison par le pilote vers
  une PR réelle restent NOT_RUN. Aucun crédit acheté ni appel payant activé.
- L'intégration dédiée Doctor est reportée conformément aux critères révisés.
  Les profils demeurent responsables des contrôles natifs obligatoires.
  Pas de modification de Dof-Atlas.
- Aucun statut de certification complète ne peut être émis sans les essais réels.

## Matrice GitHub

La [campagne b1009ac](https://github.com/r9327/Orchestrator/actions/runs/51855404943)
a exécuté 78 tests Python sous Ubuntu (17,251 s) et Windows (149,286 s).
Le lanceur PowerShell installé a passé l'aide et le prévol à blanc (1 007 ms
sur le runner Windows), puis la désinstallation répétée. Les deux CLI étaient
absentes de ce runner. Le test supplémentaire du pilote PowerShell utilise
des processus Python de substitution dans un répertoire temporaire.
