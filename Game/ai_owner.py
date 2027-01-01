"""
Propriétaires des équipes IA : même patience que la vôtre (Game/career.py), appliquée à leur head coach et à leur GM.

Chaque équipe a deux patiences (Teams/owner_patience.csv : `hc` jugé comme en mode Coach, `gm` comme en mode GM), mises à jour à chaque fin de saison
avec `career.season_patience` : victoires contre l'attente (force de l'effectif), parcours en playoffs, popularité. S'y ajoute une attente de playoffs
(`career.playoff_expectation_delta`) et la protection d'un head coach mal entouré (`career.roster_shield`) : une équipe forte ou « win now » qui n'y gagne rien perd de la patience, même avec de bonnes victoires.
Le renvoi est tiré selon la patience (`fire_probability`) ; le nouveau titulaire repart d'une patience de départ. Votre équipe est ignorée.
"""
import os

import numpy as np
import pandas as pd

from Game import career

PATH = "Teams/owner_patience.csv"
COLS = ["Team", "hc", "gm", "popularity", "year", "hc_years", "gm_years"]
FIRE_FROM = {"hc": 50.0, "gm": 42.0}                 # sous ce niveau, le risque monte ; le GM est plus patient que pour un head coach
FIRE_SPAN, FIRE_BASE, FIRE_MAX = 40.0, 0.01, 0.90
NEW_HIRE_PATIENCE = 70.0
TENURE_FROM = {"hc": 5, "gm": 8}                      # usure au-delà de ce nombre de saisons dans le même poste (départ, retraite, promotion)
TENURE_STEP = {"hc": 0.03, "gm": 0.02}
ATTRITION = {"hc": 0.06, "gm": 0.0}                   # départs sans rapport avec le bilan (retraite, fin de cycle, poste ailleurs) : un head coach reste 4 à 5 saisons en moyenne dans la NFL


def fire_probability(patience, role):
    gap = (FIRE_FROM[role] - float(patience)) / FIRE_SPAN
    return float(FIRE_BASE + (FIRE_MAX - FIRE_BASE) * min(1.0, max(0.0, gap)))


def load():
    if os.path.exists(PATH):
        return pd.read_csv(PATH)
    return pd.DataFrame(columns=COLS)


def strength_percentiles():
    """{équipe: force de l'effectif en percentile} : mêmes pondérations que l'objectif de votre propriétaire."""
    from Game import season
    from Game.core import teams_info
    players = season._roster_players(None)
    starters = players[players["starter"]]
    imp = starters["position"].map({"QB": 3.0, "WR": 1.3, "RB": 0.9, "TE": 1.0, "OL": 1.2, "DL": 1.4, "LB": 1.1, "CB": 1.3, "S": 1.0, "K": 0.4, "P": 0.3}).fillna(1.0)
    strength = (starters.assign(w=starters["grade"] * imp).groupby("team_name")["w"].sum() / imp.groupby(starters["team_name"]).sum()).rank(pct=True)
    return strength.to_dict()


def update_season(year, user_team=None, strength=None, stages=None, wins=None, philosophy=None):
    """Met à jour les patiences de toutes les équipes IA pour la saison `year` (déjà jouée). Idempotent. Retourne le tableau."""
    df = load()
    if len(df) and (df["year"] >= year).all():
        return df
    if wins is None:
        wins = pd.read_csv(f"Games/{year}/season_standings.csv").set_index("Team")["Wins"].to_dict()
    if strength is None:
        strength = strength_percentiles()
    if stages is None:
        from Game import season
        stages = {t: season._team_playoff_stage(year, t) for t in wins}
    if philosophy is None:
        try:
            philosophy = pd.read_csv("Teams/draft_philosophy.csv").set_index("Team")["Future_philosophy"].to_dict()
        except (OSError, KeyError):
            philosophy = {}
    rows = df.set_index("Team").to_dict("index") if len(df) else {}
    for team, w in wins.items():
        if team == user_team:
            continue
        r = rows.get(team, {"hc": career.START_PATIENCE, "gm": career.START_PATIENCE, "popularity": career.START_POPULARITY, "hc_years": 0, "gm_years": 0})
        pct = float(strength.get(team, 0.5))
        stage = stages.get(team, career.PLAYOFF_STAGES[0])
        expected = career.expected_wins(pct)
        win_now = philosophy.get(team) == "Value_Now"
        pop = career.update_popularity(r["popularity"], w, stage)
        out = {"popularity": pop, "year": year, "hc_years": int(r.get("hc_years", 0)) + 1, "gm_years": int(r.get("gm_years", 0)) + 1}
        for role, mode in (("hc", "coach"), ("gm", "gm")):
            value, _ = career.season_patience(r[role], w, expected, stage, mode, 0.0, 1.0, pop, strength=pct)
            out[role] = float(np.clip(value + career.playoff_expectation_delta(pct, stage, win_now), 0.0, 100.0))
        rows[team] = out
    df = pd.DataFrame([{"Team": t, **v} for t, v in rows.items()], columns=COLS)
    df.to_csv(PATH, index=False)
    return df


def probability(team, role):
    """Probabilité que le head coach (`hc`) ou le GM de cette équipe soit renvoyé ; None si l'équipe n'a pas de patience enregistrée."""
    df = load()
    row = df[df["Team"] == team]
    if row.empty:
        return None
    p = fire_probability(row.iloc[0][role], role)
    tenure = int(row.iloc[0][role + "_years"])
    p += ATTRITION.get(role, 0.0)
    if tenure > TENURE_FROM[role]:
        p += TENURE_STEP[role] * (tenure - TENURE_FROM[role])
    return float(min(0.95, p))


def reset(teams, role):
    """Nouveau titulaire (renvoi ou départ) : la patience repart de NEW_HIRE_PATIENCE."""
    df = load()
    if df.empty or not len(teams):
        return
    df.loc[df["Team"].isin(list(teams)), [role, role + "_years"]] = [NEW_HIRE_PATIENCE, 0]
    df.to_csv(PATH, index=False)
