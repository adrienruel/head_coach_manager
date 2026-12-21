"""
Banc de test d'un jeu, joué bien travaillé par l'attaque (moteur 2D). Deux questions :

    mauvais   : contre une défense qui ne l'a pas préparé (appel au hasard, aucun tag, maîtrise faible), il ne rapporte rien ;
    trop fort : contre une défense qui l'attend (meilleure couverture et blitz, tags justes, maîtrise complète), il rapporte encore.

Valeur = yards par action, une interception ou un fumble perdu comptant -45. Les effectifs sont tirés au hasard dans la ligue : on juge le
jeu, pas les joueurs de celui qui l'a dessiné. On prévient, rien n'est bloqué.

    python -m FootballEngine.play_lab [tirages]        # note tous les jeux joués en 2D (environ 12 minutes sur 2 coeurs à 360)
"""
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Dict, List, Optional

from FootballEngine import assignments as AS, custom_play as CP, knowledge as KN, plays2d, resolve as R, roster, schemes as SCH
from FootballEngine.playbook import (BLITZES, COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS, formation_allowed)

CALLS = [(c, b) for c in COVERAGES for b in ("none", "lb", "db", "all_out")]
TURNOVER = 45.0
WORKED, UNWORKED = 100.0, 30.0        # maîtrise d'un jeu bien travaillé / jamais travaillé
COV_MIX = {"cover_3": 0.3, "cover_1": 0.2, "cover_2": 0.15, "cover_4": 0.15, "man": 0.07, "cover_6": 0.08, "two_man": 0.05}
BLITZ_MIX = {"none": 0.75, "lb": 0.14, "db": 0.08, "all_out": 0.03}
# seuils (décembre 2026, 360 tirages) : mauvais = moins de la moitié du jeu médian contre une défense non préparée ;
# trop fort = nettement au-dessus du 9e décile des jeux contre une défense qui les attend (passes 1,6 ; courses 1,5)
BAD = {"pass": 3.9, "run": 2.9}
TOO_STRONG = {"pass": 3.0, "run": 2.5}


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


def _drill(off, dfn, play: str, defense_mastery: float):
    """Attaque qui maîtrise le jeu ; défense à la maîtrise donnée (mêmes points d'exécution qu'en match, Game._play_adjust)."""
    for p in off.everyone():
        keys = [play] + AS.skills_for(p.position, play)
        p.mastery = {**p.mastery, **{k: WORKED for k in keys}}             # copie : le dictionnaire est partagé avec le cache de la ligue
        p.play_adj = KN.exec_points(WORKED)
    for p in dfn.everyone():
        p.play_adj = KN.exec_points(defense_mastery)


def sample(play: str, call, n: int, seed: int = 0, tags=(None, None), drill: Optional[float] = None,
           custom: Optional[CP.CustomPlay] = None) -> List[float]:
    """
    Valeur de `n` actions du jeu contre un appel défensif (couverture, blitz) et ses tags (course / passe, précision).
    `drill` : attaque qui maîtrise le jeu et maîtrise de la défense ; None : maîtrises telles que dans la ligue.
    `custom` : version personnalisée du jeu (sa formation et ses tracés).
    """
    cov, blitz = COVERAGES[call[0]], BLITZES[call[1]]
    kind = "run" if play in RUN_PLAYS else "pass"
    layout = {}
    motion = custom.motion if custom is not None else None
    concept, key, run_play = PASS_CONCEPTS.get(play), play, RUN_PLAYS.get(play)
    if custom is None:
        form, code = _look(play)
    else:
        built = CP.build(custom)
        if not built.legal or custom.play != play:
            raise ValueError(f"illegal custom play: {built.errors}")
        form, code = custom.snap, custom.personnel
        layout = {"spots": built.spots} if kind == "run" else {"spots": built.spots, "routes": built.routes}
        if built.concept:
            concept, run_play, key = built.concept, built.concept, built.concept.id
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
        if drill is not None:
            _drill(off, dfn, key, drill)
        if kind == "run":
            res = plays2d.run_2d(off, dfn, run_play, cov, tags, th.oc.play_calling, ta.dc.gameplanning, rng,
                                 formation=form, blitz=blitz, los=los, record=False, press=press,
                                 motion=motion, motion_key=str(i), **layout)
            lost = res.fumble_lost
        else:
            res = plays2d.pass_2d(off, dfn, concept, cov, blitz, None, tags, th.oc.play_calling, ta.dc.gameplanning, rng,
                                  100 - los, formation=form, press=press, record=False, motion=motion, motion_key=str(i), **layout)
            lost = res.kind == "interception"
        out.append(-TURNOVER if lost else min(res.yards, 100 - los))
    return out


