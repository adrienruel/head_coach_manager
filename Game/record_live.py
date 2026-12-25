"""
Record Watch pendant un match en 3D : on suit, action par action, ce qui peut tomber (Game/record_watch.py dit quoi).

Les chiffres viennent des actions elles-mêmes, comptées comme le moteur les compte (Tests/test_record_watch.py le vérifie) : un record annoncé est vraiment dans les statistiques à cet instant.
Chaque action montrée porte ce qu'elle change : `hit`, ce qui vient de tomber, et `near`, l'objectif qui peut tomber dans la série qui suit (un seul, le plus important). L'écran ne les montre
qu'une fois l'action terminée. Rien ici ne touche au match.
"""
from FootballEngine.events import caught
from Game import memories, record_watch as R

REACH = {"pass_yds": 45, "rec_yds": 45, "rush_yds": 30}                        # à portée d'une action ; les autres statistiques avancent de un
OFFENSE = {"pass_yds", "pass_td", "rush_yds", "rush_td", "rec_yds", "rec", "rec_td", "fgm", "td"}
RED = {"pass_td": 70, "rush_td": 80, "rec_td": 70, "td": 75, "fgm": 55}        # un touchdown se guette près de l'en-but, un field goal à partir de cette ligne


def credits(e):
    """Ce que l'action ajoute aux statistiques : [(joueur {id, name, position}, équipe, {stat: valeur})], comme Game._bump dans le moteur."""
    P, off, de, y = e.players or {}, e.situation.offense, e.situation.defense, e.yards
    out, td = [], bool(e.touchdown and not e.turnover)
    if e.type == "field_goal" and e.result == "good" and P.get("kicker"):
        out.append((P["kicker"], off, {"fgm": 1}))
    elif e.type == "sack" and P.get("defender"):
        out.append((P["defender"], de, {"sacks": 1}))
    elif e.type == "pass" and caught(e):
        out += [(P.get("qb"), off, {"pass_yds": y, "pass_td": int(td)}), (P.get("target"), off, {"rec": 1, "rec_yds": y, "rec_td": int(td), "td": int(td)})]
    elif e.type == "pass" and e.result == "interception" and P.get("defender"):
        out.append((P["defender"], de, {"ints": 1}))
    elif e.type == "run" or e.result == "scramble":
        out.append((P.get("carrier") or P.get("qb"), off, {"rush_yds": y, "rush_td": int(td), "td": int(td)}))
    return [(p, t, d) for p, t, d in out if p]


