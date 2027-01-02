"""
Déroulement d'un match : possessions, downs, temps, score, prolongations. Produit une liste de PlayEvent (aucun affichage).
Pas de temps morts ni de retours de coups de pied dans ce MVP (phases 2 et 3 du plan).
"""
import dataclasses
import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from Game import weather as WX
from FootballEngine import ai as ai_mod
from FootballEngine import audibles as AU
from FootballEngine import credit as CREDIT
from FootballEngine import team_settings as TSET
from FootballEngine import film as FILM
from FootballEngine import coach_book as CB
from FootballEngine import fouls2d as FOUL
from FootballEngine import substitutions as SUBS
from FootballEngine import gameplan as GP
from FootballEngine import gameclock
from FootballEngine import kickoff_calls as KO
from FootballEngine import knowledge as KN
from FootballEngine import motions as MO
from FootballEngine import looks as LK
from FootballEngine import nohuddle as NH
from FootballEngine import geometry as GEO
from FootballEngine import plays2d as P2D
from FootballEngine import presnap2d as PRE
from FootballEngine import punt_calls as PC
from FootballEngine import protections as PROT
from FootballEngine import punts as PU
from FootballEngine import resolve as R
from FootballEngine import returns2d as RT
from FootballEngine import rotation
from FootballEngine import scenes2d as SCN
from FootballEngine import schemes as SCH
from FootballEngine import show_blitz as SHOW
from FootballEngine import situations as SIT
from FootballEngine.events import PlayEvent, Situation, caught
from FootballEngine.playbook import BLITZES, COVERAGES, CUSTOM_COVERAGE_DEFS, CUSTOM_PRESSURES, DEF_PERSONNEL, OFF_PERSONNEL, blitz_of, PASS_CONCEPTS, RUN_PLAYS, run_family, front_of, canonical_formation, front_allowed
from FootballEngine.roster import Player, TeamSheet
from FootballEngine import special_teams as ST_

STAT_FIELDS = ["pass_att", "pass_cmp", "pass_yds", "pass_td", "rush_att", "rush_yds", "rush_td", "targets", "rec", "rec_yds", "rec_td",
               "tackles", "assist_tackles", "tfl", "fga", "fgm", "punts", "punt_yds", "punt_in20", "punt_tb", "sacks", "ints", "int_thrown", "fumbles_lost", "long_snaps", "bad_snaps", "st_snaps", "st_tackles", "kick_blocks", "kr_att", "kr_yds", "kr_td", "pr_att", "pr_yds", "pr_td",
               "forced_fum", "fum_rec", "def_td"] + CREDIT.FIELDS
ASSIST_2D, ASSIST_RAPID = 0.38, 0.32          # part des plaquages partagés (NFL : un sur trois environ) : en 2D quand un deuxième défenseur est au contact, sinon sur tous
ASSIST_BY = {"LB": 1.0, "S": 0.8, "DL": 0.6, "CB": 0.5}
BLOCK_TD, BLOCK_BACK_MEAN = 0.22, 4.0       # punt bloqué ramassé à ses 25 yards : part ramenée jusqu'à l'en-but (NFL : ~1 sur 4 ou 5), retour moyen sinon
FG_BLOCK_LOOSE, FG_BLOCK_TD, FG_BLOCK_BACK_MEAN = 0.6, 0.09, 6.0      # field goal bloqué : part ramassée par la défense, part ramenée pour un touchdown, retour moyen sinon
BLOCK_END_ZONE_TD = 0.55                    # ... bloqué dans l'en-but : part des touchdowns (le reste : safety)
PENALTY_RATE = 0.0595          # chance de pénalité d'avant-snap par action (faux départ, hors-jeu ; 5 yards)
CLEAR_PENALTY = 2.0            # points : au-delà, accepter ou refuser une pénalité ne se discute pas, on ne vous le demande pas
LIVE_FOUL_RATE = 0.0396         # ... et de faute pendant l'action (FootballEngine/fouls2d.py) ; en tout ~6,3 par équipe et par match (NFL 2025 : 12,7 acceptées par match)
HOME_EDGE = 0.09               # avantage à domicile : points d'attributs gagnés à domicile et perdus à l'extérieur (bruit, repères, voyage)
CROWD_PENALTY = 0.07           # part de pénalités offensives en plus pour l'attaque qui joue à l'extérieur (faux départs dans le bruit)
TOUCHBACK_BASE, TOUCHBACK_SPOT = 0.21, 35      # règle 2025 : touchback au 35, environ trois kickoffs sur quatre sont retournés
KR_TD_RATE, PR_TD_RATE = 0.008, 0.010       # retours pour touchdown (moteur abstrait), par retour joué : ~1 pour 125 coups d'envoi, ~1 pour 100 punts retournés
INT_TOUCHBACK = 20              # interception dans l'en-but sans retour au-delà : touchback, ballon au 20
KICKOFF_CATCH = 5               # yard de réception moyen d'un kickoff retourné (moteur abstrait) : yards de retour = point de départ - 8
BAD_SNAP_BLOCK = 0.18                      # part des mauvais snaps qui finissent en coup de pied bloqué (les autres sont récupérés)
ST_READY_REF = 75.0              # préparation des équipes spéciales d'une équipe IA (10 % du temps d'entraînement)


@dataclass
class GameResult:
    home: str
    away: str
    score: Dict[str, int]
    winner: str
    overtime: bool
    events: List[PlayEvent]
    stats: Dict[str, Dict]
    plays: int = 0
    injuries: List[Dict] = field(default_factory=list)       # joueurs blessés pendant le match


ENGINES = ("abstract", "2d")
RUN_PRIOR = 0.42                     # part de courses d'une attaque normale (la défense y croit tant qu'elle n'a rien vu d'autre)
RUN_YPC_PRIOR, RUN_YPC_K, RUN_HIST_CAP, RUN_SUCCESS_POW = 4.4, 12.0, 60.0, 1.5      # menace de la course : yards par course de la ligue, poids de ce prior (en courses), plafond du film de la saison, pente
COUNTER_BAIT, COUNTER_WINDOW = 0.8, 6      # counter : à quel point la défense se trompe quand les dernières courses sont toutes parties de l'autre côté, nombre de courses regardées
HALFTIME_REVIEW = 4.0                      # un staff parfait : ce qu'il revoit au vestiaire compte comme vu 4 fois de plus
PRESEASON_STARTER_QUARTERS = {1: 1, 2: 2, 3: 1}      # quarts joués par les titulaires aux matchs de présaison 1, 2 et 3 (le reste : seconde puis troisième garde)
PRESEASON_STARTERS = {"QB": 1, "RB": 2, "FB": 1, "WR": 3, "TE": 2, "OL": 5, "DL": 4, "LB": 3, "CB": 3, "S": 2, "K": 1, "P": 1, "LS": 1}


