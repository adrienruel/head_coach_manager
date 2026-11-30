"""
Records de la ligue et Hall of Fame (logique pure sur les statistiques de saison de chaque année).

  * records : meilleures saisons individuelles de l'histoire de la ligue et totaux de carrière ;
  * Hall of Fame : un joueur retraité entre au Hall of Fame si le score de sa carrière dépasse HOF_THRESHOLD.
"""
import pandas as pd

from Game.stats import COUNTING, season_totals

RECORD_STATS = {"Yards à la passe": "pass_yds", "Touchdowns à la passe": "pass_td", "Yards à la course": "rush_yds",
                "Touchdowns à la course": "rush_td", "Yards en réception": "rec_yds", "Réceptions": "rec", "Plaquages": "tackles",
                "Sacks": "sacks", "Interceptions": "ints", "Field goals réussis": "fgm"}
SCORE_WEIGHTS = {"pass_yds": 1 / 250, "pass_td": 1.5, "rush_yds": 1 / 100, "rush_td": 2.0, "rec_yds": 1 / 100, "rec_td": 2.0,
                 "tackles": 0.1, "sacks": 3.0, "ints": 3.0, "fgm": 0.5, "int_thrown": -1.0}
HOF_THRESHOLD = 400.0


def career_score(totals):
    """Score de carrière d'une ligne (ou colonne) de totaux."""
    return sum(totals.get(k, 0) * w for k, w in SCORE_WEIGHTS.items())


def season_table(per_game_by_year):
    """{année: statistiques match par match} -> une ligne par joueur et par saison."""
    frames = []
    for year, df in per_game_by_year.items():
        if df is None or len(df) == 0:
            continue
        t = season_totals(df)
        t["year"] = int(year)
        frames.append(t)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["player_id", "name", "team", "position", "year"] + COUNTING)


def season_records(table, n=3):
    """{statistique: [{name, team, year, value}, ...]} : les n meilleures saisons de l'histoire."""
    out = {}
    for label, col in RECORD_STATS.items():
        if col not in table.columns or table.empty:
            continue
        best = table.nlargest(n, col)
        out[label] = [{"player_id": r.player_id, "name": r.name, "team": r.team, "year": int(r.year), "value": int(getattr(r, col))}
                      for r in best.itertuples() if getattr(r, col) > 0]
    return out


def career_table(table):
    """Totaux de carrière par joueur, avec le score de carrière et le nombre de saisons."""
    if table.empty:
        return table.assign(seasons=[], score=[])
    g = table.groupby("player_id")
    totals = g[COUNTING].sum()
    totals["seasons"] = g["year"].nunique()
    for col in ("name", "position"):
        totals[col] = g[col].last()
    totals["team"] = g["team"].last()
    totals["score"] = sum(totals[k] * w for k, w in SCORE_WEIGHTS.items() if k in totals.columns)
    return totals.reset_index()


def player_career(table, player_id):
    """Fiche de carrière d'un joueur : une ligne par saison (statistiques de la saison) et ses totaux. None si inconnu."""
    rows = table[table["player_id"] == player_id].sort_values("year")
    if rows.empty:
        return None
    totals = career_table(table[table["player_id"] == player_id]).iloc[0]
    keys = [c for c in COUNTING if rows[c].sum() > 0]
    return {"name": rows.iloc[-1]["name"], "position": rows.iloc[-1]["position"], "seasons": int(len(rows)), "score": round(float(totals["score"])),
            "columns": keys, "years": [{"year": int(r["year"]), "team": r["team"], **{k: int(r[k]) for k in keys}} for _, r in rows.iterrows()],
            "totals": {k: int(totals[k]) for k in keys}}


def hall_of_fame(career, retired_ids, threshold=HOF_THRESHOLD):
    """Joueurs retraités dont la carrière dépasse le seuil, du meilleur au moins bon."""
    eligible = career[career["player_id"].isin(set(retired_ids)) & (career["score"] >= threshold)]
    return [{"player_id": r.player_id, "name": r.name, "position": r.position, "seasons": int(r.seasons), "score": round(float(r.score))}
            for r in eligible.sort_values("score", ascending=False).itertuples()]
