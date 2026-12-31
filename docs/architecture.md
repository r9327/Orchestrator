# Architecture

Un seul moteur Python local et un seul journal SQLite. Les permissions, la branche, les fichiers autorisés et les commandes de validation viennent d'une politique de confiance. Les CLI gardent leur connexion et leur modèle. Le contrôleur n'appelle que Codex et Claude.

Chemin d'une demande : `cli` lit la politique, `controller` déroule les étapes, `routing` donne les rôles, `engine` appelle le développeur dans un worktree et lance les contrôles, `controller` demande la relecture à l'autre IA, puis `workspace` intègre l'arbre approuvé.

## Qui fait quoi

| Module | Responsabilité |
|---|---|
| settings | Réglages des IA, arguments natifs, limites et politique de confiance |
| process | Sorties bornées, annulation et nettoyage des processus, pour les IA, Git et les tests. Sous Windows, windows_job lie chaque commande à un objet qui meurt avec le moteur |
| store | Budget, état des tâches, journal des appels et reprise, dans une base SQLite privée |
| cli_events | Un seul décodage des événements natifs : réponse, compteurs, session, limites |
| workspace | Un seul écrivain par dépôt Git, worktree, base et périmètre, preuve enregistrée, intégration de l'arbre exact. `observe` est la seule lecture des changements et des marques sur laquelle une décision repose. La reprise d'une livraison interrompue compare aussi HEAD seul |
| engine | Un appel d'IA, puis un développement avec ses contrôles : ouvrir l'étape, appeler le développeur, juger l'appel, lancer les contrôles |
| pipeline | Facultatif : écrire l'étape suivante, si elle est indépendante, pendant la relecture en cours |
| validation | Règles applicables, vérification de la politique et commandes du projet, sans IA |
| search | Lignes qui utilisent une définition modifiée, voisins d'un changement, fichiers dont parle une demande. Recherche de texte, sans résoudre les modules : une définition renommée est signalée, pas suivie. Des indices de lecture, jamais une preuve. Elle couvre tous les fichiers suivis, sauf ceux qui pourraient contenir un secret : `paths` limite ce qu'une tâche écrit, pas ce que son relecteur doit voir |
| tools | Programmes locaux facultatifs, aujourd'hui ast-grep et Gitleaks : lancés hors du dépôt, aucune réponse en cas d'échec |
| library_docs | Documentation publique demandée par la politique : le seul accès réseau hors des IA, de GitHub et des pages de quota |
| capabilities | Noms et drapeaux des outils déclarés, jamais leurs réglages. Mots des sujets sensibles |
| skills | Facultatif : le choix de deux fiches de conseils vérifiées au plus, pour le développeur ou le relecteur. Règles locales, aucun appel |
| metrics | Durée de chaque opération locale, processeur et mémoire du moteur et de ses commandes, activité vue dans les événements. Noms et nombres seulement |
| quota_sources, quota_state | Lecture des fenêtres d'abonnement, et seul enregistrement des fenêtres, des comptes et des refus |
| routing | Vérification de l'abonnement, disponibilité observée, un seul choix du développeur et du relecteur |
| controller | Plan si besoin, développeur, contrôles, relecture sur sept sujets, corrections et publication autorisée |
| cli, Orchestrator.ps1 | Politique, demande, reprise, état et relais d'installation |

## Règles de structure

- Les imports ne forment aucun cycle. `settings`, `metrics` et `process` ne dépendent pas du contrôleur. `store`, `cli_events`, `workspace` et les modules de quota servent `routing` et `validation`, puis viennent `engine`, `pipeline`, `controller` et la commande.
- Une décision a un seul propriétaire : `validation.audit_passed` pour une approbation, `routing.choose` pour les rôles, `store.reserve_agent_calls` pour le budget, `workspace.require_proof` pour une validation enregistrée.
- Un état aussi. `store` est seul à lire et écrire l'état des tâches et le budget, `quota_state` les fenêtres, les comptes et les refus. La phase d'une tâche avance avec le travail : `engine` pendant le développement, ses contrôles et son intégration, `controller` quand une relecture échoue ou qu'une preuve expire, `pipeline` pour l'étape écrite en avance.
- Le registre des processus, les annulations et la configuration du moteur restent des états de module, protégés par des verrous là où deux appels peuvent tourner ensemble.

## Déroulement d'une étape

Le contrôleur fixe périmètre, critères et contrôles avant le développeur. Un plan court peut être réuni au développement dans les cas que vérifie `controller.short_plan` ([détail](configuration.md#plan-et-critères)). Le relecteur examine l'arbre exact qui a été validé. Le même budget couvre essais et relectures. Une relecture refusée ou sans preuve n'autorise aucune intégration. Une IA qui a écrit une partie de la livraison ne peut jamais l'approuver : si l'autre n'est pas disponible, le travail validé attend.

Avec `pipeline`, le développeur de la première étape écrit la deuxième dans son propre worktree et son propre état, pendant que l'autre IA relit la première. Une fois la première approuvée et enregistrée, Git fusionne la deuxième sur ce commit, puis elle est contrôlée et relue comme une partie de l'ensemble. Un conflit, un chemin hors de l'étape ou un worktree changé entre-temps arrête la fusion et garde le travail. Si la première reste bloquée, l'appel qui a écrit la deuxième est perdu.

Une tâche a un seul contrôleur à la fois : il tient un petit fichier à côté de la base jusqu'à sa fin, et un second est refusé aussitôt. L'étape suivante ne part que du commit approuvé. Sous Windows, une IA s'arrête avec son contrôleur. Ailleurs, une IA qui survit à un contrôleur tué garde le verrou du dépôt, et une reprise est refusée jusqu'à sa fin.

Une session reprise ne renvoie pas les règles et le plan inchangés, seulement si un vrai identifiant de session a été vu et que l'empreinte du contexte correspond. Une nouvelle IA ou une session perdue reçoit tout de nouveau. Les règles sont relues à chaque essai : aucun cache durable n'est à invalider.

## Limites

Un worktree sépare des modifications ordinaires, ce n'est pas un bac à sable du système. Les exécutables, les hooks Git et les commandes de validation doivent être fiables. Le moteur ne lance ni API de modèle, ni apprentissage en arrière-plan, ni service distant. Un compteur que la CLI ne donne pas reste inconnu.
