"""
Forme, blessures et prolongations des joueurs en cours de saison (logique pure sur DataFrames).

  * production (0-100, 50 = attendu) : mise à jour chaque semaine selon le niveau réel du joueur à son poste, la
    performance de son équipe (attaque pour les postes offensifs, défense pour les postes défensifs) et la chance ;
    moyenne mobile : un joueur en forme voit son prix de prolongation monter, un joueur en méforme le voit baisser ;
  * blessures : tirage hebdomadaire selon le poste, la durabilité et le rôle ; un joueur blessé ne joue pas et son prix
    baisse tant qu'il est absent ;
  * refus de prolonger : certains joueurs en dernière année de contrat refusent de prolonger avec leur équipe, qui a alors
    davantage envie de les échanger (voir Game/player_trading.py).
"""
import numpy as np
import pandas as pd


STATUS_PATH = "Players/player_status.csv"
COLUMNS = ["player_id", "production", "games", "injured_weeks", "injury_total", "refuses_extension", "ask_prev", "wear"]

OFFENSE = {"QB", "RB", "FB", "WR", "TE", "OL"}
DEFENSE = {"DL", "LB", "CB", "S"}

# probabilité de blessure par semaine pour un titulaire de durabilité 60 (x(1,6 - durabilité/100) ; remplaçants x0,35)
BASE_INJURY = {"QB": 0.030, "RB": 0.060, "FB": 0.055, "WR": 0.050, "TE": 0.050, "OL": 0.045, "DL": 0.055, "LB": 0.060,
               "CB": 0.055, "S": 0.050, "K": 0.008, "P": 0.008}
BENCH_EXPOSURE = 0.35
SEASON_ENDING_WEEKS = 17
PRODUCTION_ALPHA = 0.30            # poids de la dernière semaine dans la moyenne mobile
PRODUCTION_SKILL_WEIGHT = 9.0      # points de production par écart-type de niveau (titulaires)
PRODUCTION_TEAM_WEIGHT = 5.0       # points par écart-type de performance d'équipe
PRODUCTION_NOISE = 9.0
REFUSAL_BASE = 0.30
PERSUASION_PREMIUM = 1.30          # un joueur qui refuse accepte quand même s'il reçoit 130 % de son prix

# --- usure (wear & tear) : la charge de jeu s'accumule semaine après semaine ; le repos, la semaine de bye et le staff médical la font baisser
WEAR_LOAD = {"QB": 4.0, "RB": 10.0, "WR": 7.0, "TE": 7.0, "OL": 7.0, "DL": 9.0, "LB": 8.0, "CB": 8.0, "S": 7.0, "K": 1.0, "P": 1.0}   # usure ajoutée par un match de titulaire
WEAR_BENCH = 0.3                   # un remplaçant s'use bien moins
WEAR_RECOVERY = 0.85               # part de l'usure conservée d'une semaine à l'autre (staff médical / plan « récupération » : recovery < 1 = l'usure retombe plus vite)
WEAR_BYE_RECOVERY = 0.55           # semaine de repos ou blessé : l'usure fond
WEAR_AGE_START, WEAR_AGE_SLOPE = 25, 0.10      # après 25 ans, +10 % de charge par an : les vieux s'usent vite et sont plus souvent out
WEAR_OFFSEASON_KEEP = 0.15         # il en reste 15 % après l'intersaison
WEAR_INJURY = 0.0045               # blessure d'usure par semaine pour un titulaire à 50 d'usure (croît au carré)
WEAR_RISK = {"RB": 1.5, "FB": 1.35, "TE": 1.15, "LB": 1.1, "DL": 1.1, "CB": 1.05, "QB": 0.6, "K": 0.2, "P": 0.2, "LS": 0.2}   # un RB encaisse plus de contacts : une blessure d'usure plus probable à usure égale (1,0 par défaut)
WEAR_INJURY_AGE_SLOPE = 0.08      # après 26 ans, +8 % de risque de blessure d'usure par an
WEAR_MAX = 100.0
WEAR_ST_SNAP = 0.14               # usure ajoutée par action d'équipes spéciales (une vingtaine par match : un titulaire qui y joue s'use nettement plus)
TOUCH_NORMAL = {"RB": 18.0, "WR": 6.0, "TE": 4.0, "QB": 4.0}       # courses + réceptions d'un match « ordinaire » : charge normale
TOUCH_FACTOR_RANGE = (0.6, 1.9)                                      # une charge moitié moindre use 0,6 x, 35 courses presque 2 x



DAY_REST_KEEP = 0.99               # un créneau de repos en plus (ou en moins) que la semaine type : l'usure fond (ou reste) de 1 %


