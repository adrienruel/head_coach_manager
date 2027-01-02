"""
Géométrie du terrain pour le moteur 2D : alignements de départ, routes des receveurs, zones des couvertures.

Repère (décisions de cadrage 2D-0) :
    x = yard line absolue 0-100 (comme Situation.yard_line) : l'attaque va toujours vers les x croissants, l'en-but adverse est à x = 100 ;
    y = largeur 0-53,3 ; « gauche » de l'attaque = y croissants (le renderer retourne la vue à l'affichage).
Les données sont des tables lisibles (décalages en yards par rapport au ballon) : ajouter une formation, une route ou une couverture = une entrée.
Aucune dépendance graphique ni aléatoire : les mêmes entrées donnent toujours le même alignement.
"""
import random
from FootballEngine.playbook import CUSTOM_FRONT_SPOTS
from FootballEngine import custom_coverage as CC
from FootballEngine.run_schemes import attached
from FootballEngine.playbook import CUSTOM_COVERAGE_DEFS
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

FIELD_W = 160.0 / 3.0                 # 53,33 yards
MID = FIELD_W / 2.0
HASH_LO, HASH_HI = 23.58, 29.75       # hash marks NFL (yards depuis la ligne de touche droite)
NUMBERS_IN = 12.0                     # les receveurs extérieurs s'alignent sur les numéros


@dataclass
class Slot:
    player: object        # roster.Player
    label: str            # LT, LG, C, X, Z, SL, Y, RB, FB, QB / LE, DT, MLB, CB1, FS...
    group: str            # OL QB RB WR TE / DL LB CB S
    x: float
    y: float
    side: int = 0         # +1 = à gauche du ballon (y croissants), -1 = à droite
    book: Optional[Tuple[float, float]] = None      # place dessinée, quand il s'est aligné à côté (stance)


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def snap_y(y: float) -> float:
    """Le ballon est replacé entre les hash marks."""
    return clamp(y, HASH_LO, HASH_HI)


# ----------------------------------------------------------------------------- attaque
OL_LABELS = ("LT", "LG", "C", "RG", "RT")
OL_Y = (4.2, 2.1, 0.0, -2.1, -4.2)            # LT à gauche (y croissants)
QB_SPOT = {"under_center": -1.0, "shotgun": -5.0, "pistol": -4.0, "split_back": -1.0, "heavy": -1.0, "trips": -5.0, "bunch": -5.0,
           "off_balanced": -1.0, "empty": -5.0, "doubles": -5.0, "ace": -1.0, "offset_i": -1.0, "wing": -1.0, "trey": -4.0,
           "i_form": -1.0, "weak_i": -1.0, "twins": -1.0, "six_ol": -1.0, "tackle_over": -1.0}
# backs : (dx, dy) par formation, pour 1 ou 2 backs (le 2e est le fullback / H-back)
BACKS = {
    "under_center": ((-7.0, 0.0), (-4.5, 0.0)),
    "shotgun": ((-5.2, -1.8), (-5.2, 1.8)),
    "pistol": ((-7.0, 0.0), (-4.2, -2.2)),
    "split_back": ((-6.0, -2.4), (-6.0, 2.4)),         # deux backs côte à côte derrière les guards / tackles
    "heavy": ((-6.0, 0.0), (-3.6, 0.0)),               # fullback collé derrière le QB, running back derrière lui
    "six_ol": ((-7.0, 0.0), (-4.5, 0.0)),
    "tackle_over": ((-7.0, 0.0), (-4.5, 0.0)),
    "trips": ((-5.2, -1.8), (-5.2, 1.8)),
    "bunch": ((-5.2, -1.8), (-5.2, 1.8)),
    "off_balanced": ((-7.0, 0.0), (-4.5, 0.0)),
    "empty": ((-1.2, -12.5), (-1.2, 12.5)),            # le back s'aligne en receveur, à droite (un seul back possible)
    "doubles": ((-5.2, -1.8), (-5.2, 1.8)),
    "ace": ((-7.0, 0.0), (-4.5, 0.0)),
    "offset_i": ((-7.0, 0.0), (-4.5, -1.8)),           # fullback décalé derrière le tackle droit
    "wing": ((-7.0, 0.0), (-1.6, -8.6)),               # le fullback est l'« aile » : en retrait, à l'extérieur du TE aligné en ligne
    "trey": ((-7.0, 0.0), (-4.2, -2.2)),
    "i_form": ((-7.0, 0.0), (-4.5, 0.0)),
    "weak_i": ((-7.0, 0.0), (-4.5, 1.8)),             # fullback décalé du côté faible (gauche)
    "twins": ((-7.0, 0.0), (-4.5, 0.0)),
}
TE_SPOTS = ((-1.0, -6.4, "Y"), (-1.0, 6.4, "Y2"), (-1.6, -7.8, "H"))          # inline droite, inline gauche, wing droite
# tight ends de formations spéciales : off balanced (le premier à la place du tackle parti : TE G C G T T, les suivants au-delà des deux tackles), wing (TE en aile), trey (TE côté receveurs)
TE_FORMATION_SPOTS = {
    "off_balanced": ((-1.0, 4.3, "Y"), (-1.0, -8.6, "Y2"), (-1.6, -10.0, "H")),
    "wing": ((-1.0, -6.4, "Y"), (-1.0, 6.4, "Y2"), (-1.6, 7.8, "H")),
    "trey": ((-1.0, 6.4, "Y"), (-1.0, -6.4, "Y2"), (-1.6, -7.8, "H")),
}
# ligne offensive : le tackle gauche passe à droite quand la ligne est déséquilibrée (LT, LG, C, RG, RT)
OL_Y_FORMATION = {"off_balanced": (-6.3, 2.1, 0.0, -2.1, -4.2)}


# receveurs de formations spéciales, dans l'ordre des étiquettes X, Z, SL, SR, SL2 : (dx, dy par rapport au ballon) ; None = place habituelle.
# trips : trois receveurs à gauche (le TE reste à droite) ; bunch : trois receveurs groupés à gauche, en triangle serré.
WR_FORMATION_SPOTS = {
    "trips": {"X": "wide_left", "Z": (-1.2, 6.6), "SL": (-1.2, 10.4), "SR": "wide_right", "SL2": (-1.2, -8.5)},
    "bunch": {"X": (-0.4, 10.4), "Z": (-1.6, 8.6), "SL": (-1.6, 12.2), "SR": "wide_right", "SL2": (-1.2, -8.5)},
    "doubles": {"X": "wide_left", "Z": "wide_right", "SL": (-1.2, 8.5), "SR": (-1.2, -8.5), "SL2": (-1.2, 13.5)},      # 2x2 : un extérieur et un slot de chaque côté
    "empty": {"X": "wide_left", "Z": "wide_right", "SL": (-1.2, 9.0), "SR": (-1.2, -8.5), "SL2": (-1.2, 14.0)},
    "twins": {"X": "wide_left", "Z": "wide_right", "SL": (-1.2, 8.5), "SR": (-1.2, -10.5), "SL2": (-1.2, 13.5)},       # X et slot à gauche, Z seul à droite
    "trey": {"X": "wide_left", "Z": (-1.2, 10.8), "SL": "wide_right", "SR": (-1.2, -8.5), "SL2": (-1.2, -13.0)},      # TE + 2 WR à gauche
}


def _wr_spots(n_wr: int, n_te: int, ball_y: float, formation: str = "shotgun") -> List[Tuple[float, float, str]]:
    """X à gauche sur la ligne, Z à droite en retrait, puis les slots (côté opposé au TE d'abord) ; trips / bunch regroupent trois receveurs à gauche."""
    left_wide, right_wide = FIELD_W - NUMBERS_IN, NUMBERS_IN
    spots = [(-0.4, left_wide - ball_y, "X"), (-1.2, right_wide - ball_y, "Z")]
    slot_l, slot_r = (-1.2, 8.5, "SL"), (-1.2, -8.5, "SR")
    spots += [slot_l, slot_r, (-1.2, 13.5, "SL2")]
    special = WR_FORMATION_SPOTS.get(formation)
    if special:
        wide = {"wide_left": (-0.4, left_wide - ball_y), "wide_right": (-1.2, right_wide - ball_y)}
        spots = [(*(wide[special[lab]] if isinstance(special[lab], str) else special[lab]), lab) for lab in ("X", "Z", "SL", "SR", "SL2")]
    if formation == "off_balanced":            # le TE finit la ligne du côté faible : X recule d'un pas pour ne pas le couvrir
        spots = [(-1.2, dy, lab) if lab == "X" else (dx, dy, lab) for dx, dy, lab in spots]
    return spots[:n_wr]


def _on_line(s: Slot, los: float) -> bool:
    return s.x >= los - 1.0


def _legalize(slots: List[Slot], los: float, ball_y: float) -> None:
    """
    Règles d'alignement : au moins 7 joueurs sur la ligne de mêlée, et l'homme qui termine la ligne de chaque côté doit être éligible (receveur ou TE,
    jamais un lineman). Un receveur placé en retrait (flanker, slot) monte sur la ligne quand il manque un homme ou une extrémité.
    """
    def promote(s):
        s.x = los - (0.4 if s.group == "WR" else 1.0)

    for sign in (1, -1):
        side = [s for s in slots if _on_line(s, los) and sign * (s.y - ball_y) > 0]
        if side and max(side, key=lambda s: sign * (s.y - ball_y)).group == "OL" or not side:
            cands = [s for s in slots if s.group in ("WR", "TE") and not _on_line(s, los) and sign * (s.y - ball_y) > 4.0]
            if cands:
                promote(max(cands, key=lambda s: sign * (s.y - ball_y)))
    while sum(1 for s in slots if _on_line(s, los)) < 7:
        cands = [s for s in slots if s.group in ("WR", "TE") and not _on_line(s, los)]
        if not cands:
            break
        promote(max(cands, key=lambda s: abs(s.y - ball_y)))


def alignment_problems(slots: Sequence[Slot], los: float, ball_y: float = MID) -> List[str]:
    """Infractions d'alignement (liste vide = formation légale) : 7 sur la ligne, 4 au plus en retrait, extrémités éligibles."""
    on = [s for s in slots if _on_line(s, los)]
    bad = []
    if len(on) < 7:
        bad.append(f"{len(on)} players on the line")
    if len(slots) - len(on) > 4:
        bad.append("more than 4 players off the line")
    for sign in (1, -1):
        side = [s for s in on if sign * (s.y - ball_y) > 0]
        if side and max(side, key=lambda s: sign * (s.y - ball_y)).group == "OL":
            bad.append("end man on the line ineligible")
    return bad


