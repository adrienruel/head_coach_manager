"""
Pénalités à l'écran (moteur 2D, trace seulement). Le match décide avant l'action qu'il y a une pénalité, contre qui et de combien de yards ; ici on lui donne
un nom qui va avec ces yards et on la montre là où elle arrive : un holding, une obstruction, un coup sur le QB se voient PENDANT une vraie action du moteur, qui va
au bout avec le mouchoir au sol. Cette action ne compte pas. Chaque scène a son propre hasard : le match est le même avec ou sans elle.
"""
from __future__ import annotations

import math
import random
from typing import Optional

from FootballEngine import plays2d as P
from FootballEngine import resolve as R
from FootballEngine.playbook import BLITZES, COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS

NAMES = {"holding": "Holding", "opi": "Offensive pass interference", "false_start": "False start", "illegal_motion": "Illegal motion", "offside": "Offside", "encroachment": "Encroachment",
         "tripping": "Tripping", "roughing": "Roughing the passer", "facemask": "Facemask"}
LIVE = ("holding", "opi", "tripping", "roughing", "facemask")        # fautes commises pendant l'action ; les autres arrêtent le jeu avant le snap
TRIES = 30
RUNS = ("inside_left", "inside_right", "inside_center", "outside_left", "outside_right")
PASSES = ("intermediate", "curl", "dig", "out", "flood", "stick", "short")


def _rng(*key) -> random.Random:
    return random.Random("foul|" + "|".join(str(k) for k in key))


def pick(on_offense: bool, yards: int, kind: Optional[str], seed):
    """(faute, course ou passe) d'après les yards déjà tirés ; `kind` : le type du jeu appelé quand on le connaît."""
    rng = _rng(*seed)
    kind = kind if kind in ("run", "pass") else rng.choice(("run", "pass"))
    n = abs(yards)
    if on_offense:
        return ("false_start" if n <= 5 else "opi" if kind == "pass" and rng.random() < 0.2 else "holding"), kind
    return (rng.choice(("offside", "encroachment")) if n <= 5 else "tripping" if n <= 10 else "roughing" if kind == "pass" else "facemask"), "run" if 5 < n <= 10 else kind


def _xy(t, k, i):
    f, s = t["frames"][k], t["scale"]
    return f[2 * i] / s, f[2 * i + 1] / s


def _put(t, k, i, x, y):
    f, s = t["frames"][k], t["scale"]
    f[2 * i], f[2 * i + 1] = int(round(x * s)), int(round(y * s))


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _mark(t, kind, who, on, k, flag_after=0.3):
    dt, pl = t["dt"], t["players"]
    t["marks"].append({"t": round(k * dt, 1), "type": "foul", "foul": kind, "player": pl[who]["id"], "on": pl[on]["id"] if on is not None else None})
    t["marks"].append({"t": round(min(k * dt + flag_after, (len(t["frames"]) - 1) * dt), 1), "type": "flag", "player": pl[who]["id"], "side": "offense" if pl[who]["team"] == "O" else "defense"})
    t["marks"].sort(key=lambda m: m["t"])


