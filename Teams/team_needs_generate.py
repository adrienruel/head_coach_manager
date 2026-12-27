import pandas
from Players.add_fullbacks import roster_minimum as _roster_minimum      # ce fichier lu avec la ligne FB, même s'il date d'avant le poste
import numpy
import Teams.generate_rosters_sheet 
POSITIONS = ["QB","RB","FB","WR","TE","OL","DL","LB","CB","S","K","P","LS"]


def position_need(pos, position_roster, team_evaluations, minmax):
    """
    Besoin d'une équipe à un poste : "Heavy Need" / "Need" / "No Need" / "Filled" / "No Room".
    position_roster : joueurs de l'équipe à ce poste (colonne 'grade') ; team_evaluations : évaluations de l'équipe
    (colonnes Position, Grade) ; minmax : roster_minimum.csv.
    """
    row = minmax[minmax['position'] == pos].iloc[0]
    pos_evals = team_evaluations[team_evaluations['Position'] == pos].Grade
    return _need(pos, position_roster['grade'].tolist(), numpy.mean(pos_evals), pos_evals.max(), row.minimum, row.maximum, row.for_ratings)


def _need(pos, grades, position_avg, position_best, position_min, position_max, nb_eval):
    """`position_need` à partir des notes des joueurs de l'équipe, de la moyenne et de la meilleure évaluation du poste, et des effectifs attendus."""
    if len(grades) < position_min:
        return "Heavy Need"
    if len(grades) >= position_max:
        return "No Room"
    if not grades:                                      # poste facultatif (fullback, minimum 0) sans personne : rien à pourvoir
        return "No Need"
    if len(grades) > nb_eval:
        grades = sorted((g for g in grades if g == g), reverse=True)[:nb_eval]
    amplitude = (position_best - position_avg) / 3
    total = 0
    for i, grade in enumerate(grades):
        total = total + grade * (len(grades) - i)
    team_position_avg = total / sum(range(1, len(grades) + 1))

    if pos in ("QB", "WR"):
        if pos == "WR":
            position_avg = position_avg - 2
        if position_avg > team_position_avg:
            return "Heavy Need"
        if team_position_avg > position_avg + amplitude:
            return "Filled"
        if team_position_avg > position_avg + 0.5 * amplitude:
            return "No Need"
        return "Need"
    if position_avg > team_position_avg:
        return "Heavy Need"
    if team_position_avg > position_avg + 2 * amplitude:
        return "Filled"
    if team_position_avg > position_avg + amplitude:
        return "No Need"
    return "Need"


def main(initial_draft = False):
    Teams.generate_rosters_sheet.create_full_table()
    roster = pandas.read_csv("Rosters/full_roster.csv")
    minmax = _roster_minimum()
    teams_df = pandas.read_csv("Teams/team_info.csv", sep = ";")
    evaluations = pandas.read_csv("Teams/team_players_evaluation.csv")
    teams = list(teams_df.Team)

    df = pandas.DataFrame(columns = ['Team'] + POSITIONS, index = teams)
    evals = {k: (g.mean(), g.max()) for k, g in evaluations.groupby(['Team', 'Position'])['Grade']}
    grades = {k: g.tolist() for k, g in roster.groupby(['Team', 'position'])['grade']}
    limits = {r.position: (r.minimum, r.maximum, r.for_ratings) for r in minmax.itertuples()}
    for team in teams:
        from Game import fullback
        mine = {**limits, "FB": fullback.limits(team)}                  # le fullback dépend de la philosophie offensive de l'équipe
        df.loc[team, POSITIONS] = [_need(pos, grades.get((team, pos), []), *evals.get((team, pos), (numpy.nan, numpy.nan)), *mine[pos]) for pos in POSITIONS]
    df['Team'] = df.index
    df.to_csv("Teams/team_needs.csv")
