"""
Votre staff d'entraîneurs : consulter, licencier, embaucher (head coach, coordinateurs, coachs de poste, coordinateur ST).

Un poste doit être vacant pour être pourvu (licenciez d'abord). Pendant la phase « Coachs », l'embauche passe par les offres du
marché (Game/coach_hiring.py) ; le reste de l'intersaison, l'embauche directe coûte 10 % au-dessus du salaire demandé et le coach
accepte selon sa motivation (argent, niveau de l'équipe, philosophie, sécurité). Un coach déjà dans votre staff peut cumuler un
second poste (malus sur le poste inférieur, 40 % du salaire demandé en plus). Budget de staff limité. Changements possibles hors
saison régulière.
"""
import os

import numpy as np
import pandas as pd

from Coaches import coach_market as CM
from Coaches import coach_model as M
from Game import coach_grades, coach_hiring

ROLES = ["HC", "OC", "DC", "QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB", "ST", "SCOUT", "PHYSIO"]
ROLE_LABELS = {"HC": "Head coach", "OC": "Offensive coordinator", "DC": "Defensive coordinator", "ST": "Special Teams Coordinator",
               "QB": "QB Coach", "RB": "RB Coach", "WR": "WR Coach", "TE": "TE Coach", "OL": "OL Coach", "DL": "DL Coach",
               "LB": "LB Coach", "DB": "DB Coach", "SCOUT": "Scout", "PHYSIO": "Physio"}
OPEN_PHASES = ("coach_hiring", "resign", "free_agency", "draft", "preseason", "season_done")
TEAM_COACHES, COACHES = "Coaches/team_coaches.csv", "Coaches/coaches.csv"
SHOWN = ["team_chemistry", "play_calling", "gameplanning", "discipline", "teaching", "player_developpement"]


def open_window(save):
    """Nouvelle équipe ou nouveau poste (HC / GM) : le staff reste modifiable jusqu'à la fin de l'année en cours, même en saison."""
    save["staff_window"] = {"team": save.get("team"), "year": save.get("year")}


def staff_open(save):
    w = save.get("staff_window") or {}
    if w and w.get("team") == save.get("team") and w.get("year") == save.get("year") and save.get("phase") != "setup":
        return True
    return save.get("phase") in OPEN_PHASES


DIRECT_PREMIUM = 1.10
DIRECT_YEARS = 3


def _load(save):
    coaches, tc = coach_hiring.load_all(int(save["year"]))
    return coaches, tc, tc[tc["Team"] == save["team"]]


def _roles_of(mine, coach_id):
    return list(mine[mine["Coach"] == coach_id]["Position"])


def _row(c, role, mine, contract=None, salary=None):
    held = [r for r in _roles_of(mine, c["coach_id"]) if r != role]
    primary, secondary = c["position"], (c["secondary position"] if isinstance(c["secondary position"], str) else "")
    from Coaches import coach_legends
    out = {"coach_id": c["coach_id"], "name": c["name"], "legend": coach_legends.public(c["coach_id"]), "age": int(c["age"]), "position": primary, "secondary": secondary,
           "scheme": c["scheme"], "rating": round(M.fit_rating(c, role, primary, secondary, held), 1), "other_roles": held,
           "former_player": bool(c.get("played_pro")), "motivation": M.MOTIVATION_LABELS.get(c.get("motivation"), "")}
    if role == "SCOUT":
        out.update(coach_hiring.scout_fields(c))
    elif role == "PHYSIO":
        out.update(coach_hiring.physio_fields(c))
    else:
        out.update({"attrs": {a: int(c[a]) for a in SHOWN}, "potentials": {a: int(c["pot_" + a]) for a in SHOWN},
                    "philosophy": {p: int(c[p]) for p in M.PHILOSOPHY}})
    if contract is not None:
        out["contract"] = int(contract)
    if salary is not None:
        out["salary"] = float(salary)
    return out


def _reference(coaches, mine):
    hc = mine[mine["Position"] == "HC"]
    if hc.empty:
        return None
    m = coaches[coaches["coach_id"] == hc.iloc[0]["Coach"]]
    return None if m.empty else m.iloc[0]


def staff_view(save):
    coaches, tc, mine = _load(save)
    by_id = coaches.drop_duplicates("coach_id").set_index("coach_id", drop=False)
    curve = coach_grades.Curve(coaches, tc)
    rows = []
    for role in ROLES:
        r = mine[mine["Position"] == role]
        entry = {"role": role, "label": ROLE_LABELS[role], "coach": None}
        if len(r) and r.iloc[0]["Coach"] in by_id.index:
            entry["coach"] = curve.mark(_row(by_id.loc[r.iloc[0]["Coach"]], role, mine, r.iloc[0]["contract"], r.iloc[0]["salary"]), role)
        rows.append(entry)
    year = int(save["year"])
    from Teams import coach_philosophy
    return {"recruiting": coach_philosophy.describe(save["team"]), "open": staff_open(save), "market": save.get("phase") == "coach_hiring", "team": save["team"], "roles": rows,
            "payroll": float(mine["salary"].sum()), "budget": coach_hiring.budget_of(save), "severance": float(save.get("staff_severance", 0.0)),
            "reason": "" if staff_open(save) else "The staff changes outside the regular season (after the season, until pre-season)."}


