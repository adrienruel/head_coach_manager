import MatchEngine.match_engine as match_engine
import pandas
import ast
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Tuple


# ========================================
# FONCTION HELPER POUR PARALLÉLISATION
# ========================================

def _simulate_single_game(home: str, away: str, year: str, game_id: str, is_playoff: bool = False) -> Tuple[str, str, int, int]:
    """
    Simule un seul match et retourne le résultat
    Fonction helper pour la parallélisation
    """
    try:
        match_engine.main(home, away, year, game_id, is_playoff=is_playoff)
        play_log = pandas.read_csv(f'Games/{year}/GameLogs/{game_id}_play_log.csv')
        game_result = play_log.loc[play_log.shape[0]-1]
        home_score = ast.literal_eval(game_result.score)[home]
        away_score = ast.literal_eval(game_result.score)[away]
        return (home, away, home_score, away_score)
    except Exception as e:
        # Ne jamais transformer un match raté en 0-0 : en saison ce serait un nul fantôme, en playoffs une victoire du visiteur.
        raise RuntimeError(f"Simulation impossible : {home} vs {away} (GameId: {game_id}) : {type(e).__name__}: {e}") from e


# ========================================
# SAISON RÉGULIÈRE
# ========================================

def play_season(year, parallel=True, max_workers=None):
    """
    Simule une saison complète
    
    Args:
        year: Année de la saison
        parallel: True pour paralléliser, False pour séquentiel
        max_workers: Nombre de workers (None = auto)
    """
    games = pandas.read_csv(f"Games/{year}/schedule.csv")
    games = games.sort_values(by=['Week', 'GameId']).reset_index(drop=True)
    output_df = pandas.DataFrame(columns=['Home', 'Away', 'Home_Score', 'Away_Score'])
    
    if not parallel:
        # Version séquentielle (ancienne méthode)
        for index, row in games.iterrows():
            match_engine.main(row['Home'], row['Away'], year, row['GameId'])
            play_log = pandas.read_csv('MatchEngine/play_log.csv')
            game_result = play_log.loc[play_log.shape[0]-1]
            game_result = [row['Home'], row['Away'], 
                          ast.literal_eval(game_result.score)[row['Home']], 
                          ast.literal_eval(game_result.score)[row['Away']]]
            output_df.loc[output_df.shape[0]] = game_result
            output_df.to_csv(f"Games/{year}/season_results.csv", index=False)
    else:
        # Version parallélisée par semaine
        weeks = sorted(games['Week'].unique())
        print(f"🏈 Saison {year} - {len(weeks)} semaines - Parallélisation activée")
        
        for week in weeks:
            week_games = games[games['Week'] == week]
            print(f"\n📆 Semaine {week} - {len(week_games)} matchs")
            
            # Simulation parallèle des matchs de la semaine
            with ProcessPoolExecutor(max_workers=max_workers) as executor:
                futures = {
                    executor.submit(
                        _simulate_single_game,
                        row['Home'],
                        row['Away'],
                        year,
                        row['GameId']
                    ): idx
                    for idx, row in week_games.iterrows()
                }
                
                # Récupération des résultats
                week_results = {}
                for future in as_completed(futures):
                    idx = futures[future]
                    result = future.result()
                    week_results[idx] = result
                    print(f"  ✅ {result[0]} {result[2]} - {result[3]} {result[1]}")
            
            # Ajout des résultats dans l'ordre original
            for idx in sorted(week_results.keys()):
                result = week_results[idx]
                output_df.loc[output_df.shape[0]] = list(result)
            
            # Sauvegarde après chaque semaine
            output_df.to_csv(f"Games/{year}/season_results.csv", index=False)
            print(f"  💾 Semaine {week} sauvegardée")
    
    print(f"\n✅ Saison {year} terminée")
    return output_df


# ========================================
# STANDINGS
# ========================================

