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
# Places par case. Un match compte environ 25 snaps de 1st down par équipe, 10 de 2nd & long, 8 en zone rouge, 5 de 3rd & long, 1 de 4th down : la feuille suit cette fréquence.
MAX = {"1st": 20, "2nd_short": 8, "2nd_medium": 12, "2nd_long": 15, "3rd_short": 8, "3rd_medium": 10, "3rd_long": 10, "4th": 6, "red_zone": 15, "goal_line": 8}
DEFAULT = {"offense": {"1st": 15, "2nd_short": 5, "2nd_medium": 8, "2nd_long": 10, "3rd_short": 5, "3rd_medium": 6, "3rd_long": 5, "4th": 4, "red_zone": 10, "goal_line": 5},
           "defense": {"1st": 10, "2nd_short": 5, "2nd_medium": 6, "2nd_long": 7, "3rd_short": 5, "3rd_medium": 5, "3rd_long": 6, "4th": 4, "red_zone": 7, "goal_line": 4}}     # ce que le staff écrit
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


CONCEPT = "@"                # appel composé sur la feuille : « @concept|personnel|formation|motion|côté fort|tags|côté|variante|shift|action|protection » (seuls les deux premiers sont obligatoires)
BOOK = "book:"               # concept du livre (« book:smash ») ; sinon le nom d'un concept du joueur
PROCEDURE = "proc:"          # formation : une procédure enregistrée (formation dessinée, shift, motion)
REF_FIELDS = ("concept", "personnel", "formation", "motion", "strength", "tags", "side", "choice", "shift", "action", "protection")


def concept_ref(name: str) -> Dict[str, str]:
    parts = (str(name)[len(CONCEPT):].split("|") + [""] * len(REF_FIELDS))[:len(REF_FIELDS)]
    return dict(zip(REF_FIELDS, parts))


def make_ref(**ref) -> str:
    return CONCEPT + "|".join(str(ref.get(k) or "") for k in REF_FIELDS).rstrip("|")


def parse_tags(text: str) -> Dict[str, str]:
    """« X=fade_option&SL=option » : le tracé demandé à un receveur à la place de son tracé par défaut."""
    return dict(t.split("=", 1) for t in str(text or "").split("&") if "=" in t)


def call_strength(name: str) -> Optional[str]:
    return (concept_ref(name)["strength"] or None) if str(name).startswith(CONCEPT) else None


def _shifted(call: str, setup, personnel: str, own):
    """La mise en place avec le shift appelé ; ValueError avec la raison."""
    from FootballEngine import custom_formation as CF, shifts as SH
    snap, spots, move, shift, shift_call = setup
    if shift:                                   # la procédure a déjà le sien
        return setup
    if call.startswith(SH.FROM):                # la formation appelée est celle d'arrivée : on part d'ailleurs
        start = SH.hide(call, spots)
        at = {s.label: (s.dx, s.dy) for s in start}
        shift = {s.label: (s.dx, s.dy) for s in spots if at[s.label] != (s.dx, s.dy)}
        return snap, start, move, shift, call
    shift = SH.places(call, spots, personnel, snap, own)
    if not shift:
        raise ValueError(f"{SH.label(call)} moves nobody from this formation")
    return snap, spots, move, shift, call


