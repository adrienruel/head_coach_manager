"""
Feuille de match à la NFL pour un match joué : score par quart, résumé des points, statistiques d'équipe, statistiques individuelles.

Sources : le flux d'événements (Games/{année}/GameLogs/{id}_events.json) pour le score, les équipes et le temps de possession ; les statistiques par joueur
({id}_player_stats.csv) pour les lignes individuelles. Fonctionne pour tous les matchs de la ligue, pas seulement les vôtres.
"""
import json
import os

import pandas as pd

from FootballEngine import render_text, recap
from FootballEngine.events import caught, giveaways
from Game import stats as game_stats

DEFENSE_POSITIONS = {"DL", "LB", "CB", "S"}


def _paths(year, game_id):
    base = f"Games/{year}/GameLogs/{game_id}"
    return base + "_events.json", base + "_player_stats.csv"


def short_name(name):
    """« KENDRICK  Marlon » -> « M. Kendrick » (style des feuilles de match NFL)."""
    parts = str(name or "").split()
    if len(parts) < 2:
        return str(name or "")
    return f"{parts[-1][0]}. {' '.join(p.title() for p in parts[:-1])}"


def _clock(seconds):
    return render_text.format_clock(int(seconds))


def _mmss(seconds):
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}"


def line_score(events, home, away):
    """Points par quart (les prolongations regroupées sous « OT ») : {team: [q1, q2, q3, q4, ot]} et total."""
    quarters = {home: [0] * 5, away: [0] * 5}
    prev = {home: 0, away: 0}
    for e in events:
        sa = e.get("score_after") or {}
        if not e.get("points") or home not in sa:
            continue
        q = min(int(e["situation"]["quarter"]), 5) - 1
        for t in (home, away):
            quarters[t][q] += int(sa.get(t, 0)) - prev[t]
            prev[t] = int(sa.get(t, 0))
    return quarters


def _score_text(e):
    """Description courte d'un score : « J. Doe 12-yd run », « A. Kicker 41-yd field goal »..."""
    P, y = e.get("players") or {}, abs(int(e.get("yards") or 0))
    nm = lambda role: short_name((P.get(role) or {}).get("name"))      # noqa: E731
    if e.get("touchdown") and e.get("turnover") and e.get("result") in ("fumble", "interception"):          # marqué par la défense
        back = ((e.get("matchups") or {}).get("fumble") or {}).get("return", 0) if e["result"] == "fumble" else y
        return f"{nm('recoverer' if e['result'] == 'fumble' else 'defender')} {back}-yd {e['result']} return"
    if e["type"] == "run" and e.get("touchdown"):
        return f"{nm('carrier') or nm('qb')} {y}-yd run"
    if e["type"] == "pass" and e.get("touchdown"):
        return f"{nm('target')} {y}-yd pass from {nm('qb')}"
    if e.get("touchdown") and "return_fumble" in (e.get("flags") or ()):
        return f"{nm('recoverer')} fumble return on the {e['type']}"
    if e.get("touchdown") and e.get("result") == "blocked":
        return f"{nm('recoverer')} blocked {'field goal' if e['type'] == 'field_goal' else 'punt'} return"
    if e["type"] in ("run", "pass", "sack") and e.get("points") == 2 and not e.get("touchdown"):
        by = nm("tackler") or nm("defender")
        return "Safety" + (f", {nm('carrier') or nm('qb')} tackled by {by}" if by and (nm("carrier") or nm("qb")) else "")
    if e["type"] == "field_goal":
        return f"{nm('kicker')} {y}-yd field goal"
    return render_text.describe(recap._Ev(e))


