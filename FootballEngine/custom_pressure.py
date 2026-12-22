"""
Système de pression créé par le joueur : de 0 à 11 rushers, pris n'importe où dans son personnel. Chacun a un chemin (droit sur le QB ou par un
trou, des chemins croisés font un stunt) et un départ (au snap ou retardé). Tous les autres jouent la couverture appelée, linemen compris.

La pression porte aussi le run fit (FootballEngine/run_fit) : contre la course, chaque joueur qui ne rushe pas par un trou a un ou deux trous (fort ou
faible), une technique (penetrate, control, scrape...) ou « roam » ; un rusher tient le trou de son chemin.

Aucun bonus ni malus : le moteur 2D joue les hommes là où on les envoie. La pression part à 0 (knowledge.unworked), compensée pour la ligne par sa
technique (un trou, ou stunt si elle change de trou) et pour les autres rushers par leur blitz du livre (LB, corner, safety).
"""
import hashlib
import json
from typing import List

from FootballEngine import assignments as AS, custom_front as CF, run_fit as RF
from FootballEngine.playbook import Blitz, CUSTOM_BLITZES, CUSTOM_PRESSURES, DEF_PERSONNEL

PREFIX = "custom:"
MAX_PRESSURES = 10
GAPS = {"a": 0.75, "b": 2.25, "c": 3.9, "wide": 7.0}
PATHS = {"free": "Straight at the quarterback", **{f"{g}_{s}": f"{'Wide' if g == 'wide' else g.upper() + ' gap'}, offense {s}"
                                                  for s in ("left", "right") for g in GAPS}}
TIMINGS = {"snap": "At the snap", "delayed": "Delayed"}
DELAY = 0.8          # secondes d'attente d'un départ retardé


def slots(personnel: str) -> List[str]:
    """Les onze places du personnel : dl1.., lb1.., cb1.., s1.. (les linemen sont rangés de la droite à la gauche de l'attaque)."""
    p = DEF_PERSONNEL[personnel]
    return [f"{g}{i + 1}" for g, n in (("dl", p.dl), ("lb", p.lb), ("cb", p.cb), ("s", p.s)) for i in range(n)]


def positions(personnel: str) -> List[list]:
    """Places dessinées dans l'éditeur : [[place, groupe, dx, dy]]."""
    out = [[s[0].lower(), s[1], s[2], s[3]] for s in CF.start(personnel)]
    p = DEF_PERSONNEL[personnel]
    out += [[f"cb{i + 1}", "CB", 6.0, y] for i, y in enumerate((15.0, -15.0, 9.5, -9.5)[:p.cb])]
    out += [[f"s{i + 1}", "S", 11.0, y] for i, y in enumerate((5.0, -5.0)[:p.s])]
    return out


def default_rushers(personnel: str) -> List[dict]:
    return [{"who": f"dl{i + 1}", "path": "free", "timing": "snap"} for i in range(DEF_PERSONNEL[personnel].dl)]


def clean(d: dict) -> dict:
    if not isinstance(d, dict):
        raise ValueError("Invalid pressure.")
    name = str(d.get("name") or "").strip()[:30]
    if not name or ":" in name:
        raise ValueError("Give your pressure a name (without ':').")
    personnel = str(d.get("personnel"))
    if personnel not in DEF_PERSONNEL:
        raise ValueError(f"Unknown personnel: {personnel}")
    order = slots(personnel)
    rushers = [{"who": str(r.get("who")), "path": str(r.get("path") or "free"), "timing": str(r.get("timing") or "snap")} for r in d.get("rushers") or []]
    for r in rushers:
        if r["who"] not in order or r["path"] not in PATHS or r["timing"] not in TIMINGS:
            raise ValueError(f"Invalid rusher: {r['who']} {r['path']} {r['timing']}")
    if len({r["who"] for r in rushers}) != len(rushers):
        raise ValueError("A player can only rush once.")
    out = {"name": name, "personnel": personnel, "rushers": sorted(rushers, key=lambda r: order.index(r["who"]))}
    run = RF.clean(d.get("run"), personnel, rushing={r["who"] for r in rushers if r["path"] != "free"})
    if run:
        out["run"] = run
    return out


def stunts(d: dict) -> bool:
    """La ligne croise quand un lineman vise le trou d'un autre côté de sa place."""
    spots = {s[0]: s[3] for s in positions(d["personnel"])}
    for r in d["rushers"]:
        if r["who"].startswith("dl") and r["path"] != "free":
            gap, side = r["path"].rsplit("_", 1)
            if abs(spots[r["who"]] - GAPS[gap] * (1 if side == "left" else -1)) > 2.0:
                return True
    return False


def pressure_id(d: dict) -> str:
    """Identifiant joué en match (clé « blitz:<id> ») ; modifier la pression en fait une neuve à apprendre."""
    body = {k: v for k, v in d.items() if k != "name"}
    key = f"{PREFIX}{d['name']}:{hashlib.sha1(json.dumps(body, sort_keys=True).encode()).hexdigest()[:8]}"
    extra = sum(1 for r in d["rushers"] if not r["who"].startswith("dl"))
    CUSTOM_BLITZES[key] = Blitz(key, d["name"], extra, 0.0, ())
    CUSTOM_PRESSURES[key] = d
    AS.CUSTOM_DL_TASK[key] = "stunt" if stunts(d) else (RF.line_task(d.get("run") or {}) or "one_gap")
    return key
