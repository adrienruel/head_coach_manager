import os
import pandas
import numpy
import random
import string
from itertools import product

from Coaches import coach_model
from Coaches import scout_model

_NAMES = {}


def _random_name():
    """Nom de famille + prénom tirés des listes de utils/ (chargées une fois)."""
    if not _NAMES:
        _NAMES["last"] = pandas.read_csv("utils/surnames.csv", header=None)[0].tolist()
        _NAMES["first"] = pandas.read_csv("utils/firstnames.csv", header=None)[0].tolist()
    from Coaches import coach_legends
    while True:
        name = random.choice(_NAMES["last"]) + "  " + random.choice(_NAMES["first"])
        if name not in coach_legends.names():                             # noms réservés aux coachs emblématiques
            return name


def create_coach(side="OFF"):
    """Un nouveau coach (dict) : attributs, poste principal / secondaire, schéma, philosophies (voir Coaches/coach_model.py)."""
    return coach_model.generate_coach(side, numpy.random.default_rng(), _random_name())


RETIRED_PATH = "Players/retired_players.csv"
RETIREE_COACHES_PER_YEAR = 60          # nombre maximal de joueurs retraités qui deviennent coachs chaque année


def take_retirees(max_n, rng):
    """Joueurs retraités qui deviennent coachs (les plus marquants sont plus souvent choisis) ; ils sont marqués dans le fichier."""
    if max_n <= 0 or not os.path.exists(RETIRED_PATH):
        return []
    df = pandas.read_csv(RETIRED_PATH)
    if "became_coach" not in df.columns:
        df["became_coach"] = False
    free = df[~df["became_coach"].fillna(False).astype(bool)]
    if free.empty:
        return []
    n = min(max_n, len(free))
    weights = (free["grade"].fillna(60).clip(lower=1) ** 2) if "grade" in free.columns else pandas.Series(1.0, index=free.index)
    chosen = rng.choice(free.index.to_numpy(), size=n, replace=False, p=(weights / weights.sum()).to_numpy())
    df.loc[chosen, "became_coach"] = True
    df.to_csv(RETIRED_PATH, index=False)
    return df.loc[chosen].to_dict("records")


def generate_coaches(off_n, def_n, st_n, initial=False, retirees_max=0, legend_year=None):
    """Nouvelle classe de coachs : quelques joueurs retraités (retirees_max) puis des coachs inventés pour compléter ; `legend_year` : un coach emblématique peut en être."""
    rng = numpy.random.default_rng()
    rows = []
    wanted = {"OFF": off_n, "DEF": def_n, "ST": st_n}
    for player in take_retirees(retirees_max, rng):
        coach = coach_model.coach_from_player(player, rng)
        side = coach_model.side_of(coach["position"])
        if wanted[side] > 0:
            wanted[side] -= 1
            rows.append(coach)
    rows += [create_coach(side) for side, n in wanted.items() for _ in range(n)]
    legend = None
    if legend_year:
        from Coaches import coach_legends
        known = pandas.read_csv("Coaches/coaches.csv", usecols=["name"])["name"] if os.path.exists("Coaches/coaches.csv") else []
        legend = coach_legends.arrive(rows, legend_year, rng, known)
    output = pandas.DataFrame(rows)
    output["coach_id"] = generate_unique_ids(len(output))
    if legend:
        coach_legends.register(legend[1], legend_year, output["coach_id"].iloc[legend[0]])
    if "former_player_id" not in output.columns:
        output["former_player_id"] = ""
    output["former_player_id"] = output["former_player_id"].fillna("")
    if initial is True:
        output.to_csv("Coaches/coaches.csv", index=False)
    else:
        coachs = coach_model.upgrade_frame(pandas.read_csv("Coaches/coaches.csv"))
        pandas.concat([coachs, output], ignore_index=True).to_csv("Coaches/coaches.csv", index=False)


PHYSIOS_PATH = "Coaches/physios.csv"


