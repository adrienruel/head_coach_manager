"""
Arbres de compétences : chaque compétence spéciale (Game/special_skills.py) est la racine d'un arbre de quatre cases, achetées avec les points de progression (Game/career_points.py),
ceux qui montent aussi les notes du coach et du GM. On ne peut pas tout prendre : c'est ce qui fait un style.

  racine (gratuite pour la première d'un rôle, de plus en plus chère ensuite) -> deux compétences d'une autre nature -> la dernière, qui demande les deux et un exploit

  Coach      Offensive Strategist   Motion Man, Film Room   Offensive Mastermind      Defensive Strategist   Disguise, Tendency Board   Defensive Mastermind  (le plan de match)
  Coach      Big Brother     Quiet Room, Open Door            Like Family            Leader of Men   Short Memory, January Voice      They Would Follow You
             Teacher         Study Hall, The Eye              Professor              Iron Fist       Clean Football, Make an Example  House Rules
  Les deux   Smooth Talker   Friends in the Press, The Owner's Ear   Master of the Microphone         (la presse, les fans, le propriétaire)
  GM         Closer          One More Call, Good Listener     Word of Honor          Investigator    Inside Man, Medical Files        Nothing Stays Hidden
             Shark           Draft Dealer, Cap Wizard         Cold Blood

Sauvegarde : save["skills"] = {"hc": [racines], "gm": [racines], "nodes": [cases], "feats": {compteurs}}. L'IA n'a que les racines. Coupé avec les compétences spéciales (save["special_skills"]).
"""
import pandas as pd

from Game import special_skills as K
from Game.core import write_save

ROOT_COST, ROOT_STEP = 6, 3                # 2e racine d'un rôle : 6 points, puis 9, 12...
MID_COST, TOP_COST = 8, 14
SLOT_REFUND = 6                            # parties d'avant les arbres : points rendus par compétence d'expérience pas encore choisie

