"""
Renderer texte : transforme les PlayEvent en phrases. Ne lit que les événements (aucun accès au moteur) : les renderers 2D / 3D
feront de même avec ce même flux.

    python -m FootballEngine.render_text Patriots Chiefs [graine]
"""
import sys

PLAY_NAMES = {"inside_veer_left": "inside veer (gauche)", "inside_veer_right": "inside veer (droite)", "midline_left": "midline option (gauche)", "midline_right": "midline option (droite)", "load_option_left": "load option (gauche)", "load_option_right": "load option (droite)", "rpo_glance_left": "RPO glance (gauche)", "rpo_glance_right": "RPO glance (droite)", "rpo_pop_left": "RPO pop pass (gauche)", "rpo_pop_right": "RPO pop pass (droite)", "glance": "glance", "pop_pass": "pop pass du TE", "dino": "dino (post-curl)", "twin_post": "double post", "sluggo": "sluggo", "rub_pick": "rub (pick)", "rb_delay": "delay du back", "te_whip": "whip du TE", "wham_left": "wham à gauche", "wham_right": "wham à droite", "gt_counter_left": "GT counter à gauche", "gt_counter_right": "GT counter à droite",
              "power_1b_left": "power un back à gauche", "power_1b_right": "power un back à droite", "counter_lead_left": "counter avec fullback à gauche",
              "counter_lead_right": "counter avec fullback à droite", "pa_power_cross": "power cross en play action", "pa_te_corner": "corner du TE en play action",
              "pa_sprint": "sprint out en play action", "duo_left": "duo à gauche", "duo_right": "duo à droite", "crack_toss_left": "crack toss à gauche", "crack_toss_right": "crack toss à droite",
              "pin_pull_left": "pin and pull à gauche", "pin_pull_right": "pin and pull à droite", "yankee": "Yankee", "deep_cross": "deep cross", "pa_wheel": "wheel en play action",
              "all_curls": "all curls", "pa_drive": "naked drive", "zone_slice_left": "zone slice à gauche", "zone_slice_right": "zone slice à droite", "lead_stretch_left": "stretch avec fullback à gauche",
              "lead_stretch_right": "stretch avec fullback à droite", "texas": "Texas", "pa_texas": "Texas en play action", "y_option": "Y-option", "hi_lo": "hi-lo",
              "sprint_out": "sprint out", "waggle": "waggle", "sail": "sail", "bang8": "Bang 8", "inside_left": "inside run à gauche", "inside_center": "inside run au centre", "inside_right": "inside run à droite",
              "outside_left": "outside run à gauche", "outside_right": "outside run à droite",
              "short": "passe courte", "intermediate": "passe intermédiaire", "deep": "passe longue", "slant": "slant", "mesh": "mesh",
              "curl": "curl", "dig": "dig", "post": "post", "verticals": "verticals", "draw": "draw", "counter_left": "counter à gauche",
              "counter_right": "counter à droite", "qb_sneak": "QB sneak", "screen": "écran", "hitch": "hitch", "out": "out", "flood": "flood",
              "corner": "corner", "pa_post": "play action post", "pa_boot": "play action boot",
              "speed_option_left": "speed option à gauche", "speed_option_right": "speed option à droite", "counter_read_left": "counter read à gauche",
              "counter_read_right": "counter read à droite", "power_read_left": "power read à gauche", "power_read_right": "power read à droite", "qb_draw": "QB draw",
              "rpo_bubble_left": "RPO inside zone + bubble (gauche)", "rpo_bubble_right": "RPO inside zone + bubble (droite)",
              "rpo_slant_left": "RPO inside zone + slant (gauche)", "rpo_slant_right": "RPO inside zone + slant (droite)",
              "rpo_stick_left": "RPO inside zone + stick (gauche)", "rpo_stick_right": "RPO inside zone + stick (droite)"}
FRONT_NAMES = {"base": "", "over": "over", "under": "under", "wide_9": "wide 9", "bear": "bear", "stack_46": "46", "tite": "tite", "okie": "okie",
               "odd_stack": "odd stack", "double_edge": "double edge", "quarter_fill": "quarters fill"}
