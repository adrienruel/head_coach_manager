"""
Le playbook que le joueur crée lui-même (Game/playbook_create.py), head coach ou coordinateur.

  quick    un système et sa version à lui : favoris, formations, habitudes (comme coach_book.born) et des tendances réglables ; le reste du livre du système reste ouvert
  scratch  uniquement ce qu'il a choisi (courses, passes, formations du catalogue) et ce qu'il a dessiné (formations et concepts)

Aucun bonus ni malus : un playbook ne change que ce qui est appelé. Il est rangé dans Teams/team_settings.json (« playbook_design ») avec le nom de son auteur,
et roster._with_playbook_choice le pose sur le coach qui le fait jouer (Coach.design).
"""
import json

from FootballEngine import schemes as SCH
from FootballEngine.playbook import FORMATIONS, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS, formation_allowed, run_family

OUT = 1e-6                      # un jeu ou une formation hors du playbook : jamais appelé s'il reste un autre choix (un poids nul ferait planter un tirage sans autre choix)
TENDENCIES = {"offense": ("run_pass", "pass_depth", "trick_plays", "tempo"), "defense": ("blitz", "man_zone")}
SITUATIONS = ("first_ten", "third_short", "third_long", "red_zone")          # situations où la part de passes se règle à part
MIN_RUNS, MIN_PASSES, MIN_DEPTH, MIN_FORMATIONS = 4, 8, 2, 3
MAX_FAVORITES, DRAWN_PLAYS = 12, 10


def run_families() -> dict:
    """{famille de course: (libellé, jeu de côté fort)} : un concept se choisit d'un bloc, des deux côtés."""
    out = {}
    for pid, play in RUN_PLAYS.items():
        if "custom" in pid or pid.startswith("my"):
            continue
        out.setdefault(run_family(pid), (play.name.replace(" (left)", "").replace(" (right)", ""), pid))
    return out


def concepts() -> dict:
    return {c.id: c for c in PASS_CONCEPTS.values() if "custom" not in c.id and not c.id.startswith("my")}


def _names(value, table, what) -> list:
    out = list(dict.fromkeys(str(v) for v in value or []))
    unknown = [v for v in out if v not in table]
    if unknown:
        raise ValueError(f"Unknown {what}: {', '.join(unknown[:3])}")
    return out


def _level(v) -> float:
    return max(0.0, min(100.0, float(v)))


def clean(side: str, d: dict) -> dict:
    """Définition normalisée d'un playbook, ou ValueError avec la raison. Les jeux dessinés (`own`) sont montés par le serveur, pas par le joueur."""
    schemes = SCH.OFFENSE_SCHEMES if side == "offense" else SCH.DEFENSE_SCHEMES
    if side not in TENDENCIES or d.get("mode") not in ("quick", "scratch") or d.get("scheme") not in schemes or not str(d.get("owner") or ""):
        raise ValueError("Invalid playbook.")
    if side == "defense" and d["mode"] != "quick":
        raise ValueError("A defensive playbook can only be built the quick way for now.")
    out = {"mode": d["mode"], "scheme": d["scheme"], "owner": str(d["owner"]),
           "tend": {k: _level(v) for k, v in (d.get("tend") or {}).items() if k in TENDENCIES[side]}}
    if side == "defense":
        from FootballEngine.playbook import BLITZES, COVERAGES
        out.update(fav=_names(d.get("fav"), COVERAGES, "coverage")[:3], blitz=_names(d.get("blitz"), BLITZES, "blitz")[:2],
                   forms=[], habits=_habits(d.get("habits"), side), own=[])
        return out
    runs, passes = run_families(), concepts()
    out["fav"] = _names(d.get("fav"), {**runs, **passes}, "favourite play")[:MAX_FAVORITES]
    out["habits"] = _habits(d.get("habits"), side)
    out["play_action"] = _level(d.get("play_action", 50))
    out["pass_by"] = {k: _level(v) for k, v in (d.get("pass_by") or {}).items() if k in SITUATIONS and v not in (None, "")}
    out["own"] = list(d.get("own") or [])
    if out["mode"] == "quick":
        out["forms"] = _names(d.get("forms"), FORMATIONS, "formation")[:3]
        return out
    out["runs"] = _names(d.get("runs"), runs, "run")
    out["concepts"] = _names(d.get("concepts"), passes, "pass concept")
    out["formations"] = {f: max(0.25, min(3.0, float(w))) for f, w in (d.get("formations") or {}).items() if f in FORMATIONS}
    out["my_formations"] = [str(n) for n in d.get("my_formations") or []]
    out["my_concepts"] = [str(n) for n in d.get("my_concepts") or []]
    out["forms"] = _names(d.get("forms"), out["formations"], "favourite formation")[:2]
    return out


