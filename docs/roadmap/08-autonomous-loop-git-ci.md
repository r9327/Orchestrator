# Lot 08 — Boucle autonome rouge/vert, Git et CI finale

Statut : préparation de développement ; aucun objectif ne doit être considéré réalisé par la seule présence de ce fichier.

## Dépendances

#3 à #7 ; validations et reprise doivent être opérationnelles.

## Périmètre

- Orchestrer les lots : prompt → analyse et planification → Graphify → développeur unique → validation locale → correction ou progression, jusqu’à réalisation ou blocage réel.
- Erreurs simples et précises : relance directe du développeur dans la même session/worktree ; erreurs complexes ou répétées : arbitrage de l’orchestrateur, puis reprise. Ne pas faire relire deux fois les mêmes fichiers.
- Enregistrer la progression à chaque lot, vérifier critères d’acceptation, code de sortie et diff ; tests automatisés avant toute validation et aucune réussite sans preuve.
- Grouper les commits et réaliser une CI globale finale unique par branche/PR après les tests locaux ; si la CI distante exige un push, pousser sur la branche explicitement autorisée puis attendre le résultat réel.
- En cas de CI rouge, distinguer code, infrastructure et permissions ; corriger le code puis relancer seulement les contrôles nécessaires. Ne jamais contourner un contrôle requis. Le dépôt cible reste sous ses propres règles ; aucune fusion/push vers main sans autorisation explicite.

## Critères d’acceptation

- [ ] Tests de scénario de bout en bout avec faux CLI : vert au premier passage, test rouge puis vert, erreur récurrente, timeout et quota, reprise après interruption, CI rouge puis vert.
- [ ] Un seul développeur écrit à la fois, aucun push si validation locale requise non passée, aucun push non fast-forward improvisé, SHA/branche CI vérifiés.
- [ ] Le rapport final distingue PASS, FAIL, NOT_RUN et blocages externes ; pas de boucle de relance inutile.
- [ ] Validation sur dépôt de test isolé avant dépôt réel ; contrôle Git et CI final sur le commit livré.

## Hors périmètre

Pas de framework de workflow supplémentaire, pas de serveur, pas de CI globale à chaque micro-correction.

## Règles de réalisation

- Lire les AGENTS.md et documentations du dépôt ; respecter les interfaces et la licence MIT originelles.
- Repartir du main intégrant les dépendances avant de commencer ; repositionner cette PR si sa base transitoire est encore la branche fix/strict-validation.
- Implémenter le périmètre réel, préserver ce qui fonctionne, préférer les scripts déterministes et le plus petit code utile sans dépendance superflue.
- Ne pas déclarer les contrôles absents ou non exécutés comme verts. Tests locaux ciblés puis CI finale ; ne passer Ready qu’après développement et validation locale. Fusion dans l’ordre des dépendances après CI verte réelle et absence de conflit.
- Ne pas toucher main via push direct, ne pas forcer une fusion, ne pas activer d’API facturée. La présente PR est un plan, pas une livraison.
