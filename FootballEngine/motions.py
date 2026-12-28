"""
Motions : un joueur de l'attaque bouge avant le snap.

Un registre (comme les concepts de passe) : ajouter une motion = ajouter une entrée. Une motion est un chemin (profondeur, latéral) que suit un joueur choisi par son
étiquette d'alignement (X, Z, SL, SR, SL2, Y, Y2, H, RB, FB). Elle ne doit jamais avancer vers la ligne de mêlée (règle NFL : le joueur en motion est
parallèle à la ligne ou s'en éloigne au snap). Le moteur 2D (FootballEngine/presnap2d.py) la joue sur le terrain : le défenseur en homme suit, les zones se décalent ;
l'attaque en tire un indice homme / zone (look["motion"]) que les audibles liront ensuite.

Chemin : liste de waypoints (profondeur par rapport à la ligne, latéral). Profondeur négative = derrière la ligne. Latéral = yards depuis le ballon, positif du côté
où le joueur est aligné au départ, négatif de l'autre côté ; la chaîne "s" désigne son latéral de départ (retour à sa place).
"""
import random
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

MOTION_KEY = "motion:"                        # clé de maîtrise : « motion:<id> » (Players/playbook_mastery.csv)
TIMING_SKILL = "skill:motion:timing"          # assignation partagée : savoir bouger au bon moment, quelle que soit la motion

NOMINAL_SPEED = 8.0                           # yd/s d'un joueur moyen, pour fixer la durée de la motion (le snap part à heure fixe)
MOTION_MIN_T, MOTION_MAX_T = 1.0, 4.0         # durée du mouvement en secondes
HOLD_T = 1.0                                  # un « shift » se fige une seconde avant le snap
LATE_FROM = 66.0                              # maîtrise en dessous de laquelle le joueur part en retard
LATE_PER_POINT = 0.02                         # secondes de retard par point de maîtrise manquant
LATE_MAX = 1.2

PENALTY_BASE = 0.006                          # faux départ / motion illégale par jeu avec motion, joueur qui connaît la motion et staff discipliné
PENALTY_MAX = 0.05

DISGUISE_MIN, DISGUISE_MAX = 0.05, 0.25      # probabilité qu'un DC trompe la lecture (suivre en zone, ne pas suivre en homme), du plus faible au meilleur gameplanning

ANY = None


@dataclass(frozen=True)
class Motion:
    id: str
    name: str
    movers: Tuple[str, ...]                    # étiquettes du joueur qui bouge, par ordre de préférence
    path: Tuple[Tuple[float, object], ...]     # (profondeur, latéral | "s")
    kind: str = "motion"                       # motion : en mouvement au snap ; shift : bouge puis se fige
    speed: float = 0.7                         # part de la vitesse maximale du joueur
    reveal: float = 0.5                        # clarté de l'indice homme / zone (0 à 1)
    formations: Optional[Tuple[str, ...]] = ANY    # None = toutes
    kinds: Tuple[str, ...] = ("run", "pass")
    partner: Tuple[str, ...] = ()              # second joueur qui prend la place du premier (trade)
    text: str = ""
    drawn: bool = False                        # trajet dessiné par le joueur : le chemin est écrit en (profondeur, latéral) absolu, sans miroir
    like: str = ""                             # ... et la motion du livre qui lui ressemble : mêmes effets, même maîtrise, même souvenir pour la défense


NO_BACK = ("empty",)

