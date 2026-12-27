"""
Traits de joueurs : une manière de jouer reconnaissable. Un trait change un comportement ou une situation, jamais une simple note.
Environ 1 joueur sur 4 en a un, 6 % en ont deux ; tiré de l'identifiant, donc stable toute la carrière et identique après rechargement.
Imposés à certains joueurs : Players/traits.csv (player_id,traits séparés par « ; »). Coupés : save["player_traits"] = False.
Effets en match : FootballEngine (game.py, resolve.py, plays2d.py) ; hors match : blessures (iron man), moral (diva), progression (mentor).
"""
import hashlib
import json
import os

import pandas as pd

PATH = "Players/traits.csv"
ONE, TWO = 0.25, 0.06                      # part des joueurs avec au moins un trait, avec deux
SEEN_NEEDED = 3                            # matchs joués sous vos yeux avant de connaître ses traits
VETERAN_AGE, VETERAN_GRADE = 29, 80        # vétéran connu de toute la ligue : traits affichés d'emblée
MENTOR_AGE = 30
SPECIALISTS = ("K", "P", "LS")
SKILL, DB = ("RB", "FB", "WR", "TE"), ("CB", "S")

# code : (nom, effet, coût, postes (None : tous))
TRAITS = {
    "gunslinger": ("Gunslinger", "Throws into windows others refuse", "More interceptions", ("QB",)),
    "checkdown": ("Checkdown Charlie", "Under pressure, takes the short throw: fewer sacks and picks", "Few deep shots under pressure", ("QB",)),
    "happy_feet": ("Happy feet", "Leaves the pocket early: more scrambles", "Gives up on throws that were about to open", ("QB",)),
    "favorite": ("Favorite target", "Better completion to his favorite receiver", "Forces it; the defense can read him", ("QB",)),
    "extra_yard": ("Extra yard", "Fights for the first down", "More fumbles and injuries", SKILL),
    "out_of_bounds": ("Out of bounds", "Steps out: stops the clock, avoids hits", "Gives up yards after contact", SKILL),
    "diva": ("Diva", "Morale climbs when he is fed", "Morale drops when he is not", ("RB", "WR", "TE")),
    "hard_count": ("Hard count", "Draws the defense offside, mostly the less aware", "His own line jumps too at times", ("QB",)),
    "big_hitter": ("Big hitter", "Knocks passes loose with his hits", "Risks a 15-yard flag", ("LB", "S")),
    "spin": ("Spin move enthusiast", "Quicker pressure with his spin", "Loses contain against the run", ("DL",)),
    "gambler": ("Gambler", "Jumps routes: more interceptions", "Beaten: big gain", DB),
    "peanut": ("Peanut Punch", "Punches the ball out when tackling", "A missed punch gives extra yards", DB + ("LB",)),
    "revenge": ("Revenge game", "Better against a former team", "More flags that day", None),
    "contract_year": ("Contract year", "Better in the last year of his deal", "Eases off after a big new contract", None),
    "film_rat": ("Film rat", "With him on the field, a well-aimed game plan focus is worth more", "A badly aimed one costs more", None),
    "taunter": ("Taunter", "His big plays lift his unit", "May draw a 15-yard flag after a big play", None),
    "prime_time": ("Prime time player", "Better on national TV and in the playoffs", "A bit flat in ordinary games", None),
    "stage_fright": ("Stage fright", "A bit better in ordinary games", "Worse under the lights", None),
    "road_warrior": ("Road warrior", "Road games do not bother him", "Little lift at home", None),
    "homebody": ("Homebody", "Better at home", "Worse on the road", None),
    "iron_man": ("Iron man", "Plays through a minor injury", "Can make it worse", None),
    "mentor": ("Mentor", "Young players at his position develop faster", "Less time for his own practice", None),
    "loves_cold": ("Loves the cold", "Better when it is cold", "", None), "hates_cold": ("Hates the cold", "", "Worse when it is cold", None),
    "loves_rain": ("Loves the rain", "Better in the rain", "", None), "hates_rain": ("Hates the rain", "", "Worse in the rain", None),
    "loves_snow": ("Loves the snow", "Better in the snow", "", None), "hates_snow": ("Hates the snow", "", "Worse in the snow", None),
}
WEATHER = tuple(c for c in TRAITS if c.startswith(("loves_", "hates_")))
EXCLUDED = ({"gunslinger", "checkdown"}, {"prime_time", "stage_fright"}, {"road_warrior", "homebody"},
            {"loves_cold", "hates_cold"}, {"loves_rain", "hates_rain"}, {"loves_snow", "hates_snow"})

