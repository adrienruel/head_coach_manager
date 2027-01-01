import os
import pandas as pd
import numpy as np

from Teams import engine_fit, scheme_need
from Teams.scouting import (OWN_PLAYER_SD_FACTOR, _gain_noise, by_position, coach_say, perceived_values, ponderate_need,
                            team_normals, team_weights)


def evaluate_position(position, df, potential_df, scouts, needs, philo, player_philo, player_weights,
                      attribute_cat, team, z_by_id, own_ids, fit=0.0, scheme_shift=0.0):
    if position not in by_position(df, potential_df):
        return pd.DataFrame()
    pos_df, pot = by_position(df, potential_df)[position]

    weights = team_weights(position, player_philo, player_weights, pos_df.columns, fit)
    sd_factor = np.where(pos_df["player_id"].isin(own_ids), OWN_PLAYER_SD_FACTOR, 1.0)
    grade, potential_gain = perceived_values(position, pos_df, pot, weights, scouts, attribute_cat,
                                             z_by_id, sd_factor)
    potential_grade = grade + np.maximum(potential_gain, 0) + _gain_noise(len(grade))      # jamais sous le niveau actuel

    bonus = [ponderate_need(0.0, needs[position], philo["Need_or_value"]), scheme_shift]          # le besoin et le schéma pèsent autant pour tous les joueurs du poste
    g, pg = grade + bonus[0] + bonus[1], potential_grade + bonus[0] + bonus[1]
    if philo["Actual_or_potential"] == "News":
        final_grade = (2 * g + pg) / 3
    elif philo["Actual_or_potential"] == "Potential":
        final_grade = (g + 2 * pg) / 3
    else:
        final_grade = (g + pg) / 2
    final_grade = np.where(pos_df["age"].to_numpy() > 27, g, final_grade)
    return pd.DataFrame({"Player": pos_df["name"].to_numpy(), "Position": position, "Grade": g, "Potential Grade": pg, "Final Grade": final_grade,
                         "Team": team, "player_id": pos_df["player_id"].to_numpy()})


def create_draftboard(team, base_data):
    df, potential_df, scouts_df, needs_df, philo_df, player_philo_df, player_weights, attribute_cat, own_by_team, fits, *extra = base_data
    scheme_shift = (extra[0] if extra else {}).get(team, {})

    scouts = scouts_df[scouts_df["Team"] == team].iloc[0].to_dict()
    needs = needs_df[needs_df["Team"] == team].iloc[0].to_dict()
    philo = philo_df[philo_df["Team"] == team].iloc[0].to_dict()
    player_philo = player_philo_df[player_philo_df["Team"] == team]
    own_ids = own_by_team.get(team, set())

    z_by_id = team_normals(team, df["player_id"], len(attribute_cat))
    fit = fits.get(team, 0.0)                                           # l'œil du GM de l'équipe pour ce que le moteur récompense (0 pour l'équipe du joueur GM)
    eye_scale = (0.5 + 0.5 * float(fit)) * coach_say(player_philo)                                   # the engine eye helps read what the scheme demands
    dfs = [evaluate_position(pos, df, potential_df, scouts, needs, philo, player_philo, player_weights,
                             attribute_cat, team, z_by_id, own_ids, fit, eye_scale * scheme_shift.get(pos, 0.0))
           for pos in df["position"].unique()]
    return pd.concat(dfs, ignore_index=True)


def own_players_by_team(teams_info, roster_table):
    """{nom d'équipe: ensemble de player_id sous contrat}. roster_table['team'] = index dans team_info."""
    names = teams_info["Team"].tolist()
    out = {}
    for idx, grp in roster_table.groupby("team"):
        if 0 <= int(idx) < len(names):
            out[names[int(idx)]] = set(grp["player"])
    return out


def _sync_philosophy():
    """La philosophie des équipes suit le playbook de leurs OC / DC (Teams/coach_philosophy.py) : recalculée avant chaque évaluation."""
    if not (os.path.exists("Coaches/coaches.csv") and os.path.exists("Coaches/team_coaches.csv")):
        return
    from Teams import coach_philosophy
    from Coaches import reputation
    coaches, staff = pd.read_csv("Coaches/coaches.csv"), pd.read_csv("Coaches/team_coaches.csv")
    coach_philosophy.sync(coaches, staff, gms=engine_fit.gms_by_team(exempt=engine_fit.user_team()), reputations=reputation.by_team(coaches, staff))


def main():
    _sync_philosophy()
    # Chargements uniques
    teams_info = pd.read_csv("Teams/team_info.csv", sep=";")
    base_data = (
        pd.read_csv("Players/all_players_ratings.csv"),
        pd.read_csv("Players/all_players_potentials.csv"),
        pd.read_csv("Teams/team_scouts.csv"),
        pd.read_csv("Teams/team_needs.csv"),
        pd.read_csv("Teams/draft_philosophy.csv"),
        pd.read_csv("Teams/team_players_philosophy.csv"),
        pd.read_csv("Players/Players_weights.csv", sep=";"),
        pd.read_csv("Players/attribute_cat.csv", sep=";"),
        own_players_by_team(teams_info, pd.read_csv("Rosters/roster_table.csv")),
        engine_fit.team_fits(exempt=engine_fit.user_team()),
        scheme_need.shifts(teams_info["Team"].tolist()),
    )

    teams = teams_info["Team"].tolist()

    output_df = pd.concat([create_draftboard(t, base_data) for t in teams], ignore_index=True)          # sans processus : les démarrer (et leur copier les données) coûte plus cher que le calcul
    output_df.to_csv("Teams/team_players_evaluation.csv", index=False)
    print("✅ Draftboards generated for all teams!")


if __name__ == "__main__":
    main()
