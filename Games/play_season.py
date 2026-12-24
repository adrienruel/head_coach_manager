import MatchEngine.match_engine as match_engine
import ast
import contextlib
import os
import time

import pandas
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Tuple


# ========================================
# FONCTION HELPER POUR PARALLÉLISATION
# ========================================

def _simulate_single_game(home: str, away: str, year: str, game_id: str, is_playoff: bool = False, preseason: int = 0, known=None) -> Tuple[str, str, int, int]:
    """
    Simule un seul match et retourne le résultat (`known` : FootballEngine.knowledge.written_mastery du processus principal)
    Fonction helper pour la parallélisation.
    Un match qui plante est rejoué (3 essais, courte pause : une panne de mémoire passagère n'est pas une erreur de jeu) ; s'il plante toujours, l'erreur remonte (avant : 0-0 silencieux, compté comme un nul
    en saison régulière et qualifiant l'équipe à l'extérieur en playoffs).
    """
    if known:
        from FootballEngine import knowledge
        knowledge.trust_mastery(known)
    last_error = None
    for attempt in range(3):
        try:
            if attempt or not os.path.exists(f'Games/{year}/GameLogs/{game_id}_live.flag'):      # match joué en direct par l'utilisateur : déjà simulé
                res = match_engine.main(home, away, year, game_id, is_playoff=is_playoff, preseason=preseason)
                if isinstance(res, dict) and "Home" in res and "Away" in res:                      # le score est déjà là : inutile de relire le journal
                    return (home, away, res["Home"], res["Away"])
            play_log = pandas.read_csv(f'Games/{year}/GameLogs/{game_id}_play_log.csv')
            game_result = play_log.loc[play_log.shape[0]-1]
            home_score = ast.literal_eval(game_result.score)[home]
            away_score = ast.literal_eval(game_result.score)[away]
            return (home, away, home_score, away_score)
        except Exception as e:
            last_error = e
            msg = f"Simulation error {home} vs {away} (GameId: {game_id}, attempt {attempt + 1}): {e!r}"
            print(msg.encode("ascii", "replace").decode("ascii"))          # console cp1252 des processus enfants : un caractère spécial ne doit pas transformer une erreur passagère en plantage
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Simulation failed 3 times: {home} vs {away} (GameId: {game_id})") from last_error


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
        print(f"🏈 Season {year} - {len(weeks)} Weeks - Parallelization enabled")
        
        for week in weeks:
            week_games = games[games['Week'] == week]
            print(f"\n📆 Week {week} - {len(week_games)} games")
            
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
            print(f"  💾 Week {week} saved")
    
    print(f"\n✅ Season {year} ended")
    return output_df


# ========================================
# STANDINGS
# ========================================

def _records(results, info):
    """{équipe: bilan} : victoires / défaites / nuls, points marqués / encaissés, bilans en division et en conférence, résultats par adversaire."""
    div, conf = info["Division"].to_dict(), info["Conference"].to_dict()
    teams = sorted(set(results['Home']).union(set(results['Away'])))
    rec = {t: {"W": 0, "L": 0, "T": 0, "PF": 0, "PA": 0, "div": [0, 0], "conf": [0, 0], "vs": {}} for t in teams}

    def add(team, opp, pf, pa):
        r = rec[team]
        score = 1.0 if pf > pa else 0.5 if pf == pa else 0.0
        r["W" if score == 1.0 else "T" if score == 0.5 else "L"] += 1
        r["PF"] += pf
        r["PA"] += pa
        if div.get(team) is not None and div.get(team) == div.get(opp):
            r["div"][0] += score
            r["div"][1] += 1
        if conf.get(team) is not None and conf.get(team) == conf.get(opp):
            r["conf"][0] += score
            r["conf"][1] += 1
        v = r["vs"].setdefault(opp, [0.0, 0])
        v[0] += score
        v[1] += 1

    for g in results.itertuples(index=False):
        add(g.Home, g.Away, int(g.Home_Score), int(g.Away_Score))
        add(g.Away, g.Home, int(g.Away_Score), int(g.Home_Score))
    return rec


def _pct(won, played):
    return won / played if played else 0.5


def _win_pct(r):
    return _pct(r["W"] + 0.5 * r["T"], r["W"] + r["L"] + r["T"])


