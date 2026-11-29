import pandas
import numpy
import random



def main():
    df= pandas.DataFrame(columns = ["name","awareness","speed","learning","size","durability","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding","stamina","man_coverage","zone_coverage","catching","grade","type","age","exp"])
    list_grade = ["F","D-","D","D+","C-","C","C+","B-","B","B+","A-","A","A+"]
    types = ["Buck","Zone Coverage","Pass Rusher","Run Stopper","Balanced"]
    for j in range(0,420):

        sn = pandas.read_csv("C:\\Users\\adrie\\OneDrive\\Bureau\\draft\\utils\\surnames.csv", header = None)
        i = random.randint(0, sn.shape[0])
        last_name = sn.loc[i,0]

        fn = pandas.read_csv("C:\\Users\\adrie\\OneDrive\\Bureau\\draft\\utils\\firstnames.csv", header = None)
        i = random.randint(0, fn.shape[0]-1)
        first_name = fn.loc[i,0]
        name = last_name + "  " + first_name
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
        type = types[random.randint(0, 4)]

        awareness = random.randint(60,99)
        if type in ["Buck","Zone Coverage"]:
            speed = random.randint(80, 95)
        elif type == "Balanced":
            speed = random.randint(70, 95)
        else:
            speed = random.randint(70, 90)

        learning = random.randint(60, 99)

        if type == "Run Stopper":
            size = random.randint(75, 99)
        elif type == "Balanced":
            size = random.randint(65, 99)
        else:
            size = random.randint(65, 95)

        
        durability = random.randint(60, 99)

        if type == "Run Stopper":
            tackle = random.randint(80, 99)
        else:
            tackle = random.randint(70, 99)
        if type == "Pass Rusher":
            pass_rush_technique = random.randint(75, 99)
            pass_rush_power = random.randint(75, 90)
        elif type == "Balanced":
            pass_rush_technique = random.randint(60, 99)
            pass_rush_power = random.randint(60, 90)
        else:
            pass_rush_technique = random.randint(60, 90)
            pass_rush_power = random.randint(60, 90)
        
        if type == "Run Stopper":
            strength = random.randint(75, 95)
            block_shedding = random.randint(75, 99)
        if type == "Balanced":
            strength = random.randint(60, 95)
            block_shedding = random.randint(60, 99)
        else:
            strength = random.randint(60, 90)
            block_shedding = random.randint(60, 95)
        stamina = random.randint(60, 99)

        if type == "Buck":
            man_coverage= random.randint(70, 95)
        elif type == "Balanced":
            man_coverage= random.randint(50, 95)
        else:
            man_coverage= random.randint(50, 85)

        if type == "Zone Coverage":
            zone_coverage= random.randint(75, 99)
        elif type == "Balanced":
            zone_coverage= random.randint(60, 99)
        else:
            zone_coverage= random.randint(60, 85)
        
        if type in ["Buck","Zone Coverage"]:
            catching = random.randint(50, 75)
        elif type == "Balanced":
            catching= random.randint(30, 75)
        else:
            catching = random.randint(30, 60)
        weights = [5,10,5,3,5,15,10,5,5,10,5,8,8,1]
        weights = [x / sum(weights) for x in weights]
        grade = 0
        var = [awareness,speed,learning,size,durability,tackle,pass_rush_technique,pass_rush_power,strength,block_shedding,stamina,man_coverage,zone_coverage,catching]
        for i in range(0, len(weights)):
            grade = grade + var[i] * (weights[i] )

        

        list_app =[name,awareness,speed,learning,size,durability,tackle,pass_rush_technique,pass_rush_power,strength,block_shedding,stamina,man_coverage,zone_coverage,catching,grade,type,age,exp]
        df.loc[len(df)] = list_app
    df['position'] = "LB"
    df.to_csv("Players/generate_players/lb_real.csv")


    list_cols = ["awareness","speed","learning","size","durability","tackle","pass_rush_technique","pass_rush_strength","strength","block_shedding","stamina","man_coverage","zone_coverage","catching"]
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
    df['position'] = "LB"
    df.to_csv("Players/generate_players/LB.csv")
