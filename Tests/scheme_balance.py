"""
Équilibre des systèmes : un schéma offensif (7) ou défensif (9) est-il intrinsèquement meilleur qu'un autre ?

Méthode : mêmes équipes et mêmes graines pour tous les schémas ; seuls changent le schéma du coordinateur offensif (équipe A) et celui du coordinateur défensif (équipe B).
Les deux staffs sont rendus neutres (mêmes notes, mêmes goûts) et la connaissance du playbook est remise à zéro chez tous (sinon un schéma qui ressemble au playbook
déjà appris de l'équipe l'emporterait). Mesure : points marqués par l'attaque A ; chaque cellule (attaque x défense) est jouée avec les mêmes matchs.
Un schéma offensif est jugé sur la moyenne de ses points contre les 9 défenses, un schéma défensif sur les points qu'il concède en moyenne aux 7 attaques.

python -m Tests.scheme_balance [paires d'équipes] [graines]      (défaut : 4 x 3 = 12 matchs par cellule, 756 matchs au total)
"""
import copy
import itertools
import os
import statistics as st
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

NEUTRAL = dict(play_calling=70.0, gameplanning=70.0, discipline=70.0, run_pass=50.0, aggressiveness=50.0, blitz=50.0, man_zone=50.0, tempo=50.0, pass_depth=50.0,
               teaching=70.0, team_chemistry=70.0, trick_plays=50.0)
BASE_OFF, BASE_DEF = "West Coast", "Multiple (Hybrid)"          # schémas des coordinateurs que l'on ne teste pas


def _neutral(team, off_scheme, def_scheme):
    t = copy.deepcopy(team)
    for coach in (t.oc, t.dc, t.hc):
        for k, v in NEUTRAL.items():
            setattr(coach, k, v)
    t.oc.scheme, t.dc.scheme = off_scheme, def_scheme
    for lst in t.players.values():
        for p in lst:
            p.mastery = {}
    return t


def cell(args):
    """Points moyens de l'attaque A contre la défense B pour un couple de schémas ; `pairs` : [(équipe A, équipe B)], `seeds` : graines."""
    off, dfn, pairs, seeds = args
    from FootballEngine import roster
    if os.environ.get("PATCH"):                          # essai : PATCH='{"Fangio (Cover 6)": {"fronts": {...}}}' remplace des clés d'un schéma défensif (sans toucher au fichier)
        import json
        from FootballEngine import schemes as _S
        for name, keys in json.loads(os.environ["PATCH"]).items():
            _S.DEFENSE_SCHEMES[name].update(keys)
    from FootballEngine.game import simulate_game
    out = []
    for a, b in pairs:
        A = _neutral(roster.load_team(a), off, BASE_DEF)
        B = _neutral(roster.load_team(b), BASE_OFF, dfn)
        for s in seeds:
            r = simulate_game(A, B, seed=s, keep_traces=False)
            sc = list(r.score.values()) if isinstance(r.score, dict) else list(r.score)
            out.append(sc[0])
    return off, dfn, st.mean(out)


def measure(n_pairs=4, n_seeds=3, workers=1):
    import pandas as pd
    from FootballEngine import schemes as SCH
    names = pd.read_csv(os.path.join(ROOT, "Teams", "team_info.csv"), sep=";")["Team"].tolist()
    pairs = [(names[(7 * i) % 32], names[(7 * i + 11) % 32]) for i in range(n_pairs)]
    seeds = list(range(100, 100 + n_seeds))
    only = [x for x in os.environ.get("ONLY_DEF", "").split("|") if x]            # ONLY_DEF="Fangio (Cover 6)|Cover 3 (Seattle)" : ne rejouer que ces défenses
    defs = [d for d in SCH.DEFENSE_SCHEMES if not only or d in only]
    jobs = [(o, d, pairs, seeds) for o, d in itertools.product(SCH.OFFENSE_SCHEMES, defs)]
    if workers > 1:
        import multiprocessing as mp
        with mp.Pool(workers) as pool:
            res = pool.map(cell, jobs)
    else:
        res = [cell(j) for j in jobs]
    grid = {(o, d): v for o, d, v in res}
    off = {o: st.mean(grid[(o, d)] for d in defs) for o in SCH.OFFENSE_SCHEMES}
    dfn = {d: st.mean(grid[(o, d)] for o in SCH.OFFENSE_SCHEMES) for d in defs}
    return grid, off, dfn


if __name__ == "__main__":
    import multiprocessing as mp
    mp.freeze_support()
    n_pairs = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    n_seeds = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    grid, off, dfn = measure(n_pairs, n_seeds, workers=int(os.environ.get("WORKERS", "8")))
    mo, md = st.mean(off.values()), st.mean(dfn.values())
    print(f"Matchs par cellule : {n_pairs * n_seeds}")
    print("Attaques (points marqués, moyenne sur les 9 défenses) :")
    for k, v in sorted(off.items(), key=lambda x: -x[1]):
        print(f"  {k:24s} {v:5.1f}  ({v - mo:+.1f})")
    print("Défenses (points concédés, moyenne sur les 7 attaques) :")
    for k, v in sorted(dfn.items(), key=lambda x: x[1]):
        print(f"  {k:24s} {v:5.1f}  ({v - md:+.1f})")
