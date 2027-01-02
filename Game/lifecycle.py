"""
Cycle de la partie : démarrage, presets, intersaison (staffs, retraites, progression, ordre de draft), économie.

Ce module fait partie de Game/engine.py (façade qui réexporte tout) : voir ce fichier pour la vue d'ensemble.
"""
import os
import zlib
from datetime import datetime
import numpy as np
import pandas as pd
from Game import economy, modes, progression_report
from Game import presets
from Game.core import ECONOMY_VERSION, carry_over, last_played_season, load_save, load_status, market, salary_cap, team_index, write_save, write_status, teams_info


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


def _reset_roster_flags(user_team=None):
    """Nouvelle saison : plus personne à l'IR, et l'équipe d'entraînement n'accueille que les joueurs de 2 saisons d'expérience ou moins."""
    from Game import roster_flags
    from Game.core import load_flags, write_flags
    flags = load_flags()
    if not flags:
        return
    exp = pd.read_csv("Players/all_players_ratings.csv").set_index("player_id")["exp"].to_dict()
    kept, released = roster_flags.reset_for_new_year(flags, exp)
    if released:
        write_flags(kept)


def _coach_legends(user_team):
    """Un coach emblématique peut arriver : dans une partie, si le réglage est actif. Jamais dans une ligue de départ (sauf LEGENDS=on, pour les mesurer)."""
    from Draft import legends
    if not user_team:
        return os.environ.get("LEGENDS", "").lower() == "on"
    try:
        return legends.enabled(load_save())
    except (OSError, ValueError):
        return False


def _offseason_prelude(year, progress, user_team=None, defer_hiring=False):
    """Début d'intersaison : coachs, retraites, progression, nouvelles évaluations des équipes."""
    import Coaches.create_coaches as create_coaches
    import Players.players_progression as progression
    import Teams.team_players_eval as team_players_eval
    from Game import gm
    gm.offseason(year, user_team)                      # GM renvoyés / embauchés, philosophies des équipes mises à jour
    progress("Offseason: retirements and archiving...")
    from Game import farewell, memories
    seen = memories.safe(farewell.before)
    progression.retire_players()
    progress("Offseason: coaching staffs...")
    create_coaches.coaches_offseason(year, user_team=user_team, defer_hiring=defer_hiring, legends=_coach_legends(user_team))       # des joueurs retraités deviennent coachs
    memories.safe(farewell.after, year, user_team, seen)            # qui part : écrans d'adieu
    _snapshot_previous_evaluations()
    progress("Offseason: player progression...")
    focus, saved = {}, None
    try:
        from Game import dev_focus
        saved = load_save()
        focus = dev_focus.take(saved)                  # focus d'intersaison choisis pour vos joueurs (physique / technique / mental)
    except (FileNotFoundError, KeyError, ValueError):
        pass
    progression.main(focus=focus)
    if focus and saved is not None:
        dev_focus.clear(saved)
    from Game import playbook_learning
    playbook_learning.offseason_decay()                 # le playbook non entretenu s'oublie un peu
    from FootballEngine import film, roster
    film.renew(roster.coach_table(), f"{year}|offseason")          # chaque coordinateur change ce que la ligue connaît trop bien de lui...
    film.new_season()                                             # ... et la moitié du film s'oublie
    from Game import training
    training.st_offseason()                             # préparation des équipes spéciales : retour vers la valeur de départ
    training.sit_offseason()                            # préparation au football de situation : idem
    from Game import career_stats
    career_stats.archive()                              # historique compact des statistiques (repris dans les presets)
    from FootballEngine import adapter
    adapter.purge_replays(int(year) - 1)                # replays 2D : seule la saison qui vient de finir reste revisible
    _reset_roster_flags(user_team)
    status = load_status()
    if len(status):                                     # les blessés guérissent pendant l'intersaison
        status["injured_weeks"] = 0
        status["injury_total"] = 0
        write_status(status)
    progress("Offseason: team evaluations (scouting)...")
    team_players_eval.main()
    progress("Offseason: draft order...")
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
    cap = salary_cap(save["year"])             # pas save["cap"] : le plafond enregistré dans un ancien preset peut être périmé
    for ti, total in ct.groupby("Team")["Offer"].sum().items():
        if total > 0.97 * cap:
            ct.loc[ct["Team"] == ti, "Offer"] *= 0.97 * cap / total
    ct["Offer"] = np.maximum(economy.min_salary(save["year"]), ct["Offer"].round(-3)).astype(int)
    ct.to_csv("Rosters/contracts.csv", index=False)


