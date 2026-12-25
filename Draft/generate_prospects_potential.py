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


POTENTIAL_FLOOR, POTENTIAL_TOP = 75.0, 97.0      # un potentiel sous ~75 n'a rien à faire en NFL : tout le monde est relevé dans [75 ; 95] (le classement de départ reste celui du potentiel tiré)
POTENTIAL_MARGIN = 5.0                             # le potentiel dépasse toujours le niveau actuel d'au moins 5 points de note
SIZE_CATS = ("durability", "size")       # traits fixes : le potentiel est égal au niveau


def apply_legend_floors(output_df, att_cat, weights_by_pos, floors):
    """
    Potentiel plancher des personnages emblématiques (Draft/legends.py), avant l'écart caché (Draft/draft_preparation.apply_hidden_potential) :
    ils visent haut, sans garantie. `floors` : un plancher par ligne, 0 = prospect ordinaire.
    """
    applicable = {a: (output_df[a] > 10).values for a, c in zip(att_cat.Attribute, att_cat.Category) if a not in SIZE_CATS and a in output_df.columns}
    for _ in range(8):
        delta = numpy.maximum(floors - compute_grades(output_df, weights_by_pos).values, 0.0)
        if delta.max(initial=0.0) < 0.3:
            break
        for a, mask in applicable.items():
            values = output_df[a].values.astype(float)
            output_df[a] = numpy.where(mask & (delta >= 0.3), numpy.clip(values + numpy.ceil(delta), None, 99), values)
    return output_df


def lift_potentials(output_df, att_cat, weights_by_pos, floor=POTENTIAL_FLOOR, top=POTENTIAL_TOP, margin=POTENTIAL_MARGIN):
    """
    Relève les potentiels de toute la classe : note de potentiel remappée sur [floor ; top] selon son rang dans la classe (ordre conservé, quelques très hauts potentiels), au moins `margin` au-dessus de la note actuelle.
    Les meilleurs de la draft restent ceux dont le NIVEAU ACTUEL est le plus haut ; un joueur à 55-60 peut avoir 95 de potentiel : le drive décide s'il y arrive
    (Players/development.DRIVE_SPEED). Chaque attribut applicable gagne le même nombre de points (plafonné à 99), deux passes pour corriger les plafonnements.
    """
    grades = compute_grades(output_df, weights_by_pos)
    ratings = pandas.read_csv("Draft/all_prospects_ratings.csv")
    current = compute_grades(ratings, weights_by_pos)
    rank = grades.rank(pct=True)
    target = floor + (rank ** 1.2) * (top - floor)
    target = numpy.maximum(target, current + margin)
    applicable = {a: (output_df[a] > 10).values for a, c in zip(att_cat.Attribute, att_cat.Category) if a not in SIZE_CATS and a in output_df.columns}
    for _ in range(3):
        delta = (target - compute_grades(output_df, weights_by_pos)).values
        if numpy.nanmax(numpy.abs(delta)) < 0.3:
            break
        for a, mask in applicable.items():
            values = output_df[a].values.astype(float)
            floor_value = ratings[a].values.astype(float) if a in ratings.columns else 0.0       # jamais sous le niveau actuel
            output_df[a] = numpy.where(mask, numpy.clip(values + delta, floor_value, 99), values).round()
    return output_df


# Potentiel des attributs qui font la réussite à la passe. `lift_potentials` ajoute les mêmes points partout : la précision, déjà haute à la génération, visait ~95 chez
# presque tous les bons QB ; en dix ans la ligue passait de 86 à 92 de précision, la complétion de 64 à 69 % et les interceptions sous 0,5 (balance.md). On change la
# distribution, pas le plafond : la plupart des prospects perdent des points de potentiel, les surdoués gardent tout le leur (un 99 reste possible, mais rare).
SKILL_CUTS = {"QB": {"accuracy": 7.0}, "WR": {"route running": 4.0, "catching": 3.0}, "TE": {"route running": 4.0, "catching": 3.0}}      # retrait moyen
SKILL_SPREAD = 0.5         # le retrait varie de 50 à 150 % de la moyenne selon le prospect
GIFTED_SHARE = 0.12        # part des prospects surdoués (tirage par attribut), sans aucun retrait


def temper_skills(output_df, ratings, rng=None, cuts=None):
    """Retire du potentiel aux attributs de SKILL_CUTS, jamais sous le niveau actuel (`ratings`, mêmes lignes que output_df)."""
    rng = rng or numpy.random.default_rng()
    out = output_df.copy()
    for position, skills in (SKILL_CUTS if cuts is None else cuts).items():
        rows = (out["position"] == position).values
        for att, cut in skills.items():
            if att not in out.columns or not rows.any():
                continue
            values = out[att].values.astype(float)
            loss = cut * rng.uniform(1.0 - SKILL_SPREAD, 1.0 + SKILL_SPREAD, len(out)) * (rng.random(len(out)) >= GIFTED_SHARE)
            lowered = numpy.maximum((values - loss).round(), numpy.minimum(values, ratings[att].values.astype(float)))
            out[att] = numpy.where(rows & (values > 10), lowered, values)
    return out


DEFLATE_PIVOT = 68.0     # les prospects au-dessus de cette note actuelle arrivent plus bas : le potentiel (inchangé) fait le reste
DEFLATE_RATE = 0.35      # part de l'excédent au-dessus du pivot retirée (82 -> 78, 76 -> 73, 72 -> 70) ; l'ordre de la classe est conservé


