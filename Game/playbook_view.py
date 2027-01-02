"""
Playbook de votre équipe : les jeux offensifs (courses, passes, play action, trick plays) avec leur schéma (formation, routes, couloir de course), la maîtrise moyenne de
l'effectif, la base offense et l'adéquation face aux couvertures. Les schémas viennent de FootballEngine/geometry.py : ce qui est
dessiné est exactement ce que le moteur 2D fait jouer (mêmes alignements, mêmes routes).
"""
from types import SimpleNamespace

from FootballEngine import geometry as G, pass_reads as PR, plays2d, route_spacing as RS
from FootballEngine import concepts as CPT
from FootballEngine import block_rules as BR, run_schemes as RSC
from FootballEngine import schemes as SCH
from FootballEngine import play_lab
from FootballEngine.playbook import FIT_PER_YARD, FORMATIONS, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS, SNAPS, canonical_formation, formation_allowed
from Game import playbook_learning as PL

CATEGORIES = CPT.GRAND_TYPES                       # grands types : courses, option / RPO, écrans, passes courtes / intermédiaires / longues, play action, trick plays
COVERS = ("cover_1", "cover_2", "cover_3", "cover_4", "man")
COVER_LABEL = {"cover_1": "Cover 1", "cover_2": "Cover 2", "cover_3": "Cover 3", "cover_4": "Cover 4", "man": "Man"}
NOTES = {
    "rub_pick": "Two receivers cross near the line: in man, the defender gets caught behind his own teammate. An Erhardt-Perkins classic.",
    "rb_delay": "The back stays in to block, then slips out underneath once the linebackers have gone after the QB or dropped.",
    "te_whip": "The TE sells an inside cut, then whips back outside.",
    "inside_veer_left": "The QB reads the edge defender: if he stays, handoff to the back in the hole; if he dives, the QB keeps. The base of the veer, hard to learn.",
    "inside_veer_right": "The QB reads the edge defender: if he stays, handoff to the back in the hole; if he dives, the QB keeps. The base of the veer, hard to learn.",
    "midline_left": "The QB reads the middle defensive tackle: hands off or keeps right up the middle. Beats fronts that play wide.",
    "midline_right": "The QB reads the middle defensive tackle: hands off or keeps right up the middle. Beats fronts that play wide.",
    "load_option_left": "The option to the outside with a lead blocker: the QB reads the edge, pitches or keeps. Beats nickel and dime, fears OLBs who hold the edge.",
    "load_option_right": "The option to the outside with a lead blocker: the QB reads the edge, pitches or keeps. Beats nickel and dime, fears OLBs who hold the edge.",
    "rpo_glance_left": "Inside zone with a glance: if the linebacker steps up, a quick slant behind him; otherwise handoff.",
    "rpo_glance_right": "Inside zone with a glance: if the linebacker steps up, a quick slant behind him; otherwise handoff.",
    "rpo_pop_left": "Inside zone with a pop pass: the TE pops up behind the linebackers who step up on the run.",
    "rpo_pop_right": "Inside zone with a pop pass: the TE pops up behind the linebackers who step up on the run.",
    "glance": "A quick slant behind the linebackers who step up: the pass half of the glance RPO.",
    "pop_pass": "The TE fakes the block, then pops up behind the linebackers who stepped up on the run.",
    "dino": "A deep post and a curl on the same side: the safety has to choose. An Air Coryell trademark.",
    "twin_post": "Two posts one behind the other down the middle: the deep safeties cannot take both.",
    "sluggo": "Slant then go: the defender bites on the slant, the receiver runs past.",
    "draw": "The line and the QB show pass, the linebackers drop into coverage, then the back gets the ball up the middle. The lower their awareness, the longer they drop.",
    "qb_sneak": "The QB dives: 1 to 3 yards, ideal for a 4th and 1.",
    "counter_left": "The back steps the wrong way, then follows the guard who kicks out the end. Linebackers with low awareness take the false step; disciplined ones and penetrating fronts (46) stop it.", "counter_right": "The back steps the wrong way, then follows the guard who kicks out the end. Linebackers with low awareness take the false step; disciplined ones and penetrating fronts (46) stop it.",
    "screen": "A screen pass behind the line, the OL open the lane: the blitz answer.",
    "pa_post": "Fake handoff then deep post: takes advantage of a running game that works.",
    "pa_boot": "Fake handoff, bootleg and crossers: the QB leaves the pocket.",
    "power_left": "Down blocks on the play side, the fullback (or TE) kicks out the end man and the backside guard pulls through the hole: very good against 4-man fronts and in heavy formations.",
    "power_right": "Down blocks on the play side, the fullback (or TE) kicks out the end man and the backside guard pulls through the hole: very good against 4-man fronts and in heavy formations.",
    "toss_left": "The RB catches a pitch and takes the whole width: big gain against light fronts, likely loss if the OLBs hold the edge.",
    "toss_right": "The RB catches a pitch and takes the whole width: big gain against light fronts, likely loss if the OLBs hold the edge.",
    "read_option_left": "Zone away from the end left unblocked, and the QB reads him: if he crashes on the back, the QB keeps and runs around him; if he stays home, the back gets it. A disciplined end (high awareness) holds contain and forces the handoff.",
    "read_option_right": "Zone away from the end left unblocked, and the QB reads him: if he crashes on the back, the QB keeps and runs around him; if he stays home, the back gets it. A disciplined end (high awareness) holds contain and forces the handoff.",
    "reverse": "Trick play: a receiver takes the ball back against the flow. Called mostly by coaches who like trick plays.",
    "stick": "The TE stops at 5 yards, the outside receiver pops out and the RB runs to the flat: one defender for two receivers, the ball is out fast.",
    "smash": "Hitch underneath, corner over the top: the cornerback is trapped between the two. The backside post keeps the safeties in the middle.",
    "drive": "A dig with a short crosser underneath: the Erhardt-Perkins high-low over the middle.",
    "y_cross": "The TE crosses deep while the outside receivers clear out.",
    "comeback": "Deep route that comes back to the QB: works when the corner keeps backpedaling.",
    "double_move": "The receiver breaks out then goes straight up: a big gain if the corner bites.",
    "pa_leak": "Fake handoff, the TE blocks then slips out behind the linebackers who bit: takes advantage of a running game that works.",
    "flea_flicker": "Trick play: fake run, handoff to the QB then deep pass. Beats defenses that bit on the run.",
    "dive": "Quick handoff into the center hole: short but safe gain, good against nickel / dime.",
    "trap_left": "The guard on the opposite side traps the penetrating tackle: beats attacking fronts and the blitz. A nose on the center cannot be trapped, and an experienced tackle can smell it and close the hole.",
    "trap_right": "The guard on the opposite side traps the penetrating tackle: beats attacking fronts and the blitz. A nose on the center cannot be trapped, and an experienced tackle can smell it and close the hole.",
    "iso_left": "The fullback opens the hole, the RB follows: pure force against 4-man fronts; needs 2 backs (without a fullback, the play is poorly executed).",
    "iso_right": "The fullback opens the hole, the RB follows: pure force against 4-man fronts; needs 2 backs (without a fullback, the play is poorly executed).",
    "stretch_left": "Stretch zone run: the RB reads the blocks and cuts back. Very good against light fronts and nickel / dime.",
    "stretch_right": "Stretch zone run: the RB reads the blocks and cuts back. Very good against light fronts and nickel / dime.",
    "buck_left": "The guard pulls outside and opens a sweep lane: strength and width at once.",
    "buck_right": "The guard pulls outside and opens a sweep lane: strength and width at once.",
    "speed_option_left": "The QB runs toward the sideline and reads the end: if he goes to the pitch the QB cuts up inside, if he sits on the QB the ball goes wide. Better to the strong side.",
    "speed_option_right": "The QB runs toward the sideline and reads the end: if he goes to the pitch the QB cuts up inside, if he sits on the QB the ball goes wide. Better to the strong side.",
    "counter_read_left": "Counter (guard and tackle pull) with the back sweeping the other way: if the end on that side chases the pullers, the back gets the ball outside him; if he widens, the QB follows the pullers.",
    "counter_read_right": "Counter (guard and tackle pull) with the back sweeping the other way: if the end on that side chases the pullers, the back gets the ball outside him; if he widens, the QB follows the pullers.",
    "power_read_left": "Power with the back sweeping outside the unblocked end: if the end closes inside the back gets it, if he widens the QB follows the pulling guard.",
    "power_read_right": "Power with the back sweeping outside the unblocked end: if the end closes inside the back gets it, if he widens the QB follows the pulling guard.",
    "qb_draw": "Fake pass then QB run up the middle: works against nickel / dime and rushers who rush upfield.",
    "rpo_bubble_left": "Inside zone with bubble: the QB reads the linebacker, hands off if the box stays heavy, throws the bubble if it empties.",
    "rpo_bubble_right": "Inside zone with bubble: the QB reads the linebacker, hands off if the box stays heavy, throws the bubble if it empties.",
    "rpo_slant_left": "Inside zone with slant behind the linebacker: the read gives the run or the quick pass, punishes linebackers who step up.",
    "rpo_slant_right": "Inside zone with slant behind the linebacker: the read gives the run or the quick pass, punishes linebackers who step up.",
    "rpo_stick_left": "Inside zone with stick: linebacker read, 5-yard pass if he steps up, handoff otherwise.",
    "rpo_stick_right": "Inside zone with stick: linebacker read, 5-yard pass if he steps up, handoff otherwise.",
    "triple_option_left": "The QB reads two defenders: handoff to the fullback, keep, or pitch to the RB. Big gains against nickel / dime, loss if the front blitzes.",
    "triple_option_right": "The QB reads two defenders: handoff to the fullback, keep, or pitch to the RB. Big gains against nickel / dime, loss if the front blitzes.",
    "qb_power_left": "The QB keeps it into the hole behind a pulling guard: decisive with a strong running QB, a pocket passer gets punished.",
    "qb_power_right": "The QB keeps it into the hole behind a pulling guard: decisive with a strong running QB, a pocket passer gets punished.",
    "jet_sweep_left": "A receiver goes in motion and takes the ball at full speed: beats slow fronts; played in the abstract engine.",
    "jet_sweep_right": "A receiver goes in motion and takes the ball at full speed: beats slow fronts; played in the abstract engine.",
    "spacing": "Five short routes spread across the field: more receivers than underneath defenders, the ball comes out fast.",
    "shallow": "A crosser runs shallow under a dig: the linebacker takes one, the QB throws the other.",
    "bubble_screen": "Screen to the slot, receivers block: gets the ball out fast for yards after the catch, the blitz answer.",
    "swing": "The back leaves to the flat: the safety valve.",
    "choice": "The slot picks his route based on where his defender stands.",
    "levels": "Short dig from the outside receiver, longer dig from the inside receiver: two levels on the same linebacker.",
    "dagger": "The slot runs a seam to clear the middle and the outside receiver digs in behind him.",
    "angle": "The back leaves, fakes outside, then cuts inside behind the linebackers (Texas).",
    "mills": "Post over a dig: the safety who jumps the dig leaves the post open behind him.",
    "wheel": "The back leaves to the flat, then climbs the sideline: a linebacker has to run with him.",
    "fade": "Ball to the corner of the field, over the cornerback.",
    "deep_out": "Out at 16 yards: a long throw toward the sideline.",
    "pa_cross": "Fake handoff then deep crossers behind the linebackers who bit.",
    "switch": "Two neighbors swap their verticals: the defenders have to sort out who takes whom.",
    "mesh_wheel": "Mesh underneath and wheel over the top: the linebacker who has the back must fight through the crossers.",
    "mesh_dig": "Mesh underneath with a dig above it: the dig opens when the linebackers stay glued to the crossers.",
    "snag": "Snag triangle: corner over the top, the outside receiver sits inside at 5 yards, flat underneath.",
    "double_smash": "Hitch and corner on both sides: each cornerback has to choose.",
    "wham_left": "The nose tackle is trapped by a TE or fullback coming from the outside (\"wham\"): the answer to the 3-4 front that blocks the inside.",
    "wham_right": "The nose tackle is trapped by a TE or fullback coming from the outside (\"wham\"): the answer to the 3-4 front that blocks the inside.",
    "gt_counter_left": "A guard and a tackle pull in opposite directions: one seals the contain, the other leads into the hole. Beats the blitz and defenses that follow the run flow.",
    "gt_counter_right": "A guard and a tackle pull in opposite directions: one seals the contain, the other leads into the hole. Beats the blitz and defenses that follow the run flow.",
    "power_1b_left": "Power without a fullback: the weak side guard pulls and leads the back into the hole. Played from a single back, even in shotgun.",
    "power_1b_right": "Power without a fullback: the weak side guard pulls and leads the back into the hole. Played from a single back, even in shotgun.",
    "counter_lead_left": "Counter with a fullback leading behind the pulling guard: the heaviest run in the playbook, needs a fullback.",
    "counter_lead_right": "Counter with a fullback leading behind the pulling guard: the heaviest run in the playbook, needs a fullback.",
    "pa_power_cross": "Power fake, then the TE crosses the field at mid-depth: the linebackers step up on the run and leave him the middle.",
    "pa_te_corner": "Fake handoff, the TE blocks then runs a corner.",
    "pa_sprint": "Fake handoff then sprint out to the strong side: flat, out and corner on one side.",
    "yankee": "A deep cross and a post over the top, after a fake handoff: the safety who takes the cross leaves the post alone.",
    "deep_cross": "Deep cross, drop-back version: the receiver cuts behind the linebackers and in front of the safeties.",
    "pa_wheel": "Stretch fake, bootleg, then the TE blocks down and runs a wheel behind the defense.",
    "all_curls": "Every receiver stops in a curl: six possible targets facing the QB.",
    "pa_drive": "Fake handoff, the QB rolls out and the receivers cross at different depths.",
    "duo_left": "Two double-team blocks inside with no puller: simple, hard-to-read power run, good against four-man fronts.",
    "duo_right": "Two double-team blocks inside with no puller: simple, hard-to-read power run, good against four-man fronts.",
    "crack_toss_left": "The outside receiver cracks the safety while the ball runs to the edge: beats light fronts, same start as the stretch.",
    "crack_toss_right": "The outside receiver cracks the safety while the ball runs to the edge: beats light fronts, same start as the stretch.",
    "pin_pull_left": "Each blocker reads the front: a defender in his inside gap, he pins him down; nobody to pin, he pulls around and leads outside. The answer to the front that overplays the stretch.",
    "pin_pull_right": "Each blocker reads the front: a defender in his inside gap, he pins him down; nobody to pin, he pulls around and leads outside. The answer to the front that overplays the stretch.",
    "texas": "The back leaves then cuts behind the linebackers while the receivers pin them: the West Coast staple.",
    "pa_texas": "Texas after a fake handoff: the linebackers step up on the run and the back arrives free behind them.",
    "y_option": "The TE reads the defender and chooses between breaking in or out: needs a QB and a TE who see the same thing.",
    "hi_lo": "A low receiver in the flat, a high one on the curl: the flat defender can't follow both. Walsh's \"linchpin\".",
    "sprint_out": "The QB leaves the pocket to the strong side: reduces pressure and overloads a side (flat, out, corner).",
    "waggle": "Fake handoff, the QB bootlegs and the TE slips out behind the linebackers.",
    "sail": "A go, a 12-yard out and a flat on one side: three levels for two defenders.",
    "bang8": "Post and dig: the post pulls the safety, the dig takes the hole.",
    "zone_slice_left": "Inside zone where the TE or fullback sweeps the weak side: cuts off pursuing linebackers. Base of zone playbooks.",
    "zone_slice_right": "Inside zone where the TE or fullback sweeps the weak side: cuts off pursuing linebackers. Base of zone playbooks.",
    "lead_stretch_left": "Stretch with a fullback leading: he opens the contain on the edge. Needs a fullback.",
    "lead_stretch_right": "Stretch with a fullback leading: he opens the contain on the edge. Needs a fullback.",
    "rns_go": "The signature of the Run n Shoot: a go clears the sideline, the slot reads the safety (seam or sit), the third man runs to the flat.",
    "rns_streak": "Four verticals where nobody has a fixed route: each receiver keeps going or sits depending on the defender over him.",
    "rns_switch": "The outside receiver and the slot trade places, then each reads his defender: hard to pass off in zone, a natural rub against man.",
    "rns_choice": "The isolated receiver reads his corner: out if he is off, post if the middle is empty, go if a safety waits there.",
    "rns_slide": "Quick game: the slots read leverage and break in, out or sit while the back takes the flat.",
    "stick_nod": "The slot shows the stick then goes deep: punishes the defender who bit on the short route.",
    "fade_stop": "Fade then stop in front of the safety: the ball goes to the corner or the stop depending on the defender.",
    "tunnel_screen": "The slot catches behind the line with a wall of blocks outside: gets the ball out fast.",
    "slip_screen": "The back blocks, then slips into the flat with linemen in front of him.",
    "middle_screen": "Back screen in the middle behind OL who release their blocks: traps the pass rushers, big gain if the blitz comes.",
    "pa_shot": "Fake handoff then deep shot (post + corner): needs a running game that works.",
    "pa_dig": "Fake handoff then dig behind the linebackers: needs a running game that works.",
}


