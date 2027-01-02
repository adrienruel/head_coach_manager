"""
Apprentissage du playbook offensif (la maîtrise est lue par le moteur : FootballEngine/knowledge.py).

    Training camp (intersaison, avant la saison) : chaque équipe choisit quelques jeux qui forment sa base offense et les joueurs qui les
        travaillent ; gros gain de maîtrise, plus fort pour un joueur au learning élevé, avec un bon staff (teaching), et quand on se concentre
        sur peu de jeux et peu de joueurs. Les équipes IA choisissent une base selon les préférences de leur coordinateur offensif.
    Chaque semaine : les jeux choisis au coaches meeting (ceux de la play calling sheet, plus ceux des focus offensifs) gagnent un peu ;
        sans feuille, la base offense est entretenue. Équipes IA : base offense + jeux les plus appelés au dernier match.
    En match : chaque snap d'un jeu fait progresser un peu les joueurs qui étaient sur le terrain.
    Chaque semaine aussi, ce qui n'est pas répété s'oublie (Book.forget), et un joueur ne garde qu'un certain nombre de jeux en tête, selon son learning
        (knowledge.play_volume) : au-delà, il perd d'abord ceux qu'il répète le moins.
    Intersaison : ce qui n'est pas entretenu s'oublie encore ; un joueur qui change d'équipe perd une partie de sa maîtrise (nouvelle
        terminologie).

Fichiers : Players/playbook_mastery.csv (player_id, play, mastery, team) ; Teams/base_offense.csv (team, play).
Une maîtrise progresse vers 100 : m += (100 - m) x taux.
"""
import math
import os
from collections import Counter, defaultdict

import pandas as pd

from FootballEngine import adapter, assignments, callsheet, custom_play as CP, knowledge, protections as PROT
from FootballEngine import situations as SIT
from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS
from Game import chemistry, modes, training
from Game.core import write_save

BASE_PATH = "Teams/base_offense.csv"
OFF_PLAYS = list(RUN_PLAYS) + list(PASS_CONCEPTS)
CAMP_MIN, CAMP_MAX = 4, 12                    # jeux de la base offense
CAMP_RATE = 0.42                              # taux du training camp pour un joueur moyen, staff moyen, 8 jeux
WEEK_RATE = 0.09                              # taux d'une semaine d'entraînement sur un jeu (6 jeux travaillés)
SHEET_SHARE = 0.25                            # part de chaque séance donnée aux jeux de votre play calling sheet
SNAP_RATE = 0.009                             # taux d'un snap en match
DECAY_OFFSEASON = 0.5                         # part de l'écart à la maîtrise par défaut gardée d'une saison à l'autre
WEEK_FORGET = 0.07                            # part de l'écart à la maîtrise par défaut perdue en une semaine sans répéter un jeu, pour un learning de 75 (un joueur lent oublie plus vite)
WEEK_HOLD = 0.035                             # travail de la semaine (taux reçu par le joueur) qui suffit à ne rien oublier ; en dessous, l'oubli est partiel
OVERLOAD = 0.3                                # part de ce qui dépasse la capacité du joueur (knowledge.play_volume) perdue chaque semaine
OVERLOAD_KEPT = 0.6                           # un jeu bien répété cède d'autant moins sa place qu'un jeu laissé de côté
SIDE_KEYS = ("sit:", "st:", "nh:", "motion:", assignments.PREFIX)     # situations, équipes spéciales, no huddle, motions, techniques : hors du volume de jeux
DECAY_NEW_TEAM = 0.5                          # part gardée en changeant d'équipe
MINICAMP_RATE = 0.15                          # rookie minicamp : taux de base (x facteur d'apprentissage du joueur, 0,7 à 1,5) sur la base offensive ou défensive de son équipe
KEEP_FAMILIAR = 0.5                           # nouveau coordinateur : part gardée de la maîtrise d'un jeu de son playbook que le joueur connaissait déjà (le reste : 0)
SKILL_RATE = 0.25                             # une assignation partagée progresse à ce taux à chaque jeu qui la contient (elle revient dans plusieurs jeux : elle monte plus vite qu'un jeu isolé)
DRILL_RATE = 0.6                              # la même chose en séance individuelle : la technique seule, à fond
ROUTE_SPEED = 1.15                             # un tracé se travaille plus vite qu'un autre bloc : les receveurs en ont beaucoup (28) et chaque répétition compte pour la famille
ROUTE_TRANSFER = 0.2                          # part du gain d'un tracé qui profite aux tracés de sa famille (assignments.ROUTE_FAMILIES)
KEEP_SKILL = 0.8                              # nouveau coordinateur : part gardée d'une assignation (bloc, protection, tâche de ligne) que son playbook utilise encore
BASE_DEF_PATH = "Teams/base_defense.csv"      # (team, key) : base défensive de chaque équipe
STAFF_PATH = "Teams/playbook_staff.csv"       # (team, side, coach) : coordinateurs au dernier apprentissage, pour détecter un changement
FOCUS_PLAYS = {                               # focus offensifs du coaches meeting -> jeux travaillés
    "run_inside": ("inside_left", "inside_center", "inside_right", "qb_sneak", "power_left", "power_right", "dive", "trap_left", "trap_right",
                   "iso_left", "iso_right", "qb_power_left", "qb_power_right", "zone_slice_left", "zone_slice_right", "duo_left", "duo_right", "wham_left", "wham_right", "power_1b_left", "power_1b_right"),
    "run_outside": ("outside_left", "outside_right", "counter_left", "counter_right", "toss_left", "toss_right", "read_option_left", "read_option_right",
                    "reverse",
                    "stretch_left", "stretch_right", "lead_stretch_left", "lead_stretch_right", "crack_toss_left", "crack_toss_right", "pin_pull_left", "pin_pull_right", "gt_counter_left", "gt_counter_right", "counter_lead_left", "counter_lead_right", "buck_left", "buck_right", "triple_option_left", "triple_option_right",
                    "jet_sweep_left", "jet_sweep_right", "inside_veer_left", "inside_veer_right", "midline_left", "midline_right", "load_option_left", "load_option_right", "speed_option_left", "speed_option_right", "counter_read_left", "counter_read_right", "power_read_left", "power_read_right", "rpo_bubble_left", "rpo_bubble_right", "rpo_glance_left", "rpo_glance_right", "rpo_pop_left", "rpo_pop_right", "rpo_slant_left", "rpo_slant_right", "rpo_stick_left", "rpo_stick_right", "qb_draw"),
    "pass_short": ("short", "slant", "hitch", "mesh", "screen", "stick", "smash", "spacing", "shallow", "bubble_screen", "swing", "choice", "snag", "double_smash", "tunnel_screen", "slip_screen", "middle_screen", "texas", "hi_lo", "sprint_out", "all_curls", "pa_sprint", "glance", "pop_pass", "rub_pick", "rb_delay", "te_whip", "rns_slide"),
    "pass_intermediate": ("intermediate", "curl", "dig", "out", "flood", "drive", "comeback", "levels", "dagger", "angle", "mesh_wheel", "mesh_dig", "fade_stop", "y_option", "sail", "pa_drive", "rns_go", "rns_choice"),
    "pass_deep": ("deep", "post", "dino", "twin_post", "sluggo", "verticals", "corner", "y_cross", "double_move", "mills", "wheel", "fade", "deep_out", "switch", "stick_nod", "pa_shot", "bang8", "yankee", "deep_cross", "pa_te_corner", "rns_streak", "rns_switch"),
    "protection": ("pa_post", "pa_boot", "pa_leak", "flea_flicker", "pa_cross", "pa_dig", "pa_shot", "waggle", "pa_texas", "yankee", "pa_wheel", "pa_drive", "pa_power_cross", "pa_te_corner", "pa_sprint"),
}


def on():
    """Les joueurs apprennent-ils le playbook dans cette partie ? (Game/versions.py) Sinon chacun joue au niveau moyen de la ligue et rien ne se calcule ici."""
    return knowledge.module_on(knowledge.PLAYBOOK)


def start_over():
    """Module rallumé en cours de partie : toute la ligue repart du niveau moyen sur sa base, un peu plus haut pour ceux qui apprennent vite. Le reste s'oublie."""
    from FootballEngine import special_teams as ST
    book = Book(pd.concat([offense_players(), defense_players()], ignore_index=True))
    book.m, base, base_def = {}, load_base(), load_base_defense()
    for pid, team in book._team.items():
        pos = book._pos.get(pid, "")
        keys = list((base if pid in book._offense else base_def).get(team, [])) + list(assignments.all_skills(pos)) + [SIT.key(s) for s in SIT.SITUATIONS] + [ST.mastery_key(p) for p in ST.PHASES]
        for k in keys:
            book.m[(pid, k)] = max(5.0, min(95.0, knowledge.EVERYONE.level(k, pos) + 0.25 * (book._career[pid][1] - 75.0)))
    book.save()
    if os.path.exists(STAFF_PATH):                                  # les coordinateurs d'avant la coupure ne comptent plus
        os.remove(STAFF_PATH)


def concepts_of(plays):
    """Les jeux regroupés par concept (une clé par concept, l'ordre est gardé)."""
    return list(dict.fromkeys(knowledge.concept_key(p) for p in plays))


def concept_label(play):
    """Nom du concept : celui du jeu de côté fort, sans le côté (« Wham », « Iso / lead »)."""
    import re
    play = knowledge.concept_key(play)
    name = play_label(play)
    if play not in knowledge._CONCEPT.values():
        return name
    name = re.sub(r"\s+(strong|weak|left|right|center)\b", "", name, flags=re.I)
    return re.sub(r"^(strong|weak)\s+", "", name, flags=re.I).capitalize() if re.match(r"(?i)(strong|weak)\s", name) else name


def play_label(play):
    if play.startswith(PROT.KEY):
        return PROT.name_of(play)
    if play.startswith("custom:"):
        from FootballEngine import custom_concept
        return custom_concept.label_of(play)
    return (RUN_PLAYS.get(play) or PASS_CONCEPTS.get(play)).name


# ----------------------------------------------------------------------------- fichiers
def load():
    if not os.path.exists(knowledge.MASTERY_PATH):
        return pd.DataFrame(columns=["player_id", "play", "mastery", "team"])
    return pd.read_csv(knowledge.MASTERY_PATH, dtype={"player_id": str})


def _write(df):
    df = df[df["mastery"].notna()]
    df.assign(mastery=df["mastery"].round(1)).sort_values(["player_id", "play"]).to_csv(knowledge.MASTERY_PATH, index=False)


