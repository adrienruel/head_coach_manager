"""
Articles sur les prospects que la presse suit (Game/hype.py) et sur le Hall of Fame de la franchise (Game/franchise_hof.py). Même contrat que Game/news_series.py : facts, prompt, template.
"""
from Game import hype, memories
from Game.news_series import JOURNALISTS, PERSONAS, SERIES, _ordinal, _story, json_dump

WIRE = {"name": "Dana Whitlock", "role": "columnist", "outlet": "Sunday Ledger", "style": "dry and warm at once, remembers everything that was written, admits it when the press was wrong"}


def _who(r):
    out = {"player": memories.nice(r["name"]), "position": r["position"], "college": r["college"], "consensus_rank": int(r["rank"])}
    s = _story(r["player_id"])
    if s.get("surnom"):
        out["nickname"] = s["surnom"]
    if s.get("histoire"):
        out["story"] = s["histoire"]
    return out


def _named(e):
    f, _, rest = e["player"].partition(" ")
    return f'{f} "{e["nickname"]}" {rest}' if e.get("nickname") else e["player"]


def _last(e):
    return e["player"].split()[-1]


def _prompt(brief):
    def make(facts, previous):
        from Game import news
        return "File:\n" + json_dump(news.facts_for_prompt(facts)) + "\n\n" + brief + " First line: a title (no hash, no quotes). Invent no quote, no statistic, no fact that is not in the file."
    return make


def _pick(options, k):
    return options[k % len(options)]


# ---------------------------------------------------------------- la cuvée
def class_facts(save, ctx=None, previous=None):
    d = hype.board(save)
    if len(d) < 3:
        return None
    rows = [{**_who(r), "what_people_say": r["claim"]} for r in d]
    return {"draft_year": int(d[0]["draft_year"]), "prospects": rows, "_cite": [_last(r) for r in rows[:4]]}


def class_template(facts, persona):
    p, y = facts["prospects"], facts["draft_year"]
    title = _pick([f"The class of {y}: eight names to learn now", f"{y}: who will they be fighting over?", f"Before anyone plays a down, the class of {y}"], y)
    top = p[0]
    body = [f"It starts with {_named(top)}, {top['position']} from {top['college']}. The talk is of {top['what_people_say']}, and he has not played a game this season yet."]
    for e in p[1:]:
        tail = f" {e['story']}" if e.get("story") else ""
        body.append(f"{_named(e)} ({e['position']}, {e['college']}) is {_ordinal(e['consensus_rank'])} on the consensus board.{tail}")
    return title, body[0] + "\n\n" + "\n\n".join(body[1:]) + "\n\nHalf of these names will be wrong by the time it matters. We will keep the list and come back to it."


# ---------------------------------------------------------------- le phénomène
def phenomenon_facts(save, ctx=None, previous=None):
    r = hype.next_profile(save)
    if r is None:
        return None
    from Game import news_series as NS
    e = {**_who(r), "what_people_say": r["claim"], "draft_year": int(r["draft_year"])}
    d = NS.prospect_facts(save, top=60)
    row = next((x for x in (d or {}).get("prospects", []) if x["nom"].split()[-1] == e["player"].split()[-1] and x["poste"] == r["position"]), None)
    if row:
        e.update({k: v for k, v in (("strengths", row["points_forts"]), ("doubts", row["reserves"]), ("production", row.get("statistiques")), ("injuries", row["blessures"]), ("incidents", row["incidents"])) if v})
    move = float(r["hype"]) - float(hype.load(r["draft_year"]).set_index("player_id").loc[r["player_id"], "peak"])
    e["buzz"] = "deafening" if r["hype"] >= 85 else "loud" if r["hype"] >= hype.HOT else "cooling down" if move < -6 else "growing"
    return {**e, "_cite": [_last(e)], "_n": int(r["rank"]) + int(r["draft_year"])}


def _as_text(v):
    return ", ".join(map(str, v)) if isinstance(v, (list, tuple)) else str(v)