def _habits(value, side) -> list:
    from FootballEngine import coach_book as CB
    table = CB.OFF_HABITS if side == "offense" else CB.DEF_HABITS
    from FootballEngine.playbook import COVERAGES
    known = {**run_families(), **concepts()} if side == "offense" else {**COVERAGES, "blitz": None}
    out = []
    for h in value or []:
        when, play = h.get("when"), str(h.get("play") or "")
        if not play:
            continue
        if side == "offense" and play in RUN_PLAYS:
            play = run_family(play)
        if when not in table or play not in known:
            raise ValueError("Unknown habit.")
        if all(x["when"] != when for x in out):
            out.append({"when": when, "play": play})
    return out[:3]


def missing(d: dict) -> list:
    """Ce qui manque à un playbook fait de zéro pour qu'on puisse jouer avec (liste vide : prêt)."""
    if d.get("mode") != "scratch":
        return []
    passes, out = concepts(), []
    n_runs = len(d["runs"])
    n_passes = len(d["concepts"]) + len(d["my_concepts"])
    if n_runs < MIN_RUNS:
        out.append(f"Pick at least {MIN_RUNS} runs ({n_runs} so far).")
    if n_passes < MIN_PASSES:
        out.append(f"Pick at least {MIN_PASSES} pass concepts ({n_passes} so far).")
    for depth in ("short", "intermediate"):
        have = sum(1 for c in d["concepts"] if passes[c].depth == depth)
        if have < MIN_DEPTH:
            out.append(f"Pick at least {MIN_DEPTH} {depth} pass concepts ({have} so far).")
    n_forms = len(d["formations"]) + len(d["my_formations"])
    if n_forms < MIN_FORMATIONS:
        out.append(f"Pick or draw at least {MIN_FORMATIONS} formations ({n_forms} so far).")
    if d["formations"] and not d["my_formations"]:
        for kind, label in (("run", "run"), ("pass", "pass")):
            if not any(formation_allowed(f, p, kind) for f in d["formations"] for p in OFF_PERSONNEL):
                out.append(f"None of your formations can {label} the ball.")
    return out


def offense_tables(design: dict, book: dict) -> dict:
    """Les tables du système telles que ce playbook les fait appeler (à la place de coach_book.offense)."""
    from FootballEngine import coach_book as CB
    hide = book.get("hide", 0.0)
    boost = lambda b: b * (1.0 - hide) + 0.35 * hide        # noqa: E731
    scheme = dict(SCH.offense_scheme(design["scheme"]))
    fav = set(book.get("fav", ()))
    if design["mode"] == "scratch":
        scheme["runs"] = {p: 1.0 if run_family(p) in design["runs"] else OUT for p in RUN_PLAYS}
        scheme["concepts"] = {c: 1.0 if c in design["concepts"] else OUT for c in PASS_CONCEPTS}
        scheme["formations"] = dict(design["formations"]) or {"shotgun": OUT}
        scheme["formation_other"] = OUT
    for kind, table in (("runs", RUN_PLAYS), ("concepts", PASS_CONCEPTS)):
        mine = {pid: SCH.play_weight(scheme, kind, pid) * boost(CB.FAV) for pid in table if (run_family(pid) if kind == "runs" else pid) in fav}
        scheme[kind] = {**scheme.get(kind, {}), **mine}
    if scheme.get("formations"):
        scheme["formations"] = {f: w * (boost(CB.FORM) if f in book.get("forms", ()) else 1.0) for f, w in scheme["formations"].items()}
    scheme["signature"] = [p for p in list(RUN_PLAYS) + list(PASS_CONCEPTS) if (run_family(p) if p in RUN_PLAYS else p) in fav]
    return scheme