_MIRROR_LABELS = {"X": "Z", "Z": "X", "SL": "SR", "SR": "SL"}            # les receveurs changent de côté ; la ligne reste en place (un tackle gauche ne joue pas à droite)
STRENGTHS = ("left", "right")


def strength_side(slots: Sequence[Slot], ball_y: float) -> int:
    """Côté fort d'un alignement (+1 gauche, -1 droite, 0 équilibré) : celui qui a le plus de tight ends (3), de receveurs (1) puis de backs (0,5)."""
    score = {1: 0.0, -1: 0.0}
    for s in slots:
        if s.group in ("TE", "WR", "RB") and abs(s.y - ball_y) >= 0.9:
            score[1 if s.y > ball_y else -1] += {"TE": 3.0, "WR": 1.0, "RB": 0.5}[s.group]
    ol = [1 if s.y > ball_y else -1 for s in slots if s.group == "OL" and abs(s.y - ball_y) >= 0.9]
    if abs(sum(ol)) >= 2:                       # ligne déséquilibrée : le côté à trois linemen est le côté fort, même face à un tight end seul de l'autre
        score[1 if sum(ol) > 0 else -1] += 3.0 * abs(sum(ol))
    return 0 if score[1] == score[-1] else 1 if score[1] > score[-1] else -1


def offense_alignment(off, formation: str, los: float, ball_y: float, spots=None, flip: bool = False, strength: Optional[str] = None) -> List[Slot]:
    """Onze joueurs de l'attaque (resolve.OffUnit) placés selon la formation ; OL d'après leurs emplacements LT LG C RG RT.
    spots : formation du joueur (étiquette -> (dx, dy)), déjà validée par custom_formation : prise telle quelle, sans _legalize.
    flip : formation en miroir (force du côté gauche) : le côté fort d'une formation change d'un jeu à l'autre, un jeu « à gauche » n'est pas toujours côté faible.
    strength : « left » / « right » : le choix de l'attaque, il remplace `flip` ; la formation est retournée seulement si son côté fort n'est pas déjà celui-là (rien ne bouge si elle est équilibrée).
    Seuls les joueurs éligibles changent de côté : la ligne offensive reste en place, sauf dans une formation à ligne déséquilibrée (off balanced) dont le tackle fait partie du dessin."""
    out = _offense_alignment(off, formation, los, ball_y, spots)
    if spots is not None:                       # formation du joueur : déjà orientée (custom_play.oriented), ni miroir ni échange d'étiquettes
        return out
    if strength in STRENGTHS:
        base = strength_side(out, ball_y)
        flip = base != 0 and base != (1 if strength == "left" else -1)
    if flip:
        line_moves = OL_Y_FORMATION.get(formation, OL_Y) != OL_Y
        for s in out:
            if s.group == "OL" and not line_moves:
                continue
            s.y, s.side = 2.0 * ball_y - s.y, -s.side
            s.label = {"LT": "RT", "RT": "LT", "LG": "RG", "RG": "LG"}.get(s.label, s.label) if s.group == "OL" else _MIRROR_LABELS.get(s.label, s.label)
    return out


def formation_flip(los: float, ball_y: float) -> bool:
    """Formation en miroir sur ce snap ? Déterministe (position du ballon) : l'aperçu d'avant-snap et l'action jouée voient le même alignement, sans tirer de hasard."""
    return (int(round(los * 10.0)) + int(round(ball_y * 10.0))) % 2 == 1


def _offense_alignment(off, formation: str, los: float, ball_y: float, spots=None) -> List[Slot]:
    formation = formation if formation in QB_SPOT else "shotgun"
    out: List[Slot] = []
    ol_y = OL_Y_FORMATION.get(formation, OL_Y)
    for i, p in enumerate(off.ol[:6]):
        out.append(Slot(p, OL_LABELS[i] if i < 5 else "OL6", "OL", los - (0.5 if i == 2 else 0.8), ball_y + (ol_y[i] if i < 5 else min(ol_y) - 2.1), 0))     # sixième lineman : à droite du RT, inéligible
    wide = 2.1 if len(off.ol) > 5 else 0.0                                          # il pousse vers l'extérieur le tight end de son côté
    out.append(Slot(off.qb, "QB", "QB", los + QB_SPOT[formation], ball_y, 0))
    backs = BACKS[formation]
    for i, p in enumerate(off.rbs[:2]):
        dx, dy = backs[i]
        out.append(Slot(p, "RB" if i == 0 else "FB", "RB", los + dx, ball_y + dy, 1 if dy > 0 else -1 if dy < 0 else 0))
    te_spots = TE_FORMATION_SPOTS.get(formation, TE_SPOTS)
    for i, p in enumerate(off.tes[:3]):
        dx, dy, lab = te_spots[i]
        dy -= wide if dy < 0 else 0.0
        out.append(Slot(p, lab, "TE", los + dx, ball_y + dy, 1 if dy > 0 else -1))
    for p, (dx, dy, lab) in zip(off.wrs, _wr_spots(len(off.wrs), len(off.tes), ball_y, formation)):
        out.append(Slot(p, lab, "WR", los + dx, clamp(ball_y + dy, 2.0, FIELD_W - 2.0), 1 if dy > 0 else -1))
    if spots is None:
        _legalize(out, los, ball_y)
        return out
    for s in out:
        if s.label in spots:
            dx, dy = spots[s.label]
            s.x, s.y, s.side = los + dx, clamp(ball_y + dy, 2.0, FIELD_W - 2.0), 1 if dy > 0 else -1 if dy < 0 else 0
    return out


# ----------------------------------------------------------------------------- défense : alignement et assignations
DL_Y = {1: (0.0,), 2: (-1.5, 1.5), 3: (-4.0, 0.0, 4.0), 4: (-5.6, -1.2, 1.2, 5.6), 5: (-6.5, -3.0, 0.0, 3.0, 6.5)}
DL_LABELS = {3: ("LE", "NT", "RE"), 4: ("LE", "DT", "DT2", "RE")}         # LE en face de la droite de l'attaque
LB_Y = {1: (0.0,), 2: (-2.8, 2.8), 3: (-4.5, 0.0, 4.5), 4: (-7.0, -2.6, 2.6, 7.0)}
# fronts défensifs : décalage en y de la ligne (dl_y) et des linebackers (lb_y) selon le nombre de joueurs, profondeur des linebackers (lb_dx)
FRONT_GEOM = {
    "over": {"dl_y": {4: (-6.4, -2.4, 0.4, 4.4), 3: (-4.0, 0.0, 4.0)}, "lb_y": {3: (-5.5, -1.0, 3.5)}},
    "under": {"dl_y": {4: (-4.4, -0.4, 2.4, 6.4), 3: (-4.0, 0.0, 4.0)}, "lb_y": {3: (-3.5, 1.0, 5.5)}},
    "wide_9": {"dl_y": {4: (-8.0, -1.6, 1.6, 8.0)}, "lb_y": {3: (-5.0, 0.0, 5.0), 2: (-3.4, 3.4), 1: (0.0,)}, "lb_dx": 0.5},
    "bear": {"dl_y": {4: (-4.2, -0.8, 0.8, 4.2)}, "lb_y": {3: (-4.0, 0.0, 4.0)}, "lb_dx": -1.5, "dl_dx": 0.0},
    "stack_46": {"dl_y": {4: (-5.0, -1.0, 1.0, 5.0)}, "lb_y": {3: (-3.0, 0.0, 3.0)}, "lb_dx": -2.0},
    "tite": {"dl_y": {3: (-3.0, 0.0, 3.0)}, "lb_y": {4: (-6.0, -2.2, 2.2, 6.0)}, "lb_dx": -0.5},
    "okie": {"dl_y": {3: (-5.0, 0.0, 5.0)}, "lb_y": {4: (-7.4, -3.0, 3.0, 7.4)}},
    "stack_33": {"dl_y": {3: (-4.4, 0.0, 4.4)}, "lb_y": {3: (-4.4, 0.0, 4.4)}, "lb_dx": 0.0},
    "odd_stack": {"dl_y": {3: (-4.4, 0.0, 4.4)}, "lb_y": {4: (-6.5, -2.0, 2.0, 6.5)}, "lb_dx": 1.5},
    "double_edge": {"dl_y": {4: (-7.2, -1.0, 1.0, 7.2), 3: (-6.0, 0.0, 6.0)}, "lb_y": {3: (-3.5, 0.0, 3.5), 2: (-2.0, 2.0), 1: (0.0,), 4: (-5.0, -1.8, 1.8, 5.0)}},
    "goal_line": {"dl_y": {4: (-4.2, -1.4, 1.4, 4.2), 3: (-3.4, 0.0, 3.4)}, "lb_y": {3: (-3.4, 0.0, 3.4), 4: (-4.8, -1.6, 1.6, 4.8), 2: (-2.0, 2.0)}, "lb_dx": -2.6},
    "mug": {"dl_y": {4: (-5.6, -1.4, 1.4, 5.6), 3: (-4.0, 0.0, 4.0)}, "lb_y": {3: (-5.0, -0.9, 0.9), 2: (-0.9, 0.9), 4: (-6.0, -0.9, 0.9, 6.0)}, "lb_dx": -2.8},
    "amoeba": {"dl_y": {4: (-7.0, -2.0, 2.0, 7.0), 3: (-6.0, 0.0, 6.0)}, "lb_y": {2: (-5.0, 3.0), 1: (0.0,), 4: (-7.0, -2.5, 2.5, 7.0)}, "lb_dx": 0.0},
    "eagle": {"dl_y": {3: (-5.5, 0.0, 5.5), 4: (-6.0, -1.5, 1.5, 6.0)}, "lb_y": {4: (-7.5, -2.5, 2.5, 7.5), 2: (-3.0, 3.0)}, "lb_dx": -0.8},
    "quarter_fill": {"dl_y": {4: (-5.8, -1.4, 1.4, 5.8)}, "lb_y": {2: (-3.4, 2.0), 1: (-2.5,)}, "lb_dx": 0.5},
}


def front_ys(front, key: str, n: int, default):
    return FRONT_GEOM.get(front, {}).get(key, {}).get(n, default)


LB_LABELS = {1: ("MLB",), 2: ("WLB", "MLB"), 3: ("SLB", "MLB", "WLB"), 4: ("ROLB", "RILB", "LILB", "LOLB")}
TWO_HIGH = ("cover_2", "cover_4", "cover_6", "two_man")


@dataclass
class Job:
    kind: str                     # rush / man / zone / deep_free / spy
    target: Optional[object] = None   # receveur suivi (man)
    x: float = 0.0                # landmark de zone (absolu)
    y: float = 0.0
    deep: bool = False
    press: bool = False           # homme : press à la ligne (couverture du joueur)
    match: bool = False           # zone : le premier receveur qui entre est pris en individuelle (couverture du joueur)
    read: Optional[tuple] = None  # règle de lecture : (rôle 0 extérieur / 1 intérieur / 2 lecteur du #3 / 3 poach, cas, #1, #2, #3)


