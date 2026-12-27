"""
Entraînements pendant la saison : l'arbitrage entre le playbook et l'entraînement personnel.

Chaque semaine, une équipe partage son temps d'entraînement :
    playbook        les jeux du coaches meeting progressent (Game/playbook_learning.week_update : taux x part playbook / 50 %) ;
    personnel       les joueurs progressent sur leurs attributs techniques et mentaux (un peu sur les attributs de force), vers leur potentiel.
La part playbook se règle au coaches meeting (save["training_focus"], 25 / 50 / 75 % ; 50 % par défaut, comme les équipes IA).

Équipes spéciales : une part du temps (save["st_practice"] : 0 / 10 / 20 %, 10 % par défaut et pour les IA) est prise sur le reste
(playbook et personnel diminuent d'autant : facteur (100 - part ST) / 90). Elle fait monter chaque semaine la préparation des équipes
spéciales de l'équipe (Teams/st_readiness.csv, 0-100) vers une cible (50 + 2,5 x part, +/- 5 selon le teaching du coordinateur ST) ;
la préparation joue en match comme le teaching du coordinateur (FootballEngine/game.py : _st_bonus) : distance des dégagements,
field goals, touchbacks, retours et couverture, onside kicks. À 20 % toute la saison : ~+25 points de préparation sur une équipe IA.

Progression personnelle (par semaine, par attribut, +1 point avec une probabilité) :
    BASE x (part personnelle / 50 %) x âge (jeunes > vétérans) x drive (trait caché) x teaching du coach de poste x poids de l'attribut
    x marge jusqu'au potentiel (rien au-delà du potentiel).
Sur une saison à 50 %, un jeune joueur loin de son potentiel gagne environ +1 point par attribut entraînable ; un vétéran de 31 ans, +0,3.
La progression d'intersaison (Players/players_progression.py) reste inchangée et plafonnée par le potentiel : ce qui est acquis en saison
réduit la marge restante.
"""
import numpy as np
import pandas as pd

from Game.core import write_save

SHARES = {"playbook": 75, "balanced": 50, "personal": 25}
DEFAULT_SHARE = 50
BASE = 0.060
# attributs entraînables et leur poids (ce qui ne s'entraîne pas en semaine : vitesse, taille, bras, durabilité, learning)
TRAINABLE = {"awareness": 1.0, "vision": 1.0, "zone_coverage": 1.0, "accuracy": 1.0, "agility": 1.0, "carrying": 1.0, "catching": 1.0,
             "route running": 1.0, "pass_block_footwork": 1.0, "run_block_footwork": 1.0, "tackle": 1.0, "pass_rush_technique": 1.0,
             "block_shedding": 1.0, "man_coverage": 1.0, "kick_accuracy": 1.0,
             "strength": 0.5, "stamina": 0.5, "trucking": 0.5, "pass_block_strenght": 0.5, "run_block_strength": 0.5, "pass_rush_strength": 0.5,
             "kick_power": 0.3}
POSITION_COACH = {"QB": "QB", "RB": "RB", "FB": "RB", "WR": "WR", "TE": "TE", "OL": "OL", "DL": "DL", "LB": "LB", "CB": "DB", "S": "DB", "K": "ST", "P": "ST"}


ST_LEVELS = {"light": 0, "normal": 10, "intense": 20}
DEFAULT_ST = 10
ST_PATH = "Teams/st_readiness.csv"           # lu par FootballEngine/roster.py (TeamSheet.st_ready)
ST_START = 70.0              # préparation au début de la saison (avant les semaines d'entraînement)
ST_RATE = 0.22               # part de l'écart à la cible comblée chaque semaine


def st_share(save, team=None):
    """Part du temps d'entraînement donnée aux équipes spéciales (en %)."""
    if team is None or team == save.get("team"):
        return _calendar_share(save, "st", int(save.get("st_practice", DEFAULT_ST)))
    return ai_st_share(team)


