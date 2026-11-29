import pandas
def create_full_table():
    roster_table = pandas.read_csv("Tests/Datasets/roster_table.csv")
    teams =  pandas.read_csv("Tests/Datasets/team_info.csv", sep = ";")
    players =  pandas.read_csv("Tests/Datasets/all_players_ratings.csv")
    teams['index'] = teams.index
    merged_df = roster_table.merge(teams, how = 'left', left_on = "team", right_on = "index")
    merged_df = merged_df.merge(players, how = 'left', left_on = "player", right_on = "player_id")
    merged_df.to_csv("Tests/Datasets/full_roster.csv")
