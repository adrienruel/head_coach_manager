"""
Les shifts, nommés comme sur un tableau de coach. Trois façons de les appeler :

  - « Twins to Trips » (`to:<formation>`) : on part d'une formation, on arrive dans une autre ;
  - une règle (`rule:<id>`) : « mirror », « trade »... Elle s'applique à n'importe quelle formation de départ, donc elle se recalcule quand le départ change.

  - un départ (`from:<id>`) : « Scatter to Trips ». La formation appelée est celle d'ARRIVÉE ; le mot dit d'où les joueurs partent pour la cacher.

Un shift déplacé à la main n'a pas de nom. Dans tous les cas le terrain ne connaît que des places : {étiquette: (dx, dy)}.
"""
import itertools
from typing import Dict, List, Optional, Tuple

from FootballEngine import custom_formation as CF
from FootballEngine.playbook import FORMATIONS, formation_allowed

TO, RULE, FROM = "to:", "rule:", "from:"
ON, OFF_LINE = -0.4, -1.2
H_DEPTH = -1.4                  # aile : juste derrière la ligne
INLINE = 7.5                    # un TE plus près que ça est collé à la ligne
RULES = {
    "flip": ("Mirror", "The whole formation turns around: the strong side changes. Each player takes the closest spot, so the wide receivers stay on their side."),
    "trade": ("Trade", "The tight end changes sides; the receivers step on or off the line to stay legal."),
    "swap": ("Swap", "The two outside receivers change sides."),
    "back_over": ("Back over", "The backs move to the other side of the quarterback."),
    "empty": ("Empty", "The running back leaves the backfield and lines up wide, on the side with fewer receivers."),
}

STARTS = {
    "flip": ("Flip", "The tight end and the H each line up on the opposite side from their spot, then shift into the formation."),
    "bounce": ("Bounce", "The tight end and the H line up as tight ends on the side away from the formation, then shift into it."),
    "scatter": ("Scatter", "The tight end, the flanker and the H line up in a tight bunch on the right, then shift into the formation."),
}


def _h_back(spots):
    """Le « H » du playbook : le receveur du slot, sinon le second tight end, sinon le back le plus profond quand il y en a deux."""
    by = {s.label: s for s in spots}
    backs = sorted((s for s in spots if s.group == "RB"), key=lambda s: s.dx)
    return next((by[k] for k in ("SL", "SR", "Y2") if k in by), backs[0] if len(backs) > 1 else None)


def hide(call: str, goal) -> tuple:
    """L'alignement de départ d'un shift `from:` qui arrive dans la formation `goal` ; ValueError avec la raison."""
    name = call[len(FROM):]
    if name not in STARTS:
        raise ValueError(f"unknown shift: {name}")
    label_, goal = STARTS[name][0], tuple(goal)
    by, h = {s.label: s for s in goal}, _h_back(goal)
    te = by.get("Y")
    if te is None or h is None and name != "flip":
        raise ValueError(f"{label_} needs a tight end" + ("" if name == "flip" else " and an H (a slot receiver, a second tight end or a second back)"))
    if name in ("flip", "bounce"):
        away = -1 if te.dy > 0 else 1
        free = lambda dx, y: all((s.dx - dx) ** 2 + (s.dy - away * y) ** 2 >= CF.MIN_SPACING ** 2 for s in goal if s is not te and s is not h)      # noqa: E731
        y = next((v for v in (max(5.2, min(abs(te.dy), INLINE)), 5.2, 5.8, 6.4, 7.0, INLINE) if free(ON, v)), 5.2)          # au bout de la ligne, à côté de qui s'y trouve déjà
        start = {te.label: (ON, away * y)}
    if name == "flip" and h is not None and abs(h.dy) >= 0.5:            # un H dans l'axe (derrière le F) n'a pas de côté opposé : seul le tight end bouge
        taken = [(s.dx, s.dy) for s in goal if s is not te and s is not h] + [start[te.label]]
        side = -1 if h.dy > 0 else 1
        spot = next((abs(h.dy) + k / 5 for k in range(21) if all((dx - h.dx) ** 2 + (dy - side * (abs(h.dy) + k / 5)) ** 2 >= 1.96 for dx, dy in taken)), abs(h.dy))
        start[h.label] = (h.dx, side * round(spot, 2))
    if name == "bounce":
        start.update({h.label: (H_DEPTH, away * next((y + 1.4 + k / 5 for k in range(16) if free(H_DEPTH, y + 1.4 + k / 5)), y + 1.4))})
    if name == "scatter":
        if "Z" not in by:
            raise ValueError("Scatter needs a flanker (Z)")
        start = {te.label: (ON, -6.8), h.label: (H_DEPTH, -5.4), "Z": (H_DEPTH, -8.2)}
    for lab, (dx, dy) in start.items():
        hit = next((s.label for s in goal if s.label not in start and (s.dx - dx) ** 2 + (s.dy - dy) ** 2 < CF.MIN_SPACING ** 2), None)
        if hit:
            raise ValueError(f"{label_} is not possible with this formation: {hit} already stands where {lab} would start")
    out = _put(goal, start)
    seen = lambda spots: sorted((s.group, s.on_line, round(s.dy)) for s in spots)      # noqa: E731
    if seen(out) == seen(goal):
        raise ValueError(f"{label_} hides nothing here: the two sides look the same")
    return out


