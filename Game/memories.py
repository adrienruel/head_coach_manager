"""
Journal des souvenirs (Specs/spec_personnages_vivants.md, lot 1) : les rares moments dont la ligue se souvient.

Le code calcule tout (aucun LLM). Un souvenir a une date, des participants (joueurs, head coach, GM) et une intensité de 0 à 100 ; sous THRESHOLD, il n'existe pas.
  * pendant la saison : playoffs gagnés ou perdus de justesse, trick play sur 4e tentative, match monumental, échange géant ;
  * avec le recul, en fin de saison : gros contrats, steals et flops de draft, bilan des échanges à 1 et 3 ans, records.
La franchise garde toute sa chronique ; un joueur ne montre que ses KEEP souvenirs les plus forts.

Fichiers (repris dans les sauvegardes et les presets) : Players/memories.csv, et Players/memory_watch.csv pour ce qui sera jugé plus tard.
Se désactive : save["memories"] = False (Season > Settings), ou MEMORIES=off pour une simulation sans mémoire.
"""
import functools
import json
import os
import re

import pandas as pd

from FootballEngine import gamelog
from FootballEngine.events import fumble_roles
from Game import hall_of_fame as HOF

PATH, WATCH = "Players/memories.csv", "Players/memory_watch.csv"
COLS = ["id", "year", "week", "kind", "intensity", "team", "opponent", "headline", "detail", "people", "game_id"]
WATCH_COLS = ["kind", "year", "key", "team", "data"]
THRESHOLD, KEEP, WEEK_MAX = 50, 5, 3
CLOSE = 8                                                     # « de justesse » : un score d'écart ou moins
LATE = 120                                                    # « fin de match » : les deux dernières minutes, ou la prolongation
ROUND = {"WC": ("the wild card round", 54), "DR": ("the divisional round", 60), "CC": ("the conference championship", 70), "SB": ("the Super Bowl", 85)}
MINOR = {"K", "P", "LS", "FB"}                                # ni stars d'échange, ni steals de draft
TRICKS = {"reverse", "flea_flicker"}
RACE_WEEK = 13                                                # course à la qualification : à partir de cette semaine, entre deux équipes encore en vie
# match monumental : (statistique, seuil, valeur d'un cran, texte)
GAMES = [("pass_td", 7, 1, "{v} touchdown passes"), ("pass_yds", 500, 25, "{v} passing yards"), ("rush_yds", 240, 15, "{v} rushing yards"), ("rush_td", 5, 1, "{v} rushing touchdowns"),
         ("rec_yds", 240, 15, "{v} receiving yards"), ("rec_td", 4, 1, "{v} touchdown catches"), ("sacks", 5, 1, "{v} sacks"), ("ints", 4, 1, "{v} interceptions")]
MNF_WEEK, MNF_TOP = 4, 3                                       # soirée du lundi : à partir de cette semaine, parmi les trois meilleurs matchs de la saison à ce poste
RECORD_MIN_SEASONS = 5                                        # avant, un « record » ne veut rien dire : la ligue n'a pas d'histoire
FRANCHISE_TOP = 3                                             # un record de franchise ne compte que s'il entre aussi dans les meilleures saisons de la ligue
CONTRACT_TOP = {"QB": 4}                                      # haut du marché : les n plus gros salaires du poste (2 pour les autres)
CONTRACT_YEARS = 3                                            # un contrat se juge dans ses trois premières saisons
FLOP_PICK, STEAL_ROUND = 10, 4
DRAFT_YEARS = 4


# ---------------------------------------------------------------- stockage
def enabled(save):
    return os.environ.get("MEMORIES", "").lower() != "off" and bool(save.get("memories", True))


def _load(path, cols):
    if not os.path.exists(path):
        return pd.DataFrame(columns=cols)
    return pd.read_csv(path, dtype={"id": str, "key": str, "game_id": str, "people": str, "data": str}, keep_default_na=False)


def load():
    """Toute la chronique : liste de dicts, `people` décodé."""
    return [{**r, "year": int(r["year"]), "week": int(r["week"]), "intensity": int(r["intensity"]), "people": json.loads(r["people"] or "[]")}
            for r in _load(PATH, COLS).to_dict("records")]


def _store(rows):
    pd.DataFrame([{**r, "people": json.dumps(r["people"], ensure_ascii=False)} for r in rows], columns=COLS).to_csv(PATH, index=False)


def _watch():
    return [{**r, "year": int(r["year"]), "data": json.loads(r["data"])} for r in _load(WATCH, WATCH_COLS).to_dict("records")]


def _store_watch(rows):
    pd.DataFrame([{**r, "data": json.dumps(r["data"], ensure_ascii=False)} for r in rows], columns=WATCH_COLS).to_csv(WATCH, index=False)


def record(save, found, limit=None):
    """Enregistre les souvenirs au-dessus du seuil (les `limit` plus forts), une seule fois chacun. Prévient l'utilisateur quand son équipe est concernée."""
    old = load()
    seen = {m["id"] for m in old}
    new = sorted((m for m in found if m["intensity"] >= THRESHOLD and m["id"] not in seen), key=lambda m: -m["intensity"])[:limit]
    if not new:
        return []
    _store(old + new)
    for m in new:
        if save.get("team") and save["team"] in (m["team"], m["opponent"]):
            save.setdefault("notices", []).append({"year": m["year"], "week": m["week"], "text": f"One for the history books. {m['headline']}. {m['detail']}"})
    from Game import personas, pressroom
    for m in new:
        if m["kind"] == "trade" and save.get("team") in (m["team"], m["opponent"]):
            safe(pressroom.on_trade, save, m)                                  # la presse vous attend
    safe(personas.on_memories, save, new)                                  # le héros du jour y gagne parfois un surnom
    return new


