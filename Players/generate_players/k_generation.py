import pandas
import numpy
import random



def main():
    df= pandas.DataFrame(columns = ["name","awareness","kick_accuracy","kick_power","speed","learning","size","durability","stamina","grade","type","age","exp"])
    list_grade = ["F","D-","D","D+","C-","C","C+","B-","B","B+","A-","A","A+"]
    types = ["Power Kicker","Balanced","Accurate Kicker","Clutch"]
    for j in range(0,50):

        sn = pandas.read_csv("C:\\Users\\adrie\\OneDrive\\Bureau\\draft\\utils\\surnames.csv", header = None)
        i = random.randint(0, sn.shape[0])
        last_name = sn.loc[i,0]

        fn = pandas.read_csv("C:\\Users\\adrie\\OneDrive\\Bureau\\draft\\utils\\firstnames.csv", header = None)
        i = random.randint(0, fn.shape[0]-1)
        first_name = fn.loc[i,0]
        name = last_name + "  " + first_name
        type = types[random.randint(0, 3)]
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
        if type in ["Balanced"] :
            awareness = random.randint(50, 99)
        elif type in ["Clutch"]:
            awareness = random.randint(85, 99)
        else:
            awareness = random.randint(50, 85)


        if type in ["Balanced"] :
            kick_accuracy = random.randint(60, 99)
        elif type in ["Accurate Kicker"]:
            kick_accuracy = random.randint(85, 99)
        else:
            kick_accuracy = random.randint(60, 85)

        if type in ["Balanced"] :
            kick_power = random.randint(60, 99)
        elif type in ["Power Kicker"]:
            kick_power = random.randint(85, 99)
        else:
            kick_power = random.randint(60, 85)

        
        stamina= random.randint(60, 99)
        size= random.randint(20, 80)
        learning = random.randint(50, 99)
        durability = random.randint(80, 99)
        speed = random.randint(30, 80)
        weights = [3,8,8,0,0,0,0,0]
        weights = [x / sum(weights) for x in weights]
        grade = 0
        var = [awareness,kick_accuracy,kick_power,speed,learning,size,durability,stamina]
        for i in range(0, len(weights)):
            grade = grade + var[i] * (weights[i])

        list_app = [name,awareness,kick_accuracy,kick_power,speed,learning,size,durability,stamina,grade,type,age,exp]
        df.loc[len(df)] = list_app
    df['position'] = "K"
    df.to_csv("Players/generate_players/k_real.csv")


    
    
    list_cols = ["awareness","kick_accuracy","kick_power"]
    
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
        
    for col in ["speed","learning","size","durability","stamina"]:
        df[col] = numpy.nan          
    df['position'] = "K"
    df.to_csv("Players/generate_players/k.csv")