AI_ST_KNOWLEDGE = {}                  # {équipe: maîtrise moyenne des joueurs de ses unités ST}
ST_KNOWN_HIGH, ST_KNOWN_LOW = 70.0, 58.0       # au-dessus : les unités n'ont plus besoin de temps ; en dessous : elles en profitent le plus (voir st_advice)


def ai_st_share(team) -> int:
    """
    Part du temps d'entraînement qu'une équipe IA donne aux équipes spéciales. Elle vient de la philosophie du head coach (`st_focus` : 0 = attaque et défense d'abord,
    100 = équipes spéciales d'abord) corrigée par la valeur du staff : un coordinateur offensif ou défensif bien meilleur que celui des ST pousse à négliger les ST (0 %),
    un coordinateur ST dominant les fait travailler davantage (20 %) ; sinon 10 %.
    """
    level = DEFAULT_ST
    try:
        from FootballEngine import roster
        coaches = roster.coach_table().get(team) or {}
        hc, oc, dc, st = coaches.get("HC"), coaches.get("OC"), coaches.get("DC"), coaches.get("ST")
        if hc and oc and dc and st:
            side = max((oc.play_calling + oc.gameplanning) / 2.0, (dc.play_calling + dc.gameplanning) / 2.0)
            score = float(hc.st_focus) + 1.0 * (float(st.teaching) - side)        # philosophie du head coach, corrigée par ce que valent ses coordinateurs
            level = 0 if score < 32.0 else 20 if score > 68.0 else DEFAULT_ST
    except Exception:  # noqa: BLE001 - sans staff connu : réglage par défaut
        pass
    known = AI_ST_KNOWLEDGE.get(team)                         # ce que savent déjà les joueurs alignés (mis à jour chaque semaine, Game/playbook_learning) : même règle que le conseil donné au joueur
    if known is not None:
        if known >= ST_KNOWN_HIGH:
            level = max(0, level - DEFAULT_ST)
        elif known < ST_KNOWN_LOW:
            level = min(max(ST_LEVELS.values()), level + DEFAULT_ST)
    return level


def set_st_share(save, value):
    value = ST_LEVELS.get(value, value)
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise ValueError("Special teams share unknown.")
    if value not in ST_LEVELS.values():
        raise ValueError("Special teams share: 0, 10, or 20%.")
    save["st_practice"] = value
    write_save(save)
    return {"st_practice": value}


def _calendar_share(save, key: str, setting: int) -> int:
    """Votre équipe : tant que le calendrier jour par jour pilote l'entraînement, la part de temps vient de ses séances (Game/day_calendar.week_shares), plus du réglage."""
    from Game import day_calendar
    shares = day_calendar.week_shares(save)
    return int(round(shares[key])) if shares else setting


def time_factor(save, team=None) -> float:
    """Temps restant pour le playbook et l'entraînement personnel une fois les équipes spéciales et le football de situation servis (1 aux parts par défaut)."""
    mine = team is None or team == save.get("team")
    if mine:                                                         # les réglages, pas le calendrier : celui-ci pilote l'attaque, la défense garde son temps de playbook
        st, sit, nh = int(save.get("st_practice", DEFAULT_ST)), int(save.get("sit_practice", DEFAULT_SIT)), int(save.get("nh_practice", DEFAULT_NH))
    else:
        st, sit, nh = st_share(save, team), sit_share(save, team), nh_share(save, team)
    return (100.0 - st - sit - nh) / (100.0 - DEFAULT_ST - DEFAULT_SIT - DEFAULT_NH)


# ----------------------------------------------------------------------------- football de situation
# Une part du temps (save["sit_practice"] : 0 / 10 / 20 %, 10 % par défaut et pour les IA) est prise sur le playbook et l'entraînement personnel,
# comme les équipes spéciales. Elle fait monter la préparation de l'équipe à chaque situation (3e essai, courte distance / ligne de but,
# zone rouge, 2 minutes), en attaque et en défense (Teams/situational_readiness.csv), vers une cible qui dépend de la part et du coordinateur du côté
# (gameplanning) ; la vitesse dépend de son teaching. Les joueurs apprennent aussi la situation (clés « sit:* » du playbook,
# Game/playbook_learning._train_situations) et en jouant (snaps). Effet en match : FootballEngine/situations.py.
SIT_LEVELS = {"light": 0, "normal": 10, "intense": 20}
DEFAULT_SIT = 10
SIT_START = 70.0
SIT_RATE = 0.22


