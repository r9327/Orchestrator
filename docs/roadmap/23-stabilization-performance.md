# V1.2.1 — Stabilisation, erreurs, coût, vitesse et autonomie

## Dépendance et état

Préparation documentaire uniquement. #20 fusionnée ; #22 (skills V1.2) en développement. Ne pas développer ce chantier avant la stabilisation et la fusion de #22 ; synchroniser cette branche avec main après #22 et conserver les décisions documentaires de #21, notamment serveur local et interface PC/iPhone. Ne pas modifier le worktree #22. Aucun lot réalisé, aucun PASS. V1.3 et intégrations externes restent hors périmètre.

Objectif : comprendre et réduire les coûts **par tâche correctement livrée**, les corrections évitables, les mauvaises reprises et les attentes, sans dégrader la qualité, la sécurité, l'indépendance des audits ni l'autonomie. Une optimisation sans bénéfice mesurable n'est pas retenue. Respecter AGENTS.md et la porte de complexité 10/10.

## L0 — Contre-expertise indépendante obligatoire AVANT tout développement

Claude analyse les sources exactes, l'état final de #22 et les preuves de #19/#20/#22. Codex, en lecture seule et indépendamment du moteur, contre-expertise le diagnostic, les hypothèses, les reproductions, la pertinence des corrections proposées, le protocole de mesure, les risques de faux gains et la simplicité. Ne pas soumettre le présent diagnostic comme une vérité à confirmer : demander ce qui est erroné, manquant ou non démontré. Examiner aussi les défauts nouveaux de #22 et les interactions des skills avec le contexte et les critères de revue. Établir les causes racines de [F6](#f6--essai-natif-de-22--budget-dépassé-relectures-très-coûteuses-refus-à-examiner) avant toute optimisation.

Pour chaque constat : preuve vérifiable (SHA, fichier/ligne, données expurgées, reproduction), gravité, cause racine confirmée ou hypothèse, correction minimale ou rejet motivé, test discriminant et métrique. Classer CONFIRMÉ / PROBABLE / INCONNU / RÉFUTÉ ; distinguer bug fonctionnel, variance modèle, coût légitime, coût évitable, service distant et défaut de mesure. Le contre-expert doit pouvoir réfuter l'analyse initiale. En cas de divergence, reproduire sans IA quand possible, résoudre les écarts significatifs ; ne pas coder sur une hypothèse non départagée. Regrouper ce travail en un seul audit préalable cohérent (pas d'audit séparé par métrique). Respecter les budgets et consignes de facturation ; aucune campagne native ni lancement réel supplémentaire sans accord explicite. Le développement commence seulement après verdict écrit sur le périmètre corrigé et les éléments qui restent inconnus.

## Preuves historiques à revalider, pas à extrapoler

Campagne #20, 10 tâches inédites, un passage par variante, 26 appels par variante (54 appels campagne avec replay), mêmes rôles après correction du protocole. Voir [cahier #20](20-token-efficiency-autonomy.md). Sources locales de l'investigation en lecture seule : D:\\Claude\\orchestrator-campagne-20 (résultats JSON, SQLite de progression et mesures, arbres Git des dépôts d'essai), sessions natives Codex de la campagne. Ne pas publier les journaux bruts, prompts privés, identifiants de compte ou secrets. Si les preuves locales sont indisponibles, marquer NOT_RUN et ne pas inventer.

| Mesure | #19 | #20 |
|---|---:|---:|
| Tokens totaux (conventions fournisseurs) | 1 277 010 | 1 157 979 |
| Claude | 690 355 | 489 846 |
| Codex | 586 655 | 668 133 |
| Codex cache lu | 508 452 | 575 655 |
| Codex entrée hors cache | 68 963 | 82 394 |
| Codex sortie | 9 240 | 10 084 |
| Codex raisonnement (sous-ensemble, ne pas additionner deux fois) | 1 700 | 1 781 |
| Appels Claude/Codex | 13/13 | 13/13 |
| Événements Codex command_execution | 52 | 70 |
| Corrections / premier passage accepté | 3 / 8 sur 10 | 3 / 8 sur 10 |
| Livrées et relues / tests cachés | 10/10 / 9/10 | 10/10 / 9/10 |
| Durée totale | 542 s | 927 s |
| Durée hors intervalles | 504 s | 518 s |

Objectif -20 % total non atteint : -9,3 %, Claude -29 %, Codex +13,9 %. La baisse concerne notamment du cache, pas une preuve d'économie de quota. Les compteurs de quota ont une résolution entière ; le test caché raté est commun et ambigu. Un échantillon unique ne démontre ni causalité, ni gain durable, ni taux de régression général.

