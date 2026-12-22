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
TYPICAL = {"1st": (1, 10, 35), "2nd_short": (2, 2, 43), "2nd_medium": (2, 6, 39), "2nd_long": (2, 10, 35), "3rd_short": (3, 2, 43), "3rd_medium": (3, 6, 39),
           "3rd_long": (3, 10, 35), "4th": (4, 2, 62), "red_zone": (1, 10, 86), "goal_line": (2, 2, 98)}      # down, distance, yard_line : la situation type que le staff prépare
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


def custom_play(team: Optional[str], name: str):
    """Jeu créé par le joueur, retrouvé par son nom (None s'il a été renommé ou supprimé depuis)."""
    from FootballEngine import custom_play as CP, team_settings as TS
    d = next((p for p in TS.get(team).get("custom_plays") or [] if p["name"] == name), None) if team else None
    return CP.from_dict(d) if d else None


def to_call(entry: Dict, team: Optional[str] = None) -> Optional[OffCall]:
    if entry.get("custom"):
        cp = custom_play(team, entry["custom"])
        return None if cp is None else OffCall(cp.personnel, cp.kind, cp.play, None, cp.snap, cp.motion, None, cp)
    return OffCall(entry["personnel"], entry["kind"], entry["play"], entry.get("tag") or None, entry.get("formation") or None, entry.get("motion") or None)


def validate_entry(entry: Dict) -> Dict:
    if entry.get("custom"):                                  # jeu créé par le joueur : seul le nom est noté, le dessin reste celui du playbook
        return {"custom": str(entry["custom"])[:80]}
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


def pick(sheet: Optional[Dict], down: int, distance: int, yard_line: int, rng, team: Optional[str] = None) -> Optional[OffCall]:
    """Jeu tiré (au hasard parmi ceux de la situation la plus précise qui en contient) ou None si la feuille est muette."""
    for key in situation_key(down, distance, yard_line):
        entries = [e for e in (sheet or {}).get(key) or [] if not e.get("custom") or custom_play(team, e["custom"]) is not None]
        if entries:
            return to_call(rng.choice(entries), team)
    return None


class SheetController:
    """Contrôleur du moteur : l'attaque suit la feuille ; tout le reste est laissé à l'IA."""

    def __init__(self, sheet: Dict, team: Optional[str] = None):
        self.sheet, self.team = sheet, team

    def offense_call(self, s, game):
        return pick(self.sheet, s.down, s.distance, s.yard_line, game.rng, self.team)

    def defense_call(self, s, off_personnel, game):
        return None
