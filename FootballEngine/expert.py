"""
L'expert : un contrôleur scripté qui joue comme un bon joueur humain, avec ce que l'interface montre (tendances de la défense adverse, carnet de la défense sur nos
procédures, maîtrise des jeux, force de notre ligne, notre film de la semaine). Il n'utilise aucune note cachée de l'adversaire.

Il sert à mesurer ce que valent les décisions : même équipe, même staff, même moteur, l'expert contre l'IA (voir balance.md). Chaque levier s'éteint à part
(`levers`) pour savoir lequel rapporte.

    fit        le jeu de passe qui bat les couvertures attendues (et le blitz), sans bruit, avec le tag « beater » qui correspond
    look       ne rejoue pas ce que le carnet de la défense attend de la procédure (formation + motion) : il sort autre chose
    run        course vers le côté fort de la ligne, counter quand les courses vont d'un seul côté, draw contre un blitz attendu, play-action quand la course fait peur
    fourth     4e essai : points attendus (aller chercher, field goal ou punt) au lieu de la règle du head coach
    audible    au pré-snap, il lit la coquille de la défense (1 ou 2 safeties hauts, press, boîte chargée) et change le jeu si l'autre vaut nettement mieux
    mix        varie ses appels : après plusieurs jeux du même type (course / passe) ou du même détail (côté, profondeur), il sort l'autre, car la défense mise sur ses habitudes
    dtag       focus en match de la défense : course ou passe (et le détail) d'après la situation et les habitudes de l'attaque, sur chaque jeu où la lecture est nette
    dtag2      idem, avec le 2e tag (intérieur, court) quand la lecture est très nette
    matchups   man to man : le meilleur corner sur le meilleur receveur adverse (moteur 2D seulement)
"""
import json
import math
import os
import random
from typing import Optional

from FootballEngine import ai as ai_mod
from FootballEngine import looks as LK
from FootballEngine.ai import OffCall
from FootballEngine.playbook import COVERAGES, PASS_CONCEPTS, RUN_PLAYS

PRIORS = {}
PRIORS_2D = {}
try:                                  # rendement moyen de chaque jeu (yards par jeu, part de premiers essais, pertes de balle) : ce qu'un joueur apprend en jouant
    with open(os.path.join(os.path.dirname(__file__), "expert_priors.json"), encoding="utf-8") as _f:
        PRIORS = json.load(_f)
except OSError:
    pass
try:
    with open(os.path.join(os.path.dirname(__file__), "expert_priors_2d.json"), encoding="utf-8") as _f:
        PRIORS_2D = json.load(_f)
except OSError:
    PRIORS_2D = PRIORS
YD_PER_FIT = 0.136             # yards par point de « fit » (mesuré sur des matchs IA contre IA)
FD_VALUE, TO_COST = 4.0, 30.0  # valeur d'un premier essai et coût d'une perte de balle, en yards
TEMPERATURE = 0.6              # yards : l'expert varie entre les jeux presque équivalents (sinon le carnet de la défense le lit)
ALL = ("fit", "look", "run", "fourth", "matchups", "audible")
CONVERT = {1: .68, 2: .58, 3: .51, 4: .46, 5: .42, 6: .38, 7: .35, 8: .32, 9: .29, 10: .27}
FIT_WEIGHT = 2.0               # même poids que l'IA : points de « fit » d'un concept contre la couverture attendue
THREAT_WEIGHT = 2.5            # play-action : bonus par unité de menace de la course au-dessus de 1
AUDIBLE_YARDS = 0.5            # gain minimal (yards par jeu) pour changer de jeu à la ligne : le QB peut aussi oublier l'audible
MIX_WINDOW, MIX_KIND, MIX_DETAIL, MIX_PROB = 6, 0.67, 0.84, 0.6      # variété : sur les 6 derniers jeux, 4 du même type ou 5 du même détail déclenchent un changement
TAG_MARGIN = 0.07            # écart à 50 % à partir duquel la lecture course / passe est assez nette pour taguer
COUNTER_SHARE = 0.67           # part des dernières courses du même côté à partir de laquelle on sort le counter
SIDE_EDGE = 2.0                # écart de force entre les deux côtés de la ligne à partir duquel on court du côté fort