MOTIONS: Dict[str, Motion] = {m.id: m for m in (
    Motion("jet", "Jet motion", ("SL", "SR", "SL2"), ((-3.2, 3.0), (-3.2, -8.0)), speed=0.85, reveal=0.8,
           text="A slot receiver crosses the formation at full speed behind the line: a man defender follows him, a zone does not."),
    Motion("fly", "Fly motion", ("Z", "X", "SL", "SR"), ((-2.0, 0.0), (-2.5, -12.0)), speed=0.95, reveal=0.9,
           text="A receiver sprints across the whole formation: the clearest read on man or zone."),
    Motion("orbit", "Orbit motion", ("RB", "FB"), ((-8.2, -1.0), (-7.5, -8.0)), speed=0.7, reveal=0.6, formations=("under_center", "pistol", "shotgun", "split_back", "heavy",
                                                                                                                    "ace", "offset_i", "i_form", "weak_i", "off_balanced", "wing", "trey", "twins", "doubles"), kinds=("pass",),
           text="The back swings behind the quarterback to the other side: the defense must decide who takes him."),
    Motion("short_in", "Short motion in", ("SL", "SR", "SL2"), ((-1.2, 4.0),), speed=0.5, reveal=0.35, text="A slot moves toward the ball: cheap look at how the defense adjusts."),
    Motion("short_out", "Short motion out", ("SL", "SR", "SL2"), ((-1.0, 12.5),), speed=0.5, reveal=0.35, text="A slot stretches the formation toward the sideline."),
    Motion("across", "Tight end across", ("Y", "Y2", "H"), ((-1.8, 2.0), (-1.8, -6.0)), speed=0.65, reveal=0.7, kinds=("run", "pass"),
           text="The tight end crosses behind the line: a linebacker or safety who follows shows man coverage."),
    Motion("bunch_shift", "Bunch shift", ("SL2", "SL"), ((-1.6, 11.0),), kind="shift", speed=0.5, reveal=0.2, formations=("trips", "bunch", "doubles", "twins", "trey", "empty"),
           text="A receiver shifts into a tighter set and stops: a new formation, almost no information."),
    Motion("trade", "Trade (swap sides)", ("SL",), ((-1.2, "swap"),), kind="shift", speed=0.65, reveal=0.65, partner=("SR", "SL2", "Z"), formations=("doubles", "twins", "trey", "empty", "trips"),
           text="Two receivers swap sides, then stop for a second (two men may not be moving at the snap): the defender who follows his man reveals the coverage."),
    Motion("return", "Return motion", ("SL", "SR", "SL2"), ((-1.4, -4.0), (-1.2, "s")), speed=0.6, reveal=0.5,
           text="A receiver goes in motion and comes back: a pure read, nothing changes in the formation."),
    Motion("rb_to_slot", "Back to the slot", ("RB",), ((-1.2, 9.0),), speed=0.7, reveal=0.6, formations=("under_center", "pistol", "shotgun", "split_back", "ace", "doubles", "twins", "trey"), kinds=("pass",),
           text="The running back leaves the backfield and lines up in the slot: a linebacker follows or the defense is stretched."),
    Motion("te_to_wing", "Tight end to the wing", ("Y", "Y2"), ((-1.6, 9.5),), speed=0.5, reveal=0.3, kinds=("run", "pass"),
           text="The tight end walks out to the wing: a run-strength look."),
)}


# ----------------------------------------------------------------------------- motion dessinée par le joueur
# « path:<étiquette>:<départ>;<point>;...[!] » : points (profondeur, latéral) depuis le ballon, latéral positif à gauche de l'attaque ; « ! » : il s'arrête une seconde avant le snap.
DRAWN = "path:"
MAX_POINTS = 3
LINE_FREE = -1.2                                # derrière la ligne : assez en retrait pour ne pas compter sur la ligne
_DRAWN: Dict[str, Motion] = {}


def drawn(label: str, points, stops: bool = False) -> str:
    """Identifiant d'une motion dessinée ; `points` : le départ, puis 1 à 3 points."""
    return f"{DRAWN}{label}:" + ";".join(f"{float(x):g},{float(y):g}" for x, y in points) + ("!" if stops else "")


def parse_drawn(motion_id: str):
    """(étiquette, points, s'arrête) d'une motion dessinée ; ValueError avec la raison."""
    try:
        _, label, body = motion_id.split(":", 2)
        stops = body.endswith("!")
        points = [tuple(float(v) for v in p.split(",")) for p in body.rstrip("!").split(";")]
    except ValueError:
        raise ValueError("unreadable motion")
    if not label or any(len(p) != 2 or not all(abs(v) < 60 for v in p) for p in points) or not 2 <= len(points) <= MAX_POINTS + 1:
        raise ValueError(f"a motion has 1 to {MAX_POINTS} points")
    path = points[1:]
    if any(not -12.0 <= x <= -0.4 for x, _ in path) or any(x > LINE_FREE for x, _ in path[:-1]):
        raise ValueError("the man in motion must stay behind the line")
    if any(abs(y) > 24.0 for _, y in path):
        raise ValueError("the man in motion must stay on the field")
    if not stops and (path[-1][0] > LINE_FREE or len(path) > 1 and path[-1][0] > path[-2][0] + 0.3 or len(path) == 1 and points[0][0] < LINE_FREE and path[0][0] > points[0][0] + 0.3):
        raise ValueError("he cannot be moving toward the line at the snap: end the path sideways or backward, or make him stop")
    return label, points, stops


