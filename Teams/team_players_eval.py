import os
import pandas as pd
import numpy as np
from concurrent.futures import ProcessPoolExecutor

from Teams import engine_fit, scheme_need
from Teams.scouting import (OWN_PLAYER_SD_FACTOR, _gain_noise, perceived_values, ponderate_need,
                            team_normals, team_weights)


def evaluate_position(position, df, potential_df, scouts, needs, philo, player_philo, player_weights,
                      attribute_cat, team, z_by_id, own_ids, fit=0.0, scheme_shift=0.0):
    pos_df = df[df["position"] == position]
    if pos_df.empty:
        return pd.DataFrame()

    weights = team_weights(position, player_philo, player_weights, pos_df.columns, fit)
    pot = potential_df.drop_duplicates("player_id").set_index("player_id").reindex(pos_df["player_id"])
    sd_factor = np.where(pos_df["player_id"].isin(own_ids), OWN_PLAYER_SD_FACTOR, 1.0)
    grade, potential_gain = perceived_values(position, pos_df, pot, weights, scouts, attribute_cat,
                                             z_by_id, sd_factor)
    potential_grade = grade + np.maximum(potential_gain, 0) + _gain_noise(len(grade))      # jamais sous le niveau actuel

    results = []
    for k, (_, row) in enumerate(pos_df.iterrows()):
        g = ponderate_need(grade[k], needs[position], philo["Need_or_value"]) + scheme_shift
        pg = ponderate_need(potential_grade[k], needs[position], philo["Need_or_value"]) + scheme_shift

        if philo["Actual_or_potential"] == "News":
            final_grade = (2 * g + pg) / 3
        elif philo["Actual_or_potential"] == "Potential":
            final_grade = (g + 2 * pg) / 3
        else:
            final_grade = (g + pg) / 2

        if row["age"] > 27:
            final_grade = g

        results.append([row["name"], row["position"], g, pg, final_grade, team, row["player_id"]])

    return pd.DataFrame(results, columns=["Player", "Position", "Grade", "Potential Grade", "Final Grade", "Team", "player_id"])


def create_draftboard(team, base_data):
    df, potential_df, scouts_df, needs_df, philo_df, player_philo_df, player_weights, attribute_cat, own_by_team, fits, *extra = base_data
    scheme_shift = (extra[0] if extra else {}).get(team, {})

    scouts = scouts_df.query("Team == @team").iloc[0]
    needs = needs_df.query("Team == @team").iloc[0]
    philo = dict(philo_df.query("Team == @team").iloc[0])
    player_philo = player_philo_df.query("Team == @team")
    own_ids = own_by_team.get(team, set())

    z_by_id = team_normals(team, df["player_id"], len(attribute_cat))
    fit = fits.get(team, 0.0)                                           # l'œil du GM de l'équipe pour ce que le moteur récompense (0 pour l'équipe du joueur GM)
    eye_scale = 0.5 + 0.5 * float(fit)                                   # the engine eye helps read what the scheme demands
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
    coach_philosophy.sync(pd.read_csv("Coaches/coaches.csv"), pd.read_csv("Coaches/team_coaches.csv"))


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

    with ProcessPoolExecutor() as executor:
        results = executor.map(create_draftboard, teams, [base_data] * len(teams))

    output_df = pd.concat(results, ignore_index=True)
    output_df.to_csv("Teams/team_players_evaluation.csv", index=False)
    print("✅ Draftboards generated for all teams!")


if __name__ == "__main__":
    main()
