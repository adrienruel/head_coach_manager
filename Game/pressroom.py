"""
Salle de presse (Specs/spec_personnages_vivants.md, section 13) : quatre journalistes qu'on retrouve toute la carrière, et leurs conférences.

  Avant le match (Game/saturday.py)   de nouvelles questions : le rival, une phrase du rival, un joueur en difficulté, un souvenir commun, vos promesses tenues ou non
  Après un match marquant             rare : MAX_POSTGAME par saison, GAP semaines d'écart au moins
  Événement                           gros échange, incident d'un titulaire, 1er choix de draft, limogeage d'un coach

Mémoire (save["press"]) : vos promesses et leur résultat, ce que vous avez dit d'un joueur ou d'un coach renvoyé, et l'humeur de chaque journaliste. Le code choisit la question et les effets ;
questions et réponses sont écrites. Se désactive : save["pressroom"] = False (Season > Settings).
"""
import pandas as pd

from Game import memories, moments, tradeoffs
from Game.special_skills import _u

JOURNALISTS = {
    "nora": {"name": "Nora Quist", "outlet": "The Morning Line", "about": "Writes everything down, and reads it back to you."},
    "eddie": {"name": "Eddie Barlow", "outlet": "Sideline Radio", "about": "Likes people more than numbers. Laughs at his own questions."},
    "priya": {"name": "Priya Raman", "outlet": "Fourth and Numbers", "about": "Has the numbers in front of her, and they are right."},
    "gus": {"name": "Gus Hartigan", "outlet": "The Evening Whistle", "about": "Thirty years on the job. Asks the question everybody hoped nobody would ask."},
}
FITS = {"rival": "gus", "rival_quote": "gus", "broken": "nora", "kept": "nora", "struggling": "priya", "shared": "eddie", "last_loss": "gus", "streak_win": "eddie", "injury": "nora", "opponent_strong": "priya",
        "opponent_weak": "priya"}
MAX_POSTGAME, GAP = 4, 2
HEARTBREAK, HEARTBREAK_ODDS = 3, 0.35                     # défaite d'un field goal ou moins : parfois une conférence, si rien de plus fort n'est arrivé
MOOD_MAX, MOOD_WEIGHT = 3.0, 0.10                         # de -3 à 3 ; chaque point change de 10 % l'écho auprès des fans
STRUGGLING = 36.0                                         # forme d'un titulaire sous laquelle on pose la question
DEFENDED, CALLED_OUT, SAID_YEARS = 0.97, 1.05, 2          # prix demandé en négociation par un joueur que vous avez défendu ou accablé devant la presse
ROLE = {"HC": "head coach", "OC": "offensive coordinator", "DC": "defensive coordinator", "ST": "special teams coordinator"}

# ---------------------------------------------------------------- questions d'avant-match, ajoutées à celles de Game/saturday.py (mêmes effets, plus « rival » et « player »)
SATURDAY = {
    "rival": {"q": ["You and {coach} barely shook hands last time. Is this personal?", "{coach} is on the other sideline on Sunday. Do you prepare differently for him?"],
              "a": [("jab", "He has an opinion about everything. We have a plan for Sunday.", {"morale": 0.5, "pop": 0.7, "opp": 1.0, "rival": "jab"}),
                    ("respect", "He is one of the best I have faced. It makes for a long week.", {"morale": -0.3, "pop": 0.3, "opp": -0.7, "rival": "respect"}),
                    ("deflect", "He will not play on Sunday. Neither will I.", {"morale": 0.4, "pop": 0.1})]},
    "rival_quote": {"q": ["{coach} said this about you this week: \"{quote}\" Would you like to answer him?"],
                    "a": [("jab", "I read it. I also read the standings.", {"morale": 0.9, "pop": 0.8, "opp": 1.5, "rival": "jab"}),
                          ("respect", "He is trying to win a game. I would do the same with worse jokes.", {"morale": -0.4, "pop": 0.3, "opp": -0.8, "rival": "respect"}),
                          ("deflect", "I was watching film.", {"morale": 0.6})]},
    "broken": {"q": ["In {when} you told us: \"{quote}\" You lost to the {opp}. What should we do with your next promise?"],
               "a": [("own", "Print it again. I earned that one.", {"morale": 0.4, "pop": 0.6, "owner": -0.8}),
                     ("confident", "Here is the next one: we beat the {next} on Sunday.", {"morale": 1.0, "pop": 0.8, "opp": 1.0, "promise": "win"}),
                     ("deflect", "You wrote it down, I moved on.", {"morale": 0.7, "pop": -0.2})]},
    "kept": {"q": ["In {when} you told us: \"{quote}\" You were right about the {opp}. How did you know?"],
             "a": [("praise", "I knew who was going to play the game. That is the easy part of my job.", {"morale": 0.8, "pop": -0.1, "owner": -0.3}),
                   ("confident", "I will know again on Sunday. We win.", {"morale": 0.9, "pop": 1.1, "opp": 1.4, "promise": "win"}),
                   ("measured", "I did not. I hoped, very loudly.", {"morale": -0.2, "pop": 0.6})]},
    "struggling": {"q": ["{name} has had a rough few weeks. Does he keep his job?", "The numbers say {name} is hurting this team. Do you see something they do not?"],
                   "a": [("defend", "He is my starter. If you want to blame somebody, I am standing right here.", {"morale": 0.5, "pop": -0.7, "owner": -0.3, "player": 6.0}),
                         ("measured", "He knows where he is, and so do I. We are working on it.", {"morale": 0.2, "owner": 0.3, "player": -1.5}),
                         ("callout", "I need more from him. He has heard it from me before you did.", {"morale": -0.5, "pop": 1.0, "owner": 0.7, "player": -7.0})]},
    "shared": {"q": ["The last time it mattered against the {opp}: \"{headline}\". Do you still think about it?"],
               "a": [("own", "Every time I see that jersey.", {"morale": 0.6, "pop": 0.6, "opp": 1.2}),
                     ("measured", "Half of these players were not here. I will not hand them my ghosts.", {"morale": 0.4, "pop": -0.3, "owner": 0.3}),
                     ("deflect", "I forget everything after 24 hours. It is in my contract.", {"morale": 0.2, "pop": 0.5})]},
}