def _receivers(off_slots: Sequence[Slot]) -> List[Slot]:
    order = {"WR": 0, "TE": 1, "RB": 2}
    return sorted((s for s in off_slots if s.group in order), key=lambda s: order[s.group])


def defense_alignment(dfn, coverage: str, rushers: Sequence, off_slots: Sequence[Slot], los: float, ball_y: float,
                      press: bool = False, matchups: Optional[Dict[str, str]] = None) -> Tuple[List[Slot], Dict[int, Job]]:
    """Alignement et missions de la couverture ; un front du joueur qui place ses corners et ses safeties impose leurs cases (la mission, elle, reste celle de la couverture)."""
    out, jobs = _defense_alignment(dfn, coverage, rushers, off_slots, los, ball_y, press, matchups)
    custom = CUSTOM_FRONT_SPOTS.get(getattr(dfn, "front", None))
    for group in ("CB", "S"):
        theirs = sorted(((dx, dy) for g, dx, dy in custom or () if g == group), key=lambda p: -p[1])
        mine = sorted((s for s in out if s.group == group), key=lambda s: -s.y)
        if theirs and len(mine) == len(theirs):                 # du côté gauche au côté droit : le défenseur le plus proche de chaque case la prend
            for slot, (dx, dy) in zip(mine, theirs):
                slot.x, slot.y = los + dx, ball_y + dy
    return out, jobs


STANCE = {"DL": (0.0, 0.25), "LB": (0.6, 0.6), "S": (1.2, 1.0)}          # écart moyen (yards, en profondeur et de côté) entre la place dessinée et celle où il s'aligne vraiment
STANCE_AWARE = 0.02       # ... ce qu'en retire chaque point d'awareness au-dessus de 80 : un joueur intelligent s'aligne mieux


def stance(slots: Sequence[Slot], los: float, key: str) -> None:
    """
    Personne ne s'aligne deux fois exactement au même endroit : un linebacker triche d'un pas, un tackle se décale d'un pied. Le front reste le même, mais les angles
    de bloc et le trou ouvert changent d'un snap à l'autre. La même clé donne le même alignement : le joueur voit avant le snap celui qui sera joué.
    """
    rng = random.Random(f"{key}|stance")
    for s in slots:
        ex, ey = rng.gauss(0.0, 1.0), rng.gauss(0.0, 1.0)
        dx, dy = STANCE.get(s.group, (0.0, 0.0))
        if s.player is None or dx + dy == 0.0:
            continue
        if s.group != "DL" and s.x < los + 2.6:                 # monté sur la ligne : il s'aligne sur un homme, comme un joueur de ligne
            dx, dy = STANCE["DL"]
        s.book = (s.x, s.y)
        loose = clamp(1.0 - STANCE_AWARE * (s.player["awareness"] - 80.0), 0.5, 1.6)
        s.x += clamp(ex, -1.8, 1.8) * dx * loose
        s.y = clamp(s.y + clamp(ey, -1.8, 1.8) * dy * loose, 1.0, FIELD_W - 1.0)


def pinned_receivers(matchups: Optional[Dict[str, str]], dfn, recv: Sequence[Slot]) -> Dict[int, Slot]:
    """Qui couvre qui, choisi par le joueur (identifiant du corner -> identifiant du receveur) : {id(corner): case du receveur} pour ceux qui sont sur le terrain, un receveur par corner."""
    if not matchups:
        return {}
    by_id = {str(r.player.id): r for r in recv}
    out, taken = {}, set()
    for p in dfn.cb:
        rid = matchups.get(str(p.id))
        if rid is not None and rid in by_id and rid not in taken:
            out[id(p)] = by_id[rid]
            taken.add(rid)
    return out


def _defense_alignment(dfn, coverage: str, rushers: Sequence, off_slots: Sequence[Slot], los: float, ball_y: float,
                       press: bool = False, matchups: Optional[Dict[str, str]] = None) -> Tuple[List[Slot], Dict[int, Job]]:
    """
    Alignement de la défense (resolve.DefUnit) et mission de chaque joueur (dict id(player) -> Job) : rush pour la ligne et les blitzeurs,
    homme suivi pour les couvertures individuelles, landmark pour les zones. Les blitzeurs gardent leur alignement (pas de déguisement).
    """
    rush_ids = {id(p) for p in rushers}
    out: List[Slot] = []
    flip = -1.0 if strength_side(off_slots, ball_y) > 0 else 1.0       # les alignements sont dessinés avec le côté fort de l'attaque à droite : il est à gauche, tout le front passe de ce côté : une over a son tackle en 3 technique côté fort, à gauche comme à droite
    n = len(dfn.dl)
    for i, p in enumerate(dfn.dl):
        ys = front_ys(getattr(dfn, "front", None), "dl_y", n, DL_Y.get(n, DL_Y[4]))
        ys = ys if flip > 0 else tuple(-y for y in reversed(ys))       # chacun garde sa place dans la ligne (le LE reste à gauche de la défense), seuls les alignements se retournent
        lab = DL_LABELS.get(n, tuple(f"DL{k}" for k in range(n)))[i] if i < len(DL_LABELS.get(n, ())) else f"DL{i}"
        out.append(Slot(p, lab, "DL", los + 1.0, ball_y + ys[min(i, len(ys) - 1)], 0))
    nl = len(dfn.lb)
    for i, p in enumerate(dfn.lb):
        ys = front_ys(getattr(dfn, "front", None), "lb_y", nl, LB_Y.get(nl, LB_Y[3]))
        edge = nl == 4 and i in (0, 3)
        dx = FRONT_GEOM.get(getattr(dfn, "front", None), {}).get("lb_dx", 0.0)
        out.append(Slot(p, LB_LABELS.get(nl, LB_LABELS[3])[i], "LB", max(los + 1.5, los + (2.0 if edge else 4.5) + dx), ball_y + flip * ys[min(i, len(ys) - 1)], 0))
    custom = CUSTOM_FRONT_SPOTS.get(getattr(dfn, "front", None))
    if custom:                                                  # front du joueur : ses positions, telles quelles
        for group in ("DL", "LB"):
            mine = [s for s in out if s.group == group]
            theirs = [(dx, dy) for g, dx, dy in custom if g == group]
            if len(mine) == len(theirs):
                for slot, (dx, dy) in zip(mine, theirs):
                    slot.x, slot.y = los + dx, ball_y + dy
    recv = _receivers(off_slots)
    wrs = [s for s in recv if s.group == "WR"]
    mine = CUSTOM_COVERAGE_DEFS.get(coverage)
    two_high = coverage in TWO_HIGH or bool(mine) and sum(1 for r in mine["players"] if r["who"][0] == "s" and (r["job"].startswith("read_in") or CC.ZONES.get(r["job"], ("", 0))[1] >= 14)) >= 2
    # corners : sur les receveurs extérieurs puis les slots ; un corner dont le joueur a désigné le receveur le suit où qu'il soit (slot, extérieur, tight end, back)
    family = "man" if coverage in ("cover_1", "man", "two_man") else "zone"
    pinned = pinned_receivers(matchups, dfn, recv) if coverage in ("cover_1", "man", "two_man") else {}
    free_wrs = [w for w in wrs if all(w is not t for t in pinned.values())]
    apart = [t for t in recv if t.group == "TE" and abs(t.y - ball_y) > 8.0 and not attached(t, off_slots)]        # tight end écarté au large
    orphan = []
    if family == "zone" and not mine and len(dfn.cb) >= 2:          # en zone, un corner reste de chaque côté : le TE le plus large de son côté en a un, le slot d'en face est pris plus bas
        for t in apart:
            own = [w for w in free_wrs if (w.y > ball_y) == (t.y > ball_y)]
            other = sorted((w for w in free_wrs if w not in own), key=lambda w: -abs(w.y - ball_y))
            if not own and len(other) >= 2:
                free_wrs = [other[0], t] + other[1:]
                orphan += other[1:2] if len(dfn.cb) == 2 else []         # à trois corners, le troisième prend le slot
    nxt = 0
    for i, p in enumerate(dfn.cb):
        w = pinned.get(id(p))
        if w is None and nxt < len(free_wrs):
            w, nxt = free_wrs[nxt], nxt + 1
        if w is not None:
            depth = 1.0 if press else (6.5 if coverage == "cover_3" else 5.0 if coverage == "cover_2" else 6.0)
            out.append(Slot(p, f"CB{i + 1}", "CB", los + depth, w.y + (0.0 if press else -0.8 * w.side), 0))
        else:
            out.append(Slot(p, f"CB{i + 1}", "CB", los + 5.0, ball_y + flip * (6.0 if i % 2 else -6.0), 0))
    for i, p in enumerate(dfn.s):
        if two_high:
            out.append(Slot(p, ("FS", "SS")[i % 2] if i < 2 else f"S{i + 1}", "S", los + 12.0, ball_y + flip * (9.0 if i == 0 else -9.0), 0))
        elif coverage == "man":
            out.append(Slot(p, "FS" if i == 0 else "SS", "S", los + 7.5, ball_y + flip * (5.0 if i == 0 else -5.0), 0))
        else:                                                    # un seul safety profond, le second dans la boîte côté TE
            out.append(Slot(p, "FS" if i == 0 else "SS", "S", los + (13.0 if i == 0 else 7.0), ball_y + flip * (0.0 if i == 0 else -4.0), 0))
    jobs: Dict[int, Job] = {id(s.player): Job("rush") for s in out if id(s.player) in rush_ids}
    cover = [s for s in out if id(s.player) not in rush_ids]
    if mine:
        _custom_jobs(mine, dfn, cover, recv, jobs, los, ball_y)
        return out, jobs
    for t in orphan:                                             # le linebacker extérieur de ce côté s'avance vers le slot (« apex »)
        near = [s for s in cover if s.group == "LB"]
        if near:
            d = min(near, key=lambda s: abs(s.y - t.y))
            d.y = t.y - 1.5 * t.side
    if family == "man":
        _man_jobs(coverage, cover, recv, jobs, los, ball_y, pinned)
        for t in apart:                                          # celui qui a le tight end écarté vient se placer en face de lui
            for s in cover:
                j = jobs.get(id(s.player))
                if j and j.kind == "man" and j.target is t.player:
                    s.x, s.y = min(s.x, los + 6.0), t.y - 0.8 * t.side
        if press:                                                # en press, le défenseur se colle à son receveur
            for s in cover:
                j = jobs.get(id(s.player))
                if j and j.kind == "man" and s.group == "CB":
                    t = next((r for r in recv if r.player is j.target), None)
                    if t is not None:
                        s.x, s.y = los + 1.0, t.y
    else:
        _zone_jobs(coverage, cover, jobs, los, ball_y)
        if coverage == "cover_4":                               # vraie Quarters : les quatre « profonds » lisent le #2 de leur côté
            sides = _by_side(recv, ball_y)
            for s in cover:
                j = jobs.get(id(s.player))
                if j and j.deep:
                    side = "left" if j.y > MID else "right"
                    role = 0 if abs(j.y - MID) > FIELD_W * 0.25 else 1
                    _read_job(s, role, CC.QUARTERS, sides[side], side, jobs, los, ball_y, align=False)   # places du livre (course inchangée)
    return out, jobs


