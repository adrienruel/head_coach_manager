"""
Serveur local du jeu (bibliothèque standard uniquement).

    python -m Game.server          # depuis la racine du projet, puis ouvrir http://localhost:8765
"""
import json
import os
import socket
import time
import sys
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import numpy as np

from Game.core import error_text, refusal
from Game import packages, hc_demands, saturday, career_stats, chemistry, cut_advice, dev_focus, position_change, gameweek, live_match, playbook_learning, playbook_view, playbook_create, play_designer, route_glossary, front_designer, pressure_designer, coverage_designer, playbook_import, predraft, team_preview, prospect_scouting, prospect_view, stats_view, training, week_days, day_calendar

from Game import farewell, franchise_hof, moments, rivalries, special_skills, skill_tree, weekly_report, record_watch, reviews, assistant_gm, delegation, career_points, goals, versions, job_market, deadline_day, engine, offseason_calendar, sim_to

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
PORT = int(os.environ.get("GAME_PORT", 8765))        # python -m Game.server --port 9000 (ou variable GAME_PORT)
UI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")


class Encoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return None if np.isnan(o) else float(o)
        if isinstance(o, (np.bool_,)):
            return bool(o)
        return super().default(o)


_last_overview = {}
STARTED_AT = time.strftime("%H:%M:%S")
PORT_IN_USE = PORT


def full_state():
    save = engine.load_save()
    needs = None
    if save["phase"] != "setup" and not engine.JOB["running"]:
        try:
            needs = engine.team_needs(save)
        except Exception:  # noqa: BLE001 - les besoins sont un confort d'affichage
            traceback.print_exc()
    global _last_overview
    if engine.JOB["running"] and _last_overview:                 # pendant une tâche, les fichiers sont en cours d'écriture
        overview = _last_overview
    else:
        overview = _last_overview = engine.overview(save)
    return {"phase": save["phase"], "job": engine.JOB, "overview": overview, "needs": needs,
            "server": {"pid": os.getpid(), "port": PORT_IN_USE, "started": STARTED_AT, "folder": os.getcwd()},
            "team": save.get("team"), "year": save.get("year"),
            "playbook_setup": save["phase"] != "setup" and not engine.JOB["running"] and playbook_create.wanted(save),
            "has_backup": bool(save.get("backup")), "backup": save.get("backup")}


# --- routes GET : (save, query) -> données
def _need_idle():
    if engine.JOB["running"]:
        raise RuntimeError("A task is in progress, please wait: " + engine.JOB["message"])


