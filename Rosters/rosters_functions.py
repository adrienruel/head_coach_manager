import pandas
from Players.add_fullbacks import roster_minimum as _roster_minimum      # ce fichier lu avec la ligne FB, même s'il date d'avant le poste
import numpy as np
import Teams.team_needs_generate as team_needs_generate
import os
import itertools
import random
from contextlib import contextmanager
import config

def init_table():
    output_df = pandas.DataFrame(columns=['team', 'player', 'contract'])
    output_df.to_csv("Rosters/roster_table.csv", index=False)


def _write_csv(df, path, attempts=6):
    """Écriture avec nouvelles tentatives : sous Windows / OneDrive, un fichier peut être verrouillé un instant (OSError 22 / 13)."""
    import time
    for attempt in range(attempts):
        try:
            df.to_csv(path, index=False)
            return
        except OSError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.2 * (attempt + 1))


_HELD = {"on": False, "frame": None}
_VERSIONS = itertools.count(1)


@contextmanager
def held_table():
    """
    Pendant les coupes de toute la ligue, Rosters/full_roster.csv est refait une centaine de fois alors que seule la dernière version compte : elle reste en mémoire et
    n'est écrite qu'à la sortie. Les fonctions de ce module la lisent par `full_table`.
    """
    if _HELD["on"]:
        yield
        return
    _HELD.update(on=True, frame=None)
    try:
        yield
    finally:
        frame = _HELD["frame"]
        _HELD.update(on=False, frame=None)
        if frame is not None:
            _write_csv(frame, "Rosters/full_roster.csv")


def full_table():
    """Effectif complet (tous les joueurs sous contrat, leur équipe et leurs notes)."""
    if _HELD["on"] and _HELD["frame"] is not None:
        return _HELD["frame"].copy()
    return pandas.read_csv("Rosters/full_roster.csv")


def create_full_table():
    roster_table = pandas.read_csv("Rosters/roster_table.csv")
    teams = pandas.read_csv("Teams/team_info.csv", sep=";")
    players = pandas.read_csv("Players/all_players_ratings.csv")

    teams['index'] = teams.index
    merged_df = roster_table.merge(teams, how='left', left_on="team", right_on="index")
    merged_df = merged_df.merge(players, how='left', left_on="player", right_on="player_id")
    merged_df['contract'] = np.random.randint(1, 6, size=merged_df.shape[0])
    if _HELD["on"]:
        merged_df.attrs["version"] = next(_VERSIONS)                    # FootballEngine.roster.load_team reconnaît ainsi un effectif qui a changé
        _HELD["frame"] = merged_df
        return
    _write_csv(merged_df, "Rosters/full_roster.csv")


def refresh_full_table():
    """Hors saison : refait full_roster.csv s'il est plus vieux que les effectifs ou les notes (retraites, signatures, coupes). Un joueur parti y restait sinon affiché."""
    path = "Rosters/full_roster.csv"
    if not os.path.exists(path) or any(os.path.getmtime(p) > os.path.getmtime(path) for p in ("Rosters/roster_table.csv", "Players/all_players_ratings.csv")):
        create_full_table()


def update_contracts():
    full_roster = pandas.read_csv("Rosters/roster_table.csv")
    contracts = pandas.read_csv("Rosters/contracts.csv")
    full_roster['contract'] = full_roster['contract'] - 1
    full_roster.loc[full_roster['contract'] < 0, 'contract'] = 0
    list_fa = full_roster[full_roster['contract'] == 0]
    list_fa = list_fa['player'].tolist()
    full_roster = full_roster[full_roster['contract'] > 0]
    full_roster.to_csv("Rosters/roster_table.csv", index=False)

    contracts = contracts[~contracts['Player'].isin(list_fa)]
    contracts.to_csv("Rosters/contracts.csv", index=False)
    config.SALARY_CAP = config.SALARY_CAP*1.05
    create_full_table()


def list_free_agents():
    players_df = pandas.read_csv("Players/all_players_ratings.csv")
    rosters_df = pandas.read_csv("Rosters/roster_table.csv")

    list_players_in_team = rosters_df.player
    free_agents = players_df[~players_df['player_id'].isin(list_players_in_team)]
    return free_agents


def team_free_agents_eval(team):
    free_agents = list_free_agents()
    players_eval = pandas.read_csv("Teams/team_players_evaluation.csv")
    team_eval = players_eval[players_eval['Team'] == team]
    free_agents_team_eval = team_eval[team_eval['Player'].isin(free_agents.name)]
    return free_agents_team_eval