def _stub(n):
    return [SimpleNamespace() for _ in range(n)]


def _formation(play_id, is_run):
    """Personnel et formation d'attaque servant au schéma (prédilection du jeu si elle en a une) ; sous le centre avec deux backs = I-formation."""
    if play_id in SCH.PLAY_HOME:
        code, form = SCH.PLAY_HOME[play_id]
    elif is_run:
        code, form = ("21" if play_id == "qb_sneak" or play_id.startswith(("inside", "counter")) else "11"), "under_center"
    elif play_id in ("pa_post", "pa_boot"):
        code, form = "11", "under_center"
    else:
        code, form = "11", "shotgun"
    return code, canonical_formation(form, code)


KICK_WORDS = {"emol": "the end", "dt": "the defensive tackle", "back_emol": "the backside end", "force": "the outside linebacker", "corner": "the corner"}
CARRIER_WORDS = {                     # ce que fait le porteur ; par défaut selon la largeur
    "inside": "reads the line, hits the first crease", "inside_center": "straight behind the center, first crease", "dive": "takes the ball at once, no read, straight ahead",
    "zone_slice": "reads the line, can cut back behind the slice block", "duo": "reads the linebacker and goes where he is not", "iso": "follows the lead blocker into the hole",
    "power": "patient: follows the guard through the hole", "power_1b": "patient: follows the guard through the hole", "qb_power": "patient: follows the guard through the hole",
    "counter": "hard step the wrong way, then cuts back inside the kick-out", "counter_lead": "hard step the wrong way, then follows the fullback",
    "gt_counter": "hard step the wrong way, then follows the tackle", "trap": "hits the hole right where the tackle was trapped", "wham": "hits the hole right where the tackle was hit",
    "buck": "follows the two guards outside", "pin_pull": "follows the pullers outside", "outside": "races to the edge", "stretch": "presses wide, cuts back inside if the edge is closed",
    "lead_stretch": "follows the fullback wide, cuts back if the edge is closed", "toss": "catches the pitch and races to the edge", "crack_toss": "catches the pitch, runs outside the crack block",
    "draw": "waits while the rush comes upfield, then goes", "qb_draw": "shows pass, then runs up the middle", "qb_sneak": "dives behind the center",
    "jet_sweep": "in motion, takes the ball at full speed", "reverse": "takes the ball back against the flow"}
