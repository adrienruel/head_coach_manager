"""
Saison : effectif valide, calendrier, simulation semaine par semaine, forme/blessures, prolongations, résultats.

Ce module fait partie de Game/engine.py (façade qui réexporte tout) : voir ce fichier pour la vue d'ensemble.
"""
import json
import os
import zlib
from contextlib import contextmanager
import numpy as np
import pandas as pd
from Players.add_fullbacks import roster_minimum as _roster_minimum      # ce fichier lu avec la ligne FB, même s'il date d'avant le poste
from Game import career, economy
from Game import stats as game_stats
from Game import player_status as PS
from Game import modes, trade_windows
from Game import roster_flags
from Game.core import purge_orphan_contracts, team_cap, team_caps, POSITIONS, load_flags, load_save, release_contract, ROSTER_LIMIT, _eval_for_team, _fmt, load_status, market, teams_info, write_flags, write_save, write_status


FILM_REVIEW_WEEKS, FILM_REVIEW = (5, 9, 13), 0.5          # autocritique des coordinateurs en cours de saison (film.renew), à moitié de ce qu'ils font l'été


def roster_issues(save):
    """Problèmes bloquants pour jouer la saison : taille de l'effectif et minimum par poste."""
    ti = save["team_index"]
    ratings = pd.read_csv("Players/all_players_ratings.csv")[["player_id", "position"]]
    rt = pd.read_csv("Rosters/roster_table.csv")
    flags = load_flags()
    mine = rt[rt["team"] == ti].merge(ratings, left_on="player", right_on="player_id")
    mine = mine[~mine["player"].isin([p for p, f in flags.items() if f in roster_flags.FLAGS])]        # IR et équipe d'entraînement exclus des 53
    minimum = _roster_minimum().set_index("position")
    issues = []
    payroll = float(pd.read_csv("Rosters/contracts.csv").query("Team == @ti")["Offer"].sum())
    if payroll > team_cap(save, ti):
        issues.append(f"Payroll ({payroll / 1e6:.1f} M$) over the cap ({save['cap'] / 1e6:.1f} M$) : cut, trade, or renegotiate.")
    if len(mine) > ROSTER_LIMIT:
        issues.append(f"Roster too large: {len(mine)} players, maximum {ROSTER_LIMIT}. Cut {len(mine) - ROSTER_LIMIT} player(s).")
    counts = mine["position"].value_counts()
    for p in POSITIONS:
        if counts.get(p, 0) < int(minimum.loc[p, "minimum"]):
            if counts.get(p, 0) >= int(minimum.loc[p, "for_ratings"]) and not ((ratings["position"] == p) & ~ratings["player_id"].isin(rt["player"])).any():
                continue                                     # plus aucun agent libre à ce poste dans la ligue : avec assez de titulaires, on joue quand même
            issues.append(f"Position {p} : {counts.get(p, 0)} player(s), minimum {int(minimum.loc[p, 'minimum'])}.")
    mine_ids = set(rt[rt["team"] == ti]["player"])
    return {"issues": issues, "size": int(len(mine)), "ir": sum(1 for p, f in flags.items() if f == "IR" and p in mine_ids),
            "ps": sum(1 for p, f in flags.items() if f == "PS" and p in mine_ids), "by_position": {p: int(counts.get(p, 0)) for p in POSITIONS},
            "minimum": {p: int(minimum.loc[p, "minimum"]) for p in POSITIONS}}


def enforce_cap(save, team_index, max_releases=25):
    """
    Ramène une équipe sous le plafond en coupant les joueurs les plus surpayés (remplaçants d'abord) : la masse salariale
    morte laissée par chaque coupure compte, donc il en faut parfois plusieurs. Retourne la liste des joueurs coupés.
    """
    cap = team_cap(save, team_index)
    released = []
    for _ in range(max_releases):
        ct = pd.read_csv("Rosters/contracts.csv")
        payroll = float(ct[ct["Team"] == team_index]["Offer"].sum())
        if payroll <= cap:
            break
        players = _roster_players(save)
        mine = players[(players["team"] == team_index) & ~players["player_id"].isin(released)]
        asks = market(save)
        salary = ct[ct["Team"] == team_index].drop_duplicates("Player").set_index("Player")["Offer"]
        mine = mine.assign(salary=mine["player_id"].map(salary), ask=mine["player_id"].map(asks))
        mine = mine[mine["salary"] > 1.2 * economy.min_salary(save["year"])]
        if mine.empty:
            break
        mine = mine.assign(overpaid=mine["salary"] - mine["ask"] - np.where(mine["starter"], 0.5 * mine["salary"], 0.0))
        victim = mine.sort_values("overpaid", ascending=False).iloc[0]["player_id"]
        release_contract(team_index, victim, save["year"])
        released.append(victim)
    return released


def _active_table(save):
    """Effectifs complets, sans vos joueurs sur la liste des blessés ou à l'entraînement : un poste où ils manquent doit être complété."""
    import Rosters.rosters_functions as rf
    rf.create_full_table()
    out = {p for p, f in load_flags().items() if f in roster_flags.FLAGS}
    full = pd.read_csv("Rosters/full_roster.csv")
    hidden = (full["Team"] == save["team"]) & full["player"].isin(out)
    if hidden.any():
        full[~hidden].to_csv("Rosters/full_roster.csv", index=False)


def auto_fix_roster(save):
    """
    Complète les postes manquants avec les meilleurs agents libres, coupe jusqu'à 53 joueurs et ramène la masse salariale sous le plafond.
    Les coupes pour le plafond peuvent vider un poste et les remplaçants coûtent un minimum : on recommence jusqu'à 6 fois.
    """
    import Rosters.rosters_functions as rf
    if save.get("initial_start") and not save.get("initial_capped") and not save.get("career"):      # partie déjà passée par une draft initiale, première saison pas commencée
        from Game import initial_league
        initial_league.fit_under_cap(save)
        write_save(save)
    _active_table(save)
    rf.fill_roster(save["team"])
    for _ in range(6):
        if roster_issues(save)["size"] > ROSTER_LIMIT:
            rf.create_full_table()
            rf.roster_cuts(ROSTER_LIMIT, save["team"], {p for p, f in load_flags().items() if f in roster_flags.FLAGS})      # les joueurs sur l'IR / à l'entraînement ne comptent pas dans les 53
        enforce_cap(save, save["team_index"])
        _active_table(save)
        rf.fill_roster(save["team"])                           # les coupes pour le plafond peuvent avoir vidé un poste
        if not roster_issues(save)["issues"]:
            break
    rf.create_full_table()


def ai_cutdown(save, progress=None):
    """Les équipes IA complètent leur effectif puis coupent jusqu'à 53 (les jeunes coupés vont à l'équipe d'entraînement).
    Retourne, par équipe, les joueurs coupés : [{team, cut: [{player_id, name, position, age, grade}]}] (idempotent : un second passage ne coupe plus personne)."""
    import Rosters.rosters_functions as rf
    rf.create_full_table()
    teams = teams_info()["Team"].tolist()
    ratings = pd.read_csv("Players/all_players_ratings.csv").drop_duplicates("player_id").set_index("player_id")
    report = []
    with rf.held_table():
        for i, t in enumerate(teams):
            if t == save["team"]:
                continue
            if progress:
                progress(f"AI Roster: {t} ({i + 1}/{len(teams)})")
            rf.fill_roster(t)
            table = pd.read_csv("Rosters/roster_table.csv")
            before = set(table[table["team"] == i]["player"])
            rf.roster_cuts(ROSTER_LIMIT, t)
            table = pd.read_csv("Rosters/roster_table.csv")
            after = set(table[table["team"] == i]["player"])
            _ai_practice_squad(i, before)
            cut = [p for p in before - after if p in ratings.index]
            if cut:
                report.append({"team": t, "cut": [{"player_id": p, "name": ratings.loc[p, "name"], "position": ratings.loc[p, "position"], "age": int(ratings.loc[p, "age"]),
                                                    "grade": float(ratings.loc[p, "grade"])} for p in sorted(cut, key=lambda p: -float(ratings.loc[p, "grade"]))]})
    return report


def _prepare_season(save, progress):
    """Effectifs IA complétés/réduits, calendrier généré, fichier de résultats vide."""
    import Games.generate_schedule as generate_schedule
    import Rosters.rosters_functions as rf
    from FootballEngine import film
    film.ensure_past()                                         # nouvelle partie : les coordinateurs d'expérience ont déjà un passé
    year = save["year"]
    from Game import udfa
    if udfa.is_open(save):                                     # vous n'avez pas fini les non-draftés : les équipes IA jouent les rondes qui restent
        udfa.finish(save)
    purge_orphan_contracts()                                   # contrats de joueurs disparus : ne comptent plus dans la masse salariale
    progress("AI teams complete their roster...")
    teams = teams_info()["Team"].tolist()
    ai_cutdown(save, progress)
    progress("Salary cap compliance...")
    for ti, t in enumerate(teams):
        if t != save["team"]:
            enforce_cap(save, ti)
    rf.create_full_table()
    for t in teams:                                            # les coupes pour le plafond peuvent vider un poste (3 RB minimum, etc.) : on le recomplète
        if t != save["team"]:
            rf.fill_roster(t)
    from Game import position_change
    position_change.balance_ai(save)                        # conversions de poste des équipes IA (rôles manquants)
    rf.create_full_table()
    from Game import team_mode
    team_mode.write_lineup_preferences(save)                  # les équipes en reconstruction préfèrent leurs jeunes pour leurs titulaires
    progress("Schedule...")
    generate_schedule.main(year)
    from Game import prime_time
    from Game import franchise_hof, memories, rivalries
    memories.safe(rivalries.on_season_start, save)             # rivalités entre coachs : anciens adjoints promus, vieux rivaux qui se retrouvent
    memories.safe(franchise_hof.close, save)                   # scrutin du Hall of Fame de la franchise resté ouvert : les fans décident
    if prime_time.enabled(save):
        prime_time.build(save)                                     # jour et créneau de chaque match, affiches de prime time
    os.makedirs(f"Games/{year}/GameLogs", exist_ok=True)
    pd.DataFrame(columns=["Home", "Away", "Home_Score", "Away_Score"]).to_csv(f"Games/{year}/season_results.csv", index=False)
    from Game import personas
    memories.safe(personas.on_contracts, save)                # fidèles et mercenaires
    memories.safe(memories.scan_contracts, save)              # nouveaux contrats du haut du marché : jugés dans leurs premières saisons