def _character_filter(team, players_id):
    """Fonction qui retire d'une liste d'agents libres ceux dont le caractère (connu de cette équipe) dépasse le seuil de refus de son GM."""
    try:
        from Game import conduct
        from Game.core import load_save
        view = conduct.CharacterView(load_save()["year"], [team])
    except Exception:  # noqa: BLE001 - sans partie en cours (tests, génération initiale) : aucun filtre
        return lambda df: df
    ids = players_id.drop_duplicates("name").set_index("name")["player_id"]

    def keep(df):
        if df.empty:
            return df
        ok = df[[view.penalty(team, ids.get(n)) < conduct.RESIGN_REFUSAL for n in df["Player"]]]
        return ok if not ok.empty else df
    return keep


def fill_roster(team):
    roster_minimum = _roster_minimum()
    full_roster = full_table()
    players_df = pandas.read_csv("Teams/team_players_evaluation.csv")
    players_id = pandas.read_csv("Players/all_players_ratings.csv")
    players_df = players_df[players_df['Team'] == team]
    teams = pandas.read_csv("Teams/team_info.csv", sep=";")
    teams['index'] = teams.index
    team_roster = full_roster[full_roster['Team'] == team]
    char = _character_filter(team, players_id)

    for pos in roster_minimum.position:
        minimum_value = roster_minimum.loc[roster_minimum['position'] == pos, 'minimum'].values[0]
        team_position = team_roster[team_roster['position'] == pos]
        if minimum_value > team_position.shape[0]:
            new_team_number = team_position.shape[0]
            while new_team_number < minimum_value:
                fas = team_free_agents_eval(team)
                fas_position = fas[fas['Position'] == pos]
                fas_position = char(fas_position)                   # les joueurs à problèmes connus sont écartés (selon le GM), sauf s'il n'y a pas d'autre choix
                fas_position = fas_position.sort_values('Final Grade', ascending=False)
                if fas_position.empty:                              # aucun agent libre évalué à ce poste : repli sur la note réelle des agents libres, à défaut on laisse l'effectif court
                    raw = list_free_agents()
                    raw = raw[raw['position'] == pos].sort_values('grade', ascending=False)
                    if raw.empty:
                        print(f"fill_roster: no free agent at {pos} for {team}, roster left short")
                        break
                    fas_position = pandas.DataFrame({'Player': raw['name'], 'Final Grade': raw['grade']})
                top_fa = fas_position.head(1)['Player'].values[0]

                free = list_free_agents()                              # deux joueurs peuvent porter le même nom : on prend l'agent libre de ce poste, jamais un homonyme déjà sous contrat
                same = free[(free['name'] == top_fa) & (free['position'] == pos)]
                if same.empty:
                    same = free[free['name'] == top_fa]
                if same.empty:
                    print(f"fill_roster: {top_fa} is no longer free ({pos}, {team}), roster left short")
                    break
                player_id = same['player_id'].iloc[0]
                team_index = teams.loc[teams['Team'] == team].index.values[0]

                roster_table = pandas.read_csv("Rosters/roster_table.csv")
                roster_table.loc[len(roster_table)] = [team_index, player_id, 1]
                roster_table.to_csv("Rosters/roster_table.csv", index=False)


                contracts_table = pandas.read_csv("Rosters/contracts.csv")
                contracts_table.loc[len(contracts_table)] = [team_index, player_id, 1000000]
                contracts_table.to_csv("Rosters/contracts.csv", index=False)

                create_full_table()

                full_roster = full_table()
                team_roster = full_roster[full_roster['Team'] == team]
                team_position = team_roster[team_roster['position'] == pos]
                if team_position.shape[0] <= new_team_number:                # la signature n'a pas fait monter l'effectif du poste : on s'arrête plutôt que de boucler
                    print(f"fill_roster: signing did not fill {pos} for {team}, roster left short")
                    break
                new_team_number = team_position.shape[0]
    return


def _special_teams_keep(team, players_df):
    """{nom: points de conservation} des joueurs que le coach aligne aux équipes spéciales (voir FootballEngine/special_teams.keep_bonus) ; vide si l'effectif ne se charge pas."""
    try:
        from FootballEngine import roster as R
        from FootballEngine import special_teams as ST
        by_id = players_df.set_index("player_id")["name"]
        return {by_id[pid]: ST.keep_bonus(e["phases"]) for pid, e in ST.profile(R.load_team(team, frame=_HELD["frame"], alone=True), ST.load_depth().get(team, {})).items() if pid in by_id.index}
    except Exception:  # noqa: BLE001
        return {}


