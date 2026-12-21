"""Banc de test d'un front : yards concédés face aux mêmes actions que le front de base, mêmes joueurs et mêmes tirages."""
import random
from typing import Dict

from FootballEngine import custom_front as CF, custom_pressure as CPR, custom_coverage as CCV, play_lab as LAB, plays2d, resolve as R, roster
from FootballEngine.playbook import blitz_of, COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS

RUNS = ("inside_left", "inside_right", "outside_left", "outside_right", "power_left", "counter_left", "draw")
PASSES = ("short", "intermediate", "deep", "smash", "mesh", "dagger", "screen")
BEST_MARGIN, ONE_SIDE_MARGIN, TRADE_OFF, MEAN_MARGIN = 1.5, 3.0, 1.0, 1.0          # yards par action face au front de base


def _plays():
    return [p for p in LAB.supported() if p in RUNS or p in PASSES]


def yards(play: str, front, personnel: str, n: int, pressure: str = "none", coverage: str = "cover_3", look: str = None) -> float:
    """Moyenne concédée ; `front` : identifiant d'un front, None pour la base."""
    off_code, formation = ("11", "shotgun") if personnel in ("nickel", "dime", "3-3-5") else ("21", "under_center")
    if play in PASS_CONCEPTS:
        off_code, formation = "11", "shotgun"
    if look:                                                 # formation imposée au jeu testé
        off_code, formation = "11", look
    roster.load_team("Patriots")
    teams = sorted(roster._LEAGUE["teams"])
    cov, blitz = COVERAGES[coverage], blitz_of(pressure)
    total = 0.0
    for i in range(n):
        h, a = random.Random(i).sample(teams, 2)
        th, ta = roster.load_team(h).fresh(), roster.load_team(a).fresh()
        off = R.build_off_unit(th, OFF_PERSONNEL[off_code], "run" if play in RUN_PLAYS else "pass")
        dfn = R.build_def_unit(ta, DEF_PERSONNEL[personnel])
        dfn.front = front
        for p in off.everyone() + dfn.everyone():
            p.play_adj = 0.0
        rng = random.Random(i * 7919 + 1)
        los = 20 + i % 50
        if play in RUN_PLAYS:
            res = plays2d.run_2d(off, dfn, RUN_PLAYS[play], cov, (None, None), th.oc.play_calling, ta.dc.gameplanning, rng,
                                 formation=formation, blitz=blitz, los=los, record=False)
            lost = res.fumble_lost
        else:
            res = plays2d.pass_2d(off, dfn, PASS_CONCEPTS[play], cov, blitz, None, (None, None), th.oc.play_calling, ta.dc.gameplanning, rng,
                                  100 - los, formation=formation, record=False)
            lost = res.kind == "interception"
        total += -LAB.TURNOVER if lost else min(res.yards, 100 - los)
    return total / n


def check(d: dict, n: int = 150) -> Dict:
    """Front du joueur face au front de base."""
    return _compare(d["personnel"], (CF.front_id(d), "none", "cover_3"), n)


def check_pressure(d: dict, n: int = 150) -> Dict:
    """Pression du joueur face à aucun blitz."""
    return _compare(d["personnel"], (None, CPR.pressure_id(d), "cover_3"), n)


def check_coverage(d: dict, n: int = 150) -> Dict:
    """Couverture du joueur face à la Cover 3, sans blitz."""
    sides = {r["job"].rsplit("_", 1)[1] for r in d["players"] if r["job"].startswith(("read_third_", "poach_"))}
    trips = bool(sides)                                                             # règle de trips : testée contre trips
    tested = CCV.mirror(d) if sides == {"right"} else d                             # la formation trips du jeu est à gauche
    out = _compare(d["personnel"], (None, "none", CCV.coverage_id(tested)), n, "trips" if trips else None)
    out["look"] = "trips" if trips else "base"
    return out


def _compare(personnel: str, mine, n: int, look: str = None) -> Dict:
    """Run et passe, moyenne et meilleure réponse de l'attaque, contre ce front et contre la base ; verdict « too_strong », « bad » ou « ok »."""
    out: Dict = {}
    for who, (front, pressure, coverage) in (("custom", mine), ("base", (None, "none", "cover_3"))):
        values = {p: yards(p, front, personnel, n, pressure, coverage, look) for p in _plays()}
        runs = [v for p, v in values.items() if p in RUN_PLAYS]
        passes = [v for p, v in values.items() if p in PASS_CONCEPTS]
        out[who] = {"run": sum(runs) / len(runs), "pass": sum(passes) / len(passes), "best_run": max(runs), "best_pass": max(passes)}
    c, b = out["custom"], out["base"]
    # trop fort : la meilleure réponse de l'attaque recule, ou bien la course ou la passe est à elle seule fermée
    if (max(c["best_run"], c["best_pass"]) <= max(b["best_run"], b["best_pass"]) - BEST_MARGIN
            or any(c[x] <= b[x] - ONE_SIDE_MARGIN and c[y] <= b[y] + TRADE_OFF          # fermé d'un côté sans rien céder de l'autre
                   for x, y in (("best_run", "best_pass"), ("best_pass", "best_run")))):
        out["verdict"] = "too_strong"
    elif (c["run"] + c["pass"]) / 2 >= (b["run"] + b["pass"]) / 2 + MEAN_MARGIN:
        out["verdict"] = "bad"
    else:
        out["verdict"] = "ok"
    return out
