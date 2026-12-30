"""
Calage du moteur abstrait sur le moteur 2D (la référence), jeu par jeu.

Chaque concept et chaque course ont des réglages propres au moteur abstrait (`Tuning.PASS_FIT`, `Tuning.RUN_FIT`) : ils rattrapent ce que ses formules générales ne voient pas
(la forme des tracés, un run-fit...). On joue le jeu en 2D pour cinq effectifs (de départ, attaque et défense à ±10 points), puis on cherche les réglages qui donnent les mêmes
rendements en abstrait, avec les mêmes unités, les mêmes appels et les mêmes tirages d'un essai à l'autre. Résultat : FootballEngine/abstract_fit.json, lu par resolve.py.
Le moteur 2D n'est jamais modifié. À relancer après un changement du 2D ou des concepts ; contrôle : python -m FootballEngine.agreement

Usage : python -m FootballEngine.fit_abstract [n par jeu en 2D] [mesures.json | -] [run | pass]     (le fichier de mesures est réutilisé s'il existe, sinon écrit ; run / pass : ne recaler que ce côté)
"""
import json
import os
import random
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

from FootballEngine import agreement, compare2d as C, plays2d, resolve as R, roster  # noqa: E402
from FootballEngine.playbook import BLITZES, COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS  # noqa: E402

OUT = os.path.join(ROOT, "FootballEngine", "abstract_fit.json")
SEED, TRIES, ROUNDS = 5, 700, 6
WEIGHT = {"base": 3.0}                                # l'effectif de départ compte plus que les extrêmes
START = {"pass": (0.0, 1.0, 1.0, 1.0, 1.0), "run": (0.0, 1.0)}
STEP = {"pass": (0.03, 0.12, 0.12, 0.25, 0.15), "run": (0.3, 0.2)}
LOW, HIGH = {"pass": (-0.35, 0.05, 0.0, 0.0, 0.1), "run": (-5.0, 0.0)}, {"pass": (0.25, 6.0, 2.5, 4.0, 4.0), "run": (6.0, 6.0)}
PULL = {"pass": (0.05, 0.05, 0.12, 0.1, 0.05), "run": (0.03, 0.05)}          # rappel vers la valeur neutre : un réglage ne bouge que si les mesures le demandent
_UNITS, _TAUGHT = {}, {}


def plays() -> list:
    """Les jeux que le 2D sait jouer : ce sont ceux qu'on peut comparer."""
    return [k for k in PASS_CONCEPTS if plays2d.supports("pass", k)] + [k for k in RUN_PLAYS if plays2d.supports("run", k)]


def _reference(args):
    play, scen, n = args
    return play, scen, dict(C.bench(play, n, SEED, agreement.SCENARIOS[scen], engines=("2d",))["2d"])


def _units(kind: str, scen: str) -> list:
    """Équipes, appels et situations de compare2d.bench (mêmes tirages), préparés une fois : seul le moteur abstrait tourne ensuite."""
    if (kind, scen) in _UNITS:
        return _UNITS[kind, scen]
    rng, out, boost = random.Random(SEED), [], agreement.SCENARIOS[scen]
    roster.load_team("Patriots")
    teams = sorted(roster._LEAGUE["teams"])
    for _ in range(TRIES):
        h, a = rng.sample(teams, 2)
        th, ta = roster.load_team(h).fresh(), roster.load_team(a).fresh()
        off = R.build_off_unit(th, OFF_PERSONNEL[C._pick(rng, {"11": .6, "12": .2, "21": .12, "10": .08})], kind)
        dfn = R.build_def_unit(ta, DEF_PERSONNEL[C._pick(rng, C.DEF_MIX)])
        cov, blitz = COVERAGES[C._pick(rng, C.COV_MIX)], BLITZES[C._pick(rng, C.BLITZ_MIX)]
        if boost:
            side, groups, delta = boost
            C._boost([p for p in (off if side == "off" else dfn).everyone() if p.position in groups], delta)
        form = C._pick(rng, {"under_center": .4, "shotgun": .4, "pistol": .2} if kind == "run" else {"shotgun": .7, "under_center": .2, "pistol": .1})
        press = cov.family == "man" and rng.random() < 0.4
        out.append((off, dfn, cov, blitz, form, press, rng.randint(15, 75), th.oc.play_calling, ta.dc.gameplanning))
    _UNITS[kind, scen] = out
    return out


def _abstract(play: str, scen: str) -> dict:
    kind, m = "run" if play in RUN_PLAYS else "pass", defaultdict(float)
    if _TAUGHT.get((kind, scen)) != play:                       # les unités resservent d'un jeu à l'autre : elles apprennent celui-ci
        for u in _units(kind, scen):
            C.learned(u[0], u[1], play)
        _TAUGHT[kind, scen] = play
    for i, (off, dfn, cov, blitz, form, press, los, oq, dq) in enumerate(_units(kind, scen)):
        rng = random.Random(SEED * 7919 + i)
        if kind == "run":
            y = min(R.resolve_run(off, dfn, RUN_PLAYS[play], cov, (None, None), oq, dq, rng, formation=form, blitz=blitz.extra_rushers > 0).yards, 100 - los)
            m["run_play.n"] += 1
            m["run_play.yds"] += y
            m["run_play.10p"] += y >= 10
            continue
        x = R.resolve_pass(off, dfn, PASS_CONCEPTS[play], cov, blitz, None, (None, None), oq, dq, rng, 100 - los, formation=form, press=press)
        m["pass_play.drop"] += 1
        m["pass_play.pressure"] += "pressure" in x.flags
        if x.kind == "sack":
            m["pass_play.sack_yds"] += x.yards
        elif x.kind == "scramble":
            m["pass_play.scr_yds"] += x.yards
        elif x.kind != "throwaway":
            m["pass_play.att"] += 1
            m["pass_play.cmp"] += x.kind == "complete"
            m["pass_play.int"] += x.kind == "interception"
            m["pass_play.yds"] += x.yards if x.kind == "complete" else 0
            m["pass_play.20p"] += x.kind == "complete" and x.yards >= 20
    return m


