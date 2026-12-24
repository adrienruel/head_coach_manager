"""
Articles sur les head coachs : une rivalité qui naît ou s'envenime (Game/rivalries.py), un coach emblématique qui arrive (Coaches/coach_legends.py), une conférence de presse marquante
(Game/pressroom.py). Même contrat que Game/news_series.py : facts, prompt, template.
"""
from Coaches import coach_legends
from Game import memories
from Game.news_prospects import WIRE, _pick, _prompt
from Game.news_series import PERSONAS, SERIES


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


SERIES.update({
    "rivalry": {"label": "Rivalries", "facts": rivalry_facts, "prompt": _prompt("Write about 200 words on these two head coaches who cannot stand each other. Tell how it got here from `what_happened`, in order. Take no side."),
                "template": rivalry_template, "min_words": 50, "max_tokens": 900, "temperature": 0.85},
    "coach_legend": {"label": "Coaches", "facts": legend_facts, "prompt": _prompt("Write about 160 words announcing that this coach is on the market. Use his story. Say who he is before saying what he is worth."),
                     "template": legend_template, "min_words": 40, "max_tokens": 700, "temperature": 0.85},
})
PERSONAS.update({"rivalry": [WIRE], "coach_legend": [WIRE]})


def announce_legend(save):
    """Début d'intersaison : un coach emblématique vient d'arriver sur le marché."""
    from Game import news
    s = coach_legends.seen()
    for r in s[s["year"] == int(save["year"])].itertuples():
        memories.safe(news.enqueue, save, "coach_legend", r.coach_key, ctx={"coach_id": r.coach_id})
        c = coach_legends.card_of(r.coach_id)
        save.setdefault("notices", []).append({"year": int(save["year"]), "week": 0, "text": f"{c['first']} {c['last']} is looking for a team. {c['hook']}"})
