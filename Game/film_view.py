"""
Le film, vu par le joueur (FootballEngine/film.py) : ce que votre staff a repéré chez un adversaire, et ce que la ligue a repéré chez vous. On ne lit jamais le playbook
personnel d'un coach : seulement ce qu'il a montré. Un novice n'a pas de film : on ne connaît que sa philosophie, puis la présaison donne une première idée.
"""
from FootballEngine import coach_book as CB
from FootballEngine import film as F
from FootballEngine import roster, team_settings
from FootballEngine.playbook import COVERAGES, FORMATIONS, PASS_CONCEPTS, RUN_PLAYS
from Game import modes

MOMENT = {"after_turnover": "Right after a turnover", "after_sack": "After a sack", "third_short": "3rd and short", "third_long": "3rd and long", "red_zone": "In the red zone",
          "backed_up": "Backed up near his goal line", "second_long": "2nd and long", "first_ten": "1st and 10"}
LEVELS = ((0.30, "ready for it"), (0.20, "well known"), (0.10, "spotted"))
SHOWS = (("staff", "Coordinators decide", "Each coordinator hides what he wants: a good one shows less."),
         ("hide", "Hide our plays", "Vanilla calls: opponents learn almost nothing, but your favorite plays get no game reps."),
         ("normal", "Show a little", "A mix: some reps, some film for the opponents."),
         ("show", "Run our real offense", "Your players rehearse everything, and the whole league gets the film."))


def label(key: str, side: str = "off") -> str:
    if key == "blitz":
        return "Blitz"
    if key.startswith("custom:"):
        from FootballEngine import custom_concept
        return custom_concept.label_of(key)
    if key in COVERAGES:
        return COVERAGES[key].name
    if key in PASS_CONCEPTS:
        return PASS_CONCEPTS[key].name
    pid = key if key in RUN_PLAYS else CB.sided(key)
    if pid not in RUN_PLAYS:
        return key.replace("_", " ")
    name = RUN_PLAYS[pid].name
    return name if key in RUN_PLAYS and key not in ("draw", "dive") else name.replace(" strong", "").replace(" weak", "")


def _level(v: float):
    return next((t for at, t in LEVELS if v >= at), None)


def _side(side: str, coach, quality: float) -> dict:
    """Ce qu'un staff de cette qualité lit dans le film d'un coordinateur."""
    c = F.card(side, coach)
    out = {"coach": coach.name, "scheme": coach.scheme, "games": round(c.get("g", 0), 1), "plays": [], "tells": []}
    if not c:
        return {**out, "status": "none", "text": "First-year coordinator: no film on him. Only his philosophy is known; the preseason will give a first idea."}
    fresh = not c.get("g")
    out.update(status="preseason" if fresh else "film", text="Preseason film only, and he is surely hiding plays: treat it as a first idea." if fresh else
               "The league studies him closely: he wins." if F.studied(c) >= 1.05 else "")
    read = (lambda k: F.known(c, k, quality)) if side == "off" else (lambda k: F.coverage_known(c, k, quality))
    for k, (n, y) in c["plays"].items():
        if k.startswith("_"):
            continue
        v = read(k)
        if _level(v):
            out["plays"].append({"key": k, "label": label(k), "seen": round(n), "yards": round(y / n, 1) if n and side == "off" else None, "known": round(100 * v), "level": _level(v)})
    out["fresh"] = [{"label": label(k), "seen": round(n), "yards": round(y / n, 1), "own": k.startswith("custom:")} for k, (n, y) in c["plays"].items() if n >= 1 and side == "off" and F.fresh(c, k)]          # vus pour la première fois ces trois derniers matchs
    out["plays"] = sorted(out["plays"], key=lambda d: -d["known"])[:10]
    for s in CB.SITUATIONS:
        t = F.tell(c, s, quality)
        if t and t["conf"] >= 0.08 and not t["key"].startswith("_"):
            out["tells"].append({"when": MOMENT[s], "moment": s if s not in ("after_turnover", "after_sack") else "", "label": label(t["play"]), "share": round(100 * t["share"]), "seen": t["n"], "sure": t["conf"] >= 0.3})
    return out


def view(save, team=None) -> dict:
    """`theirs` : quelle vidéo existe sur l'adversaire (pas ce qu'elle montre) ; `ours` : celui que les autres ont sur vous (lu par un bon staff)."""
    F.ensure_past()
    table, mine = roster.coach_table(), save.get("team")
    me, out = table.get(mine) or {}, {"team": team, "mine": mine}
    if team and team != mine and table.get(team):
        t = table[team]
        out["theirs"] = {k: {f: v for f, v in _side(s, t[r], getattr(me.get(o), a, 65.0)).items() if f in ("coach", "scheme", "games", "status", "text")}          # jamais ses habitudes : au joueur de les trouver (film_room)
                         for k, s, r, o, a in (("offense", "off", "OC", "DC", "gameplanning"), ("defense", "def", "DC", "OC", "play_calling")) if t.get(r)}
    if me:
        out["ours"] = {k: _side(s, me[r], 80.0) for k, s, r in (("offense", "off", "OC"), ("defense", "def", "DC")) if me.get(r)}
        for k, s, r in (("offense", "off", "OC"), ("defense", "def", "DC")):
            if me.get(r):
                b = CB.of(s, me[r])
                out["ours"][k]["book"] = {"fav": [label(x) for x in b.get("fav", ())], "forms": [FORMATIONS[f]["label"] for f in b.get("forms", ())], "new": [label(x) for x in b.get("new", ())],
                                          "own": [{"label": label(o["key"]), "played": round(F.card(s, me[r]).get("plays", {}).get(o["key"], (0, 0))[0])} for o in b.get("own", ())],
                                          "habits": [{"when": MOMENT[h["when"]], "label": label(h["play"])} for h in b.get("habits", ())]}
    out["preseason"] = {"choice": team_settings.get(mine).get("preseason_show") or "staff", "options": [{"id": i, "label": n, "detail": d} for i, n, d in SHOWS],
                        "can": save.get("phase") == "preseason" and modes.controls_coach(save)}
    return out


def set_preseason(save, choice) -> dict:
    if choice not in CB.HIDE and choice != "staff":
        raise ValueError("Unknown preseason choice.")
    if not modes.controls_coach(save):
        raise ValueError("The coaching staff decides what the team shows in preseason.")
    team_settings.update(save["team"], {"preseason_show": None if choice == "staff" else choice})
    return view(save)
