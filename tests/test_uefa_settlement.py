"""Card settlement rules of the Cards and Referees section (Phase 1, 29 Nov 2026).

    python -m unittest tests.test_uefa_settlement -v

Each test builds a small synthetic match in the Opta shape the collector saves and checks how build_uefa_referees
settles it. Rule: yellow 1, red 2, a second yellow only as its red (3 at most per player), players on the pitch only,
the 90 minutes plus stoppage time and the half-time break only.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build_uefa_referees as b  # noqa: E402

H, A = "home", "away"


def ts(minute, second=0, period=2):
    """A timestamp for a match minute (kick-off 20:00, second half from 21:00)."""
    base = 20 * 60 if period == 1 else 21 * 60 - 45 if period in (2, 10) else 22 * 60
    t = base + minute
    return f"2026-01-01T{t // 60:02d}:{t % 60:02d}:{second:02d}Z"


def match(cards=(), subs=(), period_end=None, lineups=True):
    m = {"id": "m1", "status": "Played", "home": {"id": H, "name": "Home"}, "away": {"id": A, "name": "Away"},
         "cards": list(cards), "subs": list(subs)}
    if lineups:
        m["teams"] = {H: {"start": [f"h{i}" for i in range(1, 12)], "bench": [f"h{i}" for i in range(12, 24)], "fouls": 10},
                      A: {"start": [f"a{i}" for i in range(1, 12)], "bench": [f"a{i}" for i in range(12, 24)], "fouls": 12}}
    if period_end:
        m["period_times"] = [{"id": 1, "end": "2026-01-01T20:47:00Z"}, {"id": 2, "end": period_end}]
    return m


def card(pid, kind="YC", minute=30, period=2, team=H, second=0, staff=False):
    c = {"contestantId": team, "type": kind, "periodId": period, "timeMin": minute, "timestamp": ts(minute, second, period)}
    if staff:
        c["teamOfficialId"] = pid
    else:
        c["playerId"] = pid
    return c


def sub(on, off, minute, team=H, period=2, second=0):
    return {"contestantId": team, "playerOnId": on, "playerOffId": off, "periodId": period, "timeMin": minute,
            "timestamp": ts(minute, second, period)}


def pts(m):
    r = b.settle(m)
    return r["pts"]["h"] + r["pts"]["a"]


class Settlement(unittest.TestCase):
    def test_yellow_and_red_units(self):
        self.assertEqual(pts(match([card("h1"), card("a1", "RC", 70, team=A)])), 3)

    def test_second_yellow_counts_only_its_red(self):
        # the feed records the first yellow (YC) and the second as Y2C: 1 + 2 = 3, the maximum for one player
        self.assertEqual(pts(match([card("h1", "YC", 20), card("h1", "Y2C", 60)])), 3)

    def test_yellow_then_straight_red_is_three(self):
        self.assertEqual(pts(match([card("h1", "YC", 20), card("h1", "RC", 60)])), 3)

    def test_sub_booked_before_coming_on_counts(self):              # scenario 1
        self.assertEqual(pts(match([card("h12", minute=50)], [sub("h12", "h2", 60)])), 1)

    def test_sub_booked_who_never_comes_on_does_not_count(self):    # scenario 2
        m = match([card("h13", minute=50)])
        self.assertEqual(pts(m), 0)
        self.assertEqual(b.card_status(m, m["cards"][0])[1], "not on the pitch")

    def test_player_booked_after_going_off_does_not_count(self):    # scenario 3
        self.assertEqual(pts(match([card("h2", minute=80)], [sub("h12", "h2", 60)])), 0)

    def test_sub_coming_on_only_in_extra_time_counts_and_is_flagged(self):   # scenario 4
        m = match([card("h12", minute=85)], [sub("h12", "h2", 95, period=3)])
        units, why, flags = b.card_status(m, m["cards"][0])
        self.assertEqual((units, why), (1, None))
        self.assertIn("booked before coming on; came on only in extra time", flags)

    def test_half_time_card_counts(self):                          # scenario 5
        self.assertEqual(pts(match([card("h1", minute=45, period=10)])), 1)

    def test_card_at_the_same_second_as_going_off_counts_and_is_flagged(self):   # scenario 6
        m = match([card("h2", minute=60)], [sub("h12", "h2", 60)])
        units, why, flags = b.card_status(m, m["cards"][0])
        self.assertEqual(units, 1)
        self.assertIn("card and substitution at the same second", flags)

    def test_card_after_the_final_whistle_does_not_count(self):    # scenario 7
        m = match([card("h1", minute=95, second=30)], period_end=ts(95, 0))
        self.assertEqual(pts(m), 0)
        self.assertEqual(b.card_status(m, m["cards"][0])[1], "after the final whistle")

    def test_card_before_the_final_whistle_counts(self):
        self.assertEqual(pts(match([card("h1", minute=94)], period_end=ts(95, 0))), 1)

    def test_without_whistle_time_the_card_counts_and_is_flagged(self):
        m = match([card("h1", minute=95)])
        self.assertEqual(pts(m), 1)
        self.assertIn("no period end time: after-whistle check not possible", b.card_status(m, m["cards"][0])[2])

    def test_extra_time_and_shoot_out_cards_do_not_count(self):
        m = match([card("h1", minute=100, period=3), card("h3", minute=110, period=4), card("h4", minute=121, period=5)])
        r = b.settle(m)
        self.assertEqual(r["pts"]["h"], 0)
        self.assertEqual(r["extra_time"], 3)

    def test_staff_cards_do_not_count(self):
        self.assertEqual(pts(match([card("coach", minute=40, staff=True)])), 0)

    def test_missing_lineups_counts_and_is_flagged(self):          # scenario 10
        m = match([card("h1")], lineups=False)
        r = b.settle(m)
        self.assertEqual((r["pts"]["h"], r["unchecked"]), (1, 1))

    def test_unplayed_games_are_left_out(self):                    # scenario 9: awarded or abandoned games
        m = match([card("h1")])
        m.update(status="Awarded", comp="UCL", season="2025-26", stage="League Stage", date="2026-01-01Z")
        m["officials"] = [{"type": "Main", "id": "r1", "name": "Ref"}]
        self.assertEqual(b.build_rows([m]), [])

    def test_ledger_keeps_every_event_and_matches_settlement(self):
        m = match([card("h1", minute=20), card("h13", minute=50), card("coach", minute=40, staff=True),
                   card("h4", minute=100, period=3)], [sub("h12", "h2", 60)])
        m["date"] = "2026-01-01Z"
        led = b.ledger([m])
        self.assertEqual(len(led), 4)
        self.assertEqual(sum(x["units"] for x in led), pts(m))


if __name__ == "__main__":
    unittest.main()
