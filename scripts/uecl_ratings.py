"""Market ratings of the Conference League teams, for /football/conference-league/ (European Cups, with the Champions League and Europa League, on 11 Dec 2026 only)
(owner, 10 Dec 2026; renamed Conference League again on 11 Dec 2026: "rename it to Conference League").

The page plots each team's season rating against the rating its next game's price gives it. Reads the games in _uefa/raw and
the margin-free win, draw and loss chances in _uefa/market.json (average closing prices) and _uefa/market_upcoming.json
(the last price read before kick-off), and writes football/conference-league/data.js. index.html is kept by hand.

1. Each game's three chances become the expected goals of two independent Poisson teams; the difference is the goal margin
   the price expects.
2. Season ratings: least squares over every priced game of the earlier rounds, margin = home rating - away rating + home
   advantage, ratings adding up to zero.
3. Rating in the round shown: the one that makes the new price exactly right against the opponent's season rating. The gap is
   that minus the season rating, so the two teams of a game always have opposite gaps.
4. Model odds: the chances those season ratings give the game, with nothing taken from its own price, next to the opening
   and the latest or closing market odds (all without the margin). The opening price is the first one read, kept in
   _uefa/uecl_open.json and never overwritten.
5. Normal movement: each earlier round left out in turn and predicted from the others; the root mean square miss.
6. Edge (owner, 10 Dec 2026): model chance x the odds of a price reading with the best-price margin (MARGIN) put back, minus 1, for the home
   and the away side; the Projections table shows it v the opening and v the latest reading.
7. Picks (owner, 10 Dec 2026, revised the same evening): the FAVOURITE at the opening price (home or away, the higher
   chance) with an edge of 0% or more at that price (owner, 11 Dec 2026: "Bring matches with edge 0% +"; was 5%); later prices are not used. Kept in _uefa/uecl_picks.json and never changed.
   Price floor (owner, 16 Dec 2026: "Test favourites at 2.00 or more", then "Yes, change it"): the opening price, with the
   MARGIN put back and as shown (two decimals), must be 2.00 or more. Over five seasons such favourites returned +13.8% at
   the best opening price (318 bets) against -3.0% under 2.00 (405), and +5.5% at closing prices on 782 other UEFA games
   (docs/referee-project/PROGRESS.md). It replaces the cap the other way (11 Dec 2026: "under 2.00"); the logged picks
   under 2.00 were taken out once when the floor came in.
   Start (owner, 11 Dec 2026: "Start after 4 matches"): only once both teams have played PICK_GAMES games of the season;
   no logged pick was affected (all were matchday 5 or later).
   The Live test grades it at the opening price and at the closing price (both with MARGIN put back), and shows its closing
   line value = fair opening odds / fair closing odds - 1. A pick first worked out after kick-off is marked as such.
8. Model v opening line (owner, 10 Dec 2026: "check if the model beats the opening line"): every played Conference League
   game with an opening price read before kick-off, scored by log loss for the model
   (rated from the rounds before the game's own), the opening price and the closing price. Opening prices of the other two
   competitions are no longer read (Conference League only since 11 Dec 2026).

    python scripts/uecl_ratings.py          # run by cards-referees.yml after the prices are read
    python scripts/uecl_ratings.py --backtest    # the figures in the page's "The closing price has been the better guide" section
"""
import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from math import exp, log
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from scipy.stats import poisson

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_uefa_referees as b  # noqa: E402

OUT = b.ROOT / "football" / "conference-league" / "data.js"   # /football/european-cups/ on 11 Dec 2026 only, now a redirect
OPEN = b.ROOT / "_uefa" / "uecl_open.json"
PICKS = b.ROOT / "_uefa" / "uecl_picks.json"
# Conference League only (owner, 11 Dec 2026: "remove Champions League and Europa"; they ran 11 Dec, PR 324)
PICK_FILES = {"UECL": PICKS}
COMPS = {"UECL": "Conference League"}
MARGIN = 1.036                       # the margin of the BEST opening price, put back on the margin-free prices to price a bet:
                                     # the median over 726 Conference League games 2021-22 to 2025-26 of the best of three books'
                                     # first prices (owner, 11 Dec 2026: "use the best opening price"; was a typical 5%)
