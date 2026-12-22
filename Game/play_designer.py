"""
Écran « Play designer » : le joueur part d'une formation du jeu, déplace ses cinq joueurs, choisit un jeu, retouche les tracés libres,
teste et enregistre. Les règles sont celles de FootballEngine.custom_play ; les jeux enregistrés vont dans team_settings et sont
appelables en match (live_match). Le test (play_lab) prend quelques dizaines de secondes : il tourne en tâche de fond.
"""
from dataclasses import replace
from typing import Dict, Optional

from FootballEngine import route_tree as RT
from FootballEngine.motions import MOTIONS
from FootballEngine import concepts as C, concept_eligibility as CE, custom_concept as CC, custom_formation as CF, custom_play as CP, geometry as G, play_lab as LAB
from FootballEngine import custom_run as RUN
from FootballEngine import run_blocks as BLK
from FootballEngine import team_settings as TS
from FootballEngine.playbook import FORMATIONS, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS, SNAPS, formation_allowed

RESULT: Dict = {}          # dernier test : {"team", "design", "base", "custom", "alert"}


def _label(play: str) -> str:
    return play.replace("_", " ").capitalize()


def presets(personnel: str):
    return [{"id": k, "label": f.get("set_label") or f.get("label") or k, "snap": f["snap"]} for k, f in FORMATIONS.items()
            if formation_allowed(k, personnel, "pass") or formation_allowed(k, personnel, "run")]


def view(save, personnel: str = "11", formation: str = "shotgun"):
    personnel = personnel if personnel in OFF_PERSONNEL else "11"
    ids = [p["id"] for p in presets(personnel)]
    formation = formation if formation in ids else ids[0]
    spots = [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation(formation, personnel)]
    return {"personnel": [{"id": k, "label": k} for k in OFF_PERSONNEL], "formations": presets(personnel), "formation": formation,
            "start": {"personnel": personnel, "snap": FORMATIONS[formation]["snap"], "spots": spots},
            "snaps": [{"id": k, "label": v} for k, v in SNAPS.items()],
            "families": [{"label": f, "routes": [{"id": r, "label": (f"{RT.NUMBERS[r]} · " if r in RT.NUMBERS else "") + r.replace("_", " ")} for r in names]}
                         for f, names in RT.FAMILIES.items()],
            "mods": [{"id": c, "label": c, "options": [{"id": k, "label": v} for k, v in opts.items()]} for c, opts in RT.MODS.items()],
            "motions": [{"id": m.id, "label": m.name, "kinds": list(m.kinds), "text": m.text} for m in MOTIONS.values()],
            "routes": CC.routes(),
            "concept_options": {"who": CC.WHO, "needs": CC.NEEDS, "max_roles": CC.MAX_ROLES, "max_waypoints": G.MAX_WAYPOINTS},
            "run_options": {"hole": {k: v[0] for k, v in RUN.HOLES.items()}, "scheme": RUN.SCHEMES, "pullers": RUN.PULLERS, "action": RUN.ACTIONS,
                            "carrier": RUN.CARRIERS, "jobs": RUN.JOBS, "line": BLK.LINE_SPOTS,
                            "can": {g: [j for j in BLK.TASKS if BLK.can(j, g)] for g in ("OL", "TE", "RB", "WR")},
                            "help": {j: v[2] for j, v in BLK.TASKS.items()}},
            "my_concepts": concepts_view(save),
            "field": {"width": G.FIELD_W, "mid": G.MID, "ol": [[lab, -0.5 if lab == "C" else -0.8, y] for lab, y in zip(G.OL_LABELS, G.OL_Y)], "qb": G.QB_SPOT},
            "saved": TS.get(save["team"]).get("custom_plays") or [],
            "my_formations": TS.get(save["team"]).get("custom_formations") or []}


def concepts_view(save):
    """Concepts du joueur et maîtrise moyenne de son attaque (un concept neuf part bas)."""
    from Game import playbook_learning as PL
    mine = TS.get(save["team"]).get("custom_concepts") or []
    if not mine:
        return []
    players = PL.offense_players()
    ids = list(players.loc[players["team"] == save["team"], "player_id"]) if len(players) else []
    book = PL.Book(players) if ids else None
    return [{**c, "mastery": round(sum(book.get(p, CC.concept_id(c)) for p in ids) / len(ids), 1) if ids else None} for c in mine]


