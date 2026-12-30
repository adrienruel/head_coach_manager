"""
Calibrage du moteur 2D (phase 2D-V) : mêmes matchs (mêmes équipes, mêmes graines) joués par le moteur abstrait et par le moteur 2D,
comparés jeu par jeu sur le lot joué en 2D, puis sur le match complet (et contre les cibles NFL de balance.py).

    python -m FootballEngine.compare2d [nombre_de_matchs] [graine]

Le moteur abstrait reste la référence de la simulation de ligue : le 2D doit en reproduire les distributions (tolérance ±3 à 5 %).
"""
import random
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

from FootballEngine import gameplan, plays2d, roster
from FootballEngine.balance import TARGETS
from FootballEngine.events import caught
from FootballEngine.game import simulate_game
from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS


def _game(args):
    seed, h, a, engine = args
    th, ta = roster.load_team(h), roster.load_team(a)
    r = simulate_game(th, ta, seed=seed, plans={h: gameplan.ai_plan(th), a: gameplan.ai_plan(ta)}, engine=engine, keep_traces=False)
    return collect(r)


def collect(r) -> dict:
    """Compteurs bruts d'un match (additionnables)."""
    m = defaultdict(float)
    for e in r.events:
        if e.type not in ("run", "pass", "sack"):
            continue
        play = e.offense_call.get("play")
        is_2d = (play in plays2d.RUN_PLAYS_2D) or (play in plays2d.PASS_CONCEPTS_2D)
        if play in RUN_PLAYS:
            fam = "run_" + RUN_PLAYS[play].gap if is_2d else "run_other"
            m[f"{fam}.n"] += 1
            m[f"{fam}.yds"] += e.yards
            m[f"{fam}.stuff"] += e.yards <= 0
            m[f"{fam}.10p"] += e.yards >= 10
            m[f"{fam}.20p"] += e.yards >= 20
            m[f"{fam}.fumble"] += e.result == "fumble"
            m[f"{fam}.ysq"] += e.yards * e.yards
            continue
        fam = ("pass_" + (play if play in ("pa_post", "pa_boot") else PASS_CONCEPTS[play].depth)) if is_2d else "pass_other"
        m[f"{fam}.drop"] += 1
        m[f"{fam}.pressure"] += "pressure" in e.flags
        if e.type == "sack":
            m[f"{fam}.sack"] += 1
            m[f"{fam}.sack_yds"] += e.yards
            continue
        if e.result == "scramble":
            m[f"{fam}.scramble"] += 1
            m[f"{fam}.scr_yds"] += e.yards
            continue
        if e.result == "throwaway":
            m[f"{fam}.throwaway"] += 1
            continue
        m[f"{fam}.att"] += 1
        m[f"{fam}.cmp"] += caught(e)
        m[f"{fam}.int"] += e.result == "interception"
        m[f"{fam}.dpi"] += e.result == "dpi"
        m[f"{fam}.yds"] += e.yards if caught(e) else 0
        m[f"{fam}.20p"] += caught(e) and e.yards >= 20
    for team in (r.home, r.away):
        m["game.points"] += r.score[team]
    m["game.n"] += 2
    m["game.plays"] += sum(1 for e in r.events if e.type in ("run", "pass", "sack"))
    m["game.tds"] += sum(1 for e in r.events if e.touchdown)
    return m


def run(n=200, seed=0, engines=("abstract", "2d"), workers=None):
    rng = random.Random(seed)
    roster.load_team("Patriots")
    teams = sorted(roster._LEAGUE["teams"])
    jobs = []
    for i in range(n):
        h, a = rng.sample(teams, 2)
        jobs.append((seed * 100_000 + i, h, a))
    out = {}
    for eng in engines:
        total = defaultdict(float)
        with ProcessPoolExecutor(max_workers=workers) as ex:
            for m in ex.map(_game, [(s, h, a, eng) for s, h, a in jobs], chunksize=4):
                for k, v in m.items():
                    total[k] += v
        out[eng] = total
    return out


