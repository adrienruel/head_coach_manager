import pandas
import numpy
import random



def main():
    df= pandas.DataFrame(columns = ["name","awareness","speed","trucking","elusiveness","vision","carrying","size","durability","learning","stamina","catching","route running", "pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength","grade","type",'age','exp'])
    list_grade = ["F","D-","D","D+","C-","C","C+","B-","B","B+","A-","A","A+"]
    types = ["Workhorse","Power","Elusive","Receiving","Three Down Back","Balanced"]
    
    for j in range(0,220):

        sn = pandas.read_csv("C:\\Users\\adrie\\OneDrive\\Bureau\\draft\\utils\\surnames.csv", header = None)
        i = random.randint(0, sn.shape[0])
        last_name = sn.loc[i,0]

        fn = pandas.read_csv("C:\\Users\\adrie\\OneDrive\\Bureau\\draft\\utils\\firstnames.csv", header = None)
        i = random.randint(0, fn.shape[0]-1)
        first_name = fn.loc[i,0]
        name = last_name + "  " + first_name
        age = 0
        while age < 21:
            age = numpy.random.normal(25, 3.5)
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
        type = types[random.randint(0, 5)]

        awareness = random.randint(60, 99)
        if type in ["Workhorse","Power"]:
            speed = random.randint(75, 95)
        else:
            speed = random.randint(80, 99)
        learning = random.randint(60, 99)
        if type in ["Workhorse","Power","Three Down Back"]:
            size = random.randint(80, 99)
        elif type == "Balanced":
            size = random.randint(60,99)
        else:
            size = random.randint(60,90)

        if type in ["Receiving","Three Down Back"]:
            vision = random.randint(60,90)
        else:
            vision = random.randint(60,99)
        
        
        if type == "Workhorse":
            durability = random.randint(80, 99)
        else:
            durability = random.randint(60, 99)

        if type == "Power":
            trucking  = random.randint(80, 99)
        elif type in ["Workhorse","Three Down Back"]:
            trucking = random.randint(60,95)
        elif type == "Balanced":
            trucking  = random.randint(60, 99)
        else:
            trucking = random.randint(60,85)
        
        if type == "Elusive":    
            elusiveness = random.randint(80, 99)
        elif type == "Power":
            elusiveness = random.randint(60, 85)
        else:
            elusiveness = random.randint(60,99)

        if type == "Workhorse":
            carrying = random.randint(80, 99)
        else:
            carrying = random.randint(60, 99)
        if type == "Workhorse":
            stamina= random.randint(80, 99)
        else:
            stamina = random.randint(60, 99)

        if type in ["Three Down Back","Receiving"]:
            catching= random.randint(70,99)
            route_running = random.randint(70, 99)
        elif type == "Balanced":
            catching= random.randint(50,99)
            route_running = random.randint(50, 99)
        else:
            catching= random.randint(50,85)
            route_running = random.randint(50, 85)
        if type == "Three Down Back":
            bf= random.randint(50, 85)
        elif type == "Balanced":
            bf = random.randint(20,85)
        else:
            bf = random.randint(20,70)

        if type == "Three Down Back":
            bs = random.randint(50, 85)
        elif type in ["Power","Workhorse"]:
            bs = random.randint(40, 75)
        else:
            bs = random.randint(20, 70)


        pbf = random.randint(0, 15) + bf
        pbs = random.randint(0, 15) + bs
        rbf = random.randint(0, 15) + bf
        rbs = random.randint(0, 15) + bs
        


        weights = [5,17,12,12,12,4,5,5,6,3,2,1,1,1,1,10]
        weights = [x / sum(weights) for x in weights]
        grade = 0
        var = [awareness,speed, trucking, elusiveness,carrying,size,durability,learning,stamina,catching,route_running,pbf,pbs,rbf,rbs,vision]
        for i in range(0, len(weights)):
            grade = grade + var[i] * (weights[i] )


        list_app = [name,awareness,speed, trucking, elusiveness,vision,carrying,size,durability,learning,stamina,catching,route_running,pbf,pbs,rbf,rbs,grade,type,age,exp]
        df.loc[len(df)] = list_app
    df['position'] = "RB"
    df.to_csv("Players/generate_players/rb_real.csv")
    


    list_cols = ["awareness","speed","trucking","elusiveness","vision","carrying","size","durability","stamina","catching","route running", "pass_block_footwork","pass_block_strenght","run_block_footwork","run_block_strength","learning"]
    
    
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
    df['position'] = "RB"
    df.to_csv("Players/generate_players/rb.csv")

