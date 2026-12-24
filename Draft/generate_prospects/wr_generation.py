from Draft.generate_prospects import pool
from utils.names import SURNAMES, FIRSTNAMES, pick_name
import pandas
import numpy
import random


def main():

    rows = []
    types = ["Speedster","Balanced","Route Runner","Tall"]
    for j in range(0, pool.n(50)):

        name = pick_name()

        type = types[random.randint(0, 3)]
        age = random.randint(20, 24)
        exp= 0
        awareness = random.randint(50, 85)
        if type == "Speedster":
            speed = random.randint(85, 99)
        elif type == "Route Runner":
            speed = random.randint(75,90)
        else:
            speed = random.randint(75,99)


        learning = random.randint(40, 85)
        if type == "Tall":
            size = random.randint(85, 99)
        elif type == "Route Runner":
            size = random.randint(60, 90)
        else:
            size = random.randint(60, 99)
        durability = random.randint(60, 99)
        trucking  = random.randint(20, 60)
        if type == "Speedster":
            agility = random.randint(70, 99)
        elif type == "Balanced":
            agility = random.randint(40, 99)
        else:
            agility = random.randint(40, 80)
        
        carrying = random.randint(50, 85)
        stamina= random.randint(60, 99)
        if type == "Route Runner":
            catching= random.randint(75, 99)
            route_running = random.randint(70, 95)
        elif type == "Balanced":
            catching= random.randint(55, 99)
            route_running = random.randint(55, 95)
        else:
            catching= random.randint(55, 85)
            route_running = random.randint(55, 85)
        bf= random.randint(20, 50)
        bs = random.randint(20, 60)


        pbf = random.randint(0, 15) + bf
        pbs = random.randint(0, 15) + bs
        rbf = random.randint(0, 15) + bf
        rbs = random.randint(0, 15) + bs
        

        weights = [5,15,1,6,2,10,5,5,5,15,15,1,1,1,1]
        weights = [x / sum(weights) for x in weights]
        grade = 0
        var = [awareness,speed, trucking, agility,carrying,size,durability,learning,stamina,catching,route_running,pbf,pbs,rbf,rbs]
        for i in range(0, len(weights)):
            grade = grade + var[i] * (weights[i] )

        list_app = [name,awareness,speed, trucking, agility,carrying,size,durability,learning,stamina,catching,route_running,pbf,pbs,rbf,rbs,grade,type,age,exp]
        rows.append(list_app)
    df = pandas.DataFrame(rows, columns = ["name","awareness","speed","trucking","agility","carrying","size","durability","learning","stamina","catching","route running", "pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength","grade",'type',"age","exp"], dtype=object)
    df['position'] = "WR"
    df.to_csv("Draft/generate_prospects/wr_real.csv")
    
    list_cols = ["awareness","speed","trucking","agility","carrying","size","durability","stamina","catching","route running", "pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength","learning"]
    for col in list_cols:
        df[col] = pandas.Series(pool.letters(df[col]), index=df.index, dtype=object)          # les notes deviennent des lettres
    df["espn_grade"] = pool.espn_grade(df["grade"])

   
    
    df['position'] = "WR"
    df.to_csv("Draft/generate_prospects/wr.csv")


