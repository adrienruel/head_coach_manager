"""
Scènes d'affichage : ce que le replay montre des actions dont le résultat est tiré au sort sans passer par l'espace (field goal, extra point, touchback,
dégagement qui meurt près de l'en-but ou bloqué, tentative à deux points, genou, spike, pénalité).

Le résultat est déjà connu quand la scène est construite : elle le raconte, elle ne le décide jamais. Chaque scène a son propre hasard (graine tirée de
l'action), donc le match est le même avec ou sans elle. Format : la trace du moteur 2D (sim2d.Recorder), plus la clé `scene`.
"""
from __future__ import annotations

import random
from typing import List, Optional

from FootballEngine import geometry as G
from FootballEngine import plays2d as P
from FootballEngine import resolve as R
from FootballEngine import returns2d as RT
from FootballEngine import special_teams as ST_
from FootballEngine.geometry import Slot
from FootballEngine.playbook import COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, RUN_PLAYS
from FootballEngine.sim2d import DT

POST_X = 110.0                    # poteaux au fond de l'en-but
POST_HALF, BAR = 3.08, 3.33       # demi-largeur entre les poteaux et hauteur de la barre (yards)
GRAVITY = 5.36                    # moitié de la pesanteur en yards/s²
TWO_POINT_TRIES = 40              # essais pour trouver une action du moteur qui finit comme le tirage
TWO_POINT_PLAYS = ("inside_center", "inside_left", "inside_right", "outside_left", "outside_right")


def _rng(*key) -> random.Random:
    return random.Random("|".join(str(k) for k in key))


def _grp(p) -> str:
    return {"FB": "RB", "LS": "OL", "P": "K"}.get(p.position, p.position) if p is not None else "OL"


def _pid(b) -> Optional[str]:
    return b.p.id if b is not None and b.p is not None else None


class _Untouched:
    """Composer une unité note le poste de chaque joueur (resolve._place : `misfit`) : la scène rend les deux équipes telles qu'elle les a trouvées."""

    def __init__(self, *teams):
        self.players = [p for t in teams for lst in t.players.values() for p in lst]

    def __enter__(self):
        self.saved = [(p, p.misfit) for p in self.players if hasattr(p, "misfit")]

    def __exit__(self, *exc):
        for p, m in self.saved:
            p.misfit = m


class _Scene:
    """Petit monde sans simulation : on dirige les joueurs, on place le ballon à la main."""

    def __init__(self, los: float, ball_y: float, off: List[Slot], dfn: List[Slot], kind: str):
        self.w = P.World(random.Random(0), los, ball_y, off, dfn, {}, True)
        self.kind = kind
        self.ball = (los, ball_y, 0.15)

    def frame(self):
        self.w.rec.frame(*self.ball)

    def step(self):
        self.w.t += DT

    def by(self, label: str, team: str = "O"):
        return next((b for b in (self.w.off if team == "O" else self.w.dfn) if b.label == label), None)

    def export(self) -> dict:
        t = self.w.rec.export()
        t["scene"] = self.kind
        return t


def _line(s: _Scene, depth: float):
    """Un pas de la mêlée sur un coup de pied : la protection tient, les rushers poussent (jamais plus loin que `depth` derrière la ligne)."""
    los = s.w.los
    wall = [b for b in s.w.off if b.info.get("wall")]
    for b in wall:
        b.steer(los - 1.1, b.y0, factor=0.35)
    for d in s.w.dfn:
        o = min(wall, key=lambda b: abs(b.y - d.y), default=None)
        if o is not None and abs(o.y - d.y) < 1.3:
            d.steer(o.x + 0.95, o.y, factor=0.45)
        else:                                                               # le rusher du bord contourne
            d.steer(los - depth, s.w.ball_y + (d.y - s.w.ball_y) * 0.55, factor=0.75, arrive=False)


