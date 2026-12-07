import time
import unittest
from unittest import mock

from Game import deadline_day as D, trade_windows


def base_save():
    return {"phase": "season", "week": trade_windows.TRADE_DEADLINE_WEEK - 1, "year": 2030, "team": "A"}


def patched():
    fake = lambda save, rng=None, attempts=70, max_trades=3: [{"from": "B", "to": "C", "player": "P", "position": "WR", "picks": ["x"], "value": 10}]  # noqa: E731
    return mock.patch.multiple(D, write_save=lambda s: None), mock.patch.object(D.trade_api, "ai_trade_round", fake)


class DeadlineDay(unittest.TestCase):
    def setUp(self):
        self.p1, self.p2 = patched()
        self.p1.start()
        self.p2.start()
        self.p3 = mock.patch.object(D, "_make_offer", lambda *a, **k: None)
        self.p3.start()
        self.addCleanup(self.p3.stop)
        self.addCleanup(self.p1.stop)
        self.addCleanup(self.p2.stop)

    def test_prepare_then_not_started_yet(self):
        s = base_save()
        D.prepare(s)
        st = D.state(s)
        self.assertTrue(st["active"] and not st["started"])
        self.assertGreaterEqual(st["planned"], D.TRADES[0])
        self.assertEqual(st["feed"], [])

    def test_trades_fall_over_time_and_window_closes_at_zero(self):
        s = base_save()
        D.prepare(s)
        D.start(s)
        s["deadline_day"]["started"] = time.time() - D.DURATION * 0.5
        mid = len(D.state(s)["feed"])
        s["deadline_day"]["started"] = time.time() - D.DURATION - 1
        end = D.state(s)
        self.assertTrue(end["closed"])
        self.assertEqual(len(end["feed"]), end["planned"])
        self.assertLessEqual(mid, end["planned"])
        with self.assertRaises(ValueError):
            D.assert_open(s)

    def test_finish_flushes_remaining_trades(self):
        s = base_save()
        D.prepare(s)
        D.start(s)
        out = D.finish(s)
        self.assertTrue(out["closed"])
        self.assertEqual(len(out["feed"]), out["planned"])

    def test_start_refused_outside_the_deadline_week(self):
        s = base_save()
        D.prepare(s)
        s["week"] = 3
        with self.assertRaises(ValueError):
            D.start(s)


if __name__ == "__main__":
    unittest.main()


class DeadlineOffers(unittest.TestCase):
    def test_offers_are_scheduled_and_expire(self):
        s = base_save()
        with mock.patch.object(D, "write_save", lambda x: None), mock.patch.object(D.trade_api, "ai_trade_round", lambda *a, **k: []):
            D.prepare(s)
            self.assertGreaterEqual(len(s["deadline_day"]["offers_at"]), D.OFFERS[0])
            D.start(s)
            offer = {"id": "o1", "team": "B", "player_id": "p", "name": "N", "position": "WR", "age": 25, "picks": ["k"], "labels": ["l"], "value": 100, "my_value": 50, "mode": "m"}
            s["deadline_day"]["offers"] = [{**offer, "expires": time.time() + 30}, {**offer, "id": "o2", "expires": time.time() - 1}]
            self.assertEqual([o["id"] for o in D.state(s)["offers"]], ["o1"])
            self.assertEqual(D.decline(s, "o1")["offers"], [])
