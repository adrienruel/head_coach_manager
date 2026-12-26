"""
Socle du jeu : sauvegarde, tâches longues, accès aux données, marché des salaires, contrats.

Ce module fait partie de Game/engine.py (façade qui réexporte tout) : voir ce fichier pour la vue d'ensemble.
"""
import json
import os
import threading
import time
import traceback
from contextlib import contextmanager

import numpy as np
import pandas as pd

from Game import economy, fastcsv
from Game import player_status as PS
from Game import trade_windows


fastcsv.install()               # les CSV de données sont relus très souvent : lectures mises en cache (voir Game/fastcsv.py)

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVE_PATH = "Game/save.json"
BACKUP_DIR = "Game/backups"

ECONOMY_VERSION = 3             # 3 = salaires calés sur les médianes de la NFL par poste (voir Game/economy.py) ; 2 = première échelle NFL
STATUS_PATH = PS.STATUS_PATH

ROSTER_LIMIT = 53
OFFSEASON_ROSTER_LIMIT = 90     # limite pendant l'intersaison, comme en NFL (coupes à 53 avant la saison)

POSITIONS = ["QB", "RB", "FB", "WR", "TE", "OL", "DL", "LB", "CB", "S", "K", "P", "LS"]
POSITION_MULT = {"QB": 2.0, "WR": 1.3, "RB": 0.9, "TE": 1.0, "OL": 1.1, "DL": 1.35, "LB": 1.2, "CB": 1.3,
                 "S": 1.1, "K": 0.7, "P": 0.6}

PHASES = ["setup", "coach_hiring", "resign", "free_agency", "draft", "preseason", "season", "season_done"]
_lock = threading.RLock()

JOB = {"running": False, "name": "", "message": "", "error": None, "started": 0.0}


@contextmanager
def use_save_path(path):
    """Utilise temporairement un autre fichier de sauvegarde (simulation sans interface : ne touche pas à votre partie)."""
    global SAVE_PATH
    previous, SAVE_PATH = SAVE_PATH, path
    try:
        yield
    finally:
        SAVE_PATH = previous


def load_save():
    """Lit la sauvegarde. Écrite de façon atomique (voir write_save) ; on réessaie brièvement par prudence (Windows)."""
    if not os.path.exists(SAVE_PATH):
        return {"phase": "setup"}
    for attempt in range(6):
        try:
            with open(SAVE_PATH, encoding="utf-8") as f:
                save = json.load(f)
            if save.get("match_engine"):                      # choix du moteur de match (« old » / « new »), lu par les processus de simulation
                os.environ["FOOTBALL_ENGINE"] = save["match_engine"]
            _sync_modules(save)
            return save
        except (json.JSONDecodeError, PermissionError):
            if attempt == 5:
                raise
            time.sleep(0.05)


def _sync_modules(save):
    """Modules coupés de cette partie (Game/versions.py), recopiés pour le moteur (Teams/modules.json) quand ils changent : le fichier suit donc la sauvegarde chargée."""
    from FootballEngine import knowledge
    from Game import versions
    if not save.get("team"):
        return
    off = versions.modules_off(save)
    if off == knowledge.modules_off():
        return
    if not off:
        if os.path.exists(knowledge.MODULES_PATH):
            os.remove(knowledge.MODULES_PATH)
        return
    tmp = knowledge.MODULES_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"off": sorted(off)}, f)
    os.replace(tmp, knowledge.MODULES_PATH)


def write_save(save):
    """Écriture atomique : fichier temporaire puis remplacement, pour qu'une lecture simultanée ne voie jamais un fichier tronqué."""
    _sync_modules(save)
    os.makedirs(os.path.dirname(SAVE_PATH), exist_ok=True)
    tmp = SAVE_PATH + ".tmp"
    text = json.dumps(save, ensure_ascii=False)               # d'un bloc et sans mise en page : dix fois plus rapide, et la partie est écrite des centaines de fois par saison
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    for attempt in range(60):                 # Windows refuse le remplacement tant qu'un lecteur a le fichier ouvert : on réessaie
        try:
            os.replace(tmp, SAVE_PATH)
            return
        except PermissionError:
            time.sleep(0.02)
    with open(SAVE_PATH, "w", encoding="utf-8") as f:     # dernier recours : écriture directe
        f.write(text)


