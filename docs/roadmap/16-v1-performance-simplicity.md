# 16 — V1 : performances, sobriété et simplification (Result First)

## Résultat attendu
Un Orchestrator générique, local, utilisable au quotidien, qui reçoit un prompt après configuration du dépôt et livre un résultat contrôlé ou un blocage expliqué. À résultat et garanties comparables, son surcoût propre doit devenir aussi faible que possible. Réduire réellement la complexité, les appels, les lectures et la consommation de contexte, plutôt que construire un système d'optimisation supplémentaire. Préserver la qualité, la reprise, la sécurité, l'audit indépendant et les quotas.

**Prérequis strict :** terminer #15 (F03/F04/F05, simplification documentaire, validation locale/CI et contre-audit). Cette PR est empilée sur sa branche, référence provisoire `c1c7e2f`. Synchroniser avec le SHA final de #15 avant tout développement et fixer cette référence de mesure. Après fusion de #15 seulement, retargeter #16 vers main et vérifier le diff isolé. Pas de modification de main ni de fusion automatique. Ne pas refaire les correctifs de #15.

## Référence factuelle (27/12/2026, lot 3)
Source : [audit #15, section 10](../archive/audit-reprise-pr15.md#10-métrologie-et-comparatif), essai réel du moteur `6b45a61`, un passage par stratégie, mêmes tests cachés réussis et aucun fichier hors périmètre. Sonnet 5.6 Medium pour Claude et GPT-6.2 Sol Medium en développement Codex, Sol Low pour l'audit. Modèles demandés ; confirmation effective Codex non exposée.

| Stratégie | Appels | Dév. Claude | Dév. Codex | Audit Codex | Durée | CPU | RAM pic Mio |
|---|---:|---:|---:|---:|---:|---:|---:|
| Claude seul | 1 | 88 769 | 0 | 0 | 15,5 s | 2,8 s | 391 |
| Codex seul | 1 | 0 | 144 538 | 0 | 74,6 s | 41,9 s | 302 |
| Deux IA sans Orchestrator (script) | 2 | 127 788 | 0 | 12 219 | 29,8 s | 3,7 s | 229 |
| Orchestrator | 2 | 134 631 | 0 | 24 469 | 38,2 s | 7,0 s | 241 |

- Surcoût observé face aux deux IA chaînées : +8,4 s (+28 %), +19 093 tokens globaux (+13,6 %), dont +6 843 développement (+5,4 %) et +12 250 audit (+100,3 %). Environ 3 s de travail local en plus (principalement Git). Le reste est variable. Face à Claude seul : +79 % tokens et 2,46 fois le temps ; la relecture supplémentaire n'est pas gratuite.
- Ancien lot 3 Orchestrator : 58 s, 193 890 tokens, audit 82 175 tokens/37,4 s. Nouveau : 38,2 s, 159 100 tokens, audit 24 469/15,4 s. Effort et fourniture de contexte ont changé ensemble ; impossible d'attribuer le gain à l'un seul.
- Quotas arrondis : Codex 60→63 % sur l'ensemble ; Claude 5 h 12 % inchangé. Pas de mesure fiable du coût réel par stratégie ; tokens de cache inclus, pas un prix ni des unités d'abonnement. Ordre fixe, cache et variabilité des modèles ; le script manuel ne reproduit pas toutes les garanties du moteur.
- Selon le comptage du rapport #15 : cœur 4 657→4 929 lignes, 266→285 fonctions, 1 664→1 732 décisions ; 46 commandes Git sur la charge simulée ; ce sont des références historiques, pas le futur SHA final. La cible historique #14 de 4 232 lignes et 70–80 % de contexte évitable n'est pas atteinte. Ne pas changer le périmètre du comptage pour faire croire à un gain.
- Audit Low : défaut volontaire détecté avec faux positif ; second audit Medium a refusé une correction acceptable. Ne pas généraliser Low ni mesurer une amélioration en affaiblissant le contrôle.

## Contraintes non négociables
- Zéro usine à gaz : Python standard, réutilisation des modules, commandes, journal et tests déjà présents. Aucun framework, daemon, nouveau stockage, cache persistant, moteur de règles, scheduler, service, télémétrie externe, dashboard, abstractions spéculatives ou fichier par fonction. Pas de refonte globale ni remplacement du moteur. Supprimer avant d'ajouter ; si une addition est indispensable, la justifier par preuve et simplifier ailleurs.
- Aucune fonctionnalité V2 : ECC, Graphify, Doctor, plugins, skills, serveurs MCP et sous-agents supplémentaires restent reportés. Ne pas supprimer à l'aveugle l'interface MCP historique ni les fournisseurs utiles, ne pas casser des consommateurs existants. Pas de changement de configuration globale utilisateur ou d'installation non demandée. Un profil de confiance et un prompt unique restent la voie normale.
- Aucune API payante, aucun crédit, aucune recharge, aucune sonde générative, aucun High sans autorisation. Pas de délégation imbriquée non comptée. Ne jamais provoquer l'épuisement d'un quota. Ne jamais lire/stocker de secrets, journaux bruts ou chemins personnels non nécessaires.
- Git/worktree, verrou, périmètre approuvé, validation sur arbre exact, preuves d'indépendance, budget partagé, politique de refus, identité/fraîcheur des quotas et reprise restent intacts. Pas de baisse des exigences d'audit ou de tests pour gagner des chiffres.

## Lots dans l'ordre des dépendances

### P0 — Diagnostiquer et réduire la relecture (priorité économique)
- Reprendre les journaux et mesures existants, sans générer un seul appel supplémentaire ; examiner `controller.audit_prompt`, `change_evidence`, `validation.sources/related`, la construction des argv/config CLI, `scripts/essai_reel.py` et les preuves de validation. Comparer les deux routes à modèle/effort réellement demandés, contexte, état initial et politique de revue égaux : instructions système exposées, règles automatiques, objectif/critères, diff, fichiers complets, preuves/tests, historique, sorties outils. Isoler la part incrémentale, les doublons, les lectures imposées au relecteur et les limites observables. Aucune hypothèse présentée comme cause prouvée.
- Un seul contrat de revue compact, objectif/critères/règles transmis une fois, diff et seules sources utiles, sans inclure simultanément plusieurs représentations du même contenu. Utiliser les fichiers suivis sûrs et validés, plafonds existants, chemin de lecture ciblée si dépendance manquante. Préserver F03 et les preuves de versions F05. Le relecteur doit pouvoir examiner tout ce qui est nécessaire sans relire systématiquement tout le dépôt.
- Éviter les refus formatés mal et les relectures répétées : format clair, conclusions actionnables, réutiliser seulement les observations toujours valides, ré-auditer l'arbre changé ou preuve invalide. Les sept axes et l'indépendance restent obligatoires lorsque le contrat les exige. Low reste optionnel et désactivé par défaut tant que sa qualité n'est pas démontrée ; Medium par défaut, High uniquement autorisé.
- Critère : réduire le contexte évitable et expliquer l'écart de relecture, viser la parité avec la paire directe à garanties comparables (12 219 tokens est une observation, pas une promesse). Fournir diff de prompts anonymisé par catégories/tailles, pas de secrets. Si l'écart est non attribuable faute de données, l'indiquer.

### P1 — Développement et routage sobres
- Contrat court et unique : objectif, critères, périmètre, règles applicables, commandes approuvées et état. Charger uniquement le contexte nécessaire ; éviter doublons AGENTS.md déjà chargé, documentation historique, plans redondants, diff ou sortie brute inutile. Vérifier ce que chaque CLI charge réellement (outils/extensions/contextes natifs) selon la version installée et les options documentées ; ne pas confondre présence, activité et coût. Isoler les extensions non requises si possible par les mécanismes natifs existants, sans toucher les réglages globaux ; UNKNOWN si non observable. Pas de gestionnaire de plugins.
- Sur petit lot clair, deux appels maximum en réussite nominale : développement et audit indépendant. Plan distinct seulement si nécessaire ; pas d'IA pour classer la tâche. Correction précise dans la session native confirmée, sans refaire plan/code après quota, interruption ou faute d'audit. Ne jamais réutiliser un contexte périmé, ni augmenter le budget automatiquement. Respecter les modèles/efforts par phase déjà configurés et les fenêtres 5 h/semaine/autres disponibles.
- Critère : aucune relance inutile, pas d'appel supplémentaire dans la route nominale, pas de régression de qualité ; viser le coût développement du mode direct sur tâches comparables.

### P2 — Travail local, I/O et réutilisation sûre
- Mesurer et réduire appels Git, appels processus, inventaire/auth/quotas, lectures SQLite, parsing et validations répétées. Examiner les 46 commandes Git du scénario de référence ; regrouper les opérations sans supprimer les vérifications aux frontières de confiance. Regarder les doubles lectures par contrôleur et pont MCP.
- Réutiliser uniquement l'état déjà calculé pendant sa durée de validité. Invalider sur changement de HEAD/arbre, règles, environnement, dépendances, profil, session, compte/quota et chemins. Ne pas créer de cache durable. Garder timeout/annulation, mémoire bornée et nettoyage des enfants. Pas d'optimisation qui fragilise reprise ou concurrence.
- Critère : baisse mesurée du surcoût local à partir de la baseline finale #15, expliquer les contrôles incompressibles et toute régression CPU/RAM. Aucune double validation inutile, aucune validation devenue obsolète acceptée.

### P3 — Simplification structurelle et documentaire
- Audit transversal de `src/`, lanceur Python/PowerShell, scripts, tests et configuration : responsabilités, dépendances, états, branches mortes, compatibilité réellement consommée, fonctions/passes de conversion, erreurs et wrappers. Pour chaque candidat : preuve d'inutilité/doublon, impact, décision supprimer/mutualiser/conserver ; tests de parité. Une seule source de vérité pour chaque garantie commune : exécution, parsing, budget, quotas, validation, politique, verrou, état et reprise. Pas de remplacement d'une complexité par une abstraction équivalente.
- Réduction nette de lignes opérationnelles, fonctions/traces de décision et surface de configuration (mesure identique avant/après, y compris scripts et code déplacé). Rechercher la direction de la cible historique de 4 232 lignes sans couper les garanties, mais ne pas imposer un chiffre artificiel. Si le cœur ne diminue pas réellement, critère PARTIAL/BLOCKED avec justification ; pas de minification, compression de lignes, déplacement de code dans tests/scripts ou exclusion opportuniste. Vérifier imports circulaires, duplication, couplage et état global.
- Vérifier le résultat documentaire de #15. Un seul point de reprise opérationnel, règles actives distinctes des archives, liens vers preuves historiques ; aucun nouveau rapport volumineux dupliquant la roadmap. Réutiliser ce document comme suivi du lot. Pas de nouveau paramètre sans besoin démontré ; défauts sûrs.
- Critère : code effectivement plus simple et maintenable, moins de décisions et de duplications, taille mesurée en baisse ou exception explicite étayée ; aucun comportement utile perdu.

### P4 — Métrologie exploitable, pas de nouvelle infrastructure
- Réutiliser `src/metrics.py`, journal existant, `scripts/native_evidence.py`, `scripts/benchmark.py`, `scripts/essai_reel.py`. Corriger seulement les imprécisions qui empêchent la décision : événements dupliqués, unités/couverture, compteurs perdus, troncature ou absence signalée, agrégation exclusive des spans vs temps mur, dénominateurs et durée de relance. Distinguer une valeur nulle, inconnue et partielle. F04 doit exclure les résultats invalides du comparatif à qualité égale.
- Par fournisseur/modèle/effort demandé (observé si exposé), par phase plan/développement/lecture-relecture/audit/correction/escalade : appels démarrés/interrompus, durée, entrée non cachée, cache lu/écrit, sortie, raisonnement si non inclus ailleurs, étapes et outils/fichiers lus/relus si réellement observables, caractères de contexte par catégorie. Séparer moteur local (Git, tests, quota, etc.) des fournisseurs ; CPU et pic mémoire arbre à définition constante. Ne pas sommer deux fois cache ou raisonnement ; ne pas attribuer arbitrairement des tokens à un skill/plugin dont la consommation n'est pas exposée.
- Quota natif par fournisseur et fenêtre/modèle, avant/après, fraîcheur et incertitude, sans nouvel appel IA. Ne pas convertir tokens, points ou cache en coût/quota exact. Pas de promesse de gain fictif.
- Bilan court par cause : preuve, impact, priorité, action, gain mesuré, risque et limite. Écart non prouvé = hypothèse ; pas de mesure inventée. Vérifier les résultats avec fixtures locales.

### P5 — Validation finale, comparatif et livraison
- Départ : relever les mesures au SHA final #15 avec les scripts existants, même machine/versions et fixtures. Pendant les lots : tests ciblés seulement, sans CI globale. À la fin : comparatif local avant/après sur tâches simple, multi-fichiers, correction, reprise, prévol ; répéter suffisamment (3 passages alternés par scénario si utile) et donner médiane/dispersion. Git/SQLite/tests réels, IA simulées ; mêmes garanties, mêmes résultats. Reprendre les scénarios existants de quota, budget, périmètre, session, interruption, audit et deux entrées CLI/MCP, sans duplication de suite. Couvrir Python et un autre type de projet par fixtures existantes.
- Comparaison native finale **facultative et uniquement avec autorisation explicite de l'utilisateur sur le nombre d'appels et les réglages de facturation**. Réutiliser les preuves disponibles ; aucun appel supplémentaire durant les diagnostics/dev. Si autorisée, limiter au strict nécessaire sur un lot de référence isolé, modèle/effort/versions, qualité, test caché et périmètre identiques ; ordre/cache consignés, comparatif d'abord avec paire directe, puis IA seule comme repère différent. Un passage est indicatif, ne jamais multiplier les appels pour fabriquer une statistique. Si résultat invalide ou contexte incomparable, signaler NON COMPARABLE ; si non autorisé, NOT_RUN et économie réelle NON DEMONTREE. Aucun test manuel long imposé à l'utilisateur.
- Objectifs de résultat : surcoût de la paire réduit autant que démontrable, viser la parité en tokens audit/dév et en latence hors garanties incompressibles ; pas de nouvelle dépense, pas d'appels inutiles, qualité et protections préservées, baisse nette de complexité. Les seuils de 70–80 % de contexte et de 4 232 lignes restent historiques indicatifs, pas une certification forcée.
- Avant push : une passe de relecture indépendante ciblée sur le diff et les sept axes (objectif, conformité, régressions, code mort, doublons, complexité, performances) avec preuves et résolution des blocages. Suite locale complète, compileall, lanceur PowerShell si disponible, git diff --check. Regrouper les changements ; une CI finale Ubuntu/Windows sur le SHA candidat. Pas de push par micro-lot, pas de CI intermédiaire globale ; une correction CI indispensable doit être documentée. Pas de fusion automatique.

## Suivi et critères de clôture
Mettre à jour ici au fil des travaux, DONE / PARTIAL / NOT_DONE / BLOCKED / NOT_RUN / FAIL avec lien test/mesure, raison et restante. Un test vert ne remplace ni un résultat réel ni une preuve de sobriété. Ne pas cocher un critère composite partiellement rempli.

Mesures du 27 décembre 2026, référence `6d09d42`, même machine et mêmes scripts. Aucun appel à une IA.

| Objectif | État | Preuve et reste |
|---|---|---|
| Prérequis #15 | DONE | F03 à F05 et documentation dans `6d09d42`, CI Ubuntu et Windows verte. Contre-audit de #15 : à demander par l'utilisateur |
| P0 Relecture | DONE | Prompt du lot 3 réel : 4 209 à 3 409 caractères. Contrat des sept axes, indépendance et reçu inchangés. Écart de tokens expliqué ci-dessous |
| P1 Développement | DONE | Deux appels en route simple, comme avant. Règles déjà chargées par la CLI et critères répétés retirés. Effet sur les tokens : non mesuré |
| P2 Local | DONE | 46 à 38 commandes Git, 11 à 16 % de temps en moins sur un lot simulé, 32 % au prévol |
| P3 Simplicité | PARTIAL | Cœur : 22 lignes et 18 décisions en moins, une fonction en plus. Scripts : 13 lignes en plus pour P4. Baisse réelle mais faible |
| P4 Mesures | DONE | Bilan par phase, IA, modèle et effort ; échecs comptés ; nul, inconnu et partiel distincts ; une seule formule de tokens. `tests/test_bilan.py` |
| P5 Validation locale | PARTIAL | 371 tests, compilation, lanceur (Windows PowerShell), avant/après. Relecture du diff faite par l'auteur : aucune relecture indépendante |
| CI finale | Voir la PR | SHA et résultat dans la description de la PR #16 |
| Économie native | NOT_RUN | Pas d'essai autorisé. Économie réelle NON DÉMONTRÉE |

### Écart de relecture
Reconstruits, les prompts d'audit du script manuel et du moteur étaient presque égaux : 3 904 et 3 891 caractères. Le journal montre un aller-retour d'outil de plus côté moteur, donc un contexte renvoyé une seconde fois. L'écart de 12 250 tokens vient de ce tour, pas de la taille du prompt. Pourquoi Codex a ouvert ce tour n'est pas observable. Le prompt n'invite plus à relire ; l'effet reste à mesurer en réel.

### Avant et après, lots simulés
Médiane de trois passages alternés, (min à max). Git, SQLite et tests réels, IA simulées.

| Scénario | Durée avant (ms) | Durée après (ms) | Git | Texte envoyé (car.) | Appels |
|---|---|---|---|---|---|
| Simple | 3 281 (3 196 à 3 325) | 2 757 (2 702 à 2 947) | 46 à 38 | 11 245 à 10 328 | 2 |
| Deux fichiers | 3 322 (3 258 à 3 402) | 2 847 (2 781 à 3 030) | 46 à 38 | 19 608 à 10 599 | 3 |
| Correction | 4 485 (4 367 à 4 627) | 3 764 (3 701 à 4 072) | 59 à 50 | 19 674 à 10 757 | 4 |
| Reprise | 3 626 (3 624 à 3 795) | 3 212 (3 018 à 3 311) | 51 à 43 | 19 120 à 10 225 | 3 |
| Prévol | 404 (389 à 409) | 274 (266 à 291) | 5 à 3 | 0 | 0 |

La forte baisse de texte vient surtout d'une copie de `AGENTS.md`, 8 000 caractères dans ce test, que Codex charge déjà. Elle dépend de la taille des règles du projet. CPU du moteur : dans la dispersion. Mémoire : 36 Mio, inchangée.

### Taille

| Périmètre | Lignes | Fonctions | Décisions | Octets |
|---|---|---|---|---|
| `src` avant | 4 946 | 286 | 1 744 | 255 694 |
| `src` après | 4 924 | 287 | 1 726 | 253 813 |
| `scripts` avant | 981 | 42 | 305 | 54 700 |
| `scripts` après | 994 | 44 | 299 | 55 275 |

### Candidats de simplification

| Candidat | Preuve | Décision |
|---|---|---|
| Table `availability` et sa migration | Écrite par `main` depuis #11, jamais par une version numérotée, absente de la base de l'utilisateur | Supprimé. Un refus noté là est oublié ; la CLI le redonne |
| Reçus d'audit sans provenance | Même origine, aucune tâche enregistrée | Supprimé. Un tel reçu ne vaut rien : nouvel audit |
| Trois façons d'écrire dans SQLite | Seule la première rendait le fichier privé | Mutualisé dans `transaction`, défaut corrigé |
| Tables de quota créées à trois endroits | Texte SQL en double | Mutualisé |
| Paramètres `path` et `events`, champs `speed`, `switches`, `cross_review_available` | Fournis ou lus par les seuls tests, ou jamais | Supprimé |
| Deux calculs de tokens dans les scripts | Même formule en double | Mutualisé |
| Statuts Git avant et après l'audit, à la reprise du verrou, avant suppression | Frontières de confiance | Conservé |
| Deux exécuteurs de contrôles | Une commande absente donne `NOT_RUN` d'un côté, un échec de l'autre | Conservé |
| Mesure CPU et mémoire de `essai_reel.py` | Définition de la référence native | Conservé |
| Graphify et ECC, environ 260 lignes avec les capacités | Aucun profil de l'utilisateur ne les utilise | Décision de l'utilisateur |

Verdict final distinct : **V1 fiable/localement validée**, **performance améliorée ou non**, **économie d'abonnement prouvée ou non**. Donner les vrais écarts, le SHA, comparatif par phase, lignes/fonctions/décisions, CPU/RAM/durée/appels, choix de simplification, limites et prochaine action. Aucun développement V2 dans cette PR.
