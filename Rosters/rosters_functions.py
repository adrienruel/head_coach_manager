import pandas
import numpy as np
import Teams.team_needs_generate as team_needs_generate
import os
import random
import config
from concurrent.futures import ThreadPoolExecutor

def init_table():
    output_df = pandas.DataFrame(columns=['team', 'player', 'contract'])
    output_df.to_csv("Rosters/roster_table.csv", index=False)


def create_full_table():
    roster_table = pandas.read_csv("Rosters/roster_table.csv")
    teams = pandas.read_csv("Teams/team_info.csv", sep=";")
    players = pandas.read_csv("Players/all_players_ratings.csv")

    teams['index'] = teams.index
    merged_df = roster_table.merge(teams, how='left', left_on="team", right_on="index")
    merged_df = merged_df.merge(players, how='left', left_on="player", right_on="player_id")
    merged_df['contract'] = np.random.randint(1, 6, size=merged_df.shape[0])
    merged_df.to_csv("Rosters/full_roster.csv", index=False)


def update_contracts():
    full_roster = pandas.read_csv("Rosters/roster_table.csv")
    contracts = pandas.read_csv("Rosters/contracts.csv")
    full_roster['contract'] = full_roster['contract'] - 1
    full_roster.loc[full_roster['contract'] < 0, 'contract'] = 0
    list_fa = full_roster[full_roster['contract'] == 0]
    list_fa = list_fa['player'].tolist()
    full_roster = full_roster[full_roster['contract'] > 0]
    full_roster.to_csv("Rosters/roster_table.csv", index=False)

    contracts = contracts[~contracts['Player'].isin(list_fa)]
    contracts.to_csv("Rosters/contracts.csv", index=False)
    config.SALARY_CAP = config.SALARY_CAP*1.05
    create_full_table()


def list_free_agents():
    players_df = pandas.read_csv("Players/all_players_ratings.csv")
    rosters_df = pandas.read_csv("Rosters/roster_table.csv")

    list_players_in_team = rosters_df.player
    free_agents = players_df[~players_df['player_id'].isin(list_players_in_team)]
    return free_agents


def team_free_agents_eval(team):
    free_agents = list_free_agents()
    players_eval = pandas.read_csv("Teams/team_players_evaluation.csv")
    team_eval = players_eval[players_eval['Team'] == team]
    free_agents_team_eval = team_eval[team_eval['Player'].isin(free_agents.name)]
    return free_agents_team_eval


def conduct_free_agency():
    free_agents = list_free_agents()
    free_agents = free_agents.sort_values('grade', ascending=False).head(100)
    players_eval = pandas.read_csv("Teams/team_players_evaluation.csv")
    rosters = pandas.read_csv("Rosters/roster_table.csv")
    players_id = pandas.read_csv("Players/all_players_ratings.csv")
    teams = pandas.read_csv("Teams/team_info.csv", sep=";")
    contracts = pandas.read_csv("Rosters/contracts.csv")
    teams['index'] = teams.index
    teams_needs = pandas.read_csv("Teams/team_needs.csv")
    players_eval = players_eval.merge(teams, how='left', left_on="Team", right_on="Team")
    for index,row in free_agents.iterrows():
        fa_df = pandas.DataFrame(columns = ['Player','Team','Offer'])
        for t in teams['Team']:
            fa_position = row['position']
            need = teams_needs.loc[teams_needs['Team'] == t, fa_position]
            fa_df.loc[fa_df.shape[0]] = [row['name'],t,calculate_offer(row['name'],t,need.values[0])]
        fa_df = fa_df.sort_values(['Offer'],ascending = False)
        player_id = players_id.loc[players_id['name'] == fa_df['Player'].values[0], 'player_id'].iloc[0]
        top_team = fa_df.head(1)['Team'].values[0]
        team_index = teams.loc[teams['Team'] == top_team,"index"]
        rosters.loc[len(rosters)] = [team_index.values[0], player_id, np.random.randint(1, 6)]
        contracts.loc[len(contracts)] = fa_df.head(1)['Offer'].values[0]
        create_full_table()
        team_needs_generate.main()



