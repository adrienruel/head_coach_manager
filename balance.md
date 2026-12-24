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