def compute_standings(year):
    results = pandas.read_csv(f"Games/{year}/season_results.csv")
    standings = pandas.DataFrame(columns=['Team', 'Wins', 'Losses', 'Ties'])
    
    for team in set(results['Home']).union(set(results['Away'])):
        team_games = results[(results['Home'] == team) | (results['Away'] == team)]
        wins = 0
        losses = 0
        ties = 0

        ties_df = team_games[team_games['Home_Score'] == team_games['Away_Score']]
        ties = ties_df.shape[0]

        wins_df = team_games[((team_games['Home'] == team) & (team_games['Home_Score'] > team_games['Away_Score'])) |
                             ((team_games['Away'] == team) & (team_games['Away_Score'] > team_games['Home_Score']))]
        wins = wins_df.shape[0]

        losses = team_games.shape[0] - wins - ties
        standings.loc[standings.shape[0]] = [team, wins, losses, ties]
        standings.to_csv(f"Games/{year}/season_standings.csv", index=False)
        print("Team:", team, "Wins:", wins, "Losses:", losses, "Ties:", ties)


def compute_playoffs_seeding(year):
    standings = pandas.read_csv(f"Games/{year}/season_standings.csv")
    standings = standings.sort_values(by=['Wins', 'Ties'], ascending=False).reset_index(drop=True)
    team_info = pandas.read_csv("Teams/team_info.csv", sep=";")
    standings = standings.merge(team_info[['Team', 'Division', 'Conference']], left_on='Team', right_on='Team')
    
    divisions_winners = []
    for division in team_info['Division'].unique():
        division_teams = standings[standings['Division'] == division]
        division_winner = division_teams.iloc[0]
        divisions_winners.append(division_winner)
    
    afc_teams = standings[standings['Conference'] == 'AFC']
    nfc_teams = standings[standings['Conference'] == 'NFC']
    afc_teams = afc_teams.sort_values(by=['Wins', 'Ties'], ascending=False).reset_index(drop=True)
    nfc_teams = nfc_teams.sort_values(by=['Wins', 'Ties'], ascending=False).reset_index(drop=True)

    afc_teams_div_winners = afc_teams[afc_teams['Team'].isin([team['Team'] for team in divisions_winners if team['Conference'] == 'AFC'])]
    afc_teams_div_winners['Seed'] = [1, 2, 3, 4]
    nfc_teams_div_winners = nfc_teams[nfc_teams['Team'].isin([team['Team'] for team in divisions_winners if team['Conference'] == 'NFC'])]
    nfc_teams_div_winners['Seed'] = [1, 2, 3, 4]

    afc_wildcards = afc_teams[~afc_teams['Team'].isin(afc_teams_div_winners['Team'])]
    afc_wildcards = afc_wildcards.sort_values(by=['Wins', 'Ties'], ascending=False).reset_index(drop=True)
    afc_wildcards = afc_wildcards.head(3)
    afc_wildcards['Seed'] = [5, 6, 7]
    
    nfc_wildcards = nfc_teams[~nfc_teams['Team'].isin(nfc_teams_div_winners['Team'])]
    nfc_wildcards = nfc_wildcards.sort_values(by=['Wins', 'Ties'], ascending=False).reset_index(drop=True)
    nfc_wildcards = nfc_wildcards.head(3)
    nfc_wildcards['Seed'] = [5, 6, 7]
    
    standings = pandas.concat([afc_teams_div_winners, nfc_teams_div_winners, afc_wildcards, nfc_wildcards], ignore_index=True)
    standings.to_csv(f"Games/{year}/playoffs_seeding.csv", index=False)


# ========================================
# PLAYOFFS
# ========================================