def _memory(save, week, kind, key, intensity, team, opponent, headline, detail, people, game_id=""):
    return {"id": f"{save['year']}-{kind}-{key}", "year": int(save["year"]), "week": int(week), "kind": kind, "intensity": int(max(0, min(100, round(intensity)))), "team": team,
            "opponent": opponent or "", "headline": headline, "detail": detail, "people": [p for p in people if p and p.get("id")], "game_id": str(game_id)}


# ---------------------------------------------------------------- personnes
@functools.lru_cache(maxsize=50_000)
def nice(name):
    """« HUBBARD  Jeffrey » -> « Jeffrey Hubbard »."""
    parts = str(name).split()
    last = re.sub(r"[^\W\d_]+", lambda m: m.group().capitalize(), parts[0]) if parts else ""      # noms composés : Nakoa-Reyes, O'Neil
    return " ".join(parts[1:] + [last]) if len(parts) > 1 else str(name)


def _player(p, team, side, text=""):
    """Participant : `side` good / bad / neutral (héros, fautif, présent) ; `text` : le souvenir vu de son côté, sinon le titre commun."""
    return {"id": p["id"], "name": nice(p["name"]), "position": p.get("position", ""), "team": team, "side": side, "text": text} if p else None


def staff(save=None):
    """{équipe: {"HC": {...}, "GM": {...}}} : ceux qui vivent les souvenirs à côté des joueurs."""
    out = {}
    try:
        tc, co = pd.read_csv("Coaches/team_coaches.csv"), pd.read_csv("Coaches/coaches.csv", usecols=["coach_id", "name"])
        names = dict(zip(co["coach_id"], co["name"]))
        for r in tc[tc["Position"] == "HC"].itertuples():
            out.setdefault(r.Team, {})["HC"] = {"id": r.Coach, "name": names.get(r.Coach, "the head coach"), "position": "HC"}
        gms = pd.read_csv("Teams/gms.csv", usecols=["gm_id", "name", "Team"], keep_default_na=False)
        for r in gms[gms["Team"] != ""].itertuples():
            out.setdefault(r.Team, {})["GM"] = {"id": r.gm_id, "name": r.name, "position": "GM"}
    except (OSError, ValueError, KeyError):
        pass
    if save and save.get("team") and save.get("user_gm"):
        out.setdefault(save["team"], {})["GM"] = {"id": "GM-USER", "name": save["user_gm"].get("name", "You"), "position": "GM"}
    return out


# ---------------------------------------------------------------- matchs
def _an(yards):
    return f"{'an' if str(yards)[0] == '8' or yards in (11, 18) else 'a'} {yards}"


def _clock(s):
    return f"{s // 60}:{s % 60:02d}"


def _lead(score, team, other):
    return score.get(team, 0) - score.get(other, 0)


def finish(events, winner, loser):
    """
    L'action qui a décidé un match serré : le dernier score qui donne l'avantage, ou la dernière chance manquée du battu. None si rien ne s'est joué dans les deux
    dernières minutes ou en prolongation. Renvoie {"how", "event", "walkoff"}.
    """
    late = lambda e: e["situation"]["quarter"] >= 5 or e["situation"]["quarter"] == 4 and e["situation"]["clock"] <= LATE      # noqa: E731
    ahead = None
    for e in events:
        after = e.get("score_after") or e["situation"]["score"]
        if e.get("points") and _lead(e["situation"]["score"], winner, loser) <= 0 < _lead(after, winner, loser):
            ahead = e
    if ahead is not None and late(ahead):
        after = [e for e in events if e["play_id"] > ahead["play_id"] and e["type"] in ("run", "pass", "sack", "field_goal")]
        return {"how": "score", "event": ahead, "walkoff": not after}
    for e in reversed(events):
        if not late(e) or e["situation"]["offense"] != loser or not -CLOSE <= _lead(e["situation"]["score"], loser, winner) <= 0:
            continue
        s = e["situation"]
        if e["type"] == "field_goal" and e["result"] != "good" and _lead(s["score"], loser, winner) >= -3:
            return {"how": "missed", "event": e, "walkoff": False}
        if e["turnover"] and e["type"] in ("pass", "run", "sack"):
            return {"how": e["result"] if e["result"] in ("interception", "fumble") else "downs", "event": e, "walkoff": False}
    return None


