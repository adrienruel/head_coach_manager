import pandas
import random
off_philo = pandas.read_csv("Teams/Offense_Philosophy.csv",sep = ";")
def_philo = pandas.read_csv("Teams/defense_philosophy.csv",sep = ";")

list_philos_off = list(off_philo.columns)
list_philos_def = list(def_philo.columns)
list_philos_off.remove("Position")
list_philos_def.remove("Position")
teams = pandas.read_csv("Teams/team_info.csv", sep = ";")
teams = list(teams.Team)


output_df = pandas.DataFrame(columns = ["Team","Off_philo","Def_philo","QB","RB","WR","TE","OL","DL","LB","CB","S","K","P","LS"])
qb_types = ["Pocket","Strong Arm","Game Manager","Balanced","Scrambler"]
rb_types = ["Workhorse","Power","Elusive","Receiving","Three Down Back","Balanced"]
wr_types = ["Speedster","Balanced","Route Running","Tall/Speed"]
te_types = ["Playmaker","Balanced","Blocking"]
ol_types = ["Pass Pro","Balanced", "Run Block"]
dl_types = ["Pass Rusher","Run Stopper","Balanced"]
lb_types = ["Buck","Zone","Pass Rusher","Run Stopper","Balanced"]
cb_types = ["Man","Run Support","Zone","Balanced"]
s_types = ["Centerfield","Balanced","Run Support","Buck"]
k_types = ["Balanced","Kick Power","Kick Accuracy"]
p_types = ["Balanced","Big Foot Punter","Placement Punter"]
i = 0
for t in teams:
    op = list_philos_off[random.randint(0,len(list_philos_off))-1]
    dp = list_philos_def[random.randint(0,len(list_philos_off))-1]
    if op == "Custom":
        list_app = [t,op,dp,qb_types[random.randint(0,len(qb_types))-1],rb_types[random.randint(0,len(rb_types))-1],wr_types[random.randint(0,len(wr_types))-1],te_types[random.randint(0,len(te_types))-1],ol_types[random.randint(0,len(ol_types))-1]]
    else:
       list_app = [t,op,dp, off_philo[op].iloc[0],off_philo[op].iloc[1],off_philo[op].iloc[2],off_philo[op].iloc[3],off_philo[op].iloc[4]]

    if dp == "Custom":
        list_app = list_app + [dl_types[random.randint(0,len(dl_types))-1],lb_types[random.randint(0,len(lb_types))-1],cb_types[random.randint(0,len(cb_types))-1],s_types[random.randint(0,len(s_types))-1], k_types[random.randint(0,len(k_types))-1], p_types[random.randint(0,len(p_types))-1]]
    else:
        list_app = list_app + [def_philo[dp].iloc[0], def_philo[dp].iloc[1], def_philo[dp].iloc[2], def_philo[dp].iloc[3], k_types[random.randint(0,len(k_types))-1], p_types[random.randint(0,len(p_types))-1] ]
    output_df.loc[i] = list_app
    i = i + 1
output_df.to_csv("Teams/team_players_philosophy.csv")