def _ai_practice_squad(team_index, before_ids):
    """Une équipe IA garde à l'équipe d'entraînement ses jeunes joueurs coupés (au lieu de les libérer)."""
    rt = pd.read_csv("Rosters/roster_table.csv")
    removed = before_ids - set(rt[rt["team"] == team_index]["player"])
    if not removed:
        return
    ratings = pd.read_csv("Players/all_players_ratings.csv").set_index("player_id")
    rows = [{"player_id": p, "exp": int(ratings.loc[p, "exp"]), "grade": float(ratings.loc[p, "grade"])} for p in removed if p in ratings.index]
    keep = roster_flags.ai_practice_squad(rows)
    if not keep:
        return
    ct = pd.read_csv("Rosters/contracts.csv")
    minimum = economy.min_salary(load_save()["year"])
    rt = pd.concat([rt, pd.DataFrame([[team_index, p, 1] for p in keep], columns=rt.columns)], ignore_index=True)
    ct = pd.concat([ct, pd.DataFrame([[team_index, p, int(minimum)] for p in keep], columns=ct.columns)], ignore_index=True)
    rt.to_csv("Rosters/roster_table.csv", index=False)
    ct.to_csv("Rosters/contracts.csv", index=False)
    flags = load_flags()
    flags.update({p: "PS" for p in keep})
    write_flags(flags)


def _roster_players(save):
    """Joueurs sous contrat avec équipe, poste, note réelle, durabilité, rôle (titulaire) et années de contrat."""
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    names = teams_info()["Team"].tolist()
    df = rt.merge(ratings[["player_id", "name", "position", "grade", "age", "durability"]], left_on="player", right_on="player_id")
    df["team_name"] = df["team"].map(lambda i: names[int(i)])
    df["years"] = df["contract"]
    df = df.sort_values("grade", ascending=False)
    rank = df.groupby(["team", "position"]).cumcount()
    df["starter"] = rank < df["position"].map(economy.STARTERS).fillna(1)
    return df


def preseason_carryover(save, status):
    """{joueur: semaines restantes} des blessures de présaison encore en cours (elles ne guérissent pas au coup d'envoi de la saison)."""
    hurt = {i["player_id"] for i in (save.get("injuries") or []) if i.get("preseason") and i.get("year", save.get("year")) == save.get("year")}
    return {p: int(w) for p, w in status.set_index("player_id")["injured_weeks"].fillna(0).items() if w > 0 and p in hurt}


def _init_season_status(save):
    """Début de saison : forme regroupée vers la moyenne, blessés guéris, tirage des refus de prolonger."""
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    players = _roster_players(save)
    status = PS.ensure(load_status(), ratings, list(players["player_id"]))
    carried = preseason_carryover(save, status)
    status = PS.new_season(status)
    for p, w in carried.items():                          # une blessure de présaison qui dure encore ne guérit pas par magie au coup d'envoi
        status.loc[status["player_id"] == p, "injured_weeks"] = w
    from Game import conduct
    conduct.new_season()                                  # suspensions purgées
    pos_rank = players.groupby("position")["grade"].rank(ascending=False, pct=True)
    cand = players.assign(grade_rank_fraction=pos_rank, team_win_pct=0.5)[["player_id", "years", "grade_rank_fraction", "team_win_pct"]]
    rng = np.random.default_rng(zlib.crc32(f"refusals-{save['year']}".encode()))
    status = PS.draw_refusals(status, cand, rng)
    write_status(status)
    from Game import chemistry
    chemistry.new_season()                                # moral : retour à moitié vers la normale (après l'écriture de l'état)


def roster_strength(save):
    """{indice d'équipe: rang de l'effectif titulaire dans la ligue, de 0 (le plus faible) à 1}."""
    players = _roster_players(save)
    starters = players[players["starter"]]
    imp = starters["position"].map({"QB": 3.0, "WR": 1.3, "RB": 0.9, "TE": 1.0, "OL": 1.2, "DL": 1.4, "LB": 1.1, "CB": 1.3, "S": 1.0, "K": 0.4, "P": 0.3}).fillna(1.0)
    return (starters.assign(w=starters["grade"] * imp).groupby("team")["w"].sum() / imp.groupby(starters["team"]).sum()).rank(pct=True)


def _set_owner_objective(save):
    """Objectif du propriétaire pour la saison : victoires attendues d'après la force de votre effectif dans la ligue."""
    strength = roster_strength(save)
    pct = float(strength.get(save.get("team_index"), 0.5)) if save.get("team_index") is not None else 0.5
    from Game import scenarios
    from Game import hype, memories
    from Game import skill_tree
    save["owner_expected"] = scenarios.owner_expected(save, career.expected_wins(pct) + (memories.safe(hype.expected_bonus, save) or 0.0) + skill_tree.expected_bonus(save))      # un rookie très attendu : on en veut un peu plus
    save["owner_strength"] = pct                                  # rang de l'effectif au départ : un coach mal entouré est jugé moins durement (career.roster_shield)
    from Game import goals
    memories.safe(goals.set_season, save, save["owner_expected"])
    if save.get("career_mode"):                                   # mode Carrière : objectifs personnels du coordinateur
        from Game import oc_career
        oc_career.start_season(save, save["owner_expected"])


def _fill_staff(save):
    """Postes laissés vacants dans votre staff au début de la saison : le club les pourvoit (le staff ne change plus en saison, et l'équipe la jouait sans head coach)."""
    if not save.get("team") or not os.path.exists("Coaches/team_coaches.csv") or not os.path.exists("Coaches/coaches.csv"):
        return
    from Coaches import coach_market
    from Game import coach_hiring, staff
    tc = pd.read_csv("Coaches/team_coaches.csv")
    if not set(coach_market.ALL_ROLES) - set(tc[tc["Team"] == save["team"]]["Position"]):
        return
    hires = coach_hiring.fill_vacancies(int(save["year"]), [save["team"]], np.random.default_rng(int(save["year"])))
    if not hires:
        return
    names = coach_hiring.load_all(int(save["year"]))[0].drop_duplicates("coach_id").set_index("coach_id")["name"]
    who = ", ".join(f"{names.get(h['coach_id'], 'a coach')} ({staff.ROLE_LABELS.get(h['role'], h['role'])})" for h in hires)
    save.setdefault("notices", []).append({"year": int(save["year"]), "week": 0, "text": f"Your staff had open jobs when the season started. The club filled them: {who}."})
    coach_hiring.refresh_scouting(int(save["year"]), reevaluate=os.path.exists("Teams/team_players_evaluation.csv"))


def start_season(save, progress):
    if not modes.handles(save, "roster"):
        auto_fix_roster(save)                         # mode Coach : le GM IA met l'effectif en règle
    issues = roster_issues(save)["issues"]
    if issues:
        raise ValueError("Invalid roster: " + " ".join(issues))
    from Game import preseason
    preseason.finish(save, progress)                              # étapes de pré-saison restantes (matchs compris), jouées automatiquement
    _prepare_season(save, progress)
    _fill_staff(save)
    from Game import scouting_api
    scouting_api.log_staff(save)                                  # staff of every team this season (history shown in scouting)
    from Game import playbook_learning
    progress("Training camps: base offense for each team...")
    playbook_learning.ai_camps(save)                              # IA (et votre équipe si vous n'avez pas fait votre camp)
    _init_season_status(save)
    _set_owner_objective(save)
    save.update(phase="season", week=0, regular_done=False)
    from Game import prospect_scouting
    prospect_scouting.prepare(save, progress)                     # la classe de la prochaine draft joue sa saison universitaire en même temps
    from Game import news
    news.on_season_start(save)                                    # actualités : article de début d'année sur les prospects (fil séparé)
    from Game import memories, moments, owner, rituals
    memories.safe(moments.expire, save, True)                     # les questions de l'intersaison n'attendent plus
    memories.safe(owner.introduce, save)                          # ce que veut votre propriétaire
    memories.safe(rituals.on_season_start, save)                  # l'équipe vote pour ses capitaines
    from Game import stories
    memories.safe(stories.on_season_start, save)                  # non-draftés, changements d'équipe, confiance gagnée
    from Game import power_rankings
    memories.safe(power_rankings.update, save)                    # premier classement de la presse, la présaison finie
    write_save(save)


def match_workers():
    """Processus de match en parallèle : au-delà de 12, la mémoire (fichier de pagination) peut saturer et faire échouer un match (MemoryError). MATCH_WORKERS : fixé par
    Game/health_leagues.py quand plusieurs ligues se partagent la machine."""
    return max(1, int(os.environ["MATCH_WORKERS"])) if os.environ.get("MATCH_WORKERS", "").isdigit() else max(2, min(12, (os.cpu_count() or 4) - 4))


MAX_WORKERS = match_workers()
_SHARED = {"pool": None}


@contextmanager
def shared_match_pool():
    """Garde les mêmes processus de match pendant tout le bloc (saison simulée d'un trait) : sous Windows, en démarrer une dizaine prend plusieurs secondes."""
    from concurrent.futures import ProcessPoolExecutor
    if _SHARED["pool"] is not None:
        yield _SHARED["pool"]
        return
    with ProcessPoolExecutor(max_workers=MAX_WORKERS) as pool:
        _SHARED["pool"] = pool
        try:
            yield pool
        finally:
            _SHARED["pool"] = None


@contextmanager
def match_pool():
    """Les processus partagés s'il y en a, sinon un groupe fermé à la sortie."""
    from concurrent.futures import ProcessPoolExecutor
    if _SHARED["pool"] is not None:
        yield _SHARED["pool"]
        return
    with ProcessPoolExecutor(max_workers=MAX_WORKERS) as pool:
        yield pool


def _schedule(year):
    return pd.read_csv(f"Games/{year}/schedule.csv").sort_values(["Week", "GameId"]).reset_index(drop=True)


