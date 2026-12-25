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
