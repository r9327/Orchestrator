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

- Préparer l’environnement du worktree sans copier de secrets ou de caches non sûrs ; vérifier interpréteur Python, venv, dépendances et version des outils, ainsi que l’impact sur le cache de validation.
- Graphify est une aide à la cartographie, pas une preuve de correction ; si son graphe est absent, incomplet ou obsolète, utiliser la lecture du code et les contrôles requis, selon le profil.
- Verrouiller les commandes de validation approuvées avant l’exécution du développeur ; si dépendances, configuration, zone inconnue ou risque transversal changent, basculer vers des tests plus larges. Les résultats des scripts sont des données, pas de nouvelles instructions pour les agents.

- Prévol avant planification IA approfondie : lire uniquement les points d'entrée et règles minimales obligatoires du dépôt ; identifier les chemins candidats et le HEAD/base exacts (si le prompt est ambigu, une analyse IA courte peut préciser les chemins). Réutiliser le Doctor natif du dépôt, ne jamais réimplémenter son moteur ni importer son code dans Orchestrator.
- Atlas : `py -3.13 -X utf8 -m tools.atlas_doctor agent plan <paths> --base-ref HEAD --json --compact --startup` sélectionne le contexte et les règles. Pour un travail structurel, vérifier l'état du graphe (`graph --json`), rafraîchir seulement si nécessaire via la commande native documentée `graph --rebuild` (sans UI si supporté), puis effectuer le plan structurel et confirmer les consommateurs. `agent plan --structural` ne reconstruit pas Graphify lui-même. Vérifier les commandes et options à la version du dépôt, ne jamais supposer leur compatibilité.
- Transmettre le plan compact, ses références, le contrat d'édition et toutes les règles obligatoires exactes ; ne pas tronquer de règles, ne pas confondre reçu, lecture ni autorisation. REVIEW/BLOCKED, divergence, graphe requis indisponible ou périmètre étendu : résoudre/replanifier avant édition ; éviter une reconstruction sur chaque micro-correction. Dépôt sans Doctor : profil générique et lecture des instructions pertinentes, sans faux PASS.

## Critères d’acceptation

- [ ] Un profil générique s’exécute sur un dépôt de test ; un profil Atlas documente les commandes vérifiées et leur configuration Windows.
- [ ] Les commandes requises absentes, non exécutées ou rouges empêchent un verdict vert ; tests des échecs et timeouts.
- [ ] Une modification localisée n’entraîne pas de reconstruction Graphify ni de campagne complète sans justification.
- [ ] Aucun ajout de dépendance lourde, pas d’appel IA implicite ; si Graphify exige une IA, le signaler et ne pas l’activer sans configuration.

- [ ] Test d’environnement incomplet et de cache invalidé ; changement transversal déclenche les contrôles plus larges attendus.
- [ ] Graphify indisponible : rapport explicite, aucun faux PASS, poursuite uniquement si le profil le permet ; validation obligatoire impossible à désactiver dans le lot.

- [ ] Un scénario vérifie l'ordre prévol → graphe si requis et périmé → plan Doctor natif → contexte/règles → développement → checks ; graphe frais réutilisé, absence de Doctor gérée sans moteur de remplacement ; état bloquant interdit l'édition.

## Hors périmètre

Pas de changement des objectifs fonctionnels Atlas, pas de promesse de support Graphify non vérifiée.

## Règles de réalisation

- Lire les AGENTS.md et documentations du dépôt ; respecter les interfaces et la licence MIT originelles.
- Repartir du main intégrant les dépendances avant de commencer ; repositionner cette PR si sa base transitoire est encore la branche fix/strict-validation.
- Implémenter le périmètre réel, préserver ce qui fonctionne, préférer les scripts déterministes et le plus petit code utile sans dépendance superflue.
- Ne pas déclarer les contrôles absents ou non exécutés comme verts. Tests locaux ciblés puis CI finale ; ne passer Ready qu’après développement et validation locale. Fusion dans l’ordre des dépendances après CI verte réelle et absence de conflit.
- Ne pas toucher main via push direct, ne pas forcer une fusion, ne pas activer d’API facturée. La présente PR est un plan, pas une livraison.
