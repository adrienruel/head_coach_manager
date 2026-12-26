"""
Retours de coups de pied (kickoff, punt) joués dans l'espace : moteur 2D, phase 2D-C 5.

Repère de l'équipe qui reçoit : elle court vers x = 100 (en-but adverse). Le ballon vole jusqu'au point de réception pendant le temps de
vol ; l'équipe qui couvre sprinte dans ses couloirs, l'équipe qui reçoit recule pour former un mur et bloque (mêmes duels que les courses) ;
au dégagement, le retourneur demande un arrêt de volée (fair catch) si un couvreur est déjà sur lui. Ensuite le retour réutilise la course
en terrain ouvert, la poursuite et les plaquages du moteur 2D (plays2d._carry).

Le moteur abstrait garde ses tirages ; seule une partie jouée avec engine="2d" passe ici (FootballEngine/game.py : _kickoff, _punt).
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import List, Optional

from FootballEngine import geometry as G
from FootballEngine import plays2d as P
from FootballEngine import punt_calls as PC
from FootballEngine import resolve as R
from FootballEngine import special_teams as ST_
from FootballEngine.geometry import Slot
from FootballEngine.sim2d import DT


ENABLED = True                    # False : retours tirés au sort comme dans le moteur abstrait (comparaisons de calibrage)


class ST:
    KO_HANG = 3.2                 # temps de vol d'un kickoff (s), +0,01 s par point de kick_power au-dessus de 80
    KO_LAND = (9.5, 4.0)          # point de réception d'un kickoff retourné (moyenne, écart-type ; yards depuis l'en-but)
    PUNT_HANG = 3.9               # temps de vol d'un dégagement de 40 yards (s), +0,045 s par yard en plus
    PUNT_OP = 1.25                # snap + frappe du punter (s) : la couverture part avant que le ballon vole
    FAIR_CATCH_R = 4.0            # un couvreur à moins de 4 yards à la réception : arrêt de volée
    COVER_LANE = 0.38             # les couvreurs gardent leur couloir (part de l'écart latéral conservée) jusqu'à 12 yards du ballon
    WALL_DEPTH = (18.0, 26.0)     # profondeur du mur de bloqueurs devant le retourneur (yards)
    CTX = 0.0                     # points de contexte du retour de kickoff (duels, plaquages), en plus du coordinateur des équipes spéciales
    CTX_PUNT = 3.0                # ... et du retour de dégagement
    SAFETY_DEPTH = 14.0           # les safeties de la couverture visent 14 yards devant le point de réception
    # kickoff « dynamique » (NFL depuis 2024) : la couverture s'aligne à la ligne des 40 de l'équipe qui reçoit, le mur de bloqueurs entre ses 30 et 35 ;
    # personne ne bouge (sauf le kicker et le retourneur) avant que le ballon soit attrapé ou touche le sol
    DYNAMIC = True
    DYN_COVER_X, DYN_SETUP_X = 41.0, (30.0, 35.0)
    MAX_T = 14.0


@dataclass
class ReturnResult:
    kind: str                     # kickoff / punt
    returner: object = None
    tackler: object = None
    catch_x: float = 0.0
    end_x: float = 0.0            # où le retour s'arrête (repère de l'équipe qui reçoit)
    end_y: float = G.MID
    yards: int = 0
    fair_catch: bool = False
    touchdown: bool = False
    out_of_bounds: bool = False
    flags: List[str] = field(default_factory=list)
    trace: Optional[dict] = None
    fumble: object = None         # ballon perdu au plaquage (resolve.Fumble, repère de l'équipe qui reçoit) : la couverture l'a


# ----------------------------------------------------------------------------- qui joue les équipes spéciales
ST_POOL = (("LB", 1, 6), ("S", 1, 5), ("CB", 2, 6), ("TE", 1, 4), ("RB", 1, 4), ("WR", 3, 7), ("DL", 4, 8), ("FB", 0, 2))


def _pool(team, exclude=()):
    """Remplaçants d'abord (les titulaires du jeu de passe et de course restent au repos), puis les autres si l'effectif est court."""
    out, seen = [], {id(p) for p in exclude}
    for pos, a, b in ST_POOL:
        for p in team.players.get(pos, [])[a:b]:
            if id(p) not in seen and not getattr(p, "out", False):
                out.append(p)
                seen.add(id(p))
    for pos in ("LB", "S", "CB", "TE", "RB", "WR", "DL"):
        for p in team.players.get(pos, []):
            if id(p) not in seen and not getattr(p, "out", False):
                out.append(p)
                seen.add(id(p))
    return out


def returner_of(team, kind: str):
    """Retourneur : le plus rapide et le plus insaisissable parmi les remplaçants des postes offensifs et les CB."""
    cands = team.players.get("RB", [])[1:3] + team.players.get("WR", [])[2:5] + team.players.get("CB", [])[2:4]
    cands = [p for p in cands if not getattr(p, "out", False)] or team.players.get("WR", [])[:1] or team.players.get("RB", [])[:1]
    if not cands:
        return None
    w = {"speed": .45, "agility": .35, "carrying": .1, "vision": .1} if kind == "kickoff" else \
        {"speed": .3, "agility": .35, "catching": .2, "vision": .15}
    return max(cands, key=lambda p: p.mix(**w))


def _group(p) -> str:
    return {"FB": "RB"}.get(p.position, p.position)


# ----------------------------------------------------------------------------- un retour
def _stand_in(trace, team, kick_x: float, kind: str):
    """
    Trace seulement : une équipe sans kicker (ou sans punter) dans l'effectif botte quand même ; on montre un remplaçant à la frappe au lieu d'un ballon qui part
    tout seul. Il n'a pas joué l'action (la simulation l'ignore) : il botte, avance un peu et s'arrête.
    """
    on = {p["id"] for p in trace["players"]}
    order = (("P",) if kind != "punt" else ("K",)) + ("QB", "S", "WR", "CB")
    p = next((x for pos in order for x in reversed(team.players.get(pos, [])) if x.id not in on and not getattr(x, "out", False)), None)
    if p is None:
        return
    trace["players"].append({"id": p.id, "name": p.name, "team": "D", "label": "P" if kind == "punt" else "K", "group": "K"})
    x0 = kick_x + (14.0 if kind == "punt" else 5.0)
    for i, f in enumerate(trace["frames"]):
        f.extend((int(round((x0 - min(11.0, 4.5 * i * trace["dt"])) * trace["scale"])), int(round(G.MID * trace["scale"]))))
    for m in trace["marks"]:
        if m["type"] == "kick":
            m["player"] = p.id


def return_2d(ret_team, cov_team, kind: str, kick_x: float, land_x: float, land_y: float, hang: float, rng, ctx: float = 0.0,
              record: bool = True, kicker=None, shown=None, calls=("balanced", "balanced"), away: bool = False) -> ReturnResult:
    """
    calls : appels d'un punt (équipe qui dégage, équipe qui reçoit), voir FootballEngine/punt_calls.py.
    away : le retourneur laisse filer le ballon (punt près de son en-but) : il attend plus haut et s'en écarte.
    shown : (fin, point) quand le résultat est déjà connu et qu'on ne fait que le montrer (FootballEngine/scenes2d.py).
    Choisit les 11 joueurs de chaque camp d'après le depth chart des équipes spéciales (FootballEngine/special_teams.py : KR / PR pour le retour,
    KO / PUNT pour la couverture) ; la connaissance de la phase donne ou retire des points d'attributs pendant tout le retour.
    """
    ret_phase, cov_phase = ("KR", "KO") if kind == "kickoff" else ("PR", "PUNT")
    ret_unit = [p for n, p in ST_.unit(ret_team, ret_phase)]
    cov_unit = [p for n, p in ST_.unit(cov_team, cov_phase) if p.position not in ("K", "P", "LS") and (kind == "kickoff" or p.position not in ("OL", "DL"))]       # punt : les protecteurs restent à la ligne
    returners = [p for n, p in ST_.unit(ret_team, ret_phase) if n.startswith("R")]
    ret = returners[0] if returners else returner_of(ret_team, kind)
    blockers = [p for p in ret_unit if p is not ret and p not in returners[1:2]][:10]
    cover = (cov_unit + [p for p in _pool(cov_team) if p not in cov_unit])[:10]
    if kind == "punt":                                              # le long snapper est au milieu de la ligne : il prend la place du dernier couvreur
        snapper = next((p for n, p in ST_.unit(cov_team, "PUNT") if n == "LS"), None)
        if snapper is not None:
            others = [p for p in cover if p is not snapper][:9]
            cover = others[:5] + [snapper] + others[5:]
    second = returners[1] if kind == "kickoff" and len(returners) > 1 else None      # le deuxième retourneur : au fond avec le premier, il devient son premier bloqueur
    if second is not None:
        blockers = [p for p in blockers if p is not second][:9]
    blockers = blockers + [p for p in _pool(ret_team, (ret, second)) if p not in blockers][:max(0, (9 if second is not None else 10) - len(blockers))] + ([second] if second is not None else [])
    phases = {id(p): ret_phase for p in blockers + [ret]}
    phases.update({id(p): cov_phase for p in cover})
    for p in blockers + cover + [ret]:
        if p is not None:
            p.play_adj = ST_.exec_points(ST_.st_mastery(p, phases[id(p)]))
    try:
        res = _return_2d(ret_team, cov_team, kind, kick_x, land_x, land_y, hang, rng, ctx, record, kicker, ret, blockers, cover, shown, calls, away)
        if kicker is None and res.trace:
            _stand_in(res.trace, cov_team, kick_x, kind)
        return res
    finally:
        for p in blockers + cover + [ret]:
            if p is not None:
                p.play_adj = 0.0


def _return_2d(ret_team, cov_team, kind: str, kick_x: float, land_x: float, land_y: float, hang: float, rng, ctx, record, kicker,
               ret, blockers, cover, shown=None, calls=("balanced", "balanced"), away: bool = False) -> ReturnResult:
    """
    kick_x : ligne de départ de la couverture (kickoff : x = 65, la ligne des 35 adverse ; punt : la ligne de mêlée), land_x / land_y :
    point de réception, hang : temps de vol du ballon. ctx > 0 favorise le retour (coordinateurs des équipes spéciales).
    """
    ctx = ctx + (ST.CTX_PUNT + PC.CTX[calls[1]] if kind == "punt" else ST.CTX)
    punt = kind == "punt"
    # --- alignements
    off_slots = [Slot(ret, "KR" if not punt else "PR", "RB", land_x - (3.0 if not punt else 0.0) if not away else max(10.0, land_x + 1.0), G.clamp(land_y, 4.0, G.FIELD_W - 4.0))]
    inside = 1.0 if land_y < G.MID else -1.0                         # du ballon vers le milieu du terrain
    if punt:                                                       # ligne qui gêne la frappe, deux « jammers » sur les gunners
        n_front, n_jam = PC.UNITS[calls[1]]
        front, jam, back = blockers[:n_front], blockers[n_front:n_front + n_jam], blockers[n_front + n_jam:]
        for i, p in enumerate(front):
            off_slots.append(Slot(p, "L", _group(p), kick_x - 1.0, G.MID + (i - (len(front) - 1) / 2) * (2.2 if n_front <= 6 else 1.9)))
        for p, y in zip(jam, (4.5, G.FIELD_W - 4.5, 6.4, G.FIELD_W - 6.4)):
            off_slots.append(Slot(p, "J", _group(p), kick_x - 1.0, y))
        for i, p in enumerate(back):
            off_slots.append(Slot(p, "B", _group(p), land_x + 14.0, land_y + (i - 0.5) * 6.0))
    elif ST.DYNAMIC:                                               # kickoff dynamique : 9 bloqueurs dans la zone d'alignement, les autres près du retourneur
        for i, p in enumerate(blockers):
            if i < 9:
                x, y = rng.uniform(*ST.DYN_SETUP_X), 6.0 + i * (G.FIELD_W - 12.0) / 8
            else:
                x, y = land_x + 1.0, land_y + (-13.0 if land_y > G.MID else 13.0)
            off_slots.append(Slot(p, "B" if i < 9 else "R2", _group(p), x, y))
    else:                                                          # front line, deuxième rideau, deux bloqueurs près du retourneur
        for i, p in enumerate(blockers):
            if i < 5:
                x, y = kick_x - 11.0, 6.0 + i * (G.FIELD_W - 12.0) / 4
            elif i < 8:
                x, y = land_x + 22.0, G.MID + (i - 6) * 9.0
            else:
                x, y = land_x + 10.0, G.MID + (i - 8.5) * 8.0
            off_slots.append(Slot(p, "B", _group(p), x, y))
    def_slots = []
    n = len(cover)
    safeties = {n // 2 - 2, n // 2 + 1} if not punt else {n - 1}        # couvreurs qui restent en retrait (anti-touchdown)
    for i, p in enumerate(cover):
        if punt and i < 2:                                          # gunners, alignés large
            x, y = kick_x + 0.5, 4.5 if i == 0 else G.FIELD_W - 4.5
        elif punt:
            x, y = kick_x + 1.0, G.MID + (i - 5) * 1.9                 # de 2 à 8, le snapper (5) devant le ballon ; le dernier protège le punter, derrière la ligne
            if i == n - 1:
                x, y = kick_x + 6.0, G.MID + 1.7
        elif ST.DYNAMIC:
            x, y = ST.DYN_COVER_X, 4.0 + i * (G.FIELD_W - 8.0) / max(1, n - 1)
        else:
            x, y = kick_x + 1.0, 4.0 + i * (G.FIELD_W - 8.0) / max(1, n - 1)
        label = "LS" if punt and i == 5 else "G" if punt and i < 2 else "S" if i in safeties else "C"
        def_slots.append(Slot(p, label, _group(p), x, y))
    if kicker is not None:                                          # kicker / punter : dernier rempart
        def_slots.append(Slot(kicker, "K" if not punt else "P", "K", kick_x + (5.0 if not punt else 14.0), G.MID))
    w = P.World(rng, kick_x, G.MID, off_slots, def_slots, {}, record)
    w.st = True
    c = w.off[0]
    c.info["returner"] = True
    res = ReturnResult(kind, returner=ret, catch_x=land_x)
    for b in w.off[1:]:
        b.state = "block"
    for d in w.dfn:
        d.state = "cover"
        d.info["lane"] = d.y0 - G.MID
    # --- le ballon vole ; la couverture descend, le mur se forme
    t_kick = ST.PUNT_OP if punt else 0.0
    t_land = t_kick + hang
    kx = kick_x + (14.0 if punt else 0.0)
    w.flight = (kx, G.MID, land_x, land_y, t_kick, t_land)
    if punt:
        for o in w.off[1:]:
            if o.label == "J":                                      # les jammers retiennent les gunners au départ
                g = min((d for d in w.dfn if d.label == "G"), key=lambda d: d.dist(o))
                w.engage(o, g, P.st_block_value(o) - P.st_shed_value(g), "run")
    release, rushing = PC.RELEASE[calls[0]], punt and calls[1] == "block"
    wall_x = land_x + rng.uniform(*ST.WALL_DEPTH)
    # chaque bloqueur prend un couvreur (couloir contre couloir) : il recule jusqu'au mur puis l'attaque quand il arrive
    blk = sorted((o for o in w.off[1:] if o.pair is None and o.label != "R2"), key=lambda o: o.y)
    lead = next((o for o in w.off[1:] if o.label == "R2"), None)
    if lead is not None:
        lead.info["escort"] = True
    cov = sorted((d for d in w.dfn if d.pair is None and d.label not in ("K", "P")), key=lambda d: d.y)
    for o, d in zip(blk, cov):
        o.info["target"] = d
        if not punt and ST.DYNAMIC:
            o.info["lane_block"] = True
    if not punt:
        w.mark("kick", player=kicker.id if kicker is not None else None)
    w.frame()
    frozen = ST.DYNAMIC and not punt                               # kickoff dynamique : les deux équipes attendent la réception
    while w.t < t_land - 1e-9:
        w.t += DT
        if punt and w.t - DT / 2 - 1e-9 <= t_kick < w.t + DT / 2 - 1e-9:
            w.mark("kick", player=kicker.id if kicker is not None else None)
        if frozen:
            for b_ in w.bodies:
                if b_ is c:
                    c.steer(land_x, land_y)
                elif b_ is lead:                                        # le ballon est pour l'autre : il vient se placer devant lui
                    if w.t < 0.9:
                        b_.hold(0.2)
                    else:
                        b_.steer(land_x + 8.0, land_y + (2.0 if land_y < G.MID else -2.0))
                elif b_.label == "K":
                    b_.steer(land_x + 25.0, G.MID, factor=0.7)
                else:
                    b_.hold(0.0)
            w.frame()
            continue
        for d in w.dfn:
            if d.pair is not None:
                continue
            if punt and d.label not in ("G", "P") and w.t < release + (0.2 if d.label == "LS" else 0.0):     # la ligne protège d'abord le punter
                d.hold(0.4)
                continue
            if d.label in ("K", "P"):
                d.steer(land_x + 25.0, G.MID, factor=0.7)
                continue
            if d.label == "S":                                      # safety de la couverture : descend moins vite, reste derrière la vague
                d.steer(land_x + ST.SAFETY_DEPTH, land_y + d.info["lane"] * 0.3, factor=0.85)
                continue
            dist = d.dist_to(land_x, land_y)
            ty = land_y + d.info["lane"] * ST.COVER_LANE * min(1.0, max(0.0, (dist - 12.0) / 25.0))
            d.steer(land_x, ty, arrive=False)
        for o in w.off:
            if o is c:
                if not away:
                    c.steer(land_x, land_y)
                elif w.t < t_land - 1.3:                             # il suit le ballon des yeux, puis s'en écarte et fait signe à ses coéquipiers
                    c.steer(max(9.0, land_x + 2.0), G.clamp(land_y + inside * 1.5, 4.0, G.FIELD_W - 4.0), factor=0.5)
                else:
                    c.steer(land_x + 6.0, G.clamp(land_y + inside * 7.0, 4.0, G.FIELD_W - 4.0), factor=0.6)
                continue
            if o.pair is not None:
                continue
            if rushing and o.label == "L" and w.t < t_kick + 0.35:         # punt block : tout le monde vers le punter, puis on se retourne trop tard
                o.steer(kick_x + 10.5, G.MID + (o.y0 - G.MID) * 0.25, factor=0.9, arrive=False)
                continue
            if punt and o.label == "L" and w.t < 0.9:
                o.hold(0.4)
                continue
            d = o.info.get("target")
            if d is None or d.pair is not None:
                d = min((x for x in w.dfn if x.pair is None and x.label not in ("K", "P")), key=lambda x: x.dist(o), default=None)
                o.info["target"] = d
            if d is None:
                o.steer(wall_x, land_y + (o.y0 - G.MID) * 0.45, factor=0.9)
                continue
            ux, uy = P._unit(land_x - d.x, land_y - d.y)
            if d.x - wall_x < 6.0 or o.dist(d) < 5.0:                # il arrive : on l'attaque entre lui et le ballon
                o.steer(d.x + ux * 0.9, d.y + uy * 0.9, arrive=False)
            else:                                                    # recule vers le mur, dans le couloir de son homme
                o.steer(max(wall_x, min(o.x, d.x - 4.0)), d.y + (land_y - d.y) * 0.3, factor=0.95)
        P._update_pairs(w, (land_x, land_y), None, land_y)
        P._new_blocks(w, None, "run", ctx)
        w.frame()
    w.flight = None
    if shown is not None:
        return _shown_end(w, c, res, land_x, land_y, *shown)
    # --- réception : arrêt de volée si un couvreur est déjà là (dégagement), sinon retour
    c.place(land_x, land_y)
    near = min((d.dist(c) for d in w.dfn if d.pair is None and d.state != "down"), default=99.0)
    if punt and near < ST.FAIR_CATCH_R:
        res.fair_catch, res.end_x, res.end_y = True, land_x, land_y
        w.holder = c
        w.mark("fair_catch")
        w.frame()
        res.trace = w.rec.export()
        return res
    w.holder = c
    c.state = "carrier"
    w.mark("catch")
    for d in w.dfn:
        d.state = "pursue" if d.pair is None else d.state
    tackler, how = P._carry(w, c, ctx, res.flags, w.t + ST.MAX_T)
    res.tackler = tackler.p if tackler is not None else None
    res.end_x, res.end_y = c.x, max(0.0, min(G.FIELD_W, c.y))
    res.touchdown = how == "touchdown"
    res.out_of_bounds = how == "out_of_bounds"
    res.yards = int(round(min(100.0, c.x) - land_x))
    if tackler is not None and how == "tackled" and ret is not None and rng.random() < R.fumble_chance(R.Tuning.RETURN_FUMBLE_RATE, ret):
        res.fumble = P._lost_ball(w, c, tackler, min(99.0, c.x))
    P._show_fall(w, c)
    if res.fumble is not None and w.rec.on:
        P._show_fumble(w, c, tackler, res.fumble)
    w.mark("tackle" if tackler is not None and res.fumble is None else "end" if res.fumble is not None else how)
    res.trace = w.rec.export()
    return res


def _bounces(w, c, land_x: float, land_y: float, how: str, spot: float):
    """Punt que personne n'attrape (image seulement) : il rebondit jusque dans l'en-but, sort en touche, ou un couvreur l'arrête à `spot`."""
    rnd = random.Random(int(land_x * 1000) * 7919 + int(land_y * 1000))
    if how == "out_of_bounds":
        x1, y1 = land_x - rnd.uniform(0.5, 2.0), land_y + (3.0 if land_y > G.MID else -3.0)
    else:
        x1 = float(spot) if how == "downed" else min(-3.5, land_x - 2.5) - rnd.uniform(0.0, 2.5)
        y1 = G.clamp(land_y + rnd.uniform(-2.5, 2.5), 2.0, G.FIELD_W - 2.0)
    x1 = max(-9.5, x1)
    hops, t = [], 0.0
    for part, dur, top in ((0.0, 0.72, 1.5), (0.52, 0.5, 0.75), (0.80, 0.34, 0.28), (0.94, 0.3, 0.05), (1.0, 0.0, 0.0)):     # [instant, x, y, sommet de l'arc qui commence là]
        k = 0.0 if part in (0.0, 1.0) else 0.35
        hops.append([round(t, 2), land_x + (x1 - land_x) * part + k * rnd.uniform(-1, 1), land_y + (y1 - land_y) * part + k * rnd.uniform(-1, 1), top])
        t += dur
    if how == "downed" and min(h[1] for h in hops) < 0.6:              # il ne touche jamais la ligne avant d'être arrêté
        for h in hops:
            h[1] = max(0.6, h[1])
    t0 = w.t
    w.mark("bounce", hops=[[round(t0 + h, 2), round(x, 2), round(y, 2), z] for h, x, y, z in hops])
    free = [d for d in w.dfn if d.label not in ("K", "P") and d.p is not None and d.state != "down"]
    hand = min(free, key=lambda d: d.dist_to(x1, y1) / max(4.0, d.vmax), default=None) if how != "out_of_bounds" else None
    if hand is not None and hand.pair is not None:
        w.release(hand.pair, "d", (x1, y1))
    side = 1.0 if land_y < G.MID else -1.0
    end = hops[-1][0]
    while True:
        w.t += DT
        now = w.t - t0
        w.loose = P._hop_at(hops, now, 0.0)
        for b in w.bodies:
            if b is hand and how == "downed":                          # il se place entre le ballon et la ligne, et pose la main dessus
                if b.dist_to(x1, y1) > 0.7:
                    b.steer(x1 - 0.45, y1, factor=1.0)
                else:
                    b.hold(0.2)
            elif b is hand:                                              # il court après, trop tard
                if b.x > 1.0 and now < end:
                    b.steer(x1, y1, factor=0.95, arrive=False)
                else:
                    b.hold(0.5)
            elif b is c:
                b.steer(land_x + 6.0, G.clamp(land_y + side * 7.0, 4.0, G.FIELD_W - 4.0), factor=0.35)
            else:
                P._gather(w, b, x1, G.clamp(y1, 2.0, G.FIELD_W - 2.0), 0.5)
        P._apart(w, {id(hand)} if hand is not None else set())
        w.frame()
        if now >= end and (how != "downed" or hand is None or hand.dist_to(x1, y1) <= 0.9) or now > end + 3.0:
            break
    w.loose, w.rest = None, (hops[-1][1], hops[-1][2])
    w.mark(how if how != "through" else "touchback", player=hand.p.id if how == "downed" and hand is not None else None)
    for _ in range(6):
        w.t += DT
        for b in w.bodies:
            b.hold(0.4)
        w.frame()


