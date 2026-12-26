"""
Scouts (logique pure). Chaque équipe a UN scout dans son staff (poste "SCOUT" de Coaches/team_coaches.csv).

Un scout a une note d'évaluation (0-100) pour chacun des 11 postes (eval_QB ... eval_P) et une note d'évaluation du potentiel
(eval_potential). Elles fixent la précision des évaluations de l'équipe (voir Teams/scouting.py : niveau 1 à 6, plus il est haut,
plus l'erreur d'évaluation des joueurs est faible) : le niveau d'un poste vient de eval_<poste>, celui du potentiel de eval_potential.
"""
import numpy as np

POSITIONS = ["QB", "RB", "FB", "WR", "TE", "OL", "DL", "LB", "CB", "S", "K", "P", "LS"]
EVAL_COLUMNS = ["eval_" + p for p in POSITIONS]
ALL_EVAL = EVAL_COLUMNS + ["eval_potential"]
SCOUTS_PATH = "Coaches/scouts.csv"
DEFAULT_LEVEL = 3.0
ATTRIBUTE_CEILING = 95


def level(evaluation):
    """Note d'évaluation (0-100) -> niveau de scouting (1 = mauvais ... 6 = excellent)."""
    return float(1.0 + 5.0 * np.clip(float(evaluation), 0.0, 100.0) / 100.0)


def overall(scout):
    """Note globale d'un scout : moyenne des postes (70 %) et du potentiel (30 %)."""
    return float(0.7 * np.mean([float(scout[c]) for c in EVAL_COLUMNS]) + 0.3 * float(scout["eval_potential"]))


def team_levels(scout):
    """Ligne de Teams/team_scouts.csv pour un scout : {poste_catégorie: niveau, 'potential': niveau}. None = niveau par défaut."""
    out = {}
    for pos in POSITIONS:
        lv = level(scout[f"eval_{pos}"]) if scout is not None else DEFAULT_LEVEL
        for cat in ("physical", "technical", "mental"):
            out[f"{pos}_{cat}"] = round(lv, 2)
    out["potential"] = round(level(scout["eval_potential"]) if scout is not None else DEFAULT_LEVEL, 2)
    return out


PHYSIO_WEIGHTS = {"recovery": 0.35, "injury_prevention": 0.35, "cardio": 0.15, "team_chemistry": 0.15}
PHYSIOS_PATH = "Coaches/physios.csv"


def physio_overall(physio):
    """Note d'un physio : guérison et prévention des blessures d'abord, puis endurance et moral."""
    return float(sum(float(physio[k]) * w for k, w in PHYSIO_WEIGHTS.items()))


POT_COLUMNS = ["pot_" + c for c in ALL_EVAL]
FAVORITE_BONUS = 10                 # un scout est nettement meilleur au poste qu'il connaît le mieux
ALONE_RATE = 0.15                   # part de l'écart au potentiel comblée chaque année
DECLINE_AGE = 62


def _gap(age, rng):
    """Marge de progression d'un scout : grande chez un jeune, presque nulle après 55 ans."""
    if age <= 35:
        return float(rng.uniform(8, 22))
    if age <= 45:
        return float(rng.uniform(4, 14))
    if age <= 55:
        return float(rng.uniform(1, 8))
    return float(rng.uniform(0, 3))


def complete_evals(scout):
    """Scout d'avant un nouveau poste (ex. long snapper) : l'évaluation manquante vaut la moyenne de ses évaluations de poste existantes."""
    out = dict(scout)
    known = [float(out["eval_" + p]) for p in POSITIONS if "eval_" + p in out and out["eval_" + p] == out["eval_" + p]]
    base = round(sum(known) / len(known)) if known else 50
    for p in POSITIONS:
        v = out.get("eval_" + p)
        if v is None or v != v:
            out["eval_" + p] = int(base)
    return out


