import pandas as pd
from Game import rest_starters as rs


def _league():
    conf = {f"A{i}": "AFC" for i in range(8)} | {f"N{i}": "NFC" for i in range(8)}
    return conf


def _results(rows):
    return pd.DataFrame(rows, columns=["Home", "Away", "Home_Score", "Away_Score"])


def test_bye_clinched_when_nobody_can_catch_up():
    conf = _league()
    # A0 a 10 victoires ; les autres AFC en ont 0 et il reste 2 matchs : personne ne peut l'égaler
    res = _results([("A0", f"N{i % 8}", 30, 10) for i in range(10)])
    sched = pd.DataFrame({"Week": [17, 17, 18, 18], "Home": ["A1", "A2", "A3", "A4"], "Away": ["N0", "N1", "N2", "N3"]})
    st = rs.clinch_status(res, sched, conf, 17)
    assert st["A0"] == "bye"
    assert st["A1"] is None


def test_close_race_is_not_clinched():
    conf = _league()
    res = _results([("A0", "N0", 20, 10)] * 5 + [("A1", "N1", 20, 10)] * 5)
    sched = pd.DataFrame({"Week": [18, 18], "Home": ["A0", "A1"], "Away": ["N0", "N1"]})
    st = rs.clinch_status(res, sched, conf, 18)
    assert st["A0"] != "bye" and st["A1"] != "bye"


def test_no_rest_before_last_weeks_or_without_clinch():
    assert rs.rest_probability("bye", 5) == 0.0
    assert rs.rest_probability(None, 0) == 0.0
    assert rs.rest_probability("bye", 0) > rs.rest_probability("playoff", 0) > 0
    assert rs.rest_probability("playoff", 2) == 0.0


def test_plan_spares_special_teams_and_skipped_teams():
    starters = pd.DataFrame({"player_id": [f"p{i}" for i in range(400)], "team_name": ["A0"] * 200 + ["A1"] * 200,
                             "position": (["QB", "K", "WR", "OL"] * 50) * 2})
    out = rs.plan(2030, 18, 18, {"A0": "bye", "A1": "bye"}, starters, skip_teams=["A1"])
    teams = {starters.set_index("player_id").loc[p, "team_name"] for p in out}
    pos = {starters.set_index("player_id").loc[p, "position"] for p in out}
    assert teams == {"A0"} and "K" not in pos and len(out) > 20
    assert rs.plan(2030, 10, 18, {"A0": "bye"}, starters) == set()


def test_aggressive_coach_rests_less():
    assert rs.rest_probability("bye", 0, 0.9) < rs.rest_probability("bye", 0, 0.5) < rs.rest_probability("bye", 0, 0.1)


def test_rested_share_alert():
    from Tests.test_league_health import Alerts
    base = Alerts().history()
    low, ok = base.assign(rested_share=0.0), base.assign(rested_share=0.06)
    from Game import league_health as lh
    assert any("rested" in a.lower() for a in lh.alerts(low))
    assert not any("rested" in a.lower() for a in lh.alerts(ok))


def _locker(rested):
    import numpy as np
    from Game import chemistry as C
    frame = pd.DataFrame({"player_id": ["p1"], "team_name": ["T"], "starter": [True], "position": ["WR"], "grade": [80.0], "age": [27], "name": ["X"]})
    morale = pd.Series({"p1": 60.0})
    save = {"year": 2030, "team": "T", "promises": {"p1": 5}, "requests": [], "request_cooldown": {}}
    out, _ = C._locker_events(save, 6, frame, morale, {"T": 50.0}, {"T": 0.0}, pd.Series({"p1": 1.0}), {}, rested)
    return float(out["p1"]), save["promises"]


def test_rested_player_keeps_morale_and_promise():
    m, promises = _locker({"p1"})
    assert m == 60.0 and promises == {"p1": 6}


def test_unrested_player_with_unkept_promise_still_loses_morale():
    m, promises = _locker(set())
    assert m < 60.0 and promises == {}


