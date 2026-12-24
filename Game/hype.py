"""
Les prospects que la presse suit (Specs/spec_personnages_vivants.md, section 9) : huit par draft, du début de leur dernière saison universitaire au verdict.

  * Choix : sur ce que tout le monde voit (rang au consensus, statistiques, mesures, histoire du personnage). Jamais la vraie note.
  * Hype (0-100) : elle suit le consensus, s'emballe pour une histoire ou une grosse saison, et porte sa part d'erreur. Rien ne la corrige quand elle se trompe.
  * Mémoire : ce que la presse a promis est gardé, puis comparé à ce qu'il est devenu après 1 et 3 saisons.
  * Effets, légers et seulement pour votre équipe : drafter un prospect très attendu fait monter la popularité et un peu l'attente du propriétaire ; un raté la fait redescendre.
  * Sans presse (actualités coupées), rien de tout cela n'existe.

Fichier (repris dans les presets) : Players/press_prospects.csv. Les articles sont dans Game/news_prospects.py.
"""
import os

import numpy as np
import pandas as pd

from Game import hall_of_fame as HOF, memories
from Game.special_skills import _u

PATH = "Players/press_prospects.csv"
COLS = ["draft_year", "player_id", "name", "position", "college", "rank", "hype", "peak", "claim", "profiled", "pick", "round", "team", "verdict1", "verdict3"]
BOARD, STORIES = 8, 4                                   # prospects suivis, dont au plus tant de personnages emblématiques
CLAIMS = {"QB": ["the first name on a franchise's wall for ten years", "a starter from his first Sunday"], "RB": ["a back who will make defenses change their plans", "three downs, every week, from day one"],
          "WR": ["a receiver corners will ask not to face", "a hundred catches a year"], "TE": ["a matchup nobody has an answer for", "the safety blanket every quarterback wants"],
          "OL": ["ten years without having to think about that spot", "the cornerstone of a line"], "DL": ["double-digit sacks before long", "a player offenses will need two men to block"],
          "LB": ["the voice of a defense for a decade", "a hundred tackles a year"], "CB": ["a corner who will close half of the field", "a player quarterbacks will stop throwing at"],
          "S": ["the last line everybody can trust", "a playmaker in the middle of the field"], "K": ["automatic from fifty yards"], "P": ["a punter who changes field position"]}
HOT = 72.0                                              # hype à partir de laquelle il change l'humeur d'une ville
POPULARITY, EXPECTED = 2.0, 0.35                        # au plus : popularité à la draft, victoires en plus attendues par le propriétaire
LET_DOWN, STEAL = -1.0, 1.0                             # verdict d'un joueur très attendu / d'un choix que la presse avait descendu
LEVELS = ("star", "solid", "waiting", "miss")


def enabled(save):
    from Game import news
    return bool(save.get("team")) and news.mode(save) != "off"


def load(draft_year=None):
    d = pd.read_csv(PATH, dtype={"player_id": str, "team": object, "verdict1": object, "verdict3": object, "claim": object}) if os.path.exists(PATH) else pd.DataFrame(columns=COLS)
    return d[d["draft_year"] == int(draft_year)] if draft_year is not None and len(d) else d


def _store(rows, draft_year):
    d = load()
    d = d[d["draft_year"] != int(draft_year)] if len(d) else d
    new = pd.DataFrame(rows, columns=COLS)
    (new if d.empty else pd.concat([d, new], ignore_index=True)).to_csv(PATH, index=False)


def _class():
    """(année de draft, semaine, prospects, rangs au consensus) ou None."""
    from Draft import college_season
    from Game import news_series as NS
    info = college_season.class_info()
    if info is None or not os.path.exists(college_season.PROSPECTS_PATH):
        return None
    pros, ranks = NS._espn()
    return int(info["draft_year"]), int(info["week"]), pros, ranks


# ---------------------------------------------------------------- hype
def level(rank, production, story, wobble):
    """Hype d'un prospect : son rang d'abord, puis ses statistiques, son histoire et l'emballement du moment (`wobble`, de 0 à 1)."""
    v = 92.0 - 9.5 * np.log2(max(1.0, float(rank)))
    v += 0.12 * (float(production) - 55.0) if production == production and production is not None else 0.0
    return float(np.clip(v + 7.0 * bool(story) + 16.0 * (float(wobble) - 0.5), 5.0, 99.0))


