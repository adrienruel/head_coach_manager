"""
GM adjoint : un poste de votre staff, recruté parmi les GM libres de la ligue (Teams/gms.csv, colonne Team vide).

Il complète VOTRE fiche de GM (négociation, échanges) : vos compétences effectives se rapprochent des siennes là où il vous dépasse
(ASSISTANT_SHARE de l'écart). Il a un contrat et un salaire, compté dans la masse salariale du staff, et quitte le pool de la ligue tant qu'il travaille pour vous.
Il n'a de sens que si vous tenez le rôle de GM (sinon le GM IA du club fait déjà ce travail).
"""
import pandas as pd

GMS_PATH = "Teams/gms.csv"
ASSISTANT_SHARE = 0.4                                     # part de l'avantage de l'adjoint sur votre fiche qui profite à votre GM
SALARY_BASE, SALARY_PER_POINT, SALARY_MIN = 600_000.0, 25_000.0, 300_000.0
POOL_SIZE = 8
MAX_YEARS = 4


def salary_for(gm):
    avg = (float(gm["negotiation"]) + float(gm["trading"])) / 2
    return float(round(max(SALARY_MIN, SALARY_BASE + SALARY_PER_POINT * (avg - 50.0)), -3))


def pool(limit=POOL_SIZE):
    """Meilleurs GM libres (par moyenne des deux compétences) avec leur salaire demandé."""
    try:
        df = pd.read_csv(GMS_PATH)
    except OSError:
        return []
    free = df[df["Team"].fillna("") == ""].copy()
    free["avg"] = (free["negotiation"] + free["trading"]) / 2
    out = []
    for r in free.sort_values("avg", ascending=False).head(limit).to_dict("records"):
        out.append({"gm_id": r["gm_id"], "name": r["name"], "age": int(r["age"]), "negotiation": int(r["negotiation"]), "trading": int(r["trading"]), "salary": salary_for(r)})
    return out


def current(save):
    return save.get("assistant_gm")


def can_hire(save):
    from Game import modes, staff
    return bool(modes.controls_gm(save) and staff.staff_open(save))


def view(save):
    return {"assistant": current(save), "pool": pool() if not current(save) else [], "can_hire": can_hire(save), "max_years": MAX_YEARS,
            "effective": {k: effective(save, k) for k in ("negotiation", "trading")} if save.get("user_gm") else None}


def effective(save, skill):
    """Votre compétence de GM avec l'aide de l'adjoint."""
    g = save.get("user_gm") or {}
    base = float(g.get(skill, 50))
    a = current(save)
    return base + ASSISTANT_SHARE * max(0.0, float(a[skill]) - base) if a else base


def hire(save, gm_id, years=2):
    from Game.core import write_save
    years = int(years)
    if not 1 <= years <= MAX_YEARS:
        raise ValueError(f"Contract between 1 and {MAX_YEARS} years.")
    if not can_hire(save):
        raise ValueError("You can hire an assistant GM only when you run the GM role and the staff is open.")
    if current(save):
        raise ValueError("You already have an assistant GM: release him first.")
    df = pd.read_csv(GMS_PATH)
    row = df[(df["gm_id"] == gm_id) & (df["Team"].fillna("") == "")]
    if row.empty:
        raise ValueError("This GM is no longer available.")
    r = row.iloc[0].to_dict()
    save["assistant_gm"] = {"gm_id": r["gm_id"], "name": r["name"], "age": int(r["age"]), "negotiation": int(r["negotiation"]), "trading": int(r["trading"]),
                            "salary": salary_for(r), "years_left": years}
    df[df["gm_id"] != gm_id].to_csv(GMS_PATH, index=False)         # il quitte le pool de la ligue
    write_save(save)
    return view(save)


def release(save):
    """Vous le remerciez : indemnité de la moitié des années restantes."""
    from Game import staff
    from Game.core import write_save
    a = current(save)
    if not a:
        raise ValueError("No assistant GM.")
    if not staff.staff_open(save):
        raise ValueError("The staff changes outside the regular season.")
    save["staff_severance"] = float(save.get("staff_severance", 0.0)) + 0.5 * a["salary"] * max(0, int(a["years_left"]) - 1)
    save["assistant_gm"] = None
    write_save(save)
    return view(save)


def advance_year(save):
    """Chaque saison : un an de contrat en moins ; à terme il repart."""
    a = current(save)
    if not a:
        return
    a["years_left"] = int(a["years_left"]) - 1
    if a["years_left"] <= 0:
        save["assistant_gm"] = None


def payroll(save):
    a = current(save)
    return float(a["salary"]) if a else 0.0
