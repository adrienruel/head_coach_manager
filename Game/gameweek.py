"""
Semaine de jeu : coaches meeting (mardi) puis match. Revue du dernier match, scouting de l'adversaire, focus stratégiques de la semaine.
Le déroulé jour par jour (lundi à dimanche) et la play calling sheet sont dans Game/week_days.py.
"""
import json
import os

import pandas as pd

from FootballEngine import adapter, gameplan, recap, roster
from Game import modes, scouting_api
from Game.core import write_save


def _sched(year):
    path = f"Games/{year}/schedule.csv"
    return pd.read_csv(path).sort_values(["Week", "GameId"]).reset_index(drop=True) if os.path.exists(path) else None


def next_game(save):
    """Prochain match de votre équipe (semaine suivante ou plus tard), ou None (semaine de repos / saison finie)."""
    sched = _sched(save["year"])
    if sched is None:
        return None
    mine = sched[(sched["Week"] > int(save.get("week", 0))) & ((sched["Home"] == save["team"]) | (sched["Away"] == save["team"]))]
    if mine.empty:
        return None
    r = mine.iloc[0]
    from Game import memories, prime_time, rivalries
    return {"rival": memories.safe(rivalries.brief, save, r["Home"], r["Away"]), "game_id": int(r["GameId"]), "week": int(r["Week"]), "home": r["Home"], "away": r["Away"], "slot": memories.safe(prime_time.of_game, save, int(r["GameId"])) or {},
            "opponent": r["Away"] if r["Home"] == save["team"] else r["Home"], "at_home": bool(r["Home"] == save["team"])}


def next_playoff_game(save):
    """Votre match de la prochaine ronde de playoffs, ou None (non qualifié, éliminé, bye) ; `round` = nom de la ronde."""
    import Games.play_season as ps
    if not save.get("regular_done") or not os.path.exists(f"Games/{save['year']}/playoffs_seeding.csv"):
        return None
    nxt = ps.next_playoff_round(save["year"])
    if nxt is None:
        return None
    _, label, games = nxt
    for home, away, gid in games:
        if save["team"] in (home, away):
            from Game import memories, rivalries
            return {"rival": memories.safe(rivalries.brief, save, home, away), "game_id": gid, "week": label, "round": label, "home": home, "away": away, "playoff": True,
                    "opponent": away if home == save["team"] else home, "at_home": home == save["team"]}
    return {"round": label, "none": True}


def playoff_bye(save):
    """Votre équipe est qualifiée et exemptée du premier tour (tête de série n° 1) : les autres jouent le wild card, elle entre au tour suivant."""
    import Games.play_season as ps
    g = next_playoff_game(save)
    if not g or not g.get("none") or g["round"] != ps.PLAYOFF_ROUNDS[0][1]:
        return False
    return any(save["team"] in set(conf["Team"]) for conf in ps._seeds(save["year"]))


def upcoming_game(save):
    """Prochain match à jouer : saison régulière, puis playoffs. None si votre équipe ne joue pas cette semaine / cette ronde."""
    if save.get("phase") == "preseason":                       # camp et pré-saison : la semaine a la même réunion des coachs que la saison (un match à préparer à partir de la semaine 1)
        from Game import preseason
        return preseason.upcoming_game(save)
    if save.get("regular_done"):
        g = next_playoff_game(save)
        return None if g is None or g.get("none") else g
    return next_game(save)


def _playoff_review(save):
    """Dernier match de playoffs de votre équipe déjà joué, sous la même forme que la revue de saison régulière."""
    import Games.play_season as ps
    year, team = save["year"], save["team"]
    last = None
    for key, label, result in ps.PLAYOFF_ROUNDS:
        path = f"Games/{year}/{result}.csv"
        if not os.path.exists(path):
            break
        res = pd.read_csv(path)
        for i, r in res.iterrows():
            if team in (r["Home"], r["Away"]):
                gid = {"wildcard": f"WC_{i + 1}", "divisional": f"DR_{i + 1}", "conference": f"CCG_{'AFC' if i == 0 else 'NFC'}", "super_bowl": "SB"}[key]
                last = (label, gid, r)
    if not last:
        return None
    label, gid, r = last
    home = r["Home"] == team
    pf, pa = int(r["Home_Score"] if home else r["Away_Score"]), int(r["Away_Score"] if home else r["Home_Score"])
    opp = r["Away"] if home else r["Home"]
    out = {"week": label, "opponent": opp, "at_home": bool(home), "for": pf, "against": pa, "result": "W" if pf > pa else "L" if pf < pa else "T", "detail": None,
           "game_id": str(gid), "replay": os.path.exists(adapter.replay_path(year, gid))}
    path = f"Games/{year}/GameLogs/{gid}_events.json"
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            out["detail"] = recap.game_recap(json.load(f), team, opp, {team: pf, opp: pa})
    return out


