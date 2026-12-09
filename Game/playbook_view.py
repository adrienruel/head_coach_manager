"""
Playbook de votre équipe : les jeux offensifs (courses, passes, play action, trick plays) avec leur schéma (formation, routes, couloir de course), la maîtrise moyenne de
l'effectif, la base offense et l'adéquation face aux couvertures. Les schémas viennent de FootballEngine/geometry.py : ce qui est
dessiné est exactement ce que le moteur 2D fait jouer (mêmes alignements, mêmes routes).
"""
from types import SimpleNamespace

from FootballEngine import geometry as G
from FootballEngine import concepts as CPT
from FootballEngine import schemes as SCH
from FootballEngine.playbook import FORMATIONS, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS
from Game import playbook_learning as PL

CATEGORIES = CPT.GRAND_TYPES                       # grands types : courses, option / RPO, écrans, passes courtes / intermédiaires / longues, play action, trick plays
COVERS = ("cover_1", "cover_2", "cover_3", "cover_4", "man")
COVER_LABEL = {"cover_1": "Cover 1", "cover_2": "Cover 2", "cover_3": "Cover 3", "cover_4": "Cover 4", "man": "Man"}
NOTES = {
    "draw": "Fake pass then throw: works against nickel / dime and the blitz.",
    "qb_sneak": "The QB dives: 1 to 3 yards, ideal for a 4th and 1.",
    "counter_left": "The guard throws: good against the blitz and the 3-4.", "counter_right": "The guard throws: good against the blitz and the 3-4.",
    "screen": "A screen pass behind the line, the OL open the lane: the blitz dodge.",
    "pa_post": "Fake handoff then deep post: take advantage of a running play that works.",
    "pa_boot": "Fake handoff, bootleg, and crossers: the QB throws it out of the pocket.",
    "power_left": "The weak side guard pulls and opens the lane: Power Run, very good against 4-fronts and in heavy formations.",
    "power_right": "The weak side guard pulls and opens the lane: Power Run, very good against 4-fronts and in heavy formations.",
    "toss_left": "The RB catches a pitch and takes the whole width: big gain against light fronts, likely loss if the OLBs hold the edge.",
    "toss_right": "The RB catches a pitch and takes the whole width: big gain against light fronts, likely loss if the OLBs hold the edge.",
    "read_option_left": "The QB reads the defensive end and holds the ball: decisive with a quick and agile QB, a pocket passer gets punished.",
    "read_option_right": "The QB reads the defensive end and holds the ball: decisive with a quick and agile QB, a pocket passer gets punished.",
    "reverse": "Trick play: a receiver catches the ball against the run. Called mostly by coaches who like trick plays.",
    "stick": "The TE stops at 5 yards, the outside receiver pops out and the RB runs in the flat: quick play, beats zone 3 / zone 4.",
    "smash": "Hitch underneath, corner over: the flat defender is trapped. The play that beats Cover 2.",
    "drive": "Two digs and a crossing route underneath: the Erhardt-Perkins tandem that beats man and Cover 1.",
    "y_cross": "The TE crosses deep while the outside receivers clear out: beats Cover 1, Man, and Cover 3.",
    "comeback": "Deep route that comes back to the QB: beats corners who are retreating (Cover 1, Cover 3).",
    "double_move": "The receiver runs out and then back straight: big gain against man coverage and aggressive corners, risky in the zone.",
    "pa_leak": "Play-action fake, the TE blocks then breaks behind the linebackers who bit: takes advantage of a run that works.",
    "flea_flicker": "Trick play: fake run, handoff to the QB then deep pass. Beats defenses that bit on the run.",
    "dive": "Quick handoff into the center gap: short but safe gain, good against nickel / dime.",
    "trap_left": "The guard on the opposite side traps the tackle who penetrates: beats fronts that attack and the blitz.",
    "trap_right": "The guard on the opposite side traps the tackle who penetrates: beats fronts that attack and the blitz.",
    "iso_left": "The fullback opens in the gap, the RB follows: pure power against 4-fronts; calls for 2 backs (without fullback, poorly executed play).",
    "iso_right": "The fullback opens in the gap, the RB follows: pure power against 4-fronts; calls for 2 backs (without fullback, poorly executed play).",
    "stretch_left": "Stretch zone run: the RB reads the blocks and crosses over. Very good against light fronts and nickel / dime.",
    "stretch_right": "Stretch zone run: the RB reads the blocks and crosses over. Very good against light fronts and nickel / dime.",
    "buck_left": "The guard pulls outside and opens a sweep lane: both power and width.",
    "buck_right": "The guard pulls outside and opens a sweep lane: both power and width.",
    "speed_option_left": "QB runs to the sideline and reads the wide receiver: he keeps or pitches at the last second. Dangerous with a quick QB.",
    "speed_option_right": "QB runs to the sideline and reads the wide receiver: he keeps or pitches at the last second. Dangerous with a quick QB.",
    "counter_read_left": "Counter (guard and tackle pull) with wide receiver read: QB keeps or hands, breaking down pursuing defenses flat.",
    "counter_read_right": "Counter (guard and tackle pull) with wide receiver read: QB keeps or hands, breaking down pursuing defenses flat.",
    "power_read_left": "Power with wide receiver read: a guard pulls and the QB keeps or hands. Mixes power run with QB threat.",
    "power_read_right": "Power with wide receiver read: a guard pulls and the QB keeps or hands. Mixes power run with QB threat.",
    "qb_draw": "Play-action fake then QB run up the middle: works against nickel / dime and rushers who stack up.",
    "rpo_bubble_left": "Inside zone with bubble: QB reads the linebacker, throws the bubble if the box stays heavy, or throws it if it opens up.",
    "rpo_bubble_right": "Inside zone with bubble: QB reads the linebacker, throws the bubble if the box stays heavy, or throws it if it opens up.",
    "rpo_slant_left": "Inside zone with slant behind the linebacker: The read gives a run or a quick pass, punishing linebackers who get too high.",
    "rpo_slant_right": "Inside zone with slant behind the linebacker: The read gives a run or a quick pass, punishing linebackers who get too high.",
    "rpo_stick_left": "Inside zone with stick: Read the linebacker, throw a 5-yard pass if he gets high, or a handoff otherwise.",
    "rpo_stick_right": "Inside zone with stick: Read the linebacker, throw a 5-yard pass if he gets high, or a handoff otherwise.",
    "triple_option_left": "The QB reads two defenders: handoff to the fullback, guard, or pitch to the RB. Big gains against nickel / dime, loss if the front blitze.",
    "triple_option_right": "The QB reads two defenders: handoff to the fullback, guard, or pitch to the RB. Big gains against nickel / dime, loss if the front blitze.",
    "qb_power_left": "The QB holds in the hole behind a pulling guard: decisive with a mobile QB, a pocket passer gets punished.",
    "qb_power_right": "The QB holds in the hole behind a pulling guard: decisive with a mobile QB, a pocket passer gets punished.",
    "jet_sweep_left": "A receiver runs a motion and catches the ball at full speed: beats slow fronts; played as an abstract engine.",
    "jet_sweep_right": "A receiver runs a motion and catches the ball at full speed: beats slow fronts; played as an abstract engine.",
    "spacing": "Five short routes spread across the field: the zone read (Cover 3 especially), quick release.",
    "shallow": "Two crossing routes at shallow depth: beats man and Cover 1, struggles in Cover 3.",
    "bubble_screen": "Screen to the slot, receivers block: gets the ball out fast for yards after the catch, the blitz read.",
    "swing": "The back runs into the flat: the safe ball, good against the blitz and zone.",
    "choice": "The slot chooses his route based on the defender: the play that beats man coverage.",
    "levels": "Digs and crossing routes at multiple depths: beats Cover 2 and zone coverage that defends in layers.",
    "dagger": "A receiver clears the middle layer and the dig comes behind: beats Cover 2 and Cover 3, risky against Cover 4.",
    "angle": "The back runs out, fakes, then cuts inside behind the linebackers (Texas): beats Cover 1 and Cover 3.",
    "mills": "Post and dig crossing: beats Cover 2 and breaks both safeties.",
    "wheel": "The back runs out then up the sideline: beats linebackers in man coverage, beats Cover 1.",
    "fade": "Ball in the corner of the end zone: big gain against man coverage, especially in the red zone.",
    "deep_out": "Out to 16 yards: beats Cover 3 and Cover 4, vulnerable in Cover 2.",
    "pa_cross": "Play-action fake then deep crossing routes behind the linebackers who bite: beats Cover 1, Man, and Cover 2.",
    "switch": "Two receivers exchange their verticals (post / corner): The defense's pattern matching gets tangled, good against Cover 4 and Cover 2.",
    "mesh_wheel": "Mesh under the defense and wheel over top: Beats man and Cover 1, opens the deep field when linebackers follow the crosses.",
    "mesh_dig": "Mid-height mesh and dig over top (smoke): Man gets caught in the crosses, the dig benefits from linebackers sticking to the mesh.",
    "snag": "Triangle snag: corner (spot), slot hitch, and flat. Simple read from the flat to the hitch, beats Cover 3 and short zone.",
    "double_smash": "Hitch + corner on both sides: Puts the corner in a choice, very good against Cover 2 (the corner sticks to the hitch).",
    "stick_nod": "The slot shows the stick then goes deep: punish the defender who bit on the short game, good against man and Cover 1.",
    "fade_stop": "Fade then stop in front of the safety: the ball in the corner or the stop depending on the defender, beats Cover 3 without taking too many risks.",
    "tunnel_screen": "The slot receives behind the line with a wall of blocks outside: get the ball out fast, the counter against the blitz and Cover 4.",
    "slip_screen": "The back blocks, then slips into the flat: the backup ball against the blitz, with good blocks up front.",
    "middle_screen": "Back screen in the center behind the OL who give up their blocks: trap the pass rushers, big gain if the blitz comes.",
    "pa_shot": "Play-action fake then deep hit (post + corner): exploits a run that works, big gain against a defense that gets up.",
    "pa_dig": "Play-action fake then dig behind the linebackers: takes advantage of a running play, beats Cover 2.",
}


