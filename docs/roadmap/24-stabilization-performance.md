# V1.2.2 — Stabilisation : coût, attentes et preuve en réel

## En clair

Le moteur marche avec de fausses IA. Il reste à comprendre pourquoi certaines relectures coûtent très cher, pourquoi Codex est resté six minutes sans répondre, et à vérifier qu'il termine de vraies tâches. **On cherche la cause avant de corriger**, et on ne corrige que ce qui est prouvé.

État : cahier réécrit le 31/12/2026, après la fusion de #22, #23 et #27. Aucun lot réalisé. Suite : #25 (audit à l'aveugle), #26 (corrections et certification).

Les mesures détaillées (F1 à F8) sont dans le [diagnostic d'origine](../archive/roadmap/24-diagnostic-initial.md). Lire seulement la section utile au point traité.

## Règles de travail

- **Aucune note à atteindre.** Seul bloque un défaut majeur prouvé : reproductible, dans un usage prévu, avec une conséquence réelle.
- **Deux audits Codex au total** : un après S2, un à la fin. Un seul contre-audit chacun, limité aux défauts majeurs corrigés. Utiliser `docs/audit.md`.
- Un constat de Codex se vérifie dans le code avant d'être corrigé, ou se réfute avec une preuve.
- **Chaque cause est classée** CONFIRMÉE, avec une reproduction ou une donnée, ou INCONNUE. Une cause inconnue ne donne lieu à aucune correction.
- **Aucun appel réel aux IA par le moteur sans l'accord du mainteneur** pour cet essai précis. S1 et S2 n'en ont pas besoin.
- Réutiliser les mesures et la base existantes. Pas de second système de mesure, d'IA de tri, de budget parallèle ni de nouvelle boucle d'audit.
- Si le cahier et le code se contredisent, le code a raison : corriger le cahier et continuer.

**Hors périmètre** : audit complet du dépôt (#25), nouveaux outils (V1.3), nouveaux fournisseurs (V1.4), serveur et interface. Graphify reste facultatif : aucune économie de tokens ou de temps par tâche n'a été montrée, donc pas de campagne ici.

## S1 — Comprendre, sans appeler d'IA

Sources sur le PC du mainteneur, en lecture seule : `D:\Claude\orchestrator-campagne-20`, `D:\Claude\orchestrator-campagne-22`, les journaux natifs de Codex et les traces des essais réels du 31/12. Ne rien publier de leur contenu brut. Une source absente se note NOT_RUN.

| Question | Ce qu'on sait | À établir |
|---|---|---|
| **Q1. Relectures très chères** (F6b) | Deux relectures Codex à 223 975 et 212 691 tokens, contre 35 721 à 65 098 pour les sept autres. Ce sont les seules avec des recherches web (6 et 4) | Ce qui remplit le contexte : résultats web, nombre de tours, longueur du code. Ces recherches ont-elles servi au verdict ? |
| **Q2. Accès web inégal** | `CLAUDE_TOOLS` ne donne aucun outil web à Claude. Rien dans `src/` ne règle la recherche web de Codex | Est-ce voulu ? Quelle option de la version installée de Codex la règle ? |
| **Q3. Refus peut-être trop sévères** (F6c) | Quatre constats de sécurité sur `partage_fichiers`, dont un propre à Linux. La version refusée passe tous les tests cachés | Reproduire chacun sans IA, puis le classer : légitime, disproportionné ou faux |
| **Q4. Six minutes de silence** (F3) | 358 s sans événement, puis reprise normale. Peu de CPU, peu de tokens | Ce que les journaux permettent de dire. Sinon INCONNUE, sans deviner |
| **Q5. Budget dépassé** (F6a) | +19 % : l'estimation de 75 000 tokens par appel était trop basse, et le total n'était relu qu'entre deux tâches | Le coût réaliste d'un appel, par rôle, à partir des données existantes |
| **Q6. Refus tardifs** (#27) | Une vraie tâche a été bloquée après un appel payé, par une règle que personne n'annonçait | Lister les autres règles qui refusent un travail **après** l'appel. Lesquelles peuvent être annoncées ou vérifiées avant ? |

**Preuve** : une réponse courte par question dans ce cahier, avec sa source et son classement.

## S2 — Corriger ce qui est prouvé

- [ ] **Q6 d'abord** : une règle connue d'avance est dite à l'IA et montrée par la simulation, sans affaiblir la protection.
- [ ] Q1 et Q2, selon la cause : la plus petite correction qui garde une relecture indépendante et complète. Ne pas couper le web à Codex si une recherche utile au verdict est prouvée.
- [ ] Q3 : si des refus sont disproportionnés, préciser la consigne du relecteur : un refus s'appuie sur la demande, un critère approuvé ou un usage prévu. Ne pas l'assouplir pour les vrais défauts.
- [ ] Q4 : montrer à l'utilisateur depuis quand l'IA n'a rien envoyé, si ce n'est pas déjà visible. **Pas de coupure ni de relance automatique** : un silence n'est pas une panne, et la réponse peut déjà être payée.
- [ ] Q5 : corriger l'estimation dans l'outil d'essai. Il relit le total après chaque appel et s'arrête avant de dépasser. Un seul appel peut encore dépasser : le dire, ne pas promettre un plafond exact.
- [ ] Deux refus de suite sur le même point dans une tâche : vérifier que le moteur s'arrête déjà proprement. N'ajouter un mécanisme que si une boucle est reproduite.

Chaque correction a un test qui échouait avant. **Premier audit Codex ici.**

## S3 — Prouver sur de vraies tâches

Préparer sans appeler d'IA, puis **demander un seul accord**, avec le nombre d'appels, l'estimation en tokens et l'état des quotas.

Essai proposé, une seule passe, dans des dépôts temporaires :

| Tâche | Ce qu'elle vérifie |
|---|---|
| Ajout simple avec un test existant nommé | Le cas bloqué avant #27, jusqu'au résultat final |
| Correction de bug avec cas limites | Qualité au premier passage |
| Changement sur trois ou quatre fichiers | Contexte et relecture |
| Tâche en deux étapes, interrompue puis reprise | Reprise sans payer deux fois |

- Plafond : 16 appels, et arrêt si le total approche le nombre de tokens accepté. Ne pas lancer si un quota hebdomadaire dépasse 80 %.
- Relever pour chaque tâche : livrée ou non, corrections, appels, tokens par IA (entrée, cache, sortie), durée utile, attente, interventions humaines.
- Comparer aux essais passés à titre indicatif seulement. Quatre tâches ne prouvent pas une économie.
- Un blocage du moteur arrête l'essai : reproduire avec de fausses IA et corriger. Un nouvel essai demande un nouvel accord.
- La reprise après un **vrai** reset de quota se note si elle arrive naturellement. Ne pas vider un quota exprès ; sinon NOT_RUN.

## S4 — Décider pour les fiches, puis livrer

Seule `limits` a un signal favorable, sur une seule tâche. Les neuf autres n'ont aucune mesure.

- [ ] Relire les dix fiches face aux défauts réellement vus dans les essais : laquelle aurait évité quoi ?
- [ ] Présenter au mainteneur un tableau court : garder et tester, fusionner, ou supprimer, avec une recommandation. **Il décide.** Une fiche jamais utile reste du code à entretenir.
- [ ] Sans preuve, tout reste coupé par défaut. Un essai avec et sans fiche demande un accord séparé.
- [ ] Mettre à jour `docs/README.md` (état de #23, #24 et #27), `CHANGELOG.md`, les guides et la version si le comportement change.
- [ ] Retirer les notes à atteindre des cahiers #25 et #26 quand chacun commencera, sur sa branche.

**Second audit Codex ici.** Suite complète, compilation, lanceur, `git diff --check`, puis CI Windows verte sur le commit final.

La PR est prête quand chaque question a une réponse ou INCONNUE, qu'aucun défaut majeur n'est ouvert et que les essais non faits sont marqués NOT_RUN. Le mainteneur fusionne.

## Suivi

| Lot | État | Preuve ou décision |
|---|---|---|
| S1 — Comprendre | NON_DONE | |
| S2 — Corriger | NON_DONE | |
| S3 — Vraies tâches | NON_DONE | Accord du mainteneur à demander |
| S4 — Fiches et livraison | NON_DONE | |
