"""
Déroulé jour par jour (spec : Specs/spec_calendrier_jour_par_jour.md).

Chaque jour a trois créneaux : le matin et l'après-midi (terrain : repos, situation, package, jeux) et le soir (vidéo, fitness ou repos). Le joueur choisit l'activité de chaque créneau libre ; les jours imposés par la NFL
(match, repos obligatoire du mardi, cutdown) sont fixes. Sans choix du joueur, c'est la recommandation du staff qui s'applique (Next comme Skip to).

Ce module est le moteur : activités, effets d'une demi-journée, recommandation du staff, usure. Il ne lit pas le disque (sauf `apply_learning`, qui écrit les
maîtrises du playbook) : les effets sont calculés par des fonctions pures, testables, calées sur la semaine actuelle (un semaine type de 10 demi-journées
libres donne les mêmes gains que le pas hebdomadaire de `playbook_learning.week_update`).

Activités d'une demi-journée libre :
    workout            condition physique (salle de sport, créneau du soir) : entraînement personnel (progression des notes), usure
    rest               récupération de l'usure, aucun apprentissage
    situation:<s>      football de situation (3e essai, zone rouge, 2 minutes, courte distance, no huddle, équipes spéciales)
    package:<famille>  une famille de jeux (courses intérieures, passes courtes...) : tous les jeux de la famille présents dans le playbook
    plays:<a,b,...>    1 à 5 jeux précis : moins on en choisit, plus chacun progresse vite
    video:<cible>      analyse vidéo (créneau du soir) : "opponent" (prochain adversaire) ou une situation ; fait monter le scouting et choisit le focus

Créneaux : "am" et "pm" prennent rest, situation, package ou plays ; "eve" (le soir) prend workout, video ou rest.
"""
import datetime as dt
from typing import Dict, List, Optional, Tuple

SLOTS = ("am", "pm", "eve")
FIELD_SLOTS = ("am", "pm")           # matin et après-midi : le terrain
EVENING_KINDS = ("workout", "video", "rest")          # ce que le soir accepte
FIELD_KINDS = ("rest", "situation", "package", "plays", "walkthrough", "indiv")     # ce que le matin et l'après-midi acceptent
WALK_SHARE = 0.15                    # un walkthrough (au pas, sans contact) apprend cette part d'une séance de jeux ; ni charge ni risque
INDIV_SPEED = 2.0                    # individuel : une technique par poste, travaillée seule, avance deux fois plus vite qu'à travers les jeux
INDIV_LOAD = 0.5                     # charge d'une séance individuelle, en part d'une séance de jeux
OPEN_SLOTS_PER_WEEK = 10             # demi-journées de terrain libres d'une semaine de match : lundi, mercredi, jeudi, vendredi, samedi (le mardi, l'équipe a congé ; le dimanche, match) ; autant de soirs libres
MAX_PLAYS, MIN_PLAYS = 5, 1

# ------------------------------------------------------------------ cadence : une semaine type reproduit le pas hebdomadaire
STD_PLAY_SLOTS = 4                   # demi-journées de jeux d'une semaine type de la recommandation du staff
STD_SIT_SLOTS = 2
STD_WORKOUT_SLOTS = 2                # séances de fitness d'une semaine type (soirs)
STD_ST_SLOTS = 1                     # séances d'équipes spéciales d'une semaine type (= la part d'entraînement ST par défaut, 10 %)
STD_NH_SLOTS = 1                     # séances de no huddle d'une semaine type (= la part par défaut, 10 %)
STD_PLAYS_PER_SLOT = 3               # jeux d'une séance « type » (la cadence de référence)
PLAY_SLOT_SHARE = 0.43               # un jeu touché par une séance de 3 jeux gagne cette part de WEEK_RATE (6 jeux x 2 séances = les 12 jeux-séances d'une semaine type)
MAX_PLAY_BOOST = 2.2                 # plafond du gain d'un jeu travaillé seul (par rapport à une séance de 3 jeux)
PLAY_EXPONENT = 0.7                  # même exposant que la dilution hebdomadaire (6 / n) ** 0,7
PERSONAL_STD = 0.5                   # part de l'entraînement personnel d'une semaine type (« balanced » : la moitié du temps)

