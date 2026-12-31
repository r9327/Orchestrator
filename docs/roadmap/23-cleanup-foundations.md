# V1.2.1 — Ménage du socle : pont MCP, fiches communes, code, CI et documentation

## Dépendance et état

Préparation documentaire uniquement : aucun lot réalisé, aucun PASS. Commencer après la fusion de #22, depuis `main` à jour, et préserver #21. Ne pas modifier le worktree de #22.

Suite : #24 (stabilisation, coût, vitesse), #25 (maxi-audit à l'aveugle), #26 (corrections et certification). Le ménage passe avant, pour que les mesures et l'audit portent sur le moteur final.

**Hors périmètre** : preuves de gain en tokens, en temps et en quota, reset réel, longues sessions, activation des fiches par défaut (#24) ; nouveaux projets externes (V1.3) ; nouveaux fournisseurs (V1.4). Aucune campagne native ici.

## Décisions du mainteneur (31/12/2026)

- L'ancien pont MCP ne sert plus : le supprimer.
- Les skills et les plugins passent exclusivement en local, dans **un seul endroit commun à toutes les IA**.
- Le contenu prévu en #23 est décalé en #24, celui de #24 en #25, celui de #25 en #26.

## Méthode de travail

1. GPT prépare le prompt et la PR.
2. Claude Code développe.
3. Codex audite en lecture seule le candidat exact et rend ses constats.
4. Claude vérifie chaque constat dans le code, corrige ceux qui sont confirmés et réfute les autres avec une preuve.

**Règle d'arrêt proposée.** Le cahier #22 affiche 18 audits en échec, soit environ 12 millions de tokens lus, cache compris, avec des corrections qui se défaisaient l'une l'autre. Pour cette PR :

- un audit par étape cohérente, puis un audit final ;
- un contre-audit seulement pour un défaut majeur ou critique corrigé, avec le diff et les critères concernés ;
- après deux échecs sur le même mécanisme : le simplifier ou le retirer ;
- jamais de nouvel audit pour gagner 0,1 point ;
- au-delà de trois audits sur une étape : s'arrêter et demander au mainteneur.

## Constat de départ

Mesures du 31/12/2026 sur `a41eb6d` (#20 fusionnée, sans #22), sous Linux avec Python 3.13. **À refaire après la fusion de #22.** Les notes de la revue sont un jugement, pas une certification.

| Sujet | Mesure |
|---|---|
| Tests | 765 lancés, 0 échec, 9 ignorés ; 482 s sur deux cœurs |
| Taille | `src/` 7 084 lignes, `scripts/` 1 635, `tests/` 10 467 ; aucun fichier au-dessus de 1 000 lignes |
| Complexité (radon) | `engine.execute` 53, `routing.choose` 42, `routing.judge_windows` 40, `validation.freeze` 38, `cli.main` 38, `controller.run_batch` 36 |
| Types | Aucune annotation trouvée sur 424 fonctions ; Pyright (cible Windows, Python 3.12) : 88 erreurs dans `src/` et `scripts/` |
| Ruff `E4,E7,E9,F,B` | 26 B023 (variable de boucle dans une fonction), 10 B905, 1 E402 |
| Erreurs ignorées | 13 blocs `except` de `src/` ne font que `pass` ou `continue` |
| CI | Tests, compilation et lanceur Windows ; ni style ni typage |
| Documentation | Cahiers #16 à #20 : environ 42 000 mots |
| Versions | Aucun tag Git, alors que `SECURITY.md` annonce 0.4.x |

## M0 — Des audits qui remettent en cause l'existant

Constat du mainteneur : dans une conversation neuve, un audit complet du dépôt donne 8 à 9, sans relever que le pont MCP ne sert plus. La revue du 31/12/2026 donne 7, ou 7,7 sans compter les preuves de gain et d'autonomie.

Causes probables, non démontrées :

- `AGENTS.md`, lu automatiquement par Codex, fixe une note attendue (9,5/10) ;
- il présente le pont comme un élément connu, et le cahier #17 classe ses fichiers sans défaut : l'auditeur vérifie qu'il marche, pas qu'il est utile.

**1. Nettoyer `AGENTS.md`**

- [ ] Remplacer la note minimale de 9,5/10, le seuil par axe et l'objectif de complexité 10/10 par une règle vérifiable : aucun défaut majeur ou critique ouvert, chaque défaut prouvé, tests verts.
- [ ] Ajouter : « La présence d'un élément dans le dépôt ne prouve pas qu'il est utile. »
- [ ] Retirer la ligne sur le pont MCP, en même temps que le pont (M1).
- [ ] Renvoyer l'auditeur, et lui seul, vers `docs/audit.md`.
- [ ] Aligner la grille 10/10 de `docs/README.md` et les seuils repris dans les cahiers #24 à #26. Garder ses dix questions si elles sont utiles, sans score.

**2. Créer `docs/audit.md`**

Une page au maximum, commune à Claude et à Codex, lue seulement pour un audit :

- [ ] **Audit de PR** : choisir les trois endroits les plus risqués et essayer de les casser. Pour chaque défaut : fichier, ligne, scénario exact, preuve. Signaler tous les défauts en une seule fois.
- [ ] **Audit du dépôt** : pour chaque partie, à quoi sert-elle, qui l'utilise vraiment, que perd-on si on la supprime ? Lister ce qui ne devrait plus exister.
- [ ] **Toujours** : aucune note ; dire ce qui a été lu, lancé et non vérifié ; poser au propriétaire les questions que le code ne tranche pas.
- [ ] **Interdit** : s'appuyer sur les anciens audits, les notes ou les « DONE » des cahiers.

**Terminé quand** : plus aucune consigne active ne donne de note à atteindre, et `docs/audit.md` tient sur une page. Ces changements ne garantissent pas des audits plus profonds : #25 le vérifiera à l'aveugle.

## M1 — Supprimer le pont MCP et les restes du projet d'origine

- [ ] Retirer `src/agent_orchestrator.py`, `mcp.json`, `scripts/codex_plugin_mcp.py`.
- [ ] Retirer le plugin Codex : `plugin.json`, `.agents/`, `skills/agent-orchestration/`.
- [ ] Retirer `site/`, `.impeccable/`, `docs/upstream/`, `docs/example-complex-task.ru.md`, et les documents qui ne décrivent que le site ou le pont.
- [ ] Retirer les réglages et l'analyse de sortie d'Antigravity (`agy`) et d'OpenCode : le contrôleur autonome n'utilise que Claude et Codex. V1.4 les réintroduira si besoin.
- [ ] Chercher ensuite le code du moteur, du stockage et de la configuration qui n'avait que le pont comme consommateur. Une base existante doit rester lisible ou être refusée clairement.
- [ ] Trier les sept fichiers de tests qui importent ou lancent le pont : `test_agent_orchestrator`, `test_boundaries`, `test_entrypoints`, `test_lot2`, `test_lot3`, `test_simplification`, `test_sobriety`. Un test qui protège aussi le moteur est réécrit sur le moteur, jamais effacé en silence.
- [ ] Mettre à jour `AGENTS.md`, `README.md`, l'architecture, la configuration et `CHANGELOG.md`.
- [ ] Garder `LICENSE` (MIT, Alexander Blinov) et l'origine dans `UPSTREAM.md`.

**Terminé quand** : aucune référence active au pont ne reste, le lanceur Windows et une tâche simulée complète passent, et chaque test retiré est justifié.

## M2 — Un seul endroit pour les règles, skills et plugins

Un seul **dossier**, pas un seul gros fichier : une IA qui relirait tout à chaque appel gaspillerait le quota.

- [ ] `AGENTS.md` : règles communes de développement de ce dépôt, sans copie par fournisseur. Les projets pilotés gardent leurs propres règles.
- [ ] Dossier de fiches de #22 (`src/skill_cards/`) : seule source de conseils, commune à Claude et à Codex. Une fiche par sujet, deux au plus par appel.
- [ ] Fusionner les trois fiches de `src/ecc/` dans ce dossier, sans doublon avec les fiches `security` et `simplification`. Vérifier provenance, licence et SHA-256. Une seule option de politique au lieu de `ecc` et `skills`, avec un message clair pour une ancienne politique.
- [ ] Attention : #22 a essayé d'élargir la règle d'ECC, puis l'a retirée, car elle changeait l'audit allégé (`light_audit`). Traiter ce lien explicitement.
- [ ] Plugins externes : reprendre seulement les idées utiles sous forme de fiches. Aucun plugin natif, hook ou MCP chargé par les CLI.
- [ ] Outils (ast-grep, Gitleaks, Context7) : lancés par Orchestrator, jamais installés une fois par IA.
- [ ] Les fiches restent désactivées par défaut. #24 décide, fiche par fiche, de garder, d'adapter ou de supprimer.

**Terminé quand** : une seule source et une seule option existent, Claude et Codex reçoivent la même fiche pour un même rôle, et les prompts ne changent pas quand l'option est coupée.

## M3 — Clarifier le code

- [ ] Découper par responsabilité `execute` (89 lignes, 16 paramètres), `choose`, `judge_windows`, `freeze`, `main` et `run_batch`. Pas de nouvelle couche ni de découpage pour le chiffre.
- [ ] Alléger `controller.py` (968 lignes) et `engine.py` (843) si une responsabilité distincte s'en dégage.
- [ ] Annoter d'abord les interfaces entre modules, puis traiter les 88 erreurs Pyright.
- [ ] Examiner les 26 alertes B023 une par une : vrai défaut corrigé avec un test, ou faux positif justifié.
- [ ] Examiner les 13 blocs qui ignorent une erreur : commentaire qui dit pourquoi, trace, ou correction.

**Terminé quand** : le comportement est identique sur la suite complète, et chaque fonction citée est simplifiée ou son maintien est motivé.

## M4 — CI et tests

- [ ] Ajouter Ruff et Pyright à la CI Windows, versions épinglées. La dette existante est notée et ne peut que baisser. Ce sont des outils de développement, pas des dépendances du moteur.
- [ ] Mesurer la couverture une fois, puis tester les cas importants oubliés. Aucun pourcentage imposé.
- [ ] Renommer les tests par sujet (`test_lot2`, `test_lot3`, `test_core14`, `test_blockers16`, etc.) sans perdre de cas : comparer le nombre et la liste des tests avant et après.
- [ ] Trouver les tests les plus lents et réduire la durée de la suite, sans retirer de protection.

**Terminé quand** : la CI refuse une nouvelle erreur de style ou de type, et aucun test n'a disparu sans justification.

## M5 — Documentation

- [ ] Réécrire le README autour du moteur autonome : à quoi il sert, installation, première tâche, limites.
- [ ] Garder quatre guides courts : installation Windows, usage, configuration, architecture.
- [ ] Déplacer les cahiers #16 à #20 dans `docs/archive/`, avec leurs liens corrigés.
- [ ] Choisir une seule langue pour les guides. Le code et ses messages restent en anglais, les cahiers en français (`AGENTS.md`).
- [ ] Mettre à jour l'index et la roadmap de `docs/README.md` avec la nouvelle numérotation, en préservant #21.
- [ ] Corriger les documents de #22 qui renvoient à #23 pour le bénéfice des fiches : c'est maintenant #24.

**Terminé quand** : aucun lien interne n'est cassé et une personne qui découvre le projet peut l'installer avec le seul README.

## M6 — Version et installation

- [ ] Choisir un numéro de version, aligner `CHANGELOG.md` et `SECURITY.md`, puis créer un tag après accord du mainteneur.
- [ ] Tester sur un Windows propre : installation, mise à jour depuis la version précédente et retour arrière, sans perte d'état ni de réglages.

**Terminé quand** : les trois parcours sont essayés sur une vraie machine. Sinon, écrire NOT_RUN.

## Ordre et livraison

1. M0 : les audits des lots suivants en profitent.
2. M1, puis M2 : moins de code à reprendre ensuite.
3. M3, puis M4.
4. M5, puis M6.

Un commit cohérent par sujet. Si le diff devient trop gros pour un audit fiable, livrer M0, M1, M2 et M5 d'abord, puis M3, M4 et M6 dans une autre PR : décision du mainteneur.

Contrôles avant livraison : ceux d'`AGENTS.md`. Ses seuils actuels restent valables jusqu'à la livraison de M0, puis la nouvelle règle les remplace. CI Windows finale sur le candidat exact. Aucune fusion automatique.

## Suivi

| Lot | État |
|---|---|
| M0 — Audits | NON_DONE |
| M1 — Pont MCP | NON_DONE |
| M2 — Fiches communes | NON_DONE |
| M3 — Code | NON_DONE |
| M4 — CI et tests | NON_DONE |
| M5 — Documentation | NON_DONE |
| M6 — Version et installation | NON_DONE |
