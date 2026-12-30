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

## Correctif 1 : le QB devient prudent après une interception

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

## Correctif 2 : mettre le mauvais QB sur le banc

En NFL, un QB à 6 ou 7 % d'interceptions perd sa place en cours de saison. Je n'ai pas trouvé de mise sur le banc pour mauvaises performances dans le jeu (recherche rapide ; `Game/dead_season.py` ne concerne que les fins de saison sans enjeu).

Idée : l'IA titularise le remplaçant quand le titulaire dépasse un seuil d'interceptions sur plusieurs matchs et que l'écart de note entre les deux est faible.

## Vérifier après le correctif

- `Game/reports/league_health.csv` : `int_per_team_game`, `completion_pct`, `sacks_per_team_game`, `qb_rating_mean`.
- La répartition par note de QB (tableau ci-dessus).
- L'accord des deux moteurs : un correctif mis d'un seul côté les désaligne.
