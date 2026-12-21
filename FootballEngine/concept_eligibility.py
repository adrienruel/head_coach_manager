"""
Quels concepts une formation permet. Le noyau d'un concept est décrit par la position réelle (côté, #1 / #2 / #3 depuis la touche, backs),
pas par l'étiquette (X, Z, SL) : il reste juste sur une formation créée par le joueur.

Ajouter un concept = écrire une règle et l'inscrire dans RULES. Une règle reçoit le Look et rend (options, raison du refus).
"""
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Sequence, Tuple

from FootballEngine import custom_formation as CF

MESH_MAX_SPLIT = 12.0      # au-delà, un drag met trop de temps à atteindre le croisement
WIDE_SPLIT = 10.0          # à partir d'ici, un receveur a la place de jouer vers la touche ou vers le poteau
RUB_MAX_GAP = 7.0          # écart maximal entre deux receveurs pour qu'un croisement gêne la défense
SIDES = ("left", "right")


@dataclass
class Option:
    side: str                      # « left », « right » ou « both »
    core: Dict[str, str]           # étiquette -> route obligatoire
    free: List[str]                # joueurs hors noyau (tracé modifiable)


@dataclass
class Eligibility:
    options: List[Option] = field(default_factory=list)
    reason: str = ""               # rempli quand il n'y a aucune option

    @property
    def eligible(self) -> bool:
        return bool(self.options)


@dataclass
class Look:
    spots: Dict[str, CF.Spot]
    report: CF.Report

    def flats(self, side: str) -> List[str]:
        """Qui peut aller au flat de ce côté : le #3, sinon un back (un back dans l'axe sort des deux côtés, un back décalé seulement du sien)."""
        sign = 1 if side == "left" else -1
        return self.report.numbers[side][2:3] or [b for b in self.report.backs if sign * self.spots[b].dy >= 0]

    def width(self, label: str) -> float:
        return abs(self.spots[label].dy)

    def option(self, side: str, core: Dict[str, str]) -> Option:
        return Option(side, core, [label for label in self.spots if label not in core])


def _mesh(look: Look) -> Tuple[List[Option], str]:
    inside = {}
    for side in SIDES:
        near = [lab for lab in look.report.numbers[side] if abs(look.spots[lab].dy) <= MESH_MAX_SPLIT]
        if not near:
            return [], f"no receiver close enough to the line's middle on the {side} side to run a drag"
        inside[side] = near[-1]
    return [look.option("both", {inside["left"]: "drag", inside["right"]: "drag"})], ""


def _smash(look: Look) -> Tuple[List[Option], str]:
    out = [look.option(side, {nums[0]: "hitch", nums[1]: "corner"})
           for side, nums in ((s, look.report.numbers[s]) for s in SIDES) if len(nums) >= 2]
    return out, "" if out else "needs two receivers on the same side"


def _stick(look: Look) -> Tuple[List[Option], str]:
    out = []
    for side in SIDES:
        nums = look.report.numbers[side]
        if len(nums) < 2:
            continue
        out += [look.option(side, {nums[1]: "stick", flat: "flat"}) for flat in look.flats(side)]
    return out, "" if out else "needs two receivers on one side plus a third receiver or a back to that side"


def _verticals(look: Look) -> Tuple[List[Option], str]:
    left, right = (look.report.numbers[s] for s in SIDES)
    if not left or not right or len(left) + len(right) < 4:
        return [], "needs four receivers split out, with at least one on each side"
    core = {nums[0]: "go" for nums in (left, right)}                       # les deux #1 à l'extérieur
    inner = sorted(left[1:] + right[1:], key=lambda lab: abs(look.spots[lab].dy))
    core.update({lab: "seam" for lab in inner[:2]})
    return [look.option("both", core)], ""


def _per_side(look: Look, build: Callable[[str, List[str]], List[Dict[str, str]]], reason: str) -> Tuple[List[Option], str]:
    out = [look.option(side, core) for side in SIDES for core in build(side, look.report.numbers[side])]
    return out, "" if out else reason


