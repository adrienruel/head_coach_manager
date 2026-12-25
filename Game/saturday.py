"""
Saturday of the game week: week recap, press conference, team meeting.

  Week recap        facts about the week (last game, record, next opponent, injuries, locker room, owner) ; read-only.
  Press conference  three questions drawn from the context (last result, key injury, next opponent, streak...). Every answer has a tone:
                    it moves team morale, the club's popularity, and a bold answer is a PROMISE settled by the game on Sunday.
  Team meeting      one speech for the week (motivate, calm, warn, praise the leaders, day off...). Its effect depends on the context
                    (a warning after a loss helps, after a big win it backfires).

The state lives in save["week_days"]["sat"] (like the other days, it restarts every week). Effects are settled when the week is simulated
(`settle`, called by season.sim_week): morale/cohesion boost for chemistry.week_update, popularity, promises kept or broken.
"""
import os

import numpy as np
import pandas as pd

from Game import day_calendar, delegation, gameweek, memories, modes, pressroom, skill_tree, tradeoffs
from Game.core import load_status, write_save

QUESTIONS_PER_PRESSER = 3
MAX_BOOST = {"morale": 4.0, "chem": 5.0}
POP_MIN, POP_MAX = 0.0, 100.0

# ----------------------------------------------------------------------------- press conference
# answer: tone, label, effects {morale, pop, promise}; promise = "win" : kept if you win on Sunday, broken otherwise
_PROMISE_WIN_POP, _PROMISE_LOSS_POP, _PROMISE_LOSS_MORALE = 1.2, -1.6, -1.0
TOPICS = {
    "last_win": {"q": "The {opp} are behind you ({score}). Are you satisfied with the performance?",
                 "a": [("confident", "We are playing our best football, and it is only the start.", {"morale": 1.0, "pop": 0.6, "opp": 1.5}),
                       ("measured", "A good result, but we have things to fix before Sunday.", {"morale": -0.4, "pop": 0.1, "owner": 0.6}),
                       ("praise", "Credit to the players. I only called the plays they executed.", {"morale": 1.0, "pop": -0.3, "owner": -0.3})]},
    "last_loss": {"q": "Defeat against the {opp} ({score}). What went wrong?",
                  "a": [("own", "That is on me. I will fix it this week.", {"morale": 0.9, "owner": -0.8}),
                        ("measured", "We had chances, we did not take them. We will review the film.", {"morale": 0.1, "pop": -0.2, "owner": 0.3}),
                        ("blame", "Some players did not do their job. It has to change.", {"morale": -1.6, "pop": 1.0, "owner": 0.8})]},
    "streak_win": {"q": "{n} wins in a row. Is this team a contender?",
                   "a": [("confident", "Yes. Nobody wants to face us right now.", {"morale": 1.0, "pop": 1.2, "opp": 1.5, "promise": "win"}),
                         ("measured", "One game at a time. The streak means nothing on Sunday.", {"pop": -0.2, "owner": 0.6}),
                         ("deflect", "Ask me in January.", {"morale": 0.4, "pop": 0.2})]},
    "streak_loss": {"q": "{n} losses in a row. Is your job in danger?",
                    "a": [("confident", "We will turn it around, starting with the {next}. I guarantee it.", {"morale": 1.2, "pop": 0.7, "opp": 1.0, "promise": "win"}),
                          ("measured", "The owner and I talk every day. I only worry about the next game.", {"morale": 0.1, "pop": -0.2, "owner": 0.6}),
                          ("deflect", "I will not answer questions about my future.", {"morale": 0.8, "pop": -0.3})]},
    "injury": {"q": "You lost {name} ({pos}) for {weeks} week(s). How do you replace him?",
               "a": [("confident", "Next man up. The group is deeper than people think.", {"morale": 0.9, "pop": 0.1, "player": -4.0}),
                     ("measured", "We will adapt the game plan and protect the rest of the roster.", {"morale": 0.1, "pop": -0.1, "owner": 0.3}),
                     ("praise", "It hurts. He was one of our leaders, and we will miss him.", {"morale": -0.5, "pop": 0.3, "player": 6.0, "opp": 0.5})]},
    "opponent_strong": {"q": "The {next} come in at {record}. Are you the underdog on Sunday?",
                        "a": [("confident", "Nobody is a favorite against us. We will beat the {next}.", {"morale": 1.3, "pop": 1.1, "opp": 1.8, "promise": "win"}),
                              ("measured", "They are good, we respect them. We have a plan.", {"morale": -0.2, "pop": -0.1, "opp": -0.8}),
                              ("deflect", "I do not care about records. I care about preparation.", {"morale": 0.6, "pop": -0.1})]},
    "opponent_weak": {"q": "The {next} ({record}) should be an easy one, right?",
                      "a": [("confident", "We will take care of business, no problem.", {"morale": 0.5, "pop": 1.1, "opp": 1.2, "promise": "win"}),
                            ("measured", "There is no such thing as an easy game in this league.", {"morale": -0.3, "pop": -0.1, "opp": -0.8, "owner": 0.2}),
                            ("deflect", "I have seen what happens to teams who say that.", {"morale": 0.4, "pop": 0.2})]},
    "expectations": {"q": "What are your expectations for this season?",
                     "a": [("confident", "We are here to win the championship.", {"morale": 0.6, "pop": 1.0, "owner": -0.8, "opp": 0.5}),
                           ("measured", "Make the playoffs, and then anything can happen.", {"morale": 0.3, "pop": -0.2, "owner": 0.3}),
                           ("deflect", "I do not make predictions.", {"morale": 0.3, "pop": -0.3, "owner": 0.7})]},
}


