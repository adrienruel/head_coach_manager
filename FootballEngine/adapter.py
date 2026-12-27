"""
Passerelle avec le reste du jeu : même contrat que MatchEngine.match_engine.simulate_match (fichiers de journal et de statistiques
dans Games/<année>/GameLogs, résultat sous forme de dictionnaire). Active avec la variable d'environnement FOOTBALL_ENGINE=new.
Le flux complet d'événements est enregistré en plus (<id>_events.json) pour les renderers.
"""
import dataclasses
import gzip
import json
import os

import pandas as pd

from FootballEngine import callsheet, gameplan, roster, season_tendencies
from FootballEngine.game import STAT_FIELDS, simulate_game
from Game import traits
from Game import weather as WX
from Game.injury_draw import InjuryDraw


def format_time(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def _plain_score(score):
    """Score en types Python simples : avec numpy 2, str() d'un np.str_ / np.int64 donne « np.str_('Bears') », illisible pour ast.literal_eval."""
    return {str(k): int(v) for k, v in dict(score).items()}


def play_log_rows(result):
    rows = []
    for ev in result.events:
        if ev.type in ("kickoff", "extra_point", "two_point", "timeout", "injury"):
            continue
        s, n = ev.situation, ev.next_situation
        rows.append({"play_id": ev.play_id, "quarter": s.quarter, "time": format_time(s.clock), "time_elapsed": ev.seconds,
                     "play_type": {"run": "run", "pass": "pass", "sack": "pass", "field_goal": "kick", "punt": "punt"}.get(ev.type, ev.type),
                     "result": ev.result, "offense": s.offense, "down": s.down, "distance": s.distance, "start_field_position": s.yard_line,
                     "end_field_position": n.yard_line if n else s.yard_line, "score": _plain_score(ev.score_after), "yards_gained": ev.yards,
                     "personnel": ev.offense_call.get("personnel", "")})
    if not rows:
        rows.append({"play_id": 1, "quarter": 1, "time": "15:00", "time_elapsed": 0, "play_type": "none", "result": "", "offense": "",
                     "down": 1, "distance": 10, "start_field_position": 25, "end_field_position": 25, "score": _plain_score(result.score),
                     "yards_gained": 0, "personnel": ""})
    rows[-1]["score"] = _plain_score(result.score)                 # play_season lit le score final dans la dernière ligne
    return rows


def gameplans_path(year):
    return f"Games/{year}/gameplans.json"


def perks_path(year):
    return f"Games/{year}/strategy_perks.json"


def load_perks(year):
    """Arbres de stratégie des head coachs (Game/strategy_perks.py) : {équipe: [off_mind, off_good, ...]} ; vide si le fichier n'existe pas."""
    path = perks_path(year)
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def load_user_plans(year, game_id):
    """Plans de match choisis par le joueur pour ce match : {équipe: {offense: [...], defense: [...]}} (vide si aucun)."""
    path = gameplans_path(year)
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f).get(str(game_id), {})


def save_user_plan(year, game_id, team, offense, defense, weights=None, double_rushers=(), double_receivers=()):
    path = gameplans_path(year)
    data = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    data.setdefault(str(game_id), {})[team] = {"offense": list(offense), "defense": list(defense), **({"weights": dict(weights)} if weights else {}),
                                         **({"double_rushers": list(double_rushers)} if double_rushers else {}), **({"double_receivers": list(double_receivers)} if double_receivers else {})}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def callsheets_path(year, side="offense"):
    return f"Games/{year}/callsheets{'' if side == 'offense' else '_' + side}.json"


def load_call_sheet(year, team, side="offense"):
    """Play calling sheet de l'équipe pour cette saison (à défaut, celle des saisons précédentes : la feuille se reporte d'année en année)."""
    for y in range(int(year), int(year) - 4, -1):
        path = callsheets_path(y, side)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                sheet = json.load(f).get(team)
            if sheet is not None:
                return sheet
    return {}


def save_call_sheet(year, team, sheet, side="offense"):
    path = callsheets_path(year, side)
    data = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    data[team] = callsheet.validate_sheet(sheet) if side == "offense" else callsheet.validate_def_sheet(sheet, team)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return data[team]


def build_controllers(home, away, year):
    """Contrôleurs des équipes qui ont une play calling sheet (la vôtre) : l'attaque suit la feuille quand le match est simulé."""
    out = {}
    for t in (home, away):
        sheet, defense = load_call_sheet(year, t.name), load_call_sheet(year, t.name, "defense")
        if sheet or defense:
            out[t.name] = callsheet.SheetController(sheet, t.name, defense)
    return out


