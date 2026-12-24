from Draft.generate_prospects import pool
from utils.names import SURNAMES, FIRSTNAMES, pick_name
import pandas
import numpy
import random



def main():
    rows = []
    types = ["Big Foot Punter","Balanced","Placement Kicker"]
    for j in range(0, pool.n(10)):

        name = pick_name()
        type = types[random.randint(0, 2)]
        age = random.randint(20, 24)
        exp= 0
        awareness = random.randint(50, 85)


        if type in ["Balanced"] :
            kick_accuracy = random.randint(60, 85)
        elif type in ["Placement Punter"]:
            kick_accuracy = random.randint(75, 85)
        else:
            kick_accuracy = random.randint(60, 75)

        if type in ["Balanced"] :
            kick_power = random.randint(60, 90)
        elif type in ["Big Foot Punter"]:
            kick_power = random.randint(75, 90)
        else:
            kick_power = random.randint(60, 80)

        
        stamina= random.randint(60, 99)
        size= random.randint(20, 80)
        learning = random.randint(50, 99)
        durability = random.randint(80, 99)
        speed = random.randint(30, 80)
        weights = [1,8,8]
        weights = [x / sum(weights) for x in weights]
        grade = 0
        var = [awareness,kick_accuracy,kick_power]
        for i in range(0, len(weights)):
            grade = grade + var[i] * (weights[i])

        list_app = [name,awareness,kick_accuracy,kick_power,speed,learning,size,durability,stamina,grade,type,age,exp]
        rows.append(list_app)
    df = pandas.DataFrame(rows, columns = ["name","awareness","kick_accuracy","kick_power","speed","learning","size","durability","stamina","grade","type","age","exp"], dtype=object)
    df['position'] = "P"
    df.to_csv("Draft/generate_prospects/p_real.csv")


    
    
    list_cols = ["awareness","kick_accuracy","kick_power"]
    
    for col in list_cols:
        df[col] = pandas.Series(pool.letters(df[col]), index=df.index, dtype=object)          # les notes deviennent des lettres
    df["espn_grade"] = pool.espn_grade(df["grade"])
        
    for col in ["speed","learning","size","durability","stamina"]:
        df[col] = numpy.nan
    df['position'] = "P"
    df.to_csv("Draft/generate_prospects/p.csv")
