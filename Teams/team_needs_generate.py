import pandas
import numpy
import Teams.generate_rosters_sheet 
POSITIONS = ["QB","RB","WR","TE","OL","DL","LB","CB","S","K","P","LS"]


def position_need(pos, position_roster, team_evaluations, minmax):
    """
    Besoin d'une équipe à un poste : "Heavy Need" / "Need" / "No Need" / "Filled" / "No Room".
    position_roster : joueurs de l'équipe à ce poste (colonne 'grade') ; team_evaluations : évaluations de l'équipe
    (colonnes Position, Grade) ; minmax : roster_minimum.csv.
    """
    row = minmax[minmax['position'] == pos].iloc[0]
    position_min, position_max, nb_eval = row.minimum, row.maximum, row.for_ratings
    if position_roster.shape[0] < position_min:
        return "Heavy Need"
    if position_roster.shape[0] >= position_max:
        return "No Room"
    pos_evals = team_evaluations[team_evaluations['Position'] == pos].Grade
    position_avg = numpy.mean(pos_evals)
    position_best = pos_evals.max()
    if position_roster.shape[0] > nb_eval:
        position_roster = position_roster.sort_values('grade', ascending = False).head(nb_eval)
    amplitude = (position_best - position_avg) / 3
    grades, total = position_roster['grade'].tolist(), 0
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
    minmax = pandas.read_csv("Rosters/roster_minimum.csv", sep = ";")
    teams_df = pandas.read_csv("Teams/team_info.csv", sep = ";")
    evaluations = pandas.read_csv("Teams/team_players_evaluation.csv")
    teams = list(teams_df.Team)

    df = pandas.DataFrame(columns = ['Team'] + POSITIONS, index = teams)
    by_team, rosters = dict(tuple(evaluations.groupby('Team'))), dict(tuple(roster.groupby('Team')))
    for team in teams:
        team_evaluations, team_roster = by_team.get(team, evaluations.iloc[:0]), rosters.get(team, roster.iloc[:0])
        df.loc[team, POSITIONS] = [position_need(pos, team_roster[team_roster['position'] == pos], team_evaluations, minmax) for pos in POSITIONS]
    df['Team'] = df.index
    df.to_csv("Teams/team_needs.csv")
