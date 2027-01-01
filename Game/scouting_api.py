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


def available_years(save):
    """Seasons with game logs, most recent first (the current one comes first once games have been played)."""
    years = sorted((int(d) for d in os.listdir("Games") if d.isdigit() and os.path.isdir(f"Games/{d}/GameLogs") and os.listdir(f"Games/{d}/GameLogs")), reverse=True) if os.path.isdir("Games") else []
    return [y for y in years if y <= int(save["year"])]


def scouting_report(save, team=None, down=None, distance=None, personnel=None, year=None):
    current = int(save["year"])
    year = int(year) if year else current
    teams = sorted(teams_info()["Team"].tolist())
    opponent = next_opponent(save) if save.get("phase") == "season" else None
    team = team or (opponent["team"] if opponent else save["team"])
    sched, played = _schedule_played(year)
    out = {"team": team, "teams": teams, "next_opponent": opponent, "year": year, "current_year": current, "years": available_years(save)}
    if team in teams:
        out["staff"] = staff_profile(team, save)                # public information: schemes and philosophies of the coordinators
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


def _staff_history(team, table, save):
    """[{year, oc: {name, scheme, same}, dc: {...}}] of the previous seasons (from the staff log), most recent first."""
    if not save:
        return []
    log, out = save.get("staff_log") or {}, []
    for y in sorted(log, reverse=True):
        if int(y) >= int(save["year"]):
            continue
        row = (log[y] or {}).get(team) or {}
        item = {"year": int(y)}
        for key, pos in (("oc", "OC"), ("dc", "DC")):
            old, now = row.get(pos), table.get(pos)
            item[key] = {**old, "same": bool(now and old["name"] == now.name)} if old else None
        out.append(item)
    return out


# ----------------------------------------------------------------------------- opposing staff: public information (scheme and philosophy)
def _band(v, lo, hi, low_text, high_text):
    return high_text if v >= hi else low_text if v <= lo else None


def log_staff(save):
    """Remembers every team's coordinators for the season (start of season): lets the scouting show how a staff changed from one year to the next."""
    from FootballEngine import roster
    log = save.setdefault("staff_log", {})
    snap = {}
    for team, table in roster.coach_table().items():
        snap[team] = {pos: {"name": table[pos].name, "scheme": table[pos].scheme} for pos in ("HC", "OC", "DC") if table.get(pos)}
    log[str(save["year"])] = snap
    for y in sorted(log)[:-6]:
        del log[y]


