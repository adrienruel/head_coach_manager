"""
Draft Prospects : la classe de la prochaine draft vue par VOS scouts, avec une liste de suivi.

Le scouting avance par PALIERS de connaissance, propres à chaque prospect :
  1  note globale (une lettre A+ à D, très imprécise)
  2  + potentiel global (une lettre)
  3  première estimation de toutes les notes et du potentiel (chiffres, encore flous)
  4  affinage (même chose, bien plus précise)
  5  attributs cachés : drive, learning, durabilité, régularité, clutch et caractère (tag troublemaker)
Le palier vient d'un score de connaissance K = séances sur le joueur + 0,4 x séances sur son poste + notoriété (les 10 premiers de la classe : 1,0,
les suivants jusqu'au 32e : 0,5). Paliers 2 / 3 / 4 / 5 à K >= 1 / 2 / 3,5 / 5. Un prospect jamais scouté est donc au palier 1 (les meilleurs au 2).
Un dossier universitaire (blessures, incidents) est visible à tous les paliers, mais il est incomplet : une blessure peut être de la pure malchance,
un Major peut avoir un dossier vierge (voir Game/conduct.py).
"""
import zlib

import numpy as np
import pandas as pd

from Draft import college_season, user_scouting
from Game import conduct
from Game.core import POSITIONS, write_save

LETTER_ERROR_SD = 6.0            # erreur (points) sur la lettre d'un prospect aux paliers 1-2 ; réduite par la notoriété
NUMBER_ERROR_SD = {3: 4.0, 4: 1.8, 5: 0.0}      # erreur supplémentaire sur les notes affichées par palier (palier 5 : l'estimation de votre tableau)
ATTRIBUTE_NOISE = {3: 2.0, 4: 1.0, 5: 0.7}      # multiplicateur de l'erreur des attributs de la fiche par palier
TIER_THRESHOLDS = (1.0, 2.0, 3.5, 5.0)           # score de connaissance minimal des paliers 2, 3, 4, 5
POSITION_WEIGHT = 0.4
PUBLIC_SCORE = {2: 1.0, 1: 0.5}
HIDDEN_ATTRIBUTES = ("learning", "durability", "drive")
TIER_NAMES = {1: "Overall Grade", 2: "Overall Potential", 3: "Initial estimate", 4: "Refined estimate", 5: "Hidden Attributes"}
# (part haute de la classe, lettre) : le meilleur 3 % = A+, etc.
LETTERS = [(0.03, "A+"), (0.08, "A"), (0.15, "A-"), (0.25, "B+"), (0.38, "B"), (0.52, "B-"), (0.65, "C+"), (0.78, "C"), (0.90, "C-"), (1.01, "D")]


def letter_for(share):
    """Lettre selon la part de la classe qui fait mieux (0 = le meilleur)."""
    return next(letter for limit, letter in LETTERS if share < limit)


def knowledge_score(position, pid, pos_reps, ply_reps):
    return (ply_reps.get(str(pid), 0) + POSITION_WEIGHT * pos_reps.get(position, 0) + PUBLIC_SCORE.get(ply_reps.get("pub:" + str(pid), 0), 0.0))


def tier_of(score):
    return 1 + sum(1 for t in TIER_THRESHOLDS if score >= t)


SEASON_TIER_CAP = ((9, 3), (99, 4))      # pendant la saison régulière : palier max 3 avant la semaine 9, 4 ensuite ; le palier 5 (attributs cachés) attend l'intersaison (interviews)


def season_cap(save):
    """Palier maximal atteignable en ce moment : la saison universitaire est en cours, les séances de scouting ne disent pas tout (jamais le caractère)."""
    if save.get("phase") != "season":
        return 5
    week = int(save.get("week", 0))
    return next(cap for limit, cap in SEASON_TIER_CAP if week < limit)


def _z(team, year, pid, label):
    return float(np.random.default_rng(zlib.crc32(f"{label}-{team}-{year}-{pid}".encode())).normal())


def _board(save):
    import os
    if not os.path.exists("Draft/draftboards.csv"):
        return None
    b = pd.read_csv("Draft/draftboards.csv", index_col=0)
    return b[b["Team"] == save["team"]].drop_duplicates("player_id").set_index("player_id")


def _letters(values):
    """{pid: lettre} sur la répartition des valeurs perçues (A+ = 3 % de la classe)."""
    ordered = np.sort(np.array(list(values.values())))
    return {pid: letter_for(max(0.0, 1.0 - float(np.searchsorted(ordered, v)) / len(ordered))) for pid, v in values.items()}


