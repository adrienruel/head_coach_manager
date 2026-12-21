"""
Écran « Play designer » : le joueur part d'une formation du jeu, déplace ses cinq joueurs, choisit un jeu, retouche les tracés libres,
teste et enregistre. Les règles sont celles de FootballEngine.custom_play ; les jeux enregistrés vont dans team_settings et sont
appelables en match (live_match). Le test (play_lab) prend quelques dizaines de secondes : il tourne en tâche de fond.
"""
from typing import Dict, Optional

from FootballEngine import concepts as C, concept_eligibility as CE, custom_formation as CF, custom_play as CP, geometry as G, play_lab as LAB, plays2d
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
            "routes": [r for r in G.ROUTES if r not in plays2d.SCREEN_ROUTES],
            "field": {"width": G.FIELD_W, "mid": G.MID, "ol": [[lab, -0.5 if lab == "C" else -0.8, y] for lab, y in zip(G.OL_LABELS, G.OL_Y)], "qb": G.QB_SPOT},
            "saved": TS.get(save["team"]).get("custom_plays") or [],
            "my_formations": TS.get(save["team"]).get("custom_formations") or []}


def _parse(design: dict) -> CP.CustomPlay:
    try:
        return CP.from_dict(design)
    except (KeyError, TypeError, ValueError) as e:
        raise ValueError(f"Invalid play design: {e}")


def _routes(built: CP.Built, cp: CP.CustomPlay):
    """Tracés à dessiner, en repère moteur relatif : (profondeur, latéral)."""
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


def preview(save, body: dict):
    """Légalité de la formation, jeux possibles, et le jeu choisi (noyau, joueurs libres, tracés)."""
    design = dict(body.get("design") or {})
    cp = _parse(design)
    report = CF.validate(cp.spots, cp.personnel, cp.snap)
    out = {"errors": list(report.errors), "covered": report.covered, "plays": [], "concepts": [], "design": design, "core": {}, "free": [], "routes": [], "choices": 0}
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
    if cp.play not in sides:
        out["errors"].append(f"{_label(cp.play)} is not possible from this formation: pick a play in the list.")
        return out
    side = cp.side if cp.side in sides[cp.play] else next(iter(sides[cp.play]))
    choice = cp.choice if 0 <= cp.choice < sides[cp.play][side] else 0
    # les retouches qui ne valent plus (joueur passé dans le noyau, autre jeu) sont retirées et signalées
    free = CP.build(CP.CustomPlay(cp.play, cp.personnel, cp.snap, cp.spots, side, {}, choice)).free
    kept = {lab: r for lab, r in cp.changes.items() if lab in free and cp.kind == "pass"}
    design.update(side=side, choice=choice, changes=kept)
    cp = _parse(design)
    built = CP.build(cp)
    out.update(errors=built.errors, design=design, core=built.core, free=built.free if cp.kind == "pass" else [], choices=sides[cp.play][side],
               routes=_routes(built, cp) if built.legal else [], assigned=built.routes, dropped=sorted(set(body.get("design", {}).get("changes") or {}) - set(kept)))
    return out


def save_play(save, body: dict):
    name = str(body.get("name") or "").strip()[:40]
    if not name:
        raise ValueError("Give your play a name.")
    cp = _parse(body.get("design") or {})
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
