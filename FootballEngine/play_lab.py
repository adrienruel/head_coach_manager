"""
Banc de test d'un jeu, joué bien travaillé par l'attaque (moteur 2D). Deux questions :

    mauvais   : contre une défense qui ne l'a pas préparé (appel au hasard, aucun tag, maîtrise faible), il ne rapporte rien ;
    trop fort : contre une défense qui l'attend (meilleure couverture et blitz, tags justes, maîtrise complète), il rapporte encore.
                Le tag offensif (« cover 2 beater », « man beater », « blitz beater ») est choisi au mieux par l'attaque pour chaque appel :
                la défense cherche l'appel qui limite le plus le jeu avec son meilleur tag.

Valeur = yards par action, une interception ou un fumble perdu comptant -45. Les effectifs sont tirés au hasard dans la ligue : on juge le
jeu, pas les joueurs de celui qui l'a dessiné. On prévient, rien n'est bloqué.

    python -m FootballEngine.play_lab [tirages]        # note tous les jeux joués en 2D (environ 12 minutes sur 2 coeurs à 360)
"""
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Dict, List, Optional

from FootballEngine import assignments as AS, custom_play as CP, knowledge as KN, plays2d, resolve as R, roster, schemes as SCH
from FootballEngine.playbook import (BLITZES, COVERAGES, DEF_PERSONNEL, OFFENSE_TAGS, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS, formation_allowed)

CALLS = [(c, b) for c in COVERAGES for b in ("none", "lb", "db", "all_out")]
TURNOVER = 45.0
WORKED, UNWORKED = 100.0, 30.0        # maîtrise d'un jeu bien travaillé / jamais travaillé
COV_MIX = {"cover_3": 0.3, "cover_1": 0.2, "cover_2": 0.15, "cover_4": 0.15, "man": 0.07, "cover_6": 0.08, "two_man": 0.05}
BLITZ_MIX = {"none": 0.75, "lb": 0.14, "db": 0.08, "all_out": 0.03}
# seuils (recalés le 23 décembre 2026 sur les jeux du livre, données propres, 180 tirages, après les calibrations du moteur 2D) :
# mauvais = moins de la moitié du jeu médian contre une défense non préparée (passes : médiane 8,6 ; courses 5,5) ;
# trop fort = nettement (20 %) au-dessus du 9e décile des jeux contre une défense qui les attend, tags compris (passes : médiane 2,8, 9e décile 6,2, max 7,6 ;
# courses : médiane 0,5, 9e décile 2,05, max 4,1). Refaire la mesure quand le moteur bouge : python -m FootballEngine.play_lab 180
BAD = {"pass": 4.3, "run": 2.8}
TOO_STRONG = {"pass": 7.5, "run": 2.5}
# tags offensifs (27 décembre 2026, beaters à 10 points, 37 jeux de passe x 4 appels, 80 tirages) : le tag juste rapporte 2,8 yards en moyenne dans ce banc de test
# (interceptions comptées, 9e décile 4,0, max 5,9), le tag à côté coûte 1,7. Un jeu dont le tag juste rapporte plus du double est hors norme.
TAG_GAIN_MAX = 6.0
TAG_CALLS = (("cover_2", "none"), ("cover_3", "none"), ("man", "none"), ("cover_3", "lb"))


def beater_tags(call) -> tuple:
    """Tags offensifs qu'une attaque qui lit la défense peut annoncer contre cet appel : aucun, le tag de la couverture, celui du blitz."""
    cov = COVERAGES[call[0]]
    own = f"{cov.id}_beater" if f"{cov.id}_beater" in OFFENSE_TAGS else f"{cov.family}_beater"
    return (None, own) + (("blitz_beater",) if call[1] != "none" else ())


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
    scored = {t: _mean(sample(play, call, n, seed=seed, tags=tags, drill=WORKED, custom=custom, off_tag=t)) for t in beater_tags(call)}
    best = max(scored, key=scored.get)
    return best, scored[best]


