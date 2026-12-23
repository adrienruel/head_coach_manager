"""Jour de match : peu de jeux sans huddle et à la ligne, temps mort à tout moment, coup de pied avant la 4e tentative, substitutions sur une formation dessinée."""
import glob
import os
import time
import unittest

from FootballEngine import roster, substitutions as SUB, suggest
from FootballEngine.ai import OffCall
from FootballEngine.game import Game
from FootballEngine.playbook import OFF_PERSONNEL
from Game.live_match import LiveMatch

TEAM = "Patriots"
RUN = {"personnel": "11", "kind": "run", "play": "inside_center"}


class LiveCase(unittest.TestCase):
    def setUp(self):
        self.m = LiveMatch({"team": TEAM, "year": 2026, "week": 1, "live_engine": "2d"}, {"home": TEAM, "away": "Jets", "week": 1, "game_id": f"TO{time.time_ns()}"}, real=True)
        self.wait()

    def tearDown(self):
        self.m.decide({"action": "auto_rest"})
        self.m.thread.join(timeout=60)
        for f in glob.glob(f"Games/2026/GameLogs/{self.m.game_id}*"):
            os.remove(f)

    def wait(self):
        with self.m.cond:
            self.m.cond.wait_for(lambda: self.m.pending or self.m.finished, timeout=60)

    def until(self, *kinds, ok=lambda p: True):
        for _ in range(400):
            p = self.m.pending
            if self.m.finished:
                self.fail("match fini avant " + str(kinds))
            if p["kind"] in kinds and ok(p):
                return p
            self.m.decide({"action": "call", "keep": True, "elapsed": 8} if p["kind"] in ("presnap", "set") else {"action": "auto", "elapsed": 8})
        self.fail("jamais arrivé à " + str(kinds))


class TestTimeouts(LiveCase):
    def _recall(self, back):
        left, n = self.m.game.timeouts[TEAM], sum(e.type != "timeout" for e in self.m.game.events)
        self.m.decide({"action": "timeout", "elapsed": 6})
        self.assertEqual(self.m.game.timeouts[TEAM], left - 1)
        self.assertEqual(sum(e.type != "timeout" for e in self.m.game.events), n)      # aucune action jouée
        self.assertIn(self.m.pending["kind"], back)
        self.assertEqual((self.m.pending["clk"]["pc"], self.m.pending["clk"]["run"]), (25, False))

    def test_at_the_line_the_call_is_cancelled(self):
        self.until("offense")
        self.m.decide({"action": "call", "call": RUN, "elapsed": 5})
        self.assertEqual(self.m.pending["kind"], "presnap")
        self._recall(("offense",))

    def test_even_with_the_headset_off(self):
        self.until("offense")
        self.m.decide({"action": "call", "call": RUN, "elapsed": 5})
        self.m.decide({"action": "timeout", "elapsed": self.m.pending["clk"]["pc"] - 2})
        self.assertEqual(self.m.pending["kind"], "offense")

    def test_on_defense_after_the_call(self):
        self.until("defense")
        self.m.decide({"action": "call", "call": {"personnel": "nickel", "coverage": "cover_3"}})
        self.assertEqual((self.m.pending["kind"], self.m.pending["what"]), ("set", "defense"))
        self.assertEqual(sum(x["t"] == "D" for x in self.m.pending["look"]["trace"]["players"]), 11)
        self._recall(("defense", "set"))

    def test_none_left(self):
        self.until("offense")
        self.m.decide({"action": "call", "call": RUN, "elapsed": 5})
        self.m.game.timeouts[TEAM] = 0
        with self.assertRaises(ValueError):
            self.m.decide({"action": "timeout", "elapsed": 6})
        self.assertEqual(self.m.pending["kind"], "presnap")


