"""
Noyau spatial du moteur 2D (phase 2D-B) : corps en mouvement, attributs physiques dérivés, steering, poursuite, plaquage, trace.

Cinématique seulement (pas de physique articulée) : la position dit QUI est au contact et QUAND, le contact lui-même reste un tirage pondéré
par les attributs. Pas de temps DT = 0,1 s. Tout l'aléatoire passe par le rng fourni : même graine, même action.

Attributs dérivés (aucune donnée à migrer, cf. todo 2D-0) :
    vitesse max  6,5 yd/s à speed 60 -> 10,5 yd/s à speed 99 ;
    accélération  speed + agilité (agility), moins la masse (size) ;
    fatigue      déjà incluse dans Player.__getitem__ (tired), donc dans la vitesse.

Bac à sable : python -m FootballEngine.sim2d [équipe_attaque] [équipe_défense] [essais]
    un running back lancé vers l'en-but contre un safety qui part avec un angle : la vitesse décide, l'angle aussi.
"""
import math
import random
import sys
from typing import List, Optional, Tuple

from FootballEngine.geometry import FIELD_W, clamp

DT = 0.1
CONTACT = 1.0                 # rayon de contact (yards) : un plaquage peut être tenté
SCALE_TRACE = 10              # trace stockée en décimètres (entiers)


def max_speed(p) -> float:
    if p is None:
        return 7.0
    sp = p["speed"]
    return clamp(6.5 + 4.0 * (sp - 60.0) / 39.0, 4.8, 10.8)


def acceleration(p) -> float:
    """yd/s² : un receveur explosif ~8-9, un offensive lineman ~5."""
    if p is None:
        return 7.0
    agile = max(p["agility"], 0.6 * p["speed"]) if p.a.get("agility", 10) > 15 else 0.8 * p["speed"]
    return clamp(5.6 + 0.06 * (p["speed"] - 60.0) + 0.03 * (agile - 60.0) - 0.015 * (p["size"] - 80.0), 4.5, 11.0)


BACK_LINE, EDGE = 109.2, 0.7      # où s'arrête un joueur qui reste dans le terrain : fond de l'en-but, lignes de touche


