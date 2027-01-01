# Orchestrator

Moteur Python local, bibliothèque standard seule : une IA développe, l'autre relit.

- `python scripts/check.py` passe avant toute livraison. Chaque refus explique sa règle.
- Corriger la cause, là où la décision est prise. Le plus petit changement complet : réutiliser l'existant, retirer ce qui ne sert plus, n'ajouter que ce qui a un bénéfice démontré.
- Un défaut corrigé a un test qui échouait avant.
- Un changement visible met à jour le guide concerné de `docs/`, en français, et `CHANGELOG.md` sous `[Unreleased]`, en anglais.
- Demander un accord explicite avant un appel réel aux IA (`scripts/essai_reel.py`), une dépense hors abonnement, une fusion ou un changement de permissions.
- Dire ce qui n'a pas été exécuté. Une simulation ne prouve pas une exécution réelle, et seul Windows est certifié.
- Claude développe. Codex audite en lecture seule le candidat exact, avec [ses consignes](docs/audit.md). Vérifier chaque constat dans le code : le corriger, ou le réfuter avec une preuve. Un contre-audit ne porte que sur les défauts majeurs corrigés.
- N'exposer aucun secret, réglage personnel, journal ou donnée privée, y compris dans un commit, un rapport ou un appel externe.
- Préserver le travail non commité et les branches de l'utilisateur : ne rien écraser, supprimer ni réécrire sans son accord.
- Une PR suit son cahier de `docs/roadmap/`. [L'architecture](docs/architecture.md) se lit au besoin, `docs/archive/` seulement si la tâche la cite.