for _k, _d in {**TOPICS, **pressroom.SATURDAY}.items():
    _d["a"].append((tradeoffs.NEUTRAL, pressroom.NEUTRAL[_k], {}))
TOPICS.update(pressroom.SATURDAY)                       # rival, promesses, joueur en difficulté, souvenir commun (Game/pressroom.py)


def _rng(save, game):
    return np.random.default_rng(int(save["year"]) * 1000 + day_calendar.week_number(save, game) * 10 + int(save.get("team_index", 0)))


def _record_table(save):
    """{team: (w, l, t)} of the regular season so far."""
    year = save["year"]
    sched = gameweek._sched(year)
    path = f"Games/{year}/season_results.csv"
    rec = {}
    if sched is None or not os.path.exists(path):
        return rec
    res = pd.read_csv(path)
    played = sched.iloc[:len(res)].assign(hs=res["Home_Score"].values, as_=res["Away_Score"].values)
    for r in played.itertuples(index=False):
        for team, d in ((r.Home, r.hs - r.as_), (r.Away, r.as_ - r.hs)):
            w, l, t = rec.get(team, (0, 0, 0))
            rec[team] = (w + (d > 0), l + (d < 0), t + (d == 0))
    return rec


def _fmt(rec):
    w, l, t = rec
    return f"{w}-{l}" + (f"-{t}" if t else "")


def _pct(rec):
    w, l, t = rec
    n = w + l + t
    return (w + 0.5 * t) / n if n else 0.5


def _streak(save):
    """(+n wins in a row, -n losses in a row) of the user's team."""
    year, team = save["year"], save["team"]
    sched = gameweek._sched(year)
    path = f"Games/{year}/season_results.csv"
    if sched is None or not os.path.exists(path):
        return 0
    res = pd.read_csv(path)
    played = sched.iloc[:len(res)].assign(hs=res["Home_Score"].values, as_=res["Away_Score"].values)
    mine = played[(played["Home"] == team) | (played["Away"] == team)]
    n, sign = 0, 0
    for r in mine.iloc[::-1].itertuples(index=False):
        d = (r.hs - r.as_) if r.Home == team else (r.as_ - r.hs)
        s = 1 if d > 0 else -1 if d < 0 else 0
        if s == 0 or (sign and s != sign):
            break
        sign = s
        n += 1
    return sign * n


