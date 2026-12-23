"""
GM des équipes IA (fichier Teams/gms.csv : tous les GM de la ligue, ceux sans équipe ont `Team` vide). Voir Teams/gm_model.py.
Les GM fixent la philosophie des équipes, l'efficacité de leurs négociations de salaires et de leurs échanges.
"""
import os
import random
import string

import numpy as np
import pandas as pd

from Teams import gm_model as G

GMS_PATH, PHILOSOPHY_PATH = "Teams/gms.csv", "Teams/draft_philosophy.csv"
FREE_POOL = 24
NEW_PER_YEAR = 6
RETIRE_AGE = 68
NON_RENEWAL = 0.15              # fin de contrat non renouvelée (hors licenciement) : ~7 changements de GM par an avec les licenciements et retraites, comme la NFL
_NAMES = {}


def _name():
    if not _NAMES:
        _NAMES["last"] = pd.read_csv("utils/surnames.csv", header=None)[0].tolist()
        _NAMES["first"] = pd.read_csv("utils/firstnames.csv", header=None)[0].tolist()
    return random.choice(_NAMES["last"]) + "  " + random.choice(_NAMES["first"])


def _new_id(used):
    while True:
        gid = "GM-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=5))
        if gid not in used:
            used.add(gid)
            return gid


def load():
    return pd.read_csv(GMS_PATH) if os.path.exists(GMS_PATH) else None


def by_team():
    """{équipe: ligne du GM} ; {} sans fichier."""
    df = load()
    if df is None:
        return {}
    return {r["Team"]: r for r in df[df["Team"].fillna("") != ""].to_dict("records")}


USER_START_SKILL = 55
USER_MAX_SKILL = 90


def new_user_gm(name="You"):
    """Votre GM (modes GM et GM + Coach) : il débute moyen et progresse avec l'expérience."""
    return {"name": name, "negotiation": USER_START_SKILL, "trading": USER_START_SKILL, "seasons": 0}


def user_negotiation_factor(save, player_id=None):
    """Multiplicateur de salaire que vous obtenez (0,92 à 1,08 selon votre négociation) ; 1,0 si un GM IA tient ce rôle. Moins pour un joueur que votre beau parleur a convaincu."""
    from Game import modes
    g = save.get("user_gm")
    if not (g and modes.controls_gm(save)):
        return 1.0
    from Game import assistant_gm, special_skills
    return special_skills.ask_factor(save, player_id) * G.price_factor(assistant_gm.effective(save, "negotiation"))          # avec l'aide de votre GM adjoint


def user_trading_skill(save):
    from Game import modes
    g = save.get("user_gm")
    if not (g and modes.controls_gm(save)):
        return 50.0
    from Game import assistant_gm, special_skills
    return float(assistant_gm.effective(save, "trading")) + special_skills.shark_edge(save)


def progress_user_gm(save, rng=None):
    """Chaque saison, l'expérience améliore un peu votre négociation et vos échanges (plafonnés)."""
    g = save.get("user_gm")
    if not g:
        return None
    rng = rng or np.random.default_rng()
    for k in G.SKILLS:
        g[k] = int(min(USER_MAX_SKILL, g[k] + rng.integers(0, 4)))
    g["seasons"] = int(g.get("seasons", 0)) + 1
    return g


def trading_skills():
    return {t: float(g["trading"]) for t, g in by_team().items()}


def negotiation_factors():
    from Game import special_skills
    return {t: G.price_factor(g["negotiation"]) * (special_skills.AI_CHARM if special_skills.ai_has(None, t, "smooth_talker") else 1.0) for t, g in by_team().items()}


def _write_philosophy(df):
    """Réécrit Teams/draft_philosophy.csv d'après les GM en poste (ligne par équipe, même format qu'avant)."""
    if not os.path.exists(PHILOSOPHY_PATH):
        return
    ph = pd.read_csv(PHILOSOPHY_PATH, index_col=0)
    for _, g in df[df["Team"].fillna("") != ""].iterrows():
        row = G.team_philosophy(g)
        mask = ph["Team"] == g["Team"]
        for col, value in row.items():
            ph.loc[mask, col] = value
    ph.to_csv(PHILOSOPHY_PATH)