KEEP_WORDS = {"read_option": "keeps around the end", "inside_veer": "keeps outside", "midline": "keeps inside", "triple_option": "keeps inside the pitch man",
              "speed_option": "keeps and turns up", "load_option": "keeps and turns up", "power_read": "keeps behind the pulling guard", "counter_read": "keeps behind the two pullers"}
GIVE_WORDS = {"read_option": "takes the handoff away from the read", "inside_veer": "takes the dive", "midline": "takes the dive", "triple_option": "runs wide for the pitch",
              "speed_option": "runs wide for the pitch", "load_option": "runs wide for the pitch", "power_read": "takes the sweep outside", "counter_read": "takes the sweep the other way"}


def _who(jobs):
    """Qui fait quoi, dans l'ordre du dessin : [étiquettes, rôle], les joueurs qui font la même chose ensemble."""
    out = []
    for label, text in jobs:
        row = next((r for r in out if r[1] == text), None)
        if row is None:
            out.append([[label], text])
        else:
            row[0].append(label)
    return [[", ".join(labels), text] for labels, text in out]


def _run_routes(play_id, slots, by, los, flip):
    """
    Schéma d'une course : tous les bloqueurs, dans les mêmes rôles que le moteur 2D (FootballEngine/run_schemes). Couleurs : porteur (run), lineman qui tire (pull),
    kick-out (kick), bloqueur de tête (lead), les autres (block) ; « read » : le défenseur que le QB lit, laissé libre. Défense supposée : quatre hommes sur la ligne.
    """
    run = RUN_PLAYS[play_id]
    sch = RSC.scheme(play_id) or RSC.Scheme()
    aim_y, _ = G.run_aim(play_id, by)
    s = 1.0 if aim_y >= by else -1.0
    option = run.option and sch.keep_aim is not None
    keep_y = by + s * sch.keep_aim if option else aim_y
    give_y = by + s * sch.give_aim if option else aim_y
    hole = keep_y if option else aim_y
    man = {p.label: p for p in slots}
    qb, rb = man["QB"], man.get("RB")
    if run.carrier == "WR":                                               # il vient de l'autre côté du jeu, en motion derrière le QB
        carrier = max((p for p in slots if p.group == "WR"), key=lambda p: -s * (p.y - by))
    else:
        carrier = qb if run.carrier == "QB" and not option else rb or qb
    routes, busy, jobs = [], set(), []
    kind = RSC.base(play_id)
    side = lambda p: s * (p.y - by)                                       # noqa: E731

    def line(p, kind, pts, text="", settle=None):
        busy.add(p.label)
        if text:
            jobs.append((p.label, text))
        routes.append({"label": p.label, "kind": kind, "pts": [[flip(y), round(x, 1)] for y, x in pts], "settle": kind != "run" if settle is None else settle,
                       "start": [flip(p.y), round(p.x - los, 1)]})

    who = RSC.cast(sch, [p for p in slots if p is not carrier], s, by, los)
    te, line_edge = who["te"], max([side(p) for p in slots if p.group in ("OL", "TE")])
    spot = {"emol": by + s * max(6.2, line_edge + 0.6), "dt": by + s * 1.4, "back_emol": by - s * 6.2, "corner": by + s * 13.5, "force": by + s * max(8.0, line_edge + 2.2)}
    if run.rpo:                                                           # la passe de l'option : seuls les receveurs qui sortent la courent
        for p in slots:
            name = G.concept_routes(run.rpo, slots, default="").get(p.label)
            if name and name != "block" and p.group in ("WR", "TE"):
                pts, settle = G.route_points(name, p.x, p.y, p.side)
                busy.add(p.label)
                routes.append({"label": p.label, "kind": "route", "route": name, "pts": [[flip(q[1]), round(q[0] - los, 1)] for q in pts], "settle": settle, "options": _branches(name, pts, by, los, flip),
                               "start": [flip(p.y), round(p.x - los, 1)]})
    # --- hommes à mission : kick-out, linemen qui tirent, bloqueur de tête, crack
    kicker = who.get(sch.kick) if sch.kick else None
    if kicker is not None:
        end, up = spot[sch.on], 5.0 if sch.on in ("corner", "force") else 1.6
        word = ("pulls and kicks out " if kicker.group == "OL" else "crosses behind the line and hits " if sch.on == "back_emol" else "hits " if sch.on == "dt" else "kicks out ") + KICK_WORDS[sch.on]
        out = 1.0 if end >= kicker.y else -1.0
        if kicker.group == "OL" or sch.on == "back_emol":                 # derrière la ligne, puis vers son homme
            line(kicker, "kick", [(kicker.y + out * 0.8, -3.0), (end - out * 1.8, -3.0), (end, up)], word)
        elif kicker.group == "TE" and abs(kicker.y - end) < 2.5:
            line(kicker, "kick", [(end + out * 0.5, 1.8)], word)
        else:
            line(kicker, "kick", [(end - out * 2.4, -1.8), (end, up)], word)
    for k, role in enumerate(sch.wraps):
        p = who.get(role)
        if p is None or p.label in busy:
            continue
        wide = abs(hole - by) > 6.0
        y = hole + ((0.9 * s * (1 if k == 0 else -1) if len(sch.wraps) > 1 else 0.0) - 2.0 * s if wide else -0.5 * s)
        if p.group == "OL":
            deep = -3.4 - (0.0 if k == 0 else 0.7)
            line(p, "pull", [(p.y + s * 0.8, deep), (y - s * 1.8, deep), (y, 0.2), (y + (0.0 if wide else -0.4 * s), 5.0)], "pulls and leads outside" if wide else "pulls through the open hole onto a linebacker")
        else:
            line(p, "lead", [(hole - 0.6 * s, -0.8), (hole - 0.2 * s, 4.2)], "leads through the hole onto a linebacker")
    if sch.seal and who.get(sch.seal) is not None and who[sch.seal].label not in busy:
        line(who[sch.seal], "kick", [(spot["back_emol"], 0.2)], "blocks the backside end")
    if sch.crack:
        wrs = [p for p in slots if p.group == "WR" and side(p) > 0]
        if wrs:
            p = min(wrs, key=side)
            line(p, "kick", [(p.y - s * 2.0, 2.0), (by + s * 6.0, 5.5)], "cracks inside on the linebacker")
    if sch.quick and who["fb"] is not None:
        line(who["fb"], "block", [(spot["back_emol"] + s * 1.2, -0.6), (spot["back_emol"], 0.6)], "blocks the backside end")
    if sch.pitch and sch.dive and who["fb"] is not None:                 # triple option : le premier plongeon
        line(who["fb"], "lead", [(by + s * 1.8, -0.6), (by + s * 1.8, 4.2)], "dives first, then blocks a linebacker")
    if not run.option and who["fb"] is not None and who["fb"].label not in busy and who["fb"] is not carrier and play_id != "qb_sneak":
        inside = abs(aim_y - by) < 6.0
        line(who["fb"], "lead", [(aim_y - (0.0 if inside else 2.0 * s), -0.6), (aim_y - (0.4 * s if inside and aim_y != by else 0.0), 4.2)],
             "takes the linebacker in the hole, one on one" if sch.iso else "leads through the hole" if inside else "leads outside")
    # --- joueurs qui lisent le front : dessinés comme ils jouent contre une ligne à quatre (4-3 over)
    if sch.rules:
        men = [p for p in slots if p is not carrier]
        edge_y = max((p for p in slots if p.group in ("OL", "TE")), key=side).y
        plan = BR.resolve(RSC.rules_of(sch, who), men, BR.nominal_front(by, los, slots), s, by, los, hole)
        for p in men:
            if p.label in plan and p.label not in busy:
                kind_, pts, word = BR.sketch(p, plan[p.label], s, by, los, hole, edge_y)
                line(p, kind_, pts, word)
    # --- la ligne
    wall = sorted((p for p in slots if p.group in ("OL", "TE") and p.label not in busy and p is not carrier), key=side)
    climb = "double team, then one of them climbs to a linebacker"
    if sch.duo:                                                           # duo : deux prises à deux, puis un homme de chaque monte
        pair = [(who["pg"], who["c"], spot["dt"])] + ([(te, who["pt"], spot["emol"] - s * 0.6)] if te is not None else [])
        for first, helper, y in pair:
            line(first, "block", [(y + s * 0.5, 1.6)], climb)
            line(helper, "block", [(y - s * 0.7, 1.3), (y - s * 0.9, 4.6)], climb)
        for p in wall:
            if p.label not in busy:
                line(p, "block", [(p.y, 1.8)], "blocks the man on him")
    elif sch.front == "gap":
        play = [p for p in wall if side(p) > 0.5]
        gone = who["bg"] is not None and who["bg"].label in busy
        for p in play:
            if p is play[-1] and (sch.on != "emol" and not sch.read or sch.on == "emol" and kicker is None):       # personne ne sort l'ailier : le plus large le prend
                line(p, "block", [(p.y + s * 0.4, 1.8)], "blocks the end")
            else:
                line(p, "block", [(p.y - s * 1.7, 2.3)], "blocks down, toward the center")
        for p in wall:
            if p in play:
                continue
            if p.label == "C":
                line(p, "block", [(p.y - s * (1.9 if gone else 0.0), 1.8)], "blocks back for the guard who left" if gone else "blocks the man on him")
            elif p is who["bt"] and gone:                                 # il ferme derrière le guard parti
                line(p, "block", [(p.y + s * 1.2, 1.6)], "closes the door behind the puller")
            else:
                line(p, "block", [(p.y, 1.8)], "blocks the man on him")
    else:
        step = 0.0 if aim_y == by or sch.passet or sch.iso else 1.0 if abs(aim_y - by) < 6.0 and not sch.reach else 1.8
        toward = s if not option or sch.give_aim > 0 else -s              # zone : tout le monde du même côté, celui du back
        way = "left" if toward > 0 else "right"
        text = ("shows pass, then blocks" if sch.passet else "blocks the man on him, leaves the linebacker" if sch.iso else "blocks straight ahead" if not step
                else f"runs {way}, hooks the outside shoulder" if sch.reach else f"steps {way} with the whole line, blocks his zone")
        for p in wall:
            if sch.read == "emol" and p is te:                            # l'ailier est lu : le TE le laisse et monte au second rideau
                line(p, "block", [(p.y + s * 1.6, 1.6), (p.y + s * 0.4, 4.6)], "leaves the end, climbs to a linebacker")
            elif sch.iso == "fb" and p is te:                             # iso : le tackle a l'ailier, le TE est libéré
                line(p, "block", [(p.y + s * 0.6, 1.4), (p.y + s * 0.8, 4.6)], "leaves the end to the tackle, climbs to the second level")
            elif sch.iso == "fb" and p is who["pt"]:
                line(p, "block", [(p.y + s * 0.6, 1.9)], "blocks the end, leaves the linebacker to the lead blocker")
            elif sch.iso == "fb" and p.label == "C":
                line(p, "block", [(p.y + s * 0.2, 1.6), (p.y + s * 0.6, 4.4)], "doubles the tackle with the guard, then one of them climbs to the middle linebacker")
            elif sch.passet:                                              # il recule d'abord comme sur une passe
                line(p, "block", [(p.y, -2.4), (p.y + (0.5 if p.y > by else -0.5 if p.y < by else 0.0), 0.8)], text)
            elif sch.reach:
                line(p, "block", [(p.y + toward * 1.4, -0.4), (p.y + toward * 2.2, 1.7)], text)
            else:
                line(p, "block", [(p.y + toward * step, 1.9 if step < 1.5 else 1.5)], text)
    if sch.read:
        up_r = 4.5 if sch.read == "force" else 1.4
        y = {"emol": spot["emol"], "dt": spot["dt"], "back_emol": spot["back_emol"], "force": spot["force"]}[sch.read]
        routes.append({"label": "", "kind": "read", "pts": [[flip(y), up_r]], "settle": False, "start": [flip(y), up_r]})
    # --- receveurs : ils bloquent leur corner
    for p in slots:
        if p.group == "WR" and p.label not in busy and p is not carrier:
            line(p, "block", [(p.y, round(p.x - los + 2.6, 1))])
    # --- le ballon
    text = CARRIER_WORDS.get(kind) or CARRIER_WORDS["inside" if abs(aim_y - by) < 6.0 else "outside"]
    blockers, jobs = jobs, []
    def path(p, y, counter=False):
        x0 = p.x - los
        if counter:                                                       # pas de côté à l'opposé, puis il coupe
            return [(p.y - s * 3.2, x0 + 0.3), (y, 0.8), (y, 8.0)]
        if abs(y - by) > 6.0:
            t = 1.0 if y > by else -1.0
            return [(p.y + (y - p.y) * 0.7, -1.6), (y, 2.0), (y + t * 1.5, 8.0)]
        return [(p.y + (y - p.y) * 0.3, x0 * 0.55), (y, 0.6), (y, 8.0)]

    if play_id == "qb_sneak":
        line(qb, "run", [(qb.y, 3.0)], text)
    elif option:
        line(qb, "run", path(qb, keep_y), "reads R: if he goes after the back, " + KEEP_WORDS[kind])
        if rb is not None and sch.dive and who["fb"] is None:             # un seul back : il plonge
            line(rb, "run", path(rb, by + s * 1.8), "takes the dive if R stays on the quarterback")
        elif rb is not None:
            line(rb, "run", path(rb, give_y), GIVE_WORDS[kind] + ", gets it if R stays on the quarterback")
    elif run.carrier == "WR":
        if play_id == "reverse" and rb is not None:                       # fausse remise au back de l'autre côté
            line(rb, "block", [(by - s * 6.0, -2.0)], "fakes the run the other way")
        line(carrier, "run", [(by - s * 7.0, -3.2 if qb.x - los > -3.0 else qb.x - los + 1.2), (by + s * 5.0, -3.0), (aim_y, 1.0), (aim_y + s * 1.0, 8.0)], text)
    else:
        line(carrier, "run", path(carrier, aim_y, run.style == "counter" or play_id.startswith("counter")), text)
        if run.carrier == "QB" and rb is not None and rb.label not in busy:
            line(rb, "lead", [(aim_y + (1.2 if aim_y == by else 0.0), -0.6), (aim_y + (1.2 if aim_y == by else -0.4 * s), 4.2)], "leads through the hole")
    if run.rpo:
        jobs.append(("QB", "reads a linebacker: hands off if he drops, throws if he steps up"))
    return routes, _who(jobs + blockers)