def roster_cuts(n_players, team, exclude=()):
    """Ramène l'équipe à n_players. `exclude` : joueurs qui ne comptent pas et ne sont jamais coupés (liste des blessés, équipe d'entraînement)."""
    full_roster = full_table()
    team_roster = full_roster[(full_roster['Team'] == team) & ~full_roster['player'].isin(exclude)]
    roster_minimum = _roster_minimum()
    players_eval = pandas.read_csv("Teams/team_players_evaluation.csv")
    players_df = pandas.read_csv("Players/all_players_ratings.csv")
    team_players_eval = players_eval[players_eval['Team'] == team]
    list_cuts = []

    # --- Étape 1 : coupes par position max_active
    for pos in roster_minimum.position:
        max_active_value = roster_minimum.loc[roster_minimum['position'] == pos, 'maximum_active'].values[0]
        team_position = team_roster[team_roster['position'] == pos]

        team_position_eval = team_players_eval[team_players_eval['Position'] == pos]
        team_position_eval = team_position_eval[team_position_eval['Player'].isin(team_position['name'])]
        team_position_eval = team_position_eval.sort_values('Grade')

        nb_players_to_cut = team_position.shape[0] - max_active_value
        if nb_players_to_cut > 0:
            players_to_cut = team_position_eval.head(nb_players_to_cut)
            list_cuts += list(players_to_cut.Player)

    # --- Retire ces joueurs
    players_to_remove = team_roster.loc[team_roster['name'].isin(list_cuts), 'player']          # par identifiant : un homonyme d'une autre équipe ne part pas
    roster_table = pandas.read_csv("Rosters/roster_table.csv")
    contracts = pandas.read_csv("Rosters/contracts.csv")
    roster_table = roster_table[~roster_table['player'].isin(players_to_remove)]
    contracts = contracts[~contracts['Player'].isin(players_to_remove)]
    roster_table.to_csv("Rosters/roster_table.csv", index=False)
    contracts.to_csv("Rosters/contracts.csv", index=False)
    create_full_table()

    # --- Étape 2 : coupes supplémentaires pour atteindre n_players
    full_roster = full_table()
    team_roster = full_roster[(full_roster['Team'] == team) & ~full_roster['player'].isin(exclude)]
    team_players_eval = players_eval[players_eval['Team'] == team]
    team_players_eval = team_players_eval[team_players_eval['Player'].isin(team_roster.name)]

    potential_cuts = pandas.DataFrame(columns=["Player", "Position", "Grade", "Potential Grade", "Final Grade", "Team"])
    for pos in roster_minimum.position:
        min_active_value = roster_minimum.loc[roster_minimum['position'] == pos, 'minimum'].values[0]
        team_position = team_roster[team_roster['position'] == pos]
        team_position_eval = team_players_eval[team_players_eval['Position'] == pos]
        team_position_eval = team_position_eval[team_position_eval['Player'].isin(team_position['name'])]
        team_position_eval = team_position_eval.sort_values('Grade')
        n = team_position_eval.shape[0] - min_active_value
        if n > 0:
            tmp_position_df = team_position_eval.head(n)
            potential_cuts = pandas.concat([potential_cuts, tmp_position_df])

    potential_cuts["Keep"] = potential_cuts["Grade"].astype(float) + potential_cuts["Player"].map(_special_teams_keep(team, players_df)).fillna(0.0)
    potential_cuts = potential_cuts.sort_values('Keep')          # un joueur qui sert aux équipes spéciales se garde un peu plus volontiers
    list_cuts = potential_cuts.head(team_roster.shape[0] - n_players)
    list_cuts = list(list_cuts.Player)
    players_to_remove = team_roster.loc[team_roster['name'].isin(list_cuts), 'player']          # par identifiant : un homonyme d'une autre équipe ne part pas

    roster_table = pandas.read_csv("Rosters/roster_table.csv")
    contracts = pandas.read_csv("Rosters/contracts.csv")
    roster_table = roster_table[~roster_table['player'].isin(players_to_remove)]
    contracts = contracts[~contracts['Player'].isin(players_to_remove)]
    roster_table.to_csv("Rosters/roster_table.csv", index=False)
    contracts.to_csv("Rosters/contracts.csv", index=False)
    create_full_table()


def initiate_draft_capital():
    teams = pandas.read_csv("Teams/team_info.csv", sep=";")["Team"]

    years = range(2025, 2028)
    rounds = range(1, 8)

    # Produit cartésien via MultiIndex
    df = (
        pandas.MultiIndex.from_product([teams, rounds, years], names=["Team", "Round", "Year"])
        .to_frame(index=False)
    )
    picks_value = pandas.read_csv("Draft/picks_value.csv")
    df["Owner"] = df["Team"]
    df['Pick'] = 1000 * df['Round']
    df = df.merge(picks_value, how='left', left_on='Pick', right_on='Pick')
    df= df.drop(columns=['Unnamed: 0'])
    df.to_csv("Rosters/draft_capital.csv", index=False)

    return df  # utile si tu veux voir le résultat


