"""
Séries d'actualités de moments forts de la saison : mi-saison, vestiaire, bilan des playoffs, cérémonie des trophées, promotion du Hall of Fame.

Même principe que Game/news_series.py : le code calcule les faits (jamais inventés), le LLM raconte, un gabarit prend le relais sans IA.
Enregistré dans SERIES / PERSONAS à l'import (voir la fin de Game/news_series.py).
"""
import os

import numpy as np
import pandas as pd

from Game.news_series import SERIES, PERSONAS, JOURNALISTS, COMMENTATORS, MARKET_WRITER, json_dump, surname_first

INSIDER = {"name": "Elena Ruiz", "role": "insider who covers locker rooms", "outlet": "The Locker Room Report",
           "style": "well-sourced and human; reads moods and tensions between the lines, never gossips beyond what the facts support"}
HISTORIAN = {"name": "Dwight Cole", "role": "veteran analyst and Hall of Fame voter", "outlet": "Canton Notebook",
             "style": "reverent but not sentimental; measures careers against their era, likes a good argument about borderline cases"}
HOST = {"name": "Antoine Reynaud", "role": "host of the season awards show", "outlet": "Honors Night",
        "style": "warm, a little theatrical, knows when to let a number speak; one dry joke per article at most"}
MIDSEASON_WRITER = JOURNALISTS[1]


def _season_ok(save):
    return bool(save.get("team")) and save.get("phase") == "season"


def _line(r):
    if r["position"] == "QB":
        return f"{int(r['pass_yds'])} passing yards, {int(r['pass_td'])} TD, {int(r['int_thrown'])} INT"
    if r["position"] in ("RB", "FB"):
        return f"{int(r['rush_yds'])} rushing yards, {int(r['rush_td'])} TD"
    if r["position"] in ("WR", "TE"):
        return f"{int(r['rec'])} catches, {int(r['rec_yds'])} yards, {int(r['rec_td'])} TD"
    return f"{int(r['tackles'])} tackles, {int(r['sacks'])} sacks, {int(r['ints'])} INT"


def _totals(year):
    from Game import stats as game_stats
    from Game.season import season_stats
    return game_stats.season_totals(season_stats(year))


def _offense_score(t):
    return 0.04 * t["pass_yds"] + 4 * t["pass_td"] + 0.1 * t["rush_yds"] + 6 * t["rush_td"] + 0.1 * t["rec_yds"] + 6 * t["rec_td"] + 0.5 * t["rec"]


