"""Cards for records that hold picks logged after kick-off (owner, 15 Dec 2026, audit A006/A010): one more pill,
"Logged after kick-off", next to the record; and Conference League counted on the Open picks card (audit A004)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import update_projects as U

LOGGED = "Logged after kick-off"


def wf(*picks):
    return lambda path, start: {"picks": list(picks)}


def test_women_football_record_with_late_picks_gets_the_pill(monkeypatch):
    monkeypatch.setattr(U, "js_object", wf({"w": True, "po": 2.0, "after": True, "st": "done"}, {"st": "sched", "after": False}))
    assert U.women_football() == ["Record 1–0 · n=1", "ROI +100.0%", "1 open pick", LOGGED]


def test_women_football_record_logged_before_kick_off_has_no_pill(monkeypatch):
    monkeypatch.setattr(U, "js_object", wf({"w": False, "po": 2.0, "after": False, "st": "done"}))
    assert LOGGED not in U.women_football()


def test_an_open_late_pick_alone_adds_no_pill(monkeypatch):
    monkeypatch.setattr(U, "js_object", wf({"st": "sched", "after": True}))
    assert LOGGED not in U.women_football()


def test_women_basketball_record_with_replayed_picks_gets_the_pill(monkeypatch):
    p = {"done": True, "ret": 0.5}
    for late in (True, False):
        monkeypatch.setattr(U, "js_object", lambda path, start: {"h1": {"ml": {"picks": [dict(p, **({"late": True} if late else {}))]}}})
        assert (U.LOGGED_LATE_BB in U.basketball_totals("women")) is late


def ec(*picks):
    return lambda path, start: {"cups": {"UECL": {"name": "Conference League", "picks": list(picks)}}}


def test_conference_league_record_with_late_picks_gets_the_pill(monkeypatch):
    monkeypatch.setattr(U, "js_object", ec({"r": "W", "po": 0.5, "before": False}, {"r": None, "before": True}))
    assert U.conference_league() == ["Record 1–0 · n=1", "ROI +50.0%", "1 open pick", LOGGED]


def test_conference_league_record_logged_before_kick_off_has_no_pill(monkeypatch):
    monkeypatch.setattr(U, "js_object", ec({"r": "L", "po": -1, "before": True}))
    assert LOGGED not in U.conference_league()


def test_open_picks_card_counts_conference_league(monkeypatch):
    cups = {"cups": {"UECL": {"picks": [{"r": None}, {"r": None}, {"r": "W"}]}}}
    monkeypatch.setattr(U, "js_object", lambda path, start: cups if "conference-league" in path else {})
    monkeypatch.setattr(U, "page_data", lambda *a: {"sig": {"signals": []}})
    assert U.open_picks_counts()["Conference League"] == 2
    assert U.open_picks() == ["2 open picks", "Conference League 2"]
