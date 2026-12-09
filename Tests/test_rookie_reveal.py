import unittest
from unittest import mock

from Game import prospect_view as PV
from Game import rookie_reveal as R


def _save(phase="preseason", week=0):
    return {"year": 2026, "phase": phase, "week": week, "team": "X",
            "rookie_reveal": {"year": 2026, "players": {"a": {"k": 0.5, "letter": "B", "pot_letter": "A"}, "b": {"k": 3.0, "letter": "A", "pot_letter": "A"}}}}


class RookieReveal(unittest.TestCase):
    def setUp(self):
        self.fa = {"value": False}
        patcher = mock.patch.object(R, "_is_free_agent", lambda pid: self.fa["value"])
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_tier_rises_week_after_week_and_ends_at_five(self):
        tiers = [R.tier(_save(ph, w), "a") for ph, w in [("preseason", 0), ("season", 1), ("season", 2), ("season", 4), ("season", 6)]]
        self.assertEqual(tiers, sorted(tiers))
        self.assertEqual(tiers[-1], 5)
        self.assertLess(tiers[0], 3)

    def test_known_scouting_reveals_faster(self):
        self.assertGreater(R.tier(_save(), "b"), R.tier(_save(), "a"))

    def test_other_players_and_other_years_are_fully_known(self):
        self.assertEqual(R.tier(_save(), "veteran"), 5)
        old = _save()
        old["year"] = 2027
        self.assertEqual(R.tier(old, "a"), 5)

    def test_free_agent_stays_hidden_for_three_years_then_reveals_when_signed(self):
        self.fa["value"] = True
        self.assertEqual(R.tier(_save("season", 6), "a"), R.tier(_save(), "a"))           # rien ne se révèle tant qu'il est agent libre
        later = _save("season", 6)
        later["year"] = 2028
        self.assertLess(R.tier(later, "a"), 3)                                            # toujours masqué 2 ans plus tard
        self.fa["value"] = False
        self.assertEqual(R.tier(later, "a"), 5)                                           # signé par une équipe : un joueur comme les autres

    def test_low_tier_swaps_grade_for_letter(self):
        rows = R.mask_rows(_save(), [{"player_id": "a", "grade": 70.0, "potential": 80.0}])
        self.assertIsNone(rows[0]["grade"])
        self.assertEqual(rows[0]["letter"], "B")

    def test_regular_season_caps_scouting_tier(self):
        self.assertEqual(PV.season_cap({"phase": "season", "week": 3}), 3)
        self.assertEqual(PV.season_cap({"phase": "season", "week": 12}), 4)
        self.assertEqual(PV.season_cap({"phase": "season_done"}), 5)


if __name__ == "__main__":
    unittest.main()