def play_wildcard_round(year, parallel=True, max_workers=None):
    """
    Simule le Wild Card round
    
    Args:
        year: Année de la saison
        parallel: True pour paralléliser
        max_workers: Nombre de workers
    """
    seeding = pandas.read_csv(f"Games/{year}/playoffs_seeding.csv")
    afc_teams = seeding[seeding['Conference'] == 'AFC'].sort_values(by='Seed').reset_index(drop=True)
    nfc_teams = seeding[seeding['Conference'] == 'NFC'].sort_values(by='Seed').reset_index(drop=True)

    wildcard_matches = [
        (afc_teams.iloc[3]['Team'], afc_teams.iloc[4]['Team']),  # AFC 4 vs 5
        (afc_teams.iloc[2]['Team'], afc_teams.iloc[5]['Team']),  # AFC 3 vs 6
        (afc_teams.iloc[1]['Team'], afc_teams.iloc[6]['Team']),  # AFC 2 vs 7
        (nfc_teams.iloc[3]['Team'], nfc_teams.iloc[4]['Team']),  # NFC 4 vs 5
        (nfc_teams.iloc[2]['Team'], nfc_teams.iloc[5]['Team']),  # NFC 3 vs 6
        (nfc_teams.iloc[1]['Team'], nfc_teams.iloc[6]['Team']),  # NFC 2 vs 7
    ]

    results = pandas.DataFrame(columns=['Home', 'Away', 'Home_Score', 'Away_Score'])
    
    if not parallel:
        # Version séquentielle
        i = 1
        for home, away in wildcard_matches:
            match_engine.main(home, away, year, game_id=f"WC_{i}", is_playoff=True)
            play_log = pandas.read_csv('MatchEngine/play_log.csv')
            game_result = play_log.loc[play_log.shape[0]-1]
            game_result = [home, away, ast.literal_eval(game_result.score)[home], ast.literal_eval(game_result.score)[away]]
            results.loc[results.shape[0]] = game_result
            i = i + 1
    else:
        # Version parallélisée
        print(f"\n🏈 Wild Card Round - {len(wildcard_matches)} matchs")
        
        with ProcessPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(
                    _simulate_single_game,
                    home,
                    away,
                    year,
                    f"WC_{i+1}",
                    True
                ): (i, home, away)
                for i, (home, away) in enumerate(wildcard_matches)
            }
            
            # Récupération des résultats dans l'ordre
            match_results = {}
            for future in as_completed(futures):
                idx, home, away = futures[future]
                result = future.result()
                match_results[idx] = result
                winner = result[0] if result[2] > result[3] else result[1]
                print(f"  ✅ {result[0]} {result[2]} - {result[3]} {result[1]} → Winner: {winner}")
            
            # IMPORTANT: Ajout dans l'ORDRE ORIGINAL des matchs
            for idx in sorted(match_results.keys()):
                results.loc[len(results)] = list(match_results[idx])
    
    results.to_csv(f"Games/{year}/wildcard_round_results.csv", index=False)
    print("\n📋 Wild Card Results (in order):")
    print(results)
    return results


