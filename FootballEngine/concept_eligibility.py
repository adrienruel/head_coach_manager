"""
Quels concepts une formation permet. Le noyau d'un concept est décrit par la position réelle (côté, #1 / #2 / #3 depuis la touche, backs),
pas par l'étiquette (X, Z, SL) : il reste juste sur une formation créée par le joueur.

Ajouter un concept = écrire une règle et l'inscrire dans RULES. Une règle reçoit le Look et rend (options, raison du refus).
"""
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Sequence, Tuple

from FootballEngine import custom_formation as CF

MESH_MAX_SPLIT = 12.0      # au-delà, un drag met trop de temps à atteindre le croisement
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
        # le flat : le #3, sinon un back (un back dans l'axe peut sortir des deux côtés, un back décalé seulement du sien)
        sign = 1 if side == "left" else -1
        flats = nums[2:3] or [b for b in look.report.backs if sign * look.spots[b].dy >= 0]
        out += [look.option(side, {nums[1]: "stick", flat: "flat"}) for flat in flats]
    return out, "" if out else "needs two receivers on one side plus a third receiver or a back to that side"


def _verticals(look: Look) -> Tuple[List[Option], str]:
    left, right = (look.report.numbers[s] for s in SIDES)
    if not left or not right or len(left) + len(right) < 4:
        return [], "needs four receivers split out, with at least one on each side"
    core = {nums[0]: "go" for nums in (left, right)}                       # les deux #1 à l'extérieur
    inner = sorted(left[1:] + right[1:], key=lambda lab: abs(look.spots[lab].dy))
    core.update({lab: "seam" for lab in inner[:2]})
    return [look.option("both", core)], ""


RULES: Dict[str, Callable[[Look], Tuple[List[Option], str]]] = {"mesh": _mesh, "smash": _smash, "stick": _stick, "verticals": _verticals}


def eligibility(spots: Sequence[CF.Spot], personnel: str, snap: str) -> Dict[str, Eligibility]:
    """Éligibilité de chaque concept ; une formation illégale n'en permet aucun."""
    report = CF.validate(spots, personnel, snap)
    if not report.legal:
        return {cid: Eligibility(reason="illegal formation: " + "; ".join(report.errors)) for cid in RULES}
    look = Look({s.label: s for s in spots}, report)
    return {cid: Eligibility(*rule(look)) for cid, rule in RULES.items()}
