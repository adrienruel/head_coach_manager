"""
Mode carrière : vous incarnez un coach que vous avez créé (nom, âge, schéma, style), qui commence coordinateur offensif d'une équipe IA.

Échelons (LEVELS) : chaque échelon donne des pouvoirs (POWERS) ; tout le reste est tenu par l'IA (head coach, GM, coordinateur défensif).
  oc1  Coordinateur offensif   plan de match offensif, composition de l'attaque, appels offensifs en match, développement des joueurs d'attaque
  oc2  OC confirmé             + staff offensif (coachs QB / RB / WR / TE / OL), demandes au GM (signatures, draft), lecture du plan défensif
  oc3  Coordinateur vedette    + gestion de match (4e essais, temps morts, mi-temps), avis sur la défense
  hc   Head coach              tout ce qui relève du coach (équipe, staff, plan de match) ; le GM reste IA
  hcgm Head coach + GM         tout (comme le mode GM + Coach)

On monte d'un échelon quand la réputation atteint le seuil ET que 2 objectifs de la saison sur 3 sont remplis. Les offres d'autres clubs (coordinateur
dans une meilleure équipe, puis head coach) arrivent à la fin de la saison selon la réputation ; accepter vous fait changer d'équipe dans la même partie.
La réputation évolue avec les résultats de l'attaque (rang aux points marqués), les victoires par rapport à l'objectif, les playoffs et les objectifs.
"""
import numpy as np
import pandas as pd

from Coaches import coach_model as M

USER_COACH_ID = "COACH-USER"
OFFENSE_POSITIONS = {"QB", "RB", "WR", "TE", "OL"}
OFFENSE_STAFF_ROLES = {"QB", "RB", "WR", "TE", "OL"}

POWERS = {
    "offense_plan": "Plan de match offensif et focus de la semaine",
    "offense_lineup": "Composition de l'attaque",
    "offense_live": "Appels offensifs en match",
    "offense_dev": "Développement des joueurs d'attaque",
    "staff_offense": "Staff offensif (coachs QB / RB / WR / TE / OL)",
    "gm_requests": "Demandes au GM (signatures, draft)",
    "view_defense": "Lecture du plan défensif",
    "game_management": "Gestion de match (4e essais, temps morts, mi-temps)",
    "defense_input": "Avis sur la défense",
    "coach_all": "Tout ce qui relève du coach",
    "staff_all": "Tout le staff",
    "gm_all": "Tout ce qui relève du GM",
}
_OC1 = {"offense_plan", "offense_lineup", "offense_live", "offense_dev"}
_OC2 = _OC1 | {"staff_offense", "gm_requests", "view_defense"}
_OC3 = _OC2 | {"game_management", "defense_input"}
_HC = set(POWERS) - {"gm_all"}
_HCGM = set(POWERS)
LEVELS = [
    {"id": "oc1", "role": "OC", "label": "Coordinateur offensif", "reputation": 0, "powers": _OC1},
    {"id": "oc2", "role": "OC", "label": "OC confirmé", "reputation": 40, "powers": _OC2},
    {"id": "oc3", "role": "OC", "label": "Coordinateur vedette", "reputation": 65, "powers": _OC3},
    {"id": "hc", "role": "HC", "label": "Head coach", "reputation": 0, "powers": _HC},
    {"id": "hcgm", "role": "HC", "label": "Head coach + GM", "reputation": 0, "powers": _HCGM},
]
LEVEL_INDEX = {lv["id"]: i for i, lv in enumerate(LEVELS)}
START_REPUTATION = 30.0
OBJECTIVES_NEEDED = 2                 # objectifs remplis (sur 3) pour monter d'un échelon
OFFER_MIN_REPUTATION = {"OC": 45.0, "HC": 60.0, "HCGM": 85.0}
HC_OFFER_MIN_LEVEL = "oc2"
HCGM_MIN_SEASONS_AS_HC = 2
REPUTATION_CENTER = 40.0
STAGE_REPUTATION = {"Non qualifié": 0, "Éliminé au Wild Card": 1.5, "Éliminé en Divisional": 3, "Éliminé en finale de conférence": 4.5,
                    "Finaliste du Super Bowl": 6, "Champion": 10}