def _shown_end(w, c, res, land_x: float, land_y: float, how: str, spot: float) -> ReturnResult:
    """Fin d'un coup de pied dont le résultat est connu : ballon qui traverse l'en-but, genou, ballon mort, ou retour jusqu'à `spot`."""
    if res.kind == "punt" and how in ("through", "touchback", "downed", "out_of_bounds"):
        _bounces(w, c, land_x, land_y, how, spot)
    elif how == "through":                                             # le ballon roule au fond, personne ne le touche
        w.rest = (land_x, land_y)
        for i in range(14):
            w.t += DT
            w.rest = (w.rest[0] - 0.25 * (1 - i / 14), land_y)
            for b in w.bodies:
                b.hold(0.5)
            w.frame()
        w.mark("touchback")
    elif how in ("touchback", "fair_catch"):
        c.place(land_x, land_y)
        w.holder = c
        w.mark("fair_catch" if how == "fair_catch" else "catch", player=c.p.id if c.p is not None else None)
        for i in range(10):
            w.t += DT
            for b in w.bodies:
                b.hold(0.5)
            if i == 2 and how == "touchback":
                w.mark("kneel", player=c.p.id if c.p is not None else None)
            w.frame()
        if how == "touchback":
            w.mark("touchback")
    else:                                                              # retour raconté : le porteur va au point connu, la couverture converge
        c.place(land_x, land_y)
        w.holder, c.state = c, "carrier"
        w.mark("catch", player=c.p.id if c.p is not None else None)
        goal = 101.0 if how == "touchdown" else spot
        for _ in range(150):
            w.t += DT
            left = goal - c.x
            c.steer(goal, land_y + (6.0 if land_y < G.MID else -6.0), arrive=how != "touchdown" and left < 1.0)
            for d in w.dfn:
                d.steer(c.x + (1.0 if how != "touchdown" else -4.0), c.y + (d.y0 - G.MID) * (0.0 if left < 6.0 else 0.15), factor=1.0 if how != "touchdown" else 0.8, arrive=False)
            for o in w.off[1:]:
                o.steer(c.x + 4.0, c.y + (o.y0 - G.MID) * 0.3, factor=0.8)
            w.frame()
            near = min((d.dist(c) for d in w.dfn), default=0.0)
            if how == "touchdown" and c.x >= 100.0 or how != "touchdown" and abs(left) < 0.6 and near < 1.6:
                break
        if how == "touchdown":
            w.mark("touchdown")
        else:
            d = min(w.dfn, key=lambda d: d.dist(c), default=None)
            res.tackler = d.p if d is not None else None
            w.mark("tackle", player=res.tackler.id if res.tackler is not None else None)
    res.trace = w.rec.export()
    return res