def save_concept(save, body: dict):
    """Enregistre (ou remplace) un concept ; les jeux enregistrés qui le portent suivent la nouvelle version, qui doit rester montable."""
    new = CC.clean(body.get("concept"))
    settings = TS.get(save["team"])
    plays = settings.get("custom_plays") or []
    for i, p in enumerate(plays):
        if (p.get("concept") or {}).get("name") != new["name"] or p["concept"] == new:
            continue
        cp = _parse({**p, "concept": new, "changes": {}})
        built = CP.build(cp)
        if not built.legal:
            raise ValueError(f"Your play \"{p['name']}\" cannot run this new version ({built.errors[0]}). Delete that play first.")
        kept = {lab: r for lab, r in (p.get("changes") or {}).items() if lab in built.free}
        plays[i] = {"name": p["name"], **CP.to_dict(_parse({**p, "concept": new, "changes": kept}))}
    concepts = [c for c in settings.get("custom_concepts") or [] if c["name"] != new["name"]] + [new]
    TS.update(save["team"], {"custom_concepts": concepts, "custom_plays": plays or None})
    return {"my_concepts": concepts_view(save), "saved": plays}


def delete_concept(save, body: dict):
    name = body.get("name")
    used = [p["name"] for p in TS.get(save["team"]).get("custom_plays") or [] if (p.get("concept") or {}).get("name") == name]
    if used:
        raise ValueError(f"Delete the plays using this concept first: {', '.join(used)}.")
    concepts = [c for c in TS.get(save["team"]).get("custom_concepts") or [] if c["name"] != name]
    TS.update(save["team"], {"custom_concepts": concepts or None})
    return {"my_concepts": concepts_view(save)}


def _parse(design: dict) -> CP.CustomPlay:
    try:
        return CP.from_dict(design)
    except (KeyError, TypeError, ValueError) as e:
        raise ValueError(f"Invalid play design: {e}")


def _routes(built: CP.Built, cp: CP.CustomPlay):
    """Tracés à dessiner, en repère moteur relatif : (profondeur, latéral)."""
    if cp.kind == "run" and cp.concept:
        return _run_routes(built, cp)
    out = []
    for lab, (dx, dy) in built.spots.items():
        if cp.kind == "pass":
            name = built.routes.get(lab, "block")
            if name == "block":
                out.append({"label": lab, "kind": "block", "pts": [[dx + 1.5, dy]]})
                continue
            pts, settle = G.route_points(name, dx, G.MID + dy, 1 if dy > 0 else -1 if dy < 0 else 0)
            out.append({"label": lab, "kind": "route", "pts": [[x, y - G.MID] for x, y in pts], "settle": settle})
        elif lab == "RB":
            aim_y = G.run_aim(cp.play, G.MID)[0] - G.MID
            out.append({"label": lab, "kind": "run", "pts": [[-1.0, aim_y], [5.0, aim_y]]})
    return out


def _run_routes(built: CP.Built, cp: CP.CustomPlay):
    """Concept de course : le porteur vers son trou, les linemen qui tirent, la tâche de chaque joueur."""
    play = built.concept
    line = {lab: (-0.5 if lab == "C" else -0.8, y) for lab, y in zip(G.OL_LABELS, G.OL_Y)}
    carrier = "QB" if play.carrier == "QB" else next((lab for lab, (dx, _dy) in sorted(built.spots.items(), key=lambda s: s[1][0]) if dx < -2.0), None)
    out = []
    if carrier:
        start = [G.QB_SPOT[cp.snap], 0.0] if carrier == "QB" else list(built.spots[carrier])
        path = [[start[0] - 0.5, -2.0 * (1 if play.aim >= 0 else -1)]] if play.style == "counter" else []
        out.append({"label": carrier, "kind": "run", "pts": path + [[-1.5, play.aim], [5.0, play.aim]]})
    ps = 1 if play.aim >= 0 else -1
    for lab in (x for x in play.pullers if x not in play.jobs):
        out.append({"label": lab, "kind": "pull", "pts": [[-2.0, line[lab][1]], [-1.8, play.aim * 0.7], [1.0, play.aim]]})
    for lab, job in play.jobs.items():
        if lab in line:
            out.append({"label": lab, "kind": "pull" if job in BLK.PULLS else "block", "pts": _task_pts(job, line[lab][0], line[lab][1], ps, play.aim)})
            continue
        dx, dy = built.spots[lab]
        inward = -1.0 if dy > 0 else 1.0
        pts = {"lead": [[-1.0, play.aim], [3.0, play.aim]], "crack": [[dx + 2.0, dy + 3.0 * inward]], "stalk": [[dx + 5.0, dy]],
               "runoff": [[dx + 14.0, dy]], "block": [[dx + 1.5, dy]]}.get(job) or _task_pts(job, dx, dy, ps, play.aim)
        out.append({"label": lab, "kind": "route" if job in ("lead", "runoff") else "block", "pts": pts})
    return out


