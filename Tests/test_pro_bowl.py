"""
Pro Bowl (Game/pro_bowl.py) : sélection par conférence, remplaçants, staffs, aucun effet sur la saison.
    python -m unittest Tests.test_pro_bowl -v
"""
import unittest
from unittest import mock

import pandas as pd

from Game import pro_bowl as PB
from Game.core import teams_info
from Game.hall_of_fame import PRO_BOWL_SLOTS

T = teams_info()
AFC, NFC = (T[T["Conference"] == c]["Team"].tolist() for c in PB.CONFERENCES)
FINAL = {AFC[0], NFC[0]}


def save(**kw):
    return {"year": 2026, "team": NFC[3], "phase": "season", "regular_done": True, "mode": "coach", **kw}


def league():
    rows = []
    for i, r in enumerate(T.itertuples()):
        for pos, n in PRO_BOWL_SLOTS.items():
            for k in range(n):
                rows.append({"player_id": f"{r.Team}-{pos}{k}", "name": f"{pos}{k}  {r.Team}", "position": pos, "grade": 90 - k * 3 - (i % 16) * 0.5, "Team": r.Team, "Conference": r.Conference})
    return pd.DataFrame(rows)


class ProBowl(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(PB, "finalists", lambda s: set(FINAL)), mock.patch.object(PB, "_players", league), mock.patch.object(PB, "write_save"),
                  mock.patch.object(PB, "_unavailable", lambda: {f"{NFC[1]}-QB0": "injured"})):
            p.start()
            self.addCleanup(p.stop)

    def test_rosters_by_conference_without_finalists_or_injured(self):
        sel = PB.selection(save())
        for conf, teams in (("AFC", AFC), ("NFC", NFC)):
            players = sel[conf]["players"]
            self.assertEqual(len(players), sum(PRO_BOWL_SLOTS.values()))
            self.assertTrue(all(r["Team"] in teams and r["Team"] not in FINAL for r in players))
        self.assertNotIn(f"{NFC[1]}-QB0", [r["player_id"] for r in sel["NFC"]["players"]])
        why = {r["player_id"]: w for r, w in sel["NFC"]["absent"]}
        self.assertEqual(why[f"{NFC[1]}-QB0"], "injured")
        self.assertEqual(why[f"{NFC[0]}-QB0"], "in the Super Bowl")
        self.assertTrue(any(r["alternate"] for r in sel["NFC"]["players"]))

    def test_you_coach_your_conference_unless_you_play_the_super_bowl(self):
        st = pd.DataFrame({"Team": AFC + NFC, "Wins": [14, 13] + [5] * 14 + [14, 13] + [5] * 14, "Losses": [3, 4] + [12] * 14 + [3, 4] + [12] * 14})
        with mock.patch.object(PB.pd, "read_csv", return_value=st), mock.patch.object(PB, "teams_info", lambda: T):
            self.assertEqual(PB.staffs(save()), {"AFC": AFC[1], "NFC": NFC[3]})
            self.assertEqual(PB.staffs(save(team=NFC[0])), {"AFC": AFC[1], "NFC": NFC[1]})
        self.assertTrue(PB.can_coach(save()))
        self.assertFalse(PB.can_coach(save(team=NFC[0])))
        self.assertFalse(PB.can_coach(save(mode="gm")))
        self.assertFalse(PB.is_open(save(pro_bowl=False)))
        self.assertFalse(PB.is_open(save(team=None)))

    def test_result_is_kept_once(self):
        s = save()
        stats = {f"{NFC[2]}-RB0": {"team": "NFC", "name": "RUNNER  Joe", "position": "RB", "rush_yds": 120, "rush_td": 2}, "x": {"team": "AFC", "name": "A  B", "position": "QB", "pass_yds": 400, "pass_td": 5}}
        row = PB.record(s, {"AFC": 20, "NFC": 27}, stats, coached=True)
        self.assertEqual((row["winner"], row["mvp"]["name"], row["mvp"]["team"], row["side"]), ("NFC", "RUNNER Joe", NFC[2], "NFC"))
        self.assertIs(PB.record(s, {"AFC": 50, "NFC": 0}, stats), row)
        self.assertEqual(len(s["pro_bowls"]), 1)
        self.assertFalse(PB.is_open(s))


if __name__ == "__main__":
    unittest.main()
