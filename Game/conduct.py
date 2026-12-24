"""
Caractère des joueurs : le tag « troublemaker » (3 niveaux), ses incidents et les suspensions.

Le niveau est un trait CACHÉ, stable, tiré de l'identifiant du joueur (comme consistency / clutch, voir FootballEngine/knowledge.py) : il suit le
prospect jusque dans la NFL. Répartition de la ligue : ~82 % sans histoire, 11 % Minor, 5 % Moderate, 2 % Major.

Niveaux (inspirés de la vraie vie : règlement de conduite, politique sur les substances, ligues de sanctions de la NFL) :
  1  Minor     « indiscipliné » : retards aux réunions, bagarres de vestiaire, excès de vitesse, publications polémiques. Amendes ; suspension rare
               (1 match) ; ~11 % d'incident par saison.
  2  Moderate  « récidiviste » : conduite en état d'ivresse, politique sur les substances, bagarres hors terrain. 2 à 4 matchs de suspension dans
               la plupart des cas ; ~27 % d'incident par saison.
  3  Major     « risque criminel » : violences, arme, arrestation, suspension indéfinie. 4 à 17 matchs ; ~50 % d'incident par saison.

Le niveau reste CACHÉ, pour vous comme pour l'IA. On ne l'apprend que par : (1) le scouting de palier 5 d'un prospect (lecture fiable ~80 %), (2) une
suspension passée (dossier public), (3) un événement aléatoire qui vous alerte sur un de vos joueurs (Players/character_known.csv).
Les prospects ont un dossier universitaire visible, semaine par semaine : blessures et incidents ont chacun un TAG de gravité (Minor / Moderate /
Major). Le dossier est incomplet : un Major peut avoir un dossier vierge, un joueur sans histoire peut avoir un petit incident isolé.
Les équipes IA en tiennent compte à la draft (Draft/session.py) avec un malus qui dépend de la philosophie de leur GM (character_tolerance :
Trouble_Averse / Neutral / Troublemaker_Risk_Taker, voir draft_penalty).
Les suspensions sont dans Players/suspensions.csv (matchs restants) et l'historique dans Players/conduct_log.csv ; un joueur suspendu ne joue pas
(Game/season._write_game_roster).
"""
import functools
import hashlib
import os
import random

import pandas as pd

from FootballEngine import knowledge

SUSPENSIONS_PATH = "Players/suspensions.csv"
LOG_PATH = "Players/conduct_log.csv"
KNOWN_PATH = "Players/character_known.csv"
KNOWN_COLUMNS = ["player_id", "level", "source", "year"]
SUSPENSION_COLUMNS = ["player_id", "weeks", "total", "reason"]
LOG_COLUMNS = ["year", "week", "player_id", "name", "team", "level", "incident", "games", "fine", "cut"]

LEVELS = {
    0: {"id": "clean", "label": "No story", "short": ""},
    1: {"id": "minor", "label": "Minor", "short": "Minor",
        "detail": "Indisciplined: tardiness, locker room fights, speeding, controversial posts. Fines; rare suspension (1 game)."},
    2: {"id": "moderate", "label": "Moderate", "short": "Moderate",
        "detail": "Repeat offender: DUI, substances, off-field fights. Suspensions of 2 to 4 games."},
    3: {"id": "major", "label": "Major", "short": "Major",
        "detail": "Criminal risk: violence, weapons, arrests. Suspensions of 4 to 17 games, or even indefinite."},
}
LEVEL_SHARE = ((0.82, 0), (0.93, 1), (0.98, 2), (1.01, 3))          # tirage cumulatif du niveau
WEEKLY_INCIDENT = {1: 0.007, 2: 0.018, 3: 0.040}                       # probabilité d'incident par semaine de saison (~11 / 27 / 50 % par saison)
# (texte, matchs min, matchs max, amende en milliers de $) ; la part des incidents qui entraînent une suspension dépend du niveau
INCIDENTS = {
    1: [("Repeated delays at team meetings", 0, 0, 25), ("Practice brawl", 0, 0, 20), ("Controversial social media post", 0, 0, 15),
        ("Speeding and reckless running", 0, 0, 10), ("Internal rule violation (curfew)", 1, 1, 30)],
    2: [("Driving under the influence (DUI)", 2, 3, 60), ("Violation of substance policy", 2, 4, 50), ("Bar fight", 1, 2, 40),
        ("Possession of an undeclared weapon", 2, 3, 55), ("Conduct policy violation", 1, 3, 45)],
    3: [("Arrested for violence", 6, 10, 150), ("Illegal weapon", 4, 8, 120), ("Domestic violence (league policy: minimum 6 games)", 6, 12, 200),
        ("Indefinite suspension (substances and conduct)", 17, 17, 250), ("Arrest after an altercation", 4, 6, 100)],
}
SUSPENSION_SHARE = {1: 0.60, 2: 0.80, 3: 0.95}     # part des incidents « à matchs » qui se soldent bien par une suspension (le reste : amende)


