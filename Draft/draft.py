import pandas
import time
import ast
from Teams import team_needs_generate
import numpy as np
def main(fast_mode = True, trading = True):
    

    draftboards = pandas.read_csv("Draft/draftboards.csv")


    draft_recap = pandas.DataFrame(columns = ['Teams','Round','Pick','Player','Position'])
    i = 0
    best_players = pandas.read_csv("Draft/all_prospects_espn.csv")
    best_players = best_players.sort_values("grade", ascending = False)
    order_draft = pandas.read_csv("Draft/draft_order.csv")
    n_pick = order_draft.shape[0]
    
    team_philosophy = pandas.read_csv("Teams/draft_philosophy.csv")
    trade_log = pandas.DataFrame(columns = ['Round','Pick','Traded Down','Traded Up','Compensation'])
    draft_capital = pandas.read_csv("Rosters/draft_capital.csv")
    draft_capital.loc[draft_capital['Pick'] > 500,'Pick'] = draft_capital.loc[draft_capital['Pick'] > 500,'Pick'] + draft_capital.loc[draft_capital['Pick'] > 500,'Year'] - 2000
    draft_capital.to_csv("Rosters/draft_capital.csv", index = False)
    i_trade = 0
    while i < n_pick:
        draft_capital = pandas.read_csv("Rosters/draft_capital.csv")
        
        if fast_mode == False:
            print("The " + order_draft.loc[i,'Teams']+ " are on the clock")
            print('#########################')
            time.sleep(5)
            print("Here are the team needs : " )
        needs = pandas.read_csv("Teams/team_needs.csv")
        needs = needs[needs['Team'] == order_draft.loc[i,'Teams']]
        if fast_mode == False:
            print(needs)
            print('######################################')

            time.sleep(5)

            print("Here are the top 10 prospects")
        
        
            tmp_best_players = best_players.head(10)
            print(tmp_best_players[['name','position','grade']])
        selection = i+1
        if fast_mode == False:
            print("##########################################")

        db = draftboards[draftboards['Team'] == order_draft.loc[i,'Teams']]
        db = db.sort_values("Final Grade", ascending = False)
        
        if fast_mode == False:
            time.sleep(5)
            print("Team Draftboard")
            print(db.head(10))

            print("########################")






        if trading == True:
            print(selection)
            pick_value = draft_capital[draft_capital['Pick'] == selection]
            pick_value = pick_value[['Value']]
            offering_value = pick_value * (1 + (8 -order_draft.loc[i,'Round']) /400)
            tmp_team_philosophy = team_philosophy[team_philosophy['Team'] == order_draft.loc[i,'Teams']]
            
            top_two_db = db.iloc[0:2]
            top_two_db_1 = top_two_db.iloc[0]['Grade']
            top_two_db_2 = top_two_db.iloc[1]['Grade']
            diff = top_two_db_1 - top_two_db_2
            diff = 1 + (diff/100)


            if tmp_team_philosophy.iloc[0]['Trading_tendency'] == "Heavy_Trader":
                offering_value = offering_value * 0.998
            elif tmp_team_philosophy.iloc[0]['Trading_tendency'] == "Light_Trader":
                offering_value = offering_value * 1.002

            if tmp_team_philosophy.iloc[0]['Trading_direction'] == "Trade_Down":
                offering_value = offering_value * 0.995
            elif tmp_team_philosophy.iloc[0]['Trading_direction'] == "Trade_Up":
                offering_value = offering_value * 1.005  

            offering_value = offering_value * diff


            team_values = pandas.DataFrame(columns = ['Teams','Value'])
            ind = 0
            for t in team_philosophy['Team']:
                trading_value = pick_value
                tmp_team_philosophy = team_philosophy[team_philosophy['Team'] == t]
                tmp_db = draftboards[draftboards['Team'] == t]
                tmp_db = tmp_db.sort_values("Final Grade", ascending = False)
                top_two_db = tmp_db.iloc[0:2]
                top_two_db_1 = top_two_db.iloc[0]['Grade']
                top_two_db_2 = top_two_db.iloc[1]['Grade']
                diff = top_two_db_1 - top_two_db_2
                diff = 1 + (diff/100)
                if tmp_team_philosophy.iloc[0]['Trading_tendency'] == "Heavy_Trader":
                    trading_value = trading_value * 1.002 
                elif tmp_team_philosophy.iloc[0]['Trading_tendency'] == "Light_Trader":
                    trading_value = trading_value * 0.998

                if tmp_team_philosophy.iloc[0]['Trading_direction'] == "Trade_Down":
                    trading_value = trading_value * 0.998
                elif tmp_team_philosophy.iloc[0]['Trading_direction'] == "Trade_Up":
                    trading_value = trading_value * 1.002 
                trading_value = trading_value.iloc[0]['Value'] 
                trading_value = trading_value * diff
                list_app_trade = [t,trading_value]
                team_values.loc[ind] = list_app_trade
                ind = ind+1
            offering_value = offering_value.iloc[0]['Value'] 
            
            eligible_team = team_values[team_values['Value'] > offering_value]
            ind_eli = 0
            for eli_team in eligible_team['Teams']:
                eli_df = draft_capital[draft_capital['Owner'] == eli_team]
                if tmp_team_philosophy.iloc[0]['Trading_tendency'] == "Heavy_Trader":
                    eli_df.loc[:,'Value'] = eli_df.loc[:,'Value'] * 1.002
                elif tmp_team_philosophy.iloc[0]['Trading_tendency'] == "Light_Trader":
                    eli_df.loc[:,'Value'] = eli_df.loc[:,'Value'] * 0.998
                if tmp_team_philosophy.iloc[0]['Trading_direction'] == "Trade_Down":
                    eli_df.loc[:,'Value'] = eli_df.loc[:,'Value'] * 0.998
                elif tmp_team_philosophy.iloc[0]['Trading_direction'] == "Trade_Up":
                    eli_df.loc[:,'Value'] = eli_df.loc[:,'Value'] * 1.002 
                eli_df = eli_df.sort_values('Value', ascending = False)
                eli_df = eli_df.reset_index(drop=True)
                for picks_av in range(0,eli_df.shape[0]):
                    for picks_av2 in range(eli_df.shape[0],1,-1):
                        if picks_av2-picks_av <3:
                            if eli_df.loc[picks_av:picks_av2].shape[0]>0:
                                tmp_eli = eli_df.loc[picks_av:picks_av2]
                                if (tmp_eli['Value'].sum() < team_values[team_values['Teams'] == eli_team].iloc[0]['Value']) & (tmp_eli['Value'].sum() > offering_value):
                                    
                                    eligible_team.loc[eligible_team.index[ind_eli],"Trade_value"] = tmp_eli.loc[:,'Value'].sum()
                                    eligible_team.loc[eligible_team.index[ind_eli],"Trade_offer"] = str(list(tmp_eli.loc[:,'Pick']))


              
                ind_eli = ind_eli +1  
            if "Trade_value" in eligible_team.columns:
                
                m = eligible_team['Trade_value'].max()

                traded_df = eligible_team[eligible_team['Trade_value'] == m].iloc[0]
                list_picks = ast.literal_eval(traded_df['Trade_offer'])
                if len(list_picks)>1:
                
                    print("####################")
                    print("A trade has been made. The " + order_draft.loc[i,'Teams'] + " gets picks " + str(list_picks) + ". The " + traded_df['Teams'] + " are now on the clock")
                    list_app_trade = [order_draft.loc[i,'Round'],selection,order_draft.loc[i,'Teams'],traded_df['Teams'],str(list_picks)]
                    trade_log.loc[i_trade] = list_app_trade
                    i_trade = i_trade + 1
                    trading_team = order_draft.loc[i,'Teams']
                    order_draft.loc[i,'Teams'] = traded_df['Teams']
                    list_indexes = order_draft[order_draft['Pick'].isin(list_picks)].index
                    order_draft.loc[list_indexes,'Teams'] = trading_team
                    pick_draft_capital = draft_capital[(draft_capital['Pick'].isin(list_picks)) & (draft_capital['Owner'] == traded_df['Teams'])]
                    draft_capital.loc[pick_draft_capital.index,'Owner'] = trading_team
                    draft_capital.to_csv("Rosters/draft_capital.csv", index = False)
                    db = draftboards[draftboards['Team'] == traded_df['Teams']]
                    db = db.sort_values("Final Grade", ascending = False)
                    list_indexes = list_indexes -1
        db = db.sort_values("Final Grade", ascending = False)

        
        

        top_db = db.iloc[0]
        

        list_result = [order_draft.loc[i,'Teams'],order_draft.loc[i,'Round'], selection,top_db['Player'],top_db['Position']]

        
        
        if (top_db['Player'] not in list(best_players['name'].head(10))) & (order_draft.loc[i,'Round'] == 1):
            
            print("#####################")
            print("SURPRISE PICK ALERT")
        draftboards = draftboards[draftboards['Player'] != top_db['Player']]
        best_players = best_players[best_players['name'] != top_db['Player']]
        

        update_db = draftboards[draftboards['Team'] == order_draft.loc[i,'Teams']]
        update_db = update_db[update_db['Position'] == top_db['Position']]
        update_db['Final Grade'] = update_db['Final Grade'] - (3/order_draft.loc[i,'Round'])
        team_info = pandas.read_csv("Teams/team_info.csv", sep=";")
        team_index = team_info.loc[team_info['Team'] == order_draft.loc[i, 'Teams']].index.values[0]

        # --- Chargement du fichier de ratings des prospects
        prospect_ratings = pandas.read_csv("Draft/all_prospects_ratings.csv")

        # --- Trouver le player_id du joueur drafté
        if top_db['Player'] in prospect_ratings['name'].values:
            player_id = prospect_ratings.loc[prospect_ratings['name'] == top_db['Player'], 'player_id'].iloc[0]
        else:
            # Cas rare : joueur déjà dans la base principale
            update_roster = pandas.read_csv("Players/all_players_ratings.csv")
            player_id = update_roster.loc[update_roster['name'] == top_db['Player'], 'player_id'].iloc[0]

        # --- Mise à jour du roster_table avec le bon ID et un contrat aléatoire
        roster_table = pandas.read_csv("Rosters/roster_table.csv")
        new_row = pandas.DataFrame([[team_index, player_id, 5]],
                                columns=['team', 'player', 'contract'])
        roster_table = pandas.concat([roster_table, new_row], ignore_index=True)

        # --- Sauvegarde
        if 'Unnamed: 0' in roster_table.columns:
            roster_table = roster_table.drop(columns=['Unnamed: 0'])
        roster_table.to_csv("Rosters/roster_table.csv", index=False)

        salary = rookie_salary(selection)
        salary_table = pandas.read_csv("Rosters/contracts.csv")
        new_row = pandas.DataFrame([[team_index, player_id, salary]],
                                columns=['Team', 'Player', 'Offer'])
        salary_table = pandas.concat([salary_table, new_row], ignore_index=True) 

        if 'Unnamed: 0' in salary_table.columns:
            salary_table = salary_table.drop(columns=['Unnamed: 0'])
        salary_table.to_csv("Rosters/contracts.csv", index=False)

                
        team_needs_generate.main()
        
        
        if fast_mode == False:
            


            time.sleep(5)
            print("With the " +str(i+1)+ "th pick of the 2045 NFL Draft, the " + order_draft.loc[i,'Teams']+ " select ....... " + top_db['Player'] + " , " + top_db['Position'])
            print("###################################################")
        draftboards.loc[update_db.index] = update_db
        
        draft_recap.loc[len(draft_recap)] = list_result


        draft_capital = draft_capital[draft_capital['Pick'] != selection]
        draft_capital.to_csv("Rosters/draft_capital.csv", index = False)
        order_draft = order_draft.drop(index = i)
        i = i+1
        
        
    prospects = pandas.read_csv("Draft/all_prospects_espn.csv")
    prospects = prospects.drop(columns=['Unnamed: 0'])
    draft_recap = draft_recap.merge(prospects, how = "left",left_on = "Player",right_on = "name")
    draft_recap = draft_recap.drop(columns = ['name'])


    draft_capital['Pick'] = (draft_capital['Pick'] // 1000) * 1000
    draft_capital_max = draft_capital[draft_capital['Year'] ==  draft_capital['Year'].max()]
    draft_capital_max['Year'] = draft_capital_max['Year'] +1
    draft_capital = pandas.concat([draft_capital, draft_capital_max], ignore_index=True)
    draft_capital.to_csv("Rosters/draft_capital.csv", index = False)

    draft_recap.to_csv("Draft/draft_recap.csv")
    trade_log.to_csv("Draft/trade_log.csv")

def rookie_salary(selection, max_pick=224, start=9_000_000, end=1_000_000):
    # facteur de décroissance qu’on doit appliquer à chaque pick
    decay = (end / start) ** (1 / (max_pick - 1))

    salary = start * (decay ** (selection - 1))
    return round(salary)