def playoff_game(save, week, gid, home, away, score, events, people):
    """Playoffs, un score d'écart ou moins et une action décisive en fin de match : le souvenir du vainqueur, du battu, du héros et du fautif."""
    if score[home] == score[away]:
        return None
    w, l = (home, away) if score[home] > score[away] else (away, home)
    if score[w] - score[l] > CLOSE:
        return None
    f = finish(events, w, l)
    if f is None:
        return None
    name, base = next(v for k, v in ROUND.items() if str(gid).startswith(k))
    e, s = f["event"], f["event"]["situation"]
    P = e["players"]
    ot = s["quarter"] >= 5
    left = "in overtime" if ot else f"with {_clock(s['clock'])} left"
    hole = max([_lead(x["situation"]["score"], l, w) for x in events] or [0])
    final = f"{w} {score[w]}, {l} {score[l]}."
    good, bad, act = [], [], ""
    if f["how"] == "score":
        if e["type"] == "field_goal":
            act = f"{_an(e['yards'])}-yard field goal"
            good = [_player(P.get("kicker"), w, "good", f"Kicked the {e['yards']}-yarder that won {name}")]
        elif e.get("turnover") and e["result"] in ("fumble", "interception"):                       # la défense a marqué
            who = P.get("recoverer" if e["result"] == "fumble" else "defender")
            act = f"{'a fumble' if e['result'] == 'fumble' else 'an interception'} returned for a touchdown" + (f" by {nice(who['name'])}" if who else "")
            good = [_player(who, w, "good", f"Returned the {e['result']} that won {name}")]
            bad = [_player(P.get(fumble_roles(e)[0] if e["result"] == "fumble" else "qb") or P.get("qb"), l, "bad", f"Lost the ball that decided {name}")]
        elif e["type"] == "pass":
            act = f"{_an(e['yards'])}-yard touchdown pass from {nice(P['qb']['name'])} to {nice(P['target']['name'])}" if P.get("target") else "a touchdown pass"
            good = [_player(P.get("qb"), w, "good", f"Threw the touchdown that won {name}"), _player(P.get("target"), w, "good", f"Caught the touchdown that won {name}")]
        elif e["type"] == "run":
            who = P.get("carrier") or P.get("qb")
            act = f"{_an(e['yards'])}-yard touchdown run by {nice(who['name'])}" if who else "a touchdown run"
            good = [_player(who, w, "good", f"Scored the touchdown that won {name}")]
        else:
            act = "a last score"
        text = f"{w} win {name} on {act} {left}. {final}"
    else:
        qb = P.get("qb") or next((x["players"].get("qb") for x in reversed(events) if x["situation"]["offense"] == l and x["players"].get("qb")), None)
        if f["how"] == "missed" and e["result"] == "blocked":
            who = P.get("blocker")
            act, bad = (f"a {e['yards']}-yard field goal" if e.get("yards") else "a field goal") + " that was blocked" + (f" by {nice(who['name'])}" if who else ""), []
            good = [_player(who, w, "good", f"Blocked the kick that decided {name}")]
        elif f["how"] == "missed":
            act, bad = f"a missed {e['yards']}-yard field goal" if e.get("yards") else "a missed field goal", [_player(P.get("kicker"), l, "bad", f"Missed the kick that would have changed {name}")]
        elif f["how"] == "interception":
            act = f"an interception by {nice(P['defender']['name'])}" if P.get("defender") else "an interception"
            good, bad = [_player(P.get("defender"), w, "good", f"Sealed {name} with an interception")], [_player(qb, l, "bad", f"Threw the interception that ended {name}")]
        elif f["how"] == "fumble":
            who = P.get(fumble_roles(e)[0]) or P.get("qb")
            act = f"a fumble by {nice(who['name'])}" if who else "a fumble"
            good = [_player(P.get(fumble_roles(e)[1]), w, "good", f"Forced the fumble that decided {name}"), _player(P.get("recoverer"), w, "good", f"Recovered the fumble that decided {name}")]
            bad = [_player(who, l, "bad", f"Fumbled away {name}")]
        else:
            act, bad = "a stop on fourth down", [_player(qb, l, "bad", f"Stopped on fourth down with {name} on the line")]
            good = [_player(P.get("defender") or P.get("tackler"), w, "good", f"Made the fourth-down stop that decided {name}")]
        text = f"{l} go down in {name} on {act} {left}. {final}"
    if hole >= 14:
        text += f" {w} had trailed by {hole}."
    power = base + (6 if ot else 5 * (1 - s["clock"] / LATE)) + (4 if f["walkoff"] else 0) + (8 if hole >= 21 else 5 if hole >= 14 else 0) + (3 if f["how"] != "score" else 0)
    title = ("Super Bowl won at the last gasp" if str(gid) == "SB" else f"{'Overtime' if ot else 'Last-minute'} drama in {name}")
    crew = [_player((people.get(w) or {}).get("HC"), w, "good", f"Won {name} at the last gasp"), _player((people.get(l) or {}).get("HC"), l, "bad", f"Lost {name} at the last gasp")]
    return _memory(save, week, "playoff", gid, power, w, l, title, text, good + bad + crew, gid)


def key_game(save, week, gid, home, away, kind, playoffs):
    """Match clé : playoffs, match de division, ou course à la qualification (deux équipes encore en vie en fin de saison)."""
    dead = set(save.get("dead_teams") or [])
    return playoffs or kind == "Division" or week >= RACE_WEEK and not {home, away} & dead