def board(save):
    """Au début de la saison : les huit prospects de l'année. Ne change plus ensuite, même si l'un d'eux s'effondre."""
    got = _class()
    if not enabled(save) or got is None:
        return []
    year, _, pros, ranks = got
    if len(load(year)):
        return load(year).to_dict("records")
    from Draft import legends
    told = legends.public_class(ranks.index)
    h = {p: level(ranks[p], pros.loc[p].get("production"), p in told, _u("hype", year, p)) for p in ranks.sort_values().index[:60]}
    for p in told:
        h.setdefault(p, level(ranks.get(p, 200), pros.loc[p].get("production"), True, _u("hype", year, p)))
    stories = sorted((p for p in told if p in h), key=lambda p: -h[p])[:STORIES]
    rest = sorted((p for p in h if p not in stories and p not in told), key=lambda p: -h[p])[:BOARD - len(stories)]
    rows, said = [], {}
    for p in sorted(stories + rest, key=lambda p: -h[p]):
        r = pros.loc[p]
        lines = CLAIMS.get(r["position"], ["a starter for a long time"])
        first = said.setdefault(r["position"], int(_u("claim", year, r["position"]) * len(lines)))              # deux joueurs du même poste : pas la même promesse
        said[r["position"]] += 1
        rows.append([year, p, r["name"], r["position"], r.get("college"), int(ranks[p]), round(h[p], 1), round(h[p], 1), lines[first % len(lines)], 0, None, None, None, None, None])
    _store(rows, year)
    return load(year).to_dict("records")


