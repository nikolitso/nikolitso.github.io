"""python -m unittest tests.test_sports_copy

The copy layer keeps the same wording on every page of a site (owner, 14 Dec 2026: similar pages read the same)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import head_nav      # noqa: E402
import sports_copy   # noqa: E402


def page(current, body):
    nav = ('<nav class="an-project-nav" aria-label="Sports analytics projects"><div><a class="an-navhome" href="/">Home</a>\n'
           f'<a href="{current}" aria-current="page">X</a></div></nav>')
    return f'<html><head></head><body>{nav}<main>{body}</main></body></html>'


class SameWordsOnEveryPage(unittest.TestCase):
    def test_handball_subpages_get_the_handball_tab_labels(self):
        body = '<a href="/handball/live-test/overs/">Live test overs</a><a href="/handball/historical/results/unders/">Backtest unders</a>'
        for rel in ("handball/projections/index.html", "handball/live-test/overs/index.html", "handball/index.html"):
            out = sports_copy.fix(page("/handball/", body), head_nav.ROOT / rel)
            self.assertIn("Live test · Overs</a>", out, rel)
            self.assertIn("Backtest · Unders</a>", out, rel)

    def test_the_second_greek_league_page_reads_like_the_first(self):
        body = '<h2>Flagged now</h2>'
        a = sports_copy.fix(page("/basketball/", body), head_nav.ROOT / "basketball/index.html")
        b = sports_copy.fix(page("/basketball/", body), head_nav.ROOT / "basketball/greece/index.html")
        self.assertIn("Matches flagged by the model</h2>", a)
        self.assertEqual(a, b)

    def test_volleyball_team_ratings_tab(self):
        out = sports_copy.fix(page("/volleyball/", '<a href="#view=season" data-view="season">Team Rating</a>'), head_nav.ROOT / "volleyball/index.html")
        self.assertIn(">Team ratings</a>", out)

    def test_no_copy_breaks_the_house_words(self):
        texts = list(sports_copy.INTRO.values()) + [new for rules in sports_copy.COPY.values() for _, new in rules]
        for t in texts:
            for bad in ("bookmaker", "Return on stakes", " units", "level stakes"):
                self.assertNotIn(bad, t)


if __name__ == "__main__":
    unittest.main()
