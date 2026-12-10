"""The price reading before each kick-off (scripts/uefa_closing.py).

    python -m unittest tests.test_uefa_closing
"""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import uefa_closing as c  # noqa: E402


def game(i, time, comp="UECL", status="Fixture"):
    return {"id": i, "comp": comp, "status": status, "date": "2026-12-10Z", "time": time + ":00Z"}


def at(h, m):
    return datetime(2026, 12, 10, h, m, tzinfo=timezone.utc)


class Clock:
    """A clock that moves only when the job sleeps."""
    def __init__(self, t):
        self.t, self.reads = t, []

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += timedelta(seconds=s)

    def feed(self, *ids, fail=0):
        def read(comps):
            self.reads.append((self.t, set(comps)))
            if len(self.reads) <= fail:
                raise OSError("no answer")
            return {i: {"p": [.5, .3, .2], "read": f"{self.t:%Y-%m-%dT%H:%MZ}", "overround": .05, "books": 1} for i in ids}
        return read


class Closing(unittest.TestCase):
    def test_every_kick_off_of_the_hour_is_read_five_minutes_before(self):
        k = Clock(at(17, 0))
        ms = [game("a", "17:45"), game("b", "18:05", "UEL"), game("later", "20:00"), game("on", "17:30", status="Playing"),
              game("notime", "00:00")]
        out = c.run(ms, k.feed("a", "b", "later"), {}, k.now, k.sleep)
        self.assertEqual(k.reads, [(at(17, 40), {"UECL"}), (at(18, 0), {"UEL"})])
        self.assertEqual({i: x["read"] for i, x in out.items()}, {"a": "2026-12-10T17:40Z", "b": "2026-12-10T18:00Z"})

    def test_a_failed_read_is_tried_again_but_never_after_kick_off(self):
        k = Clock(at(17, 0))
        out = c.run([game("a", "17:45")], k.feed("a", fail=1), {}, k.now, k.sleep)
        self.assertEqual(out["a"]["read"], "2026-12-10T17:41Z")
        k = Clock(at(17, 44))
        c.run([game("a", "17:45")], k.feed("a", fail=9), {}, k.now, k.sleep)
        self.assertEqual(len(k.reads), 1)

    def test_an_older_or_late_reading_never_replaces_a_stored_one(self):
        old = {"a": {"p": [.4, .3, .3], "read": "2026-12-10T17:40Z", "overround": .05}}
        for t in ("2026-12-10T17:30Z", "2026-12-10T17:45Z"):
            self.assertEqual(c.keep(old, {"a": {"p": [.9, .05, .05], "read": t, "overround": .05}}, {"a"}, at(17, 45)), old)

    def test_nothing_to_do_without_a_kick_off(self):
        k = Clock(at(10, 0))
        self.assertEqual(c.run([game("a", "17:45")], k.feed("a"), {}, k.now, k.sleep), {})
        self.assertEqual(k.reads, [])

    def test_the_newest_of_the_two_files_is_used(self):
        with tempfile.TemporaryDirectory() as d:
            up, close = Path(d) / "up.json", Path(d) / "close.json"
            up.write_text(json.dumps({"a": {"p": [1], "read": "2026-12-10T16:03Z"}, "b": {"p": [2], "read": "2026-12-12T10:00Z"}}))
            close.write_text(json.dumps({"a": {"p": [3], "read": "2026-12-10T17:40Z"}, "b": {"p": [4], "read": "2026-12-10T17:40Z"}}))
            self.assertEqual({k: v["p"] for k, v in c.b.last_reads(up, close).items()}, {"a": [3], "b": [2]})
            self.assertEqual(c.b.last_reads(Path(d) / "none.json"), {})


if __name__ == "__main__":
    unittest.main()