def _holding(t) -> bool:
    """Le défenseur bloqué qui allait gêner le porteur : son bloqueur l'agrippe une seconde, puis il repart, trop tard."""
    n, dt, pl = len(t["frames"]), t["dt"], t["players"]
    hold = 9
    best = None
    for d in (i for i, p in enumerate(pl) if p["team"] == "D" and p["group"] in ("DL", "LB")):
        if _dist(_xy(t, n - 1, d), [v / t["scale"] for v in t["ball"][-1][:2]]) < 2.2:           # il finit au plaquage : on ne le retient pas
            continue
        for o in (i for i, p in enumerate(pl) if p["group"] == "OL"):
            for k in range(6, n - hold - 6):
                a, b = _xy(t, k, d), _xy(t, k, o)
                if _dist(a, b) > 1.35:
                    continue
                ball = [v / t["scale"] for v in t["ball"][min(n - 1, k + 5)][:2]]
                score = _dist(a, ball) + 0.03 * k
                if best is None or score < best[0]:
                    best = (score, k, o, d)
    if best is None:
        return False
    _, k, o, d = best
    ux, uy = _xy(t, k, d)[0] - _xy(t, k, o)[0], _xy(t, k, d)[1] - _xy(t, k, o)[1]
    m = math.hypot(ux, uy) or 1.0
    ux, uy = ux / m * 0.72, uy / m * 0.72
    path = [_xy(t, j, d) for j in range(n)]
    x, y = path[k]
    for j in range(k, n):
        ox, oy = _xy(t, j, o)
        if j <= k + hold:                                        # accrochés l'un à l'autre
            tx, ty, step = ox + ux, oy + uy, 0.55
        else:                                                    # lâché : il rejoint sa trajectoire, une course normale au plus
            tx, ty, step = path[j][0], path[j][1], 0.55
        g = math.hypot(tx - x, ty - y)
        if g > step:
            tx, ty = x + (tx - x) / g * step, y + (ty - y) / g * step
        x, y = tx, ty
        _put(t, j, d, x, y)
    _mark(t, "holding", o, d, k + 1)
    return True


def _throw(t):
    return next((m for m in t["marks"] if m["type"] == "throw"), None)


def _opi(t) -> bool:
    """Le receveur repousse son défenseur juste avant l'arrivée du ballon."""
    got = next((m for m in t["marks"] if m["type"] in ("catch", "incomplete", "drop")), None)
    if _throw(t) is None or got is None:
        return False
    pl, k = t["players"], max(1, int(round(got["t"] / t["dt"])) - 5)
    ball = [v / t["scale"] for v in t["ball"][min(len(t["ball"]) - 1, k + 5)][:2]]
    w = min((i for i, p in enumerate(pl) if p["group"] in ("WR", "TE") and p["team"] == "O"), key=lambda i: _dist(_xy(t, k, i), ball))
    d = min((i for i, p in enumerate(pl) if p["team"] == "D"), key=lambda i: _dist(_xy(t, k, i), _xy(t, k, w)))
    if _dist(_xy(t, k, d), _xy(t, k, w)) > 1.9:
        return False
    _mark(t, "opi", w, d, k)
    return True


def _roughing(t) -> bool:
    """Un rusher frappe le QB après le lancer."""
    th = _throw(t)
    if th is None:
        return False
    pl, dt, n = t["players"], t["dt"], len(t["frames"])
    k0 = int(round(th["t"] / dt))
    q = next(i for i, p in enumerate(pl) if p["group"] == "QB")
    d = min((i for i, p in enumerate(pl) if p["team"] == "D" and p["group"] in ("DL", "LB")), key=lambda i: _dist(_xy(t, k0, i), _xy(t, k0, q)))
    gap = _dist(_xy(t, k0, d), _xy(t, k0, q))
    steps = max(5, int(math.ceil(gap / 0.75)))
    if gap > 6.5 or k0 + steps + 8 > n:
        return False
    x0, y0 = _xy(t, k0, d)
    qx, qy = _xy(t, k0, q)
    m = max(gap, 1e-6)
    ex, ey = qx + (x0 - qx) / m * 0.55, qy + (y0 - qy) / m * 0.55
    for j in range(k0, n):
        u = min(1.0, (j - k0) / steps)
        _put(t, j, d, x0 + (ex - x0) * u, y0 + (ey - y0) * u)
        _put(t, j, q, qx, qy)
    _mark(t, "roughing", d, q, k0 + steps, 0.25)
    return True


