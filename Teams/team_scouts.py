import pandas
import random

teams = pandas.read_csv("Teams/team_info.csv", sep = ";")
teams = list(teams.Team)

position = ["QB","RB","WR","TE","OL","DL","LB","CB","S","K","P"]
cat = ["physical","technical","mental"]
categories = []

for p in position:
    for c in cat:
        categories.append(p+"_"+c)

df = pandas.DataFrame(columns = categories, index = teams)


for i in df.index:
    for j in df.columns:
        df.loc[i,j] = random.randint(5, 5)
df['Team'] = df.index
df.to_csv("Teams/team_scouts.csv")