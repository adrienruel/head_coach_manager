# Équilibrage : points à corriger (relevés au health check du 30/12)

- Interceptions (ci-dessous)
- Gérer l'avance plus tôt, sur toute la 2e mi-temps
- Éviter les bons défenseurs (effet Revis)
- Autres bizarreries statistiques
- Plaquages assistés et plaquages pour perte
- Passes profondes encore un peu fortes

---

## Interceptions : correctif à appliquer si le problème revient

**Rien n'est implémenté.** Cette note garde le diagnostic et la solution proposée.

## Quand l'appliquer

Dans le health check, hors des 2 premières saisons (playbooks remis à zéro) :

- `int_per_team_game` au-dessus de 1,0 en moyenne sur 3 saisons (NFL : 0,75 à 0,8) ;
- ou des titulaires à 35 interceptions et plus.

## Mesures du 30/12 (health check sur 6b966ab0)

| Saison | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Interceptions par équipe et par match | 1,09 | 1,00 | 0,97 | 1,00 | 0,91 | 1,16 | 1,13 | 0,89 | 0,89 | 0,86 |

À dix saisons, le problème s'était en partie résorbé tout seul.

Saison 7, en interceptions pour 100 passes (ligue : 3,0 ; NFL : environ 2,3) :

| Note du QB | QB | Passes | Interceptions | Complétion |
|---|---|---|---|---|
| 70 ou moins | 3 | 245 | 3,7 % | 51 % |
| 70 à 76 | 20 | 3 556 | 4,2 % | 60 % |
| 76 à 82 | 28 | 7 642 | 3,2 % | 58 % |
| 82 à 88 | 5 | 2 772 | 2,0 % | 62 % |
| plus de 88 | 8 | 4 289 | 2,2 % | 61 % |

Les pires cas (saison 6) : 39, 42 et 32 interceptions.

## Cause

- Des QB faibles jouent la saison entière (500 à 600 passes).
- Le profil typique du pire : précision et bras élevés, awareness très basse. Fox : awareness 54, précision 89, bras 91, 39 interceptions. Il n'a pas le trait gunslinger (1 seul QB sur 74 l'a).
- Même sans les notes sous 76, la ligue reste à environ 2,7 %.

## Les deux moteurs ne sont pas d'accord

Mêmes actions, mêmes défenses, seul le QB change (73 concepts x 60, maîtrise fixe). Interceptions pour 100 passes, et complétion :

| QB (awareness / précision / bras) | Rapide | 2D | Complétion rapide / 2D |
|---|---|---|---|
| Nul type Fox (54 / 89 / 91) | 3,0 | 2,5 | 69 / 65 % |
| Faible (66 / 74 / 74) | 4,5 | 1,9 | 58 / 52 % |
| Moyen (78 / 80 / 80) | 3,9 | 1,4 | 66 / 65 % |
| Bon (90 / 90 / 87) | 2,0 | 1,5 | 75 / 78 % |

À comparer entre moteurs seulement : les concepts sont tirés à parts égales, et ce banc ne reproduit pas les 7 % de Fox en saison. Dans le rapide, la précision pèse autant que l'awareness.

## Direction retenue : des interceptions organiques (rien d'implémenté)

Préférée au coefficient du « Correctif 1 » ci-dessous, qui décide de l'interception après coup. Ce qu'on veut : **awareness basse → mauvaise décision → interception**, visible sur le terrain.

Deux sources d'interceptions à séparer :

**1. La mauvaise décision (dépend du QB).**
- Une bonne awareness doit la faire presque disparaître.
- Une awareness basse la rend fréquente : un défenseur que le QB ne voit pas, une fenêtre qu'il croit ouverte, un ballon forcé.

**2. La malchance (tout QB peut la subir).**
- Ballon lâché par le receveur qui retombe dans les mains d'un défenseur. Aujourd'hui un drop finit toujours en passe incomplète (`w.mark("drop", ...)` dans `plays2d.py`).
- Passe défendue ou déviée qui reste en l'air. Aujourd'hui seul le ballon touché **en vol** peut être intercepté (`TIP_INT`), pas celui cassé au point de réception (`breakup`).
- Autres ricochets du même genre.

