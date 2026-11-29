import pandas
import random
import math
def main(year = 2024,initial = False):
    teams = pandas.read_csv("Teams/team_info.csv", sep = ";")
    teams = list(teams.Team)
    

    

    if initial == False:
        standings = pandas.read_csv(f"Games/{year-1}/season_standings.csv")
        standings = standings.sort_values(by=['Wins','Losses','Ties'], ascending=[True,False,False])


        teams = list(standings.Team)

        order_draft = teams * 7
        output_df = pandas.DataFrame(columns = ['Teams','Round','Pick'])
        output_df['Teams'] = order_draft
        output_df['Pick'] = range(1, len(order_draft)+1)
        nb_rounds = 7
        l_rounds =[]
        for i in range(1,nb_rounds+1):
            l_rounds= l_rounds + [i] * len(teams)
        output_df['Round'] = l_rounds

        picks_value = pandas.read_csv("Draft/picks_value.csv")
        draft_capital = pandas.read_csv("Rosters/draft_capital.csv")
        picks_value = picks_value.merge(output_df, on = ['Pick'])
        current_draft_capital = draft_capital[draft_capital['Year'] == year]
        current_draft_capital = current_draft_capital.merge(picks_value[['Teams','Value','Round','Pick']], left_on = ['Team','Round'], right_on = ['Teams','Round'], how = 'left')
        current_draft_capital['Value'] = current_draft_capital['Value_y']
        current_draft_capital['Pick'] = current_draft_capital['Pick_y']
        current_draft_capital = current_draft_capital[['Team','Round','Year','Owner','Pick','Value']]


        draft_capital = pandas.concat([draft_capital[draft_capital['Year'] != year], current_draft_capital], ignore_index=True)
        draft_capital.to_csv("Rosters/draft_capital.csv", index = False)


        output_df = output_df.merge(current_draft_capital[['Team','Round','Pick','Owner']], left_on = ['Teams','Round'], right_on = ['Team','Round'], how = 'left')
        output_df['Pick'] = output_df['Pick_x']
        output_df['Teams'] = output_df['Owner']
        output_df = output_df[['Teams','Round','Pick']]



    else:
        random.shuffle(teams)
        order_draft = []
        for i in range(0,69):
            
            order_draft = order_draft + teams
            teams.reverse()
        output_df = pandas.DataFrame(columns = ['Teams','Round','Pick'])
        output_df['Teams'] = order_draft
        output_df['Pick'] = range(1, len(order_draft)+1)
        nb_rounds = 69
        l_rounds =[]
        for i in range(1,nb_rounds+1):
            l_rounds= l_rounds + [i] * len(teams)
        output_df['Round'] = l_rounds 
    output_df.to_csv("Draft/draft_order.csv")
