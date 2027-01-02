# Comparatif des maquettes iPhone : GPT et Claude

Comparaison du 02/01/2027 entre [gpt.html](gpt.html) (commit `3ff5cd7`) et [claude.html](claude.html), cinquième version.

**À lire d'abord.** Ce comparatif est écrit par Claude, auteur d'une des deux maquettes. La version Claude a été commitée avant l'ouverture de la version GPT : l'ordre des commits le montre. Les notes restent un jugement.

**Deux passages pour Claude.** La première version, `c69ce8b`, est indépendante. Le mainteneur attendait mieux que ses 64,5 : la deuxième corrige les défauts relevés ci-dessous, après lecture de la version GPT. GPT n'a pas eu de deuxième passage. Pour une comparaison à égalité, lire la première colonne Claude. Chaque point ci-dessous se vérifie en ouvrant les fichiers.

## En bref

| Critère | GPT | Claude, 1re version | Claude, 2e version |
|---|---:|---:|---:|
| Design professionnel | 6,5 | 8,5 | 9 |
| Ergonomie iPhone | 7 | 8 | 8,5 |
| Navigation et menus déroulants | 6 | 8,5 | 9 |
| Précision des statistiques | 5,5 | 9 | 9 |
| Exhaustivité fonctionnelle | 4 | 9 | 9 |
| Respect de la roadmap | 7,5 | 8 | 8,5 |
| Simplicité d'utilisation | 8,5 | 7 | 8 |
| Maîtrise de la complexité | 9 | 6,5 | 6,5 |
| **Total sur 80** | **54** | **64,5** | **67,5** |

- **GPT est la plus simple.** Tout se comprend en une minute. Il lui manque une grande partie du cahier, surtout dans les statistiques et GitHub.
- **Claude est la plus complète et la plus précise.** Elle demande plus d'apprentissage et son code est six fois plus gros.

Le total ne désigne pas un gagnant à lui seul : les huit critères pèsent autant, alors que votre cahier donne la priorité aux statistiques.

## Ce que la deuxième version change

| Défaut de la première | Correction | Critère |
|---|---|---|
| Accueil de 1 577 pixels | 1 146 pixels : contrôles résumés en une ligne, file repliée, bloc « Aujourd'hui » retiré | Ergonomie, simplicité |
| Écran Tokens de 3 010 pixels | Environ 2 100 : rôles, fiches par IA et appels repliés | Simplicité |
| Page d'une mission longue | Objectif, lots et configuration passent dans un onglet « Infos » | Navigation |
| Pistes non expliquées | Légende sur la page de la mission | Design |
| Bande de simulation trop présente | Plus fine et unie | Design |
| Alertes accessibles à deux endroits | Une seule entrée, la cloche | Navigation |
| Barre de quota remplie par l'utilisé, texte sur le restant | Les deux disent l'utilisé, le restant est en dessous | Ergonomie |
| Gravité des défauts présentée comme acquise | Mention « À ajouter au moteur » | Roadmap |

La complexité garde sa note : le fichier n'a pas maigri.

## Troisième version, après l'essai du mainteneur

Retour du mainteneur : trop complexe, et le premier bloc de l'accueil ne se comprend pas. Ce retour contredit la note de 8 que Claude s'était donnée en simplicité. **La troisième version n'est donc pas notée par Claude : c'est à l'essai d'en juger.**

| Avant | Maintenant |
|---|---|
| Un tableau de quatre états en haut de l'accueil | Une phrase : « Tout fonctionne », ou ce qui ne va pas |
| Trois pistes de couleur et quatre chiffres dans la mission | Une phrase, « Claude corrige le code », puis « Avant » et « Ensuite » |
| Modèle, effort, tokens, branche et contrôles toujours visibles | Repliés dans « Détails techniques » |
| Statistiques ouvertes sur un écran de plus de 2 000 pixels | Une page de cinq lignes, un chiffre par sujet, le détail au toucher |
| Pistes de couleur sur l'accueil | Déplacées dans l'onglet « Infos » de la mission, avec leur légende |

Aucune fonction n'est retirée.

## Quatrième version, accordée par le mainteneur

Le mainteneur juge la troisième version bien meilleure. La quatrième étend la simplification aux autres pages et ajoute trois manques. Elle n'est pas notée non plus.

