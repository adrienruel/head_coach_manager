"""
Front défensif créé par le joueur : il place sa ligne et ses linebackers. Le moteur 2D le joue tel quel, sans aucun bonus : seul l'alignement compte.

Les defensive backs (corners et safeties) sont facultatifs : sans eux, la couverture les place ; avec eux (groupes "CB" et "S"), ils partent de la case choisie
(safety dans la boîte, profondeur des corners...) et gardent la mission de la couverture appelée. Le front part avec une maîtrise de 0 (knowledge.unworked), compensée pour la ligne par
sa technique (un trou, deux trous ou bord, lue sur l'alignement) et pour les linebackers par leur connaissance du front de base.
"""
import hashlib
import json
import math
from typing import Dict, List, Tuple

from FootballEngine import assignments as AS, geometry as G
from FootballEngine.playbook import CUSTOM_FRONT_SPOTS, CUSTOM_FRONTS, DEF_PERSONNEL, DefFront

PREFIX = "custom:"
MAX_FRONTS = 10
LIMITS = {"DL": (0.5, 2.0), "LB": (1.0, 8.0), "CB": (0.5, 15.0), "S": (1.0, 25.0)}            # profondeur permise derrière la ligne de scrimmage
MAX_WIDTH, MIN_GAP = 14.0, 0.9
MAX_WIDTH_DB = 24.0
BACKS = ("CB", "S")
BOX_DEPTH = 6.5                                           # un défenseur « dans la boîte » : à moins de 6,5 yards de la ligne et entre les ailiers des tackles
LINE_WIDTH = 8.0                                          # un lineman ne s'aligne pas plus large (le wide 9 est à 8)
HEAD_UP, EDGE_WIDTH = 0.4, 6.5
EDGE_SPOT = 5.0


def start(personnel: str, front: str = "base", backs: bool = False) -> List[list]:
    """Spots d'un front du livre, comme le moteur l'aligne : [[étiquette, groupe, dx, dy]] ; backs=True ajoute les corners et les safeties (places usuelles de la couverture 3)."""
    p = DEF_PERSONNEL[personnel]
    out = []
    ys = sorted(G.front_ys(front, "dl_y", p.dl, G.DL_Y.get(p.dl, G.DL_Y[4])))
    out += [[f"DL{i + 1}", "DL", 1.0, y] for i, y in enumerate(ys[:p.dl])]
    lys = sorted(G.front_ys(front, "lb_y", p.lb, G.LB_Y.get(p.lb, G.LB_Y[3])))
    depth = G.FRONT_GEOM.get(front, {}).get("lb_dx", 0.0)
    for i, y in enumerate(lys[:p.lb]):
        edge = p.lb == 4 and i in (0, 3)
        out.append([f"LB{i + 1}", "LB", max(2.0, (2.0 if edge else 4.5) + depth), y])
    if backs:
        cb_y = [11.0, -11.0, 5.0, -5.0, 8.0, -8.0]
        out += [[f"CB{i + 1}", "CB", 6.5, sorted(cb_y[:p.cb], reverse=True)[i]] for i in range(p.cb)]
        s_spots = [(13.0, 0.0), (7.0, -4.0), (12.0, 9.0), (12.0, -9.0)]
        out += [[f"S{i + 1}", "S", s_spots[i][0], s_spots[i][1]] for i in range(p.s)]
    return out


