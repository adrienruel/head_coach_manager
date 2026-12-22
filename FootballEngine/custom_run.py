"""
Concept de course créé par le joueur (même cycle de vie que custom_concept : montage sur une formation, maîtrise partant de 0).

Le joueur choisit le trou visé, le schéma de bloc (la technique travaillée), les linemen qui tirent, l'action du champ arrière, le porteur,
et la tâche de chaque joueur placé. Il peut aussi nommer le joueur lu : le concept devient une option, le QB lit ce défenseur (laissé sans bloqueur)
et garde le ballon ou le donne au back. Pas de RPO.
"""
from statistics import median
from typing import Dict, List, Optional, Tuple

from FootballEngine import assignments as AS, concept_eligibility as CE, custom_formation as CF, plays2d, resolve as R
from FootballEngine.playbook import RUN_PLAYS, RunPlay

HOLES = {"a": ("A gap (next to the center)", "inside", 1.3, 1.2), "b": ("B gap (guard / tackle)", "inside", 3.2, 1.6),
         "c": ("C gap (off tackle)", "inside", 5.8, 1.8), "edge": ("Edge (wide)", "outside", 11.5, 2.5)}
SCHEMES = {"inside_zone": "Inside zone", "outside_zone": "Outside zone (reach)", "gap_power": "Gap / power", "counter_pull": "Counter",
           "gap_lead": "Lead (fullback)", "draw": "Draw"}
# jeu du livre de référence : il porte les statistiques de la ligue et la comparaison du banc de test
BASE_PLAY = {"inside_zone": "inside", "outside_zone": "outside", "gap_power": "power", "counter_pull": "counter", "gap_lead": "power", "draw": "draw"}
PULLERS = {"none": "Nobody", "backside_guard": "Backside guard", "playside_guard": "Playside guard", "backside_tackle": "Backside tackle",
           "guard_tackle": "Backside guard and tackle"}
ACTIONS = {"straight": "Straight", "counter": "Counter step", "draw": "Draw (late handoff)"}
CARRIERS = {"back": "Running back", "qb": "Quarterback"}
JOBS = {"block": "Block the box", "lead": "Lead through the hole", "crack": "Crack block inside", "stalk": "Block the defensive back", "runoff": "Run off (decoy)"}
READS = {"none": "No read (handed to the back)", **{k: v[0] for k, v in R.READS.items()}}
MAX_ROLES = 5


def clean(d: dict, name: str, who: dict, needs: dict) -> dict:
    out = {"kind": "run", "name": name}
    for key, table, default in (("hole", HOLES, "b"), ("scheme", SCHEMES, "inside_zone"), ("pullers", PULLERS, "none"),
                                ("action", ACTIONS, "straight"), ("carrier", CARRIERS, "back")):
        out[key] = str(d.get(key) or default)
        if out[key] not in table:
            raise ValueError(f"Unknown {key}: {out[key]}")
    read = str(d.get("read") or "none")
    if read not in READS:
        raise ValueError(f"Unknown read: {read}")
    if read != "none":                                                    # absent quand il n'y a pas de lecture : les concepts déjà créés gardent leur maîtrise
        if out["carrier"] != "back" or out["action"] == "draw":
            raise ValueError("A read play is run by the back (the quarterback keeps it if the read says so), and a draw has nothing to read.")
        out["read"] = read
    roles = [{"who": str(r.get("who")), "job": str(r.get("job")), "need": str(r.get("need") or "any")} for r in d.get("roles") or []]
    if len(roles) > MAX_ROLES:
        raise ValueError(f"A concept has at most {MAX_ROLES} roles.")
    for r in roles:
        if r["who"] not in who or r["need"] not in needs or r["job"] not in JOBS:
            raise ValueError(f"Invalid role: {r['who']} {r['job']} {r['need']}")
    if len({r["who"] for r in roles}) != len(roles):
        raise ValueError("Each role must be a different player.")
    if out["action"] == "draw" and out["carrier"] == "qb":
        raise ValueError("A draw is handed to a running back.")
    out["roles"] = roles
    return out


def base_play(d: dict) -> str:
    if d.get("read"):
        return "inside_veer_left" if HOLES[d["hole"]][1] == "inside" else "speed_option_left"
    family = BASE_PLAY[d["scheme"]]
    if family == "draw":
        return "draw"
    return f"{family}_left"


def register(key: str, d: dict):
    AS.register_concept(key, ["go"] if any(r["job"] == "runoff" for r in d["roles"]) else [], False,
                        run="option_read" if d.get("read") else d["scheme"], qb="option" if d.get("read") else "keep" if d["carrier"] == "qb" else "handoff")


def context_points(d: dict) -> float:
    """Recalage du moteur : médiane des courses du livre qui visent la même largeur."""
    gap = HOLES[d["hole"]][1]
    values = [plays2d.T2.RUN_ADJ.get(p.id, 0.0) for p in RUN_PLAYS.values() if p.gap == gap and not p.option and not p.rpo and p.carrier == "RB"]
    return float(median(values)) if values else 0.0


def carrier_of(d: dict, look: CE.Look) -> Optional[str]:
    if d["carrier"] == "qb":
        return "QB"
    backs = look.runners()
    return backs[0] if backs else None


def needs_of_snap(d: dict, snap: str) -> str:
    if d.get("read") and snap not in CE.BACKFIELD_QB:
        return "the quarterback must be in shotgun or pistol to read a defender"
    if d["carrier"] == "qb" and snap not in CE.BACKFIELD_QB:
        return "the quarterback must be in shotgun or pistol"
    if d["action"] == "draw" and snap != "shotgun":
        return "a draw needs a shotgun snap"
    return ""


def play(d: dict, key: str, side: str, jobs: Dict[str, str]) -> RunPlay:
    """Le concept monté d'un côté, tel que le moteur le joue."""
    _label, gap, offset, width = HOLES[d["hole"]]
    sign = 1 if side == "left" else -1
    opposite = "R" if side == "left" else "L"
    same = "L" if side == "left" else "R"
    pullers = {"none": (), "backside_guard": (f"{opposite}G",), "playside_guard": (f"{same}G",), "backside_tackle": (f"{opposite}T",),
               "guard_tackle": (f"{opposite}G", f"{opposite}T")}[d["pullers"]]
    style = "sneak" if d["carrier"] == "qb" else {"straight": "base", "counter": "counter", "draw": "draw"}[d["action"]]
    draw = RUN_PLAYS["draw"]                 # la surprise d'un draw dépend du personnel adverse : mêmes points que celui du livre
    fit, adj = (dict(draw.fit), plays2d.T2.RUN_ADJ.get("draw", 0.0)) if d["scheme"] == "draw" else ({}, context_points(d))
    read = d.get("read", "")
    if read:                                                     # option : le QB lit, le style se règle sur sa décision (il garde : il porte)
        book = [p for p in RUN_PLAYS.values() if p.option and p.gap == gap and p.carrier == "QB" and not p.style]
        fit = dict(book[0].fit) if book else {}
        style = "counter" if d["action"] == "counter" else ""
        return RunPlay(key, d["name"], gap, side, fit, carrier="RB", style=style, bonus=float(median(p.bonus for p in book)) if book else 0.0, option=True,
                       aim=sign * offset, width=width, pullers=pullers, jobs=dict(jobs), ctx_adj=adj, read=read)
    return RunPlay(key, d["name"], gap, side, fit, carrier="QB" if d["carrier"] == "qb" else "RB", style=style,
                   aim=sign * offset, width=width, pullers=pullers, jobs=dict(jobs), ctx_adj=adj)
