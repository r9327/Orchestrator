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

Relevé des 62 audits Codex de #18 qui ont donné un décompte : 36,6 M de tokens en entrée, dont 33,2 M en cache, et 381 000 en sortie.

| Lot | Audits | Entrée | Part |
|---|---|---|---|
| L01, recherche des usages | 42 | 20,3 M | 55 % |
| Transversal | 2 | 6,6 M | 18 % |
| L00 | 7 | 3,4 M | 9 % |
| Les autres | 11 | 6,3 M | 17 % |

- **Cause principale** : un mécanisme trop ambitieux. La recherche des usages suivait les noms importés ou réexportés dans les fichiers Python et JavaScript. Chaque correction ouvrait un autre cas limite.
- **Causes secondaires** : une note à atteindre par lot, et la relecture du cahier entier à chaque audit. L'auditeur ouvrait 100 000 à 180 000 caractères par lot, 850 000 pour l'audit transversal.
- **Correction** : le suivi des noms est retiré, le relecteur est prévenu qu'un nom change. Les règles d'audit d'AGENTS.md fixent un audit par lot, un contre-audit pour les seuls défauts majeurs, et la simplification d'un mécanisme qui échoue deux fois de suite.

## Défauts et simplifications

| Constat | Décision |
|---|---|
| Suivi des noms à travers les modules : partie la plus complexe du moteur (`search_uses`, complexité 60) | Retiré. Un nom changé est annoncé, pas suivi |
| `validation.py` mêlait règles, contrôles et recherches de texte | Recherches dans `search.py`, sans lien avec les règles |
| Un fichier au nom sensible était ouvert localement pendant la recherche, sans jamais être envoyé | Il n'est plus ouvert |
| Même lecture de la base écrite quatre fois dans `quota_state.py` | `store.select` |
| `config.json` lu et contrôlé par deux codes différents | `settings.user_file` |
| Imports inutilisés dans `capabilities.py`, `engine.py`, `validation.py` | Retirés |
| `engine.cleanup_task` : aucun appel interne | Gardé : fonction documentée pour les hôtes |
| 13 appels à `git status` par lot | Gardés : chacun protège une décision. Quatre se suivent de près, soit 0,18 s au plus |
| Contrôle du bac à sable de Codex : 1,3 s avant un appel | Gardé : il évite un appel payé pour rien. Le lancer en avance demanderait un fil de plus pour environ 2 % d'un lot |
| `SECURITY.md` envoie les signalements au dépôt amont | Corrigé |
| `site/`, `.impeccable/`, `PRODUCT.md`, `DESIGN.md` décrivent le pont amont, pas le moteur. `PRODUCT.md` contredit AGENTS.md sur la langue des commentaires | Suppression proposée au mainteneur, non faite |

## Couverture

| Ensemble | État |
|---|---|
| `src/` (22 modules), `scripts/`, `Orchestrator.ps1`, CI, manifestes | Lus en entier |
| Guides, README, sécurité, contribution, skill | Lus en entier |
| `tests/` | Analyse automatique de tous les fichiers : corps en double, tests sans assertion, tests ignorés. Lecture entière de `test_tools.py` seulement |
| `site/`, `.impeccable/`, automatisations amont, archives | Vérifiés : liens, usages, contradictions |
| Liens et ancres de tous les documents | Aucun lien mort |

## Mesures

Sans IA, sur le même PC. Le dossier du relecteur est recalculé sur 20 anciens changements du dépôt.

| Mesure | #18 (`2c7caab`) | #19 |
|---|---|---|
| Dossier du relecteur, avec ast-grep | 11 212 caractères | 11 001 |
| Préparation, médiane | 385 ms | 363 ms |
| Dossier sans ast-grep | - | 16 293 caractères |

ast-grep réduit donc ce dossier de 32 %. Ce sont des caractères, pas un gain de quota prouvé.

Un lot simulé avec les outils prend 2,4 s, dont 1,7 s pour 36 commandes Git de 45 ms environ. Git coûte autant lancé seul : le moteur n'ajoute rien.

## Suivi

| Étape | État |
|---|---|
| Audit intégral | PARTIAL |
| Outils en situation | NOT_DONE |
| Corrections et simplifications | PARTIAL |
| Campagne native E6, E7 | NOT_RUN, accord de facturation du mainteneur nécessaire |
| Audit transversal Codex | NOT_DONE |
| Suite complète et CI Windows | NOT_DONE |
