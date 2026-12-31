"""
Vestiaire : moral des joueurs, cohésion d'équipe (team chemistry) et capitaines.

Moral de chaque joueur (0-100, 60 = neutre, Players/player_status.csv colonne `morale`). Chaque semaine il bouge selon :
  - le résultat du match (victoire / défaite, selon l'écart) et sa propre performance ;
  - les capitaines (leadership élevé : soutien constant) ;
  - la présence de troublemakers dans l'effectif (niveau réel : Game/conduct.py) ;
  - la perte d'un joueur important sur blessure longue ;
  - votre décision d'entraînement « team building » (la semaine concernée) ;
  - un retour progressif vers la normale.
Sa sensibilité (trait caché, FootballEngine/knowledge.sensitivity) définit à quel point son moral bouge : un joueur sensible monte et chute plus
fort, y compris pendant le match (momentum, FootballEngine/game.py).

Cohésion d'équipe (Teams/team_chemistry.csv) : moral moyen des titulaires, résultats récents, qualité du staff (team_chemistry des coachs),
leadership des capitaines, moins l'effet des troublemakers et des pertes sur blessure. Elle donne ±1 point d'attributs à tous les joueurs en match.

Capitaines : 3 au plus ; vous les choisissez (save["captains"]), sinon (et pour les équipes IA) ce sont les titulaires au meilleur leadership.
"""
import os
import zlib

import numpy as np
import pandas as pd

from FootballEngine import knowledge as KN
from Game.core import load_status, write_save, write_status

CHEMISTRY_PATH = KN.CHEMISTRY_PATH
MAX_CAPTAINS = 3
MORALE_START = KN.MORALE_NEUTRAL
PRIDE, PRIDE_BELOW = 0.10, 35.0          # au fond du trou, la fierté du métier retient les joueurs : le moral remonte plus vite sous ce niveau (sans quoi une équipe pouvait finir à -34 points par match)
REVERT = 0.12                      # part de l'écart au moral neutre résorbée chaque semaine
TROUBLE_WEIGHT = {1: 0.15, 2: 0.45, 3: 1.0}
LEAD_NEUTRAL = 65.0                # leadership d'équipe « moyen » de la ligue (capitaines + titulaires)
KEY_INJURY_WEEKS = 4
KEY_INJURY_SHOCK = 2.5
BUILDING_MORALE = 3.0
BUILDING_CHEM = 4.0
# Équipes IA : un staff qui voit son vestiaire s'effondrer (moral des titulaires bas, cohésion basse) organise lui aussi un team building (comme vous : il prend une séance
# d'entraînement). C'est le contrepoids de la boucle résultats -> moral -> niveau de jeu : une mauvaise équipe peut redresser son vestiaire, un bon staff le fait mieux.
AI_BUILDING_MORALE_FLOOR, AI_BUILDING_CHEM_FLOOR = 55.0, 48.0        # sous ces niveaux (moral moyen des titulaires, cohésion), le besoin apparaît
AI_BUILDING_MAX_P = 0.7                                               # probabilité maximale par semaine pour un besoin complet et un staff excellent
AI_BUILDING_COOLDOWN = 2                                              # semaines minimum entre deux sessions
AI_BUILDING_TEACH_COST = 0.75                                         # la session prend une séance : l'apprentissage du playbook de la semaine est réduit d'autant
COLUMNS = ["Team", "chemistry", "lead", "results", "morale", "coaches", "leaders", "trouble", "injury_pen", "building"]


def label(value, cuts=(80, 62, 42)):
    return "Exceptional" if value >= cuts[0] else "High" if value >= cuts[1] else "Medium" if value >= cuts[2] else "Weak"


LEAD_CUTS = (90, 74, 54)           # le leadership monte avec l'expérience : seuils plus hauts