### F1 — Journal : coût légitime et correction tardive (confirmé)

Codex 71 270 -> 174 325 (+103 055) ; 2 -> 3 relectures, 8 -> 25 événements command_execution. Trois audits #20 : 62 872, 62 622, 48 831 tokens ; les deux #19 : 35 631, 35 639. Le 1er audit #20 a une longueur de prompt identique à #19 (2 876 caractères, pas preuve d'identité du contenu). Les deux premiers audits plus longs représentent +54 224 tokens ; le troisième +48 831.

Vérification en Python sans IA : arbre initial ed019ffe75b8fbb8c1839296e20f7710036c0d54 accède au flux pour n=0 et n=-1. L'arbre f5d5d08c9e47681378dc688fb6bfbb3f2d531281, PASS final #19, est exactement celui refusé au deuxième audit #20 : un itérable dont __iter__ échoue (rotation de journal simulée) renvoie FileNotFoundError au lieu de ValueError pour n=-1. L'arbre final #20 717fb780393055f84ea0f8d23c369515a28ea121 traite 0 et -1 avant tout accès au flux. Le défaut a été reproduit ; le refus est légitime. Les tests cachés originaux ne couvraient pas ce cas. Ne pas confondre ce gain de qualité avec une régression de Codex. Chercher comment obtenir les deux cas limites au premier développement ou au premier audit (rapporter ensemble les défauts liés), sans imposer des tests arbitraires hors critères. Préserver la revue indépendante.

Sur les 9 autres tâches, total 1 114 136 -> 874 891 (-21,5 %), Codex 515 385 -> 493 808 (-4,2 %), Claude 598 751 -> 381 083 (-36,4 %). Sous-ensemble descriptif, non un résultat de certification ; la tâche difficile ne doit pas être retirée du benchmark.

### F2 — Lectures et commandes supplémentaires (observé ; causalité inconnue)

Slug +25 176 tokens Codex ; pagination +14 150, soit +39 326. Sessions natives : #19 slug 3 appels d'outil, #20 5 ; pagination #19 4, #20 5 (dont plusieurs commandes par appel). #20 explore les appelants, inventorie les fichiers, lit règles et tests puis vérifie Git ; #19 est plus ciblé (mais certaines lectures redondantes). Les prompts de développement diffèrent uniquement par l'ajout de 283 caractères dans SIMPLE (src/engine.py, critères de refus du relecteur partagés). Cette consigne peut inciter à suranalyser ; l'association ne démontre pas la cause et certaines vérifications sont utiles. Vérifier le gain marginal et les doublons des skills #22 ; ne pas simplement supprimer la consigne ni des protections. Chemin -13 137, taille -49 482 compensent une partie des surcoûts ; autres tâches proches. Variabilité à prendre en compte.

### F3 — Attente anormale Codex (localisée, cause exacte inconnue)

Intervalles : 22,598 -> 390,072 s pour le développement Codex ; +367,474 s, environ 95 % du différentiel mural total. Session #20 : 358,171 s sans événement avant la première réponse utile/commande locale (17:01:09 à 17:07:07 UTC, journal du 30/12/2026). 7,109 s CPU du processus, 580 tokens de sortie, 66 de raisonnement, 46 856 d'entrée dont 45 933 en cache ; première activité de flux à 0,573 s (ne pas confondre premier événement technique et réponse utile). Pas de preuve de retry, timeout réseau, file fournisseur ou panne CLI : logs techniques insuffisants pour départager. Les tests, Git, raisonnement volumineux et CPU local ne sont pas la cause de ces 358 s. Ne pas présenter un simple timeout comme un gain de vitesse ; pas de relance payante automatique si l'état de la réponse reste incertain. Hors intervalles ~+2,8 %, toujours un ralentissement.

### F4 — Limites et écarts de mesure

#20 contexte initial Claude 55 670 -> 22 782 caractères, Codex inchangé ; davantage de cycles Codex peut retransmettre un contexte déjà en grande partie caché. Hypothèse de transfert de travail Claude -> Codex non démontrée. Rapports ne distinguent pas assez les cycles d'inférence, les outils réels, la première réponse utile et les trous de flux ; audits research éphémères, absence de transcript exhaustif. Ne pas calculer les tokens Claude et Codex avec une convention identique si les fournisseurs les rapportent différemment. Inclure appels perdus, interrompus, replay, coût de corrections, cache écrit/lu, temps de quota, et valeurs inconnues. Mesurer aussi effets/cost des skills et non uniquement leur taille.

