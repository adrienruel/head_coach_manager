"""
Réglages d'équipe que le joueur fixe hors match : qui appelle les audibles (« coordinator » | « hc » | « gm »), la feuille d'audibles, le paquet no huddle.
Stockés dans Teams/team_settings.json (par équipe) : ils survivent aux sauvegardes et s'exportent avec le fichier ; une équipe sans réglage garde ceux de son staff.
`apply(sheet)` pose ces réglages sur une équipe chargée (attributs lus par audibles.caller_of / build_sheet et nohuddle.default_package).
"""
import json
import os
from typing import Dict, List, Optional

PATH = "Teams/team_settings.json"
FIELDS = ("audible_by", "audible_sheet", "nh_package", "custom_plays", "custom_formations", "custom_procedures", "custom_concepts", "custom_fronts", "custom_pressures", "custom_coverages", "packages", "preseason_show")
_cache = {"mtime": None, "data": {}}
MAX_CUSTOM = 30                    # formations, procédures
MAX_PLAYS = 60                     # un vrai playbook reprend ses jeux avec plusieurs motions et shifts
MAX_CONCEPTS = 10                  # chacun prend du temps d'entraînement


def load() -> Dict[str, dict]:
    if not os.path.exists(PATH):
        return {}
    m = os.path.getmtime(PATH)
    if _cache["mtime"] != m:
        with open(PATH, encoding="utf-8") as f:
            _cache.update(mtime=m, data=json.load(f))
    return _cache["data"]


def get(team: str) -> dict:
    return dict(load().get(team) or {})


def _write(data: Dict[str, dict]):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, PATH)
    _cache["mtime"] = None


