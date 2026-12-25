# Lot 12 — Intégrer ECC à Orchestrator avant la certification V1

Statut : intégration locale sélective en brouillon. [Audit](../ecc-audit.md)
et [mesures](../certification-v1.md) disponibles. Plugins natifs non attestés,
certification suspendue. Les cases composites restent ouvertes sans preuve complète.
Les PR #10 et #11 sont déjà fusionnées : leurs garanties restent des critères
obligatoires. Le développement complémentaire est porté par #12, basée sur
le pilote #9, sans réécriture ni réouverture des PR fusionnées.
Ce document complète et, pour ECC uniquement, précise le périmètre historique
du lot #9. Les limitations et mesures de certification déjà consignées restent
des preuves historiques, pas des preuves de la future intégration.

## Résultat utilisateur

Une installation/actualisation d'Orchestrator et le lanceur existant. Une fois
le dépôt et la politique autorisée configurés, l'utilisateur fournit seulement
son prompt. Aucun choix manuel de skill, d'agent, de commande, de modèle ou
d'outil ECC à chaque tâche. Les permissions natives, notamment l'approbation
initiale des hooks Codex, restent obligatoires ; ne jamais contourner une
autorisation refusée. Le mode dry-run reste sans écriture ni lancement IA.

## Source et intégration (extension de #11)

- Amont : https://github.com/affaan-m/ECC, licence MIT.
- Révision de référence examinée : `88e768f5966094ce7ee163d205ce61c0a566ae31`
  (package 2.2.3). Avant implémentation vérifier la release et le contenu du
  manifeste à cette révision. Figer une révision vérifiée et son empreinte dans
  un petit manifeste versionné du dépôt ; pas de téléchargement de latest.
- Intégrer directement le cycle de vie ECC dans le lanceur et les mécanismes
  de capacités existants. Préférer les plugins natifs Claude/Codex et leurs
  interfaces documentées, à partir de la révision épinglée, avec le catalogue
  complet disponible localement, sans copier ni maintenir un fork entier.
  Vérifier la faisabilité du pin réellement installé par CLI ; si un canal
  natif ne le permet pas, utiliser uniquement l'adaptateur amont sélectif
  compatible, avec preuve d'identité et sans cumul plugin/sync.
- Installation/mise à jour explicites via les commandes existantes d'Orchestrator,
  automatiques pour ECC dans ce cycle de vie, idempotentes, sans admin.
  Prévol normal read-only : aucun téléchargement caché au milieu d'un lot,
  aucune modification par un agent. Installer Node.js seulement s'il est
  nécessaire et via une procédure approuvée ; une absence doit être signalée.
  Aucun ajout de fournisseur, d'API payante, d'achat de crédits ou de nouvelle
  base de données. Le Python standard reste le contrôleur unique.
- Préserver toutes les configurations, plugins tiers, sessions et identifiants
  existants. Refuser les collisions et config non gérée ; désinstaller seulement
  les ressources appartenant à Orchestrator. Prévoir rollback de version.