def _write_game_roster(rested=()):
    """full_roster.csv pour la semaine : sans les joueurs blessés ou ménagés (sauf s'il n'y a pas de remplaçant au poste)."""
    import Rosters.rosters_functions as rf
    rf.create_full_table()
    status = load_status()
    if not len(status):
        return
    full = pd.read_csv("Rosters/full_roster.csv")
    from Game import conduct
    injured = set(status[status["injured_weeks"] > 0]["player_id"]) | {p for p, f in load_flags().items() if f in roster_flags.FLAGS} | set(conduct.suspended_weeks()) | set(rested)
    if not injured:
        return
    full["_out"] = full["player_id"].isin(injured)
    healthy = full[~full["_out"]].groupby(["Team", "position"]).size()
    healthy = healthy.to_dict()
    # on ne vide jamais un poste : un blessé reste dans l'effectif s'il est le dernier à son poste
    keep = [not out or healthy.get((t, p), 0) == 0 for out, t, p in zip(full["_out"], full["Team"], full["position"])]
    full[keep].drop(columns="_out").to_csv("Rosters/full_roster.csv", index=False)


def _week_contexts(rows):
    """{équipe: (z attaque, z défense)} d'après les scores de la semaine."""
    pf, pa = {}, {}
    for r in rows.itertuples():
        pf[r.Home], pa[r.Home] = r.Home_Score, r.Away_Score
        pf[r.Away], pa[r.Away] = r.Away_Score, r.Home_Score
    values = np.array(list(pf.values()), dtype=float)
    mean, std = values.mean(), max(values.std(), 5.0)
    return {t: ((pf[t] - mean) / std, -(pa[t] - mean) / std) for t in pf}


WEEK_HOOKS = []      # fonctions (save, semaine) exécutées après chaque semaine de matchs (ex. échanges entre équipes IA)


def _stats_path(year):
    return game_stats.season_path(year)


def season_stats(year):
    return game_stats.load_season(year)


def _collect_week_stats(save, week, game_ids, persist=True):
    """Lit les statistiques individuelles écrites par le moteur de match pour la semaine, les ajoute au fichier de saison (`persist` False : playoffs, les statistiques de la saison régulière ne changent pas)."""
    year = save["year"]
    frames = []
    for gid in game_ids:
        path = f"Games/{year}/GameLogs/{gid}_player_stats.csv"
        if os.path.exists(path):
            frames.append(pd.read_csv(path))
    if not frames:
        return pd.DataFrame(columns=["game_id", "player_id", "team", "name", "position"] + game_stats.COUNTING)
    week_stats = pd.concat(frames, ignore_index=True)
    week_stats["week"] = week
    if persist:
        existing = season_stats(year)
        if existing is None:
            week_stats.to_csv(_stats_path(year), index=False)
        elif list(existing.columns) == list(week_stats.columns) and list(existing.dtypes) == list(week_stats.dtypes):          # mêmes colonnes, mêmes types : on ajoute les lignes sans réécrire toute la saison
            week_stats.to_csv(_stats_path(year), mode="a", header=False, index=False)
        else:
            pd.concat([existing, week_stats], ignore_index=True).to_csv(_stats_path(year), index=False)
    return week_stats


def _match_injuries(year, game_ids):
    """Joueurs blessés pendant les matchs de la semaine (fichiers du nouveau moteur) ; None si aucun match n'a été joué avec lui."""
    import json
    found, hurt = False, {}
    for gid in game_ids:
        path = f"Games/{year}/GameLogs/{gid}_injuries.json"
        if os.path.exists(path):
            found = True
            with open(path, encoding="utf-8") as f:
                hurt.update({i["player_id"]: i if "weeks" in i else None for i in json.load(f)})
    return hurt if found else None


def _after_week(save, week, rows, game_ids=(), rested=(), playoffs=False):
    """Statistiques, forme, blessures, prix de prolongation et prolongations des équipes IA après une semaine de matchs.
    `playoffs` : une ronde de playoffs (numéro de semaine après la saison régulière) : blessures, usure, guérison, moral et apprentissage des équipes qui jouent, mais ni progression
    personnelle, ni équipes spéciales / situations, ni prolongations ou débauchages de l'IA (le calendrier de progression ne gagne pas de semaines de plus)."""
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    players = _roster_players(save)
    status = PS.ensure(load_status(), ratings, list(players["player_id"]))
    rng = np.random.default_rng(zlib.crc32(f"week-{save['year']}-{week}".encode()))
    asks = market(save, ratings)
    status = status.set_index("player_id")
    status["ask_prev"] = asks.reindex(status.index).values                  # prix avant la mise à jour (pour la tendance)
    status = status.reset_index()
    week_stats = _collect_week_stats(save, week, game_ids, persist=not playoffs)
    contexts = _week_contexts(rows)
    starters = players[players["starter"] & players["team_name"].isin(contexts) & ~players["player_id"].isin(rested)]
    measured = game_stats.week_performances(week_stats, starters)     # forme mesurée sur les vraies statistiques du match
    from Game import coaching
    staff = None
    if os.path.exists("Coaches/team_coaches.csv") and os.path.exists("Coaches/coaches.csv"):
        from Game import coach_hiring
        merged, team_staffs = coach_hiring.load_all(int(save["year"]))              # coachs, scout, physio
        staff = coaching.staff_profiles(team_staffs, merged)
    if save.get("team") and save.get("week_plan") and modes.runs_week(save):
        staff = dict(staff or {})
        staff[save["team"]] = coaching.with_week_plan(staff.get(save["team"]), save["week_plan"])      # plan de match et entraînements
    if save.get("team") and modes.runs_week(save) and not save.get("week_days") and (staff or {}).get(save["team"]):
        staff = dict(staff)
        staff[save["team"]] = {**staff[save["team"]], "training_intensity": 1.0}      # sans entraînement choisi, pas de risque en plus
    if save.get("team") and save.get("week_days") and modes.runs_week(save):
        from Game import week_days
        staff = dict(staff or {})
        staff[save["team"]] = {**(staff.get(save["team"]) or {"recovery": 1.0, "oc": 0.0, "dc": 0.0, "scheme_oc": "Custom", "scheme_dc": "Custom"}),
                               "training_intensity": week_days.training_intensity(save)}   # entraînements chargés
    if save.get("team"):                                  # calendrier jour par jour : la charge et le repos des créneaux règlent l'usure et le risque d'entraînement de votre équipe
        from Game import day_calendar
        staff = day_calendar.staff_with_wear(save, staff, day_calendar.week_wear(save, int(week)))
    building = bool((save.get("week_days") or {}).get("team_building")) and modes.controls_coach(save)      # décision d'entraînement : team building
    from Game import saturday
    boost = saturday.settle(save, rows) if modes.runs_week(save) else None      # samedi : conférence de presse et réunion d'équipe
    save.pop("week_days", None)                                        # la semaine repart de lundi
    from FootballEngine import season_tendencies
    match_injuries = _match_injuries(save["year"], game_ids)         # blessures survenues pendant les matchs (nouveau moteur) ou None
    season_tendencies.update(save["year"], game_ids)                  # scouting de la saison : tendances de chaque équipe
    if int(week) in FILM_REVIEW_WEEKS:                                # les coordinateurs revoient leurs propres habitudes et en changent
        from FootballEngine import film, roster
        from Game import playbook_learning
        changes = list(film.renew(roster.coach_table(), f"{save['year']}|{week}", FILM_REVIEW))
        playbook_learning.refresh_bases(save, {(team, side) for team, side, _, _ in changes})
        for team, side, name, new in changes:
            if team == save.get("team") and new:
                from Game import film_view, memories as _m
                what = ", ".join(film_view.label(k) + (" (his own design)" if k.startswith("custom:") else "") for k in new)
                save.setdefault("notices", []).append({"year": save["year"], "week": int(week), "text": f"Film room: opponents were reading {_m.nice(name)}. He is installing {what}. The players have to learn it."})
    touches = None
    if len(week_stats) and {"rush_att", "rec"} <= set(week_stats.columns):
        touches = (week_stats["rush_att"].fillna(0) + week_stats["rec"].fillna(0)).groupby(week_stats["player_id"]).sum().to_dict()      # charge du match
    st_snaps = None
    if len(week_stats) and "st_snaps" in week_stats.columns:
        st_snaps = week_stats["st_snaps"].fillna(0).groupby(week_stats["player_id"]).sum().to_dict()      # actions d'équipes spéciales du match
    rest_days = None
    try:                                                                # jeudi soir, lundi soir, bye : jours écoulés depuis le match précédent (récupération de l'usure)
        from Game import season_calendar
        rest_days = season_calendar.rest_days_for_week(int(save["year"]), int(week), _schedule(save["year"]))
    except (OSError, ValueError, KeyError, TypeError):
        rest_days = None
    if playoffs:                                                        # une ronde par semaine (le Super Bowl, deux semaines après les finales de conférence)
        from Game import day_calendar
        rest_days = {t: (14.0 if week - day_calendar.regular_weeks(save) == day_calendar.PLAYOFF_OFFSETS["super_bowl"] else 7.0) for t in contexts}
    status, injuries = PS.week_update(status, players.assign(team=players["team_name"]), contexts, rng, measured=measured, staff=staff,
                                      game_injuries=match_injuries, touches=touches, st_snaps=st_snaps, rested=set(rested), rest_days=rest_days)
    from Game import conduct as _conduct
    idle = (status["injured_weeks"].fillna(0) > 0) | status["player_id"].isin(_conduct.suspended_weeks())
    status["idle_weeks"] = (status["idle_weeks"].fillna(0.0) if "idle_weeks" in status.columns else 0.0) + idle.astype(float)   # rouille : lue par la progression
    from Game import injury_loss
    injury_loss.apply(injuries, rng)                       # séquelles durables des blessures graves (genou : vitesse, agilité...)
    save.setdefault("injuries", []).extend({"week": week, "year": int(save["year"]), **i} for i in injuries)
    from Game import news
    if not playoffs:
        from Game import memories, prime_time
        memories.safe(prime_time.on_week, save, week)       # affiches de prime time déplacées, soirées de la dernière semaine
        from Game import franchise_hof
        memories.safe(franchise_hof.on_week, save, week)                              # cérémonie de votre franchise à la mi-temps
        news.on_week(save, week)                            # actualités : mise à jour du big board toutes les 4 semaines (fil séparé, sans bloquer)
    write_status(status)
    flags = load_flags()                                   # les joueurs guéris quittent la liste des blessés
    hurt = status.set_index("player_id")["injured_weeks"].to_dict()
    ai_hurt = [{"player_id": p["player_id"], "team": p["team_name"], "injured_weeks": hurt.get(p["player_id"], 0), "grade": p["grade"]}
               for p in (players if modes.controls_gm(save) and not modes.handles(save, "roster") else players[players["team_name"] != save["team"]]).to_dict("records") if hurt.get(p["player_id"], 0) >= roster_flags.IR_MIN_WEEKS]
    new_ir = roster_flags.ai_ir_candidates(ai_hurt, flags)
    if new_ir:
        flags.update({p: "IR" for p in new_ir})              # les équipes IA utilisent aussi la liste des blessés
        write_flags(flags)
    healed = roster_flags.healed_on_ir(flags, status.set_index("player_id")["injured_weeks"].to_dict())
    if healed:
        write_flags({p: f for p, f in flags.items() if p not in healed})
    from Game import conduct
    events = conduct.week_update(save, week, players, rng)             # incidents de conduite, suspensions et renvois (tag troublemaker)
    cut = {e["player_id"] for e in events if e.get("cut")}
    if cut:
        players = players[~players["player_id"].isin(cut)]            # un joueur coupé ne peut plus prolonger ni être débauché
    _ai_replace_cuts(save, events, rng)
    if not playoffs and save.get("team") and modes.controls_gm(save) and not modes.handles(save, "roster") and roster_issues(save)["issues"]:
        auto_fix_roster(save)                                      # effectif confié au GM IA : un poste vidé par les blessures est complété
    from Game import chemistry, memories, rivalries
    stakes = memories.safe(rivalries.stakes, save, rows)                 # contre un rival, le résultat pèse plus lourd sur le moral
    from Game import traits
    traits.remember_teams(save, zip(players["player_id"], players["position"], players["team_name"]))
    mine = [g for g, h, a in zip(game_ids, rows["Home"], rows["Away"]) if save.get("team") in (h, a)]
    if mine:                                                             # vus sous vos yeux : votre effectif et l'adversaire
        where = dict(zip(players["player_id"], players["position"]))
        traits.observe(save, [(p, where[p]) for p in chemistry.snap_shares(save["year"], mine) if p in where])
    for text in chemistry.week_update(save, week, players, rows, injuries, staff, building, game_ids, boost, rested, stakes):      # moral, cohésion d'équipe, capitaines
        save.setdefault("notices", []).append({"year": save["year"], "week": int(week), "text": text})
    if not playoffs:
        _ai_extensions(save, players, status, rng)
        _ai_poach(save, players, rng)
    from Game import memories
    memories.safe(memories.on_games, save, week, rows, game_ids, playoffs)            # les rares moments dont on se souviendra
    memories.safe(rivalries.on_games, save, week, rows, game_ids, playoffs)           # bilan entre head coachs, épisodes de rivalité
    from Game import record_watch
    memories.safe(record_watch.on_week, save, week, playoffs)                         # paliers et records tombés, ou manqués de peu
    from Game import moments, owner, pressroom, rituals
    memories.safe(moments.expire, save)                                               # trop tard pour les questions de la semaine passée
    from Game import locker_life
    memories.safe(locker_life.on_week, save, week, players, staff, playoffs)          # réunion de crise, suffisance, ego : le vestiaire vit, un ou deux choix par mois
    memories.safe(pressroom.on_week, save, week, rows, game_ids, events, playoffs)    # match marquant, incident : la presse attend dans le couloir
    memories.safe(owner.introduce, save)                                              # partie en cours : le propriétaire se présente
    if not playoffs:
        memories.safe(rituals.on_week, save, week)                                    # dernier match à domicile d'un vétéran
    from Game import personas
    from Game import special_skills
    memories.safe(special_skills.on_week, save, week, players)                       # main de fer, meneurs d'hommes
    memories.safe(personas.on_week, save, week, players, injuries, events, [e for e in (memories.game_events(int(save["year"]), g) for g in game_ids) if e])     # réputations : les preuves de la semaine
    from Game import stories
    memories.safe(stories.on_week, save, week, players, injuries, rows, playoffs)    # un chapitre de plus dans l'histoire de quelques joueurs
    if not playoffs:
        memories.safe(stories.talk, save, week)                                      # l'un d'eux vient vous parler
    from Game import power_rankings
    memories.safe(power_rankings.update, save)                                       # classement de la presse, avec les blessés de la semaine
    from Game import playbook_learning
    playbook_learning.week_update(save, week, game_ids, teams=set(contexts) if playoffs else None)     # entraînement sur les jeux du meeting + snaps du match
    if playoffs:
        from Game import day_calendar
        day_calendar.close_cycle(save)                                 # le cycle d'entraînement de cette ronde est fermé (pas de progression personnelle en playoffs)
        return
    from Game import playing_time
    playing_time.on_week(save, week, game_ids)                        # temps de jeu (progression des jeunes) + paliers de croissance en saison
    from Game import training
    training.week_development(save, week)                             # entraînement personnel (l'autre part du temps d'entraînement)
    training.st_week(save)                                            # équipes spéciales : préparation de chaque équipe
    training.sit_week(save)                                           # football de situation : préparation de chaque équipe (attaque et défense)


