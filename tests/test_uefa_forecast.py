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

    def test_kept_two_hours_after_kickoff(self):
        """A started game's row stays exactly as written before kick-off, for two hours; any other old row goes."""
        ms = [{"id": i, "date": "2026-12-09", "time": t} for i, t in (("a", "17:45:00Z"), ("b", "20:00:00Z"), ("c", "15:30:00Z"))]
        at = lambda h, m: f.started(dt.datetime(2026, 12, 9, h, m, tzinfo=dt.timezone.utc), ms)
        self.assertEqual((at(17, 44), at(17, 45), at(19, 44), at(19, 45)), (set(), {"a"}, {"a"}, set()))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "m.json"
            out.write_text(json.dumps({"a": {"mu": 9}, "c": {"mu": 8}, self.rows[0]["match_id"]: {"mu": 7}}), encoding="utf-8")
            f.write_public(self.rows, out, keep={"a"})
            d = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(d["a"], {"mu": 9})
        self.assertNotIn("c", d)
        self.assertEqual(d[self.rows[0]["match_id"]]["mu"], self.rows[0]["mu"])


if __name__ == "__main__":
    unittest.main()