def sit_share(save, team=None) -> int:
    """Part du temps d'entraînement donnée au football de situation (en %) ; les équipes IA gardent la part par défaut."""
    if team is None or team == save.get("team"):
        return _calendar_share(save, "sit", int(save.get("sit_practice", DEFAULT_SIT)))
    return DEFAULT_SIT


def set_sit_share(save, value):
    value = SIT_LEVELS.get(value, value)
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise ValueError("Situational football share unknown.")
    if value not in SIT_LEVELS.values():
        raise ValueError("Situational football share: 0, 10, or 20%.")
    save["sit_practice"] = value
    write_save(save)
    return {"sit_practice": value}


NH_LEVELS = {"light": 0, "normal": 10, "intense": 20}
DEFAULT_NH = 10


def nh_share(save, team=None) -> int:
    """Part du temps d'entraînement donnée au no huddle (en %) ; les équipes IA gardent la part par défaut."""
    if team is None or team == save.get("team"):
        return _calendar_share(save, "nh", int(save.get("nh_practice", DEFAULT_NH)))
    return DEFAULT_NH


def set_nh_share(save, value):
    value = NH_LEVELS.get(value, value)
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise ValueError("No-huddle share unknown.")
    if value not in NH_LEVELS.values():
        raise ValueError("No-huddle share: 0, 10, or 20%.")
    save["nh_practice"] = value
    write_save(save)
    return {"nh_practice": value}


def nh_view(save):
    """Écran de la semaine : part du temps donnée au no huddle, jeux du paquet de votre OC et ce que vos titulaires en savent en no huddle (comparé au jeu normal)."""
    from FootballEngine import knowledge, nohuddle, roster
    from FootballEngine import team_settings as TS
    from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS
    out = {"share": nh_share(save), "options": NH_LEVELS, "reference": float(nohuddle.OFF_PACKAGE_FLOOR), "package": [], "mastery": None}
    try:
        sheet = roster.load_team(save.get("team"))
    except (KeyError, OSError, ValueError, TypeError):
        return out
    TS.apply(sheet)                                                  # votre paquet no huddle, s'il y en a un
    starters = [p for pos, n in (("QB", 1), ("RB", 1), ("WR", 3), ("TE", 1), ("OL", 5)) for p in sheet.at(pos, n)]
    for pid in nohuddle.default_package(sheet):
        table = PASS_CONCEPTS.get(pid) or RUN_PLAYS.get(pid)
        n = max(1, len(starters))
        out["package"].append({"id": pid, "label": table.name if table else pid, "nh": round(sum(knowledge.own_mastery(p, nohuddle.key(pid)) for p in starters) / n, 1),
                               "play": round(sum(knowledge.mastery_of(p, pid) for p in starters) / n, 1)})
    if out["package"]:
        out["mastery"] = round(sum(x["nh"] for x in out["package"]) / len(out["package"]), 1)
    return out


def load_sit_focus() -> dict:
    from FootballEngine import roster
    return roster.load_sit_focus()


def write_sit_focus(values: dict):
    from FootballEngine import roster
    rows = [(t, f) for t, f in sorted(values.items()) if f]
    pd.DataFrame(rows, columns=["Team", "situation"]).to_csv(roster.SIT_FOCUS_PATH, index=False)


def sit_focus(save, team=None):
    """Situation travaillée en priorité cette semaine (None : les quatre à parts égales). Les équipes IA choisissent la leur chaque semaine (ai_sit_focus)."""
    if team is None or team == save.get("team"):
        return save.get("sit_focus") or None
    return load_sit_focus().get(team)


def set_sit_focus(save, value):
    from FootballEngine import situations as SIT
    value = value or None
    if value is not None and value not in SIT.SITUATIONS:
        raise ValueError("Unknown situation.")
    save["sit_focus"] = value
    write_save(save)
    if save.get("team"):
        cur = load_sit_focus()
        cur[save["team"]] = value
        write_sit_focus(cur)
    return {"sit_focus": value}


