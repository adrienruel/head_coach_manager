"""
Pro Bowl : l'AFC contre la NFC, la semaine libre entre les finales de conférence et le Super Bowl. Le coach (ou le coordinateur qui appelle ses jeux) peut diriger l'équipe
de sa conférence en direct, en 2D ou en 3D ; en mode GM il le regarde ; sinon les staffs le jouent tout seuls juste avant le Super Bowl.

Sélection : les mêmes places et le même classement que l'honneur de fin de saison (Game/hall_of_fame.PRO_BOWL_SLOTS, par conférence et par poste, à la production de la saison : Game/production.py). Un joueur
blessé, suspendu, ou dont l'équipe joue le Super Bowl garde l'honneur mais ne joue pas : le suivant de sa conférence le remplace.

Un match d'exhibition : ni blessure, ni usure, ni statistique de saison, ni moral. Seul le résultat est gardé (save["pro_bowls"], une ligne par saison).
Sans club suivi (Health check, ligue simulée seule), il n'est pas joué. Réglage : save["pro_bowl"].
"""
import os
import zlib
from dataclasses import replace

import pandas as pd

from Game import modes
from Game.core import load_status, teams_info, write_save

GAME_ID = "PRO_BOWL"
CONFERENCES = ("AFC", "NFC")
COLORS = {"AFC": {"primary": "#c8102e", "secondary": "#ffffff"}, "NFC": {"primary": "#0a3a82", "secondary": "#ffffff"}}
# points du meilleur joueur du match, à partir de ses statistiques
MVP_POINTS = {"pass_yds": 0.04, "pass_td": 4.0, "int_thrown": -3.0, "rush_yds": 0.1, "rush_td": 6.0, "rec_yds": 0.1, "rec_td": 6.0, "tackles": 0.8, "sacks": 5.0, "ints": 7.0,
              "forced_fum": 4.0, "fum_rec": 2.0, "def_td": 8.0, "kr_td": 8.0, "pr_td": 8.0, "fgm": 1.5}


def enabled(save):
    return bool(save.get("pro_bowl", True))


def result_of(save, year=None):
    """Ligne du Pro Bowl de cette saison, None s'il n'a pas été joué."""
    year = int(save["year"] if year is None else year)
    return next((r for r in save.get("pro_bowls") or [] if r["year"] == year), None)


def finalists(save):
    """Les deux équipes du Super Bowl, une fois les finales de conférence jouées (sinon un ensemble vide)."""
    import Games.play_season as ps
    if not save.get("regular_done"):
        return set()
    nxt = ps.next_playoff_round(save["year"])
    return set(nxt[2][0][:2]) if nxt is not None and nxt[0] == "super_bowl" else set()


def is_open(save):
    """Est-ce la semaine du Pro Bowl, et reste-t-il à jouer ?"""
    return enabled(save) and bool(save.get("team")) and save.get("phase") == "season" and result_of(save) is None and bool(finalists(save))


def _players():
    """Tous les joueurs sous contrat avec leur équipe et leurs notes (les colonnes de Rosters/full_roster.csv, sans l'écrire)."""
    teams = teams_info()
    teams["index"] = teams.index
    rt = pd.read_csv("Rosters/roster_table.csv")
    full = rt.merge(teams, how="left", left_on="team", right_on="index").merge(pd.read_csv("Players/all_players_ratings.csv").drop_duplicates("player_id"), how="inner", left_on="player", right_on="player_id")
    return full.drop_duplicates("player_id").reset_index(drop=True)


def _unavailable():
    from Game import conduct
    status = load_status()
    hurt = set(status[status["injured_weeks"] > 0]["player_id"].astype(str)) if len(status) else set()
    return {**{p: "injured" for p in hurt}, **{str(p): "suspended" for p in conduct.suspended_weeks()}}


