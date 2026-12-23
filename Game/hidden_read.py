"""
Traits cachés d'un joueur lus par vos scouts : constance, sang-froid, leadership, sensibilité (le drive a sa propre lecture, Teams.scouting.perceived_drive).

Valeur lue = vraie valeur + erreur persistante (propre à l'équipe et au joueur), proportionnelle à la note « <poste>_mental » du scout (Teams.scouting.scout_scale),
réduite pour vos joueurs (vous les voyez tous les jours) et par les séances de scouting. Même erreur à chaque ouverture de la fiche.
"""
import zlib

import numpy as np

from FootballEngine import knowledge as KN
from Teams.scouting import MENTAL_MIN_FACTOR, scout_scale

SD = {"consistency": 12.0, "clutch": 13.0, "leadership": 14.0, "sensitivity": 16.0}        # erreur type avec un scout de niveau 5 sur un joueur extérieur
CUTS = {"consistency": (76, 58, 40), "clutch": (68, 52, 36), "leadership": (90, 74, 54), "sensitivity": (80, 62, 42)}
LABELS = ("Exceptional", "High", "Medium", "Weak")


def _label(trait, value):
    cuts = CUTS[trait]
    return LABELS[0] if value >= cuts[0] else LABELS[1] if value >= cuts[1] else LABELS[2] if value >= cuts[2] else LABELS[3]


def _z(team, player_id, trait):
    return float(np.random.default_rng(zlib.crc32(f"hid-{trait}-{team}-{player_id}".encode())).normal())


def estimate(team, player_id, scout_level, exp=0.0, own=False, seen=1.0):
    """{trait: {"value", "label", "margin"}} : lecture par `team` ; margin = erreur type de la lecture (en points)."""
    true = dict(zip(("consistency", "clutch"), KN.hidden_traits(player_id)))
    true["leadership"] = KN.leadership(player_id, exp)
    true["sensitivity"] = KN.sensitivity(player_id)
    factor = scout_scale(scout_level) * (0.6 if own else 1.0) * max(float(seen), MENTAL_MIN_FACTOR)
    out = {}
    for trait, value in true.items():
        margin = SD[trait] * factor
        read = float(np.clip(value + margin * _z(team, player_id, trait), 5, 99))
        out[trait] = {"value": int(round(read)), "label": _label(trait, read), "margin": int(round(margin))}
    return out
