"""
Semaine de jeu jour par jour (saison régulière et playoffs) :
  Lundi     coaches meeting : revue du match, scouting, focus stratégiques et play calling sheet
  Mercredi  entraînement : un focus en attaque et un en défense
  Jeudi     entraînement : idem
  Vendredi  entraînement : idem
  Samedi    revue de la semaine, conférence de presse, réunion d'équipe (Game/saturday.py)
  Dimanche  match
Les focus choisis s'accumulent (voir FootballEngine/gameplan.week_focus) ; chaque jour d'entraînement chargé augmente un peu le risque
de blessure à l'entraînement de votre équipe. L'état (save["week_days"]) est lié au match à venir : il repart de lundi à chaque semaine.
"""
from FootballEngine import adapter, callsheet, gameplan, season_tendencies
from Game import day_calendar, gameweek, modes
from Game.core import write_save

DAYS = ("mon", "wed", "thu", "fri", "sat", "sun")
LABELS = {"mon": "Monday", "wed": "Wednesday", "thu": "Thursday", "fri": "Friday", "sat": "Saturday", "sun": "Sunday"}
ROLES = {"mon": "Coaches meeting", "wed": "Practice", "thu": "Practice", "fri": "Practice", "sat": "Recap, press & team meeting", "sun": "Game"}
TRAINING_RISK_PER_DAY = 0.15       # sur le risque de blessure à l'entraînement, par jour avec un focus


def _state(save, game):
    st = save.get("week_days")
    if not st or st.get("game_id") != game["game_id"] or st.get("year") != save["year"]:
        day, rest = _calendar(save, game)
        st = {"year": save["year"], "game_id": game["game_id"], "day": "mon", "training": {}, "game_day": int(day), "off": _off_days(day, rest), "rest": rest}
        save["week_days"] = st
    return st


def _ensure_monday(save, game, st):
    """Le focus du lundi (coaches meeting) est celui du plan enregistré : on le fixe avant tout recalcul du plan, sinon il serait écrasé par un plan vide."""
    if "monday" not in st:
        plan = save.get("gameplan") or {}
        same = plan.get("game_id") == game["game_id"]
        st["monday"] = {"offense": list(plan.get("offense", [])) if same else [], "defense": list(plan.get("defense", [])) if same else []}


# semaine courte ou match un autre jour que le dimanche : les noms des étapes suivent le vrai calendrier (Game/prime_time.py)
SHORT_LABELS = {3: {"mon": "Monday", "wed": "Tuesday", "thu": "Tuesday", "fri": "Tuesday", "sat": "Wednesday", "sun": "Thursday"},
                5: {"mon": "Monday", "wed": "Wednesday", "thu": "Thursday", "fri": "Thursday", "sat": "Friday", "sun": "Saturday"},
                7: {"mon": "Tuesday", "wed": "Thursday", "thu": "Friday", "fri": "Saturday", "sat": "Sunday", "sun": "Monday"}}


def _calendar(save, game):
    """(jour du match, jours depuis le match précédent) de votre prochain match de saison régulière ; dimanche et 7 sinon."""
    from Game import season_calendar as CAL
    try:
        sched, week = gameweek._sched(save["year"]), int(game["week"])
        week_games = [(h, a) for w, h, a in zip(sched["Week"], sched["Home"], sched["Away"]) if int(w) == week]
        return CAL.game_days(save["year"], week, week_games)[save["team"]], CAL.rest_days_for_week(save["year"], week, sched)[save["team"]]
    except (TypeError, ValueError, KeyError, OSError):
        return CAL.SUNDAY, 7.0


def _off_days(day, rest):
    """Séances qui sautent : deux avant un match du jeudi (ou quatre à cinq jours de repos), une avant un samedi ou après un lundi."""
    return ["thu", "fri"] if rest <= 5 or day == 3 and rest < 10 else ["fri"] if rest < 7 or day == 5 else []


def _open_days(st):
    return [d for d in gameplan.TRAINING_DAYS if d not in (st.get("off") or [])]


def _dropped_day(st):
    """Le jour d'entraînement pris par le team building (None sans team building)."""
    return _open_days(st)[-1] if st.get("team_building") else None


def _training_list(st):
    days = [d for d in _open_days(st) if d != _dropped_day(st)]      # le team building prend la dernière séance
    return [st["training"].get(d, {}) for d in days]


