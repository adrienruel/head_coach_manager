"""
Remontrer une action d'un match simulé sans trace : on la rejoue dans le moteur 2D, avec les mêmes joueurs et les mêmes appels, jusqu'à retrouver le même résultat.

Le résultat est déjà dans le journal du match : la scène le raconte, elle ne le décide jamais (même idée que scenes2d.two_point). Une action rare (75 yards, interception
retournée) sort peu : au fil des essais, on aide de plus en plus le camp qui a réussi. Renvoie un PlayEvent avec sa trace, ou None (l'écran montre alors le texte seul).
"""
from __future__ import annotations

import random
import time

from FootballEngine import plays2d as P
from FootballEngine import resolve as R
from FootballEngine.returns2d import ST
from FootballEngine import scenes2d as SCN
from FootballEngine.events import PlayEvent, Situation
from FootballEngine.playbook import COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS, blitz_of

BUDGET = 6.0                      # secondes de recherche au plus
TRIES = 4000
HELP, RAMP = 70.0, 500          # points de contexte donnés au camp qui a réussi, et nombre d'essais pour y arriver
CLOSE = 3                         # yards d'écart acceptés quand l'action exacte ne sort pas (jamais sur un touchdown : l'en-but est l'en-but)


class _Scripted(random.Random):
    """Le hasard d'une action remontrée. `script` : la fin déjà connue (qui ramasse le ballon, jusqu'où il le ramène), lue par resolve.lost_fumble et plays2d."""
    script = None


def supported(e) -> bool:
    """Cette action (dict du journal) peut-elle être montrée ?"""
    if e["type"] in ("run", "pass", "sack"):
        call = e.get("offense_call") or {}
        if not e.get("on_field") or call.get("custom"):
            return False
        return call.get("play") in RUN_PLAYS or (e["type"] != "run" and call.get("play") in PASS_CONCEPTS)      # course sur un jeu de passe (le QB s'échappe) : pas de rediffusion
    return e["type"] == "field_goal" or e["type"] in ("kickoff", "punt") and bool(e.get("touchdown")) and e.get("result") != "blocked" and "return_fumble" not in (e.get("flags") or ())


def _units(e, off_t, def_t):
    """Les vingt-deux joueurs de l'action, dans l'ordre du journal (qb, rb, wr, te, ol / dl, lb, cb, s). None s'il en manque un."""
    c, d = OFF_PERSONNEL[e["offense_call"]["personnel"]], DEF_PERSONNEL[e["defense_call"]["personnel"]]
    out = []
    for team, ids in ((off_t, e["on_field"]["offense"]), (def_t, e["on_field"]["defense"])):
        by = {str(p.id): p for lst in team.players.values() for p in lst}
        if len(ids) != 11 or any(str(i) not in by for i in ids):
            return None
        out.append([by[str(i)] for i in ids])
    o, f = out
    cut = lambda l, *n: [l[sum(n[:i]):sum(n[:i + 1])] for i in range(len(n))]      # noqa: E731
    rb, wr, te, ol = cut(o[1:], c.rb, c.wr, c.te, 5)
    dl, lb, cb, s = cut(f, d.dl, d.lb, d.cb, d.s)
    dfn = R.DefUnit(d, dl, lb, cb, s)
    front = e["defense_call"].get("front")
    dfn.front = front if front and front != "base" else None
    return R.OffUnit(c, o[0], rb, wr, te, ol, star=e["offense_call"].get("star")), dfn


def _id(p):
    return str(p.id) if p is not None else None


def _who(e, role):
    p = (e.get("players") or {}).get(role)
    return str(p["id"]) if p else None


def _cost(e, res, kind, los):
    """Distance entre un essai et l'action du journal, en yards ; None : ce n'est pas la même action (autre joueur, autre fin)."""
    togo = 100 - los
    if ("fumble_kept" in (e.get("flags") or ())) != bool(res.fumble is not None and res.fumble.kept):
        return None
    if e["result"] == "fumble":
        if not res.fumble_lost or res.fumble is None:
            return None
        td = res.fumble.back >= res.fumble.x
        if td != bool(e["touchdown"]):
            return None
        if e["type"] == "pass" and _id(getattr(res, "target", None)) != _who(e, "target"):
            return None
        return 0.5 * abs(res.yards - e["yards"]) + (0 if _id(res.fumble.by) == _who(e, "recoverer") else 2)
    if res.fumble_lost:
        return None
    td, yards = los + res.yards >= 100, min(res.yards, togo)
    if kind == "run":
        if _id(res.carrier) != _who(e, "carrier") or td != bool(e["touchdown"]):
            return None
        return abs(yards - e["yards"])
    if e["type"] == "sack":
        return abs(res.yards - e["yards"]) + (0 if _id(res.defender) == _who(e, "defender") else 2) if res.kind == "sack" else None
    if e["result"] == "interception":
        if res.kind != "interception" or _id(res.defender) != _who(e, "defender"):
            return None
        raw = los + res.air_yards
        td_ = res.return_yards >= max(1, min(99, raw)) and raw < 100 or raw >= 100 and res.return_yards >= 100
        if td_ != bool(e["touchdown"]):
            return None
        return (0.1 if td_ else 0.5) * abs(res.return_yards - e["yards"])
    if res.kind != e["result"] or _id(res.target) != _who(e, "target") or res.kind == "complete" and td != bool(e["touchdown"]):
        return None
    return abs(yards - e["yards"]) if res.kind == "complete" else 0


