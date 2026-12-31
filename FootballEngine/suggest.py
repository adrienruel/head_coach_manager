"""
Suggestions du staff : ce que votre coordinateur appellerait dans cette situation, en quelques choix variés à prendre en un clic (match en 3D, play clock).

On interroge une copie du coordinateur, avec son propre hasard : regarder les suggestions ne change jamais la suite du match.
"""
import copy
import dataclasses
import random
from typing import List

from FootballEngine import ai as ai_mod, audibles as AU, concepts
from FootballEngine.playbook import BLITZES, COVERAGES, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS

DRAWS = 24                        # appels tirés avant de choisir les plus représentatifs


def _copy(coach, *key):
    c = copy.copy(coach)
    c.rng = random.Random("|".join(str(k) for k in ("suggest", *key)))
    if isinstance(getattr(c, "called", None), dict):          # regarder un conseil n'est pas appeler un jeu : son compteur est à part
        c.called = dict(c.called)
    if getattr(c, "motion_rng", None) is not None:
        c.motion_rng = random.Random(c.rng.random())
    return c


def _ranked(calls, ident, weight=None):
    """Un exemplaire de chaque appel, le plus souvent tiré d'abord ; `weight(appel)` avantage certains (ce que l'équipe maîtrise)."""
    first, count = {}, {}
    for call in calls:
        k = ident(call)
        first.setdefault(k, call)
        count[k] = count.get(k, 0) + 1
    order = list(first)
    return [first[k] for k in sorted(first, key=lambda k: (-count[k] * (weight(first[k]) if weight else 1.0), order.index(k)))]


BOOK_MIN = 0.7          # en dessous (poids du schéma x philosophie), un jeu n'est pas dans le playbook du coordinateur (même seuil que le camp)


def _in_book(oc, calls):
    """Les appels du playbook du coordinateur ; pour un genre (course / passe) dont aucun tirage n'en fait partie, on garde ses tirages."""
    book = [c for c in calls if oc._taste("runs" if c.kind == "run" else "concepts", c.play) >= BOOK_MIN]
    return book + [c for c in calls if c.kind not in {b.kind for b in book}]


def _off_dict(c) -> dict:
    return {"personnel": c.personnel, "kind": c.kind, "play": c.play, "tag": c.tag or "", "formation": c.formation or "", "motion": c.motion or "",
            "label": (RUN_PLAYS if c.kind == "run" else PASS_CONCEPTS)[c.play].name}


def _def_dict(c) -> dict:
    return {"personnel": c.personnel, "coverage": c.coverage, "blitz": c.blitz, "tags": list(c.tags), "press": bool(c.press), "front": c.front if c.front != "base" else None, "show": bool(c.show),
            "label": COVERAGES[c.coverage].name, "detail": c.personnel + (f" · {BLITZES[c.blitz].name}" if c.blitz in BLITZES and c.blitz != "none" else "")}


def offense(game, s, n: int = 4, me: str = None) -> List[dict]:
    """`n` jeux différents, avec au moins une course et une passe, et jamais deux fois le même concept (droite et gauche comptent pour un)."""
    me = me or game.offense
    them = game.teams[game.other(me)]
    oc = _copy(game.ai_off[me], me, len(game.events), game.clock, s.down, s.distance, s.yard_line)
    side = game._side_strength(game.teams[me])
    known = lambda c: oc._known(c.play) ** 2                      # au carré : la maîtrise départage nettement
    ranked = _ranked(_in_book(oc, [oc.call(s, game.tend[me], them.name, them.dc, side) for _ in range(DRAWS)]), lambda c: c.play, known)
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
    return [_off_dict(c) for c in out]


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
    return [_def_dict(c) for c in out]


def _strip(calls):
    return [{k: v for k, v in e.items() if k not in ("label", "detail")} for e in calls]


def _fill(ranked, n, *keys):
    """`n` appels parmi `ranked` : d'abord un par famille (keys[0]), puis on accepte des variantes de plus en plus proches."""
    out = []
    for key in keys:
        for c in ranked:
            if len(out) < n and c not in out and key(c) not in {key(o) for o in out}:
                out.append(c)
    return out


