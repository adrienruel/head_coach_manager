"""
Phase « Coachs » de l'intersaison : marché des entraîneurs par tours (voir Coaches/coach_market.py pour les règles), budget de
staff, salaires, offres du joueur. Les équipes IA construisent leur staff pendant les mêmes tours.
"""
import os
import zlib

import numpy as np
import pandas as pd

from Coaches import coach_market as CM
from Coaches import coach_model as M
from Coaches import scout_model as SP
from Game import college_staff
from Game.core import teams_info, write_save

COACHES, TEAM_COACHES, SCOUTS = "Coaches/coaches.csv", "Coaches/team_coaches.csv", "Coaches/scouts.csv"
PHYSIOS = "Coaches/physios.csv"
MAX_BIDS_PER_ROLE = 3
DEFAULT_YEARS = 3


def load_all(year):
    """(coachs, staffs) avec les salaires manquants calculés d'après la note du coach pour son poste."""
    coaches = M.upgrade_frame(pd.read_csv(COACHES))
    for extra in (SCOUTS, PHYSIOS):                                 # scouts et physios : mêmes identifiants et champs d'embauche
        if os.path.exists(extra):
            more = pd.read_csv(extra)
            if "coach_id" in more.columns and len(more):
                coaches = pd.concat([coaches, more], ignore_index=True)
    tc = pd.read_csv(TEAM_COACHES)
    if "salary" not in tc.columns:
        tc["salary"] = np.nan
    missing = tc["salary"].isna()
    if missing.any():
        by_id = coaches.drop_duplicates("coach_id").set_index("coach_id")
        for i in tc.index[missing]:
            c = by_id.loc[tc.at[i, "Coach"]] if tc.at[i, "Coach"] in by_id.index else None
            rating = M.fit_rating(c, tc.at[i, "Position"], c["position"], c["secondary position"] if isinstance(c["secondary position"], str) else "") if c is not None else 55
            tc.at[i, "salary"] = M.ask_salary(rating, tc.at[i, "Position"], year)
        tc.to_csv(TEAM_COACHES, index=False)
    return coaches, tc


def budget_of(save):
    """Budget du staff de votre équipe : base x popularité (recettes) - indemnités de départ de la saison."""
    from Game import career
    pop = (save.get("finance") or {}).get("popularity", career.START_POPULARITY)
    return float(M.staff_budget(int(save["year"])) * career.staff_budget_multiplier(pop) - float(save.get("staff_severance", 0.0)))


def staffs_of(tc):
    return {team: {r.Position: r.Coach for r in g.itertuples()} for team, g in tc.groupby("Team")}


def payrolls_of(tc):
    return tc.groupby("Team")["salary"].sum().to_dict()


def appeals(year):
    """Attrait de chaque équipe (0 à 1) : rang de son bilan de la saison passée (0,5 sans classement)."""
    path = f"Games/{int(year) - 1}/season_standings.csv"
    if not os.path.exists(path):
        return {}
    st = pd.read_csv(path)
    games = (st["Wins"] + st["Losses"] + st["Ties"]).replace(0, 1)
    pct = ((st["Wins"] + 0.5 * st["Ties"]) / games).rank(pct=True)
    return dict(zip(st["Team"], pct))


def physio_fields(c):
    """Champs d'un physio pour l'interface."""
    return {"kind": "physio", "physio": {k: int(c[k]) for k in SP.PHYSIO_WEIGHTS}}


def scout_fields(c):
    """Champs d'un scout pour l'interface : notes d'évaluation par poste et du potentiel."""
    return {"kind": "scout", "evals": {p: int(c["eval_" + p]) for p in SP.POSITIONS}, "eval_potential": int(c["eval_potential"]),
            "specialty": c.get("specialty") if isinstance(c.get("specialty"), str) else None,
            "ceilings": {p: int(c["pot_eval_" + p]) for p in SP.POSITIONS} if "pot_eval_QB" in c and not pd.isna(c["pot_eval_QB"]) else None}


def _records(coaches):
    return {r["coach_id"]: r for r in coaches.to_dict("records")}


