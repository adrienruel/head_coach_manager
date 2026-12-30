# Équilibrage : points à corriger

**État mesuré :** code `6b966ab0`, health check du 30/12 (20 saisons sur 25). Les numéros de ligne datent de ce code. **Rien de ce qui suit n'est implémenté.**

## À faire, dans l'ordre proposé

| # | Point | Nature | Fichiers principaux |
|---|---|---|---|
| 1 | [Interceptions](#1-interceptions) : liées à la mauvaise décision du QB | conception + réglage | `plays2d.py`, puis `resolve.py` |
| 2 | [Gérer l'avance](#2-gérer-lavance-sur-toute-la-2e-mi-temps) sur toute la 2e mi-temps | règle d'IA | `ai.py` |
| 3 | [Éviter les bons défenseurs](#3-éviter-les-bons-défenseurs-effet-revis) (effet Revis) | règle d'IA | `ai.py`, `plays2d.py`, `resolve.py` |
| 4 | [Plaquages](#4-plaquages-assistés-et-plaquages-pour-perte) assistés et pour perte | stats manquantes | `game.py` |
| 5 | [Les mêmes équipes dominent](#5-les-mêmes-équipes-dominent) | **à diagnostiquer** | inconnu |
| 6 | [Passe](#6-passe-volume-profondeur-et-écarts-entre-moteurs) : courte trop sûre en 2D, volume, écarts entre moteurs | réglage | les deux moteurs |
| 7 | [Petits points](#7-petits-points) | divers | |

## Règles pour le fix

- **Le 2D fait foi :** on le corrige s'il a tort, puis on aligne le moteur rapide. Tolérance : environ 10 % ou 1 yard.
- **Toute règle de jeu va dans les deux moteurs** (`plays2d.py` et `resolve.py`, dans `FootballEngine/`).
- **Juger le health check à partir de la saison 3** (les playbooks sont remis à zéro au départ).
- Les repères NFL sont **donnés de mémoire**, à vérifier avant de caler précisément.

## Niveau actuel de la ligue (moteur rapide)

| Saisons | 3 à 8 | 9 à 14 | 15 à 20 | NFL, à peu près |
|---|---|---|---|---|
| Points par équipe | 24 à 27 | 24 à 25 | 25 à 27,5 | 22-23 |
| Yards par course | 4,2 à 4,3 | 4,2 à 4,4 | 4,2 à 4,5 | 4,2 à 4,4 |
| Yards par tentative (titulaires) | 6,8 à 7,5 | 6,6 à 7,1 | 7,0 à 7,4 | 7,0 |
| Complétion | 59 à 63 % | 60 à 62 % | 59 à 61 % | 65 % |
| Sacks par équipe et par match | 2,0 à 2,3 | 2,1 à 2,4 | 2,2 à 2,3 | 2,4 |
| Rating moyen des titulaires | 83 à 94 | 83 à 90 | 84 à 90 | 92 |

Ce qui va bien : la passe ne s'emballe plus, les ratings sont crédibles, la note moyenne des titulaires est stable.

---

## 1. Interceptions

### Constat

Interceptions par équipe et par match (NFL : 0,75 à 0,8 ; limite du health check : 1,0) :

| Saisons | 1-5 | 6-10 | 11-15 | 16-20 |
|---|---|---|---|---|
| Valeurs | 1,09 1,00 0,97 1,00 0,91 | 1,16 1,13 0,89 0,89 0,86 | 1,02 0,97 0,98 0,98 1,08 | 1,09 1,07 1,08 1,15 **1,23** |

- **En hausse sur la fin.**
- Des QB faibles jouent la saison entière ; pire cas vu : 42 interceptions.
- Saison 7, pour 100 passes : note 70-76 → 4,2 ; 76-82 → 3,2 ; 82 et plus → 2,0 à 2,2.
- Profil du pire : précision et bras élevés, awareness très basse (Fox : 54 / 89 / 91, 39 interceptions, pas de trait gunslinger).

### Les deux moteurs ne sont pas d'accord

Mêmes actions, mêmes défenses, seul le QB change (interceptions pour 100 passes) :

| QB (awareness / précision / bras) | Rapide | 2D |
|---|---|---|
| Nul type Fox (54 / 89 / 91) | 3,0 | 2,5 |
| Faible (66 / 74 / 74) | 4,5 | 1,9 |
| Moyen (78 / 80 / 80) | 3,9 | 1,4 |
| Bon (90 / 90 / 87) | 2,0 | 1,5 |

En 2D, à précision et bras égaux (82), seule l'awareness change : 54 → 2,2 ; 66 → 1,4 ; 78 → 1,2 ; 90 → 1,05. Elle agit dans le bon sens, mais trop peu.

**Cause en 2D :** la chance d'interception dépend des mains du défenseur et de la profondeur, pas du QB. Un QB imprécis exige même un receveur plus démarqué (`THR_ACC`), ce qui le protège.

### Solution voulue : des interceptions organiques

**Awareness basse → mauvaise décision → interception.** Deux sources à séparer :

1. **Mauvaise décision (dépend du QB) :** presque absente avec une bonne awareness, fréquente avec une basse.
2. **Malchance (tout QB) :**
   - ballon lâché par le receveur qui finit chez un défenseur (aujourd'hui un drop est toujours incomplet : `w.mark("drop", ...)`) ;
   - passe défendue ou déviée qui reste en l'air (aujourd'hui seul le ballon touché **en vol** peut être intercepté, `TIP_INT` ; pas le `breakup` à la réception) ;
   - autres ricochets.

Baisser la part « décision » des bons QB et compenser par la malchance, pour viser 0,75 à 0,8 en moyenne.

### Mécanique retenue : le défenseur que le QB ne voit pas (pas encore mesurée)

Plus l'awareness est basse, plus le QB a de chances de ne pas voir un défenseur en couverture. Il croit la fenêtre ouverte, lance vers lui, et l'interception vient de la position des joueurs.

```
chance de ne pas voir un défenseur = clip(0,012 x (88 - awareness), 0, 0,6)     # par défenseur et par action
```

Point de départ seulement : à 54 cela fait 41 % **par défenseur**, sans doute trop.

- **Modulé aussi par :** la pression, la maîtrise du jeu appelé, le déguisement du coordinateur défensif.
- **Qui peut disparaître :** surtout un LB ou un safety en zone venant de côté ; jamais le défenseur collé à son receveur.
- **Ne pas punir deux fois :** l'awareness joue déjà sur `read_ok`, `noise_sd` et `max_reads`. Surveiller la complétion d'un QB à 54.
- **Option :** le défenseur pas vu part plus tôt sur le ballon.

| Où (`plays2d.py`) | Quoi |
|---|---|
| `pass_2d`, près de `read_ok` (vers 3319) | tirer une fois par action la liste des défenseurs pas vus |
| `_window` (vers 3006) et `_lane` (vers 3776) | les ignorer, **seulement** dans ce que le QB perçoit |
| progression (vers 3520 à 3565) | passer la liste à ces deux fonctions |
| `_throw_and_catch`, `d.info["ball_t"]` (vers 4340) | option du départ anticipé |

Les autres appels de `_window` (drapeau `qb_misread`) doivent rester exacts. Ensuite aligner le rapide (`resolve.py` vers 963).

### Si ça ne suffit pas

- **Coefficient en 2D** (mesuré : nul 4,2 / faible 3,1 / moyen 1,8 / bon 1,35), avant `out_of_field = ...` (vers 4415) :
  `bold *= 1.35 * R.clip(1.0 + 0.015 * (78.0 - qbp["awareness"]) + 0.015 * (82.0 - qbp["accuracy"]), 0.7, 1.7)`
- **QB prudent après une interception** (exige plus de séparation, retombe après des passes réussies, selon `sensitivity()` ; pas pour un gunslinger) : `plays2d.py` vers 3582, `resolve.py` vers 855.
- **Mettre le mauvais QB sur le banc** en cours de saison (je n'ai trouvé aucune mise sur le banc pour performance).

---

## 2. Gérer l'avance sur toute la 2e mi-temps

**Symptôme :** jusqu'à 62 TD (record NFL : 55) et 6 600 yards (record : 5 477) pour un QB.

**Code actuel (`ai.py`), quand l'équipe mène :**

| Règle | Effet |
|---|---|
| `clock_mode`, `MILK_Q4 = 300` (vers 286, 315) | 5-minute offense aux 5 dernières minutes, quel que soit l'écart |
| `situation_pass_prob`, 3e quart (vers 345) | au plus -8 points de % de passes |
| `situation_pass_prob`, 4e quart (vers 340) | réduction seulement sous 7:00 |

**Le trou :** entre 15:00 et 7:00 au 4e quart, l'avance ne change rien à la part de passes.

**À faire :**

- Dès le 3e quart, moins de passes selon l'avance, de plus en plus avec le temps.
- 5-minute offense d'autant plus tôt que l'avance est grande, sur le modèle de `hurry_window`. Exemple : 5:00 jusqu'à 7 points, puis +45 s par point ; possible dès le 3e quart avec une très grosse avance.
- Une avance de 7 points ou moins en début de 3e quart ne change presque rien.
- **Selon la philosophie du coach :** un head coach prudent gère plus tôt, un agressif attaque plus longtemps (`aggressiveness`, déjà utilisé par `hurry_window` à +-30 %) ; `run_pass` du coordinateur règle l'ampleur de la baisse.

**Vérifier :** `stat_max_pass_td`, `top_qb_yards`, `points_per_team`, `one_score_share`, `blowout_share`.
**Non vérifié :** la part des TD des meilleurs QB marquée avec une grosse avance.

---

## 3. Éviter les bons défenseurs (effet Revis)

**Voulu :** les bons coachs et les bons QB ne lancent pas vers un corner comme Revis.

**Aujourd'hui les meilleurs corners sont les plus visés** (saisons 2042-2043, CB à 30 cibles ou plus) :

| CB | Note | Cibles | Complétion | Yards par cible | TD | INT |
|---|---|---|---|---|---|---|
| Faibles | 72 | 70 | 65,8 % | 8,05 | 6,5 % | 2,3 % |
| Moyens - | 77 | 86 | 65,0 % | 7,89 | 6,1 % | 3,1 % |
| Moyens + | 81 | 96 | 62,6 % | 8,09 | 6,6 % | 3,3 % |
| Meilleurs | 86 | **97** | 60,5 % | **8,41** | **7,3 %** | 4,6 % |

Le temps de jeu et la couverture du meilleur receveur gonflent sans doute une partie de l'écart.

**Cause :** la couverture pèse sur l'ouverture une fois l'action jouée (`resolve.py` vers 875-905), mais rien ne fait éviter un défenseur avant le snap. `STAR_ATTENTION` ne concerne que les receveurs.

**À faire :**

- **Coach :** une progression qui commence loin du meilleur corner, d'autant mieux que son gameplanning est bon (`_progression`, `plays2d.py` vers 329 ; `candidates` dans `resolve.py`).
- **QB :** exige une fenêtre plus nette face à un défenseur réputé ; un bon QB applique cette méfiance, un mauvais lance quand même.
- Les cibles perdues vont aux autres receveurs.

**Vérifier :** cibles des meilleurs CB sous la moyenne, yards du WR1 face à eux.

---

## 4. Plaquages assistés et plaquages pour perte

**Constat :** meilleur plaqueur à 111-124 (NFL : 170 et plus), 9-10 plaquages pour perte au maximum (NFL : 20 et plus).

**Causes :**

- **Aucun plaquage assisté :** un seul plaqueur par action (`game.py` vers 1357 course, 1461 passe).
- **`tfl` compté sur les courses seulement :** un sack n'ajoute que `sacks=1` (vers 1427), ni plaquage ni plaquage pour perte.

**À faire :**

- Créditer un ou deux assistants (défenseurs proches en 2D, tirage selon poste et `tackle` en rapide), dans une colonne `assist_tackles` (liste des colonnes, `game.py` vers 43).
- Compter un sack aussi comme plaquage et `tfl`, ainsi que les passes complétées en perte.
- Adapter `stat_max_tackles` (`Game/league_health.py` vers 124) et le box score (`Game/boxscore.py` vers 160).

---

## 5. Les mêmes équipes dominent

**Constat à 19 saisons :**

- persistance des victoires d'une année sur l'autre : **0,59** (limite : 0,42) ;
- équipes à 15 victoires et plus : 0,8 par saison, en hausse ;
- 1 saison invaincue, 5 saisons sans victoire.

**Cause inconnue.** Pistes à mesurer avant de toucher à quoi que ce soit : effectifs, coachs, maîtrise du playbook, argent.

---

## 6. Passe : volume, profondeur et écarts entre moteurs

**Volume :** environ 50 receveurs à 1 000 yards et 17 QB à 4 000 yards par saison (NFL : 25-30 et 10). Records dépassés : 2 049 yards à la réception (NFL 1 964).

### Diagnostic par profondeur (version actuelle, 200 matchs de la ligue 2050 par moteur)

| Passe | Complétion rapide | Complétion 2D | INT rapide | INT 2D | Part des passes rapide / 2D |
|---|---|---|---|---|---|
| Courte (moins de 8 yards) | 71,4 % | **78,9 %** | 1,8 % | **0,4 %** | 68 / 56 % |
| Moyenne (8 à 17) | 61,1 % | 60,3 % | 2,9 % | 3,2 % | 24 / 34 % |
| Profonde (18 et plus) | 44,4 % | 42,2 % | **8,1 %** | 3,9 % | 8 / 10 % |

Ce tableau ne compte pas les ballons jetés (ils n'ont pas de profondeur). Avec eux, comme en NFL :

| Ensemble | Rapide | 2D | NFL, à peu près |
|---|---|---|---|
| Complétion | 63,6 % | **67,2 %** | 65 % |
| Interceptions par tentative | 2,45 % | 1,69 % | 2,3 % |
| Ballons jetés, part des tentatives | 4,7 % | 2,6 % | |
| Sacks, part des dropbacks | 5,6 % | 4,6 % | 6,5 à 7 % |

### Conclusions

1. **La passe profonde n'est plus le problème** : 42-44 %, dans le haut de la fourchette NFL (35 à 45 %). Au mieux une baisse légère.
2. **La passe courte en 2D est trop sûre** : 79 % de complétion (NFL : environ 70 %) et presque aucune interception. C'est le 2D qui a tort ici, donc à corriger avant d'aligner le rapide dessus.
3. **Les moteurs s'écartent** sur la complétion courte (71 / 79 %), les interceptions courtes (1,8 / 0,4 %) et profondes (8,1 / 3,9 %).
4. **Les sacks sont bas** dans les deux moteurs, surtout en 2D.

Les chiffres mesurés plus tôt dans la journée (2D : 70 / 60 / 49 %) venaient d'une autre version et d'une autre méthode : ne pas les comparer à ceux-ci.

---

## 7. Petits points

- **Interceptions d'un défenseur :** 16 (un safety, 67 cibles ; record NFL 14). Passes défendues : 32.
- **LB :** 28 % des interceptions (CB 47 %, S 25 %), paraît haut.
- **Audible oublié :** 3,1 yards d'écart par action avec l'audible appelé (limite : 2,5).
- **Fullbacks qui dérivent :** bloc de passe +10, catching -7, plus jeunes.
- **Coordinateurs :** restent 2 saisons en moyenne.

---

## Vérifier après un fix

- `Game/reports/league_health.txt` (alertes) et `league_health.csv` : `int_per_team_game`, `completion_pct`, `sacks_per_team_game`, `qb_rating_mean`, `points_per_team`.
- La répartition des interceptions par note de QB.
- L'accord des deux moteurs : un correctif mis d'un seul côté les désaligne.
