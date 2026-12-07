import numpy
import pandas
import random
from Players.players_progression import compute_grades, _weights_by_position



GROWTH_SD = 0.45                 # dispersion du facteur de croissance (lognormal, moyenne 1)
GROWTH_MIN, GROWTH_MAX = 0.3, 2.2


def growth_factors(df, rng=None):
    """
    Facteur de croissance caché de chaque prospect, INDÉPENDANT de sa note actuelle : il multiplie la marge de progression de tous ses attributs.
    Avant, la marge était un tirage indépendant par attribut (une moyenne de nombreux tirages varie peu) : tous les prospects avaient presque la même
    marge, donc un prospect faible le restait (aucune pépite de fin de draft, aucun flop de premier tour). Le drive et l'apprentissage l'augmentent un
    peu, la jeunesse aussi.
    """
    rng = rng or numpy.random.default_rng()
    base = rng.lognormal(mean=-0.5 * GROWTH_SD ** 2, sigma=GROWTH_SD, size=len(df))           # moyenne 1
    drive = pandas.to_numeric(df["drive"], errors="coerce").fillna(60).values if "drive" in df.columns else numpy.full(len(df), 60.0)
    learning = pandas.to_numeric(df["learning"], errors="coerce").fillna(60).values if "learning" in df.columns else numpy.full(len(df), 60.0)
    age = pandas.to_numeric(df["age"], errors="coerce").fillna(22).values if "age" in df.columns else numpy.full(len(df), 22.0)
    mod = 1.0 + 0.004 * (drive - 60) + 0.003 * (learning - 60) + 0.06 * (22 - age)
    return numpy.clip(base * numpy.clip(mod, 0.6, 1.5), GROWTH_MIN, GROWTH_MAX)


def main():
    full_ratings = pandas.read_csv("Draft/all_prospects_ratings.csv")
    att_cat = pandas.read_csv("Players/attribute_cat.csv", sep = ";")
    tech_modifier = 25
    phy_modifier = 10
    mental_modifier = 40
    output_df = full_ratings.copy()
    growth = growth_factors(full_ratings)

    for pos_index, (index,row) in enumerate(output_df.iterrows()):
        g = float(growth[pos_index])
        exp = row['exp']
        exp = exp+1
        for att in att_cat.Attribute:
            
            if row[att] > 10:
                cat = att_cat[att_cat['Attribute'] == att].Category
                if cat.values[0] not in ["durability","size"]:
                    if cat.values[0] == 'physical':
                        potential_value = row[att] + round(random.randint(0,int(phy_modifier/exp)) * g)
                    if cat.values[0] == 'mental':
                        potential_value = row[att] + round(random.randint(0,int(mental_modifier/exp)) * g)
                    if cat.values[0] == 'technical':
                        potential_value = row[att] + round(random.randint(0,int(tech_modifier/exp)) * g)
                    if potential_value > 99:
                        potential_value = 99 
                    output_df.loc[index,att] = potential_value
    weights_df = pandas.read_csv("Players/Players_weights.csv", sep=";")
    output_df["potential_grade"] = compute_grades(output_df, _weights_by_position(weights_df))

    output_df.to_csv("Draft/all_prospects_potentials.csv")
    