# ----------------------------------------------------------------------------- niveau (trait caché)
@functools.lru_cache(maxsize=50_000)
def _drawn_level(player_id) -> int:
    h = int(hashlib.sha1(f"character-{player_id}".encode()).hexdigest()[:12], 16)
    r = random.Random(h).random()
    return next(level for limit, level in LEVEL_SHARE if r < limit)


def character_level(player_id) -> int:
    """0 (sans histoire) à 3 (Major) ; stable pour un identifiant."""
    fixed = knowledge.fixed_trait(player_id, "character")                       # personnage emblématique : caractère écrit sur sa fiche
    if fixed is not None:
        return int(fixed)
    return _drawn_level(str(player_id))


def level_info(level):
    return {"level": int(level), **LEVELS[int(level)]}


# ----------------------------------------------------------------------------- suspensions
def load_suspensions():
    if not os.path.exists(SUSPENSIONS_PATH):
        return pd.DataFrame(columns=SUSPENSION_COLUMNS)
    return pd.read_csv(SUSPENSIONS_PATH, dtype={"player_id": str})


def suspended_weeks():
    """{player_id: matchs restants} des joueurs suspendus."""
    df = load_suspensions()
    return {p: int(w) for p, w in zip(df["player_id"], df["weeks"]) if int(w) > 0}


def _write(df):
    os.makedirs("Players", exist_ok=True)
    df.to_csv(SUSPENSIONS_PATH, index=False)


def load_log():
    if not os.path.exists(LOG_PATH):
        return pd.DataFrame(columns=LOG_COLUMNS)
    df = pd.read_csv(LOG_PATH, dtype={"player_id": str})
    if "cut" not in df.columns:                                   # anciens journaux (avant les renvois)
        df["cut"] = 0
    df["cut"] = df["cut"].fillna(0).astype(int)
    return df


def player_history(player_id):
    """Dossier public d'un joueur : ses incidents depuis son arrivée dans la ligue."""
    log = load_log()
    rows = log[log["player_id"] == str(player_id)]
    return [{"year": int(r.year), "week": int(r.week), "incident": r.incident, "games": int(r.games), "fine": int(r.fine), "cut": bool(r.cut)}
            for r in rows.itertuples()][::-1]                       # sans le niveau : il reste caché


def new_season():
    """Début de saison : les suspensions de l'an dernier sont purgées (les indéfinies aussi : un nouveau départ)."""
    if os.path.exists(SUSPENSIONS_PATH):
        _write(pd.DataFrame(columns=SUSPENSION_COLUMNS))


def draw_incident(level, rng):
    """(texte, matchs de suspension, amende en $) d'un incident de ce niveau ; rng : numpy Generator."""
    text, lo, hi, fine = INCIDENTS[level][int(rng.integers(len(INCIDENTS[level])))]
    games = int(rng.integers(lo, hi + 1)) if hi > 0 and rng.random() < SUSPENSION_SHARE[level] else 0
    return text, games, fine * 1000


