"""
Calendrier jour par jour : couche de données et de navigation au-dessus de Game/day_plan.py (spec : Specs/spec_calendrier_jour_par_jour.md, étape 1).

    save["day_plans"]     {date ISO: {"am": activité, "pm": activité, "eve": activité}} : les choix du joueur (un jour sans choix = recommandation du staff)
    save["calendar_day"]  {"year": année, "date": date ISO}            : le jour courant
    save["day_log"]       jours déjà passés : {date, kind, am, pm, eve, source ("player" | "staff"), year}
    save["film"]          séances de vidéo sur l'adversaire à venir : {"year", "opponent", "sessions"}

Le calendrier de votre équipe vient du vrai calendrier des matchs (Games/<année>/schedule.csv) : jour de match (jeudi, dimanche ou lundi, tirage de
Game/season_calendar.game_days), mardi de congé, bye, matchs de pré-saison, cutdown. Camp et saison régulière (semaines 1 à 18) ; les playoffs et l'intersaison
gardent leur déroulé actuel.

ÉTAPE 2 : pour VOTRE équipe, les demi-journées remplacent l'entraînement hebdomadaire. Chaque jour joué (Next, Skip to, ou rattrapé automatiquement par la semaine simulée avec la
recommandation du staff) ajoute ses activités à `save["day_training"]["pending"]` ; elles sont appliquées au playbook (jeux, situations) par Game/playbook_learning.apply_day_activities
et comptées pour l'entraînement personnel (séances « workout ») dans Game/training.week_development. Les équipes IA gardent le pas hebdomadaire. Pas de double comptage : tant que
le calendrier pilote la semaine, `_train` et `_train_situations` sautent votre équipe. Hors calendrier (playoffs, sauvegarde sans calendrier), le pas hebdomadaire reste en vigueur.
ÉTAPE 3 : trois créneaux par jour. Le matin et l'après-midi sont sur le terrain (repos, situation, package, jeux) ; le soir est la vidéo, le fitness (salle de sport) ou le repos. Les séances
« situation:no_huddle » et « situation:special_teams » règlent, pour votre équipe, la part de temps ST et no huddle (et la part du football de situation, par les quatre situations) :
Game/training.st_share / nh_share / sit_share lisent les séances du calendrier tant qu'il pilote la semaine (une semaine type donne les parts par défaut, 10 %). Les séances « video:opponent »
sont comptées pour l'adversaire à venir (`save["film"]`).
Reste hors du calendrier (étape 4) : l'usure.
Next ne franchit jamais un jour de match non joué : les matchs restent joués par le flux de la semaine.
"""
import datetime as dt
import os
from typing import Dict, List, Optional

from Game import day_plan as DP, season_calendar as CAL
from Game.core import write_save

PHASE_CAMP, PHASE_PRESEASON, PHASE_SEASON = "camp", "preseason", "season"
KIND_BYE = "bye"
GAME_REGULAR, GAME_PRESEASON, GAME_PLAYOFF = "regular", "preseason", "playoff"
PLAYOFF_OFFSETS = {"wildcard": 1, "divisional": 2, "conference": 3, "super_bowl": 5}      # semaines après la dernière semaine de saison régulière (le Super Bowl : deux semaines après les finales de conférence)
SKIP_EVENTS = ("next_game", "end_camp", "cutdown", "week1")
LOG_MAX = 400                                  # jours gardés dans le journal


# ----------------------------------------------------------------------------- dates
def _iso(day) -> str:
    return day.isoformat()


def _date(text) -> dt.date:
    try:
        return dt.date.fromisoformat(str(text))
    except (TypeError, ValueError):
        raise ValueError("Unknown date.")


def _shift(save) -> int:
    return int(save.get("season_start_shift", 0) or 0)


def week_thursday(save, week: int) -> dt.date:
    """Jeudi de la semaine `week` de la saison régulière (semaine 1 : jeudi du match d'ouverture)."""
    return CAL.week1(int(save["year"]), _shift(save)) + dt.timedelta(weeks=int(week) - 1)


def _team_schedule(save):
    """Matchs de votre équipe en saison régulière : liste de {week, opponent, at_home, game_id}."""
    from Game import gameweek
    sched = gameweek._sched(save["year"])
    if sched is None:
        return []
    mine = sched[(sched["Home"] == save["team"]) | (sched["Away"] == save["team"])]
    return [{"week": int(r["Week"]), "game_id": int(r["GameId"]), "opponent": r["Away"] if r["Home"] == save["team"] else r["Home"],
             "at_home": bool(r["Home"] == save["team"])} for _, r in mine.iterrows()]


def _all_games_by_week(save):
    from Game import gameweek
    sched = gameweek._sched(save["year"])
    out: Dict[int, list] = {}
    if sched is not None:
        for _, r in sched.iterrows():
            out.setdefault(int(r["Week"]), []).append((r["Home"], r["Away"]))
    return out


def regular_weeks(save) -> int:
    from Game import gameweek
    sched = gameweek._sched(save["year"])
    return int(sched["Week"].max()) if sched is not None and len(sched) else 0


def week_number(save, game) -> int:
    """Numéro de semaine d'un match à venir. En playoffs, `game["week"]` est le nom de la ronde : on rend la même semaine que celle où ses résultats sont comptés."""
    week = (game or {}).get("week")
    if isinstance(week, str) and not week.isdigit():
        import Games.play_season as ps
        key = next((k for k, label, _ in ps.PLAYOFF_ROUNDS if label == week), None)
        return regular_weeks(save) + PLAYOFF_OFFSETS[key] if key else 0
    return int(week or 0)


def week_text(save, week) -> str:
    """« week 5 », ou « the divisional round » pour une semaine de playoffs."""
    names = {"wildcard": "the wild card round", "divisional": "the divisional round", "conference": "the conference final", "super_bowl": "the Super Bowl"}
    left = int(week) - regular_weeks(save)
    return next((names[k] for k, n in PLAYOFF_OFFSETS.items() if n == left), f"week {int(week)}") if left > 0 else f"week {int(week)}"


