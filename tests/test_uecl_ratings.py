"""The Conference League market ratings (scripts/uecl_ratings.py): the price-to-goals step, the fit, and which round is shown.

    python -m unittest tests.test_uecl_ratings
"""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import uecl_ratings as u  # noqa: E402

TEAMS = {t: r for t, r in zip("ABCDEFGH", (1.2, .8, .4, .1, -.2, -.5, -.8, -1.0))}
HA = .4
PAIRS = [[("A", "B"), ("C", "D"), ("E", "F"), ("G", "H")], [("C", "A"), ("D", "B"), ("G", "E"), ("H", "F")],
         [("A", "D"), ("B", "C"), ("E", "H"), ("F", "G")], [("E", "A"), ("B", "F"), ("G", "C"), ("H", "D")],
         [("A", "F"), ("E", "B"), ("C", "H"), ("D", "G")], [("G", "A"), ("B", "H"), ("C", "E"), ("F", "D")]]


def season(played=5, total=2.6):
    """Six matchdays a week apart, priced exactly from TEAMS. The first `played` are finished."""
    ms, market = [], {}
    for w, pairs in enumerate(PAIRS, 1):
        for h, a in pairs:
            i = f"{w}{h}{a}"
            s = TEAMS[h] - TEAMS[a] + HA
            market[i] = list(u.chances((total + s) / 2, (total - s) / 2))
            ms.append({"id": i, "comp": "UECL", "season": "2026-27", "stage": "League Stage", "week": str(w),
                       "date": f"2026-10-{w * 4:02d}Z", "time": "20:00:00Z", "status": "Played" if w <= played else "Fixture",
                       "home": {"id": h, "name": h}, "away": {"id": a, "name": a}, "scores": {"ft": {"home": 1, "away": 0}}})
    return ms, market


class Goals(unittest.TestCase):
    def test_chances_turn_back_into_the_same_goals(self):
        for h, a in ((1.5, 1.1), (3.4, .4), (.5, 2.2)):
            x, y = u.goals(u.chances(h, a))
            self.assertAlmostEqual(x, h, 3)
            self.assertAlmostEqual(y, a, 3)


class Fit(unittest.TestCase):
    def test_ratings_and_home_advantage_are_recovered(self):
        ms, market = season()
        d = u.build(ms, market, {})
        self.assertEqual(d["round"], "Matchday 6")
        self.assertAlmostEqual(d["ha"], HA, 2)
        for t in d["teams"]:
            self.assertAlmostEqual(t["r"], TEAMS[t["n"]], 2)
            self.assertAlmostEqual(t["g"], 0, 2)

    def test_a_team_whose_game_has_no_price_yet_still_has_its_rating(self):
        ms, market = season()
        del market["6BH"]                                         # B v H not priced yet
        t = {x["n"]: x for x in u.build(ms, market, {})["teams"]}
        self.assertEqual(sorted(t), list("ABCDEFGH"))
        for n in "BH":
            self.assertAlmostEqual(t[n]["r"], TEAMS[n], 2)
            self.assertIsNone(t[n]["g"])

    def test_a_marked_down_team_gets_a_negative_gap_and_its_opponent_the_mirror(self):
        ms, market = season()
        s = TEAMS["B"] - TEAMS["H"] + HA - .5                     # B at home to H, priced half a goal lower
        market["6BH"] = list(u.chances((2.6 + s) / 2, (2.6 - s) / 2))
        t = {x["n"]: x for x in u.build(ms, market, {})["teams"]}
        self.assertAlmostEqual(t["B"]["g"], -.5, 2)
        self.assertAlmostEqual(t["H"]["g"], .5, 2)
        self.assertLess(t["B"]["w"], t["B"]["e"])                 # a lower win chance than at season level
        self.assertEqual(t["B"]["g"], min(x["g"] for x in t.values()))