def generate_physios(n=80, initial=True):
    """Vivier de physios (recovery, injury_prevention, cardio, team_chemistry) ; ajoute à l'existant si initial est faux."""
    rng = numpy.random.default_rng()
    rows = []
    used = set(pandas.read_csv(PHYSIOS_PATH)["physio_id"]) if (not initial and os.path.exists(PHYSIOS_PATH)) else set()
    for _ in range(n):
        pid = "PHYSIO-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=5))
        while pid in used:
            pid = "PHYSIO-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=5))
        used.add(pid)
        rows.append(coach_model.generate_physio(rng, _random_name(), pid))
    out = pandas.DataFrame(rows)
    if not initial and os.path.exists(PHYSIOS_PATH):
        out = pandas.concat([pandas.read_csv(PHYSIOS_PATH), out], ignore_index=True)
    out.to_csv(PHYSIOS_PATH, index=False)


def physios_offseason(retire_age=66):
    """Chaque saison : les physios vieillissent, les plus âgés partent, une petite classe arrive."""
    if not os.path.exists(PHYSIOS_PATH):
        return
    rng = numpy.random.default_rng()
    df = pandas.read_csv(PHYSIOS_PATH)
    df["age"] = df["age"] + 1
    retire = (df["age"] > retire_age) & (rng.random(len(df)) < 0.35)
    gone = set(df[retire]["coach_id"])
    df[~retire].to_csv(PHYSIOS_PATH, index=False)
    if gone and os.path.exists("Coaches/team_coaches.csv"):
        tc = pandas.read_csv("Coaches/team_coaches.csv")
        tc[~tc["Coach"].isin(gone)].to_csv("Coaches/team_coaches.csv", index=False)
    generate_physios(10, initial=False)


def generate_scouts(n=80, initial=True):
    """Vivier de scouts (notes d'évaluation par poste et du potentiel) ; ajoute à l'existant si initial est faux."""
    rng = numpy.random.default_rng()
    path = scout_model.SCOUTS_PATH
    used = set(pandas.read_csv(path)["coach_id"]) if (not initial and os.path.exists(path)) else set()
    rows = []
    for _ in range(n):
        sid = "SCOUT-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=5))
        while sid in used:
            sid = "SCOUT-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=5))
        used.add(sid)
        rows.append(scout_model.generate_scout(rng, _random_name(), sid))
    out = pandas.DataFrame(rows)
    if not initial and os.path.exists(path):
        out = pandas.concat([pandas.read_csv(path), out], ignore_index=True)
    out.to_csv(path, index=False)


def scouts_offseason(retire_age=68):
    """Chaque saison : les scouts évoluent, les plus âgés prennent leur retraite, une petite classe arrive."""
    path = scout_model.SCOUTS_PATH
    if not os.path.exists(path):
        return
    rng = numpy.random.default_rng()
    df = pandas.read_csv(path)
    df = pandas.DataFrame([scout_model.progress(r, rng) for r in scout_model.upgrade_frame(df).to_dict("records")])
    df["age"] = df["age"] + 1
    retire = (df["age"] > retire_age) & (rng.random(len(df)) < 0.35)
    gone = set(df[retire]["coach_id"])
    df[~retire].to_csv(path, index=False)
    if gone and os.path.exists("Coaches/team_coaches.csv"):
        tc = pandas.read_csv("Coaches/team_coaches.csv")
        tc[~tc["Coach"].isin(gone)].to_csv("Coaches/team_coaches.csv", index=False)
    generate_scouts(14, initial=False)


def upgrade_existing():
    """Met les coachs déjà générés au nouveau modèle et crée le vivier de physios s'il manque. True si des fichiers ont changé."""
    changed = False
    if not os.path.exists("Coaches/coaches.csv"):
        return False
    if os.path.exists(scout_model.SCOUTS_PATH):                          # scouts : potentiels et poste favori
        old = pandas.read_csv(scout_model.SCOUTS_PATH)
        new = scout_model.upgrade_frame(old)
        if len(new.columns) != len(old.columns):
            new.to_csv(scout_model.SCOUTS_PATH, index=False)
            changed = True
    if os.path.exists("Coaches/coaches.csv"):
        old = pandas.read_csv("Coaches/coaches.csv")
        new = coach_model.upgrade_frame(old)
        if list(new.columns) != list(old.columns) or "Unnamed: 0" in old.columns:
            new.to_csv("Coaches/coaches.csv", index=False)
            changed = True
    if not os.path.exists(PHYSIOS_PATH):
        generate_physios(80, initial=True)
        changed = True
    elif "coach_id" not in pandas.read_csv(PHYSIOS_PATH).columns:       # anciens physios : mêmes champs d'embauche que les coachs
        old = pandas.read_csv(PHYSIOS_PATH)
        rng = numpy.random.default_rng()
        old["coach_id"] = old["physio_id"]
        old["position"], old["secondary position"], old["scheme"] = "PHYSIO", "", "Physio"
        old["motivation"] = [coach_model.assign_motivation(rng) for _ in range(len(old))]
        old["played_pro"], old["former_player_id"] = False, ""
        old.to_csv(PHYSIOS_PATH, index=False)
        changed = True
    return changed