def build_games(save, team_games: Optional[List[Dict]] = None, league_games: Optional[Dict[int, list]] = None) -> Dict[dt.date, Dict]:
    """
    Jours de match de votre équipe : {date: {type, label, week, opponent, at_home, played}}. Pré-saison : un match par semaine de pré-saison (opposition inconnue
    avant le tirage : `opponent` vide) ; saison régulière : calendrier réel, jour tiré par `season_calendar.game_days` (jeudi, dimanche, lundi).
    `team_games` / `league_games` : injection pour les tests.
    """
    year, shift = int(save["year"]), _shift(save)
    out: Dict[dt.date, Dict] = {}
    w1 = CAL.week1(year, shift)
    pre_done = int((save.get("preseason") or {}).get("step", 0) or 0) if save.get("phase") == "preseason" else 99
    for k, off in enumerate(CAL.PRESEASON_OFFSETS, start=1):
        d = w1 + dt.timedelta(days=off)
        out[d] = {"type": GAME_PRESEASON, "label": f"Preseason game {k}", "week": None, "opponent": "", "at_home": None, "played": pre_done > k}
    team_games = _team_schedule(save) if team_games is None else team_games
    league_games = _all_games_by_week(save) if league_games is None else league_games
    done_week = int(save.get("week", 0) or 0) if save.get("phase") != "preseason" else 0
    for g in team_games:
        wk = g["week"]
        code = CAL.game_days(year, wk, league_games.get(wk, [])).get(save["team"], CAL.SUNDAY)
        d = week_thursday(save, wk) + dt.timedelta(days=code - CAL.THURSDAY)
        out[d] = {"type": GAME_REGULAR, "label": f"Week {wk}", "week": wk, "opponent": g["opponent"], "at_home": g["at_home"], "played": done_week >= wk}
    for r in playoff_run(save):                                           # playoffs : un match par ronde le dimanche (Super Bowl compris)
        if not r["bye"]:
            out[week_thursday(save, r["week"]) + dt.timedelta(days=CAL.SUNDAY - CAL.THURSDAY)] = {
                "type": GAME_PLAYOFF, "label": r["label"], "week": r["week"], "opponent": r["opponent"], "at_home": r["at_home"], "played": r["played"]}
    return out


def playoff_run(save) -> List[Dict]:
    """
    Parcours de votre équipe en playoffs d'après les fichiers de résultats : une entrée par ronde connue {key, label, week (numéro de semaine après la saison régulière), bye, played, won,
    opponent, at_home}. S'arrête à l'élimination ; la ronde suivante n'est connue qu'une fois la précédente jouée. [] : saison régulière en cours, équipe non qualifiée.
    """
    import os
    if not save.get("regular_done") or not save.get("team"):
        return []
    import pandas as pd
    import Games.play_season as ps
    year, team = int(save["year"]), save["team"]
    base = f"Games/{year}"
    seeding = f"{base}/playoffs_seeding.csv"
    if not os.path.exists(seeding) or team not in set(pd.read_csv(seeding)["Team"]):
        return []
    last = regular_weeks(save) or 18
    out: List[Dict] = []
    for key, label, result in ps.PLAYOFF_ROUNDS:
        entry = {"key": key, "label": label, "week": last + PLAYOFF_OFFSETS[key], "bye": False, "played": False, "won": None, "opponent": "", "at_home": None}
        path = f"{base}/{result}.csv"
        if os.path.exists(path):
            res = pd.read_csv(path)
            mine = res[(res["Home"] == team) | (res["Away"] == team)]
            if mine.empty:
                if key == "wildcard":                                      # tête de série : repos au premier tour
                    out.append({**entry, "bye": True, "played": True})
                    continue
                break                                                      # éliminé avant
            r = mine.iloc[0]
            home = r["Home"] == team
            pf, pa = (r["Home_Score"], r["Away_Score"]) if home else (r["Away_Score"], r["Home_Score"])
            out.append({**entry, "played": True, "won": bool(pf > pa), "opponent": r["Away"] if home else r["Home"], "at_home": bool(home)})
            if pf <= pa:
                break
        else:
            nxt = ps.next_playoff_round(year)
            mine = [(h, a) for h, a, _ in (nxt[2] if nxt else []) if team in (h, a)]
            if mine:
                h, a = mine[0]
                out.append({**entry, "opponent": a if h == team else h, "at_home": h == team})
            elif key == "wildcard":
                out.append({**entry, "bye": True})
            break
    return out


def bye_weeks(save, team_games: Optional[List[Dict]] = None) -> List[int]:
    team_games = _team_schedule(save) if team_games is None else team_games
    last = regular_weeks(save) or max((g["week"] for g in team_games), default=0)
    played = {g["week"] for g in team_games}
    return [w for w in range(1, last + 1) if w not in played] + [r["week"] for r in playoff_run(save) if r["bye"]]


def bounds(save):
    """(premier jour, dernier jour) du calendrier jour par jour : ouverture du camp à la fin de la semaine 18 (le lundi suivant le dernier match)."""
    year = int(save["year"])
    last_week = regular_weeks(save) or 18
    run = playoff_run(save)
    if run:                                                               # playoffs : jusqu'au lendemain de la dernière ronde connue (jouée, repos ou à jouer)
        last_week = max(last_week, run[-1]["week"])
    return CAL.camp_open(year), week_thursday(save, last_week) + dt.timedelta(days=5)


def phase_of(save, day: dt.date) -> str:
    w1 = CAL.week1(int(save["year"]), _shift(save))
    first_pre = w1 + dt.timedelta(days=CAL.PRESEASON_OFFSETS[0])
    if day < first_pre:
        return PHASE_CAMP
    return PHASE_PRESEASON if day < w1 else PHASE_SEASON


def cutdown_day(save) -> dt.date:
    return CAL.week1(int(save["year"]), _shift(save)) + dt.timedelta(days=CAL.CUTDOWN_OFFSET)


def _bye_days(save, byes: List[int]) -> set:
    days = set()
    for w in byes:
        days.update(week_thursday(save, w) + dt.timedelta(days=i) for i in range(7))
    return days


