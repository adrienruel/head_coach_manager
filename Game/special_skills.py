"""
Compétences spéciales du head coach et du GM (Specs/spec_personnages_vivants.md, lot 4), et scènes avec les joueurs.

  Head coach  Big Brother     parler à un joueur à problèmes : la réussite augmente ses chances de tourner la page (Game/personas.py), sans la garantir
              Leader of Men   relever un vestiaire au plus bas, une fois par saison
              Teacher         prendre un rookie à part : il apprend plus vite, le reste de l'équipe perd une séance de jeux
              Iron Fist       permanent : moins d'incidents, les plus sensibles y perdent du moral
              Offensive / Defensive Strategist   permanent : le plan de match de ce côté vaut 15 % de plus (leurs arbres : Game/strategy_perks.py)
  Les deux    Smooth Talker   permanent : ce que vos mots vous coûtent devant la presse baisse d'un tiers
  GM          Closer          convaincre un joueur attiré par l'argent avec une promesse ; elle se juge en fin de saison
              Investigator    faire enquêter sur un joueur ; la réponse est parfois fausse
              Shark           permanent : de meilleurs termes en échange, que chaque échange conclu use pour la saison

Chacune est la racine d'un arbre (Game/skill_tree.py) : les autres et leurs branches s'achètent avec les points de progression.
Vos compétences sont dans la sauvegarde : save["skills"] = {"hc": [...], "gm": [...], "nodes": [...]}. Une à la création.
Les coachs et GM de l'IA en ont aussi, tirées de leur identifiant et de leurs attributs (rien à stocker, donc valable dans les parties en cours) ; leurs effets sont automatiques.
Le code décide de tout ; les répliques ne sont que des mots. Se désactive : save["special_skills"] = False (Season > Settings), ou SKILLS=off.
"""
import hashlib
import os

import pandas as pd

from Game.core import write_save

SKILLS = {
    "big_brother": {"role": "hc", "name": "Big Brother", "icon": "🫂", "text": "Talk to a troubled player to help him turn the page.", "limit": "One talk per player per season. He may take it badly, and word may get out."},
    "leader": {"role": "hc", "name": "Leader of Men", "icon": "🔥", "text": "Lift a locker room that has hit bottom.", "limit": "Once per season, only when morale is low."},
    "teacher": {"role": "hc", "name": "Teacher", "icon": "📘", "text": "Take a rookie aside: he learns the playbook much faster.", "limit": "Once per week. The rest of the team loses one playbook session."},
    "iron_fist": {"role": "hc", "name": "Iron Fist", "icon": "✊", "text": "Always on: fewer incidents in your locker room.", "limit": "Sensitive players lose a little morale every week."},
    "off_mind": {"role": "hc", "name": "Offensive Strategist", "icon": "📋", "text": "Always on: your game plan's offensive focuses are worth 15% more.", "limit": "A focus is still a bet on what the defense does: read the film wrong and it costs you more too."},
    "def_mind": {"role": "hc", "name": "Defensive Strategist", "icon": "🛡️", "text": "Always on: your game plan's defensive focuses are worth 15% more.", "limit": "A focus is still a bet on what the offense calls: read the film wrong and it costs you more too."},
    "silver_tongue": {"role": "any", "name": "Smooth Talker", "icon": "🎙️", "text": "Always on: what your words cost you in front of the press drops by a third.", "limit": "The fans, the owner and your players still hear everything."},
    "smooth_talker": {"role": "gm", "name": "Closer", "icon": "🤝", "text": "Win over a player who follows the money without paying more.", "limit": "Three talks per season. You make a promise, and he will hold you to it."},
    "investigator": {"role": "gm", "name": "Investigator", "icon": "🕵️", "text": "Have someone look into a player's character, or how sincere he is.", "limit": "Three times per season. The answer is sometimes wrong."},
    "shark": {"role": "gm", "name": "Shark", "icon": "🦈", "text": "Always on: better terms in trades.", "limit": "Every trade you close makes the other GMs warier until next season."},
}
NEEDS = {"leader": "team_chemistry", "teacher": "playbook_learning"}          # arbres qui n'ont plus d'objet quand ce module est coupé (Game/versions.py)
ROLE_LABEL = {"hc": "Head coach", "gm": "GM"}

# grand frère
TALK = {"listen": ("Listen to him", "Close the door and let him talk"), "firm": ("Set him straight", "Tell him what happens next time"),
        "trust": ("Give him a role", "Ask him to look after a younger player")}
TALK_BONUS, AI_TALK_BONUS = 0.20, 0.10              # ajouté à la chance de rachat de fin de saison (personas.reform_chance)
TALK_MORALE, TALK_HURT, LEAK = 4.0, 8.0, 0.35
READ_ERROR = 0.10                                   # erreur de lecture de l'estimation affichée
# meneur d'hommes
LOW_MORALE = 50.0                                   # moral moyen des titulaires sous lequel on peut parler au vestiaire (60 = neutre)
AI_LOW_MORALE = 46.0
SPEECH = {"blame": ("Take the blame", "This one is on me, not on you"), "challenge": ("Challenge them", "Look at the man next to you"),
          "together": ("Us against the world", "Nobody out there believes in us")}