def _utf8_console():
    import sys
    for stream in (sys.stdout, sys.stderr):                      # les scripts de génération impriment des emojis (console cp1252)
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def ensure_spread(progress=lambda m: None):
    """
    Passe les notes à l'échelle étalée (Players/spread.py) si les données sont encore resserrées, puis recalcule ce qui
    en dépend (évaluations des équipes, besoins, tableaux de draft). Retourne True si les données ont changé.
    """
    _utf8_console()
    from Players import spread
    if not os.path.exists("Players/all_players_ratings.csv") or not spread.migrate_league(progress):
        return False
    import Teams.team_needs_generate as team_needs_generate
    import Teams.team_players_eval as team_players_eval
    progress("Notes: team evaluations...")
    team_players_eval.main()
    team_needs_generate.main()
    if os.path.exists("Draft/draftboards.csv") and os.path.exists("Draft/all_prospects_ratings.csv"):
        import Draft.draftboard as draftboard
        progress("Notes: draft boards...")
        draftboard.main()
    return True


def ensure_draftboards(progress=lambda m: None):
    """
    Les tableaux de draft des équipes doivent porter sur la classe de prospects actuelle. Un preset peut contenir des tableaux d'une autre classe (ils étaient
    figés avant la création de la classe) : l'écran Prospects restait alors vide. Recalcule si les prospects du tableau ne sont pas ceux de la classe. True si recalculé.
    """
    if not os.path.exists("Draft/all_prospects_ratings.csv") or not os.path.exists("Teams/team_needs.csv"):
        return False
    ids = set(pd.read_csv("Draft/all_prospects_ratings.csv", usecols=["player_id"])["player_id"])
    if os.path.exists("Draft/draftboards.csv") and set(pd.read_csv("Draft/draftboards.csv", usecols=["player_id"])["player_id"]) == ids:
        return False
    import Draft.draftboard as draftboard
    progress("Draft boards for the current class...")
    draftboard.main()
    return True


def ensure_gms():
    """Crée les GM des équipes IA (négociation, trading, philosophie) s'ils n'existent pas. True si modifié."""
    from Game import gm
    return gm.ensure_gms()


def ensure_long_snappers():
    """Données d'avant le poste de long snapper (parties sauvegardées, presets anciens) : ajoute les LS, leur colonne, et le plaquage des RB / WR / TE. True si modifié."""
    from Players import add_long_snappers, st_attributes
    if not os.path.exists(os.path.join("Players", "all_players_ratings.csv")):      # rien à migrer (données incomplètes, projet de test)
        return False
    added = add_long_snappers.migrate(".")
    touched = st_attributes.migrate(".")
    return bool(added or touched)


def ensure_fullbacks():
    """Données d'avant le poste de fullback (parties sauvegardées, presets anciens) : les running backs massifs deviennent des FB, les tables par poste reçoivent la colonne. True si modifié."""
    from Players import add_fullbacks
    if not os.path.exists(os.path.join("Players", "all_players_ratings.csv")):      # rien à migrer (données incomplètes, projet de test)
        return False
    added = add_fullbacks.migrate(".")
    if added and os.path.exists("Teams/team_needs.csv"):
        import Teams.team_needs_generate as needs
        needs.main()                                                                 # le besoin en fullback dépend de la philosophie de chaque équipe
    return bool(added)


