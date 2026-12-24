"""
Objectifs de la saison, fixés d'après la force de l'effectif au coup d'envoi.

  Propriétaire (tous les modes)      victoires, parcours (ou éviter la dernière place de la division), matchs de division. Plus l'effectif est fort, plus il en demande.
                                     Les victoires comptent déjà dans sa patience (Game/career.py) ; les deux autres y ajoutent quelques points (PATIENCE).
  Chaque objectif rempli rapporte aussi des points de progression, en plus du salaire (`earned`, Game/career_points.award_goals).
  Head coach (mode Carrière, à son   classement de votre côté du ballon, ce que doit donner votre meilleur groupe, ce que ne doit pas devenir votre plus faible.
  coordinateur)                      Ils font votre réputation et vos promotions (Game/oc_career.py). Devenu head coach, vous répondez du propriétaire seul.

Une unité forte sur le papier ne finit pas toujours en tête : dans les ligues simulées, le rang sur le papier et le rang réel ne sont corrélés qu'à 0,2 à 0,5. Le rang demandé
est donc tiré vers le milieu (SLOPE), un cran plus exigeant que la moyenne (STRETCH). Se coupe (propriétaire) : save["season_goals"] = False (Season > Settings).
"""
import os
import zlib

import numpy as np
import pandas as pd

from Game import career

SLOPE, STRETCH = 0.5, 1
TEAMS = 32
PATIENCE = {"path": 3.0, "division": 2.0}              # points de patience du propriétaire, en plus ou en moins
POINTS, RUN_POINTS = 1.0, {0: 0.5, 1: 1.0, 2: 1.5, 3: 2.0, 4: 3.0}      # points de progression d'un objectif rempli, en plus du salaire (Game/career_points.py) ; un long parcours paie plus
RUN_LABEL = {1: "Make the playoffs", 2: "Win a playoff round", 3: "Reach the conference championship", 4: "Reach the Super Bowl"}      # exempté du 1er tour : il est gagné

# poids des postes dans la force d'une unité ; `stat` : colonne de `team_stats`, `low` : le moins est le mieux
SIDE_WEIGHTS = {"offense": {"QB": 3.0, "WR": 1.3, "RB": 0.9, "TE": 1.0, "OL": 1.2}, "defense": {"DL": 1.4, "LB": 1.1, "CB": 1.3, "S": 1.0}}
SIDE_GOAL = {"offense": ("points_for", "points scored", "offense"), "defense": ("points_against", "points allowed", "defense")}
UNITS = {
    "pass": {"side": "offense", "stat": "pass_yds", "low": False, "what": "passing yards", "name": "passing game", "w": {"QB": 3.0, "WR": 1.3, "TE": 0.6}},
    "run": {"side": "offense", "stat": "rush_yds", "low": False, "what": "rushing yards", "name": "running game", "w": {"RB": 1.0, "OL": 1.0}},
    "line": {"side": "offense", "stat": "sacks_allowed", "low": True, "what": "sacks allowed", "name": "offensive line", "w": {"OL": 1.0}},
    "front": {"side": "defense", "stat": "rush_allowed", "low": True, "what": "rushing yards allowed", "name": "front seven", "w": {"DL": 1.0, "LB": 1.0}},
    "cover": {"side": "defense", "stat": "pass_allowed", "low": True, "what": "passing yards allowed", "name": "secondary", "w": {"CB": 1.3, "S": 1.0}},
    "takeaways": {"side": "defense", "stat": "takeaways", "low": False, "what": "takeaways", "name": "group of ball hawks", "w": {"CB": 1.0, "S": 1.0, "LB": 0.6}},
}
STATS = {**{k: (u["stat"], u["low"]) for k, u in UNITS.items()}, "points_for": ("points_for", False), "points_against": ("points_against", True)}
HC_SAYS = {"high": ["We have the people for it. No excuses.", "I look at this roster and I sleep well. Do not wake me up."],
           "mid": ["Nobody is asking for a miracle. Do your part.", "Average is a choice. Make another one."],
           "low": ["I know what you have to work with. Show me a plan.", "They will not beat many people one on one. So do not ask them to."]}
