"""Onglet Stats : classements détaillés des joueurs par catégorie, statistiques des équipes, fiche statistique d'un joueur."""
import os

import numpy as np
import pandas as pd

from Game import career_stats, production
from Game import stats as game_stats

# catégorie -> (colonnes affichées (clé, libellé), colonne de tri, filtre minimal)
CATEGORIES = {
    "Passes": ([("pass_cmp", "Cmp"), ("pass_att", "Att"), ("pass_yds", "Yds"), ("pass_td", "TD"), ("int_thrown", "INT"), ("passer_rating", "Rating")],
               "pass_yds", ("pass_att", 1)),
    "Runs": ([("rush_att", "Att"), ("rush_yds", "Yds"), ("ypc", "Avg."), ("rush_td", "TD"), ("fumbles_lost", "Fum.")], "rush_yds", ("rush_att", 1)),
    "Receptions": ([("targets", "Targets"), ("rec", "Rec."), ("rec_yds", "Yds"), ("yac_avg", "Avg."), ("rec_td", "TD")], "rec_yds", ("targets", 1)),
    "Defense": ([("tackles", "Tkl"), ("assist_tackles", "Ast"), ("tfl", "TFL"), ("sacks", "Sacks"), ("ints", "INT"), ("forced_fum", "FF"), ("fum_rec", "FR"), ("def_td", "TD")], "tackles", None),
    "Coverage": ([("cov_targets", "Targets"), ("cov_cmp", "Cmp allowed"), ("cov_yds", "Yds allowed"), ("cov_avg", "Yds per target"), ("cov_td", "TD allowed"), ("pds", "Passes def."), ("ints", "INT")], "pds", ("cov_targets", 1)),
    "Pass rush": ([("pressures", "Pressures"), ("sacks", "Sacks"), ("tfl", "TFL")], "pressures", ("pressures", 1)),
    "Blocking": ([("pass_blocks", "Pass blocks"), ("press_allowed", "Press. allowed"), ("sacks_allowed", "Sacks allowed"), ("run_blocks", "Run blocks"), ("run_win_pct", "Won %"), ("line_value", "Value")], "line_value", ("pass_blocks", 1)),
    "Returns": ([("kr_att", "KR"), ("kr_yds", "KR yds"), ("kr_avg", "KR avg."), ("kr_td", "KR TD"), ("pr_att", "PR"), ("pr_yds", "PR yds"), ("pr_avg", "PR avg."), ("pr_td", "PR TD")],
                "ret_yds", ("ret_att", 1)),
    "Special teams": ([("st_snaps", "ST snaps"), ("st_tackles", "ST tackles"), ("kick_blocks", "Kicks blocked")], "st_tackles", ("st_tackles", 1)),
    "Kickers": ([("fgm", "FG"), ("fga", "FG attempted"), ("fg_pct", "%"), ("punts", "Punts"), ("punt_avg", "Avg."), ("punt_in20", "In 20"), ("punt_tb", "TB")], "fgm", None),
}
TEAM_COLUMNS = [("W", "W"), ("L", "L"), ("pf", "Pts +"), ("pa", "Pts -"), ("pass_yds", "Pass yds"), ("rush_yds", "Rush Yds"),
                ("yds_allowed", "Yds allowed"), ("sacks", "Sacks"), ("takeaways", "Takeaways"), ("giveaways", "Giveaways")]


def available_years():
    """Saisons consultables : détaillées dans Games/ (match par match) ou seulement dans l'historique compact (Players/career_stats.csv)."""
    live = set()
    if os.path.isdir("Games"):
        live = {int(d) for d in os.listdir("Games") if d.isdigit() and os.path.exists(game_stats.season_path(int(d)))}
    return sorted(live | set(int(y) for y in career_stats.load_archive()["year"].unique()), reverse=True)


def _clean(value):
    if isinstance(value, (np.floating, float)):
        return None if pd.isna(value) else round(float(value), 1)
    if isinstance(value, (np.integer,)):
        return int(value)
    return value