def clean(d: dict) -> dict:
    """Définition normalisée (joueurs rangés de la droite à la gauche de l'attaque), ou ValueError avec la raison."""
    if not isinstance(d, dict):
        raise ValueError("Invalid front.")
    name = str(d.get("name") or "").strip()[:30]
    if not name or ":" in name:
        raise ValueError("Give your front a name (without ':').")
    personnel = str(d.get("personnel"))
    if personnel not in DEF_PERSONNEL:
        raise ValueError(f"Unknown personnel: {personnel}")
    need = {"DL": DEF_PERSONNEL[personnel].dl, "LB": DEF_PERSONNEL[personnel].lb}
    found: Dict[str, List[Tuple[float, float]]] = {"DL": [], "LB": [], "CB": [], "S": []}
    for s in d.get("spots") or []:
        group, dx, dy = str(s[1]), float(s[2]), float(s[3])
        if group not in found or not (math.isfinite(dx) and math.isfinite(dy)):
            raise ValueError("Invalid player.")
        low, high = LIMITS[group]
        if not low <= dx <= high:
            raise ValueError(f"A {group} must be {low} to {high} yards off the ball.")
        if abs(dy) > (LINE_WIDTH if group == "DL" else MAX_WIDTH_DB if group in BACKS else MAX_WIDTH):
            raise ValueError("A player is too wide.")
        found[group].append((round(dx, 1), round(dy, 1)))
    spots = []
    need.update(CB=DEF_PERSONNEL[personnel].cb, S=DEF_PERSONNEL[personnel].s)
    for group in ("DL", "LB"):
        if len(found[group]) != need[group]:
            raise ValueError(f"{personnel} needs {need[group]} {group}.")
        spots += [[f"{group}{i + 1}", group, dx, dy] for i, (dx, dy) in enumerate(sorted(found[group], key=lambda p: (p[1], p[0])))]
    if found["CB"] or found["S"]:                              # defensive backs : tous ou aucun (sans eux, la couverture les place)
        for group in BACKS:
            if len(found[group]) != need[group]:
                raise ValueError(f"{personnel} needs {need[group]} {group} (or none: the coverage places them).")
            spots += [[f"{group}{i + 1}", group, dx, dy] for i, (dx, dy) in enumerate(sorted(found[group], key=lambda p: (p[1], p[0])))]
    line = [s[3] for s in spots if s[1] == "DL"]
    for side in (1, -1):                                      # ligne équilibrée : sinon la protection ne peut pas suivre
        here = [y * side for y in line if y * side >= 0]
        if len(here) < len(line) // 2:
            raise ValueError(f"Keep at least {len(line) // 2} lineman(men) on each side of the center.")
        if sum(1 for y in here if y > EDGE_SPOT) > 1:
            raise ValueError("Only one lineman per side can line up outside the tackle area.")
    for i, a in enumerate(spots):
        for b in spots[i + 1:]:
            if math.hypot(a[2] - b[2], a[3] - b[3]) < MIN_GAP:
                raise ValueError(f"{a[0]} and {b[0]} are on top of each other.")
    return {"name": name, "personnel": personnel, "spots": spots}


def technique(d: dict) -> str:
    line = [s for s in d["spots"] if s[1] == "DL"]
    head_up = sum(1 for s in line if min(abs(s[3] - y) for y in G.OL_Y) <= HEAD_UP)
    if head_up * 2 > len(line):
        return "two_gap"
    return "edge" if sum(1 for s in line if abs(s[3]) >= EDGE_WIDTH) >= 2 else "one_gap"


def front_id(d: dict) -> str:
    """Identifiant joué en match (et clé de maîtrise « front:<id> ») ; l'empreinte change si l'alignement change : c'est un front neuf à apprendre."""
    body = {k: v for k, v in d.items() if k != "name"}
    key = f"{PREFIX}{d['name']}:{hashlib.sha1(json.dumps(body, sort_keys=True).encode()).hexdigest()[:8]}"
    CUSTOM_FRONTS[key] = DefFront(key, d["name"], (d["personnel"],), 0.0, 0.0, "your front")
    CUSTOM_FRONT_SPOTS[key] = [(s[1], s[2], s[3]) for s in d["spots"]]
    AS.DL_FRONT_TASK[key] = technique(d)
    return key


def has_backs(d: dict) -> bool:
    return any(s[1] in BACKS for s in d["spots"])


def box(d: dict) -> dict:
    """Combien de défenseurs dans la boîte (près de la ligne, entre les ailiers des tackles), dont les safeties ; 8 ou plus : boîte chargée. Sans defensive backs placés : les safeties viennent de la couverture."""
    wide = max(G.OL_Y) + 1.0
    inside = [s for s in d["spots"] if s[2] <= BOX_DEPTH and abs(s[3]) <= wide]
    return {"total": len(inside), "safeties": sum(1 for s in inside if s[1] == "S"), "placed": has_backs(d)}


def gaps(d: dict) -> List[dict]:
    """Qui tient quel trou : par côté (de l'attaque), A (centre-guard), B (guard-tackle), C (extérieur du tackle), D (large)."""
    tackle = max(G.OL_Y)
    guard = sorted(G.OL_Y)[3]
    edges = {"A": (0.0, guard), "B": (guard, tackle), "C": (tackle, tackle + 3.0), "D": (tackle + 3.0, 99.0)}
    out = []
    for side, sign in (("left", 1), ("right", -1)):
        for gap, (low, high) in edges.items():
            def inside(s):
                y = s[3] * sign
                return (low < y <= high) or (gap == "A" and y == 0.0)
            out.append({"side": side, "gap": gap, "line": sum(1 for s in d["spots"] if s[1] == "DL" and inside(s)),
                        "backers": sum(1 for s in d["spots"] if s[1] == "LB" and inside(s))})
    return out
