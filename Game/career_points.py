"""
Progression du joueur par son salaire.

Votre salaire (coach et / ou GM) se convertit en POINTS DE PROGRESSION, versés à chaque palier de la saison (fin de la saison régulière, fin des playoffs).
Vous les dépensez librement entre vos deux fiches : celle du coach (Coaches/coaches.csv, attributs de coach_model.ATTRS) et celle du GM (négociation, échanges).
Le coût d'un point augmente avec le niveau de l'attribut, et un plafond de points par saison empêche de tout monter d'un coup.

  objectifs de la saison remplis (Game/goals.py) : des points en plus, hors plafond, versés au bilan de fin de saison (award_goals) ;
  points d'une saison = salaire (M$) x POINTS_PER_MILLION, plafonné à SEASON_CAP, versé en deux paliers égaux ;
  elles achètent aussi les cases des arbres de compétences (Game/skill_tree.py) ;
  coût du point qui fait passer un attribut de v à v+1 : 1 + (v - 52) // 8  (1 jusqu'à 59, 2 à 60-67, 3 à 68-75, 4 à 76-83, 5 à 84+).
"""
import pandas as pd

POINTS_PER_MILLION = 1.6
SEASON_CAP = 14.0
PALIERS = {"regular": 0.5, "playoffs": 0.5}               # part des points de la saison versée à chaque palier
COACH_MAX, GM_MAX = 95, 90
GM_SKILLS = ("negotiation", "trading")
GM_SALARY_BASE, GM_SALARY_PER_POINT = 1_500_000.0, 45_000.0   # salaire de votre GM : 1,5 M$ à 50 de moyenne, +45 k$ par point de moyenne


