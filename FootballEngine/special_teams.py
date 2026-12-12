"""
Équipes spéciales : qui joue chacune des six phases (KO, KR, PR, PUNT, FG, FGB) et à quel point il en connaît le principe.

- Chaque phase aligne 11 joueurs. Le depth chart des équipes spéciales (Rosters/st_depth.csv : équipe, phase, case, joueur) fixe ceux que le joueur a choisis ;
  les cases vides sont remplies automatiquement par `auto_unit` (équipes IA, ou cases laissées libres).
- N'importe quel poste peut jouer les équipes spéciales : un WR, un TE ou un RB qui plaque bien (tackle, vitesse, force) y vaut un LB ou un S. Le titulaire
  d'un poste très sollicité (QB, OL, DL de base...) y joue peu.
- Connaissance : chaque phase est un « jeu » de la maîtrise du playbook (clé `st:<phase>`). Elle pèse bien plus que sur un jeu normal (ST_EXEC_SLOPE) :
  un très bon joueur qui ne connaît pas le principe est nul sur les équipes spéciales, et un joueur moyen qui le connaît bien y est précieux.
"""
from __future__ import annotations

import os
from typing import Dict, List, Optional

import pandas as pd

from FootballEngine import knowledge

PHASES = ("KO", "KR", "PR", "PUNT", "FG", "FGB")
LABELS = {"KO": "Kickoff", "KR": "Kick return", "PR": "Punt return", "PUNT": "Punt", "FG": "Field goal", "FGB": "Field goal block"}
DEPTH_PATH = "Rosters/st_depth.csv"
ST_EXEC_SLOPE = 0.14                      # points d'attributs par point de maîtrise (0,075 sur un jeu normal)
ST_EXEC_MIN, ST_EXEC_MAX = -7.0, 4.5

# cases de chaque phase : (nom, rôle) ; les spécialistes (K, P, LS) sont fixes, le reste vient du reste de l'effectif
SLOTS: Dict[str, List[tuple]] = {
    "KO": [("K", "kicker")] + [(f"C{i}", "cover") for i in range(1, 11)],
    "KR": [("R1", "returner"), ("R2", "returner")] + [(f"B{i}", "block") for i in range(1, 10)],
    "PR": [("R1", "returner")] + [(f"B{i}", "block") for i in range(1, 11)],
    "PUNT": [("P", "punter"), ("LS", "snapper"), ("G1", "gunner"), ("G2", "gunner")] + [(f"L{i}", "protect") for i in range(1, 8)],
    "FG": [("K", "kicker"), ("LS", "snapper"), ("H", "holder")] + [(f"L{i}", "protect") for i in range(1, 9)],
    "FGB": [(f"R{i}", "rush") for i in range(1, 12)],
}
# ce qui fait un bon joueur de chaque rôle
ROLE_WEIGHTS = {
    "cover": {"tackle": .4, "speed": .35, "strength": .1, "awareness": .15},
    "gunner": {"speed": .5, "tackle": .25, "man_coverage": .1, "agility": .15},
    "block": {"run_block_strength": .35, "tackle": .2, "speed": .25, "awareness": .2},
    "protect": {"run_block_strength": .45, "pass_block_footwork": .2, "strength": .25, "awareness": .1},
    "rush": {"speed": .3, "block_shedding": .3, "pass_rush_strength": .2, "strength": .2},
    "returner": {"speed": .3, "agility": .3, "catching": .2, "vision": .1, "carrying": .1},
}
# les postes qui jouent beaucoup en attaque / défense jouent moins les équipes spéciales : malus selon leur rang dans l'effectif
LOAD_PENALTY = {"QB": 40.0, "OL": 14.0, "DL": 12.0, "WR": 12.0, "RB": 12.0, "CB": 10.0, "S": 9.0, "LB": 8.0, "TE": 9.0}
# ... sauf là où le titulaire est dans son métier : les OL protègent le punt et le field goal, les DL et LB attaquent le field goal
NATURAL = {("OL", "PUNT"): 0.3, ("OL", "FG"): 0.3, ("DL", "FGB"): 0.35, ("LB", "FGB"): 0.6, ("TE", "FG"): 0.5, ("TE", "PUNT"): 0.6}
STARTERS = {"QB": 1, "OL": 5, "DL": 4, "WR": 3, "RB": 1, "CB": 3, "S": 2, "LB": 3, "TE": 1}
SPECIALIST = {"K": "K", "P": "P", "LS": "LS"}


def mastery_key(phase: str) -> str:
    return f"st:{phase}"


def st_mastery(p, phase: str) -> float:
    return knowledge.own_mastery(p, mastery_key(phase))