def _day_unit(pos, starter, age) -> float:
    """Charge d'un match pour ce joueur (poste, titulaire ou non, âge) : l'unité de l'usure des créneaux d'entraînement."""
    return WEAR_LOAD.get(pos, 6.0) * (1.0 if starter else WEAR_BENCH) * (1.0 + WEAR_AGE_SLOPE * max(0, int(age) - WEAR_AGE_START))


def empty_status():
    return pd.DataFrame({"player_id": pd.Series(dtype=str), "production": pd.Series(dtype=float), "games": pd.Series(dtype=int),
                         "injured_weeks": pd.Series(dtype=int), "injury_total": pd.Series(dtype=int),
                         "refuses_extension": pd.Series(dtype=bool), "ask_prev": pd.Series(dtype=float), "wear": pd.Series(dtype=float)})


def ensure(status, ratings, player_ids):
    """Ajoute une ligne neutre (ou héritée de la production universitaire) pour chaque joueur qui n'en a pas."""
    status = status.copy()
    if "wear" not in status.columns:
        status["wear"] = 0.0
    known = set(status["player_id"])
    missing = [p for p in player_ids if p not in known]
    if not missing:
        return status
    r = ratings.drop_duplicates("player_id").set_index("player_id")
    college = r["production"] if "production" in r.columns else pd.Series(dtype=float)
    rows = []
    for pid in missing:
        c = college.get(pid)
        prior = 50.0 if c is None or pd.isna(c) else 50.0 + 0.3 * (float(c) - 50.0)
        rows.append({"player_id": pid, "production": prior, "games": 0, "injured_weeks": 0, "injury_total": 0,
                     "refuses_extension": False, "ask_prev": np.nan, "wear": 0.0})
    return pd.concat([status, pd.DataFrame(rows)], ignore_index=True)


def new_season(status, wear_keep=None):
    """Nouvelle saison : la forme se regroupe vers la moyenne (moitié), les blessés guérissent, les refus sont effacés. `wear_keep` : part de l'usure conservée
    (Game/season_calendar.offseason_keep : une saison qui démarre plus tôt laisse moins de repos) ; None = la valeur de référence."""
    status = status.copy()
    status["production"] = 25.0 + 0.5 * status["production"]
    status["games"] = 0
    status["injured_weeks"] = 0
    status["injury_total"] = 0
    status["refuses_extension"] = False
    status["ask_prev"] = np.nan
    if "wear" in status.columns:
        status["wear"] = status["wear"].fillna(0.0) * (WEAR_OFFSEASON_KEEP if wear_keep is None else wear_keep)
    from Game import body
    return body.offseason(status)


def draw_refusals(status, players, rng):
    """
    Tire, pour chaque joueur en dernière année de contrat, s'il refuse de prolonger avec son équipe.
    players : DataFrame (player_id, years, grade_rank_fraction, team_win_pct) ; 0 = meilleur du poste.
    Plus le joueur est bon (il vise le marché) et plus l'équipe perd, plus le refus est probable.
    """
    status = status.copy().set_index("player_id")
    for _, p in players.iterrows():
        if p["player_id"] not in status.index:
            continue
        if int(p["years"]) > 1:
            status.loc[p["player_id"], "refuses_extension"] = False
            continue
        prob = REFUSAL_BASE + 0.12 * (1 - float(p["grade_rank_fraction"])) + 0.10 * (0.5 - float(p["team_win_pct"]))
        status.loc[p["player_id"], "refuses_extension"] = bool(rng.random() < float(np.clip(prob, 0.05, 0.7)))
    return status.reset_index()


def injury_severity(rng):
    """Durée d'absence d'un joueur blessé (semaines)."""
    r = rng.random()
    if r < 0.70:
        return int(rng.integers(1, 4))
    if r < 0.92:
        return int(rng.integers(4, 9))
    return SEASON_ENDING_WEEKS


def injury_weeks(position, durability, starter, rng, risk=1.0):
    """Nombre de semaines d'absence tiré pour ce joueur cette semaine (0 = pas de blessure). `risk` : prévention du physio."""
    p = BASE_INJURY.get(position, 0.05) * (1.6 - float(durability) / 100.0) * (1.0 if starter else BENCH_EXPOSURE) * float(risk)
    if rng.random() >= p:
        return 0
    return injury_severity(rng)


TRAINING_INJURY_RATE = 0.0035       # par joueur et par semaine à l'entraînement (bien plus bas qu'en match) ; x risque du physio x charge d'entraînement


