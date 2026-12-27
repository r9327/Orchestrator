# Lot 12 — Orchestrator universel : simplifier avec les composants ECC utiles

Statut : candidat sélectif en brouillon, non certifié. Consulter le
[bilan de remplacement](../selective-audit.md) et les [mesures](../certification-v1.md).
Les critères composites restent ouverts en l’absence de preuves complètes. La présente décision remplace le périmètre antérieur
imposant le catalogue ECC complet ou privilégiant systématiquement le plugin natif.
Les PR #10 et #11 sont fusionnées : leurs garanties restent obligatoires ; leurs
compléments sont réalisés sur cette PR, qui dépend du pilote #9.
Les [preuves historiques](../certification-v1.md) et l'[audit initial](../ecc-audit.md)
restent consultables, mais ne certifient pas la nouvelle implémentation.

## Résultat attendu (Result First)

Livrer un orchestrateur générique, simple, fiable, maintenable et moins gourmand
en contexte, utilisable sur n'importe quel dépôt de développement autorisé.
Après configuration initiale du dépôt, de la branche et de la politique,
l'utilisateur fournit seulement son prompt. Orchestrator détecte le contexte
et les technologies pertinentes, choisit les ressources et fournisseurs autorisés,
développe, valide, audite, corrige et livre selon la politique du projet.
Il ne dépend ni de Dof-Atlas, ni de Holding, ni d'Organizer, ni de Doctor, ni
d'un langage de projet particulier. Le contrôleur Python reste générique ;
les conventions, outils, tests et commandes du projet viennent de son profil
et de ses règles, non de conditions codées en dur par nom de dépôt.
Graphify, Doctor et autres outils sont des capacités facultatives/configurables
sauf exigence explicite du profil d'un projet. Aucun changement de dépôt cible
réel dans cette PR ; utiliser des dépôts jetables pour les essais.

## Diagnostic de départ

Le candidat possède un relais prompt unique, un ZIP ECC vérifié et des extraits
de 16 ressources, mais pas de preuve d'invocation native des agents/commandes.
Sur le scénario simple simulé, 608 -> 831 ms et CPU total 760 -> 925 ms,
17 374 -> 17 228 caractères transmis, appels 3 -> 3. Sur les fichiers
opérationnels mesurés, +299 lignes (2 336 -> 2 635).
Les économies de tokens réels ne sont pas démontrées. La CI historique verte
ne justifie pas le maintien du design. Le classement Node, le registre d'extraits,
l'archive complète et les wrappers sont des candidats à supprimer si la valeur
n'est pas démontrée. Préserver en revanche les garanties réelles de sécurité,
reprise, vérification de l'arbre et audit obligatoire.

## Stratégie ECC : boîte à outils, non plateforme imposée

- Amont : https://github.com/affaan-m/ECC, licence MIT ; référence examinée
  88e768f5966094ce7ee163d205ce61c0a566ae31 (manifeste 2.2.3).
  Vérifier la révision retenue et les dépendances transitives pertinentes ;
  conserver provenance, empreinte et notices MIT des éléments repris.
- Examiner chaque capacité existante d'ECC et d'Orchestrator et décider :
  conserver, réutiliser directement, adapter, supprimer ou exclure.
  Identifier les fichiers/symboles concernés, le bénéfice attendu, la preuve
  de parité ou la raison de non-adoption. Éviter les duplications entre code
  et règles. La sélection est fondée sur le besoin générique, non sur Atlas
  et non sur la volonté de maximiser le nombre de composants ECC.
- Récupérer uniquement les ressources et dépendances utiles : skills complets,
  agents, commandes, scripts et éventuellement hooks validés, et leurs
  références indispensables. Les ressources retenues doivent couvrir des
  besoins transversaux (recherche, architecture, revue, sécurité, performance,
  validation, contexte) et permettre d'étendre les compétences spécialisées
  (Python, JS/TS, Rust, Go, Java, données, frontend, autres) sans modifier
  le moteur ni charger toutes les instructions au démarrage.
  Ne pas remplacer un skill par une simple phrase et prétendre l'avoir exécuté.