Conséquence : baisser nettement la part « décision » des bons QB, et compenser par la part « malchance » pour garder la ligue à 0,75 à 0,8 interception par équipe et par match. Le moteur rapide devra ensuite suivre le 2D.

**Repère mesuré (2D actuel, précision et bras à 82, seule l'awareness change)**, en interceptions pour 100 passes :

| Awareness | 54 | 66 | 78 | 90 |
|---|---|---|---|---|
| Interceptions | 2,2 | 1,4 | 1,2 | 1,05 |

L'awareness agit donc déjà dans le bon sens, mais trop peu.

### Le défenseur que le QB ne voit pas (idée retenue, pas encore mesurée)

**Principe :** plus l'awareness est basse, plus le QB a de chances de ne pas voir un défenseur en couverture quand il juge la fenêtre. Il la croit ouverte, lance vers ce défenseur, et l'interception vient de la position des joueurs.

**Point de départ pour les réglages (à ajuster après mesure) :**

```
chance de ne pas voir un défenseur = clip(0,012 x (88 - awareness), 0, 0,6)
```

À 88 et plus il voit tout ; à 78 environ 12 % par défenseur ; à 54 environ 41 %. La formule tire un sort **par défenseur et par action** : avec plusieurs défenseurs, il en manque souvent au moins un. La valeur est sans doute trop forte pour les awareness basses, à mesurer.

**Ce qui module le risque (l'awareness reste le facteur principal) :**

- **La pression :** un QB bousculé voit moins le terrain.
- **La maîtrise du jeu :** sur un jeu mal appris, il regarde moins au bon endroit.
- **Le déguisement de la défense :** un bon coordinateur défensif le trompe plus souvent.

**Précautions :**

- **Quel défenseur peut disparaître :** surtout un linebacker ou un safety en zone, qui arrive de côté. Le défenseur collé à son receveur se voit toujours.
- **Ne pas punir deux fois :** l'awareness joue déjà sur la lecture de la couverture (`read_ok`), le flou de ce qu'il voit (`noise_sd`) et le nombre de receveurs regardés (`max_reads`). Vérifier qu'un QB à 54 ne devient pas injouable (complétion comprise, qui baissera aussi).
- **Option :** le défenseur pas vu a lu les yeux du QB et part plus tôt sur le ballon.

**Où le brancher (`FootballEngine/plays2d.py`, lignes au 30/12) :**

| Endroit | Ce qu'il faut faire |
|---|---|
| `pass_2d`, près de `read_ok = ...` (vers 3319) | tirer une fois par action la liste des défenseurs pas vus |
| `_window` (vers 3006) | les ignorer, **seulement** pour ce que le QB perçoit |
| `_lane` (vers 3776) | même chose pour le défenseur sur la trajectoire |
| appels de la progression (vers 3520 à 3565) | passer la liste à `_window` et `_lane` |
| `_throw_and_catch`, `d.info["ball_t"]` (vers 4340) | option du départ anticipé |

Ne pas passer la liste aux autres appels de `_window` (par exemple le drapeau `qb_misread`), qui doivent rester exacts.

## Correctif 1 (solution de repli) : un coefficient sur les interceptions du 2D

**Pourquoi le 2D ne différencie pas.** Une interception n'arrive que sur un ballon disputé que le défenseur gagne, ou hors de portée du receveur. La chance ne dépend alors que des mains du défenseur et de la profondeur. Le QB n'agit qu'indirectement, et un QB imprécis exige un receveur plus démarqué (`THR_ACC`), ce qui le protège.

**Modification testée** (prototype dans une copie, pas dans le jeu) : dans `pass_2d` (`FootballEngine/plays2d.py`, avant `out_of_field = ...`, vers 4415) :

```python
bold *= 1.35 * R.clip(1.0 + 0.015 * (78.0 - qbp["awareness"]) + 0.015 * (82.0 - qbp["accuracy"]), 0.7, 1.7)
```

| QB | 2D actuel | 2D avec la modification |
|---|---|---|
| Nul type Fox | 2,5 | 4,2 |
| Faible | 1,9 | 3,1 |
| Moyen | 1,4 | 1,8 |
| Bon | 1,5 | 1,35 |

Seules les interceptions changent : des passes incomplètes deviennent des interceptions, la complétion et les yards restent les mêmes.

Une variante plus forte (`1.6`, `0.012`) donne 4,5 / 3,6 / 2,1 / 1,5, mais risque de mettre la moyenne de la ligue au-dessus de la NFL.

**Reste à vérifier :** une saison entière en 2D (moyenne visée : 0,75 à 0,8 interception par équipe et par match ; au dernier test d'une saison, le 2D était à 0,67). Puis recaler le rapide sur le 2D (`resolve.py`, vers 963).

Une piste plus fine si le résultat ne suffit pas : peser davantage quand le QB a mal lu la couverture (`read_ok` faux, drapeau `qb_misread`), pour que l'awareness agisse par la lecture et pas seulement par un coefficient.

## Correctif 2 : le QB devient prudent après une interception

Principe : chaque interception lui fait exiger un receveur plus démarqué avant de lancer. C'est l'inverse du trait gunslinger.

- **Effet voulu :** moins d'interceptions.
- **Prix à payer :** plus de checkdowns, de ballons jetés et de sacks, moins de passes profondes.
- **Retour à la normale :** la prudence retombe après des passes réussies et repart de zéro à chaque match.
- **Selon le QB :** la sensibilité cachée du moral règle l'intensité (`sensitivity()`, `FootballEngine/knowledge.py:445`). Un gunslinger n'y est pas sensible, ou force davantage.

Où le brancher, dans **les deux moteurs** (lignes au 30/12) :

| Moteur | Endroit | Ce qui s'y trouve |
|---|---|---|
| 2D | `FootballEngine/plays2d.py`, vers 3582 (`thr = T2.THR_BASE ...`) | séparation exigée avant de lancer : la **monter** |
| Rapide | `FootballEngine/resolve.py`, vers 855 (`threshold = 2.0 - ...`) | même seuil, côté moteur rapide |

`GUN_THRESHOLD = 1.3` (`resolve.py:405`) donne un ordre de grandeur pour l'ajustement maximal.

À ne pas confondre avec le momentum (`FootballEngine/game.py`, `_update_momentum`) : après un turnover, il baisse les attributs de l'équipe, il ne rend pas le QB prudent.

## Correctif 3 : mettre le mauvais QB sur le banc

En NFL, un QB à 6 ou 7 % d'interceptions perd sa place en cours de saison. Je n'ai pas trouvé de mise sur le banc pour mauvaises performances dans le jeu (recherche rapide ; `Game/dead_season.py` ne concerne que les fins de saison sans enjeu).

Idée : l'IA titularise le remplaçant quand le titulaire dépasse un seuil d'interceptions sur plusieurs matchs et que l'écart de note entre les deux est faible.

## Vérifier après le correctif

- `Game/reports/league_health.csv` : `int_per_team_game`, `completion_pct`, `sacks_per_team_game`, `qb_rating_mean`.
- La répartition par note de QB (tableau ci-dessus).
- L'accord des deux moteurs : un correctif mis d'un seul côté les désaligne.

---

## Autre point à corriger (pas les interceptions) : gérer l'avance plus tôt

**Symptôme :** des saisons à 62 TD à la passe (record NFL : 55) et 6 600 yards (record : 5 477). Saison 16 du health check : McCray, éval 81,9.

**Idée :** l'IA devrait passer en 5-minute offense selon l'écart au score. Une équipe devant de 20 points au début du 4e quart commence à gérer bien avant les 5 dernières minutes.

**Ce que fait le code aujourd'hui (`FootballEngine/ai.py`) :**

| Règle | Effet quand l'équipe mène |
|---|---|
| `clock_mode`, `MILK_Q4 = 300` (vers 286 et 315) | 5-minute offense aux 5 dernières minutes seulement, quel que soit l'écart |
| `situation_pass_prob`, 3e quart (vers 345) | un peu moins de passes (au plus -8 points de %) |
| `situation_pass_prob`, 4e quart (vers 340) | moins de passes seulement sous 7:00 (`clock < 420`) |

**Le trou :** au 4e quart, entre 15:00 et 7:00, l'avance ne change rien à la part de passes. Elle est même moins prise en compte qu'au 3e quart.

**À faire : gérer selon l'écart sur toute la 2e mi-temps**, pas seulement au 4e quart.

- Dès le 3e quart, la part de passes baisse selon l'avance, de plus en plus à mesure que le temps passe (aujourd'hui le 3e quart plafonne à -8 points de %).
- Au 4e quart, plus de trou entre 15:00 et 7:00.
- La 5-minute offense (`milk`) démarre d'autant plus tôt que l'avance est grande, sur le modèle de `hurry_window`. Exemple : 5:00 jusqu'à 7 points, puis +45 secondes par point ; avec une très grosse avance, elle peut commencer au 3e quart.
- Une petite avance (7 points ou moins) en début de 3e quart ne doit presque rien changer.

Il faut donc revoir les conditions `quarter == 4` de `clock_mode` et de `situation_pass_prob`, en raisonnant sur le temps restant dans le match. Valeurs à mesurer.

**La prudence dépend de la philosophie du coach.** Toutes les équipes ne gèrent pas une avance de la même façon :

- Un head coach prudent commence à gérer plus tôt et court davantage ; un agressif continue d'attaquer plus longtemps.
- C'est déjà fait pour l'équipe menée : `hurry_window` prend `aggressiveness` et décale sa fenêtre de +-30 %. Même principe à appliquer en sens inverse pour l'équipe devant.
- La philosophie course / passe du coordinateur (`run_pass`) peut moduler de combien la part de passes baisse.

**Vérifier après :** `stat_max_pass_td`, `top_qb_yards`, `points_per_team`, et les remontées (un meneur trop prudent se fait rattraper plus souvent : `one_score_share`, `blowout_share`).

Non vérifié : la part des TD et des yards des meilleurs QB qui est marquée avec une grosse avance.

---

## Autre point : éviter les bons défenseurs (effet Revis)

**Voulu :** les bons coachs et les bons QB s'éloignent des bons défenseurs. Contre un corner comme Revis, personne ne lance de son côté.

**Aujourd'hui, ce n'est pas le cas** (saisons 2042 et 2043 du health check, CB avec 30 cibles ou plus, par quart de note) :

| CB | Note moyenne | Cibles par saison | Complétion | Yards par cible | TD | INT |
|---|---|---|---|---|---|---|
| Faibles | 72 | 70 | 65,8 % | 8,05 | 6,5 % | 2,3 % |
| Moyens - | 77 | 86 | 65,0 % | 7,89 | 6,1 % | 3,1 % |
| Moyens + | 81 | 96 | 62,6 % | 8,09 | 6,6 % | 3,3 % |
| Meilleurs | 86 | **97** | 60,5 % | **8,41** | **7,3 %** | 4,6 % |

Les meilleurs corners sont les plus visés. Edwards (man coverage 99) reçoit 101 cibles, Booker (93) 145 puis 167, pour une médiane de 46 chez les CB à 15 matchs et plus (remplaçants compris). Réserve : le temps de jeu et le fait de couvrir le meilleur receveur jouent sur ces chiffres.

**Dans le code :** la couverture du défenseur baisse l'ouverture du receveur sur l'action (`resolve.py`, vers 875-905), mais rien ne fait éviter un défenseur **avant** le snap. La progression ne change pas, et l'appel de jeu ne le cible pas moins. `STAR_ATTENTION` ne concerne que les receveurs.

**Piste :**

- **Le coach (appel de jeu) :** il construit la progression pour commencer loin du meilleur corner, d'autant plus que son gameplanning est bon (`_progression`, `plays2d.py` vers 329 ; liste `candidates` dans `resolve.py`).
- **Le QB :** il exige une fenêtre plus nette face à un défenseur réputé ; un bon QB (awareness) applique cette méfiance, un mauvais lance quand même.
- **Dans les deux moteurs.** Le receveur couvert par la star perd des cibles au profit des autres.

**À mesurer :** cibles des meilleurs CB (elles doivent passer sous la moyenne), yards du WR1 face à eux, interceptions de ces CB (moins visés, donc moins d'occasions).

---

## Autres bizarreries relevées (saison régulière, 2042 et 2043)

| Statistique (meilleur joueur) | Jeu | NFL, à peu près |
|---|---|---|
| Interceptions d'un défenseur | **16** (un safety, 67 cibles) | record 14 |
| Passes défendues | 32 | environ 20 à 25 pour le meilleur |
| Plaquages | **111 à 124** | 170 et plus |
| Plaquages pour perte | **9 à 10** | 20 et plus |
| Yards à la réception | 2 049 | record 1 964 |
| Yards à la passe | 5 917 | record 5 477 |

- Interceptions par poste : CB 47 %, **LB 28 %**, S 25 %. La part des LB paraît haute par rapport à la NFL.
- Intercepteurs les plus prolifiques : surtout des CB de bonne couverture, pas spécialement rapides ; un à 48 d'awareness en réussit 10.
- Côté QB, le taux d'interceptions suit bien l'awareness chez les titulaires (corrélation -0,62).

Les repères NFL sont donnés de mémoire, à vérifier avant de caler quoi que ce soit dessus.

---

## Autre point : plaquages assistés et plaquages pour perte

**Cause des plaquages trop bas :** les plaquages assistés ne sont pas enregistrés. Chaque action crédite un seul plaqueur (`FootballEngine/game.py`, vers 1357 pour la course, 1461 pour la passe). En NFL, le total d'un joueur compte ses plaquages en solo **et** assistés, d'où les 170 et plus.

**À faire :**

- Créditer un ou deux assistants selon l'action (défenseurs proches du porteur en 2D, tirage selon le poste et la note `tackle` en moteur rapide).
- Stocker les assists dans une colonne à part (par exemple `assist_tackles`, à ajouter à la liste des colonnes, `game.py` vers 43) et afficher le total.
- Adapter `stat_max_tackles` (`Game/league_health.py`, vers 124) et le box score (`Game/boxscore.py`, vers 160).

**Plaquages pour perte (vu au passage) :** `tfl` n'est compté que sur les courses (`game.py`, vers 1357). Un sack n'ajoute que `sacks=1`, alors qu'en NFL un sack compte aussi comme plaquage pour perte et comme plaquage. Les passes complétées en perte ne comptent pas non plus.

---

## Autre point : passes profondes encore un peu fortes

Complétion par profondeur (une saison de la ligue 2050) :

| Passe | 2D (e545422a) | Moteur rapide avant son recalage | NFL, à peu près |
|---|---|---|---|
| Courte | 70 % | 70 % | 70 % |
| Moyenne | 60 % | 65 % | 55 à 60 % |
| **Profonde** | **49 %** | **55 %** | 35 à 45 % |
| Ensemble | 65,1 % | 67,1 % | 65 % |

**À faire :** baisser la réussite des passes profondes, dans les deux moteurs.

- Ces chiffres datent d'avant la version actuelle (la couverture 2D a changé et le rapide a été recalé depuis) : **remesurer avant de régler**.
- La complétion globale est déjà basse dans le health check (59 à 60 % avec le moteur rapide actuel) : compenser ailleurs, ou la baisse du profond la fera encore descendre.
- Les repères NFL sont donnés de mémoire.

