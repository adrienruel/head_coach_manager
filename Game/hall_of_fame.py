"""
Hall of Fame : élection annuelle des anciens joueurs.

Mémoire de la ligue (fichiers de Players/, écrits à la fin de chaque saison par `record_season`) :
  * season_honors.csv  trophées de la saison (MVP, meilleur attaquant / défenseur, rookie) ;
  * champions.csv      vainqueur et finaliste du Super Bowl ;
  * champion_rosters.csv  l'effectif du vainqueur (les bagues) ;
  * grade_history.csv  note de chaque titulaire en fin de saison, et son rang au poste dans la ligue d'après sa production (Game/production.py) : All-Pro et Pro Bowl
                       (ligne offensive, défenseurs de couverture, spécialistes) ;
  * hall_of_fame.csv   membres (année d'intronisation, score, résumé) ;  hof_ballot.csv  nombre de votes subis par chaque candidat.

Le score d'un joueur se calcule POSTE PAR POSTE : saisons All-Pro (rang au poste dans la ligue), Pro Bowl, trophées, bagues, longévité de titulaire et production
statistique rapportée au meilleur de son poste (un QB ne l'emporte pas sur un OL parce qu'il a plus de statistiques de comptage). Lignes OL / DL : surtout All-Pro, Pro Bowl et niveau.
Un joueur devient éligible WAIT_YEARS (5) saisons après sa dernière saison, reste sur le bulletin BALLOT_YEARS élections, et chaque année les meilleurs candidats
au-dessus de MIN_SCORE entrent (CLASS_MAX au plus, plus les premiers votes d'un score exceptionnel).
"""
import json
import os

import numpy as np
import pandas as pd

HONORS, CHAMPIONS, GRADES = "Players/season_honors.csv", "Players/champions.csv", "Players/grade_history.csv"
RINGS = "Players/champion_rosters.csv"                       # tout l'effectif de chaque champion, remplaçants compris
MEMBERS, BALLOT = "Players/hall_of_fame.csv", "Players/hof_ballot.csv"

# 1re équipe de la saison, d'après l'équipe All-Pro de l'AP 2024-2025 : 1 QB, 1 RB (+ FB), 3 WR, 1 TE, 5 OL (2 T, 2 G, C), 5 DL (3 edge + 2 intérieurs), 2 LB, 3 CB (dont le slot), 2 S, K, P, LS
ALLPRO_SLOTS = {"QB": 1, "RB": 1, "FB": 1, "WR": 3, "TE": 1, "OL": 5, "DL": 5, "LB": 2, "CB": 3, "S": 2, "K": 1, "P": 1, "LS": 1}
# Pro Bowl : places PAR CONFÉRENCE (AFC et NFC ont chacune leur équipe), d'après les effectifs réels du Pro Bowl
# (rosters 2026 : 3 QB, 3 RB + 1 FB, 4 WR, 2 TE, 3 T + 3 G + 2 C, 3 edge + 3 intérieurs, 3 OLB + 2 ILB, 4 CB, 3 S, K, P, LS ; 44 joueurs par conférence avec le retourneur et le spécialiste des équipes spéciales)
PRO_BOWL_SLOTS = {"QB": 3, "RB": 3, "FB": 1, "WR": 4, "TE": 2, "OL": 8, "DL": 6, "LB": 5, "CB": 4, "S": 3, "K": 1, "P": 1, "LS": 1}
PRO_BOWL_KEEP = 3                                           # on garde les joueurs jusqu'à ce rang (en multiple des places d'une conférence) pour pouvoir les classer par conférence
POINTS = {"allpro": 8.0, "probowl": 2.5, "starter": 0.8, "ring": 3.0, "MVP": 22.0, "Super Bowl MVP": 6.0, "Best offensive player": 10.0, "Best defensive player": 10.0, "Rookie of the Year": 2.0, "Offensive Rookie of the Year": 2.0, "Defensive Rookie of the Year": 2.0}      # « Rookie of the Year » : saisons d'avant les deux trophées
PRODUCTION_MAX = 30.0
# lignes (OL, DL) : jugées surtout sur les All-Pro / Pro Bowl et le niveau (note moyenne de leurs saisons de titulaire), peu sur les statistiques de comptage
LINE_POSITIONS = {"OL": {"honor_factor": 1.3, "production_max": 0.0, "level_max": 18.0}, "DL": {"honor_factor": 1.3, "production_max": 12.0, "level_max": 15.0}}
LEVEL_MAX_DEFAULT, LEVEL_FLOOR, LEVEL_SPAN = 6.0, 72.0, 12.0     # niveau : (note moyenne - 72) / 12 de la part maximale
PRODUCTION_REF = {"QB": 750, "RB": 400, "WR": 270, "TE": 265, "DL": 460, "LB": 360, "CB": 140, "S": 290, "K": 190}      # score de comptage d'une grande carrière à chaque poste
WAIT_YEARS, BALLOT_YEARS = 5, 10                      # éligible 5 saisons après la dernière saison (comme le Hall of Fame de la NFL)
MIN_SCORE, CLASS_MAX, FIRST_BALLOT_SCORE = 45.0, 4, 85.0
HONOR_TITLES = tuple(k for k in POINTS if k not in ("allpro", "probowl", "starter", "ring"))