# ---------------------------------------------------------------- mi-saison
def midseason_facts(save, ctx=None, previous=None):
    if not _season_ok(save) or save.get("regular_done"):
        return None
    from Game import saturday
    from Game.core import teams_info
    rec = saturday._record_table(save)
    if not rec or sum(sum(r) for r in rec.values()) < 32 * 6:
        return None
    year, mine = int(save["year"]), save["team"]
    res = pd.read_csv(f"Games/{year}/season_results.csv")
    diff = {}
    for r in res.itertuples():
        diff[r.Home] = diff.get(r.Home, 0) + r.Home_Score - r.Away_Score
        diff[r.Away] = diff.get(r.Away, 0) + r.Away_Score - r.Home_Score
    order = sorted(rec, key=lambda t: (-saturday._pct(rec[t]), -diff.get(t, 0)))
    info = teams_info().set_index("Team")["Conference"].to_dict()
    facts = {"week": int(save.get("week", 0)), "year": year,
             "best_teams": [{"team": t, "record": saturday._fmt(rec[t]), "point_diff": int(diff.get(t, 0)), "conference": info.get(t)} for t in order[:5]],
             "worst_teams": [{"team": t, "record": saturday._fmt(rec[t]), "point_diff": int(diff.get(t, 0))} for t in order[-3:]]}
    prev = f"Games/{year - 1}/season_standings.csv"
    if os.path.exists(prev):
        last = pd.read_csv(prev).set_index("Team")["Wins"].to_dict()
        pace = {t: (rec[t][0] + 0.5 * rec[t][2]) / max(1, sum(rec[t])) * 17 for t in rec}
        moves = sorted(((pace[t] - last.get(t, 8.5), t) for t in rec), reverse=True)
        facts["surprises"] = [{"team": t, "record": saturday._fmt(rec[t]), "wins_last_season": int(last.get(t, 0)), "trend": "far above last year"} for d, t in moves[:2] if d >= 3]
        facts["disappointments"] = [{"team": t, "record": saturday._fmt(rec[t]), "wins_last_season": int(last.get(t, 0)), "trend": "far below last year"} for d, t in moves[-2:] if d <= -3]
    tot = _totals(year)
    if len(tot):
        tot = tot.assign(offense=_offense_score(tot))
        leaders = {}
        for col, label in (("pass_yds", "passing yards"), ("rush_yds", "rushing yards"), ("rec_yds", "receiving yards"), ("sacks", "sacks")):
            top = tot.sort_values(col, ascending=False).head(2)
            leaders[label] = [{"name": surname_first(r.name), "team": r.team, "total": int(getattr(r, col))} for r in top.itertuples()]
        facts["league_leaders"] = leaders
        race = tot[tot["position"].isin(["QB", "RB", "WR", "TE"])].sort_values("offense", ascending=False).head(3)
        facts["mvp_race"] = [{"name": surname_first(r.name), "position": r.position, "team": r.team, "line": _line(r._asdict()), "team_record": saturday._fmt(rec.get(r.team, (0, 0, 0)))}
                             for r in race.itertuples()]
    facts["your_team"] = {"team": mine, "record": saturday._fmt(rec.get(mine, (0, 0, 0))), "league_rank": order.index(mine) + 1 if mine in order else None,
                          "point_diff": int(diff.get(mine, 0))}
    from Game import news_context as NC
    facts["earlier_coverage"] = NC.previous_coverage(save, "midseason")
    facts["_cite"] = [facts["best_teams"][0]["team"]]
    return facts


MIDSEASON_BRIEF = (
    "Write the midseason state-of-the-league column: 450 to 550 words, 5 paragraphs. First line: a title with a thesis (no hash, no quotes). "
    "Do not walk through the file in order. Pick the thesis (a dominant team, a wide-open race, a collapse, a surprise) and argue it with `best_teams`, `surprises`, `disappointments` and `mvp_race`. "
    "Use `league_leaders` for one paragraph about who is carrying the league's offense or pass rush, and compare the MVP candidates honestly (their line AND their team's record). "
    "Give the user's team (`your_team`) one full paragraph: what its record and point differential say about whether it is real. "
    "If `earlier_coverage` is present, say what has changed since your last look. End with one bold prediction for the second half, clearly labelled as a prediction.")


def midseason_prompt(facts, previous):
    from Game import news
    return "File:\n" + json_dump(news.facts_for_prompt(facts)) + "\n\n" + MIDSEASON_BRIEF


def midseason_template(facts, persona):
    best = facts["best_teams"]
    s = f"At the midpoint, the {best[0]['team']} lead the league at {best[0]['record']}, followed by the {best[1]['team']} ({best[1]['record']}) and the {best[2]['team']} ({best[2]['record']})."
    for x in facts.get("surprises") or []:
        s += f" The {x['team']} ({x['record']}) are the surprise, up from {x['wins_last_season']} wins last season."
    race = facts.get("mvp_race") or []
    if race:
        s += f" MVP watch: {race[0]['name']} ({race[0]['line']})."
    y = facts["your_team"]
    s += f" Your {y['team']} are {y['record']} (point differential {y['point_diff']:+d})."
    return f"Midseason report, week {facts['week']}", s


