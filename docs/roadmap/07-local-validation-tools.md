# Lot 07 — Graphify, Atlas Doctor et validation locale intelligente

Statut : préparation de développement ; aucun objectif ne doit être considéré réalisé par la seule présence de ce fichier.

## Dépendances

#2 (contrôles stricts), #3 (Windows), #4 (diff et worktree) ; préparation parallèle possible.

## Périmètre

- Ajouter un profil de validation réutilisable configurable par dépôt, avec commandes argv, cwd, dépendances et seuils explicitement documentés.
- Atlas : retrouver les commandes Graphify et Doctor réelles depuis AGENTS.md, README, documentation et scripts de Dof-Atlas ; ne pas inventer de CLI et ne pas modifier Atlas depuis cette PR.
- Graphify : cartographier au début et actualiser selon changements pertinents (idéalement incrémental si réellement supporté) ; ne pas refaire les lectures identiques.
- Doctor/tests : sélection ciblée par fichiers, modules et risques ; exécuter les contrôles complets pertinents à la fin, sans déléguer des scripts déterministes à une IA.
- Distinguer contrôles requis, facultatifs, absents, timeout, PASS/FAIL/NOT_RUN ; contrôler les sorties, rapport et diff final ; conserver preuves utiles.

## Critères d’acceptation

- [ ] Un profil générique s’exécute sur un dépôt de test ; un profil Atlas documente les commandes vérifiées et leur configuration Windows.
- [ ] Les commandes requises absentes, non exécutées ou rouges empêchent un verdict vert ; tests des échecs et timeouts.
- [ ] Une modification localisée n’entraîne pas de reconstruction Graphify ni de campagne complète sans justification.
- [ ] Aucun ajout de dépendance lourde, pas d’appel IA implicite ; si Graphify exige une IA, le signaler et ne pas l’activer sans configuration.

## Hors périmètre

Pas de changement des objectifs fonctionnels Atlas, pas de promesse de support Graphify non vérifiée.

## Règles de réalisation

- Lire les AGENTS.md et documentations du dépôt ; respecter les interfaces et la licence MIT originelles.
- Repartir du main intégrant les dépendances avant de commencer ; repositionner cette PR si sa base transitoire est encore la branche fix/strict-validation.
- Implémenter le périmètre réel, préserver ce qui fonctionne, préférer les scripts déterministes et le plus petit code utile sans dépendance superflue.
- Ne pas déclarer les contrôles absents ou non exécutés comme verts. Tests locaux ciblés puis CI finale ; ne passer Ready qu’après développement et validation locale. Fusion dans l’ordre des dépendances après CI verte réelle et absence de conflit.
- Ne pas toucher main via push direct, ne pas forcer une fusion, ne pas activer d’API facturée. La présente PR est un plan, pas une livraison.
