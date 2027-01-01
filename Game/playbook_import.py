"""
Import d'un playbook par IA. Le jeu fournit un fichier de contexte (tout ce que le moteur sait jouer, et le format de réponse) ; le joueur le donne,
avec son playbook (PDF, PowerPoint...), à l'IA de son choix ; il dépose ici le fichier JSON rendu. Chaque élément passe par les mêmes contrôles que
dans les éditeurs : ce qui est valide s'importe, le reste est signalé avec la raison (à renvoyer à l'IA pour qu'elle corrige). Le jeu n'appelle
aucune IA lui-même. Le contexte est écrit à partir du code : il suit le moteur.
"""
import json
import re
from typing import Dict, List, Optional

from FootballEngine.motions import MOTIONS
from FootballEngine import (concepts as C, custom_concept as CC, custom_coverage as CCV, custom_formation as CF, custom_front as CFR,
                            custom_play as CP, custom_pressure as CPR, custom_run as RUN, geometry as G, play_lab as LAB, shifts as SH, team_settings as TS)
from FootballEngine.playbook import DEF_PERSONNEL, FORMATIONS, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS, SNAPS, STANDARD_PERSONNEL, formation_allowed

FORMAT = "hcm-playbook"
CONTEXT_FILE = "head_coach_manager_context.md"
# section du fichier -> (réglage d'équipe, nom affiché, limite)
SECTIONS = {"formations": ("custom_formations", "Formation", TS.MAX_CUSTOM), "concepts": ("custom_concepts", "Concept", TS.MAX_CONCEPTS),
            "plays": ("custom_plays", "Play", TS.MAX_PLAYS), "fronts": ("custom_fronts", "Front", CFR.MAX_FRONTS),
            "pressures": ("custom_pressures", "Pressure", CPR.MAX_PRESSURES), "coverages": ("custom_coverages", "Coverage", CCV.MAX_COVERAGES)}


def _formation_dict(name, formation, personnel):
    return {"name": name, "personnel": personnel, "snap": FORMATIONS[formation]["snap"],
            "spots": [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation(formation, personnel)]}


def example() -> dict:
    return {"format": FORMAT, "version": 1,
            "formations": [_formation_dict("Gun Base", "shotgun", "11")],
            "concepts": [{"name": "Slant Flat", "roles": [{"who": "n1", "route": "slant", "need": "any"}, {"who": "n2", "route": "flat", "need": "any"}]}],
            "plays": [{"name": "Gun Base Stick", "formation": "Gun Base", "play": "stick"},
                      {"name": "Gun Base Slant Flat", "formation": "Gun Base", "concept": "Slant Flat"}],
            "fronts": [{"name": "Base look", "personnel": "4-3", "spots": CFR.start("4-3")}],
            "pressures": [{"name": "Will fire", "personnel": "4-3", "rushers": CPR.default_rushers("4-3") + [{"who": "lb3", "path": "b_left", "timing": "snap"}]}],
            "coverages": [{"name": "Sky", "personnel": "4-3", "players": CCV.presets("4-3")["Cover 3"]}],
            "not_imported": [{"name": "Flea flicker", "reason": "No double pass in the game."}]}


def _table(d: dict) -> str:
    return "\n".join(f"- `{k}`: {v if isinstance(v, str) else v[0]}" for k, v in d.items())