# ---------------------------------------------------------------- vestiaire
def locker_facts(save, ctx=None, previous=None):
    if not _season_ok(save):
        return None
    from FootballEngine import knowledge
    from Game import conduct, saturday
    from Game.season import _roster_players
    players = _roster_players(save)
    mine = players[players["team_name"] == save["team"]]
    morale = knowledge.load_morale()
    vals = [(r, morale[str(r.player_id)]) for r in mine.itertuples() if str(r.player_id) in morale]
    if len(vals) < 10:
        return None
    avg = float(np.mean([m for _, m in vals]))
    unhappy = sorted(((m, r) for r, m in vals if m < 45 and r.starter), key=lambda x: x[0])[:3]
    leaders = sorted(((m, r) for r, m in vals if r.starter), key=lambda x: -x[0])[:2]
    rec = saturday._record_table(save)
    facts = {"week": int(save.get("week", 0)), "team": save["team"], "record": saturday._fmt(rec.get(save["team"], (0, 0, 0))), "streak": saturday._streak(save),
             "team_mood": "high" if avg >= 68 else "good" if avg >= 58 else "tense" if avg >= 48 else "sour",
             "unhappy_starters": [{"name": surname_first(r.name), "position": r.position, "contract_years_left": int(r.years)} for m, r in unhappy],
             "happiest_starters": [{"name": surname_first(r.name), "position": r.position} for m, r in leaders]}
    chem = knowledge.load_team_chemistry().get(save["team"])
    if chem:
        facts["cohesion"] = "tight" if chem[0] >= 65 else "ordinary" if chem[0] >= 45 else "fragile"
        facts["captains_leadership"] = "strong" if chem[1] >= 65 else "ordinary" if chem[1] >= 45 else "weak"
    log = conduct.load_log()
    inc = log[(log["team"] == save["team"]) & (log["year"] == int(save["year"]))].tail(3)
    facts["incidents"] = [{"name": surname_first(r.name), "incident": r.incident, "games_suspended": int(r.games)} for r in inc.itertuples()]
    expiring = mine[mine["starter"] & (mine["years"] <= 1)].sort_values("grade", ascending=False).head(3)
    facts["starters_in_contract_year"] = [{"name": surname_first(r.name), "position": r.position} for r in expiring.itertuples()]
    from Game import news_context as NC
    facts["last_games"] = [{"week": g["week"], "opponent": g["opponent"], "score": f"{g['for']}-{g['against']}", "result": g["result"]} for g in NC.recent_results(save, 4)]
    facts["earlier_coverage"] = NC.previous_coverage(save, "locker_room")
    facts["_cite"] = [save["team"]]
    return facts


LOCKER_BRIEF = (
    "Write the locker-room column about this team: 350 to 450 words, 4 paragraphs. First line: a title (no hash, no quotes). "
    "Read the room from the file: `team_mood`, `cohesion`, `captains_leadership`, `unhappy_starters`, `incidents`, `starters_in_contract_year` and how the recent `last_games` feed or contradict that mood. "
    "Explain cause and effect (a losing streak souring a locker room, a tight group riding a winning run, a contract year weighing on a starter) but state it as reading between the lines: "
    "you have no quotes from anyone and must not invent any. Name the players the file names. "
    "If `earlier_coverage` is present, say what moved since the last column. End with the one thing that could swing the mood in the next three weeks.")


def locker_prompt(facts, previous):
    from Game import news
    return "File:\n" + json_dump(news.facts_for_prompt(facts)) + "\n\n" + LOCKER_BRIEF


def locker_template(facts, persona):
    s = f"Locker room check on the {facts['team']} ({facts['record']}): the mood is {facts['team_mood']}"
    if facts.get("cohesion"):
        s += f", the group looks {facts['cohesion']} with {facts['captains_leadership']} leadership from the captains"
    s += "."
    if facts["unhappy_starters"]:
        s += " Unhappy starters: " + ", ".join(f"{p['name']} ({p['position']})" for p in facts["unhappy_starters"]) + "."
    for i in facts["incidents"]:
        s += f" Incident: {i['name']}, {i['incident']}."
    return f"Inside the {facts['team']} locker room", s


