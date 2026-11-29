import pandas
def init_table():
    output_df = pandas.DataFrame(columns = ['team','player'])
    output_df.to_csv("Rosters/roster_table.csv")

    full_roster_df = pandas.read_csv("Rosters/roster_table.csv")
    full_roster_df = pandas.DataFrame(columns = full_roster_df.columns)
    full_roster_df.to_csv("Rosters/full_roster.csv")



def create_full_table():
    roster_table = pandas.read_csv("Rosters/roster_table.csv")
    teams =  pandas.read_csv("Teams/team_info.csv", sep = ";")
    players =  pandas.read_csv("Players/all_players_ratings.csv")
    teams['index'] = teams.index
    merged_df = roster_table.merge(teams, how = 'left', left_on = "team", right_on = "index")
    merged_df = merged_df.merge(players, how = 'left', left_on = "player", right_on = "player_id")
    merged_df.to_csv("Rosters/full_roster.csv")