def prior_value(play_id: str, engine: str = "abstract") -> Optional[float]:
    p = (PRIORS_2D if engine == "2d" else PRIORS).get(play_id)
    return None if p is None else p["ypp"] + FD_VALUE * p["fd"] - TO_COST * p["to"]


def _mirror(play_id: str) -> Optional[str]:
    if play_id.endswith("_left"):
        other = play_id[:-5] + "_right"
    elif play_id.endswith("_right"):
        other = play_id[:-6] + "_left"
    else:
        return None
    return other if other in RUN_PLAYS else None


def _ep(yard_line: float) -> float:
    """Points attendus d'une possession qui commence à `yard_line` yards de son en-but (approximation linéaire)."""
    y = min(100.0, yard_line)
    return 0.054 * y - 1.1 if y < 80 else 3.2 + (y - 80) * 0.147


class Expert:
    def __init__(self, team: str, levers=ALL):
        self.team, self.levers = team, set(levers)
        self._set_up = False
        self.rng = random.Random(hash(team) & 0xFFFF)
        if levers and ("audible" in levers or "audible_none" in levers):
            self.presnap = self._presnap                           # avoir la main au pré-snap coupe les audibles automatiques du staff

    # ------------------------------------------------------------------ attaque
    def offense_call(self, s, game):
        if not (self.levers & {"fit", "look", "run", "mix"}):
            return None
        team = self.team
        self.engine = getattr(game, "engine", "abstract")
        off_t, def_name = game.teams[team], game.other(team)
        def_t = game.teams[def_name]
        ai = game.ai_off[team]
        tend = game.tend[team]
        side = game._side_strength(off_t)
        info = self._read(game, s, tend, def_name, def_t)
        base = ai.call(s, tend, def_name, def_t.dc, side)
        best = self._improve(game, s, base, ai, info, side)
        if "mix" in self.levers:
            best = self._mix(game, s, best, ai, tend, def_name, def_t, side, info)
        if "look" in self.levers:
            best = self._avoid_repeat(game, s, best, ai, tend, def_name, def_t, side, info)
        try:
            ai_mod.validate_off_call(best)
        except ValueError:
            return base
        return best

    def _detail(self, call):
        if call.kind == "run":
            return RUN_PLAYS[call.play].gap if call.play in RUN_PLAYS else None
        return PASS_CONCEPTS[call.play].depth if call.play in PASS_CONCEPTS else None

    def _mix(self, game, s, best, ai, tend, def_name, def_t, side, info):
        """Un joueur qui a couru trois fois de suite lance : il garde la part de chaque type et de chaque détail proche de ce qu'une défense ne peut pas miser dessus."""
        hist = self.__dict__.setdefault("_hist", [])
        if best.kind in ("run", "pass") and best.play not in ("qb_sneak",) and s.distance > 1 and len(hist) >= MIX_WINDOW:
            recent = hist[-MIX_WINDOW:]
            kind_share = sum(k == best.kind for k, _ in recent) / MIX_WINDOW
            detail_share = sum(k == best.kind and d == self._detail(best) for k, d in recent) / MIX_WINDOW
            if (kind_share >= MIX_KIND or detail_share >= MIX_DETAIL) and self.rng.random() < MIX_PROB:
                want_kind_change = kind_share >= MIX_KIND
                for _ in range(10):
                    alt = ai.call(s, tend, def_name, def_t.dc, side)
                    if alt.kind not in ("run", "pass") or alt.play in ("qb_sneak",):
                        continue
                    if want_kind_change and alt.kind == best.kind:
                        continue
                    if not want_kind_change and (alt.kind != best.kind or self._detail(alt) == self._detail(best)):
                        continue
                    alt = self._improve(game, s, alt, ai, info, side)
                    try:
                        ai_mod.validate_off_call(alt)
                    except ValueError:
                        continue
                    best = alt
                    break
        if best.kind in ("run", "pass"):
            hist.append((best.kind, self._detail(best)))
        return best

    def _read(self, game, s, tend, def_name, def_t):
        exp_cov = ai_mod.expected_coverage(tend, def_name, def_t.dc, 1.0)
        blitz_obs, nb = tend.blitz_rate(def_name, s.down)
        blitz = (blitz_obs * nb + 0.2 + 0.3 * def_t.dc.blitz / 100 * 3) / (nb + 3) if nb else 0.2 + 0.3 * def_t.dc.blitz / 100
        return {"cov": exp_cov, "blitz": blitz, "threat": game._run_threat(self.team, def_name)}

    def _improve(self, game, s, call, ai, info, side):
        if call.kind == "pass" and "fit" in self.levers:
            return self._best_pass(s, call, ai, info)
        if call.kind == "run" and "run" in self.levers:
            return self._best_run(game, s, call, info, side)
        return call

    def _best_pass(self, s, call, ai, info):
        concept = PASS_CONCEPTS.get(call.play)
        if concept is None:
            return call
        cands = [c for c in PASS_CONCEPTS.values() if c.depth == concept.depth and not c.trick and c.read_labels == ()]

        def value(c):
            base = prior_value(c.id, self.engine)
            if base is None:
                return -99.0
            fit = sum(c.fit.get(cid, 0.0) * info["cov"].get(cid, 0.0) for cid in COVERAGES) * FIT_WEIGHT + c.fit_blitz * info["blitz"]
            if c.play_action:
                fit += THREAT_WEIGHT * (info["threat"] - 1.0)
            known = max(0.2, ai._known(c.id))
            return base + YD_PER_FIT * fit + 2.0 * math.log(max(0.05, known * ai_mod.situation_mult("pass", c.id, s)))
        scores = [value(c) for c in cands]
        if not scores or max(scores) < -50:
            return call
        top = max(scores)
        weights = [math.exp((v - top) / TEMPERATURE) for v in scores]
        best = self.rng.choices(cands, weights)[0]
        formation = call.formation
        if best.play_action and formation in ("empty",):
            formation = "shotgun"
        tag = self._tag(info, call.tag)
        return OffCall(call.personnel, "pass", best.id, tag, formation, call.motion, call.no_huddle, None, call.strength)

    @staticmethod
    def _tag(info, current):
        if info["blitz"] > 0.33:
            return "blitz_beater"
        cov = info["cov"]
        best = max(ai_mod.COVERAGE_BEATER, key=lambda c: cov.get(c, 0.0))
        if cov.get(best, 0.0) >= 0.34:
            return ai_mod.COVERAGE_BEATER[best]
        man = sum(v for c, v in cov.items() if COVERAGES[c].family == "man")
        return "man_beater" if man > 0.5 else "zone_beater"

    def _best_run(self, game, s, call, info, side):
        play = RUN_PLAYS.get(call.play)
        if play is None or call.play == "qb_sneak" or s.distance <= 1:
            return call
        pick = call.play
        recent = [RUN_PLAYS[e.offense_call["play"]].side for e in game._own_runs(self.team)[-6:] if RUN_PLAYS[e.offense_call["play"]].side in ("left", "right")]
        if s.distance > 2 and len(recent) >= 3:
            for want in ("left", "right"):                       # courses d'un seul côté : le counter part de l'autre
                if sum(x == want for x in recent) / len(recent) >= COUNTER_SHARE:
                    cand = "counter_" + ("left" if want == "right" else "right")
                    if cand in RUN_PLAYS:
                        pick = cand
        if pick == call.play and info["blitz"] > 0.33 and s.down >= 2 and 3 <= s.distance <= 9 and "draw" in RUN_PLAYS:
            pick = "draw"
        if pick == call.play and play.side in ("left", "right"):                       # côté fort de la ligne
            other = "right" if play.side == "left" else "left"
            if side.get(other, 0.0) - side.get(play.side, 0.0) > SIDE_EDGE and _mirror(call.play):
                pick = _mirror(call.play)
        if pick == call.play:
            return call
        old, new = prior_value(call.play, self.engine), prior_value(pick, self.engine)
        if old is not None and new is not None and new < old - 0.4:
            return call
        return OffCall(call.personnel, "run", pick, None, call.formation, call.motion, call.no_huddle, None, call.strength)

    def _avoid_repeat(self, game, s, call, ai, tend, def_name, def_t, side, info):
        """Le carnet de la défense : si elle attend CE jeu de cette procédure, on sort autre chose (elle mise et se trompe : points pour l'attaque)."""
        for attempt in range(10):
            look = LK.key(LK.formation_id(call.formation), call.motion)
            found = LK.read(game.tend[def_name].looks[self.team].get(look), def_t.dc.gameplanning)
            if not found:
                return call
            played = LK.entry(call.kind, call.play)
            if played != f"{found['kind']}|{found['detail']}|{found['play']}":
                return call
            nxt = self._improve(game, s, ai.call(s, tend, def_name, def_t.dc, side), ai, info, side)
            call = nxt
        return call

    # ------------------------------------------------------------------ défense
    def defense_call(self, s, off_personnel, game):
        if "matchups" in self.levers and not self._set_up:
            self._set_up = True
            corners, receivers = game.matchup_choices(self.team)
            game.set_matchups(self.team, list(zip([p.id for p in corners[:2]], [p.id for p in receivers[:2]])))
        if "dtag" in self.levers or "dtag2" in self.levers:
            return self._defense_tags(s, off_personnel, game)
        return None                                                    # le reste : l'IA (elle garde le carnet)

    def _defense_tags(self, s, off_personnel, game):
        opp = game.other(self.team)
        call = game.ai_def[self.team].call(s, off_personnel, game.tend[self.team], opp, game.teams[opp].oc)
        p = call.pass_est
        tags = (None, None)
        if p >= 0.5 + TAG_MARGIN:
            tags = ("pass", "short" if "dtag2" in self.levers and p >= 0.72 and s.distance <= 7 else None)
        elif p <= 0.5 - TAG_MARGIN:
            tags = ("run", "inside" if "dtag2" in self.levers and p <= 0.30 else None)
        call.tags = tags
        return call

    # ------------------------------------------------------------------ 4e essai
    def fourth_down(self, s, info, game):
        if "fourth" not in self.levers:
            return None
        y, d = s.yard_line, s.distance
        p_go = CONVERT.get(min(d, 10), max(0.1, 0.27 - 0.02 * (d - 10)))
        gain = d + 4
        ep_fail = -_ep(100 - y)
        go = p_go * _ep(min(99, y + gain)) + (1 - p_go) * ep_fail
        fg_ok = info["fg_distance"] <= 58
        pfg = info["fg_probability"]
        fg = (pfg * (3.0 - _ep(25)) + (1 - pfg) * -_ep(100 - max(y - 7, 20))) if fg_ok else -9.0
        punt = -_ep(100 - min(y + 38, 80)) if y < 62 else -_ep(20)
        late = s.quarter == 4 and s.diff < 0 and s.clock < 600
        if late:
            go += 0.9 * (1 - math.exp(-(600 - s.clock) / 300.0))
        if s.quarter == 4 and s.diff > 0 and s.clock < 240:
            go -= 1.0
        if y < 30 and not late:
            go = -9.0                                                  # jamais dans ses 30 yards sans y être obligé
        best = max((go, "go"), (fg, "fg"), (punt, "punt"))
        return best[1]

    # ------------------------------------------------------------------ pré-snap
    @staticmethod
    def _shell(look, los):
        """Ce que l'attaque lit sur la ligne : safeties hauts, corners au press, joueurs dans la boîte."""
        sc = look["scale"]
        fr = look["frames"][0]
        deep = box = press = 0
        for i, p in enumerate(look["players"]):
            if p["team"] != "D":
                continue
            depth = fr[2 * i] / sc - los
            if p["group"] == "S" and depth >= 9.0:
                deep += 1
            if p["group"] in ("DL", "LB") and depth <= 4.5 or (p["group"] == "S" and depth <= 4.5):
                box += 1
            if p["group"] == "CB" and depth <= 2.5:
                press += 1
        return deep, box, press

    def _presnap(self, s, call, look, game):
        if "audible" not in self.levers or call.kind not in ("run", "pass") or call.custom is not None:
            return None
        deep, box, press = self._shell(look, look["los"])
        if deep >= 2:
            cov = {"cover_2": .35, "cover_4": .35, "two_man": .12, "cover_3": .18}
        elif deep == 1:
            cov = {"cover_1": .40, "cover_3": .60}
        else:
            cov = {"cover_1": .5, "cover_0": .5} if "cover_0" in COVERAGES else {"cover_1": 1.0}
        if press >= 2:
            cov = {k: (v * 2.0 if COVERAGES[k].family == "man" else v * 0.5) for k, v in cov.items() if k in COVERAGES}
        tot = sum(cov.values()) or 1.0
        cov = {k: v / tot for k, v in cov.items() if k in COVERAGES}
        eng = getattr(game, "engine", "abstract")
        ai = game.ai_off[self.team]
        info = {"cov": cov, "blitz": 0.45 if box >= 8 and deep >= 1 and press == 0 else 0.15, "threat": game._run_threat(self.team, game.other(self.team))}

        def fitpts(pc):
            return sum(pc.fit.get(k, 0.0) * v for k, v in cov.items()) * FIT_WEIGHT + pc.fit_blitz * info["blitz"]
        cur_pc = PASS_CONCEPTS.get(call.play) if call.kind == "pass" else None
        if cur_pc is not None:                                         # même profondeur : le concept qui bat le mieux la coquille vue
            best, gain = None, AUDIBLE_YARDS
            for c in PASS_CONCEPTS.values():
                if c.depth != cur_pc.depth or c.trick or c.read_labels or c.id == cur_pc.id or (c.play_action and call.formation == "empty"):
                    continue
                if prior_value(c.id, eng) is None or prior_value(c.id, eng) < (prior_value(cur_pc.id, eng) or 0.0) - 0.3 or ai._known(c.id) < 0.9:
                    continue
                g = YD_PER_FIT * (fitpts(c) - fitpts(cur_pc))
                if g > gain:
                    best, gain = c, g
            if best is not None:
                return OffCall(call.personnel, "pass", best.id, self._tag(info, None), call.formation, call.motion, strength=call.strength)
        if call.kind == "run" and box >= 8 and s.distance >= 4:        # boîte chargée : on lance
            cands = [c for c in PASS_CONCEPTS.values() if c.depth == "short" and not c.trick and not c.read_labels and not c.play_action and prior_value(c.id, eng)]
            if cands:
                c = max(cands, key=lambda c: prior_value(c.id, eng) + YD_PER_FIT * fitpts(c))
                return OffCall(call.personnel, "pass", c.id, self._tag(info, None), call.formation, call.motion, strength=call.strength)
        if call.kind == "pass" and box <= 5 and 1 < s.distance <= 6 and deep >= 2:       # deux safeties hauts et boîte vide : on court
            return OffCall(call.personnel, "run", "inside_center" if s.distance <= 3 else "outside_left", None, call.formation, call.motion, strength=call.strength)
        return None
