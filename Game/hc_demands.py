"""
Les demandes du head coach : ce que ses schémas réclament à l'effectif et que votre équipe ne lui donne pas encore.

Un schéma vaut ce que l'effectif peut jouer (FootballEngine/schemes.py : SCHEME_NEEDS, scheme_fit). Le head coach, qui bâtit son staff autour de ses coordinateurs,
réclame donc au GM les unités que l'OC et le DC attendent : un DC en Cover 3 veut de bons joueurs de couverture en zone et en profondeur, un OC en Power Run
des bloqueurs à la course et un running back. Chaque demande vient avec ce qu'elle rapporterait (points d'exécution par jeu) et le joueur le plus faible de l'unité.

Rien ici n'écrit dans les fichiers de jeu : c'est une lecture de l'effectif, à jour à chaque appel.
"""
import time

import numpy as np
import pandas as pd

from FootballEngine import gameplan as GP, roster, schemes as SCH
from Game import scheme_culture as SC

TARGET = 0.6                    # niveau que le coach juge satisfaisant : un peu au-dessus de la moyenne de la ligue (écarts-types)
WEAK, URGENT = 0.0, -0.7        # sous la moyenne : demande ; très en dessous : demande pressante
LEVELS = (("urgent", "Urgent"), ("weak", "Wanted"), ("ok", "Fine"), ("good", "Strong"))
STARTERS = {"QB": 1, "RB": 1, "WR": 3, "TE": 1, "OL": 5, "DL": 4, "LB": 3, "CB": 3, "S": 2}

# unité -> (libellé, postes, attributs qui la définissent, nombre de titulaires lus) : mêmes unités que gameplan.unit_profile
UNITS = {
    "run_block": ("run blocking", ["OL"], ("run_block_strength", "run_block_footwork"), 5),
    "pass_block": ("pass protection", ["OL"], ("pass_block_strenght", "pass_block_footwork"), 5),
    "rb": ("a better running back", ["RB"], ("carrying", "vision", "speed"), 1),
    "qb": ("a better quarterback", ["QB"], ("accuracy", "arm_talent", "awareness"), 1),
    "qb_arm": ("a stronger quarterback arm", ["QB"], ("arm_talent",), 1),
    "qb_acc": ("a more accurate quarterback", ["QB"], ("accuracy", "awareness"), 1),
    "route": ("receivers who run routes and catch", ["WR"], ("route running", "catching"), 3),
    "speed": ("faster receivers", ["WR"], ("speed",), 3),
    "te": ("a tight end who catches and blocks", ["TE"], ("catching", "route running", "run_block_strength"), 1),
    "dl_run": ("run defense up front", ["DL"], ("block_shedding", "strength", "tackle"), 4),
    "rush": ("a pass rush", ["DL"], ("pass_rush_strength", "pass_rush_technique"), 4),
    "lb": ("linebackers", ["LB"], ("tackle", "block_shedding", "zone_coverage"), 3),
    "man_cov": ("man coverage", ["CB", "S"], ("man_coverage", "speed"), 4),
    "zone_cov": ("zone coverage", ["CB", "S"], ("zone_coverage", "awareness"), 5),
    "deep_cov": ("deep coverage", ["CB", "S"], ("speed", "zone_coverage"), 4),
}


def level(z):
    return "urgent" if z < URGENT else "weak" if z < WEAK else "ok" if z < TARGET else "good"


def _weakest(team, unit):
    """Le titulaire le plus faible de l'unité (sur les attributs qui la définissent) : {player_id, name, position, value} ou None."""
    _, positions, attrs, n = UNITS[unit]
    pool = []
    for pos in positions:
        lst = team.players.get(pos, [])
        take = lst[:n] if len(positions) == 1 else lst[:STARTERS.get(pos, 1)]
        for p in take:
            vals = [p.a[a] for a in attrs if a in p.a]
            if vals:
                pool.append((sum(vals) / len(vals), p))
    if not pool:
        return None
    v, p = min(pool, key=lambda x: x[0])
    return {"player_id": str(p.id), "name": p.name, "position": p.position, "value": round(v, 1)}