def _poach_letters(save):
    """Les offres de débauchage avec la lettre du coach à son poste et au poste proposé (Game/coach_grades.py)."""
    offers = _poach(save)
    if not offers:
        return offers
    from Game import coach_grades
    curve = coach_grades.Curve(*load_all(int(save["year"])))
    return [{**o, "old_letter": curve.letter(o["from_role"], "rating", o["old_rating"]), "letter": curve.letter(o["to_role"], "rating", o["rating"])} for o in offers]


def refresh_scouting(year, reevaluate=True):
    """
    Teams/team_scouts.csv suit le scout de chaque équipe (niveau par poste, niveau pour le potentiel ; niveau moyen sans scout).
    Les évaluations des équipes sont recalculées avec ces nouveaux niveaux (quelques secondes).
    """
    coaches, tc = load_all(year)
    by_id = coaches.drop_duplicates("coach_id").set_index("coach_id")
    rows = []
    for team in teams_info()["Team"].tolist():
        g = tc[(tc["Team"] == team) & (tc["Position"] == "SCOUT")]
        scout = by_id.loc[g.iloc[0]["Coach"]] if len(g) and g.iloc[0]["Coach"] in by_id.index else None
        rows.append({"Team": team, **SP.team_levels(scout)})
    df = pd.DataFrame(rows)
    df.index = df["Team"]
    df.to_csv("Teams/team_scouts.csv")
    if reevaluate:
        import Teams.team_players_eval as team_players_eval
        team_players_eval.main()


def ensure_scouts(year, pool_size=80):
    """Migration : crée le vivier de scouts et donne un scout à chaque équipe qui n'en a pas. True si des fichiers ont changé."""
    from Coaches import create_coaches
    changed = False
    if not os.path.exists(SCOUTS):
        create_coaches.generate_scouts(pool_size)
        changed = True
    _, tc = load_all(year)
    for role in ("SCOUT", "PHYSIO"):
        teams = [t for t in teams_info()["Team"].tolist() if not ((tc["Team"] == t) & (tc["Position"] == role)).any()]
        if teams:
            fill_vacancies(year, teams, np.random.default_rng(), roles=[role])
            _, tc = load_all(year)
            changed = True
    if changed:
        refresh_scouting(year, reevaluate=os.path.exists("Teams/team_players_evaluation.csv"))
    return changed


def _apply(tc, hires):
    rows = [[h["team"], h["role"], h["coach_id"], h["years"], h["salary"]] for h in hires]
    if not rows:
        return tc
    college_staff.hired([h["coach_id"] for h in hires])                      # un coach débauché d'une université la quitte
    added = pd.DataFrame(rows, columns=["Team", "Position", "Coach", "contract", "salary"])
    new = added if tc.empty else pd.concat([tc, added], ignore_index=True)
    new.to_csv(TEAM_COACHES, index=False)
    return new


def fill_vacancies(year, teams, rng, roles=None):
    """
    Dernier recours : les postes encore vacants sont pourvus par le meilleur coach libre qui rentre dans le budget de l'équipe
    (à défaut le moins cher), sans tenir compte des préférences du coach.
    """
    coaches, tc = load_all(year)
    records = _records(coaches)
    staffs, payrolls = staffs_of(tc), payrolls_of(tc)
    taken = set(tc["Coach"]) | college_staff.ids()                    # un coach à l'université n'est pas libre pour l'IA
    budget = M.staff_budget(year)
    hires = []
    for team in teams:
        staff = staffs.setdefault(team, {})
        payroll = float(payrolls.get(team, 0.0))
        for role in (roles or CM.ALL_ROLES):
            if role in staff:
                continue
            remaining = sum(1 for r in CM.ALL_ROLES if r not in staff and r != role)
            room = budget - payroll - remaining * M.ask_salary(50, "QB", year)
            best = None                                   # (note, coach, salaire)
            cheapest = None
            for floor in (0.6, 0.0):
                for cid, c in records.items():
                    if cid in taken:
                        continue
                    sec = c["secondary position"] if isinstance(c["secondary position"], str) else ""
                    if M.fit_multiplier(role, c["position"], sec) < floor:
                        continue
                    rating = M.fit_rating(c, role, c["position"], sec)
                    price = M.ask_salary(rating, role, year)
                    if price <= room and (best is None or rating > best[0]):
                        best = (rating, c, price)
                    if cheapest is None or price < cheapest[2]:
                        cheapest = (rating, c, price)
                if best is not None or cheapest is not None:
                    break
            choice = best or cheapest
            if choice is None:
                continue
            rating, c, price = choice
            taken.add(c["coach_id"])
            staff[role] = c["coach_id"]
            payroll += price
            hires.append({"team": team, "role": role, "coach_id": c["coach_id"], "salary": price, "years": int(rng.integers(1, 4))})
    _apply(tc, hires)
    return hires


