import pandas as pd
import numpy as np

def player_progression(actual_row, potential_row, attributes):
    for _, row in attributes.iterrows():
        attr = row['Attribute']
        cat = row['Category']

        actual_value = actual_row[attr]
        potential_value = potential_row[attr]
        diff = potential_value - actual_value

        # règles d’amélioration selon catégorie et âge
        if cat == 'mental':
            improvement = np.random.randint(-1, 6)
        elif cat == 'technical':
            if actual_row['age'] < 28:
                improvement = np.random.randint(-1, 6)
            elif actual_row['age'] < 32:
                improvement = np.random.randint(-2, 3)
            else:
                improvement = np.random.randint(-5, 2)
        elif cat == 'physical':
            if actual_row['age'] < 26:
                improvement = np.random.randint(-1, 6)
            elif actual_row['age'] < 30:
                improvement = np.random.randint(-2, 3)
            else:
                improvement = np.random.randint(-5, 2)
        else:
            continue

        actual_value = actual_value + min(diff, improvement)
        actual_row[attr] = max(0, min(100, actual_value))  # bornage 0-100
    return actual_row


def recalculate_grade(actual_row, weights_df):
    # filtre les pondérations pertinentes
    weights = weights_df[
        (weights_df['Philosophy'] == 'Balanced') &
        (weights_df['Position'] == actual_row['position'])
    ].drop(columns=['Philosophy', 'Position'])

    if weights.empty:
        actual_row['grade'] = np.nan
        return actual_row

    row = weights.iloc[0]
    grade = (actual_row[row.index] * row).sum() / row.sum()
    actual_row['grade'] = grade
    return actual_row


def main():
    # chargements uniques
    attributes = pd.read_csv("Players/attribute_cat.csv", sep=";")
    weights_df = pd.read_csv("Players/Players_weights.csv", sep=";")
    all_players = pd.read_csv("Players/all_players_ratings.csv")
    all_potential = pd.read_csv("Players/all_players_potentials.csv")

    updated_players = []

    for index, player in all_players.iterrows():
        potential_row = all_potential.loc[all_potential['name'] == player['name']].iloc[0]
        player = player_progression(player.copy(), potential_row, attributes)
        player = recalculate_grade(player, weights_df)
        updated_players.append(player)

        if index % 100 == 0:
            print(f"{index}/{len(all_players)} players updated")

    updated_df = pd.DataFrame(updated_players)
    updated_df.sort_values('grade', ascending=False, inplace=True)
    updated_df.to_csv("Players/all_players_ratings.csv", index=False)
    print(updated_df.sort_values('grade', ascending = False).head(10))
    print("✅ Mise à jour terminée !")


def player_retirement(player_row, league_avg_grade):
    age = player_row['age']
    grade = player_row['grade']

    # ---- Base retirement probability from age ----
    if age < 30:
        return False
    elif age < 35:
        retire_chance = 0.05 + (age - 30) * 0.10
    else:
        retire_chance = 0.55 + (age - 35) * 0.15

    # ---- Adjustment based on deviation from league average ----
    # deviation = positive si joueur > moyenne, négatif sinon
    deviation = grade - league_avg_grade

    # Convert deviation to an adjustment factor
    # Exemple : ±15 points → ±10% d’ajustement
    # Tu peux facilement changer ce coefficient (ici 0.10)
    grade_factor = - deviation / 15 * 0.10

    # Clamp pour éviter des valeurs extrêmes
    grade_factor = max(-0.20, min(0.20, grade_factor))

    # Combine âge + qualité
    adjusted_chance = retire_chance + grade_factor
    adjusted_chance = max(0, min(1, adjusted_chance))

    return np.random.rand() < adjusted_chance
def retire_players():
    all_players = pd.read_csv("Players/all_players_ratings.csv")
    all_players['age'] += 1  # Incrémente l’âge de tous les joueurs
    retirees = []
    league_avg_grade = all_players['grade'].mean()
    for index, player in all_players.iterrows():
        if player_retirement(player,league_avg_grade):
            retirees.append(player['name'])

    remaining_players = all_players[~all_players['name'].isin(retirees)]
    remaining_players.to_csv("Players/all_players_ratings.csv", index=False)
    players_id = all_players.loc[all_players['name'].isin(retirees), "player_id"].tolist()
    roster_table = pd.read_csv("Rosters/roster_table.csv")
    roster_table = roster_table[~roster_table['player'].isin(players_id)]
    roster_table.to_csv("Rosters/roster_table.csv",index = False)
    print(f"✅ {len(retirees)} joueurs à la retraite : {', '.join(retirees)}")
if __name__ == "__main__":
    main()