def context(save: Optional[dict] = None) -> str:
    label = lambda k: k.replace("_", " ")  # noqa: E731
    plays = LAB.supported()
    passes = "\n".join(f"- `{p}`: {label(p)} ({C.CONCEPTS[C.PLAY_CONCEPT[p]].label})" for p in plays if p in PASS_CONCEPTS)
    runs = "\n".join(f"- `{p}`: {label(p)} ({C.CONCEPTS[C.PLAY_CONCEPT[p]].label})" for p in plays if p in RUN_PLAYS and not RUN_PLAYS[p].rpo)
    off = "\n".join(f"- `{k}`: {p.rb} RB, {p.te} TE, {p.wr} WR; labels {', '.join(f'{lab} ({g})' for lab, g in CP.labels(k).items())}" for k, p in OFF_PERSONNEL.items() if k in STANDARD_PERSONNEL)
    deff = "\n".join(f"- `{k}`: {p.dl} DL, {p.lb} LB, {p.cb} CB, {p.s} S" for k, p in DEF_PERSONNEL.items())
    forms = "\n".join(f"- `{k}` ({f.get('set_label') or f.get('label') or k}, {f['snap']}): personnel "
                      + ", ".join(p for p in STANDARD_PERSONNEL if formation_allowed(k, p, 'pass') or formation_allowed(k, p, 'run')) for k, f in FORMATIONS.items())
    motions = "\n".join(f"  - `{m.id}` ({', '.join(m.kinds)}): {m.text}" for m in MOTIONS.values())
    shifts = "\n".join(f"  - `{k}` (\"{v[0]} to <formation>\"): {v[1]}" for k, v in SH.STARTS.items())
    limits = ", ".join(f"{n} {section}" for section, (_f, _l, n) in SECTIONS.items())
    return f"""# Head Coach Manager: convert my playbook

You are given this file and the user's own American football playbook (PDF, slides, images; any language).
Translate that playbook into **one JSON file** the game can import. Answer with the file only (name it `playbook.json`).

## Rules
1. Use only the ids listed below. Never invent a play, route, job or field.
2. Translate what the playbook shows. Do not add plays or calls that are not in it.
3. When something cannot be expressed, leave it out and add it to `not_imported` with a short reason. When you approximate, pick the closest option and say so in `not_imported`.
4. Every name is unique within its section, at most 30 characters, without ':'.
5. At most {limits}. If the playbook is bigger, keep the calls it presents as the core and list the others in `not_imported`.
6. Omit a section you have nothing for.

## Coordinates (yards)
- `dx`: from the line of scrimmage. For the offense 0 is on the line and negative is in the backfield. For the defense positive is downfield, off the ball.
- `dy`: from the center. **Positive is the offense's left**, negative the offense's right. This holds for both teams.

## Offense

### Personnel
{off}

### Formations: `formations`
`{{"name", "personnel", "snap", "spots": [[label, group, dx, dy], ...]}}` with the five skill players only (the line and the QB are placed by the game).
`snap`: {", ".join(f"`{s}`" for s in SNAPS)}.
Legality: use exactly the labels of the personnel; a player is on the line when `dx >= {CF.LINE_BACK}` and in the backfield when `dx <= {CF.BACKFIELD_FRONT}` (nothing in between, never beyond {CF.LINE_FRONT} or deeper than {CF.MAX_DEPTH});
`|dy| <= {CF.MAX_WIDTH}`; 7 players on the line in total (5 linemen plus 2); an eligible end on each side; a player on the line has `|dy| >= {CF.TACKLE_BOX}`; players at least {CF.MIN_SPACING} yard apart.

Formations already in the game (usable by their id in a play):
{forms}

### Plays: `plays`
`{{"name", "formation", "play" or "concept", "side", "changes", "shift", "motion"}}`
- `formation`: a name from your `formations`, or an id above (then add `"personnel"`).
- `shift` (optional): several players move, then everyone is set for one second before the snap; only if the playbook calls it. `formation` is always the alignment **after** the shift. `shift` says where the players start:
{shifts}
  - or the name / id of another formation of the same personnel and snap: "Twins to Trips" is `"formation": "Trips", "shift": "Twins"`.
- `play`: an existing play below, when the playbook's play is the same idea. Otherwise `concept`: the name of one of your `concepts`.
- `side` (optional): `left` or `right`, the side the concept is run to.
- `changes` (optional, pass plays): `{{label: route}}` for players outside the concept's core, to match the drawing.
- `motion` (optional): one player moving before the snap (after the shift), only if the playbook draws it. Roles, `side` and `changes` are read on the alignment at the snap, once the motion is over. One of:
{motions}

Pass plays:
{passes}

Run plays:
{runs}

Routes (for `changes` and concept roles): {", ".join(f"`{r}`" for r in CC.routes())}, `block`. `chip`, `delay` and `sneak` are for a back or a tight end who blocks first, then releases: to the flat, to a hook over the middle, or on a drag across.

### Concepts: `concepts` (only for calls that no existing play covers)
Roles say who does what; the game finds the player in each formation. `who`: {", ".join(f"`{k}` ({v})" for k, v in CC.WHO.items())}. Receivers are counted from the sideline in.
`need`: {", ".join(f"`{k}` ({v})" for k, v in CC.NEEDS.items())}.
Pass concept: `{{"name", "roles": [{{"who", "route", "need"}}] (1 to {CC.MAX_ROLES}), "depth": "auto"|"short"|"intermediate"|"deep", "play_action": false, "rollout": false, "boot": "both"|"left"|"right", "others": "default" or a route}}`
With `rollout`, the quarterback leaves the pocket toward the side the concept is run to; `boot` restricts that side when the playbook only rolls one way.
Run concept: `{{"kind": "run", "name", "hole", "scheme", "pullers", "action", "carrier", "roles": [{{"who", "job", "need"}}] (0 to {RUN.MAX_ROLES})}}`
- `hole`: {", ".join(f"`{k}` ({v[0]})" for k, v in RUN.HOLES.items())}
- `scheme`: {", ".join(f"`{k}` ({v})" for k, v in RUN.SCHEMES.items())}
- `pullers`: {", ".join(f"`{k}` ({v})" for k, v in RUN.PULLERS.items())}
- `action`: {", ".join(f"`{k}` ({v})" for k, v in RUN.ACTIONS.items())}
- `carrier`: {", ".join(f"`{k}` ({v})" for k, v in RUN.CARRIERS.items())}
- `job`: {", ".join(f"`{k}` ({v})" for k, v in RUN.JOBS.items())}
- Linemen can also be named in `who`, only for {" and ".join(f"`{k}`" for k in RUN.LINE_JOBS)}: {", ".join(f"`{k}` ({v})" for k, v in RUN.LINE.items())}

## Defense

### Personnel
{deff}

### Fronts: `fronts`
`{{"name", "personnel", "spots": [[label, "DL" or "LB", dx, dy], ...]}}`: every DL and LB of the personnel.
DL `dx` {CFR.LIMITS["DL"][0]} to {CFR.LIMITS["DL"][1]} and `|dy| <= {CFR.LINE_WIDTH}`; LB `dx` {CFR.LIMITS["LB"][0]} to {CFR.LIMITS["LB"][1]}. At least half of the linemen on each side of the center, at most one per side with `|dy| > {CFR.EDGE_SPOT}`, players at least {CFR.MIN_GAP} yard apart.
Optionally also every `"CB"` (`dx` {CFR.LIMITS["CB"][0]} to {CFR.LIMITS["CB"][1]}) and every `"S"` (`dx` {CFR.LIMITS["S"][0]} to {CFR.LIMITS["S"][1]}), `|dy| <= {CFR.MAX_WIDTH_DB}`: all of them or none (a safety in the box, press or off corners); without them the coverage places the backs, which keep the job of the coverage.

### Player ids for pressures and coverages
`dl1..`, `lb1..`, `cb1..`, `s1..`, up to the personnel's counts. `dl1` and `lb1` are the closest to the offense's right, the highest number the offense's left. `cb1` takes the first receiver, `s1` is the safety to the offense's left.

### Pressures: `pressures`
`{{"name", "personnel", "rushers": [{{"who", "path", "timing"}}]}}`: exactly the players who rush, from 0 to 11.
`timing`: {", ".join(f"`{k}`" for k in CPR.TIMINGS)}. `path`:
{_table(CPR.PATHS)}

### Coverages: `coverages`
`{{"name", "personnel", "players": [{{"who", "job", "rule"}}], "reads"}}`: the players in coverage. `rule` for a zone: `sit` or `match`; for a man job: `off` or `press`; for a read job: `read`.

Pattern-reading calls (Quarters, Palms / 2-read...) use the `read_*` jobs: an outside and an inside defender on the same side read #2. `reads` gives each side's rule:
`{{"left": {{"vertical": [outside, inside], "out": [...], "in": [...]}}, "right": ...}}` with `"1"` (takes #1), `"2"` (takes #2) or `"help"` (helps deep on #1).
Quarters: `{json.dumps(CCV.QUARTERS)}`. Palms: `{json.dumps(CCV.PALMS)}`. A side can be man, zone or a read rule independently of the other.
Trips rules: `read_third_<side>` is an underneath defender reading #3, with `"three": {{"vertical", "out", "in"}}` in that side of `reads` (`"3"`, `"2"` or `"zone"`). `poach_<side>` is the opposite safety who takes that side's #3 if he goes vertical.

`job`:
{_table(CCV.JOBS)}

A playbook call such as "Cover 3 buzz with a Will blitz" is one coverage plus one pressure.

## Example of the expected file
```json
{json.dumps(example(), indent=1)}
```
"""


