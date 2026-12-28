"""
Substitutions par package, choisies par l'utilisateur : sur telle formation (ou tel personnel), tel joueur prend telle place.
`team.packages` = {"offense": {clé: {place: identifiant}}, "defense": {...}} ; clé : une formation (FORMATIONS[...]["set"], ex. "trips"), ou un personnel
("p:12", "p:nickel"). La formation l'emporte sur le personnel. Une équipe sans réglage (toutes les équipes de l'IA) n'est jamais touchée.

Le joueur choisi entre s'il n'est ni blessé ni à bout de forces (sinon le staff garde son homme). S'il est déjà sur le terrain, les deux échangent leur place.
N'importe quel joueur peut prendre n'importe quelle place (sauf K, P, LS) : hors de son poste il joue avec ses propres attributs ; sur la ligne et dans le front, hors de son rôle il perd des points comme d'habitude.
"""
from typing import Dict, List, Optional

from FootballEngine.playbook import DEF_PERSONNEL, FORMATIONS, OFF_PERSONNEL

NEVER = ("K", "P", "LS")                  # le botteur et le long snapper ne remplacent personne
OL = ("LT", "LG", "C", "RG", "RT")
OFFENSE = ("QB", "RB", "RB2", "WR1", "WR2", "WR3", "WR4", "TE1", "TE2", "TE3") + OL
DEFENSE = tuple(f"DL{i}" for i in range(1, 5)) + tuple(f"LB{i}" for i in range(1, 5)) + tuple(f"CB{i}" for i in range(1, 5)) + ("S1", "S2")
# postes proposés d'abord pour chaque place ; n'importe quel autre joueur du groupe offensif ou défensif peut aussi s'y placer (« Other »)
ALLOWED = {"QB": ("QB", "WR", "RB", "TE"), "RB": ("RB", "FB", "WR", "TE"), "RB2": ("FB", "RB", "TE", "OL", "DL", "LB", "WR"), "WR": ("WR", "TE", "RB", "CB"), "TE": ("TE", "FB", "OL", "WR", "DL", "RB", "LB"),
           "OL": ("OL", "TE", "DL"), "DL": ("DL", "LB", "OL"), "LB": ("LB", "S", "DL"), "CB": ("CB", "S", "WR"), "S": ("S", "CB", "LB")}


def _slot(slot: str):
    """Place -> (liste de l'unité, rang)."""
    if slot in OL:
        return "ol", OL.index(slot)
    if slot == "OL6":
        return "ol", 5
    if slot == "QB":
        return "qb", 0
    if slot in ("RB", "RB2"):
        return "rbs", 0 if slot == "RB" else 1
    name, i = slot[:-1], int(slot[-1]) - 1
    return {"WR": "wrs", "TE": "tes", "DL": "dl", "LB": "lb", "CB": "cb", "S": "s"}[name], i


def allowed(slot: str):
    return ALLOWED["OL" if slot in OL or slot == "OL6" else slot if slot in ("QB", "RB", "RB2") else slot[:-1]]


def own_formations(team_name: str) -> Dict[str, dict]:
    """Les formations dessinées par le joueur (enregistrées, ou d'un jeu perso) : {clé « my:... »: {"label", "personnel"}}. Alignées comme une formation du jeu, elles en gardent la clé."""
    from FootballEngine import custom_play as CP, looks as LK, team_settings as TS
    cfg, out = TS.get(team_name), {}
    for p in (cfg.get("custom_formations") or []) + (cfg.get("custom_plays") or []):
        try:
            spots = LK._spots(CP.moved(tuple(CP.CF.Spot(str(a), str(b), float(c), float(d)) for a, b, c, d in p["spots"]), p.get("shift")))
            out.setdefault(LK.own_id(p["snap"], spots), {"label": p["name"], "personnel": p["personnel"]})
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _own_key(key: str) -> bool:
    return key.startswith("my:") and len(key) == 11 and key[3:].isalnum()


def keys(side: str) -> Dict[str, str]:
    """Packages réglables d'un côté du ballon : {clé: libellé}."""
    if side == "defense":
        return {f"p:{k}": k for k in DEF_PERSONNEL}
    out = {f"p:{k}": f"{k} personnel ({p.rb} RB, {p.te} TE, {p.wr} WR{', 6 OL' if p.ol > 5 else ', tackle-eligible' if p.tackle else ''})" for k, p in OFF_PERSONNEL.items()}
    for f in FORMATIONS.values():
        out.setdefault(f["set"], f["set_label"])
    return out


