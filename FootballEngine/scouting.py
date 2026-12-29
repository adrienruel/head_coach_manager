"""
Scouting report : ce qu'une équipe a fait depuis le début de la saison, résumé en tendances.
Calcul pur sur les événements du moteur (dicts issus de PlayEvent.to_dict() / des fichiers <id>_events.json) : aucun accès au jeu.
"""
from collections import Counter, defaultdict
from typing import Dict, Iterable, List

PASS_TYPES = ("pass", "sack")
from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS as RUN_PLAYBOOK  # noqa: E402
from FootballEngine.events import caught  # noqa: E402

RUN_PLAYS = set(RUN_PLAYBOOK)
DEPTH_OF = {k: v.depth for k, v in PASS_CONCEPTS.items()}
RUN_LABEL = {"inside_left": "Inside left", "inside_center": "Inside center", "inside_right": "Inside right", "outside_left": "Left outside",
             "outside_right": "Right outside", "draw": "Draw", "counter_left": "Left counter", "counter_right": "Right counter", "qb_sneak": "QB sneak"}
COVERAGE_LABEL = {"cover_1": "Cover 1", "cover_2": "Cover 2", "cover_3": "Cover 3", "cover_4": "Cover 4", "man": "Man", "cover_6": "Cover 6", "two_man": "2-Man"}


def bucket(down: int, distance: int) -> str:
    d = "short (1-3)" if distance <= 3 else "medium (4-7)" if distance <= 7 else "long (8+)"
    return f"{down}e & {d}" if down > 1 else "1st down"


def _pct(n, total) -> float:
    return round(100.0 * n / total, 1) if total else 0.0


def _top(counter: Counter, total: int, n=5, label=None):
    return [{"name": (label or {}).get(k, k), "share": _pct(v, total), "count": v} for k, v in counter.most_common(n)]


def build_report(team: str, games: Iterable[Dict]) -> Dict:
    """games : [{week, opponent, events: [dict, ...], points_for, points_against}] (matchs déjà joués par `team`)."""
    games = list(games)
    off = [e for g in games for e in g["events"] if e["situation"]["offense"] == team and e["type"] in ("run", "pass", "sack")]
    dfn = [e for g in games for e in g["events"] if e["situation"]["defense"] == team and e["type"] in ("run", "pass", "sack")]
    rep: Dict = {"team": team, "games": len(games), "detail": "full",
                 "record": {"wins": sum(g["points_for"] > g["points_against"] for g in games), "losses": sum(g["points_for"] < g["points_against"] for g in games),
                            "points_for": sum(g["points_for"] for g in games), "points_against": sum(g["points_against"] for g in games)},
                 "results": [{"week": g["week"], "opponent": g["opponent"], "for": g["points_for"], "against": g["points_against"]} for g in games]}
    if not games:
        rep.update(offense=None, defense=None, keys=[], special=None)
        return rep
    rep["special"] = special_report(team, games)
    rep["offense"] = _offense(team, off, games)
    if any(e["defense_call"].get("coverage") for e in dfn):
        rep["defense"] = _defense(team, dfn, games)
    else:                                                # journaux de l'ancien moteur : seule l'attaque est connue
        rep["defense"], rep["detail"] = None, "basic"
    rep["keys"] = _keys(rep)
    return rep


PLAY_LABEL = {**{k: v.name for k, v in PASS_CONCEPTS.items()}, **{k: v.name for k, v in RUN_PLAYBOOK.items()}, **RUN_LABEL}
SPECIAL_MODES = {"two_minute": "hurry", "five_minute": "milk"}      # appellations : 2-minute offense (équipe qui cherche des points) / 5-minute offense (équipe qui mène)
SPECIAL_LABEL = {"two_minute": "2-minute offense", "five_minute": "5-minute offense"}
PREDICTABLE_FROM = 0.30                                              # part du jeu le plus appelé à partir de laquelle on parle d'attaque prévisible


