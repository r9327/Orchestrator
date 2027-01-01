# Revue du moteur #14 contre #13

Référence 7028c6ec79a3966d9afd2137341798cd5039200b.
Les résultats locaux ci-dessous n’attestent pas le fonctionnement des abonnements
sur Windows. La note technique est un jugement, pas une mesure de certification.

## Responsabilités et décisions

| Composant / état | Preuve et décision |
|---|---|
| Protocole stdio, schéma et outils MCP | Conserver les contrats historiques et le partage de l’instance via les deux points d’entrée. test_entrypoints exerce le protocole. Aucun autre serveur. |
| load_config et registre des quatre fournisseurs | Conserver. Les tests et les exemples utilisent les fournisseurs historiques et les alias configurés. Leur retrait romprait un contrat utile sans alléger le parcours autonome. |
| execute, run_local et parsing | Propriétaires partagés des processus et sorties du pont et du contrôleur. Les quatre parseurs utilisent désormais une seule boucle. Suppression de la liste intermédiaire de compteurs OpenCode. |
| read_bounded_stream | Suppression de la branche spéciale pour les gros blocs. Une seule logique conserve exactement la fin du flux. Parité sur tailles et frontières de blocs. |
| prepare_checkout, checkout_status et snapshot | Réutilisation du propriétaire des observations Git. Une commande de moins par tentative pour lire HEAD et branche. Les contrôles de dépôt commun, scope et worktree subsistent. |
| objective_hash de prepare_checkout | Supprimé après recherche de tous les lecteurs. L’identité de tâche, la base et la politique restent dans la preuve. Anciennes lignes SQLite lisibles. |
| Budget et progression SQLite | Conserver la réservation atomique, partagée par consultation et implémentation. Centraliser aveuglément dans execute casserait la réservation collective du MCP. Aucun second budget. |
| Ancêtres et règles de validation.context | Visiter chaque ancêtre une fois et lire chaque chemin résolu une fois par préparation. Aucun cache inter-tentatives. Les changements externes sont relus. |
| Inventaire | Lire uniquement les profils correspondant aux types demandés, cache borné existant invalidé aussi sur ctime. Pas de cache d’activation native. |
| Planification et correction | Plan intégré au développeur pour contrat explicite mono-fichier, lot unique, paire et absence de publication. Les autres cas gardent le plan indépendant. Les règles et critères complets sont dans le contexte, pas dans un résumé généré. |
| Revue | Audit unique à sept axes toujours obligatoire. Ajout des critères approuvés à ses données. Correction du défaut trouvé par l’auditeur indépendant. |
| ECC | Conserver seulement les trois listes textuelles ciblées. Aucun gain prouvé ne justifie d’autres skills, hooks ou agents. Aucun appel caché. |
| Validation et acceptation | Les formats du pont et des contrôles supplémentaires servent des contrats différents. Ne pas les fusionner au prix de nouvelles conversions. Les commandes obligatoires restent déterministes. |
| Livraison | Les contrôles du SHA, de la base, de l’arbre et du remote restent à chaque frontière. Une information Git précédente n’autorise pas un push. |
| Configuration et documentation | Un seul profil de confiance et le relais existant. Les critères sont facultatifs, planning=full permet de conserver la planification dédiée pour une tâche complexe mono-fichier. Guide d’architecture réécrit autour des propriétaires actuels. |

Le fichier principal conserve 77 fonctions de premier niveau et plusieurs
responsabilités. Il n’a pas été découpé en façades. Les imports différés
bridge/routing/validation restent un couplage réel. Une séparation architecturale
complète et une réduction globale de complexité ne sont pas démontrées.

## Taille et décisions

Lignes / fonctions y compris imbriquées / décisions AST.
Compter une fois If, For, While, IfExp, ExceptHandler, BoolOp et compréhension.
Les scripts de test, mesure et documents sont exclus du code opérationnel,
mais restent visibles dans le diff.

| Fichier | #13 | #14 |
|---|---:|---:|
| agent_orchestrator.py | 1753 / 83 / 567 | 1741 / 83 / 559 |
| capabilities.py | 154 / 5 / 56 | 154 / 5 / 59 |
| cli.py | 125 / 3 / 42 | 125 / 3 / 42 |
| controller.py | 336 / 15 / 119 | 344 / 15 / 125 |
| routing.py | 133 / 5 / 53 | 133 / 5 / 53 |
| validation.py | 155 / 8 / 71 | 168 / 8 / 80 |
| windows_job.py | 30 / 2 / 5 | 30 / 2 / 5 |
| Total | 2686 / 121 / 913 | 2695 / 121 / 923 |

Le cœur perd douze lignes et huit décisions. Le total gagne neuf lignes et dix
décisions pour valider le nouveau contrat et choisir la route. Le bénéfice mesuré
est un appel et une transmission de règles en moins sur les lots éligibles.
Le nombre de fonctions, bases, dépendances et états persistants reste identique.
Il n’y a pas de réduction nette du code opérationnel global.

## Comparatif contrôlé

Quarante lots simulés, cinq répétitions alternées par version et scénario,
même hôte Linux et Python, même fixture #13, mêmes critères, commandes et
résultat attendu. Git, worktrees, SQLite et contrôles sont réels. Les fournisseurs,
la session observée et les verdicts de revue sont simulés. Le candidat ne reçoit
pas de réponses de meilleure qualité que la référence.

Règle synthétique de 8 015 caractères. Simple et reprise écrivent answer=yes.
Complexe modifie aussi other.txt et exécute une deuxième assertion. Correction
écrit d’abord no puis yes dans la même session simulée. Reprise réexécute le même
objectif après livraison et vérifie SHA identique et absence de nouvel appel.