def _team_needs():
    """{équipe: {poste: libellé du besoin}} d'après Teams/team_needs.csv ({} sans fichier)."""
    if not os.path.exists("Teams/team_needs.csv"):
        return {}
    df = pd.read_csv("Teams/team_needs.csv", index_col=0)
    return {t: {p: df.loc[t, p] for p in df.columns if p != "Team"} for t in df.index}


def run_round(year, round_no, ai_teams, user_offers=(), rng=None):
    """
    Joue un tour : offres de l'IA + vos offres, choix des coachs, mise à jour de team_coaches. Le tour se rejoue (passes) tant que
    des équipes IA qui n'ont rien obtenu refont des offres aux coachs restants ; vos offres ne comptent qu'à la première passe.
    Retourne (embauches, rapport de la première passe : offres de chaque équipe).
    """
    rng = rng or np.random.default_rng()
    all_hires, first_report = [], None
    for pass_no in range(CM.PASSES_PER_ROUND):
        coaches, tc = load_all(year)
        records = _records(coaches)
        staffs, payrolls = staffs_of(tc), payrolls_of(tc)
        taken = set(tc["Coach"]) | college_staff.ids()
        pool = [c for cid, c in records.items() if cid not in taken]
        ap = appeals(year)
        budget = M.staff_budget(year)
        offers = list(user_offers) if pass_no == 0 else []
        needs_all = _team_needs()
        for team in ai_teams:
            staff = staffs.setdefault(team, {})
            roles = [r for r in CM.ROUND_ROLES[round_no] if r not in staff]
            if roles:
                offers += CM.ai_offers(team, roles, pool, staff, records, payrolls.get(team, 0.0), budget, ap.get(team, 0.5), year, round_no, rng, needs_all.get(team))
        if not offers:
            break
        hires, report = CM.resolve_round(offers, records, staffs, payrolls, budget, ap, round_no, year)
        if first_report is None:
            first_report = report
        _apply(tc, hires)
        all_hires += hires
        if not hires:
            break
    return all_hires, first_report or {}


# Promotions : une équipe qui a un poste de head coach / coordinateur vacant peut débaucher un coach sous contrat ailleurs au rang juste en dessous
# (un coordinateur pour un poste de head coach, un coach de poste pour un poste de coordinateur).
PROMOTION_FEED = {"HC": ("OC", "DC"), "OC": ("QB", "RB", "WR", "TE", "OL"), "DC": ("DL", "LB", "DB")}
PROMOTION_MIN_RATING = 70.0          # note minimale au nouveau poste pour être débauché
PROMOTION_MARGIN = 2.0               # et au moins 2 points de mieux que dans son poste actuel
PROMOTION_CHANCE = 0.55              # chance qu'une équipe avec un poste vacant tente de débaucher
PROMOTION_YEARS = 3
# Un coordinateur se fait un nom par ce que son unité a montré la saison passée (points et yards, à moitié chacun), pas par le bilan de l'équipe.
HOT_UNIT = 0.75                      # à partir du premier quart de la ligue, on l'appelle pour devenir head coach même s'il n'est pas le mieux noté...
HOT_MIN_RATING = 60.0                # ... s'il a au moins cette note au poste de head coach
HOT_POINTS = 24.0                    # poids de l'unité dans le choix : la meilleure attaque vaut 24 points de note de plus que la pire
HOT_CHANCE = 0.85                    # chance qu'une équipe sans head coach aille chercher un de ces coordinateurs


