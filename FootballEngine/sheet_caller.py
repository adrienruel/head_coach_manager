"""
Le coordinateur appelle depuis la play calling sheet. La feuille dit QUOI appeler dans chaque situation ; ici le coordinateur choisit LEQUEL, avec ce qu'il sait au bord du terrain :
le score, le chrono, la distance exacte, ce que l'adversaire a montré, ce que ses joueurs maîtrisent, et ce qui a déjà été appelé.

Ses goûts à lui (schéma, philosophie) ne comptent pas : la feuille est celle du joueur. Un bon coordinateur trie finement, un mauvais appelle presque au hasard.
Les poids se calculent sans tirage : le même calcul sert à jouer (un tirage) et à classer la feuille à l'écran.
"""
import copy
import math
import random
from typing import List, Optional

from FootballEngine import ai as A
from FootballEngine.playbook import BLITZES, COVERAGES, CUSTOM_COVERAGES, CUSTOM_FRONTS, DEF_FRONTS, DEPTHS, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS

ONE_WAY = 0.88              # au-delà, la situation impose la course ou la passe : si la case n'en a aucune, le coordinateur appelle lui-même
REPEAT = 0.35               # un jeu déjà appelé dans le match perd de l'intérêt (la défense l'a vu)
LIGHTNESS = {"4-3": -1.0, "3-4": -1.0, "nickel": 0.5, "3-3-5": 0.5, "dime": 1.5}


def _sharp(quality: float) -> float:
    """Finesse du tri selon la note du coordinateur : 0,35 (il appelle presque au hasard) à 1,25."""
    return A.clip(0.35 + 0.9 * (quality - 40.0) / 55.0, 0.35, 1.25)


def _odds(p: float) -> float:
    return p / (1.0 - p)


# ----------------------------------------------------------------------------- attaque
def _depth_shape(s) -> dict:
    """Profondeurs de passe que la situation favorise (mêmes règles que le coordinateur libre, sans ses goûts)."""
    w = {"short": 1.0, "intermediate": 1.0, "deep": 1.0}
    w.update(A.distance_depths(s))
    if s.quarter in (2, 4) and s.clock < 40 and s.diff < 0:
        w["deep"] *= 1.8
    if s.yard_line >= 80:
        w["deep"] *= 0.35 if s.yard_line < 95 else 0.1
    elif s.yard_line <= 10:
        w["deep"] *= 0.6
    return w


def _body_mult(call, s, mode: Optional[str]) -> float:
    """Personnel : lourd sur les yards courts et pour tenir le ballon, léger quand il faut gagner du terrain vite."""
    p = OFF_PERSONNEL[call.personnel]
    heavy = p.wr <= 2
    if call.kind == "run" and (s.distance <= 2 or mode == "milk"):
        return 1.5 if heavy else 0.8
    if mode == "hurry":
        return 0.4 if heavy else 1.2
    return 1.0


def _depth_mix(calls, raw, shape, taste: float):
    """
    La profondeur se choisit avant le jeu : un bon concept long ne fait pas lancer long à chaque passe. La part de chaque profondeur est à mi-chemin entre celle
    d'un coordinateur (sa philosophie, la situation) et la place qu'elle a sur la feuille ; dans la profondeur, les poids disent quel jeu. Modifie `raw`.
    """
    of = {i: PASS_CONCEPTS[c.play].depth for i, c in enumerate(calls) if c.kind == "pass" and c.play in PASS_CONCEPTS}
    if not of:
        return
    bias = (taste - 50.0) / 100.0
    norm = {"short": A.PASS_DEPTHS["short"] - A.DEPTH_TASTE * bias, "intermediate": A.PASS_DEPTHS["intermediate"], "deep": max(0.02, A.PASS_DEPTHS["deep"] + A.DEPTH_TASTE * bias)}
    share = {d: math.sqrt(norm[d] * shape[d] * list(of.values()).count(d) / len(of)) for d in set(of.values())}
    total = {d: sum(raw[i] for i in of if of[i] == d) for d in share}
    for i, d in of.items():
        raw[i] *= share[d] / total[d]