def _stub(n):
    return [SimpleNamespace() for _ in range(n)]


def _formation(play_id, is_run):
    """Personnel et formation d'attaque servant au schéma (prédilection du jeu si elle en a une)."""
    if play_id in SCH.PLAY_HOME:
        return SCH.PLAY_HOME[play_id]
    if is_run:
        return ("21" if play_id == "qb_sneak" or play_id.startswith(("inside", "counter")) else "11"), "under_center"
    if play_id in ("pa_post", "pa_boot"):
        return "11", "under_center"
    return "11", "shotgun"


def diagram(play_id):
    """Schéma d'un jeu en repère d'écran : x = largeur (0 à gauche, 53,3 à droite), y = profondeur en yards (positif vers l'en-but adverse)."""
    is_run = play_id in RUN_PLAYS
    code, form = _formation(play_id, is_run)
    pers = OFF_PERSONNEL[code]
    off = SimpleNamespace(ol=_stub(5), qb=SimpleNamespace(), rbs=_stub(pers.rb), tes=_stub(pers.te), wrs=_stub(pers.wr))
    los, by = 0.0, G.MID
    slots = G.offense_alignment(off, form, los, by)
    flip = lambda y: round(G.FIELD_W - y, 1)                       # « gauche » = y croissants -> à gauche de l'écran
    players = [{"label": s.label, "group": s.group, "x": flip(s.y), "y": round(s.x - los, 1)} for s in slots]
    routes = []
    if is_run:
        run = RUN_PLAYS[play_id]
        carrier = next((s for s in slots if s.label == {"QB": "QB", "WR": "Z"}.get(run.carrier, "RB")), None)
        aim_y, width = G.run_aim(play_id, by)
        if carrier:
            if play_id == "qb_sneak":
                pts = [(carrier.y, 3.0)]
            elif play_id == "reverse":                       # le receveur revient derrière le QB puis court à contre-courant
                pts = [(by, -6.0), (by + 10.0, -3.0), (by + 17.0, 4.0), (by + 17.0, 10.0)]
            elif run.gap == "outside" and run.carrier == "QB":
                pts = [(carrier.y + (aim_y - carrier.y) * 0.5, 0.5), (aim_y, 4.0), (aim_y + (3 if aim_y > by else -3), 10.0)]
            elif play_id.startswith(("outside", "toss", "stretch", "triple", "jet", "buck", "speed_option")):
                pts = [(carrier.y + (aim_y - carrier.y) * 0.7, -1.5), (aim_y, 3.0), (aim_y + (3 if aim_y > by else -3), 9.0)]
            elif play_id.startswith(("counter", "power", "trap")):            # counter, counter_read, power, power_read, trap
                pts = [(carrier.y + (-3.5 if aim_y > by else 3.5), carrier.x - los + 0.5), (aim_y, 2.0), (aim_y, 8.0)]
            else:
                pts = [(carrier.y, carrier.x - los + 1.0), (aim_y, 2.0), (aim_y, 8.0)]
            routes.append({"label": carrier.label, "kind": "run", "pts": [[flip(p[0]), round(p[1], 1)] for p in pts], "settle": False,
                           "start": [flip(carrier.y), round(carrier.x - los, 1)]})
        for s in slots:
            if s.group == "OL":
                tgt = 1.2
                dy = 1.5 if aim_y > by else -1.5 if aim_y < by else 0
                routes.append({"label": s.label, "kind": "block", "pts": [[flip(s.y + dy), tgt]], "settle": False, "start": [flip(s.y), round(s.x - los, 1)]})
    else:
        table = G.CONCEPT_ROUTES.get(play_id, {})
        for s in slots:
            name = table.get(s.label)
            if not name or s.group in ("OL", "QB"):
                continue
            if name == "block":
                routes.append({"label": s.label, "kind": "block", "pts": [[flip(s.y), round(s.x - los + 1.5, 1)]], "settle": False,
                               "start": [flip(s.y), round(s.x - los, 1)]})
                continue
            pts, settle = G.route_points(name, s.x, s.y, s.side)
            routes.append({"label": s.label, "kind": "route", "route": name, "pts": [[flip(p[1]), round(p[0] - los, 1)] for p in pts],
                           "settle": settle, "start": [flip(s.y), round(s.x - los, 1)]})
    return {"personnel": code, "formation": form, "formation_label": FORMATIONS[form]["label"], "players": players, "routes": routes}