def trick_plays(save, week, gid, home, away, score, events, people, playoffs):
    """Trick play sur 4e tentative, match clé, issue en jeu (un score d'écart ou moins en fin de match) : l'audace du coach, réussie ou ratée."""
    out = []
    for e in events:
        s, play = e["situation"], (e.get("offense_call") or {}).get("play")
        if s["down"] != 4 or play not in TRICKS or e["type"] not in ("run", "pass", "sack") or abs(_lead(s["score"], home, away)) > CLOSE or s["quarter"] < (3 if playoffs else 4):
            continue
        off, de = s["offense"], s["defense"]
        ok = bool(e["touchdown"] or e["first_down"])
        won = score[off] > score[de]
        what = "a flea flicker" if play == "flea_flicker" else "a reverse"
        P = e["players"]
        how = "a touchdown" if e["touchdown"] else f"a gain of {e['yards']}" if ok else "it failed"
        when = "in overtime" if s["quarter"] >= 5 else f"with {_clock(s['clock'])} left in the {['', '1st', '2nd', '3rd', '4th'][s['quarter']]} quarter"
        text = f"4th and {s['distance']} {when}: {off} call {what}, {how}. {off} {score[off]}, {de} {score[de]}."
        side = "good" if ok else "bad"
        who = [_player(P.get(k), off, side, f"{'Pulled off' if ok else 'Came up short on'} {what} on fourth down") for k in ("carrier", "target", "qb") if P.get(k)][:2]
        hc = _player((people.get(off) or {}).get("HC"), off, side, f"Called {what} on fourth down, and it {'worked' if ok else 'failed'}")
        out.append(_memory(save, week, "trick", f"{gid}-{e['play_id']}", 54 + (10 if playoffs else 0) + (6 if e["touchdown"] else 0) + (4 if ok == won else 0), off, de,
                           f"{'Bold call' if ok else 'Gamble lost'}: {what} on fourth down", text, who + [hc], gid))
    return out


def monster_games(save, week, gid, home, away, score, stats, high):
    """Match monumental : une ligne de statistiques qu'on ne voit presque jamais, et que personne n'avait encore atteinte cette saison (`high` : {statistique: meilleur match})."""
    out = []
    for r in stats.to_dict("records"):
        best = None
        for col, floor, step, text in GAMES:
            v = r.get(col) or 0
            if v >= floor and v > high.get(col, 0):
                power = 52 + 5 * (v - floor) / step
                best = max(best or (0, ""), (power, text.format(v=int(v))))
        if best is None or r["team"] not in score:
            continue
        me, them = r["team"], away if r["team"] == home else home
        res = "a win" if score[me] > score[them] else "a loss" if score[me] < score[them] else "a tie"
        out.append(_memory(save, week, "game", f"{gid}-{r['player_id']}", best[0], me, them, f"{nice(r['name'])}: {best[1]} in one game",
                           f"Against the {them}, in {res} ({score[me]}-{score[them]}).",
                           [_player({"id": r["player_id"], "name": r["name"], "position": r["position"]}, me, "good", f"{best[1]} in one game".capitalize())], gid))
    return out


def monday_night(save, week, gid, home, away, score, stats, season):
    """Soirée magistrale au Monday Night Football : une des meilleures performances de la saison à ce poste (`season` : toutes les lignes de la saison jusqu'ici), dans une victoire."""
    from Game.show import _score
    if season is None or int(week) < MNF_WEEK or score[home] == score[away]:
        return []
    won, best = max(score, key=score.get), None
    fields = {pos: v.to_numpy() for pos, v in season.groupby("position")["_s"]}
    for r in stats.to_dict("records"):
        if r["team"] != won or r["position"] in MINOR | {"OL"}:
            continue
        v, field = _score(r), fields.get(r["position"], ())
        above = int((field > v).sum()) if len(field) else 0
        if len(field) >= 100 and above < MNF_TOP and (best is None or above < best[0]):
            best = (above, r)
    if best is None:
        return []
    from Game.show import season_line
    above, r = best
    line, lost, name = season_line(r), away if won == home else home, nice(r["name"])
    if not line:
        return []
    rank = "The best" if above == 0 else "One of the best"
    return [_memory(save, week, "monday", f"{gid}-{r['player_id']}", 60 - 3 * above, won, lost, f"{name} owns Monday night", f"{line} against the {lost}, with the whole league watching. {rank} games of the season at his position.",
                    [_player({"id": r["player_id"], "name": r["name"], "position": r["position"]}, won, "good", f"Monday Night Football: {line}")], gid)]


def _season_lines(year):
    """Toutes les lignes individuelles de la saison, notées, pour situer une soirée ; None sans statistiques."""
    from Game.show import _score
    path = f"Games/{year}/player_stats.csv"
    if not os.path.exists(path):
        return None
    t = pd.read_csv(path)
    return t.assign(_s=_score(t.fillna(0))) if len(t) and "position" in t.columns else None


def _season_highs(year, week):
    """Meilleur match de la saison par statistique, avant cette semaine."""
    path = f"Games/{year}/player_stats.csv"
    if not os.path.exists(path):
        return {}
    t = pd.read_csv(path, usecols=lambda c: c == "week" or c in {g[0] for g in GAMES})
    t = t[t["week"] < week]
    return {c: float(t[c].max()) for c in t.columns if c != "week"} if len(t) else {}


def game_events(year, gid):
    """Journal d'un match, ou None (la semaine en cours reste en mémoire : souvenirs et réputations lisent les mêmes fichiers)."""
    path = f"Games/{year}/GameLogs/{gid}_events.json"
    return gamelog.events(path)


