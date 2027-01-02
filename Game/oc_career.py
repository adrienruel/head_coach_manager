"""
Mode carrière : vous incarnez un coach que vous avez créé (nom, âge, schéma, style), qui commence coordinateur offensif (ou défensif) d'une équipe IA.

Échelons (LEVELS) : chaque échelon donne des pouvoirs (POWERS) ; tout le reste est tenu par l'IA (head coach, GM, coordinateur défensif).
  oc1  Coordinateur offensif   plan de match offensif, composition de l'attaque, appels offensifs en match, développement des joueurs d'attaque
  oc2  OC confirmé             + staff offensif (coachs QB / RB / WR / TE / OL), demandes au GM (signatures, draft), lecture du plan défensif
  oc3  Coordinateur vedette    + gestion de match (4e essais, temps morts, mi-temps), avis sur la défense
  hc   Head coach              tout ce qui relève du coach (équipe, staff, plan de match) ; le GM reste IA
  hcgm Head coach + GM         tout (comme le mode GM + Coach)

Le coordinateur défensif (dc1 à dc3) suit le même parcours : plan de match, composition, appels en match et développement de la défense, staff défensif, etc.
Au coup d'envoi, le head coach fixe trois objectifs à son coordinateur d'après la force de son unité (Game/goals.py) ; un head coach répond de ceux du propriétaire.
On monte d'un échelon quand la réputation atteint le seuil ET que 2 objectifs de la saison sur 3 sont remplis. Les offres d'autres clubs (coordinateur
dans une meilleure équipe, puis head coach) arrivent à la fin de la saison selon la réputation ; accepter vous fait changer d'équipe dans la même partie.
La réputation évolue avec les résultats de l'attaque (rang aux points marqués), les victoires par rapport à l'objectif, les playoffs et les objectifs.
"""
import numpy as np
import pandas as pd

from Coaches import coach_model as M

USER_COACH_ID = "COACH-USER"
OFFENSE_POSITIONS = {"QB", "RB", "FB", "WR", "TE", "OL"}
OFFENSE_STAFF_ROLES = {"QB", "RB", "WR", "TE", "OL"}
DEFENSE_POSITIONS = {"DL", "LB", "CB", "S", "DB"}
DEFENSE_STAFF_ROLES = {"DL", "LB", "DB"}
SIDES = {"offense": {"role": "OC", "label": "Offensive coordinator", "positions": OFFENSE_POSITIONS, "staff": OFFENSE_STAFF_ROLES},
         "defense": {"role": "DC", "label": "Defensive coordinator", "positions": DEFENSE_POSITIONS, "staff": DEFENSE_STAFF_ROLES}}

