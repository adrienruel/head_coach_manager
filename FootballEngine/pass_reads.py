"""
Ordre et moment des lectures du QB (moteur 2D).

L'ordre vient du concept : READS donne, pour chaque jeu du livre, les routes dans l'ordre où le QB les regarde (un jeu du joueur a le sien, read_labels).
Le moment vient de la route : le QB regarde un receveur quand il arrive à sa cassure (ou quand il a pris de la profondeur, sur une route verticale), pas à heure fixe.
"""
import math

READS = {k: tuple(v.split()) for k, v in {
    "short": "quick_out hitch stick quick_in checkdown", "intermediate": "dig curl out checkdown", "deep": "post go corner dig seam checkdown",
    "slant": "slant flat stick checkdown", "mesh": "drag curl checkdown go", "hitch": "hitch stick checkdown", "curl": "curl flat out checkdown",
    "dig": "dig curl out stick checkdown", "out": "out quick_out stick flat", "flood": "corner out drag flat curl", "post": "post dig drag checkdown seam",
    "verticals": "seam go checkdown", "corner": "corner flat seam checkdown", "comeback": "comeback stick seam checkdown",
    "double_move": "double_move post corner checkdown seam", "smash": "corner hitch flat checkdown", "drive": "drag dig stick checkdown go",
    "y_cross": "deep_cross dig checkdown seam go", "pa_leak": "leak post dig flat go", "flea_flicker": "post go corner seam", "spacing": "stick hitch flat checkdown",
    "shallow": "drag dig checkdown go", "swing": "swing stick quick_out hitch", "choice": "choice stick hitch checkdown", "levels": "quick_in dig stick checkdown",
    "dagger": "dig drag seam curl checkdown", "angle": "angle stick curl hitch", "texas": "angle stick curl hitch", "pa_texas": "angle stick curl hitch",
    "rb_delay": "angle stick curl hitch", "mills": "post dig drag curl checkdown", "wheel": "wheel curl dig stick go", "fade": "fade seam checkdown",
    "deep_out": "deep_out dig seam checkdown", "pa_post": "post deep_cross drag flat", "pa_boot": "drag out deep_cross corner flat", "pa_cross": "deep_cross dig drag flat go",
    "pa_dig": "dig drag flat go", "switch": "switch_in switch_out seam go checkdown", "mesh_wheel": "drag wheel post", "mesh_dig": "drag dig checkdown go",
    "snag": "spot corner flat stick hitch", "double_smash": "corner hitch flat", "stick": "stick flat quick_out go", "stick_nod": "stick_go seam checkdown go",
    "fade_stop": "fade_stop curl checkdown", "y_option": "y_opt curl dig checkdown", "hi_lo": "curl hitch flat", "sprint_out": "corner stick flat deep_cross",
    "waggle": "deep_cross out leak flat", "sail": "out go drag flat curl", "bang8": "post dig checkdown seam", "yankee": "deep_cross post flat hitch",
    "deep_cross": "deep_cross corner checkdown seam", "pa_wheel": "wheel post out flat", "all_curls": "curl checkdown", "pa_drive": "drag leak post curl flat",
    "pa_power_cross": "deep_cross curl flat go", "pa_te_corner": "corner post flat go", "pa_sprint": "corner stick flat deep_cross", "rub_pick": "slant quick_out flat checkdown",
    "te_whip": "whip curl dig checkdown", "glance": "slant flat hitch", "pop_pass": "seam hitch flat go", "dino": "post curl checkdown", "twin_post": "post drag checkdown",
    "sluggo": "slant_go seam checkdown", "pa_shot": "post go drag flat"}.items()}

VERTICAL = {"go", "seam", "fade", "stick_go", "slant_go", "double_move", "switch_in", "switch_out", "wheel"}
VERTICAL_AT = 11.0         # une route verticale se lance quand le receveur a pris cette profondeur (yards depuis son départ)
DRAG_AT = 9.0              # une drag se lance quand le receveur a couru cette distance vers l'autre côté
BREAK = math.radians(28)   # changement de direction qui fait une cassure


def order(concept_id: str, bodies, book_order) -> list:
    """Les receveurs en route, dans l'ordre du concept ; à route égale, l'ordre des postes du livre."""
    rank = {r: i for i, r in enumerate(READS.get(concept_id, ()))}
    place = {id(p): i for i, p in enumerate(book_order)}
    late = {"checkdown": 1, "block": 2}
    mine = [b for b in bodies if b.state == "route"]
    for b in mine:
        b.info["quick"] = concept_id == "pop_pass"
    mine.sort(key=lambda b: (rank.get(b.info.get("route"), 50 + late.get(b.info.get("route"), 0)), place.get(id(b.p), 99)))
    return [b.p for b in mine]


def break_index(b) -> int:
    """Indice du point de passage où la route casse ou s'arrête."""
    if "break" not in b.info:
        pts, k = [(b.x0, b.y0)] + list(b.route), len(b.route) - 1
        for i in range(1, len(pts) - 1):
            a = math.atan2(pts[i][1] - pts[i - 1][1], pts[i][0] - pts[i - 1][0])
            c = math.atan2(pts[i + 1][1] - pts[i][1], pts[i + 1][0] - pts[i][0])
            if abs((c - a + math.pi) % (2 * math.pi) - math.pi) > BREAK:
                k = i - 1
                break
        b.info["break"] = k
    return b.info["break"]


def ready(b, t: float, early: float) -> bool:
    """Le receveur est-il à sa cassure ? `early` : yards d'avance avec lesquels ce QB sait lancer."""
    if t < b.info.get("release", 0.0):
        return False
    if b.info.get("route") in VERTICAL and b.info.get("quick"):                # pop pass : le ballon part dès que le linebacker est dépassé
        return b.x - b.x0 >= 4.5
    if b.info.get("route") in VERTICAL:
        return b.x - b.x0 >= VERTICAL_AT - early
    if b.info.get("route") == "drag":                        # il se lance quand il a traversé le trafic du milieu
        return abs(b.y - b.y0) >= DRAG_AT - early
    k = break_index(b)
    return b.wp > k or not b.route or b.dist_to(*b.route[k]) < 0.8 + early