CHARACTER_POINTS = 24                 # points à répartir à la création
CHARACTER_BASE, CHARACTER_MAX = 52, 70
CHARACTER_AGE = (30, 48)


# ---------------------------------------------------------------- création du personnage
def new_character(name, age, scheme, boosts=None, rng=None):
    """
    Dict d'un coach (colonnes de Coaches/coaches.csv). Attributs de départ modestes (CHARACTER_BASE) + `boosts` ({attribut: points}, CHARACTER_POINTS au total,
    chaque attribut plafonné à CHARACTER_MAX). Le schéma fixe les philosophies (run_pass, pass_depth...), sans écart personnel.
    """
    rng = rng or np.random.default_rng()
    name = str(name or "").strip()
    if not name:
        raise ValueError("Donnez un nom à votre coach.")
    age = int(age)
    if not CHARACTER_AGE[0] <= age <= CHARACTER_AGE[1]:
        raise ValueError(f"L'âge doit être entre {CHARACTER_AGE[0]} et {CHARACTER_AGE[1]} ans.")
    if scheme not in M.OFFENSE_SCHEMES:
        raise ValueError("Schéma offensif inconnu.")
    boosts = {a: int(v) for a, v in (boosts or {}).items() if int(v)}
    if any(a not in M.ATTRS or v < 0 for a, v in boosts.items()):
        raise ValueError("Répartition de points invalide.")
    if sum(boosts.values()) > CHARACTER_POINTS:
        raise ValueError(f"Vous disposez de {CHARACTER_POINTS} points au maximum.")
    attrs = {a: int(min(CHARACTER_MAX, CHARACTER_BASE + boosts.get(a, 0))) for a in M.ATTRS}
    coach = {"name": name, "age": age, "position": "QB", "secondary position": "", "scheme": scheme, **attrs}
    coach.update(M.potentials_for(coach, age, rng))
    centers = dict(M.NEUTRAL)
    centers.update(M.OFFENSE_SCHEMES[scheme])
    coach.update({k: float(v) for k, v in centers.items()})
    coach.update({"coach_id": USER_COACH_ID, "retirement_prob": 0.0, "retires": False, "motivation": "winning", "played_pro": False, "former_player_id": ""})
    return coach


def install(save, character, rng=None):
    """
    Place le coach créé comme coordinateur offensif de l'équipe du joueur : il remplace l'OC en place (qui rejoint le vivier). Écrit Coaches/coaches.csv et
    Coaches/team_coaches.csv. Retourne le salaire.
    """
    from Game import coach_hiring
    year, team = int(save["year"]), save["team"]
    coaches = pd.read_csv(coach_hiring.COACHES)
    coaches = coaches[coaches["coach_id"] != USER_COACH_ID]
    coaches = pd.concat([coaches, pd.DataFrame([character])], ignore_index=True)
    coaches.to_csv(coach_hiring.COACHES, index=False)
    tc = pd.read_csv(coach_hiring.TEAM_COACHES)
    tc = tc[tc["Coach"] != USER_COACH_ID]
    rating = M.fit_rating(pd.Series(character), "OC", character["position"], "")
    salary = float(M.ask_salary(rating, "OC", year))
    tc = tc[~((tc["Team"] == team) & (tc["Position"] == "OC"))]
    tc = pd.concat([tc, pd.DataFrame([{"Team": team, "Position": "OC", "Coach": USER_COACH_ID, "contract": 3, "salary": salary}])], ignore_index=True)
    tc.to_csv(coach_hiring.TEAM_COACHES, index=False)
    return salary


# ---------------------------------------------------------------- état et pouvoirs
def new_state(character_name, team, year):
    return {"level": "oc1", "reputation": START_REPUTATION, "name": character_name, "history": [], "objectives": [], "seasons_in_level": 0,
            "seasons_as_hc": 0, "offers": [], "start_year": int(year), "start_team": team, "last_ppg": None, "last_rank": None, "unemployed": False}


def state_of(save):
    return (save or {}).get("career_mode")


def is_career(save):
    return bool(state_of(save))


def level_of(save):
    st = state_of(save)
    return LEVELS[LEVEL_INDEX.get(st["level"], 0)] if st else None


def powers_of(save):
    lv = level_of(save)
    return set(lv["powers"]) if lv else set()


def has_power(save, power):
    return power in powers_of(save)