def point_cost(value):
    """Points à payer pour passer un attribut de `value` à `value` + 1."""
    return int(1 + max(0, (int(value) - 52)) // 8)


def _state(save):
    return save.setdefault("career_points", {"banked": 0.0, "paid": [], "log": []})


def coach_salary(save):
    """Salaire annuel de votre coach (0 sans coach créé)."""
    from Game import coach_hiring
    from Game.oc_career import USER_COACH_ID
    try:
        tc = pd.read_csv(coach_hiring.TEAM_COACHES)
    except OSError:
        return 0.0
    mine = tc[tc["Coach"] == USER_COACH_ID]
    return float(mine["salary"].sum()) if len(mine) else 0.0


def gm_salary(save):
    """Salaire de votre GM, selon sa moyenne de compétences (0 si l'IA tient le rôle de GM)."""
    from Game import modes
    g = save.get("user_gm")
    if not g or not modes.controls_gm(save):
        return 0.0
    if g.get("salary") is not None:
        return float(g["salary"])                          # salaire du contrat signé (Game/job_market)
    avg = sum(float(g[k]) for k in GM_SKILLS) / len(GM_SKILLS)
    return float(max(0.0, GM_SALARY_BASE + GM_SALARY_PER_POINT * (avg - 50.0)))


def season_points(save):
    """Points qu'un salaire rapporte sur une saison complète (plafonnés)."""
    salary = coach_salary(save) + gm_salary(save)
    return float(min(SEASON_CAP, salary / 1e6 * POINTS_PER_MILLION))


def award(save, palier):
    """Verse les points d'un palier (idempotent : une seule fois par année et par palier). Retourne les points versés."""
    if palier not in PALIERS or not save.get("team"):
        return 0.0
    key = f"{save.get('year')}:{palier}"
    st = _state(save)
    if key in st["paid"]:
        return 0.0
    points = round(season_points(save) * PALIERS[palier], 2)
    st["paid"].append(key)
    st["banked"] = round(float(st["banked"]) + points, 2)
    st["log"].append({"year": save.get("year"), "palier": palier, "points": points})
    st["log"] = st["log"][-40:]
    if points > 0 and sheets(save):
        save.setdefault("notices", []).append({"year": int(save["year"]), "week": int(save.get("week") or 0), "text": f"Your salary earns you {points:.1f} progress points: spend them on the My Profile page."})
    return points


def award_goals(save, goals):
    """Objectifs de la saison remplis : des points en plus de ceux du salaire, hors plafond. Une seule fois par année. Retourne les points versés."""
    from Game import goals as G
    key, st, points = f"{save.get('year')}:goals", _state(save), round(G.earned(goals), 2)
    if key in st["paid"] or not goals:
        return 0.0
    st["paid"].append(key)
    if points <= 0:
        return 0.0
    st["banked"] = round(float(st["banked"]) + points, 2)
    met = sum(1 for g in goals if g.get("met"))
    st["log"] = (st["log"] + [{"year": save.get("year"), "palier": "goals", "points": points, "met": met, "of": len(goals)}])[-40:]
    if sheets(save):
        save.setdefault("notices", []).append({"year": int(save["year"]), "week": int(save.get("week") or 0), "text": f"{met} of your {len(goals)} season goals met: {points:g} more progress point{'s' if points != 1 else ''} (My Profile page)."})
    return points


def ready(save):
    """Points à dépenser : le nombre entier disponible s'il suffit à monter au moins un attribut, sinon 0 (pastille du menu)."""
    bank = float((save.get("career_points") or {}).get("banked", 0.0))
    if bank < 1 or not save.get("team"):
        return 0
    caps = {"coach": COACH_MAX, "gm": GM_MAX}
    from Game import skill_tree
    return int(bank) if skill_tree.affordable(save) or any(v < caps[s] and point_cost(v) <= bank for s, attrs in sheets(save).items() for v in attrs.values()) else 0


def _coach_row():
    from Game import coach_hiring
    from Game.oc_career import USER_COACH_ID
    df = pd.read_csv(coach_hiring.COACHES)
    idx = df.index[df["coach_id"] == USER_COACH_ID]
    return df, (idx[0] if len(idx) else None)


def coach_name():
    df, i = _coach_row()
    return None if i is None or "name" not in df.columns else str(df.at[i, "name"])


def sheets(save):
    """Vos fiches modifiables : {"coach": {attribut: valeur}, "gm": {compétence: valeur}} (une fiche absente n'apparaît pas)."""
    from Coaches import coach_model as M
    from Game import modes
    out = {}
    df, i = _coach_row()
    if i is not None:
        out["coach"] = {a: int(df.at[i, a]) for a in M.ATTRS}
    g = save.get("user_gm")
    if g and modes.controls_gm(save):
        out["gm"] = {k: int(g[k]) for k in GM_SKILLS}
    return out


def view(save):
    st = _state(save)
    sh = sheets(save)
    caps = {"coach": COACH_MAX, "gm": GM_MAX}
    contract = save.get("user_contract") or {}
    who = (save.get("career_mode") or {}).get("name") or (save.get("user_gm") or {}).get("name") or coach_name()
    return {"name": who, "team": save.get("team"), "ready": ready(save), "contract": {"role": contract.get("role"), "years_left": contract.get("years_left")} if contract.get("team") == save.get("team") else None,
            "per_million": POINTS_PER_MILLION, "banked": round(float(st["banked"]), 2), "season_points": round(season_points(save), 2), "season_cap": SEASON_CAP,
            "salary": {"coach": coach_salary(save), "gm": gm_salary(save)}, "log": st["log"][-8:],
            "sheets": {s: [{"attribute": a, "value": v, "cost": point_cost(v) if v < caps[s] else None, "max": caps[s]} for a, v in attrs.items()]
                       for s, attrs in sh.items()}}


def spend(save, sheet, attribute, steps=1):
    """Dépense des points pour monter un attribut de `steps` niveaux (un niveau après l'autre, au coût croissant). Retourne la nouvelle vue."""
    steps = int(steps)
    if steps < 1:
        raise ValueError("Nothing to spend.")
    sh = sheets(save)
    if sheet not in sh or attribute not in sh[sheet]:
        raise ValueError("This attribute cannot be improved in your current role.")
    cap = COACH_MAX if sheet == "coach" else GM_MAX
    st = _state(save)
    value, bank, paid = sh[sheet][attribute], float(st["banked"]), 0
    for _ in range(steps):
        if value >= cap:
            raise ValueError(f"{attribute} is already at its maximum.")
        cost = point_cost(value)
        if bank < cost:
            if not paid:
                raise ValueError(f"Not enough points: {cost} needed, {bank:.1f} available.")
            break
        bank -= cost
        paid += cost
        value += 1
    if sheet == "coach":
        df, i = _coach_row()
        df.at[i, attribute] = value
        pot = "pot_" + attribute
        if pot in df.columns and float(df.at[i, pot]) < value:
            df.at[i, pot] = value
        from Game import coach_hiring
        df.to_csv(coach_hiring.COACHES, index=False)
    else:
        save["user_gm"][attribute] = int(value)
    st["banked"] = round(bank, 2)
    st["log"].append({"year": save.get("year"), "spent": paid, "attribute": attribute, "value": int(value)})
    st["log"] = st["log"][-40:]
    from Game.core import write_save
    write_save(save)
    return view(save)