def _frame(players, ratings):
    """players (équipe, joueur, titulaire...) enrichi de exp, leadership, sensibilité."""
    r = ratings.drop_duplicates("player_id").set_index("player_id")
    df = players.drop_duplicates("player_id").copy()
    df["exp"] = df["player_id"].map(r["exp"] if "exp" in r.columns else pd.Series(dtype=float)).fillna(0.0)
    if "age" in df.columns:
        df["exp"] = np.where(df["exp"] <= 0, (df["age"] - 22).clip(lower=0), df["exp"])         # colonne exp non tenue à jour : estimée depuis l'âge
    df["leadership"] = [KN.leadership(p, e) for p, e in zip(df["player_id"], df["exp"])]
    df["sens"] = [KN.sensitivity(p) for p in df["player_id"]]
    return df


def captains(save, team, frame):
    """Capitaines de l'équipe (identifiants) : votre choix pour votre équipe (sinon auto), les meilleurs leaders titulaires pour les autres."""
    mine = frame[frame["team_name"] == team]
    if team == save.get("team") and save.get("captains"):
        chosen = [p for p in save["captains"] if p in set(mine["player_id"])]
        if chosen:
            return chosen[:MAX_CAPTAINS]
    pool = mine[mine["starter"]] if "starter" in mine.columns else mine
    return list(pool.sort_values("leadership", ascending=False).head(MAX_CAPTAINS)["player_id"])


def current_captains(save):
    """Identifiants des capitaines de votre équipe, tels qu'ils comptent aujourd'hui."""
    from Game.season import _roster_players
    return [str(p) for p in captains(save, save["team"], _frame(_roster_players(save), pd.read_csv("Players/all_players_ratings.csv")))]


def _lead_score(frame, team, caps):
    """Leadership de l'équipe (0-100) : capitaines pour 70 %, reste des titulaires pour 30 %."""
    mine = frame[frame["team_name"] == team]
    if mine.empty:
        return 50.0
    lead, chosen = mine["leadership"].to_numpy(dtype=float), mine["player_id"].isin(caps).to_numpy()
    cap = lead[chosen]
    rest = lead[mine["starter"].to_numpy(dtype=bool) & ~chosen] if "starter" in mine.columns else lead
    cap_v = float(cap.mean()) if len(cap) else 40.0
    rest_v = float(rest.mean()) if len(rest) else 45.0
    return 0.7 * cap_v + 0.3 * rest_v


def _recent_results(year, teams, n=4):
    path = f"Games/{year}/season_results.csv"
    out = {t: [] for t in teams}
    if not os.path.exists(path):
        return out
    r = pd.read_csv(path)
    for row in r.itertuples(index=False):
        d = float(row.Home_Score) - float(row.Away_Score)
        out.setdefault(row.Home, []).append(d)
        out.setdefault(row.Away, []).append(-d)
    return {t: v[-n:] for t, v in out.items()}


def load():
    if not os.path.exists(CHEMISTRY_PATH):
        return pd.DataFrame(columns=COLUMNS)
    df = pd.read_csv(CHEMISTRY_PATH)
    for c in COLUMNS:
        if c not in df.columns:
            df[c] = 0.0
    return df


def on():
    """Cohésion et moral font-ils partie de cette partie ? (Game/versions.py)"""
    return KN.module_on(KN.CHEMISTRY)


def start_over():
    """Module coupé ou rallumé : plus de moral ni de cohésion en mémoire, tout le monde est au neutre."""
    status = load_status()
    if len(status) and "morale" in status.columns:
        status["morale"] = np.nan
        write_status(status)
    if os.path.exists(CHEMISTRY_PATH):
        os.remove(CHEMISTRY_PATH)


def new_season():
    """Nouvelle saison : le moral revient à moitié vers la normale, les pénalités de blessure disparaissent."""
    if not on():
        return
    status = load_status()
    if len(status) and "morale" in status.columns:
        status["morale"] = MORALE_START + 0.5 * (status["morale"].fillna(MORALE_START) - MORALE_START)
        write_status(status)
    df = load()
    if len(df):
        df["injury_pen"] = 0.0
        df.to_csv(CHEMISTRY_PATH, index=False)


