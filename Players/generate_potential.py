import pandas as pd
import random

def main():
    # Lecture des fichiers sources
    full_ratings = pd.read_csv("Players/all_players_ratings.csv")
    att_cat = pd.read_csv("Players/attribute_cat.csv", sep=";")

    tech_modifier = 20
    phy_modifier = 10
    mental_modifier = 30

    # Copie du DF pour créer les potentiels
    output_df = full_ratings.copy()

    print(f"⚙️ Generating potentials for {len(output_df)} players...")

    # ===== 1️⃣ Génération des potentiels par attribut =====
    for index, row in output_df.iterrows():
        exp = row["exp"] + 1  # évite le div/0
        for att in att_cat.Attribute:
            if att in row and row[att] > 10:  # sécurité
                cat = att_cat.loc[att_cat["Attribute"] == att, "Category"].values[0]
                if cat == "physical":
                    potential_value = row[att] + random.randint(0, int(phy_modifier / exp))
                elif cat == "mental":
                    potential_value = row[att] + random.randint(0, int(mental_modifier / exp))
                elif cat == "technical":
                    potential_value = row[att] + random.randint(0, int(tech_modifier / exp))
                else:
                    potential_value = row[att]

                if potential_value > 99:
                    potential_value = 99

                output_df.loc[index, att] = potential_value

    # ===== 2️⃣ Calcul de la "potential_grade" selon le poste =====
    for index, row in output_df.iterrows():
        pos = row["position"]

        if pos == "QB":
            weights = [18,18,18,7,10,5,5,1,1,1,0]
            var = ["awareness","accuracy","arm_talent","speed","learning","size","durability","trucking","elusiveness","carrying","stamina"]
        elif pos == "RB":
            weights = [5,17,12,12,12,4,5,5,6,3,2,1,1,1,1,10]
            var = ["awareness","speed", "trucking", "elusiveness","carrying","size","durability","learning","stamina","catching","route running","pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength","vision"]
        elif pos == "WR":
            weights = [5,15,1,6,2,10,5,5,5,15,15,1,1,1,1]
            var = ["awareness","speed","trucking","elusiveness","carrying","size","durability","learning","stamina","catching","route running","pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength"]
        elif pos == "TE":
            weights = [5,15,3,3,2,10,5,5,5,20,20,2,2,3,3]
            var = ["awareness","speed","trucking","elusiveness","carrying","size","durability","learning","stamina","catching","route running","pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength"]
        elif pos == "OL":
            weights = [5,1,10,5,5,5,10,10,10,10]
            var = ["awareness","speed","size","durability","learning","stamina","pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength"]
        elif pos == "DL":
            weights = [5,3,10,5,5,5,7,15,15,12,12]
            var = ["awareness","speed","size","durability","learning","stamina","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding"]
        elif pos == "LB":
            weights = [5,10,5,3,5,15,10,5,5,10,5,8,8,1]
            var = ["awareness","speed","learning","size","durability","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding","stamina","man_coverage","zone_coverage","catching"]
        elif pos == "CB":
            weights = [5,15,5,3,5,2,1,1,1,1,5,17,17,1]
            var = ["awareness","speed","learning","size","durability","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding","stamina","man_coverage","zone_coverage","catching"]
        elif pos == "S":
            weights = [7,12,5,3,5,8,1,1,1,4,3,5,15,2]
            var = ["awareness","speed","learning","size","durability","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding","stamina","man_coverage","zone_coverage","catching"]
        elif pos == "K":
            weights = [3,8,8]
            var = ["awareness","kick_accuracy","kick_power"]
        elif pos == "P":
            weights = [1,8,8]
            var = ["awareness","kick_accuracy","kick_power"]
        else:
            continue

        weights = [x / sum(weights) for x in weights]
        grade = sum(row[v] * w for v, w in zip(var, weights) if v in row)
        output_df.loc[index, "potential_grade"] = grade

    # ===== 3️⃣ Ajout de l’ID joueur =====
    # On conserve exactement le même player_id que dans les ratings
    if "player_id" in full_ratings.columns:
        output_df["player_id"] = full_ratings["player_id"]

    # ===== 4️⃣ Export final =====
    output_df.to_csv("Players/all_players_potentials.csv", index=False)
    print("✅ Potentials generated successfully and saved with player IDs.")
