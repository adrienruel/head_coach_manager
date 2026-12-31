"""
Moments à vivre : conférences de presse d'après-match et d'événement (Game/pressroom.py), rituels de l'équipe (Game/rituals.py). Specs/spec_personnages_vivants.md, sections 13 et 14.

Un moment attend dans save["moments"] jusqu'à ce qu'on y réponde, qu'on l'envoie à un adjoint, ou qu'il soit trop tard (`expire`). Il est fait d'une ou plusieurs étapes ; chaque étape
propose deux à quatre réponses, écrites d'avance, avec leurs effets :
  {"id", "kind": "press" | "ritual" | "story", "topic", "title", "place", "year", "week", "until": "week" | "phase", "phase", "delegate": bool, "i": 0,
   "steps": [{"by": identifiant du journaliste ou "", "speaker", "outlet", "text", "options": [{"tone", "text", "fx", "line"}]}]}
Effets (`fx`, voir Game/tradeoffs.py) : morale (toute l'équipe), owner, opp (moral de l'adversaire), players {joueur: moral}, pop, chem, rival {"team", "points", "text"}, captains [joueurs], memory {...}. Rien ne touche aux notes ni aux matchs.
"""
from Game import memories, tradeoffs
from Game.core import write_save

MAX_WAITING = 3
ASSISTANT = 0.4                                          # part des effets quand un adjoint répond à votre place


def queue(save):
    return save.setdefault("moments", [])


def push(save, m):
    """Ajoute un moment (une seule fois par identifiant). Le plus ancien laisse sa place s'il y en a trop."""
    q = queue(save)
    done = save.setdefault("moments_done", [])
    if not save.get("team") or save.get("unemployed") or not m["steps"] or m["id"] in done or any(x["id"] == m["id"] for x in q):
        return False
    q.append({"i": 0, "delegate": False, "until": "week", "place": "", "year": int(save["year"]), "week": int(save.get("week") or 0), "phase": save.get("phase"), **m})
    del q[:-MAX_WAITING]
    done.append(m["id"])
    del done[:-60]
    return True


def expire(save, everything=False):
    """Une semaine est passée : trop tard pour ce qui l'attendait. `everything` : une nouvelle saison commence, plus rien n'attend."""
    keep, gone = [], []
    for m in queue(save):
        (gone if everything or m["until"] == "week" else keep).append(m)
    save["moments"] = keep
    from Game import pressroom
    for m in gone:
        if m["kind"] == "press":
            memories.safe(pressroom.skipped, save, m)
        elif m.get("topic") == "locker" and not everything:
            from Game import locker_life
            memories.safe(locker_life.skipped, save, m)
    return gone


# ---------------------------------------------------------------- effets
def _roster(save):
    from Game.personas import _teams
    return [p for p, t in _teams().items() if t == save.get("team")]