POWERS = {
    "offense_plan": "Offensive game plan and focus of the week",
    "offense_lineup": "Offense Depth Chart",
    "offense_live": "Offensive plays in game",
    "offense_dev": "Offensive player development",
    "staff_offense": "Offensive staff (QB / RB / WR / TE / OL)",
    "defense_plan": "Defensive game plan and focus of the week",
    "defense_lineup": "Defensive formation",
    "defense_live": "Defensive plays in game",
    "defense_dev": "Defensive player development",
    "staff_defense": "Defensive staff (DL / LB / DB) coach(es)",
    "view_offense": "Reading the Offensive Play",
    "offense_input": "Offense assessment",
    "gm_requests": "GM requests (signings, draft)",
    "view_defense": "Reading the Defensive Play",
    "game_management": "Game management (4th downs, timeouts, halftime)",
    "defense_input": "Defense assessment",
    "coach_all": "Everything related to the coach",
    "staff_all": "Entire staff",
    "gm_all": "Everything for the GM",
}
_OC1 = {"offense_plan", "offense_lineup", "offense_live", "offense_dev"}
_OC2 = _OC1 | {"staff_offense", "gm_requests", "view_defense"}
_OC3 = _OC2 | {"game_management", "defense_input"}
_DC1 = {"defense_plan", "defense_lineup", "defense_live", "defense_dev"}
_DC2 = _DC1 | {"staff_defense", "gm_requests", "view_offense"}
_DC3 = _DC2 | {"game_management", "offense_input"}
_HC = set(POWERS) - {"gm_all"}
_HCGM = set(POWERS)
LEVELS = [
    {"id": "oc1", "role": "OC", "label": "Offensive coordinator", "reputation": 0, "powers": _OC1},
    {"id": "oc2", "role": "OC", "label": "Confirmed OC", "reputation": 40, "powers": _OC2},
    {"id": "oc3", "role": "OC", "label": "Star coordinator", "reputation": 65, "powers": _OC3},
    {"id": "dc1", "role": "DC", "label": "Defensive coordinator", "reputation": 0, "powers": _DC1},
    {"id": "dc2", "role": "DC", "label": "Confirmed DC", "reputation": 40, "powers": _DC2},
    {"id": "dc3", "role": "DC", "label": "Defensive Coordinator (Star)", "reputation": 65, "powers": _DC3},
    {"id": "hc", "role": "HC", "label": "Head coach", "reputation": 0, "powers": _HC},
    {"id": "hcgm", "role": "HC", "label": "Head coach + GM", "reputation": 0, "powers": _HCGM},
]
LEVEL_INDEX = {lv["id"]: i for i, lv in enumerate(LEVELS)}
START_REPUTATION = 30.0
COORDINATOR_MAX_WINS = 11.0           # objectif de victoires plafonné pour un coordinateur
OBJECTIVES_NEEDED = 2                 # objectifs remplis (sur 3) pour monter d'un échelon
OFFER_MIN_REPUTATION = {"OC": 45.0, "HC": 60.0, "HCGM": 85.0}
HC_OFFER_LEVELS = ("oc2", "oc3", "dc2", "dc3")
HCGM_MIN_SEASONS_AS_HC = 2
REPUTATION_CENTER = 40.0
STAGE_REPUTATION = {"Did not qualify": 0, "Eliminated in Wild Card": 1.5, "Eliminated in Divisional": 3, "Eliminated in conference championship": 4.5,
                    "Super Bowl finalist": 6, "Champion": 10}
CHARACTER_POINTS = 40                 # points à répartir à la création
CHARACTER_BASE, CHARACTER_MAX, CHARACTER_MIN = 50, 70, 40      # on peut descendre un attribut jusqu'à CHARACTER_MIN pour récupérer des points
CHARACTER_AGE = (30, 48)


# ---------------------------------------------------------------- création du personnage
def new_character(name, age, scheme, boosts=None, rng=None, side="offense", points=None):
    """
    Dict d'un coach (colonnes de Coaches/coaches.csv). Attributs de départ modestes (CHARACTER_BASE) + `boosts` ({attribut: points}, CHARACTER_POINTS au total,
    chaque attribut plafonné à CHARACTER_MAX). Le schéma fixe les philosophies (run_pass, pass_depth...), sans écart personnel.
    """
    rng = rng or np.random.default_rng()
    name = str(name or "").strip()
    if not name:
        raise ValueError("Name your coach.")
    age = int(age)
    if not CHARACTER_AGE[0] <= age <= CHARACTER_AGE[1]:
        raise ValueError(f"Age must be between {CHARACTER_AGE[0]} and {CHARACTER_AGE[1]}.")
    if side not in SIDES:
        raise ValueError("Unknown side of the ball.")
    schemes = M.OFFENSE_SCHEMES if side == "offense" else M.DEFENSE_SCHEMES
    if scheme not in schemes:
        raise ValueError("Unknown scheme.")
    boosts = {a: int(v) for a, v in (boosts or {}).items() if int(v)}
    if any(a not in M.ATTRS or CHARACTER_BASE + v < CHARACTER_MIN or CHARACTER_BASE + v > CHARACTER_MAX for a, v in boosts.items()):
        raise ValueError("Invalid point distribution.")
    if sum(boosts.values()) > (CHARACTER_POINTS if points is None else points):
        raise ValueError(f"You have {CHARACTER_POINTS if points is None else points} points at maximum.")
    attrs = {a: int(min(CHARACTER_MAX, max(CHARACTER_MIN, CHARACTER_BASE + boosts.get(a, 0)))) for a in M.ATTRS}
    coach = {"name": name, "age": age, "position": "QB" if side == "offense" else "LB", "secondary position": "", "scheme": scheme, **attrs}
    coach.update(M.potentials_for(coach, age, rng))
    centers = dict(M.NEUTRAL)
    centers.update(schemes[scheme])
    coach.update({k: float(v) for k, v in centers.items()})
    coach.update({"coach_id": USER_COACH_ID, "retirement_prob": 0.0, "retires": False, "motivation": "winning", "played_pro": False, "former_player_id": ""})
    return coach


