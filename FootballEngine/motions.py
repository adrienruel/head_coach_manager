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


NO_BACK = ("empty",)

MOTIONS: Dict[str, Motion] = {m.id: m for m in (
    Motion("jet", "Jet motion", ("SL", "SR", "SL2"), ((-3.2, 3.0), (-3.2, -8.0)), speed=0.85, reveal=0.8,
           text="A slot receiver crosses the formation at full speed behind the line: a man defender follows him, a zone does not."),
    Motion("fly", "Fly motion", ("Z", "X", "SL", "SR"), ((-2.0, 0.0), (-2.5, -12.0)), speed=0.95, reveal=0.9,
           text="A receiver sprints across the whole formation: the clearest read on man or zone."),
    Motion("orbit", "Orbit motion", ("RB", "FB"), ((-8.2, -1.0), (-7.5, -8.0)), speed=0.7, reveal=0.6, formations=("under_center", "pistol", "shotgun", "split_back", "heavy",
                                                                                                                    "ace", "offset_i", "i_form", "weak_i", "off_balanced", "wing", "trey", "twins", "doubles"),
           text="The back swings behind the quarterback to the other side: the defense must decide who takes him."),
    Motion("short_in", "Short motion in", ("SL", "SR", "SL2"), ((-1.2, 4.0),), speed=0.5, reveal=0.35, text="A slot moves toward the ball: cheap look at how the defense adjusts."),
    Motion("short_out", "Short motion out", ("SL", "SR", "SL2"), ((-1.0, 12.5),), speed=0.5, reveal=0.35, text="A slot stretches the formation toward the sideline."),
    Motion("across", "Tight end across", ("Y", "Y2", "H"), ((-1.8, 2.0), (-1.8, -6.0)), speed=0.65, reveal=0.7, kinds=("run", "pass"),
           text="The tight end crosses behind the line: a linebacker or safety who follows shows man coverage."),
    Motion("bunch_shift", "Bunch shift", ("SL2", "SL"), ((-1.6, 11.0),), kind="shift", speed=0.5, reveal=0.2, formations=("trips", "bunch", "doubles", "twins", "trey", "empty"),
           text="A receiver shifts into a tighter set and stops: a new formation, almost no information."),
    Motion("trade", "Trade (swap sides)", ("SL",), ((-1.2, "swap"),), speed=0.65, reveal=0.65, partner=("SR", "SL2", "Z"), formations=("doubles", "twins", "trey", "empty", "trips"),
           text="Two receivers swap sides: the defender who follows his man reveals the coverage."),
    Motion("return", "Return motion", ("SL", "SR", "SL2"), ((-1.4, -4.0), (-1.2, "s")), speed=0.6, reveal=0.5,
           text="A receiver goes in motion and comes back: a pure read, nothing changes in the formation."),
    Motion("rb_to_slot", "Back to the slot", ("RB",), ((-1.2, 9.0),), speed=0.7, reveal=0.6, formations=("under_center", "pistol", "shotgun", "split_back", "ace", "doubles", "twins", "trey"),
           text="The running back leaves the backfield and lines up in the slot: a linebacker follows or the defense is stretched."),
    Motion("te_to_wing", "Tight end to the wing", ("Y", "Y2"), ((-1.6, 9.5),), speed=0.5, reveal=0.3, kinds=("run", "pass"),
           text="The tight end walks out to the wing: a run-strength look."),
)}


def mastery_key(motion_id: str) -> str:
    return f"{MOTION_KEY}{motion_id}"


def is_motion_key(key: str) -> bool:
    return key.startswith(MOTION_KEY)


def forward_free(m: Motion) -> bool:
    """Un chemin légal reste derrière la ligne (profondeur <= -0,5) : le joueur ne court jamais vers la ligne de mêlée."""
    return all(d <= -0.5 for d, _ in m.path)


def compatible(motion_id: str, formation: Optional[str], personnel: str, kind: str):
    """(ok, raison) : la motion existe, s'applique à ce type de jeu et à cet alignement. La présence du joueur est vérifiée au snap (presnap2d)."""
    m = MOTIONS.get(motion_id)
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