def _assess(save, board):
    """Pour chaque prospect de votre tableau : palier, valeur de tri, lettres et notes affichées."""
    pos_reps, ply_reps = user_scouting.reps_for(save["team"])
    team, year = save["team"], college_season.class_info()["draft_year"]
    tiers, g_val, p_val = {}, {}, {}
    cap = season_cap(save)
    for pid, r in board.iterrows():
        score = knowledge_score(r["Position"], pid, pos_reps, ply_reps)
        tiers[pid] = min(cap, tier_of(score))
        pub = user_scouting.PUBLIC_FACTOR.get(ply_reps.get("pub:" + str(pid), 0), 1.0)
        sd = LETTER_ERROR_SD * pub * (0.8 if tiers[pid] >= 2 else 1.0)
        g_val[pid] = float(r["Grade"]) + _z(team, year, pid, "g") * sd
        p_val[pid] = float(r["Potential Grade"]) + _z(team, year, pid, "p") * sd
    g_let, p_let = _letters(g_val), _letters(p_val)
    out = {}
    for pid, r in board.iterrows():
        t = tiers[pid]
        sd = NUMBER_ERROR_SD.get(t, 0.0)
        shown = None
        if t >= 3:
            shown = {"grade": round(float(r["Grade"]) + _z(team, year, pid, "ng") * sd, 1), "potential": round(float(r["Potential Grade"]) + _z(team, year, pid, "np") * sd, 1),
                     "final": round(float(r["Final Grade"]) + _z(team, year, pid, "nf") * sd * 0.7, 1)}
        out[pid] = {"score": float(knowledge_score(r["Position"], pid, pos_reps, ply_reps)), "tier": t, "known": t >= 3, "sort": shown["final"] if shown else g_val[pid] * 0.5 + p_val[pid] * 0.5 if t >= 2 else g_val[pid],
                    "letter": g_let[pid], "pot_letter": p_let[pid] if t >= 2 else None, "shown": shown,
                    "reps": int(ply_reps.get(str(pid), 0)), "pos_reps": int(pos_reps.get(r["Position"], 0)),
                    "precision": round(1.0 / user_scouting.factor_of(r["Position"], pid, pos_reps, ply_reps), 2)}
    return out


def attr_noise_multiplier(save, player_id):
    """Multiplicateur de l'erreur des attributs de la fiche d'un prospect selon son palier (palier < 3 : pas d'attributs)."""
    board = _board(save)
    if board is None or player_id not in board.index:
        return 1.0
    return ATTRIBUTE_NOISE.get(_assess(save, board)[player_id]["tier"], 1.0)


def _college(pid, p, year, until_week):
    dur = p.get("durability", 70)
    return conduct.college_record(pid, year, 70.0 if pd.isna(dur) else float(dur), until_week)


def _class_week():
    info = college_season.class_info()
    return min(int(info["week"]), conduct.COLLEGE_WEEKS) if info else 0


def view(save, position=None, query=None, watch_only=False):
    if not save.get("team"):
        return {"available": False, "reason": "No team."}
    info = college_season.class_info()
    board = _board(save)
    if info is None or board is None or board.empty:
        return {"available": False, "reason": "The prospect class is created at the start of the season: return to that time."}
    pros = pd.read_csv(college_season.PROSPECTS_PATH, usecols=lambda c: c in ("player_id", "name", "position", "college", "production", "age", "type", "durability"))\
        .drop_duplicates("player_id").set_index("player_id")
    watch = set(save.get("prospect_watch", []))
    from Game import predraft_info
    pre = predraft_info.table(save)
    assessed = _assess(save, board)
    from Draft import legends
    stories = legends.public_class(assessed)
    from Game import hype, memories, personas
    followed = memories.safe(hype.public_tag, assessed) or {}                # suivis par la presse
    nicks = personas.nicknames_of(assessed) if personas.enabled(save) else {}
    rows = []
    for pid, k in assessed.items():
        if pid not in pros.index:
            continue
        p = pros.loc[pid]
        rec = _college(pid, p, info["draft_year"], _class_week())
        rows.append({"player_id": pid, "name": p["name"], "position": p["position"], "college": p.get("college"), "age": int(p["age"]),
                     "production": None if pd.isna(p.get("production")) else round(float(p["production"]), 0), "type": p.get("type"),
                     "watch": pid in watch, "story": stories.get(str(pid)), "press": followed.get(str(pid)), "nick": nicks.get(str(pid)), "tier": k["tier"], "known": k["known"], "letter": k["letter"], "pot_letter": k["pot_letter"],
                     "reps": k["reps"], "pos_reps": k["pos_reps"], "precision": k["precision"], "sort": k["sort"],
                     "grade": k["shown"]["grade"] if k["shown"] else None, "potential": k["shown"]["potential"] if k["shown"] else None,
                     "final": k["shown"]["final"] if k["shown"] else None,
                     "injuries": len(rec["injuries"]), "games_missed": sum(i["weeks"] for i in rec["injuries"]),
                     "injury_tag": max([i["severity"] for i in rec["injuries"]] or [0]), "incidents": len(rec["incidents"]),
                     "incident_tag": max([i["severity"] for i in rec["incidents"]] or [0]),
                     "forty": (pre.get(pid) or {}).get("forty"), "medical": (pre.get(pid) or {}).get("medical"),
                     "interviewed": (pre.get(pid) or {}).get("interviewed", False)})
    rows.sort(key=lambda r: -r["sort"])
    for i, r in enumerate(rows, 1):                          # rang tel que vous le percevez (pas le vrai rang pour les prospects peu connus)
        r["rank"] = i
        del r["sort"]
    total = len(rows)
    by_tier = {t: sum(1 for r in rows if r["tier"] == t) for t in range(1, 6)}
    if watch_only:
        rows = [r for r in rows if r["watch"]]
    if position in POSITIONS:
        rows = [r for r in rows if r["position"] == position]
    if query:
        q = str(query).lower()
        rows = [r for r in rows if q in str(r["name"]).lower() or q in str(r["college"]).lower()]
    return {"available": True, "draft_year": info["draft_year"], "total": total, "by_tier": by_tier, "watched": len(watch), "positions": list(POSITIONS),
            "tier_names": TIER_NAMES, "prospects": rows}


