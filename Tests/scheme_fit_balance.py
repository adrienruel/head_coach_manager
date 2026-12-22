"""
Équilibre des systèmes AVEC les joueurs qui leur conviennent.

Tests/scheme_balance.py joue tous les schémas avec les mêmes joueurs : il ne dit rien d'un QB mobile pour l'option ou d'un tackle costaud pour le power run.
Ici chaque système reçoit l'effectif qu'il demande (Game/hc_demands.PROFILES : attributs clés de chaque poste) à NIVEAU ÉGAL : à chaque place de titulaire on
prend, dans toute la ligue, le joueur du même poste dont la note est à 2 points près de celle du titulaire d'origine et qui a les meilleurs attributs clés du
système. Même qualité, autre profil. La mesure compare la grille (7 attaques x 9 défenses) avec l'effectif d'origine et avec l'effectif adapté.

python -m Tests.scheme_fit_balance [paires d'équipes] [graines]      (défaut : 8 x 4 = 32 matchs par cellule, 4 cas joués chacun)
"""
import copy
import itertools
import os
import statistics as st
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

GRADE_BAND = 2.0
_POOL = {}


def _pool():
    """Tous les joueurs de la ligue par poste (chargé une fois par processus)."""
    if not _POOL:
        import pandas as pd
        from FootballEngine import roster
        names = sorted(pd.read_csv(os.path.join(ROOT, "Rosters", "full_roster.csv"))["Team"].unique())
        for n in names:
            for pos, lst in roster.load_team(n).players.items():
                _POOL.setdefault(pos, []).extend(lst)
    return _POOL


def _key(p, attrs):
    vals = [p.a[a] for a in attrs if a in p.a]
    return sum(vals) / len(vals) if vals else 0.0


def fit_side(team, scheme, side):
    """Copie de l'équipe dont les titulaires de `side` sont remplacés par des joueurs de même note qui conviennent au schéma ; renvoie aussi l'écart de note moyen."""
    from Game import hc_demands as HD
    t = copy.deepcopy(team)
    table = HD.PROFILES.get(scheme) or {}
    diffs = []
    for pos in (HD.OFFENSE_POS if side == "offense" else HD.DEFENSE_POS):
        spec = table.get(pos)
        if not spec:
            continue
        attrs = spec[1]
        chosen, used = [], {p.id for p in t.players.get(pos, [])[:HD.STARTERS[pos]]}
        for old in t.players.get(pos, [])[:HD.STARTERS[pos]]:
            near = [c for c in _pool().get(pos, []) if abs(c.grade - old.grade) <= GRADE_BAND and (c.id not in used or c.id == old.id)]
            best = max(near, key=lambda c: _key(c, attrs)) if near else old
            used.discard(old.id)
            used.add(best.id)
            chosen.append(best.copy())
            diffs.append(best.grade - old.grade)
        t.players[pos] = chosen + [p for p in t.players.get(pos, [])[HD.STARTERS[pos]:] if p.id not in used]
    return t, (sum(diffs) / len(diffs) if diffs else 0.0)


def cell(args):
    """Points moyens de l'attaque A contre la défense B dans quatre cas : rien d'adapté, attaque adaptée, défense adaptée, les deux.
    Renvoie (offense, defense, {cas: points}, écart de note moyen de l'attaque adaptée, de la défense adaptée)."""
    off, dfn, pairs, seeds = args
    from FootballEngine import roster
    from FootballEngine.game import simulate_game
    from Tests.scheme_balance import _neutral, BASE_DEF, BASE_OFF
    out = {"plain": [], "off": [], "def": [], "both": []}
    ga, gb = [], []
    for a, b in pairs:
        A0, B0 = _neutral(roster.load_team(a), off, BASE_DEF), _neutral(roster.load_team(b), BASE_OFF, dfn)
        A1, x = fit_side(A0, off, "offense")
        B1, y = fit_side(B0, dfn, "defense")
        ga.append(x)
        gb.append(-y)
        for s in seeds:
            for case, team_a, team_b in (("plain", A0, B0), ("off", A1, B0), ("def", A0, B1), ("both", A1, B1)):
                r = simulate_game(team_a, team_b, seed=s, keep_traces=False)
                sc = list(r.score.values()) if isinstance(r.score, dict) else list(r.score)
                out[case].append(sc[0])
    return off, dfn, {k: st.mean(v) for k, v in out.items()}, st.mean(ga), st.mean(gb)