def week_update(save, week, players, rng):
    """
    Après une semaine de matchs : les suspendus purgent un match, puis les joueurs sous contrat peuvent commettre un incident.
    players : DataFrame (player_id, name, team_name). Retourne la liste des incidents de la semaine (dicts du journal).
    """
    sus = load_suspensions()
    if len(sus):
        sus["weeks"] = (sus["weeks"].astype(int) - 1).clip(lower=0)
        sus = sus[sus["weeks"] > 0]
    served = set(sus["player_id"]) if len(sus) else set()
    new_rows, events = [], []
    from Game import personas
    risk = personas.risks(save)                                            # rachat et rechute : le risque d'un repenti n'est plus celui de son niveau
    from Game import special_skills
    from Game import skill_tree
    iron = special_skills.iron_teams(save)                                 # head coach à la main de fer : moins d'incidents
    user = save.get("team") if skill_tree.K.roles(save) else None
    mine, quiet = skill_tree.incident_factors(save)                        # arbres de compétences de votre coach (Game/skill_tree.py)
    strict = skill_tree.RULES_RISK if skill_tree.owns(save, "house_rules") else special_skills.IRON_RISK
    discreet = skill_tree.owns(save, "quiet_room")
    for pid, name, team in zip(players["player_id"].astype(str), players["name"], players["team_name"]):
        level = character_level(pid)
        own = team == user
        if not level or pid in served or rng.random() >= WEEKLY_INCIDENT[level] * risk.get(pid, 1.0) * ((strict if own else special_skills.IRON_RISK) if team in iron else 1.0) * (mine if own else 1.0) or own and pid in quiet:
            continue
        text, games, fine = draw_incident(level, rng)
        if own and discreet and games:                                     # Quiet Room : l'affaire se règle à la maison
            games = max(1, games - 1)
        event = {"year": int(save["year"]), "week": int(week), "player_id": pid, "name": name, "team": team, "level": level, "incident": text,
                 "games": games, "fine": fine, "cut": 0}
        events.append(event)
        if games:
            new_rows.append({"player_id": pid, "weeks": games, "total": games, "reason": text})
    cut_ids = release_after_incidents(save, week, events, players, rng)
    if cut_ids:
        sus = sus[~sus["player_id"].isin(cut_ids)] if len(sus) else sus
        new_rows = [r for r in new_rows if r["player_id"] not in cut_ids]
    if new_rows:
        sus = pd.concat([sus, pd.DataFrame(new_rows)], ignore_index=True)
    _write(sus if len(sus) else pd.DataFrame(columns=SUSPENSION_COLUMNS))
    if events:
        os.makedirs("Players", exist_ok=True)
        log = pd.concat([load_log(), pd.DataFrame([{k: v for k, v in e.items() if k in LOG_COLUMNS} for e in events])], ignore_index=True)
        log.to_csv(LOG_PATH, index=False)
    for e in (e for e in events if e["team"] == save.get("team")):         # nouvelles de votre équipe (le niveau reste caché sauf suspension)
        if e.get("cut"):
            continue                                                       # l'avis « votre GM a coupé » a déjà été ajouté
        tail = f": suspended {e['games']} game{'s' if e['games'] > 1 else ''}" if e["games"] else ": fined"
        extra = f" His file is now public: profile {LEVELS[e['level']]['label']}." if e["games"] else ""
        save.setdefault("notices", []).append({"year": save["year"], "week": int(week), "text": f"{e['name']} — {e['incident']}{tail}.{extra}"})
    tip_off(save, week, players, rng)
    return events


TIP_CHANCE = 0.035                 # par semaine et par joueur à problème de votre équipe : un proche du joueur ou du staff vous alerte


