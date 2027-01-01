"""
Pré-saison (entre la draft et la saison) : un camp d'entraînement et trois VRAIS matchs de présaison (toute la ligue joue, avec blessures).

Les matchs utilisent le moteur de match : les titulaires ne jouent qu'une partie du match (FootballEngine/game.py : PRESEASON_STARTER_QUARTERS), puis la seconde et la
troisième garde. Conséquences de chaque match : les joueurs apprennent le playbook par leurs actions (Game/playbook_learning.snap_update), les blessures sont réelles
(durées, séquelles), et les rookies qui ont joué sont mieux connus de vos coachs (PLAY_GAIN de connaissance, selon la part d'actions jouées). Les résultats vont dans
save["preseason"]["games"], jamais dans le classement de la saison.

Le palier de scouting d'un rookie (Game/rookie_reveal.py) monte à chaque étape (MINICAMP_EXPOSURE au rookie minicamp, EXPOSURE_PER_STEP au training camp, GAME_EXPOSURE par match + le temps de jeu). Vous pouvez en plus observer
de près des joueurs précis (rookies de votre effectif ou agents libres, ex. les non-draftés) : chaque observation coûte des points du budget de scouting de
l'étape (même budget que le scouting des prospects, Game/prospect_scouting.py) et ajoute OBSERVE_GAIN de connaissance, définitivement. Un agent libre n'avance
que par vos observations : s'il n'est pas observé, il garde son palier. Lancer la saison termine les étapes restantes automatiquement.
"""
import pandas as pd

from Game import modes, prospect_scouting, prospect_view as pv, rookie_reveal as RR, season_calendar as CAL
from Game.core import write_save

STEPS = [("camp", "Training camp"), ("g1", "Preseason Game 1"), ("g2", "Preseason Game 2"), ("g3", "Preseason Game 3")]
MINICAMP_EXPOSURE = 0.3          # connaissance gagnée au rookie minicamp par tous les rookies sous contrat (leurs coachs les voient travailler)
EXPOSURE_PER_STEP = 0.8          # connaissance gagnée au training camp par tous les rookies sous contrat
GAME_EXPOSURE = 0.3              # connaissance gagnée par match de présaison par tous les rookies (en regardant le match)
PLAY_GAIN = 0.9                  # connaissance en plus (au maximum) pour un rookie qui joue vraiment : racine de sa part d'actions / FULL_SHARE
FULL_SHARE = 0.4                 # part d'actions de l'équipe à partir de laquelle le gain de temps de jeu est maximal
TOTAL_EXPOSURE = MINICAMP_EXPOSURE + EXPOSURE_PER_STEP + 3 * GAME_EXPOSURE
OBSERVE_GAIN = 1.0               # connaissance ajoutée par une observation
OBSERVE_COST = prospect_scouting.PLAYER_COST
POSITION_WEIGHT = {"QB": 3.0, "WR": 1.3, "RB": 0.9, "TE": 1.0, "OL": 1.2, "DL": 1.4, "LB": 1.1, "CB": 1.3, "S": 1.0, "K": 0.4, "P": 0.3}     # même échelle que l'objectif du propriétaire (Game/season.py)
MAX_OBSERVATIONS = 3             # par joueur et par pré-saison
PRESEASON_LOAD = {1: 0.30, 2: 0.55, 3: 0.30}      # part de la charge d'un match complet pour l'usure des titulaires (un quart, deux quarts, un quart ; les remplaçants jouent le reste)

import os

MAX_WORKERS = max(2, min(12, (os.cpu_count() or 4) - 4))      # processus de match en parallèle : au-delà, la mémoire (fichier de pagination) peut saturer et faire échouer un match (MemoryError)


def _state(save):
    st = save.get("preseason")
    if not st or st.get("year") != save.get("year"):
        st = {"year": save.get("year"), "step": 0, "spent": 0, "observed": {}, "log": [], "games": [], "played": {}}
        save["preseason"] = st
    st.setdefault("games", [])
    st.setdefault("played", {})
    st.setdefault("camp_week", 0)                               # semaines de training camp déjà jouées (0 à camp_weeks)
    return st


