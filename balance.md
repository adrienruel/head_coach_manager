# Attaque trop forte : marche à suivre

## Constat (health check du 24-25 déc., 25 saisons, `--cycle`)

| | Run précédent (`league_health_prev_strength`) | Run actuel (`league_health`) |
|---|---|---|
| Points par équipe | ~26,5 (24,8 en 2026) | ~29,4 (29,6 en 2026) |
| Yards par course | 4,45 | 4,65 |
| Interceptions par équipe et match | ~0,6 (0,80 en 2026) | ~0,5 (0,55 en 2026) |
| Sacks par équipe et match | 2,2 | 2,0 |

Fin de run : meilleur QB 6 711 yards (seuil 5 700), meilleur receveur 2 343 (seuil 2 100), plus d'une équipe à 15 victoires ou plus par saison, interceptions 0,50 (minimum 0,55).
L'écart est là dès la saison 2026 : ce n'est pas une dérive qui s'accumule, c'est un changement de niveau.

## Ce qui a changé entre les deux runs

1. Training camps des saisons simulées (`3d91b0c28`, `Game/headless.py`) : avant, le health check les sautait.
2. Mise en place des jeux (`efec7764b`, `FootballEngine/game.py` : `_run_threat`, `_counter_flow`).
3. Côté fort, défense qui le suit, appariements en man (`16cbef0d0`, `0ce7cf82e`).
4. `RUN_MEAN` 4,70 -> 4,90 et refit complet de `FootballEngine/abstract_fit.json` (`0ce7cf82e`).
5. Accélérations de l'autre appareil (`ac31807ee`, `f33b0eaa1`), annoncées « à résultats identiques ».

## A/B déjà fait (2 saisons seulement, donc du bruit)

Chaque variante = copie du projet + une seule pièce remise à l'état d'avant.

