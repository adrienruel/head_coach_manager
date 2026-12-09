"""
Focus de progression d'intersaison, ouvert à tous vos joueurs. Cinq réglages :
  auto      (défaut, comme les équipes IA) : le staff oriente le joueur vers la catégorie où il a le plus de marge (physique si le déclin guette) ;
            effet modeste (x1,25 sur la catégorie visée, x0,9 sur les autres, déclin x0,8) ;
  physical / technical / mental : toute l'intersaison sur une catégorie : x1,5 sur la catégorie, x0,75 sur les autres, déclin de la catégorie x0,6 ;
  balanced  : progression équilibrée, x1,1 partout et déclin x0,9.
Le choix se fait avant la progression (fin de saison) et vaut pour une intersaison (save["dev_focus"] ; retour à auto ensuite).
"""
import pandas as pd

from Game.core import write_save

FOCI = {"auto": "Auto", "physical": "Physique", "technical": "Technique", "mental": "Mental", "balanced": "Équilibré"}
DEFAULT = "auto"


def _mine(save, player_id):
    rt = pd.read_csv("Rosters/roster_table.csv")
    return bool(((rt["player"] == player_id) & (rt["team"] == save["team_index"])).any())


def view(save):
    return {"focus": dict(save.get("dev_focus") or {}), "options": FOCI, "default": DEFAULT}


def set_focus(save, player_id, focus):
    """focus : auto / physical / technical / mental / balanced (auto = retire le réglage)."""
    return set_many(save, [player_id], focus)


def _position_of(player_id):
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    row = ratings[ratings["player_id"] == player_id]
    return row.iloc[0]["position"] if len(row) else None


def set_many(save, player_ids, focus):
    focus = focus or DEFAULT
    if focus not in FOCI:
        raise ValueError("Focus inconnu.")
    from Game import modes
    allowed = None
    if modes.mode_of(save) == "career":                                                      # coordinateur : il ne développe que son côté du ballon
        from Game import oc_career
        allowed = oc_career.controlled_positions(save)
    current = dict(save.get("dev_focus") or {})
    for pid in player_ids:
        if not _mine(save, pid):
            raise ValueError("Ce joueur n'est pas dans votre effectif.")
        if allowed is not None and _position_of(pid) not in allowed:
            raise ValueError("Mode Carrière : vous ne dirigez que le développement des joueurs de votre côté du ballon.")
        if focus == DEFAULT:
            current.pop(pid, None)
        else:
            current[pid] = focus
    save["dev_focus"] = current
    write_save(save)
    return view(save)


def take(save):
    """Focus à appliquer à la progression ; ne garde que les joueurs encore dans l'effectif. La liste est ensuite vidée (une intersaison)."""
    chosen = dict(save.get("dev_focus") or {})
    if not chosen:
        return {}
    rt = pd.read_csv("Rosters/roster_table.csv")
    still = set(rt[rt["team"] == save.get("team_index")]["player"])
    return {p: f for p, f in chosen.items() if p in still}


def clear(save):
    if save.pop("dev_focus", None):
        write_save(save)