def rank_teams(teams, rec, info):
    """
    Classe des équipes : pourcentage de victoires (un nul = une demi-victoire), puis, entre équipes à égalité, départage simplifié de la NFL :
    confrontations directes entre elles, bilan en division (si elles sont toutes de la même division), bilan en conférence,
    différence de points, points marqués, puis un tirage fixe (le même à chaque calcul).
    """
    import zlib
    div = info["Division"].to_dict()
    groups = {}
    for t in teams:
        groups.setdefault(round(_win_pct(rec[t]), 6), []).append(t)
    out = []
    for pct in sorted(groups, reverse=True):
        tied = groups[pct]
        same_div = len({div.get(t) for t in tied}) == 1

        def key(t):
            r = rec[t]
            h2h = [r["vs"][o] for o in tied if o != t and o in r["vs"]]
            h2h_pct = _pct(sum(x[0] for x in h2h), sum(x[1] for x in h2h))
            return (h2h_pct, _pct(*r["div"]) if same_div else 0.0, _pct(*r["conf"]), r["PF"] - r["PA"], r["PF"], zlib.crc32(t.encode()))
        out += sorted(tied, key=key, reverse=True)
    return out


def _team_info():
    return pandas.read_csv("Teams/team_info.csv", sep=";").set_index("Team")


def compute_standings(year):
    results = pandas.read_csv(f"Games/{year}/season_results.csv")
    info = _team_info()
    rec = _records(results, info)
    order = rank_teams(list(rec), rec, info)
    rows = [[t, rec[t]["W"], rec[t]["L"], rec[t]["T"], rec[t]["PF"], rec[t]["PA"]] for t in order]
    standings = pandas.DataFrame(rows, columns=['Team', 'Wins', 'Losses', 'Ties', 'PF', 'PA'])
    standings.to_csv(f"Games/{year}/season_standings.csv", index=False)
    for t, w, l, ti, _, _ in rows:
        print("Team:", t, "Wins:", w, "Losses:", l, "Ties:", ti)
    return standings


def conference_order(rec, info):
    """{conférence: [équipes]} : vainqueurs de division (têtes de série 1 à 4), puis les autres dans l'ordre (5 à 7 : wild cards). Vaut à tout moment de la saison."""
    out = {}
    for conf in ('AFC', 'NFC'):
        teams = [t for t in rec if info.loc[t, 'Conference'] == conf]
        winners = [rank_teams([t for t in teams if info.loc[t, 'Division'] == d], rec, info)[0]
                   for d in sorted({info.loc[t, 'Division'] for t in teams})]
        out[conf] = rank_teams(winners, rec, info) + rank_teams([t for t in teams if t not in winners], rec, info)
    return out


def compute_playoffs_seeding(year):
    """Vainqueurs de division (têtes de série 1 à 4) puis trois wild cards (5 à 7) par conférence, avec le départage de rank_teams."""
    standings = pandas.read_csv(f"Games/{year}/season_standings.csv")
    info = _team_info()
    rec = _records(pandas.read_csv(f"Games/{year}/season_results.csv"), info)
    standings = standings.merge(info[['Division', 'Conference']].reset_index(), on='Team')
    out = []
    for teams in conference_order(rec, info).values():
        for seed, t in enumerate(teams[:7], start=1):
            row = standings.loc[standings['Team'] == t].iloc[0].to_dict()
            row['Seed'] = seed
            out.append(row)
    seeding = pandas.DataFrame(out)
    seeding.to_csv(f"Games/{year}/playoffs_seeding.csv", index=False)
    return seeding


# ========================================
# PLAYOFFS
# ========================================

MATCH_POOL = {"pool": None, "workers": None}          # réglé par Game/season.sim_playoffs : processus de match déjà ouverts, ou nombre à ouvrir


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
        print(f"\n🏈 Wild Card Round - {len(wildcard_matches)} games")
        
        with contextlib.nullcontext(MATCH_POOL["pool"]) if MATCH_POOL["pool"] is not None else ProcessPoolExecutor(max_workers=max_workers or MATCH_POOL["workers"]) as executor:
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
        print(f"🏈 Divisional Round - {len(all_matches)} games")
        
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
    
    print("📋 Divisional Round Results (in order):")
    print(results)
    results.to_csv(f"Games/{year}/divisional_round_results.csv", index=False)
    return results


def play_conference_championships(year):
    """Simule les Championship Games (séquentiel - seulement 2 matchs)"""
    results = pandas.DataFrame(columns=['Home', 'Away', 'Home_Score', 'Away_Score'])
    print(f"\n🏈 Conference Championships - 2 games")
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
                  ("conference", "Conference Finals", "conference_round_results"), ("super_bowl", "Super Bowl", "super_bowl_result")]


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
    print(f"🏈 NFL SEASON {year}")
    print(f"{'='*60}\n")
    
    # Saison régulière
    print("📅 REGULAR SEASON")
    play_season(year, parallel=parallel, max_workers=max_workers)
    
    # Classement
    print("\n📊 STANDINGS CALCULATION")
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
    print(f"✅ SEASON {year} ENDED")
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