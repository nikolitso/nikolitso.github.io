"""python -m unittest tests.test_qc_menu

scripts/qc.py checks the projects menu against the menu head_nav.py writes (audit A018, 15 Dec 2026): every project,
in the desktop row and again in the phone menu, with the page's own project marked in each."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import head_nav   # noqa: E402
import qc         # noqa: E402

HREFS = [h for _, items in head_nav.SPORTS for h, _ in items]


def nav(current, copies=2, hrefs=HREFS):
    row = "".join(f'<a href="{h}"{" aria-current=\"page\"" if h == current else ""}>x</a>' for h in hrefs)
    return f'<nav class="an-project-nav"><div><a class="an-navhome" href="/">Home</a>{row * copies}</div></nav>'


def menu_problems(body):
    html = f'<html data-site="sports"><head><title>t</title></head><body>{body}<a class="an-home" href="/">Home</a></body></html>'
    with tempfile.NamedTemporaryFile("w", suffix=".html", dir=qc.ROOT, delete=False, encoding="utf-8") as f:
        f.write(html)
    try:
        problems = []
        qc.check_page(f.name, problems)
    finally:
        os.unlink(f.name)
    return [p for p in problems if p.startswith("menu")]


class Menu(unittest.TestCase):
    def test_the_menu_is_the_one_head_nav_writes(self):
        self.assertEqual(qc.MENU, HREFS)
        self.assertEqual(len(qc.MENU), 15)

    def test_desktop_row_and_phone_menu_each_mark_the_page(self):
        self.assertEqual(menu_problems(nav("/football/cups/")), [])

    def test_one_list_alone_is_fine_too(self):
        self.assertEqual(menu_problems(nav("/handball/", copies=1)), [])

    def test_a_missing_project_is_reported(self):
        self.assertTrue(menu_problems(nav("/handball/", hrefs=HREFS[:-1])))

    def test_the_page_marked_twice_in_one_list_is_reported(self):
        body = nav("/handball/").replace('href="/volleyball/"', 'href="/volleyball/" aria-current="page"', 1)
        self.assertTrue(menu_problems(body))

    def test_paused_cup_pages_may_add_their_own_entries(self):
        cups = HREFS + ["/eurocup/", "/fibaeuropecup/"]
        problems = []
        for p in menu_problems(nav("/eurocup/", hrefs=cups)):
            problems.append(p)
        self.assertEqual(qc.menu_ok(cups * 2, paused=True), True)
        self.assertEqual(qc.menu_ok(cups * 2, paused=False), False)

    def test_open_picks_is_a_site_wide_page(self):
        self.assertIn("open-picks/", qc.NO_CURRENT)
