"""
Rôles précis à l'intérieur d'un poste, déduits des attributs (aucune donnée à migrer) :
  OL : OT (tackle : pied et mobilité) / G (guard : force sur la course) / C (centre : lecture du jeu, moins massif)
  DL : DE (bout de ligne : pression, vitesse) / DT (tackle défensif : masse, force)
  LB : ILB (linebacker intérieur : plaquages, lecture) / OLB (extérieur : vitesse, rush)
  RB : RB / FB (fullback : masse, blocage, peu rapide ; un joueur de type « Fullback » l'est d'office)
Les seuils sont calés sur la ligue de départ (environ 20 % de C, 40 % de OT, 40 % de G ; 50 % de DE ; 40 % de ILB ; 12 % de FB).
La composition automatique place chaque rôle à son poste : OL = LT, LG, C, RG, RT ; DL = LE, DT, DT, RE ; RB = RB puis FB.
"""
from statistics import pstdev
from typing import Dict, List

import pandas as pd

# (moyenne, écart-type) de la ligue de départ (preset de base, 15 ans simulés), pour des scores comparables d'une saison à l'autre
REF = {
    "OL": {"size": (72.8, 15.4), "speed": (49.6, 12.3), "awareness": (62.5, 18.3), "learning": (57.5, 19.8), "pass_block_footwork": (63.1, 17.5), "run_block_strength": (66.6, 15.9)},
    "DL": {"size": (73.5, 14.4), "speed": (62.4, 13.1), "strength": (73.4, 14.6), "pass_rush_technique": (68.6, 14.8), "block_shedding": (64.0, 15.6)},
    "LB": {"size": (71.4, 12.6), "speed": (74.0, 10.3), "tackle": (75.9, 13.9), "pass_rush_technique": (68.6, 14.3), "awareness": (62.9, 16.8)},
    "RB": {"size": (72.5, 14.1), "speed": (78.0, 10.2), "trucking": (60.6, 15.2), "elusiveness": (65.9, 17.0), "run_block_strength": (45.9, 18.7), "run_block_footwork": (45.6, 19.8), "catching": (61.2, 16.0)},
}
CENTER_THRESHOLD, TACKLE_THRESHOLD, DT_THRESHOLD, ILB_THRESHOLD, FB_THRESHOLD = 1.0, -0.31, -0.02, 0.54, 3.24
ROLE_TOLERANCE_SD = 0.7       # écarts-types de note (de l'effectif du poste) qu'on accepte de perdre pour mettre un joueur à son rôle
ROLES = {"OL": ("OT", "G", "C"), "DL": ("DE", "DT"), "LB": ("ILB", "OLB"), "RB": ("RB", "FB")}
LABELS = {"OT": "Offensive tackle", "G": "Guard", "C": "Centre", "DE": "Defensive end", "DT": "Defensive tackle", "ILB": "Linebacker intérieur",
          "OLB": "Linebacker extérieur", "RB": "Running back", "FB": "Fullback"}
# poste -> emplacements dans l'ordre de la composition (les premiers rangs sont titulaires)
SLOTS = {"OL": ["LT", "LG", "C", "RG", "RT"], "DL": ["LE", "DT-G", "DT-D", "RE"], "RB": ["RB", "FB"]}
SLOT_ROLE = {"LT": "OT", "RT": "OT", "LG": "G", "RG": "G", "C": "C", "LE": "DE", "RE": "DE", "DT-G": "DT", "DT-D": "DT", "RB": "RB", "FB": "FB"}


MISFIT = 3.0                  # points d'attributs perdus par un joueur placé à un emplacement qui n'est pas son rôle
MISFIT_OT_INSIDE = 1.5        # un tackle s'en sort mieux à l'intérieur que l'inverse


def misfit(position: str, index: int, role: str) -> float:
    """Pénalité d'un joueur de rôle `role` placé à l'emplacement `index` de la composition de son poste (0 si bien placé / sans rôle)."""
    slots = SLOTS.get(position)
    if not slots or not role or index >= len(slots) or position == "RB":
        return 0.0
    wanted = SLOT_ROLE[slots[index]]
    if wanted == role:
        return 0.0
    return MISFIT_OT_INSIDE if (role == "OT" and wanted in ("G", "C")) else MISFIT


