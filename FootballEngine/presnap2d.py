"""
Phase pré-snap du moteur 2D : la motion se joue sur le terrain avant que le jeu ne commence (même physique que l'action : vitesses et accélérations des joueurs).

    - le joueur en motion suit son chemin (FootballEngine/motions.py) ; mal maîtrisée, la motion démarre en retard et le joueur n'est pas arrivé au snap ;
    - un défenseur en homme sur lui le suit (en retrait, avec un léger retard) ; en zone, les défenseurs se décalent d'un cran vers le côté de la motion ;
    - un DC qui trompe la lecture inverse l'un des deux (un défenseur en homme reste, un corner en zone suit) ;
    - au snap, le joueur garde sa vitesse (il arrive sur sa route ou son bloc en mouvement) ; un « shift » se fige.

Le résultat décrit ce que l'attaque en voit (suivi ou non) : `clue` (0 = zone, 1 = homme) et `man_prob`, l'indice que les audibles liront. Aucun tirage dans le hasard du match :
le tirage de tromperie vient d'une clé déterministe, donc le coup d'œil pré-snap et le jeu donnent la même réponse.
"""
from types import SimpleNamespace
from typing import Dict, List, Optional

from FootballEngine import geometry as G
from FootballEngine import knowledge as KN
from FootballEngine import motions as M
from FootballEngine.sim2d import DT, SCALE_TRACE

FOLLOW_FACTOR = 0.92          # part de sa vitesse maximale à laquelle le défenseur suit
ZONE_SHIFT = 0.22             # décalage de la zone par yard parcouru latéralement par le joueur en motion
ZONE_SHIFT_MAX = 3.5
FOLLOW_LAG_STEPS = 3          # le défenseur réagit 0,3 s après
FRAME_EVERY = 3               # une image pré-snap tous les 0,3 s


def _cast(bodies, m, los: float, ball_y: float):
    """
    Qui joue la motion dans cet alignement : (joueur, partenaire, raison si personne). Le premier joueur de la liste dont la motion laisse une formation légale ;
    en formation miroir les étiquettes de gauche et de droite sont échangées (geometry.formation_flip), donc on essaie aussi les étiquettes miroir.
    """
    by = {b.label: b for b in reversed(bodies) if b.group in ("WR", "TE", "RB")}
    mirror = lambda labels: tuple(G._MIRROR_LABELS.get(x, x) for x in labels)          # noqa: E731
    why = "no player available"
    for movers, partners in ((m.movers, m.partner),) if m.drawn else ((m.movers, m.partner), (mirror(m.movers), mirror(m.partner))):
        for mover in (by[x] for x in movers if x in by):
            for partner in ([by[x] for x in partners if x in by and by[x] is not mover] if m.partner else [None]):
                side = mover.side or (1 if mover.y >= ball_y else -1)
                moved = {id(mover): M.waypoints(m, mover.x, mover.y, los, ball_y, side, (partner.x, partner.y) if partner else None)[-1]}
                if partner:
                    moved[id(partner)] = (mover.x, mover.y)
                final = [SimpleNamespace(x=moved.get(id(b), (b.x, b.y))[0], y=moved.get(id(b), (b.x, b.y))[1], group=b.group) for b in bodies]
                if not G.alignment_problems(final, los, ball_y):
                    return mover, partner, ""
                why = "illegal formation after the motion"
    return None, None, why


def applicable(off_slots, motion_id: str, los: float, ball_y: float):
    """(ok, raison) : le joueur de la motion existe dans cet alignement (`G.offense_alignment`) et l'alignement reste légal une fois qu'il a bougé. Appelé avant le snap par le match."""
    m = M.get(motion_id)
    if m is None:
        return False, "unknown motion"
    mover, _, why = _cast(list(off_slots), m, los, ball_y)
    return mover is not None, why


SHIFT_FACTOR = 0.55          # part de sa vitesse maximale : on change de place en trottant
SHIFT_MAX_T = 6.0            # au-delà, le ballon part (les joueurs y sont)
READ_BASE, READ_AWARE = 0.45, 0.012       # secondes avant qu'un défenseur ne bouge à son tour, puis par point d'awareness sous 85
READ_KNOWN = 0.02            # ... et par point de maîtrise de l'appel sous 70 : une défense qui connaît mal son jeu cherche ses places
ADJUST_FACTOR = 0.75
BEHIND = -2.8                # profondeur à laquelle on passe derrière la ligne : devant un QB en shotgun, derrière un QB sous le center


def shift_path(start, end, qb_dx: float) -> list:
    """Trajet d'un shift, relatif au ballon : tout droit, ou par derrière la ligne quand le chemin passe sur un lineman ou sur le QB. Retourne les points, arrivée comprise."""
    blocked = [(-0.5 if lab == "C" else -0.8, y) for lab, y in zip(G.OL_LABELS, G.OL_Y)] + [(qb_dx, 0.0)]
    n = max(2, int(max(abs(end[0] - start[0]), abs(end[1] - start[1])) * 2))
    line = [(start[0] + (end[0] - start[0]) * k / n, start[1] + (end[1] - start[1]) * k / n) for k in range(1, n)]
    if all((x - a) ** 2 + (y - b) ** 2 >= 0.81 for x, y in line for a, b in blocked):
        return [tuple(end)]
    edge = max(abs(y) for y in G.OL_Y) + 1.0
    side = lambda y: max(-edge, min(edge, y))      # noqa: E731
    pts = [(BEHIND, side(start[1])), (BEHIND, side(end[1])), tuple(end)]
    return [p for i, p in enumerate(pts) if i == 2 or start[0] > BEHIND or i == 1]