def set_team_building(save, on):
    """Décision d'entraînement : une séance de team building cette semaine (moral et cohésion en hausse, mais le dernier entraînement saute)."""
    if not modes.controls_coach(save):
        raise ValueError("The AI coach manages practices.")
    game = gameweek.upcoming_game(save)
    if not game:
        raise ValueError("No games this week.")
    st = _state(save, game)
    if DAYS.index(st["day"]) > DAYS.index(_open_days(st)[-1]):
        raise ValueError("Too late: the last practice of the week has passed.")
    _ensure_monday(save, game, st)
    st["team_building"] = bool(on)
    _write_plan(save, game, st)
    write_save(save)
    return {"team_building": st["team_building"]}


def on_focus_set(save, game, offense, defense, double=None):
    """Le focus du coaches meeting vient d'être (re)défini : on le garde et on y ajoute les entraînements déjà faits. `double` : {"rushers": [...], "receivers": [...]} joueurs adverses à doubler (None = inchangé)."""
    st = _state(save, game)
    st["monday"] = {"offense": list(offense), "defense": list(defense)}
    if double is not None:
        st["double"] = {"rushers": list(double.get("rushers") or []), "receivers": list(double.get("receivers") or [])}
    _write_plan(save, game, st)


def _write_plan(save, game, st):
    """Recalcule et enregistre le plan du match : focus du lundi + entraînements accumulés."""
    m_off, m_def = st.get("monday", {}).get("offense", []), st.get("monday", {}).get("defense", [])
    film = _film(save, game)
    off, dfn, weights = gameplan.week_focus(m_off, m_def, _training_list(st), film)
    dbl = st.get("double") or {}
    adapter.save_user_plan(save["year"], game["game_id"], save["team"], off, dfn, weights if (st["training"] or film) else None,
                           double_rushers=dbl.get("rushers", ()), double_receivers=dbl.get("receivers", ()))
    save["gameplan"] = {"game_id": game["game_id"], "offense": list(off), "defense": list(dfn), "weights": weights}


def training_intensity(save):
    """Multiplicateur du risque de blessure à l'entraînement pour votre équipe (1,0 sans entraînement chargé)."""
    st = save.get("week_days") or {}
    days = sum(1 for k, d in st.get("training", {}).items() if k != _dropped_day(st) and (d.get("offense") or d.get("defense")))      # une séance remplacée par le team building ne charge personne
    from Game import saturday
    return (1.0 + TRAINING_RISK_PER_DAY * days) * saturday.rest_factor(save)


def view(save):
    if save.get("phase") != "season":
        return {"available": False, "reason": "The game week occurs during the season."}
    game = gameweek.upcoming_game(save)
    if not game:
        return {"available": True, "game": None, "bye": True, "days": [], "playoffs": bool(save.get("regular_done")), "playoff_bye": gameweek.playoff_bye(save)}
    st = _state(save, game)
    cur = DAYS.index(st["day"])
    names = {**LABELS, **SHORT_LABELS.get(st.get("game_day"), {})}
    days = [{"id": d, "label": names[d], "role": ROLES[d], "state": "done" if i < cur else "current" if i == cur else "todo",
             "choice": None if d == _dropped_day(st) else st["training"].get(d), "team_building": d == _dropped_day(st)} for i, d in enumerate(DAYS) if d not in (st.get("off") or [])]
    opts = {"offense": [{"id": k, "label": v} for k, v in gameplan.OFFENSE_FOCUS.items()],
            "defense": [{"id": k, "label": v} for k, v in gameplan.DEFENSE_FOCUS.items()]}
    off, dfn, weights = gameplan.week_focus(st.get("monday", {}).get("offense", []), st.get("monday", {}).get("defense", []), _training_list(st), _film(save, game))
    return {"available": True, "game": game, "bye": False, "playoffs": bool(save.get("regular_done")), "playoff_bye": False, "day": st["day"], "days": days, "options": opts, "can_coach": modes.runs_week(save), "can_plan": {"offense": modes.can_plan(save, "offense"), "defense": modes.can_plan(save, "defense")},
            "accumulated": {"offense": [{"id": f, "label": gameplan.OFFENSE_FOCUS[f], "weight": weights[f]} for f in off],
                            "defense": [{"id": f, "label": gameplan.DEFENSE_FOCUS[f], "weight": weights[f]} for f in dfn]},
            "short": len(st.get("off") or []), "rest": st.get("rest", 7), "team_building": bool(st.get("team_building")), "max_weight": gameplan.MAX_WEIGHT, "injury_risk": round(training_intensity(save), 2),
            "sheet_ready": bool(adapter.load_call_sheet(save["year"], save["team"])), "film": _film(save, game)}