def load_base():
    if not os.path.exists(BASE_PATH):
        return {}
    df = pd.read_csv(BASE_PATH)
    return {t: list(dict.fromkeys(knowledge.concept_key(p) for p in g["play"])) for t, g in df.groupby("team", sort=False)}


def _write_base(base):
    pd.DataFrame([{"team": t, "play": p} for t, plays in base.items() for p in plays]).to_csv(BASE_PATH, index=False)


def offense_players():
    """Joueurs offensifs sous contrat : player_id, team, position, learning, exp (estimée depuis l'âge)."""
    df = pd.read_csv("Rosters/full_roster.csv", usecols=lambda c: c in ("player_id", "Team", "position", "learning", "age", "name", "grade"))
    df = df[df["position"].isin(knowledge.OFFENSE_POSITIONS)].copy()
    df["player_id"] = df["player_id"].astype(str)
    df["exp"] = (df["age"] - 22).clip(lower=0)
    return df.rename(columns={"Team": "team"})


def defense_players():
    """Joueurs défensifs sous contrat (DL, LB, CB, S) : mêmes colonnes que offense_players."""
    df = pd.read_csv("Rosters/full_roster.csv", usecols=lambda c: c in ("player_id", "Team", "position", "learning", "age", "name", "grade"))
    df = df[df["position"].isin(knowledge.DEFENSE_POSITIONS)].copy()
    df["player_id"] = df["player_id"].astype(str)
    df["exp"] = (df["age"] - 22).clip(lower=0)
    return df.rename(columns={"Team": "team"})


def all_players():
    return pd.concat([offense_players(), defense_players()], ignore_index=True)


# ----------------------------------------------------------------------------- playbook défensif : fronts, couvertures, blitzes
def def_keys_all():
    """Toutes les clés de maîtrise défensives : « front:... », « cov:... », « blitz:... » (knowledge.def_keys)."""
    from FootballEngine.playbook import BLITZES, COVERAGES, DEF_FRONTS
    return [f"front:{f}" for f in DEF_FRONTS] + [f"cov:{c}" for c in COVERAGES] + [f"blitz:{b}" for b in BLITZES if b != "none"]


def def_key_label(key):
    from FootballEngine.playbook import BLITZES, COVERAGES, DEF_FRONTS
    kind, ident = key.split(":", 1)
    if ident.startswith("custom:"):
        return ident.split(":")[1]
    return {"front": lambda: DEF_FRONTS[ident].name, "cov": lambda: COVERAGES[ident].name, "blitz": lambda: BLITZES[ident].name}[kind]()


def _defense_scheme(team):
    from FootballEngine import roster
    from FootballEngine import schemes as SCH
    dc = (roster.coach_table().get(team) or {}).get("DC")
    return dc, (SCH.defense_scheme(dc.scheme) if dc else {})


def ai_base_defense(team, n_fronts=3, n_coverages=3, n_blitzes=2):
    """Base défensive d'une équipe : les fronts les plus pondérés de son schéma, ses couvertures et ses blitzes préférés, favoris du coordinateur compris (8 clés en tout)."""
    from FootballEngine import coach_book
    from FootballEngine import schemes as SCH
    from FootballEngine.playbook import BLITZES, COVERAGES, DEF_FRONTS
    dc, scheme = _defense_scheme(team)
    scheme = coach_book.defense(dc) if dc else scheme                   # ce qu'il appelle, il le travaille
    fronts = [f for f, _ in sorted(SCH.defense_fronts(scheme).items(), key=lambda kv: (-kv[1], kv[0])) if f in DEF_FRONTS and f != "goal_line"][:n_fronts]
    covs = sorted(COVERAGES, key=lambda c: (-scheme.get("coverage", {}).get(c, 1.0), c))[:n_coverages]
    common = ("lb", "zone", "db", "dog", "safety", "corner", "double_a", "cross", "green_dog", "all_out")         # à poids égal : les blitzes les plus courants d'abord
    blitzes = sorted((b for b in BLITZES if b != "none"), key=lambda b: (-scheme.get("blitz_types", {}).get(b, 1.0), common.index(b) if b in common else 99, b))[:n_blitzes]
    return [f"front:{f}" for f in fronts] + [f"cov:{c}" for c in covs] + [f"blitz:{b}" for b in blitzes]


def refresh_bases(save, changed):
    """En cours de saison : un coordinateur qui installe de nouveaux jeux (film.renew) les fait travailler. `changed` : [(équipe, "off" | "def")]. Votre base reste la vôtre."""
    teams = {side: {t for t, s in changed if s == side and t != save.get("team")} for side in ("off", "def")}
    if teams["off"]:
        _write_base({**load_base(), **{t: ai_base_offense(t) for t in teams["off"]}})
    if teams["def"]:
        _write_base_defense({**load_base_defense(), **{t: ai_base_defense(t) for t in teams["def"]}})


def load_base_defense():
    from FootballEngine import roster
    return roster.load_base_defense()


def _write_base_defense(base):
    pd.DataFrame([{"team": t, "key": k} for t, keys in base.items() for k in keys], columns=["team", "key"]).to_csv(BASE_DEF_PATH, index=False)


def _teaching_scale(t):
    return max(0.75, min(1.25, 0.75 + 0.5 * (t - 40.0) / 60.0))


def _teaching_def(team):
    """Facteur d'apprentissage des JEUX défensifs (fronts, couvertures, blitzes) : le coordinateur défensif seul ; 0,75 (mauvais pédagogue) à 1,25."""
    from FootballEngine import roster
    coaches = roster.coach_table().get(team) or {}
    return _teaching_scale((coaches["DC"] if "DC" in coaches else roster.Coach()).teaching)


POSITION_COACH = {"QB": "QB", "RB": "RB", "FB": "RB", "WR": "WR", "TE": "TE", "OL": "OL", "DL": "DL", "LB": "LB", "CB": "DB", "S": "DB"}


def _skill_teaching(team, position):
    """Facteur d'apprentissage des ASSIGNATIONS (blocs, protections, tâches de ligne) : le coordinateur ET le coach du poste (OL, DL...), à parts égales."""
    from FootballEngine import roster
    coaches = roster.coach_table().get(team) or {}
    side = "OC" if position in knowledge.OFFENSE_POSITIONS else "DC"
    default = roster.Coach().teaching
    coord = coaches[side].teaching if side in coaches else default
    pos_coach = coaches[POSITION_COACH.get(position, "")].teaching if POSITION_COACH.get(position) in coaches else default
    return _teaching_scale((coord + pos_coach) / 2.0)


def _skill_mult(team, position, coordinator_teaching):
    """Rapport entre l'apprentissage d'une assignation et celui d'un jeu pour ce joueur (même équipe, même semaine)."""
    return _skill_teaching(team, position) / coordinator_teaching


# ----------------------------------------------------------------------------- changement de coordinateur
def offense_playbook(oc):
    """Jeux du playbook d'un coordinateur offensif (ceux qu'il utilise vraiment : poids du schéma x philosophie >= 0,7)."""
    from FootballEngine import schemes as SCH
    from FootballEngine import coach_book
    design = getattr(oc, "design", None)
    if design and design["mode"] == "scratch":                     # ce que le joueur a choisi, sans filtre de goût
        return {p for p in OFF_PLAYS if (coach_book.run_family(p) in design["runs"] if p in RUN_PLAYS else p in design["concepts"])}
    scheme = coach_book.offense(oc) if oc else {}                  # avec ses favoris : ce sont eux qu'il installe au camp
    return {p for p in OFF_PLAYS if SCH.play_weight(scheme, "runs" if p in RUN_PLAYS else "concepts", p) * (SCH.philosophy_weight(oc, p) if oc else 1.0) >= 0.7}


def defense_playbook(dc):
    """Clés du playbook d'un coordinateur défensif : les fronts de sa liste, les couvertures et blitzes que son schéma favorise (poids >= 1,1)."""
    from FootballEngine import schemes as SCH
    from FootballEngine.playbook import BLITZES, COVERAGES, DEF_FRONTS
    scheme = SCH.defense_scheme(dc.scheme) if dc else {}
    keys = {f"front:{f}" for f, w in SCH.defense_fronts(scheme).items() if f in DEF_FRONTS and w >= 0.7}
    keys |= {f"cov:{c}" for c in COVERAGES if scheme.get("coverage", {}).get(c, 1.0) >= 1.1 or c in scheme.get("signature", ())}
    keys |= {f"blitz:{b}" for b in BLITZES if b != "none" and scheme.get("blitz_types", {}).get(b, 1.0) >= 1.1}
    return keys


def _reset_for_coordinator(book, team, side, playbook):
    """Nouveau coordinateur : tout ce que les joueurs de son côté savaient tombe à 0, sauf les éléments de son playbook qu'ils connaissaient déjà (on en garde une part)."""
    positions = knowledge.OFFENSE_POSITIONS if side == "OC" else knowledge.DEFENSE_POSITIONS
    pos = book.players["position"].to_dict()
    keys = OFF_PLAYS if side == "OC" else def_keys_all()
    for pid in [p for p in book.players.index if book._team.get(p) == team and pos.get(p) in positions]:
        for k in keys:
            old = book.m.get((pid, k))
            book.m[(pid, k)] = KEEP_FAMILIAR * old if old is not None and k in playbook else 0.0
        if side == "OC":
            continue                                                             # tracés, blocs, drops : les techniques appartiennent au joueur
        kept = assignments.skills_of_keys(pos.get(pid), playbook)               # tâches de ligne : on garde ce que le nouveau playbook utilise encore
        for s in assignments.all_skills(pos.get(pid)):
            old = book.m.get((pid, s))
            book.m[(pid, s)] = KEEP_SKILL * old if old is not None and s in kept else 0.0


def level_start(team, side, before, after):
    """Playbook créé au début de la partie : vos joueurs le connaissent aussi bien que celui qu'il remplace, jeux dessinés compris (personne ne part en retard
    d'avoir fait le sien). Les meilleures maîtrises vont aux premiers jeux de `after` (favoris d'abord). Ensuite, un jeu ajouté s'apprend comme les autres."""
    players = offense_players() if side == "offense" else defense_players()
    book = Book(players)
    old = {knowledge.concept_key(k) for k in before}
    new = list(dict.fromkeys(knowledge.concept_key(k) for k in after))
    if not old or not new:
        return 0
    mine = list(players.loc[players["team"] == team, "player_id"])
    for pid in mine:
        known = sorted((book.get(pid, k) for k in old), reverse=True)
        for i, k in enumerate(new):
            target = known[int(i * len(known) / len(new))]
            if target > book.get(pid, k):
                book.m[(pid, k)] = target
    book.save()
    return len(mine)