# ----------------------------------------------------------------------------- renvoi après un gros incident
CUT_BASE = {3: 0.60, 2: 0.0}              # probabilité de base de renvoi selon la gravité de l'incident (Major : l'équipe se sépare souvent du joueur)
CUT_MODERATE_GAMES = 3                    # un incident Moderate coûtant au moins 3 matchs dérange aussi (probabilité 0,15)
CUT_STANCE = {"Trouble_Averse": 1.6, "Neutral": 1.0, "Troublemaker_Risk_Taker": 0.4}
CUT_REPEAT = 1.5                          # récidiviste (incident déjà au dossier)
CUT_STAR_PROTECTION = 0.5                 # un joueur du top 10 % de son poste est mieux protégé
CUT_MIN_AT_POSITION = {"QB": 3, "RB": 3, "WR": 5, "TE": 3, "OL": 8, "DL": 7, "LB": 5, "CB": 5, "S": 4, "K": 1, "P": 1}   # on ne vide jamais un poste


def cut_probability(event, stance, repeat, star):
    """Chance que l'équipe se sépare du joueur après cet incident (0 pour un incident anodin)."""
    base = CUT_BASE.get(event["level"], 0.0)
    if event["level"] == 2 and event["games"] >= CUT_MODERATE_GAMES:
        base = 0.15
    if event["level"] == 1 and event["games"] >= 1:
        base = 0.0
    p = base * CUT_STANCE[stance] * (CUT_REPEAT if repeat else 1.0) * (CUT_STAR_PROTECTION if star else 1.0)
    return min(0.95, p)


def release_after_incidents(save, week, events, players, rng):
    """
    Gros incident qui dérange l'équipe : l'équipe peut couper le joueur (masse salariale morte), selon la philosophie de son GM (Trouble_Averse
    renvoie plus vite). Équipes IA seulement ; en mode GM, la décision vous revient pour VOTRE équipe. Retourne l'ensemble des joueurs renvoyés.
    """
    from Game import modes
    from Game.core import release_contract
    if not events or not {"team", "position", "grade"}.issubset(players.columns):
        return set()
    stances = team_stances(players["team_name"].unique())
    history = load_log()
    by_id = players.drop_duplicates("player_id").set_index("player_id")
    ranks = players.assign(rank=players.groupby("position")["grade"].rank(ascending=False, pct=True)).drop_duplicates("player_id").set_index("player_id")["rank"]
    counts = players.groupby(["team", "position"]).size().to_dict()
    cut = set()
    for e in events:
        pid, team = e["player_id"], e["team"]
        if team == save.get("team") and modes.controls_gm(save):
            continue                                                       # votre équipe : à vous de décider
        if pid not in by_id.index:
            continue
        row = by_id.loc[pid]
        key = (row["team"], row["position"])
        if counts.get(key, 0) <= CUT_MIN_AT_POSITION.get(row["position"], 2):
            continue
        repeat = len(history[(history["player_id"] == pid)]) > 0
        star = float(ranks.get(pid, 1.0)) <= 0.10
        if rng.random() < cut_probability(e, stances.get(team, "Neutral"), repeat, star):
            try:
                release_contract(int(row["team"]), pid, int(save["year"]))
            except ValueError:
                continue
            e["cut"] = 1
            cut.add(pid)
            counts[key] -= 1
            e["cut_text"] = f"{team} cut {e['name']} after: {e['incident']}."
            if team == save.get("team"):                                   # mode Coach : votre GM IA s'est séparé du joueur
                save.setdefault("notices", []).append({"year": save["year"], "week": int(week), "text": f"Your GM cut {e['name']} after: {e['incident']}."})
    return cut


def tip_off(save, week, players, rng):
    """Événement aléatoire : on vous apprend le profil d'un de vos joueurs à problème (le niveau devient connu de vous)."""
    team = save.get("team")
    if not team:
        return
    known = load_known()
    seen = set(known["player_id"]) if len(known) else set()
    for pid, name, t in zip(players["player_id"].astype(str), players["name"], players["team_name"]):
        if t != team or pid in seen:
            continue
        level = character_level(pid)
        if level and rng.random() < TIP_CHANCE:
            reveal(pid, level, "tip", save["year"])
            save.setdefault("notices", []).append({"year": save["year"], "week": int(week),
                                                   "text": f"A locker room insider alerts you: {name} has problematic behavior (profile {LEVELS[level]['label']})."})