SPEECH_LIFT = (5.0, 7.0)                            # moral gagné : base, et part qui dépend du ton choisi
# pédagogue
LESSON_RATE, TUTORED = 0.10, 1.25                   # part du chemin restant apprise en une séance ; coach de l'IA : ses rookies apprennent 25 % plus vite
# main de fer
IRON_RISK, IRON_SENSITIVE, IRON_MORALE = 0.70, 68.0, 0.6
# beau parleur
MONEY_LOYALTY = 40.0                                # loyauté sous laquelle un joueur suit surtout l'argent
CHARMS, CHARM_FACTOR, AI_CHARM = 3, 0.90, 0.985
PROMISES = {"starter": ("You will start", "He expects a full season as a starter"), "winner": ("We will win", "He expects at least 10 wins")}
WINS_PROMISED, KEPT_MORALE, BROKEN_MORALE = 10, 8.0, 20.0
# enquêteur
PROBES, PROBE_TRUE = 3, 0.80
# requin
SHARK_SKILL, SHARK_WEAR, SHARK_FLOOR, AI_SHARK = 12.0, 4.0, -6.0, 6.0

_AI = {"key": None, "teams": {}}


# ---------------------------------------------------------------- qui a quoi
def enabled(save=None):
    return os.environ.get("SKILLS", "").lower() != "off" and bool((save or {}).get("special_skills", True))


def _u(*parts):
    """Tirage stable entre 0 et 1 pour cette combinaison."""
    return int(hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:12], 16) / 16 ** 12


def of_person(person_id, role, attrs, reformed=False):
    """Compétences d'un coach ou d'un GM de l'IA : une sur trois environ n'en a aucune, deux au plus."""
    a = lambda k, d: float(attrs.get(k) if attrs.get(k) == attrs.get(k) and attrs.get(k) is not None else d)      # noqa: E731
    odds = ({"big_brother": 0.80 if reformed else 0.12 + 0.006 * (a("team_chemistry", 70) - 70), "leader": 0.14 + 0.007 * (a("team_chemistry", 70) - 70),
             "teacher": 0.14 + 0.007 * (a("teaching", 70) - 70), "iron_fist": 0.14 + 0.008 * (a("discipline", 70) - 70),
             "off_mind": 0.08 + 0.006 * (a("gameplanning", 70) - 70), "def_mind": 0.08 + 0.006 * (a("gameplanning", 70) - 70)} if role == "hc" else
            {"smooth_talker": 0.18 + 0.006 * (a("negotiation", 55) - 55), "shark": 0.18 + 0.006 * (a("trading", 55) - 55), "investigator": 0.18})
    got = [(odds[k] - _u("skill", person_id, k), k) for k in odds if _u("skill", person_id, k) < max(0.03, min(0.85, odds[k]))]
    return [k for _, k in sorted(got, reverse=True)[:2]]


def _files_key():
    out = [os.getcwd()]
    for p in ("Coaches/team_coaches.csv", "Coaches/coaches.csv", "Teams/gms.csv", "Players/personas.csv"):
        out.append(os.stat(p).st_mtime_ns if os.path.exists(p) else 0)
    return tuple(out)


def _ai_teams():
    """{équipe: ensemble de compétences} du head coach et du GM inscrits dans les fichiers de la ligue."""
    key = _files_key()
    if _AI["key"] == key:
        return _AI["teams"]
    from Coaches import coach_legends
    from Game import personas
    from Game.oc_career import USER_COACH_ID
    teams, clean = {}, {p for p, d in personas.load().items() if d.get("state") in ("reformed", "settled")}
    if os.path.exists("Coaches/team_coaches.csv") and os.path.exists("Coaches/coaches.csv"):
        tc = pd.read_csv("Coaches/team_coaches.csv")
        co = pd.read_csv("Coaches/coaches.csv").drop_duplicates("coach_id").set_index("coach_id")
        for r in tc[tc["Position"] == "HC"].itertuples():
            if r.Coach in co.index and r.Coach != USER_COACH_ID:
                c = co.loc[r.Coach].to_dict()
                known = coach_legends.skill(r.Coach)                          # coach emblématique : la compétence de sa fiche
                teams.setdefault(r.Team, set()).update(of_person(r.Coach, "hc", c, str(c.get("former_player_id")) in clean) if known is None else {known} - {""})
    if os.path.exists("Teams/gms.csv"):
        for g in pd.read_csv("Teams/gms.csv").to_dict("records"):
            if isinstance(g.get("Team"), str) and g["Team"]:
                teams.setdefault(g["Team"], set()).update(of_person(g["gm_id"], "gm", g))
    _AI.update(key=key, teams=teams)
    return teams


def roles(save):
    """Les rôles que vous tenez : le head coach de votre équipe, son GM."""
    from Game import modes
    out = []
    if not save or not save.get("team") or save.get("unemployed"):
        return out
    if modes.mode_of(save) != "gm" and modes.controls_coach(save):
        if modes.mode_of(save) != "career" or _coaches_as_head(save):
            out.append("hc")
    if modes.controls_gm(save):
        out.append("gm")
    return out


def _coaches_as_head(save):
    from Game.oc_career import USER_COACH_ID
    try:
        tc = pd.read_csv("Coaches/team_coaches.csv")
    except OSError:
        return False
    return bool(((tc["Coach"] == USER_COACH_ID) & (tc["Position"] == "HC") & (tc["Team"] == save["team"])).any())


