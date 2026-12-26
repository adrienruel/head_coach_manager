"""
Présentation du match en 3D : les faits de l'habillage de diffusion (affiche d'avant-match, joueurs à suivre, bandeaux, rappels de souvenirs).

Lu une seule fois au coup d'envoi (/api/live_show). Tout est public : bilans, statistiques, honneurs, souvenirs (Game/memories.py) ; jamais la vraie note d'un joueur.
Aucun effet sur le match. L'affichage est dans Game/ui/js/broadcast.js. Chaque morceau qui manque (semaine 1, présaison) est simplement absent.
"""
import os

import pandas as pd

from Game import memories, personas

ROUNDS = {"WC": "Wild card", "DR": "Divisional round", "CC": "Conference championship", "SB": "The Super Bowl"}
ORD = {1: "1st", 2: "2nd", 3: "3rd"}
QB_WATCH = 24                                                  # un QB n'est à suivre que s'il est parmi les titulaires de la ligue
HISTORY = 3                                                    # saisons relues pour retrouver le dernier match entre les deux équipes


def _n(v, one, many=None):
    v = int(v)
    return f"{v:,} {one if abs(v) == 1 else many or one + 's'}"


def season_line(r):
    """Une saison en une ligne, selon le poste."""
    pos, parts = r["position"], []
    if pos == "QB":
        parts = [_n(r["pass_yds"], "yard"), f"{int(r['pass_td'])} TD", f"{int(r['int_thrown'])} INT"] if r["pass_att"] else []
    elif pos in ("K", "P"):
        parts = [f"{int(r['fgm'])} of {int(r['fga'])} field goals"] if r["fga"] else [f"{r['punt_yds'] / r['punts']:.1f} yards per punt"] if r["punts"] else []
    elif pos in ("RB", "FB") and r["rush_yds"] >= r["rec_yds"]:
        parts = [_n(r["rush_yds"], "rushing yard"), f"{int(r['rush_td'] + r['rec_td'])} TD"] if r["rush_att"] else []
    elif pos in ("WR", "TE", "RB", "FB"):
        parts = [_n(r["rec"], "catch", "catches"), _n(r["rec_yds"], "yard"), f"{int(r['rec_td'] + r['rush_td'])} TD"] if r["rec"] else []
    elif r["tackles"] or r["sacks"] or r["ints"]:
        parts = [_n(r["tackles"], "tackle")] + ([_n(r["sacks"], "sack")] if r["sacks"] else []) + ([_n(r["ints"], "interception")] if r["ints"] else [])
    return ", ".join(parts)


def _score(r):
    """Production d'une saison, pour choisir le joueur à suivre."""
    return (0.04 * r["pass_yds"] + 4 * r["pass_td"] - 2 * r["int_thrown"] + 0.1 * (r["rush_yds"] + r["rec_yds"]) + 6 * (r["rush_td"] + r["rec_td"])
            + 0.9 * r["tackles"] + 6 * r["sacks"] + 7 * r["ints"])


def _totals(save):
    """(statistiques de la saison en cours, ou de la précédente si elle n'a pas commencé ; l'année)."""
    from Game import career_stats
    from Game import stats as game_stats
    from Game.season import season_stats
    year = int(save["year"])
    try:
        t = season_stats(year)
        if t is not None and len(t):
            return game_stats.season_totals(t), year
    except (OSError, ValueError, KeyError):
        pass
    t = career_stats.season_table()
    return (t[t["year"] == year - 1], year - 1) if len(t) else (t, year)


def _honors(ids):
    """{joueur: « 2027 All-Pro »} : le plus récent honneur de chacun."""
    from Game import hall_of_fame as HOF
    g = HOF._history()
    out = {}
    if g.empty:
        return out
    g = g.assign(ap=g["rank"] <= g["position"].map(HOF.ALLPRO_SLOTS).fillna(1), pb=HOF.pro_bowl_mask(g))
    for r in g[(g["ap"] | g["pb"]) & g["player_id"].isin(ids)].sort_values(["ap", "year"]).itertuples():
        out[r.player_id] = f"{int(r.year)} {'All-Pro' if r.ap else 'Pro Bowler'}"
    for r in HOF._read(HOF.HONORS, ["year", "title", "player_id"]).sort_values("year").itertuples():
        if r.player_id in ids:
            out[r.player_id] = f"{int(r.year)} {r.title[0].upper() + r.title[1:]}"
    return out


