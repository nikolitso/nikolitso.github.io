"""The Projects page's filter counts (audit A001, 15 Dec 2026): written from the cards, so a reader without scripts
sees the same numbers as the page's own script shows."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import update_projects as U

PAGE = ('<div class="proj-chips"><button class="proj-chip on" data-g="">All <b>11</b></button>'
        '<button class="proj-chip" data-g="football">Football <b>4</b></button>'
        '<button class="proj-chip" data-g="handball">Handball <b>1</b></button></div>'
        '<div class="project-cards"><a class="card" href="/a/" data-g="football"></a><a class="card" href="/b/" data-g="football"></a>'
        '<a class="card" href="/c/" data-g="handball"></a><a class="card wide" href="/open-picks/"></a></div>')


def test_counts_follow_the_cards():
    out = U.chip_counts(PAGE)
    assert 'data-g="">All <b>3</b>' in out and 'data-g="football">Football <b>2</b>' in out
    assert 'data-g="handball">Handball <b>1</b>' in out


def test_the_real_page_counts_every_card():
    html = (Path(__file__).resolve().parent.parent / "projects" / "index.html").read_text(encoding="utf-8")
    assert U.chip_counts(U.chip_counts(html)) == U.chip_counts(html)
    assert 'All <b>14</b>' in U.chip_counts(html)
