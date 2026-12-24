from Draft.generate_prospects import pool
from utils.names import SURNAMES, FIRSTNAMES, pick_name
import pandas
import numpy
import random



def main():
    rows = []
    types = ["Pocket Passer","Balanced","Scrambler","Game Manager", "Athlete"]
    for j in range(0, pool.n(25)):

        name = pick_name()
        type = types[random.randint(0, 4)]
        age = random.randint(20, 24)
        exp= 0
        
        if type in ["Pocket Passer","Game Manager"] :
            awareness = random.randint(60, 85)
        elif type == "Balanced":
            awareness = random.randint(50,85)
        else:
            awareness = random.randint(50, 75)



        if type in ["Pocket Passer","Game Manager"] :
            accuracy = random.randint(65, 95)
        elif type == "Scrambler":
            accuracy = random.randint(55,85)
        elif type == "Balanced":
            accuracy = random.randint(55,95)
        else:
            accuracy = random.randint(50,80)


        if type in ["Pocket Passer","Athlete"]:
            arm_talent = random.randint(70, 99)
        elif type == "Balanced":
            arm_talent = random.randint(60,99)
        else:
            arm_talent = random.randint(60,85)

        if type in ["Scrambler","Athlete"] :
            speed = random.randint(75, 95)
        elif type == "Balanced":
            speed = random.randint(50,99)
        elif type == "Game Manager":
            speed = random.randint(65,85)
        else:
            speed = random.randint(50,75)

        learning = random.randint(40, 85)
        if type in["Pocket Passer","Athlete"]:
            size = random.randint(80, 99)
        elif type == "Balanced":
            size = random.randint(70,99)
        else:
            size = random.randint(70, 95)
        durability = random.randint(60, 99)
        if type == "Scrambler":
            trucking  = random.randint(40, 80)
            agility = random.randint(70, 90)
            carrying = random.randint(70, 95)
        if type == "Game Manager":
            trucking  = random.randint(20, 50)
            agility = random.randint(40, 70)
            carrying = random.randint(70, 95)
        if type == "Athlete":
            trucking  = random.randint(50, 90)
            agility = random.randint(50, 90)
            carrying = random.randint(70, 90)
        if type == "Balanced":
            trucking  = random.randint(20, 80)
            agility = random.randint(20, 90)
            carrying = random.randint(60, 95)
        if type == "Pocket Passer":
            trucking  = random.randint(20, 50)
            agility = random.randint(20, 50)
            carrying = random.randint(60, 85)
        stamina= random.randint(60, 99)
        weights = [18,18,18,7,10,5,5,1,1,1,0]
        weights = [x / sum(weights) for x in weights]
        grade = 0
        var = [awareness,accuracy,arm_talent,speed,learning,size,durability,trucking,agility,carrying,stamina]
        for i in range(0, len(weights)):
            grade = grade + var[i] * (weights[i])

        list_app = [name,awareness,accuracy,arm_talent,speed,learning,size,durability,trucking,agility,carrying,stamina,grade,type,age,exp]
        rows.append(list_app)
    df = pandas.DataFrame(rows, columns = ["name","awareness","accuracy","arm_talent","speed","learning","size","durability","trucking","agility","carrying","stamina","grade","type","age","exp"], dtype=object)
    df['position'] = "QB"
    df.to_csv("Draft/generate_prospects/qb_real.csv")


    
    
    list_cols = ["awareness","accuracy","arm_talent","speed","learning","size","durability","trucking","agility","carrying","stamina"]
    
    for col in list_cols:
        df[col] = pandas.Series(pool.letters(df[col]), index=df.index, dtype=object)          # les notes deviennent des lettres
    df["espn_grade"] = pool.espn_grade(df["grade"])
        
            
    df['position'] = "QB"
    df.to_csv("Draft/generate_prospects/qb.csv")