def _motion_routes(motion, slots, kind, formation, code, los, by, flip):
    """
    La motion appelée avec le jeu, comme le moteur la joue (presnap2d) : les joueurs qui bougent sont mis à leur place du snap (leurs routes en partent)
    et leur trajet est à dessiner. Retourne (trajets, raison si la motion ne se joue pas de cet alignement).
    """
    from FootballEngine import motions as MO
    from FootballEngine import presnap2d as PRE
    ok, why = MO.compatible(motion, formation, code, kind)
    if not ok:
        return [], why
    m = MO.get(motion)
    mover, partner, why = PRE._cast(slots, m, los, by)
    if mover is None:
        return [], why
    spots = PRE.places(slots, mover, los, by)
    side = mover.side or (1 if mover.y >= by else -1)
    moves = [(mover, MO.waypoints(m, mover.x, mover.y, los, by, side, (partner.x, partner.y) if partner else None, spots))]
    if partner:
        moves.append((partner, [PRE._partner_end(m, partner, mover, los)]))
    point = lambda x, y: [flip(y), round(x - los, 1)]
    paths = []
    for s, pts in moves:
        paths.append({"label": s.label, "kind": "shift" if m.kind == "shift" else "motion", "start": point(s.x, s.y), "pts": [point(*p) for p in pts], "settle": m.kind == "shift" or m.settle})
        s.x, s.y = pts[-1]
        s.side = 1 if s.y >= by else -1
        if s.x < los - 3.0 and abs(s.y - by) < 1.0:
            s.side = spots["strong"]
    return paths, ""