def shift(w, start: Dict[str, tuple], def_start, then_motion: bool = False, known: float = 70.0) -> None:
    """
    Shift : l'attaque part de `start` ({étiquette: (x, y)}), rejoint l'alignement déjà posé sur `w`, et se fige une seconde. La défense, alignée d'abord sur ce qu'elle voyait
    (`def_start` : ses places face au premier alignement), se remet en place à son tour. Un défenseur lent à lire ou qui a loin à aller peut ne pas être arrivé au snap : c'est le seul
    effet, aucun bonus. Aucun tirage. `known` : maîtrise moyenne de l'appel par la défense. `then_motion` : une motion suit, elle laisse à la défense le temps de finir.
    """
    goal = {id(b): (b.x, b.y) for b in w.bodies}
    first = {id(s.player): (s.x, s.y) for s in def_start}
    movers = [b for b in w.off if b.label in start]
    wait, legs = {}, {}
    qb = next((b for b in w.off if b.group == "QB"), None)
    for b in movers:
        there, here = goal[id(b)], start[b.label]
        rel = shift_path((here[0] - w.los, here[1] - w.ball_y), (there[0] - w.los, there[1] - w.ball_y), (qb.x - w.los) if qb else -5.0)
        legs[id(b)] = [(w.los + x, w.ball_y + y) for x, y in rel[:-1]] + [there]
        b.place(*start[b.label])
    for d in w.dfn:
        at = first.get(id(d.p))
        if at is not None:
            d.place(*at)
            wait[id(d)] = max(0.2, READ_BASE + READ_AWARE * (85.0 - d.attr("awareness")) + READ_KNOWN * (70.0 - known))
    for b in w.bodies:                                             # `place` donne une vitesse : ils partent arrêtés
        b.vx = b.vy = 0.0
    rows, i, hold = [], 0, None

    def snapshot():
        rows.append([int(round(v * SCALE_TRACE)) for b in w.bodies for v in (b.x, b.y)])

    snapshot()
    while hold is None or i * DT < hold + M.HOLD_T:
        for b in movers:
            if hold is not None or b.dist_to(*goal[id(b)]) < 0.25:
                b.place(*goal[id(b)])
                b.vx = b.vy = 0.0
            else:
                way = legs[id(b)]
                while len(way) > 1 and b.dist_to(*way[0]) < 0.7:
                    way.pop(0)
                b.steer(*way[0], factor=SHIFT_FACTOR, arrive=len(way) == 1)
        for d in w.dfn:
            if i * DT >= wait.get(id(d), 0.0) and d.dist_to(*goal[id(d)]) > 0.2:
                d.steer(*goal[id(d)], factor=ADJUST_FACTOR, arrive=True)
        i += 1
        if i % FRAME_EVERY == 0:
            snapshot()
        if hold is None and (i * DT >= SHIFT_MAX_T or all(b.dist_to(*goal[id(b)]) < 0.25 for b in movers)):
            hold = i * DT
    for b in w.bodies:
        if b.team == "O" or then_motion or b.dist_to(*goal[id(b)]) < 0.3:
            b.place(*goal[id(b)])
        b.vx = b.vy = 0.0
        b.x0, b.y0, b.px, b.py = b.x, b.y, b.x, b.y
    snapshot()
    w.rec.presnap = rows