def category(play_id):
    return CPT.grand_type(play_id)


def play_formation_table(play_id):
    """Formations où le jeu peut se jouer, de la plus courante à la plus rare ; sans table, sa seule formation de schéma."""
    table = SCH.play_formations(play_id)
    return [f for f, _ in sorted(table.items(), key=lambda kv: -kv[1])] if table else [_formation(play_id, play_id in RUN_PLAYS)[1]]


FORMATION_NOTES = {
    "under_center": "QB in the pocket: good inside runs, better play-action fake.",
    "shotgun": "QB at 5 yards: read earlier, less pressure, effective draw.",
    "pistol": "QB at 4 yards, RB behind him: run/pass balance, foundation of the Option.",
    "split_back": "Two backs side-by-side: outside runs and play-action fakes. Needs 2 RB (20, 21, 22).",
    "heavy": "Fullback and TE tight: inside run +2,4 and protection, but defense won't be fooled. Needs 3 blockers (12, 13, 21, 22).",
    "trips": "Three receivers on the same side: overloads the zone (+1,4 vs zone). Passes only, 3 WR (10, 11, 20).",
    "bunch": "Three clustered receivers: their routes cross and hinder man coverage (+2,2 vs man), less good vs zone. Passes only, 3 WR.",
    "off_balanced": "An unbalanced line: left tackle shifts right, four linemen on one side. Outside run +1.8 on the strong side; needs a TE (11, 12, 13, 21, 22).",
    "empty": "More backs in the backfield: five receivers. The defense needs to declare its coverage, but no one is helping with protection: the QB faces more pressure than from a classic shotgun. Pass only (10, 11).",
    "doubles": "Personnel 10, two receivers on each side (one outside, one slot): a balanced 4-receiver set, slight advantage against all coverages. Needs 4 WR (10).",
    "ace": "Two tight ends in line and only one back under center: balanced, good run and play-action threat. Needs 2 TE and 1 back (12, 13).",
    "offset_i": "The fullback is offset behind the tackle: inside run +1.8, base for Power Run and iso plays. Needs 2 backs (20, 21, 22).",
    "wing": "One TE wing and an offset fullback: outside runs +1.6 and play-action fakes. Needs 1 TE and 2 backs (21, 22).",
    "trey": "One TE and two receivers on the same side, the last receiver isolated on the other: run/pass mix, +1.0 against zone. Needs 1 TE and 2 WR (11, 12, 21).",
}


