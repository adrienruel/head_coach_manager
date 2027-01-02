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
    "gm": {"label": "GM", "detail": "You manage the roster, contracts, draft, trades, and staff (you recruit it). An AI coach handles the depth chart, "
                                    "the game plan and practices."},
    "coach": {"label": "Coach", "detail": "You manage the depth chart, game plan, and practices. An AI GM manages contracts, free agency, "
                                          "draft and trades, and runs the rest of the offseason by itself. You recruit your own staff."},
    "gm_coach": {"label": "God Mode", "detail": "You are the GM and the head coach: roster, staff, depth chart, game plan. Every responsibility, in your hands."},
    "career": {"label": "Career", "detail": "You create a coach who starts as offensive coordinator: you manage the offense, gain responsibilities based on your results "
                                              "and receive offers from other teams (coordinator, then head coach, then GM)."},
}


def mode_of(save):
    mode = (save or {}).get("mode") or DEFAULT
    return mode if mode in MODES else DEFAULT


def controls_gm(save):
    if (save or {}).get("unemployed"):
        return False                                       # sans poste : l'IA tient votre ancien club
    if mode_of(save) == "career":
        from Game import oc_career
        return oc_career.controls_gm(save)
    return mode_of(save) in ("gm", "gm_coach")


def recruits_staff(save):
    """Le recrutement du staff (marché des coachs, licenciements) est à vous en mode GM, Coach et God Mode (GM + Coach) ; en Carrière c'est le GM de l'équipe."""
    return not (save or {}).get("unemployed") and mode_of(save) in ("gm", "coach", "gm_coach")


def handles(save, key):
    """Cette tâche de GM est-elle vraiment à vous : vous tenez le rôle et vous ne l'avez pas confiée (Game/delegation.py) ?"""
    from Game import delegation
    return controls_gm(save) and not delegation.is_delegated(save, key)


def sets_lineup(save):
    """Vous composez toute l'équipe : head coach, et la composition n'est pas confiée au staff."""
    from Game import delegation
    return controls_coach(save) and not delegation.is_delegated(save, "depth")


def controls_coach(save):
    if (save or {}).get("unemployed"):
        return False
    if mode_of(save) == "career":
        from Game import oc_career
        return oc_career.controls_coach(save)
    return mode_of(save) in ("coach", "gm_coach")


def runs_week(save):
    if (save or {}).get("unemployed"):
        return False
    """Dirige la semaine de jeu (plan, entraînements, play calling sheet, match en direct) : le coach, ou en mode Carrière un coordinateur qui a la main sur l'attaque."""
    if controls_coach(save):
        return True
    if mode_of(save) == "career":
        from Game import oc_career
        return oc_career.can_play_live(save)
    return False


def runs_side(save, side):
    """Fait les appels de ce côté du ballon (« offense » / « defense ») : le coach, ou le coordinateur qui en a le pouvoir, sauf si c'est délégué au staff."""
    from Game import delegation
    if not runs_week(save) or delegation.is_delegated(save, side + "_live"):
        return False
    if controls_coach(save):
        return True
    from Game import oc_career
    return bool(oc_career.powers_of(save) & {side + "_live", "coach_all"})


def runs_offense(save):
    if (save or {}).get("unemployed"):
        return False
    from Game import delegation
    if delegation.is_delegated(save, "offense_live"):
        return False
    """Fait les appels et le playbook d'attaque : le coach, ou un coordinateur offensif (un coordinateur défensif laisse l'attaque à l'IA)."""
    if controls_coach(save):
        return True
    if mode_of(save) == "career":
        from Game import oc_career
        return oc_career.has_power(save, "offense_live")
    return False


def can_plan(save, side):
    if (save or {}).get("unemployed"):
        return False
    from Game import delegation
    if delegation.is_delegated(save, side + "_plan"):
        return False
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
             "/api/fa_sign", "/api/fa_bid", "/api/fa_cancel", "/api/fa_call", "/api/fa_fill", "/api/fa_week", "/api/fa_finish", "/api/trade_eval",
             "/api/trade_execute", "/api/block", "/api/swap_accept", "/api/offer_accept", "/api/roster_flag", "/api/extend",
             "/api/draft_pick", "/api/draft_shop", "/api/draft_shop_accept", "/api/draft_auto", "/api/draft_offer", "/api/draft_proposal", "/api/draft_sim", "/api/draft_skip",
             "/api/draft_sim_rest", "/api/draft_finish", "/api/udfa_sign", "/api/preseason_observe"}
