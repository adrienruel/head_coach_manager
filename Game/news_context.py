"""
Contexte riche pour les articles de saison (bilan de la semaine, course aux playoffs) : de quoi raconter une histoire plutôt que lire un score.

Tout vient de fichiers du jeu, rien n'est inventé : acteurs du match (statistiques individuelles de la semaine), tendance récente, leaders de saison, prochain adversaire,
fil narratif (les articles précédents sur l'équipe) et « angles » détectés par le code (série, revanche, hécatombe de blessures, match décidé par les turnovers...).
Le LLM choisit parmi les angles ; sans LLM, le gabarit reprend les deux premiers.
"""
import os

import pandas as pd

TOP = 2                                                    # acteurs retenus par catégorie et par équipe


def _surname_first(name):
    from Game.news_series import surname_first
    return surname_first(name)


def _num(v):
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return 0


def performers(year, game_id, team, opponent, reputations=True):
    """Acteurs du match : {team: [{name, position, line}]} (passeur, coureur, receveur, défenseur marquant), lignes lisibles construites sur les statistiques."""
    path = f"Games/{year}/GameLogs/{game_id}_player_stats.csv"
    if not os.path.exists(path):
        return {}
    df = pd.read_csv(path)
    from Game import personas
    reputations = reputations and personas.enabled()
    known = personas.load() if reputations else {}
    note = lambda pid: personas.press_note(pid, known) if reputations else {}      # surnom et réputation, quand il en a      # noqa: E731
    out = {}
    for t in (team, opponent):
        g = df[df["team"] == t]
        rows = []
        qb = g[g["pass_att"] > 0].sort_values("pass_yds", ascending=False).head(1)
        for r in qb.itertuples():
            line = f"{_num(r.pass_cmp)}/{_num(r.pass_att)}, {_num(r.pass_yds)} yds, {_num(r.pass_td)} TD, {_num(r.int_thrown)} INT"
            rows.append({"name": _surname_first(r.name), "position": r.position, **note(r.player_id), "line": line})
        for r in g[g["rush_att"] >= 5].sort_values("rush_yds", ascending=False).head(1).itertuples():
            rows.append({"name": _surname_first(r.name), "position": r.position, **note(r.player_id), "line": f"{_num(r.rush_att)} carries, {_num(r.rush_yds)} yds, {_num(r.rush_td)} TD"})
        for r in g[g["rec"] >= 3].sort_values("rec_yds", ascending=False).head(TOP).itertuples():
            rows.append({"name": _surname_first(r.name), "position": r.position, **note(r.player_id), "line": f"{_num(r.rec)} catches, {_num(r.rec_yds)} yds, {_num(r.rec_td)} TD"})
        d = g.assign(_impact=g["sacks"] * 3 + g["ints"] * 4 + g["tackles"] * 0.3 + g["tfl"]).sort_values("_impact", ascending=False)
        for r in d[d["_impact"] >= 3].head(TOP).itertuples():
            parts = [f"{_num(r.tackles)} tackles"] + ([f"{_num(r.sacks)} sacks"] if r.sacks else []) + ([f"{_num(r.ints)} INT"] if r.ints else [])
            rows.append({"name": _surname_first(r.name), "position": r.position, **note(r.player_id), "line": ", ".join(parts)})
        out[t] = rows
    return out


def recent_results(save, n=5):
    """Derniers matchs de l'équipe : [{week, opponent, at_home, for, against, result}], du plus ancien au plus récent."""
    year, team = save["year"], save["team"]
    path = f"Games/{year}/season_results.csv"
    sched_path = f"Games/{year}/schedule.csv"
    if not (os.path.exists(path) and os.path.exists(sched_path)):
        return []
    sched = pd.read_csv(sched_path).sort_values(["Week", "GameId"]).reset_index(drop=True)
    res = pd.read_csv(path)
    played = sched.iloc[:len(res)].assign(hs=res["Home_Score"].values, as_=res["Away_Score"].values)
    mine = played[(played["Home"] == team) | (played["Away"] == team)].tail(n)
    out = []
    for r in mine.itertuples(index=False):
        home = r.Home == team
        pf, pa = int(r.hs if home else r.as_), int(r.as_ if home else r.hs)
        out.append({"week": int(r.Week), "opponent": r.Away if home else r.Home, "at_home": bool(home), "for": pf, "against": pa, "result": "W" if pf > pa else "L" if pf < pa else "T"})
    return out


def season_leaders(year, team):
    """Leaders de l'équipe sur la saison : passes, course, réception, sacks."""
    from Game import stats as game_stats
    df = game_stats.load_season(year)
    if df is None or not len(df):
        return {}
    g = df[df["team"] == team]
    if not len(g):
        return {}
    tot = g.groupby(["player_id", "name", "position"], as_index=False).sum(numeric_only=True)
    out = {}

    def top(col, label, fmt):
        r = tot.sort_values(col, ascending=False).head(1)
        if len(r) and float(r.iloc[0][col]) > 0:
            out[label] = {"name": _surname_first(r.iloc[0]["name"]), "position": r.iloc[0]["position"], "line": fmt(r.iloc[0])}
    top("pass_yds", "passing", lambda r: f"{_num(r.pass_yds)} yds, {_num(r.pass_td)} TD, {_num(r.int_thrown)} INT")
    top("rush_yds", "rushing", lambda r: f"{_num(r.rush_yds)} yds, {_num(r.rush_td)} TD")
    top("rec_yds", "receiving", lambda r: f"{_num(r.rec)} catches, {_num(r.rec_yds)} yds, {_num(r.rec_td)} TD")
    top("sacks", "pass rush", lambda r: f"{_num(r.sacks)} sacks")
    return out


