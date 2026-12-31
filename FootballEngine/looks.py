"""
Le carnet de la défense : une procédure = une formation + une motion (« sans motion » compte aussi). La défense retient, pour chaque procédure
de l'adversaire, les jeux qu'elle en a vu sortir (match en cours et film de la saison). Plus un jeu domine, plus elle mise dessus quand elle
revoit la procédure : la surprendre avec un autre jeu depuis le même alignement la punit, répéter le même grille la procédure.

Une entrée de jeu est « kind|détail|jeu » (détail : intérieur / extérieur pour une course, profondeur pour une passe).
"""
import hashlib
import zlib
from typing import Dict, Optional

from FootballEngine.playbook import OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS

SEEN_MIN = 2                    # vu 2 fois : elle commence à miser à la 3e
SHARE_MIN = 0.6                 # part du jeu le plus vu en dessous de laquelle la procédure ne dit rien
LOOK_KNOWN, LOOK_BAITED = 0.80, 0.55      # à confiance 1 : à quel point la défense reconnaît le jeu attendu quand il sort, et se trompe quand un autre sort
CAP = 12                        # poids maximal d'une procédure venue du film


def formation_id(formation: str, custom=None) -> str:
    """Identifiant de l'alignement vu par la défense. Un jeu perso aligné comme une formation du jeu est la même chose pour elle."""
    if custom is None:
        return formation
    from FootballEngine import custom_play as CP
    mine = _spots(custom.aligned)
    from FootballEngine.playbook import FORMATIONS
    for fid, v in FORMATIONS.items():
        if v["snap"] != custom.snap:
            continue
        try:
            if _spots(CP.from_formation(fid, custom.personnel)) == mine:
                return fid
        except (KeyError, ValueError, IndexError):
            continue
    return own_id(custom.snap, mine)


def _spots(spots):
    """Ce que la défense voit : poste et place (les étiquettes ne se voient pas)."""
    return sorted((s.group, round(s.dx, 1), round(s.dy, 1)) for s in spots)


def own_id(snap: str, spots) -> str:
    return "my:" + hashlib.sha1(repr((snap, spots)).encode()).hexdigest()[:8]


def key(formation: str, motion: Optional[str]) -> str:
    """`formation` : l'alignement une fois le shift joué (deux départs qui arrivent au même endroit se ressemblent). Une motion dessinée compte comme celle du livre qui lui ressemble."""
    from FootballEngine import motions as MO
    motion = MO.book_id(motion)
    return f"{formation}+{motion or 'none'}"


def entry(kind: str, play_id: str, concept=None) -> str:
    """`concept` : objet du jeu réellement joué quand il n'est pas dans les tables (concept du joueur)."""
    obj = concept or (RUN_PLAYS.get(play_id) if kind == "run" else PASS_CONCEPTS.get(play_id))
    detail = getattr(obj, "gap" if kind == "run" else "depth", "") or ""
    return f"{kind}|{detail}|{concept.id if concept else play_id}"


def read(counts: Optional[Dict[str, int]], dc_gameplanning: float = 60.0) -> Optional[dict]:
    """Ce que la défense attend de cette procédure, ou None. `conf` 0..1 : à quel point elle mise dessus."""
    if not counts:
        return None
    total = sum(counts.values())
    top = max(sorted(counts), key=counts.get)
    seen = counts[top]
    share = seen / total
    quality = max(0.0, min(1.0, (dc_gameplanning - 40.0) / 50.0))
    need = SEEN_MIN if quality >= 0.3 else SEEN_MIN + 1              # un coordinateur faible met un jeu de plus à le voir
    if seen < need or share < SHARE_MIN or (seen == SEEN_MIN and share < 1.0):   # 2 fois sur 3 ne dit encore rien
        return None
    conf = (share - 0.5) / 0.5 * (0.6 if seen == SEEN_MIN else 1.0) * (0.6 + 0.4 * quality)
    kind, detail, play = top.split("|", 2)
    return {"kind": kind, "detail": detail, "play": play, "seen": seen, "total": total, "conf": round(conf, 2)}


def burned(looks: Dict[str, Dict[str, int]], dc_gameplanning: float = 60.0) -> list:
    """Les procédures d'une équipe qui disent quelque chose, les plus lisibles d'abord : [{formation, motion, ...read}]."""
    out = []
    for look, counts in (looks or {}).items():
        found = read(counts, dc_gameplanning)
        if found:
            formation, motion = look.rsplit("+", 1)
            out.append({"formation": formation, "motion": None if motion == "none" else motion, **found})
    return sorted(out, key=lambda r: (-r["conf"], -r["seen"], r["formation"], r["motion"] or ""))


def labelled(rows: list, team: str) -> list:
    """Ajoute les libellés affichables ; les formations du joueur `team` portent le nom qu'il leur a donné (formation enregistrée ou jeu)."""
    from FootballEngine import custom_play as CP, motions as MO, team_settings as TS
    from FootballEngine.playbook import FORMATIONS
    names = {}
    settings = TS.get(team)
    for p in (settings.get("custom_plays") or []) + (settings.get("custom_formations") or []):
        try:
            spots = CP.moved(tuple(CP.CF.Spot(str(a), str(b), float(c), float(d)) for a, b, c, d in p["spots"]), p.get("shift"))
            names[own_id(p["snap"], _spots(spots))] = p["name"]
        except (KeyError, TypeError, ValueError):
            continue
    concepts = {}
    from FootballEngine import custom_concept as CC
    for c in settings.get("custom_concepts") or []:
        concepts[CC.concept_id(c)] = c.get("name")
    out = []
    for r in rows:
        f, m, play = r["formation"], r["motion"], r["play"]
        obj = RUN_PLAYS.get(play) or PASS_CONCEPTS.get(play)
        out.append({**r, "formation_label": FORMATIONS[f]["label"] if f in FORMATIONS else names.get(f, "Your own formation"),
                    "motion_label": MO.MOTIONS[m].name if m in MO.MOTIONS else "no motion",
                    "play_label": obj.name if obj else concepts.get(play, play.replace("_", " "))})
    return out


def tags(found: dict) -> tuple:
    detail = found["detail"]
    ok = detail in (("inside", "outside") if found["kind"] == "run" else ("short", "intermediate", "deep"))
    return found["kind"], detail if ok else None


def bets(found: dict, snap_key: str) -> bool:
    """La défense change-t-elle son appel ? Tirage déterministe (ne touche pas au hasard du match)."""
    return zlib.crc32(f"{snap_key}|look".encode()) / 2 ** 32 < found["conf"]


def expected(found: Optional[dict], played: str) -> tuple:
    """(reconnu, trompé) : la défense avait-elle vu venir ce jeu, ou l'a-t-elle pris pour celui que la procédure annonce d'habitude ?"""
    if not found:
        return 0.0, 0.0
    hit = played.split("|", 2)[2] == found["play"]
    return (LOOK_KNOWN * found["conf"], 0.0) if hit else (0.0, LOOK_BAITED * found["conf"])
