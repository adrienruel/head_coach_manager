import pandas
def main():
    prospects = pandas.read_csv("Draft/all_prospects_ratings.csv")
    all_players = pandas.read_csv("Players/all_players_ratings.csv")
    potential_prospects = pandas.read_csv("Draft/all_prospects_potentials.csv")
    all_players_potentials = pandas.read_csv("Players/all_players_potentials.csv")




    # Photographie à l'arrivée dans la ligue : sert à repérer plus tard les busts et les gems
    prospects = prospects.copy()
    prospects["entry_grade"] = prospects["grade"]
    prospects["entry_potential_grade"] = prospects["player_id"].map(
        potential_prospects.drop_duplicates("player_id").set_index("player_id")["potential_grade"])
    prospects["entry_age"] = prospects["age"]
    for col in ["dev_coach_cum", "dev_drive_cum", "dev_luck_cum"]:
        prospects[col] = 0.0

    final_all_players = pandas.concat([all_players,prospects])
    final_all_potentials = pandas.concat([all_players_potentials,potential_prospects])
    final_all_players = final_all_players.reset_index(drop = True)
    final_all_potentials = final_all_potentials.reset_index(drop = True)


    final_all_players.to_csv("Players/all_players_ratings.csv", index=False)
    final_all_potentials.to_csv("Players/all_players_potentials.csv", index=False)