def demands(team):
    """Demandes du head coach de `team` (TeamSheet) : liste triée par enjeu, les plus pressantes d'abord, plus ce que valent le schéma offensif et défensif aujourd'hui."""
    profile = GP.unit_profile(team)
    items = {}
    for side, coach in (("offense", team.oc), ("defense", team.dc)):
        spec = SCH.SCHEME_NEEDS.get(coach.scheme or "")
        if not spec:
            continue
        for unit, w in spec["needs"].items():
            z = profile.get(unit, 0.0) - SCH.UNIT_CENTER.get(unit, 0.0)
            stake = SCH.SCHEME_FIT_POINTS * spec.get("scale", 1.0) * w * max(0.0, TARGET - z)
            cur = items.get(unit)
            if cur is None or stake > cur["points"]:
                items[unit] = {"unit": unit, "side": side, "scheme": coach.scheme, "coach": coach.name, "weight": round(w, 2), "z": round(z, 2),
                               "level": level(z), "points": round(stake, 2), "label": UNITS[unit][0], "positions": UNITS[unit][1], "weakest": _weakest(team, unit)}
    out = sorted(items.values(), key=lambda d: (-d["points"], d["unit"]))
    return {"head_coach": team.hc.name,
            "schemes": {"offense": team.oc.scheme, "defense": team.dc.scheme},
            "fit": {"offense": round(SCH.scheme_fit(team.oc.scheme, profile), 2), "defense": round(SCH.scheme_fit(team.dc.scheme, profile), 2)},
            "demands": [d for d in out if d["level"] in ("urgent", "weak")], "satisfied": [d for d in out if d["level"] in ("ok", "good")]}


# ----------------------------------------------------------------------------- profil recherché par poste
# (texte, attributs clés) de chaque schéma pour chaque poste : le head coach ne demande pas seulement « un meilleur QB », il décrit le joueur qui lui convient.
def _same(text, attrs, positions):
    return {pos: (text, attrs) for pos in positions}


