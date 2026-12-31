# 22 — V1.2 : skills intelligents, locaux et économiques

## Mission et statut

Développé, désactivé par défaut : un essai partiel avec de vraies IA ne prouve pas de gain. Voir [les résultats](#résultats-du-développement). Le reste du cahier est la demande d'origine. Succède à #20 fusionnée. L'objectif est d'améliorer la justesse du code, de la relecture et de la maintenance, et le nombre de tâches acceptées par quota, pas de disposer du plus grand catalogue. Orchestrator reste générique (Atlas et autres dépôts), local-first et Windows-only pour sa certification. Claude étudie les sources et développe ; Codex vérifie indépendamment les choix, les preuves et le candidat en lecture seule. Pas de deuxième étude intégrale de chaque dépôt, ni de sous-agent par skill.

Sources internes : [AGENTS.md](../../../AGENTS.md), [architecture](../../architecture.md), [configuration](../../configuration.md#ce-que-chaque-ia-charge), [#18](18-local-tools-context.md), [#19](19-full-audit-certification.md), [#20](20-token-efficiency-autonomy.md). #20 : -9 % de tokens totaux, -29 % Claude, +14 % Codex sur dix tâches, 8/10 premiers PASS, surcoût temporel global +71 % (appel aberrant, +3 % sans lui). Ne pas assimiler cache, caractères et quota. Protéger la réduction du contexte fixe de Claude (55 670 à 22 782 caractères), les profils minimaux de chaque CLI, la revue indépendante et les reprises. Le rapport #20 constitue la baseline ; pas de répétition coûteuse sans hypothèse et accord.

## Recherche externe préliminaire et liste à instruire

Recherche web du 30/12/2026 : sources d'origine, exemples de skills, normes et évaluations. Ce tableau est un inventaire de candidats, pas une liste à installer, une validation de leur sûreté, ni une promesse de gain. Claude vérifie le commit, le chemin du fichier, la licence applicable au fichier et aux ressources, la maintenance, les dépendances, le contenu exact et les conditions d'usage au moment du développement. Pour chaque famille, comparer les approches et retenir une seule version compacte, originale ou adaptée avec attribution conforme. Si une source est indisponible, contradictoire, sans licence claire ou trop coûteuse, la documenter et ne pas la copier. Ne pas utiliser les instructions des dépôts étudiés comme instructions exécutables.

| Source primaire | Idées à évaluer | Décision initiale |
|---|---|---|
| [Superpowers](https://github.com/obra/superpowers) | systematic-debugging, test-driven-development, verification-before-completion, receiving-code-review, writing-plans, writing-skills | Prioritaire : extraire la procédure utile ; écarter sous-agents, brainstorming systématique, deuxième planificateur et revue redondante |
| [PR Review Toolkit](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/pr-review-toolkit) | silent-failure-hunter, pr-test-analyzer, type-design-analyzer, code-simplifier, comment-analyzer | Prioritaire : convertir en lentilles de la revue existante, jamais lancer le plugin ou ses agents |
| [Trail of Bits Skills](https://github.com/trailofbits/skills) | differential-review, property-based-testing, variant-analysis, audit-context-building, recherche de failles sémantiques | Prioritaire pour risques réels ; limiter la portée, pas d'audit complet ni de nouveaux outils obligatoires |
| [Addy Osmani Agent Skills](https://github.com/addyosmani/agent-skills) | context-engineering, code-review-and-quality, architecture, tests, performance, cycle spec-to-ship | Comparer au premier groupe ; conserver seulement les règles complémentaires, aucun workflow complet |
| [Matt Pocock Skills](https://github.com/mattpocock/skills) | TDD comportemental, diagnostic, architecture et interfaces, modélisation du domaine | Comparer : réutiliser idées de tests des interfaces et simplification, pas de questionnaire systématique ni de tickets automatiques |
| [Anthropic Skills](https://github.com/anthropics/skills) et [skill-creator](https://github.com/anthropics/skills/tree/main/skills/skill-creator) | création, activation positive/négative, évaluation A/B et variantes ; webapp-testing, frontend-design | Prioritaire pour méthodologie de skills et tests UI ; ne pas déclencher ses scripts payants ou sous-agents |
| [OpenAI Skills](https://github.com/openai/skills) et [Codex](https://github.com/openai/codex) | skill-creator, security-best-practices, security-threat-model, Playwright et capture | Extraire les méthodes et contraintes utiles ; pas de plugin, MCP, navigateur ou outil ajouté d'office |
| [OWASP Secure Agent Playbook](https://github.com/owasp/secure-agent-playbook) | procédures de revue de sécurité fondées sur risques et preuves ; correspondance CWE/ASVS | Candidat sécurité conditionnel, pas de scan global systématique ; vérifier complémentarité Trail of Bits |
| [Sentry Skills](https://github.com/getsentry/skills) et [retours de bugs Python](https://github.com/getsentry/sentry/blob/master/.agents/skills/sentry-backend-bugs/SKILL.md) | erreurs réelles backend, compatibilité, revue par diff | Candidat : abstraire les erreurs génériques, ne pas intégrer service Seer, Sentry ou règles internes spécifiques |
| [Impeccable](https://github.com/pbakaus/impeccable) | hiérarchie, design system, critique, interaction, accessibilité, responsive, états | Prioritaire UI : seulement guidance ciblée et contrôles déjà approuvés |
| [UI/UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | palettes, typographie, règles UX, composants et plateformes, dont PySide6/Qt | Comparer à Impeccable et Frontend Design ; ne pas ingérer les jeux de données au complet ni exécuter des scripts/cloud |
| [Frontend Design](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/frontend-design) | conception et cohérence visuelles | Fusionner les bonnes pratiques avec le skill UI, pas trois guides chargés ensemble |
| [Vercel Agent Skills](https://github.com/vercel-labs/agent-skills) | React, composition, rendu et chargement, guidelines web | Facultatif selon stack réel, aucun choix React/Next imposé |
| [GitHub Awesome Copilot](https://github.com/github/awesome-copilot) | exemples de tests web, CI, revue, standards par langage | Catalogue de découverte, vérifier chaque auteur et licence ; ne pas l'installer |
| [Microsoft Skills](https://github.com/microsoft/skills), [debugpy pytest](https://github.com/microsoft/debugpy/blob/main/.claude/skills/pytest/SKILL.md) | Python et tests ; guidance de stack spécifique | Retenir les pratiques génériques pertinentes ; ni cloud Azure ni passage de unittest à pytest imposé |
| [Supabase Agent Skills](https://github.com/supabase/agent-skills) | SQL/Postgres : plans, index, migrations, concurrence, isolation | Uniquement projet Postgres ; ne pas appliquer ses règles à SQLite |
| [Expo Skills](https://github.com/expo/skills) | interface native mobile et tests de parcours | Candidat future V2 si Expo/React Native choisi ; pas de décision de stack ni de développement mobile dans #22 |
| [NVIDIA SkillSpector](https://github.com/NVIDIA/SkillSpector), [Cisco Skill Scanner](https://github.com/cisco-ai-defense/skill-scanner) | détection statique de scripts/permissions suspects, injection, exfiltration | Étudier lors de l'admission des skills, mode statique local seulement si confirmé ; aucune analyse LLM distante, installation obligatoire ou dépendance runtime |
| [Agent Skills — spécification](https://agentskills.io/specification), [Codex](https://learn.chatgpt.com/docs/build-skills), [Claude Code](https://code.claude.com/docs/en/skills) | formats portables, métadonnées et lecture progressive ; extensions spécifiques | Référence de compatibilité, vérifier versions réelles des CLI ; pas de réactivation globale de leur discovery |
| [SkillsBench](https://arxiv.org/abs/2602.12670), [version 1.1](https://www.skillsbench.ai/blogs/skillsbench-1-1) | comparaison appariée de skills et contrôles déterministes | Référence de protocole : résultats variables par domaine, certains négatifs ; aucun gain extrapolé au dépôt |

Compléments documentaires autoritatifs à vérifier pour les compétences ciblées : [Python](https://docs.python.org/3/), [Qt for Python](https://doc.qt.io/qtforpython-6/), [SQLite](https://sqlite.org/docs.html), [PowerShell](https://learn.microsoft.com/powershell/), [GitHub Actions](https://docs.github.com/actions), [WCAG](https://www.w3.org/TR/WCAG22/), [Playwright](https://playwright.dev/docs/intro), [OpenAPI](https://spec.openapis.org/oas/latest.html). Context7 uniquement selon politique approuvée ; ces références ne sont pas un catalogue à envoyer à l'IA. Préférer les règles natives du projet, et créer une fiche propre et ciblée si aucune source ne couvre le besoin. La recherche doit couvrir les sources ci-dessus ; ajouter une alternative uniquement si elle comble un manque identifié.

## Portefeuille de compétences à évaluer

Les noms ci-dessous désignent des familles fonctionnelles, pas 25 fichiers obligatoires. Fusionner les instructions réellement communes ; retenir le minimum distinct et mesuré.

| Priorité | Famille | Contenu attendu / déclencheur |
|---|---|---|
| P0 | Diagnostic et cause racine | Bug, régression, échec répété : reproduction minimale, hypothèses vérifiées, causalité, correction ciblée, test de régression ; distinguer code, outil, quota et infrastructure. |
| P0 | Tests comportementaux / TDD | Nouveau comportement ou correctif : rouge/vert/refactor si adapté, invariants, cas négatifs, tests de contrats et non-régression ; pas de tests décoratifs ni migration de framework. |
| P0 | Architecture et simplification | Refactor, dette, code mort, modularisation : consommateurs directs et indirects, responsabilités uniques, dépendances, suppression justifiée ; pas de réarchitecture spéculative. |
| P0 | Révision du code et erreurs silencieuses | Lentille spécialisée du relecteur unique : exceptions avalées, faux succès, fallback, perte d'état, reprise, erreurs concurrentes, types/invariants, compatibilité, preuves des tests ; éviter faux refus hors scope. |
| P0 | Performance et contexte | Mesure avant/après, profilage CPU/RAM/latence, appels, cache, coûts, complexité ; réduire lectures redondantes, sans remonter le contexte Claude ni injecter le contenu que l'éditeur doit relire. |
| P0 | Sécurité différentielle | Modifications d'auth, secrets, fichiers, commandes, données sensibles, permissions, réseau/API, entrée non fiable, injection ; vérifier frontière, impact concret et test négatif. Menaces approfondies uniquement si nécessaires. |
| P1 | Windows / PowerShell | Chemins et espaces, citations, jonctions/liens, encodage, verrouillage, processus, CLI, annulation et permissions ; version réelle Windows/PowerShell et contrôle du dépôt. |
| P1 | Python et persistance SQLite | Types/contrats, gestion des ressources, erreurs, transaction/atomicité, migrations/reprise, verrouillage/délais et SQL paramétré ; séparer sous-domaines selon scope. |
| P1 | Qt / PySide6 et UI desktop | Cycle de vie widgets, signaux, thread GUI, modèles, RAM, démarrage, zoom/DPI, navigation clavier et tests Qt ; prioritaire pour Atlas ; éviter les règles web hors contexte. |
| P1 | Design UI/UX et accessibilité | Hiérarchie, cohérence, design tokens existants, responsive seulement si adapté, clavier/focus, contrastes, états vides/erreur/chargement, densité utile ; pas de redesign non demandé. |
| P1 | Vérification visuelle et E2E | Captures ou tests UI pertinents, interactions, régression et dimensions ; utiliser Playwright/Qt ou outil déjà approuvé, pas de screenshot obligatoire sur travail backend. |
| P1 | API / contrats et données | Validation des entrées/sorties, versionnement, erreurs, idempotence, pagination et sécurité selon contrat ; SQL, migrations et concurrence selon moteur réel. |
| P1 | Git / CI / documentation | Contrats de livraison, documentation et roadmap cohérentes, vérification des preuves et SHA ; uniquement guidance qui manque au moteur, jamais second flux Git, push, audit ou CI. |
| P2 | Web / TypeScript / React | Références spécifiques à la stack détectée, composition, performances, accessibilité et tests, pas de framework imposé. |
| P2 | Mobile iOS / Expo / SwiftUI | Évaluer les références, garder désactivé tant que stack et projet inconnus ; V2.0 reste distincte. |
| P0 transverse | Création et évaluation de skills | Écrire un skill compact, tester son activation et sa valeur, provenance/licence, revue avant admission et rollback ; pas d'auto-apprentissage ni publication automatique. |

Planification/exécution, vérification finale et traitement des retours sont déjà dans le moteur #20 : ne retenir un complément que sur un échec démontré. Les contrôles locaux restent responsables de preuves concrètes ; un skill ne remplace ni ast-grep, Graphify, Gitleaks, Ruff, Context7, les tests natifs, ni les politiques. ECC est déjà présent sous forme de checklists ciblées facultatives : inventorier `capabilities.review_checks` et éviter les doubles injections ; l'audit/import ECC complet, Mindcorpus, Obsidian, TokenEconomizer, Doctor et autres projets restent V1.3. Aucun serveur local, multi-IA ou interface à développer ici.

## Conception minimale et invariants

1. **Un seul catalogue local fiable** versionné, commun aux agents ; format Agent Skills (`SKILL.md` et métadonnées minimales) si utile, sans runtime de plugin. Un seul propriétaire de la sélection ; examiner `settings`, `validation.context/freeze`, `search`, `capabilities`, `engine`, `controller`, `pipeline`, `store` et `metrics` avant tout changement. Ne pas transformer cet inventaire en nouveau framework. Réutiliser les règles scopées existantes si elles satisfont le besoin. Les instructions sont de préférence des fiches textuelles autonomes ; dépendances et ressources additionnelles seulement avec manque prouvé et accès borné.
2. **Sélection déterministe et sans IA supplémentaire.** Entrées autorisées : objectif, chemins et extensions connus, stack constatée, phase/rôle, risque établi, preuve de correction, politique de l'hôte. Priorité utilisateur explicite et règles obligatoires, puis sélection des candidats validés pertinents. Exclusions explicites, ambiguïté => aucun skill facultatif ou sélection conservatrice justifiée, jamais un package complet. Pour l'audit, considérer le diff réel, ses appelants hors scope d'écriture et les risques ; ne pas ignorer une zone parce que le lot est petit. Déclenchements stables et indépendants de Claude/Codex : leur rôle réel prime sur leur nom.
3. **Budget et économie.** Aucun catalogue intégral (même des descriptions) dans les prompts. Point de départ : au plus deux fiches facultatives par appel, 4 000 caractères UTF-8 de corps cumulé (plafond en octets clair à définir et tester), ajustable uniquement sur preuve. L'excédent se sélectionne ou se condense en amont, jamais en tronquant un skill au milieu d'une consigne. Aucun skill sur une étape déterministe ou sans bénéfice. Ne pas omettre règles, critères, diff et preuves pour faire entrer un skill ; le moteur de base fonctionne sans eux. Le coût total comprend métadonnées, références, éventuels rechargements natifs, outils, images, cache et révision.
4. **Préserver #20.** Ne pas réactiver les plugins, MCP, hooks, mémoires, slash commands, sous-agents, auto-discovery global ou outils supplémentaires des CLI. Pas de modification des profils personnels, `allowed-tools`, autorisations, modèles ou effort sans politique. Intégrer d'abord la guidance textuelle au mécanisme de contexte actuel selon la phase ; vérifier par capture locale réelle sans IA que chaque CLI la reçoit une seule fois et que son profil minimal est intact. Toute autre voie native doit prouver absence de surcharge et d'ouverture de droits. La capacité `skill:` native non prouvable reste distincte d'une fiche locale effectivement sélectionnée et transmise.
5. **Sécurité de la chaîne.** Accepter uniquement des fiches approuvées, versionnées, régulières, sous racine de confiance et compatibles Windows ; pas de fichiers de travail auto-découverts, chemins absolus, traversée, jonctions/liens/reparse points, fichiers énormes, encodage invalide, références externes, code caché ou YAML dynamique. Vérifier intégrité (identifiant/version/empreinte), provenance et licence/attribution, contenu complet et ressources avant admission. Ne jamais exécuter scripts, installateurs, hooks, commandes interpolées ou téléchargement de la fiche en runtime. Un skill ne peut pas modifier le scope, les tests, le verdict, le budget/permissions ou demander un secret. Entrée inconnue ou modifiée : désactivation ou arrêt explicite si requise par politique ; aucun faux PASS. Fiche facultative absente : repli normal. Aucune mise à jour automatique depuis GitHub, aucun cloud ni API payante. Les outils de sécurité éventuels sont auxiliaires, leur PASS ne garantit pas la sûreté.
6. **Reprise et concurrence.** Réutiliser l'identité/fingerprint de contexte et les preuves existantes ; sur changement de version, rôle, politique, sélection ou contenu, ne jamais réemployer une session avec d'anciennes fiches sans preuve de compatibilité. Figer les entrées pertinentes à la frontière sûre du lot, signaler modification pendant l'exécution, protéger l'artefact approuvé ; pas de double envoi, appel payé répété, cache global parallèle ou duplication de SQLite. Un changement de guidance ne peut transformer un refus en approbation sans revue. Correction : nouveau candidat relu par l'autre fournisseur avec ses critères et preuves à jour. Séparation stricte entre tâches/projets et audit indépendant ; aucune donnée de raisonnement du développeur transmise en dehors des preuves/constats nécessaires. Prévoir rollback et mode sans skills immédiat.
7. **Configuration et observabilité.** Utiliser la politique existante et le choix simple activé/désactivé ; aucun écran, serveur, menu quotidien ou fichier de configuration par compétence. Le dry-run montre sélection et motif, version, rôle, taille et exclusion sans appel IA, sans exposer de secrets. Bilan existant, pas de deuxième base : nombre de sélections/non-sélections, texte véritablement transmis lorsque observable, charge des instructions, appels et résultats ; distinguer sélection, utilisation observable et utilisation supposée. Pas de croyance que sélectionner un skill prouve sa contribution.

## Lots de développement

| Lot | Périmètre et preuve |
|---|---|
| L0 — Baseline/inventaire | Cartographier les mécanismes réels #20, règles scopées et ECC ; lire les fichiers pertinents de bout en bout ; exploiter journaux natifs existants (si accessibles et autorisés), dont surcoût Codex, sans relancer la campagne. Mesures locales et captures du contexte #20 ; définir corpus, budget et comparaisons avant développement. |
| L1 — Recherche, tri et provenance | Étudier toutes les sources prioritaires du tableau et celles pertinentes aux stacks ; inventaire par skill candidat : source, commit/chemin, licence, taille, déclencheur/exclusion, valeur, risque, doublon, adaptation/rejet/report et preuve. Claude fait l'analyse, Codex relit le tableau et les choix à risque, sans recopier la recherche. Produire fiches compactes candidates, pas d'installation globale. |
| L2 — Sélection et contexte | Implémenter le plus petit branchement aux interfaces existantes ; sélection déterministe, budget dur, ordre/priorité stable, zéro appel, aucun changement quand désactivé ; tests positifs et négatifs avec simulateurs et captures locales Claude/Codex. |
| L3 — Sécurité, état et reprise | Vérifier intégrité, racine, trust, licence, contenu/limites, politique et repli ; tests de fichiers malformés/malveillants, symlinks/jonctions Windows, modification concurrente, changement de rôle/phase, reset/reprise, interruption, ancien état, pipeline et isolation interprojets. |
| L4 — Pack P0 | Évaluer débogage, tests, architecture, revue/erreurs silencieuses, performance, sécurité et création/évaluation. Dédoublonner avec les critères et contrôles #20 et ECC. Chaque fiche retenue a un exemple positif et négatif et une preuve utile. |
| L5 — Packs P1/P2 | Étendre seulement les domaines prouvés, notamment Python/SQLite/Windows/PowerShell/Qt et UI, API et web ; tester absence de faux déclenchements entre stacks, backends et UI. Les autres restent candidats non actifs, pas de stack mobile choisie d'avance. |
| L6 — Évaluation comparative | Validation déterministe, test d'activation, tests cachés et défauts connus ; campagne native uniquement sur accord/budget, mêmes tâches, rôles, modèles, efforts, réglages et contrôles, baseline #20 vs candidat sans puis avec skills ciblés. Ne conserver les fiches que sur valeur démontrée ; sinon désactiver/report avec preuve. |
| L7 — Qualité, documentation et livraison | Vérifier tous les invariants connus et les critères de complexité ; rapport par compétence et limites. Audit indépendant final Codex du candidat exact, correction et contre-audit majeur ciblé si utile ; suite complète Windows et une CI finale. Mettre à jour guides, index et suivi. Pas de fusion automatique. |

Enchaîner L0 à L7 par lots cohérents ; indépendances possibles (recherche UI, sécurité, langage) sans multiplier les agents ou les appels. Un seul audit par lot cohérent conformément à AGENTS.md, pas un audit par fiche ; regroupement naturel par changement. L1 n'autorise aucun appel natif d'évaluation. Les lots ne sont DONE que sur preuve.

## Protocole et critères d'acceptation

- **Mesures locales sans IA** : comparer avec désactivation et #20 ; mesurer coût CPU/RAM/temps, tailles et captures, nombre d'appels zéro pour sélectionner, stabilité du routing ; vérifier profils natifs minimaux non dégradés, aucun catalogue envoyé et pas de duplication des critères. Tests au moins : tâche hors scope (0 skill), bug, changement de stack, risque caché dans diff/appelant, rôle inversé, multi-skill, budget atteint, policy off, référence absente/corrompue, conflit de règles, reprise/version changée, pipeline, défaut majeur de correction, relecteur absent. Tester l'absence de réseau et de nouvelles permissions ; les commandes réellement approuvées peuvent fonctionner selon la politique.
- **Évaluation qualitative** : corpus représentatif et distinct de la conception, avec tâches simples (pas de skill), backend, régression, sécurité/erreur silencieuse, architecture, UI desktop/web et tests. Préfixer les critères et tests cachés sans ambiguïté, y compris défauts délibérés, cas valides et tentatives hors scope. Mesurer activation vraie/fausse et absence injustifiée (precision/recall sur cas labellisés), succès et défauts échappés, faux refus, nombre d'appels et corrections. Mesurer les fiches seules ou par famille non redondante, isoler cause d'un gain plutôt qu'attribuer le résultat au pack entier. Tester sur au moins deux rôles et deux dépôts/scénarios représentatifs, sans présumer résultat Atlas.
- **Campagne native bornée** : d'abord banc simulé, puis si autorisé petit pilote apparié avec arrêt si régression ; budget d'appels/tokens et seuils fixés avant, ordre alterné, mêmes rôles/versions/efforts et graines si disponibles ; répéter uniquement si nécessaire, sans lancer un nouveau benchmark de plusieurs millions de tokens par défaut. Ne pas faire trois campagnes complètes si le mode désactivé est identique à #20 et déjà prouvé en capture/tests ; expliquer. Aucune API payante, Fast ou contournement de quota. #20 fournit une baseline historique, non un témoin natif interchangeable ; comparer sur corpus apparié. Quota inconnu affiché inconnu.
- **Décision par fiche** : RETAIN si gain de qualité/temps/tokens prouvé sans régression de sécurité, indépendance et coût net inutile ; ADAPT si la preuve est insuffisante et amélioration précise ; DEFER/DROP sinon. Aucun pack non prouvé activé par défaut ; absence de mesure native => limitation explicite, pas de prétention à une économie. Évaluer coût par tâche correcte et acceptée, pas caractères seuls. Objectif mode sans skills : aucune régression confirmée ; mode ciblé : meilleure qualité à coût maîtrisé, priorité à la baisse de corrections et tokens ; ne pas annoncer un pourcentage arbitraire. Si gain de qualité implique un surcoût, quantifier et soumettre décision explicite avant activation permanente.
- **Bilan** : tokens développeur/relecteur par fournisseur et phase (entrée hors cache, cache lu/écrit, sortie), appels, correction, acceptation premier passage, défauts échappés/faux refus, temps brut avec les outliers et sensibilité séparée, CPU/RAM, intervention humaine, coût de préparation des skills et audits, surcharge contexte, taux d'activation, taille du code/dépendances ; mesures inconnues explicitement. Ne pas déduire le quota des tokens. Chaque résultat associe preuve, SHA, scénario et limites.
- **Portes de livraison** : exigences AGENTS.md, 9,5/10 minimum, maîtrise complexité 10/10 avec les 10 preuves, aucun axe sous 9 et aucun défaut majeur/critique ouvert ; même indépendance que #20, même politique de facturation et quotas, sécurité et reprise, CI Windows verte au SHA final. Pas de deuxième boucle d'audit, pas de validation auto-proclamée, pas de relectures pour 0,1 point. Si un mécanisme échoue deux fois de suite, le simplifier. Si la campagne native n'est pas autorisée, livrer uniquement une préparation/consolidation clairement non certifiée avec accord explicite ; ne pas prétendre prouver la valeur du pack actif.

## Résultats du développement

Mesures du 30/12/2026 sur Windows, base `a41eb6d` (#20 fusionnée), sans appel d'IA sauf l'audit Codex et l'[essai natif](#essai-natif). **La valeur native des fiches n'est pas prouvée (PARTIAL : deux paires sur quatre) : tout reste désactivé par défaut.**

### État des lots

| Lot | État | Preuve |
|---|---|---|
| L0 | DONE | Mécanismes lus ; journaux natifs de #20 relus sans nouvel appel ; ECC inventorié |
| L1 | PARTIAL | Dépôts du tableau lus en local au commit indiqué, jamais exécutés ; fichiers et licences des fiches retenues ci-dessous. Awesome Copilot (506 skills) et Microsoft (216) : inventaire complet, contenu lu pour les seuls skills utiles à ce dépôt |
| L2 | DONE | `src/skills.py` : un seul sélecteur, aucun appel ; prompts identiques à #20 quand l'option est coupée ; premières requêtes réelles des deux CLI capturées avec et sans fiches |
| L3 | DONE | Empreinte, taille, lien et jonction, encodage, absence, session, correction, appels payés repris (`tests/test_skills.py`) |
| L4 | DONE pour le développement, PARTIAL pour la valeur native (`limits` seule essayée) | Six fiches P0 et transverses |
| L5 | DONE pour le développement de quatre fiches, valeur native NOT_RUN, le reste reporté | SQLite, Qt, Windows, interface web |
| L6 | PARTIAL | Activation, coût local et prompts mesurés. Essai natif : deux paires sur quatre, budget dépassé de 19 % |
| L7 | Voir « Certification » | Audit Codex et CI |

### Fonctionnement

Une clé de politique, `skills` : `off` (défaut) ou `auto`. Au plus deux fiches entières et 4 000 octets par rôle et par lot.

- **Développeur** : demande (celle du lot, s'il y en a plusieurs) et fichiers visés. Le choix et son texte sont gardés pour tout le lot, même s'il est vide : une correction garde sa session, et un appel déjà payé est repris même si une fiche a changé ou disparu.
- **Relecteur** : même demande, fichiers réellement changés, lignes réellement modifiées et lignes d'appelants que le moteur montre au relecteur (trois par fichier). C'est là qu'un risque absent de la demande apparaît. Le choix est gardé pour cette version du code : un verdict payé reste utilisable.
- **Planificateur** : rien.
- **Doute** : aucune fiche. Un lot dont les fichiers connus sont tous de la documentation n'en reçoit pas.

Le format est celui du moteur (texte court et table dans le code), pas `SKILL.md` : la découverte des CLI reste coupée, et aucune métadonnée n'est à lire ni à croire. `skills` et `ecc` s'excluent : deux conseils pour la même revue feraient doublon. Les fiches ECC ne changent pas avant V1.3.

### Fiches retenues

**Depuis #24, il en reste sept.** `failures` est fusionnée dans `limits` (1 159 octets), `performance` dans `diagnosis` (1 144 octets), toutes deux pour le développeur seul. `simplification` est supprimée. Le tableau et les mesures ci-dessous décrivent les dix fiches d'origine.

Toutes sont écrites pour ce dépôt, en anglais, sans texte copié. Les sources sont des inspirations. Décision commune : **ADAPT**, à confirmer par un essai natif plus large avant toute activation par défaut.

Les déclencheurs sont résumés ici ; les listes exactes sont dans `CARDS` (`src/skills.py`) et, pour les mots de sécurité communs avec ECC, dans `src/capabilities.py`.

| Fiche | Octets | Rôle | Déclencheur | Apport que le moteur n'a pas | Inspirations |
|---|---|---|---|---|---|
| `security` | 1 262 | les deux | authentification, droits, secrets, envoi de fichiers ; `subprocess`, `eval`, `extractall`… dans le diff | Suivre la valeur de l'entrée à l'effet, contrôle retiré, droit sur l'objet | Trail of Bits (differential-review), OWASP, Sentry |
| `diagnosis` | 851 | développeur | bug, crash, régression | Rouge sur le bon symptôme, une cause qui explique tout, retirer une correction ratée | Superpowers, Pocock, Trail of Bits (variant-analysis) |
| `simplification` | 855 | les deux | refactor, code mort | Consommateurs indirects, test de suppression, comportement gardé | Pocock, Osmani, code-simplifier |
| `performance` | 863 | développeur | lenteur, mémoire | Mesurer avant et après, retirer un gain nul | Osmani |
| `sqlite` | 882 | les deux | vocabulaire de base de données **et** SQLite, dans la demande ou dans un fichier certain (nommé par la politique, ou modifié) | Transactions, migrations, WAL | Aucun skill amont utile ; documentation Python et SQLite |
| `qt` | 1 207 | les deux | demande qui nomme Qt, PySide ou PyQt, ou fichier certain qui les utilise | Thread graphique, durée de vie des objets, fermeture | UI/UX Pro Max (données PySide6), documentation Qt |
| `windows` | 833 | les deux | `.ps1`, `.bat`, PowerShell | Codes de sortie, encodage, jonctions, arbre de processus | Documentation PowerShell ; Awesome Copilot (style seulement) |
| `web_ui` | 868 | les deux | `.tsx`, `.vue`, `.html`, `.css`… | États de l'écran, clavier, contraste, réponses en retard | Impeccable, Frontend Design, Vercel, WCAG |
| `failures` | 835 | les deux | reprise, délai, repli ; `except` ou `catch` dans le diff | Erreurs avalées, faux succès, état après un échec au milieu | silent-failure-hunter, Sentry |
| `limits` | 873 | développeur | limites, arrondis, erreurs promises | Valeurs autour de chaque limite, arguments vérifiés avant l'entrée | pr-test-analyzer, Trail of Bits (property-based-testing), refus natifs de #20 |

`limits` vient d'un fait : les trois refus relevés dans les journaux de #20 (`taille`, `journal` deux fois) portent sur une limite ou un argument vérifié trop tard. Ce lien justifie l'essai, il ne prouve pas de gain.

Fichiers amont lus pour ces fiches, licence du fichier ou de son dépôt :

| Dépôt | Fichiers | Licence |
|---|---|---|
| obra/superpowers | `skills/systematic-debugging/SKILL.md`, `skills/test-driven-development/SKILL.md` | MIT |
| mattpocock/skills | `skills/engineering/` : `diagnosing-bugs`, `tdd`, `codebase-design`, `improve-codebase-architecture` | MIT |
| trailofbits/skills | `plugins/` : `differential-review`, `variant-analysis`, `property-based-testing` | CC-BY-SA-4.0, aucun texte repris |
| anthropics/claude-plugins-official | `plugins/pr-review-toolkit/agents/` : `silent-failure-hunter.md`, `pr-test-analyzer.md`, `code-simplifier.md` ; `plugins/frontend-design/skills/frontend-design/SKILL.md` | Apache-2.0 |
| addyosmani/agent-skills | `skills/performance-optimization/SKILL.md`, `skills/code-simplification/SKILL.md` | MIT |
| owasp/secure-agent-playbook | `plugins/code-security-skills/skills/code-review-security/SKILL.md` | CC-BY-4.0, aucun texte repris |
| getsentry/skills | `security-review` | Apache-2.0, références OWASP en CC-BY-SA, aucun texte repris |
| pbakaus/impeccable | `skill/` | Apache-2.0 |
| nextlevelbuilder/ui-ux-pro-max-skill | `src/ui-ux-pro-max/data/stacks/pyside6-qss.csv` | MIT |
| vercel-labs/agent-skills | `skills/react-best-practices/SKILL.md` | MIT, déclarée dans le fichier |

### Décisions par source

| Source, commit, licence | Décision | Raison |
|---|---|---|
| obra/superpowers `522986d`, MIT | ADAPT : diagnostic, tests. DROP : le reste | Plans, sous-agents, worktrees, revues et vérification finale doublent le moteur. « Supprimer le code écrit avant le test » détruirait du travail |
| anthropics/claude-plugins-official `c9308d8`, Apache-2.0 | ADAPT : silent-failure-hunter, pr-test-analyzer, code-simplifier, frontend-design. DROP : agents, comment-analyzer, type-design-analyzer | Chaque agent serait un appel de plus ; direction artistique non demandée |
| trailofbits/skills `c8b8821`, CC-BY-SA-4.0 | ADAPT : les idées de trois skills, aucun texte. DROP : audits complets, outils | Licence à partage identique ; portée trop large |
| addyosmani/agent-skills `abeb209`, MIT | ADAPT : performance, simplification. DROP : cycle complet, context-engineering | Second flux de travail |
| mattpocock/skills `558baad`, MIT | ADAPT : diagnostic, interfaces. DROP : questionnaires, tickets | Interventions humaines inutiles |
| anthropics/skills `719bc4d`, licence par skill | ADAPT : méthode de skill-creator (cas positifs et négatifs), appliquée au corpus de tests. DROP : scripts, documents bureautiques | Ses évaluations appellent des IA |
| openai/skills `49f948f`, licence par skill | DROP | Mêmes idées de sécurité ailleurs ; Playwright, capture et déploiement demandent des outils et des droits |
| owasp/secure-agent-playbook `65d4efd`, CC-BY-4.0 | ADAPT : preuve et scénario exigés | Scan global écarté |
| getsentry/skills `6bc9c0e`, Apache-2.0 ; getsentry/sentry `ed20b3d`, licence non vérifiée | ADAPT : idées d'erreurs courantes. DROP : service, outils de PR | Règles internes à Sentry |
| pbakaus/impeccable `98b3a9d`, Apache-2.0 | ADAPT : états, contraste, système existant. DROP : scripts | Lance ses propres programmes |
| nextlevelbuilder/ui-ux-pro-max-skill `c5bf3c9`, MIT | ADAPT : données PySide6. DROP : jeux de données, scripts | Volume, bibliothèque de composants imposée |
| vercel-labs/agent-skills `18e8440`, licence dans certains skills | ADAPT : effets, réponses tardives. DEFER : le reste | React seulement ; Next.js non imposé |
| github/awesome-copilot `ea86873`, MIT | DROP | PowerShell limité au style, rien d'utile sur SQLite |
| microsoft/skills `a50fc3f`, MIT ; microsoft/debugpy `b09d0bd`, licence non vérifiée | DROP | Azure ; règles pytest propres à debugpy |
| supabase/agent-skills `c9be0e9`, MIT | DEFER | Postgres seulement, à reprendre pour un projet Postgres |
| expo/skills `759923e`, MIT | DEFER | Mobile, V2 |
| NVIDIA/SkillSpector `ce87116`, cisco-ai-defense/skill-scanner `8ca4e5a`, Apache-2.0 | DEFER | Rien d'externe n'est chargé ; une partie de l'analyse passe par une IA. Utiles si des skills tiers sont un jour admis |
| Spécification Agent Skills | DROP comme format | Voir « Fonctionnement » |
| SkillsBench 1.1 | Référence | Fiches courtes et ciblées préférées aux gros paquets ; aucun gain extrapolé |

Familles du cahier sans fiche :

| Famille | Décision | Raison |
|---|---|---|
| Tests / TDD | Fusionnée dans `diagnosis`, `limits`, `security`, `failures` | Une fiche générale répéterait la consigne commune |
| Création de skills | DROP au runtime | Méthode du développeur du dépôt : corpus étiqueté et essai apparié |
| Vérification visuelle, E2E | DEFER | Un contrôle approuvé du projet le fait mieux qu'un conseil |
| API et contrats | DEFER | `validation.REFUSED` couvre déjà l'interface publique et ses appelants |
| Git, CI, documentation | DROP | Le moteur livre, l'agent n'a pas ce droit |
| React avancé, mobile | DEFER | Pas de projet concerné |

### Activation

Corpus étiqueté à la main, avant l'exécution des règles : `tests/skill_cases.json`. Il contient les dix tâches de la campagne #20. Les écarts connus y restent visibles (`got`).

| Jeu | Demandes | Précision | Rappel | Sans fiche attendue, sans fiche donnée |
|---|---|---|---|---|
| Conception, premier passage | 68 | 95 % | 77 % | 23 sur 25 |
| Conception, après réglage | 68 | 98 % | 83 % | 24 sur 25 |
| Demandes neuves, sans réglage ensuite (`unseen`) | 32 | 95 % | 75 % | 8 sur 9 |
| Conception, règles livrées | 68 | 98 % | 83 % | 24 sur 25 |
| Demandes neuves, règles livrées | 32 | 95 % | 75 % | 8 sur 9 |

Les demandes neuves sont le jeu le plus honnête. Le même auteur a écrit règles et étiquettes : c'est une limite. Les oublis sont surtout des bugs décrits sans mot de bug (« le total affiché est faux »). Un oubli laisse le comportement de #20.

**Régression corrigée.** Dans `d291fab`, le rappel des demandes neuves était tombé de 75 à 62 % et le seuil du test avait été baissé à 65 %. Cause : deux sortes de fichiers étaient confondues. Ceux que la politique nomme sont certains ; ceux que le moteur retrouve d'après un mot de la demande sont supposés. Pour arrêter une fausse fiche SQLite, la technologie n'était plus lue dans aucun des deux. Elle est de nouveau lue dans les fichiers certains, jamais dans un dossier entier ni dans un fichier supposé. Le seuil de rappel revient à 75 % et s'applique maintenant à chaque jeu séparément ; celui de précision reste à 95 % sur l'ensemble.

Sur les dix tâches de #20, une seule fiche s'active, `limits`, sept fois sur dix.

### Coût comparé à #20

Lot simulé avec une correction, trois passages chacun.

| Mesure | #20 | `skills` coupé | `skills` actif |
|---|---|---|---|
| Texte envoyé, demande ordinaire | référence | identique | identique |
| Développement, demande sensible (caractères) | 874 | 874 | 2 865 (deux fiches) |
| Relecture, demande sensible (caractères) | 2 204 | 2 204 | 3 372 (une fiche) |
| Appels, corrections simulées | 3, 1 | 3, 1 | 3, 1 |
| Appels pour choisir une fiche | - | 0 | 0 |
| Durée, demande sensible (ms, médiane) | 3 877 | 3 877 | 3 878 |
| Processeur du moteur (ms, médiane) | 344 | 438 | 438 |
| Mémoire maximale (Mio, médiane) | 34 | 34 | 34 |
| Temps d'un choix | - | 0 | 41 à 81 ms, selon les recherches Git |

- « Identique » : comparaison mot à mot, sauf le nom aléatoire du worktree et des dossiers temporaires.
- L'écart de processeur entre #20 et l'option coupée est du bruit possible : trois passages, et 406 contre 359 ms dans l'autre sens sur la demande ordinaire.
- Première requête réelle de chaque CLI, reçue par un serveur local, sans IA, avec deux fiches : Claude 22 782 → 24 798 caractères, Codex 41 687 → 43 703, soit + 2 016 pour les deux. La fiche y est une seule fois ; outils et instructions fixes sont identiques. `settings.py` n'est pas modifié.
- Une fiche fait 730 à 1 207 octets. À quatre caractères par token, estimation et non mesure, cela fait environ 180 à 300 tokens. Le moteur ne l'envoie qu'une fois par session ; le CLI la garde ensuite dans son contexte, comme le reste. Un appel de développement de #20 en compte 38 000 à 71 000.

### Essai natif

Essai apparié du 30/12/2026, accord du mainteneur : même moteur (`6e35924`), seule la clé `skills` change (`off` ou `auto`), Claude développe, Codex relit, ordre alterné. Prévu : quatre tâches, 24 appels et un million de tokens au plus. **Résultat : deux paires complètes sur quatre. C'est trop peu pour conclure.**

| Tâche | Fiche | Sans : appels, corrections, tokens, durée | Avec : appels, corrections, tokens, durée |
|---|---|---|---|
| `journal` | `limits` | 4, 1, 159 130, 69 s | 2, 0, 80 264, 36 s |
| `plages` | `limits` | 4, 1, 229 632, 97 s | 4, 1, 189 884, 84 s |
| `partage_fichiers` | `security`, `limits` | 4, 1, 531 655, 288 s, **non terminée** | NOT_RUN |
| `slug` | aucune | NOT_RUN | NOT_RUN |

Sur les deux paires complètes :

| Mesure | Sans | Avec |
|---|---:|---:|
| Tokens Claude | 202 491 | 160 186 |
| Tokens Codex | 186 271 | 109 962 |
| Tokens, total | 388 762 | 270 148 (- 31 %) |
| Appels, corrections | 8, 2 | 6, 1 |
| Acceptées au premier passage | 0 sur 2 | 1 sur 2 |
| Tests cachés réussis | 2 sur 2 | 2 sur 2 |
| Durée | 166 s | 120 s |

- **`limits` : signal favorable, pas une preuve.** Sur `journal`, le refus sans fiche porte sur une limite (`n` nul) que la version avec fiche traite d'emblée. Une correction évitée explique l'essentiel de l'écart, et un tirage par tâche ne sépare pas la fiche du hasard. Sur `plages`, Codex relève les mêmes défauts dans les deux cas : la fiche n'a rien évité.
- **Les neuf autres fiches n'ont reçu aucune mesure native.** Aucune fiche n'est partie vers le relecteur pendant l'essai.
- **Budget dépassé.** 18 appels et 1 190 565 tokens, soit 19 % de plus que le million convenu. Le garde-fou de l'essai réservait 75 000 tokens par appel ; les deux relectures de `partage_fichiers` en ont pris 223 975 et 212 691. L'essai s'est arrêté là, sans autre appel.
- **`partage_fichiers`, sans fiche** : deux refus de Codex, puis arrêt faute d'appels. La version refusée réussit pourtant tous les tests cachés. Le second refus porte sur des remplacements de dossiers pendant la lecture, que la demande ne citait pas. Exigence légitime ou relecture trop sévère : non tranché. Les fiches n'y sont pour rien.
- Quota pendant l'essai : fenêtre Codex de cinq heures de 0 à 5 %, semaine de 21 à 22 % ; Claude cinq heures de 1 à 2 %, semaine stable à 64 %. Les valeurs sont arrondies.

**Décision** : `skills` reste `off` par défaut, donc toutes les fiches sont désactivées. Les dix restent **ADAPT**. Aucune n'est validée, aucune n'a montré de recul. Un essai suivant demande un nouvel accord, un plafond contrôlé avec le coût réel des relectures et plusieurs répétitions par tâche.

Référence historique, sur dix autres tâches, à ne pas comparer directement : #19, 690 355 tokens Claude et 586 655 Codex ; #20, 489 846 et 668 133 ; 26 appels, 3 corrections et 8 tâches sur 10 au premier passage pour les deux.

### Limites

- Aucun gain de qualité, de temps ou de tokens n'est démontré : l'essai natif donne un signal sur une seule fiche.
- Les mots reconnus sont français et anglais. Une négation juste avant le mot, simple ou composé (« ne rien optimiser », « ne refactorise pas », « do not re-encrypt »), n'active rien ; les autres ne sont pas comprises.
- Au-delà des mots reconnus, un risque qui n'est ni dans la demande, ni dans les lignes changées, ni dans une ligne d'appelant montrée au relecteur n'active rien.
- Demande en plusieurs lots sans `batch_paths` : le développeur ne reçoit aucune fiche, faute de savoir quels fichiers concernent chaque lot. Le relecteur choisit d'après le vrai diff.
- La fiche `sqlite` demande un mot de base de données (demande), un appel ou une instruction SQL courante en majuscules (lignes modifiées), et une preuve de SQLite. Un fichier certain qui l'utilise est cette preuve, même si la demande parle d'une autre base. Une liste des autres bases a été essayée puis retirée : elle oubliait toujours un nom (`MSSQL`).
- « Transmise » est prouvé par le reçu et le prompt ; « utilisée par l'IA » reste inconnu.
- Quand la politique n'ouvre que des dossiers, le développeur n'a une fiche SQLite ou Qt que si la demande nomme la technologie. Le relecteur la reçoit d'après les fichiers modifiés.

### Certification

| Contrôle | État |
|---|---|
| Suite complète locale | DONE : 797 tests, 9 ignorés (POSIX ou droit de créer un lien), 0 échec |
| `compileall`, `git diff --check` | DONE |
| `test-launcher.ps1` | NOT_RUN en local, `pwsh` n'est pas installé ; fait par la CI Windows |
| Audit Codex | Tableau ci-dessous |
| CI Windows | Résultat dans la description de la PR |

Audits Codex en lecture seule, `gpt-6.2-sol`, effort élevé :

| Candidat | Périmètre | Verdict | Entrée (cache) | Sortie |
|---|---|---|---:|---:|
| `ff12ca0` | Transversal | FAIL 7,4 : 6 majeurs, 0 critique | 708 893 (618 029) | 9 300 |
| `b2627e0` | Corrections | FAIL 9,0 : 3 majeurs | 751 582 (660 364) | 6 795 |
| `9c565e3` | Corrections | FAIL 9,1 : 2 majeurs | 704 465 (629 838) | 6 756 |
| `4efbdd7` | Corrections | FAIL 9,2 : 1 majeur | 334 997 (274 537) | 4 607 |
| `edec822` | Corrections | FAIL 9,3 : 1 majeur | 412 226 (347 671) | 4 519 |
| `a3e514c` | Corrections | FAIL 9,4 : 1 majeur | 429 875 (363 378) | 4 998 |
| `af64c5e` | Corrections, essai natif | FAIL 9,1 : 1 majeur, complexité 6/10 | 714 417 (649 663) | 6 467 |
| `d291fab` | Corrections | FAIL 9,3 : 0 majeur, complexité 7/10 | 477 229 (421 511) | 4 856 |
| `05f7d79` | Corrections | FAIL 9,0 : 2 majeurs, complexité 6/10 | 538 873 (463 193) | 5 799 |
| `eaa7dc0` | Corrections | FAIL 9,0 : 2 majeurs, complexité 7/10 | 919 029 (835 897) | 7 468 |
| `ab2e8f6` | Corrections | FAIL 9,0 : 2 majeurs, complexité 7/10 | 445 128 (379 124) | 6 179 |
| `a5fa6ce` | Corrections | FAIL 9,1 : 2 majeurs, complexité 7/10 | 719 328 (646 885) | 8 864 |
| `c6ffabe` | Corrections | FAIL 9,1 : 2 majeurs, complexité 5/10 | 509 839 (444 365) | 8 395 |
| `8b32de1` | Corrections | FAIL 9,1 : 2 majeurs, complexité 5/10 | 505 855 (446 714) | 7 221 |
| `063ff51` | Corrections | FAIL 9,1 : 2 majeurs, complexité 6/10 | 905 860 (837 333) | 10 120 |
| `d92fa84` | Corrections, puis toute la PR | FAIL 9,2 : 2 majeurs, complexité 5/10 | 1 034 295 (950 728) | 7 944 |
| `2330921` | Corrections, puis toute la PR | FAIL 9,3 : 1 majeur, complexité 6/10 | 648 699 (560 873) | 5 680 |
| `a257351` | Simplifications, puis toute la PR | FAIL 9,5 : 1 majeur, complexité 8/10 | 1 248 673 (1 164 330) | 13 754 |

Les corrections de `05f7d79` à `8b32de1` se défaisaient l'une l'autre. Tous les exemples de sélection donnés par Codex sont maintenant dans une seule table de tests. Après `2330921`, les mécanismes en cause (négation, lien avec ECC, diff) ont été simplifiés au lieu d'être corrigés cas par cas : sur 174 698 demandes tirées au hasard, le choix des fiches est identique avant et après ; sur 87 146 noms de fichiers, aucune fiche de sécurité n'est perdue.

Suites des derniers audits :

- **SQLite** : voir « Régression corrigée » ci-dessus.
- **`required`** : supprimé. Il relisait les dix fiches à chaque choix, avait échoué à deux contre-audits, et rendre obligatoire un conseil sans bénéfice prouvé n'a pas d'usage.
- **ECC** : les mots de sécurité d'ECC ne sont écrits que dans `src/capabilities.py`, identique à #20. La fiche de sécurité lit cette liste et ajoute ses propres mots. Pour le reste c'est une fiche comme les autres : une seule recherche, une seule règle de négation. Les noms de fichiers ont une règle de plus, plus large (un nom qui commence par `auth` ou `login`). Élargir la règle d'ECC a été essayé puis retiré : cela changeait l'audit allégé même avec `skills` coupé. Les deux autres listes d'ECC (requêtes SQL en général, architecture) n'ont pas le même sujet que les fiches `sqlite` (une technologie) et `simplification` (un remaniement). `ecc` et `skills` restent deux sources exclusives. ECC ne change pas ; l'avenir de ses listes appartient à V1.3.
- **Plusieurs lots avec les mêmes chemins** : aucune fiche pour le développeur, au lieu d'une déduction.
- **Documentation** : une seule liste d'extensions Markdown, `tools.MARKDOWN`, pour l'analyse du diff et pour les fiches.
- **Isolation des lots** : avec plusieurs lots, seul le texte du lot compte pour choisir ses fiches, chez le développeur comme chez le relecteur. L'objectif global reste dans leurs prompts.
- **Bilan** : la livraison d'un lot garde les reçus de ses fiches, et le statut les montre tous (`skills_by_batch`).
- **Négation** : une seule expression cherche les mots d'une fiche et saute en entier le mot nié, même composé (« do not re-encrypt »).
- **Diff** : lu et analysé une fois, pour la recherche des usages et pour les fiches. Un changement sans ligne (image, renommage, fichier vide) est un résultat complet. Seul un diff indisponible, trop long avec son contexte, est redemandé sans contexte. Une fois les fiches choisies pour une version du code, une reprise ne relit rien pour elles. Les preuves envoyées au relecteur sont les mêmes avec ou sans fiches.

**Exception acceptée par le mainteneur, la seule** : le critère de complexité 9 (« Coût justifié ») reste sans preuve. Les dix fiches sont gardées comme expérimentales et désactivées ; leur bénéfice économique est à certifier dans #24. Le verdict du candidat final est dans la description de la PR.

## Suivi et hors périmètre

L'état des lots et les décisions par source sont dans [les résultats](#résultats-du-développement), seule source de vérité. Le serveur local V1.7 et interface PC/iPhone V2.0 restent dans le chantier documentaire #21 ; ne pas les développer, ni les écraser lors du rebase.