def fill_roster(team):
    roster_minimum = pandas.read_csv("Rosters/roster_minimum.csv", sep=";")
    full_roster = pandas.read_csv("Rosters/full_roster.csv")
    players_df = pandas.read_csv("Teams/team_players_evaluation.csv")
    players_id = pandas.read_csv("Players/all_players_ratings.csv")
    players_df = players_df[players_df['Team'] == team]
    teams = pandas.read_csv("Teams/team_info.csv", sep=";")
    teams['index'] = teams.index
    team_roster = full_roster[full_roster['Team'] == team]

    for pos in roster_minimum.position:
        minimum_value = roster_minimum.loc[roster_minimum['position'] == pos, 'minimum'].values[0]
        team_position = team_roster[team_roster['position'] == pos]
        if minimum_value > team_position.shape[0]:
            new_team_number = team_position.shape[0]
            while new_team_number < minimum_value:
                fas = team_free_agents_eval(team)
                fas_position = fas[fas['Position'] == pos]
                fas_position = fas_position.sort_values('Final Grade', ascending=False)
                top_fa = fas_position.head(1)['Player'].values[0]

                player_id = players_id.loc[players_id['name'] == top_fa, 'player_id'].iloc[0]
                team_index = teams.loc[teams['Team'] == team].index.values[0]

                roster_table = pandas.read_csv("Rosters/roster_table.csv")
                roster_table.loc[len(roster_table)] = [team_index, player_id, 1]
                roster_table.to_csv("Rosters/roster_table.csv", index=False)


                contracts_table = pandas.read_csv("Rosters/contracts.csv")
                contracts_table.loc[len(contracts_table)] = [team_index, player_id, 1000000]
                contracts_table.to_csv("Rosters/contracts.csv", index=False)

                create_full_table()

                full_roster = pandas.read_csv("Rosters/full_roster.csv")
                team_roster = full_roster[full_roster['Team'] == team]
                team_position = team_roster[team_roster['position'] == pos]
                new_team_number = team_position.shape[0]
    return


def fill_roster_all_teams():
    create_full_table()
    teams = pandas.read_csv("Teams/team_info.csv", sep=";")
    for t in teams.Team:
        print("Filling roster for", t)
        fill_roster(t)