def phenomenon_template(facts, persona):
    n, last, k = _named(facts), _last(facts), facts["_n"]
    title = _pick([f"{last}, week after week", f"Everybody wants to see {facts['player']}", f"{facts['player']}: the noise and the player"], k)
    out = [_pick([f"There are scouts in the stands at {facts['college']} every Saturday, and they are not there for the band. They come for {n}, {facts['position']}.",
                  f"Ask around the league about {n} and the conversation gets longer. The {facts['college']} {facts['position']} sits {_ordinal(facts['consensus_rank'])} on the consensus board, and the buzz is {facts['buzz']}."], k)]
    if facts.get("story"):
        out.append(facts["story"])
    lines = []
    if facts.get("strengths"):
        lines.append(f"What the reports like: {_as_text(facts['strengths'])}.")
    if facts.get("doubts"):
        lines.append(f"What they worry about: {_as_text(facts['doubts'])}.")
    if facts.get("incidents"):
        lines.append(f"There is also a file nobody skips: {_as_text(facts['incidents'])}.")
    if lines:
        out.append(" ".join(lines))
    out.append(f"The promise people make about him is simple: {facts['what_people_say']}. We are writing it down.")
    return title, "\n\n".join(out)


# ---------------------------------------------------------------- le duel
def duel_facts(save, ctx=None, previous=None):
    got = hype.duel(save)
    if not got:
        return None
    a, b, why = got
    A, B = _who(a), _who(b)
    return {"why": why, "first": {**A, "what_people_say": a["claim"]}, "second": {**B, "what_people_say": b["claim"]}, "ahead_on_the_consensus": (A if a["rank"] <= b["rank"] else B)["player"], "_cite": [_last(A), _last(B)], "_n": int(a["rank"]) + int(b["rank"])}


def duel_template(facts, persona):
    a, b = facts["first"], facts["second"]
    title = _pick([f"{_last(a)} or {_last(b)}?", f"{_last(a)} against {_last(b)}: pick a side", f"Two names, one argument"], facts["_n"])
    intro = {"rivals": f"{_named(a)} and {_named(b)} do not like being mentioned in the same sentence. Sorry about this one.",
             "position": f"Same position, same draft, and nobody agrees. {_named(a)} from {a['college']} and {_named(b)} from {b['college']} will be compared until one of them retires.",
             "top": f"One will hear his name first. {_named(a)} and {_named(b)} do not play the same position, and it does not stop anyone from choosing."}[facts["why"]]
    said = f"With {_last(a)}, people talk of {a['what_people_say']}. With {_last(b)}, it is {b['what_people_say']}."
    story = " ".join(x["story"] for x in (a, b) if x.get("story"))
    rank = f"The consensus has {_last(a)} {_ordinal(a['consensus_rank'])} and {_last(b)} {_ordinal(b['consensus_rank'])}. Boards change. Arguments like this one do not."
    return title, "\n\n".join(x for x in (intro, story, said, rank) if x)


# ---------------------------------------------------------------- Combine et Pro Days
def stage_buzz_facts(save, ctx=None, previous=None):
    """Après le Combine et les Pro Days : ce que les tests ont fait aux huit."""
    ev = (ctx or {}).get("event")
    before = {r["player_id"]: float(r["hype"]) for r in hype.load(int(save["year"])).to_dict("records")}
    if ev not in ("combine", "pro_days") or not before:
        return None
    from Game import predraft_info
    rows = hype.refresh(save)
    out = []
    for r in rows:
        e, row = _who(r), predraft_info.prospect_row(r["player_id"])
        if row and ev == "combine":
            m = predraft_info.measurables(row)
            e["forty"], e["weight"] = m["forty"], m["weight"]
        e["_move"] = r["hype"] - before.get(r["player_id"], r["hype"])
        out.append(e)
    up, down = max(out, key=lambda e: e["_move"]), min(out, key=lambda e: e["_move"])
    clean = lambda e: {k: v for k, v in e.items() if k[0] != "_"}      # noqa: E731
    return {"event": "Combine" if ev == "combine" else "Pro Days", "helped_himself": clean(up), "people_talk_less_about": clean(down) if down is not up else None, "everyone": [clean(e) for e in out],
            "_cite": [_last(up)], "_n": int(up["consensus_rank"])}


def stage_buzz_template(facts, persona):
    u, d = facts["helped_himself"], facts["people_talk_less_about"]
    t = f" in {u['forty']:.2f} seconds" if isinstance(u.get("forty"), float) else ""
    title = f"{facts['event']}: {_last(u)} did himself a favor"
    body = f"{_named(u)} left the {facts['event']} with more friends than he came with." + (f" The {u['position']} from {u['college']} ran his 40{t}, and the phones came out." if t else f" The {u['position']} from {u['college']} looked like the player on the film.")
    if d:
        body += f"\n\nThe room was quieter for {_named(d)}. Nothing went wrong" + (f": a 40 in {d['forty']:.2f}" if isinstance(d.get("forty"), float) else "") + ". But people had come to be amazed, and they were only satisfied."
    if facts["event"] == "Combine":
        body += "\n\nThe rest of the names we follow: " + "; ".join(f"{e['player']}, {e['position']}, {e['forty']:.2f}" for e in facts["everyone"] if isinstance(e.get("forty"), float) and e["player"] not in (u["player"], (d or {}).get("player"))) + "."
    return title, body


