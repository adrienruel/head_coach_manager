"""
Revue des attributs : à quoi sert chaque note, poste par poste (moteur 2D).

Tous les joueurs d'un poste passent à +15 puis à -15 sur UNE note ; les mêmes passes et les mêmes courses sont rejouées avec les mêmes tirages. L'écart, en yards
par action, dit ce que la note rapporte à celui qui l'a. On ne mesure que les notes que le jeu donne à ce poste (RATED) : une note à 10 pour tout le monde n'existe pas.

    python -m FootballEngine.attribute_lab [tirages]      # refait attribute_matrix.json et attribute_matrix.html (environ 45 minutes à 100 sur 2 coeurs)
    python -m FootballEngine.attribute_lab page           # la page seule, d'après les mesures enregistrées
"""
import json
import os
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
DATA, PAGE = os.path.join(HERE, "attribute_matrix.json"), os.path.join(HERE, "attribute_matrix.html")
STEP = 15.0
OFFENSE = ("QB", "RB", "WR", "TE", "OL")
RATED = {
    "QB": ("accuracy", "arm_talent", "awareness", "speed", "agility", "size"),
    "RB": ("speed", "agility", "vision", "trucking", "carrying", "catching", "route running", "size", "awareness", "pass_block_footwork", "pass_block_strenght"),
    "WR": ("speed", "agility", "catching", "route running", "size", "awareness", "run_block_footwork", "run_block_strength"),
    "TE": ("speed", "agility", "catching", "route running", "size", "awareness", "trucking", "run_block_footwork", "run_block_strength", "pass_block_footwork", "pass_block_strenght"),
    "OL": ("pass_block_footwork", "pass_block_strenght", "run_block_footwork", "run_block_strength", "size", "speed", "awareness"),
    "DL": ("pass_rush_technique", "pass_rush_strength", "block_shedding", "strength", "size", "speed", "tackle", "awareness"),
    "LB": ("speed", "tackle", "awareness", "block_shedding", "strength", "size", "man_coverage", "zone_coverage", "pass_rush_technique", "pass_rush_strength", "catching"),
    "CB": ("speed", "man_coverage", "zone_coverage", "awareness", "tackle", "catching", "size", "strength", "block_shedding"),
    "S": ("speed", "man_coverage", "zone_coverage", "awareness", "tackle", "catching", "size", "strength", "block_shedding")}
NAMES = {"accuracy": "Précision", "arm_talent": "Bras", "awareness": "Awareness", "speed": "Vitesse", "agility": "Agilité", "size": "Gabarit", "vision": "Vision",
         "trucking": "Trucking", "carrying": "Tenue de balle", "catching": "Réception", "route running": "Route running", "strength": "Force",
         "run_block_strength": "Bloc course, force", "run_block_footwork": "Bloc course, appuis", "pass_block_strenght": "Bloc passe, force", "pass_block_footwork": "Bloc passe, appuis",
         "block_shedding": "Block shedding", "tackle": "Plaquage", "pass_rush_technique": "Pass rush, technique", "pass_rush_strength": "Pass rush, force",
         "man_coverage": "Couverture man", "zone_coverage": "Couverture zone"}
PASSES = ("curl", "slant", "stick", "smash", "dig", "drive", "mesh", "verticals", "post", "sail", "pa_post", "pa_boot", "screen", "out", "flood")
RUNS = ("inside_center", "inside_right", "outside_right", "power_left", "counter_right", "duo_left", "stretch_left", "toss_right", "draw", "iso_left")
QB_RUNS = ("read_option_left", "inside_veer_right", "power_read_left", "qb_draw", "qb_power_right", "speed_option_left", "counter_read_right", "midline_left")      # là où le QB porte ou lit : ailleurs il ne fait que la remise
COVERS, BLITZES_ = ("cover_1", "cover_2", "cover_3", "cover_4", "cover_3"), ("none", "none", "none", "lb")
CLEAR, STRONG = 2.0, 4.5         # écart en nombre d'erreurs du tirage : la note se voit / elle pèse lourd