def _kick_units(off_t, def_t, phase: str, los: float, ball_y: float, spot: float):
    """Les deux alignements d'un coup de pied : la protection (snapper au centre) avec le botteur derrière, et les onze rushers."""
    unit = dict(ST_.unit(off_t, phase))
    punt = phase == "PUNT"
    kicker, ls = unit.pop("P" if punt else "K", None), unit.pop("LS", None)
    holder = None if punt else unit.pop("H", None)
    taken = {p.id for p in (kicker, ls, holder, *unit.values()) if p is not None}
    spare = lambda *pos: next((p for x in pos for p in reversed(off_t.players.get(x, [])) if p.id not in taken and not getattr(p, "out", False)), None)    # noqa: E731
    ls = ls or spare("OL", "TE")                                              # spécialiste blessé ou absent : un remplaçant
    taken |= {ls.id} if ls is not None else set()
    holder = None if punt else holder or spare("QB", "WR")
    taken |= {holder.id} if holder is not None else set()
    kicker = kicker or spare("WR", "S")
    off = [Slot(ls, "LS", "OL", los - 0.5, ball_y)]
    wide = [unit.pop(k, None) for k in ("G1", "G2")] if punt else []
    rest = list(unit.values())[:7 if punt else 8]
    for i, p in enumerate(rest):
        k, side = i // 2 + 1, 1 if i % 2 else -1
        off.append(Slot(p, f"L{i + 1}", _grp(p), los - 1.0, ball_y + side * k * 1.15))
    for p, y in zip(wide, (4.5, G.FIELD_W - 4.5)):
        off.append(Slot(p, "G", _grp(p), los - 0.8, y))
    if holder is not None:
        off.append(Slot(holder, "H", "K", spot + 0.1, ball_y - 0.72))
    off.append(Slot(kicker, "P" if punt else "K", "K", spot - (0.0 if punt else 2.6), ball_y + (0.0 if punt else 1.9)))                # droitier : il arrive par la gauche, le holder est à droite du ballon
    rush = [p for _, p in ST_.unit(def_t, "FGB")][:11]
    n = len(rush)
    dfn = [Slot(p, f"R{i + 1}", _grp(p), los + (0.9 if i < 9 else 4.5), ball_y + ((i - 4) * 1.25 if i < 9 else (-3.0 if i == 9 else 3.0))) for i, p in enumerate(rush[:n])]
    s = _Scene(los, ball_y, off, dfn, "punt" if punt else "kick")
    for b in s.w.off:
        b.info["wall"] = b.label == "LS" or b.label.startswith("L")
    return s