def _last_season(save):
    """(victoires de votre équipe, 8 pires attaques, 8 pires défenses) de la saison qui vient de se terminer ; vides si les résultats manquent."""
    path = f"Games/{int(save['year']) - 1}/season_results.csv"
    stand = f"Games/{int(save['year']) - 1}/season_standings.csv"
    if not os.path.exists(path):
        return None, set(), set()
    res = pd.read_csv(path)
    pf, pa = {}, {}
    for r in res.itertuples():
        pf[r.Home], pa[r.Home] = pf.get(r.Home, 0) + r.Home_Score, pa.get(r.Home, 0) + r.Away_Score
        pf[r.Away], pa[r.Away] = pf.get(r.Away, 0) + r.Away_Score, pa.get(r.Away, 0) + r.Home_Score
    wins = None
    if os.path.exists(stand):
        st = pd.read_csv(stand).set_index("Team")
        if save["team"] in st.index:
            wins = int(st.loc[save["team"], "Wins"])
    return wins, set(sorted(pf, key=pf.get)[:8]), set(sorted(pa, key=pa.get, reverse=True)[:8])


WEAK_SHARE = 0.25            # parmi les 25 % les plus faibles de la ligue à ce poste : le staff conseille de le remplacer


def firing_review(save):
    """
    Étape « Licenciements » (avant le marché des coachs) : chaque membre de votre staff avec sa note, son contrat, l'indemnité s'il part (la moitié des années restantes)
    et un conseil : bilan de la saison (head coach, attaque / défense) et niveau par rapport aux autres staffs de la ligue.
    """
    coaches, tc, mine = _load(save)
    by_id = coaches.drop_duplicates("coach_id").set_index("coach_id", drop=False)
    league = {}
    for _, r in tc.iterrows():
        if r["Coach"] in by_id.index and r["Position"] in ROLES:
            c = by_id.loc[r["Coach"]]
            sec = c["secondary position"] if isinstance(c["secondary position"], str) else ""
            league.setdefault(r["Position"], []).append(M.fit_rating(c, r["Position"], c["position"], sec))
    wins, bad_off, bad_def = _last_season(save)
    team = save["team"]
    out = []
    for entry in staff_view(save)["roles"]:
        c = entry["coach"]
        if not c:
            continue
        role = entry["role"]
        scores = np.array(league.get(role, [c["rating"]]))
        rank = float((scores < c["rating"]).mean())
        reasons = []
        if rank < WEAK_SHARE:
            reasons.append(f"among the {round(WEAK_SHARE * 100)}% of the weakest in the league at this position")
        if role == "HC" and wins is not None and wins <= 6:
            reasons.append(f"only {wins} win{'s' if wins != 1 else ''} last season")
        if role == "OC" and team in bad_off:
            reasons.append("one of the league's 8 worst offenses")
        if role == "DC" and team in bad_def:
            reasons.append("one of the league's 8 worst defenses")
        owed = 0.5 * float(c.get("salary") or 0) * max(0, int(c.get("contract") or 1) - 1)
        out.append({"role": role, "label": entry["label"], "name": c["name"], "rating": c["rating"], "letter": c["letters"]["rating"], "percentile": round(rank * 100), "contract": c.get("contract"),
                    "salary": c.get("salary"), "severance": owed, "advice": "fire" if reasons else "keep", "reasons": reasons})
    return out


def candidates(save, role, search=None, limit=40):
    if role not in ROLES:
        raise ValueError("Unknown position.")
    coaches, tc, mine = _load(save)
    year = int(save["year"])
    hired_elsewhere = set(tc[tc["Team"] != save["team"]]["Coach"])
    pool = coaches[~coaches["coach_id"].isin(hired_elsewhere)]
    if search:
        pool = pool[pool["name"].str.contains(search, case=False, na=False)]
    appeal = coach_hiring.appeals(year).get(save["team"], 0.5)
    ref = _reference(coaches, mine)
    ours_ids = set(mine["Coach"])
    rows = []
    for _, c in pool.iterrows():
        if M.fit_multiplier(role, c["position"], c["secondary position"] if isinstance(c["secondary position"], str) else "") < 0:
            continue
        row = _row(c, role, mine)
        ours = c["coach_id"] in ours_ids
        ask = M.ask_salary(row["rating"], role, year)
        if ours:
            ok, why, price = True, "", CM.CUMUL_SHARE * ask
        else:
            price = ask * DIRECT_PREMIUM
            u = M.utility(c["motivation"], price, ask, DIRECT_YEARS, appeal, M.alignment(c, ref, role))
            ok = u >= M.reservation(row["rating"], 1)
            why = "" if ok else M.refusal_reason(c["motivation"])
        rows.append({**row, "in_staff": bool(ours), "willing": ok, "reason": why, "ask": ask, "price": float(round(price, -3))})
    rows.sort(key=lambda r: -r["rating"])
    curve = coach_grades.Curve(coaches, tc)
    for r in rows[:limit]:
        curve.mark(r, role)
    return {"role": role, "label": ROLE_LABELS[role], "appeal": round(appeal, 2), "players": rows[:limit]}