def ai_sit_focus(team, league=None, week=0):
    """
    Priorité d'une équipe IA : la situation où ses titulaires (attaque et défense ensemble) sont le plus en retard sur la moyenne de la ligue
    (`league` : {situation: maîtrise moyenne}). Sans retard net (début de saison : tout le monde au même niveau), elle fait tourner les situations.
    """
    import zlib
    from FootballEngine import situations as SIT
    m = _sit_mastery(team)
    if m and league:
        gap = {s: sum(m[side][s] for side in m) / len(m) - league.get(s, 0.0) for s in SIT.SITUATIONS}
        worst = min(gap, key=gap.get)
        if gap[worst] < -0.5:
            return worst
    return SIT.SITUATIONS[(zlib.crc32(str(team).encode()) + int(week or 0)) % len(SIT.SITUATIONS)]


def _league_sit_mastery(teams):
    """Maîtrise moyenne des titulaires de la ligue par situation (attaque et défense ensemble)."""
    from FootballEngine import situations as SIT
    vals = {s: [] for s in SIT.SITUATIONS}
    for t in teams:
        m = _sit_mastery(t)
        for s in SIT.SITUATIONS:
            if m:
                vals[s].append(sum(m[side][s] for side in m) / len(m))
    return {s: sum(v) / len(v) for s, v in vals.items() if v}


def sit_target(share_pct: float, gameplanning: float = 70.0) -> float:
    """Préparation vers laquelle tend une équipe : 75 à 10 % de temps et un coordinateur moyen ; +/- 5 selon le gameplanning du coordinateur."""
    return max(0.0, min(100.0, 50.0 + 2.5 * share_pct + 5.0 * (gameplanning - 70.0) / 30.0))


def load_sit_readiness() -> dict:
    from FootballEngine import roster
    return roster.load_sit_readiness()


def write_sit_readiness(values: dict):
    from FootballEngine import roster
    rows = [(t, side, round(v, 2)) for t, sides in sorted(values.items()) for side, v in sorted(sides.items())]
    pd.DataFrame(rows, columns=["Team", "side", "readiness"]).to_csv(roster.SIT_READY_PATH, index=False)


def _coordinators():
    """{équipe: {offense: (gameplanning, teaching) de l'OC, defense: (gameplanning, teaching) du DC}}."""
    from FootballEngine import roster
    out = {}
    for t, c in roster.coach_table().items():
        oc, dc = c.get("OC") or roster.Coach(), c.get("DC") or roster.Coach()
        out[t] = {"offense": (oc.gameplanning, oc.teaching), "defense": (dc.gameplanning, dc.teaching)}
    return out


def sit_week(save, teams=None, coordinators=None, choose_focus=True):
    """Après chaque semaine : la préparation de chaque équipe (attaque et défense) se rapproche de sa cible, d'autant plus vite que le coordinateur enseigne bien."""
    teams = list(teams) if teams is not None else list(_teams())
    coordinators = coordinators if coordinators is not None else _coordinators()
    cur = load_sit_readiness()
    out = {}
    for t in teams:
        out[t] = {}
        for side in ("offense", "defense"):
            gp, teach = (coordinators.get(t) or {}).get(side, (70.0, 70.0))
            r = (cur.get(t) or {}).get(side, SIT_START)
            rate = SIT_RATE * max(0.6, min(1.4, 1.0 + (teach - 70.0) / 50.0))
            out[t][side] = r + rate * (sit_target(sit_share(save, t), gp) - r)
    write_sit_readiness({**cur, **out})
    if choose_focus:                                    # priorité de la semaine suivante : la vôtre (réglage) et celle de chaque équipe IA
        league = _league_sit_mastery(teams)
        write_sit_focus({t: (sit_focus(save) if t == save.get("team") else ai_sit_focus(t, league, save.get("week"))) for t in teams})
    if save.get("team") in out:
        prev = save.get("sit_report") or {}
        start = prev.get("start") if prev.get("year") == save.get("year") else {s: round((cur.get(save["team"]) or {}).get(s, SIT_START), 1) for s in ("offense", "defense")}
        save["sit_report"] = {"year": save.get("year"), "readiness": {s: round(v, 1) for s, v in out[save["team"]].items()}, "start": start}
    return out


