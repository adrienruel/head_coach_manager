"""
Horloge réelle (mode « Game day » en 3D) : l'horloge de jeu et la play clock (40 ou 25 secondes) avancent comme dans un vrai match.

Dans le moteur normal, chaque action consomme d'un coup sa durée ET le temps jusqu'au snap suivant. Ici les deux sont séparés :
  - l'action consomme sa vraie durée ;
  - l'avant-snap consomme le temps réellement pris : celui de l'utilisateur pour son attaque (`snap_elapsed` de son contrôleur), ou celui du tirage habituel pour l'IA.
Un match sans utilisateur garde donc à peu près le même nombre d'actions. `Game(real_clock=False)` (par défaut) ne passe jamais par ici.
"""
from typing import Optional

PLAY_CLOCK, ADMIN_CLOCK = 40, 25          # après une action normale / après un arrêt (score, changement de possession, pénalité, temps mort, 2 minutes, quart)
DEFAULT_PLAY = 6.0                        # durée d'une action sans trace
HEADSET_CUT = 15                          # à ce temps de play clock le casque du QB est coupé : le banc ne peut plus changer le jeu, le QB décide seul
SPOT_TIME = 9.0                           # sortie en touche hors fin de mi-temps : l'horloge repart quand l'arbitre a reposé le ballon
KICK_RETURN = 5                           # secondes consommées par un kickoff retourné
HURRY_FLOOR = 7.0                         # le plus vite qu'une équipe puisse se replacer et snapper


class RealClock:
    """Greffé sur Game. `pre` : le temps mort en cours avant le prochain snap ; `run` : l'horloge de jeu tourne, `snap_in` : secondes après lesquelles l'IA snappe."""

    def _clock_init(self, real: bool):
        self.real = bool(real)
        self.pre = {"pc": ADMIN_CLOCK, "run": False, "owed": None, "snap_in": None, "hold": 0.0}
        self._timing = None
        self._play_len = DEFAULT_PLAY

    def _dead(self, pc: int = ADMIN_CLOCK):
        """Arrêt de jeu : l'horloge ne repart qu'au snap."""
        self.pre = {"pc": pc, "run": False, "owed": None, "snap_in": None, "hold": 0.0}

    def _split(self, kind: str, stops: bool, total: int) -> int:
        """Durée de l'action seule ; le reste du temps habituel est dû par l'avant-snap suivant si l'horloge tourne."""
        if kind == "penalty":
            self.pre = {"pc": ADMIN_CLOCK, "run": self.pre["run"], "owed": 12.0, "snap_in": None, "hold": 0.0}
            return 0
        play = int(round(max(2.0, min(14.0, self._play_len))))
        self._play_len = DEFAULT_PLAY
        hold, oob, self._oob = 0.0, getattr(self, "_oob", False), False
        if stops and oob and not self._late_half():
            stops, hold, total = False, SPOT_TIME, self._runoff_total(kind, False)
        self.pre = {"pc": PLAY_CLOCK, "run": not stops, "owed": max(HURRY_FLOOR, float(total - play + 1)) if not stops else None, "snap_in": None, "hold": hold}
        return play

    def _late_half(self) -> bool:
        """Fin de mi-temps (2 minutes au 2e quart, 5 au 4e) : une sortie en touche arrête l'horloge jusqu'au snap."""
        return self.quarter > 4 or (self.quarter == 2 and self.clock <= 120) or (self.quarter == 4 and self.clock <= 300)

    def _human(self, team: str) -> bool:
        return hasattr(self.controllers.get(team), "snap_elapsed")

    def _plan_snap(self) -> bool:
        """Début d'une série d'avant-snap : quand l'attaque va-t-elle snapper ? Retourne False si le quart se termine avant (attaque de l'IA)."""
        p = self.pre
        if p["snap_in"] is None:
            t = p["owed"] if p["owed"] is not None else self.rng.uniform(11.0, 19.0)
            if p["run"] and self._clock_mode() == "hurry" and self.clock > HURRY_FLOOR + 1:
                t = min(t, max(HURRY_FLOOR, self.clock - 2.0))
            p["snap_in"] = round(min(p["pc"] - 1.0, max(4.0, t)), 1)
        if not self._human(self.offense) and p["run"] and self._chewing():
            p["snap_in"] = min(p["snap_in"], max(0.0, self.clock - 3.0) + p["hold"])
        if not self._human(self.offense) and p["run"] and p["snap_in"] - p["hold"] >= self.clock:
            return self._go_snap()
        return True

    def _go_snap(self, elapsed: Optional[float] = None) -> bool:
        """Le ballon part : l'avant-snap consomme son temps. Retourne False si le quart s'est terminé avant le snap."""
        if not self.real:
            return True
        ctrl = self.controllers.get(self.offense)
        if elapsed is None and hasattr(ctrl, "snap_elapsed"):
            elapsed = ctrl.snap_elapsed()
        p = self.pre
        if elapsed is None:
            elapsed = p["snap_in"] if p["snap_in"] is not None else 12.0
        elapsed = max(0.0, min(float(p["pc"]), float(elapsed)))
        self._spend(elapsed)
        if self.clock > 0:
            return True
        self._timing = None                                  # le quart est fini : cette attente n'appartient à aucune action
        return False

    def _spend(self, elapsed: float):
        """`elapsed` secondes de play clock passent ; l'horloge de jeu les perd si elle tournait (arrêt à deux minutes compris)."""
        p, before, warned = self.pre, self.clock, False
        if p["run"]:
            after = max(0, before - int(round(max(0.0, elapsed - p["hold"]))))
            if self.quarter in (2, 4) and before > 120 > after:
                after, warned = 120, True
                self._two_minute = True
            self.clock = after
            last = next((e for e in reversed(self.events) if e.type not in ("timeout", "injury")), None)
            if last is not None:                                       # temps de possession : l'attente appartient à l'action précédente, comme dans le moteur normal
                last.seconds += before - after
        self._timing = {"b": before, "snap": self.clock, "run": bool(p["run"]), "used": round(elapsed, 1), "pc": p["pc"], "warn": warned, "hold": p["hold"]}

    def _stamp(self, ev):
        """Pose sur l'événement les horloges que le replay doit montrer."""
        t = self._timing or {"b": ev.situation.clock, "snap": ev.situation.clock, "run": False, "used": 0.0, "pc": ADMIN_CLOCK, "warn": False}
        self._timing = None
        if ev.turnover or ev.points:
            self._dead()
        ev.timing = {**t, "end": self.clock}

    def _real_timeout(self, team: str, elapsed: float = 3.0):
        """Temps mort pris `elapsed` secondes après la fin de l'action."""
        self._spend(elapsed)
        self.timeouts[team] -= 1
        ev = self._new_event("timeout", 0, result=team, flags=[f"left_{self.timeouts[team]}"])
        self._dead()
        return self._emit(ev, ev.situation)

    def _delay_of_game(self):
        """La play clock est tombée à zéro : cinq yards, même essai."""
        from FootballEngine import scenes2d as SCN
        if not self._go_snap(self.pre["pc"]):
            return None
        ev = self._new_event("penalty", 0, result="offense_penalty", yards=-(5 if self.yard > 10 else self.yard // 2), flags=["delay_of_game"])
        self._scene(ev, SCN.penalty, self.teams[self.offense], self.teams[self.other(self.offense)], float(self.yard), self.ball_y, True, 0, self._scene_seed(ev))
        self.yard += ev.yards
        self.dist -= ev.yards
        self._dead()
        return self._emit(ev, ev.situation)