def base_exposure(save):
    """Connaissance 'de base' acquise pendant la pré-saison (camp, puis chaque match regardé)."""
    n = int(_state(save)["step"])
    mini = MINICAMP_EXPOSURE if (n >= 1 or save.get("rookie_minicamp") == save.get("year")) else 0.0
    return mini + min(n, 1) * EXPOSURE_PER_STEP + max(0, n - 1) * GAME_EXPOSURE


def camp_weeks(save):
    """Semaines de training camp de cette saison : l'ouverture du camp est fixe, la semaine 1 de la saison se décale (save['season_start_shift'], en semaines)."""
    return CAL.camp_weeks(int(save.get("year")), int(save.get("season_start_shift", 0) or 0))


def set_start_shift(save, shift):
    """Date de la semaine 1 : décalage en semaines entières par rapport au jeudi après Labor Day (la référence NFL). Une saison plus tôt raccourcit le camp et le repos de l'intersaison."""
    try:
        shift = int(shift)
    except (TypeError, ValueError):
        raise ValueError("Season start unknown.")
    if abs(shift) > CAL.MAX_SHIFT:
        raise ValueError(f"The season can start at most {CAL.MAX_SHIFT} weeks earlier or later than the NFL date.")
    if save.get("phase") != "preseason" or int(_state(save)["step"]) >= 1 or int(_state(save).get("camp_week", 0)) > 0:
        raise ValueError("The start of the season is set before the first week of camp.")
    save["season_start_shift"] = shift
    write_save(save)
    return {"season_start_shift": shift, "camp_weeks": camp_weeks(save), "calendar": calendar(save), "wear_effect": wear_effect(save)}


def wear_effect(save):
    """Effet du décalage sur l'usure de départ : points d'usure en plus (plus tôt) ou en moins (plus tard) pour un joueur qui finit la saison à 40 d'usure."""
    from Game import player_status as PS
    shift = int(save.get("season_start_shift", 0) or 0)
    keep = CAL.offseason_keep(PS.WEAR_OFFSEASON_KEEP, int(save["year"]), shift)
    return round(40.0 * (keep - PS.WEAR_OFFSEASON_KEEP), 2)


def _apply_start_wear(save):
    """Au lancement de la saison : l'usure d'intersaison (calculée sur la durée NFL de référence) est corrigée selon la date choisie pour la semaine 1."""
    from Game import player_status as PS
    from Game.core import load_status, write_status
    st = _state(save)
    shift = int(save.get("season_start_shift", 0) or 0)
    if st.get("wear_shift_applied") or not shift:
        return
    ref = PS.WEAR_OFFSEASON_KEEP
    ratio = CAL.offseason_keep(ref, int(save["year"]), shift) / ref
    status = load_status()
    if "wear" in status.columns:
        status["wear"] = (status["wear"].fillna(0.0) * ratio).clip(0, PS.WEAR_MAX)
        write_status(status)
    st["wear_shift_applied"] = True


def calendar(save):
    """Semaines datées du camp à la semaine 1 (Game/season_calendar.plan) : le camp est découpé en autant de semaines."""
    return CAL.plan(int(save.get("year")), int(save.get("season_start_shift", 0) or 0))


def _today(save):
    """Jour courant du calendrier d'entraînement (Game/day_calendar.py) : les deux écrans montrent la même date."""
    from Game import day_calendar
    return day_calendar.current_day(save, {}).isoformat()


def step(save):
    """Nombre d'étapes terminées (0 à 4) ; 4 hors pré-saison (la connaissance acquise reste)."""
    if save.get("phase") != "preseason":
        return len(STEPS)
    return int(_state(save)["step"])


def _tier(save, pid):
    return RR.tier(save, pid)