# ----------------------------------------------------------------------------- ce que VOUS savez du caractère d'un joueur
def load_known():
    if not os.path.exists(KNOWN_PATH):
        return pd.DataFrame(columns=KNOWN_COLUMNS)
    return pd.read_csv(KNOWN_PATH, dtype={"player_id": str})


def reveal(player_id, level, source, year):
    """Enregistre que vous connaissez (ou croyez connaître : scouting) le niveau d'un joueur. Une lecture plus sûre remplace une moins sûre."""
    df = load_known()
    df = df[df["player_id"] != str(player_id)]
    df = pd.concat([df, pd.DataFrame([{"player_id": str(player_id), "level": int(level), "source": source, "year": int(year)}])], ignore_index=True)
    os.makedirs("Players", exist_ok=True)
    df.to_csv(KNOWN_PATH, index=False)


def known_character(player_id):
    """{'level', 'source'} si vous connaissez le niveau (suspension passée > alerte > lecture de scouting), sinon None. Jamais de fuite du vrai niveau."""
    pid = str(player_id)
    log = load_log()
    if len(log[(log["player_id"] == pid) & (log["games"] > 0)]):
        return {"level": character_level(pid), "source": "suspension"}
    known = load_known()
    row = known[known["player_id"] == pid]
    if len(row):
        r = row.iloc[-1]
        return {"level": int(r["level"]), "source": r["source"]}
    return None


def known_levels(player_ids):
    """{player_id: niveau} des joueurs dont vous connaissez le caractère (pour l'effectif)."""
    log = load_log()
    suspended = set(log[log["games"] > 0]["player_id"])
    known = load_known()
    out = {p: int(l) for p, l in zip(known["player_id"], known["level"])}
    ids = {str(p) for p in player_ids}
    out.update({p: character_level(p) for p in suspended & ids})
    return {p: l for p, l in out.items() if p in ids}


# ----------------------------------------------------------------------------- dossier universitaire d'un prospect
BODY_PARTS = ["cheville", "genou", "ischio-jambier", "shoulder", "poignet", "odds", "pied", "mollet"]
# (texte, gravité 1-3) : la gravité est celle du TAG visible ; le niveau caché du joueur influence ce qui arrive, pas ce qu'on voit
COLLEGE_INCIDENTS = {0: [("Late for a team meeting (warning)", 1)],
                     1: [("Suspended 1 game by his university (internal rule)", 1), ("Locker room brawl", 1), ("Speeding ticket", 1)],
                     2: [("Suspended for 2 games (substance violation)", 2), ("Suspended for DUI", 2), ("Bar fight", 2)],
                     3: [("Suspended for violence (charges dropped)", 3), ("Suspended for 4 games (driving)", 2), ("Unlicensed weapon", 3),
                         ("Temporarily excluded from the team", 3)]}
COLLEGE_RECORD_CHANCE = {0: 0.03, 1: 0.30, 2: 0.60, 3: 0.65}
COLLEGE_WEEKS = 12
SEVERITY = {1: "Minor", 2: "Moderate", 3: "Major"}


def injury_severity(games):
    """Gravité du tag d'une blessure universitaire selon les matchs manqués : 1-2 Minor, 3-5 Moderate, 6 et plus Major."""
    return 1 if games <= 2 else (2 if games <= 5 else 3)