def alive(skill):
    from FootballEngine import knowledge as KN
    return skill not in NEEDS or KN.module_on(NEEDS[skill])


def mine(save):
    """Vos compétences actives (celles des rôles que vous tenez en ce moment)."""
    if not enabled(save):
        return []
    sk, held = save.get("skills") or {}, roles(save)
    own = [k for r in held for k in sk.get(r, []) if k in SKILLS and alive(k)]
    return own + [k for k in {*sk.get("hc", []), *sk.get("gm", [])} - set(own) if held and SKILLS.get(k, {}).get("role") == "any"]          # celle des deux rôles vous suit de l'un à l'autre


def has(save, skill):
    return skill in mine(save)


def ai_has(save, team, skill, teams=None):
    """Compétence automatique de l'équipe : son coach ou son GM de l'IA (dans votre équipe, seulement pour le rôle que vous ne tenez pas).
    `teams` : résultat de `_ai_teams`, à passer dans une boucle sur les équipes (évite de revérifier les fichiers à chaque tour)."""
    if not enabled(save) or skill not in (_ai_teams() if teams is None else teams).get(team, ()):
        return False
    return team != (save or {}).get("team") or SKILLS[skill]["role"] not in roles(save)


def choices(save, role):
    """Compétences (racines d'arbres) qu'il vous reste à apprendre dans ce rôle."""
    sk = save.get("skills") or {}
    own = {*sk.get("hc", []), *sk.get("gm", [])}
    return [k for k, s in SKILLS.items() if s["role"] in (role, "any") and k not in own and alive(k)] if role in roles(save) else []


def at_creation(mode_has, picked):
    """Valide le choix fait à la création : {"hc": id, "gm": id}. Un rôle sans choix en fera un plus tard."""
    out = {}
    for role, skill in (picked or {}).items():
        if not skill or role not in mode_has:
            continue
        if SKILLS.get(skill, {}).get("role") not in (role, "any"):
            raise ValueError("Unknown special skill.")
        if [skill] not in out.values():                                      # la même pour les deux rôles : elle ne compte qu'une fois, l'autre choix reste ouvert
            out[role] = [skill]
    return out


# ---------------------------------------------------------------- outils
def _used(save, skill):
    """Usages de la saison de cette compétence : dict modifiable."""
    box = save.setdefault("skill_used", {})
    if box.get("year") != save["year"]:
        box.clear()
        box["year"] = save["year"]
    return box.setdefault(skill, {})


def _peek(save, skill):
    box = save.get("skill_used") or {}
    return box.get(skill, {}) if box.get("year") == save.get("year") else {}


def _person(player_id):
    df = pd.read_csv("Players/all_players_ratings.csv", dtype={"player_id": str})
    df = df[df["player_id"] == str(player_id)]
    if df.empty:
        raise ValueError("Unknown player.")
    return df.iloc[0]


def _team_of(player_id):
    from Game.personas import _teams
    return _teams().get(str(player_id))


def _add_morale(changes):
    """{player_id: points} ajoutés au moral. Écrit Players/player_status.csv une fois."""
    from Game import chemistry
    if not changes or not chemistry.on():
        return
    st = chemistry.load_status()
    if st.empty:
        return
    if "morale" not in st.columns:
        st["morale"] = float("nan")
    d = st["player_id"].astype(str).map(changes)
    hit = d.notna()
    st.loc[hit, "morale"] = (st.loc[hit, "morale"].fillna(chemistry.MORALE_START) + d[hit]).clip(5.0, 98.0).round(1)
    chemistry.write_status(st)


def _traits(player_id, row):
    from FootballEngine import knowledge as KN
    exp = float(row["exp"]) if row.get("exp") == row.get("exp") and row.get("exp") is not None else 0.0
    exp = exp if exp > 0 else max(0.0, float(row["age"]) - 22.0)                      # colonne pas toujours tenue à jour (chemistry._frame)
    return {"sens": KN.sensitivity(player_id), "lead": KN.leadership(player_id, exp), "loyal": KN.loyalty(player_id), "age": int(row["age"]),
            "drive": float(row["drive"]) if row.get("drive") == row.get("drive") else 60.0}


def _coach_attr(name, default=60.0):
    from Game.oc_career import USER_COACH_ID
    try:
        co = pd.read_csv("Coaches/coaches.csv")
        return float(co[co["coach_id"] == USER_COACH_ID].iloc[0][name])
    except (OSError, IndexError, KeyError, ValueError):
        return default


def _label(p):
    return "Good" if p >= 0.62 else "Uncertain" if p >= 0.40 else "Slim"


def _say(options, *seed):
    return options[int(_u("line", *seed) * len(options)) % len(options)]


# ---------------------------------------------------------------- 1. grand frère
def talk_chance(how, t, chem=60.0, discipline=60.0, falls=0):
    """Chance que la conversation porte. Écouter touche les sensibles, recadrer les autres, responsabiliser ceux qui ont l'étoffe d'un cadre."""
    p = 0.46 + 0.004 * (chem - 60.0) + 0.012 * min(8, max(-3, t["age"] - 24)) + 0.002 * (t["drive"] - 60.0)
    p += {"listen": 0.007 * (t["sens"] - 50.0), "firm": -0.006 * (t["sens"] - 50.0) + 0.005 * (discipline - 60.0), "trust": 0.008 * (t["lead"] - 52.0)}[how]
    return max(0.10, min(0.85, p - 0.12 * bool(falls)))


