# Lot 06 — Quotas adaptatifs, inversion des rôles et mode secours

Statut : préparation de développement ; aucun objectif ne doit être considéré réalisé par la seule présence de ce fichier.

## Dépendances

#5 (reprise/handoff) et #4 (développeur unique).

## Périmètre

- Utiliser GPT/Codex comme orchestrateur et Claude comme développeur par défaut ; rendre les rôles interchangeables uniquement à la frontière d’un lot.
- Observer les limites et heures de réinitialisation via les interfaces officielles ou événements réellement fournis par les CLI ; si indisponibles, traiter les refus de quota et prévoir un signal manuel. Ne jamais deviner un solde à partir du nombre de tokens.
- Lorsque le développeur approche d’une limite documentée ou reçoit un refus de quota, permuter les rôles si l’autre IA est disponible ; éviter les oscillations par une règle simple et un délai de récupération adapté.
- Si une IA est indisponible, poursuivre avec l’autre en mode secours et contrôles locaux ; si aucune n’est disponible, sauvegarder et reprendre après la prochaine réinitialisation pertinente.
- Conserver les connexions aux abonnements natifs ; aucun achat de crédits supplémentaire ; affichage lisible des disponibilités et raison du basculement.

- Surveiller les deux rôles, y compris si c’est l’orchestrateur qui ne peut plus répondre. Le contrôleur local reprend le pilotage avec l’autre CLI sans attendre une instruction de l’IA indisponible ; distinguer quota, authentification, réseau et panne CLI.
- En mode secours, la même IA peut planifier puis implémenter séquentiellement, sans faux audit indépendant ; signaler le contrôle croisé absent et appliquer les validations déterministes. Si les critères imposent un second avis, conserver le statut bloqué.
- Au prévol, vérifier l’utilisation de l’authentification par abonnement ; refuser toute substitution nécessitant une API facturée ou une activation de dépenses supplémentaires. Si la date de reset est inconnue, attendre de manière bornée ou demander une indication manuelle.

## Critères d’acceptation

- [ ] Tests simulés : deux IA disponibles, Claude limité, Codex limité, quota inconnu, une seule IA, les deux épuisées, réinitialisation, erreur non liée au quota.
- [ ] Aucune inversion pendant une écriture active ; état et handoff préservés ; pas de tentatives répétitives avant un reset connu.
- [ ] Un quota inconnu reste inconnu ; pas d’API non autorisée, pas de contournement des limites, pas de bascule vers une API facturée.
- [ ] Exécution réelle avec les abonnements locaux lorsque possible, sinon limite clairement documentée.

- [ ] Simulation de panne/quota du lead lui-même : reprise autonome avec l’autre IA ; mode secours sans prétendre avoir effectué une revue croisée.
- [ ] Test de panne réseau/authentification distincte d’un quota, refus d’un mode facturé non autorisé, réinitialisation inconnue sans boucle de tentatives.

## Hors périmètre

Pas de cible mathématique 50/50, pas de polling agressif, pas de routage sophistiqué ou troisième fournisseur.

## Règles de réalisation

- Lire les AGENTS.md et documentations du dépôt ; respecter les interfaces et la licence MIT originelles.
- Repartir du main intégrant les dépendances avant de commencer ; repositionner cette PR si sa base transitoire est encore la branche fix/strict-validation.
- Implémenter le périmètre réel, préserver ce qui fonctionne, préférer les scripts déterministes et le plus petit code utile sans dépendance superflue.
- Ne pas déclarer les contrôles absents ou non exécutés comme verts. Tests locaux ciblés puis CI finale ; ne passer Ready qu’après développement et validation locale. Fusion dans l’ordre des dépendances après CI verte réelle et absence de conflit.
- Ne pas toucher main via push direct, ne pas forcer une fusion, ne pas activer d’API facturée. La présente PR est un plan, pas une livraison.
