"""
Petites scènes du match 3D (Game/show.scenes) : rivaux, retour de blessure, quelqu'un en tribune ; jamais un joueur absent du match.
    python -m unittest Tests.test_show_scenes -v
"""
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from Game import show


def player(i, pos="QB"):
    return NS(id=i, name=f"LAST{i}  First", position=pos)


def live(pre=0, gid="12"):
    team = lambda n, ids: NS(name=n, players={"QB": [player(i) for i in ids]})      # noqa: E731
    return NS(game=NS(home=team("Bears", ["h1", "h2"]), away=team("Lions", ["a1", "a2"])), preseason=pre, game_id=gid, user="Bears")


def story(**kw):
    return {"kind": "", "other_id": "", "witness": "", "chapters": [], "end": "", **kw}


TEAMS = {"Bears": {"watch": ["h2"]}, "Lions": {"watch": ["a1"]}}


class Scenes(unittest.TestCase):
    def run_it(self, S, week=5, **kw):
        with mock.patch("Game.stories.load", return_value=S), mock.patch("Game.stories.enabled", return_value=True), mock.patch.object(show, "FAMILY_EVERY", 1):
            return show.scenes({"year": 2026, "week": week, "team": "Bears"}, live(**kw), TEAMS, {})

    def test_rivals_meet_or_the_players_to_watch(self):
        out = self.run_it({"h1": story(kind="rival", other_id="a2")})
        self.assertEqual([c["id"] for c in out["duo"]["cast"]], ["a2", "h1"])
        self.assertTrue(out["duo"]["text"])
        out = self.run_it({"h1": story(kind="rival", other_id="elsewhere")})
        self.assertEqual([c["id"] for c in out["duo"]["cast"]], ["a1", "h2"])
        self.assertEqual(out["duo"]["text"], "")

    def test_back_from_injury_only_the_week_he_returns(self):
        S = {"a1": story(chapters=[{"stage": "back", "year": 2026, "week": 5, "fact": "Knee injury, 7 weeks."}])}
        self.assertEqual(self.run_it(S)["back"]["id"], "a1")
        self.assertNotIn("back", self.run_it(S, week=9))
        self.assertNotIn("back", self.run_it(S, pre=1))

    def test_someone_in_the_stands_your_player_first(self):
        S = {"a1": story(witness="his mother"), "h2": story(witness="his sister, who runs the bakery"), "gone": story(witness="his father")}
        self.assertEqual((self.run_it(S)["family"]["id"], self.run_it(S)["family"]["who"]), ("h2", "his sister"))
        S["h2"]["end"] = "great"
        self.assertEqual(self.run_it(S)["family"]["id"], "a1")


if __name__ == "__main__":
    unittest.main()
