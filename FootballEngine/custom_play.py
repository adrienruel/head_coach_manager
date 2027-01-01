"""
Jeu personnalisé par le joueur : un jeu existant, joué depuis sa propre formation, avec les tracés des joueurs hors noyau modifiés.

Le noyau vient de concept_eligibility (par position réelle) et s'impose au jeu de base ; le joueur ne touche que les joueurs libres.
Le jeu garde l'identifiant du jeu de base : même maîtrise, mêmes recalages. Seul le moteur 2D tient compte de la formation et des tracés ;
le moteur abstrait joue le jeu de base.

L'ordre réel : alignement de départ (`spots`), shift facultatif (`shift` : où vont les joueurs déplacés), motion facultative, puis le concept, monté sur l'alignement
au snap (`anchor` = « snap »). Les jeux d'avant ce découpage (`anchor` = « start ») gardent leur concept monté sur l'alignement de départ.

Les étiquettes des joueurs sont celles du moteur (RB, FB, Y, Y2, H, X, Z, SL...) : voir labels().
"""
from dataclasses import dataclass, field, replace
from types import SimpleNamespace
from typing import Dict, List, Optional, Tuple

from FootballEngine import concept_eligibility as CE, concepts as C, custom_concept as CC, custom_formation as CF, custom_run as RUN, geometry as G, plays2d
from FootballEngine import protections as PROT
from FootballEngine.playbook import COVERAGES, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS, STANDARD_PERSONNEL


@dataclass(frozen=True)
class CustomPlay:
    play: str                                   # jeu de base (PASS_CONCEPTS ou RUN_PLAYS)
    personnel: str
    snap: str                                   # shotgun / pistol / under_center
    spots: Tuple[CF.Spot, ...]
    side: str                                   # « left », « right » ou « both » : côté où le noyau du concept est monté
    changes: Dict[str, str] = field(default_factory=dict)       # joueur libre -> route (passes seulement)
    choice: int = 0                             # plusieurs noyaux possibles du même côté (ex. stick : flat du #3 ou du back)
    concept: Optional[dict] = None              # concept créé par le joueur (custom_concept.clean) ; `play` est alors la passe générique de même profondeur
    motion: Optional[str] = None                # motion enregistrée avec le jeu : avec la formation, c'est la procédure que la défense apprend
    shift: Dict[str, Tuple[float, float]] = field(default_factory=dict)      # joueur déplacé avant le snap -> sa nouvelle place (dx, dy)
    shift_call: str = ""                        # nom du shift : « to:trips », « rule:flip » (FootballEngine/shifts.py) ; vide : déplacé à la main
    anchor: str = "start"                       # alignement sur lequel le concept se monte : « start » (anciens jeux) ou « snap »
    beats: Optional[Tuple[str, ...]] = None     # étiquettes : les défenses qu'il bat, mesurées à la création (play_lab.labels) ; None : pas encore mesuré. Sans effet sur le terrain

    action: str = ""                            # action du QB choisie à l'appel (ACTIONS) ; vide : celle du concept
    protect: str = ""                           # protection choisie à l'appel (protections.SCHEMES ou « custom:... ») ; vide : celle du concept

    @property
    def aligned(self) -> Tuple[CF.Spot, ...]:
        """L'alignement une fois le shift joué (avant la motion)."""
        return moved(self.spots, self.shift)

    @property
    def kind(self) -> str:
        return "run" if self.play in RUN_PLAYS else "pass"


BEATS = (*COVERAGES, "blitz")
# action appelée par-dessus le concept : (nom, fausse remise, le QB sort de la poche) ; None : comme le concept
ACTIONS = {"pa": ("Play action", True, None), "sprint": ("Sprint out", False, True), "boot": ("Boot (play action)", True, True)}
# protections proposées à l'appel : identifiant -> nom
PROTECTIONS = {**{PROT.custom(k): v[1] for k, v in PROT.LINES.items()}, "max": "Max protect", "boot": "Boot (guard pulls)", "naked": "Naked"}


