import MatchEngine.match_engine as match_engine
import ast
import os

import pandas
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
        if not os.path.exists(f'Games/{year}/GameLogs/{game_id}_live.flag'):      # match joué en direct par l'utilisateur : déjà simulé
            match_engine.main(home, away, year, game_id, is_playoff=is_playoff)
        play_log = pandas.read_csv(f'Games/{year}/GameLogs/{game_id}_play_log.csv')
        game_result = play_log.loc[play_log.shape[0]-1]
        home_score = ast.literal_eval(game_result.score)[home]
        away_score = ast.literal_eval(game_result.score)[away]
        return (home, away, home_score, away_score)
    except Exception as e:
        print(f"❌ Erreur lors de la simulation {home} vs {away} (GameId: {game_id}): {e}")
        return (home, away, 0, 0)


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
            play_log = pandas.read_csv(f"Games/{year}/GameLogs/{row['GameId']}_play_log.csv")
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
    wildcard_matches = wildcard_matchups(year)

    results = pandas.DataFrame(columns=['Home', 'Away', 'Home_Score', 'Away_Score'])
    
    if not parallel:
        # Version séquentielle
        i = 1
        for home, away in wildcard_matches:
            _run_match(home, away, year, f"WC_{i}")
            play_log = pandas.read_csv(f"Games/{year}/GameLogs/WC_{i}_play_log.csv")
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
    all_matches = divisional_matchups(year)
    print(f"\n🎮 Divisional Round Matchups:")
    for home, away in all_matches:
        print(f"  {home} vs {away}")
    
    results = pandas.DataFrame(columns=['Home', 'Away', 'Home_Score', 'Away_Score'])
    
    if not parallel:
        # Version séquentielle
        i = 1
        for home, away in all_matches:
            _run_match(home, away, year, f"DR_{i}")
            play_log = pandas.read_csv(f"Games/{year}/GameLogs/DR_{i}_play_log.csv")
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
    results = pandas.DataFrame(columns=['Home', 'Away', 'Home_Score', 'Away_Score'])
    print(f"\n🏈 Conference Championships - 2 matchs")
    for home_team, away_team, game_id in conference_matchups(year):
        _run_match(home_team, away_team, year, game_id)
        play_log = pandas.read_csv(f'Games/{year}/GameLogs/{game_id}_play_log.csv')      # journal du match (les deux moteurs l'écrivent)
        game_result = play_log.loc[play_log.shape[0]-1]
        results.loc[len(results)] = [home_team, away_team, ast.literal_eval(game_result.score)[home_team], ast.literal_eval(game_result.score)[away_team]]
        print(f"  ✅ {home_team} vs {away_team}")
    results.to_csv(f"Games/{year}/conference_round_results.csv", index=False)
    print(results)
    return results


def play_super_bowl(year):
    """Simule le Super Bowl"""
    home_team, away_team = super_bowl_matchup(year)
    print(f"\n🏆 SUPER BOWL {year}")
    print(f"  {home_team} vs {away_team}")
    _run_match(home_team, away_team, year, "SB")
    play_log = pandas.read_csv(f'Games/{year}/GameLogs/SB_play_log.csv')
    game_result = play_log.loc[play_log.shape[0]-1]
    results = pandas.DataFrame(columns=['Home', 'Away', 'Home_Score', 'Away_Score'])
    results.loc[0] = [home_team, away_team, ast.literal_eval(game_result.score)[home_team], ast.literal_eval(game_result.score)[away_team]]
    print(results)
    results.to_csv(f"Games/{year}/super_bowl_result.csv", index=False)
    return results


# ========================================
# CONFRONTATIONS DES PLAYOFFS (utilisées aussi pour jouer son match en direct)
# ========================================

def _run_match(home, away, year, game_id):
    """Joue un match de playoffs sauf s'il a déjà été joué en direct (drapeau écrit à la fin du match)."""
    if not os.path.exists(f'Games/{year}/GameLogs/{game_id}_live.flag'):
        match_engine.main(home, away, year, game_id=game_id, is_playoff=True)


