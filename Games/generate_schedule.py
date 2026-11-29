import pandas as pd
import os
import shutil
import stat
import time
def balance_home_away(schedule):
    """
    Équilibre Home/Away pour que chaque équipe ait 8 Home et 8 Away.
    Avec la nouvelle génération symétrique, il suffit d'alterner Home/Away.
    """
    teams = pd.unique(schedule[['Home','Away']].values.ravel())
    home_counts = {t: 0 for t in teams}
    schedule = schedule.copy()

    for idx, row in schedule.iterrows():
        home, away = row['Home'], row['Away']

        # Si home a déjà 8 matchs à domicile, on inverse
        if home_counts[home] >= 8:
            schedule.loc[idx, ['Home','Away']] = [away, home]
            home_counts[away] += 1
        else:
            home_counts[home] += 1

    return schedule
def remove_readonly(func, path, excinfo):
    """Error handler to remove read-only attribute"""
    os.chmod(path, stat.S_IWRITE)
    func(path)

def safe_remove_folder(folder_path, max_retries=3):
    """Safely remove a folder with retries"""
    for attempt in range(max_retries):
        try:
            if os.path.exists(folder_path):
                shutil.rmtree(folder_path, onerror=remove_readonly)
            return True
        except PermissionError:
            if attempt < max_retries - 1:
                time.sleep(0.5)  # Wait before retry
            else:
                # Last resort: just empty the contents
                print(f"Warning: Could not delete {folder_path}, emptying contents instead")
                try:
                    for item in os.listdir(folder_path):
                        item_path = os.path.join(folder_path, item)
                        try:
                            if os.path.isfile(item_path):
                                os.chmod(item_path, stat.S_IWRITE)
                                os.remove(item_path)
                            elif os.path.isdir(item_path):
                                shutil.rmtree(item_path, onerror=remove_readonly)
                        except:
                            pass
                except:
                    pass
                return False




def main(year):
    

# Method 1: Create folder or empty if exists
    folder_path = "Games/" + str(year)
    folder_path2 = "Games/" + str(year) + "/GameLogs"
    safe_remove_folder(folder_path)
    os.makedirs(folder_path2, exist_ok=True)
    # Chargement des données
    team_df = pd.read_csv("Teams/team_info.csv", sep=";")
    division_play = pd.read_csv("Games/division_play.csv", sep=";")

    schedule = pd.DataFrame(columns=["GameId","Week","Home","Away","Type"])
    seen_matches = set()
    i = 0

    for team in team_df.Team:
        division = team_df.loc[team_df['Team']==team,'Division'].values[0]
        conference = team_df.loc[team_df['Team']==team,'Conference'].values[0]

        # --- 1️⃣ Division (aller-retour)
        division_teams = team_df[(team_df['Division']==division) & (team_df['Team']!=team)].Team
        for div_team in division_teams:
            key = tuple(sorted([team, div_team]))
            if key not in seen_matches:
                seen_matches.add(key)
                # Aller
                schedule.loc[i] = [i, 0, team, div_team, 'Division']
                i += 1
                # Retour
                schedule.loc[i] = [i, 0, div_team, team, 'Division']
                i += 1

        # --- 2️⃣ Intra-conférence rotation
        team_div_play = division_play[division_play['Div']==division]
        intram = year % 3
        intra_div = team_div_play[(team_div_play['Conference']=='Intra') & 
                                  (team_div_play['Year']==intram)].Div2.values[0]
        for div_team in team_df[team_df['Division']==intra_div].Team:
            key = tuple(sorted([team, div_team]))
            if key not in seen_matches:
                seen_matches.add(key)
                schedule.loc[i] = [i, 0, team, div_team, 'Intra Conference']
                i += 1

        # --- 3️⃣ Extra-conférence rotation
        extram = year % 4
        extra_div = team_div_play[(team_div_play['Conference']=='Extra') &
                                  (team_div_play['Year']==extram)].Div2.values[0]
        for div_team in team_df[team_df['Division']==extra_div].Team:
            key = tuple(sorted([team, div_team]))
            if key not in seen_matches:
                seen_matches.add(key)
                schedule.loc[i] = [i, 0, team, div_team, 'Extra Conference']
                i += 1

        # --- 4️⃣ Same-rank intra-conférence
        teams_in_div = team_df[team_df['Division']==division].reset_index()
        rank_in_div = teams_in_div[teams_in_div['Team']==team].index.values[0]
        other_divs = team_df[(team_df['Conference']==conference) & 
                             (team_df['Division']!=division)]['Division'].unique()
        for div in other_divs:
            ranked_team = team_df[team_df['Division']==div].reset_index().iloc[rank_in_div]['Team']
            key = tuple(sorted([team, ranked_team]))
            if key not in seen_matches:
                seen_matches.add(key)
                schedule.loc[i] = [i, 0, team, ranked_team, 'Same Rank']
                i += 1

    # --- Numérotation des semaines
    schedule['Week'] = (schedule.index % 17) + 1
    schedule['GameId'] = range(len(schedule))

    # --- Équilibrage Home/Away parfait
    schedule = balance_home_away(schedule)

    # --- Sauvegarde
    schedule.to_csv(f"Games/{year}/schedule.csv", index=False)
    print(f"✅ Calendrier {year} généré avec {len(schedule)} matchs.")
    return schedule


if __name__ == "__main__":
    main(2015)
