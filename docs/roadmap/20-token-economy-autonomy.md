# 20 — V1.1.2 : économie de tokens et autonomie

Cahier à relire avant tout développement : rien n'est codé. Il reprend le plan de performance du [cahier #19](19-full-audit-certification.md#lot-séparé--performance-plan-rien-nest-développé), qui garde le détail des mesures. Les seuils et la méthode d'audit permanents restent dans [AGENTS.md](../../AGENTS.md).

## But

Tenir les sessions les plus longues possible avec Claude et Codex : dépenser moins de tokens par tâche livrée, et continuer sans intervention quand un quota se recharge.

## Préalable

L'audit final de #19 attend encore le PASS de Codex. Le lancer sur le commit de `main` avant le premier lot, et corriger d'abord un éventuel défaut majeur.

## Lots

| Lot | Changement | Preuve exigée |
|---|---|---|
| L1 (P1) | Donner au développeur, dès le départ, les critères du relecteur | Moins de lots refusés à la première relecture |
| L2 (P2) | À la seconde relecture, joindre les remarques précédentes et ce qui a changé depuis | Seconde relecture plus courte, défaut volontaire toujours trouvé |
| L3 (P4) | Donner d'emblée au développeur les petits fichiers utiles, avec une taille bornée | Moins d'étapes et de cache lu par appel, à rôles égaux |
| L4 | Attendre la remise à zéro d'un quota puis reprendre seul. `quota_wait_seconds` est limité à 3 600 s, moins qu'une fenêtre de cinq heures | Quota épuisé puis rechargé, simulé : reprise sans perte ni appel en double. Date de remise à zéro inconnue : arrêt expliqué |
| L5 | Adapter le budget d'appels au nombre de lots. Il est de 4 appels par tâche par défaut et se règle à la main | Série de plusieurs lots menée au bout ; plafond toujours fixe et affiché avant le premier appel |
| L6 (P3) | Rendre `pipeline` plus simple à utiliser pour des tâches indépendantes, sans l'imposer | Série réelle plus courte, mêmes tests cachés réussis |

L1 à L3 portent sur les tokens, L4 à L6 sur l'autonomie. Un lot sans gain mesuré est retiré.

## Critères de réussite

- Une série de tâches sur un vrai projet, comparée avant et après, à modèles, efforts et rôles égaux : tâches justes, défauts échappés, durée, tokens, appels et interventions humaines.
- Qualité au moins égale : aucun défaut de plus, aucun test ni contrôle retiré.
- La porte E7 de #19 reste tenue : 15 % de durée au plus par rapport à la paire directe.
- Aucune dépense hors abonnement ; un quota inconnu ne vaut jamais une autorisation.
- Suite complète, audit indépendant et CI Windows verte sur le candidat exact.

Les essais avec de vraies IA demandent l'accord du mainteneur, avec le nombre d'appels estimé.

## Hors périmètre

- Skills (V1.2), multi-IA (V1.4), serveur local (V1.7) et interface (V2.0).
- P5 (règles tirées des défauts répétés), P6 (conseil sur le développeur) et P7 (relecture légère) : à revoir après la mesure de L1 à L3.
- Nouvel outil, agent ou dépendance.

## Suivi

| Étape | État |
|---|---|
| Cahier relu par le mainteneur | TODO |
| Audit final de #19 | TODO |
| L1 à L6 | TODO |
| Série réelle, avant et après | NOT_RUN |
| Audit indépendant et CI Windows | NOT_RUN |
