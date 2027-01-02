"""
Écran « Play designer » : le joueur part d'une formation du jeu, déplace ses cinq joueurs, choisit un jeu, retouche les tracés libres,
teste et enregistre. Les règles sont celles de FootballEngine.custom_play ; les jeux enregistrés vont dans team_settings et sont
appelables en match (live_match). Le test (play_lab) prend quelques dizaines de secondes : il tourne en tâche de fond.
"""
from dataclasses import replace
from types import SimpleNamespace
from typing import Dict, Optional

from FootballEngine import motions as MO, shifts as SH
from FootballEngine import block_rules as BR, run_look as LOOK, run_schemes as RSC
from FootballEngine import concepts as C, concept_eligibility as CE, custom_concept as CC, custom_formation as CF, custom_play as CP, geometry as G, play_lab as LAB, protections as PROT
from FootballEngine import custom_run as RUN, pass_reads as PR, plays2d
from FootballEngine import team_settings as TS
from FootballEngine.playbook import FORMATIONS, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS, SNAPS, STANDARD_PERSONNEL, formation_allowed
from Game import route_glossary as GL

LABEL_SNAPS = 300           # actions jouées pour étiqueter un jeu (la moitié par défense) : une dizaine de secondes
RESULT: Dict = {}          # dernier test : {"team", "design", "base", "custom", "alert"}


def _label(play: str) -> str:
    return play.replace("_", " ").capitalize()


def presets(personnel: str):
    return [{"id": k, "label": f.get("set_label") or f.get("label") or k, "snap": f["snap"]} for k, f in FORMATIONS.items()
            if formation_allowed(k, personnel, "pass") or formation_allowed(k, personnel, "run")]


def _book_runs() -> list:
    """Les courses du livre comme points de départ : le même jeu, écrit avec les réglages de l'éditeur."""
    out = []
    for base in RUN.BOOK:
        pid = base if base in RUN_PLAYS else f"{base}_left"
        personnel, formation, concept = RUN.book_concept(pid)
        out.append({"id": base, "label": _label(base).replace("Rpo", "RPO").replace("Qb", "QB").replace("Gt ", "GT "), "personnel": personnel, "formation": formation, "concept": concept})
    return sorted(out, key=lambda b: b["label"])


def view(save, personnel: str = "11", formation: str = "shotgun"):
    personnel = personnel if personnel in STANDARD_PERSONNEL else "11"
    ids = [p["id"] for p in presets(personnel)]
    formation = formation if formation in ids else ids[0]
    spots = [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation(formation, personnel)]
    return {"personnel": [{"id": k, "label": k} for k in STANDARD_PERSONNEL], "formations": presets(personnel), "formation": formation,
            "start": {"personnel": personnel, "snap": FORMATIONS[formation]["snap"], "spots": spots},
            "snaps": [{"id": k, "label": v} for k, v in SNAPS.items()],
            "motions": [{"id": m.id, "label": m.name, "kinds": list(m.kinds), "text": m.text} for m in MO.MOTIONS.values()],
            "routes": CC.routes(), "glossary": GL.view(),
            "concept_options": {"who": CC.WHO, "needs": CC.NEEDS, "max_roles": CC.MAX_ROLES, "max_waypoints": G.MAX_WAYPOINTS,
                                "protections": {"auto": {"label": "Automatic", "note": "The protection the engine gives the concept's depth.", "rollout": False, "fake": False},
                                                **{k: {"label": v[0], "note": v[1], "rollout": v[2], "fake": v[3]} for k, v in PROT.SCHEMES.items()},
                                                PROT.CUSTOM: {"label": "Custom…", "note": "Build your own: how the line protects, what the back and the tight end do.", "rollout": False, "fake": False}},
                                "custom_protection": {"line": {k: v[1] for k, v in PROT.LINES.items()}, "back": PROT.STAYS, "te": PROT.STAYS, "default": PROT.custom("slide_left")}},
            "run_options": {"hole": {k: v[0] for k, v in RUN.HOLES.items()}, "scheme": RUN.SCHEMES, "pullers": RUN.PULLERS, "action": RUN.ACTIONS,
                            "carrier": RUN.CARRIERS, "give": RUN.GIVES, "give_why": RUN.GIVE_WHY, "backs": list(RUN.BACKS), "jobs": RUN.JOBS, "job_why": RUN.JOB_WHY, "who": {**CC.WHO, **RUN.LINE}, "line": list(RUN.LINE), "line_jobs": list(RUN.LINE_JOBS), "ruled": RUN.RULED, "rules": BR.RULES, "why": BR.WHY, "read": RUN.READS, "notes": RUN.NOTES, "opt": RUN.OPTIONS, "opt_why": RUN.OPTION_WHY, "rpo": RUN.RPOS, "wide_opts": [k for k, o in RSC.OPTIONS.items() if o.sweep or o.pitch],
                            "wide_holes": [k for k, h in RUN.HOLES.items() if h[1] == "outside"], "book": _book_runs()},
            "my_concepts": concepts_view(save),
            "field": {"width": G.FIELD_W, "mid": G.MID, "ol": [[lab, -0.5 if lab == "C" else -0.8, y] for lab, y in zip(G.OL_LABELS, G.OL_Y)], "qb": G.QB_SPOT},
            "saved": TS.get(save["team"]).get("custom_plays") or [],
            "my_formations": TS.get(save["team"]).get("custom_formations") or [], "my_procedures": procedures_view(save), "max_motion": MO.MAX_POINTS,
            "shift_rules": [{"id": SH.RULE + k, "label": v[0], "text": v[1]} for k, v in SH.RULES.items()], "shift_starts": [{"id": SH.FROM + k, "label": v[0], "text": v[1]} for k, v in SH.STARTS.items()],
            "shift_targets": SH.targets(personnel, TS.get(save["team"]).get("custom_formations") or [])}