def roster_cuts(n_players, team):
    full_roster = pandas.read_csv("Rosters/full_roster.csv")
    team_roster = full_roster[full_roster['Team'] == team]
    roster_minimum = pandas.read_csv("Rosters/roster_minimum.csv", sep=";")
    players_eval = pandas.read_csv("Teams/team_players_evaluation.csv")
    players_df = pandas.read_csv("Players/all_players_ratings.csv")
    team_players_eval = players_eval[players_eval['Team'] == team]
    list_cuts = []

    # --- Étape 1 : coupes par position max_active
    for pos in roster_minimum.position:
        max_active_value = roster_minimum.loc[roster_minimum['position'] == pos, 'maximum_active'].values[0]
        team_position = team_roster[team_roster['position'] == pos]

        team_position_eval = team_players_eval[team_players_eval['Position'] == pos]
        team_position_eval = team_position_eval[team_position_eval['Player'].isin(team_position['name'])]
        team_position_eval = team_position_eval.sort_values('Grade')

        nb_players_to_cut = team_position.shape[0] - max_active_value
        if nb_players_to_cut > 0:
            players_to_cut = team_position_eval.head(nb_players_to_cut)
            list_cuts += list(players_to_cut.Player)

    # --- Retire ces joueurs
    players_to_remove = players_df.loc[players_df['name'].isin(list_cuts), 'player_id']
    roster_table = pandas.read_csv("Rosters/roster_table.csv")
    contracts = pandas.read_csv("Rosters/contracts.csv")
    roster_table = roster_table[~roster_table['player'].isin(players_to_remove)]
    contracts = contracts[~contracts['Player'].isin(players_to_remove)]
    roster_table.to_csv("Rosters/roster_table.csv", index=False)
    contracts.to_csv("Rosters/contracts.csv", index=False)
    create_full_table()

    # --- Étape 2 : coupes supplémentaires pour atteindre n_players
    full_roster = pandas.read_csv("Rosters/full_roster.csv")
    team_roster = full_roster[full_roster['Team'] == team]
    team_players_eval = players_eval[players_eval['Team'] == team]
    team_players_eval = team_players_eval[team_players_eval['Player'].isin(team_roster.name)]

    potential_cuts = pandas.DataFrame(columns=["Player", "Position", "Grade", "Potential Grade", "Final Grade", "Team"])
    for pos in roster_minimum.position:
        min_active_value = roster_minimum.loc[roster_minimum['position'] == pos, 'minimum'].values[0]
        team_position = team_roster[team_roster['position'] == pos]
        team_position_eval = team_players_eval[team_players_eval['Position'] == pos]
        team_position_eval = team_position_eval[team_position_eval['Player'].isin(team_position['name'])]
        team_position_eval = team_position_eval.sort_values('Grade')
        n = team_position_eval.shape[0] - min_active_value
        if n > 0:
            tmp_position_df = team_position_eval.head(n)
            potential_cuts = pandas.concat([potential_cuts, tmp_position_df])

    potential_cuts = potential_cuts.sort_values('Grade')
    list_cuts = potential_cuts.head(team_roster.shape[0] - n_players)
    list_cuts = list(list_cuts.Player)
    players_to_remove = players_df.loc[players_df['name'].isin(list_cuts), 'player_id']

    roster_table = pandas.read_csv("Rosters/roster_table.csv")
    contracts = pandas.read_csv("Rosters/contracts.csv")
    roster_table = roster_table[~roster_table['player'].isin(players_to_remove)]
    contracts = contracts[~contracts['Player'].isin(players_to_remove)]
    roster_table.to_csv("Rosters/roster_table.csv", index=False)
    contracts.to_csv("Rosters/contracts.csv", index=False)
    create_full_table()


def all_teams_roster_cuts(n_players):
    teams = pandas.read_csv("Teams/team_info.csv", sep=";")
    for t in teams.Team:
        roster_cuts(n_players, t)


def initiate_draft_capital():
    teams = pandas.read_csv("Teams/team_info.csv", sep=";")["Team"]

    years = range(2025, 2028)
    rounds = range(1, 8)

    # Produit cartésien via MultiIndex
    df = (
        pandas.MultiIndex.from_product([teams, rounds, years], names=["Team", "Round", "Year"])
        .to_frame(index=False)
    )
    picks_value = pandas.read_csv("Draft/picks_value.csv")
    df["Owner"] = df["Team"]
    df['Pick'] = 1000 * df['Round']
    df = df.merge(picks_value, how='left', left_on='Pick', right_on='Pick')
    df= df.drop(columns=['Unnamed: 0'])
    df.to_csv("Rosters/draft_capital.csv", index=False)

    return df  # utile si tu veux voir le résultat