def kind_of(save, day: dt.date, games: Dict[dt.date, Dict], byes: Optional[List[int]] = None) -> str:
    """Nature du jour : match, mardi de congé, cutdown, bye (semaine sans match : jours libres, repos recommandé) ou jour libre."""
    k = DP.day_kind(day, {d: g["label"] for d, g in games.items()}, cutdown=cutdown_day(save))
    if k == DP.KIND_OPEN and byes and day in _bye_days(save, byes):
        return KIND_BYE
    return k


# ----------------------------------------------------------------------------- jour courant
def clamp_days(value, default=14, lo=1, hi=60) -> int:
    """Nombre de jours demandé à la vue du calendrier : un entier entre `lo` et `hi` (une valeur absurde ou illisible ne bloque pas le serveur)."""
    try:
        return max(lo, min(hi, int(value)))
    except (TypeError, ValueError):
        return default


def current_day(save, games: Optional[Dict[dt.date, Dict]] = None) -> dt.date:
    """Jour courant : celui du save, sinon déduit de l'avancement du jeu (camp joué, pré-saison jouée, semaines jouées)."""
    cd = save.get("calendar_day")
    if cd and cd.get("year") == save.get("year"):
        return _date(cd["date"])
    year = int(save["year"])
    if save.get("phase") == "preseason":
        st = save.get("preseason") or {}
        step, camp = int(st.get("step", 0) or 0), int(st.get("camp_week", 0) or 0)
        w1 = CAL.week1(year, _shift(save))
        first_pre = w1 + dt.timedelta(days=CAL.PRESEASON_OFFSETS[0])
        if step >= 2:                                                  # step = étapes jouées : 1 = camps finis, k + 1 = le match k est joué
            return w1 + dt.timedelta(days=CAL.PRESEASON_OFFSETS[min(step - 1, len(CAL.PRESEASON_OFFSETS)) - 1] + 1)
        if step == 1:
            return first_pre
        return CAL.camp_start(year, _shift(save), camp)
    if save.get("phase") == "season":
        done = int(save.get("week", 0) or 0)
        if done <= 0:
            return CAL.week1(year, _shift(save))
        return min(week_thursday(save, done) + dt.timedelta(days=CAL.SUNDAY - CAL.THURSDAY + 1), bounds(save)[1])
    return bounds(save)[1]


def _set_day(save, day: dt.date):
    save["calendar_day"] = {"year": save["year"], "date": _iso(day)}


# ----------------------------------------------------------------------------- plan du jour
def _avg_wear(save) -> float:
    try:
        import pandas as pd
        from Game.core import load_status
        st = load_status()
        rt = pd.read_csv("Rosters/contracts.csv", usecols=["Team", "Player"])
        ids = set(rt.loc[rt["Team"] == int(save["team_index"]), "Player"])
        if ids and "wear" in st.columns:
            sub = st[st["player_id"].isin(ids)]
            return float(sub["wear"].fillna(0.0).mean()) if len(sub) else 30.0
    except Exception:  # noqa: BLE001 - l'usure moyenne n'est qu'un indice pour la recommandation
        pass
    return 30.0


def _distance(day: dt.date, games: Dict[dt.date, Dict], after: bool) -> Optional[int]:
    days = [(g - day).days for g in games if (g - day).days >= 0] if not after else [(day - g).days for g in games if (day - g).days > 0]
    return min(days) if days else None


_SESSION_ORDER = {"run_inside": 0, "pass_intermediate": 1, "run_outside": 2, "pass_short": 3, "pass_deep": 4, "protection": 5}
_WEEK_PLAYS = {}


def _week_plays(save):
    """Jeux que le staff fait travailler cette semaine : la feuille de match et le focus, à défaut la base de l'attaque (playbook_learning.user_week_plays)."""
    from FootballEngine import adapter
    from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS
    from Game import playbook_learning as PL
    stamp = lambda p: os.path.getmtime(p) if os.path.exists(p) else 0      # noqa: E731
    key = (os.getcwd(), save.get("team"), save.get("year"), stamp(PL.BASE_PATH), str((save.get("gameplan") or {}).get("offense")), str(adapter.load_call_sheet(save["year"], save["team"]) if save.get("team") and save.get("year") else None))
    if _WEEK_PLAYS.get("key") != key:
        from FootballEngine import knowledge
        plays = PL.user_week_plays(save)
        if not PL.sheet_plays(save):                              # feuille vide : un focus ne doit pas faire oublier la base offense
            plays = PL.load_base().get(save.get("team"), []) + plays
        plays = list(dict.fromkeys(knowledge.concept_key(p) for p in plays if p in RUN_PLAYS or p in PASS_CONCEPTS))
        runs, passes = [p for p in plays if p in RUN_PLAYS], [p for p in plays if p not in RUN_PLAYS]
        spread = lambda group: [((i + 0.5) / len(group), p) for i, p in enumerate(group)]      # noqa: E731
        _WEEK_PLAYS.update(key=key, plays=[p for _, p in sorted(spread(runs) + spread(passes), key=lambda x: x[0])])     # chaque séance mêle courses et passes
    return _WEEK_PLAYS["plays"]


def _real_session(save, act, day: Optional[dt.date] = None):
    """
    Une séance de jeux du staff porte sur l'attaque que l'équipe joue vraiment, cinq jeux à la fois, et la semaine en fait le tour. Sans ça, il répétait des familles entières de jeux
    dont la plupart ne sont pas dans la base : l'équipe finissait dernière de la ligue en maîtrise de son playbook. Les équipes IA travaillent leur base chaque semaine (playbook_learning._train).
    """
    kind, _, family = (act or "").partition(":")
    walk = act == "walkthrough"                                   # le matin, au pas : les jeux de la séance du jour
    if not walk and (kind != "package" or family not in _SESSION_ORDER):
        return act
    from FootballEngine import knowledge
    plays = list(dict.fromkeys(knowledge.concept_key(p) for p in _week_plays(save)))     # droite et gauche : un seul concept, une seule place dans la séance
    if len(plays) < 2:
        return act
    turn = day.toordinal() if day else _SESSION_ORDER.get(family, 0)                            # une séance de jeux par jour : le lendemain, les jeux suivants
    start = turn * DP.MAX_PLAYS % len(plays)
    return ("walkthrough:" if walk else "plays:") + ",".join(dict.fromkeys((plays + plays)[start:start + min(DP.MAX_PLAYS, len(plays))]))