def watch(save, player_id, on):
    ids = [p for p in save.get("prospect_watch", []) if p != player_id]
    if on:
        ids.append(player_id)
    save["prospect_watch"] = ids
    write_save(save)
    return {"ok": True, "watched": len(ids)}


def mask_board(save, board):
    """Tableau de draft (DataFrame du tableau de votre équipe) : sous le palier 3, lettres à la place des notes ; au-delà, notes estimées."""
    full = _board(save)
    if full is None or board.empty:
        return board.assign(letter=None, pot_letter=None, tier=5, known=True)
    assess = _assess(save, full)
    board = board.copy()
    get = lambda p, key, default=None: assess.get(p, {}).get(key, default)  # noqa: E731
    board["tier"] = board["player_id"].map(lambda p: get(p, "tier", 5))
    board["known"] = board["tier"] >= 3
    board["letter"] = board["player_id"].map(lambda p: get(p, "letter"))
    board["pot_letter"] = board["player_id"].map(lambda p: get(p, "pot_letter"))
    for col, key in (("Grade", "grade"), ("Potential Grade", "potential"), ("Final Grade", "final")):
        board[col] = [((assess[p]["shown"] or {}).get(key) if p in assess else v) for p, v in zip(board["player_id"], board[col])]
    board["_sort"] = board["player_id"].map(lambda p: get(p, "sort", 0.0))
    return board.sort_values("_sort", ascending=False).drop(columns="_sort")      # l'ordre est celui de VOTRE estimation, pas celui des vraies notes


def mask_detail(save, player_id, detail, durability=None, prospect_row=None):
    """Fiche d'un prospect : ce qu'on en voit dépend du palier ; le dossier universitaire est toujours visible."""
    board = _board(save)
    if board is None or player_id not in board.index:
        return detail
    k = _assess(save, board)[player_id]
    t, year = k["tier"], college_season.class_info()["draft_year"]
    dur = durability if durability is not None else 70
    detail["scouting"] = {"tier": t, "tier_name": TIER_NAMES[t], "tiers": TIER_NAMES, "known": k["known"], "letter": k["letter"], "pot_letter": k["pot_letter"],
                          "reps": k["reps"], "pos_reps": k["pos_reps"]}
    detail["college"] = conduct.college_record(player_id, year, dur, _class_week())
    from Game import predraft_info
    detail["predraft"] = predraft_info.view(save, player_id)
    if t < 3:
        detail["attributes"], detail["key"], detail["eval"] = [], [], None
    else:
        detail["eval"] = dict(k["shown"])
        hidden_names = HIDDEN_ATTRIBUTES if t < 5 else ()
        detail["attributes"] = [a for a in detail["attributes"] if a["attribute"] not in hidden_names]
        detail["key"] = [a for a in detail["key"] if a["attribute"] not in hidden_names]
    if t >= 5:
        from FootballEngine import knowledge
        cons, clutch = knowledge.hidden_traits(player_id)
        team = save["team"]
        read = lambda v, label, sd: v + _z(team, year, player_id, label) * sd  # noqa: E731
        bucket = lambda v, lo, hi: "High" if v >= hi else ("Weak" if v < lo else "Average")  # noqa: E731
        lvl = conduct.read_level(player_id, team, year)
        drive = detail["info"].get("drive_estimate")
        detail["hidden"] = {"drive": bucket(float(drive), 58, 76).replace("High", "High").replace("Average", "Correct") if drive is not None else None, "consistency": bucket(read(cons, "cons", 7), 58, 76), "clutch": bucket(read(clutch, "clutch", 8), 42, 60),
                            "character": conduct.level_info(lvl), "reliability": "Reading the reliable character in about 8 out of 10 cases."}
        if conduct.known_character(player_id) is None:
            conduct.reveal(player_id, lvl, "scouting", year)     # vous le savez désormais (lecture conservée après la draft)
    else:
        detail["info"]["drive_estimate"] = None
    return detail


def record_reveals(save):
    """Après une assignation : les prospects arrivés au palier 5 livrent leur lecture de caractère (conservée jusque dans la NFL)."""
    board = _board(save)
    if board is None or board.empty:
        return
    year = college_season.class_info()["draft_year"]
    known = conduct.load_known()
    have = set(known["player_id"]) if len(known) else set()
    for pid, k in _assess(save, board).items():
        if k["tier"] >= 5 and pid not in have:
            conduct.reveal(pid, conduct.read_level(pid, save["team"], year), "scouting", year)