def on_games(save, week, rows, game_ids, playoffs=False):
    """Après une semaine ou une ronde de playoffs : lit les journaux des matchs et garde les moments les plus forts (WEEK_MAX au plus)."""
    if not enabled(save) or not len(game_ids):
        return []
    year = int(save["year"])
    kinds = {}
    if not playoffs:
        sched = pd.read_csv(f"Games/{year}/schedule.csv", dtype={"GameId": str})
        kinds = dict(zip(sched["GameId"], sched["Type"])) if "Type" in sched.columns else {}
    people, found, high = staff(save), [], _season_highs(year, week)
    from Game import prime_time
    slots = {} if playoffs else {g: s["slot"] for g, s in (safe(prime_time.by_game, save) or {}).items()}
    for gid, r in zip(game_ids, rows.itertuples()):
        events = game_events(year, gid)
        if events is None:
            continue
        score = {r.Home: int(r.Home_Score), r.Away: int(r.Away_Score)}
        if playoffs:
            found.append(playoff_game(save, week, gid, r.Home, r.Away, score, events, people))
        if key_game(save, week, gid, r.Home, r.Away, kinds.get(str(gid)), playoffs):
            found += trick_plays(save, week, gid, r.Home, r.Away, score, events, people, playoffs)
        stats = f"Games/{year}/GameLogs/{gid}_player_stats.csv"
        if os.path.exists(stats):
            lines = pd.read_csv(stats)
            found += monster_games(save, week, gid, r.Home, r.Away, score, lines, high)
            if slots.get(str(gid)) == "mnf":
                found += safe(monday_night, save, week, gid, r.Home, r.Away, score, lines, _season_lines(year)) or []
    return record(save, [m for m in found if m], WEEK_MAX)


# ---------------------------------------------------------------- échanges
def _ranks():
    """Joueurs sous contrat : nom, poste, équipe et rang au poste dans la ligue."""
    from Game.core import teams_info
    rt = pd.read_csv("Rosters/roster_table.csv").drop_duplicates("player")
    ratings = pd.read_csv("Players/all_players_ratings.csv", usecols=["player_id", "name", "position", "grade"]).drop_duplicates("player_id")
    names = teams_info()["Team"].tolist()
    df = rt.merge(ratings, left_on="player", right_on="player_id")
    df["team_name"] = [names[int(i)] for i in df["team"]]
    df["rank"] = df.groupby("position")["grade"].rank(ascending=False, method="first").astype(int)
    return df.set_index("player_id")


def _star(position, rank):
    return position not in MINOR and rank <= HOF.ALLPRO_SLOTS.get(position, 1) * (4 if position == "QB" else 2)


def _pick_label(key):
    y, r, t = str(key).split("-", 2)
    return f"the {y} {({1: '1st', 2: '2nd', 3: '3rd'}).get(int(r), r + 'th')}-round pick" + (f" ({t})" if t else "")


def _join(items):
    items = [x for x in items if x]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else "nothing"


def on_trade(save, player_moves, pick_moves):
    """Avant le transfert (Game/trade_api.move_assets) : une star qui change d'équipe, ou plusieurs 1ers tours contre un titulaire. À revoir après 1 et 3 saisons."""
    if not enabled(save) or not player_moves:
        return None
    R = _ranks()
    dc = pd.read_csv("Rosters/draft_capital.csv")
    owner = {f"{int(r.Year)}-{int(r.Round)}-{r.Team}": r.Owner for r in dc.itertuples()}
    moved = [(p, R.loc[p]) for p in player_moves if p in R.index]
    if not moved:
        return None
    sides = sorted({r["team_name"] for _, r in moved} | set(player_moves.values()) | {owner[k] for k in pick_moves if k in owner} | set(pick_moves.values()))
    if len(sides) != 2:
        return None
    stars = [(p, r) for p, r in moved if _star(r["position"], r["rank"])]
    firsts = [k for k in pick_moves if str(k).split("-")[1] == "1"]
    if not stars and not (len(firsts) >= 2 or firsts and any(r["rank"] <= HOF.PRO_BOWL_SLOTS.get(r["position"], 1) * 2 and r["position"] not in MINOR for _, r in moved)):
        return None
    main = min(stars or moved, key=lambda x: (x[1]["position"] != "QB", x[1]["rank"]))
    buyer, seller = player_moves[main[0]], main[1]["team_name"]
    got = {t: [p for p, to in player_moves.items() if to == t] + [k for k, to in pick_moves.items() if to == t] for t in (buyer, seller)}
    label = lambda x: f"{nice(R.loc[x, 'name'])} ({R.loc[x, 'position']})" if x in R.index else _pick_label(x)      # noqa: E731
    power = 50 + 8 * len(stars) + 7 * len(firsts) + (8 if main[1]["position"] == "QB" and stars else 0) - (6 if not stars else 0)
    week = int(save.get("week") or 0) if save.get("phase") == "season" else 0
    people = staff(save)
    cast = [_player({"id": p, "name": r["name"], "position": r["position"]}, player_moves[p], "neutral", f"Traded from {r['team_name']} to {player_moves[p]}") for p, r in (stars or [main])]
    cast += [_player((people.get(t) or {}).get("GM"), t, "neutral", f"Traded {'for' if t == buyer else 'away'} {nice(main[1]['name'])}") for t in (buyer, seller)]
    m = _memory(save, week, "trade", f"{week}-{main[0]}", power, buyer, seller, f"Blockbuster: {nice(main[1]['name'])} to {buyer}",
                f"{buyer} get {_join([label(x) for x in got[buyer]])}. {seller} get {_join([label(x) for x in got[seller]])}.", cast)
    if not record(save, [m]):
        return None
    first = int(save["year"]) + (1 if save.get("phase") == "season" else 0)         # première saison complète jugée
    _store_watch(_watch() + [{"kind": "trade", "year": first, "key": m["id"], "team": buyer, "data": {"buyer": buyer, "seller": seller, "got": got}}])
    return m