# ----------------------------------------------------------------------------- appels depuis la partie
def kickoff_return(ret_team, cov_team, kicker, rng, ctx: float = 0.0, record: bool = True, deeper: float = 0.0) -> ReturnResult:
    """Kickoff retourné (le touchback est décidé avant, comme dans le moteur abstrait). `deeper` : écart du point de réception selon la frappe choisie (kickoff_calls.LAND)."""
    power = kicker.mix(kick_power=.7, kick_accuracy=.3) if kicker else 70.0
    land_x = max(-3.0, min(14.0, rng.gauss(ST.KO_LAND[0] + deeper - 0.08 * (power - 80), ST.KO_LAND[1])))
    land_y = G.MID + max(-14.0, min(14.0, rng.gauss(0.0, 6.0)))
    hang = ST.KO_HANG + 0.01 * (power - 80)
    return return_2d(ret_team, cov_team, "kickoff", 65.0, land_x, land_y, hang, rng, ctx, record, kicker)


def punt_return(ret_team, cov_team, punter, los_x: float, gross: int, rng, ctx: float = 0.0, record: bool = True, calls=("balanced", "balanced"),
                land_y: Optional[float] = None, more_hang: float = 0.0) -> ReturnResult:
    """Dégagement de `gross` yards depuis la ligne de mêlée los_x (repère de l'équipe qui reçoit) : arrêt de volée ou retour. `land_y`, `more_hang` : voir punts.Punt."""
    land_x = los_x - gross
    land_y = G.MID + max(-16.0, min(16.0, rng.gauss(0.0, 7.0))) if land_y is None else land_y
    hang = ST.PUNT_HANG + 0.045 * (gross - 40) + more_hang
    return return_2d(ret_team, cov_team, "punt", los_x, land_x, land_y, hang, rng, ctx, record, punter, calls=calls)


