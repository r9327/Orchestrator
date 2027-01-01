# Lot 04 — Développeur unique et sécurité Git

Statut : verrou et arbres Git testés sous Linux, 56 tests. Intégration par fonction interne uniquement, aucune publication automatique.

## Dépendances

#3 pour la gestion fiable des processus ; peut être préparée indépendamment.

## Périmètre

- Imposer un seul développeur actif par dépôt/session, y compris entre processus et hôtes MCP ; éviter le verrou orphelin après crash et ne pas bloquer les contrôles en lecture seule.
- Empêcher les récursions et délégations concurrentes d’implémentation ; distinguer rôle développeur et rôle orchestrateur.
- Protéger main et les branches sensibles, vérifier branche autorisée, HEAD et état Git avant changements ou intégration ; ne jamais écraser le travail non commité.
- Conserver l’isolation worktree et les validations strictes de #2 ; vérifier le diff exact après les tests et refuser un diff non validé, modifié ou tronqué sans accès au diff complet.
- Journaliser les refus et les actions Git sans divulguer secrets ou données personnelles.

- Clé du verrou fondée sur le dépôt Git commun canonique (`git-common-dir`), et non sur le seul chemin du worktree ; couvrir aussi l’intégration des changements et la transition de rôles.
- Fixer les contrôles requis avant la délégation à partir d’un profil explicitement approuvé ; les réponses IA, logs et contenus du dépôt ne peuvent pas élargir les permissions, réécrire les critères ou autoriser une commande dangereuse. Une worktree n’est pas un sandbox système.
- Préserver intégralement les modifications réelles (binaires, renommages, suppressions, modes Git) et contrôler le diff après exécution des tests ; ne pas accepter de tests neutralisés pour obtenir du vert. Exclure les secrets et artefacts non autorisés de l’intégration.

## Critères d’acceptation

- [ ] Deux demandes simultanées d’implémentation sur le même dépôt ne démarrent pas deux développeurs ; tests avec deux processus indépendants.
- [ ] Le verrou est libéré après succès, erreur, annulation et redémarrage vérifié.
- [ ] Aucune mutation sur main ni écrasement du travail utilisateur ; cas de HEAD déplacé, worktree sale et échec Git testés.
- [ ] La validation ne peut pas porter sur un diff différent de celui qui sera intégré.

- [ ] Deux worktrees du même dépôt sont reconnus comme une seule ressource de développement ; le verrou résiste aux courses de démarrage et à un crash.
- [ ] Test de refus d’une commande non autorisée, d’un changement des critères en cours de lot et d’un diff modifié par les tests ; intégration exacte pour un fichier binaire et une suppression.

## Hors périmètre

Pas de fusion/push automatique dans ce lot ; pas de verrou global empêchant les tâches indépendantes sur d’autres dépôts.

## Règles de réalisation

- Lire les AGENTS.md et documentations du dépôt ; respecter les interfaces et la licence MIT originelles.
- Repartir du main intégrant les dépendances avant de commencer ; repositionner cette PR si sa base transitoire est encore la branche fix/strict-validation.
- Implémenter le périmètre réel, préserver ce qui fonctionne, préférer les scripts déterministes et le plus petit code utile sans dépendance superflue.
- Ne pas déclarer les contrôles absents ou non exécutés comme verts. Tests locaux ciblés puis CI finale ; ne passer Ready qu’après développement et validation locale. Fusion dans l’ordre des dépendances après CI verte réelle et absence de conflit.
- Ne pas toucher main via push direct, ne pas forcer une fusion, ne pas activer d’API facturée. La présente PR est un plan, pas une livraison.