def _injured(save, limit=5):
    """Injured starters of the user's team, best first: [{player_id, name, position, weeks, grade}]."""
    from Game.season import _roster_players
    players = _roster_players(save)
    mine = players[(players["team_name"] == save["team"]) & players["starter"]]
    status = load_status()
    if not len(status) or "injured_weeks" not in status.columns:
        return []
    weeks = status.drop_duplicates("player_id").set_index("player_id")["injured_weeks"]
    out = []
    for r in mine.sort_values("grade", ascending=False).itertuples():
        w = float(weeks.get(r.player_id, 0) or 0)
        if w > 0:
            out.append({"player_id": r.player_id, "name": r.name, "position": r.position, "weeks": int(np.ceil(w)), "grade": round(float(r.grade))})
    return out[:limit]


def _context(save, game):
    review = gameweek._last_game_review(save) if int(save.get("week", 0)) > 0 or save.get("regular_done") else None
    rec = _record_table(save)
    opp = game["opponent"]
    return {"review": review, "record": rec.get(save["team"], (0, 0, 0)), "opp_record": rec.get(opp, (0, 0, 0)), "streak": _streak(save), "injured": _injured(save), "next": opp}


def _topics(save, game, ctx):
    """The three topics of the press conference: the most relevant first, always three different ones."""
    rng = _rng(save, game)
    pool = []
    rv = ctx["review"]
    s = ctx["streak"]
    if abs(s) >= 3:
        pool.append(("streak_win" if s > 0 else "streak_loss", 3.0, {"n": abs(s)}))
    if rv and rv["result"] != "T":
        pool.append(("last_win" if rv["result"] == "W" else "last_loss", 2.5 if rv["result"] == "L" else 2.0, {"opp": rv["opponent"], "score": f"{rv['for']}-{rv['against']}"}))
    if ctx["injured"]:
        i = ctx["injured"][0]
        pool.append(("injury", 2.2 + (0.5 if i["weeks"] >= 4 else 0.0), {"name": memories.nice(i["name"]), "pos": i["position"], "weeks": i["weeks"], "player_id": str(i["player_id"])}))
    played = sum(ctx["opp_record"])
    if played >= 2:
        pct = _pct(ctx["opp_record"])
        if pct >= 0.65:
            pool.append(("opponent_strong", 1.8, {"next": game["opponent"], "record": _fmt(ctx["opp_record"])}))
        elif pct <= 0.35:
            pool.append(("opponent_weak", 1.8, {"next": game["opponent"], "record": _fmt(ctx["opp_record"])}))
    pool.append(("expectations", 1.0 if rv else 3.0, {}))
    pool += memories.safe(pressroom.saturday_topics, save, game, ctx) or []
    pool = [(k, w + rng.random() * 0.6, f) for k, w, f in pool]
    pool.sort(key=lambda x: -x[1])
    seen, out = set(), []
    for k, _, f in pool:
        if k not in seen:
            seen.add(k)
            out.append((k, f))
    return out[:QUESTIONS_PER_PRESSER]


def _questions(save, game, st, ctx):
    sat = st.setdefault("sat", {})
    if "questions" not in sat:
        sat["questions"] = []
        for topic, facts in _topics(save, game, ctx):
            facts = {**facts, "next": game["opponent"]}
            ask = TOPICS[topic]["q"]
            if not isinstance(ask, str):
                ask = ask[int(_rng(save, game).integers(len(ask)))]
            by = pressroom.ask_by(topic, [q["by"] for q in sat["questions"]], save["year"], game["week"]) if pressroom.enabled(save) else ""
            sat["questions"].append({"topic": topic, "text": ask.format(**facts), "facts": facts, "by": by})
    return sat["questions"]


def _answer_view(topic, facts, log=()):
    who = str(facts.get("name") or "him").split()[-1]
    return [{"id": i, "tone": tone, "text": text.format(**facts), "promise": bool(fx.get("promise")), "hints": tradeoffs.hints(tone, fx, who, f"the {facts.get('next', 'opponent')}", tradeoffs.fresh(log, tone))}
            for i, (tone, text, fx) in enumerate(TOPICS[topic]["a"])]


