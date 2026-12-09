"""
Semaine de jeu jour par jour (saison régulière et playoffs) :
  Lundi     coaches meeting : revue du match, scouting, focus stratégiques et play calling sheet
  Mercredi  entraînement : un focus en attaque et un en défense
  Jeudi     entraînement : idem
  Vendredi  entraînement : idem
  Dimanche  match
Les focus choisis s'accumulent (voir FootballEngine/gameplan.week_focus) ; chaque jour d'entraînement chargé augmente un peu le risque
de blessure à l'entraînement de votre équipe. L'état (save["week_days"]) est lié au match à venir : il repart de lundi à chaque semaine.
"""
from FootballEngine import adapter, callsheet, gameplan
from Game import gameweek, modes
from Game.core import write_save

DAYS = ("mon", "wed", "thu", "fri", "sun")
LABELS = {"mon": "Lundi", "wed": "Mercredi", "thu": "Jeudi", "fri": "Vendredi", "sun": "Dimanche"}
ROLES = {"mon": "Coaches meeting", "wed": "Entraînement", "thu": "Entraînement", "fri": "Entraînement", "sun": "Match"}
TRAINING_RISK_PER_DAY = 0.15       # sur le risque de blessure à l'entraînement, par jour avec un focus


def _state(save, game):
    st = save.get("week_days")
    if not st or st.get("game_id") != game["game_id"] or st.get("year") != save["year"]:
        st = {"year": save["year"], "game_id": game["game_id"], "day": "mon", "training": {}}
        save["week_days"] = st
    return st


def _training_list(st):
    days = [d for d in gameplan.TRAINING_DAYS if not (st.get("team_building") and d == gameplan.TRAINING_DAYS[-1])]      # le team building prend la dernière séance
    return [st["training"].get(d, {}) for d in days]


def set_team_building(save, on):
    """Décision d'entraînement : une séance de team building cette semaine (moral et cohésion en hausse, mais le dernier entraînement saute)."""
    if not modes.controls_coach(save):
        raise ValueError("Le coach IA gère les entraînements.")
    game = gameweek.upcoming_game(save)
    if not game:
        raise ValueError("Pas de match cette semaine.")
    st = _state(save, game)
    st["team_building"] = bool(on)
    _write_plan(save, game, st)
    write_save(save)
    return {"team_building": st["team_building"]}


def on_focus_set(save, game, offense, defense):
    """Le focus du coaches meeting vient d'être (re)défini : on le garde et on y ajoute les entraînements déjà faits."""
    st = _state(save, game)
    st["monday"] = {"offense": list(offense), "defense": list(defense)}
    _write_plan(save, game, st)


def _write_plan(save, game, st):
    """Recalcule et enregistre le plan du match : focus du lundi + entraînements accumulés."""
    m_off, m_def = st.get("monday", {}).get("offense", []), st.get("monday", {}).get("defense", [])
    off, dfn, weights = gameplan.week_focus(m_off, m_def, _training_list(st))
    adapter.save_user_plan(save["year"], game["game_id"], save["team"], off, dfn, weights if st["training"] else None)
    save["gameplan"] = {"game_id": game["game_id"], "offense": list(off), "defense": list(dfn), "weights": weights}


def training_intensity(save):
    """Multiplicateur du risque de blessure à l'entraînement pour votre équipe (1,0 sans entraînement chargé)."""
    st = save.get("week_days") or {}
    days = sum(1 for d in st.get("training", {}).values() if d.get("offense") or d.get("defense"))
    return 1.0 + TRAINING_RISK_PER_DAY * days