def sit_offseason():
    """Intersaison : la préparation retombe vers la valeur de départ (nouveaux joueurs, coordinateurs qui changent)."""
    cur = load_sit_readiness()
    if cur:
        write_sit_readiness({t: {s: SIT_START + 0.3 * (v - SIT_START) for s, v in sides.items()} for t, sides in cur.items()})


def sit_view(save):
    """Écran de la semaine : part du temps, préparation de votre attaque et de votre défense, rang dans la ligue, maîtrise de vos joueurs par situation."""
    from FootballEngine import situations as SIT
    me = save.get("team")
    cur = load_sit_readiness()
    mine = cur.get(me) or {}
    out = {"share": sit_share(save), "options": SIT_LEVELS, "reference": SIT.READY_REF, "sides": {}}
    for side in ("offense", "defense"):
        league = sorted((v.get(side, SIT_START) for v in cur.values()), reverse=True)
        r = mine.get(side, SIT_START)
        out["sides"][side] = {"readiness": round(r, 1), "rank": 1 + sum(v > r for v in league) if league and side in mine else None, "teams": len(league),
                              "points": round(SIT.READY_SLOPE * (r - SIT.READY_REF) / 10.0, 2)}
    out["mastery"] = _sit_mastery(me)
    out["labels"] = SIT.LABELS
    out["focus"] = sit_focus(save)
    out["advice"] = sit_advice(save)
    rep = save.get("sit_report") or {}
    out["report"] = rep if rep.get("year") == save.get("year") else None
    return out


def _sit_mastery(team):
    """Maîtrise moyenne de vos titulaires (attaque / défense) pour chaque situation (référence de la ligue : situations.MASTERY_REF)."""
    from FootballEngine import roster, knowledge
    from FootballEngine import situations as SIT
    try:
        sheet = roster.load_team(team)
    except (KeyError, OSError, ValueError):
        return {}
    starters = {"offense": [p for pos, n in (("QB", 1), ("RB", 1), ("WR", 3), ("TE", 1), ("OL", 5)) for p in sheet.at(pos, n)],
                "defense": [p for pos, n in (("DL", 4), ("LB", 3), ("CB", 3), ("S", 2)) for p in sheet.at(pos, n)]}
    return {side: {s: round(sum(knowledge.own_mastery(p, SIT.key(s)) for p in ps) / max(1, len(ps)), 1) for s in SIT.SITUATIONS}
            for side, ps in starters.items()}


def st_target(st_pct: float, teaching: float = 70.0) -> float:
    return max(0.0, min(100.0, 50.0 + 2.5 * st_pct + 5.0 * (teaching - 70.0) / 30.0))


def load_st_readiness(path=ST_PATH) -> dict:
    import os
    if not os.path.exists(path):
        return {}
    df = pd.read_csv(path)
    return dict(zip(df["Team"], df["readiness"].astype(float)))


def write_st_readiness(values: dict, path=ST_PATH):
    pd.DataFrame(sorted(values.items()), columns=["Team", "readiness"]).round(2).to_csv(path, index=False)


def _st_teaching():
    from FootballEngine import roster
    return {t: c["ST"].teaching for t, c in roster.coach_table().items() if "ST" in c}


def st_week(save, teams=None, teaching=None):
    """Après chaque semaine : la préparation des équipes spéciales de chaque équipe se rapproche de sa cible."""
    teams = list(teams) if teams is not None else list(_teams())
    teaching = teaching if teaching is not None else _st_teaching()
    cur = load_st_readiness()
    out = {}
    for t in teams:
        target = st_target(st_share(save, t), teaching.get(t, 70.0))
        r = cur.get(t, ST_START)
        out[t] = r + ST_RATE * (target - r)
    write_st_readiness({**cur, **out})
    if save.get("team") in out:
        prev = save.get("st_report") or {}
        save["st_report"] = {"year": save.get("year"), "readiness": round(out[save["team"]], 1),
                             "start": prev.get("start") if prev.get("year") == save.get("year") else round(cur.get(save["team"], ST_START), 1)}
    return out