EDGE = 0.0                           # the pick rule: the favourite with 0% or more edge at the opening price (was 5%)
MIN_ODDS = 2.00                      # ...priced 2.00 or more at opening, margin put back (owner, 16 Dec 2026; was under 2.00)
MIN_ROUNDS = 3                       # earlier rounds needed before every team can be compared with every other
PICK_GAMES = 4                       # a pick only once both teams have played four games of the season (owner, 11 Dec 2026)
KNOCKOUT = {"Knockout Round Play-offs": "Knockout play-offs", "8th Finals": "Round of 16", "Quarter-finals": "Quarter-finals",
            "Semi-finals": "Semi-finals", "Final": "Final"}
SHORT = {"Brighton & Hove Albion": "Brighton", "Crvena zvezda": "Red Star", "Heart of Midlothian": "Hearts",
         "Sporting Braga": "Braga", "København": "Copenhagen", "Universitatea Craiova": "Craiova",
         "Egnatia Rrogozhinë": "Egnatia", "Inter Club d'Escaldes": "Inter d'Escaldes", "Borac Banja Luka": "Borac"}
K = np.arange(16)


def chances(home, away):
    """Win, draw and loss chances of the home side for two independent Poisson scores."""
    m = np.outer(poisson.pmf(K, home), poisson.pmf(K, away))
    p = np.array([np.tril(m, -1).sum(), np.trace(m), np.triu(m, 1).sum()])
    return p / p.sum()


def goals(p):
    """The expected goals of each side that give these three chances."""
    p = np.array(p, float) / sum(p)
    r = least_squares(lambda x: chances(exp(x[0]), exp(x[1])) - p, [log(1.35) + p[0] - p[2], log(1.35) - p[0] + p[2]],
                      xtol=1e-12, ftol=1e-12, gtol=1e-12)
    return exp(r.x[0]), exp(r.x[1])


def price(m, market, upcoming):
    """(chances, time read or None) of a game: the collected closing average first, else the last read before kick-off."""
    if m["id"] in market:
        return market[m["id"]], None
    x = upcoming.get(m["id"])
    ko = b.kickoff(m)
    if not x or not ko:
        return None
    read = datetime.fromisoformat(x["read"].replace("Z", "+00:00"))
    # midnight is the feed's "no time yet": the game can start at any hour of that day
    start = ko if ko.hour or ko.minute else ko + timedelta(days=1)
    return (x["p"], read) if read <= start else None


def rounds(ms):
    """[(label, stage, games)] in order of play: the league matchdays, then each leg of each knockout round."""
    by, ties = defaultdict(list), defaultdict(list)
    for m in ms:
        if m.get("stage") == "League Stage" and m.get("week"):
            by[f'Matchday {int(m["week"])}', "League Stage"].append(m)
        elif m.get("stage") in KNOCKOUT and m.get("home") and m.get("away"):
            ties[m["stage"], frozenset((m["home"]["id"], m["away"]["id"]))].append(m)
    for (stage, _), legs in ties.items():
        for leg, m in zip(("first", "second"), sorted(legs, key=b.day)):
            by[KNOCKOUT[stage] + ("" if stage == "Final" else f", {leg} leg"), stage].append(m)
    return sorted(((lab, stage, gs) for (lab, stage), gs in by.items()), key=lambda r: middle(r[2]))


