"""Conference League backtest, the study for setting the pick rules (owner, 11 Dec 2026: "Let start from 2024-25 that the
League phase started. Let's have projection on all matches in Round 5,6 and then in the knockouts also. I want section per
odds range, per round, per edge, so that we decide what rules to set").

Reads _uefa/uecl_history.json (opening and closing chances without the margin, the best of three books' opening odds and
the 90-minute result of each game; a fixed history) and writes football/conference-league/backtest.js (window.BT).

Seasons from FIRST_SEASON, the league phase (the replay also handles the group-stage seasons 2021-22 to 2023-24, eight
groups of four, if FIRST_SEASON is set back). Each season is replayed week by week: a game's model uses only the closing
prices of the season's earlier weeks, exactly as the live page does (least-squares ratings on the goal margins in those
prices, with home advantage). A game is in the study once both teams have played uecl_ratings.PICK_GAMES games of the
season: matchdays 5 and 6 and every knockout game. The home win and the away win of every such game are bets (draws are never bet; owner, 11 Dec 2026) at the best
opening odds, with its edge (model chance x those odds - 1), settled on the 90-minute score at those odds and at the
closing price with MARGIN put back; equal stakes. The page splits the bets by odds range, round and edge, the study the
rules were set from. Each side also carries "rule": 1 when the live pick rule (uecl_ratings.qualifies, the same function the
live page uses) takes it, so the page replays that rule (owner, 16 Dec 2026: "This idea should be applied in back testing
also").

    python scripts/uecl_backtest.py      # rerun only if the history file changes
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
FIRST_SEASON = "2024-25"             # the first league-phase season (owner, 11 Dec 2026). Five seasons from 2021-22 were tested
                                     # on 16 Dec 2026 (rule +0.2% on the group-stage seasons); owner kept the last two seasons
TIES = ("Knockout play-off", "Round of 16", "Quarter-finals", "Semi-finals")
KO = tuple(f"{t} Leg {k}" for t in TIES for k in (1, 2)) + ("Final",)   # each leg on its own (owner, 11 Dec 2026)
ROUNDS = ("Matchday 5", "Matchday 6") + KO


def prepare(g):
    """The game with the goal margin and total of its closing price."""
    h, a = u.goals(g["c"]) if g["c"] else (None, None)          # a game with no prices on record counts only as played
    return dict(g, home=g["n"], s=h - a if g["c"] else None, t=h + a if g["c"] else None, wk=date.fromisoformat(g["d"]).isocalendar()[:2])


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


def round_names(gs):
    """The round of each week of a season: league-phase matchdays in order, then each leg of each knockout round."""
    n = Counter(g["wk"] for g in gs if g["st"] != "Play Offs")
    lp = sorted(w for w in n if n[w] >= 4)                  # a week of one or two moved games is not a matchday of its own
    ko = sorted({g["wk"] for g in gs if g["st"] == "Play Offs"})
    names = {w: f"Matchday {i + 1}" for i, w in enumerate(lp)}
    names.update({w: "Moved games" for w in n if n[w] < 4})   # Maccabi Tel Aviv v Zorya, 2023-24 matchday 3, played in November
    names.update({w: KO[min(i, len(KO) - 1)] for i, w in enumerate(ko)})   # one week per leg, the final last
    return names


def bet_price(best, q, k):
    """the price a bet on side k is settled at: the best of three books' opening odds (owner, 11 Dec 2026), unless together
    they carry no margin (1/home + 1/draw + 1/away under 1), so at least one is stale; then the game is priced as the live
    page prices it, the margin-free opening chance with MARGIN put back (audit, 21 Dec 2026: 23 of 162 games, 8 rule bets)."""
    if sum(1 / x for x in best) < 1:
        return round(1 / (q[k] * u.MARGIN), 2)          # as the live page shows it: two decimals
    return float(best[k])


def replay(games):
    """(games, sides): every game of the study with the model's chances, and every side of it as a bet."""
    rows, sides = [], []
    by = defaultdict(list)
    for g in games:
        if g["s"] >= FIRST_SEASON:
            by[g["s"]].append(prepare(g))
    for season, gs in sorted(by.items()):
        names = round_names(gs)
        weeks = sorted({g["wk"] for g in gs})
        rounds = [[g for g in gs if g["wk"] == w] for w in weeks]
        for i in range(u.MIN_ROUNDS, len(rounds)):
            played = Counter(g[k] for r in rounds[:i] for g in r for k in "ha")
            past = [g for r in rounds[:i] for g in r if g["c"]]
            fitted = fit_sets(past)
            if fitted is None:
                continue
            ix, beta, group = fitted
            tot = u.fit_totals(past)
            for g in sorted(rounds[i], key=lambda g: (g["d"], g["h"])):
                if g["h"] not in ix or g["a"] not in ix or group[g["h"]] != group[g["a"]]:
                    continue
                if not g["o"] or not g["c"] or min(played[g["h"]], played[g["a"]]) < u.PICK_GAMES:
                    continue
                fair = u.own_chances(g, ix, beta, tot)[0]
                y, q, c, best = Y[g["r"]], np.array(g["o"]), np.array(g["c"]), g["b"]
                gi = len(rows)
                rows.append({"season": season, "d": g["d"], "rd": names[g["wk"]], "h": g["h"], "a": g["a"],
                             "m": [round(float(x), 4) for x in fair], "o": g["o"], "b": best, "c": g["c"], "r": g["r"],
                             "sc": g["sc"], "ll": [log(fair[y]), log(q[y]), log(c[y])]})
                for k in (0, 2):                                # home and away: draws are never bet
                    po, won = bet_price(best, q, k), y == k
                    pc = 1 / (c[k] * u.MARGIN)
                    kind = "fav" if q[k] > q[2 - k] else "dog"
                    rule = u.qualifies({"n": min(played[g["h"]], played[g["a"]]), "fav": kind == "fav",
                                        "e": u.edge(fair, q, k), "q": float(q[k])})
                    sides.append({"g": gi, "k": k, "t": kind, "odds": round(po, 2), "co": round(pc, 2), "e": round(float(fair[k]) * po - 1, 4),
                                  "w": int(won), "po": round(po - 1 if won else -1, 3), "pc": round(pc - 1 if won else -1, 3),
                                  "clv": round(float(c[k] / q[k] - 1), 4), **({"rule": 1} if rule else {})})
    return rows, sides


