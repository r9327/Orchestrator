# Lot 03 — Compatibilité Windows native et processus

Statut : préparation de développement ; aucun objectif ne doit être considéré réalisé par la seule présence de ce fichier.

## Dépendances

#2 (validation stricte)

## Périmètre

- Adapter le lancement et l’arrêt des processus pour Windows sans régression POSIX ; gérer annulation, timeout et descendants, y compris si le processus principal est déjà terminé.
- Résoudre de façon sûre les chemins des CLI Codex, Claude, Python et Git (espaces, Unicode, chemins Windows/PowerShell et éventuels wrappers npm), sans shell non maîtrisé.
- Conserver le protocole MCP et les permissions, les sorties bornées et les codes d’erreur ; ne pas masquer les échecs.
- Ajouter la matrice CI Windows/Linux avec les tests utiles et documenter installation, limitations et configuration.

- Appliquer la gestion des processus, des timeouts et des sorties bornées aux validations/Doctor et aux commandes Git longues également ; une annulation MCP ne doit pas laisser les tests continuer en arrière-plan.
- Accepter un dépôt explicitement autorisé sur un autre disque Windows ou dans un worktree, avec chemin canonique vérifié (casse, espaces, jonctions et chemins relatifs), sans élargir arbitrairement l’accès.
- Configurer les délais MCP en cohérence avec la durée maximale des agents et des validations ; préserver les codes de sortie et JSON sur les deux plateformes.

## Critères d’acceptation

- [ ] Tests existants et nouveaux tests de lancement, annulation et timeout passent sur Windows et Linux.
- [ ] Aucun processus enfant orphelin lors d’une annulation, d’un timeout ou de la fermeture du MCP ; preuve par test d’intégration.
- [ ] Détection explicite des CLI introuvables ou incompatibles ; commande Windows avec espaces et caractères spéciaux testée.
- [ ] Smoke test avec les deux CLI authentifiées sur Windows lorsque l’environnement les fournit ; sinon statut NOT_RUN explicite, sans certification fictive.

- [ ] Test d’annulation pendant un test/Doctor long et de fermeture du client pendant une validation ; fin des descendants même si leur parent est sorti.
- [ ] Test de chemin autorisé hors du dossier utilisateur et test de refus d’un chemin hors périmètre ; journaux bornés et caractères Unicode conservés.

## Hors périmètre

Pas de réécriture du moteur MCP, pas d’API payante, pas de routage de quotas.

## Règles de réalisation

- Lire les AGENTS.md et documentations du dépôt ; respecter les interfaces et la licence MIT originelles.
- Repartir du main intégrant les dépendances avant de commencer ; repositionner cette PR si sa base transitoire est encore la branche fix/strict-validation.
- Implémenter le périmètre réel, préserver ce qui fonctionne, préférer les scripts déterministes et le plus petit code utile sans dépendance superflue.
- Ne pas déclarer les contrôles absents ou non exécutés comme verts. Tests locaux ciblés puis CI finale ; ne passer Ready qu’après développement et validation locale. Fusion dans l’ordre des dépendances après CI verte réelle et absence de conflit.
- Ne pas toucher main via push direct, ne pas forcer une fusion, ne pas activer d’API facturée. La présente PR est un plan, pas une livraison.