def _own_switch(team, role, before, after):
    """Vous êtes passé de votre playbook à celui du coordinateur, ou l'inverse : rien n'est effacé, chaque jeu garde la maîtrise que les joueurs en ont."""
    from FootballEngine import roster, team_settings as TS
    choice = (TS.get(team).get("playbook_choice") or {}).get("offense" if role == "OC" else "defense")
    staff = roster._load_coaches("Coaches").get(team) or {}
    hc, coordinator = staff.get("HC"), staff.get(role)
    return bool(choice and hc and coordinator and choice.get("hc") == hc.name and {before, after} <= {hc.name, coordinator.name})


def _change_of_staff(book):
    """Compare les coordinateurs actuels à ceux de la dernière mise à jour (Teams/playbook_staff.csv) et remet à zéro l'apprentissage d'un côté qui a changé de
    coordinateur. Première lecture d'une équipe : on enregistre seulement (pas de remise à zéro pour une ligue existante). Retourne [(équipe, côté)]."""
    from FootballEngine import roster
    known = {}
    if os.path.exists(STAFF_PATH):
        df = pd.read_csv(STAFF_PATH)
        known = {(t, s): c for t, s, c in zip(df["team"], df["side"], df["coach"])}
    reset = []
    for team, coaches in roster.coach_table().items():
        for side in ("OC", "DC"):
            c = coaches.get(side)
            if c is None:
                continue
            mine = c.book or c.name                          # à qui est le playbook : votre head coach le garde quand le coordinateur change
            if (team, side) in known and known[(team, side)] != mine and not _own_switch(team, side, known[(team, side)], mine):
                _reset_for_coordinator(book, team, side, offense_playbook(c) if side == "OC" else defense_playbook(c))
                reset.append((team, side))
            known[(team, side)] = mine
    pd.DataFrame([{"team": t, "side": s, "coach": c} for (t, s), c in known.items()], columns=["team", "side", "coach"]).to_csv(STAFF_PATH, index=False)
    return reset


def rookies_of(players):
    """player_id des rookies parmi `players` (leur première saison : âge == âge d'arrivée ; à défaut de cette colonne, exp == 0)."""
    path = "Players/all_players_ratings.csv"
    if not os.path.exists(path):
        return set()
    r = pd.read_csv(path)
    mine = r[r["player_id"].astype(str).isin(set(players["player_id"]))]
    if {"entry_age", "age"} <= set(mine.columns) and mine["entry_age"].notna().any():
        mine = mine[mine["entry_age"] == mine["age"]]
    elif "exp" in mine.columns:
        mine = mine[mine["exp"] == 0]
    else:
        return set()
    return set(mine["player_id"].astype(str))


def seed_college_knowledge(book, rookies):
    """Les rookies arrivent en connaissant les jeux de la philosophie de leur université (Game/college_playbook.py) : ils ne partent plus de 0."""
    from Game import college_playbook
    if not os.path.exists("Players/all_players_ratings.csv"):
        return 0
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    if "college" not in ratings.columns:
        return 0
    college_of = dict(zip(ratings["player_id"].astype(str), ratings["college"]))
    coaching_of = dict(zip(*(pd.read_csv("Draft/colleges.csv")[["college", "coaching"]].T.values))) if os.path.exists("Draft/colleges.csv") else {}
    return college_playbook.seed_rookies(book, [p for p in rookies if p in book.players.index], college_of, coaching_of)


def rookie_minicamp(save, book, offense, defense):
    """
    Rookie minicamp (avant le training camp, une fois par saison) : les rookies travaillent la base offensive ou défensive de leur équipe ; le gain dépend
    de leur learning (facteur d'apprentissage). Compense le désavantage des jeunes face aux vétérans qui connaissent déjà le playbook.
    Retourne le nombre de rookies concernés.
    """
    if save.get("rookie_minicamp") == save.get("year"):
        return 0
    base, base_def = load_base(), load_base_defense()
    rookies, count, mine = rookies_of(pd.concat([offense, defense], ignore_index=True)), 0, []
    seed_college_knowledge(book, rookies)
    for df, side in ((offense, "off"), (defense, "def")):
        for team, g in df.groupby("team"):
            keys = (base.get(team) or ai_base_offense(team)) if side == "off" else (base_def.get(team) or ai_base_defense(team))
            dil = min(1.0, 8.0 / max(1, len(keys))) ** 0.7
            for row in g.itertuples():
                pid = row.player_id
                if pid in rookies:
                    count += 1
                    before = sum(book.effective(pid, k) for k in keys) / max(1, len(keys))
                    for key in keys:
                        book.learn(pid, key, MINICAMP_RATE * book.factor(pid) * dil)
                    if team == save.get("team"):
                        after = sum(book.effective(pid, k) for k in keys) / max(1, len(keys))
                        mine.append({"player_id": pid, "name": row.name, "position": row.position, "learning": int(row.learning), "before": round(before, 1), "after": round(after, 1)})
    save["rookie_minicamp"] = save.get("year")
    save["rookie_minicamp_result"] = {"year": save.get("year"), "count": count, "mine": sorted(mine, key=lambda x: -x["after"])}
    return count


def _teaching(team):
    """Facteur d'apprentissage des JEUX offensifs : le coordinateur offensif seul ; 0,75 (mauvais pédagogue) à 1,25. Les assignations dépendent aussi du coach de poste (_skill_teaching)."""
    from FootballEngine import roster
    coaches = roster.coach_table().get(team) or {}
    return _teaching_scale((coaches["OC"] if "OC" in coaches else roster.Coach()).teaching)


def scheme_complexity(team):
    """Difficulté d'apprentissage du schéma de l'OC (schemes « complexity » : 1,0 = moyen). Un playbook vaste ou lu par niveaux (Erhardt-Perkins)
    s'apprend plus lentement qu'un playbook de base (Power Run)."""
    from FootballEngine import roster
    from FootballEngine import schemes as SCH
    oc = (roster.coach_table().get(team) or {}).get("OC")
    return float(SCH.offense_scheme(oc.scheme).get("complexity", 1.0)) if oc else 1.0


class Book:
    """Maîtrises en mémoire pendant une mise à jour : (player_id, jeu) -> maîtrise, avec la maîtrise par défaut des joueurs."""

    def __init__(self, players):
        levels, teams = knowledge.mastery_rows(knowledge.MASTERY_PATH)
        self.tutored = {}
        self.m, self.team_of = dict(levels), dict(teams)
        self.worked, self.tracking = {}, True                  # {(joueur, jeu): travail reçu cette semaine} : ce qui n'y est pas s'oublie (forget)
        self._mults = {}
        self._plans = {}                                       # {(poste, jeu): [(technique, est un tracé, tracés de la même famille)]}
        self.players = players.set_index("player_id")
        learning = self.players["learning"].astype(float)
        self._career = {p: (float(e), float(l)) for p, e, l in zip(self.players.index, self.players["exp"], learning)}
        self._factor = {p: knowledge.learn_factor(float(l)) for p, l in zip(self.players.index, learning)}
        self._team = self.players["team"].to_dict()
        self._pos = self.players["position"].to_dict() if "position" in self.players.columns else {}
        self._offense = set(self.players.index[self.players["position"].isin(knowledge.OFFENSE_POSITIONS)]) if "position" in self.players.columns else set(self.players.index)

    def default(self, pid, key=""):
        return knowledge.unworked(*self._career[pid], self._pos.get(pid, ""), key, str(pid))

    def get(self, pid, play):
        play = knowledge.concept_key(play)
        v = self.m.get((pid, play))
        return self.default(pid, play) if v is None else v

    def learn(self, pid, play, rate, skill_mult=1.0, skills=None):
        """`skill_mult` : rapport entre l'apprentissage des assignations et celui du jeu (staff : coordinateur + coach de poste, voir _skill_mult)."""
        rate = max(0.0, min(0.6, rate * self.tutored.get(pid, 1.0)))                    # rookies d'un head coach pédagogue (Game/special_skills.py)
        if play.startswith(PROT.KEY) and self._pos.get(pid, "OL") not in PROT.BLOCKERS:
            return                                                                      # une protection ne se travaille qu'à ceux qui bloquent
        play = knowledge.concept_key(play)
        levels, k = self.m, (pid, play)
        m = levels.get(k)
        if m is None:
            m = self.default(pid, play)
        levels[k] = min(100.0, m + (100.0 - m) * rate)
        if self.tracking:
            self.worked[k] = self.worked.get(k, 0.0) + rate
        for s, is_route, mates in self._plan(self._pos.get(pid, ""), play) if skills is None else self._steps(skills):          # les assignations du jeu (bloc, protection, tâche de ligne) progressent aussi
            k = (pid, s)
            ms = levels.get(k)
            if ms is None:
                ms = self.default(pid, s)
            gain = min(0.6, rate * SKILL_RATE * skill_mult * (ROUTE_SPEED if is_route else 1.0))
            levels[k] = min(100.0, ms + (100.0 - ms) * gain)
            for mate in mates:                                                                                 # le tracé travaillé fait progresser sa famille
                k = (pid, mate)
                mm = levels.get(k)
                if mm is None:
                    mm = self.default(pid, mate)
                levels[k] = min(100.0, mm + (100.0 - mm) * gain * ROUTE_TRANSFER)

    def drill(self, pid, skill, rate, skill_mult=1.0):
        """Séance individuelle : la technique seule, sans jeu (un tracé profite aussi à sa famille)."""
        gain = max(0.0, min(0.6, rate * self.tutored.get(pid, 1.0) * DRILL_RATE * skill_mult))
        for s, is_route, mates in self._steps([skill]):
            for k, g in [((pid, s), gain * (ROUTE_SPEED if is_route else 1.0))] + [((pid, m), gain * ROUTE_TRANSFER) for m in mates]:
                m = self.m.get(k)
                if m is None:
                    m = self.default(*k)
                self.m[k] = min(100.0, m + (100.0 - m) * g)

    def forget(self):
        """
        Fin de semaine : un jeu (ou un élément d'appel défensif) que le joueur n'a pas répété redescend vers son niveau de départ, moins vite s'il apprend vite. Puis la
        capacité : la somme de ce qu'il sait, comptée en jeux sus à fond, ne dépasse pas durablement knowledge.play_volume ; l'excédent se perd, les jeux les moins répétés d'abord.
        """
        known = defaultdict(list)
        for (pid, key), m in self.m.items():
            if m > 0.0 and pid in self._career and not key.startswith(SIDE_KEYS):
                known[pid].append((key, m))
        for pid, rows in known.items():
            loss = min(0.5, WEEK_FORGET / self._factor[pid])
            left, total = [], 0.0
            for key, m in rows:
                d = self.default(pid, key)
                held = min(1.0, self.worked.get((pid, key), 0.0) / WEEK_HOLD)
                above = (m - d) * (1.0 - loss * (1.0 - held))
                left.append((key, d, above, held))
                total += max(0.0, above) / (100.0 - d)
            excess = OVERLOAD * (total - knowledge.play_volume(self._career[pid][1]))
            if excess > 0.0:
                weights = [max(0.0, above) / (100.0 - d) * (1.0 - OVERLOAD_KEPT * held) for _k, d, above, held in left]
                share = min(1.0, excess / sum(weights))
                left = [(key, d, above - w * share * (100.0 - d), held) for (key, d, above, held), w in zip(left, weights)]
            for key, d, above, _held in left:
                self.m[(pid, key)] = d + above
        self.worked = {}

    @staticmethod
    def _steps(skills):
        route = assignments.PREFIX + "route:"
        return [(s, s.startswith(route), assignments.route_mates(s) if s.startswith(route) else ()) for s in skills]

    def _plan(self, position, play):
        """Techniques travaillées avec un jeu à ce poste (les mêmes pour toute la mise à jour)."""
        plan = self._plans.get((position, play))
        if plan is None:
            plan = self._plans[(position, play)] = self._steps(assignments.skills_for(position, play))
        return plan

    def effective(self, pid, play):
        """Maîtrise d'un jeu telle que le moteur la lit (knowledge.mastery_of) : assignations partagées + maîtrise propre."""
        play = knowledge.concept_key(play)
        own = self.get(pid, play)
        pos = self._pos.get(pid, "")
        skills = assignments.skills_for(pos, play)
        if not skills:
            return own
        w = assignments.WEIGHTS[pos]
        return min(100.0, knowledge.familiarity(pos, play, own) * (w * sum(self.get(pid, s) for s in skills) / len(skills) + (1.0 - w) * own))

    def skill_mult(self, team, pid, coordinator_teaching):
        """`_skill_mult` de ce joueur, gardé par équipe et par poste : relire les coachs à chaque joueur coûtait des milliers de vérifications de fichiers par semaine."""
        key = (team, self._pos.get(pid, ""), coordinator_teaching)
        v = self._mults.get(key)
        if v is None:
            v = self._mults[key] = _skill_mult(*key)
        return v

    def factor(self, pid):
        return self._factor[pid]

    def save(self):
        knowledge.write_mastery(self.m, {**self.team_of, **self._team}, knowledge.MASTERY_PATH)