_CACHE = {"key": None, "fixed": {}}


def enabled(save=None) -> bool:
    return os.environ.get("TRAITS", "").lower() != "off" and bool((save or {}).get("player_traits", True))


def _u(*parts) -> float:
    return int(hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:12], 16) / 16 ** 12


def _fixed() -> dict:
    key = (os.getcwd(), os.stat(PATH).st_mtime_ns if os.path.exists(PATH) else 0)
    if _CACHE["key"] != key:
        rows = pd.read_csv(PATH, dtype=str).fillna("").to_dict("records") if key[1] else []
        _CACHE.update(key=key, fixed={r["player_id"]: tuple(c for c in r["traits"].split(";") if c in TRAITS) for r in rows})
    return _CACHE["fixed"]


def _compatible(code, have) -> bool:
    return code not in have and not any(code in g and g & set(have) for g in EXCLUDED) and not (code in WEATHER and set(have) & set(WEATHER))


def of(player_id: str, position: str) -> tuple:
    """Traits d'un joueur de ce poste (0, 1 ou 2)."""
    fixed = _fixed().get(player_id)
    if fixed is not None:
        return fixed
    roll = _u("trait-n", player_id)
    wanted = 2 if roll < TWO else 1 if roll < ONE else 0
    have = []
    for n in range(wanted):
        # trois familles à parts égales : jeu du poste, caractère, météo
        style = [c for c, t in TRAITS.items() if t[3] and position in t[3]]
        character = [c for c, t in TRAITS.items() if t[3] is None and c not in WEATHER]
        families = [f for f in (style, character, list(WEATHER)) if f and not (position in SPECIALISTS and f is character)]
        family = families[int(_u("trait-f", player_id, n) * len(families))]
        pool = [c for c in family if _compatible(c, have)]
        if pool:
            have.append(pool[int(_u("trait-c", player_id, n) * len(pool))])
    return tuple(have)