class Body:
    """Un joueur sur le terrain pendant une action."""
    __slots__ = ("p", "team", "label", "group", "x", "y", "vx", "vy", "vmax", "acc", "state", "job", "stun", "pair", "route", "wp",
                 "settle", "react", "info", "idx", "x0", "y0", "side", "hist", "px", "py", "inside", "drag", "slow")

    def __init__(self, p, team: str, label: str, group: str, x: float, y: float, side: int = 0):
        self.p, self.team, self.label, self.group = p, team, label, group
        self.x, self.y, self.vx, self.vy = x, y, 0.0, 0.0
        self.px, self.py = x, y      # position au pas précédent (contact continu : deux joueurs ne se traversent pas)
        self.x0, self.y0, self.side = x, y, side
        self.inside = False          # route ou couverture : il freine avant la ligne de touche et la ligne de fond
        self.vmax, self.acc = max_speed(p), acceleration(p)
        self.state = "idle"          # block, engaged, rush, route, cover, zone, pursue, carrier, down, done
        self.job = None              # geometry.Job (défense)
        self.drag, self.slow = 0.0, 1.0      # porteur accroché par un défenseur encore bloqué : temps restant, et part de sa vitesse qu'il garde
        self.stun = 0.0              # temps restant où le joueur est gêné (plaquage manqué, chute)
        self.pair = None             # duel de blocage en cours
        self.route: List[Tuple[float, float]] = []
        self.wp = 0
        self.settle = False
        self.react = 0.0             # temps de réaction propre (lecture, retard en couverture)
        self.info = {}               # notes libres (cible de blocage, temps de lecture...)
        self.idx = 0
        self.hist: List[Tuple[float, float]] = []      # positions passées (couverture individuelle avec retard)

    @property
    def speed(self) -> float:
        return math.hypot(self.vx, self.vy)

    def attr(self, key: str) -> float:
        return self.p[key] if self.p is not None else 60.0

    def dist(self, other) -> float:
        return math.hypot(self.x - other.x, self.y - other.y)

    def dist_to(self, x: float, y: float) -> float:
        return math.hypot(self.x - x, self.y - y)

    def steer(self, tx: float, ty: float, factor: float = 1.0, arrive: bool = True, acc_mult: float = 1.0, v_end: Optional[float] = None):
        """
        Accélère vers la vitesse voulue (direction de la cible) dans la limite de l'accélération, puis avance d'un pas.
        arrive : freine pour s'arrêter sur le point ; v_end : vitesse voulue en passant le point (cassure d'une route).
        """
        dx, dy = tx - self.x, ty - self.y
        d = math.hypot(dx, dy)
        vmax = self.vmax * factor * (0.35 if self.stun > 0 else 1.0)
        brake = 2.0 * 0.9 * self.acc * acc_mult * d
        if arrive:
            want = min(vmax, math.sqrt(brake), vmax * d / 0.6)
        elif v_end is not None:
            want = min(vmax, math.sqrt(v_end * v_end + brake))
        else:
            want = vmax
        if d > 1e-6:
            wx, wy = dx / d * want, dy / d * want
        else:
            wx = wy = 0.0
        self._accelerate(wx, wy, vmax, acc_mult)

    def drift(self, wx: float, wy: float, acc_mult: float = 1.0):
        """Va dans une direction (vitesse voulue en yd/s) plutôt que vers un point."""
        self._accelerate(wx, wy, self.vmax * (0.35 if self.stun > 0 else 1.0), acc_mult)

    def _hold_lines(self, wx, wy, acc_mult):
        """Vitesse voulue ramenée à ce qui lui permet encore de s'arrêter avant la ligne de fond ou la ligne de touche."""
        k = 1.2 * self.acc * acc_mult                            # de la marge : il tourne en même temps qu'il freine
        room = BACK_LINE - self.x
        if room < 8.0 and wx > 0.0:
            wx = min(wx, math.sqrt(k * room)) if room > 0.0 else -1.0
        room = FIELD_W - EDGE - self.y if wy > 0.0 else self.y - EDGE
        if room < 8.0 and wy:
            cap = math.sqrt(k * room) if room > 0.0 else -1.0
            wy = max(wy, -cap) if wy < 0.0 else min(wy, cap)
        return wx, wy

    def _accelerate(self, wx, wy, vmax, acc_mult):
        if self.drag > 0.0:
            wx, wy, vmax = wx * self.slow, wy * self.slow, vmax * self.slow
            self.drag -= DT
        if self.inside:
            wx, wy = self._hold_lines(wx, wy, acc_mult)
        ax, ay = wx - self.vx, wy - self.vy
        a = math.hypot(ax, ay)
        lim = self.acc * acc_mult * DT
        if a > lim:
            ax, ay = ax / a * lim, ay / a * lim
        self.vx += ax
        self.vy += ay
        s = math.hypot(self.vx, self.vy)
        if s > vmax:
            self.vx, self.vy = self.vx / s * vmax, self.vy / s * vmax
        self.px, self.py = self.x, self.y
        self.x += self.vx * DT
        self.y += self.vy * DT
        if self.stun > 0:
            self.stun = max(0.0, self.stun - DT)

    def place(self, x: float, y: float):
        """Déplacement imposé (joueur tenu dans un bloc, porté par le duel)."""
        self.px, self.py = self.x, self.y
        self.vx, self.vy = (x - self.x) / DT, (y - self.y) / DT
        self.x, self.y = x, y

    def hold(self, damp: float = 0.5):
        self.vx *= damp
        self.vy *= damp
        self.px, self.py = self.x, self.y
        self.x += self.vx * DT
        self.y += self.vy * DT
        if self.stun > 0:
            self.stun = max(0.0, self.stun - DT)


