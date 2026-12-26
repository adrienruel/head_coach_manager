"""
Contrôle des fichiers de la ligue : personne dans deux équipes, un contrat par joueur, effectifs et classements qui tiennent debout.
Utilisé par le robot (Tests/season_robot.py) à chaque étape ; sur la partie en cours : python -m Tests.league_audit
"""
import json
import os
import sys

import pandas as pd


def _csv(root, path):
    p = os.path.join(root, path)
    try:
        return pd.read_csv(p) if os.path.exists(p) else None
    except pd.errors.EmptyDataError:
        return None


def audit(root="."):
    """Liste de phrases, une par anomalie (vide : tout va bien)."""
    out = []
    bad = lambda ok, text: None if ok else out.append(text)      # noqa: E731
    path = os.path.join(root, "Game", "save.json")
    save = {"phase": "season"}                                                # un instantané de simulation n'a pas de sauvegarde
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            save = json.load(f)
    year, phase = int(save.get("year") or 0), save["phase"]
    rt, ct, pl = _csv(root, "Rosters/roster_table.csv"), _csv(root, "Rosters/contracts.csv"), _csv(root, "Players/all_players_ratings.csv")
    known = set(pl["player_id"])
    name = pl.drop_duplicates("player_id").set_index("player_id")["name"].to_dict()
    dup = rt[rt["player"].duplicated(keep=False)]
    bad(dup.empty, f"{dup['player'].nunique()} player(s) on two rosters: {[name.get(p, p) for p in dup['player'].unique()[:3]]}")
    bad(not pl["player_id"].duplicated().any(), f"{int(pl['player_id'].duplicated().sum())} player id(s) twice in the league file")
    ghosts = set(rt["player"]) - known
    bad(not ghosts, f"{len(ghosts)} player(s) on a roster without a ratings row: {sorted(ghosts)[:3]}")
    live = ct[~ct["Player"].astype(str).str.startswith("DEAD_")]              # les lignes DEAD_ sont de l'argent mort, sans joueur (un joueur coupé par deux clubs en a deux)
    twice = live[live.duplicated(["Player"], keep=False)]
    bad(twice.empty, f"{twice['Player'].nunique()} player(s) with two contracts: {[name.get(p, p) for p in twice['Player'].unique()[:3]]}")
    pairs, deals = set(zip(rt["team"], rt["player"])), set(zip(live["Team"], live["Player"]))
    bad(not pairs - deals, f"{len(pairs - deals)} player(s) on a roster without a contract: {[(t, name.get(p, p)) for t, p in list(pairs - deals)[:3]]}")
    orphans = [(t, name.get(p, p)) for t, p in deals - pairs]
    bad(not orphans, f"{len(orphans)} contract(s) without a player on the roster: {orphans[:3]}")
    bad((ct["Offer"] > 0).all(), "a contract pays nothing")
    if phase in ("season", "season_done"):
        bad((rt["contract"] >= 0).all(), "negative contract length")
    other = ("age", "experience", "weight", "height", "season_injuries", "converted_year")
    skills = pl.select_dtypes("number")
    for c in [c for c in skills.columns if c not in other and not c.endswith("_cum") and not c.startswith("Unnamed")]:
        if skills[c].isna().mean() < 0.02 and (skills[c].max() > 100.5 or skills[c].min() < -0.5):
            out.append(f"rating out of range: {c} from {skills[c].min():.0f} to {skills[c].max():.0f}")
    bad(pl["age"].between(18, 50).all(), f"ages from {pl['age'].min()} to {pl['age'].max()}")
    bad(not pl[["name", "position", "age", "grade"]].isna().any().any(), "a player without a name, position, age or grade")
    tc = _csv(root, "Coaches/team_coaches.csv")
    if tc is not None:
        d = tc[tc.duplicated(["Team", "Position"], keep=False)]
        bad(d.empty, f"two coaches in the same job: {d[['Team', 'Position']].drop_duplicates().values.tolist()[:3]}")
        d = tc[tc.groupby("Coach")["Team"].transform("nunique") > 1]        # deux postes dans la même équipe : un cumul voulu
        bad(d.empty, f"a coach with two teams: {d[['Coach', 'Team', 'Position']].values.tolist()[:4]}")
        if phase not in ("coach_hiring", "setup"):
            hc = tc[tc["Position"] == "HC"]["Team"].nunique()
            bad(hc == 32, f"{32 - hc} team(s) without a head coach")
    cap = _csv(root, "Rosters/draft_capital.csv")
    if cap is not None and {"Year", "Pick"} <= set(cap.columns):
        now = cap[cap["Pick"].notna()]
        d = now[now.duplicated(["Year", "Round", "Pick", "Team"], keep=False)] if len(now) else now
        bad(d.empty, f"{len(d)} draft picks held twice: {d.head(3).values.tolist()}")
    if phase in ("season", "season_done"):
        size = rt.groupby("team")["player"].size()
        bad(len(size) == 32, f"{32 - len(size)} team(s) without players")
        for f in ("season_standings.csv",):
            st = _csv(root, f"Games/{year}/{f}")
            if st is not None:
                bad(st["Wins"].sum() == st["Losses"].sum(), f"{st['Wins'].sum()} wins for {st['Losses'].sum()} losses")
                bad(st["PF"].sum() == st["PA"].sum() if "PF" in st else True, "points for and against do not match")
        stats = _csv(root, f"Games/{year}/player_stats.csv")
        if stats is not None and len(stats):
            bad(not stats.duplicated(["week", "player_id"]).any(), "a player has two stat lines in the same week")
            for a, b in (("pass_yds", "rec_yds"), ("pass_td", "rec_td"), ("pass_cmp", "rec"), ("int_thrown", "ints")):
                bad(int(stats[a].sum()) == int(stats[b].sum()), f"league totals differ: {a} {int(stats[a].sum())}, {b} {int(stats[b].sum())}")
    return out


if __name__ == "__main__":
    found = audit(sys.argv[1] if len(sys.argv) > 1 else ".")
    print("\n".join(found) or "Nothing wrong.")
    sys.exit(bool(found))
