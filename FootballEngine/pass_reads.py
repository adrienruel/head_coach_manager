"""
Ordre et moment des lectures du QB (moteur 2D).

L'ordre vient du concept : READS donne, pour chaque jeu du livre, les routes dans l'ordre où le QB les regarde (un jeu du joueur a le sien, read_labels).
Le moment vient de la route : le QB regarde un receveur quand il arrive à sa cassure (ou quand il a pris de la profondeur, sur une route verticale), pas à heure fixe.
"""
import math

READS = {k: tuple(v.split()) for k, v in {
    "short": "quick_out hitch stick quick_in checkdown", "intermediate": "dig curl out checkdown", "deep": "post go corner dig seam checkdown",
    "slant": "slant flat stick checkdown", "mesh": "drag curl checkdown go", "hitch": "hitch stick checkdown", "curl": "curl flat out checkdown",
    "dig": "dig curl out stick checkdown", "out": "out quick_out stick flat", "flood": "deep_out out flat drag go curl", "post": "post dig drag checkdown seam",
    "verticals": "seam go checkdown", "corner": "corner flat seam checkdown", "comeback": "comeback stick seam checkdown",
    "double_move": "double_move post corner checkdown seam", "smash": "corner hitch flat checkdown", "drive": "drag dig stick checkdown go",
    "y_cross": "deep_cross dig checkdown seam go", "pa_leak": "leak post dig flat go", "flea_flicker": "post go corner seam", "spacing": "stick hitch flat checkdown",
    "shallow": "drag dig checkdown go", "swing": "swing stick quick_out hitch", "choice": "choice stick hitch checkdown", "levels": "quick_in dig stick checkdown",
    "dagger": "dig seam drag curl checkdown", "angle": "angle stick curl hitch", "texas": "angle stick curl hitch", "pa_texas": "angle stick curl hitch",
    "rb_delay": "angle stick curl hitch", "mills": "post dig drag curl checkdown", "wheel": "wheel curl dig stick go", "fade": "fade seam checkdown",
    "deep_out": "deep_out dig seam checkdown", "pa_post": "post deep_cross drag flat", "pa_boot": "drag out deep_cross corner flat", "pa_cross": "deep_cross dig drag flat go",
    "pa_dig": "dig drag flat go", "switch": "switch_in switch_out seam go checkdown", "mesh_wheel": "drag wheel post", "mesh_dig": "drag dig checkdown go",
    "snag": "corner spot flat stick hitch", "double_smash": "corner hitch flat", "stick": "stick flat quick_out go", "stick_nod": "stick_go seam checkdown go",
    "fade_stop": "fade_stop curl checkdown", "y_option": "y_opt curl dig checkdown", "hi_lo": "curl hitch flat", "sprint_out": "corner stick flat deep_cross",
    "waggle": "deep_cross out leak flat", "sail": "out flat drag go curl", "bang8": "post dig checkdown seam", "yankee": "deep_cross post flat hitch",
    "deep_cross": "deep_cross corner checkdown seam", "pa_wheel": "wheel post out flat", "all_curls": "curl checkdown", "pa_drive": "drag leak post curl flat",
    "pa_power_cross": "deep_cross curl flat go", "pa_te_corner": "corner post flat go", "pa_sprint": "corner stick flat deep_cross", "rub_pick": "slant quick_out flat checkdown",
    "te_whip": "whip curl dig checkdown", "glance": "slant flat hitch", "pop_pass": "seam hitch flat go", "dino": "post curl checkdown", "twin_post": "post drag checkdown",
    "sluggo": "slant_go seam checkdown", "rns_go": "seam_option flat fade_option go checkdown", "rns_streak": "seam_option option fade_option checkdown",
    "rns_switch": "switch_read_in switch_read_out option fade_option checkdown", "rns_choice": "choice_read option drag go checkdown",
    "rns_slide": "option flat curl choice_read checkdown", "pa_shot": "post go drag flat"}.items()}

VERTICAL = {"go", "seam", "fade", "stick_go", "slant_go", "double_move", "switch_in", "switch_out", "wheel", "skinny_post", "dig_and_go", "whip_and_go", "rail"}
FAKES = ("double_move", "slant_go", "stick_go", "post_corner", "corner_post", "dig_and_go", "whip_and_go")          # vendent une première cassure avant la vraie
VERTICAL_AT = 11.0         # une route verticale se lance quand le receveur a pris cette profondeur (yards depuis son départ)
MESH_PAST = 2.5            # ... et le croiseur d'un mesh quand il a dépassé le croisement
FLAT_AT = 4.0              # une flat se lance quand il a pris de la largeur, bien avant la touche
DRAG_AT = 4.0              # une drag se lance quand le receveur a couru cette distance vers l'autre côté
SEAM_AT = 8.0              # une seam se lance plus tôt, entre les linebackers et les safeties
BREAK = math.radians(28)   # changement de direction qui fait une cassure


def order(concept_id: str, bodies, book_order, roll: float = 0.0, ball_y: float = 0.0) -> list:
    """Les receveurs en route, dans l'ordre du concept ; à route égale, l'ordre des postes du livre. `roll` (+1 / -1) : le QB sort de ce côté, il lit d'abord ce qui finit devant lui."""
    rank = {r: i for i, r in enumerate(READS.get(concept_id, ()))}
    place = {id(p): i for i, p in enumerate(book_order)}
    late = {"checkdown": 1, "block": 2}
    mine = [b for b in bodies if b.state == "route"]
    for b in mine:
        b.info["quick"] = concept_id == "pop_pass"
    away = lambda b: roll != 0.0 and (not b.route or (b.route[-1][1] - ball_y) * roll < 1.0)      # noqa: E731
    mine.sort(key=lambda b: (away(b), rank.get(b.info.get("route"), 50 + late.get(b.info.get("route"), 0)), place.get(id(b.p), 99)))
    return [b.p for b in mine]


