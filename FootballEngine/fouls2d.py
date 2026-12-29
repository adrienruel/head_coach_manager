"""
Pénalités. Deux familles :
- avant le snap (faux départ, hors-jeu : 5 yards) : le match les tire, `pick` leur donne un nom et la scène montre les deux équipes immobiles ;
- pendant l'action : `live` lit l'action qui vient d'être jouée. Moteur 2D : un holding ne se siffle que sur un bloqueur dépassé qui s'est vraiment accroché (res.holds),
  et l'arbitre n'en voit qu'une partie ; moteur abstrait : il arrive surtout quand un bloqueur est battu. Un coup sur le QB quand le rush arrive, un masque au
  plaquage. La faute est montrée sur cette action même (moteur 2D), mouchoir au sol ; Game._live_foul décide ensuite si elle revient, si elle compte, ou si la faute est refusée.
"""
from __future__ import annotations

import math
import random
from typing import Optional

NAMES = {"holding": "Holding", "opi": "Offensive pass interference", "false_start": "False start", "illegal_motion": "Illegal motion", "offside": "Offside", "encroachment": "Encroachment",
         "tripping": "Tripping", "roughing": "Roughing the passer", "facemask": "Facemask", "taunting": "Taunting", "unnecessary_roughness": "Unnecessary roughness", "unsportsmanlike": "Unsportsmanlike conduct"}
LIVE = ("holding", "opi", "tripping", "roughing", "facemask")        # fautes commises pendant l'action ; les autres arrêtent le jeu avant le snap
YARDS = {"holding": -10, "opi": -10, "tripping": 10, "roughing": 15, "facemask": 15}
BEATEN = 0.05                     # part de holdings en plus par point d'avantage du défenseur sur le bloqueur le plus en difficulté
BEATEN_BOUNDS = (0.35, 2.2)
HOLDING_REF = 1.0                 # calage : le total de pénalités reste celui voulu (Game : LIVE_FOUL_RATE), les refus de la défense compris
DEFENSE_REF = 1.0
P_REF = 0.0198                    # chance moyenne d'une faute de l'attaque par action (Game : LIVE_FOUL_RATE / 2) : une équipe indisciplinée ou un public hostile fait siffler plus souvent
CALLED = {"run": 0.24, "pass": 0.125}      # part des accrochages d'une demi-seconde que l'arbitre siffle ; plus il dure, plus il se voit


def _rng(*key) -> random.Random:
    return random.Random("foul|" + "|".join(str(k) for k in key))


def pick(on_offense: bool, yards: int, kind: Optional[str], seed):
    """(faute, course ou passe) d'après les yards déjà tirés ; `kind` : le type du jeu appelé quand on le connaît."""
    rng = _rng(*seed)
    kind = kind if kind in ("run", "pass") else rng.choice(("run", "pass"))
    return "false_start" if on_offense else rng.choice(("offside", "encroachment")), kind


def outcome(res):
    """(yards gagnés par l'attaque, ballon perdu). None : passe non attrapée ou jetée."""
    kind = getattr(res, "kind", "rush")
    if kind == "interception" or res.fumble_lost:
        return (res.yards if kind in ("rush", "complete", "scramble") else None), True
    return (None if kind in ("incomplete", "throwaway") else res.yards), False


def beaten(res, kind: str):
    """(bloqueur le plus en difficulté de l'action, son vis-à-vis, avantage du défenseur en points)."""
    duels = [d for d in (res.matchups or {}).get("duels") or () if d.get("offense")]
    if not duels:
        return None, None, 0.0
    d = min(duels, key=lambda d: d["edge"] if kind == "run" else -d["edge"])
    return d["offense"], d["defense"], -d["edge"] if kind == "run" else d["edge"]