GET = {
    "/api/state": lambda s, q: full_state(),
    "/api/job": lambda s, q: engine.JOB,
    "/api/roster": lambda s, q: engine.roster_view(s),
    "/api/match_engine": lambda s, q: {"engine": s.get("match_engine", os.environ.get("FOOTBALL_ENGINE", "new")), "live_engine": s.get("live_engine", "2d"), "memories": bool(s.get("memories", True)), "legends": bool(s.get("legends", True)), "personas": bool(s.get("personas", True)), "special_skills": bool(s.get("special_skills", True)), "player_traits": bool(s.get("player_traits", True)), "ceremonies": farewell.enabled(s), "prime_time": bool(s.get("prime_time", True)), "rivalries": rivalries.enabled(s), "pressroom": bool(s.get("pressroom", True)), "rituals": bool(s.get("rituals", True)), "owner_whim": bool(s.get("owner_whim", True)), "weekly_report": weekly_report.enabled(s), "record_watch": record_watch.enabled(s), "season_goals": goals.enabled(s), "bidding_calls": bool(s.get("bidding_calls", True))},
    "/api/skill_tree": lambda s, q: skill_tree_view(s),
    "/api/skills": lambda s, q: special_skills.view(s),
    "/api/meeting": lambda s, q: gameweek.meeting(s),
    "/api/news": lambda s, q: __import__("Game.news", fromlist=["view"]).view(s),
    "/api/prospects": lambda s, q: prospect_view.view(s, (q.get("position") or [None])[0], (q.get("q") or [None])[0], (q.get("watch") or ["0"])[0] == "1"),
    "/api/predraft": lambda s, q: predraft.view(s),
    "/api/calendar": lambda s, q: offseason_calendar.view(s),
    "/api/sim_targets": lambda s, q: {"targets": sim_to.targets(s)},
    "/api/cut_advice": lambda s, q: cut_advice.advice(s),
    "/api/prospect_scouting": lambda s, q: prospect_scouting.view(s, (q.get("position") or [None])[0], (q.get("q") or [None])[0]),
    "/api/week_days": lambda s, q: week_days.view(s),
    "/api/day_calendar": lambda s, q: day_calendar.view(s, days=day_calendar.clamp_days((q.get("days") or [14])[0])) if s.get("team") and s.get("phase") in ("preseason", "season") else {"available": False, "reason": "The day by day calendar runs from training camp to the end of the regular season."},
    "/api/saturday": lambda s, q: saturday.view(s),
    "/api/call_sheet": lambda s, q: week_days.sheet_view(s),
    "/api/live": lambda s, q: live_match.state(s),
    "/api/power_rankings": lambda s, q: __import__("Game.power_rankings", fromlist=["view"]).view(s),
    "/api/pro_bowl": lambda s, q: __import__("Game.pro_bowl", fromlist=["view"]).view(s),
    "/api/live_show": lambda s, q: __import__("Game.show", fromlist=["view"]).view(s, live_match.CURRENT),
    "/api/training_camp": lambda s, q: playbook_learning.camp_view(s),
    "/api/defense_camp": lambda s, q: playbook_learning.defense_camp_view(s),
    "/api/playbook": lambda s, q: playbook_view.view(s),
    "/api/playbook_builder": lambda s, q: playbook_create.view(s, (q.get("side") or ["offense"])[0]),
    "/api/designer": lambda s, q: play_designer.view(s, (q.get("personnel") or ["11"])[0], (q.get("formation") or ["shotgun"])[0]),
    "/api/route_glossary": lambda s, q: route_glossary.view(),
    "/api/designer_result": lambda s, q: play_designer.test_result(s),
    "/api/front": lambda s, q: front_designer.view(s, (q.get("personnel") or ["4-3"])[0], (q.get("front") or ["base"])[0]),
    "/api/front_result": lambda s, q: front_designer.test_result(s),
    "/api/pressure": lambda s, q: pressure_designer.view(s, (q.get("personnel") or ["4-3"])[0]),
    "/api/pressure_result": lambda s, q: pressure_designer.test_result(s),
    "/api/coverage": lambda s, q: coverage_designer.view(s, (q.get("personnel") or ["4-3"])[0]),
    "/api/coverage_result": lambda s, q: coverage_designer.test_result(s),
    "/api/playbook_context": lambda s, q: playbook_import.context_file(s),
    "/api/defense_playbook": lambda s, q: playbook_view.defense_team_view(s),
    "/api/defense_calls": lambda s, q: playbook_view.defense_calls(s, (q.get("calls") or [""])[0]),
    "/api/concept_play": lambda s, q: play_designer.concept_call_view(s, (q.get("name") or [""])[0]),
    "/api/play_diagrams": lambda s, q: playbook_view.diagrams((q.get("formation") or [""])[0], (q.get("personnel") or [""])[0], (q.get("motion") or [""])[0]),
    "/api/schemes": lambda s, q: playbook_view.scheme_list(),
    "/api/scheme_preview": lambda s, q: playbook_view.scheme_preview((q.get("side") or ["offense"])[0], (q.get("scheme") or [""])[0]),
    "/api/team_history": lambda s, q: career_stats.team_history(career_stats.season_table(), (q.get("team") or [s.get("team")])[0]),
    "/api/season_leaders": lambda s, q: career_stats.leaders_by_season(career_stats.season_table(), (q.get("stat") or ["pass_yds"])[0],
                                                                       (q.get("position") or [None])[0]),
    "/api/replay": lambda s, q: live_match.replay(s, (q.get("game_id") or [None])[0]),
    "/api/boxscore": lambda s, q: __import__("Game.boxscore", fromlist=["build"]).build((q.get("year") or [s["year"]])[0], (q.get("game_id") or [None])[0]) or {"error": "No box score for this game (played before this feature, or the files were removed)."},
    "/api/scoreboard": lambda s, q: __import__("Game.boxscore", fromlist=["scoreboard"]).scoreboard(s, (q.get("week") or [None])[0]),
    "/api/notebook": lambda s, q: __import__("Game.notebook", fromlist=["view"]).view(s, (q.get("team") or [None])[0]),
    "/api/film_room": lambda s, q: __import__("Game.film_room", fromlist=["view"]).view(s, (q.get("team") or [None])[0], (q.get("year") or [None])[0]),
    "/api/film_live": lambda s, q: __import__("Game.film_room", fromlist=["live"]).live(s, live_match.CURRENT) if live_match.CURRENT else {"rows": [], "games": 0, "fields": [], "team": "", "year": s["year"]},
    "/api/film": lambda s, q: __import__("Game.film_view", fromlist=["view"]).view(s, (q.get("team") or [None])[0]),
    "/api/scouting": lambda s, q: engine.scouting_report(s, (q.get("team") or [None])[0] or None, (q.get("down") or [None])[0] or None,
                                                   (q.get("distance") or [None])[0] or None, (q.get("personnel") or [None])[0] or None, (q.get("year") or [None])[0] or None),
    "/api/stats": lambda s, q: stats_view.league_stats((q.get("year") or [None])[0], (q.get("team") or [None])[0] or None),
    "/api/player": lambda s, q: engine.player_detail(s, q["id"][0]),
    "/api/resign": lambda s, q: engine.resign_candidates(s),
    "/api/fa": lambda s, q: engine.free_agents(s, (q.get("pos") or [None])[0] or None, (q.get("q") or [None])[0] or None),
    "/api/draft": lambda s, q: engine.draft_state(s, tick_seconds=float(q["tick"][0]) if q.get("tick") else None),
    "/api/trade_data": lambda s, q: engine.trade_overview(s, q["team"][0]),
    "/api/teams": lambda s, q: engine.teams_info()["Team"].tolist(),
    "/api/coach_market": lambda s, q: engine.coach_hiring.state(s),
    "/api/coach_market_candidates": lambda s, q: engine.coach_hiring.candidates(s, q["role"][0], (q.get("q") or [None])[0] or None),
    "/api/gm_requests": lambda s, q: engine.gm_requests.view(s),
    "/api/goals": lambda s, q: goals.view(s),
    "/api/career_points_ready": lambda s, q: {"ready": career_points.ready(s)},
    "/api/career_points": lambda s, q: career_points.view(s),
    "/api/job_market": lambda s, q: job_market.view(s),
    "/api/assistant_gm": lambda s, q: assistant_gm.view(s),
    "/api/version": lambda s, q: versions.view(s),
    "/api/version_template": lambda s, q: versions.template((q.get("mode") or ["gm_coach"])[0]),
    "/api/delegation": lambda s, q: delegation.view(s),
    "/api/staff": lambda s, q: engine.staff.staff_view(s),
    "/api/staff_candidates": lambda s, q: engine.staff.candidates(s, q["role"][0], (q.get("q") or [None])[0] or None),
    "/api/league_block": lambda s, q: engine.league_block(s),
    "/api/player_career": lambda s, q: engine.player_career_sheet(s, q["id"][0]),
    "/api/records": lambda s, q: engine.league_records(s),
    "/api/all_pro": lambda s, q: __import__("Game.hall_of_fame", fromlist=["x"]).season_teams((q.get("year") or [None])[0]),
    "/api/moments": lambda s, q: moments.view(s),
    "/api/stories": lambda s, q: __import__("Game.stories", fromlist=["view"]).view(s),
    "/api/record_watch": lambda s, q: record_watch.view(s),
    "/api/report_info": lambda s, q: weekly_report.info(s),
    "/api/report": lambda s, q: weekly_report.view(s),
    "/api/report_play": lambda s, q: weekly_report.show_play(s, q["gid"][0], q["id"][0]),
    "/api/rivalries": lambda s, q: rivalries.view(s),
    "/api/honors": lambda s, q: honors(s),
    "/api/farewells": lambda s, q: farewell.view(s, (q.get("year") or [None])[0]),
    "/api/hof_ceremony": lambda s, q: farewell.ceremony((q.get("year") or [s["year"]])[0]),
    "/api/franchise_hof": lambda s, q: franchise_hof.view(s, (q.get("team") or [None])[0]),
    "/api/hall_of_fame": lambda s, q: __import__("Game.hall_of_fame", fromlist=["x"]).view((q.get("year") or [None])[0], limit=0 if q.get("brief") else 15),
    "/api/team_preview": lambda s, q: team_preview.view((q.get("preset") or [None])[0], q["team"][0]),
    "/api/presets": lambda s, q: {"presets": engine.presets.list_presets(), "default": engine.default_template(), "scenarios": engine.scenarios.listing(engine.presets), "modes": engine.modes.listing()},
    "/api/preseason": lambda s, q: __import__("Game.preseason", fromlist=["view"]).view(s),
    "/api/career": lambda s, q: __import__("Game.oc_career", fromlist=["view"]).view(s),
    "/api/needs": lambda s, q: engine.team_needs(s),
    "/api/extensions": lambda s, q: engine.extension_list(s),
    "/api/offers": lambda s, q: engine.trade_offers(s),
    "/api/league_team": lambda s, q: engine.league_team(s, q["team"][0]),
    "/api/league_all": lambda s, q: engine.league_all(s, (q.get("pos") or [""])[0], (q.get("q") or [""])[0], (q.get("sort") or ["grade"])[0], (q.get("desc") or ["1"])[0] == "1", int((q.get("offset") or ["0"])[0]), 50),
    "/api/deadline_state": lambda s, q: deadline_day.state(s),
    "/api/depth": lambda s, q: engine.depth_chart(s),
    "/api/packages": lambda s, q: packages.view(s),
    "/api/st_depth": lambda s, q: engine.st_depth(s),
    "/api/st_suggestions": lambda s, q: engine.st_suggestions(s),
    "/api/depth_pref": lambda s, q: {"youth": s.get("depth_youth")},
    "/api/progression": lambda s, q: engine.progression_view(s),
    "/api/dev_focus": lambda s, q: dev_focus.view(s),
    "/api/locker_room": lambda s, q: chemistry.view(s),
    "/api/roster_check": lambda s, q: engine.roster_issues(s),
    "/api/season": lambda s, q: engine.season_summary(s),
    "/api/review_draft": lambda s, q: reviews.review_draft(s),
    "/api/review_season": lambda s, q: reviews.season_review(s),
    "/api/hc_demands": lambda s, q: hc_demands.for_save(s),
    "/api/hc_fit": lambda s, q: hc_demands.fit_tags(s, ((q.get("ids") or [""])[0]).split(",")),
}


