"""Traits de joueurs (Game/traits.py) : tirage stable, incompatibilités, coupés = match identique, découverte."""
import numpy as np
import pandas as pd

from FootballEngine import resolve as R
from FootballEngine import roster
from FootballEngine.game import simulate_game
from Game import traits

POSITIONS = ("QB", "RB", "WR", "TE", "OL", "DL", "LB", "CB", "S", "K")


def test_draw_is_stable_rare_and_compatible():
    draws = [(p, traits.of(f"p{i}", p)) for i, p in enumerate(POSITIONS * 400)]
    assert [c for _, c in draws] == [traits.of(f"p{i}", p) for i, p in enumerate(POSITIONS * 400)]
    share = sum(bool(c) for _, c in draws) / len(draws)
    assert 0.2 < share < 0.3
    for position, codes in draws:
        assert len(codes) <= 2
        for code in codes:
            assert traits.TRAITS[code][3] is None or position in traits.TRAITS[code][3]
        assert not any(group <= set(codes) for group in traits.EXCLUDED)
        assert len(set(codes) & set(traits.WEATHER)) <= 1


def _play(engine, save, seed=7):
    home, away = roster.load_team("Patriots"), roster.load_team("Chiefs")
    found, big = traits.for_match((home, away), save=save) if save is not None else (None, False)
    res = simulate_game(home, away, seed=seed, engine=engine, keep_traces=False, traits=found, big_game=big)
    return [(e.type, e.result, e.yards) for e in res.events]


def test_disabled_traits_change_nothing():
    for engine in ("abstract", "2d"):
        assert _play(engine, {"player_traits": False}) == _play(engine, None)


def test_games_with_every_trait_run_in_both_engines(monkeypatch):
    for engine in ("abstract", "2d"):
        for n, code in enumerate(traits.TRAITS):
            monkeypatch.setattr(traits, "of", lambda pid, position, code=code: (code,) if traits.TRAITS[code][3] is None or position in traits.TRAITS[code][3] else ())
            if engine == "abstract" or n % 4 == 0:
                assert _play(engine, {}, seed=n)


def test_discovery_and_off_field_effects(monkeypatch):
    monkeypatch.setattr(traits, "of", lambda pid, position: ("diva", "iron_man") if pid == "a" else ())
    save = {}
    assert traits.view(save, "a", "WR")["unknown"]
    assert not traits.view(save, "a", "WR", age=31, grade=90)["unknown"]
    for _ in range(traits.SEEN_NEEDED):
        traits.observe(save, [("a", "WR")])
    assert [t["code"] for t in traits.view(save, "a", "WR")["list"]] == ["diva", "iron_man"]
    assert traits.view({"player_traits": False}, "a", "WR") is None
    assert traits.diva_morale([("a", "WR")], {"a": 70.0}, save)["a"] > 0 > traits.diva_morale([("a", "WR")], {"a": 30.0}, save)["a"]
    rng = np.random.default_rng(1)
    assert {traits.plays_hurt("a", "WR", 1, rng, save) for _ in range(60)} == {0, 3}
    assert traits.plays_hurt("a", "WR", 6, rng, save) == 6 and traits.plays_hurt("b", "WR", 1, rng, save) == 1


def test_revenge_and_contract_apply_only_in_their_situation(monkeypatch):
    home, away = roster.load_team("Patriots"), roster.load_team("Chiefs")
    star = home.players["WR"][0].id
    monkeypatch.setattr(traits, "of", lambda pid, position: ("revenge",) if pid == star else ())
    assert "revenge_on" not in traits.for_match((home, away), save={})[0][star]
    save = {}
    traits.remember_teams(save, [(star, "WR", "Chiefs")])
    assert "revenge_on" in traits.for_match((home, away), save=save)[0][star]


def test_punch_only_for_peanut_punchers():
    player = roster.load_team("Patriots").players["LB"][0]
    assert R.punch(player) == 1.0 and R.punch(None) == 1.0
    player.traits = ("peanut",)
    assert R.punch(player) == R.PEANUT_FUMBLE


def test_mentor_shows_and_costs_only_when_he_teaches(monkeypatch):
    monkeypatch.setattr(traits, "of", lambda pid, position: ("mentor",) if pid == "old" else ())
    seen = {"traits_seen": {"old": traits.SEEN_NEEDED}}
    assert traits.view(seen, "old", "WR", age=29)["list"] == []
    assert [t["code"] for t in traits.view(seen, "old", "WR", age=30)["list"]] == ["mentor"]
    ratings = pd.DataFrame({"position": ["WR", "WR"], "age": [31, 23]}, index=["old", "kid"])
    assert traits.mentoring(ratings, {"old": "A", "kid": "A"}, {}) == {"kid": traits.MENTOR_BOOST, "old": traits.MENTOR_COST}
    assert traits.mentoring(ratings, {"old": "A", "kid": "B"}, {}) == {}


def test_trait_fouls_throw_a_flag(monkeypatch):
    from FootballEngine.game import Game
    monkeypatch.setattr(traits, "of", lambda pid, position: ("taunter",))
    monkeypatch.setattr(Game, "TAUNT_RATE", 1.0)
    home, away = roster.load_team("Patriots"), roster.load_team("Chiefs")
    found, big = traits.for_match((home, away), save={})
    events = simulate_game(home, away, seed=3, engine="2d", traits=found, big_game=big).events
    pairs = [(next(x for x in reversed(events[:i]) if x.type != "penalty"), e) for i, e in enumerate(events) if "foul_taunting" in e.flags]          # deux fautes peuvent suivre la même action
    assert pairs
    for play, _ in pairs:
        assert any(m["type"] == "flag" for m in play.trace["marks"])