def install(save, character, rng=None, side="offense", role=None):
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
    role = role or SIDES[side]["role"]
    rating = M.fit_rating(pd.Series(character), role, character["position"], "")
    salary = float(M.ask_salary(rating, role, year))
    tc = tc[~((tc["Team"] == team) & (tc["Position"] == role))]
    tc = pd.concat([tc, pd.DataFrame([{"Team": team, "Position": role, "Coach": USER_COACH_ID, "contract": 3, "salary": salary}])], ignore_index=True)
    tc.to_csv(coach_hiring.TEAM_COACHES, index=False)
    return salary


# ---------------------------------------------------------------- état et pouvoirs
def new_state(character_name, team, year, side="offense"):
    return {"side": side, "level": "oc1" if side == "offense" else "dc1", "reputation": START_REPUTATION, "name": character_name, "history": [], "objectives": [], "seasons_in_level": 0,
            "seasons_as_hc": 0, "offers": [], "start_year": int(year), "start_team": team, "last_ppg": None, "last_rank": None, "unemployed": False}


def state_of(save):
    return (save or {}).get("career_mode")


def is_career(save):
    return bool(state_of(save))


def side_of(save):
    """Côté du ballon dirigé par votre coordinateur (« offense » ou « defense »)."""
    st = state_of(save)
    return (st or {}).get("side", "offense")


def controlled_positions(save):
    """Postes sur lesquels vous avez la main (composition, développement, demandes au GM) ; None = tous (head coach)."""
    if "coach_all" in powers_of(save):
        return None
    return set(SIDES[side_of(save)]["positions"])


def lineup_positions(save):
    """Postes du depth chart que vous composez (ceux de votre côté du ballon, ou tous pour un head coach)."""
    owned = controlled_positions(save)
    if owned is None:
        return set(OFFENSE_POSITIONS) | set(DEFENSE_POSITIONS) | {"K", "P", "LS"}
    extra = {"OT", "OG", "C", "FB"} if side_of(save) == "offense" else {"DE", "DT", "OLB", "ILB", "MLB", "FS", "SS"}
    return set(owned) | extra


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
LIVE_DECISIONS = {"offense": {"offense_live", "coach_all"}, "presnap": {"offense_live", "coach_all"}, "defense": {"defense_live", "coach_all"}, "fourth": {"game_management", "coach_all"}, "timeout": {"game_management", "coach_all"},
                  "punt_call": {"game_management", "coach_all"}, "halftime": {"game_management", "coach_all"}, "halftime_plan": {"game_management", "coach_all"}, "onside": {"game_management", "coach_all"}, "kickoff": {"game_management", "coach_all"}, "penalty": {"game_management", "coach_all"}}


def delegated_decisions(save):
    """Décisions du match en direct laissées à l'IA : toutes celles dont vous n'avez pas le pouvoir (mode Carrière) ; rien dans les autres modes."""
    from Game import delegation
    extra = delegation.delegated_live(save)                  # délégation du joueur (tous les modes)
    if not is_career(save):
        return extra
    owned = powers_of(save)
    return {kind for kind, needed in LIVE_DECISIONS.items() if not owned & needed} | extra


def can_play_live(save):
    """Peut-on diriger le match en direct ? (le coach, ou un coordinateur offensif qui a la main sur les appels de l'attaque)."""
    return bool(powers_of(save) & {"coach_all", "offense_live", "defense_live"})