COVERAGE_NAMES = {"cover_1": "Cover 1", "cover_2": "Cover 2", "cover_3": "Cover 3", "cover_4": "Cover 4", "man": "Man", "cover_6": "Cover 6", "two_man": "2-Man"}
FORMATION_NAMES = {"under_center": "singleback sous le centre", "shotgun": "singleback shotgun", "pistol": "singleback pistol", "i_form": "I-formation",
                   "weak_i": "weak I", "twins": "twins", "split_back": "pro set", "heavy": "heavy", "trips": "trips",
                   "bunch": "bunch", "off_balanced": "off balanced", "empty": "empty", "doubles": "doubles", "ace": "ace", "offset_i": "strong I",
                   "wing": "wing", "trey": "trey"}
BLITZ_NAMES = {"none": "", "lb": " + blitz LB", "db": " + blitz DB", "zone": " + zone blitz", "all_out": " + all-out blitz"}


def _name(ev, role):
    p = ev.players.get(role) if isinstance(ev.players, dict) else None
    return p["name"].replace("  ", " ") if p else "?"


def format_clock(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def spot(yard_line: int, offense: str) -> str:
    return f"{offense[:3].upper()} {yard_line}" if yard_line <= 50 else f"adv. {100 - yard_line}"


def headline(ev) -> str:
    s = ev.situation
    downs = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th"}
    where = f"{s.offense} · {downs.get(s.down, s.down)} & {'Goal' if s.yard_line + s.distance >= 100 else s.distance} · {spot(s.yard_line, s.offense)}"
    return f"Q{s.quarter} {format_clock(s.clock)} · {where}"


def describe(ev) -> str:
    """Une phrase décrivant l'action."""
    t, y = ev.type, ev.yards
    if t == "kickoff" and "onside" in ev.flags:
        who = f" par {_name(ev, 'recoverer')}" if (ev.players or {}).get("recoverer") else ""
        kind = "Onside kick surprise" if "surprise" in ev.flags else "Onside kick"
        return f"{kind} : RÉCUPÉRÉ{who}, l'équipe qui a botté garde le ballon !" if ev.result == "onside_recovered" \
            else f"{kind} : le ballon revient à l'équipe qui reçoit" + (f" ({_name(ev, 'recoverer')})." if who else ".")
    if t == "kickoff":
        if ev.result == "touchback":
            return "Coup d'envoi : touchback, la balle est sortie à la 30."
        who = f" par {_name(ev, 'returner')}" if ev.players.get("returner") else ""
        if ev.touchdown:
            return f"Coup d'envoi retourné{who} jusqu'en en-but : TOUCHDOWN (+6) !"
        return f"Coup d'envoi retourné{who} jusqu'à la {y}" + (f", plaqué par {_name(ev, 'tackler')}." if ev.players.get("tackler") else ".")
    if t == "extra_point":
        return "Point supplémentaire réussi (+1)." if ev.result == "good" else "Point supplémentaire manqué."
    if t == "two_point":
        return "Transformation à deux points réussie (+2)." if ev.result == "good" else "Transformation à deux points manquée."
    if t == "punt":
        base = f"Dégagement de {_name(ev, 'punter')} ({y} yards)"
        if ev.result == "touchback":
            return base + ", touchback."
        if ev.result == "fair_catch":
            return base + f", arrêt de volée de {_name(ev, 'returner')}."
        if ev.result == "return":
            ry = next((int(f.split("_")[1]) for f in ev.flags if f.startswith("return_")), 0)
            if ev.touchdown:
                return base + f", retourné par {_name(ev, 'returner')} jusqu'en en-but : TOUCHDOWN (+6) !"
            return base + f", retour de {ry} yards par {_name(ev, 'returner')}" + (f", plaqué par {_name(ev, 'tackler')}." if ev.players.get("tackler") else ".")
        return base + "."
    if t == "field_goal":
        return f"Field goal de {y} yards par {_name(ev, 'kicker')} : {'RÉUSSI (+3)' if ev.result == 'good' else 'manqué'}."
    if t == "injury":
        return f"Blessure : {_name(ev, 'player')} ({ev.result}) quitte le match."
    if t == "timeout":
        left = next((f.split("_")[1] for f in ev.flags if f.startswith("left_")), "?")
        return f"Temps mort de {ev.result} (il en reste {left})."
    if t == "kneel":
        return "Le QB met genou à terre pour user le temps."
    if t == "penalty":
        return f"Pénalité contre l'{'attaque' if ev.result == 'offense_penalty' else 'défense'} ({abs(y)} yards)" + (", 1er essai automatique." if ev.first_down else ".")
    play = PLAY_NAMES.get(ev.offense_call.get("play"), ev.offense_call.get("play"))
    pers = ev.offense_call.get("personnel")
    d = ev.defense_call
    tag = f" [{ev.offense_call['tag']}]" if ev.offense_call.get("tag") else ""
    dtags = [x for x in (d.get("tags") or []) if x]
    form = FORMATION_NAMES.get(ev.offense_call.get("formation"), "")
    setup = f"({pers}{tag}{' ' + form if form else ''} vs {d.get('personnel')} {FRONT_NAMES.get(d.get('front'), '') + ' ' if FRONT_NAMES.get(d.get('front')) else ''}{COVERAGE_NAMES.get(d.get('coverage'), d.get('coverage'))}{' press' if d.get('press') else ''}{BLITZ_NAMES.get(d.get('blitz'), '')}" \
            + (f", tags défense {'/'.join(dtags)}" if dtags else "") + ")"
    flags = ev.flags
    extra = []
    if "pressure" in flags and t != "sack":
        extra.append("sous pression")
    if "qb_misread" in flags:
        extra.append("couverture mal lue")
    if "explosive" in flags:
        extra.append("jeu explosif")
    if "dpi" in flags:
        extra.append("faute sur le receveur")
    if "rpo_throw" in flags or "rpo_give" in flags:
        extra.append(("le QB lance la passe rapide" if "rpo_throw" in flags else "le QB donne le ballon") + (", mauvaise lecture" if "bad_read" in flags else ", bonne lecture"))
    if "option_keep" in flags or "option_give" in flags:
        extra.append(("le QB garde" if "option_keep" in flags else "le QB donne") + (", mauvaise lecture" if "bad_read" in flags else ", bonne lecture"))
    tail = f" ({', '.join(extra)})" if extra else ""
    if t == "run":
        who = _name(ev, "carrier") if ev.result != "scramble" else _name(ev, "qb")
        verb = "s'échappe" if ev.result == "scramble" else "court"
        if ev.turnover and ev.result == "fumble":
            text = f"{who} fumble après {y} yards : balle perdue !"
        elif ev.touchdown:
            text = f"{who} {verb} {y} yards : TOUCHDOWN !"
        else:
            text = f"{who} {verb} pour {y} yard(s)" + (", 1er essai." if ev.first_down else ".")
        return f"{play} {setup} : {text}{tail}"
    if t == "sack":
        text = f"{_name(ev, 'qb')} sacké par {_name(ev, 'defender')} ({y} yards)." + (" Fumble perdu !" if ev.turnover else "")
        return f"{setup} : {text}{tail}"
    if t == "pass":
        qb, target = _name(ev, "qb"), _name(ev, "target")
        r = ev.result
        if r == "complete":
            text = f"{qb} → {target} : {y} yards" + (", TOUCHDOWN !" if ev.touchdown else ", 1er essai." if ev.first_down else ".")
        elif r == "interception":
            text = f"{qb} intercepté par {_name(ev, 'defender')} !" + (" Retourné pour un TOUCHDOWN !" if ev.touchdown else "")
        elif r == "throwaway":
            text = f"{qb} jette le ballon hors terrain."
        elif r == "dpi":
            text = f"passe vers {target} incomplète mais faute de la défense : {y} yards et 1er essai."
        else:
            text = f"{qb} vers {target} : incomplète."
        return f"{play} {setup} : {text}{tail}"
    return f"{t} {ev.result}"


def transcript(result, details=False) -> str:
    lines = [f"{result.home} - {result.away}"]
    for ev in result.events:
        if ev.type in ("extra_point", "two_point", "kickoff", "timeout", "injury"):
            lines.append(f"      {describe(ev)}" + (f"  Score : {ev.score_after}" if ev.points else ""))
            continue
        lines.append(f"{headline(ev)}\n      {describe(ev)}")
        if ev.points or ev.type in ("extra_point", "two_point"):
            lines.append(f"      Score : {ev.score_after}")
        if details and ev.reads:
            lines.append("      lectures : " + " → ".join(f"{r['name'].split()[-1]} ({r['open']:+.0f})" for r in ev.reads))
    lines.append(f"FINAL : {result.score}" + (" (prolongations)" if result.overtime else ""))
    return "\n".join(lines)


if __name__ == "__main__":
    from FootballEngine import roster
    from FootballEngine.game import simulate_game
    a = sys.argv[1:]
    res = simulate_game(roster.load_team(a[0] if a else "Patriots"), roster.load_team(a[1] if len(a) > 1 else "Chiefs"), seed=int(a[2]) if len(a) > 2 else 1)
    sys.stdout.reconfigure(encoding="utf-8")
    print(transcript(res, details=True))