def unit_ranks(year):
    """{(équipe, "OC" | "DC"): (part 0 à 1, rang)} : attaque et défense de la saison `year`, moyenne des classements aux points et aux yards ; {} sans données."""
    try:
        res = pd.read_csv(f"Games/{year}/season_results.csv")
        st = pd.read_csv(f"Games/{year}/player_stats.csv", usecols=["game_id", "team", "pass_yds", "rush_yds"])
    except (OSError, ValueError):
        return {}
    pts = pd.concat([pd.DataFrame({"team": res["Home"], "f": res["Home_Score"], "a": res["Away_Score"]}), pd.DataFrame({"team": res["Away"], "f": res["Away_Score"], "a": res["Home_Score"]})]).groupby("team").mean()
    g = st.groupby(["game_id", "team"])[["pass_yds", "rush_yds"]].sum().sum(axis=1).rename("yf").reset_index()
    g["ya"] = g.groupby("game_id")["yf"].transform("sum") - g["yf"]
    yds = g.groupby("team")[["yf", "ya"]].mean().reindex(pts.index).fillna(0.0)
    out = {}
    for role, score in (("OC", pts["f"].rank(pct=True) + yds["yf"].rank(pct=True)), ("DC", (-pts["a"]).rank(pct=True) + (-yds["ya"]).rank(pct=True))):
        order = score.rank(ascending=False, method="first")
        n = max(1, len(order) - 1)
        out.update({(t, role): (float(1.0 - (order[t] - 1) / n), int(order[t])) for t in order.index})
    return out


def _unit_text(role, rank):
    return f"#{rank} {'offense' if role == 'OC' else 'defense'} last season (points and yards)"


RETAIN_RAISE = 1.25                  # pour le retenir, vous augmentez son salaire de 25 % (et prolongez d'au moins 2 ans)


def poaching(year, user_team=None, rng=None):
    """
    Débauchages avant le marché : pour chaque poste vacant de HC / OC / DC d'une équipe IA, le meilleur coach éligible du rang inférieur d'une autre équipe
    peut recevoir une offre ; pour un poste de head coach, on regarde d'abord les coordinateurs des meilleures unités de la saison passée (unit_ranks). Si son équipe est une équipe IA, il part tout de suite (son poste devient vacant) ; si c'est la vôtre (`user_team`), l'offre
    vous est renvoyée et vous décidez (le retenir coûte une augmentation, sinon il part). Retourne (offres pour votre staff, départs conclus entre équipes IA).
    """
    rng = rng or np.random.default_rng()
    coaches, tc = load_all(year)
    records = _records(coaches)
    staffs = staffs_of(tc)
    teams = teams_info()["Team"].tolist()
    vacant = [(t, role) for role in ("HC", "OC", "DC") for t in teams if t != user_team and role not in staffs.get(t, {})]
    rng.shuffle(vacant)
    vacant.sort(key=lambda tr: ("HC", "OC", "DC").index(tr[1]))                # on pourvoit d'abord les postes les plus hauts
    used, offers, moves = set(tc.loc[tc["Position"] == "HC", "Coach"]), [], []      # un head coach qui cumule n'est pas débauché par son second poste
    tc = tc.copy()
    units = unit_ranks(int(year) - 1)
    for team, role in vacant:
        roll = rng.random()
        if roll >= (max(HOT_CHANCE, PROMOTION_CHANCE) if role == "HC" and units else PROMOTION_CHANCE):
            continue
        best = None
        for i, r in tc[tc["Position"].isin(PROMOTION_FEED[role]) & (tc["Team"] != team)].iterrows():
            cid = r["Coach"]
            if cid in used or cid not in records or cid == "COACH-USER":
                continue                                          # le coach du mode Carrière reçoit ses offres par l'écran Carrière
            c = records[cid]
            sec = c["secondary position"] if isinstance(c["secondary position"], str) else ""
            new = M.fit_rating(c, role, c["position"], sec)
            old = M.fit_rating(c, r["Position"], c["position"], sec)
            heat, rank = units.get((r["Team"], r["Position"]), (0.5, None)) if role == "HC" else (0.5, None)
            hot = heat >= HOT_UNIT and new >= HOT_MIN_RATING
            if not hot and (roll >= PROMOTION_CHANCE or new < PROMOTION_MIN_RATING or new < old + PROMOTION_MARGIN):
                continue
            appeal = new + HOT_POINTS * (heat - 0.5)
            if best is None or appeal > best[0]:
                best = (appeal, i, r, c, new, _unit_text(r["Position"], rank) if hot else "")
        if best is None:
            continue
        _, i, r, c, new, why = best
        used.add(r["Coach"])
        price = float(M.ask_salary(new, role, year))
        if r["Team"] == user_team:
            offers.append({"coach_id": r["Coach"], "name": c["name"], "from_role": r["Position"], "to_role": role, "team": team, "rating": round(float(new), 1),
                           "old_rating": round(float(M.fit_rating(c, r["Position"], c["position"], c["secondary position"] if isinstance(c["secondary position"], str) else "")), 1),
                           "salary": price, "years": PROMOTION_YEARS, "current_salary": float(r["salary"]), "answer": None, "why": why})
        else:
            tc.loc[i, ["Team", "Position", "contract", "salary"]] = [team, role, PROMOTION_YEARS, price]
            moves.append({"coach_id": r["Coach"], "from_team": r["Team"], "from_role": r["Position"], "to_team": team, "to_role": role, "why": why})
    if moves:
        tc.to_csv(TEAM_COACHES, index=False)
    return offers, moves


