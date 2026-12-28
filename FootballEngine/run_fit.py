"""
Run fits : qui tient quoi contre la course. Un run fit fait partie d'une pression (FootballEngine/custom_pressure) : la même pression se lit contre la passe
(les chemins de rush) et contre la course (les trous et techniques de ce module), avec n'importe quel front. Un même front se joue ainsi en base,
en slant strong, en slant weak, en deux trous...

Chaque défenseur a un ou deux TROUS et une TECHNIQUE :

    un trou     one-gap : il est responsable de ce trou
    deux trous  two-gap : il tient les deux trous et choisit en lisant (technique « control »)
    aucun       roam : un linebacker libre, qui lit et va au ballon (très utile derrière une ligne en two-gap)

Un trou se nomme par sa place (A entre centre et guard, B entre guard et tackle, C à l'extérieur du tackle, wide au-delà) et son côté : strong ou weak.
On ne parle jamais de gauche et de droite : le côté fort est celui du tight end, sinon des receveurs, sinon le côté large du terrain (`strong_side`).
Les places sont celles de la pression (dl1.., lb1..). L'éditeur dessine le côté fort en haut de l'écran à droite des ordres de ligne ; au snap, si le
côté fort de l'attaque est de l'autre côté du terrain, tout est retourné : la place dl1 devient le lineman le plus fort ou le plus faible, selon le cas.
Un linebacker qui blitze par un trou tient ce trou contre la course : le chemin de son rush est son assignation.
Toute défense a un run fit : sans run fit dessiné, `default_fits` donne à la ligne, aux linebackers et au safety dans la boîte un trou chacun
(technique « gap »), quel que soit le front.
"""
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from FootballEngine import geometry as G
from FootballEngine.playbook import DEF_PERSONNEL

SIDES = ("strong", "weak")
GAP_NAMES = {"a": "A gap", "b": "B gap", "c": "C gap", "wide": "Wide"}
GAPS = {f"{g}_{s}": f"{label}, {s} side" for g, label in GAP_NAMES.items() for s in SIDES}
GAP_Y = {"a": 1.1, "b": 3.15, "c": 5.7, "wide": 8.5}                              # distance du centre (yards) du milieu de chaque trou
GAP_EDGES = (("a", 2.1), ("b", 4.2), ("c", 7.2))                                  # au-delà : wide
GAP_STEP = 2.1                                                                    # écart entre deux trous voisins (un lineman d'attaque)
TECHNIQUES = {"penetrate": "Penetrate (attacks the gap)", "control": "Control (holds the point, two-gap)", "slant": "Slant (angled into the gap)",
              "squeeze": "Squeeze (sets the edge, closes inside)", "spill": "Spill (crashes inside, opens the outside)", "fold": "Fold (fills behind a teammate)",
              "scrape": "Scrape (flows over the top when the run goes away)", "force": "Force (keeps the ball inside)", "contain": "Contain (keeps outside leverage)",
              "cutback": "Cutback (backside, deep)", "roam": "Roam (no gap: reads and goes to the ball)"}
TWO_GAPS = ("control", "fold", "scrape", "cutback")                               # techniques qui peuvent tenir deux trous
HEAD_UP = 0.4
RELEASE = 3.5                 # écart (yards) entre le porteur et son trou à partir duquel un défenseur de trou lâche son poste et poursuit
PRESETS = {"base": "Base: each player holds the gap he lines up in", "slant_strong": "Slant strong: the line slants toward the strength, the backers fit weak",
           "slant_weak": "Slant weak: the line slants away from the strength, the backers fit strong",
           "two_gap": "Two-gap: the line holds two gaps, the backers roam", "spill": "Spill: the edges crash, the outside backer forces"}


def gap_of(dy: float) -> str:
    """Trou (a, b, c, wide) où un défenseur est aligné ; dy = écart au ballon, en valeur absolue."""
    dy = abs(dy)
    for gap, edge in GAP_EDGES:
        if dy <= edge:
            return gap
    return "wide"


def gap_id(dy: float) -> str:
    """Trou et côté d'un défenseur aligné en dy (dy > 0 : côté fort)."""
    return f"{gap_of(dy)}_{'strong' if dy >= 0 else 'weak'}"