def college_record(player_id, year, durability=70.0, until_week=COLLEGE_WEEKS):
    """
    Dossier d'un prospect pendant la saison universitaire (même tirage à chaque affichage ; seuls les événements déjà survenus à `until_week`
    sont visibles). Chaque blessure et chaque incident porte un TAG de gravité (Minor / Moderate / Major). La durabilité rend les blessures plus
    ou moins fréquentes, mais la malchance compte. Le dossier est incomplet : un Major peut être vierge, un joueur sans histoire peut avoir un
    petit incident isolé.
    """
    h = int(hashlib.sha1(f"college-{player_id}-{year}".encode()).hexdigest()[:12], 16)
    r = random.Random(h)
    lam = max(0.12, 0.9 - 0.011 * (float(durability) - 50.0))
    n_inj = sum(1 for _ in range(6) if r.random() < lam / 6.0)                # ~ Poisson(lam) plafonné à 6
    injuries = []
    for _ in range(min(3, n_inj)):
        games = r.choice([1, 1, 2, 2, 3, 4, 6])
        injuries.append({"week": r.randint(1, COLLEGE_WEEKS), "weeks": games, "part": r.choice(BODY_PARTS), "severity": injury_severity(games)})
    level = character_level(player_id)
    incidents = []
    if r.random() < COLLEGE_RECORD_CHANCE[level]:
        for _ in range(2 if level >= 2 and r.random() < 0.35 else 1):
            text, sev = r.choice(COLLEGE_INCIDENTS[level])
            incidents.append({"week": r.randint(1, COLLEGE_WEEKS), "text": text, "severity": sev})
    seen, unique = set(), []
    for inc in incidents:
        if inc["text"] not in seen:
            seen.add(inc["text"])
            unique.append(inc)
    return {"injuries": sorted((i for i in injuries if i["week"] <= until_week), key=lambda x: x["week"]),
            "incidents": sorted((i for i in unique if i["week"] <= until_week), key=lambda x: x["week"])}


def read_level(player_id, team, year):
    """Lecture du niveau par vos scouts (palier 5) : juste dans ~80 % des cas, sinon à un cran près ; stable pour une équipe / une année."""
    true = character_level(player_id)
    r = random.Random(int(hashlib.sha1(f"read-{player_id}-{team}-{year}".encode()).hexdigest()[:12], 16))
    if r.random() < 0.80:
        return true
    return max(0, min(3, true + r.choice([-1, 1])))


# ----------------------------------------------------------------------------- philosophie de GM : malus d'évaluation à la draft
STANCES = {"Trouble_Averse": "Trouble Averse", "Neutral": "Neutral", "Troublemaker_Risk_Taker": "Troublemaker Risk-Taker"}
STANCE_LIMITS = (35, 65)               # character_tolerance <= 35 : averse ; >= 65 : risk taker
# malus (points de note totale) selon la gravité connue (1 à 3) : les GM prudents fuient les problèmes, les preneurs de risque s'en moquent
CHARACTER_PENALTY = {"Trouble_Averse": {1: 3.0, 2: 8.0, 3: 18.0}, "Neutral": {1: 1.0, 2: 4.0, 3: 10.0}, "Troublemaker_Risk_Taker": {1: 0.0, 2: 1.0, 3: 3.0}}
INJURY_PENALTY = {1: 0.5, 2: 2.0, 3: 5.0}                        # blessure universitaire : malus de base ...
INJURY_STANCE = {"Trouble_Averse": 1.5, "Neutral": 1.0, "Troublemaker_Risk_Taker": 0.4}      # ... modulé par la même philosophie
AI_BACKGROUND_CHECK = 0.30            # chance qu'une équipe IA découvre le vrai niveau d'un prospect (enquête de moralité) ; sinon seul le public compte


def stance_of(tolerance):
    return "Trouble_Averse" if tolerance <= STANCE_LIMITS[0] else ("Troublemaker_Risk_Taker" if tolerance >= STANCE_LIMITS[1] else "Neutral")


def team_tolerance(team):
    """character_tolerance (0 = très prudent, 100 = preneur de risque) du GM de l'équipe ; tirée de l'équipe si le GM n'a pas encore ce trait (anciennes parties)."""
    try:
        from Game import gm
        g = gm.by_team().get(team)
    except Exception:  # noqa: BLE001 - sans fichier de GM
        g = None
    if g is not None and "character_tolerance" in g and not pd.isna(g["character_tolerance"]):
        return float(g["character_tolerance"])
    h = int(hashlib.sha1(f"tolerance-{team}".encode()).hexdigest()[:12], 16)
    return float(min(100, max(0, round(random.Random(h).gauss(50, 22)))))


