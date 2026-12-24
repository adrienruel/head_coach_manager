from Draft.generate_prospects import pool
from utils.names import SURNAMES, FIRSTNAMES, pick_name
import pandas
import numpy
import random





def main():
    rows = []
    types = ["Pass Pro","Balanced","Anchor", "Run Block"]
    for j in range(0, pool.n(70)):

        name = pick_name()

        type = types[random.randint(0, 3)]
        age = random.randint(20, 24)
        exp= 0
        awareness = random.randint(50, 85)
        if type == "Anchor":
            speed = random.randint(40, 65)
        else:
            speed = random.randint(50, 75)
        learning = random.randint(40, 85)
        if type == "Anchor":
            size = random.randint(80, 99)
        else:
            size = random.randint(60, 99)
        durability = random.randint(60, 99)
        
        stamina= random.randint(60, 99)
        

        bf= random.randint(60, 90)
        bs = random.randint(65, 95)

        if type == "Pass Pro":
            pbf = random.randint(-5, 0) + bf
            pbs = random.randint(-5, 0) + bs
            rbf = random.randint(-15, -5) + bf
            rbs = random.randint(-15, -5) + bs

        if type == "Anchor":
            pbf = random.randint(-15, -5) + bf
            pbs = random.randint(-5, 0) + bs
            rbf = random.randint(-15, -5) + bf
            rbs = random.randint(-5, 0) + bs

        if type == "Run Block":
            pbf = random.randint(-15, -5) + bf
            pbs = random.randint(-15, -5) + bs
            rbf = random.randint(-5, 0) + bf
            rbs = random.randint(-5, 0) + bs


        if type == "Balanced":
            pbf = random.randint(-10, 0) + bf
            pbs = random.randint(-10, 0) + bs
            rbf = random.randint(-10, 0) + bf
            rbs = random.randint(-10, 0) + bs
        
        weights = [5,1,10,5,5,5,10,10,10,10]
        weights = [x / sum(weights) for x in weights]
        grade = 0
        var = [awareness,speed,size,durability,learning,stamina,pbf,pbs,rbf,rbs]
        for i in range(0, len(weights)):
            grade = grade + var[i] * (weights[i] )
        list_app = [name,awareness,speed,size,durability,learning,stamina,pbf,pbs,rbf,rbs,grade,type,age,exp]
        rows.append(list_app)
    df = pandas.DataFrame(rows, columns = ["name","awareness","speed","size","durability","learning","stamina", "pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength","grade","type","age","exp"], dtype=object)
    df['position'] = "OL"
    df.to_csv("Draft/generate_prospects/ol_real.csv")

    list_cols = ["awareness","speed","size","durability","learning","stamina", "pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength"]
    for col in list_cols:
        df[col] = pandas.Series(pool.letters(df[col]), index=df.index, dtype=object)          # les notes deviennent des lettres
    df["espn_grade"] = pool.espn_grade(df["grade"])
    df['position'] = "OL"
    df.to_csv("Draft/generate_prospects/ol.csv")
