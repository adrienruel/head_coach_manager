"""
Informations débloquées par le calendrier pré-draft (Game/predraft.py), cohérentes avec chaque événement :
  Senior / Shrine Bowl  lecture TECHNIQUE (qualités propres au poste) à vue d'œil : seulement des appréciations (Élite / Très bon / Bon...) bruitées
  Combine               tests PHYSIQUES chiffrés, publics (40 yards, développé couché, détente, 3 cônes) + bilan médical (durabilité, flou)
  Interviews            attributs CACHÉS en gros (drive, apprentissage, régularité, sang-froid, caractère) : une bonne idée, pas la valeur exacte
  Pro Days              mesures des prospects absents du Combine + lecture technique un peu moins floue
  Workouts individuels  séance privée sur le poste : lecture technique précise
Rien ne révèle la valeur exacte : on lit un attribut à travers un bruit propre à votre équipe (stable d'une lecture à l'autre).
"""
import zlib

import numpy as np
import pandas as pd

TECH = {"QB": ["accuracy", "arm_talent", "awareness", "vision"], "RB": ["carrying", "vision", "trucking", "agility"],
        "WR": ["catching", "route running", "agility", "speed"], "TE": ["catching", "route running", "run_block_strength", "pass_block_footwork"],
        "OL": ["pass_block_footwork", "pass_block_strenght", "run_block_footwork", "run_block_strength"],
        "DL": ["pass_rush_technique", "pass_rush_strength", "block_shedding", "tackle"], "LB": ["tackle", "block_shedding", "zone_coverage", "awareness"],
        "CB": ["man_coverage", "zone_coverage", "tackle", "speed"], "S": ["zone_coverage", "man_coverage", "tackle", "awareness"],
        "K": ["kick_accuracy", "kick_power"], "P": ["kick_accuracy", "kick_power"]}
STRENGTH_COLS = ["strength", "run_block_strength", "pass_block_strenght", "pass_rush_strength", "trucking"]
READ_SD = {"bowl": 7.0, "pro_day": 6.0, "workout": 3.5, "interview": 8.0, "medical": 9.0}
GRADES = [(85, "Elite"), (75, "Very good"), (65, "Good"), (55, "Medium"), (0, "Limited")]


def _scale(top, mid, low):
    """L'échelle à sept mots (Game/levels.py) en paliers [(seuil, mot)], du plus haut au plus bas."""
    from Game import levels
    return list(zip((*reversed(levels.edges(top, mid, low)), 0), reversed(levels.NAMES)))


BUCKETS = _scale(84, 67, 50)
CLUTCH_BUCKETS = _scale(68, 52, 36)
WEIGHT = {"QB": 220, "RB": 215, "WR": 200, "TE": 250, "OL": 315, "DL": 285, "LB": 240, "CB": 192, "S": 205, "K": 195, "P": 200}


def _z(*parts):
    return float(np.random.default_rng(zlib.crc32("-".join(map(str, parts)).encode())).normal())


def _num(row, col, default=None):
    v = row.get(col)
    return default if v is None or pd.isna(v) else float(v)


def _label(value, scale):
    return next((name for lo, name in scale if value >= lo), scale[-1][1])      # sous le dernier seuil (bruit négatif) : le palier le plus bas


def measurables(row):
    """Résultats des tests physiques : publics (même bruit du jour pour tous), dérivés des attributs."""
    pid = row["player_id"]
    speed = _num(row, "speed", 60.0)
    agility = _num(row, "agility", 60.0)
    pw = [v for v in (_num(row, c) for c in STRENGTH_COLS) if v is not None] or [60.0]
    strength = float(np.mean(pw))
    size = _num(row, "size", 60.0)
    bench = max(0, int(round(4 + strength * 0.30 + 1.8 * _z("bench", pid))))
    vertical = 24.5 + (0.6 * agility + 0.4 * speed) * 0.17 + 0.9 * _z("vert", pid)
    cone = 6.55 + (99 - agility) * 0.0105 + 0.06 * _z("cone", pid)
    weight = WEIGHT.get(row.get("position"), 220) * (0.88 + 0.0024 * size) + 5 * _z("wt", pid)
    forty = 4.15 + (99 - speed) * 0.0125 + 0.0035 * (weight - 200) + 0.04 * _z("forty", pid)     # la masse ralentit : un DT de 300 lb ne court pas comme un CB
    return {"forty": round(forty, 2), "bench": bench, "vertical": round(vertical, 1), "cone": round(cone, 2), "weight": int(round(weight))}