def place_kick(off_t, def_t, los: float, ball_y: float, good: bool, blocked: bool, seed, picked=None) -> dict:
    """
    Field goal ou extra point : snap, ballon posé, frappe, et le ballon passe entre les poteaux, à côté, trop court, ou il est contré.
    `picked` (Game._kick_block) : qui le contre, qui le ramasse et jusqu'où il est ramené.
    """
    rng = _rng("kick", *seed)
    spot = los - 7.0
    s = _kick_units(off_t, def_t, "FG", los, ball_y, spot)
    k, h = s.by("K"), s.by("H")
    t_kick, t_hold = 1.3, 0.45
    dist = POST_X - spot
    fly = 0.55 + 0.036 * dist
    if good:
        ty, tz = G.MID + rng.uniform(-1.9, 1.9), rng.uniform(4.4, 8.0)
    elif dist > 45.0 and rng.random() < 0.35:
        ty, tz = G.MID + rng.uniform(-2.0, 2.0), rng.uniform(1.2, 2.7)                     # trop court : sous la barre
    else:
        ty, tz = G.MID + rng.choice((-1, 1)) * rng.uniform(POST_HALF + 0.7, POST_HALF + 3.6), rng.uniform(4.4, 8.0)
    vz = (tz - 0.2) / fly + GRAVITY * fly
    paw = _blocker(s, picked) or min(s.w.dfn, key=lambda d: abs(d.y - ball_y), default=None)
    t_block, end = t_kick + 0.28, (t_kick + (1.9 if blocked else fly + 0.9))
    s.w.mark("hold", player=_pid(h))
    s.frame()
    done = False
    while s.w.t < end - 1e-9:
        s.step()
        t = s.w.t
        if t < t_kick + 0.35:
            _line(s, 4.0)
            if blocked and paw is not None and t >= t_kick - 0.6:             # il perce entre deux bloqueurs et lève les bras sur la trajectoire
                left = max(DT, t_block - t + DT)
                paw.place(paw.x + (los - 0.9 - paw.x) * min(1.0, DT / left), paw.y + (ball_y - paw.y) * min(1.0, DT / left))
        elif blocked:
            for b in s.w.bodies:                                              # tout le monde court après le ballon contré
                b.steer(s.ball[0], s.ball[1] + (b.y0 - ball_y) * 0.3, factor=0.8)
            P._apart(s.w, set())
        else:
            for b in s.w.bodies:
                b.hold(0.5)
        if k is not None:
            if 0.8 <= t <= t_kick + 0.2:
                k.steer(spot - 0.35, ball_y + 0.25, factor=0.85)
            else:
                k.hold(0.5)
        if h is not None:
            h.hold(0.0)
        if t <= t_hold:
            q = t / t_hold
            s.ball = (los - 0.4 + (spot + 0.4 - los) * q, ball_y, 0.3 + 0.5 * 4 * q * (1 - q) + 0.2 * q)
        elif t < t_kick - 1e-9:
            s.ball = (spot, ball_y, 0.16)
        elif blocked and t >= t_block:
            q = min(1.0, (t - t_block) / 1.0)
            s.ball = (los - 1.0 - 8.0 * q, ball_y + 3.0 * q, max(0.15, 2.0 * (1 - q) * abs(1 - 2 * q)))
        else:
            f = t - t_kick
            q = f / fly
            z = max(0.15, 0.2 + vz * f - GRAVITY * f * f)
            s.ball = (min(spot + dist * q, POST_X + 6.0), ball_y + (ty - ball_y) * q, z)
            if blocked:
                s.ball = (spot + (los - 1.0 - spot) * min(1.0, f / 0.28), ball_y, 0.2 + 1.8 * min(1.0, f / 0.28))
        if abs(t - t_kick) < DT / 2:
            s.w.mark("kick", player=_pid(k))
        if blocked and abs(t - t_block) < DT / 2:
            s.w.mark("block", player=_pid(paw))
        if not blocked and not done and t - t_kick >= fly:
            done = True
            s.w.mark("good" if good else "no_good")
        s.frame()
    if picked and picked.get("by") is not None and (picked["td"] or picked["back"] >= 1):
        _block_run(s, picked)
    s.w.mark("end", how="good" if good else "blocked" if picked else "no_good")
    return s.export()


def _blocker(s: _Scene, picked):
    """Le joueur que le match a désigné comme auteur du contre, s'il est sur le terrain."""
    who = (picked or {}).get("blocker")
    return next((d for d in s.w.dfn if who is not None and _pid(d) == who.id), None)


