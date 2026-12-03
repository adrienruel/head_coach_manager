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
from dataclasses import dataclass, field
from typing import List, Optional

from FootballEngine import geometry as G
from FootballEngine import plays2d as P
from FootballEngine.geometry import Slot
from FootballEngine.sim2d import DT


ENABLED = True                    # False : retours tirés au sort comme dans le moteur abstrait (comparaisons de calibrage)


class ST:
    KO_HANG = 3.2                 # temps de vol d'un kickoff (s), +0,01 s par point de kick_power au-dessus de 80
    KO_LAND = (9.5, 4.0)          # point de réception d'un kickoff retourné (moyenne, écart-type ; yards depuis l'en-but)
    PUNT_HANG = 3.9               # temps de vol d'un dégagement de 40 yards (s), +0,045 s par yard en plus
    PUNT_OP = 1.25                # snap + frappe du punter (s) : la couverture part avant que le ballon vole
    LET_BOUNCE = 10.0             # dégagement qui tombe dans les 10 derniers yards : le retourneur le laisse rouler (moteur abstrait)
    FAIR_CATCH_R = 6.0            # un couvreur à moins de 6 yards à la réception : arrêt de volée
    COVER_LANE = 0.38             # les couvreurs gardent leur couloir (part de l'écart latéral conservée) jusqu'à 12 yards du ballon
    WALL_DEPTH = (18.0, 26.0)     # profondeur du mur de bloqueurs devant le retourneur (yards)
    CTX = 0.0                     # points de contexte du retour de kickoff (duels, plaquages), en plus du coordinateur des équipes spéciales
    CTX_PUNT = 3.0                # ... et du retour de dégagement
    SAFETY_DEPTH = 14.0           # les safeties de la couverture visent 14 yards devant le point de réception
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
    w = {"speed": .45, "elusiveness": .35, "carrying": .1, "vision": .1} if kind == "kickoff" else \
        {"speed": .3, "elusiveness": .35, "catching": .2, "vision": .15}
    return max(cands, key=lambda p: p.mix(**w))


def _group(p) -> str:
    return {"FB": "RB"}.get(p.position, p.position)


# ----------------------------------------------------------------------------- un retour
def return_2d(ret_team, cov_team, kind: str, kick_x: float, land_x: float, land_y: float, hang: float, rng, ctx: float = 0.0,
              record: bool = True, kicker=None) -> ReturnResult:
    """
    kick_x : ligne de départ de la couverture (kickoff : x = 65, la ligne des 35 adverse ; punt : la ligne de mêlée), land_x / land_y :
    point de réception, hang : temps de vol du ballon. ctx > 0 favorise le retour (coordinateurs des équipes spéciales).
    """
    ctx = ctx + (ST.CTX_PUNT if kind == "punt" else ST.CTX)
    ret = returner_of(ret_team, kind)
    blockers = _pool(ret_team, (ret,))[:10]
    cover = _pool(cov_team)[:10]
    punt = kind == "punt"
    # --- alignements
    off_slots = [Slot(ret, "KR" if not punt else "PR", "RB", land_x - (3.0 if not punt else 0.0), land_y)]
    if punt:                                                       # ligne qui gêne la frappe, deux « jammers » sur les gunners
        front = blockers[:6]
        jam = blockers[6:8]
        back = blockers[8:]
        for i, p in enumerate(front):
            off_slots.append(Slot(p, "L", _group(p), kick_x - 1.0, G.MID + (i - 2.5) * 2.2))
        for p, y in zip(jam, (4.5, G.FIELD_W - 4.5)):
            off_slots.append(Slot(p, "J", _group(p), kick_x - 1.0, y))
        for i, p in enumerate(back):
            off_slots.append(Slot(p, "B", _group(p), land_x + 14.0, land_y + (i - 0.5) * 6.0))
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
            x, y = kick_x + 1.0, G.MID + (i - 2 - (n - 3) / 2) * 2.2
        else:
            x, y = kick_x + 1.0, 4.0 + i * (G.FIELD_W - 8.0) / max(1, n - 1)
        label = "G" if punt and i < 2 else "S" if i in safeties else "C"
        def_slots.append(Slot(p, label, _group(p), x, y))
    if kicker is not None:                                          # kicker / punter : dernier rempart
        def_slots.append(Slot(kicker, "K" if not punt else "P", "K", kick_x + (5.0 if not punt else 14.0), G.MID))
    w = P.World(rng, kick_x, G.MID, off_slots, def_slots, {}, record)
    w.st = True
    c = w.off[0]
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
    wall_x = land_x + rng.uniform(*ST.WALL_DEPTH)
    # chaque bloqueur prend un couvreur (couloir contre couloir) : il recule jusqu'au mur puis l'attaque quand il arrive
    blk = sorted((o for o in w.off[1:] if o.pair is None), key=lambda o: o.y)
    cov = sorted((d for d in w.dfn if d.pair is None and d.label not in ("K", "P")), key=lambda d: d.y)
    for o, d in zip(blk, cov):
        o.info["target"] = d
    w.frame()
    while w.t < t_land - 1e-9:
        w.t += DT
        for d in w.dfn:
            if d.pair is not None:
                continue
            if punt and d.label not in ("G", "P") and w.t < 0.8:     # la ligne protège d'abord le punter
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
                c.steer(land_x, land_y)
                continue
            if o.pair is not None:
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
    w.mark("tackle" if tackler is not None else how)
    res.trace = w.rec.export()
    return res


# ----------------------------------------------------------------------------- appels depuis la partie
def kickoff_return(ret_team, cov_team, kicker, rng, ctx: float = 0.0, record: bool = True) -> ReturnResult:
    """Kickoff retourné (le touchback est décidé avant, comme dans le moteur abstrait)."""
    power = kicker.mix(kick_power=.7, kick_accuracy=.3) if kicker else 70.0
    land_x = max(-3.0, min(14.0, rng.gauss(ST.KO_LAND[0] - 0.08 * (power - 80), ST.KO_LAND[1])))
    land_y = G.MID + max(-14.0, min(14.0, rng.gauss(0.0, 6.0)))
    hang = ST.KO_HANG + 0.01 * (power - 80)
    return return_2d(ret_team, cov_team, "kickoff", 65.0, land_x, land_y, hang, rng, ctx, record, kicker)


def punt_return(ret_team, cov_team, punter, los_x: float, gross: int, rng, ctx: float = 0.0, record: bool = True) -> ReturnResult:
    """Dégagement de `gross` yards depuis la ligne de mêlée los_x (repère de l'équipe qui reçoit) : arrêt de volée ou retour."""
    land_x = los_x - gross
    land_y = G.MID + max(-16.0, min(16.0, rng.gauss(0.0, 7.0)))
    hang = ST.PUNT_HANG + 0.045 * (gross - 40)
    return return_2d(ret_team, cov_team, "punt", los_x, land_x, land_y, hang, rng, ctx, record, punter)
