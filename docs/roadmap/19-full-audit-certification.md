# 19 — Audit intégral, optimisation maximale et certification d'Orchestrator

Mission donnée par le mainteneur le 29/12/2026. #18 a été une consolidation fonctionnelle ; #19 audite, simplifie, mesure et certifie l'ensemble du dépôt. Les preuves valables de #17 et #18 sont réutilisées. Les seuils et la méthode d'audit permanents sont dans [AGENTS.md](../../AGENTS.md), leur seule source.

## Exigences

| # | Exigence | Preuve attendue |
|---|---|---|
| E1 | Inventaire et audit de chaque fichier suivi | Tableau « Couverture » |
| E2 | Chaque outil étudié : installation, branchement, déclenchement, usage réel, repli, statut | Tableau « Outils » |
| E3 | Cause des nombreux contre-audits de #17 et #18 trouvée et corrigée | Section « Surconsommation » |
| E4 | Optimisation mesurée : temps, CPU, RAM, contexte, tokens, appels | Section « Mesures », avant et après |
| E5 | Tests complets, y compris outils absents ou en échec, reprise, concurrence | Suite, essais en situation |
| E6 | Comparatif à qualité, périmètre et modèles égaux : une IA, deux IA, avec et sans outils, anciennes versions | Campagne native autorisée |
| E7 | Porte historique : 15 % de durée au plus par rapport à la paire directe, à rôles égaux | Campagne native autorisée |
| E8 | Global d'au moins 9,5, complexité 10/10, aucun axe sous 9 | Grille finale, audit transversal Codex |
| E9 | Règles permanentes de non-régression | AGENTS.md |

La fusion exige E1 à E9, un PASS Codex final et une CI Windows verte sur le candidat exact. Un critère sans preuve reste NOT_RUN : il ne se compense pas.

## Budget et autorisations

Aucune API payante ni dépense hors abonnement. Les campagnes E6 et E7 appellent de vraies IA : `essai_reel.py` demande une confirmation de facturation que seul le mainteneur peut donner, dans son terminal.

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
| Une livraison en plusieurs lots s'arrêtait à la publication, tous les appels payés, sauf si la politique nommait `head_sha`. Trouvé en écrivant un test manquant | Le moteur garde la base du premier lot |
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

Un lot simulé avec les outils prend 2,4 s, dont 1,7 s pour 36 commandes Git de 45 ms environ. Git coûte autant lancé seul : le moteur n'ajoute rien.

## Suivi

| Étape | État |
|---|---|
| Audit intégral | PARTIAL |
| Outils en situation | DONE |
| Corrections et simplifications | DONE, avant l'audit de Codex |
| Campagne native E6, E7 | NOT_RUN, accord de facturation du mainteneur nécessaire |
| Audit transversal Codex | NOT_DONE |
| Suite complète | DONE sur `f21c607` : 723 tests, 0 échec, 9 ignorés, 307 s. À refaire sur le candidat final |
| CI Windows | NOT_DONE |
