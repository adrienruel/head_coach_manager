"""
Match en direct : votre équipe est pilotée appel par appel depuis l'interface, l'IA joue l'autre camp.
En mode GM, le match se regarde seulement : le staff IA décide pour les deux équipes, l'interface avance action par action ou possession par possession.

Le match tourne dans un fil d'exécution (FootballEngine.Game) ; chaque fois que le moteur a besoin d'une décision (attaque, défense,
4e essai, temps mort) le fil s'arrête et expose la décision en attente. L'interface lit l'état (/api/live) et répond (/api/live_decide).
À la fin, les fichiers du match sont écrits comme pour un match simulé et un drapeau demande à la simulation de la semaine de ne pas le rejouer.
"""
import dataclasses
import threading
from typing import Optional

from FootballEngine import adapter, ai, callsheet, concepts, gameclock, kickoff_calls, punt_calls, recap, render_text, roster, season_tendencies, substitutions, team_settings, view2d
from FootballEngine.ai import DefCall, OffCall, validate_def_call, validate_off_call
from FootballEngine.game import Game
from FootballEngine.events import caught, fumble_roles
from FootballEngine.motions import MOTIONS
from FootballEngine import suggest
from FootballEngine import looks as LK
from FootballEngine.playbook import BLITZES, COVERAGES, DEF_PERSONNEL, FORMATIONS, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS, formation_allowed, DEF_FRONTS
from Game import boxscore, gameweek, memories, modes, super_bowl
from Game import traits
from Game import weather as WX
from Game.injury_draw import InjuryDraw

CURRENT: Optional["LiveMatch"] = None
WAIT_SECONDS = 20
HEADSET_SLACK = 2.0        # secondes de tolérance : un changement demandé juste avant la coupure du casque arrive un peu après


# « Skip to » : le staff dirige jusqu'à ce moment, puis vous reprenez la main
SKIPS = {"drive": "End of this drive", "my_ball": "My next possession", "red_zone": "Next red zone trip", "quarter": "End of the quarter", "half": "Halftime",
         "two_minute": "Two-minute warning", "fourth_quarter": "Start of the 4th quarter", "end": "End of the game"}