def _like(label: str, points) -> str:
    """La motion du livre la plus proche, d'après qui bouge et où il va."""
    (_, y0), (x1, y1) = points[0], points[-1]
    crosses = y0 * y1 < 0 and abs(y1) > 1.0
    if label in ("RB", "FB"):
        return "rb_to_slot" if abs(y1) > 6.0 and x1 > -4.0 else "orbit"
    if abs(y1 - y0) < 1.5:
        return "return"
    if label in ("Y", "Y2", "H"):
        return "across" if crosses else "te_to_wing"
    if crosses:
        return "fly" if label in ("X", "Z") else "jet"
    return "short_in" if abs(y1) < abs(y0) else "short_out"


def get(motion_id: Optional[str]) -> Optional[Motion]:
    """Motion du livre ou dessinée ; None si elle n'existe pas."""
    if not motion_id:
        return None
    if motion_id in MOTIONS or not motion_id.startswith(DRAWN):
        return MOTIONS.get(motion_id)
    if motion_id not in _DRAWN:
        try:
            label, points, stops = parse_drawn(motion_id)
        except ValueError:
            return None
        like = MOTIONS[_like(label, points)]
        _DRAWN[motion_id] = Motion(motion_id, "Your motion", (label,), tuple(points[1:]), kind="shift" if stops else "motion", speed=like.speed, reveal=like.reveal,
                                   text=like.text, drawn=True, like=like.id)
    return _DRAWN[motion_id]


def book_id(motion_id: Optional[str]) -> Optional[str]:
    """La motion du livre qui porte ses effets, sa maîtrise et le souvenir de la défense."""
    m = get(motion_id)
    return motion_id if m is None else m.like or m.id


def mastery_key(motion_id: str) -> str:
    return f"{MOTION_KEY}{book_id(motion_id) or motion_id}"


def is_motion_key(key: str) -> bool:
    return key.startswith(MOTION_KEY)


def forward_free(m: Motion) -> bool:
    """Un chemin légal reste derrière la ligne (profondeur <= -0,5) : le joueur ne court jamais vers la ligne de mêlée."""
    return all(d <= -0.5 for d, _ in m.path)


def compatible(motion_id: str, formation: Optional[str], personnel: str, kind: str):
    """(ok, raison) : la motion existe, s'applique à ce type de jeu et à cet alignement. La présence du joueur est vérifiée au snap (presnap2d)."""
    m = get(motion_id)
    if m is None:
        return False, f"Unknown motion: {motion_id}"
    if kind not in m.kinds:
        return False, f"{m.name} is not allowed on a {kind}"
    if m.formations is not None and formation and formation not in m.formations:
        return False, f"{m.name} does not exist from the {formation} formation"
    if m.movers and m.movers[0] in ("RB", "FB") and personnel and int(personnel[0]) == 0:
        return False, f"{m.name} needs a back"
    return True, ""


def waypoints(m: Motion, x0: float, y0: float, los: float, ball_y: float, side: int, partner_start: Optional[Tuple[float, float]] = None):
    """Chemin absolu [(x, y)] du joueur en motion. `side` : +1 aligné du côté des y croissants, -1 de l'autre (0 : traité comme +1)."""
    if m.drawn:
        return [(los + dx, max(1.0, min(52.3, ball_y + dy))) for dx, dy in m.path]
    sgn = 1 if side >= 0 else -1
    out = []
    for depth, lat in m.path:
        if lat == "s":
            y = y0
        elif lat == "swap":
            y = partner_start[1] if partner_start else ball_y - (y0 - ball_y)
        else:
            y = ball_y + sgn * float(lat)
        out.append((los + depth, y))
    return out


def path_length(points, x0: float, y0: float) -> float:
    total, px, py = 0.0, x0, y0
    for x, y in points:
        total += ((x - px) ** 2 + (y - py) ** 2) ** 0.5
        px, py = x, y
    return total


def duration(m: Motion, length: float) -> float:
    """Temps du mouvement avant le snap, fixé par la distance et la vitesse nominale (le QB attend la fin de la motion), plus la seconde de pause d'un shift."""
    t = length / max(1.0, NOMINAL_SPEED * m.speed) + 0.3
    t = max(MOTION_MIN_T, min(MOTION_MAX_T, t))
    return t + (HOLD_T if m.kind == "shift" else 0.0)


def late_start(mastery: float) -> float:
    """Retard au départ (secondes) d'un joueur qui connaît mal la motion : il n'arrive pas au bout de son chemin à l'heure du snap."""
    return max(0.0, min(LATE_MAX, (LATE_FROM - mastery) * LATE_PER_POINT))


