# 19 — Audit intégral, optimisation maximale et certification d'Orchestrator

Mission donnée par le mainteneur le 29/12/2026. #18 a été une consolidation fonctionnelle ; #19 audite, simplifie, mesure et certifie l'ensemble du dépôt. Les preuves valables de #17 et #18 sont réutilisées. Les seuils et la méthode d'audit permanents sont dans [AGENTS.md](../../../AGENTS.md), leur seule source.

## Exigences

| # | Exigence | Preuve attendue |
|---|---|---|
| E1 | Inventaire et audit de chaque fichier suivi | Tableau « Couverture » |
| E2 | Chaque outil étudié : installation, branchement, déclenchement, usage réel, repli, statut | Tableau « Outils » |
| E3 | Cause des nombreux contre-audits de #17 et #18 trouvée et corrigée | Section « Surconsommation » |
| E4 | Optimisation mesurée : temps, CPU, RAM, contexte, tokens, appels | Section « Mesures », avant et après |
| E5 | Tests complets, y compris outils absents ou en échec, reprise, concurrence | Suite, essais en situation |
| E6 | Comparatif à qualité et périmètre égaux : une IA, deux IA à la main, Orchestrator | Campagne native autorisée |
| E7 | Porte historique : 15 % de durée au plus par rapport à la paire directe, à rôles égaux | Campagne native autorisée |
| E8 | Global d'au moins 9,5, complexité 10/10, aucun axe sous 9 | Grille finale, audit transversal Codex |
| E9 | Règles permanentes de non-régression | AGENTS.md |

La fusion exige E1 à E9, un PASS Codex final et une CI Windows verte sur le candidat exact. Un critère sans preuve reste NOT_RUN : il ne se compense pas.

Décision du mainteneur du 30/12/2026 : les comparaisons avec les anciennes versions, et avec et sans outils, ne bloquent plus la fusion. Elles restent des mesures à faire, sans résultat à ce jour : aucun gain ne peut en être annoncé.

## Budget et autorisations

Aucune API payante ni dépense hors abonnement. Les campagnes E6 et E7 appellent de vraies IA : le mainteneur donne son accord. Depuis le 30/12/2026, à sa demande, `essai_reel.py` ne pose plus de question : il suppose les réglages de facturation déjà vérifiés dans les deux comptes. Le moteur refuse toujours une clé API et un crédit Codex visible, mais ne peut pas lire le réglage de Claude avant un appel.

## Surconsommation : cause et correction

Relevé des 62 premiers audits Codex de #18 qui ont donné un décompte (les cinq derniers, de clôture, ajoutent 3,8 M en entrée, dont 3,4 M en cache) : 36,6 M de tokens en entrée, dont 33,2 M en cache, et 381 000 en sortie.

| Lot | Audits | Entrée | Part |
|---|---|---|---|
| L01, recherche des usages | 42 | 20,3 M | 55 % |
| Transversal | 2 | 6,6 M | 18 % |
| L00 | 7 | 3,4 M | 9 % |
| Les autres | 11 | 6,4 M | 17 % |

- **Cause principale** : un mécanisme trop ambitieux. La recherche des usages suivait les noms importés ou réexportés dans les fichiers Python et JavaScript. Chaque correction ouvrait un autre cas limite.
- **Causes secondaires** : une note à atteindre par lot, et la relecture du cahier entier à chaque audit. L'auditeur ouvrait 100 000 à 180 000 caractères par lot, 850 000 pour l'audit transversal.
- **Correction** : le suivi des noms est retiré, le relecteur est prévenu qu'un nom change. Les règles d'audit d'AGENTS.md fixent un audit par lot, un contre-audit pour les seuls défauts majeurs, et la simplification d'un mécanisme qui échoue deux fois de suite.

## Défauts et simplifications