TALK_LINES = {
    ("listen", True): ["He looks at the floor for a long time, then he talks for an hour. Nobody had asked him before.", "\"You're the first one who didn't start with a lecture.\" He stays until the lights go out."],
    ("listen", False): ["He answers every question with one word and checks the clock.", "\"Is this going in a file?\" The conversation never really starts."],
    ("firm", True): ["He takes it without a word. At the door he stops: \"Fair enough, Coach.\"", "\"Good. I'd rather hear it from you than read it.\" He is the first one at practice the next day."],
    ("firm", False): ["He stands up before you are done. \"You don't know a thing about me.\"", "He nods, too fast. By lunch the whole building knows he is furious."],
    ("trust", True): ["He frowns, then he smiles. \"You want ME to look after the kid?\" He has already sat down next to him at dinner.", "\"Nobody ever trusted me with anything.\" He writes the rookie's number on his hand."],
    ("trust", False): ["\"I have enough problems of my own, Coach.\" The kid eats alone that night.", "He says yes to end the meeting. Two days later he has already missed the first session."],
}


def _talk_target(save, player_id):
    from Game import personas
    d = personas.load().get(str(player_id)) or {}
    if not personas.enabled(save) or d.get("state") not in ("troubled", "relapsed") or _team_of(player_id) != save.get("team"):
        return None
    return d


def _talk(save, player_id, how):
    from Game import chemistry
    from Game import personas
    d = _talk_target(save, player_id)
    if d is None:
        raise ValueError("This talk is for a troubled player of your team.")
    if how not in TALK:
        raise ValueError("Unknown approach.")
    if (d.get("talk") or {}).get("year") == save["year"]:
        raise ValueError("You already had this talk this season.")
    row = _person(player_id)
    t = _traits(str(player_id), row)
    p = talk_chance(how, t, _coach_attr("team_chemistry"), _coach_attr("discipline"), d.get("falls", 0))
    ok = _u("talk", player_id, save["year"], how) < p
    name, leaked = personas._nice(row["name"]), False
    with personas.edit() as S:
        S[player_id]["talk"] = {"year": int(save["year"]), "how": how, "ok": int(ok)}
    if ok:
        _add_morale({str(player_id): TALK_MORALE})
        effect = "He got the message. His chances of turning the page this season are better, as long as nothing happens until then."
    else:
        _add_morale({str(player_id): -TALK_HURT * t["sens"] / 50.0})
        leaked = _u("leak", player_id, save["year"]) < LEAK and not _tree().owns(save, "quiet_room")
        effect = "He took it badly and his morale drops." if chemistry.on() else "He took it badly."
        if leaked:
            effect += " Someone told the press about it."
            personas._tell(save, save["team"], f"The papers have the story: the talk between you and {name} went badly.")
            personas._portrait(save, str(player_id), save["team"], "leak", d, name)
    return {"ok": ok, "leaked": leaked, "line": _say(TALK_LINES[how, ok], player_id, save["year"]), "effect": effect}


def talk_bonus(save, d, team, year):
    """Points ajoutés à la chance de rachat de fin de saison d'un joueur à problèmes (personas._redemption)."""
    if not enabled(save):
        return 0.0
    talk = d.get("talk") or {}
    if talk.get("year") == year and talk.get("ok"):
        return _tree().FAMILY_BONUS if team == (save or {}).get("team") and _tree().owns(save, "family") else TALK_BONUS
    return AI_TALK_BONUS if ai_has(save, team, "big_brother") else 0.0


# ---------------------------------------------------------------- 2. meneur d'hommes
def _locker(save, team):
    """(moral moyen des titulaires, joueurs : player_id, name, position, sens, leadership, starter) de cette équipe."""
    from Game import chemistry
    from Game.season import _roster_players
    frame = chemistry._frame(_roster_players(save), pd.read_csv("Players/all_players_ratings.csv"))
    frame = frame[frame["team_name"] == team].copy()
    st = chemistry.load_status()
    morale = dict(zip(st["player_id"].astype(str), st["morale"])) if len(st) and "morale" in st.columns else {}
    frame["morale"] = pd.to_numeric(frame["player_id"].astype(str).map(morale)).fillna(chemistry.MORALE_START)
    first = frame[frame["starter"]]
    return float((first if len(first) else frame)["morale"].mean()), frame


SPEECH_LINES = {
    "blame": ["Nobody expected it. You read the list of your own mistakes, one by one, then you put the paper away. The room is silent, then a chair moves, and another.", "\"This is on me.\" It takes a few seconds before anyone looks up."],
    "challenge": ["You ask each man to look at the one next to him. Some smile, some don't. The captains are the last to leave the room.", "\"If you can't look at him, you know what you have to do.\" The next practice is the loudest in weeks."],
    "together": ["You pin this week's headlines on the wall, all of them, and you leave without a word. They are still reading when you turn the lights off.", "\"They have already written the end of our season.\" Somebody in the back shouts something. Then everybody does."],
}


def speech_fit(tone, frame, losing):
    """Ce qui porte dépend du groupe : ses sensibles, ses leaders, ou les défaites qu'il vient d'encaisser (0 à 1)."""
    sens, lead = float(frame["sens"].mean()), float(frame.nlargest(5, "leadership")["leadership"].mean())
    v = {"blame": 0.5 + (sens - 50.0) / 16.0, "challenge": 0.5 + (lead - 82.0) / 16.0, "together": 0.25 + 0.22 * losing}[tone]
    return max(0.0, min(1.0, v))


