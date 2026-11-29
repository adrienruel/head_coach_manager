import pandas as pd

ratings = pd.read_csv(r"c:/Users/adrie/OneDrive/Bureau/draft/Rosters/full_roster.csv")



def get_on_field_players_mean(team,offense = True, personnel = 11):
        teamplayers = ratings[ratings["Team"] == team]
        if personnel == 11:
            positions_needed = {
                "QB": 1,
                "RB": 1,
                "WR": 3,
                "TE": 1,
                "OL": 5,
                "DL": 4,
                "LB": 2,
                "CB": 3,
                "S": 2,
                "K": 1,
                "P": 1
            }
        elif personnel == 10:
            positions_needed = {
                "QB": 1,
                "RB": 1,
                "WR": 4,
                "TE": 0,
                "OL": 5,
                "DL": 4,
                "LB": 1,
                "CB": 3,
                "S": 3,
                "K": 1,
                "P": 1
            }
        elif personnel == 12:
            positions_needed = {
                "QB": 1,
                "RB": 1,
                "WR": 2,
                "TE": 2,
                "OL": 5,
                "DL": 4,
                "LB": 3,
                "CB": 2,
                "S": 2,
                "K": 1,
                "P": 1
            }
        elif personnel == 22:
            positions_needed = {
                "QB": 1,
                "RB": 2,
                "WR": 1,
                "TE": 2,
                "OL": 5,
                "DL": 4,
                "LB": 4,
                "CB": 1,
                "S": 2,
                "K": 1,
                "P": 1
            }
        selected_players = []
        teamplayers = teamplayers.sort_values('grade', ascending=False)
        if offense == True:
            for position in ["QB","RB","WR","TE","OL"]:
                players_at_position = teamplayers[teamplayers["position"] == position]
                selected = players_at_position.nlargest(positions_needed[position], 'grade')
                selected_players.extend(selected['name'].tolist())
            return selected_players
        if offense == False:
            for position in ["DL","LB","CB","S"]:
                players_at_position = teamplayers[teamplayers["position"] == position]
                selected = players_at_position.nlargest(positions_needed[position], 'grade')
                selected_players.extend(selected['name'].tolist())
            return selected_players
def get_team_grade(selected_players, offense=True, play_type="pass"):
    """
    selected_players : liste de noms de joueurs
    offense : True = attaque, False = défense
    play_type : 'pass' ou 'run'
    """

    ratings = pd.read_csv(r"c:/Users/adrie/OneDrive/Bureau/draft/Rosters/full_roster.csv")

    play_type = play_type.lower()
    if play_type not in ["pass", "run"]:
        raise ValueError("play_type doit être 'pass' ou 'run'.")

    # -----------------------------
    # ⚙️ Pondérations Attaque
    # -----------------------------
    offense_weights = {
        "QB": {"pass": 0.70, "run": 0.10},
        "RB": {"pass": 0.10, "run": 0.60},
        "WR": {"pass": 0.40, "run": 0.10},
        "TE": {"pass": 0.25, "run": 0.20},
        "OL": {"pass": 0.30, "run": 0.40},
    }

    # -----------------------------
    # ⚙️ Pondérations Défense
    # -----------------------------
    defense_weights = {
        "DL": {"pass": 0.40, "run": 0.30},
        "EDGE": {"pass": 0.50, "run": 0.30},
        "LB": {"pass": 0.30, "run": 0.40},
        "CB": {"pass": 0.50, "run": 0.20},
        "S": {"pass": 0.45, "run": 0.25},
    }

    # ------------------------------------------
    # 📊 Colonnes offense selon le type de jeu
    # ------------------------------------------
    pass_cols_off = [
        "accuracy", "arm_talent",
        "route running", "catching",
        "pass_block_footwork", "pass_block_strenght"
    ]

    run_cols_off = [
        "speed", "strength",
        "trucking", "vision",
        "run_block_footwork", "run_block_strength"
    ]

    # ------------------------------------------
    # 📊 Colonnes défense selon le type de jeu
    # ------------------------------------------
    pass_cols_def = [
        "man_coverage", "zone_coverage",
        "pass_rush_technique", "pass_rush_strength",
        "tackle"
    ]

    run_cols_def = [
        "block_shedding", "tackle",
        "strength", "run_block_strength"
    ]

    # ------------------------------------------
    # 🧮 Calcul
    # ------------------------------------------
    team_score = 0
    details = {}

    for name in selected_players:
        row = ratings[ratings["name"] == name]
        if row.empty:
            print(f"⚠️ Joueur introuvable : {name}")
            continue

        row = row.iloc[0]
        pos = row["position"]

        # -------------------------
        # 🔥 Attaque
        # -------------------------
        if offense:
            if play_type == "pass":
                stats = row[pass_cols_off].fillna(0)
            else:
                stats = row[run_cols_off].fillna(0)

            base_score = stats.mean()
            weight = offense_weights.get(pos, {"pass": 0.10, "run": 0.10})[play_type]
            player_score = base_score * weight

        # -------------------------
        # 🛡 Défense
        # -------------------------
        else:
            if play_type == "pass":
                stats = row[pass_cols_def].fillna(0)
            else:
                stats = row[run_cols_def].fillna(0)

            base_score = stats.mean()
            weight = defense_weights.get(pos, {"pass": 0.20, "run": 0.20})[play_type]
            player_score = base_score * weight

        # Mise à jour
        team_score += player_score
        details[name] = {
            "position": pos,
            "base_score": float(base_score),
            "weight": float(weight),
            "final_score": float(player_score)
        }

    return team_score, details



print(get_team_grade(get_on_field_players_mean("Patriots", offense=True, personnel=11), offense=True, play_type="pass")[0])
print(get_team_grade(get_on_field_players_mean("Patriots", offense=True, personnel=11), offense=True, play_type="run")[0])
print(get_team_grade(get_on_field_players_mean("Chiefs", offense=False, personnel=11), offense=False, play_type="pass")[0])
print(get_team_grade(get_on_field_players_mean("Chiefs", offense=False, personnel=11), offense=False, play_type="run")[0])