def _change_of_team(book):
    """Un joueur qui a changé d'équipe garde une partie de sa maîtrise (même concepts, autre terminologie)."""
    moved = {p for p, t in book.team_of.items() if p in book._team and book._team[p] != t}
    for (p, j), v in list(book.m.items()):
        if p in moved:
            d = book.default(p, j)
            book.m[(p, j)] = d + (v - d) * DECAY_NEW_TEAM
    return moved


# ----------------------------------------------------------------------------- training camp
def ai_base_offense(team, n=10, mastery=None):
    """
    Base offense d'une équipe IA selon son coordinateur : d'abord ses jeux favoris (FootballEngine/coach_book.py : ce qu'il appelle, il le travaille), puis le reste selon la part de courses (run_pass), profondeur des passes (pass_depth), schéma (jeux listés et
    jeux signature) et goûts (tempo, agressivité, trick plays : schemes.philosophy_weight). Les trick plays n'entrent jamais dans la base d'un coach qui
    n'aime pas ça ; un playbook ne retient pas non plus de jeux de spécialité qu'il ne liste pas.
    `mastery` ({concept: 0-100}) : à goût voisin, les concepts que l'équipe maîtrise déjà passent devant (votre équipe, voir user_base_offense).
    """
    from FootballEngine import roster
    from FootballEngine import coach_book
    from FootballEngine import schemes as SCH
    oc = (roster.coach_table().get(team) or {}).get("OC") or (roster.Coach() if team in roster.coach_table() else None)
    run_pass = oc.run_pass if oc else 50.0
    depth_pref = (oc.pass_depth if oc else 50.0) / 100.0
    scheme = (coach_book.offense(oc) if oc.design else SCH.offense_scheme(oc.scheme)) if oc else {}
    fav = set(coach_book.of("off", oc).get("fav", ())) if oc else set()

    def taste(kind, pid):
        w = SCH.play_weight(scheme, kind, pid) * (SCH.philosophy_weight(oc, pid) if oc else 1.0)
        return w * (0.35 if getattr(RUN_PLAYS.get(pid) or PASS_CONCEPTS.get(pid), "trick", False) else 1.0) * (1.4 if pid in scheme.get("signature", ()) else 1.0)

    n_runs = max(3, min(5, round(n * (1.0 - run_pass / 100.0) * 0.7 + 1)))
    classic = ["inside_center", "outside_right", "inside_left", "outside_left", "inside_right", "draw", "counter_left", "counter_right"]
    run_pool = [p for p in RUN_PLAYS if p not in ("qb_sneak", "inside_center") and taste("runs", p) >= 0.7]       # le sneak est un jeu de situation
    known = lambda p: (mastery or {}).get(knowledge.concept_key(p), 0.0) / 100.0
    ranked = sorted(run_pool, key=lambda p: (-round(taste("runs", p) * (1.0 + known(p)), 2), classic.index(p) if p in classic else 99, p))
    runs = [] if oc and oc.design and oc.design["mode"] == "scratch" else ["inside_left"]          # un concept s'apprend des deux côtés : on n'en compte qu'un seul
    for p in sorted(ranked, key=lambda p: coach_book.run_family(p) not in fav):        # ses favoris d'abord
        if len(runs) >= n_runs:
            break
        if knowledge.concept_key(p) not in runs:
            runs.append(knowledge.concept_key(p))
    depth_val = {"short": 0.0, "intermediate": 0.5, "deep": 1.0}
    passes = sorted((c for c in PASS_CONCEPTS.values() if c.id != "screen" and taste("concepts", c.id) >= 0.7),
                    key=lambda c: (round(abs(depth_val[c.depth] - depth_pref) - 0.3 * math.log(taste("concepts", c.id)) - MASTERY_PULL * known(c.id), 2), c.id))
    mine = [c for c in passes if c.id in fav][:n - n_runs - 1]                       # une place au moins reste à un jeu du système
    return runs + [c.id for c in mine + [c for c in passes if c not in mine]][:n - n_runs]


MASTERY_PULL = 0.6          # 50 points de maîtrise d'écart pèsent autant qu'un bon demi-cran de profondeur de passe


def user_base_offense(team, book=None):
    """La base conseillée à votre équipe : le goût du coordinateur, corrigé par ce que vos joueurs savent déjà faire."""
    players = offense_players()
    mine = list(players.loc[players["team"] == team, "player_id"])
    book = book or Book(players)
    keys = {knowledge.concept_key(p) for p in OFF_PLAYS}
    return ai_base_offense(team, mastery={k: sum(book.effective(pid, k) for pid in mine) / max(1, len(mine)) for k in keys})


def camp_view(save):
    """Training camp de votre équipe (intersaison, avant le début de la saison)."""
    team = save.get("team")
    st = save.get("training_camp") or {}
    if st.get("year") != save.get("year"):
        st = {}
    st = st or _camp_draft(save, "training_camp")
    players = offense_players()
    mine = players[players["team"] == team]
    book = Book(players)
    advised = user_base_offense(team, book)
    base = load_base().get(team) or advised
    plays = concepts_of(st.get("plays") or base)
    roster_view = mine.sort_values(["position", "grade"], ascending=[True, False])
    from FootballEngine import concepts as CPT
    from FootballEngine import roster
    oc = (roster.coach_table().get(team) or {}).get("OC")
    in_book = offense_playbook(oc)
    mc = save.get("rookie_minicamp_result") or {}
    minicamp = mc if mc.get("year") == save.get("year") else None
    team_all = all_players()
    team_all = team_all[team_all["team"] == team]
    rookies = rookies_of(team_all) if minicamp is None else set()
    return {"available": save.get("phase") == "preseason", "done": bool(st.get("done")), "minicamp": minicamp,
            "rookies_waiting": [{"player_id": r.player_id, "name": r.name, "position": r.position, "learning": int(r.learning)} for r in team_all.itertuples() if r.player_id in rookies], "min": CAMP_MIN, "max": CAMP_MAX,
            "selected": plays, "concepts": True, "players_selected": st.get("players") or list(mine["player_id"]), "result": st.get("result"),
            "categories": [{"id": k, "label": n} for k, n in CPT.GRAND_TYPES], "recommended": advised, "scheme": oc.scheme if oc else "",
            "plays": [{"id": p, "label": concept_label(p), "kind": "run" if p in RUN_PLAYS else "pass", "category": CPT.grand_type(p), "in_playbook": any(knowledge.concept_key(q) == p for q in in_book),
                       "mastery": round(sum(book.effective(pid, p) for pid in mine["player_id"]) / max(1, len(mine)), 1)} for p in OFF_PLAYS if knowledge.concept_key(p) == p],
            "players": [{"player_id": r.player_id, "name": r.name, "position": r.position, "learning": int(r.learning), "volume": round(knowledge.play_volume(r.learning)),
                         "mastery": round(sum(book.effective(r.player_id, p) for p in plays) / len(plays), 1)} for r in roster_view.itertuples()]}


DEF_CAMP_MIN, DEF_CAMP_MAX = 4, 12            # éléments de la base défensive (fronts, couvertures, blitzes)