# (racine, rang) : rang 1 = les deux du milieu, 2 = la dernière. kind : « Always on », « Action », « Information », « Once »
NODES = {
    "quiet_room": ("big_brother", 1, "🚪", "Quiet Room", "What happens in the building stays there: a talk that goes badly never leaks, and your players' suspensions are one game shorter.", "Always on"),
    "check_in": ("big_brother", 1, "☕", "Open Door", "Once a week, sit down with an unhappy player: his morale goes back up.", "Action"),
    "family": ("big_brother", 2, "🏡", "Like Family", "A talk that works counts almost twice as much, and players who turned the page rarely fall again with you.", "Always on"),
    "short_memory": ("leader", 1, "🌧️", "Short Memory", "Losses hurt morale 40% less. Wins lift it 20% less.", "Always on"),
    "january": ("leader", 1, "❄️", "January Voice", "When you reach the playoffs, the whole locker room rises with you.", "Always on"),
    "second_speech": ("leader", 2, "🎖️", "They Would Follow You", "Two big speeches a season instead of one, and you no longer have to wait for rock bottom.", "Action"),
    "study_hall": ("teacher", 1, "📚", "Study Hall", "Everybody learns the playbook 10% faster. Nobody likes homework: morale slips a little every week.", "Always on"),
    "the_eye": ("teacher", 1, "👁️", "The Eye", "Three times a season, watch one of your players under 25 and learn how good he can really become.", "Information"),
    "professor": ("teacher", 2, "🎓", "Professor", "Two lessons a week, and the rest of the team no longer loses its practice.", "Action"),
    "clean_game": ("iron_fist", 1, "🧼", "Clean Football", "Your Discipline goes up by 10 right away: fewer penalties, at the moments that matter.", "Once"),
    "example": ("iron_fist", 1, "⚖️", "Make an Example", "Once a season, come down hard on a player who got into trouble. He resents it, and the others behave until the summer.", "Action"),
    "house_rules": ("iron_fist", 2, "🏛️", "House Rules", "Even fewer incidents, and sensitive players stop losing morale.", "Always on"),
    "motion_man": ("off_mind", 1, "🎬", "Motion Man", "When a focus calls it right (they do what you prepared for), it is worth 30% more. They cannot sit on your tells.", "Always on"),
    "film_room": ("off_mind", 1, "🎞️", "Film Room", "When a focus calls it wrong (they do something else), it costs you half as much: you know when to turn the page.", "Always on"),
    "off_master": ("off_mind", 2, "🧠", "Offensive Mastermind", "A read that hits is worth another 25% on top. The plan you wrote on Monday wins on Sunday.", "Always on"),
    "disguise": ("def_mind", 1, "🎭", "Disguise", "When a focus calls it right (they run what you prepared for), it is worth 30% more. They guess wrong, you do not.", "Always on"),
    "tendency_board": ("def_mind", 1, "📊", "Tendency Board", "When a focus calls it wrong (they run something else), it costs you half as much: your board shows when to adjust.", "Always on"),
    "def_master": ("def_mind", 2, "♟️", "Defensive Mastermind", "A read that hits is worth another 25% on top. They see what you want them to see.", "Always on"),
    "press_friends": ("silver_tongue", 1, "🗞️", "Friends in the Press", "Once a season, plant a story. It can calm the fans, lift your players or get under your next opponent's skin. It can also be traced back to you.", "Action"),
    "owner_ear": ("silver_tongue", 1, "🥃", "The Owner's Ear", "Once a season, a private talk with the owner: buy yourself time, or lower the bar.", "Action"),
    "microphone": ("silver_tongue", 2, "🎤", "Master of the Microphone", "The fans react to you half as much again, and nothing you say ends up on an opponent's wall.", "Always on"),
    "one_more_call": ("smooth_talker", 1, "📞", "One More Call", "In a bidding war, agents let you raise a fourth time.", "Always on"),
    "listener": ("smooth_talker", 1, "👂", "Good Listener", "Your own players are far more patient when you negotiate a new contract.", "Always on"),
    "word_of_honor": ("smooth_talker", 2, "🏅", "Word of Honor", "Your promises work on every player, not only on those who follow the money, and you can make five a season.", "Action"),
    "inside_man": ("investigator", 1, "🕶️", "Inside Man", "In a bidding war, you know roughly where the other team will stop.", "Information"),
    "medical": ("investigator", 1, "🩺", "Medical Files", "See the injury risk of any player in the league on his page.", "Information"),
    "deep_files": ("investigator", 2, "🗄️", "Nothing Stays Hidden", "Six investigations a season, and your man is never wrong again.", "Information"),
    "draft_dealer": ("shark", 1, "🃏", "Draft Dealer", "Better terms in trades during the draft, and those trades make nobody warier.", "Always on"),
    "cap_wizard": ("shark", 1, "🧮", "Cap Wizard", "Cutting a player costs you 30% less dead money.", "Always on"),
    "cold_blood": ("shark", 2, "🧊", "Cold Blood", "The other GMs grow wary half as fast, and never enough to work against you.", "Always on"),
}
FEATS = {      # racine : (compteur ou None, seuil, texte)
    "big_brother": ("reformed", 1, "A player you talked to turned the page"),
    "leader": (None, 1, "Reach a conference championship"),
    "teacher": ("graduates", 1, "A rookie you taught finished the season as a starter"),
    "iron_fist": ("clean_season", 1, "A full season without an incident on your team"),
    "silver_tongue": (None, 2, "Two journalists trust you"),
    "off_mind": (None, 1, "Win 12 games in a season"),
    "def_mind": (None, 1, "Win a playoff game"),
    "smooth_talker": ("kept", 3, "Keep three promises made to players"),
    "investigator": ("probes", 10, "Complete ten investigations"),
    "shark": ("trades", 10, "Close ten trades"),
}

NEEDS = {"check_in": "team_chemistry"}      # case sans objet quand ce module est coupé (les arbres entiers : special_skills.NEEDS)

DOOR_BELOW, DOOR_LIFT = 50.0, 8.0
FAMILY_BONUS, FAMILY_RISK = 0.35, 0.40
LOSS_SHARE, WIN_SHARE, JANUARY = 0.60, 0.80, 8.0
SPEECH_BELOW = 58.0
STUDY_RATE, STUDY_MORALE = 1.10, 0.3
EYES, EYE_AGE, EYE_ERROR = 3, 24, 1.0
CLEAN_DISCIPLINE = 10
EXAMPLE_MORALE, EXAMPLE_RISK, RULES_RISK = 15.0, 0.75, 0.45
PRESS_COST, MIC_POP = 0.67, 1.5
STORY = {"fans": ("Calm the fans", "They like you a little more"), "team": ("Praise the locker room", "Your players read it over breakfast"), "rival": ("Rattle your next opponent", "Their week gets complicated")}
STORY_POP, STORY_MORALE, STORY_RIVAL, TRACED, TRACED_POP = 5.0, 3.0, 5.0, 0.30, 4.0
EAR = {"time": ("Buy time", "His confidence goes up now. He will want one more win next season."), "bar": ("Lower the bar", "One win less expected this season. It costs you some confidence.")}
EAR_TIME, EAR_BAR, BAR_WEEK = 10.0, 5.0, 6
LISTEN, HONOR_TALKS, DEEP_PROBES = 0.60, 5, 6
DEALER_EDGE, WIZARD = 6.0, 0.70