def _save(save):
    if save is not None:
        return save
    try:
        from Game.core import SAVE_PATH
        with open(SAVE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


BIG_DEAL_YEARS, VETERAN_EXP = 4, 4


def former_teams(save, ids) -> dict:
    """{player_id: équipes connues} : ce que la partie a retenu (remember_teams) et l'historique des statistiques."""
    out = {p: set((save.get("trait_teams") or {}).get(p, ())) for p in ids}
    from Game import career_stats
    past = career_stats.load_archive()
    for pid, team in zip(past["player_id"], past["team"]):
        if pid in out:
            out[pid].add(team)
    return out


def remember_teams(save, players):
    """`players` = [(player_id, position, équipe)] : retient où sont passés les joueurs « Revenge game »."""
    if not enabled(save):
        return
    for pid, position, team in players:
        if isinstance(team, str) and "revenge" in of(pid, position):
            seen = save.setdefault("trait_teams", {}).setdefault(pid, [])
            if team not in seen:
                seen.append(team)


def _situations(found, sheets, save):
    """Revenge game et Contract year ne valent que dans certaines situations : on les marque pour ce match."""
    sheets = list(sheets)
    revenge = {p: (sheet.name, sheets[1 - i].name) for i, sheet in enumerate(sheets) for players in sheet.players.values()
               for p in (x.id for x in players) if "revenge" in found.get(p, ())}
    if revenge:
        past = former_teams(save, revenge)
        for pid, (_, other) in revenge.items():
            if other in past[pid]:
                found[pid] += ("revenge_on",)
    walk = [p for p, codes in found.items() if "contract_year" in codes]
    if walk:
        try:
            deals = pd.read_csv("Rosters/full_roster.csv", usecols=["player_id", "contract", "exp"], dtype={"player_id": str}).set_index("player_id")
        except (OSError, ValueError):
            return
        for pid in walk:
            if pid in deals.index:
                row = deals.loc[[pid]].iloc[0]
                if row["contract"] == 1:
                    found[pid] += ("contract_hot",)
                elif row["contract"] >= BIG_DEAL_YEARS and row["exp"] >= VETERAN_EXP:
                    found[pid] += ("contract_slack",)


def for_match(sheets, game_id=None, playoff=False, save=None):
    """(traits {player_id: codes} ou None si coupés, grand match ?) pour les deux équipes d'un match."""
    save = _save(save)
    if not enabled(save):
        return None, False
    found = {}
    for sheet in sheets:
        for players in sheet.players.values():
            for p in players:
                codes = of(p.id, p.position)
                if codes:
                    found[p.id] = codes
    _situations(found, sheets, save)
    big = bool(playoff)
    if not big and game_id is not None:
        try:
            from Game import prime_time
            big = bool(prime_time.of_game(save, game_id).get("prime"))
        except Exception:  # noqa: BLE001 - sans calendrier des horaires (match d'exhibition, partie de test), match ordinaire
            big = False
    return found, big


def known(save, player_id, age=0, grade=0) -> bool:
    return (age >= VETERAN_AGE and grade >= VETERAN_GRADE) or int((save.get("traits_seen") or {}).get(player_id, 0)) >= SEEN_NEEDED


def observe(save, players):
    """Après une semaine : `players` = [(player_id, position)] de ceux qui ont joué sous vos yeux (votre équipe et vos adversaires)."""
    if not enabled(save):
        return
    seen = save.setdefault("traits_seen", {})
    for pid, position in players:
        if seen.get(pid, 0) < SEEN_NEEDED and of(pid, position):
            seen[pid] = seen.get(pid, 0) + 1


DIVA_MORALE = 3.0
MENTOR_BOOST, MENTOR_COST, MENTEE_AGE = 1.2, 0.85, 25
IRON_WEEKS, IRON_AGGRAVATE = 2, 0.2


def mentoring(ratings, team_of, save=None) -> dict:
    """{player_id: multiplicateur d'entraînement personnel} : les jeunes d'un vétéran « Mentor » (même équipe, même poste) progressent plus, lui moins."""
    if not enabled(_save(save)):
        return {}
    rows = [(str(p), team_of.get(p), pos, age) for p, pos, age in zip(ratings.index, ratings["position"], ratings["age"].fillna(26)) if p in team_of]
    mentors = {(t, pos): p for p, t, pos, age in rows if age >= MENTOR_AGE and "mentor" in of(p, pos)}
    mentees = {p: (t, pos) for p, t, pos, age in rows if age <= MENTEE_AGE and (t, pos) in mentors}
    out = {p: MENTOR_BOOST for p in mentees}
    out.update({mentors[k]: MENTOR_COST for k in set(mentees.values())})          # sans élève, il ne perd rien
    return out


def diva_morale(players, production, save=None) -> dict:
    """{player_id: points de moral} des divas : bien servies (production de la semaine), elles montent ; sinon, elles boudent."""
    if not enabled(_save(save)):
        return {}
    return {p: (DIVA_MORALE if production[p] >= 55 else -DIVA_MORALE) for p, pos in players if p in production and "diva" in of(p, pos)}


def plays_hurt(player_id, position, weeks, rng, save=None) -> int:
    """Iron man : une petite blessure ne lui fait pas manquer de match, sauf quand elle s'aggrave."""
    if 0 < weeks <= IRON_WEEKS and "iron_man" in of(player_id, position) and enabled(_save(save)):
        return weeks + 2 if rng.random() < IRON_AGGRAVATE else 0
    return weeks


def describe(codes) -> list:
    return [{"code": c, "label": TRAITS[c][0], "good": TRAITS[c][1], "bad": TRAITS[c][2]} for c in codes]


def view(save, player_id, position, age=0, grade=0, scouted=None):
    """Ce que la fiche montre : {"list": [...], "unknown": bool} ; None si coupés. `scouted` : palier de scouting d'un prospect."""
    if not enabled(save):
        return None
    codes = of(player_id, position)
    if age < MENTOR_AGE:                          # Mentor ne s'affiche que quand il agit
        codes = tuple(c for c in codes if c != "mentor")
    if scouted is not None:                       # prospect : vos scouts en repèrent une partie, et se trompent parfois sur le silence
        spotted = [c for c in codes if scouted >= 3 and _u("trait-scout", player_id, save.get("team"), c) < 0.3 + 0.12 * scouted]
        return {"list": describe(spotted), "unknown": not spotted}
    if known(save, player_id, age, grade):
        return {"list": describe(codes), "unknown": False}
    return {"list": [], "unknown": True}
