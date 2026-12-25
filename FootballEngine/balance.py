"""
Simulation de milliers de matchs et indicateurs d'équilibrage.

    python -m FootballEngine.balance [nombre_de_matchs] [graine]

Compare le moteur aux ordres de grandeur de la NFL (points, yards par action, réussite des passes, interceptions, sacks...) puis
mesure l'impact réel des attributs (équipes mieux notées -> victoires), l'équilibre des couvertures et l'influence des choix tactiques
(tags, QB qui lit mal la défense, pression).
"""
import random
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

from FootballEngine import gameplan, roster
from FootballEngine.events import caught
from FootballEngine.game import simulate_game

TARGETS = {   # moyenne NFL récente, par équipe et par match
    "points": (22.0, 1.5), "plays": (63.0, 4.0), "run_share": (0.42, 0.04), "ypc": (4.3, 0.3), "comp_pct": (0.645, 0.03),
    "yds_per_att": (6.9, 0.5), "int_rate": (0.023, 0.007), "sack_rate": (0.065, 0.015), "punts": (4.3, 0.8), "fga": (1.9, 0.5),
    "turnovers": (1.3, 0.35), "touchdowns": (2.5, 0.4), "penalties": (6.3, 1.5), "overtime": (0.06, 0.03),
}


def _one(args):
    seed, h, a = args
    th, ta = roster.load_team(h), roster.load_team(a)
    r = simulate_game(th, ta, seed=seed, plans={h: gameplan.ai_plan(th, opponent=ta), a: gameplan.ai_plan(ta, opponent=th)})     # comme dans le jeu : chaque staff a son plan
    return summarize(r, roster.load_team(h).rating(), roster.load_team(a).rating())


def summarize(r, rating_home, rating_away):
    m = defaultdict(float)
    cov = defaultdict(lambda: defaultdict(float))
    tags = defaultdict(lambda: defaultdict(float))
    for e in r.events:
        t = e.type
        if t in ("run", "pass", "sack"):
            is_pass = t in ("pass", "sack") or e.offense_call.get("play") not in (None,) and e.offense_call["play"] in ("short", "intermediate", "deep", "slant", "mesh", "curl", "dig", "post", "verticals")
            scramble = e.result == "scramble"
            if is_pass and not scramble:
                m["dropbacks"] += 1
                c = cov[e.defense_call.get("coverage")]
                c["dropbacks"] += 1
                if t == "sack":
                    m["sacks"] += 1
                    c["sacks"] += 1
                else:                                     # une passe jetée dans le vide compte comme une tentative incomplète (définition NFL)
                    gained = e.yards if caught(e) else 0   # les yards d'un retour d'interception ou d'une DPI ne sont pas des yards à la passe
                    m["att"] += 1
                    m["pass_yds"] += gained
                    c["att"] += 1
                    c["yds"] += gained
                    if caught(e):
                        m["cmp"] += 1
                        c["cmp"] += 1
                    if e.result == "interception":
                        m["ints"] += 1
                        c["ints"] += 1
                if "pressure" in e.flags:
                    m["pressures"] += 1
                if "qb_misread" in e.flags and t == "pass":
                    m["misread_att"] += 1
                    m["misread_yds"] += e.yards
                    m["misread_int"] += e.result == "interception"
                tag = e.offense_call.get("tag")
                if tag and t == "pass":
                    fam = e.defense_call["coverage"]
                    if tag == "blitz_beater":
                        hit = e.defense_call.get("blitz", "none") != "none"
                    else:
                        hit = tag.replace("_beater", "") in (fam, "man" if fam in ("cover_1", "man") else "zone")
                    key = "off_tag_hit" if hit else "off_tag_miss"
                    tags[key]["att"] += 1
                    tags[key]["yds"] += e.yards
                elif t == "pass":
                    tags["off_tag_none"]["att"] += 1
                    tags["off_tag_none"]["yds"] += e.yards
                d1 = e.defense_call["tags"][0] if e.defense_call.get("tags") else None
                if d1 and t == "pass":
                    key = "def_tag_pass_right"
                    tags[key]["att"] += 1
                    tags[key]["yds"] += e.yards
                elif d1 == "run" and t == "pass":
                    pass
            else:
                m["rushes"] += 1
                m["rush_yds"] += e.yards
                d1 = e.defense_call["tags"][0] if e.defense_call.get("tags") else None
                key = "def_tag_run_right" if d1 == "run" else "def_tag_wrong" if d1 == "pass" else "def_tag_none_run"
                tags[key]["att"] += 1
                tags[key]["yds"] += e.yards
        elif t == "punt":
            m["punts"] += 1
        elif t == "field_goal":
            m["fga"] += 1
            m["fgm"] += e.result == "good"
        elif t == "penalty":
            m["penalties"] += 1
        if e.turnover and "turnover_on_downs" not in e.flags or "return_fumble" in e.flags:
            m["turnovers"] += 1
        if e.touchdown:
            m["touchdowns"] += 1
    # rotation : part des actions jouées par des remplaçants (au-delà des titulaires du poste) ; blessures en match
    where = {}
    for t in (roster.load_team(r.home), roster.load_team(r.away)):
        for pos, lst in t.players.items():
            for i, p in enumerate(lst):
                where[p.id] = (pos, i)
    starters = {"DL": 4, "RB": 1, "WR": 3, "LB": 3, "CB": 3, "S": 2, "TE": 1, "OL": 5}
    for e in r.events:
        for side in ("offense", "defense"):
            for pid in e.on_field.get(side, ()):
                pos, i = where.get(pid, (None, 0))
                if pos in starters:
                    m[f"snaps_{pos}"] += 1
                    m[f"snaps_{pos}_sub"] += i >= starters[pos]
    m["injuries"] = len(r.injuries)
    m["points"] = sum(r.score.values())
    m["overtime"] = float(r.overtime)
    m["plays"] = m["dropbacks"] + m["rushes"]
    m["home_win"] = 1.0 if r.score[r.home] > r.score[r.away] else 0.5 if r.winner == "Tie" else 0.0
    m["margin"] = r.score[r.home] - r.score[r.away]
    m["rating_diff"] = rating_home - rating_away
    return dict(m), {k: dict(v) for k, v in cov.items()}, {k: dict(v) for k, v in tags.items()}