def special_report(team: str, games: Iterable[Dict]) -> Dict:
    """
    Ce que `team` fait en 2-minute offense et en 5-minute offense (jeux marqués `clock_mode` par le moteur) : passe / course, jeux les plus appelés,
    personnel, sans huddle, et à quel point l'attaque est prévisible. C'est ce que l'adversaire voit et dont sa défense se sert.
    """
    events = [e for g in games for e in g["events"] if e["type"] in ("run", "pass", "sack") and e["situation"]["offense"] == team]
    out = {}
    for sit, mode in SPECIAL_MODES.items():
        plays = [e for e in events if (e.get("offense_call") or {}).get("clock_mode") == mode]
        n = len(plays)
        passes = [e for e in plays if e["type"] in PASS_TYPES]
        calls = Counter(e["offense_call"].get("play") for e in plays if e["offense_call"].get("play"))
        top_share = calls.most_common(1)[0][1] / n if n and calls else 0.0
        pers = Counter(e["offense_call"].get("personnel") for e in plays if e["offense_call"].get("personnel"))
        out[sit] = {"label": SPECIAL_LABEL[sit], "plays": n, "pass_pct": _pct(len(passes), n), "run_pct": _pct(n - len(passes), n),
                    "yds_per_play": round(sum(e["yards"] for e in plays) / n, 2) if n else 0.0,
                    "top_plays": _top(calls, n, 4, PLAY_LABEL), "personnel": _top(pers, n, 2),
                    "no_huddle_pct": _pct(sum(bool(e["offense_call"].get("no_huddle")) for e in plays), n),
                    "predictability": round(top_share, 2), "predictable": bool(n >= 8 and top_share >= PREDICTABLE_FROM)}
    return out