def apply(w, motion_id: str, dc_quality: float = 60.0, key: str = "") -> dict:
    """Joue la motion sur `w` (monde déjà aligné, avant toute route) ; retourne la description de ce qui s'est passé (`applied` faux : rien n'a bougé)."""
    info = {"id": motion_id, "applied": False}
    m = M.get(motion_id)
    if m is None:
        info["reason"] = "unknown motion"
        return info
    mover, partner, why = _cast(w.off, m, w.los, w.ball_y)
    if mover is None:
        info["reason"] = why
        return info
    side = mover.side or (1 if mover.y >= w.ball_y else -1)
    pts = M.waypoints(m, mover.x0, mover.y0, w.los, w.ball_y, side, (partner.x0, partner.y0) if partner else None)
    ppts = [(mover.x0, mover.y0)] if partner else []
    end = pts[-1]

    length = M.path_length(pts, mover.x0, mover.y0)
    total = M.duration(m, length)
    steps = max(1, int(round(total / DT)))
    hold_steps = int(round(M.HOLD_T / DT)) if m.kind == "shift" else 0
    mastery = KN.mastery_of(mover.p, M.mastery_key(m.id)) if mover.p is not None else 60.0
    late = M.late_start(mastery)
    dis = M.disguised(key, dc_quality)
    dx_total = end[1] - mover.y0
    sgn = 1.0 if dx_total >= 0 else -1.0

    # défenseurs : qui suit, qui se décale
    targets = {id(mover.p), id(partner.p) if partner else None}
    followers = {}
    for d in w.dfn:
        job = d.job
        if job is not None and job.kind == "man" and id(job.target) in targets:
            if not dis:
                followers[d] = mover if id(job.target) == id(mover.p) else partner
    if dis:
        zone_corners = [d for d in w.dfn if d.group == "CB" and d.job is not None and d.job.kind in ("zone", "deep_free")]
        if zone_corners:
            c = min(zone_corners, key=lambda d: abs(d.y0 - mover.y0))
            followers[c] = mover
    movers = [(mover, pts, 0.0)]
    if partner:
        movers.append((partner, ppts, 0.0))
    wp = {id(b): 0 for b, _, _ in movers}
    trail: List[tuple] = []
    rows: List[List[int]] = []

    def snapshot():
        row = []
        for b in w.bodies:
            row.append(int(round(b.x * SCALE_TRACE)))
            row.append(int(round(b.y * SCALE_TRACE)))
        rows.append(row)

    snapshot()
    for i in range(steps):
        t = i * DT
        moving = i < steps - hold_steps
        trail.append((mover.x, mover.y))
        for b, path, _ in movers:
            if t < late:
                b.hold(0.3)
                continue
            if not moving:
                tx, ty = path[-1]
                b.steer(tx, ty, factor=m.speed, arrive=True)
                continue
            k = wp[id(b)]
            if k < len(path):
                tx, ty = path[k]
                if b.dist_to(tx, ty) < 0.5:
                    wp[id(b)] = k + 1
                    k += 1
                    if k < len(path):
                        tx, ty = path[k]
                b.steer(tx, ty, factor=m.speed, arrive=(m.kind == "shift" and k >= len(path) - 1))
            else:                                                   # fin du chemin : une motion garde sa vitesse jusqu'au snap, un shift s'arrête
                if m.kind == "shift":
                    b.steer(*path[-1], factor=m.speed, arrive=True)
                else:
                    ux, uy = (b.vx / b.speed, b.vy / b.speed) if b.speed > 0.3 else (0.0, sgn)
                    b.steer(b.x + ux * 3.0, b.y + uy * 3.0, factor=m.speed, arrive=False)
        lag = trail[max(0, len(trail) - 1 - FOLLOW_LAG_STEPS)]
        shift_y = max(-ZONE_SHIFT_MAX, min(ZONE_SHIFT_MAX, ZONE_SHIFT * (mover.y - mover.y0)))
        for d in w.dfn:
            tgt = followers.get(d)
            if tgt is not None:
                depth = max(1.0, min(9.0, d.x0 - tgt.x0))
                px, py = (lag if tgt is mover else (tgt.x, tgt.y))
                d.steer(max(px, w.los - 0.5) + depth, py, factor=FOLLOW_FACTOR, arrive=False)
            elif d.job is not None and d.group in ("CB", "S", "LB") and (d.job.kind in ("zone", "deep_free") or id(d.job.target) in targets):
                d.steer(d.x0, max(1.0, min(G.FIELD_W - 1.0, d.y0 + shift_y)), factor=0.5, arrive=True)
        if i % FRAME_EVERY == FRAME_EVERY - 1:
            snapshot()
    snapshot()
    if m.kind == "shift":
        for b in w.bodies:
            if b in (mover, partner) or b in followers or (b.group in ("CB", "S", "LB") and b.team == "D"):
                b.vx = b.vy = 0.0

    # lecture : combien de défenseurs ont réellement accompagné le mouvement ?
    ratio = 0.0
    if abs(dx_total) >= 2.0:
        for d in w.dfn:
            if d.group in ("CB", "S", "LB"):
                ratio = max(ratio, max(0.0, min(1.0, (d.y - d.y0) * sgn / abs(dx_total))))
    clue = 0.5 if abs(dx_total) < 2.0 else max(0.0, min(1.0, (ratio - 0.25) / 0.55))
    for b in (mover, partner):
        if b is not None:
            b.x0, b.y0 = b.x, b.y
            b.side = 1 if b.y >= w.ball_y else -1
            b.px, b.py = b.x, b.y
    for d in w.dfn:
        d.x0, d.y0 = d.x, d.y
        d.px, d.py = d.x, d.y
    mover.info["motion"] = m.id
    before = getattr(w.rec, "presnap", None) or []                 # un shift vient d'être joué : la motion le suit
    w.rec.presnap = before + rows[1:] if before else rows
    info.update({"applied": True, "mover": mover.label, "mover_id": mover.p.id if mover.p is not None else None, "partner": partner.label if partner else None, "kind": m.kind,
                 "late": round(late, 2), "mastery": round(mastery, 1), "follow_ratio": round(ratio, 2), "clue": round(clue, 3), "reveal": m.reveal,
                 "man_prob": round(0.5 + (clue - 0.5) * m.reveal, 3), "disguised": dis, "end": (round(mover.x, 2), round(mover.y, 2)), "speed": round(mover.speed, 2)})
    return info