def _read(path, cols):
    if os.path.exists(path):
        df = pd.read_csv(path, dtype={"player_id": str} if "player_id" in cols else None)
        return df
    return pd.DataFrame(columns=cols)


def _append(path, cols, rows, key_year=None):
    df = _read(path, cols)
    if key_year is not None and len(df):
        df = df[df["year"] != key_year]
    add = pd.DataFrame(rows, columns=cols)
    out = add if df.empty else pd.concat([df, add], ignore_index=True)
    out.to_csv(path, index=False)
    return out


# --- mémoire de la saison
def record_season(year, players, awards=None, champion=None, runner_up=None):
    """Enregistre la saison `year` : honneurs, champion, notes des titulaires avec rang au poste. `players` : DataFrame (player_id, name, team_name, position, grade, starter)."""
    rows = []
    for title, w in (awards or {}).items():
        if isinstance(w, dict) and w.get("player_id"):
            rows.append([year, title, w["player_id"], w.get("name"), w.get("team"), w.get("position"), w.get("score")])
    _append(HONORS, ["year", "title", "player_id", "name", "team", "position", "score"], rows, key_year=year)
    if champion:
        _append(CHAMPIONS, ["year", "champion", "runner_up"], [[year, champion, runner_up]], key_year=year)
        if players is not None and len(players):
            _append(RINGS, ["year", "team", "player_id"], [[year, champion, p] for p in players[players["team_name"] == champion]["player_id"]], key_year=year)
    if players is not None and len(players):
        from Game import production
        p = production.ranked(players, year)                                    # rang = production de la saison sur le terrain, pas la note
        p["rank"] = p.groupby("position").cumcount() + 1
        keep = p[p["starter"] | (p["rank"] <= p["position"].map(PRO_BOWL_SLOTS).fillna(1) * PRO_BOWL_KEEP * 2)]
        rows = [[r.player_id, year, r.team_name, r.position, round(float(r.grade), 1), int(r.rank), bool(r.starter), None if pd.isna(r.production) else round(float(r.production), 1)] for r in keep.itertuples()]
        _append(GRADES, ["player_id", "year", "team", "position", "grade", "rank", "starter", "production"], rows, key_year=year)


def record_from_save(save, awards):
    """Appelé à la fin de la saison de jeu : lit la ligue (effectif, résultat du Super Bowl) et enregistre."""
    from Game import season
    year = save["year"]
    champion = runner = None
    path = f"Games/{year}/super_bowl_result.csv"
    if os.path.exists(path):
        sb = pd.read_csv(path).iloc[0]
        home_won = sb["Home_Score"] > sb["Away_Score"]
        champion, runner = (sb["Home"], sb["Away"]) if home_won else (sb["Away"], sb["Home"])
    record_season(year, season._roster_players(save), awards, champion, runner)
    return elect(year)