def offense_weights(game, me: str, s, calls: List) -> Optional[List[float]]:
    """Probabilité que le coordinateur donne à chaque appel de la case ; None : la case n'a rien pour cette situation (que des courses, et il faut lancer)."""
    oc, tend, them = game.ai_off[me], game.tend[me], game.teams[game.other(me)]
    side = game._side_strength(game.teams[me])
    q, mode = _sharp(oc.oc.play_calling), s.mode()
    exp_cov = A.expected_coverage(tend, them.name, them.dc, A.clip((oc.oc.gameplanning - 40.0) / 50.0, 0.0, 1.0))
    seen, n = tend.blitz_rate(them.name, s.down)
    blitz = (seen * n + 0.6 + 0.9 * them.dc.blitz / 100) / (n + 3)
    man = sum(v for c, v in exp_cov.items() if COVERAGES[c].family == "man")
    depth, called = _depth_shape(s), {}
    for e in game.events:
        if e.situation.offense == me and e.type in ("run", "pass", "sack"):
            called[e.offense_call.get("play")] = called.get(e.offense_call.get("play"), 0) + 1
    raw = []
    for c in calls:
        w = A.situation_mult(c.kind, c.play, s) * oc._plan_mult(c.play) * oc._known(c.play) * oc._nh_mult(c.play) * _body_mult(c, s, mode)
        if c.kind == "run":
            play = RUN_PLAYS[c.play]
            if s.distance <= 3 and c.play != "qb_sneak":
                w *= 1.5 if play.gap == "inside" else 0.6
            elif c.play == "qb_sneak" and s.distance > 1:
                w *= 0.05
            w *= math.exp(0.35 * side.get(play.side, 0.0) / 10.0)
        else:
            k = PASS_CONCEPTS[c.play]
            fit = A.FIT_WEIGHT * sum(max(-A.FIT_CAP, min(A.FIT_CAP, k.fit.get(cid, 0.0))) * v for cid, v in exp_cov.items()) + A.FIT_WEIGHT * max(-A.FIT_CAP, min(A.FIT_CAP, k.fit_blitz)) * blitz
            if c.tag == "blitz_beater":
                fit += 2.0 * (blitz - 0.30)
            w *= math.exp(0.5 * A.clip(fit, -3.0, 3.0))
        raw.append(max(1e-6, w) ** q / (1.0 + REPEAT * called.get(c.play, 0)))
    _depth_mix(calls, raw, depth, oc.oc.pass_depth)
    p_pass = A.situation_pass_prob(s, oc.oc.run_pass)
    total = {k: sum(w for c, w in zip(calls, raw) if c.kind == k) for k in ("run", "pass")}
    if (not total["pass"] and p_pass > ONE_WAY) or (not total["run"] and 1.0 - p_pass > ONE_WAY):
        return None
    if total["run"] and total["pass"]:
        return [w / total[c.kind] * (p_pass if c.kind == "pass" else 1.0 - p_pass) for c, w in zip(calls, raw)]
    return raw


# ----------------------------------------------------------------------------- défense
def defense_weights(game, me: str, s, off_personnel: str, calls: List, rng=None) -> List[float]:
    """Poids de chaque appel : passe attendue ou non (personnel vu, situation, tendances), yards à défendre, score et chrono, profondeurs que l'attaque aime."""
    dc = copy.copy(game.ai_def[me])
    if rng is not None:                                                        # classement à l'écran : l'erreur de lecture du coordinateur ne consomme pas le hasard du match
        dc.rng = rng
    them = game.teams[game.other(me)]
    tend, q = game.tend[me], _sharp(dc.dc.gameplanning)
    p = dc.estimate_pass(s, off_personnel, tend, them.name, them.oc)
    if s.down >= 3 and s.distance >= A.THIRD_FOCUS_FROM:
        p += A.THIRD_PASS_SHIFT * (1.0 - p)
    shares, n = tend.depth_shares(them.name)
    conf = n / (n + 12.0) * (0.4 + 0.6 * A.clip((dc.dc.gameplanning - 40.0) / 60.0, 0.0, 1.0)) if n else 0.0
    habit, share, n_detail = dc._habit(tend, them.name)
    leading_late = s.quarter == 4 and s.diff < 0 and s.clock < 300
    out = []
    for c in calls:
        w = math.exp(0.9 * (p - 0.5) * LIGHTNESS.get(c.personnel, 0.0))
        f = CUSTOM_FRONTS.get(c.front) or DEF_FRONTS.get(c.front or "base")
        w *= math.exp(0.45 * ((1.0 - p) * f.run + p * f.rush)) * dc._known(f"front:{f.id}")
        if f.id == "goal_line" and (s.yard_line < 95 or s.distance > 3):
            w *= 0.05
        cov = CUSTOM_COVERAGES.get(c.coverage) or COVERAGES[c.coverage]
        w *= dc._known(f"cov:{c.coverage}") * math.exp(A.DEPTH_ADAPT * conf * (A.depth_fit(cov, shares) if shares else 0.0))
        if cov.family == "man":
            w *= 1.35 if s.distance <= 3 else 1.0
        if s.distance >= 9 or leading_late:
            w *= {"cover_4": 1.8, "cover_2": 0.6, "man": 0.6}.get(c.coverage, 1.0)
        if c.blitz != "none":
            w *= math.exp(1.6 * (p - 0.5)) * (0.5 if leading_late else 1.0) * dc._known(f"blitz:{c.blitz}")
            if c.blitz in BLITZES and BLITZES[c.blitz].extra_rushers >= 3 and s.distance >= 9:
                w *= 0.6
        tag1, tag2 = c.tags or (None, None)
        if tag1:
            w *= math.exp(2.4 * ((p if tag1 == "pass" else 1.0 - p) - 0.5))
        if tag2:                                                               # tout miser sur un détail : seulement si l'attaque y revient (ou si la distance l'impose)
            seen = share * n_detail / (n_detail + 6.0) if habit == tag2 else 0.0
            wanted = tag2 == ("deep" if s.distance >= 12 else "short" if s.distance <= 4 else "intermediate") if tag2 in DEPTHS else s.distance <= 3 and tag2 == "inside"
            w *= 0.6 + 2.0 * seen + (0.4 if wanted else 0.0)
        out.append(max(1e-6, w) ** q)
    return out


def ranked(weights: List[float]) -> List[int]:
    return sorted(range(len(weights)), key=lambda i: (-weights[i], i))


def screen_rng(game, *key) -> random.Random:
    return random.Random("|".join(str(k) for k in ("sheet", len(game.events), game.clock, *key)))