def _task_pts(job: str, x: float, y: float, ps: int, aim: float):
    """Schéma d'une assignation de bloc (positions relatives : profondeur, latéral ; `ps` vers le côté du jeu)."""
    paths = {
        "drive": [[x + 2.4, y]], "double": [[x + 2.0, y + 0.9 * ps]], "combo": [[x + 1.4, y + 0.9 * ps], [x + 4.0, y + 1.4 * ps]],
        "down": [[x + 1.6, y - 1.8 * ps]], "reach": [[x + 0.6, y + 1.8 * ps], [x + 1.8, y + 2.0 * ps]], "scoop": [[x + 1.2, y + 1.4 * ps], [x + 3.2, y + 2.0 * ps]],
        "climb": [[x + 1.5, y], [x + 5.0, y + 1.0 * ps]], "hinge": [[x - 1.0, y], [x - 0.4, y - 1.4 * ps]], "cut": [[x + 1.2, y]],
        "pull_kick": [[x - 1.3, y], [-1.6, y + 4.0 * ps], [0.8, y + 6.0 * ps]], "pull_lead": [[x - 1.3, y], [-1.6, aim * 0.8], [3.0, aim]],
        "pull_trap": [[x - 1.3, y], [-1.4, y + 2.6 * ps], [0.6, y + 3.6 * ps]], "kickout": [[-1.5, aim + 2.0 * ps], [0.6, aim + 3.5 * ps]],
        "wham": [[-0.8, y * 0.4], [0.8, 0.0]], "slice": [[-1.8, 0.0], [0.4, -7.0 * ps]], "arc": [[x + 0.5, y + 2.5 * ps], [x + 6.0, y + 3.5 * ps]],
        "insert": [[-1.0, aim], [4.0, aim]],
    }
    return paths.get(job, [[x + 1.5, y]])