def training_injury_weeks(durability, starter, rng, risk=1.0, intensity=1.0, rate=None):
    """Blessure survenue à l'entraînement (0 = aucune). Moins grave qu'en match : une blessure de fin de saison est souvent ramenée à 4-8 semaines."""
    p = (TRAINING_INJURY_RATE if rate is None else rate) * (1.6 - float(durability) / 100.0) * (1.0 if starter else BENCH_EXPOSURE) * float(risk) * float(intensity)
    if rng.random() >= min(1.0, p):
        return 0
    weeks = injury_severity(rng)
    if weeks >= SEASON_ENDING_WEEKS and rng.random() < 0.6:
        weeks = int(rng.integers(4, 9))
    return weeks


def touch_factor(position, touches):
    """Multiplicateur de l'usure selon la charge du match (courses + réceptions) ; 1 sans donnée ou pour les postes sans ballon."""
    normal = TOUCH_NORMAL.get(position)
    if normal is None or touches is None:
        return 1.0
    lo, hi = TOUCH_FACTOR_RANGE
    return max(lo, min(hi, 0.6 + 0.4 * float(touches) / normal))


def week_update(status, players, contexts, rng, measured=None, staff=None, game_injuries=None, training_rate=None, touches=None, st_snaps=None, rested=None,
                load_scale=1.0, rest_days=None):
    """
    Met à jour forme et blessures après une semaine de matchs. `load_scale` : part de la charge d'un match complet (match de pré-saison : les titulaires jouent un ou deux quarts) ;
    `rest_days` : {équipe: jours écoulés depuis son match précédent} (7 par défaut : une semaine courte, jeudi, laisse moins de temps à l'usure pour retomber).
    players  : DataFrame (player_id, position, grade, durability, team, starter) des joueurs sous contrat ;
    contexts : {équipe: (z attaque, z défense)} de la semaine ; équipes sans match (bye) absentes ;
    measured : {player_id: note de performance 0-100} tirée des vraies statistiques du match (voir Game/stats.py) : elle
    pèse pour 70 % de la forme de la semaine, le reste venant du niveau du joueur et de la performance de l'équipe ;
    staff    : {équipe: profil} (Game/coaching.py) : bonus de forme du coordinateur et du schéma, durée des blessures.
    game_injuries : ensemble des joueurs blessés PENDANT les matchs de la semaine (moteur de match) ; s'il est fourni, ce sont eux
    (et eux seuls) qui se blessent, avec la durée tirée par injury_severity ; sinon les blessures sont tirées au hasard comme avant.
    Les joueurs qui jouent peuvent aussi se blesser à l'entraînement (training_injury_weeks ; `training_intensity` du profil de l'équipe).
    st_snaps : {player_id: actions d'équipes spéciales du match} : chaque action ajoute de l'usure (WEAR_ST_SNAP), même à un remplaçant.
    touches : {player_id: courses + réceptions du match} : l'usure d'un RB / WR / TE dépend de sa charge réelle (voir touch_factor).
    Retourne (status mis à jour, liste des nouvelles blessures [{player_id, weeks, cause}]).
    """
    status = status.copy().set_index("player_id")
    injuries = []
    # niveau relatif à son poste parmi les titulaires de la ligue
    starters = players[players["starter"]]
    stats = starters.groupby("position")["grade"].agg(["mean", "std"]).replace(0, 1).fillna(1)
    stat_mean, stat_std = stats["mean"].to_dict(), stats["std"].to_dict()
    # colonnes de l'état en tableaux numpy (bien plus rapide que des status.loc[...] joueur par joueur) ; réécrites en fin de fonction
    position_of = {pid: i for i, pid in reversed(list(enumerate(status.index)))}
    production = status["production"].to_numpy(dtype=float).copy()
    games = status["games"].fillna(0).to_numpy(dtype=np.int64).copy()
    injured = status["injured_weeks"].fillna(0).to_numpy(dtype=np.int64).copy()
    injury_total = status["injury_total"].fillna(0).to_numpy(dtype=np.int64).copy()
    durabilities = players["durability"].tolist() if "durability" in players.columns else [75] * len(players)
    ages = players["age"].tolist() if "age" in players.columns else [26] * len(players)
    if "wear" not in status.columns:
        status["wear"] = 0.0
    wear = status["wear"].fillna(0.0).to_numpy(dtype=float).copy()
    from Game import body
    status = body.ensure_columns(status)
    damage = {p: status[c].to_numpy(dtype=float).copy() for p, c in body.COLUMNS.items()}        # séquelles par zone du corps
    from Game import coaching
    profiles = staff or {}
    for pid, team, pos, grade, starter, durability, age in zip(players["player_id"], players["team"], players["position"], players["grade"],
                                                              players["starter"], durabilities, ages):
        i = position_of.get(pid)
        if i is None:
            continue
        if injured[i] > 0:                                 # absent cette semaine : il guérit, aucune production
            injured[i] -= 1
            wear[i] *= WEAR_BYE_RECOVERY
            continue
        if team not in contexts or (rested and pid in rested):      # semaine de repos (bye) ou titulaire ménagé
            wear[i] *= WEAR_BYE_RECOVERY
            continue
        recovery = float(profiles.get(team, {}).get("recovery", 1.0) or 1.0)
        dmg_row = {p: damage[p][i] for p in body.PARTS}
        frag = body.fragility_excess(body.ratings_of(pid, durability, dmg_row)) if any(v > 0 for v in dmg_row.values()) else 0.0
        load = (WEAR_LOAD.get(pos, 6.0) * (1.0 if starter else WEAR_BENCH) * (1.0 + WEAR_AGE_SLOPE * max(0, int(age) - WEAR_AGE_START))
                * load_scale * touch_factor(pos, (touches or {}).get(pid, 0) if touches is not None else None)
                + WEAR_ST_SNAP * float((st_snaps or {}).get(pid, 0)))
        days = float((rest_days or {}).get(team, 7.0))
        wear[i] = min(WEAR_MAX, wear[i] * WEAR_RECOVERY ** (days / 7.0 / max(0.5, recovery)) + load)
        dw = profiles.get(team, {}).get("day_wear")
        if dw:                                             # calendrier jour par jour : la charge et le repos de la semaine par rapport à la semaine type (neutre)
            wear[i] = float(np.clip((wear[i] + _day_unit(pos, starter, age) * dw["load"]) * DAY_REST_KEEP ** dw["rests"], 0.0, WEAR_MAX))
        off_z, def_z = contexts[team]
        ctx = off_z if pos in OFFENSE else (def_z if pos in DEFENSE else 0.0)
        z = 0.0
        if pos in stat_mean:
            z = (float(grade) - stat_mean[pos]) / stat_std[pos]
        if measured is not None and pid in measured:
            perf = 0.7 * float(measured[pid]) + 0.3 * (50 + PRODUCTION_SKILL_WEIGHT * z + PRODUCTION_TEAM_WEIGHT * ctx)
        else:
            perf = 50 + PRODUCTION_SKILL_WEIGHT * z + PRODUCTION_TEAM_WEIGHT * ctx + rng.normal(0, PRODUCTION_NOISE)
        if not starter and (measured is None or pid not in measured):
            perf = 50 + 0.4 * (perf - 50)                    # petit rôle : performances peu lisibles
        if staff and starter:
            perf += coaching.form_bonus(staff.get(team), pos, z)
        perf = float(np.clip(perf, 0, 100))
        production[i] = (1 - PRODUCTION_ALPHA) * production[i] + PRODUCTION_ALPHA * perf
        games[i] += 1
        cause = "match"
        profile = profiles.get(team, {})
        seen = game_injuries.get(pid) if isinstance(game_injuries, dict) else None      # diagnostic déjà posé pendant le match (Game/injury_draw.py)
        if game_injuries is not None:
            if seen:
                weeks = int(seen["weeks"])
            else:
                weeks = injury_severity(rng) if pid in game_injuries and rng.random() < min(1.0, profile.get("injury_risk", 1.0)) else 0
            if not weeks:
                weeks = training_injury_weeks(durability, bool(starter), rng, profile.get("injury_risk", 1.0), profile.get("training_intensity", 1.0),
                                              training_rate)
                cause = "training" if weeks else "match"
        else:
            weeks = injury_weeks(pos, durability, bool(starter), rng, profile.get("injury_risk", 1.0))
        if not weeks and starter and rng.random() < (WEAR_INJURY * ((wear[i] / 50.0) ** 2 + 6.0 * frag) * (1.6 - float(durability) / 100.0) * float(profile.get("injury_risk", 1.0)) * WEAR_RISK.get(pos, 1.0)
                                                  * (1.0 + WEAR_INJURY_AGE_SLOPE * max(0, int(age) - 26))):
            weeks, cause = min(injury_severity(rng), 8), "wear"           # blessure d'usure : un joueur épuisé se blesse plus facilement
        part, complication = None, False
        diagnosed = bool(weeks and seen and seen["weeks"] and cause == "match")
        if diagnosed:
            part, complication = seen["part"], bool(seen["complication"])
            damage[part][i] += float(seen["hit"])
        elif weeks:                                         # zone du corps touchée, séquelles et éventuelles complications (Game/body.py)
            dmg_row = {p: damage[p][i] for p in body.PARTS}
            part, weeks, complication = body.injure(pid, pos, durability, weeks, dmg_row, rng)
            for p_ in body.PARTS:
                damage[p_][i] = dmg_row[p_]
        if staff and weeks and weeks < SEASON_ENDING_WEEKS and not diagnosed:
            weeks = coaching.injury_duration(staff.get(team), weeks)
        if weeks:
            from Game import traits
            weeks = traits.plays_hurt(pid, pos, weeks, rng)
        if weeks:
            injured[i] = weeks
            injury_total[i] = weeks
            injuries.append({"player_id": pid, "weeks": int(weeks), "cause": cause, "part": part, "complication": complication})
    status["production"], status["games"] = production, games
    status["wear"] = wear
    for p_, c_ in body.COLUMNS.items():
        status[c_] = damage[p_]
    status["injured_weeks"], status["injury_total"] = injured, injury_total
    return status.reset_index(), injuries