@dataclass
class Built:
    errors: List[str] = field(default_factory=list)
    spots: Dict[str, Tuple[float, float]] = field(default_factory=dict)      # une fois le shift joué : là où le moteur aligne l'attaque
    start: Dict[str, Tuple[float, float]] = field(default_factory=dict)      # joueurs déplacés par le shift -> leur place d'avant
    at: Dict[str, Tuple[float, float]] = field(default_factory=dict)         # au snap, motion comprise : là où partent les tracés
    routes: Dict[str, str] = field(default_factory=dict)        # vide pour une course
    core: Dict[str, str] = field(default_factory=dict)
    free: List[str] = field(default_factory=list)               # tracés modifiables
    concept: Optional[object] = None                            # PassConcept d'un concept du joueur (None : jeu du livre)

    motion: Optional[str] = None                                # la motion à jouer (un trajet dessiné se retourne avec le jeu)
    boot_side: Optional[int] = None                             # côté où sort le QB d'un concept avec rollout (+1 gauche ; None : celui du moteur)
    mirrored: bool = False                                      # retourné pour mettre son côté fort de l'autre côté du terrain

    @property
    def legal(self) -> bool:
        return not self.errors


def moved(spots, shift) -> Tuple[CF.Spot, ...]:
    """Les joueurs après un shift ({étiquette: (dx, dy)})."""
    shift = shift or {}
    return tuple(CF.Spot(s.label, s.group, float(shift[s.label][0]), float(shift[s.label][1])) if s.label in shift else s for s in spots)


def to_dict(cp: CustomPlay) -> dict:
    extra = {"concept": cp.concept} if cp.concept else {}
    if cp.motion:
        extra["motion"] = cp.motion
    if cp.shift:
        extra["shift"] = {lab: list(at) for lab, at in cp.shift.items()}
        if cp.shift_call:
            extra["shift_call"] = cp.shift_call
    if cp.anchor != "start":
        extra["anchor"] = cp.anchor
    if cp.action:
        extra["action"] = cp.action
    if cp.protect:
        extra["protect"] = cp.protect
    if cp.beats is not None:
        extra["beats"] = list(cp.beats)
    return {**extra, "play": cp.play, "personnel": cp.personnel, "snap": cp.snap, "side": cp.side, "choice": cp.choice, "changes": dict(cp.changes),
            "spots": [[s.label, s.group, s.dx, s.dy] for s in cp.spots]}


def from_dict(d: dict) -> CustomPlay:
    spots = tuple(CF.Spot(str(lab), str(group), float(dx), float(dy)) for lab, group, dx, dy in d["spots"])
    concept = CC.clean(d["concept"]) if d.get("concept") else None
    shift = {str(lab): (float(at[0]), float(at[1])) for lab, at in (d.get("shift") or {}).items()}
    if set(shift) - {s.label for s in spots}:
        raise ValueError(f"unknown player in the shift: {', '.join(sorted(set(shift) - {s.label for s in spots}))}")
    shift = {s.label: shift[s.label] for s in spots if s.label in shift and (abs(shift[s.label][0] - s.dx) > 0.05 or abs(shift[s.label][1] - s.dy) > 0.05)}
    cp = CustomPlay(CC.base_play(concept) if concept else str(d["play"]), str(d["personnel"]), str(d["snap"]), spots, str(d.get("side") or "left"),
                    {str(k): str(v) for k, v in (d.get("changes") or {}).items()}, int(d.get("choice") or 0), concept,
                    _clean_motion(d.get("motion"), moved(spots, shift)), shift, str(d.get("shift_call") or "") if shift else "", "snap" if d.get("anchor") == "snap" else "start",
                    None if d.get("beats") is None else tuple(b for b in d["beats"] if b in BEATS), str(d.get("action") or ""), str(d.get("protect") or ""))
    if cp.play not in PASS_CONCEPTS and cp.play not in RUN_PLAYS or cp.personnel not in STANDARD_PERSONNEL:
        raise ValueError(f"unknown play or personnel: {cp.play} {cp.personnel}")
    return cp


def _clean_motion(motion, aligned) -> Optional[str]:
    """Une motion dessinée part toujours de la place où le joueur se trouve (elle suit s'il a été déplacé depuis)."""
    from FootballEngine import motions as MO
    if not motion:
        return None
    motion = str(motion)
    if not motion.startswith(MO.DRAWN):
        return motion
    try:
        label, points, stops = MO.parse_drawn(motion)
    except ValueError:
        return motion                                            # le montage dira pourquoi elle ne passe pas
    at = {s.label: (s.dx, s.dy) for s in aligned}.get(label)
    return MO.drawn(label, [at, *points[1:]], stops) if at else motion