def _same_procedure(a: dict, b: dict) -> bool:
    """Un jeu sort-il de cette procédure ? (mêmes places, même shift, même motion)"""
    key = lambda d: (d["personnel"], d["snap"], sorted((s[0], round(s[2], 1), round(s[3], 1)) for s in d["spots"]),      # noqa: E731
                     sorted((k, round(v[0], 1), round(v[1], 1)) for k, v in (d.get("shift") or {}).items()), d.get("motion") or "")
    return key(a) == key(b)


def procedures_view(save) -> list:
    """Procédures enregistrées : les jeux qui en sortent, et ce qu'une défense qui a vu le film de la saison en attend (FootballEngine/looks.py)."""
    from FootballEngine import looks as LK, season_tendencies as ST
    cfg = TS.get(save["team"])
    mine = cfg.get("custom_procedures") or []
    if not mine:
        return []
    film = ((ST.load(save["year"]) if save.get("year") else {}).get(save["team"]) or {}).get("looks") or {}
    out, own = [], cfg.get("custom_formations") or []
    for p in mine:
        cp = CP.from_dict({**p, "play": "deep", "side": "both", "anchor": "snap"})
        look = LK.key(LK.formation_id(cp.snap, cp), cp.motion)
        read = LK.labelled(LK.burned({look: film[look]}), save["team"]) if look in film else []
        out.append({**p, "shift_name": SH.full_name(p.get("shift_call") or "", _formation_name(cp.spots, cp.snap, own), _formation_name(cp.aligned, cp.snap, own)), "plays": [x["name"] for x in cfg.get("custom_plays") or [] if not x.get("converted") and _same_procedure(x, p)], "seen": sum(film.get(look, {}).values()),
                    "expected": read[0]["play_label"] if read else None})
    return out


def save_procedure(save, body: dict):
    d = body.get("design") or {}
    new = CP.clean_procedure({"name": body.get("name"), **{k: d.get(k) for k in ("personnel", "snap", "spots", "shift", "shift_call", "motion")}})
    procs = [p for p in TS.get(save["team"]).get("custom_procedures") or [] if p["name"] != new["name"]] + [new]
    TS.update(save["team"], {"custom_procedures": procs})
    return {"my_procedures": procedures_view(save)}


def delete_procedure(save, body: dict):
    """Les jeux déjà enregistrés gardent leur procédure : seul le raccourci disparaît."""
    procs = [p for p in TS.get(save["team"]).get("custom_procedures") or [] if p["name"] != body.get("name")]
    TS.update(save["team"], {"custom_procedures": procs or None})
    return {"my_procedures": procedures_view(save)}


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
    for lab, (dx, dy) in built.at.items():
        if cp.kind == "pass":
            name = built.routes.get(lab, "block")
            if name == "block":
                out.append({"label": lab, "kind": "block", "pts": [[dx + 1.5, dy]]})
                continue
            pts, settle = G.route_points(name, dx, G.MID + dy, 1 if dy > 0 else -1 if dy < 0 else 0, 0.0)
            out.append({"label": lab, "kind": "route", "chip": name in G.CHIP_ROUTES, "pts": [[x, y - G.MID] for x, y in pts], "settle": settle,
                        "options": [{"pts": [[x, y - G.MID] for x, y in b["pts"]], "settle": b["settle"]} for b in G.drawn_branches(name, pts, G.MID)]})
        elif lab == "RB":
            aim_y = G.run_aim(cp.play, G.MID)[0] - G.MID
            out.append({"label": lab, "kind": "run", "pts": [[-1.0, aim_y], [5.0, aim_y]]})
    if cp.kind == "pass":
        mark_reads(out, built, cp)
    return out