def fire_coach(save, role):
    if not staff_open(save):
        raise ValueError("The staff changes off the regular season (or right after taking a new team or job).")
    tc = pd.read_csv(TEAM_COACHES)
    mask = (tc["Team"] == save["team"]) & (tc["Position"] == role)
    if not mask.any():
        raise ValueError("This position is already vacant.")
    row = tc[mask].iloc[0]
    owed = 0.5 * float(row["salary"]) * max(0, int(row["contract"]) - 1) if "salary" in tc.columns else 0.0       # moitié des années restantes
    save["staff_severance"] = float(save.get("staff_severance", 0.0)) + owed
    tc[~mask].to_csv(TEAM_COACHES, index=False)
    from Game import memories, pressroom
    co = pd.read_csv("Coaches/coaches.csv", usecols=["coach_id", "name"])
    who = co[co["coach_id"] == row["Coach"]]["name"]
    asked = memories.safe(pressroom.on_firing, save, role, row["Coach"], who.iloc[0] if len(who) else role, int(row["contract"]))      # la presse demande pourquoi
    if owed or asked:
        from Game.core import write_save
        write_save(save)
    if role == "SCOUT":
        coach_hiring.refresh_scouting(int(save["year"]), reevaluate=False)          # sans scout : niveau moyen
    elif role in ("HC", "OC", "DC"):
        _reevaluate()                                                               # la philosophie des évaluations suit le coordinateur, son poids celui du head coach
    return {"ok": True, "role": role, "severance": owed}


def _reevaluate():
    """Recalcule les évaluations des équipes (leur philosophie vient du playbook des OC / DC)."""
    import os
    if os.path.exists("Teams/team_players_evaluation.csv"):
        import Teams.team_players_eval as team_players_eval
        team_players_eval.main()


def hire_coach(save, role, coach_id, years):
    if not staff_open(save):
        raise ValueError("The staff changes off the regular season (or right after taking a new team or job).")
    if save.get("phase") == "coach_hiring":
        raise ValueError("During the Coach phase, hiring goes through market offers.")
    years = int(years)
    if not 1 <= years <= 5:
        raise ValueError("Duration between 1 and 5 years.")
    coaches, tc, mine = _load(save)
    if role not in ROLES:
        raise ValueError("Unknown position.")
    if (mine["Position"] == role).any():
        raise ValueError("This position is occupied: fire the starter first.")
    match = coaches[coaches["coach_id"] == coach_id]
    if match.empty:
        raise ValueError("Unknown coach.")
    if coach_id in set(tc[tc["Team"] != save["team"]]["Coach"]):
        raise ValueError("This coach is under contract with another team.")
    c = match.iloc[0]
    row = _row(c, role, mine)
    ask = M.ask_salary(row["rating"], role, int(save["year"]))
    ours = coach_id in set(mine["Coach"])
    price = CM.CUMUL_SHARE * ask if ours else ask * DIRECT_PREMIUM
    if float(mine["salary"].sum()) + price > coach_hiring.budget_of(save):
        return {"accepted": False, "reason": "Staff budget exceeded."}
    if not ours:
        u = M.utility(c["motivation"], price, ask, years, coach_hiring.appeals(int(save["year"])).get(save["team"], 0.5),
                      M.alignment(c, _reference(coaches, mine), role))
        if u < M.reservation(row["rating"], 1):
            return {"accepted": False, "reason": f"{c['name']} {M.refusal_reason(c['motivation'])}."}
    tc = pd.concat([tc, pd.DataFrame([[save["team"], role, coach_id, years, float(round(price, -3))]], columns=["Team", "Position", "Coach", "contract", "salary"])],
                   ignore_index=True)
    tc.to_csv(TEAM_COACHES, index=False)
    if role == "SCOUT":
        import os
        coach_hiring.refresh_scouting(int(save["year"]), reevaluate=os.path.exists("Teams/team_players_evaluation.csv"))
    elif role in ("HC", "OC", "DC"):
        _reevaluate()
    return {"accepted": True, "rating": row["rating"], "salary": float(round(price, -3))}