- Utiliser l'interface native CLI quand elle permet une invocation fiable,
  sélective, compatible et mesurable. Sinon reprendre la ressource amont
  utile et ses dépendances minimales dans une intégration mince, ou conserver
  la capacité native existante. Ni plugin ECC complet, ni fork complet,
  ni téléchargement intégral, ni Node/npm, ni ranker obligatoire.
  Installer uniquement ce qui est justifié, épinglé, traçable et vérifié.
  Ne pas réécrire gratuitement un composant amont qui répond déjà au besoin.
  Ne pas maintenir deux chemins actifs pour une même responsabilité.
- Orchestrator gère les ressources retenues lors de son installation/mise à
  jour, sans opération quotidienne supplémentaire, de manière idempotente et
  réversible. Préserver les configurations natives et ressources utilisateur
  non gérées. Aucune modification cachée au milieu d'un lot ; le dry-run
  reste en lecture seule et sans IA. Pas de framework lourd ou nouvelle base.
- Rejeter les composants à faible valeur, redondants ou incompatibles.
  La mémoire et la télémétrie ECC ne sont retenues que si elles améliorent
  le mécanisme existant, sans second état de référence. L'apprentissage
  automatique et les hooks sont optionnels et testés séparément ; aucune
  dépense ou délégation cachée. Les agents/commandes eux-mêmes sont du texte
  et/ou des primitives natives selon le fournisseur : vérifier réellement
  ce qu'ils exécutent, respecter le modèle de permissions.
- Vérifier instructions, scripts, dépendances, destinations réseau et hooks
  avant activation. Pas de contournement du consentement natif, exécution
  non vérifiée, téléversement implicite, collecte de secrets, appels IA hors
  budget, API payante ou changement de modèle/effort non autorisé.
  Préférer les abonnements existants. Exclure les moteurs orch-* et autres
  contrôleurs concurrents. Aucun développeur imbriqué ni relance cachée.
- Mode dégradé explicite si une capacité facultative est absente.
  Une capacité nécessaire non vérifiée bloque ou déclenche une alternative
  approuvée ; jamais de faux PASS.

## Simplification obligatoire (extension des PR #10 et #11)

- Réutiliser les mécanismes d'inventaire, routage, reprise et validation
  déjà présents. Une seule source de vérité SQLite pour état, budget, reçus.
  Supprimer les doubles catalogues, wrappers et traitements équivalents ;
  pas de deuxième index persistant ou d'agent arbitre supplémentaire gratuit.
  Examiner en particulier capabilities.py, ecc_install.py,
  agent_orchestrator.py et controller.py, leur rôle et leurs appelants.
- Charger la compétence et le contexte strictement nécessaires au bon
  moment, selon le dépôt, les fichiers, technologies, tâche et risque.
  Réutiliser une session ou un contexte validé lorsque possible.
  Éviter les lectures, rapports, prompts, relances et contrôles répétés ;
  maintenir règles obligatoires, objectifs, critères et diff exact.
  Préférer les commandes déterministes aux appels IA pour les tâches
  reproductibles ; les outils et résultats restent des données.
- Ne pas imposer Python au dépôt cible, ni des commandes de validation
  génériques devinées ou un graphe obligatoire. Sélectionner les outils
  selon les capacités disponibles et les règles/profils autorisés.
  Fournir un mécanisme d'extension simple pour de nouvelles stacks.
- Conserver le verrou Git, l'autorisation de branche, les worktrees,
  la protection du dépôt source, la reprise, les quotas, le basculement,
  les commandes de validation approuvées et les preuves CI exactes.
  Ne pas les remplacer par des instructions IA moins fiables.
- Conserver l'audit obligatoire à sept axes (objectif, conformité,
  régressions, code mort, duplication, complexité, performance) même avec
  tests et CI verts. Un audit consolidé avec preuves sur l'arbre exact ;
  utiliser les compétences de revue utiles, pas un appel par axe.
  Revue indépendante si requise ; autorevue explicitement étiquetée sinon.
  Tout défaut bloquant renvoyé au développeur sous le même budget, toute
  modification invalide le reçu. Aucun avis ACCEPT arbitraire ne suffit.