# ---------------------------------------------------------------- bilan de la saison (après le Super Bowl)
def _rounds(year):
    out = []
    for label, fn in (("Wild Card", "wildcard_round_results"), ("Divisional", "divisional_round_results"), ("Conference championship", "conference_round_results"), ("Super Bowl", "super_bowl_result")):
        path = f"Games/{year}/{fn}.csv"
        if os.path.exists(path):
            out.append((label, pd.read_csv(path)))
    return out


def wrap_facts(save, ctx=None, previous=None):
    if not save.get("team"):
        return None
    year = int(save["year"])
    rounds = _rounds(year)
    if not rounds or rounds[-1][0] != "Super Bowl":
        return None
    sb = rounds[-1][1].iloc[0]
    home_won = sb["Home_Score"] > sb["Away_Score"]
    champ, runner = (sb["Home"], sb["Away"]) if home_won else (sb["Away"], sb["Home"])

    def path(team):
        steps = []
        for label, df in rounds:
            g = df[(df["Home"] == team) | (df["Away"] == team)]
            for r in g.itertuples():
                home = r.Home == team
                pf, pa = (r.Home_Score, r.Away_Score) if home else (r.Away_Score, r.Home_Score)
                steps.append({"round": label, "opponent": r.Away if home else r.Home, "score": f"{int(pf)}-{int(pa)}", "result": "W" if pf > pa else "L"})
        return steps
    standings = pd.read_csv(f"Games/{year}/season_standings.csv").set_index("Team")
    mine = save["team"]
    my_path = path(mine)
    facts = {"year": year, "champion": champ, "champion_record": f"{int(standings.loc[champ, 'Wins'])}-{int(standings.loc[champ, 'Losses'])}", "runner_up": runner,
             "super_bowl_score": f"{int(max(sb['Home_Score'], sb['Away_Score']))}-{int(min(sb['Home_Score'], sb['Away_Score']))}", "champion_road": path(champ), "runner_up_road": path(runner),
             "your_team": {"team": mine, "record": f"{int(standings.loc[mine, 'Wins'])}-{int(standings.loc[mine, 'Losses'])}", "made_playoffs": bool(my_path),
                           "playoff_road": my_path, "won_title": mine == champ}}
    from Game import news_context as NC
    facts["earlier_coverage"] = NC.previous_coverage(save, "season_wrap")
    facts["_cite"] = [champ, runner]
    return facts


WRAP_BRIEF = (
    "Write the season-ending column about how the champion won it: 450 to 550 words, 5 paragraphs. First line: a title that names the champion's identity (no hash, no quotes). "
    "Tell the title run through `champion_road`, round by round, and what the Super Bowl score says about how it ended (a rout, a close finish). Compare briefly with the runner-up's road. "
    "Then give the user's team (`your_team`) a closing paragraph that fits its season: a title, a deep run, a first-round exit or a miss; be honest, not consoling. "
    "Use no player names: the file has none. Close on what the champion now has to defend.")


def wrap_prompt(facts, previous):
    from Game import news
    return "File:\n" + json_dump(news.facts_for_prompt(facts)) + "\n\n" + WRAP_BRIEF


def wrap_template(facts, persona):
    y = facts["your_team"]
    s = f"The {facts['champion']} ({facts['champion_record']}) won the {facts['year']} Super Bowl over the {facts['runner_up']}, {facts['super_bowl_score']}."
    if y["won_title"]:
        s += " Your team is the champion."
    elif y["made_playoffs"]:
        last = y["playoff_road"][-1]
        s += (f" Your {y['team']} ({y['record']}) lost the Super Bowl." if last["round"] == "Super Bowl" else
              f" Your {y['team']} ({y['record']}) went out in the {last['round']} against the {last['opponent']} ({last['score']}).")
    else:
        s += f" Your {y['team']} ({y['record']}) missed the playoffs."
    return f"{facts['champion']}: champions of {facts['year']}", s