def concept_play(team: Optional[str], name: str, why: Optional[list] = None):
    """
    Le jeu monté à partir d'un appel « procédure + concept + tags » : formation du jeu ou procédure enregistrée (vide : la première formation qui le
    permet), concept du livre ou du joueur lu sur l'alignement au snap, tags posés sur les receveurs libres. None : supprimé, ou impossible avec ces réglages.
    """
    from dataclasses import replace
    from FootballEngine import custom_concept as CC, custom_play as CP, schemes as SCH, team_settings as TS
    from FootballEngine.playbook import FORMATIONS, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS, formation_allowed
    if not team:
        return None
    ref, cfg = concept_ref(name), TS.get(team)
    personnel, formation, motion = ref["personnel"], ref["formation"], ref["motion"]
    concept, play = None, ref["concept"][len(BOOK):]
    if ref["concept"].startswith(BOOK):
        if play not in PASS_CONCEPTS and play not in RUN_PLAYS:
            return None
        kind = "run" if play in RUN_PLAYS else "pass"
    else:
        concept = next((c for c in cfg.get("custom_concepts") or [] if c["name"] == ref["concept"]), None)
        if concept is None:
            return None
        concept = CC.clean(concept)
        play, kind = CC.base_play(concept), "run" if CC.is_run(concept) else "pass"
    if personnel not in OFF_PERSONNEL:
        return None

    if formation.startswith(PROCEDURE):
        drawn = (cfg.get("custom_procedures") or []) + (cfg.get("custom_formations") or [])      # une formation dessinée se joue aussi, sans motion
        proc = next((p for p in drawn if p["name"] == formation[len(PROCEDURE):]), None)
        if proc is None or proc["personnel"] != personnel:
            return None
        base = CP.from_dict({**proc, "play": "deep", "side": "both", "anchor": "snap"})
        setups = [(base.snap, base.spots, base.motion or motion or None, base.shift, base.shift_call)]
    else:
        listed = {} if concept else SCH.play_formations(play)
        order = [formation] if formation else sorted(FORMATIONS, key=lambda f: (-listed.get(f, 0), FORMATIONS[f]["snap"] != "shotgun"))
        setups = ((FORMATIONS[f]["snap"], CP.from_formation(f, personnel), motion or None, {}, "") for f in order if formation_allowed(f, personnel, kind))

    changes, choice = parse_tags(ref["tags"]), int(ref["choice"]) if ref["choice"].isdigit() else 0
    why = [] if why is None else why
    for setup in setups:
        if ref["shift"]:
            try:
                setup = _shifted(ref["shift"], setup, personnel, cfg.get("custom_formations") or [])
            except ValueError as e:
                why.append(str(e))
                continue
        snap, spots, move, shift, shift_call = setup
        if concept:
            sides = [o.side for o in CC.eligibility(concept, CP.moved(spots, shift), personnel, snap).options]
        else:
            sides = ["left", "right", "both"]
        if ref["side"]:
            sides = [ref["side"]] + [x for x in sides if x != ref["side"]]
        for side in dict.fromkeys(sides):
            cp = CP.CustomPlay(play, personnel, snap, spots, side, {}, choice, concept, move, shift, shift_call, "snap", None, ref["action"], ref["protection"])
            built = CP.build(cp)
            if not built.legal:                           # le côté et la formation se choisissent sans les tags : un tag ne déplace jamais le concept
                why += built.errors[:1]
                continue
            if not changes:
                return cp
            tagged = replace(cp, changes=changes)
            return tagged if CP.build(tagged).legal else None
    return None


def custom_play(team: Optional[str], name: str):
    """Jeu créé par le joueur, retrouvé par son nom (None s'il a été renommé ou supprimé depuis), ou concept appelé directement (`CONCEPT`)."""
    from FootballEngine import custom_play as CP, team_settings as TS
    d = next((p for p in TS.get(team).get("custom_plays") or [] if p["name"] == name), None) if team else None
    if d:
        return CP.from_dict(d)
    return concept_play(team, name) if str(name).startswith(CONCEPT) else None


def to_call(entry: Dict, team: Optional[str] = None) -> Optional[OffCall]:
    if entry.get("custom"):
        cp = custom_play(team, entry["custom"])
        return None if cp is None else OffCall(cp.personnel, cp.kind, cp.play, None, cp.snap, cp.motion, None, cp, strength=call_strength(entry["custom"]))
    return OffCall(entry["personnel"], entry["kind"], entry["play"], entry.get("tag") or None, entry.get("formation") or None, entry.get("motion") or None,
                   strength=entry.get("strength") or None)


def validate_entry(entry: Dict) -> Dict:
    if entry.get("custom"):                                  # jeu créé par le joueur : seul le nom est noté, le dessin reste celui du playbook
        return {"custom": str(entry["custom"])[:900]}                    # un tracé ou une motion dessinés tiennent dans le nom de l'appel
    call = OffCall(entry.get("personnel"), entry.get("kind"), entry.get("play"), entry.get("tag") or None, entry.get("formation") or None, entry.get("motion") or None,
                   strength=entry.get("strength") or None)
    validate_off_call(call)
    out = {"personnel": call.personnel, "kind": call.kind, "play": call.play, "tag": call.tag, "formation": call.formation}
    if call.motion:
        out["motion"] = call.motion
    if call.strength:
        out["strength"] = call.strength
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


