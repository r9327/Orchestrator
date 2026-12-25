# Lot 08 — Boucle autonome rouge/vert, Git et CI finale

Statut : contrôleur local et dépôt distant isolé testés avec agents et statuts CI simulés. Livraison automatisée sur dépôt réel NOT_RUN.

## Dépendances

#3 à #7 ; validations et reprise doivent être opérationnelles.

## Périmètre

- Orchestrer les lots : prompt → prévol natif et chemin(s) candidats → Graphify uniquement si requis et périmé → contexte compact et règles obligatoires → planification IA ciblée → développeur unique → validation locale par profil/tests → correction ou progression, jusqu’à réalisation ou blocage réel.
- Erreurs simples et précises : relance directe du développeur dans la même session/worktree ; erreurs complexes ou répétées : arbitrage de l’orchestrateur, puis reprise. Ne pas faire relire deux fois les mêmes fichiers.
- Enregistrer la progression à chaque lot, vérifier critères d’acceptation, code de sortie et diff ; tests automatisés avant toute validation et aucune réussite sans preuve.
- Grouper les commits et réaliser une CI globale finale unique par branche/PR après les tests locaux ; si la CI distante exige un push, pousser sur la branche explicitement autorisée puis attendre le résultat réel.
- En cas de CI rouge, distinguer code, infrastructure et permissions ; corriger le code puis relancer seulement les contrôles nécessaires. Ne jamais contourner un contrôle requis. Le dépôt cible reste sous ses propres règles ; aucune fusion/push vers main sans autorisation explicite.

- Le pilote de la boucle est un contrôleur local déterministe (Python standard et un éventuel lanceur PowerShell mince), indépendant de la session d’IA ; utiliser les modes non interactifs et le pont existants, sans second moteur concurrent ni délégation récursive. Il gère plan, lots, statuts, reprise et permutation des rôles.
- Avant l’implémentation, fixer les critères du prompt, l’ordre des dépendances et les contrôles requis. Après chaque lot, l’orchestrateur contrôle le diff exact et les preuves, renvoie les défauts au développeur et n’écrit pas de code concurrent. Évite de consommer un appel IA pour une simple transmission ou un test déterministe.
- CI : identifier les checks requis et leur résultat pour le SHA effectivement livré, vérifier aussi la base actuelle et la branche distante ; pending/skipped/cancelled/absence ne sont pas un succès. Si push et PR déclenchent un doublon, limiter la CI du projet Orchestrator à une campagne finale par lot sans modifier les règles du dépôt cible.
- Pour r9327/Orchestrator, fusion par PR après développement réel, revue des critères, CI verte au bon SHA, absence de conflit et dépendances fusionnées (autorisation déjà donnée) ; pour les autres dépôts, fusion seulement si leur politique et l’autorisation du propriétaire la permettent.

- Le contrôleur consomme le profil #7 et ses résultats structurés, sans recopier de moteur de validation spécifique à un projet. Une analyse initiale courte peut déterminer les chemins lorsque le prompt seul ne suffit pas. Replanifier seulement en cas de changement du périmètre, de SHA/base/profil ou de preuves périmées ; conserver les règles exactes applicables et le même worktree. Grouper les opérations déterministes dans Python et ne transmettre que les résultats nécessaires au raisonnement, avec accès aux preuves complètes. Ne pas supprimer de contrôle requis pour économiser des tokens.

## Critères d’acceptation

- [ ] Tests de scénario de bout en bout avec faux CLI : vert au premier passage, test rouge puis vert, erreur récurrente, timeout et quota, reprise après interruption, CI rouge puis vert.
- [ ] Un seul développeur écrit à la fois, aucun push si validation locale requise non passée, aucun push non fast-forward improvisé, SHA/branche CI vérifiés.
- [ ] Le rapport final distingue PASS, FAIL, NOT_RUN et blocages externes ; pas de boucle de relance inutile.
- [ ] Validation sur dépôt de test isolé avant dépôt réel ; contrôle Git et CI final sur le commit livré.

- [ ] Arrêter/reprendre le pilote indépendamment de la session d’IA : il restaure la file et le dernier état sans double appel, commit ou push.
- [ ] Tests de workflow CI pending/annulé/skippé/mauvais SHA, base déplacée, conflit, permissions manquantes et réseau indisponible : aucune fausse validation ni fusion.
- [ ] Développeur unique et revue de l’orchestrateur préservés ; en mode secours, manque de contrôle croisé explicitement signalé.

- [ ] Vérifier avec faux CLI qu'aucune analyse IA approfondie ni édition ne précède le prévol requis ; pas de double lecture/reconstruction ni d'appel IA intermédiaire pour des commandes déterministes ; changement de périmètre force un nouveau plan et contrôle requis rouge bloque la livraison.

## Hors périmètre

Pas de framework de workflow supplémentaire, pas de serveur, pas de CI globale à chaque micro-correction. Pas de dépendance ni intégration dédiée Doctor en V1 ; appliquer les commandes obligatoires des dépôts via le profil générique.

## Règles de réalisation

- Lire les AGENTS.md et documentations du dépôt ; respecter les interfaces et la licence MIT originelles.
- Repartir du main intégrant les dépendances avant de commencer ; repositionner cette PR si sa base transitoire est encore la branche fix/strict-validation.
- Implémenter le périmètre réel, préserver ce qui fonctionne, préférer les scripts déterministes et le plus petit code utile sans dépendance superflue.
- Ne pas déclarer les contrôles absents ou non exécutés comme verts. Tests locaux ciblés puis CI finale ; ne passer Ready qu’après développement et validation locale. Fusion dans l’ordre des dépendances après CI verte réelle et absence de conflit.
- Ne pas toucher main via push direct, ne pas forcer une fusion, ne pas activer d’API facturée. La présente PR est un plan, pas une livraison.