def live(res, kind: str, rng, p_offense: float, p_defense: float, to_goal: float):
    """(faute, yards) commise pendant cette action, ou None. Un seul tirage quand il ne se passe rien."""
    u, how, holds = rng.random(), getattr(res, "kind", "rush"), getattr(res, "holds", None)
    if getattr(res, "dpi", False):                              # l'interférence de la défense est déjà tirée par le moteur
        return None
    hurried = "pressure" in res.flags or how == "sack"
    if holds is not None:                                       # moteur 2D : l'accrochage a eu lieu à l'écran, reste à savoir si l'arbitre l'a vu
        for h in holds:
            if rng.random() < min(0.9, CALLED[h["kind"]] * h["for"] / 0.5 * p_offense / P_REF):
                res.called = h
                return "holding", YARDS["holding"]
        p_offense = p_offense * 0.35 if how == "complete" and res.air_yards >= 5 else 0.0          # il ne reste que l'interférence de l'attaque
    p_off = p_offense * HOLDING_REF * max(BEATEN_BOUNDS[0], min(BEATEN_BOUNDS[1], (1.35 if hurried else 0.9) + BEATEN * beaten(res, kind)[2]))
    if u < p_off:
        foul = "opi" if holds is not None or how == "complete" and res.air_yards >= 5 and rng.random() < 0.35 else "holding"
        return foul, YARDS[foul]
    tackled = how in ("rush", "complete", "scramble") and res.yards < to_goal
    p_def = p_defense * DEFENSE_REF * (1.6 if kind == "pass" and hurried else 1.0 if tackled else 0.4)
    if u >= p_off + p_def:
        return None
    if kind == "pass" and how != "scramble" and hurried:        # le QB n'est brutalisé que si le rush est arrivé jusqu'à lui
        foul = "roughing"
    elif not tackled:                                           # ni QB touché ni porteur plaqué : pas de faute de contact à siffler
        return None
    else:
        foul = "tripping" if rng.random() < 0.4 else "facemask"
    return foul, YARDS[foul]


def show(res, foul: str, kind: str) -> Optional[str]:
    """Montre la faute sur la trace de l'action (s'il y en a une) et rend le nom du fautif."""
    t, seen = getattr(res, "trace", None), getattr(res, "called", None)
    if foul == "holding" and seen is not None:                  # c'est ce bloqueur, à cet instant : rien à mettre en scène, la trace le montre déjà
        ids = [p["id"] for p in t["players"]] if t is not None and t.get("frames") else []
        if seen["by"].id in ids:
            _mark(t, foul, ids.index(seen["by"].id), ids.index(seen["on"].id) if seen["on"].id in ids else None, min(len(t["frames"]) - 2, int(round((seen["t"] + 0.2) / t["dt"]))))
            t["scene"] = "foul"
        return seen["by"].name
    if t is not None and t.get("frames"):
        if not BUILD[foul](t):
            (_on_passer if foul == "roughing" else _plain_mark)(t, foul)
        t["scene"] = "foul"
        m = next((m for m in t["marks"] if m["type"] == "foul"), None)
        who = next((p for p in t["players"] if m and p["id"] == m["player"]), None)
        if who and who["name"]:
            return who["name"]
    if foul == "holding":
        return beaten(res, kind)[0]
    if foul == "opi":
        return res.target.name if res.target is not None else None
    who = getattr(res, "tackler", None) or getattr(res, "defender", None)
    return who.name if who is not None else beaten(res, kind)[1]


def _on_passer(t, foul: str):
    """Coup sur le QB impossible à mettre en scène (sack, rusher trop loin) : le mouchoir va quand même au défenseur le plus proche de lui."""
    pl, n = t["players"], len(t["frames"])
    th = next((m for m in t["marks"] if m["type"] in ("throw", "sack")), None)
    k = max(1, min(n - 2, int(round(th["t"] / t["dt"])) + 3 if th else n - 3))
    q = next((i for i, p in enumerate(pl) if p["group"] == "QB" and p["team"] == "O"), None)
    rush = [i for i, p in enumerate(pl) if p["team"] == "D"]
    if q is not None and rush:
        _mark(t, foul, min(rush, key=lambda i: _dist(_xy(t, k, i), _xy(t, k, q))), q, k)