def closest_approach(a: Body, b: Body) -> float:
    """Distance minimale entre deux corps pendant le dernier pas (évite qu'ils se croisent entre deux pas de 0,1 s)."""
    rx0, ry0 = a.px - b.px, a.py - b.py
    rx1, ry1 = a.x - b.x, a.y - b.y
    dx, dy = rx1 - rx0, ry1 - ry0
    dd = dx * dx + dy * dy
    t = 0.0 if dd < 1e-9 else clamp(-(rx0 * dx + ry0 * dy) / dd, 0.0, 1.0)
    return math.hypot(rx0 + dx * t, ry0 + dy * t)


def intercept_point(chaser: Body, tx: float, ty: float, tvx: float, tvy: float, lead: float = 1.0, horizon: float = 3.0) -> Tuple[float, float]:
    """Point d'interception approché : où sera la cible quand on l'atteint (lead < 1 = angle de poursuite moins bon)."""
    t = math.hypot(tx - chaser.x, ty - chaser.y) / max(chaser.vmax, 1.0)
    for _ in range(3):
        tt = min(t, horizon) * lead
        px, py = tx + tvx * tt, ty + tvy * tt
        t = math.hypot(px - chaser.x, py - chaser.y) / max(chaser.vmax, 1.0)
    tt = min(t, horizon) * lead
    return tx + tvx * tt, ty + tvy * tt


def logistic(z: float) -> float:
    if z > 30:
        return 1.0
    if z < -30:
        return 0.0
    return 1.0 / (1.0 + math.exp(-z))


# ----------------------------------------------------------------------------- trace (positions dans le temps)
STYLE_GAP = 7                 # écart entre trucking et agility à partir duquel un porteur a un style marqué


def carry_style(b: "Body") -> str:
    """Comment ce joueur court ballon en main, pour les gestes montrés en 3D : power (épaule, bras tendu), shifty (crochet, tour sur lui-même) ou "" (les deux). Rien pour les lignes."""
    if b.p is None or b.group in ("OL", "DL", "LS", "K", "P"):
        return ""
    gap = b.attr("trucking") - b.attr("agility")
    return "power" if gap >= STYLE_GAP else "shifty" if gap <= -STYLE_GAP else ""


# Le rythme montré : la simulation fait partir tout le monde trop vite (ballon lancé à 2,2 s, course finie à 2,7 s). Le début de l'action est étiré à l'image, de moins en moins :
# quand les joueurs sont lancés, le temps montré est le temps joué. Rien de ce qui est simulé ne change.
SLOW_BY, SLOW_FADE = 0.65, 1.7


def shown_time(t: float) -> float:
    return t + SLOW_BY * (1.0 - math.exp(-t / SLOW_FADE)) if t > 0 else t


def _played_time(s: float) -> float:
    lo, hi = max(0.0, s - SLOW_BY), s
    for _ in range(24):
        mid = (lo + hi) / 2.0
        lo, hi = (mid, hi) if shown_time(mid) < s else (lo, mid)
    return (lo + hi) / 2.0


def slowed(trace: dict) -> dict:
    """La trace au rythme montré : images rééchantillonnées, moments clés et duels déplacés avec elles."""
    def at(rows, s, ball=False):
        x = min(len(rows) - 1.0, _played_time(s) / DT)
        k = min(len(rows) - 2, int(x))
        u = 1.0 if ball and k == 0 and x > 0 else x - k             # le snap : au sol, puis dans les mains, pas entre les deux
        return [int(round(a + (b - a) * u)) for a, b in zip(rows[k], rows[k + 1])]
    if len(trace["frames"]) < 2:
        return trace
    n = int(round(shown_time((len(trace["frames"]) - 1) * DT) / DT))
    move = lambda t: None if t is None else round(shown_time(t), 1)      # noqa: E731
    out = dict(trace, frames=[at(trace["frames"], k * DT) for k in range(n + 1)], ball=[at(trace["ball"], k * DT, True) for k in range(n + 1)],
               marks=[{**m, "t": move(m["t"]), **({"to": move(m["to"])} if m["type"] == "clutch" and isinstance(m.get("to"), (int, float)) else {})} for m in trace["marks"]])
    if trace.get("duels"):
        out["duels"] = [[d[0], d[1], move(d[2]), move(d[3])] + list(d[4:]) for d in trace["duels"]]
    return out