class LiveController:
    """Contrôleur donné à FootballEngine.Game : chaque méthode bloque jusqu'à votre réponse (None = laisser l'IA décider)."""

    def __init__(self, live):
        self.live = live

    def offense_call(self, s, game):
        if not self.live.script:                              # de base, l'attaque suit la play calling sheet (situations vides : on demande)
            call = callsheet.coordinator_pick(self.live.sheet, s, game, self.live.user)
            if call is not None:
                self.live.sheet_calls += 1
                return call
        me = game.offense
        them = game.other(me)
        burned = LK.labelled(LK.burned(game.tend[them].looks[me], game.teams[them].dc.gameplanning), me)      # ce que leur défense a lu chez vous
        ans = self.live.ask("offense", {"down": s.down, "distance": s.distance, "yard_line": s.yard_line, "clock_mode": game._clock_mode(), "burned": burned[:6],
                                        "nh_package": game._nh_package(game.teams[game.offense]), "nh_calls": suggest.no_huddle(game, s, me), "fg": game.field_goal_odds(me), "sheet": self._box(game, s, self.live.sheet, self.live.staff_sheet),
                                        "focus": self._focus(game, me, 0),
                                        "suggest": suggest.offense(game, s) if self.live.real and "offense" not in self.live.delegated else None})
        self._double(game, me, ans, "rushers")
        if ans is not None and ans.get("delay"):
            return OffCall("11", "delay", "delay", None, None)
        if ans is not None and ans.get("spike"):
            return OffCall("11", "spike", "spike", None, None)
        if ans is not None and ans.get("special"):                # field goal ou punt sans attendre la 4e tentative
            return OffCall("11", ans["special"], ans["special"], None, None)
        if ans is not None and ans.get("custom"):
            from Game import play_designer
            cp = play_designer.saved_play(self.live.club, ans["custom"])
            return None if cp is None else OffCall(cp.personnel, cp.kind, cp.play, None, cp.snap, cp.motion, ans.get("no_huddle"), cp)
        return None if ans is None else OffCall(ans["personnel"], ans["kind"], ans["play"], ans.get("tag") or None, ans.get("formation") or None, ans.get("motion") or None,
                                      ans["no_huddle"] if isinstance(ans.get("no_huddle"), bool) else None, strength=ans.get("strength") or None)

    def defense_call(self, s, off_personnel, game):
        them = game.offense
        me = game.other(them)
        burned = LK.labelled(LK.burned(game.tend[me].looks[them], game.teams[me].dc.gameplanning), them)      # votre carnet sur leur attaque
        ans = self.live.ask("defense", {"off_personnel": off_personnel, "down": s.down, "distance": s.distance, "yard_line": s.yard_line, "burned": burned[:6], "sheet": self._box(game, s, self.live.def_sheet, self.live.staff_def, off_personnel),
                                        "focus": self._focus(game, me, 1), "suggest": suggest.defense(game, s, off_personnel) if self.live.real and "defense" not in self.live.delegated else None})
        if ans is None:
            return None
        self._double(game, me, ans, "receivers")
        if ans.get("matchups") is not None:                                # qui couvre qui en man to man : reste jusqu'à nouvel ordre
            game.set_matchups(me, [(m["defender"], m["receiver"]) for m in ans["matchups"]])
        tags = ans.get("tags") or [None, None]
        return DefCall(ans["personnel"], ans["coverage"], ans.get("blitz") or "none", (tags[0] or None, tags[1] or None), bool(ans.get("press")), front=ans.get("front") or None, show=bool(ans.get("show")))

    @staticmethod
    def _focus(game, me, side):
        """Focus d'un jeu : les adversaires que l'on peut doubler (0 : rushers, 1 : receveurs) et ceux qui le sont déjà."""
        plan = game.plans.get(me)
        now = () if plan is None else plan.double_receivers if side else plan.double_rushers
        out = {"targets": [{"id": p.id, "name": p.name, "position": p.position} for p in game.double_targets(me)[side]], "double": list(now), "max": 2}
        if side:                                                           # défense : les corners que l'on peut accrocher à un receveur (man to man), et ce qui est déjà choisi
            out["defenders"] = [{"id": p.id, "name": p.name, "position": p.position} for p in game.matchup_choices(me)[0]]
            out["matchups"] = [{"defender": d, "receiver": r} for d, r in (plan.matchups if plan else ())]
            out["max_matchups"] = 3
        return out

    @staticmethod
    def _double(game, me, ans, what):
        """Joueurs doublés choisis avec l'appel : ils le restent jusqu'à nouvel ordre."""
        if ans is not None and ans.get("doubles") is not None:
            allowed = {p.id for group in game.double_targets(me) for p in group}
            game.set_doubles(me, **{what: [i for i in ans["doubles"] if i in allowed]})

    def _box(self, game, s, mine, staff, off_personnel=None):
        """La case du moment (la vôtre, sinon celle du staff), dans l'ordre où votre coordinateur la jouerait maintenant ; en défense, avec les bons joueurs face au personnel adverse."""
        for source, sheet in (("mine", mine), ("staff", staff)):
            box = callsheet.ranked_box(sheet, s, game, self.live.user, off_personnel)
            if box:
                return {**box, "from": source}
        return None

    def presnap(self, s, call, look, game):
        """Mode pré-snap : l'alignement de la défense est montré avant le snap ; on garde le jeu ou on change à la ligne (même personnel)."""
        self.live.headset_off = False
        if not self.live.presnap or self.live.expired or (self.live.real and "offense" in self.live.delegated):
            return None
        me = self.live.user
        view = view2d.look_view(look, me, game.other(me), s.down, s.distance, s.yard_line)
        seen = game.tend[me].shows[game.other(me)]                       # ce que cette défense a fait de ses blitz montrés
        ans = self.live.ask("presnap", {"down": s.down, "distance": s.distance, "yard_line": s.yard_line, "look": view,
                                        "show": {"count": len(look.get("shown") or []), "real": seen[0], "total": seen[1]},
                                        "call": {"personnel": call.personnel, "kind": call.kind, "play": call.play, "tag": call.tag,
                                                 "formation": call.formation},
                                        "audibles": suggest.audibles(game, call, me)})
        if self.live.headset_off:                                        # trop tard pour parler au QB : il lit la défense et choisit seul
            return None
        if ans is not None and isinstance(ans.get("adjust"), bool):      # blitz montré : vous décidez d'y croire ou non
            game.show_choice = ans["adjust"]
        if ans is None or ans.get("keep"):
            return None
        return OffCall(call.personnel, ans["kind"], ans["play"], ans.get("tag") or None, call.formation, strength=call.strength)

    def hold(self, what, look, game):
        """Les appels sont faits, le ballon n'est pas parti (horloge réelle) : l'écran met les équipes en place et le bouton Timeout reste ouvert."""
        lv = self.live
        if not lv.real or "timeout" in lv.delegated or what == "defense" and "defense" in lv.delegated:
            return
        them = game.other(lv.user) if what == "defense" else None
        s = game.state()
        lv.ask("set", {"what": what, "offense": game.offense, "down": s.down, "distance": s.distance, "yard_line": s.yard_line,
                       "look": view2d.look_view(look(), them, lv.user, s.down, s.distance, s.yard_line) if look and not (lv.auto or lv.skip_to) else None})

    def take_recall(self):
        r, self.live.recall = self.live.recall, False
        return r

    def headset_off(self):
        return self.live.headset_off

    def snap_elapsed(self):
        """Horloge réelle : secondes de play clock que vous avez laissé passer avant le snap (None : le rythme habituel du staff)."""
        return self.live.take_elapsed()

    def onside(self, game, kicking):
        """Coup d'envoi de votre équipe : en 2e mi-temps quand vous êtes mené, on vous propose l'onside kick (sinon coup d'envoi normal)."""
        diff = game.score[kicking] - game.score[game.other(kicking)]
        if game.overtime or game.quarter < 3 or diff >= 0:
            return None
        ans = self.live.ask("onside", {"diff": diff, "clock": game.clock, "quarter": game.quarter, "options": self._kicks(), "kick": kickoff_calls.advise(diff, game.quarter, game.clock),
                                       "expected": game._onside_wanted(kicking), "suggested": game._onside_wanted(kicking)})
        self._kick = (ans or {}).get("kick")                              # « pas d'onside » se répond en choisissant la frappe : on ne la redemande pas
        return None if ans is None else bool(ans["choice"])

    _kick = None

    @staticmethod
    def _kicks():
        return [{"id": k, "label": kickoff_calls.LABELS[k], "text": kickoff_calls.TEXT[k]} for k in kickoff_calls.CALLS]

    def kickoff_call(self, advice, game):
        """Coup d'envoi : full power ou placement kick. Rien à choisir quand la feuille joue toute seule, ni quand la réponse est venue avec l'onside."""
        kick, self._kick = self._kick, None
        if kick or not (self.live.real or self.live.script):
            return kick
        me = self.live.user
        ans = self.live.ask("kickoff", {"diff": game.score[me] - game.score[game.other(me)], "clock": game.clock, "quarter": game.quarter, "suggested": advice, "options": self._kicks()})
        return None if ans is None else ans["choice"]

    def halftime(self, game, team, diff):
        """Discours de mi-temps : calme, motivant ou dur (vous choisissez)."""
        ans = self.live.ask("halftime", {"diff": diff, "lead": round(float(game.teams[team].lead)), "quarter": 2})
        return None if ans is None else ans["choice"]

    def halftime_plan(self, game, team, report):
        """Ajustements de la mi-temps : nouveaux focus et joueurs à doubler pour la 2e mi-temps (None = le staff s'en charge, {"keep": True} = on ne change rien)."""
        from FootballEngine import gameplan
        ans = self.live.ask("halftime_plan", {**report, "offense_focus": gameplan.OFFENSE_FOCUS, "defense_focus": gameplan.DEFENSE_FOCUS,
                                              "max_focus": gameplan.MAX_FOCUS, "max_double": gameplan.MAX_DOUBLE})
        return ans

    def fourth_down(self, s, options, game):
        ans = self.live.ask("fourth", {**options, "distance": s.distance, "yard_line": s.yard_line, "diff": s.diff})
        return None if ans is None else ans["choice"]

    def penalty(self, info, game):
        """Faute de l'attaque adverse : vous acceptez la pénalité (l'action est rejouée) ou vous la refusez (l'action compte)."""
        s = game.state()
        ans = self.live.ask("penalty", {**info, "offense": game.offense, "down": s.down, "distance": s.distance, "yard_line": s.yard_line})
        return None if ans is None else ans["choice"]

    def punt_call(self, side, advice, game):
        """Punt : votre appel (dégager, ou recevoir). Rien à choisir quand la feuille joue toute seule."""
        if not (self.live.real or self.live.script):
            return None
        s = game.state()
        ans = self.live.ask("punt_call", {"side": side, "suggested": advice, "down": s.down, "distance": s.distance, "yard_line": s.yard_line,
                                          "options": [{"id": k, "label": punt_calls.LABELS[k], "text": punt_calls.TEXT[side][k]} for k in (punt_calls.PUNT if side == "punt" else punt_calls.RETURN)]})
        return None if ans is None else ans["choice"]

    def staff_timeouts(self):
        """Les temps morts ne sont pas à vous (coordinateur, délégation) ou vous laissez le staff finir : le head coach les demande."""
        return "timeout" in self.live.delegated or self.live.auto or self.live.skip_to is not None

    def timeout(self, s, game):
        if self.staff_timeouts():
            return ai.staff_timeout(game, self.live.user) or None      # None : la règle habituelle de l'IA
        if not ((s.quarter == 4 and s.clock <= 420) or (s.quarter == 2 and s.clock <= 130)):
            return False                                    # pas de question hors fin de mi-temps / de match
        ans = self.live.ask("timeout", {"clock": s.clock})
        return None if ans is None else bool(ans["choice"])


class Abandoned(Exception):
    """La partie a été quittée pendant ce match : il s'arrête là, sans rien écrire."""


class SpectatorController:
    """Mode GM : ne décide rien, marque seulement une pause avant chaque action (seule méthode définie, le reste reste à l'IA)."""

    def __init__(self, live):
        self.live = live

    def offense_call(self, s, game):
        self.live.watch(game.offense)
        return None