CAMP_LOAD = 0.45                   # charge d'une semaine de training camp par rapport à un match de titulaire (séances, contacts : elle use moins qu'un match mais elle dure des semaines)
CAMP_BENCH = 0.8                   # au camp, les remplaçants travaillent presque autant que les titulaires (ils jouent les matchs de pré-saison)


def camp_week(status, players, staff=None, intensity=1.0, team_intensity=None):
    """
    Une semaine de training camp : l'usure retombe d'une semaine (comme entre deux matchs) puis la charge du camp s'ajoute, selon le poste, l'âge et le staff médical.
    `intensity` : 1,0 = camp normal ; `team_intensity` : {équipe: multiplicateur} (les créneaux du calendrier de votre équipe). Les blessés guérissent (leur usure fond) ; aucun blessé nouveau ici (les blessures de camp viennent de l'entraînement du match).
    players : DataFrame (player_id, position, age, team, starter).
    """
    status = status.copy().set_index("player_id")
    if "wear" not in status.columns:
        status["wear"] = 0.0
    wear = status["wear"].fillna(0.0).astype(float)
    injured = status["injured_weeks"].fillna(0).astype(int) if "injured_weeks" in status.columns else None
    profiles = staff or {}
    ages = players["age"] if "age" in players.columns else None
    for row in players.itertuples():
        pid = row.player_id
        if pid not in wear.index:
            continue
        recovery = float(profiles.get(row.team, {}).get("recovery", 1.0) or 1.0)
        if injured is not None and injured.get(pid, 0) > 0:
            wear[pid] *= WEAR_BYE_RECOVERY
            continue
        age = int(getattr(row, "age", 26) or 26) if ages is not None else 26
        load = (WEAR_LOAD.get(row.position, 6.0) * CAMP_LOAD * (1.0 if row.starter else CAMP_BENCH) * (1.0 + WEAR_AGE_SLOPE * max(0, age - WEAR_AGE_START)) * intensity * float((team_intensity or {}).get(row.team, 1.0)))
        wear[pid] = min(WEAR_MAX, wear[pid] * WEAR_RECOVERY ** (1.0 / max(0.5, recovery)) + load)
    status["wear"] = wear
    return status.reset_index()