def _offense_box(game, s, n: int, me: str) -> List[dict]:
    """Case d'attaque : le mélange course / passe du coordinateur dans cette situation, des concepts tous différents, puis des variantes (l'autre côté, l'autre tracé)."""
    them = game.teams[game.other(me)]
    oc, side = _copy(game.ai_off[me], me, "sheet", s.down, s.distance, s.yard_line), game._side_strength(game.teams[me])
    calls = [oc.call(s, game.tend[me], them.name, them.dc, side) for _ in range(DRAWS + 14 * n)]
    share = min(0.7, max(0.2, sum(c.kind == "run" for c in calls) / len(calls)))
    long = s.down >= 3 and s.distance >= 8                     # 3e / 4e et long : on ne court pas, sauf un draw
    concept, runs = lambda c: concepts.PLAY_CONCEPT.get(c.play, c.play), max(1, round(share * n))
    if long:
        calls = [c for c in calls if c.kind == "pass" or c.play == "draw"]
        runs = int(any(c.kind == "run" for c in calls))
    strict = 0.2 if s.down >= 3 else 0.6                      # une passe trop courte ou trop longue pour la distance recule, surtout au 3e essai
    book, known = _in_book(oc, calls), lambda c: oc._known(c.play) ** 2 * (strict ** _depth_gap(c.play, s.distance) if c.kind == "pass" else 1.0)
    out = []
    for kind, k in (("run", runs), ("pass", n - runs)):
        out += _fill(_ranked([c for c in book if c.kind == kind], lambda c: c.play, known), k, concept, lambda c: c.play)
    order = {id(c): i for i, c in enumerate(_ranked(book, lambda c: c.play, known))}
    return [_off_dict(c) for c in sorted(out, key=lambda c: order.get(id(c), 999))]


def _defense_box(game, s, off_personnel: str, n: int, me: str) -> List[dict]:
    them = game.other(me)
    dc = _copy(game.ai_def[me], me, "sheet", s.down, s.distance, s.yard_line)
    calls = [dc.call(s, off_personnel, game.tend[me], them, game.teams[them].oc) for _ in range(DRAWS + 14 * n)]
    ranked = _ranked(calls, lambda c: (c.personnel, c.coverage, c.blitz, c.front))
    blitzes = _fill([c for c in ranked if c.blitz != "none"], max(1, round(0.3 * n)), lambda c: c.blitz)          # une vraie part de pression, même chez un coordinateur prudent
    base = _fill([c for c in ranked if c.blitz == "none"], n - len(blitzes), lambda c: c.coverage, lambda c: (c.coverage, c.personnel), lambda c: (c.coverage, c.personnel, c.front))
    return [_def_dict(c) for c in sorted(base + blitzes, key=ranked.index)]


def sheet(game, me: str, side: str = "offense") -> dict:
    """
    La play calling sheet que votre coordinateur écrirait pour ce match : {situation: [jeux]}, assez fournie pour tenir tout le match (callsheet.DEFAULT).
    En défense, face au personnel le plus courant de la situation.
    """
    from FootballEngine import callsheet
    out = {}
    for key, (down, distance, yard) in callsheet.TYPICAL.items():
        s, n = dataclasses.replace(game.state(), quarter=1, clock=900, diff=0, down=down, distance=distance, yard_line=yard), callsheet.DEFAULT[side][key]
        out[key] = _strip(_offense_box(game, s, n, me) if side == "offense" else _defense_box(game, s, {"2nd_short": "12", "3rd_short": "12", "goal_line": "22"}.get(key, "11"), n, me))
    return out


NH_CALLS, AUDIBLES = 8, 6             # sans huddle et à la ligne, on ne crie pas tout le playbook : quelques jeux répétés
_DEPTHS = {"short": 0, "intermediate": 1, "deep": 2}


def _depth_gap(play: str, distance: int) -> int:
    """Écart entre la profondeur du concept et ce qu'il faut gagner (0 : pile dans la zone utile)."""
    want = 0 if distance <= 4 else 1 if distance <= 12 else 2
    return abs(_DEPTHS.get(PASS_CONCEPTS[play].depth, 1) - want)