def _losing(save):
    from Game import chemistry
    streak = 0
    for d in reversed(chemistry._recent_results(save["year"], [save["team"]]).get(save["team"], [])):
        if d >= 0:
            break
        streak += 1
    return min(3, streak)


def _speech(save, _player, tone):
    if tone not in SPEECH:
        raise ValueError("Unknown tone.")
    if _speeches_left(save) <= 0:
        raise ValueError("They have heard you enough this season. It would not work again.")
    avg, frame = _locker(save, save["team"])
    if avg >= _low(save):
        raise ValueError("The locker room does not need it. Keep it for the day it does.")
    lift = SPEECH_LIFT[0] + SPEECH_LIFT[1] * speech_fit(tone, frame, _losing(save))
    _add_morale({str(p): lift * (0.6 + 0.4 * s / 50.0) for p, s in zip(frame["player_id"], frame["sens"])})
    box = _used(save, "leader")
    box["n"] = box.get("n", int("done" in box)) + 1
    box["done"] = int(save.get("week") or 0)
    after = _locker(save, save["team"])[0]
    return {"ok": True, "line": _say(SPEECH_LINES[tone], save["team"], save["year"]),
            "effect": f"Starters' morale goes from {avg:.0f} to {after:.0f}. " + ("Those were the right words for this group." if lift > 9.0 else "It helped. Another tone might have done more.")}


# ---------------------------------------------------------------- 3. pédagogue
def _rookie_of_mine(save, player_id):
    from Game import playbook_learning as PL
    if _team_of(player_id) != save.get("team"):
        return False
    return str(player_id) in PL.rookies_of(pd.DataFrame({"player_id": [str(player_id)]}))


LESSON_LINES = ["He covers the board with question marks. An hour later they are all gone.", "\"So THAT's why the slot goes first.\" He asks to run it again, and again.",
                "You use salt shakers for the linebackers. He will never look at a dinner table the same way."]


def _lesson(save, player_id, _choice):
    from Game import playbook_learning as PL
    week = int(save.get("week") or 0)
    if save.get("phase") not in ("season", "preseason"):
        raise ValueError("Lessons are given during the season.")
    if not _rookie_of_mine(save, player_id):
        raise ValueError("This lesson is for a rookie of your team.")
    if _lessons_left(save) <= 0:
        raise ValueError("No lesson left this week.")
    book = PL.Book(PL.all_players())
    pid = str(player_id)
    offense = pid in book._offense
    team = save["team"]
    keys = PL.user_week_plays(save) or PL.ai_base_offense(team) if offense else PL.sheet_defense(save) + (PL.load_base_defense().get(team) or PL.ai_base_defense(team))
    keys = list(dict.fromkeys(keys))
    if pid not in book.players.index or not keys:
        raise ValueError("There is nothing to teach him yet: fill your call sheet first.")
    before = sum(book.get(pid, k) for k in keys) / len(keys)
    rate = LESSON_RATE * (0.7 + 0.3 * _coach_attr("teaching") / 60.0)
    for k in keys:
        book.learn(pid, k, rate * book.factor(pid))
    after = sum(book.get(pid, k) for k in keys) / len(keys)
    book.save()
    box, free = _used(save, "teacher"), _tree().owns(save, "professor")
    box["n"], box["week"] = (box.get("n", 1) if box.get("week") == week else 0) + 1, week
    taught = save.setdefault("skills", {}).setdefault("taught", [])
    if pid not in taught:
        taught.append(pid)                                                # un rookie formé qui finit titulaire : l'exploit de l'arbre
    if not free:
        save["lesson_debt"] = 1                                               # la séance de jeux suivante du reste de l'équipe (playbook_learning.apply_day_activities)
    return {"ok": True, "line": _say(LESSON_LINES, player_id, save["year"], week),
            "effect": f"His knowledge of your {len(keys)} main calls goes from {before:.0f} to {after:.0f}." + ("" if free else " The team loses its next playbook session.")}


def tutored(save, players):
    """{player_id: multiplicateur} d'apprentissage des rookies dont le head coach (IA) est un pédagogue."""
    if not enabled(save) or players is None or players.empty or "team" not in players.columns:
        return {}
    known = _ai_teams()
    teams = {t for t in players["team"].dropna().unique() if ai_has(save, t, "teacher", known)}
    out = {}
    if teams:
        from Game import playbook_learning as PL
        out = dict.fromkeys(PL.rookies_of(players[players["team"].isin(teams)]), TUTORED)
    if _tree().owns(save, "study_hall"):                                     # votre salle d'étude : toute l'équipe
        out.update({p: out.get(p, 1.0) * _tree().STUDY_RATE for p in players[players["team"] == save["team"]]["player_id"].astype(str)})
    return out


# ---------------------------------------------------------------- 4. main de fer
def iron_teams(save):
    if not enabled(save):
        return set()
    known = _ai_teams()
    out = {t for t in known if ai_has(save, t, "iron_fist", known)}
    return out | ({save["team"]} if has(save, "iron_fist") else set())


# ---------------------------------------------------------------- 5. beau parleur
def _broken(save):
    return int(save.get("broken_words") or 0)