class Round(unittest.TestCase):
    def shown(self, ms, market, up=None):
        return u.build(ms, market, up or {})["round"]

    def test_the_last_priced_round_stays_until_the_next_one_has_prices(self):
        ms, market = season(played=5)
        for m in ms:
            if m["week"] == "6":
                market.pop(m["id"])
        self.assertEqual(self.shown(ms, market), "Matchday 5")

    def test_early_prices_for_the_next_round_do_not_hide_tonights_games(self):
        ms, market = season(played=5)
        next(m for m in ms if m["id"] == "5DG")["status"] = "Playing"
        self.assertEqual(self.shown(ms, market), "Matchday 5")

    def test_a_game_moved_to_a_later_week_does_not_hold_the_page_back(self):
        ms, market = season(played=5)
        next(m for m in ms if m["id"] == "5DG").update(status="Fixture", date="2026-11-20Z")
        self.assertEqual(self.shown(ms, market), "Matchday 6")

    def test_prices_read_after_kick_off_are_not_used(self):
        ms, market = season(played=5)
        up = {}
        for m in ms:
            if m["week"] == "6":
                up[m["id"]] = {"p": market.pop(m["id"]), "read": "2026-10-24T20:30Z"}
        self.assertEqual(self.shown(ms, market, up), "Matchday 5")
        for x in up.values():
            x["read"] = "2026-10-24T18:00Z"
        self.assertEqual(self.shown(ms, market, up), "Matchday 6")

    def test_knockout_legs_are_rounds_of_their_own_and_the_final_has_no_home_side(self):
        ms, market = season(played=6)
        for i, (h, a, day, stage) in enumerate((("A", "B", "2027-02-18", "Semi-finals"), ("B", "A", "2027-02-25", "Semi-finals"),
                                                ("A", "C", "2027-05-26", "Final"))):
            s = TEAMS[h] - TEAMS[a] + (0 if stage == "Final" else HA)
            market[f"k{i}"] = list(u.chances((2.6 + s) / 2, (2.6 - s) / 2))
            ms.append({"id": f"k{i}", "comp": "UECL", "season": "2026-27", "stage": stage, "week": None, "date": day + "Z",
                       "time": "20:00:00Z", "status": "Fixture", "home": {"id": h, "name": h}, "away": {"id": a, "name": a}})
        self.assertEqual(self.shown(ms, market), "Semi-finals, first leg")
        ms[-3]["status"] = "Played"
        self.assertEqual(self.shown(ms, market), "Semi-finals, second leg")
        ms[-2]["status"] = "Played"
        d = u.build(ms, market, {})
        self.assertEqual(d["round"], "Final")
        self.assertTrue(all(abs(t["g"]) < .01 for t in d["teams"]))
        self.assertTrue(all(t["v"] == "n" for t in d["teams"]))

    def test_nothing_to_show_early_in_the_league_phase(self):
        ms, market = season(played=1)
        keep = {m["id"] for m in ms if int(m["week"]) <= 2}
        self.assertIsNone(u.build(ms, {k: v for k, v in market.items() if k in keep}, {}))


class Odds(unittest.TestCase):
    def test_the_model_odds_do_not_read_the_games_own_price(self):
        ms, market = season()
        a = next(x for x in u.build(ms, market, {})["odds"] if x["h"] == "B")
        market["6BH"] = [.2, .3, .5]
        b = next(x for x in u.build(ms, market, {})["odds"] if x["h"] == "B")
        self.assertEqual(a["m"], b["m"])
        self.assertEqual(b["c"], [5.0, 3.33, 2.0])
        self.assertIsNone(b["o"])

    def test_the_opening_price_is_the_first_one_and_never_changes(self):
        ms, _ = season()
        first = u.first_prices(ms, {"6BH": {"p": [.5, .3, .2], "read": "2026-10-20T10:00Z"}}, {})
        later = u.first_prices(ms, {"6BH": {"p": [.4, .3, .3], "read": "2026-10-21T10:00Z"}}, first)
        self.assertEqual(later["6BH"]["p"], [.5, .3, .2])
        self.assertEqual(u.first_prices(ms, {"5DG": {"p": [.4, .3, .3], "read": "x"}}, {}), {})   # already played