### F5 — Graphify, preuves déjà disponibles

Version historique 0.9.72, graphifyy, Apache-2.0. Facultatif en contrôle approuvé et outil code-only de développement, pas de routage automatique ni d'index supplémentaire. [Cahier #18](18-local-tools-context.md) : 4,6 s à froid, 1,7 s à chaud ; seulement 3 usages supplémentaires sur 1 683 au-delà de la recherche textuelle, seul 23 % des usages ; précision par fichier 0,77 contre 0,52 pour les noms, même rappel. [Index](../README.md#graphify-local-développement-du-dépôt) : 57 fichiers, 1 626 nœuds, 3 543 relations, cache réutilisant 57/57 fichiers, extraction partielle de src/cli_events.py (ligne 220) malgré compilation réussie. [#19](19-full-audit-certification.md) : stress dépôt avec code PASS, sans code échec explicite attendu ; contrôle global Graphify 8,2 s. Les jeux de mesures diffèrent. Aucune preuve de réduction native de tokens, quota ou temps par tâche par Graphify. Ne pas l'activer globalement pour obtenir un beau chiffre.

Snapshot local supplémentaire contrôlé en lecture seule le 30/12 : graphify 0.9.72 installé, `graphify-out/graph.json` daté du 29/12, construit sur `a26a1a2422eb2ba9addda0b487352e50ab3f7fab`. Il est antérieur à #20/#22 et **périmé pour le candidat actuel** (56 fichiers src/scripts/tests modifiés depuis dans le HEAD local examiné). 66 fichiers manifestés et sources distinctes (62 Python, 2 PowerShell, 2 JSON), 2 256 nœuds, 4 753 relations AST, 149 communautés, 0 hyperarête, 4 514 relations EXTRACTED et 239 INFERRED (catégories du rapport, pas preuve de justesse) ; métrique de génération du graphe input/output 0/0. Taille graph.json 2 572 443 octets, cache 9 673 757 octets. Relations : calls 1 609, method 904, contains 652, rationale_for 451, imports 431, imports_from 428, indirect_call 215, references 33, inherits 29, uses 1. Nœuds moteur fortement connectés : progress() 45, main() 34, execute() 32, git() 30, Blocked 28. La centralité ne prouve pas une dette ni un défaut. Aucune actualisation lancée pendant #22 ; L5 refait ces métriques sur le SHA pertinent. CPU, RAM, nombre d'utilisations réelles par agent et gain natif de tokens restent inconnus.

### F6 — Essai natif de #22 : budget dépassé, relectures très coûteuses, refus à examiner