def charm_chance(t, negotiation, broken=0):
    return max(0.10, min(0.88, 0.58 + 0.008 * (negotiation - 55.0) + 0.004 * (t["sens"] - 50.0) - 0.14 * broken))


CHARM_LINES = {True: ["He came with a number written on a piece of paper. He leaves without having unfolded it.", "\"You mean that?\" His agent coughs. He does not look at his agent."],
               False: ["\"Everybody makes promises in March.\" He smiles, and slides his number across the table.", "He lets you finish, then he turns to his agent: \"What did the others say again?\""]}


def _negotiable(save, player_id):
    """Contrat à discuter avec vous : agent libre, ou joueur de votre équipe."""
    team = _team_of(player_id)
    if team == save.get("team"):                                             # chez vous : son contrat arrive à terme (deux ans au plus)
        rt = pd.read_csv("Rosters/roster_table.csv", dtype={"player": str})
        return bool((rt[rt["player"] == str(player_id)]["contract"] <= 2).any())
    if team is not None or save.get("phase") not in ("resign", "free_agency", "draft", "preseason", "season"):
        return False
    return str(player_id) in set(pd.read_csv("Players/all_players_ratings.csv", usecols=["player_id"], dtype=str)["player_id"])        # un prospect n'a pas encore de contrat à discuter


def _charm(save, player_id, promise):
    if promise not in PROMISES:
        raise ValueError("Unknown promise.")
    if not _negotiable(save, player_id):
        raise ValueError("You have no contract to discuss with him.")
    used, pid = _used(save, "smooth_talker"), str(player_id)
    if pid in used:
        raise ValueError("You already talked to him this season.")
    if len(used) >= _charms(save):
        raise ValueError(f"{_charms(save)} talks per season, and you have had them all.")
    from Game import assistant_gm
    row = _person(player_id)
    t = _traits(pid, row)
    used[pid] = promise
    if t["loyal"] > MONEY_LOYALTY and not _tree().owns(save, "word_of_honor"):
        return {"ok": False, "line": "\"It was never about the money, you know.\" He listens politely.", "effect": "Money is not what drives him: your promise changes nothing, and he does not hold you to it."}
    ok = _u("charm", pid, save["year"], promise) < charm_chance(t, assistant_gm.effective(save, "negotiation"), _broken(save))
    if not ok:
        return {"ok": False, "line": _say(CHARM_LINES[False], pid, save["year"]), "effect": "He is not convinced. His price stays the same."}
    from Game.personas import _nice
    save.setdefault("charmed", {})[pid] = {"promise": promise, "year": int(save["year"]), "name": _nice(row["name"]), "late": save.get("phase") == "season" and int(save.get("week") or 0) > 9}
    return {"ok": True, "line": _say(CHARM_LINES[True], pid, save["year"]),
            "effect": f"He will sign with you for about {round((1 - CHARM_FACTOR) * 100)}% less, and prefers you at equal offers. Your promise: {PROMISES[promise][0].lower()}. {PROMISES[promise][1]}."}


def ask_factor(save, player_id):
    """Multiplicateur du prix demandé par ce joueur dans vos négociations."""
    from Game import pressroom
    return pressroom.price_factor(save, player_id) * (CHARM_FACTOR if player_id is not None and has(save, "smooth_talker") and str(player_id) in (save.get("charmed") or {}) else 1.0)


def bid_credit(save, player_id):
    """Ce que vaut votre offre à ses yeux pendant la free agency : à offre égale, il vous choisit."""
    return 1.0 / ask_factor(save, player_id)


def _judge_promises(save, starters, wins):
    """Fin de saison : promesses tenues ou non pour ceux qui ont signé."""
    left, changes = {}, {}
    for pid, c in (save.get("charmed") or {}).items():
        if _team_of(pid) != save.get("team"):                              # il n'a jamais signé, ou il est parti
            continue
        if c.pop("late", False):                                           # promis en fin de saison : jugé l'an prochain
            left[pid] = c
            continue
        kept = pid in starters if c["promise"] == "starter" else wins >= WINS_PROMISED
        changes[pid] = KEPT_MORALE if kept else -BROKEN_MORALE
        what = "a starting job" if c["promise"] == "starter" else "a winning team"
        if kept:
            _tree().feat(save, "kept")
            text = f"You promised {c['name']} {what}, and you kept your word."
        else:
            save["broken_words"] = _broken(save) + 1
            text = f"You promised {c['name']} {what}. He did not get it, and he tells everyone who asks."
        save.setdefault("notices", []).append({"year": int(save["year"]), "week": int(save.get("week") or 0), "text": text})
    save["charmed"] = left
    _add_morale(changes)