def preview(save, body: dict):
    """Légalité de la formation, jeux possibles, et le jeu choisi (noyau, joueurs libres, tracés)."""
    design = dict(body.get("design") or {})
    cp = _parse(design)
    report = CF.validate(cp.spots, cp.personnel, cp.snap)
    out = {"errors": list(report.errors), "covered": report.covered, "plays": [], "concepts": [], "design": design, "core": {}, "free": [], "routes": [], "choices": 0,
           "mine": {}, "sides": [], "inward": {s.label: -1 if s.dy > 0.1 else 1 if s.dy < -0.1 else (-1 if cp.side == "left" else 1) for s in cp.spots}}
    if not report.legal:
        return out
    eligibility = CE.eligibility(cp.spots, cp.personnel, cp.snap)
    out["concepts"] = [{"label": c.label, "ok": eligibility[cid].eligible, "reason": eligibility[cid].reason} for cid, c in C.CONCEPTS.items()]
    rbs = OFF_PERSONNEL[cp.personnel].rb
    sides = {}
    for play in LAB.supported():
        run = play in RUN_PLAYS
        if run and (RUN_PLAYS[play].rpo or rbs < RUN_PLAYS[play].min_rb):
            continue
        family = C.PLAY_CONCEPT[play]
        found = {}
        for side in ("left", "right", "both"):
            probe = CP.CustomPlay(play, cp.personnel, cp.snap, cp.spots, side)
            n = len([o for o in eligibility[family].options if CP._fits(probe, o)])
            if n:
                found[side] = n
        if found:
            sides[play] = found
            out["plays"].append({"id": play, "label": _label(play), "kind": "run" if run else "pass", "concept": C.CONCEPTS[family].label, "sides": found})
    concept_side = cp.side if cp.side in CE.SIDES else "left"
    out["who"] = CC.players(cp.spots, cp.personnel, cp.snap, concept_side)
    for c in TS.get(save["team"]).get("custom_concepts") or []:
        found = CC.eligibility(c, cp.spots, cp.personnel, cp.snap)
        out["mine"][c["name"]] = {"ok": found.eligible, "reason": found.reason}
    if cp.concept:                                          # concept du joueur : ses côtés possibles, pas la liste des jeux du livre
        found = CC.eligibility(cp.concept, cp.spots, cp.personnel, cp.snap)
        design["play"] = cp.play
        sides[cp.play] = {o.side: 1 for o in found.options}
        if not found.eligible:
            out["errors"].append(f"{cp.concept['name']} is not possible from this formation: {found.reason}.")
            return out
    if cp.play not in sides:
        out["errors"].append(f"{_label(cp.play)} is not possible from this formation: pick a play in the list.")
        return out
    side = cp.side if cp.side in sides[cp.play] else next(iter(sides[cp.play]))
    choice = cp.choice if 0 <= cp.choice < sides[cp.play][side] else 0
    # les retouches qui ne valent plus (joueur passé dans le noyau, autre jeu) sont retirées et signalées
    free = CP.build(replace(cp, side=side, changes={}, choice=choice)).free
    kept = {lab: r for lab, r in cp.changes.items() if lab in free and cp.kind == "pass"}
    design.update(side=side, choice=choice, changes=kept)
    cp = _parse(design)
    built = CP.build(cp)
    out["sides"] = list(sides[cp.play])
    out.update(errors=built.errors, design=design, core=built.core, free=built.free if cp.kind == "pass" else [], choices=sides[cp.play][side],
               routes=_routes(built, cp) if built.legal else [], assigned=built.routes, dropped=sorted(set(body.get("design", {}).get("changes") or {}) - set(kept)))
    return out


def save_play(save, body: dict):
    name = str(body.get("name") or "").strip()[:40]
    if not name:
        raise ValueError("Give your play a name.")
    cp = _parse(body.get("design") or {})
    if cp.concept:                                          # le jeu d'un concept neuf enregistre aussi le concept : sinon il ne serait jamais travaillé
        save_concept(save, {"concept": cp.concept})
    plays = [p for p in TS.get(save["team"]).get("custom_plays") or [] if p["name"] != name]
    plays.append({"name": name, **CP.to_dict(cp)})
    TS.update(save["team"], {"custom_plays": plays})
    return {"saved": plays}


def delete_play(save, body: dict):
    plays = [p for p in TS.get(save["team"]).get("custom_plays") or [] if p["name"] != body.get("name")]
    TS.update(save["team"], {"custom_plays": plays or None})
    return {"saved": plays}


def save_formation(save, body: dict):
    d = body.get("design") or {}
    try:
        new = CP.clean_formation({"name": body.get("name") or "", **{k: d[k] for k in ("personnel", "snap", "spots")}})
    except (KeyError, TypeError) as e:
        raise ValueError(f"Invalid formation: {e}")
    forms = [f for f in TS.get(save["team"]).get("custom_formations") or [] if f["name"] != new["name"]] + [new]
    TS.update(save["team"], {"custom_formations": forms})
    return {"my_formations": forms}


def delete_formation(save, body: dict):
    forms = [f for f in TS.get(save["team"]).get("custom_formations") or [] if f["name"] != body.get("name")]
    TS.update(save["team"], {"custom_formations": forms or None})
    return {"my_formations": forms}


def saved_play(team: str, name: str) -> Optional[CP.CustomPlay]:
    for p in TS.get(team).get("custom_plays") or []:
        if p["name"] == name:
            return CP.from_dict(p)
    return None


def start_test(save, body: dict):
    from Game import engine
    cp = _parse(body.get("design") or {})
    built = CP.build(cp)
    if not built.legal:
        raise ValueError("; ".join(built.errors))
    team, design = save["team"], CP.to_dict(cp)

    def job(progress):
        progress("Running your play against prepared and unprepared defenses (about a minute)...")
        RESULT.clear()
        RESULT.update(team=team, design=design, **LAB.check(cp))

    engine.run_job("Play test", job)
    return {"started": True}


def test_result(save):
    return RESULT if RESULT.get("team") == save.get("team") else {}