def salary_cap(year):
    return economy.salary_cap(year)


def teams_info():
    return pd.read_csv("Teams/team_info.csv", sep=";")


def team_index(team):
    return int(teams_info().index[teams_info()["Team"] == team][0])


def last_played_season():
    years = [int(d) for d in os.listdir("Games") if d.isdigit()
             and os.path.exists(f"Games/{d}/super_bowl_result.csv")]
    return max(years) if years else 2024


def refusal(e):
    """Refus prévu par le jeu : une ValueError levée exprès (« raise ValueError("Pick a team first") »), et non une erreur de calcul."""
    if type(e) is not ValueError or not e.args or not isinstance(e.args[0], str):
        return False
    frames = traceback.extract_tb(e.__traceback__)
    return bool(frames) and (frames[-1].line or "").startswith("raise ") and os.path.abspath(frames[-1].filename).startswith(PROJECT + os.sep)


def error_text(e):
    """Texte montré au joueur : la phrase seule pour une règle du jeu, avec le nom de l'erreur pour une vraie panne."""
    return str(e) if refusal(e) else f"{type(e).__name__}: {e}"


def run_job(name, fn):
    """Lance fn(progress) en arrière-plan ; une seule tâche à la fois."""
    with _lock:
        if JOB["running"]:
            raise RuntimeError("A task is already in progress: " + JOB["name"])
        JOB.update(running=True, name=name, message="Starting...", error=None, started=time.time())

    def progress(msg):
        JOB["message"] = msg

    def target():
        try:
            fn(progress)
        except Exception as e:  # noqa: BLE001 - on remonte l'erreur à l'interface
            if not refusal(e):
                traceback.print_exc()
            JOB["error"] = error_text(e)
        finally:
            JOB["running"] = False
            JOB["message"] = JOB["message"] if JOB["error"] else "Finished"

    threading.Thread(target=target, daemon=True).start()


FLAGS_PATH = "Rosters/roster_flags.csv"


def load_flags():
    """
    {player_id: 'IR' | 'PS'} pour tous les joueurs de la ligue. Un statut est lié à l'équipe où il a été posé : si le joueur a changé
    d'équipe (échange, coupe puis signature, waivers...) ou n'est plus sous contrat, le statut n'existe plus.
    """
    if not os.path.exists(FLAGS_PATH):
        return {}
    df = pd.read_csv(FLAGS_PATH)
    if not os.path.exists("Rosters/roster_table.csv"):
        return dict(zip(df["player_id"], df["flag"]))
    current = pd.read_csv("Rosters/roster_table.csv").drop_duplicates("player").set_index("player")["team"]
    out = {}
    for r in df.itertuples():
        team = current.get(r.player_id)
        if team is None or pd.isna(team):
            continue
        if hasattr(r, "team") and not pd.isna(r.team) and int(r.team) != int(team):
            continue
        out[r.player_id] = r.flag
    return out


def write_flags(flags):
    """Enregistre les statuts avec l'équipe actuelle de chaque joueur (voir load_flags)."""
    teams = {}
    if os.path.exists("Rosters/roster_table.csv"):
        teams = pd.read_csv("Rosters/roster_table.csv").drop_duplicates("player").set_index("player")["team"].to_dict()
    rows = [{"player_id": p, "flag": f, "team": int(teams[p])} for p, f in flags.items() if p in teams] if teams else            [{"player_id": p, "flag": f, "team": -1} for p, f in flags.items()]
    pd.DataFrame(rows, columns=["player_id", "flag", "team"]).to_csv(FLAGS_PATH, index=False)


def load_status():
    if os.path.exists(STATUS_PATH):
        return pd.read_csv(STATUS_PATH)
    return PS.empty_status()


def write_status(status):
    status.to_csv(STATUS_PATH, index=False)


def market(save, ratings=None):
    """
    Salaire de marché (annuel) de chaque joueur, calé sur la NFL avec inflation (Game/economy.py), ajusté par la forme
    récente (production) et l'état de santé quand ils sont connus.
    """
    ratings = pd.read_csv("Players/all_players_ratings.csv") if ratings is None else ratings
    status = load_status()
    production = injured = None
    if len(status):
        s = status.drop_duplicates("player_id").set_index("player_id")
        production, injured = s["production"], s["injured_weeks"]
    return economy.market_values(ratings, set(save.get("market_ref", [])), save["year"], production, injured)