def _legal_line(spots) -> tuple:
    """Un seul homme sur la ligne de chaque côté : le TE collé s'il y en a un, sinon le receveur le plus large ; les autres receveurs reculent d'un pas."""
    out = {s.label: s for s in spots}
    for sign in (1, -1):
        side = [s for s in spots if s.group in ("WR", "TE") and s.dx > -2.5 and sign * s.dy > 0]
        if not side:
            continue
        tight = [s for s in side if s.group == "TE" and abs(s.dy) <= INLINE and s.on_line]
        end = tight[0] if tight else max(side, key=lambda s: abs(s.dy))
        for s in side:
            if s is end:
                out[s.label] = CF.Spot(s.label, s.group, s.dx if s.on_line else ON, s.dy)
            elif s.on_line and s not in tight:
                out[s.label] = CF.Spot(s.label, s.group, OFF_LINE, s.dy)
    return tuple(out[s.label] for s in spots)


def _put(spots, places: Dict[str, Tuple[float, float]]) -> tuple:
    return tuple(CF.Spot(s.label, s.group, *places[s.label]) if s.label in places else s for s in spots)


def apply_rule(rule: str, spots) -> Optional[tuple]:
    """Alignement d'arrivée, ou None si la règle n'a personne à déplacer."""
    spots = tuple(spots)
    mirror = lambda s: (s.dx, -s.dy)      # noqa: E731
    if rule == "flip":
        return _arrive(spots, tuple(CF.Spot(s.label, s.group, *mirror(s)) for s in spots), True)      # chacun prend la place la plus proche : les receveurs larges restent de leur côté
    if rule == "trade":
        tes = sorted((s for s in spots if s.group == "TE"), key=lambda s: abs(s.dy))
        if not tes:
            return None
        te = tes[0]
        others = [s for s in spots if s is not te and s.dy * te.dy < 0]
        y = -te.dy
        while any(abs(s.dy - y) < CF.MIN_SPACING + 0.4 and abs(s.dx - te.dx) < CF.MIN_SPACING for s in others):      # la place est prise : à l'extérieur du premier
            y += 1.6 if y > 0 else -1.6
        return _legal_line(_put(spots, {te.label: (te.dx, y)}))
    if rule == "swap":
        ends = [max((s for s in spots if s.group == "WR" and sign * s.dy > 0), key=lambda s: abs(s.dy), default=None) for sign in (1, -1)]
        if None in ends:
            return None
        a, b = ends
        return _put(spots, {a.label: (b.dx, b.dy), b.label: (a.dx, a.dy)})
    backs = [s for s in spots if s.group == "RB" and s.dx < -2.0]
    if not backs:
        return None
    rb = backs[0]
    if rule == "back_over":
        return _put(spots, {s.label: mirror(s) for s in backs}) if any(abs(s.dy) > 0.5 for s in backs) else None
    if rule == "empty":
        out = [s for s in spots if s is not rb]
        left, right = (sum(1 for s in out if sign * s.dy > 0) for sign in (1, -1))
        sign = 1 if left <= right else -1
        widest = max((abs(s.dy) for s in out if sign * s.dy > 0), default=8.0)
        return _put(spots, {rb.label: (OFF_LINE, sign * min(20.0, widest + 4.0))})
    return None


