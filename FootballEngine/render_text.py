"""
Renderer texte : transforme les PlayEvent en phrases. Ne lit que les événements (aucun accès au moteur) : les renderers 2D / 3D
feront de même avec ce même flux.

    python -m FootballEngine.render_text Patriots Chiefs [graine]
"""
import sys

PLAY_NAMES = {"inside_veer_left": "inside veer left", "inside_veer_right": "inside veer right", "midline_left": "midline option left", "midline_right": "midline option right", "load_option_left": "load option left", "load_option_right": "load option right", "rpo_glance_left": "RPO glance left", "rpo_glance_right": "RPO glance right", "rpo_pop_left": "RPO pop pass left", "rpo_pop_right": "RPO pop pass right", "glance": "glance", "pop_pass": "TE pop pass", "dino": "dino (post-curl)", "twin_post": "double post", "sluggo": "sluggo", "rns_go": "Run n Shoot go", "rns_streak": "Run n Shoot streak", "rns_switch": "switch read", "rns_choice": "Run n Shoot choice", "rns_slide": "slide", "rub_pick": "rub (pick)", "rb_delay": "back delay", "te_whip": "TE whip", "wham_left": "wham left", "wham_right": "wham right", "gt_counter_left": "GT counter left", "gt_counter_right": "GT counter right",
              "power_1b_left": "one-back power left", "power_1b_right": "one-back power right", "counter_lead_left": "fullback counter left",
              "counter_lead_right": "fullback counter right", "pa_power_cross": "play-action power cross", "pa_te_corner": "play-action TE corner",
              "pa_sprint": "play-action sprint out", "duo_left": "duo left", "duo_right": "duo right", "crack_toss_left": "crack toss left", "crack_toss_right": "crack toss right",
              "pin_pull_left": "pin and pull left", "pin_pull_right": "pin and pull right", "yankee": "Yankee", "deep_cross": "deep cross", "pa_wheel": "play-action wheel",
              "all_curls": "all curls", "pa_drive": "naked drive", "zone_slice_left": "zone slice left", "zone_slice_right": "zone slice right", "lead_stretch_left": "fullback stretch left",
              "lead_stretch_right": "fullback stretch right", "texas": "Texas", "pa_texas": "play-action Texas", "y_option": "Y-option", "hi_lo": "hi-lo",
              "sprint_out": "sprint out", "waggle": "waggle", "sail": "sail", "bang8": "Bang 8", "inside_left": "inside zone left", "inside_center": "inside zone in the center", "inside_right": "inside zone right",
              "outside_left": "outside run left", "outside_right": "outside run right",
              "short": "short pass", "intermediate": "intermediate pass", "deep": "deep pass", "slant": "slant", "mesh": "mesh",
              "curl": "curl", "dig": "dig", "post": "post", "verticals": "verticals", "draw": "draw", "counter_left": "counter left",
              "counter_right": "counter right", "qb_sneak": "QB sneak", "screen": "screen", "hitch": "hitch", "out": "out", "flood": "flood",
              "corner": "corner", "pa_post": "play action post", "pa_boot": "play action boot",
              "speed_option_left": "speed option left", "speed_option_right": "speed option right", "counter_read_left": "counter read left",
              "counter_read_right": "counter read right", "power_read_left": "power read left", "power_read_right": "power read right", "qb_draw": "QB draw",
              "rpo_bubble_left": "RPO inside zone + bubble (left)", "rpo_bubble_right": "RPO inside zone + bubble (right)",
              "rpo_slant_left": "RPO inside zone + slant (left)", "rpo_slant_right": "RPO inside zone + slant (right)",
              "rpo_stick_left": "RPO inside zone + stick (left)", "rpo_stick_right": "RPO inside zone + stick (right)"}
FRONT_NAMES = {"base": "", "over": "over", "under": "under", "wide_9": "wide 9", "bear": "bear", "stack_46": "46", "tite": "tite", "okie": "okie",
               "odd_stack": "odd stack", "double_edge": "double edge", "quarter_fill": "quarters fill",
               "goal_line": "goal line", "stack_33": "3-3 stack", "mug": "mug", "amoeba": "amoeba", "eagle": "eagle"}
