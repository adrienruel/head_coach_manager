"""
Assignations de bloc d'une course créée par le joueur : le catalogue, qui peut les tenir, et leur cible au snap.

Sans assignation, un lineman (ou un TE) bloque « auto » : le défenseur de la boîte le plus proche, comme dans les jeux du livre.
« Côté du jeu » = du côté où le ballon est porté ; « backside » = à l'opposé.
"""
from typing import Dict, FrozenSet, Optional, Tuple

_OL_TE: FrozenSet[str] = frozenset({"OL", "TE"})
_TE_RB: FrozenSet[str] = frozenset({"TE", "RB"})

# id -> (libellé, groupes qui peuvent la tenir, explication)
TASKS: Dict[str, Tuple[str, FrozenSet[str], str]] = {
    "block": ("Auto block", frozenset({"OL", "TE", "RB", "WR"}), "nearest box defender"),
    "drive": ("Drive (base) block", _OL_TE, "move the man in front of you"),
    "down": ("Down block", _OL_TE, "block the man inside you, with the angle"),
    "reach": ("Reach block", _OL_TE, "get outside the man on your play side and seal him"),
    "scoop": ("Scoop / cut off", _OL_TE, "backside: get across the man toward the play"),
    "combo": ("Combo block", _OL_TE, "double team with your neighbour, then one climbs to the linebacker"),
    "double": ("Double team", _OL_TE, "double team and stay on him"),
    "climb": ("Climb to linebacker", _OL_TE, "go straight to the second level"),
    "hinge": ("Hinge", _OL_TE, "backside: close the door on the end chasing the play"),
    "cut": ("Cut block", frozenset({"OL", "TE", "RB"}), "at the knees: puts him down or misses completely"),
    "pull_kick": ("Pull: kick out", frozenset({"OL"}), "pull and drive the end man outward"),
    "pull_lead": ("Pull: lead through", frozenset({"OL"}), "pull and lead up through the hole"),
    "pull_trap": ("Pull: trap", frozenset({"OL"}), "pull and trap the first lineman past the center"),
    "kickout": ("Kick out", _TE_RB, "drive the end man outward"),
    "wham": ("Wham", _TE_RB, "come inside and trap the interior lineman"),
    "slice": ("Split zone slice", _TE_RB, "cross behind the line to the backside end"),
    "arc": ("Arc release", _TE_RB, "go around the end to the safety"),
    "insert": ("Insert / iso", _TE_RB, "insert on the linebacker in the hole"),
    "lead": ("Lead through the hole", _TE_RB, "first free defender in the hole"),
    "crack": ("Crack block inside", frozenset({"WR", "TE"}), "come down on the box defender"),
    "stalk": ("Stalk the defensive back", frozenset({"WR", "TE", "RB"}), "stay on your defensive back"),
    "runoff": ("Run off (decoy)", frozenset({"WR", "TE"}), "take your defender deep"),
}
# cinq linemen, nommés par rapport au côté du jeu
LINE_SPOTS: Dict[str, str] = {"pst": "Play-side tackle", "psg": "Play-side guard", "c": "Center", "bsg": "Backside guard", "bst": "Backside tackle"}
PULLS = ("pull_kick", "pull_lead", "pull_trap")
# tâches qui ont leur propre technique à apprendre (les autres sont celles du schéma)
TECHNIQUES = ("drive", "down", "reach", "scoop", "combo", "double", "climb", "hinge", "cut", "pull_kick", "pull_lead", "pull_trap",
              "kickout", "wham", "slice", "arc", "insert", "crack")


def can(job: str, group: str) -> bool:
    return job in TASKS and group in TASKS[job][1]


def label_of(spot: str, side: str) -> str:
    """Étiquette du lineman (LT, RG...) quand le jeu part à `side`."""
    near, far = ("L", "R") if side == "left" else ("R", "L")
    return {"pst": near + "T", "psg": near + "G", "c": "C", "bsg": far + "G", "bst": far + "T"}[spot]


def target(job: str, o, box, taken, ps: int, aim_y: float, ball_y: float, los: float) -> Optional[object]:
    """Le défenseur que cette assignation vise au snap (None : personne à sa portée). `ps` : +1 si le jeu part vers les y croissants."""
    free = [d for d in box if id(d) not in taken]
    front = [d for d in free if d.x < los + 2.5]
    second = [d for d in free if d.x >= los + 2.5 or d.group == "LB"]
    out = lambda d: (d.y - o.y) * ps                                   # > 0 : il est côté jeu par rapport au bloqueur      # noqa: E731
    near = lambda c: min(c, key=lambda d: abs(d.y - o.y) + 0.3 * abs(d.x - los), default=None)    # noqa: E731
    if job in ("drive", "cut", "double", "combo"):
        return near([d for d in front if abs(d.y - o.y) <= 3.0])
    if job == "down":
        return near([d for d in front if -3.8 <= out(d) <= 0.3])
    if job == "reach":
        return near([d for d in front if -0.3 <= out(d) <= 4.0])
    if job == "scoop":                                                  # son voisin côté jeu, pas plus loin
        return near([d for d in front if -0.5 <= out(d) <= 2.4])
    if job == "climb":
        return min(second, key=lambda d: abs(d.y - o.y) + 0.3 * abs(d.y - aim_y), default=None)
    if job == "insert":
        return min(second, key=lambda d: abs(d.y - aim_y) + 0.3 * (d.x - los), default=None)
    if job in ("pull_kick", "kickout"):
        return max([d for d in front if (d.y - ball_y) * ps > 1.0], key=lambda d: (d.y - ball_y) * ps - 0.5 * abs(d.y - aim_y), default=None)
    if job in ("pull_trap", "wham"):
        inner = [d for d in front if (d.y - ball_y) * ps > (0.3 if job == "pull_trap" else -2.5) and abs(d.y - ball_y) < 4.5]
        return min(inner, key=lambda d: abs(d.y - ball_y), default=None)
    if job in ("hinge", "slice"):
        return min([d for d in front if (d.y - ball_y) * ps < -1.0], key=lambda d: (d.y - ball_y) * ps, default=None)
    if job == "arc":
        deep = [d for d in taken_free(box, taken) if d.x >= los + 2.5 and (d.y - ball_y) * ps > 0]
        return min(deep, key=lambda d: d.dist(o), default=None)
    return None


def taken_free(box, taken):
    return [d for d in box if id(d) not in taken]