def controls_gm(save):
    return "gm_all" in powers_of(save)


def controls_coach(save):
    return "coach_all" in powers_of(save)


# décisions du match en direct (types de Game/live_match.LiveMatch.ask) que l'IA prend à votre place, selon vos pouvoirs
LIVE_DECISIONS = {"defense": {"coach_all"}, "fourth": {"game_management", "coach_all"}, "timeout": {"game_management", "coach_all"},
                  "halftime": {"game_management", "coach_all"}, "onside": {"game_management", "coach_all"}}


def delegated_decisions(save):
    """Décisions du match en direct laissées à l'IA : toutes celles dont vous n'avez pas le pouvoir (mode Carrière) ; rien dans les autres modes."""
    if not is_career(save):
        return set()
    owned = powers_of(save)
    return {kind for kind, needed in LIVE_DECISIONS.items() if not owned & needed}


def can_play_live(save):
    """Peut-on diriger le match en direct ? (le coach, ou un coordinateur offensif qui a la main sur les appels de l'attaque)."""
    return "coach_all" in powers_of(save) or "offense_live" in powers_of(save)


# routes réservées par pouvoir (mode carrière) : une route de COACH_ROUTES / GM_ROUTES est permise si l'un de ces pouvoirs est tenu
ROUTE_POWERS = {
    "/api/depth_set": {"offense_lineup", "coach_all"}, "/api/depth_reset": {"offense_lineup", "coach_all"},
    "/api/call_sheet_set": {"offense_live", "coach_all"}, "/api/live_start": {"offense_live", "coach_all"}, "/api/live_decide": {"offense_live", "coach_all"},
    "/api/week_plan": {"offense_plan", "coach_all"}, "/api/meeting_focus": {"offense_plan", "coach_all"}, "/api/week_training": {"offense_plan", "coach_all"},
    "/api/training_camp_run": {"offense_plan", "coach_all"}, "/api/st_practice": {"coach_all"},
    "/api/training_focus": {"offense_dev", "coach_all"}, "/api/dev_focus_set": {"offense_dev", "coach_all"}, "/api/dev_focus_many": {"offense_dev", "coach_all"},
    "/api/captains_set": {"coach_all"}, "/api/locker_request": {"coach_all"}, "/api/team_building": {"coach_all"},
    "/api/staff_hire": {"staff_offense", "staff_all"}, "/api/staff_fire": {"staff_offense", "staff_all"},
}


def route_allowed(save, path, body=None):
    """(autorisé ?, message). Seulement en mode carrière : les routes de coach / GM dépendent des pouvoirs de l'échelon."""
    needed = ROUTE_POWERS.get(path)
    if needed is None:
        return False, "Cette action est gérée par l'IA de votre équipe (hors de vos responsabilités actuelles)."
    owned = powers_of(save)
    if not owned & needed:
        return False, "Cette action n'est pas encore dans vos responsabilités : montez d'échelon pour l'obtenir."
    if path in ("/api/depth_set", "/api/depth_reset") and "coach_all" not in owned:
        if (body or {}).get("position") not in OFFENSE_POSITIONS:
            return False, "En tant que coordinateur offensif, vous ne composez que l'attaque."
    if path in ("/api/staff_hire", "/api/staff_fire") and "staff_all" not in owned:
        if (body or {}).get("role") not in OFFENSE_STAFF_ROLES:
            return False, "Vous ne gérez que le staff offensif."
    return True, ""


# ---------------------------------------------------------------- résultats de saison
def offense_stats(year, team):
    """(points marqués par match, rang parmi les 32 équipes) d'après Games/{year}/season_results.csv."""
    results = pd.read_csv(f"Games/{year}/season_results.csv")
    scored, games = {}, {}
    for home, away, hs, as_ in zip(results["Home"], results["Away"], results["Home_Score"], results["Away_Score"]):
        scored[home] = scored.get(home, 0) + hs
        scored[away] = scored.get(away, 0) + as_
        games[home] = games.get(home, 0) + 1
        games[away] = games.get(away, 0) + 1
    ppg = {t: scored[t] / games[t] for t in scored if games.get(t)}
    order = sorted(ppg, key=ppg.get, reverse=True)
    return float(ppg[team]), order.index(team) + 1, float(np.mean(list(ppg.values())))