def ensure_qb_weights():
    """Données d'avant la note de QB calée sur le moteur et la philosophie (parties sauvegardées, presets) : poids et notes des QB mis à jour, puis ce qui en dépend. True si modifié."""
    from Players import qb_weights
    if not os.path.exists("Players/all_players_ratings.csv") or not qb_weights.migrate("."):
        return False
    _utf8_console()
    if os.path.exists("Teams/team_players_evaluation.csv"):
        import Teams.team_needs_generate as needs
        import Teams.team_players_eval as team_players_eval
        team_players_eval.main()
        needs.main()
    if os.path.exists("Draft/draftboards.csv") and os.path.exists("Draft/all_prospects_ratings.csv"):
        import Draft.draftboard as draftboard
        draftboard.main()
    return True


def ensure_coaches(year=None, save=None):
    """Passe les coachs au modèle complet (gameplanning, philosophies, schémas, physios, un scout par équipe). True si modifié."""
    import Coaches.create_coaches as create_coaches
    changed = create_coaches.upgrade_existing()
    if os.path.exists("Coaches/team_coaches.csv"):
        from Game import coach_hiring
        save = save if save is not None else load_save()
        year = int(year or save.get("year") or last_played_season() + 1)
        changed = coach_hiring.ensure_scouts(year) or changed
        changed = coach_hiring.one_team_each(year, save.get("phase"), save.get("team")) or changed
    return changed


def ensure_prospects_out_of_league(year, phase):
    """
    Avant la draft, les prospects de la classe en cours ne sont pas encore dans la ligue. Un instantané pris après la préparation
    de la draft les contient déjà dans Players/ (et parfois sous contrat) : la free agency les signait, puis la draft les ajoutait
    une seconde fois (identifiants en double, plantage des échanges). Retire ces lignes. True si les données ont changé.
    """
    from Draft import college_season
    info = college_season.class_info()
    if not info or not os.path.exists(college_season.PROSPECTS_PATH) or year is None:
        return False
    if info["draft_year"] != int(year) or phase not in (None, "setup", "coach_hiring", "resign", "free_agency"):
        return False
    ids = set(pd.read_csv(college_season.PROSPECTS_PATH, usecols=["player_id"])["player_id"])
    changed = False
    for path, col in (("Players/all_players_ratings.csv", "player_id"), ("Players/all_players_potentials.csv", "player_id"),
                      ("Rosters/roster_table.csv", "player"), ("Rosters/contracts.csv", "Player")):
        if not os.path.exists(path):
            continue
        df = pd.read_csv(path)
        keep = ~df[col].isin(ids)
        if not keep.all():
            df[keep].to_csv(path, index=False)
            changed = True
    return changed


def _upgrade_template(name, tmpl, progress=lambda m: None):
    """Met à jour les données d'un template restauré (échelle de notes) et le réenregistre pour ne le faire qu'une fois."""
    changed = ensure_prospects_out_of_league(tmpl.get("year"), "setup")
    changed = ensure_spread(progress) or changed
    changed = ensure_draftboards(progress) or changed
    changed = ensure_coaches(tmpl.get("year"), tmpl) or changed
    changed = ensure_gms() or changed
    changed = ensure_long_snappers() or changed
    changed = ensure_fullbacks() or changed
    changed = ensure_qb_weights() or changed
    if changed:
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
        raise ValueError("No game in progress to save.")
    name = "save_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    return presets.snapshot(name, label.strip() or f"{save['team']} {save['year']} ({save['phase']})", save, kind="save")