COVERAGE_NAMES = {"cover_1": "Cover 1", "cover_2": "Cover 2", "cover_3": "Cover 3", "cover_4": "Cover 4", "man": "Man", "cover_6": "Cover 6", "two_man": "2-Man"}
FORMATION_NAMES = {"under_center": "singleback under center", "shotgun": "singleback shotgun", "pistol": "singleback pistol", "i_form": "I-formation",
                   "weak_i": "weak I", "twins": "twins", "split_back": "pro set", "heavy": "heavy", "six_ol": "six OL", "tackle_over": "tackle over", "trips": "trips",
                   "bunch": "bunch", "off_balanced": "off balanced", "empty": "empty", "doubles": "doubles", "ace": "ace", "offset_i": "strong I",
                   "wing": "wing", "trey": "trey"}
BLITZ_NAMES = {"none": "", "lb": " + blitz LB", "db": " + blitz DB", "zone": " + zone blitz", "all_out": " + all-out blitz", "dog": " + linebacker dog", "double_a": " + double A-gap blitz",
               "corner": " + corner blitz", "safety": " + safety blitz", "cross": " + cross blitz", "green_dog": " + green dog"}


def play_name(pid) -> str:
    """Nom lisible d'un jeu : le libellé court d'ici, sinon celui du playbook sans sa parenthèse (jamais l'identifiant)."""
    from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS
    if not pid or pid in PLAY_NAMES:
        return PLAY_NAMES.get(pid) or ""
    p = RUN_PLAYS.get(pid) or PASS_CONCEPTS.get(pid)
    return p.name.split(" (")[0] if p else str(pid).replace("_", " ")


def _ran(ev):
    """Jeu tel qu'il s'est joué sur le terrain : une course se nomme par rapport au côté fort (le TE) ; côté fort à droite, elle part de l'autre côté (game._exec_id)."""
    call = ev.offense_call
    pid = call.get("play")
    if ev.type != "run" or call.get("strength") != "right" or call.get("custom") or not str(pid).endswith(("_left", "_right")):
        return pid
    return pid[:-5] + "_right" if pid.endswith("_left") else pid[:-6] + "_left"


def _label(table, key) -> str:
    """Libellé d'un front ou d'une couverture ; une création du joueur porte son nom."""
    if str(key or "").startswith("custom:"):
        return key.split(":")[1]
    return table.get(key, str(key or "").replace("_", " "))


def _name(ev, role):
    p = ev.players.get(role) if isinstance(ev.players, dict) else None
    return p["name"].replace("  ", " ") if p else "?"


