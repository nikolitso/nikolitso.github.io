"""Conference League backtest over every past season (owner, 11 Dec 2026: "I also want a Backtest for all seasons, this is
the most important part").

Reads _uefa/uecl_history.json (2021-22 to 2025-26, main competition: opening and closing chances without the margin and
the 90-minute result of each game; a fixed history) and writes football/conference-league/backtest.js (window.BT).

Each season is replayed week by week. A game's model uses only the closing prices of the season's earlier weeks, exactly
as the live page does: least-squares ratings on the goal margins in those prices, with home advantage, from
uecl_ratings.MIN_ROUNDS weeks on. Until 2023-24 the group stage has eight groups that never meet, so each connected set of
teams is rated on its own (ratings adding up to zero within it) and only games inside one set are scored. The pick rule is
the live one at the best opening price (owner, 11 Dec 2026: "use the best opening price"): the favourite at the opening
price, the best of the three books' opening odds under MAX_ODDS, and EDGE or more edge at those odds, once both teams
have played PICK_GAMES games of the season (owner, 11 Dec 2026). A pick is settled on
the 90-minute score (a draw loses) at those best opening odds and at the closing price with MARGIN (the best-price margin)
put back, as the live test does; equal stakes.

    python scripts/uecl_backtest.py      # rerun only if the history file or the pick rule changes
"""
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from math import log
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import uecl_ratings as u

ROOT = Path(__file__).resolve().parent.parent
HIST = ROOT / "_uefa" / "uecl_history.json"
OUT = ROOT / "football" / "conference-league" / "backtest.js"
Y = {"H": 0, "D": 1, "A": 2}


def prepare(g):
    """The game with the goal margin and total of its closing price."""
    h, a = u.goals(g["c"])
    return dict(g, home=g["n"], s=h - a, t=h + a, wk=date.fromisoformat(g["d"]).isocalendar()[:2])


def fit_sets(past):
    """Ratings and home advantage from earlier games, each connected set of teams adding up to zero; and the set of each
    team. None if the games cannot be fitted."""
    teams = sorted({g[k] for g in past for k in "ha"})
    ix = {t: k for k, t in enumerate(teams)}
    par = list(range(len(teams)))

    def root(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for g in past:
        par[root(ix[g["h"]])] = root(ix[g["a"]])
    sets = defaultdict(list)
    for t in teams:
        sets[root(ix[t])].append(ix[t])
    rows = []
    for members in sets.values():
        row = np.zeros(len(ix) + 1)
        row[members] = 1
        rows.append(row)
    x = np.vstack([u.design(past, ix)] + rows)
    if np.linalg.matrix_rank(x) < len(ix) + 1:
        return None
    beta = np.linalg.lstsq(x, np.r_[[g["s"] for g in past], np.zeros(len(rows))], rcond=None)[0]
    return ix, beta, {t: root(ix[t]) for t in teams}


def replay(games):
    """(scored games, picks): every game the model can rate from earlier weeks, and the rule's picks among them."""
    scored, picks = [], []
    by = defaultdict(list)
    for g in games:
        by[g["s"]].append(prepare(g))
    for season, gs in sorted(by.items()):
        weeks = sorted({g["wk"] for g in gs})
        rounds = [[g for g in gs if g["wk"] == w] for w in weeks]
        for i in range(u.MIN_ROUNDS, len(rounds)):
            past = [g for r in rounds[:i] for g in r]
            fitted = fit_sets(past)
            if fitted is None:
                continue
            ix, beta, group = fitted
            tot = u.fit_totals(past)
            played = Counter(g[k] for g in past for k in "ha")
            for g in rounds[i]:
                if g["h"] not in ix or g["a"] not in ix or group[g["h"]] != group[g["a"]]:
                    continue
                fair = u.own_chances(g, ix, beta, tot)[0]
                y = Y[g["r"]]
                row = {"season": season, "model": log(fair[y]), "close": log(g["c"][y])}
                if g["o"]:
                    row["open"] = log(g["o"][y])
                scored.append(row)
                if not g["o"] or min(played[g["h"]], played[g["a"]]) < u.PICK_GAMES:   # the live rule's four games
                    continue
                q, c, best = np.array(g["o"]), np.array(g["c"]), g["b"]
                for k, side in ((0, "1"), (2, "2")):
                    po = float(best[k])
                    cand = {"fav": bool(q[k] > q[2 - k]), "e": float(fair[k]) * po - 1}
                    if not (cand["fav"] and cand["e"] >= u.EDGE and po < u.MAX_ODDS):
                        continue
                    won = y == k
                    pc = 1 / (c[k] * u.MARGIN)
                    picks.append({"season": season, "d": g["d"], "st": g["st"], "h": g["h"], "a": g["a"], "side": side,
                                  "model": round(1 / float(fair[k]), 2), "open": round(po, 2), "close": round(pc, 2),
                                  "e": round(cand["e"], 4), "clv": round(float(c[k] / q[k] - 1), 4), "sc": g["sc"],
                                  "r": "W" if won else "L", "po": round(po - 1 if won else -1, 3),
                                  "pc": round(pc - 1 if won else -1, 3)})
    return scored, picks


def summary(name, picks, scored):
    """One row of the season table: picks, record, ROI at both prices, CLV, and log loss of model, opening and closing."""
    row = {"n": name, "bets": len(picks), "w": sum(p["r"] == "W" for p in picks)}
    if picks:
        po = np.array([p["po"] for p in picks])
        row.update(roi_o=round(float(po.mean()), 4), roi_c=round(float(np.mean([p["pc"] for p in picks])), 4),
                   se=round(float(po.std(ddof=1) / np.sqrt(len(po))), 4) if len(po) > 1 else None,
                   clv=round(float(np.mean([p["clv"] for p in picks])), 4))
    both = [s for s in scored if "open" in s]
    if both:
        d = np.array([s["model"] - s["open"] for s in both])
        row.update(games=len(both), ll_m=round(-float(np.mean([s["model"] for s in both])), 4),
                   ll_o=round(-float(np.mean([s["open"] for s in both])), 4),
                   ll_c=round(-float(np.mean([s["close"] for s in both])), 4),
                   diff=round(float(d.mean()), 4), dse=round(float(d.std(ddof=1) / np.sqrt(len(d))), 4))
    return row


def main():
    games = json.loads(HIST.read_text(encoding="utf-8"))["games"]
    scored, picks = replay(games)
    seasons = sorted({g["s"] for g in games})
    rows = [summary(s, [p for p in picks if p["season"] == s], [x for x in scored if x["season"] == s]) for s in seasons]
    out = {"edge": u.EDGE, "max": u.MAX_ODDS, "margin": u.MARGIN, "start": u.PICK_GAMES, "first": seasons[0], "last": seasons[-1],
           "all": summary("All seasons", picks, scored), "seasons": rows, "picks": picks}
    OUT.write_text("window.BT=" + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8",
                   newline="\n")
    a = out["all"]
    print(f'{a["games"]} games scored, {a["bets"]} picks, record {a["w"]}-{a["bets"] - a["w"]}, ROI {a["roi_o"]:+.1%} at '
          f'opening (se {a["se"]:.1%}), {a["roi_c"]:+.1%} at closing, CLV {a["clv"]:+.1%}; log loss model {a["ll_m"]}, '
          f'opening {a["ll_o"]}, closing {a["ll_c"]}')
    for r in rows:
        print(" ", r["n"], r["bets"], r.get("roi_o"), r.get("clv"), r.get("ll_m"), r.get("ll_o"))


if __name__ == "__main__":
    main()
