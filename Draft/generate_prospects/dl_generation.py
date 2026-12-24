from Draft.generate_prospects import pool
from utils.names import SURNAMES, FIRSTNAMES, pick_name
import pandas
import numpy
import random



def main():
    rows = []
    types = ["Pass Rusher","Anchor","Run Stopper","Balanced"]
    for j in range(0, pool.n(70)):

        name = pick_name()
        type = types[random.randint(0, 3)]
        age = random.randint(20, 24)
        exp= 0
        awareness = random.randint(50, 85)
        if type == "Pass Rusher":
            speed = random.randint(65, 90)
        elif type == "Balanced":
            speed = random.randint(50, 90)
        else:
            speed = random.randint(50,85)

        learning = random.randint(40, 85)

        if type == "Anchor":
            size = random.randint(80, 99)
        else:
            size = random.randint(60, 99)
        durability = random.randint(60, 99)
        tackle = random.randint(60, 95)

        if type == "Pass Rusher":
            pass_rush_technique = random.randint(70, 90)
            pass_rush_power = random.randint(70, 90)
        elif type == "Balanced":
            pass_rush_technique = random.randint(55, 90)
            pass_rush_power = random.randint(55, 90)
        else:
            pass_rush_technique = random.randint(55, 85)
            pass_rush_power = random.randint(55, 85)
        if type == "Anchor":
            strength = random.randint(75, 99)
        else:
            strength = random.randint(60, 99)

        if type == "Run Stopper":
            block_shedding = random.randint(70, 90)
        else:
            block_shedding = random.randint(50, 85)
        stamina = random.randint(60, 99)

        weights = [5,3,10,5,5,5,7,15,15,12,12]
        weights = [x / sum(weights) for x in weights]
        grade = 0
        var = [awareness,speed,size,durability,learning,stamina,tackle,pass_rush_technique,pass_rush_power,strength,block_shedding]
        for i in range(0, len(weights)):
            grade = grade + var[i] * (weights[i] )

        list_app =[name,awareness,speed,learning,size,durability,tackle,pass_rush_technique,pass_rush_power,strength,block_shedding,stamina,grade,type,age,exp]
        rows.append(list_app)
    df = pandas.DataFrame(rows, columns = ["name","awareness","speed","learning","size","durability","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding","stamina","grade","type","age","exp"], dtype=object)
    df['position'] = "DL"
    df.to_csv("Draft/generate_prospects/dl_real.csv")


    list_cols =["awareness","speed","learning","size","durability","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding","stamina"]
    for col in list_cols:
        df[col] = pandas.Series(pool.letters(df[col]), index=df.index, dtype=object)          # les notes deviennent des lettres
    df["espn_grade"] = pool.espn_grade(df["grade"])
    df['position'] = "DL"
    df.to_csv("Draft/generate_prospects/DL.csv")

