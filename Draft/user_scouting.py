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


NEED_WEIGHT = {"Heavy Need": 1.8, "Need": 1.4}      # poids d'un poste dans le choix du poste à scouter (un poste sans besoin vaut 0,8 : il passe dès que les besoins ont eu leur part)
OTHER_WEIGHT = 0.9
PLAN_DECAY = 0.65                                    # intérêt restant d'un poste après chaque séance (la rotation est plus rapide que le gain de connaissance)
NEED_BOOST = {"Heavy Need": 1.25, "Need": 1.12}      # un prospect d'un poste en besoin vaut un peu plus à scouter
BOARD_DEPTH = 150                                    # prospects du tableau de l'équipe regardés pour choisir les joueurs


def plan_week(team, budget, needs, board, pos_reps, ply_reps, position_cost, player_cost, week_key=""):
    """
    Séances de la semaine d'une équipe qui scoute avec bon sens (équipes IA, et vos scouts quand vous n'assignez rien) : (postes, joueurs).
    Les postes en besoin passent d'abord, mais chaque séance réduit l'intérêt du suivant (un poste déjà bien connu cède sa place) ; les joueurs sont les
    meilleurs du tableau de l'équipe, pondérés par ce qu'on ignore encore d'eux (séances déjà faites, notoriété) : on tourne sur la classe au lieu de
    scouter en boucle les mêmes joueurs.
    needs : {poste: besoin} ; board : DataFrame (Position, Final Grade, player_id) de l'équipe ; pos_reps / ply_reps : voir reps_for.
    """
    import zlib
    positions_all = sorted(set(needs) | (set(board["Position"]) if board is not None and len(board) else set()))
    score = {p: NEED_WEIGHT.get(needs.get(p), 0.4 if p in ("K", "P") else OTHER_WEIGHT) * PLAN_DECAY ** pos_reps.get(p, 0) for p in positions_all}
    positions = []
    for p in sorted(score, key=lambda x: -score[x])[:AI_MAX_POSITIONS]:
        if budget >= position_cost:
            positions.append(p)
            budget -= position_cost
    players = []
    if board is not None and len(board) and budget >= player_cost:
        top = board.sort_values("Final Grade", ascending=False).drop_duplicates("player_id").head(BOARD_DEPTH)
        reps_after = dict(pos_reps)
        for p in positions:
            reps_after[p] = reps_after.get(p, 0) + 1                       # les postes scoutés cette semaine éclairent déjà leurs prospects
        value = []
        for grade, pos, pid in zip(top["Final Grade"], top["Position"], top["player_id"]):
            noise = 1.0 + 0.04 * ((zlib.crc32(f"{team}|{pid}|{week_key}".encode()) % 1000) / 1000.0 - 0.5)
            value.append((float(grade) * NEED_BOOST.get(needs.get(pos), 1.0) * factor_of(pos, pid, reps_after, ply_reps) * noise, str(pid)))
        players = [pid for _, pid in sorted(value, reverse=True)[:budget // player_cost]]
    return positions, players


def ai_round(teams, levels, needs, boards, budget_of, position_cost, player_cost, week_key=""):
    """
    Séances de scouting hebdomadaires des équipes IA, selon leurs besoins : les postes en plus grand besoin d'abord (au plus AI_MAX_POSITIONS),
    puis les meilleurs prospects de ces postes d'après leur propre tableau. Les séances sont définitives tout de suite.
    teams : liste ; needs : {équipe: {poste: besoin}} ; boards : DataFrame du tableau de draft (Team, Position, Final Grade, player_id) ou None.
    """
    rows = [[t, k, x, int(r) if r == r else 0, int(p) if p == p else 0] for t, k, x, r, p in load()[COLUMNS].itertuples(index=False, name=None)]
    of_team = {}
    for row in rows:
        of_team.setdefault(row[0], []).append(row)
    public = {"pub:" + str(r[2]): r[3] for r in of_team.get(PUBLIC_TEAM, [])}
    by_team = dict(tuple(boards.groupby("Team"))) if boards is not None else {}
    for team in teams:
        budget = budget_of(levels.get(team, 3.0))
        mine = of_team.setdefault(team, [])
        pos_reps = {r[2]: r[3] + r[4] for r in mine if r[1] == "position"}                    # voir reps_for
        ply_reps = {**{r[2]: r[3] + r[4] for r in mine if r[1] == "player"}, **public}
        board = by_team.get(team, boards.iloc[:0]) if boards is not None else None
        positions, players = plan_week(team, budget, needs.get(team) or {}, board, pos_reps, ply_reps, position_cost, player_cost, week_key)
        known = {(r[1], r[2]): r for r in mine}
        for target in [("position", t) for t in positions] + [("player", str(t)) for t in players]:
            if target in known:
                known[target][4] = 1
            else:
                row = known[target] = [team, *target, 0, 1]
                rows.append(row)
                mine.append(row)
        for r in mine:
            if r[4] > 0:                                                                       # la séance est faite tout de suite
                r[3], r[4] = r[3] + 1, 0
    _save(pd.DataFrame([r for r in rows if r[3] > 0 or r[4] > 0], columns=COLUMNS))
