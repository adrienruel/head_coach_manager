# Équilibrage : à corriger

Mesuré sur `6b966ab0` (health check du 30/12, 21 saisons sur 25). Les numéros de ligne datent de ce code. **Rien n'est implémenté.**

## Règles

- **Le 2D fait foi** : le corriger là où il a tort, puis aligner le rapide (tolérance environ 10 % ou 1 yard).
- Toute règle de jeu va **dans les deux moteurs** : `FootballEngine/plays2d.py` et `resolve.py`.
- Health check : juger à partir de la saison 3 (playbooks remis à zéro au départ).
- Repères NFL **de mémoire** : à vérifier avant un réglage fin.

## Ordre proposé

| # | Point | Type |
|---|---|---|
| 1 | Interceptions dues aux mauvaises décisions | conception |
| 2 | Passe courte trop sûre en 2D, écarts entre moteurs | réglage |
| 3 | Gérer l'avance en 2e mi-temps | règle d'IA |
| 4 | Éviter les bons défenseurs (Revis) | règle d'IA |
| 5 | Plaquages assistés et pour perte | stats |
| 6 | Les mêmes équipes dominent | **à diagnostiquer** |
| 7 | Petits points | divers |

Faire 2 avant de recaler le rapide pour 1 : les deux touchent à la complétion et aux interceptions.

## Niveau de la ligue (moteur rapide)

| Saisons | 3-8 | 9-14 | 15-21 | NFL |
|---|---|---|---|---|
| Points par équipe | 24-27 | 24-25 | 25-27,5 | 22-23 |
| Yards par course | 4,2-4,3 | 4,2-4,4 | 4,2-4,5 | 4,2-4,4 |
| Yards par tentative | 6,8-7,5 | 6,6-7,1 | 7,0-7,4 | 7,0 |
| Complétion (%) | 59-63 | 60-62 | 59-61 | 65 |
| Sacks par équipe et match | 2,0-2,3 | 2,1-2,4 | 2,2-2,3 | 2,4 |
| Rating moyen des titulaires | 83-94 | 83-90 | 84-90 | 92 |

**À préserver :** la passe ne s'emballe plus, les ratings sont crédibles, la note moyenne des titulaires est stable.

---

## 1. Interceptions

**But : awareness basse → mauvaise décision → interception.** Une bonne awareness doit presque supprimer ces erreurs.

### Constat

Par équipe et par match (NFL 0,75-0,8 ; limite 1,0) :

| Saisons | 1-5 | 6-10 | 11-15 | 16-21 |
|---|---|---|---|---|
| Valeurs | 1,09 1,00 0,97 1,00 0,91 | 1,16 1,13 0,89 0,89 0,86 | 1,02 0,97 0,98 0,98 1,08 | 1,09 1,07 1,08 1,15 **1,23** 1,07 |

- Des QB faibles jouent la saison entière (pire : 42 interceptions).
- Saison 7, pour 100 passes : note 70-76 → 4,2 ; 76-82 → 3,2 ; 82+ → 2,0 à 2,2.
- Profil du pire : précision et bras hauts, awareness très basse (Fox 54 / 89 / 91, 39 interceptions, pas gunslinger).

Banc d'essai, seul le QB change (interceptions pour 100 passes) :

| QB (awareness / précision / bras) | Rapide | 2D |
|---|---|---|
| Nul (54 / 89 / 91) | 3,0 | 2,5 |
| Faible (66 / 74 / 74) | 4,5 | 1,9 |
| Moyen (78 / 80 / 80) | 3,9 | 1,4 |
| Bon (90 / 90 / 87) | 2,0 | 1,5 |

En 2D, à précision et bras égaux (82), l'awareness 54 / 66 / 78 / 90 donne 2,2 / 1,4 / 1,2 / 1,05 : bon sens, trop faible.

**Cause :** en 2D la chance d'interception dépend des mains du défenseur et de la profondeur, pas du QB. Un QB imprécis exige même plus de séparation (`THR_ACC`), ce qui le protège.

### Deux sources à séparer