def preset_load(name):
    meta = presets.get_meta(name)
    if meta["kind"] != "save":
        raise ValueError("This preset is a template: start a new game with a team.")
    save = presets.restore(name)
    ensure_prospects_out_of_league(save.get("year"), save.get("phase"))
    ensure_spread()
    ensure_coaches(save.get("year"), save)
    ensure_gms()
    ensure_long_snappers()
    ensure_fullbacks()
    ensure_qb_weights()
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
        presets.snapshot(presets.AUTOSAVE, "Last game (auto-save)", old, kind="save")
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


def auto_offseason(save, progress):
    """
    Mode Coach : le GM IA de votre équipe déroule l'intersaison (marché des coachs, re-signatures, free agency, draft, effectif)
    depuis la phase actuelle jusqu'à l'avant-saison.
    """
    from Game import coach_hiring, draft_api, offseason, season
    save = load_save()
    if save["phase"] == "coach_hiring":
        progress("AI GM: coach market...")
        coach_hiring.auto_market(save)
        save = load_save()
    if save["phase"] == "resign":
        progress("GM AI: Re-signings...")
        offseason.finish_resign(save)
        save = load_save()
    if save["phase"] == "free_agency":
        progress("GM AI : free agency...")
        offseason.finish_free_agency(save)
        save = load_save()
    if save["phase"] == "draft" or save.get("draft") is None:
        progress("AI GM: draft...")
        if not (save.get("draft") or {}).get("initial"):          # draft initiale : la classe et les tableaux existent déjà
            draft_api.prepare_draft(save, progress)
            save = load_save()
        draft_api.sim_draft_rest(save)
        save = load_save()
    if save["phase"] == "draft":
        draft_api.finish_draft(save, progress)
        save = load_save()
    progress("AI GM: roster...")
    season.auto_fix_roster(save)
    return load_save()


def new_game(team, progress, preset=None, mode=None, start=None, character=None, staff_step=False, setup=None):
    """
    Démarre une partie avec `team` depuis un template. Avec « intersaison prête » c'est instantané ;
    depuis la ligue de départ, l'intersaison est calculée une fois (coachs, retraites, progression, scouting),
    puis enregistrée comme template « prête » pour les parties suivantes.
    """
    preset = preset or default_template()
    meta = presets.get_meta(preset)
    if meta["kind"] != "template":
        raise ValueError("This preset is a save: load it instead of starting a game.")
    progress(f"Loading preset \"{meta['label']}\"...")
    tmpl = presets.restore(preset)
    _upgrade_template(preset, tmpl, progress)
    year = int(tmpl["year"])
    offers = None
    if mode == "career" and (character or {}).get("offers"):         # départ sur offres : les clubs qui ont renvoyé leur coordinateur ; on commence chez le premier, les autres restent à accepter
        from Game import oc_career
        offers = oc_career.start_offers(year, (character or {}).get("side") or "offense")
        team = offers[0]["team"] if offers else team
    if tmpl.get("phase") != "resign":
        _offseason_prelude(year, progress)
        tmpl = {"phase": "resign", "year": year, "cap": salary_cap(year), "resigned": [],
                "market_ref": pd.read_csv("Rosters/roster_table.csv")["player"].tolist(), "log": []}
        progress("Salaries: scaling to NFL levels...")
        ensure_economy(tmpl)
        presets.snapshot(presets.READY, f"Offseason {year} ready (instant start)", tmpl, kind="template")
    elif tmpl.get("economy") != ECONOMY_VERSION:               # ancien preset « prêt » : mise à niveau
        progress("Salaries: scaling to NFL levels...")
        ensure_economy(tmpl)
        presets.snapshot(presets.READY, f"Offseason {year} ready (instant start)", tmpl, kind="template")
    _prepare_pick_order(year)        # no-op si déjà fait ; répare les anciens presets sans ordre de draft
    save = {**tmpl, "phase": "resign", "team": team, "team_index": team_index(team), "year": year,
            "cap": salary_cap(year), "template": preset,
            "patience": 70.0, "career": [], "fired": False, "screens_seen": {"farewells": year, "hall_of_fame": year}, "mode": mode if mode in modes.MODES else modes.DEFAULT}
    from Game import gm as gm_mod, profile
    save["user_gm"] = gm_mod.new_user_gm()
    built = profile.build(save["mode"], character)                # fiches du personnage (un seul pool de points), validées avant toute écriture
    profile.install(save, built, save["mode"])
    if save["mode"] == "career":                                  # mode Carrière : le coach créé devient l'OC de l'équipe
        from Game import oc_career
        oc_career.install(save, built["coach"], side=built["side"])
        save["career_mode"] = oc_career.new_state(built["coach"]["name"], team, year, built["side"])
        if offers:
            save["career_mode"]["offers"] = offers
            save["career_mode"]["start_choice"] = True                                # l'écran Carrière s'ouvre sur ces offres : le joueur choisit son club (le premier n'est qu'un point de départ)
    _apply_version(save, setup)
    from Game import playbook_create
    playbook_create.new_game()                                    # les playbooks créés dans la partie précédente ne suivent pas
    save.update(start_year=year, playbook_setup=True)             # la création du playbook est proposée au début de la partie
    write_save(save)
    if start == "initial":                                       # départ « Draft initiale » : effectifs vides, 53 tours sans échanges
        from Game import initial_league
        save = initial_league.convert(save, progress)
    from Game import prospect_scouting
    prospect_scouting.inherited_scouting(save, progress)          # la classe de la première draft a déjà été suivie la saison passée
    from Game import delegation, versions
    if staff_step and modes.recruits_staff(save) and not delegation.is_delegated(save, "staff_recruiting"):         # GM, Coach ou GM + Coach : la partie commence par le recrutement du staff
        _open_staff_step()
    elif not modes.controls_gm(save):
        auto_offseason(save, progress)
    elif staff_step:
        versions.run(progress)                                    # ce que vous avez confié se joue tout de suite