# ---------------------------------------------------------------- draft et contrats : ce qui sera jugé plus tard
def on_draft(save):
    """Fin de draft : la classe est retenue (rang de sélection et pick d'origine) pour être jugée avec le recul."""
    d = save.get("draft") or {}
    if not enabled(save) or d.get("initial"):
        return
    origins = d.get("origins") or {}
    year = int(save["year"])
    rows = [w for w in _watch() if not (w["kind"] == "draft" and (w["year"] == year or w["year"] < year - DRAFT_YEARS))]
    rows += [{"kind": "draft", "year": year, "key": p["player_id"], "team": p["team"],
              "data": {"pick": int(p["pick"]), "round": int(p["round"]), "name": p["name"], "position": p["position"], "origin": origins.get(p["player_id"], "")}} for p in d.get("picks", [])]
    _store_watch(rows)


def scan_contracts(save, baseline=False):
    """Début et fin de saison : repère les nouveaux contrats du haut du marché. Au premier passage, les contrats déjà signés ne sont que notés (on ignore quand ils l'ont été)."""
    if not enabled(save):
        return
    rows = _watch()
    known = {(w["key"], w["team"], w["data"]["salary"]) for w in rows if w["kind"] == "contract"}
    baseline = baseline or not any(w["kind"] == "contract" for w in rows)
    R = _ranks()
    ct = pd.read_csv("Rosters/contracts.csv").drop_duplicates("Player").set_index("Player")["Offer"]
    R["salary"] = ct.reindex(R.index).fillna(0).astype(int)
    big = R[~R["position"].isin(MINOR)].sort_values("salary", ascending=False)
    big = big[big.groupby("position").cumcount() < big["position"].map(CONTRACT_TOP).fillna(2)]
    year = int(save["year"])
    for pid, r in big.iterrows():
        if (pid, r["team_name"], int(r["salary"])) in known or r["contract"] < 2 and not baseline:
            continue
        rows.append({"kind": "contract", "year": 0 if baseline else year, "key": pid, "team": r["team_name"],
                     "data": {"salary": int(r["salary"]), "years": int(r["contract"]), "name": r["name"], "position": r["position"], "told": []}})
    _store_watch([w for w in rows if w["kind"] != "contract" or w["year"] == 0 and w["key"] in ct.index or year - w["year"] < CONTRACT_YEARS + 1])


# ---------------------------------------------------------------- fin de saison : avec le recul
def _season(year):
    """Notes de la saison : {joueur: (équipe, poste, rang, titulaire)}, All-Pro, Pro Bowl."""
    g = HOF._history()
    now = g[g["year"] == int(year)]
    allpro = set(now[now["rank"] <= now["position"].map(HOF.ALLPRO_SLOTS).fillna(1)]["player_id"])
    return g, now.set_index("player_id"), allpro, set(now[HOF.pro_bowl_mask(now)]["player_id"])


def _judge_draft(save, rows, g, now, allpro, people, bowl=()):
    out, year = [], int(save["year"])
    for w in rows:
        if w["kind"] != "draft":
            continue
        d, n = w["data"], year - w["year"] + 1
        gm = lambda side, text, w=w: _player((people.get(w["team"]) or {}).get("GM"), w["team"], side, text)      # noqa: E731
        who = {"id": w["key"], "name": d["name"], "position": d["position"]}
        if d["round"] >= STEAL_ROUND and (w["key"] in allpro or w["key"] in bowl) and d["position"] not in MINOR and n <= DRAFT_YEARS:
            best = w["key"] in allpro
            title = "All-Pro" if best else "Pro Bowler"
            out.append(_memory(save, 99, "steal", w["key"], (58 if best else 50) + 5 * (d["round"] - STEAL_ROUND) + 3 * (DRAFT_YEARS - n), w["team"], "", f"Draft steal: {nice(d['name'])}, {title}",
                               f"Pick {d['pick']} (round {d['round']}) of the {w['year']} draft, and already one of the best at his position ({d['position']}).",
                               [_player(who, w["team"], "good", f"From round {d['round']} to {title}"), gm("good", f"Found {nice(d['name'])} in round {d['round']}")]))
        if n == 3 and d["pick"] <= FLOP_PICK and d["position"] not in MINOR:
            mine = g[(g["player_id"] == w["key"]) & (g["year"] >= w["year"])]
            starts = int(mine["starter"].astype(bool).sum())
            if starts <= 1 and not bool(now["starter"].get(w["key"], False)):
                out.append(_memory(save, 99, "flop", w["key"], 50 + (FLOP_PICK - d["pick"]) + (8 if not starts else 0), w["team"], "", f"Draft flop: {nice(d['name'])}, pick {d['pick']}",
                                   f"Pick {d['pick']} of the {w['year']} draft ({d['position']}), and {'never' if not starts else 'only one season as'} a starter after three seasons.",
                                   [_player(who, w["team"], "bad", f"Pick {d['pick']}, still not a starter after three seasons"), gm("bad", f"Spent pick {d['pick']} on {nice(d['name'])}")]))
    return out