def _at_tackle(t, kind) -> bool:
    """Faute du plaqueur sur le porteur, au moment du plaquage (masque, croche-pied)."""
    n, pl = len(t["frames"]), t["players"]
    end = next((m for m in t["marks"] if m["type"] in ("end", "tackle") and m.get("how", "tackled") == "tackled"), None)
    if end is None:
        return False
    k = max(2, min(n - 2, int(round(end["t"] / t["dt"]))))
    ball = [v / t["scale"] for v in t["ball"][k][:2]]
    c = min((i for i, p in enumerate(pl) if p["team"] == "O"), key=lambda i: _dist(_xy(t, k, i), ball))
    d = min((i for i, p in enumerate(pl) if p["team"] == "D"), key=lambda i: _dist(_xy(t, k, i), _xy(t, k, c)))
    if _dist(_xy(t, k, d), _xy(t, k, c)) > 2.0:
        return False
    _mark(t, kind, d, c, max(1, k - 2), 0.3)
    return True


BUILD = {"holding": _holding, "opi": _opi, "roughing": _roughing, "facemask": lambda t: _at_tackle(t, "facemask"), "tripping": lambda t: _at_tackle(t, "tripping")}


def play(off_t, def_t, los: float, ball_y: float, foul: str, kind: str, ctx, seed) -> Optional[dict]:
    """
    Une action du moteur 2D avec la faute dedans. ctx : (appel, formation, unité offensive, unité défensive, appel défensif) quand la pénalité tombe sur un jeu
    déjà appelé (le vôtre) : c'est lui qu'on voit ; sinon un jeu courant. None si aucun essai ne s'y prête.
    """
    from FootballEngine.scenes2d import _Untouched
    rng = _rng("play", *seed)
    with _Untouched(off_t, def_t):
        if ctx is not None and ctx[0].kind == kind:
            call, formation, off, dfn, dcall = ctx
            name, tag, cov, tags = call.play, call.tag if kind == "pass" else None, COVERAGES[dcall.coverage], dcall.tags
        else:
            off = R.build_off_unit(off_t, OFF_PERSONNEL["11"], None)
            dfn = R.build_def_unit(def_t, DEF_PERSONNEL["nickel"])
            name, tag, cov, tags, formation = None, None, COVERAGES["cover_3"], (None, None), "shotgun"
        for _ in range(TRIES):
            pid = name or rng.choice(RUNS if kind == "run" else PASSES)
            sub = random.Random(rng.random())
            if kind == "run":
                res = P.run_2d(off, dfn, RUN_PLAYS[pid], cov, tags, 70.0, 70.0, sub, formation=formation, los=los, ball_y=ball_y, record=True)
                ok = not res.fumble_lost and res.yards >= (1 if foul != "holding" else 3)
            else:
                res = P.pass_2d(off, dfn, PASS_CONCEPTS[pid], cov, BLITZES["none"], tag, tags, 70.0, 70.0, sub, 100 - los, formation=formation, ball_y=ball_y, record=True)
                ok = res.kind in (("complete", "incomplete") if foul == "roughing" else ("complete",))
            if not ok or res.trace is None or los + res.yards >= 100 or len(res.trace["frames"]) < 18:
                continue
            if BUILD[foul](res.trace):
                res.trace["scene"] = "foul"
                return res.trace
    return None


def text(ev) -> Optional[str]:
    """« Holding on LT JONES (10 yards), the play comes back. » None si l'événement n'a pas de faute nommée."""
    foul = next((f[5:] for f in ev.flags if f.startswith("foul_")), None) or next((f for f in ev.flags if f in ("illegal_motion", "false_start")), None)
    if foul not in NAMES:
        return None
    m = next((m for m in (ev.trace or {}).get("marks", ()) if m["type"] in ("foul", "flag") and m.get("player")), None)
    who = next((p for p in ev.trace["players"] if p["id"] == m["player"]), None) if m else None
    side = "the offense" if ev.result == "offense_penalty" else "the defense"
    out = f"{NAMES[foul]} on {who['name'] if who and who['name'] else side}: {abs(ev.yards)} yards"
    return out + (", automatic 1st down." if ev.first_down else ", the play comes back." if foul in LIVE and ev.result == "offense_penalty" else ".")
