"""
Marché de l'emploi du joueur : contrat, démission, licenciement, offres, période sans poste.

  - votre contrat (save["user_contract"]) a une durée ; chaque fin de saison la décompte. À son terme, votre club vous propose de prolonger et d'autres clubs vous
    contactent (même chose après un licenciement ou une démission) ;
  - chaque offre se négocie par la durée : plus le contrat est court, plus le salaire est élevé (TERM_PREMIUM), comme pour les joueurs ;
  - vous pouvez n'en prendre aucune : vous êtes alors SANS POSTE (save["unemployed"]) ; l'IA tient votre ancien club, vous simulez ou suivez les étapes sans y prendre part ;
    de nouvelles offres arrivent à chaque fin de saison ;
  - vous pouvez aussi démissionner à la fin de la saison.
Hors mode Carrière, les offres sont du même rang que votre poste (head coach, GM, ou head coach + GM) ; le mode Carrière a ses propres échelons (Game/oc_career).
"""
import numpy as np
import pandas as pd

TERM_PREMIUM = {1: 1.30, 2: 1.15, 3: 1.00, 4: 0.92, 5: 0.85}      # multiplicateur du salaire selon la durée du contrat (années)
INITIAL_YEARS = 3
OFFERS_PER_YEAR = 3
UNEMPLOYED_REP_LOSS = 3.0            # mode Carrière : réputation perdue par année sans poste
ROLE_OF_MODE = {"coach": "HC", "gm": "GM", "gm_coach": "HCGM"}
ROLE_LABEL = {"HC": "Head coach", "GM": "General manager", "HCGM": "Head coach + GM", "OC": "Offensive coordinator", "DC": "Defensive coordinator"}


def options(salary):
    """Choix de durée d'une offre : [{years, salary}] (court = plus cher par an)."""
    return [{"years": y, "salary": float(round(salary * m, -3))} for y, m in TERM_PREMIUM.items()]


def role_of(save):
    from Game import modes
    return ROLE_OF_MODE.get(modes.mode_of(save))


def base_salary(save, role, year=None):
    """Salaire annuel de référence pour votre rôle (contrat de 3 ans)."""
    from Coaches import coach_model as M
    from Game import career_points as CP
    year = int(year or save["year"])
    total = 0.0
    if "HC" in role:
        df = pd.read_csv("Coaches/coaches.csv")
        from Game.oc_career import USER_COACH_ID
        mine = df[df["coach_id"] == USER_COACH_ID]
        rating = M.fit_rating(mine.iloc[0], "HC", mine.iloc[0]["position"], "") if len(mine) else 60.0
        total += float(M.ask_salary(rating, "HC", year))
    if "GM" in role:
        g = save.get("user_gm") or {}
        avg = sum(float(g.get(k, 55)) for k in CP.GM_SKILLS) / len(CP.GM_SKILLS)
        total += float(max(0.0, CP.GM_SALARY_BASE + CP.GM_SALARY_PER_POINT * (avg - 50.0)))
    return float(round(total, -3))


def contract(save):
    return save.get("user_contract")


def start_contract(save, team, role, years, salary):
    """Enregistre votre contrat ; le salaire alimente vos points de progression (Game/career_points)."""
    save["user_contract"] = {"team": team, "role": role, "years_left": int(years), "salary": float(salary)}
    if "GM" in role and save.get("user_gm") is not None:
        save["user_gm"]["salary"] = float(salary) * (0.35 if "HC" in role else 1.0)
    if "HC" in role:
        _set_coach_salary(float(salary) * (0.65 if "GM" in role else 1.0), years)


def ensure_contract(save):
    """Contrat de départ (3 ans) si la partie n'en a pas encore (parties créées avant le marché de l'emploi)."""
    if save.get("user_contract") or save.get("unemployed") or not save.get("team"):
        return
    role = role_of(save)
    if role:
        start_contract(save, save["team"], role, INITIAL_YEARS, base_salary(save, role))


def _set_coach_salary(salary, years):
    from Game import coach_hiring
    from Game.oc_career import USER_COACH_ID
    tc = pd.read_csv(coach_hiring.TEAM_COACHES)
    hit = (tc["Coach"] == USER_COACH_ID) & (tc["Position"] == "HC")
    if hit.any():
        tc.loc[hit, "salary"] = float(round(salary, -3))
        tc.loc[hit, "contract"] = int(years)
        tc.to_csv(coach_hiring.TEAM_COACHES, index=False)


def vacate_roles(save, rng=None):
    """Votre coach quitte son poste : le marché IA le remplace."""
    from Game import coach_hiring
    from Game.oc_career import USER_COACH_ID
    tc = pd.read_csv(coach_hiring.TEAM_COACHES)
    mine = tc[tc["Coach"] == USER_COACH_ID]
    if mine.empty:
        return False
    teams, roles = sorted(set(mine["Team"])), sorted(set(mine["Position"]))
    tc[tc["Coach"] != USER_COACH_ID].to_csv(coach_hiring.TEAM_COACHES, index=False)
    coach_hiring.fill_vacancies(int(save["year"]), teams, rng or np.random.default_rng(), roles=roles)
    return True


