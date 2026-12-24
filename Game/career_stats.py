"""
Historique compact des statistiques : une ligne par joueur et par saison (Players/career_stats.csv).

Les statistiques match par match d'une saison (Games/<année>/player_stats.csv, ~1 Mo) ne sont gardées que 2 saisons dans un preset ou une
sauvegarde : l'historique se perdait. Ce fichier (~150 Ko par saison) est alimenté à chaque début d'intersaison (et complété avec toute saison
encore présente dans Games/), repris dans les presets et les sauvegardes ; records, Hall of Fame, fiches de carrière, historique d'équipe et
leaders des saisons passées se calculent depuis lui. Le preset de base n'en contient pas : l'historique démarre à la première saison jouée.
"""
import os

import numpy as np
import pandas as pd

from Game import stats as game_stats

PATH = "Players/career_stats.csv"
EXTRA = ["games", "perf"]                    # matchs joués, note de performance moyenne (50 = attendue)


def _empty():
    return pd.DataFrame(columns=["player_id", "year", "name", "team", "position"] + EXTRA + game_stats.COUNTING)


def load_archive():
    if not os.path.exists(PATH):
        return _empty()
    df = pd.read_csv(PATH, dtype={"player_id": str})
    for c in game_stats.COUNTING + EXTRA:
        if c not in df.columns:
            df[c] = 0
    return df


def season_rows(year, per_game=None):
    """Lignes d'une saison (totaux + note de performance moyenne) depuis les statistiques match par match ; None si absentes."""
    per_game = game_stats.load_season(year) if per_game is None else per_game
    if per_game is None or len(per_game) == 0:
        return None
    t = game_stats.season_totals(per_game)
    perf = per_game.assign(_perf=game_stats.performance(per_game)).groupby("player_id")["_perf"].mean()
    t["perf"] = t["player_id"].map(perf).round(1)
    t["year"] = int(year)
    t["player_id"] = t["player_id"].astype(str)
    return t[["player_id", "year", "name", "team", "position"] + EXTRA + game_stats.COUNTING]


def _live_years():
    if not os.path.isdir("Games"):
        return []
    return sorted(int(d) for d in os.listdir("Games") if d.isdigit() and os.path.exists(game_stats.season_path(int(d))))


def archive(years=None):
    """Écrit (ou réécrit) les saisons données (par défaut : toutes celles encore présentes dans Games/) dans l'historique."""
    years = _live_years() if years is None else years
    df = load_archive()
    frames = [df]
    done = []
    for y in years:
        rows = season_rows(y)
        if rows is None:
            continue
        frames[0] = frames[0][frames[0]["year"] != int(y)]
        frames.append(rows)
        done.append(int(y))
    if not done:
        return []
    out = pd.concat([f for f in frames if len(f)], ignore_index=True).sort_values(["year", "team", "position", "name"])
    out.to_csv(PATH, index=False)
    return done


def sources(before=None):
    """Fichiers dont dépend `season_table` : l'historique et les saisons encore détaillées dans Games/ (celles d'avant `before`)."""
    return [p for p in [PATH] if os.path.exists(p)] + [game_stats.season_path(y) for y in _live_years() if before is None or y < int(before)]


def season_table(before=None):
    """Toutes les saisons : l'historique, complété (et remplacé) par les saisons encore détaillées dans Games/ (la saison en cours).
    `before` : ne calcule pas les saisons détaillées à partir de cette année (l'appelant ne lit que les précédentes)."""
    df = load_archive()
    live = [r for r in (season_rows(y) for y in _live_years() if before is None or y < int(before)) if r is not None]
    if live:
        lv = pd.concat(live, ignore_index=True)
        df = pd.concat([df[~df["year"].isin(set(lv["year"]))], lv], ignore_index=True)
    for c in game_stats.COUNTING + EXTRA:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)
    df["year"] = df["year"].astype(int)
    return df


def years():
    t = season_table()
    return sorted(t["year"].unique().tolist(), reverse=True) if len(t) else []


def totals_for(table, year):
    """Totaux d'une saison (mêmes colonnes que stats.season_totals) depuis la table des saisons."""
    t = table[table["year"] == int(year)].copy()
    t["passer_rating"] = game_stats.passer_rating(t["pass_att"], t["pass_cmp"], t["pass_yds"], t["pass_td"], t["int_thrown"])
    t["ypc"] = t["rush_yds"] / t["rush_att"].replace(0, np.nan)
    return t


