"""
Saison universitaire (légère) : la classe de prospects de la prochaine draft existe pendant la saison NFL et ses programmes jouent
une semaine de matchs en même temps que la NFL (12 semaines + 1 semaine de bowls). Tout est vectorisé : 64 programmes, 32 matchs et
~420 prospects par semaine, de l'ordre de la milliseconde.

  Draft/college_class.csv      année de la draft visée, semaine universitaire déjà jouée
  Draft/college_games.csv      résultats (semaine, domicile, extérieur, scores)
  Draft/college_standings.csv  bilans (victoires, défaites, points) et classement
  Draft/college_stats.csv      statistiques de saison de chaque prospect

Les statistiques découlent de la « production » du prospect (voir Draft/colleges.py) : un prospect qui produit beaucoup a de belles
lignes de stats, avec de la variance match par match et l'influence du score de son équipe. La production et les attributs restent la
vérité cachée ; les stats sont ce que les scouts voient.
"""
import os
import zlib

import numpy as np
import pandas as pd

from Draft.colleges import load_colleges

CLASS_PATH = "Draft/college_class.csv"
GAMES_PATH = "Draft/college_games.csv"
STANDINGS_PATH = "Draft/college_standings.csv"
STATS_PATH = "Draft/college_stats.csv"
PROSPECTS_PATH = "Draft/all_prospects_ratings.csv"

REGULAR_WEEKS, LAST_WEEK = 12, 13                     # semaine 13 = bowls
STAT_COLUMNS = ["games", "pass_att", "pass_cmp", "pass_yds", "pass_td", "pass_int", "rush_att", "rush_yds", "rush_td", "rec", "rec_yds",
                "rec_td", "tackles", "tfl", "sacks", "ints", "pbu", "fg_att", "fg_made", "punts", "punt_yds"]
# statistique vedette par poste (pour les classements) et colonnes affichées
HEADLINE = {"QB": "pass_yds", "RB": "rush_yds", "WR": "rec_yds", "TE": "rec_yds", "DL": "sacks", "LB": "tackles", "CB": "ints", "S": "ints",
            "K": "fg_made", "P": "punt_yds"}
LINE_COLUMNS = {"QB": ["pass_cmp", "pass_att", "pass_yds", "pass_td", "pass_int"], "RB": ["rush_att", "rush_yds", "rush_td", "rec", "rec_yds"],
                "WR": ["rec", "rec_yds", "rec_td"], "TE": ["rec", "rec_yds", "rec_td"], "OL": [],
                "DL": ["tackles", "tfl", "sacks"], "LB": ["tackles", "tfl", "sacks", "ints"], "CB": ["tackles", "ints", "pbu"],
                "S": ["tackles", "ints", "pbu"], "K": ["fg_made", "fg_att"], "P": ["punts", "punt_yds"]}


# ----------------------------------------------------------------------------- classe
def class_info():
    if not os.path.exists(CLASS_PATH):
        return None
    row = pd.read_csv(CLASS_PATH).iloc[0]
    return {"draft_year": int(row["draft_year"]), "week": int(row["week"])}


def _write_info(draft_year, week):
    os.makedirs("Draft", exist_ok=True)
    pd.DataFrame([{"draft_year": int(draft_year), "week": int(week)}]).to_csv(CLASS_PATH, index=False)


def ensure_class(draft_year, progress=lambda m: None, legends=True) -> bool:
    """
    S'assure que la classe de la draft `draft_year` existe (prospects, potentiels) et que sa saison universitaire est prête.
    `legends` : laisse entrer 2 à 5 personnages emblématiques (Draft/legends.py). Retourne True si elle vient d'être générée. Les générateurs sont ceux de la draft : prepare_draft ne la régénère pas.
    """
    info = class_info()
    if info and info["draft_year"] == int(draft_year) and os.path.exists(PROSPECTS_PATH):
        return False
    import sys
    import warnings
    warnings.filterwarnings("ignore")
    for stream in (sys.stdout, sys.stderr):              # les générateurs impriment des emojis (console Windows cp1252)
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    import Draft.generate_all_prospects as generate_all_prospects
    import Draft.generate_prospects_potential as generate_prospects_potential
    progress("Prospect class (college season)...")
    generate_all_prospects.main(draft_year, legends)
    generate_prospects_potential.main()
    reset_season(draft_year)
    return True