PROFILES = {
    "West Coast": {"QB": ("Accurate, quick decision-maker who throws on rhythm", ("accuracy", "awareness")),
                   "RB": ("Back who catches out of the backfield and finds the hole", ("catching", "vision")),
                   "WR": ("Precise route runners who win after the catch", ("route running", "catching")),
                   "TE": ("Reliable hands over the middle", ("catching", "route running")),
                   "OL": ("Athletic pass protectors for short, quick drops", ("pass_block_footwork", "pass_block_strenght"))},
    "Air Coryell": {"QB": ("Big arm that attacks downfield", ("arm_talent", "accuracy")),
                    "RB": ("Explosive back who can also pick up the blitz", ("speed", "pass_block_footwork")),
                    "WR": ("Fast receivers who win deep", ("speed", "route running")),
                    "TE": ("Big target who runs the seam and blocks", ("catching", "run_block_strength")),
                    "OL": ("Tackles who hold the pocket on long drops", ("pass_block_strenght", "pass_block_footwork"))},
    "Air Raid / Spread": {"QB": ("Smart, accurate passer who spreads the ball to four receivers", ("accuracy", "awareness")),
                          "RB": ("Quick back who catches and plays in space", ("catching", "speed")),
                          "WR": ("Four receivers who separate and catch", ("route running", "catching")),
                          "TE": ("Move tight end who lines up wide", ("catching", "route running")),
                          "OL": ("Quick, athletic pass blockers", ("pass_block_footwork", "pass_block_strenght"))},
    "Erhardt-Perkins": {"QB": ("Cerebral quarterback who reads defenses and checks plays", ("awareness", "accuracy")),
                        "RB": ("Versatile back: runs, catches, blocks", ("vision", "catching")),
                        "WR": ("Smart, versatile receivers who play any spot", ("route running", "awareness")),
                        "TE": ("Complete tight end who blocks and catches", ("catching", "run_block_strength")),
                        "OL": ("Versatile linemen, solid in every phase", ("run_block_strength", "pass_block_footwork"))},
    "Wide Zone (Shanahan)": {"QB": ("Mobile, accurate quarterback who sells the boot", ("accuracy", "awareness")),
                             "RB": ("One-cut runner with vision and speed", ("vision", "speed")),
                             "WR": ("Receivers who win on play-action crossers", ("route running", "speed")),
                             "TE": ("Move tight end who blocks in space and catches", ("run_block_footwork", "catching")),
                             "OL": ("Athletic, mobile linemen who move laterally", ("run_block_footwork", "agility"))},
    "Power Run": {"QB": ("Steady quarterback who hits play-action shots", ("awareness", "accuracy")),
                  "RB": ("Downhill power back who breaks tackles", ("carrying", "trucking")),
                  "WR": ("Physical receivers who win contested balls and block", ("catching", "strength")),
                  "TE": ("Inline tight end who moves the line of scrimmage", ("run_block_strength", "strength")),
                  "OL": ("Big, strong maulers who drive defenders off the ball", ("run_block_strength", "strength"))},
    "Option / RPO": {"QB": ("Dual-threat quarterback who runs and reads the defense", ("speed", "agility", "awareness")),
                     "RB": ("Explosive runner who makes the first man miss", ("speed", "agility")),
                     "WR": ("Fast receivers who stretch the field and block", ("speed", "route running")),
                     "TE": ("H-back who blocks and sneaks out", ("run_block_footwork", "catching")),
                     "OL": ("Mobile, athletic linemen for zone and option blocking", ("run_block_footwork", "agility"))},
    "Run n Shoot": {"QB": ("Quick reader who sees the coverage with his receivers", ("awareness", "accuracy")),
                    "RB": ("One-back runner who hits the draw and picks up the blitz", ("vision", "pass_block_footwork")),
                    "WR": ("Four receivers who read the coverage and adjust their route", ("route running", "awareness")),
                    "TE": ("The system has no tight end: a big receiver at best", ("catching", "route running")),
                    "OL": ("Pass protectors who hold up with no help", ("pass_block_footwork", "pass_block_strenght"))},
    "4-3 Under": {"DL": ("Strong edge who sets it and a penetrating 3-technique", ("strength", "block_shedding", "tackle")),
                  "LB": ("Athletic backers who run and tackle", ("tackle", "speed")),
                  "CB": ("Corners who hold up in zone and tackle", ("zone_coverage", "tackle")),
                  "S": ("Physical safeties who support the run", ("tackle", "zone_coverage"))},
    "3-4 Base": {"DL": ("Big linemen who two-gap and eat blocks", ("strength", "block_shedding")),
                 "LB": ("Edge rushers and big inside backers", ("pass_rush_technique", "tackle")),
                 "CB": ("Corners who tackle and cover in zone", ("zone_coverage", "man_coverage")),
                 "S": ("Safeties who read and cover", ("zone_coverage", "awareness"))},
    "Tampa 2": {"DL": ("Fast four-man rush that wins without blitzing", ("pass_rush_technique", "speed")),
                "LB": ("Fast middle linebacker who runs deep in the middle", ("speed", "zone_coverage")),
                "CB": ("Zone corners who jam, tackle and keep it in front", ("zone_coverage", "tackle")),
                "S": ("Safeties who own the deep halves", ("zone_coverage", "speed"))},
    "Cover 3 (Seattle)": {"DL": ("Strong run defenders who hold the point", ("strength", "block_shedding")),
                          "LB": ("Rangy, athletic backers", ("zone_coverage", "tackle")),
                          "CB": ("Long, physical corners who cover the deep thirds", ("speed", "zone_coverage")),
                          "S": ("Rangy free safety who takes away the deep middle", ("speed", "zone_coverage"))},
    "Fangio (Cover 6)": {"DL": ("Technical edge rushers", ("pass_rush_technique", "block_shedding")),
                         "LB": ("Smart, versatile backers who play any role", ("awareness", "zone_coverage")),
                         "CB": ("Smart, versatile corners for quarters coverage", ("zone_coverage", "awareness")),
                         "S": ("Smart, versatile safeties who disguise", ("awareness", "zone_coverage"))},
    "Press Man": {"DL": ("Rushers who finish fast before the QB can read", ("pass_rush_strength", "pass_rush_technique")),
                  "LB": ("Fast backers who can cover backs and tight ends", ("man_coverage", "speed")),
                  "CB": ("Fast, physical man corners who press at the line", ("man_coverage", "speed")),
                  "S": ("Rangy free safety who covers over the top", ("speed", "zone_coverage"))},
    "46 Pressure": {"DL": ("Big, strong linemen who collapse the pocket", ("strength", "pass_rush_strength")),
                    "LB": ("Aggressive blitzers and tacklers", ("pass_rush_technique", "tackle")),
                    "CB": ("Corners who can play man alone", ("man_coverage", "speed")),
                    "S": ("Strong safety who plays in the box", ("tackle", "strength"))},
    "Zone Blitz (LeBeau)": {"DL": ("Versatile linemen who also drop into coverage", ("awareness", "strength")),
                            "LB": ("Athletic backers who rush and cover", ("pass_rush_technique", "zone_coverage")),
                            "CB": ("Zone corners who read the quarterback", ("zone_coverage", "awareness")),
                            "S": ("Safeties who disguise and read", ("awareness", "zone_coverage"))},
    "Multiple (Hybrid)": {"DL": ("No fixed type: linemen good at several techniques", ("awareness", "strength")),
                          "LB": ("No fixed type: versatile backers", ("awareness", "tackle")),
                          "CB": ("No fixed type: corners who play man and zone", ("man_coverage", "zone_coverage")),
                          "S": ("No fixed type: versatile safeties", ("awareness", "zone_coverage"))},
}
OFFENSE_POS, DEFENSE_POS = ("QB", "RB", "WR", "TE", "OL"), ("DL", "LB", "CB", "S")
ATTR_LABEL = {"pass_block_strenght": "pass block strength", "pass_block_footwork": "pass block footwork", "run_block_strength": "run block strength",
              "run_block_footwork": "run block footwork", "arm_talent": "arm", "route running": "routes"}