# ---------------------------------------------------------------- qui a quoi
def _nodes(root):
    """Cases de cet arbre qui servent à quelque chose dans cette partie."""
    from FootballEngine import knowledge as KN
    return {n: d for n, d in NODES.items() if d[0] == root and (n not in NEEDS or KN.module_on(NEEDS[n]))}


def owns(save, node):
    """Cette case de l'arbre est-elle à vous et active ? (sa racine doit l'être : le bon rôle, compétences allumées)."""
    return node in ((save or {}).get("skills") or {}).get("nodes", ()) and node in _nodes(NODES[node][0]) and K.has(save, NODES[node][0])


def info(key):
    """Nom et icône d'une racine ou d'une case."""
    if key in K.SKILLS:
        return {"name": K.SKILLS[key]["name"], "icon": K.SKILLS[key]["icon"]}
    return {"name": NODES[key][3], "icon": NODES[key][2]}


def feat(save, name, by=1):
    """Un pas vers un exploit (compteur gardé même si l'arbre n'est pas encore ouvert)."""
    f = save.setdefault("skills", {}).setdefault("feats", {})
    f[name] = f.get(name, 0) + by


def progress(save, root):
    """(où vous en êtes, seuil) de l'exploit de cet arbre."""
    name, need, _ = FEATS[root]
    if root == "leader":
        from Game.career import PLAYOFF_STAGES
        best = max((PLAYOFF_STAGES.index(h["stage"]) for h in save.get("career") or [] if h.get("stage") in PLAYOFF_STAGES), default=0)
        return int(best >= 3), need
    if root in ("off_mind", "def_mind"):
        from Game.career import PLAYOFF_STAGES
        hist = save.get("career") or []
        done = any(int(h.get("wins") or 0) >= 12 for h in hist) if root == "off_mind" else any(h["playoff_wins"] >= 1 if "playoff_wins" in h else h.get("stage") in PLAYOFF_STAGES and PLAYOFF_STAGES.index(h["stage"]) >= 2 for h in hist)      # saisons d'avant : d'après le tour atteint
        return int(done), need
    if root == "silver_tongue":
        return min(need, sum(float(v) >= 1.5 for v in ((save.get("press") or {}).get("mood") or {}).values())), need
    return min(need, ((save.get("skills") or {}).get("feats") or {}).get(name, 0)), need


def migrate(save):
    """Partie d'avant les arbres : les compétences d'expérience pas encore choisies deviennent des points. Une seule fois ; retourne les points rendus."""
    sk = save.setdefault("skills", {})
    if sk.get("tree"):
        return 0
    sk["tree"] = 1
    xp, points = sk.get("xp") or {}, 0
    for role in K.roles(save):
        earned = sum(xp.get(role, 0) >= n for n in (3, 7))
        points += SLOT_REFUND * max(0, min(earned, 1 + earned - max(1, len(sk.get(role, [])))))
    if points:
        cp = save.setdefault("career_points", {"banked": 0.0, "paid": [], "log": []})
        cp["banked"] = round(float(cp["banked"]) + points, 2)
    return points


def root_cost(save, role):
    """La première compétence d'un rôle est offerte ; les suivantes coûtent de plus en plus cher."""
    n = sum(K.alive(k) for k in (save.get("skills") or {}).get(role, []))          # un arbre éteint avec son module se remplace gratuitement
    return 0 if n == 0 else ROOT_COST + ROOT_STEP * (n - 1)


def _bank(save):
    return float((save.get("career_points") or {}).get("banked", 0.0))