def calculate_offer(player, team, need="No Need", salary_cap=config.SALARY_CAP):
    players_eval = pandas.read_csv("Teams/team_players_evaluation.csv")
    
    team_info = pandas.read_csv("Teams/team_info.csv", sep=";")
    team_info['index'] = team_info.index
    n_missing = get_number_of_needed_players(team)
    # --- REMAINING CAP ---
    if os.path.exists("Rosters/contracts.csv"):
        contracts = pandas.read_csv("Rosters/contracts.csv")
        contracts = contracts.merge(team_info, left_on=['Team'], right_on=['index'])
        contracts = contracts.groupby(['Team_x', 'Team_y']).sum().reset_index()
        if contracts[contracts['Team_y'] == team].shape[0] > 0:
            remaining_cap = salary_cap - contracts.loc[contracts['Team_y'] == team, 'Offer'].values[0]
            remaining_cap = remaining_cap - n_missing * 1_000_000
        else:
            remaining_cap = salary_cap - 53_000_000
    else:
        remaining_cap = salary_cap - 53_000_000
    # --- PLAYER INFO ---
    team_eval = players_eval[ (players_eval['Team'] == team)]
    player_eval = players_eval[(players_eval['Player'] == player) & (players_eval['Team'] == team)]
    max_grade = team_eval['Final Grade'].max()
    mean_grade = team_eval['Final Grade'].mean()
    max_remaining_cap = remaining_cap * 0.75

    grade = player_eval['Final Grade'].values[0]
    # --- CALCUL EXPONENTIEL CALIBRÉ ---
    min_salary = 1_000_000

    # Normaliser la note entre 0 et 1
    # 0 pour le joueur moyen, 1 pour le meilleur joueur
    grade_ratio = (grade - mean_grade) / (max_grade - mean_grade)
    # S'assurer que grade_ratio est entre 0 et 1
    grade_ratio = max(0, min(1, grade_ratio))

    # Calcul exponentiel du salaire
    # Joueur moyen (grade_ratio = 0) → 1% du cap
    # Meilleur joueur (grade_ratio = 1) → 12% du cap
    base_percentage = 0.01  # 1% pour joueur moyen
    max_percentage = 0.10   # 12% pour meilleur joueur

    # Fonction exponentielle pour créer une courbe
    # Plus la note est élevée, plus l'augmentation est forte
    salary_percentage = base_percentage + (max_percentage - base_percentage) * (grade_ratio ** 2)

    calculated_salary = salary_cap * salary_percentage
    # --- MULTIPLICATEURS ---
    position_multiplier = {
        "QB": 2.0,
        "WR": 1.3,
        "RB": 0.9,
        "TE": 1.0,
        "OL": 1.1,
        "DE": 1.4,
        "DT": 1.3,
        "LB": 1.2,
        "CB": 1.3,
        "S": 1.1,
        "K": 0.7,
        "P": 0.6
    }

    need_multiplier = {
        "Filled": 0.5,
        "No Need": 1,
        "Need": 1.05,
        "Heavy Need": 1.1,
        "No Room": 0.2
    }
    position = player_eval['Position'].values[0]
    multiplier = position_multiplier.get(position, 1.0)
    multiplier_need = need_multiplier.get(need, 1.0)
    
    offer = calculated_salary * multiplier * multiplier_need
    offer = min(offer, max_remaining_cap)
    if offer < min_salary:
        offer = min_salary
    return int(offer)


def apply_offers_to_all_players():
    teams = pandas.read_csv("Teams/team_info.csv", sep=";")["Team"]
    teams_rosters = pandas.read_csv("Rosters/full_roster.csv")

    offers_list = []

    for team in teams:
        print(f"Applying offers for team: {team}")
        team_players = teams_rosters[teams_rosters['Team'] == team]
        for _, row in team_players.iterrows():
            
            player = row['name']
            offer = calculate_offer(player, team)
            offers_list.append({
                "Team": row['index_x'],
                "Player": row['player_id'],
                "Offer": offer
            })

            offers_df = pandas.DataFrame(offers_list)
            offers_df.to_csv("Rosters/contracts.csv", index=False)

def get_number_of_needed_players(team):
    if os.path.exists("Rosters/contracts.csv"):
        contracts = pandas.read_csv("Rosters/contracts.csv")
        team_info = pandas.read_csv("Teams/team_info.csv", sep=";")
        team_info['index'] = team_info.index
        contracts = contracts.merge(team_info, left_on=['Team'], right_on=['index'])
        team_contracts = contracts[contracts['Team_y'] == team]
        n = team_contracts.shape[0]
        if n > 53:
            n = 53

    else:
        n = 0
    return 53 - n


            