def recommended(save, day: dt.date, games, byes=None, avg_wear: Optional[float] = None) -> Optional[Dict[str, str]]:
    """Recommandation du staff pour ce jour (None si le jour est fixé par la NFL) ; les séances de jeux portent sur votre attaque."""
    rec = _recommended(save, day, games, byes, avg_wear)
    return None if rec is None else {k: _real_session(save, v, day) for k, v in rec.items()}


def _recommended(save, day: dt.date, games, byes=None, avg_wear: Optional[float] = None) -> Optional[Dict[str, str]]:
    """Recommandation du staff pour ce jour (None si le jour est fixé par la NFL : match, mardi de congé, cutdown)."""
    kind = kind_of(save, day, games, byes)
    if kind in (DP.KIND_GAME, DP.KIND_OFF, DP.KIND_CUTDOWN):
        return None
    phase = phase_of(save, day)
    to_game = _distance(day, games, after=False)
    since = _distance(day, games, after=True)
    if kind == KIND_BYE:                                              # semaine de bye : pas de match à préparer, on récupère et on garde le jeu en tête
        wear = 30.0 if avg_wear is None else avg_wear
        return {"am": "walkthrough", "pm": "package:pass_short", "eve": "rest" if wear >= 45.0 else "workout"}
    wear = _avg_wear(save) if avg_wear is None else avg_wear
    return DP.recommend(DP.KIND_OPEN, to_game, since, avg_wear=wear, phase="camp" if phase == PHASE_CAMP else "season", weekday=(day - CAL.camp_open(day.year)).days)


def plan_for(save, day: dt.date, games, byes=None, avg_wear: Optional[float] = None) -> Dict:
    """Plan appliqué à un jour : le choix du joueur s'il existe, sinon la recommandation du staff."""
    kind = kind_of(save, day, games, byes)
    chosen = (save.get("day_plans") or {}).get(_iso(day))
    if kind in (DP.KIND_GAME, DP.KIND_OFF, DP.KIND_CUTDOWN):
        return {"kind": kind, "am": None, "pm": None, "eve": None, "source": "nfl"}
    rec = recommended(save, day, games, byes, avg_wear)
    if chosen:
        return {"kind": kind, "am": chosen["am"], "pm": chosen["pm"], "eve": chosen.get("eve") or rec["eve"], "source": "player", "recommended": rec}
    return {"kind": kind, "am": rec["am"], "pm": rec["pm"], "eve": rec["eve"], "source": "staff", "recommended": rec}


def set_plan(save, date, am: str, pm: str, eve: Optional[str] = None, games=None, byes=None):
    """Le joueur choisit les trois créneaux d'un jour libre à venir (jamais un jour déjà passé, jamais un jour fixé par la NFL). Sans `eve`, le soir reste celui du staff."""
    role = role_of(save)
    if role is None:
        raise ValueError("The AI coach manages practices.")
    day = _date(date)
    first, last = bounds(save)
    if not first <= day <= last:
        raise ValueError("This day is outside the calendar.")
    if day < current_day(save):
        raise ValueError("This day is already played.")
    games = build_games(save) if games is None else games
    byes = bye_weeks(save) if byes is None else byes
    kind = kind_of(save, day, games, byes)
    to_game = _distance(day, games, after=False)
    if eve is None and kind in (DP.KIND_OPEN, KIND_BYE):
        eve = recommended(save, day, games, byes)["eve"]
    if role != "coach" and kind in (DP.KIND_OPEN, KIND_BYE):               # coordinateur : le head coach décide des créneaux ; vous réglez seulement le focus de votre unité
        rec = recommended(save, day, games, byes)
        am, pm, eve = (_coordinator_slot(role, rec[s], c) for s, c in (("am", am), ("pm", pm), ("eve", eve)))
    try:
        plan = DP.validate_day(DP.KIND_OPEN if kind in (DP.KIND_OPEN, KIND_BYE) else kind, am, pm, eve, days_to_game=to_game)
    except DP.PlanError as e:
        raise ValueError(str(e))
    save.setdefault("day_plans", {})[_iso(day)] = {"am": plan["am"], "pm": plan["pm"], "eve": plan["eve"]}
    write_save(save)
    return {"date": _iso(day), **plan}


def clear_plan(save, date):
    """Efface votre choix pour ce jour : le staff reprend la main."""
    (save.get("day_plans") or {}).pop(_iso(_date(date)), None)
    write_save(save)
    return {"date": _iso(_date(date)), "cleared": True}


# ----------------------------------------------------------------------------- navigation
def _blocking_game(day, games) -> Optional[Dict]:
    g = games.get(day)
    return g if g and not g["played"] else None


