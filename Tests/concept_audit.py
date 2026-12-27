"""
Revue des concepts de passe : qui se marche dessus ? Chaque concept est joué dans chaque formation, et on relève les receveurs qui occupent le même endroit.
    python -m Tests.concept_audit [tirages] [--detail concept]        (depuis une copie du jeu qui a des effectifs)
"""
import math
import random
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from FootballEngine import geometry as G, plays2d, resolve as R, roster
from FootballEngine.playbook import BLITZES, COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, PASS_CONCEPTS, formation_allowed

FORMS = [("shotgun", "11"), ("trips", "11"), ("bunch", "11"), ("empty", "11"), ("shotgun", "10"), ("under_center", "12"), ("i_form", "21")]
CLOSE = 1.0                      # yards : deux joueurs au même endroit
ELIGIBLE = ("WR", "TE", "RB")
COVS = ("cover_3", "cover_1", "cover_2")


def looks():
    return [(f, c) for f, c in FORMS if formation_allowed(f, c, "pass")]


def run(concept, form, code, seed):
    pick = random.Random(seed)
    roster.load_team("Patriots")
    h, a = pick.sample(sorted(roster._LEAGUE["teams"]), 2)
    th, ta = roster.load_team(h).fresh(), roster.load_team(a).fresh()
    off = R.build_off_unit(th, OFF_PERSONNEL[code], "pass")
    dfn = R.build_def_unit(ta, DEF_PERSONNEL["nickel" if code in ("11", "10") else "4-3"])
    res = plays2d.pass_2d(off, dfn, PASS_CONCEPTS[concept], COVERAGES[COVS[seed % 3]], BLITZES["none"], None, (None, None), 70, 70,
                          random.Random(seed * 7919 + 1), 60, formation=form, record=True)
    return res.trace


def collisions(trace, concept):
    """{(étiquette, étiquette): (instant, distance)} des receveurs à moins de CLOSE yard, entre 0,3 s après le snap et le lancer (+1 s)."""
    scale, dt = trace["scale"], trace["dt"]
    players = trace["players"]
    table = G.CONCEPT_ROUTES.get(concept, {})
    who = [i for i, p in enumerate(players) if p["team"] == "O" and p["group"] in ELIGIBLE and table.get(p["label"]) != "block"]      # un bloqueur n'est pas un receveur
    end = next((m["t"] for m in trace["marks"] if m["type"] in ("throw", "sack", "scramble")), 3.0) + 1.0
    found = {}
    for k, frame in enumerate(trace["frames"]):
        t = k * dt
        if t < 0.3 or t > end:
            continue
        for x, i in enumerate(who):
            for j in who[x + 1:]:
                d = math.hypot(frame[2 * i] - frame[2 * j], frame[2 * i + 1] - frame[2 * j + 1]) / scale
                key = tuple(sorted((players[i]["label"], players[j]["label"])))
                if d < CLOSE and (key not in found or d < found[key][1]):
                    found[key] = (round(t, 1), round(d, 2))
    return found


def job(args):
    concept, form, code, n = args
    pairs, hit = Counter(), 0
    for seed in range(n):
        found = collisions(run(concept, form, code, seed), concept)
        hit += bool(found)
        pairs.update(found.keys())
    return concept, form, code, hit / n, pairs


def main(n=12):
    jobs = [(c, f, p, n) for c in PASS_CONCEPTS for f, p in looks()]
    rows = {}
    with ProcessPoolExecutor() as pool:
        for concept, form, code, share, pairs in pool.map(job, jobs, chunksize=4):
            rows.setdefault(concept, []).append((share, f"{form}/{code}", pairs))
    total = sum(s for r in rows.values() for s, _, _ in r) / len(jobs)
    print(f"{len(rows)} concepts x {len(looks())} formations : {100 * total:.1f} % des actions avec deux receveurs au même endroit")
    for concept, r in sorted(rows.items(), key=lambda kv: -max(s for s, _, _ in kv[1])):
        bad = [(s, look, p) for s, look, p in r if s >= 0.25]
        if bad:
            print(f"  {concept:16}", "; ".join(f"{look} {100 * s:.0f}% {'+'.join('-'.join(k) for k, _ in p.most_common(2))}" for s, look, p in sorted(bad, reverse=True, key=lambda x: x[0])[:4]))


if __name__ == "__main__":
    main(*(int(a) for a in sys.argv[1:2]))
