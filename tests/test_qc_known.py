"""python -m unittest tests.test_qc_known

The site check fails on new problems only (15 Dec 2026): the problems it already knows are listed in
scripts/qc_known.txt, which only ever shrinks; the job used to pass whatever it found."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import qc   # noqa: E402

PAGE = ('<html data-site="sports"><head><title>t</title><meta name="description" content="d">{head}</head>'
        '<body><a class="an-home" href="/">x</a>{body}</body></html>')


def problems(head="", body=""):
    with tempfile.NamedTemporaryFile("w", suffix=".html", dir=qc.ROOT, delete=False, encoding="utf-8") as f:
        f.write(PAGE.format(head=head, body=body))
    try:
        out = []
        qc.check_page(f.name, out)
    finally:
        os.unlink(f.name)
    return [p for p in out if not p.startswith("menu")]


class Known(unittest.TestCase):
    def test_new_problems_are_the_ones_not_listed(self):
        self.assertEqual(qc.new_problems(["a", "b", "c"], {"b"}), ["a", "c"])

    def test_spacing_in_the_list_does_not_matter(self):
        self.assertEqual(qc.new_problems(["type      x.html: font:13px"], {"type x.html: font:13px"}), [])

    def test_pruning_keeps_only_problems_still_found(self):
        self.assertEqual(qc.pruned(["b", "c"], {"a", "b"}), ["b"])

    def test_the_known_list_reads_back(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "k.txt")
            qc.write_known(p, ["type      b.html: x", "links     a.html: y"])
            self.assertEqual(qc.read_known(p), {"type b.html: x", "links a.html: y"})
            self.assertEqual(qc.read_known(os.path.join(d, "none.txt")), set())


class Rules(unittest.TestCase):
    def test_any_version_of_the_shared_stylesheet_is_fine(self):
        # every an.css?v= points at the same file, which the site serves with a 10-minute cache
        for v in ("5", "6", "10"):
            self.assertEqual([p for p in problems(head=f'<link rel="stylesheet" href="/assets/an.css?v={v}">') if p.startswith("styles")], [])

    def test_a_sports_page_without_the_shared_stylesheet_is_reported(self):
        self.assertTrue([p for p in problems() if p.startswith("styles")])

    def test_a_link_built_by_a_page_script_is_not_followed(self):
        body = '<a href="games/\'+encodeURIComponent(x.s)+\'/">x</a>'
        self.assertEqual([p for p in problems(head='<link rel="stylesheet" href="/assets/an.css?v=6">', body=body) if p.startswith("links")], [])

    def test_a_broken_plain_link_is_still_reported(self):
        self.assertTrue([p for p in problems(body='<a href="/no-such-page/">x</a>') if p.startswith("links")])
