"""
Tendances de la saison, équipe par équipe : ce que chaque équipe a fait (attaque par situation, couvertures, blitz). Le fichier
Games/<année>/tendencies.json est mis à jour après chaque semaine ; le moteur s'en sert comme scouting préalable (Game(history=...)).
"""
import json
import os


def path(year):
    return f"Games/{year}/tendencies.json"


def bucket(down: int, distance: int) -> str:
    d = "short" if distance <= 3 else "medium" if distance <= 7 else "long"
    return f"{down}-{d}"


def _habits(e, off, dfn):
    """Habitudes plus fines (profondeur des passes, côté des courses, sacks, yards par course) : le scouting des plans de match IA."""
    from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS
    play = (e.get("offense_call") or {}).get("play")
    om, dm = off.setdefault("misc", {}), dfn.setdefault("misc", {})
    if e["type"] == "sack":
        om["sacks"] = om.get("sacks", 0) + 1
    elif e["type"] == "pass" and play in PASS_CONCEPTS:
        d = off.setdefault("depth", {})
        d[PASS_CONCEPTS[play].depth] = d.get(PASS_CONCEPTS[play].depth, 0) + 1
    elif e["type"] == "run" and play in RUN_PLAYS:
        g = off.setdefault("gap", {})
        g[RUN_PLAYS[play].gap] = g.get(RUN_PLAYS[play].gap, 0) + 1
        om["runs"], om["run_yds"] = om.get("runs", 0) + 1, om.get("run_yds", 0) + int(e.get("yards") or 0)
        dm["runs_ag"], dm["run_yds_ag"] = dm.get("runs_ag", 0) + 1, dm.get("run_yds_ag", 0) + int(e.get("yards") or 0)


def from_events(events, into=None):
    """Ajoute les compteurs des événements d'un match (dicts) à `into` {équipe: {off, cov, blitz}}."""
    out = into if into is not None else {}
    for e in events:
        if e["type"] not in ("run", "pass", "sack"):
            continue
        s = e["situation"]
        off, dfn = out.setdefault(s["offense"], {"off": {}, "cov": {}, "blitz": {}}), out.setdefault(s["defense"], {"off": {}, "cov": {}, "blitz": {}})
        _habits(e, off, dfn)
        oc = e.get("offense_call") or {}
        if oc.get("look") and oc.get("look_play"):                            # le carnet : procédure -> jeux vus
            seen = off.setdefault("looks", {}).setdefault(oc["look"], {})
            seen[oc["look_play"]] = seen.get(oc["look_play"], 0) + 1
        mode = (e.get("offense_call") or {}).get("clock_mode")
        if mode:                                                               # 2-minute offense (« hurry ») / 5-minute offense (« milk ») : scouting à part
            sp = off.setdefault("special", {}).setdefault("two_minute" if mode == "hurry" else "five_minute", {})
            play = (e.get("offense_call") or {}).get("play")
            for k in (("pass" if e["type"] in ("pass", "sack") else "run"), f"play:{play}", f"pers:{(e.get('offense_call') or {}).get('personnel')}"):
                sp[k] = sp.get(k, 0) + 1
        kind = "pass" if e["type"] in ("pass", "sack") or e.get("result") == "scramble" else "run"
        key = f"{bucket(s['down'], s['distance'])}|{kind}"
        off["off"][key] = off["off"].get(key, 0) + 1
        call = e.get("defense_call") or {}
        if call.get("coverage"):
            from FootballEngine.playbook import COVERAGES
            fam = COVERAGES[call["coverage"]].family
            for k in (fam, call["coverage"]):
                dfn["cov"][k] = dfn["cov"].get(k, 0) + 1
            bk = f"{s['down']}|{int(call.get('blitz', 'none') != 'none')}"
            dfn["blitz"][bk] = dfn["blitz"].get(bk, 0) + 1
    return out


def load(year):
    """Tendances de la saison ; le carnet des procédures garde aussi la saison d'avant, à moitié poids."""
    data = _read(year)
    if isinstance(year, int):
        for team, d in _read(year - 1).items():
            for look, plays in (d.get("looks") or {}).items():
                mine = data.setdefault(team, {"off": {}, "cov": {}, "blitz": {}})
                seen = mine.setdefault("looks", {}).setdefault(look, {})
                for entry, n in plays.items():
                    if n // 2:
                        seen[entry] = seen.get(entry, 0) + n // 2
    return _with_film(data)


def _with_film(data):
    """Ajoute à chaque équipe le film de ses deux coordinateurs (FootballEngine/film.py)."""
    from FootballEngine import film, roster
    cards = film.load()
    if cards:
        for team, table in roster.coach_table().items():
            mine = {side: film.card(side, table.get(role), cards) for side, role in (("off", "OC"), ("def", "DC"))}
            if any(mine.values()):
                data.setdefault(team, {"off": {}, "cov": {}, "blitz": {}})["film"] = mine
    return data


def _read(year):
    p = path(year)
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def update(year, game_ids):
    """Ajoute les matchs `game_ids` (leurs fichiers d'événements) aux tendances de la saison. Retourne le nombre de matchs lus."""
    from FootballEngine import gamelog
    data, films = _read(year), []
    n = 0
    for gid in game_ids:
        p = f"Games/{year}/GameLogs/{gid}_events.json"
        events = gamelog.events(p)
        if events is None:
            continue
        from_events(events, data)
        films.append(events)
        n += 1
    if n:
        from FootballEngine import film, roster
        film.update(films, roster.coach_table())
        os.makedirs(os.path.dirname(path(year)), exist_ok=True)
        tmp = path(year) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(json.dumps(data))
        os.replace(tmp, path(year))
    return n