def reset():
    """Efface la mémoire de la ligue (Hall of Fame, bulletin, honneurs, champions, notes par saison) : nouvelle ligue, nouveau health check. Retourne le nombre de fichiers supprimés."""
    n = 0
    for path in (MEMBERS, BALLOT, HONORS, CHAMPIONS, RINGS, GRADES, "Players/memories.csv", "Players/memory_watch.csv", "Players/farewells.csv", "Coaches/hc_history.csv", "Teams/franchise_hof.csv", "Coaches/rivalries.csv", "Coaches/coach_meetings.csv", "Coaches/staff_history.csv", "Players/game_records.csv", "Players/stories.csv"):
        if os.path.exists(path):
            os.remove(path)
            n += 1
    return n


# --- score d'un joueur
def conferences():
    """{équipe: conférence}."""
    from Game.core import teams_info
    t = teams_info()
    return dict(zip(t["Team"], t["Conference"]))


def pro_bowl_mask(g):
    """Série booléenne : le joueur de cette ligne de l'historique est au Pro Bowl (classement PAR CONFÉRENCE et par poste, de la même saison)."""
    if g.empty:
        return pd.Series([], dtype=bool, index=g.index)
    conf = g["team"].map(conferences())
    order = g.assign(_conf=conf).sort_values("rank", kind="stable")
    order["_cr"] = order.groupby(["year", "_conf", "position"]).cumcount() + 1
    slots = order["position"].map(PRO_BOWL_SLOTS).fillna(1)
    return ((order["_cr"] <= slots) & (order["rank"] <= slots * 4)).reindex(g.index).fillna(False)            # jamais plus bas que 4 x les places d'une conférence au classement de la ligue


def _history():
    return _read(GRADES, ["player_id", "year", "team", "position", "grade", "rank", "starter"])


def score_players(career, grades=None, honors=None, champions=None):
    """DataFrame (player_id, name, position, last_year, seasons, score, détail) pour tous les joueurs de `career` (table de carrière : voir Game/records.career_table)."""
    grades = _history() if grades is None else grades
    honors = _read(HONORS, ["year", "title", "player_id", "name", "team", "position", "score"]) if honors is None else honors
    champions = _read(CHAMPIONS, ["year", "champion", "runner_up"]) if champions is None else champions
    out = []
    ring_keys = set(zip(champions["year"], champions["champion"]))
    g = grades.groupby("player_id") if len(grades) else None
    pb_mask = pro_bowl_mask(grades)
    h = honors.groupby("player_id") if len(honors) else None
    for r in career.itertuples():
        pos = r.position
        slots = ALLPRO_SLOTS.get(pos, 1)
        gr = g.get_group(r.player_id) if g is not None and r.player_id in g.groups else grades.iloc[0:0]
        allpro = int((gr["rank"] <= slots).sum())
        probowl = int((pb_mask.reindex(gr.index, fill_value=False) & (gr["rank"] > slots)).sum()) if len(gr) else 0
        starter = int(gr["starter"].astype(bool).sum())
        rings = int(sum(1 for t in gr[gr["starter"].astype(bool)].itertuples() if (t.year, t.team) in ring_keys))
        titles = {}
        if h is not None and r.player_id in h.groups:
            for t in h.get_group(r.player_id)["title"]:
                titles[t] = titles.get(t, 0) + 1
        style = LINE_POSITIONS.get(pos, {})
        honor_factor = style.get("honor_factor", 1.0)
        ref = PRODUCTION_REF.get(pos)
        cap = style.get("production_max", PRODUCTION_MAX)
        production = min(cap, cap * float(r.score) / ref) if ref else 0.0
        started = gr[gr["starter"].astype(bool)]
        level = (style.get("level_max", LEVEL_MAX_DEFAULT) * float(np.clip((started["grade"].mean() - LEVEL_FLOOR) / LEVEL_SPAN, 0.0, 1.0))) if len(started) else 0.0
        starter_years = starter if len(gr) else int(r.seasons)           # joueurs d'avant l'historique des notes : leurs saisons jouées
        total = (honor_factor * (POINTS["allpro"] * allpro + POINTS["probowl"] * probowl) + POINTS["starter"] * starter_years + POINTS["ring"] * rings
                 + sum(POINTS.get(t, 0.0) * n for t, n in titles.items()) + production + level)
        out.append({"player_id": r.player_id, "name": r.name, "position": pos, "seasons": int(r.seasons), "total": round(total, 1),
                    "allpro": allpro, "probowl": probowl, "rings": rings, "titles": titles, "starter_years": starter_years, "production": round(production, 1), "level": round(level, 1)})
    return pd.DataFrame(out)