| Variante | Points 2026 | Points 2027 | INT/match 2026 |
|---|---|---|---|
| Actuel | 29,6 | 27,9 | 0,55 |
| Ancien `abstract_fit.json` + ancien `RUN_MEAN` | 28,5 | 27,9 | 0,60 |
| **Sans training camps** (`headless.py` d'avant `3d91b0c28`) | **26,7** | 28,0 | **0,82** |
| Sans mise en place des jeux (`game.py`/`concepts.py` d'avant `efec7764b`) | 30,2 | 28,7 | 0,58 |

Lecture :
- Seul le retrait des camps fait bouger 2026 (points -3, interceptions de 0,55 à 0,82, soit le niveau de l'ancien run).
- Ni le refit de l'abstrait ni la mise en place des jeux ne sont en cause.
- La note moyenne des titulaires est identique partout (78,9) : les camps ne gonflent pas les ratings. Hypothèse non vérifiée : ils font monter la maîtrise du playbook (connaissance des jeux), donc une attaque plus propre et moins d'interceptions.
- Non expliqué : en 2027, la variante sans camps est au même niveau que les autres (28,0). Les côtés fort/défense (point 3) n'ont pas été testés seuls.

## À faire

1. Lire ce que les camps changent (`Game/headless.py` autour de la ligne 49, `Game/lifecycle.py` `_offseason_prelude`, le code des camps et de la connaissance du playbook) et vérifier l'hypothèse « maîtrise du playbook ».
2. Mesurer l'effet de la maîtrise sur l'attaque et sur la défense (même mesure des deux côtés). Si l'attaque en profite nettement plus, c'est là que se trouve le déséquilibre.
3. Corriger de façon organique, sans boost : par exemple faire compter la maîtrise de façon symétrique, ou revoir la vitesse à laquelle elle monte. Ne pas retoucher les ratings ni l'équilibre âge/expérience (consigne en vigueur).
4. Tester le point 3 seul (côté fort + ajustement de la défense) : ancien `geometry.py`, `plays2d.py`, `scenes2d.py`, `audibles.py`, `game.py` d'avant `16cbef0d0`.
5. Refaire un health check complet et comparer avec `league_health_prev_strength.csv` : points par équipe 26-28 visés, interceptions >= 0,55, meilleur QB <= 5 700 yards.

## Comment relancer un A/B (pièges rencontrés)

- Ne pas utiliser un worktree git propre : il n'a pas les presets non committés (erreur `KeyError: 'long_snapping'`, le run meurt en silence).
- Copier le projet sans les gros dossiers : `robocopy` en excluant `.git`, `Game/presets_old` (3,4 Go), `Game/presets_backup_*`, `Game/reports`, `__pycache__`. Il reste environ 200 Mo. Recréer `Game/reports` et copier `Games/`.
- Lancer `python -m Game.league_health 2 --cycle` dans chaque copie (`--from-preset` échoue : `Games/2025/season_standings.csv` manque).
- Pas plus de 2 runs en parallèle en plus d'un autre health check : au-delà, `MemoryError` (31 Go de RAM, chaque run en prend ~3 à 5).
- Lancer les runs depuis un script Python qui attend ses sous-processus (`subprocess.Popen` + `wait`), sinon ils meurent avec la commande qui les a lancés.
- Lire `Game/reports/league_health.csv` de chaque copie ; colonnes utiles : `points_per_team`, `yards_per_carry`, `int_per_team_game`, `completion_pct`, `sacks_per_team_game`, `starter_grade`.
- Ne pas toucher au Python du dossier live pendant qu'un health check tourne.

## Fait le 25/12 (moteur 3D d'abord, abstrait aligné ensuite)

**Cause.** Pas la vitesse d'apprentissage : la défense apprend plus vite que l'attaque (maîtrise des appels 80 contre 67 en fin de 2e saison). Mais la maîtrise du jeu aidait le QB à lire la défense, sans rien donner à la défense en échange : 57 % de bonnes lectures en début de ligue, 76 % après deux saisons, alors que le réglage de l'awareness est centré sur 62 %.

**Changements**
- `resolve.disguise` (les deux moteurs) : une défense qui maîtrise son appel le déguise. `READ_DISGUISE_WEIGHT` 0,28, `READ_DISGUISE_REF` 47. Le poids de l'awareness ne change pas.
- `plays2d.T2` : `TACKLE_BIAS` 1,5 -> 1,65, `YAC_CTX` 0 -> -5, `READ_EDGE` 20 -> 23 (l'awareness garde son poids malgré les plaquages plus sûrs).
- `abstract_fit.json` refait sur le nouveau 2D (145 jeux).

**Mesures** (ligues mûres, saison 2030, 1 000 matchs en abstrait et 400 en 3D, ancien -> nouveau)

| | Ligue A abstrait | Ligue A 3D | Ligue B abstrait | Ligue B 3D |
|---|---|---|---|---|
| Points par équipe | 31,4 -> 29,0 | 31,4 -> 29,1 | 28,1 -> 25,6 | 26,9 -> 24,3 |
| Interceptions | 0,47 -> 0,62 | 0,43 -> 0,59 | 0,58 -> 0,75 | 0,46 -> 0,61 |
| Yards par course | 5,15 -> 5,00 | 5,32 -> 5,10 | 4,94 -> 4,77 | 4,73 -> 4,53 |

+10 d'awareness pour un seul QB : +1,5 point par match en 3D (± 0,9), +1,1 en abstrait (± 0,5). Côté fort seul : sans effet (28,7 sans, 28,1 avec, ± 0,4).

**Reste**
- Health check de 25 saisons à refaire avec le vrai preset (absent du dépôt) : c'est lui qui dira si le meilleur QB repasse sous 5 700 yards.
- Les points montent encore avec les années après une draft initiale (24 en 2026, 25 à 30 en 2030) : à maîtrise égale, ça vient des effectifs (OL titulaires +2 points, plaqueurs en baisse). Pas touché : c'est l'équilibre des notes.
- Yards par course : 4,6 à 5,3 selon la saison dans ces ligues, au-dessus du maximum de 4,8.
- FAIT (couvertures) : les défenses IA appelaient la cover 4 sur 39 à 45 % des passes. L'adaptation aux profondeurs de passe comparait aux parts brutes ; elle ne réagit plus qu'à l'écart avec une attaque ordinaire (`ai.DEPTH_NORMAL`, `ai.depth_fit`). Sur deux ligues de trois saisons : cover 3 35 à 38 %, cover 4 16 à 23 %, cover 1 12 à 17 %, cover 2 et cover 6 autour de 10 %, two-man 5 à 11 %, man 2 à 3 %. Effet sur l'équilibre, mêmes ligues : 0 à +0,6 point par équipe. Points dans ces ligues : 24,8 en 2026, 27,3 en 2027, 28,5 en 2028 ; yards par course 4,5 à 5,1.
- Outil de test « rotation aveugle » : 120 matchs, trop peu ; sur 700 matchs elle rapporte +3,3 points (± 0,7), +2,6 avant.

## Décomposition des points et des jeux (25/12, run en cours à la saison 15 sur 25, après le pull du moteur 3D)

Le health check n'a pas de décomposition par type de score. Mesures faites à la main sur les stats joueurs de 2039-2042 (`Game/reports/etat_exporte/Games/<année>/player_stats.csv`) et sur les journaux de jeu de 2043 (`Games/<année>/GameLogs/*_events.json`, dans le dossier temporaire `league_health_*` du run : une saison à la fois dans l'export, les journaux n'y sont pas). Repères NFL de mémoire (saisons récentes, ordre de grandeur) : à confirmer.

**Niveau du run** : 26,0 points par équipe en moyenne sur 15 saisons (24,2 à 27,8), contre 29,4 avant le pull. La NFL est à 22-23 : c'est encore trop haut d'environ 3 points.

**Par équipe et par match**

| | Moteur | NFL (environ) |
|---|---|---|
| Points | 25,7 | 22-23 |
| Jeux offensifs | 62,9 | 62-65 |
| Passes tentées + sacks | 31,8 | 36-37 |
| Courses | 31 | 26-27 |
| Yards par jeu | 6,15 | 5,4-5,6 |
| Yards par passe tentée | 8,2 (8,9 sur les journaux de 2043) | 6,5-7 |
| Yards par passe complétée | 12,6 | 10,5-11 |
| Pourcentage de passes complétées | 65 % | 64-65 % |
| Yards à la passe / à la course | 245 / 130 | 220-230 / 115 |
| TD à la passe / à la course | 1,8 / 1,2 | 1,4 / 0,9-1,0 |
| Field goals réussis | 1,55 sur 1,73 (90 %) | ~1,7 (85 %) |
| Interceptions lancées | 0,65 | 0,65 |
| Sacks subis | 2,1 | 2,4 |

**3e essai et possessions** (journaux de 2043, 272 matchs)

| | Moteur | NFL (environ) |
|---|---|---|
| 3e essai converti | 43,5 % | 39-40 % |
| 4e essai converti | 59 % (1,1 tenté par match) | 50-55 % |
| 1er essai converti en 1re / 2e descente | 26 % / 41 % | 25-28 % / ~40 % |
| Yards par jeu en 1re / 2e / 3e descente | 6,25 / 6,3 / 5,8 | 5,3-5,5 en 1re et 2e |
| Possessions par équipe et match | 10,4 | 11-12 |
| Jeux par possession | 6,2 | 5,8 |
| Secondes par jeu | 29 | 27-28 |
| Pénalités par équipe et match | 6,1 | 5-6 |
| Début moyen de possession | ligne des 30 | ligne des 29-30 |
| Possessions finissant en TD | 31 % | 22-24 % |
| en field goal réussi | 14,6 % | 13-15 % |
| en punt | 31 % | 36-38 % |
| en perte de balle | 13,6 % | 11-12 % |

**Jeux explosifs** (journaux de 2043)

| | Moteur | NFL (environ) |
|---|---|---|
| Passes de 10 yards ou plus | 40,8 % | ~26 % |
| Passes de 20 yards ou plus | 13,4 % (4,1 par équipe et match) | 8-9 % (2,5-3) |
| Passes de 40 yards ou plus | 1,3 % | ~1 % |
| Courses de 20 yards ou plus | 1,0 % (0,3 par équipe et match) | correct |

**Lecture**
- Le 3e essai (+3 points de conversion) et le nombre de possessions (un peu bas) n'expliquent pas l'écart de scoring.
- Le surplus vient du rendement par jeu, surtout à la passe : trop de passes de 10 yards ou plus et de 20 yards ou plus. Ça donne ~8 points de possessions en plus en TD, prises sur les punts, et ~0,4 TD à la passe en trop par match.
- La précision est correcte (65 %, interceptions normales) : le défaut est la distribution des gains (profondeur de la passe et yards après la prise), pas la complétion. Hypothèse de l'utilisateur à vérifier : les QB sont encore un peu trop forts.
- Équilibre course/passe inversé par rapport à la NFL : 31 courses contre 26-27 et 32 passes contre 36-37 (50-52 % de passes contre 57-60 %). Le rendement de la course est correct, c'est le volume qui est trop haut (+15 yards et +0,25 TD par match).
- Sacks un peu bas (2,0-2,3 contre 2,4), ce qui aide le QB. Field goals à 90 % : trop haut mais poids faible.
- Les yards par passe tentée diffèrent entre les stats joueurs (8,2) et les journaux (8,9) : à vérifier (ce que chaque source compte).

**À faire**
1. Séparer les passes de 20 yards ou plus par profondeur de la passe et par yards après la prise ; croiser avec la qualité du QB, de la couverture et de la pression pour voir si le bras du QB ou les receveurs gonflent les gains.
2. Corriger de façon organique (bras du QB, pression, couverture, yards après la prise), sans boost, puis refaire la mesure ci-dessus. Cibles : yards par passe tentée 6,5-7,5, passes de 20 yards ou plus à 8-10 %, possessions en TD à ~25 %.
3. Regarder le volume de courses (31 contre 26-27) : choix d'appel de l'IA (`ai.py`) plutôt que rendement.

## Fait le 25/12, deuxième passe (yards par passe, volume, profondeur)

**Causes**
- `ai.py` traitait chaque 1re et 10 comme une situation « 10 yards ou plus à faire » : passes courtes x 0,5, intermédiaires et profondes x 1,4. Résultat : 30 % de concepts courts, 8,5 yards en l'air par passe complétée (~6 en NFL). Les yards après la prise étaient normaux (5,4 par passe complétée).
- La profondeur suivait aussi la maîtrise MOYENNE de tous les concepts d'une profondeur : le court (29 concepts, beaucoup jamais travaillés) perdait un quart de son poids.
- En 3D, la pression changeait peu le lancer : 53 % de réussite et 6,7 yards par passe sous pression, contre 67 % et 7,4 dans une poche propre.

**Les QB sont-ils trop forts ?** Pas en général : 1,0 yard par passe entre le quart des moins bons QB et le quart des meilleurs en 3D, 0,4 en abstrait. L'awareness garde son poids (35 % de l'effet de la précision).

**8,2 ou 8,9 yards par passe tentée ?** Les passes jetées dehors : 9 % des tentatives, comptées par les stats joueurs (règle NFL). Les journaux les notent `throwaway` : les laisser de côté donne le chiffre le plus haut. Garder celui des stats joueurs.

**Changements**
- `ai.PASS_BASE` 0,50 -> 0,57 ; `ai.PASS_DEPTHS` (0,72 / 0,19 / 0,09) ; `ai.distance_depths` : seules la 2e et 10 et les 3e et longs vont chercher plus loin ; `ai.DEPTH_BEST` : profondeur jugée sur les 8 concepts les mieux connus. Même règle avec une call sheet (`sheet_caller`).
- `ai.DEPTH_NORMAL` remesuré (0,525 / 0,355 / 0,12) : les défenses s'adaptent à l'écart avec cette attaque ordinaire.
- `plays2d.T2` : `TACKLE_BIAS` 1,65 -> 2,0, `YAC_CTX` -5 -> -10, `ERR_PRESSURE` 1,45 -> 2,0.
- `abstract_fit.json` refait sur le 3D.

- Accord des moteurs en match : à appels égaux, l'abstrait restait 0,8 yard par passe sous le 3D alors que le banc d'essai était calé. En match (tags, motions, formations), le 3D gagne plus sur les passes courtes et moins sur les écrans : `resolve.Tuning.MATCH_YAC` (court x 1,22, écran x 0,85), appliqué en match seulement. L'abstrait jetait aussi trop de ballons (9,8 % des tentatives, maintenant 6,9 %).
- `plays2d.T2.READ_EDGE` 23 -> 26 : +10 d'awareness rapporte +1,2 à +1,7 point par match en 3D (± 1,1), comme avant cette passe.

**Les attaques à 40 points et les QB à 5 900 yards : les concepts.** Dans une ligue de 4 saisons, la moyenne était bonne mais une équipe (Jets, QB Valdez, note 86) gagnait 10,5 yards par passe et marquait 40 points par match. En échangeant ses joueurs avec ceux d'une équipe faible : QB -4 points, receveurs -7, ligne -5,5, tous les joueurs d'attaque -14 ; il restait ~6 points dus aux jeux appelés. Le curl rapportait 11,7 yards par passe tentée (80 % de réussite), le waggle et le drive plus de 10, contre 4 à 5 pour le sprint out ou le pa_leak : `plays2d.T2.CONCEPT_ADJ` leur donnait des bonus (+9, +21, +7), hérités d'un ancien calage sur l'abstrait.
- Tous les concepts recalés sur leur valeur EN MATCH (900 matchs par mesure, yards par dropback, interception = -45, corrigés de l'attaque, de la défense et de la situation). Chacun garde environ un tiers de son écart à la moyenne de sa profondeur. Écart-type entre concepts courts 1,13 -> 0,56, intermédiaires 1,33 -> 0,67 (après la première des deux étapes).
- `READ_EDGE` revient à 24 ; passes de `abstract_fit.json` refaites ; `MATCH_YAC` court 1,3.

**Mesures** (4 ligues mûres, 800 matchs en 3D et 1 000 en abstrait ; ces ligues marquent ~1,5 point de plus que le vrai preset)

| | 3D avant | 3D maintenant | Abstrait avant | Abstrait maintenant | Cible |
|---|---|---|---|---|---|
| Points | 28,3 | 23,4 | 27,8 | 23,2 | 22-23 (vrai preset) |
| Passes tentées + sacks | 31,7 | 35,7 | - | 36,2 | 36-37 |
| Courses | 29,5 | 26,2 | - | 27,5 | 26-27 |
| Yards par jeu | 6,20 | 5,48 | - | 5,32 | 5,4-5,6 |
| Yards par passe tentée | 8,66 | 7,00 | 7,98 | 6,43 | 6,5-7,5 |
| Yards par passe complétée | 13,9 | 11,1 | - | 10,1 | 10,5-11 |
| Complétion | 62 % | 63 % | - | 64 % | 64-65 % |
| Passes de 10 yards ou plus | 36 % | 29 % | - | 28 % | ~26 % |
| Passes de 20 yards ou plus | 12,1 % | 7,9 % | 11,0 % | 6,6 % | 8-10 % |
| Passes de 40 yards ou plus | 2,8 % | 1,6 % | - | 0,7 % | ~1 % |
| Interceptions | 0,64 | 0,65 | - | 0,72 | 0,65 |
| Sacks | 2,9 | 3,0 | 2,2 | 2,45 | 2,4 |
| Yards par course | 4,85 | 4,83 | 4,88 | 4,71 | 4,8 au plus |
| 3e essai converti | 43,8 % | 41,3 % | - | 40,8 % | 39-40 % |
| Possessions en TD | 31 % | 24,5 % | 31,6 % | 24,5 % | ~25 % |

**Ligue simulée** (draft initiale, playbook à zéro, moteur abstrait), avant et après le recalage des concepts

| | 2026 | 2027 | 2028 | 2029 |
|---|---|---|---|---|
| Points par équipe | 21,3 -> 20,9 | 24,5 -> 22,6 | 25,4 -> 23,5 | 26,2 -> 24,1 |
| Meilleur total à la passe | 5 949 -> 5 228 | 5 902 -> 4 684 | 5 898 -> 4 992 | 5 389 -> 5 216 |
| Meilleur total à la réception | 1 928 -> 1 425 | 2 017 -> 1 537 | 1 877 -> 1 470 | 1 820 -> 1 492 |

**Reste** : le health check de 25 saisons avec le vrai preset. Les points montent encore un peu avec les années (21 -> 24), comme avant.

## Health check de 25 saisons après la deuxième passe (25/12, `--cycle`, ligue du dépôt et non le vrai preset)

| | Run du 24-25/12 (vrai preset) | Ce run |
|---|---|---|
| Points par équipe | 29,4 | 22,7 (20,9 à 24,1) |
| Yards par course | 4,65 | 4,41 |
| Interceptions par équipe et match | ~0,5 | 0,63 (0,48 sur les 5 dernières saisons) |
| Sacks par équipe et match | 2,0 | 2,16 |
| Complétion | - | 67,1 % (69,0 % sur les 5 dernières saisons) |
| Meilleur QB, fin de run | 6 711 yards | 5 317 (moyenne des 25 saisons 5 310, record 5 996) |
| Meilleur receveur, fin de run | 2 343 yards | 1 615 (record 1 819) |

**Alertes d'équilibre restantes** (5 dernières saisons) : complétion 69,0 % (maximum 68), interceptions 0,48 (minimum 0,55), 1,4 équipe à 15 victoires ou plus par saison (maximum 0,8), mêmes équipes en tête d'une année sur l'autre (0,57, maximum 0,42).

**Pourquoi la complétion monte et les interceptions baissent avec les années** (25/12, notes seulement étudiées, rien de modifié)

Deux ligues de 13 saisons à matchs raccourcis, avec et sans prospects emblématiques : même dérive dans les deux, donc ni le hasard ni les emblématiques.

| | Début (2026-2028) | Fin (2036-2038) |
|---|---|---|
| Précision des 32 meilleurs QB | 85-86 | 91-93 |
| Man coverage des 64 meilleurs CB | 82-83 | 86-89 |
| Note des 96 meilleurs WR | 80 | 82 |

- Les recrues sont stables (les 8 meilleurs QB d'une classe : 78-79 de précision, potentiel 93 à 95) et la progression par âge aussi. C'est le renouvellement : les joueurs de la ligue de départ sont moins bons que ce que le générateur et la progression actuels produisent, et ils sont remplacés en ~10 ans.
- La précision monte le plus chez les QB : elle part haut à la génération, et `lift_potentials` ajoute les mêmes points de potentiel à tous les attributs. Le déclin tardif des QB joue peu avant 32 ans.
- Effet mesuré sur ces deux ligues vieillies (abstrait, 800 à 1 000 matchs) :

| | Complétion | Interceptions | Points |
|---|---|---|---|
| Ligues vieillies | 68,7 % | 0,51 | 23,2 |
| Précision des QB -5,5 | 65,9 % | 0,57 | 22,5 |
| Routes et mains des WR et TE -4 | 66,3 % | 0,63 | 21,6 |
| Les deux | 64,1 % | 0,69 | 21,5 |

Les QB ne sont donc que la moitié de l'explication : les receveurs comptent autant pour la complétion et davantage pour les interceptions. En face, la zone coverage des CB reste à 90.

**Correction faite le 25/12 (validée par l'utilisateur)** : `temper_skills` dans `Draft/generate_prospects_potential.py`, sur les nouvelles classes seulement (joueurs en place, progression et âge inchangés).
- Potentiel retiré en moyenne : précision des QB -7, routes des WR et TE -4, mains -3 ; de 50 à 150 % de cette moyenne selon le prospect, jamais sous son niveau actuel.
- On change la distribution, pas le plafond : 12 % des prospects sont des surdoués et gardent tout leur potentiel.
- 6 classes générées avant / après : parmi les 8 meilleurs QB de chaque classe, 30 sur 48 avaient 99 de potentiel en précision, maintenant 1 sur 48 (moyenne 95 -> 88).
- Ligue à l'équilibre reconstituée (24 classes, vraie progression, vraies retraites ; estimation, pas une ligue jouée), par ligue :

| | Avant | Après |
|---|---|---|
| Précision des 32 meilleurs QB | 93,0 | 88,6 |
| Parmi eux, QB à 95 ou plus | 15 | 5 |
| Parmi eux, QB à 99 ou plus | 5,5 | 1,2 |
| Routes des 96 meilleurs WR | 87,5 | 85,8 |
| Mains des 96 meilleurs WR | 89,6 | 88,1 |

**Reste** : health check de 25 saisons à refaire (complétion 64 à 66 %, interceptions vers 0,6 et points vers 22 attendus en fin de run). Si c'est trop ou pas assez : `SKILL_CUTS` et `GIFTED_SHARE`.

## Dérive avec les années : revue de toutes les stats (25/12, avant la correction des nouvelles classes)

Sources : 112 couples poste / attribut dans deux ligues de 13 saisons (matchs raccourcis), 180 stats du health check de 25 saisons. Rien de modifié.

**Notes : elles montent, puis s'arrêtent.** Note moyenne des titulaires 76,8 (2026) -> 79,0 (2034), puis 78,6 à 79,1 jusqu'en 2050. C'est le remplacement de la ligue de départ, pas une inflation sans fin. Hausse moyenne en ~10 ans : technique +3,0, physique +1,9, mental +0,6.

| Meilleurs titulaires, début -> après 10 ans | |
|---|---|
| Note par poste | P +3,9 ; OL +3,0 ; QB +2,8 ; DL +2,8 ; WR +2,2 ; LB +2,0 ; CB +1,9 ; TE +1,3 ; K +1,2 ; RB +0,8 ; S +0,8 |
| Plus fortes hausses hors gabarit | RB routes +6,6 ; QB précision +6,2 ; RB mains +6,0 ; CB man coverage +5,3 ; P précision +5,2 |
| Gabarit (`size`, trait fixe) | +3 à +7,5 à tous les postes de champ (OL +7,5) : vient de la génération et du choix des joueurs, pas de la progression |
| Encore en hausse sur les 5 dernières saisons | QB précision +3,0 ; LB (technique de pass rush +3,7, plaquage +2,9) ; DL plaquage +2,6 |
| En baisse | TE pass block -5,3 et run block -4,4 (force) ; endurance RB -2,6 et CB -2,5 |

**Stats de match** (saisons 2027-2031 -> 2046-2050)

| | Début | Fin | |
|---|---|---|---|
| Complétion | 65,3 % | 69,0 % | dérive, monte encore : correction des nouvelles classes à vérifier |
| Interceptions par équipe et match | 0,69 | 0,48 | dérive, baisse encore : idem |
| Receveurs à 1 000 yards | 23 | 37 | dérive : idem |
| QB à 4 000 yards | 8 | 12 | dérive : idem |
| Yards par course | 4,77 | 4,33 | baisse jusqu'en 2035, stable ensuite |
| Coureurs à 1 000 yards | 19 | 11 | idem |
| Victoires expliquées par l'effectif (`wins_explained_by_engine`) | 0,30 (2027-2033) | 0,13 (2042-2050) | à surveiller : indicateur bruité (32 équipes), poids `Players/engine_weights.csv` calés avant l'équilibrage |
| Échanges joueur contre choix, hors draft | 9,3 (2027-2033) | 4,4 (2042-2050) | à surveiller |

Sans tendance nette : points, sacks, fumbles, pénalités, FG, blessures, écart de victoires entre équipes, équipes à 15 victoires, âge des titulaires.

**Cause de la baisse au sol** : le front défensif. Dans les ligues vieillies, 4,15 yards par course ; avec DL et LB à -3 : 4,83 ; avec le run block de l'OL à +3 : 4,38 ; le gabarit de la défense n'y change rien (4,14). La DL gagne autant que l'OL, mais les RB presque rien.

**Suivi automatique** (`Game/health_drift.py`) : à partir de 8 saisons, le Health check compare le début du run (saisons 2 à 6) et la fin (5 dernières), pour chaque attribut de chaque poste et 24 stats. Tableau complet dans `Game/reports/drift.txt`, notes saison par saison dans `Game/reports/ratings_history.csv`, alertes « Drift of ... » dans `league_health.txt`, avec `settled` (stabilisé) ou `still rising / still falling` (bouge encore). Limites : 3 points de note, 4 points par attribut (s'il pèse au moins 5 % de la note du poste), et `STAT_LIMITS` pour les stats. La référence est le début du run : après un `--cycle`, le preset de départ contient déjà les joueurs du run précédent.

## Détails de match ajoutés le 25/12 (4 ligues mûres ; par équipe et par match)

| | Abstrait avant | Abstrait maintenant | 3D avant | 3D maintenant |
|---|---|---|---|---|
| Points | 23,8 | 24,5 | 23,3 | 24,2 |
| Field goals tentés | 1,69 | 1,91 | 1,76 | 1,96 |
| dont avant la 4e tentative | 0 | 0,20 | 0 | 0,16 |
| Pénalités | 6,3 | 6,4 | 6,1 | 6,4 |
| Ballons perdus (fumbles) | 0,45 | 0,56 | 0,34 | 0,52 |

Le demi-point de plus environ vient surtout des mi-temps qui se terminaient à portée de field goal sans qu'il soit tenté (0,1 par équipe, maintenant presque jamais). NFL : ~1,9 field goal tenté, ~0,5 fumble perdu.
Mesures : 600 (avant) et 1 000 matchs en abstrait, 300 en 3D. Réglages : `ai.FG_LAST_PLAY`, `resolve.Tuning.CATCH_FUMBLE_RATE` et `RETURN_FUMBLE_RATE`, `game.BLOCK_TD`, `game.LIVE_FOUL_RATE`.

## Coups de pied bloqués, liés au travail des équipes spéciales (26/12 ; 2 800 matchs, 4 ligues mûres)

| Part bloquée | Avant | Ligue maintenant | Équipe qui travaille beaucoup : elle bloque / elle subit | Équipe qui ne travaille pas : elle bloque / elle subit |
|---|---|---|---|---|
| Punts | 1,2 % | 0,7 % | 1,2 % / 0,3 % | 0,5 % / 0,7 % (*) |
| Field goals | 0 | 2,1 % | 3,6 % / 0,8 % | 1,1 % / 3,0 % |
| Extra points | 0 | 1,3 % | 2,3 % / 0,5 % | 0,5 % / 2,0 % |

« Travaille beaucoup » : préparation 97, connaissance des phases 80. « Ne travaille pas » : 50 et 40. En face, une équipe moyenne (70 et 57). (*) mesuré juste avant le dernier réglage des punts, l'écart est un peu plus large depuis.
La réussite par distance n'a pas bougé : les blocages remplacent une partie des ratés. Un field goal bloqué est ramené pour un touchdown environ une fois sur onze ; un extra point ramené vaut 2 points à la défense.
Réglages : `special_teams.BLOCK_WEIGHT` (préparation, connaissance, talent, coordinateur) et `BLOCK_EDGE_MAX`, `punt_calls.BLOCK_BASE`, `FG_BLOCK_AT_30`, `FG_BLOCK_YARD`, `game.FG_BLOCK_TD`, `game.BAD_SNAP_BLOCK`.

## À revoir : l'avantage d'un bon plan de match (26/12)

Un plan simple qui lit la situation (course en yards courts, passe à la bonne profondeur en 3e essai, jeu court en zone rouge : `Tests/test_2d_exploits.GamePlan`) ne bat plus l'IA que de
1,2 point par match (+/- 0,9 ; 500 matchs en 3D), contre 4,9 avant les équilibrages des 24 et 25/12. Les concepts ont été rapprochés et l'IA choisit mieux ses profondeurs : les choix du joueur pèsent donc moins.

### Réponse (02/01/2027, 2D, 420 matchs par ligne, marge d'environ 0,8)

| À la place de l'IA | Points par match |
|---|---|
| Douze jeux dans le même ordre, deux alignements (l'ancien plan du test) | -1,6 |
| Plan varié : trente jeux, chacun depuis son personnel, qui lit la situation | +3,3 |
| `expert.py` avec les rendements à jour | +4,5 |

- Les choix comptent : +3 à +4,5 points, la cible fixée le 26/12. Le plan du test ne perdait que par répétition.
- `expert_priors_2d.json` datait d'avant les équilibrages (curl à 9,3 yards, 4,2 aujourd'hui) : refait sur 500 matchs.
- Étiquettes « bat telle couverture » : mesurées dans l'alignement d'origine du jeu. Au banc, 73 % de l'écart annoncé se retrouve depuis ce personnel, 24 à 51 % depuis un autre. En match, tous appels confondus, 17 %. Le playbook le dit maintenant sous la grille des couvertures.
- Bien savoir ses jeux vaut environ 2,6 yards par passe (effectifs de départ contre jeu su à 100).

## Les décisions du joueur comptent-elles ? (26/12, abstrait et 2D, 1 000 à 1 200 matchs par ligne)

Objectif : que le mode coach serve à quelque chose. Si tout se joue sur le niveau des joueurs, c'est un mode GM.

**Impact des coachs** (même effectif des deux côtés, seul le staff change, abstrait)

| Staff | Points par match | Victoires |
|---|---|---|
| Complet 92 contre 78 (10e et 90e percentile réels : les coachs de la ligue sont entre 75 et 95, écart-type 6) | +6,7 | 73 % |
| Head coach seul / OC seul / DC seul / coachs de poste seuls | +2,1 / +1,7 / +1,5 / +1,6 | 54-59 % |
| Complet 90 contre 65 / 65 contre 45 | +14,5 / +9,8 | 90 % / 78 % |

Variance de la force des équipes (8 effectifs réels croisés avec 8 staffs réels, 120 matchs par couple) : effectif 88 %, staff 8 %, interaction 4 %. Écart-type : effectif 7,8 points par match, staff 2,4. Les coachs ne sont pas anecdotiques, mais la ligue les resserre entre 75 et 95 et l'écart de talent entre effectifs est grand (certains effectifs à -19 points contre la référence). Écart de force réelle des équipes : 0,18 contre 0,145 en NFL.

**Impact des décisions** : `FootballEngine/expert.py`, un contrôleur scripté qui joue à la place du joueur avec ce que l'interface montre (tendances de la défense, carnet de la défense sur nos procédures, maîtrise des jeux, force de la ligne, film du match). Même équipe, même staff, expert contre IA, aucun levier = contrôle.

| Levier | Abstrait (points/match) | 2D (points/match) |
|---|---|---|
| Contrôle (doit valoir 0) | -0,03 | +0,49 |
| Tous les leviers | +0,88 (± 0,7) | +0,40 (± 0,8) |
| Choix des passes (fit + rendement par jeu) | +0,38 | -1,09 |
| Carnet de la défense (ne pas rejouer ce qu'elle attend) | +0,07 | +0,58 |
| Course (côté fort, counter, draw) | +0,22 | +0,45 |
| 4e essai (points attendus) | +0,33 | +0,62 |
| Appariements en man (meilleur CB sur le meilleur receveur, 2D) | non testé | **+1,54 (≈ +1,05 contre le contrôle)** |

Lecture :
- Les décisions rapportent à peine plus que le bruit (± 0,7). Le seul levier qui ressort est les appariements en man.
- Un point de « fit » (couverture attendue) ne vaut que 0,14 yard par passe, alors que les jeux diffèrent de 4 à 8 yards de base (le `curl` fait 12,7 yards par jeu, un écran ~5). Choisir par « fit » sans regarder le rendement perd 2,4 points ; en 2D le choix par rendement perd encore 1,1 point : la sélection de jeux de l'IA (mélange de concepts) est difficile à battre, et le mélange compte (le moteur punit déjà la prévisibilité : carnet de la défense, ajustement de mi-temps).
- Un tag « beater » qui tombe juste vaut ~0,5 yard par passe (8,1 contre 7,6 yards), soit 1 à 2 points par match au mieux. Le carnet de la défense (-12 points si on répète, +6 si on dévie) est le seul gros levier, mais l'IA se répète peu.
- Limites : le gameplan de la semaine, les audibles, les temps-morts et les décisions défensives (coverage, blitz) ne sont pas dans l'expert ; l'expert est plus faible qu'un bon joueur humain ; les mesures à ± 0,7 ne séparent pas +0,4 de 0.

**Ce que je recommande (par ordre)**
1. **Faire payer les décisions visibles du joueur, pas les notes cachées** : les appariements en man (déjà +1 point) ; étendre aux safeties/linebackers et au plan de semaine ; faire payer plus fort l'anticipation juste (tag, blitz attendu), à la taille de l'effet d'un coach (~2 points par match pour un head coach) et pas à 0,5 yard.
2. **Rendre l'IA plus lisible, donc exploitable** : une défense IA qui appelle trop souvent la même couverture dans la même situation (cover 4 sur 45 % des passes) donne au joueur quelque chose à lire. Aujourd'hui l'IA est trop uniforme pour qu'une lecture rapporte.
3. **Réduire l'écart de talent entre effectifs vers la NFL** : force réelle 0,18 contre 0,145 ; les alertes de parité (persistance des victoires 0,48 contre 0,42 maximum, équipes à 15 victoires ou plus) disent la même chose. Plus l'écart de joueurs est resserré, plus staff et décisions pèsent dans le résultat.
4. **Reprendre la mesure** avec un expert plus complet (gameplan, audibles, défense) pour savoir si +3 à +4 points par match d'avantage à un bon joueur sont atteignables ; cible de conception : une bonne gestion vaut à peu près un cran de staff.

Piège : le contrôle 2D est à +0,49 (couple d'équipes et ordre domicile/extérieur) : toujours comparer au contrôle. Priors du rendement par jeu : `FootballEngine/expert_priors.json` (abstrait) et `expert_priors_2d.json` ; à refaire si le moteur change.

**Audibles (27/12, 2D, 1 000 matchs par ligne).** Avec un contrôleur qui a la main au pré-snap, les audibles automatiques du staff sont coupés : présnap passif 0,00, contrôle (staff qui audible) +0,49, donc les audibles du staff valent ~+0,5 point par match. L'expert lit la coquille (safeties hauts, corners au press, joueurs dans la boîte) :
- première version (change vers le jeu au meilleur rendement moyen) : audible sur 99,6 % des jeux, **-7,8 points par match** (27,7 % de victoires). Toujours les mêmes jeux, donc lisibles par le carnet de la défense. Leçon : le moteur punit bien un joueur qui audible sans raison.
- version limitée (même profondeur, selon le « fit » de la coquille ; passe si la boîte est chargée ; course si la boîte est vide et deux safeties hauts) : **-0,12 point** ; avec tous les autres leviers +0,58.
Conclusion : en l'état, lire la coquille ne rapporte rien de mesurable. Ni l'audible, ni le choix du jeu, ni le carnet, ni le 4e essai, ni la course ne battent l'IA de plus d'un point ; seuls les appariements en man ressortent (~+1).

## Plan de match de la semaine : mesure de son impact (27/12)

Mécanique (`FootballEngine/gameplan.py`) : au plus 2 focus par côté du ballon, chacun donne `FOCUS_POINTS` (2,75) × qualité du coordinateur (0,6 à 1,0) × poids de la semaine (1,0 + 0,35 par jour d'entraînement + 0,05 par séance de vidéo, plafonné à 1,6) × adéquation à l'adversaire (`matchup_fit`, de 0,3 à 1,9), quand le jeu appelé (ou la défense face à lui) relève du focus. S'y ajoutent des joueurs doublés (2 au plus par côté) et les appariements en man.

Protocole : 6 duels d'équipes réelles différentes, l'équipe X avec une condition de plan, l'équipe Y avec le plan du staff IA dans tous les cas, mêmes graines ; écart de points par match de X contre la condition « sans plan » (la même paire). Les conditions « meilleur », « pire » et « générique » reçoivent la semaine complète (3 jours d'entraînement, 2 séances de vidéo). Scripts : `planfx.py` (dossier de travail), conditions décrites ci-dessous.

| Plan de X | Abstrait (2 400 matchs) | 2D (900 matchs) |
|---|---|---|
| Sans plan | 0 | 0 |
| Plan du staff IA | **+2,5** (± 0,6) | **+2,5** (± 0,9) |
| Meilleur plan par adéquation à l'adversaire (2 focus offense et défense au `matchup_fit` le plus haut) | +3,8 | +3,4 |
| Pire plan par adéquation | +1,3 | +0,1 |
| Plan générique (run_inside + pass_short, stop_inside + cover_short) | **+4,2** | **+3,2** |
| Plan du staff IA avec un staff à 92 contre 78 | +2,6 | +2,2 |

Lecture :
- Le plan de la semaine vaut de +1 à +4 points par match : c'est du même ordre qu'un head coach (+2,1) et plus que tout ce que l'expert a trouvé en match (≤ +1). Un joueur qui prépare sa semaine a donc un levier réel.
- Choisir contre l'adversaire vaut peu : le meilleur plan ne bat le pire que de 2,5 points en abstrait (3,3 en 2D), et le **plan générique (les jeux les plus fréquents) bat le « meilleur » plan par adéquation** (+4,2 contre +3,8 en abstrait). La bonne décision n'est donc pas de viser la faiblesse de l'adversaire mais de couvrir le plus de jeux appelés : stratégie dominante, peu de profondeur. Le facteur d'adéquation (0,3 à 1,9) ne pèse pas assez devant la fréquence des jeux du focus.
- Le niveau du staff ne change presque rien au plan : 92 contre 78 donne +0,1 point, la qualité du coordinateur n'intervient que de 0,6 à 1,0 sur un bonus.
- Non mesuré : l'apport de chaque jour d'entraînement et de la vidéo (de 1,0 à 1,6), les joueurs doublés, les appariements dans le plan de semaine (aujourd'hui en match seulement).

Suites pour que le plan soit une vraie décision : faire monter le poids de l'adéquation à l'adversaire (ou borner ce que rapporte un focus sur des jeux déjà très fréquents), faire payer un focus qui vise une vraie faiblesse, et rendre la qualité du coordinateur lisible dans le résultat.

## Les voies pour rendre les décisions organiques : test de chacune (27/12, abstrait, 1 800 matchs par ligne)

Même protocole que le plan de semaine (6 duels d'équipes réelles, points par match contre « sans plan »), chaque voie prototypée sans toucher au code du dépôt (correctif dans le banc d'essai). « Écart » = meilleur plan moins pire plan : ce que vaut de bien décider.

| Variante | Plan IA | Meilleur | Pire | Générique | Écart |
|---|---|---|---|---|---|
| Aujourd'hui (bonus plat × adéquation 0,3-1,9) | +2,5 | +3,8 | +1,3 | **+4,2** | 2,5 |
| **Voie 2**, adéquation centrée (K × (adéquation − 0,90)), K = 1,5 | +0,6 | +2,1 | -1,3 | -0,9 | 3,4 |
| **Voie 2**, K = 3 | +0,7 | **+3,1** | **-3,6** | -1,6 | **6,7** |
| **Voie 1**, le focus travaille la maîtrise (+15 sur les jeux du focus, -5 sur les autres, plus de bonus plat) | +1,1 | +1,4 | +1,2 | +0,3 | 0,2 |
| **Voie 3**, joueurs doublés (ce qui existe : plan IA, doubles bien choisis ou mal choisis) | +2,6 | +0,1 (mes doubles « les plus dangereux ») | +0,8 (doubles sur les plus faibles) | n/a | ~2,4 entre les deux choix de doubles |

**Voie 4, identité de la défense adverse** (expert fit + look + run contre l'IA, 1 200 matchs par ligne, gain = expert moins contrôle) : défense neutre +0,65 (± 1,0) ; défense très zone et peu de blitz **+2,60** ; défense très man et très blitz **-2,06**. Quand l'adversaire a une identité marquée, ce que l'expert lit, ou lit mal, change le résultat de ± 2 points sans rien toucher au moteur.

Voie 5 (remplacer les tables par la géométrie du 2D) : non testée, c'est le chantier le plus lourd.

Lecture :
- La voie 2 est la plus rentable : l'écart passe de 2,5 à 6,7 points, le plan générique cesse d'être dominant (-1,6 au lieu de +4,2), le plan IA ne vaut plus que +0,7 (le staff n'ajuste pas à l'adversaire aussi bien qu'un joueur qui cible) et un plan bien visé vaut +3,1 : une vraie avance de +2,4 points sur l'IA pour un joueur qui lit son adversaire. À K = 1,5 l'écart est de 3,4 et les extrêmes plus doux.
- La voie 4 vient ensuite : ± 2 points par lecture, sans changer les règles ; il suffit d'identités de staff plus marquées. À faire avec la voie 2 : la lecture ne rapporte que si le plan peut viser.
- La voie 3 (doubles, appariements) vaut ~2,4 points entre un bon et un mauvais choix de doubles, et les appariements en man +1 ; levier réel mais déjà en place.
- La voie 1 (le focus travaille la maîtrise) coûte aux plans mal choisis mais ne discrimine presque pas les bons des mauvais (écart 0,2) : utile pour que la semaine ait un budget, pas pour créer de la profondeur.

À vérifier avant de modifier le moteur : le plan IA passe de +2,5 à +0,7 (tout le monde en ligue perd ce bonus moyen : le scoring moyen peut bouger) ; l'IA doit aussi apprendre à viser (`ai_plan` utilise ses propres scores, pas le `matchup_fit`) ; un health check complet derrière. Les 6 duels sont une petite base : refaire la mesure avec plus d'équipes avant de fixer K.

### Voie 3 réelle : un focus défensif qui change l'alignement (27/12, 2D, 900 matchs par ligne)

Prototype dans le banc d'essai (`geomfx.py`, le code du dépôt n'est pas touché) : le bonus plat défensif est supprimé, et le focus déplace les joueurs de l'équipe X quand elle défend, selon une table de décalages : `cover_deep` safeties +3 yards et corners +1,5, `cover_short` linebackers -1, corners -1,5, safeties -1,5, `cover_intermediate` linebackers +1,8 et safeties +0,8, `stop_inside` safeties -2,5 et linebackers -0,8, `stop_outside` linebackers plus larges de 35 % et safeties/corners -1, `press_man` corners -4. L'équipe Y n'a pas de plan, l'attaque de X n'en a pas non plus : seule la défense de X change. Les conditions « plan IA » comptent aussi les doubles et le plan de la semaine.

| Défense de X | Bonus plat actuel | Position de départ ×1 | ×2 | Position + landmarks de zone ×1,5 |
|---|---|---|---|---|
| Plan défensif IA | +1,35 | +1,08 | +0,82 | +0,81 |
| Meilleurs focus (adéquation) | +2,45 | +0,49 | -0,24 | +0,05 |
| Pires focus | +0,96 | +0,37 | +0,23 | +0,26 |
| Générique (stop_inside + cover_short) | **+2,78** | +0,03 | +0,14 | -0,63 |

Incertitude de chaque cellule : ± 0,9 point.

Lecture :
- Déplacer les joueurs ne rapporte rien de mesurable (de -0,6 à +0,5 sans distinguer un bon d'un mauvais focus), même en doublant les décalages et en déplaçant les landmarks de zone. Ce que le plan IA garde (+0,8 à +1,1) vient de ses joueurs doublés et du reste du plan, pas du focus.
- Cause probable : en 2D, les défenseurs rejoignent leur landmark après le snap, et un décalage de 2 à 4 yards au départ pèse peu devant le reste du duel (receveur contre défenseur, bloqueur contre rusher) ; en plus, un décalage n'est pas gratuit (ce qu'on gagne en profondeur, on le perd devant), donc l'effet net sur un adversaire moyen est proche de zéro. L'effet ne se verrait que si l'adversaire a une vraie faiblesse de ce côté, et ± 0,9 de bruit ne permet pas de le distinguer avec ce protocole.
- C'est organique, mais ça ne crée pas d'impact : cette voie sans bonus ne remplace pas le levier du plan. Pour qu'elle compte il faudrait un 2D plus sensible à l'alignement avant le snap (hors de portée d'un test) ou des effets géométriques plus gros et mesurables (doubles, brackets, appariements en man : +1 à +2,4 mesurés plus haut).

## Résultats : voie 2 + choix de l'IA + voie 4 (mesurés)

Plan de match, points par match contre « sans plan » (6 duels ; abstrait 1 800 matchs par ligne ±0,65 ; 2D 900 matchs ±0,9) :

| Condition | Avant (ancien gain) | Voie 2 | + poids de l'adversaire de l'IA | + voie 4 (identité) abstrait / 2D |
|---|---|---|---|---|
| Plan du staff IA | +2,5 | +0,30 | +1,53 abstrait / +2,67 2D | +2,40 / +2,13 |
| Meilleur plan | +3,8 | +2,61 | +2,86 / +3,45 | +3,61 / +2,87 |
| Pire plan | +1,3 | −2,49 | −1,95 / −0,93 | −2,11 / −2,81 |
| Plan générique | +4,2 | −0,76 | −1,08 / −0,25 | −0,80 / −1,75 |

- Voie 2 : un focus vaut `FIT_GAIN × (adéquation − 0,90)` fois sa base ; le plan générique n'est plus dominant.
- Choix de l'IA : poids de l'adversaire `0,3 + 2,7 × qualité` (avant `0,3 + 0,9 × qualité`).
- Voie 4 : l'identité réelle de la défense adverse (part d'individuelle et de blitz, d'après `man_zone` et `blitz` du coordinateur) entre dans l'adéquation (`identity_tendencies`) : lire une défense individuelle ou à blitz vaut plus contre elle.
- Reste à faire : le staff 92 ne fait pas mieux que le 78 sur ce levier (écart dans la marge d'erreur).

## Tags en match symétriques, et ce que vaut le joueur (mesuré)

Constantes (`playbook.py`) : 1er tag défensif ±12 (une passe lue juste ×1,6), 2e tag +12/−14, pièges (play action devinée course, écran deviné passe) 14. En 2D, deux échelles (`TAG_RUN_SCALE` 0,42, `TAG_PASS_SCALE` 1,0) car la course y réagit déjà par la géométrie.

Effet propre mesuré en forçant le tag sur toutes les défenses (yards par jeu, 2D) : passe lue −1,4 / mal lue +1,6 ; course lue −1,8 / mal lue +1,8. Le seuil de rentabilité est autour de 53 à 56 % de passes : lire la situation compte (avant, taguer la course était toujours le bon pari).

Expert contre IA, mêmes équipes et staffs (2D, 480 matchs par ligne, ±1,2) : leviers offensifs +0,17 ; tags défensifs +1,28 ; tout ensemble **+2,2 points par match (+6 points de victoires)**. Abstrait (1 000 matchs, sans l'audible) : attaque +0,9, tags +1,2.
Le levier « audible » de l'expert coupe les audibles automatiques du staff : ne pas l'inclure dans l'attaque de l'expert. La variété (`mix`) ne gagne rien de mesurable (la défense IA lit à 62 %).

Passage points -> victoires : 1 point par match vaut environ 0,45 victoire sur 17 matchs. Test de saison complète (abstrait, 6 équipes x 40 saisons de 17 matchs contre des adversaires IA, même calendrier ; `seasonfx.py`, ±0,45) :
équipe telle quelle 7,51 victoires ; staff 95 seul 9,79 (+2,28) ; joueur seul (staff d'origine, plan lu, bons calls) 9,04 (+1,53) ; le joueur complet 10,75 (**+3,24 victoires**).
Le test 2D (8 saisons par équipe) reste à lire.

Health check 25 saisons avec la voie 4 : 23,8 points par équipe, complétion 65,6 %, interceptions 0,69. Alertes de parité seulement (écart-type des victoires 4,02, 1,4 équipe à 15 victoires ou plus, force réelle 0,18).

## 27 décembre 2026 : beaters offensifs et écrans

- Beaters de famille 18/16 -> 10/9 points, couverture précise 24 -> 13 (même famille 6 -> 4). Sur les mêmes passes avec et sans tag : juste +1,75 yard en 2D et +1,4 en abstrait, raté -1,1 / -1,2.
- Écran contre un blitz à deux rushers de plus ou davantage (abstrait) : +30 % de yards après la prise par rusher au-delà du premier (+1,8 yard contre « Everyone », 2D +2,2).

## 2 janvier 2027 : bubble screen, wheel, sprint out

- Bubble : lancée à 0,45 s (0,7), ballon tendu (plus le toucher des autres écrans), route moins large (elle finissait en touche 45 % du temps) ; le receveur écarté va où son homme sera et reprend son bloc s'il est dégagé.
- Wheel : le back est ouvert dès qu'il est 8 yards à l'extérieur de son départ (il fallait 11 yards de profondeur, donc 2,7 s de pocket) ; lancer à 2,0 s, sacks 19 % -> 5 % sur les mêmes snaps.
- L'IA aligne la bulle en trips, doubles ou twins de préférence, et ne l'appelle plus sans troisième receveur (1,2 yard par jeu avec deux receveurs : personne pour bloquer).
- Sprint out : `SPRINT_ERR` 1,5 -> 1,15 ; si rien n'est ouvert et que le bord est vide, le QB garde le ballon selon ses jambes. En face, le safety seul au fond suit le QB qui sort (`SPRINT_FREE`) : sans cela la corner valait 17 yards contre la Cover 1.
- Ligue (60 matchs) : 19,0 +/- 0,9 points par équipe (19,7 avant), 5,7 yards par passe, 64,4 % de passes complètes, 6,4 % de sacks.
- En match (500 matchs, appels réels de l'IA) : bulle 2,4 -> 3,6 yards, wheel 2,8 -> 4,5, sprint out 3,9 -> 4,5.

## 2 janvier 2027 : bloquer puis sortir

- Avant : le back restait derrière la ligne sans toucher personne, puis sortait ; -0,5 yard par passe, sacks 6 % -> 9 %.
- Le choc (`Pair.chip`, `CHIP_STALL`) : le rusher du bord perd l'essentiel de son élan, son geste repart presque de zéro. Le back oublie le choc si un rusher s'est échappé (`_loose_rusher`).
- Le QB garde son back comme dernière lecture ; si un green dog l'a lâché et qu'il le voit (`VACATED`), il lance aussitôt.
- Mêmes snaps rejoués, green dog forcé (10 700 par bras) : 4,86 -> 5,35 yards (erreur 0,10), sacks 7 -> 6 %, interceptions 1,8 -> 1,4 %. Sur les appels réels de l'IA (toutes défenses) : 4,25 -> 4,15, neutre.
- Fréquence : `LEAK_BASE` (3, 8, 15 % selon la profondeur), `LEAK_MAN`, `LEAK_DOG`, au plus 60 %.
- Ligue (240 matchs) : 20,4 points par équipe contre 19,6 avant (erreur 0,4 chacun), sacks 6,5 %, 5,6 yards par passe.
- Tight end : accroché à la ligne, il cogne le rusher du bord puis sort (0,7 s au lieu de 1,5), et garde sa place dans la progression ; écarté, il part simplement en route. Le choc donne aussi 4 points de duel au tackle (`CHIP_SET`) et 0,3 s de retard au rusher (`CHIP_KNOCK`).
- Green dog forcé (3 850 snaps par bras, erreur 0,17) : sans 5,09 yards, back 5,86, tight end 5,31, les deux 6,20. Toutes défenses, appel au hasard : tight end -0,2 yard (il en coûtait 0,4 à 0,5). Appels choisis par l'IA : 4,16 -> 4,12, neutre.
- Ligue après ce changement (300 matchs) : 19,35 +/- 0,39 points par équipe, 5,6 yards par passe, 6,8 % de sacks.
