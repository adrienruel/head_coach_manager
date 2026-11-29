import pandas
def coach_test():
    team_coaches = pandas.read_csv("Coaches/team_coaches.csv")
    assert team_coaches['Coach'].is_unique == True
    coaches = pandas.read_csv("Coaches/coaches.csv")
    assert coaches['coach_id'].is_unique == True
    team_df = pandas.read_csv("Teams/team_info.csv",sep = ";")
    teams = team_df['Team'].unique()

    # Liste de tous les postes
    positions = ["QB","RB","WR","TE","OL","DL","LB","DB","HC","OC","DC","ST"]

    # Vérifier pour chaque équipe si elle a un coach pour chaque poste
    missing = []

    for team in teams:
        team_positions = team_coaches[team_coaches['Team'] == team]['Position'].unique()
        for pos in positions:
            if pos not in team_positions:
                missing.append((team, pos))

    if missing:
        print("⚠️ Postes manquants :")
        for team, pos in missing:
            print(f"Equipe {team} n'a pas de coach pour {pos}")
    else:
        print("✅ Toutes les équipes ont un coach pour chaque poste !")