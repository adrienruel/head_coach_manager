"""
Super Bowl : l'élection du MVP du match. Le meilleur joueur du vainqueur, d'après ses statistiques du match ; annoncé dans la cérémonie du match en 3D, puis enregistré avec les
trophées de la saison (awards.json, season_honors.csv), donc visible dans la fiche de carrière et compté pour le Hall of Fame.
"""
import os

import pandas as pd

from Game import pro_bowl

GAME_ID = "SB"
TITLE = "Super Bowl MVP"
# les votants penchent pour le quarterback, rarement pour le coureur (NFL : plus de la moitié des MVP du Super Bowl sont des QB, environ un sur huit un RB)
VOTES = {"QB": 1.05, "RB": 0.80}


def mvp(stats, score):
    """`stats` : {player_id: statistiques du match}, `score` : {équipe: points}. {player_id, name, team, position, line, score}, ou None (match nul, pas de statistiques)."""
    if len(set(score.values())) < 2:
        return None
    team = max(score, key=score.get)
    best = pro_bowl._mvp(stats, team, VOTES)
    if best is None:
        return None
    best["name"] = stats[best["player_id"]]["name"]                      # nom complet tel que dans les fichiers, comme les autres trophées
    points = sum(w * float(stats[best["player_id"]].get(k) or 0) for k, w in pro_bowl.MVP_POINTS.items())
    return {**best, "team": team, "score": round(points, 1)}


def from_files(year):
    """Le même, relu dans les fichiers du match (joué en direct ou simulé, le résultat est le même)."""
    result, sheet = f"Games/{year}/super_bowl_result.csv", f"Games/{year}/GameLogs/{GAME_ID}_player_stats.csv"
    if not (os.path.exists(result) and os.path.exists(sheet)):
        return None
    r = pd.read_csv(result).iloc[0]
    stats = pd.read_csv(sheet, dtype={"player_id": str}).fillna(0).set_index("player_id").to_dict("index")
    return mvp(stats, {str(r["Home"]): int(r["Home_Score"]), str(r["Away"]): int(r["Away_Score"])})