def metrics(t: dict) -> dict:
    """Indicateurs par famille de jeux."""
    out = {}
    fams = sorted({k.split(".")[0] for k in t})
    for f in fams:
        g = lambda k: t.get(f"{f}.{k}", 0.0)  # noqa: E731
        if f.startswith("run_"):
            n = max(1.0, g("n"))
            mean = g("yds") / n
            out[f] = {"n": g("n"), "ypc": mean, "stuff": g("stuff") / n, "10+": g("10p") / n, "20+": g("20p") / n,
                      "sd": max(0.0, g("ysq") / n - mean * mean) ** 0.5}
        elif f.startswith("pass_"):
            d, a = max(1.0, g("drop")), max(1.0, g("att"))
            out[f] = {"n": g("drop"), "cmp%": g("cmp") / a, "y/att": g("yds") / a, "int%": g("int") / a, "sack%": g("sack") / d,
                      "press%": g("pressure") / d, "scr%": g("scramble") / d, "away%": g("throwaway") / d, "20+": g("20p") / a,
                      "y/drop": (g("yds") + g("sack_yds") + g("scr_yds")) / d}
        elif f == "game":
            n = max(1.0, g("n"))
            out[f] = {"points": g("points") / n, "plays": g("plays") / n, "tds": g("tds") / n}
    return out


def print_compare(res):
    ms = {k: metrics(v) for k, v in res.items()}
    engines = list(ms)
    fams = sorted(set().union(*[set(m) for m in ms.values()]))
    for f in fams:
        keys = list(next(m[f] for m in ms.values() if f in m))
        print(f"\n{f}")
        for k in keys:
            vals = [ms[e].get(f, {}).get(k) for e in engines]
            cells = "  ".join(f"{e:>9}={v:8.3f}" if v is not None else f"{e:>9}=     n/a" for e, v in zip(engines, vals))
            delta = ""
            if len(vals) == 2 and None not in vals and k != "n" and abs(vals[0]) > 1e-9:
                delta = f"   gap {100 * (vals[1] - vals[0]) / abs(vals[0]):+6.1f} %"
            print(f"  {k:>8}  {cells}{delta}")
    g = ms.get("2d", {}).get("game")
    if g:
        print(f"\nNFL Target: points/team {TARGETS['points'][0]}, team actions {TARGETS['plays'][0]}")


# ----------------------------------------------------------------------------- banc d'essai jeu par jeu (plus rapide que des matchs complets)
DEF_MIX = {"4-3": 0.3, "nickel": 0.45, "3-4": 0.15, "dime": 0.1}
COV_MIX = {"cover_3": 0.3, "cover_1": 0.2, "cover_2": 0.15, "cover_4": 0.15, "man": 0.07, "cover_6": 0.08, "two_man": 0.05}
BLITZ_MIX = {"none": 0.72, "lb": 0.12, "db": 0.06, "zone": 0.07, "all_out": 0.03}


def _pick(rng, table):
    return rng.choices(list(table), list(table.values()))[0]


def _boost(players, delta: float):
    for p in players:
        p.a = {k: min(99.0, v + delta) if v > 15 else v for k, v in p.a.items()}      # attributs « réels » seulement (pas les 10 par défaut)


KNOWN = (77.0, 74.0)            # maîtrise du jeu par l'attaque et de l'appel par la défense dans un vrai match (médianes d'une saison)


def learned(off, dfn, play: str) -> None:
    """
    Les deux équipes connaissent leur appel comme dans un vrai match. Sans cela le banc jouait des jeux jamais travaillés : routes coupées trop court, et le
    moteur abstrait rattrapait en yards après réception des yards qu'il redonnait en double quand le jeu était maîtrisé.
    """
    from FootballEngine import assignments as AS, knowledge as KN
    for p in off.everyone():
        p.mastery = {**(p.mastery or {}), **{k: KNOWN[0] for k in [play] + AS.skills_for(p.position, play)}}
        p.play_adj = KN.exec_points(KNOWN[0])
    for p in dfn.everyone():
        p.play_adj = KN.exec_points(KNOWN[1])