def prepared(play: str, n: int = 200, held: int = 100_000, custom=None) -> Dict:
    """Jeu bien travaillé contre une défense qui l'attend : meilleure couverture et blitz, tags justes s'ils l'aident, maîtrise complète."""
    kind = "run" if play in RUN_PLAYS else "pass"
    own = CP.build(custom).concept if custom is not None and custom.concept else None
    detail = (own or RUN_PLAYS[play]).gap if kind == "run" else (own or PASS_CONCEPTS[play]).depth
    right = (kind, detail)
    # recherche en deux temps : avec peu de tirages par appel, la vraie meilleure réponse passe souvent inaperçue (vu sur dagger : 7 yards d'écart)
    # premier tour : l'attaque annonce le tag de la couverture ; second tour : elle choisit son meilleur tag contre chaque finaliste
    first = (lambda c: beater_tags(c)[1]) if kind == "pass" else (lambda c: None)
    rough = {c: _mean(sample(play, c, max(1, n // 6), tags=right, drill=WORKED, custom=custom, off_tag=first(c))) for c in CALLS}
    finalists = sorted(rough, key=rough.get)[:5]
    close = {c: _best_tag(play, c, n, 40_000, right, custom, kind)[1] for c in finalists}
    call = min(close, key=close.get)
    off_tag = _best_tag(play, call, n, 40_000, right, custom, kind)[0]
    options = ((None, None), (kind, None), right)          # contre un écran, annoncer « passe » se paie : la défense choisit
    tags = min(options, key=lambda t: _mean(sample(play, call, n, seed=60_000, tags=t, drill=WORKED, custom=custom, off_tag=off_tag)))
    return {"value": _mean(sample(play, call, n, seed=held, tags=tags, drill=WORKED, custom=custom, off_tag=off_tag)),
            "call": call, "tags": tags, "off_tag": off_tag}


def tag_swing(play: str, call, n: int = 200, custom=None) -> Dict:
    """
    Ce que valent les tags offensifs d'un jeu de passe contre un appel : sans tag, tag juste (la couverture de l'appel), tag à côté
    (une autre zone ou l'autre famille). Le tag juste ne doit pas rendre le jeu hors norme, le tag à côté doit coûter.
    """
    kind = "run" if play in RUN_PLAYS else "pass"
    if kind == "run":
        raise ValueError("run plays carry no offense tag")
    cov = COVERAGES[call[0]]
    right = beater_tags(call)[1]
    wrong = "zone_beater" if cov.family == "man" else "man_beater"
    value = lambda t: _mean(sample(play, call, n, seed=20_000, drill=WORKED, custom=custom, off_tag=t))
    none, ok, bad = value(None), value(right), value(wrong)
    return {"play": play, "call": call, "none": none, "right": ok, "wrong": bad, "right_tag": right, "wrong_tag": wrong,
            "gain": ok - none, "cost": none - bad}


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
    tags = tags_check(custom.play, n, custom)
    return {"base": grade(custom.play, n), "custom": new, "tags": tags, "profile": profile(custom.play, n, custom),
            "alert": new["verdict"] == "too_strong" or tags["too_strong"]}


def tags_check(play: str, n: int = 360, custom=None) -> Dict:
    """Tags offensifs d'un jeu de passe : gain moyen du tag juste et coût du tag à côté sur quelques appels ; `too_strong` si le gain dépasse la norme."""
    if play in RUN_PLAYS:
        return {"gain": 0.0, "cost": 0.0, "too_strong": False}
    rows = [tag_swing(play, c, max(20, n // 3), custom) for c in TAG_CALLS]
    gain, cost = _mean([r["gain"] for r in rows]), _mean([r["cost"] for r in rows])
    return {"gain": gain, "cost": cost, "too_strong": gain > TAG_GAIN_MAX}


# ----------------------------------------------------------------------------- étiquettes : contre quoi le jeu est bon
TAG_MIN_GAIN = 1.0              # yards par action au-dessus de la moyenne du jeu : seuil d'une étiquette (en plus de 2 écarts-types du tirage)
TAG_MAX_EACH = 2                # au plus 2 « beater » et 2 « faible contre » par jeu : un jeu étiqueté partout ne dit plus rien
BLITZ_CALLS = ("lb", "db", "all_out")


def _sd(v):
    m = _mean(v)
    return (sum((x - m) ** 2 for x in v) / max(1, len(v) - 1)) ** 0.5


def profile(play: str, n: int = 360, custom=None) -> Dict:
    """
    Contre quoi le jeu est bon : valeur du jeu bien travaillé, sans tag, contre chaque couverture (sans blitz) et chaque famille de blitz.
    Une cible est étiquetée « beater » si le jeu y rapporte nettement plus que sa moyenne (au moins `TAG_MIN_GAIN` yards et deux écarts-types),
    « faible » si nettement moins. Une course n'est jugée que contre le blitz : la couverture change peu son tracé.
    Les étiquettes reprennent celles des tags offensifs (cover 2 beater, man beater, blitz beater...).
    """
    kind = "run" if play in RUN_PLAYS else "pass"
    each = max(30, n // 2)
    run = lambda call: sample(play, call, each, seed=70_000, drill=WORKED, custom=custom)
    by_cov = {c: run((c, "none")) for c in COVERAGES} if kind == "pass" else {"cover_3": run(("cover_3", "none"))}
    ref_mean = _mean([_mean(v) for v in by_cov.values()])
    targets = [(beater_tags((c, "none"))[1], c, v) for c, v in by_cov.items()] if kind == "pass" else []
    pooled = [x for b in BLITZ_CALLS for x in run(("cover_3", b))]
    targets.append(("blitz_beater", "blitz", pooled))
    found = {}
    for tag, against, v in targets:
        gap = _mean(v) - ref_mean
        se = (_sd(v) ** 2 / len(v) + _sd([x for w in by_cov.values() for x in w]) ** 2 / (len(by_cov) * each)) ** 0.5
        if abs(gap) >= max(TAG_MIN_GAIN, 2 * se) and tag not in found:
            found[tag] = {"tag": tag, "against": against, "gain": gap, "kind": "beater" if gap > 0 else "weak"}
    rows = sorted(found.values(), key=lambda r: -abs(r["gain"]))
    return {"play": play, "mean": ref_mean, "values": {c: _mean(v) for c, v in by_cov.items()} | {"blitz": _mean(pooled)},
            "tags": [r for r in rows if r["kind"] == "beater"][:TAG_MAX_EACH] + [r for r in rows if r["kind"] == "weak"][:TAG_MAX_EACH]}


def table(rows: List[Dict]) -> str:
    return "\n".join(f"{r['kind']:4} {r['play']:22} unprepared {r['unprepared']:6.2f}   prepared {r['value']:6.2f}   {r['verdict']}"
                     for r in sorted(rows, key=lambda r: (r["kind"], -r["value"])))


if __name__ == "__main__":
    print(table(grade_all(int(sys.argv[1]) if len(sys.argv) > 1 else 360)))