def _last_game_review(save):
    if save.get("regular_done"):
        review = _playoff_review(save)
        if review:
            return review
    year, team = save["year"], save["team"]
    sched = _sched(year)
    path = f"Games/{year}/season_results.csv"
    if sched is None or not os.path.exists(path):
        return None
    res = pd.read_csv(path)
    played = sched.iloc[:len(res)].assign(Home_Score=res["Home_Score"].values, Away_Score=res["Away_Score"].values)
    mine = played[(played["Home"] == team) | (played["Away"] == team)]
    if mine.empty:
        return None
    g = mine.iloc[-1]
    home = g["Home"] == team
    pf, pa = int(g["Home_Score"] if home else g["Away_Score"]), int(g["Away_Score"] if home else g["Home_Score"])
    opp = g["Away"] if home else g["Home"]
    from Game import memories, prime_time
    out = {"week": int(g["Week"]), "opponent": opp, "at_home": bool(home), "for": pf, "against": pa, "prime_time": (memories.safe(prime_time.of_game, save, g["GameId"]) or {}).get("label", ""),
           "result": "W" if pf > pa else "L" if pf < pa else "T", "detail": None,
           "game_id": str(g["GameId"]), "replay": os.path.exists(adapter.replay_path(year, g["GameId"]))}
    events_path = f"Games/{year}/GameLogs/{g['GameId']}_events.json"
    if os.path.exists(events_path):
        with open(events_path, encoding="utf-8") as f:
            out["detail"] = recap.game_recap(json.load(f), team, opp, {team: pf, opp: pa})
    return out


def _st_suggestions(save):
    try:
        from Game import views
        return views.st_suggestions(save)
    except Exception:  # noqa: BLE001 - un conseil ne doit jamais bloquer la page
        return None


def _discipline(opponent):
    """Points clés sur les lectures de la défense adverse (contain, feintes, traps)."""
    try:
        from FootballEngine import scouting
        return scouting.discipline_keys(roster.load_team(opponent))
    except Exception:  # noqa: BLE001 - un conseil ne doit jamais bloquer la page
        return []


def _suggestions(report):
    """Focus conseillés d'après le scouting de l'adversaire : [{focus, side, reason}]."""
    out = []
    if not report or not report.get("offense"):
        return out
    d, o = report.get("defense"), report["offense"]
    if d:
        if d["man_pct"] >= 45:
            out.append({"focus": "beat_man", "side": "offense", "reason": f"They play {d['man_pct']:.0f} % of man."})
        elif d["zone_pct"] >= 62:
            out.append({"focus": "beat_zone", "side": "offense", "reason": f"They play {d['zone_pct']:.0f} % of zone."})
        if d["blitz_pct"] >= 33:
            out.append({"focus": "protection", "side": "offense", "reason": f"Blitz {d['blitz_pct']:.0f} % of time."})
        if d["ypc_allowed"] >= 4.6:
            out.append({"focus": "run_inside", "side": "offense", "reason": f"They give up {d['ypc_allowed']:.1f} Yards per rush."})
    if o["pass_pct"] >= 62:
        out.append({"focus": "cover_short", "side": "defense", "reason": f"They pass {o['pass_pct']:.0f} % of time."})
    elif o["run_pct"] >= 47:
        out.append({"focus": "stop_inside", "side": "defense", "reason": f"They run {o['run_pct']:.0f} % of time."})
    if o["sack_pct"] >= 8:
        out.append({"focus": "pass_rush", "side": "defense", "reason": f"Their protection gives up {o['sack_pct']:.1f} % of sacks."})
    deep = next((x for x in o["pass_depth"] if x["name"] == "deep"), None)
    if deep and deep["share"] >= 20:
        out.append({"focus": "cover_deep", "side": "defense", "reason": f"{deep['share']:.0f} % of their passes are long."})
    return out


