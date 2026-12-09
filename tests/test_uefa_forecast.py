"""The public line-chance file written by uefa_forecast.py --public (card lines on the Appointments page, 9 Dec 2026)."""
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import uefa_forecast as f  # noqa: E402

NOW = dt.datetime(2026, 12, 9, tzinfo=dt.timezone.utc)


class PublicFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = f.predict_upcoming(NOW)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "card_model_upcoming.json"
            f.write_public(cls.rows, out)
            cls.data = json.loads(out.read_text(encoding="utf-8"))

    def test_public_file_shape(self):
        self.assertTrue(self.data)
        for mid, r in self.data.items():
            self.assertEqual(set(r), {"mu", "home_mu", "away_mu", "q", "p_over", "ref", "model", "calc"})
            self.assertAlmostEqual(r["home_mu"] + r["away_mu"], r["mu"], places=2)
            self.assertTrue(0 < r["q"] < 0.2)
            self.assertEqual(set(r["p_over"]), {"3.5", "4.5", "5.5"})
            self.assertIsInstance(r["ref"], bool)
            self.assertEqual(r["model"], f.MODEL)
            p = r["p_over"]
            self.assertTrue(1 > p["3.5"] > p["4.5"] > p["5.5"] > 0, mid)

    def test_calculation_adds_up(self):
        """The steps shown on a game's page lead to the published figures."""
        for mid, r in self.data.items():
            c = r["calc"]
            used = [p for p in c["parts"].values() if p["w"]]
            if used:
                self.assertAlmostEqual(sum(p["w"] for p in used), 1, places=3)
                self.assertAlmostEqual(sum(p["w"] * p["v"] for p in used), c["base"], places=2, msg=mid)
            self.assertAlmostEqual(c["base"] * c["stakes"], r["mu"], places=2, msg=mid)
            for k in ("team", "country"):
                a, b = c[k]
                if a and b:
                    self.assertAlmostEqual((sum(a[:2]) + sum(b[:2])) / 2, c["parts"][k]["v"], places=3, msg=mid)
            if c["sides"]:
                h, a = (x * y for x, y in zip(c["sides"], c["venue"]))
                self.assertAlmostEqual(r["mu"] * h / (h + a), r["home_mu"], places=2, msg=mid)
            self.assertAlmostEqual(c["home"], r["home_mu"], places=2)
            self.assertAlmostEqual(c["away"], r["away_mu"], places=2)

    def test_only_future_fixtures(self):
        for r in self.rows:
            self.assertGreater(r["kickoff_utc"], NOW.strftime("%Y-%m-%dT%H:%MZ"))


if __name__ == "__main__":
    unittest.main()
