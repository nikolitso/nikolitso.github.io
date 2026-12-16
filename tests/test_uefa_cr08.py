"""CR-08 scoring helpers (16 Dec 2026): the price record keeps the first read and the latest read before kick-off."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from uefa_cr08 import add_prices, bets, p_over, stats  # noqa: E402

KO = dt.datetime(2026, 12, 10, 20, tzinfo=dt.timezone.utc)


class PriceRecord(unittest.TestCase):
    def test_open_and_close(self):
        rec = {}
        add_prices(rec, {"g": {"read": "2026-12-09T10:00Z", "lines": {"4.5": [2.0, 1.8]}}}, {"g": KO})
        add_prices(rec, {"g": {"read": "2026-12-10T19:00Z", "lines": {"4.5": [1.9, 1.9]}}}, {"g": KO})
        add_prices(rec, {"g": {"read": "2026-12-10T21:00Z", "lines": {"4.5": [1.5, 2.5]}}}, {"g": KO})   # in play: ignored
        self.assertEqual(rec["g"]["open"], ["2026-12-09T10:00Z", {"4.5": [2.0, 1.8]}])
        self.assertEqual(rec["g"]["close"], ["2026-12-10T19:00Z", {"4.5": [1.9, 1.9]}])

    def test_older_read_becomes_opening(self):
        rec = {}
        add_prices(rec, {"g": {"read": "2026-12-09T12:00Z", "lines": {"4.5": [2.0, 1.8]}}}, {})
        add_prices(rec, {"g": {"read": "2026-12-09T09:00Z", "lines": {"4.5": [2.1, 1.7]}}}, {})
        self.assertEqual(rec["g"]["open"][0], "2026-12-09T09:00Z")
        self.assertEqual(rec["g"]["close"][0], "2026-12-09T12:00Z")

    def test_settlement_kept(self):
        rec = {}
        add_prices(rec, {"g": {"read": "2026-12-09T10:00Z", "lines": {"4.5": [2.0, 1.8]}, "settlement": "unverified"}}, {})
        add_prices(rec, {"g": {"read": "2026-12-09T11:00Z", "lines": {"4.5": [2.0, 1.8]}, "settlement": "differs"}}, {})
        self.assertEqual(rec["g"]["settlement"], "differs")


class Scores(unittest.TestCase):
    def test_stats_and_bets(self):
        s = stats([1.0, -1.0, 2.0])
        self.assertAlmostEqual(s["bias"], 0.667, places=3)
        self.assertAlmostEqual(s["rmse"], 1.414, places=3)
        self.assertEqual(stats([]), {"n": 0})
        b = bets([(2.0, True), (2.0, False)])
        self.assertEqual((b["n"], b["won"], b["roi"]), (2, 1, 0.0))


    def test_archived_chance_used(self):
        row = {"mu": 4.0, "q": 0.05, "p_over": {"4.5": 0.4}}
        self.assertEqual(p_over(row, "4.5"), 0.4)
        self.assertTrue(0 < p_over(row, "6.5") < 0.4)


if __name__ == "__main__":
    unittest.main()