def parse(text) -> dict:
    """Le JSON rendu par l'IA, même entouré d'une phrase ou d'un bloc ```."""
    text = str(text or "")
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("This file contains no JSON. Give the AI the context file and your playbook, then import the file it returns.")
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError as e:
        raise ValueError(f"The file is not valid JSON (line {e.lineno}: {e.msg}). Ask the AI to fix it.")
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError(f"This is not a playbook file for this game (missing \"format\": \"{FORMAT}\").")
    return data


def _name(d, limit=30) -> str:
    name = str(d.get("name") or "").strip()[:limit]
    if not name or ":" in name:
        raise ValueError("it needs a name without ':'")
    return name


def _formation(ref: str, personnel: str, formations: dict) -> dict:
    if ref in formations:
        return formations[ref]
    if ref not in FORMATIONS:
        raise ValueError(f"unknown formation \"{ref}\"")
    if personnel not in STANDARD_PERSONNEL:
        raise ValueError(f"unknown personnel {personnel}")
    if not (formation_allowed(ref, personnel, "pass") or formation_allowed(ref, personnel, "run")):
        raise ValueError(f"no {ref.replace('_', ' ')} with {personnel} personnel")
    return _formation_dict(ref, ref, personnel)


def _shift(asked: str, ref: str, base: dict, formations: dict) -> dict:
    """Départ et places d'arrivée d'un shift : `asked` est « bounce », « flip »..., ou la formation de départ (« Twins » to Trips). La formation du jeu est celle d'arrivée."""
    goal = tuple(CP.CF.Spot(*s) for s in base["spots"])
    word = asked.strip()
    if word.lower().removeprefix(SH.FROM) in SH.STARTS:
        call = SH.FROM + word.lower().removeprefix(SH.FROM)
        start = SH.hide(call, goal)
        end = {s.label: [s.dx, s.dy] for s, t in zip(goal, start) if s != t}
    else:
        first = _formation(word, base["personnel"], formations)
        if (first["personnel"], first["snap"]) != (base["personnel"], base["snap"]):
            raise ValueError(f"\"{word}\" does not have the same personnel and snap")
        call = SH.TO + ("my:" if ref in formations else "") + ref
        start = tuple(CP.CF.Spot(*s) for s in first["spots"])
        end = {lab: list(at) for lab, at in SH.places(call, start, base["personnel"], base["snap"], list(formations.values())).items()}
        if not end:
            raise ValueError(f"\"{word}\" is already the same alignment")
    return {"spots": [[s.label, s.group, s.dx, s.dy] for s in start], "shift": end, "shift_call": call}