def defense_camp_view(save):
    """Training camp de votre défense : la base défensive (fronts, couvertures, blitzes) et les défenseurs qui la travaillent."""
    from FootballEngine import roster
    from FootballEngine.playbook import BLITZES, COVERAGES, DEF_FRONTS
    team = save.get("team")
    st = save.get("defense_camp") or {}
    if st.get("year") != save.get("year"):
        st = {}
    st = st or _camp_draft(save, "defense_camp")
    dc = (roster.coach_table().get(team) or {}).get("DC")
    in_book = defense_playbook(dc)
    players = defense_players()
    mine = players[players["team"] == team]
    book = Book(all_players())
    base = load_base_defense().get(team) or ai_base_defense(team)
    keys = st.get("keys") or base
    pids = list(mine["player_id"])
    kinds = [("front", "Fronts", DEF_FRONTS), ("cov", "Coverages", COVERAGES), ("blitz", "Blitzes", {b: v for b, v in BLITZES.items() if b != "none"})]
    items = [{"id": f"{kind}:{i}", "label": v.name, "category": kind, "in_playbook": f"{kind}:{i}" in in_book,
              "mastery": round(sum(book.effective(pid, f"{kind}:{i}") for pid in pids) / max(1, len(pids)), 1)} for kind, _n, reg in kinds for i, v in reg.items()]
    roster_view = mine.sort_values(["position", "grade"], ascending=[True, False])
    return {"available": save.get("phase") == "preseason", "done": bool(st.get("done")), "min": DEF_CAMP_MIN, "max": DEF_CAMP_MAX, "selected": keys, "recommended": ai_base_defense(team),
            "players_selected": st.get("players") or pids, "result": st.get("result"), "scheme": dc.scheme if dc else "",
            "categories": [{"id": k, "label": n} for k, n, _r in kinds], "keys": items,
            "players": [{"player_id": r.player_id, "name": r.name, "position": r.position, "learning": int(r.learning), "volume": round(knowledge.play_volume(r.learning)),
                         "mastery": round(sum(book.effective(r.player_id, k) for k in keys) / max(1, len(keys)), 1)} for r in roster_view.itertuples()]}


def run_defense_camp(save, keys=None, player_ids=None):
    """Lance le training camp de votre défense (choix des éléments de la base défensive et des défenseurs qui les apprennent)."""
    if save.get("phase") != "preseason":
        raise ValueError("Training camp takes place in the offseason, before the season starts.")
    st = save.get("defense_camp") or {}
    if st.get("year") == save["year"] and st.get("done"):
        raise ValueError("This season's defensive camp is already done.")
    team = save["team"]
    keys = list(dict.fromkeys(keys or ai_base_defense(team)))
    if not DEF_CAMP_MIN <= len(keys) <= DEF_CAMP_MAX:
        raise ValueError(f"Choose between {DEF_CAMP_MIN} and {DEF_CAMP_MAX} elements for the base defense.")
    valid = set(def_keys_all())
    unknown = [k for k in keys if k not in valid]
    if unknown:
        raise ValueError(f"Unknown defensive element: {unknown[0]}")
    dplayers = defense_players()
    mine = set(dplayers.loc[dplayers["team"] == team, "player_id"])
    pids = [str(p) for p in (player_ids or mine) if str(p) in mine]
    if not pids:
        raise ValueError("Select at least one player.")
    offense = offense_players()
    book = Book(pd.concat([offense, dplayers], ignore_index=True))
    _change_of_team(book)
    _change_of_staff(book)
    rookie_minicamp(save, book, offense, dplayers)
    before = {k: sum(book.effective(pid, k) for pid in pids) / len(pids) for k in keys}
    _camp_gain(book, pids, keys, _teaching_def(team), team=team)
    after = {k: sum(book.effective(pid, k) for pid in pids) / len(pids) for k in keys}
    book.save()
    base = load_base_defense()
    base[team] = keys
    _write_base_defense(base)
    result = [{"key": k, "label": def_key_label(k), "before": round(before[k], 1), "after": round(after[k], 1)} for k in keys]
    save["defense_camp"] = {"year": save["year"], "keys": keys, "players": pids, "done": True, "result": result}
    write_save(save)
    return defense_camp_view(save)


def _camp_gain(book, pids, plays, teach, complexity=1.0, team=None):
    dil_plays = min(1.0, 8.0 / max(1, len(plays))) ** 0.7
    dil_players = min(1.25, (22.0 / max(10, len(pids))) ** 0.3)
    for pid in pids:
        rate = CAMP_RATE * book.factor(pid) * teach * dil_plays * dil_players / complexity
        mult = book.skill_mult(team, pid, teach) if team else 1.0
        for play in plays:
            book.learn(pid, play, rate, mult)


def _camp_draft(save, camp):
    """Choix cochés à l'écran mais pas encore lancés (cette saison), pour « training_camp » ou « defense_camp »."""
    draft = save.get(camp + "_draft") or {}
    return draft if draft.get("year") == save.get("year") else {}


def keep_camp_draft(save, camp, chosen, player_ids):
    """Enregistre la sélection en cours : elle survit au rafraîchissement de l'écran et sert si le camp passe sans « Start »."""
    save[camp + "_draft"] = {"year": save.get("year"), ("plays" if camp == "training_camp" else "keys"): list(chosen or []), "players": list(player_ids or [])}
    write_save(save)
    return {"ok": True}


def _run_camp_drafts(save):
    """Avant les camps de la ligue : lance les vôtres avec la sélection restée à l'écran, si elle est complète."""
    for camp, key, run, low, high in (("training_camp", "plays", run_camp, CAMP_MIN, CAMP_MAX), ("defense_camp", "keys", run_defense_camp, DEF_CAMP_MIN, DEF_CAMP_MAX)):
        st, draft = save.get(camp) or {}, _camp_draft(save, camp)
        if draft and not (st.get("year") == save.get("year") and st.get("done")) and low <= len(draft[key]) <= high:
            run(save, draft[key], draft["players"])


def run_camp(save, plays=None, player_ids=None):
    """Lance le training camp de votre équipe (choix des jeux de la base offense et des joueurs qui les apprennent)."""
    if save.get("phase") != "preseason":
        raise ValueError("Training camp takes place in the offseason, before the season starts.")
    st = save.get("training_camp") or {}
    if st.get("year") == save["year"] and st.get("done"):
        raise ValueError("This season's training camp is already done.")
    team = save["team"]
    plays = concepts_of(plays or user_base_offense(team))
    if not CAMP_MIN <= len(plays) <= CAMP_MAX:
        raise ValueError(f"Choose between {CAMP_MIN} and {CAMP_MAX} concepts for the base offense.")
    unknown = [p for p in plays if p not in RUN_PLAYS and p not in PASS_CONCEPTS]
    if unknown:
        raise ValueError(f"Unknown play: {unknown[0]}")
    players = offense_players()
    mine = set(players.loc[players["team"] == team, "player_id"])
    pids = [str(p) for p in (player_ids or mine) if str(p) in mine]
    if not pids:
        raise ValueError("Select at least one player.")
    book = Book(all_players())
    _change_of_team(book)
    _change_of_staff(book)
    rookie_minicamp(save, book, offense_players(), defense_players())
    before = {p: sum(book.effective(pid, p) for pid in pids) / len(pids) for p in plays}
    _camp_gain(book, pids, plays, _teaching(team), scheme_complexity(team), team)
    after = {p: sum(book.effective(pid, p) for pid in pids) / len(pids) for p in plays}
    book.save()
    base = load_base()
    base[team] = plays
    _write_base(base)
    result = [{"play": p, "label": concept_label(p), "before": round(before[p], 1), "after": round(after[p], 1)} for p in plays]
    save["training_camp"] = {"year": save["year"], "plays": plays, "players": pids, "done": True, "result": result}
    write_save(save)
    return camp_view(save)


def run_minicamp(save):
    """Rookie minicamp seul (une fois par saison, présaison) : les rookies de toute la ligue travaillent la base de leur équipe. Retourne le nombre de rookies."""
    if save.get("phase") != "preseason":
        raise ValueError("The rookie minicamp takes place in the preseason, after the draft.")
    if not on():
        save["rookie_minicamp"], save["rookie_minicamp_result"] = save.get("year"), {"year": save.get("year"), "count": 0, "mine": []}
        write_save(save)
        return 0
    players, dplayers = offense_players(), defense_players()
    book = Book(pd.concat([players, dplayers], ignore_index=True))
    _change_of_team(book)
    _change_of_staff(book)
    n = rookie_minicamp(save, book, players, dplayers)
    book.save()
    write_save(save)
    return n


def ai_camps(save):
    """Training camp : les équipes IA font leur camp (et la vôtre aussi si vous ne l'avez pas fait, avec la base conseillée). Une seule fois par saison."""
    if save.get("ai_camps") == save.get("year"):
        return
    learn = on()
    if learn and save.get("team") and save.get("phase") == "preseason":
        _run_camp_drafts(save)
    players, dplayers = offense_players(), defense_players()
    book = Book(pd.concat([players, dplayers], ignore_index=True)) if learn else None
    if learn:
        _change_of_team(book)
        _change_of_staff(book)
        rookie_minicamp(save, book, players, dplayers)
    base = load_base()
    st = save.get("training_camp") or {}
    user_done = st.get("year") == save.get("year") and st.get("done")
    for team, g in players.groupby("team"):
        if team == save.get("team") and user_done:
            continue
        plays = user_base_offense(team, book) if book and team == save.get("team") else ai_base_offense(team)
        base[team] = plays
        if learn:
            _camp_gain(book, list(g["player_id"]), plays + coach_inventions(team), _teaching(team), team=team)          # les jeux inventés prennent du temps au reste
    base_def = load_base_defense()                                  # défense : base choisie selon le schéma du DC, camp pour toutes les équipes (la vôtre aussi si vous ne l'avez pas fait)
    dst = save.get("defense_camp") or {}
    user_def_done = dst.get("year") == save.get("year") and dst.get("done")
    for team, g in dplayers.groupby("team"):
        if team == save.get("team") and user_def_done:
            continue
        keys = ai_base_defense(team)
        base_def[team] = keys
        if learn:
            _camp_gain(book, list(g["player_id"]), keys, _teaching_def(team), team=team)
    if learn:
        book.save()
    _write_base(base)
    _write_base_defense(base_def)
    if save.get("team") and not user_done:
        save["training_camp"] = {"year": save["year"], "plays": base.get(save["team"], []), "done": True, "auto": True}
    if save.get("team") and not user_def_done:
        save["defense_camp"] = {"year": save["year"], "keys": base_def.get(save["team"], []), "done": True, "auto": True}
    save["ai_camps"] = save.get("year")


# ----------------------------------------------------------------------------- semaine et matchs
def coach_inventions(team):
    """Clés des jeux inventés par le coordinateur offensif de l'équipe (FootballEngine/coach_lab.py)."""
    from FootballEngine import coach_book, roster
    oc = (roster.coach_table().get(team) or {}).get("OC")
    return [k for _, k in coach_book.own_plays(coach_book.of("off", oc))] if oc else []