def _side(e) -> int:
    """À qui l'action a souri : 1 l'attaque, -1 la défense, 0 personne."""
    if e.get("turnover") or e["type"] == "sack":
        return -1
    return 1 if e["yards"] >= 8 or e["touchdown"] else 0


def _snap(e, off_t, def_t, seed, budget):
    units = _units(e, off_t, def_t)
    if units is None:
        return None
    off, dfn = units
    s, call, dcall = e["situation"], e["offense_call"], e["defense_call"]
    los, cov, blitz, tags = float(s["yard_line"]), COVERAGES.get(dcall["coverage"]), blitz_of(dcall["blitz"]), tuple(dcall.get("tags") or (None, None))
    play = call["play"]
    thrown = e["type"] in ("pass", "sack")
    if thrown and play in RUN_PLAYS:                                    # RPO : le ballon est parti
        play = RUN_PLAYS[play].rpo
    if cov is None or not play:
        return None
    side, end, rng = _side(e), time.time() + budget, random.Random("|".join(map(str, seed)))
    oc, dc = off_t.oc.play_calling, def_t.dc.gameplanning
    common = dict(formation=call.get("formation"), press=bool(dcall.get("press")), motion=call.get("motion"), motion_key="rerun", show=bool(dcall.get("show")))

    def go(key, help_, record):
        r = _Scripted(key)
        r.script = script
        up, down = help_ * (side > 0), help_ * (side < 0)
        if thrown:
            return P.pass_2d(off, dfn, PASS_CONCEPTS[play], cov, blitz, call.get("tag"), tags, oc, dc, r, int(100 - los), up, down, down * .3, record=record, down=s["down"], to_go=s["distance"], known=call.get("known") or 0.0, baited=call.get("baited") or 0.0, **common)
        return P.run_2d(off, dfn, RUN_PLAYS[play], cov, tags, oc, dc, r, up, down, los=los, blitz=blitz, record=record, **common)

    script = None
    if e.get("turnover") and e["result"] in ("interception", "fumble"):
        back = ((e.get("matchups") or {}).get("fumble") or {}).get("return", 0) if e["result"] == "fumble" else e["yards"]
        script = {"by": _who(e, "recoverer"), "back": int(back), "td": bool(e["touchdown"])}

    if "fumble_kept" in (e.get("flags") or ()):
        script = {"by": _who(e, "recoverer"), "back": 0, "td": False}

    best = None
    for i in range(TRIES):
        help_, key = min(HELP, HELP * i / RAMP), rng.random()
        res = go(key, help_, False)
        c = _cost(e, res, "pass" if thrown else "run", los)
        if c is not None and (best is None or c < best[0]):
            best = (c, key, help_)
            if c == 0:
                break
        if time.time() > end:
            break
    if best is None or best[0] > CLOSE:
        return None
    return go(best[1], best[2], True).trace


def _return(e, off_t, def_t, seed):
    """Coup de pied retourné jusqu'au touchdown : `off_t` a donné le coup de pied."""
    if e["type"] == "punt":
        calls = tuple(next((f[len(k):] for f in e["flags"] if f.startswith(k)), "balanced") for k in ("punt_", "pr_"))
        out = SCN.dead_punt(def_t, off_t, off_t.best("P"), 100.0 - e["situation"]["yard_line"], e["yards"], "touchdown", 99, seed, calls)
    else:
        out = SCN._return(def_t, off_t, "kickoff", 65.0, 2.0, P.G.MID, ST.KO_HANG, SCN._rng("return", *seed), off_t.best("K"), "touchdown", 99)
    if out is not None:
        out["teams"] = {"O": def_t.name, "D": off_t.name}
    return out


def _kick_picked(e, off_t, def_t):
    """Field goal bloqué : l'auteur du contre et le retour, relus dans le journal."""
    if e["result"] != "blocked":
        return None
    who = lambda role: next((p for lst in def_t.players.values() for p in lst if str(p.id) == str(((e.get("players") or {}).get(role) or {}).get("id"))), None)      # noqa: E731
    return {"blocker": who("blocker"), "by": who("recoverer"), "back": ((e.get("matchups") or {}).get("block") or {}).get("return", 0), "td": bool(e.get("touchdown")), "safety": False}


def trace(e, off_t, def_t, seed, budget=BUDGET):
    """Trace 2D de cette action (dict du journal), ou None. `off_t`, `def_t` : TeamSheet de l'attaque et de la défense."""
    if not supported(e):
        return None
    with SCN._Untouched(off_t, def_t):
        if e["type"] == "field_goal":
            return SCN.place_kick(off_t, def_t, float(e["situation"]["yard_line"]), P.G.MID, e["result"] == "good", "blocked" in e["flags"] or e["result"] == "blocked", seed, _kick_picked(e, off_t, def_t))
        if e["type"] in ("kickoff", "punt"):
            return _return(e, off_t, def_t, seed)
        return _snap(e, off_t, def_t, seed, budget)


def event(e) -> PlayEvent:
    """Le dict du journal redevient un PlayEvent (textes et vue du replay)."""
    keep = {k: v for k, v in e.items() if k in PlayEvent.__dataclass_fields__ and k not in ("situation", "next_situation")}
    return PlayEvent(**keep, situation=Situation(**e["situation"]), next_situation=Situation(**e["next_situation"]) if e.get("next_situation") else None)