def _standing(team, rec, info):
    """« 2nd in the NFC North »."""
    from Game.saturday import _pct
    if "Division" not in info.columns or not rec:
        return ""
    div = info.set_index("Team")["Division"]
    mates = sorted(div[div == div[team]].index, key=lambda t: -_pct(rec.get(t, (0, 0, 0))))
    mine = _pct(rec.get(team, (0, 0, 0)))
    place = 1 + sum(_pct(rec.get(t, (0, 0, 0))) > mine for t in mates)
    tied = sum(_pct(rec.get(t, (0, 0, 0))) == mine for t in mates) > 1
    return f"{'Tied for ' if tied else ''}{ORD.get(place, f'{place}th')} in the {div[team]}"


def _streak(played, team):
    n = 0
    for h, a, hs, as_ in reversed(played):
        if team not in (h, a):
            continue
        d = (hs - as_) * (1 if team == h else -1)
        if d == 0 or n and (d > 0) != (n > 0):
            break
        n += 1 if d > 0 else -1
    return n


def _season_games(year):
    path, sched = f"Games/{year}/season_results.csv", f"Games/{year}/schedule.csv"
    if not (os.path.exists(path) and os.path.exists(sched)):
        return [], []
    res, sc = pd.read_csv(path), pd.read_csv(sched)
    rows = [(r.Home, r.Away, int(r.Home_Score), int(r.Away_Score)) for r in res.itertuples()]
    return rows, sc["Week"].tolist()[:len(rows)]


def _last_meeting(year, a, b):
    for y in range(int(year), int(year) - HISTORY, -1):
        for f, name in (("super_bowl_result", "Super Bowl"), ("conference_round_results", "conference championship"), ("divisional_round_results", "divisional round"), ("wildcard_round_results", "wild card round")):
            if os.path.exists(f"Games/{y}/{f}.csv"):
                for r in pd.read_csv(f"Games/{y}/{f}.csv").itertuples():
                    if {r.Home, r.Away} == {a, b}:
                        return _result(r.Home, r.Away, int(r.Home_Score), int(r.Away_Score), f"{y} {name}")
        rows, weeks = _season_games(y)
        for (h, v, hs, vs), w in reversed(list(zip(rows, weeks))):
            if {h, v} == {a, b}:
                return _result(h, v, hs, vs, f"week {w}" + ("" if y == int(year) else f", {y}"))
    return ""


def _result(h, a, hs, as_, when):
    return f"{h if hs >= as_ else a} {max(hs, as_)}, {a if hs >= as_ else h} {min(hs, as_)} ({when})"


def _stakes(save, gid, home, away, week, kind, rec, info, playoff):
    if str(gid) == "SB":
        return "One game for the title"
    if playoff:
        return "The loser goes home"
    from Game.saturday import _pct
    dead = set(save.get("dead_teams") or [])
    if kind == "Division" and rec:
        div = info.set_index("Team")["Division"]
        best = max(_pct(rec.get(t, (0, 0, 0))) for t in div[div == div[home]].index)
        if week >= 4 and _pct(rec.get(home, (0, 0, 0))) == best and _pct(rec.get(away, (0, 0, 0))) == best:
            return f"First place in the {div[home]} on the line"
        return f"An {div[home]} game"
    if week >= memories.RACE_WEEK and not {home, away} & dead:
        return "Both teams are in the playoff race"
    if week >= memories.RACE_WEEK and len({home, away} & dead) == 1:
        return f"{away if home in dead else home} fight for the playoffs, {home if home in dead else away} play for pride"
    return ""


FAMILY_EVERY = 3                                               # la famille d'un joueur est en tribune un match sur trois


