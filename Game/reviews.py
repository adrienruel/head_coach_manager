"""
Bilans : ce que le joueur doit retenir d'une draft et d'une saison, pour comprendre ce qui a marché et ce qui a manqué.

  draft_review(save)   après la draft : valeur de votre classe contre celle des autres équipes, vos picks (« affaire » ou « trop tôt » selon le classement des
                       médias), les plus belles affaires et les plus gros paris de la draft. Les notes de VOS rookies sont celles de vos scouts, avec le même
                       niveau de connaissance que partout ailleurs (jamais la vraie note).
  season_review(save)  après la saison : résultat contre l'attente de votre propriétaire, parcours en playoffs, classements de votre équipe dans la ligue,
                       forces et faiblesses, meilleurs joueurs.

Rien ici n'écrit dans les fichiers de jeu. La draft est figée au moment où elle se termine (`snapshot_draft`), car les classements des médias
ne sont plus calculables ensuite (la classe suivante remplace les prospects).
"""
import math
import os

import pandas as pd

STEAL_RATIO, REACH_RATIO = 1.35, 0.75           # valeur du joueur selon les médias / valeur du pick : au-dessus, une affaire ; en dessous, un pari


def slot_value(n):
    """Valeur d'un rang (1 = premier pick) : décroissance régulière, 100 au premier rang, un peu plus de 1 en fin de 7e tour."""
    return 100.0 * math.exp(-(float(n) - 1.0) / 55.0)


def pick_verdict(pick, espn_rank):
    """« Steal » si les médias classaient le joueur bien plus haut que le pick, « Reach » s'ils le classaient bien plus bas, sinon « Fair »."""
    if espn_rank is None or espn_rank != espn_rank:
        return "Fair", 0.0
    ratio = slot_value(espn_rank) / slot_value(pick)
    surplus = slot_value(espn_rank) - slot_value(pick)
    return ("Steal" if ratio >= STEAL_RATIO else "Reach" if ratio <= REACH_RATIO else "Fair"), surplus


def snapshot_draft(save, picks, ages, espn_rank):
    """Fige la draft qui vient de se terminer. picks : liste de dicts (pick, round, team, player_id, name, position) ; ages : {player_id: âge} ;
    espn_rank : {player_id: rang des médias}. Retourne un dict simple à ranger dans la partie."""
    rows = []
    for p in picks:
        rank = espn_rank.get(p["player_id"])
        rows.append({"pick": int(p["pick"]), "round": int(p["round"]), "team": p["team"], "player_id": p["player_id"], "name": p["name"],
                     "position": p["position"], "age": int(ages[p["player_id"]]) if p["player_id"] in ages else None,
                     "espn_rank": int(rank) if rank is not None and rank == rank else None})
    return {"year": int(save["year"]), "team": save["team"], "picks": rows}


def class_table(picks):
    """Une ligne par équipe : nombre de picks et surplus (valeur selon les médias moins valeur des picks utilisés), classées."""
    acc = {}
    for p in picks:
        verdict, surplus = pick_verdict(p["pick"], p.get("espn_rank"))
        a = acc.setdefault(p["team"], {"team": p["team"], "picks": 0, "surplus": 0.0, "steals": 0, "reaches": 0})
        a["picks"] += 1
        a["surplus"] += surplus
        a["steals"] += verdict == "Steal"
        a["reaches"] += verdict == "Reach"
    table = sorted(acc.values(), key=lambda a: -a["surplus"])
    for i, a in enumerate(table, 1):
        a["rank"] = i
        a["surplus"] = round(a["surplus"], 1)
    return table


