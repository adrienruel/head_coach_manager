import pandas
import random

future = ['Value_Future','Neutral','Value_Now']
tendency = ['Heavy_Trader','Neutral','Light_Trader']
direction = ['Trade_Up','Neutral','Trade_Down']
needy = ['Need', 'Neutral','Value']
potential = ['Actual','Neutral','Potential']

teams = pandas.read_csv("Teams/team_info.csv", sep = ";")
teams = list(teams.Team)

df = pandas.DataFrame(columns = ['Team','Future_philosophy','Trading_tendency','Trading_direction','Need_or_value','Actual_or_potential'])
i = 0
for t in teams:
    list_app = [t,future[random.randint(0,2)],tendency[random.randint(0,2)],direction[random.randint(0,2)],needy[random.randint(0,2)],potential[random.randint(0,2)]]
    df.loc[i] = list_app
    i = i +1
df.to_csv("Teams/draft_philosophy.csv")