def scenes(save, live, teams, players):
    """
    Les histoires (Game/stories.py) montrées pendant ce match : deux rivaux face à face avant le coup d'envoi (sinon les deux joueurs à suivre), un joueur qui revient de blessure,
    et la personne qui compte pour l'un d'eux au premier rang.
    """
    import zlib

    from Game import stories
    home, away = live.game.home, live.game.away
    here = {str(p.id): (t.name, p) for t in (home, away) for grp in t.players.values() for p in grp}
    S = {p: d for p, d in stories.load().items() if p in here and not d.get("end")} if stories.enabled(save) else {}
    who = lambda pid: {"id": here[pid][1].id, "name": memories.nice(here[pid][1].name), "pos": here[pid][1].position, "team": here[pid][0]}      # noqa: E731
    out, year, week = {}, int(save["year"]), int(save.get("week") or 0)
    for pid, d in S.items():
        o = str(d.get("other_id") or "")
        if d.get("kind") == "rival" and o in here and here[o][0] != here[pid][0]:
            a, h = (pid, o) if here[pid][0] == away.name else (o, pid)
            out["duo"] = {"cast": [who(a), who(h)], "title": "The rivalry", "text": f"{who(a)['name']} and {who(h)['name']}, on the same field again."}
            break
    if "duo" not in out:
        a, h = (next(iter(teams[t.name]["watch"]), None) for t in (away, home))
        if a is not None and h is not None:
            out["duo"] = {"cast": [who(str(a)), who(str(h))], "title": "Players to watch", "text": ""}
    if live.preseason:
        return out
    mine = sorted(S, key=lambda p: here[p][0] != live.user)
    for pid in mine:
        c = next((c for c in reversed(S[pid]["chapters"]) if c["stage"] == "back"), None)
        if c and int(c["year"]) == year and 0 <= week - int(c["week"]) <= 1:
            out["back"] = {**who(pid), "text": c["fact"]}
            break
    loved = [p for p in mine if S[p].get("witness") and zlib.crc32(f"{year}|{live.game_id}|{p}".encode()) % FAMILY_EVERY == 0]
    if loved:
        out["family"] = {**who(loved[0]), "who": stories._short(S[loved[0]]["witness"])}
    return out