# ----------------------------------------------------------------------------- team meeting
# Chaque discours gagne quelque chose et en perd une autre ; le résultat du dernier match change la donne (Game/tradeoffs.py).
# speech: label, detail, {contexte: effets} ; contexte "" = saison pas commencée ou match nul. learn : part d'apprentissage du playbook en plus ou en moins jusqu'au samedi suivant
SPEECHES = {
    "motivate": ("Motivational speech", "Fire them up. Loud meetings leave less in the notebooks.",
                 {"": {"morale": 2.0, "chem": 0.8, "learn": -0.12}, "W": {"morale": 1.8, "chem": -0.2, "learn": -0.10}, "L": {"morale": 2.6, "chem": 0.8, "learn": -0.18}}),
    "calm": ("Stay calm", "Keep everybody together, and take some of the edge off.",
             {"": {"morale": -0.6, "chem": 3.0}, "W": {"morale": -0.9, "chem": 2.2, "learn": 0.05}, "L": {"morale": -0.3, "chem": 3.0, "learn": -0.05}}),
    "warn": ("Warning", "Demand more. They will work harder, and like you less. After a win, they do not see why.",
             {"": {"morale": -1.4, "chem": 0.8, "learn": 0.35}, "W": {"morale": -2.0, "chem": -0.6, "learn": 0.50}, "L": {"morale": -1.2, "chem": 1.2, "learn": 0.35}}),
    "praise": ("Praise the leaders", "Lean on your captains. The others notice who was not named.",
               {"": {"morale": -0.5, "chem": 2.4, "captains": 4.0}, "W": {"morale": -0.6, "chem": 2.0, "captains": 5.0}, "L": {"morale": -1.2, "chem": 2.8, "captains": 4.0}}),
    "film": ("Film session", "Lights off, play after play. They learn a lot, and enjoy none of it.",
             {"": {"morale": -1.0, "chem": 0.2, "learn": 0.40}, "W": {"morale": -0.8, "chem": 0.2, "learn": 0.30}, "L": {"morale": -1.4, "chem": 0.2, "learn": 0.50}}),
    "day_off": ("Day off", "Rest: fresher bodies, fewer practice injuries, and a playbook that stays closed.",
                {"": {"morale": 2.6, "chem": 0.6, "learn": -0.30}, "W": {"morale": 2.8, "chem": 0.8, "learn": -0.30}, "L": {"morale": 2.9, "chem": 0.2, "learn": -0.25}}),
    "short": ("Keep it short", "Bus times, meeting times, good night.", {"": {}, "W": {}, "L": {}}),
}
REST_RISK_FACTOR = 0.85        # multiplier of the practice injury risk after a day off
SPEECH_WORN = 0.5              # the same speech two weeks in a row: half of the gains, all of the costs


def _speech_effect(key, review, last=None):
    """Effects of a speech after this result; `last` : last week's speech."""
    fx = dict(SPEECHES[key][2].get((review or {}).get("result") if (review or {}).get("result") in ("W", "L") else ""))
    return {k: round(v, 2) for k, v in (tradeoffs.worn(fx, SPEECH_WORN) if key == last else fx).items()}


# ----------------------------------------------------------------------------- views / actions
def _check(save):
    if save.get("phase") != "season":
        raise ValueError("Saturday happens during the season.")
    game = gameweek.upcoming_game(save)
    if not game:
        raise ValueError("No games this week.")
    return game