def clean_formation(d: dict) -> dict:
    """Formation nommée du joueur : refusée si elle n'est pas légale."""
    name, personnel, snap = str(d["name"]).strip()[:40], str(d["personnel"]), str(d["snap"])
    spots = tuple(CF.Spot(str(lab), str(group), float(dx), float(dy)) for lab, group, dx, dy in d["spots"])
    errors = list(CF.validate(spots, personnel, snap).errors)
    if not errors and {s.label: s.group for s in spots} != labels(personnel):
        errors.append(f"player labels must be {labels(personnel)}")
    if not name or errors:
        raise ValueError("Illegal formation: " + ("; ".join(errors) or "it needs a name"))
    return {"name": name, "personnel": personnel, "snap": snap, "spots": [[s.label, s.group, s.dx, s.dy] for s in spots]}


def clean_procedure(d: dict) -> dict:
    """Procédure nommée du joueur : départ, shift et motion, sans concept. Refusée si l'un des alignements n'est pas possible."""
    name = str(d.get("name") or "").strip()[:40]
    if not name:
        raise ValueError("Give your procedure a name.")
    if "|" in name:
        raise ValueError("A procedure name cannot contain '|'.")
    cp = from_dict({**{k: d.get(k) for k in ("personnel", "snap", "spots", "shift", "shift_call", "motion")}, "play": "deep", "side": "both", "anchor": "snap"})
    problems = procedure_errors(cp)
    if problems:
        raise ValueError("Illegal procedure: " + "; ".join(problems))
    out = to_dict(cp)
    return {"name": name, **{k: out[k] for k in ("personnel", "snap", "spots", "shift", "shift_call", "motion") if k in out}}


def procedure_errors(cp: CustomPlay) -> List[str]:
    """Ce qui empêche la procédure, étape par étape (sans regarder le concept)."""
    errors = loose_errors(cp.spots, cp.snap) if cp.shift else []
    errors += CF.validate(cp.aligned, cp.personnel, cp.snap).errors
    if {s.label: s.group for s in cp.spots} != labels(cp.personnel):
        errors.append(f"player labels must be {labels(cp.personnel)}")
    if errors or not cp.motion:
        return errors
    problem = _motion_problem(cp)
    if problem:
        return [f"motion not possible: {problem}"]
    return [f"after the motion: {e}" for e in CF.validate(at_snap(cp), cp.personnel, cp.snap).errors]


def timing(cp: CustomPlay) -> Dict[str, float]:
    """Secondes du shift (pause comprise) et de la motion, pour un joueur moyen : ce que l'horloge y perd."""
    from FootballEngine import motions as MO
    from FootballEngine.presnap2d import SHIFT_FACTOR
    run = lambda pts: sum(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5 for (x0, y0), (x1, y1) in zip(pts, pts[1:]))      # noqa: E731
    out = {"shift": 0.0, "motion": 0.0}
    if cp.shift:
        at = {s.label: (s.dx, s.dy) for s in cp.spots}
        far = max(run([at[p["label"]], *p["pts"]]) for p in shift_paths(cp))
        out["shift"] = round(far / (MO.NOMINAL_SPEED * SHIFT_FACTOR) + 0.4 + MO.HOLD_T, 1)
    m = MO.get(cp.motion)
    if m is not None:
        a, b = {s.label: s for s in cp.aligned}, {s.label: s for s in at_snap(cp)}
        if m.drawn:
            _, pts, _ = MO.parse_drawn(cp.motion)
            length = run(pts)
        else:
            length = max(((a[k].dx - b[k].dx) ** 2 + (a[k].dy - b[k].dy) ** 2) ** 0.5 for k in a)
        out["motion"] = round(MO.duration(m, length), 1)
    return out