def measure(n_pairs=8, n_seeds=4, workers=6):
    import pandas as pd
    from FootballEngine import schemes as SCH
    names = pd.read_csv(os.path.join(ROOT, "Teams", "team_info.csv"), sep=";")["Team"].tolist()
    pairs = [(names[(7 * i) % 32], names[(7 * i + 11) % 32]) for i in range(n_pairs)]
    seeds = list(range(100, 100 + n_seeds))
    jobs = [(o, d, pairs, seeds) for o, d in itertools.product(SCH.OFFENSE_SCHEMES, SCH.DEFENSE_SCHEMES)]
    if workers > 1:
        import multiprocessing as mp
        with mp.Pool(workers) as pool:
            res = pool.map(cell, jobs)
    else:
        res = [cell(j) for j in jobs]
    return res, list(SCH.OFFENSE_SCHEMES), list(SCH.DEFENSE_SCHEMES)


def report(res, offs, defs):
    cases = {(o, d): c for o, d, c, ga, gb in res}
    print(f"Écart de note des titulaires adaptés : attaque {st.mean(ga for *_, ga, gb in res):+.2f}, défense {st.mean(gb for *_, ga, gb in res):+.2f} (doit rester proche de 0)")
    mean = lambda case: st.mean(c[case] for c in cases.values())
    print(f"Points moyens par match : rien d'adapté {mean('plain'):.1f}, attaque adaptée {mean('off'):.1f}, défense adaptée {mean('def'):.1f}, les deux {mean('both'):.1f}")
    print("\nATTAQUES : points marqués contre les 9 défenses d'origine (effectif d'origine -> attaque adaptée), gain dû à l'effectif, puis contre les défenses adaptées aussi")
    rows = []
    for o in offs:
        p = st.mean(cases[(o, d)]["plain"] for d in defs)
        f = st.mean(cases[(o, d)]["off"] for d in defs)
        b = st.mean(cases[(o, d)]["both"] for d in defs)
        rows.append((o, p, f, b))
    mf = st.mean(r[2] for r in rows)
    for o, p, f, b in sorted(rows, key=lambda r: -r[2]):
        print(f"  {o:24s} {p:5.1f} -> {f:5.1f}   gain {f - p:+.1f}   ({f - mf:+.1f} vs attaque adaptée moyenne)   face aux défenses adaptées {b:5.1f}")
    print("\nDÉFENSES : points concédés aux 7 attaques d'origine (effectif d'origine -> défense adaptée), points évités grâce à l'effectif")
    rows = []
    for d in defs:
        p = st.mean(cases[(o, d)]["plain"] for o in offs)
        f = st.mean(cases[(o, d)]["def"] for o in offs)
        rows.append((d, p, f))
    mf = st.mean(r[2] for r in rows)
    for d, p, f in sorted(rows, key=lambda r: r[2]):
        print(f"  {d:24s} {p:5.1f} -> {f:5.1f}   évités {p - f:+.1f}   ({f - mf:+.1f} vs défense adaptée moyenne)")
    print("\nGRILLE (attaque adaptée contre défense adaptée ; lignes : attaques ; colonnes : défenses ; points)")
    print(" " * 24 + "".join(f"{d[:9]:>10s}" for d in defs))
    for o in offs:
        print(f"{o:24s}" + "".join(f"{cases[(o, d)]['both']:10.1f}" for d in defs))


if __name__ == "__main__":
    import multiprocessing as mp
    mp.freeze_support()
    n_pairs = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    n_seeds = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    report(*measure(n_pairs, n_seeds, workers=int(os.environ.get("WORKERS", "6"))))
