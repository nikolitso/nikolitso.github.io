"""Checks on the Conference League backtest study (scripts/uecl_backtest.py) over the stored history."""
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import uecl_backtest as bt
import uecl_ratings as u


class Backtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hist = json.loads(bt.HIST.read_text(encoding="utf-8"))["games"]
        cls.games, cls.sides = bt.replay(cls.hist)

    def test_history_has_no_book_names(self):
        text = bt.HIST.read_text(encoding="utf-8").lower()
        for name in ("bet365", "betinasia", "unibet", "1xbet", "pinnacle", "oddsportal"):
            self.assertNotIn(name, text)

    def test_no_closing_price_was_read_during_the_match(self):
        # 12 games of 12 Dec 2024 had in-play 'closing' prices (e.g. Omonia v Rapid away win 39% -> 1%); a real closing
        # price never takes an outcome with a 10%+ opening chance below 30% of it
        for g in self.hist:
            if g["o"] and g["c"]:
                for o, c in zip(g["o"], g["c"]):
                    if o >= 0.1:
                        self.assertGreater(c / o, 0.3, (g["d"], g["h"], g["a"]))

    def test_league_phase_seasons_from_matchday_5_and_every_knockout_game(self):
        self.assertTrue(self.games)
        self.assertTrue(all(g["season"] >= bt.FIRST_SEASON for g in self.games))
        n = Counter((g["season"], g["rd"]) for g in self.games)
        for season in ("2024-25", "2025-26"):
            self.assertEqual(n[season, "Matchday 5"], 18)
            self.assertEqual(n[season, "Matchday 6"], 18)
            self.assertEqual(sum(n[season, r] for r in bt.KO), 45)
            self.assertEqual(n[season, "Final"], 1)
            for tie, games in (("Knockout play-off", 8), ("Round of 16", 8), ("Quarter-finals", 4), ("Semi-finals", 2)):
                self.assertEqual(n[season, tie + " Leg 1"], games)
                self.assertEqual(n[season, tie + " Leg 2"], games)

    def test_both_teams_have_played_four_games_including_one_with_no_prices(self):
        for g in self.games:
            for t in (g["h"], g["a"]):
                k = sum(x["s"] == g["season"] and x["d"] < g["d"] and t in (x["h"], x["a"]) for x in self.hist)
                self.assertGreaterEqual(k, u.PICK_GAMES, (g["d"], g["h"], g["a"], t))
        md5 = {t for g in self.games if g["season"] == "2025-26" and g["rd"] == "Matchday 5" for t in (g["h"], g["a"])}
        self.assertIn("Rijeka", md5)                 # its matchday-2 game has no prices but was played
        self.assertIn("Sparta Prague", md5)

    def test_every_side_is_a_bet_at_the_best_opening_odds_unless_stale(self):
        self.assertEqual(len(self.sides), 2 * len(self.games))
        self.assertEqual({s["k"] for s in self.sides}, {0, 2})                  # draws are never bet
        for s in self.sides:
            g = self.games[s["g"]]
            self.assertEqual(s["odds"], round(float(bt.bet_price(g["b"], g["o"], s["k"])), 2))   # best odds; the live price when they are stale
            self.assertAlmostEqual(s["e"], g["m"][s["k"]] * s["odds"] - 1, delta=0.001 + 1e-4 * s["odds"])   # m is rounded

    def test_one_favourite_and_one_underdog(self):
        kinds = {}
        for s in self.sides:
            kinds.setdefault(s["g"], []).append(s["t"])
            g = self.games[s["g"]]
            self.assertEqual(s["t"] == "fav", g["o"][s["k"]] > g["o"][2 - s["k"]])
        for k in kinds.values():
            self.assertEqual(sorted(k), ["dog", "fav"])

    def test_settled_on_the_90_minute_result_at_both_prices(self):
        for s in self.sides:
            g = self.games[s["g"]]
            won = g["r"] == "HDA"[s["k"]]
            self.assertEqual(s["w"], int(won))
            self.assertAlmostEqual(s["po"], s["odds"] - 1 if won else -1, delta=0.006)
            close = 1 / (g["c"][s["k"]] * u.MARGIN)
            self.assertEqual(s["co"], round(close, 2))                            # closing odds, margin put back
            self.assertAlmostEqual(s["pc"], close - 1 if won else -1, delta=0.006)
            self.assertAlmostEqual(s["clv"], g["c"][s["k"]] / g["o"][s["k"]] - 1, delta=0.001)

    def test_log_loss_rows_cover_every_game(self):
        a = bt.scores("All", [dict(g, ll=[0, 0, 0]) for g in self.games])
        self.assertEqual(a["games"], len(self.games))


class Rule(unittest.TestCase):
    """The live pick rule replayed on the backtest (owner, 16 Dec 2026): a side is flagged only when uecl_ratings.qualifies
    takes it: a favourite at the opening price, priced MIN_ODDS or more there with the margin put back, edge EDGE or more."""
    def test_rule_sides_are_favourites_at_the_price_floor_with_an_edge(self):
        games, sides = bt.replay(json.loads(bt.HIST.read_text(encoding="utf-8"))["games"])
        rule = [s for s in sides if s.get("rule")]
        self.assertTrue(rule)
        for s in sides:
            g = games[s["g"]]; q = g["o"][s["k"]]
            fair = g["m"]
            want = (s["t"] == "fav" and round(1 / (q * u.MARGIN), 2) >= u.MIN_ODDS
                    and fair[s["k"]] / (q / sum(g["o"]) * u.MARGIN) - 1 >= u.EDGE - 1e-3)
            if abs(fair[s["k"]] / (q / sum(g["o"]) * u.MARGIN) - 1 - u.EDGE) > 1e-3:      # away from the edge boundary (rounded m)
                self.assertEqual(bool(s.get("rule")), want, (g["d"], g["h"], g["a"], s["k"]))
        self.assertFalse([s for s in rule if s["t"] != "fav"])


    def test_group_stage_seasons_name_matchdays_without_a_moved_game(self):
        # the replay can also run the group-stage seasons (tested 16 Dec 2026): a week of one moved game (Maccabi Tel Aviv v
        # Zorya, 2023-24 matchday 3, played in November) is not a matchday of its own
        gs = [bt.prepare(g) for g in json.loads(bt.HIST.read_text(encoding="utf-8"))["games"] if g["s"] == "2023-24"]
        names = bt.round_names(gs)
        self.assertEqual(sorted({v for v in names.values() if v.startswith("Matchday")}), [f"Matchday {k}" for k in range(1, 7)])
        self.assertIn("Moved games", names.values())


class StalePrices(unittest.TestCase):
    """the best of three books' opening odds is the bet price (owner, 11 Dec 2026), unless together they carry no margin:
    then at least one is stale and the game is settled as the live page prices it (margin-free opening x MARGIN)."""

    def test_a_normal_best_price_is_kept(self):
        self.assertEqual(bt.bet_price([2.10, 3.40, 3.60], [0.45, 0.28, 0.27], 0), 2.10)

    def test_a_best_price_set_without_margin_falls_back_to_the_live_price(self):
        q = [0.45, 0.25, 0.30]
        self.assertEqual(bt.bet_price([2.40, 4.20, 3.70], q, 0), round(1 / (0.45 * u.MARGIN), 2))


if __name__ == "__main__":
    unittest.main()