# routes réservées par pouvoir (mode carrière) : une route de COACH_ROUTES / GM_ROUTES est permise si l'un de ces pouvoirs est tenu
ROUTE_POWERS = {
    "/api/packages_set": {"offense_lineup", "defense_lineup", "coach_all"},
    "/api/depth_set": {"offense_lineup", "defense_lineup", "coach_all"}, "/api/depth_reset": {"offense_lineup", "defense_lineup", "coach_all"},
    "/api/call_sheet_set": {"offense_live", "defense_live", "coach_all"}, "/api/call_sheet_fill": {"offense_live", "defense_live", "coach_all"}, "/api/call_sheet_auto": {"offense_live", "defense_live", "coach_all"}, "/api/live_start": {"offense_live", "defense_live", "coach_all"}, "/api/live_decide": {"offense_live", "defense_live", "coach_all"},
    "/api/week_plan": {"offense_plan", "defense_plan", "coach_all"}, "/api/meeting_focus": {"offense_plan", "defense_plan", "coach_all"},
    "/api/day_plan_set": {"offense_plan", "defense_plan", "coach_all"}, "/api/day_plan_clear": {"offense_plan", "defense_plan", "coach_all"},
    "/api/day_next": {"offense_plan", "defense_plan", "coach_all"}, "/api/day_skip_to": {"offense_plan", "defense_plan", "coach_all"},
    "/api/sit_practice": {"offense_plan", "defense_plan", "coach_all"}, "/api/nh_practice": {"offense_plan", "coach_all"},
    "/api/team_settings": {"offense_plan", "defense_plan", "coach_all"}, "/api/playbook_choice": {"coach_all"}, "/api/playbook_quick": {"offense_live", "defense_live", "coach_all"}, "/api/playbook_save": {"offense_live", "defense_live", "coach_all"}, "/api/playbook_remove": {"offense_live", "defense_live", "coach_all"}, "/api/season_start_shift": {"coach_all"},
    "/api/week_training": {"offense_plan", "defense_plan", "coach_all"},                  # le côté que vous ne dirigez pas est ignoré (gameweek / week_days)
    "/api/training_camp_run": {"offense_plan", "coach_all"}, "/api/defense_camp_run": {"defense_plan", "coach_all"}, "/api/st_practice": {"coach_all"},
    "/api/training_focus": {"offense_dev", "defense_dev", "coach_all"},
    "/api/dev_focus_set": {"offense_dev", "defense_dev", "coach_all"}, "/api/dev_focus_many": {"offense_dev", "defense_dev", "coach_all"},
    "/api/captains_set": {"coach_all"}, "/api/locker_request": {"coach_all"}, "/api/team_building": {"coach_all"},
    "/api/staff_hire": {"staff_offense", "staff_defense", "staff_all"}, "/api/staff_fire": {"staff_offense", "staff_defense", "staff_all"},
    "/api/depth_youth": {"offense_lineup", "defense_lineup", "coach_all"}, "/api/team_speech": {"coach_all"},
    "/api/st_depth_set": {"coach_all"}, "/api/st_depth_reset": {"coach_all"},
    "/api/playbook_import": {"offense_plan", "defense_plan", "coach_all"}, "/api/playbook_check": {"offense_plan", "defense_plan", "coach_all"},
}
for _r in ("designer_save", "designer_delete", "designer_test", "designer_concept_save", "designer_concept_delete", "designer_formation_save", "designer_formation_delete", "designer_procedure_save", "designer_procedure_delete"):
    ROUTE_POWERS[f"/api/{_r}"] = {"offense_plan", "coach_all"}               # les jeux, concepts et formations se dessinent côté attaque
for _r in ("front", "coverage", "pressure"):
    for _s in ("save", "delete", "test"):
        ROUTE_POWERS[f"/api/{_r}_{_s}"] = {"defense_plan", "coach_all"}      # fronts, couvertures et pressions côté défense
ROUTE_POWERS["/api/press_answer"] = {"defense_live", "offense_live", "coach_all"}


def route_allowed(save, path, body=None):
    """(autorisé ?, message). Seulement en mode carrière : les routes de coach / GM dépendent des pouvoirs de l'échelon."""
    needed = ROUTE_POWERS.get(path)
    if path in ("/api/call_sheet_set", "/api/call_sheet_fill", "/api/call_sheet_auto"):                # une feuille par côté du ballon : chacun écrit la sienne
        needed = {"defense_live" if (body or {}).get("side") == "defense" else "offense_live", "coach_all"}
    if needed is None:
        return False, "This action is managed by your team's AI (outside your current responsibilities)."
    owned = powers_of(save)
    if not owned & needed:
        return False, "This action is not yet in your purview: level up to obtain it."
    side = SIDES.get(side_of(save), SIDES["offense"])
    if path in ("/api/depth_set", "/api/depth_reset") and "coach_all" not in owned:
        if (body or {}).get("position") not in side["positions"]:
            return False, f"As a {side['label'].lower()}, you only set the {'offense' if side['role'] == 'OC' else 'defense'}."
    if path == "/api/packages_set" and "coach_all" not in owned and (body or {}).get("side") != ("offense" if side["role"] == "OC" else "defense"):
        return False, f"As a {side['label'].lower()}, you only set the {'offense' if side['role'] == 'OC' else 'defense'}."
    if path in ("/api/staff_hire", "/api/staff_fire") and "staff_all" not in owned:
        if (body or {}).get("role") not in side["staff"]:
            return False, f"You only manage the {'offensive' if side['role'] == 'OC' else 'defensive'} staff."
    return True, ""


