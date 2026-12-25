"""
Dérive avec les années : le Health check compare le début et la fin du run, pour chaque attribut de chaque poste et pour les stats de match.

    Game/reports/ratings_history.csv     une ligne par saison, une colonne par « poste attribut » : moyenne des titulaires de la ligue (les 32 meilleurs QB, 96 WR...)
    Game/reports/drift.txt               le tableau : début, fin, écart, et si ça bouge encore ou si c'est stabilisé
    league_health.txt                    une alerte par dérive au-delà des limites ci-dessous

Le début = les saisons 2 à 6 (la 1re est à part : playbook à zéro, effectifs neufs), la fin = les 5 dernières (2 à 4 et les 3 dernières pour un run de 8 à 11 saisons).
La référence est donc le début DU RUN : une ligue de départ déjà trop forte ne se voit pas ici, mais aux seuils fixes de league_health.THRESHOLDS.
Une ligue de départ différente de ce que le jeu produit bouge toujours un peu, puis se stabilise : c'est la mention « still rising / still falling » qui signale un vrai problème.
"""
import os

import numpy as np
import pandas as pd

RATINGS_FILE, TABLE_FILE = "ratings_history.csv", "drift.txt"
TEAMS = 32
MIN_SEASONS = 8                         # avant, début et fin se recouvrent presque
SKIP_POSITIONS = ("LS",)

GRADE_LIMIT, ATTRIBUTE_LIMIT, AGE_LIMIT = 3.0, 4.0, 1.5      # écart toléré entre le début et la fin (points de note, années)
MIN_WEIGHT = 0.05                       # un attribut qui pèse moins de 5 % de la note du poste reste dans le tableau, sans alerte
MAX_RATING_ALERTS = 10                  # au-delà : une seule ligne renvoie au tableau
MOVING_SHARE = 0.25                     # « bouge encore » : la dernière période a fait au moins ce quart de l'écart toléré, dans le même sens
NOISE_FACTOR = 2.0                      # l'écart doit dépasser deux fois l'erreur due au hasard d'une saison à l'autre

STAT_LIMITS = {                         # stat du Health check : (libellé, écart toléré)
    "points_per_team": ("points per team", 2.5), "completion_pct": ("completion rate (%)", 2.5), "int_per_team_game": ("interceptions per team and game", 0.12),
    "sacks_per_team_game": ("sacks per team and game", 0.35), "yards_per_carry": ("yards per carry", 0.35), "fg_pct": ("field goals made (%)", 4.0),
    "fumbles_per_team_game": ("fumbles per team and game", 0.10), "penalties_per_team_game": ("penalties per team and game", 0.8),
    "sit_third_down_rate": ("3rd down conversion", 0.05), "stat_max_pass_yds": ("best QB, passing yards", 500), "stat_max_rec_yds": ("best receiver, yards", 300),
    "stat_max_rush_yds": ("best runner, yards", 300), "n_4000_pass": ("QBs over 4,000 yards", 4), "n_1000_rec": ("receivers over 1,000 yards", 8),
    "n_1000_rush": ("runners over 1,000 yards", 7), "n_10_sacks": ("players with 10 sacks", 6), "wins_std": ("standard deviation of wins", 0.6),
    "dom_teams_15wins": ("teams with 15 wins or more", 1.0), "wins_explained_by_engine": ("wins explained by the roster", 0.12),
    "injured_players_per_team": ("injured players per team", 2.0), "starter_age": ("average starter age", 1.0), "payroll_ratio": ("payroll / salary cap", 0.06),
    "trades_pick_player": ("trades of a player for picks", 4), "trades_draft": ("draft day trades", 12),
}


# ----------------------------------------------------------------------------- mesure
def position_weights(path="Players/Players_weights.csv"):
    """{poste: {attribut: part de la note équilibrée}} (attributs qui comptent seulement)."""
    table = pd.read_csv(path, sep=";")
    out = {}
    for _, row in table[table["Philosophy"] == "Balanced"].iterrows():
        w = pd.to_numeric(row.drop(["Philosophy", "Position"]), errors="coerce").fillna(0.0)
        if row["Position"] not in SKIP_POSITIONS and w.sum() > 0:
            out[row["Position"]] = (w[w > 0] / w.sum()).to_dict()
    return out


def snapshot(year, players, weights, starters):
    """Une ligne de l'historique : {« QB accuracy » : moyenne des titulaires de la ligue}. `players` : joueurs sous contrat, `starters` : titulaires par équipe et par poste."""
    row = {"year": int(year)}
    for position, attributes in weights.items():
        group = players[players["position"] == position]
        if not len(group):
            continue
        top = group.nlargest(TEAMS * starters.get(position, 1), "grade")
        for a in ["grade", "age", *attributes]:
            if a in top.columns:
                row[f"{position} {a}"] = round(float(top[a].mean()), 3)
    return row


def collect(year, starters):
    """Mesure la ligue du dossier courant."""
    players = pd.read_csv("Players/all_players_ratings.csv")
    signed = players["player_id"].isin(pd.read_csv("Rosters/roster_table.csv")["player"])
    return snapshot(year, players[signed], position_weights(), starters)


# ----------------------------------------------------------------------------- analyse
def _window(n):
    return 0 if n < MIN_SEASONS else 5 if n >= 12 else 3