def reset_season(draft_year):
    for path in (GAMES_PATH, STANDINGS_PATH, STATS_PATH):
        if os.path.exists(path):
            os.remove(path)
    _write_info(draft_year, 0)


# ----------------------------------------------------------------------------- simulation
def _strength(colleges):
    return (0.6 * colleges["talent"] + 0.4 * colleges["coaching"]).values.astype(float)


def _rng(draft_year, week):
    return np.random.default_rng(zlib.crc32(f"college-{draft_year}-{week}".encode()))


def _games_frame():
    return pd.read_csv(GAMES_PATH) if os.path.exists(GAMES_PATH) else pd.DataFrame(columns=["week", "home", "away", "home_score", "away_score"])


def _simulate_games(colleges, week, rng):
    names = colleges["college"].tolist()
    strength = _strength(colleges)
    order = rng.permutation(len(names))
    rows = []
    for k in range(0, len(order) - 1, 2):
        h, a = order[k], order[k + 1]
        diff = (strength[h] + 2.0 - strength[a]) / 4.0                    # avantage du terrain : +2 points de force
        pts_h = max(0, int(round(27 + 0.55 * diff + rng.normal(0, 9))))
        pts_a = max(0, int(round(27 - 0.55 * diff + rng.normal(0, 9))))
        if pts_h == pts_a:
            pts_h += 3
        rows.append({"week": week, "home": names[h], "away": names[a], "home_score": pts_h, "away_score": pts_a})
    return pd.DataFrame(rows)


def standings(games=None):
    games = _games_frame() if games is None else games
    colleges = load_colleges()["college"].tolist()
    table = {c: {"college": c, "wins": 0, "losses": 0, "pf": 0, "pa": 0} for c in colleges}
    for g in games.itertuples():
        for team, pf, pa in ((g.home, g.home_score, g.away_score), (g.away, g.away_score, g.home_score)):
            row = table[team]
            row["wins"] += pf > pa
            row["losses"] += pf < pa
            row["pf"] += pf
            row["pa"] += pa
    out = pd.DataFrame(table.values())
    out["diff"] = out["pf"] - out["pa"]
    out = out.sort_values(["wins", "diff"], ascending=False).reset_index(drop=True)
    out["rank"] = out.index + 1
    return out


