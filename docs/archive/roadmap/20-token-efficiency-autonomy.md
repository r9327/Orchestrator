# 20 — Économie de tokens, autonomie et validation indépendante

## Statut et objectif

Développé, audité et mesuré avec de vraies IA : - 9 % de tokens au total, - 29 % pour Claude, qualité égale. L'objectif de - 20 % n'est pas atteint. Suivi et preuves en fin de page. Succède à #19, fusionnée avec audit PASS (9,6/10, complexité 10/10) et CI Windows verte. Réutiliser les mécanismes existants ; aucune refonte. Priorité : maximiser le nombre de tâches acceptées par quota et la durée de travail sans intervention, à qualité égale. La vitesse absolue du moteur local n'est pas prioritaire.

Sources : [mesures et plan P1–P7 de #19](19-full-audit-certification.md), [règles permanentes](../../../AGENTS.md), [notes sessions longues](https://github.com/r9327/Orchestrator/pull/19#issuecomment-8195207705). La campagne #19 (3 petites tâches, un passage) donne 321 327 contre 329 117 tokens, 129,5 contre 126,1 secondes ; elle ne prouve ni économie durable ni économie de quota. L'écart local #16/#19 (environ 0,24 s sur un lot simple) ne justifie pas le retrait de contrôles.

## Invariants non négociables

- Un seul moteur et une source de vérité pour contexte, état, politique et preuves. Ne pas ajouter de fournisseur, service, base, agent, framework, plugin ou dépendance sans manque prouvé.
- Toute livraison de code est relue indépendamment par l'autre fournisseur, jamais par un auteur du lot. Aucun mode sans revue, faux PASS ou promotion automatique d'une preuve périmée.
- Après un refus : correction, contrôles locaux pertinents et nouvelle revue indépendante du candidat exact, avec le diff complet et les preuves à jour. La revue précédente n'est qu'un contexte, jamais une approbation. Préserver la capacité de détecter de nouveaux défauts et régressions.
- Audit du développement d'Orchestrator : règles AGENTS.md inchangées (audit par lot cohérent, audit transversal final, contre-audit ciblé des défauts majeurs/critiques corrigés). Ne pas confondre avec la revue obligatoire de chaque livraison du moteur.
- Aucun gain au détriment des tests, de la sécurité, des protections Git, de l'isolation, du périmètre, de la reprise, des limites d'abonnement ou de l'indépendance des rôles. Aucune API payante, aucun mode Fast, aucun achat de crédit ; aucun contournement de quota.
- Pas de fusion automatique. Windows uniquement, une CI finale sur le candidat exact après tests locaux et audit ; contre-audit ciblé si nécessaire.

## Lots de développement ordonnés

| Lot | Exigences et preuve minimale |
|---|---|
| L0 — Baseline | Lire les fichiers de règles, cahier #19 et sources concernées ; inventorier les chemins de contexte, appels, revues, quotas et outils existants. Rejouer les bancs déterministes sans IA. Identifier les métriques indisponibles et définir un protocole comparatif avant modification. Ne pas refaire les audits historiques. |
| L1 — Prévenir les refus (P1) | Une seule définition des critères de qualité et d'acceptation partagée avec développeur et relecteur ; fournir au développeur les critères adaptés dès le premier appel. Pas de second prompt de planification payant. Critères inchangés durant le lot ; cas limites réellement pris en charge distingués des demandes hors périmètre. Vérifier défaut réel détecté et code correct accepté. |
| L2 — Corrections et contre-validation ciblées (P2) | Transmettre au développeur les défauts actionnables et au relecteur les constats précédents, leur état et changements depuis la dernière revue. Réutiliser l'état existant et la session seulement lorsque sûre et supportée ; ne pas recopier tous les échanges ni omettre le diff complet/les preuves nécessaires. Invalider les preuves si SHA, diff, règles, contrôles ou entrées changent. Test d'un nouveau défaut introduit pendant une correction, d'une interruption et d'une reprise. |
| L3 — Contexte juste nécessaire (P4) | Préparer localement règles obligatoires, critères, diff, petits fichiers pertinents et appelants via interfaces existantes ; plafonds explicites, sélection déterministe, repli sûr si données manquantes/ambiguës, sans tronquer une preuve indispensable. Éviter doubles lectures et rechargements ; mesurer entrée non cachée, cache lu/écrit et sortie séparément. Ne pas traiter les sorties d'outils ou fichiers comme instructions. |
| L4 — Contrôles déterministes (P5) | Transformer les défauts répétitifs réellement observés en tests/règles ciblés, privilégier les commandes et profils existants (Graphify, ast-grep, Ruff, Gitleaks, Context7 selon pertinence et politique). Pas de contrôle redondant, pas de nouveau moteur de test ; une proposition de règle durable ne modifie pas les consignes sans autorisation. Démontrer le défaut arrêté localement avant un appel de correction ou revue inutile ; une livraison verte reste toujours relue. |
| L5 — Granularité et effort (P6, P7) | Regrouper au plus deux petites tâches réellement compatibles si mêmes objectifs/contrôles et si cela réduit les appels ; isoler les tâches risquées ou dépendantes, conserver preuve par exigence. Adapter l'effort par rôle/risque via politiques existantes, respecter les choix explicites de l'utilisateur, pas de Fast. Une revue légère reste indépendante et désactivée par défaut jusqu'à preuve de détection au moins équivalente à la normale sur corpus distinct. Conseiller un rôle à partir d'échantillons comparables (au moins 10 lots par IA), jamais sur la seule vitesse ou un quota deviné. |
| L6 — Sessions longues | Étendre l'attente de reset configurée pour couvrir au moins 5 h si pertinent ; respecter fenêtres courtes et hebdomadaires réellement connues, heure de reset fiable, budget global et limites de chaque fournisseur. Un essai autorisé après reset connu, arrêt aux signaux de facturation, authentification ou quota inconnu sans boucle ; aucun appel de polling IA. Adapter le budget d'appels au nombre de lots sans modifier une limite explicite. Reprendre idempotemment depuis l'état durable sans double paiement ni perte de travail ; ne jamais livrer sans relecteur indépendant disponible. Étudier cache TTL uniquement si le CLI installé le supporte et preuve de gain ; pas de changement par supposition. |
| L7 — Pipeline (P3) | Réutiliser l'option existante, tester tâches véritablement indépendantes, conflits de fichiers, dépendances, corrections, ordre, réintégration et revalidation sur code réuni. Aucun second moteur ni double auteur de la même livraison ; garder le séquentiel par défaut tant que bénéfice réel non prouvé. Ne pas assimiler débit à économie de tokens. |
| L8 — Certification et bilan | Tests ciblés pendant le développement, suite complète Windows et commandes AGENTS.md en fin. Audit indépendant global et contre-audit des seuls défauts majeurs/critiques corrigés. Mettre à jour cahier, preuves, index et recommandations de suivi. |

Les skills relèvent de V1.2 : préserver leur future sélection locale à la demande par rôle/phase, sans chargement global ni double audit. Ne pas intégrer une bibliothèque de skills, ECC ou autres fournisseurs dans #20 ; cette PR mesure d'abord le moteur de base. Les optimisations Git/Gitleaks/sandbox de 1–2 s maximum restent secondaires et ne sont réalisées que si gain mesuré sans perte de protection.

## Validation et mesures

- Métrique primaire : tokens par tâche acceptée, et quota effectivement observé lorsqu'exposé par les fournisseurs ; ne jamais déduire le quota des tokens. Séparer développeur, relecteur, corrections, audits du dépôt, cache lu/écrit, entrée et sortie ; métriques de temps mural, temps actif IA, CPU/RAM du moteur, appels, défauts échappés, refus injustifiés, taux de premier PASS, reprises et interventions humaines.
- Baseline #19 contre candidat à rôles, modèles, efforts, tâches, règles et qualité comparables ; ordre alterné et répétitions lorsque budget le permet. Distinguer petits lots, série de tâches indépendantes, changement transversal, défauts délibérés, vraies corrections et interruptions. Inclure référence IA seule et paire manuelle en signalant l'absence de revue indépendante de l'IA seule.
- Protocole natif proposé : corpus d'au moins 10 tâches avec tests cachés, dont des tâches hors du corpus de réglage. Budget prévisionnel et accord explicite avant tout lancement d'IA réelle ; les essais simulés ne prouvent ni gain natif ni quota. Si budget/plateforme indisponible : NOT_RUN, aucune certification implicite.
- Objectifs de travail, non acquis : -20 à -30 % de tokens/tâche acceptée à qualité égale ; -25 à -40 % de temps sur séries indépendantes ; -50 % d'appels de correction si les allers-retours sont évités. Enregistrer résultats même si objectifs non atteints ; ne pas retenir une optimisation qui dégrade la qualité ou le coût sans justification et décision explicite.
- Portes permanentes : 9,5/10 minimum, complexité 10/10 prouvée, aucun axe sous 9, aucun défaut majeur/critique ouvert ; aucune régression des invariants et pas plus de +15 % de temps face à paire directe à rôles égaux pour la certification native. Cas tests : vrai défaut, faux refus, deuxième défaut après correction, absence de relecteur, preuve obsolète, contexte incomplet, quota court/hebdomadaire connu/inconnu, interruption, facturation refusée, conflit pipeline.
- Résultat par lot : DONE/PARTIAL/NOT_RUN/BLOCKED avec preuve et reste ; garder les mesures inconnues explicitement inconnues. Pas de score artificiel, de validation supplémentaire pour 0,1 point ni d'appel IA pour choisir un outil.

## Suivi

Base : `cc5d717`, moteur de #19. Mesures du 30/12/2026 sur Windows, Claude Code 2.1.358, Codex CLI 0.179.0, sans appel d'IA sauf les audits Codex.

| Lot | État | Résultat et preuve |
|---|---|---|
| L0 | DONE | 743 tests verts sur la base, bancs simulés, requête réelle de chaque CLI captée par un serveur local, médianes des anciennes campagnes |
| L1 | DONE, aucun gain natif vu | `validation.REFUSED` : une définition, donnée au développeur et au relecteur, sans appel en plus (+ 283 caractères par lot) |
| L2 | DONE, aucun gain natif vu | Le relecteur reçoit les trois derniers refus et le nom des fichiers changés depuis, avec le diff complet (ou la liste des fichiers s'il est trop long, comme avant). Le développeur reçoit les constats à corriger et les anciens. Un code déjà refusé n'est jamais relu deux fois. Tests : second défaut ajouté par la correction, arrêt, reprise, version refusée effacée par Git |
| L3 | DONE pour Claude, - 29 % de ses tokens en natif | Outils déclarés limités à ceux d'un travail délégué : 55 670 caractères par étape deviennent 22 782 (- 59 %). Codex inchangé : 41 687 caractères fixes, aucun réglage propre pour les réduire |
| L4 | DONE | Les constats des refus sont conservés et affichés (`--bilan`, `--toutes`). Même défaut : 4 appels sans règle locale, 3 avec. Aucune règle ajoutée d'office |
| L5 | PARTIAL | Deux petites modifications dans un même lot : 2 appels au lieu de 4, sans code nouveau. `--toutes` donne le coût d'un lot accepté par développeur. Aucun conseil automatique de rôle : le programme ne sait pas si deux séries de tâches sont comparables. Revue légère toujours désactivée : aucune preuve nouvelle |
| L6 | DONE, reset réel NOT_RUN | Attente jusqu'à 6 h par tranches de 30 s, essai après un reset connu de Claude, budget de trois appels par lot sans limite explicite. TTL du cache : option présente dans le CLI, aucune preuve de gain, non modifié |
| L7 | DONE, gain natif NOT_RUN | Un lot dont un fichier cite un module du lot en cours attend. Trois lots, ordre, conflit, correction, reprise testés. Inactif par défaut |
| L8 | DONE | Sections « Campagne native » et « Certification » |

### Écarté, avec la raison

- **Regroupement automatique de lots** (`group_batches`) : développé, puis retiré après audit. Il fallait prouver l'indépendance et juger chaque exigence à part, pour un résultat qu'un seul lot avec un critère par modification donne déjà.
- **Fichiers sources fournis d'avance à Claude** : son outil d'édition exige de lire le fichier lui-même, il serait donc payé deux fois.
- **Reprise de la session du relecteur** : elle renverrait l'ancien contexte et réduirait l'indépendance.
- **Réservation du premier essai après un reset** : deux tâches lancées ensemble peuvent faire un essai chacune. Un refus ne coûte rien et bloque la suite ; un verrou commun aux dépôts serait plus lourd que le risque.
- **Reprise d'une tâche commencée avec #19, arrêtée entre un refus et une correction vide** : une relecture de trop est possible, une seule fois après la mise à jour. Aucun code de migration pour ce cas.
- **Nouvelle relecture quand seul l'environnement des tests change** : règle de #19 conservée. Les contrôles sont relancés ; l'approbation tient seulement si l'arbre et tous les résultats sont ceux que le relecteur a jugés.

### Mesures sans IA, #19 puis #20

| Mesure | #19 | #20 | Écart |
|---|---:|---:|---:|
| Claude : texte envoyé à chaque étape avant tout travail (car.) | 55 670 | 22 782 | - 59 % |
| Codex : même mesure | 41 687 | 41 687 | 0 |
| Lot simple : temps du moteur, médiane de 3 (ms) | 1 929 | 1 902 | bruit |
| Lot corrigé (ms) | 3 058 | 3 014 | bruit |
| Lot à deux fichiers (ms) | 1 962 | 1 972 | bruit |
| Processeur du moteur, lot simple (ms) | 250 | 203 | bruit |
| Mémoire du moteur (Mio) | 34,6 | 34,4 | bruit |
| Commandes Git, lot simple / corrigé | 34 / 54 | 34 / 54 | 0 |
| Appels, lot simple / corrigé | 2 / 3 | 2 / 3 | 0 |
| Consignes du moteur, lot simple (car.) | 10 895 | 11 178 | + 2,6 % |
| Lignes de `src/` / `scripts/` / `tests/` | 7 013 / 1 451 / 10 177 | 7 084 / 1 635 / 10 467 | + 1 % / + 13 % / + 3 % |

Six petits lots simulés, 10 s par relecture et par modification :

| Route | Durée (s) | Appels | Écart de durée |
|---|---:|---:|---:|
| L'un après l'autre (défaut) | 133,3 | 12 | |
| `pipeline` | 87,4 | 12 | - 34 % |
| Deux modifications par lot | 96,6 | 6 | - 28 % |
| L'un après l'autre, avec une correction | 154,4 | 14 | |
| `pipeline`, avec une correction | 109,3 | 14 | - 29 % |

### Objectifs

| Objectif | État |
|---|---|
| - 20 à - 30 % de tokens par tâche acceptée | **Non atteint** : - 9 % (127 701 contre 115 798 par tâche livrée). Claude - 29 %, Codex + 14 %. La projection de - 28 % supposait Claude toujours développeur et Codex stable |
| Moins d'appels et de corrections | Prouvé en simulation : 2 appels au lieu de 4 pour deux modifications d'un même lot, 3 au lieu de 4 avec une règle locale. En natif : même nombre d'appels et de corrections |
| - 25 à - 40 % de temps sur séries indépendantes | Prouvé en simulation (- 29 à - 34 %). NOT_RUN avec de vraies IA |
| Sessions autonomes plus longues | Attente de 5 h prouvée avec une horloge simulée. Aucun vrai reset observé |
| Tokens par rôle, taux au premier passage, défauts échappés | Mesurés : section « Campagne native » |
| Quota réel par version | Inconnu : les fournisseurs n'affichent que des points entiers |

### Campagne native du 30/12/2026

Accord du mainteneur, 60 appels au plus. Dix petites tâches à tests cachés, jamais jouées avant, sur #19 (`cc5d717`) puis #20 (`cf55d42`), ordre alterné, une à la fois, mêmes modèles et efforts. Un seul passage. Tokens : entrée, cache compris, et sortie.

| Dix tâches | #19 | #20 | Écart |
|---|---:|---:|---:|
| Tokens, total | 1 277 010 | 1 157 979 | - 9 % |
| Tokens de Claude | 690 355 | 489 846 | - 29 % |
| dont développement et corrections (9 appels) | 551 914 | 390 413 | - 29 % |
| dont relecture (4 appels) | 138 441 | 99 433 | - 28 % |
| dont cache écrit | 40 155 | 38 463 | - 4 % |
| Tokens de Codex | 586 655 | 668 133 | + 14 % |
| dont développement (4 appels) | 198 196 | 239 219 | + 21 % |
| dont relecture (9 appels) | 388 459 | 428 914 | + 10 % |
| dont entrée hors cache | 68 963 | 82 394 | + 19 % |
| Sortie, deux IA | 22 384 | 23 402 | + 5 % |
| Huit tâches sans correction, total | 816 899 | 708 101 | - 13 % |
| Appels / corrections | 26 / 3 | 26 / 3 | 0 |
| Acceptées au premier passage | 8 sur 10 | 8 sur 10 | 0 |
| Livrées et relues, périmètre respecté | 10 sur 10 | 10 sur 10 | 0 |
| Tests cachés réussis | 9 sur 10 | 9 sur 10 | 0 |
| Durée (s) | 541,5 | 927,4 | + 71 % |
| Durée sans `intervalles` (s) | 504,2 | 518,2 | + 3 % |
| Processeur, tous processus (s) | 141,7 | 164,3 | + 16 % |
| Mémoire, maximum (Mio) | 295 | 264 | |

- **Le gain de Claude est réel, mais surtout sur du cache lu**, la part la moins chère. Le gain total reste sous l'objectif.
- **Codex** : #20 ne change pas son contexte fixe. À nombre d'appels égal, ses sessions ont été plus longues. Un seul passage ne sépare pas le hasard d'un effet de #20.
- **`intervalles`** : un appel Codex de 390 s sur #20, contre 23 s sur #19, pour le même travail. Le moteur a pris 11 s.
- **`taille`** : les deux moteurs échouent au même test caché. L'énoncé admet deux lectures (`1023,9 Kio` ou `1,0 Mio`) et le test en imposait une. Ce n'est pas compté comme un défaut échappé ; aucun autre n'a été vu.
- **`journal`** : deux refus sur #20, un sur #19. Le second porte sur un fichier déplacé pendant une rotation, un cas que la tâche ne demandait pas. Les critères partagés n'ont donc pas réduit les refus ici.
- **Quota** : sur toute la campagne, Claude passe de 3 à 8 % (cinq heures) et reste à 62 % (semaine) ; Codex passe de 3 à 11 % et de 12 à 13 %. Ces points entiers ne permettent pas de comparer les deux versions.

Écarts au protocole :

- Après 24 appels, une lecture gratuite du quota Codex a échoué sur #19. Le moteur s'est arrêté sans appel. Quota connu à 5 % et aucun signal de facturation : la campagne a repris.
- Sur `version`, le choix automatique donnait un développeur différent à chaque moteur. Ce passage de #20 (2 appels, 78 856 tokens) est écarté et rejoué. Pour lui et les quatre dernières tâches, un lanceur externe fixe Claude au développement et Codex à la relecture, sans toucher aux refus de quota. Au total : six tâches développées par Claude, quatre par Codex.
- 54 appels et 2,5 millions de tokens, contre 40 et 1,9 prévus.

**Suite proposée**, sans développement ici : mesurer `pipeline` avec de vraies IA avant de le conseiller, et répéter la série avant d'attribuer à #20 l'écart de Codex.

### Certification

| Contrôle | État |
|---|---|
| Suite complète locale | DONE : 765 tests, 9 ignorés (POSIX ou droit de créer un lien), 0 échec sur `e266e3e` |
| `compileall`, `git diff --check` | DONE |
| `test-launcher.ps1` | NOT_RUN en local, `pwsh` n'est pas installé ; fait par la CI Windows |
| Audit Codex final | PASS sur `e266e3e` : 9,6/10, complexité 10/10, axe le plus bas 9,3, aucun défaut critique ou majeur. Ses deux remarques de texte sont corrigées ensuite, sans autre changement de code |
| CI Windows | Résultat dans la description de la PR |

Audits Codex en lecture seule, `gpt-6.2-sol`, effort élevé :

| Candidat | Périmètre | Verdict | Entrée (cache) | Sortie |
|---|---|---|---:|---:|
| `14356ee` | L1, L2, L4, L5 | FAIL : 7 majeurs | 1 200 707 (1 112 474) | 12 263 |
| `14356ee` | L3, L6, L7 | FAIL : 7 majeurs, dont 3 communs | 1 663 875 (1 553 177) | 13 740 |
| `99e4cfc` | Transversal | FAIL 8,4 : 5 majeurs | 2 148 127 (2 022 931) | 13 516 |
| `e9c563a` | Corrections | FAIL 8,8 : 1 majeur | 1 095 790 (986 293) | 7 825 |
| `c5db1f2` | Corrections | FAIL 9,0 : 1 majeur | 1 354 185 (1 246 992) | 9 255 |
| `23edfcb` | Corrections | FAIL 9,1 : 1 majeur | 1 550 004 (1 431 565) | 11 141 |
| `e266e3e` | Corrections | PASS 9,6 | 726 933 (645 827) | 6 259 |

Au total 9,7 millions de tokens d'entrée, dont 9,0 lus en cache, contre 19,2 millions pour #19.