| Constat | Décision |
|---|---|
| Suivi des noms à travers les modules : partie la plus complexe du moteur (`search_uses`, complexité 60) | Retiré. Un nom changé est annoncé, pas suivi |
| `validation.py` mêlait règles, contrôles et recherches de texte | Recherches dans `search.py`, sans lien avec les règles |
| Une réponse payée non lue était rapprochée des entrées des tests, avec un nouveau cas limite à chaque audit | Retiré dans #18 : elle est abandonnée quand les tests repartent |
| Même lecture de la base écrite quatre fois dans `quota_state.py` | `store.select` |
| `config.json` lu et contrôlé par deux codes différents | `settings.user_file` |
| Imports inutilisés dans `capabilities.py`, `engine.py`, `validation.py` | Retirés |
| `engine.cleanup_task` : aucun appel interne | Gardé : fonction documentée pour les hôtes |
| 13 appels à `git status` par lot | Gardés : chacun protège une décision. Quatre se suivent de près, soit 0,18 s au plus |
| Contrôle du bac à sable de Codex : 1,3 s avant un appel | Gardé : il évite un appel payé pour rien. Le lancer en avance demanderait un fil de plus pour environ 2 % d'un lot |
| `SECURITY.md`, modèles d'issue et `plugin.json` renvoyaient au dépôt amont, dont un forum absent ici | Corrigé. Le signalement privé de GitHub est désactivé sur ce dépôt : à activer par le mainteneur |
| `docs/README.md` gardait le catalogue d'avant essais, en double avec le cahier #18 | Retiré, lien vers les résultats |
| `site/`, `.impeccable/`, `PRODUCT.md`, `DESIGN.md` décrivent le pont amont, pas le moteur. `PRODUCT.md` contredit AGENTS.md sur la langue des commentaires | Suppression proposée au mainteneur, non faite |

### Trouvés par les audits de Codex

Chaque correction a un test qui échoue sans elle. Les défauts déjà présents dans #18 y ont aussi été corrigés.

| Défaut | Correction |
|---|---|
| Une reprise refusée, car la politique avait changé, adoptait d'abord le lot écrit en avance et rendait la tâche inutilisable | L'identité est vérifiée une fois, avant toute adoption |
| Une latence mesurée était prise pour une simple durée : l'approbation couvrait un résultat jamais relu | Toute la sortie compte. Le tri des durées, qui avait échoué trois fois, est retiré |
| Un appel Claude terminé malgré un signal d'usage payant gardait sa réponse | L'appel échoue, le motif est gardé |
| Le relecteur pouvait recevoir un secret qu'un contrôle avait affiché | Les valeurs secrètes exactes de l'environnement sont masquées |
| Un graphe d'une autre forme arrêtait la relecture | La recherche de texte suffit |
| Une livraison en plusieurs lots s'arrêtait à la publication, tous les appels payés, sauf si la politique nommait `head_sha`. Trouvé en écrivant un test manquant | Le moteur n'accepte qu'un départ : `head_sha`, sinon le parent du premier lot |
| L'essai réel pouvait réutiliser le résultat d'une autre version, ou annoncer une coupure qui n'avait pas eu lieu | Empreinte de version, coupure vérifiée |
| Les mesures avaient des pas de 16 ms sous Python 3.12 pour Windows | Horloge précise |
| `config.json` lu deux fois au démarrage, recherche refaite puis écartée à chaque reprise | Une seule lecture, aucune recherche |

Refusés, avec motif : deux constats qui ne diffèrent que par un octet non UTF-8 ; un script de sous-dossier dont la première ligne choisit un autre Python (limite écrite dans le guide) ; un secret déjà imprimé dont la variable disparaît avant la reprise ; une valeur secrète de moins de huit caractères.

## Couverture

| Ensemble | État |
|---|---|
| `src/` (20 modules Python), `scripts/`, `Orchestrator.ps1`, CI, manifestes | Lus en entier |
| Guides, README, sécurité, contribution, skill | Lus en entier |
| `tests/` | 39 fichiers, 10 124 lignes, lus en entier par Codex. Trois preuves manquantes ajoutées, un doublon retiré |
| `site/`, `.impeccable/`, automatisations amont, archives | Vérifiés : liens, usages, contradictions |
| Liens et ancres de tous les documents | Aucun lien mort |

## Outils

