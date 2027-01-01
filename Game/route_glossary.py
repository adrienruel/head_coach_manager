"""Glossaire des tracés : chaque tracé que le moteur connaît, son dessin et ce qu'il fait, par ordre alphabétique (créateur de concepts, tags de la feuille d'appel)."""
from FootballEngine import geometry as G, plays2d

TEXT = {
    "angle": "The back heads for the flat, then cuts back inside behind the linebackers. Also called Texas. Beats a linebacker in man coverage.",
    "block": "Stays in to protect the quarterback for the whole play.",
    "bubble": "Drifts toward the sideline behind the line and catches at once, with blockers in front.",
    "checkdown": "The back sits just past the line, off to the side: the safe throw when nothing else is open.",
    "chip": "Blocks first, then releases to the flat. For a back or a tight end. Punishes a defender who rushes because his man stayed in to block.",
    "choice": "Runs 5 to 6 yards and settles slightly inside, facing the quarterback.",
    "choice_read": "Runs 9 yards, then reads the corner and the safety: post, go or out. Quarterback and receiver must see the same thing.",
    "comeback": "Runs 16 yards, then turns back toward the sideline. Beats a corner who bails deep.",
    "corner": "Runs 12 yards, then breaks deep toward the corner of the end zone. Beats two deep safeties.",
    "curl": "Runs 12 yards, then turns back toward the quarterback and stops. Good in front of zones.",
    "deep_cross": "Runs 10 yards, then crosses the whole field at 15 to 18 yards. Runs away from man coverage.",
    "deep_out": "Runs 16 yards, then breaks square to the sideline. A long throw.",
    "delay": "Blocks first, then releases and hooks up over the middle at 5 yards. For a back or a tight end. Fills the space left by linebackers who rushed or dropped.",
    "dig": "Runs 13 to 14 yards, then breaks square across the middle, behind the linebackers.",
    "double_move": "Sells an out at 6 to 10 yards, then goes deep. Beats a corner who jumps the first break, but it needs time.",
    "drag": "Crosses the field shallow, about 5 yards deep. Runs away from man coverage.",
    "fade": "Goes deep while drifting to the sideline, for a ball over the outside shoulder.",
    "fade_option": "Runs 10 yards, then reads the corner: fade if he is tight, comeback if he gives a cushion.",
    "fade_stop": "Sells the fade, then stops near the sideline at 14 yards.",
    "flat": "Goes straight to the sideline, 2 to 3 yards deep. Quick, and it stretches a zone sideways.",
    "go": "Straight down the field, as fast as possible.",
    "hitch": "Runs 7 yards, turns back and stops. The quick throw when the corner is off.",
    "leak": "Starts inside the line as if he were busy there, then slides out to the flat at 7 to 9 yards. Works best after a run fake.",
    "option": "Runs 5 to 6 yards, then reads his defender: inside, outside, or sits down if nobody is near.",
    "out": "Runs 12 yards, then breaks square to the sideline.",
    "post": "Runs 12 yards, then breaks deep toward the goal posts. Beats a middle left open.",
    "quick_in": "Runs 6 yards, then breaks inside.",
    "quick_out": "Runs 6 yards, then breaks to the sideline.",
    "rb_mid": "Screen over the middle for the back: he slips behind his linemen and waits for the ball.",
    "rb_screen": "Screen for the back: he slips outside behind the line while the linemen get in front of him.",
    "seam": "Straight up between the corner and the safety. Splits two deep safeties.",
    "seam_option": "Runs 10 yards, then reads the safety: keeps going if nobody is over him, sits down if the safety is there.",
    "slant": "One step, then cuts inside at an angle. Quick, and good against man coverage and the blitz.",
    "slant_go": "Sells the slant, then goes deep. Also called sluggo.",
    "slip": "Slip screen: the back blocks for a moment, then slides to the flat behind his linemen.",
    "sneak": "Blocks first, then releases and drags across the field at about 5 yards. For a back or a tight end. Runs away from the side the defense is rushing to.",
    "spot": "Comes inside at an angle and sits down at 5 yards, facing the quarterback. Also called snag.",
    "stick": "Runs 7 yards, turns and stops. Read against the defender who must also cover the flat.",
    "stick_go": "Sells the stick, then goes deep. Also called stick nod.",
    "swing": "The back loops toward the sideline behind the line and catches on the run.",
    "switch_in": "The outside receiver comes inside, then goes up the seam: he trades lanes with his neighbour.",
    "switch_out": "The slot goes underneath to the outside, then up the sideline: the other half of the switch.",
    "switch_read_in": "The outside receiver comes inside, then reads the safety: seam, or sits down.",
    "switch_read_out": "The slot goes outside, then reads the corner: fade or comeback.",
    "tunnel": "Tunnel screen: the receiver comes back inside behind the line while his linemen open the way.",
    "wheel": "Heads for the flat, then turns up along the sideline. Beats a linebacker who follows too flat.",
    "whip": "Fakes inside at 4 yards, then spins back to the sideline. Beats man coverage.",
    "y_opt": "The tight end runs 10 yards, then reads his defender: inside, outside, or sits down.",
}


def view() -> list:
    """[{id, text, screen, chip, pts, settle, options}] ; les points sont (profondeur, vers l'intérieur) depuis le départ du joueur, aligné à gauche de l'attaque."""
    out = []
    for name in sorted(G.ROUTES):
        pts, settle = G.route_shape(name)
        ball, start = G.MID, G.MID - 16.0                     # un receveur écarté : l'intérieur vaut +1
        raw = [(x, start + y) for x, y in pts]
        out.append({"id": name, "text": TEXT[name], "screen": name in plays2d.SCREEN_ROUTES, "chip": name in G.CHIP_ROUTES, "pts": [list(p) for p in pts], "settle": settle,
                    "options": [{"pts": [[round(x, 1), round(y - start, 1)] for x, y in b["pts"]], "settle": b["settle"]} for b in G.drawn_branches(name, raw, ball)]})
    return out