MUTINY_BELOW, CONTENT_ABOVE = 35.0, 75.0
MUTINY_CHANCE, CONTENT_CHANCE = 0.15, 0.10


def _morale_contracts(save, week, frame, morale, status):
    """Le moral pèse sur les prolongations : un joueur en dernière année de contrat au moral très bas refuse de prolonger (15 % par semaine), un joueur heureux accepte à nouveau (10 %)."""
    import zlib
    rng = np.random.default_rng(zlib.crc32(f"mood-{save['year']}-{week}".encode()))
    news = []
    if "refuses_extension" not in status.columns or "years" not in frame.columns:
        return news
    last_year = frame.drop_duplicates("player_id").set_index("player_id")
    last_year = last_year[last_year["years"] <= 1]
    for pid in last_year.index.intersection(morale.index):
        m, refuses = morale[pid], bool(status.loc[pid, "refuses_extension"])
        if not refuses and m < MUTINY_BELOW and rng.random() < MUTINY_CHANCE:
            status.loc[pid, "refuses_extension"] = True
            if last_year.loc[pid, "team_name"] == save.get("team"):
                news.append(f"Locker room: {last_year.loc[pid, 'name']} is upset and does not want to re-sign.")
        elif refuses and m > CONTENT_ABOVE and rng.random() < CONTENT_CHANCE:
            status.loc[pid, "refuses_extension"] = False
            if last_year.loc[pid, "team_name"] == save.get("team"):
                news.append(f"Locker room: {last_year.loc[pid, 'name']} feels good about the team and agrees to discuss an extension.")
    return news


def snap_shares(year, game_ids):
    """{player_id: part des actions de son équipe (attaque ou défense) jouées} sur les matchs de la semaine ; absent = n'a pas joué."""
    from FootballEngine import gamelog
    count, total = {}, {}
    for gid in game_ids:
        path = f"Games/{year}/GameLogs/{gid}_events.json"
        for e in gamelog.events(path) or ():
            if e.get("type") not in ("run", "pass", "sack") or not e.get("on_field"):
                continue
            sit = e["situation"]
            for side, team in (("offense", sit["offense"]), ("defense", sit["defense"])):
                total[(team, side)] = total.get((team, side), 0) + 1
                for pid in e["on_field"].get(side, []):
                    key = (str(pid), team, side)
                    count[key] = count.get(key, 0) + 1
    out = {}
    for (pid, team, side), n in count.items():
        out[pid] = max(out.get(pid, 0.0), n / max(1, total[(team, side)]))
    return out


def building_scales(save, week, frame, morale, old, staff, user_building):
    """
    {équipe: intensité du team building de la semaine (0 à 1)}. Votre équipe : 1 si vous l'avez décidé. Équipes IA (et la vôtre si vous ne gérez pas le coaching) : le staff réagit au
    moral des titulaires et à la cohésion de la semaine passée ; probabilité selon le besoin et la cohésion du head coach (+ physio), efficacité selon la même qualité.
    Retient les équipes IA qui ont organisé une session dans save["ai_building"] (coût en apprentissage du playbook) et la dernière semaine dans save["ai_building_last"].
    """
    from Game import delegation, modes
    me = save.get("team") if modes.controls_coach(save) and not delegation.is_delegated(save, "locker") else None
    last = dict(save.get("ai_building_last") or {})
    scales, held = {}, []
    started = frame[frame["starter"]] if "starter" in frame.columns else frame
    for team in sorted(frame["team_name"].dropna().unique()):
        if team == me:
            if user_building:
                scales[team] = 1.0
            continue
        if week - last.get(team, -99) < AI_BUILDING_COOLDOWN:
            continue
        pids = [p for p in started[started["team_name"] == team]["player_id"] if p in morale.index]
        m_avg = float(morale[pids].mean()) if pids else MORALE_START
        chem = float(old["chemistry"].get(team, 55.0)) if len(old) and team in old.index else 55.0
        need = max(0.0, AI_BUILDING_MORALE_FLOOR - m_avg) / 12.0 + max(0.0, AI_BUILDING_CHEM_FLOOR - chem) / 15.0
        if need <= 0:
            continue
        skill = float(np.clip(0.6 + 0.25 * float((staff or {}).get(team, {}).get("chemistry", 0.0)), 0.25, 1.0))
        rng = np.random.default_rng(zlib.crc32(f"ai-building-{save['year']}-{week}-{team}".encode()))
        if rng.random() < min(1.0, need) * AI_BUILDING_MAX_P * skill:
            scales[team] = skill
            held.append(team)
            last[team] = week
    save["ai_building"], save["ai_building_last"] = held, last
    if held and os.path.isdir(f"Games/{save['year']}"):             # journal (mesure du health check)
        log = f"Games/{save['year']}/ai_building.csv"
        pd.DataFrame({"Week": week, "Team": held}).to_csv(log, mode="a", header=not os.path.exists(log), index=False)
    return scales