class Recorder:
    """Positions de tous les corps à chaque pas + ballon + moments clés ; rien n'est lu par la simulation (la trace ne change jamais le résultat)."""

    def __init__(self, bodies: List[Body], los: float, ball_y: float, on: bool = True):
        self.on = on
        self.bodies = bodies
        self.frames: List[List[int]] = []
        self.ball: List[List[int]] = []
        self.marks: List[dict] = []
        self.helps: list = []                  # seconds bloqueurs des prises à deux
        self.duels: list = []                  # duels de blocage du monde simulé (plays2d.World.duels), lus à la fin seulement
        self.los, self.ball_y = los, ball_y

    def frame(self, bx: float, by: float, bz: float = 0.0):
        if not self.on:
            return
        row = []
        for b in self.bodies:
            row.append(int(round(b.x * SCALE_TRACE)))
            row.append(int(round(b.y * SCALE_TRACE)))
        self.frames.append(row)
        self.ball.append([int(round(bx * SCALE_TRACE)), int(round(by * SCALE_TRACE)), int(round(bz * SCALE_TRACE))])

    def first(self):
        """Image du snap : chacun à sa place, le ballon au centre."""
        self.frames.append([int(round(v * SCALE_TRACE)) for b in self.bodies for v in (b.x0, b.y0)])
        self.ball.append([int(round(self.los * SCALE_TRACE)), int(round(self.ball_y * SCALE_TRACE)), 0])

    def run_up(self, body, start, step: float, speed: float) -> List[List[int]]:
        """Images d'avant-snap d'un seul joueur qui court de `start` à sa place au snap : il démarre, passe derrière la ligne, et arrive lancé."""
        dist = math.hypot(body.x0 - start[0], body.y0 - start[1])
        n = max(3, int(math.ceil(dist / speed / step)) + 1)
        base = getattr(self, "presnap", None) or []            # une motion d'un autre joueur est déjà enregistrée : les deux courses finissent ensemble, au snap
        still = [int(round(v * SCALE_TRACE)) for b in self.bodies for v in (b.x0, b.y0)]
        rows = [list(r) for r in ([base[0]] * max(0, n + 1 - len(base)) + base if base else [still] * (n + 1))]
        i = next(k for k, b in enumerate(self.bodies) if b is body)
        for r in rows[:len(rows) - n - 1]:
            r[2 * i], r[2 * i + 1] = int(round(start[0] * SCALE_TRACE)), int(round(start[1] * SCALE_TRACE))
        for k, r in enumerate(rows[len(rows) - n - 1:]):
            u = (k / n) ** 1.35                                   # départ arrêté, vitesse de croisière à la fin
            dip = 1.6 * math.sin(math.pi * u) * (1.0 if dist > 8.0 else 0.4)
            r[2 * i] = int(round((start[0] + (body.x0 - start[0]) * u - dip) * SCALE_TRACE))
            r[2 * i + 1] = int(round((start[1] + (body.y0 - start[1]) * u) * SCALE_TRACE))
        return rows

    def mark(self, kind: str, t: float, **kw):
        if self.on:
            self.marks.append({"t": round(t, 1), "type": kind, **kw})

    def export(self, slow: bool = False) -> Optional[dict]:
        if not self.on:
            return None
        out = {"dt": DT, "scale": SCALE_TRACE, "los": self.los, "ball_y": round(self.ball_y, 2),
                "players": [{"id": b.p.id if b.p is not None else None, "name": b.p.name if b.p is not None else "", "team": b.team,
                             "label": b.label, "group": b.group, "style": carry_style(b)} for b in self.bodies],
                "frames": self.frames, "ball": self.ball, "marks": self.marks}
        if getattr(self, "presnap", None):                      # motion : images avant le snap (0,3 s), sans effet sur la simulation
            out["presnap"] = self.presnap
        if self.duels:                                          # [bloqueur, défenseur, début, fin (None : jusqu'au bout), écart (> 0 : le bloqueur domine), 1 si le défenseur s'est dégagé]
            at = {id(b): i for i, b in enumerate(self.bodies)}
            out["duels"] = [[at[id(p.b)], at[id(p.d)], round(p.t0, 1), None if p.t1 is None else round(p.t1, 1), int(round(p.edge)), int(p.won == "d")]
                            for p in self.duels if id(p.b) in at and id(p.d) in at]
            out["duels"] += [[at[id(b)], at[id(d)], round(t0, 1), None if t1 is None else round(t1, 1), int(round(p.edge)), 0]
                             for b, d, t0, t1, p in self.helps if id(b) in at and id(d) in at and (t1 is None or t1 - t0 > 0.05)]
        return slowed(out) if slow else out


