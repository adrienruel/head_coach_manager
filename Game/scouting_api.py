"""Scouting report d'une équipe d'après les matchs déjà joués de la saison (journaux d'événements du moteur de match)."""
import json
import os

import pandas as pd

from FootballEngine import scouting
from Game.core import teams_info


def _schedule_played(year):
    base = f"Games/{year}"
    if not (os.path.exists(f"{base}/schedule.csv") and os.path.exists(f"{base}/season_results.csv")):
        return None, None
    sched = pd.read_csv(f"{base}/schedule.csv").sort_values(["Week", "GameId"]).reset_index(drop=True)
    res = pd.read_csv(f"{base}/season_results.csv")
    return sched, sched.iloc[:len(res)].assign(Home_Score=res["Home_Score"].values, Away_Score=res["Away_Score"].values)


def next_opponent(save):
    sched, _ = _schedule_played(save["year"])
    if sched is None:
        return None
    upcoming = sched[(sched["Week"] > int(save.get("week", 0))) & ((sched["Home"] == save["team"]) | (sched["Away"] == save["team"]))]
    if upcoming.empty:
        return None
    r = upcoming.iloc[0]
    return {"team": r["Away"] if r["Home"] == save["team"] else r["Home"], "week": int(r["Week"]), "home": bool(r["Home"] == save["team"])}


def _events_from_play_log(path, game, team):
    """Ancien moteur : reconstitue des événements d'attaque (sans couverture ni tags) à partir du journal CSV."""
    log = pd.read_csv(path)
    events = []
    for r in log.itertuples():
        kind = str(r.play_type)
        if kind not in ("run", "pass"):
            continue
        low = str(r.result).lower()
        result = "sack" if "sack" in low else "interception" if "intercept" in low else "complete" if "complete" in low and "incomplete" not in low else \
            "incomplete" if "incomplete" in low else "rush"
        defense = game["Away"] if r.offense == game["Home"] else game["Home"]
        events.append({"type": "sack" if result == "sack" else kind, "result": result, "yards": int(r.yards_gained), "turnover": result == "interception" or "fumble" in low,
                       "flags": [], "players": {}, "defense_call": {}, "offense_call": {"personnel": str(r.personnel), "play": None},
                       "situation": {"offense": r.offense, "defense": defense, "down": int(r.down), "distance": int(r.distance),
                                     "yard_line": int(r.start_field_position), "quarter": int(r.quarter), "clock": 0}})
    return events


def team_key_players(team):
    """Meilleurs joueurs et titulaires les plus faibles de l'équipe (notes de l'effectif)."""
    from Game.core import team_index
    rt = pd.read_csv("Rosters/roster_table.csv")
    ids = rt.loc[rt["team"] == team_index(team), "player"]
    ratings = pd.read_csv("Players/all_players_ratings.csv", usecols=["player_id", "name", "position", "grade"])
    rows = ratings[ratings["player_id"].isin(ids)].to_dict("records")
    return scouting.key_players(rows)


def scouting_report(save, team=None, down=None, distance=None, personnel=None):
    year = save["year"]
    teams = sorted(teams_info()["Team"].tolist())
    opponent = next_opponent(save) if save.get("phase") == "season" else None
    team = team or (opponent["team"] if opponent else save["team"])
    sched, played = _schedule_played(year)
    out = {"team": team, "teams": teams, "next_opponent": opponent, "year": year}
    if team in teams:
        try:
            out["key_players"] = team_key_players(team)
        except (OSError, ValueError, KeyError):
            out["key_players"] = None
    if played is None or team not in teams:
        return {**out, **scouting.build_report(team, [])}
    games = []
    for g in played[(played["Home"] == team) | (played["Away"] == team)].to_dict("records"):
        base = f"Games/{year}/GameLogs/{g['GameId']}"
        events = None
        if os.path.exists(f"{base}_events.json"):
            with open(f"{base}_events.json", encoding="utf-8") as f:
                events = json.load(f)
        elif os.path.exists(f"{base}_play_log.csv"):
            events = _events_from_play_log(f"{base}_play_log.csv", g, team)
        if events is None:
            continue
        home = g["Home"] == team
        games.append({"week": int(g["Week"]), "opponent": g["Away"] if home else g["Home"], "events": events,
                      "points_for": int(g["Home_Score"] if home else g["Away_Score"]), "points_against": int(g["Away_Score"] if home else g["Home_Score"])})
    return {**out, **scouting.build_report(team, games), "situational": scouting.situational(team, games, down, distance, personnel)}