_REF = {"at": 0.0, "teams": None}
REF_TTL = 600.0                  # secondes : la ligue change d'une saison à l'autre, pas d'un appel à l'autre


def _league_sheets():
    if _REF["teams"] is None or time.time() - _REF["at"] > REF_TTL:
        names = sorted(pd.read_csv("Rosters/full_roster.csv")["Team"].unique())
        _REF["teams"], _REF["at"] = [roster.load_team(n) for n in names], time.time()
    return _REF["teams"]


def _key_value(team, pos, attrs):
    vals = [sum(p.a[a] for a in attrs if a in p.a) / max(1, sum(1 for a in attrs if a in p.a)) for p in team.players.get(pos, [])[:STARTERS[pos]]]
    return (sum(vals) / len(vals)) if vals else None


def _league_z(team, pos, attrs):
    """Niveau des titulaires du poste sur ces attributs, en écarts-types des autres équipes de la ligue (les attributs clés n'ont pas tous la même échelle)."""
    mine = _key_value(team, pos, attrs)
    pool = [v for v in (_key_value(t, pos, attrs) for t in _league_sheets()) if v is not None]
    if mine is None or len(pool) < 5:
        return 0.0
    return (mine - float(np.mean(pool))) / max(2.0, float(np.std(pool)))


def wants(team):
    """Profil recherché par le head coach à chaque poste (schémas de l'OC et du DC) et niveau des titulaires actuels sur les attributs clés."""
    out = []
    for side, coach, positions in (("offense", team.oc, OFFENSE_POS), ("defense", team.dc, DEFENSE_POS)):
        table = PROFILES.get(coach.scheme or "")
        if not table:
            continue
        for pos in positions:
            text, attrs = table[pos]
            starters = team.players.get(pos, [])[:STARTERS[pos]]
            vals = [(sum(p.a[a] for a in attrs if a in p.a) / max(1, sum(1 for a in attrs if a in p.a)), p) for p in starters]
            z = _league_z(team, pos, attrs)
            out.append({"position": pos, "side": side, "scheme": coach.scheme, "profile": text, "attrs": [ATTR_LABEL.get(a, a.replace("_", " ")) for a in attrs],
                        "z": round(z, 2), "level": level(z),
                        "starters": [{"player_id": str(p.id), "name": p.name, "value": round(v, 1)} for v, p in sorted(vals, key=lambda x: x[0])]})
    return out


# ----------------------------------------------------------------------------- identité du staff : mentalité et schémas (onglet Playbook en mode GM)
MENTALITY = {"run_pass": ("Run", "Pass"), "pass_depth": ("Short passes", "Deep passes"), "tempo": ("Slow", "Fast tempo"), "trick_plays": ("Conventional", "Trick plays"),
             "aggressiveness": ("Conservative", "Aggressive"), "blitz": ("Cautious", "Blitz-heavy"), "man_zone": ("Zone", "Man")}