def play_divisional_round(year, parallel=True, max_workers=None):
    """Simule le Divisional Round"""
    seeding = pandas.read_csv(f"Games/{year}/playoffs_seeding.csv")
    afc_teams = seeding[seeding['Conference'] == 'AFC'].sort_values(by='Seed').reset_index(drop=True)
    nfc_teams = seeding[seeding['Conference'] == 'NFC'].sort_values(by='Seed').reset_index(drop=True)

    wildcard_results = pandas.read_csv(f"Games/{year}/wildcard_round_results.csv")
    
    print(f"\n📋 Analyzing Wild Card Results:")
    
    afc_winners = []
    nfc_winners = []
    for _, row in wildcard_results.iterrows():
        winner = row['Home'] if row['Home_Score'] > row['Away_Score'] else row['Away']
        loser = row['Away'] if row['Home_Score'] > row['Away_Score'] else row['Home']
        print(f"  {row['Home']} {row['Home_Score']} - {row['Away_Score']} {row['Away']} → Winner: {winner}")
        
        if winner in afc_teams['Team'].values:
            afc_winners.append(winner)
        else:
            nfc_winners.append(winner)
    
    print(f"\n✅ AFC Winners: {afc_winners}")
    print(f"✅ NFC Winners: {nfc_winners}")

    def get_remaining_seeds(teams_df, winners):
        """
        Retourne les équipes qualifiées pour la divisional round.
        SEULEMENT la seed #1 a le bye. Seeds 2-7 jouent le Wild Card.
        Divisional Round = seed #1 (bye) + 3 winners du Wild Card = 4 équipes
        """
        # SEULEMENT la seed #1 a le bye
        top_seed = [teams_df['Team'].iloc[0]]
        
        # Les 3 winners du Wild Card (qui peuvent inclure la seed #2 si elle a gagné)
        wildcard_winners = winners  # On prend tous les winners
        
        # Combiner : top seed + wildcard winners = 4 équipes
        remaining = top_seed + wildcard_winners
        
        # Trier par Seed
        remaining.sort(key=lambda x: teams_df[teams_df['Team'] == x]['Seed'].values[0])
        
        print(f"    Top Seed #1 (bye): {top_seed}")
        print(f"    Wild Card Winners: {wildcard_winners}")
        print(f"    All Remaining (4 teams): {remaining}")
        
        return remaining

    afc_remaining = get_remaining_seeds(afc_teams, afc_winners)
    nfc_remaining = get_remaining_seeds(nfc_teams, nfc_winners)
    
    print(f"\n🏈 AFC Divisional Teams: {afc_remaining}")
    print(f"🏈 NFC Divisional Teams: {nfc_remaining}")

    def create_matchups(remaining):
        return [
            (remaining[0], remaining[-1]),  # Best seed vs worst seed
            (remaining[1], remaining[-2])   # 2nd seed vs 2nd worst seed
        ]

    afc_divisional_matches = create_matchups(afc_remaining)
    nfc_divisional_matches = create_matchups(nfc_remaining)
    all_matches = afc_divisional_matches + nfc_divisional_matches
    
    print(f"\n🎮 Divisional Round Matchups:")
    for home, away in all_matches:
        print(f"  {home} vs {away}")

    results = pandas.DataFrame(columns=['Home', 'Away', 'Home_Score', 'Away_Score'])
    
    if not parallel:
        # Version séquentielle
        i = 1
        for home, away in all_matches:
            match_engine.main(home, away, year, game_id=f"DR_{i}", is_playoff=True)
            play_log = pandas.read_csv('MatchEngine/play_log.csv')
            game_result = play_log.loc[play_log.shape[0]-1]
            results.loc[len(results)] = [home, away, ast.literal_eval(game_result.score)[home], ast.literal_eval(game_result.score)[away]]
            i = i + 1
    else:
        # Version parallélisée
        print(f"\n🏈 Divisional Round - {len(all_matches)} matchs")
        
        with ProcessPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(
                    _simulate_single_game,
                    home,
                    away,
                    year,
                    f"DR_{i+1}",
                    True
                ): (i, home, away)
                for i, (home, away) in enumerate(all_matches)
            }
            
            match_results = {}
            for future in as_completed(futures):
                idx, home, away = futures[future]
                result = future.result()
                match_results[idx] = result
                winner = result[0] if result[2] > result[3] else result[1]
                print(f"  ✅ {result[0]} {result[2]} - {result[3]} {result[1]} → Winner: {winner}")
            
            # IMPORTANT: Ajout dans l'ORDRE ORIGINAL des matchs
            for idx in sorted(match_results.keys()):
                results.loc[len(results)] = list(match_results[idx])
    
    print("\n📋 Divisional Round Results (in order):")
    print(results)
    results.to_csv(f"Games/{year}/divisional_round_results.csv", index=False)
    return results


def play_conference_championships(year):
    """Simule les Championship Games (séquentiel - seulement 2 matchs)"""
    divisional_round_results = pandas.read_csv(f"Games/{year}/divisional_round_results.csv")
    seeding = pandas.read_csv(f"Games/{year}/playoffs_seeding.csv")
    
    results = pandas.DataFrame(columns=['Home', 'Away', 'Home_Score', 'Away_Score'])
    
    print(f"\n🏈 Conference Championships - 2 matchs")
    
    for conf in ['AFC', 'NFC']:
        conf_seeds = seeding[seeding['Conference'] == conf].sort_values(by='Seed').reset_index(drop=True)
        conf_games = divisional_round_results[
            divisional_round_results['Home'].isin(conf_seeds['Team'].values) |
            divisional_round_results['Away'].isin(conf_seeds['Team'].values)
        ]
        winners = []
        for _, row in conf_games.iterrows():
            winner = row['Home'] if row['Home_Score'] > row['Away_Score'] else row['Away']
            winners.append(winner)
        
        winners.sort(key=lambda x: conf_seeds[conf_seeds['Team'] == x]['Seed'].values[0])
        
        home_team = winners[0]
        away_team = winners[1]
        
        match_engine.main(home_team, away_team, year, game_id=f"CCG_{conf}", is_playoff=True)
        play_log = pandas.read_csv('MatchEngine/play_log.csv')
        game_result = play_log.loc[play_log.shape[0]-1]
        results.loc[len(results)] = [home_team, away_team, ast.literal_eval(game_result.score)[home_team], ast.literal_eval(game_result.score)[away_team]]
        print(f"  ✅ {home_team} vs {away_team}")
    
    results.to_csv(f"Games/{year}/conference_round_results.csv", index=False)
    print(results)
    return results