def next_opponent(save, rec):
    from Game import gameweek, saturday
    g = gameweek.next_game(save)
    if not g:
        return {"bye_or_over": True}
    opp = g["opponent"]
    return {"team": opp, "at_home": bool(g.get("at_home", g.get("home", True))), "record": saturday._fmt(rec.get(opp, (0, 0, 0))), "week": int(g.get("week", 0))}


def previous_coverage(save, series, n=3):
    """Fil narratif : titres et premières lignes des derniers articles de la série pour cette saison (le LLM prolonge au lieu de se répéter)."""
    arts = [a for a in (save.get("news") or {}).get("articles", []) if a.get("series") == series and a.get("year") == save["year"]][-n:]
    return [{"week": a.get("week"), "title": a.get("title"), "opening": (a.get("body") or "").split("\n")[0][:240]} for a in arts]


def last_press_quote(save):
    """La dernière réponse du joueur en conférence de presse : une vraie citation que les journalistes peuvent reprendre."""
    for a in reversed((save.get("news") or {}).get("feed", [])):
        if a.get("series") == "press" and a.get("year") == save["year"]:
            return a.get("body")
    return None


def angles(review, recent, streak, injured, rec_table, team, next_opp):
    """Angles d'histoire détectés, du plus fort au plus faible : [{angle, why}]. Chaque `why` est un fait vérifié par le code."""
    out = []
    pf, pa = review["for"], review["against"]
    margin = pf - pa
    if abs(streak) >= 3:
        out.append({"angle": "streak", "why": f"{abs(streak)} {'wins' if streak > 0 else 'losses'} in a row"})
    if len(recent) >= 2 and recent[-1]["result"] != recent[-2]["result"] and recent[-1]["result"] != "T":
        out.append({"angle": "bounce_back" if recent[-1]["result"] == "W" else "stumble",
                    "why": f"{'first win after a loss' if recent[-1]['result'] == 'W' else 'first loss after a win'} (vs {recent[-2]['opponent']} the week before)"})
    if abs(margin) >= 17:
        out.append({"angle": "blowout", "why": f"decided by {abs(margin)} points"})
    elif 0 < abs(margin) <= 3:
        out.append({"angle": "nail_biter", "why": f"decided by {abs(margin)} point(s)"})
    if pa == 0 or pf == 0:
        out.append({"angle": "shutout", "why": "one side was blanked"})
    if review.get("prime_time"):
        out.append({"angle": "prime_time", "why": f"played in prime time, on {review['prime_time']}"})
    d = review.get("detail") or {}
    to = (d.get("teams") or {}) if isinstance(d, dict) else {}
    if to:
        mine, theirs = to.get(team) or {}, to.get(review["opponent"]) or {}
        if mine.get("turnovers", 0) - theirs.get("turnovers", 0) >= 2:
            out.append({"angle": "turnovers_hurt", "why": f"{mine['turnovers']} turnovers against {theirs.get('turnovers', 0)}"})
        elif theirs.get("turnovers", 0) - mine.get("turnovers", 0) >= 2:
            out.append({"angle": "turnovers_won", "why": f"won the turnover battle {theirs['turnovers']}-{mine.get('turnovers', 0)}"})
        if mine.get("sacks_taken", 0) >= 4:
            out.append({"angle": "pass_protection", "why": f"{mine['sacks_taken']} sacks allowed"})
        if mine.get("rush_yards", 0) >= 150:
            out.append({"angle": "ground_game", "why": f"{mine['rush_yards']} rushing yards"})
    opp_pct = _pct(rec_table.get(review["opponent"], (0, 0, 0)))
    my_pct = _pct(rec_table.get(team, (0, 0, 0)))
    if review["result"] == "W" and opp_pct - my_pct >= 0.25 and sum(rec_table.get(review["opponent"], (0, 0, 0))) >= 4:
        out.append({"angle": "statement_win", "why": f"beat the {review['opponent']}, who came in with a much better record"})
    if review["result"] == "L" and my_pct - opp_pct >= 0.25 and sum(rec_table.get(review["opponent"], (0, 0, 0))) >= 4:
        out.append({"angle": "bad_loss", "why": f"lost to the {review['opponent']}, who came in with a clearly weaker record"})
    if injured:
        i = injured[0]
        out.append({"angle": "injury", "why": f"{i['name']} ({i['position']}) out {i['weeks']} week(s)"})
    if next_opp and not next_opp.get("bye_or_over"):
        out.append({"angle": "next_test", "why": f"next up: the {next_opp['team']} ({next_opp['record']})"})
    return out


def _pct(rec):
    w, l, t = rec
    n = w + l + t
    return (w + 0.5 * t) / n if n else 0.5
