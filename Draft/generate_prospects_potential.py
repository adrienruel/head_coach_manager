import pandas
import random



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
    for index,row in output_df.iterrows():
        if row['position'] == "QB":
            weights = [18,18,18,7,10,5,5,1,1,1,0]
            var = ["awareness","accuracy","arm_talent","speed","learning","size","durability","trucking","elusiveness","carrying","stamina"]
        elif row['position'] == "RB":
            weights = [5,17,12,12,12,4,5,5,6,3,2,1,1,1,1,10]
            var =["awareness","speed", "trucking", "elusiveness","carrying","size","durability","learning","stamina","catching","route running","pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength","vision"]
        elif row['position'] == "WR":
            weights = [5,15,1,6,2,10,5,5,5,15,15,1,1,1,1]
            var = ["awareness","speed", "trucking", "elusiveness","carrying","size","durability","learning","stamina","catching","route running","pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength"]
        elif row['position'] == "TE":
            weights = [5,15,3,3,2,10,5,5,5,20,20,2,2,3,3]
            var =["awareness","speed", "trucking", "elusiveness","carrying","size","durability","learning","stamina","catching","route running","pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength"]
        elif row['position'] == "OL":
            weights = [5,1,10,5,5,5,10,10,10,10]
            var = ["awareness","speed","size","durability","learning","stamina","pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength"]
        elif row['position'] == "DL":
            weights = [5,3,10,5,5,5,7,15,15,12,12]
            var = ["awareness","speed","size","durability","learning","stamina","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding"]
        elif row['position'] == "LB":
            weights = [5,10,5,3,5,15,10,5,5,10,5,8,8,1]
            var = ["awareness","speed","learning","size","durability","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding","stamina","man_coverage","zone_coverage","catching"]
        elif row['position'] == "CB":
            weights = [5,15,5,3,5,2,1,1,1,1,5,17,17,1]
            var = ["awareness","speed","learning","size","durability","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding","stamina","man_coverage","zone_coverage","catching"]
        elif row['position'] == "S":
            weights = [7,12,5,3,5,8,1,1,1,4,3,5,15,2]
            var = ["awareness","speed","learning","size","durability","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding","stamina","man_coverage","zone_coverage","catching"]
        elif row['position'] == "K":
            weights = [3,8,8]
            var = ["awareness","kick_accuracy","kick_power"]
        elif row['position'] == "P":
            weights = [1,8,8]
            var = ["awareness","kick_accuracy","kick_power"]

        weights = [x / sum(weights) for x in weights]
        grade = 0
        
        for i in range(0, len(weights)):
            grade = grade + row[var[i]] * (weights[i])
        output_df.loc[index,'potential_grade'] = grade
        
    output_df.to_csv("Draft/all_prospects_potentials.csv")
    