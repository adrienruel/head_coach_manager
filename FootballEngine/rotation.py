"""
Rotations et fatigue : qui est sur le terrain à chaque action, comment l'énergie baisse, qui se repose, qui se blesse.
L'état (énergie, repos, blessé) vit dans les copies de joueurs créées pour le match (TeamSheet.fresh) : jamais dans le cache de la ligue.
"""
from typing import Callable, Dict, List, Optional

from FootballEngine.roster import Player, TeamSheet

# énergie perdue par action jouée (avant l'effet de l'endurance du joueur)
# DL : 2,8 (était 1,7) : la ligne tourne davantage et les sacks se répartissent (joueurs à 10 sacks ou plus : 51 -> ~26 par saison, NFL 17 à 24)
DRAIN = {"QB": 0.25, "RB": 1.7, "FB": 1.3, "WR": 1.0, "TE": 1.1, "OL": 0.8, "DL": 2.8, "LB": 1.1, "CB": 1.1, "S": 0.9, "K": 0.0, "P": 0.0}
# énergie perdue EN PLUS par un porteur de balle à chaque course (contacts, accélérations) : un coureur ne peut pas enchaîner 35 courses
CARRY_STAMINA_CAP = 84.0
CARRY_DRAIN = {"RB": 3.5, "FB": 3.0, "QB": 0.8, "WR": 1.5, "TE": 1.5}
RECOVER = 0.9                       # énergie regagnée par action jouée par l'équipe quand on est sur le banc
# RB : 55 / 3,5 (était 70 / 5) : le meilleur coureur de la ligue plafonnait à ~1 300 yards (RB1 ~205 courses) ; maintenant ~1 700 et RB1 ~240 (NFL : 1 500-2 000, 220-250)
# énergie sous laquelle un joueur laisse sa place (0 = ne tourne jamais) ; il revient une fois remonté de REST_MARGIN
REST_BELOW = {"RB": 55.0, "FB": 45.0, "DL": 62.0, "WR": 48.0, "TE": 40.0, "LB": 35.0, "CB": 30.0, "S": 25.0}
REST_MARGIN = 14.0
TIRED_FROM, TIRED_SLOPE = 60.0, 0.16      # sous 60 d'énergie : -0,16 point d'attributs par point manquant
INJURY_RATE = 0.00042                     # par joueur et par action (~1 blessure par équipe tous les 2 matchs)
INJURY_FACTOR = {"RB": 1.9, "FB": 1.5, "DL": 1.2, "LB": 1.2, "WR": 1.1, "CB": 1.1, "TE": 1.0, "OL": 0.8, "S": 1.0, "QB": 0.5, "K": 0.1, "P": 0.1}


def carry(p: Optional[Player]) -> None:
    """Fatigue d'une course (en plus de celle de l'action) : à endurance égale, le porteur s'épuise bien plus vite que le reste de l'attaque."""
    if p is None or p.out:
        return
    stamina = min(p.a.get("stamina", 80.0), CARRY_STAMINA_CAP)         # même un athlète d'exception se fatigue sur 25 courses
    p.energy = max(0.0, p.energy - CARRY_DRAIN.get(p.position, 2.0) * (110.0 - stamina) / 30.0)


def candidates(team: TeamSheet, pos: str, used: set) -> List[Player]:
    return [p for p in team.players.get(pos, []) if not p.out and p.id not in used]


def select(team: TeamSheet, pos: str, n: int, used: set, fallbacks=(), key: Optional[Callable[[Player], float]] = None,
           starter_bias: float = 3.0) -> List[Player]:
    """
    n joueurs du poste : dans l'ordre de la composition en sautant ceux qui se reposent ou sont blessés. Avec `key`, on regarde un
    joueur de plus que nécessaire et on écarte le moins adapté à la situation (le titulaire garde un petit avantage).
    """
    lst = candidates(team, pos, used)
    fresh = [p for p in lst if not p.resting]
    pool = fresh[:n + (1 if key and n > 0 else 0)]
    if key and len(pool) > n:
        ranked = sorted(enumerate(pool), key=lambda ip: -(key(ip[1]) + (starter_bias if ip[0] < n else 0.0)))
        pool = [p for _, p in sorted(ranked[:n])]
    chosen = pool[:n]
    if len(chosen) < n:                                  # pas assez de frais : les moins fatigués reviennent
        rest = sorted((p for p in lst if p not in chosen), key=lambda p: -p.energy)
        chosen += rest[:n - len(chosen)]
    for fb in fallbacks:
        if len(chosen) >= n:
            break
        pool_fb = [p for p in candidates(team, fb, used) if p not in chosen]
        chosen += pool_fb[:n - len(chosen)]
    used.update(p.id for p in chosen)
    return chosen


def after_snap(on_field: Dict[str, List[Player]], teams: Dict[str, TeamSheet], rng, observers: Optional[List] = None, scale: float = 1.0) -> List[Player]:
    """
    Fin d'une action : fatigue des joueurs sur le terrain, récupération des autres, mise au repos / retour, blessures.
    Retourne la liste des joueurs blessés pendant l'action (ils sont marqués `out`). `scale` : intensité de l'action (équipes spéciales : un kickoff use et blesse bien plus qu'une action ordinaire).
    """
    active = {p.id for plist in on_field.values() for p in plist}
    for team in teams.values():
        for pos, plist in team.players.items():
            threshold = REST_BELOW.get(pos, 0.0)
            for p in plist:
                if p.out or p.energy == 100.0 and p.tired == 0.0 and not p.resting and p.id not in active:      # sur le banc, déjà frais : rien ne bouge
                    continue
                if p.id in active:
                    stamina = p.a.get("stamina", 80.0)
                    p.energy = max(0.0, p.energy - scale * DRAIN.get(pos, 1.0) * (110.0 - stamina) / 30.0)
                else:
                    p.energy = min(100.0, p.energy + RECOVER)
                p.tired = max(0.0, TIRED_FROM - p.energy) * TIRED_SLOPE
                if threshold:
                    if p.energy < threshold:
                        p.resting = True
                    elif p.resting and p.energy >= threshold + REST_MARGIN:
                        p.resting = False
    hurt: List[Player] = []
    for plist in on_field.values():
        for p in plist:
            if p.out:
                continue
            risk = scale * INJURY_RATE * INJURY_FACTOR.get(p.position, 1.0) * (1.0 + (78.0 - p.a.get("durability", 78.0)) / 120.0) * getattr(p, "frag", 1.0)
            if rng.random() < max(0.0, risk):
                p.out = True
                hurt.append(p)
    return hurt