def penalty_probability(mastery: float, discipline: float = 70.0) -> float:
    """Faux départ ou motion illégale : plus probable quand le joueur ne maîtrise pas la motion et que le staff est peu discipliné. Un shift n'y est pas exposé."""
    know = 1.0 + max(-0.5, min(2.5, (LATE_FROM - mastery) / 25.0))
    staff = max(0.6, min(1.6, 1.0 + 0.01 * (70.0 - discipline)))
    return min(PENALTY_MAX, PENALTY_BASE * know * staff)


def disguise_probability(dc_quality: float) -> float:
    """Chance qu'un DC trompe la lecture de la motion : de 5 % (staff faible) à 25 % (excellent)."""
    return DISGUISE_MIN + (DISGUISE_MAX - DISGUISE_MIN) * max(0.0, min(1.0, (dc_quality - 40.0) / 60.0))


def disguised(key: str, dc_quality: float) -> bool:
    """Tirage déterministe (clé : graine du match + numéro de jeu) : le coup d'œil pré-snap et le jeu lui-même donnent la même réponse sans toucher au hasard du match."""
    if not key:
        return False
    return random.Random(f"{key}|disguise").random() < disguise_probability(dc_quality)


def penalty_roll(key: str, probability: float) -> bool:
    if not key:
        return False
    return random.Random(f"{key}|penalty").random() < probability


# ----------------------------------------------------------------------------- effet sur le jeu (partagé par le moteur 2D et le moteur abstrait)
# Points d'attaque (même échelle que les points de notes des concepts : ~1 point = ~0,1 yard par jeu) selon le type de jeu et la couverture que la motion rencontre.
#   id : (course, passe, contre l'homme, contre la zone)
GAINS: Dict[str, Tuple[float, float, float, float]] = {
    "jet": (0.9, 0.4, 0.5, 0.0), "fly": (0.2, 0.4, 0.7, 0.0), "orbit": (0.7, 0.3, 0.3, 0.1), "short_in": (0.3, 0.2, 0.2, 0.1), "short_out": (0.3, 0.3, 0.2, 0.1),
    "across": (0.7, 0.3, 0.4, 0.1), "bunch_shift": (0.4, 0.4, 0.0, 0.2), "trade": (0.2, 0.6, 0.9, 0.0), "return": (0.1, 0.1, 0.0, 0.0), "rb_to_slot": (0.1, 0.6, 0.7, 0.0),
    "te_to_wing": (0.7, 0.2, 0.1, 0.1),
}
MOTION_SCALE = 2.0                  # recalage global (calibrage par matchs contrôlés)
MOTION_READ = 0.04                  # probabilité de lecture du QB en plus pour une lecture parfaite et claire de la couverture
MOTION_CAP = 4.0                    # points maximum par jeu
BAD_READ = 0.5                      # une lecture trompée (le DC a bluffé) coûte la moitié de ce qu'une bonne lecture rapporte
# recalage du moteur 2D (points) par type de jeu et famille de couverture : le mouvement lui-même déplace les défenseurs (un homme qui suit sort de la boîte : la course gagne ;
# une zone qui se décale la gêne). Mesuré par matchs contrôlés avec et sans motion (même graine), moyenne sur les motions : cible +0,3 yard par jeu.
MOTION_ADJ_2D: Dict[str, Dict[str, float]] = {"run": {"man": -2.0, "zone": 2.0}, "pass": {"man": 1.5, "zone": 0.0}}


def timing_quality(late: float) -> float:
    """0 à 1 : à quel point le joueur arrive à l'heure (un retard de 1,2 s annule l'avantage)."""
    return max(0.0, 1.0 - late / LATE_MAX)


def points(motion_id: str, family: str, kind: str, late: float, engine2d: bool = False) -> float:
    """Points d'attaque d'un jeu avec motion (équipe entière) : gain de base du type de jeu, selon la couverture, pondéré par le timing du joueur."""
    g = GAINS.get(book_id(motion_id))
    if g is None:
        return 0.0
    base = g[0] if kind == "run" else g[1]
    base += g[2] if family == "man" else g[3]
    if engine2d:
        base += MOTION_ADJ_2D.get(kind, {}).get("man" if family == "man" else "zone", 0.0)
    return max(-MOTION_CAP, min(MOTION_CAP, MOTION_SCALE * base * timing_quality(late)))