def candidates(save):
    """Rookies que vous pouvez observer : ceux de votre effectif et les agents libres encore masqués (palier < 5)."""
    entries = (save.get("rookie_reveal") or {}).get("players") or {}
    if not entries or not save.get("team"):
        return []
    rt = pd.read_csv("Rosters/roster_table.csv")
    mine = set(rt[rt["team"] == save["team_index"]]["player"].astype(str))
    rostered = set(rt["player"].astype(str))
    ratings = pd.read_csv("Players/all_players_ratings.csv").drop_duplicates("player_id").set_index("player_id")
    out = []
    for pid in entries:
        if pid not in ratings.index or (pid in rostered and pid not in mine):
            continue
        t = _tier(save, pid)
        if t >= 5:
            continue
        r, e = ratings.loc[pid], entries[pid]
        out.append({"player_id": pid, "name": r["name"], "position": r["position"], "age": int(r["age"]), "mine": pid in mine, "tier": t,
                    "tier_name": pv.TIER_NAMES[t], "letter": e["letter"], "pot_letter": e["pot_letter"] if t >= 2 else None,
                    "observed": int(_state(save)["observed"].get(pid, 0)), "played": round(100 * float(_state(save)["played"].get(pid, 0.0)) / max(1, int(_state(save)["step"]) - 1))})
    out.sort(key=lambda x: (not x["mine"], x["tier"], x["name"]))
    return out


def budget(save):
    return prospect_scouting.budget(save)


def view(save):
    if save.get("phase") != "preseason":
        return {"available": False, "reason": "The preseason takes place between the draft and the season."}
    st = _state(save)
    done = int(st["step"])
    mini = save.get("rookie_minicamp") == save.get("year")
    camp_steps = [{"id": "minicamp", "label": "Rookie minicamp", "state": "done" if mini else "current"},
                  {"id": "camp", "label": "Training camp", "state": "done" if done >= 1 else "current" if mini else "todo"}]
    cw, n_camp = int(st.get("camp_week", 0)), camp_weeks(save)
    if mini:                                                    # le camp se joue semaine par semaine
        camp_steps = camp_steps[:1] + [{"id": f"camp_{i + 1}", "label": f"Training camp — week {i + 1}", "state": "done" if (done >= 1 or i < cw) else "current" if i == cw else "todo"}
                                       for i in range(n_camp)]
    return {"available": True, "camps_stage": done < 1, "camp": {"week": cw, "weeks": n_camp, "calendar": calendar(save), "today": _today(save), "shift": int(save.get("season_start_shift", 0) or 0),
                                                              "week1": CAL.week1(int(save["year"]), int(save.get("season_start_shift", 0) or 0)).isoformat(), "max_shift": CAL.MAX_SHIFT,
                                                              "wear_effect": wear_effect(save), "can_change": done < 1 and cw == 0},
            "steps": camp_steps + [{"id": k, "label": n, "state": "done" if i < done else "current" if i == done else "todo"} for i, (k, n) in enumerate(STEPS) if i >= 1],
            "step": done, "finished": done >= len(STEPS), "budget": budget(save), "spent": int(st["spent"]), "cost": OBSERVE_COST, "max_observations": MAX_OBSERVATIONS,
            "can_scout": modes.controls_gm(save), "players": candidates(save), "log": st["log"][-30:],
            "games": [g for g in st["games"] if save.get("team") in (g["home"], g["away"])], "league_games": st["games"][-16:] if st["games"] else [],
            "next_is_game": done >= 1 and done < len(STEPS), "rotation": {"1": 1, "2": 2, "3": 1},
            "live": _live_info(save, done), "cutdown": cutdown_view(save) if done >= len(STEPS) else None}


def _live_info(save, done):
    """Peut-on jouer en direct le prochain match de présaison (`can` : mode Coach, ou Carrière avec les pouvoirs en match) ou le regarder (`watch` : mode GM) ?"""
    g = upcoming_game(save) if 1 <= done < len(STEPS) else None
    can = bool(g) and modes.runs_week(save)                    # jamais sans poste : l'IA tient le club
    return {"can": can, "watch": bool(g) and modes.can_spectate(save), "game": g, "played": live_played(save) if g else False}


