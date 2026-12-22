"""
Montrer le blitz : avant le snap, des défenseurs montent à la ligne comme s'ils venaient. Ensuite ils viennent, ou ils reculent.

    vrai blitz : le blitzeur part de la ligne (au lieu de 4 à 5 yards) et déclenche presque au snap : il est plus vite sur le QB ;
    bluff      : celui qui recule doit refaire le chemin, avec un temps de retard sur sa zone ou son homme ;
    attaque    : elle voit tout cela. Si le QB y croit, il s'ajuste : le back reste bloquer et une route chaude est prête.

L'équilibre vient de la croyance du QB : ce que cette défense a fait de ses shows depuis le début du match, corrigé par sa propre lecture.
Une défense qui bluffe toujours n'est plus crue, une défense qui vient toujours est punie par la route chaude.

Le front Mug est un show par définition (deux linebackers dans les A-gaps). Aucun tirage du match n'est consommé par la lecture du QB : clé
déterministe (graine | numéro du jeu), comme les audibles et les motions.
"""
import random
from typing import List, Optional, Sequence

BELIEVE = 0.48                   # au-dessus, le QB s'ajuste (point où s'ajuster et ne rien faire se valent dans le moteur 2D)
MIN_SHOWN = 2                    # un show à un seul joueur ne pose pas de question à l'attaque
DEPTH = {"LB": 1.6, "S": 3.0, "CB": 2.0}      # yards derrière la ligne une fois monté
PRIOR_REAL, PRIOR_N = 0.5, 4.0   # avant d'avoir vu cette défense : un show sur deux est vrai (poids de 4 jeux)
READ_BASE, READ_SLOPE = 0.58, 0.007            # lecture du QB (awareness 70), par point d'awareness
DISGUISE_SLOPE = 0.003           # un bon coordinateur défensif rend le show plus difficile à lire (par point de gameplanning au-dessus de 60)
FRONTS = ("mug",)                # fronts qui montrent le blitz d'eux-mêmes


def is_show(show: bool, front: Optional[str]) -> bool:
    return bool(show) or front in FRONTS


def shown_players(dfn, rushers: Sequence, ball_y: float, slots: Sequence) -> List:
    """Joueurs montés à la ligne : les blitzeurs d'abord (hors ligne défensive), complétés par les plus proches du ballon (LB, puis un safety)."""
    line = {id(p) for p in dfn.dl}
    blitzers = [p for p in rushers if id(p) not in line]
    ids = {id(p) for p in blitzers}
    y = {id(s.player): abs(s.y - ball_y) for s in slots}
    rest = sorted((p for p in dfn.lb if id(p) not in ids), key=lambda p: y.get(id(p), 99.0))
    x = {id(s.player): s.x for s in slots}
    rest += sorted((p for p in dfn.s if id(p) not in ids), key=lambda p: x.get(id(p), 99.0))
    return blitzers + rest[:max(0, MIN_SHOWN - len(blitzers))]


def walk_up(slots: Sequence, players: Sequence, los: float, ball_y: float):
    """Place les joueurs montrés à la ligne : les LB face à leur trou, un safety au bord de la boîte, un corner vers l'intérieur de son receveur."""
    ids = {id(p) for p in players}
    for s in slots:
        if id(s.player) not in ids:
            continue
        s.x = min(s.x, los + DEPTH.get(s.group, 1.6))
        side = 1.0 if s.y >= ball_y else -1.0
        if s.group == "S":
            s.y = ball_y + side * 6.5
        elif s.group == "CB" and abs(s.y - ball_y) > 9.0:
            s.y -= side * 2.5


def true_rate(seen: Sequence[int]) -> float:
    """Part de vrais blitz parmi les shows de cette défense, vue par l'attaque. seen = [vrais, total]."""
    return (PRIOR_REAL * PRIOR_N + seen[0]) / (PRIOR_N + seen[1])


def read_accuracy(awareness: float, dc_quality: float) -> float:
    return max(0.5, min(0.85, READ_BASE + READ_SLOPE * (awareness - 70.0) - DISGUISE_SLOPE * (dc_quality - 60.0)))


def belief(real: bool, seen: Sequence[int], awareness: float, dc_quality: float, key: str) -> float:
    """Probabilité que le QB donne au blitz : la réputation du show, corrigée par ce qu'il lit (juste avec la probabilité read_accuracy)."""
    acc = read_accuracy(awareness, dc_quality)
    says = real if random.Random(f"{key}|show").random() < acc else not real
    p = true_rate(seen)
    odds = p / (1.0 - p) * (acc / (1.0 - acc) if says else (1.0 - acc) / acc)
    return odds / (1.0 + odds)


def adjusts(real: bool, seen: Sequence[int], awareness: float, dc_quality: float, key: str) -> bool:
    return belief(real, seen, awareness, dc_quality, key) >= BELIEVE


# ----------------------------------------------------------------------------- coordinateur défensif
RATE_REAL, RATE_BLUFF = 0.24, 0.07             # part des blitz montrés / part des autres appels où l'on bluffe : environ un show sur deux est vrai


def call_rate(blitzing: bool, dc, scheme: dict, p_pass: float, seen: Sequence[int] = (0, 0)) -> float:
    """Probabilité que le coordinateur montre le blitz sur cet appel : surtout sur une passe attendue, plus souvent s'il prépare bien ses matchs.
    Il connaît sa réputation (seen = [vrais, total]) : après beaucoup de vrais blitz il bluffe davantage, et l'inverse."""
    base = RATE_REAL if blitzing else RATE_BLUFF
    mult = scheme.get("show", 1.0) * (0.6 + 0.8 * p_pass) * (0.7 + 0.6 * max(0.0, min(1.0, (dc.gameplanning - 40.0) / 60.0)))
    p = true_rate(seen)
    mult *= (1.0 - p) / (1.0 - PRIOR_REAL) if blitzing else p / PRIOR_REAL
    return max(0.0, min(0.75, base * mult))


# ----------------------------------------------------------------------------- moteur abstrait (points mesurés sur le moteur 2D)
# (vrai blitz ?, attaque ajustée ?) -> (points de couverture, points de pression) pour la défense
ABSTRACT = {(True, False): (3.0, 6.0), (True, True): (0.0, -3.0), (False, False): (-1.0, 0.0), (False, True): (8.0, -3.0)}


def abstract_pass(state: dict):
    return ABSTRACT[(state["real"], state["adjust"])] if state["show"] else (0.0, 0.0)
