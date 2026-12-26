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

import math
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
LOAD_PENALTY = {"QB": 40.0, "OL": 14.0, "DL": 12.0, "WR": 12.0, "RB": 12.0, "FB": 9.0, "CB": 10.0, "S": 9.0, "LB": 8.0, "TE": 9.0}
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


# Coups de pied bloqués : ce que vaut une équipe qui charge (PR, FGB) ou qui protège (PUNT, FG). Le travail pèse le plus : la préparation (temps d'entraînement
# donné aux équipes spéciales, 50 à 100) et la connaissance de la phase par les onze, puis le talent des joueurs alignés et le coordinateur.
BLOCK_ROLE = {"PR": "rush", "FGB": "rush", "PUNT": "protect", "FG": "protect"}
BLOCK_AVERAGE = {"ready": 70.0, "known": 57.0, "teaching": 84.0, "PR": 43.0, "FGB": 81.0, "PUNT": 61.0, "FG": 66.0}        # moyennes de la ligue (mesurées)
BLOCK_WEIGHT = {"ready": 0.45 / 30, "known": 0.45 / 30, "skill": 0.30 / 4, "teaching": 0.10 / 10}
BLOCK_EDGE_MAX = 1.5                                       # au plus 4,5 fois plus (ou moins) de blocages que la moyenne


def block_points(team, phase: str) -> float:
    """0 : équipe moyenne ; +1 : ses adversaires sont bloqués 2,7 fois plus souvent (phase de charge), ou elle l'est 2,7 fois moins (protection)."""
    men = [p for _, p in unit(team, phase) if p is not None and p.position not in SPECIALIST]
    st, a, w = team.position_coaches.get("ST"), BLOCK_AVERAGE, BLOCK_WEIGHT
    out = w["ready"] * (getattr(team, "st_ready", a["ready"]) - a["ready"]) + w["teaching"] * ((st.teaching if st else 70.0) - a["teaching"])
    if men:
        role = BLOCK_ROLE[phase]
        out += w["known"] * (sum(st_mastery(p, phase) for p in men) / len(men) - a["known"]) + w["skill"] * (sum(skill(p, role) for p in men) / len(men) - a[phase])
    return out


def block_factor(edge: float) -> float:
    return math.exp(max(-BLOCK_EDGE_MAX, min(BLOCK_EDGE_MAX, edge)))


LEAGUE_BLOCKED = {"FG": 2.1, "PUNT": 0.7}                  # part des coups de pied bloqués en moyenne dans la ligue, en % (mesuré sur 2 800 matchs)


def block_outlook(team) -> Dict[str, float]:
    """Contre une équipe moyenne, en % : field goals et punts que cette équipe bloque, et part des siens qui sont bloqués (affiché dans l'entraînement)."""
    rate = lambda kick, edge: round(LEAGUE_BLOCKED[kick] * block_factor(edge), 1)      # noqa: E731
    return {"fg": rate("FG", block_points(team, "FGB")), "punt": rate("PUNT", block_points(team, "PR")),
            "own_fg": rate("FG", -block_points(team, "FG")), "own_punt": rate("PUNT", -block_points(team, "PUNT")),
            "league_fg": LEAGUE_BLOCKED["FG"], "league_punt": LEAGUE_BLOCKED["PUNT"]}


def skill(p, role: str) -> float:
    """Valeur d'un joueur dans un rôle, connaissance de la phase non comprise."""
    w = ROLE_WEIGHTS[role]
    return p.mix(**w)


STAR_FROM, STAR_COST = 80.0, 5.0          # au-dessus de 80 de note (échelle du moteur), 10 points de moins par tranche de 10 : une star n'a rien à gagner à s'user et à risquer la blessure
EXPOSURE = {"KO": 1.0, "KR": 1.0, "PUNT": 0.8, "PR": 0.8, "FG": 0.4, "FGB": 0.5}      # exposition de la phase (une action de FG est bien moins physique qu'un kickoff)


def star_cost(p, phase: str) -> float:
    """Ce que coûte d'envoyer ce joueur sur la phase : sa valeur au poste (plus il est bon, plus une blessure ou la fatigue est chère)."""
    return STAR_COST * max(0.0, (p.grade - STAR_FROM) / 10.0) * EXPOSURE.get(phase, 1.0) * 2.0