def _player_week(prospects, games, rng):
    """Statistiques d'une semaine pour chaque prospect dont le programme a joué : DataFrame aligné sur `prospects`."""
    score = {}
    for g in games.itertuples():
        score[g.home] = (g.home_score, g.away_score)
        score[g.away] = (g.away_score, g.home_score)
    n = len(prospects)
    pf = prospects["college"].map(lambda c: score.get(c, (np.nan, np.nan))[0]).values.astype(float)
    pa = prospects["college"].map(lambda c: score.get(c, (np.nan, np.nan))[1]).values.astype(float)
    played = ~np.isnan(pf) & (rng.random(n) > 0.04)                           # 4 % de matchs manqués
    pf, pa = np.nan_to_num(pf, nan=27.0), np.nan_to_num(pa, nan=27.0)
    off_f = np.clip((pf - 27.0) / 12.0, -1.5, 2.0)                           # entourage offensif du match
    def_f = np.clip((27.0 - pa) / 12.0, -1.5, 2.0)
    zp = (prospects["production"].values.astype(float) - 50.0) / 18.0 + rng.normal(0, 0.55, n)
    pos = prospects["position"].values
    out = pd.DataFrame(0.0, index=prospects.index, columns=STAT_COLUMNS)
    out["games"] = played.astype(float)

    def pois(lam):
        return rng.poisson(np.clip(lam, 0.0, None)).astype(float)

    m = pos == "QB"
    att = np.clip(np.round(31 + 3 * off_f + rng.normal(0, 5, n)), 12, 55)
    pct = np.clip(0.62 + 0.05 * zp, 0.42, 0.80)
    cmp_ = np.round(att * np.clip(pct + rng.normal(0, 0.06, n), 0.3, 0.9))
    out.loc[m, "pass_att"], out.loc[m, "pass_cmp"] = att[m], cmp_[m]
    out.loc[m, "pass_yds"] = np.clip(cmp_ * (11.0 + 1.4 * zp + rng.normal(0, 1.5, n)), 0, None)[m].round()
    out.loc[m, "pass_td"] = pois(1.7 + 0.5 * zp + 0.6 * off_f)[m]
    out.loc[m, "pass_int"] = pois(0.75 - 0.25 * zp)[m]
    out.loc[m, "rush_att"] = pois(5 + 2 * rng.random(n))[m]
    out.loc[m, "rush_yds"] = (out.loc[m, "rush_att"] * np.clip(3.5 + zp[m], 0, 8)).round()
    m = pos == "RB"
    ratt = np.clip(np.round(15 + 3.5 * zp + 2 * off_f + rng.normal(0, 3.5, n)), 3, 36)
    out.loc[m, "rush_att"] = ratt[m]
    out.loc[m, "rush_yds"] = np.clip(ratt * (4.7 + 0.8 * zp + rng.normal(0, 0.9, n)), 0, None)[m].round()
    out.loc[m, "rush_td"] = pois(0.7 + 0.3 * zp + 0.35 * off_f)[m]
    out.loc[m, "rec"] = pois(2.2 + 0.7 * zp)[m]
    out.loc[m, "rec_yds"] = (out.loc[m, "rec"] * np.clip(7.5 + 1.5 * zp[m], 1, 15)).round()
    for p, base in (("WR", 4.6), ("TE", 3.4)):
        m = pos == p
        rec = pois(base + 1.2 * zp + 0.6 * off_f)
        out.loc[m, "rec"] = rec[m]
        out.loc[m, "rec_yds"] = np.clip(rec * (12.5 + 1.8 * zp + rng.normal(0, 2.0, n)), 0, None)[m].round()
        out.loc[m, "rec_td"] = pois(0.45 + 0.2 * zp + 0.25 * off_f)[m]
    m = pos == "DL"
    out.loc[m, "tackles"] = pois(3.3 + 0.8 * zp + 0.4 * def_f)[m]
    out.loc[m, "tfl"] = pois(0.8 + 0.4 * zp + 0.2 * def_f)[m]
    out.loc[m, "sacks"] = pois(0.45 + 0.28 * zp + 0.12 * def_f)[m]
    m = pos == "LB"
    out.loc[m, "tackles"] = pois(6.2 + 1.2 * zp)[m]
    out.loc[m, "tfl"] = pois(0.9 + 0.4 * zp)[m]
    out.loc[m, "sacks"] = pois(0.25 + 0.15 * zp)[m]
    out.loc[m, "ints"] = pois(0.08 + 0.05 * zp + 0.03 * def_f)[m]
    for p, tk in (("CB", 3.4), ("S", 5.4)):
        m = pos == p
        out.loc[m, "tackles"] = pois(tk + 0.8 * zp)[m]
        out.loc[m, "ints"] = pois(0.12 + 0.07 * zp + 0.04 * def_f)[m]
        out.loc[m, "pbu"] = pois(0.6 + 0.3 * zp + 0.2 * def_f)[m]
    m = pos == "K"
    fga = pois(1.9 + 0.5 * off_f)
    made = np.minimum(fga, rng.binomial(fga.astype(int), np.clip(0.80 + 0.04 * zp, 0.5, 0.97)))
    out.loc[m, "fg_att"], out.loc[m, "fg_made"] = fga[m], made[m]
    m = pos == "P"
    punts = pois(4.2 - 0.5 * off_f)
    out.loc[m, "punts"] = punts[m]
    out.loc[m, "punt_yds"] = np.clip(punts * (43 + 1.8 * zp + rng.normal(0, 1.5, n)), 0, None)[m].round()
    out.loc[~played, :] = 0.0
    return out