def scoring_summary(events, home, away):
    """Une ligne par score. `id` : l'action ; `xp` : celle du point après touchdown et `pre` la ligne avant lui (le match en 3D ne montre que ce qui a déjà été vu)."""
    out, prev = [], {home: 0, away: 0}
    for e in events:
        sa = e.get("score_after") or {}
        if not e.get("points") or home not in sa:
            continue
        scorer = next((t for t in (home, away) if int(sa.get(t, 0)) > prev[t]), e["situation"]["offense"])
        prev = {t: int(sa.get(t, 0)) for t in (home, away)}
        if e["type"] in ("extra_point", "two_point") and out:           # le point après touchdown complète la ligne du touchdown
            out[-1].update(xp=e.get("play_id"), pre={k: out[-1][k] for k in ("text", "home", "away")})
            out[-1]["text"] += " (kick blocked and returned for 2)" if "defense_two" in (e.get("flags") or ()) else " (kick good)" if e["type"] == "extra_point" else " (2-pt good)"
            out[-1]["home"], out[-1]["away"] = prev[home], prev[away]
            continue
        s = e["situation"]
        out.append({"id": e.get("play_id"), "quarter": int(s["quarter"]), "clock": _clock(s["clock"]), "team": scorer, "text": _score_text(e), "home": prev[home], "away": prev[away]})
    return out