def class_verdict(rank, teams):
    third = max(1, teams // 3)
    if rank <= third // 2:
        return "Excellent class: your picks were worth clearly more than their slot."
    if rank <= third:
        return "Good class: you got more than you paid for."
    if rank <= teams - third:
        return "Solid, average class: no big winner or loser."
    if rank <= teams - third // 2:
        return "Below average: several picks were reaches."
    return "Weak class: you spent picks above what the media thought the players were worth."


def draft_review(save, evaluate=None):
    """Bilan de la draft de `save["draft_review"]`. evaluate(player_ids) -> {player_id: {grade, potential, letter, pot_letter, tier}} : votre évaluation."""
    snap = save.get("draft_review")
    if not snap:
        return {"available": False}
    me = save["team"]
    picks = snap["picks"]
    table = class_table(picks)
    mine = next((t for t in table if t["team"] == me), None)
    rows = []
    for p in picks:
        if p["team"] != me:
            continue
        verdict, surplus = pick_verdict(p["pick"], p.get("espn_rank"))
        rows.append({**p, "verdict": verdict, "delta": (p["pick"] - p["espn_rank"]) if p.get("espn_rank") else None})
    if evaluate and rows:
        ev = evaluate([r["player_id"] for r in rows])
        for r in rows:
            r.update(ev.get(r["player_id"], {}))
    scored = [(pick_verdict(p["pick"], p.get("espn_rank"))[1], p) for p in picks if p.get("espn_rank")]
    scored.sort(key=lambda x: -x[0])

    def pick_info(p):
        return {k: p[k] for k in ("pick", "team", "name", "position", "espn_rank")}

    out = {"available": True, "year": snap["year"], "picks": rows, "teams": len(table),
           "steals": [pick_info(p) for s, p in scored[:3] if s > 0], "reaches": [pick_info(p) for s, p in scored[::-1][:3] if s < 0],
           "table": [{k: t[k] for k in ("rank", "team", "picks", "surplus")} for t in table[:5]]}
    out["class"] = ({"rank": mine["rank"], "teams": len(table), "surplus": mine["surplus"], "steals": mine["steals"], "reaches": mine["reaches"],
                     "verdict": class_verdict(mine["rank"], len(table))} if mine else None)
    best = max(rows, key=lambda r: pick_verdict(r["pick"], r.get("espn_rank"))[1], default=None)
    out["best"] = {"name": best["name"], "pick": best["pick"], "verdict": best["verdict"]} if best and best["verdict"] == "Steal" else None
    return out


# ------------------------------------------------------------------ saison

# statistique d'équipe -> (libellé, plus haut = mieux, où chercher si c'est une faiblesse)
TEAM_STATS = {
    "pf": ("Points scored", True, "the offense: quarterback, receivers and offensive line"),
    "pa": ("Points allowed", False, "the defense as a whole, and the coordinator's plan"),
    "pass_yds": ("Passing yards", True, "the passing game: quarterback, receivers, pass protection"),
    "rush_yds": ("Rushing yards", True, "the run game: running backs and run blocking"),
    "yds_allowed": ("Yards allowed", False, "the defense: coverage and the front seven"),
    "sacks": ("Sacks", True, "the pass rush: defensive line and pressure packages"),
    "takeaways": ("Takeaways", True, "pressure and coverage that force mistakes"),
    "giveaways": ("Giveaways", False, "ball security: quarterback decisions and pass protection"),
}


def ranks(teams, team):
    """{clé: {label, value, rank, of}} pour `team` parmi les équipes de `teams` (liste de dicts du tableau d'équipes)."""
    df = pd.DataFrame(teams)
    out = {}
    if df.empty or team not in set(df["team"]):
        return out
    for key, (label, high, _) in TEAM_STATS.items():
        if key not in df.columns:
            continue
        col = df[key].astype(float)
        mine = float(df.loc[df["team"] == team, key].iloc[0])
        better = (col > mine).sum() if high else (col < mine).sum()
        out[key] = {"key": key, "label": label, "value": round(mine, 1), "rank": int(better) + 1, "of": int(len(df)), "high_is_good": high}
    return out


def strengths_weaknesses(r, n=2):
    """Les `n` meilleurs et `n` pires classements de l'équipe (dans le quart supérieur ou inférieur), avec où chercher pour les faiblesses."""
    items = sorted(r.items(), key=lambda kv: kv[1]["rank"])
    strong = [{"label": v["label"], "rank": v["rank"], "of": v["of"]} for _, v in items if v["rank"] <= max(1, v["of"] // 4)][:n]
    weak = [{"label": v["label"], "rank": v["rank"], "of": v["of"], "look": TEAM_STATS[k][2]}
            for k, v in reversed(items) if v["rank"] > v["of"] - max(1, v["of"] // 4)][:n]
    return strong, weak


def playoff_result(base, team):
    """Parcours en playoffs : « Champion », « Lost in the Super Bowl », « Lost in the conference round »... ou « Missed the playoffs »."""
    def read(name):
        path = f"{base}/{name}.csv"
        return pd.read_csv(path) if os.path.exists(path) else None

    seeding = read("playoffs_seeding")
    if seeding is None or "Team" not in seeding.columns or team not in set(seeding["Team"]):
        return "Missed the playoffs"
    sb = read("super_bowl_result")
    if sb is not None and len(sb):
        r = sb.iloc[0]
        if team in (r["Home"], r["Away"]):
            won = (r["Home_Score"] > r["Away_Score"]) == (team == r["Home"])
            return "Champion" if won else "Lost in the Super Bowl"
    for name, label in (("conference_round_results", "Lost in the conference round"), ("divisional_round_results", "Lost in the divisional round"),
                        ("wildcard_round_results", "Lost in the wild card round")):
        df = read(name)
        if df is not None and ((df["Home"] == team) | (df["Away"] == team)).any():
            return label
    return "Made the playoffs (first round bye)"


def season_review(save, league_stats=None):
    """Bilan de la saison terminée. league_stats : sortie de stats_view.league_stats(year, team) (injectable pour les tests)."""
    year, team = int(save["year"]), save["team"]
    base = f"Games/{year}"
    if not os.path.exists(f"{base}/super_bowl_result.csv") or not os.path.exists(f"{base}/season_standings.csv"):
        return {"available": False}
    st = pd.read_csv(f"{base}/season_standings.csv")
    row = st[st["Team"] == team]
    if row.empty:
        return {"available": False}
    row = row.iloc[0]
    wins, losses, ties = int(row["Wins"]), int(row["Losses"]), int(row["Ties"])
    prev = None
    prev_path = f"Games/{year - 1}/season_standings.csv"
    if os.path.exists(prev_path):
        p = pd.read_csv(prev_path)
        p = p[p["Team"] == team]
        prev = int(p.iloc[0]["Wins"]) if len(p) else None
    expected = save.get("owner_expected")
    if league_stats is None:
        from Game import stats_view
        league_stats = stats_view.league_stats(year, team)
    r = ranks(league_stats.get("teams", []), team)
    strong, weak = strengths_weaknesses(r)
    players = league_stats.get("players", {})
    best = {}
    for cat, key, label in (("Passes", "pass_yds", "Passing yards"), ("Runs", "rush_yds", "Rushing yards"), ("Receptions", "rec_yds", "Receiving yards"),
                            ("Defense", "tackles", "Tackles"), ("Defense", "sacks", "Sacks")):
        rows = [x for x in (players.get(cat) or {}).get("rows", []) if x.get("team") == team and x.get(key)]
        if rows:
            top = max(rows, key=lambda x: x[key])
            best[label] = {"player_id": top["player_id"], "name": top["name"], "position": top["position"], "value": top[key]}
    finish = playoff_result(base, team)
    return {"available": True, "year": year, "record": {"wins": wins, "losses": losses, "ties": ties}, "previous_wins": prev, "expected_wins": expected,
            "finish": finish, "verdict": _season_verdict(wins, expected, finish), "ranks": list(r.values()), "strengths": strong, "weaknesses": weak,
            "best": best}


def _season_verdict(wins, expected, finish):
    parts = []
    if expected is not None:
        diff = wins - float(expected)
        parts.append(f"{wins} wins against about {float(expected):.0f} expected: "
                     + ("ahead of expectations." if diff >= 2 else "in line with expectations." if diff > -2 else "below expectations."))
    if finish == "Champion":
        parts.append("You won the title.")
    elif finish == "Lost in the Super Bowl":
        parts.append("A run all the way to the final.")
    elif finish.startswith("Lost"):
        parts.append("The playoffs ended earlier than you wanted.")
    elif finish.startswith("Made"):
        parts.append("The first-round bye was a real asset.")
    else:
        parts.append("You missed the playoffs.")
    return " ".join(parts)


def my_evaluation(save, player_ids):
    """Votre évaluation (scouts) des joueurs demandés, masquée selon ce que vous savez d'eux (lettre, note floue ou exacte) : {player_id: {...}}."""
    from Game import rookie_reveal
    path = "Teams/team_players_evaluation.csv"
    if not os.path.exists(path):
        return {}
    ev = pd.read_csv(path)
    ev = ev[ev["Team"] == save["team"]].drop_duplicates("player_id").set_index("player_id")
    rows = []
    for pid in player_ids:
        if pid in ev.index:
            rows.append({"player_id": pid, "grade": round(float(ev.loc[pid, "Grade"]), 1), "potential": round(float(ev.loc[pid, "Potential Grade"]), 1)})
    rookie_reveal.mask_rows(save, rows, ("grade", "potential"))
    return {r["player_id"]: {k: v for k, v in r.items() if k != "player_id"} for r in rows}


def draft_review_for(save):
    return draft_review(save, evaluate=lambda ids: my_evaluation(save, ids))


def snapshot_from_session(save, ds=None):
    """Fige la draft de la partie si elle est terminée (à appeler avant que les prospects soient remplacés), sinon None."""
    from Draft import espn
    from Game import draft_api
    ds = ds or draft_api.DraftSession(save)
    if not ds.finished:
        return None
    ranks = espn.espn_ranks(draft_api._espn_scores()[0])
    prospects = ds.prospects.drop_duplicates("player_id").set_index("player_id")
    return snapshot_draft(save, ds.picks, prospects["age"].to_dict(), ranks.to_dict())


def review_draft(save):
    """Route /api/review_draft : le bilan figé s'il existe, sinon (draft finie mais pas encore clôturée) un bilan calculé à la volée."""
    snap = save.get("draft_review")
    if not snap or snap.get("year") != int(save["year"]):
        snap = snapshot_from_session(save) if save.get("phase") == "draft" else None
    if not snap:
        return {"available": False}
    return draft_review_for({**save, "draft_review": snap})
