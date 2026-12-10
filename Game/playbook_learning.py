"""
Apprentissage du playbook offensif (la maîtrise est lue par le moteur : FootballEngine/knowledge.py).

    Training camp (intersaison, avant la saison) : chaque équipe choisit quelques jeux qui forment sa base offense et les joueurs qui les
        travaillent ; gros gain de maîtrise, plus fort pour un joueur au learning élevé, avec un bon staff (teaching), et quand on se concentre
        sur peu de jeux et peu de joueurs. Les équipes IA choisissent une base selon les préférences de leur coordinateur offensif.
    Chaque semaine : les jeux choisis au coaches meeting (ceux de la play calling sheet, plus ceux des focus offensifs) gagnent un peu ;
        sans feuille, la base offense est entretenue. Équipes IA : base offense + jeux les plus appelés au dernier match.
    En match : chaque snap d'un jeu fait progresser un peu les joueurs qui étaient sur le terrain.
    Intersaison : ce qui n'est pas entretenu s'oublie un peu ; un joueur qui change d'équipe perd une partie de sa maîtrise (nouvelle
        terminologie).

Fichiers : Players/playbook_mastery.csv (player_id, play, mastery, team) ; Teams/base_offense.csv (team, play).
Une maîtrise progresse vers 100 : m += (100 - m) x taux.
"""
import json
import math
import os
from collections import Counter, defaultdict

import pandas as pd

from FootballEngine import adapter, knowledge
from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS
from Game import modes, training
from Game.core import write_save

BASE_PATH = "Teams/base_offense.csv"
OFF_PLAYS = list(RUN_PLAYS) + list(PASS_CONCEPTS)
CAMP_MIN, CAMP_MAX = 4, 12                    # jeux de la base offense
CAMP_RATE = 0.32                              # taux du training camp pour un joueur moyen, staff moyen, 8 jeux
WEEK_RATE = 0.05                              # taux d'une semaine d'entraînement sur un jeu (6 jeux travaillés)
SNAP_RATE = 0.006                             # taux d'un snap en match
DECAY_OFFSEASON = 0.8                         # part de l'écart à la maîtrise par défaut gardée d'une saison à l'autre
DECAY_NEW_TEAM = 0.5                          # part gardée en changeant d'équipe
FOCUS_PLAYS = {                               # focus offensifs du coaches meeting -> jeux travaillés
    "run_inside": ("inside_left", "inside_center", "inside_right", "qb_sneak", "power_left", "power_right", "dive", "trap_left", "trap_right",
                   "iso_left", "iso_right", "qb_power_left", "qb_power_right", "zone_slice_left", "zone_slice_right", "duo_left", "duo_right", "wham_left", "wham_right", "power_1b_left", "power_1b_right"),
    "run_outside": ("outside_left", "outside_right", "counter_left", "counter_right", "toss_left", "toss_right", "read_option_left", "read_option_right",
                    "reverse",
                    "stretch_left", "stretch_right", "lead_stretch_left", "lead_stretch_right", "crack_toss_left", "crack_toss_right", "pin_pull_left", "pin_pull_right", "gt_counter_left", "gt_counter_right", "counter_lead_left", "counter_lead_right", "buck_left", "buck_right", "triple_option_left", "triple_option_right",
                    "jet_sweep_left", "jet_sweep_right", "inside_veer_left", "inside_veer_right", "midline_left", "midline_right", "load_option_left", "load_option_right", "speed_option_left", "speed_option_right", "counter_read_left", "counter_read_right", "power_read_left", "power_read_right", "rpo_bubble_left", "rpo_bubble_right", "rpo_glance_left", "rpo_glance_right", "rpo_pop_left", "rpo_pop_right", "rpo_slant_left", "rpo_slant_right", "rpo_stick_left", "rpo_stick_right", "qb_draw"),
    "pass_short": ("short", "slant", "hitch", "mesh", "screen", "stick", "smash", "spacing", "shallow", "bubble_screen", "swing", "choice", "snag", "double_smash", "tunnel_screen", "slip_screen", "middle_screen", "texas", "hi_lo", "sprint_out", "all_curls", "pa_sprint", "glance", "pop_pass", "rub_pick", "rb_delay", "te_whip"),
    "pass_intermediate": ("intermediate", "curl", "dig", "out", "flood", "drive", "comeback", "levels", "dagger", "angle", "mesh_wheel", "mesh_dig", "fade_stop", "y_option", "sail", "pa_drive"),
    "pass_deep": ("deep", "post", "dino", "twin_post", "sluggo", "verticals", "corner", "y_cross", "double_move", "mills", "wheel", "fade", "deep_out", "switch", "stick_nod", "pa_shot", "bang8", "yankee", "deep_cross", "pa_te_corner"),
    "protection": ("pa_post", "pa_boot", "pa_leak", "flea_flicker", "pa_cross", "pa_dig", "pa_shot", "waggle", "pa_texas", "yankee", "pa_wheel", "pa_drive", "pa_power_cross", "pa_te_corner", "pa_sprint"),
}