def strong_side(spots: List[Tuple[str, float]], ball_y: float) -> int:
    """Côté fort de l'attaque (+1 gauche, y croissants) : celui qui a le plus de tight ends, puis de receveurs ; à égalité, le côté large du terrain.
    spots : [(groupe, y)] de l'attaque."""
    score = {1: 0.0, -1: 0.0}
    for group, y in spots:
        if group not in ("TE", "WR", "RB") or abs(y - ball_y) < 0.9:
            continue
        score[1 if y > ball_y else -1] += {"TE": 3.0, "WR": 1.0, "RB": 0.5}[group]
    if score[1] != score[-1]:
        return 1 if score[1] > score[-1] else -1
    return -1 if ball_y > G.MID else 1


ALL_GAPS = tuple(f"{g}_{s}" for g in GAP_NAMES for s in SIDES)
BOX_DEPTH = 8.0                                        # un safety à moins de 8 yards de la ligne compte dans la boîte
_OPEN = {"a": 100.0, "b": 100.0, "c": 100.0, "wide": 4.2}       # prix d'un trou laissé libre : l'intérieur d'abord ; le bord trop loin est pour un défenseur arrière (support_fits)
_MOVE = {"DL": 3.0, "LB": 1.0, "S": 1.0}               # la ligne prend le trou où elle est alignée, les autres se déplacent autour d'elle
_ROAM = {"DL": 1000.0, "LB": 25.0, "S": 5.0}           # à trop de monde, c'est d'abord le safety qui reste libre


def _gap_y(gap: str) -> float:
    name, side = gap.rsplit("_", 1)
    return GAP_Y[name] if side == "strong" else -GAP_Y[name]


@lru_cache(maxsize=4096)
def _share(players: tuple, held: frozenset) -> tuple:
    """Répartition des trous libres : [(groupe, dy)] -> trou (ou None) de chacun, au moindre coût (déplacements + trous laissés libres)."""
    free = [g for g in ALL_GAPS if g not in held]
    best = {0: (0.0, ())}
    for group, dy in players:
        nxt = {}
        for mask, (cost, picks) in best.items():
            options = [(mask, cost + _ROAM[group], None)]
            options += [(mask | 1 << i, cost + _MOVE[group] * abs(dy - _gap_y(g)), g) for i, g in enumerate(free) if not mask >> i & 1]
            for m, c, g in options:
                if m not in nxt or c < nxt[m][0]:
                    nxt[m] = (c, picks + (g,))
        best = nxt
    total = lambda item: item[1][0] + sum(_OPEN[g.rsplit("_", 1)[0]] for i, g in enumerate(free) if not item[0] >> i & 1)
    return min(best.items(), key=total)[1][1]


def two_gap_front(front: Optional[str], spots: List[list]) -> bool:
    """Ligne à trois en two-gap (3-4, Okie, Tite, Odd stack, 3-3 stack) : la majorité des linemen est en face d'un lineman d'attaque."""
    line = [dy for _, group, _, dy in spots if group == "DL"]
    if len(line) != 3 or front in ("mug", "amoeba", "eagle", "goal_line"):
        return False
    return sum(_head_up(dy) is not None for dy in line) >= 2


def default_fits(spots: List[list], held=(), two_gap: bool = False) -> dict:
    """Run fit d'un front sans run fit dessiné : spots [[place, groupe, dx, dy]] (côté fort en dy > 0) des défenseurs qui ne blitzent pas,
    `held` les trous déjà tenus par les rushers. Rend {place: {gaps, tech}} ; un joueur en trop reste libre (absent du résultat).
    En two-gap, la ligne tient deux trous chacun, les linebackers de bout gardent l'extérieur et ceux de l'intérieur sont libres (roam)."""
    if two_gap:
        out = {slot: {"gaps": _two_gaps(dy)[:2], "tech": "control"} for slot, group, _, dy in spots if group == "DL"}
        for slot, group, _, dy in spots:
            if group == "LB" and abs(dy) >= GAP_Y["c"]:
                out[slot] = {"gaps": [f"wide_{'strong' if dy >= 0 else 'weak'}"], "tech": "force"}
        return out
    front = [(slot, group, round(dy * 2) / 2) for slot, group, dx, dy in spots if group in ("DL", "LB") or group == "S" and dx <= BOX_DEPTH]
    front.sort(key=lambda p: ("DL", "LB", "S").index(p[1]))
    picks = _share(tuple((group, dy) for _, group, dy in front), frozenset(held))
    return {slot: {"gaps": [gap], "tech": "gap"} for (slot, _, _), gap in zip(front, picks) if gap}