def extension_decision(ask, offer, refuses):
    """Un joueur accepte une prolongation s'il reçoit au moins 98 % de son prix ; un refus se force à 130 %."""
    if refuses and offer < ask * PERSUASION_PREMIUM:
        return False, "Refuses to re-sign with this team this season (would require an offer much higher than his price)"
    if offer < ask * 0.98:
        return False, "insufficient offer"
    return True, ""


def ai_extension_candidates(players, status, rng, weekly_probability=0.10):
    """
    Joueurs d'équipes IA (en dernière année, ne refusant pas) qui prolongent cette semaine.
    players : DataFrame (player_id, years, starter, age).
    """
    known = dict(zip(status["player_id"], zip(status["refuses_extension"].tolist(), status["injured_weeks"].tolist())))
    out = []
    for pid, years, starter in zip(players["player_id"].tolist(), players["years"].tolist(), players["starter"].tolist()):
        if int(years) != 1 or pid not in known or bool(known[pid][0]):
            continue
        if known[pid][1] > 0:
            continue
        prob = weekly_probability * (1.5 if starter else 0.5)
        if rng.random() < prob:
            out.append(pid)
    return out


def extension_years(age, rng):
    if age <= 26:
        return int(rng.integers(3, 6))
    if age <= 29:
        return int(rng.integers(2, 5))
    return int(rng.integers(1, 3))
