"""
Simulation de la ligue sans équipe humaine : toutes les équipes sont gérées par l'IA.

Reprend exactement les mêmes étapes que le jeu (intersaison, re-signatures, free agency par enchères, draft avec
échanges, saison semaine par semaine avec forme et blessures, prolongations IA), via les modules de Game/.
La partie du joueur (Game/save.json) n'est jamais touchée : l'état de la simulation est dans Game/headless_save.json.

    python -m Game.headless            # simule 3 saisons à partir de l'état courant des données
"""
import json
import os
import sys

from Game import core, draft_api, lifecycle, offseason, playbook_learning, season, trade_api  # noqa: F401  (trade_api enregistre les échanges IA de saison)

HEADLESS_SAVE = "Game/headless_save.json"


def install_retrying_writes(attempts=8):
    """
    Les simulations longues réécrivent des centaines de fois les mêmes CSV : sous Windows / OneDrive, un fichier est parfois verrouillé
    un instant (OSError 22 / 13). On réessaie l'écriture avant d'abandonner (réservé aux simulations sans interface).
    """
    import time
    import pandas as pd
    if getattr(pd.DataFrame.to_csv, "_retrying", False):
        return
    original = pd.DataFrame.to_csv

    def to_csv(self, *args, **kwargs):
        for attempt in range(attempts):
            try:
                return original(self, *args, **kwargs)
            except OSError:
                if attempt == attempts - 1:
                    raise
                time.sleep(0.25 * (attempt + 1))
    to_csv._retrying = True
    pd.DataFrame.to_csv = to_csv


def play_offseason(year, progress=print):
    """Intersaison complète de `year` : staffs, retraites, progression, re-signatures, free agency, draft, effectifs."""
    with core.use_save_path(HEADLESS_SAVE):
        previous = core.load_save()
        save = {"phase": "setup", "team": None, "team_index": -1, "year": year, "cap": core.salary_cap(year),
                "economy": previous.get("economy"), "draft": None, "log": []}
        if previous.get("cap"):                              # économies de plafond de la saison : reportées, comme dans une vraie partie (lifecycle.next_year)
            ct = core.pd.read_csv("Rosters/contracts.csv")
            save["cap_carry"] = core.carry_over(previous["cap"], ct.groupby("Team")["Offer"].sum().to_dict(), previous.get("cap_carry") or {}, core.teams_info()["Team"].tolist())
        core.write_save(save)
        lifecycle._offseason_prelude(year, progress)
        save["market_ref"] = core.pd.read_csv("Rosters/roster_table.csv")["player"].tolist()
        lifecycle.ensure_economy(save)                       # contrats de l'ancienne échelle -> échelle NFL (une seule fois)
        save.update(phase="resign", resigned=[])
        core.write_save(save)
        progress(f"{year} : re-signings and free agency")
        offseason.finish_resign(save)                        # l'IA re-signe, puis les contrats avancent d'un an
        offseason.finish_free_agency(save)
        draft_api.prepare_draft(save, progress)
        progress(f"{year} : draft")
        draft_api.sim_draft_rest(save)
        draft_api.finish_draft(save, progress)
        core.write_save({**save, "phase": "preseason"})
    return save


def play_initial_draft(year, progress=print, preset="ready"):
    """
    Départ « Draft initiale » (Game/initial_league.py) sans équipe humaine : on restaure la ligue du preset, on vide les effectifs, puis les 32 équipes
    se partagent les joueurs en 53 tours sans échanges. La saison de `year` peut ensuite commencer (play_season).
    """
    from Game import initial_league, presets
    with core.use_save_path(HEADLESS_SAVE):
        tmpl = presets.restore(preset)
        lifecycle.ensure_qb_weights()
        save = {**tmpl, "phase": "resign", "team": None, "team_index": -1, "year": year, "cap": core.salary_cap(year), "draft": None, "log": []}
        if not save.get("market_ref"):                       # le preset « base » n'a pas de joueurs de référence (seul « ready » en avait) : sans eux, tous les salaires de la draft tombent au minimum (masse salariale à 23 % du plafond)
            save["market_ref"] = core.pd.read_csv("Players/all_players_ratings.csv")["player_id"].tolist()      # le vivier de la draft initiale : tous les joueurs vont être draftés
        core.write_save(save)
        progress(f"{year} : initial draft")
        initial_league.convert(save, progress)
        draft_api.sim_draft_rest(save)
        draft_api.finish_draft(save, progress)
        core.write_save({**save, "phase": "preseason"})
    return save


def play_season(year, progress=print):
    """Saison régulière (17 matchs, 18 semaines) et playoffs de `year`, avec forme, blessures et prolongations IA."""
    with core.use_save_path(HEADLESS_SAVE):
        save = core.load_save()
        save.update(year=year, team=None, team_index=-1, cap=core.salary_cap(year), phase="preseason", regular_done=False)
        season._prepare_season(save, progress)               # effectifs IA complétés / réduits, calendrier
        progress("Training camps...")
        playbook_learning.ai_camps(save)                      # comme dans une vraie partie (season.start_season) : chaque équipe apprend sa base
        season._init_season_status(save)
        save.update(phase="season", week=0)
        core.write_save(save)
        with season.shared_match_pool():
            while not save.get("regular_done"):              # un appel s'arrête avant la deadline des échanges, le suivant finit
                season.sim_weeks(save, "regular", progress)
            season.sim_playoffs(save, progress)
        core.write_save(save)
    return save


def simulate_years(first_year, years, progress=print):
    """`years` saisons consécutives : saison de `first_year`, puis intersaison suivante, et ainsi de suite."""
    for year in range(first_year, first_year + years):
        play_season(year, progress)
        play_offseason(year + 1, progress)


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    sys.path.insert(0, os.getcwd())
    last = core.last_played_season()
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    play_offseason(last + 1)
    simulate_years(last + 1, n)