class LiveMatch:
    dropped = False                                          # partie quittée en plein match (voir abandon)

    def __init__(self, save, game_row, real=False):
        self.real = bool(real)                               # mode 3D « Game day » : horloge et play clock réelles
        self.elapsed, self.expired = None, False
        self.recall = False                                  # temps mort pris après les appels : l'avant-snap recommence
        self.headset_off = False                             # vrai si le snap part casque coupé (moins de 15 secondes de play clock)
        self.year, self.week = save["year"], game_row["week"]
        self.preseason = int(game_row.get("preseason") or 0)             # 1 à 3 : match de présaison (rotation des titulaires, hors classement)
        self.game_id = game_row["game_id"]
        self.club = save["team"]                             # votre club : vos feuilles, jeux et fronts
        self.exhibition = game_row.get("exhibition")         # match hors saison régulière et playoffs (Game/pro_bowl.py) : son nom ; rien n'est écrit, vous dirigez l'équipe `side`
        self.user = game_row.get("side") or self.club        # l'équipe que vous dirigez dans ce match
        home, away = game_row.get("sheets") or (roster.load_team(game_row["home"]), roster.load_team(game_row["away"]))
        from Game import oc_career
        self.delegated = oc_career.delegated_decisions(save)        # mode Carrière : l'IA prend les décisions hors de vos responsabilités
        self.cond = threading.Condition()
        self.pending = None
        self.answer = None
        self.seq = 0
        self.auto = False
        self.finished = False
        self.spectate = modes.can_spectate(save)
        self.skip_to = None                                  # « Skip to » en cours : {"kind", et la situation au départ}
        self.skip = None                                     # (attaque, mi-temps) de la possession qu'on laisse filer
        self.sheet = None if self.spectate else adapter.load_call_sheet(self.year, self.club)
        self.def_sheet = None if self.spectate else adapter.load_call_sheet(self.year, self.club, "defense")
        self.script = not self.sheet or self.real                         # sans feuille : tout se joue à la main
        self.presnap = (self.real or bool(save.get("live_presnap", False))) and not self.spectate   # mode pré-snap : voir la défense alignée et pouvoir changer de jeu
        self.sheet_calls = 0
        self.error = None
        self.result = None
        self.final = None
        self.sb_mvp = None                                    # MVP du Super Bowl, élu au coup de sifflet final (Game/super_bowl.py)
        self._texts = {}
        from Game import strategy_perks
        strategy_perks.refresh(save)
        plans = adapter.build_plans(home, away, self.year, self.game_id)
        mine = adapter.load_perks(self.year).get(self.club) if self.exhibition else None
        if mine and self.user in plans:                                 # Pro Bowl : votre staff dirige la conférence, vos arbres de stratégie le suivent
            plans[self.user] = dataclasses.replace(plans[self.user], perks=tuple(mine))
        self.playoff = bool(game_row.get("playoff"))
        self.engine = "2d" if self.real else save.get("live_engine", "2d")              # match regardé : moteur 2D (replay de chaque action) par défaut
        controllers = ({t.name: SpectatorController(self) for t in (home, away)} if self.spectate
                       else {self.user: LiveController(self)})
        neutral = str(self.game_id) == "SB" or bool(self.exhibition)
        self.weather = WX.forecast(home.name, self.year, self.game_id, week=self.week, preseason=self.preseason, playoff=self.playoff, neutral=neutral)
        found, big = traits.for_match((home, away), self.game_id, self.playoff, save)
        self.game = Game(home, away, playoff=self.playoff or bool(self.exhibition), controllers=controllers, plans=plans,
                         history=season_tendencies.load(self.year), engine=self.engine, preseason=self.preseason,
                         neutral=neutral, real_clock=self.real, weather=self.weather,
                         injury_info=InjuryDraw(self.year, self.game_id, save), traits=found, big_game=big)
        self.staff_def = {} if self.spectate else suggest.sheet(self.game, self.user, side="defense")
        self.staff_sheet = {} if self.spectate else suggest.sheet(self.game, self.user)      # ce que le coordinateur note là où votre feuille est vide
        self.kits = game_row.get("kits") or view2d.with_numbers(view2d.kit_colors(home.name, away.name))
        self.units = view2d.starting_units(self.game.teams) if self.real else None       # qui se regroupe avant que le premier alignement soit connu
        self._replay_cache = (None, None)
        self.mark = 0                   # nombre d'événements au moment de la dernière décision publiée
        self.recent_from = 0
        self._view_cache = {}
        from Game import record_live
        regular = self.real and not self.playoff and not self.exhibition and not self.preseason and isinstance(self.week, int)
        self.records = memories.safe(record_live.Live, save, home.name, away.name, self.week) if regular else None      # records et paliers à portée (Game/record_live.py)
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    # ---------------------------------------------------------------- fil du match
    def _run(self):
        try:
            self.result = self.game.play()
            if self.dropped:
                return
            if not self.exhibition:
                adapter.write_game_files(self.result, self.year, self.game_id)
                with open(f"Games/{self.year}/GameLogs/{self.game_id}_live.flag", "w", encoding="utf-8") as f:
                    f.write("1")
            if str(self.game_id) == super_bowl.GAME_ID:
                self.sb_mvp = super_bowl.mvp(self.result.stats, self.result.score)
            opp = self.game.other(self.user)
            self.final = recap.game_recap([e.to_dict() for e in self.result.events], self.user, opp,
                                          {self.user: self.result.score[self.user], opp: self.result.score[opp]})
        except Abandoned:
            pass
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            self.error = f"{type(e).__name__}: {e}"
        finally:
            with self.cond:
                self.finished = True
                self.pending = None
                self.recent_from, self.mark = self.mark, len(self.game.events)
                self.cond.notify_all()

    def take_elapsed(self):
        e, self.elapsed, self.expired = self.elapsed, None, False
        return e

    def _clocks(self):
        """Horloges au début de cette décision : play clock à écouler, horloge de jeu qui tourne ou non, et l'instant où l'IA snappera."""
        p = self.game.pre
        return {"pc": p["pc"], "run": p["run"], "hold": p["hold"], "snap_in": p["snap_in"], "clock": self.game.clock, "quarter": self.game.quarter,
                "ball_y": round(self.game.ball_y, 2), "user_offense": self.game.offense == self.user and not self.spectate}

    def watch(self, offense):
        """Spectateur : pause avant l'action, sauf tant que dure la possession qu'on a demandé de passer."""
        possession = (offense, self.game.quarter > 2)
        if self.skip == possession:
            return
        self.skip = None
        self.ask("watch", {"offense": offense, "half": possession[1]})

    def ask(self, kind, info):
        """Appelé par le fil du match : publie la décision et attend la réponse. Retourne le dict de réponse, ou None (IA)."""
        if self.dropped:
            raise Abandoned
        if kind in self.delegated:
            return None
        with self.cond:
            if self.auto:
                return None
            if self.skip_to and not self._skip_reached(kind):
                return None                                  # le staff décide pendant qu'on avance
            self.skip_to = None
            self.seq += 1
            self.recent_from, self.mark = self.mark, len(self.game.events)
            self.pending = {"id": self.seq, "kind": kind, **info}
            if self.real:
                self.pending["clk"] = self._clocks()
            self.answer = None
            self.cond.notify_all()
            while self.answer is None and not self.auto and not self.dropped:
                self.cond.wait(timeout=0.5)
            self.pending = None
            if self.dropped:
                raise Abandoned
            ans, self.answer = self.answer, None
            return None if ans is None or ans.get("auto") else ans

    # ---------------------------------------------------------------- côté interface
    def decide(self, payload):
        with self.cond:
            if self.finished:
                return self.state()
            if self.spectate and payload.get("action") not in ("next", "drive", "auto_rest", "skip_to"):
                raise ValueError("Mode GM : you watch the game, the AI coach makes the calls.")
            if payload.get("action") in ("script", "sheet"):          # bouton : appeler à la main (script) / revenir à la feuille
                if payload["action"] == "sheet" and not self.sheet:
                    raise ValueError("No play calling sheet: prepare it at the coaches meeting.")
                self.script = payload["action"] == "script"
                return self.state()
            if payload.get("action") in ("presnap_on", "presnap_off"):    # mode pré-snap (pris en compte à l'action suivante)
                self.presnap = payload["action"] == "presnap_on"
                return self.state()
            if payload.get("action") in ("lineup", "depth", "package", "st", "unit", "audibles"):          # composition en plein match : prise en compte au snap suivant
                self._lineup(payload)
                return {**self.state(), "lineup": self.lineup()}
            if payload.get("action") == "auto_rest":                 # le staff IA finit le match
                self.auto = True
                self.cond.notify_all()
                self.cond.wait_for(lambda: self.finished, timeout=WAIT_SECONDS)
                return self.state()
            if payload.get("action") == "skip_to" and payload.get("to") == "end":
                payload = {"action": "auto_rest"}
                self.auto = True
                self.cond.notify_all()
                self.cond.wait_for(lambda: self.finished, timeout=WAIT_SECONDS)
                return self.state()
            if not self.pending:
                raise ValueError("No decisions pending.")
            if payload.get("action") == "injury":                    # le match attend : l'effet joue dès le prochain snap
                record = self.game.injury_record(str(payload.get("player_id")))
                if not record or record["team"] != self.user:
                    raise ValueError("Not your player.")
                self.game.injury_decision(record["player_id"], payload.get("choice") == "back")
                return self.state()
            if payload.get("id") not in (None, self.pending["id"]):
                raise ValueError("This decision is no longer current.")
            if self.real:
                e = payload.get("elapsed")
                self.elapsed = max(0.0, min(float(e), 40.0)) if isinstance(e, (int, float)) and not isinstance(e, bool) else None
                self.expired = bool(payload.get("expired"))
                if self.pending["kind"] == "presnap" and self.elapsed is not None and payload.get("action") != "timeout":
                    left = self.pending["clk"]["pc"] - self.elapsed
                    if payload.get("keep") or payload.get("action") == "auto":
                        self.headset_off = left <= gameclock.HEADSET_CUT
                    elif left < gameclock.HEADSET_CUT - HEADSET_SLACK:
                        raise ValueError("The headset is off: your quarterback has the call.")
                if payload.get("action") == "timeout":
                    return self._timeout()
            if payload.get("action") == "skip_to":
                if payload.get("to") not in {s["id"] for s in self.skips()}:
                    raise ValueError("You can't skip to this moment.")
                self.skip_to = {"kind": payload["to"], "events": len(self.game.events) + (self.pending["kind"] in ("kickoff", "onside")), "quarter": self.game.quarter, "yard": self.game.yard}
                answer = {"auto": True}
            elif self.pending["kind"] == "watch":
                if payload["action"] == "drive":
                    self.skip = (self.pending["offense"], self.pending["half"])
                answer = {"next": True}
            else:
                answer = {"auto": True} if payload.get("action") == "auto" else self._validate(self.pending["kind"], payload, self.user)
            previous = self.pending["id"]
            self.answer = answer
            self.cond.notify_all()
            self.cond.wait_for(lambda: self.finished or (self.pending is not None and self.pending["id"] != previous), timeout=WAIT_SECONDS)
            return self.state()

    def _skip_reached(self, kind) -> bool:
        """Sommes-nous arrivés au moment demandé ? Regardé à chaque décision du match."""
        g, k, start = self.game, self.skip_to["kind"], self.skip_to
        over = any(e.type in ("kickoff", "punt") or e.turnover or e.points or e.type == "field_goal" for e in g.events[start["events"]:])      # la possession de départ est finie
        if k == "drive":
            return over
        if k == "my_ball":
            return over and g.offense == self.user
        if k == "red_zone":
            return g.yard >= 80 and (over or start["yard"] < 80)
        if k == "quarter":
            return g.quarter != start["quarter"] or kind.startswith("halftime")
        if k == "half":
            return g.quarter > 2 or kind.startswith("halftime")
        if k == "two_minute":
            return g.quarter > start["quarter"] + (0 if start["quarter"] in (2, 4) else 1) or g.quarter in (2, 4) and g.clock <= 120
        return k == "fourth_quarter" and g.quarter >= 4

    def skips(self):
        """Moments encore à venir, dans l'ordre d'affichage : [{id, label}]."""
        g = self.game
        out = {"drive", "my_ball", "red_zone", "quarter", "end"}
        if g.quarter <= 2:
            out.add("half")
        if g.quarter < 4:
            out.add("fourth_quarter")
        if g.quarter < 4 or g.quarter == 4 and g.clock > 120:
            out.add("two_minute")
        if g.quarter >= 4:
            out.discard("quarter")
        if self.spectate:
            out.discard("my_ball")
        return [{"id": k, "label": v} for k, v in SKIPS.items() if k in out]

    def _open_sides(self):
        """Côtés du ballon dont vous choisissez les joueurs (carrière : seulement le vôtre)."""
        return [] if self.spectate else [s for s in ("offense", "defense") if s not in self.delegated]

    def lineup(self):
        team = self.game.teams[self.user]
        out = substitutions.view(team, self._open_sides(), (self.kits.get(self.user) or {}).get("num"))
        if len(self._open_sides()) == 2:
            out["unit"] = {"now": self.game.tiers[self.user], "choice": self.game.tier_choice.get(self.user, "auto")}
        if len(self._open_sides()) == 2 and not self.exhibition:                      # les équipes spéciales mélangent les deux côtés : au head coach et au GM seulement
            from FootballEngine import special_teams
            from Game import views
            out["special"] = views.st_view(team, plan=special_teams.plan(team))
        if self._open_sides():
            out["audibles"] = self._audibles()
        return out

    def _audibles(self):
        """La feuille d'audibles de ce match, et ce que l'adversaire a déjà entendu ou reconnu."""
        from FootballEngine import audibles as AU
        from Game import playbook_learning as PL
        from FootballEngine.playbook import COVERAGES, PASS_CONCEPTS, RUN_PLAYS
        g, me = self.game, self.game.teams[self.user]
        them = g.teams[g.other(self.user)]
        known, heard = g._known_audibles(me, them), g.__dict__.get("_audibles_heard", {}).get(self.user, {})
        out = {"triggers": {"man": "Defense plays man", "zone": "Defense plays zone", "blitz": "Blitz seen", "run": "Run look", "pass": "Pass look"}, "max": dict(AU.MAX_AUDIBLES)}
        if "offense" in self._open_sides():
            out["offense"] = [{**r, "label": PL.play_label(r["play"]), "used": heard.get(r["play"], 0), "known": round(100 * known.get(r["play"], 0.0))} for r in g._audible_sheet(me, "offense")]
            out["plays"] = [{"id": k, "kind": "pass", "label": PL.play_label(k)} for k in PASS_CONCEPTS] + [{"id": k, "kind": "run", "label": PL.play_label(k)} for k, r in RUN_PLAYS.items() if r.carrier == "RB" and not r.trick]
        if "defense" in self._open_sides():
            out["defense"] = [{**r, "label": COVERAGES[r["coverage"]].name} for r in g._audible_sheet(me, "defense")]
            out["coverages"] = [{"id": k, "label": c.name} for k, c in COVERAGES.items()]
        return out

    def _lineup(self, payload):
        """Change l'ordre d'un poste pour ce match, ou une place d'un package (gardé aussi pour les matchs suivants)."""
        from Game import packages
        kind, team = payload["action"], self.game.teams[self.user]
        if kind == "lineup":
            return
        if kind == "unit":                                    # qui joue : titulaires, seconde ou troisième garde ; "auto" : le staff décide (présaison, match plié)
            if len(self._open_sides()) != 2:
                raise ValueError("Your head coach decides who plays.")
            pick = payload.get("unit")
            if pick not in ("auto", 0, 1, 2) or isinstance(pick, bool):
                raise ValueError("Unknown unit.")
            if pick == "auto":
                self.game.tier_choice.pop(self.user, None)
            else:
                self.game.tier_choice[self.user] = pick
            self.game.who_plays()
            return
        if kind == "st":                                      # équipes spéciales : gardé aussi pour les matchs suivants, pris en compte au prochain coup de pied
            if len(self._open_sides()) != 2 or self.exhibition:
                raise ValueError("Your staff picks these players.")
            from Game import engine
            save = engine.load_save() if payload.get("slot") else {"team": self.user}
            if payload.get("slot"):
                engine.set_st_depth(save, payload.get("phase"), payload["slot"], payload.get("player_id"))
            else:
                engine.reset_st_depth(save, payload.get("phase"))
            return
        side = payload.get("side")
        if kind == "audibles":                                # la feuille d'audibles, pour ce match, à tout moment entre deux actions
            if side not in self._open_sides():
                raise ValueError("Your staff writes this audible sheet.")
            self.game.set_audibles(self.user, side, team_settings.validate({"audible_sheet": {side: payload.get("rows") or []}})["audible_sheet"][side])
            return
        if kind == "depth":
            pos, order = payload.get("position"), payload.get("order") or []
            side = "offense" if pos in ("QB", "RB", "FB", "WR", "TE", "OL") else "defense" if pos in ("DL", "LB", "CB", "S") else None
        if side not in self._open_sides():
            raise ValueError("Your staff picks these players.")
        if kind == "depth":
            lst = team.players.get(pos, [])
            if sorted(order) != sorted(p.id for p in lst):
                raise ValueError("This list does not match your players at this position.")
            by = {p.id: p for p in lst}
            self.game.set_order(team.name, pos, [by[i] for i in order])
            return
        team.packages = packages.change(getattr(team, "packages", None), side, payload.get("key"), payload.get("slot"), payload.get("player_id"))
        if not self.exhibition:
            team_settings.update(self.user, {"packages": team.packages})

    def _timeout(self):
        """
        Temps mort demandé à n'importe quel moment de l'avant-snap (horloge réelle) ; la play clock repart à 25. Avant l'appel, la décision en cours reste ouverte.
        Une fois le jeu appelé (à la ligne, ou en défense pendant qu'ils se placent), les appels sont annulés : on revient au banc et on rappelle.
        """
        g = self.game
        called = self.pending["kind"] in ("presnap", "set")
        if not called and self.pending["kind"] not in ("offense", "defense", "fourth", "punt_call"):
            raise ValueError("You can't call a timeout now.")
        if g.timeouts.get(self.user, 0) <= 0:
            raise ValueError("No timeouts left.")
        g._real_timeout(self.user, self.take_elapsed() or 0.0)
        if called:
            self.mark = len(g.events)
            previous, self.recall, self.answer = self.pending["id"], True, {"keep": True}
            self.cond.notify_all()
            self.cond.wait_for(lambda: self.finished or (self.pending is not None and self.pending["id"] != previous), timeout=WAIT_SECONDS)
            return self.state()
        g._plan_snap()
        self.pending["clk"] = self._clocks()
        self.mark = len(g.events)                            # ce temps mort est déjà à l'écran : il ne fait pas partie des actions à montrer ensuite
        return self.state()

    @staticmethod
    def _validate(kind, payload, team=None):
        out = LiveMatch._checked(kind, payload, team)
        if kind in ("offense", "defense") and isinstance(payload.get("doubles"), list):
            if len(payload["doubles"]) > 2:
                raise ValueError("At most 2 players to double team.")
            out = {**out, "doubles": [str(x) for x in payload["doubles"]]}
        if kind == "defense" and isinstance(payload.get("matchups"), list):
            from FootballEngine import gameplan
            rows = [m for m in payload["matchups"] if isinstance(m, dict) and m.get("defender") and m.get("receiver")]
            if len(rows) > gameplan.MAX_MATCHUPS:
                raise ValueError(f"At most {gameplan.MAX_MATCHUPS} cornerbacks can be matched to a receiver.")
            out = {**out, "matchups": [{"defender": str(m["defender"]), "receiver": str(m["receiver"])} for m in rows]}
        return out

    @staticmethod
    def _checked(kind, payload, team=None):
        if kind == "offense":
            if payload.get("action") == "delay":
                return {"delay": True}
            if payload.get("spike"):
                return {"spike": True}
            if payload.get("special"):
                if payload["special"] not in ("fg", "punt"):
                    raise ValueError("Unknown special teams play.")
                return {"special": payload["special"]}
            c = payload.get("call") or {}
            if c.get("custom"):                                # jeu personnalisé enregistré (Play designer)
                from Game import play_designer
                cp = play_designer.saved_play(team, c["custom"])
                if cp is None:
                    raise ValueError("Unknown custom play.")
                validate_off_call(OffCall(cp.personnel, cp.kind, cp.play, None, cp.snap, cp.motion, custom=cp))
                return {"custom": c["custom"], "no_huddle": c["no_huddle"] if isinstance(c.get("no_huddle"), bool) else None}
            call = {"personnel": c.get("personnel"), "kind": c.get("kind"), "play": c.get("play"), "tag": c.get("tag") or None,
                    "formation": c.get("formation") or None, "motion": c.get("motion") or None, "strength": c.get("strength") or None,
                    "no_huddle": c["no_huddle"] if isinstance(c.get("no_huddle"), bool) else None}
            validate_off_call(OffCall(call["personnel"], call["kind"], call["play"], call["tag"], call["formation"], call.get("motion") or None, strength=call["strength"]))
            return call
        if kind == "defense":
            c = payload.get("call") or {}
            call = {"personnel": c.get("personnel"), "coverage": c.get("coverage"), "blitz": c.get("blitz") or "none",
                    "tags": [(c.get("tags") or [None, None])[0] or None, (c.get("tags") or [None, None, None])[1] or None], "press": bool(c.get("press")), "front": c.get("front") or None, "show": bool(c.get("show"))}
            validate_def_call(DefCall(call["personnel"], call["coverage"], call["blitz"], tuple(call["tags"]), call["press"], front=call["front"]))
            return call
        if kind == "presnap":
            adjust = {"adjust": payload["adjust"]} if isinstance(payload.get("adjust"), bool) else {}
            if payload.get("keep"):
                return {"keep": True, **adjust}
            c = payload.get("call") or {}
            call = {"kind": c.get("kind"), "play": c.get("play"), "tag": c.get("tag") or None}
            validate_off_call(OffCall("11", call["kind"], call["play"], call["tag"], None))
            return call
        if kind == "set":
            return {"keep": True}
        if kind == "fourth":
            if payload.get("choice") not in ("go", "fg", "punt"):
                raise ValueError("Invalid selection.")
            return {"choice": payload["choice"]}
        if kind == "punt_call":
            if payload.get("choice") not in punt_calls.PUNT + punt_calls.RETURN:
                raise ValueError("Invalid selection.")
            return {"choice": payload["choice"]}
        if kind == "halftime_plan":
            if payload.get("keep"):
                return {"keep": True}
            from FootballEngine import gameplan
            c = payload.get("plan") or {}
            off, dfn = gameplan.validate(c.get("offense"), c.get("defense"))
            dr, dv = [str(x) for x in c.get("double_rushers") or []], [str(x) for x in c.get("double_receivers") or []]
            if len(dr) > gameplan.MAX_DOUBLE or len(dv) > gameplan.MAX_DOUBLE:
                raise ValueError(f"At most {gameplan.MAX_DOUBLE} players to double team by side of ball.")
            return {"offense": list(off), "defense": list(dfn), "double_rushers": dr, "double_receivers": dv}
        if kind == "halftime":
            if payload.get("choice") not in ("calm", "motivate", "harsh"):
                raise ValueError("Unknown speech.")
            return {"choice": payload["choice"]}
        if kind == "kickoff":
            if payload.get("choice") not in kickoff_calls.CALLS:
                raise ValueError("Invalid selection.")
            return {"choice": payload["choice"]}
        if kind == "onside" and payload.get("choice") in kickoff_calls.CALLS:
            return {"choice": False, "kick": payload["choice"]}
        if kind in ("timeout", "onside", "penalty"):
            return {"choice": bool(payload.get("choice"))}
        raise ValueError("Unknown decision.")

    def _event_view(self, e):
        if e.play_id not in self._texts:
            s = e.situation
            self._texts[e.play_id] = {"id": e.play_id, "headline": render_text.headline(e), "text": render_text.describe(e), "detail": render_text.setup_text(e), "quarter": s.quarter,
                                      "type": e.type, "points": e.points, "mine": s.offense == self.user, "flags": e.flags,
                                      "score": e.score_after if e.points else None, "touchdown": e.touchdown, "turnover": e.turnover}
        return self._texts[e.play_id]

    def box_score(self, events):
        """Statistiques du match en cours : par équipe (yards, 1ers essais, 3e essai...) et par joueur (passes, courses, réceptions, défense, bottes)."""
        light = [{"situation": {"offense": e.situation.offense, "down": e.situation.down}, "type": e.type, "yards": e.yards, "first_down": e.first_down,
                  "turnover": e.turnover, "flags": e.flags, "result": e.result, "touchdown": e.touchdown,
                  "matchups": {"fumble": e.matchups["fumble"]} if "fumble" in (e.matchups or {}) else {}} for e in events]
        g = self.game
        teams = {t: recap.team_stats(light, t) for t in (g.home.name, g.away.name)}
        rows = {t: {k: {} for k in ("passing", "rushing", "receiving", "defense", "kicking")} for t in teams}

        def row(team, cat, p, **init):
            if p is None:                                        # joueur absent (ex. aucun kicker sur la feuille de match) : ligne ignorée
                return {k: 0 for k in init}
            d = rows[team][cat].setdefault(p["id"], {"id": p["id"], "name": p["name"], "pos": p["position"], **{k: 0 for k in init}})
            return d
        for e in events:
            off = e.situation.offense
            de = g.other(off)
            P = e.players
            if e.type in ("pass", "sack") and "qb" in P:
                q = row(off, "passing", P["qb"], att=0, cmp=0, yds=0, td=0, int=0, sacked=0)
                if e.type == "sack":
                    q["sacked"] += 1                           # comme en NFL : le sack est compté à part, il ne retire rien aux yards à la passe du QB (seulement à ceux de l'équipe, « net »)
                    if "defender" in P:
                        row(de, "defense", P["defender"], tkl=0, sck=0, int=0)["sck"] += 1
                elif caught(e) or e.result in ("incomplete", "interception"):
                    q["att"] += 1
                    if caught(e):
                        q["cmp"] += 1
                        q["yds"] += e.yards
                        q["td"] += e.touchdown and not e.turnover
                    elif e.result == "interception":
                        q["int"] += 1
                        if "defender" in P:
                            row(de, "defense", P["defender"], tkl=0, sck=0, int=0)["int"] += 1
                    if "target" in P:
                        t = row(off, "receiving", P["target"], tgt=0, rec=0, yds=0, td=0)
                        t["tgt"] += 1
                        if caught(e):
                            t["rec"] += 1
                            t["yds"] += e.yards
                            t["td"] += e.touchdown and not e.turnover
            elif e.type == "run" and ("carrier" in P or "qb" in P):                     # scramble : le QB court
                r = row(off, "rushing", P.get("carrier") or P["qb"], att=0, yds=0, td=0)
                r["att"] += 1
                r["yds"] += e.yards
                r["td"] += e.touchdown and not e.turnover           # ballon perdu ramené par la défense : pas un touchdown du porteur
            tk = P.get("tackler") or (P.get("defender") if e.type == "run" else None)
            if tk and e.type in ("run", "pass", "sack"):
                row(de, "defense", tk, tkl=0, sck=0, int=0)["tkl"] += 1
            if e.type == "field_goal" and "kicker" in P:
                k = row(off, "kicking", P["kicker"], fgm=0, fga=0)
                k["fga"] += 1
                k["fgm"] += e.result == "good"
        key = {"passing": "yds", "rushing": "yds", "receiving": "yds", "defense": "tkl", "kicking": "fgm"}
        players = {t: {c: sorted(d.values(), key=lambda r: -r[key[c]]) for c, d in cats.items() if d} for t, cats in rows.items()}
        return {"teams": teams, "players": players}

    def hints(self):
        """Ce que l'adversaire a montré pendant ce match (tendances en cours) : aide à l'appel."""
        g, opp = self.game, self.game.other(self.user)
        tend = g.tend[self.user]
        cov = tend.cov[opp]
        total = sum(cov[c] for c in ("man", "zone"))
        out = {}
        if total >= 4:
            out["defense"] = {"man_pct": round(100 * cov["man"] / total), "blitz_pct": round(100 * tend.blitz_rate(opp)[0]),
                              "coverages": {c: round(100 * cov[c] / max(1, sum(cov[k] for k in COVERAGES))) for c in COVERAGES if cov[c]}}
        bucket = g.state().bucket()
        rate, n = tend.pass_rate(opp, bucket)
        if n >= 3:
            out["offense"] = {"bucket": bucket, "pass_pct": round(100 * rate), "plays": n}
        return out

    def sheet_now(self, sit):
        """Jeux de la play calling sheet pour la situation en cours (la plus précise qui en contient), ou None."""
        for key in callsheet.situation_key(sit.down, sit.distance, sit.yard_line):
            if self.sheet.get(key):
                return {"situation": key, "label": callsheet.SITUATIONS[key], "entries": self.sheet[key]}
        return None

    def _fresh_def(self):
        mine = callsheet.def_register(self.club)
        return {k: [x for x in (callsheet.def_refresh(e, mine) for e in entries) if x] for k, entries in (self.def_sheet or {}).items()}

    def call_sheet(self, sit, events):
        """La feuille affichée en match : vos jeux par situation, ceux du staff là où elle est vide, les cases qui s'appliquent maintenant, et ce qui a déjà été appelé."""
        called, called_def = {}, {}
        for e in events:
            d = e.defense_call
            if e.situation.offense != self.user and e.type in ("run", "pass", "sack") and d.get("coverage"):
                c = called_def.setdefault(f"{d['coverage']}|{d.get('blitz') or 'none'}", [0, 0])
                c[0] += 1
                c[1] += e.yards
            if e.situation.offense == self.user and e.type in ("run", "pass", "sack") and e.offense_call.get("play"):
                c = called.setdefault(e.offense_call["play"], [0, 0])
                c[0] += 1
                c[1] += e.yards
        return {"situations": [{"id": k, "label": v} for k, v in callsheet.SITUATIONS.items()], "mine": self.sheet or {}, "staff": self.staff_sheet,
                "defense": {"mine": self._fresh_def(), "staff": self.staff_def, "called": called_def},
                "now": callsheet.situation_key(sit.down, sit.distance, sit.yard_line), "called": called}

    def state(self):
        g = self.game
        sit = g.situation()
        opp = g.other(self.user)
        events = list(g.events)
        mine_last = next((e for e in reversed(events) if e.type in ("pass", "sack") and e.situation.offense == self.user), None)
        return {"active": True, "finished": self.finished, "error": self.error, "user": self.user, "opponent": opp, "home": g.home.name,
                "away": g.away.name, "week": self.week, "preseason": self.preseason, "playoff": self.playoff, "exhibition": self.exhibition, "game_id": self.game_id, "auto": self.auto, "weather": self.weather, "injured": self.injured(),
                "spectate": self.spectate, "script": self.script, "presnap": self.presnap, "has_sheet": bool(self.sheet), "sheet_calls": self.sheet_calls, "sheet_now": self.sheet_now(sit) if self.sheet else None,
                "call_sheet": None if self.spectate else self.call_sheet(sit, events),
                "score": dict(g.score), "quarter": g.quarter, "clock": g.clock, "overtime": g.overtime,
                "down": sit.down, "distance": sit.distance, "yard_line": sit.yard_line, "offense": sit.offense, "timeouts": dict(g.timeouts), "momentum": {k: round(v, 2) for k, v in g.momentum.items()}, "speeches": dict(g.speeches),
                "pending": self.pending, "skips": [] if self.finished else self.skips(), "events": [self._event_view(e) for e in events[-60:]][::-1],
                "last_play": ({"reads": mine_last.reads, "flags": mine_last.flags, "matchups": mine_last.matchups} if mine_last else None),
                "hints": self.hints() if not self.finished else {}, "box": self.box_score(events), "scoring": boxscore.scoring_summary([e.to_dict() for e in events if e.points], self.game.home.name, self.game.away.name), "final": self.final, "mvp": self.sb_mvp, "neutral": self.game.neutral, "records": self.records_now(events),
                "engine": self.engine, "real": self.real, "units": self.units, "kits": self.kits, "replay": self.last_replay(events), "recent": self.recent_plays(events),
                "options": options(self.club)}

    def injured(self):
        """Vos blessés et où ils en sont (le diagnostic reste caché jusqu'à la fin du match)."""
        if self.spectate:
            return []
        latest = {r["player_id"]: r for r in list(self.game.injuries) if r["team"] == self.user}
        return [{"id": pid, "name": r["name"], "position": r["position"], "part": r.get("part"), "status": self.game.injury_status(r)} for pid, r in latest.items()]

    def records_now(self, events):
        """Ce qui est déjà tombé (après un saut dans le match, l'écran rattrape son retard) et, à la fin, le bilan. None en dehors du mode 3D."""
        if not self.records or not events:
            return None
        memories.safe(self.records.play, events, events[-1])
        return {"done": self.records.done[-4:], "recap": memories.safe(self.records.recap, self.user) if self.finished else None}

    def recent_plays(self, events):
        """Actions jouées depuis ta dernière décision, y compris celles que tu n'as pas appelées (coups de pied, défense en tant que OC...) :
        l'interface les enchaîne. Une action sans trace 2D (punt, field goal, touchback...) s'affiche en texte sur le terrain."""
        if self.engine != "2d" or not (self.pending or (self.real and self.finished)):
            return []
        out = []
        for e in events[self.recent_from:self.mark]:
            if e.type == "injury":                        # rattachée à l'action où elle est arrivée : la 3D en fait une petite scène
                if out:
                    team = e.flags[0] if e.flags else ""
                    out[-1] = {**out[-1], "hurt": [*out[-1].get("hurt", []), {**e.players["player"], "team": team, **(e.matchups or {}).get("injury", {})}]}
                continue
            if e.type == "timeout" and not self.real:
                continue
            if e.play_id not in self._view_cache:
                self._view_cache[e.play_id] = {**view2d.play_view(e), **({"star": memories.safe(self.star, e, events), "rec": memories.safe(self.records.play, events, e) if self.records else None} if self.real else {})}
            out.append(self._view_cache[e.play_id])
        return out[-30:]                                  # une possession entière peut avoir été passée (spectateur)

    def star(self, e, events):
        """Bandeau de diffusion : le joueur à montrer après cette action (touchdown, interception, 2e sack, long gain, botte qui compte) et ses chiffres jusque-là. None le plus souvent."""
        P, s = e.players, e.situation
        me = P.get("target") if e.type == "pass" else P.get("carrier") or P.get("qb")
        title = ""
        if e.type == "field_goal" and e.result == "good" and (e.yards >= 50 or s.quarter >= 4 and abs(s.score[self.game.home.name] - s.score[self.game.away.name]) <= 3):
            me, title = P.get("kicker"), f"Good from {e.yards} yards"
        elif e.result == "blocked":
            me, title = (P.get("recoverer"), "Blocked and returned") if e.touchdown else (P.get("blocker"), "Kick blocked")
        elif e.result == "interception":
            me, title = P.get("defender"), "Pick six" if e.touchdown else "Interception"
        elif e.result == "fumble":
            back = ((e.matchups or {}).get("fumble") or {}).get("return", 0)
            me, title = P.get(fumble_roles(e)[1]), "Forced fumble"
            if P.get("recoverer") and (e.touchdown or back >= 15 or not me):              # le retour est le vrai exploit
                me, title = P["recoverer"], "Scoop and score" if e.touchdown else f"{back}-yard fumble return" if back >= 15 else "Fumble recovery"
        elif e.touchdown and e.type in ("run", "pass"):
            title = "Touchdown"
        elif e.type in ("run", "pass") and e.yards >= 30:
            title = f"{e.yards}-yard play"
        elif e.type == "sack":
            me = P.get("defender")
        if not me or not title and e.type != "sack":
            return None
        i = next((k for k, x in enumerate(events) if x is e), len(events) - 1)
        rows = self.box_score(events[:i + 1])["players"]
        mine = {t: {c: [r for r in lst if r["id"] == me["id"]] for c, lst in cats.items()} for t, cats in rows.items()}
        sacks = sum(r["sck"] for cats in mine.values() for r in cats.get("defense", []))
        if e.type == "sack" and not title:
            if sacks < 2:
                return None
            title = f"Sack number {sacks}"
        team = next((t for t, cats in mine.items() if any(cats.values())), s.defense if e.result == "blocked" else s.offense)
        return {"id": me["id"], "name": me["name"], "pos": me["position"], "team": team, "title": title, "box": {"players": mine}}

    def last_replay(self, events):
        """Dernière action jouée en 2D (trace compacte) : l'interface l'anime avant la décision suivante."""
        ev = next((e for e in reversed(events) if e.trace), None)
        if ev is None:
            return None
        if self._replay_cache[0] != ev.play_id:
            self._replay_cache = (ev.play_id, view2d.play_view(ev))
        return self._replay_cache[1]

    def full_replay(self):
        g = self.game
        return {"home": g.home.name, "away": g.away.name, "final": dict(g.score), "kits": self.kits, "neutral": g.neutral,
                "plays": [view2d.play_view(e) for e in list(g.events) if e.type not in ("timeout", "injury")]}