# ----------------------------------------------------------------------------- vues
MAIN_STATS = {"QB": ("pass_yds", "pass_td"), "RB": ("rush_yds", "rush_td"), "WR": ("rec_yds", "rec_td"), "TE": ("rec_yds", "rec_td"),
              "DL": ("sacks", "tackles"), "LB": ("tackles", "sacks"), "CB": ("ints", "tackles"), "S": ("tackles", "ints"), "K": ("fgm", "fga"),
              "P": ("punts", "punt_yds"), "LS": ("long_snaps", "bad_snaps")}


def player_curves(table, player_id):
    """Courbes de la fiche joueur : statistique principale du poste, touchdowns / 2e statistique et note de performance, saison par saison,
    avec la moyenne des titulaires du même poste la même saison (joueurs avec au moins 8 matchs)."""
    rows = table[table["player_id"] == str(player_id)].sort_values("year")
    if rows.empty:
        return None
    pos = rows.iloc[-1]["position"]
    main, second = MAIN_STATS.get(pos, ("tackles", "sacks"))
    out = {"position": pos, "main": main, "second": second, "points": []}
    for r in rows.itertuples():
        peers = table[(table["year"] == r.year) & (table["position"] == r.position) & (table["games"] >= 8)]
        out["points"].append({"year": int(r.year), "team": r.team, "games": int(r.games), main: int(getattr(r, main)),
                              second: int(getattr(r, second)), "perf": round(float(r.perf), 1),
                              "peer_" + main: round(float(peers[main].mean()), 1) if len(peers) else None,
                              "peer_perf": round(float(peers["perf"].mean()), 1) if len(peers) else None})
    return out


def player_history(table, player_id, grades=None, honors=None):
    """Historique saison par saison pour la fiche joueur (aide à décider d'une re-signature) : statistiques du poste, forme moyenne, comparaison avec les titulaires
    du poste, note en fin de saison (si connue) et distinctions. Retourne None sans statistique."""
    rows = table[table["player_id"] == str(player_id)].sort_values("year")
    if rows.empty:
        return None
    pos = rows.iloc[-1]["position"]
    cols = [c for c in game_stats.COUNTING if rows[c].sum() > 0 and c not in ("long_snaps", "bad_snaps", "st_snaps")]
    grade = {} if grades is None or grades.empty else {int(r.year): float(r.grade) for r in grades[grades["player_id"].astype(str) == str(player_id)].itertuples()}
    marks = honors or {}
    out = []
    for r in rows.itertuples():
        peers = table[(table["year"] == r.year) & (table["position"] == r.position) & (table["games"] >= 8)]
        row = {"year": int(r.year), "team": r.team, "games": int(r.games), "perf": round(float(r.perf), 1), "peer_perf": round(float(peers["perf"].mean()), 1) if len(peers) else None,
               "grade": round(grade[int(r.year)], 1) if int(r.year) in grade else None, "honors": marks.get(int(r.year), [])}
        row.update({c: int(getattr(r, c)) for c in cols})
        out.append(row)
    totals = {c: int(rows[c].sum()) for c in cols}
    totals["games"] = int(rows["games"].sum())
    return {"position": pos, "columns": cols, "rows": out, "totals": totals}


def team_history(table, team):
    """Page historique d'une équipe : pour chaque saison, ses meneurs (passe, course, réception, plaquages, sacks, interceptions)."""
    t = table[table["team"] == team]
    out = []
    for y in sorted(t["year"].unique(), reverse=True):
        s = t[t["year"] == y]
        leaders = {}
        for label, col in (("Pass", "pass_yds"), ("Run", "rush_yds"), ("Receptions", "rec_yds"), ("Tackles", "tackles"), ("Sacks", "sacks"),
                           ("Interceptions", "ints")):
            if len(s) and s[col].max() > 0:
                b = s.loc[s[col].idxmax()]
                leaders[label] = {"player_id": b["player_id"], "name": b["name"], "position": b["position"], "value": int(b[col])}
        out.append({"year": int(y), "players": int(len(s)), "leaders": leaders,
                    "totals": {k: int(s[k].sum()) for k in ("pass_yds", "rush_yds", "pass_td", "rush_td", "sacks", "ints")}})
    return out


def leaders_by_season(table, stat, position=None, n=5):
    """Leaders d'une statistique pour chaque saison (comparaison entre les années)."""
    if stat not in game_stats.COUNTING:
        raise ValueError(f"Unknown statistic: {stat}")
    t = table if position is None else table[table["position"] == position]
    out = []
    for y in sorted(t["year"].unique(), reverse=True):
        top = t[t["year"] == y].nlargest(n, stat)
        out.append({"year": int(y), "rows": [{"player_id": r.player_id, "name": r.name, "team": r.team, "position": r.position,
                                              "value": int(getattr(r, stat))} for r in top.itertuples() if getattr(r, stat) > 0]})
    return out
