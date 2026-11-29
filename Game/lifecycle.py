"""
Cycle de la partie : démarrage, presets, intersaison (staffs, retraites, progression, ordre de draft), économie.

Ce module fait partie de Game/engine.py (façade qui réexporte tout) : voir ce fichier pour la vue d'ensemble.
"""
import os
import zlib
from datetime import datetime
import numpy as np
import pandas as pd
from Game import economy, progression_report
from Game import presets
from Game.core import ECONOMY_VERSION, last_played_season, load_save, load_status, market, salary_cap, team_index, write_save, write_status, teams_info


def _snapshot_previous_evaluations():
    """Mémorise l'évaluation de chaque équipe sur ses propres joueurs, avant la progression (pour la page de progression)."""
    if not os.path.exists("Teams/team_players_evaluation.csv"):
        return
    ev = pd.read_csv("Teams/team_players_evaluation.csv")
    if "player_id" not in ev.columns:
        return
    rt = pd.read_csv("Rosters/roster_table.csv")
    names = teams_info()["Team"].tolist()
    own = pd.DataFrame({"Team": rt["team"].map(lambda i: names[int(i)]), "player_id": rt["player"]})
    ev.merge(own, on=["Team", "player_id"])[["Team", "player_id", "Grade", "Potential Grade"]].round(2) \
        .to_csv(progression_report.SNAPSHOT_PATH, index=False)


def _offseason_prelude(year, progress):
    """Début d'intersaison : coachs, retraites, progression, nouvelles évaluations des équipes."""
    import Coaches.create_coaches as create_coaches
    import Players.players_progression as progression
    import Teams.team_players_eval as team_players_eval
    progress("Intersaison : staffs d'entraîneurs...")
    create_coaches.coaches_offseason(year)
    progress("Intersaison : retraites et archivage...")
    progression.retire_players()
    _snapshot_previous_evaluations()
    progress("Intersaison : progression des joueurs...")
    progression.main()
    status = load_status()
    if len(status):                                     # les blessés guérissent pendant l'intersaison
        status["injured_weeks"] = 0
        status["injury_total"] = 0
        write_status(status)
    progress("Intersaison : évaluations des équipes (scouting)...")
    team_players_eval.main()
    progress("Intersaison : ordre de la draft...")
    _prepare_pick_order(year)


def reprice_contracts(save):
    """
    Passe les contrats existants à l'échelle de salaires NFL (une seule fois par partie) : chaque contrat devient le prix
    de marché du joueur à +/-15 % ; une équipe au-dessus de 97 % du plafond voit ses salaires réduits proportionnellement.
    """
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    mk = market(save, ratings)
    rng = np.random.default_rng(zlib.crc32(f"reprice-{save['year']}".encode()))
    ct["Offer"] = [float(mk.get(p, economy.min_salary(save["year"]))) * rng.uniform(0.85, 1.15) for p in ct["Player"]]
    cap = save["cap"]
    for ti, total in ct.groupby("Team")["Offer"].sum().items():
        if total > 0.97 * cap:
            ct.loc[ct["Team"] == ti, "Offer"] *= 0.97 * cap / total
    ct["Offer"] = np.maximum(economy.min_salary(save["year"]), ct["Offer"].round(-3)).astype(int)
    ct.to_csv("Rosters/contracts.csv", index=False)


def ensure_spread(progress=lambda m: None):
    """
    Passe les notes à l'échelle étalée (Players/spread.py) si les données sont encore resserrées, puis recalcule ce qui
    en dépend (évaluations des équipes, besoins, tableaux de draft). Retourne True si les données ont changé.
    """
    import sys
    for stream in (sys.stdout, sys.stderr):                      # les scripts de génération impriment des emojis (console cp1252)
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    from Players import spread
    if not os.path.exists("Players/all_players_ratings.csv") or not spread.migrate_league(progress):
        return False
    import Teams.team_needs_generate as team_needs_generate
    import Teams.team_players_eval as team_players_eval
    progress("Notes : évaluations des équipes...")
    team_players_eval.main()
    team_needs_generate.main()
    if os.path.exists("Draft/draftboards.csv") and os.path.exists("Draft/all_prospects_ratings.csv"):
        import Draft.draftboard as draftboard
        progress("Notes : tableaux de draft...")
        draftboard.main()
    return True


def _upgrade_template(name, tmpl, progress=lambda m: None):
    """Met à jour les données d'un template restauré (échelle de notes) et le réenregistre pour ne le faire qu'une fois."""
    if ensure_spread(progress):
        presets.snapshot(name, presets.get_meta(name)["label"], tmpl, kind="template")


def ensure_economy(save):
    """Si les contrats sont à l'ancienne échelle, les repasse à l'échelle NFL. À appeler une fois les 'market_ref' connus."""
    if save.get("economy") != ECONOMY_VERSION:
        reprice_contracts(save)
        save["economy"] = ECONOMY_VERSION


def _prepare_pick_order(year):
    """
    Capital de picks de l'année + ordre de sélection (d'après le classement de la saison passée), disponibles dès le
    début de l'intersaison : les picks de la draft en cours sont alors échangeables avec leur vraie position et valeur.
    Idempotent : les propriétaires actuels des picks sont conservés.
    """
    import Draft.generate_draft_order as generate_draft_order
    from Draft import trading
    _ensure_draft_capital(year)
    generate_draft_order.main(year=year)
    dc = trading.refresh_future_values(pd.read_csv("Rosters/draft_capital.csv"), year, pd.read_csv("Draft/picks_value.csv"))
    dc.to_csv("Rosters/draft_capital.csv", index=False)