def _concept_label(pid):
    c = concepts.CONCEPTS.get(concepts.PLAY_CONCEPT.get(pid, ""))
    return c.label if c else ""


def _front_options(team=None):
    """Fronts appelables : ceux du livre et ceux du joueur (inscrits ici pour que l'appel soit valide)."""
    from FootballEngine import custom_front as CF, team_settings as TS
    mine = [{"id": CF.front_id(d), "label": f"{d['name']} (yours)", "personnel": [d["personnel"]]} for d in (TS.get(team).get("custom_fronts") or [] if team else [])]
    return mine + [{"id": f.id, "label": f.name, "personnel": list(f.personnel)} for f in DEF_FRONTS.values() if f.id != "base"]


def _pressure_options(team=None):
    """Pressions du joueur, inscrites ici pour que l'appel soit valide."""
    from FootballEngine import custom_pressure as CPR, team_settings as TS
    return [{"id": CPR.pressure_id(d), "label": f"{d['name']} (yours, {len(d['rushers'])})", "personnel": d["personnel"]}
            for d in (TS.get(team).get("custom_pressures") or [] if team else [])]


def _coverage_options(team=None):
    """Couvertures du joueur, inscrites ici pour que l'appel soit valide."""
    from FootballEngine import custom_coverage as CCV, team_settings as TS
    return [{"id": CCV.coverage_id(d), "label": f"{d['name']} (yours)", "personnel": d["personnel"]}
            for d in (TS.get(team).get("custom_coverages") or [] if team else [])]