def generate_unique_ids(n):
    used = set()
    ids = []

    for _ in range(n):
        cid = generate_coach_id()
        while cid in used:
            cid = generate_coach_id()
        used.add(cid)
        ids.append(cid)

    return ids


def generate_coach_id():
    suffix = ''.join(random.choices(string.ascii_uppercase + string.digits, k=5))
    return f"COACH-{suffix}"

def hire_coaches(team, position):
    team_coaches = pandas.read_csv("Coaches/team_coaches.csv")
    list_hired_coaches = team_coaches['Coach'].to_list()
    coaches = pandas.read_csv("Coaches/coaches.csv")
    available_coaches = coaches[~coaches['coach_id'].isin(list_hired_coaches)]
    if position in ["QB","RB","WR","TE","OL","DL","LB","DB"]:
        available_coaches = available_coaches[available_coaches["position"] == position]
    elif position == "OC":
        available_coaches = available_coaches[available_coaches["position"].isin(["QB","RB","WR","TE","OL"])]
    elif position == "DC":
        available_coaches = available_coaches[available_coaches["position"].isin(["DL","LB","DB"])]
    elif position == "ST":
        available_coaches = available_coaches[available_coaches["position"] == "ST"]
    


    available_coaches = available_coaches.copy()
    available_coaches["grade"] = available_coaches.apply(lambda c: coach_model.role_rating(c, position), axis=1)
    available_coaches = available_coaches.sort_values("grade",ascending=False)
    team_coaches.loc[team_coaches.shape[0]] = [team,position,available_coaches.iloc[0]["coach_id"],numpy.random.randint(1, 5)]

    team_coaches.to_csv("Coaches/team_coaches.csv", index= False)
def initial_hire_coaches():
    output = pandas.DataFrame(columns = ["Team","Position","Coach","contract"])
    output.to_csv("Coaches/team_coaches.csv", index = False)
    
    team_df = pandas.read_csv("Teams/team_info.csv", sep = ";")
    teams = team_df["Team"].tolist()
    positions = ["QB","RB","WR","TE","OL","DL","LB","DB","OC","DC","ST","HC"]
    cartesian_list = list(product(teams, positions))
    random.shuffle(cartesian_list)
    for el in cartesian_list:
        hire_coaches(el[0], el[1])
    

EXPIRED_PATH = "Coaches/expired.csv"
STAFF_PURGE_AFTER_HC_FIRING = 0.35


def staff_firings(year, user_team=None, rng=None):
    """
    Licenciements de coordinateurs et de coachs de poste d'équipes IA après une mauvaise saison : l'OC si l'attaque est parmi les 8
    pires (25 %), le DC si la défense est parmi les 8 pires (25 %), un coach de poste au hasard (4 % chacun). Retourne les licenciés.
    """
    rng = rng or numpy.random.default_rng()
    path = f"Games/{year - 1}/season_results.csv"
    if not os.path.exists(path) or not os.path.exists("Coaches/team_coaches.csv"):
        return []
    res = pandas.read_csv(path)
    pf, pa = {}, {}
    for r in res.itertuples():
        pf[r.Home], pa[r.Home] = pf.get(r.Home, 0) + r.Home_Score, pa.get(r.Home, 0) + r.Away_Score
        pf[r.Away], pa[r.Away] = pf.get(r.Away, 0) + r.Away_Score, pa.get(r.Away, 0) + r.Home_Score
    worst_offense = set(sorted(pf, key=pf.get)[:8])
    worst_defense = set(sorted(pa, key=pa.get, reverse=True)[:8])
    tc = pandas.read_csv("Coaches/team_coaches.csv")
    fired = []
    for i, r in tc.iterrows():
        if r["Team"] == user_team or r["Position"] in ("HC", "SCOUT", "PHYSIO") or r["Coach"] == "COACH-USER":
            continue                                            # le coach du mode Carrière n'est licencié que par la patience du propriétaire
        p = 0.04
        if r["Position"] == "OC" and r["Team"] in worst_offense:
            p = 0.25
        elif r["Position"] == "DC" and r["Team"] in worst_defense:
            p = 0.25
        if rng.random() < p:
            fired.append(i)
    kept = tc.drop(index=fired)
    kept.to_csv("Coaches/team_coaches.csv", index=False)
    return tc.loc[fired, ["Team", "Position", "Coach"]].to_dict("records")