def shift_paths(cp: CustomPlay) -> List[dict]:
    """Trajet de chaque joueur du shift : [{label, pts}], par derrière la ligne s'il change de côté."""
    from FootballEngine.presnap2d import shift_path
    return [{"label": s.label, "pts": [list(p) for p in shift_path((s.dx, s.dy), cp.shift[s.label], G.QB_SPOT[cp.snap])]} for s in cp.spots if s.label in cp.shift]


def motion_paths(cp: CustomPlay) -> List[dict]:
    """Trajet à dessiner : [{label, pts}] depuis la place d'après le shift ; vide sans motion possible."""
    from FootballEngine import motions as MO
    m = MO.get(cp.motion)
    if m is None or _motion_problem(cp):
        return []
    a, b = {s.label: (s.dx, s.dy) for s in cp.aligned}, {s.label: (s.dx, s.dy) for s in at_snap(cp)}
    gone = [lab for lab in a if a[lab] != b[lab]]
    if m.drawn:
        label, pts, _ = MO.parse_drawn(cp.motion)
        return [{"label": label, "pts": [list(p) for p in pts[1:]]}]
    if len(m.path) > 1 and (len(gone) == 1 or m.id == "return"):           # le chemin entier d'une motion du livre
        lab = gone[0] if gone else next((x for x in m.movers if x in a), None)
        if lab:
            pts = MO.waypoints(m, 30.0 + a[lab][0], G.MID + a[lab][1], 30.0, G.MID, 1 if a[lab][1] >= 0 else -1, places={"strong": 1, "edge": {1: 0.0, -1: 0.0}, "slot": {1: 0.0, -1: 0.0}})      # la dernière place vient de at_snap
            return [{"label": lab, "pts": [[round(x - 30.0, 2), round(y - G.MID, 2)] for x, y in pts[:-1]] + [list(b[lab])]}]
    return [{"label": lab, "pts": [list(b[lab])]} for lab in gone]


def labels(personnel: str) -> Dict[str, str]:
    """Étiquette -> poste, pour ce personnel."""
    p = OFF_PERSONNEL[personnel]
    out = {lab: "RB" for lab in ("RB", "FB")[:p.rb]}
    out.update({spot[2]: "TE" for spot in G.TE_SPOTS[:p.te]})
    out.update({lab: "WR" for lab in ("X", "Z", "SL", "SR", "SL2")[:p.wr]})
    return out


def from_formation(formation: str, personnel: str) -> Tuple[CF.Spot, ...]:
    """Positions d'une formation du jeu : point de départ que le joueur déplace ensuite."""
    n = OFF_PERSONNEL[personnel]
    mk = lambda k: [SimpleNamespace() for _ in range(k)]  # noqa: E731
    unit = SimpleNamespace(ol=mk(5), qb=SimpleNamespace(), rbs=mk(n.rb), tes=mk(n.te), wrs=mk(n.wr))
    slots = G.offense_alignment(unit, formation, 30.0, G.MID)
    return tuple(CF.Spot(s.label, s.group, round(s.x - 30.0, 2), round(s.y - G.MID, 2)) for s in slots if s.group not in ("OL", "QB"))


def _motion_problem(cp: CustomPlay) -> str:
    """Pourquoi la motion du jeu est impossible depuis cette formation ("" : elle est jouable)."""
    from FootballEngine import motions as MO, presnap2d
    if cp.motion.startswith(MO.DRAWN):
        try:
            label, points, _ = MO.parse_drawn(cp.motion)
        except ValueError as e:
            return str(e)
        if label not in {s.label for s in cp.spots}:
            return f"no {label} in this personnel"
        crash = _crash(cp, label, points)
        if crash:
            return crash
    ok, why = MO.compatible(cp.motion, None, cp.personnel, cp.kind, cp.snap)
    if not ok:
        return why
    n = OFF_PERSONNEL[cp.personnel]
    mk = lambda k: [SimpleNamespace() for _ in range(k)]  # noqa: E731
    unit = SimpleNamespace(ol=mk(5), qb=SimpleNamespace(), rbs=mk(n.rb), tes=mk(n.te), wrs=mk(n.wr))
    slots = G.offense_alignment(unit, cp.snap, 30.0, G.MID, {s.label: (s.dx, s.dy) for s in cp.aligned})
    ok, why = presnap2d.applicable(slots, cp.motion, 30.0, G.MID)
    return "" if ok else "seven men must be on the line at the snap: he cannot leave it" if why.startswith("illegal formation") else why