def calculate_offer(player, team, need="No Need", salary_cap=config.SALARY_CAP):
    players_eval = pandas.read_csv("Teams/team_players_evaluation.csv")
    
    team_info = pandas.read_csv("Teams/team_info.csv", sep=";")
    team_info['index'] = team_info.index
    n_missing = get_number_of_needed_players(team)
    # --- REMAINING CAP ---
    if os.path.exists("Rosters/contracts.csv"):
        contracts = pandas.read_csv("Rosters/contracts.csv")
        contracts = contracts.merge(team_info, left_on=['Team'], right_on=['index'])
        contracts = contracts.groupby(['Team_x', 'Team_y']).sum().reset_index()
        if contracts[contracts['Team_y'] == team].shape[0] > 0:
            remaining_cap = salary_cap - contracts.loc[contracts['Team_y'] == team, 'Offer'].values[0]
            remaining_cap = remaining_cap - n_missing * 1_000_000
        else:
            remaining_cap = salary_cap - 53_000_000
    else:
        remaining_cap = salary_cap - 53_000_000
    # --- PLAYER INFO ---
    team_eval = players_eval[ (players_eval['Team'] == team)]
    player_eval = players_eval[(players_eval['Player'] == player) & (players_eval['Team'] == team)]
    max_grade = team_eval['Final Grade'].max()
    mean_grade = team_eval['Final Grade'].mean()
    max_remaining_cap = remaining_cap * 0.75

    grade = player_eval['Final Grade'].values[0]
    # --- CALCUL EXPONENTIEL CALIBRÉ ---
    min_salary = 1_000_000

    # Normaliser la note entre 0 et 1
    # 0 pour le joueur moyen, 1 pour le meilleur joueur
    grade_ratio = (grade - mean_grade) / (max_grade - mean_grade)
    # S'assurer que grade_ratio est entre 0 et 1
    grade_ratio = max(0, min(1, grade_ratio))

    # Calcul exponentiel du salaire
    # Joueur moyen (grade_ratio = 0) → 1% du cap
    # Meilleur joueur (grade_ratio = 1) → 12% du cap
    base_percentage = 0.01  # 1% pour joueur moyen
    max_percentage = 0.10   # 12% pour meilleur joueur

    # Fonction exponentielle pour créer une courbe
    # Plus la note est élevée, plus l'augmentation est forte
    salary_percentage = base_percentage + (max_percentage - base_percentage) * (grade_ratio ** 2)

    calculated_salary = salary_cap * salary_percentage
    # --- MULTIPLICATEURS ---
    position_multiplier = {
        "QB": 2.0,
        "WR": 1.3,
        "RB": 0.9,
        "TE": 1.0,
        "OL": 1.1,
        "DE": 1.4,
        "DT": 1.3,
        "LB": 1.2,
        "CB": 1.3,
        "S": 1.1,
        "K": 0.7,
        "P": 0.6
    }

    need_multiplier = {
        "Filled": 0.5,
        "No Need": 1,
        "Need": 1.05,
        "Heavy Need": 1.1,
        "No Room": 0.2
    }
    position = player_eval['Position'].values[0]
    multiplier = position_multiplier.get(position, 1.0)
    multiplier_need = need_multiplier.get(need, 1.0)
    
    offer = calculated_salary * multiplier * multiplier_need
    offer = min(offer, max_remaining_cap)
    if offer < min_salary:
        offer = min_salary
    return int(offer)


def calculate_market_value(player):
    players_eval = pandas.read_csv("Teams/team_players_evaluation.csv")

    # Info du joueur
    player_eval = players_eval[players_eval['Player'] == player]
    position = player_eval['Position'].values[0]
    grade = player_eval['Final Grade'].values[0]

    # Ligues stats pour calibrer
    league_pos = players_eval[players_eval['Position'] == position]
    pos_mean = league_pos['Final Grade'].mean()
    pos_max  = league_pos['Final Grade'].max()

    # Normalisation du grade
    grade_ratio = (grade - pos_mean) / (pos_max - pos_mean)
    grade_ratio = max(0, min(1, grade_ratio))

    # Base % du cap théorique (tu peux prendre ton SALARY_CAP)
    base_cap = config.SALARY_CAP

    # Courbe exponentielle (même style que ton code)
    base_percentage = 0.015   # 1.5% du cap pour un joueur moyen
    max_percentage  = 0.14    # 14% pour un joueur élite (marché libre > demande interne)

    salary_percentage = base_percentage + (max_percentage - base_percentage) * (grade_ratio ** 2)

    # ---- POSITION MULTIPLIERS ----
    position_multiplier = {
        "QB": 2.0,
        "WR": 1.3,
        "RB": 0.9,
        "TE": 1.0,
        "OL": 1.1,
        "DE": 1.4,
        "DT": 1.3,
        "LB": 1.2,
        "CB": 1.3,
        "S": 1.1,
        "K": 0.7,
        "P": 0.6
    }

    mult_pos = position_multiplier.get(position, 1.0)



    value = base_cap * salary_percentage * mult_pos 

    return int(max(1_000_000, value))
