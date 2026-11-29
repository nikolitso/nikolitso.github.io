"""Cards and Referees: data integrity checks (Phase 1, 29 Nov 2026).

Run after every build by .github/workflows/cards-referees.yml. Writes _uefa/integrity.json (counts and examples per
check) and prints a summary. It reports and never deletes or changes data; exit code 1 only for a settlement mismatch
between the card ledger and the settled totals, which would mean the published numbers are wrong.

    python scripts/uefa_integrity.py
"""
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_uefa_referees as b  # noqa: E402

OUT = ROOT / "_uefa" / "integrity.json"
KNOWN_STAGES = {"League Stage", "Final", *b.KO_STAGES} | {"Preliminary Round", "Preliminary round", "Qualifying Round Preliminary"}


def raw_versions():
    """Every copy of every match across the raw files, for conflicting-record checks."""
    out = defaultdict(list)
    for f in sorted(b.RAW.glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        for block in d.get("files", [d]):
            for m in block.get("matches") or []:
                if m and m.get("id"):
                    out[m["id"]].append((f.name, block.get("fetched") or "", m))
    return out


def main():
    ms = b.load()
    rows = b.build_rows(ms)
    played = [m for m in ms if m.get("status") == "Played"]
    checks = {}

    def check(name, items, limit=10):
        items = list(items)
        checks[name] = {"count": len(items), "examples": items[:limit]}

    key = Counter((b.day(m), m["home"]["id"], m["away"]["id"]) for m in ms if m.get("home") and m.get("away"))
    check("duplicate matches (same date and teams, two ids)", [list(k) for k, v in key.items() if v > 1])
    dup = []
    for m in played:
        c = Counter((x.get("playerId") or x.get("teamOfficialId"), x.get("type"), x.get("timestamp")) for x in m.get("cards") or [])
        dup += [[m["id"], *k] for k, v in c.items() if v > 1]
    check("duplicate card events", dup)
    check("played games without a main referee", [m["id"] for m in played if not b.main_ref(m)])
    names = defaultdict(set)
    ids = defaultdict(set)
    for m in ms:
        for o in m.get("officials") or []:
            if o.get("type") == "Main" and o.get("id"):
                names[o["id"]].add(o.get("name"))
                ids[o.get("name")].add(o["id"])
    check("referee id with more than one name", [[k, sorted(v)] for k, v in names.items() if len(v) > 1])
    check("referee name with more than one id", [[k, sorted(v)] for k, v in ids.items() if len(v) > 1])
    check("unknown competition", sorted({m.get("comp") for m in ms} - set(b.MAIN)))
    check("unknown stage (classified as a knockout default)", sorted({m.get("stage") for m in ms
                                                                     if m.get("stage") not in KNOWN_STAGES and not b.is_qualifying(m.get("stage"))}))
    ties = defaultdict(list)
    for m in ms:
        if m.get("stage") not in ("League Stage", "Final") and m.get("home") and m.get("away"):
            ties[(m["comp"], m["season"], m.get("stage"), frozenset((m["home"]["id"], m["away"]["id"])))].append(m["id"])
    check("knockout ties without exactly two legs", [v for v in ties.values() if len(v) != 2])
    led = b.ledger(ms)
    units = defaultdict(int)
    for x in led:
        units[x["match"]] += x["units"]
    mismatch = [[r["id"], r["pts"], units.get(r["id"], 0)] for r in rows if r["pts"] != units.get(r["id"], 0)]
    check("settlement: ledger units differ from the settled total", mismatch)
    bad_p = []
    for r in rows:
        if r["mk"]:
            p = r["mk"]
            if any(not (0 < x < 1) for x in p) or abs(sum(p) - 1) > .01:
                bad_p.append([r["id"], p])
    check("implausible market chances (outside 0-1 or not summing to 1)", bad_p)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    check("settled games dated in the future", [r["id"] for r in rows if r["date"] > today])
    conflicts = []
    for mid, vs in raw_versions().items():
        played_vs = [(f, t, m) for f, t, m in vs if m.get("status") == "Played"]
        sig = {(len(m.get("cards") or []), json.dumps((m.get("scores") or {}).get("ft"), sort_keys=True)) for _, _, m in played_vs}
        if len(sig) > 1:
            conflicts.append([mid, [[f, t, len(m.get("cards") or []), (m.get("scores") or {}).get("ft")] for f, t, m in played_vs]])
    check("raw copies that disagree (cards or score; the latest copy is used)", conflicts, 5)
    flags = Counter(f for x in led for f in x["flags"])
    report = {"checked_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "matches": len(ms), "settled": len(rows),
              "card_events": len(led), "flags": dict(flags), "checks": checks}
    text = json.dumps(report, ensure_ascii=False, indent=1) + "\n"
    old = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
    if old.split('"matches"', 1)[-1] != text.split('"matches"', 1)[-1]:      # rewrite only when a result changed
        OUT.write_text(text, encoding="utf-8", newline="\n")
    for k, v in checks.items():
        print(f"{'OK  ' if not v['count'] else 'FLAG'} {k}: {v['count']}")
    if mismatch:
        sys.exit("settlement mismatch between the card ledger and the settled totals")


if __name__ == "__main__":
    main()
