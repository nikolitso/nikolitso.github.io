"""python -m unittest tests.test_head_nav

The shared projects menu on pages outside the 11 projects (Track record, Learn, EuroCup, FIBA Europe Cup)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import head_nav      # noqa: E402
import sports_copy   # noqa: E402

HEAD = '<link rel="stylesheet" href="/assets/an.css?v=5">'
PLAIN = ('<nav class="an-project-nav" aria-label="Sports analytics projects"><div><a class="an-navhome" href="/">Home</a>\n'
         '<span class="an-navgroup">Football</span>\n<a href="/superleague/">Greek Super League</a>\n'
         '<span class="an-navgroup">PAOK</span>\n<a href="/paok-hub/">Hub</a></div></nav>')
CUP = ('<nav class="an-project-nav" aria-label="Sports analytics projects"><div><a class="an-navhome" href="/">Home</a>\n'
       '<a href="/superleague/">Greek Super League</a>\n<a href="/basketball/women/">Women\'s Totals</a>\n'
       '<a href="/eurocup/" aria-current="page">EuroCup</a>\n<a href="/fibaeuropecup/">FIBA Europe Cup</a>\n</div></nav>')
OTHER = ('<nav class="an-project-nav" aria-label="Sports analytics projects"><div><a class="an-navhome" href="/">Home</a>\n'
         '<a href="/somewhere-else/" aria-current="page">Somewhere else</a></div></nav>')
PAGE = "<html><head>" + HEAD + "</head><body>{}<main>text</main></body></html>"


class OutsidePages(unittest.TestCase):
    def test_a_menu_with_no_page_marked_gets_the_shared_menu(self):
        out = head_nav.fix_menu(PAGE.format(PLAIN))
        self.assertIn(head_nav.menu(None), out)
        self.assertNotIn("aria-current", out)
        self.assertIn('<details class="an-project-menu"><summary>Sports projects</summary>', out)
        self.assertIn('<a href="/paok-hub/">Football Hub</a>', out)          # the current labels, not the page's old ones
        self.assertEqual(out.count('<nav class="an-project-nav"'), 1)

    def test_a_cup_page_keeps_its_two_cup_links_with_its_own_marked(self):
        out = head_nav.fix_menu(PAGE.format(CUP))
        self.assertIn('<details class="an-project-menu">', out)
        self.assertNotIn("Women's Totals", out)
        # in the row and in the phone list
        self.assertIn('<a class="an-navchip" href="/eurocup/" aria-current="page">EuroCup</a>', out)
        self.assertIn('<a class="an-navchip" href="/fibaeuropecup/">FIBA Europe Cup</a>', out)
        self.assertIn('<li><a href="/eurocup/" aria-current="page">EuroCup</a></li>', out)
        self.assertIn('<li><a href="/fibaeuropecup/">FIBA Europe Cup</a></li>', out)
        self.assertEqual(out.count('aria-current="page"'), 2)

    def test_the_cup_links_show_only_on_the_cups_own_pages(self):
        self.assertNotIn("/eurocup/", head_nav.menu(None))
        self.assertNotIn("/eurocup/", head_nav.menu("/volleyball/"))

    def test_the_menu_lists_projects_only_not_pages_inside_one(self):
        # Lisci vs Lucescu is a page of the PAOK Football Hub: it was in the menu for a day and taken out (4 Dec 2026)
        self.assertNotIn("lisci", head_nav.menu(None).lower())
        self.assertEqual(head_nav.menu(None).count("/paok-hub/"), 2)      # the row and the phone list

    def test_a_menu_marking_an_unknown_project_is_left_alone(self):
        page = PAGE.format(OTHER)
        self.assertEqual(head_nav.fix_menu(page), page)

    def test_a_second_pass_changes_nothing(self):
        for nav in (PLAIN, CUP):
            once = head_nav.fix_menu(PAGE.format(nav))
            self.assertEqual(head_nav.fix_menu(once), once)

    def test_a_page_with_the_new_menu_loads_the_new_stylesheet(self):
        path = head_nav.ROOT / "track-record" / "index.html"
        out = sports_copy.fix(head_nav.fix_menu(PAGE.format(PLAIN)), path)
        self.assertIn('/assets/an.css?v=6"', out)
        self.assertNotIn('/assets/an.css?v=5"', out)
        old = PAGE.format(OTHER)                       # no new menu: the stylesheet link stays
        self.assertEqual(sports_copy.fix(old, path), old)


if __name__ == "__main__":
    unittest.main()