def st_offseason():
    """Intersaison : la préparation retombe vers la valeur de départ (nouveaux joueurs, coordinateurs qui changent)."""
    cur = load_st_readiness()
    if cur:
        write_st_readiness({t: ST_START + 0.3 * (r - ST_START) for t, r in cur.items()})


def st_advice(save, knowledge):
    """
    Réglage conseillé du temps d'entraînement ST selon la connaissance moyenne des joueurs alignés (`knowledge` : {phase: moyenne}, 66 = moyenne de la ligue) :
    des unités qui connaissent bien leurs phases n'ont plus besoin de temps, des unités à la traîne en profitent le plus (surtout avec un bon coordinateur ST).
    """
    vals = [v for v in knowledge.values() if v]
    avg = sum(vals) / len(vals) if vals else 66.0
    weakest = min(knowledge, key=knowledge.get) if knowledge else None
    if avg >= ST_KNOWN_HIGH:
        level, why = "light", f"Your units already know their phases well (average {avg:.0f}) : the time is better spent on the playbook."
    elif avg < ST_KNOWN_LOW:
        level, why = "intense", f"Your units are behind (average {avg:.0f}, weakest phase: {weakest}): intensive practice pays off most now."
    else:
        level, why = "normal", f"Average knowledge {avg:.0f} (league average 66) : keep the normal load."
    return {"level": level, "share": ST_LEVELS[level], "average": round(avg, 1), "weakest": weakest, "why": why}


def st_view(save):
    me = save.get("team")
    cur = load_st_readiness()
    league = sorted(cur.values())
    r = cur.get(me, ST_START)
    rank = 1 + sum(v > r for v in league) if league else None
    from FootballEngine.game import ST_READY_REF
    return {"share": st_share(save), "options": ST_LEVELS, "readiness": round(r, 1), "rank": rank, "teams": len(league),
            "points": round((r - ST_READY_REF) / 10.0, 2), "report": save.get("st_report") if (save.get("st_report") or {}).get("year") == save.get("year") else None}


def share(save, team=None):
    """Part du temps d'entraînement consacrée au playbook (en %) pour une équipe."""
    from Game import versions
    if (team is None or team == save.get("team")) and versions.feature_on(save, "playbook_learning"):          # rien à apprendre : la part reste celle de la ligue
        return int(save.get("training_focus", DEFAULT_SHARE))
    return DEFAULT_SHARE


def set_share(save, value):
    value = SHARES.get(value, value)
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise ValueError("Unknown practice squad.")
    if not 0 <= value <= 100:
        raise ValueError("Playbook share ranges from 0 to 100%.")
    save["training_focus"] = value
    write_save(save)
    return {"training_focus": value}


def age_factor(age):
    return np.where(age < 26, 1.0, np.where(age < 30, 0.6, np.where(age < 33, 0.3, 0.12)))


