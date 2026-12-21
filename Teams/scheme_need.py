"""
Le GM recrute pour le schéma de ses coordinateurs : ce que l'effectif ne sait pas encore jouer (FootballEngine/schemes.SCHEME_NEEDS) fait monter les
joueurs des postes concernés dans ses notes (draft, free agency, échanges), ce que le schéma n'exploite pas ou que l'effectif a déjà en excès les fait baisser.
Un GM à l'œil du moteur (engine_fit) s'en sert davantage.
"""
import pandas as pd

SCHEME_SHIFT = 1.5                 # points de note pour un manque de 1 écart-type sur une unité pesant 100 % du schéma
DEFICIT_MIN, DEFICIT_MAX = -1.0, 2.0
UNIT_POSITIONS = {"run_block": "OL", "pass_block": "OL", "rb": "RB", "qb": "QB", "qb_arm": "QB", "qb_acc": "QB", "route": "WR", "speed": "WR", "te": "TE",
                  "dl_run": "DL", "rush": "DL", "lb": "LB", "man_cov": "CB", "zone_cov": "CB", "deep_cov": "CB"}
SAFETY_UNITS = ("man_cov", "zone_cov", "deep_cov")        # la couverture se joue aussi avec les S


def team_shift(sheet):
    """{poste: points de note} d'une équipe (feuille FootballEngine) d'après les schémas de son OC et de son DC et le niveau actuel de ses unités."""
    from FootballEngine import gameplan as GP, schemes as SCH
    profile = GP.unit_profile(sheet)
    out = {}
    for coach in (sheet.oc, sheet.dc):
        spec = SCH.SCHEME_NEEDS.get(getattr(coach, "scheme", None) or "")
        if not spec:
            continue
        scale = spec.get("scale", 1.0)
        for unit, w in spec["needs"].items():
            deficit = max(DEFICIT_MIN, min(DEFICIT_MAX, SCH.UNIT_CENTER.get(unit, 0.0) - profile.get(unit, 0.0)))
            gain = SCHEME_SHIFT * scale * w * deficit
            out[UNIT_POSITIONS[unit]] = out.get(UNIT_POSITIONS[unit], 0.0) + gain
            if unit in SAFETY_UNITS:
                out["S"] = out.get("S", 0.0) + gain
    return out


def shifts(teams):
    """{équipe: {poste: points}} pour les équipes demandées ; une équipe dont l'effectif ne se charge pas est ignorée (son tableau garde l'ancien comportement) avec un avertissement, les autres gardent leur décalage."""
    try:
        from FootballEngine import roster
    except ImportError as exc:
        print(f"WARNING: scheme need ignored ({exc})", flush=True)
        return {}
    out = {}
    for t in teams:
        try:
            out[t] = team_shift(roster.load_team(t))
        except Exception as exc:  # noqa: BLE001 - un effectif cassé ne doit pas éteindre la fonction pour toute la ligue
            print(f"WARNING: scheme need ignored for {t} ({type(exc).__name__}: {str(exc)[:120]})", flush=True)
    return out
