# Revue des responsabilités avant remplacement de b214b66

| Fonction existante | Décision #12 | Justification |
|---|---|---|
| ecc_install.manage, archive, validate et étape CI de téléchargement | Supprimer | Le ZIP de 41 303 778 octets, la copie gérée et sa migration ne sont nécessaires à aucun contrôle. Livrer les seuls textes approuvés dans la copie source déjà utilisée par le relais. |
| capabilities._rank, _resources, _EXCERPTS, inventory(ecc:external) | Supprimer | Le sous-processus Node et 16 phrases ne prouvent aucune exécution. Aucun plugin installé, aucune synchronisation. Les permissions natives restent applicables. |
| controller.plan, implement_locked, review | Supprimer le transport de conseils entre étapes. Conserver un seul audit | La recherche locale, les règles exactes, la correction et les validations sont déjà couvertes. Seules les listes autonomes de risques apportent des vérifications spécifiques absentes des sept axes. |
| rules/common/code-review.md et agents/architect.md amont | Réutiliser les listes complètes Security, Performance des requêtes et Red Flags | Aucune instruction de délégation, aucun outil ou dépendance. Utiliser uniquement en revue sur un signal pertinent. Ne pas importer les autres sections imposant des seuils, des agents ou des conventions. |
| validation.context et selected | Étendre les règles approuvées par motifs de fichiers | Les chemins autorisés et les règles locales suffisent pour spécialiser recherche, architecture, développement et tests. Ne pas ajouter de détection par nom de dépôt, scan global ou commandes inférées. |
| Sessions, quotas, enveloppe Git, tests, Graphify, SQLite et CI | Conserver | Aucune parité prouvée côté ECC pour le verrou, les budgets, la preuve de l’arbre et la reprise. Graphify uniquement sur demande du profil. |
| Skills, scripts, commandes, plugins, hooks, MCP, orch-*, mémoire et apprentissage ECC | Exclure | Pas de bénéfice mesuré justifiant un second état, des modèles imposés, la lecture des transcriptions, des dépendances ou des appels autonomes. Aucun nouveau fournisseur. |

## Provenance et périmètre retenu

Source [affaan-m/ECC, révision 88e768f](https://github.com/affaan-m/ECC/tree/88e768f5966094ce7ee163d205ce61c0a566ae31), package 2.2.3. [Licence MIT et attribution](https://github.com/r9327/Orchestrator/blob/b154fe1/src/ecc/LICENSE). Sélection depuis la copie déjà vérifiée pour b214b66. Seules trois listes autonomes sont distribuées. La vérification SHA-256 dans [capabilities._CHECKS](../../src/capabilities.py) porte sur les octets transmis, avant décodage. Aucun import, script, lien à suivre, accès réseau ou dépendance transitive. Les listes sont des données de revue. Ni le rôle ni les pouvoirs d’un agent ECC ne sont importés.

| Ressource | Section intégrale | Déclencheur et preuve |
|---|---|---|
| [security.md](https://github.com/r9327/Orchestrator/blob/b154fe1/src/ecc/security.md) | rules/common/code-review.md, Common Issues to Catch, Security | Authentification et sécurité. Six contrôles transmis au seul auditeur dans test_selective_review_after_correction. |
| [queries.md](https://github.com/r9327/Orchestrator/blob/b154fe1/src/ecc/queries.md) | même document, Performance | SQL et pagination. Quatre risques de requêtes. test_exact_review_material_by_risk compare tout le texte. |
| [architecture.md](https://github.com/r9327/Orchestrator/blob/b154fe1/src/ecc/architecture.md) | agents/architect.md, Red Flags | Architecture ou refactorisation. Huit anti-modèles. Même test d’intégrité et de sélection. |

Ce sont des listes complètes extraites de sections autonomes, pas des skills complets ni des invocations natives. Les termes reconnus dans l’objectif et les chemins candidats sont explicites, sans reconnaissance sémantique. Les sept axes restent obligatoires même en l’absence de correspondance. Les mesures ne démontrent pas que les recommandations améliorent la qualité d’une réponse réelle.

## Comparaison structurelle

Lignes physiques / décisions AST Python. Même méthode que pour le candidat précédent, en comptant une fois chaque If, For, While, IfExp, ExceptHandler, BoolOp et compréhension. Le périmètre inclut désormais validation.py, modifié pour les règles par technologie. Les fichiers de tests, la CI, les scripts de mesure et les documents ne sont pas du code d’exécution.

| Fichier | daeda77 | b214b66 | Sélectif |
|---|---:|---:|---:|
| Orchestrator.ps1 | 49 / — | 81 / — | 73 / — |
| src/agent_orchestrator.py | 1744 / 561 | 1754 / 565 | 1752 / 564 |
| src/capabilities.py | 100 / 34 | 226 / 78 | 149 / 50 |
| src/cli.py | 116 / 39 | 125 / 42 | 125 / 42 |
| src/controller.py | 327 / 115 | 337 / 119 | 336 / 119 |
| src/ecc_install.py | 0 / 0 | 112 / 28 | 0 / 0 |
| src/validation.py | 147 / 64 | 147 / 64 | 155 / 71 |
| Total | 2483 / 813 | 2782 / 896 | 2590 / 846 |

Sur le périmètre précédent sans validation.py, les totaux sont de 2 336, 2 635 et 2 435 lignes. Sur le périmètre élargi, 192 lignes et 50 décisions retirées par rapport à b214b66. Le surcoût face à daeda77 reste de 107 lignes et 33 décisions, dont la liaison du profil, le contrôle d’intégrité des listes, leur sélection et les règles conditionnelles. Le texte ECC ajoute 25 lignes (904 octets), plus 21 lignes de licence. Aucun code amont exécutable. L’ancien manifeste de huit lignes et le catalogue externe ne sont plus requis.

Les trois versions gardent une seule base SQLite. Le reçu ecc_review fait partie de la preuve liée à l’arbre. Les anciennes preuves conservent leur format. Le profil de confiance et son empreinte restent dans le relais. Les listes suivent la version du code, sans cache ni synchronisation. Les données utilisateur, les sessions et les fichiers tiers ne sont pas désinstallés.

Les lectures Git de la branche, du commit et des changements sont réunies dans checkout_status avec porcelain v2. Les points de contrôle avant et après validation, revue et intégration subsistent. Le calcul de clé de réutilisation est évité après échec ou avec contrôles complémentaires, cas qui interdisent déjà sa réutilisation. La sélection des règles par motifs s’ajoute à la découverte des AGENTS.md sans détection de framework.

## Contrôle indépendant

La première revue a relevé un mauvais type de scoped_rules non intercepté, un blocage ECC obligatoire trop tardif et une dépendance aux fins de ligne de la machine dans le test Git. Corrections couvertes par test_bad_profile_blocked_before_worktree, test_required_checklist_blocks_before_work et test_unknown_stack. Les refus, altérations et absences sont testés sans lecture d’une liste non pertinente. La reprise, le verrou et l’interdiction d’intégrer un autre arbre restent couverts par la suite existante.