def compare(values, limit):
    """Début et fin d'une série (une valeur par saison) : dict start, end, change, recent, moving, alert ; None si le run est trop court."""
    s = pd.to_numeric(pd.Series(values), errors="coerce").dropna().to_numpy(dtype=float)
    w = _window(len(s))
    if not w:
        return None
    first, last = s[1:1 + w], s[-w:]
    before = s[max(0, len(s) - 2 * w):-w]
    change, recent = float(last.mean() - first.mean()), float(last.mean() - before.mean())
    noise = float(np.sqrt((first.var(ddof=1) + last.var(ddof=1)) / w))
    recent_noise = float(np.sqrt((before.var(ddof=1) + last.var(ddof=1)) / w))
    moving = change * recent > 0 and abs(recent) >= MOVING_SHARE * limit and abs(recent) > recent_noise
    return {"start": float(first.mean()), "end": float(last.mean()), "change": change, "recent": recent, "moving": moving,
            "alert": abs(change) > limit and abs(change) > NOISE_FACTOR * noise}


def _limit(attribute):
    return GRADE_LIMIT if attribute == "grade" else AGE_LIMIT if attribute == "age" else ATTRIBUTE_LIMIT


def ratings_drift(ratings, weights=None):
    """Tableau (poste, attribut, début, fin...) trié par ampleur. `weights` : voir position_weights ; sans lui, tous les attributs peuvent donner une alerte."""
    rows = []
    for column in [c for c in ratings.columns if c not in ("year", "league")]:
        position, attribute = column.split(" ", 1)
        found = compare(ratings[column], _limit(attribute))
        if found is None:
            continue
        if weights is not None and attribute not in ("grade", "age") and weights.get(position, {}).get(attribute, 0.0) < MIN_WEIGHT:
            found["alert"] = False
        rows.append({"position": position, "attribute": attribute, "name": column, **found})
    return pd.DataFrame(rows).sort_values("change", key=abs, ascending=False).reset_index(drop=True) if rows else pd.DataFrame()


def stats_drift(history):
    rows = []
    for key, (label, limit) in STAT_LIMITS.items():
        found = compare(history[key], limit) if key in history.columns else None
        if found is not None:
            rows.append({"key": key, "name": label, "limit": limit, **found, "ratio": abs(found["change"]) / limit})
    return pd.DataFrame(rows).sort_values("ratio", ascending=False).reset_index(drop=True) if rows else pd.DataFrame()


def _trend(row):
    if not row["moving"]:
        return "settled"
    return "still rising" if row["recent"] > 0 else "still falling"


def _digits(value):
    return 0 if abs(value) >= 200 else 1 if abs(value) >= 5 else 2


def _line(row):
    d = _digits(row["start"])
    return f"Drift of {row['name']}: {row['start']:.{d}f} to {row['end']:.{d}f} ({row['change']:+.{d}f}), {_trend(row)}"


def stat_alerts(history):
    table = stats_drift(history)
    return [_line(r) for _, r in table[table["alert"]].iterrows()] if len(table) else []


def rating_alerts(ratings, weights=None):
    """Au plus MAX_RATING_ALERTS lignes : d'abord ce qui bouge encore, puis les plus grands écarts."""
    if ratings is None or not len(ratings):
        return []
    table = ratings_drift(ratings, weights)
    if not len(table):
        return []
    hits = table[table["alert"]].sort_values("moving", ascending=False, kind="stable")
    out = [_line(r) for _, r in hits.head(MAX_RATING_ALERTS).iterrows()]
    if len(hits) > MAX_RATING_ALERTS:
        out.append(f"Drift of other ratings: {len(hits) - MAX_RATING_ALERTS} more, see {TABLE_FILE}")
    return out


# ----------------------------------------------------------------------------- rapport
def table_text(history, ratings, weights=None):
    n = len(history)
    w = _window(n)
    if not w:
        return f"Drift over the years: needs at least {MIN_SEASONS} seasons ({n} so far).\n"
    out = [f"Drift over the years: average of seasons 2 to {1 + w} against the last {w} ({n} seasons).", "'recent' = change between the last two periods. <-- = past the limit.", ""]
    head = f"{'':<36}{'start':>9}{'end':>9}{'change':>9}{'recent':>9}   trend"

    def add(title, table):
        out.extend([title, head])
        for _, r in table.iterrows():
            d = _digits(r["start"])
            out.append(f"{r['name']:<36}{r['start']:>9.{d}f}{r['end']:>9.{d}f}{r['change']:>+9.{d}f}{r['recent']:>+9.{d}f}   {_trend(r)}{'  <--' if r['alert'] else ''}")
        out.append("")
    stats = stats_drift(history)
    if len(stats):
        add("GAME STATS (largest first, compared with the limit of each one)", stats)
    table = ratings_drift(ratings, weights) if ratings is not None and len(ratings) else pd.DataFrame()
    if len(table):
        add("GRADES AND AGE BY POSITION (starters)", table[table["attribute"].isin(["grade", "age"])])
        add(f"ATTRIBUTES (starters; no alert under {MIN_WEIGHT:.0%} of the position's grade)", table[~table["attribute"].isin(["grade", "age"])])
    return "\n".join(out)


def load(directory):
    path = os.path.join(directory, RATINGS_FILE)
    return pd.read_csv(path) if os.path.exists(path) else None


def write(directory, history, ratings, weights, write_file, run_id=None):
    """Écrit l'historique des notes et le tableau de dérive ; `run_id` : copie datée dans history/ (comme les autres mesures)."""
    if ratings is not None and len(ratings):
        text = ratings.to_csv(index=False)
        write_file(os.path.join(directory, RATINGS_FILE), text)
        if run_id:
            os.makedirs(os.path.join(directory, "history"), exist_ok=True)
            write_file(os.path.join(directory, "history", f"ratings_{run_id}.csv"), text)
    write_file(os.path.join(directory, TABLE_FILE), table_text(history, ratings, weights))