def _read_text(d, n) -> str:
    """Receveurs de la n-ième lecture du QB, en clair : « X slant or Z slant »."""
    return " or ".join(r["label"] + " " + r["route"].replace("_", " ") for r in d["routes"] if r.get("read") == n)


def diagram(play_id, formation=None, personnel=None, motion=None):
    """Schéma d'un jeu en repère d'écran : x = largeur (0 à gauche, 53,3 à droite), y = profondeur en yards (positif vers l'en-but adverse).
    `formation` (clé de FORMATIONS) et `personnel` : dessine le jeu depuis cet alignement au lieu de sa formation de schéma. `motion` : la motion appelée avec."""
    is_run = play_id in RUN_PLAYS
    code, form = _formation(play_id, is_run)
    if formation in FORMATIONS:
        kind = "run" if is_run else "pass"
        for c in (personnel, code, *OFF_PERSONNEL):
            if c in OFF_PERSONNEL and formation_allowed(formation, c, kind):
                code, form = c, formation
                break
    pers = OFF_PERSONNEL[code]
    off = SimpleNamespace(ol=_stub(5), qb=SimpleNamespace(), rbs=_stub(pers.rb), tes=_stub(pers.te), wrs=_stub(pers.wr))
    los, by = 0.0, G.MID
    slots = G.offense_alignment(off, form, los, by, strength="left" if is_run and play_id.endswith(("_left", "_right")) else None)      # « strong » = côté gauche
    flip = lambda y: round(G.FIELD_W - y, 1)                       # « gauche » = y croissants -> à gauche de l'écran
    moves, motion_why = _motion_routes(motion, slots, "run" if is_run else "pass", form, code, los, by, flip) if motion else ([], "")
    players = [{"label": s.label, "group": s.group, "x": flip(s.y), "y": round(s.x - los, 1)} for s in slots]
    routes, who, roll = [], [], 0.0
    if is_run:
        routes, who = _run_routes(play_id, slots, by, los, flip)
    else:
        table = G.concept_routes(play_id, slots, default="")
        if play_id in RS.MESH_CONCEPTS:
            table = RS.one_crosser_per_side(table, [(s.label, s.y, by) for s in slots if s.group in ("WR", "TE", "RB")])
        concept = PASS_CONCEPTS.get(play_id)
        if play_id in plays2d.BOOT_CONCEPTS:                                   # le QB sort de la poche, du même côté qu'en match
            out, table = plays2d._boot_side(slots, table, by)
            roll = out
            qb = next(s for s in slots if s.group == "QB")
            fake = [(by - out * 1.2, min(qb.x - los, -3.2))] if concept and concept.play_action else []
            routes.append({"label": "QB", "kind": "qb", "pts": [[flip(y), round(x, 1)] for y, x in fake + [(by + out * 3.0, -6.2), (by + out * 7.5, -5.8)]], "settle": False,
                           "start": [flip(qb.y), round(qb.x - los, 1)]})
        runners = []
        for s in slots:
            name = table.get(s.label)
            if not name or s.group in ("OL", "QB"):
                continue
            if name == "block":
                routes.append({"label": s.label, "kind": "block", "pts": [[flip(s.y), round(s.x - los + 1.5, 1)]], "settle": False,
                               "start": [flip(s.y), round(s.x - los, 1)]})
                continue
            pts, settle = G.route_points(name, s.x, s.y, s.side)
            runners.append({"slot": s, "route": name, "start": (s.x, s.y), "pts": pts, "settle": settle, "back": s.group == "RB",
                            "release": 0.8 if s.group == "RB" else 0.0})
        if runners and not set(table.values()) & set(plays2d.SCREEN_ROUTES):          # la même règle d'espacement qu'en match (les écrans sont à part)
            reads = [pos for pos, _ in concept.reads] if concept else []
            runners.sort(key=lambda r: reads.index(r["slot"].group) if r["slot"].group in reads else len(reads))
            RS.adjust(runners, by, bool(concept and concept.play_action), play_id in RS.MESH_CONCEPTS)
        target = next((r for r in runners if r["route"] in plays2d.SCREEN_ROUTES), None)
        if target is not None:                                                  # écran : trois linemen sortent devant le receveur
            ty = target["pts"][-1][1]
            for k, s in enumerate(sorted((s for s in slots if s.group == "OL"), key=lambda s: abs(s.y - ty))[:3]):
                away = max(-3.0, min(3.0, ty - s.y)) if abs(ty - by) > 3.0 else (s.y - by) * 0.3
                routes.append({"label": s.label, "kind": "pull", "pts": [[flip(s.y + away * 0.6), 0.4], [flip(s.y + away), 4.0 + 0.8 * k]], "settle": True,
                               "start": [flip(s.y), round(s.x - los, 1)]})
        for r in runners:
            s = r["slot"]
            routes.append({"label": s.label, "kind": "route", "route": r["route"], "pts": [[flip(p[1]), round(p[0] - los, 1)] for p in r["pts"]],
                           "settle": r["settle"], "options": _branches(r["route"], r["pts"], by, los, flip), "start": [flip(s.y), round(s.x - los, 1)]})
        nth = {target["slot"].label: 1} if target is not None else PR.drawn(play_id, [(r["slot"].label, r["route"], r["pts"][-1][1] if r["pts"] else r["start"][1]) for r in runners], by, roll)
        for r in routes:
            if r["kind"] == "route" and r["label"] in nth:
                r["read"] = nth[r["label"]]                                  # première et deuxième lecture du QB
    return {"personnel": code, "formation": form, "formation_label": FORMATIONS[form]["set_label"], "snap": FORMATIONS[form]["snap"], "snap_label": SNAPS[FORMATIONS[form]["snap"]], "players": players, "routes": moves + routes, "who": who, "motion_why": motion_why}


def _branches(name, pts, ball_y, los, flip):
    """Route à lecture : ce que le receveur peut courir ensuite, dessiné en pointillés (geometry.option_branches, la même table que le moteur)."""
    return [{"pts": [[flip(y), round(x - los, 1)] for x, y in b["pts"]], "settle": b["settle"]} for b in G.drawn_branches(name, pts, ball_y)]


def diagrams(formation, personnel, motion=None):
    """Schémas de tous les jeux jouables depuis `formation` (clé de FORMATIONS), par identifiant de jeu."""
    return {pid: diagram(pid, formation, personnel, motion) for pid in PL.OFF_PLAYS}


def category(play_id):
    return CPT.grand_type(play_id)


def play_formation_table(play_id):
    """Formations où le jeu peut se jouer, de la plus courante à la plus rare ; sans table, sa seule formation de schéma."""
    table = SCH.play_formations(play_id)
    return [f for f, _ in sorted(table.items(), key=lambda kv: -kv[1])] if table else [_formation(play_id, play_id in RUN_PLAYS)[1]]


FORMATION_NOTES = {                   # keys = formation id (alignment), not the snap
    "singleback": "One back behind the QB, one TE and three receivers (11) or two TEs (12): the most common formation. Played under center (inside runs, better play fake), in shotgun (earlier read, draw) or in pistol (run / pass balance, base of the Option).",
    "i_form": "Fullback then tailback lined up behind the QB under center: the king formation of the inside run (+1.9) and the play fake. Needs 2 backs (20, 21, 22).",
    "strong_i": "The fullback is offset to the strong side, behind the tackle: inside run +1.8, base for Power Run and iso plays. Needs 2 backs (20, 21, 22).",
    "weak_i": "The fullback is offset to the weak side, the opposite of the Strong I: the tailback chooses his side and the defense misreads the strength. Needs 2 backs.",
    "pro_set": "Two backs side by side behind the QB: outside runs and play fakes, base of the West Coast. Needs 2 backs (20, 21, 22).",
    "ace": "Two tight ends in line and only one back: balanced, good run and play-action threat. Needs 2 TE and 1 back (12, 13).",
    "heavy": "Fullback and TE tight, three to four blockers in front of the QB: inside run +2.4 and protection, but the defense won't be fooled. Needs 3 blockers (12, 13, 21, 22).",
    "six_ol": "A sixth lineman, ineligible, next to the right tackle: one more blocker and one receiver less (12j, 21j, 22j). Inside run +2.6 and protection, but the defense knows what is coming. In the Erhardt-Perkins and Power Run playbooks; other systems must create it.",
    "tackle_over": "A tackle declared eligible lines up as a tight end (12t, 22t): a blocker in line who can still catch the ball (think Nate Solder). In the Erhardt-Perkins and Power Run playbooks; other systems must create it.",
    "wing": "One TE wing and an offset fullback: outside runs +1.6 and play fakes. Needs 1 TE and 2 backs (21, 22).",
    "unbalanced": "An unbalanced line (TE G C G T T): the left tackle moves to the right, the tight end takes his place. Outside run +1.8 on the strong side; needs a TE (11, 12, 13, 21, 22).",
    "twins": "Two receivers (outside and slot) on one side, a single one on the other, the TE in line: the balanced 2x1. Needs 2 WR and 1 TE (11, 12, 21).",
    "trey": "One TE and two receivers on the same side, the last receiver isolated on the other: run/pass mix, +1.0 against zone. Needs 1 TE and 2 WR (11, 12, 21).",
    "doubles": "Personnel 10, two receivers on each side (one outside, one slot): a balanced 4-receiver set, slight advantage against all coverages. Needs 4 WR (10).",
    "trips": "Three receivers on the same side: overloads the zone (+1.4 vs zone). Passes only, 3 WR (10, 11, 20).",
    "bunch": "Three clustered receivers: their routes cross and hinder man coverage (+2.2 vs man), less good vs zone. Passes only, 3 WR.",
    "empty": "No back in the backfield: five receivers. The defense must declare its coverage, but no one helps with protection: the QB faces more pressure. Pass only (10, 11).",
}
SET_ORDER = ("singleback", "i_form", "strong_i", "weak_i", "pro_set", "ace", "heavy", "six_ol", "tackle_over", "wing", "unbalanced", "twins", "trey", "doubles", "trips", "bunch", "empty")


