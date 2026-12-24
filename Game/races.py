"""
Les courses de fin de saison : la course aux playoffs (têtes de série du moment, chances de chacun) et la course aux trophées, dont le coach de l'année.

Lu par The Weekly Report à partir de la semaine 10 (Game/weekly_report.py) ; le trophée de coach de l'année est remis en fin de saison (season.compute_awards).
"""
import zlib

import numpy as np
import pandas as pd

from Game import memories
from Game import stats as game_stats

FIRST_WEEK = 10                   # avant, trop tôt pour parler de playoffs ou de trophées
SPOTS, HUNT = 7, 4                # places par conférence, équipes montrées derrière
SIMS = 3000                       # fins de saison tirées au sort pour les chances de chacun
HOME, SPREAD = 0.18, 1.6          # avantage du terrain ; poids de l'écart de niveau sur un match (échelle logistique)
CANDIDATES = 3


def _sched(year):
    return pd.read_csv(f"Games/{year}/schedule.csv", dtype={"GameId": str})


def _results(year, week):
    """Les matchs joués jusqu'à cette semaine comprise : Home, Away, Home_Score, Away_Score."""
    res, sched = pd.read_csv(f"Games/{year}/season_results.csv"), _sched(year)
    return res[(sched["Week"].iloc[:len(res)] <= week).values]


# ---------------------------------------------------------------- course aux playoffs
def odds(rec, info, left, seed):
    """{équipe: (chance de playoffs, chance de gagner sa division)} : le reste de la saison tiré au sort SIMS fois, d'après les bilans. `left` : [(domicile, extérieur)]."""
    teams = list(rec)
    at = {t: i for i, t in enumerate(teams)}
    won = np.array([rec[t]["W"] + rec[t]["T"] / 2 for t in teams], dtype=float)
    played = np.array([rec[t]["W"] + rec[t]["L"] + rec[t]["T"] for t in teams], dtype=float)
    level = (won + 3.0) / (played + 6.0) - 0.5
    conf = np.array([rec[t]["conf"][0] / max(1, rec[t]["conf"][1]) for t in teams])
    rng = np.random.default_rng(seed)
    total = np.tile(won, (SIMS, 1))
    for h, a in left:
        p = 1.0 / (1.0 + np.exp(-(HOME + 2 * SPREAD * (level[at[h]] - level[at[a]]))))
        home = rng.random(SIMS) < p
        total[:, at[h]] += home
        total[:, at[a]] += ~home
    key = total + 0.3 * conf + 0.1 * rng.random(total.shape)                 # départage : bilan de conférence, puis le sort
    into, first = np.zeros(len(teams)), np.zeros(len(teams))
    for c in ("AFC", "NFC"):
        mine = [at[t] for t in teams if info.loc[t, "Conference"] == c]
        divs = {d: [i for i in mine if info.loc[teams[i], "Division"] == d] for d in {info.loc[teams[i], "Division"] for i in mine}}
        best = key.copy()
        for ids in divs.values():
            top = np.array(ids)[key[:, ids].argmax(axis=1)]
            np.add.at(first, top, 1)
            best[np.arange(SIMS), top] += 100.0                              # les vainqueurs de division passent devant
        rank = (-best[:, mine]).argsort(axis=1)[:, :SPOTS]
        np.add.at(into, np.array(mine)[rank].ravel(), 1)
    return {t: (into[i] / SIMS, first[i] / SIMS) for t, i in at.items()}


