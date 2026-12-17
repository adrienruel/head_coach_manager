"""
Scouting des prospects pendant la saison (coaches meeting du lundi) : revue de la saison universitaire, puis assignation de vos scouts.
Budget de la semaine selon le niveau de vos scouts : un POSTE entier (coûteux : tous ses prospects un peu mieux connus) ou des JOUEURS précis
(peu chers, mais chaque joueur est bien mieux connu). Les séances s'accumulent semaine après semaine (Draft/user_scouting.py) et réduisent
l'erreur de vos évaluations : tableau de draft et fiche du prospect.
"""
import os

import pandas as pd

from Draft import college_season, user_scouting
from Game.core import POSITIONS

BASE_BUDGET, BUDGET_PER_LEVEL = 6, 3          # points par semaine = 6 + 3 x niveau moyen de vos scouts (1 à 6)
POSITION_COST, PLAYER_COST = 8, 3
SCOUT_POSITIONS = [p for p in POSITIONS]
# Rapport laissé par la cellule de recrutement quand on prend une équipe (la classe de la première draft n'a sinon jamais été suivie)
INHERITED_ALL, INHERITED_NEED = 3, 3          # séances sur chaque poste (palier 2 : lettres), plus autant sur les postes en besoin (palier 3 : premières notes)
INHERITED_TOP, INHERITED_TOP_REPS = 40, 3     # séances sur les meilleurs prospects du tableau de l'équipe (palier 4 : notes affinées)


def draft_year(save):
    """Année de la draft de la classe qu'on suit : la saison en cours (ou à venir) prépare la draft de l'année suivante."""
    return int(save["year"]) + (1 if save.get("phase") in ("preseason", "season", "season_done") else 0)


def prepare(save, progress=lambda m: None):
    """Classe de prospects + saison universitaire prêtes pour la saison ; tableaux de draft calculés quand la classe vient d'être créée."""
    created = college_season.ensure_class(draft_year(save), progress)
    if created:
        user_scouting.reset()
        if save.get("team"):
            import Draft.draftboard as draftboard
            progress("Draft boards for the new class...")
            draftboard.main()
    return created


def scout_level(team):
    scouts = pd.read_csv("Teams/team_scouts.csv")
    row = scouts[scouts["Team"] == team]
    if row.empty:
        return 3.0
    values = row.iloc[0][[c for c in scouts.columns if c.endswith(("_physical", "_technical", "_mental"))]].astype(float)
    return float(values.mean())


def budget(save):
    return int(round(BASE_BUDGET + BUDGET_PER_LEVEL * scout_level(save["team"])))


def cost(positions, players):
    return POSITION_COST * len(positions) + PLAYER_COST * len(players)


def _prospects():
    return pd.read_csv(college_season.PROSPECTS_PATH, usecols=lambda c: c in ("player_id", "name", "position", "college", "production", "age"))\
        .drop_duplicates("player_id")


def _pending(save):
    mine = user_scouting.load()
    mine = mine[(mine["team"] == save["team"]) & (mine["pending"].fillna(0) > 0)]
    return (mine.loc[mine["kind"] == "position", "target"].tolist(), mine.loc[mine["kind"] == "player", "target"].tolist())