def _play(args):
    """(poste, note, écart, passes, courses) : yards de chaque action avec tous les joueurs du poste décalés de `écart`. À lancer dans son propre processus."""
    pos, attr, delta, n, kinds = args
    from FootballEngine import play_lab as lab, resolve as R

    def shifted(build):
        def make(*a, **k):
            unit = build(*a, **k)
            for p in {id(p): p for p in unit.everyone()}.values():
                if attr and p.position == pos:
                    p.a = {**p.a, attr: max(25.0, min(99.0, p.a.get(attr, 40.0) + delta))}
            return unit
        return make
    side = "build_off_unit" if pos in OFFENSE else "build_def_unit"
    keep = getattr(R, side)
    setattr(R, side, shifted(keep))
    short = lambda v: [max(-20.0, min(30.0, x)) for x in v]      # noqa: E731
    try:
        passes, runs = [], []
        if "pass" in kinds:
            stays = pos in ("TE", "RB") and attr.startswith("pass_block")          # sa note de blocage ne sert que quand il reste bloquer : protection max contre un blitz à six
            for i, c in enumerate(PASSES):
                if stays:
                    passes += short(lab.sample(c, (COVERS[i % 5], ("double_a", "all_out")[i % 2]), n, seed=1000 * i, drill=lab.READY, off_tag="blitz_beater"))
                    continue
                passes += short(lab.sample(c, (COVERS[i % 5], "none"), n // 2, seed=1000 * i, drill=lab.READY))
                passes += short(lab.sample(c, (COVERS[(i + 2) % 5], BLITZES_[i % 4]), n // 2, seed=1000 * i + 500, drill=lab.READY))
        if "run" in kinds:
            for i, c in enumerate(QB_RUNS if pos == "QB" else RUNS):
                runs += short(lab.sample(c, (COVERS[i % 5], "none"), n * 3 // 2, seed=1000 * i + 300, drill=lab.READY))
    finally:
        setattr(R, side, keep)
    return passes, runs


def worth(pos: str, attr: str, n: int = 100, kinds=("pass", "run"), pool=None) -> dict:
    """Ce que rapportent 30 points de cette note à celui qui l'a : {"pass": yards, "run": yards} et l'erreur du tirage de chacun."""
    jobs = [(pos, attr, d, n, kinds) for d in (STEP, -STEP)]
    up, down = pool.map(_play, jobs) if pool else map(_play, jobs)
    sign, out = 1 if pos in OFFENSE else -1, {}
    for kind, a, b in zip(("pass", "run"), up, down):
        if a:
            out[kind] = sign * (statistics.mean(a) - statistics.mean(b))
            out[kind + "_se"] = (statistics.pvariance(a) / len(a) + statistics.pvariance(b) / len(b)) ** 0.5
            out[kind + "_same"] = a == b
    return out


def measure(n: int = 100, path: str = DATA) -> dict:
    out = {}
    with ProcessPoolExecutor(max_tasks_per_child=1) as pool:
        for pos, attrs in RATED.items():
            out[pos] = {a: {k: (v if isinstance(v, bool) else round(v, 2)) for k, v in worth(pos, a, n, pool=pool).items()} for a in attrs}
            print(pos, out[pos], flush=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=0, ensure_ascii=False)
    return out


def level(cell: dict) -> str:
    """none (aucun effet), weak (ne se distingue pas du hasard), clear ou strong."""
    if cell["pass_same"] and cell["run_same"]:
        return "none"
    z = max(cell[k] / max(0.01, cell[k + "_se"]) for k in ("pass", "run"))
    return "strong" if z >= STRONG else "clear" if z >= CLEAR else "weak"


STYLE = """body{font:15px/1.4 system-ui,sans-serif;margin:0;padding:16px;color:#1b1f24;background:#fff}h1{font-size:20px;margin:0 0 6px}p{max-width:72ch;margin:0 0 10px;color:#444}.w{overflow-x:auto}
table{border-collapse:separate;border-spacing:3px;font-variant-numeric:tabular-nums}th{text-align:left;font-weight:500;white-space:nowrap;padding:3px 8px 3px 0;position:sticky;left:0;background:#fff}thead th{text-align:center;position:static;padding:3px}
td{text-align:center;min-width:62px;padding:4px;border-radius:4px;font-size:13px}td b{font-weight:600}td i{font-style:normal;color:#444;margin-left:6px}.none{background:#f3c9c4;color:#8a1f14;font-weight:600}.weak{background:#eceef0;color:#555}
.clear{background:#cfe6d5}.strong{background:#8fc79c}.k span{display:inline-block;padding:2px 8px;border-radius:4px;margin-right:6px}"""


def page(path: str = PAGE, data: str = DATA) -> str:
    with open(data, encoding="utf-8") as f:
        got = json.load(f)
    rows = ""
    for attr, name in NAMES.items():
        cells = ""
        for pos in RATED:
            c = got.get(pos, {}).get(attr)
            cells += "<td></td>" if c is None else f'<td class="{level(c)}">' + ("aucun" if level(c) == "none" else f'<b>{c["pass"]:+.1f}</b><i>{c["run"]:+.1f}</i>') + "</td>"
        rows += f"<tr><th>{name}</th>{cells}</tr>"
    html = (f'<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>À quoi sert chaque attribut</title><style>{STYLE}</style><h1>À quoi sert chaque attribut</h1>'
            "<p>Tous les joueurs d'un poste à +15 puis à -15 sur une seule note, mêmes actions, moteur 2D. Le QB est jugé sur les courses où il porte ou lit (read option, veer, QB power...). L'écart est en yards par action, à l'avantage de celui qui a la bonne note : <b>passe</b>, puis course. "
            "Une case vide : le jeu ne donne pas cette note à ce poste.</p>"
            '<p class="k"><span class="strong">fort</span><span class="clear">net</span><span class="weak">trop faible pour se distinguer du hasard</span><span class="none">aucun effet</span></p>'
            '<div class="w"><table><thead><tr><th></th>' + "".join(f"<th>{p}</th>" for p in RATED) + f"</tr></thead><tbody>{rows}</tbody></table></div></html>\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path


if __name__ == "__main__":
    if sys.argv[1:2] != ["page"]:
        measure(int(sys.argv[1]) if len(sys.argv) > 1 else 100)
    print(page())
