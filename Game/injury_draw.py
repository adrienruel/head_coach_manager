"""
Diagnostic d'une blessure de match, posé au moment où elle arrive : zone touchée et durée d'absence. La 3D le montre tout de suite et la semaine
(Game/player_status.week_update) reprend exactement le même. Mêmes règles et mêmes chances qu'avant (player_status, body, staff médical), seul le
moment du tirage change. Stable : même match et même joueur, même diagnostic.
"""
import hashlib
import json

import numpy as np
import pandas as pd

from Game import body
from Game import player_status as PS

SEASON = 3                      # niveaux : 0 sonné (reprend dès la semaine suivante), 1 légère, 2 sérieuse, 3 saison terminée


def level(weeks: int) -> int:
    return 0 if weeks <= 0 else 1 if weeks <= 3 else 2 if weeks < PS.SEASON_ENDING_WEEKS else SEASON


class InjuryDraw:
    """draw(équipe, joueur du moteur) -> {part, weeks, complication, hit, level}."""

    def __init__(self, year, game_id, save=None):
        self.key, self.save = f"{year}|{game_id}", save
        self._damage = self._staff = None

    def _load(self):
        self._damage, self._staff = {}, {}
        if self.save is None:                    # match simulé : la sauvegarde dit quelle équipe est la vôtre et son plan de la semaine
            try:
                from Game.core import SAVE_PATH
                with open(SAVE_PATH, encoding="utf-8") as f:
                    self.save = json.load(f)
            except (OSError, ValueError):
                self.save = {}
        try:
            status = pd.read_csv("Players/player_status.csv", dtype={"player_id": str})
            for row in status.to_dict("records"):
                self._damage[row["player_id"]] = {p: float(row[c]) for p, c in body.COLUMNS.items() if c in row and row[c] == row[c]}
        except (OSError, KeyError, ValueError):
            pass
        try:
            from Game import coach_hiring, coaching
            merged, team_staffs = coach_hiring.load_all(int(self.key.split("|")[0]))
            self._staff = coaching.staff_profiles(team_staffs, merged)
            team = self.save.get("team")
            if team and self.save.get("week_plan"):
                self._staff = {**self._staff, team: coaching.with_week_plan(self._staff.get(team), self.save["week_plan"])}
        except Exception:  # noqa: BLE001 - sans staff, blessures par défaut (comme la présaison)
            pass

    def __call__(self, team, player) -> dict:
        from Game import coaching
        if self._damage is None:
            self._load()
        rng = np.random.default_rng(int.from_bytes(hashlib.sha1(f"{self.key}|{player.id}".encode()).digest()[:8], "big"))
        profile = self._staff.get(team) or {}
        weeks = PS.injury_severity(rng)
        damage = {p: 0.0 for p in body.PARTS}
        damage.update(self._damage.get(player.id, {}))
        before = dict(damage)
        part, weeks, complication = body.injure(player.id, player.position, player.a.get("durability", 75.0), weeks, damage, rng)
        hit = damage[part] - before[part]
        if profile and weeks < PS.SEASON_ENDING_WEEKS:
            weeks = coaching.injury_duration(profile, weeks)
        if rng.random() >= min(1.0, profile.get("injury_risk", 1.0)):          # le staff médical évite le pire : il n'est que sonné
            weeks, hit, complication = 0, 0.0, False
        return {"part": part, "weeks": int(weeks), "complication": complication, "hit": round(float(hit), 2), "level": level(weeks)}
