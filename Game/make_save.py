"""
Génère une sauvegarde (preset « save ») jouable à partir d'une semaine donnée de la saison.

    python -m Game.make_save [semaine] [équipe] [nom] [old|new]

Démarre une partie sur le template par défaut avec l'équipe choisie (la première par défaut), joue l'intersaison
automatiquement (re-signatures, free agency, draft, effectif) puis les `semaine` premières semaines, et enregistre le résultat.
La sauvegarde apparaît dans la liste des parties à charger.
"""
import sys

from Game import lifecycle


def main(week=3, team=None, label=None, engine=None):
    progress = print
    lifecycle.new_game(team or lifecycle.teams_info()["Team"].iloc[0], progress, lifecycle.default_template())
    if engine in ("old", "new"):
        save = lifecycle.load_save()
        save["match_engine"] = engine
        lifecycle.write_save(save)
    lifecycle.fast_forward_to_week(int(week), progress)
    save = lifecycle.load_save()
    meta = lifecycle.preset_save(save, label or f"{save['team']} {save['year']} - après la semaine {week}")
    print("Sauvegarde créée :", meta["name"])
    return meta


if __name__ == "__main__":
    a = sys.argv[1:]
    main(int(a[0]) if a else 3, a[1] if len(a) > 1 else None, a[2] if len(a) > 2 else None, a[3] if len(a) > 3 else None)