def make_objectives(st, expected_wins, league_ppg=None):
    """3 objectifs de la saison : rang d'attaque, victoires, progression des points marqués."""
    last_rank = st.get("last_rank")
    target_rank = int(np.clip((last_rank if last_rank else 20) - 3, 3, 24))
    last_ppg = st.get("last_ppg") or league_ppg or 22.0
    return [{"id": "points_rank", "label": f"Attaque dans le top {target_rank} aux points marqués", "target": target_rank},
            {"id": "wins", "label": f"Au moins {int(np.ceil(expected_wins))} victoires", "target": float(expected_wins)},
            {"id": "ppg_gain", "label": f"Marquer au moins {last_ppg + 1.0:.1f} points par match", "target": round(float(last_ppg) + 1.0, 2)}]


def check_objectives(objectives, ppg, rank, wins):
    out = []
    for o in objectives:
        value = {"points_rank": rank, "wins": wins, "ppg_gain": ppg}[o["id"]]
        met = value <= o["target"] if o["id"] == "points_rank" else value >= o["target"]
        out.append({**o, "value": round(float(value), 2), "met": bool(met)})
    return out


def reputation_delta(rank, wins, expected, stage, met, missed):
    """Variation de réputation d'une saison."""
    rank_term = 6.0 * (16.5 - rank) / 15.5
    wins_term = 1.0 * (wins - expected)
    return float(rank_term + wins_term + STAGE_REPUTATION.get(stage, 0.0) + 4.0 * met - 2.0 * missed)


def update_reputation(reputation, delta):
    value = float(reputation) + delta
    value += (REPUTATION_CENTER - value) * 0.05
    return float(np.clip(value, 0.0, 100.0))


def next_level(st, met_count):
    """Échelon suivant dans l'ordre de promotion interne (OC) si la réputation et les objectifs le permettent ; sinon None."""
    i = LEVEL_INDEX[st["level"]]
    if LEVELS[i]["role"] != "OC" or i + 1 >= len(LEVELS) or LEVELS[i + 1]["role"] != "OC":
        return None
    if st["reputation"] >= LEVELS[i + 1]["reputation"] and met_count >= OBJECTIVES_NEEDED:
        return LEVELS[i + 1]["id"]
    return None


# ---------------------------------------------------------------- offres d'autres clubs
def make_offers(st, standings_wins, team, rng, year, vacancies=()):
    """
    Offres reçues à la fin de la saison : {id, kind, team, role, salary, years, label}. OC : équipes plus fortes que la vôtre ; HC : équipes en difficulté
    (postes vacants ou pires bilans) pour un OC confirmé ; HCGM : l'équipe actuelle vous offre les pleins pouvoirs d'un head coach vedette.
    """
    rep, level = st["reputation"], st["level"]
    offers = []
    mine = standings_wins.get(team, 8)
    if LEVELS[LEVEL_INDEX[level]]["role"] == "OC" and rep >= OFFER_MIN_REPUTATION["OC"]:
        better = [t for t, w in sorted(standings_wins.items(), key=lambda kv: -kv[1]) if t != team and w > mine]
        for t in rng.permutation(better)[:2] if len(better) else []:
            offers.append({"kind": "OC", "team": str(t), "role": "OC", "label": f"Coordinateur offensif des {t}"})
    if (LEVELS[LEVEL_INDEX[level]]["role"] == "OC" and LEVEL_INDEX[level] >= LEVEL_INDEX[HC_OFFER_MIN_LEVEL] and rep >= OFFER_MIN_REPUTATION["HC"]):
        weak = [t for t in vacancies if t != team] or [t for t, w in sorted(standings_wins.items(), key=lambda kv: kv[1]) if t != team][:10]
        n = 1 + int(rep >= 75) + int(rep >= 90)
        for t in rng.permutation(weak)[:n] if len(weak) else []:
            offers.append({"kind": "HC", "team": str(t), "role": "HC", "label": f"Head coach des {t}"})
    if level == "hc" and st.get("seasons_as_hc", 0) >= HCGM_MIN_SEASONS_AS_HC and rep >= OFFER_MIN_REPUTATION["HCGM"]:
        offers.append({"kind": "HCGM", "team": team, "role": "HC", "label": f"Pleins pouvoirs (head coach + GM) chez les {team}"})
    for i, o in enumerate(offers):
        o["id"] = f"{year}-{i}"
        o["years"] = 3
        role = o["role"]
        o["salary"] = float(M.ask_salary(60 + 0.25 * (rep - 40), role, year))
        wins = standings_wins.get(o["team"])
        o["last_wins"] = None if wins is None else int(wins)
        o["expected_wins"] = None if wins is None else int(max(6, min(12, wins + 2)))      # ce que le propriétaire du club attend de vous
        o["expires"] = "au début de la prochaine saison"
    return offers