TOO_FAR = 9.0             # yards de côté au-delà desquels un défenseur ne traverse pas pour prendre son homme


def _man_jobs(coverage, cover: List[Slot], recv: List[Slot], jobs, los, ball_y, pinned: Optional[Dict[int, Slot]] = None):
    pool = list(cover)
    deep = []
    for s in [s for s in pool if pinned and id(s.player) in pinned]:      # qui couvre qui : choisi par le joueur, avant toute affectation automatique
        target = pinned[id(s.player)]
        pool.remove(s)
        recv = [r for r in recv if r is not target]
        jobs[id(s.player)] = Job("man", target.player)
    if coverage in ("cover_1", "two_man"):
        safeties = [s for s in pool if s.group == "S"] or [s for s in pool if s.group == "CB"][-1:]
        n_deep = 1 if coverage == "cover_1" else 2
        for k, s in enumerate(safeties[:n_deep]):
            pool.remove(s)
            ly = ball_y if n_deep == 1 else FIELD_W * (0.72 if s.y == max(x.y for x in safeties[:n_deep]) else 0.28)          # chacun garde sa moitié
            jobs[id(s.player)] = Job("deep_free", x=los + (15.0 if n_deep == 1 else 17.0), y=ly, deep=True)
            deep.append(s)
    pref = {"WR": ("CB", "S", "LB"), "TE": ("S", "LB", "CB"), "RB": ("LB", "S", "CB")}
    for r in recv:
        for g in pref[r.group]:
            cands = [s for s in pool if s.group == g]
            if cands:
                d = min(cands, key=lambda s: abs(s.y - r.y) + (0 if g != "CB" else 0.01 * cover.index(s)))
                if r.group == "WR" and g == "CB":
                    d = cands[0]                                  # corners dans l'ordre : CB1 sur le premier receveur
                    if abs(d.y - r.y) > TOO_FAR:                  # son corner blitze ou est de l'autre côté : le plus proche le prend, safety compris
                        d = min((s for s in pool if s.group in ("CB", "S")), key=lambda s: abs(s.y - r.y))
                elif abs(d.y - r.y) > TOO_FAR:                    # personne ne traverse la formation quand un autre est en face
                    d = min(pool, key=lambda s: abs(s.y - r.y) + (3.0 if s.group == "LB" and r.group != "RB" else 0.0))
                pool.remove(d)
                jobs[id(d.player)] = Job("man", r.player)
                break
    for s in pool:                                                # défenseur en trop : robber au milieu
        jobs[id(s.player)] = Job("zone", x=los + 8.0, y=ball_y, deep=False)


def _by_side(recv: List[Slot], ball_y: float) -> Dict[str, list]:
    """Receveurs de chaque côté, #1 (le plus large) d'abord ; le back compte en dernier."""
    return {side: sorted((r for r in recv if (r.y > ball_y) == (side == "left")), key=lambda r: (r.group == "RB", -abs(r.y - ball_y)))
            for side in ("left", "right")}


def _read_job(s: Slot, role: int, cases: dict, receivers: list, side: str, jobs, los, ball_y, align: bool = True):
    """Défenseur d'une règle : aligné sur son receveur, il attend de voir ce que fait le #2."""
    sign = 1.0 if side == "left" else -1.0
    one = receivers[0] if receivers else None
    two = receivers[1] if len(receivers) > 1 else None
    three = receivers[2] if len(receivers) > 2 else None
    deep = role != 2
    if not align:
        pass
    elif role == 2:                                             # lecteur du #3 : près de la ligne, face à lui
        s.y, s.x = (three.y if three else ball_y + sign * 3.0), los + 5.0
    elif role == 3:                                             # poach : safety du côté opposé à celui qu'il surveille
        s.y, s.x = ball_y - sign * 6.0, los + 11.0
    elif role == 0:
        s.y, s.x = (one.y if one else ball_y + sign * 14.0), los + 7.0
    else:
        wide = abs(two.y - ball_y) * 0.8 if two and two.group != "RB" else 7.0
        s.y = ball_y + sign * clamp(wide, 4.0, 9.0)             # pas plus large : il reste un défenseur contre la course
        s.x = los + 10.0
    jobs[id(s.player)] = Job("zone", x=los + (14.0 if deep else 8.0), y=s.y, deep=deep,
                             read=(role, cases, side))       # les numéros sont comptés au snap (après motion)


def _custom_jobs(mine, dfn, cover: List[Slot], recv: List[Slot], jobs, los, ball_y):
    """Couverture du joueur : chaque place reçoit sa mission, et les défenseurs s'alignent en conséquence."""
    groups = {"dl": dfn.dl, "lb": dfn.lb, "cb": dfn.cb, "s": dfn.s}
    plan = {}
    for r in mine["players"]:
        group, i = r["who"].rstrip("0123456789"), int(r["who"].lstrip("dlbcs")) - 1
        if i < len(groups[group]):
            plan[id(groups[group][i])] = r
    wide = {side: sorted((r for r in recv if r.group != "RB" and (r.y > ball_y) == (side == "left")), key=lambda r: -abs(r.y - ball_y))
            for side in ("left", "right")}
    backs = [r for r in recv if r.group == "RB"]
    sides = _by_side(recv, ball_y)
    for s in cover:
        r = plan.get(id(s.player))
        job = r["job"] if r else "hook_middle" if s.y == ball_y else "hook_left" if s.y > ball_y else "hook_right"
        if job in CC.READS:
            parts = job.split("_")
            role, side = {"out": 0, "in": 1, "third": 2}.get(parts[1], 3), parts[-1]
            _read_job(s, role, (mine.get("reads") or {}).get(side) or CC.QUARTERS, sides[side], side, jobs, los, ball_y)
            continue
        if job in CC.MEN:
            if job == "man_back":
                side, target = None, backs[0] if backs else None
            else:
                _, side, n = job.split("_")
                target = wide[side][int(n) - 1] if len(wide[side]) >= int(n) else None
            if target is not None:
                press = r["rule"] == "press"
                jobs[id(s.player)] = Job("man", target.player, press=press)
                if s.group != "DL":                              # le défenseur se place face à son homme
                    s.y = target.y
                    if press:
                        s.x = los + 1.0
                continue
            job = f"hook_{side}" if side else "hook_middle"      # personne à ce numéro : zone courte
        _, depth, frac = CC.ZONES[job]
        y = ball_y if frac is None else FIELD_W * frac
        deep = depth >= 14.0
        jobs[id(s.player)] = Job("zone", x=los + depth, y=y, deep=deep, match=bool(r) and r["rule"] == "match")
        if s.group == "CB":                                      # corner en zone : face au receveur le plus large de son côté
            side = wide["left" if y > ball_y else "right"]
            s.y = side[0].y if side else y
        elif s.group == "S":
            s.y = ball_y + (y - ball_y) * 0.5


# landmarks profonds par couverture : (groupes préférés, profondeur, y absolu)
DEEP = {
    "cover_2": ((("S", "CB"), 17.0, FIELD_W * 0.70), (("S", "CB"), 17.0, FIELD_W * 0.30)),          # au milieu de sa moitié, entre la hash et les numéros
    "cover_3": ((("CB", "S"), 15.0, FIELD_W * 0.84), (("S", "CB"), 16.0, MID), (("CB", "S"), 15.0, FIELD_W * 0.16)),
    "cover_4": ((("CB", "S"), 15.0, FIELD_W * 0.86), (("S", "CB"), 16.0, FIELD_W * 0.62), (("S", "CB"), 16.0, FIELD_W * 0.38),
                (("CB", "S"), 15.0, FIELD_W * 0.14)),
    "cover_6": ((("CB", "S"), 15.0, FIELD_W * 0.86), (("S", "CB"), 16.0, FIELD_W * 0.62), (("S", "CB"), 17.0, FIELD_W * 0.25)),
}
FLATS = {"cover_2": 2, "cover_6": 1}          # corners qui jouent le flat (cover 2 : les deux ; cover 6 : côté cover 2)


STAY_HIGH = 1.5           # yards de côté que vaut un yard de profondeur pour choisir qui prend une zone profonde


def _zone_jobs(coverage, cover: List[Slot], jobs, los, ball_y):
    pool = list(cover)
    spec = DEEP.get(coverage, DEEP["cover_3"])
    # les profondeurs se répartissent de gauche à droite : on prend, pour chaque landmark, le joueur préféré le plus proche en y
    for groups, depth, ly in spec:
        chosen = None
        for g in groups:
            cands = [s for s in pool if s.group == g]
            if cands:
                chosen = min(cands, key=lambda s: abs(s.y - ly) + STAY_HIGH * max(0.0, los + depth - s.x))       # celui qui est déjà profond le reste : deux safeties étagés ne se croisent pas
                break
        if chosen is None and pool:
            chosen = max(pool, key=lambda s: s.x)
        if chosen is None:
            break
        pool.remove(chosen)
        jobs[id(chosen.player)] = Job("zone", x=los + depth, y=ly, deep=True)
    flats = FLATS.get(coverage, 0)
    corners = sorted((s for s in pool if s.group == "CB"), key=lambda s: -abs(s.y - ball_y))
    flat_y = (FIELD_W - 6.0, 6.0) if flats == 2 else (6.0,)
    for fy in flat_y[:flats]:
        if corners:
            c = min(corners, key=lambda s: abs(s.y - fy))
            corners.remove(c)
            pool.remove(c)
            jobs[id(c.player)] = Job("zone", x=los + 5.0, y=fy)
    pool.sort(key=lambda s: -s.y)                                  # zones courtes réparties de gauche à droite
    k = len(pool)
    if k:
        span = 11.0 if k >= 3 else 6.0
        for i, s in enumerate(pool):
            ly = ball_y + (span - 2 * span * i / (k - 1) if k > 1 else 0.0)
            edge = k >= 4 and i in (0, k - 1)
            jobs[id(s.player)] = Job("zone", x=los + (5.5 if edge else 9.0), y=clamp(ly + (6.0 if edge and i == 0 else -6.0 if edge else 0.0), 4.0, FIELD_W - 4.0))