def cutdown_view(save):
    """Dernier jour de la présaison : coupes à 53. Votre effectif (taille, problèmes, conseil du staff) et ce que les équipes IA ont coupé."""
    from Game import cut_advice, season as S
    st = _state(save)
    info = S.roster_issues(save)
    ai = st.get("cuts") or {}
    return {"size": info["size"], "limit": S.ROSTER_LIMIT, "over": max(0, info["size"] - S.ROSTER_LIMIT), "issues": info["issues"], "ok": not info["issues"],
            "advice": cut_advice.advice(save)["suggestions"][:12] if modes.controls_gm(save) else [], "gm_auto": not modes.handles(save, "roster"),
            "ai": ai}


def _ai_cuts(save):
    """Fin de présaison : les équipes IA ramènent leur effectif à 53. Les coupes notables (meilleures notes) sont gardées pour le journal."""
    from Game import season as S
    report = S.ai_cutdown(save)
    flat = [dict(c, team=r["team"]) for r in report for c in r["cut"]]
    flat.sort(key=lambda c: -c["grade"] * POSITION_WEIGHT.get(c["position"], 1.0))
    _state(save)["cuts"] = {"total": len(flat), "teams": len(report), "notable": flat[:12]}


def observe(save, player_id):
    """Observe un rookie de près (coûte OBSERVE_COST points du budget de l'étape)."""
    if save.get("phase") != "preseason":
        raise ValueError("Observations are made during the preseason.")
    if not modes.controls_gm(save):
        raise ValueError("Your scouts are managed by your team's AI GM.")
    st = _state(save)
    if int(st["step"]) >= len(STEPS):
        raise ValueError("The preseason is over.")
    entry = ((save.get("rookie_reveal") or {}).get("players") or {}).get(str(player_id))
    if entry is None or str(player_id) not in {c["player_id"] for c in candidates(save)}:
        raise ValueError("This player is unobservable (already fully known, or under contract elsewhere).")
    if st["observed"].get(str(player_id), 0) >= MAX_OBSERVATIONS:
        raise ValueError("You have already scouted this player to the maximum.")
    if st["spent"] + OBSERVE_COST > budget(save):
        raise ValueError("No more scouting budget for this stage.")
    before = _tier(save, player_id)
    entry["k"] = round(float(entry["k"]) + OBSERVE_GAIN, 2)
    st["spent"] += OBSERVE_COST
    st["observed"][str(player_id)] = st["observed"].get(str(player_id), 0) + 1
    after = _tier(save, player_id)
    write_save(save)
    return {"ok": True, "tier_before": before, "tier_after": after, "spent": st["spent"], "budget": budget(save)}


def _pairings(save, n):
    """16 matchs de présaison : chaque équipe joue une fois ; on évite de rejouer un adversaire déjà rencontré (tirage fixé par l'année et le tour)."""
    import numpy as np
    from Game.core import teams_info
    teams = teams_info()["Team"].tolist()
    met = {frozenset((g["home"], g["away"])) for g in _state(save)["games"]}
    rng = np.random.default_rng(int(save["year"]) * 10 + n)
    for _ in range(200):
        order = list(rng.permutation(teams))
        pairs = [(order[i], order[i + 1]) for i in range(0, len(order) - 1, 2)]
        if not any(frozenset(p) in met for p in pairs):
            break
    return pairs


def upcoming_game(save):
    """Votre match de présaison à venir (tour 1 à 3), sous la forme d'un match de saison (pour le jouer en direct), ou None (camp, présaison finie, équipe sans tour)."""
    if save.get("phase") != "preseason" or not save.get("team"):
        return None
    n = int(_state(save)["step"])
    return _team_game(save, n) if 1 <= n <= 3 else None


