"""
Calendrier de l'intersaison : UNE seule frise pour tout ce qui se passe entre la fin de la saison et la draft.
Les événements de scouting (Senior Bowl, Shrine Bowl, Combine, Interviews, Pro Days, Workouts) ne sont plus une tournée à part : ils tombent
entre les semaines de free agency, comme dans la réalité :

  re-signatures + franchise tag => Senior Bowl => Shrine Bowl => FA semaine 1 => FA semaine 2 => Combine => Interviews => FA semaine 3
  => Pro Days => FA semaine 4 => Workouts => FA semaines 5 à 8 => Draft

L'étape en cours se déduit de l'état de la partie (phase, semaine de FA, événements de scouting joués) : aucun compteur de plus à tenir à jour.
« Suivant » joue l'étape en cours ; les écrans (agents libres, prospects) n'acceptent que ce que le calendrier permet à ce moment-là.
"""
from Game import predraft

FA_WEEKS = 8
# (identifiant, libellé, type, référence) : type = resign | predraft | fa_week | draft ; référence = id d'événement pré-draft ou numéro de semaine
STEPS = [("resign", "Re-signings + franchise tag", "resign", None)]
for _ev in ("senior_bowl", "shrine_bowl"):
    STEPS.append((_ev, next(e["name"] for e in predraft.EVENTS if e["id"] == _ev), "predraft", _ev))
STEPS += [("fa_1", "Free Agency — Week 1", "fa_week", 1), ("fa_2", "Free Agency — Week 2", "fa_week", 2)]
for _ev in ("combine", "interviews"):
    STEPS.append((_ev, next(e["name"] for e in predraft.EVENTS if e["id"] == _ev), "predraft", _ev))
STEPS += [("fa_3", "Free Agency — Week 3", "fa_week", 3), ("pro_days", "Pro Days", "predraft", "pro_days"),
          ("fa_4", "Free Agency — Week 4", "fa_week", 4), ("workouts", "Individual Workouts", "predraft", "workouts")]
STEPS += [(f"fa_{w}", f"Free agency — week {w}", "fa_week", w) for w in range(5, FA_WEEKS + 1)]
STEPS.append(("draft", "Draft", "draft", None))


def _done(save, step):
    _, _, kind, ref = step
    phase = save.get("phase")
    if kind == "resign":
        return phase != "resign" and phase != "coach_hiring"
    if phase in ("resign", "coach_hiring"):
        return False
    if phase == "draft":                                         # tout le calendrier précédent est joué
        return kind != "draft"
    if kind == "predraft":
        st = save.get("predraft") or {}
        stage = st.get("stage", 0) if st.get("year") == save.get("year") else 0
        return stage > predraft.STAGE_BY_ID[ref]
    if kind == "fa_week":
        fa = save.get("fa") or {}
        return bool(fa.get("over")) or int(fa.get("week", 1)) > ref
    return False


def current_index(save):
    """Index de l'étape en cours, ou None hors de l'intersaison (saison, avant-saison...)."""
    if save.get("phase") not in ("coach_hiring", "resign", "free_agency", "draft"):
        return None
    for i, step in enumerate(STEPS):
        if not _done(save, step):
            return i
    return len(STEPS) - 1


def view(save):
    cur = current_index(save)
    if cur is None:
        from Game import udfa
        return {"active": False, "steps": [], "udfa": udfa.view(save) if udfa.is_open(save) else None}
    steps = [{"id": sid, "label": label, "kind": kind, "ref": ref, "status": "done" if i < cur else ("current" if i == cur else "later")}
             for i, (sid, label, kind, ref) in enumerate(STEPS)]
    return {"active": True, "current": STEPS[cur][0], "steps": steps}


def assert_current(save, kind):
    """Refuse une action qui n'est pas celle du calendrier (par ex. jouer une semaine de FA alors que c'est le Combine)."""
    cur = current_index(save)
    if cur is None:
        return
    step = STEPS[cur]
    if step[2] != kind:
        raise ValueError(f"Current calendar step: {step[1]}. Use \"Next\" to play.")


def play_current(save, calls=False):
    """
    Joue l'étape en cours (hors re-signatures et draft, qui sont des tâches longues gérées par le serveur). Retourne le libellé joué.
    calls=True : vous jouez vous-même ; une semaine de free agency s'arrête si des agents vous rappellent (Game/bidding_war.py) et rend None.
    """
    from Game import offseason
    cur = current_index(save)
    if cur is None:
        raise ValueError("The offseason schedule is complete.")
    sid, label, kind, ref = STEPS[cur]
    if kind == "predraft":
        from Game import delegation
        if delegation.is_delegated(save, "scouting"):
            predraft.auto_picks(save)
        predraft.next_stage(save)
    elif kind == "fa_week":
        if not calls:
            offseason.advance_fa_week(save)
        elif offseason.advance_fa_week(save, calls=True).get("calls"):
            return None
    else:
        raise ValueError(f"\"{label}\" is played by its own button.")
    return label


def finish_all(save):
    """Joue tout ce qui reste avant la draft (événements de scouting et semaines de FA), dans l'ordre du calendrier."""
    played = []
    while True:
        cur = current_index(save)
        if cur is None or STEPS[cur][2] not in ("predraft", "fa_week"):
            return played
        played.append(play_current(save))