def validate(fields: dict) -> dict:
    """Contrôle les champs reçus ; lève ValueError sur une valeur inconnue. Retourne les champs nettoyés."""
    from FootballEngine import audibles as AU
    from FootballEngine.playbook import COVERAGES, PASS_CONCEPTS, RUN_PLAYS
    out = {}
    if "playbook_choice" in fields:                              # head coach : votre playbook ou celui du coordinateur, par côté
        choice = fields["playbook_choice"]
        if choice is not None:
            from FootballEngine import schemes as SCH
            tables = {"offense": SCH.OFFENSE_SCHEMES, "defense": SCH.DEFENSE_SCHEMES}
            for side, c in choice.items():
                if side not in tables or c.get("from") not in ("HC", "coordinator") or c.get("scheme") not in tables[side]:
                    raise ValueError("Unknown playbook choice.")
        out["playbook_choice"] = choice
    if "playbook_design" in fields:                              # playbooks créés par le joueur (FootballEngine/playbook_design.py)
        designs = fields["playbook_design"]
        if designs is not None:
            from FootballEngine import playbook_design as PD
            designs = {side: PD.clean(side, d) for side, d in designs.items()}
        out["playbook_design"] = designs
    if "audible_by" in fields:
        if fields["audible_by"] is not None and fields["audible_by"] not in AU.CALLERS:
            raise ValueError("Audibles can be called by the coordinator, the head coach or the GM.")
        out["audible_by"] = fields["audible_by"]
    if "audible_sheet" in fields:
        sheet = fields["audible_sheet"]
        if sheet is not None:
            clean = {}
            off = sheet.get("offense")
            if off is not None:
                for r in off:
                    table = PASS_CONCEPTS if r.get("kind") == "pass" else RUN_PLAYS if r.get("kind") == "run" else None
                    if r.get("trigger") not in ("man", "zone", "blitz") or table is None or r.get("play") not in table:
                        raise ValueError(f"Invalid offensive audible: {r}")
                if len(off) > AU.MAX_AUDIBLES["offense"]:
                    raise ValueError(f"A quarterback cannot remember more than {AU.MAX_AUDIBLES['offense']} offensive audibles.")
                clean["offense"] = [{"trigger": r["trigger"], "kind": r["kind"], "play": r["play"]} for r in off]
            dfn = sheet.get("defense")
            if dfn is not None:
                for r in dfn:
                    if r.get("trigger") not in ("run", "pass") or r.get("coverage") not in COVERAGES:
                        raise ValueError(f"Invalid defensive audible: {r}")
                if len(dfn) > 2:
                    raise ValueError("At most 2 defensive audibles.")
                clean["defense"] = [{"trigger": r["trigger"], "coverage": r["coverage"]} for r in dfn]
            sheet = clean
        out["audible_sheet"] = sheet
    if "nh_package" in fields:
        pk = fields["nh_package"]
        if pk is not None:
            from FootballEngine import nohuddle as NH
            if any(p not in PASS_CONCEPTS and p not in RUN_PLAYS for p in pk):
                raise ValueError("Unknown play in the no-huddle package.")
            if len([p for p in pk if p not in NH.BASIC]) > NH.MAX_SIZE:
                raise ValueError(f"The no-huddle package holds at most {NH.MAX_SIZE} plays.")
            pk = list(dict.fromkeys(pk))
        out["nh_package"] = pk
    if "preseason_show" in fields:                               # présaison : cacher son jeu ou le roder (coach_book.HIDE)
        from FootballEngine import coach_book
        if fields["preseason_show"] is not None and fields["preseason_show"] not in coach_book.HIDE:
            raise ValueError("Unknown preseason choice.")
        out["preseason_show"] = fields["preseason_show"]
    if "packages" in fields:                                     # substitutions par formation ou par personnel
        from FootballEngine import substitutions as SUB
        out["packages"] = SUB.clean(fields["packages"])
    if "custom_fronts" in fields:
        fronts = fields["custom_fronts"]
        if fronts:
            from FootballEngine import custom_front as CFR
            fronts = [CFR.clean(f) for f in fronts]
        out["custom_fronts"] = fronts
    if "custom_pressures" in fields:
        pressures = fields["custom_pressures"]
        if pressures:
            from FootballEngine import custom_pressure as CPR
            pressures = [CPR.clean(p) for p in pressures]
        out["custom_pressures"] = pressures
    if "custom_coverages" in fields:
        coverages = fields["custom_coverages"]
        if coverages:
            from FootballEngine import custom_coverage as CCV
            coverages = [CCV.clean(c) for c in coverages]
        out["custom_coverages"] = coverages
    if "custom_concepts" in fields:
        concepts = fields["custom_concepts"]
        if concepts is not None:
            from FootballEngine import custom_concept as CC
            concepts = [CC.clean(c) for c in concepts]
            if len(concepts) > MAX_CONCEPTS:
                raise ValueError(f"A playbook holds at most {MAX_CONCEPTS} custom concepts.")
            if len({c["name"] for c in concepts}) != len(concepts):
                raise ValueError("Two concepts have the same name.")
        out["custom_concepts"] = concepts
    if "custom_plays" in fields:
        plays = fields["custom_plays"]
        if plays is not None:
            from FootballEngine import custom_play as CP
            if len(plays) > MAX_PLAYS:
                raise ValueError(f"A playbook holds at most {MAX_PLAYS} custom plays.")
            clean = []
            for p in plays:
                cp = CP.from_dict(p)
                built = CP.build(cp)
                if not built.legal:
                    raise ValueError("Illegal custom play: " + "; ".join(built.errors))
                clean.append({"name": str(p["name"])[:40], **CP.to_dict(cp), **({"converted": True} if p.get("converted") else {})})      # converti en procédure + concept + tags (play_designer.convert_plays)
            plays = clean
        out["custom_plays"] = plays
    if "custom_formations" in fields:
        forms = fields["custom_formations"]
        if forms is not None:
            from FootballEngine import custom_play as CP
            if len(forms) > MAX_CUSTOM:
                raise ValueError(f"A playbook holds at most {MAX_CUSTOM} custom formations.")
            forms = [CP.clean_formation(f) for f in forms]
        out["custom_formations"] = forms
    if "custom_procedures" in fields:
        procs = fields["custom_procedures"]
        if procs is not None:
            from FootballEngine import custom_play as CP
            if len(procs) > MAX_CUSTOM:
                raise ValueError(f"A playbook holds at most {MAX_CUSTOM} procedures.")
            procs = [CP.clean_procedure(p) for p in procs]
        out["custom_procedures"] = procs
    return out


def update(team: str, fields: dict) -> dict:
    """Enregistre des champs ; une valeur None efface le réglage (retour à ce que décide le staff)."""
    clean = validate(fields)
    data = {t: dict(v) for t, v in load().items()}
    cur = data.setdefault(team, {})
    for k, v in clean.items():
        if v is None:
            cur.pop(k, None)
        else:
            cur[k] = v
    if not cur:
        data.pop(team, None)
    _write(data)
    return get(team)


def apply(sheet) -> None:
    cfg = load().get(getattr(sheet, "name", None)) or {}
    for k in FIELDS:
        if k in cfg:
            setattr(sheet, k, cfg[k])
        elif hasattr(sheet, k):
            try:
                delattr(sheet, k)
            except AttributeError:
                pass
