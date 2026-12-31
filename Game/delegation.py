"""
Tableau de délégation : pour chaque responsabilité que vous tenez, vous pouvez la confier à votre staff. Les versions du jeu (Game/versions.py) sont des partages tout faits.

Ce que vous ne tenez pas (mode GM, mode Coach, échelon de carrière) est déjà tenu par l'IA : seules les responsabilités DANS votre périmètre
sont déléguables. L'état est dans save["delegation"] = {clé: True}. `group` : où elle s'affiche ; `side` : qui la tient (coach, gm, staff : recrutement, media : coach ou GM).
"""
GROUPS = {"game": "On game day", "week": "During the week", "team": "Your team", "office": "The front office"}
RESPONSIBILITIES = {
    "offense_live": {"label": "Offensive play calling", "to": "your offensive coordinator", "group": "game", "side": "coach", "power": "offense_live", "decisions": {"offense", "presnap"}},
    "defense_live": {"label": "Defensive play calling", "to": "your defensive coordinator", "group": "game", "side": "coach", "power": "defense_live", "decisions": {"defense"}},
    "game_management": {"label": "4th downs, timeouts, penalties, halftime, kickoffs", "to": "your assistants", "group": "game", "side": "coach", "power": "game_management",
                        "decisions": {"fourth", "punt_call", "timeout", "halftime", "halftime_plan", "onside", "kickoff", "penalty"}},
    "offense_plan": {"label": "Offensive game plan and practices", "to": "your offensive coordinator", "group": "week", "side": "coach", "power": "offense_plan", "decisions": set()},
    "defense_plan": {"label": "Defensive game plan and practices", "to": "your defensive coordinator", "group": "week", "side": "coach", "power": "defense_plan", "decisions": set()},
    "special_teams": {"label": "Special teams practice", "to": "your special teams coordinator", "group": "week", "side": "coach", "power": "coach_all", "decisions": set()},
    "media": {"label": "Press, team meetings and rituals", "to": "your assistants", "group": "week", "side": "media", "power": None, "decisions": set()},
    "depth": {"label": "Depth chart", "to": "your assistants", "group": "team", "side": "coach", "power": "coach_all", "decisions": set()},
    "camps": {"label": "Training camp and preseason games", "to": "your assistants", "group": "team", "side": "coach", "power": "coach_all", "decisions": set()},
    "locker": {"label": "Locker room: captains, requests, team building", "to": "your assistants", "group": "team", "side": "coach", "power": "coach_all", "decisions": set()},
    "staff_recruiting": {"label": "Hiring and firing coaches", "to": "your AI GM", "group": "office", "side": "staff", "power": None, "decisions": set()},
    "contracts": {"label": "Re-signings and extensions", "to": "your AI GM", "group": "office", "side": "gm", "power": None, "decisions": set()},
    "free_agency": {"label": "Free agency", "to": "your AI GM", "group": "office", "side": "gm", "power": None, "decisions": set()},
    "scouting": {"label": "Prospect scouting", "to": "your scouts", "group": "office", "side": "gm", "power": None, "decisions": set()},
    "draft": {"label": "Draft and undrafted players", "to": "your AI GM", "group": "office", "side": "gm", "power": None, "decisions": set()},
    "roster": {"label": "Final cuts, injured reserve, emergency signings", "to": "your AI GM", "group": "office", "side": "gm", "power": None, "decisions": set()},
    "trades": {"label": "Answering trade offers", "to": "your AI GM, who declines them", "group": "office", "side": "gm", "power": None, "decisions": set()},
}
_STAFF = ("/api/coach_bid", "/api/coach_bid_cancel", "/api/coach_round", "/api/staff_fire", "/api/staff_hire")                                                        # (coach_finish reste permis : il fait jouer l'IA)
ROUTE_KEY = {"/api/st_practice": "special_teams", "/api/prospect_scout": "scouting", "/api/predraft_pick": "scouting", **dict.fromkeys(_STAFF, "staff_recruiting"),
             **dict.fromkeys(("/api/depth_set", "/api/depth_reset", "/api/depth_youth", "/api/st_depth_set", "/api/st_depth_reset"), "depth"),
             **dict.fromkeys(("/api/press_answer", "/api/team_speech"), "media"), **dict.fromkeys(("/api/captains_set", "/api/locker_request", "/api/team_building"), "locker"),
             **dict.fromkeys(("/api/training_camp_run", "/api/defense_camp_run"), "camps"), **dict.fromkeys(("/api/resign_offer", "/api/resign_tag", "/api/resign_option", "/api/extend"), "contracts"),
             **dict.fromkeys(("/api/fa_bid", "/api/fa_cancel", "/api/fa_call"), "free_agency")}


def holds(save, key, chemistry=False):
    """Tenez-vous cette responsabilité (donc peut-on la déléguer) ? Le vestiaire n'existe plus quand la cohésion est coupée (`chemistry=True` : sans regarder ce réglage)."""
    from Game import modes, oc_career, versions
    r = RESPONSIBILITIES[key]
    if (save or {}).get("unemployed"):
        return False
    if key == "locker" and not chemistry and not versions.feature_on(save or {}, "team_chemistry"):
        return False
    if r["side"] == "staff":
        return modes.recruits_staff(save)
    if r["side"] == "gm":
        return modes.controls_gm(save)
    if r["side"] == "media":
        return modes.controls_gm(save) or modes.runs_week(save)
    if modes.mode_of(save) == "career":
        owned = oc_career.powers_of(save)
        return bool(owned & {r["power"], "coach_all"})
    return modes.controls_coach(save)


def is_delegated(save, key):
    return bool((save or {}).get("delegation", {}).get(key)) and key in RESPONSIBILITIES and holds(save, key)


def delegated_live(save):
    """Types de décisions du match en direct confiés à l'IA par délégation."""
    out = set()
    for k, r in RESPONSIBILITIES.items():
        if r["decisions"] and is_delegated(save, k):
            out |= r["decisions"]
    return out


def route_blocked(save, path):
    from Game import versions
    key = ROUTE_KEY.get(path)
    if key == "locker" and not versions.feature_on(save, "team_chemistry"):
        return "Team chemistry is turned off in this game: turn it back on in My Profile, under Game version."
    if key and is_delegated(save, key):
        return f"You left this to {RESPONSIBILITIES[key]['to']}: take it back in My Profile, under Game version, to do it yourself."
    return None


def view(save):
    rows = [{"key": k, "label": r["label"], "to": r["to"], "group": r["group"], "held": holds(save, k), "delegated": is_delegated(save, k)} for k, r in RESPONSIBILITIES.items()]
    return {"rows": rows}


def set_delegation(save, key, value):
    from Game import versions
    from Game.core import write_save
    if key not in RESPONSIBILITIES:
        raise ValueError("Unknown responsibility")
    if not holds(save, key):
        raise ValueError("This responsibility is not yours: your team's AI already handles it.")
    versions.freeze(save)
    save.setdefault("delegation", {})[key] = bool(value)
    versions._tidy(save)
    write_save(save)
    return view(save)