def blocked_punt(off_t, def_t, los: float, ball_y: float, seed, picked=None) -> dict:
    """
    Dégagement bloqué : le ballon est contré devant le punter. `picked` (Game._block_recovery) : où il est ramassé, par qui, et jusqu'où il est ramené
    (rien : la défense le recouvre sur place).
    """
    s = _kick_units(off_t, def_t, "PUNT", los, ball_y, los - 14.0)
    p = s.by("P")
    paw = _blocker(s, picked) or min(s.w.dfn, key=lambda d: abs(d.y - ball_y - 5.0), default=None)
    t_catch, t_kick, t_block = 0.7, 1.4, 1.5
    s.frame()
    while s.w.t < 3.0 - 1e-9:
        s.step()
        t = s.w.t
        if t < t_block:
            _line(s, 11.0)
            if paw is not None:
                paw.place(paw.x + (los - 11.2 - paw.x) * min(1.0, DT / max(DT, t_block - t + DT)), paw.y + (ball_y - paw.y) * min(1.0, DT / max(DT, t_block - t + DT)))
        else:
            for b in s.w.bodies:
                b.steer(s.ball[0], s.ball[1] + (b.y0 - ball_y) * 0.35, factor=0.85)
            P._apart(s.w, set())
        if p is not None and t < t_block:
            p.steer(los - 12.8, ball_y, factor=0.4)
        if t <= t_catch:
            q = t / t_catch
            s.ball = (los - 0.4 - 13.4 * q, ball_y, 0.3 + 0.9 * q + 1.2 * 4 * q * (1 - q) * 0.5)
        elif t < t_block - 1e-9:
            s.ball = (p.x + 0.5 if p is not None else los - 13.0, ball_y, 1.0)
        else:
            q = min(1.0, (t - t_block) / 1.2)
            s.ball = (los - 11.5 + 5.5 * q, ball_y + 2.5 * q, max(0.15, 2.2 * (1 - q) * abs(1 - 2.2 * q)))
        if abs(t - t_kick) < DT / 2:
            s.w.mark("kick", player=_pid(p))
        if abs(t - t_block) < DT / 2:
            s.w.mark("block", player=_pid(paw))
        s.frame()
    if picked and picked.get("by") is not None and (picked["td"] or picked["back"] >= 1):
        _block_run(s, picked)
    s.w.mark("end", how="blocked")
    return s.export()


def _block_run(s: _Scene, picked: dict):
    """Le ballon bloqué est ramassé et ramené vers l'en-but tout proche (x = 0) : tout le monde le poursuit."""
    w, (bx, by, _) = s.w, s.ball
    who = str(picked["by"].id)
    c = next((d for d in w.dfn if _pid(d) == who), None) or min(w.dfn, key=lambda d: d.dist_to(bx, by))
    while c.dist_to(bx, by) > 0.5 and w.t < 6.0:
        s.step()
        for b in w.bodies:
            b.steer(bx, by if b is c else by + (b.y0 - by) * 0.25, factor=1.0 if b is c else 0.6, arrive=b is c)
        P._apart(w, {id(c)})
        s.frame()
    w.mark("recovery", player=_pid(c), team="D")
    c.p = c.p or picked["by"]
    goal = -2.0 if picked["td"] else max(1.0, c.x - picked["back"])
    chase = [o for o in w.off if o.p is not None]
    for i in range(140 + int(4 * max(0.0, c.x - goal - 30.0))):          # un field goal bloqué peut être remonté sur tout le terrain
        s.step()
        left = c.x - goal
        c.steer(goal - 3.0, by + (6.0 if by < G.MID else -6.0) * min(1.0, i / 25), arrive=False, factor=min(1.0, 0.5 + 0.05 * i))
        for o in chase:
            o.steer(c.x - (0.0 if left < 4.0 and not picked["td"] else -2.0), c.y + (o.y0 - G.MID) * (0.0 if left < 4.0 else 0.15), factor=0.8 if picked["td"] else 1.0, arrive=False)
        for d in w.dfn:
            if d is not c:
                d.steer(c.x + 1.5, c.y + (d.y0 - G.MID) * 0.3, factor=0.75, arrive=False)
        P._apart(w, {id(c)})
        s.ball = (c.x, c.y, 1.0)
        s.frame()
        if picked["td"] and c.x <= -1.0 or not picked["td"] and left < 0.6:
            break
    w.mark("touchdown" if picked["td"] else "tackle", player=_pid(c if picked["td"] else min(chase, key=lambda o: o.dist(c), default=None)))