def slots(side: str, key: str) -> List[str]:
    """Places qui existent dans ce package (toutes celles possibles pour une formation, dont le personnel varie)."""
    if side == "defense":
        p = DEF_PERSONNEL[key[2:]]
        n = {"DL": p.dl, "LB": p.lb, "CB": p.cb, "S": p.s}
        return [s for s in DEFENSE if int(s[-1]) <= n[s[:-1]]]
    if _own_key(key):                                       # le personnel d'une formation du joueur est connu de l'écran, pas de la clé
        return list(OFFENSE)
    if key.startswith("p:"):
        p = OFF_PERSONNEL[key[2:]]
        n = {"RB": 1 if p.rb else 0, "RB2": 2 if p.rb > 1 else 0, "WR": p.wr, "TE": p.te}
        return [s for s in OFFENSE if s in OL or s == "QB" or (s in ("RB", "RB2") and n[s]) or (s[:2] in ("WR", "TE") and int(s[-1]) <= n[s[:2]])] + (["OL6"] if p.ol > 5 else [])
    f = [x for x in FORMATIONS.values() if x["set"] == key]
    rb = max(x.get("max_rb", 2) for x in f)
    return [s for s in OFFENSE if (s != "RB2" or rb > 1) and (key != "empty" or s != "RB2")]


def clean(packages: Optional[dict]) -> Optional[dict]:
    """Contrôle un réglage reçu ; ValueError sur une clé ou une place inconnue. Vide -> None."""
    out = {}
    for side in ("offense", "defense"):
        for key, row in ((packages or {}).get(side) or {}).items():
            if key not in keys(side) and not (side == "offense" and _own_key(key)):
                raise ValueError(f"Unknown package: {key}")
            for slot, pid in (row or {}).items():
                if slot not in slots(side, key):
                    raise ValueError(f"This spot does not exist in {keys(side).get(key, 'this formation')}: {slot}")
                if pid:
                    if pid in out.get(side, {}).get(key, {}).values():
                        raise ValueError("The same player cannot fill two spots.")
                    out.setdefault(side, {}).setdefault(key, {})[slot] = str(pid)
    return out or None


def _ready(p) -> bool:
    return not p.out and not p.resting


def _swap(team, unit, row: Dict[str, str]) -> List[str]:
    everyone = {p.id: p for lst in team.players.values() for p in lst}
    done = []
    for slot, pid in row.items():
        attr, i = _slot(slot)
        p = everyone.get(pid)
        if p is None or not _ready(p) or p.position in NEVER:
            continue
        cur = [unit.qb] if attr == "qb" else getattr(unit, attr)
        if i >= len(cur) or cur[i] is p:
            continue
        old = cur[i]
        for a in ("qb", "ol", "rbs", "tes", "wrs", "dl", "lb", "cb", "s"):           # déjà sur le terrain : ils échangent
            lst = getattr(unit, a, None)
            if lst is p:
                setattr(unit, a, old)
            elif isinstance(lst, list) and any(x is p for x in lst):
                lst[next(j for j, x in enumerate(lst) if x is p)] = old
        if attr == "qb":
            unit.qb = p
        else:
            cur[i] = p
        done.append(slot)
    return done


def apply(team, unit, side: str, personnel: str, formation: Optional[str] = None, custom=None) -> List[str]:
    """Pose les substitutions de l'équipe sur l'unité déjà composée. Retourne les places changées ([] sans réglage)."""
    table = (getattr(team, "packages", None) or {}).get(side)
    if not table:
        return []
    row = dict(table.get(f"p:{personnel}") or {})
    if custom is not None:                                  # jeu dessiné : c'est l'alignement qui compte, pas le snap
        from FootballEngine import looks as LK
        formation = LK.formation_id(formation, custom)
    special = table.get(FORMATIONS[formation]["set"] if formation in FORMATIONS else formation) if formation else None
    if special:
        row = {s: v for s, v in row.items() if v not in special.values()}
        row.update(special)
    if not row:
        return []
    done = _swap(team, unit, row)
    if done:
        from FootballEngine import resolve as R
        if side == "offense":
            R._place(unit.ol, "OL")
        else:
            for lst, pos in ((unit.dl, "DL"), (unit.lb, "LB"), (unit.s, "S")):
                R._place(lst, pos)
    return done


def view(team, side_open=("offense", "defense"), numbers=None) -> dict:
    """Ce que l'écran des compositions montre : l'ordre de chaque poste (énergie, blessure) et les packages réglables."""
    numbers = numbers or {}
    pos_of = {"offense": ("QB", "RB", "FB", "WR", "TE", "OL"), "defense": ("DL", "LB", "CB", "S")}
    names = lambda p: {"id": p.id, "name": p.name, "pos": p.position, "role": p.role or "", "num": numbers.get(p.id), "grade": round(p.grade), "energy": round(getattr(p, "energy", 100.0)),       # noqa: E731
                       "resting": bool(getattr(p, "resting", False)), "out": bool(getattr(p, "out", False))}
    own = own_formations(team.name) if "offense" in side_open else {}
    mine = [{"key": k, "label": f["label"], "own": True, "slots": [{"slot": s, "from": list(allowed(s))} for s in slots("offense", f"p:{f['personnel']}")]} for k, f in own.items()]
    return {"sides": {side: {"positions": {pos: [names(p) for p in team.players.get(pos, [])] for pos in pos_of[side]},
                             "packages": [{"key": k, "label": lab, "slots": [{"slot": s, "from": list(allowed(s))} for s in slots(side, k)]} for k, lab in keys(side).items()] + (mine if side == "offense" else []),
                             "set": (getattr(team, "packages", None) or {}).get(side) or {}} for side in side_open}}
