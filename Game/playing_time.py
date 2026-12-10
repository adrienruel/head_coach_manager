"""
Temps de jeu et progression en cours de saison.

Plus un jeune joue, plus il progresse (Players/players_progression.play_multiplier). Les snaps de chaque joueur (attaque + défense) sont comptés
match après match ; la croissance annuelle se répartit entre deux paliers en saison (semaines MID_WEEKS, IN_SEASON_SHARE au total) et l'intersaison (le reste).
Un coach qui fait jouer ses jeunes les fait donc progresser plus vite : c'est l'intérêt de la préférence « jeunes » du staff (voir FootballEngine/roster.YOUTH_SELECTION).
"""
import json
import os

import pandas as pd

SNAPS_PATH = "Players/season_snaps.csv"          # player_id, snaps (saison), snaps_mid (depuis le dernier palier)
FULL_SNAPS = 800                                  # snaps d'un titulaire à plein temps sur 17 matchs (la rotation des lignes en fait moins)
MID_WEEKS = (6, 12)                               # paliers de progression en saison
MID_AGE_MAX = 26                                  # au-delà, la croissance est quasi nulle : seuls les jeunes progressent en saison


def _read():
    if os.path.exists(SNAPS_PATH):
        return pd.read_csv(SNAPS_PATH).set_index("player_id")
    return pd.DataFrame(columns=["snaps", "snaps_mid"]).rename_axis("player_id")


def week_snaps(year, game_ids):
    """{player_id: snaps de la semaine} d'après le flux d'événements des matchs (attaque et défense)."""
    out = {}
    for gid in game_ids:
        path = f"Games/{year}/GameLogs/{gid}_events.json"
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            events = json.load(f)
        for e in events:
            if e.get("type") not in ("run", "pass", "sack"):
                continue
            field = e.get("on_field") or {}
            for pid in list(field.get("offense", [])) + list(field.get("defense", [])):
                out[str(pid)] = out.get(str(pid), 0) + 1
    return out


def record(year, game_ids):
    """Ajoute les snaps des matchs de la semaine au cumul de la saison."""
    new = week_snaps(year, game_ids)
    if not new:
        return
    df = _read()
    df.index = df.index.astype(str)
    add = pd.Series(new, name="n")
    df = df.reindex(df.index.union(add.index)).fillna(0)
    df["snaps"] = df["snaps"] + add.reindex(df.index).fillna(0)
    df["snaps_mid"] = df["snaps_mid"] + add.reindex(df.index).fillna(0)
    df.index.name = "player_id"
    df.to_csv(SNAPS_PATH)


def season_share():
    """{player_id: part de temps de jeu de la saison (0 à 1)}."""
    df = _read()
    return {str(p): min(1.0, float(s) / FULL_SNAPS) for p, s in df["snaps"].items()}


def reset():
    """Nouvelle saison : les compteurs repartent de zéro."""
    if os.path.exists(SNAPS_PATH):
        os.remove(SNAPS_PATH)


def on_week(save, week, game_ids):
    """À appeler après chaque semaine de match : compte les snaps puis, aux semaines MID_WEEKS, applique le palier de progression en saison."""
    record(save["year"], game_ids)
    if int(week) in MID_WEEKS:
        mid_season_progress()


def mid_season_progress():
    """Palier de milieu de saison : croissance seule (IN_SEASON_SHARE / nombre de paliers de la croissance annuelle) des jeunes, selon leurs snaps depuis le dernier palier."""
    import numpy as np
    from Players import players_progression as PP
    attributes = pd.read_csv("Players/attribute_cat.csv", sep=";")
    weights_df = pd.read_csv("Players/Players_weights.csv", sep=";")
    ratings = PP.ensure_hidden_columns(pd.read_csv("Players/all_players_ratings.csv"))
    potentials = pd.read_csv("Players/all_players_potentials.csv").drop_duplicates("player_id").set_index("player_id")
    roster_table = pd.read_csv("Rosters/roster_table.csv")
    signed = set(roster_table["player"])
    snaps = _read()
    snaps.index = snaps.index.astype(str)
    window = FULL_SNAPS * (MID_WEEKS[1] - MID_WEEKS[0]) / 17.0
    scale = PP.IN_SEASON_SHARE / len(MID_WEEKS)
    changed = 0
    rows = []
    for _, player in ratings.iterrows():
        pid = player["player_id"]
        if player["age"] > MID_AGE_MAX or pid not in signed or pid not in potentials.index:
            rows.append(player)
            continue
        share = min(1.0, float(snaps["snaps_mid"].get(str(pid), 0.0)) / window)
        new = PP.player_progression(player.copy(), potentials.loc[pid], attributes, focus="auto", snap_share=share, growth_scale=scale, in_season=True)
        rows.append(PP.recalculate_grade(new, weights_df))
        changed += 1
    out = pd.DataFrame(rows).reset_index(drop=True)
    out.to_csv("Players/all_players_ratings.csv", index=False)
    if len(snaps):
        snaps["snaps_mid"] = 0
        snaps.index.name = "player_id"
        snaps.to_csv(SNAPS_PATH)
    return changed