def sheet_game(save):
    """Match que prépare la play calling sheet : votre prochain match de présaison, et dès le camp le premier."""
    if save.get("phase") != "preseason" or not save.get("team"):
        return None
    n = max(int(_state(save)["step"]), 1)
    return _team_game(save, n) if n <= 3 else None


def _team_game(save, n):
    year = save["year"]
    for i, (h, a) in enumerate(_pairings(save, n)):
        if save["team"] in (h, a):
            return {"game_id": f"PS{year}-{n}-{i + 1}", "week": f"Preseason {n}", "home": h, "away": a, "opponent": a if h == save["team"] else h,
                    "at_home": h == save["team"], "preseason": n}
    return None


def live_played(save):
    """Votre match de présaison à venir a-t-il déjà été joué en direct (il ne sera pas rejoué par la simulation du tour) ?"""
    import os
    g = upcoming_game(save)
    return bool(g) and os.path.exists(f"Games/{save['year']}/GameLogs/{g['game_id']}_live.flag")


def play_round(save, n, progress=None):
    """Joue le tour de présaison n (1 à 3) pour toute la ligue ; applique blessures, apprentissage du playbook et connaissance des rookies."""
    import os
    from concurrent.futures import ProcessPoolExecutor, as_completed
    import Games.play_season as ps
    from Game import season as S
    year = save["year"]
    st = _state(save)
    os.makedirs(f"Games/{year}/GameLogs", exist_ok=True)
    from FootballEngine import film
    film.ensure_past()                                          # nouvelle partie : les coordinateurs d'expérience ont déjà un passé
    pairs = _pairings(save, n)
    S._write_game_roster()                                      # les blessés ne jouent pas
    if not modes.sets_lineup(save):
        S._reset_user_depth(save, keep=S._kept_lineup(save))    # le coach IA fait la composition de votre équipe
    ids = [f"PS{year}-{n}-{i + 1}" for i in range(len(pairs))]
    if progress:
        progress(f"Preseason game {n}/3...")
    out = {}
    with ProcessPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {pool.submit(ps._simulate_single_game, h, a, year, gid, False, n): i for i, ((h, a), gid) in enumerate(zip(pairs, ids))}
        for fut in as_completed(futures):
            out[futures[fut]] = fut.result()
    rows = pd.DataFrame([out[i] for i in sorted(out)], columns=["Home", "Away", "Home_Score", "Away_Score"])
    for (h, a, hs, as_), gid in zip((out[i] for i in sorted(out)), ids):
        st["games"].append({"round": n, "home": h, "away": a, "home_score": int(hs), "away_score": int(as_), "game_id": gid})
    return _after_games(save, n, rows, ids)


