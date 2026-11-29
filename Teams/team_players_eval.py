import pandas as pd
import random
from concurrent.futures import ProcessPoolExecutor

def ponderate_need(grade, need, philo):
    modifier = {"Need": 1.5, "": 0.5}.get(philo, 1)
    if need == "Heavy Need":
        grade += 2 * modifier
    elif need == "Need":
        grade += 1 * modifier
    elif need == "Filled":
        grade -= 2 * modifier
    return grade


def evaluate_position(position, df, potential_df, scouts, needs, philo, player_philo, player_weights, attribute_cat, team):
    pos_df = df[df["position"] == position]
    pos_potentials = potential_df[potential_df["position"] == position]
    if pos_df.empty:
        return pd.DataFrame()

    # Récupération philosophie pour ce poste
    if position in player_philo.columns:
        pos_philo = player_philo[position].values[0]
    else:
        pos_philo = "Balanced"

    weights = (
        player_weights.query("Position == @position and Philosophy == @pos_philo")
        .drop(columns=["Position", "Philosophy"])
        .iloc[0]
    )
    weights = weights / weights.sum()

    results = []
    for _, row in pos_df.iterrows():
        age = row['age']
        potential_row = pos_potentials.loc[pos_potentials["name"] == row["name"]]
        if potential_row.empty:
            continue
        potential_row = potential_row.iloc[0]

        grade = 0
        potential_grade = 0
        for att in weights.index:
            tmp_att = attribute_cat.loc[attribute_cat["Attribute"] == att].iloc[0]
            cat = tmp_att["Category"]
            sc_modifier = {"physical": 1, "mental": 3, "technical": 2}.get(cat, 2)

            scout_value = scouts.get(f"{position}_{cat}", 3)
            noise = random.randint(-sc_modifier * (6 - scout_value), sc_modifier * (6 - scout_value))
            grade += weights[att] * (row[att] + noise)

            potential_att = max(0, potential_row[att] - row[att])
            potential_bonus = random.randint(0, potential_att + max(0, sc_modifier * (7 - scout_value)))
            potential_grade += weights[att] * potential_bonus

        potential_grade += grade
        grade = ponderate_need(grade, needs[position], philo["Need_or_value"])
        potential_grade = ponderate_need(potential_grade, needs[position], philo["Need_or_value"])

        if philo["Actual_or_potential"] == "Actual":
            final_grade = (2 * grade + potential_grade) / 3
        elif philo["Actual_or_potential"] == "Potential":
            final_grade = (grade + 2 * potential_grade) / 3
        else:
            final_grade = (grade + potential_grade) / 2
        
        if age > 27:
            final_grade = grade

        results.append([row["name"], row["position"], grade, potential_grade, final_grade, team])

    return pd.DataFrame(results, columns=["Player", "Position", "Grade", "Potential Grade", "Final Grade", "Team"])


def create_draftboard(team, base_data):
    df, potential_df, scouts_df, needs_df, philo_df, player_philo_df, player_weights, attribute_cat = base_data

    df_team = df.copy()
    potential_team = potential_df.copy()
    scouts = scouts_df.query("Team == @team").iloc[0]
    needs = needs_df.query("Team == @team").iloc[0]
    philo = dict(philo_df.query("Team == @team").iloc[0])
    player_philo = player_philo_df.query("Team == @team")

    random.seed(hash(team) % 10_000_000)

    dfs = []
    for pos in df_team["position"].unique():
        dfs.append(
            evaluate_position(pos, df_team, potential_team, scouts, needs, philo, player_philo, player_weights, attribute_cat, team)
        )
    return pd.concat(dfs, ignore_index=True)


def main():
    # Chargements uniques
    base_data = (
        pd.read_csv("Players/all_players_ratings.csv"),
        pd.read_csv("Players/all_players_potentials.csv"),
        pd.read_csv("Teams/team_scouts.csv"),
        pd.read_csv("Teams/team_needs.csv"),
        pd.read_csv("Teams/draft_philosophy.csv"),
        pd.read_csv("Teams/team_players_philosophy.csv"),
        pd.read_csv("Players/Players_weights.csv", sep=";"),
        pd.read_csv("Players/attribute_cat.csv", sep=";"),
    )

    teams = pd.read_csv("Teams/team_info.csv", sep=";")["Team"].tolist()

    with ProcessPoolExecutor() as executor:
        results = executor.map(create_draftboard, teams, [base_data] * len(teams))

    output_df = pd.concat(results, ignore_index=True)
    output_df.to_csv("Teams/team_players_evaluation.csv", index=False)
    print("✅ Draftboards générés pour toutes les équipes !")


if __name__ == "__main__":
    main()