# ---------------------------------------------------------------- la nuit de la draft
def night_facts(save, ctx=None, previous=None):
    rows = [r for r in (ctx or {}).get("board") or []]
    taken = [r for r in rows if r["pick"] == r["pick"] and r["pick"] is not None]
    if len(taken) < 2:
        return None
    out = [{**_who(r), "what_people_said": r["claim"], "pick": int(r["pick"]), "round": int(r["round"]), "team": r["team"], "spots_later_than_expected": int(r["pick"]) - int(r["rank"])} for r in taken]
    out.sort(key=lambda e: e["pick"])
    fell = max(out, key=lambda e: e["spots_later_than_expected"])
    return {"year": int(save["year"]), "names_we_followed": out, "never_called": [memories.nice(r["name"]) for r in rows if r not in taken], "longest_wait": fell if fell["spots_later_than_expected"] >= 12 else None,
            "yours": [e["player"] for e in out if e["team"] == save.get("team")], "_cite": [_last(out[0])]}


def night_template(facts, persona):
    l = facts["names_we_followed"]
    title = f"Draft night: {_last(l[0])} first, and a long evening for others" if facts["longest_wait"] else f"Draft night: they all heard their name, starting with {_last(l[0])}"
    out = [f"{_named(l[0])} went {_ordinal(l[0]['pick'])}, to the {l[0]['team']}. The {l[0]['team']} are buying {l[0]['what_people_said']}. That was the promise, and it is theirs now."]
    f = facts["longest_wait"]
    if f:
        out.append(f"{_named(f)} waited. He was {_ordinal(f['consensus_rank'])} on the consensus board and he heard his name at number {f['pick']}, from the {f['team']}. Players remember the teams that passed.")
    rest = [e for e in l[1:] if e is not f]
    if rest:
        out.append("The others: " + "; ".join(f"{e['player']}, {e['position']}, to the {e['team']} at {e['pick']}" for e in rest) + ".")
    if facts["never_called"]:
        out.append(f"Nobody called {' or '.join(facts['never_called'])}. We had him among our eight. We will remember that too." if len(facts["never_called"]) == 1 else f"Nobody called {', '.join(facts['never_called'])}. They were on our list. We will remember that too.")
    return title, "\n\n".join(out)


# ---------------------------------------------------------------- verdict
VERDICT = {"star": "He is what they said, and then some", "solid": "He plays, he helps, he belongs", "waiting": "Not yet", "miss": "It has not happened"}


def verdict_facts(save, ctx=None, previous=None):
    c = ctx or {}
    if not c.get("rows"):
        return None
    out = [{**_who(r), "team": r["team"], "pick": int(r["pick"]), "we_wrote": r["claim"], "verdict": VERDICT[r["verdict"]], "_v": r["verdict"], "_peak": float(r["peak"])} for r in c["rows"]]
    wrong = [e for e in out if e["_v"] == "miss" and e["_peak"] >= hype.HOT] + [e for e in out if e["_v"] == "star" and e["_peak"] < 55]
    clean = lambda e: {k: v for k, v in e.items() if k[0] != "_"}      # noqa: E731
    return {"draft_year": int(c["rows"][0]["draft_year"]), "seasons_later": c["seasons"], "players": [clean(e) for e in out], "where_the_press_was_wrong": [clean(e) for e in wrong], "_cite": [_last(out[0])]}


def verdict_template(facts, persona):
    n, y, l = facts["seasons_later"], facts["draft_year"], facts["players"]
    title = f"The class of {y}, one season later" if n == 1 else f"The class of {y}, three seasons later: we kept the list"
    top = l[0]
    out = [f"Of {_named(top)} we wrote: {top['we_wrote']}. That was before the draft. He plays for the {top['team']} now. {top['verdict']}."]
    out += [f"{e['player']} ({e['position']}, {e['team']}, pick {e['pick']}). We wrote: {e['we_wrote']}. {e['verdict']}." for e in l[1:]]
    w = facts["where_the_press_was_wrong"]
    if w:
        out.append(f"We were wrong about {' and '.join(e['player'] for e in w[:2])}. It is our job to say it as loudly as we said the rest.")
    elif n == 1:
        out.append("One season is not much. We will be back in two years, with the same list.")
    return title, "\n\n".join(out)


