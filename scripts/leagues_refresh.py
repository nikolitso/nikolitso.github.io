"""Cards and Referees: the domestic leagues' data (user, 29 Nov 2026: "Yes, start PR 1").

The Premier League, LaLiga, Serie A and Bundesliga, read from the same match feed and with the same collector as the
UEFA games (scripts/uefa_referees_collect.js through scripts/uefa_refresh.py). Kept apart from the UEFA data, in
_leagues/, so nothing on the UEFA pages changes:

- the current season of all four leagues -> _leagues/raw/leagues_live.json, written only when a match changed;
- finished seasons, once (--backfill) -> _leagues/raw/<LEAGUE>_<season>.json, never overwritten; seasons before
  2024-25 go to _leagues/history/ instead (research only, read by no page);
- _leagues/appointments.json, the same appointment log as the UEFA one: when each referee was first seen named.

Season ids come from the feed's own season calendar, so a new season needs no change here. The feed key comes from the
OPTA_KEY environment variable (a repository secret on Actions), never from this repo.

    OPTA_KEY=... python scripts/leagues_refresh.py                       # the current season
    OPTA_KEY=... python scripts/leagues_refresh.py --backfill PL_2024-25,PL_2025-26
"""
import datetime as dt
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import uefa_refresh as u  # noqa: E402

DIR = ROOT / "_leagues"
RAW = DIR / "raw"
LIVE = RAW / "leagues_live.json"
LOG = DIR / "appointments.json"
# seasons before the pages' first season go to _leagues/history/, which no page or league file reads: research only
# (roadmap Step 9, 29 Nov 2026: season-to-season persistence needs more seasons than the pages show)
HISTORY = DIR / "history"
PAGES_FROM = "2024-25"
# league code -> (name, the feed's competition id)
LEAGUES = {"PL": ("Premier League", "2kwbbcootiqqgmrzs6o5inle5"), "LL": ("LaLiga", "34pl8szyvrbwcmfkuocjm3r6t"),
           "SA": ("Serie A", "1r097lpxe0xn03ihb7wi98kao"), "BL": ("Bundesliga", "6by3h89i2eykc341oz7lv1ddd")}


def tmcl(tags):
    return [[t.split("_")[0], t.split("_")[1], None, LEAGUES[t.split("_")[0]][1]] for t in tags]


def check(data, tags):
    files = data.get("files", [])
    n = sum(len(f.get("matches") or []) for f in files)
    short = [f'{f["comp"]}_{f["season"]}' for f in files if len(f.get("matches") or []) < (306 if f["comp"] == "BL" else 380)]
    if len(files) != len(tags) or not n or short:
        sys.exit(f"incomplete collection: {len(files)} of {len(tags)} league-seasons, {n} matches, short: {short}")
    return n


def backfill(key, tags):
    for t in tags:                       # one league-season per file and per run: a whole season is ~380 games
        folder = RAW if t.split("_")[1] >= PAGES_FROM else HISTORY
        folder.mkdir(parents=True, exist_ok=True)
        out = folder / f"{t}.json"
        if out.exists():
            print(f"{out.relative_to(ROOT)} exists: kept (never overwritten)")
            continue
        data = u.collect(key, [t], tmcl([t]))
        n = check(data, [t])
        out.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8", newline="\n")
        print(f"{n} matches of {t} saved to {out.relative_to(ROOT)}")


def main():
    key = os.environ.get("OPTA_KEY")
    if not key:
        sys.exit("OPTA_KEY is not set")
    RAW.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc)
    if "--backfill" in sys.argv:
        return backfill(key, sys.argv[sys.argv.index("--backfill") + 1].split(","))
    tags = [f"{c}_{u.season(now)}" for c in LEAGUES]
    data = u.collect(key, tags, tmcl(tags))
    n = check(data, tags)
    old = json.loads(LIVE.read_text(encoding="utf-8")) if LIVE.exists() else None
    if old is None or u.strip(old) != u.strip(data):
        LIVE.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8", newline="\n")
        print(f"{n} matches of {', '.join(tags)}: changes saved to {LIVE.relative_to(ROOT)}")
    else:
        print(f"{n} matches of {', '.join(tags)}: no change")
    new, changed = u.update_log(data, now, LOG)
    print(f"appointment log: {new} new, {changed} changed referees")


if __name__ == "__main__":
    main()
