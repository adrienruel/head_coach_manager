"""
Gabarit et apparence de chaque joueur : taille, poids, peau, couleur et coupe de cheveux, barbe, moustache. Purement visuel : le moteur de jeu ne les lit pas.

Tirés une fois de l'identifiant (le poids suit la formule du combine, Game/predraft_info.py), puis enregistrés dans Players/appearance.csv :
un joueur garde la même tête s'il change de numéro, d'équipe ou de poste, ou si sa note de gabarit évolue.
"""
import os

import pandas as pd

from Game.predraft_info import WEIGHT, _z

PATH = "Players/appearance.csv"
SOURCES = ("Players/all_players_ratings.csv", "Draft/all_prospects_ratings.csv")
COLUMNS = ["player_id", "position", "height", "weight", "skin", "hair", "cut", "beard", "mustache"]
HEIGHT = {"QB": 75, "RB": 70.5, "FB": 72.5, "WR": 73, "TE": 77, "OL": 77, "DL": 75.5, "LB": 74, "CB": 71.5, "S": 72.5, "K": 72, "P": 74}     # pouces


def _pick(trait, pid, n):
    import zlib
    return zlib.crc32(f"{trait}-{pid}".encode()) % n


def create(pid, position, size):
    """Fiche d'un joueur (déterministe : la même si le fichier est perdu et que ni le poste ni le gabarit n'ont changé)."""
    size = 60.0 if pd.isna(size) else float(size)
    height = HEIGHT.get(position, 73) + (size - 60.0) * 0.04 + 1.3 * _z("ht", pid)
    weight = WEIGHT.get(position, 220) * (0.88 + 0.0024 * size) + 5 * _z("wt", pid)
    return {"player_id": pid, "position": position, "height": int(round(height)), "weight": int(round(weight)),
            "skin": _pick("skin", pid, 6), "hair": _pick("hair", pid, 6), "cut": _pick("cut", pid, 5), "beard": _pick("beard", pid, 4),
            "mustache": max(0, _pick("mustache", pid, 8) - 5)}          # 0 : aucune (6 sur 8), 1 : fournie, 2 : en guidon


def _stored():
    if not os.path.exists(PATH):
        return {}
    return {r["player_id"]: r for r in pd.read_csv(PATH, dtype={"player_id": str}).to_dict("records")}


def of(player_ids):
    """{id: fiche} pour les joueurs demandés ; crée et enregistre celles qui manquent. Un inconnu est ignoré."""
    table = _stored()
    missing = {str(p) for p in player_ids} - set(table)
    new = []
    for path in SOURCES:
        if not missing or not os.path.exists(path):
            continue
        rows = pd.read_csv(path, usecols=["player_id", "position", "size"], dtype={"player_id": str})
        for r in rows[rows["player_id"].isin(missing)].itertuples():
            if r.player_id in missing:
                new.append(create(r.player_id, r.position, r.size))
                missing.discard(r.player_id)
    if new:
        table.update({r["player_id"]: r for r in new})
        tmp = PATH + ".tmp"
        pd.DataFrame(table.values(), columns=COLUMNS).to_csv(tmp, index=False)
        os.replace(tmp, PATH)
    return {p: table[p] for p in map(str, player_ids) if p in table}


def look(row):
    """Forme compacte pour la 3D : [échelle en hauteur, carrure relative au poste, peau, couleur, coupe, barbe, moustache]."""
    build = float(row["weight"]) / WEIGHT.get(row["position"], 220)
    return [round(1.0 + (int(row["height"]) - 74) * 0.016, 3), round(min(1.12, max(0.9, 1.0 + (build - 1.0) * 0.8)) / 0.03) * 3 / 100,
            int(row["skin"]), int(row["hair"]), int(row["cut"]), int(row["beard"]), int(row["mustache"])]


def looks(player_ids):
    return {pid: look(row) for pid, row in of(player_ids).items()}


def measures(row):
    feet, inches = divmod(int(row["height"]), 12)
    return f"{feet}'{inches}\" · {int(row['weight'])} lb"
