# Équilibrage : à corriger

**Remesuré sur `e661ab09`** (avec e52bc3a1 et 7cff20cd ; le second ne touche que le 2D). Numéros de ligne indicatifs (relevés sur `6b966ab0`). **Aucun des points ci-dessous n'est implémenté.**

**Mesure :** une saison de 17 journées de la ligue 2050 dans chaque moteur, sans blessures ni apprentissage en cours de saison. Ce qui demande plusieurs saisons vient du health check précédent (`6b966ab0`) et est marqué *(ancien)*.

## Règles

- **Le 2D fait foi** : le corriger là où il a tort, puis aligner le rapide (tolérance environ 10 % ou 1 yard).
- Toute règle de jeu va **dans les deux moteurs** : `FootballEngine/plays2d.py` et `resolve.py`.
- Comparer les moteurs sur des **matchs complets** : le banc `compare2d.bench` n'applique pas les termes `in_game` du rapide et le fausse.
- Repères NFL **de mémoire** : à vérifier avant un réglage fin.

## Ordre proposé

| # | Point | Type |
|---|---|---|
| 1 | Le rapide creuse trop l'écart entre QB faibles et bons | réglage, **urgent** |
| 2 | Interceptions dues aux mauvaises décisions (2D) | conception |
| 3 | Passe 2D : courte encore trop sûre, sacks bas | réglage |
| 4 | Gérer l'avance en 2e mi-temps | règle d'IA |
| 5 | Éviter les bons défenseurs (Revis) | règle d'IA |
| 6 | Plaquages assistés | stats |
| 7 | Les mêmes équipes dominent | **à diagnostiquer** |
| 8 | Petits points | divers |

2 et 3 avant de recaler le rapide : il suit le 2D.

## Vue d'ensemble

| Par équipe et par match | Rapide | 2D | NFL |
|---|---|---|---|
| Points | 24,1 | 25,6 | 22-23 |
| Yards par course | 3,97 | 4,16 | 4,2-4,4 |
| Yards par tentative | 6,85 | 7,07 | 7,0 |
| Complétion | **60,7 %** | 64,4 % | 65 % |
| Yards à la passe | 250 | 261 | 220 |
| TD à la passe | 1,80 | **1,90** | 1,4 |
| Interceptions | 0,88 | 0,67 | 0,75-0,8 |
| Sacks | 2,32 | **1,69** | 2,4 |
| Rating médian des titulaires | 98 | 98 | 92 |
| QB à 4 000 yards | 17 | **22** | 10 |
| Receveurs à 1 000 yards | 41 | 34 | 25-30 |

---

## 1. Le rapide creuse trop l'écart entre QB faibles et bons

Matchs complets, titulaires groupés par précision :

| Précision | QB | Complétion rapide / 2D | Yards par tentative rapide / 2D | INT rapide / 2D |
|---|---|---|---|---|
| ≤ 78 | 4 | **46,8** / 57,7 % | **5,1** / 5,9 | **4,1** / 2,5 % |
| 79-84 | 9 | 61,5 / 65,3 % | 6,9 / 7,1 | 2,2 / 1,5 % |
| 85-90 | 14 | 63,8 / 65,9 % | 7,6 / 7,6 | 1,9 / 1,9 % |
| 91+ | 5 | 66,3 / 67,4 % | 7,0 / 7,2 | 2,8 / 1,5 % |

- Pires cas en rapide : 36,7 % de complétion et 3,1 yards par tentative (awareness 50) ; 37,5 % et 38,9 % pour d'autres.
- Interceptions par note du QB (< 76 / 76-82 / 82+) : **4,16 / 2,33 / 1,02 %** en rapide, **2,39 / 1,68 / 1,65 %** en 2D.
- Un QB à **47 interceptions** en une saison (2D : 19 au maximum).

**Cause probable :** e52bc3a1 a monté le poids de la précision (`COMP_ACC_SLOPE` 0,0051 → 0,0130) et ajouté celui de l'awareness (`COMP_AWARE_SLOPE = 0.0070`), en plus de l'amplification des écarts à `QB_REF` (précision 89, awareness 83), au-dessus de la moyenne des titulaires. `MATCH_INT = 1.35` s'applique par-dessus.

**Et les bons sont trop récompensés** (health check sur `b621c162`, saisons 2 et 3 ; moteur rapide inchangé depuis) :

| | Saison 2 | Saison 3 | NFL |
|---|---|---|---|
| Meilleur rating | **134** | **131** | record 122,5 |
| Rating moyen des titulaires | 91 | 95 | 92 |
| QB à plus de 122,5 de rating | 3 et plus | 3 et plus | |
| Lien note - rating | 0,72 | 0,51 | |

