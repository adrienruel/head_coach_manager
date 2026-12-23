"""
Où tombe un punt, et ce qu'en fait le retourneur (les deux moteurs).

Quand sa jambe l'enverrait dans l'en-but ou tout près, le punter ne tape plus à fond : il cherche à coincer l'adversaire contre sa ligne (« pin »), avec un ballon haut qui
tombe entre les 6 et les 11 yards, ou une frappe vers la touche (« corner »). Plus il est précis (kick_accuracy), plus il vise près, plus il s'en approche, et plus le ballon
revient en arrière au rebond. Un punter imprécis en met davantage dans l'en-but.
Le retourneur, lui, laisse filer un ballon qui tombe près de sa ligne : soit il roule dans l'en-but (touchback), soit la couverture l'arrête avant (« downed »).
Distances en yards depuis l'en-but de l'équipe qui reçoit.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from FootballEngine import geometry as G


class PT:
    ROOM = 13.0                    # la jambe tomberait à moins de 13 yards de l'en-but : on vise au lieu de taper à fond
    TARGET = (8.5, -0.09)          # point de chute visé (précision 75) et par point de précision
    SPREAD = (5.0, -0.075)         # écart-type quand on vise, et par point de précision
    HANG = 0.55                    # ballon plus haut quand on vise (s)
    CORNER = (0.26, 0.008)         # part de frappes vers la touche
    CORNER_OUT = (0.45, 0.012)     # ... qui sortent bien en touche (les autres restent sur le terrain, près de la ligne)
    ROLL = (3.6, -0.11, 4.2)       # roulade vers l'en-but : moyenne, par point de précision (rétro), écart-type
    SAVE = (0.34, 0.012)           # ballon arrêté juste avant la ligne par un couvreur, par point de vitesse du meilleur gunner au-dessus de 85
    LET = ((4.0, 0.96), (7.0, 0.88), (10.0, 0.64), (12.0, 0.22))      # tombe à moins de x yards : chance que le retourneur le laisse
    LET_AWARE = 0.006              # par point d'awareness au-dessus de 75


@dataclass
class Punt:
    gross: int                     # yards en l'air depuis la ligne de mêlée
    pin: bool = False              # il visait
    out: bool = False              # sorti en touche
    y: Optional[float] = None      # largeur du point de chute (None : tirée au hasard par le moteur)
    hang: float = 0.0              # secondes de vol en plus


def _attr(p, name: str, default: float = 75.0) -> float:
    return float(p[name]) if p is not None else default


def kick(punter, room: float, leg: float, rng) -> Punt:
    """`room` : yards entre la ligne de mêlée et l'en-but adverse ; `leg` : ce que donne sa jambe à fond, en moyenne."""
    if room - leg >= PT.ROOM:
        return Punt(int(max(25, min(75, rng.gauss(leg, 5.5)))))
    acc = _attr(punter, "kick_accuracy") - 75.0
    target = max(5.5, min(12.0, PT.TARGET[0] + PT.TARGET[1] * acc))
    spread = max(2.6, min(7.0, PT.SPREAD[0] + PT.SPREAD[1] * acc))
    corner = rng.random() < max(0.08, PT.CORNER[0] + PT.CORNER[1] * acc)
    gross = int(round(max(12.0, min(leg + 3.0, room - target) + rng.gauss(0.0, spread))))
    side = 1.0 if rng.random() < 0.5 else -1.0
    out = corner and gross < room and rng.random() < max(0.1, PT.CORNER_OUT[0] + PT.CORNER_OUT[1] * acc)
    y = G.MID + side * (G.MID + 1.5 if out else rng.uniform(15.0, 23.0)) if corner else None
    return Punt(gross, True, out, y, PT.HANG)


def lets_go(returner, land: float, rng) -> bool:
    """Le retourneur laisse-t-il tomber un ballon qui arrive à `land` yards de son en-but ?"""
    base = next((p for x, p in PT.LET if land <= x), None)
    return base is not None and rng.random() < base + PT.LET_AWARE * (_attr(returner, "awareness") - 75.0)


def bounce(punter, gunner, land: float, rng, cover: float = 0.0) -> Tuple[str, int]:
    """Ballon laissé : (`downed`, endroit) ou (`touchback`, 20). `cover` : couverture partie tôt (+) ou tard (-)."""
    mean, per, sd = PT.ROLL
    spot = land - max(-7.0, rng.gauss(mean + per * (_attr(punter, "kick_accuracy") - 75.0), sd))
    if spot < 1.0:                                                       # il file vers l'en-but : un gunner rapide peut l'arrêter sur la ligne
        if rng.random() >= PT.SAVE[0] + PT.SAVE[1] * (_attr(gunner, "speed", 85.0) - 85.0) + cover:
            return "touchback", 20
        spot = rng.uniform(1.0, 3.5)
    return "downed", int(max(1, round(spot)))