def _advance_one(save, games, byes, force: bool = False) -> Dict:
    """Passe le jour courant : l'enregistre dans le journal, met ses activités en attente d'application et avance d'un jour. Un jour de match non joué bloque
    (le match se joue dans le flux de la semaine) sauf `force` (rattrapage de la semaine simulée : le match vient d'être joué)."""
    day = current_day(save, games)
    if day >= bounds(save)[1]:
        raise ValueError("The day by day calendar ends with week 18.")
    camp = None if force else camp_stop(save, day)
    if camp:
        raise ValueError(f"{camp}: finish this week on the Preseason page before moving on.")
    g = None if force else _blocking_game(day, games)
    if g:
        raise ValueError(f"{g['label']}: play the game before moving on.")
    plan = plan_for(save, day, games, byes)
    role = role_of(save)
    st = save.setdefault("day_training", {})
    if not st.get("driving"):
        st["closed_shares"] = None                                 # nouveau cycle : les parts du cycle précédent ne comptent plus
    st["driving"] = True                                           # le calendrier pilote l'entraînement de cette période : le pas hebdomadaire saute votre équipe
    if plan["am"]:
        st.setdefault("pending", []).extend([plan["am"], plan["pm"], plan["eve"]])
        rec = plan.get("recommended") or plan
        st.setdefault("std_acts", []).extend([rec["am"], rec["pm"], rec["eve"]])      # ce que le staff aurait mis les mêmes jours : la référence neutre de l'usure
        _count_film(save, day, games, [plan["am"], plan["pm"], plan["eve"]])
        if role == "dc" and plan.get("recommended"):                  # coordinateur défensif : l'attaque fait en parallèle la séance prévue par le head coach (apprentissage seulement)
            rec_ = plan["recommended"]
            st.setdefault("pending_learn", []).extend([rec_[s] for s in ("am", "pm") if rec_[s] != plan[s] and unit_slot(rec_[s], "dc")])
        since = _distance(day, games, after=True)
        if since is not None and since <= DP.POST_GAME_DAYS:        # les jours qui suivent un match (de saison ou de pré-saison) : la récupération se compte à part
            st.setdefault("rec_acts", []).extend([plan["am"], plan["pm"], plan["eve"]])
            st.setdefault("rec_std", []).extend([rec["am"], rec["pm"], rec["eve"]])
    log = save.setdefault("day_log", [])
    log.append({"year": save["year"], "date": _iso(day), "kind": plan["kind"], "am": plan["am"], "pm": plan["pm"], "eve": plan["eve"], "source": plan["source"]})
    del log[:-LOG_MAX]
    save.get("day_plans", {}).pop(_iso(day), None)
    _set_day(save, day + dt.timedelta(days=1))
    return {"date": _iso(day), **{k: plan[k] for k in ("kind", "am", "pm", "eve", "source")}}


def _count_film(save, day: dt.date, games, acts: List[str]):
    """Une séance de vidéo sur l'adversaire compte pour le prochain match connu (pré-saison : adversaire inconnu avant le tirage, rien n'est compté)."""
    n = sum(1 for a in acts if a == "video:opponent")
    if not n:
        return
    nxt = sorted(d for d, g in games.items() if d >= day and not g["played"] and g.get("opponent"))
    if not nxt:
        return
    opp = games[nxt[0]]["opponent"]
    film = save.get("film") or {}
    if film.get("year") != save.get("year") or film.get("opponent") != opp:
        film = {"year": save.get("year"), "opponent": opp, "sessions": 0}
    film["sessions"] = int(film["sessions"]) + n
    save["film"] = film
    try:
        from Game import week_days
        week_days.refresh_film(save)                                          # le bonus de focus suit les séances
    except (KeyError, ValueError, TypeError, OSError):
        pass


def next_day(save, games=None, byes=None):
    """Bouton Next : joue le jour courant avec son plan (le vôtre ou celui du staff) puis passe au lendemain."""
    games = build_games(save) if games is None else games
    byes = bye_weeks(save) if byes is None else byes
    played = _advance_one(save, games, byes)
    flush(save)
    write_save(save)
    return {"played": played, "calendar": view(save, games, byes)}


def target_date(save, target: str, games) -> dt.date:
    """Date d'un événement de `Skip to…` : prochain match, fin du camp, cutdown, semaine 1 ; ou une date ISO."""
    today = current_day(save, games)
    if target == "next_game":
        later = sorted(d for d, g in games.items() if d >= today and not g["played"])
        if not later:
            raise ValueError("No more games in the calendar.")
        return later[0]
    if target == "end_camp":
        return CAL.week1(int(save["year"]), _shift(save)) + dt.timedelta(days=CAL.PRESEASON_OFFSETS[0])
    if target == "cutdown":
        return cutdown_day(save)
    if target == "week1":
        return CAL.week1(int(save["year"]), _shift(save))
    return _date(target)


def skip_to(save, target: str, games=None, byes=None):
    """Skip to… : joue chaque jour jusqu'à la date visée avec la recommandation du staff (ou votre plan s'il existe). S'arrête avant un jour de match non joué."""
    games = build_games(save) if games is None else games
    byes = bye_weeks(save) if byes is None else byes
    goal = target_date(save, target, games)
    if goal <= current_day(save, games):
        raise ValueError("This date is not ahead of today.")
    if goal > bounds(save)[1]:
        raise ValueError("This date is outside the calendar.")
    played, stopped = [], None
    while current_day(save, games) < goal:
        stopped = camp_stop(save, current_day(save, games))
        if stopped:
            break
        g = _blocking_game(current_day(save, games), games)
        if g:
            stopped = g["label"]
            break
        played.append(_advance_one(save, games, byes))
    flush(save)
    write_save(save)
    return {"played": played, "days": len(played), "stopped_at_game": stopped, "calendar": view(save, games, byes)}


# ----------------------------------------------------------------------------- vue
def _locks(save, plan) -> Dict[str, bool]:
    """Créneaux que vous ne réglez pas : tous ceux d'un jour fixé par la NFL ; en tant que coordinateur, tout ce qui n'est pas une séance de votre unité (le head coach décide)."""
    role = role_of(save)
    rec = plan.get("recommended") or plan
    if role in ("oc", "dc"):
        return {s: not (plan["kind"] in (DP.KIND_OPEN, KIND_BYE) and unit_slot(rec.get(s), role) and s != "eve") for s in DP.SLOTS}
    return {s: plan["kind"] not in (DP.KIND_OPEN, KIND_BYE) for s in DP.SLOTS}


def _day_view(save, day: dt.date, games, byes, today: dt.date, avg_wear) -> Dict:
    plan = plan_for(save, day, games, byes, avg_wear)
    g = games.get(day)
    return {"locked": _locks(save, plan), "date": _iso(day), "weekday": day.strftime("%a"), "phase": phase_of(save, day), "camp_week": camp_week_of(save, day), "kind": plan["kind"], "status": "past" if day < today else "today" if day == today else "future",
            "am": plan["am"], "pm": plan["pm"], "eve": plan["eve"], "source": plan["source"], "recommended": plan.get("recommended"),
            "recovery_window": plan["kind"] != DP.KIND_GAME and (_distance(day, games, after=True) or 99) <= DP.POST_GAME_DAYS,
            "game": ({k: g[k] for k in ("type", "label", "week", "opponent", "at_home", "played")} if g else None)}


