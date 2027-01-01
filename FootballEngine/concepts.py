"""
Architecture du playbook : deux axes indépendants.

- les FORMATIONS (playbook.FORMATIONS) : comment l'attaque s'aligne ;
- les CONCEPTS : l'idée tactique d'un jeu (mesh, smash, zone intérieure, option...). Chaque jeu (course ou passe) appartient à UN concept ;
  un concept regroupe des variantes (mesh -> mesh, mesh_wheel, mesh_dig ; option -> read option, speed option...).

À chaque jeu s'ajoutent les défenses qu'il bat (`beats`), calculées à partir des données du moteur (fit contre les couvertures, les packages et le blitz) :
rien n'est dupliqué, si le moteur change les listes suivent. Le « grand type » (course, option / RPO, écran, passe courte / intermédiaire / longue, play action,
trick play) classe les jeux dans le playbook.
"""
from dataclasses import dataclass
from typing import Dict, List, Tuple

from FootballEngine.playbook import COVERAGES, PASS_CONCEPTS, RUN_PLAYS


@dataclass(frozen=True)
class Concept:
    id: str
    label: str
    note: str
    plays: Tuple[str, ...]


def _c(cid, label, note, *plays):
    return Concept(cid, label, note, tuple(plays))


_LR = lambda base: (base + "_left", base + "_right")  # noqa: E731

CONCEPTS: Dict[str, Concept] = {c.id: c for c in (
    # passes
    _c("mesh", "Mesh", "Two shallow crosses that brush past each other: a human screen against man coverage.", "mesh", "mesh_wheel", "mesh_dig"),
    _c("smash", "Smash", "Short hitch + corner: puts the cornerback in a choice, beats Cover 2.", "smash", "double_smash", "corner"),
    _c("stick", "Stick", "The TE or slot stops at 5 yards, quick read of the flat: beats zone.", "stick", "stick_nod", *_LR("rpo_stick"), "pop_pass", *_LR("rpo_pop")),
    _c("slant", "Slant", "Quick entry behind the linebackers: beats man and Cover 1.", "slant", "choice", *_LR("rpo_slant"), "glance", *_LR("rpo_glance")),
    _c("hitch_curl", "Hitch / Curl", "The stop in front of the zone: the receiver sits between the defenders.", "hitch", "curl", "all_curls"),
    _c("out_routes", "Routes to the sideline", "Out, comeback, fade stop, sail: the ball goes toward the sideline (two-minute drill).", "out", "deep_out", "comeback", "fade_stop", "sail"),
    _c("texas", "Texas (back angle)", "The back leaves the backfield then cuts behind the linebackers while the receivers occupy them: West Coast staple against man.", "texas", "pa_texas"),
    _c("hi_lo", "Hi-Lo", "A low route and a high route on the same defender: he can't cover both (Walsh's \"linchpin\").", "hi_lo"),
    _c("option_routes", "Option routes", "The receiver reads the defender and picks his route: he and the QB must see the same thing.", "y_option", "te_whip"),
    _c("run_shoot", "Run n Shoot", "Every receiver reads the coverage on the run and picks his route: few concepts, but the QB and four receivers must see the same thing.",
       "rns_go", "rns_streak", "rns_switch", "rns_choice", "rns_slide"),
    _c("rub", "Rub / pick", "Two receivers cross near the line: the man-coverage defender runs into the screen and the receiver is free.", "rub_pick"),
    _c("rollout", "Sprint out / Bootleg", "The QB leaves the pocket: the protection turns and the route flow overloads one side (waggle, TE wheel, naked drive).", "sprint_out", "waggle", "pa_wheel", "pa_drive", "pa_sprint"),
    _c("yankee", "Yankee / Deep cross", "A deep cross with a post over the top: Shanahan's trademark, it punishes safeties who bite on the run.", "yankee", "deep_cross"),
    _c("spacing", "Spacing / Flood", "Three receivers at different depths on the same side: overloads the zone.", "spacing", "snag", "flood"),
    _c("crossers", "Crossers", "Cross-field routes: Drive, Shallow, Y-cross, Mills.", "drive", "shallow", "y_cross", "mills"),
    _c("dig", "Dig / Levels", "Intermediate reads at multiple levels behind the linebackers.", "dig", "levels", "dagger"),
    _c("verticals", "Verticals", "Four deep routes: beats Cover 2 and breaks the two-safety coverage.", "verticals", "switch", "fade", "wheel"),
    _c("post", "Post / Double moves", "Post and double move: takes advantage of the safeties creeping up.", "post", "double_move", "bang8", "dino", "twin_post", "sluggo"),
    _c("backs", "RB routes", "Swing and angle: the back escapes to the flat.", "swing", "angle", "rb_delay"),
    _c("screens", "Screens", "The ball starts behind the line, the OL open the lane: a blitz answer.",
       "screen", "bubble_screen", "tunnel_screen", "slip_screen", "middle_screen", *_LR("rpo_bubble")),
    _c("play_action", "Play action", "Play-action fake then pass: takes advantage of a running game that works.", "pa_post", "pa_boot", "pa_leak", "pa_cross", "pa_dig", "pa_shot", "pa_power_cross", "pa_te_corner"),
    _c("trick_pass", "Trick plays (pass)", "Trick pass: fireworks that cost dearly if the defense senses it.", "flea_flicker"),
    _c("basic_pass", "Basic passes", "Generic depth call: the engine chooses the routes.", "short", "intermediate", "deep"),
    # courses
    _c("inside_zone", "Inside zone", "Handoff up the middle, the OL take their men: the base of any playbook.",
       "inside_left", "inside_center", "inside_right", "dive", "iso_left", "iso_right", "qb_sneak", *_LR("zone_slice")),
    _c("outside_zone", "Outside run / Stretch", "The RB runs toward the sideline, the OL stretch the defense.", "outside_left", "outside_right", "stretch_left", "stretch_right", *_LR("lead_stretch")),
    _c("power", "Power / Gap", "A guard pulls and opens a lane: power run against four-man fronts.", *_LR("power"), *_LR("trap"), *_LR("buck"), *_LR("duo"), *_LR("pin_pull"), *_LR("wham"), *_LR("power_1b")),
    _c("counter", "Counter", "Fake start one way, handoff the other with a pulling block: works after several runs to the other side, once the defense has flowed with them.", *_LR("counter"), *_LR("gt_counter"), *_LR("counter_lead")),
    _c("draw", "Draw", "Fake pass then handoff: beats light defenses and blitzes.", "draw"),
    _c("sweep", "Toss / Jet / Reverse", "The ball goes to the edge at high speed: beats light fronts.", *_LR("toss"), *_LR("crack_toss"), *_LR("jet_sweep"), "reverse"),
    _c("option", "Option", "The QB reads a defender and keeps or gives the ball.",
       *_LR("read_option"), *_LR("triple_option"), *_LR("speed_option"), *_LR("power_read"), *_LR("counter_read"), *_LR("inside_veer"), *_LR("midline"), *_LR("load_option")),
    _c("qb_run", "QB runs", "The QB carries the ball: power or draw.", *_LR("qb_power"), "qb_draw"),
)}