def selection(save, full=None):
    """{conférence: {"players": lignes retenues pour le match, "absent": [(ligne, raison)]}}."""
    from Game.hall_of_fame import PRO_BOWL_SLOTS
    from Game import production
    full = production.ranked(_players() if full is None else full, int(save["year"]))
    out_, final = _unavailable(), finalists(save)
    why = lambda r: "in the Super Bowl" if r["Team"] in final else out_.get(str(r["player_id"]))      # noqa: E731
    res = {}
    for conf in CONFERENCES:
        mine, absent = [], []
        c = full[full["Conference"] == conf]
        for pos, n in PRO_BOWL_SLOTS.items():
            ranked = c[c["position"] == pos].to_dict("records")
            absent += [(r, why(r)) for r in ranked[:n] if why(r)]
            honored = {r["player_id"] for r in ranked[:n]}
            mine += [{**r, "alternate": r["player_id"] not in honored} for r in [r for r in ranked if not why(r)][:n]]
        res[conf] = {"players": mine, "absent": absent}
    return res


def conference_of(team):
    t = teams_info()
    return dict(zip(t["Team"], t["Conference"])).get(team)


def staffs(save):
    """{conférence: équipe dont le staff dirige} : le vôtre pour votre conférence, sinon celui du meilleur bilan ; jamais un finaliste, il prépare le Super Bowl."""
    st = pd.read_csv(f"Games/{save['year']}/season_standings.csv").sort_values(["Wins", "Losses"], ascending=[False, True], kind="stable")
    final, out = finalists(save), {}
    for conf in CONFERENCES:
        best = [t for t in st["Team"] if conference_of(t) == conf and t not in final]
        out[conf] = save["team"] if save.get("team") in best else best[0]
    return out


def can_coach(save):
    return is_open(save) and save["team"] not in finalists(save) and modes.runs_week(save)


def sheets(save):
    """(domicile, extérieur) : feuilles de match des deux conférences, dirigées par les staffs choisis. L'AFC reçoit les années paires (terrain neutre)."""
    from FootballEngine import roster
    full = _players()
    picks = selection(save, full)
    stars = [pd.DataFrame(picks[c]["players"]).drop(columns="alternate").assign(Team=c) for c in CONFERENCES]
    frame = pd.concat([full, *stars], ignore_index=True)                      # la ligue entière reste dans la table : l'échelle des notes s'y reconnaît
    led = staffs(save)
    roster.clear_cache()
    try:
        out = {}
        for conf in CONFERENCES:
            club, team = roster.load_team(led[conf], frame=frame), roster.load_team(conf, frame=frame)
            out[conf] = replace(team, hc=club.hc, oc=club.oc, dc=club.dc, position_coaches=dict(club.position_coaches))
    finally:
        roster.clear_cache()
    order = CONFERENCES if int(save["year"]) % 2 == 0 else CONFERENCES[::-1]
    return tuple(out[c] for c in order)


def kits(home, away):
    """Maillots de conférence ; chacun garde le casque de son club."""
    from FootballEngine import roster, view2d
    from Game import appearance
    out = view2d.kit_colors(home.name, away.name, COLORS)
    club, colors = dict(zip(*(lambda f: (f["player_id"], f["Team"]))(_players()))), roster.team_colors()
    for t in (home, away):
        ids = [(p.id, p.position) for lst in t.players.values() for p in lst]
        out[t.name]["num"] = view2d.jersey_numbers(ids)
        out[t.name]["look"] = appearance.looks([i for i, _ in ids])
        out[t.name]["hats"] = {i: [colors[club[i]]["primary"], colors[club[i]]["secondary"]] for i, _ in ids if club.get(i) in colors}
    return out


def match_row(save):
    """Le match tel que Game/live_match.LiveMatch le joue : vous dirigez (ou regardez) l'équipe de votre conférence."""
    if not is_open(save):
        raise ValueError("The Pro Bowl is played between the conference finals and the Super Bowl.")
    if not (can_coach(save) or modes.can_spectate(save)):
        raise ValueError("Your staff is preparing the Super Bowl." if save["team"] in finalists(save) else "You cannot coach this game.")
    home, away = sheets(save)
    return {"game_id": GAME_ID, "week": "Pro Bowl", "home": home.name, "away": away.name, "exhibition": "Pro Bowl", "sheets": (home, away), "side": conference_of(save["team"]), "kits": kits(home, away)}