def _seeds(year):
    seeding = pandas.read_csv(f"Games/{year}/playoffs_seeding.csv")
    return (seeding[seeding['Conference'] == 'AFC'].sort_values(by='Seed').reset_index(drop=True),
            seeding[seeding['Conference'] == 'NFC'].sort_values(by='Seed').reset_index(drop=True))


def wildcard_matchups(year):
    afc, nfc = _seeds(year)
    pairs = []
    for conf in (afc, nfc):
        pairs += [(conf.iloc[3]['Team'], conf.iloc[4]['Team']), (conf.iloc[2]['Team'], conf.iloc[5]['Team']), (conf.iloc[1]['Team'], conf.iloc[6]['Team'])]
    return [pairs[0], pairs[1], pairs[2], pairs[3], pairs[4], pairs[5]]


def divisional_matchups(year):
    """Seed 1 (bye) + 3 vainqueurs du Wild Card par conférence ; meilleur contre pire, puis les deux autres."""
    afc, nfc = _seeds(year)
    wildcard = pandas.read_csv(f"Games/{year}/wildcard_round_results.csv")
    winners = [r['Home'] if r['Home_Score'] > r['Away_Score'] else r['Away'] for _, r in wildcard.iterrows()]
    out = []
    for conf in (afc, nfc):
        remaining = [conf['Team'].iloc[0]] + [w for w in winners if w in set(conf['Team'])]
        remaining.sort(key=lambda t: conf[conf['Team'] == t]['Seed'].values[0])
        out += [(remaining[0], remaining[-1]), (remaining[1], remaining[-2])]
    return out


def conference_matchups(year):
    """[(domicile, extérieur, id du match)] pour AFC puis NFC."""
    divisional = pandas.read_csv(f"Games/{year}/divisional_round_results.csv")
    out = []
    for conf, seeds in zip(('AFC', 'NFC'), _seeds(year)):
        games = divisional[divisional['Home'].isin(seeds['Team'].values) | divisional['Away'].isin(seeds['Team'].values)]
        winners = [r['Home'] if r['Home_Score'] > r['Away_Score'] else r['Away'] for _, r in games.iterrows()]
        winners.sort(key=lambda x: seeds[seeds['Team'] == x]['Seed'].values[0])
        out.append((winners[0], winners[1], f"CCG_{conf}"))
    return out


def super_bowl_matchup(year):
    conf = pandas.read_csv(f"Games/{year}/conference_round_results.csv")
    afc = conf.iloc[0]['Home'] if conf.iloc[0]['Home_Score'] > conf.iloc[0]['Away_Score'] else conf.iloc[0]['Away']
    nfc = conf.iloc[1]['Home'] if conf.iloc[1]['Home_Score'] > conf.iloc[1]['Away_Score'] else conf.iloc[1]['Away']
    return (nfc, afc) if int(year) % 2 == 0 else (afc, nfc)


PLAYOFF_ROUNDS = [("wildcard", "Wild card", "wildcard_round_results"), ("divisional", "Divisional", "divisional_round_results"),
                  ("conference", "Finales de conférence", "conference_round_results"), ("super_bowl", "Super Bowl", "super_bowl_result")]


def next_playoff_round(year):
    """(clé, libellé, [(domicile, extérieur, id)]) de la prochaine ronde à jouer, ou None si le Super Bowl est joué."""
    for key, label, result in PLAYOFF_ROUNDS:
        if not os.path.exists(f"Games/{year}/{result}.csv"):
            if key == "wildcard":
                games = [(h, a, f"WC_{i + 1}") for i, (h, a) in enumerate(wildcard_matchups(year))]
            elif key == "divisional":
                games = [(h, a, f"DR_{i + 1}") for i, (h, a) in enumerate(divisional_matchups(year))]
            elif key == "conference":
                games = conference_matchups(year)
            else:
                h, a = super_bowl_matchup(year)
                games = [(h, a, "SB")]
            return key, label, games
    return None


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