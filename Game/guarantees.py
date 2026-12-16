"""
Salaire garanti : part du contrat qui reste due si le joueur est coupé (un pourcentage unique par contrat, Rosters/guarantees.csv).

  * un contrat sans entrée a un taux par défaut déduit de son salaire et de l'âge (anciennes sauvegardes, rookies, contrats minimum) ;
  * masse salariale morte à la coupe : salaire x taux x années restantes (3 max), plafonnée à DEAD_CAP_CEILING x salaire ;
  * offre d'une équipe (`offer_pct`, `offer_years`) : qualité du joueur, âge, risque de blessure (un fragile obtient peu de garanties) et philosophie du GM
    (win now : garanties et durées plus généreuses pour les vétérans ; construire l'avenir : courtes durées, peu de garanties aux vétérans) ;
  * côté joueur (`credit`) : plus de garantie et de durée valent de l'argent pour lui, donc un salaire annuel plus bas suffit ; un joueur fragile tient plus à la garantie.
    `credit` multiplie l'offre salariale pour la comparer à ses prétentions ; le taux de référence ne change pas le niveau moyen des salaires.
"""
import os

import numpy as np
import pandas as pd

PATH = "Rosters/guarantees.csv"
REF_PCT = 0.27                       # taux moyen de la ligue : à ce taux, le crédit du joueur vaut 1
CREDIT_SLOPE = 0.20                  # +10 points de garantie valent ~2 % de salaire annuel (x(1 + risque) pour un joueur fragile)
YEARS_SLOPE = 0.02                   # chaque année au-dessus de la durée souhaitée vaut 2 % ; au-dessous, la même perte
YEARS_CLIP = 0.06
DEAD_MAX_YEARS = 3
DEAD_CAP_CEILING = 1.25              # la masse salariale morte d'une coupe ne dépasse jamais 125 % du salaire annuel
MIN_PCT, MAX_PCT = 0.0, 0.90
SMALL_CONTRACT = 1.5                 # sous 1,5 x le minimum : jamais de garantie ni de masse salariale morte (comme avant)


def load():
    if os.path.exists(PATH):
        return pd.read_csv(PATH)
    return pd.DataFrame(columns=["Player", "Pct"])


def stored():
    df = load()
    return dict(zip(df["Player"], df["Pct"]))


def set_many(values):
    """Inscrit {player_id: taux} (écrase l'ancien taux de ces joueurs)."""
    if not values:
        return
    df = load()
    df = df[~df["Player"].isin(values)]
    add = pd.DataFrame([{"Player": p, "Pct": round(float(np.clip(v, MIN_PCT, MAX_PCT)), 3)} for p, v in values.items()])
    (add if df.empty else pd.concat([df, add], ignore_index=True)).to_csv(PATH, index=False)


def drop(player_id):
    df = load()
    if (df["Player"] == player_id).any():
        df[df["Player"] != player_id].to_csv(PATH, index=False)


def drop_many(player_ids):
    ids = set(player_ids)
    df = load()
    if len(df) and df["Player"].isin(ids).any():
        df[~df["Player"].isin(ids)].to_csv(PATH, index=False)


def default_pct(salary, age, year):
    """Taux par défaut d'un contrat sans entrée : fonction du salaire (relatif au minimum) et de l'âge."""
    from Game import economy
    ratio = float(salary) / max(1.0, economy.min_salary(year))
    if ratio <= SMALL_CONTRACT:
        return 0.0
    pct = 0.40 if ratio >= 8 else 0.27 if ratio >= 3 else 0.12
    if age >= 31:
        pct -= 0.10
    elif age <= 25:
        pct += 0.03
    return float(np.clip(pct, 0.0, MAX_PCT))


def pct_for(player_id, salary, age, year, table=None):
    table = stored() if table is None else table
    v = table.get(player_id)
    return float(v) if v is not None and not pd.isna(v) else default_pct(salary, age, year)