def _pay(save, cost, name):
    if cost > _bank(save) + 1e-9:
        raise ValueError(f"Not enough points: {cost} needed, {_bank(save):.1f} available.")
    if cost:
        cp = save["career_points"]
        cp["banked"] = round(float(cp["banked"]) - cost, 2)
        cp["log"] = (cp.get("log", []) + [{"year": save.get("year"), "spent": cost, "skill": name}])[-40:]


def state_of(save, node):
    """(état, ce qui manque) : owned, open, locked."""
    root, rank, *_ = NODES[node]
    got = (save.get("skills") or {}).get("nodes", [])
    if node in got:
        return "owned", ""
    if not K.has(save, root):
        return "locked", f"Learn {K.SKILLS[root]['name']} first"
    if rank == 2:
        if any(n not in got for n, d in _nodes(root).items() if d[1] == 1):
            return "locked", "Learn the two skills above first"
        have, need = progress(save, root)
        if have < need:
            return "locked", FEATS[root][2] + (f" ({have} of {need})" if need > 1 else "")
    return "open", ""


def cost_of(node):
    return MID_COST if NODES[node][1] == 1 else TOP_COST


def buy(save, node, role=None):
    """Achète une racine (`role` : hc ou gm) ou une case. Retourne {"learned": nom}."""
    if not K.enabled(save):
        raise ValueError("Special skills are turned off.")
    if node in K.SKILLS:
        if node not in K.choices(save, role):
            raise ValueError("You cannot learn this skill now.")
        _pay(save, root_cost(save, role), K.SKILLS[node]["name"])
        sk = save.setdefault("skills", {})
        sk[role] = (sk.get(role, []) if any(K.alive(k) for k in sk.get(role, [])) else []) + [node]
    elif node in NODES:
        state, why = state_of(save, node)
        if state != "open":
            raise ValueError("You already have this skill." if state == "owned" else f"Not yet: {why[:1].lower() + why[1:]}.")
        _pay(save, cost_of(node), NODES[node][3])
        save["skills"].setdefault("nodes", []).append(node)
        if node == "clean_game":
            _raise_discipline()
    else:
        raise ValueError("Unknown skill.")
    write_save(save)
    try:
        from Game import strategy_perks
        strategy_perks.refresh(save)
    except OSError:
        pass
    return {"learned": info(node)["name"]}


def _raise_discipline():
    from Game import career_points, coach_hiring
    df, i = career_points._coach_row()
    if i is None:
        return
    df.at[i, "discipline"] = min(career_points.COACH_MAX, int(df.at[i, "discipline"]) + CLEAN_DISCIPLINE)
    if "pot_discipline" in df.columns:
        df.at[i, "pot_discipline"] = max(float(df.at[i, "pot_discipline"]), float(df.at[i, "discipline"]))
    df.to_csv(coach_hiring.COACHES, index=False)


def affordable(save):
    """Y a-t-il une case ou une racine à acheter tout de suite ?"""
    if not K.enabled(save):
        return False
    bank = _bank(save)
    return any(K.choices(save, r) and root_cost(save, r) <= bank for r in K.roles(save)) or any(state_of(save, n)[0] == "open" and cost_of(n) <= bank for r in K.SKILLS for n in _nodes(r))


# ---------------------------------------------------------------- écran
def view(save):
    """Les arbres des rôles que vous tenez, pour la page My Profile."""
    if not K.enabled(save) or not save.get("team"):
        return {"on": False}
    roles = K.roles(save)
    sk = save.get("skills") or {}
    shown, trees = set(), []
    for role in roles:
        for root, s in K.SKILLS.items():
            if s["role"] not in (role, "any") or root in shown or not K.alive(root):
                continue
            shown.add(root)
            own = K.has(save, root)
            cost = root_cost(save, role)
            have, need = progress(save, root)
            cells = [{"id": n, "icon": d[2], "name": d[3], "text": d[4], "kind": d[5], "top": d[1] == 2, "state": state_of(save, n)[0], "why": state_of(save, n)[1], "cost": cost_of(n)} for n, d in _nodes(root).items()]
            trees.append({"id": root, "role": role, "label": "Coach and GM" if s["role"] == "any" and len(roles) > 1 else K.ROLE_LABEL[role], "icon": s["icon"], "name": s["name"], "text": s["text"], "limit": s["limit"], "own": own, "cost": cost,
                          "left": K._left(save, root) if own else None, "nodes": cells, "done": sum(c["state"] == "owned" for c in cells) + own, "feat": {"text": FEATS[root][2], "have": have, "need": need}})
    trees.sort(key=lambda t: -t["done"])
    return {"on": True, "roles": roles, "banked": round(_bank(save), 2), "trees": trees, "desk": desk(save), "career": bool(save.get("career_mode")) and "hc" not in roles, "free": [r for r in roles if not any(K.alive(k) for k in sk.get(r, []))]}