OFFENSE_MENTALITY, DEFENSE_MENTALITY = ("run_pass", "pass_depth", "tempo", "trick_plays", "aggressiveness"), ("blitz", "man_zone", "aggressiveness")


def _side_identity(side, coach, keys):
    culture = SC.info(side, coach.scheme or "") or {}
    book = SCH.offense_scheme(coach.scheme) if side == "offense" else SCH.defense_scheme(coach.scheme)
    return {"coach": coach.name, "scheme": coach.scheme, "culture": culture, "signature": list(book.get("signature", ())),
            "mentality": [{"id": k, "low": MENTALITY[k][0], "high": MENTALITY[k][1], "value": int(round(getattr(coach, k, 50.0)))} for k in keys]}


def identity(team):
    hc = team.hc
    return {"head_coach": {"name": hc.name, "scheme": hc.scheme,
                           "mentality": [{"id": k, "low": MENTALITY[k][0], "high": MENTALITY[k][1], "value": int(round(getattr(hc, k, 50.0)))} for k in ("aggressiveness",)]},
            "offense": _side_identity("offense", team.oc, OFFENSE_MENTALITY), "defense": _side_identity("defense", team.dc, DEFENSE_MENTALITY)}


def _fresh(save):
    """Les effectifs bougent tout au long de l'intersaison ; pendant la saison, full_roster.csv (sans les blessés) est tenu à jour chaque semaine."""
    if save.get("phase") not in ("season", "season_done"):
        import Rosters.rosters_functions as rf
        rf.refresh_full_table()


def for_save(save):
    team = save.get("team")
    if not team:
        return {"available": False}
    try:
        _fresh(save)
        sheet = roster.load_team(team)
    except Exception:
        return {"available": False}
    d = demands(sheet)
    d["available"] = True
    d["team"] = team
    d["wants"], d["identity"] = wants(sheet), identity(sheet)
    d["potential"] = round(sum(x["points"] for x in d["demands"]), 2)
    return d


# ----------------------------------------------------------------------------- étiquette « type du coach » sur les joueurs
# Elle repose sur ce que VOTRE staff voit : les attributs perçus de la fiche joueur (même erreur persistante que Game/views.player_detail), jamais les vraies valeurs.
TAG_GOOD, TAG_IDEAL = 0.4, 1.0          # écarts-types au-dessus d'un titulaire moyen de la ligue au poste, sur les attributs clés du schéma
MAX_TAG_IDS = 200
_POOL = {"at": 0.0, "pool": {}}


def _starter_pool(pos, attrs):
    """Valeurs (individuelles) des titulaires de la ligue sur ces attributs : sert de repère au niveau « type du coach »."""
    if time.time() - _POOL["at"] > REF_TTL:
        _POOL["pool"], _POOL["at"] = {}, time.time()
    key = (pos, attrs)
    if key not in _POOL["pool"]:
        vals = []
        for t in _league_sheets():
            for p in t.players.get(pos, [])[:STARTERS[pos]]:
                have = [p.a[a] for a in attrs if a in p.a]
                if have:
                    vals.append(sum(have) / len(have))
        _POOL["pool"][key] = (float(np.mean(vals)), max(2.0, float(np.std(vals)))) if len(vals) >= 10 else (0.0, 1.0)
    return _POOL["pool"][key]


