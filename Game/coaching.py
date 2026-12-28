"""
Effets des staffs en cours de saison (logique pure + remplacement d'entraîneur).

  * guérison : le head coach (discipline, cohésion) fait varier la durée des blessures de ~±15 % ;
  * forme : le coordinateur (OC pour l'attaque, DC pour la défense) selon son jeu d'appel, ±1,5 point de forme par écart-type ;
  * schéma : un schéma favorise certains postes ; ses titulaires bien notés gagnent en forme, les mal notés en perdent ;
  * remplacement : à mi-saison une équipe IA qui a perdu presque tous ses matchs renvoie son head coach, remplacé par un
    coach libre (hors des staffs).
"""
import numpy as np
import pandas as pd

MEAN, STD = 70.0, 17.0
SCHEME_POSITIONS = {"Vertical Passing": {"QB", "WR"}, "West Coast": {"QB", "TE", "RB"}, "Power Running": {"RB", "FB", "OL", "TE"},
                    "Option": {"QB", "RB"}, "Cover 3": {"S", "CB"}, "Man to Man": {"CB"}, "Cover 2/4": {"S", "LB"},
                    "Heavy Blitz": {"DL", "LB"}, "Custom": set(),
                    # modèle complet des coachs (Coaches/coach_model.py)
                    "Air Coryell": {"QB", "WR"}, "Air Raid / Spread": {"QB", "WR"}, "Erhardt-Perkins": {"QB", "TE"},
                    "Wide Zone (Shanahan)": {"RB", "FB", "OL"}, "Power Run": {"RB", "FB", "OL", "TE"}, "Option / RPO": {"QB", "RB"}, "Ruel Offense": {"TE", "RB", "FB"},
                    "4-3 Under": {"DL", "LB"}, "3-4 Base": {"DL", "LB"}, "Tampa 2": {"S", "LB"}, "Cover 3 (Seattle)": {"S", "CB"},
                    "Fangio (Cover 6)": {"S", "CB"}, "Press Man": {"CB"}, "46 Pressure": {"DL", "LB"}, "Multiple (Hybrid)": set(), "Zone Blitz (LeBeau)": {"DL", "LB"}}
OFFENSE = {"QB", "RB", "FB", "WR", "TE", "OL"}
REPLACEMENT_WEEK = 9
FIRING_WIN_PCT = 0.20


def _z(value):
    return 0.0 if value is None or pd.isna(value) else (float(value) - MEAN) / STD


def staff_profiles(team_coaches, coaches):
    """{équipe: {"recovery": facteur de durée des blessures, "oc": z jeu d'appel, "dc": z, "scheme_oc", "scheme_dc"}}."""
    c = {r["coach_id"]: r for r in coaches.drop_duplicates("coach_id").to_dict("records")}
    out = {}
    for team, g in team_coaches.groupby("Team"):
        by = {position: c[coach] for position, coach in zip(g["Position"], g["Coach"]) if coach in c}
        hc = by.get("HC")
        med = 0.0 if hc is None else (_z(hc["discipline"]) + _z(hc["team_chemistry"])) / 2
        oc, dc = by.get("OC"), by.get("DC")
        physio = by.get("PHYSIO")
        recovery = float(np.clip(1.0 - 0.08 * med, 0.8, 1.2))
        risk = 1.0
        if physio is not None:                                   # le physio : guérison plus rapide, moins de blessures, moral
            recovery = float(np.clip(recovery * (1.0 - 0.10 * _z(physio["recovery"])), 0.7, 1.3))
            risk = float(np.clip(1.0 - 0.12 * _z(physio["injury_prevention"]), 0.75, 1.25))
        chem = [_z(hc["team_chemistry"])] if hc is not None else []
        if physio is not None:
            chem.append(_z(physio["team_chemistry"]) * 0.5)
        teach = [float(by[r]["teaching"]) for r in ("HC", "OC", "DC") if r in by and "teaching" in by[r] and not pd.isna(by[r]["teaching"])]
        aggr = float(hc["aggressiveness"]) if hc is not None and "aggressiveness" in hc and not pd.isna(hc["aggressiveness"]) else 50.0
        gp = lambda c: float(c["gameplanning"]) if c is not None and "gameplanning" in c and not pd.isna(c["gameplanning"]) else MEAN
        pc = lambda c: float(c["play_calling"]) if c is not None and "play_calling" in c and not pd.isna(c["play_calling"]) else MEAN
        from FootballEngine import gameplan
        days = gameplan.ai_training_days(gameplan.plan_quality(gp(oc), pc(oc), gp(dc), gp(hc)))       # la semaine d'entraînement du staff IA, avec son risque de blessure
        out[team] = {"training_intensity": 1.0 + 0.15 * days, "hc_aggressiveness": aggr, "recovery": recovery, "injury_risk": risk, "chemistry": float(np.mean(chem)) if chem else 0.0,
                     "teaching": float(np.mean(teach)) if teach else MEAN,
                     "oc": _z(oc["play_calling"]) if oc is not None else 0.0, "dc": _z(dc["play_calling"]) if dc is not None else 0.0,
                     "scheme_oc": oc["scheme"] if oc is not None else "Custom", "scheme_dc": dc["scheme"] if dc is not None else "Custom"}
    return out