def _ai_replace_cuts(save, events, rng):
    """
    Une équipe qui vient de couper un joueur après un incident signe un remplaçant au même poste : le meilleur agent libre que son GM
    juge fréquentable (caractère connu sous le seuil de refus), au prix du marché, si la marge salariale le permet (sinon au minimum).
    """
    cuts = [e for e in events if e.get("cut")]
    if not cuts:
        return
    from Game import conduct
    from Game.core import _commit
    from Game import free_agency as FA
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    names = teams_info()["Team"].tolist()
    char = conduct.CharacterView(save["year"], names)
    asks = market(save, ratings)
    caps = team_caps(save)
    payroll = ct.groupby("Team")["Offer"].sum().to_dict()
    taken = set(rt["player"])
    minimum = int(economy.min_salary(save["year"]))
    pos_of = ratings.set_index("player_id")["position"]
    pool = ratings[~ratings["player_id"].isin(taken)]
    for e in cuts:
        team = e["team"]
        if team == save.get("team") and modes.controls_gm(save):
            continue
        ti = names.index(team)
        pos = pos_of.get(e["player_id"])
        cands = pool[(pool["position"] == pos) & ~pool["player_id"].isin(taken)]
        cands = cands[[char.penalty(team, p) < conduct.RESIGN_REFUSAL and p != e["player_id"] for p in cands["player_id"]]]
        if cands.empty:
            continue
        room = caps[team] - payroll.get(ti, 0)
        cands = cands.assign(ask=cands["player_id"].map(asks))
        affordable = cands[cands["ask"] <= room]
        pick = (affordable if not affordable.empty else cands).sort_values("grade", ascending=False).iloc[0]
        price = int(max(minimum, round(float(pick["ask"]) if not affordable.empty else minimum, -3)))
        years = int(FA.contract_years(int(pick["age"]), rng))
        _commit(ti, pick["player_id"], price, years)
        taken.add(pick["player_id"])
        payroll[ti] = payroll.get(ti, 0) + price
        e["replacement"] = pick["name"]
        e["cut_text"] = f"{e.get('cut_text', '')} Backup signed: {pick['name']}."


def _ai_poach(save, players, rng):
    """Une équipe IA débauche parfois un bon joueur de votre équipe d'entraînement : il quitte l'équipe d'entraînement, sous contrat chez elle."""
    flags = load_flags()
    mine = players[(players["team_name"] == save["team"]) & players["player_id"].map(lambda p: flags.get(p) == "PS")]
    if mine.empty:
        return
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    by_pos = {pos: g["grade"].values for pos, g in ratings.groupby("position")}
    rows = [{"player_id": p["player_id"], "grade_fraction": float((by_pos[p["position"]] > p["grade"]).mean())} for _, p in mine.iterrows()]
    for pid in roster_flags.poach_candidates(rows, rng):
        names = teams_info()["Team"].tolist()
        others = [i for i, t in enumerate(names) if t != save["team"]]
        ti = int(rng.choice(others))
        from Game.core import _commit
        _commit(ti, pid, int(economy.min_salary(save["year"])), 2)
        write_flags({p: f for p, f in flags.items() if p != pid})
        name = mine[mine["player_id"] == pid].iloc[0]["name"]
        save.setdefault("notices", []).append({"year": save["year"], "week": int(save.get("week", 0)),
                                               "text": f"{name} (training team) was poached by the {names[ti]}."})


def _ai_extensions(save, players, status, rng):
    """Chaque semaine, des joueurs d'équipes IA en dernière année (qui ne refusent pas) prolongent à leur prix du moment."""
    ai = players if not modes.handles(save, "contracts") else players[players["team_name"] != save["team"]]     # mode Coach : un GM IA prolonge aussi les vôtres
    chosen = PS.ai_extension_candidates(ai, status, rng)
    if chosen:
        from Game import conduct
        char = conduct.CharacterView(save["year"], teams_info()["Team"].tolist())
        owner = players.drop_duplicates("player_id").set_index("player_id")["team_name"]
        chosen = [p for p in chosen if char.penalty(owner.get(p), p) < conduct.RESIGN_REFUSAL]     # pas de prolongation pour un joueur à problèmes connu
    if not chosen:
        return
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    asks = market(save, ratings)
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    payroll = ct.groupby("Team")["Offer"].sum().to_dict()
    from Game import cap_plan, gm
    caps = cap_plan.limits(save, team_caps(save))
    neg_factors = gm.negotiation_factors()
    by_id = players.set_index("player_id")
    for pid in chosen:
        ti = int(by_id.loc[pid, "team"])
        old = float(ct[ct["Player"] == pid]["Offer"].iloc[0]) if (ct["Player"] == pid).any() else 0.0
        new = float(asks[pid]) * rng.uniform(0.97, 1.05) * neg_factors.get(by_id.loc[pid, "team_name"], 1.0)   # le GM négocie la prolongation
        if payroll.get(ti, 0) - old + new > caps[teams_info()["Team"].tolist()[ti]]:
            continue
        years = PS.extension_years(int(by_id.loc[pid, "age"]), rng)
        rt.loc[rt["player"] == pid, "contract"] = years
        ct.loc[ct["Player"] == pid, "Offer"] = int(round(new, -3))
        payroll[ti] = payroll.get(ti, 0) - old + new
    rt.to_csv("Rosters/roster_table.csv", index=False)
    ct.to_csv("Rosters/contracts.csv", index=False)