# ---------------------------------------------------------------- cérémonie des trophées
def awards_facts(save, ctx=None, previous=None):
    awards = (ctx or {}).get("awards")
    if not awards or not save.get("team"):
        return None
    year = int(save["year"])
    tot = _totals(year)
    by_id = tot.set_index("player_id") if len(tot) else None
    standings = pd.read_csv(f"Games/{year}/season_standings.csv").set_index("Team")
    mine = save["team"]
    winners = []
    for title, w in awards.items():
        if not isinstance(w, dict) or not (w.get("player_id") or w.get("coach_id")):
            continue
        line = w.get("line") if w.get("coach_id") else _line(by_id.loc[w["player_id"]].to_dict() | {"position": w["position"]}) if by_id is not None and w["player_id"] in by_id.index else None
        team = w["team"]
        winners.append({"award": {"Best offensive player": "Offensive Player of the Year", "Best defensive player": "Defensive Player of the Year"}.get(title, title),
                        "name": surname_first(w["name"]), "position": w["position"], "team": team,
                        "team_record": f"{int(standings.loc[team, 'Wins'])}-{int(standings.loc[team, 'Losses'])}" if team in standings.index else None,
                        "season_line": line, "is_your_player": team == mine})
    if not winners:
        return None
    from Game import hall_of_fame
    ap = hall_of_fame.teams_of_year(year)
    facts = {"year": year, "winners": winners}
    if ap:
        facts["all_pro_first_team"] = {g["position"]: [surname_first(p["name"]) for p in g["players"]] for g in ap["all_pro"] if g["position"] in ("QB", "RB", "WR", "TE", "DL", "LB", "CB", "S")}
        facts["your_all_pros"] = [{"name": surname_first(p["name"]), "position": g["position"]} for g in ap["all_pro"] for p in g["players"] if p["team"] == mine]
    sb = f"Games/{year}/super_bowl_result.csv"
    if os.path.exists(sb):
        r = pd.read_csv(sb).iloc[0]
        facts["champion"] = r["Home"] if r["Home_Score"] > r["Away_Score"] else r["Away"]
    facts["_cite"] = [winners[0]["name"].split()[-1]]
    return facts


AWARDS_BRIEF = (
    "Write the recap of the season awards ceremony as its host: 500 to 600 words. First line: a title for the evening (no hash, no quotes). "
    "Structure it as the show: a short opening that sets the season's mood, then one paragraph per award in the file (`winners`, in the given order), "
    "each with the winner's `season_line`, the team's record, and what made the choice easy or contentious (a great player on a bad team, a dominant QB on a champion). "
    "Then a paragraph on the All-Pro first team (`all_pro_first_team`): name a few, do not read the list. "
    "If `is_your_player` is true for a winner or `your_all_pros` is not empty, give the user's team its moment. Close with a line about who looks set to win next year; label it as a guess.")


def awards_prompt(facts, previous):
    from Game import news
    return "File:\n" + json_dump(news.facts_for_prompt(facts)) + "\n\n" + AWARDS_BRIEF


def awards_template(facts, persona):
    s = f"The {facts['year']} awards are in. " + " ".join(f"{w['award']}: {w['name']} ({w['position']}, {w['team']}){', ' + w['season_line'] if w.get('season_line') else ''}." for w in facts["winners"])
    if facts.get("your_all_pros"):
        s += " Your All-Pros: " + ", ".join(f"{p['name']} ({p['position']})" for p in facts["your_all_pros"]) + "."
    return f"Honors Night {facts['year']}", s