def locked(rec, info, left):
    """
    {équipe: "in" | "division" | "out"} : ce qui est mathématiquement joué, sans compter sur les départages. Un vainqueur de division passe toujours, même avec un moins bon bilan :
    pour une wild card, on compte donc dans chaque division les équipes devant soi, moins une (celle qui gagne la division).
    """
    games = {t: 0 for t in rec}
    for h, a in left:
        games[h] += 1
        games[a] += 1
    now = {t: r["W"] + r["T"] / 2 for t, r in rec.items()}
    top = {t: now[t] + games[t] for t in rec}

    def wild(ahead):
        per = {}
        for o in ahead:
            per[info.loc[o, "Division"]] = per.get(info.loc[o, "Division"], 0) + 1
        return sum(n - 1 for n in per.values())

    out = {}
    for t in rec:
        rivals = [o for o in rec if o != t and info.loc[o, "Conference"] == info.loc[t, "Conference"]]
        div = [o for o in rivals if info.loc[o, "Division"] == info.loc[t, "Division"]]
        if all(top[o] < now[t] for o in div):
            out[t] = "division"
        elif wild([o for o in rivals if top[o] >= now[t]]) < SPOTS - 4:
            out[t] = "in"
        elif any(now[o] > top[t] for o in div) and wild([o for o in rivals if now[o] > top[t]]) >= SPOTS - 4:
            out[t] = "out"
    return out


def _behind(a, b):
    """Matchs de retard de `b` sur `a`."""
    return max(0.0, ((a["W"] + a["T"] / 2) - (b["W"] + b["T"] / 2) + (b["L"] + b["T"] / 2) - (a["L"] + a["T"] / 2)) / 2)


def picture(save, week):
    """La course aux playoffs après cette semaine : {final, confs: [{conf, seeds, hunt}], games, new, gone}."""
    import Games.play_season as ps
    year, info = int(save["year"]), ps._team_info()
    sched = _sched(year)
    last = int(sched["Week"].max())
    rec = ps._records(_results(year, week), info)
    order = ps.conference_order(rec, info)
    before = ps.conference_order(ps._records(_results(year, week - 1), info), info)
    left = [(r.Home, r.Away) for r in sched[sched["Week"] > week].itertuples()]
    final = week >= last
    chance = odds(rec, info, left, zlib.crc32(f"odds-{year}-{week}".encode())) if not final else {}
    sure = locked(rec, info, left) if not final else {}
    me = save.get("team")

    def row(t, seed, seventh=None):
        r = rec[t]
        p = chance.get(t, (0.0, 0.0))[0]
        state = sure.get(t, "")
        return {"team": t, "seed": seed, "rec": f"{r['W']}-{r['L']}" + (f"-{r['T']}" if r["T"] else ""), "division": info.loc[t, "Division"], "winner": seed is not None and seed <= 4, "state": state, "mine": t == me,
                "chance": None if final else 100 if state in ("in", "division") else 0 if state == "out" else int(min(99, round(100 * p))), "back": _behind(rec[seventh], r) if seventh else None}

    confs = []
    for c, teams in order.items():
        behind = [t for t in teams[SPOTS:] if sure.get(t) != "out"][:HUNT] if not final else []
        mine = [t for t in teams[SPOTS:] if t == me and t not in behind]
        was = {t: i + 1 for i, t in enumerate(before[c])}
        confs.append({"conf": c, "seeds": [{**row(t, i + 1), "move": was[t] - (i + 1) if was.get(t, 99) <= SPOTS else None} for i, t in enumerate(teams[:SPOTS])], "hunt": [row(t, None, teams[SPOTS - 1]) for t in behind + mine]})
    now, old = {t for v in order.values() for t in v[:SPOTS]}, {t for v in before.values() for t in v[:SPOTS]}
    return {"final": final, "left": last - week, "confs": confs, "games": [{"home": v[i], "away": v[j]} for v in order.values() for i, j in ((3, 4), (2, 5), (1, 6))], "byes": [v[0] for v in order.values()],
            "new": sorted(now - old), "gone": sorted(old - now)}