def _play(d: dict, formations: dict, concepts: dict):
    """Jeu enregistrable (format des éditeurs) et remarque éventuelle. Le côté, le shift, la motion et les retouches impossibles sont ajustés et signalés."""
    name = _name(d, 40)
    ref = str(d.get("formation") or "")
    base = _formation(ref, str(d.get("personnel") or "11"), formations)
    design = {"personnel": base["personnel"], "snap": base["snap"], "spots": base["spots"], "changes": {}, "anchor": "snap"}
    if d.get("concept"):
        concept = concepts.get(str(d["concept"]))
        if concept is None:
            raise ValueError(f"unknown concept \"{d['concept']}\"")
        design.update(concept=concept, play=CC.base_play(concept))
    else:
        design["play"] = str(d.get("play"))
        if design["play"] not in LAB.supported():
            raise ValueError(f"unknown play \"{design['play']}\"")
    notes = []
    if d.get("shift"):
        try:
            moved = {**design, **_shift(str(d["shift"]), ref, base, formations)}
            errors = CP.procedure_errors(CP.from_dict({**moved, "side": "both"}))
            if errors:
                raise ValueError(errors[0])
            design = moved
        except ValueError as e:
            notes.append(f"shift {d['shift']} is not possible here ({e}): saved without it")
    wanted = str(d.get("side") or "")
    sides = list(dict.fromkeys(s for s in (wanted, "left", "right", "both") if s in ("left", "right", "both")))

    def mount(design):
        """(côté, jeu monté) du premier côté possible, à commencer par celui demandé ; sinon la raison pour le côté demandé."""
        first = None
        for side in sides:
            built = CP.build(CP.from_dict({**design, "side": side}))
            first = first or built
            if built.legal:
                return side, built
        raise ValueError("; ".join(first.errors))
    motion = str(d.get("motion") or "")
    if motion:                                                    # le concept se monte sur l'alignement au snap : la motion compte dès le choix du côté
        try:
            side, built = mount({**design, "motion": motion})
            design = {**design, "motion": motion}
        except ValueError as e:
            side, built = mount(design)
            notes.append(f"motion {motion} is not possible here ({e}): saved without it")
    else:
        side, built = mount(design)
    if wanted and side not in (wanted, "both"):
        notes.append(f"run to the {side} instead of the {wanted}")
    asked = d.get("changes") if isinstance(d.get("changes"), dict) else {}
    kept = {}
    for lab, route in asked.items():
        trial = CP.build(CP.from_dict({**design, "side": side, "changes": {**kept, str(lab): str(route)}})) if lab in built.free and design["play"] in PASS_CONCEPTS else None
        if trial is not None and trial.legal:
            kept[str(lab)] = str(route)
        else:
            notes.append(f"{lab} keeps the play's assignment")
    final = {**design, "side": side, "changes": kept}
    return {"name": name, **CP.to_dict(CP.from_dict(final))}, ", ".join(notes)


