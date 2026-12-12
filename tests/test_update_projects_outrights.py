"""Homepage Outrights card (owner, 12 Dec 2026): the picks pills, then the page's backtest headline."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import update_projects as U

PICKS = {"rows": [{"result": "W", "price": 2.0}, {"result": "L", "price": 1.5}, {"price": 1.9}]}


def test_card_adds_the_backtest_headline(monkeypatch):
    d = {"leagues": [], "picks": PICKS, "backtest": {"fav": {"n": 702, "said": 0.678, "won": 0.711}}}
    monkeypatch.setattr(U, "js_object", lambda path, start: d)
    assert U.outrights() == ["Record 1–1 · n=2", "ROI +0.0%", "1 open pick", "Backtest: favourite won 71% · model said 68%"]


def test_card_without_a_backtest_keeps_the_picks_pills(monkeypatch):
    monkeypatch.setattr(U, "js_object", lambda path, start: {"leagues": [], "picks": PICKS})
    assert U.outrights()[-1] == "1 open pick"