def exec_points(mastery: float) -> float:
    """Points d'attributs que la connaissance de la phase ajoute ou retire (environ -7 à +4,5)."""
    return max(ST_EXEC_MIN, min(ST_EXEC_MAX, (mastery - knowledge.NEUTRAL) * ST_EXEC_SLOPE))


def skill(p, role: str) -> float:
    """Valeur d'un joueur dans un rôle, connaissance de la phase non comprise."""
    w = ROLE_WEIGHTS[role]
    return p.mix(**w)


STAR_FROM, STAR_COST = 80.0, 5.0          # au-dessus de 80 de note (échelle du moteur), 10 points de moins par tranche de 10 : une star n'a rien à gagner à s'user et à risquer la blessure
EXPOSURE = {"KO": 1.0, "KR": 1.0, "PUNT": 0.8, "PR": 0.8, "FG": 0.4, "FGB": 0.5}      # exposition de la phase (une action de FG est bien moins physique qu'un kickoff)


def star_cost(p, phase: str) -> float:
    """Ce que coûte d'envoyer ce joueur sur la phase : sa valeur au poste (plus il est bon, plus une blessure ou la fatigue est chère)."""
    return STAR_COST * max(0.0, (p.grade - STAR_FROM) / 10.0) * EXPOSURE.get(phase, 1.0) * 2.0


def fitness(p, phase: str, role: str, rank_in_position: int = 99) -> float:
    """Note d'un joueur pour une case : aptitude + connaissance de la phase - fatigue d'un poste très sollicité - coût d'exposer une star."""
    load = LOAD_PENALTY.get(p.position, 0.0) * NATURAL.get((p.position, phase), 1.0) if rank_in_position < STARTERS.get(p.position, 0) else 0.0
    return skill(p, role) + exec_points(st_mastery(p, phase)) - load - star_cost(p, phase) * NATURAL.get((p.position, phase), 1.0)


_CACHE: dict = {}


def load_depth(path: str = DEPTH_PATH) -> Dict[str, Dict[str, Dict[str, str]]]:
    """{équipe: {phase: {case: player_id}}} choisi par le joueur (fichier absent : tout est automatique)."""
    if not os.path.exists(path):
        return {}
    stamp = (os.path.abspath(path), os.path.getmtime(path))
    if _CACHE.get("stamp") == stamp:
        return _CACHE["value"]
    df = pd.read_csv(path, dtype=str)
    out: Dict[str, Dict[str, Dict[str, str]]] = {}
    for t, ph, slot, pid in zip(df["team"], df["phase"], df["slot"], df["player_id"]):
        out.setdefault(t, {}).setdefault(ph, {})[slot] = pid
    _CACHE.update(stamp=stamp, value=out)
    return out


def _everyone(team):
    ranked = []
    for pos, lst in team.players.items():
        for i, p in enumerate(lst):
            if not getattr(p, "out", False):
                ranked.append((p, i))
    return ranked


def auto_unit(team, phase: str, chosen: Optional[Dict[str, str]] = None) -> List[tuple]:
    """Les 11 joueurs de la phase : [(case, joueur)]. `chosen` : cases fixées par le joueur ({case: player_id}) ; le reste est rempli au mieux."""
    chosen = chosen or {}
    pool = _everyone(team)
    by_id = {p.id: p for p, _ in pool}
    used, out = set(), []
    for name, role in SLOTS[phase]:                                       # 1. spécialistes et choix du joueur
        p = by_id.get(chosen.get(name)) if chosen.get(name) else None
        if p is None and name in SPECIALIST:
            p = team.best(SPECIALIST[name])
        if name == "H" and p is None:
            p = team.best("P")
        if p is not None and p.id not in used:
            used.add(p.id)
            out.append((name, p))
        else:
            out.append((name, None))
    for i, (name, p) in enumerate(out):                                   # 2. le reste, les rôles les plus exigeants d'abord
        if p is not None:
            continue
        role = dict(SLOTS[phase])[name]
        if role not in ROLE_WEIGHTS:                                      # kicker, punter, snapper, holder : spécialistes, personne d'autre ne les remplace
            continue
        cands = [(fitness(q, phase, role, rank), q) for q, rank in pool if q.id not in used and q.position not in SPECIALIST]
        if not cands:
            continue
        best = max(cands, key=lambda c: c[0])[1]
        used.add(best.id)
        out[i] = (name, best)
    return [(n, p) for n, p in out if p is not None]


def unit(team, phase: str, depth: Optional[Dict] = None) -> List[tuple]:
    """Alignement de la phase pour une équipe, avec le depth chart des équipes spéciales du joueur s'il existe."""
    depth = load_depth() if depth is None else depth
    return auto_unit(team, phase, (depth.get(team.name) or {}).get(phase))