# ----------------------------------------------------------------------------- routes
# waypoints (dx en profondeur depuis le départ, d_in vers l'intérieur du terrain) ; « settle » = le receveur s'arrête et se présente au QB
ROUTES: Dict[str, Tuple[Tuple[Tuple[float, float], ...], bool]] = {
    "hitch": (((7.6, 0.0), (6.8, 0.4)), True),
    "quick_out": (((6.0, 0.0), (6.4, -7.0)), False),
    "quick_in": (((6.0, 0.0), (6.8, 8.0), (7.0, 16.0)), False),
    "stick": (((7.0, 0.0), (6.9, 0.5)), True),
    "flat": (((1.5, -2.5), (3.0, -10.0), (3.5, -14.0)), False),
    "checkdown": (((1.0, -3.0), (4.0, -5.0)), True),
    "dig": (((13.5, 0.0), (14.0, 14.0), (14.5, 26.0)), False),
    "curl": (((12.5, 0.0), (11.0, 1.0)), True),
    "out": (((12.0, 0.0), (12.3, -7.0)), False),
    "seam": (((12.0, 0.0), (34.0, 0.0)), False),
    "go": (((10.0, 0.0), (36.0, -1.5)), False),
    "post": (((12.0, 0.0), (32.0, 10.0)), False),
    "corner": (((12.0, 0.0), (26.0, -11.0)), False),
    "drag": (((3.5, 2.5), (5.5, 9.0), (6.5, 32.0)), False),
    "deep_cross": (((10.0, 0.0), (16.0, 14.0), (18.0, 30.0)), False),
    "slant": (((1.5, 0.0), (6.0, 5.0), (12.0, 11.0)), False),
    "rb_screen": (((-0.3, -3.5), (0.3, -7.0)), True),     # derrière la ligne, vers l'extérieur : le ballon arrive avec les OL devant
    "bubble": (((-0.8, -1.5), (-0.4, -3.8), (2.5, -5.4), (9.0, -5.0)), False),          # un arc d'un pas en arrière, puis il remonte derrière le bloc du receveur extérieur
    "comeback": (((16.0, 0.0), (12.8, -2.5)), True),                          # monte à 16 yards puis revient vers la ligne de touche
    "double_move": (((6.0, 0.0), (10.0, -3.0), (36.0, -4.0)), False),          # sort puis repart tout droit : bat le défenseur qui saute la première route
    "leak": (((1.5, 0.5), (7.0, -4.0), (9.0, -11.0)), False),                 # le TE bloque, puis s'échappe vers le flat derrière les linebackers
    "angle": (((2.0, -2.5), (5.5, 4.0), (9.0, 8.0)), False),                  # le back sort puis coupe vers l'intérieur derrière les linebackers (Texas / angle)
    "wheel": (((1.0, -4.0), (5.0, -13.0), (28.0, -15.0)), False),              # le back sort vers la ligne de touche puis monte le long de la touche
    "fade": (((8.0, 0.0), (32.0, -5.0)), False),                              # monte en s'écartant vers la ligne de touche (balle en coin de terrain)
    "deep_out": (((16.0, 0.0), (16.5, -8.0)), False),                         # out de 16 yards
    "choice": (((5.5, 0.0), (6.5, 3.5)), True),                               # route à choix du slot : lit le défenseur et s'ouvre
    "spot": (((3.0, 1.5), (5.5, 4.5)), True),                                # « snag » : le #1 rentre en biais à 5 yards et se pose face au QB
    "switch_in": (((3.0, 3.5), (10.0, 8.0), (34.0, 8.0)), False),             # switch : l'extérieur rentre puis monte, par-dessus son voisin
    "switch_out": (((4.0, -3.0), (12.0, -9.0), (34.0, -9.0)), False),         # switch : le slot passe dessous vers la touche puis monte
    "slant_go": (((1.5, 0.0), (5.0, 3.5), (34.0, 4.0)), False),               # sluggo : il montre le slant, puis part en profondeur
    "whip": (((4.0, 3.5), (4.5, -4.0)), False),                               # il feint vers l'intérieur puis pivote vers la touche
    "swing": (((-2.0, -4.0), (-1.5, -9.0), (2.0, -12.0)), False),             # le back part en arc derrière la ligne vers la touche
    "tunnel": (((-1.0, 1.0), (-0.5, 3.0)), True),                             # tunnel screen : le slot reçoit derrière la ligne, les receveurs extérieurs bloquent
    "slip": (((0.5, -1.5), (1.5, -6.0)), True),                               # le back bloque d'abord puis se glisse dans le flat (slip screen)
    "rb_mid": (((-0.6, 2.5), (-0.4, 1.0)), True),                             # écran du back au centre : s'écarte puis revient derrière les OL
    "option": (((5.5, 0.0),), False),                                          # route à lecture : après 5,5 yards il lit son défenseur (voir OPTION_ROUTES)
    "seam_option": (((10.0, 0.0),), False),
    "fade_option": (((10.0, 0.0),), False),                                    # fade ou comeback : 10 yards sur la ligne, puis il lit le corner (coussin : comeback ; collé : fade)                                    # seam à lecture : reste dans la couture, ou s'assoit dans le trou s'il y a un safety au-dessus
    "stick_go": (((5.0, 0.0), (5.5, 0.0), (34.0, 0.5)), False),               # stick nod : il montre le stick, puis part en profondeur
    "fade_stop": (((8.0, 0.0), (14.0, -4.0), (13.2, -4.5)), True),            # fade qui s'arrête devant le safety
    "y_opt": (((10.0, 0.0),), False),                              # route à option du TE : il lit le défenseur et choisit entre l'entrée et la sortie
    "choice_read": (((9.0, 0.0),), False),                                     # Run n Shoot, receveur isolé : 9 yards, puis post, go ou out selon le corner et le safety
    "switch_read_in": (((3.0, 3.5), (9.0, 7.0)), False),                       # switch à lecture : l'extérieur passe par l'intérieur, puis lit le safety (couture ou arrêt)
    "switch_read_out": (((4.0, -3.0), (9.0, -7.0)), False),                    # ... et le slot sort dessous, puis lit le corner (fade ou comeback)
    "chip": (((1.5, -2.5), (3.0, -10.0), (3.5, -14.0)), False),               # bloque d'abord, puis sort : vers le flat... (CHIP_ROUTES)
    "delay": (((5.5, 1.0), (5.2, 1.5)), True),                                 # ... se pose au milieu (hook)
    "sneak": (((3.5, 2.5), (5.5, 9.0), (6.5, 32.0)), False),                  # ... traverse le terrain (drag)
    # le reste de l'arbre des tracés (branche route-tree, décembre 2026) : libres dans l'éditeur et les tags
    "quick_hitch": (((3.5, 0.0), (2.8, 0.3)), True),
    "return": (((5.0, 0.0), (5.5, -3.0), (5.5, 6.0)), False),                 # part dehors puis revient dedans : l'inverse du whip
    "pivot": (((5.0, 0.0), (6.0, 3.0), (4.5, -2.5)), True),
    "glance": (((3.0, 0.0), (8.0, 3.5), (18.0, 8.0)), False),
    "in": (((10.0, 0.0), (10.5, 12.0)), False),
    "drift": (((8.0, 0.0), (13.0, 7.0)), True),
    "sail": (((10.0, 0.0), (17.0, -10.0)), False),
    "middle_sit": (((6.0, 2.0), (10.0, 4.0)), True),
    "back_shoulder": (((10.0, 0.0), (22.0, -3.0), (20.0, -4.0)), True),
    "deep_curl": (((18.0, 0.0), (16.0, 1.5)), True),
    "skinny_post": (((10.0, 0.0), (32.0, 4.5)), False),
    "deep_post": (((16.0, 0.0), (36.0, 11.0)), False),
    "deep_corner": (((16.0, 0.0), (28.0, -10.0)), False),
    "bender": (((12.0, 0.0), (20.0, 6.0), (23.0, 13.0)), False),
    "post_corner": (((10.0, 0.0), (15.0, 4.0), (28.0, -9.0)), False),
    "corner_post": (((10.0, 0.0), (15.0, -4.0), (30.0, 9.0)), False),
    "dig_and_go": (((11.0, 0.0), (12.0, 5.0), (32.0, 5.0)), False),
    "whip_and_go": (((4.0, 0.0), (5.5, 3.0), (7.0, -3.0), (30.0, -5.0)), False),
    "rail": (((1.0, -5.0), (4.0, -8.0), (26.0, -8.0)), False),
    "middle_leak": (((2.0, 1.0), (8.0, 2.0), (12.0, 2.0)), False),
    "block": ((), True),                     # reste protéger le QB
}
# route de chaque receveur (étiquette de l'alignement) selon le concept ; « RB_fake » : fausse remise puis route
CONCEPT_ROUTES: Dict[str, Dict[str, str]] = {
    "short": {"X": "hitch", "Z": "quick_out", "SL": "quick_in", "SR": "quick_in", "SL2": "hitch", "Y": "stick", "Y2": "flat", "H": "flat",
              "RB": "checkdown", "FB": "flat"},
    "intermediate": {"X": "dig", "Z": "curl", "SL": "out", "SR": "out", "SL2": "curl", "Y": "out", "Y2": "flat", "H": "out",
                     "RB": "checkdown", "FB": "flat"},
    "deep": {"X": "go", "Z": "post", "SL": "dig", "SR": "corner", "SL2": "go", "Y": "seam", "Y2": "dig", "H": "corner",
             "RB": "checkdown", "FB": "block"},
    # concepts nommés (resolve : mêmes progressions de lecture ; l'espace dit qui est ouvert)
    "slant": {"X": "slant", "Z": "slant", "SL": "flat", "SR": "slant", "SL2": "hitch", "Y": "stick", "Y2": "flat", "H": "flat",
              "RB": "checkdown", "FB": "flat"},
    "mesh": {"X": "curl", "Z": "go", "SL": "drag", "SR": "drag", "SL2": "hitch", "Y": "drag", "Y2": "flat", "H": "flat",
             "RB": "checkdown", "FB": "flat"},
    "hitch": {"X": "hitch", "Z": "hitch", "SL": "hitch", "SR": "hitch", "SL2": "hitch", "Y": "stick", "Y2": "flat", "H": "flat",
              "RB": "checkdown", "FB": "flat"},
    "curl": {"X": "curl", "Z": "curl", "SL": "flat", "SR": "flat", "SL2": "curl", "Y": "out", "Y2": "flat", "H": "flat",
             "RB": "checkdown", "FB": "flat"},
    "dig": {"X": "curl", "Z": "dig", "SL": "out", "SR": "dig", "SL2": "curl", "Y": "stick", "Y2": "flat", "H": "out",
            "RB": "checkdown", "FB": "flat"},
    "out": {"X": "out", "Z": "out", "SL": "quick_out", "SR": "quick_out", "SL2": "curl", "Y": "stick", "Y2": "flat", "H": "flat",
            "RB": "flat", "FB": "flat"},
    "flood": {"X": "corner", "Z": "curl", "SL": "out", "SR": "dig", "SL2": "curl", "Y": "drag", "Y2": "flat", "H": "drag",
              "RB": "flat", "FB": "flat"},
    "post": {"X": "post", "Z": "dig", "SL": "seam", "SR": "post", "SL2": "go", "Y": "drag", "Y2": "flat", "H": "drag",
             "RB": "checkdown", "FB": "block"},
    "verticals": {"X": "go", "Z": "go", "SL": "seam", "SR": "seam", "SL2": "go", "Y": "seam", "Y2": "seam", "H": "seam",
                  "RB": "checkdown", "FB": "block"},
    "corner": {"X": "corner", "Z": "corner", "SL": "flat", "SR": "flat", "SL2": "corner", "Y": "seam", "Y2": "flat", "H": "flat",
               "RB": "checkdown", "FB": "block"},
    "screen": {"X": "go", "Z": "go", "SL": "go", "SR": "go", "SL2": "go", "Y": "seam", "Y2": "flat", "H": "flat", "RB": "rb_screen", "FB": "flat"},
    "pa_post": {"X": "post", "Z": "deep_cross", "SL": "seam", "SR": "corner", "SL2": "go", "Y": "drag", "Y2": "flat", "H": "flat",
                "RB": "flat", "FB": "block"},
    "pa_boot": {"X": "out", "Z": "deep_cross", "SL": "corner", "SR": "dig", "SL2": "out", "Y": "drag", "Y2": "flat", "H": "drag",
                "RB": "flat", "FB": "flat"},       # flood du côté du bootleg : flat, out / drag, crosser ; une seule route profonde (corner)
    # jeu rapide
    "stick": {"X": "quick_out", "Z": "go", "SL": "stick", "SR": "stick", "SL2": "flat", "Y": "stick", "Y2": "flat", "H": "flat",
              "RB": "flat", "FB": "flat"},
    "smash": {"X": "hitch", "Z": "hitch", "SL": "corner", "SR": "corner", "SL2": "hitch", "Y": "corner", "Y2": "flat", "H": "flat",
              "RB": "checkdown", "FB": "flat"},
    # Erhardt-Perkins : deux digs et un croiseur court dessous
    "drive": {"X": "dig", "Z": "go", "SL": "drag", "SR": "curl", "SL2": "curl", "Y": "stick", "Y2": "flat", "H": "flat",
              "RB": "checkdown", "FB": "flat"},
    # Air Coryell
    "y_cross": {"X": "go", "Z": "go", "SL": "seam", "SR": "dig", "SL2": "go", "Y": "deep_cross", "Y2": "flat", "H": "flat",
                "RB": "checkdown", "FB": "block"},
    "comeback": {"X": "comeback", "Z": "comeback", "SL": "seam", "SR": "seam", "SL2": "curl", "Y": "stick", "Y2": "flat", "H": "flat",
                 "RB": "checkdown", "FB": "flat"},
    "double_move": {"X": "double_move", "Z": "double_move", "SL": "post", "SR": "corner", "SL2": "go", "Y": "seam", "Y2": "flat", "H": "flat",
                    "RB": "checkdown", "FB": "block"},
    # play action : le TE s'échappe, les receveurs extérieurs dégagent en profondeur
    "pa_leak": {"X": "post", "Z": "go", "SL": "dig", "SR": "dig", "SL2": "go", "Y": "leak", "Y2": "flat", "H": "flat",
                "RB": "flat", "FB": "block"},
    "flea_flicker": {"X": "go", "Z": "post", "SL": "seam", "SR": "corner", "SL2": "go", "Y": "block", "Y2": "block", "H": "block",
                     "RB": "flat", "FB": "block"},
    # jeu court
    "spacing": {"X": "hitch", "Z": "hitch", "SL": "flat", "SR": "stick", "SL2": "hitch", "Y": "stick", "Y2": "flat", "H": "flat",
                "RB": "checkdown", "FB": "flat"},
    "shallow": {"X": "go", "Z": "go", "SL": "drag", "SR": "dig", "SL2": "flat", "Y": "dig", "Y2": "flat", "H": "flat",
                "RB": "checkdown", "FB": "flat"},
    "bubble_screen": {"X": "go", "Z": "go", "SL": "bubble", "SR": "bubble", "SL2": "bubble", "Y": "block", "Y2": "block", "H": "block",
                      "RB": "block", "FB": "block"},
    "swing": {"X": "hitch", "Z": "quick_out", "SL": "quick_in", "SR": "quick_in", "SL2": "hitch", "Y": "stick", "Y2": "flat", "H": "flat",
              "RB": "swing", "FB": "flat"},
    "choice": {"X": "hitch", "Z": "choice", "SL": "choice", "SR": "choice", "SL2": "hitch", "Y": "stick", "Y2": "flat", "H": "flat",
               "RB": "checkdown", "FB": "flat"},
    # jeu intermédiaire
    "levels": {"X": "quick_in", "Z": "go", "SL": "dig", "SR": "drag", "SL2": "drag", "Y": "stick", "Y2": "dig", "H": "out",
               "RB": "checkdown", "FB": "flat"},
    "dagger": {"X": "dig", "Z": "curl", "SL": "seam", "SR": "flat", "SL2": "go", "Y": "drag", "Y2": "flat", "H": "flat",
               "RB": "checkdown", "FB": "block"},
    "angle": {"X": "curl", "Z": "hitch", "SL": "flat", "SR": "flat", "SL2": "curl", "Y": "stick", "Y2": "flat", "H": "flat",
              "RB": "angle", "FB": "flat"},
    # jeu profond
    "mills": {"X": "post", "Z": "curl", "SL": "dig", "SR": "drag", "SL2": "go", "Y": "drag", "Y2": "flat", "H": "flat",
              "RB": "checkdown", "FB": "block"},
    "wheel": {"X": "go", "Z": "curl", "SL": "flat", "SR": "dig", "SL2": "go", "Y": "stick", "Y2": "flat", "H": "flat",
              "RB": "wheel", "FB": "flat"},
    "fade": {"X": "fade", "Z": "fade", "SL": "seam", "SR": "seam", "SL2": "fade", "Y": "seam", "Y2": "flat", "H": "flat",
             "RB": "checkdown", "FB": "block"},
    "deep_out": {"X": "deep_out", "Z": "deep_out", "SL": "dig", "SR": "dig", "SL2": "go", "Y": "seam", "Y2": "flat", "H": "flat",
                 "RB": "checkdown", "FB": "block"},
    # play action
    "pa_cross": {"X": "go", "Z": "deep_cross", "SL": "dig", "SR": "deep_cross", "SL2": "go", "Y": "drag", "Y2": "flat", "H": "flat",
                 "RB": "flat", "FB": "block"},
    # spread / Air Raid
    "switch": {"X": "switch_in", "Z": "go", "SL": "switch_out", "SR": "seam", "SL2": "seam", "Y": "seam", "Y2": "flat", "H": "flat",
               "RB": "checkdown", "FB": "block"},
    "mesh_wheel": {"X": "post", "Z": "post", "SL": "drag", "SR": "drag", "SL2": "drag", "Y": "drag", "Y2": "flat", "H": "fade",
                   "RB": "wheel", "FB": "flat"},
    "mesh_dig": {"X": "dig", "Z": "go", "SL": "drag", "SR": "drag", "SL2": "drag", "Y": "drag", "Y2": "flat", "H": "flat",
                 "RB": "checkdown", "FB": "flat"},
    "snag": {"X": "spot", "Z": "hitch", "SL": "corner", "SR": "corner", "SL2": "hitch", "Y": "stick", "Y2": "flat", "H": "flat",
             "RB": "flat", "FB": "flat"},
    "double_smash": {"X": "hitch", "Z": "hitch", "SL": "corner", "SR": "corner", "SL2": "corner", "Y": "corner", "Y2": "flat", "H": "flat",
                     "RB": "flat", "FB": "flat"},
    "stick_nod": {"X": "go", "Z": "go", "SL": "stick_go", "SR": "stick_go", "SL2": "stick_go", "Y": "stick_go", "Y2": "flat", "H": "flat",
                  "RB": "checkdown", "FB": "block"},
    "fade_stop": {"X": "fade_stop", "Z": "fade_stop", "SL": "curl", "SR": "curl", "SL2": "curl", "Y": "curl", "Y2": "flat", "H": "flat",
                  "RB": "checkdown", "FB": "flat"},
    "tunnel_screen": {"X": "go", "Z": "go", "SL": "tunnel", "SR": "tunnel", "SL2": "tunnel", "Y": "block", "Y2": "block", "H": "block",
                      "RB": "block", "FB": "block"},
    "slip_screen": {"X": "go", "Z": "go", "SL": "drag", "SR": "drag", "SL2": "drag", "Y": "block", "Y2": "block", "H": "block",
                    "RB": "slip", "FB": "block"},
    "middle_screen": {"X": "go", "Z": "go", "SL": "go", "SR": "go", "SL2": "go", "Y": "seam", "Y2": "flat", "H": "flat",
                      "RB": "rb_mid", "FB": "flat"},
    "pa_shot": {"X": "go", "Z": "post", "SL": "post", "SR": "corner", "SL2": "go", "Y": "drag", "Y2": "flat", "H": "flat",
                "RB": "flat", "FB": "block"},
    "pa_dig": {"X": "dig", "Z": "go", "SL": "dig", "SR": "post", "SL2": "dig", "Y": "drag", "Y2": "flat", "H": "flat",
               "RB": "flat", "FB": "block"},
    # West Coast
    "texas": {"X": "curl", "Z": "hitch", "SL": "quick_in", "SR": "quick_in", "SL2": "hitch", "Y": "stick", "Y2": "flat", "H": "flat",
              "RB": "angle", "FB": "flat"},
    "y_option": {"X": "dig", "Z": "curl", "SL": "out", "SR": "curl", "SL2": "dig", "Y": "y_opt", "Y2": "flat", "H": "flat",
                 "RB": "checkdown", "FB": "flat"},
    "hi_lo": {"X": "curl", "Z": "hitch", "SL": "flat", "SR": "stick", "SL2": "flat", "Y": "curl", "Y2": "flat", "H": "flat",
              "RB": "flat", "FB": "flat"},
    "sprint_out": {"X": "deep_cross", "Z": "corner", "SL": "out", "SR": "flat", "SL2": "hitch", "Y": "stick", "Y2": "flat", "H": "flat",
                   "RB": "flat", "FB": "block"},
    "waggle": {"X": "deep_cross", "Z": "out", "SL": "drag", "SR": "corner", "SL2": "out", "Y": "leak", "Y2": "drag", "H": "drag",
               "RB": "flat", "FB": "block"},
    "sail": {"X": "go", "Z": "curl", "SL": "out", "SR": "out", "SL2": "hitch", "Y": "drag", "Y2": "flat", "H": "flat",
             "RB": "flat", "FB": "flat"},
    "bang8": {"X": "post", "Z": "dig", "SL": "drag", "SR": "drag", "SL2": "post", "Y": "seam", "Y2": "flat", "H": "flat",
              "RB": "checkdown", "FB": "block"},
    # Wide Zone / Shanahan
    "yankee": {"X": "post", "Z": "hitch", "SL": "drag", "SR": "deep_cross", "SL2": "flat", "Y": "deep_cross", "Y2": "flat", "H": "flat",
               "RB": "flat", "FB": "block"},
    "deep_cross": {"X": "deep_cross", "Z": "corner", "SL": "drag", "SR": "dig", "SL2": "out", "Y": "seam", "Y2": "flat", "H": "flat",
                   "RB": "checkdown", "FB": "block"},
    "pa_wheel": {"X": "post", "Z": "out", "SL": "drag", "SR": "corner", "SL2": "out", "Y": "wheel", "Y2": "drag", "H": "flat",
                 "RB": "flat", "FB": "block"},
    "all_curls": {"X": "curl", "Z": "curl", "SL": "curl", "SR": "curl", "SL2": "curl", "Y": "curl", "Y2": "flat", "H": "flat",
                  "RB": "checkdown", "FB": "flat"},
    "pa_drive": {"X": "post", "Z": "curl", "SL": "drag", "SR": "drag", "SL2": "drag", "Y": "leak", "Y2": "flat", "H": "flat",
                 "RB": "flat", "FB": "block"},
    # Power Run
    "pa_power_cross": {"X": "go", "Z": "curl", "SL": "drag", "SR": "dig", "SL2": "out", "Y": "deep_cross", "Y2": "flat", "H": "flat",
                       "RB": "flat", "FB": "block"},
    "pa_te_corner": {"X": "post", "Z": "go", "SL": "drag", "SR": "hitch", "SL2": "flat", "Y": "corner", "Y2": "leak", "H": "flat",
                     "RB": "flat", "FB": "block"},
    "pa_sprint": {"X": "deep_cross", "Z": "corner", "SL": "out", "SR": "flat", "SL2": "hitch", "Y": "stick", "Y2": "flat", "H": "flat",
                  "RB": "flat", "FB": "block"},
    # Erhardt-Perkins
    "rub_pick": {"X": "quick_out", "Z": "slant", "SL": "slant", "SR": "out", "SL2": "drag", "Y": "flat", "Y2": "drag", "H": "flat", "RB": "checkdown", "FB": "flat"},
    "rb_delay": {"X": "go", "Z": "curl", "SL": "drag", "SR": "hitch", "SL2": "flat", "Y": "stick", "Y2": "flat", "H": "flat", "RB": "angle", "FB": "block"},
    "te_whip": {"X": "dig", "Z": "curl", "SL": "slant", "SR": "out", "SL2": "flat", "Y": "whip", "Y2": "flat", "H": "flat", "RB": "checkdown", "FB": "flat"},
    # Option / RPO, Air Coryell
    "glance": {"X": "slant", "Z": "hitch", "SL": "slant", "SR": "flat", "SL2": "drag", "Y": "flat", "Y2": "drag", "H": "flat", "RB": "flat", "FB": "block"},
    "pop_pass": {"X": "go", "Z": "hitch", "SL": "slant", "SR": "flat", "SL2": "flat", "Y": "seam", "Y2": "flat", "H": "flat", "RB": "flat", "FB": "block"},
    "dino": {"X": "post", "Z": "curl", "SL": "dig", "SR": "out", "SL2": "flat", "Y": "post", "Y2": "flat", "H": "flat", "RB": "checkdown", "FB": "block"},
    "twin_post": {"X": "post", "Z": "post", "SL": "hitch", "SR": "dig", "SL2": "flat", "Y": "drag", "Y2": "flat", "H": "flat", "RB": "checkdown", "FB": "block"},
    "sluggo": {"X": "slant_go", "Z": "slant_go", "SL": "slant", "SR": "go", "SL2": "flat", "Y": "seam", "Y2": "flat", "H": "flat", "RB": "checkdown", "FB": "block"},
    "pa_texas": {"X": "curl", "Z": "hitch", "SL": "quick_in", "SR": "quick_in", "SL2": "hitch", "Y": "stick", "Y2": "flat", "H": "flat",
                 "RB": "angle", "FB": "flat"},
    # Run n Shoot : tous les receveurs lisent la couverture ; les places se montent dans SIDE_CORE
    "rns_go": {"X": "fade_option", "Z": "go", "SL": "seam_option", "SR": "seam_option", "SL2": "flat", "Y": "seam_option", "Y2": "flat", "H": "flat", "RB": "flat", "FB": "flat"},
    "rns_streak": {"X": "fade_option", "Z": "fade_option", "SL": "seam_option", "SR": "seam_option", "SL2": "option", "Y": "seam_option", "Y2": "flat", "H": "flat",
                   "RB": "checkdown", "FB": "flat"},
    "rns_switch": {"X": "fade_option", "Z": "fade_option", "SL": "option", "SR": "option", "SL2": "option", "Y": "option", "Y2": "flat", "H": "flat", "RB": "checkdown", "FB": "flat"},
    "rns_choice": {"X": "choice_read", "Z": "go", "SL": "option", "SR": "option", "SL2": "drag", "Y": "option", "Y2": "flat", "H": "flat", "RB": "checkdown", "FB": "flat"},
    "rns_slide": {"X": "choice_read", "Z": "curl", "SL": "option", "SR": "option", "SL2": "flat", "Y": "option", "Y2": "flat", "H": "flat", "RB": "flat", "FB": "flat"},
}
DROP = {"short": (-5.5, 1.0), "intermediate": (-7.0, 1.6), "deep": (-8.0, 1.65)}        # (profondeur du QB sous le centre, temps de drop)
BOOT_SIDE = 1                                  # jeux du joueur : le bootleg part à gauche ; ceux du playbook suivent leurs routes (plays2d._boot_side)


