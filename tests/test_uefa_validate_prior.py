"""Country prior for club factors (card lines design, 9 Dec 2026, Task 6)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from uefa_validate import State  # noqa: E402


class Prior(unittest.TestCase):
    def test_new_club_gets_the_prior(self):
        self.assertEqual(State.factor_with_prior([0.0, 0.0, 0], 40, 1.12), 1.12)

    def test_prior_one_equals_plain_factor(self):
        a = [30.0, 24.0, 10]
        self.assertAlmostEqual(State.factor_with_prior(a, 40, 1.0), State.factor(a, 40))

    def test_many_games_swamp_the_prior(self):
        a = [1250.0, 1000.0, 500]
        self.assertAlmostEqual(State.factor_with_prior(a, 40, 0.8), State.factor_with_prior(a, 40, 1.2), delta=0.05)


if __name__ == "__main__":
    unittest.main()