def _label(act: str) -> str:
    return (act.partition(":")[2] if ":" in act else act).replace("_", " ").title()


def options(role: Optional[str] = "coach") -> Dict[str, List[Dict[str, str]]]:
    """Choix proposés par l'onglet Calendrier : terrain (matin, après-midi) et soir. Les jeux précis (`plays:a,b`) restent possibles par l'API."""
    from Game.playbook_learning import FOCUS_PLAYS
    field = [{"id": "rest", "label": "Rest", "group": "Rest"}]
    field += [{"id": "walkthrough", "label": "Walkthrough", "group": "Light"}, {"id": "indiv", "label": "Individual drills (auto)", "group": "Light"}]
    field += [{"id": f"situation:{s}", "label": _label(s), "group": "Situations"} for s in DP.SITUATIONS]
    field += [{"id": f"package:{f}", "label": _label(f), "group": "Play packages"} for f in FOCUS_PLAYS]
    field += [{"id": f"package:{f}", "label": DP.FAMILY_LABEL[f], "group": "Defense packages"} for f in DP.DEFENSE_FAMILIES]
    evening = [{"id": "workout", "label": "Fitness (gym)", "group": "Evening"}, {"id": "video:opponent", "label": "Film: next opponent", "group": "Evening"}]
    evening += [{"id": f"video:{s}", "label": f"Film: {_label(s)}", "group": "Evening"} for s in DP.SITUATIONS if s not in ("no_huddle", "special_teams")]
    evening += [{"id": "rest", "label": "Rest", "group": "Evening"}]
    if role in ("oc", "dc"):                                          # coordinateur : seulement les focus de son unité (le reste est décidé par le head coach)
        field = [o for o in field if o["id"] != "rest" and o["id"] != "situation:special_teams" and _unit_choice_ok(o["id"], role)]
        evening = []
    return {"field": field, "evening": evening}


def _pickable_plays(save) -> List[Dict]:
    """Jeux qu'on peut mettre dans une séance « plays » : playbook du coordinateur, base offense et play calling sheet (la base d'abord)."""
    from FootballEngine import knowledge, roster
    from Game import playbook_learning as PL
    team = save.get("team")
    if not team or role_of(save) == "dc" or not _can_plan(save):
        return []
    key = knowledge.concept_key
    base = {key(p) for p in PL.load_base().get(team, [])}
    sheet = {key(p) for p in PL.sheet_plays(save)}
    book_of = {key(p) for p in PL.offense_playbook((roster.coach_table().get(team) or {}).get("OC"))}
    players = PL.offense_players()
    mine = list(players.loc[players["team"] == team, "player_id"])
    book = PL.Book(players)
    out = [{"id": p, "label": PL.concept_label(p), "base": p in base, "sheet": p in sheet,
            "mastery": round(sum(book.effective(i, p) for i in mine) / max(1, len(mine)))} for p in PL.OFF_PLAYS if key(p) == p and p in base | sheet | book_of]
    return sorted(out, key=lambda x: (not x["base"], not x["sheet"], x["label"]))


def _safe_plays(save):
    from Game import memories
    return memories.safe(_pickable_plays, save) or []          # le calendrier s'ouvre même sans la liste


def _safe_skills(save):
    from Game import memories
    return memories.safe(_drill_positions, save) or []


_DRILL_POSITIONS = ("QB", "RB", "FB", "WR", "TE", "OL", "DL", "LB", "CB", "S")


def _drill_positions(save) -> List[Dict]:
    """Par poste de votre unité : les techniques qu'il peut travailler seul (maîtrise moyenne) et celle que le staff choisirait (auto)."""
    from FootballEngine import assignments, knowledge
    from Game import playbook_learning as PL
    team, role = save.get("team"), role_of(save)
    if not team or not _can_plan(save):
        return []
    players = PL.all_players()
    mine = players[players["team"] == team]
    book = PL.Book(players)
    sheet = PL.sheet_plays(save)
    out = []
    for pos in _DRILL_POSITIONS:
        ids = list(mine.loc[mine["position"] == pos, "player_id"])
        if not ids or role != "coach" and (pos in knowledge.OFFENSE_POSITIONS) != (role == "oc"):
            continue
        skills = [{"id": k, "label": assignments.label(k), "mastery": round(sum(book.get(i, k) for i in ids) / len(ids))} for k in assignments.all_skills(pos)]
        if skills:
            out.append({"pos": pos, "players": len(ids), "auto": PL.auto_drill(team, book, pos, ids, sheet), "skills": sorted(skills, key=lambda x: (x["mastery"], x["label"]))})
    return out


def view(save, games=None, byes=None, days: int = 14):
    """Vue de l'onglet Calendrier : le jour courant et les `days` jours suivants (plan, recommandation du staff, nature du jour), le journal récent, les dates clés."""
    games = build_games(save) if games is None else games
    byes = bye_weeks(save) if byes is None else byes
    today = current_day(save, games)
    first, last = bounds(save)
    wear = _avg_wear(save)
    shown = [_day_view(save, today + dt.timedelta(days=i), games, byes, today, wear) for i in range(days) if today + dt.timedelta(days=i) <= last]
    year = int(save["year"])
    return {"date": _iso(today), "first": _iso(first), "last": _iso(last), "phase": phase_of(save, today), "days": shown, "camp_stop": camp_stop(save, today),
            "key_dates": {"camp_open": _iso(CAL.camp_open(year)), "end_camp": _iso(target_date(save, "end_camp", games)), "cutdown": _iso(cutdown_day(save)),
                          "week1": _iso(CAL.week1(year, _shift(save)))},
            "bye_weeks": byes, "log": [e for e in (save.get("day_log") or []) if e.get("year") == save.get("year")][-14:],
            "can_plan": _can_plan(save), "role": role_of(save), "applies_effects": True, "available": True, "options": options(role_of(save)), "slots": list(DP.SLOTS), "plays": _safe_plays(save), "max_plays": DP.MAX_PLAYS, "drills": _safe_skills(save), "film": save.get("film") if (save.get("film") or {}).get("year") == save.get("year") else None, "pending": len((save.get("day_training") or {}).get("pending") or [])}


