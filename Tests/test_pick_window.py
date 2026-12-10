"""Fenêtre de picks (3 drafts) et plafond en nombre de picks par équipe."""
import unittest
import pandas as pd
from Draft import trading


def capital(years, teams=("A", "B", "C", "D")):
    rows = [(t, r, y, t, 1000 * r, 10.0) for y in years for t in teams for r in range(1, 8)]
    return pd.DataFrame(rows, columns=["Team", "Round", "Year", "Owner", "Pick", "Value"])


class PickWindow(unittest.TestCase):
    def test_rollover_garde_trois_drafts(self):
        out = trading.rollover_capital(capital([2026, 2027, 2028]), 2026)
        self.assertEqual(sorted(out["Year"].unique()), [2027, 2028, 2029])

    def test_rollover_retire_une_quatrieme_annee_heritee(self):
        out = trading.rollover_capital(capital([2026, 2027, 2028, 2029]), 2026)
        self.assertEqual(sorted(out["Year"].unique()), [2027, 2028, 2029])

    def test_trim_window(self):
        out = trading.trim_window(capital([2026, 2027, 2028, 2029]), 2026)
        self.assertEqual(sorted(out["Year"].unique()), [2026, 2027, 2028])

    def test_plafond_en_nombre(self):
        dc = capital([2026, 2027, 2028])
        mean = len(dc) / 4
        self.assertFalse(trading.overstocked(dc, "A", 0))
        self.assertTrue(trading.overstocked(dc, "A", int(mean * trading.PICK_COUNT_LIMIT)))
        dc.loc[dc.index[:40], "Owner"] = "B"                     # B détient 40 picks de plus que sa part
        self.assertTrue(trading.overstocked(dc, "B", 0))


if __name__ == "__main__":
    unittest.main()