def apply(save, fx, scale=1.0):
    """Applique les effets et retourne ce qu'on en voit : [(texte, bon ou mauvais)]."""
    import numpy as np
    from Game import chemistry
    from Game.special_skills import _add_morale
    out, changes, fx = [], {}, tradeoffs.live(fx)
    if fx.get("morale"):
        changes = {p: float(fx["morale"]) * scale for p in _roster(save)}
        if abs(fx["morale"]) >= 0.5:
            out.append(("The locker room liked it" if fx["morale"] > 0 else "The locker room did not like it", fx["morale"] > 0))
    for p, v in (fx.get("players") or {}).items():
        changes[p] = changes.get(p, 0.0) + float(v) * scale
    if changes:
        _add_morale({str(p): v for p, v in changes.items()})
    if fx.get("told"):
        out.append((fx["told"], sum((fx.get("players") or {"": 1}).values()) >= 0))
    if fx.get("pop"):
        fin = save.setdefault("finance", {})
        fin["popularity"] = float(np.clip(float(fin.get("popularity", 50.0)) + fx["pop"] * tradeoffs.POP_SCALE * scale, 0.0, 100.0))
        if abs(fx["pop"]) >= 0.4:
            out.append(("The fans approve" if fx["pop"] > 0 else "The fans are not convinced", fx["pop"] > 0))
    if fx.get("owner"):
        save["patience"] = float(np.clip(float(save.get("patience", 60.0)) + fx["owner"] * tradeoffs.OWNER_SCALE * scale, 0.0, 100.0))
        if abs(fx["owner"]) >= 0.5:
            out.append(("The owner nods" if fx["owner"] > 0 else "The owner raises an eyebrow", fx["owner"] > 0))
    if fx.get("opp") and fx.get("opponent"):
        _add_morale({p: fx["opp"] * tradeoffs.OPP_SCALE * scale for p in _roster({**save, "team": fx["opponent"]})})
        out.append((f"The {fx['opponent']} put it on their wall" if fx["opp"] > 0 else f"Nothing for the {fx['opponent']} to put on their wall", fx["opp"] < 0))
    if fx.get("chem"):
        d = chemistry.load()
        if len(d):
            hit = d["Team"] == save["team"]
            d["chemistry"] = d["chemistry"].astype(float)
            d.loc[hit, "chemistry"] = (d.loc[hit, "chemistry"] + fx["chem"] * scale).clip(15.0, 95.0).round(1)
            d.to_csv(chemistry.CHEMISTRY_PATH, index=False)
            out.append(("The group is closer" if fx["chem"] > 0 else "The group is a little colder", fx["chem"] > 0))
    if fx.get("match") or fx.get("wear"):                                         # prochain match seulement, usure (Game/locker_life.py)
        from Game import locker_life
        out += locker_life.feel(save, fx, scale)
    if fx.get("rival"):
        from Game import rivalries
        r = fx["rival"]
        lv = rivalries.speak(save, r["team"], r["points"] * scale, r["text"], int(save.get("week") or 0))
        out.append((f"{r['name']} will hear about it" if r["points"] > 0 else f"{r['name']} will appreciate it", r["points"] < 0))
        if lv:
            out.append((f"{rivalries.label(lv)}: it just went up a level", False))
    if fx.get("learn"):
        save["learn_factor"] = 1.0 + fx["learn"]                                 # jusqu'au samedi suivant (Game/playbook_learning.py)
    if fx.get("story"):                                                          # il s'en souviendra (Game/stories.py)
        from Game import stories
        stories.heard(save, **fx["story"])
        if fx["story"]["trust"]:
            out.append(("He will remember it", fx["story"]["trust"] > 0))
    if fx.get("captains"):
        save["captains"] = list(fx["captains"])
    if fx.get("hold_out"):                                                       # il regarde le prochain match (Game/record_watch.py)
        save["held_out"] = {"year": int(save["year"]), "week": int(save.get("week") or 0) + 1, "ids": [str(fx["hold_out"])]}
    if fx.get("memory"):
        m = fx["memory"]
        memories.record(save, [memories._memory(save, int(save.get("week") or 0), m["kind"], m["key"], m["intensity"], save["team"], "", m["headline"], m["detail"], m["people"])])
    return out


# ---------------------------------------------------------------- jouer un moment
def _find(save, mid):
    m = next((x for x in queue(save) if x["id"] == mid), None)
    if m is None:
        raise ValueError("This moment has passed.")
    return m


def _close(save, m):
    save["moments"] = [x for x in queue(save) if x is not m]


def view_one(save, m):
    from Game import pressroom
    s = m["steps"][m["i"]]
    return {"id": m["id"], "kind": m["kind"], "title": s.get("title") or m["title"], "place": m["place"], "step": m["i"] + 1, "steps": len(m["steps"]), "delegate": pressroom.assistant(save) if m["delegate"] else None,
            "speaker": s.get("speaker", ""), "outlet": s.get("outlet", ""), "mood": pressroom.mood(save, s["by"]) if s.get("by") else "", "text": s["text"],
            "options": [{"id": i, "text": o["text"], "hints": pressroom.hints(save, o) if m["kind"] == "press" else o.get("hints", [])} for i, o in enumerate(s["options"])]}


def view(save):
    return {"waiting": [view_one(save, m) for m in queue(save)]}


def answer(save, mid, choice):
    m = _find(save, mid)
    s = m["steps"][m["i"]]
    if not isinstance(choice, int) or not 0 <= choice < len(s["options"]):
        raise ValueError("Unknown answer.")
    o = s["options"][choice]
    from Game import pressroom
    fx = pressroom.weigh(save, s, o) if m["kind"] == "press" else o["fx"]
    seen = apply(save, fx)
    if m["kind"] == "press":
        pressroom.spoke(save, m, s, o)
    m["i"] += 1
    done = m["i"] >= len(m["steps"])
    if done:
        _close(save, m)
    write_save(save)
    return {"line": o.get("line", ""), "effects": [{"text": t, "good": bool(g)} for t, g in seen], "done": done, "next": None if done else view_one(save, m)}


def delegate(save, mid):
    """Un adjoint répond à votre place : les réponses les plus sages, des effets réduits, et la presse note votre absence."""
    m = _find(save, mid)
    if not m["delegate"]:
        raise ValueError("Nobody can do this for you.")
    from Game import pressroom
    for s in m["steps"][m["i"]:]:
        o = next((x for x in s["options"] if x["tone"] == "measured"), [x for x in s["options"] if x["tone"] != "neutral"][-1])
        apply(save, {k: v for k, v in o["fx"].items() if k in ("morale", "players", "pop", "owner")}, ASSISTANT)
    pressroom.skipped(save, m)
    _close(save, m)
    write_save(save)
    return {"line": f"{pressroom.assistant(save)} took the questions. Nobody will remember the answers, which was the idea.", "effects": [], "done": True, "next": None}