def mark_reads(routes, built: CP.Built, cp: CP.CustomPlay):
    """Première et deuxième lecture du QB (read : 1 ou 2), dans l'ordre que le moteur suivra."""
    on = [r for r in routes if r["kind"] == "route"]
    screen = [r for r in on if built.routes.get(r["label"]) in plays2d.SCREEN_ROUTES]
    roll = (built.boot_side or G.BOOT_SIDE) if cp.play in plays2d.BOOT_CONCEPTS else 0.0
    nth = {r["label"]: 1 for r in screen[:1]} if screen else PR.drawn(cp.play, [(r["label"], built.routes[r["label"]], G.MID + (r["pts"][-1][1] if r["pts"] else 0.0)) for r in on], G.MID, roll,
                                                                      built.concept.read_labels if built.concept is not None else ())
    for r in on:
        if r["label"] in nth:
            r["read"] = nth[r["label"]]


def _run_routes(built: CP.Built, cp: CP.CustomPlay):
    """Concept de course : le porteur vers son trou, les linemen qui tirent, la tâche de chaque joueur."""
    play = built.concept
    line = {lab: (-0.5 if lab == "C" else -0.8, y) for lab, y in zip(G.OL_LABELS, G.OL_Y)}
    carrier = "QB" if play.carrier == "QB" and not play.opt else play.runner or next((lab for lab, (dx, _dy) in sorted(built.at.items(), key=lambda s: s[1][0]) if dx < -2.0), None)
    out = []
    if carrier:
        start = [G.QB_SPOT[cp.snap], 0.0] if carrier == "QB" else list(built.at[carrier])
        path = [[start[0] - 0.5, -2.0 * (1 if play.aim >= 0 else -1)]] if play.style == "counter" else []
        if play.give in ("jet", "reverse"):                               # il passe devant le QB, lancé, et prend le ballon au passage
            path = [[min(-1.8, G.QB_SPOT[cp.snap] + 0.9), 0.0]]
        elif play.give == "toss":                                          # le ballon lui est lancé : il part à plat, vers le large
            path = [[start[0] + 0.6, 3.5 * (1 if play.aim >= 0 else -1)]]
        goes = play.aim if not play.opt else play.give_aim * (1.0 if play.aim >= 0 else -1.0)          # option : le back va au trou choisi, le QB au sien
        out.append({"label": carrier, "kind": "run", "pts": path + [[-1.5, goes], [5.0, goes]]})
        if play.opt:
            out.append({"label": "QB", "kind": "keep", "pts": [[-1.5, play.aim], [4.0, play.aim]]})
    s = 1.0 if play.aim >= 0 else -1.0
    sch = RSC.custom(play.front, play.kick, play.pullers)
    end = s * max(6.2, max([s * y for _x, y in line.values()] + [s * dy + 0.6 for lab, (dx, dy) in built.at.items() if lab.startswith("Y") and dx > -2.0]))
    for lab, (x, y) in line.items():
        if lab in play.pullers:
            if lab == sch.kick:
                out.append({"label": lab, "kind": "kick", "pts": [[-3.0, y + s * 0.8], [-3.0, end - s * 1.8], [1.6, end]]})
            else:
                out.append({"label": lab, "kind": "pull", "pts": [[-3.4, y + s * 0.8], [-3.4, play.aim - s * 1.8], [0.2, play.aim - s * 0.4], [4.5, play.aim - s * 0.6]]})
        elif sch.passet:                                                   # draw : la passe d'abord
            out.append({"label": lab, "kind": "block", "pts": [[-2.4, y], [0.8, y]]})
        elif sch.reach:                                                    # zone extérieure : l'épaule extérieure
            out.append({"label": lab, "kind": "block", "pts": [[-0.4, y + s * 1.4], [1.7, y + s * 2.2]]})
        elif sch.iso:
            out.append({"label": lab, "kind": "block", "pts": [[1.8, y]]})
        elif sch.front == "gap":                                          # down blocks du côté du jeu, le centre reprend la place du guard qui tire
            shift = -1.7 if s * y > 0.5 else -1.7 if lab == "C" and play.pullers else 0.0
            out.append({"label": lab, "kind": "block", "pts": [[2.2 if s * y > 0.5 else 1.8, y + s * shift]]})
        else:
            out.append({"label": lab, "kind": "block", "pts": [[1.8, y + s * 1.0]]})
    if play.rules:                                                          # joueurs qui lisent le front : dessinés contre une ligne à quatre (4-3 over), en l'absence d'adversaire choisi
        slots = [G.Slot(SimpleNamespace(id=lab), lab, "OL", x, G.MID + y, 0) for lab, (x, y) in line.items()]
        slots += [G.Slot(SimpleNamespace(id=lab), lab, {"Y": "TE", "R": "RB", "F": "RB"}.get(lab[0], "WR"), dx, G.MID + dy, 1 if dy > 0 else -1 if dy < 0 else 0) for lab, (dx, dy) in built.at.items()]
        busy = {lab for lab in line if lab in play.pullers or lab in play.jobs} | set(play.jobs)
        plan = BR.resolve(play.rules, [p for p in slots if p.label != carrier], BR.nominal_front(G.MID, 0.0, slots), s, G.MID, 0.0, G.MID + play.aim, (), busy)
        out = [r for r in out if r["label"] not in plan]
        if play.gap == "inside" and "kick_end" in play.rules.values():       # le trou s'ouvre où le front le laisse, le porteur y va
            hole = BR.opened(plan, s, G.MID, 0.0, G.MID + play.aim) - G.MID
            for r in out:
                if r["kind"] == "run":
                    r["pts"] = r["pts"][:-2] + [[-1.5, hole], [5.0, hole]]
        for p in slots:
            if p.label in plan:
                kind, pts, text = BR.sketch(p, plan[p.label], s, G.MID, 0.0, G.MID + play.aim, G.MID + end - s * 0.6)
                out.append({"label": p.label, "kind": kind, "text": text, "pts": [[x, y - G.MID] for y, x in pts]})
    for lab, job in play.jobs.items():
        if lab in line and job == "block":                                  # déjà tracé avec la ligne
            continue
        dx, dy = built.at.get(lab) or line[lab]
        if lab in line:
            out = [r for r in out if r["label"] != lab]
        inward = -1.0 if dy > 0 else 1.0
        pts = {"lead": [[-1.0, play.aim], [3.0, play.aim]], "crack": [[dx + 2.0, dy + 3.0 * inward]], "stalk": [[dx + 5.0, dy]],
               "runoff": [[dx + 14.0, dy]], "block": [[dx + 1.5, dy]], "kick": [[-1.4, end - s * 1.6], [1.6, end]],
               "hinge": [[max(-1.6, dx - 0.5), dy + s * 1.3], [max(-1.8, dx - 0.7), dy + s * 0.7]]}[job]
        out.append({"label": lab, "kind": "route" if job in ("lead", "runoff") else "kick" if job == "kick" else "block", "pts": pts})
    return out