def formations():
    return [{"id": k, "label": v["label"], "note": FORMATION_NOTES.get(k, ""), "kinds": list(v.get("kinds", ("run", "pass")))} for k, v in FORMATIONS.items()]


def view(save):
    team = save.get("team")
    players = PL.offense_players()
    mine = players[players["team"] == team]
    book = PL.Book(players)
    base = PL.load_base().get(team) or PL.ai_base_offense(team)
    from FootballEngine import roster
    oc = (roster.coach_table().get(team) or {}).get("OC")
    scheme = oc.scheme if oc else ""
    signature = SCH.offense_scheme(scheme).get("signature", ())
    plays = []
    for pid in PL.OFF_PLAYS:
        is_run = pid in RUN_PLAYS
        item = {"id": pid, "label": PL.play_label(pid), "kind": "run" if is_run else "pass", "category": category(pid), "base": pid in base, "signature": pid in signature,
                "mastery": round(sum(book.get(p, pid) for p in mine["player_id"]) / max(1, len(mine)), 1), "note": NOTES.get(pid, ""),
                "diagram": diagram(pid)}
        if is_run:
            r = RUN_PLAYS[pid]
            item["info"] = {"Type": "Run " + ("interior" if r.gap == "inside" else "exterior"), "Ball carrier": r.carrier,
                            "Vs.": ", ".join(f"{k} {v:+g}" for k, v in sorted(r.fit.items(), key=lambda kv: -kv[1]) if v > 0) or "—"}
        else:
            c = PASS_CONCEPTS[pid]
            item["info"] = {"Depth": {"short": "Short", "intermediate": "Interception", "deep": "Long"}[c.depth],
                            "First target": " → ".join(f"{pos}{rank + 1}" for pos, rank in c.reads[:3])}
            item["covers"] = {COVER_LABEL[k]: c.fit.get(k, 0) for k in COVERS} if c.fit else {}
        item["concept"] = CPT.PLAY_CONCEPT[pid]
        item["beats"] = CPT.beats(pid)
        item["fits"] = {k: round(v, 1) for k, v in CPT.fits(pid).items() if v}
        item["formations"] = play_formation_table(pid)
        item["home_formation"] = _formation(pid, is_run)[1]
        forms = SCH.play_formations(pid)
        if forms:
            item["info"]["Formations"] = ", ".join(FORMATIONS[f]["label"] for f, _ in sorted(forms.items(), key=lambda kv: -kv[1]))
        plays.append(item)
    forms = formations()
    for f in forms:
        f["plays"] = [p["id"] for p in plays if f["id"] in p["formations"]]
    concepts = [{"id": c.id, "label": c.label, "note": c.note, "plays": [p for p in c.plays if p in PL.OFF_PLAYS], "kind": "run" if c.plays[0] in RUN_PLAYS and not
                 any(p in PASS_CONCEPTS for p in c.plays) else "pass" if not any(p in RUN_PLAYS for p in c.plays) else "mixed"} for c in CPT.CONCEPTS.values()]
    defenses = [{"id": k, "label": lab, "group": grp, "plays": sorted((p["id"] for p in plays if k in p["beats"]), key=lambda i: -next(q["fits"].get(k, 0) for q in plays if q["id"] == i))}
                for k, (lab, grp) in CPT.DEFENSES.items()]
    return {"team": team, "scheme": scheme, "categories": [{"id": k, "label": n} for k, n in CATEGORIES], "plays": plays, "base": base,
            "formations": forms, "concepts": [c for c in concepts if c["plays"]], "defenses": defenses}