# tracés dessinés par le joueur : « path:profondeur,vers l'intérieur;... » (relatif au côté du receveur) ou « abs:profondeur,vers la gauche;... »
# (résolu pour un joueur précis) ; un « ! » final = le receveur se pose au bout.
MAX_WAYPOINTS = 4


def _parse_path(name: str):
    kind, _, body = name.partition(":")
    if kind not in ("path", "abs") or not body:
        return None
    settle = body.endswith("!")
    try:
        pts = tuple(tuple(float(v) for v in p.split(",")) for p in body.rstrip("!").split(";"))
    except ValueError:
        return None
    ok = 1 <= len(pts) <= MAX_WAYPOINTS and all(len(p) == 2 and -3.0 <= p[0] <= 40.0 and -30.0 <= p[1] <= 30.0 for p in pts)
    return (pts, settle) if ok and pts[-1][0] >= 0.0 else None


def valid_path(name: str) -> bool:
    return name.startswith("path:") and _parse_path(name) is not None


# routes dont la fin n'est pas écrite : le receveur la choisit au bout de sa première partie, selon le défenseur qu'il lit
OPTION_ROUTES = {"option": "leverage", "seam_option": "safety", "fade_option": "cushion", "y_opt": "leverage",
                 "choice_read": "choice", "switch_read_in": "safety", "switch_read_out": "cushion"}


