"""
Scénarios : des départs de partie avec une situation et un objectif particuliers, au-dessus du preset de départ.

  * rebuild    : une équipe de 4 victoires ou moins la saison passée (aucun malus sur les joueurs), propriétaire à la patience maximale pendant 3 ans ;
                 objectif : une qualification en playoffs en 3 saisons ;
  * qb_out     : une très bonne équipe dont le QB star se blesse pour la saison après la semaine 3, avec un remplaçant très faible ;
  * three_peat : (affiché « Dynasty ») une équipe de 13 victoires ou plus la saison passée (aucun bonus sur les joueurs), propriétaire exigeant ; objectif : 3 Super Bowls en 5 saisons ;
  * cap_hell   : une équipe moyenne étranglée par de mauvais contrats (masse salariale au plafond) ; objectif : retrouver de la
                 marge sous le plafond ET se qualifier en playoffs en 3 saisons ;
  * playoff_race : mi-saison (8 matchs joués) avec une équipe du milieu de tableau ; objectif : se qualifier pour les playoffs ;
  * young_qb   : une équipe faible avec un jeune QB à très fort potentiel sur un petit contrat de 4 ans ; objectif : playoffs en
                 3 saisons en gardant ce QB.

Chaque scénario a des ÉQUIPES ÉLIGIBLES (règles dans `eligible_teams` : ex. QB star > 80 et remplaçant < 70 pour « QB blessé », bilan proche de
50 % pour la course aux playoffs) : on choisit l'une d'elles, avec un aperçu. Les scénarios qui démarrent en cours de saison partent d'un preset
d'ÉTAPE commun (scenario_stage_w<semaine>, déjà joué jusqu'à la bonne semaine : rien n'est simulé au lancement) ; les équipes éligibles sont
calculées à la préparation (Game/make_base.py) et stockées dans Game/scenario_eligible.json. La situation (QB blessé, contrats...) est appliquée à
l'équipe choisie au lancement. Le scénario suit ensuite un objectif au fil des saisons (`save["scenario"]`).
"""
import json
import os

import numpy as np
import pandas as pd

from Game import player_status as PS
from Game import season
from Game.core import load_status, write_status

QB_OUT_AFTER_WEEK = 3
SCENARIOS = {
    "standard": {"label": "Free agency", "detail": "No particular constraints."},
    "rebuild": {"label": "Rebuild", "detail": "Your team won 4 games or fewer last season. The owner is patient: his patience stays at its maximum for 3 years. "
                                                      "Goal: A playoff qualification within 3 seasons.", "seasons": 3},
    "qb_out": {"label": "Quarterback injured", "detail": "The season has started: 3 weeks played, and your star QB gets injured for "
                                                        "the rest of the year, with a very weak backup. Goal: still make the playoffs.", "seasons": 1, "start_week": QB_OUT_AFTER_WEEK, "warning": "Warning: your star QB gets injured and your backup QB's ratings are lowered, so your team will not match the real one."},
    "three_peat": {"label": "Dynasty", "detail": "Your team won 13 games or more last season, and the owner is demanding. "
                                                   "Goal: win 3 Super Bowls in 5 seasons.", "seasons": 5},
    "cap_hell": {"label": "Cap Hell", "detail": "An average team whose payroll is strangled by bad contracts. Goal: "
                                                "Achieve at least 8% of the salary cap space AND make the playoffs in 3 seasons.", "seasons": 3, "warning": "Warning: several of your players' contracts are rewritten (salary and length); their ratings are unchanged."},
    "playoff_race": {"label": "Playoff race", "detail": "Mid-season: 8 games are played, your middle-of-the-pack team must "
                                                              "snag a playoff spot. The trade deadline is approaching.", "seasons": 1, "start_week": 8},
    "young_qb": {"label": "Young QB", "detail": "A weak team, but a 22-year-old QB with very high potential on a small 4-year contract. "
                                                "Goal: make the playoffs in 3 seasons while keeping this QB.", "seasons": 3, "warning": "Warning: your starting QB is replaced by a young, healthy, hard-working version of himself: his age, ratings, potential, hidden traits and contract are rewritten."},
}
CAP_SPACE_GOAL = 0.08
BAD_CONTRACTS = 10
YOUNG_QB_NOW, YOUNG_QB_CEILING = 75, 92           # note actuelle et potentiel du jeune QB
YOUNG_QB_DRIVE, YOUNG_QB_DURABILITY = 92, 90      # état d'esprit (trait caché : x2,2 de progression) et durabilité : un jeune QB sain et très investi
RUIN_SHIFT, BOOST_SHIFT, AFFECTED = -9, 6, 22        # décalage des attributs et nombre de joueurs touchés (les mieux notés)
BACKUP_QB_SHIFT = -14
START_PATIENCE = {"rebuild": 100.0, "qb_out": 70.0, "three_peat": 45.0, "cap_hell": 60.0, "young_qb": 70.0, "playoff_race": 65.0}
EXPECTED = {"three_peat": 13.5}
DYNASTY_MIN_WINS, DYNASTY_TITLES = 13, 3          # « Dynasty » : équipes de 13 victoires ou plus la saison passée ; objectif de 3 titres (sur 5 saisons)
REBUILD_MAX_WINS = 4                       # « Rebuild » : équipes de 4 victoires ou moins la saison passée
MAX_PATIENCE = 100.0
PROTECTED_SEASONS = {"rebuild": 3}         # propriétaire à la patience maximale pendant ces saisons


