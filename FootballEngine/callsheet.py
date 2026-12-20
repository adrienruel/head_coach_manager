"""
Play calling sheet : les jeux que l'équipe appelle d'avance pour chaque situation (down & distance, zone de rouge, ligne de but).
En match, la feuille pilote l'attaque de base ; quand une situation n'a aucun jeu, l'IA du staff décide. Un bouton du match en direct
permet de passer en mode « script » (appel à la main) puis de revenir à la feuille.
"""
from typing import Dict, List, Optional

from FootballEngine.ai import OffCall, validate_off_call

SITUATIONS: Dict[str, str] = {
    "1st": "1st down",
    "2nd_short": "2nd & short (1-3)", "2nd_medium": "2nd & medium (4-7)", "2nd_long": "2nd & long (8+)",
    "3rd_short": "3rd & short (1-3)", "3rd_medium": "3rd & medium (4-7)", "3rd_long": "3rd & long (8+)",
    "4th": "4th down",
    "red_zone": "Red zone (last 20 yards)", "goal_line": "Goal line (last 3 yards)",
}
MAX_PER_SITUATION = 6
RED_ZONE_LINE, GOAL_LINE = 80, 97          # yard_line = distance parcourue depuis son propre but


def situation_key(down: int, distance: int, yard_line: int, available=None) -> List[str]:
    """Situations qui s'appliquent, de la plus précise à la plus générale (ligne de but > zone de rouge > down & distance)."""
    d = "short" if distance <= 3 else "medium" if distance <= 7 else "long"
    base = "1st" if down == 1 else "4th" if down >= 4 else f"{down}_{d}".replace("2_", "2nd_").replace("3_", "3rd_")
    keys = []
    if yard_line >= GOAL_LINE:
        keys.append("goal_line")
    if yard_line >= RED_ZONE_LINE:
        keys.append("red_zone")
    keys.append(base)
    return keys


def validate_entry(entry: Dict) -> Dict:
    call = OffCall(entry.get("personnel"), entry.get("kind"), entry.get("play"), entry.get("tag") or None, entry.get("formation") or None, entry.get("motion") or None)
    validate_off_call(call)
    out = {"personnel": call.personnel, "kind": call.kind, "play": call.play, "tag": call.tag, "formation": call.formation}
    if call.motion:
        out["motion"] = call.motion
    return out


def validate_sheet(sheet: Optional[Dict]) -> Dict[str, List[Dict]]:
    out: Dict[str, List[Dict]] = {}
    for key, entries in (sheet or {}).items():
        if key not in SITUATIONS:
            raise ValueError(f"Unknown situation: {key}")
        if len(entries or []) > MAX_PER_SITUATION:
            raise ValueError(f"At most {MAX_PER_SITUATION} plays by situation.")
        clean = [validate_entry(e) for e in entries or []]
        if clean:
            out[key] = clean
    return out


def pick(sheet: Optional[Dict], down: int, distance: int, yard_line: int, rng) -> Optional[OffCall]:
    """Jeu tiré (au hasard parmi ceux de la situation la plus précise qui en contient) ou None si la feuille est muette."""
    for key in situation_key(down, distance, yard_line):
        entries = (sheet or {}).get(key)
        if entries:
            e = rng.choice(entries)
            return OffCall(e["personnel"], e["kind"], e["play"], e.get("tag") or None, e.get("formation") or None, e.get("motion") or None)
    return None


class SheetController:
    """Contrôleur du moteur : l'attaque suit la feuille ; tout le reste est laissé à l'IA."""

    def __init__(self, sheet: Dict):
        self.sheet = sheet

    def offense_call(self, s, game):
        return pick(self.sheet, s.down, s.distance, s.yard_line, game.rng)

    def defense_call(self, s, off_personnel, game):
        return None