def become_unemployed(save, reason, rng=None):
    """Plus de poste : l'IA tient votre ancien club, vos pouvoirs sont suspendus jusqu'à une nouvelle offre."""
    vacate_roles(save, rng)
    save.update(unemployed=True, fired=False, user_contract=None)
    save.setdefault("career", []).append({"year": save.get("year"), "team": save.get("team"), "event": reason})
    return True


def quit_job(save, rng=None):
    """Démission, possible à la fin de la saison (avant l'intersaison suivante)."""
    if save.get("unemployed"):
        raise ValueError("You already have no job.")
    if save.get("phase") != "season_done":
        raise ValueError("You can resign at the end of the season, after the playoffs.")
    become_unemployed(save, "Resigned from " + str(save.get("team")), rng)
    from Game.core import write_save
    write_save(save)
    return view(save)


def _offer(i, year, team, role, salary, label):
    return {"id": f"{year}-m{i}", "team": str(team), "role": role, "label": label, "base_salary": float(salary), "options": options(salary)}


def after_season(save, wins, rng, vacancies=(), fired=False):
    """
    Fin de saison (hors mode Carrière) : décompte du contrat, offres. Retourne la liste des offres (aussi enregistrée dans save["market_offers"]).
    `wins` : {équipe: victoires} de la saison ; `vacancies` : clubs qui recrutent.
    """
    role = role_of(save)
    if role is None:
        return []
    year, team = int(save["year"]), save.get("team")
    c = save.get("user_contract")
    expired = False
    if c and not save.get("unemployed") and not fired:
        c["years_left"] = int(c["years_left"]) - 1
        expired = c["years_left"] <= 0
    offers = []
    if (expired or fired or save.get("unemployed")) and True:
        pool = [t for t in vacancies if t != team] or [t for t, _ in sorted(wins.items(), key=lambda kv: kv[1])[:10] if t != team]
        n = min(OFFERS_PER_YEAR, len(pool))
        base = base_salary(save, role, year)
        picks = [str(t) for t in rng.choice(pool, size=n, replace=False)] if n else []
        if expired and not fired and not save.get("unemployed"):
            mine = float(wins.get(team, 8))
            offers.append(_offer(0, year, team, role, base * float(np.clip(1.0 + 0.03 * (mine - 8.5), 0.9, 1.25)), f"Extension with the {team}"))
        offers += [_offer(len(offers) + i, year, t, role, base, f"{ROLE_LABEL[role]} of {t}") for i, t in enumerate(picks)]
    save["market_offers"] = offers
    return offers


def view(save):
    return {"unemployed": bool(save.get("unemployed")), "team": save.get("team"), "contract": save.get("user_contract"),
            "offers": save.get("market_offers") or [], "role": role_of(save), "can_quit": save.get("phase") == "season_done" and not save.get("unemployed")}


def accept(save, offer_id, years, rng=None):
    """Prend une offre pour `years` années (le salaire suit la durée). Retourne la vue."""
    from Game import coach_hiring, profile, staff
    from Game.core import teams_info
    from Game.oc_career import USER_COACH_ID
    offer = next((o for o in save.get("market_offers") or [] if o["id"] == offer_id), None)
    if offer is None:
        raise ValueError("This offer no longer exists.")
    if save.get("phase") == "season":
        raise ValueError("Offers expire when the season starts.")
    opt = next((o for o in offer["options"] if o["years"] == int(years)), None)
    if opt is None:
        raise ValueError("Choose a contract length between 1 and 5 years.")
    team, role = offer["team"], offer["role"]
    if "HC" in role:
        tc = pd.read_csv(coach_hiring.TEAM_COACHES)
        row = tc[tc["Coach"] == USER_COACH_ID]
        old_teams = sorted(set(row["Team"]))
        tc = tc[(tc["Coach"] != USER_COACH_ID) & ~((tc["Team"] == team) & (tc["Position"] == "HC"))]
        tc = pd.concat([tc, pd.DataFrame([{"Team": team, "Position": "HC", "Coach": USER_COACH_ID, "contract": int(years), "salary": opt["salary"]}])], ignore_index=True)
        tc.to_csv(coach_hiring.TEAM_COACHES, index=False)
        vacated = [t for t in old_teams if t != team]
        if vacated:
            coach_hiring.fill_vacancies(int(save["year"]), vacated, rng or np.random.default_rng(), roles=["HC"])
    changed = team != save.get("team")
    if changed:
        save.update(team=team, team_index=teams_info()["Team"].tolist().index(team), patience=60.0, resigned=[], tagged=[], tag_used=False, block=[])
    save.update(unemployed=False, fired=False, job_offers=[], market_offers=[])
    start_contract(save, team, role, years, opt["salary"])
    staff.open_window(save)
    save.setdefault("career", []).append({"year": save.get("year"), "team": team, "event": f"Signed with the {team} ({years} y)"})
    from Game.core import write_save
    write_save(save)
    return view(save)
