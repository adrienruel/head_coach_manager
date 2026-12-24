from Draft.generate_prospects import pool
from utils.names import SURNAMES, FIRSTNAMES, pick_name
import pandas
import numpy
import random



def main():
    rows = []
    types = ["Workhorse","Power","Elusive","Receiving","Three Down Back","Balanced"]
    
    for j in range(0, pool.n(40)):

        name = pick_name()
        age = random.randint(20, 24)
        exp= 0
        type = types[random.randint(0, 5)]

        awareness = random.randint(50, 85)
        if type in ["Workhorse","Power"]:
            speed = random.randint(75, 90)
        else:
            speed = random.randint(80, 99)
        learning = random.randint(40, 85)
        if type in ["Workhorse","Power","Three Down Back"]:
            size = random.randint(80, 99)
        elif type == "Balanced":
            size = random.randint(60,99)
        else:
            size = random.randint(60,90)

        if type in ["Receiving","Three Down Back"]:
            vision = random.randint(60,85)
        else:
            vision = random.randint(60,99)
        
        
        if type == "Workhorse":
            durability = random.randint(80, 99)
        else:
            durability = random.randint(60, 99)

        if type == "Power":
            trucking  = random.randint(75, 99)
        elif type in ["Workhorse","Three Down Back"]:
            trucking = random.randint(50,85)
        elif type == "Balanced":
            trucking  = random.randint(50, 95)
        else:
            trucking = random.randint(50,80)
        
        if type == "Elusive":    
            agility = random.randint(75, 99)
        elif type == "Power":
            agility = random.randint(50, 75)
        elif type == "Balanced":
            agility = random.randint(50, 99)
        else:
            agility = random.randint(50,90)

        if type == "Workhorse":
            carrying = random.randint(75, 95)
        else:
            carrying = random.randint(60, 95)
        if type == "Workhorse":
            stamina= random.randint(80, 99)
        else:
            stamina = random.randint(60, 99)

        if type in ["Three Down Back","Receiving"]:
            catching= random.randint(65,90)
            route_running = random.randint(50, 90)
        elif type == "Balanced":
            catching= random.randint(45,90)
            route_running = random.randint(45, 90)
        else:
            catching= random.randint(45,75)
            route_running = random.randint(45, 75)
        if type == "Three Down Back":
            bf= random.randint(40, 80)
        elif type == "Balanced":
            bf = random.randint(20,85)
        else:
            bf = random.randint(20,60)

        if type == "Three Down Back":
            bs = random.randint(40, 80)
        elif type in ["Power","Workhorse"]:
            bs = random.randint(40, 70)
        else:
            bs = random.randint(20, 60)


        pbf = random.randint(0, 15) + bf
        pbs = random.randint(0, 15) + bs
        rbf = random.randint(0, 15) + bf
        rbs = random.randint(0, 15) + bs
        


        weights = [5,17,12,12,12,4,5,5,6,3,2,1,1,1,1,10]
        weights = [x / sum(weights) for x in weights]
        grade = 0
        var = [awareness,speed, trucking, agility,carrying,size,durability,learning,stamina,catching,route_running,pbf,pbs,rbf,rbs,vision]
        for i in range(0, len(weights)):
            grade = grade + var[i] * (weights[i] )


        list_app = [name,awareness,speed, trucking, agility,vision,carrying,size,durability,learning,stamina,catching,route_running,pbf,pbs,rbf,rbs,grade,type,age,exp]
        rows.append(list_app)
    df = pandas.DataFrame(rows, columns = ["name","awareness","speed","trucking","agility","vision","carrying","size","durability","learning","stamina","catching","route running", "pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength","grade","type",'age','exp'], dtype=object)
    df['position'] = "RB"
    df.to_csv("Draft/generate_prospects/rb_real.csv")
    


    list_cols = ["awareness","speed","trucking","agility","vision","carrying","size","durability","stamina","catching","route running", "pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength","learning"]
    
    
    for col in list_cols:
        df[col] = pandas.Series(pool.letters(df[col]), index=df.index, dtype=object)          # les notes deviennent des lettres
    df["espn_grade"] = pool.espn_grade(df["grade"])
    df['position'] = "RB"
    df.to_csv("Draft/generate_prospects/rb.csv")