class Picks(unittest.TestCase):
    def test_edge_is_the_model_chance_times_the_opening_odds_with_the_margin_put_back(self):
        self.assertAlmostEqual(u.edge([.5, .3, .2], [.4, .3, .3], 0), .5 / (.4 * u.MARGIN) - 1)
        self.assertAlmostEqual(u.edge([.5, .3, .2], [.8, .6, .6], 2), .2 / (.3 * u.MARGIN) - 1)    # chances are scaled to 1

    def test_projections_carry_home_and_away_edge_only_with_an_opening_price(self):
        ms, market = season()
        row = next(x for x in u.build(ms, market, {}, {"6BH": {"p": [.2, .3, .5], "read": "x"}})["odds"] if x["h"] == "B")
        self.assertEqual(len(row["e"]), 2)
        self.assertIsNone(next(x for x in u.build(ms, market, {})["odds"] if x["h"] == "B")["e"])

    def test_a_logged_pick_never_changes_and_one_after_kick_off_is_marked(self):
        c = {"id": "6BH", "side": "1", "t": "2026-10-24T20:00:00+00:00", "e": .2, "fav": True, "q": .45, "read": "2026-10-20T10:00Z", "n": 4}
        before = u.log_picks({}, [c], datetime(2026, 10, 22, tzinfo=timezone.utc))
        again = u.log_picks(before, [{**c, "e": .5, "read": "2026-10-21T10:00Z"}], datetime(2026, 10, 23, tzinfo=timezone.utc))
        self.assertEqual(again, before)
        self.assertTrue(before["6BH:1"]["before"])
        self.assertFalse(u.log_picks({}, [c], datetime(2026, 10, 25, tzinfo=timezone.utc))["6BH:1"]["before"])
        self.assertEqual(u.log_picks({}, [{**c, "e": -.001}], datetime(2026, 10, 22, tzinfo=timezone.utc)), {})   # a negative edge
        self.assertIn("6BH:1", u.log_picks({}, [{**c, "e": .0}], datetime(2026, 10, 22, tzinfo=timezone.utc)))     # 0% is enough

    def test_only_the_favourite_is_picked_at_its_first_qualifying_reading(self):
        c = {"id": "6BH", "side": "1", "t": "2026-10-24T20:00:00+00:00", "e": .2, "fav": False, "q": .45, "read": "2026-10-20T10:00Z", "n": 4}
        now = datetime(2026, 10, 22, tzinfo=timezone.utc)
        self.assertEqual(u.log_picks({}, [c], now), {})                              # an underdog, however big the edge
        later = {**c, "fav": True, "e": .06, "read": "2026-10-21T10:00Z"}
        first = {**c, "fav": True, "e": .15, "read": "2026-10-20T16:00Z"}
        self.assertEqual(u.log_picks({}, [later, first], now)["6BH:1"]["read"], "2026-10-20T16:00Z")

    def test_a_favourite_priced_under_2_00_at_opening_is_not_picked(self):
        c = {"id": "6BH", "side": "1", "t": "2026-10-24T20:00:00+00:00", "e": .2, "fav": True, "read": "2026-10-20T10:00Z", "n": 4}
        now = datetime(2026, 10, 22, tzinfo=timezone.utc)
        self.assertEqual(u.log_picks({}, [{**c, "q": 1 / (1.99 * u.MARGIN)}], now), {})          # owner, 16 Dec 2026: 2.00 or more
        self.assertIn("6BH:1", u.log_picks({}, [{**c, "q": 1 / (2.00 * u.MARGIN)}], now))        # exactly 2.00
        self.assertIn("6BH:1", u.log_picks({}, [{**c, "q": 1 / (2.60 * u.MARGIN)}], now))

    def test_no_pick_until_both_teams_have_played_four_games(self):
        c = {"id": "6BH", "side": "1", "t": "2026-10-24T20:00:00+00:00", "e": .2, "fav": True, "q": .45, "read": "2026-10-20T10:00Z"}
        now = datetime(2026, 10, 22, tzinfo=timezone.utc)
        self.assertEqual(u.log_picks({}, [{**c, "n": 3}], now), {})                     # owner, 11 Dec 2026: after four games
        self.assertIn("6BH:1", u.log_picks({}, [{**c, "n": 4}], now))

    def test_candidates_carry_the_fewer_games_played_of_the_two_teams(self):
        ms, market = season(played=6)
        cands = u.candidates(ms, market, {}, {"6BH": [{"p": [.45, .3, .25], "read": "2026-10-20T10:00Z"}]})
        self.assertTrue(cands and all(c["n"] >= u.PICK_GAMES for c in cands))

    def test_a_priced_but_postponed_game_does_not_count_as_played(self):
        ms, market = season(played=6)
        for m in ms:                                                    # B's round-4 game postponed, still priced (Codex, PR 336)
            if m["week"] == "4" and "B" in (m["home"]["id"], m["away"]["id"]):
                m["status"] = "Fixture"
        cands = u.candidates(ms, market, {}, {"6BH": [{"p": [.45, .3, .25], "read": "2026-10-20T10:00Z"}]})
        self.assertTrue(cands and all(c["n"] == 4 for c in cands))
        for m in ms:
            if m["week"] == "5" and "B" in (m["home"]["id"], m["away"]["id"]):
                m["status"] = "Fixture"
        cands = u.candidates(ms, market, {}, {"6BH": [{"p": [.45, .3, .25], "read": "2026-10-20T10:00Z"}]})
        self.assertTrue(cands and all(c["n"] == 3 for c in cands))
        self.assertEqual(u.log_picks({}, cands, datetime(2026, 10, 20, tzinfo=timezone.utc)), {})

    def test_the_only_reading_is_the_opening_price_before_kick_off(self):
        ms, _ = season()
        op = {"6BH": {"p": [.5, .3, .2], "read": "2026-10-20T10:00Z"}, "6CE": {"p": [.6, .2, .2], "read": "2026-10-25T10:00Z"}}
        r = u.readings(ms, op)
        self.assertEqual(r["6BH"], [op["6BH"]])
        self.assertNotIn("6CE", r)                                                     # read after kick-off

    def test_picks_come_from_earlier_rounds_and_are_graded_with_clv(self):
        ms, market = season(played=6)
        # B (rated .8) at home to H (-1.0) priced as a favourite at 2.00 or more: the model's chance is far higher
        cands = u.candidates(ms, market, {}, {"6BH": [{"p": [.45, .3, .25], "read": "2026-10-20T10:00Z"}]})
        self.assertEqual({c["side"] for c in cands}, {"1", "2"})
        log = u.log_picks({}, cands, datetime(2026, 10, 20, tzinfo=timezone.utc))
        self.assertEqual(list(log), ["6BH:1"])
        row = u.graded(log, ms, market, {})[0]
        self.assertEqual(row["r"], "W")                                                 # every test game ends 1-0 at home
        self.assertAlmostEqual(row["po"], round(1 / (.45 * u.MARGIN), 2) - 1, places=3)
        self.assertGreater(row["clv"], 0)                                               # the fair close is shorter
        self.assertGreater(row["po"], row["pc"])
        # a pick logged under another margin is shown with its edge at today's MARGIN, the same as its price (Codex, PR 334)
        old = {k: {**v, "e": 0.01} for k, v in log.items()}
        p = old["6BH:1"]
        self.assertAlmostEqual(u.graded(old, ms, market, {})[0]["e"], round(p["m"] / (p["q"] * u.MARGIN) - 1, 4))


