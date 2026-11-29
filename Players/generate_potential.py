import pandas as pd
import random
from Players.players_progression import compute_grades, _weights_by_position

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

    # ===== 2️⃣ Calcul de la "potential_grade" (mêmes pondérations que la progression) =====
    weights_df = pd.read_csv("Players/Players_weights.csv", sep=";")
    output_df["potential_grade"] = compute_grades(output_df, _weights_by_position(weights_df))

    # ===== 3️⃣ Ajout de l’ID joueur =====
    # On conserve exactement le même player_id que dans les ratings
    if "player_id" in full_ratings.columns:
        output_df["player_id"] = full_ratings["player_id"]

    # ===== 4️⃣ Export final =====
    output_df.to_csv("Players/all_players_potentials.csv", index=False)
    print("✅ Potentials generated successfully and saved with player IDs.")