def plan(team: str, data: dict):
    """(réglages d'équipe à écrire, rapport). Rien n'est écrit ici."""
    current = TS.get(team)
    mine: Dict[str, List[dict]] = {key: list(current.get(key) or []) for key, _l, _n in SECTIONS.values()}
    touched, items = set(), []

    def add(section: str, entry: dict, note: str = ""):
        key, label, limit = SECTIONS[section]
        replaced = any(x["name"] == entry["name"] for x in mine[key])
        if not replaced and len(mine[key]) >= limit:
            raise ValueError(f"your playbook already holds {limit} of these")
        mine[key] = [x for x in mine[key] if x["name"] != entry["name"]] + [entry]
        touched.add(key)
        notes = [n for n in ("replaces the one you have" if replaced else "", note) if n]
        items.append({"kind": label, "name": entry["name"], "status": "warn" if note else "ok", "message": ", ".join(notes)})

    def formations():
        return {f["name"]: f for f in mine["custom_formations"]}

    def concept(d):
        new = CC.clean(d)
        updated = []
        for play in mine["custom_plays"]:                      # les jeux qui portent ce concept doivent rester montables
            if (play.get("concept") or {}).get("name") == new["name"] and play["concept"] != new:
                built = CP.build(CP.from_dict({**play, "concept": new, "changes": {}}))
                if not built.legal:
                    raise ValueError(f"your play \"{play['name']}\" cannot run this new version")
                changes = {lab: r for lab, r in (play.get("changes") or {}).items() if lab in built.free}
                play = {"name": play["name"], **CP.to_dict(CP.from_dict({**play, "concept": new, "changes": changes}))}
                touched.add("custom_plays")
            updated.append(play)
        add("concepts", new)
        mine["custom_plays"] = updated

    handlers = {
        "formations": lambda d: add("formations", CP.clean_formation({**d, "name": _name(d, 40)})),
        "concepts": concept,
        "plays": lambda d: add("plays", *_play(d, formations(), {c["name"]: c for c in mine["custom_concepts"]})),
        "fronts": lambda d: add("fronts", CFR.clean(d)),
        "pressures": lambda d: add("pressures", CPR.clean(d)),
        "coverages": lambda d: add("coverages", CCV.clean(d)),
    }
    for section, handle in handlers.items():
        entries = data.get(section) or []
        for d in entries if isinstance(entries, list) else [entries]:
            try:
                if not isinstance(d, dict):
                    raise ValueError("not an object")
                handle(d)
            except (ValueError, KeyError, TypeError, IndexError, AttributeError) as e:
                reason = f"missing field {e}" if isinstance(e, KeyError) else str(e)
                name = d.get("name") if isinstance(d, dict) else None
                items.append({"kind": SECTIONS[section][1], "name": str(name or "?")[:40], "status": "error", "message": reason})
    left = data.get("not_imported") if isinstance(data.get("not_imported"), list) else []
    skipped = [{"name": str(x.get("name") or "?")[:60], "reason": str(x.get("reason") or "")[:200]} for x in left[:100] if isinstance(x, dict)]
    report = {"items": items, "not_imported": skipped, "ready": sum(x["status"] != "error" for x in items), "errors": sum(x["status"] == "error" for x in items)}
    return {key: mine[key] for key in touched}, report


def context_file(save):
    return {"name": CONTEXT_FILE, "text": context(save)}


def check(save, body: dict):
    return plan(save["team"], parse(body.get("text")))[1]


def apply(save, body: dict):
    fields, report = plan(save["team"], parse(body.get("text")))
    if not report["ready"]:
        raise ValueError("Nothing in this file can be imported.")
    TS.update(save["team"], fields)
    return {**report, "imported": report["ready"]}
