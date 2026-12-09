"""Card lines on the Appointments page (design of 9 Dec 2026): the margin, fair odds, the gap sentence and the table."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import uefa_card_lines as cl  # noqa: E402

MODEL = {"m1": {"mu": 4.7, "p_over": {"3.5": 0.68, "4.5": 0.50, "5.5": 0.33}, "ref": True, "model": "m"},
         "m2": {"mu": 4.0, "p_over": {"3.5": 0.56, "4.5": 0.37, "5.5": 0.22}, "ref": False, "model": "m"}}
PRICES = {"m1": {"read": "2026-12-09T14:00Z", "lines": {"3.5": [1.5, 2.6], "4.5": [2.8, 1.33]}, "settlement": "matches"},
          "m2": {"read": "2026-12-09T14:00Z", "lines": {"4.5": [2.57, 1.39]}, "settlement": "unverified"}}


class Lines(unittest.TestCase):
    def test_market_chance(self):
        self.assertAlmostEqual(cl.market_chance(1.6, 2.2), 0.5789, places=4)

    def test_line_row_values(self):
        r = cl.line_rows({"4.5": 0.35}, {"4.5": [2.22, 1.58]}, True)[0]
        self.assertEqual((r["line"], r["p"], r["fair"], r["over"], r["under"]), ("4.5", 0.35, 2.86, 2.22, 1.58))
        self.assertAlmostEqual(r["mkt"], 0.4158, places=4)

    def test_hidden_market(self):
        r = cl.line_rows({"4.5": 0.35}, {"4.5": [2.22, 1.58]}, False)[0]
        self.assertEqual((r["over"], r["under"], r["mkt"]), (None, None, None))

    def test_missing_line_in_prices(self):
        rows = cl.line_rows({"3.5": 0.6, "4.5": 0.4}, {"4.5": [2.22, 1.58]}, True)
        self.assertEqual((rows[0]["over"], rows[0]["mkt"]), (None, None))
        self.assertEqual(rows[1]["over"], 2.22)

    def test_widest_gap(self):
        rows = cl.line_rows({"3.5": 0.68, "4.5": 0.50}, {"3.5": [1.5, 2.6], "4.5": [2.8, 1.33]}, True)
        self.assertEqual(cl.widest_gap(rows), "The widest gap: over 4.5, 50% for the model against the market's 32%.")
        self.assertIsNone(cl.widest_gap(cl.line_rows({"4.5": 0.5}, None, True)))

    def test_html_with_market(self):
        h = cl.lines_html("m1", MODEL, PRICES)
        self.assertIn("Fair odds", h)
        self.assertIn("2.80", h)
        self.assertIn("32%", h)
        self.assertIn("The widest gap", h)

    def test_html_unverified_shows_market_with_label(self):
        h = cl.lines_html("m2", MODEL, PRICES)
        self.assertIn("2.57", h)
        self.assertIn("counting rule is not confirmed yet", h)

    def test_html_differs_hides_market(self):
        prices = {"m1": dict(PRICES["m1"], settlement="differs")}
        h = cl.lines_html("m1", MODEL, prices)
        self.assertNotIn("2.80", h)
        self.assertIn("counts cards differently", h)

    def test_html_before_referee(self):
        self.assertIn("before the referee is known", cl.lines_html("m2", MODEL, PRICES))
        self.assertNotIn("before the referee is known", cl.lines_html("m1", MODEL, PRICES))

    def test_html_no_model_row(self):
        self.assertEqual(cl.lines_html("none", MODEL, PRICES), "")

    def test_no_book_or_bet_wording(self):
        h = cl.lines_html("m1", MODEL, PRICES).lower()
        for w in ("superbet", "bet365", "flashscore", "opta", "bet this", "pick", "stake"):
            self.assertNotIn(w, h)


class ProjectionRow(unittest.TestCase):
    def test_with_market(self):
        r = cl.projection_row("m1", MODEL, PRICES)
        self.assertEqual((r["p35"], r["p45"], r["p55"], r["fair45"], r["mu"], r["ref"]), (0.68, 0.50, 0.33, 2.0, 4.7, True))
        self.assertAlmostEqual(r["mkt45"], 0.3220, places=4)
        self.assertAlmostEqual(r["gap45"], 0.50 - r["mkt45"])

    def test_unverified_market_is_shown_and_flagged(self):
        r = cl.projection_row("m2", MODEL, PRICES)
        self.assertAlmostEqual(r["mkt45"], (1 / 2.57) / (1 / 2.57 + 1 / 1.39), places=4)
        self.assertFalse(r["confirmed"])
        self.assertTrue(cl.projection_row("m1", MODEL, PRICES)["confirmed"])

    def test_main_line_is_the_most_even(self):
        r = cl.projection_row("m1", MODEL, PRICES)
        self.assertEqual((r["main_line"], r["main_over"], r["main_under"], r["main_p"]), ("3.5", 1.5, 2.6, 0.68))
        self.assertAlmostEqual(r["ev_over"], 0.68 * 1.5 - 1)
        self.assertAlmostEqual(r["ev_under"], 0.32 * 2.6 - 1)

    def test_main_line_skips_lines_without_a_model_chance(self):
        prices = {"m2": dict(PRICES["m2"], lines={"6.5": [2.0, 1.8], "4.5": [2.57, 1.39]})}
        self.assertEqual(cl.projection_row("m2", MODEL, prices)["main_line"], "4.5")

    def test_no_market_no_main_line(self):
        r = cl.projection_row("m2", MODEL, {})
        self.assertIsNone(r["main_line"])
        self.assertIsNone(r["ev_under"])

    def test_no_model_row(self):
        self.assertIsNone(cl.projection_row("none", MODEL, PRICES))


if __name__ == "__main__":
    unittest.main()
