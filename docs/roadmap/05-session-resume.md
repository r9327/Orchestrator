# Lot 05 — Reprise des sessions, worktrees et progression

Statut : reprise locale SQLite et worktrees. CLI réelles : Codex Linux FAIL (authentification), reprise réelle et Claude NOT_RUN.

## Dépendances

#3 et #4 pour la reprise fiable et le verrou.

## Périmètre

- Réutiliser les identifiants de session réellement retournés par Codex et Claude lorsque leur CLI supporte la reprise ; remplacer l’éphémère uniquement quand utile.
- Réutiliser le worktree isolé du même lot pour les corrections ; enregistrer HEAD de départ, identifiant de tâche, développeur, session, statut, diff et résultats dans SQLite existant.
- Après interruption, reprendre au dernier point sûr sans réexécuter les validations déjà valides ; si HEAD ou diff a changé, invalider seulement les éléments concernés.
- Prévoir un résumé de handoff compact pour changement d’IA, contexte minimal, et une reprise nouvelle session si l’ancienne est indisponible.
- Détecter répétitions d’erreurs et absence de progrès ; borner les relances, escalader au besoin sans boucle stérile.

- Sauvegarder atomiquement dans SQLite existant l’objectif, les lots, la phase, les critères/commandes et les références Git nécessaires ; migrations compatibles avec les données existantes, reprise idempotente et abandon explicite sans perte du travail.
- Un résultat réutilisé doit correspondre au commit/diff, profil de validation, environnement et entrées qui l’ont produit. Conserver un identifiant de tâche stable ; respecter le budget configurable actuel au lieu de créer un nouvel identifiant pour contourner les limites.
- Après un lot intégré et confirmé, nettoyer uniquement les worktrees temporaires propres et devenus inutiles ; préserver ceux qui contiennent des modifications non intégrées, et permettre une reprise manuelle.

## Critères d’acceptation

- [ ] Un lot interrompu puis relancé reprend le même worktree et la session si disponible, sans perte de modifications.
- [ ] Tests de redémarrage, session expirée, HEAD modifié et relance après correction.
- [ ] Les états d’échec et les artefacts nécessaires restent inspectables ; aucun jeton ni prompt sensible enregistré inutilement.
- [ ] Une erreur identique récurrente conduit à un arbitrage ou un blocage documenté, sans gaspillage infini.

- [ ] Test de crash entre exécution, écriture de l’état et intégration : ni double intégration, ni perte de modifications, ni réutilisation d’un test obsolète ; reprise sur migration d’une base ancienne.
- [ ] Test de nettoyage sûr (worktree propre terminé versus travail à conserver) et de budget épuisé sans relance stérile.

## Hors périmètre

Pas de nouvelle base de données, pas de stockage de credentials, pas de stratégie d’équilibrage strict.

## Règles de réalisation

- Lire les AGENTS.md et documentations du dépôt ; respecter les interfaces et la licence MIT originelles.
- Repartir du main intégrant les dépendances avant de commencer ; repositionner cette PR si sa base transitoire est encore la branche fix/strict-validation.
- Implémenter le périmètre réel, préserver ce qui fonctionne, préférer les scripts déterministes et le plus petit code utile sans dépendance superflue.
- Ne pas déclarer les contrôles absents ou non exécutés comme verts. Tests locaux ciblés puis CI finale ; ne passer Ready qu’après développement et validation locale. Fusion dans l’ordre des dépendances après CI verte réelle et absence de conflit.
- Ne pas toucher main via push direct, ne pas forcer une fusion, ne pas activer d’API facturée. La présente PR est un plan, pas une livraison.
