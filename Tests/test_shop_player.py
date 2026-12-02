"""« Shop player » : proposer un joueur à la ligue, seules les équipes avec de la marge sous le plafond répondent."""
import json
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from Game import trade_api  # noqa: E402


@unittest.skipUnless(os.path.exists("Game/headless_save.json"), "sauvegarde de test absente")
class ShopPlayer(unittest.TestCase):
    def setUp(self):
        with open("Game/headless_save.json", encoding="utf-8") as f:
            self.save = json.load(f)
        self.save.update(team="Patriots", phase="season", week=3)
        ctx = trade_api.TradeContext(self.save)
        movable = [p for p in sorted(ctx.roster("Patriots"), key=lambda p: -p["ask"]) if not p["locked"]]
        self.pid = movable[min(12, len(movable) - 1)]["player_id"]               # un joueur payé normalement (pas la plus grosse star de la ligue)

    def test_offers_come_only_from_teams_with_cap_room(self):
        out = trade_api.shop_player(self.save, self.pid)
        salary = out["player"]["salary"]
        self.assertEqual(out["teams_without_room"] + len([t for t in trade_api.TradeContext(self.save).teams if t != "Patriots"]) - out["teams_without_room"],
                         out["teams_checked"])
        for o in out["offers"]:
            self.assertGreaterEqual(o["cap_room"], salary)
        self.assertEqual(out["teams_checked"], 31)

    def test_nobody_can_pay_when_no_team_has_room(self):
        with mock.patch.object(trade_api, "_can_afford", return_value=False):
            out = trade_api.shop_player(self.save, self.pid)
        self.assertEqual(out["offers"], [])
        self.assertEqual(out["teams_without_room"], 31)

    def test_closed_window_and_foreign_player_refused(self):
        self.assertIn("error", trade_api.shop_player({**self.save, "week": 12}, self.pid))
        with self.assertRaises(ValueError):
            trade_api.shop_player(self.save, "PLY_INCONNU")


if __name__ == "__main__":
    unittest.main()
