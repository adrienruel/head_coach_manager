import pandas
import numpy
import random
import string
from itertools import product

def create_coach(side = "OFF"):
    sn = pandas.read_csv("utils/surnames.csv", header = None)
    i = random.randint(0, sn.shape[0])
    last_name = sn.loc[i,0]

    fn = pandas.read_csv("utils/firstnames.csv", header = None)
    i = random.randint(0, fn.shape[0]-1)
    first_name = fn.loc[i,0]
    name = last_name + "  " + first_name


    atributes = ['name','age','position','secondary position','scheme','play_calling','team_chemistry','player_developpement','teaching','discipline']
    offense_position = ["QB","RB","WR","TE","OL"]
    defense_position = ["DL","LB","DB"]
    offense_schemes = ["Vertical Passing","Option","Power Running","West Coast","Custom"]
    defense_schemes = ["Cover 3","Man to Man","Cover 2/4", "Heavy Blitz","Custom"]
    age = numpy.random.randint(30, 80)
    arr1 = numpy.random.randint(40, 100, size=5)
    increments = numpy.random.randint(1, 26, size=5)
    arr2 = arr1 + increments
    if side == "ST":
        ability =  [name,age,"ST","",""]+arr1.tolist()
        potential =  [name,age,"ST","",""]+arr2.tolist()
    elif side == "OFF":
        position = random.choice(offense_position)
        sec_position = random.choice(offense_position + [""])
        scheme = random.choice(offense_schemes)
        ability =  [name,age,position,sec_position,scheme]+arr1.tolist()
        potential =  [name,age,position,sec_position,scheme]+arr2.tolist()
    elif side == "DEF":
        position = random.choice(defense_position)
        sec_position = random.choice(defense_position + [""])
        scheme = random.choice(defense_schemes)
        ability =  [name,age,position,sec_position,scheme]+arr1.tolist()
        potential =  [name,age,position,sec_position,scheme]+arr2.tolist()


    return ability

def generate_coaches(off_n,def_n,st_n, initial = False):
    output = pandas.DataFrame(columns = ['name','age','position','secondary position','scheme','play_calling','team_chemistry','player_developpement','teaching','discipline'])
    for i in range(0, off_n):
        output.loc[output.shape[0]] = create_coach()
    for i in range(0, def_n):
        output.loc[output.shape[0]] = create_coach(side = "DEF")
    for i in range(0, st_n):
        output.loc[output.shape[0]] = create_coach(side = "ST")


    output["coach_id"] = generate_unique_ids(len(output))
    if initial == True:
        output.to_csv("Coaches/coaches.csv")
    else:
        coachs  = pandas.read_csv("Coaches/coaches.csv")
        output = pandas.concat([coachs,output])
        output.to_csv("Coaches/coaches.csv")
    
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
    


    if position == "HC":
        available_coaches["grade"] = (available_coaches["team_chemistry"] + available_coaches["discipline"]) / 2
    elif position in ["OC","DC","ST"] :
        available_coaches["grade"] = (available_coaches["play_calling"] + available_coaches["teaching"]) / 2
    else:
        available_coaches["grade"] = (available_coaches["player_developpement"] )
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
    

def increment_year_coaches():
    team_coaches = pandas.read_csv("Coaches/team_coaches.csv")
    team_coaches["contract"] = team_coaches["contract"] - 1
    team_coaches = team_coaches[team_coaches["contract"]!=0]
    team_coaches.to_csv("Coaches/team_coaches.csv", index = False)

    coaches = pandas.read_csv("Coaches/coaches.csv")
    coaches["age"] = coaches["age"] +1
    coaches.to_csv("Coaches/coaches.csv", index = False)




def position_coach_offseason(position):
    team_df = pandas.read_csv("Teams/team_info.csv", sep = ";")
    teams = team_df["Team"].tolist()
    team_coaches = pandas.read_csv("Coaches/team_coaches.csv")

    ## HC Hirings
    hc_coachs = team_coaches[team_coaches['Position'] == position]
    hc_teams = hc_coachs['Team'].tolist()

    list_with_no_hc = [team for team in teams if team not in hc_teams]
    random.shuffle(list_with_no_hc)
    for team in list_with_no_hc:
        hire_coaches(team,position)

def coaches_firings(year):
    standings = pandas.read_csv(f"Games/{year-1}/season_standings.csv")
    total_games = standings['Wins'] + standings['Losses'] + standings['Ties']
    
    # Évite la division par zéro
    total_games = total_games.replace(0, 1)
    
    # Probabilité de licenciement simple : moins le taux de victoire, plus la probabilité
    win_rate = (standings['Wins'] + 0.5 * standings['Ties']) / total_games
    fire_prob = []

    for wr, w in zip(win_rate, standings['Wins']):
        if w <= 3:
            prob = numpy.random.uniform(0.95, 0.99)
        elif 4 <= w <= 5:
            prob = numpy.random.uniform(0.7, 0.85)
        elif 6 <= w <= 8:
            prob = numpy.random.uniform(0.3, 0.5)
        elif 9 <= w <= 10:
            prob = numpy.random.uniform(0.10, 0.2)
        else:  # w > 10
            prob = numpy.random.uniform(0.01, 0.05)
        fire_prob.append(prob)
    
    standings['fire_prob'] = fire_prob
    random_vals = numpy.random.rand(len(standings))
    standings['HC_fired'] = random_vals <= standings['fire_prob']
    list_fired = standings[standings['HC_fired'] == True]
    list_retained = standings[standings['HC_fired'] == False]

    team_coaches = pandas.read_csv("Coaches/team_coaches.csv")
    team_coaches.loc[(team_coaches['Team'].isin(list_retained['Team'].tolist())) & (team_coaches['Position'] == "HC") & (team_coaches['contract'] == 1), "contract"] = random.randint(2,5)
    team_coaches.to_csv("Coaches/team_coaches.csv", index = False)


    team_coaches  = team_coaches[~((team_coaches['Team'].isin(list_fired['Team'].tolist())) & (team_coaches['Position'] == "HC"))]

    team_coaches.to_csv("Coaches/team_coaches.csv", index = False)
    
def coaches_retirements():
    coaches = pandas.read_csv("Coaches/coaches.csv")
    prob = (coaches['age'] - 60) * 0.05  # 5% par année au-dessus de retirement_age
    prob = numpy.clip(prob, 0, 0.99)           # bornée entre 0 et max_prob
    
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
def coaches_offseason(year):

    coaches_retirements()
    coaches_firings(year)
    increment_year_coaches()
    generate_coaches(60,60,15)
    position_coach_offseason("HC")
    position_coach_offseason("OC")
    position_coach_offseason("DC")
    position_coach_offseason("ST")
    position_coach_offseason("QB")
    position_coach_offseason("RB")
    position_coach_offseason("WR")
    position_coach_offseason("TE")
    position_coach_offseason("OL")
    position_coach_offseason("DL")
    position_coach_offseason("LB")
    position_coach_offseason("DB")