def options(team=None):
    """Vocabulaire proposé par l'interface (identifiants et libellés)."""
    return {"personnel": [{"id": k, "label": f"{k} · {p.rb} RB, {p.te} TE, {p.wr} WR" + (" · 6 OL" if p.ol > 5 else " · tackle-eligible" if p.tackle else "")} for k, p in OFF_PERSONNEL.items()],
            "categories": [{"id": k, "label": n} for k, n in concepts.GRAND_TYPES],           # grands types : l'interface n'affiche qu'une catégorie à la fois
            "run": [{"id": k, "label": v.name, "category": concepts.grand_type(k), "concept": concepts.PLAY_CONCEPT.get(k, ""), "concept_label": _concept_label(k)} for k, v in RUN_PLAYS.items()],
            "pass": [{"id": k, "label": v.name, "depth": v.depth, "beats": concepts.beats(k), "category": concepts.grand_type(k), "concept": concepts.PLAY_CONCEPT.get(k, ""), "concept_label": _concept_label(k)} for k, v in PASS_CONCEPTS.items()],
            "tags": [{"id": "blitz_beater", "label": "Max protect"}],
            "motions": [{"id": m.id, "label": m.name, "kinds": list(m.kinds), "formations": list(m.formations) if m.formations else None, "text": m.text} for m in MOTIONS.values()],
            "formations": [{"id": k, "label": v["label"], "set": v["set"], "set_label": v["set_label"], "snap": v["snap"]} for k, v in FORMATIONS.items()],
            "formation_rules": {f: {code: [k for k in ("run", "pass") if formation_allowed(f, code, k)] for code in OFF_PERSONNEL} for f in FORMATIONS},
            "def_personnel": [{"id": k, "label": k} for k in DEF_PERSONNEL],
            "coverage": _coverage_options(team) + [{"id": k, "label": v.name} for k, v in COVERAGES.items()],
            "front": _front_options(team),
            "blitz": _pressure_options(team) + [{"id": k, "label": {"none": "None", "db": "DB blitz"}.get(k) or b.name.split(" (")[0]} for k, b in BLITZES.items()],
            "def_tags": {"first": ["run", "pass"], "second": {"run": ["inside", "outside"], "pass": ["short", "intermediate", "deep"]}}}