def _gap(kind: str, play: str, scen: str, ref: dict) -> list:
    """Écarts abstrait - 2D d'un jeu, en unités de tolérance : le rendement partout, et la forme (complétion, interceptions et pression, ou part des courses de 10 yards)."""
    m = _abstract(play, scen)
    a, b = C._per_play(m), C._per_play(ref)
    out = [WEIGHT.get(scen, 1.0) * (a - b) / agreement.tolerance(b)]
    if kind == "pass":
        for num, den, scale in (("cmp", "att", 0.04), ("int", "att", 0.012), ("pressure", "drop", 0.06), ("20p", "att", 0.03)):
            part = [t.get(f"pass_play.{num}", 0) / max(1, t.get(f"pass_play.{den}", 0)) for t in (m, ref)]
            out.append((1.0 if scen == "base" else 0.4) * (part[0] - part[1]) / scale)
    elif scen == "base":
        out.append(1.5 * (m["run_play.10p"] / m["run_play.n"] - ref.get("run_play.10p", 0) / ref["run_play.n"]) / 0.03)
        out.append(1.0 * (m["run_play.20p"] / m["run_play.n"] - ref.get("run_play.20p", 0) / ref["run_play.n"]) / 0.012)       # les longues courses font les touchdowns : leur part compte aussi
    return out


def fit(args):
    """Gauss-Newton amorti sur les réglages d'un jeu."""
    play, refs = args
    kind = "run" if play in RUN_PLAYS else "pass"
    table, step, lo, hi, neutral = R.Tuning.RUN_FIT if kind == "run" else R.Tuning.PASS_FIT, *(np.array(t[kind], float) for t in (STEP, LOW, HIGH, START))

    def residuals(x):
        table[play] = tuple(float(v) for v in x)
        return np.array([v for scen, ref in refs.items() for v in _gap(kind, play, scen, ref)] + list(np.array(PULL[kind]) * (x - neutral) / step))
    x = neutral.copy()
    r = residuals(x)
    start, lam = float(r @ r), 0.05
    for _ in range(ROUNDS):
        jac = np.array([(residuals(x + step * (np.arange(len(x)) == k)) - r) for k in range(len(x))]).T
        better = False
        for _ in range(4):
            d = np.linalg.solve(jac.T @ jac + lam * np.eye(len(x)) * (1.0 + np.trace(jac.T @ jac) / len(x)), -jac.T @ r)
            y = np.clip(x + np.clip(d, -6, 6) * step, lo, hi)
            q = residuals(y)
            if q @ q < r @ r - 1e-3:
                better, lam = q @ q < 0.98 * (r @ r), lam * 0.3
                x, r = y, q
                break
            lam *= 5
        if not better:
            break
    return play, [round(float(v), 3) for v in x], start, float(r @ r)


def main(n=600, cache=None, only=None):
    """only = "run" ou "pass" : on ne recale que ce côté, les réglages de l'autre restent ceux du fichier."""
    todo, refs = plays(), {}
    if only:
        todo = [p for p in todo if (p in RUN_PLAYS) == (only == "run")]
    if cache and os.path.exists(cache):
        with open(cache, encoding="utf-8") as f:
            refs = json.load(f)
    workers = max(1, os.cpu_count() or 2)
    with ProcessPoolExecutor(workers) as ex:
        jobs = [(p, s, n) for p in todo for s in agreement.SCENARIOS if f"{p}|{s}" not in refs]
        refs.update({f"{p}|{s}": m for p, s, m in ex.map(_reference, jobs)})
        if cache:
            with open(cache, "w", encoding="utf-8") as f:
                json.dump(refs, f)
        out = {"pass": {}, "run": {}}
        if only and os.path.exists(OUT):
            with open(OUT, encoding="utf-8") as f:
                old = json.load(f)
            out = {k: dict(old.get(k, {})) for k in out}
        if only != "pass":
            R.Tuning.RUN_FIT = {}
        if only != "run":
            R.Tuning.PASS_FIT = {}
        for play, x, before, after in ex.map(fit, [(p, {s: refs[f"{p}|{s}"] for s in agreement.SCENARIOS}) for p in todo]):
            out["run" if play in RUN_PLAYS else "pass"][play] = x
            print(f"{play:24} {before:8.1f} -> {after:6.1f}   {x}", flush=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("{" + ",\n".join(f'"{k}": {{\n' + ",\n".join(f' "{p}": {v}' for p, v in t.items()) + "\n}" for k, t in out.items()) + "}\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    main(int(a[0]) if a else 600, a[1] if len(a) > 1 and a[1] != "-" else None, a[2] if len(a) > 2 else None)