def _mean(v):
    return sum(v) / len(v)


def supported() -> List[str]:
    return sorted(p for p in plays2d.RUN_PLAYS_2D if p in RUN_PLAYS) + sorted(p for p in plays2d.PASS_CONCEPTS_2D if p in PASS_CONCEPTS)


# ----------------------------------------------------------------------------- barème : mauvais / trop fort
def _random_call(i: int):
    pick = random.Random(i * 31 + 7)
    cov = pick.choices(list(COV_MIX), list(COV_MIX.values()))[0]
    return cov, pick.choices(list(BLITZ_MIX), list(BLITZ_MIX.values()))[0]


def unprepared(play: str, n: int = 200, custom=None) -> float:
    """Jeu bien travaillé contre une défense qui ne l'a pas préparé : appel au hasard, aucun tag, maîtrise faible."""
    return _mean([sample(play, _random_call(i), 1, seed=i, drill=UNWORKED, custom=custom)[0] for i in range(n)])


def prepared(play: str, n: int = 200, held: int = 100_000, custom=None) -> Dict:
    """Jeu bien travaillé contre une défense qui l'attend : meilleure couverture et blitz, tags justes s'ils l'aident, maîtrise complète."""
    kind = "run" if play in RUN_PLAYS else "pass"
    own = CP.build(custom).concept if custom is not None and custom.concept else None
    detail = (own or RUN_PLAYS[play]).gap if kind == "run" else (own or PASS_CONCEPTS[play]).depth
    right = (kind, detail)
    # recherche en deux temps : avec peu de tirages par appel, la vraie meilleure réponse passe souvent inaperçue (vu sur dagger : 7 yards d'écart)
    rough = {c: _mean(sample(play, c, max(1, n // 6), tags=right, drill=WORKED, custom=custom)) for c in CALLS}
    finalists = sorted(rough, key=rough.get)[:5]
    close = {c: _mean(sample(play, c, n, seed=40_000, tags=right, drill=WORKED, custom=custom)) for c in finalists}
    call = min(close, key=close.get)
    options = ((None, None), (kind, None), right)          # contre un écran, annoncer « passe » se paie : la défense choisit
    tags = min(options, key=lambda t: _mean(sample(play, call, n, seed=60_000, tags=t, drill=WORKED, custom=custom)))
    return {"value": _mean(sample(play, call, n, seed=held, tags=tags, drill=WORKED, custom=custom)), "call": call, "tags": tags}


def verdict(kind: str, unprepared_value: float, prepared_value: float) -> str:
    """« too_strong », « bad » ou « ok »."""
    if prepared_value > TOO_STRONG[kind]:
        return "too_strong"
    return "bad" if unprepared_value < BAD[kind] else "ok"


def grade(play: str, n: int = 360, custom=None) -> Dict:
    kind = "run" if play in RUN_PLAYS else "pass"
    weak, ready = unprepared(play, n, custom), prepared(play, n, custom=custom)
    return {"play": play, "kind": kind, "unprepared": weak, **ready, "verdict": verdict(kind, weak, ready["value"])}


def _grade(args):
    return grade(*args)


def grade_all(n: int = 360, plays: Optional[List[str]] = None) -> List[Dict]:
    with ProcessPoolExecutor() as pool:
        return list(pool.map(_grade, [(p, n) for p in plays or supported()]))


def check(custom: CP.CustomPlay, n: int = 360) -> Dict:
    """Jeu personnalisé contre son jeu de base ; `alert` si la version du joueur est trop forte (on prévient, rien n'est bloqué)."""
    new = grade(custom.play, n, custom)
    return {"base": grade(custom.play, n), "custom": new, "alert": new["verdict"] == "too_strong"}


def table(rows: List[Dict]) -> str:
    return "\n".join(f"{r['kind']:4} {r['play']:22} unprepared {r['unprepared']:6.2f}   prepared {r['value']:6.2f}   {r['verdict']}"
                     for r in sorted(rows, key=lambda r: (r["kind"], -r["value"])))


if __name__ == "__main__":
    print(table(grade_all(int(sys.argv[1]) if len(sys.argv) > 1 else 360)))