def play_label(play):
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
    return {t: list(g["play"]) for t, g in df.groupby("team", sort=False)}


def _write_base(base):
    pd.DataFrame([{"team": t, "play": p} for t, plays in base.items() for p in plays]).to_csv(BASE_PATH, index=False)


def offense_players():
    """Joueurs offensifs sous contrat : player_id, team, position, learning, exp (estimée depuis l'âge)."""
    df = pd.read_csv("Rosters/full_roster.csv", usecols=lambda c: c in ("player_id", "Team", "position", "learning", "age", "name", "grade"))
    df = df[df["position"].isin(knowledge.OFFENSE_POSITIONS)].copy()
    df["player_id"] = df["player_id"].astype(str)
    df["exp"] = (df["age"] - 22).clip(lower=0)
    return df.rename(columns={"Team": "team"})


def _teaching(team):
    """Facteur du staff : 0,75 (mauvais pédagogues) à 1,25 (excellents) ; coordinateur offensif et coachs de poste offensifs."""
    from FootballEngine import roster
    coaches = roster.coach_table().get(team) or {}
    vals = [coaches["OC"].teaching if "OC" in coaches else roster.Coach().teaching] + [c.teaching for k, c in coaches.items() if k in ("QB", "RB", "WR", "TE", "OL")]
    t = sum(vals) / len(vals)
    return max(0.75, min(1.25, 0.75 + 0.5 * (t - 40.0) / 60.0))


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
        df = load()
        self.m = {(p, j): float(v) for p, j, v in zip(df["player_id"], df["play"], df["mastery"])}
        self.team_of = {p: t for p, t in zip(df["player_id"], df["team"])} if len(df) else {}
        self.players = players.set_index("player_id")
        learning = self.players["learning"].astype(float)
        self._default = {p: knowledge.default_mastery(float(e), float(l)) for p, e, l in zip(self.players.index, self.players["exp"], learning)}
        self._factor = {p: knowledge.learn_factor(float(l)) for p, l in zip(self.players.index, learning)}
        self._team = self.players["team"].to_dict()

    def default(self, pid):
        return self._default[pid]

    def get(self, pid, play):
        return self.m.get((pid, play), self.default(pid))

    def learn(self, pid, play, rate):
        m = self.get(pid, play)
        self.m[(pid, play)] = min(100.0, m + (100.0 - m) * max(0.0, min(0.6, rate)))

    def factor(self, pid):
        return self._factor[pid]

    def save(self):
        rows = [{"player_id": p, "play": j, "mastery": v, "team": self._team[p] if p in self._team else self.team_of.get(p)}
                for (p, j), v in self.m.items()]
        _write(pd.DataFrame(rows, columns=["player_id", "play", "mastery", "team"]))


def _change_of_team(book):
    """Un joueur qui a changé d'équipe garde une partie de sa maîtrise (même concepts, autre terminologie)."""
    moved = {p for p, t in book.team_of.items() if p in book._team and book._team[p] != t}
    for (p, j), v in list(book.m.items()):
        if p in moved:
            d = book.default(p)
            book.m[(p, j)] = d + (v - d) * DECAY_NEW_TEAM
    return moved


# ----------------------------------------------------------------------------- training camp
def ai_base_offense(team, n=10):
    """
    Base offense d'une équipe IA selon son coordinateur : part de courses (run_pass), profondeur des passes (pass_depth), schéma (jeux listés et
    jeux signature) et goûts (tempo, agressivité, trick plays : schemes.philosophy_weight). Les trick plays n'entrent jamais dans la base d'un coach qui
    n'aime pas ça ; un playbook ne retient pas non plus de jeux de spécialité qu'il ne liste pas.
    """
    from FootballEngine import roster
    from FootballEngine import schemes as SCH
    oc = (roster.coach_table().get(team) or {}).get("OC") or (roster.Coach() if team in roster.coach_table() else None)
    run_pass = oc.run_pass if oc else 50.0
    depth_pref = (oc.pass_depth if oc else 50.0) / 100.0
    scheme = SCH.offense_scheme(oc.scheme) if oc else {}

    def taste(kind, pid):
        w = SCH.play_weight(scheme, kind, pid) * (SCH.philosophy_weight(oc, pid) if oc else 1.0)
        return w * (0.35 if getattr(RUN_PLAYS.get(pid) or PASS_CONCEPTS.get(pid), "trick", False) else 1.0) * (1.4 if pid in scheme.get("signature", ()) else 1.0)

    n_runs = max(3, min(5, round(n * (1.0 - run_pass / 100.0) * 0.7 + 1)))
    classic = ["inside_center", "outside_right", "inside_left", "outside_left", "inside_right", "draw", "counter_left", "counter_right"]
    run_pool = [p for p in RUN_PLAYS if p not in ("qb_sneak", "inside_center") and taste("runs", p) >= 0.7]       # le sneak est un jeu de situation
    runs = ["inside_center"] + sorted(run_pool, key=lambda p: (-round(taste("runs", p), 2), classic.index(p) if p in classic else 99, p))[:n_runs - 1]
    depth_val = {"short": 0.0, "intermediate": 0.5, "deep": 1.0}
    passes = sorted((c for c in PASS_CONCEPTS.values() if c.id != "screen" and taste("concepts", c.id) >= 0.7),
                    key=lambda c: (round(abs(depth_val[c.depth] - depth_pref) - 0.3 * math.log(taste("concepts", c.id)), 2), c.id))
    return runs + [c.id for c in passes[:n - n_runs]]


