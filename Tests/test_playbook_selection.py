import unittest

import pandas as pd

from FootballEngine import assignments as AS, roster


def _row(pid, grade, age, learning=70):
    return {"player_id": pid, "name": pid, "position": "WR", "grade": grade, "age": age, "exp": 0, "learning": learning}


class PlaybookSelection(unittest.TestCase):
    def build(self, rows, mastery):
        return roster.build_team("T", pd.DataFrame(rows), mastery=mastery, base_plays=["slant", "post"])

    def test_veteran_who_masters_playbook_can_start_over_slightly_better_rookie(self):
        rows = [_row("rookie", 80.0, 21), _row("vet", 78.0, 30)]
        known = lambda v: {k: v for play in ("slant", "post") for k in [play] + AS.skills_for("WR", play)}  # noqa: E731
        mastery = {"vet": known(95.0), "rookie": known(40.0)}
        team = self.build(rows, mastery)
        self.assertEqual([p.id for p in team.players["WR"]], ["vet", "rookie"])
        self.assertEqual(team.players["WR"][1].grade, 80.0)          # la vraie note n'est pas modifiée

    def test_big_talent_gap_still_wins(self):
        rows = [_row("rookie", 90.0, 21), _row("vet", 78.0, 30)]
        mastery = {"vet": {"slant": 99.0, "post": 99.0}, "rookie": {"slant": 40.0, "post": 40.0}}
        self.assertEqual(self.build(rows, mastery).players["WR"][0].id, "rookie")

    def test_defense_ignores_mastery(self):
        rows = [dict(_row("a", 80.0, 21), position="CB"), dict(_row("b", 78.0, 30), position="CB")]
        team = self.build(rows, {"b": {"slant": 99.0}})
        self.assertEqual(team.players["CB"][0].id, "a")


if __name__ == "__main__":
    unittest.main()
