"""
Suggestions du staff : ce que votre coordinateur appellerait dans cette situation, en quelques choix variés à prendre en un clic (match en 3D, play clock).

On interroge une copie du coordinateur, avec son propre hasard : regarder les suggestions ne change jamais la suite du match.
"""
import copy
import dataclasses
import random
from typing import List

from FootballEngine import ai as ai_mod, concepts
from FootballEngine.playbook import BLITZES, COVERAGES, PASS_CONCEPTS, RUN_PLAYS

DRAWS = 24                        # appels tirés avant de choisir les plus représentatifs


def _copy(coach, *key):
    c = copy.copy(coach)
    c.rng = random.Random("|".join(str(k) for k in ("suggest", *key)))
    if getattr(c, "motion_rng", None) is not None:
        c.motion_rng = random.Random(c.rng.random())
    return c


def _ranked(calls, ident):
    """Un exemplaire de chaque appel, le plus souvent tiré d'abord."""
    first, count = {}, {}
    for call in calls:
        k = ident(call)
        first.setdefault(k, call)
        count[k] = count.get(k, 0) + 1
    order = list(first)
    return [first[k] for k in sorted(first, key=lambda k: (-count[k], order.index(k)))]


def offense(game, s, n: int = 4, me: str = None) -> List[dict]:
    """`n` jeux différents, avec au moins une course et une passe, et jamais deux fois le même concept (droite et gauche comptent pour un)."""
    me = me or game.offense
    them = game.teams[game.other(me)]
    oc = _copy(game.ai_off[me], me, len(game.events), game.clock, s.down, s.distance, s.yard_line)
    side = game._side_strength(game.teams[me])
    ranked = _ranked([oc.call(s, game.tend[me], them.name, them.dc, side) for _ in range(DRAWS)], lambda c: c.play)
    out, seen = [], set()

    def take(call):
        concept = concepts.PLAY_CONCEPT.get(call.play, call.play)
        if call not in out and concept not in seen and len(out) < n:
            seen.add(concept)
            out.append(call)
    for kind in (ranked[0].kind, "run" if ranked[0].kind == "pass" else "pass"):
        call = next((c for c in ranked if c.kind == kind), None)
        if call is None:                                               # situation à sens unique (3e et long...) : on demande quand même l'autre option
            call = next((c for c in (oc.call(s, game.tend[me], them.name, them.dc, side) for _ in range(120)) if c.kind == kind), None)
        if call is not None:
            take(call)
    for call in ranked:
        take(call)
    return [{"personnel": c.personnel, "kind": c.kind, "play": c.play, "tag": c.tag or "", "formation": c.formation or "", "motion": c.motion or "",
             "label": (RUN_PLAYS if c.kind == "run" else PASS_CONCEPTS)[c.play].name} for c in out]


def defense(game, s, off_personnel: str, n: int = 3, me: str = None) -> List[dict]:
    """`n` appels défensifs de couvertures différentes."""
    me = me or game.other(game.offense)
    them = game.other(me)
    dc = _copy(game.ai_def[me], me, len(game.events), game.clock, s.down, s.distance, s.yard_line)
    ranked = _ranked([dc.call(s, off_personnel, game.tend[me], them, game.teams[them].oc) for _ in range(DRAWS)], lambda c: (c.personnel, c.coverage, c.blitz))
    out = []
    for c in ranked:
        if len(out) < n and all(c.coverage != o.coverage for o in out):
            out.append(c)
    return [{"personnel": c.personnel, "coverage": c.coverage, "blitz": c.blitz, "tags": list(c.tags), "press": bool(c.press), "front": c.front if c.front != "base" else None, "show": bool(c.show),
             "label": COVERAGES[c.coverage].name, "detail": c.personnel + (f" · {BLITZES[c.blitz].name}" if c.blitz in BLITZES and c.blitz != "none" else "")} for c in out]


def _strip(calls):
    return [{k: v for k, v in e.items() if k not in ("label", "detail")} for e in calls]


def sheet(game, me: str, n: int = 4, side: str = "offense") -> dict:
    """La play calling sheet que votre coordinateur écrirait pour ce match : {situation: [jeux]}. En défense, face au personnel le plus courant de la situation."""
    from FootballEngine import callsheet
    out = {}
    for key, (down, distance, yard) in callsheet.TYPICAL.items():
        s = dataclasses.replace(game.state(), quarter=1, clock=900, diff=0, down=down, distance=distance, yard_line=yard)
        out[key] = _strip(offense(game, s, n, me) if side == "offense" else defense(game, s, {"2nd_short": "12", "3rd_short": "12", "goal_line": "22"}.get(key, "11"), n, me))
    return out