def university_poaching(year, user_team=None, rng=None):
    """Débauchages des universités (voir Game/college_staff.py) : les coachs des équipes IA partent tout de suite (postes vacants), votre staff reçoit des offres à traiter."""
    coaches, tc = load_all(year)
    offers, left, removed = college_staff.offseason(year, coaches, tc, user_team, rng, unit_ranks(int(year) - 1))
    if removed:
        tc.drop(index=removed).to_csv(TEAM_COACHES, index=False)
    return offers


def answer_poach(save, coach_id, keep):
    """Votre réponse à une offre reçue par un de vos coachs : le retenir (salaire +25 %, contrat d'au moins 2 ans, dans la limite du budget) ou le laisser partir (poste vacant)."""
    m = _market(save)
    offer = next((o for o in m.get("poach", []) if o["coach_id"] == coach_id and o["answer"] is None), None)
    if offer is None:
        raise ValueError("No offers pending for this coach.")
    year, team = int(save["year"]), save["team"]
    coaches, tc = load_all(year)
    mask = (tc["Team"] == team) & (tc["Coach"] == coach_id)
    if not mask.any():
        raise ValueError("This coach is no longer on your staff.")
    row = tc[mask].iloc[0]
    if keep:
        raised = float(row["salary"]) * RETAIN_RAISE
        if payrolls_of(tc).get(team, 0.0) - float(row["salary"]) + raised > budget_of(save):
            return {"accepted": False, "reason": "This raise would exceed your staff's budget."}
        tc.loc[mask, ["salary", "contract"]] = [raised, max(int(row["contract"]), 2)]
        offer["answer"] = "kept"
    else:
        if offer.get("college"):
            tc = tc[~mask]                                       # il part pour l'université : poste vacant, il n'est plus libre cette saison
            college_staff.add([[coach_id, offer["team"], year]])
        elif (tc["Team"] == offer["team"]).any() and ((tc["Team"] == offer["team"]) & (tc["Position"] == offer["to_role"])).any():
            tc = tc[~mask]                                       # le poste visé a été pourvu entre-temps : il part sans promotion
        else:
            tc.loc[mask, ["Team", "Position", "contract", "salary"]] = [offer["team"], offer["to_role"], offer["years"], offer["salary"]]
        offer["answer"] = "left"
    tc.to_csv(TEAM_COACHES, index=False)
    write_save(save)
    return {"accepted": True, "answer": offer["answer"]}


def one_team_each(year, phase=None, user_team=None):
    """
    Répare un staff où le même coach travaille dans deux équipes (anciennes données, débauchage d'un coach qui cumulait) : il garde un seul employeur
    (votre équipe d'abord, sinon le contrat le plus long), l'autre poste est pourvu par un coach libre, ou reste vacant si le marché des coachs est ouvert.
    Un coach qui cumule deux postes dans la même équipe n'est pas concerné. True si modifié.
    """
    if not (os.path.exists(TEAM_COACHES) and os.path.exists(COACHES)):
        return False
    tc = pd.read_csv(TEAM_COACHES)
    several = tc.groupby("Coach")["Team"].transform("nunique") > 1
    if not several.any():
        return False
    lost = []
    for cid, g in tc[several].groupby("Coach"):
        mine = g[g["Team"] == user_team]
        keep = (mine if len(mine) else g.sort_values("contract", ascending=False, kind="stable")).iloc[0]["Team"]
        lost += g.index[g["Team"] != keep].tolist()
    jobs = tc.loc[lost, ["Team", "Position"]].values.tolist()
    tc.drop(index=lost).to_csv(TEAM_COACHES, index=False)
    if phase != "coach_hiring":
        rng = np.random.default_rng(int(year))
        for team, role in jobs:
            fill_vacancies(year, [team], rng, [role])
    return True


