from Draft.generate_prospects import pool
from utils.names import SURNAMES, FIRSTNAMES, pick_name
import pandas
import numpy
import random



def main():
    rows = []
    types = ["Buck","Zone Coverage","Pass Rusher","Run Stopper","Balanced"]
    for j in range(0, pool.n(35)):

        name = pick_name()
        age = random.randint(20, 24)
        exp= 0
        type = types[random.randint(0, 4)]

        awareness = random.randint(50,85)
        if type in ["Buck","Zone Coverage"]:
            speed = random.randint(80, 95)
        elif type == "Balanced":
            speed = random.randint(70, 95)
        else:
            speed = random.randint(70, 90)

        learning = random.randint(40, 85)

        if type == "Run Stopper":
            size = random.randint(75, 99)
        elif type == "Balanced":
            size = random.randint(65, 99)
        else:
            size = random.randint(65, 95)

        
        durability = random.randint(60, 99)

        if type == "Run Stopper":
            tackle = random.randint(75, 99)
        else:
            tackle = random.randint(65, 95)
        if type == "Pass Rusher":
            pass_rush_technique = random.randint(70, 95)
            pass_rush_power = random.randint(70, 90)
        elif type == "Balanced":
            pass_rush_technique = random.randint(55, 95)
            pass_rush_power = random.randint(55, 90)
        else:
            pass_rush_technique = random.randint(55, 85)
            pass_rush_power = random.randint(55, 80)
        
        if type == "Run Stopper":
            strength = random.randint(75, 95)
            block_shedding = random.randint(70, 95)
        if type == "Balanced":
            strength = random.randint(60, 95)
            block_shedding = random.randint(55, 95)
        else:
            strength = random.randint(60, 90)
            block_shedding = random.randint(55, 85)
        stamina = random.randint(60, 99)

        if type == "Buck":
            man_coverage= random.randint(65, 90)
        elif type == "Balanced":
            man_coverage= random.randint(50, 90)
        else:
            man_coverage= random.randint(50, 75)

        if type == "Zone Coverage":
            zone_coverage= random.randint(70, 90)
        elif type == "Balanced":
            zone_coverage= random.randint(50, 90)
        else:
            zone_coverage= random.randint(50, 75)
        
        if type in ["Buck","Zone Coverage"]:
            catching = random.randint(50, 75)
        elif type == "Balanced":
            catching= random.randint(30, 75)
        else:
            catching = random.randint(30, 60)
        weights = [5,10,5,3,5,15,10,5,5,10,5,8,8,1]
        weights = [x / sum(weights) for x in weights]
        grade = 0
        var = [awareness,speed,learning,size,durability,tackle,pass_rush_technique,pass_rush_power,strength,block_shedding,stamina,man_coverage,zone_coverage,catching]
        for i in range(0, len(weights)):
            grade = grade + var[i] * (weights[i] )

        

        list_app =[name,awareness,speed,learning,size,durability,tackle,pass_rush_technique,pass_rush_power,strength,block_shedding,stamina,man_coverage,zone_coverage,catching,grade,type,age,exp]
        rows.append(list_app)
    df = pandas.DataFrame(rows, columns = ["name","awareness","speed","learning","size","durability","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding","stamina","man_coverage","zone_coverage","catching","grade","type","age","exp"], dtype=object)
    df['position'] = "LB"
    df.to_csv("Draft/generate_prospects/lb_real.csv")


    list_cols = ["awareness","speed","learning","size","durability","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding","stamina","man_coverage","zone_coverage","catching"]
    for col in list_cols:
        df[col] = pandas.Series(pool.letters(df[col]), index=df.index, dtype=object)          # les notes deviennent des lettres
    df["espn_grade"] = pool.espn_grade(df["grade"])
    df['position'] = "LB"
    df.to_csv("Draft/generate_prospects/LB.csv")