def _kept_lineup(save):
    """Postes dont la composition reste la vôtre (mode Carrière : le côté du ballon d'un coordinateur) ; vide sinon."""
    if modes.mode_of(save) != "career":
        return None
    from Game import oc_career
    return oc_career.lineup_positions(save) if (modes.can_plan(save, "offense") or modes.can_plan(save, "defense")) else None


def _reset_user_depth(save, keep=None):
    """Retire votre composition personnalisée : l'IA aligne les meilleurs titulaires (mode Carrière : l'attaque d'un coordinateur offensif reste la sienne)."""
    path = "Rosters/depth_chart.csv"
    if os.path.exists(path):
        depth = pd.read_csv(path)
        mine = depth["team"] == save["team"]
        if mine.any():
            from Game import oc_career
            kept = mine & depth["position"].isin(keep) if keep else mine & False
            depth[~mine | kept].to_csv(path, index=False)


def _rest_plan(save, year, week, last_week, sched, results):
    """Titulaires ménagés cette semaine par les équipes déjà qualifiées (saison régulière, dernières semaines). Journalisé dans Games/{year}/rested.csv."""
    from Game import rest_starters
    if last_week - week >= rest_starters.LAST_WEEKS:
        return set()
    info = teams_info()
    statuses = rest_starters.clinch_status(results, sched, dict(zip(info["Team"], info["Conference"])), week)
    players = _roster_players(save)
    starters = players[players["starter"]]
    status = load_status()
    wear = dict(zip(status["player_id"], status["wear"].fillna(0.0))) if "wear" in status.columns else {}
    mine = [save["team"]] if save.get("team") and modes.sets_lineup(save) else []      # le joueur compose lui-même son équipe
    aggressiveness = {}
    try:
        from Game import coach_hiring, coaching
        merged, team_staffs = coach_hiring.load_all(int(year))
        aggressiveness = {t: p.get("hc_aggressiveness", 50.0) / 100.0 for t, p in coaching.staff_profiles(team_staffs, merged).items()}
    except (OSError, KeyError, ValueError):
        pass                                                   # pas de staff : tous les coachs au même niveau
    rested = rest_starters.plan(year, week, last_week, statuses, starters, wear, aggressiveness, skip_teams=mine)
    if rested:
        team_of = dict(zip(starters["player_id"], starters["team_name"]))
        log = pd.DataFrame({"Week": week, "Team": [team_of[p] for p in rested], "player_id": list(rested), "Status": [statuses[team_of[p]] for p in rested]})
        path = f"Games/{year}/rested.csv"
        log.to_csv(path, mode="a", header=not os.path.exists(path), index=False)
    return rested


def _dead_season_plan(save, year, week, sched, results):
    """Équipes hors course : préférence « jeunes » pour leur composition et QB vétéran remplacé par le jeune (voir Game/dead_season.py)."""
    from Game import dead_season
    from FootballEngine import roster as R
    info = teams_info()
    dead = dead_season.dead_teams(results, sched, dict(zip(info["Team"], info["Conference"])), week)
    mine = [save["team"]] if save.get("team") and modes.sets_lineup(save) else []      # le joueur compose lui-même son équipe
    dead = {t: k for t, k in dead.items() if t not in mine}
    known = set(save.get("dead_teams") or [])
    if set(dead) - known:                                       # nouvelles équipes mortes : leur préférence de composition passe aux jeunes
        youth = R.team_youth()
        youth.update({t: dead_season.DEAD_YOUTH for t in dead})
        pd.DataFrame({"Team": list(youth), "youth": list(youth.values())}).to_csv(R.YOUTH_PATH, index=False)
    save["dead_teams"] = sorted(known | set(dead))
    dead = {t: dead.get(t, "dead") for t in save["dead_teams"]}   # définitif pour la saison
    if not dead:
        return set()
    players = _roster_players(save)
    status = load_status()
    injured = set(status[status["injured_weeks"] > 0]["player_id"]) if len(status) else set()
    return dead_season.plan(year, week, dead, players, injured)


def sim_weeks(save, weeks, progress):
    """Simule `weeks` semaines (ou 'regular' = jusqu'à la fin de la saison régulière). Calcule classement et seeding à la fin."""
    from concurrent.futures import as_completed
    import Games.play_season as ps
    from FootballEngine import knowledge
    if save.get("phase") != "season":
        raise ValueError("The season has not started.")
    year = save["year"]
    from Game import deadline_day
    deadline_day.finish(save)                         # on quitte la fenêtre : les derniers échanges de la deadline tombent maintenant
    os.makedirs(f"Games/{year}/GameLogs", exist_ok=True)
    from Game import strategy_perks
    strategy_perks.refresh(save)                       # arbres de stratégie des head coachs, lus par les plans de la semaine
    if not modes.sets_lineup(save):
        _reset_user_depth(save, keep=_kept_lineup(save))      # mode GM : le coach IA fait la composition
    sched = _schedule(year)
    last_week = int(sched["Week"].max())
    done_week = int(save.get("week", 0))
    if done_week >= last_week:
        raise ValueError("The regular season is over: simulate the playoffs.")
    target, stopped = trade_windows.sim_target(done_week, weeks, last_week)
    results = pd.read_csv(f"Games/{year}/season_results.csv")
    with match_pool() as pool:           # un seul groupe de processus pour toutes les semaines : démarrer ~16 processus (import de pandas...) à chaque semaine coûtait cher
        for week in range(done_week + 1, target + 1):
            progress(f"Week {week}/{last_week}...")
            games = sched[sched["Week"] == week]
            rested = _rest_plan(save, year, week, last_week, sched, results)
            rested |= _dead_season_plan(save, year, week, sched, results)
            from Game import record_watch
            rested |= record_watch.held_out(save, week)               # votre joueur ménagé au dernier match
            _write_game_roster(rested)                # les joueurs blessés ou ménagés ne jouent pas cette semaine
            out, known = {}, knowledge.written_mastery()
            futures = {pool.submit(ps._simulate_single_game, r["Home"], r["Away"], year, r["GameId"], known=known): idx
                       for idx, r in games.iterrows()}
            for fut in as_completed(futures):
                out[futures[fut]] = fut.result()
            rows = pd.DataFrame([out[i] for i in sorted(out)], columns=results.columns)
            results = pd.concat([results, rows], ignore_index=True)
            results.to_csv(f"Games/{year}/season_results.csv", index=False)
            save["week"] = week
            _after_week(save, week, rows, games["GameId"].tolist(), rested)
            for hook in WEEK_HOOKS:
                hook(save, week)
            write_save(save)
    import Rosters.rosters_functions as rf
    rf.create_full_table()                         # effectifs complets pour le reste du jeu (blessés inclus)
    if stopped:
        progress(f"Stop before week {target + 1} : last trade window before the deadline.")
    if save["week"] >= last_week:
        progress("Standings and playoff seeding...")
        ps.compute_standings(year)
        ps.compute_playoffs_seeding(year)
        save["regular_done"] = True
        from Game import career_points
        career_points.award(save, "regular")          # votre salaire se convertit en points de progression (palier : fin de saison régulière)
        write_save(save)


def until_options(save):
    """Cibles proposées par « Simuler jusqu'à... » : [{id, label}] selon l'étape (saison régulière : deadline, bye, une semaine précise, fin ; playoffs : avant une ronde)."""
    import Games.play_season as ps
    if save.get("phase") != "season":
        return []
    year = save["year"]
    out = []
    if save.get("regular_done"):
        nxt = ps.next_playoff_round(year)
        keys = [k for k, _, _ in ps.PLAYOFF_ROUNDS]
        if nxt is not None:
            for key, label, _ in ps.PLAYOFF_ROUNDS[keys.index(nxt[0]) + 1:]:
                out.append({"id": f"round:{key}", "label": f"Before the {label}" + (" (Pro Bowl week)" if key == "super_bowl" and save.get("pro_bowl", True) else "")})
        return out
    sched = _schedule(year)
    last_week, done = int(sched["Week"].max()), int(save.get("week", 0))
    window = trade_windows.TRADE_DEADLINE_WEEK - 1
    if done < window:
        out.append({"id": "deadline", "label": f"Last trade window (before week {trade_windows.TRADE_DEADLINE_WEEK})"})
    team = save.get("team")
    playing = set(sched[(sched["Home"] == team) | (sched["Away"] == team)]["Week"].astype(int)) if team else set()
    bye = next((w for w in range(done + 1, last_week + 1) if team and w not in playing), None)
    if bye is not None and bye > done + 1:
        out.append({"id": "bye", "label": f"Your bye week (week {bye}, played up to the week before)"})
    for w in range(done + 2, last_week):
        out.append({"id": f"week:{w}", "label": f"End of week {w}"})
    out.append({"id": "regular", "label": "End of regular season"})
    return out


def _playoff_wins(year, team):
    """Matchs de playoffs gagnés par cette équipe cette saison (une tête de série exemptée puis battue n'en a aucun)."""
    n = 0
    for name in ("wildcard_round_results", "divisional_round_results", "conference_round_results", "super_bowl_result"):
        path = f"Games/{year}/{name}.csv"
        if os.path.exists(path):
            n += sum(team == (r.Home if r.Home_Score > r.Away_Score else r.Away) for r in pd.read_csv(path).itertuples())
    return int(n)