class Cards(unittest.TestCase):
    def test_each_earlier_game_gives_the_teams_true_rating_and_the_gaps_add_up(self):
        ms, market = season()
        market["6BH"] = list(u.chances(1.2, 1.6))                       # B, the better side, priced as the underdog at home
        d = u.build(ms, market, {})
        mean = sum(TEAMS.values()) / len(TEAMS)
        c = next(c for c in d["cards"] if c["h"] == "B")
        for t in c["teams"]:
            self.assertEqual(len(t["hist"]), 5)
            for x in t["hist"]:
                self.assertAlmostEqual(x["x"], TEAMS[t["n"]] - mean, places=1)
            self.assertEqual([x["i"] for x in t["hist"]], sorted(x["i"] for x in t["hist"]))   # in the order of play
        self.assertEqual(c["fav"], "a")                                   # favourite by the price: H
        self.assertAlmostEqual(c["pg"] - c["sg"], c["teams"][0]["now"] - c["teams"][0]["season"], places=1)
        self.assertLess(c["sg"], 0)                                       # H is worse at season level

    def test_the_difference_is_the_price_margin_minus_the_season_margin(self):
        ms, market = season()
        market["6BH"] = list(u.chances(1.2, 1.6))
        for t in u.build(ms, market, {})["teams"]:
            self.assertAlmostEqual(t["mp"] - t["ms"], t["g"], places=2)
        b = next(t for t in u.build(ms, market, {})["teams"] if t["n"] == "B")
        self.assertAlmostEqual(b["ms"], TEAMS["B"] - TEAMS["H"] + HA, places=1)       # at home to H at season level


class Scoreboard(unittest.TestCase):
    def test_a_game_is_scored_only_with_an_opening_price_and_a_result(self):
        ms, market = season(played=5)
        nxt = [m for m in ms if m["status"] != "Played"]
        for m in nxt:
            m.update(status="Played", scores={"ft": {"home": 1, "away": 0}})
        opening = {nxt[0]["id"]: {"p": [.5, .3, .2], "read": "2026-01-01T00:00Z"}}
        sb = u.scoreboard(ms, market, {}, opening)
        conf = next(r for r in sb if r["n"] == "Conference League")
        self.assertEqual(conf["games"], 1)
        self.assertAlmostEqual(conf["open"], 0.6931, places=3)        # the home win had 50% at opening
        self.assertEqual([r["n"] for r in sb], ["Conference League"])

if __name__ == "__main__":
    unittest.main()