def build(save, live):
    """Tout ce que l'habillage montrera pendant ce match (`live` : LiveMatch)."""
    from Coaches import coach_legends
    from Game.core import teams_info
    from Game.saturday import _fmt, _record_table
    year, gid, home, away = int(save["year"]), str(live.game_id), live.game.home.name, live.game.away.name
    info = teams_info()
    pre, week = bool(live.preseason), live.week if isinstance(live.week, int) else 0
    rec = {} if pre else _record_table(save)
    played = [] if pre else _season_games(year)[0]
    kind = ""
    if not (pre or live.playoff) and os.path.exists(f"Games/{year}/schedule.csv"):
        sc = pd.read_csv(f"Games/{year}/schedule.csv", dtype={"GameId": str})
        kind = next(iter(sc[sc["GameId"] == gid]["Type"]), "") if "Type" in sc.columns else ""
    totals, stat_year = _totals(save)
    log = memories.load() if memories.enabled(save) else []
    people = memories.staff(save)
    teams, players = {}, {}
    by_id = {r["player_id"]: r for r in totals.to_dict("records")} if len(totals) else {}
    rank = {}
    for pos, g in (totals.assign(_s=totals.apply(_score, axis=1)).groupby("position") if len(totals) else []):
        for i, pid in enumerate(g.sort_values("_s", ascending=False)["player_id"]):
            rank[pid] = i + 1
    ids = {p.id for t in (live.game.home, live.game.away) for grp in t.players.values() for p in grp}
    honors = _honors(ids)
    told = personas.enabled(save)
    known, nicks = (personas.load(), personas.nicknames_of(ids)) if told else ({}, {})
    who = lambda pid: {"nick": nicks.get(str(pid)), "rep": next((t["label"] for t in personas.tags_of(pid, 1, known)), "")}      # réputation publique      # noqa: E731
    for t in (live.game.home, live.game.away):
        name = t.name
        for grp in t.players.values():
            for p in grp:
                line = season_line({**by_id[p.id], "position": p.position}) if p.id in by_id else ""
                mem = memories.of_person(p.id, log, keep=1)
                if line or mem or p.id in honors or p.id in nicks:
                    players[p.id] = {"name": memories.nice(p.name), "pos": p.position, "team": name, "line": line, "honor": honors.get(p.id, ""), "memory": mem[0] if mem else None, **who(p.id)}
        hc = (people.get(name) or {}).get("HC")
        mem = memories.of_person(hc["id"], log, keep=1) if hc else []
        games = [(hs, as_) if h == name else (as_, hs) for h, a, hs, as_ in played if name in (h, a)]
        n = _streak(played, name)
        qb = t.players.get("QB", [])[:1]
        stars = sorted((p for pos, grp in t.players.items() if pos not in ("QB", "OL", "K", "P", "LS", "FB") for p in grp[:4] if p.id in players and p.id in rank),
                       key=lambda p: (rank[p.id] - (6 if p.id in honors else 0) - (6 if players[p.id]["memory"] else 0)))
        teams[name] = {"record": _fmt(rec[name]) if name in rec else "", "standing": _standing(name, rec, info) if name in rec else "",
                       "streak": f"{'Won' if n > 0 else 'Lost'} {abs(n)} straight" if abs(n) >= 2 and not live.playoff else "",
                       "scored": round(sum(g[0] for g in games) / len(games), 1) if games else None, "allowed": round(sum(g[1] for g in games) / len(games), 1) if games else None,
                       "coach": {"name": personas.quoted(memories.nice(hc["name"]), (known.get(str(hc["id"])) or {}).get("nick") or coach_legends.nickname(hc["id"])) if hc else "", "memory": mem[0] if mem else None},
                       "watch": [p.id for p in (qb + stars if qb and rank.get(qb[0].id, 99) <= QB_WATCH else stars)[:2] if p.id in players]}
    chase = live.records.watch() if getattr(live, "records", None) else {}                                                 # un record ou un palier peut tomber aujourd'hui : il passe devant
    for pid, c in sorted(chase.items(), key=lambda x: x[1]["w"]):
        p = next((p for t in (live.game.home, live.game.away) for grp in t.players.values() for p in grp if str(p.id) == pid), None)
        if p is None or c["w"] < 55 and c["team"] != live.user:
            continue
        me = players.setdefault(p.id, {"name": memories.nice(p.name), "pos": p.position, "team": c["team"], "line": season_line({**by_id[p.id], "position": p.position}) if p.id in by_id else "", "honor": honors.get(p.id, ""), "memory": None, **who(p.id)})
        me["chase"] = c["text"]
        w = teams[c["team"]]["watch"]
        teams[c["team"]]["watch"] = [p.id, *[x for x in w if x != p.id]][:2]
    both = sorted((m for m in log if {m["team"], m["opponent"]} == {home, away}), key=lambda m: -m["intensity"])
    title = "Preseason" if pre else next((v for k, v in ROUNDS.items() if gid.startswith(k)), None) if live.playoff else f"Week {week}" if week else ""
    from Game import prime_time
    slot = {} if pre or live.playoff else prime_time.of_game(save, gid)
    mood = "dusk" if pre or not slot and not live.playoff else "night" if live.playoff or slot["prime"] and slot["time"] not in ("12:30 PM", "4:30 PM") else "day" if slot["time"] in ("1:00 PM", "12:30 PM", "TBD") else "dusk"
    from Game import farewell, franchise_hof, rivalries
    rival = None if pre else memories.safe(rivalries.brief, save, home, away)                                             # les deux head coachs ont un compte à régler
    fame = farewell.enabled(save) and not pre
    honor = memories.safe(franchise_hof.honored_at, save, home, live.week) if fame and not live.playoff else None         # intronisé fêté à la mi-temps
    wall = (memories.safe(franchise_hof.names_of, home) or [])[:4] if fame else []
    if wall and not honor and week and week < franchise_hof.CEREMONY_WEEK:                                              # son nom est dévoilé le jour de la cérémonie
        wall = memories.safe(franchise_hof.names_of, home, year - 1) or []
    return {"scenes": memories.safe(scenes, save, live, teams, players) or {}, "rival": rival, "honor": honor, "wall": wall[:4], "title": title or "", "prime": slot.get("label", ""), "when": f"{slot['day']}, {slot['date']}, {slot['time']}" if slot else "", "mood": mood, "year": year, "stat_year": stat_year, "stakes": "" if pre else _stakes(save, gid, home, away, week, kind, rec, info, live.playoff),
            "last": "" if pre else _last_meeting(year, home, away), "shared": memories.view(both[0]) if both else None, "teams": teams, "players": players}


def view(save, live):
    """Ne bloque jamais le match : sans faits, pas d'habillage."""
    return (memories.safe(build, save, live) if live is not None else None) or {}
