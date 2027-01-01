# Lot 13 — Simplification et optimisation

Branche basée sur la PR #12, qui reste le prérequis. Certification native Windows toujours en attente.

## Changements retenus

- Une seule lecture structurée de la sortie CLI dans execute, réutilisée par les contrôles de fin, quotas, session et consommation. Aucun cache persistant de journaux.
- Inventaire des exécutables sans lecture des réglages des fournisseurs lorsque la demande contient uniquement des outils.
- Préservation des points d’entrée de chaque parseur pour leurs appelants directs et les fournisseurs configurés.

Le moteur Git, le budget SQLite, les permissions et la validation de la fin des CLI restent nécessaires. Le simple volume du fichier principal ne démontre pas qu’une suppression est possible. Les fournisseurs historiques restent accessibles par le pont MCP et couverts par des tests. Leur suppression serait une rupture fonctionnelle, sans gain mesuré dans le contrôleur Codex/Claude.

## Mesure ciblée

Référence a72636f et candidat, Python sur le même hôte Linux. Sept séries de vingt appels simulés execute sur une sortie de 1 001 événements JSON, dont 1 000 messages de 200 caractères. Même sortie, session et compteurs. CPU mesuré avec process_time, démarrage des CLI et stockage simulés.

| Mesure | Avant | Après |
|---|---:|---:|
| Décodages JSON par appel avec checkpoint | 4 | 1 |
| CPU médian par appel, ms | 29,486 | 8,920 |
| Minimum–maximum des séries, ms | 27,297–34,298 | 7,722–11,410 |
| Lectures de profils pour tool:git seul | 2 | 0 |

Mesure synthétique du traitement local. Aucun gain mesuré de tokens, d’appels IA ou de performance d’une session native. Les événements restent en mémoire uniquement pendant l’appel. Pas de nouvelle dépendance.

## Critères

- Tests des résultats, compteurs, session et décodage unique.
- Échec CLI et résultat incomplet toujours refusés.
- Suite complète Linux et CI Windows/Linux sur le SHA candidat.
- Audit indépendant avant push.
- Aucun push main, aucune fusion automatique.