def sim_until(save, until, progress):
    """Simule jusqu'à une cible de until_options : 'deadline', 'bye', 'week:N', 'regular' ou 'round:<ronde>' (playoffs : s'arrête avant cette ronde)."""
    import Games.play_season as ps
    if save.get("phase") != "season":
        raise ValueError("The season has not started.")
    if str(until) not in {o["id"] for o in until_options(save)}:
        raise ValueError("This target is no longer available.")
    until = str(until)
    if until.startswith("round:"):
        target = until.split(":", 1)[1]
        year = save["year"]
        while True:
            nxt = ps.next_playoff_round(year)
            if nxt is None or nxt[0] == target:
                break
            sim_playoffs(save, progress, one_round=True)
            save = load_save()
        return
    sched = _schedule(save["year"])
    done = int(save.get("week", 0))
    if until == "deadline":
        weeks = trade_windows.TRADE_DEADLINE_WEEK - 1 - done
    elif until == "bye":
        team = save["team"]
        playing = set(sched[(sched["Home"] == team) | (sched["Away"] == team)]["Week"].astype(int))
        weeks = next(w for w in range(done + 1, int(sched["Week"].max()) + 1) if w not in playing) - 1 - done
    elif until == "regular":
        weeks = "regular"
    else:
        weeks = int(until.split(":", 1)[1]) - done
    if weeks != "regular" and weeks < 1:
        raise ValueError("Already there: the next game is the one right after.")
    sim_weeks(save, weeks, progress)


def sim_playoffs(save, progress, one_round=False):
    """Joue les playoffs (ou seulement la prochaine ronde) ; après le Super Bowl : trophées, verdict du propriétaire, fin de saison."""
    import Games.play_season as ps
    if not save.get("regular_done"):
        raise ValueError("Finish the regular season first.")
    year = save["year"]
    rounds = {"wildcard": ps.play_wildcard_round, "divisional": ps.play_divisional_round,
              "conference": ps.play_conference_championships, "super_bowl": ps.play_super_bowl}
    results = {"wildcard": "wildcard_round_results", "divisional": "divisional_round_results", "conference": "conference_round_results", "super_bowl": "super_bowl_result"}
    last_week = int(_schedule(year)["Week"].max())
    from Game import day_calendar
    while True:
        nxt = ps.next_playoff_round(year)
        if nxt is None:
            break
        key, label, games = nxt
        progress(f"Playoffs: {label}...")
        from Game import memories, skill_tree, strategy_perks
        memories.safe(strategy_perks.refresh, save)                              # arbres de stratégie : compétences coupées ou changement de club depuis la dernière semaine
        if key == "wildcard" and save.get("team") and _team_playoff_seed(year, save["team"]):
            memories.safe(skill_tree.on_playoffs, save)                          # January Voice : le vestiaire se lève avec vous
        if key == "super_bowl" and save.get("team"):
            from Game import pro_bowl
            memories.safe(pro_bowl.before_super_bowl, save, progress)            # la semaine libre avant le Super Bowl : joué par les staffs si personne ne l'a dirigé
        _write_game_roster(set())                        # les blessés et suspendus ne jouent pas (la liste ne bougeait plus depuis la fin de la saison régulière)
        ps.MATCH_POOL.update(pool=_SHARED["pool"], workers=min(MAX_WORKERS, len(games)))
        rounds[key](year)
        rows = pd.read_csv(f"Games/{year}/{results[key]}.csv")
        _after_week(save, last_week + day_calendar.PLAYOFF_OFFSETS[key], rows, [gid for _, _, gid in games], (), playoffs=True)      # blessures, usure, moral : comme une semaine de saison
        write_save(save)
        if one_round:
            break
    if ps.next_playoff_round(year) is None:
        compute_awards(save)
        evaluate_owner(save)
        from Game import career_points
        career_points.award(save, "playoffs")         # palier : fin des playoffs
        save["phase"] = "season_done"
        write_save(save)


def set_week_plan(save, practice, plan):
    """Plan de la semaine (valable jusqu'à nouveau choix) : entraînements du mardi au vendredi et plan de match du lundi."""
    from Game import coaching
    if save.get("phase") != "season" or save.get("regular_done"):
        raise ValueError("The weekly plan is set during the regular season.")
    if practice not in coaching.PRACTICE or plan not in coaching.GAME_PLANS:
        raise ValueError("Unknown plan.")
    save["week_plan"] = {"practice": practice, "plan": plan}
    write_save(save)
    return {"ok": True, **save["week_plan"]}


def extensions_open(save):
    return save.get("phase") == "season" and not save.get("regular_done")


def extension_list(save):
    """Vos joueurs avec leur prix de prolongation du moment (selon forme et santé), sa tendance et leur disposition à prolonger."""
    if not extensions_open(save):
        return {"open": False, "players": [], "reason": "Extensions are negotiated during the regular season."}
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    players = _roster_players(save)
    mine = players[players["team"] == save["team_index"]]
    status = PS.ensure(load_status(), ratings, list(mine["player_id"])).set_index("player_id")
    asks = market(save, ratings)
    ct = pd.read_csv("Rosters/contracts.csv").drop_duplicates("Player").set_index("Player")["Offer"]
    ev = _eval_for_team(save["team"])
    rows = []
    for _, p in mine.iterrows():
        pid = p["player_id"]
        st = status.loc[pid]
        ask = float(asks[pid])
        prev = st["ask_prev"]
        rows.append({"player_id": pid, "name": p["name"], "position": p["position"], "age": int(p["age"]),
                     "grade": round(float(ev["Grade"].get(pid, p["grade"])), 1), "years": int(p["years"]),
                     "salary": float(ct.get(pid, 0)), "ask": ask, "trend": None if pd.isna(prev) else float(ask - prev),
                     "production": round(float(st["production"]), 1), "games": int(st["games"]),
                     "injured_weeks": int(st["injured_weeks"]), "refuses": bool(st["refuses_extension"])})
    from Game.offseason import suggested_guarantees
    from Game import resign_negotiation as RN
    sug = suggested_guarantees(save, ratings, [r["player_id"] for r in rows], asks)
    for r in rows:
        r["guarantee"] = sug.get(r["player_id"])
        r.update({k: v for k, v in RN.view(save, "ext:" + str(r["player_id"])).items() if k in ("irritation", "mood", "walked")})
    rows.sort(key=lambda r: (r["years"], -r["ask"]))
    return {"open": True, "week": int(save.get("week", 0)), "players": rows}


def extend_player(save, player_id, salary, years, guarantee=None):
    if not extensions_open(save):
        raise ValueError("Extensions are negotiated during the regular season.")
    ti = save["team_index"]
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    if not ((rt["team"] == ti) & (rt["player"] == player_id)).any():
        raise ValueError("This player is not on your roster.")
    salary, years = int(salary), int(years)
    if not 1 <= years <= 5:
        raise ValueError("Duration between 1 and 5 years.")
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    status = PS.ensure(load_status(), ratings, [player_id])
    st = status[status["player_id"] == player_id].iloc[0]
    ask = float(market(save, ratings)[player_id])
    from Game import gm as gm_mod
    from Game.offseason import _offer_guarantee
    g, credit = _offer_guarantee(save, ratings, player_id, guarantee, years)
    from Game import resign_negotiation as RN
    key = "ext:" + str(player_id)                                  # la patience d'une prolongation en saison est distincte de celle de la re-signature
    if RN.walked(save, key):
        return {"accepted": False, "ask": ask, "walked": True, **RN.view(save, key),
                "reason": "He has had enough of the negotiation: no more talks about an extension this season."}
    target = ask * gm_mod.user_negotiation_factor(save, player_id)
    ok, why = PS.extension_decision(target, salary * credit, bool(st["refuses_extension"]))
    if not ok:
        from FootballEngine import knowledge
        needed = target * (PS.PERSUASION_PREMIUM if st["refuses_extension"] else 0.98)
        irritation, gained, quit_ = RN.refuse(save, key, 1.0 - salary * credit / needed, knowledge.loyalty(str(player_id)))
        write_save(save)
        tail = " He walks away from the table: no more talks this season." if quit_ else f" His patience drops (+{gained:.0f}): {RN.mood(irritation).lower()}."
        return {"accepted": False, "ask": ask, "reason": f"Player {why}.{tail}", "walked": quit_, "gain": gained, **RN.view(save, key)}
    old = float(ct[ct["Player"] == player_id]["Offer"].sum())
    payroll = float(ct[ct["Team"] == ti]["Offer"].sum())
    if payroll - old + salary > team_cap(save, ti):
        return {"accepted": False, "ask": ask, "reason": "The new payroll would exceed the cap."}
    rt.loc[rt["player"] == player_id, "contract"] = years
    ct.loc[ct["Player"] == player_id, "Offer"] = salary
    rt.to_csv("Rosters/roster_table.csv", index=False)
    ct.to_csv("Rosters/contracts.csv", index=False)
    from Game import guarantees
    guarantees.set_many({player_id: g})
    status.loc[status["player_id"] == player_id, "refuses_extension"] = False
    write_status(status)
    return {"accepted": True, "ask": ask}


def play_season(save, progress):
    """Toute la saison d'un coup (régulière + playoffs), depuis l'avant-saison ou en cours de route."""
    if save["phase"] == "preseason":
        start_season(save, progress)
    while not save.get("regular_done"):       # une simulation groupée s'arrête avant la dernière fenêtre d'échanges : on enchaîne
        sim_weeks(save, "regular", progress)
    sim_playoffs(save, progress)


def _team_playoff_seed(year, team):
    path = f"Games/{year}/playoffs_seeding.csv"
    return os.path.exists(path) and team in set(pd.read_csv(path)["Team"])


def _team_playoff_stage(year, team):
    """Parcours de `team` en playoffs d'après les fichiers de résultats de la saison."""
    base = f"Games/{year}"
    seeding = pd.read_csv(f"{base}/playoffs_seeding.csv") if os.path.exists(f"{base}/playoffs_seeding.csv") else pd.DataFrame(columns=["Team"])
    if team not in set(seeding["Team"]):
        return career.playoff_stage(False, 0)
    won = 0
    for name in ("wildcard_round_results", "divisional_round_results", "conference_round_results"):
        path = f"{base}/{name}.csv"
        if not os.path.exists(path):
            break
        games = pd.read_csv(path)
        games = games[(games["Home"] == team) | (games["Away"] == team)]
        if games.empty and name.startswith("wildcard"):
            won += 1                                           # tête de série n°1 : exemptée du premier tour, elle est déjà au suivant
            continue
        if games.empty:
            break
        g = games.iloc[0]
        winner = g["Home"] if g["Home_Score"] > g["Away_Score"] else g["Away"]
        if winner != team:
            return career.playoff_stage(True, won)
        won += 1
    sb = pd.read_csv(f"{base}/super_bowl_result.csv").iloc[0]
    if team in (sb["Home"], sb["Away"]):
        champion = (sb["Home"] if sb["Home_Score"] > sb["Away_Score"] else sb["Away"]) == team
        return career.playoff_stage(True, won, lost_final=not champion, champion=champion)
    return career.playoff_stage(True, won)