def user_week_plays(save):
    """Jeux travaillés cette semaine par votre équipe : play calling sheet + focus offensifs du meeting (à défaut : la base offense)."""
    team = save.get("team")
    plays = sheet_plays(save)
    for f in (save.get("gameplan") or {}).get("offense", []):
        plays += list(FOCUS_PLAYS.get(f, ()))
    plays = [p for p in dict.fromkeys(plays) if p in RUN_PLAYS or p in PASS_CONCEPTS or p.startswith(PROT.KEY)]
    return (plays or load_base().get(team, [])) + my_concepts(team) + coach_inventions(team)          # un concept créé se travaille chaque semaine


def sheet_plays(save):
    """Jeux écrits sur votre play calling sheet d'attaque (sans doublon)."""
    team = save.get("team")
    if not team or not save.get("year"):
        return []
    calls = [callsheet.to_call(e, team) for entries in (adapter.load_call_sheet(save["year"], team) or {}).values() for e in entries]
    calls = [c for c in calls if c is not None]
    plays = [c.play for c in calls if not (c.custom and c.custom.concept) and (c.play in RUN_PLAYS or c.play in PASS_CONCEPTS)]      # un concept à vous se travaille sous sa propre clé (my_concepts), pas sous son jeu générique
    prots = [PROT.key(c.custom.protect or (c.custom.concept or {}).get("protection", "")) for c in calls if c.custom and c.kind == "pass" and not CP.is_screen(c.custom)]
    return list(dict.fromkeys(plays + [p for p in prots if p]))                             # les protections choisies se travaillent comme des jeux


def sheet_defense(save):
    """Clés défensives de votre play calling sheet (fronts, couvertures, blitzes)."""
    team = save.get("team")
    return callsheet.def_keys(adapter.load_call_sheet(save["year"], team, "defense"), team) if team and save.get("year") else []


def with_sheet(learn, sheet):
    """
    Une séance donne une part de ses répétitions (SHEET_SHARE) aux jeux de la feuille : le total ne bouge pas, une feuille courte se travaille à fond, une feuille longue
    en surface. Sans feuille, la séance reste telle quelle.
    """
    if not sheet or not learn:
        return learn
    out = {k: r * (1.0 - SHEET_SHARE) for k, r in learn.items()}
    each = SHEET_SHARE * sum(learn.values()) / len(sheet)
    for k in sheet:
        out[k] = out.get(k, 0.0) + each
    return out


def my_fronts(team):
    """Clés de maîtrise des fronts créés par le joueur."""
    from FootballEngine import custom_front as CF, team_settings as TS
    return [f"front:{CF.front_id(d)}" for d in TS.get(team).get("custom_fronts") or []] if team else []


def my_pressures(team):
    """Clés de maîtrise des pressions créées par le joueur."""
    from FootballEngine import custom_pressure as CPR, team_settings as TS
    return [f"blitz:{CPR.pressure_id(d)}" for d in TS.get(team).get("custom_pressures") or []] if team else []


def my_coverages(team):
    """Clés de maîtrise des couvertures créées par le joueur."""
    from FootballEngine import custom_coverage as CCV, team_settings as TS
    return [f"cov:{CCV.coverage_id(d)}" for d in TS.get(team).get("custom_coverages") or []] if team else []


def my_concepts(team):
    """Clés de maîtrise des concepts créés par le joueur."""
    from FootballEngine import custom_concept as CC, team_settings as TS
    return [CC.concept_id(c) for c in TS.get(team).get("custom_concepts") or []] if team else []


def knowledge_motion_key(motion_id):
    from FootballEngine import motions
    return motions.mastery_key(motion_id)


def _called(year, game_ids):
    """Jeux appelés par chaque équipe dans les matchs de la semaine, et snaps de chaque joueur offensif par jeu. Les appels défensifs (clés front / couverture /
    blitz) et les snaps des défenseurs sont comptés dans les mêmes tables : calls[équipe défensive] et snaps[joueur défensif]."""
    from FootballEngine import gamelog
    calls, snaps = defaultdict(Counter), defaultdict(Counter)
    for gid in game_ids:
        path = f"Games/{year}/GameLogs/{gid}_events.json"
        for e in gamelog.events(path) or ():
            if e.get("type") not in ("run", "pass", "sack"):
                continue
            play = (e.get("offense_call") or {}).get("play")
            if not play:
                continue
            calls[e["situation"]["offense"]][play] += 1
            for pid in (e.get("on_field") or {}).get("offense", []):
                key = (e.get("offense_call") or {}).get("concept") or play
                job = ((e.get("offense_call") or {}).get("jobs") or {}).get(str(pid))          # en match on n'apprend que le tracé couru
                snaps[str(pid)][f"{key}|{job}" if job else key] += 1
            oc = e.get("offense_call") or {}
            if oc.get("motion") and oc.get("motion_player"):                 # le joueur qui a bougé apprend la motion (et son timing)
                snaps[str(oc["motion_player"])][knowledge_motion_key(oc["motion"])] += 1
            if oc.get("no_huddle"):                                         # un jeu joué sans huddle : les joueurs apprennent sa version no huddle
                for pid in (e.get("on_field") or {}).get("offense", []):
                    snaps[str(pid)][f"nh:{play}"] += 1
            sit = _situation_of(e.get("situation") or {}, oc.get("clock_mode"))
            if sit is not None:                                     # football de situation : chaque joueur sur le terrain apprend la situation jouée
                for side in ("offense", "defense"):
                    for pid in (e.get("on_field") or {}).get(side, []):
                        snaps[str(pid)][SIT.key(sit)] += 1
            dcall = e.get("defense_call") or {}
            if dcall.get("coverage"):
                keys = knowledge.def_keys(dcall.get("front"), dcall.get("coverage"), dcall.get("blitz"))
                for k in keys:
                    calls[e["situation"]["defense"]][k] += 1
                for pid in (e.get("on_field") or {}).get("defense", []):
                    for k in keys:
                        snaps[str(pid)][k] += 1
    return calls, snaps


def _situation_of(sit, mode=None):
    try:
        return SIT.classify(int(sit["down"]), int(sit["distance"]), int(sit["yard_line"]), int(sit["quarter"]), int(sit["clock"]), mode)
    except (KeyError, TypeError, ValueError):
        return None


SIT_WEEK_RATE = 0.04 * 4 / len(SIT.SITUATIONS)                         # apprentissage hebdomadaire d'une situation (3e essai, zone rouge...) à la part d'entraînement par défaut


def _train_situations(save, book, skip_team=None):
    """
    Football de situation : chaque semaine, les joueurs de chaque équipe travaillent les quatre situations (clés `sit:*`), au rythme de la part
    d'entraînement donnée au football de situation (0 % : rien ; 20 % : le double) et du coordinateur de leur côté (teaching).
    """
    share = {}
    for pid, team in book._team.items():
        if not team or pid not in book.players.index:
            continue
        if skip_team and team == skip_team:
            continue                                                  # votre équipe : situations travaillées au calendrier jour par jour
        if team not in share:
            share[team] = (training.sit_share(save, team) / training.DEFAULT_SIT, _teaching(team), _teaching_def(team), training.sit_focus(save, team))
        f, t_off, t_def, focus = share[team]
        if f <= 0:
            continue
        teach = t_off if pid in book._offense else t_def
        for s in SIT.SITUATIONS:                            # la priorité de la semaine prend une plus grande part du temps (même total)
            book.learn(pid, SIT.key(s), SIT_WEEK_RATE * book.factor(pid) * teach * f * SIT.learning_weight(focus, s))


MOTION_WEEK_RATE = 0.035                       # apprentissage hebdomadaire d'une motion du vocabulaire du schéma (receveurs, tight ends et backs)


def _train_motions(save, book):
    """
    Motions : chaque semaine, les receveurs, tight ends et running backs de chaque équipe répètent les motions du vocabulaire de leur schéma offensif (clé « motion:<id> », plus
    l'assignation partagée de timing). Rythme : apprentissage du joueur x enseignement du staff offensif ; un nouveau coordinateur change le vocabulaire (les motions d'avant
    ne sont plus travaillées et s'oublient en intersaison).
    """
    from FootballEngine import motions, roster, team_settings
    teach, vocab = {}, {}
    for pid, team in book._team.items():
        if not team or pid not in book.players.index or book._pos.get(pid) not in assignments.MOTION_POSITIONS:
            continue
        if team not in vocab:
            oc = (roster.coach_table().get(team) or {}).get("OC")
            use = motions.SCHEME_USE.get(oc.scheme if oc else "")
            vocab[team] = list(use["weights"]) if use else []
            own = [motions.book_id(p.get("motion")) for key in ("custom_plays", "custom_procedures") for p in team_settings.get(team).get(key) or []]      # les motions de vos procédures se répètent aussi
            vocab[team] += [mid for mid in dict.fromkeys(own) if mid in motions.MOTIONS and mid not in vocab[team]]
            teach[team] = _teaching(team)
        for mid in vocab[team]:
            book.learn(pid, motions.mastery_key(mid), MOTION_WEEK_RATE * book.factor(pid) * teach[team])


NH_WEEK_RATE = 0.04                            # apprentissage hebdomadaire d'un jeu du paquet no huddle à la part d'entraînement par défaut


def _train_nohuddle(save, book):
    """
    No huddle : chaque semaine, les joueurs d'attaque répètent les jeux du paquet no huddle de leur OC (clé « nh:<jeu> »), au rythme de la part d'entraînement
    donnée au no huddle (0 % : rien ; 20 % : le double) et de l'enseignement du staff offensif. Un nouveau paquet (autre OC) change les jeux travaillés.
    """
    from FootballEngine import nohuddle, roster
    from FootballEngine import team_settings as TS
    pack, rate = {}, {}
    for pid, team in book._team.items():
        if not team or pid not in book.players.index or pid not in book._offense:
            continue
        if team not in pack:
            oc = (roster.coach_table().get(team) or {}).get("OC")
            pack[team] = nohuddle.default_package(type("T", (), {"oc": oc, "nh_package": TS.get(team).get("nh_package")})()) if oc else []      # le paquet que vous avez fixé (Teams/team_settings.json) est celui qui se répète
            rate[team] = (training.nh_share(save, team) / training.DEFAULT_NH, _teaching(team))
        f, teach = rate[team]
        if f <= 0:
            continue
        for play in pack[team]:
            book.learn(pid, nohuddle.key(play), NH_WEEK_RATE * book.factor(pid) * teach * f)