def _against(out: dict, built: CP.Built, cp: CP.CustomPlay, team: str, front) -> None:
    """La course contre le front choisi : les blocs que le moteur pose, les défenseurs, et ce qui change contre les fronts de référence."""
    play = built.concept or RUN_PLAYS[cp.play]
    seen = LOOK.look(play, built.at, cp.snap, cp.personnel, team, front)
    carrier = [r for r in out["routes"] if r["kind"] == "run"]
    if carrier and not play.option:                                          # le trou où le front laisse passer le ballon
        for r in carrier:
            r["pts"] = r["pts"][:-2] + [[-1.5, seen["aim"]], [5.0, seen["aim"]]]
    kept = [r for r in out["routes"] if r["kind"] in ("run", "keep") or r["label"] not in seen["blocks"]]
    out["routes"] = kept + [{"label": lab, "kind": b["kind"], "text": b["text"], "pts": b["pts"]} for lab, b in seen["blocks"].items() if lab not in {r["label"] for r in carrier}]
    out["blocks"] = {lab: b["text"] for lab, b in seen["blocks"].items()}
    out.update(defense=seen["defense"], front={"id": seen["front"], "label": seen["label"], "covered": seen["covered"]}, fronts=[{"id": LOOK.key(f), "label": LOOK.label(f)} for f in LOOK.FRONTS],
               compare=LOOK.compare(play, built.at, cp.snap, cp.personnel, team))


