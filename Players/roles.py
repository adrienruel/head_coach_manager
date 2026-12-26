"""
Rôles précis à l'intérieur d'un poste, déduits des attributs (aucune donnée à migrer) :
  OL : OT (tackle : pied et mobilité) / G (guard : force sur la course) / C (centre : lecture du jeu, moins massif)
  DL : DE (bout de ligne : pression, vitesse) / DT (tackle défensif : masse, force)
  LB : ILB (linebacker intérieur : plaquages, lecture) / OLB (extérieur : vitesse, rush)
  S : FS (free safety : vitesse, couverture de zone, profondeur) / SS (strong safety : plaquage, force, près de la ligne ; un « Run Support » l'est d'office)
  FB est un poste à part entière (fullback : masse, blocage, peu rapide) : la ligue d'avant lui en a tiré ses 12 % de RB les plus massifs (Players/add_fullbacks.py)
Les seuils sont calés sur la ligue de départ (environ 20 % de C, 40 % de OT, 40 % de G, à tous les niveaux de note ; 50 % de DE ; 40 % de ILB).
La composition automatique place chaque rôle à son poste : OL = LT, LG, C, RG, RT ; DL = LE, DT, DT, RE ; LB = SLB, MLB, WLB ; S = FS, SS.
"""
from statistics import pstdev
from typing import Dict, List

import pandas as pd

# (moyenne, écart-type) de la ligue de départ (preset de base, 15 ans simulés), pour des scores comparables d'une saison à l'autre
REF = {
    "OL": {"size": (72.8, 15.4), "speed": (49.6, 12.3), "awareness": (62.5, 18.3), "learning": (57.5, 19.8), "pass_block_footwork": (63.1, 17.5), "run_block_strength": (66.6, 15.9)},
    "DL": {"size": (73.5, 14.4), "speed": (62.4, 13.1), "strength": (73.4, 14.6), "pass_rush_technique": (68.6, 14.8), "block_shedding": (64.0, 15.6)},
    "LB": {"size": (71.4, 12.6), "speed": (74.0, 10.3), "tackle": (75.9, 13.9), "pass_rush_technique": (68.6, 14.3), "awareness": (62.9, 16.8)},
    "S": {"size": (75.2, 11.4), "speed": (81.2, 8.6), "tackle": (73.8, 12.9), "strength": (69.2, 13.9), "zone_coverage": (81.5, 10.7)},
    "RB": {"size": (72.5, 14.1), "speed": (78.0, 10.2), "trucking": (60.6, 15.2), "agility": (65.9, 17.0), "run_block_strength": (45.9, 18.7), "run_block_footwork": (45.6, 19.8), "catching": (61.2, 16.0)},
}
SS_THRESHOLD = 0.07
CENTER_THRESHOLD, TACKLE_THRESHOLD, DT_THRESHOLD, ILB_THRESHOLD, FB_THRESHOLD = 0.127, 0.434, -0.02, 0.54, 3.75
ROLE_TOLERANCE_SD = 0.7       # écarts-types de note (de l'effectif du poste) qu'on accepte de perdre pour mettre un joueur à son rôle
ROLES = {"OL": ("OT", "G", "C"), "DL": ("DE", "DT"), "LB": ("ILB", "OLB"), "S": ("FS", "SS")}
LABELS = {"OT": "Offensive tackle", "G": "Guard", "C": "Center", "DE": "Defensive end", "DT": "Defensive tackle", "ILB": "Inside Linebacker",
          "OLB": "Outside Linebacker", "FS": "Free safety", "SS": "Strong safety", "RB": "Running back", "FB": "Fullback"}
# poste -> emplacements dans l'ordre de la composition (les premiers rangs sont titulaires)
SLOTS = {"OL": ["LT", "LG", "C", "RG", "RT"], "DL": ["LE", "DT-G", "DT-D", "RE"], "LB": ["SLB", "MLB", "WLB"], "S": ["FS", "SS"]}
SLOT_ROLE = {"LT": "OT", "RT": "OT", "LG": "G", "RG": "G", "C": "C", "LE": "DE", "RE": "DE", "DT-G": "DT", "DT-D": "DT", "SLB": "OLB", "MLB": "ILB", "WLB": "OLB", "FS": "FS", "SS": "SS"}


MISFIT = 3.0                  # points d'attributs perdus par un joueur placé à un emplacement qui n'est pas son rôle
MISFIT_OT_INSIDE = 1.5        # un tackle s'en sort mieux à l'intérieur que l'inverse