def week_update(save, week, game_ids=(), day_target=None, teams=None):
    """
    Après une semaine : entraînement (jeux du meeting / base offense) puis apprentissage par les snaps du match.
    Pour votre équipe, le calendrier jour par jour (Game/day_calendar) remplace l'entraînement hebdomadaire du playbook et des situations : les jours pas encore joués
    jusqu'au match (ou jusqu'à `day_target`, fin exclue, pour le camp) sont rattrapés avec le plan du joueur ou la recommandation du staff. Hors calendrier (playoffs, sauvegarde
    sans calendrier), le pas hebdomadaire reste en vigueur.
    """
    from Game import day_calendar
    if not on():                                                    # les jours passent quand même (usure, entraînement personnel)
        until = day_target if day_target is not None else (day_calendar.week_target(save, week) if int(week) >= 1 else None)
        if save.get("team") and until is not None:
            day_calendar.settle(save, until, day_calendar.week_start(save, week) if day_target is None else None)
        _keep_days(save, (save.get("day_training") or {}).get("pending") or [])
        return
    players, dplayers = offense_players(), defense_players()
    if players.empty:
        return
    if teams is not None:                                           # playoffs : seules les équipes qui jouent la ronde s'entraînent
        players, dplayers = players[players["team"].isin(teams)], dplayers[dplayers["team"].isin(teams)]
        if players.empty:
            return
    book = Book(pd.concat([players, dplayers], ignore_index=True))
    _change_of_staff(book)
    from Game import special_skills
    book.tutored = special_skills.tutored(save, players)
    base = load_base()
    calls, snaps = _called(save["year"], game_ids)
    until = day_target if day_target is not None else (day_calendar.week_target(save, week) if int(week) >= 1 else None)
    start = day_calendar.week_start(save, week) if (until is not None and day_target is None) else None
    daily = bool(save.get("team")) and until is not None and day_calendar.settle(save, until, start) > 0
    if daily or day_calendar.driving(save):
        pending = list((save.get("day_training") or {}).get("pending") or [])
        apply_day_activities(save, book, pending + list((save.get("day_training") or {}).get("pending_learn") or []))
        st = save.setdefault("day_training", {})
        st["acts_week"] = list(st.get("acts_week") or []) + pending
        st["pending"] = []
        st["pending_learn"] = []
    skip = save.get("team") if (daily or day_calendar.driving(save)) else None
    _replay_work(save, book)
    book.short = {} if teams is not None else short_weeks(save, week)
    _train(save, players, book, base, calls, skip_team=skip)
    _train_defense(save, dplayers, book, calls, skip_team=skip)
    if skip:
        _review_defense(save, dplayers, book, calls, skip)
    _learn_snaps(book, snaps)
    _train_special_teams(save, book)
    _train_situations(save, book, skip_team=skip)
    _train_motions(save, book)
    _train_nohuddle(save, book)
    book.forget()
    book.save()


def auto_drill(team, book, position, pids, sheet=()):
    """La technique que le staff fait travailler à ce poste : la plus faible parmi celles que demandent vos jeux (base et feuille), à défaut parmi toutes."""
    every = assignments.all_skills(position)
    if not every or not pids:
        return None
    plays = list(load_base().get(team, [])) + list(sheet)
    used = {s for p in plays for s in assignments.skills_for(position, p)}
    return min((s for s in every if s in used or not used), key=lambda s: (sum(book.get(p, s) for p in pids) / len(pids), s), default=None)


def _run_drill(save, book, team, mine, drill, teaching, sheet):
    """Séance individuelle : une technique par poste de votre unité (votre choix, sinon celle du staff)."""
    from Game import day_calendar
    role = day_calendar.role_of(save)
    by_pos = defaultdict(list)
    for pid in mine:
        if role != ("dc" if pid in book._offense else "oc"):
            by_pos[book._pos.get(pid, "")].append(pid)
    for pos, pids in by_pos.items():
        skill = drill["picks"].get(pos) or auto_drill(team, book, pos, pids, sheet)
        if not skill:
            continue
        for pid in pids:
            teach = teaching[0] if pid in book._offense else teaching[1]
            book.drill(pid, skill, drill["rate"] * book.factor(pid) * teach, book.skill_mult(team, pid, teach))


def _note_work(save, done):
    """Calendrier jour par jour : le travail des séances s'additionne jusqu'à la fin de la semaine, où l'on compte ce qui s'oublie."""
    worked = save.setdefault("day_training", {}).setdefault("worked", {})
    for key, rate in done.items():
        key = knowledge.concept_key(key)
        worked[key] = round(worked.get(key, 0.0) + rate, 5)


def _replay_work(save, book):
    """Rend à chaque joueur de votre équipe le travail des séances de la semaine (_note_work), à son rythme d'apprentissage."""
    worked = (save.get("day_training") or {}).pop("worked", None)
    for pid in [p for p, t in book._team.items() if t == save.get("team")] if worked else ():
        for key, rate in worked.items():
            if (":" in key and not key.startswith("custom:")) != (pid in book._offense):
                book.worked[(pid, key)] = book.worked.get((pid, key), 0.0) + rate * book.factor(pid)


def apply_day_activities(save, book, activities):
    """Applique les gains d'apprentissage des demi-journées jouées (`activities`) aux joueurs de votre équipe : jeux travaillés (attaque) et situations (toutes les unités), avec
    la facilité d'apprentissage du joueur, l'enseignement du coordinateur et la complexité du schéma, comme l'entraînement hebdomadaire."""
    from Game import day_plan as DP
    team = save.get("team")
    if not team or not activities:
        return 0
    talk = float(save.get("learn_factor") or 1.0)                              # discours du samedi : séance vidéo, avertissement, jour de repos (Game/saturday.py)
    coord, coord_def, cx = _teaching(team) * talk, _teaching_def(team) * talk, scheme_complexity(team)
    mine = [pid for pid, t in book._team.items() if t == team and pid in book.players.index]
    base_def = load_base_defense().get(team, [])
    base_dil = min(1.0, 6.0 / len(base_def)) ** 0.7 if base_def else 0.0
    concepts = my_concepts(team)
    concept_dil = 1.0 / max(1, len(concepts)) ** 0.7                        # plus il y en a, moins chacun progresse
    fronts = my_fronts(team) + my_pressures(team) + my_coverages(team)
    front_dil = 1.0 / max(1, len(fronts)) ** 0.7
    on_sheet, on_sheet_def = sheet_plays(save), sheet_defense(save)
    passive_learn = with_sheet({k: WEEK_RATE * base_dil / DP.STD_PLAY_SLOTS for k in base_def}, on_sheet_def)
    n, done, book.tracking = 0, Counter(), False
    for act in activities:
        eff = DP.effect(act)
        if not (eff["learn"] or eff["sit"] or eff["drill"]):
            continue
        walk = eff["kind"] == "walkthrough"                                     # au pas : ni la leçon manquée ni le travail passif de la défense ne s'y règlent
        if eff["learn"] and not walk and save.pop("lesson_debt", None):               # le head coach a passé cette séance avec un rookie (compétence Teacher)
            continue
        learn_off = with_sheet({k: r for k, r in eff["learn"].items() if ":" not in k}, on_sheet)
        learn_def = with_sheet({k: r for k, r in eff["learn"].items() if ":" in k}, on_sheet_def)
        # séance d'attaque (jeux, packages) : la défense travaille sa base en même temps (équipes au complet) ; une semaine type de 4 séances = le pas hebdomadaire de la défense
        passive = not walk and bool(eff["learn"]) and any(":" not in k for k in eff["learn"]) and base_def
        rates_off, rates_def = [r for k, r in eff["learn"].items() if ":" not in k], [r for k, r in eff["learn"].items() if ":" in k]
        done.update({k: r * coord / cx for k, r in learn_off.items()})
        done.update({k: sum(rates_off) / len(rates_off) * concept_dil * coord / cx for k in concepts if rates_off})
        done.update({k: r * coord_def for k, r in learn_def.items()})
        done.update({k: r * coord_def for k, r in passive_learn.items() if passive})
        done.update({k: sum(rates_def) / len(rates_def) * front_dil * coord_def for k in fronts if rates_def})
        for pid in mine:
            if passive and pid not in book._offense:
                mult = book.skill_mult(team, pid, coord_def)
                for key, rate in passive_learn.items():
                    book.learn(pid, key, rate * book.factor(pid) * coord_def, mult)
            offense = pid in book._offense
            f = book.factor(pid)
            if eff["learn"]:
                if offense:                                                   # les jeux : l'attaque ; les clés « front: / cov: / blitz: » : la défense (séances de défense)
                    mult = book.skill_mult(team, pid, coord)
                    for play, rate in learn_off.items():
                        book.learn(pid, play, rate * f * coord / cx, mult)
                    for key in concepts if rates_off else ():           # toute séance de jeux fait aussi répéter vos concepts
                        book.learn(pid, key, sum(rates_off) / len(rates_off) * concept_dil * f * coord / cx, mult)
                else:
                    mult = book.skill_mult(team, pid, coord_def)
                    for key, rate in learn_def.items():
                        book.learn(pid, key, rate * f * coord_def, mult)
                    for key in fronts if rates_def else ():                  # toute séance de défense fait aussi répéter vos fronts
                        book.learn(pid, key, sum(rates_def) / len(rates_def) * front_dil * f * coord_def, mult)
            for sit, rate in eff["sit"].items():
                book.learn(pid, SIT.key(sit), rate * f * (coord if offense else coord_def))
        if eff["drill"]:
            _run_drill(save, book, team, mine, eff["drill"], (coord, coord_def), on_sheet)
        n += 1
    book.tracking = True
    _note_work(save, done)
    return n


def flush_day_training(save, activities, learn_only=()):
    """Next / Skip to : applique tout de suite les jours joués (un chargement du playbook par appel), puis les garde pour l'entraînement personnel de la semaine."""
    players, dplayers = offense_players(), defense_players()
    if not players.empty and on():
        book = Book(pd.concat([players, dplayers], ignore_index=True))
        apply_day_activities(save, book, list(activities) + list(learn_only))
        book.save()
    _keep_days(save, activities)


def _keep_days(save, activities):
    """Les demi-journées jouées sont gardées pour l'usure et l'entraînement personnel de la semaine."""
    st = save.setdefault("day_training", {})
    st["acts_week"] = list(st.get("acts_week") or []) + list(activities)
    st["pending"] = []
    st["pending_learn"] = []                                        # séances que l'attaque fait en parallèle d'un coordinateur défensif : apprises, jamais comptées dans l'usure


def snap_update(save, game_ids=()):
    """Match de présaison : seuls les actions jouées font apprendre le playbook (pas d'entraînement de la semaine)."""
    if not on():
        return
    players = offense_players()
    if players.empty:
        return
    book = Book(pd.concat([players, defense_players()], ignore_index=True))
    _calls, snaps = _called(save["year"], game_ids)
    _learn_snaps(book, snaps)
    book.save()


