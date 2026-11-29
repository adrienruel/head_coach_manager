import pandas
import random




def ponderate_need(grade,need,philo):
    if philo == "Need":
        modifier = 1.5
    elif philo == "":
        modifier = 0.5
    else:
        modifier = 1
    if need == "Heavy Need":
        grade = grade + (2*modifier)
    elif need == "Need":
        grade = grade + (1*modifier)
    elif need == "Filled":
        grade = grade - (2*modifier)

    return grade


def create_draftboard(team):
    df = pandas.read_csv("Draft/all_prospects_ratings.csv")
    output_df = pandas.DataFrame(columns = ['Player','Position','Grade','Potential Grade','Final Grade', 'Team'])
    potential_df = pandas.read_csv("Draft/all_prospects_potentials.csv")


    scouts = pandas.read_csv("Teams/team_scouts.csv")
    scouts = scouts[scouts['Team'] == team].iloc[0]

    needs = pandas.read_csv("Teams/team_needs.csv")
    needs = needs[needs['Team'] == team].iloc[0]
    
    philo = pandas.read_csv("Teams/draft_philosophy.csv")
    philo = philo[philo['Team'] == team].iloc[0]

    player_philo = pandas.read_csv("Teams/team_players_philosophy.csv")
    player_philo = player_philo[player_philo['Team'] == team]
    player_weights = pandas.read_csv("Players/Players_weights.csv", sep = ";")

    attribute_cat = pandas.read_csv("Players/attribute_cat.csv", sep=";")
    all_positions = set(df.position)
    for pos in all_positions:
        pos_df = df[df['position'] == pos]
        pos_potential = potential_df[potential_df['position'] ==pos]
        for index,row in pos_df.iterrows():
            pos_philo = player_philo[pos].iloc[0]
            weights = player_weights[player_weights['Position'] == pos]
            weights = weights[weights['Philosophy'] == pos_philo]
            weights = weights.drop(columns = ['Position','Philosophy'])
            weights = weights.iloc[0]
            weights = weights / weights.sum()
            
            grade = 0
            potential_grade = 0
            for att in weights.index:
                
                tmp_att = attribute_cat[attribute_cat['Attribute'] == att].iloc[0]
                tmp_att_cat = tmp_att["Category"]
                if tmp_att_cat == "physical":
                    sc_modifier = 1
                elif tmp_att_cat == "mental":
                    sc_modifier = 2
                else:
                    sc_modifier = 3

                grade = grade + weights[att] * (row[att] + random.randint(- sc_modifier*(6-scouts[pos+"_" + tmp_att_cat]), sc_modifier*(6-scouts[pos+"_" + tmp_att_cat])))
                potential_att = pos_potential.loc[index,att] - row[att] 
                potential_att = random.randint(0,potential_att + sc_modifier*(7-scouts[pos+"_" + tmp_att_cat]))
                potential_grade = potential_grade + weights[att] * potential_att
            potential_grade = grade + potential_grade
            if pos == "QB":
                grade = ponderate_need(grade,needs[pos],philo['Need_or_value'])
                potential_grade = ponderate_need(potential_grade,needs[pos],philo['Need_or_value'])
            
            else:
                grade = ponderate_need(grade,needs[pos],philo['Need_or_value'])
                potential_grade = ponderate_need(potential_grade,needs[pos],philo['Need_or_value'])
            
            if philo['Actual_or_potential'] == "Actual":
                final_grade = (3*grade + potential_grade) / 4
            elif philo['Actual_or_potential'] == "Potential":
                final_grade = (grade + potential_grade) / 2
            else:
                final_grade = (2*grade + potential_grade) / 3

            if pos in ['K','P']:
                final_grade = final_grade - 5
            list_app = [row['name'], row['position'],grade,potential_grade,final_grade,team]
            output_df.loc[len(output_df)] = list_app

    




    return output_df


def main():
    teams = pandas.read_csv("Teams/team_info.csv",sep = ";")
    teams = list(teams.Team)
    list_df = []
    for t in teams:
        
        list_df.append(create_draftboard(t))

    output_df = pandas.concat(list_df)
    output_df.to_csv("Draft/draftboards.csv")