def apply_offers_to_all_players():
    teams = pandas.read_csv("Teams/team_info.csv", sep=";")["Team"]
    teams_rosters = pandas.read_csv("Rosters/full_roster.csv")

    offers_list = []

    for team in teams:
        print(f"Applying offers for team: {team}")
        team_players = teams_rosters[teams_rosters['Team'] == team]
        for _, row in team_players.iterrows():
            
            player = row['name']
            offer = calculate_offer(player, team)
            offers_list.append({
                "Team": row['index_x'],
                "Player": row['player_id'],
                "Offer": offer
            })

            offers_df = pandas.DataFrame(offers_list)
            offers_df.to_csv("Rosters/contracts.csv", index=False)

def get_number_of_needed_players(team):
    if os.path.exists("Rosters/contracts.csv"):
        contracts = pandas.read_csv("Rosters/contracts.csv")
        team_info = pandas.read_csv("Teams/team_info.csv", sep=";")
        team_info['index'] = team_info.index
        contracts = contracts.merge(team_info, left_on=['Team'], right_on=['index'])
        team_contracts = contracts[contracts['Team_y'] == team]
        n = team_contracts.shape[0]
        if n > 53:
            n = 53

    else:
        n = 0
    return 53 - n



def resigning_players(team):
    roster_table = pandas.read_csv("Rosters/roster_table.csv")
    team_info = pandas.read_csv("Teams/team_info.csv", sep=";")
    players_df = pandas.read_csv("Players/all_players_ratings.csv")
    full_roster = pandas.read_csv("Rosters/full_roster.csv")
    contracts = pandas.read_csv("Rosters/contracts.csv")
    
    team_info['index'] = team_info.index
    teams_needs = pandas.read_csv("Teams/team_needs.csv")
    team_info = team_info.loc[team_info['Team'] == team,'index'].values[0]
    team_player_eval = pandas.read_csv("Teams/team_players_evaluation.csv")
    upcoming_fa = roster_table[(roster_table['contract'] == 1) & (roster_table['team'] == team_info)]
    for index, row in upcoming_fa.iterrows():
        
        playerid = row['player']
        
        players_df_tmp = players_df[players_df['player_id'] == playerid]
        full_roster_tmp = full_roster[full_roster['player_id'] != playerid]
        
        full_roster_tmp.to_csv("Rosters/full_roster.csv",index = False)
        
        team_needs_generate.main()
        create_full_table()
        
        fa_position = players_df.loc[players_df['player_id'] == playerid,"position"]
        need = teams_needs.loc[teams_needs['Team'] == team, fa_position]
        
        team_player_eval_tmp = team_player_eval[team_player_eval['Team'] == team]
        team_player_eval_tmp = team_player_eval_tmp[team_player_eval_tmp['Player'] == players_df_tmp.iloc[0]['name']]
        

        offer = calculate_offer(players_df_tmp.iloc[0]['name'], team, need=need.iloc[0][fa_position].values[0])
        print(offer)
        print(expectation)
        expectation = calculate_market_value(players_df_tmp.iloc[0]['name']) * 0.75
        
        if offer > expectation:
            print(playerid)
            print("RESIGNED")
            new_roster = roster_table[roster_table['player']!= playerid]
            new_roster.loc[new_roster.shape[0]] = [team_info,playerid, random.randint(2,6)]
            new_contracts = contracts[contracts['Player'] != playerid]
            new_contracts.loc[new_contracts.shape[0]] = [team_info,playerid,offer]
            new_roster.to_csv("Rosters/roster_table.csv", index = False)
            new_contracts.to_csv("Rosters/contracts.csv", index = False)
            create_full_table()
            

def resign_players_all_team():
    team_info = pandas.read_csv("Teams/team_info.csv", sep=";")
    teams = team_info['Team'].tolist()

    # Ajuste max_workers selon ton CPU (4–8 est souvent optimal)
    with ThreadPoolExecutor(max_workers=8) as executor:
        executor.map(resigning_players, teams)
