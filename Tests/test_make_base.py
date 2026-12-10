"""Reconstruction du preset de base depuis un export : sans records, sans état de partie, anciens presets archivés. Dossier temporaire."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import make_base, presets  # noqa: E402


def write(path, text="a,b\n1,2\n"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class InTemp(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        for folder in make_base.DATA_FOLDERS:
            write(f"export/{folder}/data.csv")
        for rel in make_base.STATE_AND_RECORDS:
            write(f"export/{rel}")
        for year in (2041, 2042):
            write(f"export/Games/{year}/season_standings.csv")
            write(f"export/Games/{year}/season_results.csv")
            write(f"export/Games/{year}/player_stats.csv")
            write(f"export/Games/{year}/awards.json", "{}")
            write(f"export/Games/{year}/GameLogs/1_events.json", "[]")
        with open("export/export.json", "w", encoding="utf-8") as f:
            json.dump({"last_season": 2042, "seasons": 15}, f)
        for name in ("base", "ready", "scenario_rebuild", "autosave"):                  # anciens presets
            write(f"Game/presets/{name}/meta.json", json.dumps({"name": name, "label": name, "kind": "template" if name != "autosave" else "save"}))

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()


class BuildBase(InTemp):
    def test_base_has_no_state_or_records_and_old_presets_are_archived(self):
        meta = make_base.build_base("export")
        self.assertEqual((meta["name"], meta["kind"], meta["year"], meta["phase"]), ("base", "template", 2043, "setup"))
        data = os.path.join("Game", "presets", "base", "data")
        stored = {f"{folder}/{f}" for folder in os.listdir(data) for f in os.listdir(os.path.join(data, folder))}
        for rel in make_base.STATE_AND_RECORDS:
            self.assertNotIn(rel + ".gz", stored, rel)
        self.assertIn("Players/data.csv.gz", stored)
        games = os.path.join("Game", "presets", "base", "games")
        self.assertEqual(sorted(os.listdir(games)), ["2041", "2042"])
        for year in ("2041", "2042"):
            files = os.listdir(os.path.join(games, year))
            self.assertIn("season_standings.csv", files)
            for banned in ("player_stats.csv", "awards.json", "GameLogs"):
                self.assertNotIn(banned, files)
        # anciens presets de départ rangés, sauvegarde de partie laissée en place
        archived = os.listdir(os.path.join("Game", "presets_old"))
        self.assertEqual(len(archived), 1)
        self.assertEqual(sorted(os.listdir(os.path.join("Game", "presets_old", archived[0]))), ["base", "ready", "scenario_rebuild"])
        self.assertTrue(os.path.exists("Game/presets/autosave/meta.json"))
        self.assertFalse(os.path.exists("Game/presets/ready"))

    def test_restoring_the_new_base_gives_a_clean_history(self):
        make_base.build_base("export")
        write("Games/2031/season_standings.csv")                      # saison d'une autre ligue : ne doit pas survivre à un nouveau départ
        write("Players/retired_players.csv")                           # records d'une partie précédente
        presets.restore("base")
        self.assertEqual(sorted(d for d in os.listdir("Games") if d.isdigit()), ["2041", "2042"])
        self.assertFalse(os.path.exists("Players/retired_players.csv"))
        self.assertTrue(os.path.exists("Players/data.csv"))


class ShiftYears(InTemp):
    def test_seasons_are_renamed_and_money_follows_the_inflation(self):
        import pandas as pd
        from Game import economy
        write("export/Rosters/contracts.csv", "Team,Player,Offer\n0,P1,10000000\n0,DEAD_P2,2000000\n")
        write("export/Rosters/draft_capital.csv", "Year,Round,Owner,Value\n2043,1,A,100\n2044,2,A,50\n")
        write("export/Coaches/team_coaches.csv", "Team,Coach,Position,contract,salary\nA,C1,HC,3,5000000\n")
        meta = make_base.build_base("export", start_year=2026)
        self.assertEqual(meta["year"], 2026)
        self.assertTrue(meta["label"].startswith("Starting league (after the season 2025"))
        self.assertEqual(sorted(os.listdir("Game/presets/base/games")), ["2024", "2025"])
        presets.restore("base")
        factor = economy.inflation(2026) / economy.inflation(2043)
        ct = pd.read_csv("Rosters/contracts.csv")
        self.assertEqual(ct["Offer"].iloc[0], round(10_000_000 * factor, -3))
        self.assertEqual(list(ct["Player"]), ["P1", "DEAD_P2"])
        self.assertEqual(list(pd.read_csv("Rosters/draft_capital.csv")["Year"]), [2026, 2027])
        self.assertEqual(pd.read_csv("Coaches/team_coaches.csv")["salary"].iloc[0], round(5_000_000 * factor, -3))
        self.assertEqual(sorted(d for d in os.listdir("Games") if d.isdigit()), ["2024", "2025"])


class PickHoldings(InTemp):
    def test_traded_picks_stay_with_owner_but_excess_over_cap_goes_back(self):
        import pandas as pd
        from Game import make_base
        teams = [f"T{i}" for i in range(8)]
        rows = [(t, r, 2026, t, 1000 * r, 10.0 - r) for t in teams for r in range(1, 8)]
        df = pd.DataFrame(rows, columns=["Team", "Round", "Year", "Owner", "Pick", "Value"])
        df.loc[(df["Team"] == "T1") & (df["Round"] <= 3), "Owner"] = "T0"             # un échange normal : reste en place
        df.loc[(df["Team"].isin(["T2", "T3", "T4", "T5", "T6"])), "Owner"] = "T0"      # T0 devient absurdement riche
        os.makedirs("Rosters", exist_ok=True)
        df.to_csv("Rosters/draft_capital.csv", index=False)
        moved = make_base.cap_pick_holdings(".")
        out = pd.read_csv("Rosters/draft_capital.csv")
        cap = int(1.6 * len(out) / 8)
        self.assertGreater(moved, 0)
        self.assertLessEqual(int((out["Owner"] == "T0").sum()), cap)
        self.assertEqual(len(out), len(df))
        returned = out[(out["Owner"] != df["Owner"])]
        self.assertTrue((returned["Owner"] == returned["Team"]).all())                  # rendus à l'équipe d'origine
        kept = out[(out["Owner"] == "T0") & (out["Team"] != "T0")]
        if len(kept):
            self.assertGreaterEqual(kept["Value"].min(), returned["Value"].min())      # les moins bons picks repartent d'abord


class SaveKeepsOlderSeasons(InTemp):
    def test_loading_a_save_does_not_wipe_older_seasons(self):
        presets.snapshot("p1", "x", {"phase": "season", "year": 2043, "team": "A"}, kind="save")
        write("Games/2030/season_standings.csv")
        presets.restore("p1")
        self.assertTrue(os.path.exists("Games/2030/season_standings.csv"))


if __name__ == "__main__":
    unittest.main()
