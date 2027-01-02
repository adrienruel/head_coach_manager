# Chantier attributs (01/01/2027)

Ce que vaut chaque note sur le terrain, ce qui ne sert à rien, pourquoi, et dans quel ordre corriger. **Fait le 01/01 : le route running (point 1). Le reste attend ton accord.**

## En bref

1. **Le route running des WR est presque éteint depuis le 30/12** (+2,4 yards par passe, puis +0,2 ; +0,6 aujourd'hui). Cause trouvée : un réglage que j'ai fait pour calmer les QB, pas un bug.
2. **Huit notes ne se voient pas**, même dans leur situation : pass rush des LB, force des CB et des S, blocage de passe et awareness des RB, awareness des WR et des TE, tenue de balle des RB, bloc de course des WR (à la limite).
3. **La note globale des joueurs et l'œil des GM ne suivent plus le moteur.** Un RB est noté à 13 % sur sa tenue de balle, qui ne change presque rien. Les GM croient que la couverture homme d'un CB ne vaut rien, alors que c'est une de ses meilleures notes.

## Comment c'est mesuré

Moteur 2D. Tous les joueurs d'un poste à +15 puis à −15 sur **une** note, mêmes passes (1 800) et mêmes courses (1 800). L'écart est en yards par action, en faveur de celui qui a la bonne note. Marge d'erreur : 0,3 à la passe, 0,15 à la course. Les notes douteuses ont été refaites sur 1 800 à 4 500 actions dans leur situation (blitz, individuelle, jeux à lecture).

La page complète à jour : `FootballEngine/attribute_matrix.html`.

## Ce qui marche, à ne pas toucher

| Poste | Notes qui pèsent (passe ou course, en yards) |
|---|---|
| QB | précision 4,4 ; bras 3,5 ; awareness 2,9 |
| RB | vision 1,6 ; vitesse 1,3 ; trucking 0,8 ; agilité 0,5 (course) |
| WR | vitesse 2,2 ; réception 1,1 ; agilité 1,1 |
| OL | appuis course 1,5 ; force course 1,2 ; bloc passe 0,9 et 0,8 ; gabarit 0,3 à la course |
| DL | block shedding 1,5 ; plaquage 1,0 ; pass rush 0,9 et 1,0 ; force 0,8 |
| LB | vitesse 1,7 ; zone 1,5 ; awareness 0,9 |
| CB | vitesse 3,6 ; homme 2,7 ; awareness 2,1 ; zone 1,5 |
| S | vitesse 1,2 ; awareness 0,8 ; zone 0,7 |

**Notes qui ne servent que dans leur situation, et c'est normal :**
- Awareness de l'OL : 0 en moyenne, **+0,8 yard et 3 sacks de moins pour 100 passes face au blitz**. Le point « awareness OL sans effet » est donc fermé.
- Awareness du DL : 0,3 à la course en général, 0,6 sur les traps, options et draws.
- Couverture homme du LB : 0 en moyenne, 1,0 en individuelle.

## Ce qui ne marche pas

### 1. Route running des WR et des TE (priorité haute)

| Version | Route running des WR, yards par passe |
|---|---|
| 30/12, 21 h 23 | +2,4 ± 0,2 |
| 30/12, 22 h 49 | +0,2 ± 0,25 |
| Aujourd'hui | +0,5 ± 0,2 (+0,4 en individuelle, 0,0 contre une zone) |

**Cause :** `RECEIVER_WEIGHT` (`resolve.py`), le poids de la qualité d'un receveur dans son démarquage, est passé de 2,0 à 0,6 dans « Équilibrage 1 à 3 ». Le but était bon : de bons receveurs donnaient 130 de rating à un QB moyen. Mais le corner est resté à 3,0. Un corner pèse donc cinq fois plus qu'un receveur dans le même duel. J'avais d'abord accusé la correction des receveurs qui tournaient autour de leur cassure : c'est faux, l'effet était déjà perdu avant elle.

**Le TE est encore plus bas :** route running 0,2, vitesse et réception 0,4.

**Valeurs intermédiaires testées :**

| Poids | Route running WR | Vitesse WR | Réception WR | Route running TE | Homme CB |
|---|---|---|---|---|---|
| 0,6 (actuel) | +0,6 | +2,2 | +1,1 | +0,2 | 2,7 |
| 1,0 | +1,1 | +2,5 | +1,4 | +0,3 | 2,9 |
| 1,4 | +1,6 | +2,8 | +1,7 | +0,5 | 2,9 |

**Je propose (à valider) :** ne pas remonter ce poids, qui est un calcul abstrait. Mettre plutôt la différence **dans la cassure** : un bon route runner la vend, le défenseur en individuelle part un instant du mauvais côté ; en zone, il s'arrête dans le trou au bon moment. Cible : +1,2 à +1,5 chez les WR, +0,7 chez les TE. Garde-fou : le rating d'un QB moyen avec les meilleurs receveurs ne doit pas dépasser 105.

**Fait le 01/01, dans la cassure :**
- Duel route running contre couverture et awareness au moment de la cassure (`plays2d._sold`) : le défenseur continue sur l'ancienne route, ou la lit et part avec le receveur. La fenêtre se referme ensuite, plus vite face à un mauvais route runner (`_trail`).
- En zone, le receveur arrêté cherche le point le plus loin de tous les défenseurs ; sa portée dépend du route running (`_find_hole`).
- Routes à lecture : chance de choisir la bonne branche selon le route running (96 % à +15, 75 % à −15). Le Y-option était une route fixe, il lit maintenant.
- Résultat, +30 points de route running : environ +0,7 yard par passe, +5 points de réussite, 2 sacks de moins pour 100 passes (banc d'essai de 2 200 passes par valeur). Moteur rapide aligné (`RR_COMP`).
- Ligue, 500 matchs 2D : 25,8 → 26,0 points par équipe, réussite 62,7 → 62,9 %, course 4,29 → 4,33.
- Corrigé en route : le receveur qui dépassait sa cassure revenait vers sa ligne ; le QB lançait trop loin devant les bons route runners ; deux constantes définies deux fois, dont une arrêtait net un guard qui lisait mal son trou.

### 2. Pass rush des LB (priorité haute)

Même quand un LB blitze, +30 points de technique rapportent 0,9 sack pour 100 passes, et la force 0,5 : rien de net. Sa vitesse, elle, en rapporte 3,5. Un LB « Pass Rusher » n'existe donc pas sur le terrain.

**Je propose (à valider) :** quand un LB blitze et tombe sur un bloqueur, il joue un vrai duel de rusher avec ses deux notes, comme un DL. À vérifier d'abord : s'il arrive presque toujours libre, le duel n'a simplement jamais lieu.

### 3. Tenue de balle des RB (priorité moyenne)

Entre un back à 95 et un back à 65, le risque de lâcher le ballon ne passe que de 1,2 % à 1,4 % par course. Invisible sur une saison, alors que la note pèse 13 % dans sa note globale.

**Je propose (à valider) :** une pente plus forte, même moyenne de ligue. Environ 0,9 % à 95 et 1,9 % à 65. Un back fragile perdrait 2 ou 3 ballons de plus par saison.

### 4. Blocage de passe des RB et des TE (priorité moyenne)

+0,1 yard face à un blitz à six, pour les deux postes, et l'awareness du RB n'y change rien de net (+0,2 ± 0,2).

**Je propose (à valider) :** le back doit d'abord **voir** le blitzeur (awareness), puis le tenir (ses deux notes). Un raté doit se voir : il part sur le mauvais homme, ou il est traversé.

### 5. Force des CB (priorité moyenne)

0,0, même en individuelle sur 3 750 passes. Elle compte pour 30 % du duel de presse, mais la presse elle-même n'est appelée que dans une partie des actions, et gagner ce duel rapporte peu.

**Je propose (à valider) :** un corner fort **retient** le receveur plus longtemps à la ligne ; un corner faible qui presse se fait dépasser. Ça donne un vrai choix entre corner de presse et corner de zone.

### Fait le 02/01/2027 (points 2 à 5)

Écart entre une note à +15 et à −15 pour tous les joueurs du poste, moteur 2D, 3 600 à 6 000 passes par valeur (marge 0,15 à 0,2 yard).

| Note | Avant | Après | Comment |
|---|---|---|---|
| Pass rush LB, blitz d'un LB | 0,5 yard, 0,2 sack pour 100 passes | 1,0 yard, 1,7 sack | il arrivait déjà sur un bloqueur neuf fois sur dix, mais gagnait trop tard. Lancé, il joue maintenant un choc de 0,4 s au contact : déborder ou enfoncer. Arrêté, il a perdu son élan |
| Blocage de passe RB, blitz à six | 0,15 yard (trois blitz mélangés) | 0,35 yard, 1,8 sack | la pente du duel (`HELP_BLOCK_W`) |
| Awareness RB, blitz à six | 0,3 yard (trois blitz mélangés) | 0,5 yard, 1,4 sack | il peut ne pas voir partir le blitzeur (14 % à 75 d'awareness) |
| Tenue de balle | 1,2 à 1,4 % par course | 1,0 à 2,1 % | `resolve.fumble_chance`, même moyenne de ligue |
| Force CB, quand il presse | 0,15 yard | 0,75 yard, 2 sacks | elle décide du contact, puis du temps que perd le receveur face à son gabarit |

Un corner fort qui presse vaut mieux que pas de presse (8,7 contre 9,2 yards), un corner faible fait pire (9,4) : le coordinateur presse plus ou moins selon ses deux corners (`resolve.press_corners`).

### 6. Awareness des WR et des TE (priorité basse)

0,0, alors qu'elle pèse 8 % de leur note. **Je propose (à valider) :** le receveur d'awareness élevée voit que son QB est en fuite et revient vers lui. C'est visible, et ça ne touche que les actions qui se cassent.

### 7. Ce que je laisserais tel quel

- **Bloc de course des WR** (0,15 à 0,2) : faible mais logique.
- **Force et block shedding des S** : rarement bloqués.
- **Réception des défenseurs** : 0,3 interception de plus pour 100 passes. C'est une interception toutes les dix rencontres, à peu près ce qu'on attend.
- **Gabarit** : il sert au bloc, au plaquage et au ballon disputé, par petites touches.

## La note globale et l'œil des GM

Part de chaque note dans ce qui fait vraiment gagner des yards (pour l'écart réel entre titulaires de la ligue), dans la **note globale** affichée, et dans ce que les **GM** croient. Les plus gros décalages :

| Poste | Note | Moteur | Note globale | GM |
|---|---|---|---|---|
| CB | awareness | 27 % | 7 % | 19 % |
| CB | couverture homme | 22 % | 17 % | **0 %** |
| CB | couverture zone | 12 % | 17 % | **47 %** |
| LB | awareness | 26 % | 7 % | 16 % |
| LB | vitesse | 31 % | 9 % | 21 % |
| LB | pass rush (les deux) | 1 % | 14 % | 5 % |
| S | awareness | 30 % | 8 % | 21 % |
| RB | tenue de balle | 0 % | **13 %** | 0 % |
| RB | trucking | 16 % | 6 % | 10 % |
| WR | agilité | 35 % | 5 % | 6 % |
| TE | blocs de course | 40 % | 6 % | 0 % |
| DL | plaquage | 15 % | 6 % | 13 % |

Ces parts sont des ordres de grandeur : elles mélangent passe et course à 58/42 et ignorent ce qui n'est pas en yards (interceptions, fumbles, blessures, apprentissage). Celles des TE reposent sur de petits écarts.

- **L'œil des GM** (`Players/engine_weights.csv`) vient d'une vieille régression sur le moteur rapide. Les bons GM recrutent donc sur une carte périmée.
- **La note globale** (`Players/Players_weights.csv`) est réglée à la main. Elle sert à l'affichage, aux contrats, à la draft et aux échanges.

**Je propose (à valider) :** refaire l'œil des GM une fois le moteur corrigé, puis décider pour la note globale. La changer déplace les salaires, la draft et les starters par tour : health check complet obligatoire.

## Ordre proposé

| Étape | Quoi | Contrôle |
|---|---|---|
| 1 | Route running dans la cassure | rating des QB, yards par passe, moteur rapide recalé |
| 2 | Pass rush des LB en blitz | sacks par match, valeur du blitz |
| 3 | Tenue de balle, protection des RB et TE, presse des CB | fumbles, sacks |
| 4 | Awareness des receveurs | passes sur actions cassées |
| 5 | Matrice refaite, œil des GM refait | domination, starters par tour |
| 6 | Note globale | health check complet : salaires, starters par tour, âge |

Étapes 1 à 4 : seulement le moteur, ni les notes des joueurs ni la progression ne bougent. Étapes 5 et 6 : elles touchent la construction des équipes.

## Les deux décisions que j'attends

1. Route running : je le mets **dans la cassure** (visible), plutôt que de remonter le poids caché ?
2. Note globale : tu veux qu'elle suive le moteur à la fin, ou qu'elle reste une note « de scout », volontairement imparfaite ? La seconde option garde un vrai avantage à celui qui sait lire les notes.