def develop(ratings, potentials, team_of, personal_share, teaching, rng, boost=None):
    """
    Une semaine d'entraînement personnel (fonction pure). ratings / potentials : DataFrames indexés par player_id ;
    team_of : player_id -> équipe (joueurs sous contrat) ; personal_share : équipe -> part personnelle (0-1) ;
    teaching : (équipe, groupe de coachs) -> facteur. Retourne (ratings mis à jour, {player_id: points gagnés}).
    """
    r = ratings.copy()
    ids = [p for p in r.index if p in team_of and p in potentials.index]
    if not ids:
        return r, {}
    sub = r.loc[ids]
    pot = potentials.loc[ids]
    teams = pd.Series([team_of[p] for p in ids], index=ids)
    pers = teams.map(lambda t: personal_share.get(t, 0.5)).to_numpy() / 0.5
    teach = np.array([teaching.get((team_of[p], POSITION_COACH.get(sub.at[p, "position"], "")), 1.0) for p in ids])
    drive = sub["drive"].fillna(60).to_numpy() if "drive" in sub.columns else np.full(len(ids), 60.0)
    common = BASE * pers * age_factor(sub["age"].to_numpy()) * (1.0 + 0.015 * (drive - 60.0)) * teach
    if boost:
        common = common * np.array([boost.get(p, 1.0) for p in ids])
    gains = pd.Series(0, index=ids)
    for attr, w in TRAINABLE.items():
        if attr not in sub.columns or attr not in pot.columns:
            continue
        cur = sub[attr].to_numpy(dtype=float)
        head = pot[attr].to_numpy(dtype=float) - cur
        ok = (cur > 10) & (head > 0)
        p = common * w * np.clip(head / 4.0, 0.0, 1.0)
        hit = ok & (rng.random(len(ids)) < p)
        if hit.any():
            r.loc[np.array(ids)[hit], attr] = cur[hit] + 1
            gains[np.array(ids)[hit]] += 1
    return r, {p: int(g) for p, g in gains.items() if g}


def _teaching_table():
    """(équipe, groupe) -> facteur 0,8-1,2 selon le teaching du coach de poste (1 sans coach)."""
    from FootballEngine import roster
    out = {}
    for team, coaches in roster.coach_table().items():
        for group, coach in coaches.items():
            if group in ("HC", "OC", "DC"):
                continue
            out[(team, group)] = max(0.8, min(1.2, 0.8 + 0.4 * (coach.teaching - 40.0) / 60.0))
    return out


def _teams():
    return pd.read_csv("Rosters/full_roster.csv", usecols=["Team"])["Team"].unique()


def week_development(save, week=None, rng=None):
    """Après chaque semaine : entraînement personnel de tous les joueurs sous contrat ; écrit les notes et le grade."""
    from Players.players_progression import _weights_by_position, compute_grades
    rng = rng if rng is not None else np.random.default_rng()
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    potentials = pd.read_csv("Players/all_players_potentials.csv").drop_duplicates("player_id").set_index("player_id")
    full = pd.read_csv("Rosters/full_roster.csv", usecols=["player_id", "Team"])
    team_of = dict(zip(full["player_id"].astype(str), full["Team"]))
    ratings["player_id"] = ratings["player_id"].astype(str)
    potentials.index = potentials.index.astype(str)
    rat = ratings.set_index("player_id")
    personal = {t: (1.0 - share(save, t) / 100.0) * time_factor(save, t) for t in set(team_of.values())}
    from Game import day_calendar, day_plan
    if day_calendar.driving(save) and save.get("team") in personal:        # votre équipe : l'entraînement personnel vient des séances de condition physique du calendrier
        personal[save["team"]] = day_plan.PERSONAL_STD * min(1.5, day_plan.personal_share((save.get("day_training") or {}).get("acts_week") or []))
        day_calendar.close_cycle(save)
    from Game import traits
    new, gains = develop(rat, potentials, team_of, personal, _teaching_table(), rng, traits.mentoring(rat, team_of, save))
    if not gains:
        return {}
    changed = list(gains)
    weights = _weights_by_position(pd.read_csv("Players/Players_weights.csv", sep=";"))
    new.loc[changed, "grade"] = compute_grades(new.loc[changed], weights)
    new.reset_index()[ratings.columns].to_csv("Players/all_players_ratings.csv", index=False)
    mine = [p for p in changed if team_of.get(p) == save.get("team")]
    names = new["name"]
    report = sorted(({"player_id": p, "name": str(names.get(p, "")), "points": gains[p]} for p in mine), key=lambda x: -x["points"])
    prev = save.get("training_report") or {}
    save["training_report"] = {"week": week, "players": len(mine), "points": sum(gains[p] for p in mine), "top": report[:5],
                               "season": (int(prev.get("season", 0)) if prev.get("year") == save.get("year") else 0) + sum(gains[p] for p in mine),
                               "year": save.get("year")}
    return gains