# La réponse neutre de chaque question : aucun effet, ni gain ni coût (Game/tradeoffs.py). (texte, réaction de la salle)
NEUTRAL = {
    "last_win": "It was a football game. We are on to the next one.", "last_loss": "You saw the same game I did.", "streak_win": "We have a game on Sunday. That is all I know.",
    "streak_loss": "Next question.", "injury": "The depth chart will be out on time.", "opponent_strong": "We will find out on Sunday.", "opponent_weak": "They have a record, we have a record.",
    "expectations": "Ask me again in January.", "rival": "He has a job, I have a job.", "rival_quote": "I heard. Anything else?", "broken": "I read the papers too.", "kept": "It is written down, as you said.",
    "struggling": "The depth chart speaks for me.", "shared": "That was then.",
    "trick_good": ("It was in the playbook.", "Pens go down. It was, indeed, in the playbook."), "trick_bad": ("It was in the playbook.", "Somebody writes it down, out of politeness."),
    "playoff_win": ("When the clock said zero.", "Nobody can argue with that."), "playoff_loss": ("What I tell them stays in there.", "The door closes. That is all they will get."),
    "monster_mine": ("I will look at the film.", "The film will say the same thing."), "monster_them": ("He had a good day.", "Someone laughs. You did not mean it as a joke."),
    "heartbreak": ("I sleep fine.", "Nobody writes it down. Nobody believes it either."), "rival_win": ("It counts as one win.", "It does count as one win."), "rival_loss": ("No comment.", "The microphone moves on."),
    "trade_in": ("The statement is on the website.", "It is. It is three lines long."), "trade_out": ("The statement is on the website.", "It is. It is three lines long."),
    "incident": ("The league has the file.", "End of the topic. For today."), "draft_pass": ("Our board is our board.", "And it stays on the wall, facing the wall."), "draft_star": ("We had him on our board.", "Thirty-one other teams had him on theirs."),
    "fired": ("The statement is on the website.", "It is. It thanks him for his time."),
}