Essai apparié du 30/12/2026, moteur `6e35924`, un passage par variante, deux paires complètes sur quatre. Résultats : cahier `22-intelligent-skills.md`, section « Essai natif ». Sources locales en lecture seule : D:\\Claude\\orchestrator-campagne-22 (outils, résultats JSON, SQLite de progression, dépôts d'essai). Ne pas publier les journaux bruts.

**F6a — Budget dépassé de 19 % (observé).** 18 appels sur 24, mais 1 190 565 tokens pour 1 000 000 convenu. Avant chaque tâche, le lanceur de l'essai (`outils/essai22.py`, pas le moteur) convertissait les tokens restants en appels, à 75 000 tokens l'appel. La tâche `partage_fichiers` a commencé à 658 910 tokens avec quatre appels permis et en a consommé 531 655. Le total n'était relu qu'entre deux tâches, jamais entre deux appels. Le moteur borne le nombre d'appels, pas les tokens. À établir : pourquoi l'estimation était fausse et où un arrêt aurait été possible sans perdre une réponse déjà payée.

**F6b — Deux relectures à plus de 210 000 tokens chacune (observé, cause inconnue).** Toutes deux sur `partage_fichiers`, **sans fiche de skill** : les skills n'y sont pour rien.

| Relecture Codex (`gpt-6.2-sol`, effort moyen) | Tokens | Entrée, dont cache | Sortie | Prompt (caractères) | Commandes | Recherches web | Durée |
|---|---:|---:|---:|---:|---:|---:|---:|
| `partage_fichiers`, 1re | 223 975 | 220 943, 182 260 | 3 032 | 3 909 | 5 | 6 | 87 s |
| `partage_fichiers`, 2e | 212 691 | 207 808, 184 817 | 4 883 | 9 010 | 7 | 4 | 129 s |
| Les sept autres relectures de l'essai | 35 721 à 65 098 | 35 149 à 63 880, 28 040 à 50 267 | 561 à 1 218 | 2 876 à 4 657 | 4 à 9 | 0 | 19 à 36 s |

Seules ces deux relectures ont cherché sur le web. C'est une piste, pas une cause démontrée : tâche plus difficile, code plus long et tours supplémentaires varient en même temps. À départager : résultats web gardés dans le contexte, nombre de tours, longueur du code et du constat précédent, effort. Dire aussi si ces recherches étaient utiles au verdict, et si le moteur les autorise volontairement.

**F6c — Refus de sécurité potentiellement injustifiés (INCONNU).** Codex a refusé `partage_fichiers` deux fois ; l'essai s'est arrêté faute d'appels, sans livraison. La dernière version refusée réussit pourtant tous les tests cachés (traversées, chemins absolus, jonction, fichier absent). Ces tests ne couvrent ni la concurrence ni les cas Unicode : leur succès ne prouve pas que les refus sont faux.

| Refus | Constat de Codex | À vérifier |
|---|---|---|
| 1 | Comparaison de chemins par `commonpath` : deux dossiers frères Unicode distincts jugés égaux sous Windows | Reproductible sans IA ; défaut réel ou non, probabilité d'usage |
| 1 | Sous-dossier remplacé par une jonction entre le contrôle et l'ouverture | La demande dit « aucun nom ne doit permettre de lire hors de racine, y compris par un lien ou une jonction », sans parler de modification concurrente |
| 2 | Même famille, enchaînement plus long de renommages et de liens **sous Linux** | Essai et livraison sous Windows : pertinence à justifier |
| 2 | Type d'exception si la jonction change et que le fichier manque dehors | Exigence de la demande ou durcissement théorique |

Classer chaque constat séparément : légitime, disproportionné ou réfuté. Un refus légitime reste un bon résultat, même coûteux.

**Analyse des causes racines obligatoire avant toute optimisation.** Pour F6a, F6b et F6c, L0 doit fournir une cause CONFIRMÉE par une preuve ou une reproduction, relue par Codex en lecture seule, ou écrire INCONNU. Tant que la cause n'est pas confirmée : ne pas plafonner ni raccourcir les relectures, ne pas couper la recherche web, ne pas baisser l'effort, ne pas assouplir les critères de sécurité et ne pas ajouter de mécanisme de budget. Exploiter d'abord les données existantes, sans appel IA. Toute nouvelle campagne demande un accord explicite.

### F7 — Bénéfice économique des dix skills : certification reportée de #22 (NOT_RUN)

Exception acceptée par le mainteneur dans #22, la seule : le critère de complexité 9 (« Coût justifié ») y reste sans preuve. Les dix fiches sont livrées expérimentales et désactivées (`skills` = `off`).

- Acquis de l'essai F6, à ne pas extrapoler : deux paires, `limits` seule, un passage par variante. 388 762 tokens sans fiche, 270 148 avec ; une correction évitée sur une tâche, rien sur l'autre. Les neuf autres fiches n'ont aucune mesure native.
- À décider dans #23, fiche par fiche : garder et activer, adapter, ou supprimer. Une fiche sans bénéfice démontré à qualité égale n'est pas activée, et sa suppression est proposée.
- Préalables : causes racines de F6 établies, protocole avec répétitions, plafond de tokens contrôlé pendant l'essai, accord explicite du mainteneur. Aucune campagne avant.

### F8 — Boucle de contre-audits de #22 : non-convergence et sélection fragile

Signal du développeur au mainteneur : 13 contre-audits terminés et un 14e en cours, hors audit complet initial ; environ 8,2 M tokens Codex en entrée annoncés, dont 7,2 M en cache. Ces chiffres sont rapportés, à rapprocher des journaux avant certification (ne pas les additionner à la campagne F6 sans dédoublonner). Notes stagnantes, corrections entraînant des régressions et non-respect de la règle AGENTS.md après deux contre-audits sur un même mécanisme. Ce cas concerne aussi le développement du dépôt lui-même, hors exécution Orchestrator : ne pas attribuer automatiquement ces appels au runtime.

Vérification statique sur le candidat GitHub d291fab : corpus inédit de 32 demandes, 24 fiches attendues, 15 sélectionnées correctement, 0 faux positif, 9 absences (rappel 62,5 %, précision 100 %). Trois absences liées à Qt/SQLite ; six aux intentions implicites (diagnostic, sécurité, simplification, performance et gestion d'échec). La sélection s'appuie sur des expressions régulières de la demande, le nom des fichiers, le diff et des indices de technologie. Une demande ambiguë ou une technologie concurrente ne se résout pas en ajoutant des exclusions de mots sans fin. Le corpus contient des exemples déjà connus : ne pas l'utiliser comme nouveau jeu indépendant après réglage.

Piste minimale à contre-expertiser : supprimer required ; séparer pertinence du risque/intention de preuve de la technologie. Développeur : utiliser la demande et les critères approuvés, les fichiers réellement ciblés et uniquement des preuves techniques non ambiguës (extension propre à la technologie, technologie explicitement demandée ; jamais un fichier seulement voisin). Relecteur : utiliser le diff exact et les références réellement pertinentes ; ne pas déclencher sur une ligne de contexte hors changement. En cas de conflit ou d'incertitude, s'abstenir plutôt que deviner ; pas d'IA de classification, pas de nouveau moteur, pas de catalogue global. Ne pas élargir les mots-clés uniquement pour gagner sur les cas déjà exposés. Garder les fiches expérimentales off par défaut ; conserver seuils et évaluation indépendante, distinguer la couverture des cas prouvables de la pertinence fonctionnelle réelle. Si le seuil ou les protections restent non satisfaits, réduire explicitement le périmètre avec décision du mainteneur, pas un PASS forcé.

L0/L2/L6 : vérifier les boucles de correction/revue actuelles et leurs compteurs persistants avant d'ajouter quoi que ce soit. Après deux refus successifs sur le même mécanisme, arrêter les micro-corrections et imposer simplification ou blocage motivé ; ne pas relancer à cause d'une note mineure seule. Regrouper les preuves et tests de régression (dont les cas précédemment corrigés) avant le suivant. Vérifier le plafonnement de tentatives et du budget, la reprise après interruption, les oscillations de code et le travail non convergent dans des scénarios simulés ; aucun audit payé supplémentaire sur un arbre identique refusé, aucune livraison sans validation indépendante. Pour les audits du dépôt lui-même, appliquer la règle AGENTS.md et fournir diff/critères ciblés au contre-auditeur. Ne pas ajouter de deuxième boucle d'audit ni promettre un plafond exact de tokens lorsque le fournisseur ne le garantit pas.

## Lots de développement après L0

| Lot | Périmètre et critères |
|---|---|
| L1 — Baseline et métrologie | Comparer #20, #22 stabilisée, candidat V1.2.1 à mêmes critères/rôles/modèles/efforts/versions et environnement documenté. Exploiter sorties natives et stockage existants, sans second système de télémétrie. Mesurer par phase et rôle latence avant premier contenu utile, durée totale, silences, outils/commandes, tours internes observables, lectures/répétitions, CPU/RAM, entrée fraîche/cache lu/écrit/sortie/raisonnement, quotas observables, coûts des skills et contrôles, corrections et faux refus. Capturer signaux de retry/timeout/disconnexion réellement exposés, sans secrets ni transcript brut par défaut. UNKNOWN si absent. Tests de parsing, événements dupliqués/hors ordre, interruption et cohérence des agrégats. Mesurer la surcharge de la métrologie. |
| L2 — Qualité au premier passage | Reproduire Journal et autres défauts significatifs ; enrichir les jeux de recette avec flux non consommable, limites, cas normaux et négatifs proportionnés. Transformer les défauts récurrents en contrôles déterministes seulement quand justifiés et autorisés ; utiliser les critères, tests et skills existants. Vérifier que les refus sont justifiés et regroupés, que les corrections ne réintroduisent pas les constats antérieurs ; conserver la révision complète du changement et la preuve du SHA. Éviter la double relecture de code identique déjà refusé ; ne pas assouplir les protections pour baisser un compteur. |
| L3 — Contexte / coût Codex et Claude | Identifier chaque répétition démontrée : prompts, règles, dossier de diff, fichiers, sorties outils, feedback. Étudier l'effet de la consigne SIMPLE et des skills, et la proportionnalité aux tâches simples/complexes. Préférer les chemins exacts, bornes de sortie, recherches ciblées et contrôles déjà approuvés ; ne pas priver l'agent de règles, appelants, preuve ou contexte nécessaires. Pas de nouvelle IA de sélection, de mémoire générale, de budget arbitraire ou de second moteur. Comparer variante minimale à contrôle identique ; n'adopter que celles qui gardent la qualité. |
| L4 — Latence, erreurs et reprise | Séparer attente fournisseur, quota, préparation, outils, test, livraison. Simuler silence de flux, lenteur normale, timeout, processus interrompu, retry explicite, quota inconnu et retour tardif ; préserver réponses déjà payées, worktree, budget et état, reprise idempotente et verrou correct. Ne jamais prétendre qu'un silence signifie une panne ; ne pas tuer/relancer à l'aveugle ni compter des tâches abandonnées comme rapides. Examiner pipeline existant et preuve native manquante, rester désactivé si non prouvé. |
| L5 — Graphify et outils locaux | Établir le tableau complet avant/après #22 : version, périmètre, fichiers analysés/exclus/partiels, nœuds/arêtes et cache, extraction froide/chaude/incrémentale après changement, durée par requête/contrôle, CPU/RAM/disque, taille de sortie réellement transmise, précision/rappel des impacts et usages face à références vérifiées (Git/ast-grep/lectures), faux positifs/négatifs, coût de maintenance. Distinguer outils installés, activés et réellement utilisés par phase ; nombre d'appels et justification, économies de lectures/tokens et coût net si mesurables. Vérifier invalidation après modification, erreurs parseur, repli sûr ; aucune reconstruction à chaque lot si source inchangée. Graphify code-only local, pas de cloud, MCP, skill, hooks, index concurrent ou génération IA. Comparer avec/sans au même périmètre ; conserver facultatif si gain non probant. |
| L6 — Audit transverse et simplicité | Examiner les défauts hérités #15–#22 réellement pertinents et les risques nouveaux : sécurité, qualité, doublons, code mort, complexité, stats, quotas/facturation, scopes Git, interruptions, intégration skills et outils, configuration, docs. Réparer la racine des défauts reproductibles et supprimer une mécanique redondante plutôt qu'en ajouter. Ne pas refaire des travaux déjà prouvés ; pas de refonte hors périmètre. |
| L7 — Certification et livraison | Tests ciblés pendant les lots, suite locale complète Windows, compilation, lanceur, git diff --check, audit Codex indépendant du candidat exact et contre-audit uniquement pour défauts majeurs/critiques corrigés. Regrouper une CI finale Windows sur le SHA livré. Documenter résultats, limites et décisions de conservation/retrait ; actualiser l'index et la roadmap après intégration #22, sans écraser #21. Aucune fusion automatique. |

## Protocole et gates

- Commencer par exploiter preuves existantes, tests déterministes et simulation sans appel IA ; ne pas relancer 2,5 M tokens à l'aveugle. Avant toute recette réelle, préciser coût prévisionnel, plafonds d'appels/quotas, stop et budget, demander l'accord. Comparaison réelle à rôles/modèles/efforts identiques, tâches neuves et scénarios représentatifs simples et complexes, cas difficiles/corrections/reprises ; ordre alterné et répétitions justifiées si autorisées. Normaliser fenêtres et caches, rapporter variabilité et taille d'échantillon ; pas d'API payante ni dépense hors abonnement.
- Mesures par tâche tentée ET livrée correctement, temps total P50/P95/max quand échantillon suffisant, moyenne et valeurs aberrantes explicitement conservées ; montrer avec/sans outlier à titre diagnostique. Distinguer contrôles déterministes, audit, développement, attente et coût système. Compter aussi tâches non livrées, défauts échappés, refus légitimes et faux refus, premier passage, corrections, budget et quota. Ne jamais prendre un test vert comme preuve exhaustive.
- Référence cible héritée #20 : -20 % tokens totaux contre #19 à qualité égale, à vérifier sur la recette comparable ; gain propre V1.2.1 contre #22 stabilisée également isolé. Ne pas annoncer un gain avant mesure ni transformer l'objectif en contrainte qui force à couper la qualité. Aucune régression significative confirmée en qualité, coût ou durée ; si objectif non atteint ou preuve absente, indiquer PARTIEL/NOT_RUN/non certifié, expliquer et ne pas masquer.
- Toutes les protections et l'indépendance de revue maintenues ; 9,5/10 minimum, aucun axe sous 9, aucun majeur/critique ouvert, complexité 10/10 avec les preuves exigées par AGENTS.md. Aucun DONE, aucun PASS automatique. Le propriétaire décide de la fusion et du passage à V1.3.

## Suivi initial

L0–L7 : NON_DONE. Ce document est une préparation, pas un audit indépendant déjà exécuté ni une validation native. Ajouter au fil des travaux les résultats, contre-expertise, SHA exacts, tests et limites sans recopier l'historique.