def team_stance(team):
    return stance_of(team_tolerance(team))


def ai_knows_level(team, player_id, year):
    """Niveau caché que cette équipe IA a découvert (enquête de moralité, ~30 %) ou 0."""
    h = int(hashlib.sha1(f"check-{team}-{player_id}-{year}".encode()).hexdigest()[:12], 16)
    return character_level(player_id) if random.Random(h).random() < AI_BACKGROUND_CHECK else 0


def draft_penalty(stance, record, true_level_known=0):
    """
    Malus (points de note totale) qu'une équipe de cette philosophie applique à un prospect. record : dossier universitaire visible (public) ;
    true_level_known : niveau caché si l'équipe l'a découvert. Gravité retenue = la pire entre les incidents visibles et le niveau découvert.
    """
    sev = max([i["severity"] for i in record["incidents"]] + [int(true_level_known)])
    pen = CHARACTER_PENALTY[stance].get(sev, 0.0)
    pen += sum(INJURY_PENALTY[i["severity"]] for i in record["injuries"]) * INJURY_STANCE[stance]
    return pen


# ----------------------------------------------------------------------------- évaluation des joueurs de la ligue par les équipes IA (contrats, échanges, free agency)
PRO_SCALE = 0.5                  # les notes des joueurs pro pèsent plus : le malus est la moitié de celui d'un prospect
RESIGN_REFUSAL = 6.0             # malus à partir duquel une équipe IA ne re-signe / ne prolonge plus le joueur


def public_severities():
    """{player_id: gravité du pire incident public (journal de la ligue)} : tout le monde voit les incidents et les suspensions."""
    log = load_log()
    if log.empty:
        return {}
    return {p: int(v) for p, v in log.groupby("player_id")["level"].max().items()}


def team_stances(teams=None):
    """{équipe: philosophie} lue une seule fois (anciens GM sans trait : tirée de l'équipe)."""
    try:
        from Game import gm
        gms = gm.by_team()
    except Exception:  # noqa: BLE001
        gms = {}
    out = {}
    for t in (teams if teams is not None else gms):
        g = gms.get(t)
        if g is not None and "character_tolerance" in g and not pd.isna(g["character_tolerance"]):
            out[t] = stance_of(float(g["character_tolerance"]))
        else:
            h = int(hashlib.sha1(f"tolerance-{t}".encode()).hexdigest()[:12], 16)
            out[t] = stance_of(float(min(100, max(0, round(random.Random(h).gauss(50, 22))))))
    return out


class CharacterView:
    """
    Ce que les équipes IA pensent du caractère des joueurs : le public (incidents, suspensions) + une enquête de moralité qui révèle le vrai niveau
    environ 3 fois sur 10 (par équipe). Le malus qui en découle dépend de la philosophie du GM (Trouble_Averse / Neutral / Troublemaker_Risk_Taker).
    """

    def __init__(self, year, teams):
        self.year = int(year)
        self.public = public_severities()
        self.stance = team_stances(list(teams))
        self._level = {}

    def level(self, pid):
        if pid not in self._level:
            self._level[pid] = character_level(pid)
        return self._level[pid]

    def severity(self, team, pid):
        sev = self.public.get(pid, 0)
        if self.level(pid):
            sev = max(sev, ai_knows_level(team, pid, self.year))
        return sev

    def penalty(self, team, pid):
        """Points de note totale retirés par `team` à ce joueur (0 si rien de connu)."""
        sev = self.severity(team, pid)
        return CHARACTER_PENALTY[self.stance.get(team, "Neutral")].get(sev, 0.0) * PRO_SCALE if sev else 0.0