def middle(gs):
    """The round's usual date: a game moved to another week does not change it."""
    return sorted(b.day(m) for m in gs)[len(gs) // 2]


def pending(gs):
    """True while a game of the round is still to finish in its own week."""
    mid = datetime.fromisoformat(middle(gs))
    return any(m.get("status") in ("Fixture", "Playing") and abs((datetime.fromisoformat(b.day(m)) - mid).days) <= 4 for m in gs)


def design(games, ix):
    x = np.zeros((len(games), len(ix) + 1))
    for row, g in zip(x, games):
        row[ix[g["h"]]], row[ix[g["a"]]], row[-1] = 1, -1, g["home"]
    return x


def fit(games, ix):
    """Ratings (adding up to zero) and home advantage, or None if the games do not link every team."""
    x = np.vstack([design(games, ix), np.r_[np.ones(len(ix)), 0]])
    if np.linalg.matrix_rank(x) < len(ix) + 1:
        return None
    return np.linalg.lstsq(x, np.r_[[g["s"] for g in games], 0], rcond=None)[0]


def fit_totals(games):
    """Expected total goals = a + b x the size of the margin, from the same games: mismatches have more goals. On 828 past
    games this missed the market's total by 0.27 goals, against 0.37 for a plain average and 0.40 for a number per team."""
    x = np.array([[1, abs(g["s"])] for g in games])
    return np.linalg.lstsq(x, np.array([g["t"] for g in games]), rcond=None)[0]


def own_chances(g, ix, beta, tot):
    """(win, draw, loss chances, expected margin) of a game from the earlier games only: nothing of its own price."""
    want = float((design([g], ix) @ beta)[0])
    t = float(tot[0] + tot[1] * abs(want))
    return chances(max((t + want) / 2, .05), max((t - want) / 2, .05)), want


def build_season(ms, market, upcoming, opening):
    rs = []
    for label, stage, gs in rounds(ms):
        priced = []
        for m in gs:
            p = price(m, market, upcoming)
            if p:
                h, a = goals(p[0])
                priced.append({"m": m, "h": m["home"]["id"], "a": m["away"]["id"], "home": 0 if stage == "Final" else 1,
                               "p": p[0], "read": p[1], "s": h - a, "t": h + a})
        rs.append((label, stage, gs, priced))
    # the round shown: the first one still being played with prices for half its games, else the last one with prices
    ok = [i for i, (_, _, gs, pr) in enumerate(rs) if i >= MIN_ROUNDS and 2 * len(pr) >= len(gs)]
    if not ok:
        return None
    at = next((i for i in ok if pending(rs[i][2])), ok[-1])
    label, stage, gs, now = rs[at]
    past = [g for r in rs[:at] for g in r[3]]
    ix = {t: i for i, t in enumerate(sorted({g[k] for g in past for k in "ha"}))}
    beta = fit(past, ix)
    if beta is None:
        return None
    miss = []
    for i in range(at):
        rest = fit([g for j, r in enumerate(rs[:at]) if j != i for g in r[3]], ix)
        if rest is not None and rs[i][3]:
            miss.extend(np.array([g["s"] for g in rs[i][3]]) - design(rs[i][3], ix) @ rest)
    if not miss:
        return None
    tot = fit_totals(past)
    teams, table, cards = [], [], []
    hist, ha = history(rs[:at], ix, beta), float(beta[-1])
    for g in now:
        if g["h"] not in ix or g["a"] not in ix:
            continue
        m = g["m"]
        fair, want = own_chances(g, ix, beta, tot)
        ft = (m.get("scores") or {}).get("ft") or {}
        score = f'{ft["home"]}–{ft["away"]}' if m.get("status") == "Played" and ft.get("home") is not None else ""
        first = opening.get(m["id"])
        table.append({"h": short(m["home"]), "a": short(m["away"]), "k": b.greek(b.kickoff(m), label=""), "s": score,
                      "t": b.kickoff(m).isoformat(), "m": odds(fair), "o": odds(first["p"]) if first else None, "c": odds(g["p"]),
                      "e": [round(edge(fair, first["p"], k), 3) for k in (0, 2)] if first else None,
                      "el": [round(edge(fair, g["p"], k), 3) for k in (0, 2)], "id": m["id"]})
        for me, opp, sign, k in (("home", "away", 1, 0), ("away", "home", -1, 2)):
            r, gap = float(beta[ix[m[me]["id"]]]), sign * (g["s"] - want)
            teams.append({"n": short(m[me]), "o": short(m[opp]), "v": "n" if not g["home"] else me[0], "r": round(r, 3),
                          "x": round(r + gap, 3), "g": round(gap, 3), "e": round(float(fair[k]), 3), "w": round(g["p"][k], 3),
                          "k": b.greek(b.kickoff(m), label=""), "s": score,
                          "ms": round(sign * want, 3), "mp": round(sign * g["s"], 3)})   # goal margin: season level, price
        cards.append(card(g, m, ix, beta, ha, hist, fair, score))
    # a team whose game has no price yet still has a season rating: listed with it, the price fields empty (Twente, Kairat,
    # Borac and Riga were missing on 11 Dec 2026 while their matchday 6 games had no price)
    shown = {t["n"] for t in teams}
    for m in gs:
        for me, opp in (("home", "away"), ("away", "home")):
            if m.get(me) and m.get(opp) and m[me]["id"] in ix and short(m[me]) not in shown:
                shown.add(short(m[me]))
                teams.append({"n": short(m[me]), "o": short(m[opp]), "v": "n" if stage == "Final" else me[0],
                              "r": round(float(beta[ix[m[me]["id"]]]), 3), "x": None, "g": None, "e": None, "w": None,
                              "k": b.greek(b.kickoff(m), label="") if b.kickoff(m) else "", "s": "", "ms": None, "mp": None})
    last = int(rs[at - 1][0].split()[-1]) if rs[at - 1][1] == "League Stage" else 0
    reads = [g["read"] for g in now if g["read"]]
    return {"season": ms[0]["season"].replace("-", "–"), "round": label,
            "before": f"matchdays 1 to {last}" if last else "the league phase and earlier knockout games",
            "over": not pending(gs), "games": len(past), "missing": len(gs) - len(now), "ha": round(float(beta[-1]), 2),
            "band": round(float(np.sqrt(np.mean(np.square(miss)))), 2), "read": b.greek(max(reads)) if reads else "",
            "teams": sorted(teams, key=lambda t: (t["g"] is None, t["g"] or 0, t["n"])), "odds": sorted(table, key=lambda t: (t["t"], t["h"])),
            "cards": sorted(cards, key=lambda c: (c["t"], c["h"]))}


def history(rs, ix, beta):
    """{team: [its rating in each earlier priced game]}: the game's price margin with the opponent's season rating and home
    advantage taken out, so every game is on the same neutral scale as the season rating."""
    ha, out = float(beta[-1]), defaultdict(list)
    for i, (label, _, _, pr) in enumerate(rs):              # i: the round's place in the order of play
        for x in pr:
            m = x["m"]
            if x["h"] not in ix or x["a"] not in ix:
                continue
            ft = (m.get("scores") or {}).get("ft") or {}
            sc = f'{ft["home"]}–{ft["away"]}' if m.get("status") == "Played" and ft.get("home") is not None else ""
            rh, ra, lab = float(beta[ix[x["h"]]]), float(beta[ix[x["a"]]]), label.replace("Matchday ", "MD")
            out[x["h"]].append({"r": lab, "i": i, "o": short(m["away"]), "v": "h" if x["home"] else "n", "s": sc,
                                "x": round(x["s"] + ra - ha * x["home"], 2)})
            out[x["a"]].append({"r": lab, "i": i, "o": short(m["home"]), "v": "a" if x["home"] else "n", "s": sc,
                                "x": round(rh + ha * x["home"] - x["s"], 2)})
    return out


def card(g, m, ix, beta, ha, hist, fair, score):
    """A game's match card: both teams' earlier games, season level and rating now, favourite first, and the matchup gap
    (favourite minus underdog, neutral pitch) at season level and in the price."""
    k = 0 if g["p"][0] >= g["p"][2] else 2
    sides = ("home", "away") if k == 0 else ("away", "home")
    sign = 1 if k == 0 else -1
    want = float((design([g], ix) @ beta)[0])
    gap = sign * (g["s"] - want)                                 # the favourite's gap; the underdog's is the opposite
    teams = []
    for i, side in enumerate(sides):
        t = m[side]["id"]
        r = float(beta[ix[t]])
        teams.append({"n": short(m[side]), "v": "n" if not g["home"] else side[0], "season": round(r, 2),
                      "now": round(r + (gap if i == 0 else -gap), 2), "hist": hist.get(t, [])})
    rf, rd = teams[0]["season"], teams[1]["season"]
    q = np.array(g["p"], float) / sum(g["p"])
    return {"id": m["id"], "h": short(m["home"]), "a": short(m["away"]), "t": b.kickoff(m).isoformat(),
            "k": b.greek(b.kickoff(m), label=""), "s": score, "fav": "h" if k == 0 else "a", "teams": teams,
            "sg": round(float(beta[ix[m[sides[0]]["id"]]] - beta[ix[m[sides[1]]["id"]]]), 2),
            "pg": round(sign * (g["s"] - ha * g["home"]), 2), "fm": round(1 / float(fair[k]), 2), "fp": round(1 / float(q[k]), 2)}


def edge(model, market, k):
    """Value of outcome k at the market price with the margin put back: model chance x those odds - 1."""
    return float(model[k]) / (market[k] / sum(market) * MARGIN) - 1


def readings(matches, opening, comp="UECL"):
    """{game: [its opening price]}, read before kick-off: the only price the pick rule looks at."""
    out = {}
    for m in matches:
        ko, x = b.kickoff(m), opening.get(m["id"])
        if m.get("comp") == comp and ko and x and datetime.fromisoformat(x["read"].replace("Z", "+00:00")) < ko:
            out[m["id"]] = [x]
    return out


def games_played(season, team, before):
    """Games of the season the team has actually finished before this time (a priced but postponed game does not count)."""
    return sum(m.get("status") == "Played" and (m.get("stage") == "League Stage" or m.get("stage") in KNOCKOUT)
               and team in ((m.get("home") or {}).get("id"), (m.get("away") or {}).get("id"))
               and (b.kickoff(m) or before) < before for m in season)


def candidates(ms, market, upcoming, reads, comp="UECL"):
    """Home and away edge at every price reading of a game, the model rated from the rounds before its own."""
    by = defaultdict(list)
    for m in ms:
        if m.get("comp") == comp:
            by[m["season"]].append(m)
    out = []
    for season in by.values():
        rs = []
        for label, stage, gs in rounds(season):
            priced = []
            for m in gs:
                p = price(m, market, upcoming)
                if p:
                    h, a = goals(p[0])
                    priced.append({"h": m["home"]["id"], "a": m["away"]["id"], "home": 0 if stage == "Final" else 1, "s": h - a,
                                   "t": h + a})
            rs.append((label, stage, gs, priced))
        for i in range(MIN_ROUNDS, len(rs)):
            label, stage, gs, _ = rs[i]
            games = [m for m in gs if m["id"] in reads and m.get("home") and m.get("away")]
            past = [g for r in rs[:i] for g in r[3]]
            ix = {t: k for k, t in enumerate(sorted({g[k] for g in past for k in "ha"}))}
            beta = fit(past, ix) if games and past else None
            if beta is None:
                continue
            tot = fit_totals(past)
            for m in games:
                g = {"h": m["home"]["id"], "a": m["away"]["id"], "home": 0 if stage == "Final" else 1}
                if g["h"] in ix and g["a"] in ix:
                    fair = own_chances(g, ix, beta, tot)[0]
                    t0 = b.kickoff(m)
                    n = min(games_played(season, g["h"], t0), games_played(season, g["a"], t0)) if t0 else 0
                    for x in reads[m["id"]]:
                        q = np.array(x["p"], float) / sum(x["p"])
                        for k, side in ((0, "1"), (2, "2")):
                            out.append({"id": m["id"], "side": side, "round": label, "n": n, "h": short(m["home"]),
                                        "a": short(m["away"]), "t": b.kickoff(m).isoformat(), "m": round(float(fair[k]), 4),
                                        "q": round(float(q[k]), 4), "read": x["read"], "fav": bool(q[k] > q[2 - k]),
                                        "e": round(edge(fair, q, k), 4)})
    return out


def qualifies(c):
    """The pick rule: both teams with four games played, the favourite at the opening price, priced 2.00 or more there with
    the margin put back (the price as the page shows it, two decimals), 0%+ edge."""
    return c["n"] >= PICK_GAMES and c["fav"] and c["e"] >= EDGE and round(1 / (c["q"] * MARGIN), 2) >= MIN_ODDS


def log_picks(log, cands, now):
    """The pick log with every new pick of the rule added at its first qualifying reading; one already logged never changes."""
    new = {}
    for c in sorted(cands, key=lambda c: c["read"]):
        key = f'{c["id"]}:{c["side"]}'
        if qualifies(c) and key not in log and key not in new:
            new[key] = {**c, "logged": now.strftime("%Y-%m-%dT%H:%MZ"), "before": now < datetime.fromisoformat(c["t"])}
    return {**log, **new}


def graded(log, matches, market, upcoming):
    """The logged picks for the page: price taken, model odds, edge, closing line value, and profit at both prices."""
    by, out = {m["id"]: m for m in matches}, []
    for p in sorted(log.values(), key=lambda p: (p["t"], p["h"], p["side"])):
        m, k = by.get(p["id"]), 0 if p["side"] == "1" else 2
        ft = ((m or {}).get("scores") or {}).get("ft") or {}
        done = m is not None and m.get("status") == "Played" and ft.get("home") is not None
        last = price(m, market, upcoming) if m else None
        c = last[0][k] / sum(last[0]) if last else None
        close = 1 / (c * MARGIN) if c else None
        row = {"id": p["id"], "h": p["h"], "a": p["a"], "side": p["side"], "round": p["round"], "t": p["t"],
               "k": b.greek(datetime.fromisoformat(p["t"]), label=""), "before": p["before"],
               "taken": b.greek(datetime.fromisoformat(p["read"].replace("Z", "+00:00")), label=""),
               "model": round(1 / p["m"], 2), "open": round(1 / (p["q"] * MARGIN), 2),
               "e": round(p["m"] / (p["q"] * MARGIN) - 1, 4),          # from the logged chances at the current MARGIN, like the price shown
               "close": round(close, 2) if close else None, "clv": round(c / p["q"] - 1, 4) if c else None, "r": None}
        if done:
            won = (ft["home"] > ft["away"]) if k == 0 else (ft["away"] > ft["home"])
            row.update(s=f'{ft["home"]}–{ft["away"]}', r="W" if won else "L",
                       po=round(row["open"] - 1 if won else -1, 3), pc=round(close - 1 if won else -1, 3) if close else None)
        out.append(row)
    return out


def scoreboard(matches, market, upcoming, openings):
    """Model v opening v closing on every played game with an opening price read before kick-off: [{group, games, log loss of
    each, model minus opening log score per game and its standard error}] for all three competitions and each one."""
    games = []
    for comp in COMPS:
        by = defaultdict(dict)
        for c in candidates(matches, market, upcoming, readings(matches, openings, comp), comp):
            by[c["id"]][c["side"]] = c["m"]
        for m in matches:
            ft = (m.get("scores") or {}).get("ft") or {}
            if m.get("comp") != comp or m["id"] not in by or m.get("status") != "Played" or ft.get("home") is None:
                continue
            y = 0 if ft["home"] > ft["away"] else 1 if ft["home"] == ft["away"] else 2
            h, a = by[m["id"]]["1"], by[m["id"]]["2"]
            op = np.array(openings[m["id"]]["p"], float)
            cl = price(m, market, upcoming)
            games.append((comp, log([h, 1 - h - a, a][y]), log(op[y] / op.sum()),
                          log(cl[0][y] / sum(cl[0])) if cl else None))
    out = []
    for name, comps in [(v, (k,)) for k, v in COMPS.items()]:
        z = [g for g in games if g[0] in comps]
        if not z:
            out.append({"n": name, "games": 0})
            continue
        d = np.array([g[1] - g[2] for g in z])
        cl = [g[3] for g in z if g[3] is not None]
        out.append({"n": name, "games": len(z), "model": round(-np.mean([g[1] for g in z]), 4),
                    "open": round(-np.mean([g[2] for g in z]), 4), "close": round(-np.mean(cl), 4) if cl else None,
                    "diff": round(float(d.mean()), 4), "se": round(float(d.std(ddof=1) / np.sqrt(len(d))), 4) if len(d) > 1 else None,
                    "better": round(float(np.mean(d > 0)), 3)})
    return out


def odds(p):
    """Margin-free decimal odds of the three chances."""
    return [round(sum(p) / float(x), 2) for x in p]


def first_prices(matches, upcoming, opening, comp="UECL"):
    """The opening prices with any game priced for the first time added; a stored one never changes."""
    new = {m["id"]: {"p": upcoming[m["id"]]["p"], "read": upcoming[m["id"]]["read"]} for m in matches
           if m.get("comp") == comp and m.get("status") == "Fixture" and m["id"] in upcoming and m["id"] not in opening}
    return {**opening, **new}


def short(team):
    return SHORT.get(team["name"], team["name"])


def build(matches, market, upcoming, opening=None, comp="UECL"):
    """The newest season with a round to show, or None."""
    by = defaultdict(list)
    for m in matches:
        if m.get("comp") == comp:
            by[m["season"]].append(m)
    return next((d for s in sorted(by, reverse=True) if (d := build_season(by[s], market, upcoming, opening or {}))), None)


def backtest():
    """The page's test: model odds of every past game in the three UEFA competitions, from earlier games only, against the
    average closing price. Picks: every outcome with 10% or more value at that price with a 5% margin put back."""
    market, by, rows = json.loads(b.MARKET.read_text(encoding="utf-8")), defaultdict(list), []
    for m in b.load():
        by[m["comp"], m["season"]].append(m)
    for (comp, _), ms in by.items():
        rs = []
        for _, stage, gs in rounds(ms):
            rs.append([])
            for m in gs:
                ft = (m.get("scores") or {}).get("ft") or {}
                if m["id"] in market and m.get("status") == "Played" and ft.get("home") is not None:
                    h, a = goals(market[m["id"]])
                    rs[-1].append({"h": m["home"]["id"], "a": m["away"]["id"], "home": 0 if stage == "Final" else 1, "s": h - a,
                                   "t": h + a, "p": np.array(market[m["id"]]) / sum(market[m["id"]]),
                                   "y": 0 if ft["home"] > ft["away"] else 1 if ft["home"] == ft["away"] else 2})
        for i in range(MIN_ROUNDS, len(rs)):
            past = [g for r in rs[:i] for g in r]
            ix = {t: k for k, t in enumerate(sorted({g[k] for g in past for k in "ha"}))}
            beta = fit(past, ix)
            if beta is not None:
                tot = fit_totals(past)
                rows += [(comp, own_chances(g, ix, beta, tot)[0], g["p"], g["y"]) for g in rs[i] if g["h"] in ix and g["a"] in ix]
    for name in ("all", "UECL", "UEL", "UCL"):
        z = [r for r in rows if name in ("all", r[0])]
        won = [(y == j) / (p[j] * 1.05) - 1 for _, q, p, y in z for j in range(3) if q[j] / (p[j] * 1.05) >= 1.1]
        print(f"{name}: {len(z)} games, log loss model {-np.mean([log(q[y]) for _, q, p, y in z]):.4f}, "
              f"closing {-np.mean([log(p[y]) for _, q, p, y in z]):.4f}; {len(won)} picks, ROI {np.mean(won):+.1%}")


def main():
    """Ratings, odds, picks and match cards for each competition in COMPS (the Conference League only since 11 Dec 2026;
    the page is named Conference League again: "rename it to Conference League"). One pill per competition, hidden
    while there is only one."""
    read = lambda f: json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    save = lambda f, x: f.write_text(json.dumps(x, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    matches, upcoming, opening = b.load(), b.last_reads(), read(OPEN)
    kept = first_prices(matches, upcoming, opening)
    if kept != opening:
        save(OPEN, kept)
    market, openings, now, cups = read(b.MARKET), kept, datetime.now(timezone.utc), {}
    for comp in COMPS:
        d = build(matches, market, upcoming, openings, comp)
        if not d:
            print(f"{comp}: no round with enough prices")
            continue
        f = PICK_FILES[comp]
        log = read(f)
        new = log_picks(log, candidates(matches, market, upcoming, readings(matches, openings, comp), comp), now)
        if new != log or not f.exists():          # the workflow saves the file, so it is there even with no pick
            f.write_text(json.dumps(new, ensure_ascii=False, indent=0, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        d["picks"], d["name"] = graded(new, matches, market, upcoming), COMPS[comp]
        cups[comp] = d
        print(f'{comp} {d["round"]}: {len(d["teams"])} teams, {d["games"]} earlier games, home {d["ha"]}, '
              f'normal movement {d["band"]}; lowest {d["teams"][0]["n"]} {d["teams"][0]["g"]:+.2f}; {len(new)} picks')
    if not cups:
        sys.exit("no competition with a round to show: the page is left as it is")
    out = {"cups": cups, "edge": EDGE, "min": MIN_ODDS, "start": PICK_GAMES, "score": scoreboard(matches, market, upcoming, openings)}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("window.EC=" + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    backtest() if "--backtest" in sys.argv else main()
