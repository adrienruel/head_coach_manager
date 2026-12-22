"""
Play calling sheet : les jeux que l'équipe appelle d'avance pour chaque situation (down & distance, zone de rouge, ligne de but). Il y en a une par côté du ballon.
En match, la feuille pilote l'attaque de base ; quand une situation n'a aucun jeu, l'IA du staff décide. Un bouton du match en direct
permet de passer en mode « script » (appel à la main) puis de revenir à la feuille.
"""
from typing import Dict, List, Optional

from FootballEngine.ai import DefCall, OffCall, validate_def_call, validate_off_call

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


# ----------------------------------------------------------------------------- côté défense
LIGHT, HEAVY = ("nickel", "dime", "3-3-5"), ("4-3", "3-4")
CUSTOM = "custom:"


def def_register(team: Optional[str]) -> Dict[str, Dict]:
    """Inscrit les fronts, pressions et couvertures créés par le joueur (sans quoi un appel qui les cite serait refusé) : {champ: {nom: identifiant du moment}}."""
    if not team:
        return {"front": {}, "blitz": {}, "coverage": {}}
    from FootballEngine import custom_coverage as CCV, custom_front as CF, custom_pressure as CPR, team_settings as TS
    mine = TS.get(team)
    return {"front": {d["name"]: CF.front_id(d) for d in mine.get("custom_fronts") or []},
            "blitz": {d["name"]: CPR.pressure_id(d) for d in mine.get("custom_pressures") or []},
            "coverage": {d["name"]: CCV.coverage_id(d) for d in mine.get("custom_coverages") or []}}


def def_refresh(entry: Dict, mine: Dict[str, Dict]) -> Optional[Dict]:
    """L'appel avec vos créations dans leur version du moment (retrouvées par leur nom) ; None si l'une d'elles a été supprimée."""
    out = dict(entry)
    for field in ("front", "blitz", "coverage"):
        v = out.get(field)
        if v and str(v).startswith(CUSTOM):
            out[field] = mine[field].get(str(v)[len(CUSTOM):].rsplit(":", 1)[0])
            if out[field] is None:
                return None
    return out


def _def_call(e: Dict) -> DefCall:
    tags = (list(e.get("tags") or []) + [None, None])[:2]
    return DefCall(e.get("personnel"), e.get("coverage"), e.get("blitz") or "none", (tags[0] or None, tags[1] or None), bool(e.get("press")),
                   front=e.get("front") or None, show=bool(e.get("show")))


def validate_def_entry(entry: Dict) -> Dict:
    c = _def_call(entry)
    validate_def_call(c)
    return {"personnel": c.personnel, "coverage": c.coverage, "blitz": c.blitz, "front": c.front, "tags": list(c.tags), "press": c.press, "show": c.show}


def personnel_fits(personnel: str, off_personnel: Optional[str]) -> bool:
    """Le package tient-il face au personnel adverse ? Trois receveurs : tout passe ; quatre (ou deux backs et trois receveurs) : il faut des DB ; deux ou moins : il faut du poids."""
    from FootballEngine.playbook import OFF_PERSONNEL
    p = OFF_PERSONNEL.get(off_personnel)
    if p is None:
        return True
    if p.wr >= 4 or (p.wr == 3 and p.te == 0):
        return personnel in LIGHT
    return personnel in HEAVY if p.wr <= 2 else True


def match_personnel(entry: Dict, off_personnel: Optional[str], base: str = "4-3") -> Optional[Dict]:
    """Même appel, avec les bons joueurs sur le terrain ; None si une création du joueur n'existe que dans son package."""
    from FootballEngine.playbook import front_allowed
    if personnel_fits(entry["personnel"], off_personnel):
        return entry
    if any(str(entry.get(k) or "").startswith(CUSTOM) for k in ("blitz", "coverage")):
        return None
    pers = "nickel" if personnel_fits("nickel", off_personnel) else base
    front = entry.get("front")
    return {**entry, "personnel": pers, "front": front if front and front_allowed(front, pers) else None, "adjusted": entry["personnel"]}


def def_box(sheet: Optional[Dict], key: str, off_personnel: Optional[str], team: Optional[str] = None) -> List[Dict]:
    """Les appels de la case jouables face à ce personnel (`adjusted` : package d'origine quand le staff en a changé)."""
    entries = (sheet or {}).get(key) or []
    if not entries:
        return []
    mine = def_register(team)
    base = "3-4" if any(e.get("personnel") == "3-4" for es in sheet.values() for e in es) and not any(e.get("personnel") == "4-3" for es in sheet.values() for e in es) else "4-3"
    fresh = [e for e in (def_refresh(e, mine) for e in entries) if e]
    return [e for e in (match_personnel(e, off_personnel, base) for e in fresh) if e]


def pick_def(sheet: Optional[Dict], down: int, distance: int, yard_line: int, off_personnel: str, rng, team: Optional[str] = None) -> Optional[DefCall]:
    """Appel défensif tiré dans la situation la plus précise ; ceux écrits pour ce personnel passent avant ceux qu'il faut adapter. None : le staff décide."""
    for key in situation_key(down, distance, yard_line):
        box = def_box(sheet, key, off_personnel, team)
        if box:
            return _def_call(rng.choice([e for e in box if "adjusted" not in e] or box))
    return None


def def_keys(sheet: Optional[Dict], team: Optional[str] = None) -> List[str]:
    """Clés de maîtrise que la feuille fait travailler : « front:... », « cov:... », « blitz:... »."""
    mine, keys = def_register(team) if sheet else {}, []
    for entries in (sheet or {}).values():
        for e in entries:
            e = def_refresh(e, mine)
            if e:
                keys += [f"front:{e.get('front') or 'base'}", f"cov:{e['coverage']}"] + ([f"blitz:{e['blitz']}"] if (e.get("blitz") or "none") != "none" else [])
    return list(dict.fromkeys(keys))


def validate_def_sheet(sheet: Optional[Dict], team: Optional[str] = None) -> Dict[str, List[Dict]]:
    mine = def_register(team)
    return _validate(sheet, lambda e: validate_def_entry(x) if (x := def_refresh(e, mine)) else None)


# ----------------------------------------------------------------------------- les deux feuilles
def validate_sheet(sheet: Optional[Dict]) -> Dict[str, List[Dict]]:
    return _validate(sheet, validate_entry)


def _validate(sheet: Optional[Dict], entry) -> Dict[str, List[Dict]]:
    out: Dict[str, List[Dict]] = {}
    for key, entries in (sheet or {}).items():
        if key not in SITUATIONS:
            raise ValueError(f"Unknown situation: {key}")
        if len(entries or []) > MAX_PER_SITUATION:
            raise ValueError(f"At most {MAX_PER_SITUATION} plays by situation.")
        clean = [x for x in (entry(e) for e in entries or []) if x]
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
    """Contrôleur du moteur : l'attaque et la défense suivent leur feuille ; tout le reste (et les cases vides) est laissé à l'IA."""

    def __init__(self, sheet: Dict, team: Optional[str] = None, defense: Optional[Dict] = None):
        self.sheet, self.team, self.defense = sheet, team, defense

    def offense_call(self, s, game):
        return pick(self.sheet, s.down, s.distance, s.yard_line, game.rng, self.team)

    def defense_call(self, s, off_personnel, game):
        return pick_def(self.defense, s.down, s.distance, s.yard_line, off_personnel, game.rng, self.team)