def _plain_mark(t, foul: str):
    """Aucun geste ne s'y prête : le mouchoir tombe là où deux adversaires sont au contact, près du ballon."""
    pl, n = t["players"], len(t["frames"])
    k = max(1, min(n - 2, n // 2 if foul in ("holding", "opi") else n - 3))
    groups = {"holding": ("OL",), "opi": ("WR", "TE")}.get(foul)
    mine = [i for i, p in enumerate(pl) if p["team"] == ("O" if foul in ("holding", "opi") else "D") and (groups is None or p["group"] in groups)]
    other = [i for i, p in enumerate(pl) if p["team"] == ("D" if foul in ("holding", "opi") else "O")]
    if not mine or not other:
        return
    span = range(k, min(n, k + 5)) if foul == "holding" else (k,)          # holding : une paire qui reste au contact, pas deux joueurs qui se croisent
    a, b = min(((i, j) for i in mine for j in other), key=lambda ij: max(_dist(_xy(t, f, ij[0]), _xy(t, f, ij[1])) for f in span))
    _mark(t, foul, a, b, k)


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
    hit = next((m for m in t["marks"] if m["type"] == "contact"), end)      # le contact (même si le porteur finit en touche), pas la fin de la chute : le mouchoir part pendant que le porteur tombe
    if hit is None:
        return False
    k = max(2, min(n - 2, int(round(hit["t"] / t["dt"])) + 1))
    ball = [v / t["scale"] for v in t["ball"][k][:2]]
    c = min((i for i, p in enumerate(pl) if p["team"] == "O"), key=lambda i: _dist(_xy(t, k, i), ball))
    d = min((i for i, p in enumerate(pl) if p["team"] == "D"), key=lambda i: _dist(_xy(t, k, i), _xy(t, k, c)))
    if _dist(_xy(t, k, d), _xy(t, k, c)) > 2.0:
        return False
    _mark(t, kind, d, c, k, 0.1)
    return True


BUILD = {"holding": _holding, "opi": _opi, "roughing": _roughing, "facemask": lambda t: _at_tackle(t, "facemask"), "tripping": lambda t: _at_tackle(t, "tripping")}


def text(ev) -> Optional[str]:
    """« Holding on LT JONES (10 yards), the play comes back. » None si l'événement n'a pas de faute nommée."""
    foul = next((f[5:] for f in ev.flags if f.startswith("foul_")), None) or next((f for f in ev.flags if f in ("illegal_motion", "false_start")), None)
    if foul not in NAMES:
        return None
    who = (ev.players or {}).get("fouler")
    if not who:
        m = next((m for m in (ev.trace or {}).get("marks", ()) if m["type"] in ("foul", "flag") and m.get("player")), None)
        who = next((p for p in ev.trace["players"] if p["id"] == m["player"]), None) if m else None
    side = "the offense" if ev.result == "offense_penalty" else "the defense"
    out = f"{NAMES[foul]} on {who['name'].replace('  ', ' ') if who and who['name'] else side}: {abs(ev.yards)} yard{'s' if abs(ev.yards) != 1 else ''}"
    if "tacked_on" in ev.flags:
        return out + " added to the end of the play, automatic 1st down."
    return out + (", automatic 1st down." if ev.first_down else f", {_wiped(ev)}." if foul in LIVE and ev.result == "offense_penalty" else ".")


def _wiped(ev) -> str:
    """Ce que la faute efface."""
    w = (ev.matchups or {}).get("wiped") or {}
    name = {"rush": "run", "scramble": "scramble", "complete": "catch"}.get(w.get("result"))
    if name and w.get("touchdown"):
        return f"wiping out a {w['yards']}-yard touchdown {name}"
    return f"wiping out a {w['yards']}-yard {name}" if name and w.get("yards", 0) >= 8 else "the play comes back"