def _crash(cp: CustomPlay, label: str, points) -> str:
    """Il ne doit s'arrêter ni passer sur personne : le trajet entier est contrôlé, contre les joueurs placés et le QB."""
    others = {s.label: (s.dx, s.dy) for s in cp.aligned if s.label != label}
    others["the quarterback"] = (G.QB_SPOT[cp.snap], 0.0)
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        n = max(1, int(max(abs(x1 - x0), abs(y1 - y0)) * 2))
        for k in range(1, n + 1):
            x, y = x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n
            hit = next((lab for lab, (a, b) in others.items() if (x - a) ** 2 + (y - b) ** 2 < 0.64), None)
            if hit:
                return f"{label} runs into {hit}"
    return ""


def at_snap(cp: CustomPlay) -> Tuple[CF.Spot, ...]:
    """L'alignement au snap : départ, shift, puis motion jouée jusqu'au bout. Sans motion possible, l'alignement d'après le shift."""
    from FootballEngine import motions as MO, presnap2d
    m = MO.get(cp.motion)
    if m is None:
        return cp.aligned
    bodies = [SimpleNamespace(label=s.label, group=s.group, x=30.0 + s.dx, y=G.MID + s.dy, side=(s.dy > 0) - (s.dy < 0)) for s in cp.aligned]
    line = [SimpleNamespace(label=lab, group="OL", x=30.0 - (0.5 if lab == "C" else 0.8), y=G.MID + y, side=0) for lab, y in zip(G.OL_LABELS, G.OL_Y)]
    line.append(SimpleNamespace(label="QB", group="QB", x=30.0 + G.QB_SPOT[cp.snap], y=G.MID, side=0))
    mover, partner, _ = presnap2d._cast(line + bodies, m, 30.0, G.MID)
    if mover is None:
        return cp.aligned
    end = MO.waypoints(m, mover.x, mover.y, 30.0, G.MID, mover.side or (1 if mover.y >= G.MID else -1), (partner.x, partner.y) if partner else None,
                       presnap2d.places(line + bodies, mover, 30.0, G.MID))[-1]
    out = {mover.label: (round(end[0] - 30.0, 2), round(end[1] - G.MID, 2))}
    if partner:
        px, py = presnap2d._partner_end(m, partner, mover, 30.0)
        out[partner.label] = (round(px - 30.0, 2), round(py - G.MID, 2))
    return moved(cp.aligned, out)


def loose_errors(spots, snap: str) -> List[str]:
    """Alignement de départ d'un jeu qui shifte : il n'a pas à être légal, seulement possible (sur le terrain, personne sur personne)."""
    out = []
    fixed = [(lab, -0.5 if lab == "C" else -0.8, y) for lab, y in zip(G.OL_LABELS, G.OL_Y)] + [("QB", G.QB_SPOT[snap], 0.0)]
    placed = [(s.label, s.dx, s.dy) for s in spots]
    for i, (lab, dx, dy) in enumerate(placed):
        if not CF.MAX_DEPTH <= dx <= CF.LINE_FRONT or abs(dy) > CF.MAX_WIDTH:
            out.append(f"{lab} starts out of bounds")
        out += [f"{lab} overlaps {b} before the shift" for b, bx, by in fixed + placed[i + 1:] if (dx - bx) ** 2 + (dy - by) ** 2 < CF.MIN_SPACING ** 2]
    return out

def _fits(cp: CustomPlay, option: CE.Option) -> bool:
    """L'option du concept correspond-elle à ce que le moteur sait faire avec ce jeu ?"""
    if option.side != cp.side:
        return False
    if cp.kind == "run":
        wrong_side = cp.play.endswith(("_left", "_right")) and option.side != "both" and not cp.play.endswith("_" + option.side)
        if option.plays and cp.play not in option.plays:       # le noyau d'une autre course de la famille
            return False
        by_receiver = RUN_PLAYS[cp.play].carrier == "WR"           # jet sweep, reverse : un receveur porte ; sinon le moteur donne au RB
        return not wrong_side and all(by_receiver or lab == "RB" for lab, job in option.core.items() if job == "carry")
    if C.PLAY_CONCEPT[cp.play] == "screens":                  # l'écran du noyau doit être celui du jeu (au back, bulle, tunnel)
        return bool(set(option.core.values()) & set(plays2d.SCREEN_ROUTES) & set(G.CONCEPT_ROUTES[cp.play].values()))
    if cp.play in plays2d.BOOT_CONCEPTS and option.side != "both":      # le QB sort toujours du même côté (G.BOOT_SIDE)
        return option.side == ("left" if G.BOOT_SIDE > 0 else "right")
    return True