def decline_offer(save, offer_id):
    """Refuse une offre (elle disparaît ; les autres restent valables jusqu'au début de la saison)."""
    from Game.core import write_save
    st = state_of(save)
    before = len(st.get("offers", []))
    st["offers"] = [o for o in st.get("offers", []) if o["id"] != offer_id]
    if len(st["offers"]) == before:
        raise ValueError("Cette offre n'existe plus.")
    write_save(save)
    return {"ok": True, "offers": len(st["offers"])}


def apply_offer(save, offer_id, rng=None):
    """
    Accepte une offre : l'équipe change (même partie). Le coach quitte son poste (qui est repourvu par le marché IA), prend celui de l'offre (l'occupant
    rejoint le vivier). HCGM : même équipe, nouveaux pouvoirs. Retourne un résumé.
    """
    from Game import coach_hiring
    from Game.core import teams_info, write_save
    st = state_of(save)
    offer = next((o for o in st.get("offers", []) if o["id"] == offer_id), None)
    if offer is None:
        raise ValueError("Cette offre n'existe plus.")
    year = int(save["year"])
    rng = rng or np.random.default_rng()
    if offer["kind"] == "HCGM":
        st["level"] = "hcgm"
    else:
        old_team, old_role = save["team"], ("HC" if st["level"] == "hc" else "OC")
        tc = pd.read_csv(coach_hiring.TEAM_COACHES)
        tc = tc[tc["Coach"] != USER_COACH_ID]
        tc = tc[~((tc["Team"] == offer["team"]) & (tc["Position"] == offer["role"]))]
        tc = pd.concat([tc, pd.DataFrame([{"Team": offer["team"], "Position": offer["role"], "Coach": USER_COACH_ID, "contract": offer["years"],
                                            "salary": offer["salary"]}])], ignore_index=True)
        tc.to_csv(coach_hiring.TEAM_COACHES, index=False)
        coach_hiring.fill_vacancies(year, [old_team], rng, roles=[old_role])
        names = teams_info()["Team"].tolist()
        save.update(team=offer["team"], team_index=names.index(offer["team"]), patience=60.0, fired=False, job_offers=[],
                    resigned=[], tagged=[], tag_used=False, block=[])
        if offer["kind"] == "HC":
            st["level"], st["seasons_as_hc"] = "hc", 0
    st["offers"] = []
    st["seasons_in_level"] = 0
    st["history"].append({"year": year, "event": offer["label"]})
    write_save(save)
    return {"ok": True, "team": save["team"], "level": st["level"], "label": offer["label"]}


def take_job_after_firing(save, team):
    """Licencié : reprend le même rang (OC ou HC) chez `team`, parmi les clubs qui proposent un poste. Retourne le résumé de apply_offer."""
    st = state_of(save)
    role = "OC" if LEVELS[LEVEL_INDEX[st["level"]]]["role"] == "OC" else "HC"
    year = int(save["year"])
    st["offers"] = [{"id": f"{year}-fired", "kind": role, "team": team, "role": role, "years": 2, "label": f"{'Coordinateur offensif' if role == 'OC' else 'Head coach'} des {team}",
                     "salary": float(M.ask_salary(55 + 0.2 * (st["reputation"] - 40), role, year))}]
    return apply_offer(save, f"{year}-fired")


# ---------------------------------------------------------------- fin de saison
def start_season(save, expected_wins, league_ppg=None):
    """Objectifs de la nouvelle saison (appelé quand la saison démarre)."""
    st = state_of(save)
    if st is None:
        return None
    if st.get("offers"):                                      # les offres non acceptées expirent au début de la saison
        st["history"].append({"year": int(save["year"]), "event": f"{len(st['offers'])} offre(s) expirée(s)"})
        st["offers"] = []
    st["objectives"] = make_objectives(st, expected_wins, league_ppg)
    return st["objectives"]