def play_super_bowl(year):
    """Simule le Super Bowl"""
    conference_results = pandas.read_csv(f"Games/{year}/conference_round_results.csv")
    afc_row = conference_results.iloc[0]
    nfc_row = conference_results.iloc[1]
    afc_winner = afc_row['Home'] if afc_row['Home_Score'] > afc_row['Away_Score'] else afc_row['Away']
    nfc_winner = nfc_row['Home'] if nfc_row['Home_Score'] > nfc_row['Away_Score'] else nfc_row['Away']
    
    if int(year) % 2 == 0:
        home_team = nfc_winner
        away_team = afc_winner
    else:
        home_team = afc_winner
        away_team = nfc_winner
    
    print(f"\n🏆 SUPER BOWL {year}")
    print(f"  {home_team} vs {away_team}")
    
    match_engine.main(home_team, away_team, year, game_id="SB", is_playoff=True)
    play_log = pandas.read_csv('MatchEngine/play_log.csv')
    game_result = play_log.loc[play_log.shape[0]-1]
    results = pandas.DataFrame(columns=['Home', 'Away', 'Home_Score', 'Away_Score'])
    results.loc[0] = [home_team, away_team, ast.literal_eval(game_result.score)[home_team], ast.literal_eval(game_result.score)[away_team]]
    print(results)
    results.to_csv(f"Games/{year}/super_bowl_result.csv", index=False)
    return results


# ========================================
# FONCTION COMPLÈTE POUR TOUTE LA SAISON
# ========================================

def run_full_season(year, parallel=True, max_workers=None):
    """
    Lance une saison complète avec playoffs
    
    Args:
        year: Année de la saison
        parallel: Activer la parallélisation
        max_workers: Nombre de workers (None = auto)
    """
    print(f"\n{'='*60}")
    print(f"🏈 SAISON NFL {year}")
    print(f"{'='*60}\n")
    
    # Saison régulière
    print("📅 SAISON RÉGULIÈRE")
    play_season(year, parallel=parallel, max_workers=max_workers)
    
    # Classement
    print("\n📊 CALCUL DU CLASSEMENT")
    compute_standings(year)
    
    # Seeding playoffs
    print("\n🎯 SEEDING PLAYOFFS")
    compute_playoffs_seeding(year)
    
    # Playoffs
    print(f"\n{'='*60}")
    print("🏆 PLAYOFFS")
    print(f"{'='*60}")
    
    play_wildcard_round(year, parallel=parallel, max_workers=max_workers)
    play_divisional_round(year, parallel=parallel, max_workers=max_workers)
    play_conference_championships(year)
    play_super_bowl(year)
    
    print(f"\n{'='*60}")
    print(f"✅ SAISON {year} TERMINÉE")
    print(f"{'='*60}\n")


# ========================================
# EXEMPLES D'UTILISATION
# ========================================

if __name__ == "__main__":
    # Option 1 : Saison complète avec parallélisation (recommandé)
    run_full_season("2024", parallel=True)
    
    # Option 2 : Saison complète séquentielle (pour debug)
    # run_full_season("2024", parallel=False)
    
    # Option 3 : Uniquement la saison régulière
    # play_season("2024", parallel=True)
    
    # Option 4 : Contrôle du nombre de workers
    # run_full_season("2024", parallel=True, max_workers=4)