Médianes [minimum–maximum]. Durée autour du contrôleur, CPU de tout le processus
et des enfants par RUSAGE_CHILDREN, préparation et nettoyage inclus. RSS arbre
échantillonné toutes les 5 ms avec psutil dans l’outil de mesure externe.
Les processus très courts peuvent échapper à l’échantillon et les pages partagées
peuvent être comptées plusieurs fois. Lectures réelles de règles comptées par
instrumentation Path.read_bytes. Pas de mesure d’I/O physique ni de lectures
internes aux modèles.
| Scénario | Version | Durée ms | CPU arbre ms | RSS arbre Kio | Appels | Git | Caractères | Copies règles | Lectures règles | Octets règles |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| simple | base | 882 [577–1664] | 923 [827–2326] | 31532 [26160–32508] | 3 | 60 | 17043 | 2 | 1 | 8015 |
| simple | candidate | 879 [548–937] | 970 [825–1339] | 25556 [25540–31892] | 2 | 59 | 9216 | 1 | 1 | 8015 |
| complex | base | 857 [653–1018] | 1004 [921–1149] | 26156 [26148–32496] | 3 | 60 | 17186 | 2 | 1 | 8015 |
| complex | candidate | 788 [642–1094] | 947 [814–1212] | 31360 [25548–31916] | 3 | 59 | 17454 | 2 | 1 | 8015 |
| correction | base | 1057 [846–1597] | 1252 [1044–1601] | 28080 [26160–31932] | 4 | 79 | 17418 [17417–17418] | 2 | 2 | 16030 |
| correction | candidate | 1167 [879–2247] | 1192 [1065–2250] | 27464 [25544–31716] | 3 | 77 | 9591 | 1 | 2 | 16030 |
| resume | base | 1032 [795–1199] | 1285 [1046–1561] | 28072 [26160–32564] | 3 | 70 | 17043 [17042–17043] | 2 | 1 | 8015 |
| resume | candidate | 837 [701–1911] | 1114 [955–2249] | 25556 [25536–31252] | 2 | 69 | 9216 | 1 | 1 | 8015 |

[Mesures brutes](benchmarks/14-local.jsonl).
Le snapshot candidat mesuré utilise exactement les sources finales src.
Les commandes équivalentes se reproduisent avec le script candidat depuis
chaque checkout isolé contenant la fixture test_controller de #13.

```bash
python /chemin/candidat/scripts/benchmark.py --bounded
python /chemin/candidat/scripts/benchmark.py --bounded --complex
python /chemin/candidat/scripts/benchmark.py --bounded --correction
python /chemin/candidat/scripts/benchmark.py --bounded --resume
```

Effectuer cinq répétitions avec ordre tournant, processus neuf, cache système
non purgé. Les distributions sont larges. La correction est plus lente en médiane sur cet essai,
le CPU du lot simple augmente et le RSS du lot complexe augmente. Le gain robuste est le nombre
d’appels (3→2 ou 4→3), les commandes Git (-1 par tentative) et le texte transmis
sur les routes courtes (environ -46 %). La route complexe transmet davantage de
texte pour fournir les critères intégraux à chaque rôle. Les plages de temps et
mémoire se chevauchent. Aucun gain de latence ou de RAM universel n’est revendiqué.

L’essai ciblé de contexte sur 100 fichiers partageant un dossier et deux alias
de la règle racine passe de 201 à 2 inspections de fichiers AGENTS.md et de
4 à 2 lectures. Le texte passe de 25 877 à 9 844 caractères, sans omettre de
contenu distinct. CPU médian de sept séries de vingt préparations
22,788 [19,512–48,717] → 10,503 [7,999–12,215] ms. Le cas usuel sans alias garde
une lecture par tentative. Les corrections relisent les règles pour vérifier
leur fraîcheur et ne les retransmettent pas si la session est confirmée.

Tokens d’entrée, de cache et de sortie, qualité des modèles, workflow direct
avec les deux CLI et campagne native Windows restent NOT_RUN. Le gain ciblé
de 70–80 % de tokens de lecture évitable n’est pas démontré. Caractères et
copies de règles ne sont pas des tokens.

## Contrôles et limites

Les tests hérités couvrent erreurs CLI structurées, quotas et permutation,
verrou commun, reprise, arbre/base déplacés, permissions et publication.
Les nouveaux tests couvrent critères, routes courte/complète, correction,
audit rouge, indépendance absente, session perdue, règles modifiées, compteurs
OpenCode, tampon et lecture ciblée de profils. Python et JS exercent aussi
la route bornée avec de vraies commandes. Une extension inconnue conserve
le contexte commun. Aucun changement de dépôt cible réel.

La première revue indépendante a refusé la route courte parce que ses critères
manquaient dans le prompt d’audit. Ils figurent maintenant dans le contexte
exact du développeur et dans les données de revue. Les seize tests ciblés passent
après correction et la relecture est favorable au périmètre local. Le critère
de séparation architecturale reste partiel.

Appréciation technique locale, sans certification native, 8,0/10 avant et
8,4/10 après. Les appels évitables et les règles redondantes diminuent avec des
protections testées. La taille du cœur, le couplage et la preuve fournisseur
manquante empêchent de soutenir 9/10. Ce jugement ne convertit pas une CI verte
en preuve de qualité native. Les limites de #9/#12 restent ouvertes.

Une seconde revue a reproduit la perte du relecteur après un développement
inline. L’autorevue de secours pouvait alors livrer le résultat court. Ce cas
bloque maintenant avant autorevue, conserve le worktree et reprend sans nouveau
développement au retour du relecteur. Le test vérifie les trois réservations
(développement, revue échouée, revue de reprise) et l’absence de livraison avant
audit indépendant. La nouvelle campagne de mesures utilise cette correction.