# --- routes POST : (save, body) -> résultat
def _job(name, fn):
    engine.run_job(name, fn)
    return {"started": True}


def post_coach_finish(s, b):
    """Clôt le marché des coachs ; en mode Coach (GM IA) l'intersaison se déroule ensuite d'elle-même."""
    engine.coach_hiring._require_market_step(s)
    return _after_coach_market(engine.coach_hiring.finish_market(s))


def post_coach_round(s, b):
    """Un tour du marché ; le dernier le clôt : la suite est alors la même que « Finish the market »."""
    result = engine.coach_hiring.advance_round(s)
    return _after_coach_market(result) if engine.load_save().get("phase") != "coach_hiring" else result


def _after_coach_market(result):
    save = engine.load_save()
    if not engine.modes.controls_gm(save):
        _job("Offseason", lambda p: engine.lifecycle.auto_offseason(engine.load_save(), p))
        result["offseason_started"] = True
    elif versions._next_step(save):
        _job("Offseason", versions.run)
        result["offseason_started"] = True
    return result


def post_new_game(s, b):
    live_match.abandon()
    return _job("New Game", lambda p: engine.new_game(b["team"], p, b.get("preset"), b.get("mode"), b.get("start"), b.get("character"), staff_step=True, setup=b.get("setup")))


def set_match_engine(engine_name):
    if engine_name not in ("old", "new"):
        raise ValueError("Unknown engine.")
    save = engine.load_save()
    save["match_engine"] = engine_name
    engine.write_save(save)
    os.environ["FOOTBALL_ENGINE"] = engine_name
    return {"engine": engine_name}


def set_personas(on):
    """Réputations (Game/personas.py) : tags, rachats et surnoms. Coupées, elles ne s'affichent plus et le risque d'incident redevient celui du caractère."""
    save = engine.load_save()
    save["personas"] = bool(on)
    engine.write_save(save)
    return {"personas": save["personas"]}


def set_player_traits(on):
    """Traits de joueurs (Game/traits.py). Coupés, plus aucun effet, chez vous comme chez l'IA."""
    save = engine.load_save()
    save["player_traits"] = bool(on)
    engine.write_save(save)
    return {"player_traits": save["player_traits"]}


def set_special_skills(on):
    """Compétences spéciales (Game/special_skills.py). Coupées, plus aucun effet, chez vous comme chez l'IA ; elles sont gardées pour le retour."""
    save = engine.load_save()
    save["special_skills"] = bool(on)
    engine.write_save(save)
    return {"special_skills": save["special_skills"]}


def set_ceremonies(on):
    """Écrans de départ, cérémonie du Hall of Fame et Hall of Fame de la franchise (Game/farewell.py, Game/franchise_hof.py). Coupés, plus rien ne s'ouvre et aucun scrutin ne vous est proposé."""
    save = engine.load_save()
    save["ceremonies"] = bool(on)
    engine.write_save(save)
    return {"ceremonies": save["ceremonies"]}