def _derived(totals):
    t = totals.copy()
    t["yac_avg"] = t["rec_yds"] / t["rec"].replace(0, np.nan)
    t["fg_pct"] = 100.0 * t["fgm"] / t["fga"].replace(0, np.nan)
    t["cov_avg"] = t["cov_yds"] / t["cov_targets"].replace(0, np.nan)
    t["run_win_pct"] = 100.0 * t["run_wins"] / t["run_blocks"].replace(0, np.nan)
    t["line_value"] = production.value(t)
    t["punt_avg"] = t["punt_yds"] / t["punts"].replace(0, np.nan)
    t["kr_avg"] = t["kr_yds"] / t["kr_att"].replace(0, np.nan)
    t["pr_avg"] = t["pr_yds"] / t["pr_att"].replace(0, np.nan)
    t["ret_att"], t["ret_yds"] = t["kr_att"] + t["pr_att"], t["kr_yds"] + t["pr_yds"]
    return t


def player_tables(per_game, n=40, team=None, totals=None):
    """{catégorie: {columns: [(clé, libellé)], rows: [...]}} : les n meilleurs joueurs de chaque catégorie (per_game ou totaux déjà faits)."""
    totals = _derived(game_stats.season_totals(per_game) if totals is None else totals)
    if team:
        totals = totals[totals["team"] == team]
        n = 100
    out = {}
    for title, (cols, sort, minimum) in CATEGORIES.items():
        d = totals
        if title == "Kickers":
            d = d[d["position"].isin(["K", "P", "LS"])]
        elif title == "Defense":
            d = d[d["position"].isin(["DL", "LB", "CB", "S"])]
        if minimum:
            d = d[d[minimum[0]] >= minimum[1]]
        d = d.sort_values(sort, ascending=False).head(n)
        rows = [{"player_id": r["player_id"], "name": r["name"], "team": r["team"], "position": r["position"], "games": _clean(r["games"]),
                 **{k: _clean(r[k]) for k, _ in cols}} for _, r in d.iterrows()]
        out[title] = {"columns": cols, "rows": rows}
    return out


def team_table(per_game, schedule, results):
    """Une ligne par équipe : bilan, points marqués / encaissés, yards, sacks, prises et pertes de balle."""
    games = schedule.sort_values(["Week", "GameId"]).reset_index(drop=True)
    played = games.iloc[:len(results)].assign(Home_Score=results["Home_Score"].values, Away_Score=results["Away_Score"].values)
    teams = sorted(set(games["Home"]) | set(games["Away"]))
    rows = {t: {"team": t, "W": 0, "L": 0, "pf": 0, "pa": 0} for t in teams}
    opponent = {}
    for r in played.itertuples():
        for me, other, pf, pa in ((r.Home, r.Away, r.Home_Score, r.Away_Score), (r.Away, r.Home, r.Away_Score, r.Home_Score)):
            rows[me]["pf"] += int(pf)
            rows[me]["pa"] += int(pa)
            rows[me]["W" if pf > pa else "L"] += int(pf != pa)
            opponent[(r.GameId, me)] = other
    df = pd.DataFrame(rows.values())
    if per_game is not None and len(per_game):
        for col in game_stats.COUNTING:
            if col not in per_game.columns:
                per_game = per_game.assign(**{col: 0})
        pg = per_game.copy()
        pg["opp"] = [opponent.get((g, t)) for g, t in zip(pg["game_id"], pg["team"])]
        mine = pg.groupby("team")[["pass_yds", "rush_yds", "sacks", "ints", "int_thrown", "fumbles_lost"]].sum()
        against = pg.groupby("opp")[["pass_yds", "rush_yds", "sacks", "ints", "int_thrown", "fumbles_lost"]].sum()
        df = df.set_index("team")
        df["pass_yds"], df["rush_yds"] = mine["pass_yds"], mine["rush_yds"]
        df["sacks"] = mine["sacks"]
        df["yds_allowed"] = against["pass_yds"] + against["rush_yds"]
        df["takeaways"] = against["int_thrown"] + against["fumbles_lost"]
        df["giveaways"] = mine["int_thrown"] + mine["fumbles_lost"]
        df = df.reset_index().fillna(0)
    else:
        for c, _ in TEAM_COLUMNS[4:]:
            df[c] = 0
    df = df.sort_values(["W", "pf"], ascending=False)
    return [{k: _clean(v) for k, v in r.items()} for r in df.to_dict("records")]