def bench(play: str, n: int = 400, seed: int = 0, boost=None, engines=("abstract", "2d")):
    """
    Le même jeu, n fois, joué par les deux moteurs avec les mêmes unités et les mêmes appels défensifs.
    boost = ("off" | "def", ("WR", "TE"), delta) : on remonte un groupe de joueurs pour mesurer la sensibilité aux attributs.
    """
    from FootballEngine import resolve as R
    from FootballEngine.playbook import BLITZES, COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL
    rng = random.Random(seed)
    roster.load_team("Patriots")
    teams = sorted(roster._LEAGUE["teams"])
    kind = "run" if play in RUN_PLAYS else "pass"
    stats = {"abstract": defaultdict(float), "2d": defaultdict(float)}
    for i in range(n):
        h, a = rng.sample(teams, 2)
        th, ta = roster.load_team(h).fresh(), roster.load_team(a).fresh()
        pers = _pick(rng, {"11": .6, "12": .2, "21": .12, "10": .08})
        off = R.build_off_unit(th, OFF_PERSONNEL[pers], kind)
        dfn = R.build_def_unit(ta, DEF_PERSONNEL[_pick(rng, DEF_MIX)])
        cov, blitz = COVERAGES[_pick(rng, COV_MIX)], BLITZES[_pick(rng, BLITZ_MIX)]
        if boost:
            side, groups, delta = boost
            unit = off if side == "off" else dfn
            _boost([p for p in unit.everyone() if p.position in groups], delta)
        learned(off, dfn, play)
        form = _pick(rng, {"under_center": .4, "shotgun": .4, "pistol": .2}) if kind == "run" else _pick(rng, {"shotgun": .7, "under_center": .2, "pistol": .1})
        press = cov.family == "man" and rng.random() < 0.4
        los = rng.randint(15, 75)
        for eng in engines:
            r2 = random.Random(seed * 7919 + i)
            m = stats[eng]
            if kind == "run":
                p = RUN_PLAYS[play]
                if eng == "abstract":
                    res = R.resolve_run(off, dfn, p, cov, (None, None), th.oc.play_calling, ta.dc.gameplanning, r2, formation=form, blitz=blitz.extra_rushers > 0)
                else:
                    res = plays2d.run_2d(off, dfn, p, cov, (None, None), th.oc.play_calling, ta.dc.gameplanning, r2, formation=form, blitz=blitz,
                                         los=los, record=False, press=press)
                y = min(res.yards, 100 - los)
                m["run_play.n"] += 1
                m["run_play.yds"] += y
                m["run_play.stuff"] += y <= 0
                m["run_play.10p"] += y >= 10
                m["run_play.20p"] += y >= 20
                m["run_play.ysq"] += y * y
            else:
                c = PASS_CONCEPTS[play]
                if eng == "abstract":
                    res = R.resolve_pass(off, dfn, c, cov, blitz, None, (None, None), th.oc.play_calling, ta.dc.gameplanning, r2, 100 - los,
                                         formation=form, press=press)
                else:
                    res = plays2d.pass_2d(off, dfn, c, cov, blitz, None, (None, None), th.oc.play_calling, ta.dc.gameplanning, r2, 100 - los,
                                          formation=form, press=press, record=False)
                f = "pass_play"
                m[f"{f}.drop"] += 1
                m[f"{f}.pressure"] += "pressure" in res.flags
                if res.kind == "sack":
                    m[f"{f}.sack"] += 1
                    m[f"{f}.sack_yds"] += res.yards
                elif res.kind == "scramble":
                    m[f"{f}.scramble"] += 1
                    m[f"{f}.scr_yds"] += res.yards
                elif res.kind == "throwaway":
                    m[f"{f}.throwaway"] += 1
                else:
                    m[f"{f}.att"] += 1
                    m[f"{f}.cmp"] += res.kind == "complete"
                    m[f"{f}.int"] += res.kind == "interception"
                    m[f"{f}.yds"] += res.yards if res.kind == "complete" else 0
                    m[f"{f}.20p"] += res.kind == "complete" and res.yards >= 20
    return stats


SENSITIVITY = [("off", ("QB",), "passe"), ("off", ("WR", "TE"), "passe"), ("off", ("OL",), "passe"), ("def", ("DL",), "passe"),
               ("def", ("CB", "S"), "passe"), ("off", ("OL",), "course"), ("off", ("RB",), "course"), ("def", ("DL", "LB"), "course")]