class TestKickOnAnyDown(LiveCase):
    def test_field_goal_on_first_down(self):
        p = self.until("offense", ok=lambda p: p["down"] == 1)
        self.assertEqual(p["fg"]["distance"], 117 - p["yard_line"])
        self.m.decide({"action": "call", "special": "fg", "elapsed": 5})
        self.assertEqual((self.m.pending["kind"], self.m.pending["what"]), ("set", "fg"))
        self.m.decide({"action": "call", "keep": True, "elapsed": 9})
        ev = next(e for e in reversed(self.m.game.events) if e.type == "field_goal")
        self.assertEqual((ev.situation.offense, ev.situation.down), (TEAM, 1))

    def test_timeout_before_the_kick_gives_the_choice_back(self):
        self.until("offense", ok=lambda p: p["down"] == 1)
        self.m.decide({"action": "call", "special": "punt", "elapsed": 5})
        self.assertEqual((self.m.pending["kind"], self.m.pending["side"]), ("punt_call", "punt"))
        self.m.decide({"action": "call", "choice": "max_protect", "elapsed": 6})
        self.m.decide({"action": "timeout", "elapsed": 7})
        self.assertEqual(self.m.pending["kind"], "offense")

    def test_unknown_special(self):
        self.until("offense")
        with self.assertRaises(ValueError):
            self.m.decide({"action": "call", "special": "drop_kick"})


class TestShortLists(LiveCase):
    def test_no_huddle_and_audibles(self):
        p = self.until("offense")
        self.assertTrue(4 <= len(p["nh_calls"]) <= suggest.NH_CALLS)
        self.assertEqual({c["kind"] for c in p["nh_calls"]}, {"run", "pass"})
        self.assertTrue(all(c["play"] in p["nh_package"] for c in p["nh_calls"]))
        self.m.decide({"action": "call", "call": RUN, "elapsed": 5})
        aud = self.m.pending["audibles"]
        self.assertTrue(3 <= len(aud) <= suggest.AUDIBLES)
        self.assertEqual({c["kind"] for c in aud}, {"run", "pass"})
        self.assertNotIn(RUN["play"], [c["play"] for c in aud])
        self.m.decide({"action": "call", "call": {"kind": aud[-1]["kind"], "play": aud[-1]["play"]}, "elapsed": 9})

    def test_every_team_and_personnel(self):
        for team in ("Chiefs", "Ravens", "Jets"):
            g = Game(roster.load_team(team).fresh(), roster.load_team("Bills").fresh(), seed=3, engine="2d")
            g.offense = team
            for down, dist in ((1, 10), (3, 2), (3, 14)):
                g.down, g.dist = down, dist
                self.assertTrue(suggest.no_huddle(g, g.state(), team), team)
            for pers in OFF_PERSONNEL:
                self.assertTrue(suggest.audibles(g, OffCall(pers, "run", "inside_center", None, None, None), team), pers)


class TestOwnFormation(unittest.TestCase):
    def test_a_drawn_formation_can_have_its_own_players(self):
        from FootballEngine import custom_play as CP, looks as LK, resolve as R
        spots = list(CP.from_formation("trips", "11"))
        i = next(i for i, s in enumerate(spots) if s.group == "WR")
        spots[i] = CP.CF.Spot(spots[i].label, "WR", spots[i].dx, spots[i].dy + (1.5 if spots[i].dy < 0 else -1.5))
        play = CP.CustomPlay("inside_center", "11", "shotgun", tuple(spots), "both")
        key = LK.formation_id("shotgun", play)
        self.assertTrue(key.startswith("my:"))
        team = roster.load_team(TEAM).fresh()
        wr = team.players["WR"][-1]
        team.packages = SUB.clean({"offense": {key: {"WR3": wr.id}}})
        unit = R.build_off_unit(team, OFF_PERSONNEL["11"], "run")
        self.assertEqual(SUB.apply(team, unit, "offense", "11", "shotgun", play), ["WR3"])
        self.assertIs(unit.wrs[2], wr)
        other = R.build_off_unit(team, OFF_PERSONNEL["11"], "run")
        self.assertEqual(SUB.apply(team, other, "offense", "11", "shotgun"), [])


if __name__ == "__main__":
    unittest.main()