def week_update(save, week, players, rows, injuries, staff=None, building=False, game_ids=(), boost=None, rested=(), stakes=None):
    """
    Après une semaine de matchs. players : joueurs sous contrat (player_id, team_name, starter, grade, position) ; rows : résultats de la semaine
    (Home, Away, Home_Score, Away_Score) ; injuries : nouvelles blessures [{player_id, weeks}] ; building : votre équipe a fait du team building.
    Retourne les nouvelles du vestiaire pour votre équipe (liste de textes).
    """
    if not on():
        return []
    from Game import conduct
    snaps = snap_shares(save["year"], game_ids)
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    frame = _frame(players, ratings)
    status = load_status()
    if "morale" not in status.columns:
        status["morale"] = np.nan
    status = status.set_index("player_id")
    ids = [p for p in frame["player_id"] if p in status.index]
    morale = status["morale"].reindex(ids).fillna(MORALE_START)
    production = status["production"].reindex(ids).fillna(50.0)
    team_of = frame.set_index("player_id")["team_name"].reindex(ids)
    sens = frame.set_index("player_id")["sens"].reindex(ids) / 50.0
    teams = sorted(frame["team_name"].dropna().unique())
    results = _recent_results(save["year"], teams)
    old = load().set_index("Team") if len(load()) else pd.DataFrame(columns=COLUMNS[1:], index=pd.Index([], name="Team"))
    margin = {}
    for r in rows.itertuples(index=False):
        d = float(r.Home_Score) - float(r.Away_Score)
        margin[r.Home], margin[r.Away] = d, -d
    # blessures importantes : titulaires parmi les meilleurs de leur poste, absents au moins 4 semaines
    ranks = frame.assign(rank=frame.groupby("position")["grade"].rank(ascending=False, pct=True)).set_index("player_id")["rank"]
    key_hit = {}
    news = []
    names = frame.set_index("player_id")["name"]
    for inj in injuries:
        pid = inj["player_id"]
        if inj["weeks"] >= KEY_INJURY_WEEKS and pid in ranks.index and bool(frame.set_index("player_id").loc[pid, "starter"]) and ranks[pid] <= 0.25:
            t = frame.set_index("player_id").loc[pid, "team_name"]
            key_hit[t] = key_hit.get(t, 0) + 1
            if t == save.get("team"):
                news.append(f"Locker room: the injury of {names[pid]} ({inj['weeks']} week(s) weighs on team morale.")
    # troublemakers (niveau réel) et capitaines par équipe
    trouble, caps, lead = {}, {}, {}
    squads = dict(tuple(frame.groupby("team_name")))
    for t in teams:
        mine = squads[t]
        trouble[t] = sum(TROUBLE_WEIGHT.get(conduct.character_level(p), 0.0) for p in mine["player_id"])
        caps[t] = captains(save, t, mine)
        lead[t] = _lead_score(mine, t, caps[t])
    mean_trouble = float(np.mean(list(trouble.values()))) if trouble else 0.0
    trouble_rel = {t: v - mean_trouble for t, v in trouble.items()}            # seule la présence au-dessus de la moyenne de la ligue pèse
    t_ser = team_of
    margin_v = t_ser.map(margin)
    delta = (np.clip(margin_v / 14.0, -1.5, 1.5) * 3.0).fillna(0.0)                       # victoire ou défaite
    from Game import skill_tree
    after_loss, after_win = skill_tree.result_shares(save)                                # votre coach a la mémoire courte (arbre Leader of Men)
    if after_loss != 1.0:
        delta = delta * np.where(t_ser == save.get("team"), np.where(delta < 0, after_loss, after_win), 1.0)
    if stakes:                                                                            # match contre le rival du head coach (Game/rivalries.py)
        delta = delta * t_ser.map(stakes).fillna(1.0)
    delta = delta + (production - 50.0) * 0.05                                          # sa propre forme
    lead_v = t_ser.map(lead).fillna(50.0)
    delta = delta + (lead_v - LEAD_NEUTRAL) * 0.02                                              # les capitaines tiennent le vestiaire
    damp = 1.0 - 0.5 * np.clip((lead_v - LEAD_NEUTRAL) / 25.0, 0.0, 1.0)
    delta = delta - np.clip(0.5 * t_ser.map(trouble_rel).fillna(0.0), -0.5, 2.0) * damp        # troublemakers dans l'effectif
    delta = delta - KEY_INJURY_SHOCK * t_ser.map(key_hit).fillna(0.0) * damp
    scales = building_scales(save, week, frame, morale, old, staff, building)
    delta = delta + t_ser.map(scales).fillna(0.0) * BUILDING_MORALE
    if boost:                                                                             # Saturday: press conference and team meeting
        delta = delta + np.where(t_ser == save.get("team"), float(boost.get("morale", 0.0)), 0.0)
    from Game import traits
    diva = traits.diva_morale(zip(frame["player_id"], frame["position"]), production.to_dict(), save)
    if diva:
        delta = delta + pd.Series(diva).reindex(delta.index).fillna(0.0)
    delta = delta * sens                                                                  # sensibilité du joueur
    morale = (morale + delta + (REVERT + PRIDE * np.clip((PRIDE_BELOW - morale) / 25.0, 0.0, 1.0)) * (MORALE_START - morale)).clip(5.0, 98.0)
    morale, locker_news = _locker_events(save, week, frame, morale, lead, trouble_rel, sens, snaps, rested)
    news.extend(locker_news)
    status.loc[morale.index, "morale"] = morale.round(1)
    news.extend(_morale_contracts(save, week, frame, morale, status))
    write_status(status.reset_index())
    # cohésion d'équipe
    coach_z = {t: float((staff or {}).get(t, {}).get("chemistry", 0.0)) for t in teams}
    out, leader = [], dict(zip(frame["player_id"], frame["leadership"]))
    started = frame[frame["starter"]] if "starter" in frame.columns else frame
    for t in teams:
        pids = [p for p in started[started["team_name"] == t]["player_id"] if p in morale.index]
        m_avg = float(morale[pids].mean()) if pids else MORALE_START
        rec = results.get(t, [])
        res = float(np.clip(50.0 + 10.0 * (sum(d > 0 for d in rec) - sum(d < 0 for d in rec)) + 0.4 * (np.mean(rec) if rec else 0.0), 10.0, 90.0))
        coach = float(np.clip(50.0 + 18.0 * coach_z[t], 15.0, 90.0))
        prev_pen = float(old["injury_pen"].get(t, 0.0)) if len(old) and t in old.index else 0.0
        inj_pen = prev_pen * 0.7 + 6.0 * key_hit.get(t, 0)
        trouble_pen = float(np.clip(3.0 * trouble_rel.get(t, 0.0), -3.0, 12.0)) * (1.0 - 0.4 * float(np.clip((lead[t] - LEAD_NEUTRAL) / 25.0, 0.0, 1.0)))
        bld = BUILDING_CHEM * scales.get(t, 0.0)
        if boost and t == save.get("team"):
            bld += float(boost.get("chem", 0.0))
        chem = 0.35 * m_avg + 0.20 * res + 0.20 * coach + 0.25 * float(np.clip(50.0 + (lead[t] - LEAD_NEUTRAL) * 1.2, 10.0, 95.0)) - trouble_pen - min(15.0, inj_pen) + bld
        cap_lead = [float(leader[p]) for p in caps[t]]
        out.append({"Team": t, "chemistry": round(float(np.clip(chem, 15.0, 95.0)), 1), "lead": round(float(np.mean(cap_lead)) if cap_lead else 40.0, 1),
                    "results": round(res, 1), "morale": round(m_avg, 1), "coaches": round(coach, 1), "leaders": round(lead[t], 1),
                    "trouble": round(trouble_pen, 1), "injury_pen": round(inj_pen, 2), "building": bld})
    pd.DataFrame(out, columns=COLUMNS).to_csv(CHEMISTRY_PATH, index=False)
    return news