def _after_games(save, n, rows, game_ids):
    """Blessures (réelles), apprentissage du playbook par les actions jouées, connaissance des rookies selon leur temps de jeu."""
    import zlib
    import numpy as np
    from Game import chemistry, injury_loss, playbook_learning, player_status as PS, season as S
    from Game.core import load_status, write_status
    year = save["year"]
    st = _state(save)
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    players = S._roster_players(save)
    status = PS.ensure(load_status(), ratings, list(players["player_id"]))
    contexts = {t: (0.0, 0.0) for t in set(rows["Home"]) | set(rows["Away"])}
    staff = None
    try:
        from Game import coach_hiring, coaching
        merged, team_staffs = coach_hiring.load_all(int(year))
        staff = coaching.staff_profiles(team_staffs, merged)
    except Exception:  # noqa: BLE001 - sans staff, récupération et blessures par défaut
        staff = None
    hurt = S._match_injuries(year, game_ids)
    rng = np.random.default_rng(zlib.crc32(f"preseason-{year}-{n}".encode()))
    if save.get("team"):                                            # vos créneaux (dont la récupération des jours qui suivent le match précédent) règlent l'usure de votre équipe
        from Game import day_calendar as _dc
        staff = _dc.staff_with_wear(save, staff, _dc.preseason_wear(save, n))
    status, injuries = PS.week_update(status, players.assign(team=players["team_name"]), contexts, rng, measured=None, staff=staff, game_injuries=hurt,
                                      load_scale=PRESEASON_LOAD.get(n, 0.4))
    injury_loss.apply(injuries, rng)
    write_status(status)
    names = players.drop_duplicates("player_id").set_index("player_id")
    team_of = names["team_name"].to_dict()
    mine = []
    for i in injuries:
        save.setdefault("injuries", []).append({"week": 0, "year": year, "preseason": n, **i})
        if team_of.get(i["player_id"]) == save.get("team") and i["player_id"] in names.index:
            mine.append({"player_id": i["player_id"], "name": names.loc[i["player_id"], "name"], "position": names.loc[i["player_id"], "position"], "weeks": int(i["weeks"])})
    for m in mine:
        save.setdefault("notices", []).append({"year": year, "week": 0, "text": f"Preseason game {n}: {m['name']} ({m['position']}) is injured for {m['weeks']} week(s)."})
    playbook_learning.snap_update(save, game_ids)            # les joueurs apprennent le playbook en jouant
    from FootballEngine import film
    film.update_preseason(year, game_ids)                    # premier film sur les novices ; les autres cachent leurs nouveautés
    shares = chemistry.snap_shares(year, game_ids)
    played = st.setdefault("played", {})
    entries = (save.get("rookie_reveal") or {}).get("players") or {}
    for pid, share in shares.items():
        if share <= 0:
            continue
        played[pid] = round(played.get(pid, 0.0) + share, 3)
        e = entries.get(pid)
        if e is not None and not RR._is_free_agent(pid):
            e["k"] = round(float(e["k"]) + PLAY_GAIN * min(1.0, share / FULL_SHARE) ** 0.5, 2)       # vos coachs voient jouer le rookie
    st["injuries"] = st.get("injuries", {})
    st["injuries"][str(n)] = mine
    return {"injuries": mine, "games": len(game_ids)}


def _camp_week(save):
    """Une semaine de training camp de toute la ligue : apprentissage hebdomadaire des joueurs (jeux, situations, motions, no huddle), préparation des équipes spéciales et du football de
    situation, et usure du camp (Game/player_status.camp_week). L'entraînement personnel (progression des attributs) ne tourne pas au camp : il reste réservé aux semaines de saison."""
    from Game import playbook_learning, training, player_status as PS, season as S
    from Game.core import load_status, write_status
    year = save["year"]
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    players = S._roster_players(save)
    status = PS.ensure(load_status(), ratings, list(players["player_id"]))
    staff = None
    try:
        from Game import coach_hiring, coaching
        merged, team_staffs = coach_hiring.load_all(int(year))
        staff = coaching.staff_profiles(team_staffs, merged)
    except Exception:  # noqa: BLE001 - sans staff, récupération par défaut
        staff = None
    from Game import day_calendar as _dc
    cw = _dc.camp_wear(save, int(_state(save).get("camp_week", 0))) if save.get("team") else None        # les créneaux du camp de votre équipe règlent son usure
    status = PS.camp_week(status, players.assign(team=players["team_name"]), staff, team_intensity={save["team"]: cw["ratio"]} if cw else None)
    write_status(status)
    from Game import day_calendar
    playbook_learning.week_update(save, 0, [], day_target=day_calendar.camp_target(save, int(_state(save).get("camp_week", 0))))      # votre équipe : les jours du camp (calendrier)
    day_calendar.close_cycle(save)
    training.st_week(save)
    training.sit_week(save)


def my_game(save, n):
    team = save.get("team")
    for g in (_state(save)["games"]):
        if g["round"] == n and team in (g["home"], g["away"]):
            return g
    return None


