"""
Règle numéro un d'un jeu de passe : deux joueurs ne vont pas au même endroit. Les tracés du livre sont écrits par étiquette (X, Z, SL, Y...) ; en bunch,
en trips ou avec deux backs, l'alignement peut envoyer deux receveurs au même point. On rejoue les tracés à vitesse constante et on décale celui qui est lu
en dernier : plus haut ou plus bas (les croiseurs d'un mesh passent l'un au-dessus de l'autre), puis plus large ou plus serré, et en dernier recours de
l'autre côté. Rien n'est tiré au hasard. Les tracés dessinés par le joueur ne sont jamais touchés.
"""
import math

from FootballEngine.sim2d import FIELD_W

SPEED, ACCEL = 7.5, 0.55          # yards par seconde en pointe et temps de mise en route (ajustés sur les traces)
BACKS_FROM = 1.3                  # deux backs partent l'un derrière l'autre : on les juge une fois sortis
ROOM = 2.0                        # écart voulu (yards) entre deux receveurs au même instant
END_ROOM = 3.0                    # ... et entre deux points où l'on se pose
FROM, TO, STEP = 0.6, 3.6, 0.1    # avant FROM ils sortent encore de leur alignement (bunch : serrés par construction)
MESH_CONCEPTS = ("mesh", "mesh_wheel", "mesh_dig")
VARIANTS = ([(0.0, 0.0)]
            + [(dx, 0.0) for dx in (2.0, -2.0, 3.5)]
            + [(0.0, dy) for dy in (3.0, -3.0, 5.0, -5.0, 7.0, -7.0)]
            + [(dx, dy) for dx in (2.5, -2.5, 4.0) for dy in (3.0, -3.0, 5.0, -5.0)])


def _positions(start, pts, settle, release):
    """Position à chaque pas de temps : sur le tracé, puis posé au bout ou lancé dans la dernière direction."""
    line = [start] + list(pts)
    legs = [(a, b, math.dist(a, b)) for a, b in zip(line, line[1:])]
    out = []
    for k in range(int(round(TO / STEP)) + 1):
        left = max(0.0, k * STEP - release) * SPEED
        at = None
        for a, b, d in legs:
            if left <= d:
                f = left / d if d else 0.0
                at = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
                break
            left -= d
        if at is None:
            a, b, d = legs[-1]
            if settle or not d:
                at = b
            else:
                at = (b[0] + (b[0] - a[0]) / d * left, min(FIELD_W - 1.0, max(1.0, b[1] + (b[1] - a[1]) / d * left)))
        out.append(at)
    return out


def _gap(a, b, since: float = FROM) -> float:
    """Marge entre deux trajectoires (>= 0 : personne ne se marche dessus)."""
    worst = min(math.dist(a[k], b[k]) - ROOM for k in range(int(round(since / STEP)), len(a)))
    return min(worst, math.dist(a[-1], b[-1]) - END_ROOM)


def _moved(start, pts, dx, dy):
    """Tracé décalé : le premier yard (la sortie de l'alignement) ne bouge pas."""
    return [(x + dx if x - start[0] > 1.0 else x, min(FIELD_W - 1.0, max(1.0, y + dy))) for x, y in pts]


def _mirrored(start, pts):
    return [(x, min(FIELD_W - 1.0, max(1.0, 2 * start[1] - y))) for x, y in pts]


