"""The five-part projection (scripts/uefa_parts.py)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import uefa_parts as P  # noqa: E402


def game(i, date, home="A", away="B", hp=2, ap=3, ref="R", hc="X", ac="Y", **k):
    return {"id": str(i), "date": date, "home": home, "away": away, "hp": hp, "ap": ap, "y": hp + ap, "yc": hp + ap, "rc": 0,
            "ref": ref, "hc": hc, "ac": ac, "stk": None, "leg": None, "gd": None, **k}


class PartsModel(unittest.TestCase):
    def test_plain_averages(self):
        st, _ = P.walk([game(i, f"2026-01-{i + 1:02d}") for i in range(10)])
        p = st.project(game(99, "2026-02-01"))
        self.assertEqual({k: p["parts"][k] for k in P.PARTS}, {"team": (5, 10), "country": (5, 10), "ref": (5, 10), "ref_same": (5, 10)})
        self.assertAlmostEqual(p["mu"], 5)
        self.assertAlmostEqual(p["share"], 0.4)

    def test_missing_part_gives_its_weight_to_the_others(self):
        parts = {"team": (4, 20), "country": (6, 20), "ref": (9, 2)}      # two referee games: too few
        self.assertAlmostEqual(P.blend(parts, P.WEIGHTS, P.MIN_N), 5)
        self.assertIsNone(P.blend({}, P.WEIGHTS, P.MIN_N))

    def test_same_day_games_are_not_learned_from(self):
        a = game(1, "2026-01-01", hp=9, ap=9)
        _, out = P.walk([a, game(2, "2026-01-01")])
        self.assertEqual(out["2"][0], 4.4)

    def test_game_with_both_countries_counts_once(self):
        st, _ = P.walk([game(i, f"2026-01-{i + 1:02d}") for i in range(4)])
        self.assertEqual(st.parts(game(9, "2026-02-01"))["ref_same"][1], 4)

    def test_situations(self):
        g = lambda **k: P.situation(game(1, "2026-01-01", **k))
        self.assertEqual(g(stk=0), "league, both racing")
        self.assertEqual(g(stk=1), "league, a club settled")
        self.assertEqual(g(leg=2, gd=-2), "second leg, open")
        self.assertEqual(g(leg=2, gd=3), "second leg, decided")
        self.assertEqual(g(leg=1), "first leg or single game")
        self.assertIsNone(g(leg="waiting"))


if __name__ == "__main__":
    unittest.main()
