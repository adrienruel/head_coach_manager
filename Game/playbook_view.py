"""
Playbook de votre équipe : les jeux offensifs (courses, passes, play action, trick plays) avec leur schéma (formation, routes, couloir de course), la maîtrise moyenne de
l'effectif, la base offense et l'adéquation face aux couvertures. Les schémas viennent de FootballEngine/geometry.py : ce qui est
dessiné est exactement ce que le moteur 2D fait jouer (mêmes alignements, mêmes routes).
"""
from types import SimpleNamespace

from FootballEngine import geometry as G
from FootballEngine import schemes as SCH
from FootballEngine.playbook import FORMATIONS, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS
from Game import playbook_learning as PL

CATEGORIES = [("run", "Courses"), ("pass_short", "Passes courtes"), ("pass_intermediate", "Passes intermédiaires"),
              ("pass_deep", "Passes longues"), ("play_action", "Play action et trick plays")]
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
    "pa_dig": "Fausse remise puis dig derrière les linebackers : profite d'une course qui marche, bat la Cover 2.",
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
            elif play_id.startswith(("outside", "toss", "stretch", "triple", "jet", "buck")):
                pts = [(carrier.y + (aim_y - carrier.y) * 0.7, -1.5), (aim_y, 3.0), (aim_y + (3 if aim_y > by else -3), 9.0)]
            elif play_id.startswith(("counter", "power", "trap")):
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
    if play_id in RUN_PLAYS:
        return "run"
    if PASS_CONCEPTS[play_id].play_action:
        return "play_action"
    return "pass_" + PASS_CONCEPTS[play_id].depth


FORMATION_NOTES = {
    "under_center": "QB sous le centre : bonnes courses intérieures, meilleure fausse remise.",
    "shotgun": "QB à 5 yards : lecture plus tôt, moins de pression, draw efficace.",
    "pistol": "QB à 4 yards, RB derrière lui : équilibre course / passe, base de l'Option.",
    "split_back": "Deux backs côte à côte : courses extérieures et fausses remises. Demande 2 RB (20, 21, 22).",
    "heavy": "Fullback et TE serrés : course intérieure +2,4 et protection, mais défense qui ne se laisse pas surprendre. Demande 3 bloqueurs (12, 13, 21, 22).",
    "trips": "Trois receveurs du même côté : surcharge la zone (+1,4 contre zone). Passes seulement, 3 WR (10, 11, 20).",
    "bunch": "Trois receveurs groupés : leurs routes se croisent et gênent l'individuelle (+2,2 contre man), moins bon contre la zone. Passes seulement, 3 WR.",
    "off_balanced": "Ligne déséquilibrée : le tackle gauche passe à droite, quatre linemen du même côté. Course extérieure +1,8 du côté fort ; demande un TE (11, 12, 13, 21, 22).",
    "empty": "Plus de back dans le champ arrière : cinq receveurs. La défense doit déclarer sa couverture, mais plus personne n'aide à la protection : le QB subit plus de pression que depuis un shotgun classique. Passes seulement (10, 11).",
    "doubles": "Personnel 10, deux receveurs de chaque côté (un extérieur, un slot) : le jeu à 4 receveurs équilibré, léger avantage sur toutes les couvertures. Demande 4 WR (10).",
    "ace": "Deux tight ends en ligne et un seul back sous le centre : équilibré, bonne menace de course et de play action. Demande 2 TE et 1 seul back (12, 13).",
    "offset_i": "Le fullback est décalé derrière le tackle : course intérieure +1,8, base du Power Run et des jeux iso. Demande 2 backs (20, 21, 22).",
    "wing": "Un TE en aile et un fullback décalé : courses extérieures +1,6 et fausses remises. Demande 1 TE et 2 backs (21, 22).",
    "trey": "Un TE et deux receveurs du même côté, le dernier receveur isolé de l'autre : mix course / passe, +1,0 contre zone. Demande 1 TE et 2 WR (11, 12, 21).",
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
            item["info"] = {"Type": "Course " + ("intérieure" if r.gap == "inside" else "extérieure"), "Porteur": r.carrier,
                            "Contre": ", ".join(f"{k} {v:+g}" for k, v in sorted(r.fit.items(), key=lambda kv: -kv[1]) if v > 0) or "—"}
        else:
            c = PASS_CONCEPTS[pid]
            item["info"] = {"Profondeur": {"short": "Courte", "intermediate": "Intermédiaire", "deep": "Longue"}[c.depth],
                            "Première cible": " → ".join(f"{pos}{rank + 1}" for pos, rank in c.reads[:3])}
            item["covers"] = {COVER_LABEL[k]: c.fit.get(k, 0) for k in COVERS} if c.fit else {}
        forms = SCH.play_formations(pid)
        if forms:
            item["info"]["Formations"] = ", ".join(FORMATIONS[f]["label"] for f, _ in sorted(forms.items(), key=lambda kv: -kv[1]))
        plays.append(item)
    return {"team": team, "scheme": scheme, "categories": [{"id": k, "label": n} for k, n in CATEGORIES], "plays": plays, "base": base,
            "formations": formations()}