def _offense(team, plays: List[Dict], games) -> Dict:
    n = len(plays)
    passes = [e for e in plays if e["type"] in PASS_TYPES]
    runs = [e for e in plays if e["type"] == "run"]
    drops = [e for e in plays if e["type"] in PASS_TYPES or e["result"] == "scramble"]
    by_bucket = defaultdict(lambda: [0, 0])
    for e in plays:
        s = e["situation"]
        by_bucket[bucket(s["down"], s["distance"])][0 if e["type"] in PASS_TYPES else 1] += 1
    order = ["1st down", "2nd & short (1-3)", "2nd & medium (4-7)", "2nd & long (8+)", "3rd & short (1-3)", "3rd & medium (4-7)", "3rd & long (8+)"]
    situations = [{"situation": k, "plays": sum(by_bucket[k]), "pass_pct": _pct(by_bucket[k][0], sum(by_bucket[k]))} for k in order if sum(by_bucket[k])]
    pers = defaultdict(lambda: {"n": 0, "yds": 0, "pass": 0})
    for e in plays:
        p = pers[e["offense_call"].get("personnel", "?")]
        p["n"] += 1
        p["yds"] += e["yards"]
        p["pass"] += e["type"] in PASS_TYPES
    personnel = [{"personnel": k, "share": _pct(v["n"], n), "yds_per_play": round(v["yds"] / v["n"], 2), "pass_pct": _pct(v["pass"], v["n"])}
                 for k, v in sorted(pers.items(), key=lambda kv: -kv[1]["n"])]
    run_plays = Counter(e["offense_call"]["play"] for e in runs if e["offense_call"].get("play") in RUN_PLAYS)
    gaps = Counter(RUN_PLAYBOOK[k].gap for k, v in run_plays.items() for _ in range(v))
    depth = Counter(DEPTH_OF.get(e["offense_call"].get("play"), "short") for e in passes if e["type"] == "pass")
    concepts = Counter(e["offense_call"]["play"] for e in passes if e["type"] == "pass")
    tags = Counter(e["offense_call"].get("tag") or "none" for e in passes if e["type"] == "pass")
    att = [e for e in passes if e["type"] == "pass" and e["result"] != "throwaway"]
    red = [e for e in plays if e["situation"]["yard_line"] >= 80]
    fourth = [e for g in games for e in g["events"] if e["situation"]["offense"] == team and e["situation"]["down"] == 4
              and e["type"] in ("run", "pass", "sack", "punt", "field_goal")]
    by4 = Counter("go" if e["type"] in ("run", "pass", "sack") else "fg" if e["type"] == "field_goal" else "punt" for e in fourth)
    pressured = sum("pressure" in e["flags"] for e in passes)
    beaten = Counter()                                   # bloqueurs battus (pire duel du jeu) sur les passes sous pression
    for e in passes:
        duels = (e.get("matchups") or {}).get("duels") or []
        if "pressure" in e["flags"] and duels and duels[0].get("offense"):
            beaten[duels[0]["offense"]] += 1
    qb = Counter(e["players"]["qb"]["name"] for e in passes if e["players"].get("qb"))
    receivers: Dict[str, int] = defaultdict(int)
    rushers: Dict[str, int] = defaultdict(int)
    for e in passes:
        if caught(e) and e["players"].get("target"):
            receivers[e["players"]["target"]["name"]] += e["yards"]
    for e in runs:
        if e["players"].get("carrier") and e["result"] != "scramble":
            rushers[e["players"]["carrier"]["name"]] += e["yards"]
    return {
        "plays": n, "plays_per_game": round(n / max(1, len(games)), 1), "pass_pct": _pct(len(passes), n), "run_pct": _pct(len(runs), n),
        "yds_per_play": round(sum(e["yards"] for e in plays) / max(1, n), 2),
        "ypc": round(sum(e["yards"] for e in runs) / max(1, len(runs)), 2),
        "yds_per_att": round(sum(e["yards"] for e in att) / max(1, len(att)), 2),
        "comp_pct": _pct(sum(caught(e) for e in att), len(att)), "int_pct": _pct(sum(e["result"] == "interception" for e in att), len(att)),
        "sack_pct": _pct(sum(e["type"] == "sack" for e in passes), len(passes)), "pressure_pct": _pct(pressured, len(passes)),
        "turnovers_per_game": round(sum(e["turnover"] and "turnover_on_downs" not in e["flags"] for e in plays) / max(1, len(games)), 2),
        "by_situation": situations, "personnel": personnel,
        "run_gaps": _top(gaps, sum(gaps.values()), 2), "run_plays": _top(run_plays, sum(run_plays.values()), 5, RUN_LABEL),
        "pass_depth": _top(depth, sum(depth.values()), 3), "pass_concepts": _top(concepts, sum(concepts.values()), 5),
        "tags": _top(tags, sum(tags.values()), 6), "red_zone": {"plays": len(red), "pass_pct": _pct(sum(e["type"] in PASS_TYPES for e in red), len(red))},
        "fourth_down": {"situations": len(fourth), **{k: _pct(v, len(fourth)) for k, v in by4.items()}},
        "weak_blockers": [{"name": k, "times": v} for k, v in beaten.most_common(3)],
        "passer": qb.most_common(1)[0][0] if qb else None,
        "top_rushers": sorted(({"name": k, "yards": v} for k, v in rushers.items()), key=lambda d: -d["yards"])[:3],
        "top_receivers": sorted(({"name": k, "yards": v} for k, v in receivers.items()), key=lambda d: -d["yards"])[:3],
    }