def _apply_version(save, setup):
    """Version choisie à la création (Game/versions.py) : {"version", "delegation", "features"}. Sans choix, tout est à vous."""
    from Game import versions
    setup = setup or {}
    versions.apply(save, setup.get("version") or versions.DEFAULT, setup.get("delegation"), setup.get("features"))


def _open_staff_step():
    """Une partie lancée par le joueur (GM) commence par le recrutement de son staff : licenciements puis marché des coachs, avant la suite."""
    from Game import coach_hiring
    save = load_save()
    following = save["phase"]
    coach_hiring.start_market(save, poach=False)          # personne ne vient débaucher vos coachs avant même votre arrivée
    save["coach_market"]["next_phase"] = following
    save["phase"] = "coach_hiring"
    write_save(save)


STAGE_TEAM = "Patriots"          # équipe « porteuse » des presets d'étape ; l'équipe réellement jouée est choisie au lancement


def last_champion(tmpl_name):
    last = int(presets.get_meta(tmpl_name).get("year") or 0) - 1
    path = f"Games/{last}/super_bowl_result.csv"
    if os.path.exists(path):
        sb = pd.read_csv(path).iloc[0]
        return sb["Home"] if sb["Home_Score"] > sb["Away_Score"] else sb["Away"]
    return None


def build_stage(week, progress):
    """
    Prépare l'étape de départ des scénarios : intersaison prête (week = 0) ou saison déjà jouée jusqu'à `week` (preset « scenario_stage_w<week> »).
    Calcule et enregistre les équipes éligibles de chaque scénario de cette étape (Game/scenario_eligible.json). Retourne ces équipes.
    """
    from Game import scenarios
    tmpl_name = default_template()
    presets.restore(tmpl_name)
    champion = last_champion(tmpl_name)
    new_game(STAGE_TEAM, progress, tmpl_name)
    if week:
        fast_forward_to_week(week, progress)
    save = load_save()
    eligible = scenarios.compute_eligible(save, champion)
    if week:
        save["template"] = scenarios.stage_preset(week)
        save["scenario_build"] = scenarios.BUILD_VERSION
        write_save(save)
        presets.snapshot(scenarios.stage_preset(week), f"Scenarios: season by week {week}", save, kind="template")
    scenarios.save_eligible(eligible)
    return eligible


