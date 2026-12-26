import pandas as pd
from Players.add_fullbacks import roster_minimum as _roster_minimum      # ce fichier lu avec la ligne FB, même s'il date d'avant le poste
import numpy as np
import time
import random
from Teams import team_needs_generate


def main():
    start_time = time.time()
    print("🏈 Initializing NFL draft...\n")

    # --- Chargement initial des fichiers (évite de recharger dans la boucle)
    draftboards = pd.read_csv("Teams/team_players_evaluation.csv")
    best_players = pd.read_csv("Players/all_players_espn.csv").sort_values("grade", ascending=False)
    order_draft = pd.read_csv("Draft/draft_order.csv")
    minmax = _roster_minimum()
    team_info = pd.read_csv("Teams/team_info.csv", sep=";")
    all_ratings = pd.read_csv("Players/all_players_ratings.csv")

    n_pick = order_draft.shape[0]
    draft_recap = pd.DataFrame(columns=['Teams', 'Round', 'Pick', 'Player', 'Position'])
    trade_log = pd.DataFrame(columns=['Round', 'Pick', 'Traded Down', 'Traded Up', 'Compensation'])

    print(f"📋 {n_pick} choice to make.\n")

    # --- Boucle principale
    for i in range(n_pick):
        team_name = order_draft.loc[i, 'Teams']
        round_num = order_draft.loc[i, 'Round']
        pick_num = i + 1

        print(f"➡️  Pick {pick_num} ({team_name}, Round {round_num})")

        # Lecture des besoins & roster actuels de l’équipe
        needs = pd.read_csv("Teams/team_needs.csv")
        needs = needs[needs['Team'] == team_name]

        full_players = pd.read_csv("Rosters/full_roster.csv")

        # Draftboard spécifique à l’équipe
        db = draftboards[draftboards['Team'] == team_name].copy()
        db = db.sort_values("Final Grade", ascending=False)

        # Ajustements selon besoins de roster
        for pos in ['QB', 'RB', 'FB', 'WR', 'TE', 'OL', 'DL', 'LB', 'CB', 'S', 'K', 'P']:
            if needs.iloc[0][pos] == 'No Room':
                db = db[db['Position'] != pos]
                continue

            roster_pos = full_players[(full_players['Team'] == team_name) & (full_players['position'] == pos)]
            min_vals = minmax[minmax['position'] == pos].iloc[0]

            if roster_pos.shape[0] >= min_vals.minimum:
                db.loc[db['Position'] == pos, 'Final Grade'] -= 3
            elif min_vals.for_ratings <= roster_pos.shape[0] < min_vals.minimum:
                db.loc[db['Position'] == pos, 'Final Grade'] -= 1.5

        # Pénalisation pour K/P avant le round 20
        if round_num < 20:
            db.loc[db['Position'].isin(["K", "P"]), 'Final Grade'] -= 10

        db = db.sort_values("Final Grade", ascending=False)

        # Sélection du meilleur joueur disponible
        top_db = db.iloc[0]
        player_name = top_db['Player']
        position = top_db['Position']

        print(f"   🧩 Selected : {player_name} ({position})")

                # Suppression du joueur drafté des bases
            # Suppression du joueur drafté des bases
        draftboards = draftboards[draftboards['Player'] != player_name]
        best_players = best_players[best_players['name'] != player_name]

        # Récupération du player_id existant
        player_id = all_ratings.loc[all_ratings['name'] == player_name, 'player_id'].iloc[0]
        team_index = team_info[team_info['Team'] == team_name].index.values[0]

        # Mise à jour du roster_table
        roster_table = pd.read_csv("Rosters/roster_table.csv")
        new_entry = pd.DataFrame([[team_index, player_id, np.random.randint(1, 6)]],
                                columns=['team', 'player', 'contract'])
        roster_table = pd.concat([roster_table, new_entry], ignore_index=True)

        # Nettoyage et sauvegarde
        if 'Unnamed: 0' in roster_table.columns:
            roster_table = roster_table.drop(columns=['Unnamed: 0'])
        roster_table.to_csv("Rosters/roster_table.csv", index=False)

        # Recalcul des besoins
        team_needs_generate.main(initial_draft=True)

        # Sauvegarde du pick
        draft_recap.loc[len(draft_recap)] = [team_name, round_num, pick_num, player_name, position]

        if (i + 1) % 10 == 0:
            print(f"   ✅ {i+1}/{n_pick} picks made ({round((i+1)/n_pick*100, 1)}%)")

    # --- Post-traitement
    print("\n🧾 Draft results compilation...")

    prospects = pd.read_csv("Players/all_players_espn.csv")
    draft_recap = draft_recap.merge(prospects, how="left", left_on="Player", right_on="name").drop(columns=['name'])

    draft_recap.to_csv("Draft/draft_recap.csv", index=False)
    trade_log.to_csv("Draft/trade_log.csv", index=False)

    print(f"\n🏁 Draft ended in {round(time.time() - start_time, 2)} secondes.")
    print("📊 Results saved: Draft/draft_recap.csv and Draft/trade_log.csv\n")


if __name__ == "__main__":
    main()
