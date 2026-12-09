"""
Modes de jeu, à la OOTP.

  gm        vous gérez l'effectif (re-signatures, free agency, draft, échanges, contrats) et le staff (marché des coachs, scout,
            physio) ; un coach IA fait la composition, le plan de match et les entraînements ;
  coach     vous gérez la composition, le plan de match et les entraînements ; un GM IA gère contrats, free agency, draft, staff et
            effectif, et l'intersaison se déroule automatiquement ;
  gm_coach  vous gérez tout (mode par défaut, celui des sauvegardes d'avant les modes).

`controls_gm` / `controls_coach` disent si vous tenez ces deux rôles ; quand vous n'en tenez pas un, l'IA le fait pour votre équipe.
"""
DEFAULT = "gm_coach"
MODES = {
    "gm": {"label": "GM", "detail": "Vous gérez l'effectif, les contrats, la draft, les échanges et le staff. Un coach IA fait la composition, "
                                    "le plan de match et les entraînements."},
    "coach": {"label": "Coach", "detail": "Vous gérez la composition, le plan de match et les entraînements. Un GM IA gère contrats, free agency, "
                                          "draft, échanges et staff : l'intersaison se déroule toute seule."},
    "gm_coach": {"label": "GM + Coach", "detail": "Vous gérez tout : effectif, staff, composition, plan de match."},
    "career": {"label": "Carrière", "detail": "Vous créez un coach qui débute coordinateur offensif : vous gérez l'attaque, gagnez des responsabilités selon vos résultats "
                                              "et recevez des offres d'autres clubs (coordinateur, puis head coach, puis GM)."},
}


def mode_of(save):
    mode = (save or {}).get("mode") or DEFAULT
    return mode if mode in MODES else DEFAULT


def controls_gm(save):
    if mode_of(save) == "career":
        from Game import oc_career
        return oc_career.controls_gm(save)
    return mode_of(save) in ("gm", "gm_coach")


def controls_coach(save):
    if mode_of(save) == "career":
        from Game import oc_career
        return oc_career.controls_coach(save)
    return mode_of(save) in ("coach", "gm_coach")


def runs_week(save):
    """Dirige la semaine de jeu (plan, entraînements, play calling sheet, match en direct) : le coach, ou en mode Carrière un coordinateur qui a la main sur l'attaque."""
    if controls_coach(save):
        return True
    if mode_of(save) == "career":
        from Game import oc_career
        return oc_career.can_play_live(save)
    return False


def runs_offense(save):
    """Fait les appels et le playbook d'attaque : le coach, ou un coordinateur offensif (un coordinateur défensif laisse l'attaque à l'IA)."""
    if controls_coach(save):
        return True
    if mode_of(save) == "career":
        from Game import oc_career
        return oc_career.has_power(save, "offense_live")
    return False


def can_plan(save, side):
    """Fixe le plan de match / l'entraînement d'un côté du ballon ("offense" ou "defense") : le coach des deux côtés ; un coordinateur offensif de l'attaque."""
    if controls_coach(save):
        return True
    if mode_of(save) == "career":
        from Game import oc_career
        return oc_career.has_power(save, side + "_plan")
    return False


# Actions réservées au rôle de GM (mode Coach : le GM IA s'en charge) ou de coach (mode GM : le coach IA s'en charge)
GM_ROUTES = {"/api/prospect_scout", "/api/predraft_pick", "/api/predraft_next", "/api/release", "/api/resign_option", "/api/coach_bid", "/api/coach_bid_cancel", "/api/coach_round", "/api/coach_finish",
             "/api/staff_fire", "/api/staff_hire", "/api/restructure", "/api/resign_tag", "/api/resign_offer", "/api/resign_finish",
             "/api/fa_sign", "/api/fa_bid", "/api/fa_cancel", "/api/fa_fill", "/api/fa_week", "/api/fa_finish", "/api/trade_eval",
             "/api/trade_execute", "/api/block", "/api/swap_accept", "/api/offer_accept", "/api/roster_flag", "/api/extend",
             "/api/draft_pick", "/api/draft_auto", "/api/draft_offer", "/api/draft_proposal", "/api/draft_sim", "/api/draft_skip",
             "/api/draft_sim_rest", "/api/draft_finish", "/api/udfa_sign", "/api/preseason_observe"}
COACH_ROUTES = {"/api/depth_set", "/api/depth_reset", "/api/training_camp_run", "/api/training_focus", "/api/dev_focus_set", "/api/captains_set", "/api/locker_request", "/api/team_building", "/api/dev_focus_many", "/api/st_practice", "/api/week_plan", "/api/meeting_focus", "/api/week_training", "/api/call_sheet_set", "/api/live_start", "/api/live_decide"}


CAREER_GM_ROUTES = {"/api/roster_flag"}


def check_route(save, path, body=None):
    """Refuse (ValueError) une action qui relève d'un rôle que l'IA tient pour vous dans le mode de jeu choisi."""
    if not save or save.get("phase") in (None, "setup"):
        return
    if mode_of(save) == "career" and (path in GM_ROUTES or path in COACH_ROUTES):
        from Game import oc_career
        if path in GM_ROUTES and path not in oc_career.ROUTE_POWERS and path not in CAREER_GM_ROUTES and not controls_gm(save):
            raise ValueError("Mode Carrière : cette action est gérée par le GM de votre équipe.")
        if path in oc_career.ROUTE_POWERS:
            ok, message = oc_career.route_allowed(save, path, body)
            if not ok:
                raise ValueError("Mode Carrière : " + message)
            return
        if path in COACH_ROUTES and not controls_coach(save):
            raise ValueError("Mode Carrière : cette action n'est pas dans vos responsabilités actuelles.")
        return
    if path in GM_ROUTES and not controls_gm(save):
        raise ValueError(f"Mode {MODES[mode_of(save)]['label']} : cette action est gérée par le GM IA de votre équipe.")
    if path in COACH_ROUTES and not controls_coach(save):
        raise ValueError(f"Mode {MODES[mode_of(save)]['label']} : cette action est gérée par le coach IA de votre équipe.")


def listing():
    return [{"id": k, **v} for k, v in MODES.items()]