Lots entiers, moteur réel, outils réels, IA simulées, le 29/12/2026. Les outils non retenus et leurs motifs restent dans [le cahier #18](18-local-tools-context.md#décision-par-outil).

| Outil | Déclenchement | Essai en situation | Statut |
|---|---|---|---|
| ast-grep 0.51.4 | Automatique, avant la relecture | Présent : lancé une fois. Désactivé ou remplacé par un programme cassé : lot livré par le repli, échec compté dans le bilan | Conforme |
| Gitleaks 8.30.1 | Automatique, avant les contrôles et la relecture | Faux jeton GitHub : lot renvoyé au développeur avec la règle et la ligne, jeton absent de toutes les demandes, puis livré. En panne, ou demandé mais absent : lot arrêté | Conforme |
| Context7 | Seulement si la politique le demande | Extrait remis au développeur, pas au relecteur. Réponse prise dans le cache local | Conforme ; gain sur une vraie tâche non testé |
| Graphify 0.9.72 | Contrôle de la politique | Dépôt avec du code : lot livré. Dépôt sans code : le contrôle échoue et le dit | Conforme, facultatif |
| Ruff 0.17.6 | Contrôle de la politique | Lancé, lot livré | Conforme, facultatif |
| Outil facultatif absent | - | NOT_RUN, lot livré | Conforme |

Claude et Codex ne lancent pas ces outils eux-mêmes : le moteur les lance et leur donne le résultat. Aucun outil retenu n'est installé sans être utilisé.

Appelants réels nommés au relecteur, calculés à part avec l'AST Python sur 20 changements : 131 sur 131 avec ast-grep, avant et après la simplification ; 17 sur 131 sans lui.

### Essais de charge et de panne

`python scripts/stress_tools.py` lance les vrais programmes sur des dépôts jetables, sans IA ni réseau. Le 29/12/2026, sur `ede5f3f` : 31 cas, 0 échec.

| Essai | Résultat | Temps |
|---|---|---|
| ast-grep, 80 fichiers et 4 000 fonctions | Toutes trouvées | 0,13 s |
| ast-grep, 81 fichiers, ou réponse trop longue | Repli sur la recherche de texte | 0,03 s et 0,53 s |
| Gitleaks, 500 faux jetons dans 500 fichiers | 500 trouvés, au bon fichier et à la bonne ligne | 2,8 s, commit compris |
| Gitleaks, 1 000 fichiers propres, puis 100 000 fonctions dans un fichier | Aucune fausse alerte | 3,0 s et 2,2 s, commit compris |
| Programme qui plante, se bloque, répond n'importe quoi, rien, ou 5 Mo | ast-grep : repli. Gitleaks : refus, jamais « aucun secret » | Délai du cas bloqué respecté |
| Les deux outils, huit fois chacun en même temps | 16 bonnes réponses sur 16 | 0,8 s |
| Gitleaks, 50 fois, quatre à la fois | 50 sur 50, aucun dossier temporaire laissé | 7,2 s |
| Context7 simulé : muet, refusé, réponse énorme | Travail poursuivi, texte borné | Délai respecté |
| Ruff et Graphify sur ce dépôt entier | PASS | 0,2 s et 8,2 s |

Scénario construit : une fonction modifiée, 10 vrais utilisateurs parmi 60 fichiers qui importent son module. Avec ast-grep, le relecteur reçoit les 10 ; sans lui, une liste des 60.

Ce banc a trouvé deux tests laissés en double par une fusion, dont une copie ne tournait pas. Corrigé.

## Mesures

Sans IA, sur le même PC. Le dossier du relecteur est recalculé sur 20 anciens changements du dépôt.

| Mesure | #18 (`2c7caab`) | #19 |
|---|---|---|
| Dossier du relecteur, avec ast-grep | 11 212 caractères | 11 001 |
| Préparation, médiane | 385 ms | 363 ms |
| Dossier sans ast-grep | - | 16 293 caractères |

ast-grep réduit donc ce dossier de 32 %. Ce sont des caractères, pas un gain de quota prouvé.

Cinq versions du moteur, IA simulées, sans outils. Médianes de trois ou quatre passages alternés, étendue entre parenthèses.

| Mesure | #15 | #16 | #17 | #18 | #19 |
|---|---|---|---|---|---|
| Lot simple, ms | 2 504 (2 503-2 508) | 1 912 (1 912-1 933) | 2 142 (2 108-2 232) | 2 138 (2 098-2 497) | 2 148 (2 103-2 299) |
| Lot avec correction, ms | 3 254 (3 252-3 323) | 2 908 (2 846-2 927) | 3 292 (3 263-3 339) | 3 342 (3 309-3 358) | 3 414 (3 314-3 466) |
| Texte envoyé, lot simple | 19 120 | 10 293 | 10 293 | 10 562 | 10 562 |
| Mémoire au plus, lot simple, Mio | 36,3 | 34,7 | 34,5 | 33,8 | 34,2 |

#19 ne va donc pas plus vite que #18 et n'est pas plus lent : les étendues se recouvrent. Son gain est dans la taille et la simplicité du code. #16 reste le plus rapide, car il garde moins de preuves.

Coût des outils sur un lot simulé (`scripts/benchmark.py --bounded`, avec et sans `--tools`), médianes de trois passages alternés :

| Lot | Sans outils, ms | Avec outils, ms | Écart |
|---|---|---|---|
| Simple | 2 126 (2 123-2 310) | 2 688 (2 669-2 694) | + 0,56 s |
| Deux fichiers | 2 196 (2 188-2 231) | 2 741 (2 732-2 798) | + 0,55 s |
| Avec correction | 3 374 (3 372-3 389) | 4 415 (4 388-4 544) | + 1,04 s |

L'écart vient surtout de Gitleaks, dont le programme met 0,37 s à répondre même pour une ligne. Appels, texte envoyé et mémoire sont identiques : ces lots sont trop petits pour qu'ast-grep y gagne quelque chose. Son gain n'apparaît que sur un vrai dépôt (32 % de caractères en moins, ci-dessus).

L'essentiel du reste est Git : 36 commandes de 45 ms environ. Git coûte autant lancé seul : le moteur n'ajoute rien.

## Campagne native du 30/12/2026

Vraies IA, lots de `essai_reel.py`. Moteur de `dffb1b3`, sauf la campagne finale. Tokens : entrée, cache compris, et sortie. Ils ne mesurent pas le quota.

Une IA seule, lot 3, tests cachés réussis, sans relecture : Claude 15,8 s et 107 329 tokens, Codex 57,5 s et 129 407 tokens. Au même essai, un défaut volontaire a été trouvé par la relecture à effort bas, puis corrigé.

Premier passage à rôles, modèles et efforts égaux, Orchestrator d'abord, puis la paire à la main :

| Lot | Orchestrator | Paire à la main |
|---|---|---|
| 1 | **Non livré**, 163,7 s, 6 appels, 317 949 tokens | Livré, 88,0 s, 4 appels, 163 280 tokens |
| 2 | Livré, 38,8 s, 67 495 tokens | Livré, 54,4 s, 123 653 tokens |
| 3 | Livré, 45,9 s, 81 123 tokens | Livré, 51,7 s, 113 429 tokens |

Lot 1 rejoué dans l'autre ordre : Orchestrator 149,9 s et 6 appels, paire 91,1 s et 4 appels. Les trois lots livrés donnent alors 234,6 s contre 197,2 s, soit + 19 % : **E7 échouait**.

**Cause.** Le relecteur (Codex) refusait un arrondi juste pour des réglages du calcul décimal ou des valeurs extrêmes que la tâche ne demandait pas, comme un taux écrit `0E-1000000000`. La paire à la main avait les mêmes refus. Codex a jugé ce défaut majeur.

**Correction** (`2ae9b13`). La consigne demande maintenant de nommer ce qui est enfreint et de montrer un usage pris en charge qui le casse. Les réglages inhabituels et les valeurs construites pour atteindre une limite technique vont dans les observations. Une première formulation plus courte n'avait pas suffi. Contrôle sur le lot 1, une relecture par cas : version juste acceptée 3 fois sur 3, vrai défaut d'arrondi (calcul en `float`) refusé 2 fois sur 2.

**Campagne finale**, moteur de `2ae9b13`, un passage, ordre alterné. Claude développe et Codex relit partout, 2 appels par lot, aucun refus, tests cachés réussis partout.

| Lot | Paire à la main | Orchestrator |
|---|---|---|
| 1 | 45,2 s, 101 717 tokens | 37,3 s, 90 307 tokens |
| 2 | 42,7 s, 101 686 tokens | 50,1 s, 103 448 tokens |
| 3 | 38,2 s, 125 714 tokens | 42,1 s, 127 572 tokens |
| Total | 126,1 s, 329 117 tokens | 129,5 s, 321 327 tokens |

- **E7** : + 2,7 % de durée au total, pour 15 % permis. Le lot 2 seul est à + 17 %.
- **Coût à qualité égale** : mêmes livraisons, mêmes appels, tokens équivalents (- 2 %). Hors IA, Orchestrator prend 2 à 4 s de plus par lot. En échange : copie de travail isolée, périmètre contrôlé, preuves et reprise après coupure.
- **Limites** : trois petites tâches, un seul passage. Aucune économie de tokens ou de quota n'est prouvée. La consigne a été réglée sur le lot 1 : les lots 2 et 3 n'ont pas servi au réglage.

## Lot séparé : performance (plan, rien n'est développé)

Demandé par le mainteneur le 29/12/2026. Ce lot tire les conséquences des mesures ci-dessus. Les gains sont des **estimations**, à prouver avec de vraies IA avant toute annonce.

### Ce que disent les résultats

Campagne de #17 avec de vraies IA (un passage, [détail](17-code-quality-foundations.md)) :

| Lot | Paire à la main | Orchestrator | Remarque |
|---|---|---|---|
| 1 | 63,9 s, 161 049 tokens | 84,9 s, 212 438 tokens | Mêmes rôles, 4 appels chacun |
| 2 | 38,0 s, 181 596 tokens | 32,0 s, 74 240 tokens | Développeur différent |
| 3 | 31,4 s, 126 578 tokens | 36,0 s, 55 200 tokens | Développeur différent |
| Total | 133,3 s, 469 223 tokens | 152,9 s, 341 878 tokens | + 15 % de temps, - 27 % de tokens, non comparable à rôles égaux |

1. **Le temps est dans les IA, pas dans le moteur.** Le travail local prend 2 à 3 s par lot, sur 32 à 85 s. Accélérer Python ou Git ne peut pas donner un gain visible.
2. **Une correction double le prix d'un lot** : le lot 1 a demandé 4 appels au lieu de 2.
3. **Le surcoût en tokens est surtout du contexte relu** : au lot 1, 46 624 des 51 389 tokens en plus sont du cache, renvoyé à chaque étape de l'IA.
4. **Une seule petite tâche est le pire cas** : Claude seul la finit en 17 à 19 s, sans relecture. L'intérêt d'Orchestrator est ailleurs : série de tâches, défauts arrêtés, reprise, travail sans surveillance.
5. **Les outils coûtent environ 0,55 s par lot** et réduisent de 32 % le dossier du relecteur sur l'historique du dépôt. Aucun gain de quota n'est prouvé.

### Travail en parallèle : ce que l'option existante permet déjà

Pour *n* tâches indépendantes, avec les mêmes appels et les mêmes contrôles :

| Route | Attentes d'IA successives | 2 tâches | 10 tâches |
|---|---|---|---|
| L'une après l'autre (défaut) | 2n | 4 | 20 |
| `pipeline`, déjà dans le moteur, désactivé par défaut | n + 1 | 3 | 11 |
| Les deux IA codent en même temps, puis relecture croisée | n | 2 | 10 |

Mesuré avec des IA simulées, un seul passage, machine occupée pour les lignes à 2 s :

| Essai | L'une après l'autre | `pipeline` | Écart |
|---|---|---|---|
| 2 tâches, appels de 2 s | 24,3 s | 25,8 s | + 6 % |
| 2 tâches, appels de 5 s | 24,3 s | 20,1 s | - 17 % |
| 6 tâches, appels de 2 s | 45,7 s | 31,9 s | - 30 % |

Projection pour 10 tâches, avec 16 s par appel et 2,5 s de travail local par tâche : 345 s contre 201 s, soit environ **- 40 %**. Hypothèse : tâches vraiment indépendantes, appels de même durée, aucune correction.

Le travail croisé ne gagnerait qu'une attente de plus. Il faudrait relire une tâche posée sur une autre pas encore approuvée, et accepter deux auteurs dans une livraison. **Écarté** : trop de complexité pour ce gain.

### Améliorations prévues

| Ordre | Amélioration | Gain attendu | Risque pour la qualité | Preuve exigée |
|---|---|---|---|---|
| P1 | Donner au développeur, dès le départ, les critères du relecteur | Une correction évitée économise 2 appels : environ 40 s et 100 000 tokens au lot 1 | Aucun contrôle retiré | Moins de lots refusés à la première relecture |
| P2 | À la seconde relecture, joindre les remarques précédentes et ce qui a changé depuis. Aujourd'hui, le relecteur l'ignore et repart de zéro | Seconde relecture plus courte, moins de nouveaux allers-retours | Le relecteur garde tout le changement et tous les tests | Durée de la seconde relecture, défaut volontaire toujours trouvé |
| P3 | Rendre `pipeline` plus facile à utiliser pour les séries indépendantes, sans l'imposer | 30 à 40 % de temps sur une série | Aucun : chaque tâche est retestée et relue sur le code réuni | Série réelle, mêmes tests cachés |
| P4 | Réduire les étapes de l'IA en donnant d'emblée les petits fichiers utiles au développeur | Moins de contexte relu, premier poste du surcoût en tokens | Trop de contexte peut distraire : taille bornée | Étapes et cache lu par appel, à rôles égaux |
| P5 | Repérer les défauts qui reviennent dans plusieurs lots et proposer d'en faire un test ou une règle | Le contrôle suivant ne coûte aucun token | La qualité monte | Même défaut arrêté sans IA |
| P6 | Montrer, par IA, les lots acceptés du premier coup et la durée, puis conseiller un développeur | À mesurer : Claude seul 17 à 19 s, Codex seul 66 à 78 s | Tâches de difficulté différente : conseil seulement, après 10 lots par IA | Comparaison à tâches égales |
| P7 | Relecture légère des petits changements, déjà dans le moteur, désactivée | Relecture plus courte | **Réel** : elle peut manquer un défaut | Autant de défauts volontaires trouvés que la relecture normale. Sinon, elle reste désactivée |

### Optimisations locales, en dernier

| Poste | Aujourd'hui | Gain possible par lot | Décision |
|---|---|---|---|
| Git | 36 commandes, 1,7 s | 0,2 à 0,5 s en regroupant des lectures voisines | Seulement sans retirer une protection |
| Gitleaks | 0,37 s par passage | 0,3 s en le lançant pendant un autre contrôle | À écarter si une sortie peut partir avant son verdict |
| Contrôle du bac à sable de Codex | 1,3 s avant un appel | 1 s en gardant un résultat récent | À étudier : une réponse périmée ferait payer un appel perdu |
| ast-grep | Moins de 0,15 s | Aucun | Conforme |

Au mieux 1 à 2 s sur un lot de 32 s ou plus : utile, jamais prioritaire.

### Mesurer ce qui compte

Un essai réaliste : dix petites tâches indépendantes avec des pièges, dont les tests visibles sont verts dès le départ. Des contrôles cachés comptent les défauts qui passent. Trois modes : Claude seul, deux IA à la main, Orchestrator.

| Mesure | Pourquoi |
|---|---|
| Tâches justes sur dix, défauts échappés | La qualité d'abord : un mode plus rapide mais faux ne gagne pas |
| Durée totale, tokens, appels | Comparaison à rôles et modèles égaux |
| Lancements faits par une personne | Le temps réellement rendu à l'utilisateur |
| Reprise après une coupure | Ce qu'une IA seule ne garantit pas |

Coût : 50 appels si tout va bien, donc accord du mainteneur avant tout lancement. La porte de + 15 % (E7) ne change pas.

### À ne pas faire

- Retirer la relecture, les tests ou une protection pour gagner du temps.
- Ajouter des outils, des agents ou des débats entre IA : plus de tokens, aucun gain prouvé ici.
- Multiplier les contre-audits pour 0,1 point : un audit final, puis un contre-audit des seuls défauts majeurs.

## Audits de Codex

Lecture seule, `gpt-6.2-sol`, effort élevé.

| Candidat | Périmètre | Verdict | Entrée (cache) | Sortie |
|---|---|---|---|---|
| `e73f1c8` | Transversal | FAIL 9,05 : 5 majeurs | 4 951 314 (4 722 032) | 17 531 |
| `600b504` | Dépôt entier | FAIL 9,01 : 7 majeurs | 7 685 938 (7 389 975) | 21 961 |
| `48ec2a3` | Corrections | FAIL 9,40 | 1 146 186 (1 051 984) | 6 894 |
| `73d6e60` | Corrections | FAIL 9,45 | 526 272 (483 527) | 5 751 |
| `73d6e60` | Tests | 8/10 : 3 preuves manquantes, ajoutées | 4 853 764 (4 634 684) | 8 262 |

Les défauts majeurs confirmés sont corrigés. Il manque un audit final, qui doit donner PASS.

## Suivi

| Étape | État |
|---|---|
| Audit intégral | DONE : tout le dépôt lu, par Claude et par Codex |
| Outils en situation, charge et pannes | DONE |
| Corrections et simplifications | DONE |
| Campagne native E6, E7 | DONE : section « Campagne native du 30/12/2026 » |
| Audit transversal Codex | PARTIAL : corrections faites, PASS final attendu |
| Suite complète | DONE : le résultat de chaque commit audité est dans la description de la PR |
| Lot performance P1 à P7 | NOT_DONE : plan écrit, développement en attente du mainteneur |
| CI Windows | DONE : exigée verte sur chaque commit audité, résultat dans la description de la PR |