def view(save):
    if save.get("phase") != "season":
        return {"available": False, "reason": "La semaine de jeu a lieu pendant la saison."}
    game = gameweek.upcoming_game(save)
    if not game:
        return {"available": True, "game": None, "bye": True, "days": []}
    st = _state(save, game)
    cur = DAYS.index(st["day"])
    days = [{"id": d, "label": LABELS[d], "role": ROLES[d], "state": "done" if i < cur else "current" if i == cur else "todo",
             "choice": st["training"].get(d)} for i, d in enumerate(DAYS)]
    opts = {"offense": [{"id": k, "label": v} for k, v in gameplan.OFFENSE_FOCUS.items()],
            "defense": [{"id": k, "label": v} for k, v in gameplan.DEFENSE_FOCUS.items()]}
    off, dfn, weights = gameplan.week_focus(st.get("monday", {}).get("offense", []), st.get("monday", {}).get("defense", []), _training_list(st))
    return {"available": True, "game": game, "bye": False, "day": st["day"], "days": days, "options": opts, "can_coach": modes.runs_week(save), "can_plan": {"offense": modes.can_plan(save, "offense"), "defense": modes.can_plan(save, "defense")},
            "accumulated": {"offense": [{"id": f, "label": gameplan.OFFENSE_FOCUS[f], "weight": weights[f]} for f in off],
                            "defense": [{"id": f, "label": gameplan.DEFENSE_FOCUS[f], "weight": weights[f]} for f in dfn]},
            "team_building": bool(st.get("team_building")), "max_weight": gameplan.MAX_WEIGHT, "injury_risk": round(training_intensity(save), 2),
            "sheet_ready": bool(adapter.load_call_sheet(save["year"], save["team"]))}


def set_training(save, day, offense, defense):
    """Choisit les focus d'un jour d'entraînement (aucun = jour léger). Possible tant que la journée n'est pas passée."""
    if not (modes.can_plan(save, "offense") or modes.can_plan(save, "defense")):
        raise ValueError("Le coach IA gère les entraînements.")
    if not modes.can_plan(save, "offense"):
        offense = None
    if not modes.can_plan(save, "defense"):
        defense = None                                  # mode Carrière : vous ne dirigez que l'attaque, la défense s'entraîne sans focus particulier
    game = gameweek.upcoming_game(save)
    if not game:
        raise ValueError("Pas de match cette semaine.")
    if day not in gameplan.TRAINING_DAYS:
        raise ValueError("Pas d'entraînement ce jour-là.")
    st = _state(save, game)
    if DAYS.index(day) < DAYS.index(st["day"]):
        raise ValueError("Cette journée est passée.")
    if offense and offense not in gameplan.OFFENSE_FOCUS:
        raise ValueError(f"Focus offensif inconnu : {offense}")
    if defense and defense not in gameplan.DEFENSE_FOCUS:
        raise ValueError(f"Focus défensif inconnu : {defense}")
    st["training"][day] = {"offense": offense or None, "defense": defense or None}
    _write_plan(save, game, st)
    write_save(save)
    return view(save)


def advance(save):
    """Passe au jour suivant (jusqu'au dimanche). Le lundi garde le plan enregistré au coaches meeting."""
    game = gameweek.upcoming_game(save)
    if not game:
        raise ValueError("Pas de match cette semaine.")
    st = _state(save, game)
    if st["day"] == "mon" and "monday" not in st:
        plan = save.get("gameplan") or {}
        same = plan.get("game_id") == game["game_id"]
        st["monday"] = {"offense": plan.get("offense", []) if same else [], "defense": plan.get("defense", []) if same else []}
    i = DAYS.index(st["day"])
    if i + 1 < len(DAYS):
        st["day"] = DAYS[i + 1]
    write_save(save)
    return view(save)


def skip_to_game(save):
    game = gameweek.upcoming_game(save)
    if not game:
        raise ValueError("Pas de match cette semaine.")
    while _state(save, game)["day"] != "sun":
        advance(save)
    return view(save)


# ----------------------------------------------------------------------------- play calling sheet
def sheet_view(save):
    from Game import live_match
    return {"options": live_match.options(), "situations": [{"id": k, "label": v} for k, v in callsheet.SITUATIONS.items()], "max": callsheet.MAX_PER_SITUATION,
            "sheet": adapter.load_call_sheet(save["year"], save["team"])}


def set_sheet(save, sheet):
    if not modes.runs_week(save):
        raise ValueError("Le coach IA gère la play calling sheet.")
    adapter.save_call_sheet(save["year"], save["team"], sheet)
    return sheet_view(save)