# ---------------------------------------------------------------- après un match ou un événement : question, réponses (ton, texte, effets, réaction)
SCENES = {
    "trick_good": {"title": "The fourth-down call", "q": ["Fourth down, the game on the line, and you call {what}. Walk us through it.", "Be honest. How long have you been saving {what}?"],
                   "a": [("confident", "We saw the look we had practiced all week. The rest was easy to call and hard to do.", {"morale": -0.3, "pop": 1.1}, "Somebody in the back row says it was not easy to watch either."),
                         ("praise", "I drew it. Eleven players made it work. Ask them.", {"morale": 1.1, "pop": -0.1, "owner": -0.4}, "In the locker room, the television is on. They heard it."),
                         ("deflect", "I am not telling you. I may need it again.", {"morale": 0.5, "pop": 0.4}, "Every defensive coordinator in the league writes something down.")]},
    "trick_bad": {"title": "The fourth-down call", "q": ["Fourth down, the game on the line, and you call {what}. Why?"],
                  "a": [("own", "Because I thought it would work. It did not, and that is mine.", {"morale": 1.1, "pop": 0.1, "owner": -1.0}, "Nobody had a follow-up question ready for that."),
                        ("confident", "I would call it again tomorrow.", {"morale": 1.1, "pop": -0.7}, "It is the headline before you leave the room."),
                        ("blame", "The call was right. The execution was not.", {"morale": -1.7, "pop": 1.1, "owner": 1.0}, "The players find out from their phones.")]},
    "playoff_win": {"title": "After the escape", "q": ["{headline}. When did you know you had it?", "You looked calm out there. Were you?"],
                    "a": [("praise", "When I saw who still wanted the ball.", {"morale": 1.1, "owner": -0.4}, "{hero} is asked about it twice before he reaches his locker."),
                          ("measured", "I still do not. Somebody should check the scoreboard.", {"morale": -0.2, "pop": 1.0}, "It gets a laugh. The first one you have allowed yourself today."),
                          ("confident", "We are not done, and nobody left should be happy about it.", {"morale": 1.0, "pop": 0.8, "opp": 1.4}, "The other locker rooms hear it too.")]},
    "playoff_loss": {"title": "The last question of the season", "q": ["{headline}. What do you tell them in there?"],
                     "a": [("own", "That I was one call short. They were not.", {"morale": 1.6, "pop": 0.1, "owner": -1.4}, "The room stays quiet for a moment. Then somebody thanks you."),
                           ("measured", "That it hurts because it was close, and it was close because they are good.", {"morale": 0.7, "pop": -0.1, "owner": 0.1}, "You will see that sentence on a wall next summer."),
                           ("blame", "They know who made the mistakes. I do not have to say it.", {"morale": -2.0, "pop": 1.0, "owner": 1.6}, "{goat} is still in uniform when he hears it.")]},
    "monster_mine": {"title": "The night of {name}", "q": ["{line}. Have you ever seen that before?"],
                     "a": [("praise", "I have coached for a long time. No.", {"morale": -0.3, "pop": 0.3, "player": 5.0}, "{name} pretends he did not hear it."),
                           ("measured", "He left two plays out there. He knows which ones.", {"morale": 0.6, "pop": -0.3, "owner": 0.4, "player": -1.0}, "He does know. He had already asked to see them."),
                           ("deflect", "Please stop. His agent is listening.", {"morale": 0.4, "pop": 0.7, "owner": -0.4}, "His agent was listening.")]},
    "monster_them": {"title": "What happened out there", "q": ["{name}, {line}. Did you have a plan for him?"],
                     "a": [("own", "I did. It was not good enough, and I will hear about it all week. Mostly from myself.", {"morale": 0.8, "owner": -0.8}, "Fair enough, somebody mutters."),
                           ("respect", "Sometimes the other man is just that good. Write about him tomorrow.", {"morale": -0.2, "pop": 0.4}, "They were going to."),
                           ("blame", "We had a plan. Ask the defense if they had read it.", {"morale": -1.5, "pop": 0.8, "owner": 1.0}, "The defense had read it.")]},
    "heartbreak": {"title": "So close", "q": ["{score}. How do you sleep after a game like this?", "One play. Do you already know which one?"],
                   "a": [("own", "Badly. Then I get up and look for the play I should have called.", {"morale": 0.9, "pop": 0.2, "owner": -0.7}, "The light in your office is on until three."),
                         ("measured", "The same way as after the others. There is a game next week.", {"morale": 0.1, "pop": -0.2, "owner": 0.6}, "Not much of a quote, but they write it down."),
                         ("blame", "Ask the officials how they sleep.", {"morale": 0.8, "pop": 0.4, "owner": -1.0}, "The league office will send you a letter.")]},
    "rival_win": {"title": "The {team} again", "q": ["You beat {coach}. How does it feel?"],
                  "a": [("jab", "Quiet. He is usually louder than that.", {"morale": 0.4, "pop": 0.6, "rival": "jab"}, "It is on his desk before he has taken his coat off."),
                        ("respect", "Like it always does against him. I need to sit down.", {"morale": -0.1, "pop": 0.4, "owner": 0.2, "rival": "respect"}, "He sends you a message that evening. Two words."),
                        ("deflect", "Like a win. We collect those.", {"morale": 0.8}, "They were hoping for more.")]},
    "rival_loss": {"title": "The {team} again", "q": ["{coach} is still smiling out there. Anything to say to him?"],
                   "a": [("jab", "Enjoy it. We play again.", {"morale": 0.6, "pop": 0.3, "rival": "jab"}, "He laughs when they read it to him. A little too long."),
                         ("respect", "Yes. He was better than me today.", {"morale": -0.5, "pop": 0.6, "owner": 0.3, "rival": "respect"}, "It cost you something to say it, and everybody saw."),
                         ("deflect", "No.", {"morale": 0.7, "pop": -0.1}, "Next question.")]},
    "trade_in": {"title": "The {name} trade", "q": ["{detail} That is a lot. Why him, and why now?"],
                 "a": [("confident", "Because he changes what we can be. You will see it before the end of the season.", {"morale": -0.3, "pop": 1.2, "owner": -0.9, "player": 4.0}, "Jerseys sell out by the evening."),
                       ("measured", "Because the price was high, and it was still the right price.", {"morale": 0.2, "pop": -0.2, "owner": 0.6, "player": 1.0}, "The phone-in shows argue about it for two days."),
                       ("deflect", "Because they picked up the phone.", {"morale": 0.8, "pop": 0.3, "player": -3.0}, "Half of the room believes you.")]},
    "trade_out": {"title": "The {name} trade", "q": ["{detail} What do you say to the kids wearing his jersey?"],
                  "a": [("praise", "That they have good taste. Keep it. He earned that number here.", {"morale": 0.8, "pop": 0.5, "owner": -0.7}, "He calls you that night, from another city."),
                        ("measured", "That we did it to win, and that I do not expect them to like it today.", {"morale": 0.1, "pop": -0.3, "owner": 0.9}, "Nobody likes it today."),
                        ("blame", "That nobody is bigger than this team.", {"morale": -0.9, "pop": -0.2, "owner": 1.3, "chem": 1.0}, "In the locker room, a few players look at their own name above their own chair.")]},
    "incident": {"title": "About {name}", "q": ["{name}: {incident}. Where does he stand with you?"],
                 "a": [("defend", "He made a mistake. He is still one of ours.", {"morale": 0.6, "pop": -0.9, "owner": -0.2, "player": 7.0}, "He asks to speak to you before practice."),
                       ("callout", "The door works both ways. He knows which side he is standing on.", {"morale": -0.3, "pop": 0.9, "owner": 0.7, "player": -7.0}, "He does not look up when you walk past."),
                       ("measured", "He has been told what we expect. The rest stays in the building.", {"morale": 0.2, "pop": -0.2, "owner": 0.2}, "Two of them were already asking the next question.")]},
    "draft_pass": {"title": "Draft night", "q": ["{passed} was still there, and you took {name}. Explain it to the people outside."],
                   "a": [("confident", "I would rather explain it now than explain the other one in three years.", {"pop": 0.3, "owner": -0.7, "player": 6.0}, "The people outside are not all convinced. {name} is."),
                         ("measured", "We liked both. We needed this one.", {"pop": -0.1, "owner": 0.8, "player": -1.5}, "It is even true."),
                         ("deflect", "The people outside are welcome to apply for the job.", {"morale": 0.9, "pop": -0.7, "player": 3.0}, "Two of them do.")]},
    "draft_star": {"title": "Draft night", "q": ["{name} is yours. What did you see that the others did not?"],
                   "a": [("confident", "The same thing they did. We had the pick.", {"pop": 0.8, "player": -2.0}, "He is smiling behind the glass."),
                         ("praise", "He called me coach before I had said hello.", {"morale": -0.3, "pop": 0.3, "player": 4.0}, "His mother repeats it to every camera in the building."),
                         ("measured", "A good player and a lot of work. Ask me again in two years.", {"pop": -0.4, "owner": 0.9, "player": -1.0}, "They write down the date.")]},
    "fired": {"title": "Who is next", "q": ["You let {name} go, your {role}. What did he do wrong?"],
              "a": [("praise", "Nothing I would repeat here. He is a good coach, and I will tell that to anyone who calls.", {"morale": 0.8, "pop": -0.1, "owner": -0.3}, "Someone calls before the end of the week."),
                    ("measured", "We were not good enough, and that starts with me. It ended with him.", {"pop": 0.6, "owner": -0.5}, "The room nods. It is a strange kind of applause."),
                    ("blame", "Ask him. I got tired of asking.", {"morale": -0.8, "pop": 0.7, "owner": 0.9, "burn": True}, "He reads it. He cuts it out, too.")]},
}
for _k, _d in SCENES.items():
    _d["a"].append((tradeoffs.NEUTRAL, NEUTRAL[_k][0], {}, NEUTRAL[_k][1]))


