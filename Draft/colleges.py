"""
Universités (programmes NCAA FBS réels), contexte de jeu et note de production des prospects.

Une université a deux caractéristiques publiques :
  - talent   : qualité de l'entourage (coéquipiers, ligne offensive, défense...)
  - coaching : qualité du staff

La production d'un prospect (0-100, 50 = attendu) dépend de son niveau réel mais aussi de ce contexte
et de la chance : un joueur moyen dans un grand programme peut "sur-produire", un très bon joueur
dans un programme faible peut passer inaperçu. Les équipes de la NFL ne voient que la production ;
c'est à leurs scouts de la "nettoyer" du contexte (voir Draft/draftboard.py).
"""
import os
import numpy as np
import pandas as pd

COLLEGES_PATH = "Draft/colleges.csv"

# Poids du contexte universitaire sur la production (points de production par point d'écart à 50)
CONTEXT_TALENT_W = 0.25
CONTEXT_COACH_W = 0.20
# Poids du niveau réel (écart-type du grade dans le poste) et bruit (chance, rôle, système)
PRODUCTION_ABILITY_W = 10.0
PRODUCTION_NOISE_SD = 9.0
# Les meilleurs prospects viennent un peu plus souvent des meilleurs programmes
RECRUITING_STRENGTH = 0.5

# Programmes universitaires (NCAA FBS) avec un niveau de "talent" indicatif (entourage, recrutement).
# Les valeurs sont des ordres de grandeur pour le jeu, pas des classements officiels.
REAL_COLLEGES = {
    # élite
    "Alabama": 92, "Georgia": 92, "Ohio State": 91, "Michigan": 88, "Clemson": 84, "LSU": 87, "Texas": 86,
    "Oklahoma": 82, "Notre Dame": 84, "USC": 82, "Oregon": 84, "Penn State": 83, "Florida": 80, "Texas A&M": 80,
    # solides
    "Florida State": 78, "Miami": 77, "Tennessee": 76, "Auburn": 75, "Ole Miss": 76, "Wisconsin": 72,
    "Iowa": 68, "Utah": 72, "Washington": 74, "UCLA": 70, "Oklahoma State": 70, "Michigan State": 68,
    "Nebraska": 66, "Arkansas": 68, "South Carolina": 66, "Kentucky": 62, "Missouri": 66, "Virginia Tech": 64,
    "North Carolina": 64, "NC State": 62, "Pittsburgh": 62, "Louisville": 64, "Kansas State": 62,
    "TCU": 66, "Baylor": 64, "Texas Tech": 62, "West Virginia": 60, "Minnesota": 58, "Stanford": 62,
    "California": 56, "Arizona State": 60, "Colorado": 56, "Mississippi State": 62, "Vanderbilt": 52,
    # niveau moyen / petits programmes
    "Boise State": 58, "Cincinnati": 58, "Houston": 56, "UCF": 58, "Memphis": 52, "SMU": 56, "Tulane": 50,
    "San Diego State": 46, "Appalachian State": 46, "Fresno State": 44, "Toledo": 42, "Liberty": 44,
    "Western Kentucky": 40, "Troy": 38, "Marshall": 40, "Air Force": 40,
}


def generate_colleges(seed=None):
    rng = np.random.default_rng(seed)
    names = list(REAL_COLLEGES)
    talent = np.array([REAL_COLLEGES[n] for n in names], dtype=float)
    # le staff est corrélé au talent (les gros programmes attirent les meilleurs coachs) mais pas identique
    coaching = np.clip(0.5 * talent + 0.5 * 55 + rng.normal(0, 10, len(names)), 20, 95)
    df = pd.DataFrame({"college": names, "talent": talent.astype(int), "coaching": coaching.round().astype(int)})
    df.to_csv(COLLEGES_PATH, index=False)
    return df


def load_colleges():
    if not os.path.exists(COLLEGES_PATH):
        return generate_colleges()
    return pd.read_csv(COLLEGES_PATH)


def update_colleges():
    """Évolution annuelle lente : les programmes montent et descendent, les staffs changent."""
    df = load_colleges()
    for col, sd in (("talent", 3.0), ("coaching", 4.0)):
        df[col] = np.clip(df[col] + 0.1 * (55 - df[col]) + np.random.normal(0, sd, len(df)), 20, 95).round().astype(int)
    df.to_csv(COLLEGES_PATH, index=False)
    return df


def context_effect(colleges_df, college_names):
    """Points de production dus au seul contexte (talent + coaching) de l'université."""
    c = colleges_df.set_index("college").reindex(college_names)
    return (CONTEXT_TALENT_W * (c["talent"] - 50) + CONTEXT_COACH_W * (c["coaching"] - 50)).fillna(0).values


def assign_college_and_production(prospects):
    """Ajoute 'college' et 'production' à un DataFrame de prospects (colonnes 'grade' et 'position' requises)."""
    colleges = load_colleges()
    n = len(prospects)
    grade = prospects["grade"].astype(float)
    grade = grade.fillna(grade.groupby(prospects["position"]).transform("mean")).fillna(grade.mean())      # un prospect sans note (poste sans poids) reste dans la moyenne de son poste

    # niveau du prospect dans son poste (z-score)
    g_mean = grade.groupby(prospects["position"]).transform("mean")
    g_std = grade.groupby(prospects["position"]).transform("std").replace(0, 1).fillna(1)
    z_pos = ((grade - g_mean) / g_std).values

    # recrutement : les bons prospects tendent vers les bons programmes
    talent_z = ((colleges["talent"] - colleges["talent"].mean()) / colleges["talent"].std()).values
    logits = RECRUITING_STRENGTH * np.outer(z_pos, talent_z)
    probs = np.exp(logits - logits.max(axis=1, keepdims=True))
    probs /= probs.sum(axis=1, keepdims=True)
    cum = probs.cumsum(axis=1)
    idx = (np.random.rand(n, 1) > cum).sum(axis=1).clip(max=len(colleges) - 1)
    prospects["college"] = colleges["college"].values[idx]

    ctx = context_effect(colleges, prospects["college"])
    production = 50 + PRODUCTION_ABILITY_W * z_pos + ctx + np.random.normal(0, PRODUCTION_NOISE_SD, n)
    prospects["production"] = np.clip(production, 0, 100).round(1)
    return prospects