INIT_RESERVE_BONUS = 3.0           # amorçage : tant que personne n'a travaillé les équipes spéciales (présaison d'une équipe neuve), le coach y met d'abord ses remplaçants ; ensuite la maîtrise décide


def untrained(players) -> bool:
    """Vrai si aucun joueur n'a encore de maîtrise d'équipes spéciales (aucune phase travaillée) : le coach n'a que l'aptitude pour choisir."""
    return not any(k.startswith("st:") for p in players for k in (getattr(p, "mastery", None) or {}))


def fitness(p, phase: str, role: str, rank_in_position: int = 99, init: bool = False) -> float:
    """Note d'un joueur pour une case : aptitude + connaissance de la phase - fatigue d'un poste très sollicité - coût d'exposer une star."""
    starter = rank_in_position < STARTERS.get(p.position, 0)
    load = LOAD_PENALTY.get(p.position, 0.0) * NATURAL.get((p.position, phase), 1.0) if starter else 0.0
    reserve = INIT_RESERVE_BONUS if (init and not starter and rank_in_position < 99) else 0.0
    return skill(p, role) + exec_points(st_mastery(p, phase)) - load - star_cost(p, phase) * NATURAL.get((p.position, phase), 1.0) + reserve


def _fitness_by_role(cands, phase: str, roles, init: bool, busy) -> Dict[str, List[float]]:
    """{rôle: coût (note négative) de chaque candidat} : le même calcul que `fitness`, moins la charge déjà portée, en ne calculant qu'une fois ce qui ne dépend pas du rôle."""
    key, rest = mastery_key(phase), []
    for p, rank in cands:
        starter, natural = rank < STARTERS.get(p.position, 0), NATURAL.get((p.position, phase), 1.0)
        rest.append((p, exec_points(knowledge.own_mastery(p, key)), LOAD_PENALTY.get(p.position, 0.0) * natural if starter else 0.0, star_cost(p, phase) * natural,
                     INIT_RESERVE_BONUS if (init and not starter and rank < 99) else 0.0, BUSY_COST * busy.get(p.id, 0)))
    return {role: [-(skill(p, role) + known - load - star + reserve - tired) for p, known, load, star, reserve, tired in rest] for role in roles}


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


BUSY_COST = 3.0                                   # points de note par phase déjà jouée : le coach répartit la charge au lieu d'user les mêmes joueurs sur les six phases
PLAN_ORDER = ("KO", "PUNT", "KR", "PR", "FG", "FGB")        # les phases où l'on a le plus de monde à placer d'abord : elles prennent leurs meilleurs avant d'être déshabillées


SNAPPER_ORDER = {"OL": 3, "TE": 2, "LB": 1, "DL": 1}        # à note de snap égale, on demande d'abord à un joueur de ligne


def snapper(team):
    """Celui qui snappe sur les coups de pied (Game._snap compris) : le LS, sinon le meilleur remplaçant."""
    return _snapper(team, _everyone(team))


def _snapper(team, pool):
    """Le LS ; sans lui (blessé, ou aucun dans l'effectif), le joueur de champ qui snappe le mieux, un remplaçant de la ligne en cas d'égalité."""
    ls = team.best("LS")
    if ls is not None:
        return ls
    field = [(p, i) for p, i in pool if p.position not in SPECIALIST]
    return max(field, key=lambda x: (x[0].a.get("long_snapping", 40.0), SNAPPER_ORDER.get(x[0].position, 0), x[1]), default=(None, 0))[0]