def _arrive(spots, target, snap_same: bool) -> tuple:
    """Qui va où : chaque poste prend ses places d'arrivée en marchant le moins possible. Si le QB ne snappe pas de la même façon, les backs déjà dans le champ arrière y restent."""
    places = {}
    for group in ("RB", "TE", "WR"):
        mine, theirs = [s for s in spots if s.group == group], [s for s in target if s.group == group]
        best = min(itertools.permutations(theirs), key=lambda p: sum((a.dx - b.dx) ** 2 + (a.dy - b.dy) ** 2 for a, b in zip(mine, p)))
        for s, t in zip(mine, best):
            if group == "RB" and not snap_same and s.dx < -2.0 and t.dx < -2.0:
                continue
            places[s.label] = (t.dx, t.dy)
    return _put(spots, places)


def targets(personnel: str, own=()) -> List[dict]:
    """Formations d'arrivée possibles pour ce personnel : celles du livre, puis celles du joueur."""
    book = [{"id": TO + k, "label": f.get("set_label") or f.get("label") or k, "mine": False} for k, f in FORMATIONS.items()
            if formation_allowed(k, personnel, "pass") or formation_allowed(k, personnel, "run")]
    return book + [{"id": TO + "my:" + f["name"], "label": f["name"], "mine": True} for f in own if f["personnel"] == personnel]


def places(call: str, spots, personnel: str, snap: str, own=()) -> Dict[str, Tuple[float, float]]:
    """{étiquette: place d'arrivée} des seuls joueurs qui bougent ; ValueError avec la raison."""
    from FootballEngine import custom_play as CP
    if call.startswith(RULE):
        rule = call[len(RULE):]
        if rule not in RULES:
            raise ValueError(f"unknown shift: {rule}")
        end = apply_rule(rule, spots)
        if end is None:
            raise ValueError(f"{RULES[rule][0]} moves nobody from this formation")
        problems = CF.validate(end, personnel, snap).errors
        if problems and CF.validate(spots, personnel, snap).legal:
            raise ValueError(f"{RULES[rule][0]} is not possible from this formation: {problems[0]}")
    elif call.startswith(TO):
        name = call[len(TO):]
        if name.startswith("my:"):
            found = next((f for f in own if f["name"] == name[3:] and f["personnel"] == personnel), None)
            if found is None:
                raise ValueError(f"formation not found: {name[3:]}")
            target, same = tuple(CF.Spot(*s) for s in found["spots"]), found["snap"] == snap
        elif any(t["id"] == call for t in targets(personnel)):
            target, same = CP.from_formation(name, personnel), FORMATIONS[name]["snap"] == snap
        else:
            raise ValueError(f"no {name.replace('_', ' ')} with this personnel")
        end = _arrive(spots, target, same)
    else:
        raise ValueError(f"unknown shift: {call}")
    before = {s.label: s for s in spots}
    return {s.label: (round(s.dx, 2), round(s.dy, 2)) for s in end if abs(s.dx - before[s.label].dx) > 0.05 or abs(s.dy - before[s.label].dy) > 0.05}


def label(call: str) -> str:
    """« Trade » ou « to Trips »."""
    if call.startswith(RULE):
        return RULES.get(call[len(RULE):], (call,))[0]
    if call.startswith(FROM):
        return STARTS.get(call[len(FROM):], (call,))[0]
    name = call[len(TO):]
    f = FORMATIONS.get(name)
    return "to " + (name[3:] if name.startswith("my:") else (f.get("set_label") or f.get("label") or name) if f else name)


def full_name(call: str, start: str = "", end: str = "") -> str:
    """Le nom complet, comme on l'annonce : « Twins to Trips » (formation à formation), « Bounce to Trips » (règle, puis formation d'arrivée)."""
    if not call:
        return ""
    if call.startswith(TO):
        return f"{start} {label(call)}".strip()
    return f"{label(call)} to {end}" if end else label(call)


__all__ = ["full_name", "RULES", "RULE", "TO", "FROM", "STARTS", "apply_rule", "hide", "label", "places", "targets"]