def team_stats(events, team, opponent):
    """Statistiques d'équipe comme dans un box score NFL."""
    off = [e for e in events if e["situation"]["offense"] == team and e["type"] in ("run", "pass", "sack")]
    runs = [e for e in off if e["type"] == "run"]
    passes = [e for e in off if e["type"] == "pass"]
    sacks = [e for e in off if e["type"] == "sack"]
    comp = [e for e in passes if caught(e)]
    third = [e for e in off if e["situation"]["down"] == 3]
    fourth = [e for e in off if e["situation"]["down"] == 4]
    conv = lambda l: sum(bool(e["first_down"] or e["touchdown"] and not e["turnover"]) for e in l)      # noqa: E731
    pen = [e for e in events if e["type"] == "penalty" and ((e["result"] == "offense_penalty" and e["situation"]["offense"] == team) or (e["result"] == "defense_penalty" and e["situation"]["defense"] == team))]
    punts = [e for e in events if e["type"] == "punt" and e["situation"]["offense"] == team]
    pass_yds, rush_yds = sum(e["yards"] for e in comp), sum(e["yards"] for e in runs)
    sack_yds = sum(e["yards"] for e in sacks)
    possession = sum(e.get("seconds", 0) for e in events if e["situation"]["offense"] == team and e["type"] in ("run", "pass", "sack", "kneel", "spike"))
    red = {}
    for e in off:                                                    # séries (approximation) : première action dans les 20 yards adverses
        if e["situation"]["yard_line"] >= 80:
            red.setdefault((e["situation"]["quarter"], e["situation"]["clock"] // 60), []).append(e)
    return {
        "first_downs": sum(bool(e["first_down"]) for e in off), "first_downs_rush": sum(bool(e["first_down"]) for e in runs), "first_downs_pass": sum(bool(e["first_down"]) for e in passes),
        "third_down": f"{conv(third)}/{len(third)}", "fourth_down": f"{conv(fourth)}/{len(fourth)}",
        "total_yards": pass_yds + sack_yds + rush_yds, "plays": len(off), "yards_per_play": round((pass_yds + sack_yds + rush_yds) / max(1, len(off)), 1),
        "passing": f"{len(comp)}/{len(passes)}, {pass_yds} yds", "passing_yards_net": pass_yds + sack_yds, "sacks": f"{len(sacks)}-{-sack_yds if sack_yds < 0 else sack_yds}",
        "rushing": f"{len(runs)} att, {rush_yds} yds", "rushing_avg": round(rush_yds / max(1, len(runs)), 1),
        "turnovers": giveaways(events, team),
        "interceptions_thrown": sum(e["result"] == "interception" for e in passes), "penalties": f"{len(pen)}-{sum(abs(e['yards']) for e in pen)}",
        "punts": f"{len(punts)}, {round(sum(e['yards'] for e in punts) / max(1, len(punts)), 1)} avg" if punts else "0",
        "time_of_possession": _mmss(possession), "explosive_plays": sum("explosive" in e["flags"] for e in off),
    }


STAT_ROWS = [("First downs", "first_downs"), ("  Rushing", "first_downs_rush"), ("  Passing", "first_downs_pass"), ("3rd down", "third_down"), ("4th down", "fourth_down"),
             ("Total yards", "total_yards"), ("Plays", "plays"), ("Yards per play", "yards_per_play"), ("Passing", "passing"), ("Net passing yards", "passing_yards_net"),
             ("Sacked (no.-yds)", "sacks"), ("Rushing", "rushing"), ("Yards per rush", "rushing_avg"), ("Turnovers", "turnovers"), ("Interceptions thrown", "interceptions_thrown"),
             ("Penalties (no.-yds)", "penalties"), ("Punts", "punts"), ("Explosive plays", "explosive_plays"), ("Time of possession", "time_of_possession")]


def _i(v):
    return int(round(float(v))) if pd.notna(v) else 0


def player_tables(df, team):
    """Statistiques individuelles d'une équipe, par catégorie, triées comme dans un box score."""
    g = df[df["team"] == team]
    out = {}

    short = short_name

    p = g[g["pass_att"] > 0].sort_values("pass_yds", ascending=False)
    if len(p):
        out["passing"] = [{"name": short(r.name), "pos": r.position, "cmp_att": f"{_i(r.pass_cmp)}/{_i(r.pass_att)}", "yds": _i(r.pass_yds), "td": _i(r.pass_td), "int": _i(r.int_thrown),
                           "rating": round(float(game_stats.passer_rating(r.pass_att, r.pass_cmp, r.pass_yds, r.pass_td, r.int_thrown)), 1)} for r in p.itertuples()]
    r_ = g[g["rush_att"] > 0].sort_values("rush_yds", ascending=False)
    if len(r_):
        out["rushing"] = [{"name": short(r.name), "pos": r.position, "att": _i(r.rush_att), "yds": _i(r.rush_yds), "avg": round(r.rush_yds / max(1, r.rush_att), 1), "td": _i(r.rush_td)} for r in r_.itertuples()]
    c = g[(g["targets"] > 0) | (g["rec"] > 0)].sort_values("rec_yds", ascending=False)
    if len(c):
        out["receiving"] = [{"name": short(r.name), "pos": r.position, "rec": _i(r.rec), "tgt": _i(r.targets), "yds": _i(r.rec_yds), "avg": round(r.rec_yds / max(1, r.rec), 1), "td": _i(r.rec_td)} for r in c.itertuples()]
    g = g.assign(**{c: 0 for c in ("forced_fum", "fum_rec", "punt_in20", "assist_tackles") if c not in g.columns})            # matchs joués avant ces colonnes
    d = g[(g["fum_rec"] > 0) | (g["forced_fum"] > 0) | (g["tackles"] > 0) | (g["sacks"] > 0) | (g["ints"] > 0) | (g["tfl"] > 0)].assign(_k=lambda x: x["tackles"] + 3 * x["sacks"] + 4 * x["ints"] + x["tfl"]).sort_values("_k", ascending=False)
    if len(d):
        out["defense"] = [{"name": short(r.name), "pos": r.position, "tkl": _i(r.tackles), "ast": _i(r.assist_tackles), "tfl": _i(r.tfl), "sck": _i(r.sacks), "int": _i(r.ints), "ff": _i(r.forced_fum), "fr": _i(r.fum_rec)} for r in d.itertuples()]
    k = g[g["fga"] > 0]
    pu = g[g["punts"] > 0]
    if len(k) or len(pu):
        out["kicking"] = ([{"name": short(r.name), "pos": r.position, "line": f"FG {_i(r.fgm)}/{_i(r.fga)}"} for r in k.itertuples()] +
                          [{"name": short(r.name), "pos": r.position, "line": f"{_i(r.punts)} punts, {round(r.punt_yds / max(1, r.punts), 1)} avg, {_i(r.punt_in20)} inside the 20"} for r in pu.itertuples()])
    ret = g[(g["kr_att"] > 0) | (g["pr_att"] > 0)]
    if len(ret):
        out["returns"] = [{"name": short(r.name), "pos": r.position, "kr": f"{_i(r.kr_att)}-{_i(r.kr_yds)}" if r.kr_att else "", "pr": f"{_i(r.pr_att)}-{_i(r.pr_yds)}" if r.pr_att else "",
                           "td": _i(r.kr_td) + _i(r.pr_td)} for r in ret.itertuples()]
    return out


def build(year, game_id, result=None):
    """Box score complet du match, ou None si les fichiers du match n'existent pas."""
    if not (str(year).isdigit() and str(game_id).isdigit()):         # valeurs venues de l'URL : pas de chemin forgé
        return None
    ev_path, st_path = _paths(year, game_id)
    if not os.path.exists(ev_path):
        return None
    with open(ev_path, encoding="utf-8") as f:
        events = json.load(f)
    if not events:
        return None
    first = events[0]["situation"]
    home, away = first["offense"], first["defense"]
    # l'équipe en attaque au premier jeu n'est pas forcément l'hôte : on lit la liste des équipes du match dans le journal des scores
    sched = pd.read_csv(f"Games/{year}/schedule.csv") if os.path.exists(f"Games/{year}/schedule.csv") else None
    if sched is not None and (sched["GameId"].astype(str) == str(game_id)).any():
        g = sched[sched["GameId"].astype(str) == str(game_id)].iloc[0]
        home, away = g["Home"], g["Away"]
    quarters = line_score(events, home, away)
    final = {t: sum(quarters[t]) for t in (home, away)}
    stats = {t: team_stats(events, t, away if t == home else home) for t in (home, away)}
    out = {"year": int(year), "game_id": str(game_id), "home": home, "away": away, "quarters": quarters, "final": final, "overtime": any(q[4] for q in quarters.values()),
           "scoring": scoring_summary(events, home, away), "team_stats": stats, "team_rows": STAT_ROWS, "players": {}}
    if os.path.exists(st_path):
        df = pd.read_csv(st_path)
        out["players"] = {t: player_tables(df, t) for t in (home, away)}
    return out


def scoreboard(save, week=None):
    """Tous les matchs d'une semaine de saison régulière : [{game_id, home, away, home_score, away_score, mine, has_box}], et les semaines jouées."""
    year = save["year"]
    sp, rp = f"Games/{year}/schedule.csv", f"Games/{year}/season_results.csv"
    if not (os.path.exists(sp) and os.path.exists(rp)):
        return {"weeks": [], "week": None, "games": []}
    sched = pd.read_csv(sp).sort_values(["Week", "GameId"]).reset_index(drop=True)
    res = pd.read_csv(rp)
    played = sched.iloc[:len(res)].assign(Home_Score=res["Home_Score"].values, Away_Score=res["Away_Score"].values)
    weeks = sorted(int(w) for w in played["Week"].unique())
    if not weeks:
        return {"weeks": [], "week": None, "games": []}
    week = int(week) if week and int(week) in weeks else weeks[-1]
    mine = save.get("team")
    games = [{"game_id": str(r.GameId), "home": r.Home, "away": r.Away, "home_score": int(r.Home_Score), "away_score": int(r.Away_Score), "mine": mine in (r.Home, r.Away),
              "has_box": os.path.exists(_paths(year, r.GameId)[0])} for r in played[played["Week"] == week].itertuples()]
    games.sort(key=lambda g: (not g["mine"], g["game_id"]))
    return {"weeks": weeks, "week": week, "games": games}