class Game(gameclock.RealClock):
    def __init__(self, home: TeamSheet, away: TeamSheet, seed=None, playoff: bool = False, controllers=None, plans=None, history=None,
                 engine: str = "abstract", keep_traces: bool = True, preseason: int = 0, neutral: bool = False, real_clock: bool = False, weather=None, injury_info=None, traits=None, big_game: bool = False):
        # traits : {id: codes} (Game/traits.py), None : coupés, rien ne change ; big_game : prime time ou playoffs
        # injury_info : diagnostic des blessures (Game/injury_draw.py), None : zone et durée décidées après le match
        # weather : météo du match (Game/weather.py) ; None : temps calme, rien ne change
        # real_clock : play clock et horloge réelles (FootballEngine/gameclock.py), pour le match en 3D
        # preseason : numéro du match de présaison (1 à 3) ; les titulaires ne jouent qu'une partie du match, puis la rotation fait jouer les remplaçants (voir PRESEASON_*)
        # engine : « abstract » (moteur de référence, simulation de la ligue) ou « 2d » (les jeux de FootballEngine.plays2d sont joués dans
        # l'espace, les autres restent abstraits) ; keep_traces : garder les positions de chaque action 2D (PlayEvent.trace) pour les rejouer
        if engine not in ENGINES:
            raise ValueError(f"Unknown engine: {engine}")
        self.engine, self.keep_traces = engine, keep_traces
        self._clock_init(real_clock)
        self.ball_y = GEO.MID                    # position du ballon en largeur (moteur 2D : replacé entre les hash marks)
        # history : tendances observées pendant la saison {équipe: {off, cov, blitz}} (FootballEngine.season_tendencies) : scouting préalable
        self.plans = plans or {}                 # {équipe: gameplan.Plan} : focus de la semaine (aucun = pas de bonus)
        # controllers : {équipe: objet} avec offense_call(state, game), defense_call(state, off_personnel, game), fourth_down(state, options, game)
        # (retournent None pour laisser l'IA décider) : permet de piloter une équipe depuis une interface sans toucher au moteur
        self.controllers = controllers or {}
        home, away = home.fresh(), away.fresh()                    # copies du match : énergie, blessures et bonus de coachs propres à ce match
        self.teams = {home.name: home, away.name: away}
        self.home, self.away = home, away
        self.rng = random.Random(seed)
        self._seed = seed
        for _sheet in (home, away):                    # audibles et paquet no huddle fixés par le joueur (Teams/team_settings.json)
            TSET.apply(_sheet)
        self.audibles = AU.ENABLED                  # audibles du staff (responsabilité du coordinateur par défaut) ; False : aucun
        self._audible_info = {}
        self._nh = False                      # le jeu en cours se joue en no huddle (personnel figé, pas d'audible défensif, horloge plus rapide)
        self._last_snap = None                # dernier snap : (équipe en attaque, personnel offensif, personnel défensif, numéro de son événement)
        self._nh_packages = {}
        self._credit_rng = random.Random(f"credit-{seed}") if seed is not None else random.Random()     # à part aussi (FootballEngine/credit.py)
        form_rng = random.Random(f"day-form-{seed}") if seed is not None else random.Random()     # à part : ne décale pas le tirage du match
        for t in (home, away):                                       # forme du jour : un joueur irrégulier (consistency basse) varie plus
            for lst in t.players.values():
                for p in lst:
                    p.day_form = KN.day_form(p.consistency, form_rng)
        self.neutral = bool(neutral)                                    # Super Bowl : pas d'avantage à domicile
        if not self.neutral:
            for sheet, edge in ((home, HOME_EDGE), (away, -HOME_EDGE)):
                for lst in sheet.players.values():
                    for p in lst:
                        p.day_form += edge
        self.playoff = playoff
        self.preseason = int(preseason or 0)
        self.weather = weather
        self.injury_info = injury_info
        self.playing_hurt = {}                  # {id: (équipe, joueur)} : renvoyés sur le terrain avec une vraie blessure, ils risquent l'aggravation
        self.ruled_out, self.sent_back = set(), set()
        penalties, self._wx = WX.effects(weather)
        self.big_game = bool(big_game or playoff)
        self._taunt_rng = random.Random(f"taunt-{seed}") if seed is not None else random.Random()
        for sheet in (home, away):
            for lst in sheet.players.values():
                for p in lst:
                    WX.apply(p, penalties, self._wx["slip"])
        if traits:
            self._apply_traits(traits)
        self._base_depth: Dict[str, Dict[str, List]] = {}
        self.tiers = {home.name: 0, away.name: 0}          # garde sur le terrain : 0 titulaires, 1 deuxième, 2 troisième (présaison, match plié, ou choix du coach)
        self.tier_choice: Dict[str, int] = {}               # garde imposée par le joueur ({équipe: 0 à 2}) ; absente : le staff décide
        self._tier_notes: List[str] = []                    # changements de garde à raconter sur la prochaine action
        self.score = {home.name: 0, away.name: 0}
        self.quarter, self.clock = 1, 900
        self.offense = self.rng.choice([home.name, away.name])           # équipe qui reçoit le coup d'envoi
        self.first_receiver = self.offense
        self.yard, self.down, self.dist = 25, 1, 10
        self.events: List[PlayEvent] = []
        self.stats: Dict[str, Dict] = {}
        self.tend = {t.name: ai_mod.Tendencies() for t in self.teams.values()}      # ce que CHAQUE équipe sait de l'autre
        self._history = history or {}
        self._seed_scouting(self._history)
        self.adjust = {t.name: {} for t in self.teams.values()}
        self.injuries: List[Dict] = []
        self._mom_applied = {home.name: False, away.name: False}
        self.speeches: Dict[str, str] = {}
        self.momentum = {home.name: 0.0, away.name: 0.0}            # élan de chaque équipe (-1 à 1) : touchdowns, turnovers ; joue sur le moral des joueurs
        self.ai_off = {t.name: ai_mod.OffenseAI(t.oc, t.hc, self.rng) for t in self.teams.values()}
        for caller in self.ai_off.values():
            caller.weather_passing = self._wx["passing"]
        for _t in self.teams.values():
            self.ai_off[_t.name].motion_rng = random.Random(f"{seed}|motion-call|{_t.name}") if seed is not None else random.Random()
        for _name, _ai in self.ai_off.items():
            _ai.plan = self.plans.get(_name)
        self.ai_def = {t.name: ai_mod.DefenseAI(t.dc, t.hc, self.rng) for t in self.teams.values()}
        for _name, _t in self.teams.items():                          # le coordinateur appelle d'après ce que ses joueurs savent jouer
            self.ai_off[_name].know = self._knowledge(_t, "offense")
            self.ai_def[_name].know = self._knowledge(_t, "defense")
            self.ai_def[_name].press_corners = R.press_corners(_t)
        if self.preseason:                                            # présaison : chacun cache une partie de son jeu (coach_book.hidden)
            for _name, _t in self.teams.items():
                _choice = TSET.get(_name).get("preseason_show")
                self.ai_off[_name].hide(CB.hidden(_t.oc, _choice))
                self.ai_def[_name].hide(CB.hidden(_t.dc, _choice))
        self._load_film(history or {})
        self.overtime = False
        self._kickoff_pending = True
        self._units: Dict = {}
        self.timeouts = {home.name: 3, away.name: 3}
        self._pending_td = None
        self._pending_kick_by = None
        self._tack = None                       # faute de la défense à ajouter au bout de l'action
        self._kicking_team = self.other(self.first_receiver)
        self._ot_possessions = 0
        self._ot_first_td = False
        self._ot_safety = False
        self._ot_mark = {home.name: 0, away.name: 0}
        self._two_minute = False
        self._two_minute_hit = False

    # ------------------------------------------------------------------ utilitaires
    def other(self, name: str) -> str:
        return self.away.name if name == self.home.name else self.home.name

    def situation(self) -> Situation:
        return Situation(self.quarter, self.clock, self.down, self.dist, self.yard, self.offense, self.other(self.offense), dict(self.score))

    def state(self) -> ai_mod.State:
        return ai_mod.State(self.down, self.dist, self.yard, self.quarter, self.clock, self.score[self.offense] - self.score[self.other(self.offense)],
                            self.teams[self.offense].hc.aggressiveness)

    def _load_film(self, history):
        """Le film de chaque coordinateur (FootballEngine/film.py) : ce que l'adversaire connaît de lui avant le coup d'envoi."""
        self.film = {n: (history.get(n) or {}).get("film") or {"off": {}, "def": {}} for n in self.teams}
        self._sits_seen = {n: {"off": {}, "def": {}} for n in self.teams}          # ce que le match en cours montre de ses habitudes
        self._film_known: Dict = {}
        for n in self.teams:
            if self.film[n]["off"]:
                self.ai_off[n].worn = lambda pid, n=n: self._known_by_film(n, FILM.play_key(pid))

    def _known_by_film(self, off_name: str, key: str) -> float:
        k = (off_name, key)
        if k not in self._film_known:
            self._film_known[k] = FILM.known(self.film[off_name]["off"], key, self.teams[self.other(off_name)].dc.gameplanning)
        return self._film_known[k]

    def _moment(self):
        """Moment du match au sens des habitudes (coach_book.situation)."""
        last = next((e for e in reversed(self.events) if e.type in ("run", "pass", "sack")), None)
        return CB.situation(self.down, self.dist, self.yard, bool(last and last.turnover and last.situation.offense != self.offense),
                            bool(last and last.type == "sack" and last.situation.offense == self.offense and self.down > 1))

    def _tell(self, team: str, side: str, sit, quality: float):
        return FILM.tell(self.film[team][side], sit, quality, self._sits_seen[team][side].get(sit)) if sit else None

    def _seed_scouting(self, history):
        """Chaque équipe démarre avec ce que la saison lui a appris de l'adversaire ; un bon coordinateur s'en sert davantage."""
        for viewer in self.teams.values():
            other = self.teams[self.other(viewer.name)]
            h = history.get(other.name)
            if not h:
                continue
            q_def = R.clip((viewer.dc.gameplanning - 40.0) / 50.0, 0.2, 1.0)
            q_off = R.clip((viewer.oc.play_calling - 40.0) / 50.0, 0.2, 1.0)
            self.tend[viewer.name].seed(other.name, off=h.get("off"), scale=q_def)
            self.tend[viewer.name].seed(other.name, cov=h.get("cov"), blitz=h.get("blitz"), scale=q_off)
            self.tend[viewer.name].seed_special(other.name, h.get("special"), scale=q_def)
            self.tend[viewer.name].seed_looks(other.name, h.get("looks"), scale=q_def)

    # ------------------------------------------------------------------ rotation, fatigue, blessures
    ST_SCALE = {"KO": 1.6, "KR": 1.6, "PUNT": 1.2, "PR": 1.2, "FG": 0.6, "FGB": 0.7}      # intensité des équipes spéciales (blessures, fatigue)

    def _st_snap(self, *plays):
        """Une action d'équipes spéciales : chaque joueur des alignements (team, phase) compte un snap ST, se fatigue et peut se blesser comme sur le terrain."""
        on_field, scale = {}, 0.0
        for team, phase in plays:
            unit = [p for _, p in ST_.unit(self.teams[team], phase)]
            on_field.setdefault(team, []).extend(unit)
            scale = max(scale, self.ST_SCALE[phase])
            for p in unit:
                self._bump(p, team, st_snaps=1)
        self._after_snap(on_field, scale)

    # -------- retour d'un blessé (votre décision en match, Game/live_match.py) : le diagnostic n'est connu qu'après le match
    EVALUATION = 8                  # actions avant que le staff vous laisse le choix
    HURT_PENALTY = 5.0              # points perdus sur chaque note en jouant blessé
    AGGRAVATION = 0.02              # chance par action sur le terrain

    def injury_status(self, record: dict) -> str:
        """« evaluating », « questionable » (à vous de décider), « back » ou « out ». Grave (sorti soutenu, en voiturette ou civière) : out d'office."""
        pid = record["player_id"]
        if record.get("level", 3) >= 2 or pid in self.ruled_out:
            return "out"
        if pid in self.sent_back:
            return "back"
        return "questionable" if len(self.events) >= record["play_id"] + self.EVALUATION else "evaluating"

    def injury_record(self, player_id: str) -> Optional[dict]:
        return next((r for r in reversed(self.injuries) if r["player_id"] == player_id), None)

    def injury_decision(self, player_id: str, send_back: bool):
        """Renvoyer un blessé « questionable » sur le terrain, ou le déclarer out pour le reste du match."""
        record = self.injury_record(player_id)
        if not record or self.injury_status(record) not in ("questionable", "back"):
            raise ValueError("No decision to make on this player.")
        sheet = self.teams[record["team"]]
        p = next(x for x in sheet.players.get(record["position"], []) if x.id == player_id)
        if not send_back:
            p.out = True
            self.ruled_out.add(player_id)
            self.sent_back.discard(player_id)
            self.playing_hurt.pop(player_id, None)
            return
        if player_id in self.sent_back:
            return
        self.sent_back.add(player_id)
        p.out = False
        if record.get("weeks", 0) > 0:          # vraiment touché : diminué, et ça peut empirer (simplement sonné : il revient comme avant)
            p.a = {k: (v if k == "durability" else v - self.HURT_PENALTY) for k, v in p.a.items()}
            self.playing_hurt[player_id] = (record["team"], p)

    def _aggravations(self, on_field):
        for pid, (team, p) in list(self.playing_hurt.items()):
            if p not in on_field.get(team, []) or self.rng.random() >= self.AGGRAVATION:
                continue
            p.out = True
            del self.playing_hurt[pid]
            self.ruled_out.add(pid)
            record = self.injury_record(pid)
            record.update(weeks=record["weeks"] + self.rng.randint(3, 6), level=2, hit=record.get("hit", 0.0) + 3.0, play_id=len(self.events))
            detail = {k: record[k] for k in ("part", "weeks", "complication", "hit", "level")}
            ev = self._new_event("injury", 0, result=p.position, flags=[team])
            ev.players, ev.matchups = {"player": self._who(p)}, {"injury": detail}
            self._emit(ev, ev.situation)

    def _after_snap(self, on_field: Dict[str, list], scale: float = 1.0):
        """Fatigue, récupération et blessures après une action ; les blessés sortent du match et sont remplacés par la rotation."""
        if self.playing_hurt:
            self._aggravations(on_field)
        for p in rotation.after_snap(on_field, self.teams, self.rng, scale=scale):
            team = next(t for t, sheet in self.teams.items() if p in sheet.players.get(p.position, []))
            detail = self.injury_info(team, p) if self.injury_info else {}
            self.injuries.append({"team": team, "player_id": p.id, "name": p.name, "position": p.position, "play_id": len(self.events), **detail})
            ev = self._new_event("injury", 0, result=p.position, flags=[team])
            if detail:
                ev.matchups = {"injury": detail}
            ev.players = {"player": self._who(p)}
            self._emit(ev, ev.situation)

    def _tackle(self, ev, dfn, res, tackler, team: str, tfl: int = 0):
        """
        Le plaquage au bilan. Une part des plaquages se fait à deux : celui qui est arrivé avec (en 2D le défenseur le plus proche du porteur, s'il est au contact ; sinon
        un des onze au hasard de leur poste). Comme en NFL, `tackles` compte les deux joueurs et `assist_tackles` dit combien étaient partagés. Tirage à part : le match ne bouge pas.
        """
        rng = random.Random(f"{self._motion_key()}|{tackler.id}|assist")
        helper = getattr(res, "helper", None)
        if res.trace is None and helper is None and not (res.matchups or {}).get("engine") == "2d":
            pool = [p for p in dfn.dl + dfn.lb + dfn.s + dfn.cb if p is not tackler]
            helper = rng.choices(pool, [ASSIST_BY.get(p.position, 0.5) for p in pool])[0] if pool else None
            chance = ASSIST_RAPID
        else:
            chance = ASSIST_2D
        both = helper is not None and helper is not tackler and rng.random() < chance
        self._bump(tackler, team, tackles=1, assist_tackles=int(both), tfl=tfl)
        if both:
            ev.players["assist"] = self._who(helper)
            self._bump(helper, team, tackles=1, assist_tackles=1)

    def _bump(self, p: Optional[Player], team: str, **amounts):
        if p is None:
            return
        e = self.stats.setdefault(p.id, {"team": team, "name": p.name, "position": p.position, **{k: 0 for k in STAT_FIELDS}})
        for k, v in amounts.items():
            e[k] += v

    @staticmethod
    def _who(p: Optional[Player]):
        return {"id": p.id, "name": p.name, "position": p.position} if p else None

    def _emit(self, ev: PlayEvent, before: Situation):
        ev.score_after = dict(self.score)
        ev.next_situation = self.situation()
        if self._tier_notes and ev.type in ("run", "pass", "sack"):
            ev.flags = list(ev.flags) + self._tier_notes
            self._tier_notes = []
        if self.real:
            self._stamp(ev)
        elif ev.situation.quarter == self.quarter:             # fin de quart, avertissement des deux minutes : l'action n'a pris que le temps qui restait (temps de possession)
            ev.seconds = max(0, min(ev.seconds, ev.situation.clock - self.clock))
        self.events.append(ev)
        return ev

    def _new_event(self, kind: str, seconds: int, **kw) -> PlayEvent:
        return PlayEvent(len(self.events) + 1, kind, self.situation(), seconds=seconds, **kw)

    def _scene(self, ev, build, *args, teams=None):
        """Trace d'affichage d'une action résolue sans espace (FootballEngine/scenes2d.py) : après coup, avec son propre hasard, donc sans effet sur le match."""
        if self.engine != "2d" or not self.keep_traces:
            return
        ev.trace = build(*args)
        if ev.trace is not None and teams:
            ev.trace["teams"] = {"O": teams[0], "D": teams[1]}

    def _scene_seed(self, ev):
        return (self.home.name, self.away.name, ev.play_id, ev.situation.quarter, ev.situation.clock)

    # ------------------------------------------------------------------ temps
    def _clock_mode(self):
        return ai_mod.clock_mode(self.quarter, self.clock, self.score[self.offense] - self.score[self.other(self.offense)], self.teams[self.offense].hc.aggressiveness, self.yard)

    def _chewing(self) -> bool:
        return ai_mod.chew_clock(self.quarter, self.clock, self.score[self.offense] - self.score[self.other(self.offense)], self.yard)

    def _hurry(self) -> bool:
        return self._clock_mode() == "hurry"                           # 2-minute drill (fin de mi-temps, ou fin de match en étant mené)

    def _runoff(self, kind: str, clock_stops: bool) -> int:
        total = self._runoff_total(kind, clock_stops)
        return self._split(kind, clock_stops, total) if self.real else total

    def _runoff_total(self, kind: str, clock_stops: bool) -> int:
        """Secondes entre le snap de cette action et le snap suivant."""
        rng = self.rng
        if kind in ("kneel",):
            return 40
        if self._hurry() or clock_stops:
            return int(rng.uniform(5, 9)) if clock_stops else int(rng.uniform(14, 24))
        if kind != "penalty" and self._clock_mode() == "milk":                  # 5-minute offense : le snap part avec l'horloge de jeu presque écoulée
            total = int(R.clip(rng.gauss(42.5, 1.5), 38, 44))
            return min(total, max(5, self.clock - 3)) if self._chewing() else total       # field goal de la gagne : il reste de quoi le botter
        base = {"run": 41, "pass": 36, "sack": 39, "scramble": 36, "penalty": 8}.get(kind, 30)
        if self._nh and kind != "penalty":                                   # pas de huddle : le snap part plus vite
            base -= NH.RUNOFF_GAIN
        tempo = self.teams[self.offense].oc.tempo                      # une attaque rapide enchaîne plus vite, une attaque lente fait tourner l'horloge
        return max(6, int(rng.gauss(base - 0.06 * (tempo - 50), 4)))

    def _tick(self, seconds: int):
        before = self.clock
        self.clock = max(0, self.clock - seconds)
        self._two_minute_hit = False
        if self.real:                                       # l'action va à son terme, l'arrêt vient après
            if self.quarter in (2, 4) and before > 120 >= self.clock > 0:
                self._two_minute = self._two_minute_hit = True
                self._dead()
            return
        if self.quarter in (2, 4) and before > 120 >= self.clock > 0 and seconds > 6:      # « two-minute warning » : l'horloge s'arrête à 2:00
            self.clock = 120
            self._two_minute = True
            self._two_minute_hit = True                  # cette action s'est arrêtée sur l'avertissement (un temps mort ne rend pas de temps)

    # ------------------------------------------------------------------ changements de possession
    def _flip(self, new_yard: int):
        self.offense = self.other(self.offense)
        self._dead()
        self.ball_y = GEO.MID
        self.yard, self.down, self.dist = int(R.clip(new_yard, 1, 99)), 1, 10
        self.dist = min(10, 100 - self.yard)

    def _kickoff(self, kicking: str, from_safety: bool = False):
        rng = self.rng
        kicker = self.teams[kicking].best("K")
        if not from_safety and self._onside_choice(kicking):
            return self._onside(kicking, kicker)
        power = kicker.mix(kick_power=.7, kick_accuracy=.3) if kicker else 70.0
        base = R.clip(TOUCHBACK_BASE + 0.004 * (power - 80) + self._st_bonus(kicking, 0.004), 0.05, 0.55)
        kick = self._kickoff_call(kicking, base)
        touchback = rng.random() < KO.touchback_chance(kick, base)
        receiving = self.other(kicking)
        ret = dropped = None
        abs_td = False
        if touchback:
            start = TOUCHBACK_SPOT
        elif self.engine == "2d" and RT.ENABLED:        # retour joué dans l'espace (FootballEngine/returns2d.py)
            ret = RT.kickoff_return(self.teams[receiving], self.teams[kicking], kicker, rng, self._st_edge(receiving, kicking), self.keep_traces, KO.LAND[kick])
            start = TOUCHBACK_SPOT if ret.end_x < 1.0 else int(round(R.clip(ret.end_x, 1, 99)))
        else:
            start = int(R.clip(rng.gauss(29 + KO.ABSTRACT_START[kick] + 0.6 * self._st_edge(receiving, kicking), 6), 12, 55))
            abs_td = rng.random() < max(0.0, KR_TD_RATE + 0.001 * self._st_edge(receiving, kicking))
            dropped = self._credit_return("kickoff", receiving, kicking, rng.randint(85, 99) if abs_td else max(0, start - KICKOFF_CATCH), abs_td)
        ev = self._new_event("kickoff", 0, result="touchback" if touchback else "return", yards=start, flags=[f"kick_{kick}"])
        ev.players = {"kicker": self._who(kicker)}
        if self.real and not touchback:
            ev.seconds = min(self.clock, gameclock.KICK_RETURN)
            self._tick(ev.seconds)
        self.offense = kicking
        self._flip(start)
        if ret is not None:
            self._return_event(ev, ret, receiving, kicking)
        elif abs_td:
            ev.touchdown = True
            self._score_touchdown(ev, receiving)
        elif dropped:
            self._return_fumble(ev, R.own_recovery(rng, dropped[3], dropped[2], start, "return"), dropped[0], dropped[1], receiving, kicking)
        if touchback:
            self._scene(ev, SCN.kickoff_touchback, self.teams[receiving], self.teams[kicking], kicker, self._scene_seed(ev), teams=(receiving, kicking))
        self._emit(ev, ev.situation)
        self._st_snap((kicking, "KO"), (receiving, "KR"))
        self._after_return_td()

    def _kickoff_call(self, kicking: str, base: float) -> str:
        """Full power ou placement kick (FootballEngine/kickoff_calls.py) : votre choix, sinon celui du coach IA."""
        fn = getattr(self.controllers.get(kicking), "kickoff_call", None)
        picked = fn(KO.advise(self.score[kicking] - self.score[self.other(kicking)], self.quarter, self.clock), self) if fn else None
        return picked if picked in KO.CALLS else KO.ai_call(base, self.rng)

    # --- onside kick
    def _onside_wanted(self, kicking: str) -> bool:
        """IA : onside quand il faut récupérer le ballon (menée en fin de match, plus tôt si deux possessions de retard)."""
        if self.overtime or self.quarter < 4:
            return False
        diff = self.score[kicking] - self.score[self.other(kicking)]
        return (-8 <= diff < 0 and self.clock <= 150) or (-16 <= diff <= -9 and self.clock <= 420) or (-24 <= diff <= -17 and self.clock <= 600)

    def _onside_choice(self, kicking: str) -> bool:
        ctrl = self.controllers.get(kicking)
        fn = getattr(ctrl, "onside", None) if ctrl else None
        ans = fn(self, kicking) if fn else None
        return self._onside_wanted(kicking) if ans is None else bool(ans)

    def _onside(self, kicking: str, kicker):
        """Onside kick : l'équipe qui reçoit l'attend (situation évidente : hands team) ou non (surprise, bien plus souvent réussie)."""
        receiving = self.other(kicking)
        expected = self._onside_wanted(kicking)
        edge = self._st_edge(receiving, kicking)
        trace = None
        if self.engine == "2d" and RT.ENABLED:
            r = RT.onside_2d(self.teams[receiving], self.teams[kicking], kicker, self.rng, expected, edge, self.keep_traces)
            won, spot, who, trace = r.kicking_recovers, r.spot_x, r.recoverer, r.trace
        else:
            base = RT.ONSIDE.ABSTRACT_EXPECTED if expected else RT.ONSIDE.ABSTRACT_SURPRISE
            won = self.rng.random() < P2D.logistic(math.log(base / (1 - base)) - edge / 14.0)
            spot, who = 100.0 - 45.0 - self.rng.uniform(0.0, 4.0), None
            team = self.teams[kicking if won else receiving]
            pool = team.players.get("WR", [])[2:4] + team.players.get("TE", [])[1:2] + team.players.get("LB", [])[2:4]
            who = self.rng.choice(pool) if pool else None
        ev = self._new_event("kickoff", 3, result="onside_recovered" if won else "onside_lost", yards=int(round(spot)))
        ev.flags.append("onside")
        if not expected:
            ev.flags.append("surprise")
        ev.players = {"kicker": self._who(kicker), "recoverer": self._who(who)}
        if trace is not None:
            trace["teams"] = {"O": receiving, "D": kicking}
            ev.trace = trace
        self._tick(3)
        if won:                                               # l'équipe qui a botté garde le ballon là où il a été récupéré
            self.offense = kicking
            self.ball_y = GEO.MID
            self.yard, self.down = int(R.clip(round(100 - spot), 1, 99)), 1
            self.dist = min(10, 100 - self.yard)
            ev.turnover = False
        else:
            self.offense = kicking
            self._flip(int(R.clip(round(spot), 1, 99)))
        self._emit(ev, ev.situation)

    # ------------------------------------------------------------------ une action
    def _penalty_roll(self, ctx=None) -> Optional[PlayEvent]:
        """Faute d'avant-snap : 5 yards, l'action n'a pas lieu. ctx : (appel, formation, unités, appel défensif) quand le jeu est déjà choisi (fouls2d)."""
        rng = self.rng
        hc_off, hc_def = self.teams[self.offense].hc, self.teams[self.other(self.offense)].hc
        forced = self._hard_count()
        if forced is None and rng.random() >= PENALTY_RATE * R.clip(1.0 + 0.006 * ((70 - hc_off.discipline) + (70 - hc_def.discipline)) / 2, 0.6, 1.5):
            return None
        if not self._go_snap():
            return None
        crowd = CROWD_PENALTY if not self.neutral and self.offense == self.away.name else -CROWD_PENALTY if not self.neutral else 0.0
        on_offense = forced if forced is not None else rng.random() < R.clip(0.5 + crowd + 0.004 * (70 - hc_off.discipline) - 0.004 * (70 - hc_def.discipline), 0.25, 0.75)
        ev = self._new_event("penalty", 0)
        yard = float(self.yard)
        if on_offense:
            yards = drawn = -5
            ev.result, ev.yards = "offense_penalty", yards
            self.yard = max(1, self.yard + yards)
            self.dist += -yards
        else:
            yards = drawn = 5
            yards = min(yards, 100 - self.yard - 1) if self.yard < 99 else 0
            ev.result, ev.yards = "defense_penalty", yards
            self.yard += yards
            self.dist -= yards
            if self.dist <= 0:
                self.down, self.dist, ev.first_down = 1, min(10, 100 - self.yard), True
        ev.seconds = self._runoff("penalty", False)
        self._foul(ev, ctx, yard, on_offense, drawn)
        self._tick(ev.seconds)
        return ev

    def _foul(self, ev, ctx, yard: float, on_offense: bool, drawn: int):
        """Nom et scène de la pénalité (moteur 2D) : après coup, avec leur propre hasard, donc sans effet sur le match."""
        if self.engine != "2d":
            return
        off_t, def_t, seed = self.teams[ev.situation.offense], self.teams[ev.situation.defense], self._scene_seed(ev)
        foul, kind = FOUL.pick(on_offense, drawn, ctx[0].kind if ctx else None, seed)
        ev.flags.append(f"foul_{foul}")
        self._scene(ev, SCN.penalty, off_t, def_t, yard, self.ball_y, on_offense, ev.yards, seed, ctx)

    # --- fautes pendant l'action : elles viennent de ce qui s'est passé (bloqueur battu, QB frappé, plaquage)
    def _live_foul(self, ev, res, kind: str, ball_y: float) -> bool:
        """
        Faute commise pendant l'action qui vient d'être jouée, avant de l'enregistrer. True : l'action ne compte pas (elle revient, ou la défense est punie depuis la ligne de départ).
        Une faute de la défense sur une action qui a gagné du terrain s'ajoute à la fin de l'action (`_tack_on`).
        """
        hc_off, hc_def = self.teams[self.offense].hc, self.teams[self.other(self.offense)].hc
        crowd = CROWD_PENALTY if not self.neutral and self.offense == self.away.name else -CROWD_PENALTY if not self.neutral else 0.0
        share = R.clip(0.5 + crowd + 0.004 * (70 - hc_off.discipline) - 0.004 * (70 - hc_def.discipline), 0.25, 0.75)
        rate = LIVE_FOUL_RATE * R.clip(1.0 + 0.006 * ((70 - hc_off.discipline) + (70 - hc_def.discipline)) / 2, 0.6, 1.5)
        found = FOUL.live(res, kind, self.rng, rate * share, rate * (1.0 - share), 100 - self.yard)
        if found is None:
            return False
        foul, yards = found
        gain, lost = FOUL.outcome(res)
        moved = gain is not None and not lost and gain > 0
        short = gain is None or gain < self.dist
        if yards < 0:                                        # faute de l'attaque : la défense choisit entre la punition et l'action telle qu'elle s'est finie
            if not self._takes_penalty(foul, yards, res, kind, gain, lost):
                ev.offense_call["declined"] = foul
                return False
        elif moved and not (self.down == 4 and short):       # faute de la défense, l'action compte : les yards s'ajoutent au bout
            if self.yard + gain < 100:
                self._tack = (foul, yards, FOUL.show(res, foul, kind), getattr(res, "trace", None) is not None)
            return False
        wiped = {"kind": kind, "result": getattr(res, "kind", "rush"), "yards": int(gain or 0), "touchdown": bool(moved and self.yard + gain >= 100)}
        ev.type, ev.flags, ev.matchups = "penalty", [f"foul_{foul}"], {"wiped": wiped}
        ev.players = self._fouler(FOUL.show(res, foul, kind), self.offense if yards < 0 else self.other(self.offense))
        ev.trace, self.ball_y = getattr(res, "trace", None), ball_y
        self._enforce(ev, yards)
        play, self._play_len = self._play_len, gameclock.DEFAULT_PLAY
        ev.seconds = self._runoff("penalty", False)
        if self.real:                                        # l'action a été jouée : elle a pris son temps, puis l'horloge repart quand le ballon est prêt (sauf passe incomplète)
            ev.seconds = int(round(R.clip(play, 2.0, 14.0)))
            self.pre["run"] = gain is not None and not lost
        self._tick(ev.seconds)
        return True

    def _takes_penalty(self, foul: str, yards: int, res, kind: str, gain, lost: bool) -> bool:
        """
        Accepter ou refuser une faute de l'attaque : la défense compare les deux suites (down, distance, place du ballon). Votre contrôleur décide si le choix se discute ;
        quand une des deux est nettement meilleure (interception, touchdown effacé), personne ne vous le demande.
        """
        me = self.other(self.offense)
        back = max(yards, -(self.yard // 2)) if self.yard < 20 else yards
        accept = {"down": self.down, "distance": self.dist - back, "yard": self.yard + back}
        spot = self.yard + (gain or 0)
        if lost:
            decline = {"lost": True, "yard": spot}
        elif spot >= 100:
            decline = {"touchdown": True, "yard": 100}
        elif gain is not None and gain >= self.dist:
            decline = {"down": 1, "distance": min(10, 100 - spot), "yard": spot}
        else:
            decline = {"down": self.down + 1, "distance": self.dist - (gain or 0), "yard": spot}
            if decline["down"] > 4:
                decline = {"lost": True, "yard": spot}
        worth = ai_mod.penalty_worth(decline) - ai_mod.penalty_worth(accept)          # ce que l'attaque perd si la faute est acceptée
        advice = worth > 0.0
        ctrl = self.controllers.get(me)
        if ctrl is not None and hasattr(ctrl, "penalty") and abs(worth) < CLEAR_PENALTY:
            ans = ctrl.penalty({"foul": FOUL.NAMES[foul], "yards": abs(back), "play": kind, "result": getattr(res, "kind", "rush"), "gain": int(gain or 0), "accept": accept, "decline": decline, "suggested": advice}, self)
            if ans is not None:
                return bool(ans)
        return advice

    def _fouler(self, name, team: str) -> dict:
        p = next((p for lst in self.teams[team].players.values() for p in lst if p.name == name), None) if name else None
        return {"fouler": self._who(p)} if p is not None else {}

    def _enforce(self, ev, yards: int):
        """Avance ou recule le ballon ; jamais plus de la moitié de la distance à l'en-but. Faute de 10 yards ou plus de la défense : 1re tentative."""
        if yards < 0:
            yards = max(yards, -(self.yard // 2)) if self.yard < 20 else yards
            ev.result = "offense_penalty"
            self.dist -= yards
        else:
            yards = min(yards, max(1, (100 - self.yard) // 2)) if self.yard > 70 else yards
            ev.result, ev.first_down = "defense_penalty", True
        self.yard = int(R.clip(self.yard + yards, 1, 99))
        ev.yards = yards
        if yards > 0:
            self.down, self.dist = 1, min(10, 100 - self.yard)

    def _tack_on(self):
        """Faute de la défense au bout d'une action qui compte : un événement à part, sans temps écoulé."""
        found, self._tack = self._tack, None
        if found is None or self._pending_td or self._pending_kick_by:
            return
        foul, yards, who, shown = found
        ev = self._new_event("penalty", 0, flags=[f"foul_{foul}", "tacked_on"])
        ev.players = self._fouler(who, self.other(self.offense))
        if self.real:
            self._runoff("penalty", False)                    # play clock de 25 secondes après une faute
        if not shown:                                         # le mouchoir est déjà tombé pendant l'action : on ne remet pas les équipes en place pour le montrer une deuxième fois
            self._scene(ev, SCN.penalty, self.teams[self.offense], self.teams[self.other(self.offense)], float(self.yard), self.ball_y, False, yards, self._scene_seed(ev))
        self._enforce(ev, yards)
        self._emit(ev, ev.situation)

    def _play(self):
        rng = self.rng
        self._nh = False
        off_t, def_t = self.teams[self.offense], self.teams[self.other(self.offense)]
        if self.real and not self._plan_snap():
            return None                                      # le quart s'est terminé avant le snap
        late = self.real and (self._human(off_t.name) or self._human(def_t.name))         # horloge réelle : la pénalité d'avant-snap tombe au snap, jamais avant votre appel (attaque ou défense)
        s = self.state()
        if s.quarter == 4 and s.diff > 0 and self.down <= 3 and 0 < self.clock <= self._kneel_window():
            return self._kneel()
        if self.down == 4:
            kicker = off_t.best("K")
            fg_dist = 100 - self.yard + 17
            p_fg = self._fg_probability(off_t.name, fg_dist, kicker, self._st_bonus(off_t.name, 0.01))
            choice = ai_mod.fourth_down_choice(s, off_t.hc, p_fg, fg_dist)
            ctrl = self.controllers.get(off_t.name)
            picked = ctrl.fourth_down(s, {"fg_distance": fg_dist, "fg_probability": p_fg, "suggested": choice}, self) if ctrl and hasattr(ctrl, "fourth_down") else None
            if picked in ("go", "fg", "punt"):
                choice = picked
            if choice in ("fg", "punt"):
                return self._special(off_t, choice)
        elif self._kick_now(s, off_t):
            return self._special(off_t, "fg")
        if self._wants_spike(off_t):
            return self._spike()
        pen = None if late else self._penalty_roll()
        if pen:
            return self._emit(pen, pen.situation)
        side_strength = self._side_strength(off_t)
        mode = self._clock_mode()
        self._sit = self.ai_off[off_t.name].sit = self.ai_def[def_t.name].sit = self._moment()
        self._nh = NH.wants(self._motion_key() or f"noseed|{len(self.events) + 1}", off_t.oc.tempo, off_t.oc.scheme, mode, self.quarter)
        self.ai_off[off_t.name].nh_package = set(self._nh_package(off_t)) if self._nh else None
        call = self._custom(off_t.name, "offense_call", s, validate=ai_mod.validate_off_call) or \
            self.ai_off[off_t.name].call(s, self.tend[off_t.name], def_t.name, def_t.dc, side_strength)
        if call.kind == "spike":
            return self._spike()
        if call.kind == "delay":
            return self._delay_of_game()
        if call.kind in ("fg", "punt"):                                             # field goal ou punt appelé avant la 4e tentative (coup de pied de la victoire, quick kick)
            return self._special(off_t, call.kind)
        if call.no_huddle is not None:                                              # votre choix (case « No huddle ») ; la 5-minute offense n'y va jamais
            self._nh = bool(call.no_huddle) and mode != "milk"
            self.ai_off[off_t.name].nh_package = None
        dcall = self._custom(def_t.name, "defense_call", s, call.personnel, validate=ai_mod.validate_def_call)
        own_defense = dcall is not None                                             # vos tags sont les vôtres : le carnet ne les change pas
        dcall = dcall or self.ai_def[def_t.name].call(s, call.personnel, self.tend[def_t.name], off_t.name, off_t.oc)
        if self._nh:
            call, dcall = self._freeze_personnel(off_t.name, call, dcall)
        formation = call.formation or ai_mod.OffenseAI._formation(self.ai_off[off_t.name], call.kind, s, call.personnel)
        if not call.custom:
            formation = canonical_formation(formation, call.personnel)
        if call.formation:
            call.formation = formation
        off = R.build_off_unit(off_t, OFF_PERSONNEL[call.personnel], call.kind, s.distance, self.rng)
        dfn = R.build_def_unit(def_t, DEF_PERSONNEL[dcall.personnel], dcall.pass_est)
        dfn.front = dcall.front if dcall.front and dcall.front != "base" else None
        dfn.edge = SCH.edge_of(def_t.dc.scheme)                                # ce que font ses ailiers quand le bloqueur devant eux descend
        packaged = SUBS.apply(off_t, off, "offense", call.personnel, formation, call.custom)                    # vos packages de substitution (rien pour une équipe sans réglage)
        SUBS.apply(def_t, dfn, "defense", dcall.personnel)
        seen_custom = call.custom                               # l'alignement que la défense a vu, même si un audible change le jeu ensuite
        self.show_choice = None                                 # votre réponse à un blitz montré (True : on s'ajuste) ; None : le QB décide
        if call.strength is None and self.engine == "2d" and call.kind in ("run", "pass"):
            picked = self._strength_for(call, off, dfn)                  # le staff décide du côté fort quand l'appel n'en impose pas : avant de s'aligner, sinon la formation montrée bascule au snap
            if picked:
                call = dataclasses.replace(call, strength=picked)
        if self.engine == "2d" and call.kind == "pass" and not call.custom and call.play in PASS_CONCEPTS and not packaged:
            P2D.feature_star(off, PASS_CONCEPTS[call.play], formation, off_t.oc.gameplanning, self.rng)          # le meilleur receveur va là où le jeu envoie le ballon
        if call.custom and call.motion:                          # un trajet dessiné se retourne avec le jeu
            from FootballEngine import custom_play
            call = dataclasses.replace(call, motion=custom_play.oriented(call.custom, call.strength).motion)
        call, audible = self._presnap(off_t.name, s, call, formation, off, dfn, dcall)
        if self._recalled(off_t.name):
            return None                                         # temps mort à la ligne : tout le monde revient au banc, on rappelle un jeu
        if self.audibles:
            call, dcall, audible = self._auto_audibles(off_t, def_t, off, call, dcall, audible, human=self._has_presnap(off_t.name) and not self._qb_decides(off_t.name))
        if self.real and self._human(def_t.name) and not self._hold(def_t.name, "defense", lambda: self._look_of(off_t, def_t, call, formation, off, dfn, dcall)):
            return None
        built = None
        if call.custom:
            from FootballEngine import custom_play
            built = custom_play.oriented(call.custom, call.strength)
        if call.motion and not PRE.applicable(GEO.offense_alignment(off, formation, self.yard, self.ball_y, built.spots if built else None, strength=call.strength),
                                              call.motion, self.yard, self.ball_y)[0]:
            call = ai_mod.OffCall(call.personnel, call.kind, call.play, call.tag, call.formation, None, strength=call.strength, leak=call.leak)          # le joueur de la motion n'est pas là ou l'alignement serait illégal : le jeu se joue sans
        if call.motion:
            pen = self._motion_penalty(call, off, off_t)
            if pen:
                return self._emit(pen, pen.situation)
        if late:
            pen = self._penalty_roll((call, formation, off, dfn, dcall))
            if pen:
                return self._emit(pen, pen.situation)
        if self.real and self._timing is None and not self._go_snap():
            return None
        # la défense voit la procédure (formation + motion) et ouvre son carnet : elle peut miser sur le jeu qu'elle attend
        look = LK.key(LK.formation_id(formation, seen_custom), call.motion)
        found = LK.read(self.tend[def_t.name].looks[off_t.name].get(look), def_t.dc.gameplanning)
        if found and not own_defense and LK.bets(found, self._motion_key() or f"noseed|{len(self.events) + 1}"):
            dcall = ai_mod.DefCall(dcall.personnel, dcall.coverage, dcall.blitz, LK.tags(found), dcall.press, dcall.pass_est, dcall.front, dcall.show)
        played = LK.entry(call.kind, call.play, built.concept if built else None)
        self._look_seen = LK.expected(found, played)                        # le jeu attendu sort : reconnu ; un autre sort : la défense est prise à contre-pied
        key = built.concept.id if built and built.concept else call.play
        hit, miss = FILM.expected(self._tell(off_t.name, "off", self._sit, def_t.dc.gameplanning), key)          # son habitude à ce moment du match, lue ou trahie
        self._look_seen = (max(self._look_seen[0], hit), max(self._look_seen[1], miss) if not hit else 0.0)
        if self._sit:
            for team, side, keys in ((off_t.name, "off", (key,)), (def_t.name, "def", (dcall.coverage,) + (("blitz",) if dcall.blitz != "none" else ()) + ("snaps",))):
                seen_sit = self._sits_seen[team][side].setdefault(self._sit, {})
                for k in keys:
                    seen_sit[k] = seen_sit.get(k, 0) + 1
        for viewer in self.tend.values():
            viewer.record_look(off_t.name, look, played)
        self._last_snap = (off_t.name, call.personnel, dcall.personnel, len(self.events) + 1)
        for viewer in self.tend.values():
            if mode:
                viewer.record_special(off_t.name, NH.SIT_NAMES[mode], call.kind, call.play, call.personnel)
            viewer.record_off(off_t.name, s.bucket(), call.kind)
            if call.kind == "pass" and call.play in PASS_CONCEPTS:
                viewer.record_depth(off_t.name, PASS_CONCEPTS[call.play].depth)
            elif call.kind == "run" and call.play in RUN_PLAYS and RUN_PLAYS[call.play].gap in ("inside", "outside"):
                viewer.record_gap(off_t.name, RUN_PLAYS[call.play].gap)
            viewer.record_def(def_t.name, COVERAGES[dcall.coverage].family, dcall.coverage, dcall.blitz != "none", s.down, dcall.blitz == "green_dog")
        cov, blitz = COVERAGES[dcall.coverage], blitz_of(dcall.blitz)
        before = self.situation()
        ev = PlayEvent(len(self.events) + 1, call.kind, before,
                       offense_call={"personnel": call.personnel, "play": call.play, "tag": call.tag, "formation": formation, **({"sit": self._sit} if self._sit else {})},
                       defense_call={"personnel": dcall.personnel, "coverage": dcall.coverage, "blitz": dcall.blitz, "tags": list(dcall.tags), "press": dcall.press,
                                     "front": dcall.front or "base"})
        if self.engine == "2d" and call.kind == "pass" and off.star:
            ev.offense_call["star"] = off.star                      # pour remontrer l'action à l'identique (rerun)
        self._show = self._read_show(off_t, def_t, off, dfn, call, dcall)
        if self._show["show"]:
            ev.defense_call["show"] = True
            ev.offense_call["show_adjust"] = self._show["adjust"]
        if audible:
            ev.offense_call["audible"] = audible
        if mode:
            ev.offense_call["clock_mode"] = mode
        if self._nh:
            ev.offense_call["no_huddle"] = True
            ev.offense_call["nh_package"] = call.play in self._nh_package(off_t)
        if getattr(self, "_audible_info", None):
            ev.offense_call["audible_info"] = self._audible_info
            self._audible_info = {}
        self._layout = {}                        # jeu personnalisé : positions et tracés de ce snap (un audible ou un changement de personnel l'annule)
        own_concept = None                       # concept créé par le joueur : joué à la place du jeu générique, avec sa propre maîtrise
        ev.offense_call["look"], ev.offense_call["look_play"] = look, played
        if call.strength:
            ev.offense_call["strength"] = call.strength
        if found:
            ev.defense_call["read"] = found
        if call.custom:
            self._layout = {"spots": built.spots, "routes": built.routes, "start": built.start}
            if built.start:
                ev.offense_call["shift"] = sorted(built.start)                 # les joueurs déplacés avant le snap
            if call.kind == "pass" and built.boot_side:
                self._layout["boot_side"] = built.boot_side
            ev.offense_call["custom"] = True
            own_concept = built.concept
            if own_concept and own_concept.id.startswith("custom:"):          # un jeu du livre appelé avec une action ou une protection reste ce jeu-là
                ev.offense_call["concept"] = own_concept.id
        call_custom = call.custom
        call = ai_mod.OffCall(call.personnel, call.kind, call.play, call.tag, formation, call.motion, strength=call.strength, leak=call.leak)
        if call.motion:
            ev.offense_call["motion"] = call.motion
        ev.on_field = {"offense": [p.id for p in off.everyone()], "defense": [p.id for p in dfn.everyone()]}
        jobs = self._jobs(off, call, formation, own_concept)
        if jobs:
            ev.offense_call["jobs"] = jobs
        prot = PROT.key(own_concept.protection) if own_concept and call.kind == "pass" else None
        if prot:
            ev.offense_call["protection"] = prot
            spec = PROT.parse(own_concept.protection)              # qui bloque : la ligne, et le back ou le TE que cette protection garde
            stays = [p for group, choice in ((off.rbs, spec.back), (off.tes, spec.te)) if choice == "stay" or spec.base == "max" and choice != "release" for p in group[:1]]
            prot = (prot, {id(p) for p in off.ol + stays})
        ev.offense_call["mastery"] = self._play_adjust(off, dfn, own_concept.id if own_concept else call.play, s, KN.def_keys(dcall.front, dcall.coverage, dcall.blitz), ev, prot)
        rpo = None
        if call.kind == "run" and RUN_PLAYS[call.play].rpo:                      # RPO : le QB lit le linebacker et lance ou donne
            rpo = R.rpo_decision(off, dfn, dcall.tags[0], dcall.blitz != "none", cov, self.rng, RUN_PLAYS[call.play].read or "linebacker")
            bonus = R.Tuning.OPTION_RIGHT if rpo["correct"] else R.Tuning.OPTION_WRONG
        if rpo and rpo["throw"]:
            ev.type = "pass"
            pcall = ai_mod.OffCall(call.personnel, "pass", RUN_PLAYS[call.play].rpo, None, formation, strength=call.strength)
            self._pass(ev, off, dfn, PASS_CONCEPTS[pcall.play], cov, blitz, pcall, dcall, off_t, def_t, bonus)
        elif call.kind == "run":
            self._run(ev, off, dfn, own_concept or RUN_PLAYS[custom_play.run_id(call_custom, built) if call_custom else self._exec_id(call)], cov, dcall, off_t, def_t, rpo)
        else:
            self._pass(ev, off, dfn, own_concept or PASS_CONCEPTS[call.play], cov, blitz, call, dcall, off_t, def_t)
        if rpo:
            ev.flags += ["rpo_throw" if rpo["throw"] else "rpo_give"] + ([] if rpo["correct"] else ["bad_read"])
            ev.offense_call["rpo"] = "throw" if rpo["throw"] else "give"
        self._emit(ev, before)
        self._tack_on()
        self._update_momentum(ev, off_t.name, def_t.name)
        self._taunt(ev, off_t.name, def_t.name)
        self._temper(ev)
        for p in off.everyone() + dfn.everyone():
            p.play_adj, p.job = 0.0, ""
        self._after_snap({off_t.name: off.everyone(), def_t.name: dfn.everyone()})
        self._consider_timeouts(ev, off_t.name, def_t.name)
        td_team, self._pending_td = self._pending_td, None
        if td_team:
            self._conversion(td_team)
            self._kickoff_pending, self._kicking_team = True, td_team
        elif self._pending_kick_by:
            self._kickoff_pending, self._kicking_team, self._pending_kick_by = True, self._pending_kick_by, None

    MOMENTUM_DECAY, MOMENTUM_TD, MOMENTUM_TURNOVER = 0.88, 0.45, 0.40

    MOMENTUM_STOP, MOMENTUM_BIG, BIG_PLAY = 0.30, 0.15, 25      # 4e essai arrêté, action de 25 yards ou plus
    SURPRISE = 0.75                                            # l'élan vient de la surprise : une petite équipe gagne jusqu'à tant de plus sur le même coup d'éclat, un favori d'autant moins
    TIGHT_PTS = 1.1                                            # points d'attributs qu'un favori mené perd à force de se crisper (à crispation pleine)
    TIGHT_READ, TIGHT_BITE = 0.05, 0.30                        # et ce qu'on en voit : son quarterback force, sa défense saute sur les feintes

    FAME = {"QB": (1, .30), "OL": (5, .15), "WR": (3, .10), "RB": (1, .05), "DL": (4, .12), "LB": (3, .08), "CB": (3, .06), "S": (2, .04)}          # ce que le public regarde

    def _favorite(self, name: str) -> float:
        """De -1 (tout le monde l'attend battue) à +1 (grand favori) : effectifs, coordinateurs et bilan de la saison, comme les verrait un pronostiqueur."""
        if "_fav" not in self.__dict__:
            def level(t):
                v = 0.0
                for pos, (n, w) in self.FAME.items():
                    ps = t.at(pos, n)
                    v += w * (sum(p.grade for p in ps) / len(ps) if ps else 50.0)
                v += 0.05 * (t.oc.play_calling + t.dc.gameplanning)
                record = self.film[t.name]["off"]
                g = record.get("g", 0)
                return v + 12.0 * ((record.get("w", 0.0) / g - 0.5) * g / (g + 5.0) if g else 0.0)
            self._fav = max(-1.0, min(1.0, (level(self.home) - level(self.away)) / 9.0))
        return self._fav if name == self.home.name else -self._fav

    def _tight(self, name: str) -> float:
        """Le favori qui se retrouve mené se crispe (0 à 1), un peu plus à chaque quart-temps ; un head coach et des capitaines solides le calment."""
        behind = self.score[self.other(name)] - self.score[name]
        fav = self._favorite(name)
        if fav <= 0.0 or behind <= 0:
            return 0.0
        team = self.teams[name]
        calm = 0.35 * max(0.0, min(1.0, (team.lead - 65.0) / 35.0)) + 0.25 * max(0.0, min(1.0, (team.hc.team_chemistry - 55.0) / 40.0))
        return fav * min(1.0, 0.4 + behind / 14.0) * (0.35 + 0.65 * min(1.0, self.quarter / 4.0)) * (1.0 - calm)

    def _update_momentum(self, ev, off: str, dfn: str):
        """Momentum : touchdown, turnover, 4e essai arrêté ou très gros gain fait basculer l'élan, d'autant plus que personne ne l'attendait de cette équipe ; il retombe
        action après action. Il modifie le moral (attributs) des joueurs selon leur sensibilité ; le leadership des capitaines amortit l'élan adverse."""
        if ev.touchdown and ev.turnover:                            # la défense a marqué : l'élan passe de son côté
            off, dfn = dfn, off
        delta = self.MOMENTUM_TD if ev.touchdown else (-self.MOMENTUM_TURNOVER if ev.turnover else -self.MOMENTUM_STOP if "turnover_on_downs" in ev.flags else
                                                       self.MOMENTUM_BIG if ev.type in ("run", "pass") and (ev.yards or 0) >= self.BIG_PLAY else 0.0)
        for t in self.momentum:
            self.momentum[t] *= self.MOMENTUM_DECAY
        if delta:
            delta *= 1.0 - self.SURPRISE * self._favorite(off if delta > 0 else dfn)
            self.momentum[off] = max(-1.0, min(1.0, self.momentum[off] + delta))
            self.momentum[dfn] = max(-1.0, min(1.0, self.momentum[dfn] - delta))
        elif all(abs(m) < 0.02 for m in self.momentum.values()) and not any(self._mom_applied.values()) and not any(self._tight(n) for n in self.teams):
            return
        self._apply_momentum()

    def _apply_momentum(self):
        for name, team in self.teams.items():
            m = self.momentum[name]
            if m < 0:
                m *= 1.0 - 0.5 * max(0.0, min(1.0, (team.lead - 65.0) / 35.0))           # des capitaines solides encaissent mieux les coups durs
            pts = m * KN.MOMENTUM_SCALE - self.TIGHT_PTS * self._tight(name)
            self._mom_applied[name] = abs(pts) > 0.01
            for lst in team.players.values():
                for p in lst:
                    p.mom = pts * p.sens / 50.0

    SPEECHES = ("calm", "motivate", "harsh")

    def _halftime_speech(self):
        """Discours de mi-temps de chaque équipe (calme / motivant / dur) : change l'élan. Votre équipe choisit (contrôleur), l'IA suit une règle simple."""
        for name, team in self.teams.items():
            diff = self.score[name] - self.score[self.other(name)]
            ctrl = self.controllers.get(name)
            choice = ctrl.halftime(self, name, diff) if ctrl and hasattr(ctrl, "halftime") else None
            if choice not in self.SPEECHES:
                choice = "motivate" if diff < 0 else "calm"
            lead = max(0.0, min(1.0, (team.lead - 65.0) / 35.0))                     # des capitaines solides font passer le message
            m = self.momentum[name]
            if choice == "calm":
                m = m * 0.4 + 0.05                                                    # on efface l'élan, bon ou mauvais
            elif choice == "motivate":
                m = m + 0.18 + 0.17 * lead
            else:                                                                     # discours dur : paye surtout quand l'équipe est mal embarquée ou bien dirigée
                gamble = self.rng.random() < 0.40 + 0.35 * lead + (0.10 if diff < 0 else -0.15)
                m = m + (0.45 if gamble else -0.35)
            self.momentum[name] = max(-1.0, min(1.0, m))
            self.speeches[name] = choice
        self._apply_momentum()

    def _jobs(self, off, call, formation, own_concept):
        """Technique exacte de chaque receveur sur ce snap (son tracé) : {player_id: clé}, posée aussi sur le joueur jusqu'à la fin de l'action."""
        from FootballEngine import assignments as AS, geometry as G
        if call.kind == "pass":
            routes = self._layout.get("routes")
            if not routes:
                slots = G.offense_alignment(off, formation, 30.0, G.MID, self._layout.get("spots"))
                if self.engine == "2d":                              # le moteur abstrait n'a pas de places : il garde la combinaison de la formation
                    slots = PRE.called_slots(slots, call.motion, 30.0, G.MID)
                routes = G.concept_routes(call.play, slots)
            default = "hitch"                                    # comme plays2d pour un receveur sans tracé écrit
        else:
            default = ""
            routes = {lab: "go" for lab, job in (own_concept.jobs.items() if own_concept else ()) if job == "runoff"}
        if not routes:
            return {}
        out = {}
        for slot in G.offense_alignment(off, formation, 30.0, G.MID, self._layout.get("spots")):
            route = routes.get(slot.label, default)
            if slot.group in ("WR", "TE", "RB") and route:
                slot.player.job = f"{AS.PREFIX}block:pass" if route == "block" else f"{AS.PREFIX}route:{AS.nearest_route(route)}"
                out[str(slot.player.id)] = slot.player.job
        return out

    def _mastery(self, p, what) -> float:
        """Maîtrise d'un jeu (texte) ou d'un appel défensif (clés) par ce joueur : elle ne bouge pas pendant un match, donc calculée une fois par joueur, tracé et jeu."""
        memo = self.__dict__.setdefault("_known_plays", {})
        key = (id(p), p.job, what)
        v = memo.get(key)
        if v is None:
            v = memo[key] = KN.mastery_of(p, what) if type(what) is str else KN.call_mastery(p, list(what))
        return v

    def _play_adjust(self, off, dfn, play: str, s, def_keys=None, ev=None, prot=None) -> float:
        """
        Points de l'action pour chaque joueur sur le terrain : maîtrise du jeu appelé (attaque) ou de l'appel défensif (front + couverture + blitz),
        et clutch dans une fin de match serrée (les deux côtés). Retourne la maîtrise moyenne de l'attaque pour ce jeu (affichée dans l'événement) ;
        celle de la défense va dans defense_call["mastery"].
        """
        clutch = KN.is_clutch(s.quarter, self.overtime, s.diff)
        total = 0.0
        players = off.everyone()
        for p in players:
            what = prot[0] if prot and id(p) in prot[1] else play      # protection choisie : ceux qui bloquent jouent avec la maîtrise de la protection
            m = NH.mastery(p, what, play in self._nh_package(self.teams[self.offense])) if self._nh else self._mastery(p, what)
            total += m
            p.play_adj = KN.exec_points(m, KN.NEUTRAL_OFFENSE) + (KN.clutch_points(p.clutch) if clutch else 0.0)
        defenders = dfn.everyone()
        dtotal = 0.0
        # une pression du joueur ne s'exécute que pour ceux qu'elle envoie : les autres jouent la couverture
        custom = next((k for k in def_keys or () if k.startswith("blitz:custom:")), None)
        sent = {p.id for p in P2D._rushers(dfn, blitz_of(custom[6:]))} if custom else set()
        for p in defenders:
            keys = [k for k in def_keys if k != custom or p.id in sent] if custom else def_keys
            m = self._mastery(p, tuple(keys)) if def_keys else KN.NEUTRAL
            dtotal += m
            p.play_adj = (KN.exec_points(m) if def_keys else 0.0) + (KN.clutch_points(p.clutch) if clutch else 0.0)
        if def_keys:
            dfn.known = dtotal / max(1, len(defenders))
        if ev is not None and def_keys:
            ev.defense_call["mastery"] = round(dtotal / max(1, len(defenders)), 1)
        return round(total / max(1, len(players)), 1)

    def _give_back(self, ev, seconds: int):
        """Un temps mort arrête l'horloge juste après l'action : les secondes qui auraient coulé sont rendues, et l'action n'est plus comptée que pour sa durée (possession)."""
        self.clock += seconds
        ev.seconds -= seconds
        if ev.next_situation is not None and ev.next_situation.quarter == self.quarter:
            ev.next_situation.clock += seconds

    def _save_the_clock(self, ev, offense: str) -> bool:
        """L'action s'est finie dans le terrain et l'horloge a coulé jusqu'à zéro : avec un temps mort, l'attaque à portée de field goal l'arrête pour botter."""
        left = ev.situation.clock - 6                            # l'action elle-même dure ~6 s
        diff = self.score[offense] - self.score[self.other(offense)]
        if left <= 0 or ev.seconds < 10 or ev.touchdown or ev.turnover or self._pending_td or self._pending_kick_by or self.offense != offense or self.timeouts.get(offense, 0) <= 0:
            return False
        if self.quarter not in (2, 4) or self.quarter == 4 and not -3 <= diff <= 0:
            return False
        distance = 100 - self.yard + 17
        if distance > 60 or self._fg_probability(offense, distance, self.teams[offense].best("K")) < 0.3 or getattr(self.controllers.get(offense), "halftime_plan", None):
            return False
        self.timeouts[offense] -= 1
        self._give_back(ev, left - self.clock)
        t = self._new_event("timeout", 0, result=offense, flags=[f"left_{self.timeouts[offense]}"])
        self._emit(t, t.situation)
        return True

    def _consider_timeouts(self, ev, offense: str, defense: str):
        """Après une action qui a fait tourner l'horloge, la défense puis l'attaque peuvent appeler un temps mort (IA ou contrôleur)."""
        if not self.real and self.clock <= 0 and self._save_the_clock(ev, offense):
            return
        runoff = ev.seconds + (self.pre["owed"] or 0.0 if self.pre["run"] else 0.0) if self.real else ev.seconds
        if ev.touchdown or ev.turnover or self._pending_td or self._pending_kick_by or self.clock <= 0 or runoff < ai_mod.TIMEOUT_HURRY:
            return
        if self._two_minute_hit:                       # l'avertissement des 2 minutes vient d'arrêter l'horloge : un temps mort ne rendrait que du temps en trop
            return
        for team, on_offense in ((defense, False), (offense, True)):
            if self.timeouts.get(team, 0) <= 0 or on_offense and self._chewing():      # field goal en poche : arrêter l'horloge rendrait du temps à l'adversaire
                continue
            s = self.state()
            diff = self.score[team] - self.score[self.other(team)]
            ctrl = self.controllers.get(team)
            if self.real and self._human(team) and not getattr(ctrl, "staff_timeouts", lambda: False)():      # horloge réelle : vous arrêtez l'horloge quand vous voulez (bouton), sauf si c'est le head coach qui les demande
                continue
            wants = ctrl.timeout(s, game=self) if ctrl and hasattr(ctrl, "timeout") else None
            if wants is None:
                wants = ai_mod.timeout_choice(self.quarter, self.clock, diff, on_offense, self.yard if on_offense else 100 - self.yard,
                                              self.timeouts[team], runoff, self.teams[team].hc.aggressiveness, self.rng)
            if wants and self.real:
                self._real_timeout(team, 4.0)
                return
            if wants:
                self.timeouts[team] -= 1
                refund = max(0, ev.seconds - 6)                  # le temps qui aurait coulé avant le snap suivant est conservé
                self._give_back(ev, refund)
                t = self._new_event("timeout", 0, result=team, flags=[f"left_{self.timeouts[team]}"])
                t.situation.clock = self.clock
                self._emit(t, t.situation)
                return

    def _snap(self, team: str):
        """
        Long snap d'un punt ou d'un field goal : (écart de qualité du snapper en dizaines de points autour de 75, mauvais snap ?).
        Un seul LS par équipe fait tous les snaps. S'il est blessé (absent de la feuille de match), c'est le joueur de champ qui snappe le mieux
        (attribut long_snapping, souvent bas) qui le remplace : avoir un joueur qui sait un peu snapper a donc de la valeur.
        La pénalité d'une mauvaise note est forte : sous 75 le taux de mauvais snaps grimpe vite (un OL ou un RB sans snapping rate presque un snap sur dix).
        """
        t = self.teams[team]
        ls = t.best("LS")
        if ls is None:
            ls = ST_.snapper(t)
        skill = ls.mix(long_snapping=.8, awareness=.2) if ls else 10.0
        delta = (skill - 75.0) / 10.0
        rate = 0.010 - 0.004 * delta if delta >= 0 else 0.010 + 0.010 * -delta + 0.004 * delta * delta
        bad = self.rng.random() < R.clip(rate, 0.002, 0.30)
        self._bump(ls, team, long_snaps=1, bad_snaps=int(bad))
        return delta, bad

    def _tailwind(self, team: str) -> float:
        return WX.tailwind(self.weather, team == self.home.name, self.quarter)

    def _fg_probability(self, team: str, distance: int, kicker, bonus: float = 0.0) -> float:
        """Réussite d'un field goal avec la météo : le vent allonge ou raccourcit la distance, et le mauvais temps coûte de la précision."""
        felt = int(round(distance - WX.FG_CARRY * self._tailwind(team)))
        return R.field_goal_probability(felt, kicker, bonus - self._wx["fg"])

    def _st_bonus(self, team: str, scale: float) -> float:
        """
        Équipes spéciales : `scale` par tranche de 10 points de teaching du coordinateur au-dessus de 70, et par tranche de 10 points de
        préparation (temps d'entraînement donné aux équipes spéciales, Game/training.py) au-dessus de la référence de la ligue.
        """
        t = self.teams[team]
        st = t.position_coaches.get("ST")
        return scale * (((st.teaching - 70.0) if st else 0.0) + (getattr(t, "st_ready", ST_READY_REF) - ST_READY_REF)) / 10.0

    def _presnap(self, team, s, call, formation, off, dfn, dcall):
        """
        Mode pré-snap : un contrôleur qui a une méthode presnap(state, call, look, game) voit l'alignement des deux équipes (plays2d.presnap_look)
        et peut changer de jeu à la ligne (audible) en gardant son personnel et sa formation. Sans réponse, rien ne change (aucun tirage).
        Retourne (appel joué, jeu d'origine si audible sinon None).
        """
        ctrl = self.controllers.get(team)
        fn = getattr(ctrl, "presnap", None) if ctrl else None
        if fn is None:
            return call, None
        from FootballEngine import plays2d
        look = plays2d.presnap_look(off, dfn, self._lined_up(call, formation), dcall.coverage, blitz_of(dcall.blitz), dcall.press, self.yard, self.ball_y,
                                    call.motion, self._motion_key(), self.teams[self.other(team)].dc.gameplanning, show=SHOW.is_show(dcall.show, dcall.front), strength=call.strength,
                                    matchups=self._matchups_of(self.other(team)), **self._spots(call))
        new = fn(s, ai_mod.OffCall(call.personnel, call.kind, call.play, call.tag, formation, strength=call.strength), look, self)
        if new is None or (new.kind, new.play, new.tag) == (call.kind, call.play, call.tag):
            return call, None
        form = formation                                                                  # même personnel, même formation : seul le jeu change
        if not ai_mod.formation_allowed(form, call.personnel, new.kind):                   # trips / bunch / empty n'existent pas pour une course : on se replie sur un alignement de base
            form = next(f for f in ("shotgun", "under_center", "pistol") if ai_mod.formation_allowed(f, call.personnel, new.kind))
            form = canonical_formation(form, call.personnel)
        keep = call.motion if call.motion and MO.compatible(call.motion, form, call.personnel, new.kind)[0] else None            # la motion est déjà jouée : l'audible suit ce que la défense en a montré
        new = ai_mod.OffCall(call.personnel, new.kind, new.play, new.tag, form, keep, strength=call.strength)
        ai_mod.validate_off_call(new)
        return new, call.play

    def _nh_package(self, team) -> List[str]:
        """Paquet no huddle de l'attaque (mémorisé pour le match)."""
        if team.name not in self._nh_packages:
            self._nh_packages[team.name] = NH.default_package(team, self.ai_off[team.name].know)
        return self._nh_packages[team.name]

    def _freeze_personnel(self, team: str, call, dcall):
        """No huddle : le personnel du snap précédent reste en place des deux côtés (si le jeu appelé reste jouable avec lui)."""
        last = self._last_snap
        if not last or last[0] != team or last[3] != len(self.events):
            return call, dcall
        _, off_p, def_p, _ = last
        if off_p != call.personnel:
            for motion in (call.motion, None):
                form = call.formation if call.formation and ai_mod.formation_allowed(call.formation, off_p, call.kind) else None
                new = ai_mod.OffCall(off_p, call.kind, call.play, call.tag, form, motion, strength=call.strength, leak=call.leak)
                try:
                    ai_mod.validate_off_call(new)
                except ValueError:
                    continue
                pers = OFF_PERSONNEL[off_p]
                if call.kind == "run" and (RUN_PLAYS[call.play].min_rb > pers.rb or (RUN_PLAYS[call.play].rpo and pers.wr < 2)):
                    break
                call = new
                break
        if def_p != dcall.personnel and def_p in DEF_PERSONNEL:
            front = dcall.front if dcall.front and front_allowed(dcall.front, def_p) else None
            blitz = "none" if dcall.blitz in CUSTOM_PRESSURES and CUSTOM_PRESSURES[dcall.blitz]["personnel"] != def_p else dcall.blitz
            coverage = "cover_3" if dcall.coverage in CUSTOM_COVERAGE_DEFS and CUSTOM_COVERAGE_DEFS[dcall.coverage]["personnel"] != def_p else dcall.coverage
            dcall = ai_mod.DefCall(def_p, coverage, blitz, dcall.tags, dcall.press, dcall.pass_est, front, dcall.show)
        return call, dcall

    def _read_show(self, off_t, def_t, off, dfn, call, dcall) -> dict:
        """Blitz montré : le QB y croit-il (et s'ajuste-t-il) ? L'attaque retient ensuite si c'était vrai. Voir show_blitz."""
        if not SHOW.is_show(dcall.show, dcall.front):
            return {"show": False, "adjust": False}
        real = any(p not in dfn.dl for p in P2D._rushers(dfn, blitz_of(dcall.blitz)))
        book = self.tend[off_t.name]
        adjust = self.show_choice
        if adjust is None:
            adjust = SHOW.adjusts(real, book.shows[def_t.name], off.qb["awareness"], def_t.dc.gameplanning, self._motion_key() or f"noseed|{len(self.events) + 1}")
        book.record_show(def_t.name, real)
        self.tend[def_t.name].record_show("own", real)                      # la défense connaît sa propre réputation
        return {"show": True, "adjust": bool(adjust and call.kind == "pass"), "real": real}

    def _qb_decides(self, team) -> bool:
        """Casque coupé (horloge réelle, gameclock.HEADSET_CUT) : votre QB peut changer le jeu lui-même, avec la feuille d'audibles du staff."""
        fn = getattr(self.controllers.get(team), "headset_off", None)
        return bool(fn and fn())

    def _has_presnap(self, team) -> bool:
        return getattr(self.controllers.get(team), "presnap", None) is not None

    def _audible_sheet(self, team, side: str):
        """Feuille d'audibles écrite avant le match (une fois par équipe et par côté) : voir audibles.build_sheet."""
        sheets = self.__dict__.setdefault("_audible_sheets", {})
        if (team.name, side) not in sheets:
            know = self.ai_off[team.name].know if side == "offense" else self.ai_def[team.name].know
            sheets[(team.name, side)] = AU.build_sheet(team, side, know, f"{self._seed}|{team.name}")
        return sheets[(team.name, side)]

    def set_audibles(self, name: str, side: str, rows: list):
        """La feuille d'audibles change en plein match (un côté) : prise en compte au prochain passage à la ligne."""
        self._audible_sheet(self.teams[name], side)
        self._audible_sheets[(name, side)] = list(rows)

    def _known_audibles(self, off_t, def_t) -> Dict[str, float]:
        """Ce que la défense reconnaîtrait de chaque jeu si le quarterback le criait maintenant : ce qu'elle a vu, plus les mots qu'elle a déjà entendus."""
        seen, heard = (self.__dict__.get(k, {}).get(off_t.name, {}) for k in ("_concepts_seen", "_audibles_heard"))
        return {c: R.familiarity(n + AU.HEARD * heard.get(c, 0), def_t.dc.gameplanning) for c, n in seen.items()}

    def _auto_audibles(self, off_t, def_t, off, call, dcall, audible, human: bool):
        """
        Audibles de la feuille du staff : le quarterback lit la défense (et doit s'en souvenir), puis la défense lit l'attaque (formation, motion).
        Si votre équipe a la main au pré-snap (contrôleur presnap), l'attaque n'audible pas toute seule. Retourne (appel, appel défensif, audible).
        """
        key = self._motion_key() or f"noseed|{len(self.events) + 1}"
        ev_info = {}
        if not human and call.kind in ("run", "pass") and not audible:
            by = AU.caller_of(off_t, "offense")[0]
            new, info = AU.offense_audible(call, dcall, self._audible_sheet(off_t, "offense"), off.qb["awareness"], lambda pl: KN.mastery_of(off.qb, pl), key,
                                         {"down": self.down, "distance": self.dist, "yard_line": self.yard,
                                          "known": self._known_audibles(off_t, def_t)})
            if info:
                info["by"] = by
                ev_info["offense"] = info
                if info["result"] == "ok" and self._nh and new.play not in self._nh_package(off_t):
                    info["result"] = "forgot"                                  # sans huddle on ne signale que ce qu'on a répété
                elif info["result"] == "ok":
                    audible = call.play
                    call = new
        if self._nh:                                                          # pas le temps de changer la défense
            self._audible_info = ev_info
            return call, dcall, audible
        by, q = AU.caller_of(def_t, "defense")
        know = self.ai_def[def_t.name].know
        new, info = AU.defense_audible(dcall, call, self._audible_sheet(def_t, "defense"), q, (lambda f, c, b: self._def_mastery(know, f, c, b)) if know else None, key)
        if info:
            info["by"] = by
            ev_info["defense"] = info
            if info["result"] == "ok":
                dcall = new
        self._audible_info = ev_info
        return call, dcall, audible

    @staticmethod
    def _def_mastery(know, front, coverage, blitz):
        keys = KN.def_keys(front, coverage, blitz)
        vals = [know(k) for k in keys]
        vals = [v for v in vals if v is not None]
        return sum(vals) / len(vals) if vals else None

    def _motion_key(self) -> str:
        """Clé déterministe du jeu en cours (graine du match + numéro du jeu) : tirages de la motion (tromperie du DC, faux départ) sans toucher au hasard du match."""
        if self._seed is None:                                 # match de ligue : pas de graine, mais chaque match et chaque action ont quand même leur clé
            salt = self.__dict__.setdefault("_salt", random.SystemRandom().getrandbits(48))
            return f"noseed{salt}|{len(self.events) + 1}"
        return f"{self._seed}|{len(self.events) + 1}"

    @staticmethod
    def _motion_mastery(m, off):
        """Maîtrise moyenne de la motion par les joueurs qui peuvent la jouer (le poste du joueur qui bouge) ; None si personne ne peut la jouer."""
        pool = {"X": off.wrs, "Z": off.wrs, "SL": off.wrs, "SR": off.wrs, "SL2": off.wrs, "Y": off.tes, "Y2": off.tes, "H": off.tes, "RB": off.rbs, "FB": off.rbs}.get(m.movers[0], [])
        return sum(KN.mastery_of(p, MO.mastery_key(m.id)) for p in pool) / len(pool) if pool else None

    def _motion_abstract(self, ev, off, def_t, cov, kind: str):
        """Moteur abstrait (ou jeu que la 2D ne joue pas) : la motion apporte ses points d'attaque et la lecture de la couverture, sans corps ni terrain. Retourne (points, lecture du QB en plus)."""
        motion = ev.offense_call.get("motion")
        m = MO.get(motion)
        mastery = self._motion_mastery(m, off) if m else None
        if mastery is None:
            return 0.0, 0.0
        info = MO.abstract_info(motion, cov.family, mastery, def_t.dc.gameplanning, self._motion_key())
        ev.offense_call["motion_info"] = {k: info[k] for k in ("late", "clue", "man_prob", "disguised")}
        aware = off.qb["awareness"] if kind == "pass" else 70.0
        return MO.points(motion, cov.family, kind, info["late"]), MO.read_effect(info["man_prob"], cov.family, aware)

    def _motion_penalty(self, call, off, off_t) -> Optional[PlayEvent]:
        """Faux départ / motion illégale : un joueur qui connaît mal la motion, un staff peu discipliné. Un shift (le joueur se fige) n'y est pas exposé. Moteur 2D seulement."""
        m = MO.get(call.motion)
        if m is None or m.kind == "shift":
            return None
        mastery = self._motion_mastery(m, off)
        if mastery is None:
            return None
        if not MO.penalty_roll(self._motion_key(), MO.penalty_probability(mastery, off_t.hc.discipline)):
            return None
        if not self._go_snap():
            return None
        ev = self._new_event("penalty", 0)
        ev.result, ev.yards = "offense_penalty", -5
        ev.flags = ["illegal_motion" if random.Random(f"{self._motion_key()}|kind").random() < 0.6 else "false_start"]
        ev.offense_call = {"motion": m.id}
        self._scene(ev, SCN.penalty, off_t, self.teams[self.other(off_t.name)], float(self.yard), self.ball_y, True, -5, self._scene_seed(ev))
        self.yard = max(1, self.yard - 5)
        self.dist += 5
        ev.seconds = self._runoff("penalty", False)
        self._tick(ev.seconds)
        return ev

    def _custom(self, team, method, state, *args, validate):
        ctrl = self.controllers.get(team)
        fn = getattr(ctrl, method, None) if ctrl else None
        call = fn(state, *args, self) if fn else None
        if call is not None:
            validate(call)
        return call

    def _reviewed(self, team: str, side: str, key: str) -> float:
        """Mi-temps : ce que le staff a revu au vestiaire compte comme vu quelques fois de plus."""
        found = self.adjust.get(team, {}).get(side)
        return found[1] if found and found[0] == key else 0.0

    @staticmethod
    def _knowledge(sheet, side):
        """Fonction clé -> maîtrise moyenne des titulaires concernés (attaque : QB, RB, 3 WR, TE, 5 OL ; défense : DL, LB, CB, S), mémorisée."""
        groups = (("QB", 1), ("RB", 1), ("WR", 3), ("TE", 1), ("OL", 5)) if side == "offense" else (("DL", 4), ("LB", 3), ("CB", 3), ("S", 2))
        cache = {}

        def know(key):
            if key not in cache:
                ps = [p for pos, n in groups for p in sheet.players.get(pos, [])[:n]]
                cache[key] = sum(KN.mastery_of(p, key) for p in ps) / len(ps) if ps else None
            return cache[key]
        return know

    def _halftime_replan(self):
        """Les staffs IA revoient leur plan de match : ce que l'adversaire a montré en 1re mi-temps et le score (votre plan, lui, ne change pas)."""
        for name, sheet in self.teams.items():
            plan = self.plans.get(name)
            other = self.other(name)
            diff = self.score[name] - self.score[other]
            live = GP.tendencies_from_events(self.events, other)
            ctrl = self.controllers.get(name)
            if ctrl is not None and hasattr(ctrl, "halftime_plan"):             # votre équipe : l'écran d'ajustements de la mi-temps
                suggested = GP.ai_replan(sheet, self.teams[other], plan or GP.Plan(), live, diff, self._history.get(other))
                choice = ctrl.halftime_plan(self, name, self._halftime_report(name, plan, suggested, live))
                if choice and not choice.get("keep"):
                    self._set_plan(name, self._plan_from_choice(sheet, plan, choice))
                    continue
                if choice and choice.get("keep"):
                    continue
                self._set_plan(name, suggested)                                  # délégué ou laissé au staff : il propose et applique
                continue
            if not plan or not plan.auto:
                continue
            self._set_plan(name, GP.ai_replan(sheet, self.teams[other], plan, live, diff, self._history.get(other)))

    def _replan_ai(self):
        """Début du 4e quart : les staffs IA revoient leur plan d'après l'écart au score du moment (menés ils lancent, devant ils courent)."""
        for name, sheet in self.teams.items():
            plan = self.plans.get(name)
            if not plan or not plan.auto or hasattr(self.controllers.get(name), "halftime_plan"):
                continue
            other = self.other(name)
            live = GP.tendencies_from_events(self.events, other)
            self._set_plan(name, GP.ai_replan(sheet, self.teams[other], plan, live, self.score[name] - self.score[other], self._history.get(other)))

    def _set_plan(self, name, plan):
        old = self.plans.get(name)
        if old is not None and old.perks and not plan.perks:                  # les arbres de stratégie du head coach suivent ses plans, à la mi-temps aussi
            plan = dataclasses.replace(plan, perks=old.perks)
        self.plans[name] = plan
        self.ai_off[name].plan = plan

    @staticmethod
    def _plan_from_choice(sheet, old, choice):
        """Plan de la 2e mi-temps choisi par le joueur : les focus conservés gardent le poids de l'entraînement, les nouveaux repartent à 1,0."""
        off, dfn = GP.validate(choice.get("offense"), choice.get("defense"))
        weights = {f: (old.weights.get(f, GP.BASE_WEIGHT) if old else GP.BASE_WEIGHT) for f in off + dfn}
        plan = GP.make_plan(off, dfn, sheet.oc.play_calling, sheet.dc.gameplanning, weights, choice.get("double_rushers") or (), choice.get("double_receivers") or ())
        return dataclasses.replace(plan, matchups=old.matchups) if old else plan                        # qui couvre qui reste choisi à la mi-temps

    def double_targets(self, name):
        """Adversaires que `name` peut choisir de doubler : (rushers pour son attaque, receveurs pour sa défense), les plus dangereux d'abord."""
        opp = self.teams[self.other(name)]
        rating = lambda p, attrs: sum(p.a.get(a, 0.0) for a in attrs)      # noqa: E731
        return (sorted(opp.players.get("DL", [])[:5], key=lambda p: -rating(p, ("pass_rush_technique", "pass_rush_strength")))[:4],
                sorted(opp.players.get("WR", [])[:4] + opp.players.get("TE", [])[:1], key=lambda p: -rating(p, ("route running", "catching", "speed")))[:4])

    def set_doubles(self, name, rushers=None, receivers=None):
        """Change les joueurs doublés avant un jeu (None : inchangé) ; le reste du plan de la semaine ne bouge pas."""
        sheet = self.teams[name]
        plan = self.plans.get(name) or GP.make_plan((), (), sheet.oc.play_calling, sheet.dc.gameplanning)
        new = {k: tuple(v)[:GP.MAX_DOUBLE] for k, v in (("double_rushers", rushers), ("double_receivers", receivers)) if v is not None}
        self._set_plan(name, dataclasses.replace(plan, **new))

    def matchup_choices(self, name):
        """(corners de `name`, receveurs adverses) que le joueur peut apparier en man to man : les corners du plus fort au plus faible, les receveurs les plus dangereux d'abord."""
        corners = sorted(self.teams[name].players.get("CB", [])[:4], key=lambda p: -sum(p.a.get(a, 0.0) for a in ("man_coverage", "speed", "agility")))
        return corners, self.double_targets(name)[1]

    def set_matchups(self, name, pairs):
        """Qui couvre qui en man to man : [(corner, receveur adverse)] choisis parmi `matchup_choices`, un receveur par corner ; la liste remplace la précédente et reste jusqu'à nouvel ordre."""
        corners, receivers = self.matchup_choices(name)
        ok_c, ok_r = {str(p.id) for p in corners}, {str(p.id) for p in receivers}
        clean, seen_c, seen_r = [], set(), set()
        for d, r in pairs:
            d, r = str(d), str(r)
            if d in ok_c and r in ok_r and d not in seen_c and r not in seen_r and len(clean) < GP.MAX_MATCHUPS:
                clean.append((d, r))
                seen_c.add(d)
                seen_r.add(r)
        sheet = self.teams[name]
        plan = self.plans.get(name) or GP.make_plan((), (), sheet.oc.play_calling, sheet.dc.gameplanning)
        self._set_plan(name, dataclasses.replace(plan, matchups=tuple(clean)))

    def _matchups_of(self, def_name):
        """Qui couvre qui pour la défense `def_name` : {corner: receveur} (vide : le moteur apparie)."""
        plan = self.plans.get(def_name)
        return dict(plan.matchups) if plan and plan.matchups else None

    def _halftime_report(self, name, plan, suggested, live):
        """Tout ce que l'écran des ajustements de la mi-temps affiche : score, 1re mi-temps de chaque équipe, habitudes de l'adversaire, plan actuel et conseil du staff."""
        other = self.other(name)
        stats = {}
        for t in (name, other):
            snaps = [e for e in self.events if e.type in ("run", "pass", "sack") and e.situation.offense == t]
            runs, passes = [e for e in snaps if e.type == "run"], [e for e in snaps if e.type == "pass"]
            stats[t] = {"plays": len(snaps), "pass_pct": round(100.0 * (len(snaps) - len(runs)) / len(snaps), 1) if snaps else 0.0,
                        "yards": sum(e.yards for e in snaps), "rush_yards": sum(e.yards for e in runs), "pass_yards": sum(e.yards for e in passes),
                        "ypc": round(sum(e.yards for e in runs) / len(runs), 1) if runs else 0.0,
                        "completions": sum(1 for e in passes if caught(e)), "attempts": len(passes),
                        "sacks": sum(1 for e in snaps if e.type == "sack"), "turnovers": sum(1 for e in self.events if e.turnover and e.situation.offense == t) + sum("return_fumble" in e.flags and e.matchups["fumble"]["lost_by"] == t for e in self.events),
                        "points": self.score[t]}
        rushers, receivers = self.double_targets(name)
        rating = lambda p, attrs: round(sum(p.a.get(a, 0.0) for a in attrs) / len(attrs), 1)
        return {"diff": self.score[name] - self.score[other], "quarter": 2, "stats": stats, "opponent_habits": {k: round(v, 1) for k, v in live.items()},
                "plan": plan.to_dict() if plan else {"offense": [], "defense": [], "weights": {}, "double_rushers": [], "double_receivers": []},
                "suggested": suggested.to_dict(), "quality": {"offense": round(plan.quality_off, 2) if plan else 1.0, "defense": round(plan.quality_def, 2) if plan else 1.0},
                "rushers": [{"id": p.id, "name": p.name, "rating": rating(p, ("pass_rush_technique", "pass_rush_strength"))} for p in rushers],
                "receivers": [{"id": p.id, "name": p.name, "position": p.position, "rating": rating(p, ("route running", "catching", "speed"))} for p in receivers]}

    def _halftime_adjustments(self):
        """Au vestiaire, chaque staff revoit ce que l'adversaire a le plus montré (jeu, couverture) : ses joueurs le reconnaissent plus vite ensuite. Aucun point de duel."""
        from collections import Counter
        for name, sheet in self.teams.items():
            opp = self.other(name)
            cats, fams = Counter(), Counter()
            for e in self.events:
                if e.type not in ("run", "pass", "sack"):
                    continue
                play = e.offense_call.get("play")
                if e.situation.offense == opp:
                    cats[run_family(play) if play in RUN_PLAYS else play] += 1
                elif e.situation.defense == opp:
                    fams[e.defense_call["coverage"]] += 1
            self.adjust[name] = {}
            if cats:
                self.adjust[name]["def"] = (cats.most_common(1)[0][0], HALFTIME_REVIEW * R.clip((sheet.dc.gameplanning - 55.0) / 45.0, 0.0, 1.0))
            if fams:
                self.adjust[name]["off"] = (fams.most_common(1)[0][0], HALFTIME_REVIEW * R.clip((sheet.oc.play_calling - 55.0) / 45.0, 0.0, 1.0))

    def _side_strength(self, team: TeamSheet) -> Dict[str, float]:
        ol = team.at("OL", 5)
        if len(ol) < 5:
            return {}
        v = [p.mix(run_block_strength=.5, run_block_footwork=.5) - 85 for p in ol]
        return {"left": (v[0] + v[1]) / 2, "center": (v[1] + v[2] + v[3]) / 3, "right": (v[3] + v[4]) / 2}

    FILM_GAIN = 1.3

    def _film(self, unit) -> float:
        """Film rat sur le terrain : les focus du plan de match de son unité pèsent plus, en bien comme en mal."""
        return self.FILM_GAIN if any("film_rat" in p.traits for p in unit.everyone()) else 1.0

    # --- course
    def _run(self, ev, off, dfn, play, cov, dcall, off_t, def_t, rpo: Optional[dict] = None):
        pa, pd_ = GP.run_points(self.plans.get(off_t.name), self.plans.get(def_t.name), play.gap)
        pa, pd_ = pa * self._film(off), pd_ * self._film(dfn)
        pd_ += front_of(dcall.front).run
        known, baited = self._run_seen(off_t, def_t, play)
        known, baited = GP.with_read(known, baited, self._film(dfn) * GP.defense_read(self.plans.get(def_t.name), play.gap))      # ce que la défense a préparé cette semaine
        if known or baited:
            ev.offense_call["known"], ev.offense_call["baited"] = round(known, 2), round(baited, 2)
        pd_ += GP.third_down_points(def_t.dc.gameplanning, self.down, self.dist, "run")
        sit_o, sit_d = self._situation_points(off_t, def_t, off, dfn)
        pa += sit_o
        pd_ += sit_d
        if self.engine == "2d" and (play.aim is not None or P2D.supports("run", play.id)):
            res = P2D.run_2d(off, dfn, play, cov, dcall.tags, off_t.oc.play_calling, def_t.dc.gameplanning, self.rng, pa, pd_,
                             ev.offense_call.get("formation"), blitz_of(dcall.blitz), los=self.yard, ball_y=self.ball_y,
                             record=self.keep_traces, press=dcall.press, motion=ev.offense_call.get("motion"), motion_key=self._motion_key(), show=self._show["show"],
                             spots=self._layout.get("spots"), start=self._layout.get("start"), strength=ev.offense_call.get("strength"), matchups=self._matchups_of(def_t.name), rpo=rpo, known=known, baited=baited)          # la lecture de la RPO se joue sur le terrain : aucun point caché
        else:
            if rpo:
                pa += R.Tuning.OPTION_RIGHT if rpo["correct"] else R.Tuning.OPTION_WRONG
            if ev.offense_call.get("motion"):
                pa += self._motion_abstract(ev, off, def_t, cov, "run")[0]
            pd_ += R.Tuning.MATCH_RUN_DEF
            res = R.resolve_run(off, dfn, play, cov, dcall.tags, off_t.oc.play_calling, def_t.dc.gameplanning, self.rng, pa, pd_,
                                ev.offense_call.get("formation"), dcall.blitz != "none", yards_to_goal=100 - self.yard, known=known, baited=baited)
        ball_y = self.ball_y
        self._forward_fumble(res)
        self._spatial(ev, res)
        if self._live_foul(ev, res, "run", ball_y):
            return None
        yards = max(-self.yard, min(res.yards, 100 - self.yard))              # pas plus loin que son propre en-but
        td = self.yard + yards >= 100
        ev.players = {"carrier": self._who(res.carrier), "tackler": self._who(res.tackler)}
        ev.matchups, ev.flags = res.matchups, list(res.flags)
        ev.yards = yards
        self._bump(res.carrier, off_t.name, rush_att=1, rush_yds=yards, rush_td=int(td))
        CREDIT.on_run(self, off, dfn, res, yards, off_t.name)
        rotation.carry(res.carrier)
        if res.fumble_lost and not td:
            return self._fumble(ev, res, "run", res.carrier, res.tackler, off_t, def_t)
        self._fumble_kept(ev, res, res.tackler, def_t)
        if res.tackler and not td:
            self._tackle(ev, dfn, res, res.tackler, def_t.name, int(yards < 0))
        if self.yard + yards <= 0:                                             # plaqué dans son propre en-but
            return self._safety(ev, off_t, def_t)
        self._advance(ev, yards, "rush", self._out_of_bounds(res, 0.12, 0.35, spatial_floor=0.09), off_t)

    def _forward_fumble(self, res):
        """Règle NFL : au 4e essai et dans les deux dernières minutes d'une mi-temps, un ballon repris plus loin par un coéquipier revient là où il a été lâché."""
        f = getattr(res, "fumble", None)
        if f is not None and f.kept and f.x > round(f.spot) and (self.down == 4 or self.quarter in (2, 4) and self.clock <= 120):
            res.yards -= f.x - int(round(f.spot))

    def _fumble_kept(self, ev, res, forced, def_t):
        """Ballon lâché puis repris par un coéquipier : l'action compte comme une autre, à l'endroit où il est tombé dessus. Le défenseur garde le mérite de l'avoir fait sauter."""
        f = getattr(res, "fumble", None)
        if f is None or not f.kept:
            return
        ev.flags.append("fumble_kept")
        ev.players["recoverer"] = self._who(f.by)
        if forced is not None:
            self._bump(forced, def_t.name, forced_fum=1)

    def _fumble(self, ev, res, kind, loser, forced, off_t, def_t):
        """Ballon perdu : la défense repart de l'endroit où elle l'a ramassé, plus le retour ; jusqu'à l'en-but, c'est un touchdown."""
        f = res.fumble
        ev.flags.append("fumble")
        ev.result, ev.turnover, ev.seconds = "fumble", True, self._runoff(kind, False)
        ev.players["recoverer"] = self._who(f.by)
        ev.matchups["fumble"] = {"return": f.back}
        self._bump(loser, off_t.name, fumbles_lost=1)
        if forced is not None:
            self._bump(forced, def_t.name, forced_fum=1)
        self._bump(f.by, def_t.name, fum_rec=1)
        self._tick(ev.seconds)
        self._flip(100 - f.x + f.back)
        if f.back >= f.x:
            ev.touchdown = True
            self._bump(f.by, def_t.name, def_td=1)
            self._score_touchdown(ev, self.offense)

    # --- passe
    def _pass(self, ev, off, dfn, concept, cov, blitz, call, dcall, off_t, def_t, bonus: float = 0.0):
        pa, pd_, pp = GP.pass_points(self.plans.get(off_t.name), self.plans.get(def_t.name), concept.depth, cov.family, blitz.id != "none")
        fo, fd = self._film(off), self._film(dfn)
        pa, pd_ = pa * fo, pd_ * fd
        pa += bonus
        pd_ += GP.third_down_points(def_t.dc.gameplanning, self.down, self.dist, "pass", concept.depth)
        sit_o, sit_d = self._situation_points(off_t, def_t, off, dfn)
        pa += sit_o
        pd_ += sit_d
        pp += front_of(dcall.front).rush
        qb_coach = off_t.position_coaches.get("QB")
        read_bonus = 0.025 * (qb_coach.teaching - 70.0) / 10.0 - 0.016 if qb_coach else 0.0          # le coach des QB prépare ses lectures (x2 : le QB dépend plus de son encadrement)
        read_bonus += self._coverage_read(off_t, def_t, cov) - self.TIGHT_READ * self._tight(off_t.name)          # le quarterback d'un favori mené force ses passes
        plan_o, plan_d = self.plans.get(off_t.name), self.plans.get(def_t.name)
        doubles = {"double_rushers": plan_o.double_rushers if plan_o else (), "double_receivers": plan_d.double_receivers if plan_d else (),     # joueurs adverses désignés pour le double team
                   "run_threat": self._run_threat(off_t.name, def_t.name)}
        seen = self.__dict__.setdefault("_concepts_seen", {}).setdefault(off_t.name, {})                  # ce que la défense a vu de cette attaque dans le match
        heard = self.__dict__.setdefault("_audibles_heard", {}).setdefault(off_t.name, {})
        known = R.familiarity(seen.get(concept.id, 0) + self._reviewed(def_t.name, "def", concept.id) + (AU.HEARD * heard.get(concept.id, 0) if (ev.offense_call or {}).get("audible") else 0), def_t.dc.gameplanning)
        if (ev.offense_call or {}).get("audible"):
            heard[concept.id] = heard.get(concept.id, 0) + 1
        known = FILM.both(known, self._known_by_film(off_t.name, concept.id), R.KNOWN_MAX)
        baited = max((FILM.both(R.familiarity(seen.get(c, 0), def_t.dc.gameplanning), self._known_by_film(off_t.name, c), R.KNOWN_MAX) for c in R.COUNTERS.get(concept.id, ())), default=0.0)
        known, baited = max(known, self._look_seen[0]), max(baited, self._look_seen[1])
        if concept.play_action or concept.id in R.COUNTERS:                                    # une défense crispée saute sur les feintes
            baited = max(baited, self.TIGHT_BITE * self._tight(def_t.name))
        known, baited = GP.with_read(known, baited, fd * GP.defense_read(plan_d, concept.depth))
        doubles.update(known=known, baited=baited if baited > known else 0.0)
        seen[concept.id] = seen.get(concept.id, 0) + 1
        if known or doubles["baited"]:
            ev.offense_call["known"] = round(known, 2)
            ev.offense_call["baited"] = round(doubles["baited"], 2)
        if self.engine == "2d" and (concept.read_labels or P2D.supports("pass", concept.id)):
            if call.leak:
                ev.offense_call["leak"] = call.leak
            res = P2D.pass_2d(off, dfn, concept, cov, blitz, call.tag, dcall.tags, off_t.oc.play_calling, def_t.dc.gameplanning, self.rng,
                              100 - self.yard, pa, pd_, pp, call.formation, dcall.press, read_bonus, ball_y=self.ball_y, record=self.keep_traces,
                              down=self.down, to_go=self.dist,
                              workload={pid: e["targets"] for pid, e in self.stats.items() if e["team"] == off_t.name and e["targets"]},
                              motion=ev.offense_call.get("motion"), motion_key=self._motion_key(), show=self._show["show"], hot=self._show["adjust"], strength=ev.offense_call.get("strength"), matchups=self._matchups_of(def_t.name),
                              rpo=call.kind == "pass" and ev.offense_call.get("play") in RUN_PLAYS, leak=call.leak or "", **self._layout, **doubles)
        else:
            if ev.offense_call.get("motion"):
                mp, mr = self._motion_abstract(ev, off, def_t, cov, "pass")
                pa, read_bonus = pa + mp, read_bonus + mr
            sd, sp = SHOW.abstract_pass(self._show)
            pd_, pp = pd_ + sd, pp + sp
            res = R.resolve_pass(off, dfn, concept, cov, blitz, call.tag, dcall.tags, off_t.oc.play_calling, def_t.dc.gameplanning, self.rng,
                                 100 - self.yard, pa, pd_, pp, call.formation, dcall.press, read_bonus,
                                 workload={pid: e["targets"] for pid, e in self.stats.items() if e["team"] == off_t.name and e["targets"]}, in_game=True, **doubles)
        ball_y = self.ball_y
        self._forward_fumble(res)
        self._spatial(ev, res)
        if self._live_foul(ev, res, "pass", ball_y):
            return None
        ev.reads, ev.matchups, ev.flags = res.reads, res.matchups, list(res.flags)
        ev.players = {"qb": self._who(res.qb), "target": self._who(res.target), "defender": self._who(res.defender)}
        CREDIT.on_pass(self, off, dfn, res, off_t.name, def_t.name)
        k = res.kind
        if k == "sack":
            ev.type = "sack"
            yards = max(res.yards, -self.yard)
            ev.yards = yards
            self._bump(res.defender, def_t.name, sacks=1, tackles=1, tfl=1)                  # un sack est aussi un plaquage, pour perte
            if self.yard + yards <= 0:
                return self._safety(ev, off_t, def_t)
            if res.fumble_lost:
                return self._fumble(ev, res, "sack", res.qb, res.defender, off_t, def_t)
            self._fumble_kept(ev, res, res.defender, def_t)
            return self._advance(ev, yards, "sack", False, off_t, kind="sack")
        if k == "scramble":
            yards = max(-self.yard, min(res.yards, 100 - self.yard))
            ev.type, ev.yards = "run", yards
            td = self.yard + yards >= 100
            self._bump(res.qb, off_t.name, rush_att=1, rush_yds=yards, rush_td=int(td))
            if self.yard + yards <= 0:
                return self._safety(ev, off_t, def_t)
            return self._advance(ev, yards, "scramble", self._out_of_bounds(res, 0.25, 0.25), off_t, kind="scramble")
        if k == "throwaway":
            self._bump(res.qb, off_t.name, pass_att=1)                 # passe jetée dans le vide : une tentative incomplète (comme en NFL)
            ev.result, ev.yards, ev.seconds = "throwaway", 0, self._runoff("pass", True)
            self._tick(ev.seconds)
            return self._next_down(ev, off_t)
        self._bump(res.qb, off_t.name, pass_att=1)
        self._bump(res.target, off_t.name, targets=1)
        if k == "complete":
            yards = max(-self.yard, min(res.yards, 100 - self.yard))
            td = self.yard + yards >= 100
            self._bump(res.qb, off_t.name, pass_cmp=1, pass_yds=yards, pass_td=int(td))
            self._bump(res.target, off_t.name, rec=1, rec_yds=yards, rec_td=int(td))
            CREDIT.on_target(self, res, yards, td, def_t.name)
            ev.yards = yards
            if res.trace is not None or res.tackler is not None:                  # moteur 2D : le vrai plaqueur
                tackler = res.tackler if not td else None
            else:
                tackler = self.rng.choice(dfn.lb + dfn.s + dfn.cb) if not td else None
            if tackler:
                ev.players["tackler"] = self._who(tackler)
                self._tackle(ev, dfn, res, tackler, def_t.name)
            if res.fumble_lost and not td:
                return self._fumble(ev, res, "pass", res.target, tackler, off_t, def_t)
            self._fumble_kept(ev, res, tackler, def_t)
            if self.yard + yards <= 0:
                return self._safety(ev, off_t, def_t)
            return self._advance(ev, yards, "complete", self._out_of_bounds(res, 0.10, 0.40), off_t, kind="pass")
        if k == "interception":
            self._bump(res.qb, off_t.name, int_thrown=1)
            self._bump(res.defender, def_t.name, ints=1)
            CREDIT.on_target(self, res, 0, False, def_t.name)
            ev.result, ev.turnover, ev.seconds = "interception", True, self._runoff("pass", False)
            self._tick(ev.seconds)
            raw = self.yard + (res.air_yards if res.air_yards else R.Tuning.AIR[concept.depth][0])
            spot = int(R.clip(raw, 1, 99))
            end_zone = raw >= 100                                                  # interception dans l'en-but
            new_yard = INT_TOUCHBACK if end_zone and res.return_yards < INT_TOUCHBACK else 100 - spot + res.return_yards
            ev.yards = res.return_yards
            self.offense = self.other(self.offense)
            self.yard, self.down = int(R.clip(new_yard, 1, 99)), 1
            self.dist = min(10, 100 - self.yard)                                   # rendu tout près de l'en-but : « & goal »
            if new_yard >= 100:                                                    # retour pour un touchdown
                ev.touchdown = True
                self._bump(res.defender, def_t.name, def_td=1)
                self._score_touchdown(ev, self.offense)
            return
        # incomplete (ou DPI)
        CREDIT.on_target(self, res, 0, False, def_t.name)
        ev.result = "incomplete"
        ev.seconds = self._runoff("pass", True)
        self._tick(ev.seconds)
        if res.dpi:
            gain = int(R.clip(self.rng.gauss({"short": 6, "intermediate": 14, "deep": 26}[concept.depth], 5), 3, 40))
            gain = min(gain, 99 - self.yard) if self.yard < 99 else 0
            ev.result, ev.yards = "dpi", gain
            ev.first_down = True
            self.yard += gain
            self.down, self.dist = 1, min(10, 100 - self.yard)
            ev.flags.append("dpi")
            return
        self._next_down(ev, off_t)

    def _situation_points(self, off_t, def_t, off, dfn):
        """Football de situation (FootballEngine/situations.py) : points de préparation de l'attaque et de la défense dans la situation de l'action."""
        sit = SIT.classify(self.down, self.dist, self.yard, self.quarter, self.clock, self._clock_mode())
        if sit is None:
            return 0.0, 0.0
        return (SIT.points(off_t, "offense", sit, off.everyone(), off_t.oc.play_calling),
                SIT.points(def_t, "defense", sit, dfn.everyone(), def_t.dc.gameplanning))

    @staticmethod
    def _exec_id(call) -> str:
        """Le jeu se nomme par rapport au côté fort de la formation (strong = « _left », weak = « _right »). Côté fort à droite : le jeu s'exécute de l'autre côté du terrain."""
        p = call.play
        if call.kind == "run" and call.strength == "right" and not call.custom and p in RUN_PLAYS and p.endswith(("_left", "_right")):
            q = p[:-5] + "_right" if p.endswith("_left") else p[:-6] + "_left"
            return q if q in RUN_PLAYS else p
        return p

    def _strength_for(self, call, off, dfn) -> Optional[str]:
        """
        Côté fort que choisit le staff : « left » / « right », ou None (milieu du terrain, rien ne le désigne).
        Passe : le côté ouvert (le plus large du terrain) : plus de place pour les routes, les receveurs en surnombre y sont.
        Course : les jeux se nomment par rapport au côté fort ; le staff choisit où il veut courir (meilleur duel de ligne, sinon côté ouvert) : le côté fort est de ce côté pour un jeu strong, de l'autre pour un jeu weak.
        Les duels : chaque côté, tackle et guard contre la moitié de ligne défensive en face (la ligne ne change pas de côté : c'est l'attaque qui s'adapte).
        """
        wide = "right" if self.ball_y > GEO.MID + 1.0 else "left" if self.ball_y < GEO.MID - 1.0 else None
        play = RUN_PLAYS.get(call.play) if call.kind == "run" else None
        if play is None:
            return wide
        edge = self._side_duels(off, dfn, play)
        target = max(edge, key=edge.get) if abs(edge["left"] - edge["right"]) >= 1.0 else wide or "left"        # où le staff veut courir : le côté du meilleur duel de ligne, sinon le côté ouvert
        weak = play.side in ("left", "right") and play.id.endswith("_right")
        if call.custom:
            from FootballEngine import custom_play
            base = custom_play.design_strength(call.custom)
            weak = play.id.endswith(("_left", "_right")) and base != 0 and base != (1 if call.custom.side == "left" else -1)
        if weak:
            return "left" if target == "right" else "right"                 # un jeu côté faible va vers `target` : le côté fort est de l'autre côté
        return target

    @staticmethod
    def _side_duels(off, dfn, play) -> Dict[str, float]:
        """Avantage moyen des bloqueurs de chaque côté (gauche : y croissants) sur les défenseurs de la ligne qui leur font face, comme les paires de la course."""
        inside = play.gap == "inside"
        block = (lambda p: p.mix(run_block_strength=.55, run_block_footwork=.45)) if inside else (lambda p: p.mix(run_block_footwork=.6, run_block_strength=.4))      # noqa: E731
        shed = (lambda p: p.mix(block_shedding=.5, strength=.3, tackle=.2)) if inside else (lambda p: p.mix(block_shedding=.4, tackle=.25, speed=.35))             # noqa: E731
        n = len(dfn.dl)
        half = max(1, n // 2)
        sides = {"left": (off.ol[0:2], dfn.dl[n - half:]), "right": (off.ol[3:5], dfn.dl[:half])}
        out = {}
        for side, (blockers, front) in sides.items():
            pairs = [(b, front[i % len(front)]) for i, b in enumerate(blockers)] if front else []
            out[side] = sum(block(b) - shed(d) for b, d in pairs) / len(pairs) if pairs else 0.0
        return out

    def _own_runs(self, off_name):
        """Les courses de cette attaque dans le match jusqu'ici (la plus ancienne d'abord)."""
        return [e for e in self.events if e.type == "run" and e.situation.offense == off_name and e.offense_call.get("play") in RUN_PLAYS]

    def _run_threat(self, off_name, def_name):
        """
        Part de crédit que la défense donne à la course (1 = équipe normale : ~42 % de courses et ~4,4 yards par course) d'après ce qu'elle a vu de cette attaque
        (match + scouting) : sans course, la fausse remise ne mord plus, et une course qui ne gagne rien ne fait pas peur non plus (la réussite compte autant que le nombre).
        """
        seen = self.tend[def_name].off[off_name]
        runs = sum(n for (_, kind), n in seen.items() if kind == "run")
        total = runs + sum(n for (_, kind), n in seen.items() if kind == "pass")
        share = (RUN_PRIOR * 8 + runs) / (8 + total)
        mine = self._own_runs(off_name)
        n, yds = len(mine), sum(e.yards for e in mine)
        misc = ((self._history or {}).get(off_name) or {}).get("misc") or {}
        if misc.get("runs"):                                              # le film de la saison pèse, plafonné
            w = min(float(misc["runs"]), RUN_HIST_CAP)
            n, yds = n + w, yds + misc.get("run_yds", 0) * w / misc["runs"]
        ypc = (yds + RUN_YPC_K * RUN_YPC_PRIOR) / (n + RUN_YPC_K)
        success = R.clip((max(ypc, 0.1) / RUN_YPC_PRIOR) ** RUN_SUCCESS_POW, 0.7, 1.3)
        return max(0.1, min(1.35, share / RUN_PRIOR * success))

    def _counter_bait(self, off_name, play) -> float:
        """
        Un counter ne vaut que si la défense a coulé d'un côté : plus les dernières courses sont parties du côté opposé (le leurre), plus les linebackers se trompent
        (0 à COUNTER_BAIT). Après une série de courses du même côté que le counter, il n'y a plus de leurre ; rien tant qu'on n'a pas vu de courses.
        """
        if play.style != "counter" and "counter" not in play.id:
            return 0.0
        recent = [e for e in self._own_runs(off_name)[-COUNTER_WINDOW:] if RUN_PLAYS[e.offense_call["play"]].side in ("left", "right")]
        if not recent:
            return 0.0
        opposite = sum(RUN_PLAYS[e.offense_call["play"]].side != play.side for e in recent)
        return COUNTER_BAIT * max(0.0, (2.0 * opposite - len(recent)) / len(recent)) * min(1.0, len(recent) / 4.0)

    def _run_seen(self, off_t, def_t, play):
        """(reconnue, trompée) : ce que la défense sait de cette course, puis ce que la procédure et le leurre lui ont fait croire."""
        fam = run_family(play.id)
        seen = self.__dict__.setdefault("_runs_seen", {}).setdefault(off_t.name, {})
        known = FILM.both(R.run_familiarity(seen.get(fam, 0) + self._reviewed(def_t.name, "def", fam), def_t.dc.gameplanning), self._known_by_film(off_t.name, fam), R.RUN_KNOWN_MAX)
        seen[fam] = seen.get(fam, 0) + 1
        return max(known, self._look_seen[0]), max(self._look_seen[1], self._counter_bait(off_t.name, play))

    def _coverage_read(self, off_t, def_t, cov) -> float:
        """Lecture gagnée par le quarterback sur une couverture qu'il a déjà vue plusieurs fois."""
        seen = self.__dict__.setdefault("_covers_seen", {}).setdefault(def_t.name, {})
        q = off_t.oc.play_calling
        live = R.coverage_familiarity(seen.get(cov.id, 0) + self._reviewed(off_t.name, "off", cov.id), q)
        hit, miss = FILM.expected(self._tell(def_t.name, "def", self._sit, q), cov.id)
        gain = R.COVERAGE_READ * (max(FILM.both(live, FILM.coverage_known(self.film[def_t.name]["def"], cov.id, q)), hit) - miss)
        seen[cov.id] = seen.get(cov.id, 0) + 1
        return gain

    def _spatial(self, ev, res):
        """Moteur 2D : trace de l'action et position du ballon en largeur pour l'action suivante."""
        ev.trace = getattr(res, "trace", None)
        if ev.trace:
            self._play_len = len(ev.trace["frames"]) * ev.trace["dt"] - 0.4
        motion = getattr(res, "motion", None)
        if motion:                                                       # ce que la motion a donné : qui bougeait, la défense a-t-elle suivi
            if motion.get("applied"):
                ev.offense_call["motion_player"] = str(motion["mover_id"]) if motion.get("mover_id") is not None else None
                ev.offense_call["motion_info"] = {k: motion[k] for k in ("mover", "late", "clue", "man_prob", "disguised", "follow_ratio")}
            else:
                ev.offense_call["motion_info"] = {"applied": False, "reason": motion.get("reason")}
        end_y = getattr(res, "end_y", None)
        self.ball_y = GEO.snap_y(end_y) if end_y is not None else GEO.MID

    def _out_of_bounds(self, res, normal: float, hurry: float, spatial_floor: float = 0.0) -> bool:
        """
        Sortie du terrain (l'horloge s'arrête) : constatée par le moteur 2D, tirée au sort par le moteur abstrait. spatial_floor : part
        tirée au sort en plus en 2D (les courses du moteur 2D finissent encore trop rarement près de la touche : sans ce complément,
        l'horloge tournerait trop et il y aurait moins d'actions).
        """
        milk = self._clock_mode() == "milk"                              # 5-minute offense : le porteur reste dans le terrain
        man = getattr(res, "carrier", None) or getattr(res, "target", None)
        if man is not None and "out_of_bounds" in man.traits and not milk and self.rng.random() < R.OOB_RATE:
            return True
        if getattr(res, "end_y", None) is not None:
            return ("out_of_bounds" in res.flags and not (milk and self.rng.random() < 0.6)) or self.rng.random() < spatial_floor * (0.3 if milk else 1.0)
        return self.rng.random() < (hurry if self._hurry() else normal * (0.35 if milk else 1.0))

    # --- mise à jour après un jeu normal
    def _advance(self, ev, yards, result, out_of_bounds, off_t, kind="run"):
        ev.result = ev.result or result
        self._oob = bool(out_of_bounds)
        ev.seconds = self._runoff(kind, bool(out_of_bounds))
        self._tick(ev.seconds)
        ev.yards = yards
        if self.yard + yards >= 100:
            ev.touchdown = True
            return self._score_touchdown(ev, self.offense)
        self.yard += yards
        self.dist -= yards
        if self.dist <= 0:
            ev.first_down = True
            self.down, self.dist = 1, min(10, 100 - self.yard)
        else:
            self._next_down(ev, off_t)

    def _next_down(self, ev, off_t):
        self.down += 1
        if self.down > 4:
            ev.turnover = True
            ev.flags.append("turnover_on_downs")
            self._flip(100 - self.yard)

    # --- points
    def _score_touchdown(self, ev, team):
        ev.points = 6
        self._dead()
        self.score[team] += 6
        ev.flags.append("touchdown")
        self._pending_td = team

    def _conversion(self, team):
        """Point supplémentaire ou tentative à deux points après un touchdown (événements distincts)."""
        diff = self.score[team] - self.score[self.other(team)]
        kicker = self.teams[team].best("K")
        if not self.overtime and ai_mod.two_point_choice(diff, self.quarter, self.clock, self.teams[team].hc):
            ok = self.rng.random() < 0.47
            ev = self._new_event("two_point", 0, result="good" if ok else "failed", points=2 if ok else 0)
            ev.situation.yard_line = 98
            self.score[team] += 2 if ok else 0
            self._scene(ev, SCN.two_point, self.teams[team], self.teams[self.other(team)], ok, self._scene_seed(ev))
        elif not self.overtime:
            skill = kicker.mix(kick_accuracy=.7, kick_power=.3) if kicker else 75
            chance = R.clip(0.945 + 0.004 * (skill - 80), 0.8, 0.995)
            picked = self._kick_block(team, 33, 85, False)
            ok = picked is None and self.rng.random() < self._unblocked(chance, 33)
            ev = self._new_event("extra_point", 0, result="good" if ok else "blocked" if picked else "missed", points=1 if ok else 0)
            ev.situation.yard_line = 85
            self.score[team] += 1 if ok else 0
            self._scene(ev, SCN.place_kick, self.teams[team], self.teams[self.other(team)], 85.0, GEO.MID, ok, picked is not None, self._scene_seed(ev), picked)
            if picked is not None:
                self._credit_block(ev, picked, self.other(team))
                if picked["td"]:                             # ramené dans l'autre en-but : deux points pour la défense
                    ev.points = 2
                    ev.flags.append("defense_two")
                    self.score[self.other(team)] += 2
        else:
            return
        self._emit(ev, ev.situation)

    def _safety(self, ev, off_t, def_t):
        ev.result, ev.seconds = "safety", self._runoff("sack", False)
        self._tick(ev.seconds)
        self.score[def_t.name] += 2
        ev.points = 2
        ev.flags.append("safety")
        self._pending_kick_by = off_t.name
        if self.overtime:
            self._ot_safety = True                             # prolongation : un safety termine le match

    def field_goal_odds(self, team: str) -> dict:
        """Le field goal d'ici : distance et chances de réussite du kicker de `team`."""
        dist = 100 - self.yard + 17
        return {"distance": dist, "probability": round(self._fg_probability(team, dist, self.teams[team].best("K"), self._st_bonus(team, 0.01)), 3)}

    def _special(self, off_t, kind: str):
        """Field goal ou punt, à n'importe quelle tentative. En horloge réelle, un temps mort reste possible jusqu'au coup de pied."""
        calls = self._punt_calls(off_t.name) if kind == "punt" else None
        if self.real and not all(self._hold(t, kind) for t in self.teams if self._human(t)):
            return None
        if kind == "punt":
            return self._punt(off_t, calls)
        return self._field_goal(off_t, off_t.best("K"), 100 - self.yard + 17)

    def _punt_calls(self, punting: str):
        """Appels des deux camps sur un punt (FootballEngine/punt_calls.py) : le vôtre, sinon celui du coach IA. L'adversaire ne connaît pas votre choix."""
        ret = self.other(punting)
        diff = self.score[ret] - self.score[punting]

        def ask(team, side, advice):
            fn = getattr(self.controllers.get(team), "punt_call", None)
            picked = fn(side, advice, self) if fn else None
            return picked if picked in (PC.PUNT if side == "punt" else PC.RETURN) else None
        mine = PC.ai_punt(self.yard, self.rng)
        theirs = PC.ai_return(self.yard, diff, self.quarter, self.clock, self.teams[ret].hc.aggressiveness, self.rng)
        return (ask(punting, "punt", PC.advise_punt(self.yard)) or mine, ask(ret, "return", PC.advise_return(self.yard, diff, self.quarter, self.clock)) or theirs)

    def _look_of(self, off_t, def_t, call, formation, off, dfn, dcall) -> dict:
        from FootballEngine import plays2d
        return plays2d.presnap_look(off, dfn, self._lined_up(call, formation), dcall.coverage, blitz_of(dcall.blitz), dcall.press, self.yard, self.ball_y, call.motion, self._motion_key(),
                                    def_t.dc.gameplanning, show=SHOW.is_show(dcall.show, dcall.front), strength=call.strength, matchups=self._matchups_of(def_t.name),
                                    **self._spots(call))

    @staticmethod
    def _lined_up(call, formation: str) -> str:
        """Formation réellement jouée par le moteur 2D : un draw part toujours du shotgun."""
        return "shotgun" if call.kind == "run" and call.play == "draw" and not call.custom else formation

    @staticmethod
    def _spots(call):
        """Places d'un jeu dessiné par le joueur, avant et après son shift (rien : l'alignement habituel de la formation)."""
        if not call.custom:
            return {}
        from FootballEngine import custom_play
        built = custom_play.oriented(call.custom, call.strength)
        return {"spots": built.spots, "start": built.start}

    def _recalled(self, team: str) -> bool:
        """Le contrôleur vient-il de prendre un temps mort alors que les appels étaient faits ? (lu une seule fois)"""
        fn = getattr(self.controllers.get(team), "take_recall", None)
        return bool(fn and fn())

    def _hold(self, team: str, what: str, look=None) -> bool:
        """Horloge réelle : les appels sont faits, `team` peut encore arrêter le jeu avant le snap. False : temps mort pris, l'avant-snap recommence."""
        fn = getattr(self.controllers.get(team), "hold", None)
        if fn is None:
            return True
        fn(what, look, self)
        return not self._recalled(team)

    def _field_goal(self, off_t, kicker, distance):
        if not self._go_snap():
            return None
        snap_delta, bad_snap = self._snap(off_t.name)
        if bad_snap and self.rng.random() >= BAD_SNAP_BLOCK:   # le holder sauve le snap, le coup de pied part mal
            bad_snap, snap_delta = False, snap_delta - 12.0
        rushing = self.other(off_t.name)
        picked = self._kick_block(off_t.name, distance, self.yard, bad_snap)
        ok = picked is None and self.rng.random() < self._unblocked(self._fg_probability(off_t.name, distance, kicker, self._st_bonus(off_t.name, 0.01) + 0.006 * snap_delta), distance)
        seconds = 5 if picked is None else 5 + int(picked["back"] / 7)
        ev = self._new_event("field_goal", seconds, result="good" if ok else "blocked" if picked else "missed", yards=distance, points=3 if ok else 0)
        ev.players = {"kicker": self._who(kicker)}
        self._scene(ev, SCN.place_kick, off_t, self.teams[rushing], float(self.yard), self.ball_y, ok, picked is not None, self._scene_seed(ev), picked)
        self._tick(seconds)
        self._bump(kicker, off_t.name, fga=1, fgm=int(ok))
        if ok:
            self.score[self.offense] += 3
            self._kickoff_pending = True
            self._kicking_team = self.offense
        elif picked is not None:
            self._flip(int(R.clip(100 - picked["x"] + picked["back"], 1, 99)))
            self._credit_block(ev, picked, rushing)
            if picked["by"] is not None:
                self._block_return(ev, picked, off_t, rushing)
        else:
            self._flip(100 - max(1, min(80, self.yard - 7)))
        self._emit(ev, ev.situation)
        self._st_snap((off_t.name, "FG"), (self.other(off_t.name), "FGB"))
        self._after_return_td()

    def _unblocked(self, chance: float, distance: float) -> float:
        """Les réussites réglées par distance comptaient déjà les coups de pied bloqués : quand il passe la ligne, il rentre donc un peu plus souvent."""
        return min(0.997, chance / (1.0 - PC.kick_block_chance(distance)))

    def _block_edge(self, rushing: str, kicking: str, punt: bool) -> float:
        """Charge contre protection : préparation, connaissance de la phase et joueurs alignés des deux côtés (special_teams.block_points)."""
        return ST_.block_factor(ST_.block_points(self.teams[rushing], "PR" if punt else "FGB") - ST_.block_points(self.teams[kicking], "PUNT" if punt else "FG"))

    def _blocker(self, rushing: str, punt: bool):
        """Celui qui touche le ballon : un des rushers alignés, plus souvent les meilleurs. Sur un field goal, il vient du milieu de la ligne."""
        men = [(n, p) for n, p in ST_.unit(self.teams[rushing], "FGB") if p is not None and (punt or n in ("R3", "R4", "R5", "R6", "R7"))]
        return self.rng.choices([p for _, p in men], [max(1.0, ST_.skill(p, "rush") + 6.0 * ST_.exec_points(ST_.st_mastery(p, "FGB"))) ** 3 for _, p in men])[0] if men else None

    def _kick_block(self, kicking: str, distance: float, yard: float, bad_snap: bool):
        """
        Field goal ou extra point : None s'il passe la ligne. Sinon qui l'a bloqué, où la défense le ramasse (repère de l'équipe qui botte) et son retour.
        Il y a tout le terrain à remonter : le touchdown est rare.
        """
        rushing = self.other(kicking)
        if not bad_snap and self.rng.random() >= PC.kick_block_chance(distance, self._block_edge(rushing, kicking, False)):
            return None
        out = {"blocker": None if bad_snap else self._blocker(rushing, False), "x": int(yard) - 7, "back": 0, "td": False, "safety": False, "by": None}
        if self.rng.random() < FG_BLOCK_LOOSE:
            men = [p for _, p in ST_.unit(self.teams[rushing], "FGB") if p is not None]
            out.update(by=self.rng.choice(men) if men else None, x=max(1, int(yard) - 9))
            out["td"] = bool(men) and self.rng.random() < FG_BLOCK_TD / FG_BLOCK_LOOSE
            out["back"] = out["x"] if out["td"] else min(out["x"] - 1, int(self.rng.expovariate(1.0 / FG_BLOCK_BACK_MEAN)))
        return out

    def _credit_block(self, ev, picked: dict, rushing: str):
        """Le joueur qui a touché le ballon ; aucun quand le snap était raté."""
        if picked.get("blocker") is not None:
            ev.players["blocker"] = self._who(picked["blocker"])
            self._bump(picked["blocker"], rushing, kick_blocks=1)
        if ev.type == "extra_point" and picked["td"]:
            ev.players["recoverer"] = self._who(picked["by"])

    def _punt(self, off_t, calls=None):
        if not self._go_snap():
            return None
        calls = calls or ("balanced", "balanced")
        punter = off_t.best("P")
        snap_delta, bad_snap = self._snap(off_t.name)
        room = 100.0 - self.yard
        kick = PU.kick(punter, room, R.punt_leg(punter, self._st_bonus(off_t.name, 1.5) - self._wx["punt"] + WX.PUNT_CARRY * self._tailwind(off_t.name) + 0.5 * snap_delta + PC.GROSS[calls[1]]), self.rng)
        ret, let, abs_td, dropped, picked = None, False, False, None, None
        receiving = self.other(off_t.name)
        if bad_snap and self.rng.random() >= BAD_SNAP_BLOCK:  # snap raté mais récupéré : le punter dégage en catastrophe, plus court
            bad_snap, kick = False, PU.Punt(max(15, kick.gross - 14))
        land = room - kick.gross                             # point de chute, en yards depuis l'en-but de l'équipe qui reçoit
        returner = next((p for n, p in ST_.unit(self.teams[receiving], "PR") if n.startswith("R")), None)
        blocked = bad_snap or self.rng.random() < PC.block_chance(*calls, self._block_edge(receiving, off_t.name, True))
        yards = kick.gross
        if blocked:                                          # snap raté ou rush gagnant : punt bloqué ou ramassé derrière la ligne
            yards, result, picked = 0, "blocked", self._block_recovery(receiving)
            picked["blocker"] = None if bad_snap else self._blocker(receiving, True)
            net_spot = int(R.clip(100 - picked["x"] + picked["back"], 1, 99))
        elif land <= 0:
            net_spot, result, yards = 20, "touchback", int(room)
        elif kick.out:                                       # sorti en touche là où il a franchi la ligne
            net_spot, result = max(1, int(land)), "out_of_bounds"
        elif PU.lets_go(returner, land, self.rng):           # trop près de sa ligne : le retourneur s'écarte
            let = True
            gunners = [p for n, p in ST_.unit(off_t, "PUNT") if n.startswith("G")]
            result, net_spot = PU.bounce(punter, max(gunners, key=lambda p: p["speed"], default=None), land, self.rng, PC.DOWNING[calls[0]])
            yards = int(room) - (net_spot if result == "downed" else 0)
        elif self.engine == "2d" and RT.ENABLED:             # retour joué dans l'espace : arrêt de volée ou retour
            ret = RT.punt_return(self.teams[receiving], off_t, punter, room, kick.gross, self.rng,
                                 self._st_edge(receiving, off_t.name), self.keep_traces, calls, kick.y, kick.hang)
            net_spot = 20 if ret.end_x < 1.0 else int(round(R.clip(ret.end_x, 1, 99)))
            result = "fair_catch" if ret.fair_catch else "return"
        else:
            roll = max(0, int(self.rng.gauss(8 + 0.5 * self._st_edge(receiving, off_t.name) + PC.ABSTRACT_ROLL[calls[0]] + PC.ABSTRACT_ROLL[calls[1]], 5)))
            returned = self.rng.random() > (0.55 if kick.pin else 0.2)                  # ballon haut quand le punter vise : la couverture est déjà là
            abs_td = returned and self.rng.random() < max(0.0, PR_TD_RATE + 0.001 * self._st_edge(receiving, off_t.name))
            if abs_td:
                roll = 100 - land                               # tout le terrain depuis la réception jusqu'à l'en-but adverse
            net_spot = int(max(1, min(99, land + roll if returned else land)))
            result = "return" if returned else "fair_catch"
            if returned:
                dropped = self._credit_return("punt", receiving, off_t.name, int(roll), abs_td)
        ev = self._new_event("punt", 10, result=result, yards=yards)
        ev.players = {"punter": self._who(punter)}
        ev.flags += [f"punt_{calls[0]}", f"pr_{calls[1]}"] + ["pin"] * kick.pin + ["let_go"] * let
        if not blocked and ret is None and (let or result == "fair_catch") and returner is not None:
            ev.players["returner"] = self._who(returner)
        if not blocked and result != "touchback" and not abs_td:
            ev.flags.append(f"spot_{net_spot}")
        if blocked:
            self._credit_block(ev, picked, receiving)
            self._scene(ev, SCN.blocked_punt, off_t, self.teams[receiving], float(self.yard), self.ball_y, self._scene_seed(ev), picked)
        elif ret is None:
            self._scene(ev, SCN.dead_punt, self.teams[receiving], off_t, punter, room, kick.gross, "touchdown" if abs_td else result, net_spot, self._scene_seed(ev),
                        calls, kick.y, let, kick.hang, teams=(receiving, off_t.name))
        self._tick(10)
        self._bump(punter, off_t.name, punts=1, punt_yds=yards, punt_in20=int(not blocked and result != "touchback" and net_spot <= 20 and not abs_td), punt_tb=int(result == "touchback"))
        if result == "return":                               # le long snapper court dans la couverture : il plaque parfois
            ls = off_t.best("LS")
            if ls and self.rng.random() < 0.02 + 0.1 * ls["tackle"] / 100.0:
                self._bump(ls, off_t.name, tackles=1, st_tackles=1)
        self._flip(net_spot)
        if ret is not None:
            self._return_event(ev, ret, receiving, off_t.name)
        elif abs_td:
            ev.touchdown = True
            self._score_touchdown(ev, receiving)
        elif dropped:
            self._return_fumble(ev, R.own_recovery(self.rng, dropped[3], dropped[2], net_spot, "return"), dropped[0], dropped[1], receiving, off_t.name)
        elif picked is not None:
            self._block_return(ev, picked, off_t, receiving)
        self._emit(ev, ev.situation)
        self._st_snap((off_t.name, "PUNT"), (receiving, "PR"))
        self._after_return_td()

    def _block_recovery(self, receiving: str) -> dict:
        """Punt bloqué : où l'équipe qui l'a contré ramasse le ballon (repère de l'équipe qui dégage), par qui, et son retour. x <= 0 : dans l'en-but."""
        x = self.yard - 6 + int(round(self.rng.gauss(0.0, 2.0)))
        rush = [p for n, p in ST_.unit(self.teams[receiving], "PR") if not n.startswith("R")]
        by = self.rng.choice(rush) if rush else None
        if x <= 0:                                           # ballon libre dans l'en-but : touchdown si la défense tombe dessus, sinon safety
            td = self.rng.random() < BLOCK_END_ZONE_TD
            return {"x": 0, "back": 0, "td": td, "safety": not td, "by": by if td else None}
        td = self.rng.random() < R.clip(BLOCK_TD - 0.004 * (x - 25), 0.05, 0.6)            # il n'y a presque plus personne devant : plus l'en-but est proche, plus souvent
        back = x if td else min(x - 1, int(self.rng.expovariate(1.0 / BLOCK_BACK_MEAN)))
        return {"x": x, "back": max(0, back), "td": td, "safety": False, "by": by}

    def _block_return(self, ev, picked: dict, off_t, receiving: str):
        ev.players["recoverer"] = self._who(picked["by"])
        ev.matchups["block"] = {"return": picked["back"]}
        if picked["td"]:
            ev.touchdown = True
            self._bump(picked["by"], receiving, def_td=1)
            self._score_touchdown(ev, receiving)
        elif picked["safety"]:                               # récupéré par l'équipe qui dégage dans son propre en-but
            self.score[receiving] += 2
            ev.points = 2
            ev.flags.append("safety")
            self._kickoff_pending, self._kicking_team = True, off_t.name
            if self.overtime:
                self._ot_safety = True

    def _st_edge(self, receiving: str, kicking: str) -> float:
        """Points de contexte d'un retour : coordinateurs des équipes spéciales (teaching) des deux côtés."""
        return self._st_bonus(receiving, 1.5) - self._st_bonus(kicking, 1.5)

    def _credit_return(self, kind: str, receiving: str, kicking: str, yards: int, td: bool = False):
        """Retour tiré au sort (moteur abstrait) : le retourneur de l'alignement KR / PR est crédité des yards, un joueur de la couverture du plaquage."""
        phase, cover_phase = ("KR", "KO") if kind == "kickoff" else ("PR", "PUNT")
        tag = "kr" if kind == "kickoff" else "pr"
        returners = [p for n, p in ST_.unit(self.teams[receiving], phase) if n.startswith("R")]
        if returners:
            self._bump(returners[0], receiving, **{f"{tag}_att": 1, f"{tag}_yds": int(yards), f"{tag}_td": int(td)})
        cover = [p for n, p in ST_.unit(self.teams[kicking], cover_phase) if p.position not in ("K", "P", "LS")]
        if cover:
            weights = [max(1.0, p.mix(tackle=.6, speed=.4)) ** 3 for p in cover]       # les meilleurs plaqueurs et les plus rapides arrivent les premiers
            tackler = self.rng.choices(cover, weights)[0]
            self._bump(tackler, kicking, tackles=1, st_tackles=1)
            if returners and not td and self.rng.random() < R.fumble_chance(R.Tuning.RETURN_FUMBLE_RATE, returners[0]):
                by = self.rng.choice([p for p in cover if p is not tackler] or cover)
                return returners[0], tackler, by, [p for n, p in ST_.unit(self.teams[receiving], phase) if p is not returners[0]]
        return None

    def _return_event(self, ev, ret, receiving: str, kicking: str):
        """Retour 2D : retourneur, plaqueur, yards de retour, touchdown éventuel, trace (vue du côté de l'équipe qui reçoit)."""
        ev.players["returner"] = self._who(ret.returner)
        if ret.tackler is not None:
            ev.players["tackler"] = self._who(ret.tackler)
            self._bump(ret.tackler, kicking, tackles=1, st_tackles=1)
        if not ret.fair_catch:
            ev.flags.append(f"return_{max(0, ret.yards)}")
            tag = "kr" if ret.kind == "kickoff" else "pr"
            self._bump(ret.returner, receiving, **{f"{tag}_att": 1, f"{tag}_yds": int(ret.yards), f"{tag}_td": int(bool(ret.touchdown))})
        if ret.fair_catch:
            ev.flags.append("fair_catch")
        ev.flags += [f for f in ret.flags if f == "broken_tackle"]
        if ret.trace is not None:
            ret.trace["teams"] = {"O": receiving, "D": kicking}
            ev.trace = ret.trace
        if ret.touchdown:
            ev.touchdown = True
            self._score_touchdown(ev, receiving)
        elif ret.fumble is not None:
            self._return_fumble(ev, ret.fumble, ret.returner, ret.tackler, receiving, kicking)

    def _return_fumble(self, ev, f, loser, forced, receiving: str, kicking: str):
        """Ballon perdu par le retourneur : l'équipe qui a botté repart de là où elle l'a ramassé, plus son retour. `turnover` reste faux : l'attaque de l'action est celle qui botte."""
        if f.kept:                                           # un coéquipier se couche dessus : la balle reste à eux
            ev.flags.append("return_fumble_kept")
            ev.players["recoverer"] = self._who(f.by)
            self._bump(forced, kicking, forced_fum=1)
            self.yard = f.x
            self.dist = min(10, 100 - self.yard)
            return
        ev.flags.append("return_fumble")
        ev.players["recoverer"] = self._who(f.by)
        ev.matchups["fumble"] = {"return": f.back, "lost_by": receiving}
        self._bump(loser, receiving, fumbles_lost=1)
        self._bump(forced, kicking, forced_fum=1)
        self._bump(f.by, kicking, fum_rec=1)
        self.offense = receiving
        self._flip(100 - f.x + f.back)
        if f.back >= f.x:
            ev.touchdown = True
            self._bump(f.by, kicking, def_td=1)
            self._score_touchdown(ev, kicking)

    def _after_return_td(self):
        td_team, self._pending_td = self._pending_td, None
        if td_team:
            self._conversion(td_team)
            self._kickoff_pending, self._kicking_team = True, td_team

    KNEEL_RUNOFF, KNEEL_STOPPED = 40, 2      # secondes d'un genou à terre : horloge qui tourne jusqu'au snap suivant, ou arrêtée par un temps mort

    def _kneel_window(self) -> int:
        """Temps que l'attaque peut écouler à genoux d'ici la 4e tentative : chaque temps mort restant de la défense arrête l'horloge après un genou."""
        kneels = 4 - self.down
        stops = min(kneels, self.timeouts.get(self.other(self.offense), 0))
        return self.KNEEL_RUNOFF * (kneels - stops) + self.KNEEL_STOPPED * stops

    def _kick_now(self, s, off_t) -> bool:
        """IA : plus le temps de rejouer, le field goal part avant la 4e tentative. Le joueur, lui, choisit son coup de pied dans la liste des jeux."""
        ctrl = self.controllers.get(self.offense)
        if ctrl is not None and hasattr(ctrl, "halftime_plan"):
            return False
        distance = 100 - self.yard + 17
        if self.real and self.pre["run"] and self.clock <= gameclock.PLAY_CLOCK + 10 and self._chewing():     # horloge qui tourne : le snap du field goal part à 3 secondes
            self.pre["snap_in"] = min(self.pre["pc"] - 1.0, max(0.0, self.clock - 3.0) + self.pre["hold"])
            return True
        return ai_mod.kick_before_fourth(s, self.timeouts.get(self.offense, 0), self._fg_probability(off_t.name, distance, off_t.best("K"), self._st_bonus(off_t.name, 0.01)), distance)

    def _wants_spike(self, off_t) -> bool:
        """2-minute drill sans temps mort : après un jeu qui a laissé tourner l'horloge, on jette le ballon au sol pour l'arrêter (IA ; le joueur appelle ses jeux)."""
        if self._clock_mode() != "hurry" or self.timeouts.get(self.offense, 0) or self.down > 2 or not 6 <= self.clock <= 50 or self.yard < 35:
            return False
        ctrl = self.controllers.get(self.offense)
        if ctrl is not None and hasattr(ctrl, "halftime_plan"):
            return False
        last = self.events[-1] if self.events else None
        if last is None or last.type not in ("run", "pass", "sack") or (not self.pre["run"] if self.real else last.seconds < 13) or last.turnover or last.touchdown:
            return False
        return self.rng.random() < R.clip(0.45 + 0.5 * (off_t.oc.play_calling - 50.0) / 50.0, 0.2, 0.95)

    def _spike(self):
        if self.real and self.pre["snap_in"] is not None:
            self.pre["snap_in"] = min(self.pre["snap_in"], 11.0)
        if not self._go_snap():
            return None
        seconds = int(self.rng.uniform(2, 4))
        ev = self._new_event("spike", seconds, result="spike", yards=0)
        self._scene(ev, SCN.spike, self.teams[self.offense], self.teams[self.other(self.offense)], float(self.yard), self.ball_y)
        self._dead(gameclock.PLAY_CLOCK)
        self._tick(seconds)
        self.down += 1
        return self._emit(ev, ev.situation)

    def _kneel(self):
        if not self._go_snap():
            return None
        defense = self.other(self.offense)
        seconds = self.KNEEL_RUNOFF
        use_timeout = False
        if self.timeouts.get(defense, 0) > 0:                 # la défense menée arrête l'horloge (IA : toujours ; contrôleur : s'il le veut)
            ctrl = self.controllers.get(defense)
            wants = ctrl.timeout(self.state(), game=self) if ctrl and hasattr(ctrl, "timeout") else None
            use_timeout = True if wants is None else bool(wants)
        if use_timeout or self.real:
            seconds = self.KNEEL_STOPPED
        if self.real:
            self.pre = {"pc": gameclock.PLAY_CLOCK, "run": True, "owed": float(self.KNEEL_RUNOFF - self.KNEEL_STOPPED), "snap_in": None, "hold": 0.0}
        ev = self._new_event("kneel", seconds, result="kneel", yards=-1)
        self._scene(ev, SCN.kneel, self.teams[self.offense], self.teams[defense], float(self.yard), self.ball_y)
        self._tick(seconds)
        self.yard = max(1, self.yard - 1)
        self.dist += 1
        self.down += 1
        self._emit(ev, ev.situation)
        if use_timeout and self.clock > 0 and self.real:
            self._real_timeout(defense, 1.0)
        elif use_timeout and self.clock > 0:
            self.timeouts[defense] -= 1
            t = self._new_event("timeout", 0, result=defense, flags=[f"left_{self.timeouts[defense]}"])
            self._emit(t, t.situation)

    # ------------------------------------------------------------------ boucle
    def _staff_tier(self, team: str) -> int:
        """Garde que le staff veut sur le terrain : le programme de la présaison, sinon la règle des matchs pliés (ai.garbage_tier)."""
        blowout = ai_mod.garbage_tier(self.quarter, self.clock, self.score[team] - self.score[self.other(team)], self.tiers[team])
        if not self.preseason or self.quarter > 4:
            return blowout
        starter_q = PRESEASON_STARTER_QUARTERS.get(self.preseason, 1)
        second = -(-(4 - starter_q) // 2)
        return max(blowout, 0 if self.quarter <= starter_q else 1 if self.quarter <= starter_q + second else 2)

    def who_plays(self) -> None:
        """Titulaires, seconde garde ou troisième garde, équipe par équipe (les blessés restent écartés). Regardé avant chaque action."""
        for name in self.teams:
            self.set_tier(name, self.tier_choice[name] if name in self.tier_choice else self._staff_tier(name))

    def set_tier(self, name: str, tier: int) -> None:
        if tier == self.tiers[name]:
            return
        team = self.teams[name]
        base = self._base_depth.pop(name, None) or {pos: list(lst) for pos, lst in team.players.items()}
        self.tiers[name] = tier
        for pos, lst in base.items():
            k = self._tier_shift(pos, len(lst), tier)
            team.players[pos] = lst[k:] + lst[:k]
        if tier:
            self._base_depth[name] = base
        self._tier_notes = [n for n in self._tier_notes if not n.endswith("_" + name)] + [f"unit{tier}_{name}"]

    @staticmethod
    def _tier_shift(pos: str, size: int, tier: int) -> int:
        n = PRESEASON_STARTERS.get(pos, 1)
        return min(tier * n, max(0, size - n))

    def set_order(self, name: str, pos: str, players: List[Player]) -> None:
        """Nouvel ordre d'un poste en plein match (`players` : tel qu'on le voit maintenant) ; l'ordre des titulaires suit, même quand une autre garde est sur le terrain."""
        self.teams[name].players[pos] = list(players)
        base = self._base_depth.get(name)
        if base:
            k = self._tier_shift(pos, len(players), self.tiers[name])
            base[pos] = players[len(players) - k:] + players[:len(players) - k]

    def _end_period(self) -> bool:
        """Fin d'un quart (temps écoulé). Retourne True si le match est terminé."""
        self._dead()
        if self.quarter in (1, 3):
            if self.quarter == 3:
                self._replan_ai()                                          # le score a pu changer : les staffs IA reprennent leur plan pour le 4e quart
            self.quarter, self.clock = self.quarter + 1, 900
            return False
        if self.quarter == 2:                                              # mi-temps : l'autre équipe reçoit
            self._halftime_adjustments()
            self._halftime_replan()
            self._halftime_speech()
            self.quarter, self.clock = 3, 900
            self.timeouts = {t: 3 for t in self.timeouts}
            self._kicking_team, self._kickoff_pending = self.first_receiver, True
            return False
        if self.score[self.home.name] != self.score[self.away.name]:
            return True
        self.overtime = True                                               # prolongations : 10 min (15 en playoffs, jusqu'à un vainqueur)
        self.quarter, self.clock = 5, 900 if self.playoff else 600
        self.timeouts = {t: 2 for t in self.timeouts}
        self._ot_possessions, self._ot_mark = 0, dict(self.score)
        self._kicking_team, self._kickoff_pending = self.first_receiver, True
        return False

    def _apply_traits(self, traits):
        """Traits qui tiennent au contexte du match (météo, terrain, grande affiche) et à la façon de jouer (spin, extra yard...)."""
        w = self.weather or {}
        now = {"cold": bool(w.get("cold")), "rain": w.get("sky") == "rain", "snow": w.get("sky") == "snow"}
        for sheet, home in ((self.home, True), (self.away, False)):
            for lst in sheet.players.values():
                for p in lst:
                    codes = traits.get(p.id)
                    if not codes:
                        continue
                    p.traits = tuple(codes)
                    pts = 0.0
                    for c in codes:
                        if c.startswith(("loves_", "hates_")) and now[c[6:]]:
                            pts += 3.0 if c.startswith("loves_") else -3.0
                        elif c == "road_warrior" and not self.neutral:
                            pts += -1.0 if home else 1.5
                        elif c == "homebody" and not self.neutral:
                            pts += 2.0 if home else -2.0
                        elif c == "prime_time":
                            pts += 2.5 if self.big_game else -0.7
                        elif c == "stage_fright":
                            pts += -2.5 if self.big_game else 0.7
                        elif c == "revenge_on":
                            pts += 3.0
                        elif c == "contract_hot":
                            pts += 2.5
                        elif c == "contract_slack":
                            pts -= 1.5
                        elif c == "spin":
                            p.a = dict(p.a)
                            for name, v in (("pass_rush_technique", 6.0), ("block_shedding", -6.0)):
                                if name in p.a:
                                    p.a[name] += v
                        elif c == "extra_yard":
                            p.slip, p.frag = p.slip * 1.3, p.frag * 1.1
                        elif c == "out_of_bounds":
                            p.slip, p.frag = p.slip * 0.8, p.frag * 0.9
                    p.day_form += pts

    @staticmethod
    def _late_flag(ev, player, on_offense: bool):
        """Faute sifflée après l'action (traits) : le mouchoir tombe à la fin de sa trace, sinon rien ne le montre à l'écran."""
        t = ev.trace
        if not t or not t.get("frames") or any(m["type"] == "flag" for m in t["marks"]):
            return
        t["marks"].append({"t": round(max(0, len(t["frames"]) - 3) * t["dt"], 1), "type": "flag", "player": player.id, "side": "offense" if on_offense else "defense"})
        t["marks"].sort(key=lambda m: m["t"])

    TAUNT_RATE = 0.05            # par joueur « taunter » sur le terrain, après un gros jeu

    def _taunt(self, ev, off: str, dfn: str):
        """Après un gros jeu, réussi ou encaissé, un taunter peut prendre 15 yards ; les siens gagnent un peu d'élan quand c'est le sien."""
        big = ev.touchdown or ev.turnover or ev.type == "sack" or (ev.type in ("run", "pass") and ev.yards >= 20)
        if not big:
            return
        for team, mine in ((off, not ev.turnover and ev.type != "sack"), (dfn, ev.turnover or ev.type == "sack")):
            ids = set(ev.on_field.get("offense" if team == off else "defense", ()))
            loud = [p for lst in self.teams[team].players.values() for p in lst if p.id in ids and "taunter" in p.traits]
            if not loud:
                continue
            if mine:
                self.momentum[team] = min(1.0, self.momentum[team] + 0.08)
                self._apply_momentum()
            if ev.touchdown or ev.turnover or self._pending_td or self._pending_kick_by or self.offense != off:
                continue                                  # le ballon change de mains : pas de yards à appliquer
            for p in loud:
                if self._taunt_rng.random() < self.TAUNT_RATE:
                    pen = self._new_event("penalty", 0, flags=["foul_taunting", "tacked_on"])
                    pen.players = {"fouler": self._who(p)}
                    self._late_flag(ev, p, team == off)
                    self._enforce(pen, -15 if team == off else 15)
                    self._emit(pen, pen.situation)
                    return

    HITTER_FLAG, REVENGE_FLAG = 0.015, 0.0015      # par action : plaquage ou couverture d'un Big hitter ; présence d'un joueur en revanche

    def _temper(self, ev):
        """Fautes de 15 yards d'après l'action : le Big hitter qui frappe, le joueur en revanche qui s'emporte."""
        if ev.type not in ("run", "pass") or ev.touchdown or ev.turnover or self._pending_td or self._pending_kick_by or self.offense != ev.situation.offense:
            return
        sides = {team: set(ev.on_field.get(key, ())) for key, team in (("offense", ev.situation.offense), ("defense", ev.situation.defense))}
        involved = {(ev.players.get(k) or {}).get("id") for k in ("tackler", "defender")}
        for team, ids in sides.items():
            for p in (x for lst in self.teams[team].players.values() for x in lst if x.id in ids and x.traits):
                rate = (self.HITTER_FLAG if "big_hitter" in p.traits and p.id in involved else 0.0) + (self.REVENGE_FLAG if "revenge_on" in p.traits else 0.0)
                if rate and self._taunt_rng.random() < rate:
                    foul = "unnecessary_roughness" if "big_hitter" in p.traits and p.id in involved else "unsportsmanlike"
                    pen = self._new_event("penalty", 0, flags=[f"foul_{foul}", "tacked_on"])
                    pen.players = {"fouler": self._who(p)}
                    self._late_flag(ev, p, team == ev.situation.offense)
                    self._enforce(pen, -15 if team == ev.situation.offense else 15)
                    self._emit(pen, pen.situation)
                    return

    HARD_DEF, HARD_OFF = 0.012, 0.004

    def _hard_count(self) -> Optional[bool]:
        """Hard count : faux départ de la ligne (True) ou hors-jeu de la défense (False), les moins attentifs d'abord ; None : rien."""
        qb = self.teams[self.offense].best("QB")
        if qb is None or "hard_count" not in qb.traits:
            return None

        def odds(team, group, base):
            men = self.teams[team].players.get(group) or []
            aware = sum(p["awareness"] for p in men[:5]) / len(men[:5]) if men else 72.0
            return base * R.clip(1.0 + 0.04 * (72.0 - aware), 0.3, 2.0)
        jumped, early = odds(self.other(self.offense), "DL", self.HARD_DEF), odds(self.offense, "OL", self.HARD_OFF)
        r = self.rng.random()
        return False if r < jumped else True if r < jumped + early else None

    def play(self) -> GameResult:
        guard = 0
        self._kicking_team, self._kickoff_pending = self.other(self.first_receiver), True
        while guard < 4000:
            guard += 1
            if self._kickoff_pending:
                self._kickoff_pending = False
                self._kickoff(self._kicking_team)
                continue
            if self.clock <= 0:
                if self.overtime:
                    if self.score[self.home.name] != self.score[self.away.name] or not self.playoff:
                        break
                    self.quarter, self.clock = self.quarter + 1, 900
                    continue
                if self._end_period():
                    break
                continue
            before_off = self.offense
            self.who_plays()
            self._play()
            if self.overtime:
                ended = self.offense != before_off or self._kickoff_pending
                if ended:
                    self._ot_possessions += 1
                lead = self.score[self.home.name] - self.score[self.away.name]
                if lead != 0 and ended and (self._ot_possessions >= 2 or self._ot_safety or any(self.score[t] - self._ot_mark[t] >= 6 for t in self.score)):
                    break
                self._ot_mark = dict(self.score) if ended else self._ot_mark
        return self.result()

    def result(self) -> GameResult:
        a, b = self.home.name, self.away.name
        winner = a if self.score[a] > self.score[b] else b if self.score[b] > self.score[a] else "Tie"
        return GameResult(a, b, dict(self.score), winner, self.overtime, self.events, self.stats, len(self.events), list(self.injuries))


def simulate_game(home: TeamSheet, away: TeamSheet, seed=None, playoff=False, controllers=None, plans=None, history=None,
                  engine: str = "abstract", keep_traces: bool = True, preseason: int = 0, neutral: bool = False, real_clock: bool = False, weather=None, injury_info=None,
                  traits=None, big_game: bool = False) -> GameResult:
    return Game(home, away, seed, playoff, controllers, plans, history, engine, keep_traces, preseason, neutral, real_clock, weather, injury_info, traits, big_game).play()