def run(n=400, seed=0, workers=None):
    roster.load_team("Patriots")
    names = sorted(roster._LEAGUE["teams"])
    rng = random.Random(seed)
    jobs = []
    for i in range(n):
        h, a = rng.sample(names, 2)
        jobs.append((seed * 100003 + i, h, a))
    if workers == 1 or n < 40:
        results = [_one(j) for j in jobs]
    else:
        with ProcessPoolExecutor(workers) as pool:
            results = list(pool.map(_one, jobs, chunksize=max(1, n // 64)))
    return results


def report(results) -> dict:
    n = len(results)
    tot = defaultdict(float)
    cov = defaultdict(lambda: defaultdict(float))
    tags = defaultdict(lambda: defaultdict(float))
    for m, c, t in results:
        for k, v in m.items():
            tot[k] += v
        for k, d in c.items():
            for kk, v in d.items():
                cov[k][kk] += v
        for k, d in t.items():
            for kk, v in d.items():
                tags[k][kk] += v
    teams = 2 * n
    out = {
        "points": tot["points"] / teams, "plays": tot["plays"] / teams, "run_share": tot["rushes"] / max(1, tot["plays"]),
        "ypc": tot["rush_yds"] / max(1, tot["rushes"]), "comp_pct": tot["cmp"] / max(1, tot["att"]),
        "yds_per_att": tot["pass_yds"] / max(1, tot["att"]), "int_rate": tot["ints"] / max(1, tot["att"]),
        "sack_rate": tot["sacks"] / max(1, tot["dropbacks"]), "punts": tot["punts"] / teams, "fga": tot["fga"] / teams,
        "turnovers": tot["turnovers"] / teams, "touchdowns": tot["touchdowns"] / teams, "penalties": tot["penalties"] / teams,
        "overtime": tot["overtime"] / n, "fg_pct": tot["fgm"] / max(1, tot["fga"]), "pressure_rate": tot["pressures"] / max(1, tot["dropbacks"]),
        "home_win": tot["home_win"] / n, "injuries_per_team": tot["injuries"] / teams,
        "sub_share": {pos: tot[f"snaps_{pos}_sub"] / max(1, tot[f"snaps_{pos}"]) for pos in ("DL", "RB", "WR", "LB", "CB", "S", "TE", "OL")},
    }
    # impact des attributs : victoires selon l'écart de note d'effectif
    rows = sorted(results, key=lambda r: r[0]["rating_diff"])
    k = max(1, n // 4)
    out["win_pct_rating_quartile_low"] = 1 - sum(r[0]["home_win"] for r in rows[:k]) / k
    out["win_pct_rating_quartile_high"] = sum(r[0]["home_win"] for r in rows[-k:]) / k
    xs = [r[0]["rating_diff"] for r in rows]
    ys = [r[0]["margin"] for r in rows]
    mx, my = sum(xs) / n, sum(ys) / n
    out["points_per_rating_point"] = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / max(1e-9, sum((x - mx) ** 2 for x in xs))
    out["coverage"] = {c: {"att": d["att"], "comp_pct": d["cmp"] / max(1, d["att"]), "yds_per_att": d["yds"] / max(1, d["att"]),
                           "int_rate": d["ints"] / max(1, d["att"]), "sack_rate": d["sacks"] / max(1, d["dropbacks"]),
                           "share": d["dropbacks"] / max(1, tot["dropbacks"])} for c, d in sorted(cov.items())}
    out["tactics"] = {k: {"n": v["att"], "yds": v["yds"] / max(1, v["att"])} for k, v in sorted(tags.items())}
    out["qb_misread"] = {"share": tot["misread_att"] / max(1, tot["att"]), "yds_per_att": tot["misread_yds"] / max(1, tot["misread_att"]),
                         "int_rate": tot["misread_int"] / max(1, tot["misread_att"])}
    return out


def print_report(rep):
    print(f"{'indicateur':<18}{'moteur':>9}{'cible NFL':>11}   gap")
    for key, (target, tol) in TARGETS.items():
        v = rep[key]
        flag = "OK" if abs(v - target) <= tol else ("too high" if v > target else "too low")
        print(f"{key:<18}{v:>9.3f}{target:>11.3f}   {flag}")
    print(f"\ninjuries in game: {rep['injuries_per_team']:.2f} by team · backup plays: " + ", ".join(f"{k} {v:.0%}" for k, v in rep["sub_share"].items()))
    print(f"\nfield goals made : {rep['fg_pct']:.1%} · pressure: {rep['pressure_rate']:.1%} · home win: {rep['home_win']:.1%}")
    print(f"highest-rated teams win {rep['win_pct_rating_quartile_high']:.1%} ; the lowest graded {rep['win_pct_rating_quartile_low']:.1%} ; "
          f"{rep['points_per_rating_point']:.2f} point differential per grade point")
    print("\nPasses (coverage) :")
    for c, d in rep["coverage"].items():
        print(f"  {c:<8} part {d['share']:.1%}  success {d['comp_pct']:.1%}  yds/passe {d['yds_per_att']:.2f}  int {d['int_rate']:.1%}  sacks {d['sack_rate']:.1%}")
    print("\nTactical choices (yards per play):")
    for k, d in rep["tactics"].items():
        print(f"  {k:<20} n={int(d['n']):>6}  {d['yds']:.2f}")
    q = rep["qb_misread"]
    print(f"\nQB who reads poorly: {q['share']:.1%} Passes, {q['yds_per_att']:.2f} yds/pass, {q['int_rate']:.1%} interceptions")


# ----------------------------------------------------------------------------- sensibilité aux attributs
UNITS = {"QB": ("QB",), "OL": ("OL",), "WR+TE": ("WR", "TE"), "RB": ("RB",), "DL": ("DL",), "LB": ("LB",), "CB+S": ("CB", "S")}


def boosted(team, positions, delta):
    import copy
    t = copy.deepcopy(team)
    for pos in positions:
        for p in t.players.get(pos, []):
            p.a = {k: (min(99.0, v + delta) if v > 10 else v) for k, v in p.a.items()}
    return t


def sensitivity(n=600, delta=10.0, seed=0):
    """
    Effet d'un bonus de +delta sur tous les attributs d'une unité : écart de points par match (pour l'équipe renforcée) et statistiques de
    l'attaque concernée (celle de l'équipe renforcée pour une unité offensive, celle de l'adversaire pour une unité défensive).
    """
    roster.load_team("Patriots")
    names = sorted(roster._LEAGUE["teams"])
    rng = random.Random(seed)
    pairs = [tuple(rng.sample(names, 2)) for _ in range(n)]

    def play(positions, defensive):
        margin = rush = rush_n = att = cmp_ = ints = sacks = drops = pyds = 0.0
        for i, (h, a) in enumerate(pairs):
            home = boosted(roster.load_team(h), positions, delta) if positions else roster.load_team(h)
            r = simulate_game(home, roster.load_team(a), seed=1000 + i)
            margin += r.score[h] - r.score[a]
            watched = a if defensive else h                      # attaque observée
            for e in r.events:
                if e.situation.offense != watched:
                    continue
                if e.type == "run" and e.result != "scramble":
                    rush += e.yards
                    rush_n += 1
                elif e.type in ("pass", "sack"):
                    drops += 1
                    if e.type == "sack":
                        sacks += 1
                    elif e.result != "throwaway":
                        att += 1
                        pyds += e.yards
                        cmp_ += caught(e)
                        ints += e.result == "interception"
        return {"margin": margin / n, "ypc": rush / max(1, rush_n), "ypa": pyds / max(1, att), "comp": cmp_ / max(1, att),
                "int": ints / max(1, att), "sack": sacks / max(1, drops)}

    out = {"base_off": play((), False), "base_def": play((), True)}
    for label, pos in UNITS.items():
        defensive = label in ("DL", "LB", "CB+S")
        out[label] = {**play(pos, defensive), "defensive": defensive}
    return out


def print_sensitivity(res):
    print("Sensitivity: +10 on all unit attributes (deviation compared to the same game without bonus)")
    print("  offensive unit: stats of its offense; defensive unit: stats of the opponent's offense")
    for label, v in res.items():
        if label.startswith("base"):
            continue
        base = res["base_def"] if v["defensive"] else res["base_off"]
        print(f"  {label:<6} marge {v['margin'] - base['margin']:+.2f}  ypc {v['ypc'] - base['ypc']:+.2f}  yds/passe {v['ypa'] - base['ypa']:+.2f}  "
              f"success {100 * (v['comp'] - base['comp']):+.1f} pts  int {100 * (v['int'] - base['int']):+.2f} pts  sacks {100 * (v['sack'] - base['sack']):+.2f} pts")


if __name__ == "__main__":
    a = sys.argv[1:]
    print_report(report(run(int(a[0]) if a else 400, int(a[1]) if len(a) > 1 else 0)))
    print()
    print_sensitivity(sensitivity(max(200, (int(a[0]) if a else 400) // 2)))


