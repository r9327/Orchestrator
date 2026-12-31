# V1.2.1 — Ménage du socle : audits, pont MCP, fiches communes, code et documentation

## En clair

Orchestrator garde un vieux système dont personne ne se sert, deux réserves de conseils pour les IA et une règle de notes qui pousse les audits à tourner en rond. Cette PR les retire. Le moteur doit faire **exactement la même chose** après, avec moins de code.

État : terminé, à fusionner par le mainteneur. Voir le suivi. #22 est fusionnée (`b154fe1`). Suite : #24 (coût et vitesse), #25 (audit à l'aveugle), #26 (corrections et certification).

## Décisions du mainteneur (31/12/2026)

1. L'ancien pont MCP ne sert plus : le supprimer.
2. Les skills et plugins sont exclusivement locaux, dans **un seul endroit commun à toutes les IA**.
3. Un audit ne vise plus une note. Pour #22 et #23, cette décision remplace les seuils 9,5/10, 9 par axe et 10/10 encore écrits dans `AGENTS.md` et `docs/README.md`.
4. Développement autonome, sans validation manuelle à chaque étape.

**Hors périmètre** : gains de tokens, de temps ou de quota, activation des fiches, campagne native (#24) ; nouveaux outils (V1.3) ; nouveaux fournisseurs (V1.4) ; serveur et interface (V1.7, V2.0). Une idée hors périmètre se note en une ligne, sans la développer.

## Règles de travail

**Rôles** : GPT prépare prompts et PR. Claude Code développe. Codex audite en lecture seule. Claude vérifie chaque constat dans le code avant de corriger, et réfute les faux avec une preuve : un constat n'est pas un ordre.

**Audits : deux au total**, un après M2, un à la fin.

- Un seul contre-audit par audit, limité aux défauts majeurs corrigés.
- Si le même mécanisme échoue encore, le simplifier ou le retirer. Pas de troisième passage.
- Un défaut majeur a un scénario reproductible, dans un usage prévu, avec une conséquence réelle. Le reste est mineur : corrigé si c'est simple, sinon noté, sans nouvel audit.
- Une note ou un « FAIL » sans défaut majeur prouvé ne bloque pas.

**Décisions** : quand le cahier tranche, appliquer. Quand il ne tranche pas, choisir la solution la plus simple qui se défait facilement, et l'écrire dans le suivi. Interroger le mainteneur seulement pour une perte de données, une dépense, une publication ou un vrai choix de produit : une question courte, sans jargon, avec une recommandation.

**Si le cahier et le code se contredisent, le code a raison** : vérifier, corriger le cahier, continuer.

## Mesures de départ

Relevées sur la #22 (`4d57f63`), sous Linux, Python 3.13. À relancer une fois sur `main` après la fusion.

| Sujet | Mesure |
|---|---|
| Tests | 798 définis ; tous les modules passent, un par un |
| Couverture (lignes et branches) | 94 % ; `windows_job.py` à 0 %, car il ne tourne que sous Windows |
| Taille de `src/` | 7 299 lignes, dont 436 pour le pont |
| Pyright (cible Windows, 3.12) | 87 erreurs : 51 dans `src/`, 36 dans `scripts/` |
| Ruff `E4,E7,E9,F` | 1 alerte, dans un script du pont |
| Complexité (radon) | `execute` 53, `choose` 42, `cli.main` 42, `freeze` 41, `judge_windows` 40, `run_batch` 36 |
| Modules de test les plus lents | `test_pipeline` 222 s, `test_lot3` 133 s, `test_outcomes` 111 s, `test_controller` 86 s |

Relancées une fois sous Windows, Python 3.15, sur `main` après la fusion de #22 (`b154fe1`), puis à la fin de M6 :

| Sujet | `main` | #23 |
|---|---|---|
| Tests, suite complète en parallèle | 797, 0 échec, 179 s | 780, 0 échec |
| Lignes de `src/` | 7 299 | 6 807 |
| Lignes de `tests/` | 10 904 | 10 561 |
| Pyright sur `src/` (cible Windows, 3.12) | 51 erreurs | 0 |
| Ruff `E4,E7,E9,F` | 5 alertes, aucune dans `src/` | 0 |
| Complexité (radon) | `execute` 53, `choose` 42, `cli.main` 42, `freeze` 41, `judge_windows` 40 | `execute` 32, `choose` 33, `cli.main` 40, `judge_windows` 41 ; `freeze` 25 |

La couverture et la durée de chaque module n'ont pas été relevées de nouveau.

**Vérifié, donc à ne pas rouvrir sans reproduction :**

- Les 8 alertes B023 de `src/` (`routing`, `search`, `validation`) : la fonction est appelée dans le même tour de boucle, pas de défaut. Les 18 autres sont dans `scripts/stress_tools.py`.
- Les 13 blocs `except` qui ne font que `pass` ou `continue` ont été relus : aucun défaut évident.
- La couverture est bonne : pas de campagne de nouveaux tests.

## M0 — Des audits sans note

- [x] `AGENTS.md` : remplacer les deux règles de seuils par « aucun défaut majeur ouvert, chaque défaut prouvé, contrôles verts ». Ajouter : « La présence d'un élément dans le dépôt ne prouve pas qu'il est utile. »
- [x] `docs/README.md` : garder les dix questions de complexité si elles servent, sans score ni titre « 10/10 ».
- Aligner les seuils des cahiers #24 à #26 quand chacun commencera, pas ici : ils sont sur d'autres branches.
- [x] Créer `docs/audit.md`, une page au maximum, avec les deux demandes de la section « Prompts ». Seul l'auditeur le lit.

**Preuve** : `git grep -nE '9,5|10/10' -- AGENTS.md ':(glob)docs/*.md'` ne renvoie rien.

## MQ — Quota sans validation humaine

But : Orchestrator ne doit plus jamais attendre un humain à cause du quota. Lot demandé par le mainteneur le 31/12/2026.

- [x] Supprimer l'obligation de définir `ORCHESTRATOR_CLAUDE_EXTRA_USAGE_DISABLED` et `ORCHESTRATOR_CODEX_EXTRA_USAGE_DISABLED`. Leur absence ne bloque plus un appel.
- [x] Supprimer `--confirm-quota`, `-ConfirmQuota`, `routing.confirm` et `needs_confirmation`, avec leurs textes, leur documentation et leur usage dans `scripts/essai_reel.py`. Chercher toute autre question du même type.
- [x] Refus de Claude avec une date de reset : attente puis reprise automatique, comme avant.
- [x] Refus sans date de reset ou de type inconnu : nouvel essai automatique espacé, une fois par heure par défaut, un seul appel à la fois, dans la limite d'attente de la tâche. L'état est conservé pour une reprise. Jamais de boucle rapide.
- [x] Codex : garder la lecture automatique du compte. Une lecture ratée est retentée seule, sans question.
- [x] Garder les protections automatiques : clés API retirées de l'environnement, arrêt si un fournisseur signale un usage payant, des crédits utilisés ou un dépassement activé. Dans ce cas seulement, arrêt net avec un message clair, sans question « oui/non ». Réglage corrigé, une simple relance suffit : aucun ancien refus ne reste bloqué pour toujours.
- [x] Tests sans IA : variables absentes, refus daté, refus sans date, type inconnu, ancien état enregistré en attente de confirmation, usage payant détecté, reprise après interruption.

**Preuve** : aucune demande de confirmation dans `src`, `scripts`, le lanceur et les guides actifs.

**Décisions prises :**

- `quota_wait_seconds` vaut maintenant 21 600 (six heures, le maximum) quand la politique ne dit rien, au lieu de 0. Avec 0, un refus arrêtait la tâche et quelqu'un devait la relancer. `0` garde l'ancien comportement.
- L'essai horaire est réservé dans la base commune avant l'appel : une seule tâche du PC l'utilise. Un programme coupé pendant l'essai laisse une attente normale d'une heure au plus.
- Un essai refusé à nouveau sans aucun travail ne compte pas dans le budget d'appels : sinon trois refus épuisaient une tâche.
- Une limite de débit sans date et une limite inconnue lue dans un texte suivent la même règle d'une heure, au lieu d'un arrêt.
- Un refus de paiement de Claude restait bloqué pour toujours : seul un appel pouvait le lever, et il était interdit. Chaque lancement l'oublie ; si le réglage n'a pas changé, le premier signal arrête à nouveau.

**Tests remplacés** dans `tests/test_quota_retry.py` : `test_operator_lifts_only_the_window_that_was_reset`, `test_only_a_known_reset_that_followed_the_refusal_rearms_without_a_confirmation`, `test_a_billing_refusal_is_not_lifted_by_the_reset_of_a_window`, `test_a_window_saved_by_an_older_version_still_waits_for_the_operator` et `test_confirmation_command`. Ils vérifiaient la commande de confirmation, qui n'existe plus.

## M1 — Supprimer le pont MCP

**Fichiers à retirer** : `src/agent_orchestrator.py`, `mcp.json`, `plugin.json`, `.agents/`, `skills/`, `scripts/codex_plugin_mcp.py`, `site/`, `.impeccable/`, `PRODUCT.md`, `DESIGN.md`, `docs/upstream/`, `docs/screenshots/`, `docs/example-complex-task.ru.md`.

**À garder** : `LICENSE` (MIT, Alexander Blinov) et `UPSTREAM.md`.

**Code qui n'avait que le pont comme utilisateur** (retrait simulé sur une copie, à confirmer) :

- [x] `process.cancel_request` et `MCP_REQUESTS`, puis `escalate_child_group`.
- [x] Le paramètre `request_id`, transmis dans `engine` et `process`, et `ACTIVE_CHILDREN_BY_REQUEST` : aucun appel du contrôleur ne le remplit.
- [x] `store.required_session_id`, `validation.with_rules`.
- [x] `engine.cleanup_task` : aucun usage trouvé, même avec le pont.
- [x] `AGENT_ORCHESTRATOR_HOST`, `settings.ORCHESTRATOR` et le filtre de `available_agents`.
- [x] `agy`, `opencode`, leurs analyseurs dans `cli_events`, et les agents personnalisés : le contrôleur n'appelle que Claude et Codex. Garder la personnalisation de ces deux-là, que le test du lanceur utilise.

**Pièges :**

- **Ne pas supprimer tout ce qui contient « mcp ».** `personal_mcp_off`, `--strict-mcp-config`, les lectures de `capabilities.py` et le compteur de `cli_events` **coupent ou recensent** les MCP personnels. Ce sont des protections du moteur.
- `MCP_STATE_LOCK` protège les processus du moteur : le renommer, pas le supprimer.
- `engine.execute`, le mode `research` et `CONSULT_TIMEOUT` servent aussi à la planification et à la relecture.
- Une base ou une tâche créée par une version précédente doit rester lisible, ou être refusée avec un message clair.

**Tests** : retirer le pont casse l'import de onze autres modules, certains seulement par ricochet (`test_audit_cost`, `test_metrics`, `test_outcomes`, `test_tools`, etc. passent par `test_lot2`).

- [x] Dans `test_agent_orchestrator.py` (56 tests), 24 appellent des fonctions du pont et 32 seulement le moteur ou des alias. Déplacer ceux qui protègent le moteur : arguments des CLI, lecture des réponses, arrêt des processus, contrôles, budget, sessions.
- [x] Réécrire sur le moteur la garantie des neuf tests qui appellent directement le pont dans `test_lot2`, `test_lot3` et `test_sobriety`, sauf si elle ne concerne que lui. Adapter les fonctions d'aide de `test_lot2` et de `test_simplification`, le test de `main` dans `test_boundaries` et `test_entrypoints`.
- [x] Écrire dans la PR la liste des tests retirés, chacun avec sa raison ou son remplaçant.

**Preuves** : suite complète et lanceur Windows verts. Aucun résultat pour :

```
git grep -nIiE 'agent_orchestrator\.py|codex_plugin_mcp|\bagy\b|antigravity|opencode|AGENT_ORCHESTRATOR_HOST' -- src scripts tests '*.ps1' README.md AGENTS.md ':(glob)docs/*.md'
```

**Décisions prises :**

- `engine.host_report`, `engine.revalidate` et la colonne `verdict` sont partis aussi : seul le pont les utilisait. Une base existante garde la colonne, que plus rien ne lit.
- Un agent inconnu dans `config.json` est refusé avec son nom, au lieu d'être ignoré. Avec `"enabled": false`, il est accepté.
- Une tâche d'une ancienne version reste lisible. Plus aucune livraison ne se passe de l'audit : l'ancien pont pouvait livrer sans.
- La liste des tests retirés est dans la description de la PR.

## M2 — Une seule réserve de conseils pour toutes les IA

Un seul **dossier**, pas un seul gros fichier : tout relire à chaque appel gaspillerait le quota.

| Besoin | Endroit unique |
|---|---|
| Règles de développement de ce dépôt | `AGENTS.md` |
| Consignes d'audit de ce dépôt | `docs/audit.md` |
| Conseils envoyés par le moteur à Claude ou à Codex | `src/skill_cards/`, deux fiches au plus par appel |
| Outils (ast-grep, Gitleaks, Context7) | Lancés par le moteur, jamais installés par IA |

- [x] Supprimer `src/ecc/` et l'option `ecc`. Ses trois listes font 900 octets et les fiches en couvrent l'essentiel. Ajouter seulement ce qui manque : secrets écrits en dur, XSS et CSRF dans `security` ; requêtes N+1 et listes sans limite dans `performance`. La liste d'architecture reste trop générale : ne pas la reprendre.
- [x] Reformuler au lieu de copier. Si un texte d'ECC est gardé, garder aussi sa licence.
- [x] Politique avec `"ecc": "off"` : acceptée. Avec une autre valeur : refus clair qui indique `skills`.
- [x] **Piège** : les listes de mots de `capabilities._CHECKS` servent aussi à choisir l'audit allégé (`light_audit`). Les garder sous un nom neutre, sans changer ce choix. #22 a déjà essayé de les élargir, puis est revenue en arrière.
- [x] Adapter `scripts/test-launcher.ps1`, qui utilise `ecc='auto'`, le statut, le dry run et la reprise d'une tâche qui contient un ancien reçu ECC.
- [x] Les empreintes des fiches modifiées sont recalculées. `skills` reste `off` par défaut : #24 décidera fiche par fiche.

**Preuves** : prompts identiques à ceux d'avant avec l'option coupée, même fiche pour Claude et Codex à rôle égal, choix de `light_audit` inchangé.

**Premier audit Codex ici**, sur M0 à M2.

**Décisions prises :**

- Le reçu du relecteur s'appelle maintenant `review_skills` dans l'état et le bilan, au lieu de `ecc_review`. Une tâche déjà commencée avec l'ancien nom garde son verdict et ses reçus : `test_a_task_of_the_version_with_ecc_keeps_its_verdict_and_its_receipts`.
- Une tâche commencée avec `"ecc": "auto"` ne peut pas être reprise : sa politique est refusée avec un message, et la changer demande une nouvelle tâche.
- Les trois variables `ECC_*` données aux IA sont parties : tous leurs crochets sont déjà coupés par les options des CLI.

**Tests retirés** : `test_exact_review_material_by_risk`, `test_no_read_on_disabled_denied_or_unrelated`, `test_bad_digest_and_missing_or_refused_file`, `test_required_checklist_blocks_before_work` et `test_ecc_alone_is_unchanged`, propres aux listes ECC. `tests/test_skills.py` vérifie déjà la même chose pour les fiches : choix, empreinte, fiche absente, option coupée.

**Résultat du premier audit** (`8f7d041`) : six défauts majeurs, tous vérifiés dans le code, tous vrais, tous corrigés avec un test qui échouait avant. Aucun n'est réfuté.

| Constat | Correction |
|---|---|
| Un compte qui autorise un usage payant n'arrêtait que l'appel suivant | Tout signal payant, de Claude ou de Codex, arrête l'appel en cours. Sa réponse est refusée avec la raison |
| Un type de fenêtre inconnu avec une date lointaine bloquait jusqu'à cette date | Seules les fenêtres connues sont crues sur leur date. Les autres sont essayées chaque heure |
| Un essai de plus d'une heure laissait partir un second essai | La réservation est renouvelée tant que l'essai tourne |
| Un essai refusé après avoir travaillé était remboursé | Le remboursement exige qu'aucune action n'ait eu lieu |
| Un refus de paiement enregistré avant cette PR bloquait encore jusqu'à une heure | La relance efface aussi la seconde trace que l'ancienne version laissait |
| Le réglage `parser` était accepté puis ignoré | Il est refusé, avec ce qu'il faut retirer |

**Contre-audit unique** (`f3ad0d5`), sans troisième passage. Quatre remarques, vérifiées dans le code :

- Vrai, corrigé : `overageEnabled=false` masquait un usage payant annoncé dans le même événement. Un seul signe suffit maintenant, quels que soient les autres champs.
- Vrai, corrigé : un refus plus récent, vu par un autre appel pendant un long essai, arrêtait le renouvellement de la réservation. Elle relit maintenant l'état à chaque fois et rend sa date à chaque refus.
- Réfuté : un type de fenêtre nommé `unscoped` garderait sa date. C'est un nom interne du moteur, aucun fournisseur ne l'envoie. Pas d'usage prévu.
- Réfuté : `"parser": "claude"` pour Claude est accepté sans effet. C'est la valeur déjà appliquée, donc exactement ce qui est demandé.

Ces deux corrections ont leur test. Elles seront relues par le second audit, qui couvre l'ensemble.

Défaut mineur corrigé : quatre cas ajoutés à `tests/skill_cases.json` pour les fiches `security` et `performance`.

## M3 — Clarifier le code, sans changer son comportement

- [x] Reprendre d'abord `execute` (16 paramètres), souvent plus simple une fois `request_id` parti, puis `choose` et `freeze`.
- [x] Reprendre `cli.main`, `judge_windows` et `run_batch` seulement si une responsabilité claire s'en détache. Sinon, l'écrire et passer.
- [x] Corriger les erreurs Pyright de `src/`, en annotant d'abord les fonctions appelées d'un module à l'autre. Pas de `# type: ignore` sans raison écrite.

**Interdit** : nouvelle couche, nouveau framework, découpage pour faire baisser un chiffre, changement de comportement caché dans un remaniement.

**Preuve** : les tests du comportement passent sans modification de leurs attentes.

**Décisions prises :**

- `execute` perd deux responsabilités qui se nomment : `call_provider` lance le CLI et rend la place dans le budget si rien n'a tourné ; `read_ending` dit ce que vaut la réponse. Il lui reste 13 paramètres : chacun a un appelant qui s'en sert.
- `choose` sépare la question (`_signals` : que répond chaque IA pour chaque rôle) du choix. `freeze` confie la liste des contrôles à `check_checks`.
- `cli.main`, `judge_windows` et `run_batch` restent entiers. `cli.main` est une suite d'étapes, `judge_windows` une seule décision, et `run_batch` une boucle dont chaque tour dépend du même état : les couper ferait passer six à huit valeurs d'un morceau à l'autre.
- Pyright trouvait 48 erreurs dans `src/` après M2, il n'en trouve plus. Une seule exception écrite, avec sa raison : `Popen._handle`, que Windows ne donne sous aucun nom public. Aucune erreur ne cachait un défaut observable. Hors d'un dépôt Git, le verrou répond maintenant « Not a Git checkout » au lieu d'une erreur Python.

## M4 — CI et tests

- [x] Ajouter à la CI Windows Ruff (`E4,E7,E9,F`) et Pyright sur `src/`, versions épinglées. Outils de développement seulement : le moteur reste sans dépendance. Si des erreurs Pyright restent, noter leur nombre, qui ne peut que baisser.
- [x] Renommer par sujet `test_lot2`, `test_lot3`, `test_core14`, `test_planning14`, `test_context14`, `test_blockers16`, `test_resume17`, `test_signals17`, `test_economy20`. Mettre les aides communes dans `fixtures.py`, pour qu'un module de test n'en importe plus un autre.
- [x] Comparer la liste des tests avant et après : aucune disparition non expliquée.
- [x] Regarder pourquoi `test_pipeline` prend 222 s. Accélérer les attentes ou les dépôts répétés si c'est simple, jamais en retirant une protection.

**Décisions prises :**

- Les versions sont dans `requirements-dev.txt`, les réglages dans `ruff.toml` et `pyrightconfig.json`. Pas de `pyproject.toml` : le moteur, quand il travaille sur son propre dépôt, en déduirait qu'il faut importer depuis `src/`.
- Les anciens noms deviennent : `test_audit`, `test_budget`, `test_capabilities`, `test_checks`, `test_context`, `test_economy`, `test_models`, `test_planning`, `test_proof`, `test_provenance`, `test_quota_signals`, `test_resume` et `test_scope`. Le seul test de `test_core14` est dans `test_boundaries`.
- `fixtures.py` contient les classes de base (`WorkflowCase`, `RoutingCase`, `LaunchCase`, `PerimeterCase`, `ReviewCase`, `CallCase`). Plus aucun module de test n'en importe un autre.
- Comparaison par nom de test avec le commit de M3 : 774 avant, 774 après, aucun disparu.
- `test_pipeline` n'attend rien : 14 de ses tests lancent 977 commandes, dont 937 fois Git, soit 32 s sur 39. C'est le vrai travail du moteur sur un vrai dépôt. Le réduire, c'est réduire les commandes du moteur : sujet de #24. La suite complète tourne déjà sur tous les cœurs, en trois minutes environ.

## M5 — Documentation

- [x] Réécrire `README.md` en français, 150 lignes au maximum : à quoi sert le projet, installation, première tâche, limites connues.
- [x] Quatre guides en français dans `docs/` : `windows.md` (installation), `usage.md`, `configuration.md`, `architecture.md`. Déplacer le contenu existant, sans le dupliquer.
- [x] Déplacer les cahiers #16 à #20 et #22 dans `docs/archive/roadmap/`, avec leurs liens.
- [x] `docs/README.md` : index court, roadmap à jour (#23 à #26), contenu de #21 préservé.
- [x] Remplacer par #24 les renvois à #23 pour le bénéfice des fiches (`docs/README.md`, cahier #22).
- [x] Mettre à jour `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md` et les README de `src/`, `scripts/` et `tests/`.

**Preuve** : un contrôle local ne trouve aucun lien interne cassé (55 fichiers, 107 liens et ancres).

**Décisions prises :**

- `configuration.md` passe de 498 lignes en anglais à 279 en français, avec un tableau de tous les champs de la politique. L'attente du quota y était décrite à deux endroits, elle ne l'est plus qu'à un.
- Le développement de ce dépôt (commandes, Graphify) est dans `CONTRIBUTING.md`, plus dans l'index.
- Les liens de l'archive vers les listes ECC retirées pointent vers le commit `b154fe1`, qui les contient encore.

## M6 — Version

- [x] Version 0.5.0, car le pont disparaît : `CHANGELOG.md` et `SECURITY.md` alignés, et numéro affiché par la commande.
- [x] Sous Windows, avec un dossier personnel temporaire : installation neuve, mise à jour depuis `main` d'avant #23, retour arrière. État et réglages conservés.
- [ ] Tag `v0.5.0` : après la fusion, avec l'accord du mainteneur.

**Preuves et décisions :**

- `--version` et `-Version` affichent `Orchestrator 0.5.0`. Un test vérifie que ce numéro est le dernier de `CHANGELOG.md` et celui de `SECURITY.md`.
- Essai du 31/12/2026, sous Windows avec PowerShell 5.1, dossier personnel jetable et IA simulées : installation neuve et tâche enregistrée ; retrait ; mise à jour depuis `b154fe1` (politique, réglages et état gardés, ancienne tâche lue et reprise sans appel, nouvelle tâche sans les deux anciennes variables) ; retour à `b154fe1` (les deux états lus, nouvelle tâche enregistrée). Tout passe.
- `test-launcher.ps1` : NOT_RUN sur cette machine, qui n'a pas PowerShell 7. Prouvé par la CI Windows.

**Second audit Codex ici**, sur M3 à M6 et la cohérence de l'ensemble.

**Résultat du second audit** (`d8e2d39`), chaque constat vérifié dans le code :

- Vrai, corrigé : un refus de paiement d'une ancienne version, redaté par une tentative suivante, laissait une trace qui retardait la relance d'une heure au plus. Test ajouté.
- Vrai, corrigé : le guide ne disait pas qu'un verdict JSON n'est lu qu'avec `"json": true`.
- Vrai, corrigé : l'exemple de contrôles répétait la commande du README, ce que le moteur refuse.
- Reclassé mineur : après une veille de l'ordinateur de plus d'une heure, un second essai peut partir avant que le premier renouvelle sa réservation. La conséquence est un appel d'essai en trop, sans perte de travail. Le renouvellement passe de dix minutes à une.
- Mineurs corrigés : l'exception de `parser` et celle des contrôles facultatifs dans les guides.
- Mineur noté : `--version` échoue tant que `config.json` contient une IA retirée. Le message nomme ce qu'il faut enlever.

**Contre-audit unique** (`d8cae86`) : les quatre corrections sont confirmées. Une remarque, classée majeure par Codex, est reclassée mineure et acceptée : la relance après un refus de paiement oublie aussi un refus de quota sans date plus ancien. La conséquence est un seul appel d'essai, après une relance faite par l'utilisateur. S'il est refusé, l'attente d'une heure reprend : ni boucle, ni travail perdu.

## Livraison

Un commit cohérent par sujet, dans l'ordre M0, MQ, puis M1 à M6. Tests ciblés pendant le travail. Suite complète, compilation, lanceur et `git diff --check` avant chaque audit et à la fin. Ne pas lancer la CI à chaque petit commit ; CI Windows verte sur le commit final.

La PR est prête quand toutes les preuves sont là ou marquées NOT_RUN avec la raison, et qu'aucun défaut majeur n'est ouvert. Finir par un résumé en français simple : ce qui a disparu, ce qui change pour l'utilisateur, ce qui n'a pas été vérifié. Le mainteneur fusionne.

## Prompts

**GPT, avant de proposer une étape ou une PR :**

> Lis `AGENTS.md`, le cahier actif et le code concerné avant d'écrire. N'invente aucun fait : cite le fichier, ou écris « à vérifier ». Reste dans le périmètre du cahier. Pour chaque lot, donne le but, les fichiers, les pièges, ce qui est interdit et la preuve attendue. Cherche ce qui peut être supprimé avant d'ajouter. Ne fixe aucune note et n'ajoute aucun audit. Termine par ce que tu n'as pas vérifié. Si le mainteneur doit trancher, pose une seule question, sans jargon, avec ta recommandation.

**Codex** : les deux demandes d'audit sont dans [docs/audit.md](../audit.md).

## Suivi

| Lot | État | Preuve ou décision |
|---|---|---|
| M0 — Audits | DONE | Aucun seuil dans `AGENTS.md` ni dans `docs/*.md`. Dix questions gardées sans score. Les deux demandes d'audit sont dans `docs/audit.md`, retirées d'ici pour n'exister qu'à un endroit |
| MQ — Quota sans validation humaine | DONE | `tests/test_quota_retry.py` (18 tests, sans IA). Décisions ci-dessous |
| M1 — Pont MCP | DONE | Recherche de preuve vide. 777 tests, contre 810 avant : 47 retirés ou remplacés, 14 nouveaux |
| M2 — Fiches communes | DONE | `tests/test_skills.py`, `tests/test_rules.py`. Mots de `light_audit` identiques. Aucune mention d'ECC dans `src/`, sauf le refus de l'option et la lecture des anciens reçus |
| M3 — Code | DONE | Pyright sur `src/` : 0 erreur, contre 48. Aucune attente de test modifiée |
| M4 — CI et tests | DONE | Ruff 0.17.8 et Pyright 1.1.414 dans la CI Windows, 0 erreur chacun. 774 tests, tous retrouvés |
| M5 — Documentation | DONE | README de 59 lignes, quatre guides en français, 0 lien cassé |
| M6 — Version | DONE | Numéro testé, essai d'installation, de mise à jour et de retour arrière réussi. Tag après la fusion, avec l'accord du mainteneur |