def calendar_next(save):
    """Joue l'étape en cours, puis celles que vous avez confiées (scouting d'avant-draft, semaines de free agency), sans dépasser la porte de la draft."""
    played = offseason_calendar.play_current(save, calls=True)
    more = []
    while played:
        sv = engine.load_save()
        cur = offseason_calendar.current_index(sv)
        if sv.get("phase") != "free_agency" or cur is None or offseason_calendar.STEPS[cur][2] == "draft" or versions._next_step(sv) is None:
            break
        more.append(offseason_calendar.play_current(sv))
    return {"played": played, "more": more, "calendar": offseason_calendar.view(engine.load_save())}


def skill_tree_view(save):
    """Arbres de compétences ; au premier passage d'une ancienne partie, les compétences d'expérience pas encore choisies sont rendues en points."""
    back = skill_tree.migrate(save) if save.get("team") and not (save.get("skills") or {}).get("tree") else 0
    if (save.get("skills") or {}).get("tree") and save.get("team"):
        if back:
            engine.write_save(save)
    return {**skill_tree.view(save), "refund": back}


def set_flag(name, on):
    """Réglage simple de la partie (Season > Settings) : save[name]."""
    save = engine.load_save()
    save[name] = bool(on)
    engine.write_save(save)
    return {name: save[name]}


def set_prime_time(on):
    """Affiches de prime time et semaines courtes (Game/prime_time.py), à partir de la saison suivante : le programme de la saison en cours ne change pas."""
    save = engine.load_save()
    save["prime_time"] = bool(on)
    engine.write_save(save)
    return {"prime_time": save["prime_time"]}


def honors(save):
    """Ce qui attend le joueur : écrans à montrer une fois, scrutin de la franchise."""
    return {"pending": farewell.pending(save), "ballot": bool(farewell.enabled(save) and franchise_hof.open_ballot(save)), "hof_years": farewell.classes()}


def rename_player(save, player_id, text):
    from Game import personas
    return personas.rename(save, player_id, text)


def set_legends(on):
    """Prospects emblématiques (Draft/legends.py) : la prochaine classe de draft en reçoit ou non. Ceux déjà arrivés restent."""
    save = engine.load_save()
    save["legends"] = bool(on)
    engine.write_save(save)
    return {"legends": save["legends"]}


def set_memories(on):
    """Journal des souvenirs (Game/memories.py) : activé ou non pour cette partie. Ce qui est déjà écrit reste dans la sauvegarde."""
    save = engine.load_save()
    save["memories"] = bool(on)
    engine.write_save(save)
    return {"memories": save["memories"]}


def set_live_engine(engine_name):
    """Moteur des matchs joués en direct : « 2d » (replay de chaque action, par défaut) ou « abstract »."""
    if engine_name not in ("2d", "abstract"):
        raise ValueError("Unknown engine")
    save = engine.load_save()
    save["live_engine"] = engine_name
    engine.write_save(save)
    return {"live_engine": engine_name}


def post_resign_finish(s, b):
    return _job("Re-signings ended", lambda p: (p("AI teams re-sign their players..."), engine.finish_resign(engine.load_save()), versions.run(p)))


def post_fa_finish(s, b):
    def run(progress):
        save = engine.load_save()
        progress("AI teams are signing free agents...")
        for label in offseason_calendar.finish_all(save):          # le scouting et les semaines de FA qui restent se jouent dans l'ordre du calendrier
            progress(f"Schedule: {label}")
        save = engine.load_save()
        n = engine.finish_free_agency(save)
        engine.prepare_draft(save, progress)
        progress(f"Free agency finished ({n} AI signings). Draft ready.")
        versions.run(progress)
    return _job("Free agency", run)


def post_delegated_run(s, b):
    """Vous venez de confier l'étape en cours : votre staff la joue, puis la suite confiée, jusqu'à votre prochaine décision."""
    if versions._next_step(s) is None:
        raise ValueError("Nothing to play for you here: this step is yours.")
    return _job("Your staff takes over", versions.run)


def post_draft_finish(s, b):
    return _job("Draft end", lambda p: (engine.finish_draft(engine.load_save(), p), versions.run(p)))


def post_sim_season(s, b):
    live_match.guard()
    return _job("Season", lambda p: engine.play_season(engine.load_save(), p))


def post_season_start(s, b):
    live_match.guard()
    return _job("Start of Season", lambda p: engine.start_season(engine.load_save(), p))


def post_season_sim(s, b):
    live_match.guard()
    return _job("Simulation", lambda p: engine.sim_weeks(engine.load_save(), b.get("weeks", 1), p))


def post_season_sim_until(s, b):
    live_match.guard()
    return _job("Simulation", lambda p: engine.sim_until(engine.load_save(), b.get("until"), p))


def post_sim_to(s, b):
    live_match.guard()
    if not b.get("target"):
        raise ValueError("Choose a target.")
    return _job("Simulation", lambda p: sim_to.run(engine.load_save(), b["target"], p))


def post_season_playoffs(s, b):
    live_match.guard()
    return _job("Playoffs", lambda p: engine.sim_playoffs(engine.load_save(), p))


def post_playoff_round(s, b):
    live_match.guard()
    return _job("Playoff round", lambda p: engine.sim_playoffs(engine.load_save(), p, one_round=True))


def post_next_year(s, b):
    return _job("New Offseason", engine.next_year)


def post_reset(s, b):
    _need_idle()
    live_match.abandon()
    if os.path.exists(engine.SAVE_PATH):
        os.remove(engine.SAVE_PATH)
    return {"ok": True}