def scores(name, rows):
    """Log loss of model, opening and closing over these games, and model v opening per game with its standard error."""
    out = {"n": name, "games": len(rows)}
    if rows:
        ll = np.array([r["ll"] for r in rows])
        d = ll[:, 0] - ll[:, 1]
        out.update(ll_m=round(-float(ll[:, 0].mean()), 4), ll_o=round(-float(ll[:, 1].mean()), 4),
                   ll_c=round(-float(ll[:, 2].mean()), 4), diff=round(float(d.mean()), 4),
                   dse=round(float(d.std(ddof=1) / np.sqrt(len(d))), 4) if len(d) > 1 else None)
    return out


def main():
    games, sides = replay(json.loads(HIST.read_text(encoding="utf-8"))["games"])
    seasons = sorted({g["season"] for g in games})
    out = {"margin": u.MARGIN, "start": u.PICK_GAMES, "first": seasons[0], "last": seasons[-1], "rounds": ROUNDS,
           "ll": [scores(s, [g for g in games if g["season"] == s]) for s in seasons] + [scores("All seasons", games)],
           "games": [{k: v for k, v in g.items() if k != "ll"} for g in games], "sides": sides}
    OUT.write_text("window.BT=" + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8",
                   newline="\n")
    a = out["ll"][-1]
    print(f'{len(games)} games, {len(sides)} sides; log loss model {a["ll_m"]}, opening {a["ll_o"]}, closing {a["ll_c"]}')
    for t in ("fav", "dog", "rule"):
        z = [x for x in sides if x["t"] == t or (t == "rule" and x.get("rule"))]
        print(f'  {t}: {len(z)} bets, ROI {np.mean([x["po"] for x in z]):+.1%} at opening, '
              f'{np.mean([x["pc"] for x in z]):+.1%} at closing, CLV {np.mean([x["clv"] for x in z]):+.1%}')


if __name__ == "__main__":
    main()