SUPPORT_MAX = 15.0                                     # au-delà (déplacement, profondeur, mission), personne ne vient
_DEEP, _MAN = 4.0, 2.0                                 # une mission profonde ou un homme à suivre : il vient en renfort après les autres


def support_fits(backs: List[list], fits: dict, held=()) -> dict:
    """Renfort de l'arrière sur les trous que la boîte ne tient pas : backs [[place, dx, dy, profond, homme]] des corners et safeties sans trou.
    L'intérieur d'abord (« gap »), puis chaque bord a son force player (« support ») : le corner en cover 2, le safety en cover 4, le nickel ou le corner du côté sans
    safety en cover 3. Le safety seul au milieu du terrain reste libre."""
    taken = set(held) | {g for row in fits.values() for g in row["gaps"]}
    free = [b for b in backs if not (b[1] > BOX_DEPTH and abs(b[2]) < 3.0)]
    out = {}
    for gaps, tech in ((ALL_GAPS[:6], "gap"), (ALL_GAPS[6:], "support")):
        todo = [g for g in gaps if g not in taken]
        while todo and free:
            cost = lambda b, g: abs(b[2] - _gap_y(g)) + 0.5 * b[1] + _DEEP * bool(b[3]) + _MAN * bool(b[4])      # noqa: E731
            b, g = min(((b, g) for b in free for g in todo), key=lambda x: cost(*x))
            if cost(b, g) > SUPPORT_MAX:
                break
            out[b[0]] = {"gaps": [g], "tech": tech}
            free.remove(b)
            todo.remove(g)
    return out


def slots_of(personnel: str) -> List[str]:
    """Les places du package : dl1.., lb1.., cb1.., s1.. (du côté fort au côté faible)."""
    p = DEF_PERSONNEL[personnel]
    return [f"{g}{i + 1}" for g, n in (("dl", p.dl), ("lb", p.lb), ("cb", p.cb), ("s", p.s)) for i in range(n)]


def clean(fits, personnel: str, rushing=()) -> dict:
    """Run fit normalisé {place: {gaps, tech}} ou ValueError. Vide : pas de run fit."""
    if not fits:
        return {}
    if not isinstance(fits, dict):
        raise ValueError("Invalid run fit.")
    slots, out = slots_of(personnel), {}
    for slot, row in fits.items():
        if slot not in slots:
            raise ValueError(f"Run fit: unknown player {slot}.")
        if slot in rushing:
            raise ValueError(f"Run fit {slot}: a rusher holds the gap he rushes through.")
        if not isinstance(row, dict):
            raise ValueError(f"Run fit {slot}: give gaps and a technique.")
        tech = str(row.get("tech") or "")
        gaps = [str(g) for g in row.get("gaps") or []]
        if tech not in TECHNIQUES:
            raise ValueError(f"Run fit {slot}: unknown technique {tech}.")
        if any(g not in GAPS for g in gaps) or len(set(gaps)) != len(gaps):
            raise ValueError(f"Run fit {slot}: unknown or repeated gap.")
        if tech == "roam":
            if gaps:
                raise ValueError(f"Run fit {slot}: a roaming player has no gap.")
        elif not gaps:
            raise ValueError(f"Run fit {slot}: give {TECHNIQUES[tech].split(' (')[0].lower()} a gap.")
        elif len(gaps) > 2 or (len(gaps) == 2 and tech not in TWO_GAPS):
            raise ValueError(f"Run fit {slot}: {TECHNIQUES[tech].split(' (')[0]} holds one gap" + (", control or fold hold two." if tech not in TWO_GAPS else "."))
        out[slot] = {"gaps": gaps, "tech": tech}
    return out


def line_task(fits: dict) -> Optional[str]:
    """Technique de la ligne que ce run fit fait travailler (assignations.DL_TASKS), ou None sans ligne assignée."""
    dl = [r for slot, r in fits.items() if slot.startswith("dl")]
    if not dl:
        return None
    if sum(1 for r in dl if r["tech"] == "control" or len(r["gaps"]) == 2) * 2 > len(dl):
        return "two_gap"
    return "edge" if sum(1 for r in dl if r["tech"] in ("squeeze", "spill")) * 2 > len(dl) else "one_gap"