def summary(row):
    """Résumé d'une ligne de `score_players` : « 4x All-Pro, MVP, 2 bagues… »."""
    bits = []
    if row["allpro"]:
        bits.append(f"{row['allpro']}x All-Pro")
    if row["probowl"]:
        bits.append(f"{row['probowl']}x Pro Bowl")
    for t, n in sorted(row["titles"].items(), key=lambda x: -POINTS.get(x[0], 0)):
        bits.append((f"{n}x " if n > 1 else "") + {"Best offensive player": "Offensive Player of the Year", "Best defensive player": "Defensive Player of the Year"}.get(t, t))
    if row["rings"]:
        bits.append(f"{row['rings']} Super Bowl ring{'s' if row['rings'] > 1 else ''}")
    bits.append(f"{row['seasons']} seasons")
    return ", ".join(bits)


# --- élection
def members():
    return _read(MEMBERS, ["player_id", "name", "position", "year", "score", "ballots", "first_ballot", "summary"])


def ballot():
    return _read(BALLOT, ["player_id", "ballots"])


def candidates(year, career=None, retired=None):
    """Joueurs éligibles pour l'élection de `year` avec leur score : retraités depuis WAIT_YEARS saisons, non membres, encore sur le bulletin."""
    from Game import career_stats, records
    table = career_stats.season_table()
    if career is None:
        career = records.career_table(table)
    if retired is None:
        retired = set(pd.read_csv("Players/retired_players.csv")["player_id"].astype(str)) if os.path.exists("Players/retired_players.csv") else set()
    if career is None or career.empty:
        return pd.DataFrame()
    last = table.groupby("player_id")["year"].max()
    done = set(members()["player_id"].astype(str))
    career = career[career["player_id"].isin(retired) & (career["player_id"].map(last) <= year - WAIT_YEARS) & ~career["player_id"].isin(done)]      # noter une carrière est long : seulement celles qui peuvent être élues
    if career.empty:
        return pd.DataFrame()
    scored = score_players(career)
    scored["last_year"] = scored["player_id"].map(last)
    seen = ballot().set_index("player_id")["ballots"].to_dict()
    ok = scored[scored["player_id"].isin(retired) & (scored["last_year"] <= year - WAIT_YEARS) & ~scored["player_id"].isin(done)].copy()
    ok["ballots"] = ok["player_id"].map(seen).fillna(0).astype(int)
    return ok[ok["ballots"] < BALLOT_YEARS]


def elect(year, cand=None):
    """Élection de `year` : retourne la liste des nouveaux membres. Idempotente (une seule élection par année)."""
    mem = members()
    if len(mem) and (mem["year"] == year).any():
        return mem[mem["year"] == year].to_dict("records")
    cand = candidates(year) if cand is None else cand
    if cand is None or cand.empty:
        return []
    cand = cand[cand["total"] >= MIN_SCORE].sort_values("total", ascending=False)
    first = cand[(cand["ballots"] == 0) & (cand["total"] >= FIRST_BALLOT_SCORE)]
    chosen = list(cand.head(CLASS_MAX)["player_id"])
    chosen += [p for p in first["player_id"] if p not in chosen]
    new = []
    for r in cand[cand["player_id"].isin(chosen)].itertuples():
        new.append({"player_id": r.player_id, "name": r.name, "position": r.position, "year": year, "score": r.total, "ballots": int(r.ballots) + 1,
                    "first_ballot": bool(r.ballots == 0), "summary": summary({"allpro": r.allpro, "probowl": r.probowl, "titles": r.titles, "rings": r.rings, "seasons": r.seasons})})
    if new:
        _append(MEMBERS, ["player_id", "name", "position", "year", "score", "ballots", "first_ballot", "summary"], [list(m.values()) for m in new])
    seen = ballot().set_index("player_id")["ballots"].to_dict()
    for r in cand.itertuples():                                            # chaque candidat sérieux compte un vote de plus
        seen[r.player_id] = int(r.ballots) + 1
    pd.DataFrame({"player_id": list(seen), "ballots": list(seen.values())}).to_csv(BALLOT, index=False)
    return new


