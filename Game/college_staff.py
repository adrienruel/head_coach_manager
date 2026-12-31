"""
Les universités et le staff de la ligue (Coaches/college_staff.csv : coach_id, university, since).

- Chaque intersaison, des universités débauchent des coachs de la ligue (jamais un head coach) : un coach de bonne note part plus souvent ; le poste devient vacant et
  le coach passe à l'université. Pour VOTRE staff, l'offre vous est soumise (le retenir coûte +25 %, comme une débauche entre équipes).
- Un coach à l'université n'est pas libre pour l'IA. Il peut revenir sur le marché (un coach sur 2,5 par an en moyenne) ; en attendant, VOUS pouvez le débaucher
  (marché des coachs, mention « university », salaire demandé +10 %) s'il n'est pas parti cette saison.
- Cela renouvelle les staffs de la ligue au-delà du recyclage entre équipes (la persistance des staffs était trop forte).
"""
import os

import numpy as np
import pandas as pd

from Coaches import coach_model as M

PATH = "Coaches/college_staff.csv"
COLUMNS = ["coach_id", "university", "since"]
POACHABLE_ROLES = ("OC", "DC", "ST", "QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB")      # jamais le head coach (ni scouts et physios)
LEAVE_BASE, LEAVE_SLOPE, LEAVE_MAX = 0.02, 0.005, 0.12        # chance annuelle qu'une université débauche un coach : 2 % + 0,5 point par point de note au-dessus de 60
RETURN_CHANCE = 0.4                                            # chance annuelle qu'un coach à l'université revienne sur le marché (à partir de la saison suivante)
PREMIUM = 1.10                                                 # salaire minimal demandé par un coach qu'on débauche d'une université
SEED = 30
OFFER_YEARS = 3


def load():
    if not os.path.exists(PATH):
        return pd.DataFrame(columns=COLUMNS)
    df = pd.read_csv(PATH)
    return df if len(df) else pd.DataFrame(columns=COLUMNS)


def ids():
    return set(load()["coach_id"])


def at_college():
    """{coach_id: (université, saison de départ)}."""
    df = load()
    return {r.coach_id: (r.university, int(r.since)) for r in df.itertuples()}


def _universities():
    path = "Draft/colleges.csv"
    if os.path.exists(path):
        df = pd.read_csv(path)
        return df["college"].tolist(), (df["coaching"].clip(lower=1).astype(float).tolist() if "coaching" in df.columns else None)
    return ["State University"], None


def _pick_university(rng):
    names, weights = _universities()
    if weights:
        w = np.array(weights, dtype=float)
        return str(rng.choice(names, p=w / w.sum()))
    return str(rng.choice(names))


def _rating(c, role):
    sec = c["secondary position"] if isinstance(c["secondary position"], str) else ""
    return float(M.fit_rating(c, role, c["position"], sec))


def hired(coach_ids):
    """Des coachs sont embauchés par une équipe : ils quittent l'université."""
    df = load()
    if df.empty or not len(coach_ids):
        return
    keep = df[~df["coach_id"].isin(set(coach_ids))]
    if len(keep) != len(df):
        keep.to_csv(PATH, index=False)


def add(rows):
    df = load()
    new = pd.DataFrame(rows, columns=COLUMNS)
    pd.concat([df, new], ignore_index=True).drop_duplicates("coach_id", keep="last").to_csv(PATH, index=False)


def seed(year, coaches, tc, rng):
    """Première fois : quelques coachs sans équipe sont déjà à l'université (jeunes ou en milieu de carrière)."""
    if os.path.exists(PATH):
        return
    free = coaches[~coaches["coach_id"].isin(set(tc["Coach"])) & (coaches["age"].between(32, 58))]
    free = free[free["coach_id"].astype(str).str.startswith("COACH-") & (free["coach_id"] != "COACH-USER")]
    pick = free.sample(min(SEED, len(free)), random_state=int(rng.integers(0, 2**31 - 1))) if len(free) else free
    add([[cid, _pick_university(rng), int(year) - 1] for cid in pick["coach_id"]])
    if not os.path.exists(PATH):
        pd.DataFrame(columns=COLUMNS).to_csv(PATH, index=False)


def offseason(year, coaches, tc, user_team=None, rng=None, units=None):
    """
    Avant le marché : certains coachs reviennent du monde universitaire, puis des universités débauchent des coachs de la ligue.
    `coaches` / `tc` : coachs et staffs (Game.coach_hiring.load_all) ; `tc` n'est pas modifié ici. Retourne (offres pour votre staff, départs entre équipes IA, coachs retirés de tc).
    Les départs de coachs de VOTRE équipe attendent votre réponse (offres) ; ceux des équipes IA sont immédiats.
    """
    rng = rng or np.random.default_rng()
    seed(year, coaches, tc, rng)
    df = load()
    if len(df):                                             # retours sur le marché libre (jamais la saison même du départ)
        back = [r.coach_id for r in df.itertuples() if int(r.since) < year and rng.random() < RETURN_CHANCE]
        hired(back)
    records = {r["coach_id"]: r for r in coaches.to_dict("records")}
    offers, left, removed = [], [], []
    rows = []
    for i, r in tc[tc["Position"].isin(POACHABLE_ROLES)].iterrows():
        cid = r["Coach"]
        if cid not in records or cid == "COACH-USER":
            continue
        rating = _rating(records[cid], r["Position"])
        heat = (units or {}).get((r["Team"], r["Position"]), (0.5, None))[0]                              # une grande attaque ou une grande défense fait la réputation de son coordinateur
        if rng.random() >= min(LEAVE_MAX, LEAVE_BASE + LEAVE_SLOPE * max(0.0, rating - 60.0)) * 2.0 * heat:
            continue
        university = _pick_university(rng)
        if r["Team"] == user_team:
            c = records[cid]
            offers.append({"coach_id": cid, "name": c["name"], "from_role": r["Position"], "to_role": r["Position"], "team": university, "college": True,
                           "rating": round(rating, 1), "old_rating": round(rating, 1), "salary": float(M.ask_salary(rating, r["Position"], year)) * 1.15,
                           "years": OFFER_YEARS, "current_salary": float(r["salary"]), "answer": None})
        else:
            rows.append([cid, university, int(year)])
            left.append({"coach_id": cid, "team": r["Team"], "role": r["Position"], "university": university})
            removed.append(i)
    if rows:
        add(rows)
    return offers, left, removed