COACH_ROUTES = {"/api/depth_set", "/api/packages_set", "/api/depth_reset", "/api/training_camp_run", "/api/training_focus", "/api/dev_focus_set", "/api/captains_set", "/api/locker_request", "/api/team_building", "/api/dev_focus_many", "/api/st_practice", "/api/week_plan", "/api/meeting_focus", "/api/week_training", "/api/call_sheet_set", "/api/call_sheet_fill", "/api/call_sheet_auto", "/api/live_start", "/api/live_decide", "/api/day_plan_set", "/api/day_plan_clear", "/api/designer_save", "/api/front_save", "/api/pressure_save", "/api/coverage_save", "/api/playbook_check", "/api/playbook_import", "/api/coverage_delete", "/api/coverage_test", "/api/pressure_delete", "/api/pressure_test", "/api/front_delete", "/api/front_test", "/api/designer_delete", "/api/designer_test", "/api/designer_formation_save", "/api/designer_formation_delete", "/api/designer_concept_save", "/api/designer_concept_delete", "/api/day_next", "/api/day_skip_to", "/api/sit_practice", "/api/nh_practice", "/api/team_settings", "/api/playbook_choice", "/api/playbook_quick", "/api/playbook_save", "/api/playbook_remove", "/api/season_start_shift"}


CAREER_GM_ROUTES = {"/api/roster_flag"}
SPECTATE_ROUTES = {"/api/live_start", "/api/live_decide"}            # mode GM : on peut regarder le match, sans rien y décider (live_match)
# Mode GM seulement : tout ce qui touche à la préparation et à la composition reste au coach IA (rien n'est modifiable, même par appel direct à l'API)
STAFF_ROUTES = {"/api/coach_bid", "/api/coach_bid_cancel", "/api/coach_round", "/api/coach_finish", "/api/staff_fire", "/api/staff_hire"}      # recrutement : aussi en mode Coach
COACH_MODE_GM_ONLY = {"/api/shop_player", "/api/prospect_watch"}      # (les autres actions du GM sont déjà dans GM_ROUTES)
GM_MODE_COACH_ONLY = {"/api/depth_youth", "/api/st_depth_set", "/api/st_depth_reset", "/api/defense_camp_run", "/api/team_speech", "/api/press_answer"}


def can_spectate(save):
    """Regarder le match de son équipe sans le diriger : le mode GM (un coach IA décide de tout)."""
    return mode_of(save) == "gm" and not (save or {}).get("unemployed")


def check_route(save, path, body=None):
    """Refuse (ValueError) une action qui relève d'un rôle que l'IA tient pour vous dans le mode de jeu choisi."""
    if not save or save.get("phase") in (None, "setup"):
        return
    from Game import delegation
    blocked = delegation.route_blocked(save, path)
    if blocked:
        raise ValueError(blocked)
    if save.get("unemployed") and (path in GM_ROUTES or path in COACH_ROUTES):
        raise ValueError("You have no job: take an offer to manage a team again (you can follow the league in the meantime).")
    if path in STAFF_ROUTES and mode_of(save) == "coach":
        return                                              # le staff se recrute en mode Coach aussi (délégable : delegation.route_blocked)
    if mode_of(save) == "career" and (path in GM_ROUTES or path in COACH_ROUTES):
        from Game import oc_career
        if path in GM_ROUTES and path not in oc_career.ROUTE_POWERS and path not in CAREER_GM_ROUTES and not controls_gm(save):
            raise ValueError("Career Mode: this action is managed by your team's GM.")
        if path in oc_career.ROUTE_POWERS:
            ok, message = oc_career.route_allowed(save, path, body)
            if not ok:
                raise ValueError("Career Mode: " + message)
            return
        if path in COACH_ROUTES and not controls_coach(save):
            raise ValueError("Career Mode: this action is not in your current responsibilities.")
        return
    if path in SPECTATE_ROUTES and can_spectate(save):
        return
    if mode_of(save) == "coach" and path in COACH_MODE_GM_ONLY:
        raise ValueError("Mode Coach : this action is handled by your team's AI GM.")
    if mode_of(save) == "gm" and path in GM_MODE_COACH_ONLY:
        raise ValueError("Mode GM : this action is handled by your team's AI coach.")
    if path in GM_ROUTES and not controls_gm(save):
        raise ValueError(f"Mode {MODES[mode_of(save)]['label']} : this action is handled by your team's AI GM.")
    if path in COACH_ROUTES and not controls_coach(save):
        raise ValueError(f"Mode {MODES[mode_of(save)]['label']} : this action is handled by your team's AI coach.")


def listing():
    return [{"id": k, **v} for k, v in MODES.items()]
