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
    _c("mesh", "Mesh", "Deux croisements courts qui se frôlent : un écran humain contre l'individuelle.", "mesh", "mesh_wheel", "mesh_dig"),
    _c("smash", "Smash", "Hitch court + corner : met le cornerback devant un choix, bat les Cover 2.", "smash", "double_smash", "corner"),
    _c("stick", "Stick", "Le TE ou le slot s'arrête à 5 yards, lecture rapide du flat : bat les zones.", "stick", "stick_nod", *_LR("rpo_stick"), "pop_pass", *_LR("rpo_pop")),
    _c("slant", "Slant", "Entrée rapide derrière les linebackers : bat l'individuelle et le Cover 1.", "slant", "choice", *_LR("rpo_slant"), "glance", *_LR("rpo_glance")),
    _c("hitch_curl", "Hitch / Curl", "L'arrêt devant la zone : le receveur s'assoit entre les défenseurs.", "hitch", "curl", "all_curls"),
    _c("out_routes", "Routes vers la touche", "Out, comeback, fade stop, sail : le ballon va vers la ligne de touche (jeu des 2 minutes).", "out", "deep_out", "comeback", "fade_stop", "sail"),
    _c("texas", "Texas (angle du back)", "Le back sort puis coupe derrière les linebackers pendant que les receveurs les occupent : base du West Coast contre l'individuelle.", "texas", "pa_texas"),
    _c("hi_lo", "Hi-Lo", "Une route basse et une route haute sur le même défenseur : il ne peut pas suivre les deux (le « linchpin » de Walsh).", "hi_lo"),
    _c("option_routes", "Routes à option", "Le receveur lit le défenseur et choisit sa route : le QB et lui doivent voir la même chose.", "y_option", "te_whip"),
    _c("rub", "Rub / pick", "Deux receveurs se croisent près de la ligne : le défenseur en individuelle se heurte au bloc et le receveur est libre.", "rub_pick"),
    _c("rollout", "Sprint out / Bootleg", "Le QB sort de la poche : la protection tourne et le flot de routes surcharge un côté (waggle, wheel du TE, naked drive).", "sprint_out", "waggle", "pa_wheel", "pa_drive", "pa_sprint"),
    _c("yankee", "Yankee / Deep cross", "Un croisement profond et un post par-dessus : la marque de Shanahan, il punit les safeties qui montent sur la course.", "yankee", "deep_cross"),
    _c("spacing", "Spacing / Flood", "Trois receveurs à des profondeurs différentes d'un même côté : surcharge la zone.", "spacing", "snag", "flood"),
    _c("crossers", "Croisements", "Routes qui traversent le terrain : Drive, Shallow, Y-cross, Mills.", "drive", "shallow", "y_cross", "mills"),
    _c("dig", "Dig / Levels", "Entrées intermédiaires à plusieurs niveaux derrière les linebackers.", "dig", "levels", "dagger"),
    _c("verticals", "Verticales", "Quatre receveurs lancés en profondeur : bat le Cover 2 et casse la couverture à deux safeties.", "verticals", "switch", "fade", "wheel"),
    _c("post", "Post / Doubles mouvements", "Post et double move : profite des safeties qui montent.", "post", "double_move", "bang8", "dino", "twin_post", "sluggo"),
    _c("backs", "Routes de RB", "Swing et angle : le back s'échappe par le flat.", "swing", "angle", "rb_delay"),
    _c("screens", "Écrans", "Le ballon part derrière la ligne, les OL ouvrent le couloir : la parade au blitz.",
       "screen", "bubble_screen", "tunnel_screen", "slip_screen", "middle_screen", *_LR("rpo_bubble")),
    _c("play_action", "Play action", "Fausse remise puis passe : profite d'une course qui marche.", "pa_post", "pa_boot", "pa_leak", "pa_cross", "pa_dig", "pa_shot", "pa_power_cross", "pa_te_corner"),
    _c("trick_pass", "Trick plays (passe)", "Passe truquée : un feu d'artifice qui coûte cher si la défense le sent.", "flea_flicker"),
    _c("basic_pass", "Passes de base", "Appel générique de profondeur : le moteur choisit les routes.", "short", "intermediate", "deep"),
    # courses
    _c("inside_zone", "Course intérieure", "Remise dans l'axe, les OL prennent leurs hommes : la base de tout playbook.",
       "inside_left", "inside_center", "inside_right", "dive", "iso_left", "iso_right", "qb_sneak", *_LR("zone_slice")),
    _c("outside_zone", "Course extérieure / Stretch", "Le RB court vers le bord, les OL étirent la défense.", "outside_left", "outside_right", "stretch_left", "stretch_right", *_LR("lead_stretch")),
    _c("power", "Power / Gap", "Un guard tire et ouvre le couloir : course de puissance contre les fronts à quatre.", *_LR("power"), *_LR("trap"), *_LR("buck"), *_LR("duo"), *_LR("pin_pull"), *_LR("wham"), *_LR("power_1b")),
    _c("counter", "Counter", "Faux départ d'un côté, remise de l'autre avec un blocage qui tire : bat le blitz.", *_LR("counter"), *_LR("gt_counter"), *_LR("counter_lead")),
    _c("draw", "Draw", "Fausse passe puis remise : bat les défenses légères et les blitzs.", "draw"),
    _c("sweep", "Toss / Jet / Reverse", "Le ballon va sur le bord à grande vitesse : bat les fronts légers.", *_LR("toss"), *_LR("crack_toss"), *_LR("jet_sweep"), "reverse"),
    _c("option", "Option", "Le QB lit un défenseur et garde ou donne le ballon.",
       *_LR("read_option"), *_LR("triple_option"), *_LR("speed_option"), *_LR("power_read"), *_LR("counter_read"), *_LR("inside_veer"), *_LR("midline"), *_LR("load_option")),
    _c("qb_run", "Courses du QB", "Le QB porte le ballon : puissance ou draw.", *_LR("qb_power"), "qb_draw"),
)}

PLAY_CONCEPT: Dict[str, str] = {p: c.id for c in CONCEPTS.values() for p in c.plays}

# défenses que les jeux peuvent battre : couvertures, blitz, packages
DEFENSES: Dict[str, Tuple[str, str]] = {
    "cover_1": ("Cover 1", "coverage"), "cover_2": ("Cover 2", "coverage"), "cover_3": ("Cover 3", "coverage"), "cover_4": ("Cover 4", "coverage"),
    "cover_6": ("Cover 6", "coverage"), "man": ("Man / Cover 0", "coverage"), "two_man": ("2-Man", "coverage"), "blitz": ("Blitz", "pressure"),
    "4-3": ("Package 4-3", "package"), "3-4": ("Package 3-4", "package"), "nickel": ("Package nickel", "package"), "dime": ("Package dime", "package"),
}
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
    keep = [(k, v) for k, v in f.items() if v >= (BLITZ_BEAT if k == "blitz" else thr)]
    return [k for k, _ in sorted(keep, key=lambda kv: -kv[1])]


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


GRAND_TYPES: List[Tuple[str, str]] = [("run", "Courses"), ("option", "Option et RPO"), ("screen", "Écrans"), ("pass_short", "Passes courtes"),
                                      ("pass_intermediate", "Passes intermédiaires"), ("pass_deep", "Passes longues"),
                                      ("play_action", "Play action"), ("trick", "Trick plays")]
