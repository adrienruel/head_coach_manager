import pandas
import numpy
from Scripts import generate_rosters_sheet
def main(initial_draft = False):
    generate_rosters_sheet.create_full_table()
    roster = pandas.read_csv("Tests/Datasets/full_roster.csv")
    minmax = pandas.read_csv("Tests/Datasets/roster_minimum.csv", sep = ";")
    teams_df = pandas.read_csv("Tests/Datasets/team_info.csv", sep = ";")
    evaluations = pandas.read_csv("Tests/Datasets/team_players_evaluation.csv")
    teams = list(teams_df.Team)
    
    position = ["QB","RB","WR","TE","OL","DL","LB","CB","S","K","P"]
    df = pandas.DataFrame(columns = ['Team'] + position, index = teams)
    for team in set(teams):
        team_evaluations = evaluations[evaluations['Team'] == team]
        team_roster = roster[roster['Team'] == team]
        for pos  in position:
            position_roster = team_roster[team_roster['position'] == pos]
            position_min =  minmax[minmax['position'] == pos].minimum.values[0]
            position_max =  minmax[minmax['position'] == pos].maximum.values[0]
            
            if position_roster.shape[0] < position_min:
                df.loc[team,pos] = "Heavy Need"
            elif position_roster.shape[0] >= position_max:
                df.loc[team,pos] = "No Room"
            else:
                if initial_draft == True:
                    position_avg = numpy.mean(team_evaluations[team_evaluations['Position'] == pos].Grade)
                    position_max = max(team_evaluations[team_evaluations['Position'] == pos].Grade)
                else:
                    position_avg = numpy.mean(team_evaluations[team_evaluations['Position'] == pos].Grade)
                    position_max = max(team_evaluations[team_evaluations['Position'] == pos].Grade)
                nb_eval = minmax[minmax['position'] == pos].for_ratings.values[0]
                if position_roster.shape[0] > nb_eval:
                    position_roster = position_roster.sort_values('grade', ascending = False)
                    position_roster = position_roster.head(nb_eval)
                amplitude = (position_max - position_avg) /3
                total = 0
                for i in range(1,position_roster.shape[0]+1):
                    total = total + position_roster.iloc[i-1].grade * (position_roster.shape[0] + 1 - i)
                
                
                
                team_position_avg = total / sum(range(1,position_roster.shape[0]+1))
                
                if pos == "QB":
                    if position_avg > team_position_avg:
                        df.loc[team,pos] = "Heavy Need"
                    elif team_position_avg > (position_avg +  amplitude):
                        df.loc[team,pos] = "Filled"
                    elif team_position_avg > (position_avg +  0.5 * amplitude):
                        df.loc[team,pos] = "No Need"
                    else:
                        df.loc[team,pos] = "Need"

                elif pos == "WR":
                    
                    position_avg = position_avg - 2
                    if position_avg > team_position_avg:
                        df.loc[team,pos] = "Heavy Need"
                    elif team_position_avg > (position_avg +  amplitude):
                        df.loc[team,pos] = "Filled"
                    elif team_position_avg > (position_avg +  0.5 * amplitude):
                        df.loc[team,pos] = "No Need"
                    else:
                        df.loc[team,pos] = "Need"
                else:
                    if position_avg > team_position_avg:
                        df.loc[team,pos] = "Heavy Need"
                    elif team_position_avg > (position_avg + 2* amplitude):
                        df.loc[team,pos] = "Filled"
                    elif team_position_avg > (position_avg +   amplitude):
                        df.loc[team,pos] = "No Need"
                    else:
                        df.loc[team,pos] = "Need"
    df['Team'] = df.index
    df.to_csv("Tests/Datasets/team_needs.csv")