def misfit(position: str, index: int, role: str) -> float:
    """Pénalité d'un joueur de rôle `role` placé à l'emplacement `index` de la composition de son poste (0 si bien placé / sans rôle)."""
    slots = SLOTS.get(position)
    if not slots or not role or index >= len(slots):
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
        # Scores relatifs au niveau du joueur (sinon les meilleurs finissent tous C / OT et le guard n'est que le reste, donc le plus faible)
        a, lr, sz, sp, fo, rs = (_z(d, "OL", k) for k in ("awareness", "learning", "size", "speed", "pass_block_footwork", "run_block_strength"))
        level = (a + lr + fo + rs + sp) / 5
        c = a + 0.5 * lr - 0.5 * sz - 1.2 * level
        t = fo + sp + 0.5 * sz - 0.8 * rs - 1.2 * level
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
    m = pos == "S"
    if m.any():
        d = df[m]
        ss = (_z(d, "S", "tackle") + _z(d, "S", "strength") + 0.5 * _z(d, "S", "size") - _z(d, "S", "speed") - 0.5 * _z(d, "S", "zone_coverage"))
        typ = d["type"] if "type" in d.columns else pd.Series("", index=d.index)
        out[m] = ["SS" if (v >= SS_THRESHOLD or t == "Run Support") and t != "Centerfielder" else "FS" for v, t in zip(ss, typ)]
    out[pos == "RB"] = "RB"                                # running back et fullback : un seul rôle chacun (le fullback est un poste, Players/add_fullbacks.py)
    out[pos == "FB"] = "FB"
    if "role_forced" in df.columns:                        # conversion de poste (Game/position_change.py) : le rôle choisi l'emporte sur les attributs
        forced = df["role_forced"].astype(object).fillna("").astype(str)
        keep = pd.Series([f in ROLES.get(p, ()) for f, p in zip(forced, pos)], index=df.index)
        out[keep] = forced[keep]
    return out


def fullback_mask(df: pd.DataFrame) -> pd.Series:
    """Les running backs d'une base d'avant le poste FB qui jouaient le rôle de fullback (masse, blocage, peu de vitesse) : sert à la migration (Players/add_fullbacks.py)."""
    pos = df["position"]
    out = pd.Series(False, index=df.index)
    m = pos == "RB"
    if m.any():
        d = df[m]
        fb = (_z(d, "RB", "size") + _z(d, "RB", "trucking") + _z(d, "RB", "run_block_strength") + 0.7 * _z(d, "RB", "run_block_footwork")
              - 1.2 * _z(d, "RB", "speed") - _z(d, "RB", "agility") - 0.5 * _z(d, "RB", "catching"))
        forced = d["type"].eq("Fullback") if "type" in d.columns else pd.Series(False, index=d.index)
        out[m] = [(v >= FB_THRESHOLD) or f for v, f in zip(fb, forced)]
    return out


def add_roles(df: pd.DataFrame) -> pd.DataFrame:
    """Copie de `df` avec une colonne « role »."""
    out = df.copy()
    out["role"] = classify(out)
    return out


def _slot_cost(position: str, slot_index: int, role: str) -> float:
    """Points de note perdus par un joueur de rôle `role` à l'emplacement `slot_index` (la pénalité de match)."""
    return misfit(position, slot_index, role)


def auto_order(position: str, players: List[Dict]) -> List[Dict]:
    """
    Composition automatique d'un poste : affectation OPTIMALE des meilleurs joueurs aux emplacements (LT, LG, C... / LE, DT, DT, RE) en
    maximisant la somme des notes moins la pénalité de rôle que le match applique vraiment (un DT en bout de ligne perd MISFIT points).
    Un joueur nettement meilleur passe donc devant un spécialiste, un spécialiste à peine moins bon est préféré, et aucun DE/DT n'est
    inversé quand l'échange est rentable. Les autres joueurs suivent par note. players : dicts avec « grade » et « role ».
    """
    ranked = sorted(players, key=lambda p: -(p.get("grade") or 0))
    slots = SLOTS.get(position)
    if not slots or not ranked:
        return ranked
    pool = ranked[:len(slots) + 5]                                        # au-delà, personne ne peut entrer dans le onze (écart de note > pénalité)
    from scipy.optimize import linear_sum_assignment
    import numpy as np
    value = np.array([[float(p.get("grade") or 0) - _slot_cost(position, j, p.get("role")) for j in range(len(slots))] for p in pool])
    rows, cols = linear_sum_assignment(-value)
    by_slot = {int(c): pool[int(r)] for r, c in zip(rows, cols)}
    chosen = [by_slot[j] for j in range(len(slots)) if j in by_slot]
    taken = {id(p) for p in chosen}
    return chosen + [p for p in ranked if id(p) not in taken]
