"""Checks on the Conference League backtest (scripts/uecl_backtest.py) over the stored history."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import uecl_backtest as bt
import uecl_ratings as u


class Backtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.games = json.loads(bt.HIST.read_text(encoding="utf-8"))["games"]
        cls.scored, cls.picks = bt.replay(cls.games)

    def test_history_has_no_book_names(self):
        text = bt.HIST.read_text(encoding="utf-8").lower()
        for name in ("bet365", "betinasia", "unibet", "1xbet", "pinnacle", "oddsportal"):
            self.assertNotIn(name, text)

    def test_every_pick_follows_the_live_rule(self):
        self.assertTrue(self.picks)
        for p in self.picks:
            self.assertGreaterEqual(p["e"], u.EDGE - 1e-4)
            self.assertLess(p["open"], u.MAX_ODDS)
            self.assertAlmostEqual(p["e"], p["open"] / p["model"] - 1, delta=0.01)

    def test_no_pick_before_both_teams_have_played_four_games(self):
        for p in self.picks:
            for t in (p["h"], p["a"]):
                n = sum(g["s"] == p["season"] and g["d"] < p["d"] and t in (g["h"], g["a"]) for g in self.games)
                self.assertGreaterEqual(n, u.PICK_GAMES, (p["d"], p["h"], p["a"], t))

    def test_settlement_draw_loses(self):
        by = {(g["s"], g["d"], g["h"], g["a"]): g for g in self.games}
        for p in self.picks:
            g = by[p["season"], p["d"], p["h"], p["a"]]
            won = g["r"] == ("H" if p["side"] == "1" else "A")
            self.assertEqual(p["r"], "W" if won else "L")
            self.assertAlmostEqual(p["po"], p["open"] - 1 if won else -1, delta=0.006)

    def test_best_opening_price(self):
        by = {(g["s"], g["d"], g["h"], g["a"]): g for g in self.games}
        for p in self.picks:
            b = by[p["season"], p["d"], p["h"], p["a"]]["b"]
            self.assertEqual(p["open"], round(b[0 if p["side"] == "1" else 2], 2))

    def test_favourite_only(self):
        by = {(g["s"], g["d"], g["h"], g["a"]): g for g in self.games}
        for p in self.picks:
            o = by[p["season"], p["d"], p["h"], p["a"]]["o"]
            k = 0 if p["side"] == "1" else 2
            self.assertGreater(o[k], o[2 - k])

    def test_summary_adds_up(self):
        a = bt.summary("All", self.picks, self.scored)
        self.assertEqual(a["bets"], len(self.picks))
        self.assertEqual(a["games"], sum(1 for s in self.scored if "open" in s))


if __name__ == "__main__":
    unittest.main()