def _z(df: pd.DataFrame, pos: str, col: str) -> pd.Series:
    mean, sd = REF[pos][col]
    values = df[col] if col in df.columns else pd.Series(mean, index=df.index)
    return (pd.to_numeric(values, errors="coerce").fillna(mean) - mean) / sd


def classify(df: pd.DataFrame) -> pd.Series:
    """Rôle de chaque ligne (colonnes position + attributs, éventuellement type) ; chaîne vide pour les autres postes."""
    out = pd.Series("", index=df.index, dtype=object)
    pos = df["position"]
    m = pos == "OL"
    if m.any():
        d = df[m]
        c = _z(d, "OL", "awareness") + 0.5 * _z(d, "OL", "learning") - 0.5 * _z(d, "OL", "size")
        t = _z(d, "OL", "pass_block_footwork") + _z(d, "OL", "speed") + 0.5 * _z(d, "OL", "size") - 0.8 * _z(d, "OL", "run_block_strength")
        out[m] = ["C" if cv >= CENTER_THRESHOLD else ("OT" if tv >= TACKLE_THRESHOLD else "G") for cv, tv in zip(c, t)]
    m = pos == "DL"
    if m.any():
        d = df[m]
        dt = (_z(d, "DL", "size") + _z(d, "DL", "strength") - _z(d, "DL", "speed") - 0.7 * _z(d, "DL", "pass_rush_technique")
              + 0.3 * _z(d, "DL", "block_shedding"))
        out[m] = ["DT" if v >= DT_THRESHOLD else "DE" for v in dt]
    m = pos == "LB"
    if m.any():
        d = df[m]
        il = (_z(d, "LB", "tackle") + _z(d, "LB", "awareness") + 0.5 * _z(d, "LB", "size") - 0.7 * _z(d, "LB", "pass_rush_technique")
              - 0.5 * _z(d, "LB", "speed"))
        out[m] = ["ILB" if v >= ILB_THRESHOLD else "OLB" for v in il]
    m = pos == "RB"
    if m.any():
        d = df[m]
        fb = (_z(d, "RB", "size") + _z(d, "RB", "trucking") + _z(d, "RB", "run_block_strength") + 0.7 * _z(d, "RB", "run_block_footwork")
              - 1.2 * _z(d, "RB", "speed") - _z(d, "RB", "elusiveness") - 0.5 * _z(d, "RB", "catching"))
        forced = d["type"].eq("Fullback") if "type" in d.columns else pd.Series(False, index=d.index)
        out[m] = ["FB" if (v >= FB_THRESHOLD or f) else "RB" for v, f in zip(fb, forced)]
    return out


def add_roles(df: pd.DataFrame) -> pd.DataFrame:
    """Copie de `df` avec une colonne « role »."""
    out = df.copy()
    out["role"] = classify(out)
    return out


def auto_order(position: str, players: List[Dict]) -> List[Dict]:
    """
    Composition automatique d'un poste : chaque emplacement reçoit le meilleur joueur de son rôle (puis, à défaut, le meilleur restant) ;
    les autres suivent par note. players : dicts avec « grade » et « role ». Postes sans emplacements : meilleurs joueurs d'abord.
    """
    ranked = sorted(players, key=lambda p: -(p.get("grade") or 0))
    grades = [float(p.get("grade") or 0) for p in ranked]
    tolerance = ROLE_TOLERANCE_SD * (pstdev(grades) if len(grades) > 1 else 0.0)        # indépendant de l'échelle de notes
    slots = SLOTS.get(position)
    if not slots:
        return ranked
    left, chosen = list(ranked), []
    for slot in slots:
        want = SLOT_ROLE[slot]
        pick = next((p for p in left if p.get("role") == want), None)
        if left and (pick is None or (left[0].get("grade") or 0) - (pick.get("grade") or 0) > tolerance):
            pick = left[0]                          # pas de spécialiste, ou un spécialiste bien plus faible : le meilleur restant
        if pick is not None:
            chosen.append(pick)
            left.remove(pick)
    return chosen + left