def formations():
    """Formations = alignements (singleback, I-formation, Strong I, Twins, Trips...). Le snap (sous le centre, shotgun, pistol) est une propriété à part."""
    out = []
    for sid in SET_ORDER:
        keys = [k for k, f in FORMATIONS.items() if f["set"] == sid]
        out.append({"id": sid, "label": FORMATIONS[keys[0]]["set_label"], "note": FORMATION_NOTES.get(sid, ""), "snaps": [FORMATIONS[k]["snap"] for k in keys],
                    "kinds": sorted({kd for k in keys for kd in FORMATIONS[k].get("kinds", ("run", "pass"))}, reverse=True), "keys": keys})
    return out


def assignments_view(team, book, players, position, plays):
    """
    Shared assignments of a position group (blocks and protections for the OL, line tasks for the DL): average mastery of the group on each, how many
    plays rely on it, and the staff that teaches it (coordinator + position coach: Game/playbook_learning._skill_teaching).
    """
    from FootballEngine import assignments as AS
    from FootballEngine import roster
    group = list(players.loc[(players["team"] == team) & (players["position"] == position), "player_id"])
    uses = {}
    for key in plays:
        for s in AS.skills_for(position, key):
            uses[s] = uses.get(s, 0) + 1
    items = [{"key": s, "label": AS.label(s), "mastery": round(sum(book.get(p, s) for p in group) / max(1, len(group)), 1), "plays": uses.get(s, 0),
              "kind": s.split(":")[1]} for s in AS.all_skills(position)]
    side = "OC" if position in knowledge_positions("offense") else "DC"
    coaches = roster.coach_table().get(team) or {}
    pos_key = PL.POSITION_COACH.get(position, "")

    def who(k):
        c = coaches.get(k)
        return {"role": k, "name": getattr(c, "name", "—"), "teaching": round(float(c.teaching)) if c else None}
    return {"position": position, "players": len(group), "weight": AS.WEIGHTS[position], "items": items,
            "staff": {"coordinator": who(side), "position_coach": who(pos_key), "factor": round(PL._skill_teaching(team, position), 2), "plays_factor": round(
                PL._teaching(team) if side == "OC" else PL._teaching_def(team), 2)}}


def knowledge_positions(side):
    from FootballEngine import knowledge
    return knowledge.OFFENSE_POSITIONS if side == "offense" else knowledge.DEFENSE_POSITIONS


def motions_view(team, book, mine, scheme):
    """Motions du playbook : ce que fait chacune, si le schéma de l'OC l'utilise, et ce que les receveurs, tight ends et backs de votre équipe en savent."""
    from FootballEngine import assignments as AS
    from FootballEngine import motions as MO
    use = MO.SCHEME_USE.get(scheme or "") or {}
    movers = mine[mine["position"].isin(AS.MOTION_POSITIONS)]["player_id"].tolist()
    avg = lambda key: round(sum(book.get(p, key) for p in movers) / max(1, len(movers)), 1)
    out = []
    for m in MO.MOTIONS.values():
        out.append({"id": m.id, "label": m.name, "text": m.text, "kind": m.kind, "plays": list(m.kinds), "mover": "/".join(m.movers), "reveal": m.reveal,
                    "in_scheme": m.id in (use.get("weights") or {}), "weight": (use.get("weights") or {}).get(m.id, 0.0), "mastery": avg(MO.mastery_key(m.id)),
                    "path": [[d, lat if isinstance(lat, (int, float)) else {"edge": 6.0, "slot": 9.0, "over": -9.0}.get(lat, 0.0)] for d, lat in m.path]})
    return {"items": sorted(out, key=lambda i: (-i["weight"], i["label"])), "rate": round(MO.choice_rate(scheme), 2), "timing": avg(MO.TIMING_SKILL), "scheme": scheme}


def settings_view(team, book, mine):
    """Audibles (qui les appelle, feuille avant le match) et paquet no huddle de votre équipe : réglages du joueur ou, sans réglage, ce que décide le staff."""
    from FootballEngine import audibles as AU, knowledge as KN, nohuddle as NH, roster, team_settings as TS
    from FootballEngine.playbook import COVERAGES, PASS_CONCEPTS, RUN_PLAYS
    sheet = roster.load_team(team).fresh()
    TS.apply(sheet)
    cfg = TS.get(team)
    by, q = AU.caller_of(sheet, "offense")
    key = f"view|{team}"
    off = AU.build_sheet(sheet, "offense", None, key)
    dfn = AU.build_sheet(sheet, "defense", None, key)
    starters = [p for pos, n in (("QB", 1), ("RB", 1), ("WR", 3), ("TE", 1), ("OL", 5)) for p in sheet.at(pos, n)]
    avg = lambda f: round(sum(f(p) for p in starters) / max(1, len(starters)), 1)
    plays = lambda table, kind: [{"id": k, "label": PL.play_label(k), "kind": kind} for k in table]
    package = []
    for pid in NH.default_package(sheet):
        package.append({"id": pid, "label": PL.play_label(pid), "kind": "run" if pid in RUN_PLAYS else "pass", "basic": pid in NH.BASIC,
                        "nh": avg(lambda p: KN.own_mastery(p, NH.key(pid))), "play": avg(lambda p: KN.mastery_of(p, pid))})
    qb = sheet.at("QB", 1)
    return {"audibles": {"by": by, "quality": round(q, 1), "forced": "audible_sheet" in cfg, "forced_by": "audible_by" in cfg, "callers": list(AU.CALLERS),
                         "offense": [{**r, "label": PL.play_label(r["play"]), "mastery": avg(lambda p: KN.mastery_of(p, r["play"]))} for r in off],
                         "defense": [{**r, "label": COVERAGES[r["coverage"]].name} for r in dfn],
                         "triggers": {"man": "Defense plays man", "zone": "Defense plays zone", "blitz": "Blitz seen", "run": "Run look", "pass": "Pass look"},
                         "slots": {"offense": AU.slot_count(q, "offense"), "defense": AU.slot_count(q, "defense")}, "max": dict(AU.MAX_AUDIBLES),
                         "qb": {"name": qb[0].name, "awareness": round(float(qb[0].a.get("awareness", 70.0)), 1)} if qb else None,
                         "pass": plays(PASS_CONCEPTS, "pass"), "run": plays([k for k, r in RUN_PLAYS.items() if r.carrier == "RB" and not r.trick], "run"),
                         "coverages": [{"id": k, "label": c.name} for k, c in COVERAGES.items()]},
            "no_huddle": {"package": package, "forced": "nh_package" in cfg, "size": NH.package_size(sheet.oc.play_calling, sheet.oc.scheme), "max": NH.MAX_SIZE,
                          "floor": NH.OFF_PACKAGE_FLOOR, "candidates": plays(PASS_CONCEPTS, "pass") + plays(RUN_PLAYS, "run")}}


def save_settings(save, body):
    """Enregistre vos réglages d'audibles et de paquet no huddle (FootballEngine/team_settings). `reset` : liste de champs à effacer (retour au choix du staff)."""
    from FootballEngine import team_settings as TS
    fields = {k: body[k] for k in TS.FIELDS if k in body}
    for k in body.get("reset") or []:
        if k in TS.FIELDS:
            fields[k] = None
    if not fields:
        raise ValueError("Nothing to save.")
    TS.update(save["team"], fields)
    from FootballEngine import roster
    return settings_view(save["team"], None, None)