def enabled(save):
    from Game import delegation, modes
    if delegation.is_delegated(save, "media"):                                   # vos adjoints parlent à la presse (Game/versions.py)
        return False
    return bool(save.get("pressroom", True)) and bool(save.get("team")) and not save.get("unemployed") and (modes.runs_week(save) or modes.controls_gm(save))


def _state(save):
    s = save.setdefault("press", {})
    for k, v in (("mood", {}), ("promises", []), ("said", {}), ("burned", {}), ("held", [])):
        s.setdefault(k, v)
    return s


# ---------------------------------------------------------------- journalistes
def mood(save, jid):
    """Comment ce journaliste vous traite, en mots."""
    v = float(_state(save)["mood"].get(jid, 0.0))
    return "Trusts you" if v >= 1.5 else "Likes your answers" if v >= 0.6 else "Has stopped believing you" if v <= -1.5 else "Keeps score of your silences" if v <= -0.6 else JOURNALISTS[jid]["about"]


def _feel(save, jid, by):
    m = _state(save)["mood"]
    m[jid] = round(max(-MOOD_MAX, min(MOOD_MAX, float(m.get(jid, 0.0)) + by)), 2)


def ask_by(topic, taken=(), *seed):
    """Le journaliste de cette question : celui dont c'est le sujet s'il n'a pas déjà parlé, sinon un autre."""
    first = FITS.get(topic)
    if first and first not in taken:
        return first
    left = [j for j in JOURNALISTS if j not in taken] or list(JOURNALISTS)
    return left[int(_u("press", topic, *seed) * len(left)) % len(left)]


