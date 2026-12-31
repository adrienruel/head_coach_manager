"""
La salle vidéo : toutes les actions d'une équipe, à plat, sans conclusion. Le joueur filtre, regroupe et trouve lui-même les habitudes (puis les note : Game/notebook.py).
On n'y met que ce qu'une vidéo montre : situation, formation, personnel, motion, jeu, front, couverture, pression, résultat. Rien de ce que le moteur sait en plus (maîtrise, lecture, intention).
"""
import os

from FootballEngine.events import caught
from FootballEngine.playbook import BLITZES, COVERAGES, DEF_FRONTS, FORMATIONS, PASS_CONCEPTS, RUN_PLAYS

FIELDS = ("side", "week", "opp", "quarter", "clock", "down", "dist", "yard", "diff", "pers", "form", "motion", "kind", "play", "area", "dir", "nohuddle", "dpers", "front", "cov", "blitz", "press",
          "yards", "result", "who", "after", "film", "id")
_CACHE = {"key": None, "rows": None}


def _play_name(oc):
    key = oc.get("concept") or oc.get("play") or ""
    if key.startswith("custom:"):
        from FootballEngine import custom_concept
        return custom_concept.label_of(key)
    p = PASS_CONCEPTS.get(key) or RUN_PLAYS.get(key)
    if p is None:
        return key.replace("_", " ")
    return p.name.replace(" strong", "").replace(" weak", "") if key in RUN_PLAYS else p.name


def _motion_name(m):
    if not m:
        return "None"
    if str(m).startswith("path:"):
        return "Own motion"
    from FootballEngine import motions
    found = motions.MOTIONS.get(m)
    return getattr(found, "name", None) or str(m).replace("_", " ").capitalize()


def _result(e):
    if e["type"] == "sack":
        return "Sack"
    if e.get("touchdown") and not e.get("turnover"):
        return "Touchdown"
    if e.get("result") == "interception":
        return "Interception"
    if e.get("turnover") and "turnover_on_downs" not in (e.get("flags") or ()):
        return "Fumble lost"
    if e["type"] == "pass":
        return "Complete" if caught(e) else "Incomplete"
    return "Scramble" if e.get("result") == "scramble" else "Run"


def snaps(events, team, week, opp, tonight=False) -> list:
    """Les actions d'un match, vues du bord du terrain de `team` : son attaque (« offense ») et sa défense (« defense »)."""
    out, last = [], None
    for e in events:
        if e["type"] not in ("run", "pass", "sack"):
            continue
        s, oc, dc = e["situation"], e.get("offense_call") or {}, e.get("defense_call") or {}
        mine = s["offense"] == team
        them = s["defense"] if mine else s["offense"]
        run = oc.get("play") in RUN_PLAYS
        obj = RUN_PLAYS.get(oc.get("play")) if run else PASS_CONCEPTS.get(oc.get("play"))
        after = "" if last is None else "Turnover" if last.get("turnover") and last["situation"]["offense"] != s["offense"] else "Sack" if last["type"] == "sack" and last["situation"]["offense"] == s["offense"] else ""
        who = (e.get("players") or {}).get("carrier" if e["type"] == "run" else "target") or {}
        side = str(oc.get("play") or "")
        out.append(["offense" if mine else "defense", week, opp, s["quarter"], s["clock"], s["down"], s["distance"], s["yard_line"], s["score"].get(team, 0) - s["score"].get(them, 0),
                    oc.get("personnel") or "?", (FORMATIONS.get(oc.get("formation")) or {}).get("label") or ("Own formation" if oc.get("custom") else "?"), _motion_name(oc.get("motion")),
                    "Run" if run else "Pass", _play_name(oc), getattr(obj, "gap" if run else "depth", "") or "", ("Strong" if side.endswith("_left") else "Weak" if side.endswith("_right") else "Middle") if run else "",
                    "Yes" if oc.get("no_huddle") else "No", dc.get("personnel") or "?", getattr(DEF_FRONTS.get(dc.get("front")), "name", None) or "?", getattr(COVERAGES.get(dc.get("coverage")), "name", None) or "?",
                    "None" if dc.get("blitz", "none") == "none" else getattr(BLITZES.get(dc.get("blitz")), "name", None) or "Own pressure", "Yes" if dc.get("press") else "No",
                    int(e.get("yards") or 0), _result(e), " ".join(reversed(str(who.get("name") or "").split("  "))).title() if who else "", after, "Tonight" if tonight else "This season", e.get("play_id") if tonight else None])
        last = e
    return out


def view(save, team=None, year=None) -> dict:
    from FootballEngine import gamelog
    from Game.scouting_api import _schedule_played, next_opponent
    year = int(year) if year else int(save["year"])
    if not team:
        nxt = next_opponent(save) if save.get("phase") == "season" else None
        team = nxt["team"] if nxt else save.get("team")
    _, played = _schedule_played(year)
    out = {"team": team, "year": year, "fields": FIELDS, "rows": [], "games": 0}
    if played is None:
        return out
    games = [g for g in played.to_dict("records") if team in (g["Home"], g["Away"])]
    key = (team, year, len(games), games[-1]["GameId"] if games else None)
    if _CACHE["key"] != key:
        rows = []
        for g in games:
            path = f"Games/{year}/GameLogs/{g['GameId']}_events.json"
            events = gamelog.events(path) if os.path.exists(path) or os.path.exists(path + ".gz") else None
            if events:
                rows += snaps(events, team, int(g["Week"]), g["Away"] if g["Home"] == team else g["Home"])
        _CACHE.update(key=key, rows=rows)
    out.update(rows=_CACHE["rows"], games=len({r[1] for r in _CACHE["rows"]}))
    return out


def live(save, match) -> dict:
    """Pendant le match : les actions de ce soir (l'adversaire vu du bord du terrain), à la suite de son film de la saison. Toujours sans conclusion."""
    opp = match.game.other(match.user)
    out = view(save, opp, match.year)
    return {**out, "live": True, "rows": out["rows"] + snaps([e.to_dict() for e in list(match.game.events)], opp, int(match.week or 0), match.user, tonight=True)}
