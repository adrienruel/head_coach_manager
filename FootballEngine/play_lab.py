"""
Banc de test d'un jeu, joué bien travaillé par l'attaque (moteur 2D). Deux questions :

    mauvais   : contre une défense qui ne l'a pas préparé (appel au hasard, aucun tag, maîtrise faible), il ne rapporte rien ;
    trop fort : contre une défense qui l'attend (meilleure couverture et blitz, tags justes, maîtrise complète), il rapporte encore.
                L'attaque garde le choix de sa protection : la défense cherche l'appel qui limite le plus le jeu avec la meilleure.

Valeur = yards par action, une interception ou un fumble perdu comptant -45. Les effectifs sont tirés au hasard dans la ligue : on juge le
jeu, pas les joueurs de celui qui l'a dessiné. On prévient, rien n'est bloqué.

    python -m FootballEngine.play_lab matchups [tirages]     # rejoue la matrice passe x couverture : tags, choix de l'IA et pass_matrix.html (environ 15 minutes à 500)
    python -m FootballEngine.play_lab [tirages]        # note tous les jeux joués en 2D (environ 12 minutes sur 2 coeurs à 360)
"""
import json
import os
import random
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Dict, List, Optional

from FootballEngine import assignments as AS, custom_play as CP, knowledge as KN, plays2d, resolve as R, roster, schemes as SCH
from FootballEngine.playbook import (BLITZES, COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS, formation_allowed)

CALLS = [(c, b) for c in COVERAGES for b in ("none", "lb", "db", "all_out")]
TURNOVER = 45.0
READY = 70.0                         # matrice et étiquettes : une défense qui connaît son appel, face à un jeu bien su
WORKED, UNWORKED = 100.0, 30.0        # maîtrise d'un jeu bien travaillé / jamais travaillé
COV_MIX = {"cover_3": 0.3, "cover_1": 0.2, "cover_2": 0.15, "cover_4": 0.15, "man": 0.07, "cover_6": 0.08, "two_man": 0.05}
BLITZ_MIX = {"none": 0.75, "lb": 0.14, "db": 0.08, "all_out": 0.03}
# seuils (recalés le 23 décembre 2026 sur les jeux du livre, données propres, 180 tirages, après les calibrations du moteur 2D) :
# mauvais = moins de la moitié du jeu médian contre une défense non préparée (passes : médiane 8,6 ; courses 5,5) ;
# trop fort = nettement (20 %) au-dessus du 9e décile des jeux contre une défense qui les attend, tags compris (passes : médiane 2,8, 9e décile 6,2, max 7,6 ;
# courses : médiane 0,5, 9e décile 2,05, max 4,1). Refaire la mesure quand le moteur bouge : python -m FootballEngine.play_lab 180
BAD = {"pass": 4.3, "run": 2.8}
TOO_STRONG = {"pass": 7.5, "run": 2.5}


def protections(call) -> tuple:
    """Ce que l'attaque peut choisir contre cet appel : protection normale, ou renforcée si la défense blitze."""
    return (None, "blitz_beater") if call[1] != "none" else (None,)


def _look(play: str):
    """Formation et personnel dans lesquels le jeu est testé : sa formation de prédilection, sinon le shotgun / sous le centre."""
    kind = "run" if play in RUN_PLAYS else "pass"
    default = "shotgun" if kind == "pass" or RUN_PLAYS[play].carrier == "QB" or RUN_PLAYS[play].rpo else "under_center"
    home_code, home_form = SCH.PLAY_HOME.get(play, ("11", default))
    for form in (home_form, default, "i_form"):
        for code in (home_code, "11", "21", "12", "10", "22"):
            enough = kind == "pass" or OFF_PERSONNEL[code].rb >= RUN_PLAYS[play].min_rb
            if enough and formation_allowed(form, code, kind):
                return form, code
    raise ValueError(f"no formation for {play}")


def _drill(off, dfn, play: str, defense_mastery: float):
    """Attaque qui maîtrise le jeu ; défense à la maîtrise donnée (mêmes points d'exécution qu'en match, Game._play_adjust)."""
    for p in off.everyone():
        keys = [play] + AS.skills_for(p.position, play)
        p.mastery = {**p.mastery, **{k: WORKED for k in keys}}             # copie : le dictionnaire est partagé avec le cache de la ligue
        p.play_adj = KN.exec_points(WORKED, KN.NEUTRAL_OFFENSE)
    for p in dfn.everyone():
        p.play_adj = KN.exec_points(defense_mastery)