# ---------------------------------------------------------------- Hall of Fame de la franchise
def franchise_facts(save, ctx=None, previous=None):
    c = ctx or {}
    if not c.get("winner"):
        return None
    w, f = c["winner"], c["favorite"]
    return {"team": save["team"], "year": c["year"], "honored": memories.nice(w["name"]), "position": "head coach" if w["kind"] == "coach" else w["position"], "record_with_the_team": w["summary"], "fan_favorite": memories.nice(f["name"]),
            "decided_by": {"both": "the fans and the club agreed", "fans": "the fans", "you": "the club, against the fans"}[c["by"]], "fans_unhappy": bool(c["disliked"]), "_cite": [memories.nice(w["name"]).split()[-1]], "_by": c["by"]}


def franchise_template(facts, persona):
    n, t = facts["honored"], facts["team"]
    if facts["fans_unhappy"]:
        return f"{t} fans wanted someone else on the wall", (f"The {t} are putting {n} in their Hall of Fame ({facts['record_with_the_team']}). Hardly anyone in the stands voted for him.\n\n"
                                                             f"The fans had chosen {facts['fan_favorite']}. The club had the last word, and it used it. The halftime ceremony next season could be a loud one, and not for the right reasons.")
    extra = f"The fans leaned towards {facts['fan_favorite']}, and the club carried its own choice. Few will complain for long." if facts["_by"] == "you" else "The fans asked for him, and it was not close to an argument."
    return f"{n} joins the {t} Hall of Fame", f"{n} will have his name on the wall. With the {t}: {facts['record_with_the_team']}.\n\n{extra} He will be honored at halftime of a home game next season."


SERIES.update({
    "class_year": {"label": "Class of the year", "facts": class_facts, "prompt": _prompt("Present the eight prospects the press will follow this year, in about 350 words. Give each one a sentence or two of his own, with what makes him worth following. Say plainly that some of this will turn out wrong."),
                   "template": class_template, "min_words": 200, "max_tokens": 1300, "temperature": 0.85},
    "phenomenon": {"label": "The phenomenon", "facts": phenomenon_facts, "prompt": _prompt("Write a portrait of about 250 words of this college player. Make the reader see why people travel to watch him, give the doubts as much room as the praise, and write down the promise people make about him."),
                   "template": phenomenon_template, "min_words": 60, "max_tokens": 1000, "temperature": 0.85},
    "duel": {"label": "The duel", "facts": duel_facts, "prompt": _prompt("Write about 220 words comparing these two prospects like a bar argument told by someone who has seen both play. Do not name a winner."), "template": duel_template, "min_words": 60, "max_tokens": 900, "temperature": 0.85},
    "stage_buzz": {"label": "Combine and Pro Days", "facts": stage_buzz_facts, "prompt": _prompt("Write about 200 words: who left the event with more people talking about him, and who with fewer. Use the numbers of the file."), "template": stage_buzz_template, "min_words": 40, "max_tokens": 900, "temperature": 0.85},
    "draft_night": {"label": "Draft night", "facts": night_facts, "prompt": _prompt("Tell the draft night of the prospects we followed all year, in about 300 words: who went first, who waited, what each team now has to believe. Recall what people said about them."), "template": night_template, "min_words": 80, "max_tokens": 1200, "temperature": 0.85},
    "verdict": {"label": "Verdict", "facts": verdict_facts, "prompt": _prompt("Look back at the prospects we followed, in about 300 words. Quote what we wrote (`we_wrote`) next to what became of each (`verdict`). Admit clearly where the press was wrong."), "template": verdict_template, "min_words": 80, "max_tokens": 1200, "temperature": 0.8},
    "franchise_hof": {"label": "Franchise Hall of Fame", "facts": franchise_facts, "prompt": _prompt("Write about 160 words on the name that enters this franchise's own Hall of Fame. If `fans_unhappy` is true, the tone is one of a city that disagrees."), "template": franchise_template, "min_words": 40, "max_tokens": 700, "temperature": 0.8},
})
PERSONAS.update({"class_year": JOURNALISTS, "phenomenon": JOURNALISTS, "duel": JOURNALISTS, "stage_buzz": JOURNALISTS, "draft_night": JOURNALISTS, "verdict": [WIRE], "franchise_hof": [WIRE]})