PLAY_CONCEPT: Dict[str, str] = {p: c.id for c in CONCEPTS.values() for p in c.plays}

# défenses que les jeux peuvent battre : couvertures, blitz, packages
DEFENSES: Dict[str, Tuple[str, str]] = {
    "cover_1": ("Cover 1", "coverage"), "cover_2": ("Cover 2", "coverage"), "cover_3": ("Cover 3", "coverage"), "cover_4": ("Cover 4", "coverage"),
    "cover_6": ("Cover 6", "coverage"), "man": ("Man / Cover 0", "coverage"), "two_man": ("2-Man", "coverage"), "blitz": ("Blitz", "pressure"),
    "4-3": ("Package 4-3", "package"), "3-4": ("Package 3-4", "package"), "nickel": ("Package nickel", "package"), "dime": ("Package dime", "package"),
}
MAX_BEATS = 3
PASS_BEAT, RUN_BEAT, BLITZ_BEAT = 3.0, 0.8, 1.5      # seuils en points d'avantage pour l'attaque


def _coverage_fit(c, cid: str) -> float:
    f = c.fit
    if cid in f:
        return float(f[cid])
    if cid == "cover_6":
        return (f.get("cover_2", 0.0) + f.get("cover_4", 0.0)) / 2          # une moitié Cover 2, une moitié Cover 4
    if cid == "two_man":
        return (f.get("cover_2", 0.0) + f.get("man", 0.0)) / 2
    return 0.0


def fits(pid: str) -> Dict[str, float]:
    """Avantage (points) du jeu contre chaque défense. Les écrans et jeux anti-blitz ressortent sur « blitz »."""
    if pid in PASS_CONCEPTS:
        c = PASS_CONCEPTS[pid]
        out = {cid: _coverage_fit(c, cid) for cid in COVERAGES}
        out["blitz"] = c.fit_blitz
        return out
    r = RUN_PLAYS[pid]
    if r.rpo:                                                                  # un RPO bat ce que bat sa passe rapide
        return fits(r.rpo)
    return {k: float(v) for k, v in r.fit.items() if k in DEFENSES}


def beats(pid: str) -> List[str]:
    """Défenses que le jeu bat, de la plus favorable à la moins favorable."""
    thr = RUN_BEAT if pid in RUN_PLAYS and not RUN_PLAYS[pid].rpo else PASS_BEAT
    f = fits(pid)
    keep = [(k, v) for k, v in f.items() if v >= (thr if k != "blitz" else PASS_BEAT if pid in PASS_CONCEPTS else BLITZ_BEAT)]
    keep = [k for k, _ in sorted(keep, key=lambda kv: -kv[1])]
    return keep[:MAX_BEATS] if pid in PASS_CONCEPTS else keep


def grand_type(pid: str) -> str:
    """Grand type : run / option / screen / pass_short / pass_intermediate / pass_deep / play_action / trick."""
    if pid in RUN_PLAYS:
        r = RUN_PLAYS[pid]
        if r.option or r.rpo:
            return "option"
        return "trick" if r.trick else "run"
    c = PASS_CONCEPTS[pid]
    if c.trick:
        return "trick"
    if PLAY_CONCEPT.get(pid) == "screens" or c.air_scale < 0.5:
        return "screen"
    if c.play_action:
        return "play_action"
    return "pass_" + c.depth


GRAND_TYPES: List[Tuple[str, str]] = [("run", "Runs"), ("option", "Option and RPO"), ("screen", "Screens"), ("pass_short", "Short passes"),
                                      ("pass_intermediate", "Intermediate passes"), ("pass_deep", "Deep passes"),
                                      ("play_action", "Play action"), ("trick", "Trick plays")]