# ----------------------------------------------------------------------------- scheme preview (before creating a coach)
def _weighted(plays, weights_key, scheme):
    out = []
    for pid in plays:
        w = SCH.play_weight(scheme, weights_key, pid)
        out.append((w, pid))
    return sorted(out, key=lambda x: (-x[0], x[1]))


def scheme_list():
    from Coaches import coach_model as M
    from Game import scheme_culture as SC
    return {"offense": [{"name": n, "tagline": SC.OFFENSE[n]["tagline"]} for n in M.OFFENSE_SCHEMES if n in SC.OFFENSE],
            "defense": [{"name": n, "tagline": SC.DEFENSE[n]["tagline"]} for n in M.DEFENSE_SCHEMES if n in SC.DEFENSE]}


def scheme_preview(side, name):
    """Everything about one system: football culture, favored plays (with diagrams), formations, personnel, coverages."""
    from Game import scheme_culture as SC
    if side not in ("offense", "defense"):
        raise ValueError("Unknown side.")
    culture = SC.info(side, name)
    if not culture:
        raise ValueError("Unknown scheme.")
    from Coaches import coach_model as M
    centers = (M.OFFENSE_SCHEMES if side == "offense" else M.DEFENSE_SCHEMES).get(name, {})
    labels = {"run_pass": ("Run", "Pass"), "pass_depth": ("Short passes", "Deep passes"), "tempo": ("Slow", "Fast tempo"), "trick_plays": ("Conventional", "Trick plays"),
              "aggressiveness": ("Conservative", "Aggressive"), "blitz": ("Cautious", "Blitz-heavy"), "man_zone": ("Zone", "Man")}
    out = {"side": side, "name": name, "culture": culture,
           "philosophy": [{"id": k, "low": labels[k][0], "high": labels[k][1], "value": int(centers.get(k, 50))} for k in (["run_pass", "pass_depth", "tempo", "trick_plays", "aggressiveness"] if side == "offense" else ["blitz", "man_zone"])]}
    if side == "offense":
        scheme = SCH.OFFENSE_SCHEMES[name]
        signature = set(scheme.get("signature", ()))

        def card(pid, w, kind):
            return {"id": pid, "label": PL.play_label(pid), "kind": kind, "weight": round(w, 1), "signature": pid in signature, "note": NOTES.get(pid, ""),
                    "category": category(pid), "diagram": diagram(pid)}
        passes = [card(p, w, "pass") for w, p in _weighted(PL.OFF_PLAYS, "concepts", scheme) if p not in RUN_PLAYS][:10]
        runs = [card(p, w, "run") for w, p in _weighted(PL.OFF_PLAYS, "runs", scheme) if p in RUN_PLAYS][:6]
        sig = [card(p, SCH.play_weight(scheme, "runs" if p in RUN_PLAYS else "concepts", p), "run" if p in RUN_PLAYS else "pass") for p in scheme.get("signature", ()) if p in PL.OFF_PLAYS]
        forms = sorted(scheme.get("formations", {}).items(), key=lambda kv: -kv[1])
        notes = {f["id"]: f for f in formations()}
        out.update({"signature": sig, "passes": passes, "runs": runs,
                    "formations": [{"id": k, "label": notes.get(k, {}).get("label", k), "weight": round(v, 1), "note": notes.get(k, {}).get("note", "")} for k, v in forms if v >= 1.2][:6],
                    "personnel": [{"id": k, "weight": round(v, 1)} for k, v in sorted(scheme.get("personnel", {}).items(), key=lambda kv: -kv[1])]})
    else:
        scheme = SCH.DEFENSE_SCHEMES.get(name, {})
        cov = scheme.get("coverage", {})
        out.update({"coverages": [{"id": k, "label": COVER_LABEL.get(k, k.replace("_", " ").title()), "weight": round(v, 1)} for k, v in sorted(cov.items(), key=lambda kv: -kv[1])],
                    "signature": list(scheme.get("signature", ())), "blitz": scheme.get("blitz"), "press": scheme.get("press"),
                    "personnel": [{"id": k, "weight": round(v, 1)} for k, v in sorted(scheme.get("personnel", {}).items(), key=lambda kv: -kv[1])]})
    return out