def sample(play: str, call, n: int, seed: int = 0, tags=(None, None), drill: Optional[float] = None,
           custom: Optional[CP.CustomPlay] = None, off_tag: Optional[str] = None) -> List[float]:
    """
    Valeur de `n` actions du jeu contre un appel défensif (couverture, blitz) et ses tags (course / passe, précision).
    `drill` : attaque qui maîtrise le jeu et maîtrise de la défense ; None : maîtrises telles que dans la ligue.
    `custom` : version personnalisée du jeu (sa formation et ses tracés).
    `off_tag` : tag offensif annoncé (passes seulement : une course n'en porte pas).
    """
    cov, blitz = COVERAGES[call[0]], BLITZES[call[1]]
    kind = "run" if play in RUN_PLAYS else "pass"
    layout = {}
    motion = custom.motion if custom is not None else None
    concept, key, run_play = PASS_CONCEPTS.get(play), play, RUN_PLAYS.get(play)
    if custom is None:
        form, code = _look(play)
    else:
        built = CP.build(custom)
        if not built.legal or custom.play != play:
            raise ValueError(f"illegal custom play: {built.errors}")
        form, code = custom.snap, custom.personnel
        layout = {"spots": built.spots, "start": built.start, **({} if kind == "run" else {"routes": built.routes})}
        if kind == "pass" and built.boot_side:
            layout["boot_side"] = built.boot_side
        if built.concept:
            concept, run_play, key = built.concept, built.concept, built.concept.id
    roster.load_team("Patriots")
    teams = sorted(roster._LEAGUE["teams"])
    out = []
    for i in range(seed, seed + n):
        pick = random.Random(i)
        h, a = pick.sample(teams, 2)
        th, ta = roster.load_team(h).fresh(), roster.load_team(a).fresh()
        off = R.build_off_unit(th, OFF_PERSONNEL[code], kind)
        dfn = R.build_def_unit(ta, DEF_PERSONNEL["nickel" if code in ("11", "10") else "4-3"])
        press = cov.family == "man" and pick.random() < 0.4
        los = pick.randint(15, 75)
        rng = random.Random(i * 7919 + 1)
        if drill is not None:
            _drill(off, dfn, key, drill)
        if kind == "run":
            res = plays2d.run_2d(off, dfn, run_play, cov, tags, th.oc.play_calling, ta.dc.gameplanning, rng,
                                 formation=form, blitz=blitz, los=los, record=False, press=press,
                                 motion=motion, motion_key=str(i), **layout)
            lost = res.fumble_lost
        else:
            res = plays2d.pass_2d(off, dfn, concept, cov, blitz, off_tag, tags, th.oc.play_calling, ta.dc.gameplanning, rng,
                                  100 - los, formation=form, press=press, record=False, motion=motion, motion_key=str(i), **layout)
            lost = res.kind == "interception"
        out.append(-TURNOVER if lost else min(res.yards, 100 - los))
    return out


def _mean(v):
    return sum(v) / len(v)


def supported() -> List[str]:
    return sorted(p for p in plays2d.RUN_PLAYS_2D if p in RUN_PLAYS) + sorted(p for p in plays2d.PASS_CONCEPTS_2D if p in PASS_CONCEPTS)


# ----------------------------------------------------------------------------- barème : mauvais / trop fort
def _random_call(i: int):
    pick = random.Random(i * 31 + 7)
    cov = pick.choices(list(COV_MIX), list(COV_MIX.values()))[0]
    return cov, pick.choices(list(BLITZ_MIX), list(BLITZ_MIX.values()))[0]


def unprepared(play: str, n: int = 200, custom=None) -> float:
    """Jeu bien travaillé contre une défense qui ne l'a pas préparé : appel au hasard, aucun tag, maîtrise faible."""
    return _mean([sample(play, _random_call(i), 1, seed=i, drill=UNWORKED, custom=custom)[0] for i in range(n)])