# ------------------------------------------------------------------ usure par demi-journée
DAY_RECOVERY = 0.85 ** (1.0 / 7.0)   # part de l'usure gardée d'un jour à l'autre (0,85 par semaine, comme `WEAR_RECOVERY`)
WORKOUT_LOAD = 0.05                  # charge d'une séance de condition physique, en part de la charge d'un match de titulaire
SESSION_LOAD = 0.02                  # charge d'une séance de jeux ou de situation
REST_KEEP = 0.99                     # un créneau de repos (un tiers de jour) fait fondre l'usure de 1 % de plus
GAME_DAY_LOAD = 1.0

from FootballEngine import situations as SIT          # noqa: E402 - les situations de jeu (goal line, 3rd and long, 2-minute, 5-minute...) viennent du moteur

GAME_SITUATIONS = SIT.SITUATIONS
SITUATIONS = GAME_SITUATIONS + ("no_huddle", "special_teams")
SITUATION_LABEL = {**SIT.LABELS, "no_huddle": "No huddle", "special_teams": "Special teams"}
FAMILY_LABEL = {"run_inside": "Inside runs", "run_outside": "Outside runs", "pass_short": "Short passes", "pass_intermediate": "Intermediate passes",
                "pass_deep": "Deep passes", "protection": "Play action",
                "def_front": "Defensive fronts", "def_coverage": "Coverages", "def_blitz": "Blitzes"}
DEFENSE_FOCUS = 2.0                  # une séance de défense travaille la famille à fond ; en séance d'attaque, la défense ne fait que sa base en passant (apprentissage « passif »)
DEFENSE_FAMILIES = {"def_front": "front", "def_coverage": "cov", "def_blitz": "blitz"}      # séances de défense : famille -> préfixe des clés de maîtrise défensives

# jours imposés
KIND_OPEN, KIND_GAME, KIND_OFF, KIND_CUTDOWN = "open", "game", "off", "cutdown"


class PlanError(ValueError):
    pass


# ------------------------------------------------------------------ jours
def day_kind(day: dt.date, game_days: Dict[dt.date, str], tuesday_off: bool = True, cutdown: Optional[dt.date] = None) -> str:
    """Nature d'un jour : match (fixe), mardi de congé NFL après un match du week-end (fixe), cutdown (fixe) ou jour libre."""
    if day in game_days:
        return KIND_GAME
    if cutdown is not None and day == cutdown:
        return KIND_CUTDOWN
    if tuesday_off and day.weekday() == 1 and (day - dt.timedelta(days=2)) in game_days:
        return KIND_OFF
    return KIND_OPEN


def week_days(start: dt.date, days: int = 7) -> List[dt.date]:
    return [start + dt.timedelta(days=i) for i in range(days)]


# ------------------------------------------------------------------ activités
def parse(activity: str) -> Tuple[str, List[str]]:
    """'plays:slant,curl' -> ('plays', ['slant', 'curl']) ; 'workout' -> ('workout', [])."""
    if not isinstance(activity, str) or not activity:
        raise PlanError("Unknown activity.")
    kind, _, arg = activity.partition(":")
    if kind in ("workout", "rest"):
        return kind, []
    if kind == "situation":
        if arg not in SITUATIONS:
            raise PlanError(f"Unknown situation: {arg}.")
        return kind, [arg]
    if kind == "walkthrough" and not arg:                       # sans jeu : rien à répéter (feuille et base vides)
        return kind, []
    if kind == "indiv":                                          # 'indiv:WR=skill:route:slant,OL=…' ; un poste absent : au choix du staff (auto)
        from FootballEngine import assignments
        picks = [s for s in arg.split(",") if "=" in s]
        for item in picks:
            pos, _, skill = item.partition("=")
            if pos not in assignments.WEIGHTS or skill not in assignments.all_skills(pos):
                raise PlanError(f"Unknown technique: {item}.")
        return kind, picks
    if kind == "package":
        from Game.playbook_learning import FOCUS_PLAYS
        if arg not in FOCUS_PLAYS and arg not in DEFENSE_FAMILIES:
            raise PlanError(f"Unknown package: {arg}.")
        return kind, [arg]
    if kind in ("plays", "walkthrough"):
        plays = [p for p in arg.split(",") if p]
        if not MIN_PLAYS <= len(plays) <= MAX_PLAYS:
            raise PlanError(f"Choose between {MIN_PLAYS} and {MAX_PLAYS} plays.")
        if len(set(plays)) != len(plays):
            raise PlanError("The same play is chosen twice.")
        from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS
        for p in plays:
            if p not in RUN_PLAYS and p not in PASS_CONCEPTS:
                raise PlanError(f"Unknown play: {p}.")
        return kind, plays
    if kind == "video":
        if arg != "opponent" and arg not in SITUATIONS:
            raise PlanError(f"Unknown video target: {arg}.")
        return kind, [arg]
    raise PlanError("Unknown activity.")