# ---------------------------------------------------------------- API
def start(save, mode=None):
    """mode : « 3d » (Game day : horloge et play clock réelles, tout en 3D) ou « 2d » (action par action, rapide)."""
    if save.get("phase") not in ("season", "preseason"):
        raise ValueError("No game to play.")
    from Game import oc_career
    if not (modes.controls_coach(save) or modes.can_spectate(save) or (modes.mode_of(save) == "career" and oc_career.can_play_live(save))):
        raise ValueError("The AI coach directs your games.")
    if save.get("phase") == "preseason":
        from Game import preseason
        game = preseason.upcoming_game(save)
    else:
        game = gameweek.upcoming_game(save)
    if not game:
        raise ValueError("No game to play: bye week, or your team is not / no longer in the playoffs.")
    if CURRENT is not None and (CURRENT.year, CURRENT.club, CURRENT.game_id) == (save["year"], save["team"], game["game_id"]):
        return CURRENT.state()
    if CURRENT is not None and not CURRENT.finished:
        raise ValueError("Another live game is in progress.")
    import os
    if os.path.exists(f"Games/{save['year']}/GameLogs/{game['game_id']}_live.flag"):
        raise ValueError("This game has already been played live.")
    os.makedirs(f"Games/{save['year']}/GameLogs", exist_ok=True)            # preseason: the folder does not exist yet
    from Game import season
    from Game import record_watch
    if modes.controls_coach(save) and not modes.sets_lineup(save):
        season._reset_user_depth(save)                                      # composition confiée au staff
    season._write_game_roster(record_watch.held_out(save, int(save.get("week") or 0) + 1) if save.get("phase") == "season" else ())                       # les blessés ne jouent pas
    roster.clear_cache()
    from Game import memories, week_days
    memories.safe(week_days.auto_sheets, save)                              # feuille « chaque semaine » : une erreur n'empêche pas le match
    return _open(LiveMatch(save, game, real=mode == "3d"))