def sensitivity(n: int = 600, delta: float = 10.0, seed: int = 0):
    """Effet de +delta points sur un groupe : yards par dropback (passes) ou par course, dans les deux moteurs."""
    out = []
    for side, groups, kind in SENSITIVITY:
        plays = ("short", "intermediate", "deep") if kind == "passe" else ("inside_center", "outside_left")
        row = {}
        for eng in ("abstract", "2d"):
            base = boosted = 0.0
            for play in plays:
                b0 = bench(play, n // len(plays), seed)[eng]
                b1 = bench(play, n // len(plays), seed, (side, groups, delta))[eng]
                base += _per_play(b0)
                boosted += _per_play(b1)
            row[eng] = (boosted - base) / len(plays)
        out.append((f"{'+'.join(groups)} ({'attaque' if side == 'off' else 'défense'}, {kind})", row))
    return out


def _per_play(m):
    if m.get("run_play.n"):
        return m["run_play.yds"] / m["run_play.n"]
    d = max(1.0, m.get("pass_play.drop", 0.0))
    # une interception compte pour -45 yards (valeur de terrain perdue)
    return (m.get("pass_play.yds", 0.0) + m.get("pass_play.sack_yds", 0.0) + m.get("pass_play.scr_yds", 0.0) - 45.0 * m.get("pass_play.int", 0.0)) / d


def print_sensitivity(rows, delta=10.0):
    print(f"Sensitivity : +{delta:.0f} attribute points on a group (yards per play, with INT = -45)")
    for label, row in rows:
        print(f"  {label:38} abstrait {row['abstract']:+6.2f}   2D {row['2d']:+6.2f}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if a and a[0] == "sens":
        print_sensitivity(sensitivity(int(a[1]) if len(a) > 1 else 600))
    else:
        print_compare(run(int(a[0]) if a else 200, int(a[1]) if len(a) > 1 else 0))


# ----------------------------------------------------------------------------- ajustement automatique des constantes (2D-V)
TUNE_PLAYS = ("inside_center", "inside_left", "outside_right", "short", "intermediate", "deep", "pa_post", "pa_boot")
# (métrique, poids) : écarts relatifs au carré contre le moteur abstrait
TUNE_RUN = (("ypc", 1.0), ("stuff", 0.5), ("10+", 0.5))
TUNE_PASS = (("y/drop", 1.0), ("cmp%", 1.0), ("int%", 0.3), ("sack%", 0.3))


def _family_metrics(play, stats):
    m = metrics(stats)
    return m["run_play"] if "run_play" in m else m["pass_play"]


def tune_loss(reference, n=250, seed=11, plays=TUNE_PLAYS, verbose=False):
    loss = 0.0
    for play in plays:
        got = _family_metrics(play, bench(play, n, seed, engines=("2d",))["2d"])
        ref = reference[play]
        for key, w in (TUNE_RUN if play in RUN_PLAYS else TUNE_PASS):
            denom = max(abs(ref[key]), 0.02 if key.endswith("%") or key in ("stuff", "10+") else 0.5)
            loss += w * ((got[key] - ref[key]) / denom) ** 2
            if verbose:
                print(f"  {play:14} {key:7} 2D {got[key]:7.3f}  abstrait {ref[key]:7.3f}")
    return loss


def tune(knobs, n=250, seed=11, rounds=2, plays=TUNE_PLAYS):
    """
    Recherche par coordonnées sur des constantes de plays2d.T2 (knobs = {nom: (pas relatif, min, max)}), avec les mêmes graines à chaque
    évaluation (nombres aléatoires communs) pour comparer des réglages sans bruit. Retourne les meilleures valeurs trouvées.
    """
    T2 = plays2d.T2
    reference = {p: _family_metrics(p, bench(p, n, seed, engines=("abstract",))["abstract"]) for p in plays}
    best = tune_loss(reference, n, seed, plays)
    print(f"sacks {best:.3f}")
    for r in range(rounds):
        for name, (step, lo, hi) in knobs.items():
            base = getattr(T2, name)
            for factor in (1 + step, 1 - step):
                val = min(hi, max(lo, base * factor))
                setattr(T2, name, val)
                loss = tune_loss(reference, n, seed, plays)
                if loss < best - 1e-6:
                    best, base = loss, val
                    print(f"  tour {r + 1} : {name} = {val:.4g} -> loss {loss:.3f}")
                    break
                setattr(T2, name, base)
            setattr(T2, name, base)
    tune_loss(reference, n, seed, plays, verbose=True)
    return {name: getattr(T2, name) for name in knobs}


CALIBRATED_CONCEPTS = ("short", "intermediate", "deep", "pa_post", "pa_boot", "slant", "mesh", "hitch", "curl", "dig", "out", "flood", "post",
                       "verticals", "corner", "screen")


def calibrate_concepts(n=500, seed=11, concepts=CALIBRATED_CONCEPTS, lo=-30.0, hi=30.0, iters=7):
    """
    Recale chaque concept joué en 2D sur le moteur abstrait (yards par dropback, INT = -45) : bissection sur plays2d.T2.CONCEPT_ADJ, des
    points de contexte communs à tous les receveurs du concept. L'espace garde les écarts entre concepts selon la couverture ; la moyenne
    du concept reste celle du moteur de référence. Retourne le dictionnaire à recopier dans T2.CONCEPT_ADJ.
    """
    adj = dict(plays2d.T2.CONCEPT_ADJ)
    for c in concepts:
        target = _per_play(bench(c, n, seed, engines=("abstract",))["abstract"])
        a, b = lo, hi
        for _ in range(iters):
            mid = (a + b) / 2
            plays2d.T2.CONCEPT_ADJ = {**adj, c: mid}
            got = _per_play(bench(c, n, seed, engines=("2d",))["2d"])
            if got > target:
                b = mid
            else:
                a = mid
        adj[c] = round((a + b) / 2, 1)
        plays2d.T2.CONCEPT_ADJ = dict(adj)
        print(f"  {c:13} cible {target:5.2f}  setting {adj[c]:+5.1f}  2D {_per_play(bench(c, n, seed, engines=('2d',))['2d']):5.2f}")
    return adj


CALIBRATED_RUNS = ("inside_left", "inside_center", "inside_right", "outside_left", "outside_right", "draw", "counter_left", "counter_right",
                   "qb_sneak")


def calibrate_runs(n=600, seed=11, plays=CALIBRATED_RUNS, lo=-20.0, hi=20.0, iters=6):
    """Même principe que calibrate_concepts pour les courses (yards par course) : plays2d.T2.RUN_ADJ."""
    adj = dict(plays2d.T2.RUN_ADJ)
    for p in plays:
        target = _per_play(bench(p, n, seed, engines=("abstract",))["abstract"])
        a, b = lo, hi
        for _ in range(iters):
            mid = (a + b) / 2
            plays2d.T2.RUN_ADJ = {**adj, p: mid}
            if _per_play(bench(p, n, seed, engines=("2d",))["2d"]) > target:
                b = mid
            else:
                a = mid
        adj[p] = round((a + b) / 2, 1)
        plays2d.T2.RUN_ADJ = dict(adj)
        print(f"  {p:13} cible {target:5.2f}  setting {adj[p]:+5.1f}  2D {_per_play(bench(p, n, seed, engines=('2d',))['2d']):5.2f}")
    return adj


# ----------------------------------------------------------------------------- recalage des concepts au niveau des matchs
def _concept_game(args):
    seed, h, a, eng, adj = args
    if adj is not None:
        plays2d.T2.CONCEPT_ADJ = adj
    th, ta = roster.load_team(h), roster.load_team(a)
    r = simulate_game(th, ta, seed=seed, plans={h: gameplan.ai_plan(th), a: gameplan.ai_plan(ta)}, engine=eng, keep_traces=False)
    m = defaultdict(float)
    for e in r.events:
        if e.type not in ("pass", "sack"):
            continue
        p = e.offense_call.get("play")
        m[p + ".n"] += 1
        m[p + ".y"] += e.yards if (e.type == "sack" or e.result in ("complete", "scramble")) else 0
    m["points"] += sum(r.score.values())
    m["teams"] += 2
    return m


def _concept_run(n, seed, eng, adj=None, workers=None):
    rng = random.Random(seed)
    roster.load_team("Patriots")
    teams = sorted(roster._LEAGUE["teams"])
    jobs = [(seed * 100_000 + i, *rng.sample(teams, 2), eng, adj) for i in range(n)]
    total = defaultdict(float)
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for m in ex.map(_concept_game, jobs, chunksize=4):
            for k, v in m.items():
                total[k] += v
    return total


def calibrate_concepts_games(n=400, seed=3, iters=3, slope=0.09, damp=0.6, min_n=120):
    """
    Recale T2.CONCEPT_ADJ sur les yards par dropback de chaque concept mesurés EN MATCH (situations, plans, 3e essai, zone rouge compris),
    contre le moteur abstrait joué sur les mêmes matchs. slope : yards par dropback gagnés par point de contexte (estimation).
    """
    def ydrop(t):
        return {k[:-2]: (t[k[:-2] + ".y"] / t[k], t[k]) for k in t if k.endswith(".n")}
    target = ydrop(_concept_run(n, seed, "abstract"))
    adj = dict(plays2d.T2.CONCEPT_ADJ)
    for it in range(iters):
        got = _concept_run(n, seed, "2d", adj)
        print(f"iteration {it + 1} : points / 2D team {got['points'] / got['teams']:.2f}")
        for p, (yb, nb) in sorted(ydrop(got).items()):
            if p not in target or p not in plays2d.PASS_CONCEPTS_2D or nb < min_n:
                continue
            step = max(-8.0, min(8.0, (target[p][0] - yb) / slope * damp))
            adj[p] = round(adj.get(p, 0.0) + step, 1)
            print(f"  {p:13} cible {target[p][0]:5.2f}  2D {yb:5.2f}  setting {adj[p]:+6.1f}")
    plays2d.T2.CONCEPT_ADJ = dict(adj)
    return adj
