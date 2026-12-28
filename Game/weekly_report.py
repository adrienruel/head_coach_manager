"""
The Weekly Report, l'émission du mardi (Specs/spec_personnages_vivants.md, section 18) : la semaine de toute la ligue, présentée par June Calloway.

Séquences : résultats (les surprises d'abord), match de la semaine, joueurs de la semaine, action de la semaine, blessés, matchs à venir ; à partir de la semaine 10, la course aux
playoffs et la course aux trophées (Game/races.py). En playoffs : la ronde jouée ; après le
Super Bowl : une édition spéciale (le match, les trophées, la saison en souvenirs).
Tout est calculé à la lecture, depuis les fichiers des matchs : rien ne ralentit la simulation, rien n'est à sauvegarder, et une partie en cours a l'émission tout de suite.
Votre équipe y passe quand elle le mérite, comme les autres. Aucun LLM : le code choisit, des gabarits racontent. Se désactive : save["weekly_report"] = False.
"""
import functools
import math
import os
import zlib

import pandas as pd

from FootballEngine.events import fumble_roles
from Game import memories
from Game.memories import LATE, _clock, _lead, finish, nice

HOST = {"name": "June Calloway", "show": "The Weekly Report", "about": "Kicked in college, misses it, and will tell you so."}
SIGN_OFF = "I am June Calloway. Kickers are people too. Good night."
ROUNDS = [("wildcard", "WC", "wildcard_round_results", "Wild card round"), ("divisional", "DR", "divisional_round_results", "Divisional round"),
          ("conference", "CCG", "conference_round_results", "Conference championships"), ("super_bowl", "SB", "super_bowl_result", "The Super Bowl")]
MOMENTS, NEXT_GAMES, HURT = 5, 5, 6                      # temps forts du match, affiches annoncées, blessés cités
HURT_WEEKS = 3                                           # une absence plus courte n'est pas une information
UPSET_GAMES, UPSET_GAP = 4, 0.30                         # surprise : bilan plus faible d'au moins 30 points de pourcentage, après quatre matchs
OFFENSE, DEFENSE = {"QB", "RB", "FB", "WR", "TE"}, {"DL", "LB", "CB", "S"}
SLOTS = {"QB": 1, "RB": 1, "WR": 3, "TE": 1, "OL": 5, "DL": 4, "LB": 3, "CB": 2, "S": 2}
POSITION = {"QB": "quarterback", "RB": "running back", "WR": "receiver", "TE": "tight end", "FB": "fullback"}
TRICKS = {"flea_flicker": "a flea flicker", "reverse": "a reverse"}
Q = {1: "1st quarter", 2: "2nd quarter", 3: "3rd quarter", 4: "4th quarter"}


def enabled(save):
    return bool(save.get("weekly_report", True))


def _pick(options, *seed):
    return options[zlib.crc32("|".join(map(str, seed)).encode()) % len(options)]


def _csv(path, **kw):
    return pd.read_csv(path, **kw) if os.path.exists(path) else None


# ---------------------------------------------------------------- quelle édition
def current(save):
    """(clé, semaine ou ronde, titre) de la dernière édition, ou None avant le premier match."""
    year, phase = int(save["year"]), save.get("phase")
    if phase not in ("season", "season_done"):
        return None
    done = [r for r in ROUNDS if os.path.exists(f"Games/{year}/{r[2]}.csv")] if phase == "season_done" or save.get("regular_done") else []
    if done:
        return f"{year}-{done[-1][0]}", done[-1], done[-1][3]
    week = int(save.get("week") or 0)
    return (f"{year}-w{week}", week, f"Week {week}") if week else None


def _games(year, what):
    """Les matchs de cette édition : [{gid, home, away, hs, as, kind}]."""
    if isinstance(what, int):
        sched, res = _csv(f"Games/{year}/schedule.csv", dtype={"GameId": str}), _csv(f"Games/{year}/season_results.csv")
        if sched is None or res is None:
            return []
        both = sched.iloc[:len(res)].assign(hs=res["Home_Score"].values, as_=res["Away_Score"].values)
        return [{"gid": str(r.GameId), "home": r.Home, "away": r.Away, "hs": int(r.hs), "as": int(r.as_), "kind": getattr(r, "Type", "")} for r in both[both["Week"] == what].itertuples()]
    _, code, path, _ = what
    ids = {"WC": [f"WC_{i}" for i in range(1, 7)], "DR": [f"DR_{i}" for i in range(1, 5)], "CCG": ["CCG_AFC", "CCG_NFC"], "SB": ["SB"]}[code]
    where = {}
    for g in ids:                                             # le journal dit qui a joué : l'ordre du fichier de résultats n'est pas garanti
        ev = memories.game_events(year, g)
        if ev:
            s = ev[0]["situation"]
            where[frozenset((s["offense"], s["defense"]))] = g
    return [{"gid": where.get(frozenset((r.Home, r.Away)), ""), "home": r.Home, "away": r.Away, "hs": int(r.Home_Score), "as": int(r.Away_Score), "kind": "Playoffs"} for r in pd.read_csv(f"Games/{year}/{path}.csv").itertuples()]


def _records(year, week):
    """{équipe: (victoires, défaites, nuls)} avant cette semaine."""
    sched, res = _csv(f"Games/{year}/schedule.csv"), _csv(f"Games/{year}/season_results.csv")
    out = {}
    if sched is None or res is None:
        return out
    for r in sched.iloc[:len(res)].assign(hs=res["Home_Score"].values, as_=res["Away_Score"].values).itertuples():
        if r.Week >= week:
            continue
        for t, d in ((r.Home, r.hs - r.as_), (r.Away, r.as_ - r.hs)):
            w, l, n = out.get(t, (0, 0, 0))
            out[t] = (w + (d > 0), l + (d < 0), n + (d == 0))
    return out


def _rec(rec, t):
    w, l, n = rec.get(t, (0, 0, 0))
    return f"{w}-{l}" + (f"-{n}" if n else "")


def _pct(rec, t):
    w, l, n = rec.get(t, (0, 0, 0))
    return (w + n / 2) / (w + l + n) if w + l + n else 0.5


