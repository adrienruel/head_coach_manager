"""
Formations créées par le joueur : légalité de l'alignement, receveurs éligibles et numérotation (#1, #2, #3 depuis la touche).

Les cinq OL et le QB sont fixes (le QB selon le snap) ; le joueur place les cinq autres. Positions relatives au ballon :
    dx = profondeur (négatif = derrière la ligne de mêlée), dy = latéral (positif = gauche de l'attaque).

Plus strict que geometry.alignment_problems, qui ne contrôle que des formations écrites à la main : ici les données viennent du joueur,
rien n'est corrigé en silence (pas de geometry._legalize).
"""
import math
from dataclasses import dataclass, field
from typing import Dict, List, Sequence

from FootballEngine import geometry as G
from FootballEngine.playbook import OFF_PERSONNEL, SNAPS, STANDARD_PERSONNEL

LINE_FRONT, LINE_BACK = -0.2, -1.0     # sur la ligne : LINE_BACK <= dx <= LINE_FRONT
BACKFIELD_FRONT = -1.2                 # en retrait : dx <= BACKFIELD_FRONT (entre les deux : ambigu, refusé)
MAX_DEPTH = -12.0
MAX_WIDTH = 22.0                       # tient dans le terrain quel que soit le hash mark
MIN_SPACING = 1.0
TACKLE_BOX = 5.0                       # sur la ligne : au-delà des tackles ; en retrait à l'intérieur : un back


@dataclass(frozen=True)
class Spot:
    label: str       # identifiant unique (X, Z, SL, Y, RB...)
    group: str       # WR, TE ou RB
    dx: float
    dy: float

    @property
    def on_line(self) -> bool:
        return self.dx >= LINE_BACK


@dataclass
class Report:
    errors: List[str] = field(default_factory=list)
    eligible: List[str] = field(default_factory=list)
    covered: List[str] = field(default_factory=list)                    # sur la ligne mais pas à l'extrémité : ne peut pas recevoir
    numbers: Dict[str, List[str]] = field(default_factory=dict)         # « left » / « right » -> étiquettes, #1 d'abord
    backs: List[str] = field(default_factory=list)

    @property
    def legal(self) -> bool:
        return not self.errors


def validate(spots: Sequence[Spot], personnel: str, snap: str) -> Report:
    """Rapport complet ; les listes d'éligibilité ne sont remplies que pour une formation légale."""
    report = Report()
    err = report.errors
    if personnel not in STANDARD_PERSONNEL:                         # les formations du joueur s'alignent à cinq linemen
        err.append(f"unknown personnel: {personnel}")
    if snap not in SNAPS:
        err.append(f"unknown snap: {snap}")
    if len(spots) != 5:
        err.append(f"5 players to place, got {len(spots)}")
    labels = [s.label for s in spots]
    if len(set(labels)) != len(labels):
        err.append("duplicate player label")
    if not all(math.isfinite(s.dx) and math.isfinite(s.dy) for s in spots):
        err.append("position is not a number")
    if err:
        return report

    p = OFF_PERSONNEL[personnel]
    for group, wanted in (("RB", p.rb), ("TE", p.te), ("WR", p.wr)):
        got = sum(s.group == group for s in spots)
        if got != wanted:
            err.append(f"personnel {personnel} needs {wanted} {group}, got {got}")

    for s in spots:
        if s.dx > LINE_FRONT:
            err.append(f"{s.label} is offside")
        elif BACKFIELD_FRONT < s.dx < LINE_BACK:
            err.append(f"{s.label} is neither on the line nor in the backfield")
        elif s.dx < MAX_DEPTH:
            err.append(f"{s.label} is too deep")
        if abs(s.dy) > MAX_WIDTH:
            err.append(f"{s.label} is out of bounds")
        if s.on_line and abs(s.dy) < TACKLE_BOX:
            err.append(f"{s.label} is on the line inside the tackles")

    fixed = [(lab, -0.5 if lab == "C" else -0.8, y) for lab, y in zip(G.OL_LABELS, G.OL_Y)]
    fixed.append(("QB", G.QB_SPOT[snap], 0.0))
    placed = [(s.label, s.dx, s.dy) for s in spots]
    for i, (a, ax, ay) in enumerate(placed):
        for b, bx, by in fixed + placed[i + 1:]:
            if math.hypot(ax - bx, ay - by) < MIN_SPACING:
                err.append(f"{a} overlaps {b}")

    on = [s for s in spots if s.on_line]
    if len(on) + 5 < 7:
        err.append(f"{len(on) + 5} players on the line, 7 needed")
    ends = []
    for name, sign in (("left", 1), ("right", -1)):
        side = [s for s in on if sign * s.dy > 0]
        if side:
            ends.append(max(side, key=lambda s: sign * s.dy).label)
        else:
            err.append(f"no eligible end on the {name} side")
    if err:
        return report

    report.covered = [s.label for s in on if s.label not in ends]
    open_ = [s for s in spots if s.label not in report.covered]
    report.eligible = [s.label for s in open_]
    backs = [s for s in open_ if not s.on_line and abs(s.dy) <= TACKLE_BOX]
    report.backs = [s.label for s in backs]
    for name, sign in (("left", 1), ("right", -1)):
        side = [s for s in open_ if s not in backs and sign * s.dy > 0]
        report.numbers[name] = [s.label for s in sorted(side, key=lambda s: (-sign * s.dy, -s.dx))]
    return report