def preset_save(save, label):
    if save.get("phase") in (None, "setup") or not save.get("team"):
        raise ValueError("Aucune partie en cours à sauvegarder.")
    name = "save_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    return presets.snapshot(name, label.strip() or f"{save['team']} {save['year']} ({save['phase']})", save, kind="save")


def preset_load(name):
    meta = presets.get_meta(name)
    if meta["kind"] != "save":
        raise ValueError("Ce preset est un template : démarrez une nouvelle partie avec une équipe.")
    save = presets.restore(name)
    ensure_spread()
    write_save(save)
    return {"ok": True, "phase": save.get("phase")}


def default_template():
    return presets.READY if presets.exists(presets.READY) else presets.BASE


def fresh_start():
    """
    Appelé au démarrage du serveur : on repart d'une partie vierge.
    La partie en cours est d'abord copiée dans le preset 'autosave' (rien n'est perdu), puis les données reviennent
    à l'état du template par défaut (« intersaison prête » si elle existe, sinon la ligue de départ).
    """
    old = load_save()
    year_hint = old.get("year")
    last = (int(year_hint) - 1) if year_hint else last_played_season()
    presets.ensure_base(last)
    if old.get("phase") not in (None, "setup") and old.get("team"):
        presets.snapshot(presets.AUTOSAVE, "Dernière partie (sauvegarde automatique)", old, kind="save")
    name = default_template()
    tmpl = presets.restore(name)
    try:
        _upgrade_template(name, tmpl)
    except Exception:  # noqa: BLE001 - la migration ne doit pas empêcher d'ouvrir le jeu (elle sera retentée au démarrage de partie)
        import traceback
        traceback.print_exc()
    write_save({"phase": "setup", "template": name, "year": tmpl.get("year")})
    return name


def go_home():
    """Retour à l'accueil : la partie en cours est conservée dans le preset « autosave », puis on repart d'une partie vierge."""
    name = fresh_start()
    return {"ok": True, "template": name}


def new_game(team, progress, preset=None):
    """
    Démarre une partie avec `team` depuis un template. Avec « intersaison prête » c'est instantané ;
    depuis la ligue de départ, l'intersaison est calculée une fois (coachs, retraites, progression, scouting),
    puis enregistrée comme template « prête » pour les parties suivantes.
    """
    preset = preset or default_template()
    meta = presets.get_meta(preset)
    if meta["kind"] != "template":
        raise ValueError("Ce preset est une sauvegarde : chargez-la au lieu de démarrer une partie.")
    progress(f"Chargement du preset « {meta['label']} »...")
    tmpl = presets.restore(preset)
    _upgrade_template(preset, tmpl, progress)
    year = int(tmpl["year"])
    if tmpl.get("phase") != "resign":
        _offseason_prelude(year, progress)
        tmpl = {"phase": "resign", "year": year, "cap": salary_cap(year), "resigned": [],
                "market_ref": pd.read_csv("Rosters/roster_table.csv")["player"].tolist(), "log": []}
        progress("Salaires : passage à l'échelle de la NFL...")
        ensure_economy(tmpl)
        presets.snapshot(presets.READY, f"Intersaison {year} prête (démarrage instantané)", tmpl, kind="template")
    elif tmpl.get("economy") != ECONOMY_VERSION:               # ancien preset « prêt » : mise à niveau
        progress("Salaires : passage à l'échelle de la NFL...")
        ensure_economy(tmpl)
        presets.snapshot(presets.READY, f"Intersaison {year} prête (démarrage instantané)", tmpl, kind="template")
    _prepare_pick_order(year)        # no-op si déjà fait ; répare les anciens presets sans ordre de draft
    save = {**tmpl, "phase": "resign", "team": team, "team_index": team_index(team), "year": year,
            "cap": salary_cap(year), "template": preset,
            "patience": 70.0, "career": [], "fired": False}
    write_save(save)


def next_year(progress):
    save = load_save()
    if save.get("fired"):
        raise ValueError("Le propriétaire vous a licencié : choisissez d'abord une nouvelle équipe.")
    year = save["year"] + 1
    save.update(year=year, cap=salary_cap(year), phase="setup", draft=None, resign_log=[], log=[])
    write_save(save)
    _offseason_prelude(year, progress)
    save["market_ref"] = pd.read_csv("Rosters/roster_table.csv")["player"].tolist()
    ensure_economy(save)
    save["resigned"] = []
    save["phase"] = "resign"
    write_save(save)


def _ensure_draft_capital(year):
    """Supprime les picks des années passées et crée ceux des années à venir s'ils manquent (3 ans d'avance)."""
    dc = pd.read_csv("Rosters/draft_capital.csv")
    dc = dc[dc["Year"] >= year]
    for y in range(year, year + 3):
        if (dc["Year"] == y).any():
            continue
        template = pd.read_csv("Rosters/draft_capital.csv")
        template = template[template["Year"] == template["Year"].max()].copy()
        template["Year"] = y
        template["Owner"] = template["Team"]
        template["Pick"] = 1000 * template["Round"]
        dc = pd.concat([dc, template], ignore_index=True)
    dc.to_csv("Rosters/draft_capital.csv", index=False)