def drawn(concept_id: str, runners, ball_y: float, roll: float = 0.0, labels=()) -> dict:
    """
    {étiquette: 1 ou 2} : première et deuxième lecture à montrer sur un dessin, selon le même ordre que `order`. `runners` : (étiquette, route, y d'arrivée) ; `labels` : l'ordre d'un
    concept du joueur. Deux receveurs sur la même route portent le même numéro : le QB choisit entre eux sur le duel qu'il voit avant le snap.
    """
    if labels:
        keys = {lab: labels.index(lab) for lab, _, _ in runners if lab in labels}
    elif concept_id in READS:
        rank = {r: i for i, r in enumerate(READS[concept_id])}
        keys = {lab: (roll != 0.0 and (y - ball_y) * roll < 1.0, rank[name]) for lab, name, y in runners if name in rank}
    else:
        return {}
    first = sorted(set(keys.values()))[:2]
    return {lab: first.index(k) + 1 for lab, k in keys.items() if k in first}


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


WHEEL_AT = 8.0             # yards courus vers la touche par le back avant que le QB lance sa wheel


def ready(b, t: float, early: float) -> bool:
    """Le receveur est-il à sa cassure ? `early` : yards d'avance avec lesquels ce QB sait lancer."""
    if t < b.info.get("release", 0.0):
        return False
    if b.info.get("route") in VERTICAL and b.info.get("quick"):                # pop pass : le ballon part dès que le linebacker est dépassé
        return b.x - b.x0 >= 4.5
    if b.info.get("route") in FAKES and b.wp <= 1:          # la première cassure est une feinte : il attend qu'il soit reparti
        return False
    if "read_at" in b.info:                                  # route à lecture : sa lecture est sa cassure ; une fois la fin choisie, le QB le regarde comme ouvert, sans attendre qu'il arrive au bout
        return True
    if b.info.get("route") == "wheel" and b.group == "RB":                      # il tourne vers l'en-but : le ballon part par-dessus son épaule, avant qu'il soit lancé
        return abs(b.y - b.y0) >= WHEEL_AT - early
    if b.info.get("route") in VERTICAL:
        return b.x - b.x0 >= (SEAM_AT if b.info.get("route") == "seam" else VERTICAL_AT) - early
    if b.info.get("mesh") is not None:                       # mesh : il se lance une fois les deux croiseurs passés l'un derrière l'autre
        way = 1.0 if b.info["mesh"] > b.y0 else -1.0
        return (b.y - b.info["mesh"]) * way >= MESH_PAST - early
    if b.info.get("route") == "drag":                        # il se lance quand il a traversé le trafic du milieu
        return abs(b.y - b.y0) >= DRAG_AT - early
    if b.info.get("route") in ("flat", "swing"):                        # il part vers la touche dès le départ : le ballon le mène, il n'attend pas qu'il y soit
        return abs(b.y - b.y0) >= FLAT_AT - early
    k = break_index(b)
    return b.wp > k or not b.route or b.dist_to(*b.route[k]) < 0.8 + early


# Les deux routes entre lesquelles un seul défenseur doit choisir : le QB le regarde et lance là où il n'est pas.
KEYS = {"smash": ("corner", "hitch"), "double_smash": ("corner", "hitch"), "curl": ("curl", "flat"), "slant": ("slant", "flat"), "glance": ("slant", "flat"),
        "stick": ("stick", "flat"), "flood": ("deep_out", "flat"), "sail": ("out", "flat"), "snag": ("corner", "flat"), "hi_lo": ("curl", "hitch"),
        "drive": ("dig", "drag"), "shallow": ("dig", "drag"), "mesh_dig": ("dig", "drag"), "levels": ("dig", "quick_in"), "dagger": ("dig", "seam"),
        "intermediate": ("dig", "out"), "dig": ("dig", "out"), "post": ("post", "dig"), "mills": ("post", "dig"), "short": ("hitch", "quick_in"),
        "rub_pick": ("slant", "quick_out"), "corner": ("corner", "flat"), "y_cross": ("deep_cross", "seam"), "bang8": ("post", "dig"),
        "pa_post": ("post", "deep_cross"), "pa_boot": ("out", "deep_cross"), "waggle": ("deep_cross", "out"), "pa_leak": ("leak", "post"),
        "pa_te_corner": ("corner", "flat"), "sprint_out": ("corner", "flat"), "rns_go": ("seam_option", "flat"), "pa_sprint": ("corner", "flat"), "spacing": ("stick", "flat")}
# Qui est la clé : le corner (hitch dessous, corner dessus), le défenseur du flat, ou sinon celui du milieu, pris entre les deux routes.
READ_CORNER = {"smash", "double_smash", "corner", "snag", "sprint_out", "pa_sprint", "pa_te_corner"}
READ_FLAT = {"curl", "slant", "glance", "stick", "sail", "flood", "spacing", "hi_lo", "rub_pick", "rns_go"}
KEY_R = 9.0                # le défenseur lu est à moins de cette distance du milieu des deux routes


def key_pair(concept_id: str, bodies, first):
    """Les deux receveurs en conflit, le premier lu d'abord ; None si le jeu n'en a pas (jeu du joueur compris) ou si l'un d'eux bloque."""
    names = KEYS.get(concept_id)
    if not names or first is None:
        return None
    runs = {n: [b for b in bodies if b.state == "route" and b.info.get("route") == n] for n in names}
    mine = first.info.get("route")
    if mine not in names:
        return None
    other = [b for b in runs[names[1] if mine == names[0] else names[0]] if b is not first]
    return (first, min(other, key=lambda b: abs(b.y0 - first.y0))) if other else None