def fast_forward_to_week(week, progress):
    """
    Joue l'intersaison à votre place (re-signatures au prix demandé, free agency, draft par le staff, effectif corrigé) puis
    les `week` premières semaines : un scénario peut ainsi démarrer en pleine saison.
    """
    from Game import draft_api, offseason, season
    save = load_save()
    progress("Offseason automatic: re-signings...")
    for c in offseason.resign_candidates(save)["players"]:
        if not c["resigned"]:
            offseason.offer_resign(save, c["player_id"], int(c["ask"]), 3)
    save = load_save()
    offseason.finish_resign(save)
    save = load_save()
    progress("Automatic offseason: free agency...")
    offseason.finish_free_agency(save)
    save = load_save()
    draft_api.prepare_draft(save, progress)
    save = load_save()
    draft_api.sim_draft_rest(save)
    save = load_save()
    draft_api.finish_draft(save, progress)
    save = load_save()
    season.auto_fix_roster(save)
    save = load_save()
    season.start_season(save, progress)
    save = load_save()
    season.sim_weeks(save, week, progress)


def start_scenario(scenario, progress, mode=None, team=None, character=None, setup=None):
    """
    Démarre une partie de scénario avec une des équipes éligibles. Les scénarios en cours de saison restaurent un preset d'étape déjà joué
    (préparé par Game/make_base.py ; construit ici au premier lancement s'il manque) : aucune semaine n'est simulée.
    """
    from Game import scenarios
    if scenario not in scenarios.SCENARIOS or scenario == "standard":
        raise ValueError("Unknown scenario.")
    week = scenarios.stage_of(scenario)
    eligible = scenarios.load_eligible().get(scenario)
    stage = scenarios.stage_preset(week) if week else None
    if eligible is None or (stage and not presets.exists(stage)):
        progress("Scenario preparation (first time, 1 to 2 minutes)...")
        eligible = build_stage(week, progress).get(scenario, [])
    if team not in eligible:
        raise ValueError("This team is not eligible for this scenario.")
    if week:
        progress("Loading scenario...")
        save = presets.restore(stage)
        ensure_spread(progress)
        ensure_qb_weights()
        save.update({"team": team, "team_index": team_index(team), "patience": 70.0, "career": [], "fired": False, "template": stage})
        from Game import gm as gm_mod
        save["user_gm"] = gm_mod.new_user_gm()
    else:
        new_game(team, progress, default_template())
        save = load_save()
    scenarios.apply(save, scenario, progress)
    if scenario == "rebuild":
        scenarios.grant_top_pick(save)
    save["scenario_build"] = scenarios.BUILD_VERSION
    save["mode"] = mode if mode in modes.MODES else modes.DEFAULT
    from Game import profile
    profile.install(save, profile.build(save["mode"], character), save["mode"])           # fiches du personnage créé
    from Game import staff as staff_mod
    staff_mod.open_window(save)                       # on prend une équipe : le staff est modifiable dès le départ
    _apply_version(save, setup)
    write_save(save)
    from Game import delegation, versions
    if modes.recruits_staff(save) and save.get("phase") == "coach_hiring" and not delegation.is_delegated(save, "staff_recruiting"):
        _open_staff_step()                                # le staff se recrute avant tout (modes GM, Coach, GM + Coach)
    elif not modes.controls_gm(save) and save.get("phase") in ("coach_hiring", "resign"):
        auto_offseason(save, progress)
    else:
        versions.run(progress)
    return {"ok": True, "team": team}