def validate_day(kind: str, am: Optional[str], pm: Optional[str], eve: Optional[str] = None, days_to_game: Optional[int] = None) -> Dict[str, str]:
    """Contrôle les trois créneaux d'un jour libre : terrain le matin et l'après-midi, vidéo / fitness / repos le soir. La veille d'un match, la condition physique est interdite."""
    if kind != KIND_OPEN:
        raise PlanError("This day is fixed by the NFL calendar.")
    out = {}
    for slot, act in (("am", am), ("pm", pm), ("eve", eve)):
        k, _ = parse(act)
        if slot in FIELD_SLOTS and k not in FIELD_KINDS:
            raise PlanError("Fitness and video are evening activities.")
        if slot == "eve" and k not in EVENING_KINDS:
            raise PlanError("The evening is for video, fitness or rest.")
        if k == "workout" and days_to_game is not None and days_to_game <= 1:
            raise PlanError("No workout the day before a game.")
        out[slot] = act
    return out


def play_boost(n: int) -> float:
    """Gain relatif d'un jeu selon le nombre de jeux travaillés dans la séance : 1 pour 3 jeux, jusqu'à MAX_PLAY_BOOST pour un seul, moins pour 5."""
    n = max(1, int(n))
    return min(MAX_PLAY_BOOST, (STD_PLAYS_PER_SLOT / n) ** PLAY_EXPONENT)


def package_plays(family: str, playbook) -> List[str]:
    """Les jeux d'une famille présents dans le playbook de l'équipe (`playbook` : jeux connus ; None = toute la famille)."""
    from Game.playbook_learning import FOCUS_PLAYS
    if family in DEFENSE_FAMILIES:                                       # défense : fronts, couvertures ou blitzes (clés « front: », « cov: », « blitz: »)
        from Game.playbook_learning import def_keys_all
        plays = [k for k in def_keys_all() if k.startswith(DEFENSE_FAMILIES[family] + ":")]
    else:
        plays = list(FOCUS_PLAYS[family])
    if playbook is not None:
        known = set(playbook)
        plays = [p for p in plays if p in known]
    return plays


def effect(activity: str, playbook=None, wear_scale: float = 1.0) -> Dict:
    """
    Ce que produit une demi-journée, en part de la semaine type :
        learn      {jeu: taux d'apprentissage}   (à passer à Book.learn avec la facilité d'apprentissage du joueur et l'enseignement du staff)
        sit        {situation: taux}              (clés « sit:* » du playbook ; les situations sans clé du playbook vont dans `readiness`)
        readiness  {situation: part de semaine}   (préparation de l'équipe : no huddle, équipes spéciales, situations)
        personal   part d'un entraînement personnel de semaine type (0 à 1)
        load       charge d'usure (part de la charge d'un match)     rest : True si la demi-journée fait fondre l'usure
        video      cible de l'analyse vidéo
    """
    from Game import playbook_learning as PL
    kind, args = parse(activity)
    out = {"kind": kind, "learn": {}, "sit": {}, "readiness": {}, "personal": 0.0, "load": 0.0, "rest": False, "video": None, "drill": None}
    if kind == "workout":
        out["personal"] = 1.0 / STD_WORKOUT_SLOTS                              # deux séances de condition physique = l'entraînement personnel d'une semaine type
        out["load"] = WORKOUT_LOAD * wear_scale
    elif kind == "rest":
        out["rest"] = True
    elif kind == "situation":
        s = args[0]
        out["load"] = SESSION_LOAD * wear_scale
        if s in GAME_SITUATIONS:
            out["sit"][s] = PL.SIT_WEEK_RATE * len(GAME_SITUATIONS) / STD_SIT_SLOTS          # toutes les situations à SIT_WEEK_RATE par semaine : la masse d'une semaine sur 2 séances
        out["readiness"][s] = 1.0 / STD_SIT_SLOTS
    elif kind == "package":
        plays = package_plays(args[0], playbook)
        n = len(plays)
        if n:                                                                  # la séance a la « masse » de 5 jeux au plus, répartie sur toute la famille : large mais superficiel
            mass = min(n, MAX_PLAYS) * play_boost(min(n, MAX_PLAYS))
            rate = PL.WEEK_RATE * PLAY_SLOT_SHARE * mass / n * (DEFENSE_FOCUS if args[0] in DEFENSE_FAMILIES else 1.0)
            out["learn"] = {p: rate for p in plays}
        out["load"] = SESSION_LOAD * wear_scale
    elif kind == "plays":
        rate = PL.WEEK_RATE * PLAY_SLOT_SHARE * play_boost(len(args))
        out["learn"] = {p: rate for p in args}
        out["load"] = SESSION_LOAD * wear_scale
    elif kind == "walkthrough":
        out["rest"] = True                                                     # aux jambes, c'est du repos
        if args:
            rate = PL.WEEK_RATE * PLAY_SLOT_SHARE * play_boost(len(args)) * WALK_SHARE
            out["learn"] = {p: rate for p in args}
    elif kind == "indiv":
        out["drill"] = {"rate": PL.WEEK_RATE * PLAY_SLOT_SHARE * INDIV_SPEED, "picks": dict(a.split("=", 1) for a in args)}
        out["load"] = SESSION_LOAD * INDIV_LOAD * wear_scale
    elif kind == "video":
        out["video"] = args[0]
        if args[0] in GAME_SITUATIONS:
            out["sit"][args[0]] = PL.SIT_WEEK_RATE * len(GAME_SITUATIONS) / STD_SIT_SLOTS * 0.5      # voir la situation en vidéo aide, moins que la répéter
    return out