# ----------------------------------------------------------------------------- onside kick
class ONSIDE:
    DIST = (10.5, 13.5)           # le ballon doit parcourir 10 yards avant que l'équipe qui botte puisse le toucher
    T_ROLL = 1.25                 # durée du roulé avant que le ballon soit jouable (s)
    HOP = 1.6                     # rebonds imprévisibles : écart-type du point où il finit (yards)
    GRAB = 0.55                   # chance de base de sécuriser le ballon au contact (sinon il rebondit encore)
    REACT, REACT_SURPRISE = 0.79, 0.95  # temps avant que l'équipe qui reçoit attaque le ballon (attendue / surprise)
    HANDS_DEPTH = 14.5            # hands team : distance au kicker
    ABSTRACT_EXPECTED, ABSTRACT_SURPRISE = 0.11, 0.47      # moteur abstrait : chance de récupérer (onside attendu / surprise)
    MAX_T = 6.0


@dataclass
class OnsideResult:
    kicking_recovers: bool
    spot_x: float                 # où le ballon est récupéré (repère de l'équipe qui reçoit)
    recoverer: object = None
    expected: bool = True
    trace: Optional[dict] = None


def onside_2d(ret_team, kick_team, kicker, rng, expected: bool = True, ctx: float = 0.0, record: bool = True) -> OnsideResult:
    """
    Onside kick joué dans l'espace. Repère de l'équipe qui reçoit (elle défend x = 0 ; le kicker frappe de x = 65, le ballon roule vers
    x = 55 ou en deçà). expected : l'équipe qui reçoit attend l'onside (« hands team » serrée devant) ; sinon elle est alignée pour un
    retour normal et l'onside surprise a de bonnes chances de réussir. ctx > 0 favorise l'équipe qui reçoit (équipes spéciales).
    """
    kick_x = 65.0
    side = 1 if rng.random() < 0.5 else -1
    dist = rng.uniform(*ONSIDE.DIST)
    bx = kick_x - dist
    by = max(6.0, min(G.FIELD_W - 6.0, G.MID + side * rng.uniform(6.0, 16.0) + rng.gauss(0.0, 2.0)))
    cands = [p for _, p in ST_.unit(ret_team, "KR")] + [p for p in _pool(ret_team)]                 # hands team : les meilleurs receveurs de l'alignement de retour, complétés par le reste
    hands = sorted(list({id(p): p for p in cands}.values()), key=lambda p: -p.mix(catching=.6, awareness=.25, speed=.15))[:11]
    kickers = [p for _, p in ST_.unit(kick_team, "KO") if p.position not in ("K", "P", "LS")][:10]
    kickers += [p for p in _pool(kick_team) if p not in kickers][:max(0, 10 - len(kickers))]
    off_slots, def_slots = [], []
    for i, p in enumerate(hands):
        if expected:                                                  # hands team : 8 devant (à 10-12 yards), 3 derrière
            x, y = (kick_x - ONSIDE.HANDS_DEPTH, 6.0 + i * (G.FIELD_W - 12.0) / 7) if i < 8 else (kick_x - 22.0, G.MID + (i - 9) * 10.0)
        else:                                                         # alignement de retour normal
            x, y = (kick_x - 15.0, 6.0 + i * (G.FIELD_W - 12.0) / 4) if i < 5 else \
                   (kick_x - 32.0, G.MID + (i - 6.5) * 9.0) if i < 9 else (kick_x - 58.0, G.MID + (i - 9.5) * 6.0)
        off_slots.append(Slot(p, "H", _group(p), x, y))
    for i, p in enumerate(kickers):
        def_slots.append(Slot(p, "C", _group(p), kick_x + 1.0, 4.0 + i * (G.FIELD_W - 8.0) / max(1, len(kickers) - 1)))
    if kicker is not None:
        def_slots.append(Slot(kicker, "K", "K", kick_x + 3.0, G.MID))
    w = P.World(rng, kick_x, G.MID, off_slots, def_slots, {}, record)
    w.st = True
    ball = [kick_x, G.MID]
    t_roll = ONSIDE.T_ROLL * dist / 12.0
    w.flight = (kick_x, G.MID, bx, by, 0.0, t_roll)
    react = ONSIDE.REACT if expected else ONSIDE.REACT_SURPRISE      # l'équipe qui reçoit attend de lire le rebond (surprise : bien plus tard)
    w.mark("kick", player=kicker.id if kicker is not None else None)
    w.frame()
    res = None
    loose_at = t_roll
    while w.t < ONSIDE.MAX_T and res is None:
        w.t += DT
        if w.flight is not None and w.t >= loose_at:
            ball = [bx, by]
            w.flight = None
            w.rest = (bx, by)
        target = (bx, by)
        for b in w.bodies:
            if b.team == "O" and w.t < react:
                b.hold(0.5)
                continue
            if b.label == "K":
                b.steer(bx + 3.0, by, factor=0.8)
                continue
            b.steer(target[0], target[1], arrive=False)
        if w.flight is not None:
            w.frame()
            continue
        # ballon libre : le premier au contact tente de le sécuriser ; l'équipe qui botte ne peut le toucher qu'après 10 yards
        near = sorted((b for b in w.bodies if b.dist_to(bx, by) < 1.1), key=lambda b: b.dist_to(bx, by))
        for b in near:
            if b.team == "D" and bx > kick_x - 10.0:
                continue
            skill = b.p.mix(catching=.5, awareness=.3, strength=.2) if b.p is not None else 60.0
            edge = (ctx if b.team == "O" else -ctx) / 14.0
            crowd = sum(1 for o in w.bodies if o is not b and o.team != b.team and o.dist_to(bx, by) < 1.6)
            if rng.random() < P.logistic(math.log(ONSIDE.GRAB / (1 - ONSIDE.GRAB)) + (skill - 70.0) / 20.0 + edge - 0.45 * crowd):
                res = OnsideResult(b.team == "D", bx, b.p, expected)
                w.holder = b
                w.mark("recovery", player=b.p.id if b.p is not None else None, team=b.team)
                break
            bx = max(1.0, min(kick_x - 4.0, bx + rng.gauss(-0.5, ONSIDE.HOP)))    # il rebondit encore
            by = max(1.0, min(G.FIELD_W - 1.0, by + rng.gauss(0.0, ONSIDE.HOP)))
            w.rest = (bx, by)
            break
        w.frame()
    if res is None:                                                   # mêlée : l'équipe qui reçoit finit dessus
        res = OnsideResult(False, bx, None, expected)
    res.spot_x = bx
    res.trace = w.rec.export()
    if kicker is None and res.trace:
        _stand_in(res.trace, kick_team, kick_x, "onside")
    return res