def _load_prospects():
    return pd.read_csv(PROSPECTS_PATH, usecols=lambda c: c in ("player_id", "name", "position", "college", "production", "age"))


def advance_week(draft_year=None):
    """Joue la prochaine semaine universitaire (rien après la semaine des bowls). Retourne la semaine jouée ou None."""
    info = class_info()
    if info is None or not os.path.exists(PROSPECTS_PATH) or info["week"] >= LAST_WEEK:
        return None
    week = info["week"] + 1
    rng = _rng(info["draft_year"], week)
    colleges = load_colleges()
    games = _simulate_games(colleges, week, rng)
    pd.concat([_games_frame(), games], ignore_index=True).to_csv(GAMES_PATH, index=False)
    prospects = _load_prospects().drop_duplicates("player_id").reset_index(drop=True)
    week_stats = _player_week(prospects, games, rng)
    if os.path.exists(STATS_PATH):
        total = pd.read_csv(STATS_PATH).set_index("player_id").reindex(prospects["player_id"]).fillna(0.0).reset_index(drop=True)
    else:
        total = pd.DataFrame(0.0, index=prospects.index, columns=STAT_COLUMNS)
    total[STAT_COLUMNS] = total[STAT_COLUMNS].values + week_stats[STAT_COLUMNS].values
    total.insert(0, "player_id", prospects["player_id"].values)
    total.to_csv(STATS_PATH, index=False)
    standings().to_csv(STANDINGS_PATH, index=False)
    _write_info(info["draft_year"], week)
    return week


def advance_to(week):
    """Rattrape la saison universitaire jusqu'à la semaine `week` (au plus LAST_WEEK) : utile pour une partie chargée en cours de saison."""
    done = None
    while (class_info() or {"week": LAST_WEEK})["week"] < min(int(week), LAST_WEEK):
        done = advance_week()
        if done is None:
            break
    return done


def finish_season():
    advance_to(LAST_WEEK)


# ----------------------------------------------------------------------------- consultation
def ranking(limit=25):
    if not os.path.exists(STANDINGS_PATH):
        return standings(_games_frame()).head(limit).to_dict("records")
    return pd.read_csv(STANDINGS_PATH).head(limit).to_dict("records")


def results(week=None, limit=12):
    """Résultats les plus marquants d'une semaine (les matchs des programmes les mieux classés d'abord)."""
    games = _games_frame()
    if games.empty:
        return []
    week = int(games["week"].max()) if week is None else int(week)
    g = games[games["week"] == week]
    rank = {r["college"]: r["rank"] for r in ranking(64)}
    g = g.assign(best=[min(rank.get(a, 99), rank.get(b, 99)) for a, b in zip(g["home"], g["away"])]).sort_values("best")
    return g.head(limit).drop(columns="best").to_dict("records")


def stat_line(row, position):
    cols = LINE_COLUMNS.get(position, [])
    return {c: int(row[c]) for c in cols if c in row}


def leaders(position, limit=10):
    """Meilleurs prospects du poste d'après la statistique vedette (OL : production), avec leur ligne de stats."""
    prospects = _load_prospects().drop_duplicates("player_id")
    prospects = prospects[prospects["position"] == position]
    if prospects.empty:
        return []
    stats = pd.read_csv(STATS_PATH).set_index("player_id") if os.path.exists(STATS_PATH) else pd.DataFrame(columns=STAT_COLUMNS)
    key = HEADLINE.get(position)
    rows = []
    for r in prospects.itertuples():
        s = stats.loc[r.player_id] if r.player_id in stats.index else None
        score = float(s[key]) if (s is not None and key) else float(r.production)
        rows.append({"player_id": r.player_id, "name": r.name, "position": position, "college": r.college, "age": int(r.age), "score": score,
                     "games": int(s["games"]) if s is not None else 0, "line": stat_line(s, position) if s is not None else {}})
    rows.sort(key=lambda x: -x["score"])
    return rows[:limit]