def _money(v):
    return f"${v / 1e6:.0f}M a year"


def _judge_contracts(save, rows, now, allpro, champion, people):
    """Contrat du haut du marché : une saison All-Pro ou un titre, ou au contraire une longue blessure ou une place de titulaire perdue."""
    out, year = [], int(save["year"])
    missed = {}
    for i in save.get("injuries") or []:
        if i.get("year") == year:
            missed[i.get("player_id")] = missed.get(i.get("player_id"), 0) + int(i.get("weeks") or 0)
    here = _ranks()["team_name"]
    for w in rows:
        if w["kind"] != "contract" or not w["year"] or year - w["year"] >= CONTRACT_YEARS or here.get(w["key"]) != w["team"]:
            continue
        d, pid, t = w["data"], w["key"], w["team"]
        who, n = {"id": pid, "name": d["name"], "position": d["position"]}, year - w["year"] + 1
        gm = (people.get(t) or {}).get("GM")
        rank = int(now["rank"].get(pid, 999))
        starter = bool(now["starter"].get(pid, False))
        pay = f"Paid {_money(d['salary'])} by {t} in {w['year']}"
        title = champion == t and starter and rank <= HOF.PRO_BOWL_SLOTS.get(d["position"], 1) * 2
        if "good" not in d["told"] and (pid in allpro or title):
            d["told"].append("good")
            both = pid in allpro and title
            why = "All-Pro and champion" if both else "All-Pro" if pid in allpro else "champion"
            out.append(_memory(save, 99, "contract_good", pid, 50 + (14 if both else 6 if title else 0) + (6 if d["position"] == "QB" else 0) + (4 if n == 1 else 0), t, "",
                               f"Worth every dollar: {nice(d['name'])}, {why}", f"{pay}: {why.lower().replace('all-pro', 'All-Pro')} in season {n} of the deal.",
                               [_player(who, t, "good", f"Big contract, big answer: {why}"), _player(gm, t, "good", f"Paid {nice(d['name'])}, and it paid off")]))
        elif "bad" not in d["told"] and (missed.get(pid, 0) >= 12 or not starter and rank > HOF.PRO_BOWL_SLOTS.get(d["position"], 1) * 4):
            d["told"].append("bad")
            hurt = missed.get(pid, 0) >= 12
            why = f"{missed[pid]} weeks out injured" if hurt else "he lost his place among the starters"
            out.append(_memory(save, 99, "contract_bad", pid, 53 + (6 if d["position"] == "QB" else 0) + (6 if n == 1 else 0), t, "", f"The deal that went wrong: {nice(d['name'])}", f"{pay}. In season {n}: {why}.",
                               [_player(who, t, "bad", "Big contract, long injury" if hurt else "Big contract, lost his place"), _player(gm, t, "bad", f"Paid {nice(d['name'])} top money for little")]))
    return out


def _haul(ids, team, since, g, allpros, rows):
    """Ce qu'une équipe a tiré d'un échange depuis `since` : (points, meilleurs noms). Les picks comptent par les joueurs choisis avec eux."""
    drafted = {w["data"].get("origin"): w["key"] for w in rows if w["kind"] == "draft" and w["data"].get("origin")}
    names = {w["key"]: w["data"]["name"] for w in rows if w["kind"] == "draft"}
    pts, best = 0.0, []
    for x in ids:
        pid = drafted.get(x, x)
        mine = g[(g["player_id"] == pid) & (g["team"] == team) & (g["year"] >= since)]
        ap = sum((pid, int(y)) in allpros for y in mine["year"])
        st = int(mine["starter"].astype(bool).sum())
        pts += 6 * ap + 1.5 * st
        if ap or st:
            best.append((6 * ap + 1.5 * st, pid, f"{ap} All-Pro season{'s' if ap > 1 else ''}" if ap else f"{st} season{'s' if st > 1 else ''} as a starter", names.get(pid)))
    return pts, sorted(best, reverse=True)


def _review_trades(save, rows, g):
    """Bilan d'un échange géant après 1 et 3 saisons : ajouté au souvenir d'origine (plus fort si un camp a clairement gagné)."""
    year, log, touched = int(save["year"]), load(), False
    due = {w["key"]: w for w in rows if w["kind"] == "trade" and year - w["year"] + 1 in (1, 3)}
    if not due:
        return
    allpros = {(r.player_id, int(r.year)) for r in g.itertuples() if r.rank <= HOF.ALLPRO_SLOTS.get(r.position, 1)}
    all_names = dict(zip(*[pd.read_csv("Players/all_players_ratings.csv", usecols=["player_id", "name"])[c] for c in ("player_id", "name")]))
    for m in log:
        w = due.get(m["id"])
        mark = None if w is None else "One season on" if year == w["year"] else "Three seasons on"
        if w is None or mark in m["detail"]:
            continue
        d, res = w["data"], {}
        for t in (d["buyer"], d["seller"]):
            res[t] = _haul(d["got"][t], t, w["year"], g, allpros, rows)
        a, b = res[d["buyer"]][0], res[d["seller"]][0]
        win = d["buyer"] if a > b else d["seller"]
        gap = abs(a - b)
        top = res[win][1][0] if res[win][1] else None
        star = f", thanks to {nice(top[3] or all_names.get(top[1], 'a newcomer'))} ({top[2]})" if top else ""
        m["detail"] += f" {mark}: " + (f"{win} clearly won it{star}." if gap >= 6 else f"slight edge to {win}{star}." if gap >= 1.5 else "nobody has really won it yet.")
        if gap >= 6:
            m["intensity"] = min(100, m["intensity"] + (8 if year > w["year"] else 3))
            for p in m["people"]:
                if p["position"] == "GM" and year > w["year"]:
                    p["side"] = "good" if p["team"] == win else "bad"
        touched = True
    if touched:
        _store(log)