| Sujet | Changement |
|---|---|
| Mission terminée | Ce qui est fait, ce qui vous revient et la mission suivante, avec « Voir le résultat » |
| Nouvelle mission | La demande d'abord, puis le projet. Le reste est dans « Options » |
| Liste des PR | « À vous de jouer » et « En route » en premier. Brouillons et PR finies repliés |
| Page d'une PR | Une phrase d'état en haut, les cinq conditions repliées |
| Missions finies | Trois dernières seulement, puis l'historique |
| Ajout : première connexion | Écran d'accueil, code à usage unique, alertes, comme le prévoit la #29 |
| Ajout : alertes coupées | Signalées dans les réglages, avec l'aide à suivre |
| Ajout : mission en attente | Modifiable sans perdre sa place, sauf si elle a déjà commencé |

La cinquième version ajoute, à la demande du mainteneur, une page « PC et serveur » : processeur, mémoire, disque, veille, réseau, coupures et état du serveur. L'accueil n'en garde qu'une ligne, à la place de la phrase sur les quotas, déjà visibles plus bas. Le cahier #29 ne prévoit pas ces mesures : elles seraient à ajouter au serveur.

Les notes et le détail ci-dessous portent sur la deuxième version, commit `269990f`.

## Mesures identiques sur les deux fichiers

Chromium 159, hors iPhone réel. Largeur de 390 pixels, sauf mention contraire.

| Mesure | GPT | Claude |
|---|---|---|
| Débordements à 320, 375, 390, 430 et 1280 pixels | 0 | 0 |
| Zones tactiles de moins de 44 pixels, hors barres de graphique | 0 | 0 |
| Plus petit texte | 10 px | 12 px |
| Règles d'accessibilité non respectées (axe-core) | 3 | 0 |
| Hauteur de l'accueil | 907 px | 1 146 px |
| Hauteur de l'écran Tokens ou Statistiques | 1 418 px | 2 095 px |
| Filtres de statistiques | 2 | 10 |
| États simulés proposés | 8, plus la déconnexion | 15 |
| Taille du fichier | 23 Ko | 147 Ko |
| Requêtes réseau, erreurs JavaScript | 0 | 0 |

## Détail par critère

### 1. Design professionnel : GPT 6,5, Claude 8,5 puis 9

| | GPT | Claude |
|---|---|---|
| Points forts | Aéré, cohérent, clair et sombre soignés | Une signature propre au produit : trois pistes montrent qui tient le travail, Claude, Codex ou le PC. La couleur est réservée aux IA et aux états |
| Défauts visuels | Une suite de cartes identiques, proche d'un modèle générique. Textes de 10 à 12 pixels. Dans les statistiques, trois couleurs vives pour une simple répartition | Le panneau sombre reste dense. Sur l'accueil, les pistes n'ont pas de légende |

### 2. Ergonomie iPhone : GPT 7, Claude 8 puis 8,5

| | GPT | Claude |
|---|---|---|
| Points forts | Navigation en bas, accueil court, boutons de mission visibles sans défiler | Navigation en bas, panneaux qui montent du bas, sélecteurs natifs de l'iPhone. Position et sections ouvertes conservées |
| Défauts visuels | Libellés de navigation à 10 pixels, difficiles à lire | Accueil encore plus long que celui de GPT. L'écran Tokens demande deux écrans et demi |
| Défauts fonctionnels | Changer un filtre referme les sections ouvertes | Le choix de la situation n'est plus visible après défilement |
| Défauts techniques | Contraste insuffisant de certains textes gris en clair. Le menu du thème n'a pas de nom pour VoiceOver | Aucun relevé par l'outil. VoiceOver n'a pas été essayé |

### 3. Navigation et menus déroulants : GPT 6, Claude 8,5 puis 9

| | GPT | Claude |
|---|---|---|
| Points forts | Cinq onglets clairs, sections dépliables bien nommées | Sélecteur de projet global. Passage direct entre mission, PR, audit et statistiques. Une ligne de graphique sert de filtre |
| Défauts fonctionnels | Pas de sélecteur global. Les missions de l'historique ne s'ouvrent pas. Le détail d'une PR s'ajoute sous la liste | Deux accès au même choix de projet dans les statistiques. |

### 4. Précision des statistiques : GPT 5,5, Claude 9

| | GPT | Claude |
|---|---|---|
| Points forts | Cache compté une seule fois, totaux justes sur les quatre périodes. Valeurs absentes dites inconnues. Relevés de la #30 présentés comme non confirmés | Tous les chiffres viennent d'un même registre d'appels simulés. Recalculés hors de l'affichage : tokens, neuf répartitions, graphique, temps et lots concordent dans les 15 situations. Un appel coupé donne « au moins » |
| Défauts fonctionnels | Le filtre d'IA ne change que le premier bloc : détail par IA, durées, qualité et coûts restent identiques. « Développement » vaut toujours Claude et « Relecture » toujours Codex, alors que les rôles peuvent s'inverser | La médiane et l'estimation des tokens évités n'existent pas dans le moteur |
| Manques | Projet, mission, PR, modèle, effort, rôle, étape, résultat, période libre et historique complet. Graphique d'évolution, lots, appels, défauts par gravité, tests, coût catalogue, comparaison des modèles | Montant facturé et limites du jour, affichés inconnus faute de donnée |

