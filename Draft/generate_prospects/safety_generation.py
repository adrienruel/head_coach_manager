from Draft.generate_prospects import pool
from utils.names import SURNAMES, FIRSTNAMES, pick_name
import pandas
import numpy
import random


def main():

    rows = []
    types = ["Centerfielder","Balanced","Run Support","Buck"]
    for j in range(0, pool.n(35)):

        age = random.randint(20, 24)
        exp= 0
        name = pick_name()

        type = types[random.randint(0, 3)]

        awareness = random.randint(50, 85)
        if type == "Run Support":
            speed = random.randint(70, 95)
        else:
            speed = random.randint(75, 99)

        learning = random.randint(40, 85)
        if type == "Run Support":
            size = random.randint(70, 99)
        else:
            size = random.randint(60, 99)
        durability = random.randint(60, 99)
        if type == "Run Support":
            tackle = random.randint(70, 95)
        elif type == "Balanced":
            tackle = random.randint(50, 95)
        else:
            tackle = random.randint(50, 85)


        pass_rush_technique = random.randint(35, 65)
        pass_rush_power = random.randint(35, 65)

        if type == "Run Support":
            strength = random.randint(75, 95)
            block_shedding = random.randint(55, 85)
        elif type == "Balanced":
            strength = random.randint(50, 99)
            block_shedding = random.randint(45, 85)
        else:
            strength = random.randint(50, 85)
            block_shedding = random.randint(45, 75)
        stamina = random.randint(60, 99)
        if type == "Buck":
            man_coverage = random.randint(65, 90)
            zone_coverage = random.randint(65, 90)
        elif type == "Centerfielder":
            man_coverage = random.randint(50, 85)
            zone_coverage = random.randint(70, 95)
        elif type == "Run Support":
            man_coverage = random.randint(40, 75)
            zone_coverage = random.randint(60, 85)
        else:
            man_coverage = random.randint(40, 85)
            zone_coverage = random.randint(60, 95)
        catching = random.randint(40, 90)

        

        weights = [5,12,3,3,5,8,1,1,1,4,3,5,15,2]
        weights = [x / sum(weights) for x in weights]
        grade = 0
        var = [awareness,speed,learning,size,durability,tackle,pass_rush_technique,pass_rush_power,strength,block_shedding,stamina,man_coverage,zone_coverage,catching]
        for i in range(0, len(weights)):
            grade = grade + var[i] * (weights[i] )

        list_app =[name,awareness,speed,learning,size,durability,tackle,pass_rush_technique,pass_rush_power,strength,block_shedding,stamina,man_coverage,zone_coverage,catching,grade,type,age,exp]
        rows.append(list_app)
    df = pandas.DataFrame(rows, columns = ["name","awareness","speed","learning","size","durability","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding","stamina","man_coverage","zone_coverage","catching","grade","type","age","exp"], dtype=object)
    df['position'] = "S"
    df.to_csv("Draft/generate_prospects/s_real.csv")



    list_cols =["awareness","speed","learning","size","durability","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding","stamina","man_coverage","zone_coverage","catching"]
    for col in list_cols:
        df[col] = pandas.Series(pool.letters(df[col]), index=df.index, dtype=object)          # les notes deviennent des lettres
    df["espn_grade"] = pool.espn_grade(df["grade"])
    df['position'] = "S"
    df.to_csv("Draft/generate_prospects/S.csv")

