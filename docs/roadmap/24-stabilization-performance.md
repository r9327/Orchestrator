# V1.2.2 — Stabilisation : coût, attentes et preuve en réel

## En clair

Le moteur marche avec de fausses IA. Il reste à comprendre pourquoi certaines relectures coûtent très cher, pourquoi Codex est resté six minutes sans répondre, et à vérifier qu'il termine de vraies tâches. **On cherche la cause avant de corriger**, et on ne corrige que ce qui est prouvé.

État : cahier réécrit le 31/12/2026, après la fusion de #22, #23 et #27. S1 à S4 réalisés, les deux audits Codex passés. La fusion revient au mainteneur. Suite : #25 (audit à l'aveugle), #26 (corrections et certification).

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
| **Q1. Relectures très chères** (F6b) | Deux relectures Codex à 223 975 et 212 691 tokens, contre 35 721 à 65 098 pour les sept autres de la campagne #22. Ce sont les seules de cette campagne avec des recherches web (6 et 4) | Ce qui remplit le contexte : résultats web, nombre de tours, longueur du code. Ces recherches ont-elles servi au verdict ? |
| **Q2. Accès web inégal** | `CLAUDE_TOOLS` ne donne aucun outil web à Claude. Rien dans `src/` ne règle la recherche web de Codex | Est-ce voulu ? Quelle option de la version installée de Codex la règle ? |
| **Q3. Refus peut-être trop sévères** (F6c) | Dix constats sur `partage_fichiers`, en deux refus (quatre, puis six), dont plusieurs propres à Linux ou FreeBSD. La version refusée passe tous les tests cachés | Reproduire chacun sans IA, puis le classer : légitime, disproportionné ou faux |
| **Q4. Six minutes de silence** (F3) | 358 s sans événement, puis reprise normale. Peu de CPU, peu de tokens | Ce que les journaux permettent de dire. Sinon INCONNUE, sans deviner |
| **Q5. Budget dépassé** (F6a) | +19 % : l'estimation de 75 000 tokens par appel était trop basse, et le total n'était relu qu'entre deux tâches | Le coût réaliste d'un appel, par rôle, à partir des données existantes |
| **Q6. Refus tardifs** (#27) | Une vraie tâche a été bloquée après un appel payé, par une règle que personne n'annonçait | Lister les autres règles qui refusent un travail **après** l'appel. Lesquelles peuvent être annoncées ou vérifiées avant ? |

**Preuve** : une réponse courte par question dans ce cahier, avec sa source et son classement.

### Réponses du 31/12/2026

Aucun appel d'IA. Sources : bases de mesure des campagnes #20 et #22 et des essais du 31/12 (74 appels), journaux natifs de Codex, reproductions locales sous Windows.

**Q1. Relectures chères : CONFIRMÉE.** Sur 28 relectures Codex, les quatre avec recherche web sont les quatre plus chères : 73 833, 86 970, 212 691 et 223 975 tokens. Les 24 autres vont de 35 544 à 65 098, médiane 36 243.
- Chaque tour renvoie tout le contexte. Une relecture sans web fait 3 à 5 tours d'environ 12 000 tokens. Les deux plus chères font 11 tours de 19 000 à 20 000.
- Les quatre citent le code source de Python, lu sur GitHub. Le bac à sable de Codex sous Windows n'a pas le droit de lire le Python installé pour un seul utilisateur (vérifié avec `codex sandbox`, « Accès refusé ») : le web est sa seule voie vers ce code.
- Une recherche a servi à un constat vrai et reproduit (Q3, dossiers Unicode). **Le web reste donc ouvert.** D'autres n'ont rien apporté, par exemple sur FreeBSD.
- INCONNU : la taille exacte des résultats web. Ces relectures ne gardent pas de journal.

**Q2. Accès web inégal : CONFIRMÉE, non voulu.** Codex 0.179 donne un outil web par défaut, avec des consignes qui poussent à vérifier en ligne les affirmations de sécurité et la documentation. Rien dans le code, l'historique ou les guides ne montre un choix, et `docs/configuration.md` laisse croire le contraire. Option de réglage : `web_search` (`disabled`, `cached`, `indexed`, `live`). Claude n'a aucun outil web. INCONNU : le mode exact pris par défaut.

**Q3. Refus trop sévères : CONFIRMÉE pour le second refus.** Chaque constat a été rejoué sur les versions réellement refusées.

| Constat | Reproduit | Classement |
|---|---|---|
| 1.1 Deux dossiers Unicode confondus, fichier voisin lu | Oui | Légitime |
| 1.2 Jonction posée entre le contrôle et l'ouverture | En simulant un autre programme | Disproportionné |
| 1.3 Lien cassé sortant : mauvaise erreur | Oui | Légitime, critère écrit |
| 1.4 Nom donné en `Path` ou en octets | Oui | Disproportionné : le nom est un texte |
| 2.1 Course de renommages sous Linux | NOT_RUN | Disproportionné |
| 2.2 Type d'erreur pendant une course | En simulation | Disproportionné |
| 2.3 `C:a.txt` et flux NTFS | Oui | Disproportionné |
| 2.4 `absent/../a.txt` | Pas de régression sous Windows | Disproportionné |
| 2.5 Volumes réseau ou sans lettre | NOT_RUN | Disproportionné |
| 2.6 Comportement de FreeBSD | NOT_RUN | Hors sujet |

Le premier refus était justifié, le second non. La consigne du relecteur n'exclut ni les autres systèmes, ni les modifications simultanées que la demande n'évoque pas.

**Q4. Six minutes de silence : cause INCONNUE.** Le journal de Codex montre une demande acceptée à 17:01:09 UTC, puis rien jusqu'à 17:07:07. L'identifiant de la réponse reçue porte l'heure 17:07:03 : l'attente a eu lieu avant cette réponse, hors du moteur. File d'attente, relance interne ou réseau : rien ne permet de trancher. Aucune autre pause de plus de 30 s dans les neuf sessions gardées. CONFIRMÉ en revanche : le moteur ne montre pas ce silence à l'utilisateur.

**Q5. Budget dépassé : CONFIRMÉE.** Tokens par appel, cache compris :

| Rôle | Appels | Minimum | Médiane | Maximum |
|---|---|---|---|---|
| Claude, développement | 18 | 42 989 | 53 515 | 78 178 |
| Claude, correction | 10 | 31 379 | 38 471 | 82 360 |
| Claude, relecture | 9 | 16 088 | 32 183 | 40 419 |
| Codex, développement | 9 | 46 383 | 47 436 | 71 760 |
| Codex, relecture sans web | 24 | 35 544 | 36 243 | 65 098 |
| Codex, relecture avec web | 4 | 73 833 | 149 830 | 223 975 |

L'estimation de 75 000 couvrait presque tout, sauf les relectures avec web, jusqu'à trois fois plus chères. Le total n'était relu qu'entre deux tâches.

**Q6. Refus tardifs : CONFIRMÉE.** Reproduits avec de fausses IA. Ces règles refusent un travail déjà payé, sans avoir été annoncées :
- un fichier toujours protégé : `conftest.py`, `.env*`, `build/`, `dist/`, `pyproject.toml`, `.gitignore`, `.github/`, clés, fichiers nommés par une commande approuvée. Cela vaut **même s'il est nommé dans `paths`** ;
- un fichier de règles du projet, ou importé par ces règles ;
- un fichier hors du périmètre ;
- `publish` sans `checks` ou `base_sha`, ou avec une autre adresse : refusé après tous les appels. Corriger la politique change alors l'identité de la tâche, qui ne peut plus reprendre.

Restent tardives, car invisibles d'avance : dépôt Git imbriqué, lien sortant, hook Git qui modifie le contenu, PR ou base déplacée pendant le travail.

## S2 — Corriger ce qui est prouvé

- [x] **Q6 d'abord** : une règle connue d'avance est dite à l'IA et montrée par la simulation, sans affaiblir la protection.
- [x] Q1 et Q2, selon la cause : la plus petite correction qui garde une relecture indépendante et complète. Ne pas couper le web à Codex si une recherche utile au verdict est prouvée.
- [x] Q3 : si des refus sont disproportionnés, préciser la consigne du relecteur : un refus s'appuie sur la demande, un critère approuvé ou un usage prévu. Ne pas l'assouplir pour les vrais défauts.
- [x] Q4 : montrer à l'utilisateur depuis quand l'IA n'a rien envoyé, si ce n'est pas déjà visible. **Pas de coupure ni de relance automatique** : un silence n'est pas une panne, et la réponse peut déjà être payée.
- [x] Q5 : corriger l'estimation dans l'outil d'essai. Il relit le total après chaque appel et s'arrête avant de dépasser. Un seul appel peut encore dépasser : le dire, ne pas promettre un plafond exact.
- [x] Deux refus de suite sur le même point dans une tâche : vérifier que le moteur s'arrête déjà proprement. N'ajouter un mécanisme que si une boucle est reproduite.

Chaque correction a un test qui échouait avant. **Premier audit Codex ici.**

### Fait le 31/12/2026

| Point | Correction |
|---|---|
| Q6 | Le développeur reçoit la liste des fichiers toujours refusés, la simulation montre `locked_paths`. Une politique dont tous les chemins sont protégés, ou dont `publish` est incomplet, est refusée avant tout appel |
| Q1, Q2 | Web gardé pour Codex. Consigne : seulement pour un fait dont dépend le verdict et que le dépôt ne montre pas. Guide corrigé. **Effet sur le coût NOT_RUN** : S3 le montrera |
| Q3 | Un autre système, ou un autre programme qui modifie les fichiers en même temps, ne compte que si la demande ou le dépôt le prévoit |
| Q4 | Message après chaque minute de silence, plus long silence gardé avec l'appel. Aucune coupure ni relance |
| Q5 | `essai_reel.py` relit le total avant chaque appel, avec une estimation par rôle. Un seul appel peut encore dépasser |
| Deux refus de suite | Aucune boucle : avec le même constat à chaque relecture, la tâche s'arrête à sa limite d'appels, et une reprise n'en paie pas d'autre. Rien n'a été ajouté |

### Premier audit Codex et son contre-audit

| Audit | Majeurs annoncés | Décision |
|---|---|---|
| Premier | 10 | 9 corrigés, chacun avec un test. 1 réfuté : une mise à jour du moteur entre un verdict et sa lecture fait relire, car la réponse gardée est liée à la question exacte. C'est voulu et cela existait déjà |
| Contre-audit | 5 | 2 corrigés : test caché du lot 4 trop souple, quota hebdomadaire illisible. 3 réfutés : deux visent des dossiers d'essai créés par une version jamais publiée, un vise un silence qui dépasse la minute de 0,25 s |

Le défaut le plus utile : un dossier approuvé et cité tel quel par une commande (`discover -s src/`) était refusé à tort par la nouvelle vérification.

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

### Autorisé le 31/12/2026

Le mainteneur autorise une seule passe : 16 appels, 800 000 tokens prévus, quotas vérifiés avant chaque appel, 80 % au plus du quota hebdomadaire, aucune dépense hors abonnement. L'essai se lance sur le PC Windows du mainteneur, seul endroit où les deux IA sont connectées.

L'outil ne lisait le quota hebdomadaire qu'au départ. Il le relit maintenant avant chaque appel. Limite : Claude ne donne le sien que pendant un appel, donc vérifier `/usage` avant de lancer.

Le mainteneur autorise ensuite à dépasser 80 % pour cette passe (`stabiliser --semaine 100`), la réinitialisation étant proche. Les plafonds d'appels et de tokens ne changent pas, et les refus réels des fournisseurs arrêtent toujours l'essai.

Commande : `python scripts/essai_reel.py --dossier DOSSIER stabiliser`. Elle prépare les dépôts, les vérifie sans IA, puis lance les quatre tâches une fois.

| Tâche | Lot de l'outil | Appels sans correction | Tokens estimés |
|---|---|---|---|
| Ajout simple, test existant nommé | 4 | 2 | 90 000 |
| Bug d'arrondi avec cas limites | 1 | 2 | 90 000 |
| Remise sur quatre fichiers | 5 | 3, dont un plan | 125 000 |
| Deux étapes, coupées puis reprises | 6 | 5, dont une relecture perdue par la coupure | 215 000 |
| **Total** | | **12** | **environ 520 000** |

- Estimation : médianes de Q5. Une correction ajoute 2 appels et environ 75 000 tokens. Avec deux corrections : 16 appels et environ 670 000 tokens.
- Plafonds : 16 appels et 800 000 tokens. Une relecture de Codex avec recherche web peut encore dépasser à elle seule.
- Répété en entier avec de fausses IA : quatre tâches livrées, 12 appels, coupure pendant la relecture puis reprise sans redemander le code.
- À relever en plus : nombre de recherches web de Codex et coût de ces relectures, pour Q1.

### Résultat : les quatre tâches livrées, en deux parties

**Ce n'est pas une campagne homogène.** Le lot 4 a tourné sur le commit `8044992`. Le lot 1 a échoué sur ce même commit, l'essai s'est arrêté, le moteur a été corrigé, puis le mainteneur a autorisé la reprise. Les lots 1, 5 et 6 ont tourné sur `78a146c`. Le lot 4 n'a pas été rejoué.

| Tâche | Commit | Développeur, relecteur | Livrée | Corrections | Appels | Tokens Claude | Tokens Codex | Durée |
|---|---|---|---|---|---|---|---|---|
| Lot 4, ajout simple | `8044992` | Claude, Codex | Oui | 0 | 2 | 78 410 | 49 323 | 43 s |
| Lot 1, arrondi, premier essai | `8044992` | Codex, aucun | **Non** : bac à sable de Codex en panne | - | 1 | 0 | 59 383 | 20 s |
| Lot 1, arrondi, repris de zéro | `78a146c` | Claude, Codex | Oui | 0 | 2 | 45 480 | 50 878 | 53 s |
| Lot 5, quatre fichiers | `78a146c` | Codex, Claude | Oui | 0 | 3, dont un plan | 84 245 | 66 619 | 64 s |
| Lot 6, deux étapes et coupure | `78a146c` | Codex, Claude | Oui | 0 | 5, dont un perdu par la coupure | 67 480 | 123 834 | 91 s |

- **Total : 13 appels sur 16, 625 652 tokens mesurés.** L'appel coupé n'a pas de compteur. L'outil le compte pour 85 000, soit 710 652 sur 800 000. L'échec est compris.
- Tests cachés réussis et aucun fichier hors périmètre pour les quatre tâches livrées.
- Entrée, sortie : Claude 266 164 et 9 451 tokens, dont 238 882 relus en cache et 27 248 écrits. Codex 345 086 et 4 951, dont 285 981 relus en cache.
- Quota hebdomadaire : Codex de 45 à 46 %, Claude de 78 à 79 %. Aucune dépense hors abonnement.
- Interventions : une, la reprise autorisée après la correction. Aucune pendant les tâches. Aucune attente de quota.
- Reprise après coupure : la relecture a été relancée, le code n'a été demandé qu'une fois par étape.
- Plus long silence : 13 s. Les six minutes de Q4 ne se sont pas reproduites.
- Aucune recherche web dans les deux relectures de Codex, à 49 323 et 50 878 tokens. C'est cohérent avec Q1, mais deux petites tâches ne prouvent pas l'effet de la nouvelle consigne.
- **Limite du lot 4** : le bac à sable était déjà en panne. Codex a relu sur le diff fourni, sans pouvoir ouvrir de fichier, et l'a écrit dans son verdict. Cette relecture ne suffisait pas : elle a été refaite, voir ci-dessous.
- Reprise après un vrai reset de quota : NOT_RUN.

### Lot 4 relu avec le bac à sable réparé : PASS

Le mainteneur a refusé de clore S3 sur la première relecture du lot 4 et a autorisé un appel de plus. Aucun développement n'a été refait : le moteur, au commit `8dedef3`, a reçu les fichiers déjà livrés, a relancé les tests, puis a demandé une nouvelle relecture à Codex. Le code relu est identique, arbre Git `5a81431`.

- **Ce que Codex a pu faire** : ouvrir `texte.py`, `tests/test_visible.py` et `AGENTS.md`, chercher tous les appels de `raccourcir`, comparer les tests existants à leur version d'origine, vérifier le périmètre. Six commandes réussies.
- **Verdict** : aucun défaut. Les huit points du critère sont vérifiés un par un avec des valeurs.
- **Ce qu'il n'a pas pu faire** : lancer Python, installé pour un seul utilisateur et donc interdit au compte du bac à sable. C'est une limite connue, sans rapport avec la panne. Le moteur a lancé les tests visibles, l'outil d'essai les tests cachés : réussis.
- **Vérification locale, sans IA** : 784 combinaisons de texte, limite et suite respectent les critères, et rien ne change sans le paramètre. Les tests livrés détectent six erreurs volontaires sur six.
- **Différence avec une relecture ordinaire** : une consigne ajoutée demandait d'ouvrir les fichiers et de vérifier chaque point du critère. Cette relecture ne mesure donc pas le coût habituel.
- **Coût en plus** : 1 appel, 40 274 tokens (38 889 en entrée, dont 35 295 relus en cache, et 1 385 en sortie), 35 s.

**Nouveau total de S3 : 14 appels sur 16, 665 926 tokens mesurés**, soit 750 926 sur 800 000 avec l'estimation de l'appel coupé. Le tableau ci-dessus garde les 13 premiers appels.

### Cause du blocage du lot 1 : CONFIRMÉE

Codex a demandé le contenu de `calcul.py` parce qu'**aucune commande ne pouvait démarrer**. Il a essayé quatre fois, avec PowerShell puis `cmd`, et a reçu à chaque fois `runtime registration requires a client in the service's installed package family`.

- **Déclencheur, environnement Windows** : l'essai a été lancé depuis l'application de bureau de Codex. Elle définit `CODEX_WINDOWS_REGISTERED_CORE` pour sa propre copie de Codex. Le Codex installé à part en hérite et se fait refuser par le service de l'application. Reproduit sans IA, avec le même message, par `codex sandbox` et cette variable. Que le lanceur l'ait reçue est déduit de ce message et de la marque `codex_work_desktop` de la session.
- **Premier défaut du moteur** : il transmettait cette variable. Elle est maintenant retirée. Le bac à sable reste actif et inchangé.
- **Second défaut du moteur** : sa vérification gratuite avant l'appel a vu l'échec, mais ne reconnaissait que `CreateProcess`. L'appel payant est parti. Toute réponse `windows sandbox failed` arrête maintenant la tâche avant l'appel.
- **Écartés** : le modèle, la consigne, les permissions et le worktree. Le même worktree fonctionne dès que la variable est absente.

Un test pour chaque défaut, en échec avant la correction. La reprise a été lancée exprès avec la variable posée : 47 démarrages dans le bac à sable de Codex, aucun refus.

## S4 — Décider pour les fiches, puis livrer

Seule `limits` a un signal favorable, sur une seule tâche. Les neuf autres n'ont aucune mesure.

- [x] Relire les dix fiches face aux défauts réellement vus dans les essais : laquelle aurait évité quoi ?
- [x] Présenter au mainteneur un tableau court : garder et tester, fusionner, ou supprimer, avec une recommandation. **Il décide.** Une fiche jamais utile reste du code à entretenir.
- [x] Sans preuve, tout reste coupé par défaut. Un essai avec et sans fiche demande un accord séparé.
- [x] Mettre à jour `docs/README.md` (état de #23, #24 et #27), `CHANGELOG.md` et les guides.
- [x] Version 0.5.1.
- [ ] Retirer les notes à atteindre des cahiers #25 et #26 quand chacun commencera, sur sa branche.

### Les dix fiches face aux huit refus réels

Refus relevés dans les campagnes #20 et #22 : `taille` (1), `journal` (3), `plages` (2), `partage_fichiers` (2). Ce sont les seules preuves disponibles.

| Fiche | Ce qu'elle aurait évité | Recommandation |
|---|---|---|
| `limits` | Quatre refus sur huit : `taille` et `journal` (valeur nulle, argument vérifié trop tard, arrondi). Rien sur `plages` | **Garder et tester** |
| `security` | Peut-être une partie du premier refus de `partage_fichiers`. Jamais essayée | **Garder et tester** : le sujet le plus risqué |
| `diagnosis` | Rien. Les bugs des essais ont été corrigés sans elle | **Garder et tester**, en y fusionnant `performance` |
| `failures` | L'erreur mal choisie d'un lien cassé, au plus | **Fusionner dans `limits`** : une ou deux lignes sur les erreurs |
| `performance` | Rien | **Fusionner dans `diagnosis`** : mesurer avant et après |
| `simplification` | Rien. Répète en partie la consigne commune et `AGENTS.md` | **Supprimer** |
| `web_ui` | Rien. Aucun essai avec une interface | **Supprimer** |
| `qt` | Rien. Aucun essai avec Qt | **Supprimer**, sauf si le mainteneur développe avec Qt |
| `sqlite` | Rien | **Supprimer**, sauf projet SQLite prévu avec Orchestrator |
| `windows` | Rien | **Supprimer**, sauf projet PowerShell prévu avec Orchestrator |

### Décision du mainteneur, appliquée le 31/12/2026

Garder `qt`, `sqlite`, `windows` et `web_ui`, car Orchestrator servira sur plusieurs technologies, dont Dofus Atlas. Le reste suit la recommandation. **Il reste sept fiches**, toujours coupées par défaut.

| Fiche | Ce qui a été fait |
|---|---|
| `limits` | Reçoit de `failures` ses mots et deux lignes : erreur attendue seulement, état après un échec au milieu. 1 159 octets |
| `diagnosis` | Reçoit de `performance` ses mots et une ligne : mesurer avant et après, corriger ce qui domine. 1 144 octets |
| `simplification` | Supprimée. La consigne commune demande déjà le plus petit changement complet, la réutilisation, les appelants et les tests à jour. Le relecteur juge déjà code mort, doublons, complexité, régressions et tests modifiés. Perdu : le rappel qu'une recherche sans résultat ne prouve pas qu'un nom public est inutilisé |
| `qt`, `sqlite`, `windows`, `web_ui` | Inchangées. Un test vérifie qu'elles ne partent jamais sur une tâche sans rapport |

**Changement à connaître** : `limits` et `diagnosis` vont au développeur seul. Le relecteur ne reçoit donc plus de conseil quand le diff contient `except` ou `catch`. L'élargir au relecteur aurait envoyé `limits` à chaque demande qui parle de limite, sans preuve d'utilité.

Le sélecteur est le même, avec trois entrées de moins. Coût d'une fiche, valeur ou économie : **aucune mesure réelle**.

### Cohérence de #25 et #26

Vérifiée, sans modifier leurs branches. Passages contraires à la livraison sans note, à retirer quand chacun commencera :

| Cahier | Passage |
|---|---|
| #25, A3 ter | « score global et axes, critères de complexité 10/10 » |
| #25, A4 | « Noter global et axes, grille de complexité binaire » et « si seuils permanents » |
| #26, C1 | « baisser les seuils […] pour un meilleur score » |
| #26, C2 | « seuils AGENTS.md : au moins 9,5/10, aucun axe sous 9 […] complexité 10/10 ». AGENTS.md ne contient plus ces seuils |
| #26, C3 | « scores des axes et complexité » |
| #26, description de la PR | « complexité 10/10, note globale >=9,5/10, aucun axe sous 9 » |

#25 cite aussi l'option ECC, retirée par #23. Le reste est cohérent : audit en lecture seule, contre-audit limité aux défauts majeurs, aucun appel réel sans accord. La #21 se fusionne sans conflit avec cette branche.

### Second audit Codex, sur `e1a9d39`

Quatre défauts majeurs annoncés. Trois confirmés, tous dans l'outil d'essai, un non reproduit.

| Constat | Vérification | Suite |
|---|---|---|
| Un refus `CreateProcess` sans `windows sandbox failed` laisse partir l'appel | **Non reproduit** : le vrai Codex 0.179 écrit toujours `windows sandbox failed`, dans les deux modes de bac à sable essayés et en lecture seule | L'ancien motif est quand même remis, il avait été retiré sans raison |
| Un quota hebdomadaire de Claude déjà réinitialisé bloque encore l'essai | Confirmé | Une mesure dont la date de réinitialisation est passée ne compte plus |
| Un appel refusé puis un appel interrompu, sur la même tâche, comptent pour un seul | Confirmé. Le total de S3 n'est pas touché : aucun refus de quota | Le moteur note l'appel qui a rendu sa place, l'outil en tient compte |
| `stabiliser` finit en succès malgré un test caché raté ou une coupure non exercée | Confirmé. Le résultat de S3 n'est pas touché : relu avec le nouveau contrôle, les quatre tâches passent | L'outil relit la preuve des quatre tâches et finit en erreur |

**Contre-audit unique, sur `a9908fb`** : trois corrections tiennent. La troisième est contestée pour un appel refusé avant la mise à jour et un appel perdu sur la même tâche. **Réfuté** : l'outil recrée toute tâche dont la version du moteur a changé, vérifié en l'exécutant. La base de S3 ne contient aucun appel refusé.

Mineurs, laissés tels quels : `locked_paths` ne liste pas un fichier protégé situé sous un dossier approuvé ; il peut annoncer un verrou calculé sur l'ensemble des étapes ; un silence de 60 à 61 secondes peut ne pas être affiché ; le test caché du lot 6 accepte un fichier de test vide.

**À la livraison.** Suite complète, compilation, lanceur, `git diff --check`, puis CI Windows verte sur le commit final.

La PR est prête quand chaque question a une réponse ou INCONNUE, qu'aucun défaut majeur n'est ouvert et que les essais non faits sont marqués NOT_RUN. Le mainteneur fusionne.

## Suivi

| Lot | État | Preuve ou décision |
|---|---|---|
| S1 — Comprendre | DONE | Q1, Q2, Q3, Q5, Q6 confirmées ; cause de Q4 INCONNUE. Voir « Réponses du 31/12/2026 » |
| S2 — Corriger | DONE | Six points traités, premier audit et contre-audit passés. Effet des consignes sur le coût : NOT_RUN |
| S3 — Vraies tâches | DONE | Quatre tâches livrées et relues, 14 appels, un échec corrigé en cours de route, lot 4 relu une seconde fois. Plusieurs commits : voir « Résultat » |
| S4 — Fiches et livraison | DONE | Fiches, documentation, second audit et contre-audit. 807 tests locaux, 0 échec, 9 ignorés. CI Windows : voir les contrôles du dernier commit de la PR |
