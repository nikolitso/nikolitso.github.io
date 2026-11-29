"""Cards and Referees: settle the domestic leagues' games (user, 29 Nov 2026: "Yes, start PR 1").

Reads _leagues/raw (scripts/leagues_refresh.py) and settles every card with the UEFA section's one rule,
build_uefa_referees.card_status(): yellow 1, red 2, a second yellow only as its red, players on the pitch only, the 90
minutes plus stoppage time and the half-time break only. Nothing is published yet; it writes, one row per line:

- _leagues/card_ledger.json   every card event as recorded and how it settles (the same shape as the UEFA ledger);
- _leagues/games.json         per played game with a referee: league, season, teams, referee, settled cards, fouls;
- _leagues/integrity.json     coverage per league-season and the checks below.

Exit code 1 only if the ledger and the settled game totals disagree.

    python scripts/leagues_data.py
"""
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_uefa_referees as b  # noqa: E402

DIR = ROOT / "_leagues"
RAW = DIR / "raw"
NAMES = {"PL": "Premier League", "LL": "LaLiga", "SA": "Serie A", "BL": "Bundesliga"}


def games(matches):
    out = {}
    for m in sorted(matches, key=lambda m: (b.day(m), m.get("time") or "", m["id"])):
        ref = b.main_ref(m)
        if m.get("status") != "Played" or not ref:
            continue
        r = b.settle(m)
        ft = (m.get("scores") or {}).get("ft") or {}
        out[m["id"]] = {"league": m["comp"], "season": m["season"], "date": b.day(m), "time": m.get("time"), "week": m.get("week"),
                        "home": m["home"]["id"], "home_name": m["home"].get("name"), "away": m["away"]["id"], "away_name": m["away"].get("name"),
                        "score": [ft.get("home"), ft.get("away")], "ref": ref["id"], "ref_name": ref["name"],
                        "units": [r["pts"]["h"], r["pts"]["a"]], "yc": [r["yc"]["h"], r["yc"]["a"]], "rc": [r["rc"]["h"], r["rc"]["a"]],
                        "halves": r["half"], "fouls": [r["fouls"]["h"], r["fouls"]["a"]], "left_out": len(r["excluded"]),
                        "extra_time_units": r["extra_time"], "unchecked": r["unchecked"]}
    return out


def raw_versions():
    out = defaultdict(list)
    for f in sorted(RAW.glob("*.json")):
        for block in json.loads(f.read_text(encoding="utf-8")).get("files", []):
            for m in block.get("matches") or []:
                if m and m.get("id"):
                    out[m["id"]].append((f.name, m))
    return out


def main():
    DIR.mkdir(exist_ok=True)
    ms = b.load(RAW)
    led = b.ledger(ms)
    gs = games(ms)
    b.write_json(DIR / "card_ledger.json", led)
    b.write_json(DIR / "games.json", gs)

    # coverage per league-season
    cov = {}
    for m in ms:
        k = f'{m["comp"]}_{m["season"]}'
        c = cov.setdefault(k, Counter())
        c["fixtures"] += 1
        st = m.get("status")
        c["played" if st == "Played" else "to play" if st in ("Fixture", "Playing") else "other status"] += 1
        if st == "Played":
            c["with referee"] += bool(b.main_ref(m))
            c["line-ups"] += bool(m.get("teams"))
            c["fouls both teams"] += all((t or {}).get("fouls") is not None for t in (m.get("teams") or {}).values()) and len(m.get("teams") or {}) == 2
            c["final whistle time"] += any(p.get("id") == 2 and p.get("end") for p in m.get("period_times") or [])
    checks = {}
    # 1. the ledger and the settled totals agree, game by game
    units = defaultdict(int)
    for x in led:
        units[x["match"]] += x["units"]
    bad = [mid for mid, g in gs.items() if sum(g["units"]) != units.get(mid, 0)]
    checks["ledger v settled totals"] = {"count": len(bad), "examples": bad[:10]}
    # 2. the same fixture twice in a league-season
    fx = Counter((g["league"], g["season"], g["home"], g["away"]) for g in gs.values())
    checks["duplicate fixtures"] = {"count": sum(1 for v in fx.values() if v > 1), "examples": [list(k) for k, v in fx.items() if v > 1][:10]}
    # 3. copies of a game that disagree on its cards (a correction at the source; the newest copy is used)
    conflicts = [mid for mid, vs in raw_versions().items() if len({json.dumps(m.get("cards"), sort_keys=True) for _, m in vs if m.get("status") == "Played"}) > 1]
    checks["copies disagreeing on cards"] = {"count": len(conflicts), "examples": conflicts[:10]}
    # 4. data-quality flags and exclusions in the ledger
    checks["flags"] = dict(Counter(f for x in led for f in x["flags"]))
    checks["left out"] = dict(Counter(x["excluded"] for x in led if x["excluded"]))
    out = {"built": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "games": len(gs), "cards": len(led),
           "counted": sum(x["eligible"] for x in led), "referees": len({g["ref"] for g in gs.values()}),
           "coverage": {k: dict(cov[k]) for k in sorted(cov)}, "checks": checks}
    (DIR / "integrity.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")

    print(f'{len(gs):,} played league games with a referee, {out["referees"]} referees, {len(led):,} card events ({out["counted"]:,} count)')
    for k in sorted(cov):
        c = cov[k]
        print(f'  {NAMES[k.split("_")[0]]:15} {k.split("_")[1]}: {c["played"]:>3} played of {c["fixtures"]}, referee {c["with referee"]}, '
              f'line-ups {c["line-ups"]}, fouls {c["fouls both teams"]}, whistle {c["final whistle time"]}'
              + (f', other status {c["other status"]}' if c["other status"] else ""))
    for k, v in checks.items():
        print(f"  {k}: {v if k in ('flags', 'left out') else v['count']}")
    if bad:
        sys.exit("the card ledger and the settled totals disagree")


if __name__ == "__main__":
    main()