def week_totals(activities: List[str], playbook=None) -> Dict:
    """Somme des effets d'une semaine : apprentissage par jeu, situations, part d'entraînement personnel, charge d'usure (pour comparer au pas hebdomadaire)."""
    tot = {"learn": {}, "sit": {}, "readiness": {}, "personal": 0.0, "load": 0.0, "rest": 0, "video": []}
    for a in activities:
        e = effect(a, playbook)
        for field in ("learn", "sit", "readiness"):
            for k, v in e[field].items():
                tot[field][k] = tot[field].get(k, 0.0) + v
        tot["personal"] += e["personal"]
        tot["load"] += e["load"]
        tot["rest"] += 1 if e["rest"] else 0
        if e["video"]:
            tot["video"].append(e["video"])
    return tot


def personal_share(activities: List[str]) -> float:
    """Part d'entraînement personnel de la semaine (1 = semaine type), pour `training.week_development`."""
    return sum(1 for a in activities if a == "workout") / float(STD_WORKOUT_SLOTS)


def practice_shares(activities: List[str]) -> Dict[str, float]:
    """Parts de temps de la semaine (en %, comme les réglages 0 / 10 / 20 %) : équipes spéciales, no huddle et football de situation, selon les séances du calendrier.
    Une semaine type (1 séance ST, 1 no huddle, 2 situations) donne les parts par défaut, 10 % chacune ; plafonné à 20 %."""
    st = sum(1 for a in activities if a == "situation:special_teams")
    nh = sum(1 for a in activities if a == "situation:no_huddle")
    sit = sum(1 for a in activities if a.partition(":")[0] == "situation" and a.partition(":")[2] in GAME_SITUATIONS)
    return {"st": min(20.0, 10.0 * st / STD_ST_SLOTS), "nh": min(20.0, 10.0 * nh / STD_NH_SLOTS), "sit": min(20.0, 10.0 * sit / STD_SIT_SLOTS)}


def playbook_share(activities: List[str]) -> float:
    """Part d'entraînement du playbook de la semaine (1 = semaine type : 4 séances de jeux)."""
    return sum(1 for a in activities if a.partition(":")[0] in ("package", "plays")) / float(STD_PLAY_SLOTS)


# ------------------------------------------------------------------ usure
def wear_step(wear: float, load_unit: float, act: Dict, slots_per_day: int = 3) -> float:
    """
    Usure d'un joueur après un créneau : l'usure retombe d'un tiers de jour (DAY_RECOVERY ** (1/3)), la charge de l'activité s'ajoute (`load_unit` : charge d'un match pour
    ce joueur), le repos fait fondre un peu plus. `act` : résultat de effect().
    """
    w = wear * DAY_RECOVERY ** (1.0 / slots_per_day)
    w += load_unit * act["load"]
    if act["rest"]:
        w *= REST_KEEP
    return min(100.0, w)


