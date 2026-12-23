"""
Accord entre le moteur abstrait et le moteur 2D, à plusieurs niveaux de qualité d'effectif.

Pourquoi : deux moteurs peuvent s'accorder sur un effectif moyen et diverger dès que les notes changent (le 2D réagit parfois deux fois plus que l'abstrait). On rejoue donc les
mêmes jeux, avec les mêmes unités et les mêmes tirages (voir compare2d.bench), pour cinq scénarios : effectif de départ, attaque -10 / +10, défense -10 / +10 points d'attributs.
La mesure est le rendement par jeu (yards par dropback ou par course, interception = -45 yards) ; l'écart toléré est de 10 % entre les deux moteurs.

Le test ne dépend pas du niveau de l'effectif du dossier : les deux moteurs voient toujours les mêmes joueurs, seul l'écart relatif compte.

Usage : python -m FootballEngine.agreement [n par jeu] [graine]
"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from FootballEngine import compare2d  # noqa: E402

TOLERANCE = 0.10
FLOOR = 3.0               # un rendement proche de zéro n'a pas d'écart relatif qui ait un sens : on rapporte l'écart à max(|2D|, FLOOR) yards
PASS_PLAYS = ("short", "intermediate", "deep", "slant", "curl", "pa_post", "pa_boot", "sprint_out")
RUN_PLAYS = ("inside_center", "outside_left")
OFFENSE = ("QB", "RB", "WR", "TE", "OL")
DEFENSE = ("DL", "LB", "CB", "S")
SCENARIOS = {"base": None, "attaque -10": ("off", OFFENSE, -10.0), "attaque +10": ("off", OFFENSE, 10.0),
             "défense -10": ("def", DEFENSE, -10.0), "défense +10": ("def", DEFENSE, 10.0)}
PLAYS = ("short", "intermediate", "deep", "slant", "curl", "pa_post", "pa_boot", "sprint_out", "inside_center", "outside_left")


def _cell(args):
    play, scenario, n, seed = args
    stats = compare2d.bench(play, n, seed, SCENARIOS[scenario])
    return play, scenario, {eng: compare2d._per_play(stats[eng]) for eng in ("abstract", "2d")}


def table(n=500, seed=5, workers=None, plays=PLAYS, scenarios=tuple(SCENARIOS)):
    jobs = [(p, s, n, seed) for p in plays for s in scenarios]
    with ProcessPoolExecutor(max_workers=workers or max(1, (os.cpu_count() or 2) - 1)) as ex:
        return {(p, s): v for p, s, v in ex.map(_cell, jobs)}


def gap(row):
    """Écart relatif de l'abstrait au 2D (le 2D est la référence), avec un plancher pour les rendements proches de zéro."""
    ref = row["2d"]
    return (row["abstract"] - ref) / max(abs(ref), FLOOR)


def families(res):
    """Rendement moyen par famille (passes, courses) et par scénario : l'échantillon est regroupé, le bruit d'échantillonnage tombe à ~3 %."""
    out = {}
    for fam, plays in (("passes", PASS_PLAYS), ("courses", RUN_PLAYS)):
        for s in dict.fromkeys(s for _, s in res):
            cells = [res[(p, s)] for p in plays if (p, s) in res]
            if cells:
                out[(fam, s)] = {e: sum(c[e] for c in cells) / len(cells) for e in ("abstract", "2d")}
    return out


def report(res):
    plays = sorted({p for p, _ in res}, key=list(PLAYS).index)
    scen = list(dict.fromkeys(s for _, s in res))
    print(f"{'':16}" + "".join(f"{s:>22}" for s in scen))
    worst = 0.0
    for p in plays:
        cells = []
        for s in scen:
            r = res[(p, s)]
            g = gap(r)
            worst = max(worst, abs(g))
            cells.append(f"{r['abstract']:5.2f}/{r['2d']:5.2f} {g:+6.1%}")
        print(f"{p:16}" + "".join(f"{c:>22}" for c in cells))
    fam = families(res)
    print("-- par famille (la mesure du test)")
    fworst = 0.0
    for f in ("passes", "courses"):
        cells = []
        for s in scen:
            r = fam[(f, s)]
            g = gap(r)
            fworst = max(fworst, abs(g))
            cells.append(f"{r['abstract']:5.2f}/{r['2d']:5.2f} {g:+6.1%}")
        print(f"{f:16}" + "".join(f"{c:>22}" for c in cells))
    print(f"pire écart par jeu : {worst:.1%} ; par famille : {fworst:.1%} (tolérance {TOLERANCE:.0%})")
    return fworst


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    report(table(int(a[0]) if a else 500, int(a[1]) if len(a) > 1 else 5))