def auto_unit(team, phase: str, chosen: Optional[Dict[str, str]] = None, busy: Optional[Dict[str, int]] = None) -> List[tuple]:
    """
    Les 11 joueurs de la phase : [(case, joueur)]. `chosen` : cases fixées par le joueur ({case: player_id}). Le reste est le travail du coach : affectation optimale
    (toutes les cases à la fois, pas case par case) de l'effectif disponible, `busy` ({player_id: phases déjà jouées}) pénalisant ceux qu'il a déjà beaucoup utilisés.
    """
    chosen = chosen or {}
    busy = busy or {}
    pool = _everyone(team)
    init = untrained(p for p, _ in pool)
    by_id = {p.id: p for p, _ in pool}
    used, out = set(), []
    for name, role in SLOTS[phase]:                                       # 1. spécialistes et choix du joueur
        p = by_id.get(chosen.get(name)) if chosen.get(name) else None
        if p is None and name == "LS":
            p = _snapper(team, pool)
        elif p is None and name in SPECIALIST:
            p = team.best(SPECIALIST[name])
        if name == "H" and p is None:
            p = team.best("P")
        if p is not None and p.id not in used:
            used.add(p.id)
            out.append((name, p))
        else:
            out.append((name, None))
    open_slots = [i for i, (name, p) in enumerate(out) if p is None and dict(SLOTS[phase])[name] in ROLE_WEIGHTS]    # kicker, punter, snapper, holder : spécialistes
    cands = [(q, rank) for q, rank in pool if q.id not in used and q.position not in SPECIALIST]
    if open_slots and cands:
        import numpy as np
        from scipy.optimize import linear_sum_assignment
        roles = [dict(SLOTS[phase])[out[i][0]] for i in open_slots]
        by_role = _fitness_by_role(cands, phase, set(roles), init, busy)          # plusieurs cases ont le même rôle : une note par rôle suffit
        cost = np.array([by_role[role] for role in roles])
        for r, c in zip(*linear_sum_assignment(cost)):
            out[open_slots[r]] = (out[open_slots[r]][0], cands[c][0])
    return [(n, p) for n, p in out if p is not None]


def plan(team, depth: Optional[Dict] = None) -> Dict[str, List[tuple]]:
    """Les six alignements de l'équipe, construits ensemble : un même joueur qui sert déjà sur plusieurs phases coûte de plus en plus cher. Mémorisé pour le match."""
    depth = load_depth() if depth is None else depth
    mine = depth.get(team.name) or {}
    key = (tuple(sorted(p.id for p, _ in _everyone(team))), tuple(sorted((ph, tuple(sorted(c.items()))) for ph, c in mine.items())))
    cached = getattr(team, "_st_plan", None)
    if cached and cached[0] == key:
        return cached[1]
    busy: Dict[str, int] = {}
    result = {}
    for phase in PLAN_ORDER:
        result[phase] = auto_unit(team, phase, mine.get(phase), busy)
        for _, p in result[phase]:
            if p.position not in SPECIALIST:
                busy[p.id] = busy.get(p.id, 0) + 1
    try:
        team._st_plan = (key, result)
    except AttributeError:
        pass
    return result


def unit(team, phase: str, depth: Optional[Dict] = None) -> List[tuple]:
    """Alignement de la phase pour une équipe (plan du coach, depth chart des équipes spéciales du joueur compris)."""
    return plan(team, depth)[phase]


KEEP_PER_PHASE, KEEP_MAX = 1.0, 4.0     # points de note qu'un joueur aligné aux équipes spéciales ajoute à sa valeur de conservation (par unité, plafonné) : un peu, jamais un titulaire


def keep_bonus(phases) -> float:
    return min(KEEP_MAX, KEEP_PER_PHASE * len(phases))


def ranks(team) -> Dict[str, int]:
    """Rang de chaque joueur disponible dans son poste (0 = titulaire de tête) : le même que celui de `auto_unit`."""
    return {p.id: i for p, i in _everyone(team)}


def profile(team, depth: Optional[Dict] = None) -> Dict[str, Dict]:
    """
    Qui sert dans quelles équipes spéciales : {player_id: {"phases": [phases], "roles": [rôles], "starter": bool}} pour les joueurs de champ alignés au moins une fois
    (les spécialistes K, P, LS sont exclus). Sert aux conseils de coupe, de recrutement et d'entraînement.
    """
    rk = ranks(team)
    out: Dict[str, Dict] = {}
    for phase, lineup in plan(team, depth).items():
        for slot, p in lineup:
            if p.position in SPECIALIST:
                continue
            e = out.setdefault(p.id, {"phases": [], "roles": [], "starter": rk.get(p.id, 99) < STARTERS.get(p.position, 0)})
            e["phases"].append(phase)
            e["roles"].append(dict(SLOTS[phase])[slot])
    return out


def aptitude(p, rank: int = 99):
    """(meilleur rôle, note) d'un joueur de champ toutes phases confondues, connaissance neutre : sert à repérer un remplaçant utile (attaquant qui plaque, etc.)."""
    best = max(((skill(p, role), role) for role in ROLE_WEIGHTS), key=lambda x: x[0])
    return best[1], best[0]