def read_effect(man_prob: float, family: str, qb_awareness: float = 70.0) -> float:
    """Probabilité de lecture du QB en plus (ou en moins) : la motion révèle la couverture ; si le DC a bluffé, la lecture trompe et coûte."""
    signed = (man_prob - 0.5) * 2.0                      # croyance de l'attaque : +1 homme, -1 zone
    accuracy = signed * (1.0 if family == "man" else -1.0)
    qbf = max(0.4, min(1.2, 0.6 + 0.4 * (qb_awareness - 60.0) / 40.0))
    return MOTION_READ * qbf * (accuracy if accuracy >= 0 else BAD_READ * accuracy)


def abstract_info(motion_id: str, family: str, mastery: float, dc_quality: float, key: str) -> dict:
    """Ce que le moteur abstrait retient d'une motion (sans corps ni terrain) : retard du joueur, indice homme / zone déduit de la couverture, tromperie du DC."""
    m = get(motion_id)
    dis = disguised(key, dc_quality)
    clue = 0.85 if family == "man" else 0.08
    if dis:
        clue = 1.0 - clue
    return {"id": motion_id, "applied": True, "late": round(late_start(mastery), 2), "mastery": round(mastery, 1), "clue": clue, "reveal": m.reveal,
            "man_prob": round(0.5 + (clue - 0.5) * m.reveal, 3), "disguised": dis, "engine": "abstract"}


# ----------------------------------------------------------------------------- usage par les coordinateurs (IA)
# Taux de jeux avec motion et vocabulaire de chaque schéma offensif. Repères NFL : la motion est utilisée sur environ 4 jeux sur 10 en moyenne et jusqu'à 6 sur 10 dans les
# attaques de type Shanahan (PFF 2025 : 64 % en moyenne sur la ligue, les formations hors mêlée comprises) ; ici seuls les mouvements réels comptent.
SCHEME_USE: Dict[str, dict] = {
    "Wide Zone (Shanahan)": {"rate": 0.55, "weights": {"orbit": 2.0, "jet": 1.8, "across": 1.6, "short_in": 1.2, "return": 1.0, "rb_to_slot": 1.0, "te_to_wing": 1.0, "fly": 0.8}},
    "West Coast": {"rate": 0.40, "weights": {"short_in": 1.6, "return": 1.4, "across": 1.4, "rb_to_slot": 1.4, "short_out": 1.0, "jet": 0.8, "orbit": 0.8}},
    "Air Coryell": {"rate": 0.30, "weights": {"fly": 1.8, "jet": 1.4, "return": 1.0, "short_out": 1.0, "across": 0.8}},
    "Air Raid / Spread": {"rate": 0.40, "weights": {"trade": 1.8, "bunch_shift": 1.6, "jet": 1.4, "short_out": 1.2, "fly": 1.2, "rb_to_slot": 1.0, "return": 0.8}},
    "Erhardt-Perkins": {"rate": 0.35, "weights": {"across": 1.6, "short_in": 1.4, "bunch_shift": 1.2, "return": 1.2, "te_to_wing": 1.0, "rb_to_slot": 0.8, "jet": 0.8}},
    "Power Run": {"rate": 0.20, "weights": {"te_to_wing": 2.0, "across": 1.6, "orbit": 1.2, "short_in": 0.8}},
    "Option / RPO": {"rate": 0.50, "weights": {"jet": 2.0, "orbit": 1.6, "short_in": 1.0, "across": 1.0, "fly": 0.8, "return": 0.8}},
}
NO_MOTION_AFTER = 96                  # pas de motion à moins de 4 yards de l'en-but (peu de place) 


def choice_rate(scheme: str, trick_plays: float = 50.0, tempo: float = 50.0) -> float:
    """Part des jeux appelés avec motion par un coordinateur : le schéma fixe le taux, l'appétit pour les jeux truqués et le tempo le déplacent."""
    use = SCHEME_USE.get(scheme or "")
    if not use:
        return 0.0
    return max(0.0, min(0.8, use["rate"] * (0.75 + 0.5 * (0.5 * trick_plays + 0.5 * tempo) / 100.0)))


def expected_gain(motion_id: str, kind: str, man_expect: float) -> float:
    """Gain d'un coup de motion vu par un coordinateur, d'après la part d'homme attendue : sert à choisir la motion qui colle à la couverture probable."""
    g = GAINS[motion_id]
    return (g[0] if kind == "run" else g[1]) + man_expect * g[2] + (1.0 - man_expect) * g[3]