FRUSTRATION = 2.0                  # moral perdu par semaine par un joueur qui joue bien moins que ce qu'attend son niveau (x déficit)
EXPECTED_SHARE = {"QB": 0.9, "OL": 0.85, "WR": 0.7, "TE": 0.6, "RB": 0.55, "DL": 0.6, "LB": 0.65, "CB": 0.75, "S": 0.75}   # part des actions attendue d'un titulaire
REQUEST_BELOW = 42.0               # sous ce moral, un remplaçant frustré demande du temps de jeu
PROMISE_WEEKS = 3
PROMISE_BONUS, REFUSE_PENALTY, BROKEN_PENALTY, KEPT_BONUS = 10.0, 5.0, 15.0, 5.0
REQUEST_COOLDOWN = 4
LATER_COOLDOWN = 2             # « on verra » : semaines avant qu'il ne revienne


def _locker_events(save, week, frame, morale, lead, trouble_rel, sens, snaps=None, rested=()):
    """Conflits entre joueurs, remplaçants frustrés et demandes de temps de jeu, promesses tenues ou rompues. Retourne (moral mis à jour, nouvelles de votre équipe)."""
    import zlib
    snaps = snaps or {}
    news = []
    order, morale = morale.index, morale.to_dict()                                # un dictionnaire : des milliers de lectures et d'écritures joueur par joueur
    rng = np.random.default_rng(zlib.crc32(f"locker-{save['year']}-{week}".encode()))
    fi = frame.set_index("player_id")
    me = save.get("team")
    from Game import delegation
    asks_you = not delegation.is_delegated(save, "locker")                       # vestiaire confié : vos adjoints reçoivent les joueurs, aucune demande ne vous arrive
    # conflits : plus fréquents avec des troublemakers et peu de leadership
    for t in sorted(frame["team_name"].dropna().unique()):
        lead_n = float(np.clip((lead.get(t, LEAD_NEUTRAL) - LEAD_NEUTRAL) / 25.0, -1.0, 1.0))
        p = float(np.clip(0.03 + 0.025 * max(0.0, trouble_rel.get(t, 0.0)) - 0.02 * lead_n, 0.004, 0.2))
        if rng.random() >= p:
            continue
        mates = [x for x in fi[(fi["team_name"] == t) & fi["starter"]].index if x in morale]
        if len(mates) < 2:
            continue
        w = np.array([1.0 + 1.5 * (1 if _level(x) else 0) + max(0.0, (55.0 - morale[x]) / 25.0) for x in mates])
        a, b = rng.choice(len(mates), size=2, replace=False, p=w / w.sum())
        a, b = mates[a], mates[b]
        calmed = rng.random() < 0.35 + 0.35 * max(0.0, lead_n)                      # un capitaine désamorce
        hit = 1.0 if calmed else 4.0
        for x in (a, b):
            morale[x] = max(5.0, morale[x] - hit * float(sens.get(x, 1.0)))
        if t == me:
            news.append(f"Locker room: {fi.loc[a, 'name']} and {fi.loc[b, 'name']} clashed" + (". A captain calmed things down." if calmed else ": the atmosphere is suffering."))
    # temps de jeu : part des actions jouées par rapport à ce qu'attend un joueur de ce niveau (titulaire ou remplaçant)
    reqs = [r for r in (save.get("requests") or []) if r["player_id"] in fi.index]
    promises = dict(save.get("promises") or {})
    cooldown = dict(save.get("request_cooldown") or {})
    starters_min = fi[fi["starter"]].groupby(["team_name", "position"])["grade"].min()
    deficits = {}
    for pid, r in zip(fi.index, fi.to_dict("records")):
        share = snaps.get(pid)
        if share is None or pid not in morale or r["position"] in ("K", "P", "LS"):
            continue
        floor = starters_min.get((r["team_name"], r["position"]))
        entitled = bool(r["starter"]) or (floor is not None and r["grade"] >= floor - 2.0 and r["age"] <= 31)
        if not entitled:
            continue
        expected = EXPECTED_SHARE.get(r["position"], 0.55)
        deficit = max(0.0, 1.0 - share / expected)
        deficits[pid] = deficit
        if deficit > 0.15:
            morale[pid] = max(5.0, morale[pid] - FRUSTRATION * deficit * float(sens.get(pid, 1.0)))
        if asks_you and r["team_name"] == me and deficit > 0.3 and morale[pid] < REQUEST_BELOW and pid not in promises and cooldown.get(pid, -99) <= week                 and not any(q["player_id"] == pid for q in reqs):
            reqs.append({"player_id": pid, "name": r["name"], "position": r["position"], "week": int(week), "share": round(share * 100)})
            news.append(f"Locker room: {r['name']} ({r['position']}) requests more playing time ({round(share * 100)} % of plays).")
    # promesses : tenues si le joueur a vraiment joué ce qu'il attendait, rompues à l'échéance sinon
    for pid, due in list(promises.items()):
        if pid not in fi.index or fi.loc[pid, "team_name"] != me:
            promises.pop(pid)
            continue
        if pid in snaps and snaps[pid] >= 0.8 * EXPECTED_SHARE.get(fi.loc[pid, "position"], 0.55):
            morale[pid] = min(98.0, morale[pid] + KEPT_BONUS)
            news.append(f"Locker room: {fi.loc[pid, 'name']} received promised playing time.")
            promises.pop(pid)
        elif pid in rested:
            promises[pid] = due + 1
        elif week >= due:
            morale[pid] = max(5.0, morale[pid] - BROKEN_PENALTY)
            news.append(f"Locker room: {fi.loc[pid, 'name']} is furious, the promise of playing time was not kept.")
            promises.pop(pid)
            cooldown[pid] = week + REQUEST_COOLDOWN
    save["requests"], save["promises"], save["request_cooldown"] = reqs, promises, cooldown
    return pd.Series(morale, dtype=float).reindex(order), news