def increment_year_coaches():
    team_coaches = pandas.read_csv("Coaches/team_coaches.csv")
    team_coaches["contract"] = team_coaches["contract"] - 1
    team_coaches.loc[(team_coaches["Coach"] == "COACH-USER") & (team_coaches["contract"] <= 0), "contract"] = 3     # mode Carrière : contrat prolongé d'office
    expired = team_coaches[team_coaches["contract"] == 0]
    cols = [c for c in ("Team", "Position", "Coach", "salary") if c in expired.columns]
    expired[cols].to_csv(EXPIRED_PATH, index=False)                  # fins de contrat : ils reviennent sur le marché
    team_coaches = team_coaches[team_coaches["contract"]!=0]
    team_coaches.to_csv("Coaches/team_coaches.csv", index = False)

    coaches = pandas.read_csv("Coaches/coaches.csv")
    coaches["age"] = coaches["age"] +1
    coaches.to_csv("Coaches/coaches.csv", index = False)


def owner_adjust(year, standings, fire_prob, user_team=None):
    """Probabilités de licenciement des head coachs : patience du propriétaire de chaque équipe IA (Game/ai_owner.py) ; à défaut, celle fondée sur les victoires."""
    from Game import ai_owner
    try:
        ai_owner.update_season(year - 1, user_team)
    except (OSError, KeyError, ValueError):
        return fire_prob
    out = []
    for team, base in zip(standings["Team"], fire_prob):
        p = ai_owner.probability(team, "hc")
        out.append(base if p is None else p)
    return out


def coaches_firings(year, user_team=None):
    """Licenciements de head coachs selon le bilan ; votre équipe est épargnée : vous seul décidez de son staff."""
    standings = pandas.read_csv(f"Games/{year-1}/season_standings.csv")
    total_games = standings['Wins'] + standings['Losses'] + standings['Ties']
    
    # Évite la division par zéro
    total_games = total_games.replace(0, 1)
    
    # Probabilité de licenciement simple : moins le taux de victoire, plus la probabilité
    win_rate = (standings['Wins'] + 0.5 * standings['Ties']) / total_games
    fire_prob = []

    for wr, w in zip(win_rate, standings['Wins']):
        if w <= 3:
            prob = numpy.random.uniform(0.80, 0.92)
        elif 4 <= w <= 5:
            prob = numpy.random.uniform(0.40, 0.60)
        elif 6 <= w <= 8:
            prob = numpy.random.uniform(0.08, 0.16)
        elif 9 <= w <= 10:
            prob = numpy.random.uniform(0.02, 0.06)
        else:  # w > 10
            prob = numpy.random.uniform(0.002, 0.02)
        fire_prob.append(prob)
    
    standings['fire_prob'] = owner_adjust(year, standings, fire_prob, user_team)
    random_vals = numpy.random.rand(len(standings))
    standings['HC_fired'] = random_vals <= standings['fire_prob']
    list_fired = standings[(standings['HC_fired'] == True) & (standings['Team'] != user_team)]
    list_retained = standings[~standings['Team'].isin(list_fired['Team'])]
    try:
        from Game import ai_owner
        ai_owner.reset(list_fired['Team'].tolist(), 'hc')          # nouveau head coach : le propriétaire repart à zéro
    except (OSError, KeyError, ValueError):
        pass

    team_coaches = pandas.read_csv("Coaches/team_coaches.csv")
    team_coaches.loc[(team_coaches['Team'].isin(list_retained['Team'].tolist())) & (team_coaches['Position'] == "HC") & (team_coaches['contract'] == 1), "contract"] = random.randint(2,5)
    team_coaches.to_csv("Coaches/team_coaches.csv", index = False)


    team_coaches  = team_coaches[~((team_coaches['Team'].isin(list_fired['Team'].tolist())) & (team_coaches['Position'] == "HC"))]
    # un nouveau head coach arrive avec ses idées : chaque coordinateur de l'équipe qui change de HC part avec STAFF_PURGE_AFTER_HC_FIRING de chances (retour sur le marché)
    purge = (team_coaches['Team'].isin(list_fired['Team'].tolist())) & (team_coaches['Position'].isin(["OC", "DC"])) \
        & (numpy.random.rand(len(team_coaches)) < STAFF_PURGE_AFTER_HC_FIRING) & (team_coaches['Coach'] != "COACH-USER")
    team_coaches = team_coaches[~purge]

    team_coaches.to_csv("Coaches/team_coaches.csv", index = False)
    