def _winner(g):
    return (g["home"], g["away"]) if g["hs"] > g["as"] else (g["away"], g["home"])


def _against(g, team):
    """« 24-21 win over the Lions »."""
    word = "tie with" if g["hs"] == g["as"] else "win over" if _winner(g)[0] == team else "loss to"
    return f"{max(g['hs'], g['as'])}-{min(g['hs'], g['as'])} {word} the {g['away'] if team == g['home'] else g['home']}"


def _score(g):
    """« Bears 24, Lions 21 »."""
    w, l = _winner(g)
    return f"{w} {max(g['hs'], g['as'])}, {l} {min(g['hs'], g['as'])}"


# ---------------------------------------------------------------- résultats
def _upset(g, rec):
    """Force de la surprise (0 : aucune) : le vainqueur avait un bilan nettement plus faible."""
    if g["hs"] == g["as"]:
        return 0.0
    w, l = _winner(g)
    if min(sum(rec.get(w, ())), sum(rec.get(l, ()))) < UPSET_GAMES:
        return 0.0
    gap = _pct(rec, l) - _pct(rec, w)
    return gap if gap >= UPSET_GAP else 0.0


def _results(save, year, what, games, rec, best):
    slots = memories.safe(_slots, save) or {} if isinstance(what, int) else {}
    rows = [{**g, "upset": round(_upset(g, rec), 2), "ot": _overtime(year, g), "prime": slots.get(g["gid"], ""), "mine": save.get("team") in (g["home"], g["away"]), "best": bool(best) and g["gid"] == best["gid"],
             "home_rec": _rec(rec, g["home"]) if rec else "", "away_rec": _rec(rec, g["away"]) if rec else ""} for g in games]
    rows.sort(key=lambda g: (-g["upset"], not g["best"], not g["prime"], abs(g["hs"] - g["as"])))
    ups = [g for g in rows if g["upset"]]
    close, blow = sum(abs(g["hs"] - g["as"]) <= 3 for g in rows), max(rows, key=lambda g: abs(g["hs"] - g["as"]))
    if ups:
        w, l = _winner(ups[0])
        line = _pick([f"The {l} came in at {_rec(rec, l)}. The {w} came in at {_rec(rec, w)}. The {w} won. That is why we play them.",
                      f"I had the {l} in my pool, at {_rec(rec, l)} against {_rec(rec, w)}. So did you. The {w} did not ask us.",
                      f"Somebody forgot to tell the {w} they were {_rec(rec, w)}. The {l} found out."], year, ups[0]["gid"])
    elif close >= 3:
        line = f"{_word(close)} games settled by a field goal or less. As a former kicker, I consider this a perfect week."
    elif abs(blow["hs"] - blow["as"]) >= 28:
        w, l = _winner(blow)
        line = _pick([f"The {w} beat the {l} by {abs(blow['hs'] - blow['as'])}. I watched all of it, so that you do not have to.", f"No big surprise this time, unless you are the {l}. They lost by {abs(blow['hs'] - blow['as'])}."], year, blow["gid"])
    else:
        line = _pick(["The favorites did their job. Somebody has to.", "No earthquake this time. The good teams were good.", "It all went more or less as planned. I had prepared jokes for nothing."], year, what)
    return {"id": "results", "title": "Around the league", "line": line, "games": rows}