def run_ai_market(year, user_team=None):
    """Marché complet sans intervention du joueur (simulation, nouvelle partie) : débauchages, 4 tours puis remplissage des postes vacants."""
    teams = [t for t in teams_info()["Team"].tolist() if t != user_team]
    rng = np.random.default_rng()
    poaching(year, user_team, rng)
    university_poaching(year, user_team, rng)
    for round_no in range(1, CM.ROUNDS + 1):
        run_round(year, round_no, teams, (), rng)
    fill_vacancies(year, teams, rng)


# ----------------------------------------------------------------------------------------------- partie interactive
def start_market(save, poach=True):
    # étape préalable « Licenciements » : vous décidez de qui part (avec indemnités) avant l'ouverture du marché (sans équipe humaine : pas d'étape)
    save["coach_market"] = {"round": 1, "rounds": CM.ROUNDS, "bids": {}, "log": [], "over": False, "firing": bool(save.get("team")), "poach": []}
    if save.get("team") and poach:
        save["coach_market"]["poach"], _ = poaching(int(save["year"]), save["team"])             # des équipes débauchent : vos coachs reçoivent des offres
        save["coach_market"]["poach"] += university_poaching(int(save["year"]), save["team"])      # des universités aussi


def firing_open(save):
    return market_open(save) and bool(_market(save).get("firing"))


def _poach(save):
    """Offres reçues par vos coachs. Celle d'un coach que vous avez renvoyé entre-temps (ou parti pour une autre offre) tombe : il n'y a plus rien à répondre."""
    m = _market(save)
    if any(o["answer"] is None for o in m.get("poach", [])):
        tc = pd.read_csv(TEAM_COACHES)
        staff = set(tc[tc["Team"] == save["team"]]["Coach"])
        m["poach"] = [o for o in m["poach"] if o["answer"] is not None or o["coach_id"] in staff]
    return m.get("poach", [])


def end_firing(save):
    """Clôt l'étape des licenciements : le marché s'ouvre."""
    if not market_open(save):
        raise ValueError("The coach market is closed.")
    if any(o["answer"] is None for o in _poach(save)):
        raise ValueError("First respond to the offers received by your coaches (keep them or let them go).")
    _market(save)["firing"] = False
    write_save(save)
    return {"ok": True}


def _require_market_step(save):
    if firing_open(save):
        raise ValueError("Finish the release step (who leaves, who stays) before opening the market.")


def _market(save):
    if not save.get("coach_market"):
        start_market(save)
    return save["coach_market"]


def market_open(save):
    return save.get("phase") == "coach_hiring" and not _market(save)["over"]


def _round_roles(save):
    return CM.ROUND_ROLES[min(_market(save)["round"], CM.ROUNDS)]


