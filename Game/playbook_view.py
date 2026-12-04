"""
Playbook de votre équipe : les 25 jeux offensifs avec leur schéma (formation, routes, couloir de course), la maîtrise moyenne de
l'effectif, la base offense et l'adéquation face aux couvertures. Les schémas viennent de FootballEngine/geometry.py : ce qui est
dessiné est exactement ce que le moteur 2D fait jouer (mêmes alignements, mêmes routes).
"""
from types import SimpleNamespace

from FootballEngine import geometry as G
from FootballEngine.playbook import OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS
from Game import playbook_learning as PL

CATEGORIES = [("run", "Courses"), ("pass_short", "Passes courtes"), ("pass_intermediate", "Passes intermédiaires"),
              ("pass_deep", "Passes longues"), ("play_action", "Play action")]
COVERS = ("cover_1", "cover_2", "cover_3", "cover_4", "man")
COVER_LABEL = {"cover_1": "Cover 1", "cover_2": "Cover 2", "cover_3": "Cover 3", "cover_4": "Cover 4", "man": "Man"}
NOTES = {
    "draw": "Fausse passe puis remise : fonctionne contre les nickel / dime et le blitz.",
    "qb_sneak": "Le QB plonge : 1 à 3 yards, idéal pour une 4e et 1.",
    "counter_left": "Le guard tire : bonne contre le blitz et les 3-4.", "counter_right": "Le guard tire : bonne contre le blitz et les 3-4.",
    "screen": "Passe de dégagement derrière la ligne, les OL ouvrent le couloir : la parade au blitz.",
    "pa_post": "Fausse remise puis post profond : profite d'une course qui marche.",
    "pa_boot": "Fausse remise, bootleg et crossers : le QB sort de la poche.",
}


def _stub(n):
    return [SimpleNamespace() for _ in range(n)]


def _formation(play_id, is_run):
    """Personnel et formation d'attaque servant au schéma."""
    if is_run:
        return ("21" if play_id == "qb_sneak" or play_id.startswith(("inside", "counter")) else "11"), "under_center"
    if play_id in ("pa_post", "pa_boot"):
        return "11", "under_center"
    return "11", "shotgun"


def _points(slots, to_screen):
    return [{"label": s.label, "group": s.group, "x": round(to_screen(s)[0], 1), "y": round(to_screen(s)[1], 1)} for s in slots]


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
        carrier = next((s for s in slots if s.label == ("QB" if run.carrier == "QB" else "RB")), None)
        aim_y, width = G.run_aim(play_id, by)
        if carrier:
            if play_id == "qb_sneak":
                pts = [(carrier.y, 3.0)]
            elif play_id.startswith("outside"):
                pts = [(carrier.y + (aim_y - carrier.y) * 0.7, -1.5), (aim_y, 3.0), (aim_y + (3 if aim_y > by else -3), 9.0)]
            elif play_id.startswith("counter"):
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
    return {"personnel": code, "formation": form, "players": players, "routes": routes}


def category(play_id):
    if play_id in RUN_PLAYS:
        return "run"
    if play_id in ("pa_post", "pa_boot"):
        return "play_action"
    return "pass_" + PASS_CONCEPTS[play_id].depth


def view(save):
    team = save.get("team")
    players = PL.offense_players()
    mine = players[players["team"] == team]
    book = PL.Book(players)
    base = PL.load_base().get(team) or PL.ai_base_offense(team)
    plays = []
    for pid in PL.OFF_PLAYS:
        is_run = pid in RUN_PLAYS
        item = {"id": pid, "label": PL.play_label(pid), "kind": "run" if is_run else "pass", "category": category(pid), "base": pid in base,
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
        plays.append(item)
    return {"team": team, "categories": [{"id": k, "label": n} for k, n in CATEGORIES], "plays": plays, "base": base}