ELIGIBLE_FILE = "Game/scenario_eligible.json"
QB_STAR_RANK = 8                             # « QB blessé » : le QB titulaire est l'un des 8 meilleurs de la ligue (une note absolue de 80 ne veut plus dire « star » : la médiane est ~81)
                                             # et son remplaçant n'est pas meilleur que le remplaçant médian de la ligue (la chute est réelle ; le scénario l'abaisse encore de 14 points)
RACE_PCT = (0.35, 0.65)                      # « Course aux playoffs » : bilan de 3-5 à 5-3 après 8 matchs


def stage_of(scenario):
    """Semaine de départ du scénario (0 = intersaison, re-signatures)."""
    return int(SCENARIOS[scenario].get("start_week") or 0)


def stage_preset(week):
    return f"scenario_stage_w{int(week)}"


def load_eligible():
    try:
        with open(ELIGIBLE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_eligible(update):
    data = load_eligible()
    data.update(update)
    with open(ELIGIBLE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def eligible_teams(scenario, strengths, qbs=None, records=None, champion=None, last_wins=None):
    """
    Équipes éligibles à un scénario. strengths {équipe: force} ; qbs {équipe: (note du QB titulaire, note du remplaçant)} ;
    records {équipe: (victoires, défaites)} ; champion : dernier champion ; last_wins {équipe: victoires de la saison passée}.
    """
    ranked = sorted(strengths, key=strengths.get)            # de la plus faible à la plus forte
    n = len(ranked)
    if scenario == "rebuild":
        bad = [t for t in ranked if (last_wins or {}).get(t, 99) <= REBUILD_MAX_WINS]
        return bad or ranked[:3]                             # sans bilan de la saison passée (ou aucune équipe à 4 victoires ou moins) : les 3 plus faibles
    if scenario == "three_peat":
        good = [t for t in reversed(ranked) if (last_wins or {}).get(t, 0) >= DYNASTY_MIN_WINS]
        if good:
            return sorted(good, key=lambda t: (t != champion, -(last_wins or {}).get(t, 0)))      # le dernier champion d'abord
        return ([champion] if champion in strengths else []) + [t for t in ranked[-3:] if t != champion]       # sans bilan : champion + 3 plus fortes
    if scenario == "cap_hell":
        return ranked[n // 4: 3 * n // 4]
    if scenario == "young_qb":
        return ranked[:n // 2]
    if scenario == "qb_out":
        qbs = qbs or {}
        if not qbs:
            return []
        tops = sorted((v[0] for v in qbs.values()), reverse=True)
        star_cut = tops[min(QB_STAR_RANK, len(tops)) - 1]
        backups = sorted(v[1] for v in qbs.values())
        backup_cut = backups[(len(backups) - 1) // 2]            # remplaçant médian
        return [t for t in ranked if t in qbs and qbs[t][0] >= star_cut and qbs[t][1] <= backup_cut]
    if scenario == "playoff_race":
        out = []
        for t in ranked:
            w, l = (records or {}).get(t, (0, 0))
            if w + l and RACE_PCT[0] <= w / (w + l) <= RACE_PCT[1]:
                out.append(t)
        return out
    return ranked


def listing(presets_module=None):
    """Scénarios proposés (sans « partie libre ») avec leurs équipes éligibles (si préparées) et le preset d'aperçu."""
    out = []
    elig = load_eligible()
    for k, v in SCENARIOS.items():
        if k == "standard":
            continue
        week = stage_of(k)
        out.append({"id": k, "label": v["label"], "detail": v["detail"], "warning": v.get("warning"), "teams": elig.get(k), "start_week": week or None,
                    "stage_preset": stage_preset(week) if week else None})
    return out


def shift_players(ratings, player_ids, delta, attributes, compute_grades, weights_by_pos):
    """Décale les attributs applicables (> 10) de ces joueurs ; retourne les notes recalculées."""
    ratings = ratings.copy()
    cols = [a for a in attributes if a in ratings.columns]
    mask = ratings["player_id"].isin(player_ids).values
    sub = ratings.loc[mask, cols].astype(float)
    ratings.loc[mask, cols] = np.where(sub > 10, np.clip(sub + delta, 1, 99), sub)
    ratings["grade"] = compute_grades(ratings, weights_by_pos)
    return ratings


def team_strengths(ratings, roster_table, names):
    """Force de chaque équipe : moyenne des 22 meilleures notes de son effectif."""
    df = roster_table.merge(ratings[["player_id", "grade"]], left_on="player", right_on="player_id")
    return {names[int(t)]: float(g.nlargest(22).mean()) for t, g in df.groupby("team")["grade"] if 0 <= int(t) < len(names)}


def context(save, with_records=False):
    """Données des équipes pour les règles d'éligibilité, lues dans les fichiers du jeu (partie ou preset d'étape restauré)."""
    from Game import core
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    names = core.teams_info()["Team"].tolist()
    strengths = team_strengths(ratings, rt, names)
    df = rt.merge(ratings[["player_id", "grade", "position"]], left_on="player", right_on="player_id")
    qbs = {}
    for t, g in df[df["position"] == "QB"].groupby("team"):
        if 0 <= int(t) < len(names):
            top = sorted(g["grade"].tolist(), reverse=True)
            qbs[names[int(t)]] = (top[0], top[1] if len(top) > 1 else 0.0)
    records = None
    if with_records:
        records = {r["Team"]: (int(r["Wins"]), int(r["Losses"])) for r in season.season_progress(save)["standings"]}
    last_wins = None
    path = f"Games/{int(save.get('year') or 0) - 1}/season_standings.csv"
    if os.path.exists(path):
        st = pd.read_csv(path)
        last_wins = dict(zip(st["Team"], st["Wins"].astype(int)))
    return {"strengths": strengths, "qbs": qbs, "records": records, "last_wins": last_wins}


def compute_eligible(save, champion=None):
    """Équipes éligibles de chaque scénario dont l'étape est celle de `save` (intersaison ou semaine jouée)."""
    week = int(save.get("week") or 0) if save.get("phase") == "season" else 0
    ctx = context(save, with_records=bool(week))
    return {k: eligible_teams(k, ctx["strengths"], ctx["qbs"], ctx["records"], champion, ctx["last_wins"]) for k in SCENARIOS if k != "standard" and stage_of(k) == week}


def pick_team(scenario, strengths, champion=None):
    """Équipe imposée par le scénario : la plus forte (QB blessé, three-peat : le dernier champion s'il existe) ou la plus faible."""
    ranked = sorted(strengths, key=strengths.get)
    if scenario == "rebuild":
        return ranked[0]
    if scenario == "cap_hell":
        return ranked[len(ranked) // 2]                  # une équipe du milieu de tableau
    if scenario == "young_qb":
        return ranked[len(ranked) // 4]                  # une équipe plutôt faible
    if scenario == "playoff_race":
        return ranked[int(len(ranked) * 0.6)]            # une bonne équipe, pas une favorite
    if scenario == "three_peat" and champion in strengths:
        return champion
    return ranked[-1]


def plan_bad_contracts(players, payroll, cap, n=BAD_CONTRACTS, target=0.99):
    """
    Mauvais contrats d'un scénario « Cap Hell » : `players` = liste de dicts (player_id, grade, salary, ask) de l'équipe. On choisit n
    joueurs du milieu de l'effectif (ni stars ni fond de banc) et on gonfle leurs salaires pour que la masse salariale approche
    `target` x plafond (au moins deux fois leur valeur de marché). Retourne {player_id: (nouveau salaire, années)}.
    """
    ranked = sorted(players, key=lambda p: -p["grade"])
    pool = ranked[8:8 + 3 * n] if len(ranked) > 8 + n else ranked
    chosen = pool[:n]
    extra = max(0.0, target * cap - payroll)
    out = {}
    for i, p in enumerate(chosen):
        salary = max(p["salary"] + extra / max(len(chosen), 1), 2.0 * p["ask"])
        out[p["player_id"]] = (int(round(salary, -3)), 3 + (i % 2))
    return out


def _bad_contracts(save, ratings):
    from Game.core import market
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    ti = save["team_index"]
    ask = market(save, ratings)
    mine = rt[rt["team"] == ti].merge(ratings[["player_id", "grade"]], left_on="player", right_on="player_id")
    sal = ct[ct["Team"] == ti].drop_duplicates("Player").set_index("Player")["Offer"]
    players = [{"player_id": r.player_id, "grade": float(r.grade), "salary": float(sal.get(r.player_id, 0)), "ask": float(ask.get(r.player_id, 1e6))}
               for r in mine.itertuples()]
    plan = plan_bad_contracts(players, float(sal.sum()), float(save["cap"]))
    for pid, (salary, years) in plan.items():
        ct.loc[ct["Player"] == pid, "Offer"] = salary
        rt.loc[rt["player"] == pid, "contract"] = years
    ct.to_csv("Rosters/contracts.csv", index=False)
    rt.to_csv("Rosters/roster_table.csv", index=False)


def _young_qb(save, ratings, attributes, wbp):
    """Le meilleur QB de l'équipe devient un jeune de 22 ans à fort potentiel sur un petit contrat de 4 ans. Retourne (ratings, id)."""
    from Players.players_progression import compute_grades
    ti = save["team_index"]
    rt = pd.read_csv("Rosters/roster_table.csv")
    mine = ratings[ratings["player_id"].isin(rt[rt["team"] == ti]["player"]) & (ratings["position"] == "QB")]
    if mine.empty:
        return ratings, None
    row = mine.sort_values("grade", ascending=False).iloc[0]
    pid = row["player_id"]
    delta = int(round(YOUNG_QB_NOW - float(row["grade"])))
    ratings = shift_players(ratings, {pid}, delta, attributes, compute_grades, wbp)
    ratings.loc[ratings["player_id"] == pid, ["age", "exp"]] = [22, 1]
    ratings.loc[ratings["player_id"] == pid, "durability"] = max(float(row.get("durability", 0) or 0), YOUNG_QB_DURABILITY)       # pas fragile : aucune blessure en vue
    if "drive" not in ratings.columns:
        ratings["drive"] = np.nan
    ratings.loc[ratings["player_id"] == pid, "drive"] = max(float(row.get("drive", 0) or 0), YOUNG_QB_DRIVE)                      # très bon drive : il progresse vite
    status = load_status()                                                  # dossier médical vierge : ni blessure en cours, ni séquelles, ni usure
    mask_s = status["player_id"] == pid
    if mask_s.any():
        for col in [c for c in status.columns if c in ("injured_weeks", "injury_total", "wear", "idle_weeks") or c.startswith("bd_")]:
            status.loc[mask_s, col] = 0
        write_status(status)
    pot = pd.read_csv("Players/all_players_potentials.csv")
    cols = [a for a in attributes if a in pot.columns]
    mask = (pot["player_id"] == pid).values
    current_pot = float(pot.loc[mask, "potential_grade"].iloc[0]) if mask.any() else YOUNG_QB_NOW
    pot_delta = int(round(YOUNG_QB_CEILING - current_pot))
    sub = pot.loc[mask, cols].astype(float)
    pot.loc[mask, cols] = np.where(sub > 10, np.clip(sub + pot_delta, 1, 99), sub)
    pot["potential_grade"] = compute_grades(pot, wbp)
    pot.to_csv("Players/all_players_potentials.csv", index=False)
    ct = pd.read_csv("Rosters/contracts.csv")
    from Game import economy
    ct.loc[ct["Player"] == pid, "Offer"] = int(economy.min_salary(save["year"]) * 1.5)
    rt.loc[rt["player"] == pid, "contract"] = 4
    ct.to_csv("Rosters/contracts.csv", index=False)
    rt.to_csv("Rosters/roster_table.csv", index=False)
    return ratings, pid


BUILD_VERSION = 5          # à incrémenter quand la construction d'un scénario change : les presets plus anciens sont reconstruits


def grant_top_pick(save):
    """Reconstruction : l'équipe récupère le tout premier choix du 1er tour (celui du plus mauvais bilan de la saison passée)."""
    year = int(save["year"])
    order = pd.read_csv("Draft/draft_order.csv")
    first = order[(order["Round"] == 1)].sort_values("Pick").iloc[0]["Teams"]
    mine = save["team"]
    if first == mine:
        return
    dc = pd.read_csv("Rosters/draft_capital.csv")
    rows = (dc["Year"] == year) & (dc["Round"] == 1)
    a = rows & (dc["Owner"] == first)
    b = rows & (dc["Owner"] == mine)
    dc.loc[a, "Owner"] = mine
    dc.loc[b, "Owner"] = first
    dc.to_csv("Rosters/draft_capital.csv", index=False)
    import Draft.generate_draft_order as generate_draft_order
    generate_draft_order.main(year=year)


def preset_name(scenario):
    return f"scenario_{scenario}"


def apply(save, scenario, progress=lambda m: None):
    """Applique un scénario à la partie qui vient de démarrer (équipe choisie, phase de re-signatures) : données puis objectif."""
    if scenario in (None, "", "standard"):
        save["scenario"] = {"id": "standard"}
        return save
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown scenario: {scenario}")
    save["scenario"] = {"id": scenario, "seasons_left": SCENARIOS[scenario]["seasons"], "titles": 0, "playoffs": 0, "done": None,
                        "protected": PROTECTED_SEASONS.get(scenario, 0)}
    save["patience"] = START_PATIENCE[scenario]
    from Players.players_progression import _weights_by_position, compute_grades
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    mine = ratings[ratings["player_id"].isin(rt[rt["team"] == save["team_index"]]["player"])]
    attributes = pd.read_csv("Players/attribute_cat.csv", sep=";")["Attribute"].tolist()
    wbp = _weights_by_position(pd.read_csv("Players/Players_weights.csv", sep=";"))
    if scenario == "cap_hell":
        _bad_contracts(save, ratings)
    elif scenario == "young_qb":
        ratings, qb = _young_qb(save, ratings, attributes, wbp)
        save["scenario"]["qb_id"] = qb
    if scenario in ("cap_hell", "young_qb", "playoff_race", "rebuild", "three_peat"):
        pass                                     # « Rebuild » et « Dynasty » : aucun malus ni bonus sur les joueurs (l'équipe est déjà ce qu'elle est)
    elif scenario == "qb_out":                   # un remplaçant très faible derrière la star
        qbs = mine[mine["position"] == "QB"].sort_values("grade", ascending=False)
        ratings = shift_players(ratings, set(qbs["player_id"].iloc[1:]), BACKUP_QB_SHIFT, attributes, compute_grades, wbp)
    else:
        top = mine.sort_values("grade", ascending=False).head(AFFECTED)["player_id"]
        ratings = shift_players(ratings, set(top), RUIN_SHIFT if scenario == "rebuild" else BOOST_SHIFT, attributes, compute_grades, wbp)
    ratings.to_csv("Players/all_players_ratings.csv", index=False)
    progress("Scenario: updating evaluations...")
    import Teams.team_needs_generate as team_needs_generate
    import Teams.team_players_eval as team_players_eval
    team_players_eval.main()
    team_needs_generate.main()
    if scenario == "qb_out" and int(save.get("week") or 0) >= QB_OUT_AFTER_WEEK:       # départ après la semaine 3 : la blessure est déjà arrivée
        injure_star_qb(save)
    return save


def protected_patience(save, patience):
    """Patience en fin de saison : au maximum tant que le scénario protège le propriétaire (« Rebuild » : 3 saisons) ; sinon inchangée."""
    sc = save.get("scenario") or {}
    if int(sc.get("protected") or 0) > 0:
        sc["protected"] = int(sc["protected"]) - 1
        return MAX_PATIENCE
    return patience


def owner_expected(save, default):
    return float(EXPECTED.get(save.get("scenario", {}).get("id"), default))


def after_season(save, entry):
    """Met à jour l'objectif du scénario en fin de saison (entry : ligne de carrière de la saison). Retourne l'état."""
    sc = save.get("scenario")
    if not sc or sc.get("id") in (None, "standard") or sc.get("done") is not None:
        return sc
    stage = entry["stage"]
    made = stage != "Did not qualify"
    sc["playoffs"] += int(made)
    sc["titles"] = sc["titles"] + 1 if stage == "Champion" else sc["titles"]
    sc["seasons_left"] -= 1
    if sc["id"] == "three_peat":
        sc["done"] = "won" if sc["titles"] >= DYNASTY_TITLES else ("lost" if sc["titles"] + max(0, sc["seasons_left"]) < DYNASTY_TITLES else None)      # perdu dès que 3 titres ne sont plus atteignables
    elif sc["id"] in ("rebuild", "qb_out", "playoff_race"):
        sc["done"] = "won" if sc["playoffs"] >= 1 else ("lost" if sc["seasons_left"] <= 0 else None)
    elif sc["id"] == "cap_hell":
        space = _cap_space_ratio(save)
        sc["cap_space"] = round(space, 3)
        sc["done"] = "won" if (sc["playoffs"] >= 1 and space >= CAP_SPACE_GOAL) else None
    elif sc["id"] == "young_qb":
        kept = _still_on_team(save, sc.get("qb_id"))
        sc["done"] = "lost" if not kept else ("won" if sc["playoffs"] >= 1 else None)
    if sc["done"] is None and sc["seasons_left"] <= 0:
        sc["done"] = "lost"
    return sc


def _cap_space_ratio(save):
    """Marge sous le plafond de votre équipe en part du plafond (contrats actuels, masse salariale morte comprise)."""
    ct = pd.read_csv("Rosters/contracts.csv")
    payroll = float(ct[ct["Team"] == save["team_index"]]["Offer"].sum())
    return (float(save["cap"]) - payroll) / float(save["cap"])


def _still_on_team(save, player_id):
    if not player_id:
        return True
    rt = pd.read_csv("Rosters/roster_table.csv")
    return bool(((rt["team"] == save["team_index"]) & (rt["player"] == player_id)).any())


def progress_view(save):
    sc = save.get("scenario")
    if not sc or sc.get("id") in (None, "standard"):
        return None
    info = SCENARIOS[sc["id"]]
    return {**sc, "label": info["label"], "detail": info["detail"]}


def injure_star_qb(save):
    """Le QB titulaire de votre équipe est blessé pour le reste de la saison."""
    sc = save.get("scenario") or {}
    if sc.get("id") != "qb_out" or sc.get("event"):
        return
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    mine = ratings[ratings["player_id"].isin(rt[rt["team"] == save["team_index"]]["player"]) & (ratings["position"] == "QB")]
    if mine.empty:
        return
    qb = mine.sort_values("grade", ascending=False).iloc[0]
    status = PS.ensure(load_status(), ratings, [qb["player_id"]])
    mask = status["player_id"] == qb["player_id"]
    status.loc[mask, "injured_weeks"] = PS.SEASON_ENDING_WEEKS
    status.loc[mask, "injury_total"] = PS.SEASON_ENDING_WEEKS
    write_status(status)
    sc["event"] = f"{qb['name']} (QB) is injured for the rest of the season."


def _qb_out_hook(save, week):
    if week == QB_OUT_AFTER_WEEK:
        injure_star_qb(save)


qb_out_hook = _qb_out_hook
season.WEEK_HOOKS[:] = [h for h in season.WEEK_HOOKS if getattr(h, "__name__", "") != "_qb_out_hook"] + [_qb_out_hook]