def advance(save, silent=False, progress=None):
    """Étape suivante (camp, puis les 3 matchs, joués pour toute la ligue) : les rookies se révèlent un peu ; le budget d'observation est remis à zéro. Retourne les changements de palier."""
    if save.get("phase") != "preseason":
        raise ValueError("No preseason in progress.")
    st = _state(save)
    if int(st["step"]) >= len(STEPS):
        raise ValueError("Preseason is over: start the season.")
    before = {c["player_id"]: c["tier"] for c in candidates(save)}
    upcoming = int(st["step"])                                      # 0 = camps (minicamp des rookies, puis training camp), 1 à 3 = matchs
    from Game import playbook_learning
    if upcoming == 0 and playbook_learning.on() and save.get("rookie_minicamp") != save.get("year"):          # sous-étape : le minicamp passe avant le camp, sans consommer d'étape
        n = playbook_learning.run_minicamp(save)
        st["spent"] = 0                                             # nouveau budget d'observation à chaque étape visible
        if not silent:
            st["log"].append({"step": "Rookie minicamp", "changes": [], "game": None, "injuries": [], "note": f"{n} rookies worked their team's base"})
        write_save(save)
        return {"step": "Rookie minicamp", "changes": []}
    if upcoming == 0:                                               # training camp de toute la ligue (le vôtre : base conseillée si vous ne l'avez pas fait vous-même, fiche « Training camp »)
        if int(st.get("camp_week", 0)) == 0:
            _apply_start_wear(save)                                 # la date choisie pour la semaine 1 règle l'usure avec laquelle le camp commence
            playbook_learning.ai_camps(save)
        _camp_week(save)                                            # une vraie semaine : entraînement, apprentissage, usure
        st["camp_week"] = int(st.get("camp_week", 0)) + 1
        if st["camp_week"] < camp_weeks(save):                      # encore des semaines de camp : l'étape suivante est la semaine suivante
            label = f"Training camp — week {st['camp_week']}"
            st["spent"] = 0
            if not silent:
                st["log"].append({"step": label, "changes": [], "game": None, "injuries": []})
            write_save(save)
            return {"step": label, "changes": []}
    report = None
    if upcoming >= 1 and save.get("team") and play_games(save):
        report = play_round(save, upcoming, progress)
    if upcoming >= 1 and save.get("team"):                          # les jours de la semaine du match de présaison se jouent avec le plan du joueur ou du staff
        from Game import day_calendar
        day_calendar.settle(save, day_calendar.preseason_target(save, upcoming))
        day_calendar.flush(save)
        day_calendar.close_cycle(save)
    st["step"] = upcoming + 1
    st["spent"] = 0
    after = {c["player_id"]: c for c in candidates(save)}
    ratings = pd.read_csv("Players/all_players_ratings.csv").drop_duplicates("player_id").set_index("player_id")
    changes = []
    for pid, t0 in before.items():
        t1 = after[pid]["tier"] if pid in after else 5
        if t1 > t0:
            changes.append({"player_id": pid, "name": ratings.loc[pid, "name"], "position": ratings.loc[pid, "position"], "from": t0, "to": t1,
                            "mine": (after[pid]["mine"] if pid in after else True)})
    if st["step"] >= len(STEPS) and play_games(save) and save.get("team"):
        _ai_cuts(save)
    label = STEPS[st["step"] - 1][1]
    if not silent:
        st["log"].append({"step": label, "changes": changes, "game": my_game(save, upcoming), "injuries": (report or {}).get("injuries", [])})
    write_save(save)
    return {"step": label, "changes": changes}


def play_games(save):
    """Les matchs de présaison se jouent avec le moteur ; un test ou un outil headless peut les désactiver (save['no_preseason_games'])."""
    return not save.get("no_preseason_games")


def finish(save, progress=None):
    """Termine les étapes restantes (lancement de la saison) : les matchs restants sont joués, sans interaction."""
    if save.get("phase") != "preseason":
        return
    while int(_state(save)["step"]) < len(STEPS):
        advance(save, silent=True, progress=progress)
