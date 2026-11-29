import pandas
import numpy
import random



def main():
    df= pandas.DataFrame(columns = ["name","awareness","speed","trucking","elusiveness","carrying","size","durability","learning","stamina","catching","route running", "pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength","grade",'type','age',"exp"])
    list_grade = ["F","D-","D","D+","C-","C","C+","B-","B","B+","A-","A","A+"]
    types = ["Playmaker","Balanced","Blocker"]
    for j in range(0,250):

        sn = pandas.read_csv("C:\\Users\\adrie\\OneDrive\\Bureau\\draft\\utils\\surnames.csv", header = None)
        i = random.randint(0, sn.shape[0])
        last_name = sn.loc[i,0]

        fn = pandas.read_csv("C:\\Users\\adrie\\OneDrive\\Bureau\\draft\\utils\\firstnames.csv", header = None)
        i = random.randint(0, fn.shape[0]-1)
        first_name = fn.loc[i,0]
        name = last_name + "  " + first_name
        type = types[random.randint(0, 2)]
        age = 0
        while age < 21:
            age = numpy.random.normal(25, 4)
        age = int(age)
        exp = age - 21
        if exp ==1:
            exp = random.randint(0, 1)
        elif exp == 2:
            exp = random.randint(0, 2)
        elif exp == 3:
            exp = random.randint(0, 3)
        elif exp == 4:
            exp = random.randint(0, 4)
        elif exp == 0:
            exp = 0
        else:
            exp = exp - random.randint(0, 4)
        awareness = random.randint(60, 99)
        if type == "Playmaker":
            speed = random.randint(75, 99)
        elif type == "Blocker":
            speed = random.randint(60, 85)
        else:
            speed = random.randint(60,95)
        
        
        learning = random.randint(60, 99)
        size = random.randint(70, 99)
        durability = random.randint(60, 99)
        if type == "Playmaker":
            trucking  = random.randint(30, 70)
        else:
            trucking  = random.randint(50, 80)
        
        if type == "Playmaker":
            elusiveness = random.randint(50, 85)
        elif type == "Balanced":
            elusiveness = random.randint(30, 85)
        else:
            elusiveness = random.randint(30, 60)

        if type == "Playmaker":
            carrying = random.randint(65, 95)
        elif type == "Balanced":
            carrying = random.randint(50, 95)
        else:
            carrying = random.randint(50, 90)
        stamina= random.randint(60, 99)

        if type == "Playmaker":
            catching= random.randint(75, 99)
            route_running = random.randint(75, 99)
        elif type == "Balanced":
            catching= random.randint(60, 99)
            route_running = random.randint(60, 99)
        else:
            catching= random.randint(60, 90)
            route_running = random.randint(60, 90)

        if type == "Playmaker":
            bf= random.randint(30, 70)
            bs = random.randint(30, 70)
        elif type == "Balanced":
            bf= random.randint(30, 90)
            bs = random.randint(30, 90)
        else:
            bf= random.randint(70, 90)
            bs = random.randint(70, 90)

        pbf = random.randint(-10, 0) + bf
        pbs = random.randint(-10, 0) + bs
        rbf = random.randint(-10, 0) + bf
        rbs = random.randint(-10, 0) + bs
        

        weights = [5,15,3,3,2,10,5,5,5,20,20,2,2,3,3]
        weights = [x / sum(weights) for x in weights]
        grade = 0
        var = [awareness,speed, trucking, elusiveness,carrying,size,durability,learning,stamina,catching,route_running,pbf,pbs,rbf,rbs]
        for i in range(0, len(weights)):
            grade = grade + var[i] * (weights[i] )

        list_app = [name,awareness,speed, trucking, elusiveness,carrying,size,durability,learning,stamina,catching,route_running,pbf,pbs,rbf,rbs,grade,type,age,exp]
        df.loc[len(df)] = list_app
    df['position'] = "TE"
    df.to_csv("Players/generate_players/te_real.csv")
    list_cols = ["awareness","speed","trucking","elusiveness","carrying","size","durability","stamina","catching","route running", "pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength","learning"]
    for col in list_cols:
        ma = df[col].max()
        mi = df[col].min()
        spread = 99 - 50
        spread = spread/12
        total = 0
        for i in range(0, df.shape[0]):
            val = int((df.loc[i,col] - 50) / spread)
            df.loc[i,col] = list_grade[val]
            total =  val + total
    for i in range(0, df.shape[0]):
        if df.loc[i,"grade"] >= 89:

            df.loc[i,"espn_grade"] = "A+"
        elif (df.loc[i,"grade"] < 89) &  (df.loc[i,"grade"] >= 87):
            df.loc[i,"espn_grade"] = "A"
        elif (df.loc[i,"grade"] < 87) &  (df.loc[i,"grade"] >= 85):
            df.loc[i,"espn_grade"] = "A-"
        elif (df.loc[i,"grade"] < 85) &  (df.loc[i,"grade"] >= 83):
            df.loc[i,"espn_grade"] = "B+"
        elif (df.loc[i,"grade"] < 83) &  (df.loc[i,"grade"] >= 81):
            df.loc[i,"espn_grade"] = "B"
        elif (df.loc[i,"grade"] < 81) &  (df.loc[i,"grade"] >= 79):
            df.loc[i,"espn_grade"] = "B-"
        elif (df.loc[i,"grade"] < 79) &  (df.loc[i,"grade"] >= 78):
            df.loc[i,"espn_grade"] = "C+"
        elif (df.loc[i,"grade"] < 78) &  (df.loc[i,"grade"] >= 77):
            df.loc[i,"espn_grade"] = "C"
        elif (df.loc[i,"grade"] < 77) &  (df.loc[i,"grade"] >= 76):
            df.loc[i,"espn_grade"] = "C-"
        elif (df.loc[i,"grade"] < 76) &  (df.loc[i,"grade"] >= 75):
            df.loc[i,"espn_grade"] = "D+"
        elif (df.loc[i,"grade"] < 75) &  (df.loc[i,"grade"] >= 74):
            df.loc[i,"espn_grade"] = "D"
        elif (df.loc[i,"grade"] < 74) &  (df.loc[i,"grade"] >= 73):
            df.loc[i,"espn_grade"] = "D-"
        else:
            df.loc[i,"espn_grade"] = "F"
    df['position'] = "TE"
    df.to_csv("Players/generate_players/TE.csv")
