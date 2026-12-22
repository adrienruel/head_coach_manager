"""
Jeu personnalisé par le joueur : un jeu existant, joué depuis sa propre formation, avec les tracés des joueurs hors noyau modifiés.

Le noyau vient de concept_eligibility (par position réelle) et s'impose au jeu de base ; le joueur ne touche que les joueurs libres.
Le jeu garde l'identifiant du jeu de base : même maîtrise, mêmes recalages. Seul le moteur 2D tient compte de la formation et des tracés ;
le moteur abstrait joue le jeu de base.

Les étiquettes des joueurs sont celles du moteur (RB, FB, Y, Y2, H, X, Z, SL...) : voir labels().
"""
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Dict, List, Optional, Tuple

from FootballEngine import route_tree as RT, run_blocks as BLK
from FootballEngine import concept_eligibility as CE, concepts as C, custom_concept as CC, custom_formation as CF, custom_run as RUN, geometry as G, plays2d
from FootballEngine.playbook import OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS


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

    @property
    def kind(self) -> str:
        return "run" if self.play in RUN_PLAYS else "pass"


@dataclass
class Built:
    errors: List[str] = field(default_factory=list)
    spots: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    routes: Dict[str, str] = field(default_factory=dict)        # vide pour une course
    core: Dict[str, str] = field(default_factory=dict)
    free: List[str] = field(default_factory=list)               # tracés modifiables
    concept: Optional[object] = None                            # PassConcept d'un concept du joueur (None : jeu du livre)

    @property
    def legal(self) -> bool:
        return not self.errors


def to_dict(cp: CustomPlay) -> dict:
    extra = {"concept": cp.concept} if cp.concept else {}
    if cp.motion:
        extra["motion"] = cp.motion
    return {**extra, "play": cp.play, "personnel": cp.personnel, "snap": cp.snap, "side": cp.side, "choice": cp.choice, "changes": dict(cp.changes),
            "spots": [[s.label, s.group, s.dx, s.dy] for s in cp.spots]}


def from_dict(d: dict) -> CustomPlay:
    spots = tuple(CF.Spot(str(lab), str(group), float(dx), float(dy)) for lab, group, dx, dy in d["spots"])
    concept = CC.clean(d["concept"]) if d.get("concept") else None
    cp = CustomPlay(CC.base_play(concept) if concept else str(d["play"]), str(d["personnel"]), str(d["snap"]), spots, str(d.get("side") or "left"),
                    {str(k): str(v) for k, v in (d.get("changes") or {}).items()}, int(d.get("choice") or 0), concept,
                    str(d["motion"]) if d.get("motion") else None)
    if cp.play not in PASS_CONCEPTS and cp.play not in RUN_PLAYS or cp.personnel not in OFF_PERSONNEL:
        raise ValueError(f"unknown play or personnel: {cp.play} {cp.personnel}")
    return cp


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
    ok, why = MO.compatible(cp.motion, None, cp.personnel, cp.kind)
    if not ok:
        return why
    n = OFF_PERSONNEL[cp.personnel]
    mk = lambda k: [SimpleNamespace() for _ in range(k)]  # noqa: E731
    unit = SimpleNamespace(ol=mk(5), qb=SimpleNamespace(), rbs=mk(n.rb), tes=mk(n.te), wrs=mk(n.wr))
    slots = G.offense_alignment(unit, cp.snap, 30.0, G.MID, {s.label: (s.dx, s.dy) for s in cp.spots})
    ok, why = presnap2d.applicable(slots, cp.motion, 30.0, G.MID)
    return "" if ok else why


def _fits(cp: CustomPlay, option: CE.Option) -> bool:
    """L'option du concept correspond-elle à ce que le moteur sait faire avec ce jeu ?"""
    if option.side != cp.side:
        return False
    if cp.kind == "run":
        wrong_side = cp.play.endswith(("_left", "_right")) and option.side != "both" and not cp.play.endswith("_" + option.side)
        return not wrong_side and all(lab == "RB" for lab, job in option.core.items() if job == "carry")     # le moteur donne au RB
    if C.PLAY_CONCEPT[cp.play] == "screens":                  # l'écran du noyau doit être celui du jeu (au back, bulle, tunnel)
        return bool(set(option.core.values()) & set(plays2d.SCREEN_ROUTES) & set(G.CONCEPT_ROUTES[cp.play].values()))
    if cp.play in plays2d.BOOT_CONCEPTS and option.side != "both":      # le QB sort toujours du même côté (G.BOOT_SIDE)
        return option.side == ("left" if G.BOOT_SIDE > 0 else "right")
    return True


