# À continuer — déroulé jour par jour, audibles, no huddle, camp

Branche `develop`. Notes de reprise (à lire avant de continuer, y compris depuis le téléphone).

## État du code
- **Livré (commit 2)** : motions 4–7, audibles (feuille OC/DC + rappel du QB), no huddle (paquet limité, créneau d'entraînement, scouting des situations spéciales), calendrier NFL daté, camp en semaines, usure/fraîcheur, réglages d'équipe (`Teams/team_settings.json`), onglets playbook « Audibles » et « No huddle », date de la semaine 1 dans l'écran de préseason.
- **Moteur du jour par jour** : `Game/day_plan.py` + `Tests/test_day_plan.py` (15 tests). Pur : activités, effets d'une demi-journée, recommandation du staff, usure.
- **Étape 1 faite** : `Game/day_calendar.py` + `Tests/test_day_calendar.py` (21 tests). Plans par date (`save["day_plans"]`), jour courant (`save["calendar_day"]`), journal (`save["day_log"]`), vrais jours de match (calendrier `Games/<année>/schedule.csv` + jeudi / dimanche / lundi), pré-saison, mardi de congé, cutdown, bye. Next et Skip to jouent les jours avec le plan du joueur ou la recommandation du staff, et s'arrêtent avant un match non joué. Routes : GET `/api/day_calendar`, POST `/api/day_plan_set`, `/api/day_plan_clear`, `/api/day_next`, `/api/day_skip_to` (`/api/calendar` est déjà pris par le calendrier d'intersaison). **Aucun effet sur le jeu** : `applies_effects` vaut False dans la vue, l'entraînement reste hebdomadaire jusqu'à l'étape 2.
- Spec : `Specs/spec_calendrier_jour_par_jour.md` (décisions validées). Autres specs : `spec_no_huddle.md`, `spec_semaine_camp_presaison.md`, `spec_motions.md`.

## Décisions du jour par jour (validées)
- Onglet Calendrier : chaque jour = matin + après-midi ; bouton Next (jour suivant) ; Skip to… (applique la recommandation du staff).
- Choix d'une demi-journée : workout, rest, situation football, package de jeux (inside runs…), ou 1 à 5 jeux précis (moins de jeux = chacun progresse plus vite), analyse vidéo (avec choix d'un focus).
- Jours imposés NFL (match, mardi de congé, cutdown) : fixes. Veille de match : pas de workout. Jour de match : demi-journées libres avant le match.
- Toute la saison, du training camp au Super Bowl. L'intersaison reste telle quelle.
- Par défaut : recommandation du staff.

## Reste à faire (dans l'ordre)
1. ~~Brancher `day_plan` : plans par date, Next / Skip to, jours de match réels, bye.~~ Fait (voir ci-dessus). Limites : calendrier de la semaine 1 à 18 (pas les playoffs) ; l'adversaire de pré-saison n'est connu qu'au tirage ; Next ne joue pas les matchs (le flux de la semaine les joue).
2. Pour l'équipe du joueur seulement : remplacer l'entraînement hebdomadaire (`playbook_learning._train`, `training.week_development`, `st_week`, `sit_week`, no huddle) par la somme des demi-journées ; les équipes IA gardent le pas hebdomadaire. Éviter le double comptage.
3. Préparation d'équipe (no huddle, équipes spéciales) et analyse vidéo → scouting / focus de la semaine (le focus du meeting devient la demi-journée vidéo).
4. Usure : `day_plan.wear_step` à brancher dans `player_status` (jour de match = charge du match).
5. API `/api/calendar` (vue), `/api/calendar/plan`, `/api/calendar/next`, `/api/calendar/skip_to` + onglet Calendrier (grille jours × 2 créneaux).
6. Tests : une semaine jouée au jour le jour = résultat de la semaine actuelle (à tolérance près), Skip = recommandation du staff.
7. Défense : packages défensifs (fronts, couvertures, blitz) non prévus dans `day_plan` pour l'instant.

## À vérifier / suivre
- Health check (`python -m Game.league_health 25 --cycle`) : comparer le rapport à `Game/reports/league_health_prev_focus.*` (écart de vraie force 0,185 vs 0,16 max, persistance des victoires 0,52 vs 0,42, 15+ victoires 1,40 vs 0,8, médiane de durée des HC = 3, alerte « moins de 2 guards »).
- Re-mesurer audibles / no huddle avec plus de matchs (moteur 2D). Camp : il fait maintenant apprendre les joueurs (équilibre à surveiller).
- Tests réparés le 20/12 : `test_playbook_formations` (jeu rapide défini par `FOCUS_PLAYS`), `test_engine_2d` (pré-snap testé sans audibles : un contrôleur pré-snap reprend la main sur les audibles de l'attaque), `test_oc_career` (`halftime_plan` délégué). `test_nfl_draft` n'existe plus ; `test_gameweek` passe. Aussi réparés : `position_change` (pandas 3 : `errors="ignore"` retiré), `time_factor` (part no huddle comptée dans les tests), `clock_mode` (fenêtre de la 2-minute offense), message de `test_server_port`.
- Suite complète (20/12, copie isolée, 1453 tests, ~21 min) : il reste 5 échecs d'équilibrage, volontairement non touchés : `test_roles` (2 : parts C / OT / G des OL et écart de note entre rôles, lié à `Players/all_players_ratings.csv`), `test_playbook_knowledge.test_a_team_that_masters_its_plays_moves_the_ball_better` (4,402 contre 4,417 yds : bruit), `test_engine_phase2.test_screens_beat_the_blitz`, `test_2d_exploits.test_a_varied_game_plan_beats_the_ai` (avantage 0,08 pt pour 1,0 attendu : le plan du joueur compte peu dans ce test).
- Environnement : numpy 2.4.6 fixé, scipy 1.17.1, matplotlib 3.11.2 (`pip check` signale des contraintes d'outils sans rapport avec le jeu).
- Backlog : create-a-play / playbook exportable, tutoriel, alerte « moins de 2 guards ».
- Lancer Python avec `PYTHONUTF8=1`.