def pick_def(sheet: Optional[Dict], down: int, distance: int, yard_line: int, off_personnel: str, rng, team: Optional[str] = None, weigh=None) -> Optional[DefCall]:
    """Appel défensif tiré dans la situation la plus précise, avec les poids du coordinateur ; ceux écrits pour ce personnel passent avant ceux qu'il faut adapter. None : le staff décide."""
    for key in situation_key(down, distance, yard_line):
        box = def_box(sheet, key, off_personnel, team)
        if box:
            calls = [_def_call(e) for e in [e for e in box if "adjusted" not in e] or box]
            return rng.choices(calls, weigh(calls) if weigh else None)[0]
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
def ident(entry: Dict, side: str = "offense"):
    """Ce qui fait qu'un appel est le même qu'un autre dans une case : le jeu ; en défense, la couverture, le blitz, le package et le front."""
    if side == "offense":
        return entry.get("custom") or entry.get("play")
    return entry.get("personnel"), entry.get("coverage"), entry.get("blitz") or "none", entry.get("front") or "base"


def validate_sheet(sheet: Optional[Dict]) -> Dict[str, List[Dict]]:
    return _validate(sheet, validate_entry)


def _validate(sheet: Optional[Dict], entry) -> Dict[str, List[Dict]]:
    out: Dict[str, List[Dict]] = {}
    for key, entries in (sheet or {}).items():
        if key not in SITUATIONS:
            raise ValueError(f"Unknown situation: {key}")
        if len(entries or []) > MAX[key]:
            raise ValueError(f"At most {MAX[key]} calls for this situation: {SITUATIONS[key]}.")
        clean = [x for x in (entry(e) for e in entries or []) if x]
        if clean:
            out[key] = clean
    return out


def pick(sheet: Optional[Dict], down: int, distance: int, yard_line: int, rng, team: Optional[str] = None, weigh=None) -> Optional[OffCall]:
    """
    Jeu tiré parmi ceux de la situation la plus précise qui en contient, ou None si la feuille est muette. `weigh(appels)` donne les poids du coordinateur
    (sheet_caller) ; s'il rend None, la case n'a rien pour cette situation et il appelle lui-même. Sans `weigh` : au hasard.
    """
    for key in situation_key(down, distance, yard_line):
        entries = [e for e in (sheet or {}).get(key) or [] if not e.get("custom") or custom_play(team, e["custom"]) is not None]
        if entries:
            calls = [to_call(e, team) for e in entries]
            w = weigh(calls) if weigh else [1.0] * len(calls)
            return rng.choices(calls, w)[0] if w else None
    return None


def coordinator_pick(sheet, s, game, team) -> Optional[OffCall]:
    """L'attaque de `team` suit sa feuille : le coordinateur y choisit selon le score, le chrono et ce que montre la défense."""
    from FootballEngine import sheet_caller
    return pick(sheet, s.down, s.distance, s.yard_line, game.rng, team, lambda calls: sheet_caller.offense_weights(game, team, s, calls))


def ranked_box(sheet, s, game, team, off_personnel=None) -> Optional[Dict]:
    """La case du moment, dans l'ordre où le coordinateur la jouerait (affichage : aucun effet sur le match). `off_personnel` : feuille de défense. None : feuille muette."""
    from FootballEngine import sheet_caller as SC
    for key in situation_key(s.down, s.distance, s.yard_line):
        if off_personnel is None:
            entries = [e for e in (sheet or {}).get(key) or [] if not e.get("custom") or custom_play(team, e["custom"]) is not None]
            w = SC.offense_weights(game, team, s, [to_call(e, team) for e in entries]) if entries else None
        else:
            entries = def_box(sheet, key, off_personnel, team)
            w = SC.defense_weights(game, team, s, off_personnel, [_def_call(e) for e in entries], SC.screen_rng(game, "defense")) if entries else None
            w = w and [x * (0.35 if "adjusted" in e else 1.0) for x, e in zip(w, entries)]
        if entries:
            return {"situation": key, "entries": [entries[i] for i in SC.ranked(w)] if w else entries, "fits": bool(w)}
    return None


class SheetController:
    """Contrôleur du moteur : l'attaque et la défense suivent leur feuille ; tout le reste (et les cases vides) est laissé à l'IA."""

    def __init__(self, sheet: Dict, team: Optional[str] = None, defense: Optional[Dict] = None):
        self.sheet, self.team, self.defense = sheet, team, defense

    def offense_call(self, s, game):
        return coordinator_pick(self.sheet, s, game, self.team or game.offense)

    def defense_call(self, s, off_personnel, game):
        from FootballEngine import sheet_caller
        return pick_def(self.defense, s.down, s.distance, s.yard_line, off_personnel, game.rng, self.team,
                        lambda calls: sheet_caller.defense_weights(game, self.team or game.other(game.offense), s, off_personnel, calls))