DEAD_PREFIX = "DEAD_"            # lignes de masse salariale morte dans contracts.csv (retirées à la fin de la saison)


def payroll_by_team(roster_table, contracts):
    """Masse salariale par équipe (index de l'équipe) : salaires + masse salariale morte des joueurs coupés."""
    return contracts.groupby("Team")["Offer"].sum()


def purge_orphan_contracts():
    """
    Retire de contracts.csv les contrats sans joueur dans l'effectif (retraités, archivés, joueurs partis) : ils comptaient dans la masse
    salariale pour toujours. La masse salariale morte (lignes DEAD_...) est conservée. Retourne le nombre de lignes supprimées.
    """
    ct = pd.read_csv("Rosters/contracts.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    alive = set(zip(rt["team"], rt["player"]))
    dead = ct["Player"].astype(str).str.startswith(DEAD_PREFIX)
    keep = dead | pd.Series([(t, p) in alive for t, p in zip(ct["Team"], ct["Player"])], index=ct.index)
    if keep.all():
        return 0
    ct[keep].to_csv("Rosters/contracts.csv", index=False)
    return int((~keep).sum())


def release_contract(team_index, player_id, year, share=1.0):
    """
    Coupe un joueur : il quitte l'effectif et son contrat est remplacé par de la masse salariale morte (voir economy.dead_cap).
    Retourne le montant de masse salariale morte. `share` : part qui reste due (arbre de compétences du GM, Game/skill_tree.py).
    """
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    mine = (rt["team"] == team_index) & (rt["player"] == player_id)
    if not mine.any():
        raise ValueError("This player is not on the roster.")
    years = int(rt.loc[mine, "contract"].iloc[0])
    salary = float(ct.loc[(ct["Team"] == team_index) & (ct["Player"] == player_id), "Offer"].sum())
    from Game import guarantees
    try:
        age_row = pd.read_csv("Players/all_players_ratings.csv", usecols=["player_id", "age"])
        age_row = age_row[age_row["player_id"] == player_id]
        age = int(age_row["age"].iloc[0]) if len(age_row) else 27
    except OSError:
        age = 27
    dead = guarantees.dead_cap(salary, years, guarantees.pct_for(player_id, salary, age, year), year)
    dead = int(round(dead * share, -3))
    guarantees.drop(player_id)
    rt[~mine].to_csv("Rosters/roster_table.csv", index=False)
    ct = ct[~((ct["Team"] == team_index) & (ct["Player"] == player_id))]
    if dead:
        ct = _append_row(ct, [team_index, DEAD_PREFIX + str(player_id), dead])
    ct.to_csv("Rosters/contracts.csv", index=False)
    return dead


def _eval_for_team(team):
    ev = pd.read_csv("Teams/team_players_evaluation.csv")
    ev = ev[ev["Team"] == team]
    if "player_id" not in ev.columns:
        ratings = pd.read_csv("Players/all_players_ratings.csv")[["player_id", "name"]]
        ev = ev.merge(ratings, left_on="Player", right_on="name", how="left")
    return ev.drop_duplicates("player_id").set_index("player_id")


def _fmt(df):
    """DataFrame -> liste de dicts JSON-compatibles (NaN -> None, floats arrondis)."""
    out = df.replace({np.nan: None}).to_dict("records")
    return out


MAX_CARRY_RATIO = 0.10            # le report de plafond non utilisé ne dépasse pas 10 % du plafond (votre équipe)
AI_CARRY_RATIO = 0.05             # ...et 5 % pour les équipes IA (elles dépensent peu : sans cela elles accumuleraient des marges énormes)


def carry_over(cap, payroll_by_index, previous_carry_names, names, user_team=None):
    """
    Report de fin de saison : le plafond non utilisé (plafond de l'équipe - masse salariale) s'ajoute au plafond de la
    saison suivante, dans la limite de MAX_CARRY_RATIO. `cap` = plafond de base de la saison qui se termine ;
    `previous_carry_names` : report déjà détenu cette saison {équipe: $}. Retourne {équipe: $} pour la saison suivante.
    """
    out = {}
    for i, team in enumerate(names):
        unused = cap + float(previous_carry_names.get(team, 0.0)) - float(payroll_by_index.get(i, 0.0))
        ratio = MAX_CARRY_RATIO if team == user_team else AI_CARRY_RATIO
        out[team] = float(round(min(max(0.0, unused), ratio * cap), -3))
    return out


def team_caps(save):
    """{équipe: plafond de la saison} = plafond de base + report des économies de la saison précédente."""
    carry = save.get("cap_carry") or {}
    return {t: float(save["cap"]) + float(carry.get(t, 0.0)) for t in teams_info()["Team"].tolist()}


def team_cap(save, team):
    """Plafond d'une équipe (nom ou index)."""
    caps = team_caps(save)
    if not isinstance(team, str):
        team = teams_info()["Team"].tolist()[int(team)]
    return caps[team]


def _team_colors(name):
    """Couleurs de l'équipe pour l'interface (utils/team_colors.csv) ; None si absentes."""
    from FootballEngine import roster
    return roster.team_colors().get(name)


def _last_records():
    """Bilan de la dernière saison jouée par équipe (écran de choix d'équipe) ; {} si absent."""
    try:
        season = last_played_season()
        st = pd.read_csv(f"Games/{season}/season_standings.csv")
    except (OSError, ValueError):
        return {}
    out = {}
    for r in st.itertuples():
        rec = f"{int(r.Wins)}-{int(r.Losses)}" + (f"-{int(r.Ties)}" if int(getattr(r, "Ties", 0) or 0) else "")
        out[str(r.Team)] = rec
    return {"season": season, "records": out}


def overview(save):
    teams = teams_info()
    if save["phase"] == "setup":
        return {"teams": _fmt(teams), "last_records": _last_records()}
    ti = save["team_index"]
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    pay = payroll_by_team(rt, ct)
    cap = team_cap(save, ti)
    mine = rt[rt["team"] == ti]
    expiring = mine[mine["contract"] <= 1]
    # masse salariale "engagée" pendant les re-signatures : sans les contrats qui expirent
    committed = ct[(ct["Team"] == ti) & ~ct["Player"].isin(expiring["player"])]["Offer"].sum() \
        if save["phase"] == "resign" else pay.get(ti, 0)
    return {
        "team": save["team"], "year": save["year"], "phase": save["phase"], "mode": save.get("mode") or "gm_coach", "unemployed": bool(save.get("unemployed")), "user_gm": save.get("user_gm"), "cap": cap, "cap_base": float(save["cap"]), "cap_carry": float(cap - save["cap"]),
        "payroll": float(pay.get(ti, 0)), "committed": float(committed),
        "cap_space": float(cap - committed), "roster_size": int(len(mine)),
        "expiring": int(len(expiring)), "trade_window": trade_windows.window(save["phase"], int(save.get("week", 0))),
        "colors": _team_colors(save["team"]), **__import__("Game.versions", fromlist=["overview"]).overview(save),
        "camps_stage": save["phase"] == "preseason" and not ((save.get("preseason") or {}).get("year") == save.get("year") and int((save.get("preseason") or {}).get("step", 0)) >= 1),
    }


def _append_row(df, values):
    """Ajoute une ligne en fin de DataFrame. (`df.loc[len(df)] = ...` écrase une ligne existante quand l'index n'est
    plus contigu, par exemple après un filtre : c'est ce qui effaçait des joueurs à chaque re-signature.)"""
    return pd.concat([df, pd.DataFrame([values], columns=df.columns)], ignore_index=True)


def _commit(ti, player_id, salary, years, guarantee=None):
    """Inscrit un contrat : roster_table (+1 an car les contrats sont décrémentés au changement d'année) et salaire. `guarantee` : part garantie (Game/guarantees.py) ; sans valeur, un taux par défaut s'applique."""
    from Game import guarantees
    if guarantee is None:
        guarantees.drop(player_id)
    else:
        guarantees.set_many({player_id: guarantee})
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    rt = rt[rt["player"] != player_id]
    ct = ct[ct["Player"] != player_id]
    rt = _append_row(rt, [ti, player_id, years])
    ct = _append_row(ct, [ti, player_id, int(salary)])
    rt.to_csv("Rosters/roster_table.csv", index=False)
    ct.to_csv("Rosters/contracts.csv", index=False)


def rookie_salary(selection, year=2025):
    """Barème de rookies de la NFL (pick n°1 ~12 M$/an en 2025), inflaté."""
    return economy.rookie_salary(selection, year)