def after_season(save, year, wins, expected, stage, standings_wins, rng, vacancies=()):
    """
    Bilan de la saison : objectifs, réputation, éventuelle promotion interne, offres. Retourne l'entrée de l'historique.
    Hors OC (head coach), la réputation suit les victoires et les playoffs ; les points marqués restent mesurés.
    """
    st = state_of(save)
    if st is None:
        return None
    team = save["team"]
    ppg, rank, league_ppg = offense_stats(year, team)
    checked = check_objectives(st.get("objectives") or make_objectives(st, expected, league_ppg), ppg, rank, wins)
    met = sum(1 for o in checked if o["met"])
    delta = reputation_delta(rank, wins, expected, stage, met, len(checked) - met)
    st["reputation"] = update_reputation(st["reputation"], delta)
    promoted = next_level(st, met)
    if promoted:
        st["level"], st["seasons_in_level"] = promoted, 0
    else:
        st["seasons_in_level"] = st.get("seasons_in_level", 0) + 1
    if st["level"] in ("hc", "hcgm"):
        st["seasons_as_hc"] = st.get("seasons_as_hc", 0) + 1
    st["last_ppg"], st["last_rank"] = round(ppg, 2), rank
    st["offers"] = make_offers(st, standings_wins, team, rng, year, vacancies)
    entry = {"year": int(year), "team": team, "level": st["level"], "wins": int(wins), "ppg": round(ppg, 1), "rank": rank, "stage": stage,
             "objectives": checked, "met": met, "reputation": round(st["reputation"]), "delta": round(delta, 1), "promoted": promoted,
             "offers": len(st["offers"])}
    st["history"].append(entry)
    return entry


OFFENSE_POSITIONS = ("QB", "RB", "WR", "TE", "OT", "OG", "C", "OL", "FB")


def club_summary(team):
    """Aperçu de l'effectif d'un club qui propose un poste : son QB, ses meilleurs joueurs offensifs et la force moyenne de l'attaque et de la défense."""
    import pandas as pd
    try:
        ev = pd.read_csv("Teams/team_players_evaluation.csv")
    except OSError:
        return None
    ev = ev[ev["Team"] == team]
    if ev.empty:
        return None
    off = ev[ev["Position"].isin(OFFENSE_POSITIONS)].sort_values("Grade", ascending=False)
    dfn = ev[~ev["Position"].isin(OFFENSE_POSITIONS) & ~ev["Position"].isin(("K", "P"))].sort_values("Grade", ascending=False)
    qb = off[off["Position"] == "QB"].head(1)
    return {"qb": None if qb.empty else {"name": str(qb.iloc[0]["Player"]), "grade": round(float(qb.iloc[0]["Grade"]), 1)},
            "offense": round(float(off.head(11)["Grade"].mean()), 1) if len(off) else None,
            "defense": round(float(dfn.head(11)["Grade"].mean()), 1) if len(dfn) else None,
            "stars": [{"name": str(r["Player"]), "position": str(r["Position"]), "grade": round(float(r["Grade"]), 1)} for _, r in off.head(4).iterrows()]}


def view(save):
    """Données de l'écran Carrière."""
    st = state_of(save)
    if st is None:
        return {"enabled": False}
    lv = level_of(save)
    i = LEVEL_INDEX[st["level"]]
    nxt = LEVELS[i + 1] if i + 1 < len(LEVELS) and LEVELS[i + 1]["role"] == lv["role"] else None
    return {"enabled": True, "name": st["name"], "team": save.get("team"), "level": {"id": lv["id"], "label": lv["label"], "role": lv["role"]},
            "reputation": round(st["reputation"]), "objectives": st.get("objectives", []), "objectives_needed": OBJECTIVES_NEEDED,
            "powers": [{"id": p, "label": POWERS[p]} for p in POWERS if p in lv["powers"]],
            "locked": [{"id": p, "label": POWERS[p]} for p in POWERS if p not in lv["powers"] and (nxt is None or p in nxt["powers"])],
            "next": None if nxt is None else {"label": nxt["label"], "reputation": nxt["reputation"]},
            "offers": [{**o, "club": club_summary(o["team"])} for o in st.get("offers", [])], "history": st.get("history", [])[-12:]}
