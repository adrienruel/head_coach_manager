# Interceptions : correctif à appliquer si le problème revient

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

## Correctif 1 (prioritaire) : faire peser le QB dans les interceptions du 2D, puis aligner le rapide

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
