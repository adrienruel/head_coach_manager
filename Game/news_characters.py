"""
Articles sur les head coachs : une rivalité qui naît ou s'envenime (Game/rivalries.py), un coach emblématique qui arrive (Coaches/coach_legends.py), une conférence de presse marquante
(Game/pressroom.py) ; et les records en vue, battus ou manqués (Game/record_watch.py). Même contrat que Game/news_series.py : facts, prompt, template.
"""
from Coaches import coach_legends
from Game import memories
from Game.news_series import PERSONAS, SERIES, WIRE, _pick, _prompt


# ---------------------------------------------------------------- une rivalité
def rivalry_facts(save, ctx=None, previous=None):
    from Game import rivalries as V
    c = ctx or {}
    r = V.find(V.load(), c.get("a"), c.get("b"))
    if r is None:
        return None
    k = V.card(r, c["a"])
    return {"stage": k["label"], "first": {"coach": k["you"]["name"], "team": k["you"]["team"]}, "second": {"coach": k["them"]["name"], "team": k["them"]["team"]}, "since": k["since"], "head_to_head_of_the_first": k["record"],
            "what_happened": [{"when": e["when"], "what": e["text"]} for e in k["episodes"][:4]], "_cite": [k["you"]["name"].split()[-1], k["them"]["name"].split()[-1]], "_lv": k["level"]}


def rivalry_template(facts, persona):
    a, b, l = facts["first"], facts["second"], facts["what_happened"]
    la, lb = a["coach"].split()[-1], b["coach"].split()[-1]
    if facts["_lv"] >= 3:
        title, intro = f"{la} and {lb}: this is not about football anymore", f"They will shake hands, because the cameras are there. {a['coach']} ({a['team']}) and {b['coach']} ({b['team']}) have run out of polite things to say about each other."
    else:
        title, intro = f"{la} against {lb}: circle the date", f"Every league needs one of these. {a['coach']} of the {a['team']} and {b['coach']} of the {b['team']} now have a history, and neither man is good at forgetting."
    w, _, rest = facts["head_to_head_of_the_first"].partition("-")
    l2 = rest.split("-")[0]
    tally = f"Head to head: {la} {w}, {lb} {l2}." if w != "0" or l2 not in ("0", "") else "They have not met on a field yet. It will not stay that way."
    return title, "\n\n".join([intro, "How it got here:\n" + "\n".join(f"- {e['when']}. {e['what']}" for e in reversed(l)), tally + " The next one will not need much advertising."])


# ---------------------------------------------------------------- un coach emblématique arrive
def legend_facts(save, ctx=None, previous=None):
    pub = coach_legends.public((ctx or {}).get("coach_id"))
    if pub is None:
        return None
    c = coach_legends.card_of(ctx["coach_id"])
    return {"coach": f"{c['first']} {c['last']}", "nickname": pub["nickname"], "age": int(c["age"]), "scheme": c["scheme"], "former_player": bool(c["played_pro"]), "story": pub["hook"],
            "link": f"{pub['link']['kind']}: {pub['link']['name']}" if pub["link"] and pub["link"]["coach_id"] else None, "_cite": [c["last"]], "_n": int(c["age"])}


def legend_template(facts, persona):
    f, _, last = facts["coach"].partition(" ")
    name = f'{f} "{facts["nickname"]}" {last}' if facts["nickname"] else facts["coach"]
    body = [f"{name} is on the market. He is {facts['age']}, he believes in the {facts['scheme']}, and half of the league has his number.", facts["story"],
            ("He played in this league. " if facts["former_player"] else "He never played in this league, and he will tell you himself. ") + "Whoever hires him gets the whole package. There is no smaller version."]
    if facts["link"]:
        kind, _, who = facts["link"].partition(": ")
        body.append({"Old rival": f"One man will not send flowers: {who}. They have never agreed on anything.", "Mentor": f"He learned the job from {who}, who still calls him after every loss.",
                     "Former pupil": f"{who} learned the job in his meeting room. He is not the only one."}[kind])
    return _pick([f"{last} is available. Pick up the phone.", f"{facts['coach']} is looking for a team"], facts["_n"]), "\n\n".join(body)


# ---------------------------------------------------------------- un record en vue, battu ou manqué de peu
def record_facts(save, ctx=None, previous=None):
    c = dict(ctx or {})
    if not c.get("player"):
        return None
    c.pop("col", None)
    pid = c.pop("id", "")
    return {**c, "_cite": [c["player"].split()[-1]], "_id": pid, "_n": int(c.get("cur") or c.get("value") or 0)}


def chase_template(f, persona):
    last, days = f["player"].split()[-1], f"{f['left']} game" + ("" if f["left"] == 1 else "s")
    body = [f"{f['cur']:,} {f['stat']}, {days} to go, and a line in the book that suddenly looks close. {f['player']} of the {f['team']} needs {f['need']:,} more for the league record.",
            f"It belongs to {f['holder']}. At his pace, {last} would finish around {f['projection']:,}.", "He says he does not look at the numbers. His teammates say he knows them to the yard."]
    return _pick([f"{last} can see the record from here", f"{f['need']:,} more, and {last} is alone", f"The record is not safe from {last}"], f["_n"]), "\n\n".join(body)