def _why_not(cp: CustomPlay, look, report) -> str:
    """Raison lisible quand la famille de courses est possible mais pas ce jeu-là."""
    spec = CE.RUN_CORES.get(CE.run_base(cp.play)) if cp.kind == "run" and not cp.concept else None
    if spec and "lead" in spec.tasks and not CE.Look({s.label: s for s in look}, report, cp.snap).leads():
        return "this play needs a second back to lead: a fullback or tight end in the backfield, between the tackles (a wing outside does not count)"
    return "no matching option in this formation"


def is_screen(cp: CustomPlay) -> bool:
    return cp.play == "screen" or C.PLAY_CONCEPT.get(cp.play) == "screens"


def _called(cp: CustomPlay, out: Built, backs: bool) -> None:
    """Pose sur le concept monté l'action et la protection choisies à l'appel ; refusé (avec la raison) si elles n'ont pas de sens ici."""
    if cp.protect == "max" and not cp.action and (cp.kind != "pass" or is_screen(cp)):      # « Max protect » du focus : sans objet sur une course ou un écran
        return
    if not (cp.action or cp.protect):
        return
    if cp.kind != "pass":
        out.errors.append("an action or a protection is for passes only")
        return
    if is_screen(cp):
        out.errors.append("a screen keeps its own blocking")
        return
    base = out.concept or PASS_CONCEPTS[cp.play]
    booted = base.id in plays2d.BOOT_CONCEPTS
    pa, rollout = base.play_action, base.rollout
    if cp.action:
        if cp.action not in ACTIONS:
            out.errors.append(f"unknown action: {cp.action}")
            return
        if booted or base.id == "flea_flicker":
            out.errors.append(f"{base.name} already sets what the quarterback does")
            return
        _label, fake, out_of_pocket = ACTIONS[cp.action]
        if base.play_action and not fake:
            out.errors.append(f"{base.name} needs its play action")
            return
        pa, rollout = fake, base.rollout if out_of_pocket is None else out_of_pocket
    protection = cp.protect or base.protection
    if cp.protect and cp.protect not in PROTECTIONS:
        out.errors.append(f"unknown protection: {cp.protect}")
    elif pa and not backs:
        out.errors.append("play action needs a running back to fake to")
    elif protection in ("boot", "naked") and not (rollout or booted):
        out.errors.append("a boot protection needs the quarterback to roll out")
    elif protection == "naked" and not pa:
        out.errors.append("a naked boot needs a play fake")
    if out.errors:
        return
    out.concept = replace(base, play_action=pa, rollout=rollout, protection=protection)
    if rollout and not base.rollout:
        out.boot_side = {"left": 1, "right": -1}.get(cp.side)


