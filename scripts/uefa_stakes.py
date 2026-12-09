"""Stakes for league-phase games (card lines design, 9 Dec 2026): before each game, is each club still racing across
a cut in the table (8th place: straight to the last 16; 24th place: into the knockout play-offs), or is its bracket
settled whatever happens in the games it has left?

A club is "settled" when, for every cut, it is either safely above it (its points beat the points of the club just
below the cut even if that club wins every game it has left) or out of reach below it (its points plus 3 for every
game it has left stay under the points of the club on the cut). Otherwise it is in the "race". Tie-breakers are not
modelled, so equal points count as still racing. Only results from earlier dates are used.
"""
from collections import defaultdict

CUTS = (8, 24)
GAMES = {"UCL": 8, "UEL": 8, "UECL": 6}      # league-phase games per club since 2024-25


def stakes(table, left, cuts=CUTS):
    """table: (club, points) pairs; left: league games each club has left, this one included."""
    order = sorted((p for _, p in table), reverse=True)
    order += [0] * (max(cuts) + 1 - len(order))      # clubs not in the table yet count as 0 points
    out = {}
    for club, p in table:
        settled = True
        for c in cuts:
            on_cut, below = order[c - 1], order[c]
            safe_above = p > below + 3 * left
            out_of_reach = p + 3 * left < on_cut
            if not (safe_above or out_of_reach):
                settled = False
        out[club] = "settled" if settled else "race"
    return out


def _day(m):
    return (m.get("date") or "")[:10]


def stakes_for_games(matches):
    """match id -> (home state, away state); ("na", "na") outside the league phase."""
    out = {}
    groups = defaultdict(list)
    for m in matches:
        if m.get("stage") == "League Stage" and m.get("comp") in GAMES:
            groups[(m["comp"], m.get("season"))].append(m)
        else:
            out[m["id"]] = ("na", "na")
    for (comp, _), ms in groups.items():
        clubs = {t for m in ms for t in (m["home"]["id"], m["away"]["id"])}
        for m in ms:
            d = _day(m)
            pts, n = dict.fromkeys(clubs, 0), dict.fromkeys(clubs, 0)
            for g in ms:
                if _day(g) >= d or g.get("status") not in ("Played", "Awarded"):
                    continue
                h, a = g["home"]["id"], g["away"]["id"]
                n[h] += 1
                n[a] += 1
                w = g.get("winner")
                pts[h] += 3 if w == "home" else 1 if w == "draw" else 0
                pts[a] += 3 if w == "away" else 1 if w == "draw" else 0
            st = stakes(list(pts.items()), GAMES[comp] - min(n.values()) if n else GAMES[comp])
            out[m["id"]] = (st[m["home"]["id"]], st[m["away"]["id"]])
    return out