def _defense(team, plays: List[Dict], games) -> Dict:
    n = len(plays)
    passes = [e for e in plays if e["type"] in PASS_TYPES]
    cov = Counter(e["defense_call"].get("coverage") for e in plays if e["defense_call"].get("coverage"))
    cov_pass = defaultdict(lambda: {"n": 0, "yds": 0})
    for e in passes:
        c = cov_pass[e["defense_call"].get("coverage")]
        c["n"] += 1
        c["yds"] += e["yards"]
    blitzes = [e for e in plays if e["defense_call"].get("blitz", "none") != "none"]
    kinds = Counter(e["defense_call"]["blitz"] for e in blitzes)
    third = [e for e in plays if e["situation"]["down"] == 3]
    pers = Counter(e["defense_call"].get("personnel") for e in plays)
    vs_pers: Dict[str, Counter] = defaultdict(Counter)
    for e in plays:
        vs_pers[e["offense_call"].get("personnel", "?")][e["defense_call"].get("personnel")] += 1
    tag1 = Counter((e["defense_call"].get("tags") or [None])[0] or "none" for e in plays)
    tag2 = Counter((e["defense_call"].get("tags") or [None, None])[1] or "none" for e in plays if (e["defense_call"].get("tags") or [None])[0])
    man = sum(v for k, v in cov.items() if k in ("man", "cover_1", "two_man"))
    per = defaultdict(lambda: {"targets": 0, "yards": 0, "ints": 0, "position": ""})        # défenseurs ciblés
    sackers = Counter()
    for e in passes:
        d = (e.get("players") or {}).get("defender")
        if not d:
            continue
        if e["type"] == "sack":
            sackers[d["name"]] += 1
        elif caught(e) or e["result"] in ("incomplete", "interception"):
            row = per[d["name"]]
            row["targets"] += 1
            row["position"] = d["position"]
            row["yards"] += e["yards"] if caught(e) else 0
            row["ints"] += e["result"] == "interception"
    rated = [{"name": k, "position": v["position"], "targets": v["targets"], "yards_per_target": round(v["yards"] / v["targets"], 1), "ints": v["ints"]}
             for k, v in per.items() if v["targets"] >= 5]
    press = [e for e in plays if e["defense_call"].get("press")]
    return {
        "weak_links": sorted(rated, key=lambda r: -r["yards_per_target"])[:3], "strong_links": sorted(rated, key=lambda r: r["yards_per_target"])[:3],
        "sack_leaders": [{"name": k, "sacks": v} for k, v in sackers.most_common(3)], "press_pct": _pct(len(press), n),
        "plays": n, "man_pct": _pct(man, n), "zone_pct": _pct(n - man, n),
        "coverages": [{"name": COVERAGE_LABEL.get(k, k), "id": k, "share": _pct(v, n), "yds_per_att_allowed": round(cov_pass[k]["yds"] / max(1, cov_pass[k]["n"]), 2)} for k, v in cov.most_common()],
        "blitz_pct": _pct(len(blitzes), n), "blitz_third_pct": _pct(sum(e["defense_call"].get("blitz", "none") != "none" for e in third), len(third)),
        "blitz_kinds": _top(kinds, sum(kinds.values()), 4), "personnel": _top(pers, n, 4),
        "personnel_vs": [{"offense": k, "defense": _top(v, sum(v.values()), 2)} for k, v in sorted(vs_pers.items(), key=lambda kv: -sum(kv[1].values()))[:4]],
        "tags": {"first": _top(tag1, n, 3), "second": _top(tag2, sum(tag2.values()), 4)},
        "yds_per_play_allowed": round(sum(e["yards"] for e in plays) / max(1, n), 2),
        "ypc_allowed": round(sum(e["yards"] for e in plays if e["type"] == "run") / max(1, sum(e["type"] == "run" for e in plays)), 2),
        "sack_pct": _pct(sum(e["type"] == "sack" for e in plays), len(passes)),
        "pressure_pct": _pct(sum("pressure" in e["flags"] for e in passes), len(passes)),
        "takeaways_per_game": round(sum(e["turnover"] and "turnover_on_downs" not in e["flags"] for e in plays) / max(1, len(games)), 2),
    }


DISTANCES = {"short": (0, 3), "medium": (4, 7), "long": (8, 99)}
POSITION_STARTERS = {"QB": 1, "RB": 1, "WR": 3, "TE": 1, "OL": 5, "DL": 4, "LB": 3, "CB": 3, "S": 2, "K": 1, "P": 1}


def _matches(e, down=None, distance=None, personnel=None) -> bool:
    s = e["situation"]
    if down and s["down"] != int(down):
        return False
    if distance in DISTANCES and not DISTANCES[distance][0] <= s["distance"] <= DISTANCES[distance][1]:
        return False
    return not personnel or e["offense_call"].get("personnel") == personnel


