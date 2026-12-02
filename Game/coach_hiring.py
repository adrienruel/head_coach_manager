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
    taken = set(tc["Coach"])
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
        taken = set(tc["Coach"])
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


def run_ai_market(year, user_team=None):
    """Marché complet sans intervention du joueur (simulation, nouvelle partie) : 4 tours puis remplissage des postes vacants."""
    teams = [t for t in teams_info()["Team"].tolist() if t != user_team]
    rng = np.random.default_rng()
    for round_no in range(1, CM.ROUNDS + 1):
        run_round(year, round_no, teams, (), rng)
    fill_vacancies(year, teams, rng)


# ----------------------------------------------------------------------------------------------- partie interactive
def start_market(save):
    save["coach_market"] = {"round": 1, "rounds": CM.ROUNDS, "bids": {}, "log": [], "over": False}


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
        raise ValueError("Poste inconnu.")
    year, team = int(save["year"]), save["team"]
    coaches, tc = load_all(year)
    records = _records(coaches)
    staffs = staffs_of(tc)
    taken = set(tc["Coach"])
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
        if cid in taken:
            continue
        if search and search.lower() not in str(c["name"]).lower():
            continue
        sec = c["secondary position"] if isinstance(c["secondary position"], str) else ""
        if M.fit_multiplier(role, c["position"], sec) < 0:
            continue
        rating = M.fit_rating(c, role, c["position"], sec)
        ask = M.ask_salary(rating, role, year)
        u = M.utility(c["motivation"], ask * 1.05, ask, DEFAULT_YEARS, ap, M.alignment(c, hc, role))
        row = {"coach_id": cid, "name": c["name"], "age": int(c["age"]), "position": c["position"], "secondary": sec, "scheme": c["scheme"],
               "rating": round(rating, 1), "ask": ask, "motivation": M.MOTIVATION_LABELS[c["motivation"]],
               "former_player": bool(c.get("played_pro")), "margin": round(u - M.reservation(rating, m["round"]), 2), "bid": mine.get(cid),
               "former_staff": cid in former}
        if role == "SCOUT":
            row.update(scout_fields(c))
        elif role == "PHYSIO":
            row.update(physio_fields(c))
        else:
            row.update({"attrs": {a: int(c[a]) for a in M.ATTRS}, "potentials": {a: int(c["pot_" + a]) for a in M.ATTRS},
                        "philosophy": {p: int(c[p]) for p in M.PHILOSOPHY}})
        rows.append(row)
    rows.sort(key=lambda r: (not r["former_staff"], -r["rating"]))        # d'abord vos anciens coachs
    return {"role": role, "appeal": round(ap, 2), "players": rows[:limit]}


def state(save):
    m = _market(save)
    coaches, tc = load_all(int(save["year"]))
    team = save["team"]
    staff = staffs_of(tc).get(team, {})
    return {"open": market_open(save), "round": m["round"], "rounds": m["rounds"], "over": m["over"],
            "round_roles": _round_roles(save), "vacant": [r for r in CM.ALL_ROLES if r not in staff],
            "payroll": float(payrolls_of(tc).get(team, 0.0)), "budget": budget_of(save),
            "bids": m["bids"], "log": m["log"][-6:]}


def place_bid(save, role, coach_id, salary, years):
    m = _market(save)
    if not market_open(save):
        raise ValueError("Le marché des coachs est fermé.")
    if role not in _round_roles(save):
        raise ValueError("Ce poste ne se joue pas à ce tour.")
    coaches, tc = load_all(int(save["year"]))
    if role in staffs_of(tc).get(save["team"], {}):
        raise ValueError("Ce poste est occupé : licenciez d'abord son titulaire (onglet Staff).")
    if coach_id in set(tc["Coach"]) or coach_id not in set(coaches["coach_id"]):
        raise ValueError("Ce coach n'est pas libre.")
    salary, years = float(salary), int(years)
    if not 1 <= years <= 5 or salary <= 0:
        raise ValueError("Offre invalide (durée de 1 à 5 ans, salaire positif).")
    bids = m["bids"].setdefault(role, {})
    if coach_id not in bids and len(bids) >= MAX_BIDS_PER_ROLE:
        raise ValueError(f"Au plus {MAX_BIDS_PER_ROLE} offres par poste.")
    budget = budget_of(save)
    if payrolls_of(tc).get(save["team"], 0.0) + salary > budget:
        return {"accepted": False, "reason": "Cette offre dépasserait le budget de votre staff."}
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
        raise ValueError("Le marché des coachs est fermé.")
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
        m["log"].append({"round": "auto", "mine": [{"role": h["role"], "coach": names.get(h["coach_id"]), "status": "embauché",
                                                     "reason": "poste vacant pourvu automatiquement"} for h in mine], "league": []})
    save["phase"] = "resign"
    write_save(save)
    return {"ok": True, "auto_hired": len(mine)}