def same_reads(team):
    """Les jeux où une route se choisit en courant : la chance que le QB et chacun de ses trois premiers receveurs voient la même chose, {jeu: [(nom, %)]}. Elle monte avec les répétitions."""
    from FootballEngine import geometry as G, plays2d as P2, roster
    from FootballEngine.playbook import OFF_PERSONNEL
    from FootballEngine import resolve as R
    try:
        off = R.build_off_unit(roster.load_team(team).fresh(), OFF_PERSONNEL["11"], "pass")
    except (KeyError, IndexError, ValueError, AttributeError):          # effectif incomplet (intersaison)
        return {}
    if off.qb is None:
        return {}
    plays = [pid for pid in PL.OFF_PLAYS if any(r in G.OPTION_ROUTES for r in G.CONCEPT_ROUTES.get(pid, {}).values())]
    return {pid: [(r.name, round(100 * P2.same_page(off.qb, r, pid))) for r in off.wrs[:3]] for pid in plays}


def choice_view(save):
    """Head coach : quel playbook l'équipe joue de chaque côté, le vôtre ou celui du coordinateur. None quand ce choix ne vous revient pas."""
    from FootballEngine import roster, team_settings as TS
    from Game import modes
    staff = roster._load_coaches("Coaches").get(save.get("team")) or {}
    hc = staff.get("HC")
    if not modes.controls_coach(save) or hc is None:
        return None
    saved = TS.get(save.get("team")).get("playbook_choice") or {}
    out = {"hc": hc.name, "sides": {}}
    for side, (role, _) in roster.PLAYBOOK_SIDES.items():
        coordinator, table = staff.get(role), SCH.OFFENSE_SCHEMES if side == "offense" else SCH.DEFENSE_SCHEMES
        if coordinator is None:
            continue
        c = saved.get(side) if (saved.get(side) or {}).get("hc") == hc.name else None
        design = (TS.get(save.get("team")).get("playbook_design") or {}).get(side)
        created = bool(design and design.get("owner") == hc.name)          # un playbook créé impose son système
        if created:
            c = {**(c or {"from": "coordinator"}), "scheme": design["scheme"]}
        default = next((s for s in (hc.scheme, coordinator.scheme) if s in table), next(iter(table)))
        out["sides"][side] = {"from": (c or {}).get("from", "coordinator"), "scheme": (c or {}).get("scheme", default), "schemes": sorted(table),
                              "coordinator": coordinator.name, "coordinator_scheme": coordinator.scheme, "role": role, "own_scheme": hc.scheme if hc.scheme in table else "", "created": created}
    return out


def set_choice(save, body):
    from FootballEngine import team_settings as TS
    shown = choice_view(save)
    side = body.get("side")
    if shown is None or side not in shown["sides"]:
        raise ValueError("Only the head coach chooses the playbook.")
    source = body.get("from")
    scheme = body.get("scheme") or shown["sides"][side]["scheme"]
    saved = dict(TS.get(save["team"]).get("playbook_choice") or {})
    saved[side] = {"from": source, "hc": shown["hc"], "scheme": scheme}
    TS.update(save["team"], {"playbook_choice": saved})
    return choice_view(save)


def view(save):
    from Game import play_designer
    play_designer.convert_plays(save)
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
    reads = same_reads(team)
    assign = assignments_view(team, book, players, "OL", PL.OFF_PLAYS)
    ol_skill = {i["key"]: i["mastery"] for i in assign["items"]}
    for pid in PL.OFF_PLAYS:
        is_run = pid in RUN_PLAYS
        item = {"id": pid, "label": PL.play_label(pid), "kind": "run" if is_run else "pass", "category": category(pid), "base": pid in base, "signature": pid in signature,
                "mastery": round(sum(book.effective(p, pid) for p in mine["player_id"]) / max(1, len(mine)), 1), "note": NOTES.get(pid, ""),
                "diagram": diagram(pid)}
        if is_run:
            r = RUN_PLAYS[pid]
            item["info"] = {"Type": "Run " + ("interior" if r.gap == "inside" else "exterior"), "Ball carrier": r.carrier,
                            "Vs.": ", ".join(f"{k} {v:+g}" for k, v in sorted(r.fit.items(), key=lambda kv: -kv[1]) if v > 0) or "—"}
        else:
            c = PASS_CONCEPTS[pid]
            item["info"] = {"Depth": {"short": "Short", "intermediate": "Medium", "deep": "Long"}[c.depth],
                            "QB reads": " → ".join(t for t in (_read_text(item["diagram"], n) for n in (1, 2)) if t)}
            item["measured"] = (lambda form, code: f"{code} personnel, {FORMATIONS[form]['label'].lower()}")(*play_lab._look(pid))          # la mesure vaut pour cet alignement
            item["covers"] = {COVER_LABEL[k]: round(c.fit.get(k, 0) / FIT_PER_YARD, 1) for k in COVERS}          # en yards par action, mesurés if c.fit else {}
        if reads.get(pid):
            item["info"]["Same read as the QB"] = ", ".join(f"{name} {pct}%" for name, pct in reads[pid]) + " (grows with reps of this play, for both of them)"
        from FootballEngine import assignments as AS
        skills = AS.skills_for("OL", pid)
        if skills:
            item["assignment"] = {"key": skills[0], "label": AS.label(skills[0]), "mastery": ol_skill.get(skills[0])}
        item["concept"] = CPT.PLAY_CONCEPT[pid]
        item["beats"] = CPT.beats(pid)
        item["fits"] = {k: round(v, 1) for k, v in CPT.fits(pid).items() if v}
        table = play_formation_table(pid)
        item["formations"] = list(dict.fromkeys(FORMATIONS[k]["set"] for k in table))
        item["formation_snaps"] = {sid: [FORMATIONS[k]["snap"] for k in table if FORMATIONS[k]["set"] == sid] for sid in item["formations"]}
        item["home_formation"] = FORMATIONS[_formation(pid, is_run)[1]]["set"]
        item["home_snap"] = FORMATIONS[_formation(pid, is_run)[1]]["snap"]
        forms = SCH.play_formations(pid)
        if forms:
            item["info"]["Formations"] = ", ".join(dict.fromkeys(FORMATIONS[f]["set_label"] for f, _ in sorted(forms.items(), key=lambda kv: -kv[1])))
        plays.append(item)
    forms = formations()
    for f in forms:
        f["plays"] = [p["id"] for p in plays if f["id"] in p["formations"]]
    concepts = [{"id": c.id, "label": c.label, "note": c.note, "plays": [p for p in c.plays if p in PL.OFF_PLAYS], "kind": "run" if c.plays[0] in RUN_PLAYS and not
                 any(p in PASS_CONCEPTS for p in c.plays) else "pass" if not any(p in RUN_PLAYS for p in c.plays) else "mixed"} for c in CPT.CONCEPTS.values()]
    defenses = [{"id": k, "label": lab, "group": grp, "plays": sorted((p["id"] for p in plays if k in p["beats"]), key=lambda i: -next(q["fits"].get(k, 0) for q in plays if q["id"] == i))}
                for k, (lab, grp) in CPT.DEFENSES.items()]
    from FootballEngine import team_settings as TS
    from Game import play_designer
    return {"my_concepts": play_designer.concept_calls(team), "my_procedures": [{"name": p["name"], "personnel": p["personnel"], "motion": p.get("motion") or ""} for p in TS.get(team).get("custom_procedures") or []], "custom_plays": [{**p, "diagram": play_designer.diagram(p)} for p in TS.get(team).get("custom_plays") or []], "motions": motions_view(team, book, mine, scheme), **settings_view(team, book, mine), "playbook_choice": choice_view(save), "my_book": sorted(PL.offense_playbook(oc)) if getattr(oc, "design", None) and oc.design["mode"] == "scratch" else None, "assignments": assign, "team": team, "scheme": scheme, "categories": [{"id": k, "label": n} for k, n in CATEGORIES], "plays": plays, "base": base,
            "formations": forms, "snaps": [{"id": k, "label": v} for k, v in SNAPS.items()], "concepts": [c for c in concepts if c["plays"]], "defenses": defenses}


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


def defense_view():
    """Defensive playbook: for each defense, its list of fronts (alignments, shared between defenses) and, for each front, the possible tactics
    (coverage + blitz). Same logic as the offense: formation on one side, play on the other."""
    from FootballEngine import schemes as SCH
    from FootballEngine.playbook import BLITZES, COVERAGES, DEF_FRONTS
    users = {}
    for name, scheme in SCH.DEFENSE_SCHEMES.items():
        for f in SCH.defense_fronts(scheme):
            users.setdefault(f, []).append(name)
    out = []
    for name, scheme in SCH.DEFENSE_SCHEMES.items():
        fronts = []
        for f, w in sorted(SCH.defense_fronts(scheme).items(), key=lambda kv: -kv[1]):
            d = DEF_FRONTS[f]
            tac = SCH.front_tactics(name, f)
            fronts.append({"id": f, "name": d.name, "personnel": list(d.personnel), "weight": round(w, 2), "run": d.run, "rush": d.rush, "note": d.note,
                           "shared_with": [n for n in users[f] if n != name],
                           "coverages": [{"id": c, "name": COVERAGES[c].name, "weight": v} for c, v in tac["coverage"].items() if c in COVERAGES][:5],
                           "blitzes": [{"id": b, "name": BLITZES[b].name, "weight": v} for b, v in tac["blitz"].items() if b in BLITZES][:5]})
        out.append({"scheme": name, "signature": list(scheme.get("signature", ())), "blitz_rate": scheme.get("blitz", 1.0), "fronts": fronts})
    return {"schemes": out, "fronts": {f: {"name": d.name, "personnel": list(d.personnel), "run": d.run, "rush": d.rush, "note": d.note, "schemes": users.get(f, [])}
                                       for f, d in DEF_FRONTS.items()},
            "blitzes": {b: {"name": x.name, "extra_rushers": x.extra_rushers, "coverage_penalty": x.coverage_penalty, "pool": list(x.pool)} for b, x in BLITZES.items()}}


