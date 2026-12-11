"""The FIBA Europe Cup runner's bookmaker choice (scripts/fiba_runner.py): 1xBet's odds are never used.

    python -m unittest tests.test_fiba_runner
"""
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fiba_runner as r  # noqa: E402


def fake_matchday_odds():
    """The pipeline's pick(): the first book in BOOKS with a line, its most even pair of odds."""
    m = types.SimpleNamespace(BOOKS=["Bwin.gr", "bwin", "Betsson", "Stoiximan.gr", "PameStoixima", "Novibet", "Interwetten"])

    def pick(rows, line):
        for book in m.BOOKS:
            got = [[float(x) for x in row[1:4]] for row in rows if row[0] == book]
            if got:
                return (book, *min(got, key=lambda v: abs(v[1] - v[2])))
        return None

    m.pick = pick
    return r.widen(m)


class Books(unittest.TestCase):
    def test_1xbet_only_gives_no_line(self):
        m = fake_matchday_odds()
        for name in ("1xBet", "1XBET", "1x Bet", "1xbet.com"):
            self.assertIsNone(m.pick([[name, "-5.5", "1.90", "1.90"]], True), name)

    def test_1xbet_skipped_for_the_next_book(self):
        m = fake_matchday_odds()
        rows = [["1xBet", "-5.5", "1.90", "1.90"], ["Roobet", "-6.5", "1.88", "1.92"]]
        self.assertEqual(m.pick(rows, True), ("Roobet", -6.5, 1.88, 1.92))

    def test_bet365_still_skipped_and_order_kept(self):
        m = fake_matchday_odds()
        self.assertIsNone(m.pick([["bet365", "-5.5", "1.83", "1.83"]], True))
        rows = [["Sports Interaction", "-4.5", "1.9", "1.9"], ["Stake.com", "-5.5", "1.9", "1.9"], ["bwin", "-6.5", "1.9", "1.9"]]
        self.assertEqual(m.pick(rows, True)[0], "bwin")
        self.assertEqual(m.pick(rows[:2], True)[0], "Stake.com")

    def test_greek_book_first_and_lists_restored(self):
        m = fake_matchday_odds()
        before = m.BOOKS[:]
        self.assertEqual(m.pick([["Stake.com", "-5.5", "1.9", "1.9"], ["Novibet", "-4.5", "1.9", "1.9"]], True)[0], "Novibet")
        self.assertEqual(m.BOOKS, before)

    def test_no_1xbet_in_preference(self):
        self.assertFalse(any(r.banned(b) for b in r.PREFER))


if __name__ == "__main__":
    unittest.main()