def _formation_name(spots, snap: str, own) -> str:
    """Le nom que le coach lui donnerait : celle du livre, la sienne, sinon rien."""
    from FootballEngine import looks as LK
    fid = LK.formation_id(snap, SimpleNamespace(aligned=spots, snap=snap, personnel=next((p for p in STANDARD_PERSONNEL if CP.labels(p) == {s.label: s.group for s in spots}), "11")))
    if fid in FORMATIONS:
        return FORMATIONS[fid].get("set_label") or FORMATIONS[fid].get("label") or fid
    mine = LK._spots(spots)
    return next((f["name"] for f in own if f["snap"] == snap and LK._spots([CP.CF.Spot(*s) for s in f["spots"]]) == mine), "")


def preview(save, body: dict):
    """Légalité de la formation, jeux possibles, et le jeu choisi (noyau, joueurs libres, tracés)."""
    design = dict(body.get("design") or {})
    lost = ""
    own = TS.get(save["team"]).get("custom_formations") or []
    if str(design.get("shift_call") or "").startswith(SH.FROM):      # « Bounce to ... » : la formation d'arrivée est celle du joueur, le départ s'en déduit
        goal = _parse({**design, "motion": None}).aligned
        try:
            start = SH.hide(design["shift_call"], goal)
            moving = {s.label for s, t in zip(start, goal) if (s.dx, s.dy) != (t.dx, t.dy)}
            design["shift"] = {s.label: [s.dx, s.dy] for s in goal if s.label in moving}
        except ValueError as e:
            lost, start, design["shift"] = str(e), goal, {}
        design["spots"] = [[s.label, s.group, s.dx, s.dy] for s in start]
    elif design.get("shift_call"):                          # un shift nommé se recalcule : la règle (ou la formation d'arrivée) tient quel que soit le départ
        try:
            first = _parse({**design, "shift": {}, "motion": None})
            design["shift"] = {lab: list(at) for lab, at in SH.places(design["shift_call"], first.spots, first.personnel, first.snap, own).items()}
        except ValueError as e:
            lost, design["shift"] = str(e), {}
    cp = _parse(design)
    problems = CP.procedure_errors(cp)
    look = cp.spots if cp.anchor == "start" else cp.aligned if problems else CP.at_snap(cp)          # l'alignement qui porte le concept
    report = CF.validate(look, cp.personnel, cp.snap)
    if "shift" in design:
        design["shift"] = {lab: list(at) for lab, at in cp.shift.items()}
    if cp.motion:
        design["motion"] = cp.motion                         # un trajet dessiné repart de la place du joueur
    numbers = {lab: i + 1 for labs in report.numbers.values() for i, lab in enumerate(labs)}
    before, after = _formation_name(cp.spots, cp.snap, own), _formation_name(cp.aligned, cp.snap, own)
    out = {"errors": ([lost] if lost else []) + (problems or list(report.errors)), "covered": report.covered, "names": {"start": before, "end": after, "shift": SH.full_name(cp.shift_call, before, after)},
           "at": {s.label: [s.dx, s.dy] for s in look}, "aligned": {s.label: [s.dx, s.dy] for s in cp.aligned},
           "shifts": CP.shift_paths(cp), "paths": CP.motion_paths(cp) if not problems else [], "numbers": numbers, "seconds": CP.timing(cp) if not problems else {"shift": 0, "motion": 0}, "plays": [], "concepts": [], "design": design, "core": {}, "free": [], "routes": [], "choices": 0,
           "mine": {}, "sides": [], "inward": {s.label: -1 if s.dy > 0.1 else 1 if s.dy < -0.1 else (-1 if cp.side == "left" else 1) for s in look}}
    if out["errors"]:
        return out
    eligibility = CE.eligibility(look, cp.personnel, cp.snap)
    out["concepts"] = [{"label": c.label, "ok": eligibility[cid].eligible, "reason": eligibility[cid].reason} for cid, c in C.CONCEPTS.items()]
    rbs = OFF_PERSONNEL[cp.personnel].rb
    sides = {}
    for play in LAB.supported():
        run = play in RUN_PLAYS
        if run and RUN_PLAYS[play].rpo:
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
    out["who"] = CC.players(look, cp.personnel, cp.snap, concept_side)
    for c in TS.get(save["team"]).get("custom_concepts") or []:
        found = CC.eligibility(c, look, cp.personnel, cp.snap)
        out["mine"][c["name"]] = {"ok": found.eligible, "reason": found.reason}
    if cp.concept:                                          # concept du joueur : ses côtés possibles, pas la liste des jeux du livre
        found = CC.eligibility(cp.concept, look, cp.personnel, cp.snap)
        design["play"] = cp.play
        out["advice"] = RUN.advice(cp.concept) if cp.kind == "run" else []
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
    if side in CE.SIDES and side != concept_side:           # le jeu ne se joue que de l'autre côté : les rôles (côté du jeu, côté opposé) suivent
        out["who"] = CC.players(look, cp.personnel, cp.snap, side)
    out["sides"] = list(sides[cp.play])
    out.update(errors=built.errors, design=design, core=built.core, free=built.free if cp.kind == "pass" else [], choices=sides[cp.play][side],
               routes=_routes(built, cp) if built.legal else [], blocks={}, assigned=built.routes, dropped=sorted(set(body.get("design", {}).get("changes") or {}) - set(kept)))
    if cp.kind == "run" and built.legal and not built.errors:
        _against(out, built, cp, save["team"], LOOK.parse(body.get("front")))
    return out