def desk(save):
    """Les actions qui ne visent pas un joueur : la presse et le propriétaire."""
    from Game import chemistry
    out = []
    if owns(save, "press_friends"):
        used, nxt = K._peek(save, "press_friends").get("done"), _next(save)
        out.append({"skill": "press_friends", "title": "Plant a story", "done": f"You already did this season: {STORY[used][0].lower()}." if used else None,
                    "options": [] if used else [{"id": k, "label": a, "text": b} for k, (a, b) in STORY.items() if k == "fans" or chemistry.on() and (k != "rival" or nxt)]})
    if owns(save, "owner_ear"):
        used = K._peek(save, "owner_ear").get("done")
        out.append({"skill": "owner_ear", "title": "See the owner in private", "done": f"You had your talk this season: {EAR[used][0].lower()}." if used else None,
                    "options": [] if used else [{"id": k, "label": a, "text": b} for k, (a, b) in EAR.items() if k != "bar" or _bar_open(save)]})
    return [{**d, **info(d["skill"])} for d in out]


def _next(save):
    from Game import pressroom
    return pressroom._next_opponent(save)


def _bar_open(save):
    return save.get("phase") == "season" and int(save.get("week") or 0) <= BAR_WEEK and bool(save.get("owner_expected"))


# ---------------------------------------------------------------- scènes avec un joueur
def scenes(save, player_id):
    out, pid, year = [], str(player_id), save.get("year")
    mine = None
    if any(owns(save, n) for n in ("check_in", "the_eye", "example")):
        mine = K._team_of(pid) == save.get("team")
    if mine and owns(save, "check_in"):
        used, m = K._peek(save, "check_in").get("week") == int(save.get("week") or 0), _morale(pid)
        if m is not None and m < DOOR_BELOW:
            out.append({"skill": "check_in", "title": "Sit down with him", "options": [] if used else [{"id": "go", "label": "Ask him how he is", "text": f"His morale is at {m:.0f}. One visit a week."}],
                        "done": "Your door was already open for somebody this week." if used else None})
    if mine and owns(save, "the_eye"):
        seen, used = ((save.get("skills") or {}).get("seen") or {}).get(pid), K._peek(save, "the_eye")
        if seen or int(K._person(pid)["age"]) <= EYE_AGE:
            out.append({"skill": "the_eye", "title": "Watch him closely", "options": [] if seen or len(used) >= EYES else [{"id": "go", "label": "Stay after practice", "text": f"{EYES - len(used)} left this season"}],
                        "done": f"{seen['text']} ({seen['year']})" if seen else "No time left for this until next season." if len(used) >= EYES else None})
    if mine and owns(save, "example") and _trouble(pid, year):
        used = K._peek(save, "example").get("done")
        out.append({"skill": "example", "title": "Make an example of him", "options": [] if used else [{"id": "go", "label": "Come down hard on him", "text": "He will not forget it. Neither will the others."}],
                    "done": "You already made an example this season." if used else None})
    if owns(save, "medical"):
        r = _injury(pid)
        if r is not None:
            out.append({"skill": "medical", "title": "Medical file", "options": [], "done": f"Injury risk: {r}."})
    return out


def _morale(pid):
    from Game import chemistry
    st = chemistry.load_status()
    if st.empty or "morale" not in st.columns:
        return None
    v = pd.to_numeric(st[st["player_id"].astype(str) == pid]["morale"], errors="coerce").dropna()
    return float(v.iloc[0]) if len(v) else float(chemistry.MORALE_START)


def _trouble(pid, year):
    from Game import conduct
    return any(h["year"] >= int(year) - 1 for h in conduct.player_history(pid))


def _injury(pid):
    from FootballEngine import knowledge
    from Game import signing
    from Game.core import load_status
    try:
        df = pd.read_csv("Players/all_players_ratings.csv", dtype={"player_id": str})
        df = df[df["player_id"] == pid]
        r = float(signing.injury_risks(df, load_status(), knowledge.load_body()).iloc[0])
    except (OSError, IndexError, KeyError, ValueError):
        return None
    return "low, he is built to last" if r < 0.22 else "average" if r < 0.42 else "high, his body has already paid" if r < 0.60 else "very high, do not count on a full season"


