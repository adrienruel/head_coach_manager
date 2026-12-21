"""
Arbre des tracés : tous les tracés (familles) et les options qu'on ajoute à un tracé.

Un tracé s'écrit « base » ou « base+option+option » (une option au plus par catégorie) :
  break     speed (arrondi : garde sa vitesse) / hard (plant du pied : freine plus, repart plus fort si le receveur court bien ses tracés)
  end       sit (se pose au bout) / run (continue de courir)
  release   inside / outside (part d'un côté puis monte) / stutter (hésite : plus lent, mais difficile à presser)
  block     chip (frappe le rusher et part) / delay (bloque puis sort, quoi qu'il arrive) / check (reste s'il a un rusher libre, sinon sort)
Les options « block » sont réservées aux TE et aux backs.
Points : (profondeur depuis le départ, vers l'intérieur du terrain).
"""
from typing import Dict, Tuple

# nouveaux tracés : id -> (points, se pose au bout)
EXTRA: Dict[str, Tuple[Tuple[Tuple[float, float], ...], bool]] = {
    # jeu rapide
    "quick_hitch": (((3.5, 0.0), (2.8, 0.3)), True),
    "arrow": (((1.0, -2.0), (4.0, -10.0)), False),
    "swing": (((-1.5, -5.0), (0.5, -10.0), (5.0, -12.0)), False),
    "sit": (((4.0, 3.0), (5.5, 7.0)), True),
    "whip": (((3.0, 0.0), (5.0, 4.0), (5.0, -5.0)), False),
    "zig": (((2.0, 0.0), (5.5, 4.0), (7.5, -5.0)), False),
    "return": (((5.0, 0.0), (5.5, -3.0), (5.5, 6.0)), False),
    "pivot": (((5.0, 0.0), (6.0, 3.0), (4.5, -2.5)), True),
    "glance": (((3.0, 0.0), (8.0, 3.5), (18.0, 8.0)), False),
    # intermédiaire
    "in": (((10.0, 0.0), (10.5, 12.0)), False),
    "drift": (((8.0, 0.0), (13.0, 7.0)), True),
    "sail": (((10.0, 0.0), (17.0, -10.0)), False),
    "over": (((8.0, 1.0), (14.0, 12.0), (16.0, 34.0)), False),
    "middle_sit": (((6.0, 2.0), (10.0, 4.0)), True),
    "back_shoulder": (((10.0, 0.0), (22.0, -3.0), (20.0, -4.0)), True),
    # profond
    "deep_curl": (((18.0, 0.0), (16.0, 1.5)), True),
    "skinny_post": (((10.0, 0.0), (32.0, 4.5)), False),
    "deep_post": (((16.0, 0.0), (36.0, 11.0)), False),
    "deep_corner": (((16.0, 0.0), (28.0, -10.0)), False),
    "bender": (((12.0, 0.0), (20.0, 6.0), (23.0, 13.0)), False),
    # doubles mouvements
    "post_corner": (((10.0, 0.0), (15.0, 4.0), (28.0, -9.0)), False),
    "corner_post": (((10.0, 0.0), (15.0, -4.0), (30.0, 9.0)), False),
    "out_and_up": (((6.0, 0.0), (7.0, -5.0), (30.0, -6.0)), False),
    "sluggo": (((2.0, 0.0), (6.0, 4.0), (30.0, 3.0)), False),
    "dig_and_go": (((11.0, 0.0), (12.0, 5.0), (32.0, 5.0)), False),
    "hitch_and_go": (((6.0, 0.0), (5.3, 0.4), (34.0, 0.0)), False),
    "whip_and_go": (((4.0, 0.0), (5.5, 3.0), (7.0, -3.0), (30.0, -5.0)), False),
    # backs
    "rail": (((1.0, -5.0), (4.0, -8.0), (26.0, -8.0)), False),
    "shoot": (((0.0, -4.0), (2.0, -12.0)), False),
    "middle_leak": (((2.0, 1.0), (8.0, 2.0), (12.0, 2.0)), False),
    "quick_angle": (((1.0, -2.0), (3.0, 2.0), (5.0, 7.0)), False),
}

# familles (l'ordre est celui des menus) ; les chiffres de l'arbre classique 0-9 sont dans NUMBERS
FAMILIES: Dict[str, Tuple[str, ...]] = {
    "Route tree 0-9": ("hitch", "flat", "slant", "comeback", "curl", "out", "dig", "corner", "post", "go"),
    "Quick game": ("quick_hitch", "stick", "quick_out", "quick_in", "arrow", "spot", "sit", "choice", "whip", "zig", "return", "pivot", "glance"),
    "Intermediate": ("in", "deep_out", "drift", "sail", "y_opt", "middle_sit", "stick_go", "back_shoulder", "fade_stop"),
    "Crossers": ("drag", "deep_cross", "over"),
    "Deep": ("seam", "fade", "skinny_post", "deep_post", "deep_corner", "deep_curl", "bender"),
    "Double moves": ("double_move", "post_corner", "corner_post", "out_and_up", "sluggo", "dig_and_go", "hitch_and_go", "whip_and_go"),
    "Backs and tight ends": ("checkdown", "swing", "shoot", "angle", "quick_angle", "wheel", "rail", "middle_leak", "leak"),
}
NUMBERS = {name: i for i, name in enumerate(FAMILIES["Route tree 0-9"])}

MODS: Dict[str, Dict[str, str]] = {
    "break": {"speed": "speed cut (rounded)", "hard": "hard cut (plant)"},
    "end": {"sit": "sit at the end", "run": "keep running"},
    "release": {"inside": "inside release", "outside": "outside release", "stutter": "stutter release"},
    "block": {"chip": "chip then release", "delay": "block then release", "check": "check release"},
}
CATEGORY = {m: cat for cat, mods in MODS.items() for m in mods}


def split(name: str) -> Tuple[str, Tuple[str, ...]]:
    base, *mods = name.split("+")
    return base, tuple(mods)


def mods_ok(mods: Tuple[str, ...]) -> bool:
    return all(m in CATEGORY for m in mods) and len({CATEGORY[m] for m in mods}) == len(mods)


def blocks_first(name: str) -> bool:
    return any(CATEGORY.get(m) == "block" for m in split(name)[1])
