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


def _find(w, labels, groups=("WR", "TE", "RB")):
    for lab in labels:
        for b in w.off:
            if b.label == lab and b.group in groups:
                return b
    return None


def _problems(w, moved: Dict[object, tuple]):
    """Infractions d'alignement une fois les joueurs déplacés à leur position finale (joueur en motion compté en retrait)."""
    slots = [SimpleNamespace(x=moved.get(b, (b.x, b.y))[0], y=moved.get(b, (b.x, b.y))[1], group=b.group) for b in w.off]
    return G.alignment_problems(slots, w.los, w.ball_y)


def applicable(off_slots, motion_id: str, los: float, ball_y: float):
    """(ok, raison) : le joueur de la motion existe dans cet alignement (`G.offense_alignment`) et l'alignement reste légal une fois qu'il a bougé. Appelé avant le snap par le match."""
    m = M.MOTIONS.get(motion_id)
    if m is None:
        return False, "unknown motion"

    def find(labels):
        for lab in labels:
            for sl in off_slots:
                if sl.label == lab and sl.group in ("WR", "TE", "RB"):
                    return sl
        return None
    mover = find(m.movers)
    partner = find(m.partner) if m.partner else None
    if mover is None or (m.partner and (partner is None or partner is mover)):
        return False, "no player available"
    side = mover.side or (1 if mover.y >= ball_y else -1)
    end = M.waypoints(m, mover.x, mover.y, los, ball_y, side, (partner.x, partner.y) if partner else None)[-1]
    moved = {id(mover): end}
    if partner:
        moved[id(partner)] = (mover.x, mover.y)
    final = [SimpleNamespace(x=moved.get(id(sl), (sl.x, sl.y))[0], y=moved.get(id(sl), (sl.x, sl.y))[1], group=sl.group) for sl in off_slots]
    bad = G.alignment_problems(final, los, ball_y)
    return (not bad), ("; ".join(bad) if bad else "")


def apply(w, motion_id: str, dc_quality: float = 60.0, key: str = "") -> dict:
    """Joue la motion sur `w` (monde déjà aligné, avant toute route) ; retourne la description de ce qui s'est passé (`applied` faux : rien n'a bougé)."""
    info = {"id": motion_id, "applied": False}
    m = M.MOTIONS.get(motion_id)
    if m is None:
        info["reason"] = "unknown motion"
        return info
    mover = _find(w, m.movers)
    partner = _find(w, m.partner) if m.partner else None
    if mover is None or (m.partner and (partner is None or partner is mover)):
        info["reason"] = "no player available"
        return info
    side = mover.side or (1 if mover.y >= w.ball_y else -1)
    pts = M.waypoints(m, mover.x0, mover.y0, w.los, w.ball_y, side, (partner.x0, partner.y0) if partner else None)
    ppts = [(mover.x0, mover.y0)] if partner else []
    end = pts[-1]
    moved = {mover: end}
    if partner:
        moved[partner] = ppts[-1]
    if _problems(w, moved):
        info["reason"] = "illegal formation after the motion"
        return info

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
    w.rec.presnap = rows
    info.update({"applied": True, "mover": mover.label, "mover_id": mover.p.id if mover.p is not None else None, "partner": partner.label if partner else None, "kind": m.kind,
                 "late": round(late, 2), "mastery": round(mastery, 1), "follow_ratio": round(ratio, 2), "clue": round(clue, 3), "reveal": m.reveal,
                 "man_prob": round(0.5 + (clue - 0.5) * m.reveal, 3), "disguised": dis, "end": (round(mover.x, 2), round(mover.y, 2)), "speed": round(mover.speed, 2)})
    return info