def refresh(save):
    """Au fil de la saison universitaire : la hype suit le consensus, avec une nouvelle part d'emballement toutes les 4 semaines."""
    got = _class()
    if not enabled(save) or got is None:
        return []
    year, week, pros, ranks = got
    d = load(year)
    if d.empty:
        return board(save)
    from Draft import legends
    told = legends.public_class(ranks.index)
    rows = d.to_dict("records")
    for r in rows:
        p = r["player_id"]
        if p in ranks.index:
            new = level(ranks[p], pros.loc[p].get("production"), p in told, 0.5 * _u("hype", year, p) + 0.5 * _u("hype", year, p, week // 4))
            r["hype"] = round(0.5 * float(r["hype"]) + 0.5 * new, 1)
            r["peak"], r["rank"] = max(float(r["peak"]), r["hype"]), int(ranks[p])
    _store([[r[c] for c in COLS] for r in rows], year)
    return rows


SPRINT = 5.0                                            # au plus : points de hype gagnés ou perdus au 40 yards du Combine


def sprint(save):
    """
    Après le Combine : chacun est comparé à la moyenne de son poste sur 40 yards, et la hype suit un peu.
    Retourne [(ligne, chrono, écart au poste en secondes, positif s'il est plus rapide)].
    """
    from Game import predraft_info
    got, rows = _class(), refresh(save)
    if got is None or not rows:
        return []
    year, _, pros, ranks = got
    out, norm = [], {}
    for r in rows:
        if r["player_id"] not in pros.index:
            continue
        pos = r["position"]
        if pos not in norm:
            same = [p for p in ranks.sort_values().index[:330] if pros.loc[p, "position"] == pos]
            norm[pos] = float(np.mean([predraft_info.measurables({**pros.loc[p].to_dict(), "player_id": p})["forty"] for p in same])) if same else None
        t = float(predraft_info.measurables({**pros.loc[r["player_id"]].to_dict(), "player_id": r["player_id"]})["forty"])
        gap = (norm[pos] or t) - t
        r["hype"] = round(float(np.clip(float(r["hype"]) + np.clip(gap * 40, -SPRINT, SPRINT), 5, 99)), 1)
        r["peak"] = max(float(r["peak"]), r["hype"])
        out.append((r, t, gap))
    _store([[r[c] for c in COLS] for r in rows], year)
    return out


def next_profile(save):
    """Le prochain à avoir son portrait : le plus attendu de ceux qui ne l'ont pas encore eu."""
    d = refresh(save)
    left = [r for r in d if not int(r["profiled"] or 0)]
    if not left:
        return None
    r = max(left, key=lambda r: r["hype"])
    _mark(r["draft_year"], r["player_id"], profiled=1)
    return r


def _mark(draft_year, pid, **values):
    d = load()
    hit = (d["draft_year"] == int(draft_year)) & (d["player_id"] == str(pid))
    for k, v in values.items():
        d[k] = d[k].astype(object)
        d.loc[hit, k] = v
    d.to_csv(PATH, index=False)


def duel(save):
    """Deux prospects suivis que tout oppose : des rivaux déclarés, sinon les deux plus attendus du même poste, sinon les deux premiers."""
    d = refresh(save)
    if len(d) < 2:
        return None
    from Draft import legends
    by = {r["player_id"]: r for r in d}
    for p in by:
        link = (legends.public(p) or {}).get("link")
        if link and link["kind"] == "Rival" and str(link["player_id"]) in by:
            return by[p], by[str(link["player_id"])], "rivals"
    pairs = [(a["hype"] + b["hype"], a, b) for i, a in enumerate(d) for b in d[i + 1:] if a["position"] == b["position"]]
    if pairs:
        _, a, b = max(pairs, key=lambda x: x[0])
        return (a, b, "position") if a["hype"] >= b["hype"] else (b, a, "position")
    a, b = sorted(d, key=lambda r: -r["hype"])[:2]
    return a, b, "top"


def public_tag(player_ids):
    """{joueur: hype} des prospects suivis de la classe à venir, pour la page des prospects."""
    d = load()
    if d.empty:
        return {}
    d = d[(d["draft_year"] == d["draft_year"].max()) & d["pick"].isna() & d["player_id"].isin(set(map(str, player_ids)))]
    return dict(zip(d["player_id"], d["hype"].astype(float)))


# ---------------------------------------------------------------- draft
def on_draft(save, picks):
    """Draft terminée : où chacun est tombé. `picks` : [{player_id, pick, round, team}]. Votre ville s'enflamme pour un prospect très attendu."""
    d = load(int(save["year"]))
    if d.empty or not enabled(save):
        return []
    where = {str(p["player_id"]): p for p in picks}
    for r in d.to_dict("records"):
        p = where.get(r["player_id"])
        if p:
            _mark(save["year"], r["player_id"], pick=int(p["pick"]), round=int(p["round"]), team=p["team"])
    d = load(int(save["year"]))
    mine = d[(d["team"] == save["team"]) & (d["hype"] >= HOT)]
    if len(mine):
        top = float(mine["hype"].max())
        _popularity(save, POPULARITY * (top - HOT + 8) / (100 - HOT + 8))
    return d.to_dict("records")


def _popularity(save, by):
    fin = save.setdefault("finance", {})
    fin["popularity"] = float(np.clip(float(fin.get("popularity", 50.0)) + by, 0.0, 100.0))


def expected_bonus(save):
    """Victoires en plus qu'attend le propriétaire l'année où votre équipe a drafté un prospect très attendu."""
    if not enabled(save):
        return 0.0
    d = load(int(save["year"]))
    d = d[(d["team"] == save["team"]) & (d["hype"] >= HOT)] if len(d) else d
    return round(EXPECTED * min(1.0, float(d["hype"].max() - HOT + 8) / (100 - HOT + 8)), 2) if len(d) else 0.0


# ---------------------------------------------------------------- verdict
def _rank_at(grades, pid, year, position):
    g = grades[(grades["player_id"] == pid) & (grades["year"] == year)]
    return (int(g["rank"].iloc[0]), bool(g["starter"].iloc[0]) if "starter" in g.columns else False) if len(g) else (None, False)


SOLID = {"QB": 18, "RB": 20, "WR": 40, "TE": 20, "OL": 90, "DL": 70, "LB": 50, "CB": 45, "S": 36, "K": 14, "P": 14}


def judge(rank, starter, position, seasons):
    """Ce qu'il est devenu, vu du public : rang de fin de saison à son poste (celui des All-Pros) et place de titulaire."""
    if rank is None:
        return "miss" if seasons >= 3 else "waiting"
    if rank <= HOF.PRO_BOWL_SLOTS.get(position, 2) * 2:
        return "star"
    if rank <= SOLID.get(position, 40):
        return "solid"
    return "waiting" if seasons < 3 or starter else "miss"


def verdicts(save):
    """Fin de saison : les classes d'il y a 1 et 3 saisons. Retourne [(saisons, lignes jugées)] et garde le verdict."""
    if not enabled(save):
        return []
    year, grades, out = int(save["year"]), HOF._history(), []
    if grades.empty:
        return out
    for seasons, col in ((1, "verdict1"), (3, "verdict3")):
        rows = []
        d = load(year - seasons + 1)
        for r in d.to_dict("records") if len(d) else []:
            if pd.isna(r["pick"]) or isinstance(r[col], str):
                continue
            rank, starter = _rank_at(grades, r["player_id"], year, r["position"])
            v = judge(rank, starter, r["position"], seasons)
            _mark(r["draft_year"], r["player_id"], **{col: v})
            rows.append({**r, "verdict": v, "rank_now": rank})
            if r["team"] == save["team"]:
                _popularity(save, LET_DOWN if v == "miss" and r["peak"] >= HOT else STEAL if v == "star" and r["round"] >= 3 else 0.0)
        if rows:
            out.append((seasons, sorted(rows, key=lambda r: -float(r["peak"]))))
    return out


def past(player_id):
    """Ce que la presse avait écrit de lui avant sa draft : {claim, hype, year, pick, verdict} ou None (fiche du joueur)."""
    d = load()
    d = d[d["player_id"] == str(player_id)] if len(d) else d
    if d.empty:
        return None
    r = d.iloc[-1]
    v = r["verdict3"] if isinstance(r["verdict3"], str) else r["verdict1"] if isinstance(r["verdict1"], str) else None
    return {"claim": r["claim"], "hype": float(r["hype"]), "year": int(r["draft_year"]), "pick": None if pd.isna(r["pick"]) else int(r["pick"]), "verdict": v, "name": memories.nice(r["name"])}
