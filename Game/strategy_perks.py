"""
Arbres de stratégie du head coach (Game/skill_tree.py : Offensive Strategist et Defensive Strategist) -> ce que le moteur lit.

Le moteur (FootballEngine) ne connaît pas la sauvegarde : ce module écrit `Games/<année>/strategy_perks.json` ({équipe: [perks]}) et `adapter.build_plans` les met sur le
plan de chaque équipe (`Plan.perks`, lus par `gameplan.focus_factor` et `gameplan.mind`).

  off_mind / def_mind     la racine : le plan de ce côté vaut 15 % de plus
  off_good / def_good     Motion Man / Disguise : une bonne lecture vaut 30 % de plus
  off_safe / def_safe     Film Room / Tendency Board : une mauvaise lecture coûte moitié moins
  off_master / def_master le sommet : une bonne lecture vaut encore 25 % de plus

Vous : les cases que vous possédez. L'IA : la racine seulement (son head coach l'a ou non, comme ses autres compétences).
"""
import json
import os

from Game import skill_tree as T
from Game import special_skills as K

ROOTS = {"off_mind": ("off", {"motion_man": "off_good", "film_room": "off_safe", "off_master": "off_master"}),
         "def_mind": ("def", {"disguise": "def_good", "tendency_board": "def_safe", "def_master": "def_master"})}


def perks_of(save):
    """{équipe: [perks]} de la ligue pour cette sauvegarde : l'IA par sa racine, votre équipe par vos racines et vos cases."""
    out = {}
    if not K.enabled(save):
        return out
    teams = K._ai_teams()
    for team in teams:
        got = [f"{ROOTS[r][0]}_mind" for r in ROOTS if K.ai_has(save, team, r, teams)]
        if got:
            out[team] = got
    mine = save.get("team")
    if mine and "hc" in K.roles(save):                              # vous dirigez cette équipe : ce sont vos arbres, pas ceux de son coach IA
        out.pop(mine, None)
        got = []
        for root, (side, nodes) in ROOTS.items():
            if K.has(save, root):
                got.append(f"{side}_mind")
                got += [perk for node, perk in nodes.items() if T.owns(save, node)]
        if got:
            out[mine] = got
    return out


def refresh(save):
    """Écrit le fichier de l'année en cours (appelé à l'achat d'une case, au début d'un match et d'une semaine simulée)."""
    year = save.get("year")
    if year is None:
        return {}
    perks = perks_of(save)
    os.makedirs(f"Games/{year}", exist_ok=True)
    with open(f"Games/{year}/strategy_perks.json", "w", encoding="utf-8") as f:
        json.dump(perks, f, ensure_ascii=False)
    return perks