def candidates(save, role, search=None, limit=40):
    """Coachs libres avec note pour `role`, salaire demandé, motivation, chance d'accepter une offre standard et vos offres."""
    if role not in CM.ALL_ROLES:
        raise ValueError("Unknown position.")
    year, team = int(save["year"]), save["team"]
    coaches, tc = load_all(year)
    records = _records(coaches)
    staffs = staffs_of(tc)
    taken = set(tc["Coach"])
    college = college_staff.at_college()                                  # coachs à l'université : vous pouvez les débaucher (sauf ceux partis cette saison)
    hc = records.get(staffs.get(team, {}).get("HC"))
    ap = appeals(year).get(team, 0.5)
    m = _market(save)
    mine = m["bids"].get(role, {})
    former = set()
    if os.path.exists("Coaches/expired.csv"):
        ex = pd.read_csv("Coaches/expired.csv")
        former = set(ex[ex["Team"] == team]["Coach"])                    # vos coachs dont le contrat se termine : vous pouvez les retenir
    rows = []
    for cid, c in records.items():
        if cid in taken or (cid in college and college[cid][1] >= year):
            continue
        if search and search.lower() not in str(c["name"]).lower():
            continue
        sec = c["secondary position"] if isinstance(c["secondary position"], str) else ""
        if M.fit_multiplier(role, c["position"], sec) < 0:
            continue
        rating = M.fit_rating(c, role, c["position"], sec)
        ask = M.ask_salary(rating, role, year) * (college_staff.PREMIUM if cid in college else 1.0)
        u = M.utility(c["motivation"], ask * 1.05, ask, DEFAULT_YEARS, ap, M.alignment(c, hc, role))
        row = {"coach_id": cid, "name": c["name"], "age": int(c["age"]), "position": c["position"], "secondary": sec, "scheme": c["scheme"],
               "rating": round(rating, 1), "ask": ask, "motivation": M.MOTIVATION_LABELS[c["motivation"]],
               "former_player": bool(c.get("played_pro")), "margin": round(u - M.reservation(rating, m["round"]), 2), "bid": mine.get(cid),
               "former_staff": cid in former, "university": college[cid][0] if cid in college else None}
        if role == "SCOUT":
            row.update(scout_fields(c))
        elif role == "PHYSIO":
            row.update(physio_fields(c))
        else:
            row.update({"attrs": {a: int(c[a]) for a in M.ATTRS}, "potentials": {a: int(c["pot_" + a]) for a in M.ATTRS},
                        "philosophy": {p: int(c[p]) for p in M.PHILOSOPHY}})
        rows.append(row)
    rows.sort(key=lambda r: (not r["former_staff"], -r["rating"]))        # d'abord vos anciens coachs
    from Coaches import coach_legends
    from Game import coach_grades
    curve = coach_grades.Curve(coaches, tc)
    for r in rows[:limit]:
        curve.mark(r, role)
        r["legend"] = coach_legends.public(r["coach_id"])                  # coach emblématique : son histoire
    return {"role": role, "appeal": round(ap, 2), "players": rows[:limit]}


def state(save):
    m = _market(save)
    coaches, tc = load_all(int(save["year"]))
    team = save["team"]
    staff = staffs_of(tc).get(team, {})
    review = None
    if m.get("firing") and market_open(save):
        from Game import staff as staff_module            # (pas « staff » : le nom écraserait le dictionnaire du staff juste au-dessus)
        review = staff_module.firing_review(save)
    return {"open": market_open(save), "firing": bool(m.get("firing")) and market_open(save), "review": review, "poach": _poach_letters(save), "round": m["round"], "rounds": m["rounds"], "over": m["over"],
            "round_roles": _round_roles(save), "vacant": [r for r in CM.ALL_ROLES if r not in staff],
            "payroll": float(payrolls_of(tc).get(team, 0.0)), "budget": budget_of(save),
            "bids": m["bids"], "log": m["log"][-6:]}


def place_bid(save, role, coach_id, salary, years):
    m = _market(save)
    if not market_open(save):
        raise ValueError("The coach market is closed.")
    _require_market_step(save)
    if role not in _round_roles(save):
        raise ValueError("This position is not played this round.")
    coaches, tc = load_all(int(save["year"]))
    if role in staffs_of(tc).get(save["team"], {}):
        raise ValueError("This position is filled: fire the starter first (Staff tab).")
    if coach_id in set(tc["Coach"]) or coach_id not in set(coaches["coach_id"]):
        raise ValueError("This coach is not free.")
    salary, years = float(salary), int(years)
    if not 1 <= years <= 5 or salary <= 0:
        raise ValueError("Invalid offer (duration of 1 to 5 years, positive salary).")
    college = college_staff.at_college().get(coach_id)
    if college:
        if college[1] >= int(save["year"]):
            raise ValueError(f"{college[0]} has just hired him: he is not available this season.")
        c = _records(coaches)[coach_id]
        sec = c["secondary position"] if isinstance(c["secondary position"], str) else ""
        floor = M.ask_salary(M.fit_rating(c, role, c["position"], sec), role, int(save["year"])) * college_staff.PREMIUM
        if salary < floor * 0.999:
            return {"accepted": False, "reason": f"A coach from a university asks at least {floor:,.0f} to leave."}
    bids = m["bids"].setdefault(role, {})
    if coach_id not in bids and len(bids) >= MAX_BIDS_PER_ROLE:
        raise ValueError(f"At most {MAX_BIDS_PER_ROLE} offers by position.")
    budget = budget_of(save)
    if payrolls_of(tc).get(save["team"], 0.0) + salary > budget:
        return {"accepted": False, "reason": "This offer would exceed your staff's budget."}
    bids[coach_id] = {"salary": salary, "years": years}
    write_save(save)
    return {"accepted": True}


