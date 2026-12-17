"""
Scouting en saison de votre équipe : plus on regarde un poste ou un joueur, plus l'erreur d'évaluation de vos scouts diminue.
Draft/user_scouting.csv : team, kind (position | player), target (poste ou player_id), reps (séances validées), pending (1 = cette semaine).
Le facteur obtenu multiplie l'écart-type de l'erreur de scouting (Teams/scouting.perceived_values : sd_factor) ; il agit sur le tableau de draft
de l'équipe et sur la fiche des prospects.
"""
import os

import numpy as np
import pandas as pd

PATH = "Draft/user_scouting.csv"
COLUMNS = ["team", "kind", "target", "reps", "pending"]
POSITION_FACTOR = 0.88           # par séance sur un poste : tous ses prospects sont un peu mieux connus
PLAYER_FACTOR = 0.70             # par séance sur un joueur : bien mieux connu, mais un seul joueur
MIN_FACTOR = 0.30
PUBLIC_TEAM = "*"                # lignes communes à toutes les équipes : les meilleurs prospects sont connus de tout le monde
PUBLIC_FACTOR = {2: 0.55, 1: 0.75}       # palier 2 : les 10 premiers ; palier 1 : les suivants jusqu'au 32e
PUBLIC_TOP = (10, 32)
AI_MAX_POSITIONS = 2


def load():
    if not os.path.exists(PATH):
        return pd.DataFrame(columns=COLUMNS)
    return pd.read_csv(PATH, dtype={"team": str, "kind": str, "target": str})


def _save(df):
    os.makedirs("Draft", exist_ok=True)
    df.to_csv(PATH, index=False)


def reset():
    if os.path.exists(PATH):
        os.remove(PATH)


def reps_for(team, df=None):
    """({poste: séances}, {player_id: séances}) en comptant la séance de la semaine en cours."""
    df = load() if df is None else df
    mine = df[df["team"] == team]
    public = df[df["team"] == PUBLIC_TEAM]
    total = (mine["reps"].fillna(0) + mine["pending"].fillna(0)).astype(int)
    pos = {t: int(n) for t, n in zip(mine.loc[mine["kind"] == "position", "target"], total[mine["kind"] == "position"])}
    ply = {t: int(n) for t, n in zip(mine.loc[mine["kind"] == "player", "target"], total[mine["kind"] == "player"])}
    ply.update({"pub:" + str(t): int(n) for t, n in zip(public["target"], public["reps"].fillna(0))})      # notoriété (voir mark_public)
    return pos, ply


def factor_of(position, player_id, pos_reps, player_reps):
    f = POSITION_FACTOR ** pos_reps.get(position, 0) * PLAYER_FACTOR ** player_reps.get(str(player_id), 0)
    f *= PUBLIC_FACTOR.get(player_reps.get("pub:" + str(player_id), 0), 1.0)
    return max(MIN_FACTOR, f)


def factor(team, prospects):
    """Multiplicateur d'erreur de chaque prospect (1,0 = scouting normal) pour `team` ; tableau aligné sur `prospects`."""
    df = load()
    if df.empty:
        return np.ones(len(prospects))
    pos, ply = reps_for(team, df)
    return np.array([factor_of(p, i, pos, ply) for p, i in zip(prospects["position"], prospects["player_id"])])


def set_pending(team, positions, players):
    """Remplace les assignations de la semaine de `team` (les séances déjà validées restent)."""
    df = load()
    df.loc[df["team"] == team, "pending"] = 0
    df = _add_rows(df, team, positions, players)
    _save(df)


def _add_rows(df, team, positions, players):
    rows = [("position", t) for t in positions] + [("player", str(t)) for t in players]
    for kind, target in rows:
        hit = (df["team"] == team) & (df["kind"] == kind) & (df["target"] == target)
        if hit.any():
            df.loc[hit, "pending"] = 1
        else:
            df.loc[len(df)] = [team, kind, target, 0, 1]
    return df[(df["reps"].fillna(0) > 0) | (df["pending"].fillna(0) > 0)]


def add_reps(team, reps):
    """Séances définitives ajoutées d'un coup (événements pré-draft) : reps = {player_id: nombre de séances}."""
    df = load()
    for pid, n in reps.items():
        hit = (df["team"] == team) & (df["kind"] == "player") & (df["target"] == str(pid))
        if hit.any():
            df.loc[hit, "reps"] = df.loc[hit, "reps"].fillna(0).astype(int) + int(n)
        else:
            df.loc[len(df)] = [team, "player", str(pid), int(n), 0]
    _save(df)


def add_season(rows):
    """Séances déjà faites ajoutées d'un bloc, sur des lignes qui n'existent pas encore : rows = [(équipe, « position » | « player », cible, séances)]."""
    df = load()
    new = pd.DataFrame([(t, k, str(x), int(n), 0) for t, k, x, n in rows], columns=COLUMNS)
    _save(new if df.empty else pd.concat([df, new], ignore_index=True))


def commit(team=None):
    """Fin de semaine : les séances en attente deviennent définitives."""
    df = load()
    if df.empty:
        return
    mask = (df["pending"].fillna(0) > 0) & ((df["team"] == team) if team else True)
    df.loc[mask, "reps"] = df.loc[mask, "reps"].fillna(0).astype(int) + 1
    df.loc[mask, "pending"] = 0
    _save(df)


def mark_public(scores):
    """
    Notoriété : les 10 premiers prospects du classement des médias (`scores`, Series indexée par player_id) sont connus de toutes les équipes,
    les suivants jusqu'au 32e un peu moins. Réduit l'écart entre les évaluations des équipes pour le haut de la classe.
    """
    df = load()
    df = df[df["team"] != PUBLIC_TEAM]
    ranked = scores.sort_values(ascending=False)
    rows = [(PUBLIC_TEAM, "player", str(pid), 2 if i < PUBLIC_TOP[0] else 1, 0) for i, pid in enumerate(ranked.index[:PUBLIC_TOP[1]])]
    _save(pd.concat([df, pd.DataFrame(rows, columns=COLUMNS)], ignore_index=True))


def ai_round(teams, levels, needs, boards, budget_of, position_cost, player_cost):
    """
    Séances de scouting hebdomadaires des équipes IA, selon leurs besoins : les postes en plus grand besoin d'abord (au plus AI_MAX_POSITIONS),
    puis les meilleurs prospects de ces postes d'après leur propre tableau. Les séances sont définitives tout de suite.
    teams : liste ; needs : {équipe: {poste: besoin}} ; boards : DataFrame du tableau de draft (Team, Position, Final Grade, player_id) ou None.
    """
    df = load()
    rank = {"Heavy Need": 0, "Need": 1}
    for team in teams:
        budget = budget_of(levels.get(team, 3.0))
        wanted = sorted((p for p, n in (needs.get(team) or {}).items() if n in rank), key=lambda p: rank[needs[team][p]])[:AI_MAX_POSITIONS]
        positions = []
        for p in wanted:
            if budget >= position_cost:
                positions.append(p)
                budget -= position_cost
        players = []
        if boards is not None and wanted:
            mine = boards[(boards["Team"] == team) & (boards["Position"].isin(wanted))].sort_values("Final Grade", ascending=False)
            for pid in mine["player_id"].astype(str).head(budget // player_cost):
                players.append(pid)
        df = _add_rows(df, team, positions, players)
        hit = (df["team"] == team) & (df["pending"].fillna(0) > 0)
        df.loc[hit, "reps"] = df.loc[hit, "reps"].fillna(0).astype(int) + 1
        df.loc[hit, "pending"] = 0
    _save(df)