def _hc_vacancies(year, team):
    """Équipes dont le head coach est le plus menacé (pires bilans de la saison) : elles recrutent un nouveau head coach."""
    standings = pd.read_csv(f"Games/{year}/season_standings.csv").set_index("Team")
    return [t for t in standings["Wins"].sort_values().index[:8] if t != team]


def evaluate_owner(save):
    """Verdict du propriétaire en fin de saison : patience, historique de carrière, licenciement éventuel."""
    year, team = save["year"], save.get("team")
    if not team:
        return None
    standings = pd.read_csv(f"Games/{year}/season_standings.csv").set_index("Team")
    if save.get("unemployed"):                                    # sans poste : pas de verdict, mais de nouvelles offres chaque année
        from Game import job_market
        rng = np.random.default_rng(zlib.crc32(f"jobs-{year}".encode()))
        if save.get("career_mode"):                               # mode Carrière : la réputation s'érode sans poste ; offres de coordinateur ou de head coach selon votre rang
            from Game import oc_career
            st = save["career_mode"]
            st["reputation"] = max(0.0, st["reputation"] - job_market.UNEMPLOYED_REP_LOSS)
            st["offers"] = oc_career.make_offers(st, standings["Wins"].to_dict(), team, rng, year, _hc_vacancies(year, team))
            for o in st["offers"]:
                o["options"] = job_market.options(o["salary"])
        else:
            job_market.after_season(save, standings["Wins"].to_dict(), rng, _hc_vacancies(year, team))
        return None
    wins, losses = int(standings.loc[team, "Wins"]), int(standings.loc[team, "Losses"])
    stage = _team_playoff_stage(year, team)
    expected = float(save.get("owner_expected", 8.0))
    before = float(save.get("patience", career.START_PATIENCE))
    cap = float(save["cap"])
    fin = save.setdefault("finance", {"popularity": career.START_POPULARITY})
    fin["popularity"] = career.update_popularity(fin.get("popularity", career.START_POPULARITY), wins, stage)
    ct = pd.read_csv("Rosters/contracts.csv")
    payroll = float(ct[ct["Team"] == save["team_index"]]["Offer"].sum())
    staff_pay = 0.0
    if os.path.exists("Coaches/team_coaches.csv"):
        tcs = pd.read_csv("Coaches/team_coaches.csv")
        staff_pay = float(tcs[tcs["Team"] == team]["salary"].sum()) if "salary" in tcs.columns else 0.0
    from Game import assistant_gm
    staff_pay += assistant_gm.payroll(save)                       # GM adjoint
    money = career.season_finances(cap, fin["popularity"], stage, payroll, staff_pay)
    fin.update({k: round(v) for k, v in money.items()})
    from Game import modes, scenarios
    sc_before = (save.get("scenario") or {}).get("done")
    scenarios.after_season(save, {"stage": stage})
    sc_after = (save.get("scenario") or {}).get("done")
    result = sc_after if sc_before is None and sc_after in ("won", "lost") else None           # l'objectif vient d'être atteint ou manqué
    after, detail = career.season_patience(before, wins, expected, stage, modes.mode_of(save), money["profit"], cap, fin["popularity"], result, strength=save.get("owner_strength"))
    from Game import memories, owner, rivalries
    fancy = memories.safe(owner.delta, save) or 0.0             # sa lubie : stars, jeunesse, économies ou spectacle
    detail["whim"] = round(fancy, 1)
    grudge = memories.safe(rivalries.owner_delta, save) or 0.0  # vos matchs contre un rival : le propriétaire aussi les regarde
    detail["rivals"] = round(grudge, 1)
    from Game import goals
    judged, bonus = memories.safe(goals.on_season_end, save, year, team, stage) or ([], 0.0)     # ses objectifs de la saison (les victoires comptent déjà plus haut)
    detail["goals"] = round(bonus, 1)
    after = float(np.clip(after + grudge + fancy + bonus, 0.0, 100.0))
    after = career.keep_job(before, after, save.get("owner_strength"), modes.mode_of(save))
    after = scenarios.protected_patience(save, after)           # « Rebuild » : propriétaire à la patience maximale pendant 3 saisons
    entry = {"year": year, "team": team, "wins": wins, "losses": losses, "expected": round(expected, 1), "stage": stage,
             "patience_before": round(before), "patience": round(after), "verdict": career.verdict(after),
             "popularity": round(fin["popularity"]), "profit": fin["profit"], "detail": detail, "scenario_result": result, "goals": judged, "playoff_wins": _playoff_wins(year, team)}
    save["patience"] = after
    save.setdefault("career", []).append(entry)
    save["fired"] = career.is_fired(after)
    rng = np.random.default_rng(zlib.crc32(f"jobs-{year}".encode()))
    if save.get("career_mode"):                                   # mode Carrière : réputation, promotion, offres d'autres clubs
        from Game import oc_career
        entry["career"] = oc_career.after_season(save, year, wins, expected, stage, standings["Wins"].to_dict(), rng, _hc_vacancies(year, team))
        if save["fired"]:                                         # licencié : plusieurs clubs proposent un poste de même rang, à choisir avant de passer à l'intersaison
            st = save["career_mode"]
            st["reputation"] = max(0.0, st["reputation"] - 10.0)
            save["job_offers"] = career.job_offers(standings["Wins"].to_dict(), team, rng)
            st["history"].append({"year": year, "event": "Fired by " + team})
    elif save["fired"]:
        save["job_offers"] = career.job_offers(standings["Wins"].to_dict(), team, rng)
    from Game import career_points
    own = [o for o in ((entry.get("career") or {}).get("objectives") or []) if o["id"] not in ("wins", "path", "division")]      # ceux du head coach, sans compter deux fois ceux du propriétaire
    memories.safe(career_points.award_goals, save, judged + own)
    if not save.get("career_mode"):                               # contrat qui se décompte, offres (prolongation, autres clubs) avec choix de la durée
        from Game import job_market
        job_market.ensure_contract(save)
        job_market.after_season(save, standings["Wins"].to_dict(), rng, _hc_vacancies(year, team), fired=bool(save["fired"]))
    return entry


def take_new_job(save, team):
    """Après un licenciement : reprend une autre équipe (parmi les offres), patience remise à 60."""
    if not save.get("fired"):
        raise ValueError("You are not fired.")
    if team not in save.get("job_offers", []):
        raise ValueError("This team is not offering you a position.")
    if save.get("career_mode"):                                   # mode Carrière : le coach prend le même poste dans le nouveau club
        from Game import oc_career
        return oc_career.take_job_after_firing(save, team)
    from Game import profile
    profile.move_head_coach(save, team)                           # votre head coach (s'il existe) suit au nouveau club
    save.update(team=team, team_index=teams_info()["Team"].tolist().index(team), patience=60.0, fired=False, job_offers=[],
                resigned=[], tagged=[], tag_used=False, block=[])
    from Game import staff as staff_mod
    staff_mod.open_window(save)                                   # nouveau club : staff modifiable tout de suite
    write_save(save)
    return {"ok": True, "team": team}


def season_leaders(year, n=5):
    return game_stats.leaders(game_stats.season_totals(season_stats(year)), n)


def rookie_ids(ratings):
    return ratings[ratings["entry_age"] == ratings["age"]]["player_id"] if "entry_age" in ratings.columns else []


