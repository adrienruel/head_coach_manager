"""
Tableau de délégation : pour chaque responsabilité que vous tenez, vous pouvez la confier à votre staff.

  appels offensifs / plan offensif   -> coordinateur offensif (OC)
  appels défensifs / plan défensif   -> coordinateur défensif (DC)
  équipes spéciales (entraînement)   -> coordinateur des équipes spéciales (ST)
  gestion de match (4e essais, temps morts, mi-temps) -> head coach IA
  scouting hebdomadaire               -> GM adjoint (doit être recruté)

Ce que vous ne tenez pas (mode GM, mode Coach, échelon de carrière) est déjà tenu par l'IA : seules les responsabilités DANS votre périmètre
sont déléguables. L'état est dans save["delegation"] = {clé: True}.
"""
RESPONSIBILITIES = {
    "offense_live": {"label": "Offensive play calling", "to": "OC", "side": "coach", "power": "offense_live", "decisions": {"offense", "presnap"}},
    "defense_live": {"label": "Defensive play calling", "to": "DC", "side": "coach", "power": "defense_live", "decisions": {"defense"}},
    "game_management": {"label": "Game management (4th downs, timeouts, halftime, onside)", "to": "HC", "side": "coach", "power": "game_management",
                        "decisions": {"fourth", "punt_call", "timeout", "halftime", "halftime_plan", "onside"}},
    "offense_plan": {"label": "Offensive game plan and weekly training", "to": "OC", "side": "coach", "power": "offense_plan", "decisions": set()},
    "defense_plan": {"label": "Defensive game plan and weekly training", "to": "DC", "side": "coach", "power": "defense_plan", "decisions": set()},
    "special_teams": {"label": "Special teams practice", "to": "ST", "side": "coach", "power": "coach_all", "decisions": set()},
    "staff_recruiting": {"label": "Staff recruiting (coach market, firings)", "to": "AI GM", "side": "staff", "power": None, "decisions": set()},
    "scouting": {"label": "Weekly prospect scouting", "to": "Assistant GM", "side": "gm", "power": None, "decisions": set()},
}
ROUTE_KEY = {"/api/st_practice": "special_teams", "/api/prospect_scout": "scouting", "/api/coach_bid": "staff_recruiting", "/api/coach_bid_cancel": "staff_recruiting",
             "/api/coach_round": "staff_recruiting", "/api/staff_fire": "staff_recruiting", "/api/staff_hire": "staff_recruiting"}      # (coach_finish reste permis : il fait jouer l'IA)


def _holds(save, key):
    """Tenez-vous cette responsabilité (donc peut-on la déléguer) ?"""
    from Game import modes, oc_career
    r = RESPONSIBILITIES[key]
    if (save or {}).get("unemployed"):
        return False
    if r["side"] == "staff":
        return modes.recruits_staff(save)
    if r["side"] == "gm":
        return modes.controls_gm(save)
    if modes.mode_of(save) == "career":
        owned = oc_career.powers_of(save)
        return bool(owned & {r["power"], "coach_all"})
    return modes.controls_coach(save)


def is_delegated(save, key):
    return bool((save or {}).get("delegation", {}).get(key)) and key in RESPONSIBILITIES and _holds(save, key) and _staffed(save, key)


def _staffed(save, key):
    if RESPONSIBILITIES[key]["to"] == "Assistant GM":
        return bool(save.get("assistant_gm"))
    return True


def delegated_live(save):
    """Types de décisions du match en direct confiés à l'IA par délégation."""
    out = set()
    for k, r in RESPONSIBILITIES.items():
        if r["decisions"] and is_delegated(save, k):
            out |= r["decisions"]
    return out


def route_blocked(save, path):
    key = ROUTE_KEY.get(path)
    if key and is_delegated(save, key):
        return f"Delegated to your {RESPONSIBILITIES[key]['to']}: take the responsibility back in the Staff tab to act on it."
    return None


def view(save):
    deleg = save.get("delegation", {})
    rows = []
    for k, r in RESPONSIBILITIES.items():
        holds = _holds(save, k)
        staffed = _staffed(save, k)
        rows.append({"key": k, "label": r["label"], "to": r["to"], "side": r["side"], "held": holds, "available": holds and staffed,
                     "delegated": bool(deleg.get(k)) and holds and staffed,
                     "note": None if holds else "Already handled by your team's AI" if r["side"] in ("coach", "staff") else "Not your role",
                     })
        if holds and not staffed:
            rows[-1]["note"] = "Hire an assistant GM first"
    return {"rows": rows}


def set_delegation(save, key, value):
    from Game.core import write_save
    if key not in RESPONSIBILITIES:
        raise ValueError("Unknown responsibility")
    if not _holds(save, key):
        raise ValueError("This responsibility is not yours: your team's AI already handles it.")
    if value and not _staffed(save, key):
        raise ValueError("Hire an assistant GM first.")
    save.setdefault("delegation", {})[key] = bool(value)
    write_save(save)
    return view(save)
