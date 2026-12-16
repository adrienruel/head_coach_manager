"""Saison perdue : une équipe hors course pour les playoffs fait jouer ses jeunes pour les faire progresser (surtout le QB).

Deux effets, une fois l'équipe « morte » (éliminée mathématiquement, ou presque : trop loin de la 7e place pour les matchs qui restent) :
  * sa préférence jeunes / vétérans de composition passe à DEAD_YOUTH (voir FootballEngine/roster.youth_bonus) ;
  * son QB vétéran est mis sur le banc au profit du jeune QB (voir `plan`), car le temps de jeu fait progresser (Game/playing_time.py).
Le statut est définitif pour la saison (pas d'aller-retour). Votre équipe n'est jamais touchée si vous composez vous-même.
"""
import zlib

import numpy as np

PLAYOFF_SPOTS = 7
FIRST_WEEK = 9                    # pas avant : trop tôt pour déclarer une saison perdue
NEAR_DEAD_RATIO = 0.8             # presque morte : il faudrait gagner plus de 80 % des matchs restants pour rattraper la 7e place (les autres figés)
DEAD_YOUTH = 95.0
QB_YOUNG_MAX, QB_VET_MIN = 25, 28
QB_MAX_GAP = 15.0                 # on ne sacrifie pas le titulaire si le jeune a plus de 15 points de moins
QB_BENCH_P = {"dead": 0.9, "near": 0.6}


def dead_teams(results, sched, conferences, week):
    """{équipe: 'dead' | 'near'} avant la semaine `week` (non encore jouée). dead : au moins 7 équipes de la conférence ont déjà plus de victoires
    que son maximum possible ; near : l'écart avec la 7e place dépasse NEAR_DEAD_RATIO x les matchs restants."""
    if week < FIRST_WEEK:
        return {}
    from Game.rest_starters import wins_table
    teams = list(conferences)
    wins = wins_table(results, teams)
    left = {t: 0 for t in teams}
    for r in sched[sched["Week"] >= week].itertuples():
        left[r.Home] = left.get(r.Home, 0) + 1
        left[r.Away] = left.get(r.Away, 0) + 1
    out = {}
    for conf in set(conferences.values()):
        members = [t for t in teams if conferences[t] == conf]
        seventh = sorted((wins[t] for t in members), reverse=True)[PLAYOFF_SPOTS - 1]
        for t in members:
            ceiling = wins[t] + left[t]
            if sum(1 for o in members if o != t and wins[o] > ceiling) >= PLAYOFF_SPOTS:
                out[t] = "dead"
            elif left[t] and seventh - wins[t] > NEAR_DEAD_RATIO * left[t]:
                out[t] = "near"
    return out


def plan(year, week, dead, players, injured=(), skip_teams=()):
    """Ensemble de player_id (QB vétérans) mis sur le banc cette semaine par les équipes mortes.
    players : DataFrame (player_id, team_name, position, grade, age)."""
    benched = set()
    qbs = players[players["position"] == "QB"]
    for team, kind in dead.items():
        if team in skip_teams:
            continue
        grp = qbs[(qbs["team_name"] == team) & ~qbs["player_id"].isin(injured)].sort_values("grade", ascending=False)
        if len(grp) < 2:
            continue
        starter = grp.iloc[0]
        if starter["age"] < QB_VET_MIN:
            continue
        young = grp[(grp["age"] <= QB_YOUNG_MAX) & (grp["grade"] >= starter["grade"] - QB_MAX_GAP)]
        if not len(young):
            continue
        rng = np.random.default_rng(zlib.crc32(f"dead-qb-{year}-{week}-{team}".encode()))
        if rng.random() < QB_BENCH_P[kind]:
            benched.add(starter["player_id"])
    return benched
