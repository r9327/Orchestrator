# Revue des 24 constats V1

Les numéros reprennent le rapport sur 5362e4e. Les mentions partielles
restent des limites de certification. Une simulation ne vaut pas essai fournisseur.

| N° | Correction, preuve ou limite |
|---|---|
| 1 | Les deux lanceurs chargent une seule instance du pont. test_entrypoints exerce le protocole réel. |
| 2 | Contrôle du dépôt, permission, PR, tête, base vive et checks avant push puis après. Refus reproduit en lecture seule sur #9 dont la base API était en retard. Branches protégées avec règles externes complexes non certifiées. |
| 3 | Prévol d’abonnement dans execute pour les deux CLI, y compris MCP. Refus des marqueurs de facturation. La désactivation des dépenses supplémentaires reste une condition d’exploitation à confirmer sur le compte. |
| 4 | Sortie terminale JSON obligatoire, aucune implémentation vide, verdict lié à la tentative validée. Revue technique obligatoire du pilote depuis #10. |
| 5 | Suppression de la reprise optimiste returned. Retour réutilisable uniquement avec arbre, requête et issue enregistrés ensemble. Environnement revérifié en intégration. Un crash avant le reçu peut encore consommer un appel. |
| 6 | Vérification du périmètre avant les tests. Protection des règles, scripts nommés et tests existants. Ajout de tests possible. Les dépendances indirectes des scripts nécessitent une politique de confiance. |
| 7 | Collision avec un chemin ignoré vérifiée avant délégation et intégration. Cache sans rapport préservé. |
| 8 | Après commit identique, détachement du worktree temporaire sur le commit livré et suppression sans force uniquement si copie propre. Conservation en cas de doute. |
| 9 | targeted appliqué seulement aux lots intermédiaires. Dernier lot complet. Les commandes de base restent impératives. Refus des doublons avec ces commandes. |
| 10 | Graphify lu une fois par empreinte, version de l’exécutable incluse. Rafraîchissement isolé, configuration incomplète refusée. L’exactitude sémantique du graphe dépend du générateur approuvé. |
| 11 | Catalogue local filtré, cache borné par métadonnées et sans arguments ni jetons. Vérification du worktree avant plan. Lanceur et inventaire Windows dans la branche pilote. |
| 12 | Analyse des événements bruts avant extraction, avertissement structuré avec reset, temporisation des erreurs et reprise sans session expirée. Reset inconnu manuel. Aucun quota déduit de tokens. |
| 13 | Noms des contrôles en base pour les échecs locaux, sortie brute éphémère. Audit avec preuves compactes plutôt que rapport de consommation. Le plan et les observations persistent et doivent rester sans secrets. |
| 14 | Budget unique préservé. Au maximum une correction CI, état de reprise atomique. Un échec de job ne permet pas toujours de distinguer infrastructure et code. Pas de relance sur accès refusé ou statut annulé. |
| 15 | Règles et plan omis en correction seulement si la session observée et le contexte correspondent. Réutilisation prudente, cache désactivé si entrées ignorées non vérifiables. |
| 16 | Exécution locale mutualisée. Le superviseur Windows observe la fermeture du canal parent. Coupure brutale réelle du poste NOT_RUN. Sous Linux, la collecte des petits-enfants terminés dépend aussi de PID 1. |
| 17 | État Git porcelain v2, ajout seulement en cas de changement, pas de diff binaire descriptif dans le pilote. Limite de 2 Mio maintenue pour les sorties Git du pont. |
| 18 | Seuls les contrôles requis déterminent le verdict. Absence, attente, annulation et mauvais SHA ne valent jamais succès. Vérification des noms et de la base, pas d’attestation cryptographique de l’émetteur. |
| 19 | Verrou commun maintenu, pas de contrôleur imbriqué, marqueur de correction CI atomique. Un changement de périmètre exige toujours un nouveau plan explicitement autorisé. |
| 20 | Wrappers shell toujours refusés. Exécutables Windows natifs et reprise authentifiée à vérifier dans la campagne #12. |
| 21 | Suppression du second cycle de gestion des processus. Préparation du checkout et contrôles supplémentaires séparés. Le pont conserve la responsabilité du journal SQLite. |
| 22 | Retrait de consultation_command, branche de validation impossible, rapports détaillés inutiles et parsing textuel des résultats de test. |
| 23 | Aucune nouvelle dépendance. Identifiants Git et SQLite conservés. Le champ historique diff_hash identifie le couple base/arbre. |
| 24 | Guides mis à jour. Mesures et certification fournisseur traitées séparément dans #12. |

## Limites d’exploitation

Une racine de travail, son environnement, ses hooks, les configurations des CLI
et les contrôles approuvés doivent être fiables. Un worktree n’est pas une
frontière système. Les sorties de commande ne peuvent pas autoriser de nouvelles
permissions. La vérification d’abonnement est un filtre local et ne peut pas
certifier les réglages distants du compte. Aucun accès aux identifiants n’est requis.