def _can_plan(save) -> bool:
    return role_of(save) is not None


def role_of(save) -> Optional[str]:
    """Qui règle les entraînements : « coach » (head coach : tous les créneaux), « oc » / « dc » (mode Carrière, coordinateur : le focus de son unité quand le head coach la fait travailler),
    None (l'IA). Sans apprentissage du playbook, les séances n'ont plus rien à arbitrer : le staff règle les journées."""
    from Game import modes, versions
    if not versions.feature_on(save, "playbook_learning"):
        return None
    if modes.controls_coach(save):
        from Game import delegation
        return None if delegation.is_delegated(save, "offense_plan") and delegation.is_delegated(save, "defense_plan") else "coach"      # les deux plans confiés : le staff règle les journées
    if modes.mode_of(save) == "career" and not save.get("unemployed"):
        from Game import oc_career
        side = oc_career.side_of(save)
        if modes.can_plan(save, side):
            return "oc" if side == "offense" else "dc"
    return None


def unit_slot(act: Optional[str], role: str) -> bool:
    """Ce créneau du head coach est-il une séance de votre unité (le coordinateur en règle le focus) ? Repos, équipes spéciales, fitness et vidéo : décidés par le head coach."""
    if not act or role not in ("oc", "dc"):
        return False
    kind, args = DP.parse(act)
    if kind in ("package", "plays", "indiv"):
        return True
    if kind == "walkthrough":
        return role == "oc"
    return kind == "situation" and args[0] != "special_teams" and (args[0] != "no_huddle" or role == "oc")      # le no huddle est l'attaque


def _unit_choice_ok(act: str, role: str) -> bool:
    kind, args = DP.parse(act)
    if kind == "indiv":
        from FootballEngine import knowledge
        return all((a.split("=")[0] in knowledge.OFFENSE_POSITIONS) == (role == "oc") for a in args)
    if kind in ("plays", "walkthrough"):
        from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS
        return role == "oc" and all(p in RUN_PLAYS or p in PASS_CONCEPTS for p in args)
    if kind == "package":
        return (args[0] in DP.DEFENSE_FAMILIES) == (role == "dc")
    if kind == "situation":
        return args[0] in DP.GAME_SITUATIONS or (args[0] == "no_huddle" and role == "oc")
    return False


def _coordinator_slot(role: str, rec_act: str, chosen: Optional[str]) -> str:
    """Créneau d'un coordinateur : celui du head coach s'il se repose, s'il fait des équipes spéciales (ou fitness / vidéo) ; sinon votre choix de focus, de votre unité seulement."""
    if not unit_slot(rec_act, role) or not chosen or chosen == rec_act:
        return rec_act
    if not _unit_choice_ok(chosen, role):
        raise ValueError(f"As {'offensive' if role == 'oc' else 'defensive'} coordinator you set the focus of your own unit.")
    return chosen


# ----------------------------------------------------------------------------- application des jours joués (étape 2)
def flush(save) -> int:
    """Applique au playbook de votre équipe les activités des jours déjà joués (Next, Skip to) puis les garde pour l'entraînement personnel de la semaine. Retourne le nombre d'activités."""
    st = save.get("day_training") or {}
    acts = list(st.get("pending") or [])
    if not acts:
        return 0
    from Game import playbook_learning as PL
    PL.flush_day_training(save, acts, learn_only=list(st.get("pending_learn") or []))
    return len(acts)


def settle(save, until: dt.date, start: Optional[dt.date] = None) -> int:
    """
    Rattrape, avec le plan du joueur ou la recommandation du staff, tous les jours de `start` (le jour courant par défaut) jusqu'à `until` (exclu) : la semaine simulée
    pour votre équipe, quand le joueur n'a pas passé les jours lui-même. Les activités sont mises en attente (voir `flush`). Retourne le nombre de jours joués (0 : le
    calendrier ne pilote pas cette période et le pas hebdomadaire reste en vigueur).
    """
    try:
        games, byes = build_games(save), bye_weeks(save)
        if not regular_weeks(save):
            return 0
        if start is not None and (save.get("calendar_day") or {}).get("year") != save.get("year"):
            _set_day(save, start)                                   # sauvegarde sans calendrier : on part du jour que le jeu indique
    except (KeyError, ValueError, TypeError):
        return 0
    n = 0
    while current_day(save, games) < min(until, bounds(save)[1]):
        _advance_one(save, games, byes, force=True)
        n += 1
    return n


def week_target(save, week: int) -> Optional[dt.date]:
    """Fin (exclue) de la période d'entraînement de la semaine `week` : le lendemain du match de votre équipe (ou du dimanche d'un bye). None hors saison régulière."""
    last = regular_weeks(save) or 0
    if int(week) > last:                                                  # playoffs : seulement les rondes de votre équipe (jouée, ou repos du premier tour)
        run = {r["week"]: r for r in playoff_run(save)}
        if int(week) not in run:
            return None
        return week_thursday(save, week) + dt.timedelta(days=4 if run[int(week)]["bye"] else CAL.SUNDAY - CAL.THURSDAY + 1)
    if not 1 <= int(week) <= last:
        return None
    for d, g in build_games(save).items():
        if g["type"] == GAME_REGULAR and g["week"] == int(week):
            return d + dt.timedelta(days=1)
    return week_thursday(save, week) + dt.timedelta(days=4)


def week_start(save, week: int) -> dt.date:
    """Premier jour de la période de la semaine `week` : le lendemain du match précédent (ou le jour du match d'ouverture de la semaine 1 pour la première semaine)."""
    games = build_games(save)
    prev = [d for d, g in games.items() if g["type"] in (GAME_REGULAR, GAME_PLAYOFF) and g["week"] is not None and g["week"] < int(week)]
    if prev:
        return max(prev) + dt.timedelta(days=1)
    return preseason_target(save, len(CAL.PRESEASON_OFFSETS))