def _level(pid):
    from Game import conduct
    return conduct.character_level(pid)


def answer_request(save, player_id, answer):
    """Réponse à une demande de temps de jeu : promettre (moral en hausse, à tenir sous 3 semaines), refuser (moral en baisse) « gagne ta place » (selon l'homme, Game/player_scenes.py) ou « on verra » (sans effet)."""
    reqs = save.get("requests") or []
    if not any(r["player_id"] == player_id for r in reqs):
        raise ValueError("No request from this player.")
    if answer not in ("promise", "refuse", "earn", "later"):
        raise ValueError("Unknown response.")
    status = load_status()
    i = status.index[status["player_id"] == player_id]
    if "morale" not in status.columns:
        status["morale"] = np.nan
    cur = float(status.loc[i, "morale"].fillna(MORALE_START).iloc[0]) if len(i) else MORALE_START
    from Game import memories, player_scenes
    case = ""
    if answer == "earn":
        case, move = player_scenes.earn(player_id)
        new = min(98.0, max(5.0, cur + move))
        save.setdefault("request_cooldown", {})[player_id] = int(save.get("week", 0)) + REQUEST_COOLDOWN
    elif answer == "later":                          # sans effet : il repasse bientôt
        new = cur
        save.setdefault("request_cooldown", {})[player_id] = int(save.get("week", 0)) + LATER_COOLDOWN
    elif answer == "promise":
        new = min(98.0, cur + PROMISE_BONUS)
        save.setdefault("promises", {})[player_id] = int(save.get("week", 0)) + PROMISE_WEEKS
    else:
        new = max(5.0, cur - REFUSE_PENALTY)
        save.setdefault("request_cooldown", {})[player_id] = int(save.get("week", 0)) + REQUEST_COOLDOWN
    if len(i):
        status.loc[i, "morale"] = round(new, 1)
        write_status(status)
    save["requests"] = [r for r in reqs if r["player_id"] != player_id]
    write_save(save)
    return {"requests": save["requests"], "promises": save.get("promises", {}), "line": memories.safe(player_scenes.reply, player_id, answer, case) or ""}


