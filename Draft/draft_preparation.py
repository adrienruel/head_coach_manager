import pandas
def main():
    prospects = pandas.read_csv("Draft/all_prospects_ratings.csv")
    all_players = pandas.read_csv("Players/all_players_ratings.csv")
    potential_prospects = pandas.read_csv("Draft/all_prospects_potentials.csv")
    all_players_potentials = pandas.read_csv("Players/all_players_potentials.csv")




    final_all_players = pandas.concat([all_players,prospects])
    final_all_potentials = pandas.concat([all_players_potentials,potential_prospects])
    final_all_players = final_all_players.reset_index(drop = True)
    final_all_potentials = final_all_potentials.reset_index(drop = True)


    final_all_players.to_csv("Players/all_players_ratings.csv")
    final_all_potentials.to_csv("Players/all_players_potentials.csv")