def view(save):
    from Game import week_days
    if save.get("phase") != "season":
        return {"available": False, "reason": "Saturday happens during the season."}
    game = gameweek.upcoming_game(save)
    if not game:
        return {"available": True, "bye": True}
    st = week_days._state(save, game)
    ctx = _context(save, game)
    sat = st.setdefault("sat", {})
    questions = _questions(save, game, st, ctx)
    answered = sat.get("answers", {})
    chem = None
    from Game import chemistry
    try:
        row = chemistry.load()
        row = row[row["Team"] == save["team"]]
        if len(row):
            chem = {"value": float(row.iloc[0]["chemistry"]), "label": chemistry.label(float(row.iloc[0]["chemistry"])), "morale": float(row.iloc[0]["morale"])}
    except Exception:  # noqa: BLE001
        chem = None
    fin = save.get("finance") or {}
    rv = ctx["review"]
    allrec = _record_table(save)
    ranking = sorted(allrec, key=lambda t: -_pct(allrec[t]))
    recap = {"review": {k: rv.get(k) for k in ("week", "opponent", "at_home", "for", "against", "result", "game_id")} if rv else None,
             "record": _fmt(ctx["record"]), "rank": ranking.index(save["team"]) + 1 if save["team"] in ranking else None, "teams": len(ranking),
             "streak": ctx["streak"], "next": {"opponent": game["opponent"], "at_home": game["at_home"], "record": _fmt(ctx["opp_record"]) if sum(ctx["opp_record"]) else None},
             "injured": ctx["injured"], "locker": chem, "popularity": round(float(fin.get("popularity", 50))),
             "owner": {"patience": round(float(save.get("patience", 60))), "expected_wins": save.get("owner_expected")}, "clippings": (save.get("press_log") or [])[-3:][::-1]}
    press = {"questions": [{"index": i, **q, "speaker": pressroom.journalist(q.get("by"))["name"], "outlet": pressroom.journalist(q.get("by"))["outlet"], "mood": pressroom.mood(save, q["by"]) if q.get("by") else "", "answers": _answer_view(q["topic"], q["facts"], save.get("press_log")), "chosen": answered.get(str(i))} for i, q in enumerate(questions)],
             "done": len(answered) >= len(questions)}
    speech = sat.get("speech")
    said = sat.get("before") if speech else save.get("last_speech")
    meeting = {"options": [{"id": k, "label": v[0], "detail": v[1], "again": k == said and k != "short", "effect": _speech_effect(k, rv, said), "hints": tradeoffs.hints(tradeoffs.NEUTRAL if k == "short" else "", _speech_effect(k, rv, said))} for k, v in SPEECHES.items()], "chosen": speech}
    if not chemistry.on():                                                          # sans moral, un discours ne change plus rien
        meeting = None
    return {"available": True, "bye": False, "game": game, "recap": recap, "press": press, "meeting": meeting, "can_act": modes.runs_week(save) and not delegation.is_delegated(save, "media")}


def answer(save, index, choice):
    """Answer question `index` of the press conference with answer `choice` (once per question)."""
    from Game import week_days
    if not modes.runs_week(save):
        raise ValueError("Only the person running the week answers the press.")
    game = _check(save)
    st = week_days._state(save, game)
    ctx = _context(save, game)
    questions = _questions(save, game, st, ctx)
    sat = st["sat"]
    if not 0 <= int(index) < len(questions):
        raise ValueError("Unknown question.")
    q = questions[int(index)]
    options = TOPICS[q["topic"]]["a"]
    if not 0 <= int(choice) < len(options):
        raise ValueError("Unknown answer.")
    ans = sat.setdefault("answers", {})
    if str(int(index)) in ans:
        raise ValueError("Already answered.")
    ans[str(int(index))] = int(choice)
    tone, text, fx = options[int(choice)]
    quote = text.format(**q["facts"])
    week = day_calendar.week_number(save, game)
    share = tradeoffs.fresh(save.get("press_log"), tone)
    sat.setdefault("shares", {})[str(int(index))] = share               # le même ton, encore : il rapporte moins
    memories.safe(pressroom.saturday_said, save, q, tone, skill_tree.press_fx(save, tradeoffs.worn(fx, share)), quote, week, game["opponent"])
    log = save.setdefault("press_log", [])
    log.append({"year": save["year"], "week": week, "when": day_calendar.week_text(save, week), "question": q["text"], "quote": quote, "tone": tone, "index": int(index), "by": pressroom.journalist(q.get("by"))["name"]})
    del log[:-20]
    from Game import news
    if tone != tradeoffs.NEUTRAL:
        news.on_press(save, log[-1])                         # the quote reaches the news feed (template, no LLM)
    write_save(save)
    return view(save)


