"""
« Simuler jusqu'à... » à toute étape du jeu (intersaison comprise), pas seulement pendant la saison régulière.

Chaque cible est un jalon de la partie, dans l'ordre : re-signatures, chaque étape du calendrier d'intersaison (Senior Bowl, free agency, Combine...), la draft,
l'avant-saison, le début de saison, fin de saison régulière, fin des playoffs, intersaison suivante ; en saison, les cibles de season.until_options en plus.
Entre l'étape actuelle et la cible, l'équipe est tenue par son GM IA (marché des coachs, re-signatures, free agency, draft, mise en règle de l'effectif),
comme en mode Coach (lifecycle.auto_offseason) : vous ne décidez rien entre les deux.
"""
from Game import offseason_calendar as CAL
from Game.core import load_save

OFFSEASON = ("coach_hiring", "resign", "free_agency", "draft")
AFTER_DRAFT = ("preseason", "season", "season_done")
STEP_IDS = [s[0] for s in CAL.STEPS if s[0] not in ("resign", "draft")]            # événements de scouting et semaines de free agency, dans l'ordre


def _step_label(sid):
    return next(s[1] for s in CAL.STEPS if s[0] == sid)


def targets(save):
    """Jalons à venir : [{id, label}] dans l'ordre. [] avant le début d'une partie ou après un licenciement."""
    phase = save.get("phase")
    if phase in (None, "setup") or save.get("fired") or not save.get("team"):
        return []
    out = []
    if phase == "coach_hiring":
        out.append({"id": "resign", "label": "Re-signings (after the coach market)"})
    if phase in ("coach_hiring", "resign", "free_agency"):
        cur = CAL.current_index(save) if phase == "free_agency" else -1
        for sid in STEP_IDS:
            idx = next(i for i, s in enumerate(CAL.STEPS) if s[0] == sid)
            if idx > cur:
                out.append({"id": f"step:{sid}", "label": f"Before: {_step_label(sid)}"})
    if phase in OFFSEASON and phase != "draft":
        out.append({"id": "draft", "label": "Draft (before the first pick)"})
    if phase in OFFSEASON:
        out.append({"id": "preseason", "label": "Preseason (after the draft)"})
    if phase in OFFSEASON or phase == "preseason":
        from Game import versions
        if save.get("rookie_minicamp") != save.get("year") and versions.feature_on(save, "playbook_learning"):
            out.append({"id": "minicamp", "label": "Rookie minicamp"})
        if not _camp_done(save):
            out.append({"id": "camp", "label": "Training camp (rookie minicamp included)"})
    if phase in OFFSEASON or phase == "preseason":
        out.append({"id": "season", "label": "Start of the season (week 1)"})
    if phase in OFFSEASON or phase == "preseason":
        out.append({"id": "regular", "label": "End of regular season"})
    if phase == "season":
        from Game import season
        out += [{"id": f"until:{o['id']}", "label": o["label"]} for o in season.until_options(save)]
    if phase in OFFSEASON or phase in ("preseason", "season"):
        out.append({"id": "playoffs", "label": "End of the playoffs"})
    out.append({"id": "next_year", "label": "Next offseason (new year)"})
    return out


def _camp_done(save):
    st = save.get("training_camp") or {}
    return st.get("year") == save.get("year") and bool(st.get("done"))


def reached(save, target, start_year=None):
    """Le jalon est-il atteint dans l'état `save` ?"""
    phase = save.get("phase")
    past_resign = phase not in (None, "setup", "coach_hiring")
    if target == "resign":
        return past_resign
    if target.startswith("step:"):
        sid = target.split(":", 1)[1]
        idx = next(i for i, s in enumerate(CAL.STEPS) if s[0] == sid)
        if phase in ("draft",) + AFTER_DRAFT:
            return True
        return phase == "free_agency" and CAL.current_index(save) >= idx
    if target == "draft":
        return phase in ("draft",) + AFTER_DRAFT
    if target == "preseason":
        return phase in AFTER_DRAFT
    if target == "minicamp":
        return phase in ("season", "season_done") or (phase == "preseason" and save.get("rookie_minicamp") == save.get("year"))
    if target == "camp":
        from Game import preseason
        return phase in ("season", "season_done") or (phase == "preseason" and _camp_done(save) and preseason.step(save) >= 1)
    if target == "season":
        return phase in ("season", "season_done")
    if target == "regular":
        return phase == "season_done" or (phase == "season" and bool(save.get("regular_done")))
    if target == "playoffs":
        return phase == "season_done"
    if target == "next_year":
        return start_year is not None and int(save.get("year", 0)) > int(start_year)
    raise ValueError("Unknown target.")


def _advance(save, progress, target=None):
    """Une étape par défaut (le GM IA décide à votre place) depuis la phase actuelle."""
    from Game import coach_hiring, draft_api, lifecycle, offseason, season, udfa
    phase = save["phase"]
    if phase == "coach_hiring":
        progress("AI GM: coach market...")
        coach_hiring.auto_market(save)
    elif phase == "resign":
        progress("AI GM: re-signings...")
        offseason.finish_resign(save)
    elif phase == "free_agency":
        cur = CAL.current_index(save)
        if cur is not None and CAL.STEPS[cur][2] in ("predraft", "fa_week"):
            progress(f"Schedule: {CAL.play_current(save)}")
        else:
            progress("AI GM: end of free agency...")
            offseason.finish_free_agency(save)
            draft_api.prepare_draft(save, progress)
    elif phase == "draft":
        progress("AI GM: draft...")
        draft_api.sim_draft_rest(save)
        draft_api.finish_draft(save, progress)
    elif phase == "preseason":
        if udfa.is_open(save):
            udfa.finish(save)
        if target in ("minicamp", "camp"):                       # s'arrête au camp : l'équipe fait le sien avec la base conseillée
            from Game import preseason
            progress("Rookie minicamp..." if target == "minicamp" else "Training camp...")
            preseason.advance(save, silent=True, progress=progress)          # minicamp d'abord, puis (au tour suivant) le camp : mêmes étapes que l'onglet Preseason
            return
        progress("AI GM: roster...")
        season.auto_fix_roster(save)
        season.start_season(save, progress)
    elif phase == "season":
        if not save.get("regular_done"):
            season.sim_weeks(save, "regular", progress)
        else:
            season.sim_playoffs(save, progress)
    elif phase == "season_done":
        lifecycle.next_year(progress)
    else:
        raise ValueError(f"Nothing to simulate in phase {phase}.")


def run(save, target, progress=print):
    """Simule jusqu'à `target` (un id de `targets`). Chaque appel recharge la partie : les fonctions du jeu l'écrivent elles-mêmes."""
    if str(target) not in {t["id"] for t in targets(save)}:
        raise ValueError("This target is no longer available.")
    target = str(target)
    start_year = save["year"]
    if target.startswith("until:"):
        from Game import season
        season.sim_until(save, target.split(":", 1)[1], progress)
        return
    guard = 0
    while not reached(save, target, start_year):
        guard += 1
        if guard > 200:
            raise RuntimeError("Simulation did not converge.")
        _advance(save, progress, target)
        save = load_save()