def fallen_template(f, persona):
    last = f["player"].split()[-1]
    who, _, mark = f["holder"].partition(", ")
    own = who == f["player"]
    body = [f"{f['headline']}. The number is {f['value']:,}.", f"The old mark was already his: {mark}. He has been running alone for a while." if own else f"Until this week it belonged to {who}: {mark}. Records are only borrowed.",
            f"The {f['team']} stopped the ball and gave it to him. {last} handed it to somebody on the sideline, and asked what the next play was."]
    return _pick([f"{f['value']:,}: {last} stands alone", f"{last} rewrites the book", f"There is a new name next to the record: {last}"], f["_n"]), "\n\n".join(body)


def missed_template(f, persona):
    last = f["player"].split()[-1]
    body = [f"{f['need']:,} {f['stat']}. That is what separates {f['player']} from the league record, and there is no game left to find them.", f"He finishes at {f['cur']:,}. The record still belongs to {f['holder']}.",
            f"Somewhere in his season there is a drop, a flag or a kneel-down that was worth exactly that much. {last} probably knows which one."]
    return _pick([f"So close: {last} misses the record by {f['need']:,}", f"{last}, {f['need']:,} short"], f["_n"]), "\n\n".join(body)


SERIES.update({
    "record_chase": {"label": "Record watch", "facts": record_facts, "prompt": _prompt("Write about 170 words on this player who can break a league record in the games that are left. Say what he has, what he needs, who holds the record. Promise nothing."),
                     "template": chase_template, "min_words": 40, "max_tokens": 800, "temperature": 0.85},
    "record_fallen": {"label": "Record watch", "facts": record_facts, "prompt": _prompt("Write about 170 words on this league record that has just been broken. Name the player who held it and be kind to him."),
                      "template": fallen_template, "min_words": 40, "max_tokens": 800, "temperature": 0.85},
    "record_missed": {"label": "Record watch", "facts": record_facts, "prompt": _prompt("Write about 150 words on this player who has just missed a league record by very little, on the last day of the season."),
                      "template": missed_template, "min_words": 40, "max_tokens": 700, "temperature": 0.85},
    "rivalry": {"label": "Rivalries", "facts": rivalry_facts, "prompt": _prompt("Write about 200 words on these two head coaches who cannot stand each other. Tell how it got here from `what_happened`, in order. Take no side."),
                "template": rivalry_template, "min_words": 50, "max_tokens": 900, "temperature": 0.85},
    "coach_legend": {"label": "Coaches", "facts": legend_facts, "prompt": _prompt("Write about 160 words announcing that this coach is on the market. Use his story. Say who he is before saying what he is worth."),
                     "template": legend_template, "min_words": 40, "max_tokens": 700, "temperature": 0.85},
})
PERSONAS.update({"rivalry": [WIRE], "coach_legend": [WIRE], "record_chase": [WIRE], "record_fallen": [WIRE], "record_missed": [WIRE]})


# ---------------------------------------------------------------- un tournant dans une histoire (Game/stories.py)
def story_facts(save, ctx=None, previous=None):
    from Game.story_texts import ARCS
    c = ctx or {}
    d = c.get("story")
    if not d or not d["chapters"]:
        return None
    ch = d["chapters"][c["chapter"]]
    from Game.stories import _fill, when
    return {"player": d["name"], "position": d["position"], "team": ch["team"], "what_happened": ch["fact"], "scene": ch["text"], "his_past": " ".join(x for x in (d.get("hook"), d["past"]) if x), "the_question": _fill(ARCS[d["arc"]]["ask"], d),
            "earlier_chapters": [{"when": when(x), "what": x["fact"]} for x in d["chapters"][:c["chapter"]][-4:]], "_stage": ch["stage"], "_label": ARCS[d["arc"]]["label"], "_you": ch.get("you", ""), "_id": c.get("player_id", ""),
            "_cite": [d["name"].split()[-1]], "_n": int(ch["year"]) + len(d["name"])}


def story_template(f, persona):
    last, body = f["player"].split()[-1], [f["what_happened"] + " " + f["scene"], f["his_past"]]
    if f["earlier_chapters"]:
        body.append("What came before:\n" + "\n".join(f"- {e['when']}. {e['what']}" for e in f["earlier_chapters"]))
    body.append(f["_you"] or (f"{f['the_question']} We used to ask it every year." if f["_stage"] in ("end", "hall") else f"{f['the_question']} We are a little closer to knowing."))
    title = {"title": [f"{last} has his ring", f"One night in the life of {f['player']}"], "crown": [f"Nobody above {last}", f"{f['player']}, at the top"], "end": [f"{last}, the last page", f"{f['player']} closes the book"],
             "hall": [f"{f['player']}, for good"]}.get(f["_stage"], [f"{f['_label']}: {f['player']}", f"This is {f['player']}"])
    return _pick(title, f["_n"]), "\n\n".join(body)


SERIES["storyline"] = {"label": "Stories", "facts": story_facts, "prompt": _prompt("Write about 200 words, a portrait of this player at a turning point. Start from what has just happened, then go back to `his_past`. Quote nobody. Do not answer `the_question`."),
                       "template": story_template, "min_words": 50, "max_tokens": 900, "temperature": 0.85}
PERSONAS["storyline"] = [WIRE]


def announce_legend(save):
    """Début d'intersaison : un coach emblématique vient d'arriver sur le marché."""
    from Game import news
    s = coach_legends.seen()
    for r in s[s["year"] == int(save["year"])].itertuples():
        memories.safe(news.enqueue, save, "coach_legend", r.coach_key, ctx={"coach_id": r.coach_id})
        c = coach_legends.card_of(r.coach_id)
        save.setdefault("notices", []).append({"year": int(save["year"]), "week": 0, "text": f"{c['first']} {c['last']} is looking for a team. {c['hook']}"})