def _slant(look):
    # slant / flat : le #1 rentre, un partenaire (#2 ou back) attire le défenseur vers la touche
    return _per_side(look, lambda side, n: [{n[0]: "slant", f: "flat"} for f in (n[1:2] or look.flats(side))] if n else [],
                     "needs a receiver plus a second receiver or a back to the same side")


def _hitch_curl(look):
    left, right = (look.report.numbers[s] for s in SIDES)
    if not left or not right:
        return [], "needs a receiver on each side"
    return [look.option("both", {left[0]: "curl", right[0]: "curl"})], ""


def _out_routes(look):
    return _per_side(look, lambda side, n: [{n[0]: "deep_out"}] if n and look.width(n[0]) >= WIDE_SPLIT else [],
                     "needs a receiver split wide")


def _texas(look):
    def build(side, n):
        sign = 1 if side == "left" else -1
        backs = [b for b in look.report.backs if sign * look.spots[b].dy >= 0]
        return [{b: "angle", n[-1]: "seam"} for b in backs] if n else []
    return _per_side(look, build, "needs a back and a receiver to the same side")


def _hi_lo(look):
    return _per_side(look, lambda side, n: [{n[0]: "curl", n[1]: "flat"}] if len(n) >= 2 else [],
                     "needs two receivers on the same side")


def _option_routes(look):
    def build(side, n):
        inside = [lab for i, lab in enumerate(n) if i > 0 or look.width(lab) <= MESH_MAX_SPLIT]
        return [{lab: "y_opt"} for lab in inside]
    return _per_side(look, build, "needs an inside receiver")


def _rub(look):
    return _per_side(look, lambda side, n: [{n[0]: "out", n[1]: "slant"}]
                     if len(n) >= 2 and look.width(n[0]) - look.width(n[1]) <= RUB_MAX_GAP else [],
                     "needs two receivers close together on the same side")


def _yankee(look):
    def build(side, n):
        other = look.report.numbers["right" if side == "left" else "left"]
        return [{n[0]: "post", other[-1]: "deep_cross"}] if n and other and look.width(n[0]) >= WIDE_SPLIT else []
    return _per_side(look, build, "needs a wide receiver for the post and a receiver on the other side to cross")


def _spacing(look):
    return _per_side(look, lambda side, n: [{n[0]: "corner", n[1]: "out", f: "flat"} for f in look.flats(side)] if len(n) >= 2 else [],
                     "needs three receiving threats to the same side")


def _crossers(look):
    return _per_side(look, lambda side, n: [{n[0]: "dig", n[1]: "drag"}] if len(n) >= 2 else [],
                     "needs two receivers on the same side")


def _dig(look):
    return _per_side(look, lambda side, n: [{n[0]: "dig", n[1]: "seam"}] if len(n) >= 2 else [],
                     "needs two receivers on the same side")


def _post(look):
    return _per_side(look, lambda side, n: [{n[0]: "post"}] if n and look.width(n[0]) >= WIDE_SPLIT else [],
                     "needs a receiver split wide")


def _backs(look):
    out = [look.option("both", {back: "flat"}) for back in look.report.backs]
    return out, "" if out else "needs a back in the backfield"


RULES: Dict[str, Callable[[Look], Tuple[List[Option], str]]] = {
    "mesh": _mesh, "smash": _smash, "stick": _stick, "verticals": _verticals, "slant": _slant, "hitch_curl": _hitch_curl,
    "out_routes": _out_routes, "texas": _texas, "hi_lo": _hi_lo, "option_routes": _option_routes, "rub": _rub, "yankee": _yankee,
    "spacing": _spacing, "crossers": _crossers, "dig": _dig, "post": _post, "backs": _backs,
}


def eligibility(spots: Sequence[CF.Spot], personnel: str, snap: str) -> Dict[str, Eligibility]:
    """Éligibilité de chaque concept ; une formation illégale n'en permet aucun."""
    report = CF.validate(spots, personnel, snap)
    if not report.legal:
        return {cid: Eligibility(reason="illegal formation: " + "; ".join(report.errors)) for cid in RULES}
    look = Look({s.label: s for s in spots}, report)
    return {cid: Eligibility(*rule(look)) for cid, rule in RULES.items()}
