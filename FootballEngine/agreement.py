"""
Accord entre le moteur abstrait et le moteur 2D, à plusieurs niveaux de qualité d'effectif.

Pourquoi : deux moteurs peuvent s'accorder sur un effectif moyen et diverger dès que les notes changent (le 2D réagit parfois deux fois plus que l'abstrait). On rejoue donc les
mêmes jeux, avec les mêmes unités et les mêmes tirages (voir compare2d.bench), pour cinq scénarios : effectif de départ, attaque -10 / +10, défense -10 / +10 points d'attributs.
La mesure est le rendement par jeu (yards par dropback ou par course, interception = -45 yards) ; l'écart toléré est de 10 % ou 1 yard.
Le calage du moteur abstrait sur ces mesures se fait avec FootballEngine/fit_abstract.py.

Le test ne dépend pas du niveau de l'effectif du dossier : les deux moteurs voient toujours les mêmes joueurs, seul l'écart relatif compte.

Usage : python -m FootballEngine.agreement [n par jeu] [graine]
"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from FootballEngine import compare2d  # noqa: E402

TOLERANCE, YARD = 0.10, 1.0       # écart permis : 10 % du rendement 2D, ou 1 yard quand 10 % font moins (un rendement proche de zéro n'a pas d'écart relatif qui ait un sens)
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


def tolerance(ref: float) -> float:
    """Yards d'écart permis pour un rendement 2D donné."""
    return max(YARD, TOLERANCE * abs(ref))


def gap(row):
    """Écart de l'abstrait au 2D (la référence) en part de la tolérance : au-delà de 1 en valeur absolue, les moteurs ne sont plus d'accord."""
    return (row["abstract"] - row["2d"]) / tolerance(row["2d"])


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
    plays = list(dict.fromkeys(p for p, _ in res))
    scen = list(dict.fromkeys(s for _, s in res))
    print(f"{'':16}" + "".join(f"{s:>22}" for s in scen))
    worst, over, total = 0.0, 0, 0
    for p in plays:
        cells = []
        for s in scen:
            r = res[(p, s)]
            g = gap(r)
            worst, over, total = max(worst, abs(g)), over + (abs(g) > 1), total + 1
            cells.append(f"{r['abstract']:5.2f}/{r['2d']:5.2f} {g:+5.0%}")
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
            cells.append(f"{r['abstract']:5.2f}/{r['2d']:5.2f} {g:+5.0%}")
        print(f"{f:16}" + "".join(f"{c:>22}" for c in cells))
    print(f"en part de la tolérance ({TOLERANCE:.0%} ou {YARD:.0f} yard) : pire écart par jeu {worst:.0%}, par famille {fworst:.0%} ; {over} mesures sur {total} hors tolérance")
    return fworst


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    report(table(int(a[0]) if a else 500, int(a[1]) if len(a) > 1 else 5))