def _head_up(dy: float) -> Optional[float]:
    """Position du lineman d'attaque en face duquel il est aligné, ou None."""
    near = min(G.OL_Y, key=lambda y: abs(abs(dy) - abs(y)))
    return abs(near) if abs(abs(dy) - abs(near)) <= HEAD_UP else None


def _two_gaps(dy: float) -> List[str]:
    """Les deux trous qu'un lineman tient : de chaque côté du lineman d'attaque en face de qui il est aligné (nez sur le centre : les deux A) ;
    s'il est dans un trou, ce trou et le suivant vers l'extérieur."""
    side = "strong" if dy >= 0 else "weak"
    order = [g for g, _edge in GAP_EDGES] + ["wide"]
    block = _head_up(dy)
    if block is None:
        i = order.index(gap_of(dy))
        return [f"{order[i]}_{side}", f"{order[min(i + 1, len(order) - 1)]}_{side}"]
    if block < 0.3:
        return ["a_strong", "a_weak"]
    i = round(block / GAP_STEP)                         # 1 : guard, 2 : tackle
    return [f"{order[i - 1]}_{side}", f"{order[min(i, len(order) - 1)]}_{side}"]


def preset(name: str, spots: List[list]) -> Optional[dict]:
    """Run fit d'un preset, lu sur l'alignement du front de base : spots [[place, groupe, dx, dy]] avec le côté fort en dy > 0.
    Rend {place: {gaps, tech}} ou None si le preset est inconnu. Le joueur peut ensuite tout changer."""
    if name not in PRESETS:
        return None
    out = {}
    lbs = [s for s in spots if s[1] == "LB"]
    outer = {sg: max((s[0] for s in lbs if s[3] * sg > 0), key=lambda slot: abs(next(x[3] for x in lbs if x[0] == slot)), default=None) for sg in (1, -1)}
    for slot, group, dx, dy in spots:
        if group not in ("DL", "LB"):
            continue
        side = "strong" if dy >= 0 else "weak"
        if name in ("base", "spill"):
            if group == "DL":
                if _head_up(dy) is not None:
                    gaps = _two_gaps(dy)
                    out[slot] = {"gaps": gaps[:1] if abs(dy) >= 0.3 else gaps, "tech": "control"}
                elif gap_of(dy) in ("c", "wide"):
                    out[slot] = {"gaps": [gap_id(dy)], "tech": "spill" if name == "spill" else "squeeze"}
                else:
                    out[slot] = {"gaps": [gap_id(dy)], "tech": "penetrate"}
            elif abs(dy) > 7.2 or (name == "spill" and slot in outer.values()):
                out[slot] = {"gaps": [f"wide_{side}"], "tech": "force"}
            else:
                out[slot] = {"gaps": [gap_id(abs(dy) - 1.0 if dy >= 0 else -(abs(dy) - 1.0))], "tech": "fold"}
        elif name in ("slant_strong", "slant_weak"):
            s = 1 if name == "slant_strong" else -1                     # +1 : vers le côté fort
            if group == "DL":
                out[slot] = {"gaps": [gap_id(dy + s * GAP_STEP)], "tech": "slant"}
            else:                                                       # les linebackers remplissent le trou que la ligne vient de quitter
                t = dy - s * GAP_STEP
                out[slot] = {"gaps": [gap_id(t - 1.0 if t >= 0 else t + 1.0)], "tech": "fold"}
        elif group == "DL":                                             # two_gap : la ligne tient deux trous, les linebackers lisent
            out[slot] = {"gaps": _two_gaps(dy)[:2], "tech": "control"}
        else:
            out[slot] = {"gaps": [], "tech": "roam"}
    return out


def holes(fits: dict, rush_paths: List[str], spots: List[list]) -> List[dict]:
    """Trous A, B et C que personne ne tient, par côté de course (strong ou weak) : les trous des défenseurs, les chemins des rushers (trous),
    le force et le contain (wide)."""
    if not fits and not rush_paths:
        return []
    held = set(rush_paths)
    for row in fits.values():
        held.update(row["gaps"])
        if row["tech"] in ("force", "contain"):
            held.update(g for g in row["gaps"] if g.startswith("wide"))
    return [{"run": side, "gap": g} for side in SIDES for g in ("a", "b", "c") if f"{g}_{side}" not in held]