# Bloque puis sort : le tracé couru une fois sorti. Le moteur le fait bloquer d'abord (plays2d.CHIP_T) ; sa technique est celle de ce tracé, plus le blocage de passe.
CHIP_ROUTES = {"chip": "flat", "delay": "hitch", "sneak": "drag"}


def option_branches(kind: str, x: float, y: float, ball_y: float) -> Dict[str, Tuple[List[Tuple[float, float]], bool]]:
    """
    Les suites possibles d'une route à lecture, depuis l'endroit où le receveur lit : {nom: (points de passage, le receveur se pose)}. Le moteur en court une
    (plays2d._option_read), les schémas les dessinent toutes en pointillés (Game/playbook_view.py, Game/play_designer.py).
    """
    inward, out = 1.0 if ball_y >= y else -1.0, 1.0 if y >= FIELD_W / 2 else -1.0
    wide = lambda v: clamp(v, 1.0, FIELD_W - 1.0)      # noqa: E731
    if kind == "leverage":
        return {"sit": ([(x + 0.8, y + 0.4 * inward)], True), "out": ([(x + 1.0, y - 3.5 * inward), (x + 1.5, y - 9.0 * inward)], False),
                "in": ([(x + 2.5, y + 3.5 * inward), (x + 5.0, y + 9.0 * inward)], False)}
    if kind == "cushion":
        return {"comeback": ([(x + 5.0, y), (x + 2.5, wide(y + 1.5 * out))], True), "fade": ([(min(x + 22.0, 109.0), wide(y + 4.0 * out))], False)}
    if kind == "choice":
        return {"out": ([(x + 1.0, y - 3.0 * inward), (x + 1.0, wide(y - 7.0 * inward))], False), "post": ([(min(x + 20.0, 109.0), y + 9.0 * inward)], False),
                "go": ([(min(x + 24.0, 109.0), wide(y - 1.0 * inward))], False)}
    return {"seam": ([(min(x + 24.0, 109.0), y)], False), "sit": ([(x + 1.5, y + 2.5 * inward)], True)}


BRANCH_DRAWN = 11.0             # yards : un schéma coupe là une branche qui file en profondeur


def drawn_branches(name: str, pts, ball_y: float) -> List[dict]:
    """Les branches d'une route à lecture, prêtes à dessiner (elles partent du dernier point de la route) ; vide pour une route ordinaire."""
    kind = OPTION_ROUTES.get(name or "")
    if not kind or not pts:
        return []
    x, y = pts[-1]
    return [{"name": k, "pts": [(min(px, x + BRANCH_DRAWN), py) for px, py in way], "settle": settle} for k, (way, settle) in option_branches(kind, x, y, ball_y).items()]


def route_shape(name: str):
    """(waypoints relatifs, le receveur se pose) d'une route préréglée ou dessinée."""
    return _parse_path(name) if ":" in name else ROUTES.get(name, ROUTES["hitch"])