def situational(team: str, games: Iterable[Dict], down=None, distance=None, personnel=None) -> Dict:
    """
    Tendances de `team` filtrées par down / distance (short, medium, long) / personnel offensif (ex. « 11 »).
    Attaque : passe / course, trous, concepts. Défense : couvertures et blitz contre ce même type de situation.
    """
    games = list(games)
    every = [e for g in games for e in g["events"] if e["type"] in ("run", "pass", "sack")]
    off = [e for e in every if e["situation"]["offense"] == team and _matches(e, down, distance, personnel)]
    dfn = [e for e in every if e["situation"]["defense"] == team and _matches(e, down, distance, personnel)]
    n = len(off)
    passes = [e for e in off if e["type"] in PASS_TYPES]
    runs = [e for e in off if e["type"] == "run"]
    run_plays = Counter(e["offense_call"]["play"] for e in runs if e["offense_call"].get("play") in RUN_PLAYS)
    gaps = Counter(RUN_PLAYBOOK[k].gap for k, v in run_plays.items() for _ in range(v))
    dirs = Counter("left" if k.endswith("left") else "right" if k.endswith("right") else "middle" for k, v in run_plays.items() for _ in range(v))
    pass_plays = [e for e in passes if e["type"] == "pass"]
    depth = Counter(DEPTH_OF.get(e["offense_call"].get("play"), "short") for e in pass_plays)
    concepts = Counter(e["offense_call"]["play"] for e in pass_plays)
    all_pers = Counter(e["offense_call"].get("personnel") for e in every if e["situation"]["offense"] == team and e["offense_call"].get("personnel"))
    cov = Counter(e["defense_call"].get("coverage") for e in dfn if e["defense_call"].get("coverage"))
    blitz = sum(e["defense_call"].get("blitz", "none") != "none" for e in dfn)
    return {"filter": {"down": int(down) if down else None, "distance": distance if distance in DISTANCES else None, "personnel": personnel or None},
            "plays": n, "pass_pct": _pct(len(passes), n), "run_pct": _pct(len(runs), n),
            "yds_per_play": round(sum(e["yards"] for e in off) / max(1, n), 2),
            "run_gaps": _top(gaps, sum(gaps.values()), 2), "run_direction": _top(dirs, sum(dirs.values()), 3),
            "run_plays": _top(run_plays, sum(run_plays.values()), 4, RUN_LABEL), "pass_depth": _top(depth, sum(depth.values()), 3),
            "pass_concepts": _top(concepts, sum(concepts.values()), 4),
            "defense": {"plays": len(dfn), "coverages": _top(cov, sum(cov.values()), 3, COVERAGE_LABEL), "blitz_pct": _pct(blitz, len(dfn))},
            "personnel_options": [k for k, _ in all_pers.most_common()]}


def key_players(rows: List[Dict]) -> Dict:
    """
    rows : joueurs de l'équipe [{name, position, grade}] (note réelle). Renvoie les meilleurs joueurs et les titulaires les plus faibles
    (titulaires = les mieux notés de chaque poste, selon POSITION_STARTERS).
    """
    starters: List[Dict] = []
    for pos, count in POSITION_STARTERS.items():
        starters += sorted((r for r in rows if r["position"] == pos), key=lambda r: -r["grade"])[:count]
    pick = lambda r: {"name": r["name"], "position": r["position"], "grade": round(float(r["grade"]), 1)}
    return {"best": [pick(r) for r in sorted(rows, key=lambda r: -r["grade"])[:6]],
            "weakest": [pick(r) for r in sorted(starters, key=lambda r: r["grade"])[:6] if r["position"] not in ("K", "P", "LS")]}