OWNER_SAYS = {"high": ["I paid for a contender. I would like to see one.", "January is not a bonus this year. It is the plan."],
              "mid": ["Give me a reason to keep my evenings free in January.", "We are close. I have been told that before."],
              "low": ["I can read a roster. Show me we are going somewhere.", "I can wait for the wins. I cannot wait for the effort."]}


def enabled(save):
    return bool(save.get("season_goals", True))


def ordinal(n):
    n = int(n)
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


# ---------------------------------------------------------------- force sur le papier
def paper_ranks(players, team):
    """{unité: rang de l'équipe sur le papier (1 = la meilleure)} d'après la note des titulaires. `players` : season._roster_players."""
    st = players[players["starter"]]
    out = {}
    for key, w in {**{k: u["w"] for k, u in UNITS.items()}, **SIDE_WEIGHTS}.items():
        x = st[st["position"].isin(w)]
        k = x["position"].map(w)
        level = (x["grade"] * k).groupby(x["team_name"]).sum() / k.groupby(x["team_name"]).sum()
        out[key] = int(level.rank(ascending=False, method="min").get(team, (TEAMS + 1) // 2))
    return out


def asked_rank(paper):
    """Rang demandé à une unité classée `paper` sur le papier."""
    mid = (TEAMS + 1) / 2
    return int(np.clip(round(mid + SLOPE * (paper - mid)) - STRETCH, 3, 28))


# ---------------------------------------------------------------- fixer les objectifs
def percentile_of(expected):
    """Force de l'équipe (0 à 1) que suppose un objectif de victoires (l'inverse de career.expected_wins : un scénario ou un rookie attendu s'y lisent aussi)."""
    return float(np.clip((float(expected) - 5.3) / 8.5, 0.0, 1.0))


def tone(pct):
    return "high" if pct >= 0.7 else "low" if pct < 0.35 else "mid"


def _pick(lines, *seed):
    return lines[zlib.crc32("|".join(map(str, seed)).encode()) % len(lines)]


def owner_goals(expected):
    """Les trois objectifs du propriétaire pour cet objectif de victoires."""
    pct = percentile_of(expected)
    run = career.expected_stage_index(pct)
    div = 4 if pct >= 0.75 else 3 if pct >= 0.25 else 2
    return [{"id": "wins", "label": f"At least {int(round(expected))} wins", "target": int(round(expected)), "points": POINTS},
            {"id": "path", "label": RUN_LABEL[run] if run else "Do not finish last in the division", "target": run, "points": RUN_POINTS[run]},
            {"id": "division", "label": f"Win {div} of the 6 division games", "target": div, "points": POINTS}]


def earned(goals):
    """Points de progression des objectifs remplis."""
    return float(sum(g.get("points", POINTS) for g in goals if g.get("met")))


def _asked(n, what):
    return f"{'Top ' + str(n) if n <= 20 else 'No lower than ' + ordinal(n)} in {what}"


def coordinator_goals(ranks, side):
    """Les trois objectifs que le head coach fixe à son coordinateur : son côté du ballon, son meilleur groupe, son plus faible."""
    key, what, word = SIDE_GOAL[side]
    n = asked_rank(ranks[side])
    out = [{"id": key, "label": _asked(n, what), "target": n, "points": POINTS, "why": f"Your {word} ranks {ordinal(ranks[side])} on paper."}]
    mine = sorted((k for k, u in UNITS.items() if u["side"] == side), key=lambda k: (ranks[k], k))
    best, worst = mine[0], mine[-1]
    for k, tail in ((best, "It is your best weapon, and he wants to see it." if ranks[best] <= 16 else "It is the best you have, so lean on it."),
                    (worst, "It is your weak spot, and he wants it covered." if ranks[worst] > 12 else "It is your weakest group, and it is still a good one.")):
        n = asked_rank(ranks[k])
        out.append({"id": k, "label": _asked(n, UNITS[k]["what"]), "target": n, "points": POINTS, "why": f"Your {UNITS[k]['name']} ranks {ordinal(ranks[k])} on paper. {tail}"})
    return out


def head_coach(team):
    """Nom du head coach de l'équipe, ou None."""
    try:
        tc = pd.read_csv("Coaches/team_coaches.csv")
        co = pd.read_csv("Coaches/coaches.csv").drop_duplicates("coach_id").set_index("coach_id")["name"]
        return " ".join(str(co[tc[(tc["Team"] == team) & (tc["Position"] == "HC")].iloc[0]["Coach"]]).split())
    except (OSError, KeyError, IndexError):
        return None


def set_season(save, expected):
    """Coup d'envoi : fixe les objectifs du propriétaire. Retourne la liste (vide si le réglage est coupé)."""
    if not enabled(save) or not save.get("team"):
        save.pop("goals", None)
        return []
    pct = percentile_of(expected)
    save["goals"] = {"year": int(save["year"]), "team": save["team"], "owner": owner_goals(expected), "says": _pick(OWNER_SAYS[tone(pct)], save["year"], save["team"], "o")}
    return save["goals"]["owner"]


def for_coordinator(save, side):
    """Objectifs du head coach pour cette saison : (liste, sa phrase, son nom)."""
    from Game.season import _roster_players
    ranks = paper_ranks(_roster_players(save), save["team"])
    pct = 1 - (ranks[side] - 1) / (TEAMS - 1)
    return coordinator_goals(ranks, side), _pick(HC_SAYS[tone(pct)], save["year"], save["team"], "hc"), head_coach(save["team"])


# ---------------------------------------------------------------- où vous en êtes
def _results(year):
    path = f"Games/{year}/season_results.csv"
    return pd.read_csv(path) if os.path.exists(path) else pd.DataFrame(columns=["Home", "Away", "Home_Score", "Away_Score"])


def standing(year, team, res=None):
    """{"wins", "games", "division", "division_games", "place"} : victoires, matchs de division gagnés, place dans la division."""
    from Game.core import teams_info
    res = _results(year) if res is None else res
    div = teams_info().set_index("Team")["Division"]
    mates = [t for t in div.index if div[t] == div[team]]
    pts = {t: 0.0 for t in mates}
    out = {"wins": 0, "games": 0, "division": 0, "division_games": 0}
    for h, a, hs, as_ in zip(res["Home"], res["Away"], res["Home_Score"], res["Away_Score"]):
        for t, us, them, other in ((h, hs, as_, a), (a, as_, hs, h)):
            if t in pts:
                pts[t] += 1.0 if us > them else 0.5 if us == them else 0.0
            if t == team:
                inside = other in pts
                out["wins"] += us > them
                out["games"] += 1
                out["division"] += inside and us > them
                out["division_games"] += inside
    out["place"] = 1 + sum(v > pts[team] for t, v in pts.items() if t != team)
    out["of"] = len(mates)
    return {k: int(v) for k, v in out.items()}


def team_stats(year, stats=None, res=None):
    """Moyennes par match de chaque équipe en saison régulière : points et yards, pour et contre, sacks subis, ballons pris."""
    res = _results(year) if res is None else res
    both = pd.concat([res[["Home", "Home_Score", "Away_Score"]].set_axis(["team", "points_for", "points_against"], axis=1),
                      res[["Away", "Away_Score", "Home_Score"]].set_axis(["team", "points_for", "points_against"], axis=1)])
    out = both.groupby("team")[["points_for", "points_against"]].mean()
    if stats is None:
        from Game.season import season_stats
        try:
            stats = season_stats(year)
        except OSError:
            stats = None
    if stats is None or not len(stats):
        return out
    s = stats.assign(lost=stats["int_thrown"] + stats["fumbles_lost"])
    g = s.groupby(["game_id", "team"])[["pass_yds", "rush_yds", "sacks", "lost"]].sum().reset_index()
    m = g.merge(g, on="game_id", suffixes=("", "_opp"))
    m = m[m["team"] != m["team_opp"]].groupby("team")[["pass_yds", "rush_yds", "sacks_opp", "lost_opp", "pass_yds_opp", "rush_yds_opp"]].mean()
    return out.join(m.rename(columns={"sacks_opp": "sacks_allowed", "lost_opp": "takeaways", "pass_yds_opp": "pass_allowed", "rush_yds_opp": "rush_allowed"}))


def rank_values(year, team, table=None):
    """{objectif du head coach: rang actuel de l'équipe} pour les statistiques connues."""
    table = team_stats(year) if table is None else table
    if team not in table.index:
        return {}
    return {k: int(table[c].rank(ascending=low, method="min")[team]) for k, (c, low) in STATS.items() if c in table.columns and pd.notna(table[c].get(team))}


def check_owner(goals, st, stage):
    """Bilan des objectifs du propriétaire. `st` : standing() ; `stage` : parcours en playoffs (career.PLAYOFF_STAGES)."""
    out = []
    for g in goals:
        if g["id"] == "path":
            met = career.PLAYOFF_STAGES.index(stage) >= g["target"] if g["target"] else st["place"] < st["of"] or stage != career.PLAYOFF_STAGES[0]
            value = stage if g["target"] else f"{ordinal(st['place'])} in the division"
        else:
            value = st["wins" if g["id"] == "wins" else "division"]
            met = value >= g["target"]
        out.append({**g, "value": value, "met": bool(met)})
    return out


def on_season_end(save, year, team, stage):
    """Fin de saison : juge les objectifs du propriétaire. Retourne (bilan, points de patience)."""
    g = save.get("goals") or {}
    if not enabled(save) or g.get("year") != int(year) or g.get("team") != team:
        return [], 0.0
    g["owner"] = check_owner(g["owner"], standing(year, team), stage)
    return g["owner"], float(sum(PATIENCE.get(o["id"], 0.0) * (1 if o["met"] else -1) for o in g["owner"]))


def _live(goals, st, stage_known):
    if stage_known or not st["games"]:
        return goals
    out = []
    for g in goals:
        if g["id"] == "path":
            now = f"{ordinal(st['place'])} in the division"
        else:
            now = f"{st['wins']}-{st['games'] - st['wins']}" if g["id"] == "wins" else f"{st['division']} of {st['division_games']} so far"
        done = g["id"] != "path" and (st["wins"] if g["id"] == "wins" else st["division"]) >= g["target"]
        out.append({**g, "now": now, "met": True if done else None})
    return out


def view(save):
    """Les objectifs du moment pour l'interface : {"owner": {...} ou None, "coach": {...} ou None}."""
    from Game import oc_career, owner
    if not save.get("team") or save.get("unemployed"):
        return {"owner": None, "coach": None}
    year, team = int(save["year"]), save["team"]
    running = save.get("phase") == "season"
    g = save.get("goals") or {}
    if running and enabled(save) and (g.get("year") != year or g.get("team") != team) and save.get("owner_expected"):          # partie déjà en cours de saison à l'arrivée des objectifs
        set_season(save, float(save["owner_expected"]))
        from Game.core import write_save
        write_save(save)
        g = save["goals"]
    out = {"owner": None, "coach": None}
    current = g.get("year") == year and g.get("team") == team and save.get("phase") in ("season", "season_done")
    if current and enabled(save):
        goals = _live(g["owner"], standing(year, team), "value" in g["owner"][0])
        out["owner"] = {"name": owner.name_of(save) if owner.enabled(save) and save.get("owner_met") else "", "says": g["says"], "goals": goals, "patience": round(float(save.get("patience", career.START_PATIENCE)))}
    st = oc_career.state_of(save)
    if st and st.get("objectives") and oc_career.level_of(save)["role"] in ("OC", "DC") and save.get("phase") in ("season", "season_done"):
        ranks = rank_values(year, team) if running and any(o["id"] in STATS for o in st["objectives"]) else {}
        last = next((h for h in reversed(st.get("history", [])) if h.get("year") == year and h.get("objectives")), None)
        goals = last["objectives"] if last and not running else [{**o, "now": f"{ordinal(ranks[o['id']])} now", "ahead": ranks[o["id"]] <= o["target"]} if o["id"] in ranks else o for o in st["objectives"]]
        out["coach"] = {"name": st.get("hc_name") or "", "says": st.get("hc_says"), "goals": goals, "needed": oc_career.OBJECTIVES_NEEDED}
    return out