- Toute régression ou nouvelle complexité doit être corrigée ou justifiée
  par un bénéfice supérieur mesuré ; une duplication injustifiée bloque.
  Le nombre de lignes seul n'est pas une preuve de qualité : viser une
  réduction du code et des responsabilités maison, sans supprimer des
  garanties utiles ni déplacer artificiellement la complexité dans des scripts.

## Critères d'acceptation — preuves obligatoires

- [ ] Parcours d'installation/mise à jour/désinstallation idempotent et
  réversible, sans admin, caractéristiques des ressources retenues et
  licence documentées, version/empreinte épinglées ; préservation des
  configurations natives, dry-run sans mutation ni appel IA.
- [ ] Un prompt après configuration : sélection pertinente des ressources
  par tâche/risque/stack, sans chargement global. Prouver sur au moins deux
  dépôts jetables non-Atlas, avec technologies et commandes de validation
  différentes et au moins un projet non-Python ; ajouter un scénario
  stack inconnue et outil facultatif absent. Aucun nom de projet codé en dur.
- [ ] Pour chaque composant ECC retenu : preuve d'invocation réelle ou
  d'usage effectif de la ressource complète pertinente, compatibilité
  Claude/Codex en mode non interactif, accès refusé et mode dégradé.
  Les fonctions non retenues sont explicitement exclues, pas déclarées
  implémentées ni imposées comme critères artificiels.
- [ ] Inventaire des duplications et suppressions avec preuves de parité,
  comparaison du code opérationnel (en incluant adaptateurs et code repris),
  décisions/complexité, dépendances et états persistants. Aucun second
  moteur, aucune double source de vérité, aucune abstraction injustifiée.
- [ ] Comparaison contrôlée de trois variantes : baseline sans ECC
  avant intégration (daeda77), candidat actuel b214b665, nouvelle solution.
  Si nécessaire isoler aussi ECC désactivé sur le même binaire. Mêmes
  tâches, versions/modèles/effort, critères d'acceptation et cache comparable ;
  plusieurs répétitions, médianes et dispersion. Mesurer lectures réelles,
  tokens d'entrée/cache/sortie, appels et relances (hooks/sous-agents
  compris), contexte, CPU total, pic RAM process-tree, latence, qualité,
  échecs et complexité. Distinguer coût initial et coût par tâche.
  Cible de 70–80 % sur les tokens dédiés à la lecture de contexte, pas
  une promesse de gain total ni un seuil inventé. Si non mesurable,
  marquer NOT_RUN ; caractères de prompts != tokens.
- [ ] Aucune récursion, aucun appel IA non comptabilisé, aucune API facturée
  supplémentaire, secrets préservés, budgets et permissions intacts.
  Vérifier tests d'échec, reprise, basculement, verrou, quota, cache invalide,
  récupération après interruption, revue indépendante et livraison contrôlée.
- [ ] Audit technique final indépendant si exigé sur l'arbre exact avant
  livraison ; corriger défauts et régressions, même si les tests sont verts.
- [ ] Campagne native Windows avec abonnements réels, témoins Claude/Codex,
  capacités utiles et preuve des tokens ; si indisponible, laisser V1 non
  certifiée. Les simulations ne remplissent pas la recette native.
- [ ] Actualiser README, AGENTS.md si nécessaire, guide Windows, audit et
  certification avec résultats réels, limites et décisions de conservation.
  Tests locaux ciblés puis régression complète et une seule CI globale finale
  selon les règles de chaque dépôt. Pas de fusion automatique, pas de push main.

Priorité : résultat utilisateur et bénéfice net, pas quantité d'ECC intégrée.
Réutiliser avant de développer, mutualiser avant d'ajouter, supprimer avant
de complexifier. Doctor peut être un chantier distinct après la V1 mais
n'est ni une dépendance d'Orchestrator, ni un critère de sa certification.
Les PR #9/#12 restent en brouillon jusqu'aux preuves requises.