def _mvp(stats, winner, votes=None):
    """`votes` : {poste: coefficient}, le penchant des votants."""
    best = max(((sum(w * float(v.get(k) or 0) for k, w in MVP_POINTS.items()) * (votes or {}).get(v.get("position"), 1.0), pid) for pid, v in stats.items() if v.get("team") == winner), default=None)
    if best is None:
        return None
    v = stats[best[1]]
    line = [f"{int(v.get(k) or 0)} {label}" for k, label in (("pass_yds", "passing yards"), ("pass_td", "TD passes"), ("rush_yds", "rushing yards"), ("rush_td", "rushing TD"), ("rec_yds", "receiving yards"),
                                                           ("rec_td", "receiving TD"), ("tackles", "tackles"), ("sacks", "sacks"), ("ints", "interceptions"), ("def_td", "defensive TD")) if int(v.get(k) or 0) > 0]
    return {"player_id": best[1], "name": " ".join(str(v["name"]).split()), "position": v["position"], "line": ", ".join(line[:4])}


def record(save, score, stats, coached=False):
    """Garde le résultat ; un second appel pour la même saison ne change rien."""
    old = result_of(save)
    if old is not None:
        return old
    winner = max(score, key=score.get) if len(set(score.values())) > 1 else None
    row = {"year": int(save["year"]), "score": {k: int(v) for k, v in score.items()}, "winner": winner, "mvp": _mvp(stats, winner or CONFERENCES[0]), "coached": bool(coached),
           "side": conference_of(save.get("team"))}
    save.setdefault("pro_bowls", []).append(row)
    club = _players().set_index("player_id")["Team"]
    if row["mvp"]:
        row["mvp"]["team"] = str(club.get(row["mvp"]["player_id"], ""))
    write_save(save)
    return row


def simulate(save):
    """Les staffs le jouent."""
    if not is_open(save):
        raise ValueError("The Pro Bowl is played between the conference finals and the Super Bowl.")
    from FootballEngine.game import simulate_game
    home, away = sheets(save)
    seed = zlib.crc32(f"{save['year']}|{sorted(finalists(save))}|{home.rating():.3f}|{away.rating():.3f}".encode())      # tirage à part : ne décale pas ceux de la saison
    from Game import traits
    found, big = traits.for_match((home, away), playoff=True, save=save)
    r = simulate_game(home, away, seed=seed, playoff=True, neutral=True, traits=found, big_game=big)
    return record(save, r.score, r.stats)


def before_super_bowl(save, progress=lambda m: None):
    """Avant de jouer le Super Bowl : le Pro Bowl joué en direct mais pas encore refermé est enregistré, sinon les staffs le jouent."""
    from Game import live_match
    live_match.collect_exhibition(save)
    if is_open(save):
        progress("Pro Bowl...")
        simulate(save)


def view(save):
    """Carte de l'écran de saison : les deux équipes pendant la semaine du Pro Bowl, puis le résultat."""
    out = {"on": enabled(save), "open": is_open(save), "result": result_of(save), "history": [r for r in (save.get("pro_bowls") or [])][-12:][::-1]}
    if not out["open"]:
        return out
    from Game.hall_of_fame import PRO_BOWL_SLOTS
    pick, led, team, final = selection(save), staffs(save), save["team"], finalists(save)
    line = lambda r: {"player_id": r["player_id"], "name": " ".join(str(r["name"]).split()), "team": r["Team"], "position": r["position"], "alternate": bool(r.get("alternate"))}      # noqa: E731
    coaches = pd.read_csv("Coaches/team_coaches.csv") if os.path.exists("Coaches/team_coaches.csv") else None
    head = {}
    if coaches is not None:
        from FootballEngine import roster
        table = roster.coach_table()
        head = {c: getattr((table.get(led[c]) or {}).get("HC"), "name", "") for c in CONFERENCES}
    out.update(side=conference_of(team), can_coach=can_coach(save), can_watch=modes.can_spectate(save), busy=team in final, staff={c: {"team": led[c], "coach": head.get(c, "")} for c in CONFERENCES},
               positions=[{"position": pos, **{c: [line(r) for r in pick[c]["players"] if r["position"] == pos] for c in CONFERENCES}} for pos in PRO_BOWL_SLOTS],
               absent=[{**line(r), "why": w} for c in CONFERENCES for r, w in pick[c]["absent"]],
               mine=[{**line(r), "why": w} for c in CONFERENCES for r, w in [(r, None) for r in pick[c]["players"]] + pick[c]["absent"] if r["Team"] == team])
    return out
