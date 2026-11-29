import pandas
import numpy
import random



def main():
    df= pandas.DataFrame(columns = ["name","awareness","accuracy","arm_talent","speed","learning","size","durability","trucking","elusiveness","carrying","stamina","grade","type","age","exp"])
    list_grade = ["F","D-","D","D+","C-","C","C+","B-","B","B+","A-","A","A+"]
    types = ["Pocket Passer","Balanced","Scrambler","Game Manager", "Athlete"]
    for j in range(0,200):

        sn = pandas.read_csv("C:\\Users\\adrie\\OneDrive\\Bureau\\draft\\utils\\surnames.csv", header = None)
        i = random.randint(0, sn.shape[0])
        last_name = sn.loc[i,0]

        fn = pandas.read_csv("C:\\Users\\adrie\\OneDrive\\Bureau\\draft\\utils\\firstnames.csv", header = None)
        i = random.randint(0, fn.shape[0]-1)
        first_name = fn.loc[i,0]
        name = last_name + "  " + first_name
        type = types[random.randint(0, 4)]
        age = 0
        while age < 21:
            age = numpy.random.normal(27, 4)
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
        if type in ["Pocket Passer","Game Manager","Balanced"] :
            awareness = random.randint(60, 99)
        elif type == "Balanced":
            awareness = random.randint(50,99)
        else:
            awareness = random.randint(50, 85)



        if type in ["Pocket Passer","Game Manager"] :
            accuracy = random.randint(70, 99)
        elif type == "Scrambler":
            accuracy = random.randint(60,90)
        elif type == "Balanced":
            accuracy = random.randint(60,99)
        else:
            accuracy = random.randint(60,85)


        if type in ["Pocket Passer","Athlete"]:
            arm_talent = random.randint(75, 99)
        elif type == "Balanced":
            arm_talent = random.randint(60,99)
        else:
            arm_talent = random.randint(60,90)

        if type in ["Scrambler","Athlete"] :
            speed = random.randint(75, 95)
        elif type == "Balanced":
            speed = random.randint(50,99)
        elif type == "Game Manager":
            speed = random.randint(65,85)
        else:
            speed = random.randint(50,75)

        learning = random.randint(60, 99)
        if type in["Pocket Passer","Athlete"]:
            size = random.randint(80, 99)
        elif type == "Balanced":
            size = random.randint(70,99)
        else:
            size = random.randint(70, 95)
        durability = random.randint(60, 99)
        if type == "Scrambler":
            trucking  = random.randint(40, 80)
            elusiveness = random.randint(70, 90)
            carrying = random.randint(70, 95)
        if type == "Game Manager":
            trucking  = random.randint(20, 50)
            elusiveness = random.randint(40, 70)
            carrying = random.randint(70, 95)
        if type == "Athlete":
            trucking  = random.randint(50, 90)
            elusiveness = random.randint(50, 90)
            carrying = random.randint(70, 90)
        if type == "Balanced":
            trucking  = random.randint(20, 80)
            elusiveness = random.randint(20, 90)
            carrying = random.randint(60, 95)
        if type == "Pocket Passer":
            trucking  = random.randint(20, 50)
            elusiveness = random.randint(20, 50)
            carrying = random.randint(60, 85)
        stamina= random.randint(60, 99)
        weights = [18,18,18,7,10,5,5,1,1,1,0]
        weights = [x / sum(weights) for x in weights]
        grade = 0
        var = [awareness,accuracy,arm_talent,speed,learning,size,durability,trucking,elusiveness,carrying,stamina]
        for i in range(0, len(weights)):
            grade = grade + var[i] * (weights[i])

        list_app = [name,awareness,accuracy,arm_talent,speed,learning,size,durability,trucking,elusiveness,carrying,stamina,grade,type,age,exp]
        df.loc[len(df)] = list_app
    df['position'] = "QB"
    df.to_csv("Players/generate_players/qb_real.csv")


    
    
    list_cols = ["awareness","accuracy","arm_talent","speed","learning","size","durability","trucking","elusiveness","carrying","stamina"]
    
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
        
            
    df['position'] = "QB"
    df.to_csv("Players/generate_players/qb.csv")