### 5. Exhaustivité fonctionnelle : GPT 4, Claude 9

| | GPT | Claude |
|---|---|---|
| Points forts | Les parcours essentiels existent : créer, simuler, suspendre, arrêter, reprendre, répondre | Tous les écrans demandés existent, avec preuves de livraison, journal filtrable, neuf étapes dépliables et historique de six types |
| Défauts fonctionnels | Une mission créée alors que rien ne tourne reste en file. Une demande qui vise `.github/` est acceptée par la simulation, alors que le moteur la refuse | Le lancement V1.6 s'arrête à un aperçu, volontairement |
| Manques | Trois PR, sans état d'audit, de CI, de branche, de dépendance ni de condition de fusion. Pas de centre d'alertes. États absents : serveur indisponible, tests échoués, CI échouée, mission bloquée, statistiques indisponibles | Ouverture réelle de GitHub, non simulée. Comparaison entre deux périodes au choix |

### 6. Respect de la roadmap : GPT 7,5, Claude 8 puis 8,5

| | GPT | Claude |
|---|---|---|
| Points forts | V1.6 et V1.7 signalées, bouton de lancement désactivé. Les numéros et états des PR sont les vrais, donc reconnaissables | V1.4, V1.6, V1.7, V1.8 et V1.9 signalées. Trois notifications seulement, au texte fixe, comme dans la #29. Chaque refus d'action donne sa raison |
| Défauts fonctionnels | Une barre remplie à 40 % pour « 2 étapes sur 5 » peut se lire comme un avancement. V1.8 absente. Atlas-Holding présenté comme approuvé, sans source | Les PR sont inventées, donc moins parlantes. Certains chiffres, comme les défauts par gravité, ne sont pas enregistrés par le moteur actuel : la page le dit |

### 7. Simplicité d'utilisation : GPT 8,5, Claude 7 puis 8

| | GPT | Claude |
|---|---|---|
| Points forts | Peu de choix, peu de texte, rien à apprendre | L'essentiel de la mission et ses actions sont en tête. Les motifs d'indisponibilité sont écrits |
| Défauts fonctionnels | La simplicité vient en partie de fonctions absentes | Cinq vues de statistiques et huit filtres repliés : il faut savoir ce que l'on cherche |

### 8. Maîtrise de la complexité : GPT 9, Claude 6,5

| | GPT | Claude |
|---|---|---|
| Points forts | 49 lignes, 23 Ko, aucune mécanique cachée | Un seul registre de données et des composants communs à tous les écrans |
| Défauts techniques | Lignes très longues, peu lisibles pour une reprise. Les chiffres sont saisis à la main par période : chaque nouveau filtre demanderait de tout revoir | Plus de 1 200 lignes et 147 Ko. Une partie simule le moteur : elle est à jeter, pas à reprendre. Risque réel de vouloir tout livrer d'un coup, contre l'avis de la #29 |

## Ce que chaque version a de mieux

| À prendre chez GPT | À prendre chez Claude |
|---|---|
| L'accueil court, avec les deux quotas côte à côte | Les pistes Claude, Codex et Local |
| Le bouton « Nouvelle » en haut à droite | Le sélecteur global de projet |
| Les vrais numéros de PR | Le registre unique et les filtres qui agissent sur toute la page |
| Les sections de statistiques repliées par défaut | Les conditions de fusion et les dépendances d'une PR |
| Les outils de simulation rangés dans « Plus » | Les raisons écrites sous chaque action impossible |

Aucune version fusionnée n'est proposée ici : le choix vous revient, après essai.

## Questions à trancher

1. Une mission suspendue laisse-t-elle partir la suivante ? Le cahier #29 ne le dit pas. Dans la maquette Claude, la file attend.
2. Les défauts par gravité et les notes demandent-ils un nouvel enregistrement dans le moteur ? La #29 exclut un nouveau calcul pour remplir un écran.
3. Faut-il livrer les cinq vues de statistiques dès la première page, ou commencer par Tokens et Quotas ?

## Ce qui n'a pas été vérifié

- Aucun essai sur un iPhone réel, ni dans Safari, ni avec VoiceOver.
- Aucun essai d'usage avec une autre personne.
- Aucun lien avec le code de la #26, qui n'est pas accessible.
- Les contrôles automatiques ont aussi servi à corriger la version Claude. La version GPT n'a pas été modifiée : cela avantage Claude sur les défauts techniques.
