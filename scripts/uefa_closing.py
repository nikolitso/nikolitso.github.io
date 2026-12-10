"""The last market chances before each UEFA kick-off (owner, 10 Dec 2026: "add the price reading before each kick-off").

cards-referees.yml reads the prices about every three hours, so a game's last reading could miss the final move. This waits
for every Champions League, Europa League and Conference League kick-off of the next hour or so, reads the prices five
minutes before it and keeps them in _uefa/market_close.json, keyed by match id: the margin-free chances, the time read and the
margin. A file of its own, written by this job only, so a slower refresh can never put an older price back.
The reader is the private repo's upcoming_odds.py; no bookmaker is named and no raw price is stored here.

    python scripts/uefa_closing.py <folder of the private reader>            # wait and read (uefa-closing.yml, every hour)
    python scripts/uefa_closing.py --due                                     # prints the kick-offs ahead, or nothing
    python scripts/uefa_closing.py <folder of the private reader> --test     # read once now, save nothing
"""
import importlib
import json
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_uefa_referees as b  # noqa: E402

OUT = b.ROOT / "_uefa" / "market_close.json"
COMPS = ("UCL", "UEL", "UECL")
AHEAD = timedelta(minutes=70)        # one run an hour, with ten minutes to spare for a late start
BEFORE = timedelta(minutes=5)        # read this long before kick-off
TRIES = 3                            # a failed or incomplete read is tried again a minute later


def utcnow():
    return datetime.now(timezone.utc)


def slots(matches, now):
    """{kick-off: ids} of the games starting in the window, soonest first. Midnight is the feed's "no time yet"."""
    out = {}
    for m in matches:
        ko = b.kickoff(m)
        if m.get("comp") in COMPS and m.get("status") == "Fixture" and ko and (ko.hour or ko.minute) and now < ko <= now + AHEAD:
            out.setdefault(ko, set()).add(m["id"])
    return dict(sorted(out.items()))


def keep(store, read, ids, ko):
    """The store with the readings of these games added: only those read before kick-off, and never an older one."""
    new = dict(store)
    for i in ids & set(read):
        x = read[i]
        if when(x) < ko and (i not in store or when(store[i]) < when(x)):
            new[i] = {"p": x["p"], "read": x["read"], "overround": x["overround"]}
    return new


def when(x):
    return datetime.fromisoformat(x["read"].replace("Z", "+00:00"))


def reader(folder):
    """The private reader as a function: competitions -> {match id: reading}."""
    sys.argv = [sys.argv[0], str(b.ROOT)]                         # it takes the site folder from its first argument
    sys.path.insert(0, str(Path(folder).resolve()))
    mod = importlib.import_module("upcoming_odds")

    def read(comps):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "read.json"
            mod.update("UEFA", {k: v for k, v in mod.TOURNAMENTS.items() if v in comps}, None, out)
            return json.loads(out.read_text(encoding="utf-8"))
    return read


def run(matches, read, store, now=utcnow, sleep=time.sleep):
    """Reads before every kick-off ahead and returns the new store."""
    comp = {m["id"]: m["comp"] for m in matches if m.get("id")}
    for ko, ids in slots(matches, now()).items():
        wait = (ko - BEFORE - now()).total_seconds()
        if wait > 0:
            print(f"{len(ids)} games at {ko:%H:%M} UTC: waiting {wait / 60:.0f} minutes", flush=True)
            sleep(wait)
        left = set(ids)
        for n in range(TRIES):
            if n:
                sleep(60)
            if now() >= ko:
                break
            try:
                got = keep(store, read({comp[i] for i in left}), left, ko)
            except Exception as e:                                # the feed not answering: try again while there is time
                print(f"not read: {type(e).__name__}: {e}", flush=True)
                continue
            left -= {i for i in left if got.get(i) != store.get(i)}
            store = got
            if not left:
                break
        print(f"{ko:%H:%M} UTC: {len(ids) - len(left)} of {len(ids)} games read", flush=True)
    return store


def main():
    matches = b.load()
    if "--due" in sys.argv:
        print(" ".join(f"{k:%H:%M}" for k in slots(matches, utcnow())))
        return
    test, read = "--test" in sys.argv, reader(sys.argv[1])
    if test:
        got = read(COMPS)
        print(f"test: {len(got)} games read, nothing saved")
        return
    store = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    new = run(matches, read, store)
    if new != store:
        OUT.write_text(json.dumps(new, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
