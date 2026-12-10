"""
Playbook de votre équipe : les jeux offensifs (courses, passes, play action, trick plays) avec leur schéma (formation, routes, couloir de course), la maîtrise moyenne de
l'effectif, la base offense et l'adéquation face aux couvertures. Les schémas viennent de FootballEngine/geometry.py : ce qui est
dessiné est exactement ce que le moteur 2D fait jouer (mêmes alignements, mêmes routes).
"""
from types import SimpleNamespace

from FootballEngine import geometry as G
from FootballEngine import concepts as CPT
from FootballEngine import schemes as SCH
from FootballEngine.playbook import FORMATIONS, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS, SNAPS, canonical_formation
from Game import playbook_learning as PL

CATEGORIES = CPT.GRAND_TYPES                       # grands types : courses, option / RPO, écrans, passes courtes / intermédiaires / longues, play action, trick plays
COVERS = ("cover_1", "cover_2", "cover_3", "cover_4", "man")
COVER_LABEL = {"cover_1": "Cover 1", "cover_2": "Cover 2", "cover_3": "Cover 3", "cover_4": "Cover 4", "man": "Man"}
NOTES = {
    "draw": "Fausse passe puis remise : fonctionne contre les nickel / dime et le blitz.",
    "qb_sneak": "Le QB plonge : 1 à 3 yards, idéal pour une 4e et 1.",
    "counter_left": "Le guard tire : bonne contre le blitz et les 3-4.", "counter_right": "Le guard tire : bonne contre le blitz et les 3-4.",
    "screen": "Passe de dégagement derrière la ligne, les OL ouvrent le couloir : la parade au blitz.",
    "pa_post": "Fausse remise puis post profond : profite d'une course qui marche.",
    "pa_boot": "Fausse remise, bootleg et crossers : le QB sort de la poche.",
    "power_left": "Le guard du côté faible tire et ouvre le couloir : course de Power Run, très bonne contre les fronts à 4 et en formation heavy.",
    "power_right": "Le guard du côté faible tire et ouvre le couloir : course de Power Run, très bonne contre les fronts à 4 et en formation heavy.",
    "toss_left": "Le RB reçoit un pitch et prend toute la largeur : gros gain contre les fronts légers, perte probable si les OLB tiennent le bord.",
    "toss_right": "Le RB reçoit un pitch et prend toute la largeur : gros gain contre les fronts légers, perte probable si les OLB tiennent le bord.",
    "read_option_left": "Le QB lit l'ailier défensif et garde le ballon : décisif avec un QB rapide et agile, un pocket passer s'y fait punir.",
    "read_option_right": "Le QB lit l'ailier défensif et garde le ballon : décisif avec un QB rapide et agile, un pocket passer s'y fait punir.",
    "reverse": "Trick play : un receveur reprend le ballon à contre-courant. Appelé surtout par les coachs qui aiment les jeux truqués.",
    "stick": "Le TE s'arrête à 5 yards, le receveur extérieur sort et le RB part dans le flat : jeu rapide, la parade au zone 3 / zone 4.",
    "smash": "Hitch dessous, corner dessus : le défenseur du flat est coincé. Le jeu qui bat la Cover 2.",
    "drive": "Deux digs et un croiseur court dessous : le tandem Erhardt-Perkins qui bat l'individuelle et la Cover 1.",
    "y_cross": "Le TE traverse en profondeur pendant que les receveurs extérieurs dégagent : bat Cover 1, Man et Cover 3.",
    "comeback": "Route profonde qui revient vers le QB : bat les corners qui reculent (Cover 1, Cover 3).",
    "double_move": "Le receveur sort puis repart tout droit : gros gain contre l'individuelle et les corners agressifs, risqué en zone.",
    "pa_leak": "Fausse remise, le TE bloque puis s'échappe derrière les linebackers qui ont mordu : profite d'une course qui marche.",
    "flea_flicker": "Trick play : fausse course, remise au QB puis passe profonde. Bat les défenses qui ont mordu à la course.",
    "dive": "Remise rapide dans le trou du centre : gain court mais sûr, bon contre les nickel / dime.",
    "trap_left": "Le guard du côté opposé piège le tackle qui pénètre : bat les fronts qui attaquent et le blitz.",
    "trap_right": "Le guard du côté opposé piège le tackle qui pénètre : bat les fronts qui attaquent et le blitz.",
    "iso_left": "Le fullback ouvre dans le trou, le RB suit : force pure contre les fronts à 4 ; demande 2 backs (sans fullback, jeu mal exécuté).",
    "iso_right": "Le fullback ouvre dans le trou, le RB suit : force pure contre les fronts à 4 ; demande 2 backs (sans fullback, jeu mal exécuté).",
    "stretch_left": "Course de zone en étirement : le RB lit les blocs et recoupe. Très bon contre les fronts légers et les nickel / dime.",
    "stretch_right": "Course de zone en étirement : le RB lit les blocs et recoupe. Très bon contre les fronts légers et les nickel / dime.",
    "buck_left": "Le guard tire vers l'extérieur et ouvre un couloir de sweep : force et largeur à la fois.",
    "buck_right": "Le guard tire vers l'extérieur et ouvre un couloir de sweep : force et largeur à la fois.",
    "speed_option_left": "Le QB court vers la touche et lit l'ailier : il garde ou pitche au dernier moment. Dangereux avec un QB rapide.",
    "speed_option_right": "Le QB court vers la touche et lit l'ailier : il garde ou pitche au dernier moment. Dangereux avec un QB rapide.",
    "counter_read_left": "Counter (guard et tackle tirent) avec lecture de l'ailier : le QB garde ou donne, casse les défenses qui poursuivent à plat.",
    "counter_read_right": "Counter (guard et tackle tirent) avec lecture de l'ailier : le QB garde ou donne, casse les défenses qui poursuivent à plat.",
    "power_read_left": "Power avec lecture de l'ailier : un guard tire et le QB garde ou donne. Mélange course de puissance et menace du QB.",
    "power_read_right": "Power avec lecture de l'ailier : un guard tire et le QB garde ou donne. Mélange course de puissance et menace du QB.",
    "qb_draw": "Fausse passe puis course du QB au centre : fonctionne contre les nickel / dime et les rushers qui montent.",
    "rpo_bubble_left": "Inside zone avec bubble : le QB lit le linebacker, il donne si la boîte reste lourde, lance le bubble si elle se vide.",
    "rpo_bubble_right": "Inside zone avec bubble : le QB lit le linebacker, il donne si la boîte reste lourde, lance le bubble si elle se vide.",
    "rpo_slant_left": "Inside zone avec slant derrière le linebacker : la lecture donne la course ou la passe rapide, punit les linebackers qui montent.",
    "rpo_slant_right": "Inside zone avec slant derrière le linebacker : la lecture donne la course ou la passe rapide, punit les linebackers qui montent.",
    "rpo_stick_left": "Inside zone avec stick : lecture du linebacker, passe de 5 yards si il monte, remise sinon.",
    "rpo_stick_right": "Inside zone avec stick : lecture du linebacker, passe de 5 yards si il monte, remise sinon.",
    "triple_option_left": "Le QB lit deux défenseurs : remise au fullback, garde, ou pitch au RB. Gros gains contre nickel / dime, perte si le front blitze.",
    "triple_option_right": "Le QB lit deux défenseurs : remise au fullback, garde, ou pitch au RB. Gros gains contre nickel / dime, perte si le front blitze.",
    "qb_power_left": "Le QB garde dans le trou derrière un guard qui tire : décisif avec un QB solide qui court, un pocket passer s'y fait punir.",
    "qb_power_right": "Le QB garde dans le trou derrière un guard qui tire : décisif avec un QB solide qui court, un pocket passer s'y fait punir.",
    "jet_sweep_left": "Un receveur part en motion et prend le ballon à pleine vitesse : bat les fronts lents ; joué en moteur abstrait.",
    "jet_sweep_right": "Un receveur part en motion et prend le ballon à pleine vitesse : bat les fronts lents ; joué en moteur abstrait.",
    "spacing": "Cinq routes courtes étalées sur le terrain : la parade aux zones (Cover 3 surtout), ballon sorti vite.",
    "shallow": "Deux croiseurs à faible profondeur : bat l'individuelle et la Cover 1, souffre en Cover 3.",
    "bubble_screen": "Écran vers le slot, les receveurs bloquent : sort le ballon vite pour les yards après la prise, la parade au blitz.",
    "swing": "Le back sort dans le flat : le ballon de sécurité, bon contre le blitz et les zones.",
    "choice": "Le slot choisit sa route selon le défenseur : le jeu qui bat l'individuelle.",
    "levels": "Digs et croiseurs à plusieurs profondeurs : bat la Cover 2 et les zones qui défendent en couches.",
    "dagger": "Un receveur dégage la couche du milieu et le dig vient derrière : bat la Cover 2 et la Cover 3, risqué contre la Cover 4.",
    "angle": "Le back sort, feinte, puis coupe vers l'intérieur derrière les linebackers (Texas) : bat la Cover 1 et la Cover 3.",
    "mills": "Post et dig qui se croisent : bat la Cover 2 et casse les deux safeties.",
    "wheel": "Le back sort puis monte le long de la touche : bat les linebackers en individuelle, bat la Cover 1.",
    "fade": "Balle en coin de terrain : gros gain contre l'individuelle, surtout dans la zone rouge.",
    "deep_out": "Out à 16 yards : bat la Cover 3 et la Cover 4, perdu en Cover 2.",
    "pa_cross": "Fausse remise puis croiseurs profonds derrière les linebackers qui ont mordu : bat Cover 1, Man et Cover 2.",
    "switch": "Deux receveurs échangent leurs verticales (post / corner) : le pattern-match de la défense se grippe, bon contre la Cover 4 et la Cover 2.",
    "mesh_wheel": "Mesh sous la défense et wheel par-dessus : bat la man et la Cover 1, ouvre le fond quand les linebackers suivent les croisements.",
    "mesh_dig": "Mesh à mi-hauteur et dig au-dessus (smoke) : la man se prend dans les croisements, le dig profite des linebackers collés au mesh.",
    "snag": "Triangle snag : corner (spot), hitch du slot et flat. Lecture simple du flat au hitch, bat la Cover 3 et la zone courte.",
    "double_smash": "Hitch + corner des deux côtés : met le corner devant un choix, très bon contre la Cover 2 (le corner colle au hitch).",
    "wham_left": "Le nose tackle est piégé par un TE ou un fullback qui arrive de l'extérieur (« wham ») : la parade au front 3-4 qui bloque l'intérieur.",
    "wham_right": "Le nose tackle est piégé par un TE ou un fullback qui arrive de l'extérieur (« wham ») : la parade au front 3-4 qui bloque l'intérieur.",
    "gt_counter_left": "Un guard et un tackle tirent à contre-sens : l'un ouvre le contain, l'autre fait le lead dans le trou. Bat le blitz et les défenses qui suivent la course.",
    "gt_counter_right": "Un guard et un tackle tirent à contre-sens : l'un ouvre le contain, l'autre fait le lead dans le trou. Bat le blitz et les défenses qui suivent la course.",
    "power_1b_left": "Le power sans fullback : le guard du côté faible tire et mène le back dans le trou. Joue depuis un seul back, même en shotgun.",
    "power_1b_right": "Le power sans fullback : le guard du côté faible tire et mène le back dans le trou. Joue depuis un seul back, même en shotgun.",
    "counter_lead_left": "Counter avec un fullback en lead derrière le guard qui tire : la course la plus lourde du playbook, demande un fullback.",
    "counter_lead_right": "Counter avec un fullback en lead derrière le guard qui tire : la course la plus lourde du playbook, demande un fullback.",
    "pa_power_cross": "Fausse remise de power, puis le TE traverse le terrain à mi-profondeur : les linebackers montent sur la course et lui laissent le milieu.",
    "pa_te_corner": "Fausse remise, le TE bloque puis part en corner : bat la Cover 2 qui laisse le coin profond, une vraie arme contre les défenses qui rentrent dans la boîte.",
    "pa_sprint": "Fausse remise puis sprint out vers le côté fort : flat, out et corner sur un côté. Bat Cover 3 et protège le QB.",
    "rub_pick": "Deux receveurs se croisent près de la ligne : en individuelle le défenseur est bloqué par son collègue. La grande arme anti-man de l'Erhardt-Perkins.",
    "rb_delay": "Le back reste bloquer puis file dans le flat une fois que les linebackers sont partis au blitz : bat Cover 3 et le blitz.",
    "te_whip": "Le TE lit son défenseur et choisit sa route sous la zone ou contre l'individuelle : le même jeu, deux lectures selon la défense.",
    "inside_veer_left": "Le QB lit le défenseur du bord : s'il reste, remise au back dans le trou ; s'il plonge, le QB garde. La base du veer, difficile à apprendre.",
    "inside_veer_right": "Le QB lit le défenseur du bord : s'il reste, remise au back dans le trou ; s'il plonge, le QB garde. La base du veer, difficile à apprendre.",
    "midline_left": "Le QB lit le tackle défensif du milieu : donne ou garde en plein centre. Bat les fronts qui jouent large.",
    "midline_right": "Le QB lit le tackle défensif du milieu : donne ou garde en plein centre. Bat les fronts qui jouent large.",
    "load_option_left": "L'option vers l'extérieur avec un bloqueur en lead : le QB lit le bord, pitche ou garde. Bat les nickel et dime, craint les OLB qui tiennent.",
    "load_option_right": "L'option vers l'extérieur avec un bloqueur en lead : le QB lit le bord, pitche ou garde. Bat les nickel et dime, craint les OLB qui tiennent.",
    "rpo_glance_left": "Inside zone avec glance : si le linebacker monte, slant rapide derrière lui ; sinon remise.",
    "rpo_glance_right": "Inside zone avec glance : si le linebacker monte, slant rapide derrière lui ; sinon remise.",
    "rpo_pop_left": "Inside zone avec pop pass : le TE se relève derrière les linebackers qui montent sur la course.",
    "rpo_pop_right": "Inside zone avec pop pass : le TE se relève derrière les linebackers qui montent sur la course.",
    "glance": "Slant rapide derrière les linebackers qui montent : la passe de l'RPO glance.",
    "pop_pass": "Le TE feint le bloc puis se relève dans le trou de la zone : bat Cover 3 et Cover 4 qui montent sur la course.",
    "dino": "Post et curl profond du même côté : le safety est forcé de choisir, la marque de l'Air Coryell contre la Cover 2 et le Cover 1.",
    "twin_post": "Deux posts qui se suivent dans le milieu : bat Cover 3 en tirant le safety central, craint Cover 4.",
    "sluggo": "Slant puis go : le défenseur mord sur le slant, le receveur file derrière. Bat l'individuelle et Cover 1.",
    "yankee": "Un croisement profond et un post par-dessus, après une fausse remise : les safeties montent sur la course, le post file derrière eux. Bat Cover 2 et 1, risqué contre Cover 4.",
    "deep_cross": "Croisement profond version drop-back : le receveur coupe derrière les linebackers et devant les safeties. Bon contre l'individuelle et la Cover 1.",
    "pa_wheel": "Fausse remise de stretch, bootleg, puis le TE bloque vers le bas et file en wheel dans le dos de la défense : bat la Cover 3 qui a suivi la course.",
    "all_curls": "Tous les receveurs s'arrêtent en curl : six cibles possibles pour une zone qui ne peut pas tout couvrir. Mauvais contre l'individuelle.",
    "pa_drive": "Fausse remise, le QB sort et les receveurs croisent à des profondeurs différentes (drive) : pris en individuelle, ils se gênent entre défenseurs.",
    "duo_left": "Deux blocs doubles à l'intérieur sans tireur : course de puissance simple et dure à lire, bonne contre les fronts à quatre.",
    "duo_right": "Deux blocs doubles à l'intérieur sans tireur : course de puissance simple et dure à lire, bonne contre les fronts à quatre.",
    "crack_toss_left": "Le receveur extérieur « crack » le safety pendant que le ballon file sur le bord : bat les fronts légers, même départ que le stretch.",
    "crack_toss_right": "Le receveur extérieur « crack » le safety pendant que le ballon file sur le bord : bat les fronts légers, même départ que le stretch.",
    "pin_pull_left": "Un bloc « pin » sur le défenseur extérieur et un guard qui tire pour ouvrir le couloir : la réponse au front qui sur-défend le stretch.",
    "pin_pull_right": "Un bloc « pin » sur le défenseur extérieur et un guard qui tire pour ouvrir le couloir : la réponse au front qui sur-défend le stretch.",
    "texas": "Le back sort puis coupe derrière les linebackers pendant que les receveurs les clouent : la base du West Coast contre la man et la Cover 1.",
    "pa_texas": "Le Texas après une fausse remise : les linebackers montent sur la course et le back arrive libre derrière eux.",
    "y_option": "Le TE lit le défenseur et choisit entre l'entrée et la sortie : bon contre les zones, demande un QB et un TE qui voient la même chose.",
    "hi_lo": "Un receveur bas dans le flat, un haut sur le curl : le défenseur du flat ne peut pas suivre les deux. Le « linchpin » de Walsh, très bon contre Cover 2 et 3.",
    "sprint_out": "Le QB sort de la poche vers le côté fort : réduit la pression et surcharge un côté (flat, out, corner). Bon contre Cover 3 et le blitz.",
    "waggle": "Fausse remise, le QB sort en bootleg et le TE fuit derrière les linebackers : bat les zones et les défenses qui sur-réagissent à la course.",
    "sail": "Un go, un out de 12 yards et un flat : étire le cornerback de la zone, très bon contre Cover 3.",
    "bang8": "Post et dig : le post tire le safety, le dig prend le trou du Cover 2. Bat Cover 2 et l'individuelle, mal à l'aise contre Cover 4.",
    "zone_slice_left": "Inside zone dont le TE ou le fullback balaie le côté faible : coupe les linebackers qui poursuivent. Base des playbooks de zone.",
    "zone_slice_right": "Inside zone dont le TE ou le fullback balaie le côté faible : coupe les linebackers qui poursuivent. Base des playbooks de zone.",
    "lead_stretch_left": "Stretch avec un fullback en lead : il ouvre le contain sur le bord. Demande un fullback.",
    "lead_stretch_right": "Stretch avec un fullback en lead : il ouvre le contain sur le bord. Demande un fullback.",
    "stick_nod": "Le slot montre le stick puis part en profondeur : punit le défenseur qui a mordu au jeu court, bon contre la man et la Cover 1.",
    "fade_stop": "Fade puis arrêt devant le safety : le ballon dans le coin ou le stop selon le défenseur, bat la Cover 3 sans prendre trop de risques.",
    "tunnel_screen": "Le slot reçoit derrière la ligne avec un mur de blocs à l'extérieur : sort le ballon vite, la parade au blitz et à la Cover 4.",
    "slip_screen": "Le back bloque, puis se glisse dans le flat : le ballon de secours au blitz, avec de bons blocs devant.",
    "middle_screen": "Écran du back au centre derrière les OL qui lâchent leurs blocs : piège les pass rushers, gros gain si le blitz vient.",
    "pa_shot": "Fausse remise puis coup profond (post + corner) : exploite une course qui marche, gros gain contre une défense qui monte.",
    "pa_dig": "Fausse remise puis dig derrière les linebackers : profite d'une course qui marche, bat la Cover 2.",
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
    return {"personnel": code, "formation": form, "formation_label": FORMATIONS[form]["set_label"], "snap": FORMATIONS[form]["snap"], "snap_label": SNAPS[FORMATIONS[form]["snap"]], "players": players, "routes": routes}


def category(play_id):
    return CPT.grand_type(play_id)


def play_formation_table(play_id):
    """Formations où le jeu peut se jouer, de la plus courante à la plus rare ; sans table, sa seule formation de schéma."""
    table = SCH.play_formations(play_id)
    return [f for f, _ in sorted(table.items(), key=lambda kv: -kv[1])] if table else [_formation(play_id, play_id in RUN_PLAYS)[1]]


FORMATION_NOTES = {                   # clés = identifiant de la formation (alignement), pas du snap
    "singleback": "Un seul back derrière le QB, un TE et trois receveurs (11) ou deux TE (12) : la formation la plus courante. Se joue sous le centre (courses intérieures, meilleure fausse remise), en shotgun (lecture plus tôt, draw) ou en pistol (équilibre course / passe, base de l'Option).",
    "i_form": "Fullback puis tailback alignés derrière le QB sous le centre : la formation reine de la course intérieure (+1,9) et de la fausse remise. Demande 2 backs (20, 21, 22).",
    "strong_i": "Le fullback est décalé du côté fort, derrière le tackle : course intérieure +1,8, base du Power Run et des jeux iso. Demande 2 backs (20, 21, 22).",
    "weak_i": "Le fullback est décalé du côté faible, l'inverse du Strong I : le tailback choisit son côté et la défense lit mal la force. Demande 2 backs.",
    "pro_set": "Deux backs côte à côte derrière le QB : courses extérieures et fausses remises, base du West Coast. Demande 2 backs (20, 21, 22).",
    "ace": "Deux tight ends en ligne et un seul back : équilibré, bonne menace de course et de play action. Demande 2 TE et 1 seul back (12, 13).",
    "heavy": "Fullback et TE serrés, trois à quatre blocs devant le QB : course intérieure +2,4 et protection, mais défense qui ne se laisse pas surprendre. Demande 3 bloqueurs (12, 13, 21, 22).",
    "wing": "Un TE en aile et un fullback décalé : courses extérieures +1,6 et fausses remises. Demande 1 TE et 2 backs (21, 22).",
    "unbalanced": "Ligne déséquilibrée : le tackle gauche passe à droite, quatre linemen du même côté. Course extérieure +1,8 du côté fort ; demande un TE (11, 12, 13, 21, 22).",
    "twins": "Deux receveurs (extérieur et slot) du même côté, un seul de l'autre, le TE en ligne : le 2x1 équilibré. Demande 2 WR et 1 TE (11, 12, 21).",
    "trey": "Un TE et deux receveurs du même côté, le dernier receveur isolé de l'autre : mix course / passe, +1,0 contre zone. Demande 1 TE et 2 WR (11, 12, 21).",
    "doubles": "Personnel 10, deux receveurs de chaque côté (un extérieur, un slot) : le jeu à 4 receveurs équilibré, léger avantage sur toutes les couvertures. Demande 4 WR (10).",
    "trips": "Trois receveurs du même côté : surcharge la zone (+1,4 contre zone). Passes seulement, 3 WR (10, 11, 20).",
    "bunch": "Trois receveurs groupés : leurs routes se croisent et gênent l'individuelle (+2,2 contre man), moins bon contre la zone. Passes seulement, 3 WR.",
    "empty": "Plus de back dans le champ arrière : cinq receveurs. La défense doit déclarer sa couverture, mais plus personne n'aide à la protection : le QB subit plus de pression. Passes seulement (10, 11).",
}
SET_ORDER = ("singleback", "i_form", "strong_i", "weak_i", "pro_set", "ace", "heavy", "wing", "unbalanced", "twins", "trey", "doubles", "trips", "bunch", "empty")


def formations():
    """Formations = alignements (singleback, I-formation, Strong I, Twins, Trips...). Le snap (sous le centre, shotgun, pistol) est une propriété à part."""
    out = []
    for sid in SET_ORDER:
        keys = [k for k, f in FORMATIONS.items() if f["set"] == sid]
        out.append({"id": sid, "label": FORMATIONS[keys[0]]["set_label"], "note": FORMATION_NOTES.get(sid, ""), "snaps": [FORMATIONS[k]["snap"] for k in keys],
                    "kinds": sorted({kd for k in keys for kd in FORMATIONS[k].get("kinds", ("run", "pass"))}, reverse=True), "keys": keys})
    return out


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
            item["info"] = {"Type": "Course " + ("intérieure" if r.gap == "inside" else "extérieure"), "Porteur": r.carrier,
                            "Contre": ", ".join(f"{k} {v:+g}" for k, v in sorted(r.fit.items(), key=lambda kv: -kv[1]) if v > 0) or "—"}
        else:
            c = PASS_CONCEPTS[pid]
            item["info"] = {"Profondeur": {"short": "Courte", "intermediate": "Intermédiaire", "deep": "Longue"}[c.depth],
                            "Première cible": " → ".join(f"{pos}{rank + 1}" for pos, rank in c.reads[:3])}
            item["covers"] = {COVER_LABEL[k]: c.fit.get(k, 0) for k in COVERS} if c.fit else {}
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
    return {"team": team, "scheme": scheme, "categories": [{"id": k, "label": n} for k, n in CATEGORIES], "plays": plays, "base": base,
            "formations": forms, "snaps": [{"id": k, "label": v} for k, v in SNAPS.items()], "concepts": [c for c in concepts if c["plays"]], "defenses": defenses}


def defense_view():
    """Playbook défensif : pour chaque défense, sa liste de fronts (alignements, partageables entre défenses) et, pour chaque front, les tactiques
    possibles (couverture + blitz). Même logique que l'attaque : formation d'un côté, jeu de l'autre."""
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