DEF_VS_OFFENSE = {"4-3": ("21", "under_center"), "3-4": ("21", "under_center"), "nickel": ("11", "shotgun"), "dime": ("10", "shotgun"), "3-3-5": ("11", "shotgun")}      # offensive look each package is drawn against


def defense_diagram(front="base", coverage="cover_3", blitz="none", personnel=None):
    """
    Defensive diagram in screen coordinates (same frame as `diagram`): offense in the backfield (context, grey), the defense lined up as the engine does it
    (FootballEngine/geometry.defense_alignment: front geometry + coverage), and each defender's assignment:
    rush (arrow to the QB), man (line to his receiver), zone (circle on his landmark). `personnel` defaults to the front's first allowed package.
    """
    from FootballEngine import playbook as PB
    from FootballEngine.playbook import DEF_PERSONNEL
    BLITZES, COVERAGES = {**PB.CUSTOM_BLITZES, **PB.BLITZES}, {**PB.CUSTOM_COVERAGES, **PB.COVERAGES}      # vos créations se dessinent comme les autres
    d = {**PB.CUSTOM_FRONTS, **PB.DEF_FRONTS}[front]
    code = personnel if personnel in DEF_PERSONNEL else next((p for p in d.personnel if p in DEF_PERSONNEL), "nickel")
    dp = DEF_PERSONNEL[code]
    off_code, snap = DEF_VS_OFFENSE[code]
    form = canonical_formation(snap, off_code)
    pers = OFF_PERSONNEL[off_code]
    off = SimpleNamespace(ol=_stub(5), qb=SimpleNamespace(), rbs=_stub(pers.rb), tes=_stub(pers.te), wrs=_stub(pers.wr))
    los, by = 0.0, G.MID
    off_slots = G.offense_alignment(off, form, los, by)
    dfn = SimpleNamespace(dl=_stub(dp.dl), lb=_stub(dp.lb), cb=_stub(dp.cb), s=_stub(dp.s), front=None if front == "base" else front)
    b = BLITZES[blitz]
    rushers = list(dfn.dl) + PB.blitzers(b, dfn, key=lambda p: 0)
    mine = PB.CUSTOM_PRESSURES.get(blitz)
    if mine:                                                                      # votre pression : exactement ceux que vous envoyez (« dl1 », « lb2 », « cb1 »...)
        sent = {r["who"] for r in mine["rushers"]}
        rushers = [p for g, ps in (("dl", dfn.dl), ("lb", dfn.lb), ("cb", dfn.cb), ("s", dfn.s)) for i, p in enumerate(ps, 1) if f"{g}{i}" in sent]
    slots, jobs = G.defense_alignment(dfn, coverage, rushers, off_slots, los, by)
    flip = lambda y: round(G.FIELD_W - y, 1)                                      # noqa: E731
    pos = lambda s: [flip(s.y), round(s.x - los, 1)]                              # noqa: E731
    players = [{"label": s.label, "group": s.group, "x": flip(s.y), "y": round(s.x - los, 1)} for s in off_slots if s.group in ("OL", "QB", "RB", "WR", "TE")]
    players += [{"label": s.label, "group": s.group, "x": flip(s.y), "y": round(s.x - los, 1)} for s in slots]
    receiver = {id(s.player): s for s in off_slots}
    qb = next((s for s in off_slots if s.group == "QB"), None)
    routes = []
    for s in slots:
        job = jobs.get(id(s.player))
        if job is None:
            continue
        start = pos(s)
        if job.kind == "rush":
            end = [flip(qb.y if qb else by) + (0.0 if abs(s.y - by) < 1.0 else (-1.5 if s.y > by else 1.5)), round((qb.x - los) if qb else -4.0, 1) + 1.0]
            routes.append({"label": s.label, "kind": "rush", "pts": [end], "settle": False, "start": start})
        elif job.kind == "man" and id(job.target) in receiver:
            t = receiver[id(job.target)]
            routes.append({"label": s.label, "kind": "man", "pts": [pos(t)], "settle": True, "start": start})
        elif job.kind in ("zone", "deep_free"):
            routes.append({"label": s.label, "kind": "zone", "deep": bool(job.deep), "pts": [[flip(job.y), round(job.x - los, 1)]], "settle": True, "start": start})
    return {"front": front, "front_name": d.name, "coverage": coverage, "coverage_name": COVERAGES[coverage].name, "blitz": blitz, "blitz_name": b.name,
            "personnel": code, "against": FORMATIONS[form]["set_label"], "players": players, "routes": routes}


def defense_calls(save, calls: str):
    """Schémas de plusieurs appels défensifs (play calling sheet). `calls` : liste JSON de [personnel, front, couverture, blitz] ; None pour un appel qui n'existe plus."""
    import json
    from FootballEngine import callsheet
    callsheet.def_register(save.get("team"))
    out = []
    for personnel, front, coverage, blitz in json.loads(calls or "[]")[:40]:
        try:
            d = defense_diagram(front or "base", coverage, blitz or "none", personnel)
            out.append({"players": d["players"], "routes": d["routes"], "front": d["front"]})
        except KeyError:
            out.append(None)
    return {"diagrams": out}


def defense_team_view(save):
    """Your defense's playbook: the DC's scheme, its fronts (with the coverages and blitzes it pairs with each) and the team's mastery of every front, coverage and blitz."""
    from FootballEngine import knowledge
    from FootballEngine import roster
    from FootballEngine.playbook import BLITZES, COVERAGES, DEF_FRONTS
    team = save.get("team")
    players = PL.defense_players()
    mine = players[players["team"] == team]
    book = PL.Book(PL.all_players())
    dc = (roster.coach_table().get(team) or {}).get("DC")
    scheme_name = dc.scheme if dc else ""
    base = PL.load_base_defense().get(team) or PL.ai_base_defense(team)
    playbook = PL.defense_playbook(dc)
    signature = set(SCH.defense_scheme(scheme_name).get("signature", ()))
    pids = list(mine["player_id"])

    def mastery(key):
        return round(sum(book.get(p, key) for p in pids) / max(1, len(pids)), 1)

    def item(key, name, extra=None):
        out = {"key": key, "name": name, "mastery": mastery(key), "base": key in base, "in_playbook": key in playbook}
        out.update(extra or {})
        return out

    scheme = SCH.defense_scheme(scheme_name)
    fronts = []
    for f, w in sorted(SCH.defense_fronts(scheme).items(), key=lambda kv: -kv[1]):
        if f not in DEF_FRONTS:
            continue
        d = DEF_FRONTS[f]
        tac = SCH.front_tactics(scheme_name, f)
        top_cov = next(iter(tac["coverage"]), "cover_3")
        fronts.append(item(f"front:{f}", d.name, {"id": f, "personnel": list(d.personnel), "weight": round(w, 2), "run": d.run, "rush": d.rush, "note": d.note,
                                                  "diagram": defense_diagram(f, top_cov if top_cov in COVERAGES else "cover_3"),
                                                  "coverages": [item(f"cov:{c}", COVERAGES[c].name, {"weight": v}) for c, v in tac["coverage"].items() if c in COVERAGES][:5],
                                                  "blitzes": [item(f"blitz:{b}", BLITZES[b].name, {"weight": v}) for b, v in tac["blitz"].items() if b in BLITZES][:5]}))
    return {"assignments": assignments_view(team, book, players, "DL", PL.def_keys_all()), "team": team, "scheme": scheme_name, "players": len(pids), "signature": [COVERAGES[c].name for c in signature if c in COVERAGES], "fronts": fronts,
            "coverages": [item(f"cov:{c}", COVERAGES[c].name, {"id": c, "signature": c in signature, "diagram": defense_diagram("base", c, personnel="nickel")}) for c in COVERAGES],
            "blitzes": [item(f"blitz:{b}", BLITZES[b].name, {"id": b, "extra_rushers": BLITZES[b].extra_rushers, "pool": list(BLITZES[b].pool),
                                                              "diagram": defense_diagram("base", "cover_1", b, personnel="nickel")}) for b in BLITZES if b != "none"],
            "positions": list(knowledge.DEFENSE_POSITIONS)}
