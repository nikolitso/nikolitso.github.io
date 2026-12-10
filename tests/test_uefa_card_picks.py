"""The live test's pick log (10 Dec 2026): a logged pick is never changed, replaced or dropped, and is graded on our count."""
import copy
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build_uefa_referees as b  # noqa: E402
import uefa_card_picks as cp  # noqa: E402

UTC = dt.timezone.utc
NOW, KO = dt.datetime(2026, 12, 9, 12, tzinfo=UTC), dt.datetime(2026, 12, 10, 20, tzinfo=UTC)
M = {"id": "g", "comp": "UEL", "home": {"name": "H", "id": "h"}, "away": {"name": "A", "id": "a"}}
REF = {"id": "r", "name": "Ref"}
PICK = lambda ev: b.value_band(ev) is not None
FIXED = ("logged", "side", "line", "odds", "p", "mkt", "ev", "model", "ref")


def run(log, over=.60, price=(2.0, 1.8), now=NOW, ref=REF, ko=KO):
    model = {"g": {"mu": 4, "p_over": {"3.5": over, "4.5": over - .2}, "ref": True, "model": "v"}}
    return cp.add(log, [(ko, M, ref)], model, {"g": {"read": "t", "lines": {"3.5": list(price)}, "settlement": "unverified"}}, now, PICK)


class Picks(unittest.TestCase):
    def test_logged_from_15(self):
        log = {}
        self.assertEqual(run(log, over=.56), [])      # 12%
        self.assertEqual(run(log), ["g"])
        self.assertEqual((log["g"]["side"], log["g"]["line"], log["g"]["odds"], log["g"]["ev"]), ("over", "3.5", 2.0, .2))

    def test_kept_when_value_goes_or_the_side_turns(self):
        log = {}
        run(log)
        first = copy.deepcopy(log["g"])
        later = NOW + dt.timedelta(hours=3)
        self.assertEqual(run(log, price=(1.5, 2.5), now=later), [])
        self.assertEqual(run(log, over=.2, now=later), [])                       # the under is now worth a lot
        self.assertEqual(cp.add(log, [], {}, {}, later, PICK), [])                # the game left the feed
        self.assertEqual({k: log["g"][k] for k in FIXED}, {k: first[k] for k in FIXED})

    def test_close_stops_at_kickoff(self):
        log = {}
        run(log)
        run(log, price=(1.7, 2.1), now=KO - dt.timedelta(minutes=5))
        run(log, price=(1.1, 6.0), now=KO + dt.timedelta(minutes=5))
        self.assertEqual(log["g"]["close"], [1.7, 2.1])

    def test_not_without_referee_or_too_late(self):
        log = {}
        run(log, ref=None)
        run(log, now=KO - dt.timedelta(minutes=10))
        run(log, now=KO)
        self.assertEqual(log, {})

    def test_grading_and_record(self):
        log = {k: {"side": s, "line": "3.5", "odds": 2.1, "ev": .2} for k, s in (("a", "over"), ("b", "under"), ("c", "over"), ("d", "over"))}
        cp.grade(log, {"a": 4, "b": 4}, {"c"})
        self.assertEqual([log[k].get("result") for k in "abcd"], ["won", "lost", "void", None])
        r = cp.record(log.values())
        self.assertEqual((r["n"], r["won"], r["lost"]), (2, 1, 1))
        self.assertAlmostEqual(r["roi"], .05)
        cp.grade(log, {"a": 3})                                                   # a corrected card
        self.assertEqual((log["a"]["result"], log["a"]["ret"]), ("lost", -1))

    def test_page(self):
        log = {}
        run(log)
        o, s = b.picks_sections({}, log)
        self.assertIn("Over 3.5", o)
        self.assertIn("no settled picks yet", o)
        self.assertEqual(s, "")
        cp.grade(log, {"g": 5})
        o, s = b.picks_sections({}, log)
        self.assertIn("1–0", o)
        self.assertIn("+100.0%", o)
        self.assertIn("No open picks now", o)
        self.assertIn('class="won"', s)


if __name__ == "__main__":
    unittest.main()
