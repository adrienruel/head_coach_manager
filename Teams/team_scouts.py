import pandas
import random

POSITIONS = ["QB", "RB", "FB", "WR", "TE", "OL", "DL", "LB", "CB", "S", "K", "P", "LS"]
CATEGORIES = ["physical", "technical", "mental"]


def main(output="Teams/team_scouts.csv"):
    """
    Niveau de scouting (1 = mauvais ... 5 = très bon) par équipe, poste et catégorie.
    Chaque équipe a une qualité générale (staff), avec une variation par poste/catégorie.
    """
    teams = list(pandas.read_csv("Teams/team_info.csv", sep=";").Team)
    columns = [f"{p}_{c}" for p in POSITIONS for c in CATEGORIES]

    df = pandas.DataFrame(index=teams, columns=columns)
    for team in df.index:
        team_quality = random.randint(2, 5)
        for col in df.columns:
            df.loc[team, col] = min(5, max(1, team_quality + random.choice([-1, 0, 0, 1])))
    df["Team"] = df.index
    df.to_csv(output)


if __name__ == "__main__":
    main()