Un QB à 79 % de complétion (445 sur 566, record NFL environ 74 %). Saison 1, playbooks à zéro : 55 % de complétion, rating moyen 77.

**À faire :** réduire ces pentes jusqu'à retrouver le 2D sur les quatre groupes, sur des matchs complets. Vérifier les deux bouts, pas seulement les faibles.

---

## 2. Interceptions en 2D

**But : awareness basse → mauvaise décision → interception.** Une bonne awareness doit presque supprimer ces erreurs.

**Constat :** 0,67 par équipe et par match (NFL 0,75-0,8). Entre un QB noté < 76 et un 82+, l'écart n'est que de 2,39 à 1,65 %. À précision et bras égaux (banc 2D), l'awareness 54 / 66 / 78 / 90 donne 2,6 / 1,7 / 1,0 / 1,0 % : rien ne change au-delà de 78.

**Cause :** en 2D la chance d'interception dépend des mains du défenseur et de la profondeur, pas du QB. Un QB imprécis exige même plus de séparation (`THR_ACC`), ce qui le protège.

### Deux sources à séparer

1. **Décision (dépend du QB)** : rare avec une bonne awareness, fréquente avec une basse.
2. **Malchance (tout QB)** :
   - drop qui finit chez un défenseur (aujourd'hui toujours incomplet, `w.mark("drop", ...)`) ;
   - passe cassée à la réception (`breakup`) qui reste en l'air (seul le ballon touché **en vol** peut être intercepté, `TIP_INT`) ;
   - autres ricochets.

### Mécanique retenue : le défenseur que le QB ne voit pas (à mesurer)

Il croit la fenêtre ouverte et lance vers le défenseur : l'interception vient de la position des joueurs.

```
P(ne pas voir) = clip(0,012 x (88 - awareness), 0, 0,6)     # par défenseur et par action
```

Point de départ seulement : 41 % par défenseur à 54, sans doute trop.

- Modulé aussi par la pression, la maîtrise du jeu appelé, le déguisement du coordinateur défensif.
- Peut disparaître : surtout un LB ou un safety en zone venant de côté. Jamais le défenseur collé à son receveur.
- Ne pas punir deux fois : l'awareness joue déjà sur `read_ok`, `noise_sd`, `max_reads`.
- Option : le défenseur pas vu part plus tôt sur le ballon.

| Où (`plays2d.py`) | Quoi |
|---|---|
| `pass_2d`, près de `read_ok` (~3319) | tirer une fois par action la liste des défenseurs pas vus |
| `_window` (~3006), `_lane` (~3776) | les ignorer, **seulement** dans la perception du QB |
| progression (~3520-3565) | passer la liste à ces deux fonctions |
| `_throw_and_catch`, `d.info["ball_t"]` (~4340) | option du départ anticipé |

Les autres appels de `_window` (drapeau `qb_misread`) restent exacts.

### Replis si ça ne suffit pas

- **Coefficient**, avant `out_of_field = ...` (~4415) :
  `bold *= 1.35 * R.clip(1.0 + 0.015 * (78.0 - qbp["awareness"]) + 0.015 * (82.0 - qbp["accuracy"]), 0.7, 1.7)`
- **QB prudent après une interception** : plus de séparation exigée, retombe après des réussites, dosé par `sensitivity()`, pas pour un gunslinger.
- **Banc** pour un QB qui enchaîne les interceptions.

---

## 3. Passe 2D : courte encore trop sûre, sacks bas

| Passe (yards aériens) | Complétion rapide / 2D | INT rapide / 2D | Part rapide / 2D |
|---|---|---|---|
| Courte (< 8) | 69,4 / **76,1 %** | 1,7 / **0,5 %** | 67 / 53 % |
| Moyenne (8-17) | 60,7 / 58,8 % | 3,3 / 3,0 % | 24 / 36 % |
| Profonde (18+) | 36,5 / 41,3 % | **7,1** / 4,7 % | 9 / 11 % |
| Ballons jetés | 5,7 % | 2,4 % | |

7cff20cd a déjà nettement rapproché le 2D de la NFL (complétion 67 → 64,4 %, rating médian 106 → 98, profonde 45 → 41 %).

**Reste à faire en 2D :**

1. Courte : baisser la complétion de 76 vers 70 % et remonter les interceptions.
2. Sacks : **1,69 par match** (NFL 2,4), en baisse avec ce commit.
3. TD (1,90) et QB à 4 000 yards (22) encore hauts.
4. Profonde : dans la norme (NFL 35-45 %).

---

## 4. Gérer l'avance en 2e mi-temps

**Symptôme** *(ancien)* : jusqu'à 62 TD (record 55) et 6 600 yards (record 5 477) pour un QB.

**Code (`ai.py`), équipe devant :**

| Règle | Effet actuel |
|---|---|
| `clock_mode`, `MILK_Q4 = 300` | 5-minute offense sous 5:00, quel que soit l'écart |
| `situation_pass_prob`, Q3 | au plus -8 points de % de passes |
| `situation_pass_prob`, Q4 | réduction seulement sous 7:00 |

**Trou :** au Q4 entre 15:00 et 7:00, l'avance ne change rien.

**À faire :**

- Dès le Q3, moins de passes selon l'avance, de plus en plus avec le temps.
- 5-minute offense plus tôt si l'avance est grande (modèle : `hurry_window`). Exemple : 5:00 jusqu'à 7 points, puis +45 s par point ; possible dès le Q3.
- 7 points ou moins en début de Q3 : presque aucun changement.
- **Philosophie du coach :** prudent = gère plus tôt, agressif = attaque plus longtemps (`aggressiveness`) ; `run_pass` du coordinateur règle l'ampleur.

**Vérifier :** `stat_max_pass_td`, `top_qb_yards`, `points_per_team`, `one_score_share`, `blowout_share`.

---

## 5. Éviter les bons défenseurs (Revis)

**But :** bons coachs et bons QB ne lancent pas vers un corner comme Revis : il doit être **nettement le moins visé**.

| CB par quart de note, faible → meilleur | Rapide | 2D |
|---|---|---|
| Cibles par joueur | 76 / 102 / 92 / 79 | 61 / 57 / 57 / 56 |
| Yards par cible | 6,6 / 7,2 / 6,4 / 6,0 | 7,0 / 7,4 / 7,8 / 6,8 |
| Complétion | 69 / 62 / 61 / 58 % | 67 / 62 / 65 / 57 % |

Les meilleurs CB défendent mieux, mais sont autant visés que les autres (surtout en 2D).

**Cause :** la couverture pèse sur l'ouverture pendant l'action, rien ne fait éviter un défenseur avant le snap. `STAR_ATTENTION` ne vise que les receveurs.

**À faire :**

- **Coach :** progression qui commence loin du meilleur corner, selon son gameplanning (`_progression` dans `plays2d.py` ; `candidates` dans `resolve.py`).
- **QB :** exige une fenêtre plus nette face à un défenseur réputé ; un bon QB respecte cette méfiance, un mauvais lance quand même.
- Les cibles perdues vont aux autres receveurs.

---

## 6. Plaquages assistés

| Meilleur joueur | Rapide | 2D | NFL |
|---|---|---|---|
| Plaquages | 149 | 198 | 170+ (assistés compris) |
| Plaquages pour perte | **10** | 32 | 20-30 |

- **Aucun plaquage assisté** : un seul plaqueur par action (`game.py` ~1357 course, ~1461 passe).
- **`tfl` sur les courses seulement** : un sack n'ajoute que `sacks=1`.

**À faire :** 1 ou 2 assistants dans une colonne `assist_tackles`, et un sack compté aussi en plaquage et `tfl`. **Attention :** en 2D le meilleur est déjà à 198 en solo ; ajouter des assistés impose de répartir les plaquages solo. Adapter `stat_max_tackles` (`Game/league_health.py`) et `Game/boxscore.py`.

---

## 7. Les mêmes équipes dominent *(ancien, à diagnostiquer)*

À 19 saisons : persistance des victoires **0,59** (limite 0,42), 0,8 équipe à 15 victoires et plus par saison, 1 saison invaincue, 5 sans victoire. **Cause inconnue** : mesurer effectifs, coachs, maîtrise du playbook, argent.

---

## 8. Petits points

- Interceptions par poste (rapide / 2D) : CB 42 / 22 %, LB 30 / 31 %, S 28 / 47 % (en 2D les safeties en font trop, les CB trop peu).
- Audible oublié *(ancien)* : 3,1 yards d'écart avec l'audible appelé (limite 2,5).
- Fullbacks qui dérivent *(ancien)* : bloc de passe +10, catching -7, plus jeunes.
- Coordinateurs *(ancien)* : 2 saisons en moyenne.

---

## Vérifier après chaque fix

- `Game/reports/league_health.txt` et `.csv` : `int_per_team_game`, `completion_pct`, `sacks_per_team_game`, `qb_rating_mean`, `points_per_team` (à partir de la saison 3).
- Les quatre groupes de précision du point 1, dans les deux moteurs.