def space(runners):
    """
    runners : [{"start": (x, y), "pts": [...], "settle": bool, "release": s, "back": bool}], du premier lu au dernier. Modifie "pts" sur place.
    """
    placed = []
    for r in runners:
        if not r["pts"]:
            continue
        best = None
        shapes = [r["pts"]] + ([_mirrored(r["start"], r["pts"])] if r["back"] else [])      # un back peut sortir de l'autre côté
        for mirrored, shape in enumerate(shapes):
            for dx, dy in VARIANTS:
                pts = _moved(r["start"], shape, dx, dy) if (dx or dy) else shape
                path = _positions(r["start"], list(r.get("via", ())) + pts, r["settle"], r["release"])
                gap = min((_gap(path, other, BACKS_FROM if r["back"] and back else FROM) for other, back, mesh in placed if not (mesh and r.get("mesh"))), default=0.0)
                if r.get("mesh") and (dx or dy):                                # le croisement est réglé : ce sont les autres qui s'écartent
                    continue
                score = (min(gap, 0.0), -(abs(dx) + abs(dy) + 6.0 * mirrored))     # d'abord personne au même endroit, puis le moins de retouche
                if best is None or score > best[0]:
                    best = (score, pts, path)
        r["pts"] = best[1]
        placed.append((best[2], r["back"], bool(r.get("mesh"))))
    return runners


MESH_DEPTH, MESH_GAP = 5.5, 1.0           # profondeur du croisement (depuis le départ du receveur) et écart entre les deux croiseurs : ils se frôlent


def _mesh(runners, ball_y: float):
    """Mesh : les deux croiseurs venus des deux côtés se frôlent au milieu, à la même hauteur ; en individuelle, leurs défenseurs se gênent."""
    pair = [r for r in runners if not r["back"] and r["route"] == "drag" and r["pts"]]
    if len(pair) != 2 or (pair[0]["start"][1] - ball_y) * (pair[1]["start"][1] - ball_y) >= 0:
        return
    mid = (pair[0]["start"][1] + pair[1]["start"][1]) / 2
    for k, r in enumerate(sorted(pair, key=lambda r: abs(r["start"][1] - ball_y))):          # le plus à l'intérieur (le tight end) passe dessus
        x0, y0 = r["start"]
        way, deep = 1.0 if mid > y0 else -1.0, MESH_DEPTH + (MESH_GAP if k == 0 else 0.0)
        r["pts"] = [(x0 + 0.3 * deep, y0 + 0.7 * way), (x0 + deep, mid - 1.0 * way), (x0 + deep, mid + 4.0 * way), (x0 + deep + 1.0, min(FIELD_W - 1.0, max(1.0, mid + 26.0 * way)))]
        r["mesh"] = mid


def adjust(runners, ball_y: float, play_action: bool, mesh: bool = False):
    """
    La règle complète, pour le match comme pour le schéma du playbook. runners : ceux de `space`, avec en plus "route" (nom du tracé).
    En play action le croiseur passe au-dessus du back qui sort, et le back avale quelques yards vers la ligne avant son tracé.
    """
    if mesh:
        _mesh(runners, ball_y)
    drags = [r["pts"][-1][1] - ball_y for r in runners if not r["back"] and r["route"] == "drag" and r["pts"]]
    for r in runners:
        x0 = r["start"][0]
        if r["back"] and r["route"] == "flat" and drags and all((r["pts"][-1][1] - ball_y) * d > 0 for d in drags):
            r["pts"] = [(x, min(FIELD_W - 1.0, max(1.0, 2 * ball_y - y))) for x, y in r["pts"]]       # un croiseur arrive dans ce flat : le back sort de l'autre côté
        if play_action:
            if r["back"]:
                r["via"], r["release"] = [(x0 + 3.5, r["start"][1])], 0.0
            elif r["route"] == "drag":
                r["pts"] = [(x + 3.0 if x - x0 > 1.0 else x, y) for x, y in r["pts"]]
    return space(runners)


def one_crosser_per_side(routes: dict, spots) -> dict:
    """Mesh : deux croiseurs, un de chaque côté. Le troisième joueur qui recevrait le même tracé s'arrête au milieu (stick)."""
    routes = dict(routes)
    seen = set()
    for label, y, ball_y in sorted(spots, key=lambda s: abs(s[1] - s[2])):      # le plus intérieur de chaque côté croise
        if routes.get(label) == "drag":
            side = y >= ball_y
            if side in seen:
                routes[label] = "stick"
            seen.add(side)
    return routes