def kickoff_touchback(ret_team, cov_team, kicker, seed) -> dict:
    """Kickoff qui finit en touchback : le ballon arrive dans l'en-but (le retourneur pose le genou) ou le traverse."""
    rng = _rng("touchback", *seed)
    through = rng.random() < 0.45
    land_x, land_y = (rng.uniform(-13.5, -11.0) if through else rng.uniform(-8.0, -2.5)), G.MID + rng.gauss(0.0, 6.0)
    return _return(ret_team, cov_team, "kickoff", 65.0, land_x, land_y, RT.ST.KO_HANG + 0.25, rng, kicker, "through" if through else "touchback", 0.0)


def dead_punt(ret_team, cov_team, punter, los_x: float, gross: float, how: str, spot: float, seed, calls=("balanced", "balanced"),
              land_y=None, let: bool = False, more_hang: float = 0.0) -> dict:
    """
    Dégagement joué sans espace par le moteur. how : `touchback`, `downed` (arrêté à `spot` par la couverture), `out_of_bounds`, `fair_catch`, `return` (jusqu'à `spot`)
    ou `touchdown` ; repère de l'équipe qui reçoit. `let` : le retourneur l'a laissé filer ; `land_y`, `more_hang` : voir FootballEngine/punts.py.
    """
    rng = _rng("punt", *seed)
    land_x = max(-7.0 if how == "touchback" else 1.0, los_x - gross)
    hang = RT.ST.PUNT_HANG + 0.045 * (min(gross, los_x) - 40) + more_hang
    y = G.MID + max(-14.0, min(14.0, rng.gauss(0.0, 7.0))) if land_y is None else land_y
    return _return(ret_team, cov_team, "punt", los_x, land_x, y, max(2.6, hang), rng, punter, how, spot, calls, let or how in ("touchback", "out_of_bounds"))


def _return(ret_team, cov_team, kind, kick_x, land_x, land_y, hang, rng, kicker, how, spot, calls=("balanced", "balanced"), away=False) -> dict:
    t = RT.return_2d(ret_team, cov_team, kind, kick_x, land_x, land_y, hang, rng, 0.0, True, kicker, shown=(how, spot), calls=calls, away=away).trace
    t["scene"] = how
    return t


def two_point(off_t, def_t, good: bool, seed) -> Optional[dict]:
    """Tentative à deux points : une vraie course du moteur à deux yards de l'en-but, choisie parmi quelques essais pour finir comme le tirage."""
    rng = _rng("two", *seed)
    with _Untouched(off_t, def_t):
        off, dfn = R.build_off_unit(off_t, OFF_PERSONNEL["12"], "run", 2), R.build_def_unit(def_t, DEF_PERSONNEL["4-3"], 0.4)
        for _ in range(TWO_POINT_TRIES):
            play = RUN_PLAYS[rng.choice(TWO_POINT_PLAYS)]
            res = P.run_2d(off, dfn, play, COVERAGES["cover_1"], (None, None), 70.0, 70.0, random.Random(rng.random()), formation="under_center", los=98.0, record=True)
            if (res.yards >= 2) == good and not res.fumble_lost and res.trace is not None:
                res.trace["scene"] = "two_point"
                return res.trace
    return None


def _called_scene(los: float, ball_y: float, ctx, kind: str):
    """L'alignement du jeu qui allait partir : mêmes joueurs, mêmes places que ce que l'écran montre déjà sur la ligne."""
    from FootballEngine.playbook import blitz_of
    call, formation, off, dfn, dcall = ctx
    spots = None
    if call.custom:
        from FootballEngine import custom_play
        spots = custom_play.oriented(call.custom, call.strength).spots
    o = G.offense_alignment(off, formation or "shotgun", los, ball_y, spots, flip=G.formation_flip(los, ball_y), strength=call.strength)
    d, _ = G.defense_alignment(dfn, dcall.coverage, P._rushers(dfn, blitz_of(dcall.blitz)), o, los, ball_y, dcall.press)
    return _Scene(los, ball_y, o, d, kind)


