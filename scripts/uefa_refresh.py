"""Cards and Referees: automatic refresh of the current season (CR-05, 28 Nov 2026; user: "Build it").

Runs scripts/uefa_referees_collect.js in a headless browser on the scoreboard site, the same way a person runs it in
Chrome, for the current season of the Champions League, Europa League and Conference League (qualifying included), then:

1. writes _uefa/raw/uefa_opta_live.json, but only when a match changed (collection times aside), so unchanged runs
   commit nothing; earlier seasons stay in their own files and the builder lets the newest collection win per match;
2. updates _uefa/appointments.json, the appointment log: for every game the first time a referee was seen named for it,
   and every change after that. Times are when THIS collector first saw the name (it runs every few hours), not UEFA's
   announcement time. Games that already had a referee on the log's very first run are marked first_run.

The feed key comes from the OPTA_KEY environment variable (a repository secret on Actions), never from this repo.

    OPTA_KEY=... python scripts/uefa_refresh.py           # then the builder, as in .github/workflows/cards-referees.yml
"""
import datetime as dt
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "_uefa" / "raw"
LIVE = RAW / "uefa_opta_live.json"
LOG = ROOT / "_uefa" / "appointments.json"
COLLECTOR = ROOT / "scripts" / "uefa_referees_collect.js"
COMPS = ("UCL", "UEL", "UECL")


def season(now):
    y = now.year if now.month >= 7 else now.year - 1
    return f"{y}-{(y + 1) % 100:02d}"


def collect(key, tags, tmcl=None):
    """tmcl: [[comp, season, feed season id or None, feed competition id], ...] to collect instead of the collector's UEFA
    list (the domestic leagues); a None id is looked up in the feed's season calendar."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        ctx = b.new_context(accept_downloads=True, user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                                              "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")
        page = ctx.new_page()
        page.goto("https://www.scoresway.com/en_GB/soccer/", wait_until="domcontentloaded", timeout=90000)
        if tmcl and any(t[2] is None for t in tmcl):
            # a season the list does not know yet (a new season each summer): its id from the feed's season calendar
            found = page.evaluate("""async ([k, comps]) => { const out = {};
                for (const c of comps) { const r = await fetch(`https://api.performfeeds.com/soccerdata/tournamentcalendar/${k}?comp=${c}&_fmt=json&_rt=c`);
                  if (r.ok) for (const t of ((await r.json()).competition || [])[0]?.tournamentCalendar || []) out[c + ' ' + t.name] = t.id; }
                return out; }""", [key, sorted({t[3] for t in tmcl if t[2] is None})])
            tmcl = [[c, s, i or found.get(f"{cid} {s[:4]}/{int(s[:4]) + 1}"), cid] for c, s, i, cid in tmcl]
            missing = [f"{c}_{s}" for c, s, i, _ in tmcl if not i]
            if missing:
                raise SystemExit(f"no feed season id for {missing}")
            tmcl = [t[:3] for t in tmcl]
        page.evaluate("([k, only, tm]) => { window.OPTA_KEY = k; window.UEFA_ONLY = only; window.UEFA_STAGES = 'all';"
                      " if (tm) window.CR_TMCL = tm; }", [key, tags, tmcl])
        with page.expect_download(timeout=900000) as dl:
            # the collector is a self-running script; run it as a function body (it starts and returns at once)
            page.evaluate("() => {\n" + COLLECTOR.read_text(encoding="utf-8") + "\n}")
        errors = page.evaluate("window.UEFA_PROGRESS && window.UEFA_PROGRESS.errors")
        data = json.loads(Path(dl.value.path()).read_text(encoding="utf-8"))
        b.close()
    if errors:
        raise SystemExit(f"collector errors: {errors}")
    return data


def strip(data):
    """The content to compare: everything but the collection times."""
    return [{k: v for k, v in f.items() if k != "fetched"} for f in data.get("files", [])]


def main_ref(m):
    return next((o for o in m.get("officials") or [] if o.get("type") == "Main"), None)


def update_log(data, now, log_path=None):
    LOG = log_path or globals()["LOG"]
    stamp = now.strftime("%Y-%m-%dT%H:%MZ")
    first_run = not LOG.exists()            # the log file itself marks when logging began
    log = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else {}
    new, changed = 0, 0
    for f in data.get("files", []):
        for m in f.get("matches") or []:
            ref = main_ref(m)
            if not ref or not m.get("id"):
                continue
            played = m.get("status") == "Played"
            e = log.get(m["id"])
            if e is None:
                if played:
                    continue            # only pre-match observations: a game first seen already played is not logged
                log[m["id"]] = {"comp": f["comp"], "date": m.get("date"), "home": (m.get("home") or {}).get("name"),
                                "away": (m.get("away") or {}).get("name"), "ref_id": ref["id"], "ref": ref["name"],
                                "first_seen_utc": stamp, "first_run": first_run,
                                "history": [{"ref_id": ref["id"], "ref": ref["name"], "seen_utc": stamp}]}
                new += 1
            elif e["ref_id"] != ref["id"]:
                e.update(ref_id=ref["id"], ref=ref["name"])
                e["history"].append({"ref_id": ref["id"], "ref": ref["name"], "seen_utc": stamp})
                changed += 1
    LOG.write_text(json.dumps(log, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8", newline="\n")
    return new, changed


def backfill(key, tags, now):
    """Collect whole past competition-seasons again into a new raw file (never overwriting an older one): the builder
    lets the newest copy of each match win, and uefa_integrity.py reports any copy that disagrees with an older one.
        python scripts/uefa_refresh.py --backfill UECL_2024-25,UECL_2025-26"""
    data = collect(key, tags)
    n = sum(len(f.get("matches") or []) for f in data.get("files", []))
    if len(data.get("files", [])) != len(tags) or not n:
        sys.exit(f"incomplete collection: {len(data.get('files', []))} of {len(tags)} competitions, {n} matches")
    out = LIVE.with_name(f"uefa_opta_backfill_{now.strftime('%Y-%m-%d')}.json")
    out.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8", newline="\n")
    print(f"{n} matches of {', '.join(tags)} saved to {out.relative_to(ROOT)}")


def main():
    key = os.environ.get("OPTA_KEY")
    if not key:
        sys.exit("OPTA_KEY is not set")
    now = dt.datetime.now(dt.timezone.utc)
    if "--backfill" in sys.argv:
        return backfill(key, sys.argv[sys.argv.index("--backfill") + 1].split(","), now)
    tags = [f"{c}_{season(now)}" for c in COMPS]
    data = collect(key, tags)
    n = sum(len(f.get("matches") or []) for f in data.get("files", []))
    if len(data.get("files", [])) != len(tags) or not n:
        sys.exit(f"incomplete collection: {len(data.get('files', []))} of {len(tags)} competitions, {n} matches")
    old = json.loads(LIVE.read_text(encoding="utf-8")) if LIVE.exists() else None
    if old is None or strip(old) != strip(data):
        LIVE.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8", newline="\n")
        print(f"{n} matches of {', '.join(tags)}: changes saved to {LIVE.relative_to(ROOT)}")
    else:
        print(f"{n} matches of {', '.join(tags)}: no change")
    new, changed = update_log(data, now)
    print(f"appointment log: {new} new, {changed} changed referees")


if __name__ == "__main__":
    main()