def technical(row, source, team, year):
    """Appréciation (Élite ... Limité) des qualités clés du poste, lue avec le bruit de la source."""
    sd = READ_SD[source]
    out = []
    for att in TECH.get(row["position"], []):
        v = _num(row, att)
        if v is None:
            continue
        out.append({"attribute": att, "label": _label(v + sd * _z(source, team, year, row["player_id"], att), GRADES)})
    return out


def interview(row, team, year):
    """Attributs cachés lus en entretien : trois niveaux seulement, avec un bruit d'environ 8 points."""
    from FootballEngine import knowledge
    from Game import conduct
    pid, sd = row["player_id"], READ_SD["interview"]
    cons, clutch = knowledge.hidden_traits(pid)
    bucket = lambda v, label: _label(v + sd * _z("iv", team, year, pid, label), BUCKETS)  # noqa: E731
    lvl = conduct.read_level(pid, team, year)
    if conduct.known_character(pid) is None:
        conduct.reveal(pid, lvl, "scouting", year)
    return {"drive": bucket(_num(row, "drive", 60.0), "drive"), "learning": bucket(_num(row, "learning", 60.0), "learning"),
            "consistency": bucket(cons, "cons"), "clutch": _label(clutch + sd * _z("iv", team, year, pid, "clutch"), CLUTCH_BUCKETS),
            "character": conduct.level_info(lvl)}


def medical(row, team, year):
    """Bilan médical du Combine : 'RAS' / 'À surveiller' / 'Drapeau rouge' d'après la durabilité (floue)."""
    v = _num(row, "durability", 70.0) + READ_SD["medical"] * _z("med", team, year, row["player_id"])
    return "RAS" if v >= 72 else ("Monitor" if v >= 58 else "Red flag")


def prospect_row(player_id):
    from Draft import college_season
    p = pd.read_csv(college_season.PROSPECTS_PATH).drop_duplicates("player_id").set_index("player_id")
    if player_id not in p.index:
        return None
    return {**p.loc[player_id].to_dict(), "player_id": player_id}


def view(save, player_id):
    """Ce que vous savez d'un prospect grâce au calendrier pré-draft (None s'il n'y a rien)."""
    st = save.get("predraft") or {}
    if st.get("year") != save.get("year"):
        return None
    info = dict((st.get("info") or {}).get(player_id) or {})
    if player_id in (st.get("tested") or []):
        row = prospect_row(player_id)
        if row:
            info["combine"] = measurables(row)
    return info or None


def table(save):
    """{player_id: {forty, medical, interviewed}} pour les colonnes de la liste des prospects (une seule lecture du fichier)."""
    st = save.get("predraft") or {}
    if st.get("year") != save.get("year") or not (st.get("tested") or st.get("info")):
        return {}
    from Draft import college_season
    raw = pd.read_csv(college_season.PROSPECTS_PATH).drop_duplicates("player_id").set_index("player_id")
    out = {}
    for pid in st.get("tested") or []:
        if pid in raw.index:
            out[pid] = {"forty": measurables({**raw.loc[pid].to_dict(), "player_id": pid})["forty"]}
    for pid, i in (st.get("info") or {}).items():
        out.setdefault(pid, {}).update({"medical": i.get("medical"), "interviewed": "interview" in i})
    return out