def view(save, position=None, query=None):
    if not save.get("team"):
        return {"available": False, "reason": "No team."}
    prepare(save)
    info = college_season.class_info()
    if info is None:
        return {"available": False, "reason": "No prospect class."}
    college_season.advance_to(int(save.get("week", 0)) if save.get("phase") == "season" else college_season.LAST_WEEK)
    info = college_season.class_info()
    positions, players = _pending(save)
    pos_reps, ply_reps = user_scouting.reps_for(save["team"])
    pros = _prospects().set_index("player_id")
    position = position if position in SCOUT_POSITIONS else "QB"
    board = pd.read_csv("Draft/draftboards.csv", index_col=0) if os.path.exists("Draft/draftboards.csv") else None
    mine = board[board["Team"] == save["team"]].drop_duplicates("player_id").set_index("player_id") if board is not None else None
    from Game import prospect_view                                   # palier de connaissance : lettres tant que le prospect est peu scouté
    assessed = prospect_view._assess(save, mine) if mine is not None and len(mine) else {}

    def row(r):
        pid = r["player_id"]
        f = user_scouting.factor_of(r["position"], pid, pos_reps, ply_reps)
        est = None
        k = assessed.get(pid)
        if k:
            est = {"tier": k["tier"], "known": k["known"], "letter": k["letter"], "pot_letter": k["pot_letter"],
                   "grade": k["shown"]["grade"] if k["shown"] else None, "potential": k["shown"]["potential"] if k["shown"] else None}
        return {**r, "scouted": pid in players, "player_reps": ply_reps.get(str(pid), 0), "precision": round(1.0 / f, 2), "estimate": est}

    leaders = [row(r) for r in college_season.leaders(position, 15)]
    found = []
    if query:
        q = str(query).lower()
        hit = pros[pros["name"].str.lower().str.contains(q, regex=False)].head(12).reset_index()
        found = [row({"player_id": r.player_id, "name": r.name, "position": r.position, "college": r.college, "age": int(r.age), "score": 0,
                      "games": 0, "line": {}}) for r in hit.itertuples()]
    watched = [row({"player_id": pid, "name": pros.loc[pid, "name"], "position": pros.loc[pid, "position"], "college": pros.loc[pid, "college"],
                    "age": int(pros.loc[pid, "age"]), "score": 0, "games": 0, "line": {}}) for pid in {p for p in ply_reps if p in pros.index}
               if ply_reps.get(pid, 0) > 0]
    total = budget(save)
    return {"available": True, "draft_year": info["draft_year"], "college_week": info["week"], "last_week": college_season.LAST_WEEK,
            "ranking": college_season.ranking(25), "results": college_season.results(), "position": position, "positions": SCOUT_POSITIONS,
            "leaders": leaders, "search": found, "watched": sorted(watched, key=lambda x: -x["player_reps"]),
            "budget": total, "used": cost(positions, players), "costs": {"position": POSITION_COST, "player": PLAYER_COST},
            "level": round(scout_level(save["team"]), 1), "assigned": {"positions": positions, "players": players},
            "position_reps": pos_reps}


def assign(save, positions, players):
    """Assignations de la semaine (elles remplacent les précédentes de la même semaine)."""
    if save.get("phase") not in ("season", "season_done"):
        raise ValueError("College scouting happens during the season.")
    positions, players = list(dict.fromkeys(positions or [])), [str(p) for p in dict.fromkeys(players or [])]
    if any(p not in SCOUT_POSITIONS for p in positions):
        raise ValueError("Unknown position.")
    known = set(_prospects()["player_id"].astype(str))
    if any(p not in known for p in players):
        raise ValueError("Unknown prospect.")
    if cost(positions, players) > budget(save):
        raise ValueError(f"Budget Overrun: {cost(positions, players)} Points demanded for {budget(save)} disponibles.")
    user_scouting.set_pending(save["team"], positions, players)
    import Draft.draftboard as draftboard
    draftboard.refresh_team(save["team"])
    from Game import prospect_view
    prospect_view.record_reveals(save)                    # palier 5 atteint : vous apprenez (à peu près) son caractère
    return view(save)


def ai_scouting(save):
    """Les équipes IA scoutent selon leurs besoins, et les meilleurs prospects deviennent connus de tous (notoriété)."""
    teams = [t for t in pd.read_csv("Teams/team_info.csv", sep=";")["Team"] if t != save.get("team")]
    scouts = pd.read_csv("Teams/team_scouts.csv")
    cols = [c for c in scouts.columns if c.endswith(("_physical", "_technical", "_mental"))]
    levels = dict(zip(scouts["Team"], scouts[cols].astype(float).mean(axis=1)))
    needs_df = pd.read_csv("Teams/team_needs.csv", index_col=0)
    needs = {t: {p: needs_df.loc[t, p] for p in needs_df.columns if p in POSITIONS} for t in needs_df.index}
    boards = pd.read_csv("Draft/draftboards.csv", index_col=0) if os.path.exists("Draft/draftboards.csv") else None
    user_scouting.ai_round(teams, levels, needs, boards, lambda lvl: int(round(BASE_BUDGET + BUDGET_PER_LEVEL * lvl)), POSITION_COST, PLAYER_COST)
    _mark_public()