# ---------------------------------------------------------------- résultats de saison
def offense_stats(year, team, side="offense"):
    """(points par match, rang parmi les 32 équipes, moyenne de la ligue) d'après Games/{year}/season_results.csv : points marqués (attaque, rang 1 = le plus)
    ou points encaissés (défense, rang 1 = le moins)."""
    results = pd.read_csv(f"Games/{year}/season_results.csv")
    scored, games = {}, {}
    for home, away, hs, as_ in zip(results["Home"], results["Away"], results["Home_Score"], results["Away_Score"]):
        a, b = (hs, as_) if side == "offense" else (as_, hs)
        scored[home] = scored.get(home, 0) + a
        scored[away] = scored.get(away, 0) + b
        games[home] = games.get(home, 0) + 1
        games[away] = games.get(away, 0) + 1
    ppg = {t: scored[t] / games[t] for t in scored if games.get(t)}
    order = sorted(ppg, key=ppg.get, reverse=(side == "offense"))
    return float(ppg[team]), order.index(team) + 1, float(np.mean(list(ppg.values())))


def make_objectives(st, expected_wins, league_ppg=None):
    """Objectifs de secours, quand l'effectif n'est pas lisible (Game/goals.py fait foi). 3 objectifs de la saison : rang d'attaque (ou de défense), victoires, progression des points marqués (ou baisse des points encaissés)."""
    if LEVELS[LEVEL_INDEX[st.get("level", "oc1")]]["role"] in ("OC", "DC"):
        expected_wins = min(float(expected_wins), COORDINATOR_MAX_WINS)         # un coordinateur ne répond pas de tout le bilan de l'équipe
    last_rank = st.get("last_rank")
    target_rank = int(np.clip((last_rank if last_rank else 20) - 3, 3, 24))
    last_ppg = st.get("last_ppg") or league_ppg or 22.0
    if st.get("side") == "defense":
        goal = max(10.0, float(last_ppg) - 1.0)
        return [{"id": "points_rank", "label": f"Top defense {target_rank} points allowed", "target": target_rank},
                {"id": "wins", "label": f"At least {int(np.ceil(expected_wins))} wins", "target": float(expected_wins)},
                {"id": "ppg_gain", "label": f"Take in at most {goal:.1f} points per game", "target": round(goal, 2)}]
    return [{"id": "points_rank", "label": f"Top offense {target_rank} points scored", "target": target_rank},
            {"id": "wins", "label": f"At least {int(np.ceil(expected_wins))} wins", "target": float(expected_wins)},
            {"id": "ppg_gain", "label": f"Score at least {last_ppg + 1.0:.1f} points per game", "target": round(float(last_ppg) + 1.0, 2)}]