# ---------------------------------------------------------------- 6. enquêteur
def _probe(save, player_id, what):
    from Game import conduct, personas
    pid, used = str(player_id), _used(save, "investigator")
    state = (personas.load().get(pid) or {})
    if what not in ("character", "sincerity") or what == "sincerity" and state.get("state") != "reformed":
        raise ValueError("There is nothing to look into.")
    if len(used) >= _probes(save):
        raise ValueError(f"{_probes(save)} investigations per season, and you have used them all.")
    if f"{pid}:{what}" in used:
        raise ValueError("You already looked into this. Asking again would not change the answer.")
    sure = _tree().owns(save, "deep_files")
    true = sure or _u("probe", pid, what, save["year"]) < PROBE_TRUE
    if what == "character":
        level = conduct.character_level(pid)
        bad = level >= 2 if true else level < 2
        line = _say(["Old teammates, a landlord, two ex-coaches: they all look away before they answer.", "A police report that was never filed, a night nobody wants to talk about."] if bad else
                    ["Former teachers, neighbours, a barber: nobody has a bad word.", "The only thing in his file is an unpaid parking ticket."], pid)
        effect = "Your man thinks there is trouble waiting here." if bad else "Your man sees nothing serious in his life."
    else:
        good = (state.get("sincere", 0.5) >= 0.5) == true
        line = _say(["He really does drive the kids home after practice. Every week, cameras or not.", "The friends from back then have a new number for him. It does not work."] if good else
                    ["He says the right words, always the same ones, always in front of a microphone.", "The friends from back then are still around. They just use the back door."], pid)
        effect = "Your man believes he has really changed." if good else "Your man thinks it is a show."
    used[f"{pid}:{what}"] = 1
    _tree().feat(save, "probes")
    save.setdefault("probes", {})[pid] = {"text": effect, "year": int(save["year"]), "what": what}
    return {"ok": True, "line": line, "effect": effect + ("" if sure else " He can be wrong.")}


# ---------------------------------------------------------------- 7. requin
def shark_edge(save):
    """Points de compétence d'échange en plus (ou en moins, quand les autres se méfient)."""
    if not has(save, "shark"):
        return 0.0
    cold = _tree().owns(save, "cold_blood")
    edge = max(0.0 if cold else SHARK_FLOOR, SHARK_SKILL - SHARK_WEAR * (0.5 if cold else 1.0) * _peek(save, "shark").get("trades", 0))
    return edge + (_tree().DEALER_EDGE if save.get("phase") == "draft" and _tree().owns(save, "draft_dealer") else 0.0)


def on_trade(save):
    """Échange conclu par vous : les autres GM se méfient un peu plus jusqu'à la saison prochaine."""
    if has(save, "shark"):
        _tree().feat(save, "trades")
        if save.get("phase") == "draft" and _tree().owns(save, "draft_dealer"):
            return
        box = _used(save, "shark")
        box["trades"] = box.get("trades", 0) + 1


# ---------------------------------------------------------------- semaine et saison
def on_week(save, week, players):
    """Après une semaine : moral des sensibles sous une main de fer, vestiaires au plus bas relevés par les meneurs d'hommes de l'IA."""
    if not enabled(save):
        return
    from FootballEngine import knowledge as KN
    from Game import chemistry
    iron = iron_teams(save)
    st = chemistry.load_status()
    morale = dict(zip(st["player_id"].astype(str), st["morale"])) if len(st) and "morale" in st.columns else {}
    changes = {str(p): -IRON_MORALE * KN.sensitivity(p) / 50.0 for p, t in zip(players["player_id"], players["team_name"])
               if t in iron and KN.sensitivity(p) >= IRON_SENSITIVE and not (t == save.get("team") and _tree().owns(save, "house_rules"))}
    if _tree().owns(save, "study_hall"):
        for p in players[players["team_name"] == save["team"]]["player_id"].astype(str):
            changes[p] = changes.get(p, 0.0) - _tree().STUDY_MORALE
    done = _used(save, "ai_leader")
    if "starter" in players.columns:
        known = _ai_teams()
        for team, g in players.groupby("team_name"):
            if team in done or not ai_has(save, team, "leader", known):
                continue
            vals = [morale[str(p)] for p in g[g["starter"].astype(bool)]["player_id"] if morale.get(str(p)) == morale.get(str(p)) and morale.get(str(p)) is not None]
            if vals and sum(vals) / len(vals) < AI_LOW_MORALE:
                done[team] = int(week)
                for p in g["player_id"].astype(str):
                    changes[p] = changes.get(p, 0.0) + SPEECH_LIFT[0] + 0.5 * SPEECH_LIFT[1]
                if team == save.get("team"):
                    save.setdefault("notices", []).append({"year": int(save["year"]), "week": int(week), "text": "Your head coach stood up in front of the locker room this week. The players came out with their heads up."})
    _add_morale(changes)


def on_season_end(save, wins=0, champion=False):
    """Promesses jugées, exploits de la saison."""
    if not enabled(save):
        return
    from Game import personas
    now = personas._grades(int(save["year"]))[0]
    starters = set(now[now["starter"].astype(bool)].index.astype(str)) if len(now) else set()
    _judge_promises(save, starters, wins)
    _tree().on_season_end(save, starters)


# ---------------------------------------------------------------- écrans
def view(save):
    """Vos compétences (page Staff et vestiaire) : celles de votre entourage, le discours, les promesses en cours. Vos arbres sont dans Game/skill_tree.py."""
    if not enabled(save) or not save.get("team"):
        return {"on": False}
    staff = [{"id": k, **SKILLS[k]} for k in SKILLS if ai_has(save, save["team"], k)]
    speech = None
    if has(save, "leader") and _speeches_left(save) > 0 and save.get("phase") == "season":
        avg = _locker(save, save["team"])[0]
        speech = {"morale": round(avg), "ready": avg < _low(save), "below": round(_low(save)), "options": [{"id": k, "label": a, "text": b} for k, (a, b) in SPEECH.items()]}
    promises = [{"player_id": p, "name": c["name"], "text": PROMISES[c["promise"]][1]} for p, c in (save.get("charmed") or {}).items()]
    return {"on": True, "staff": staff, "speech": speech, "promises": promises}