# ---------------------------------------------------------------- coach de l'année
def coach_race(save, week=None, n=CANDIDATES):
    """
    Les head coachs qui font le plus avec ce qu'ils ont : victoires contre ce qu'on attendait de leur effectif et contre la saison passée, et il faut gagner.
    [{coach_id, name, team, line, value}], le favori d'abord.
    """
    import Games.play_season as ps
    from Game import prime_time, season
    from Game.career import expected_wins
    from Game.core import teams_info
    from Game.rivalries import human
    year, info = int(save["year"]), ps._team_info()
    week = week or int(_sched(year)["Week"].max())
    rec, last = ps._records(_results(year, week), info), prime_time._table(year - 1)
    strength, names = season.roster_strength(save), teams_info()["Team"].tolist()
    tc = pd.read_csv("Coaches/team_coaches.csv")
    co = pd.read_csv("Coaches/coaches.csv").drop_duplicates("coach_id").set_index("coach_id")["name"]
    out = []
    for r in tc[tc["Position"] == "HC"].itertuples():
        x = rec.get(r.Team)
        if x is None or r.Coach not in co.index:
            continue
        g, w = x["W"] + x["L"] + x["T"], x["W"] + x["T"] / 2
        if not g or w / g < 0.5:
            continue
        due = expected_wins(float(strength.get(names.index(r.Team), 0.5))) / 17 * g
        lw, lg = last.get(r.Team, (due, g))
        v = (w - (0.6 * due + 0.4 * lw / max(1, lg) * g)) + 0.45 * w
        out.append({"coach_id": str(r.Coach), "name": human(co[r.Coach]), "team": r.Team, "value": float(v),
                    "line": f"{x['W']}-{x['L']}" + (f"-{x['T']}" if x["T"] else "") + (f", after {lw:g} wins last season" if r.Team in last else "")})
    return sorted(out, key=lambda c: -c["value"])[:n]


def coach_of_the_year(save):
    """Le lauréat, au format des autres trophées (awards.json), ou None."""
    top = coach_race(save, n=1)
    if not top:
        return None
    c = top[0]
    return {"player_id": None, "coach_id": c["coach_id"], "name": c["name"], "team": c["team"], "position": "HC", "score": round(c["value"], 1), "line": c["line"]}


# ---------------------------------------------------------------- course aux trophées
def _tables(year, week, rookies):
    import Games.play_season as ps
    from Game.season import season_stats
    t = season_stats(year)
    if t is None or not len(t) or "week" not in t.columns:
        return {}
    rec = ps._records(_results(year, week), ps._team_info())
    return game_stats.award_tables(game_stats.season_totals(t[t["week"] <= week]), {k: r["W"] for k, r in rec.items()}, set(rookies))


def awards(save, week, n=CANDIDATES):
    """Les six courses : [{id, title, leaders: [{id, name, pos, team, line, share, move, mine}]}]. `share` : valeur rapportée au favori ; `move` : places gagnées depuis la semaine passée (None : nouveau)."""
    from FootballEngine import view2d
    from Game.season import rookie_ids
    from Game.show import season_line
    year, me = int(save["year"]), save.get("team")
    rookies = rookie_ids(pd.read_csv("Players/all_players_ratings.csv"))
    now, old = _tables(year, week, rookies), _tables(year, week - 1, rookies)
    coaches, before = coach_race(save, week), [c["coach_id"] for c in coach_race(save, week - 1, 99)]
    out = []
    for key, title in game_stats.AWARDS.items():
        if key == game_stats.COACH_AWARD:
            rows = [{"id": c["coach_id"], "coach": True, "name": c["name"], "pos": "HC", "team": c["team"], "line": c["line"], "_v": c["value"]} for c in coaches]
            was = before
        else:
            t = now.get(key)
            rows = [] if t is None else [{"id": str(r["player_id"]), "coach": False, "name": memories.nice(r["name"]), "pos": r["position"], "team": r["team"], "line": season_line(r), "_v": float(r["_v"])} for _, r in t.head(n).iterrows()]
            was = [str(p) for p in old[key]["player_id"].head(12)] if key in old else []
        if not rows:
            continue
        top = max(1e-6, rows[0]["_v"])
        leaders = [{**{k: v for k, v in r.items() if k != "_v"}, "share": round(max(0.0, r["_v"]) / top, 3), "mine": r["team"] == me, "move": was.index(r["id"]) - i if r["id"] in was else None} for i, r in enumerate(rows)]
        a = leaders[0]
        a["figure"] = memories.safe(view2d.figure, a["team"], a["id"], "S" if a["coach"] else a["pos"])
        out.append({"id": key, "title": title, "leaders": leaders})
    return out