class Live:
    def __init__(self, save, home, away, week):
        self.items = memories.safe(R.for_game, save, home, away, week) or []
        self.games = memories.safe(R.game_marks, save, home, away) or []
        self.seen, self.today, self.who, self.done = 0, {}, {}, []            # actions comptées, {(joueur, stat): total du match}, {joueur: (nom, équipe, poste)}, ce qui est tombé
        self.views = {}

    @property
    def on(self):
        return bool(self.items or self.games)

    def value(self, m):
        return (m["cur"] if m["kind"] != "game" else 0) + self.today.get((m["id"], m["col"]), 0)

    def play(self, events, e):
        """Ce que l'action `e` change : {hit: [...], near: {...} ou None}. Les actions sont comptées une fois, dans l'ordre."""
        for x in events[self.seen:]:
            if e.play_id < x.play_id:
                break
            self.seen += 1
            self.views[x.play_id] = {"hit": self._count(x), "near": self._near(x)}
        return self.views.get(e.play_id)

    def _count(self, e):
        hit = []
        for p, team, d in credits(e):
            pid = str(p["id"])
            self.who[pid] = (memories.nice(p["name"]), team, p["position"])
            for col, v in d.items():
                if not v:
                    continue
                old = self.today.get((pid, col), 0)
                self.today[pid, col] = old + v
                for m in self.items:
                    if m["id"] == pid and m["col"] == col and not m.get("hit") and m["cur"] + old + v >= m["target"]:
                        m["hit"] = True
                        hit.append(self._told(m, m["cur"] + old + v))
                for g in self.games:
                    if g["col"] == col and not g.get("hit") and (g["scope"] == "league" or g["team"] == team) and old + v >= g["target"]:
                        g["hit"] = True
                        hit.append(self._told({**g, "kind": "game", "id": pid, "name": self.who[pid][0], "team": team, "pos": p["position"], "big": g["scope"] == "league"}, old + v))
        hit.sort(key=lambda h: -h["w"])
        self.done += hit
        return hit[:1]                                                         # un seul bandeau ; les autres sont dans le résumé du match

    def _told(self, m, value):
        noun = R.STATS[m["col"]]
        if m["kind"] == "game":
            title, text = f"{'League' if m['scope'] == 'league' else m['team'] + ' franchise'} record", f"{value:,} {noun} in one game"
        elif m["scope"] == "mark":
            title, text = "Milestone", f"{m['target']:,} {'career ' if m['kind'] == 'career' else ''}{noun}" + ("" if m["kind"] == "career" else " this season")
        else:
            title, text = f"{'League' if m['scope'] == 'league' else m['team'] + ' franchise'} record", f"{value:,} {noun} {'in a career' if m['kind'] == 'career' else 'in a season'}"
        w = 90 + 10 * (m["scope"] == "league") if m["kind"] == "game" else m["w"]
        return {"id": m["id"], "name": m["name"], "team": m["team"], "pos": m["pos"], "title": title, "text": text, "old": m.get("holder", ""), "gold": m["scope"] != "mark" or bool(m.get("big")), "w": w}

    def _near(self, e):
        """L'objectif qui peut tomber dans la série qui suit cette action."""
        s = e.next_situation
        if s is None:
            return None
        togo, best = 100 - s.yard_line, None
        for m in self.items + self._game_items():
            if m.get("hit") or (m["team"] == s.offense) != (m["col"] in OFFENSE):
                continue
            left = m["target"] - self.value(m)
            if left <= 0 or left > min(REACH.get(m["col"], 1), togo if m["col"] in REACH else 1) or s.yard_line < RED.get(m["col"], 0):
                continue
            if best is None or m["w"] > best[0]["w"]:
                best = (m, left)
        if best is None:
            return None
        m, left = best
        what = {"league": "League record", "team": "Franchise record", "mark": f"{m['target']:,}" + (" career" if m["kind"] == "career" else "")}[m["scope"]]
        return {"id": m["id"], "name": m["name"], "team": m["team"], "value": self.value(m), "left": left, "what": what + (" (one game)" if m["kind"] == "game" else ""), "noun": R.STATS[m["col"]]}

    def _game_items(self):
        out = []
        for g in self.games:
            if g.get("hit"):
                continue
            for (pid, col), v in self.today.items():
                name, team, pos = self.who[pid]
                if col == g["col"] and v and (g["scope"] == "league" or team == g["team"]):
                    out.append({**g, "kind": "game", "id": pid, "name": name, "team": team, "pos": pos, "w": 92 if g["scope"] == "league" else 65})
        return out

    def recap(self, team):
        """Fin du match : ce qui est tombé, et ce qui a manqué de peu (vos joueurs, et les records de la ligue)."""
        out = [{"done": True, "name": h["name"], "team": h["team"], "text": f"{h['title']}: {h['text']}"} for h in self.done if h["gold"] or h["team"] == team]
        names = {h["id"] for h in self.done}
        for m in self.items:
            left = m["target"] - self.value(m)
            if not m.get("hit") and m["id"] not in names and (m["team"] == team or m["scope"] == "league") and 0 < left <= max(1.0, 0.6 * m["avg"]):
                names.add(m["id"])
                out.append({"done": False, "name": m["name"], "team": m["team"], "text": f"{left:,} {R.ONE[m['col']] if left == 1 else R.STATS[m['col']]} from {R._name_of(m)}"})
        return out[:5]

    def watch(self):
        """Avant le match : {joueur: phrase} pour la carte des joueurs à suivre, le plus fort par joueur."""
        out = {}
        for m in self.items:
            out.setdefault(m["id"], {"text": m["text"], "w": m["w"], "team": m["team"], "holder": m["holder"]})
        return out