LEARNING_GAMES = 4                 # les premiers matchs d'une saison : le playbook s'apprend
LEARNING_PENALTY = 1.2             # points de forme perdus par match restant à apprendre pour un staff au teaching nul
CHEMISTRY_POINTS = 1.2


def learning_penalty(profile, games_played):
    """
    Points de forme perdus en début de saison tant que le playbook n'est pas appris ; un staff au teaching élevé l'apprend plus vite.
    Plus appliqué à la forme : l'apprentissage du playbook est désormais modélisé joueur par joueur (Game/playbook_learning.py).
    """
    if not profile or games_played >= LEARNING_GAMES:
        return 0.0
    teaching = float(np.clip(profile.get("teaching", MEAN) / 100.0, 0.0, 1.0))
    return float((LEARNING_GAMES - games_played) * LEARNING_PENALTY * (1.0 - teaching))


def form_bonus(profile, position, player_z):
    """Points de forme ajoutés à la performance hebdomadaire d'un titulaire (coordinateur + adéquation au schéma)."""
    if not profile:
        return 0.0
    offense = position in OFFENSE
    bonus = 1.5 * (profile["oc"] if offense else profile["dc"])
    bonus += CHEMISTRY_POINTS * profile.get("chemistry", 0.0)
    bonus += profile.get("practice_off", 0.0) if offense else profile.get("practice_def", 0.0)
    if player_z > 0 and position in profile.get("plan_positions", ()):
        bonus += PLAN_BONUS
    scheme = profile["scheme_oc"] if offense else profile["scheme_dc"]
    if position in SCHEME_POSITIONS.get(scheme, ()):
        bonus += 2.0 if player_z > 0.5 else (-1.5 if player_z < -0.5 else 0.0)
    return float(bonus)


def injury_duration(profile, weeks):
    """Durée d'une nouvelle blessure après effet du staff médical (au moins 1 semaine)."""
    if not profile or weeks <= 0:
        return weeks
    return max(1, int(round(weeks * profile["recovery"])))


def replacement_candidates(wins, losses, week):
    """Équipes qui renvoient leur head coach à mi-saison : bilan très négatif après REPLACEMENT_WEEK semaines."""
    if week != REPLACEMENT_WEEK:
        return []
    return [t for t in wins if wins[t] + losses.get(t, 0) > 0 and wins[t] / (wins[t] + losses.get(t, 0)) <= FIRING_WIN_PCT]


def replace_head_coach(team_coaches, coaches, team, rng):
    """Remplace le HC de `team` par un coach libre bien noté en discipline/cohésion. Retourne (team_coaches, ancien, nouveau)."""
    tc = team_coaches.copy()
    free = coaches[~coaches["coach_id"].isin(tc["Coach"])]
    if free.empty:
        return tc, None, None
    pool = free.assign(score=(free["discipline"] + free["team_chemistry"]) / 2).sort_values("score", ascending=False).head(15)
    new = pool.iloc[int(rng.integers(0, len(pool)))]
    row = (tc["Team"] == team) & (tc["Position"] == "HC")
    old = tc.loc[row, "Coach"].iloc[0]
    tc.loc[row, "Coach"] = new["coach_id"]
    tc.loc[row, "contract"] = 3
    return tc, old, new["coach_id"]


# --- Semaine de match : plan de match du lundi et entraînements du mardi au vendredi (vous seulement)
PRACTICE = {"balanced": {"label": "Balanced", "off": 0.5, "def": 0.5, "recovery": 1.0},
            "offense": {"label": "Offense", "off": 2.0, "def": -1.0, "recovery": 1.0},
            "defense": {"label": "Defense", "off": -1.0, "def": 2.0, "recovery": 1.0},
            "recovery": {"label": "Recovery", "off": -0.5, "def": -0.5, "recovery": 0.75}}
GAME_PLANS = {"balanced": {"label": "Balanced", "positions": set()},
              "pass": {"label": "Air game", "positions": {"QB", "WR", "TE"}},
              "run": {"label": "Ground game", "positions": {"RB", "OL", "TE"}}}
PLAN_BONUS = 1.5


def week_plan_options():
    return {"practice": [{"id": k, "label": v["label"]} for k, v in PRACTICE.items()],
            "plan": [{"id": k, "label": v["label"]} for k, v in GAME_PLANS.items()]}


def with_week_plan(profile, plan):
    """Profil d'équipe ajusté par le plan de la semaine {"practice": ..., "plan": ...} (None = inchangé)."""
    if not plan:
        return profile
    base = dict(profile) if profile else {"recovery": 1.0, "oc": 0.0, "dc": 0.0, "scheme_oc": "Custom", "scheme_dc": "Custom"}
    p = PRACTICE.get(plan.get("practice"), PRACTICE["balanced"])
    base["practice_off"], base["practice_def"] = p["off"], p["def"]
    base["recovery"] = base.get("recovery", 1.0) * p["recovery"]
    base["plan_positions"] = GAME_PLANS.get(plan.get("plan"), GAME_PLANS["balanced"])["positions"]
    return base