def selected_focus(save, game):
    plans = adapter.load_user_plans(save["year"], game["game_id"]) if game else {}
    mine = plans.get(save["team"])
    return (mine.get("offense", []), mine.get("defense", [])) if mine else ([], [])


def selected_double(save, game):
    """Joueurs adverses désignés pour le double team cette semaine : ({rushers}, {receivers}) d'identifiants."""
    plans = adapter.load_user_plans(save["year"], game["game_id"]) if game else {}
    mine = plans.get(save["team"]) or {}
    return list(mine.get("double_rushers") or []), list(mine.get("double_receivers") or [])


def double_options(opponent):
    """Candidats au double team chez l'adversaire : ses meilleurs rushers (attaque : on les aide à bloquer) et ses meilleurs receveurs (défense : on les double)."""
    sheet = roster.load_team(opponent)

    def row(p, value):
        return {"id": p.id, "name": p.name, "position": p.position, "value": round(float(value), 1), "grade": round(float(p.grade), 1)}
    rush = [row(p, p.mix(pass_rush_technique=.55, pass_rush_strength=.45)) for pos in ("DL", "LB") for p in sheet.at(pos, 5 if pos == "DL" else 3)]
    rec = [row(p, p.mix(route__running=.4, speed=.25, catching=.25, agility=.1)) for pos, n in (("WR", 4), ("TE", 2), ("RB", 1)) for p in sheet.at(pos, n)]
    return {"rushers": sorted(rush, key=lambda x: -x["value"])[:6], "receivers": sorted(rec, key=lambda x: -x["value"])[:6]}


def training_panel(save):
    """Réglages d'entraînement de la semaine (playbook / perso, équipes spéciales, football de situation, no huddle) : même panneau au camp, en pré-saison et en saison."""
    from Game import training
    rep = save.get("training_report") or {}
    return {"share": training.share(save), "options": training.SHARES,
            "report": rep if rep.get("year") == save.get("year") else None, "special_teams": {**training.st_view(save), "suggestions": _st_suggestions(save)},
            "situational": training.sit_view(save), "no_huddle": training.nh_view(save)}


def _week_label(save):
    """Libellé de la semaine de camp ou de pré-saison en cours (« Training camp — week 2 of 3 », « Preseason game 1 »)."""
    from Game import preseason
    st = preseason._state(save)
    if int(st["step"]) == 0:
        return f"Training camp — week {int(st.get('camp_week', 0)) + 1} of {preseason.camp_weeks(save)}"
    return f"Preseason game {min(int(st['step']), 3)}"


def meeting(save):
    """Tout ce que le coaches meeting affiche : dernier match, adversaire, rapport de scouting, focus et leur efficacité."""
    if save.get("phase") not in ("season", "preseason"):
        return {"available": False, "reason": "The coaches meeting takes place during the camp, the preseason and the season."}
    pre = save.get("phase") == "preseason"
    game = upcoming_game(save)
    review = None if pre else _last_game_review(save)
    playoffs = bool(save.get("regular_done")) and not pre
    nxt = next_playoff_game(save) if playoffs else None
    out = {"available": True, "preseason": pre, "week": _week_label(save) if pre else (nxt["round"] if nxt else int(save.get("week", 0)) + 1), "playoffs": playoffs, "next_game": game, "review": review,
           "can_coach": modes.runs_week(save), "can_plan": {"offense": modes.can_plan(save, "offense"), "defense": modes.can_plan(save, "defense")}, "can_scout": modes.controls_gm(save), "regular_done": playoffs, "round": nxt["round"] if nxt else None}
    if not game:                                                # semaine de bye, ou semaine de camp (pas d'adversaire) : seuls les entraînements se règlent
        return {**out, "bye": not playoffs and not pre, "scouting": None, "focus": None, "training": training_panel(save) if (pre or modes.runs_week(save)) else None}
    report = scouting_api.scouting_report(save, game["opponent"])
    team = roster.load_team(save["team"])
    off, dfn = selected_focus(save, game)
    if not modes.controls_coach(save) and not (off or dfn) and modes.mode_of(save) != "career":
        auto = gameplan.ai_plan(team, report)
        off, dfn = list(auto.offense), list(auto.defense)
    elif not (modes.can_plan(save, "offense") and modes.can_plan(save, "defense")):      # mode Carrière : le côté que vous ne dirigez est préparé par l'IA
        auto = gameplan.ai_plan(team, report)
        if not modes.can_plan(save, "offense"):
            off = list(auto.offense)
        if not modes.can_plan(save, "defense"):
            dfn = list(auto.defense)
    staff = scouting_api.staff_profile(game["opponent"])
    own = scouting_api.scouting_report(save, save["team"])
    out["scouting"] = {"report": {k: report.get(k) for k in ("team", "games", "record", "keys", "results", "detail")}, "staff": staff,
                       "special": {"opponent": report.get("special"), "you": own.get("special")},     # 2-minute / 5-minute offense : ce qu'ils ont montré, et ce que les autres savent de vous
                       "last_season": scouting_api.last_season(save, game["opponent"]) if int(report.get("games") or 0) < 4 else None,
                       "offense": _compact(report.get("offense")), "defense": _compact(report.get("defense"))}
    out["scouting"]["report"]["reads"] = _discipline(game["opponent"])          # à part : le bureau n'affiche que les 5 premiers points clés
    out["focus"] = {"max": gameplan.MAX_FOCUS, "offense_options": [{"id": k, "label": v} for k, v in gameplan.OFFENSE_FOCUS.items()],
                    "defense_options": [{"id": k, "label": v} for k, v in gameplan.DEFENSE_FOCUS.items()],
                    "offense": off, "defense": dfn,
                    "suggestions": _suggestions(report) or [{**x, "prior": True} for x in staff["prior"]],        # no game analyzed yet: the staff's reputation guides the plan
                    "quality_offense": round(gameplan.quality(team.oc.play_calling), 2), "quality_defense": round(gameplan.quality(team.dc.gameplanning), 2),
                    "points": gameplan.FOCUS_POINTS}
    sel_r, sel_v = selected_double(save, game)
    out["focus"]["double"] = {"max": gameplan.MAX_DOUBLE, "options": double_options(game["opponent"]), "rushers": sel_r, "receivers": sel_v}
    out["practice"] = _practice(save)
    out["training"] = training_panel(save)
    return out