1. **Décision (dépend du QB)** : rare avec une bonne awareness, fréquente avec une basse.
2. **Malchance (tout QB)** :
   - drop qui finit chez un défenseur (aujourd'hui toujours incomplet, `w.mark("drop", ...)`) ;
   - passe cassée à la réception (`breakup`) qui reste en l'air (seul le ballon touché **en vol** peut être intercepté, `TIP_INT`) ;
   - autres ricochets.

Baisser la part « décision » des bons QB, compenser par la malchance, viser 0,75-0,8.

### Mécanique retenue : le défenseur que le QB ne voit pas (à mesurer)

Il croit la fenêtre ouverte et lance vers le défenseur : l'interception vient de la position des joueurs.

```
P(ne pas voir) = clip(0,012 x (88 - awareness), 0, 0,6)     # par défenseur et par action
```

Point de départ seulement : 41 % par défenseur à 54, sans doute trop.

- Modulé aussi par la pression, la maîtrise du jeu appelé, le déguisement du coordinateur défensif.
- Peut disparaître : surtout un LB ou un safety en zone venant de côté. Jamais le défenseur collé à son receveur.
- Ne pas punir deux fois : l'awareness joue déjà sur `read_ok`, `noise_sd`, `max_reads`. Surveiller la complétion à 54.
- Option : le défenseur pas vu part plus tôt sur le ballon.

| Où (`plays2d.py`) | Quoi |
|---|---|
| `pass_2d`, près de `read_ok` (~3319) | tirer une fois par action la liste des défenseurs pas vus |
| `_window` (~3006), `_lane` (~3776) | les ignorer, **seulement** dans la perception du QB |
| progression (~3520-3565) | passer la liste à ces deux fonctions |
| `_throw_and_catch`, `d.info["ball_t"]` (~4340) | option du départ anticipé |

Les autres appels de `_window` (drapeau `qb_misread`) restent exacts. Puis aligner `resolve.py` (~963).

### Replis si ça ne suffit pas

- **Coefficient 2D**, avant `out_of_field = ...` (~4415), mesuré à 4,2 / 3,1 / 1,8 / 1,35 (nul → bon) :
  `bold *= 1.35 * R.clip(1.0 + 0.015 * (78.0 - qbp["awareness"]) + 0.015 * (82.0 - qbp["accuracy"]), 0.7, 1.7)`
- **QB prudent après une interception** : plus de séparation exigée (`plays2d.py` ~3582, `resolve.py` ~855), retombe après des réussites, dosé par `sensitivity()`, pas pour un gunslinger.
- **Banc** pour un QB qui enchaîne les interceptions (aucune mise sur le banc pour performance trouvée).

---

## 2. Passe : courte trop sûre en 2D

200 matchs de la ligue 2050 par moteur, `6b966ab0` :

| Passe (yards aériens) | Complétion rapide / 2D | INT rapide / 2D | Part rapide / 2D |
|---|---|---|---|
| Courte (< 8) | 71,4 / **78,9 %** | 1,8 / **0,4 %** | 68 / 56 % |
| Moyenne (8-17) | 61,1 / 60,3 % | 2,9 / 3,2 % | 24 / 34 % |
| Profonde (18+) | 44,4 / 42,2 % | **8,1** / 3,9 % | 8 / 10 % |

| Ensemble, ballons jetés comptés | Rapide | 2D | NFL |
|---|---|---|---|
| Complétion | 63,6 % | 67,2 % | 65 % |
| Interceptions par tentative | 2,45 % | 1,69 % | 2,3 % |
| Ballons jetés | 4,7 % | 2,6 % | |
| Sacks par dropback | 5,6 % | 4,6 % | 6,5-7 % |

**À faire :**

1. **2D, court :** baisser la complétion vers 70 % et remonter les interceptions.
2. **Écarts entre moteurs :** complétion courte, interceptions courtes et profondes.
3. **Sacks :** les remonter, surtout en 2D.
4. **Profond :** dans la norme (NFL 35-45 %), au mieux une baisse légère.

**Garde-fou :** le health check est à 59-61 % de complétion (plus bas que ce banc) : ne pas la faire baisser en rapide.

**Volume (health check) :** environ 50 receveurs à 1 000 yards et 17 QB à 4 000 (NFL 25-30 et 10) ; 2 049 yards à la réception (record 1 964).

---

## 3. Gérer l'avance en 2e mi-temps

**Symptôme :** jusqu'à 62 TD (record 55) et 6 600 yards (record 5 477) pour un QB.

**Code (`ai.py`), équipe devant :**

| Règle | Effet actuel |
|---|---|
| `clock_mode`, `MILK_Q4 = 300` (~286, ~315) | 5-minute offense sous 5:00, quel que soit l'écart |
| `situation_pass_prob`, Q3 (~345) | au plus -8 points de % de passes |
| `situation_pass_prob`, Q4 (~340) | réduction seulement sous 7:00 |

**Trou :** au Q4 entre 15:00 et 7:00, l'avance ne change rien.

**À faire :**

- Dès le Q3, moins de passes selon l'avance, de plus en plus avec le temps.
- 5-minute offense plus tôt si l'avance est grande (modèle : `hurry_window`). Exemple : 5:00 jusqu'à 7 points, puis +45 s par point ; possible dès le Q3.
- 7 points ou moins en début de Q3 : presque aucun changement.
- **Philosophie du coach :** prudent = gère plus tôt, agressif = attaque plus longtemps (`aggressiveness`, +-30 % comme `hurry_window`) ; `run_pass` du coordinateur règle l'ampleur.

**Vérifier :** `stat_max_pass_td`, `top_qb_yards`, `points_per_team`, `one_score_share`, `blowout_share`.
**Non mesuré :** la part des TD marqués avec une grosse avance.

---

## 4. Éviter les bons défenseurs (Revis)

**But :** bons coachs et bons QB ne lancent pas vers un corner comme Revis.

**Aujourd'hui les meilleurs CB sont les plus visés** (saisons 2042-2043, 30 cibles et plus) :

| CB (note) | Cibles | Complétion | Yards par cible | TD | INT |
|---|---|---|---|---|---|
| 72 | 70 | 65,8 % | 8,05 | 6,5 % | 2,3 % |
| 77 | 86 | 65,0 % | 7,89 | 6,1 % | 3,1 % |
| 81 | 96 | 62,6 % | 8,09 | 6,6 % | 3,3 % |
| 86 | **97** | 60,5 % | **8,41** | **7,3 %** | 4,6 % |

(Temps de jeu et couverture du WR1 gonflent sans doute l'écart.)

**Cause :** la couverture pèse sur l'ouverture pendant l'action (`resolve.py` ~875-905), rien ne fait éviter un défenseur avant le snap. `STAR_ATTENTION` ne vise que les receveurs.

**À faire :**

- **Coach :** progression qui commence loin du meilleur corner, selon son gameplanning (`_progression`, `plays2d.py` ~329 ; `candidates` dans `resolve.py`).
- **QB :** exige une fenêtre plus nette face à un défenseur réputé ; un bon QB respecte cette méfiance, un mauvais lance quand même.
- Les cibles perdues vont aux autres receveurs.

**Vérifier :** cibles des meilleurs CB sous la moyenne, yards du WR1 face à eux.

---

## 5. Plaquages assistés et pour perte

**Constat :** meilleur plaqueur 111-124 (NFL 170+), meilleur en plaquages pour perte 9-10 (NFL 20+).

| Cause | Où | À faire |
|---|---|---|
| Un seul plaqueur par action, aucun assisté | `game.py` ~1357 (course), ~1461 (passe) | 1 ou 2 assistants (proches en 2D, tirage poste + `tackle` en rapide), colonne `assist_tackles` (~43) |
| `tfl` sur les courses seulement | `game.py` ~1357, ~1427 | un sack compte aussi en plaquage et `tfl`, comme une passe complétée en perte |

Adapter `stat_max_tackles` (`Game/league_health.py` ~124) et le box score (`Game/boxscore.py` ~160).

---

## 6. Les mêmes équipes dominent (à diagnostiquer)

À 19 saisons : persistance des victoires d'une année sur l'autre **0,59** (limite 0,42), 0,8 équipe à 15 victoires et plus par saison (en hausse), 1 saison invaincue, 5 sans victoire.

**Cause inconnue.** Mesurer avant de toucher : effectifs, coachs, maîtrise du playbook, argent.

---

## 7. Petits points

- Un défenseur à 16 interceptions (safety, 67 cibles ; record NFL 14) ; 32 passes défendues.
- LB : 28 % des interceptions (CB 47, S 25), paraît haut.
- Audible oublié : 3,1 yards d'écart par action avec l'audible appelé (limite 2,5).
- Fullbacks qui dérivent : bloc de passe +10, catching -7, plus jeunes.
- Coordinateurs : 2 saisons en moyenne.

---

## Vérifier après chaque fix

- `Game/reports/league_health.txt` (alertes) et `.csv` : `int_per_team_game`, `completion_pct`, `sacks_per_team_game`, `qb_rating_mean`, `points_per_team`.
- Interceptions par note de QB.
- Accord des deux moteurs.