def cancel_bid(save, role, coach_id):
    m = _market(save)
    m["bids"].get(role, {}).pop(coach_id, None)
    write_save(save)
    return {"ok": True}


def advance_round(save):
    """Joue le tour en cours : retourne le résultat de vos offres et les embauches de la ligue."""
    m = _market(save)
    if not market_open(save):
        raise ValueError("The coach market is closed.")
    _require_market_step(save)
    if save.get("coach_wishes"):
        from Game import farewell
        farewell.place_wishes(save)                               # poste promis à un joueur qui vient de prendre sa retraite
        m = _market(save)
    year, team = int(save["year"]), save["team"]
    roles = _round_roles(save)
    user_offers = [{"team": team, "role": r, "coach_id": cid, "salary": b["salary"], "years": b["years"]}
                   for r, d in m["bids"].items() if r in roles for cid, b in d.items()]
    rng = np.random.default_rng(zlib.crc32(f"coach-market-{year}-{m['round']}".encode()))
    teams = [t for t in teams_info()["Team"].tolist() if t != team]
    hires, report = run_round(year, m["round"], teams, user_offers, rng)
    coaches, _ = load_all(year)
    names = coaches.drop_duplicates("coach_id").set_index("coach_id")["name"].to_dict()
    mine = [{"role": r, "coach": names.get(cid, cid), "status": st, "reason": why}
            for (t, r, cid), (st, why) in report.items() if t == team]
    league = [{"team": h["team"], "role": h["role"], "coach": names.get(h["coach_id"], h["coach_id"]), "salary": h["salary"]}
              for h in hires if h["team"] != team and h["role"] in ("HC", "OC", "DC")]
    m["log"].append({"round": m["round"], "mine": mine, "league": league[:14]})
    m["bids"] = {r: d for r, d in m["bids"].items() if r not in roles}
    m["round"] += 1
    if m["round"] > m["rounds"]:
        finish_market(save)
    else:
        write_save(save)
    return m["log"][-1]


def auto_market(save):
    """Mode Coach : un GM IA tient le marché des coachs à votre place (votre équipe y participe comme les autres)."""
    year = int(save["year"])
    run_ai_market(year)
    refresh_scouting(year, reevaluate=os.path.exists("Teams/team_players_evaluation.csv"))
    _market(save)["over"] = True
    save["phase"] = "resign"
    write_save(save)


def finish_market(save):
    """Joue les tours restants, pourvoit les postes encore vacants (le vôtre aussi) et passe aux re-signatures."""
    m = _market(save)
    year, team = int(save["year"]), save["team"]
    teams = [t for t in teams_info()["Team"].tolist() if t != team]
    rng = np.random.default_rng(zlib.crc32(f"coach-market-end-{year}".encode()))
    while m["round"] <= m["rounds"]:
        run_round(year, m["round"], teams, (), rng)
        m["round"] += 1
    auto = fill_vacancies(year, teams_info()["Team"].tolist(), rng)
    m["over"] = True
    refresh_scouting(year, reevaluate=os.path.exists("Teams/team_players_evaluation.csv"))     # nouveaux scouts : nouvelles évaluations
    mine = [h for h in auto if h["team"] == team]
    if mine:
        coaches, _ = load_all(year)
        names = coaches.drop_duplicates("coach_id").set_index("coach_id")["name"].to_dict()
        m["log"].append({"round": "auto", "mine": [{"role": h["role"], "coach": names.get(h["coach_id"]), "status": "Hired",
                                                     "reason": "vacant position filled automatically"} for h in mine], "league": []})
    save["phase"] = m.get("next_phase") or "resign"           # nouvelle partie : on revient à l'étape où elle commençait (re-signatures ou draft initiale)
    write_save(save)
    return {"ok": True, "auto_hired": len(mine)}