def _best_tag(play: str, call, n: int, seed: int, tags, custom, kind: str):
    """(tag offensif, valeur) : l'attaque annonce le tag qui rapporte le plus contre cet appel ; une course n'en porte pas."""
    if kind == "run":
        return None, _mean(sample(play, call, n, seed=seed, tags=tags, drill=WORKED, custom=custom))
    scored = {t: _mean(sample(play, call, n, seed=seed, tags=tags, drill=WORKED, custom=custom, off_tag=t)) for t in protections(call)}
    best = max(scored, key=scored.get)
    return best, scored[best]


def prepared(play: str, n: int = 200, held: int = 100_000, custom=None) -> Dict:
    """Jeu bien travaillé contre une défense qui l'attend : meilleure couverture et blitz, tags justes s'ils l'aident, maîtrise complète."""
    kind = "run" if play in RUN_PLAYS else "pass"
    own = CP.build(custom).concept if custom is not None and custom.concept else None
    detail = (own or RUN_PLAYS[play]).gap if kind == "run" else (own or PASS_CONCEPTS[play]).depth
    right = (kind, detail)
    # recherche en deux temps : avec peu de tirages par appel, la vraie meilleure réponse passe souvent inaperçue (vu sur dagger : 7 yards d'écart)
    # premier tour : protection normale ; second tour : l'attaque choisit la meilleure contre chaque finaliste
    first = lambda c: None      # noqa: E731
    rough = {c: _mean(sample(play, c, max(1, n // 6), tags=right, drill=WORKED, custom=custom, off_tag=first(c))) for c in CALLS}
    finalists = sorted(rough, key=rough.get)[:5]
    close = {c: _best_tag(play, c, n, 40_000, right, custom, kind)[1] for c in finalists}
    call = min(close, key=close.get)
    off_tag = _best_tag(play, call, n, 40_000, right, custom, kind)[0]
    options = ((None, None), (kind, None), right)          # contre un écran, annoncer « passe » se paie : la défense choisit
    tags = min(options, key=lambda t: _mean(sample(play, call, n, seed=60_000, tags=t, drill=WORKED, custom=custom, off_tag=off_tag)))
    return {"value": _mean(sample(play, call, n, seed=held, tags=tags, drill=WORKED, custom=custom, off_tag=off_tag)),
            "call": call, "tags": tags, "off_tag": off_tag}


def verdict(kind: str, unprepared_value: float, prepared_value: float) -> str:
    """« too_strong », « bad » ou « ok »."""
    if prepared_value > TOO_STRONG[kind]:
        return "too_strong"
    return "bad" if unprepared_value < BAD[kind] else "ok"


def grade(play: str, n: int = 360, custom=None) -> Dict:
    kind = "run" if play in RUN_PLAYS else "pass"
    weak, ready = unprepared(play, n, custom), prepared(play, n, custom=custom)
    return {"play": play, "kind": kind, "unprepared": weak, **ready, "verdict": verdict(kind, weak, ready["value"])}


def _grade(args):
    return grade(*args)


def grade_all(n: int = 360, plays: Optional[List[str]] = None) -> List[Dict]:
    with ProcessPoolExecutor() as pool:
        return list(pool.map(_grade, [(p, n) for p in plays or supported()]))


def check(custom: CP.CustomPlay, n: int = 360) -> Dict:
    """Jeu personnalisé contre son jeu de base ; `alert` si la version du joueur est trop forte (on prévient, rien n'est bloqué)."""
    new = grade(custom.play, n, custom)
    return {"base": grade(custom.play, n), "custom": new, "profile": profile(custom.play, n, custom),
            "alert": new["verdict"] == "too_strong"}


# ----------------------------------------------------------------------------- étiquettes : contre quoi le jeu est bon
# Le jeu est joué contre chaque couverture et deux blitz. Une couverture se juge par rapport à ce que le jeu fait d'habitude ET à ce que toutes les passes du
# livre font contre elle (`usual` : une couverture qui donne deux yards de plus à tout le monde n'est pas « battue » par ce jeu-là).
# L'étiquette dit ce que le terrain a montré : elle range les jeux et aide l'IA à choisir, elle ne change rien à l'action.
MATCHUP_CALLS = tuple((c, "none") for c in COVERAGES) + (("cover_3", "lb"), ("cover_1", "db"))
MATCHUP_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pass_matchups.json")
LONG, LOSS = 25.0, -20.0        # un seul long touchdown ou une seule interception ne fait pas une étiquette
TAG_MIN_GAIN = 1.0              # yards par action : seuil d'une étiquette (en plus de 1,5 écart-type du tirage)
TAG_MAX_EACH = 2                # au plus 2 « beater » et 2 « faible contre » par jeu : un jeu étiqueté partout ne dit plus rien


def _sd(v):
    m = _mean(v)
    return (sum((x - m) ** 2 for x in v) / max(1, len(v) - 1)) ** 0.5


def _short(v):
    return [max(LOSS, min(LONG, x)) for x in v]


def usual() -> Dict[str, float]:
    """Yards que chaque couverture (et le blitz) donne en plus ou en moins à l'ensemble des passes du livre."""
    from FootballEngine.playbook import PASS_MATCHUPS
    return PASS_MATCHUPS.get("usual", {})


def profile(play: str, n: int = 360, custom=None) -> Dict:
    """
    Contre quoi le jeu est bon : yards contre chaque couverture sans blitz et contre le blitz. Une cible est « beater » si le jeu y rapporte nettement plus que
    d'habitude, « weak » si nettement moins. Une course n'est jugée que contre le blitz : la couverture change peu son tracé.
    """
    kind = "run" if play in RUN_PLAYS else "pass"
    each = max(30, n // 2)
    run = lambda call: _short(sample(play, call, each, seed=70_000, drill=READY, custom=custom))
    by = {c: run((c, "none")) for c in COVERAGES} if kind == "pass" else {"cover_3": run(("cover_3", "none"))}
    mean, ref = _mean([_mean(v) for v in by.values()]), usual() if kind == "pass" else {}
    by["blitz"] = [x for call in MATCHUP_CALLS[-2:] for x in run(call)]
    rows = []
    for k, v in by.items():
        gap, se = _mean(v) - mean - ref.get(k, 0.0), _sd(v) / len(v) ** 0.5
        if (kind == "pass" or k == "blitz") and abs(gap) >= max(TAG_MIN_GAIN, 1.5 * se):
            rows.append({"tag": f"{k}_beater", "against": k, "gain": gap, "kind": "beater" if gap > 0 else "weak"})
    rows.sort(key=lambda r: -abs(r["gain"]))
    return {"play": play, "mean": mean, "values": {k: _mean(v) for k, v in by.items()},
            "tags": [r for r in rows if r["kind"] == "beater"][:TAG_MAX_EACH] + [r for r in rows if r["kind"] == "weak"][:TAG_MAX_EACH]}


def labels(play: str, custom=None, n: int = 300) -> List[str]:
    """Étiquettes d'un jeu : les défenses qu'il bat, la meilleure d'abord."""
    return [t["against"] for t in profile(play, n, custom)["tags"] if t["kind"] == "beater"]


def _matchup(args):
    play, call, n = args
    return play, call, _mean(_short(sample(play, call, n, seed=5000, drill=READY)))


def measure_book(n: int = 500, path: str = MATCHUP_FILE) -> Dict:
    """Rejoue toutes les passes du livre contre toutes les défenses et écrit `pass_matchups.json` : à refaire quand le moteur ou un tracé change."""
    plays = [p for p in supported() if p in PASS_CONCEPTS]
    with ProcessPoolExecutor() as pool:
        got = {(p, c): v for p, c, v in pool.map(_matchup, [(p, c, n) for p in plays for c in MATCHUP_CALLS])}
    return write_book(got, path)


def write_book(got: Dict, path: str = MATCHUP_FILE) -> Dict:
    """`got` : {(jeu, appel): yards}. Écart de chaque jeu à son habitude et à l'habitude de la couverture."""
    plays, base = sorted({p for p, _ in got}), MATCHUP_CALLS[:-2]
    row = {p: _mean([got[p, c] for c in base]) for p in plays}
    gap = {p: {**{c[0]: got[p, c] - row[p] for c in base}, "blitz": _mean([got[p, c] - row[p] for c in MATCHUP_CALLS[-2:]])} for p in plays}
    habit = {k: _mean([gap[p][k] for p in plays]) for k in gap[plays[0]]}
    out = {"usual": {k: round(v, 2) for k, v in habit.items()}, "mean": {p: round(row[p], 2) for p in plays},
           "plays": {p: {k: round(v - habit[k], 2) for k, v in gap[p].items()} for p in plays}}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=0)
    return out


MATRIX_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pass_matrix.html")
_COLS = (("cover_1", "Cover 1"), ("man", "Man"), ("two_man", "2-Man"), ("cover_2", "Cover 2"), ("cover_3", "Cover 3"), ("cover_4", "Cover 4"), ("cover_6", "Cover 6"), ("blitz", "Blitz"))
_STYLE = """body{font:15px/1.4 system-ui,sans-serif;margin:0;padding:16px;color:#1b1f24;background:#fff}h1{font-size:20px;margin:0 0 6px}p{max-width:70ch;margin:0 0 10px;color:#444}
.w{overflow-x:auto}table{border-collapse:separate;border-spacing:2px;font-variant-numeric:tabular-nums}th{text-align:left;font-weight:500;white-space:nowrap;padding:3px 8px 3px 0;position:sticky;left:0;background:#fff}
thead th{font-size:12px;position:static;text-align:center;padding:3px}td{text-align:center;min-width:54px;padding:4px 2px;border-radius:4px}.m{color:#555}.g th{font-weight:700;padding-top:14px}.l{outline:2px solid #1b1f24;outline-offset:-2px;font-weight:700}"""


def matrix(path: str = MATRIX_FILE) -> str:
    """La matrice concept de passe x couverture, en page à ouvrir, d'après `pass_matchups.json`."""
    from html import escape
    from FootballEngine import concepts
    with open(MATCHUP_FILE, encoding="utf-8") as f:
        data = json.load(f)
    families = (("Passes courtes", lambda c: c.depth == "short"), ("Passes intermédiaires", lambda c: c.depth == "intermediate"), ("Passes longues", lambda c: True))
    kind = lambda p, c: "Écrans" if "screen" in p or p == "swing" else "Play action, trick" if c.play_action or c.trick else next(n for n, f in families if f(c))      # noqa: E731
    rows = []
    for family in [n for n, _ in families] + ["Play action, trick", "Écrans"]:
        rows.append(f'<tr class="g"><th colspan="{len(_COLS) + 2}">{family}</th></tr>')
        for p in sorted((p for p in data["plays"] if p in PASS_CONCEPTS and kind(p, PASS_CONCEPTS[p]) == family), key=lambda p: PASS_CONCEPTS[p].name):
            won, cells = concepts.beats(p), ""
            for k, _ in _COLS:
                v = data["plays"][p][k]
                shade = f"rgba({'46,125,80' if v > 0 else '190,60,50'},{min(abs(v) / 4, 1) * 0.75:.2f})"
                cells += f'<td class="{"l" if k in won else ""}" style="background:{shade}">{v:+.1f}</td>'
            rows.append(f'<tr><th>{escape(PASS_CONCEPTS[p].name)}</th><td class="m">{data["mean"][p]:.1f}</td>{cells}</tr>')
    page = (f'<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Concepts de passe contre couvertures</title><style>{_STYLE}</style>'
            "<h1>Concepts de passe contre couvertures</h1><p>Yards par action en plus ou en moins par rapport à ce que le jeu fait d'habitude, une fois retiré l'effet général de la couverture. "
            "Vert : le jeu y marche mieux. Rouge : moins bien.</p><p><b>Case encadrée</b> : le jeu porte ce tag. Un écart de moins de 1 yard peut venir du hasard.</p>"
            '<div class="w"><table><thead><tr><th></th><th>Moy.</th>' + "".join(f"<th>{n}</th>" for _, n in _COLS) + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div></html>\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    return path


def table(rows: List[Dict]) -> str:
    return "\n".join(f"{r['kind']:4} {r['play']:22} unprepared {r['unprepared']:6.2f}   prepared {r['value']:6.2f}   {r['verdict']}"
                     for r in sorted(rows, key=lambda r: (r["kind"], -r["value"])))


if __name__ == "__main__":
    if sys.argv[1:2] == ["matchups"]:                         # python -m FootballEngine.play_lab matchups 500
        measure_book(int(sys.argv[2]) if len(sys.argv) > 2 else 500)
        subprocess.run([sys.executable, "-m", "FootballEngine.play_lab", "matrix"], check=True)          # un autre processus : les étiquettes se lisent au chargement
        raise SystemExit
    if sys.argv[1:2] == ["matrix"]:                           # la page seule, d'après les mesures enregistrées
        print(matrix())
        raise SystemExit
    print(table(grade_all(int(sys.argv[1]) if len(sys.argv) > 1 else 360)))