# ---------------------------------------------------------------- actions
def _need(ok, why):
    if not ok:
        raise ValueError(why)


def _check_in(save, player_id, _choice):
    pid, box = str(player_id), K._used(save, "check_in")
    _need(K._team_of(pid) == save.get("team"), "He is not one of your players.")
    _need(box.get("week") != int(save.get("week") or 0), "One visit a week.")
    m = _morale(pid)
    _need(m is not None and m < DOOR_BELOW, "He is doing fine.")
    box["week"] = int(save.get("week") or 0)
    K._add_morale({pid: DOOR_LIFT})
    return {"ok": True, "line": K._say(["He talks about his mother, the weather and a leaking roof. Then he talks about football.", "He finishes his coffee, then yours. \"Same time next week?\"", "Nobody says anything useful for twenty minutes. That was the useful part."], pid, save["year"], save.get("week")),
            "effect": f"His morale goes from {m:.0f} to {min(98.0, m + DOOR_LIFT):.0f}."}


def _eye(save, player_id, _choice):
    pid, box, row = str(player_id), K._used(save, "the_eye"), K._person(player_id)
    _need(K._team_of(pid) == save.get("team") and int(row["age"]) <= EYE_AGE, "This is for a young player of your team.")
    _need(pid not in (save["skills"].get("seen") or {}), "You already know what he can become.")
    _need(len(box) < EYES, f"{EYES} players a season, and you have seen them all.")
    top = max(float(row["grade"]), float(row.get("potential", row["grade"])))
    about = round(top + EYE_ERROR * 2 * (K._u("eye", pid) - 0.5))
    room = top - float(row["grade"])
    box[pid] = 1
    text = f"His ceiling is around {about}, give or take a point."
    save["skills"].setdefault("seen", {})[pid] = {"text": text, "year": int(save["year"])}
    return {"ok": True, "line": "He repeats the same route eleven times. The eleventh one is different, and he knows it." if room > 8 else "He works hard and does it well. You wait for the thing you have not seen yet. It does not come." if room < 3 else "Three mistakes, never the same one twice. That is a good sign.",
            "effect": text + (" There is a lot more to come." if room > 8 else " What you see is what you will get." if room < 3 else "")}


def _example(save, player_id, _choice):
    pid, box = str(player_id), K._used(save, "example")
    _need(K._team_of(pid) == save.get("team") and _trouble(pid, save["year"]), "He has done nothing to deserve it.")
    _need(not box.get("done"), "Once a season. The second time, it is only shouting.")
    box["done"] = pid
    K._add_morale({pid: -EXAMPLE_MORALE})
    return {"ok": True, "line": K._say(["He runs the stairs until the lights go out. Everybody can see him from the cafeteria.", "You take his name off the board in front of the whole room. The marker squeaks. Nobody laughs."], pid, save["year"]),
            "effect": "His morale takes a hard hit. He will stay out of trouble this season, and the others will think twice."}


def _story(save, _player, what):
    box, opp = K._used(save, "press_friends"), _next(save)
    _need(what in STORY and (what != "rival" or opp), "You cannot plant this story now.")
    _need(not box.get("done"), "Once a season. They are friends, not employees.")
    from Game import moments, pressroom, tradeoffs
    box["done"] = what
    if what == "rival":
        moments.apply(save, {"opp": -STORY_RIVAL / tradeoffs.OPP_SCALE, "opponent": opp})
        effect = f"The {opp} spend the week answering questions about it. Their morale drops before your game."
    elif what == "team":
        moments.apply(save, {"morale": STORY_MORALE})
        effect = "The whole locker room feels a little taller."
    else:
        moments.apply(save, {"pop": STORY_POP / tradeoffs.POP_SCALE})
        effect = "The phone-in shows change their tune. Your popularity goes up."
    traced = K._u("traced", save["team"], save["year"], what) < TRACED
    if traced:
        for j in pressroom.JOURNALISTS:
            pressroom._feel(save, j, -0.8)
        moments.apply(save, {"pop": -TRACED_POP / tradeoffs.POP_SCALE})
        effect += " Then somebody finds out where it came from: every journalist trusts you less, and so do the fans."
    return {"ok": not traced, "line": "\"You did not hear it from me.\" They never do." if not traced else "\"A source close to the head coach.\" There is only one chair that close.", "effect": effect}