def build(cp: CustomPlay) -> Built:
    """Vérifie le jeu et calcule positions et tracés ; rien n'est corrigé en silence."""
    out = Built()
    table = RUN_PLAYS if cp.kind == "run" else PASS_CONCEPTS
    if cp.concept and CC.is_run(cp.concept) != (cp.kind == "run"):
        out.errors.append("the concept and its base play do not match")
        return out
    if cp.play not in table or not plays2d.supports(cp.kind, cp.play) or (cp.kind == "run" and RUN_PLAYS[cp.play].rpo and not (cp.concept or {}).get("rpo")):
        out.errors.append(f"play cannot be customised: {cp.play}")
        return out
    report = CF.validate(cp.aligned, cp.personnel, cp.snap)
    if cp.shift:
        out.errors += loose_errors(cp.spots, cp.snap)
    if not report.legal or out.errors:
        out.errors += report.errors
        return out
    if {s.label: s.group for s in cp.spots} != labels(cp.personnel):
        out.errors.append(f"player labels must be {labels(cp.personnel)}")
        return out
    if cp.motion:
        problem = _motion_problem(cp)
        if problem:
            out.errors.append(f"motion not possible: {problem}")
            return out
    look = cp.aligned                                            # l'alignement sur lequel le concept se monte
    if cp.anchor == "snap":
        look = at_snap(cp)
        report = CF.validate(look, cp.personnel, cp.snap)
        if not report.legal:
            out.errors += [f"after the motion: {e}" for e in report.errors]
            return out

    if cp.concept:
        family = cp.concept["name"]
        found = CC.eligibility(cp.concept, look, cp.personnel, cp.snap)
        options = [o for o in found.options if o.side == cp.side]
        if not options and cp.side in CE.SIDES:                              # la raison de ce côté-là, pas celle du premier côté essayé
            _core, why = CC._assign(cp.concept, CE.Look({s.label: s for s in look}, report, cp.snap), cp.side) if report.legal else (None, "")
            found.reason = why or found.reason
    else:
        family = C.PLAY_CONCEPT[cp.play]
        found = CE.eligibility(look, cp.personnel, cp.snap)[family]
        options = [o for o in found.options if _fits(cp, o)]
    if not 0 <= cp.choice < len(options):
        out.errors.append(f"{family} is not possible on side {cp.side}: {found.reason or _why_not(cp, look, report)}")
        return out
    option = options[cp.choice]
    near = report.numbers.get(cp.side, [])
    if not cp.concept and cp.play in G.SIDE_CORE and len(near) >= 2:          # flood, sail, dagger... : le noyau est la combinaison du #1 et du #2, la même que dans le livre
        two = dict(zip(near, G.SIDE_CORE[cp.play]["side"][:2]))
        core = {**{lab: job for lab, job in option.core.items() if lab not in near}, **two}
        option = CE.Option(option.side, core, [s.label for s in look if s.label not in core], option.plays)
    out.spots = {s.label: (s.dx, s.dy) for s in cp.aligned}
    out.start = {s.label: (s.dx, s.dy) for s in cp.spots if s.label in cp.shift}
    out.at = {s.label: (s.dx, s.dy) for s in look}
    if cp.kind == "pass" and cp.concept and cp.concept["rollout"]:
        out.boot_side = 1 if cp.side == "left" else -1
    out.core = dict(option.core)
    out.free = [lab for lab in option.free if lab not in report.covered]

    for lab, route in cp.changes.items():
        if cp.kind == "run":
            out.errors.append("routes cannot be changed on a run")
        elif lab not in out.free:
            out.errors.append(f"{lab} cannot be changed (core or covered player)")
        elif not CC.allowed(route):
            out.errors.append(f"route not allowed: {route}")
    if cp.kind == "run" and cp.concept and not out.errors:                 # tâches des cinq joueurs placés, dans le concept monté
        carrier = RUN.carrier_of(cp.concept, CE.Look({s.label: s for s in look}, report, cp.snap), cp.side)
        out.free = [lab for lab in option.free if lab != carrier]
        out.concept = RUN.play(cp.concept, CC.concept_id(cp.concept), cp.side, option.core, carrier or "")
        if out.concept.give in ("jet", "reverse") and (cp.motion or "").startswith("path:" + carrier + ":"):
            from FootballEngine import motions as MO
            _lab, pts, _stops = MO.parse_drawn(cp.motion)
            if (pts[-1][1] - pts[-2][1]) * out.concept.aim < 0:
                out.errors.append(f"{carrier}'s motion takes him away from the play: run it to the other side")
    if cp.kind == "pass" and not out.errors:
        default = G.concept_routes(cp.play, look, side={"left": 1, "right": -1}.get(cp.side, 0))
        out.routes = {s.label: default.get(s.label, "hitch") for s in look}
        if cp.concept and cp.concept["others"] != "default":
            out.routes.update({lab: cp.concept["others"] for lab in option.free})
        out.routes.update({lab: job for lab, job in option.core.items() if CC.allowed(job)})      # carry / lead / fake ne sont pas des routes
        out.routes.update(cp.changes)
        out.routes.update({lab: "block" for lab in report.covered})          # un joueur couvert n'a pas le droit de recevoir
        # un tracé dessiné se résout pour le joueur précis : « vers l'intérieur » d'un back dans l'axe = à l'opposé du côté du concept
        inward = lambda lab: (-1 if out.at[lab][1] > 0 else 1) if abs(out.at[lab][1]) > 0.1 else (-1 if cp.side == "left" else 1)  # noqa: E731
        out.routes = {lab: G.absolute_path(r, inward(lab)) for lab, r in out.routes.items()}
        out.core = {lab: G.absolute_path(r, inward(lab)) for lab, r in out.core.items()}
        if cp.concept:
            reads = [lab for lab in option.core if out.routes[lab] != "block"] + [lab for lab in option.free if out.routes[lab] != "block"]
            out.concept = CC.pass_concept(cp.concept, tuple(reads))
    if not out.errors:
        _called(cp, out, bool(CE.Look({s.label: s for s in look}, report, cp.snap).runners()))
    return out