def camp_view(save):
    """Training camp de votre équipe (intersaison, avant le début de la saison)."""
    team = save.get("team")
    st = save.get("training_camp") or {}
    if st.get("year") != save.get("year"):
        st = {}
    players = offense_players()
    mine = players[players["team"] == team]
    book = Book(players)
    base = load_base().get(team) or ai_base_offense(team)
    plays = st.get("plays") or base
    roster_view = mine.sort_values(["position", "grade"], ascending=[True, False])
    return {"available": save.get("phase") == "preseason", "done": bool(st.get("done")), "min": CAMP_MIN, "max": CAMP_MAX,
            "selected": plays, "players_selected": st.get("players") or list(mine["player_id"]), "result": st.get("result"),
            "plays": [{"id": p, "label": play_label(p), "kind": "run" if p in RUN_PLAYS else "pass",
                       "mastery": round(sum(book.get(pid, p) for pid in mine["player_id"]) / max(1, len(mine)), 1)} for p in OFF_PLAYS],
            "players": [{"player_id": r.player_id, "name": r.name, "position": r.position, "learning": int(r.learning),
                         "mastery": round(sum(book.get(r.player_id, p) for p in plays) / len(plays), 1)} for r in roster_view.itertuples()]}


def _camp_gain(book, pids, plays, teach, complexity=1.0):
    dil_plays = min(1.0, 8.0 / max(1, len(plays))) ** 0.7
    dil_players = min(1.25, (22.0 / max(10, len(pids))) ** 0.3)
    for pid in pids:
        rate = CAMP_RATE * book.factor(pid) * teach * dil_plays * dil_players / complexity
        for play in plays:
            book.learn(pid, play, rate)


def run_camp(save, plays=None, player_ids=None):
    """Lance le training camp de votre équipe (choix des jeux de la base offense et des joueurs qui les apprennent)."""
    if save.get("phase") != "preseason":
        raise ValueError("Training camp takes place in the offseason, before the season starts.")
    st = save.get("training_camp") or {}
    if st.get("year") == save["year"] and st.get("done"):
        raise ValueError("This season's training camp is already done.")
    team = save["team"]
    plays = list(dict.fromkeys(plays or ai_base_offense(team)))
    if not CAMP_MIN <= len(plays) <= CAMP_MAX:
        raise ValueError(f"Choose between {CAMP_MIN} et {CAMP_MAX} plays for the base offense.")
    unknown = [p for p in plays if p not in RUN_PLAYS and p not in PASS_CONCEPTS]
    if unknown:
        raise ValueError(f"Unknown play: {unknown[0]}")
    players = offense_players()
    mine = set(players.loc[players["team"] == team, "player_id"])
    pids = [str(p) for p in (player_ids or mine) if str(p) in mine]
    if not pids:
        raise ValueError("Select at least one player.")
    book = Book(players)
    _change_of_team(book)
    before = {p: sum(book.get(pid, p) for pid in pids) / len(pids) for p in plays}
    _camp_gain(book, pids, plays, _teaching(team), scheme_complexity(team))
    after = {p: sum(book.get(pid, p) for pid in pids) / len(pids) for p in plays}
    book.save()
    base = load_base()
    base[team] = plays
    _write_base(base)
    result = [{"play": p, "label": play_label(p), "before": round(before[p], 1), "after": round(after[p], 1)} for p in plays]
    save["training_camp"] = {"year": save["year"], "plays": plays, "players": pids, "done": True, "result": result}
    write_save(save)
    return camp_view(save)