def echo(save, jid, pop):
    """L'écho d'une réponse chez les fans dépend du journaliste qui la rapporte."""
    v = float(_state(save)["mood"].get(jid, 0.0))
    return round(pop * (1 + MOOD_WEIGHT * v if pop > 0 else 1 - MOOD_WEIGHT * v), 2)


def journalist(jid):
    return JOURNALISTS.get(jid) or {"name": "", "outlet": ""}


def assistant(save):
    """L'adjoint qui parle à votre place."""
    try:
        tc = pd.read_csv("Coaches/team_coaches.csv")
        names = pd.read_csv("Coaches/coaches.csv", usecols=["coach_id", "name"]).drop_duplicates("coach_id").set_index("coach_id")["name"]
        for role in ("OC", "DC", "ST"):
            hit = tc[(tc["Team"] == save["team"]) & (tc["Position"] == role)]
            if len(hit) and hit.iloc[0]["Coach"] in names.index and hit.iloc[0]["Coach"] != "COACH-USER":
                return memories.nice(names[hit.iloc[0]["Coach"]])
    except (OSError, KeyError, ValueError):
        pass
    return "Your assistant"


# ---------------------------------------------------------------- avant le match
def saturday_topics(save, game, ctx):
    """Questions possibles cette semaine : [(sujet, poids, faits)]."""
    if not enabled(save):
        return []
    from Game import day_calendar, rivalries
    s, out, year, week = _state(save), [], int(save["year"]), day_calendar.week_number(save, game)
    opp = game["opponent"]
    last = next((p for p in reversed(s["promises"]) if p["year"] == year and p.get("kept") is not None and not p.get("asked")), None)
    if last:
        out.append(("kept" if last["kept"] else "broken", 2.0 if last["kept"] else 2.9, {"when": day_calendar.week_text(save, last["week"]) if isinstance(last["week"], int) else "the playoffs", "quote": last["quote"], "opp": last["opp"], "promise_id": last["id"]}))
    if rivalries.enabled(save):
        b = rivalries.between(save["team"], opp)
        if b:
            coach = memories.nice(rivalries.coaches()[opp]["name"])
            said = save.get("rival_quote") or {}
            if week and said.get("year") == year and said.get("week") == week:
                out.append(("rival_quote", 3.4, {"coach": coach, "quote": said["text"], "rival_team": opp}))
            else:
                out.append(("rival", 1.4 + 0.6 * rivalries.level(b["heat"]), {"coach": coach, "rival_team": opp}))
    p = _struggling(save) if sum(ctx["record"]) >= 4 else None
    if p:
        out.append(("struggling", 2.1, p))
    if memories.enabled(save):
        shared = [m for m in memories.load() if {m["team"], m["opponent"]} == {save["team"], opp} and year - m["year"] <= 3 and m["kind"] != "trade"]
        if shared:
            m = max(shared, key=lambda m: m["intensity"])
            out.append(("shared", 1.7, {"opp": opp, "headline": m["headline"]}))
    return out


def _struggling(save):
    """Le titulaire le plus en difficulté, s'il l'est vraiment et si on n'en a pas déjà parlé cette saison."""
    from Game.core import load_status
    from Game.season import _roster_players
    pl = _roster_players(save)
    mine = pl[(pl["team_name"] == save["team"]) & pl["starter"] & ~pl["position"].isin(["K", "P", "LS", "FB"])]
    st = load_status()
    if st.empty or "production" not in st.columns:
        return None
    form = st.drop_duplicates("player_id").set_index("player_id")["production"]
    said = _state(save)["said"]
    rows = sorted((float(form.get(r.player_id, 50.0)), r.player_id, r.name) for r in mine.itertuples()
                  if form.get(r.player_id, 50.0) == form.get(r.player_id, 50.0) and (said.get(str(r.player_id)) or {}).get("year") != int(save["year"]))
    return {"name": memories.nice(rows[0][2]), "player_id": str(rows[0][1])} if rows and rows[0][0] < STRUGGLING else None