def view(year=None, limit=15):
    """Pour l'interface : membres par classe, candidats les mieux placés pour la prochaine élection."""
    mem = members().sort_values(["year", "score"], ascending=[False, False])
    classes = [{"year": int(y), "members": [{k: (None if pd.isna(v) else v) for k, v in m.items()} for m in g.to_dict("records")]} for y, g in mem.groupby("year", sort=False)]
    by_pos = mem.groupby("position").size().to_dict()
    nxt = []
    try:
        if not limit:                                              # promotions seules : pas de calcul des candidats
            raise ValueError
        yr = int(year) if year else (int(mem["year"].max()) + 1 if len(mem) else None)
        cand = candidates(yr) if yr else pd.DataFrame()
        if len(cand):
            for r in cand.sort_values("total", ascending=False).head(limit).itertuples():
                nxt.append({"player_id": r.player_id, "name": r.name, "position": r.position, "score": r.total, "ballots": int(r.ballots), "eligible": bool(r.total >= MIN_SCORE),
                            "summary": summary({"allpro": r.allpro, "probowl": r.probowl, "titles": r.titles, "rings": r.rings, "seasons": r.seasons})})
    except (OSError, KeyError, ValueError):
        pass
    return {"classes": classes, "total": int(len(mem)), "by_position": by_pos, "candidates": nxt, "threshold": MIN_SCORE}


def induction_year(player_id):
    mem = members()
    row = mem[mem["player_id"].astype(str) == str(player_id)]
    return int(row.iloc[0]["year"]) if len(row) else None


# --- All-Pro et Pro Bowl : tirés du rang au poste de chaque titulaire en fin de saison
POSITION_ORDER = ["QB", "RB", "FB", "WR", "TE", "OL", "DL", "LB", "CB", "S", "K", "P", "LS"]


def _names(ids):
    """{player_id: nom} : archive de carrière, puis notes actuelles, puis retraités."""
    ids = set(map(str, ids))
    out = {}
    try:
        from Game import career_stats
        t = career_stats.season_table()
        t = t[t["player_id"].isin(ids)].drop_duplicates("player_id", keep="last")
        out.update(dict(zip(t["player_id"], t["name"])))
    except (OSError, KeyError, ValueError):
        pass
    for path in ("Players/all_players_ratings.csv", "Players/retired_players.csv"):
        missing = ids - set(out)
        if not missing or not os.path.exists(path):
            continue
        df = pd.read_csv(path, usecols=["player_id", "name"], dtype={"player_id": str})
        out.update(dict(zip(df[df["player_id"].isin(missing)]["player_id"], df[df["player_id"].isin(missing)]["name"])))
    return out


def teams_of_year(year):
    """Équipe All-Pro (1re équipe) et Pro Bowl de la saison `year` : {position: [joueurs]} dans l'ordre des postes ; None sans historique pour cette saison."""
    g = _history()
    g = g[g["year"] == int(year)]
    if g.empty:
        return None
    names = _names(g["player_id"])
    pb_mask = pro_bowl_mask(g)
    conf = conferences()
    out = {"year": int(year), "all_pro": [], "pro_bowl": []}
    for pos in POSITION_ORDER:
        slots = ALLPRO_SLOTS[pos]
        d = g[g["position"] == pos].sort_values("rank")
        row = lambda r, tag: {"player_id": r.player_id, "name": names.get(r.player_id, r.player_id), "team": r.team, "grade": float(r.grade), "rank": int(r.rank),      # noqa: E731
                              "conference": conf.get(r.team)}
        first = d[d["rank"] <= slots]
        bowl = d[pb_mask.reindex(d.index, fill_value=False)]
        if len(first):
            out["all_pro"].append({"position": pos, "players": [row(r, "ap") for r in first.itertuples()]})
        if len(bowl):
            out["pro_bowl"].append({"position": pos, "players": [row(r, "pb") for r in bowl.itertuples()]})
    return out