ST_UNIT_WEEKS = 3                             # les alignements d'équipes spéciales utilisés pour l'apprentissage sont recalculés toutes les 3 semaines
_ST_UNITS = {}
ST_WEEK_RATE = 0.05                           # apprentissage hebdomadaire d'une phase d'équipes spéciales (par part d'entraînement ST normale) : les alignements se répètent peu, il faut les travailler


def _train_special_teams(save, book):
    """
    Équipes spéciales : chaque semaine, les joueurs alignés dans une phase (KO, KR, PR, PUNT, FG, FGB) en apprennent le principe (clé `st:<phase>`).
    Le rythme dépend du temps d'entraînement donné aux ST (0 % : rien ne s'apprend ; 20 % : le double) et du coordinateur des équipes spéciales.
    """
    from FootballEngine import roster
    from FootballEngine import special_teams as ST
    coaches = roster.coach_table()
    for team in {t for t in book._team.values() if t}:
        share = training.st_share(save, team)
        if share <= 0:
            continue
        st_coach = (coaches.get(team) or {}).get("ST")
        teach = _teaching_scale(st_coach.teaching) if st_coach else 1.0
        key = (team, save.get("year"), int(save.get("week", 0)) // ST_UNIT_WEEKS)
        units = _ST_UNITS.get(key)
        if units is None:                                  # charger l'effectif complet coûte cher (0,5 s par équipe) : les alignements sont gardés quelques semaines
            try:
                sheet = roster.load_team(team)
            except KeyError:
                continue
            units = {phase: [p.id for _, p in ST.unit(sheet, phase)] for phase in ST.PHASES}
            if len(_ST_UNITS) > 400:
                _ST_UNITS.clear()
            _ST_UNITS[key] = units
        seen = []
        for phase, ids in units.items():
            for pid in ids:
                if pid in book._team and book._team[pid] == team:
                    seen.append(book.get(pid, ST.mastery_key(phase)))
                    book.learn(pid, ST.mastery_key(phase), ST_WEEK_RATE * book.factor(pid) * teach * share / training.DEFAULT_ST)
        if seen:
            training.AI_ST_KNOWLEDGE[team] = float(sum(seen) / len(seen))


def _learn_snaps(book, snaps):
    complexity = {}
    for pid, per_play in snaps.items():
        if pid not in book.players.index:
            continue
        offense = pid in book._offense
        team = book._team.get(pid)
        if offense and team not in complexity:
            complexity[team] = scheme_complexity(team)
        f = book.factor(pid) / (complexity[team] if offense else 1.0)
        for key, n in per_play.items():
            play, sep, job = key.partition("|skill:")          # "jeu|skill:route:x" : tracé couru sur ce snap
            job = "skill:" + job if sep else ""
            g = book.factor(pid) if play.startswith("sit:") else f            # une situation ne dépend pas de la complexité du playbook
            book.learn(pid, play, 1.0 - (1.0 - SNAP_RATE * g) ** n, skills=[job] if job else None)


def short_weeks(save, week):
    """{équipe: part d'une semaine normale d'entraînement} avant le match suivant : quatre jours avant un jeudi, c'est moins de séances. 1 au plus."""
    from Game import gameweek, season_calendar
    sched = gameweek._sched(save["year"])
    if sched is None or int(week) < 1 or int(week) >= int(sched["Week"].max()):
        return {}
    return {t: max(0.5, min(1.0, d / 7.0)) for t, d in season_calendar.rest_days_for_week(int(save["year"]), int(week) + 1, sched).items() if d < 7}


BACK_TO_BASICS, BASICS = -12.0, 5              # une équipe IA qui prend 12 points par match sur trois matchs simplifie : elle ne travaille plus que cinq choses, mieux apprises


def struggling(year):
    """Équipes dépassées sur leurs trois derniers matchs."""
    return {t for t, v in chemistry._recent_results(year, (), 3).items() if len(v) >= 3 and sum(v) / 3.0 <= BACK_TO_BASICS}


def _train(save, players, book, base, calls, skip_team=None):
    basics = struggling(save.get("year"))
    for team, g in players.groupby("team"):
        if skip_team and team == skip_team:
            continue                                                  # votre équipe : le calendrier jour par jour (apply_day_activities)
        if team == save.get("team") and modes.runs_offense(save):
            plays = user_week_plays(save)
        else:
            top = [p for p, _ in Counter({k: v for k, v in calls.get(team, Counter()).items() if ":" not in k}).most_common(4)]
            plays = list(dict.fromkeys(base.get(team, []) + top + coach_inventions(team)))
            if team in basics:
                plays = list(dict.fromkeys(top + base.get(team, [])))[:BASICS]
        if not plays:
            continue
        coord = _teaching(team)
        teach = coord * training.share(save, team) / training.DEFAULT_SHARE * training.time_factor(save, team) * getattr(book, "short", {}).get(team, 1.0)      # temps donné au playbook (coaches meeting)
        if team in (save.get("ai_building") or ()):
            teach *= chemistry.AI_BUILDING_TEACH_COST                  # team building organisé par le staff : une séance de moins
        dil = min(1.0, 6.0 / len(plays)) ** 0.7 / scheme_complexity(team)
        for pid in g["player_id"]:
            rate = WEEK_RATE * book.factor(pid) * teach * dil
            mult = book.skill_mult(team, pid, coord)
            for play in plays:
                book.learn(pid, play, rate, mult)


def _train_defense(save, dplayers, book, calls, skip_team=None):
    """Semaine : chaque défense travaille sa base (fronts, couvertures, blitzes) et les 4 éléments les plus appelés au dernier match."""
    base, basics = load_base_defense(), struggling(save.get("year"))
    for team, g in dplayers.groupby("team"):
        if skip_team and team == skip_team:
            continue                                                  # votre équipe : le calendrier jour par jour (séances d'attaque en équipe complète, séances de défense)
        top = [k for k, _ in Counter({k: v for k, v in calls.get(team, Counter()).items() if ":" in k}).most_common(4)]
        keys = list(dict.fromkeys(base.get(team, []) + top + (my_fronts(team) + my_pressures(team) + my_coverages(team) + sheet_defense(save) if team == save.get("team") else [])))
        if team in basics and team != save.get("team"):
            keys = list(dict.fromkeys(top + base.get(team, [])))[:BASICS]
        if not keys:
            continue
        coord = _teaching_def(team)
        teach = coord * training.share(save, team) / training.DEFAULT_SHARE * training.time_factor(save, team)
        if team in (save.get("ai_building") or ()):
            teach *= chemistry.AI_BUILDING_TEACH_COST
        dil = min(1.0, 6.0 / len(keys)) ** 0.7
        for pid in g["player_id"]:
            rate = WEEK_RATE * book.factor(pid) * teach * dil
            mult = book.skill_mult(team, pid, coord)
            for key in keys:
                book.learn(pid, key, rate, mult)


def _review_defense(save, dplayers, book, calls, team):
    """
    Votre défense, pendant que le calendrier jour par jour la conduit : la base se travaille pendant les séances (apply_day_activities), et les 4 éléments les plus appelés
    au dernier match (le film du match, comme la défense IA) se travaillent ici, une fois par semaine, au rythme du pas hebdomadaire.
    """
    g = dplayers[dplayers["team"] == team]
    if g.empty:
        return
    base = load_base_defense().get(team, [])
    top = [k for k, _ in Counter({k: v for k, v in calls.get(team, Counter()).items() if ":" in k}).most_common(4) if k not in base]
    if not top:
        return
    coord = _teaching_def(team)
    dil = min(1.0, 6.0 / (len(base) + len(top))) ** 0.7
    for pid in g["player_id"]:
        rate = WEEK_RATE * book.factor(pid) * coord * dil
        mult = book.skill_mult(team, pid, coord)
        for key in top:
            book.learn(pid, key, rate, mult)


def decay_keep(learning):
    """Part de l'écart à la maîtrise par défaut gardée d'une saison à l'autre : DECAY_OFFSEASON pour un learning de 75 ; un joueur qui apprend vite oublie moins
    (même facteur d'apprentissage que le camp), un joueur lent oublie plus."""
    return max(0.2, min(0.95, 1.0 - (1.0 - DECAY_OFFSEASON) / knowledge.learn_factor(float(learning))))


def offseason_decay():
    """Intersaison : la maîtrise non entretenue se rapproche de la maîtrise par défaut, d'autant moins vite que le joueur apprend vite (learning)."""
    df = load()
    if df.empty or not on():
        return
    players = all_players().set_index("player_id")
    df = df[df["player_id"].isin(players.index)].copy()
    exp, learning = players["exp"].astype(float).to_dict(), players["learning"].astype(float).to_dict()
    position = players["position"].to_dict()
    d = pd.Series([knowledge.unworked(exp[p], learning[p], position[p], k, str(p)) for p, k in zip(df["player_id"], df["play"])], index=df.index)
    keep = df["player_id"].map(lambda p: decay_keep(learning[p]))
    df["mastery"] = d + (df["mastery"] - d) * keep
    _write(df)


def player_mastery(player_id):
    """Maîtrise d'un joueur offensif sur chaque jeu (fiche joueur) ; None pour un joueur défensif / sans contrat, ou quand le playbook ne s'apprend pas."""
    if not on():
        return None
    players = all_players()
    pid = str(player_id)
    if pid not in set(players["player_id"]):
        return None
    book = Book(players)
    row = players.set_index("player_id").loc[pid]
    if row["position"] in knowledge.DEFENSE_POSITIONS:                 # défenseur : fronts, couvertures et blitzes
        base = load_base_defense().get(row["team"], [])
        rows = [{"play": k, "label": def_key_label(k), "mastery": round(book.effective(pid, k), 1), "base": k in base} for k in def_keys_all()]
    else:
        base = load_base().get(row["team"], [])
        rows = [{"play": p, "label": play_label(p), "mastery": round(book.effective(pid, p), 1), "base": p in base} for p in OFF_PLAYS]
    if row["position"] in PROT.BLOCKERS:
        known = ((k, round(book.effective(pid, PROT.KEY + k), 1)) for k in PROT.SCHEMES if book.get(pid, PROT.KEY + k) > 0)
        rows += [{"play": PROT.KEY + k, "label": PROT.name_of(PROT.KEY + k), "mastery": m, "base": False} for k, m in known]      # les protections déjà travaillées
    rows += [{"play": s, "label": assignments.label(s), "mastery": round(book.get(pid, s), 1), "base": False, "skill": True} for s in assignments.all_skills(row["position"])]
    return rows