def refresh_film(save):
    """Une séance de vidéo vient d'être comptée : le plan du match reprend le bonus, si le focus du lundi est déjà choisi."""
    if save.get("phase") != "season":
        return
    game = gameweek.upcoming_game(save)
    st = save.get("week_days")
    if game and st and st.get("game_id") == game["game_id"] and st.get("year") == save["year"] and st.get("monday"):
        _write_plan(save, game, st)


def _film(save, game):
    """Séances de vidéo sur l'adversaire du match à venir (créneau du soir du calendrier jour par jour) : 0 sans séance."""
    film = save.get("film") or {}
    return int(film.get("sessions", 0)) if film.get("year") == save.get("year") and film.get("opponent") == game.get("opponent") else 0


def set_training(save, day, offense, defense):
    """Choisit les focus d'un jour d'entraînement (aucun = jour léger). Possible tant que la journée n'est pas passée."""
    if not (modes.can_plan(save, "offense") or modes.can_plan(save, "defense")):
        raise ValueError("The AI coach manages practices.")
    if not modes.can_plan(save, "offense"):
        offense = None
    if not modes.can_plan(save, "defense"):
        defense = None                                  # mode Carrière : vous ne dirigez que l'attaque, la défense s'entraîne sans focus particulier
    game = gameweek.upcoming_game(save)
    if not game:
        raise ValueError("No games this week.")
    if day not in gameplan.TRAINING_DAYS:
        raise ValueError("No practice that day.")
    st = _state(save, game)
    if day in (st.get("off") or []):
        raise ValueError("Short week: there is no practice that day.")
    if day == _dropped_day(st):
        raise ValueError("That practice is replaced by the team building session.")
    if DAYS.index(day) < DAYS.index(st["day"]):
        raise ValueError("This day has passed.")
    if offense and offense not in gameplan.OFFENSE_FOCUS:
        raise ValueError(f"Unknown offensive focus : {offense}")
    if defense and defense not in gameplan.DEFENSE_FOCUS:
        raise ValueError(f"Unknown defensive focus : {defense}")
    st["training"][day] = {"offense": offense or None, "defense": defense or None}
    _write_plan(save, game, st)
    write_save(save)
    return view(save)


def advance(save):
    """Passe au jour suivant (jusqu'au dimanche). Le lundi garde le plan enregistré au coaches meeting."""
    game = gameweek.upcoming_game(save)
    if not game:
        raise ValueError("No games this week.")
    st = _state(save, game)
    if st["day"] == "mon":
        _ensure_monday(save, game, st)
    left = [d for d in DAYS[DAYS.index(st["day"]) + 1:] if d not in (st.get("off") or [])]
    if left:
        st["day"] = left[0]
    write_save(save)
    return view(save)


def skip_to_game(save):
    game = gameweek.upcoming_game(save)
    if not game:
        raise ValueError("No games this week.")
    while _state(save, game)["day"] != "sun":
        advance(save)
    return view(save)


# ----------------------------------------------------------------------------- play calling sheet
def _sheet_game(save):
    """Adversaire pour lequel le coordinateur écrit la feuille. En présaison il y en a un dès le camp, avant le premier match."""
    if save.get("phase") == "preseason":
        from Game import preseason
        return preseason.sheet_game(save)
    return gameweek.upcoming_game(save)