def saturday_said(save, q, tone, fx, quote, week, opponent=None):
    """Effets immédiats d'une réponse d'avant-match : le rival, le joueur dont on parle, l'humeur du journaliste, la promesse à surveiller."""
    s, f = _state(save), q["facts"]
    moments.apply(save, {"owner": fx.get("owner"), "opp": fx.get("opp"), "opponent": opponent})
    if q.get("by"):
        _feel(save, q["by"], tradeoffs.TONE.get(tone, 0.0))
    if f.get("promise_id"):
        for p in s["promises"]:
            if p["id"] == f["promise_id"]:
                p["asked"] = True
    if fx.get("player") and f.get("player_id"):
        moments.apply(save, {"players": {f["player_id"]: fx["player"]}})
    if fx.get("player") and f.get("player_id") and q["topic"] == "struggling":
        remember(save, f["player_id"], tone, quote, week)
    if fx.get("rival") and f.get("rival_team"):
        moments.apply(save, {"rival": _rival_fx(fx["rival"], f["rival_team"], f["coach"], quote)})
    if fx.get("promise") == "win":
        s["promises"] = (s["promises"] + [{"id": f"{save['year']}-{week}", "year": int(save["year"]), "week": week, "quote": quote, "opp": f.get("next", ""), "kept": None}])[-12:]


def _rival_fx(kind, team, coach, quote):
    from Game import rivalries
    return {"team": team, "name": coach, "points": rivalries.JAB if kind == "jab" else rivalries.RESPECT, "text": f"To the press, about {coach}: \"{quote}\""}


def judge(save, week, won):
    """Le match de la promesse est joué. `won` : True, False, ou None (match nul)."""
    for p in _state(save)["promises"]:
        if p["year"] == int(save["year"]) and p["kept"] is None:
            p["kept"] = bool(won) if won is not None else None
            p["played"] = int(week)
    _state(save)["promises"] = [p for p in _state(save)["promises"] if p["kept"] is not None or p["year"] == int(save["year"])]


def remember(save, player_id, tone, quote, week):
    if tone in ("defend", "callout"):
        _state(save)["said"][str(player_id)] = {"year": int(save["year"]), "week": int(week), "tone": tone, "text": quote}


def said_of(save, player_id):
    """Ce que vous avez dit de lui devant la presse (fiche du joueur), tant qu'il s'en souvient."""
    d = ((save.get("press") or {}).get("said") or {}).get(str(player_id))
    return d if d and int(save["year"]) - d["year"] <= SAID_YEARS else None


def price_factor(save, player_id):
    """Un joueur que vous avez défendu demande un peu moins, un joueur accablé un peu plus."""
    d = said_of(save, player_id) if player_id is not None else None
    return 1.0 if d is None else DEFENDED if d["tone"] == "defend" else CALLED_OUT


# ---------------------------------------------------------------- conférences rares
def _next_opponent(save):
    from Game import gameweek
    g = memories.safe(gameweek.upcoming_game, save) if save.get("phase") == "season" else None
    return (g or {}).get("opponent")


def _step(save, topic, facts, taken, seed):
    spec = SCENES[topic]
    jid = ask_by(topic, taken, save["year"], seed)
    fill = lambda t: t.format(**facts)      # noqa: E731
    options = []
    for tone, text, fx, line in spec["a"]:
        eff = {k: v for k, v in fx.items() if k in ("morale", "pop", "owner", "chem")}
        if fx.get("opp") and _next_opponent(save):
            eff.update(opp=fx["opp"], opponent=_next_opponent(save))
        if fx.get("player") and facts.get("player_id"):
            eff.update(players={facts["player_id"]: fx["player"]}, about=facts["player_id"], told=f"{facts['name']} {'will remember it' if fx['player'] > 0 else 'heard every word'}")
        if fx.get("rival"):
            eff["rival"] = _rival_fx(fx["rival"], facts["team"], facts["coach"], fill(text))
        if fx.get("burn"):
            eff["burn"] = facts["coach_id"]
        options.append({"tone": tone, "text": fill(text), "fx": eff, "line": fill(line), "raw": {k: v for k, v in fx.items() if k != "burn"}, "who": str(facts.get("name") or "him").split()[-1]})
    return {"by": jid, "speaker": JOURNALISTS[jid]["name"], "outlet": JOURNALISTS[jid]["outlet"], "topic": topic, "title": fill(spec["title"]), "text": fill(spec["q"][int(_u("ask", topic, save["year"], seed) * len(spec["q"])) % len(spec["q"])]), "options": options}


