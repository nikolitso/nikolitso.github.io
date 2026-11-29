"""Market chances for the domestic league games (user, 29 Nov 2026: "Yes, start PR 1").

Reads a folder of collected match-odds files (one CSV per league-season, kept outside this public repo), matches each
row to a feed game in _leagues/raw by league, date, final score and team names, takes the average closing home/draw/away
odds (the average pre-match odds where a closing average is missing), removes the bookmaker margin in proportion and
writes only the fair chances to _leagues/market.json, keyed by match id. No prices and no bookmaker or source names are
stored here.

The same files carry each game's yellow and red cards, a second, independent count: _leagues/crosscheck.json says how
often it agrees with the feed's raw card events (counts only, no source named).

    python scripts/leagues_market_match.py <folder of collected odds files>
"""
import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_uefa_referees as b  # noqa: E402
import uefa_market_match as um  # noqa: E402

DIR = ROOT / "_leagues"
DIV = {"E0": "PL", "SP1": "LL", "I1": "SA", "D1": "BL"}
# short names in the odds files -> the feed's names (only where the plain similarity test fails)
um.ALIAS.update({"man united": "manchester united", "nott m forest": "nottingham forest", "wolves": "wolverhampton wanderers",
                 "sheffield united": "sheffield united", "ath bilbao": "athletic club", "ath madrid": "atletico madrid",
                 "sociedad": "real sociedad", "vallecano": "rayo vallecano", "espanol": "espanyol", "betis": "real betis",
                 "celta": "celta vigo", "alaves": "deportivo alaves", "m gladbach": "borussia monchengladbach",
                 "ein frankfurt": "eintracht frankfurt", "fc koln": "koln", "leverkusen": "bayer leverkusen",
                 "dortmund": "borussia dortmund", "st pauli": "st pauli", "milan": "ac milan", "inter": "internazionale"})


def rows(folder):
    out = []
    for f in sorted(Path(folder).glob("*.csv")):
        with f.open(encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                lg = DIV.get(r.get("Div"))
                if not lg or not r.get("HomeTeam"):
                    continue
                odds = None
                # closing average; else the pre-closing average; else (2018-19 files) the older average columns
                for cols in (("AvgCH", "AvgCD", "AvgCA"), ("AvgH", "AvgD", "AvgA"), ("BbAvH", "BbAvD", "BbAvA")):
                    try:
                        odds = [float(r[c]) for c in cols]
                        break
                    except (KeyError, ValueError, TypeError):
                        continue
                try:
                    d = datetime.strptime(r["Date"], "%d/%m/%Y").date()
                    hs, as_ = int(r["FTHG"]), int(r["FTAG"])
                except (KeyError, ValueError):
                    continue
                cards = None
                try:
                    cards = [int(r[c]) for c in ("HY", "AY", "HR", "AR")]
                except (KeyError, ValueError, TypeError):
                    pass
                out.append({"lg": lg, "d": d, "home": r["HomeTeam"], "away": r["AwayTeam"], "hs": hs, "as": as_,
                            "odds": odds, "cards": cards})
    return out


def raw_cards(m):
    """The feed's raw card events by side, players only, normal time: [home yellows, away yellows, home reds, away reds],
    a second yellow counted as a yellow and a red, as the odds files count it."""
    side = {m["home"]["id"]: 0, m["away"]["id"]: 1}
    y, r = [0, 0], [0, 0]
    for c in m.get("cards") or []:
        s = side.get(c.get("contestantId"))
        if s is None or not c.get("playerId") or c.get("periodId") not in b.NORMAL_TIME:
            continue
        if c.get("type") == "YC":
            y[s] += 1
        elif c.get("type") == "Y2C":
            y[s] += 1
            r[s] += 1
        elif c.get("type") == "RC":
            r[s] += 1
    return y + r


def main(folder):
    by = defaultdict(list)
    for g in rows(folder):
        by[(g["lg"], g["d"])].append(g)
    matches = [m for m in b.load(DIR / "raw") if m.get("status") == "Played"]
    out, unmatched, used, xc = {}, [], set(), Counter()
    diffs = Counter()
    for m in matches:
        d = date.fromisoformat(b.day(m))
        hs, as_ = um.total(m)
        best, best_s = None, 0.0
        for dd in (d, d - timedelta(days=1), d + timedelta(days=1)):
            for g in by.get((m["comp"], dd), []):
                if id(g) in used:
                    continue
                s = min(um.sim(g["home"], m["home"]), um.sim(g["away"], m["away"]))
                if (g["hs"], g["as"]) == (hs, as_):
                    s += .25
                if dd != d:
                    s -= .1
                if s > best_s:
                    best, best_s = g, s
        if not best or best_s < .75:
            unmatched.append(f'{b.day(m)} {m["comp"]} {m["home"]["name"]} - {m["away"]["name"]} {hs}-{as_}'
                             + (f' | best: {best["home"]} - {best["away"]} ({best_s:.2f})' if best else ""))
            continue
        used.add(id(best))
        if best["odds"]:
            inv = [1 / o for o in best["odds"]]
            out[m["id"]] = [round(x / sum(inv), 4) for x in inv]
        if best["cards"]:
            mine = raw_cards(m)
            xc["games"] += 1
            xc["all four counts agree"] += mine == best["cards"]
            xc["yellows agree"] += mine[:2] == best["cards"][:2]
            xc["reds agree"] += mine[2:] == best["cards"][2:]
            if mine != best["cards"]:
                diffs[m["comp"]] += 1
    b.write_json(DIR / "market.json", dict(sorted(out.items())))
    cross = {"games compared": xc["games"], "all four counts agree": xc["all four counts agree"],
             "yellows agree": xc["yellows agree"], "reds agree": xc["reds agree"], "games differing, by league": dict(diffs)}
    (DIR / "crosscheck.json").write_text(json.dumps(cross, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(out)} of {len(matches)} played games have market chances; {len(unmatched)} unmatched")
    for u in unmatched[:30]:
        print("  ", u)
    print("card cross-check:", cross)


if __name__ == "__main__":
    main(sys.argv[1])