POST = {
    "/api/new_game": post_new_game,
    "/api/scenario_start": lambda s, b: live_match.abandon() or _job("Scenario", lambda p: engine.start_scenario(b["id"], p, b.get("mode"), b.get("team"), b.get("character"), b.get("setup"))),
    "/api/home": lambda s, b: live_match.abandon() or engine.go_home(),
    "/api/preset_save": lambda s, b: engine.preset_save(s, b.get("label", "")),
    "/api/preset_load": lambda s, b: live_match.abandon() or engine.preset_load(b["name"]),
    "/api/preset_delete": lambda s, b: engine.presets.delete(b["name"]) or {"ok": True},
    "/api/preset_regen": lambda s, b: engine.presets.delete(engine.presets.READY) or {"ok": True},
    "/api/release": lambda s, b: engine.release_player(s, b["player_id"]),
    "/api/resign_option": lambda s, b: engine.exercise_option(s, b["player_id"]),
    "/api/coach_bid": lambda s, b: engine.coach_hiring.place_bid(s, b["role"], b["coach_id"], b["salary"], b["years"]),
    "/api/coach_bid_cancel": lambda s, b: engine.coach_hiring.cancel_bid(s, b["role"], b["coach_id"]),
    "/api/coach_poach_answer": lambda s, b: engine.coach_hiring.answer_poach(s, b["coach_id"], bool(b["keep"])),
    "/api/preseason_observe": lambda s, b: __import__("Game.preseason", fromlist=["observe"]).observe(s, b["player_id"]),
    "/api/preseason_advance": lambda s, b: live_match.guard() or _job("Preseason", lambda p: __import__("Game.preseason", fromlist=["advance"]).advance(engine.load_save(), progress=p)),
    "/api/career_offer_decline": lambda s, b: __import__("Game.oc_career", fromlist=["decline_offer"]).decline_offer(s, b["id"]),
    "/api/career_offer": lambda s, b: __import__("Game.oc_career", fromlist=["apply_offer"]).apply_offer(s, b["id"], years=b.get("years")),
    "/api/coach_firing_done": lambda s, b: engine.coach_hiring.end_firing(s),
    "/api/coach_round": post_coach_round,
    "/api/coach_finish": lambda s, b: post_coach_finish(s, b),
    "/api/staff_fire": lambda s, b: engine.staff.fire_coach(s, b["role"]),
    "/api/job_quit": lambda s, b: job_market.quit_job(s),
    "/api/assistant_hire": lambda s, b: assistant_gm.hire(s, b["gm_id"], b.get("years", 2)),
    "/api/assistant_release": lambda s, b: assistant_gm.release(s),
    "/api/delegation_set": lambda s, b: delegation.set_delegation(s, b["key"], b.get("delegated", True)),
    "/api/job_accept": lambda s, b: job_market.accept(s, b["id"], b["years"]),
    "/api/career_points_spend": lambda s, b: career_points.spend(s, b["sheet"], b["attribute"], b.get("steps", 1)),
    "/api/staff_hire": lambda s, b: engine.staff.hire_coach(s, b["role"], b["coach_id"], b["years"]),
    "/api/gm_request": lambda s, b: engine.gm_requests.set_request(s, b["kind"], b["value"], b.get("on", True)),
    "/api/week_plan": lambda s, b: engine.set_week_plan(s, b["practice"], b["plan"]),
    "/api/restructure": lambda s, b: engine.restructure_contract(s, b["player_id"]),
    "/api/resign_tag": lambda s, b: engine.tag_player(s, b["player_id"]),
    "/api/resign_offer": lambda s, b: engine.offer_resign(s, b["player_id"], b["salary"], b["years"], b.get("guarantee")),
    "/api/resign_finish": post_resign_finish,
    "/api/udfa": lambda s, q: __import__("Game.udfa", fromlist=["x"]).view(s),
    "/api/udfa_sign": lambda s, b: __import__("Game.udfa", fromlist=["x"]).sign(s, b.get("player_ids", [])),
    "/api/udfa_finish": lambda s, b: __import__("Game.udfa", fromlist=["x"]).finish(s),
    "/api/fa_sign": lambda s, b: engine.sign_free_agent(s, b["player_id"], b["salary"], b["years"], b.get("guarantee")),
    "/api/fa_bid": lambda s, b: engine.place_fa_bid(s, b["player_id"], b["salary"], b["years"], b.get("guarantee")),
    "/api/fa_call": lambda s, b: engine.answer_fa_call(s, b["player_id"], b.get("action"), b.get("salary"), b.get("years"), b.get("guarantee")),
    "/api/fa_cancel": lambda s, b: engine.cancel_fa_bid(s, b["player_id"]),
    "/api/fa_fill": lambda s, b: {"ai_signed": len(engine.roster_fill_round(s))},
    "/api/fa_week": lambda s, b: (offseason_calendar.assert_current(s, "fa_week"), engine.advance_fa_week(s, calls=True))[1],
    "/api/fa_finish": post_fa_finish,
    "/api/trade_eval": lambda s, b: engine.evaluate_player_trade(s, b["team"], b.get("give", []), b.get("get", []), b.get("give_picks", []), b.get("get_picks", [])),
    "/api/trade_execute": lambda s, b: engine.execute_player_trade(s, b["team"], b.get("give", []), b.get("get", []), b.get("give_picks", []), b.get("get_picks", [])),
    "/api/deadline_start": lambda s, b: deadline_day.start(s),
    "/api/deadline_decline": lambda s, b: deadline_day.decline(s, b["id"]),
    "/api/deadline_finish": lambda s, b: deadline_day.finish(s),
    "/api/shop_player": lambda s, b: engine.shop_player(s, b["player_id"]),
    "/api/block": lambda s, b: engine.set_block(s, b["player_id"], b["on"]),
    "/api/swap_accept": lambda s, b: engine.accept_swap(s, b["team"], b["give"], b["get"]),
    "/api/offer_accept": lambda s, b: engine.accept_offer(s, b["team"], b["player_id"], b["picks"]),
    "/api/depth_set": lambda s, b: engine.set_depth(s, b["position"], b["order"]),
    "/api/packages_set": lambda s, b: packages.set_slot(s, b),
    "/api/depth_reset": lambda s, b: engine.reset_depth(s, b["position"]),
    "/api/st_depth_set": lambda s, b: engine.set_st_depth(s, b["phase"], b["slot"], b.get("player_id")),
    "/api/st_depth_reset": lambda s, b: engine.reset_st_depth(s, b.get("phase")),
    "/api/depth_youth": lambda s, b: engine.set_depth_youth(s, b.get("youth")),
    "/api/roster_flag": lambda s, b: engine.set_roster_flag(s, b["player_id"], b.get("flag")),
    "/api/new_job": lambda s, b: engine.take_new_job(s, b["team"]),
    "/api/extend": lambda s, b: engine.extend_player(s, b["player_id"], b["salary"], b["years"], b.get("guarantee")),
    "/api/draft_pick": lambda s, b: engine.user_pick(s, b["player_id"]) or {"ok": True},
    "/api/draft_auto": lambda s, b: engine.user_auto_pick(s) or {"ok": True},
    "/api/draft_offer": lambda s, b: engine.respond_trade_offer(s, b["accept"]) or {"ok": True},
    "/api/draft_shop": lambda s, b: engine.shop_pick(s),
    "/api/draft_shop_accept": lambda s, b: engine.accept_shop(s, b["index"]) or {"ok": True},
    "/api/draft_proposal": lambda s, b: engine.respond_trade_proposal(s, b["accept"]) or {"ok": True},
    "/api/draft_sim": lambda s, b: engine.draft_sim(s, b["mode"], b.get("pick")),
    "/api/draft_skip": lambda s, b: engine.skip_to_my_pick(s) or {"ok": True},
    "/api/draft_speed": lambda s, b: engine.set_draft_speed(s, b["seconds"]) or {"ok": True},
    "/api/draft_sim_rest": lambda s, b: engine.sim_draft_rest(s) or {"ok": True},
    "/api/draft_finish": post_draft_finish,
    "/api/delegated_run": post_delegated_run,
    "/api/auto_fix_roster": lambda s, b: engine.auto_fix_roster(s) or {"ok": True},
    "/api/sim_season": post_sim_season,
    "/api/season_start": post_season_start,
    "/api/prospect_watch": lambda s, b: prospect_view.watch(s, b["player_id"], bool(b.get("on", True))),
    "/api/predraft_pick": lambda s, b: predraft.pick(s, b["event"], b.get("targets", [])),
    "/api/predraft_next": lambda s, b: (offseason_calendar.assert_current(s, "predraft"), predraft.next_stage(s))[1],
    "/api/calendar_next": lambda s, b: calendar_next(s),
    "/api/version_set": lambda s, b: versions.set_version(s, b.get("version")),
    "/api/feature_set": lambda s, b: versions.set_feature(s, b.get("key"), b.get("on")),
    "/api/preseason_staff": lambda s, b: live_match.guard() or _job("Preseason", versions.play_preseason),
    "/api/news_generate": lambda s, b: __import__("Game.news", fromlist=["generate_prospects_now"]).generate_prospects_now(s),
    "/api/news_mode": lambda s, b: __import__("Game.news", fromlist=["set_mode"]).set_mode(s, b.get("mode")),
    "/api/prospect_scout": lambda s, b: prospect_scouting.assign(s, b.get("positions", []), b.get("players", [])),
    "/api/week_training": lambda s, b: week_days.set_training(s, b["day"], b.get("offense"), b.get("defense")),
    "/api/week_advance": lambda s, b: week_days.advance(s),
    "/api/day_plan_set": lambda s, b: day_calendar.set_plan(s, b.get("date"), b.get("am"), b.get("pm"), b.get("eve")),
    "/api/day_plan_clear": lambda s, b: day_calendar.clear_plan(s, b.get("date")),
    "/api/day_next": lambda s, b: day_calendar.next_day(s),
    "/api/day_skip_to": lambda s, b: day_calendar.skip_to(s, b.get("target")),
    "/api/press_answer": lambda s, b: saturday.answer(s, b["index"], b["choice"]),
    "/api/team_speech": lambda s, b: saturday.give_speech(s, b["speech"]),
    "/api/week_skip": lambda s, b: week_days.skip_to_game(s),
    "/api/call_sheet_auto": lambda s, b: week_days.set_sheet_auto(s, b.get("on"), b.get("side") or "offense"),
    "/api/call_sheet_set": lambda s, b: week_days.set_sheet(s, b.get("sheet") or {}, b.get("side") or "offense"),
    "/api/call_sheet_fill": lambda s, b: week_days.fill_sheet(s, b.get("only"), b.get("side") or "offense", bool(b.get("replace"))),
    "/api/meeting_focus": lambda s, b: gameweek.set_focus(s, b.get("offense", []), b.get("defense", []), b.get("double")),
    "/api/live_start": lambda s, b: live_match.start_pro_bowl(s, b.get("mode")) if b.get("game") == "pro_bowl" else live_match.start(s, b.get("mode")),
    "/api/pro_bowl_sim": lambda s, b: live_match.guard() or __import__("Game.pro_bowl", fromlist=["simulate"]).simulate(s),
    "/api/training_camp_run": lambda s, b: playbook_learning.keep_camp_draft(s, "training_camp", b.get("plays"), b.get("players")) if b.get("draft") else playbook_learning.run_camp(s, b.get("plays"), b.get("players")),
    "/api/defense_camp_run": lambda s, b: playbook_learning.keep_camp_draft(s, "defense_camp", b.get("keys"), b.get("players")) if b.get("draft") else playbook_learning.run_defense_camp(s, b.get("keys"), b.get("players")),
    "/api/training_focus": lambda s, b: training.set_share(s, b.get("playbook")),
    "/api/dev_focus_many": lambda s, b: dev_focus.set_many(s, b["player_ids"], b.get("focus")),
    "/api/locker_request": lambda s, b: chemistry.answer_request(s, b["player_id"], b.get("answer")),
    "/api/captains_set": lambda s, b: chemistry.set_captains(s, b.get("ids") or []),
    "/api/team_building": lambda s, b: week_days.set_team_building(s, b.get("on")),
    "/api/dev_focus_set": lambda s, b: dev_focus.set_focus(s, b["player_id"], b.get("focus")),
    "/api/position_change": lambda s, b: position_change.change(s, b["player_id"], b["position"], b.get("role")),
    "/api/st_practice": lambda s, b: training.set_st_share(s, b.get("share")),
    "/api/sit_practice": lambda s, b: training.set_sit_share(s, b.get("share")),
    "/api/nh_practice": lambda s, b: training.set_nh_share(s, b.get("share")),
    "/api/team_settings": lambda s, b: playbook_view.save_settings(s, b),
    "/api/playbook_choice": lambda s, b: playbook_view.set_choice(s, b),
    "/api/playbook_quick": lambda s, b: playbook_create.quick(s, b),
    "/api/playbook_save": lambda s, b: playbook_create.save_design(s, b),
    "/api/playbook_remove": lambda s, b: playbook_create.delete(s, b),
    "/api/playbook_skip": lambda s, b: playbook_create.dismiss(s, b),
    "/api/designer_preview": lambda s, b: play_designer.preview(s, b),
    "/api/front_preview": lambda s, b: front_designer.preview(s, b),
    "/api/front_test": lambda s, b: front_designer.start_test(s, b),
    "/api/front_save": lambda s, b: front_designer.save_front(s, b),
    "/api/front_delete": lambda s, b: front_designer.delete_front(s, b),
    "/api/pressure_test": lambda s, b: pressure_designer.start_test(s, b),
    "/api/pressure_save": lambda s, b: pressure_designer.save_pressure(s, b),
    "/api/pressure_delete": lambda s, b: pressure_designer.delete_pressure(s, b),
    "/api/coverage_test": lambda s, b: coverage_designer.start_test(s, b),
    "/api/coverage_save": lambda s, b: coverage_designer.save_coverage(s, b),
    "/api/coverage_delete": lambda s, b: coverage_designer.delete_coverage(s, b),
    "/api/playbook_check": lambda s, b: playbook_import.check(s, b),
    "/api/playbook_import": lambda s, b: playbook_import.apply(s, b),
    "/api/designer_label": lambda s, b: play_designer.label_plays(s, b),
    "/api/designer_test": lambda s, b: play_designer.start_test(s, b),
    "/api/designer_save": lambda s, b: play_designer.save_play(s, b),
    "/api/designer_delete": lambda s, b: play_designer.delete_play(s, b),
    "/api/designer_formation_save": lambda s, b: play_designer.save_formation(s, b),
    "/api/designer_formation_delete": lambda s, b: play_designer.delete_formation(s, b),
    "/api/designer_procedure_save": lambda s, b: play_designer.save_procedure(s, b),
    "/api/designer_procedure_delete": lambda s, b: play_designer.delete_procedure(s, b),
    "/api/designer_concept_save": lambda s, b: play_designer.save_concept(s, b),
    "/api/designer_concept_delete": lambda s, b: play_designer.delete_concept(s, b),
    "/api/notebook_put": lambda s, b: __import__("Game.notebook", fromlist=["put"]).put(s, b),
    "/api/notebook_drop": lambda s, b: __import__("Game.notebook", fromlist=["drop"]).drop(s, b),
    "/api/preseason_show": lambda s, b: __import__("Game.film_view", fromlist=["set_preseason"]).set_preseason(s, b.get("choice")),
    "/api/season_start_shift": lambda s, b: __import__("Game.preseason", fromlist=["set_start_shift"]).set_start_shift(s, b.get("shift")),
    "/api/sit_focus": lambda s, b: training.set_sit_focus(s, b.get("situation")),
    "/api/live_decide": lambda s, b: live_match.decide(s, b),
    "/api/live_close": lambda s, b: live_match.close(s),
    "/api/match_engine": lambda s, b: set_match_engine(b.get("engine")),
    "/api/live_engine": lambda s, b: set_live_engine(b.get("engine")),
    "/api/personas": lambda s, b: set_personas(b.get("on")),
    "/api/moment_answer": lambda s, b: moments.answer(s, b.get("id"), b.get("choice")),
    "/api/moment_delegate": lambda s, b: moments.delegate(s, b.get("id")),
    "/api/pressroom_set": lambda s, b: set_flag("pressroom", b.get("on")),
    "/api/record_watch_set": lambda s, b: set_flag("record_watch", b.get("on")),
    "/api/season_goals_set": lambda s, b: set_flag("season_goals", b.get("on")),
    "/api/bidding_calls_set": lambda s, b: set_flag("bidding_calls", b.get("on")),
    "/api/weekly_report_set": lambda s, b: set_flag("weekly_report", b.get("on")),
    "/api/report_seen": lambda s, b: weekly_report.seen(s, b.get("key")),
    "/api/rituals_set": lambda s, b: set_flag("rituals", b.get("on")),
    "/api/owner_whim_set": lambda s, b: set_flag("owner_whim", b.get("on")),
    "/api/rivalries_set": lambda s, b: set_flag("rivalries", b.get("on")),
    "/api/prime_time": lambda s, b: set_prime_time(b.get("on")),
    "/api/ceremonies": lambda s, b: set_ceremonies(b.get("on")),
    "/api/honors_seen": lambda s, b: farewell.mark_seen(s, b.get("what")),
    "/api/farewell_job": lambda s, b: farewell.offer_job(s, b.get("coach_id")),
    "/api/franchise_vote": lambda s, b: franchise_hof.vote(s, b.get("id")),
    "/api/special_skills": lambda s, b: set_special_skills(b.get("on")),
    "/api/player_traits": lambda s, b: set_player_traits(b.get("on")),
    "/api/skill_learn": lambda s, b: skill_tree.buy(s, b.get("skill"), b.get("role")),
    "/api/skill_use": lambda s, b: special_skills.use(s, b.get("skill"), b.get("player_id"), b.get("choice")),
    "/api/nickname": lambda s, b: rename_player(s, b.get("player_id"), b.get("nickname")),
    "/api/legends": lambda s, b: set_legends(b.get("on")),
    "/api/memories": lambda s, b: set_memories(b.get("on")),
    "/api/season_sim": post_season_sim,
    "/api/season_sim_until": post_season_sim_until,
    "/api/sim_to": post_sim_to,
    "/api/season_playoffs": post_season_playoffs,
    "/api/playoff_round": post_playoff_round,
    "/api/next_year": post_next_year,
    "/api/reset": post_reset,
}
# routes qui lisent/modifient les CSV : interdites pendant une tâche longue
READ_ONLY_ROUTES = {"/api/state", "/api/job", "/api/reset"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # silence
        pass

    def _send(self, code, payload, ctype="application/json"):
        body = payload if isinstance(payload, bytes) else json.dumps(payload, cls=Encoder, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype != "application/octet-stream" else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _dispatch(self, table, body):
        url = urlparse(self.path)
        route = table.get(url.path)
        if route is None:
            return self._send(404, {"error": "Unknown route"})
        try:
            if engine.JOB["running"] and url.path not in READ_ONLY_ROUTES:
                return self._send(409, {"error": "A task is in progress: " + engine.JOB["message"]})
            with engine._lock:
                save = engine.load_save() if url.path != "/api/job" else None       # /api/job n'a pas besoin de la sauvegarde
                if table is POST:
                    engine.modes.check_route(save, url.path, body)
                result = route(save, body if table is POST else parse_qs(url.query))
            self._send(200, result)
        except Exception as e:  # noqa: BLE001
            if not refusal(e):
                traceback.print_exc()
            self._send(400, {"error": error_text(e)})

    def do_GET(self):
        if not self._local_request():
            return self._send(403, {"error": "Request refused (non-local origin)"})
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            with open(os.path.join(UI_DIR, "index.html"), "rb") as f:
                return self._send(200, f.read(), "text/html")
        if path.startswith("/static/"):                       # modules de l'interface (css / js), confinés au dossier ui
            full = os.path.normpath(os.path.join(UI_DIR, path[len("/static/"):]))
            ctype = {".css": "text/css", ".js": "application/javascript", ".svg": "image/svg+xml"}.get(os.path.splitext(full)[1])
            if ctype and full.startswith(UI_DIR + os.sep) and os.path.isfile(full):
                with open(full, "rb") as f:
                    return self._send(200, f.read(), ctype)
            return self._send(404, {"error": "File not found"})
        self._dispatch(GET, None)

    def _local_request(self):
        """Refuse les requêtes venues d'une autre page web (CSRF) ou d'un nom d'hôte étranger (DNS rebinding)."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
        if host not in LOCAL_HOSTS:
            return False
        origin = self.headers.get("Origin")
        if origin and (urlparse(origin).hostname or "").lower() not in LOCAL_HOSTS:
            return False
        return True

    def do_POST(self):
        if not self._local_request():
            return self._send(403, {"error": "Request refused (non-local origin)"})
        if "application/json" not in (self.headers.get("Content-Type") or "").lower():
            return self._send(415, {"error": "Content-Type application/json requis"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("corps JSON : objet attendu")
        except (ValueError, json.JSONDecodeError) as e:
            return self._send(400, {"error": f"Invalid request body: {e}"})
        self._dispatch(POST, body)


class GameServer(ThreadingHTTPServer):
    """
    Serveur HTTP qui REFUSE de partager un port déjà occupé. Sous Windows, le réglage par défaut (SO_REUSEADDR) laisse deux
    serveurs écouter sur le même port : un ancien serveur resté ouvert continuait alors de répondre à la place du nouveau
    (ancien code, ancienne partie), sans aucun message d'erreur.
    """
    allow_reuse_address = False
    request_queue_size = 64                 # la page demande une cinquantaine de fichiers d'un coup : avec 5 places (défaut), une machine chargée en refusait un et le jeu ne s'ouvrait pas

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def bind(start_port, handler, tries=20):
    """
    Ouvre le serveur sur `start_port`, ou sur le premier port libre suivant si un autre serveur (par exemple un ancien
    Game.server resté ouvert) l'occupe déjà. Retourne (serveur, port).
    """
    last_error = None
    for port in range(start_port, start_port + tries):
        try:
            return GameServer(("127.0.0.1", port), handler), port
        except OSError as e:
            last_error = e
    raise OSError(f"No free port between {start_port} and {start_port + tries - 1}: {last_error}")


def main():
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # racine du projet
    sys.path.insert(0, os.getcwd())
    global PORT
    if "--port" in sys.argv:
        PORT = int(sys.argv[sys.argv.index("--port") + 1])
    if "--resume" in sys.argv:
        print("Resume the ongoing game (--resume).")
        try:
            from Game import lifecycle
            lifecycle.ensure_fullbacks()                           # partie commencée avant le poste de fullback : ses données passent au nouveau modèle
            lifecycle.ensure_qb_weights()                          # et avant la note de QB calée sur le moteur
        except Exception:  # noqa: BLE001 - une migration ratée ne doit pas empêcher d'ouvrir le jeu
            traceback.print_exc()
    else:
        try:
            name = engine.fresh_start()
            print(f"New game: data reset to the preset \"{name}\" "
                  f"(the previous game is in the 'autosave' preset). Use --resume to resume.")
        except Exception:  # noqa: BLE001 - un échec de remise à zéro ne doit pas empêcher d'ouvrir le jeu
            traceback.print_exc()
            print("WARNING: The game reset failed (details above). The game starts anyway on the screen "
                  "welcome; your data has not been deleted. If the error is 'Access denied', close what uses the "
                  "project files (Excel, OneDrive sync) and resubmit.")
            try:
                engine.write_save({"phase": "setup"})
            except Exception:  # noqa: BLE001
                traceback.print_exc()
    server, port = bind(PORT, Handler)
    global PORT_IN_USE
    PORT_IN_USE = port
    url = f"http://localhost:{port}"
    if port != PORT:
        print(f"WARNING: the port {PORT} is already used by another server (probably an old Game.server left open). "
              f"This server uses port {port} : open {url} (the previous tab shows the previous game).")
    print(f"Game available on {url}  (Ctrl+C to stop)")
    if not os.environ.get("NO_BROWSER"):
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            pass
    server.serve_forever()


if __name__ == "__main__":
    main()