def call(save, topics, seed, place, until="week", post=False):
    """Convoque la presse : une question par sujet (deux au plus), chacune d'un journaliste différent."""
    steps = []
    for topic, facts in topics[:2]:
        steps.append(_step(save, topic, facts, {s["by"] for s in steps}, seed))
    title = SCENES[topics[0][0]]["title"].format(**topics[0][1])
    ok = moments.push(save, {"id": f"press-{save['year']}-{seed}", "kind": "press", "title": title, "place": place, "steps": steps, "delegate": True, "until": until})
    if ok and post:
        _state(save)["held"] = (_state(save)["held"] + [[int(save["year"]), int(save.get("week") or 0)]])[-20:]
    return ok


def _due(save, week):
    held = [h for h in _state(save)["held"] if h[0] == int(save["year"])]
    return len(held) < MAX_POSTGAME and all(week - h[1] >= GAP for h in held)


def on_week(save, week, rows, game_ids, events, playoffs=False):
    """Après votre match : la presse n'attend dans le couloir que s'il s'est passé quelque chose. `events` : incidents de conduite de la semaine."""
    from Game import modes
    if not enabled(save) or not modes.runs_week(save):
        return False
    team = save["team"]
    r = next((r for r in rows.itertuples() if team in (r.Home, r.Away)), None)
    if r is not None and r.Home_Score != r.Away_Score:
        judge(save, week, (r.Home_Score > r.Away_Score) == (r.Home == team))
    elif r is not None:
        judge(save, week, None)
    trouble = _incident(save, events)
    played = _after_game(save, int(week), r) if r is not None and (playoffs or _due(save, int(week))) else []
    return call(save, played + trouble, f"w{week}", f"Week {week}" if not playoffs else "Playoffs", post=bool(played)) if played or trouble else False


def _after_game(save, week, r):
    from Game import rivalries
    team, year = save["team"], int(save["year"])
    opp, mine, theirs = (r.Away, int(r.Home_Score), int(r.Away_Score)) if r.Home == team else (r.Home, int(r.Away_Score), int(r.Home_Score))
    out = []
    log = [m for m in memories.load() if m["year"] == year and m["week"] == week and team in (m["team"], m["opponent"])] if memories.enabled(save) else []
    for m in sorted(log, key=lambda m: -m["intensity"]):
        ours = m["team"] == team
        who = next((p for p in m["people"] if p["position"] not in ("HC", "GM") and p["side"] != "neutral"), None)
        if m["kind"] == "trick" and ours:
            good = any(p["side"] == "good" for p in m["people"])
            out.append(("trick_good" if good else "trick_bad", {"what": m["headline"].split(": ", 1)[-1].replace(" on fourth down", "")}))
        elif m["kind"] == "playoff":
            hero = next((p["name"] for p in m["people"] if p["side"] == "good" and p["position"] not in ("HC", "GM")), "The hero of the day")
            goat = next((p["name"] for p in m["people"] if p["side"] == "bad" and p["position"] not in ("HC", "GM")), "One of them")
            out.append(("playoff_win" if mine > theirs else "playoff_loss", {"headline": m["headline"], "hero": hero, "goat": goat}))
        elif m["kind"] in ("game", "monday") and who:
            line = who["text"].replace("Monday Night Football: ", "").replace(" in one game", "")
            out.append(("monster_mine" if ours else "monster_them", {"name": who["name"], "line": (line if ours else line[:1].lower() + line[1:]), "player_id": str(who["id"])}))
    rival = rivalries.between(team, opp) if rivalries.enabled(save) else None
    if rival and rivalries.level(rival["heat"]) >= 2 and mine != theirs:
        out.append(("rival_win" if mine > theirs else "rival_loss", {"coach": memories.nice(rivalries.coaches()[opp]["name"]), "team": opp}))
    if not out and 0 < theirs - mine <= HEARTBREAK and _u("heartbreak", year, week, team) < HEARTBREAK_ODDS:
        out.append(("heartbreak", {"score": f"{theirs}-{mine}"}))
    return out[:2]


def _incident(save, events):
    """Un titulaire suspendu au moins deux matchs : la question tombera."""
    from Game.season import _roster_players
    mine = [e for e in events or [] if e["team"] == save["team"] and not e.get("cut") and e["games"] >= 2]
    if not mine:
        return []
    pl = _roster_players(save)
    starters = set(pl[pl["starter"]]["player_id"])
    e = next((e for e in sorted(mine, key=lambda e: -e["games"]) if e["player_id"] in starters), None)
    return [("incident", {"name": memories.nice(e["name"]), "incident": e["incident"], "player_id": str(e["player_id"])})] if e else []