SIT_ADVICE_MIN = 8                 # actions minimum dans une situation (sur la saison) pour en juger
SIT_ADVICE_GAP = 0.06              # écart de réussite à la ligue (par action) au-delà duquel le staff s'en inquiète


def sit_season_record(year, team):
    """
    Votre saison dans chaque situation : {situation: {offense: (actions, réussites), defense: (actions, réussites adverses)}} d'après les
    journaux des matchs joués (une réussite : 1er essai ou touchdown).
    """
    import json
    import os
    from FootballEngine import situations as SIT
    out = {s: {"offense": [0, 0], "defense": [0, 0]} for s in SIT.SITUATIONS}
    path = f"Games/{year}/schedule.csv"
    if not os.path.exists(path):
        return out
    sched = pd.read_csv(path)
    games = sched[(sched["Home"] == team) | (sched["Away"] == team)]["GameId"]
    for gid in games:
        log = f"Games/{year}/GameLogs/{gid}_events.json"
        if not os.path.exists(log):
            continue
        with open(log, encoding="utf-8") as f:
            events = json.load(f)
        for e in events:
            if e.get("type") not in ("run", "pass", "sack"):
                continue
            st = e.get("situation") or {}
            try:
                sit = SIT.classify(int(st["down"]), int(st["distance"]), int(st["yard_line"]), int(st["quarter"]), int(st["clock"]), (e.get("offense_call") or {}).get("clock_mode"))
            except (KeyError, TypeError, ValueError):
                continue
            if sit is None:
                continue
            side = "offense" if st.get("offense") == team else "defense" if st.get("defense") == team else None
            if side is None:
                continue
            out[sit][side][0] += 1
            out[sit][side][1] += int(bool(e.get("first_down") or e.get("touchdown")))
    return out


def sit_advice(save, record=None):
    """
    Conseil du staff : où les situations coûtent cher cette saison (réussite par action contre la moyenne de la ligue, en attaque et en défense),
    quelle situation travailler en priorité, et quelle part du temps y donner. Rien n'est fait à votre place.
    """
    from FootballEngine import situations as SIT
    team = save.get("team")
    record = record if record is not None else sit_season_record(save.get("year"), team)
    issues = []
    for s in SIT.SITUATIONS:
        ref = SIT.LEAGUE_SUCCESS[s]
        for side in ("offense", "defense"):
            n, ok = record.get(s, {}).get(side, (0, 0))
            if n < SIT_ADVICE_MIN:
                continue
            rate = ok / n
            gap = (ref - rate) if side == "offense" else (rate - ref)          # > 0 : vous faites moins bien que la ligue
            issues.append({"situation": s, "label": SIT.LABELS[s], "side": side, "plays": n, "rate": round(rate, 3), "league": ref,
                           "gap": round(gap, 3), "cost": round(gap * n, 1)})
    bad = sorted((i for i in issues if i["gap"] >= SIT_ADVICE_GAP), key=lambda i: -i["cost"])
    ready = load_sit_readiness().get(team) or {}
    low = [side for side in ("offense", "defense") if ready.get(side, SIT_START) < SIT.READY_REF - 5]
    if not issues:
        return {"focus": None, "share": sit_share(save), "level": None, "issues": [],
                "why": "Not enough games yet to judge your situational football: keep the normal load."}
    if len(bad) >= 2 or (bad and low):
        level = "intense"
    elif not bad and all(i["gap"] < 0 for i in issues) and not low:
        level = "light"
    else:
        level = "normal"
    focus = bad[0]["situation"] if bad else None
    if bad:
        b = bad[0]
        verb = "convert" if b["side"] == "offense" else "allow"
        why = (f"{b['label']} costs you the most: you {verb} {b['rate']:.0%} of plays ({b['plays']} plays) against {b['league']:.0%} for the league"
               f" ({'offense' if b['side'] == 'offense' else 'defense'}). Make it this week's priority.")
    else:
        why = "Your situational football holds up against the league: no situation needs priority."
    if low:
        why += f" Your {' and '.join(low)} preparation is below an AI team's."
    return {"focus": focus, "share": SIT_LEVELS[level], "level": level, "issues": bad[:4], "why": why}