def dead_cap(salary, years, pct, year):
    """Masse salariale morte d'une coupe : part garantie des années restantes (3 max), jamais plus de DEAD_CAP_CEILING x le salaire annuel."""
    from Game import economy
    if years <= 0 or salary <= SMALL_CONTRACT * economy.min_salary(year) or pct <= 0:
        return 0
    raw = float(salary) * float(pct) * min(int(years), DEAD_MAX_YEARS)
    return int(round(min(raw, DEAD_CAP_CEILING * float(salary)), -3))


# --- offres des équipes
def offer_pct(age, market, min_salary, risk=0.0, gm=None):
    """Taux de garantie qu'une équipe propose : qualité du joueur, âge, risque de blessure, philosophie du GM (`gm` : ligne de Teams/gms.csv)."""
    ratio = float(market) / max(1.0, float(min_salary))
    pct = 0.40 if ratio >= 8 else 0.27 if ratio >= 3 else 0.12 if ratio > SMALL_CONTRACT else 0.0
    if pct == 0.0:
        return 0.0
    pct += -0.12 if age >= 31 else (-0.05 if age >= 29 else (0.03 if age <= 25 else 0.0))
    pct -= 0.45 * float(risk)                                    # un joueur exposé aux blessures obtient peu de garanties
    if gm:
        z = (float(gm.get("future_orientation", 50)) - 50.0) / 50.0          # -1 = gagner maintenant, +1 = construire l'avenir
        pct += -0.08 * z if age >= 28 else 0.04 * z              # win now : vétérans bien garantis ; avenir : jeunes garantis, vétérans non
        pct -= 0.05 * (float(gm.get("negotiation", 50)) - 50.0) / 50.0       # un bon négociateur garantit moins
    return float(np.clip(pct, 0.0, 0.75))


def offer_years(base_years, age, market, min_salary, gm=None, risk=0.0):
    """Durée proposée : durée de base décalée par la philosophie du GM (win now : plus long pour les stars et vétérans ; avenir : plus court pour les vétérans) et le risque de blessure."""
    y = int(base_years)
    if gm:
        z = (float(gm.get("future_orientation", 50)) - 50.0) / 50.0
        if age >= 28 and z <= -0.4:
            y += 1
        elif age >= 29 and z >= 0.4:
            y -= 1
        elif age <= 26 and z >= 0.4 and float(market) / max(1.0, float(min_salary)) >= 3:
            y += 1
    if risk >= 0.5:
        y -= 1
    return int(np.clip(y, 1, 5))


# --- côté joueur
def preferred_years(age):
    return 4.0 if age <= 25 else 3.5 if age <= 28 else 3.0 if age <= 31 else 2.0


def credit(pct, years, age, risk=0.0):
    """Multiplicateur de l'offre salariale du point de vue du joueur : garantie et durée comptent. > 1 = l'offre vaut plus que son montant."""
    g = 1.0 + CREDIT_SLOPE * (1.0 + float(risk)) * (float(pct) - REF_PCT)
    y = 1.0 + float(np.clip(YEARS_SLOPE * (float(years) - preferred_years(age)), -YEARS_CLIP, YEARS_CLIP))
    return float(g * y)


def suggested(age, market, min_salary, risk=0.0):
    """Taux proposé par défaut à votre interface (celui d'une équipe neutre)."""
    return offer_pct(age, market, min_salary, risk)


# --- valeur d'un contrat dans un échange
EXPOSURE_BASE, EXPOSURE_RISK, EXPOSURE_AGE = 0.12, 0.55, 0.15


def exposure(risk, age):
    """Probabilité que la garantie soit effectivement perdue (joueur blessé ou en déclin que l'on devra couper)."""
    return float(np.clip(EXPOSURE_BASE + EXPOSURE_RISK * float(risk) + (EXPOSURE_AGE if age >= 30 else 0.0), 0.0, 0.9))