def coaches_retirements():
    coaches = pandas.read_csv("Coaches/coaches.csv")
    prob = (coaches['age'] - 60) * 0.05  # 5% par année au-dessus de retirement_age
    prob = numpy.clip(prob, 0, 0.99)           # bornée entre 0 et max_prob
    prob = numpy.where(coaches['coach_id'] == "COACH-USER", 0.0, prob)       # le coach du mode Carrière ne prend pas sa retraite
    
    coaches['retirement_prob'] = prob
    random_vals = numpy.random.rand(len(coaches))
    
    
    # Si le tirage est inférieur à la probabilité, le coach part
    coaches['retires'] = random_vals <= coaches['retirement_prob']
    list_retires = coaches.loc[coaches['retires'] == True, 'coach_id'].tolist()
    coaches = coaches[~coaches["coach_id"].isin(list_retires)]

    team_coaches = pandas.read_csv("Coaches/team_coaches.csv")
    team_coaches = team_coaches[~team_coaches['Coach'].isin(list_retires)]

    coaches.to_csv("Coaches/coaches.csv", index = False)
    team_coaches.to_csv("Coaches/team_coaches.csv", index = False)
def mentors_by_coach(team_coaches, coaches):
    """
    {coach_id: teaching des mentors (ou None)} pour les coachs en poste : head coach + coordinateur du côté du ballon, hors
    lui-même ; un coach qui cumule plusieurs rôles garde son meilleur mentorat. Les coachs sans emploi n'ont pas de mentor.
    """
    teaching = coaches.drop_duplicates("coach_id").set_index("coach_id")["teaching"].to_dict()
    result = {}
    for team, g in team_coaches.groupby("Team"):
        staff = {r.Position: r.Coach for r in g.itertuples()}
        for r in g.itertuples():
            mentors = {k: teaching.get(staff.get(k)) for k in ("HC", "OC", "DC") if staff.get(k) and staff.get(k) != r.Coach}
            value = coach_model.mentor_teaching(r.Position, mentors)
            if value is not None and (result.get(r.Coach) is None or value > result[r.Coach]):
                result[r.Coach] = value
            result.setdefault(r.Coach, value)
    return result


def progress_coaches():
    """Progression annuelle de tous les coachs vers leur potentiel puis normalisation (voir coach_model.progress_frame)."""
    coaches = coach_model.upgrade_frame(pandas.read_csv("Coaches/coaches.csv"))
    mentors = mentors_by_coach(pandas.read_csv("Coaches/team_coaches.csv"), coaches)
    coach_model.progress_frame(coaches, mentors, numpy.random.default_rng()).to_csv("Coaches/coaches.csv", index=False)


def coaches_offseason(year, user_team=None, defer_hiring=False, legends=False):
    """
    Intersaison des staffs : progression, retraites, licenciements, contrats, nouvelle classe (avec d'anciens joueurs). Les postes
    vacants sont pourvus tout de suite, sauf si `defer_hiring` : c'est alors la phase « Coachs » (Game/coach_hiring.py) qui s'en charge.
    """

    progress_coaches()
    scouts_offseason()
    physios_offseason()

    coaches_retirements()
    coaches_firings(year, user_team)
    staff_firings(year, user_team)
    increment_year_coaches()
    generate_coaches(60, 60, 15, retirees_max=RETIREE_COACHES_PER_YEAR, legend_year=year if legends else None)
    if not defer_hiring:
        from Game import coach_hiring
        coach_hiring.run_ai_market(year)
        coach_hiring.refresh_scouting(year, reevaluate=False)        # les évaluations sont recalculées juste après (progression des joueurs)
        return
