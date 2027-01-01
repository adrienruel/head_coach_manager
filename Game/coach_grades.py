"""
Lettres des coachs, scouts et physios : une note par rapport à ceux qui font le même métier dans la ligue, pas une note absolue.

Les attributs des coachs en poste montent vite (un coordinateur médian a 85 en play calling) : avec une échelle fixe tout le monde avait des A. La lettre dit maintenant où il se
situe parmi les coachs en poste du même groupe (head coachs ; coordinateurs offensifs et défensifs ; coachs de poste et équipes spéciales ; scouts ; physios) : la moitié de la ligue est
à B- ou mieux, un coach sur cinq a un A, un sur vingt un A+. Affichage seulement : aucun calcul du jeu ne lit ces lettres, et la valeur exacte reste dans l'infobulle.
"""
from bisect import bisect_left, bisect_right

from Coaches import coach_model as M

# (part de la ligue derrière lui, lettre)
CURVE = ((0.95, "A+"), (0.88, "A"), (0.80, "A-"), (0.68, "B+"), (0.57, "B"), (0.45, "B-"), (0.32, "C+"), (0.20, "C"), (0.08, "C-"), (0.0, "D"))
FIXED = ((90, "A+"), (85, "A"), (80, "A-"), (75, "B+"), (70, "B"), (65, "B-"), (60, "C+"), (55, "C"), (50, "C-"), (0, "D"))      # trop peu de monde pour comparer
MIN_GROUP = 12
GROUP = {"HC": "HC", "OC": "COORD", "DC": "COORD", "SCOUT": "SCOUT", "PHYSIO": "PHYSIO"}          # le reste : coachs de poste
COACH_ATTRS = ("team_chemistry", "play_calling", "gameplanning", "discipline", "teaching", "player_developpement")
PHYSIO_ATTRS = ("recovery", "injury_prevention", "cardio", "team_chemistry")


def group_of(role: str) -> str:
    return GROUP.get(role, "POSITION")


def _number(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return None if v != v else v


class Curve:
    """L'échelle de la ligue à un instant donné : les valeurs triées de chaque groupe, par attribut (« rating » : la note au poste)."""

    def __init__(self, coaches, team_coaches):
        self.by_id = {c["coach_id"]: c for c in coaches.to_dict("records")}
        self.staff = [(r["Coach"], r["Position"]) for r in team_coaches.to_dict("records") if r["Coach"] in self.by_id]
        self.values, self.ready = {}, set()

    def _fill(self, group):
        """Un métier n'est compté que si on en a besoin."""
        self.ready.add(group)
        for cid, role in self.staff:
            if group_of(role) != group:
                continue
            c = self.by_id[cid]
            sec = c.get("secondary position")
            self._add(group, "rating", M.fit_rating(c, role, c["position"], sec if isinstance(sec, str) else ""))
            if group == "SCOUT":
                for k, v in c.items():
                    if str(k).startswith("eval_"):
                        self._add(group, "potential" if k == "eval_potential" else "eval", v)
            else:
                for a in PHYSIO_ATTRS if group == "PHYSIO" else COACH_ATTRS:
                    self._add(group, a, c.get(a))
        for (g, _), v in self.values.items():
            if g == group:
                v.sort()

    def _add(self, group, key, value):
        value = _number(value)
        if value is not None:
            self.values.setdefault((group, key), []).append(value)

    def letter(self, role: str, key: str, value) -> str:
        value = _number(value)
        if value is None:
            return "D"
        group = group_of(role)
        if group not in self.ready:
            self._fill(group)
        pool = self.values.get((group, key)) or ()
        if len(pool) < MIN_GROUP:
            return next(name for low, name in FIXED if value >= low or low == 0)
        share = (bisect_left(pool, value) + bisect_right(pool, value)) / 2.0 / len(pool)          # à égalité, au milieu des siens
        return next(name for low, name in CURVE if share >= low)

    def mark(self, row: dict, role: str) -> dict:
        """Ajoute `letters` à une fiche de coach (Game/staff.py, Game/coach_hiring.py)."""
        out = {"rating": self.letter(role, "rating", row.get("rating"))}
        if "evals" in row:
            out["evals"] = {p: self.letter(role, "eval", v) for p, v in row["evals"].items()}
            out["ceilings"] = {p: self.letter(role, "eval", v) for p, v in (row.get("ceilings") or {}).items()}
            out["eval_potential"] = self.letter(role, "potential", row.get("eval_potential"))
        elif "physio" in row:
            out["physio"] = {a: self.letter(role, a, row["physio"].get(a)) for a in PHYSIO_ATTRS}
        elif "attrs" in row:
            out["attrs"] = {a: self.letter(role, a, v) for a, v in row["attrs"].items()}
            out["potentials"] = {a: self.letter(role, a, v) for a, v in row["potentials"].items()}
        row["letters"] = out
        return row