def check_objectives(objectives, ppg, rank, wins, side="offense", ranks=None):
    """`ranks` : {objectif du head coach: rang de l'équipe} (goals.rank_values). Un objectif déjà jugé (propriétaire) est gardé tel quel."""
    out = []
    for o in objectives:
        if "met" in o:
            out.append(o)
            continue
        if ranks and o["id"] in ranks:
            out.append({**o, "value": ranks[o["id"]], "met": bool(ranks[o["id"]] <= o["target"])})
            continue
        if o["id"] not in ("points_rank", "wins", "ppg_gain"):
            out.append({**o, "value": None, "met": False})
            continue
        value = {"points_rank": rank, "wins": wins, "ppg_gain": ppg}[o["id"]]
        lower_is_better = o["id"] == "points_rank" or (o["id"] == "ppg_gain" and side == "defense")
        met = value <= o["target"] if lower_is_better else value >= o["target"]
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
    role = LEVELS[i]["role"]
    if role not in ("OC", "DC") or i + 1 >= len(LEVELS) or LEVELS[i + 1]["role"] != role:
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
    coord = LEVELS[LEVEL_INDEX[level]]["role"]                    # « OC » ou « DC » (ou « HC »)
    if coord in ("OC", "DC") and rep >= OFFER_MIN_REPUTATION["OC"]:
        better = [t for t, w in sorted(standings_wins.items(), key=lambda kv: -kv[1]) if t != team and w > mine]
        for t in rng.permutation(better)[:2] if len(better) else []:
            offers.append({"kind": coord, "team": str(t), "role": coord, "label": f"{SIDES['offense' if coord == 'OC' else 'defense']['label']}, {t}"})
    if coord in ("OC", "DC") and level in HC_OFFER_LEVELS and rep >= OFFER_MIN_REPUTATION["HC"]:
        weak = [t for t in vacancies if t != team] or [t for t, w in sorted(standings_wins.items(), key=lambda kv: kv[1]) if t != team][:10]
        n = 1 + int(rep >= 75) + int(rep >= 90)
        for t in rng.permutation(weak)[:n] if len(weak) else []:
            offers.append({"kind": "HC", "team": str(t), "role": "HC", "label": f"Head coach of {t}"})
    if level == "hc" and st.get("seasons_as_hc", 0) >= HCGM_MIN_SEASONS_AS_HC and rep >= OFFER_MIN_REPUTATION["HCGM"]:
        offers.append({"kind": "HCGM", "team": team, "role": "HC", "label": f"Full power (head coach + GM) with the {team}"})
    for i, o in enumerate(offers):
        o["id"] = f"{year}-{i}"
        o["years"] = 3
        role = o["role"]
        o["salary"] = float(M.ask_salary(60 + 0.25 * (rep - 40), role, year))
        wins = standings_wins.get(o["team"])
        o["last_wins"] = None if wins is None else int(wins)
        o["expected_wins"] = None if wins is None else int(max(6, min(12, wins + 2)))      # ce que le propriétaire du club attend de vous
        o["expires"] = "until kickoff of the next season"
    return offers


START_OFFERS, FIRED_WORST, FIRED_BASE = 3, 0.25, 0.04      # offres de départ ; chance qu'une unité parmi les 8 pires, ou n'importe quelle autre, ait renvoyé son coordinateur


def start_offers(year, side="offense", rng=None, n=START_OFFERS):
    """
    Offres de départ du mode Carrière (au lieu de choisir son équipe) : les clubs qui ont renvoyé leur coordinateur à la fin de la saison précédente, avec
    la même règle que les licenciements de l'intersaison (Coaches/create_coaches.staff_firings) : l'unité parmi les 8 pires (25 %), les autres (4 %).
    Retourne des offres au format de `make_offers`, la plus pressante (la pire unité) d'abord ; `n` au moins, complétées par les plus mauvaises unités.
    """
    import os
    rng = rng or np.random.default_rng()
    role, label = SIDES[side]["role"], SIDES[side]["label"]
    path = f"Games/{int(year) - 1}/season_results.csv"
    tc = pd.read_csv("Coaches/team_coaches.csv")
    teams = sorted(set(tc[(tc["Position"] == role) & (tc["Coach"] != USER_COACH_ID)]["Team"]))
    pf, pa, wins = {}, {}, {}
    if os.path.exists(path):
        for r in pd.read_csv(path).itertuples():
            for t, a, b in ((r.Home, r.Home_Score, r.Away_Score), (r.Away, r.Away_Score, r.Home_Score)):
                pf[t], pa[t] = pf.get(t, 0) + a, pa.get(t, 0) + b
                wins[t] = wins.get(t, 0) + (1 if a > b else 0)
    score = {t: (pf.get(t, 0) if side == "offense" else -pa.get(t, 0)) for t in teams}          # plus bas = pire unité
    order = sorted(teams, key=lambda t: score[t])
    worst = set(order[:8]) if pf else set()
    fired = [t for t in order if rng.random() < (FIRED_WORST if t in worst else FIRED_BASE)]
    for t in order:
        if len(fired) >= n:
            break
        if t not in fired:
            fired.append(t)
    fired.sort(key=lambda t: score[t])
    unit = "offense" if side == "offense" else "defense"
    out = []
    for i, t in enumerate(fired[:max(n, 1)]):
        rank = order.index(t) + 1
        reason = f"They let their {label.lower()} go after the {'' if rank == 1 else '2nd-' if rank == 2 else '3rd-' if rank == 3 else f'{rank}th-'}worst {unit} in the league" if t in worst else f"They let their {label.lower()} go after last season"
        w = wins.get(t)
        out.append({"id": f"{year}-start-{i}", "kind": role, "team": str(t), "role": role, "label": f"{label}, {t}", "reason": reason, "years": 3,
                    "salary": float(M.ask_salary(60, role, year)), "last_wins": None if w is None else int(w),
                    "expected_wins": None if w is None else int(max(6, min(12, w + 2))), "expires": "until kickoff of the next season"})
    return out