def save_play(save, body: dict):
    name = str(body.get("name") or "").strip()[:40]
    if not name:
        raise ValueError("Give your play a name.")
    cp = _parse(body.get("design") or {})
    if cp.concept:                                          # le jeu d'un concept neuf enregistre aussi le concept : sinon il ne serait jamais travaillé
        save_concept(save, {"concept": cp.concept})
    plays = [p for p in TS.get(save["team"]).get("custom_plays") or [] if p["name"] != name]
    plays.append({"name": name, **CP.to_dict(replace(cp, beats=None))})          # le dessin a pu changer : ses étiquettes se mesurent à nouveau (label_plays)
    TS.update(save["team"], {"custom_plays": plays})
    return {"saved": plays}


def label_plays(save, body: dict):
    """Joue contre toutes les défenses les passes enregistrées qui n'ont pas encore d'étiquettes, et les leur met."""
    from Game import engine
    team = save["team"]
    todo = [p["name"] for p in TS.get(team).get("custom_plays") or [] if p.get("beats") is None and CP.from_dict(p).kind == "pass"]
    if not todo:
        return {"started": False}

    def job(progress):
        for k, name in enumerate(todo):
            progress(f"Running {name} against every defense to see what it beats ({k + 1}/{len(todo)})...")
            label_play(team, name)

    engine.run_job("Finding what your plays beat", job)
    return {"started": True}


def label_play(team: str, name: str, n: int = LABEL_SNAPS):
    cp = saved_play(team, name)
    if cp is None:
        return None
    found = LAB.labels(cp.play, cp, n)
    plays = [dict(p, beats=found) if p["name"] == name else p for p in TS.get(team).get("custom_plays") or []]
    TS.update(team, {"custom_plays": plays})
    return found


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
    """Jeu enregistré, ou concept appelé directement depuis la feuille (FootballEngine/callsheet.py)."""
    from FootballEngine import callsheet
    return callsheet.custom_play(team, name)


def concept_calls(team: str) -> list:
    """Concepts du joueur appelables sur la feuille : pour chaque personnel les formations du jeu qui les permettent, et les procédures qui s'y prêtent."""
    from FootballEngine import callsheet
    from FootballEngine.playbook import FORMATIONS, OFF_PERSONNEL
    cfg, out = TS.get(team) if team else {}, []
    for c in cfg.get("custom_concepts") or []:
        works = lambda p, f: callsheet.concept_play(team, callsheet.make_ref(concept=c["name"], personnel=p, formation=f)) is not None      # noqa: E731
        fits = {p: [f for f in FORMATIONS if works(p, f)] for p in OFF_PERSONNEL}
        procs = [x["name"] for x in cfg.get("custom_procedures") or [] if works(x["personnel"], callsheet.PROCEDURE + x["name"])]
        out.append({"name": c["name"], "kind": "run" if CC.is_run(c) else "pass", "formations": {p: v for p, v in fits.items() if v}, "procedures": procs})
    return out