def honor_years(player_id):
    """Saisons All-Pro et Pro Bowl d'un joueur : ({années All-Pro}, {années Pro Bowl hors All-Pro})."""
    g = _history()
    g = g[g["player_id"].astype(str) == str(player_id)]
    if g.empty:
        return [], []
    slots = g["position"].map(ALLPRO_SLOTS).fillna(1)
    allpro = g[g["rank"] <= slots]
    allh = _history()
    pb = pro_bowl_mask(allh[allh["year"].isin(set(g["year"]))])                    # le classement par conférence se fait sur toute la ligue de la saison
    bowl = g[pb.reindex(g.index, fill_value=False) & (g["rank"] > slots)]
    return sorted(int(y) for y in allpro["year"]), sorted(int(y) for y in bowl["year"])


# étiquettes de la fiche d'un joueur, de la plus prestigieuse à la plus courante : trophée enregistré -> (étiquette, nom complet)
TAGS = {"MVP": ("MVP", "Most Valuable Player"), "Super Bowl MVP": ("SB MVP", "Super Bowl MVP"), "ring": ("SB Champ", "Super Bowl champion"),
        "Best offensive player": ("OPOY", "Offensive Player of the Year"), "Best defensive player": ("DPOY", "Defensive Player of the Year"),
        "Offensive Rookie of the Year": ("OROY", "Offensive Rookie of the Year"), "Defensive Rookie of the Year": ("DROY", "Defensive Rookie of the Year"),
        "Rookie of the Year": ("ROY", "Rookie of the Year"), "allpro": ("All-Pro", "First-team All-Pro"), "probowl": ("Pro Bowl", "Pro Bowl")}


def ring_years(player_id):
    """Saisons où il était dans l'effectif du champion. Les titres d'avant l'enregistrement des effectifs : seulement s'il était titulaire (Players/grade_history.csv)."""
    r = _read(RINGS, ["year", "team", "player_id"])
    champs = _read(CHAMPIONS, ["year", "champion", "runner_up"])
    g = _history()
    g = g[(g["player_id"].astype(str) == str(player_id)) & g["starter"].astype(bool) & ~g["year"].isin(set(r["year"]))]
    old = set(zip(champs["year"], champs["champion"]))
    return sorted({int(y) for y in r[r["player_id"].astype(str) == str(player_id)]["year"]} | {int(x.year) for x in g.itertuples() if (x.year, x.team) in old})


def tags(player_id):
    """Palmarès d'un joueur pour sa fiche : [{key, label, name, years}], une étiquette par honneur."""
    allpro, bowl = honor_years(player_id)
    won = {"allpro": allpro, "probowl": bowl, "ring": ring_years(player_id)}
    h = _read(HONORS, ["year", "title", "player_id", "name", "team", "position", "score"])
    for r in h[h["player_id"].astype(str) == str(player_id)].itertuples():
        won.setdefault(r.title, []).append(int(r.year))
    return [{"key": k, "label": label, "name": name, "years": sorted(won[k])} for k, (label, name) in TAGS.items() if won.get(k)]


def honor_years_list():
    g = _history()
    return sorted(int(y) for y in g["year"].unique()) if len(g) else []


def season_teams(year=None):
    """Pour l'interface : saisons disponibles et équipes All-Pro / Pro Bowl de `year` (la plus récente par défaut)."""
    years = honor_years_list()
    if not years:
        return {"years": [], "year": None, "all_pro": [], "pro_bowl": []}
    year = int(year) if year and int(year) in years else years[-1]
    return {"years": years, **teams_of_year(year), "super_bowls": super_bowls()}


def super_bowls():
    """Tous les Super Bowls de la partie, le plus récent d'abord : champion, finaliste, MVP du match (None pour les saisons d'avant ce trophée)."""
    honors = _read(HONORS, ["year", "title", "player_id", "name", "team", "position", "score"])
    best = {int(r.year): {"player_id": str(r.player_id), "name": r.name, "position": r.position} for r in honors[honors["title"] == "Super Bowl MVP"].itertuples(index=False)}
    games = _read(CHAMPIONS, ["year", "champion", "runner_up"]).sort_values("year", ascending=False)
    return [{"year": int(r.year), "champion": r.champion, "runner_up": r.runner_up if isinstance(r.runner_up, str) else "", "mvp": best.get(int(r.year))} for r in games.itertuples(index=False)]