def decline_offer(save, offer_id):
    """Refuse une offre (elle disparaît ; les autres restent valables jusqu'au début de la saison)."""
    from Game.core import write_save
    st = state_of(save)
    before = len(st.get("offers", []))
    st["offers"] = [o for o in st.get("offers", []) if o["id"] != offer_id]
    if len(st["offers"]) == before:
        raise ValueError("This offer no longer exists.")
    write_save(save)
    return {"ok": True, "offers": len(st["offers"])}


def apply_offer(save, offer_id, rng=None, years=None):
    """
    Accepte une offre : l'équipe change (même partie). Le coach quitte son poste (qui est repourvu par le marché IA), prend celui de l'offre (l'occupant
    rejoint le vivier). HCGM : même équipe, nouveaux pouvoirs. Retourne un résumé.
    """
    from Game import coach_hiring
    from Game.core import teams_info, write_save
    st = state_of(save)
    offer = next((o for o in st.get("offers", []) if o["id"] == offer_id), None)
    if offer is None:
        raise ValueError("This offer no longer exists.")
    year = int(save["year"])
    rng = rng or np.random.default_rng()
    if years is not None:                                         # durée choisie : plus court = salaire plus élevé (Game/job_market.TERM_PREMIUM)
        from Game import job_market
        opt = next((o for o in job_market.options(offer["salary"]) if o["years"] == int(years)), None)
        if opt is None:
            raise ValueError("Choose a contract length between 1 and 5 years.")
        offer = {**offer, "years": opt["years"], "salary": opt["salary"]}
    save["unemployed"] = False
    st.pop("start_choice", None)
    if offer["kind"] != "HCGM" and offer["team"] == save.get("team") and offer["role"] == LEVELS[LEVEL_INDEX[st["level"]]]["role"]:         # le club où l'on a été placé au départ : on garde sa place, on règle seulement le contrat
        tc = pd.read_csv(coach_hiring.TEAM_COACHES)
        mine = (tc["Coach"] == USER_COACH_ID) & (tc["Team"] == offer["team"])
        tc.loc[mine, "contract"], tc.loc[mine, "salary"] = offer["years"], offer["salary"]
        tc.to_csv(coach_hiring.TEAM_COACHES, index=False)
    elif offer["kind"] == "HCGM":
        st["level"] = "hcgm"
    else:
        old_team, old_role = save["team"], LEVELS[LEVEL_INDEX[st["level"]]]["role"]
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
    if st["level"] in ("hc", "hcgm"):
        from Game import staff as staff_mod
        staff_mod.open_window(save)                   # nouveau poste de HC / GM : on peut remanier le staff tout de suite
    st["history"].append({"year": year, "event": offer["label"]})
    write_save(save)
    return {"ok": True, "team": save["team"], "level": st["level"], "label": offer["label"]}


def take_job_after_firing(save, team):
    """Licencié : reprend le même rang (OC ou HC) chez `team`, parmi les clubs qui proposent un poste. Retourne le résumé de apply_offer."""
    st = state_of(save)
    role = LEVELS[LEVEL_INDEX[st["level"]]]["role"]
    year = int(save["year"])
    labels = {"OC": "Offensive coordinator", "DC": "Defensive coordinator", "HC": "Head coach"}
    st["offers"] = [{"id": f"{year}-fired", "kind": role, "team": team, "role": role, "years": 2, "label": f"{labels[role]}, {team}",
                     "salary": float(M.ask_salary(55 + 0.2 * (st["reputation"] - 40), role, year))}]
    return apply_offer(save, f"{year}-fired")


