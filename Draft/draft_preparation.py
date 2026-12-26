import numpy
import pandas

HIDDEN_POT_SD = 6.5     # points de potentiel INVISIBLES pour les équipes et les médias, ajoutés à l'arrivée dans la ligue : source des pépites de fin de draft
                        # et des flops de premier tour (en NFL, le tour de draft n'explique qu'en partie qui devient titulaire ; voir Game/league_health.py : starters_r*)


def apply_hidden_potential(prospects, potentials, sd=HIDDEN_POT_SD, rng=None):
    """
    Décale le potentiel réel de chaque prospect d'un écart aléatoire que personne n'a pu voir (le draft board, les médias et l'entry_potential_grade
    ne le connaissent pas). Le potentiel ne descend jamais sous le niveau actuel : un tirage négatif donne un joueur qui plafonne tout de suite (flop).
    """
    from Players.players_progression import compute_grades, _weights_by_position
    rng = rng or numpy.random.default_rng()
    shock = pandas.Series(rng.normal(0.0, sd, len(potentials)), index=potentials["player_id"].values)
    out = potentials.copy()
    current = prospects.drop_duplicates("player_id").set_index("player_id")
    pid = out["player_id"].values
    s = shock.reindex(pid).values
    changed = False
    for att in out.columns:
        if att in current.columns and att not in ("durability", "size", "age", "exp", "grade", "potential_grade") and pandas.api.types.is_numeric_dtype(out[att]):
            now = current[att].reindex(pid).values.astype(float)
            pot = out[att].values.astype(float)
            moved = numpy.where(pot > 10, numpy.clip(numpy.maximum(pot + s, now), 0, 99), pot)
            out[att] = numpy.round(moved, 0)
            changed = True
    if changed and "potential_grade" in out.columns:
        weights = pandas.read_csv("Players/Players_weights.csv", sep=";")
        out["potential_grade"] = compute_grades(out, _weights_by_position(weights))
    return out


def main():
    prospects = pandas.read_csv("Draft/all_prospects_ratings.csv")
    all_players = pandas.read_csv("Players/all_players_ratings.csv")
    potential_prospects = pandas.read_csv("Draft/all_prospects_potentials.csv")
    all_players_potentials = pandas.read_csv("Players/all_players_potentials.csv")




    if "long_snapping" in all_players.columns:
        from Players import st_attributes
        prospects, potential_prospects = st_attributes.fill_prospects(prospects, potential_prospects)

    # Photographie à l'arrivée dans la ligue : sert à repérer plus tard les busts et les gems
    prospects = prospects.copy()
    prospects["entry_grade"] = prospects["grade"]
    prospects["entry_potential_grade"] = prospects["player_id"].map(
        potential_prospects.drop_duplicates("player_id").set_index("player_id")["potential_grade"])
    prospects["entry_age"] = prospects["age"]
    for col in ["dev_coach_cum", "dev_drive_cum", "dev_luck_cum"]:
        prospects[col] = 0.0

    # idempotent : un prospect déjà présent dans la ligue (données d'un ancien instantané, préparation relancée) est remplacé, pas doublé
    all_players = all_players[~all_players["player_id"].isin(prospects["player_id"])]
    all_players_potentials = all_players_potentials[~all_players_potentials["player_id"].isin(prospects["player_id"])]
    final_all_players = pandas.concat([all_players,prospects])
    final_all_potentials = pandas.concat([all_players_potentials, apply_hidden_potential(prospects, potential_prospects)])
    final_all_players = final_all_players.reset_index(drop = True)
    final_all_potentials = final_all_potentials.reset_index(drop = True)


    final_all_players.to_csv("Players/all_players_ratings.csv", index=False)
    final_all_potentials.to_csv("Players/all_players_potentials.csv", index=False)