def _mark_public():
    """Les meilleurs prospects d'après les médias sont connus de toutes les équipes."""
    from Draft import espn
    prospects = pd.read_csv(college_season.PROSPECTS_PATH)
    pot = pd.read_csv("Draft/all_prospects_potentials.csv") if os.path.exists("Draft/all_prospects_potentials.csv") else None
    user_scouting.mark_public(espn.espn_scores(prospects, pot))


def inherited_scouting(save, progress=lambda m: None):
    """
    Début de partie : chaque équipe (la vôtre comme les autres) dispose du travail de la saison passée sur la classe de la prochaine draft.
    Ne fait rien si des séances existent déjà. Retourne True si le rapport a été créé.
    """
    import Draft.draftboard as draftboard
    prepare(save, progress)
    mine = user_scouting.load()
    if ((mine["team"] != user_scouting.PUBLIC_TEAM) & (mine["reps"].fillna(0) > 0)).any():
        return False
    progress("Scouting reports left by your scouting department...")
    if not os.path.exists("Draft/draftboards.csv"):
        draftboard.main()
    boards = pd.read_csv("Draft/draftboards.csv", index_col=0)
    needs = pd.read_csv("Teams/team_needs.csv", index_col=0)
    rows = []
    for team in pd.read_csv("Teams/team_info.csv", sep=";")["Team"]:
        for p in SCOUT_POSITIONS:
            need = team in needs.index and p in needs.columns and needs.loc[team, p] in ("Heavy Need", "Need")
            rows.append((team, "position", p, INHERITED_ALL + (INHERITED_NEED if need else 0)))
        best = boards[boards["Team"] == team].drop_duplicates("player_id").nlargest(INHERITED_TOP, "Final Grade")
        rows += [(team, "player", pid, INHERITED_TOP_REPS) for pid in best["player_id"]]
    user_scouting.add_season(rows)
    _mark_public()
    draftboard.main()                                         # tableaux recalculés avec une erreur de scouting réduite
    return True


def auto_assign(save):
    """Vous n'avez rien assigné cette semaine : vos scouts choisissent comme le ferait une équipe IA (postes en besoin, puis meilleurs prospects de votre tableau)."""
    team = save.get("team")
    if not team or not os.path.exists("Teams/team_needs.csv"):
        return False
    if any(_pending(save)):
        return False
    needs_df = pd.read_csv("Teams/team_needs.csv", index_col=0)
    if team not in needs_df.index:
        return False
    needs = {p: needs_df.loc[team, p] for p in needs_df.columns if p in POSITIONS}
    rank = {"Heavy Need": 0, "Need": 1}
    wanted = sorted((p for p, n in needs.items() if n in rank), key=lambda p: rank[needs[p]])[:user_scouting.AI_MAX_POSITIONS]
    left, positions = budget(save), []
    for p in wanted:
        if left >= POSITION_COST:
            positions.append(p)
            left -= POSITION_COST
    players = []
    if os.path.exists("Draft/draftboards.csv") and wanted:
        boards = pd.read_csv("Draft/draftboards.csv", index_col=0)
        mine = boards[(boards["Team"] == team) & (boards["Position"].isin(wanted))].sort_values("Final Grade", ascending=False)
        players = [str(pid) for pid in mine["player_id"].head(left // PLAYER_COST)]
    if not positions and not players:
        return False
    user_scouting.set_pending(team, positions, players)
    return True


def week_hook(save, week):
    """Après chaque semaine NFL : les séances de la semaine deviennent définitives, les équipes IA scoutent et la saison universitaire avance."""
    prepare(save)
    if week <= college_season.LAST_WEEK:
        auto_assign(save)                                 # semaine simulée sans assignation : vos scouts choisissent à votre place
    user_scouting.commit(save.get("team"))
    college_season.advance_to(week)
    if week <= college_season.LAST_WEEK and os.path.exists("Teams/team_needs.csv"):
        ai_scouting(save)


def _hook(save, week):
    week_hook(save, week)


_hook.__name__ = "_college_week"