def _open(match):
    global CURRENT
    CURRENT = match
    CURRENT.cond.acquire()
    CURRENT.cond.wait_for(lambda: CURRENT.pending is not None or CURRENT.finished, timeout=WAIT_SECONDS)
    CURRENT.cond.release()
    return CURRENT.state()


def start_pro_bowl(save, mode=None):
    """Le Pro Bowl en direct : l'équipe de votre conférence (Game/pro_bowl.py)."""
    from Game import pro_bowl
    collect_exhibition(save)
    if CURRENT is not None and CURRENT.exhibition and not CURRENT.finished and (CURRENT.year, CURRENT.club) == (save["year"], save["team"]):
        return CURRENT.state()
    guard()
    return _open(LiveMatch(save, pro_bowl.match_row(save), real=mode == "3d"))


def collect_exhibition(save):
    """Un match d'exhibition fini garde son résultat, même si son écran n'a pas été refermé."""
    lv = CURRENT
    if lv is not None and lv.exhibition and lv.finished and lv.result is not None and (lv.year, lv.club) == (save.get("year"), save.get("team")):
        from Game import pro_bowl
        return pro_bowl.record(save, lv.result.score, lv.result.stats, coached=not lv.spectate)
    return None


def state(save=None):
    return CURRENT.state() if CURRENT else {"active": False}


