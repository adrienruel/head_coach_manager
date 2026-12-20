# À continuer — déroulé jour par jour, audibles, no huddle, camp

Branche `develop`. Notes de reprise (à lire avant de continuer, y compris depuis le téléphone).

## État du code
- **Livré (commit 2)** : motions 4–7, audibles (feuille OC/DC + rappel du QB), no huddle (paquet limité, créneau d'entraînement, scouting des situations spéciales), calendrier NFL daté, camp en semaines, usure/fraîcheur, réglages d'équipe (`Teams/team_settings.json`), onglets playbook « Audibles » et « No huddle », date de la semaine 1 dans l'écran de préseason.
- **Moteur du jour par jour** : `Game/day_plan.py` + `Tests/test_day_plan.py` (15 tests). Pur : activités, effets d'une demi-journée, recommandation du staff, usure. **Pas encore branché au jeu.**
- Spec : `Specs/spec_calendrier_jour_par_jour.md` (décisions validées). Autres specs : `spec_no_huddle.md`, `spec_semaine_camp_presaison.md`, `spec_motions.md`.

## Décisions du jour par jour (validées)
- Onglet Calendrier : chaque jour = matin + après-midi ; bouton Next (jour suivant) ; Skip to… (applique la recommandation du staff).
- Choix d'une demi-journée : workout, rest, situation football, package de jeux (inside runs…), ou 1 à 5 jeux précis (moins de jeux = chacun progresse plus vite), analyse vidéo (avec choix d'un focus).
- Jours imposés NFL (match, mardi de congé, cutdown) : fixes. Veille de match : pas de workout. Jour de match : demi-journées libres avant le match.
- Toute la saison, du training camp au Super Bowl. L'intersaison reste telle quelle.
- Par défaut : recommandation du staff.

## Reste à faire (dans l'ordre)
1. Brancher `day_plan` : stocker les plans par date (`save["day_plans"]`), route Next / Skip to, jours de match réels (calendrier des matchs), bye.
2. Pour l'équipe du joueur seulement : remplacer l'entraînement hebdomadaire (`playbook_learning._train`, `training.week_development`, `st_week`, `sit_week`, no huddle) par la somme des demi-journées ; les équipes IA gardent le pas hebdomadaire. Éviter le double comptage.
3. Préparation d'équipe (no huddle, équipes spéciales) et analyse vidéo → scouting / focus de la semaine (le focus du meeting devient la demi-journée vidéo).
4. Usure : `day_plan.wear_step` à brancher dans `player_status` (jour de match = charge du match).
5. API `/api/calendar` (vue), `/api/calendar/plan`, `/api/calendar/next`, `/api/calendar/skip_to` + onglet Calendrier (grille jours × 2 créneaux).
6. Tests : une semaine jouée au jour le jour = résultat de la semaine actuelle (à tolérance près), Skip = recommandation du staff.
7. Défense : packages défensifs (fronts, couvertures, blitz) non prévus dans `day_plan` pour l'instant.

## À vérifier / suivre
- Health check (`python -m Game.league_health 25 --cycle`) : comparer le rapport à `Game/reports/league_health_prev_focus.*` (écart de vraie force 0,185 vs 0,16 max, persistance des victoires 0,52 vs 0,42, 15+ victoires 1,40 vs 0,8, médiane de durée des HC = 3, alerte « moins de 2 guards »).
- Re-mesurer audibles / no huddle avec plus de matchs (moteur 2D). Camp : il fait maintenant apprendre les joueurs (équilibre à surveiller).
- Échecs de tests déjà présents avant ce travail : `test_playbook_formations` (run_first), `test_engine_2d` (2 tests), `test_gameweek` (match déjà joué en live), `test_oc_career`; `test_nfl_draft` importe `Scripts` (absent).
- Environnement : numpy 2.4.6 fixé, scipy 1.17.1, matplotlib 3.11.2 (`pip check` signale des contraintes d'outils sans rapport avec le jeu).
- Backlog : create-a-play / playbook exportable, tutoriel, alerte « moins de 2 guards ».
- Lancer Python avec `PYTHONUTF8=1`.