def as_book(design: dict, quality: float) -> dict:
    """Le playbook au format de coach_book : ce que lisent l'appel des jeux, le camp, le film et le scouting."""
    from FootballEngine import coach_book as CB
    rare = lambda when: CB.RARE.get(when, 1.0)               # noqa: E731
    habits = [{"when": h["when"], "play": CB.sided(h["play"]) if h["play"] in run_families() else h["play"],
               "p": round((0.62 - 0.27 * quality) * rare(h["when"]), 2)} for h in design.get("habits", ())]
    book = {"fav": list(design.get("fav", ())), "forms": list(design.get("forms", ())), "habits": habits, "new": [], "own": list(design.get("own", ())), "design": design}
    if "blitz" in design:
        book["blitz"] = list(design["blitz"])
    return book


def build_drawn(team: str, design: dict) -> list:
    """Les jeux que vos dessins permettent : chaque concept dessiné (dans une de vos formations de préférence), et vos formations dessinées avec vos jeux.
    [{key, kind, name, play}] ; ValueError si un concept ou une formation dessinée ne sert à aucun jeu."""
    from FootballEngine import callsheet as CS, custom_concept as CC, custom_play as CP, team_settings as TS
    if design["mode"] != "scratch":
        return []
    cfg = TS.get(team)
    forms = {f["name"]: f for f in (cfg.get("custom_formations") or []) + (cfg.get("custom_procedures") or [])}
    gone = [n for n in design["my_formations"] if n not in forms] + [n for n in design["my_concepts"] if n not in {c["name"] for c in cfg.get("custom_concepts") or []}]
    if gone:
        raise ValueError(f"No longer in your drawings: {', '.join(gone)}")
    out, seen = [], set()

    def add(ref_concept, personnel, formation, key, name):
        cp = CS.concept_play(team, CS.make_ref(concept=ref_concept, personnel=personnel, formation=formation))
        if cp is None:
            return False
        play = CP.to_dict(cp)
        mark = json.dumps(play, sort_keys=True)
        if mark not in seen:
            seen.add(mark)
            out.append({"key": key or CC.concept_id(cp.concept), "kind": cp.kind, "name": name, "play": play})
        return True

    catalogue = design["fav"] + [p for p in design["runs"] + design["concepts"] if p not in design["fav"]]
    families = run_families()
    for name in design["my_formations"]:
        personnel, made = forms[name]["personnel"], 0
        limit = DRAWN_PLAYS if design["formations"] else len(catalogue)      # sans formation du catalogue, tout se joue dans les vôtres
        for kind_plays in ([p for p in catalogue if p in families], [p for p in catalogue if p not in families]):
            n = 0
            for p in kind_plays:
                if n >= max(1, limit // 2) and design["formations"]:
                    break
                pid = families[p][1] if p in families else p
                if add(CS.BOOK + pid, personnel, CS.PROCEDURE + name, p if p not in families else pid, f"{name}: {p}"):
                    n, made = n + 1, made + 1
        if not made:
            raise ValueError(f"None of your plays can be run from the formation \"{name}\".")
    ordered = [CS.PROCEDURE + n for n in design["my_formations"]] + list(design["formations"]) + [""]
    for name in design["my_concepts"]:
        for formation in ordered:
            people = [forms[formation[len(CS.PROCEDURE):]]["personnel"]] if formation.startswith(CS.PROCEDURE) else ["11", "12", "21", "10"]
            if any(add(name, p, formation, None, name) for p in people):
                break
        else:
            raise ValueError(f"The concept \"{name}\" fits none of your formations.")
    return out