- Inspecter manifestes, scripts, dépendances, destinations réseau et hooks avant
  activation. Aucune exécution de code upstream non vérifié. Aucun MCP inutile
  activé, aucun téléversement implicite de données, aucune lecture de secrets.
  Désactiver les appels IA autonomes hors budget (notamment
  `ECC_SKIP_LLM_SUMMARY=1` et observation/apprentissage en arrière-plan tant
  que leur consommation n'est pas contrôlable). Aucun moteur orch-* ECC,
  aucun développeur imbriqué, aucune relance cachée. Ne pas modifier le
  réglage High ni les modèles configurés par l'utilisateur sans autorisation.
- Si ECC manque, est désactivé ou incompatible, utiliser les fonctions natives
  autorisées déjà disponibles. Bloquer uniquement si une capacité exigée est
  indisponible. Rendre explicite le mode dégradé et ne pas certifier ECC.

## Routage et contexte (extension de #11)

Adapter `src/capabilities.py`, `src/controller.py`, les interfaces de lancement
existantes et les profils sans créer un second catalogue ou moteur concurrent.
L'inventaire actuel distingue les capacités configurées/installées, mais ne
prouve pas l'activation dans la session native. Résoudre les plugins, skills,
agents, commandes, hooks et MCP réellement invocables par CLI, version et
worktree. Cache borné, invalidé sur changement d'installation, version ou
configuration pertinente. Ne pas transmettre les paramètres sensibles.

- Plan : search-first si recherche utile, iterative-retrieval si le contexte
  manque ; utiliser Graphify et Git/règles pertinentes, sans redemander les
  mêmes fichiers ni omettre les règles obligatoires.
- Dev : skills de langage/domaines, tdd-workflow si pertinent ; réutiliser
  les agents et commandes ECC adaptés au fournisseur. Les commandes historiques
  ne sont pas forcément des primitives non interactives : ne promettre leur
  exécution qu'avec un témoin natif. Sinon utiliser le skill équivalent autorisé.
- Contexte : strategic-compact, chargement à la demande ; garder uniquement
  les références et preuves nécessaires, sans injecter tout le catalogue dans
  les prompts. Mesurer les résumés, caches, lectures et appels supplémentaires.
  Toute compression préserve objectifs, règles, critères, diff et état de reprise.
- Validation : verification-loop comme guide, mais exécution déterministe des
  contrôles approuvés par le moteur existant, non par une nouvelle IA.
- Revue : agents ECC pertinents (qualité, sécurité, architecture, complexité,
  performances), sécurité/AgentShield lorsque justifié et disponible. Un audit
  consolidé, pas un agent par axe ni un appel systématique supplémentaire.
- Apprentissage : optionnel, évalué séparément, limité au projet, sans enregistrer
  secrets ni promouvoir automatiquement des instructions non approuvées.
  SQLite reste la source de vérité de la progression, du budget et des reçus.
  ECC peut fournir une mémoire complémentaire si le gain est démontré.

## Audit obligatoire (extension de #10)

Conserver l'audit actuel à sept axes : objectif, conformité, régressions,
code mort, duplication, complexité, performance. Il reste obligatoire même
si tous les tests sont verts. Les agents/skills ECC enrichissent la revue,
sans modifier ses règles d'acceptation. Le contrôle Python vérifie toujours
le lot, l'arbre exact, les critères, les résultats et le reçu. Aucun simple
avis ECC ou texte ACCEPT ne vaut preuve. Toute correction invalide l'audit
concerné, le développeur reprend le même lot et le même budget. Revue
indépendante si requise ; autorevue explicitement étiquetée sinon.

Avant d'ajouter un module ou de retirer du code, comparer les responsabilités
ECC/Orchestrator sur le code actuel : conserver, remplacer, adapter ou supprimer,
avec fichier/symbole et justification. Supprimer les doublons seulement après
parité prouvée, en particulier contexte, mémoire, prompts, routage de skills,
inventaire et télémétrie. Ne pas remplacer verrou Git, contrôles d'accès,
reprise SQLite, quotas, basculement, preuves de test, CI ni Graphify par des
instructions IA. Doctor reste le premier chantier après V1, hors modification
de Dof-Atlas dans cette PR.

## Critères d'acceptation — #12

- [ ] Source et licence MIT documentées ; version/empreinte épinglées,
  installation et désinstallation gérées depuis Orchestrator, répétables,
  rollback et configurations préexistantes préservés.
- [ ] Installation Windows native sans admin ; dry-run sans mutation ni
  appel IA ; ECC manquant/refusé/incompatible, version divergente et mode
  secours testés. Pas d'activation implicite de droits.
- [ ] Témoin réel non interactif sous Claude et Codex : plugin, skill et
  agent/commande compatibles observés dans un dépôt jetable ; MCP en lecture
  seule si requis. Tester les différences de hooks et de syntaxe par CLI.
  Une capacité annoncée mais non démontrée reste NOT_RUN/UNVERIFIED.
- [ ] Un seul prompt utilisateur suffit après configuration, sans sélection
  manuelle quotidienne. Catalogue disponible sans injection globale ;
  sélection pertinente observable pour plusieurs tâches, plan/read-only,
  développement, correction, audit, reprise et permutation des rôles.
- [ ] Aucune récursion, aucun appel IA non comptabilisé, aucun cache de secrets,
  aucun fournisseur ni API facturée supplémentaire. Échec, dépassement de
  budget, refus d'accès et dégradation traités sans faux succès.
- [ ] Inventaire des doublons avec preuves de suppression ou justification
  de conservation ; comparaison de lignes et complexité des fichiers touchés.
  Aucun nouveau moteur parallèle, aucune abstraction inutile. Tests ciblés
  sur causes racines puis régression complète.
- [ ] Audit technique final indépendant si exigé, sur l'arbre exact : qualité,
  architecture, conformité, code mort, doublons, complexité, performances,
  et fiabilité ; corrections obligatoires même si la CI est verte.
- [ ] Mesurer A/B sans ECC et ECC intégré avec tâches, modèles, critères,
  cache et versions comparables ; plusieurs répétitions et médianes.
  Comptabiliser l'ensemble des appels, tokens d'entrée/cache/sortie
  réellement fournis (sans double comptage), lectures de contexte, temps,
  CPU, pic RAM, échecs et qualité. Séparer lecture de contexte et consommation
  totale. Inclure les coûts des hooks et sous-agents. Objectif de réduction
  de 70–80 % de lecture de contexte, pas une promesse ni un seuil inventé.
  Les compteurs absents restent absents ; caractères ou tests simulés
  ne valent pas tokens réels. Pas de changement de modèle pour biaiser A/B.
- [ ] Campagne native sur Windows avec abonnements réels, reprise, quotas,
  basculement, Graphify, livraison contrôlée et contrôles obligatoires du
  dépôt cible sur le SHA exact. Si indisponible, laisser V1 non certifiée.
- [ ] Une seule CI finale globale après développement, tests locaux et audit,
  conformément aux contrôles requis du dépôt. Actualiser README, AGENTS.md
  si nécessaire, guide Windows, documentation, audit et certification.
  Ne pas fusionner automatiquement, ne pas pousser sur main.

Ordre de travail : audit des doublons et interfaces, installation/version
épinglée, adaptation du routage/contexte, adaptation audit #10, simplification,
tests locaux et recette native, CI finale et certification #12.
Les PR #9/#12 restent en brouillon jusqu'aux preuves requises.