def design_strength(cp: CustomPlay) -> int:
    """Côté fort du jeu tel qu'il est dessiné, une fois le shift joué (+1 gauche, -1 droite, 0 équilibré)."""
    return G.strength_side([SimpleNamespace(group=s.group, y=s.dy) for s in cp.aligned], 0.0)


def _flip_id(play_id: str) -> str:
    for a, b in (("_left", "_right"), ("_right", "_left")):
        if play_id.endswith(a):
            return play_id[:-len(a)] + b
    return play_id


def mirror_path(route: str) -> str:
    """Un tracé « abs: » (vers la gauche) retourné ; les autres se lisent depuis le côté du receveur."""
    if not route.startswith("abs:"):
        return route
    settle = "!" if route.endswith("!") else ""
    pts = (p.split(",") for p in route[4:].rstrip("!").split(";"))
    return "abs:" + ";".join(f"{dx},{0.0 - float(d):g}" for dx, d in pts) + settle


def oriented(cp: CustomPlay, strength: Optional[str]) -> Built:
    """
    Le jeu monté, côté fort du côté demandé (« left » / « right » ; None : tel que dessiné). Tout se retourne ensemble : places, shift, motion, tracés, sens de la
    course, protection. Chaque joueur garde son étiquette, donc son rôle.
    """
    from FootballEngine import motions as MO
    built = build(cp)
    built.motion = cp.motion
    base = design_strength(cp)
    if not built.legal or strength not in G.STRENGTHS or base == 0 or base == (1 if strength == "left" else -1):
        return built
    concept = built.concept
    if concept is not None and cp.kind == "run":
        concept = replace(concept, side=_flip_id(f"_{concept.side}")[1:], aim=None if concept.aim is None else -concept.aim,
                          pullers=tuple(RUN.flipped(x) for x in concept.pullers), kick=RUN.flipped(concept.kick), jobs={RUN.flipped(x): job for x, job in concept.jobs.items()},
                          rules={RUN.flipped(x): r for x, r in concept.rules.items()})
    elif concept is not None and concept.protection.startswith(PROT.CUSTOM + ":"):
        concept = replace(concept, protection=_flip_id(concept.protection.split(":")[1]).join(concept.protection.split(concept.protection.split(":")[1])))
    if cp.protect and concept is not None:                  # la protection appelée à la feuille nomme un côté du terrain : elle ne se retourne pas avec le jeu
        concept = replace(concept, protection=cp.protect)
    turn = lambda places: {lab: (dx, 0.0 - dy) for lab, (dx, dy) in places.items()}      # noqa: E731
    return replace(built, spots=turn(built.spots), start=turn(built.start), at=turn(built.at), motion=MO.mirrored(cp.motion), concept=concept, mirrored=True,
                   boot_side=-(built.boot_side or G.BOOT_SIDE), routes={lab: mirror_path(r) for lab, r in built.routes.items()}, core={lab: mirror_path(r) for lab, r in built.core.items()})


def run_id(cp: CustomPlay, built: Built) -> str:
    """La course de base à jouer sur le terrain pour ce jeu monté."""
    return _flip_id(cp.play) if built.mirrored else cp.play