def _perceived(save, ids, wanted):
    """{player_id: {attribut: valeur perçue par votre équipe}} pour les seuls attributs de `wanted` {player_id: [attributs]} ; absent = pas d'attributs visibles."""
    import os
    from Draft import user_scouting
    from Game import prospect_view
    from Teams.scouting import BASE_SD, CATEGORIES, MENTAL_MIN_FACTOR, scout_scale, team_normals
    team = save["team"]
    players = pd.read_csv("Players/all_players_ratings.csv")
    prospects = pd.read_csv("Draft/all_prospects_ratings.csv") if os.path.exists("Draft/all_prospects_ratings.csv") else players.iloc[0:0]
    in_players, in_prospects = set(players["player_id"]), set(prospects["player_id"])
    draft_open = save.get("phase") in ("coach_hiring", "resign", "free_agency", "draft") and not (save.get("draft") or {}).get("initial")
    attrs = pd.read_csv("Players/attribute_cat.csv", sep=";")
    names, cats = list(attrs["Attribute"]), dict(zip(attrs["Attribute"], attrs["Category"]))
    scouts = pd.read_csv("Teams/team_scouts.csv")
    scouts = scouts[scouts["Team"] == team].iloc[0]
    z = team_normals(team, ids, len(attrs))
    pos_reps, ply_reps = user_scouting.reps_for(team)
    held = pd.read_csv("Rosters/roster_table.csv")
    own = set(held.loc[held["team"] == save["team_index"], "player"])
    tiers = None
    out = {}
    for pid in ids:
        is_prospect = pid not in in_players or (draft_open and pid in in_prospects)
        src = prospects if is_prospect else players
        row = src[src["player_id"] == pid]
        if row.empty:
            continue
        row = row.iloc[0]
        seen = user_scouting.factor_of(row["position"], pid, pos_reps, ply_reps)
        if is_prospect:
            tiers = tiers if tiers is not None else prospect_view._assess(save, prospect_view._board(save))
            info = tiers.get(pid)
            if not info or info["tier"] < 3:
                continue                                              # attributs non visibles sur sa fiche
            seen *= prospect_view.ATTRIBUTE_NOISE.get(info["tier"], 1.0)
        vals = {}
        for att in wanted.get(pid, ()):
            if att not in cats:
                continue
            cat, j = cats[att], names.index(att)
            sd = BASE_SD[cat] * scout_scale(scouts.get(f"{row['position']}_{cat}", 5)) * (0.6 if pid in own else 1.0) * (max(seen, MENTAL_MIN_FACTOR) if cat == "mental" else seen)
            noise = sd * (np.sqrt(0.36) * z.loc[pid].values[CATEGORIES.index(cat)] + np.sqrt(0.64) * z.loc[pid].values[3 + j])
            vals[att] = float(np.clip(round(float(row[att]) + noise), 0, 99))
        out[pid] = {"position": row["position"], "attrs": vals}
    return out


def fit_tags(save, ids):
    """Étiquette « type du coach » de chaque joueur : {player_id: {level: good|ideal, text}} pour ceux dont le profil colle à ce que demande le head coach à leur poste."""
    team_name = save.get("team")
    ids = list(dict.fromkeys(str(i) for i in ids if i))[:MAX_TAG_IDS]
    if not team_name or not ids:
        return {}
    try:
        _fresh(save)
        sheet = roster.load_team(team_name)
        pos_of = {}
        ratings = pd.read_csv("Players/all_players_ratings.csv", usecols=["player_id", "position"])
        pos_of.update(dict(zip(ratings["player_id"], ratings["position"])))
        import os
        if os.path.exists("Draft/all_prospects_ratings.csv"):
            pr = pd.read_csv("Draft/all_prospects_ratings.csv", usecols=["player_id", "position"])
            pos_of.update(dict(zip(pr["player_id"], pr["position"])))
        profile_of = {}
        for pos in OFFENSE_POS + DEFENSE_POS:
            coach = sheet.oc if pos in OFFENSE_POS else sheet.dc
            table = PROFILES.get(coach.scheme or "")
            if table:
                profile_of[pos] = (table[pos], coach)
        wanted = {pid: list(profile_of[pos_of[pid]][0][1]) for pid in ids if pos_of.get(pid) in profile_of}
        seen = _perceived(save, [p for p in ids if p in wanted], wanted)
    except Exception:
        return {}
    out = {}
    for pid, info in seen.items():
        (text, attrs), coach = profile_of[info["position"]]
        if len(info["attrs"]) < len(attrs):
            continue
        mean, sd = _starter_pool(info["position"], tuple(attrs))
        z = (sum(info["attrs"].values()) / len(info["attrs"]) - mean) / sd
        if z >= TAG_GOOD:
            out[pid] = {"level": "ideal" if z >= TAG_IDEAL else "good", "z": round(z, 2), "position": info["position"], "scheme": coach.scheme, "text": text}
    return out