def league_stats(year=None, team=None):
    years = available_years()
    if not years:
        return {"years": [], "year": None, "players": {}, "teams": [], "team_columns": TEAM_COLUMNS}
    year = int(year) if year and int(year) in years else years[0]
    per_game = game_stats.load_season(year)
    if per_game is None:                                        # saison archivée : totaux de l'historique, pas de détail par match
        totals = career_stats.totals_for(career_stats.season_table(), year)
        return {"years": years, "year": year, "players": player_tables(None, team=team or None, totals=totals), "team": team or None,
                "team_names": sorted(totals["team"].unique()), "teams": [], "team_columns": TEAM_COLUMNS, "archived": True}
    base = f"Games/{year}"
    teams = []
    if os.path.exists(f"{base}/schedule.csv") and os.path.exists(f"{base}/season_results.csv"):
        teams = team_table(per_game, pd.read_csv(f"{base}/schedule.csv"), pd.read_csv(f"{base}/season_results.csv"))
    return {"years": years, "year": year, "players": player_tables(per_game, team=team or None), "team": team or None,
            "team_names": sorted(per_game["team"].unique()) if per_game is not None and len(per_game) else [], "teams": teams, "team_columns": TEAM_COLUMNS}


def player_log(player_id, year):
    """Statistiques du joueur pour la saison : totaux et match par match (colonnes utiles à son poste uniquement)."""
    per_game = game_stats.load_season(year)
    if per_game is None:
        return None
    mine = per_game[per_game["player_id"] == player_id]
    if mine.empty:
        return None
    totals = _derived(game_stats.season_totals(mine)).iloc[0]
    pos = totals["position"]
    keys = {"QB": ["pass_cmp", "pass_att", "pass_yds", "pass_td", "int_thrown", "rush_att", "rush_yds", "rush_td"],
            "RB": ["rush_att", "rush_yds", "rush_td", "rec", "rec_yds", "rec_td", "fumbles_lost"],
            "WR": ["targets", "rec", "rec_yds", "rec_td", "rush_att", "rush_yds"], "TE": ["targets", "rec", "rec_yds", "rec_td"],
            "K": ["fgm", "fga"], "OL": ["pass_blocks", "press_allowed", "sacks_allowed", "run_blocks", "run_wins"], "P": ["punts", "punt_yds", "punt_in20", "punt_tb"], "LS": ["long_snaps", "bad_snaps", "tackles"]}.get(pos, ["tackles", "tfl", "sacks", *(["pressures"] if pos in ("DL", "LB") else []), *([] if pos == "DL" else ["cov_targets", "cov_yds", "pds"]), "ints", "forced_fum", "fum_rec", "def_td"] if pos in ("DL", "LB", "CB", "S") else [])
    labels = {k: l for cols, _, _ in CATEGORIES.values() for k, l in cols}
    labels.update({"run_wins": "Run blocks won", "int_thrown": "INT", "punt_yds": "Yds.", "punts": "Punts", "punt_in20": "In 20", "punt_tb": "TB", "fumbles_lost": "Fum.", "long_snaps": "Snaps", "bad_snaps": "Bad snaps"})
    cols = [(k, labels.get(k, k)) for k in keys]
    for k, _ in cols:
        if k not in mine.columns:
            mine = mine.assign(**{k: 0})
    log = [{"week": _clean(r.get("week", 0)), **{k: _clean(r[k]) for k, _ in cols}} for _, r in mine.sort_values("week").iterrows()] if "week" in mine.columns else []
    return {"year": year, "columns": cols, "totals": {k: _clean(totals[k]) for k, _ in cols}, "games": _clean(totals["games"]), "log": log}