def ensure_gms():
    """Migration : crée les GM (un par équipe + un vivier libre) et recale les philosophies. True si des fichiers ont changé."""
    if os.path.exists(GMS_PATH) or not os.path.exists("Teams/team_info.csv"):
        return False
    teams = pd.read_csv("Teams/team_info.csv", sep=";")["Team"].tolist()
    rng = np.random.default_rng()
    used = set()
    rows = [{**G.generate_gm(rng, _name(), _new_id(used)), "Team": t, "years": int(rng.integers(1, 8))} for t in teams]
    rows += [{**G.generate_gm(rng, _name(), _new_id(used)), "Team": "", "years": 0} for _ in range(FREE_POOL)]
    df = pd.DataFrame(rows)
    df.to_csv(GMS_PATH, index=False)
    _write_philosophy(df)
    return True


def offseason(year, user_team=None):
    """
    Intersaison : les GM vieillissent et progressent (ou reculent), les plus âgés partent, les équipes aux mauvais résultats en renvoient (jamais le vôtre),
    un GM libre (au hasard parmi les meilleurs) est embauché ; une petite classe de nouveaux GM entre dans le vivier.
    Retourne la liste des changements [{team, old, new}].
    """
    df = load()
    if df is None:
        return []
    rng = np.random.default_rng()
    df["age"] = df["age"] + 1
    df = G.progress_frame(df, rng)                              # négociation, échanges et œil progressent vers leur potentiel puis reculent avec l'âge (comme les coachs)
    df["years"] = df["years"].fillna(0).astype(int)
    standings = f"Games/{year - 1}/season_standings.csv"
    wins = dict(zip(*(lambda s: (s["Team"], s["Wins"]))(pd.read_csv(standings)))) if os.path.exists(standings) else {}
    changes = []
    from Game import ai_owner
    try:
        ai_owner.update_season(year - 1, user_team)               # patience des propriétaires IA (une seule mise à jour par saison)
    except (OSError, KeyError, ValueError):
        pass
    retired = df[(df["age"] > RETIRE_AGE) & (rng.random(len(df)) < 0.4)]["gm_id"]
    used = set(df["gm_id"])
    for team in df[df["Team"].fillna("") != ""]["Team"]:
        row = df[df["Team"] == team].iloc[0]
        leaves = row["gm_id"] in set(retired)
        if not leaves and team != user_team and team in wins:
            p = ai_owner.probability(team, "gm")
            leaves = rng.random() < (G.firing_probability(wins[team]) if p is None else p)
        if not leaves and row["years"] <= 1 and rng.random() < NON_RENEWAL:
            leaves = True                                       # fin de contrat non renouvelée
        if leaves:
            free = df[(df["Team"].fillna("") == "") & ~df["gm_id"].isin(retired)]
            if free.empty:
                continue
            pool = free.assign(score=free["negotiation"] + free["trading"]).nlargest(8, "score")
            new = pool.iloc[int(rng.integers(0, len(pool)))]
            df.loc[df["gm_id"] == row["gm_id"], ["Team", "years"]] = ["", 0]
            df.loc[df["gm_id"] == new["gm_id"], ["Team", "years"]] = [team, int(rng.integers(2, 6))]
            changes.append({"team": team, "old": row["name"], "new": new["name"]})
            ai_owner.reset([team], "gm")
        else:
            df.loc[df["gm_id"] == row["gm_id"], "years"] = max(0, int(row["years"]) - 1)
    df = df[~(df["gm_id"].isin(retired) & (df["Team"].fillna("") == ""))]
    fresh = [{**G.generate_gm(rng, _name(), _new_id(used)), "Team": "", "years": 0} for _ in range(NEW_PER_YEAR)]
    df = pd.concat([df, pd.DataFrame(fresh)], ignore_index=True)
    df.to_csv(GMS_PATH, index=False)
    _write_philosophy(df)
    return changes