def build_plans(home, away, year, game_id, history=None):
    """Plan de chaque équipe : celui du joueur s'il l'a défini, sinon celui que le staff IA choisit."""
    mine = load_user_plans(year, game_id)
    if history is None:
        history = season_tendencies.load(year)                  # le scouting d'un staff IA : ce que la saison a appris de l'adversaire
    out = {}
    perks = load_perks(year)
    for t, other in ((home, away), (away, home)):
        if t.name in mine:
            out[t.name] = gameplan.make_plan(mine[t.name].get("offense"), mine[t.name].get("defense"), t.oc.play_calling, t.dc.gameplanning,
                                           weights=mine[t.name].get("weights"), double_rushers=mine[t.name].get("double_rushers"),
                                           double_receivers=mine[t.name].get("double_receivers"))
        else:
            out[t.name] = gameplan.ai_plan(t, opponent=other, history=history.get(other.name))
        if perks.get(t.name):
            out[t.name] = dataclasses.replace(out[t.name], perks=tuple(perks[t.name]))
    return out


def _event_dict(e):
    d = e.to_dict()
    d.pop("trace", None)
    return d


def write_game_files(result, year, game_id):
    """Journal du match, statistiques par joueur et flux d'événements : les fichiers que le reste du jeu relit."""
    log = play_log_rows(result)
    pd.DataFrame(log).to_csv(f"Games/{year}/GameLogs/{game_id}_play_log.csv", index=False)
    stats = pd.DataFrame([{"player_id": pid, **v} for pid, v in result.stats.items()], columns=["player_id", "team", "name", "position"] + STAT_FIELDS)
    stats.insert(0, "game_id", game_id)
    stats.to_csv(f"Games/{year}/GameLogs/{game_id}_player_stats.csv", index=False)
    with open(f"Games/{year}/GameLogs/{game_id}_events.json", "w", encoding="utf-8") as f:
        f.write(json.dumps([_event_dict(e) for e in result.events], ensure_ascii=False))      # traces 2D : stockées à part (voir 2D-D)
    with open(f"Games/{year}/GameLogs/{game_id}_injuries.json", "w", encoding="utf-8") as f:     # blessures en match (lues par Game/season)
        f.write(json.dumps(result.injuries, ensure_ascii=False))
    if any(e.trace for e in result.events):                       # match joué en 2D : replay compressé (jamais dans les presets)
        write_replay(result, year, game_id)
    return log, stats


def replay_path(year, game_id):
    return f"Games/{year}/GameLogs/{game_id}_replay.json.gz"


def write_replay(result, year, game_id):
    from FootballEngine import view2d
    with gzip.open(replay_path(year, game_id), "wt", encoding="utf-8") as f:
        f.write(json.dumps(view2d.pack(view2d.payload(result)), ensure_ascii=False, separators=(",", ":")))


def purge_replays(keep_from):
    """Supprime les replays 2D des saisons antérieures à keep_from (un replay pèse ~100 Ko ; seule la dernière saison reste revisible).
    Renvoie le nombre de fichiers supprimés."""
    import glob
    n = 0
    for path in glob.glob("Games/*/GameLogs/*_replay.json.gz"):
        year = path.replace(os.sep, "/").split("/")[1]
        if year.isdigit() and int(year) < keep_from:
            os.remove(path)
            n += 1
    return n


def load_replay(year, game_id):
    """Replay 2D d'un match regardé (None si le match a été simulé sans espace)."""
    path = replay_path(year, game_id)
    if not os.path.exists(path):
        return None
    from FootballEngine import view2d
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return view2d.unpack(json.load(f))


def simulate_match(team1_name, team2_name, year, game_id, is_playoff=False, preseason=0):
    home, away = roster.load_team(team1_name), roster.load_team(team2_name)
    history = season_tendencies.load(year)
    found, big = traits.for_match((home, away), game_id, is_playoff)
    result = simulate_game(home, away, playoff=is_playoff, plans=build_plans(home, away, year, game_id, history), history=history,
                           controllers=build_controllers(home, away, year), preseason=preseason,
                           neutral=str(game_id) == "SB",
                           weather=WX.forecast(team1_name, year, game_id, preseason=preseason, playoff=is_playoff, neutral=str(game_id) == "SB"),
                           injury_info=InjuryDraw(year, game_id), traits=found, big_game=big)
    log, stats = write_game_files(result, year, game_id)
    return {"Home": result.score[team1_name], "Away": result.score[team2_name], "winner": result.winner, "overtime": result.overtime,
            "final_quarter": 5 if result.overtime else 4, "play_log": log, "player_stats": stats}