def concept_call_view(save, name: str) -> dict:
    """
    L'appel tel que la feuille le compose : son schéma (None : impossible avec ces réglages), les receveurs qui acceptent un tag avec leur tracé par
    défaut, et les tracés proposés. Un tag sur un joueur qui n'est pas libre ici est ignoré pour le dessin.
    """
    from FootballEngine import callsheet
    team, ref = save.get("team"), callsheet.concept_ref(name)
    why, bare = [], callsheet.make_ref(**{**ref, "tags": ""})
    plain = saved_play(team, bare)
    extra = {"routes": CC.routes(), **_call_choices(team, ref)}
    if plain is None:
        callsheet.concept_play(team, bare, why)
        return {"diagram": None, "tags": {}, "why": why[0] if why else "", **extra}
    built = CP.build(plain)
    tags = {lab: built.routes.get(lab, "block") for lab in built.free} if plain.kind == "pass" else {}
    wanted = {lab: r for lab, r in callsheet.parse_tags(ref["tags"]).items() if lab in tags}
    cp = saved_play(team, callsheet.make_ref(**{**ref, "tags": "&".join(f"{k}={v}" for k, v in wanted.items())})) or plain
    return {"diagram": diagram(CP.to_dict(cp)), "tags": tags, **extra}


def _call_choices(team: str, ref: dict) -> dict:
    """Ce qu'on peut appeler par-dessus : shifts (pour ce personnel), et pour une passe hors écran, action du QB et protection."""
    from FootballEngine import callsheet
    from FootballEngine.playbook import RUN_PLAYS
    cfg = TS.get(team) if team else {}
    own = cfg.get("custom_formations") or []
    name = ref["concept"]
    if name.startswith(callsheet.BOOK):
        play = name[len(callsheet.BOOK):]
        passing = play not in RUN_PLAYS and play != "screen" and C.PLAY_CONCEPT.get(play) != "screens"
        base = PASS_CONCEPTS.get(play)
        fake, out_of_pocket, fixed = (base.play_action, base.rollout, play in plays2d.BOOT_CONCEPTS or play == "flea_flicker") if base else (False, False, False)
    else:
        concept = next((c for c in cfg.get("custom_concepts") or [] if c["name"] == name), None)
        passing = bool(concept) and not CC.is_run(concept) and CC.depth_of(concept) != "screen"
        fake, out_of_pocket, fixed = bool(concept) and bool(concept.get("play_action")), bool(concept) and bool(concept.get("rollout")), False
    # un concept qui a besoin du play action le garde : seul le boot reste possible
    actions = {k: v[0] for k, v in CP.ACTIONS.items() if not fixed and (not fake or k == "boot" and not out_of_pocket)}
    opt = lambda d: [{"id": k, "label": v} for k, v in d.items()]      # noqa: E731
    shifts = ([{"id": SH.RULE + k, "label": v[0]} for k, v in SH.RULES.items()] + [{"id": SH.FROM + k, "label": v[0]} for k, v in SH.STARTS.items()]
              + [{"id": t["id"], "label": "to " + t["label"] + (" (yours)" if t["mine"] else "")} for t in SH.targets(ref["personnel"], own)] if ref["personnel"] else [])
    return {"shifts": shifts, "actions": opt(actions) if passing else [], "protections": opt(CP.PROTECTIONS) if passing else []}