def _judge_records(save):
    """Record d'une saison : de la ligue (dès RECORD_MIN_SEASONS saisons d'histoire), ou de la franchise s'il entre aussi parmi les meilleures saisons de la ligue."""
    from Game import career_stats, records
    year, t = int(save["year"]), career_stats.season_table()
    if t.empty or t[t["year"] < year]["year"].nunique() < RECORD_MIN_SEASONS:
        return []
    out = {}
    for label, col in records.RECORD_STATS.items():
        past, cur = t[t["year"] < year], t[t["year"] == year].nlargest(3, col)
        for i, r in enumerate(cur.to_dict("records")):
            v = r[col]
            if v <= 0:
                continue
            league = i == 0 and v > past[col].max()
            mine = past[past["team"] == r["team"]][col]
            if not league and not (len(mine) and v > mine.max() and (past[col] >= v).sum() < FRANCHISE_TOP):
                continue
            old = past[col].max() if league else mine.max()
            held = past.loc[(past if league else past[past["team"] == r["team"]])[col].idxmax()]                 # celui qui le détenait
            power = (72 if league else 51) + 40 * (v - old) / max(1, old)
            what = label.lower().replace("passing", "passing").strip()
            m = _memory(save, 99, "record", f"{col}-{r['player_id']}", power, r["team"], "", f"{'League' if league else 'Franchise'} record: {int(v)} {what}",
                        f"{nice(r['name'])} sets the {'league' if league else r['team']} season record for {what}: {int(v)}, " + (f"past his own mark of {int(old)}." if held["player_id"] == r["player_id"] else f"the old mark was {int(old)}, by {nice(held['name'])} in {int(held['year'])}."),
                        [_player({"id": r["player_id"], "name": r["name"], "position": r["position"]}, r["team"], "good", f"{'League' if league else 'Franchise'} season record: {int(v)} {what}")])
            if r["player_id"] not in out or out[r["player_id"]]["intensity"] < power:        # un seul record par joueur et par saison : le plus fort
                out[r["player_id"]] = m
    return list(out.values())


def on_season_end(save):
    """Fin de saison, une fois les honneurs enregistrés (Game/hall_of_fame) : on juge avec le recul."""
    if not enabled(save):
        return []
    year, rows, people = int(save["year"]), _watch(), staff(save)
    g, now, allpro, bowl = _season(year)
    if not len(now):
        return []
    ch = HOF._read(HOF.CHAMPIONS, ["year", "champion", "runner_up"])
    ch = ch[ch["year"] == year]["champion"].tolist()
    found = _judge_draft(save, rows, g, now, allpro, people, bowl) + _judge_contracts(save, rows, now, allpro, ch[0] if ch else None, people) + _judge_records(save)
    _store_watch([w for w in rows if w["kind"] != "trade" or year - w["year"] < 3])
    _review_trades(save, rows, g)
    return record(save, found)


# ---------------------------------------------------------------- lecture
LABELS = {"playoff": "Playoffs", "trick": "Bold call", "game": "Monster game", "monday": "Monday night", "trade": "Trade", "steal": "Draft steal", "flop": "Draft flop", "contract_good": "Contract", "contract_bad": "Contract",
          "record": "Record"}


def when(m):
    """Date lisible d'un souvenir."""
    if m["kind"] == "playoff":
        return f"{m['year']} playoffs"
    return f"{m['year']} season" if m["week"] == 99 else f"{m['year']} offseason" if not m["week"] else f"Week {m['week']}, {m['year']}"


def view(m, person_id=None):
    p = next((x for x in m["people"] if x["id"] == person_id), None)
    return {"kind": LABELS.get(m["kind"], m["kind"]), "when": when(m), "year": m["year"], "intensity": m["intensity"], "headline": (p or {}).get("text") or m["headline"], "detail": m["detail"],
            "side": (p or {}).get("side", "neutral"), "team": (p or {}).get("team") or m["team"], "opponent": m["opponent"]}


def of_person(person_id, log=None, keep=KEEP):
    """Les souvenirs les plus forts d'une personne (joueur, coach, GM), du plus fort au moins fort ; liste vide si rien de marquant."""
    mine = [m for m in (load() if log is None else log) if any(p["id"] == person_id for p in m["people"])]
    return [view(m, person_id) for m in sorted(mine, key=lambda m: (-m["intensity"], -m["year"]))[:keep]]


def safe(fn, *args, **kw):
    """Un souvenir ne doit jamais bloquer la partie : une erreur est affichée dans la console, et le jeu continue."""
    try:
        return fn(*args, **kw)
    except Exception:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        return None