# ------------------------------------------------------------------ recommandation du staff
def recommend(kind: str, days_to_game: Optional[int], days_since_game: Optional[int], avg_wear: float = 30.0, weak_situation: Optional[str] = None,
              phase: str = "season", weekday: Optional[int] = None) -> Optional[Dict[str, str]]:
    """
    Plan du staff pour un jour libre (None si le jour est fixe) : {"am", "pm", "eve"}. Semaine type (match le dimanche) :
        lundi     récupération complète (repos, repos, repos) ; mardi : congé NFL
        mercredi  matin no huddle, après-midi jeux ; soir vidéo de l'adversaire
        jeudi     situation / jeux ; soir fitness
        vendredi  situation (zone rouge) / jeux ; soir fitness
        samedi    jeux / équipes spéciales (veille : pas de fitness) ; soir vidéo de l'adversaire
    soit 4 séances de jeux, 2 de situation, 1 de no huddle, 1 d'équipes spéciales (les parts par défaut), 2 de fitness et 2 de vidéo. Un effectif très usé (usure moyenne >= 45) échange le fitness contre du repos.
    Camp : plus de jeux et de fitness ; équipes spéciales et no huddle chacune une fois par cycle.
    """
    if kind != KIND_OPEN:
        return None
    tired = avg_wear >= 45.0
    work = "rest" if tired else "workout"
    sit = weak_situation if weak_situation in SITUATIONS else "third_down"
    if phase == "camp" and not (days_to_game is not None and days_to_game <= 1):
        sits = [sit] + [x for x in ("third_down", "third_long", "red_zone", "goal_line", "short_yardage", "two_minute", "five_minute") if x != sit]        # les situations tournent (la plus faible d'abord)
        off = ((weekday or 0) // 8 * 4) % len(sits)                                                                 # un nouveau cycle de 8 jours passe aux quatre suivantes
        sits = sits[off:] + sits[:off]
        film = f"video:{sits[0]}"                                                                                   # pas d'adversaire connu : la vidéo porte sur la situation la plus faible
        cycle = [{"am": "situation:special_teams", "pm": "package:run_inside", "eve": work}, {"am": "package:pass_short", "pm": f"situation:{sits[0]}", "eve": film},
                 {"am": "situation:no_huddle", "pm": "package:pass_intermediate", "eve": work}, {"am": "package:run_outside", "pm": f"situation:{sits[1]}", "eve": "rest"},
                 {"am": "walkthrough", "pm": "package:pass_short", "eve": work}, {"am": "package:run_inside", "pm": f"situation:{sits[2]}", "eve": film},
                 {"am": "walkthrough", "pm": "package:pass_intermediate", "eve": work}, {"am": "package:run_outside", "pm": f"situation:{sits[3]}", "eve": "rest"}]
        return dict(cycle[(weekday or 0) % len(cycle)])
    if days_to_game is not None and days_to_game <= 1:                       # veille de match
        return {"am": "package:pass_short", "pm": "situation:special_teams", "eve": "video:opponent"}
    if days_since_game is not None and days_since_game <= 1:                 # lendemain de match : journée de récupération complète
        return {"am": "rest", "pm": "rest", "eve": "rest"}
    if days_to_game == 4:
        return {"am": "situation:no_huddle", "pm": "package:run_inside", "eve": "video:opponent"}
    if days_to_game == 3:
        return {"am": f"situation:{sit}", "pm": "package:pass_intermediate", "eve": work}
    if days_to_game == 2:
        return {"am": "situation:red_zone", "pm": "package:run_outside", "eve": work}
    families = ("pass_short", "run_inside", "pass_intermediate", "run_outside", "pass_deep", "protection")     # aucun match proche : une séance de jeux
    return {"am": "walkthrough", "pm": f"package:{families[(weekday or 0) % len(families)]}", "eve": work}          # par jour, qui change de famille


# ------------------------------------------------------------------ charge de la semaine et usure d'équipe (étape 4)
INTENSITY_SLOPE = 0.5                # le risque de blessure à l'entraînement suit la charge de la semaine : +10 % de charge = +5 % de risque
INTENSITY_RANGE = (0.8, 1.5)


# Récupération après un match (match de saison ou de pré-saison) : les POST_GAME_DAYS jours qui suivent, le staff met le groupe au repos. Chaque créneau de terrain ou de fitness
# que vous y mettez à la place use et expose : usure en plus (donc moins d'endurance au prochain match : voir knowledge.endurance_loss), risque de blessure à l'entraînement en hausse.
POST_GAME_DAYS = 2
RECOVERY_COST = {"situation": 1.0, "package": 1.0, "plays": 1.0, "indiv": 0.5, "workout": 2.5}      # coût d'un créneau dans la fenêtre (repos et vidéo : 0)
RECOVERY_WEAR = 0.05                 # charge d'usure (en matchs de titulaire) par unité de récupération manquée : un backfield qui s'entraîne tout le lundi : +0,2 match de charge
RECOVERY_RISK = 0.06                 # hausse du multiplicateur de blessure à l'entraînement par unité
RECOVERY_BONUS_SHARE = 0.5           # se reposer plus que le staff rapporte moitié moins qu'un manque coûte
RECOVERY_BONUS_MAX = 2.0


def recovery_cost(activities: List[str]) -> float:
    return sum(RECOVERY_COST.get(a.partition(":")[0], 0.0) for a in activities if a)


def recovery_units(acts: List[str], std: List[str]) -> float:
    """Récupération manquée (> 0) ou gagnée (< 0) dans les jours qui suivent un match, par rapport au plan du staff sur les mêmes créneaux."""
    u = recovery_cost(acts) - recovery_cost(std)
    return u if u >= 0 else max(u * RECOVERY_BONUS_SHARE, -RECOVERY_BONUS_MAX)


def load_of(activities: List[str]) -> Dict[str, float]:
    """Charge d'entraînement d'une liste de créneaux : somme des charges (effect) et nombre de repos."""
    tot = week_totals(activities)
    return {"load": float(tot["load"]), "rests": int(tot["rest"])}


def standard_week() -> List[str]:
    """Les 15 créneaux d'une semaine de match type du staff (match le dimanche, usure moyenne)."""
    acts: List[str] = []
    for to_game, since in ((6, 1), (4, 3), (3, 4), (2, 5), (1, 6)):
        plan = recommend(KIND_OPEN, to_game, since, 30.0)
        acts += [plan["am"], plan["pm"], plan["eve"]]
    return acts


def week_wear(activities: List[str], standard: Optional[Dict[str, float]] = None, recovery: Optional[tuple] = None) -> Dict[str, float]:
    """
    Ce que les créneaux de la période changent à l'usure et au risque d'entraînement par rapport au plan du staff sur les mêmes jours (qui reste neutre) :
    `load` / `rests` : écart de charge et de repos (en unités de charge d'activité, à multiplier par la charge du joueur) ; `intensity` : multiplicateur du risque de blessure à l'entraînement.
    `standard` : charge du plan du staff sur ces jours (load_of) ; à défaut, la semaine type ramenée à la durée de la période.
    """
    std = standard
    if std is None:
        base = load_of(standard_week())
        k = len(activities) / 15.0 if activities else 1.0
        std = {"load": base["load"] * k, "rests": base["rests"] * k}
    cur = load_of(activities)
    ratio = cur["load"] / std["load"] if std["load"] else 1.0
    lo, hi = INTENSITY_RANGE
    units = recovery_units(*recovery) if recovery else 0.0                       # jours qui suivent un match : le repos qu'on n'a pas pris
    return {"load": cur["load"] - std["load"] + RECOVERY_WEAR * units, "rests": round(cur["rests"] - std["rests"], 3),
            "intensity": max(lo, min(hi + (0.25 if recovery else 0.0), 1.0 + INTENSITY_SLOPE * (ratio - 1.0) + RECOVERY_RISK * units)), "ratio": ratio, "recovery_units": round(units, 3)}


# ------------------------------------------------------------------ application de l'apprentissage
def apply_learning(book, team: str, eff: Dict, teaching_off: float, teaching_def: float = 1.0, defense_plays=()) -> int:
    """Applique les gains de jeux d'une demi-journée aux joueurs de `team` (offense : jeux de `learn` ; clés « sit:* » pour toutes les unités). Retourne le nombre de joueurs touchés."""
    from FootballEngine import situations as SIT
    touched = 0
    for pid, t in book._team.items():
        if t != team or pid not in book.players.index:
            continue
        offense = pid in book._offense
        teach = teaching_off if offense else teaching_def
        f = book.factor(pid)
        if offense:
            for play, rate in eff["learn"].items():
                book.learn(pid, play, rate * f * teach)
        for s, rate in eff["sit"].items():
            book.learn(pid, SIT.key(s), rate * f * teach)
        touched += 1
    return touched