def staff_profile(team, save=None):
    """
    What everybody knows about a team's coordinators before any game is analyzed: scheme, philosophy, what to expect, and the game plan
    a scout would suggest (`prior`: [{focus, side, reason}], same shape as gameweek._suggestions).
    """
    from FootballEngine import roster
    from Game import scheme_culture as SC
    table = roster.coach_table().get(team) or {}
    out = {"team": team, "hc": None, "offense": None, "defense": None, "prior": []}
    if table.get("HC"):
        out["hc"] = {"name": table["HC"].name, "st_focus": round(table["HC"].st_focus),
                     "st_style": "Offense and defense first: special teams get little practice time" if table["HC"].st_focus < 35 else
                                 "Special teams matter to him: lots of practice time" if table["HC"].st_focus > 65 else "Balanced use of practice time"}
    out["history"] = _staff_history(team, table, save)
    from Teams import coach_philosophy
    out["recruiting"] = coach_philosophy.describe(team)                # qui fixe les profils de joueurs que l'équipe cherche : head coach ou GM
    oc, dc = table.get("OC"), table.get("DC")
    if oc:
        c = SC.OFFENSE.get(oc.scheme, {})
        meters = [("Run / pass", oc.run_pass, "run-heavy", "pass-heavy"), ("Pass depth", oc.pass_depth, "short passes", "deep passes"), ("Tempo", oc.tempo, "slow tempo", "hurry-up"),
                  ("Trick plays", oc.trick_plays, "conventional", "trick plays"), ("Aggressiveness", oc.aggressiveness, "conservative", "aggressive on 4th down")]
        expect = [t for t in (_band(v, 38, 62, lo, hi) for _, v, lo, hi in meters) if t]
        out["offense"] = {"name": oc.name, "scheme": oc.scheme, "tagline": c.get("tagline"), "philosophy": c.get("philosophy"), "strengths": c.get("strengths", []),
                          "weaknesses": c.get("weaknesses", []), "meters": [{"label": l, "value": round(v), "low": lo, "high": hi} for l, v, lo, hi in meters], "expect": expect}
        if oc.run_pass >= 62:
            out["prior"].append({"focus": "cover_short", "side": "defense", "reason": f"{oc.scheme} with a pass-heavy coordinator: expect lots of quick throws."})
        elif oc.run_pass <= 40:
            out["prior"].append({"focus": "stop_inside", "side": "defense", "reason": f"{oc.scheme}: this coordinator wants to run the ball."})
        if oc.pass_depth >= 65:
            out["prior"].append({"focus": "cover_deep", "side": "defense", "reason": "He likes to throw deep: keep safeties over the top."})
        if oc.trick_plays >= 62:
            out["prior"].append({"focus": "zone_discipline", "side": "defense", "reason": "Fond of trick plays and play action: stay disciplined in your zones."})
    if dc:
        c = SC.DEFENSE.get(dc.scheme, {})
        meters = [("Blitz", dc.blitz, "cautious", "blitz-heavy"), ("Man / zone", dc.man_zone, "zone", "man coverage")]
        expect = [t for t in (_band(v, 38, 62, lo, hi) for _, v, lo, hi in meters) if t]
        out["defense"] = {"name": dc.name, "scheme": dc.scheme, "tagline": c.get("tagline"), "philosophy": c.get("philosophy"), "strengths": c.get("strengths", []),
                          "weaknesses": c.get("weaknesses", []), "meters": [{"label": l, "value": round(v), "low": lo, "high": hi} for l, v, lo, hi in meters], "expect": expect}
        if dc.man_zone >= 65:
            out["prior"].append({"focus": "beat_man", "side": "offense", "reason": f"{dc.scheme}: mostly man coverage."})
        elif dc.man_zone <= 35:
            out["prior"].append({"focus": "beat_zone", "side": "offense", "reason": f"{dc.scheme}: mostly zone coverage."})
        if dc.blitz >= 62:
            out["prior"].append({"focus": "protection", "side": "offense", "reason": "Blitz-heavy coordinator: protect your quarterback."})
        elif dc.blitz <= 30:
            out["prior"].append({"focus": "pass_intermediate", "side": "offense", "reason": "Cautious defense that rarely blitzes: take your time and attack the middle."})
        specific = {"Tampa 2": ("pass_intermediate", "Cover 2 leaves the seams and the deep middle."), "Cover 3 (Seattle)": ("pass_short", "Cover 3 leaves the flats and shallow crossers."),
                    "Fangio (Cover 6)": ("run_inside", "Two-high shells and light boxes: run inside."), "4-3 Under": ("run_outside", "The Under front is strong inside: stretch it outside."),
                    "Press Man": ("beat_man", "Press man: win with releases and crossing routes."), "46 Pressure": ("protection", "46 pressure: send your protection first."),
                    "3-4 Base": ("run_outside", "The nose tackle holds the middle: run to the edge.")}
        pick = specific.get(dc.scheme)
        if pick and not any(x["focus"] == pick[0] and x["side"] == "offense" for x in out["prior"]):
            out["prior"].append({"focus": pick[0], "side": "offense", "reason": pick[1]})
    return out


_LAST = {}


def last_season(save, team):
    """Summary of the team's most recent previous season (key points, record, style), cached: shown when no game of this season is analyzed yet."""
    years = [y for y in available_years(save) if y < int(save["year"])]
    if not years:
        return None
    y = years[0]
    path = f"Games/{y}/season_results.csv"
    key = (y, team, os.path.getmtime(path) if os.path.exists(path) else 0)
    if key not in _LAST:
        _LAST.clear() if len(_LAST) > 80 else None
        rep = scouting_report(save, team, year=y)
        _LAST[key] = {"year": y, "games": rep.get("games"), "record": rep.get("record"), "keys": rep.get("keys") or [],
                      "offense": {k: (rep.get("offense") or {}).get(k) for k in ("pass_pct", "run_pct", "yds_per_play", "sack_pct")} if rep.get("offense") else None,
                      "defense": {k: (rep.get("defense") or {}).get(k) for k in ("man_pct", "zone_pct", "blitz_pct", "pressure_pct")} if rep.get("defense") else None}
    return _LAST[key]