def build(cp: CustomPlay) -> Built:
    """Vérifie le jeu et calcule positions et tracés ; rien n'est corrigé en silence."""
    out = Built()
    table = RUN_PLAYS if cp.kind == "run" else PASS_CONCEPTS
    if cp.concept and CC.is_run(cp.concept) != (cp.kind == "run"):
        out.errors.append("the concept and its base play do not match")
        return out
    if cp.play not in table or not plays2d.supports(cp.kind, cp.play) or (cp.kind == "run" and RUN_PLAYS[cp.play].rpo):
        out.errors.append(f"play cannot be customised: {cp.play}")
        return out
    report = CF.validate(cp.spots, cp.personnel, cp.snap)
    if not report.legal:
        out.errors += report.errors
        return out
    if {s.label: s.group for s in cp.spots} != labels(cp.personnel):
        out.errors.append(f"player labels must be {labels(cp.personnel)}")
        return out
    if cp.kind == "run" and not cp.concept and OFF_PERSONNEL[cp.personnel].rb < RUN_PLAYS[cp.play].min_rb:
        out.errors.append(f"{cp.play} needs {RUN_PLAYS[cp.play].min_rb} running backs")
        return out
    if cp.motion:
        problem = _motion_problem(cp)
        if problem:
            out.errors.append(f"motion not possible: {problem}")
            return out

    if cp.concept:
        family = cp.concept["name"]
        found = CC.eligibility(cp.concept, cp.spots, cp.personnel, cp.snap)
        options = [o for o in found.options if o.side == cp.side]
    else:
        family = C.PLAY_CONCEPT[cp.play]
        found = CE.eligibility(cp.spots, cp.personnel, cp.snap)[family]
        options = [o for o in found.options if _fits(cp, o)]
    if not 0 <= cp.choice < len(options):
        out.errors.append(f"{family} is not possible on side {cp.side}: {found.reason or 'no matching option'}")
        return out
    option = options[cp.choice]
    out.spots = {s.label: (s.dx, s.dy) for s in cp.spots}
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
        carrier = RUN.carrier_of(cp.concept, CE.Look({s.label: s for s in cp.spots}, report, cp.snap))
        out.free = [lab for lab in option.free if lab != carrier]
        out.concept = RUN.play(cp.concept, CC.concept_id(cp.concept), cp.side, option.core)
    group = {s.label: s.group for s in cp.spots}
    if cp.kind == "run" and cp.concept and out.concept is not None:
        for lab, job in out.concept.jobs.items():
            if lab in group and not BLK.can(job, group[lab]):
                out.errors.append(f"{lab} ({group[lab]}) cannot take the assignment: {BLK.TASKS[job][0]}")
    for lab, route in cp.changes.items():
        if RT.blocks_first(route) and group.get(lab) == "WR":
            out.errors.append(f"{lab} is a wide receiver: only tight ends and backs can block then release")
    if cp.concept and cp.concept.get("others", "default") != "default" and RT.blocks_first(cp.concept["others"]):
        out.errors.append("block then release cannot be the route of all the other players")
    if cp.kind == "pass" and not out.errors:
        default = G.CONCEPT_ROUTES.get(cp.play, G.CONCEPT_ROUTES["short"])
        out.routes = {s.label: default.get(s.label, "hitch") for s in cp.spots}
        if cp.concept and cp.concept["others"] != "default":
            out.routes.update({lab: cp.concept["others"] for lab in option.free})
        out.routes.update({lab: job for lab, job in option.core.items() if CC.allowed(job)})      # carry / lead / fake ne sont pas des routes
        out.routes.update(cp.changes)
        out.routes.update({lab: "block" for lab in report.covered})          # un joueur couvert n'a pas le droit de recevoir
        # un tracé dessiné se résout pour le joueur précis : « vers l'intérieur » d'un back dans l'axe = à l'opposé du côté du concept
        inward = lambda lab: (-1 if out.spots[lab][1] > 0 else 1) if abs(out.spots[lab][1]) > 0.1 else (-1 if cp.side == "left" else 1)  # noqa: E731
        out.routes = {lab: G.absolute_path(r, inward(lab)) for lab, r in out.routes.items()}
        out.core = {lab: G.absolute_path(r, inward(lab)) for lab, r in out.core.items()}
        if cp.concept:
            reads = [lab for lab in option.core if out.routes[lab] != "block"] + [lab for lab in option.free if out.routes[lab] != "block"]
            out.concept = CC.pass_concept(cp.concept, tuple(reads))
    return out
