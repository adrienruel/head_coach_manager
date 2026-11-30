import pandas
import random
from Players.players_progression import compute_grades, _weights_by_position



def main():
    full_ratings = pandas.read_csv("Draft/all_prospects_ratings.csv")
    att_cat = pandas.read_csv("Players/attribute_cat.csv", sep = ";")
    tech_modifier = 25
    phy_modifier = 10
    mental_modifier = 40
    output_df = full_ratings.copy()

    for index,row in output_df.iterrows():
        exp = row['exp']
        exp = exp+1
        for att in att_cat.Attribute:
            
            if row[att] > 10:
                cat = att_cat[att_cat['Attribute'] == att].Category
                if cat.values[0] not in ["durability","size"]:
                    if cat.values[0] == 'physical':
                        potential_value = row[att] + random.randint(0,int(phy_modifier/exp))
                    if cat.values[0] == 'mental':
                        potential_value = row[att] + random.randint(0,int(mental_modifier/exp))
                    if cat.values[0] == 'technical':
                        potential_value = row[att] + random.randint(0,int(tech_modifier/exp))
                    if potential_value > 99:
                        potential_value = 99 
                    output_df.loc[index,att] = potential_value
    weights_df = pandas.read_csv("Players/Players_weights.csv", sep=";")
    output_df["potential_grade"] = compute_grades(output_df, _weights_by_position(weights_df))

    output_df.to_csv("Draft/all_prospects_potentials.csv")
    