def on_trade(save, m):
    """Un échange dont la ligue parlera, et c'est le vôtre."""
    from Game import modes
    if not enabled(save) or not modes.controls_gm(save):
        return False
    star = next((p for p in m["people"] if p["position"] != "GM"), None)
    if star is None:
        return False
    ours = m["team"] == save["team"]
    return call(save, [("trade_in" if ours else "trade_out", {"name": star["name"], "detail": m["detail"], "player_id": str(star["id"]) if ours else None})], f"trade-{star['id']}", "Team facility", "week" if save.get("phase") == "season" else "phase")


def on_draft(save, picks):
    """Votre premier choix, s'il est tombé au premier tour ; la question est plus dure si un prospect très attendu était encore là."""
    from Game import hype, modes
    if not enabled(save) or not modes.controls_gm(save):
        return False
    first = min((p for p in picks if p["team"] == save["team"]), key=lambda p: p["pick"], default=None)
    if first is None or int(first["round"]) != 1:
        return False
    names = pd.read_csv("Players/all_players_ratings.csv", usecols=["player_id", "name"], dtype={"player_id": str}).drop_duplicates("player_id").set_index("player_id")["name"]
    if str(first["player_id"]) not in names.index:
        return False
    facts = {"name": memories.nice(names[str(first["player_id"])]), "player_id": str(first["player_id"])}
    d = hype.load(int(save["year"]))
    left = d[(d["pick"].isna() | (d["pick"].astype(float) > first["pick"])) & (d["hype"] >= hype.HOT) & (d["team"].astype(str) != save["team"])] if len(d) else d
    mine = d[d["player_id"] == facts["player_id"]] if len(d) else d
    own = float(mine["hype"].iloc[0]) if len(mine) else 0.0
    if len(left) and float(left["hype"].max()) > own:
        facts["passed"] = memories.nice(left.sort_values("hype").iloc[-1]["name"])
        return call(save, [("draft_pass", facts)], "draft", "Draft night", "phase")
    return call(save, [("draft_star", facts)], "draft", "Draft night", "phase") if own >= hype.HOT else False


def on_firing(save, role, coach_id, name, contract_left):
    """Vous avez renvoyé un coordinateur ou un head coach."""
    if role not in ("HC", "OC", "DC") or not enabled(save) or coach_id == "COACH-USER":
        return False
    return call(save, [("fired", {"name": memories.nice(name), "role": ROLE[role], "coach_id": str(coach_id)})], f"fired-{coach_id}", "Team facility", "phase")


# ---------------------------------------------------------------- réponses
def hints(save, option):
    """Ce que cette réponse va déplacer, montré avant de choisir."""
    fx = option["fx"]
    raw = {**option.get("raw", {}), "opp": fx.get("opp", 0.0), "player": (option.get("raw") or {}).get("player", 0.0) if fx.get("players") else 0.0}
    return tradeoffs.hints(option["tone"], raw, option.get("who", "him"), f"the {fx.get('opponent')}", tradeoffs.fresh(save.get("press_log"), option["tone"]))


def weigh(save, step, option):
    """Effets d'une réponse, avec l'écho que lui donne ce journaliste."""
    from Game import skill_tree
    fx = skill_tree.press_fx(save, tradeoffs.worn(option["fx"], tradeoffs.fresh(save.get("press_log"), option["tone"])))
    if fx.get("pop"):
        fx["pop"] = echo(save, step["by"], fx["pop"])
    return fx


def spoke(save, m, step, option):
    """Une réponse donnée : le journaliste s'en souvient, le joueur ou le coach aussi, et elle paraît dans le fil d'actualités."""
    _feel(save, step["by"], tradeoffs.TONE.get(option["tone"], 0.0))
    fx = option["fx"]
    if fx.get("about"):
        remember(save, fx["about"], option["tone"], option["text"], m["week"])
    if fx.get("burn"):
        _state(save)["burned"][fx["burn"]] = int(save["year"])
    entry = {"year": int(save["year"]), "week": int(m["week"]), "question": step["text"], "quote": option["text"], "tone": option["tone"], "index": 10 + m["i"], "by": step["speaker"]}
    log = save.setdefault("press_log", [])
    log.append(entry)
    del log[:-20]
    if option["tone"] == tradeoffs.NEUTRAL:
        return                                                          # une phrase vide ne fait pas un article
    from Game import news
    memories.safe(news.on_press, save, {**entry, "index": f"{m['id']}-{m['i']}"})


def skipped(save, m):
    """Personne n'est venu, ou un adjoint est venu à votre place."""
    for jid in {s["by"] for s in m["steps"][m["i"]:]}:
        _feel(save, jid, -0.4)


def view(save):
    """Les journalistes et leur humeur (carte de la conférence du samedi)."""
    return [{"id": j, "name": d["name"], "outlet": d["outlet"], "mood": mood(save, j)} for j, d in JOURNALISTS.items()] if enabled(save) else []