# ----------------------------------------------------------------------------- bac à sable
def chase(runner, pursuer, rng, start_gap: float = 8.0, angle_deg: float = 35.0, field_x: float = 40.0):
    """
    Un porteur part à pleine vitesse vers l'en-but (x = 100) ; un poursuivant part à `start_gap` yards avec un angle. Retourne
    (rattrapé ?, x final, temps). Sert à vérifier que la vitesse et l'angle décident (tests unitaires et bac à sable).
    """
    r = Body(runner, "O", "RB", runner.position if runner else "RB", field_x, FIELD_W / 2)
    a = math.radians(angle_deg)
    d = Body(pursuer, "D", "S", pursuer.position if pursuer else "S", field_x + start_gap * math.cos(a), FIELD_W / 2 + start_gap * math.sin(a))
    r.vx = r.vmax * 0.6
    t = 0.0
    while t < 15.0:
        t += DT
        r.drift(r.vmax, 0.0)
        px, py = intercept_point(d, r.x, r.y, r.vx, r.vy, lead=0.9)
        d.steer(px, py, arrive=False)
        if closest_approach(r, d) < CONTACT:
            return True, r.x, t
        if r.x >= 100.0:
            return False, 100.0, t
    return False, r.x, t


def _sandbox(argv):
    from FootballEngine import roster
    off_name = argv[0] if argv else "Patriots"
    def_name = argv[1] if len(argv) > 1 else "Chiefs"
    n = int(argv[2]) if len(argv) > 2 else 200
    rb = roster.load_team(off_name).best("RB")
    rng = random.Random(1)
    print(f"Carrier: {rb.name} ({off_name}, speed {rb['speed']:.0f}, {max_speed(rb):.2f} yds/sec, acc. {acceleration(rb):.1f} yd/s²)")
    for s in roster.load_team(def_name).players.get("S", [])[:3]:
        print(f"  contre {s.name} (speed {s['speed']:.0f}, {max_speed(s):.2f} yd/s)")
        for angle in (15, 35, 60):
            caught, xs = 0, []
            for _ in range(n):
                c, x, _t = chase(rb, s, rng, start_gap=rng.uniform(6, 10), angle_deg=angle + rng.uniform(-8, 8))
                caught += c
                xs.append(x)
            print(f"    angle {angle:>2}° : recovered {caught / n:5.1%}, avg gain {sum(xs) / n - 40:5.1f} yards")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    _sandbox(sys.argv[1:])