def _ear(save, _player, what):
    box = K._used(save, "owner_ear")
    _need(what in EAR and (what != "bar" or _bar_open(save)), "This is not the moment to ask.")
    _need(not box.get("done"), "Once a season. He counts them.")
    box["done"] = what
    before = float(save.get("patience", 60.0))
    if what == "time":
        save["patience"] = min(100.0, before + EAR_TIME)
        save["owner_raise"] = int(save["year"]) + (1 if save.get("phase") in ("season", "season_done") else 0)
        return {"ok": True, "line": "He pours two glasses and finishes neither. \"One more year, then. But I will want to see it.\"", "effect": f"His confidence goes from {before:.0f} to {save['patience']:.0f}. He will expect one more win from {save['owner_raise']} on, for one season."}
    save["patience"] = max(0.0, before - EAR_BAR)
    save["owner_expected"] = max(1.0, float(save["owner_expected"]) - 1.0)
    for g in (save.get("goals") or {}).get("owner", []) if (save.get("goals") or {}).get("year") == save.get("year") else []:
        if g["id"] == "wins":
            g["target"] = max(1, g["target"] - 1)
            g["label"] = f"At least {g['target']} wins"
    return {"ok": True, "line": "He looks at the depth chart, then at you, then at the depth chart. \"Fine. But do not tell me it was my idea.\"", "effect": f"He expects one win less this season. His confidence goes from {before:.0f} to {save['patience']:.0f}."}


ACTIONS = {"check_in": _check_in, "the_eye": _eye, "example": _example, "press_friends": _story, "owner_ear": _ear}


# ---------------------------------------------------------------- effets permanents, lus par les autres modules
def press_fx(save, fx):
    """Ce que valent vos mots : Smooth Talker réduit ce que coûte une réponse, Master of the Microphone porte plus loin et n'arme personne."""
    if not K.has(save, "silver_tongue"):
        return fx
    mic = owns(save, "microphone")
    out = {}
    for k, v in fx.items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            if (v > 0 if k == "opp" else v < 0):
                v = 0.0 if mic and k == "opp" else v * PRESS_COST
            elif mic and k == "pop":
                v = v * MIC_POP
        elif k == "players":
            v = {p: x * PRESS_COST if x < 0 else x for p, x in v.items()}
        out[k] = v
    return out


def incident_factors(save):
    """(multiplicateur du risque d'incident de votre équipe, joueurs qui se tiennent à carreau) ; la main de fer elle-même est dans special_skills."""
    if not K.enabled(save) or not save.get("team"):
        return 1.0, set()
    done = K._peek(save, "example").get("done") if owns(save, "example") else None
    return (EXAMPLE_RISK if done else 1.0), ({str(done)} if done else set())


def result_shares(save):
    """(part de la baisse de moral d'une défaite, part du gain d'une victoire) gardée par votre équipe."""
    return (LOSS_SHARE, WIN_SHARE) if owns(save, "short_memory") else (1.0, 1.0)


def on_playoffs(save):
    """Votre équipe entre en playoffs : une seule fois par saison."""
    if not owns(save, "january") or K._peek(save, "january").get("done"):
        return False
    K._used(save, "january")["done"] = 1
    from Game import moments
    moments.apply(save, {"morale": JANUARY})
    save.setdefault("notices", []).append({"year": int(save["year"]), "week": int(save.get("week") or 0), "text": "You spoke for two minutes before the first playoff practice. The locker room has rarely been so loud."})
    return True


def on_season_end(save, starters):
    """Exploits de la saison : un rookie formé devenu titulaire, une saison sans incident."""
    from Game import conduct
    taught = set((save.get("skills") or {}).get("taught") or [])
    if taught & set(starters):
        feat(save, "graduates", len(taught & set(starters)))
        save["skills"]["taught"] = sorted(taught - set(starters))
    log = conduct.load_log()
    if "hc" in K.roles(save) and not len(log[(log["year"].astype(int) == int(save["year"])) & (log["team"] == save.get("team"))]):
        feat(save, "clean_season")


def expected_bonus(save):
    """Une victoire de plus attendue la saison qui suit « Buy time »."""
    return 1.0 if save.get("owner_raise") == int(save.get("year", 0)) else 0.0