def absolute_path(name: str, inward: int) -> str:
    """Route dessinée relative -> absolue pour un joueur dont « vers l'intérieur » vaut `inward` (+1 = vers la gauche)."""
    if not name.startswith("path:"):
        return name
    pts, settle = _parse_path(name)
    return "abs:" + ";".join(f"{dx:g},{d * inward:g}" for dx, d in pts) + ("!" if settle else "")


def route_points(name: str, x0: float, y0: float, side: int, los: Optional[float] = None) -> Tuple[List[Tuple[float, float]], bool]:
    """Waypoints absolus d'une route pour un receveur parti de (x0, y0) ; side = côté du ballon où il est aligné."""
    pts, settle = route_shape(name)
    inward = 1 if name.startswith("abs:") else -side if side else 1
    if name in CHIP_ROUTES and los is not None:             # un back part de derrière : son tracé se compte depuis la ligne, où il sort
        x0 = max(x0, los - 1.0)
    out = [(x0 + dx, clamp(y0 + d_in * inward, 1.0, FIELD_W - 1.0)) for dx, d_in in pts]
    return out, settle


SIGNATURE = {"shallow": "drag", "drive": "drag", "mesh": "drag", "y_cross": "deep_cross", "pa_leak": "leak", "dagger": "dig", "stick": "stick"}


# Jeux dont le conflit se joue entre deux voisins : `side` = les routes du #1, du #2 (et du #3) du côté joué, `far` = le plus à l'intérieur de l'autre côté,
# `back` : le back complète le triangle, on joue de son côté ; `not_away` : routes qu'on ne double pas de l'autre côté, remplacées par `away` (receveur, tight end).
SIDE_CORE = {
    "levels": {"side": ("quick_in", "dig"), "back": False, "not_away": ("quick_in", "dig"), "away": ("go", "stick")},
    "flood": {"side": ("go", "deep_out", "out"), "far": "drag", "back": True, "not_away": ("corner", "out", "go"), "away": ("curl", "curl")},
    "sail": {"side": ("go", "out", "flat"), "far": "drag", "back": True, "not_away": ("out", "go"), "away": ("curl", "curl")},
    "dagger": {"side": ("dig", "seam"), "far": "drag", "back": False, "not_away": ("dig", "seam"), "away": ("curl", "drag")},
    "mills": {"side": ("post", "dig"), "far": "drag", "back": False, "not_away": ("dig", "post"), "away": ("curl", "drag")},
    "switch": {"side": ("switch_in", "switch_out"), "back": False, "not_away": ("switch_in", "switch_out"), "away": ("go", "seam")},
    "smash": {"side": ("hitch", "corner", "flat"), "far": "drag", "wide": "post", "back": False, "not_away": ("corner",), "away": ("hitch", "drag")},      # le post opposé garde les safeties au milieu
    "rns_go": {"side": ("go", "seam_option", "flat"), "far": "seam_option", "wide": "fade_option", "back": True, "not_away": (), "away": ("fade_option", "seam_option")},
    "rns_streak": {"side": ("fade_option", "seam_option", "option"), "far": "seam_option", "wide": "fade_option", "back": False, "not_away": (), "away": ("fade_option", "seam_option")},
    "rns_switch": {"side": ("switch_read_in", "switch_read_out", "option"), "far": "option", "wide": "fade_option", "back": False, "not_away": (), "away": ("fade_option", "option")},
    "rns_choice": {"side": ("go", "option", "drag"), "far": "option", "wide": "choice_read", "back": False, "not_away": (), "away": ("choice_read", "option")},
    "rns_slide": {"side": ("curl", "option", "flat"), "far": "option", "wide": "choice_read", "back": True, "not_away": (), "away": ("choice_read", "option")},
    "snag": {"side": ("spot", "corner", "flat"), "back": True, "not_away": ("spot", "corner"), "away": ("hitch", "stick")},
}


def concept_routes(play_id: str, slots: Sequence, default: str = "short", side: int = 0) -> Dict[str, str]:
    """
    Route de chaque receveur pour ce concept depuis cet alignement. La table CONCEPT_ROUTES va par étiquette ; les jeux de
    SIDE_CORE dépendent de la place : leur combinaison se monte entre deux voisins, du côté le plus chargé.
    """
    table = CONCEPT_ROUTES.get(play_id, CONCEPT_ROUTES.get(default, {}))
    sig = SIGNATURE.get(play_id)
    if sig and all(table.get(s.label) != sig for s in slots if s.group in ("WR", "TE")):            # la route qui donne son nom au jeu est toujours courue
        here = {s.label for s in slots if s.group in ("WR", "TE")}
        for lab in ("SL", "SR", "SL2", "Y2", "H", "Y"):
            if lab in here:
                return {**table, lab: sig}
    core = SIDE_CORE.get(play_id)
    if core is None:
        return table
    drawn = bool(slots) and not hasattr(slots[0], "y")                          # places dessinées par le joueur : écart au ballon
    ball_y = 0.0 if drawn else next((s.y for s in slots if s.label == "C"), MID)
    off = lambda s: (s.dy if drawn else s.y) - ball_y      # noqa: E731
    recv = [s for s in slots if s.group in ("WR", "TE")]
    back = next((s for s in slots if s.label == "RB"), None)
    routes, best = dict(table), None
    for sign in ((side,) if side else (1, -1)):                                                        # le côté le plus chargé ; à égalité celui du back s'il en est, puis celui dont le #2 est un receveur ; sinon la gauche
        near = sorted((s for s in recv if off(s) * sign > 0), key=lambda s: -abs(off(s)))
        if len(near) >= 2:
            score = (len(near), bool(core["back"]) and back is not None and off(back) * sign > 0.5, near[1].group == "WR", sign)
            if best is None or score > best[0]:
                best = (score, near)
    if best is None:
        return table
    near = best[1]
    for s in recv:
        if s not in near and routes.get(s.label) in core["not_away"]:
            routes[s.label] = core["away"][0 if s.group == "WR" else 1]
    for s, r in zip(near, core["side"]):
        routes[s.label] = r
    far = sorted((s for s in recv if s not in near), key=lambda s: abs(off(s)))
    if core.get("far") and far:                                                 # le plus à l'intérieur de l'autre côté
        routes[far[0].label] = core["far"]
    if core.get("wide") and far:
        routes[far[-1].label] = core["wide"]
    return routes


def run_aim(play_id: str, ball_y: float) -> Tuple[float, float]:
    """Point visé à la ligne (y) et largeur du couloir pour une course (gauche = y croissants)."""
    return {"inside_left": (ball_y + 2.6, 1.6), "inside_center": (ball_y, 1.4), "inside_right": (ball_y - 2.6, 1.6),
            "outside_left": (ball_y + 11.5, 2.5), "outside_right": (ball_y - 11.5, 2.5),
            "power_left": (ball_y + 3.6, 1.4), "power_right": (ball_y - 3.6, 1.4),                       # entre le down block du tackle et le kick-out
            "counter_left": (ball_y + 3.6, 1.5), "counter_right": (ball_y - 3.6, 1.5),
            "toss_left": (ball_y + 14.0, 2.6), "toss_right": (ball_y - 14.0, 2.6),                       # toute la largeur
            "read_option_left": (ball_y + 7.5, 2.2), "read_option_right": (ball_y - 7.5, 2.2),
            "dive": (ball_y, 1.2), "trap_left": (ball_y + 1.2, 1.2), "trap_right": (ball_y - 1.2, 1.2),
            "iso_left": (ball_y + 2.8, 1.4), "iso_right": (ball_y - 2.8, 1.4),
            "stretch_left": (ball_y + 8.6, 2.4), "stretch_right": (ball_y - 8.6, 2.4),
            "buck_left": (ball_y + 8.5, 1.8), "buck_right": (ball_y - 8.5, 1.8),
            "triple_option_left": (ball_y + 13.0, 2.6), "triple_option_right": (ball_y - 13.0, 2.6),
            "qb_power_left": (ball_y + 3.0, 1.5), "qb_power_right": (ball_y - 3.0, 1.5),
            "reverse": (ball_y - 12.5, 2.6), "jet_sweep_left": (ball_y + 14.5, 2.8), "jet_sweep_right": (ball_y - 14.5, 2.8),
            "speed_option_left": (ball_y + 12.5, 2.5), "speed_option_right": (ball_y - 12.5, 2.5),
            "counter_read_left": (ball_y + 4.0, 1.8), "counter_read_right": (ball_y - 4.0, 1.8),
            "power_read_left": (ball_y + 3.4, 1.6), "power_read_right": (ball_y - 3.4, 1.6), "qb_draw": (ball_y, 1.4),
            "rpo_bubble_left": (ball_y + 2.6, 1.6), "rpo_bubble_right": (ball_y - 2.6, 1.6), "rpo_slant_left": (ball_y + 2.6, 1.6),
            "rpo_slant_right": (ball_y - 2.6, 1.6), "rpo_stick_left": (ball_y + 2.6, 1.6), "rpo_stick_right": (ball_y - 2.6, 1.6),
            "zone_slice_left": (ball_y + 3.6, 1.8), "zone_slice_right": (ball_y - 3.6, 1.8),
            "lead_stretch_left": (ball_y + 9.0, 2.4), "lead_stretch_right": (ball_y - 9.0, 2.4),
            "duo_left": (ball_y + 2.4, 1.6), "duo_right": (ball_y - 2.4, 1.6), "crack_toss_left": (ball_y + 13.0, 3.2), "crack_toss_right": (ball_y - 13.0, 3.2),
            "pin_pull_left": (ball_y + 9.0, 2.2), "pin_pull_right": (ball_y - 9.0, 2.2),
            "wham_left": (ball_y + 1.2, 1.3), "wham_right": (ball_y - 1.2, 1.3), "gt_counter_left": (ball_y + 4.2, 1.9), "gt_counter_right": (ball_y - 4.2, 1.9),
            "power_1b_left": (ball_y + 3.8, 1.5), "power_1b_right": (ball_y - 3.8, 1.5), "counter_lead_left": (ball_y + 4.2, 1.7), "counter_lead_right": (ball_y - 4.2, 1.7),
            "inside_veer_left": (ball_y + 3.5, 1.8), "inside_veer_right": (ball_y - 3.5, 1.8), "midline_left": (ball_y + 2.0, 1.6), "midline_right": (ball_y - 2.0, 1.6),
            "load_option_left": (ball_y + 11.0, 2.5), "load_option_right": (ball_y - 11.0, 2.5), "rpo_glance_left": (ball_y + 2.6, 1.6), "rpo_glance_right": (ball_y - 2.6, 1.6),
            "rpo_pop_left": (ball_y + 2.6, 1.6), "rpo_pop_right": (ball_y - 2.6, 1.6)}.get(play_id, (ball_y, 1.5))