def add_potentials(scout, rng):
    """Ajoute les potentiels (un par évaluation) et le poste favori (la meilleure évaluation) à un scout (dict)."""
    out = complete_evals(scout)
    scout = out
    for col in ALL_EVAL:
        old = out.get("pot_" + col)
        if old is not None and old == old:                  # potentiel déjà connu : on le garde (seuls les nouveaux postes en reçoivent un)
            continue
        out["pot_" + col] = int(min(ATTRIBUTE_CEILING, round(float(scout[col]) + _gap(int(scout["age"]), rng))))
    out["specialty"] = max(POSITIONS, key=lambda p: float(scout["eval_" + p]))
    return out


def generate_scout(rng, name, scout_id, motivations=("money", "winning", "fit", "security")):
    """Un scout : talent général, poste favori, flair pour le potentiel ; il progresse vers ses potentiels."""
    age = int(rng.integers(28, 70))
    general = float(rng.normal(58, 12)) + 0.1 * (age - 45)
    out = {"coach_id": scout_id, "name": name, "age": age, "position": "SCOUT", "secondary position": "", "scheme": "Scout"}
    favorite = str(rng.choice([p for p in POSITIONS if p != "FB"]))          # le fullback n'est la spÃ©cialitÃ© de personne : on le juge comme un running back
    for pos in POSITIONS:
        out["eval_" + pos] = int(np.clip(round(general + rng.normal(0, 8) + (FAVORITE_BONUS if pos == favorite else 0)), 25, ATTRIBUTE_CEILING))
    out["eval_FB"] = out["eval_RB"]
    out["eval_potential"] = int(np.clip(round(0.6 * general + 0.4 * 55 + rng.normal(0, 13)), 25, ATTRIBUTE_CEILING))
    out["motivation"] = str(rng.choice(list(motivations), p=[0.30, 0.30, 0.20, 0.20]))
    out["played_pro"] = bool(rng.random() < 0.3)
    out["former_player_id"] = ""
    return add_potentials(out, rng)


def progress(scout, rng):
    """Évolution annuelle : chaque évaluation se rapproche de son potentiel (de plus en plus lentement près du plafond) ; recul après 62 ans."""
    out = complete_evals(scout)
    age = int(scout["age"])
    if any(("pot_" + c) not in out or out["pot_" + c] != out["pot_" + c] for c in ALL_EVAL):
        out = add_potentials(out, rng)
    for col in ALL_EVAL:
        cur, pot = float(out[col]), float(out["pot_" + col])
        gain = max(0.0, pot - cur) * ALONE_RATE * float(rng.uniform(0.5, 1.5)) * float(np.clip((96 - cur) / 25.0, 0.15, 1.0))
        value = cur + int(gain) + (1 if rng.random() < gain - int(gain) else 0)
        if age >= DECLINE_AGE:
            value -= int(rng.integers(0, 3))
        out[col] = int(np.clip(value, 20, max(pot, cur)))
    return out


def upgrade_frame(df):
    """Anciens scouts : ajoute potentiels et poste favori (reproductible : graine = identifiant). Idempotent."""
    import zlib
    if "specialty" in df.columns and all(c in df.columns for c in POT_COLUMNS):
        return df
    rows = [add_potentials(r, np.random.default_rng(zlib.crc32(("scout-pot" + str(r["coach_id"])).encode()))) for r in df.to_dict("records")]
    return __import__("pandas").DataFrame(rows)


def needs_score(scout, needs):
    """Note moyenne d'un scout aux postes où l'équipe a un besoin (Heavy Need compte double) ; sa note globale si aucun besoin."""
    weights = {pos: (2.0 if needs.get(pos) == "Heavy Need" else 1.0) for pos in POSITIONS if needs.get(pos) in ("Heavy Need", "Need")}
    if not weights:
        return overall(scout)
    return float(sum(float(scout["eval_" + p]) * w for p, w in weights.items()) / sum(weights.values()))