def camp_target(save, camp_week: int) -> dt.date:
    """Fin (exclue) de la semaine de camp numéro `camp_week` (0 = la première) : le premier jour de la suivante, ou du premier match de pré-saison."""
    return CAL.camp_start(int(save["year"]), _shift(save), int(camp_week) + 1)


def camp_week_of(save, day: dt.date) -> Optional[int]:
    """Numéro (1, 2...) de la semaine de camp de ce jour, le même que sur l'écran de la pré-saison ; None hors du camp."""
    if phase_of(save, day) != PHASE_CAMP:
        return None
    year, shift = int(save["year"]), _shift(save)
    return max([1] + [i + 1 for i in range(CAL.camp_weeks(year, shift)) if CAL.camp_start(year, shift, i) <= day])


def camp_stop(save, day: dt.date) -> Optional[str]:
    """Le calendrier est au bout de la semaine de camp en cours, que la ligue n'a pas encore jouée : son nom (on la joue sur l'écran de la pré-saison avant d'aller plus loin)."""
    st = save.get("preseason") or {}
    if save.get("phase") != "preseason" or int(st.get("step", 0) or 0) >= 1 or st.get("year", save.get("year")) != save.get("year"):
        return None
    done = int(st.get("camp_week", 0) or 0)
    return f"Training camp — week {done + 1}" if day >= camp_target(save, done) else None


def preseason_target(save, game_number: int) -> dt.date:
    """Fin (exclue) de la période d'un match de pré-saison : le lendemain du match."""
    return CAL.week1(int(save["year"]), _shift(save)) + dt.timedelta(days=CAL.PRESEASON_OFFSETS[int(game_number) - 1] + 1)


def close_cycle(save):
    """Fin d'un cycle d'entraînement (semaine de camp, de pré-saison ou de saison) : le calendrier ne pilote plus jusqu'au prochain rattrapage."""
    st = save.get("day_training")
    if st:
        if st.get("driving"):
            st["closed_shares"] = DP.practice_shares(st.get("acts_week") or [])      # st_week / sit_week tournent juste après : ils lisent les parts de ce cycle
        st["driving"] = False
        st["acts_week"] = []
        st["pending"] = []
        st["pending_learn"] = []
        st["std_acts"] = []
        st["rec_acts"] = []
        st["rec_std"] = []


def driving(save) -> bool:
    return bool((save.get("day_training") or {}).get("driving"))


def week_wear(save, week: int) -> Optional[Dict[str, float]]:
    """
    Usure et risque d'entraînement de votre équipe pour la semaine `week` d'après les créneaux du calendrier (voir day_plan.week_wear), les jours restants jusqu'au match étant rattrapés avec le
    plan du joueur ou du staff. None : le calendrier ne pilote pas cette semaine (playoffs, pas de calendrier) ; l'usure suit alors le pas hebdomadaire.
    """
    target = week_target(save, week)
    if target is None or not save.get("team"):
        return None
    settle(save, target, week_start(save, week))
    st = save.get("day_training") or {}
    if not st.get("driving"):
        return None
    return DP.week_wear(list(st.get("acts_week") or []) + list(st.get("pending") or []), DP.load_of(list(st.get("std_acts") or [])), _recovery(st))


def _recovery(st):
    """(créneaux joués, créneaux du staff) des jours qui suivent le match précédent, ou None s'il n'y en a pas."""
    return (list(st.get("rec_acts") or []), list(st.get("rec_std") or [])) if st.get("rec_acts") else None


def preseason_wear(save, game_number: int) -> Optional[Dict[str, float]]:
    """Comme `week_wear` pour la période d'un match de pré-saison (le lendemain du match inclus) : charge, repos et récupération manquée de vos créneaux."""
    target = preseason_target(save, game_number)
    if not save.get("team"):
        return None
    settle(save, target)
    st = save.get("day_training") or {}
    if not st.get("driving"):
        return None
    return DP.week_wear(list(st.get("acts_week") or []) + list(st.get("pending") or []), DP.load_of(list(st.get("std_acts") or [])), _recovery(st))


def staff_with_wear(save, staff, dw: Optional[Dict[str, float]]):
    """Profils du staff où votre équipe porte l'usure et le risque d'entraînement du calendrier (`dw` de week_wear) ; `staff` inchangé sans calendrier."""
    if not dw or not save.get("team"):
        return staff
    staff = dict(staff or {})
    mine = dict(staff.get(save["team"]) or {"recovery": 1.0, "oc": 0.0, "dc": 0.0, "scheme_oc": "Custom", "scheme_dc": "Custom"})
    mine["training_intensity"] = float(mine.get("training_intensity", 1.0) or 1.0) * dw["intensity"]
    mine["day_wear"] = {"load": dw["load"], "rests": dw["rests"]}
    staff[save["team"]] = mine
    return staff


def camp_wear(save, camp_week: int) -> Optional[Dict[str, float]]:
    """Comme `week_wear` pour une semaine de camp : la charge des créneaux comparée à une semaine de camp du staff."""
    target = camp_target(save, camp_week)
    if target is None or not save.get("team"):
        return None
    settle(save, target)
    st = save.get("day_training") or {}
    if not st.get("driving"):
        return None
    return DP.week_wear(list(st.get("acts_week") or []) + list(st.get("pending") or []), DP.load_of(list(st.get("std_acts") or [])), _recovery(st))


def week_shares(save) -> Optional[Dict[str, float]]:
    """Parts de temps (%, ST / no huddle / situation) de votre équipe d'après les séances du calendrier : le cycle en cours, sinon celui qui vient de se terminer. None : le pas hebdomadaire."""
    st = save.get("day_training") or {}
    if st.get("driving"):
        return DP.practice_shares(list(st.get("acts_week") or []) + list(st.get("pending") or []))
    return st.get("closed_shares")