def format_clock(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def spot(yard_line: int, offense: str, defense: str = "") -> str:
    return f"{offense[:3].upper()} {yard_line}" if yard_line <= 50 else f"{(defense[:3].upper() or 'OPP')} {100 - yard_line}"


def _recovery(ev) -> str:
    """Suite d'un ballon perdu : qui l'a ramassé et le retour (actions d'avant cette règle : ballon perdu, sans plus)."""
    who = (ev.players or {}).get("recoverer")
    if not who:
        return ": ball lost!"
    back = ((ev.matchups or {}).get("fumble") or {}).get("return", 0)
    return f", recovered by {_name(ev, 'recoverer')}" + (" and returned for a TOUCHDOWN!" if ev.touchdown else f" and returned {back} yards!" if back >= 2 else "!")


def _kept(ev) -> str:
    """Ballon lâché puis repris par un coéquipier."""
    return f" The ball came out, {_name(ev, 'recoverer')} fell on it." if {"fumble_kept", "return_fumble_kept"} & set(ev.flags or ()) else ""


def headline(ev) -> str:
    s = ev.situation
    downs = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th"}
    where = f"{s.offense} · {downs.get(s.down, s.down)} & {'Goal' if s.yard_line + s.distance >= 100 else s.distance} · {spot(s.yard_line, s.offense, getattr(s, 'defense', ''))}"
    return f"Q{s.quarter} {format_clock(s.clock)} · {where}"


def _show_text(ev) -> str:
    """Blitz montré avant le snap : vrai ou bluff, et la réponse de l'attaque."""
    if not ev.defense_call.get("show"):
        return ""
    real = "blitz shown" if ev.defense_call.get("blitz", "none") != "none" else "blitz shown, then dropped"
    return f" ({real}{', offense adjusted' if ev.offense_call.get('show_adjust') else ''})"


def _by(ev, key) -> str:
    """« by NOM », ou rien quand le joueur manque (équipe sans kicker dans l'effectif)."""
    n = _name(ev, key)
    return f" by {n}" if n and n != "?" else ""


from FootballEngine.fouls2d import NAMES as FOUL_NAMES
from FootballEngine.punt_calls import LABELS as PUNT_NAMES  # noqa: E402
from FootballEngine.kickoff_calls import LABELS as KICK_NAMES  # noqa: E402


def setup_text(ev) -> str:
    """Détail tactique d'une action de jeu : personnel, formation, front, couverture, blitz, tags (vide pour les équipes spéciales)."""
    if ev.type == "punt":
        mine, theirs = (next((f[len(k):] for f in ev.flags if f.startswith(k)), "balanced") for k in ("punt_", "pr_"))
        return "" if mine == theirs == "balanced" else f"{PUNT_NAMES[mine]} vs {PUNT_NAMES[theirs].lower()}"
    if ev.type == "kickoff":
        return next((KICK_NAMES[f[5:]] for f in ev.flags or () if f.startswith("kick_")), "")
    if ev.type not in ("run", "pass", "sack"):
        return ""
    d = ev.defense_call
    pers = ev.offense_call.get("personnel")
    tag = f" [{ev.offense_call['tag'].replace('_', ' ')}]" if ev.offense_call.get("tag") else ""
    if ev.offense_call.get("concept"):                                    # concept créé par le joueur
        tag += f" \"{ev.offense_call['concept'].split(':')[1]}\""
    dtags = [x for x in (d.get("tags") or []) if x]
    form = FORMATION_NAMES.get(ev.offense_call.get("formation"), "")
    front = _label(FRONT_NAMES, d.get("front"))
    blitz = d.get("blitz") or "none"
    was = ev.offense_call.get("audible")                                    # jeu changé à la ligne : dire lequel a remplacé lequel
    changed = f"AUDIBLE: {play_name(was)} → {play_name(ev.offense_call.get('play'))}. " if was else ""
    return (changed + f"{pers}{tag}{' ' + form if form else ''} vs {d.get('personnel')} {front + ' ' if front else ''}"
            f"{_label(COVERAGE_NAMES, d.get('coverage'))}{' press' if d.get('press') else ''}{BLITZ_NAMES.get(blitz) if blitz in BLITZ_NAMES else ' + ' + _label({}, blitz)}{_show_text(ev)}"
            + (f", defense expecting {'/'.join(dtags)}" if dtags else ""))


UNIT_NOTES = {"unit0": "{} put their starters back in.", "unit1": "{} send in the second team.", "unit2": "{} send in the third team."}


def describe(ev, details: bool = False) -> str:
    """Une phrase décrivant l'action (en anglais, comme l'interface), avec les changements de garde. details : ajoute le détail tactique entre parenthèses."""
    notes = [UNIT_NOTES[f[:5]].format("The " + f[6:]) for f in ev.flags or () if f[:5] in UNIT_NOTES and f[5:6] == "_"]
    declined = (ev.offense_call or {}).get("declined")
    if declined:
        notes.append(f"{FOUL_NAMES[declined]} on the offense, declined.")
    return " ".join([_describe(ev, details)] + notes)


def _describe(ev, details: bool = False) -> str:
    t, y = ev.type, ev.yards
    if t == "kickoff" and "onside" in ev.flags:
        who = f" by {_name(ev, 'recoverer')}" if (ev.players or {}).get("recoverer") else ""
        kind = "Onside kick surprise" if "surprise" in ev.flags else "Onside kick"
        return f"{kind}: RECOVERED{who}, the kicking team keeps the ball!" if ev.result == "onside_recovered" \
            else f"{kind}: recovered by the receiving team" + (f" ({_name(ev, 'recoverer')})." if who else ".")
    if t == "kickoff":
        if ev.result == "touchback":
            return f"Kickoff: touchback, ball at the {y}."
        who = f" by {_name(ev, 'returner')}" if ev.players.get("returner") else ""
        if "return_fumble" in ev.flags:
            return f"Kickoff returned{who} to the {y}, FUMBLE{_recovery(ev)}"
        if ev.touchdown:
            return f"Kickoff returned{who} all the way: TOUCHDOWN (+6)!"
        return f"Kickoff returned{who} to the {y}" + (f", tackled by {_name(ev, 'tackler')}." if ev.players.get("tackler") else ".") + _kept(ev)
    if t == "extra_point":
        if ev.result == "blocked":
            by = f"Extra point BLOCKED{_by(ev, 'blocker')}"
            return by + (f", {_name(ev, 'recoverer')} runs it all the way back (+2 for the defense)!" if "defense_two" in ev.flags else ".")
        return "Successful extra point (+1)." if ev.result == "good" else "Missed extra point."
    if t == "two_point":
        return "Successful two-point conversion (+2)." if ev.result == "good" else "Failed two-point conversion."
    if t == "punt":
        if ev.result == "blocked":
            back = ((ev.matchups or {}).get("block") or {}).get("return", 0)
            more = " Safety (+2)!" if "safety" in ev.flags else f" {_name(ev, 'recoverer')} takes it in for a TOUCHDOWN (+6)!" if ev.touchdown else \
                f" Picked up by {_name(ev, 'recoverer')} and returned {back} yards." if back >= 2 else ""
            return f"Punt by {_name(ev, 'punter')}: BLOCKED{_by(ev, 'blocker')}!{more}"
        base = f"{_name(ev, 'punter') if ev.players.get('punter') else 'The emergency punter'} punts {y} yards"
        at = next((int(f[5:]) for f in ev.flags if f.startswith("spot_")), None)
        let = f"{_name(ev, 'returner')} lets it go" if "let_go" in ev.flags and ev.players.get("returner") else ""
        if ev.result == "touchback":
            return base + (f", {let}, touchback." if let else ", touchback.")
        if ev.result == "downed":
            return base + (f", {let}" if let else "") + f", downed at the {at}."
        if ev.result == "out_of_bounds":
            return base + f", out of bounds at the {at}."
        if ev.result == "fair_catch":
            return base + (f", fair catch by {_name(ev, 'returner')}" if ev.players.get("returner") else ", fair catch") + (f" at the {at}." if at is not None and at <= 20 else ".")
        if ev.result == "return" and not ev.players.get("returner"):          # tombé près de l'en-but : retour non détaillé
            return base + "."
        if ev.result == "return":
            ry = next((int(f.split("_")[1]) for f in ev.flags if f.startswith("return_") and f[7:].isdigit()), 0)
            if "return_fumble" in ev.flags:
                return base + f", {ry}-yard return by {_name(ev, 'returner')}, FUMBLE{_recovery(ev)}"
            if ev.touchdown:
                return base + f", returned by {_name(ev, 'returner')} all the way: TOUCHDOWN (+6)!"
            return base + f", {ry}-yard return by {_name(ev, 'returner')}" + (f", tackled by {_name(ev, 'tackler')}." if ev.players.get("tackler") else ".") + _kept(ev)
        return base + "."
    if t == "field_goal" and ev.result == "blocked":
        back = ((ev.matchups or {}).get("block") or {}).get("return", 0)
        more = f" {_name(ev, 'recoverer')} takes it all the way for a TOUCHDOWN (+6)!" if ev.touchdown else f" {_name(ev, 'recoverer')} returns it {back} yard{'s' if back > 1 else ''}." if back else ""
        return f"{y}-yard field goal{_by(ev, 'kicker')} BLOCKED{_by(ev, 'blocker')}!{more}"
    if t == "field_goal":
        return f"{y}-yard field goal{_by(ev, 'kicker')}: {'GOOD (+3)' if ev.result == 'good' else 'no good'}."
    if t == "injury":
        return f"Injury: {_name(ev, 'player')} ({ev.result}) leaves the game."
    if t == "timeout":
        left = next((f.split("_")[1] for f in ev.flags if f.startswith("left_")), "?")
        return f"Timeout {ev.result} ({left} left)."
    if t == "kneel":
        return "The QB kneels to burn time."
    if t == "spike":
        return "The QB spikes the ball to stop the clock."
    if t == "penalty" and "delay_of_game" in ev.flags:
        return f"Delay of game: the play clock ran out ({abs(y)} yards)."
    if t == "penalty":
        from FootballEngine import fouls2d
        named = fouls2d.text(ev)
        if named:
            return named
        return f"Penalty on the {'offense' if ev.result == 'offense_penalty' else 'defense'} ({abs(y)} yards)" + (", automatic 1st down." if ev.first_down else ".")
    play = play_name(_ran(ev))
    play = (play[:1].upper() + play[1:]) if play else ""
    setup = f" ({setup_text(ev)})" if details else ""
    flags = ev.flags
    extra = []
    if "pressure" in flags and t != "sack":
        extra.append("under pressure")
    if "qb_misread" in flags:
        extra.append("misread coverage")
    if "explosive" in flags:
        extra.append("explosive play")
    if "dpi" in flags:
        extra.append("penalty on receiver")
    if "rpo_throw" in flags or "rpo_give" in flags:
        extra.append(("QB pulls and throws" if "rpo_throw" in flags else "QB hands off") + (", wrong read" if "bad_read" in flags else ", right read"))
    if "option_keep" in flags or "option_give" in flags:
        if "edge_crash" in flags or "edge_contain" in flags:                 # ce qu'a fait le défenseur lu : c'est lui qui décide du jeu
            extra.append("the read defender crashes" if "edge_crash" in flags else "the read defender stays home")
        extra.append(("QB keeps" if "option_keep" in flags else "QB gives") + (", wrong read" if "bad_read" in flags else ", right read"))
    if "trap_read" in flags:
        extra.append("the tackle smelled the trap")
    if "kick_read" in flags:
        extra.append("the end read the pulling guard")
    tail = f" ({', '.join(extra)})" if extra else ""
    if t == "run":
        scramble = ev.result == "scramble" or "scramble" in flags and not ev.players.get("carrier")
        who = _name(ev, "qb" if scramble else "carrier")
        verb = "scrambles" if scramble else "runs"
        yards = f"{y} yard{'s' if abs(y) != 1 else ''}"
        if ev.turnover and ev.result == "fumble":
            text = f"{who} fumbles after {yards}{_recovery(ev)}"
        elif ev.touchdown:
            text = f"{who} {verb} {yards}: TOUCHDOWN!"
        elif ev.result == "safety":
            text = f"{who} is tackled in his own end zone: SAFETY (+2)!"
        elif y < 0:
            text = f"{who} is stopped for a loss of {-y}" + (", 1st down." if ev.first_down else ".")
        else:
            text = f"{who} {verb} for {yards}" + (", 1st down." if ev.first_down else ".")
        return f"{play}{setup}: {text}{_kept(ev)}{tail}"
    if t == "sack":
        text = f"{_name(ev, 'qb')} sacked by {_name(ev, 'defender')} ({y} yards)." + (f" Fumble{_recovery(ev)}" if ev.turnover else " In the end zone: SAFETY (+2)!" if ev.result == "safety" else "")
        return f"Sack{setup}: {text}{_kept(ev)}{tail}"
    if t == "pass":
        qb, target = _name(ev, "qb"), _name(ev, "target")
        r = ev.result
        if r == "safety":
            text = f"{qb} to {target}, tackled in his own end zone: SAFETY (+2)!"
        elif r == "complete":
            text = f"{qb} to {target} for {y} yard{'s' if abs(y) != 1 else ''}" + (": TOUCHDOWN!" if ev.touchdown else ", 1st down." if ev.first_down else ".")
        elif r == "fumble":
            text = f"{qb} to {target} for {y} yard{'s' if abs(y) != 1 else ''}, FUMBLE{_recovery(ev)}"
        elif r == "interception":
            text = f"{qb} intercepted by {_name(ev, 'defender')}!" + (" Returned for a TOUCHDOWN!" if ev.touchdown else f" Returned {y} yards." if y >= 2 else "")
        elif r == "throwaway":
            text = f"{qb} throws the ball out of bounds."
        elif r == "dpi":
            text = f"pass interference on the throw to {target}: {y} yards and a 1st down."
        else:
            text = f"{qb} to {target}: incomplete."
        return f"{play}{setup}: {text}{_kept(ev)}{tail}"
    return f"{t} {ev.result}"


def transcript(result, details=False) -> str:
    lines = [f"{result.home} - {result.away}"]
    for ev in result.events:
        if ev.type in ("extra_point", "two_point", "kickoff", "timeout", "injury"):
            lines.append(f"      {describe(ev)}" + (f"  Score: {ev.score_after}" if ev.points else ""))
            continue
        lines.append(f"{headline(ev)}\n      {describe(ev, details=True)}")
        if ev.points or ev.type in ("extra_point", "two_point"):
            lines.append(f"      Score: {ev.score_after}")
        if details and ev.reads:
            lines.append("      reads: " + " → ".join(f"{r['name'].split()[-1]} ({r['open']:+.0f})" for r in ev.reads))
    lines.append(f"FINAL: {result.score}" + (" (overtime)" if result.overtime else ""))
    return "\n".join(lines)


if __name__ == "__main__":
    from FootballEngine import roster
    from FootballEngine.game import simulate_game
    a = sys.argv[1:]
    res = simulate_game(roster.load_team(a[0] if a else "Patriots"), roster.load_team(a[1] if len(a) > 1 else "Chiefs"), seed=int(a[2]) if len(a) > 2 else 1)
    sys.stdout.reconfigure(encoding="utf-8")
    print(transcript(res, details=True))