def _snap_scene(off_t, def_t, los: float, ball_y: float, formation: str, kind: str):
    with _Untouched(off_t, def_t):
        off, dfn = R.build_off_unit(off_t, OFF_PERSONNEL["12" if kind == "kneel" else "11"], None), R.build_def_unit(def_t, DEF_PERSONNEL["nickel"])
    o = G.offense_alignment(off, formation, los, ball_y, flip=G.formation_flip(los, ball_y))
    d, _ = G.defense_alignment(dfn, "cover_2", list(dfn.dl), o, los, ball_y)
    return _Scene(los, ball_y, o, d, kind)


def _stand(s: _Scene):
    """Un pas où personne ne joue vraiment : les deux lignes se touchent, les autres se relèvent."""
    for b in s.w.off:
        if b.group == "OL":
            b.steer(b.x0 - 0.3, b.y0, factor=0.3)
        elif b.group != "QB":
            b.hold(0.4)
    for d in s.w.dfn:
        if d.group == "DL":
            d.steer(s.w.los + 0.35, d.y0, factor=0.3)
        else:
            d.hold(0.4)


def kneel(off_t, def_t, los: float, ball_y: float) -> dict:
    s = _snap_scene(off_t, def_t, los, ball_y, "under_center", "kneel")
    qb = s.by("QB")
    s.frame()
    while s.w.t < 1.8 - 1e-9:
        s.step()
        _stand(s)
        if s.w.t < 0.8:
            qb.steer(los - 3.0, ball_y, factor=0.5)
        else:
            qb.hold(0.2)
        s.ball = (qb.x, qb.y, 0.9 if s.w.t < 0.8 else 0.4)
        if abs(s.w.t - 0.8) < DT / 2:
            s.w.mark("kneel", player=_pid(qb))
        s.frame()
    s.w.mark("end", how="kneel")
    return s.export()


def spike(off_t, def_t, los: float, ball_y: float) -> dict:
    s = _snap_scene(off_t, def_t, los, ball_y, "shotgun", "spike")
    qb = s.by("QB")
    s.frame()
    while s.w.t < 1.6 - 1e-9:
        s.step()
        t = s.w.t
        _stand(s)
        qb.hold(0.3)
        q = max(0.0, min(1.0, (t - 0.7) / 0.2))
        s.ball = (qb.x + 1.4 * q, qb.y, 1.0 if t < 0.7 else max(0.15, 1.7 - 1.6 * q) if q < 1 else max(0.15, 0.9 * max(0.0, 1 - (t - 0.9) / 0.6)))
        if abs(t - 0.7) < DT / 2:
            s.w.mark("throw", player=None)
        if abs(t - 0.9) < DT / 2:
            s.w.mark("incomplete")
        s.frame()
    s.w.mark("end", how="spike")
    return s.export()


def penalty(off_t, def_t, los: float, ball_y: float, on_offense: bool, yards: int, seed, ctx=None) -> dict:
    """Mouchoir : un faux départ ou un hors-jeu quand c'est 5 yards, sinon l'action est arrêtée au contact."""
    rng = _rng("flag", *seed)
    s = _called_scene(los, ball_y, ctx, "penalty") if ctx is not None else _snap_scene(off_t, def_t, los, ball_y, "shotgun", "penalty")
    team = [b for b in (s.w.off if on_offense else s.w.dfn) if b.group in ("OL", "DL")]
    guilty = rng.choice(team) if team else None
    early = 0 < abs(yards) <= 5
    if not yards:                                                      # retard de jeu : personne n'a bougé
        guilty = None
    s.frame()
    while s.w.t < 1.7 - 1e-9:
        s.step()
        t = s.w.t
        for b in s.w.bodies:
            b.hold(0.4)
        if not early and yards:
            _stand(s)
        if guilty is not None and 0.2 < t < 0.8:
            guilty.steer(guilty.x0 + (1.0 if on_offense else -2.0), guilty.y0 + 0.4, factor=0.6)
        if abs(t - 0.6) < DT / 2:
            s.w.mark("flag", player=_pid(guilty), side="offense" if on_offense else "defense")
        s.frame()
    s.w.mark("end", how="penalty")
    return s.export()