def sheet_view(save):
    """Les deux feuilles (attaque et défense) ; `can` : les côtés que vous dirigez."""
    from Game import live_match, play_designer
    play_designer.convert_plays(save)                                # les anciens « plays » deviennent procédure + concept + tags
    auto_sheets(save)
    year, team = save["year"], save["team"]
    options = live_match.options(team)                              # inscrit aussi vos fronts, pressions et couvertures
    mine = callsheet.def_register(team)
    defense = {k: [x for x in (callsheet.def_refresh(e, mine) for e in entries) if x] for k, entries in (adapter.load_call_sheet(year, team, "defense") or {}).items()}
    return {"options": options, "situations": [{"id": k, "label": v} for k, v in callsheet.SITUATIONS.items()], "max": callsheet.MAX, "default": callsheet.DEFAULT,
            "sheet": adapter.load_call_sheet(year, team), "defense": defense, "auto": save.get("sheet_auto") or {}, "can": {side: modes.runs_side(save, side) for side in ("offense", "defense")}}


def _may_write(save, side):
    if side not in ("offense", "defense"):
        raise ValueError("Unknown side of the ball.")
    if not modes.runs_week(save):
        raise ValueError("The AI coach manages the play calling sheet.")
    if not modes.runs_side(save, side):
        raise ValueError(f"Your staff calls the {side}: this sheet is theirs.")


def _sheet_stamp(save, side, game):
    return {"game": f"{save['year']}-{game['game_id']}", "plan": str((save.get("gameplan") or {}).get(side))}


def auto_sheets(save):
    """
    Cases « chaque semaine » cochées : le coordinateur réécrit la feuille au premier passage de la semaine (écran ou coup d'envoi),
    et à nouveau si le plan de match a changé depuis, tant que vous n'avez pas retouché la feuille.
    """
    wanted = [side for side, on in (save.get("sheet_auto") or {}).items() if on and modes.runs_week(save) and modes.runs_side(save, side)]
    game = _sheet_game(save) if wanted else None
    if not game:
        return
    for side in wanted:
        done, now = (save.get("sheet_auto_done") or {}).get(side) or {}, _sheet_stamp(save, side, game)
        if done.get("game") == now["game"] and (done.get("edited") or done.get("plan") == now["plan"]):
            continue
        _write_sheet(save, game, None, side, replace=True)
        save.setdefault("sheet_auto_done", {})[side] = now
        write_save(save)


def set_sheet_auto(save, on, side="offense"):
    _may_write(save, side)
    save.setdefault("sheet_auto", {})[side] = bool(on)
    (save.get("sheet_auto_done") or {}).pop(side, None)                  # on coche : écrite tout de suite
    write_save(save)
    return sheet_view(save)


def _keep_edits(save, side):
    done = (save.get("sheet_auto_done") or {}).get(side)
    if done:
        done["edited"] = True
        write_save(save)


def set_sheet(save, sheet, side="offense"):
    _may_write(save, side)
    _keep_edits(save, side)
    adapter.save_call_sheet(save["year"], save["team"], sheet, side)
    return sheet_view(save)


def fill_sheet(save, only=None, side="offense", replace=False):
    """
    Le coordinateur complète la feuille (ou la seule case `only`) pour le prochain adversaire, jusqu'à ce qu'il faut pour tenir un match (callsheet.DEFAULT).
    Vos jeux ne bougent pas : il ajoute seulement des appels que la case n'a pas encore. `replace` : il réécrit la case, vos jeux compris.
    """
    _may_write(save, side)
    game = _sheet_game(save)
    if not game:
        raise ValueError("No game to prepare this week.")
    _keep_edits(save, side)
    _write_sheet(save, game, only, side, replace)
    return sheet_view(save)


def _write_sheet(save, game, only, side, replace):
    from FootballEngine import roster, suggest
    from FootballEngine.game import Game
    sheet = dict(adapter.load_call_sheet(save["year"], save["team"], side))
    home, away = roster.load_team(game["home"]), roster.load_team(game["away"])
    staff = suggest.sheet(Game(home, away, seed=day_calendar.week_number(save, game), plans=adapter.build_plans(home, away, save["year"], game["game_id"]),       # votre plan de match de la semaine
                               history=season_tendencies.load(save["year"])), save["team"], side=side)                                                            # et ce qu'on sait de l'adversaire
    for key, entries in staff.items():
        if only not in (None, key):
            continue
        mine = [] if replace else list(sheet.get(key) or [])
        for e in entries:
            if len(mine) < callsheet.DEFAULT[side][key] and all(callsheet.ident(e, side) != callsheet.ident(x, side) for x in mine):
                mine.append(e)
        sheet[key] = mine
    adapter.save_call_sheet(save["year"], save["team"], sheet, side)