def convert_plays(save) -> None:
    """
    La notion de « play » est remplacée par « procédure + concept + tags » : chaque ancien jeu enregistré devient une procédure du même nom, et les cases
    de la feuille qui le nommaient reçoivent l'appel composé. Rien n'est effacé : l'ancien jeu reste dans les réglages, marqué comme converti.
    """
    from FootballEngine import adapter, callsheet
    team, year = save.get("team"), save.get("year")
    cfg = TS.get(team) if team else {}
    plays = cfg.get("custom_plays") or []
    if all(p.get("converted") for p in plays):
        return
    procs, refs, done = list(cfg.get("custom_procedures") or []), {}, []
    concepts = {c["name"] for c in cfg.get("custom_concepts") or []}
    for p in plays:
        if p.get("converted"):
            done.append(p)
            continue
        try:
            base = p["name"].replace("|", "/")
            proc = CP.clean_procedure({**p, "name": base})
            taken = {x["name"]: x for x in procs}
            n = 2
            while proc["name"] in taken and taken[proc["name"]] != proc:
                proc, n = {**proc, "name": f"{base[:36]} ({n})"}, n + 1
            own = (p.get("concept") or {}).get("name")
            if own and own not in concepts:
                raise ValueError("concept missing")
            ref = callsheet.make_ref(concept=own or callsheet.BOOK + p["play"], personnel=p["personnel"], formation=callsheet.PROCEDURE + proc["name"],
                                     tags="&".join(f"{k}={v}" for k, v in (p.get("changes") or {}).items()), side=p.get("side"), choice=p.get("choice") or "")
        except (KeyError, TypeError, ValueError):
            done.append(p)                                   # ne se monte plus : il reste tel quel dans « My plays »
            continue
        if proc["name"] not in taken:
            procs.append(proc)
        refs[p["name"]] = ref
        done.append({**p, "converted": True})
    if not refs:
        return
    TS.update(team, {"custom_procedures": procs, "custom_plays": done})
    for name in [n for n, ref in refs.items() if callsheet.custom_play(team, ref) is None]:      # l'appel composé ne se monte pas : l'ancien jeu reste
        refs.pop(name)
        TS.update(team, {"custom_plays": [{k: v for k, v in p.items() if k != "converted"} if p["name"] == name else p for p in TS.get(team)["custom_plays"]]})
    sheet = adapter.load_call_sheet(year, team) if year else {}
    new = {k: [{"custom": refs[e["custom"]]} if e.get("custom") in refs else e for e in v] for k, v in sheet.items()}
    if new != sheet:
        adapter.save_call_sheet(year, team, new)


def diagram(d: dict) -> Optional[dict]:
    """Schéma d'un jeu enregistré, au format des schémas du playbook (play calling sheet) ; None si le jeu ne se monte plus."""
    try:
        cp = CP.from_dict(d)
        built = CP.build(cp)
        if not built.legal:
            return None
        spots = [(s.label, s.group, *built.at[s.label]) for s in cp.spots]
        spots += [(lab, "OL", -0.5 if lab == "C" else -0.8, y) for lab, y in zip(G.OL_LABELS, G.OL_Y)] + [("QB", "QB", G.QB_SPOT[cp.snap], 0.0)]
        at = {lab: [round(G.FIELD_W - (G.MID + dy), 1), dx] for lab, _, dx, dy in spots}
        routes = [{"label": r["label"], "kind": "run" if r["kind"] == "run" else "block" if r["kind"] == "block" else "route", "settle": bool(r.get("settle")), "start": at[r["label"]], **({"read": r["read"]} if r.get("read") else {}),
                   "pts": [[round(G.FIELD_W - (G.MID + q[1]), 1), round(q[0], 1)] for q in r["pts"]],
                   "options": [{"pts": [[round(G.FIELD_W - (G.MID + q[1]), 1), round(q[0], 1)] for q in b["pts"]], "settle": b["settle"]} for b in r.get("options") or []]}     # route à lecture : les suites, en pointillés
                  for r in _routes(built, cp) if r["label"] in at and r["pts"]]
        flat = lambda x, y: [round(G.FIELD_W - (G.MID + y), 1), round(x, 1)]      # noqa: E731
        for p in CP.motion_paths(cp):                                           # la motion, puis le shift : d'où ils viennent
            x, y = built.spots[p["label"]]
            routes.append({"label": p["label"], "kind": "motion", "settle": False, "start": flat(x, y), "pts": [flat(*q) for q in p["pts"]]})
        for p in CP.shift_paths(cp):
            routes.append({"label": p["label"], "kind": "shift", "settle": False, "start": flat(*built.start[p["label"]]), "pts": [flat(*q) for q in p["pts"]]})
        concept = (built.concept or PASS_CONCEPTS[cp.play]) if cp.kind == "pass" else None
        if concept:                                        # le QB qui recule loin (fausse remise) ou sort de la poche : son trajet, aux points que vise le moteur
            pa, boot = concept.play_action, concept.rollout or concept.id in plays2d.BOOT_CONCEPTS
            if pa or boot:
                side = built.boot_side or G.BOOT_SIDE
                to = (-6.0, 7.5 * side) if pa and boot else (-7.0, 0.0) if pa else (-5.5, 7.0 * side)
                routes.append({"label": "QB", "kind": "qb", "settle": False, "start": flat(G.QB_SPOT[cp.snap], 0.0), "pts": [flat(*to)]})
    except (KeyError, TypeError, ValueError):
        return None
    return {"players": [{"label": lab, "group": g, "x": at[lab][0], "y": dx} for lab, g, dx, _ in spots], "routes": routes}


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