# ---------------------------------------------------------------- fin de saison
def start_season(save, expected_wins, league_ppg=None):
    """Objectifs de la nouvelle saison (appelé quand la saison démarre)."""
    st = state_of(save)
    if st is None:
        return None
    if st.get("offers"):                                      # les offres non acceptées expirent au début de la saison
        st["history"].append({"year": int(save["year"]), "event": f"{len(st['offers'])} Expired offer(s)"})
        st["offers"] = []
        st.pop("start_choice", None)
    from Game import goals, memories
    st.pop("hc_says", None)
    if level_of(save)["role"] == "HC":                        # head coach : il répond des objectifs du propriétaire
        st["objectives"] = [dict(g) for g in goals.owner_goals(expected_wins)]
        return st["objectives"]
    got = memories.safe(goals.for_coordinator, save, side_of(save))
    if got:
        st["objectives"], st["hc_says"], st["hc_name"] = got
    else:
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
    side = st.get("side", "offense")
    ppg, rank, league_ppg = offense_stats(year, team, side)
    from Game import goals, memories
    todo = st.get("objectives") or make_objectives(st, expected, league_ppg)
    if any(o["id"] in ("path", "division") for o in todo):
        todo = memories.safe(lambda: goals.check_owner(todo, goals.standing(year, team), stage)) or todo
    checked = check_objectives(todo, ppg, rank, wins, side, memories.safe(goals.rank_values, year, team) if any(o["id"] in goals.STATS for o in todo) else None)
    st["objectives"] = checked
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


def club_summary(team, side="offense"):
    """Aperçu de l'effectif d'un club qui propose un poste : son QB, ses meilleurs joueurs de votre côté du ballon et le niveau moyen de ses titulaires en attaque et en défense."""
    from Game import economy
    from Game.core import teams_info
    try:
        rt, notes = pd.read_csv("Rosters/roster_table.csv"), pd.read_csv("Players/all_players_ratings.csv")
    except OSError:
        return None
    names = teams_info()["Team"].tolist()
    if team not in names:
        return None
    squad = notes[notes["player_id"].isin(rt[rt["team"] == names.index(team)]["player"])].drop_duplicates("player_id").sort_values("grade", ascending=False)
    first = squad[squad.groupby("position").cumcount() < squad["position"].map(economy.STARTERS).fillna(1)]          # les titulaires
    if first.empty:
        return None
    off, dfn = first[first["position"].isin(OFFENSE_POSITIONS)], first[first["position"].isin(DEFENSE_POSITIONS)]
    clean = lambda r: {"name": " ".join(str(r["name"]).split()), "grade": round(float(r["grade"]), 1)}      # noqa: E731
    qb = off[off["position"] == "QB"]
    return {"qb": None if qb.empty else clean(qb.iloc[0]), "offense": round(float(off["grade"].mean()), 1) if len(off) else None, "defense": round(float(dfn["grade"].mean()), 1) if len(dfn) else None,
            "stars": [{**clean(r), "position": str(r["position"])} for _, r in (off if side == "offense" else dfn).head(4).iterrows()]}


def view(save):
    """Données de l'écran Carrière."""
    st = state_of(save)
    if st is None:
        return {"enabled": False}
    lv = level_of(save)
    i = LEVEL_INDEX[st["level"]]
    nxt = LEVELS[i + 1] if i + 1 < len(LEVELS) and LEVELS[i + 1]["role"] == lv["role"] else None
    return {"enabled": True, "side": side_of(save), "name": st["name"], "team": save.get("team"), "level": {"id": lv["id"], "label": lv["label"], "role": lv["role"]},
            "reputation": round(st["reputation"]), "objectives": st.get("objectives", []), "objectives_needed": OBJECTIVES_NEEDED,
            "powers": [{"id": p, "label": POWERS[p]} for p in POWERS if p in lv["powers"]],
            "locked": [{"id": p, "label": POWERS[p]} for p in POWERS if p not in lv["powers"] and (nxt is None or p in nxt["powers"])],
            "next": None if nxt is None else {"label": nxt["label"], "reputation": nxt["reputation"]},
            "start_choice": bool(st.get("start_choice")) and bool(st.get("offers")), "offers": [{**o, "club": club_summary(o["team"], side_of(save))} for o in st.get("offers", [])], "history": st.get("history", [])[-12:]}
