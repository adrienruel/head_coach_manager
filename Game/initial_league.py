"""
Départ « Draft initiale » : toutes les équipes commencent sans aucun joueur et se partagent les joueurs de la ligue lors d'une draft en
53 tours, sans échanges (ordre en serpentin, tous les picks à leur équipe d'origine). Les autres picks (3 ans à venir) sont aussi remis à plat.

On part d'une ligue normale (intersaison prête) dont on retire les effectifs : tous ses joueurs deviennent la « classe » à drafter, en réutilisant la
machinerie de la draft (Draft/session.py, tableaux de draft de chaque équipe, chrono). Les contrats sont ceux du barème de rookies (années au hasard 1 à 4).
"""
import numpy as np
import pandas as pd

from Game.core import write_save

ROUNDS = 53
CLOCK_MINUTES = 1.5                       # chrono court : 1 696 sélections à faire
CLEAR_FILES = ["Rosters/roster_table.csv", "Rosters/contracts.csv", "Rosters/depth_chart.csv", "Rosters/st_depth.csv", "Rosters/roster_flags.csv"]


def is_initial(save):
    return bool((save.get("draft") or {}).get("initial"))


def close(save):
    """Fin de la draft initiale : le vivier est consommé ; la vraie classe de prospects de la saison suivante sera générée à la demande."""
    import os
    from Draft import college_season
    for path in (college_season.CLASS_PATH, college_season.PROSPECTS_PATH, "Draft/all_prospects_potentials.csv"):
        if os.path.exists(path):
            os.remove(path)
    fit_under_cap(save)


CAP_SHARE = 0.88                    # part du plafond gardée après la draft initiale : il reste de quoi signer les postes oubliés (botteurs, remplaçants)


def fit_under_cap(save):
    """
    Une fois les 53 tours joués, une équipe qui n'a choisi que des titulaires dépassait largement le plafond (jusqu'à 140 %) et la saison ne pouvait pas commencer.
    Ses contrats sont réduits tous dans la même proportion, comme au départ d'une ligue établie (Game/lifecycle.reprice_contracts).
    """
    from Game import economy
    ct = pd.read_csv("Rosters/contracts.csv")
    cap, floor = float(save["cap"]), economy.min_salary(save["year"])
    ct["Offer"] = ct["Offer"].astype(float)
    for ti, offers in ct.groupby("Team")["Offer"]:
        over = offers.sum() - CAP_SHARE * cap
        room = (offers - floor).clip(lower=0)                     # on ne descend jamais sous le salaire minimum
        if over > 0 and room.sum() > 0:
            ct.loc[offers.index, "Offer"] = offers - room * min(1.0, over / room.sum())
    ct["Offer"] = np.maximum(floor, ct["Offer"].round(-3)).astype(int)
    ct.to_csv("Rosters/contracts.csv", index=False)
    save["initial_capped"] = True


def snake_order(teams, year, rounds=ROUNDS):
    """Ordre de sélection en serpentin (le 1er tour tiré au sort, déterministe) : DataFrame Teams / Round / Pick."""
    rng = np.random.default_rng(int(year))
    first = list(rng.permutation(teams))
    rows, pick = [], 1
    for rnd in range(1, rounds + 1):
        for t in (first if rnd % 2 else first[::-1]):
            rows.append((t, rnd, pick))
            pick += 1
    return pd.DataFrame(rows, columns=["Teams", "Round", "Pick"])


def build_capital(order, capital, year, teams):
    """Picks de `year` = ceux de l'ordre (chacun à son équipe d'origine, 53 tours) ; les années suivantes : chaque équipe récupère ses propres picks."""
    values = pd.read_csv("Draft/picks_value.csv").set_index("Pick")["Value"]
    floor = float(values.min())
    cur = order.rename(columns={"Teams": "Team"}).copy()
    cur["Year"], cur["Owner"] = int(year), cur["Team"]
    cur["Value"] = [float(values.get(p, floor)) for p in cur["Pick"]]
    future = capital[(capital["Year"] > year) & (capital["Year"] <= year + 2)].copy()
    if "Team" in future.columns and "Owner" in future.columns:
        future["Owner"] = future["Team"]
    return pd.concat([cur[["Team", "Round", "Year", "Owner", "Pick", "Value"]], future], ignore_index=True)


def convert(save, progress=print):
    """Transforme la partie qui vient de démarrer (ligue complète, phase re-signatures) en draft initiale. Retourne la sauvegarde."""
    import Draft.draftboard as draftboard
    import Teams.team_needs_generate as team_needs_generate
    year = int(save["year"])
    progress("Initial draft: rosters are emptied...")
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    potentials = pd.read_csv("Players/all_players_potentials.csv")
    ratings.drop_duplicates("player_id").to_csv("Draft/all_prospects_ratings.csv", index=False)
    potentials.drop_duplicates("player_id").to_csv("Draft/all_prospects_potentials.csv", index=False)
    from Draft import college_season
    college_season._write_info(year, 0)                   # la « classe » en place est notre vivier : ensure_class ne doit pas la régénérer pendant la draft
    for path in CLEAR_FILES:
        try:
            cols = pd.read_csv(path, nrows=0).columns
        except (OSError, ValueError):
            continue
        pd.DataFrame(columns=cols).to_csv(path, index=False)
    teams = pd.read_csv("Teams/team_info.csv", sep=";")["Team"].tolist()
    order = snake_order(teams, year)
    order.to_csv("Draft/draft_order.csv", index=False)
    capital = build_capital(order, pd.read_csv("Rosters/draft_capital.csv"), year, teams)
    capital.to_csv("Rosters/draft_capital.csv", index=False)
    progress("Initial draft: team needs and draft boards...")
    import Rosters.rosters_functions as rf
    rf.create_full_table()
    team_needs_generate.main()
    draftboard.main()
    save["draft"] = {"picks": [], "finished": False, "mock": [], "initial": True, "no_trades": True, "speed": 0.5}
    save["phase"] = "draft"
    save["initial_start"] = True
    write_save(save)
    return save
