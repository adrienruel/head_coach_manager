import os

import numpy as np
import pandas

from Draft import user_scouting
from Teams import engine_fit, scheme_need
from Draft.colleges import context_effect, load_colleges
from Teams.scouting import _gain_noise, perceived_drive, perceived_values, ponderate_need, team_normals, team_weights

# Effet de la production universitaire sur la note d'une équipe : points de grade par écart-type
# de production (~15 points) une fois le contexte universitaire retiré par les scouts.
PRODUCTION_STOCK_POINTS = 1.2
PRODUCTION_SPREAD = 15.0
# La production d'un kicker/punter dit peu de choses sur sa valeur
PRODUCTION_POSITION_FACTOR = {"K": 0.5, "P": 0.5}
# Le drive perçu (interview) rend un prospect plus ou moins attractif : il progressera plus ou moins vite. Points de potentiel par écart-type de drive.
DRIVE_POTENTIAL_POINTS = 1.0


def production_bonus(position, prospects, colleges, scouts):
    """
    Bonus (en points de grade) donné par une équipe à la production de chaque prospect.
    Les bons scouts retirent l'effet de l'entourage et du staff de l'université ("il produit parce qu'il est
    bien entouré") ; les mauvais prennent la production pour argent comptant.
    """
    if "production" not in prospects.columns or "college" not in prospects.columns:
        return np.zeros(len(prospects))
    skill = np.mean([scouts.get(f"{position}_{c}", 5) for c in ("physical", "technical", "mental")]) / 6
    ctx = context_effect(colleges, prospects["college"])
    adjusted = prospects["production"].values - min(skill, 1.0) * ctx
    factor = PRODUCTION_POSITION_FACTOR.get(position, 1.0)
    return factor * PRODUCTION_STOCK_POINTS * (adjusted - 50) / PRODUCTION_SPREAD


def create_draftboard(team, data):
    prospects, potential_df, scouts_df, needs_df, philo_df, player_philo_df, player_weights, attribute_cat, colleges, fits, *extra = data
    scheme_shift = (extra[0] if extra else {}).get(team, {})

    scouts = scouts_df[scouts_df["Team"] == team].iloc[0]
    needs = needs_df[needs_df["Team"] == team].iloc[0]
    philo = philo_df[philo_df["Team"] == team].iloc[0]
    player_philo = player_philo_df[player_philo_df["Team"] == team]

    z_by_id = team_normals(team, prospects["player_id"], len(attribute_cat))
    pot_all = potential_df.drop_duplicates("player_id").set_index("player_id")

    eye_scale = 0.5 + 0.5 * float(fits.get(team, 0.0))
    fit = fits.get(team, 0.0)                                                             # l'œil du GM de l'équipe pour ce que le moteur récompense (0 pour l'équipe du joueur GM)
    frames = []
    for pos in prospects["position"].unique():
        pos_df = prospects[prospects["position"] == pos]
        weights = team_weights(pos, player_philo, player_weights, pos_df.columns, fit)
        pot = pot_all.reindex(pos_df["player_id"])
        sd_factor = user_scouting.factor(team, pos_df)                                     # séances de scouting en saison + notoriété
        grade, potential_gain = perceived_values(pos, pos_df, pot, weights, scouts, attribute_cat, z_by_id, sd_factor=sd_factor)
        if "drive" in pos_df.columns:
            potential_gain = potential_gain + DRIVE_POTENTIAL_POINTS * (perceived_drive(team, pos_df, scouts, sd_factor) - 60.0) / 15.0

        bonus = production_bonus(pos, pos_df, colleges, scouts)
        grade = grade + bonus
        potential_grade = grade + np.maximum(potential_gain, 0) + _gain_noise(len(grade))      # jamais sous le niveau actuel

        shift = ponderate_need(0.0, needs[pos], philo["Need_or_value"]) + eye_scale * scheme_shift.get(pos, 0.0)                 # le bonus ou malus de besoin est le même pour tous les prospects du poste
        g = np.asarray(grade, dtype=float) + shift
        pg = np.asarray(potential_grade, dtype=float) + shift
        mode = philo["Actual_or_potential"]
        if mode == "News":
            final_grade = (3 * g + pg) / 4
        elif mode == "Potential":
            final_grade = (g + pg) / 2
        else:
            final_grade = (2 * g + pg) / 3
        if pos in ["K", "P", "LS"]:
            final_grade = final_grade * 0.78 - 2      # un K / P (même excellent) ne se prend pas avant les tours tardifs
        frames.append(pandas.DataFrame({"Player": pos_df["name"].values, "Position": pos_df["position"].values, "Grade": g, "Potential Grade": pg,
                                        "Final Grade": final_grade, "Team": team, "player_id": pos_df["player_id"].values}))
    return pandas.concat(frames, ignore_index=True)


def load_data():
    return (
        pandas.read_csv("Draft/all_prospects_ratings.csv"),
        pandas.read_csv("Draft/all_prospects_potentials.csv"),
        pandas.read_csv("Teams/team_scouts.csv"),
        pandas.read_csv("Teams/team_needs.csv"),
        pandas.read_csv("Teams/draft_philosophy.csv"),
        pandas.read_csv("Teams/team_players_philosophy.csv"),
        pandas.read_csv("Players/Players_weights.csv", sep=";"),
        pandas.read_csv("Players/attribute_cat.csv", sep=";"),
        load_colleges(),
        engine_fit.team_fits(exempt=engine_fit.user_team()),                              # l'équipe dont vous êtes le GM n'a pas d'œil de GM IA
        scheme_need.shifts(list(pandas.read_csv("Teams/team_info.csv", sep=";").Team)),
    )


def refresh_team(team):
    """Recalcule le tableau de draft d'UNE équipe (après des séances de scouting) et le remplace dans Draft/draftboards.csv."""
    board = create_draftboard(team, load_data())
    old = pandas.read_csv("Draft/draftboards.csv", index_col=0) if os.path.exists("Draft/draftboards.csv") else None
    merged = board if old is None else pandas.concat([old[old["Team"] != team], board], ignore_index=True)
    merged.to_csv("Draft/draftboards.csv")


def main():
    data = load_data()
    teams = list(pandas.read_csv("Teams/team_info.csv", sep=";").Team)
    output_df = pandas.concat([create_draftboard(t, data) for t in teams])
    output_df.to_csv("Draft/draftboards.csv")