def _word(n):
    return {2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight", 9: "Nine"}.get(n, str(n))


def _slots(save):
    from Game import prime_time
    return {k: v["label"] for k, v in prime_time.by_game(save).items() if v["prime"]}


def _overtime(year, g):
    ev = memories.game_events(year, g["gid"]) if g["gid"] else None
    return bool(ev) and ev[-1]["situation"]["quarter"] >= 5


# ---------------------------------------------------------------- le fil d'un match
def _left(s):
    """Secondes avant la fin du temps réglementaire (en prolongation : une minute, tout compte)."""
    return max(0, (4 - s["quarter"]) * 900 + s["clock"]) if s["quarter"] <= 4 else 60


def chance(lead, left):
    """Chance de gagner avec cette avance et ce temps restant (loi normale, écart-type d'un match : 13,5 points)."""
    return 0.5 * (1 + math.erf(lead / (13.5 * math.sqrt(max(left, 20) / 3600)) / math.sqrt(2)))


def _when(s):
    return f"{_clock(s['clock'])} left in overtime" if s["quarter"] >= 5 else f"{_clock(s['clock'])} left in the {Q[s['quarter']]}"


def _p(e, role):
    p = (e.get("players") or {}).get(role)
    return nice(p["name"]) if p else ""


def _returner(year, gid, e):
    """Le retourneur d'un touchdown : le journal, sinon les statistiques du match (moteur rapide)."""
    if _p(e, "returner"):
        return _p(e, "returner"), e["players"]["returner"]["id"]
    t = _csv(f"Games/{year}/GameLogs/{gid}_player_stats.csv")
    col = "kr_td" if e["type"] == "kickoff" else "pr_td"
    hit = t[(t[col] > 0) & (t["team"] == e["situation"]["defense"])] if t is not None and col in t.columns else ()
    return (nice(hit.iloc[0]["name"]), str(hit.iloc[0]["player_id"])) if len(hit) else ("the returner", None)


def tell(year, gid, e):
    """L'action en une phrase, sans le contexte."""
    t, y = e["type"], e["yards"]
    trick = TRICKS.get((e.get("offense_call") or {}).get("play"))
    if t == "punt" and e["result"] == "blocked":
        return f"{_p(e, 'recoverer') or 'The rush'} picks up the blocked punt" + (" and takes it in for a touchdown" if e["touchdown"] else "")
    if t == "field_goal" and e["result"] == "blocked":
        return f"{_p(e, 'blocker') or 'The rush'} blocks the {y}-yard field goal" + (f", and {_p(e, 'recoverer')} takes it all the way back for a touchdown" if e["touchdown"] else "")
    if "return_fumble" in e["flags"]:
        return f"{_p(e, 'recoverer')} grabs the fumble on the {t} return" + (" and scores" if e["touchdown"] else "")
    if t in ("kickoff", "punt"):
        return f"{_returner(year, gid, e)[0]} takes the {'kickoff' if t == 'kickoff' else 'punt'} all the way back for a touchdown"
    if t == "field_goal":
        return f"{_p(e, 'kicker')} {'makes it' if e['result'] == 'good' else 'misses'} from {y} yards"
    if e["result"] == "interception":
        return f"{_p(e, 'defender')} picks off {_p(e, 'qb')}" + (f" and runs {y} yards the other way for a touchdown" if e["touchdown"] else "")
    if e["result"] == "fumble":
        role, forced = fumble_roles(e)
        loser = _p(e, role) or _p(e, "qb")
        hit, by = _p(e, forced), _p(e, "recoverer")
        return (f"{hit} knocks the ball loose from {loser}, " + ("and picks it up himself" if hit == by else f"{by} picks it up") if hit else f"{loser} loses the ball, {by} picks it up") + (" and takes it to the end zone" if e["touchdown"] else "")
    if t == "sack":
        return f"{_p(e, 'defender')} sacks {_p(e, 'qb')}" + (" in the end zone for a safety" if "safety" in e["flags"] else "")
    if "safety" in e["flags"]:
        return f"{_p(e, 'target') or _p(e, 'carrier') or _p(e, 'qb')} is tackled in his own end zone for a safety"
    if t == "pass" and e["result"] == "complete":
        return (f"{_p(e, 'qb')} finds {_p(e, 'target')} for {y} {'yard' if y == 1 else 'yards'}" + (" and the touchdown" if e["touchdown"] else "") + (f", off {trick}" if trick else ""))
    if t == "pass":
        return f"{_p(e, 'qb')} throws incomplete" + (f" for {_p(e, 'target')}" if _p(e, "target") else "")
    who = _p(e, "carrier") or _p(e, "qb")
    if e["touchdown"]:
        return (f"{who} dives in from a yard out" if y <= 1 else f"{who} runs it in from {y} yards out") + (f" on {trick}" if trick else "")
    return f"{who} runs for {y} yards" + (f" on {trick}" if trick else "")


def _swing(e, team):
    after = e.get("score_after") or e["situation"]["score"]
    other = next(t for t in after if t != team)
    a, b = _lead(e["situation"]["score"], team, other), _lead(after, team, other)
    left = _left(e["situation"])
    return abs(chance(b, max(0, left - e["seconds"])) - chance(a, left))


def moments_of(year, g, events, n=MOMENTS):
    """Les temps forts, dans l'ordre : les scores qui ont fait basculer le match, les ballons perdus à la fin, et toujours l'action qui a décidé."""
    w, l = _winner(g)
    end = finish(events, w, l) if g["hs"] != g["as"] else None
    found = {}
    for e in events:
        s = e["situation"]
        v = 0.0
        if e["points"] and e["type"] not in ("extra_point", "two_point"):
            v = _swing(e, w)
        elif e["turnover"] and e["type"] in ("run", "pass", "sack") and _left(s) <= 600:
            v = 0.22 if abs(_lead(s["score"], w, l)) <= 8 else 0.0
        elif e["type"] in ("run", "pass") and e["yards"] >= 45:
            v = 0.12
        if v:
            found[e["play_id"]] = (v, e)
    if end:
        found[end["event"]["play_id"]] = (9.0, end["event"])
    top = sorted(found.values(), key=lambda x: -x[0])[:n]
    out = []
    for v, e in sorted(top, key=lambda x: x[1]["play_id"]):
        after = _final_of(events, e)
        out.append({"id": e["play_id"], "gid": g["gid"], "when": _when(e["situation"]), "team": _hero_team(e), "text": tell(year, g["gid"], e) + ".", "score": after, "points": bool(e["points"]),
                    "decisive": bool(end) and e is end["event"], "replay": _can_show(e)})
    return out, end


def _hero_team(e):
    s = e["situation"]
    lost_by = ((e.get("matchups") or {}).get("fumble") or {}).get("lost_by")
    if lost_by:                                              # ballon perdu sur un retour : l'équipe qui a botté l'a récupéré
        return s["offense"] if s["offense"] != lost_by else s["defense"]
    flip = e["turnover"] or e["type"] in ("kickoff", "punt", "sack") or e["type"] == "field_goal" and e["result"] != "good"
    return s["defense"] if flip else s["offense"]


def _final_of(events, e):
    """Le score après l'action, transformation comprise."""
    after = dict(e.get("score_after") or e["situation"]["score"])
    nxt = next((x for x in events if x["play_id"] == e["play_id"] + 1), None)
    if e["touchdown"] and nxt and nxt["type"] in ("extra_point", "two_point"):
        after = dict(nxt.get("score_after") or after)
    return after


def _can_show(e):
    from FootballEngine import rerun
    return rerun.supported(e)


def drama(g, events, rec):
    """Intérêt d'un match déjà joué, pour choisir celui de la semaine."""
    margin, w = abs(g["hs"] - g["as"]), _winner(g)[0]
    l = g["away"] if w == g["home"] else g["home"]
    v = 40 * max(0.0, 1 - margin / 21)
    end = finish(events, w, l) if margin else None
    v += (25 + 8 * end["walkoff"]) if end else 0
    v += 8 if events[-1]["situation"]["quarter"] >= 5 else 0
    leads, worst = 0, 0
    last = 0
    for e in events:
        d = _lead(e.get("score_after") or e["situation"]["score"], w, l)
        worst = min(worst, d)
        if d and (d > 0) != (last > 0) and last:
            leads += 1
        last = d or last
    v += min(20, 4 * leads) + (1.2 * -worst if worst <= -10 else 0)
    v += max(0.0, min(10.0, (g["hs"] + g["as"] - 35) / 3)) + 18 * min(_pct(rec, g["home"]), _pct(rec, g["away"])) * bool(rec) + 5 * (g["kind"] == "Division")
    return v, {"changes": leads, "deficit": -worst, "end": end}


def _lead_line(events, g):
    """L'écart au fil du match, vu de l'équipe à domicile : [[secondes jouées, écart]]."""
    out = [[0, 0]]
    for e in events:
        if not e["points"]:
            continue
        s = e["situation"]
        t = (s["quarter"] - 1) * 900 + (900 if s["quarter"] <= 4 else 600) - s["clock"] + e["seconds"]
        out.append([int(t), _lead(e["score_after"], g["home"], g["away"])])
    return out + [[max(3600, out[-1][0]), g["hs"] - g["as"]]]


def _game_stats(year, gid):
    t = _csv(f"Games/{year}/GameLogs/{gid}_player_stats.csv")
    return t.fillna(0) if t is not None else None


def _stars_of(year, g):
    """Le meilleur joueur de chaque équipe dans ce match : [{team, name, line}]."""
    from Game.show import _score as points, season_line
    t = _game_stats(year, g["gid"])
    if t is None:
        return []
    t = t.assign(_s=points(t))
    out = []
    for team in (g["away"], g["home"]):
        r = t[(t["team"] == team) & t["position"].isin(OFFENSE | DEFENSE)].sort_values("_s", ascending=False)
        if len(r):
            r = r.iloc[0]
            out.append({"team": team, "id": str(r["player_id"]), "name": nice(r["name"]), "pos": r["position"], "line": season_line(r)})
    return out


def _best_game(year, games, rec):
    scored = []
    for g in games:
        ev = memories.game_events(year, g["gid"]) if g["gid"] else None
        if ev:
            v, facts = drama(g, ev, rec)
            scored.append((v, g, ev, facts))
    return max(scored, key=lambda x: x[0]) if scored else None


def _game_segment(save, year, best, title):
    v, g, events, f = best
    steps, end = moments_of(year, g, events)
    w, l = _winner(g)
    margin = abs(g["hs"] - g["as"])
    if end and end["walkoff"]:
        line = _pick([f"It came down to the last snap. {tell(year, g['gid'], end['event'])}, and the {l} had no time left to answer.", f"The clock was done, and so were the {l}. {tell(year, g['gid'], end['event'])}."], year, g["gid"])
    elif f["deficit"] >= 14:
        line = f"The {w} were down {f['deficit']}. People left early. Those people have to live with that now."
    elif end and end["how"] == "missed":
        line = f"The {l} had one kick to save it, and I will not make a joke about the kicker. {tell(year, g['gid'], end['event'])}. That is all."
    elif f["changes"] >= 4:
        line = f"{_word(f['changes'])} lead changes. I ran out of paper."
    elif end:
        line = f"With {_when(end['event']['situation'])}, nobody knew. A few seconds later, everybody did."
    elif margin <= 8:
        line = "One score, all afternoon. Neither side ever got to breathe."
    else:
        line = f"The {w} took their time, and then they took the game."
    return {"id": "game", "title": title, "line": line, "game": g, "moments": steps, "lead": _lead_line(events, g), "stars": _stars_of(year, g), "changes": f["changes"], "deficit": f["deficit"] if f["deficit"] >= 7 else 0}


# ---------------------------------------------------------------- joueurs de la semaine
def _week_stats(year, what, games):
    t = _csv(f"Games/{year}/player_stats.csv")
    if isinstance(what, int):
        return (None, None) if t is None or "week" not in t.columns else (t[t["week"] == what].fillna(0), t[t["week"] <= what].fillna(0))
    parts = [x for x in (_game_stats(year, g["gid"]) for g in games) if x is not None]
    return (pd.concat(parts, ignore_index=True), t.fillna(0) if t is not None else None) if parts else (None, None)


def _plays_of(year, gid, pid, n=3):
    """Ses plus belles actions du match : [{id, gid, when, text, replay}]."""
    out = []
    for e in memories.game_events(year, gid) or []:
        mine = {k for k, p in (e.get("players") or {}).items() if p and str(p["id"]) == pid}
        if not mine or e["type"] not in ("run", "pass", "sack"):
            continue
        v = 0
        if mine & {"defender", "recoverer"}:
            v = 60 * e["touchdown"] + 30 * (e["result"] in ("interception", "fumble")) + 22 * (e["type"] == "sack")
        elif mine & {"qb", "target", "carrier"} and not e["turnover"] and e["type"] != "sack":
            v = max(0, e["yards"]) + 25 * e["touchdown"]
            v = v if e["touchdown"] or e["yards"] >= 15 else 0
        if v:
            out.append((v + 6 * (e["situation"]["quarter"] >= 4), e))
    top = sorted(out, key=lambda x: -x[0])[:n]
    return [{"id": e["play_id"], "gid": gid, "when": _when(e["situation"]), "text": tell(year, gid, e) + ".", "replay": _can_show(e)} for _, e in sorted(top, key=lambda x: x[1]["play_id"])]


def _players(save, year, what, games, title="Players of the week"):
    from FootballEngine import view2d
    from Game.show import _score as points, season_line
    week, season = _week_stats(year, what, games)
    if week is None or week.empty:
        return None
    where = {t: g for g in games for t in (g["home"], g["away"])}
    week, season = week.assign(_s=points(week)), season.assign(_s=points(season))
    out = []
    for side, group in (("Offense", OFFENSE), ("Defense", DEFENSE)):
        best = None
        for pos in sorted(group):
            field = season[(season["position"] == pos) & (season["_s"] > 0)]["_s"]
            mine = week[(week["position"] == pos) & week["team"].isin(where)]
            if len(field) < 8 or mine.empty:
                continue
            z = (mine["_s"] - field.mean()) / max(1.0, field.std())
            z += [0.5 if t == _winner(where[t])[0] else 0.0 for t in mine["team"]]
            i = z.idxmax()
            if best is None or z[i] > best[0]:
                best = (float(z[i]), mine.loc[i])
        if best is None:
            continue
        r = best[1]
        g, pid = where[r["team"]], str(r["player_id"])
        out.append({"side": side, "id": pid, "name": nice(r["name"]), "pos": r["position"], "team": r["team"], "line": season_line(r), "game": _against(g, r["team"]),
                    "nick": memories.safe(_nick, pid) or "", "plays": _plays_of(year, g["gid"], pid), "figure": memories.safe(view2d.figure, r["team"], pid, r["position"])})
    if not out:
        return None
    a = out[0]
    line = _pick([f"{a['name']} did not have a good week. {a['name']} had the kind of week people name their dogs after.", f"I asked for one name on each side of the ball. Everybody in the building said {a['name']} at the same time.",
                  f"If you have a son who plays {POSITION.get(a['pos'], 'football')}, show him {a['name']}. If you have a kicker, call me.", f"{a['name']} played a whole month in one afternoon. The {a['team']} said thank you, twice.",
                  f"{a['name']} on offense" + (f", {out[1]['name']} on defense" if len(out) > 1 else "") + ". No kicker again. I counted, it has been a while."], year, what, a["id"])
    return {"id": "players", "title": title, "line": line, "players": out}


def _nick(pid):
    from Game import personas
    return personas.nicknames_of({pid}).get(pid)


# ---------------------------------------------------------------- action de la semaine
def beauty(e, g):
    """Ce qui fait une belle action : la distance, la difficulté, le moment."""
    t, y, s, fl = e["type"], e["yards"], e["situation"], e["flags"]
    if t in ("kickoff", "punt"):
        v = 62.0 if e["touchdown"] else 0.0
    elif t == "field_goal":
        v = 66.0 if e["touchdown"] else 24.0 if e["result"] == "blocked" else 0.9 * max(0, y - 40) if e["result"] == "good" else 0.0
    elif e["result"] == "interception":
        v = 46 + 0.25 * y if e["touchdown"] else 12.0
    elif e["result"] == "fumble":
        v = 48.0 if e["touchdown"] else 10.0
    elif t == "sack":
        v = 10.0
    elif t in ("run", "pass") and e["result"] in ("rush", "complete"):
        v = 0.5 * max(0, y) + 14 * e["touchdown"] + 3 * (t == "run" and y >= 20)
    else:
        return 0.0
    if not v:
        return 0.0
    if t == "pass" and e["result"] == "complete" and y >= 15:
        tight = next((r["open"] for r in e.get("reads") or () if r.get("thrown")), 0) or 0
        v += min(8.0, max(0.0, -tight)) + 4 * ("pressure" in fl)
    v += 6 * ("broken_tackle" in fl) + 14 * ((e.get("offense_call") or {}).get("play") in TRICKS and (y >= 15 or e["touchdown"])) + 8 * (s["down"] == 4 and t in ("run", "pass") and (e["first_down"] or e["touchdown"]))
    gap = abs(_lead(s["score"], g["home"], g["away"]))
    if gap >= 17 and s["quarter"] >= 3:                      # le match était déjà joué
        v *= 0.7
    close = gap <= 8
    if close and (s["quarter"] >= 5 or s["quarter"] == 4 and s["clock"] <= 300):
        v += 14 + 12 * (s["quarter"] >= 5 or s["clock"] <= LATE) * bool(e["points"] or e["turnover"])
    return v


def _play(save, year, games, title="Play of the week"):
    best = None
    for g in games:
        for e in (memories.game_events(year, g["gid"]) if g["gid"] else None) or ():
            v = beauty(e, g)
            if v and (best is None or v > best[0]):
                best = (v, e, g)
    if best is None:
        return None
    _, e, g = best
    s = e["situation"]
    score = s["score"]
    mine, theirs = _hero_team(e), s["offense"] if _hero_team(e) == s["defense"] else s["defense"]
    d = _lead(score, mine, theirs)
    facts = [_when(s)[0].upper() + _when(s)[1:], "Tied game" if d == 0 else f"{mine} {'up' if d > 0 else 'down'} by {abs(d)}"]
    if e["type"] in ("run", "pass", "sack"):
        facts.append(f"{ {1: '1st', 2: '2nd', 3: '3rd', 4: '4th'}[s['down']]} and {'goal' if s['yard_line'] + s['distance'] >= 100 else s['distance']}")
    hard = []
    if "broken_tackle" in e["flags"]:
        hard.append("He broke a tackle on the way.")
    tight = next((r["open"] for r in e.get("reads") or () if r.get("thrown")), 0) or 0
    if e["type"] == "pass" and e["result"] == "complete" and tight <= -2:
        hard.append("There was a man on him the whole time.")
    if "pressure" in e["flags"]:
        hard.append("The quarterback was about to be hit.")
    if (e.get("offense_call") or {}).get("play") in TRICKS:
        hard.append("Somebody drew that up on a Wednesday, and somebody else said yes.")
    line = _pick(["Turn up the sound. Or do not, there is nothing to say.", "I have watched this one eleven times. It is my job, but still.", "You will want to see it twice, so we will show it as many times as you like.",
                  "Every week I say this is the best one so far. This week I mean it."], year, g["gid"], e["play_id"])
    return {"id": "play", "title": title, "line": line, "gid": g["gid"], "play": e["play_id"], "team": mine, "opponent": theirs, "text": tell(year, g["gid"], e) + ".", "facts": facts, "why": hard[:2], "final": _score(g),
            "won": _winner(g)[0] == mine, "replay": _can_show(e)}


# ---------------------------------------------------------------- blessés, matchs à venir
PARTS = {"knees": "Knee", "knee": "Knee", "legs": "Leg", "leg": "Leg", "arms": "Arm", "arm": "Arm", "head": "Head", "torso": "Torso", "back": "Back"}


def _hurt(save, year, week, last, alive=None):
    """Les blessures de la semaine qui comptent : un titulaire, trois semaines ou plus. `alive` : en playoffs, les équipes encore en course."""
    from Game.season import _roster_players
    rows = {}
    for i in save.get("injuries") or []:
        if int(i.get("year", 0)) == year and int(i.get("week", 0)) == week and not i.get("preseason") and int(i["weeks"]) >= HURT_WEEKS:
            if int(i["weeks"]) > int(rows.get(i["player_id"], {}).get("weeks", 0)):
                rows[i["player_id"]] = i
    out = []
    if rows:
        p = _roster_players(save)
        p = p.assign(slot=p.groupby(["team_name", "position"])["grade"].rank(ascending=False, method="first"))
        for r in p[p["player_id"].isin(rows)].itertuples():
            if r.slot > SLOTS.get(r.position, 0) or alive is not None and r.team_name not in alive:
                continue
            i, w = rows[r.player_id], int(rows[r.player_id]["weeks"])
            out.append({"id": r.player_id, "name": nice(r.name), "pos": r.position, "team": r.team_name, "weeks": w, "out": "His season is over" if w > last + 5 - week else "Out until the playoffs" if w > last - week >= HURT_WEEKS else f"Out {w} weeks", "part": PARTS.get(i.get("part"), ""),
                        "mine": r.team_name == save.get("team"), "_v": r.grade + (12 if r.position == "QB" else 0) + min(w, 10)})
        out.sort(key=lambda r: -r["_v"])
        out = [{k: v for k, v in r.items() if k != "_v"} for r in out[:HURT]]
    if not out:
        line = "Nobody important on the list. I am knocking on this desk, and it is not even real wood."
    elif out[0]["pos"] == "QB":
        line = f"It starts with a quarterback, so somewhere a backup is not sleeping tonight. Get well soon, {out[0]['name']}."
    else:
        line = _pick([f"I never like reading this list. {out[0]['name']} is the name that changes the most for his team.", f"The {out[0]['team']} will have to do without {out[0]['name']}. It is not the same team without him."], year, week, out[0]["id"])
    return {"id": "injuries", "title": "Injury report", "line": line, "players": out}


def _alive(year, what, games):
    """En playoffs, les équipes encore en course après cette ronde (celles qui étaient exemptées comprises) ; None en saison régulière."""
    if isinstance(what, int):
        return None
    import Games.play_season as ps
    nxt = ps.next_playoff_round(year)
    return {t for h, a, _ in nxt[2] for t in (h, a)} if nxt else {_winner(g)[0] for g in games}


# ---------------------------------------------------------------- les courses (à partir de la semaine 10)
def _picture(save, week):
    from Game import races
    p = races.picture(save, week)
    the = lambda l: " and ".join(f"the {t}" for t in l)      # noqa: E731
    if p["final"]:
        line = f"The bracket is set. The {p['byes'][0]} and the {p['byes'][1]} get a week off. Everybody else gets a plane ticket."
    elif 1 <= len(p["new"]) <= 2 and p["gone"]:
        a, b = the(p["new"]), the(p["gone"])
        line = f"{a[0].upper()}{a[1:]} are in, {b} are out. Ask me again next Tuesday."
    elif any(t["state"] for c in p["confs"] for t in c["seeds"]):
        t = next(t for c in p["confs"] for t in c["seeds"] if t["state"])
        line = f"The {t['team']} can already print the tickets. For the others, {_word(p['left']).lower()} {'week' if p['left'] == 1 else 'weeks'} of arithmetic."
    else:
        line = _pick(["Nobody is in yet. Plenty of people act like they are.", f"{_word(p['left'])} weeks to go. I made the spreadsheet myself, be kind.", "If the season ended tonight, which it does not, it would look like this."], save["year"], week)
    return {"id": "picture", "title": "The playoff bracket" if p["final"] else "Playoff picture", "line": line, **p}


def _races(save, week):
    from Game import races
    r = races.awards(save, week)
    if not r:
        return None
    mvp, last = r[0]["leaders"], week >= int(pd.read_csv(f"Games/{save['year']}/schedule.csv")["Week"].max())
    if last:
        line = "The votes are in. The envelopes open after the Super Bowl, and I am not allowed near them."
    elif mvp[0]["move"]:
        line = f"New name on top: {mvp[0]['name']}. Last week he was {['', 'second', 'third'][mvp[0]['move']] if mvp[0]['move'] <= 2 else 'nowhere near it'}."
    elif len(mvp) > 1 and mvp[1]["share"] >= 0.97:
        line = f"{mvp[0]['name']} and {mvp[1]['name']}. You could not slide a sheet of paper between those two."
    else:
        line = _pick([f"{mvp[0]['name']} is still in front. Six races, and once again no Kicker of the Year. I check every week.", f"It is {mvp[0]['name']}'s to lose. I have seen people lose easier things."], save["year"], week)
    return {"id": "races", "title": "Awards watch", "line": line, "races": r, "last": last}


def _records_watch(save, week):
    from Game import record_watch
    r = record_watch.report(save, week)
    if not r:
        return None
    hot = next((e for e in r["fallen"] if e["scope"] == "league" and not e.get("missed")), None)
    if hot:
        last = hot["name"].split()[-1]
        line = _pick([f"Get an eraser. {hot['name']} just made somebody rewrite a page.", f"There is a new line in the book, and the name on it is {hot['name']}. My father kept that book in pencil, for this reason.", f"I looked it up twice. {last} is alone now."], save["year"], week, hot["id"])
    elif r["fallen"]:
        e = r["fallen"][0]
        line = f"Somebody should have given {e['name']} one more play." if e.get("missed") else f"A round number for {e['name']}. I like round numbers. Kickers live by them."
    else:
        a = r["rows"][0]
        line = f"{a['name']} says he is not counting. I am. " + (f"{a['need'][0].upper()}{a['need'][1:]}." if a["need"] else f"{a['have'][0].upper()}{a['have'][1:]}.")
    return {"id": "records", "title": "Record watch", "line": line, **r}


def _story(save, year, week):
    """Une carrière qui a pris un tournant cette semaine (Game/stories.py)."""
    from Game import stories
    s = stories.of_the_week(save, year, week)
    if not s:
        return None
    last, stage = s["name"].split()[-1], s["chapter"]["stage"]
    lines = {"hurt": [f"This is the part of the job that I do not like. {s['name']}.", f"I called {last}'s hotel. They said that he was not taking calls, and they said it nicely."],
             "back": [f"Turn the sound up. That is what they did in the stadium when {last} came out.", f"I had written this one three weeks ago, and kept it in a drawer. {last} is back."],
             "night": [f"Some games are for the standings. This one was for {last}.", f"If you are going to remember one name tonight, make it {s['name']}."],
             "bad": [f"I am told that {last} watched it again. I would not have. I have missed a kick, you know.", f"Be kind to {s['name']} this week. It was not a good one."],
             "moved": [f"New city, new number, same man. {s['name']} has changed address.", f"I hope that somebody has shown {last} where the coffee is."]}
    face = [f"Two men, one field, and a very long handshake. {s['name']}, everybody.", f"There was a game around it, I believe. I was watching {last}."]
    line = _pick(lines.get(stage, face), year, week, s["player_id"])
    return {"id": "story", "title": "The story of the week", "line": line, **s}


def _next(save, year, what):
    from Game import modes, prime_time, rivalries, show
    from Game.core import teams_info
    import Games.play_season as ps
    sched = pd.read_csv(f"Games/{year}/schedule.csv", dtype={"GameId": str})
    last, info = int(sched["Week"].max()), teams_info()
    rec = _records(year, last + 1)
    if isinstance(what, int) and what < last:
        rows, title, playoff = [(r.GameId, r.Home, r.Away, r.Type) for r in sched[sched["Week"] == what + 1].itertuples()], f"Week {what + 1}", False
    else:
        nxt = ps.next_playoff_round(year) if save.get("regular_done") else None
        if nxt is None:
            return None
        rows, title, playoff = [(gid, h, a, "Playoffs") for h, a, gid in nxt[2]], next(r[3] for r in ROUNDS if r[0] == nxt[0]), True
    slots, ctx = memories.safe(prime_time.by_game, save) or {}, memories.safe(prime_time._context, save)
    now, dead = prime_time._table(year), save.get("dead_teams") or []
    rested = set(dead)
    out = []
    for gid, h, a, kind in rows:
        slot = {} if playoff else slots.get(str(gid)) or {}
        riv = memories.safe(rivalries.brief, save, h, a)
        out.append({"home": h, "away": a, "home_rec": _rec(rec, h), "away_rec": _rec(rec, a), "prime": slot.get("label", ""), "when": f"{slot['day']}, {slot['time']}" if slot else "", "mine": save.get("team") in (h, a),
                    "stakes": show._stakes(save, gid, h, a, what + 1 if isinstance(what, int) else 0, kind, rec, info, playoff), "rival": f"{' and '.join(riv['names'])}: {riv['label'].lower()}" if riv else "",
                    "_v": (prime_time.appeal(h, a, kind, ctx, now, rested) if ctx else 0) + 0.8 * slot.get("prime", False) + 0.4 * bool(riv)})
    out.sort(key=lambda r: -r["_v"])
    top = out if playoff else out[:NEXT_GAMES] + [r for r in out[NEXT_GAMES:] if r["mine"]]
    a = top[0]
    line = (_pick([f"Lose, and you are watching this show from your couch. {a['away']} at {a['home']} is the one I would not miss.", f"From here on, everybody plays the last game of their season, except one team. Start with {a['away']} at {a['home']}."], year, title) if playoff and len(top) > 1
            else "Two weeks to wait. One game left. I will be there early, the kickers warm up first." if playoff
            else _pick([f"If you only watch one, make it {a['away']} at {a['home']}.", f"Cancel your plans for {a['away']} at {a['home']}. Tell them I said so.", f"I have {a['away']} at {a['home']} circled in red. The rest is in pencil."], year, title))
    return {"id": "next", "title": f"Next: {title}", "line": line, "games": [{k: v for k, v in r.items() if k != "_v"} for r in top], "others": 0 if playoff else len(out) - len(top), "run": bool(modes.runs_week(save))}


# ---------------------------------------------------------------- édition spéciale
def _trophies(save, year):
    import json
    path = f"Games/{year}/awards.json"
    if not os.path.exists(path):
        return None
    from FootballEngine import view2d
    with open(path, encoding="utf-8") as f:
        awards = json.load(f)
    from Game.stats import AWARDS
    out = [{"side": AWARDS.get(k, k), "coach": bool(a.get("coach_id")), "id": str(a.get("coach_id") or a["player_id"]), "name": a["name"] if a.get("coach_id") else nice(a["name"]), "pos": a["position"], "team": a["team"], "line": "", "game": "", "nick": memories.safe(_nick, str(a["player_id"])) or "" if a.get("player_id") else "", "plays": [],
            "figure": memories.safe(view2d.figure, a["team"], str(a.get("coach_id") or a["player_id"]), "S" if a.get("coach_id") else a["position"])} for k, a in awards.items() if isinstance(a, dict) and a.get("name")]
    from Game.show import _totals, season_line
    totals, y = _totals(save)
    by = {str(r["player_id"]): r for r in totals.to_dict("records")} if len(totals) and y == year else {}
    for a in out:
        a["line"] = (awards.get(a["side"]) or {}).get("line", "") if a["coach"] or a["side"] == "Super Bowl MVP" else season_line({**by[a["id"]], "position": a["pos"]}) if a["id"] in by else ""
    return {"id": "awards", "title": "The trophies", "line": "They do not give one to the kicker. I have written letters.", "players": out} if out else None


def _season_story(year):
    top = sorted((m for m in memories.load() if m["year"] == year), key=lambda m: -m["intensity"])[:MOMENTS]
    return {"id": "season", "title": f"What we will remember of {year}", "line": "Months from now you will forget the scores. You will not forget these.", "memories": [memories.view(m) for m in sorted(top, key=lambda m: m["week"])]} if top else None


# ---------------------------------------------------------------- l'émission
def _open(title, what, segs):
    ups = next((s for s in segs if s["id"] == "results"), {}).get("games") or []
    n = sum(1 for g in ups if g["upset"])
    if not isinstance(what, int):
        return {"wildcard": "Good evening. Fourteen teams had a dream on Saturday. A few of them still do.", "divisional": "Good evening. We are down to four, and none of them has slept.",
                "conference": "Good evening. Two teams left. I have ironed this jacket twice.", "super_bowl": "Good evening, and thank you for staying with us until the very end."}[what[0]]
    base = [f"Good evening, it is Tuesday, and this is what happened in {title.lower()}.", f"Good evening. {title} is over, the ice packs are out, and I have notes.", f"Good evening. Sit down, {title.lower()} was a long one."]
    return _pick(base, title, len(ups)) + (f" {_word(n)} upsets, so let us not waste time." if n >= 2 else "")


def _stamp(year):
    paths = [f"Games/{year}/{n}.csv" for n in ("season_results", *(r[2] for r in ROUNDS))] + [f"Games/{year}/awards.json", memories.PATH]
    return tuple(os.path.getmtime(p) if os.path.exists(p) else 0 for p in paths)


_CACHE = {}


def edition(save):
    """La dernière édition, prête à lire ; None s'il n'y en a pas."""
    cur = current(save) if enabled(save) else None
    if cur is None:
        return None
    key, what, title = cur
    year = int(save["year"])
    stamp = (os.getcwd(), key, save.get("team"), save.get("phase"), bool(save.get("regular_done")), _stamp(year))
    if _CACHE.get("stamp") == stamp:
        return _CACHE["data"]
    games = _games(year, what)
    if not games:
        return None
    rec = _records(year, what) if isinstance(what, int) else {}
    final = not isinstance(what, int) and what[0] == "super_bowl"
    best = _best_game(year, games, rec)
    last = int(pd.read_csv(f"Games/{year}/schedule.csv")["Week"].max())
    from Game import day_calendar
    week = what if isinstance(what, int) else last + day_calendar.PLAYOFF_OFFSETS[what[0]]
    from Game import races
    late = isinstance(what, int) and what >= races.FIRST_WEEK
    segs = [None if final else memories.safe(_results, save, year, what, games, rec, best and best[1]),
            memories.safe(_game_segment, save, year, best, "The Super Bowl" if final else "Game of the week" if isinstance(what, int) else "Game of the round") if best else None,
            memories.safe(_players, save, year, what, games, "Stars of the game" if final else "Players of the week" if isinstance(what, int) else "Players of the round"),
            memories.safe(_play, save, year, games, "Play of the game" if final else "Play of the week" if isinstance(what, int) else "Play of the round"),
            memories.safe(_trophies, save, year) if final else memories.safe(_hurt, save, year, week, last, _alive(year, what, games)),
            None if final or not late else memories.safe(_picture, save, what),
            None if final or not late else memories.safe(_races, save, what),
            memories.safe(_records_watch, save, what) if isinstance(what, int) else None,
            None if final else memories.safe(_story, save, year, week),
            memories.safe(_season_story, year) if final else memories.safe(_next, save, year, what)]
    segs = [s for s in segs if s]
    data = {"key": key, "title": title, "special": final, "year": year, "host": HOST, "open": _open(title, what, segs), "close": SIGN_OFF, "segments": segs}
    _CACHE.update(stamp=stamp, data=data)
    return data


@functools.lru_cache(maxsize=1)
def _kits():
    """Les couleurs de toutes les équipes : {équipe: {fill, trim, text}}."""
    from FootballEngine import view2d
    from Game.core import teams_info
    teams = teams_info()["Team"].tolist()
    return {a: {k: v for k, v in view2d.kit_colors(a, b)[a].items() if k in ("fill", "trim", "text")} for a, b in zip(teams, teams[1:] + teams[:1])}


def info(save):
    """La carte de la page Saison : quelle émission est à l'antenne, sans la préparer."""
    cur = current(save) if enabled(save) else None
    return {"key": cur[0], "title": cur[2], "special": not isinstance(cur[1], int) and cur[1][0] == "super_bowl", "seen": save.get("report_seen") == cur[0]} if cur else None


def view(save):
    from Game import prime_time
    d = memories.safe(edition, save)
    kits = _kits() if d else {}
    week = d and int(save.get("week") or 0)
    day = memories.safe(prime_time.date_of, save, week + 1, 1) if d and not d["special"] and save.get("phase") == "season" and not save.get("regular_done") else None
    return {"on": enabled(save), "edition": d, "kits": kits, "date": f"Tuesday, {day:%B} {day.day}" if day else "", "seen": bool(d) and save.get("report_seen") == d["key"]}


def seen(save, key):
    from Game.engine import write_save
    save["report_seen"] = str(key)
    write_save(save)
    return {"ok": True}


# ---------------------------------------------------------------- montrer une action
@functools.lru_cache(maxsize=24)
def _shown(cwd, year, gid, play_id, stamp):
    from FootballEngine import adapter, rerun, roster, view2d
    events = memories.game_events(year, gid)
    e = next((x for x in events or () if x["play_id"] == play_id), None)
    if e is None:
        raise ValueError("This play is not in the log.")
    s = e["situation"]
    home, away = list(e["score"]) if len(e.get("score") or ()) == 2 else (s["offense"], s["defense"])      # le score du journal : l'équipe à domicile d'abord (son nom est peint dans les en-buts)
    kits = view2d.with_numbers(view2d.kit_colors(home, away))
    data = adapter.load_replay(year, gid)                                 # match regardé en 2D ou en 3D : la vraie action
    play = next((p for p in data["plays"] if p["id"] == play_id), None) if data else None
    if play and play.get("trace"):
        return {"play": play, "kits": data["kits"], "real": True, "neutral": str(gid) == "SB"}
    ev = rerun.event(e)
    ev.trace = rerun.trace(e, roster.load_team(s["offense"]), roster.load_team(s["defense"]), (year, gid, play_id))
    return {"play": view2d.play_view(ev), "kits": kits, "real": False, "neutral": str(gid) == "SB"} if ev.trace else None


def show_play(save, gid, play_id):
    """L'action en 3D : sa trace si le match a été joué en 2D, sinon la même action retrouvée dans le moteur 2D."""
    year, gid = int(save["year"]), str(gid)
    if not gid.replace("_", "").isalnum():
        raise ValueError("Unknown game.")
    path = f"Games/{year}/GameLogs/{gid}_events.json"
    if not os.path.exists(path):
        raise ValueError("Unknown game.")
    out = _shown(os.getcwd(), year, gid, int(play_id), os.path.getmtime(path))
    if out is None:
        raise ValueError("The cameras missed this one.")
    return out
