"""Stakes state for league-phase games (card lines design, 9 Dec 2026): is a club still racing across the 8th or 24th place?"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import uefa_stakes as s  # noqa: E402

CUTS = (8, 24)


def table(pts):
    """36 teams t0..t35 with the given points, best first."""
    return [(f"t{i}", p) for i, p in enumerate(pts)]


class Stakes(unittest.TestCase):
    def base(self, eighth=16, ninth=13):
        pts = [20, 19, 18, 18, 17, 17, 16, eighth, ninth] + [12] * 15 + [8] + [4] * 10 + [0]
        return table(pts)

    def test_ninth_in_race_when_can_reach_eighth(self):
        self.assertEqual(s.stakes(self.base(16, 13), 1, CUTS)["t8"], "race")

    def test_ninth_settled_when_cannot_reach_eighth(self):
        pts = [20, 19, 18, 18, 17, 17, 17, 17, 13] + [12] * 14 + [9, 8] + [4] * 10 + [0]
        self.assertEqual(s.stakes(table(pts), 1, CUTS)["t8"], "settled")

    def test_bottom_team_settled_with_one_left(self):
        self.assertEqual(s.stakes(self.base(), 1, CUTS)["t35"], "settled")

    def test_bottom_team_in_race_with_five_left(self):
        self.assertEqual(s.stakes(self.base(), 5, CUTS)["t35"], "race")

    def test_every_team_gets_a_state(self):
        st = s.stakes(self.base(), 2, CUTS)
        self.assertEqual(len(st), 36)
        self.assertTrue(set(st.values()) <= {"race", "settled"})

    def test_stakes_for_games_uses_earlier_results_only(self):
        played = [{"id": "g1", "comp": "UCL", "season": "x", "stage": "League Stage", "week": "1", "date": "2026-09-16Z",
                   "status": "Played", "winner": "home", "home": {"id": "a"}, "away": {"id": "b"}},
                  {"id": "g2", "comp": "UCL", "season": "x", "stage": "League Stage", "week": "2", "date": "2026-10-01Z",
                   "status": "Fixture", "winner": None, "home": {"id": "b"}, "away": {"id": "a"}},
                  {"id": "g3", "comp": "UCL", "season": "x", "stage": "8th Finals", "date": "2027-03-01Z",
                   "status": "Fixture", "home": {"id": "a"}, "away": {"id": "b"}}]
        out = s.stakes_for_games(played)
        self.assertEqual(out["g1"], ("race", "race"))       # matchday 1: nothing decided
        self.assertIn(out["g2"][0], {"race", "settled"})
        self.assertEqual(out["g3"], ("na", "na"))


if __name__ == "__main__":
    unittest.main()