def decide(save, payload):
    if CURRENT is None:
        raise ValueError("No live games.")
    if payload.get("action") in ("presnap_on", "presnap_off") and not CURRENT.spectate:   # préférence gardée pour les matchs suivants
        from Game import engine as game_engine
        sv = game_engine.load_save()
        sv["live_presnap"] = payload["action"] == "presnap_on"
        game_engine.write_save(sv)
    return CURRENT.decide(payload)


def replay(save=None, game_id=None):
    """Replay 2D : le match en direct en cours / terminé, ou un match regardé enregistré (Games/<année>/GameLogs/<id>_replay.json.gz)."""
    if game_id is None and CURRENT is not None:
        return CURRENT.full_replay()
    if game_id is not None and save is not None:
        data = adapter.load_replay(save["year"], game_id)
        if data is not None:
            return {**data, "neutral": str(game_id) == super_bowl.GAME_ID}
    raise ValueError("No 2D replay for this game (simulated without the 2D engine).")


def close(save):
    """Quitte l'écran du match : si le match n'est pas fini, le staff IA le termine d'abord."""
    global CURRENT
    if CURRENT is not None and not CURRENT.finished:
        CURRENT.decide({"action": "auto_rest"})
        CURRENT.thread.join(timeout=WAIT_SECONDS)
    from Game import engine as game_engine
    if CURRENT is not None and CURRENT.exhibition:
        collect_exhibition(game_engine.load_save())
    CURRENT = None
    return {"ok": True}


def abandon():
    """
    On change de partie (accueil, nouvelle partie, sauvegarde chargée) : le match en cours n'est pas joué et n'écrit rien. Il restait ouvert, bloquait les simulations
    de l'autre partie et, fini par le staff, y déposait son résultat.
    """
    global CURRENT
    lv, CURRENT = CURRENT, None
    if lv is not None and not lv.finished:
        with lv.cond:
            lv.dropped = True
            lv.cond.notify_all()
        lv.thread.join(timeout=WAIT_SECONDS)


def guard():
    """À appeler avant toute simulation de semaine : un match en direct non terminé serait joué deux fois."""
    if CURRENT is not None and not CURRENT.finished:
        raise ValueError("A live game is in progress: finish it or abandon it (the AI staff finishes) before simulating.")