def _practice(save):
    """Jeux travaillés cette semaine (play calling sheet + focus offensifs, à défaut la base offense) et maîtrise moyenne de votre attaque."""
    from Game import playbook_learning as PL
    plays = PL.user_week_plays(save)
    if not plays:
        return []
    players = PL.offense_players()
    mine = list(players.loc[players["team"] == save["team"], "player_id"])
    book = PL.Book(players)
    return [{"play": p, "label": PL.play_label(p), "mastery": round(sum(book.effective(pid, p) for pid in mine) / max(1, len(mine)), 1)} for p in plays]


def _compact(side):
    if not side:
        return None
    keep = ("pass_pct", "run_pct", "yds_per_play", "ypc", "yds_per_att", "sack_pct", "man_pct", "zone_pct", "blitz_pct", "blitz_third_pct",
            "ypc_allowed", "yds_per_play_allowed", "pressure_pct")
    return {k: side[k] for k in keep if k in side}


def set_focus(save, offense, defense, double=None):
    """`double` : {"rushers": [id], "receivers": [id]} joueurs adverses à doubler (rushers : attaque ; receveurs : défense) ; None = inchangé."""
    game = upcoming_game(save)
    if not game:
        raise ValueError("No games this week.")
    if not (modes.can_plan(save, "offense") and modes.can_plan(save, "defense")):         # mode Carrière : l'IA prépare le côté que vous ne dirigez pas
        auto = gameplan.ai_plan(roster.load_team(save["team"]), scouting_api.scouting_report(save, game["opponent"]))
        offense = offense if modes.can_plan(save, "offense") else list(auto.offense)
        defense = defense if modes.can_plan(save, "defense") else list(auto.defense)
    off, dfn = gameplan.validate(offense, defense)
    if double is not None:
        cur_r, cur_v = selected_double(save, game)
        double = {"rushers": list(double.get("rushers", [])) if modes.can_plan(save, "offense") else cur_r,
                  "receivers": list(double.get("receivers", [])) if modes.can_plan(save, "defense") else cur_v}
        if len(double["rushers"]) > gameplan.MAX_DOUBLE or len(double["receivers"]) > gameplan.MAX_DOUBLE:
            raise ValueError(f"At most {gameplan.MAX_DOUBLE} players to double team by side of ball.")
    from Game import week_days
    week_days.on_focus_set(save, game, off, dfn, double)             # enregistre le plan (entraînements déjà faits compris)
    write_save(save)
    return meeting(save)