def deflate_current(ratings, att_cat, weights_by_pos, pivot=DEFLATE_PIVOT, rate=DEFLATE_RATE):
    """
    Abaisse le niveau ACTUEL des meilleurs prospects sans toucher à leur potentiel : un top de draft n'est plus titulaire d'office, son sort dépend
    de sa progression (coach, drive, chance) -> vrais flops (stagnation sous la ligne de titulaire) et vraies pépites. Même retrait sur chaque attribut applicable, deux passes.
    """
    out = ratings.copy()
    target = None
    for _ in range(3):
        grades = compute_grades(out, weights_by_pos)
        if target is None:
            target = grades - rate * numpy.maximum(grades - pivot, 0)
        delta = (grades - target).values
        if numpy.nanmax(delta) < 0.3:
            break
        for a, c in zip(att_cat.Attribute, att_cat.Category):
            if a in SIZE_CATS or a not in out.columns:
                continue
            values = out[a].values.astype(float)
            out[a] = numpy.where(values > 10, numpy.clip(values - numpy.maximum(delta, 0), 11, 99), values).round()
    return out


PHYSICAL_BOOST = 4       # points ajoutés aux attributs physiques des rookies (la progression physique est freinée, les vieux étaient surnotés)


def boost_physical(ratings, att_cat, boost=PHYSICAL_BOOST):
    """Relève les attributs physiques applicables (> 10) des prospects ; la note globale est recalculée par l'appelant."""
    out = ratings.copy()
    for a in att_cat[att_cat.Category == "physical"].Attribute:
        if a in out.columns and a not in SIZE_CATS:
            out[a] = numpy.where(out[a] > 10, numpy.clip(out[a] + boost, 11, 99), out[a])
    return out


CLASS_BOOST = 3          # points ajoutés aux attributs techniques et mentaux de toute la classe : trop peu de rookies démarraient (1,5 % des titulaires, NFL ~10 %)


def boost_class(ratings, att_cat, boost=CLASS_BOOST):
    """Relève tous les attributs techniques et mentaux applicables (> 10) des prospects."""
    out = ratings.copy()
    for a, c in zip(att_cat.Attribute, att_cat.Category):
        if c in ("technical", "mental") and a in out.columns and a not in SIZE_CATS:
            out[a] = numpy.where(out[a] > 10, numpy.clip(out[a] + boost, 11, 99), out[a])
    return out


def main():
    full_ratings = pandas.read_csv("Draft/all_prospects_ratings.csv")
    att_cat = pandas.read_csv("Players/attribute_cat.csv", sep = ";")
    for att in att_cat.Attribute:                                              # attribut ajouté après la génération de la classe (ex. long_snapping) : neutre
        if att not in full_ratings.columns:
            full_ratings[att] = 10.0
    full_ratings = boost_class(boost_physical(full_ratings, att_cat), att_cat)
    full_ratings["grade"] = compute_grades(full_ratings, _weights_by_position(pandas.read_csv("Players/Players_weights.csv", sep=";")))
    full_ratings.to_csv("Draft/all_prospects_ratings.csv", index=False)      # lift_potentials relit ce fichier comme niveau actuel
    tech_modifier = 25
    phy_modifier = 10
    mental_modifier = 40
    output_df = full_ratings.copy()
    growth = growth_factors(full_ratings)

    category = dict(zip(reversed(att_cat.Attribute.tolist()), reversed(att_cat.Category.tolist())))
    grown = {att: output_df[att].tolist() for att in att_cat.Attribute}          # colonnes complétées en mémoire, écrites d'un bloc à la fin
    for pos_index, (index,row) in enumerate(output_df.iterrows()):
        g = float(growth[pos_index])
        exp = row['exp']
        exp = exp+1
        for att in att_cat.Attribute:
            
            if row[att] > 10:
                cat = category[att]
                if att not in SIZE_CATS:
                    if cat == 'physical':
                        potential_value = row[att] + round(random.randint(0,int(phy_modifier/exp)) * g)
                    if cat == 'mental':
                        potential_value = row[att] + round(random.randint(0,int(mental_modifier/exp)) * g)
                    if cat == 'technical':
                        potential_value = row[att] + round(random.randint(0,int(tech_modifier/exp)) * g)
                    if potential_value > 99:
                        potential_value = 99 
                    grown[att][pos_index] = potential_value
    for att, values in grown.items():
        output_df[att] = numpy.array(values, dtype=output_df[att].dtype)
    weights_df = pandas.read_csv("Players/Players_weights.csv", sep=";")
    output_df = lift_potentials(output_df, att_cat, _weights_by_position(weights_df))
    output_df = temper_skills(output_df, full_ratings)
    from Draft import legends
    output_df = apply_legend_floors(output_df, att_cat, _weights_by_position(weights_df), legends.potential_floors(output_df["player_id"]))
    output_df["potential_grade"] = compute_grades(output_df, _weights_by_position(weights_df))

    output_df.to_csv("Draft/all_prospects_potentials.csv")
    weights = _weights_by_position(weights_df)
    deflated = deflate_current(full_ratings, att_cat, weights)
    deflated["grade"] = compute_grades(deflated, weights)
    deflated.to_csv("Draft/all_prospects_ratings.csv", index=False)
    