def discipline_keys(sheet) -> List[str]:
    """Ce que valent les lectures de cette défense, pour choisir ses options et ses feintes : ailiers (contain), linebackers (faux pas), tackles (trap). `sheet` : roster.TeamSheet."""
    from FootballEngine import plays2d, resolve
    out: List[str] = []
    by = lambda pos, n: sorted(sheet.players.get(pos, []), key=lambda p: -p.grade if hasattr(p, "grade") else 0)[:n]      # noqa: E731
    line, backers = by("DL", 4), by("LB", 3)
    if line:
        rated = sorted(((resolve.crash_chance(p["awareness"]), p) for p in line), key=lambda x: x[0])
        calm, wild = rated[0], rated[-1]
        if wild[0] >= 0.48:
            out.append(f"Options: {wild[1].name} crashes on the back {100 * wild[0]:.0f}% of the time when he is the man read, the QB can keep.")
        if calm[0] <= 0.30:
            out.append(f"Options: {calm[1].name} stays home and holds contain ({100 * (1 - calm[0]):.0f}% of the time), expect to hand it off.")
        smell = sum(plays2d.smells_trap(p["awareness"]) for p in line) / len(line)
        if smell >= 0.38:
            out.append("Traps and whams: their linemen recognize them often.")
    if backers:
        aw = sum(p["awareness"] for p in backers) / len(backers)
        if aw <= 74:
            out.append("Their linebackers bite on misdirection: counters, draws and QB keeps gain time.")
        elif aw >= 88:
            out.append("Their linebackers read misdirection quickly: counters and draws surprise them less.")
    return out


def _keys(rep) -> List[str]:
    """Points clés en une phrase chacun, pour le plan de match."""
    keys: List[str] = []
    for s in (rep.get("special") or {}).values():
        if s["plays"] >= 8:
            top = s["top_plays"][0] if s["top_plays"] else None
            keys.append(f"{s['label']}: {rep['team']} passes {s['pass_pct']:.0f}% of the time"
                        + (f" and calls {top['name']} on {top['share']:.0f}% of the snaps: predictable." if s["predictable"] and top else "."))
    o, d = rep["offense"], rep["defense"]
    team = rep["team"]
    if o["plays"] >= 30:
        keys.append(f"{team} passes {o['pass_pct']:.0f}% of the time ({o['yds_per_att']:.1f} yds/pass, {o['ypc']:.1f} yds/run).")
        third_long = next((s for s in o["by_situation"] if s["situation"] == "3rd & long (8+)"), None)
        if third_long and third_long["plays"] >= 6:
            keys.append(f"On 3rd & long, pass to {third_long['pass_pct']:.0f} % of times.")
        short = [s for s in o["by_situation"] if "court" in s["situation"] and s["plays"] >= 5]
        if short:
            avg = sum(s["pass_pct"] * s["plays"] for s in short) / sum(s["plays"] for s in short)
            keys.append(f"Short situations: {100 - avg:.0f} % rushing.")
        if o["personnel"]:
            top = o["personnel"][0]
            keys.append(f"Most used staff: {top['personnel']} ({top['share']:.0f} %, {top['pass_pct']:.0f} % passing).")
        if o["pass_depth"]:
            deep = next((x for x in o["pass_depth"] if x["name"] == "deep"), None)
            if deep and deep["share"] >= 18:
                keys.append(f"Play deep ({deep['share']:.0f} % of passes).")
        if o["sack_pct"] >= 8:
            keys.append(f"Fragile protection: {o['sack_pct']:.1f} % of sacks.")
    if d and d["plays"] >= 30 and d["coverages"]:
        top = d["coverages"][0]
        keys.append(f"Favorite coverage: {top['name']} ({top['share']:.0f} %) ; {d['man_pct']:.0f} % of man, {d['zone_pct']:.0f} % of zone.")
        keys.append(f"Blitz {d['blitz_pct']:.0f} % of time ({d['blitz_third_pct']:.0f} % on 3rd down).")
        weak = max((c for c in d["coverages"] if c["share"] >= 8), key=lambda c: c["yds_per_att_allowed"], default=None)
        if weak:
            keys.append(f"Most vulnerable at {weak['name']} ({weak['yds_per_att_allowed']:.1f} yds/pass yards allowed).")
    return keys