def _tree():
    from Game import skill_tree
    return skill_tree


def _low(save):
    return _tree().SPEECH_BELOW if _tree().owns(save, "second_speech") else LOW_MORALE


def _speeches_left(save):
    box = _peek(save, "leader")
    return (2 if _tree().owns(save, "second_speech") else 1) - (box.get("n", 1) if box else 0)


def _lessons_left(save):
    box = _peek(save, "teacher")
    done = box.get("n", 1) if box.get("week") == int(save.get("week") or 0) else 0
    return (2 if _tree().owns(save, "professor") else 1) - done


def _charms(save):
    return _tree().HONOR_TALKS if _tree().owns(save, "word_of_honor") else CHARMS


def _probes(save):
    return _tree().DEEP_PROBES if _tree().owns(save, "deep_files") else PROBES


def _left(save, skill):
    if skill == "leader":
        return "Ready" if _speeches_left(save) > 0 else "Used this season"
    if skill == "teacher":
        return "Ready" if _lessons_left(save) > 0 else "Used this week"
    if skill in ("smooth_talker", "investigator"):
        return f"{(_charms(save) if skill == 'smooth_talker' else _probes(save)) - len(_peek(save, skill))} left this season"
    if skill == "shark":
        n = _peek(save, skill).get("trades", 0)
        return "Always on" if not n else f"{n} trade{'s' if n > 1 else ''} this season: " + ("the edge is fading" if shark_edge(save) > 0 else "they see you coming")
    return "Always on" if skill in ("iron_fist", "silver_tongue", "off_mind", "def_mind") else "One talk per player"


def scenes(save, player_id):
    """Fiche d'un joueur : les scènes que vos compétences permettent avec lui, et ce que vous savez déjà."""
    if not enabled(save):
        return None
    own, pid, out = set(mine(save)), str(player_id), []
    if "big_brother" in own:
        d = _talk_target(save, pid)
        if d is not None:
            done = (d.get("talk") or {}).get("year") == save["year"]
            opts = []
            if not done:
                t = _traits(pid, _person(pid))
                for how, (label, text) in TALK.items():
                    p = talk_chance(how, t, _coach_attr("team_chemistry"), _coach_attr("discipline"), d.get("falls", 0)) + READ_ERROR * 2.0 * (_u("read", pid, how, save["year"]) - 0.5)
                    opts.append({"id": how, "label": label, "text": text, "chance": _label(p)})
            out.append({"skill": "big_brother", "title": "Talk to him", "options": opts,
                        "done": ("You talked this season, and he listened." if d["talk"].get("ok") else "You talked this season. It went badly.") if done else None})
    if "teacher" in own and save.get("phase") in ("season", "preseason") and _rookie_of_mine(save, pid):
        used = _lessons_left(save) <= 0
        out.append({"skill": "teacher", "title": "Take him aside", "options": [] if used else [{"id": "go", "label": "Give him a lesson", "text": "Lessons no longer cost the team anything" if _tree().owns(save, "professor") else "The team loses its next playbook session"}],
                    "done": "Your lesson of the week is already given." if used else None})
    if "smooth_talker" in own and _negotiable(save, pid):
        used = _peek(save, "smooth_talker")
        done = "He signed on to your promise." if pid in (save.get("charmed") or {}) else "You already talked to him this season." if pid in used else "No talk left this season." if len(used) >= _charms(save) else None
        out.append({"skill": "smooth_talker", "title": "Make him a promise", "options": [] if done else [{"id": k, "label": a, "text": b} for k, (a, b) in PROMISES.items()], "done": done})
    if "investigator" in own:
        from Game import personas
        used, reformed = _peek(save, "investigator"), (personas.load().get(pid) or {}).get("state") == "reformed" and personas.enabled(save)
        known = (save.get("probes") or {}).get(pid)
        opts = [o for o in [{"id": "character", "label": "Look into his character", "text": f"{_probes(save) - len(used)} left this season"}] +
                ([{"id": "sincerity", "label": "Has he really changed?", "text": f"{_probes(save) - len(used)} left this season"}] if reformed else []) if f"{pid}:{o['id']}" not in used]
        if len(used) >= _probes(save):
            opts = []
        if opts or known:
            out.append({"skill": "investigator", "title": "Investigate", "options": opts, "done": f"{known['text']} ({known['year']})" if known else None})
    out += _tree().scenes(save, pid)
    return [{**s, **_tree().info(s["skill"])} for s in out] or None


ACTIONS = {"big_brother": _talk, "leader": _speech, "teacher": _lesson, "smooth_talker": _charm, "investigator": _probe}


def use(save, skill, player_id=None, choice=None):
    """Joue une scène : {ok, line (ce qui se passe), effect (ce que ça change)}."""
    T = _tree()
    if not (skill in ACTIONS and has(save, skill) or skill in T.ACTIONS and T.owns(save, skill)):
        raise ValueError("You do not have this skill.")
    out = (ACTIONS.get(skill) or T.ACTIONS[skill])(save, player_id, choice)
    write_save(save)
    i = T.info(skill)
    return {**out, "skill": i["name"], "icon": i["icon"]}