def next_year(progress):
    save = load_save()
    if save.get("fired"):                                         # licencié et aucune offre prise : sans poste, l'IA tient le club (de nouvelles offres arrivent l'an prochain)
        from Game import job_market
        job_market.become_unemployed(save, "Fired by " + str(save.get("team")))
    year = save["year"] + 1
    ct_end = pd.read_csv("Rosters/contracts.csv")                    # économies de plafond de la saison : reportées
    save["cap_carry"] = carry_over(save["cap"], ct_end.groupby("Team")["Offer"].sum().to_dict(), save.get("cap_carry") or {},
                                   teams_info()["Team"].tolist())
    from Game import gm as gm_mod
    gm_mod.progress_user_gm(save)                                    # votre GM prend de l'expérience
    from Game import assistant_gm
    assistant_gm.advance_year(save)                                  # contrat de votre GM adjoint
    save.update(year=year, cap=salary_cap(year), phase="setup", draft=None, resign_log=[], log=[], staff_severance=0.0)
    write_save(save)
    _offseason_prelude(year, progress, save.get("team"), defer_hiring=True)
    save["market_ref"] = pd.read_csv("Rosters/roster_table.csv")["player"].tolist()
    ensure_economy(save)
    save["resigned"] = []
    from Game import memories, news_characters, stories
    memories.safe(stories.on_offseason, save)             # la dernière page de ceux qui se retirent
    memories.safe(news_characters.announce_legend, save)  # un coach emblématique arrive sur le marché
    from Game import coach_hiring
    coach_hiring.start_market(save)                       # d'abord le marché des coachs, ensuite les re-signatures
    save["phase"] = "coach_hiring"
    write_save(save)
    from Game import delegation
    if modes.recruits_staff(save):
        if delegation.is_delegated(save, "staff_recruiting"):         # recrutement délégué : le GM IA tient le marché
            if modes.controls_gm(save):
                from Game import versions
                versions.run(progress)                        # marché des coachs, puis tout ce que vous avez confié d'autre, jusqu'à votre première décision
            else:
                auto_offseason(save, progress)                # mode Coach : le GM IA fait aussi le reste de l'intersaison
        # sinon : le marché attend, vous recrutez (mode Coach : l'intersaison reprend à la fin du marché)
    elif not modes.controls_gm(save):
        auto_offseason(save, progress)


def _ensure_draft_capital(year):
    """Supprime les picks des années passées et crée ceux des années à venir s'ils manquent (3 ans d'avance)."""
    dc = pd.read_csv("Rosters/draft_capital.csv")
    dc = dc[(dc["Year"] >= year) & (dc["Year"] <= year + 2)]       # 3 drafts échangeables : la draft en cours + 2
    for y in range(year, year + 3):
        if (dc["Year"] == y).any():
            continue
        template = pd.read_csv("Rosters/draft_capital.csv")
        template = template[template["Year"] == template["Year"].max()].copy()
        template["Year"] = y
        template["Owner"] = template["Team"]
        template["Pick"] = 1000 * template["Round"]
        dc = pd.concat([dc, template], ignore_index=True)
    # avant la draft, aucun pick ne peut manquer : un instantané pris en pleine draft en a perdu (pick déjà utilisé),
    # l'ordre de sélection avait alors un trou et la simulation de la draft plantait. Le pick manquant revient à son équipe.
    teams, rounds = teams_info()["Team"].tolist(), sorted(dc["Round"].unique())
    have = set(zip(dc["Year"], dc["Team"], dc["Round"]))
    missing = [{"Team": t, "Round": int(r), "Year": int(y), "Owner": t, "Pick": 1000 * int(r), "Value": 0.0}
               for y in range(year, year + 3) for t in teams for r in rounds if (y, t, r) not in have]
    if missing:
        dc = pd.concat([dc, pd.DataFrame(missing)[dc.columns]], ignore_index=True)
    dc.to_csv("Rosters/draft_capital.csv", index=False)