def compute_awards(save):
    """Trophées de la saison (MVP, attaquant, défenseur, coach et rookies de l'année), enregistrés dans awards.json."""
    year = save["year"]
    totals = game_stats.season_totals(season_stats(year))
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rookies = rookie_ids(ratings)
    standings = pd.read_csv(f"Games/{year}/season_standings.csv")
    wins = dict(zip(standings["Team"], standings["Wins"]))
    from Game import memories, races
    coach = memories.safe(races.coach_of_the_year, save)
    result = game_stats.awards(totals, wins, set(rookies), coach)
    from Game import super_bowl
    best = memories.safe(super_bowl.from_files, year)
    if best:
        result[super_bowl.TITLE] = best
    import json
    with open(f"Games/{year}/awards.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    from Game import hall_of_fame
    inducted = []
    try:
        inducted = hall_of_fame.record_from_save(save, result)      # mémoire de la ligue (honneurs, champion, notes) et élection du Hall of Fame
    except (OSError, KeyError, ValueError):
        pass
    from Game import personas
    memories.safe(personas.on_season_end, save)                      # réputations de la saison, rachats
    from Game import special_skills
    champs = f"{hall_of_fame.CHAMPIONS}"
    won = pd.read_csv(champs) if os.path.exists(champs) else pd.DataFrame(columns=["year", "champion"])
    memories.safe(special_skills.on_season_end, save, int(wins.get(save.get("team"), 0)), bool(((won["year"] == year) & (won["champion"] == save.get("team"))).any()))     # promesses, expérience
    memories.safe(memories.on_season_end, save)                      # avec le recul : contrats, steals et flops, bilan des échanges, records
    from Game import farewell, franchise_hof, stories
    memories.safe(stories.on_season_end, save, result, next(iter(won[won["year"] == year]["champion"]), None))     # révélations, titres, pannes : l'année dans les histoires
    lost = dict(zip(standings["Team"], standings["Losses"]))
    memories.safe(farewell.record_coaches, save, {t: (w, lost[t]) for t, w in wins.items()}, next(iter(won[won["year"] == year]["champion"]), None))
    memories.safe(franchise_hof.on_season_end, save)                 # Hall of Fame de chaque franchise : les équipes de l'IA votent, votre scrutin s'ouvre
    try:
        from Game import news
        news.on_season_end(save, result, inducted)                  # actualités : bilan de saison, cérémonie des trophées, promotion du Hall of Fame
    except Exception:  # noqa: BLE001 - une actualité ne doit jamais bloquer la fin de saison
        pass
    return result


def season_progress(save):
    from Game import coaching
    """Current season status: standings of games played, your games (played or upcoming)."""
    from Game import scenarios
    year, team = save["year"], save["team"]
    sched = _schedule(year)
    res = pd.read_csv(f"Games/{year}/season_results.csv")
    played = sched.iloc[:len(res)].assign(Home_Score=res["Home_Score"].values, Away_Score=res["Away_Score"].values)
    rows = []
    for t in teams_info().to_dict("records"):
        g = played[(played["Home"] == t["Team"]) | (played["Away"] == t["Team"])]
        home = g["Home"] == t["Team"]
        pf = np.where(home, g["Home_Score"], g["Away_Score"])
        pa = np.where(home, g["Away_Score"], g["Home_Score"])
        w, l, ti = int((pf > pa).sum()), int((pf < pa).sum()), int((pf == pa).sum())
        rows.append({**t, "Wins": w, "Losses": l, "Ties": ti, "PF": int(pf.sum()), "PA": int(pa.sum())})
    standings = pd.DataFrame(rows).sort_values(["Division", "Wins", "Losses"], ascending=[True, False, True])
    mine = sched[(sched["Home"] == team) | (sched["Away"] == team)].copy()
    mine = mine.merge(played[["GameId", "Home_Score", "Away_Score"]], on="GameId", how="left")
    mine["result"] = mine.apply(lambda r: "" if pd.isna(r["Home_Score"]) else
                                ("T" if r["Home_Score"] == r["Away_Score"] else
                                 ("W" if (r["Home_Score"] > r["Away_Score"]) == (r["Home"] == team) else "L")), axis=1)
    from Game import memories, prime_time
    slate = memories.safe(prime_time.by_game, save) or {}                                     # jour, date et créneau de chaque match
    return {"played": False, "in_progress": True, "week": int(save.get("week", 0)), "weeks": int(sched["Week"].max()), "showcase": memories.safe(prime_time.showcase, save) or [],
            "regular_done": bool(save.get("regular_done")), "standings": _fmt(standings), "my_games": [{**g, "slot": slate.get(str(g["GameId"]))} for g in _fmt(mine)],
            "leaders": season_leaders(year), "owner_expected": save.get("owner_expected"),
            "notices": save.get("notices", []), "scenario": scenarios.progress_view(save), "week_plan": save.get("week_plan") or {"practice": "balanced", "plan": "balanced"},
            "plan_options": coaching.week_plan_options(), "until": until_options(save)}


def season_summary(save):
    from Game import modes as modes_mod, scenarios
    year = save["year"]
    base = f"Games/{year}"
    if save.get("phase") == "season":
        return season_progress(save)
    if not os.path.exists(f"{base}/super_bowl_result.csv"):
        return {"played": False}
    standings = pd.read_csv(f"{base}/season_standings.csv").merge(teams_info(), on="Team")
    standings = standings.sort_values(["Division", "Wins", "Losses"], ascending=[True, False, True])
    sched = pd.read_csv(f"{base}/schedule.csv").sort_values(["Week", "GameId"]).reset_index(drop=True)
    res = pd.read_csv(f"{base}/season_results.csv")
    if len(res) == len(sched):
        sched = sched.assign(Home_Score=res["Home_Score"].values, Away_Score=res["Away_Score"].values)
    team = save["team"]
    mine = sched[(sched["Home"] == team) | (sched["Away"] == team)].copy()
    mine["result"] = mine.apply(lambda r: "" if pd.isna(r.get("Home_Score")) else
                                ("W" if (r["Home_Score"] > r["Away_Score"]) == (r["Home"] == team) and r["Home_Score"] != r["Away_Score"]
                                 else ("T" if r["Home_Score"] == r["Away_Score"] else "L")), axis=1)

    def rounds(name):
        p = f"{base}/{name}.csv"
        return _fmt(pd.read_csv(p)) if os.path.exists(p) else []

    sb = pd.read_csv(f"{base}/super_bowl_result.csv").iloc[0]
    champion = sb["Home"] if sb["Home_Score"] > sb["Away_Score"] else sb["Away"]
    seeding = rounds("playoffs_seeding")
    from Game import memories, owner
    return {"played": True, "standings": _fmt(standings), "my_games": _fmt(mine), "champion": champion,
            "super_bowl": {k: (v.item() if hasattr(v, "item") else v) for k, v in sb.to_dict().items()},
            "wildcard": rounds("wildcard_round_results"), "divisional": rounds("divisional_round_results"),
            "conference": rounds("conference_round_results"), "leaders": season_leaders(year),
            "awards": json.load(open(f"{base}/awards.json", encoding="utf-8")) if os.path.exists(f"{base}/awards.json") else {},
            "owner": {"whim": memories.safe(owner.view, save), "expected": save.get("owner_expected"), "patience": round(save.get("patience", career.START_PATIENCE)),
                      "verdict": career.verdict(save.get("patience", career.START_PATIENCE)), "fired": bool(save.get("fired")),
                      "job_offers": save.get("job_offers", []), "history": save.get("career", []),
                      "summary": career.career_summary(save.get("career", [])), "finance": save.get("finance"),
                      "mode": modes_mod.mode_of(save), "objective": career.MODE_OBJECTIVES[modes_mod.mode_of(save)]},
            "scenario": scenarios.progress_view(save), "made_playoffs": any(r["Team"] == team for r in seeding)}


def _coach_changes(save, week):
    """À mi-saison, les équipes IA qui ont presque tout perdu renvoient leur head coach (voir Game/coaching.py)."""
    from Game import coaching
    if week != coaching.REPLACEMENT_WEEK or not os.path.exists("Coaches/team_coaches.csv"):
        return
    results = pd.read_csv(f"Games/{save['year']}/season_results.csv")
    wins, losses = {}, {}
    for r in results.itertuples():
        w, l = (r.Home, r.Away) if r.Home_Score > r.Away_Score else (r.Away, r.Home)
        if r.Home_Score == r.Away_Score:
            continue
        wins[w] = wins.get(w, 0) + 1
        losses[l] = losses.get(l, 0) + 1
    for t in set(losses) - set(wins):
        wins[t] = 0
    tc, coaches = pd.read_csv("Coaches/team_coaches.csv"), pd.read_csv("Coaches/coaches.csv")
    rng = np.random.default_rng(zlib.crc32(f"coach-{save['year']}".encode()))
    names = coaches.drop_duplicates("coach_id").set_index("coach_id")["name"]
    for team in coaching.replacement_candidates(wins, losses, week):
        if team == save.get("team"):
            continue
        tc, old, new = coaching.replace_head_coach(tc, coaches, team, rng)
        if new:
            save.setdefault("coach_changes", []).append({"year": save["year"], "week": week, "team": team,
                                                         "old": names.get(old, old), "new": names.get(new, new)})
    tc.to_csv("Coaches/team_coaches.csv", index=False)


WEEK_HOOKS[:] = [h for h in WEEK_HOOKS if getattr(h, "__name__", "") != "_coach_changes"] + [_coach_changes]


def _sheet_without_stats(player_id):
    """Fiche de carrière d'un joueur qui n'a aucune ligne de statistiques (remplaçant, long snapper) : son nom et ses distinctions. None s'il est inconnu."""
    for path in ("Players/all_players_ratings.csv", "Players/retired_players.csv", "Players/archived_players.csv"):
        if not os.path.exists(path):
            continue
        df = pd.read_csv(path)
        if "player_id" in df.columns and (df["player_id"] == player_id).any():
            p = df[df["player_id"] == player_id].iloc[-1]
            return {"name": p["name"], "position": p["position"], "seasons": 0, "score": 0, "columns": [], "years": [], "totals": {}}
    return None


def player_career_sheet(save, player_id):
    """Fiche de carrière d'un joueur (même retraité) : saisons, totaux, trophées, entrée au Hall of Fame."""
    import json
    from Game import career_stats, records
    table = career_stats.season_table()
    years = sorted(table["year"].unique().tolist()) if len(table) else []
    sheet = records.player_career(table, player_id) or _sheet_without_stats(player_id)
    if sheet is None:
        raise ValueError("This player is not in the league's books anymore.")
    awards = []
    for y in years:
        path = f"Games/{y}/awards.json"
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                for title, winner in json.load(f).items():
                    if isinstance(winner, dict) and winner.get("player_id") == player_id:
                        awards.append({"year": y, "title": title})
    retired = pd.read_csv("Players/retired_players.csv")["player_id"].tolist() if os.path.exists("Players/retired_players.csv") else []
    from Game import hall_of_fame
    inducted = hall_of_fame.induction_year(player_id)
    return {**sheet, "awards": awards, "retired": player_id in retired, "hall_of_fame": inducted is not None, "hall_of_fame_year": inducted,
            "tags": hall_of_fame.tags(player_id), "all_pro_years": hall_of_fame.honor_years(player_id)[0], "pro_bowl_years": hall_of_fame.honor_years(player_id)[1],
            "curves": career_stats.player_curves(table, player_id)}


def league_records(save):
    """Records de la ligue et Hall of Fame d'après les statistiques de toutes les saisons jouées."""
    from Game import career_stats, records
    table = career_stats.season_table()
    years = sorted(table["year"].unique().tolist()) if len(table) else []
    career = records.career_table(table)
    from Game import hall_of_fame
    return {"years": years, "records": records.season_records(table), "hall_of_fame": hall_of_fame.view(),
            "careers": [{"player_id": r.player_id, "name": r.name, "position": r.position, "team": r.team, "seasons": int(r.seasons),
                         "score": round(float(r.score))} for r in career.nlargest(10, "score").itertuples()] if len(career) else []}


def _college_week(save, week):
    from Game import prospect_scouting
    prospect_scouting.week_hook(save, week)


WEEK_HOOKS[:] = [h for h in WEEK_HOOKS if getattr(h, "__name__", "") != "_college_week"] + [_college_week]