def give_speech(save, speech):
    from Game import week_days
    if not modes.runs_week(save):
        raise ValueError("Only the person running the week gives the team meeting.")
    game = _check(save)
    if speech not in SPEECHES:
        raise ValueError("Unknown speech.")
    st = week_days._state(save, game)
    if st.setdefault("sat", {}).get("speech"):
        raise ValueError("The team meeting is over.")
    st["sat"]["speech"], st["sat"]["before"] = speech, save.get("last_speech")
    save["last_speech"] = speech
    rv = _context(save, game)["review"]
    st["sat"]["context_result"] = rv["result"] if rv else None          # the speech reacts to last week's result
    write_save(save)
    return view(save)


def rest_factor(save):
    """Multiplier of the practice injury risk (day off at the team meeting)."""
    return REST_RISK_FACTOR if ((save.get("week_days") or {}).get("sat") or {}).get("speech") == "day_off" else 1.0


def settle(save, rows):
    """
    After the week's games (called by season.sim_week before the week state is erased): applies the press conference and the team meeting.
    Returns the boost {morale, chem} to pass to chemistry.week_update (None if nothing was done). Popularity moves here.
    """
    save.pop("learn_factor", None)
    sat = (save.get("week_days") or {}).get("sat")
    if not sat or not save.get("team"):
        return None
    morale = chem = pop = 0.0
    notes = []
    review = None
    for r in rows.itertuples(index=False):
        if save["team"] in (r.Home, r.Away):
            d = (r.Home_Score - r.Away_Score) * (1 if r.Home == save["team"] else -1)
            review = {"result": "W" if d > 0 else "L" if d < 0 else "T"}
    # the meeting was held BEFORE the game: its context is last week's result
    last = sat.get("context_result")
    questions = sat.get("questions", [])
    for i, c in (sat.get("answers") or {}).items():
        if int(i) >= len(questions):
            continue
        q = questions[int(i)]
        tone, text, fx = TOPICS[q["topic"]]["a"][int(c)]
        fx = skill_tree.press_fx(save, tradeoffs.worn(fx, float((sat.get("shares") or {}).get(str(i), 1.0))))
        morale += fx.get("morale", 0.0)
        pop += tradeoffs.POP_SCALE * (pressroom.echo(save, q["by"], fx.get("pop", 0.0)) if q.get("by") else fx.get("pop", 0.0))
        if fx.get("promise") == "win" and review:
            if review["result"] == "W":
                pop += _PROMISE_WIN_POP
                notes.append("Promise kept: your press conference words held up on the field.")
            elif review["result"] == "L":
                pop += _PROMISE_LOSS_POP
                morale += _PROMISE_LOSS_MORALE
                notes.append("Promise broken: the press quotes you after the loss, and the locker room felt it.")
    speech = sat.get("speech")
    if speech in SPEECHES:
        eff = _speech_effect(speech, {"result": last} if last else None, sat.get("before"))
        morale += eff.get("morale", 0.0)
        chem += eff.get("chem", 0.0)
        if eff.get("learn"):
            save["learn_factor"] = 1.0 + eff["learn"]                       # jusqu'au samedi suivant (Game/playbook_learning.py)
        if eff.get("captains"):
            from Game import chemistry, moments
            memories.safe(moments.apply, save, {"players": {p: eff["captains"] for p in chemistry.current_captains(save)}})
    if pop:
        fin = save.setdefault("finance", {})
        fin["popularity"] = float(np.clip(float(fin.get("popularity", 50)) + pop, POP_MIN, POP_MAX))
    for text in notes:
        save.setdefault("notices", []).append({"year": save["year"], "week": int(save.get("week", 0)) + 1, "text": text})
    if not (morale or chem):
        return None
    return {"morale": float(np.clip(morale, -MAX_BOOST["morale"], MAX_BOOST["morale"])), "chem": float(np.clip(chem, -MAX_BOOST["chem"], MAX_BOOST["chem"]))}
