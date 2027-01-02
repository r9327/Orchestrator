# Documentation d'Orchestrator

| Guide | Contenu |
|---|---|
| [Installation](windows.md) | Installer, mettre à jour, retirer, ajouter des outils facultatifs |
| [Usage](usage.md) | Lancer, suivre et reprendre une tâche, contrôles d'un projet, essai réel |
| [Configuration](configuration.md) | Politique, modèles, contrôles, quota, livraison, fiches |
| [Architecture](architecture.md) | Rôle de chaque module, limites |
| [Consignes d'audit](audit.md) | Pour l'auditeur seulement |

Les règles communes aux IA sont dans [AGENTS.md](../AGENTS.md). Pour travailler sur ce dépôt, lire [CONTRIBUTING](../CONTRIBUTING.md) et le seul cahier de la PR concernée.

## Chantier actif

[Cahier #24](roadmap/24-stabilization-performance.md) : stabilisation. Comprendre les gros coûts et les attentes, corriger ce qui est prouvé, puis vérifier le moteur sur quatre vraies tâches. Windows est l'unique plateforme de livraison et de certification.

## Roadmap des versions

| Version | Périmètre | État |
|---|---|---|
| V1 (#16, #17, #19) | Moteur Claude + Codex, qualité, fiabilité, validation, mesures, audit intégral | Fusionné |
| V1.1 (#18, #20) | ast-grep, Gitleaks et Context7 dans le moteur, statistiques, économie et autonomie | Fusionné. 9 % de tokens en moins mesurés avec de vraies IA, pour un objectif de 20 % |
| V1.2 (#22) | Fiches de conseils choisies localement. Dix à l'origine, sept depuis #24 | Fusionné, coupé par défaut. Bénéfice non démontré |
| V1.2.1 (#23) | Ménage : pont MCP, listes ECC, documentation, quota sans question. #27 : un test existant nommé peut changer | Fusionné |
| V1.2.2 (#24) | Stabilisation : causes des gros coûts, refus annoncés avant l'appel, tri des fiches, essai réel | Essai réel et audits faits. Attend la fusion par le mainteneur |
| V1.2.3 (#25) | Audit indépendant à l'aveugle | Préparé, attend #24 |
| V1.2.4 (#26) | Corrections de cet audit et certification du socle | Préparé, attend #25 |

### Versions suivantes

| Version | Périmètre | Condition de livraison |
|---|---|---|
| V1.3 — Projets externes | Audit ECC (Everything Claude Code) et autres projets (Doctor, TokenEconomizer, Aider, RTK, Testmon, ReviewBench, etc.) ; récupérer ce qui manque réellement. Évaluer Mindcorpus pour la mémoire intersession et Obsidian comme consultation facultative du Markdown existant ; aucune seconde source de vérité ni collecte généralisée. | Tester et comparer les briques utiles, remplacer les mécanismes moins efficaces, supprimer les doublons, vérifier licences et provenance. |
| V1.4 — Multi-IA | Étendre les fournisseurs natifs au-delà de Claude/Codex : évaluer Gemini, Qwen et autres ; premier adaptateur de modèles locaux (Ollama ou équivalent), choix manuel ou automatique selon tâche, qualité, disponibilité et budget. Réutiliser les interfaces existantes ; ne pas créer un second moteur. | Prouver l'interchangeabilité et les capacités réelles des fournisseurs ; rôles, reprise, quotas et revue indépendante restent cohérents. Mode de base intact ; aucune API payante activée par défaut. |
| V1.5 — IA locales personnalisables | Évaluer les modèles à poids ouverts moins restrictifs et utilisables hors ligne, lorsque leurs licences le permettent ; configuration des modèles, confidentialité et liberté de choix du fournisseur. Réutiliser le backend local de V1.4. | Mesurer qualité du code, fiabilité, temps, RAM/VRAM, autonomie hors ligne et équilibre avec Claude/Codex. Les droits système, limites de ressources et contrôles d'intégrité restent indépendants du modèle. |
| V1.6 — Automatisation GitHub | Développer depuis une PR et son cahier, sans prompt manuel quand les critères sont suffisants ; préserver les instructions et les autorisations du dépôt. | Reprise et livraison sur la PR exacte sans relance de routine ; clarification uniquement pour blocage réel. |
| V1.7 — Gestion multiprojets | Organiser les PR et projets par priorités et dépendances, réutiliser les worktrees et contrôles existants. | Aucun conflit d'écriture ni mélange de contexte ; budget partagé et progression vérifiables. |
| V1.8 — Supervision autonome | Exploiter les statistiques, diagnostiquer les échecs et relances stériles, surveiller la progression et reprendre le travail selon les limites et autorisations. | Reprises utiles prouvées, pas de boucle ni de polling IA inutile ; recommandations factuelles. |
| V1.9 — Maintenance et veille | Surveiller la santé des projets, les nouveaux outils GitHub, modèles et fonctionnalités ; proposer des corrections et des PR testées, y compris pour Orchestrator. | Prioriser les problèmes réels, comparer avant intégration ; pas de modification automatique de la version stable ni d'installation non autorisée. |
| V2.0 — Assistant technique | Interface de pilotage unifiée et interaction naturelle (voix facultative) avec les mécanismes déjà prouvés. | Un seul moteur, état et contrôles partagés ; interface utile, pas de couche redondante. |

V1.3 à V2.0 sont planifiées, non implémentées, et attendent #26. Elles arrivent l'une après l'autre, chacune sur la précédente stabilisée. Leurs lots et critères se précisent au moment de les préparer.

Principes communs aux extensions : moteur de base utilisable sans elles, disponibilité permanente après configuration, exécution adaptée au workflow et désactivable, intégrations natives/locales quand adaptées, interfaces simples et partagées, pas de double chargement dans Claude et Codex. Graphify reste code-only local ; Unlazy : tester les validations et la décomposition sans imposer de récursion systématique ; Context7 : documentation de bibliothèques selon le besoin, distinguer son accès réseau et vérifier les limites gratuites avant activation. Aucune dépense hors abonnement ni transfert de code privé non autorisé. Mesurer temps mural, CPU/RAM, appels, tokens d'entrée/cache/sortie, qualité réelle, régressions et reprises sur les mêmes scénarios ; conserver une extension seulement si sa valeur justifie son coût et sa maintenance.

Pour la mémoire intersession, Git et le stockage existant restent maîtres des exigences, décisions, preuves et état. Étudier l'accès local minimal et borné aux seules données du projet autorisé, avec provenance, horodatage, fraîcheur et séparation stricte entre projets et rôles (en particulier audit Goldfish), exclusion de secrets, suppression/révocation et absence de sync/cloud ou d'API payante. Prouver la réduction des relectures/tokens à qualité égale avant toute adoption ; ne pas conserver les conversations complètes dans le stockage d'Orchestrator par défaut. Obsidian doit pouvoir rester une interface facultative sans duplication ; Mindcorpus ne peut bloquer #18 ni devenir obligatoire. Les autres projets déjà inscrits en V1.3 (dont ECC) gardent leur calendrier.

## Maîtrise de la complexité

Dix questions à se poser avant d'ajouter ou de garder un élément. Elles servent à simplifier : elles ne donnent ni score, ni verdict. Le catalogue d'outils est un inventaire, pas une liste d'installations obligatoires.

| Question | Réponse attendue |
|---|---|
| 1. Moteur unique | Un seul chemin d'orchestration, sans seconde boucle de planification, de revue ou de validation ? |
| 2. Interfaces existantes | Un outil lançable par un contrôle approuvé passe-t-il par là, sans adaptateur nouveau ? |
| 3. Responsabilités uniques | Une seule source de vérité pour la configuration, l'état, les preuves et les mesures ? |
| 4. Dépendances minimales | Le mode de base marche-t-il sans extension ni paquet ajouté ? |
| 5. Code minimal et lisible | Code mort, doublons et options inutiles retirés ? |
| 6. Exécution ciblée | Choix local et déterministe, sans appel IA pour choisir, sans exécution répétée ? |
| 7. Configuration simple | Une commande après la configuration, sans choix quotidien ? |
| 8. Échec et reprise | Résultat explicite, délai borné, reprise testée, contrôle obligatoire jamais contourné ? |
| 9. Coût justifié | Bénéfice comparé à qualité égale, ou inconnue écrite comme telle ? |
| 10. Vérification indépendante | Tests positifs et négatifs, et audit en lecture seule du candidat final ? |

Les nombres de fichiers, de lignes et de dépendances aident à repérer ce qui est évitable. Ils n'imposent aucune réduction au détriment de la qualité. Les consignes de l'auditeur sont dans [audit.md](audit.md).

## Décisions en vigueur

- Un développeur, puis une relecture obligatoire par l'autre IA, sans option pour l'enlever. Les étapes se suivent par défaut : `pipeline` reste coupé tant qu'un bénéfice réel n'est pas prouvé.
- Effort moyen par défaut. Un effort haut seulement avec `efforts` dans la politique.
- Aucun appel réel de campagne sans accord explicite, aucune dépense hors abonnement, aucune fusion automatique.
- Livraison d'une PR : aucun défaut majeur ouvert, chaque défaut prouvé, contrôles verts. Une dégradation confirmée de la qualité, de la durée ou des tokens se corrige avant la fusion. Une seule CI Windows finale, sur le candidat exact.
- Audit : un par lot cohérent si le risque le justifie, puis un audit transversal du candidat final. Codex le fait sans passer par Orchestrator et sans extension. Les défauts mineurs sont regroupés, sans nouvelle relecture. Si deux contre-audits de suite trouvent des défauts dans le même mécanisme, le simplifier ou le retirer.
- `AGENTS.md` est le seul texte chargé d'office : il reste court, et un contrôle automatique remplace une règle dès que c'est possible. Essais des 01 et 02/01/2027, ancien texte contre texte court, 8 paires sur 3 tâches : 22 % de tokens, 17 % de temps et 15 % de coût au prix catalogue en moins. Le coût baisse dans 6 paires sur 8 seulement : l'économie est probable, pas confirmée (p = 0,145). Qualité équivalente : 19,25 contre 19,125 sur 20.
- Les documents restent à un lien de `AGENTS.md`. Essai du 01/01/2027, une session par cas : quand un audit propose de rendre la relecture facultative, les IA qui ont ce document refusent (2 sur 2), celles qui ne l'ont pas ajoutent l'option (2 sur 2).
- Les sept fiches restent, coupées par défaut. `diagnosis` et `security` ont donné des résultats encourageants ; l'utilité des cinq autres reste à démontrer. Résultats et cas d'usage : [configuration](configuration.md#quand-les-activer).

## Défauts connus, non corrigés

Reproduits sans IA le 01/01/2027. Aucun ne laisse passer un fichier protégé ni une politique invalide. À traiter dans la V1.2.4 (#26), après les défauts majeurs de l'audit #25.

| Défaut | Reproduction | Conséquence | Correction attendue |
|---|---|---|---|
| `validation.locked_paths` ne liste pas un fichier protégé situé sous un dossier approuvé. Vu et laissé comme mineur dans #24 | `paths: ["src/"]` avec `src/conftest.py` : liste vide. Avec `src/conftest.py` nommé dans `paths` : il est listé | Ni la simulation ni la consigne du développeur ne nomment ce fichier. S'il le modifie, le travail est refusé après un appel payé | Lister les fichiers suivis par Git sous ces dossiers, avec `workspace.protected_paths`, sans recopier la règle |
| `--dry-run` accepte des politiques que le lancement refuse | `quota_wait_seconds: -1`, `ci_wait_seconds: 99999`, `batches: []`, ou deux étapes sans `commit` : code 0 en simulation, code 3 au lancement | Une simulation réussie ne garantit pas le départ. Aucun appel n'est payé | Sortir ces vérifications de `controller.run_task` dans une seule fonction, appelée aussi par la simulation |
| Les mots déclencheurs de la fiche `security` manquent des demandes exposées au web | « Appelée par le site web avec le `document_id` reçu du navigateur » : aucune fiche. À l'inverse, « lentes » et « lève » envoient `diagnosis` et `limits` sans besoin | Un conseil utile n'est pas envoyé, ou un conseil inutile l'est. Aucune protection n'en dépend | Revoir les mots de `CARDS`, avec ces demandes dans `tests/skill_cases.json` |

## Validation en usage réel

L'allègement des documents vaut 8,5 sur 10, pour un objectif de 9,5. Plus d'essai artificiel : la suite se mesure sur les prochaines missions utiles de ce dépôt, sans nouvel outil ni appel ajouté pour la mesure.

| À suivre | Où le lire |
|---|---|
| Tokens, temps, appels, corrections, relectures, quota du compte | `python -B scripts/native_evidence.py ID --bilan` |
| Deux missions de même nature | `python -B scripts/native_evidence.py ID --avec AUTRE_ID` |
| Lots acceptés, et acceptés sans correction | `python -B scripts/native_evidence.py --toutes` |
| Fiches envoyées | `-Status ID`, champs `skills` et `review_skills` |
| Utilité d'une fiche, règles respectées, défaut vu après livraison | Relecture humaine de la PR : aucun compteur ne le donne |

- Comparer des missions de même nature, avec les mêmes modèles et efforts, avant et après la fusion. Au moins dix lots acceptés de chaque côté. Garder aussi les échecs.
- Un écart peut venir du modèle, du moteur, de la tâche ou du cache. Ne pas l'attribuer à la documentation si l'un d'eux a changé, et ne pas comparer avant et après #26 : son moteur change aussi.
- Les bilans comptent en trop les tokens de Codex après une reprise de session (M5 du rapport #25). Jusqu'à sa correction, ne pas s'en servir pour les missions corrigées par Codex.
- Une mission faite directement dans Claude ou Codex, sans Orchestrator, n'est pas dans ces bilans.

Pour atteindre 9,5 : une économie confirmée sans perte de qualité, une décision prouvée pour chaque fiche activée, aucune règle du propriétaire enfreinte, et la compatibilité vérifiée avec le code réel de #26.

Si un essai comparatif redevient nécessaire, corriger d'abord le banc, gardé hors du dépôt :

- fournir une signature Git qui marche, ou la couper : une session qui a refusé de la contourner a perdu 7 points ;
- partir de versions dont tous les contrôles passent : un lien déjà cassé a coûté 3 points à deux sessions ;
- additionner tous les résultats d'une session reprise : ne lire que le dernier oublie des tokens ;
- juger l'effet et non le journal : une erreur bien traitée puis notée dans le journal a été comptée comme un échec ;
- vérifier sans IA que la tâche choisie déclenche la fiche, et qu'elle n'est pas réussie d'avance sans elle.

## Archives

- Cahiers terminés : [PR 3 à 22](archive/roadmap/). Les 48 outils étudiés sont dans [le cahier #18](archive/roadmap/18-local-tools-context.md#décision-par-outil).
- Preuves réelles de la PR #15, sur de petits lots : [rapport](archive/audit-reprise-pr15.md#9-lots-s0-à-s3--résultats) et [comparatif](archive/audit-reprise-pr15.md#10-métrologie-et-comparatif). Orchestrator y a pris 2,5 fois plus de temps que Claude seul au lot 3, avec une relecture en plus. Aucune économie démontrée.
- Anciens audits : [structurel](archive/audit-structurel-v1.md), [certification](archive/certification-v1.md), [#14](archive/core14-audit.md), [V1](archive/audit-v1.md), [corrections](archive/audit-corrections.md), [ECC](archive/ecc-audit.md), [remplacement d'ECC](archive/selective-audit.md).