def no_huddle(game, s, me: str) -> List[dict]:
    """
    Les jeux qu'on peut appeler sans huddle : le paquet no huddle, avec le personnel déjà sur le terrain, les plus utiles à cette distance d'abord.
    Un paquet écrit par le joueur est montré en entier ; celui du staff est réduit à NH_CALLS jeux : 3 courses au plus, et toujours une passe courte, une moyenne et une longue.
    """
    from FootballEngine.nohuddle import BASIC
    pack = game._nh_package(game.teams[me])
    forced = bool(getattr(game.teams[me], "nh_package", None))
    last = game._last_snap
    onfield = last[1] if last and last[0] == me else "11"
    runs = [p for p in pack if p in RUN_PLAYS]
    passes = sorted((p for p in pack if p in PASS_CONCEPTS and (forced or p not in BASIC)), key=lambda p: _depth_gap(p, s.distance))       # tri stable : l'ordre du staff départage
    if not forced:
        runs = runs[:2 if s.down >= 3 and s.distance >= 7 else 3]
        rank = {d: [p for p in passes if PASS_CONCEPTS[p].depth == d] for d in _DEPTHS}                  # deux jeux par profondeur d'abord : un court, un moyen et un long restent possibles
        passes = sorted(passes, key=lambda p: rank[PASS_CONCEPTS[p].depth].index(p) >= 2)[:NH_CALLS - len(runs)]
        missing = [p for p in BASIC if p in pack and all(PASS_CONCEPTS[x].depth != PASS_CONCEPTS[p].depth for x in passes)]       # une passe générique pour chaque profondeur absente
        passes = passes[:NH_CALLS - len(runs) - len(missing)] + missing
    out = []
    for kind, plays in (("pass", passes), ("run", runs)):
        for play in plays:
            for pers in dict.fromkeys((onfield, "11")):
                call = ai_mod.OffCall(pers, kind, play, None, None, None)
                try:
                    ai_mod.validate_off_call(call)
                except ValueError:
                    continue
                if kind == "run" and not (AU._run_ok(RUN_PLAYS[play], pers) or forced and OFF_PERSONNEL[pers].rb >= RUN_PLAYS[play].min_rb):
                    continue
                out.append(_off_dict(call))
                break
    return out


def audibles(game, call, me: str) -> List[dict]:
    """
    Les jeux que le quarterback peut crier à la ligne : la feuille d'audibles (la vôtre, sinon celle du staff), complétée par le paquet no huddle,
    seulement ceux qui se jouent avec ce personnel et cette formation. AUDIBLES au plus, avec des courses et des passes.
    """
    from FootballEngine.nohuddle import BASIC
    team = game.teams[me]
    rows = [(r["kind"], r["play"]) for r in game._audible_sheet(team, "offense")]
    rows += [("run" if p in RUN_PLAYS else "pass", p) for p in game._nh_package(team) if p not in BASIC]
    rows += [("pass", p) for p in BASIC] + [("run", p) for p in ("inside_center", "outside_left", "outside_right", "draw")]
    out = {"run": [], "pass": []}
    for kind, play in dict.fromkeys(rows):
        if play == call.play or play not in (RUN_PLAYS if kind == "run" else PASS_CONCEPTS) or kind == "run" and not AU._run_ok(RUN_PLAYS[play], call.personnel):
            continue
        try:
            ai_mod.validate_off_call(ai_mod.OffCall(call.personnel, kind, play, None, None, None))
        except ValueError:
            continue
        if kind == call.kind and call.formation and not ai_mod.formation_allowed(call.formation, call.personnel, kind):
            continue
        if concepts.PLAY_CONCEPT.get(play, play) in {concepts.PLAY_CONCEPT.get(x, x) for x in out[kind]} and len(out[kind]) >= 2:
            continue
        out[kind].append(play)
    n_run = min(len(out["run"]), max(2, AUDIBLES - len(out["pass"])))
    picked = [("run", p) for p in out["run"][:n_run]] + [("pass", p) for p in out["pass"][:AUDIBLES - n_run]]
    return [{"kind": k, "play": p, "label": (RUN_PLAYS if k == "run" else PASS_CONCEPTS)[p].name} for k, p in picked]
