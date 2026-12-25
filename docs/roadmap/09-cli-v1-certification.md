# Lot 09 — Commande unique Windows et certification V1

Statut : préparation de développement ; aucun objectif ne doit être considéré réalisé par la seule présence de ce fichier.

## Dépendances

#3 à #8 terminées et fusionnées.

## Périmètre

- Fournir une commande PowerShell simple et réutilisable : chemin du dépôt, prompt, branche autorisée et reprise ; mode sans interface graphique ni nouveau serveur.
- Prévol Python/Git/Codex/Claude/profils, accès authentifiés, chemins, état dépôt et permissions ; mode secours si une IA indisponible.
- Afficher phase, tâche courante, rôle de chaque IA, disponibilité connue et résultats compacts sans compte rendu répétitif.
- Mesurer CPU/RAM, temps de démarrage, coût des appels redondants et durée de boucle ; optimiser seulement les problèmes mesurés et préserver la simplicité.
- Actualiser README et guide Windows, procédure de reprise et désinstallation, limites connues ; exécuter une vraie campagne finale et attester seulement les résultats prouvés.

## Critères d’acceptation

- [ ] Une commande depuis PowerShell lance le workflow avec les CLI locales sur un dépôt isolé ; démontrer reprise, basculement et livraison contrôlée.
- [ ] Matrice Windows/Linux verte ; test bout en bout avec Codex et Claude réels sur Windows si accès disponible, sinon V1 ne peut pas être certifiée intégralement.
- [ ] Tests de régression complets, contrôles Git et CI finale ; rapport avec mesures avant/après et écarts, sans pourcentage inventé.
- [ ] Aucun framework, nouvelle base, GUI ou API payante supplémentaire ; zéro faux statut vert.

## Hors périmètre

Pas d’optimisations spéculatives, pas d’ajout de fournisseurs, pas de modification de Dof-Atlas hors autorisation.

## Règles de réalisation

- Lire les AGENTS.md et documentations du dépôt ; respecter les interfaces et la licence MIT originelles.
- Repartir du main intégrant les dépendances avant de commencer ; repositionner cette PR si sa base transitoire est encore la branche fix/strict-validation.
- Implémenter le périmètre réel, préserver ce qui fonctionne, préférer les scripts déterministes et le plus petit code utile sans dépendance superflue.
- Ne pas déclarer les contrôles absents ou non exécutés comme verts. Tests locaux ciblés puis CI finale ; ne passer Ready qu’après développement et validation locale. Fusion dans l’ordre des dépendances après CI verte réelle et absence de conflit.
- Ne pas toucher main via push direct, ne pas forcer une fusion, ne pas activer d’API facturée. La présente PR est un plan, pas une livraison.