def test_stat_records_are_kept_across_runs(tmp_path):
    from Game import league_health as lh
    lh.RUN_ID = "run_a"
    lh.archive_run(pd.DataFrame({"year": [2026, 2027], "stat_max_rush_yds": [1500.0, 1900.0]}), str(tmp_path))
    lh.RUN_ID = "run_b"
    lh.archive_run(pd.DataFrame({"year": [2026, 2027], "stat_max_rush_yds": [1600.0, 1700.0]}), str(tmp_path))
    rec = pd.read_csv(tmp_path / "stat_records.csv").set_index("stat")
    assert rec.loc["stat_max_rush_yds", "value"] == 1900.0 and rec.loc["stat_max_rush_yds", "run"] == "run_a"
    assert len(list((tmp_path / "history").glob("*.csv"))) == 2


def test_sack_metrics_and_rested_win_pct(tmp_path, monkeypatch):
    import os
    from Game import league_health as lh
    pg = pd.DataFrame({"player_id": [f"p{i}" for i in range(12)], "team": ["A"] * 12, "sacks": [20, 18, 16, 14, 12, 10, 9, 8, 7, 6, 1, 0],
                       "pass_yds": 0, "rec_yds": 0, "rush_yds": 0, "targets": 0, "rec": 0, "rec_td": 0, "rush_td": 0, "pass_td": 0})
    assert lh.player_stat_metrics(pg)["sacks_top10"] == sum([20, 18, 16, 14, 12, 10, 9, 8, 7, 6]) / 10
    monkeypatch.chdir(tmp_path)
    os.makedirs("Games/2030")
    pd.DataFrame({"GameId": [0, 1], "Week": [18, 18], "Home": ["A", "C"], "Away": ["B", "D"]}).to_csv("Games/2030/schedule.csv", index=False)
    pd.DataFrame({"Home": ["A", "C"], "Away": ["B", "D"], "Home_Score": [10, 20], "Away_Score": [20, 10]}).to_csv("Games/2030/season_results.csv", index=False)
    pd.DataFrame({"Week": [18] * 12, "Team": ["A"] * 6 + ["C"] * 6, "player_id": [f"x{i}" for i in range(12)], "Status": "bye"}).to_csv("Games/2030/rested.csv", index=False)
    res = pd.read_csv("Games/2030/season_results.csv")
    assert lh.rested_win_pct(2030, res) == 0.5


def _bld_inputs(avg_morale, chem):
    frame = pd.DataFrame({"player_id": [f"p{i}" for i in range(22)], "team_name": ["A"] * 22, "starter": True})
    morale = pd.Series(avg_morale, index=frame["player_id"])
    old = pd.DataFrame({"chemistry": [chem]}, index=pd.Index(["A"], name="Team"))
    return frame, morale, old


def test_ai_team_building_triggers_on_low_morale_not_on_good_morale(monkeypatch):
    from Game import chemistry as C, modes
    monkeypatch.setattr(modes, "controls_coach", lambda save: False)
    hits = {"low": 0, "good": 0}
    for week in range(1, 200):
        for key, (m, c) in {"low": (35.0, 30.0), "good": (70.0, 70.0)}.items():
            frame, morale, old = _bld_inputs(m, c)
            save = {"year": 2030, "team": "A"}
            hits[key] += 1 if "A" in C.building_scales(save, week, frame, morale, old, {"A": {"chemistry": 1.0}}, False) else 0
    assert hits["good"] == 0 and hits["low"] > 40


def test_ai_team_building_has_a_cooldown_and_costs_training(monkeypatch):
    from Game import chemistry as C, modes
    monkeypatch.setattr(modes, "controls_coach", lambda save: False)
    frame, morale, old = _bld_inputs(30.0, 20.0)
    save = {"year": 2030, "team": "A", "ai_building_last": {"A": 5}}
    assert C.building_scales(save, 6, frame, morale, old, {"A": {"chemistry": 2.0}}, False) == {}        # trop tôt : session il y a 1 semaine
    assert save["ai_building"] == []
    assert C.AI_BUILDING_TEACH_COST < 1.0


def test_users_own_team_building_still_works(monkeypatch):
    from Game import chemistry as C, modes
    monkeypatch.setattr(modes, "controls_coach", lambda save: True)
    frame, morale, old = _bld_inputs(70.0, 70.0)
    assert C.building_scales({"year": 2030, "team": "A"}, 3, frame, morale, old, None, True) == {"A": 1.0}