# ---------------------------------------------------------------- Hall of Fame
def hof_facts(save, ctx=None, previous=None):
    new = (ctx or {}).get("inducted")
    if not new or not save.get("team"):
        return None
    from Game import career_stats, hall_of_fame, records
    table = career_stats.season_table()
    career = records.career_table(table).set_index("player_id") if len(table) else None
    year = int(save["year"])
    mine = save["team"]
    members = []
    for m in new:
        row = {"name": surname_first(m["name"]), "position": m["position"], "first_ballot": bool(m["first_ballot"]), "ballots_needed": int(m["ballots"]), "résumé": m["summary"]}
        if career is not None and m["player_id"] in career.index:
            c = career.loc[m["player_id"]]
            row["career_line"] = _line(c.to_dict() | {"position": m["position"]})
            teams = table[table["player_id"] == m["player_id"]].sort_values("year")["team"].tolist()
            row["teams"] = list(dict.fromkeys(teams))
            row["played_for_your_team"] = mine in teams
        members.append(row)
    near = []
    try:
        cand = hall_of_fame.candidates(year + 1)
        for r in cand.sort_values("total", ascending=False).head(3).itertuples():
            near.append({"name": surname_first(r.name), "position": r.position, "ballots_so_far": int(r.ballots), "résumé": hall_of_fame.summary(
                {"allpro": r.allpro, "probowl": r.probowl, "titles": r.titles, "rings": r.rings, "seasons": r.seasons})})
    except (OSError, KeyError, ValueError):
        pass
    total = int(len(hall_of_fame.members()))
    facts = {"year": year, "class_size": len(members), "inductees": members, "waiting_for_next_year": near, "members_all_time": total,
             "note": "A player needs 5 years of retirement to be eligible, and at most 4 can be elected per year (more only for first-ballot locks)."}
    facts["_cite"] = [members[0]["name"].split()[-1]]
    return facts


HOF_BRIEF = (
    "Write the column on this year's Hall of Fame class: 500 to 600 words. First line: a title (no hash, no quotes). "
    "Open on what the class says about the era, then give each inductee in `inductees` their paragraph: what defined the career (use `résumé` and `career_line`), "
    "whether they were a `first_ballot` lock or waited (`ballots_needed`), and the teams they played for. If `played_for_your_team` is true, say so with some warmth. "
    "Then a paragraph on the near misses in `waiting_for_next_year`: who is closest and what their case lacks. Write like a voter explaining a ballot: "
    "measure each career against the standard of the position, argue one borderline call, and keep to the facts in the file. Do not invent anecdotes or quotes.")


def hof_prompt(facts, previous):
    from Game import news
    return "File:\n" + json_dump(news.facts_for_prompt(facts)) + "\n\n" + HOF_BRIEF


def hof_template(facts, persona):
    s = f"Hall of Fame class of {facts['year']}: " + "; ".join(f"{m['name']} ({m['position']}, {m['résumé']}){' - first ballot' if m['first_ballot'] else ''}" for m in facts["inductees"]) + "."
    if facts["waiting_for_next_year"]:
        s += " Next in line: " + ", ".join(f"{p['name']} ({p['position']})" for p in facts["waiting_for_next_year"]) + "."
    return f"Hall of Fame {facts['year']}: the new class", s


SERIES.update({
    "midseason": {"label": "Midseason report", "facts": midseason_facts, "prompt": midseason_prompt, "template": midseason_template, "min_words": 250, "max_tokens": 1500, "temperature": 0.85},
    "locker_room": {"label": "Locker room", "facts": locker_facts, "prompt": locker_prompt, "template": locker_template, "min_words": 200, "max_tokens": 1300, "temperature": 0.85},
    "season_wrap": {"label": "Season wrap", "facts": wrap_facts, "prompt": wrap_prompt, "template": wrap_template, "min_words": 250, "max_tokens": 1500, "temperature": 0.85},
    "awards_night": {"label": "Awards ceremony", "facts": awards_facts, "prompt": awards_prompt, "template": awards_template, "min_words": 300, "max_tokens": 1700, "temperature": 0.85},
    "hof_class": {"label": "Hall of Fame", "facts": hof_facts, "prompt": hof_prompt, "template": hof_template, "min_words": 300, "max_tokens": 1700, "temperature": 0.85},
})
PERSONAS.update({"midseason": [MIDSEASON_WRITER, JOURNALISTS[0]], "locker_room": [INSIDER], "season_wrap": JOURNALISTS, "awards_night": [HOST], "hof_class": [HISTORIAN]})