def view(save):
    """Écran Vestiaire : cohésion de votre équipe et ses composantes, capitaines, joueurs au moral bas / haut, tous les joueurs avec leadership."""
    from Game.season import _roster_players
    from Game import conduct, memories, player_scenes
    players = _roster_players(save)
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    frame = _frame(players, ratings)
    mine = frame[frame["team_name"] == save["team"]].copy()
    status = load_status()
    st = status.drop_duplicates("player_id").set_index("player_id") if len(status) else pd.DataFrame()
    mine["morale"] = mine["player_id"].map(st["morale"] if "morale" in st.columns else pd.Series(dtype=float)).fillna(MORALE_START).round(0)
    caps = captains(save, save["team"], frame)
    chem = load()
    row = chem[chem["Team"] == save["team"]]
    comp = None
    league = {}
    if len(row):
        r = row.iloc[0]
        comp = {k: float(r[k]) for k in ("chemistry", "lead", "results", "morale", "coaches", "leaders", "trouble", "injury_pen", "building")}
        ranking = chem.sort_values("chemistry", ascending=False)["Team"].tolist()
        league = {"rank": ranking.index(save["team"]) + 1, "teams": len(ranking)}
    people = []
    for r in mine.sort_values(["starter", "leadership"], ascending=[False, False]).itertuples():
        people.append({"player_id": r.player_id, "name": r.name, "position": r.position, "age": int(r.age), "exp": int(r.exp), "starter": bool(r.starter),
                       "leadership": label(r.leadership, LEAD_CUTS), "leadership_value": round(float(r.leadership)),
                       "sensitivity": label(r.sens), "morale": float(r.morale), "captain": r.player_id in caps,
                       "trouble": conduct.character_level(r.player_id) if conduct.known_character(r.player_id) else None})
    return {"available": True, "chemistry": comp, "league": league, "captains": caps, "max_captains": MAX_CAPTAINS, "players": people,
            "requests": [{**r, "says": memories.safe(player_scenes.opening, save, r) or ""} for r in save.get("requests") or []], "promises": save.get("promises") or {}, "custom": bool(save.get("captains")), "team_building": bool((save.get("week_days") or {}).get("team_building"))}


def set_captains(save, ids):
    if len(ids) > MAX_CAPTAINS:
        raise ValueError(f"{MAX_CAPTAINS} captains at maximum.")
    from Game.season import _roster_players
    mine = set(_roster_players(save).query("team_name == @save['team']")["player_id"])
    if any(p not in mine for p in ids):
        raise ValueError("A captain must be on your roster.")
    save["captains"] = list(ids)
    write_save(save)
    return {"captains": save["captains"]}
