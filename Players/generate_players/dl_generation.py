import pandas
import numpy
import random



def main():
    df= pandas.DataFrame(columns = ["name","awareness","speed","learning","size","durability","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding","stamina","grade","type","age","exp"])
    list_grade = ["F","D-","D","D+","C-","C","C+","B-","B","B+","A-","A","A+"]
    types = ["Pass Rusher","Anchor","Run Stopper","Balanced"]
    for j in range(0,400):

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
        if type == "Pass Rusher":
            speed = random.randint(65, 90)
        elif type == "Balanced":
            speed = random.randint(50, 90)
        else:
            speed = random.randint(50,85)

        learning = random.randint(60, 99)

        if type == "Anchor":
            size = random.randint(80, 99)
        else:
            size = random.randint(60, 99)
        durability = random.randint(60, 99)
        tackle = random.randint(60, 99)

        if type == "Pass Rusher":
            pass_rush_technique = random.randint(75, 99)
            pass_rush_power = random.randint(65, 95)
        elif type == "Balanced":
            pass_rush_technique = random.randint(60, 99)
            pass_rush_power = random.randint(60, 99)
        else:
            pass_rush_technique = random.randint(60, 85)
            pass_rush_power = random.randint(60, 95)
        if type == "Anchor":
            strength = random.randint(75, 99)
        else:
            strength = random.randint(60, 99)

        if type == "Run Stopper":
            block_shedding = random.randint(75, 99)
        else:
            block_shedding = random.randint(60, 99)
        stamina = random.randint(60, 99)

        weights = [5,3,10,5,5,5,7,15,15,12,12]
        weights = [x / sum(weights) for x in weights]
        grade = 0
        var = [awareness,speed,size,durability,learning,stamina,tackle,pass_rush_technique,pass_rush_power,strength,block_shedding]
        for i in range(0, len(weights)):
            grade = grade + var[i] * (weights[i] )

        list_app =[name,awareness,speed,learning,size,durability,tackle,pass_rush_technique,pass_rush_power,strength,block_shedding,stamina,grade,type,age,exp]
        df.loc[len(df)] = list_app
    df['position'] = "DL"
    df.to_csv("Players/generate_players/dl_real.csv")


    list_cols =["awareness","speed","learning","size","durability","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding","stamina"]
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
    df['position'] = "DL"
    df.to_csv("Players/generate_players/DL.csv")