def ai_camps(save):
    """Début de saison : les équipes IA font leur camp (et la vôtre aussi si vous ne l'avez pas fait, avec la base conseillée)."""
    players = offense_players()
    book = Book(players)
    _change_of_team(book)
    base = load_base()
    st = save.get("training_camp") or {}
    user_done = st.get("year") == save.get("year") and st.get("done")
    for team, g in players.groupby("team"):
        if team == save.get("team") and user_done:
            continue
        plays = ai_base_offense(team)
        base[team] = plays
        _camp_gain(book, list(g["player_id"]), plays, _teaching(team))
    book.save()
    _write_base(base)
    if save.get("team") and not user_done:
        save["training_camp"] = {"year": save["year"], "plays": base.get(save["team"], []), "done": True, "auto": True}


# ----------------------------------------------------------------------------- semaine et matchs
def user_week_plays(save):
    """Jeux travaillés cette semaine par votre équipe : play calling sheet + focus offensifs du meeting (à défaut : la base offense)."""
    team = save.get("team")
    sheet = adapter.load_call_sheet(save["year"], team) if team else {}
    plays = [e.get("play") for entries in (sheet or {}).values() for e in entries if e.get("play")]
    for f in (save.get("gameplan") or {}).get("offense", []):
        plays += list(FOCUS_PLAYS.get(f, ()))
    plays = [p for p in dict.fromkeys(plays) if p in RUN_PLAYS or p in PASS_CONCEPTS]
    return plays or load_base().get(team, [])


def _called(year, game_ids):
    """Jeux appelés par chaque équipe dans les matchs de la semaine, et snaps de chaque joueur offensif par jeu."""
    calls, snaps = defaultdict(Counter), defaultdict(Counter)
    for gid in game_ids:
        path = f"Games/{year}/GameLogs/{gid}_events.json"
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            events = json.load(f)
        for e in events:
            if e.get("type") not in ("run", "pass", "sack"):
                continue
            play = (e.get("offense_call") or {}).get("play")
            if not play:
                continue
            calls[e["situation"]["offense"]][play] += 1
            for pid in (e.get("on_field") or {}).get("offense", []):
                snaps[str(pid)][play] += 1
    return calls, snaps


def week_update(save, week, game_ids=()):
    """Après une semaine : entraînement (jeux du meeting / base offense) puis apprentissage par les snaps du match."""
    players = offense_players()
    if players.empty:
        return
    book = Book(players)
    base = load_base()
    calls, snaps = _called(save["year"], game_ids)
    _train(save, players, book, base, calls)
    _learn_snaps(book, snaps)
    book.save()


def snap_update(save, game_ids=()):
    """Match de présaison : seuls les actions jouées font apprendre le playbook (pas d'entraînement de la semaine)."""
    players = offense_players()
    if players.empty:
        return
    book = Book(players)
    _calls, snaps = _called(save["year"], game_ids)
    _learn_snaps(book, snaps)
    book.save()


def _learn_snaps(book, snaps):
    for pid, per_play in snaps.items():
        if pid not in book.players.index:
            continue
        f = book.factor(pid) / scheme_complexity(book._team.get(pid))
        for play, n in per_play.items():
            book.learn(pid, play, 1.0 - (1.0 - SNAP_RATE * f) ** n)


def _train(save, players, book, base, calls):
    for team, g in players.groupby("team"):
        if team == save.get("team") and modes.runs_offense(save):
            plays = user_week_plays(save)
        else:
            top = [p for p, _ in calls.get(team, Counter()).most_common(4)]
            plays = list(dict.fromkeys(base.get(team, []) + top))
        if not plays:
            continue
        teach = _teaching(team) * training.share(save, team) / training.DEFAULT_SHARE * training.time_factor(save, team)      # temps donné au playbook (coaches meeting)
        dil = min(1.0, 6.0 / len(plays)) ** 0.7 / scheme_complexity(team)
        for pid in g["player_id"]:
            rate = WEEK_RATE * book.factor(pid) * teach * dil
            for play in plays:
                book.learn(pid, play, rate)


def offseason_decay():
    """Intersaison : la maîtrise non entretenue se rapproche de la maîtrise par défaut."""
    df = load()
    if df.empty:
        return
    players = offense_players().set_index("player_id")
    keep = df["player_id"].isin(players.index)
    df = df[keep].copy()
    d = df["player_id"].map(lambda p: knowledge.default_mastery(float(players.loc[p, "exp"]), float(players.loc[p, "learning"])))
    df["mastery"] = d + (df["mastery"] - d) * DECAY_OFFSEASON
    _write(df)


def player_mastery(player_id):
    """Maîtrise d'un joueur offensif sur chaque jeu (fiche joueur) ; None pour un joueur défensif / sans contrat."""
    players = offense_players()
    if str(player_id) not in set(players["player_id"]):
        return None
    book = Book(players)
    pid = str(player_id)
    base = load_base().get(players.set_index("player_id").loc[pid, "team"], [])
    return [{"play": p, "label": play_label(p), "mastery": round(book.get(pid, p), 1), "base": p in base} for p in OFF_PLAYS]
