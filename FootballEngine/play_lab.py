"""
Banc de test d'un jeu : « même si la défense s'ajuste, est-il encore trop fort ? »

Le jeu est joué en 2D contre chaque couple couverture x blitz, avec les mêmes tirages d'un appel à l'autre et d'un jeu à l'autre.
La « meilleure réponse » est l'appel qui limite le plus le jeu : choisi sur une moitié des tirages, mesuré sur l'autre (choisir et mesurer sur les
mêmes tirages ferait paraître la défense trop forte). Valeur = yards par action, une interception ou un fumble perdu comptant -45.

    python -m FootballEngine.play_lab [tirages par appel]        # classe tous les jeux joués en 2D

Les effectifs sont tirés au hasard dans la ligue : on juge le jeu, pas les joueurs de celui qui l'a dessiné.
"""
import contextlib
import math
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Dict, List, Optional

from FootballEngine import geometry as G, plays2d, resolve as R, roster, schemes as SCH
from FootballEngine.playbook import (BLITZES, COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS, formation_allowed)

CALLS = [(c, b) for c in COVERAGES for b in ("none", "lb", "db", "all_out")]
TURNOVER = 45.0
MARGIN = 1.0                          # yards par action au-dessus du jeu d'origine avant d'alerter
CEILING = {"pass": 6.4, "run": 6.3}   # 9e décile des jeux existants face à leur meilleure réponse (60 tirages par appel, décembre 2026)


@contextlib.contextmanager
def variant(play: str, routes: Dict[str, str]):
    """Le jeu de passe avec quelques routes changées (étiquette -> route). Même identifiant : maîtrise et recalage du jeu d'origine."""
    unknown = [r for r in routes.values() if r not in G.ROUTES and r != "block"]
    if unknown or play not in G.CONCEPT_ROUTES:
        raise ValueError(f"unknown play or route: {play} {unknown}")
    original = G.CONCEPT_ROUTES[play]
    G.CONCEPT_ROUTES[play] = {**original, **routes}
    try:
        yield
    finally:
        G.CONCEPT_ROUTES[play] = original


def _look(play: str):
    """Formation et personnel dans lesquels le jeu est testé : sa formation de prédilection, sinon le shotgun / sous le centre."""
    kind = "run" if play in RUN_PLAYS else "pass"
    default = "shotgun" if kind == "pass" or RUN_PLAYS[play].carrier == "QB" or RUN_PLAYS[play].rpo else "under_center"
    home_code, home_form = SCH.PLAY_HOME.get(play, ("11", default))
    for form in (home_form, default, "i_form"):
        for code in (home_code, "11", "21", "12", "10", "22"):
            enough = kind == "pass" or OFF_PERSONNEL[code].rb >= RUN_PLAYS[play].min_rb
            if enough and formation_allowed(form, code, kind):
                return form, code
    raise ValueError(f"no formation for {play}")


def sample(play: str, call, n: int, seed: int = 0) -> List[float]:
    """Valeur de `n` actions du jeu contre un appel défensif (couverture, blitz)."""
    cov, blitz = COVERAGES[call[0]], BLITZES[call[1]]
    form, code = _look(play)
    kind = "run" if play in RUN_PLAYS else "pass"
    roster.load_team("Patriots")
    teams = sorted(roster._LEAGUE["teams"])
    out = []
    for i in range(seed, seed + n):
        pick = random.Random(i)
        h, a = pick.sample(teams, 2)
        th, ta = roster.load_team(h).fresh(), roster.load_team(a).fresh()
        off = R.build_off_unit(th, OFF_PERSONNEL[code], kind)
        dfn = R.build_def_unit(ta, DEF_PERSONNEL["nickel" if code in ("11", "10") else "4-3"])
        press = cov.family == "man" and pick.random() < 0.4
        los = pick.randint(15, 75)
        rng = random.Random(i * 7919 + 1)
        if kind == "run":
            res = plays2d.run_2d(off, dfn, RUN_PLAYS[play], cov, (None, None), th.oc.play_calling, ta.dc.gameplanning, rng,
                                 formation=form, blitz=blitz, los=los, record=False, press=press)
            lost = res.fumble_lost
        else:
            res = plays2d.pass_2d(off, dfn, PASS_CONCEPTS[play], cov, blitz, None, (None, None), th.oc.play_calling, ta.dc.gameplanning, rng,
                                  100 - los, formation=form, press=press, record=False)
            lost = res.kind == "interception"
        out.append(-TURNOVER if lost else min(res.yards, 100 - los))
    return out


def _mean(v):
    return sum(v) / len(v)


def evaluate(play: str, n: int = 100) -> Dict:
    """{"average": moyenne sur tous les appels, "best_call": la meilleure réponse, "answered": valeur du jeu contre elle, "values": ...}."""
    half = max(1, n // 2)
    picking = {c: _mean(sample(play, c, half, seed=0)) for c in CALLS}
    best = min(picking, key=picking.get)
    held = {c: sample(play, c, half, seed=100_000) for c in CALLS}
    return {"play": play, "best_call": best, "answered": _mean(held[best]), "values": held[best],
            "average": _mean([_mean(v) for v in held.values()]), "by_call": {c: _mean(v) for c, v in held.items()}}


def compare(play: str, routes: Dict[str, str], n: int = 200) -> Dict:
    """
    Jeu modifié contre jeu d'origine, face à la meilleure réponse. `alert` : il gagne nettement plus que l'origine (au-delà du bruit de mesure),
    ou la modification le fait passer au-dessus du plafond des jeux existants. On prévient, rien n'est bloqué.
    """
    base = evaluate(play, n)
    with variant(play, routes):
        new = evaluate(play, n)
    gain = new["answered"] - base["answered"]
    diffs = [a - b for a, b in zip(new["values"], base["values"])]
    var = sum((d - _mean(diffs)) ** 2 for d in diffs) / max(1, len(diffs) - 1)
    noise = 2.0 * math.sqrt(var / len(diffs))
    return {"base": base, "new": new, "gain": gain, "noise": noise, "alert": gain - noise > MARGIN or (gain > noise and new["answered"] > CEILING["run" if play in RUN_PLAYS else "pass"]),
            "by_call": {c: new["by_call"][c] - base["by_call"][c] for c in CALLS}}


def supported() -> List[str]:
    return sorted(p for p in plays2d.RUN_PLAYS_2D if p in RUN_PLAYS) + sorted(p for p in plays2d.PASS_CONCEPTS_2D if p in PASS_CONCEPTS)


def _row(args):
    r = evaluate(*args)
    return {k: r[k] for k in ("play", "best_call", "answered", "average")}


def rank(n: int = 100, plays: Optional[List[str]] = None) -> List[Dict]:
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(_row, [(p, n) for p in plays or supported()]))
    return sorted(rows, key=lambda r: -r["answered"])


if __name__ == "__main__":
    for row in rank(int(sys.argv[1]) if len(sys.argv) > 1 else 100):
        kind = "run " if row["play"] in RUN_PLAYS else "pass"
        print(f"{kind} {row['play']:22} answered {row['answered']:6.2f}   average {row['average']:6.2f}   best answer {row['best_call'][0]} + {row['best_call'][1]}")
