"""UEFA Referees (/football/uefa-referees/): referee card and foul records in the Champions League, Europa League and
Conference League, 2024-25 onwards: the main competition (league phase onwards) and, as a category of their own, the qualifying rounds.

Data: Opta match feed, read in the browser by scripts/uefa_referees_collect.js and saved to _uefa/raw/*.json.

    python scripts/build_uefa_referees.py            # settles every match and writes the pages
    python scripts/build_uefa_referees.py --check    # settles and prints the totals, writes nothing

Card count, as bookmakers settle card markets (user, 27-28 Nov 2026):
- a yellow card counts 1, a red card 2; a second yellow is ignored and only its red counts, so a player's
  maximum is 3 (yellow 1 + red 2);
- cards to non-players do not count: managers and staff, substitutes who have not come on, and players already
  substituted off (checked against the lineups and the substitution timestamps);
- the scheduled 90 minutes only (first and second half, stoppage time included); cards after the full-time whistle,
  in extra time or in a shoot-out never count (Opta puts these in periods other than 1 and 2).
"""
import html
import json
import math
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from uefa_card_lines import calculation_html, lines_html, market_chance, projection_row  # noqa: E402  card lines on upcoming games (D11, 9 Dec 2026)

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "_uefa" / "raw"
# each referee's football association, by Opta referee id (user, 28 Nov 2026: country next to the name). Not in the
# Opta feed: Wikidata nationality, set to the association UEFA lists (England/Scotland, not United Kingdom), the rest
# by hand; checked against the data: no referee ever had a game with a club from that country. Add new referees here.
COUNTRIES = ROOT / "_uefa" / "referee_countries.json"
OUT = ROOT / "football" / "cards-and-referees"
URL = "/football/cards-and-referees/"
# the section's first address (user, 28 Nov 2026: "change the link also"): every page there redirects to its new one
OLD = ROOT / "football" / "uefa-referees"
OLD_URL = "/football/uefa-referees/"
SITE = "https://antonisnikolitsopoulos.com"
sys.path.insert(0, str(ROOT / "scripts"))

COMPS = {"UCL": "Champions League", "UEL": "Europa League", "UECL": "Conference League", "QUAL": "Qualifying"}
# the qualifying rounds of all three, one category of their own with their own averages (user, 28 Nov 2026)
COMP_ORDER = ["UCL", "UEL", "UECL", "QUAL"]
MAIN = ("UCL", "UEL", "UECL")


def is_qualifying(stage):
    return bool(re.search(r"Qualifying|Preliminary", stage or "", re.I)) or stage == "Play-offs"
POINTS = {"YC": 1, "Y2C": 2, "RC": 2}
NORMAL_TIME = {1, 2, 10}          # 10 = the half-time break: a card shown then is still a normal-time card
BUCKETS = ["1–15", "16–30", "31–45+", "46–60", "61–75", "76–90+"]
SHRINK = 20                       # matches of league-average record added to every referee's card index. Set by test
                                  # (user, 28 Nov 2026: decide from data): each game predicted from the referee's earlier
                                  # games only, 1,314 games; error lowest at 15-20 (5.400), 10 gave 5.413, none 5.457
LINES = (3.5, 4.5, 5.5)


# ---------------------------------------------------------------- data

def load(raw=None):
    """Every match from _uefa/raw, the most recently collected copy winning for a match read twice. Files are ordered by
    the collection times stored inside them, not by file dates (a fresh checkout on Actions gives every file the same
    date)."""
    seen = {}
    docs = []
    for f in (raw or RAW).glob("*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        blocks = d.get("files", [d])
        docs.append((max((b.get("fetched") or "" for b in blocks), default=""), f.name, blocks))
    for _, _, blocks in sorted(docs, key=lambda x: (x[0], x[1])):
        for block in blocks:
            for m in block.get("matches") or []:
                if m and m.get("id"):
                    seen[m["id"]] = m
    return list(seen.values())


def _key(ev):
    return ev.get("timestamp") or f"{ev.get('periodId', 0):02d}:{ev.get('timeMinSec', '')}"


def on_pitch(m, card):
    """True if the carded person was a player on the pitch at that moment; None if the lineups are missing."""
    pid, cid = card.get("playerId"), card.get("contestantId")
    if not pid:
        return False                                    # a manager or member of staff
    team = (m.get("teams") or {}).get(cid)
    if not team:
        return None
    t = _key(card)
    subs = [s for s in m.get("subs") or [] if s.get("contestantId") == cid]
    # a substitute counts if he comes on at any point: booked on the bench and then brought on, he plays a later part
    # in the game (user's rule: only substitutes "who play no subsequent part" are left out; cross-check, 29 Nov 2026)
    came_on = any(s.get("playerOnId") == pid for s in subs)
    went_off = any(s.get("playerOffId") == pid and _key(s) < t for s in subs)
    return (pid in team["start"] or came_on) and not went_off


def after_whistle(m, card):
    """True if a second-half card came after the full-time whistle: its time is later than the end of period 2. Needs the
    period end times (collected from 29 Nov 2026); without them the card is kept, as before."""
    end = next((p.get("end") for p in m.get("period_times") or [] if p.get("id") == 2), None)
    t = card.get("timestamp")
    return bool(card.get("periodId") == 2 and end and t and t > end)


def bucket(card):
    mins, per = card.get("timeMin") or 0, card.get("periodId")
    if per == 1:
        return 0 if mins <= 15 else 1 if mins <= 30 else 2
    return 3 if mins <= 60 else 4 if mins <= 75 else 5


def card_status(m, c):
    """How one card event settles, without changing it: (units counted, exclusion reason or None, data-quality flags).
    The single place the settlement rule lives; settle() and the card ledger both use it (Phase 1, 29 Nov 2026)."""
    p = POINTS.get(c.get("type"))
    flags = []
    if p is None:
        return 0, f"unknown card type {c.get('type')}", flags
    if not c.get("timestamp"):
        flags.append("no timestamp")
    if c.get("periodId") not in NORMAL_TIME:
        return 0, "extra time or shoot-out", flags
    if not any(pt.get("id") == 2 and pt.get("end") for pt in m.get("period_times") or []):
        flags.append("no period end time: after-whistle check not possible")
    if after_whistle(m, c):
        return 0, "after the final whistle", flags
    pid = c.get("playerId")
    if pid:
        for sb in m.get("subs") or []:
            if pid in (sb.get("playerOnId"), sb.get("playerOffId")):
                if sb.get("timestamp") and sb.get("timestamp") == c.get("timestamp"):
                    flags.append("card and substitution at the same second")
                if sb.get("playerOnId") == pid and _key(sb) > _key(c) and sb.get("periodId") not in NORMAL_TIME:
                    flags.append("booked before coming on; came on only in extra time")
    ok = on_pitch(m, c)
    if ok is False:
        return 0, ("not a player (staff)" if not pid else "not on the pitch"), flags
    if ok is None:
        flags.append("no line-ups: on-pitch check not possible")
    return p, None, flags


def settle(m):
    """One played match -> its card count by team, half and quarter-hour, plus fouls and the cards left out."""
    home, away = m["home"]["id"], m["away"]["id"]
    side = {home: "h", away: "a"}
    r = {"pts": {"h": 0, "a": 0}, "yc": {"h": 0, "a": 0}, "rc": {"h": 0, "a": 0},
         "half": [0, 0], "halfs": {"h": [0, 0], "a": [0, 0]}, "buckets": [0] * 6, "excluded": [], "extra_time": 0, "first": None, "unchecked": 0}
    for c in sorted(m.get("cards") or [], key=_key):
        s = side.get(c.get("contestantId"))
        if s is None or POINTS.get(c.get("type")) is None:
            continue
        p, why, flags = card_status(m, c)
        if why == "extra time or shoot-out":
            r["extra_time"] += POINTS[c["type"]]
            continue
        if why == "after the final whistle":
            r["excluded"].append((c.get("playerName") or "player") + " (after the final whistle)")
            continue
        if why:
            r["excluded"].append(c.get("playerName") or c.get("officialName") or "staff")
            continue
        if "no line-ups: on-pitch check not possible" in flags:
            r["unchecked"] += 1
        r["pts"][s] += p
        r["yc" if c["type"] == "YC" else "rc"][s] += 1
        r["half"][0 if c.get("periodId") == 1 else 1] += p
        r["halfs"][s][0 if c.get("periodId") == 1 else 1] += p
        r["buckets"][bucket(c)] += p
        if r["first"] is None:
            r["first"] = c.get("timeMin")
    teams = m.get("teams") or {}
    r["fouls"] = {s: (teams.get(cid) or {}).get("fouls") for cid, s in side.items()}
    return r


def main_ref(m):
    for o in m.get("officials") or []:
        if o.get("type") == "Main" and o.get("name"):
            return o
    return None


_countries = None

# A club's country is the country of the league it plays in (8 Dec 2026, on request: Monaco plays in Ligue 1, so it counts as French).
LEAGUE_COUNTRY = {"Monaco": "France"}


def club_country(name):
    return LEAGUE_COUNTRY.get(name, name)



def country(rid):
    global _countries
    if _countries is None:
        _countries = json.loads(COUNTRIES.read_text(encoding="utf-8")) if COUNTRIES.exists() else {}
    return (_countries.get(rid) or {}).get("country", "")


def with_country(name, rid):
    c = country(rid)
    return f'{esc(name)}{f" <span class=\"ctry\">{esc(c)}</span>" if c else ""}'


def slugify(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def day(m):
    return (m.get("date") or "")[:10]


def kickoff(m):
    """'2026-12-08T20:00Z' style UTC datetime of the match."""
    t = (m.get("time") or "00:00:00Z").rstrip("Z")[:5]
    try:
        return datetime.fromisoformat(f"{day(m)}T{t}").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


ATHENS = ZoneInfo("Europe/Athens")


def greek(t, year=False, time=True, label=" Greek time"):
    """'Thu 10 Dec, 19:45 Greek time': every time on the site is Greek time (owner, 10 Dec 2026). A naive t is UTC. Midnight
    UTC is the feed's "no time yet", so only the date is shown."""
    t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    u = t.astimezone(timezone.utc)
    known = bool(u.hour or u.minute)
    g = t.astimezone(ATHENS) if known else u
    return f'{g:%a} {g.day} {g:%b}{f" {g.year}" if year else ""}' + (f", {g:%H:%M}{label}" if time and known else "")


# ---------------------------------------------------------------- numbers

# ---------------------------------------------------------------- game context (user, 28 Nov 2026: card drivers from the
# Drive card articles, tested on these games first: even games 4.5 cards, big mismatches 3.1; underdogs get more; second legs
# with the home side trailing or level 5.1-5.5 against 3.3 when leading and 3.9 in first legs)

ELO_SEED = {"UCL": 1650, "UEL": 1550, "UECL": 1450}   # a club's first rating, by the competition it first appears in
ELO_HOME, ELO_K = 60, 30
# How evenly matched: the favourite's win chance from the betting market, margin removed (user, 28 Nov 2026: "I want
# betting odds"). Past games: collected average closing odds (_uefa/market.json, scripts/uefa_market_match.py); later
# games: the last pre-match read of the offer feed (_uefa/market_upcoming.json, written by the private repo's cards-referees/upcoming_odds.py). Tested on
# 1,313 games: 4.6 cards a game under 50%, 3.4 at 80% or more (10-point bands, user 28 Nov 2026: "Heavy favourite
# chances 80%+ odds up to 1.25 and so on"). The Elo ratings below only pick the favourite of a game
# with no odds; such a game is left out of the bands.
# names from the methodology brief (user, 29 Nov 2026: D9 "rename them"); the cut points are unchanged
BANDS = ["Balanced", "Slight favourite", "Clear favourite", "Strong favourite", "Heavy favourite"]
BAND_CHANCE = ["under 50%", "50–60%", "60–70%", "70–80%", "80%+"]                       # the favourite's win chance
BAND_ODDS = ["over 2.00", "1.67–2.00", "1.43–1.67", "1.25–1.43", "up to 1.25"]        # the same as fair odds (1 / win chance)
BAND_EDGES = (.5, .6, .7, .8)                     # the favourite's win chance
MARKET = ROOT / "_uefa" / "market.json"
MARKET_UPCOMING = ROOT / "_uefa" / "market_upcoming.json"
MARKET_CLOSE = ROOT / "_uefa" / "market_close.json"      # read five minutes before kick-off (scripts/uefa_closing.py, 10 Dec 2026)
TIE_STATES = {1: "Home side leading", 0: "Level", -1: "Home side trailing"}


def context(matches):
    """Per match id: the home side's expected score from Elo-style ratings built only from earlier UEFA results (no
    look-ahead; goal margin counts, no home advantage in a final), and for knockout ties the leg (1 or 2) and, for a
    second leg, the home side's lead after the first leg (+1 leading, 0 level, -1 trailing)."""
    played = sorted((m for m in matches if m.get("status") == "Played" and ((m.get("scores") or {}).get("ft") or {}).get("home") is not None),
                    key=lambda m: (day(m), m.get("time") or ""))
    rating, out = {}, defaultdict(dict)
    for m in played:
        h, a = m["home"]["id"], m["away"]["id"]
        for t in (h, a):
            rating.setdefault(t, ELO_SEED.get(m["comp"], 1500))
        we = 1 / (1 + 10 ** (-(rating[h] + (0 if m.get("stage") == "Final" else ELO_HOME) - rating[a]) / 400))
        out[m["id"]]["we"] = we
        gd = m["scores"]["ft"]["home"] - m["scores"]["ft"]["away"]
        g = 1 if abs(gd) <= 1 else 1.5 if abs(gd) == 2 else (11 + abs(gd)) / 8
        delta = ELO_K * g * ((1 if gd > 0 else .5 if gd == 0 else 0) - we)
        rating[h] += delta
        rating[a] -= delta
    # pair the legs from every knockout game, scheduled ones too, so a played first leg counts as one before its return
    # leg is played (Codex review, PR #49)
    done = {m["id"] for m in played}
    ties = defaultdict(list)
    for m in matches:
        if m.get("stage") not in ("League Stage", "Final") and m.get("home") and m.get("away"):
            ties[(m["comp"], m["season"], m.get("stage"), frozenset((m["home"]["id"], m["away"]["id"])))].append(m)
    for legs in ties.values():
        if len(legs) != 2:
            continue
        l1, l2 = sorted(legs, key=lambda m: (day(m), m.get("time") or ""))
        if l1["id"] not in done:
            continue
        out[l1["id"]]["leg"] = 1
        if l2["id"] in done:
            lead = l1["scores"]["ft"]["away"] - l1["scores"]["ft"]["home"]   # the second-leg hosts were the first-leg visitors
            out[l2["id"]].update(leg=2, tie=(lead > 0) - (lead < 0))
    return out


def band(p_fav):
    return sum(p_fav >= e for e in BAND_EDGES)


_market = None


def last_reads(*files):
    """{match id: its newest reading} of the feed, from the three-hourly file and the one read just before kick-off."""
    out = {}
    for f in files or (MARKET_UPCOMING, MARKET_CLOSE):
        for k, v in (json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}).items():
            if k not in out or v["read"] > out[k]["read"]:          # same "2026-12-10T17:40Z" form in both, so text order is time order
                out[k] = v
    return out


def market(mid):
    """The game's fair [home, draw, away] chances, or None: collected closing odds first, else the last feed read."""
    global _market
    if _market is None:
        _market = {k: v["p"] for k, v in last_reads().items()}
        if MARKET.exists():
            _market.update(json.loads(MARKET.read_text(encoding="utf-8")))
    return _market.get(mid)


STAGES = ["Matchday 1", "Matchday 2", "Matchday 3", "Matchday 4", "Matchday 5", "Matchday 6", "Matchday 7", "Matchday 8",
          "Knockout play-offs", "Round of 16", "Quarter-finals", "Semi-finals", "Final",
          "Preliminary round", "Qualifying round 1", "Qualifying round 2", "Qualifying round 3", "Qualifying play-off"]
KO_STAGES = {"Knockout Round Play-offs": 8, "8th Finals": 9, "Quarter-finals": 10, "Semi-finals": 11, "Final": 12,
             "1st Qualifying Round": 14, "2nd Qualifying Round": 15, "3rd Qualifying Round": 16, "Play-offs": 17}


def stage_code(m):
    """Index into STAGES: league-phase matchday 1-8, then the knockout rounds."""
    if m.get("stage") == "League Stage":
        try:
            return min(max(int(m.get("week") or 1), 1), 8) - 1
        except ValueError:
            return 0
    if re.search(r"Preliminary", m.get("stage") or "", re.I):
        return 13
    return KO_STAGES.get(m.get("stage"), 8)


def build_rows(matches):
    """Played matches with a referee, settled: the rows every page is made from."""
    rows = []
    ctx = context(matches)
    for m in matches:
        if m.get("status") != "Played":
            continue
        ref = main_ref(m)
        if not ref:
            continue
        s = settle(m)
        ft = ((m.get("scores") or {}).get("ft") or {})
        fh, fa = s["fouls"]["h"], s["fouls"]["a"]
        rows.append({
            "id": m["id"], "comp": "QUAL" if is_qualifying(m.get("stage")) else m["comp"], "comp_from": m["comp"],
            "season": m["season"], "stage": m.get("stage") or "",
            "date": day(m), "home": m["home"]["name"], "away": m["away"]["name"],
            "score": f"{ft.get('home', '')}–{ft.get('away', '')}" if ft else "",
            "ref_id": ref["id"], "ref": ref["name"],
            "hp": s["pts"]["h"], "ap": s["pts"]["a"], "pts": s["pts"]["h"] + s["pts"]["a"],
            "yc": s["yc"]["h"] + s["yc"]["a"], "rc": s["rc"]["h"] + s["rc"]["a"],
            "p1": s["half"][0], "p2": s["half"][1], "b": s["buckets"],
            "fouls": (fh + fa) if fh is not None and fa is not None else None,
            "excluded": s["excluded"], "et": s["extra_time"], "first": s["first"], "unchecked": s["unchecked"],
            # per side, for the clubs-by-country page and the team pages
            "sides": {k: {"club": m[nm]["name"], "id": m[nm]["id"], "country": club_country((m[nm].get("country") or {}).get("name") or ""),
                          "yc": s["yc"][k], "rc": s["rc"][k], "fouls": s["fouls"][k], "halves": s["halfs"][k]}
                      for k, nm in (("h", "home"), ("a", "away"))},
        })
        c = ctx.get(m["id"], {})
        we = c.get("we", .5)
        mk = market(m["id"])
        fav = ("h" if mk[0] >= mk[2] else "a") if mk else ("h" if we >= .5 else "a")
        rows[-1].update(we=we, mk=mk, band=band(max(mk[0], mk[2])) if mk else None, fav=fav, leg=c.get("leg", 0), tie=c.get("tie"),
                        stage_code=stage_code(m))
    rows.sort(key=lambda r: (r["date"], r["home"]))
    return rows


def baselines(rows):
    """Average card count per match in each competition-season: what a referee's games are compared with."""
    acc = defaultdict(lambda: [0, 0])
    for r in rows:
        a = acc[(r["comp"], r["season"])]
        a[0] += r["pts"]; a[1] += 1
    return {k: v[0] / v[1] for k, v in acc.items()}


def summary(rs, base):
    """A referee's (or any set of games') record."""
    n = len(rs)
    if not n:
        return None
    pts = [r["pts"] for r in rs]
    exp = sum(base[(r["comp"], r["season"])] for r in rs)
    avg_exp = exp / n
    mean = sum(pts) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in pts) / (n - 1)) if n > 1 else 0.0
    fouled = [r for r in rs if r["fouls"] is not None]
    fouls = sum(r["fouls"] for r in fouled)
    cards_in_fouled = sum(r["yc"] + r["rc"] for r in fouled)
    dist = [0] * 10
    for x in pts:
        dist[min(x, 9)] += 1
    return {
        "n": n, "pts": sum(pts), "avg": mean, "sd": sd,
        "yc": sum(r["yc"] for r in rs) / n, "rc": sum(r["rc"] for r in rs) / n,
        "hp": sum(r["hp"] for r in rs) / n, "ap": sum(r["ap"] for r in rs) / n,
        "p1": sum(r["p1"] for r in rs) / n, "p2": sum(r["p2"] for r in rs) / n,
        "fouls": fouls / len(fouled) if fouled else None,
        "per_foul": cards_in_fouled / fouls if fouls else None,
        # roadmap Step 7 (29 Nov 2026): pooled over games with fouls for both teams (totals over totals)
        "n_fouls": len(fouled),
        "units_per100": 100 * sum(r["pts"] for r in fouled) / fouls if fouls else None,
        "yc_per100": 100 * sum(r["yc"] for r in fouled) / fouls if fouls else None,
        "home_fouls": sum(r["sides"]["h"]["fouls"] for r in fouled) / len(fouled) if fouled else None,
        "away_fouls": sum(r["sides"]["a"]["fouls"] for r in fouled) / len(fouled) if fouled else None,
        "over": {ln: sum(x > ln for x in pts) / n for ln in LINES},
        "dist": dist, "b": [sum(r["b"][i] for r in rs) / n for i in range(6)],
        "exp": avg_exp, "index_raw": mean / avg_exp if avg_exp else None,
        "index": (sum(pts) + SHRINK * avg_exp) / (exp + SHRINK * avg_exp) if avg_exp else None,
        "first": sorted(r["first"] for r in rs if r["first"] is not None),
    }


SAMPLE_LABELS = [(40, "Larger sample"), (20, "Moderate sample"), (10, "Developing sample"), (5, "Limited sample"), (1, "Very limited sample")]


def sample_label(n):
    """Presentation labels by number of games (brief, 29 Nov 2026): guidelines, not tested reliability limits."""
    return next(lb for k, lb in SAMPLE_LABELS if n >= k)


def reliability(n):
    note = ("treat these numbers as a first impression." if n < 10 else
            "averages can still move by half a card or more." if n < 20 else
            "one referee's card average still carries real noise.")
    return f"{sample_label(n)} ({n} game{'s' if n != 1 else ''}): {note}"


# Student t, 95th percentile by degrees of freedom: the 90% range for a referee's average card count. The normal 1.645 it
# replaced covered the true average in only 77% (3 games) to 86% (10 games) of resampled referee records; t covers ~90%
# at every size, a bootstrap less (Phase 1 audit, 29 Nov 2026).
T95 = [None, 6.314, 2.920, 2.353, 2.132, 2.015, 1.943, 1.895, 1.860, 1.833, 1.812, 1.796, 1.782, 1.771, 1.761, 1.753, 1.746,
       1.740, 1.734, 1.729, 1.725, 1.721, 1.717, 1.714, 1.711, 1.708, 1.706, 1.703, 1.701, 1.699, 1.697]


def t95(df):
    return T95[df] if df < len(T95) else 1.645 + 1.6 / df


# ---------------------------------------------------------------- html

esc = html.escape


def f1(x):
    return "–" if x is None else f"{x:.1f}"


def f2(x):
    return "–" if x is None else f"{x:.2f}"


def pct(x):
    return "–" if x is None else f"{round(100 * x)}%"


def fdate_short(d):
    try:
        return datetime.fromisoformat(d).strftime("%d %b %Y").lstrip("0")
    except ValueError:
        return d


CSS = """
:root{--an-wrap:1180px}*{box-sizing:border-box}body{margin:0;background:var(--an-paper);color:var(--an-ink);font:19px/1.6 var(--an-body)}a{color:inherit}
.wrap{max-width:1180px;margin:auto;padding:28px 16px 80px}
.eyebrow{font:600 14px/1.4 var(--an-mono);letter-spacing:.1em;text-transform:uppercase;color:var(--an-muted)}
.intro h1,.intro h2{font:400 40px/1.08 var(--an-display);margin:4px 0 10px}.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}.lede{color:var(--an-muted);max-width:72ch;margin:0}
.section{margin-top:44px}.section-head{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap;margin-bottom:14px}
.section-head h2{font:400 32px/1.1 var(--an-display);margin:0}.desc{font-size:16px;color:var(--an-muted);margin:0 0 14px;max-width:80ch}
.metric-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.metric-grid.m5{grid-template-columns:repeat(5,minmax(0,1fr))}
.metric,.panel{background:var(--an-soft);border:1px solid var(--an-rule);border-radius:10px}
.metric{padding:15px 16px}.metric strong{display:block;font:400 34px/1.1 var(--an-display);margin:6px 0 2px}.metric small{color:var(--an-muted);font-size:15px}
.panel{padding:20px;min-width:0}.panel h3{font:400 26px var(--an-display);margin:0 0 6px}
.cols{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.cols3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}
.scroll{overflow-x:auto;position:relative}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th{text-align:left;color:var(--an-muted);font:600 14px var(--an-mono);letter-spacing:.07em;text-transform:uppercase;padding:10px 8px;border-bottom:1px solid var(--an-rule);white-space:nowrap}
td{padding:10px 8px;border-bottom:1px solid color-mix(in srgb,var(--an-rule) 70%,transparent);font-size:17px}
td.n,th.n{text-align:right;font-family:var(--an-mono);font-size:16px;white-space:nowrap}
th.sort{cursor:pointer}th.sort:hover{color:var(--an-ink)}th.sort[aria-sort]{color:var(--an-accent)}
td a{text-decoration:none;border-bottom:1px solid var(--an-accent-line)}td a:hover{color:var(--an-accent)}
.ctry{color:var(--an-muted);font-size:max(14px,.9em);font-weight:400;margin-left:.35em;white-space:nowrap}.muted{color:var(--an-muted)}.small{font-size:15px}
.controls{display:flex;flex-wrap:wrap;gap:10px 16px;align-items:center;margin:0 0 14px}
.seg{display:flex;flex-wrap:wrap;gap:6px}
.chip{background:none;border:1px solid var(--an-rule);border-radius:999px;color:var(--an-muted);font:500 15px var(--an-mono);padding:6px 13px;cursor:pointer}
.chip:hover{color:var(--an-ink)}.chip.on{background:var(--an-accent);border-color:var(--an-accent);color:var(--an-on-accent)}
select,input[type=search],input[type=number]{background:var(--an-paper);color:var(--an-ink);border:1px solid var(--an-rule);border-radius:8px;padding:8px 11px;font:16px var(--an-body)}
input[type=search]{min-width:min(340px,100%)}
.bars{display:grid;gap:6px}.bars .row{display:grid;grid-template-columns:76px minmax(0,1fr) 64px;gap:10px;align-items:center;font:15px var(--an-mono);color:var(--an-muted)}
.bars .track{height:14px;background:color-mix(in srgb,var(--an-rule) 55%,transparent);border-radius:4px;overflow:hidden}
.bars .fill{display:block;height:100%;background:var(--an-accent);border-radius:0 4px 4px 0}
.bars .v{text-align:right;color:var(--an-ink)}
.cols-chart{display:flex;align-items:flex-end;gap:4px;height:170px;padding-top:24px;border-bottom:1px solid var(--an-rule)}
.cols-chart span{flex:1;background:var(--an-accent);border-radius:4px 4px 0 0;min-height:2px;position:relative}
.cols-chart span:hover{opacity:.8}.cols-chart span i{position:absolute;bottom:100%;left:50%;transform:translateX(-50%);padding-bottom:3px;font:normal 14px var(--an-mono);color:var(--an-ink);white-space:nowrap}
@media(max-width:520px){.cols-chart span i{font-size:14px}}
.cols-x{display:flex;gap:4px;font:14px var(--an-mono);color:var(--an-muted);margin-top:5px}.cols-x span{flex:1;text-align:center}
.tag{display:inline-block;font:500 14px var(--an-mono);letter-spacing:.05em;border:1px solid var(--an-rule);border-radius:6px;padding:1px 7px;color:var(--an-muted);margin-right:4px}
.idx-up{color:var(--an-ink)}.idx-down{color:var(--an-muted)}
.note{color:var(--an-muted);font-size:15px;line-height:1.6;margin:12px 0 0}
.method p,.method li{max-width:78ch}.method details{margin:4px 0 14px;max-width:78ch}.method summary{cursor:pointer;color:var(--an-muted);font-size:16px}.method details p{font-size:17px;color:var(--an-muted)}.method h3{font:400 24px var(--an-display);margin:22px 0 6px}
.dir{columns:3 240px;column-gap:24px;padding:0;margin:0;list-style:none}.dir li{break-inside:avoid;padding:5px 0;border-bottom:1px solid color-mix(in srgb,var(--an-rule) 60%,transparent);font-size:17px}
.dir a{text-decoration:none}.dir a:hover{color:var(--an-accent)}.dir small{color:var(--an-muted);font:14px var(--an-mono);margin-left:6px}
.appt{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(340px,100%),1fr));gap:12px}
.appt .panel h3{font-size:23px}.appt .facts{display:flex;flex-wrap:wrap;gap:6px 16px;font:15px var(--an-mono);color:var(--an-muted);margin-top:8px}.appt .facts b{color:var(--an-ink);font-weight:500}
.exp{background:none;border:0;padding:0;color:inherit;font:inherit;cursor:pointer;text-align:left}.crow{cursor:pointer}.crow:hover td{background:color-mix(in srgb,var(--an-soft) 80%,transparent)}
.rrow td{font-weight:700;border-top:2px solid var(--an-rule)}
.club td{font-size:15.5px;color:var(--an-muted);background:var(--an-soft)}.club td:first-child{padding-left:26px}
.nextlist{margin:0;padding-left:20px}.nextlist li{padding:4px 0}
.foot{margin-top:50px;color:var(--an-muted);font-size:15px;border-top:1px solid var(--an-rule);padding-top:16px}
@media(max-width:860px){.metric-grid,.metric-grid.m5{grid-template-columns:repeat(2,minmax(0,1fr))}.cols,.cols3{grid-template-columns:1fr}.intro h1,.intro h2{font-size:32px}}
"""

TABS = [("overview", URL, "Overview"), ("appointments", URL + "appointments/", "Appointments"), ("projections", URL + "projections/", "Projections"),
        ("countries", URL + "countries/", "Countries"), ("teams", URL + "teams/", "Teams"), ("competitions", URL + "competitions/", "Competitions"), ("rankings", URL + "rankings/", "Referees Rankings"),
        ("leagues", URL + "leagues/", "Leagues"), ("method", URL + "method/", "Method")]


def page(*, path, title, h1, desc, body, tab, script="", kicker="Football · Cards and Referees", tabs=None):
    from head_nav import menu
    canonical = SITE + path
    tabs = "".join(f'<a{" class=\"on\"" if k == tab else ""} href="{h}">{l}</a>' for k, h, l in (tabs or TABS))
    home_h1 = f"<h1>{esc(h1)}</h1>" if path == URL else "Cards and Referees"
    if path != URL:   # the intro's title is the page's one h1
        body = re.sub(r'(<section class="intro">.*?)<h2>(.*?)</h2>', lambda m: m.group(1) + '<h1>' + m.group(2) + '</h1>', body, count=1, flags=re.S)
    ld = {"@context": "https://schema.org", "@type": "WebPage", "url": canonical, "name": title, "description": desc,
          "inLanguage": "en", "isPartOf": {"@id": SITE + "/#website"}}
    return f"""<!doctype html>
<html lang="en" data-site="football">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{canonical}">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{canonical}">
<meta property="og:type" content="website">
<meta property="og:image" content="{SITE}/og.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/favicon.png" type="image/png" sizes="64x64">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Hanken+Grotesk:wght@400;500;600;700&display=swap">
<link rel="stylesheet" href="/assets/an.css?v=5">
<style>{CSS}</style>
</head>
<body>
<nav class="an-sitebar" aria-label="Main site"><div><a href="/books/">Books</a><a href="/projects/">Projects</a><a href="/about/">About</a><a href="/" aria-label="Main site">⌂</a></div></nav>
{menu(URL)}
<header class="an-head"><div><a class="an-home" href="{URL}">{home_h1}</a><a class="an-brand" href="{URL}"><svg class="an-mark" aria-hidden="true"><use href="/assets/marks.svg#football"/></svg><span><small class="an-kicker">{esc(kicker)}</small></span></a><nav class="an-tabs" aria-label="Sections">{tabs}</nav></div></header>
<main class="wrap">
{body}
</main>
{script}
<script>/* sortable headings work from the keyboard too */
const kbSort = () => document.querySelectorAll('th.sort:not([tabindex])').forEach(th => th.tabIndex = 0);
kbSort(); new MutationObserver(kbSort).observe(document.querySelector('main'), {{childList: true, subtree: true}});
document.addEventListener('keydown', e => {{ const th = e.target.closest && e.target.closest('th.sort');
  if (th && (e.key === 'Enter' || e.key === ' ')) {{ e.preventDefault(); th.click(); }} }});</script>
</body></html>
"""


def fit(*options, limit=70):
    """The first title that fits in a search result (about 70 characters), else the shortest."""
    return next((o for o in options if len(o) <= limit), min(options, key=len))


def bars(values, labels, fmt=f1, title=""):
    top = max(values) or 1
    rows = "".join(
        f'<div class="row" title="{esc(title)}{esc(l)}: {fmt(v)}"><span>{esc(l)}</span><span class="track">'
        f'<span class="fill" style="width:{100 * v / top:.1f}%"></span></span><span class="v">{fmt(v)}</span></div>'
        for v, l in zip(values, labels))
    return f'<div class="bars">{rows}</div>'


def columns(counts, labels, unit="games"):
    top = max(counts) or 1
    total = sum(counts) or 1
    cols = "".join(f'<span style="height:{100 * c / top:.1f}%" title="{esc(l)} cards: {c} {unit} ({round(100 * c / total)}%)"><i>{round(100 * c / total)}%</i></span>'
                   for c, l in zip(counts, labels))
    xs = "".join(f"<span>{esc(l)}</span>" for l in labels)
    return f'<div class="cols-chart" role="img" aria-label="Distribution of match card counts">{cols}</div><div class="cols-x">{xs}</div>'


def comp_tags(comps):
    return "".join(f'<span class="tag">{"Qualifying" if c == "QUAL" else c}</span>' for c in COMP_ORDER if c in comps)


# ---------------------------------------------------------------- data files (Phase 1, 29 Nov 2026)
LEDGER = ROOT / "_uefa" / "card_ledger.json"          # every card event of every played game and how it settles
CONTEXT = ROOT / "_uefa" / "match_context.json"       # per played game: market chances, favourite, two-legged tie detail


def ledger(matches):
    """One row per card event, read straight from the raw feed (never changed) plus the settlement decision, so other
    settlement conventions can be rebuilt later without collecting again."""
    out = []
    for m in sorted(matches, key=lambda m: (day(m), m["id"])):
        if m.get("status") != "Played":
            continue
        for c in sorted(m.get("cards") or [], key=_key):
            pid, cid = c.get("playerId"), c.get("contestantId")
            team = (m.get("teams") or {}).get(cid) or {}
            on = [sb for sb in m.get("subs") or [] if pid and sb.get("playerOnId") == pid]
            off = [sb for sb in m.get("subs") or [] if pid and sb.get("playerOffId") == pid]
            role = ("staff" if not pid else "starter" if pid in team.get("start", []) else
                    "substitute" if pid in team.get("bench", []) else "unknown" if not team else "not in line-ups")
            units, why, flags = card_status(m, c)
            out.append({"match": m["id"], "date": day(m), "team": cid, "player": pid, "official": c.get("teamOfficialId"),
                        "type": c.get("type"), "period": c.get("periodId"), "minute": c.get("timeMin"),
                        "clock": c.get("timeMinSec"), "timestamp": c.get("timestamp"), "reason": c.get("cardReason"),
                        "role": role, "came_on": on[0].get("timeMin") if on else None, "went_off": off[0].get("timeMin") if off else None,
                        "eligible": why is None, "units": units, "excluded": why, "flags": flags})
    return out


def tie_detail(matches):
    """Second legs: the first leg, its score, and the second-leg hosts' goal difference before kick-off."""
    played = {m["id"] for m in matches if m.get("status") == "Played" and ((m.get("scores") or {}).get("ft") or {}).get("home") is not None}
    ties = defaultdict(list)
    for m in matches:
        if m.get("stage") not in ("League Stage", "Final") and m.get("home") and m.get("away"):
            ties[(m["comp"], m["season"], m.get("stage"), frozenset((m["home"]["id"], m["away"]["id"])))].append(m)
    out = {}
    for legs in ties.values():
        if len(legs) != 2:
            continue
        l1, l2 = sorted(legs, key=lambda m: (day(m), m.get("time") or ""))
        if l1["id"] not in played:
            continue
        ft = l1["scores"]["ft"]
        out[l1["id"]] = {"leg": 1, "other_leg": l2["id"]}
        gd = ft["away"] - ft["home"]          # the second-leg hosts were the first-leg visitors
        out[l2["id"]] = {"leg": 2, "other_leg": l1["id"], "first_leg_score": f'{ft["home"]}-{ft["away"]}',
                         "home_gd_before": gd, "home_situation": ("leading by 3+" if gd >= 3 else "leading by 2" if gd == 2 else
                                                                  "leading by 1" if gd == 1 else "level" if gd == 0 else
                                                                  "trailing by 1" if gd == -1 else "trailing by 2" if gd == -2 else "trailing by 3+")}
    return out


def match_context_file(rows, matches):
    td = tie_detail(matches)
    out = {}
    for r in rows:
        mk = r["mk"]
        out[r["id"]] = {"date": r["date"], "comp": r["comp"], "comp_entered": r["comp_from"], "season": r["season"], "stage": r["stage"],
                        "p_home": mk[0] if mk else None, "p_draw": mk[1] if mk else None, "p_away": mk[2] if mk else None,
                        "favourite": r["fav"] if mk else None, "p_favourite": max(mk[0], mk[2]) if mk else None,
                        "band": BANDS[r["band"]] if r["band"] is not None else None,
                        "elo_home_expected": round(r["we"], 4), **td.get(r["id"], {"leg": 0})}
    return out


COVERAGE = {}
FOUL_ALL = {}      # every referee's games pooled: the reference on the profiles' foul panel


def coverage(rows, matches, led):
    """Data coverage for the Method section, recomputed at every build (no hand-typed counts)."""
    played = [m for m in matches if m.get("status") == "Played"]
    by = defaultdict(lambda: defaultdict(int))
    for r in rows:
        by[COMPS[r["comp"]] if r["comp"] != "QUAL" else COMPS[r["comp_from"]] + " qualifying"][r["season"]] += 1
    flags = defaultdict(int)
    for x in led:
        for f in x["flags"]:
            flags[f] += 1
    now = datetime.now(timezone.utc)
    return {"played": len(played), "settled": len(rows), "no_ref": sum(1 for m in played if not main_ref(m)),
            "other_status": sum(1 for m in matches if m.get("status") not in ("Played", "Fixture", "Playing")),
            "upcoming": sum(1 for m in matches if m.get("status") in ("Fixture", "Playing") and kickoff(m) and kickoff(m) >= now),
            "refs": len({r["ref_id"] for r in rows}), "odds": sum(r["mk"] is not None for r in rows),
            "fouls": sum(r["fouls"] is not None for r in rows),
            "lineups": sum(1 for m in played if m.get("teams")),
            "whistle": sum(1 for m in played if any(p.get("id") == 2 and p.get("end") for p in m.get("period_times") or [])),
            "cards": len(led), "counted": sum(x["eligible"] for x in led),
            "excluded": {k: sum(1 for x in led if x["excluded"] == k) for k in sorted({x["excluded"] for x in led if x["excluded"]})},
            "flags": dict(flags), "by": {k: dict(v) for k, v in by.items()}, "seasons": sorted({r["season"] for r in rows}),
            "first": min(r["date"] for r in rows), "last": max(r["date"] for r in rows)}


def coverage_html():
    c = COVERAGE
    if not c:
        return ""
    se = c["seasons"]
    order = [COMPS[k] for k in MAIN] + [COMPS[k] + " qualifying" for k in MAIN]
    trs = "".join(f'<tr><td>{esc(k)}</td>' + "".join(f'<td class="n">{c["by"].get(k, {}).get(x, 0):,}</td>' for x in se) +
                  f'<td class="n"><b>{sum(c["by"].get(k, {}).values()):,}</b></td></tr>' for k in order if k in c["by"])
    pc_ = lambda a, b: f"{a:,} of {b:,} ({round(100 * a / b) if b else 0}%)"
    ex, fl = c["excluded"], c["flags"]
    items = [("Closing match odds", pc_(c["odds"], c["settled"])),
             ("Fouls for both teams", pc_(c["fouls"], c["settled"])),
             ("Line-ups and substitutions", pc_(c["lineups"], c["played"])),
             ("Exact time of the final whistle", pc_(c["whistle"], c["played"])),
             ("Card events recorded", f'{c["cards"]:,}, of which {c["counted"]:,} count'),
             ("Left out: extra time or shoot-out", f'{ex.get("extra time or shoot-out", 0):,}'),
             ("Left out: staff, not players", f'{ex.get("not a player (staff)", 0):,}'),
             ("Left out: player not on the pitch", f'{ex.get("not on the pitch", 0):,}'),
             ("Left out: after the final whistle", f'{ex.get("after the final whistle", 0):,}'),
             ("Uncertain, counted: card and substitution at the same second", f'{fl.get("card and substitution at the same second", 0)}'),
             ("Uncertain, counted: booked on the bench, came on only in extra time", f'{fl.get("booked before coming on; came on only in extra time", 0)}'),
             ("Played games without a named referee (left out)", f'{c["no_ref"]}'),
             ("Games awarded, not played out (left out)", f'{c["other_status"]}')]
    rows_ = "".join(f'<tr><td>{esc(a)}</td><td class="n">{esc(b)}</td></tr>' for a, b in items)
    head = "".join(f'<th class="n">{x.replace("-", "–")}</th>' for x in se)
    return (f'<h3>Data coverage</h3><p>Recounted at every update: {c["settled"]:,} played games with a referee, from '
            f'{fdate_short(c["first"])} to {fdate_short(c["last"])}, {c["refs"]} referees, and {c["upcoming"]} games still to play.</p>'
            f'<div class="scroll"><table><thead><tr><th>Competition</th>{head}<th class="n">All</th></tr></thead><tbody>{trs}</tbody></table></div>'
            f'<div class="scroll"><table><thead><tr><th>Item</th><th class="n">Count</th></tr></thead><tbody>{rows_}</tbody></table></div>')


def write_json(path, data):
    """One row per line, so a refresh changes only the lines of new games in git; written only when it changes."""
    dump = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    if isinstance(data, dict):
        text = "{\n" + ",\n".join(f"{dump(k)}:{dump(v)}" for k, v in data.items()) + "\n}\n"
    else:
        text = "[\n" + ",\n".join(dump(x) for x in data) + "\n]\n"
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- pages

def build(matches):
    rows = build_rows(matches)
    base = baselines(rows)
    led = ledger(matches)
    write_json(LEDGER, led)
    COVERAGE.update(coverage(rows, matches, led))
    write_json(CONTEXT, match_context_file(rows, matches))
    sit_avg = situation_averages(rows)
    FOUL_ALL.update(summary(rows, base))
    sides_all = sides(rows)
    by_ref = defaultdict(list)
    names = {}
    for r in rows:
        by_ref[r["ref_id"]].append(r)
        names[r["ref_id"]] = r["ref"]
    # one slug per referee; a clash (two referees with one name) gets the Opta id's start
    slugs, used = {}, defaultdict(list)
    for rid, nm in names.items():
        used[slugify(nm)].append(rid)
    for s, ids in used.items():
        for rid in ids:
            slugs[rid] = s if len(ids) == 1 else f"{s}-{rid[:5]}"

    now = datetime.now(timezone.utc)
    upcoming = []
    for m in matches:
        ko = kickoff(m)
        if m.get("status") in ("Fixture", "Playing") and ko and ko >= now.replace(hour=0, minute=0, second=0):
            upcoming.append((ko, m, main_ref(m)))
    upcoming.sort(key=lambda x: x[0])
    nxt = {}
    for ko, m, ref in upcoming:
        if ref and ref["id"] not in nxt:
            nxt[ref["id"]] = (ko, m)
            if ref["id"] not in names:
                names[ref["id"]] = ref["name"]
                slugs.setdefault(ref["id"], slugify(ref["name"]))

    seasons = sorted({r["season"] for r in rows})
    local = now.astimezone(ATHENS)
    updated = local.strftime("%d %b %Y").lstrip("0")
    written = []

    # ---- teams and matches (first: the referee profiles link to them)
    assign_slugs(matches)
    written += team_pages(rows, matches, slugs, names, updated)
    written += match_pages(rows, matches, slugs, updated)
    written += comp_pages(rows, matches, slugs, base, updated)

    # ---- referee profiles
    for rid, rs in by_ref.items():
        written.append(profile(rid, names[rid], slugs[rid], rs, base, nxt.get(rid), seasons, updated, sit_avg, sides_all,
                                      sum(r["rc"] > 0 for r in rows) / len(rows)))

    # ---- appointments
    written.append(appointments_page(upcoming, by_ref, base, slugs, updated))
    shown = sorted(((kickoff(m), m, main_ref(m)) for m in matches if m.get("status") in ("Fixture", "Playing", "Played") and kickoff(m) and kickoff(m) + KEEP_AFTER > now),
                   key=lambda x: x[0])
    written.append(projections_page(shown, slugs, f'{updated}, {local:%H:%M} Greek time'))

    # ---- clubs by country
    written.append(countries_page(rows, seasons, updated))

    # ---- dashboard
    written.append(dashboard(rows, base, by_ref, names, slugs, seasons, upcoming, updated))
    written.append(method_page(rows, updated))
    return rows, written


def write(rel, text):
    p = OUT / rel / "index.html" if rel else OUT / "index.html"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


APPT_LOG = ROOT / "_uefa" / "appointments.json"    # written by scripts/uefa_refresh.py: when each referee was first seen named
_appt_log = None


def appt_seen(mid):
    """'first seen ...' text for a game's named referee, from the appointment log (empty when not logged)."""
    global _appt_log
    if _appt_log is None:
        _appt_log = json.loads(APPT_LOG.read_text(encoding="utf-8")) if APPT_LOG.exists() else {}
    e = _appt_log.get(mid)
    if not e or e.get("first_run"):
        return ""
    t = datetime.strptime(e["first_seen_utc"], "%Y-%m-%dT%H:%MZ")
    changed = f' · changed {len(e["history"]) - 1}×' if len(e.get("history") or []) > 1 else ""
    return f'<span title="When this site first saw the referee named (it checks every few hours)">Named by {greek(t)}{changed}</span>'


def appt_card(ko, m, ref, by_ref, base, slugs):
    comp = COMPS.get(m["comp"], m["comp"])
    head = f'<p class="eyebrow">{comp} · {esc(m.get("stage") or "")}</p><h3>{f'<a href="{match_url(m["id"])}">' if match_url(m["id"]) else ""}{esc(m["home"]["name"])} – {esc(m["away"]["name"])}{"</a>" if match_url(m["id"]) else ""}</h3>'
    when = greek(ko)
    mk = market(m["id"])
    mk_html = (f'<div class="facts"><span>Market: home <b>{pct(mk[0])}</b> · draw <b>{pct(mk[1])}</b> · away <b>{pct(mk[2])}</b></span></div>'
               if mk else "")
    if not ref:
        return f'<article class="panel">{head}<div class="facts"><span>{when}</span><span>Referee not announced</span></div>{mk_html}</article>'
    rs = by_ref.get(ref["id"], [])
    s = summary(rs, base) if rs else None
    link = (f'<a href="{URL}{slugs[ref["id"]]}/">{esc(ref["name"])}</a>' if ref["id"] in slugs and rs else esc(ref["name"]))
    link += f' <span class="ctry">{esc(country(ref["id"]))}</span>' if country(ref["id"]) else ""
    facts = (f'<span>Games <b>{s["n"]}</b></span><span>Cards/game <b>{f1(s["avg"])}</b></span>'
             f'<span>Over 4.5 <b>{pct(s["over"][4.5])}</b></span>') if s else \
        '<span>No UEFA main-competition games since 2024–25</span>'
    seen = appt_seen(m["id"])
    seen_html = f'<div class="facts">{seen}</div>' if seen else ""
    return f'<article class="panel">{head}<p style="margin:6px 0 0">Referee {link}</p><div class="facts"><span>{when}</span>{facts}</div>{mk_html}{seen_html}</article>'


def appointments_page(upcoming, by_ref, base, slugs, updated):
    announced = [(ko, m, ref) for ko, m, ref in upcoming if ref]
    soon = upcoming[:24]
    if announced:
        cards = "".join(appt_card(ko, m, ref, by_ref, base, slugs) for ko, m, ref in announced)
        lead = f"<p class=\"desc\">{len(announced)} upcoming UEFA game{'s' if len(announced) != 1 else ''} with a referee named.</p>"
    else:
        cards = ""
        lead = ('<p class="desc">No referees have been named yet for the next UEFA matchday. UEFA usually announces them '
                'two or three days before kick-off; the page updates when the data does.</p>')
    nxt = "".join(appt_card(ko, m, ref, by_ref, base, slugs) for ko, m, ref in soon if not ref)
    body = f"""<section class="intro"><p class="eyebrow">Updated {updated}</p><h2>Upcoming referee appointments</h2>
<p class="lede">Who referees the next Champions League, Europa League and Conference League games, with each referee's card record in UEFA club competitions since 2024–25.</p></section>
<section class="section"><div class="section-head"><h2>Announced</h2></div>{lead}<div class="appt">{cards}</div></section>
{f'<section class="section"><div class="section-head"><h2>Next games, referee to come</h2></div><div class="appt">{nxt}</div></section>' if nxt else ''}
<p class="foot">Card counts: yellow 1, red 2, a second yellow counts only as its red. Normal time only. <a href="{URL}method/">How the numbers are made →</a></p>"""
    return write("appointments", page(path=URL + "appointments/", title="UEFA referee appointments: who referees the next European games",
                                       h1="Appointments", desc="Referee appointments for upcoming Champions League, Europa League and Conference League games, with each referee's card record.",
                                       body=body, tab="appointments"))


PROJ_METHOD = """<section class="section" id="how"><div class="section-head"><h2>How the projection is made</h2></div>
<div class="panel"><p>Every figure is a <b>card-point</b> total for the whole game: a yellow counts 1, a red 2, and a second yellow counts only as its red. Normal time only, players on the pitch only.</p>
<ol>
<li><b>Team cards (30%).</b> Each club's average card points in its UEFA games since 2024–25, together with the average its opponents got against it. Used once both clubs have 4 games.</li>
<li><b>Team countries' cards (30%).</b> The same two averages for all clubs from each club's country.</li>
<li><b>Referee cards (20%).</b> The referee's average card points a game, from 3 games on.</li>
<li><b>Referee with the same countries (20%).</b> The referee's average in games with a club from either of the two countries, from 4 such games on.</li>
<li><b>What is at stake.</b> The weighted average of the four is multiplied by what earlier games in the same situation produced. The situations are: a league-phase game with both clubs still racing for a place, one with a club whose place is settled, a first leg or single game, a second leg still open (two goals or fewer between the sides), and a second leg already decided.</li>
</ol>
<p>These are plain averages: nothing is pulled toward the average game. When a part has too few games it is left out and the others share its weight. That includes both referee parts until the referee is named. The home and away figures split the total by the clubs' and countries' averages, adjusted for hosts getting fewer cards than visitors.</p>
<p><b>From an average to chances.</b> The expected total is split into yellows and reds (reds at their share in earlier games) and each is treated as a random count. That gives the chance of every total, and so of over the line.</p>
<p><b>Reading the table.</b> A game stays in the table for two hours after kick-off, with its figures from before the game. Total, Home and Away set the model's expected card points against the market's, worked out from the book's card lines. The market figure is highlighted when the model is more than 20% away (▲ model higher, ▼ model lower). Line is the total-cards line whose over and under prices are closest to even. Value is what 1 staked would return on average if the model's chance were right (model chance × odds − 1); it is highlighted from 15%. The first time a game reaches that, its over or under is logged as a pick in the Live test and stays there at that line and those odds, even if the value later falls. Picks are graded on this site's card count. The book's counting rule is not confirmed yet, so its prices may count cards slightly differently from this site.</p>
<p><b>How it was tested.</b> The weights were set on games from January 2025 to June 2026, and every game was projected using only games played before it. On the 698 games of 2026–27 up to 9 December, the typical miss (root mean square error) was 2.13 card points, against 2.17 for the model used before, which pulled its figures toward the average. The gain came from the qualifying rounds. In the league phase the new model was slightly behind (2.10 against 2.08). Overall, the difference between the two is too small to rule out chance.</p>
<p><b>Known weaknesses.</b> On those 2026–27 games it ran 0.15 card points high on average, all of it in qualifying. Small samples count in full, so a referee with a few wild games moves the figure a lot. Only 44 past games had a club whose place was settled. It does not use the match odds, line-ups, injuries, derbies or a club's form outside Europe. The market's chance is its price with the margin taken out. These are estimates, not advice.</p></div></section>"""


# the whole Projections table fits the page (owner, 9 Dec 2026: no scrolling); on narrow screens each game is a block
PROJ_CSS = """<style>
:root{--an-wrap:1560px}.wrap{max-width:1560px}
.intro .controls{margin-top:18px}.desc{max-width:none}
.proj{background:var(--an-soft);border:1px solid var(--an-rule);border-radius:12px;padding:4px 10px 8px}
.proj table{width:100%;table-layout:auto}
.proj th{font-size:14px;letter-spacing:.04em;line-height:1.25;vertical-align:bottom;padding:9px 7px}
.proj th.grp{text-align:center;color:var(--an-ink);border-bottom:0;padding-bottom:2px}
.proj td{font-size:15.5px;padding:11px 7px;line-height:1.3;white-space:nowrap}
.proj td.n{font-size:15px}.proj td.ko{color:var(--an-muted)}.proj td.ko b{color:var(--an-ink);margin-left:8px}
.proj td.w{font-weight:600}.proj td.w a{border-bottom-color:transparent}.proj td.w a:hover{border-bottom-color:currentColor}
.proj tbody tr:last-child td{border-bottom:0}.proj tbody tr:not(.band):hover td{background:color-mix(in srgb,var(--an-accent) 7%,transparent)}
.proj .gs{border-left:1px solid var(--an-rule);padding-left:12px}
.proj td.hot span,.proj td.val span{display:inline-block;border-radius:6px;padding:3px 7px;margin:-3px -7px -3px 0}
.proj td.hot span{background:rgba(240,180,40,.22)}
.proj td.val span{background:color-mix(in srgb,var(--an-positive) 32%,transparent)}
.proj .band td{padding:20px 7px 8px;font-size:16px;font-weight:700;color:var(--an-positive)}.proj .band span{color:var(--an-muted);font-weight:500;margin-left:6px}
.metric-grid.live{grid-template-columns:repeat(3,minmax(0,1fr));max-width:820px;margin-bottom:18px}.byv{margin-bottom:18px}.byv table{width:100%;max-width:560px}
@media(max-width:560px){.metric-grid.live{gap:8px}.metric-grid.live .metric{padding:12px 10px}.metric-grid.live strong{font-size:26px}.metric-grid.live .eyebrow{letter-spacing:.02em}}
.proj .won{color:var(--an-positive)}.proj .lost{color:var(--an-negative)}
.picks td.n,.picks th.n{text-align:center}.picks td.val span{margin:-3px 0;min-width:62px}
@media(max-width:1420px){.proj th,.proj td{padding-left:4px;padding-right:4px}.proj .gs{padding-left:7px}.proj td{font-size:14px}.proj td.n{font-size:14px}.proj th{font-size:14px;letter-spacing:0}.proj td.ko b{margin-left:4px}.proj{padding-left:6px;padding-right:6px}
.all th.n,.all td.n{padding-left:3px;padding-right:3px}.all .n.gs{padding-left:6px}.all td.hot span,.all td.val span{padding:3px 4px;margin:-3px -4px}.all tr>:last-child.n{padding-right:6px}}
@media(max-width:1340px){.all td.w,.all td.rf{white-space:normal}}
@media(max-width:1080px){
.proj{padding:0 14px}.proj table,.proj tbody{display:block}.proj thead{display:none}
.proj tbody tr{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px 6px;padding:16px 0;border-bottom:1px solid var(--an-rule)}
.proj tbody tr[hidden]{display:none}
.proj tbody tr td{display:block;border:0!important;padding:0!important;text-align:left!important;min-width:0;white-space:normal}
.proj tbody td.w{grid-column:1/-1;order:-1;font-size:17px}.proj tbody td.h2{grid-column:span 2}.proj tbody td.ln{grid-column:1}
.proj td[data-l]::before{content:attr(data-l);display:block;font-size:14px;line-height:1.25;color:var(--an-muted);font-family:var(--an-body);font-weight:400}
.proj.proj td.hot span,.proj.proj td.val span{margin:2px 0 0;min-width:0;padding:2px 6px}
.picks tbody tr{grid-template-columns:1.6fr repeat(4,minmax(0,1fr))}.picks tbody td.rf{grid-column:span 3}
.proj tbody tr.band{display:block;padding:18px 0 6px}
}
</style>"""

# the competition pills: they hide the other competitions' rows, in the picks too, and recount the picks in each value band
PROJ_JS = r"""<script>
(() => {
const rows = [...document.querySelectorAll('.proj tr[data-c]')], btns = [...document.querySelectorAll('[data-pc]')];
let c = 'all';
// a game leaves the All games table two hours after kick-off (data-end), also between two refreshes of the page
const over = r => r.dataset.end && Date.now() / 1000 >= +r.dataset.end;
const show = () => {
  rows.forEach(r => { r.hidden = over(r) || (c !== 'all' && r.dataset.c !== c); });
  btns.forEach(b => {
    const n = rows.filter(r => r.dataset.end && !over(r) && (b.dataset.pc === 'all' || r.dataset.c === b.dataset.pc)).length;
    b.textContent = b.textContent.replace(/\d+$/, n);
  });
  const none = document.getElementById('none');
  if (none) none.hidden = rows.some(r => r.dataset.end && !over(r));
  document.querySelectorAll('[data-band]').forEach(x => {
    const n = rows.filter(r => r.dataset.b === x.dataset.band && !r.hidden).length;
    x.textContent = `${n} pick${n === 1 ? '' : 's'}`;
  });
};
btns.forEach(b => b.addEventListener('click', () => {
  c = b.dataset.pc;
  btns.forEach(x => { x.classList.toggle('on', x === b); x.setAttribute('aria-pressed', x === b); });
  show();
}));
show();
setInterval(show, 60000);
})();
</script>"""


KEEP_AFTER = timedelta(hours=2)      # a game stays on the Projections page this long after kick-off (owner, 10 Dec 2026)
VALUE_BANDS = ((30, "30% or more"), (25, "25% to 29%"), (20, "20% to 24%"), (15, "15% to 19%"))      # owner, 9 Dec 2026


def value_band(x):
    """The band of a value (model chance × odds − 1), by the whole percentage the page shows; None under 15%."""
    return None if x is None else next((b for b, _ in VALUE_BANDS if round(100 * x) >= b), None)


def proj_pct(x):
    return "–" if x is None else f"{round(100 * x)}%"


def proj_odds(x):
    return "–" if x is None else f"{x:.2f}"


def proj_value(x):
    if x is None:
        return "–"
    s = f'{"+" if x > 0 else "−" if x < 0 else ""}{abs(round(100 * x))}%'
    return f"<b>{s}</b>" if x > 0 else s


def proj_cell(label, html, cls="", v=None):
    return f'<td class="n{cls}" data-l="{label}"{"" if v is None else f' data-v="{v}"'}><span>{html}</span></td>'


def proj_lead(ko, mid, home, away, rid, rname, slugs):
    """The first three cells of a game's row: kick-off, game and referee."""
    game = f"{esc(home)} – {esc(away)}"
    if match_url(mid):
        game = f'<a href="{match_url(mid)}">{game}</a>'
    rname = f'<a href="{URL}{slugs[rid]}/">{esc(rname)}</a>' if rid in slugs else esc(rname)
    return (f'<td class="h2 ko" data-l="Kick-off (GR)" data-v="{ko.strftime("%Y%m%d%H%M")}">{re.sub(r", (.+)", r" <b>\1</b>", greek(ko, label=""))}</td><td class="w">{game}</td>'
            f'<td class="h2 rf" data-l="Referee">{rname}</td>')


def picks_sections(slugs, log=None):
    """The live test (owner, 10 Dec 2026): the record and the open picks by value, then the settled ones. All from the pick
    log (uefa_card_picks.py), so a pick stays at the line and odds it was logged at whatever the prices do."""
    import uefa_card_picks as cp
    log = cp.load() if log is None else log
    roi = lambda r: "–" if r["roi"] is None else f'{"+" if r["roi"] > 0 else "−" if r["roi"] < 0 else ""}{abs(100 * r["roi"]):.1f}%'
    ko = lambda x: datetime.strptime(x["ko"], cp.STAMP).replace(tzinfo=timezone.utc)

    def row(mid, x, end="", attrs=""):
        return (f'<tr data-c="{x["comp"]}"{attrs}>' + proj_lead(ko(x), mid, x["home"], x["away"], x["ref_id"], x["ref"], slugs)
                + proj_cell("Pick", f'<b>{x["side"].capitalize()} {x["line"]}</b>', " gs") + proj_cell("Odds", proj_odds(x["odds"])) + proj_cell("Model", proj_pct(x["p"]))
                + proj_cell("Market", proj_pct(x["mkt"])) + proj_cell("Value", proj_value(x["ev"]), "" if end else " val") + end + "</tr>")
    head = ('<th>Kick-off (GR)</th><th>Game</th><th>Referee</th><th class="n gs">Pick</th><th class="n" title="The odds when the pick was logged">Odds</th><th class="n">Model</th>'
            '<th class="n">Market</th><th class="n" title="Model chance × odds − 1, when the pick was logged">Value</th>')
    opened = [(mid, x) for mid, x in log.items() if not x.get("result")]
    r = cp.record(log.values())
    tile = lambda label, big, small: f'<div class="metric"><span class="eyebrow">{label}</span><strong>{big}</strong><small>{small}</small></div>'
    tiles = ('<div class="metric-grid live">' + tile("Record", f'{r["won"]}–{r["lost"]}' if r["n"] else "–", f'{r["n"]} settled pick{"" if r["n"] == 1 else "s"}' if r["n"] else "no settled picks yet")
             + tile("ROI", roi(r), "equal stakes, at the logged odds") + tile("Open picks", len(opened), "waiting for a result") + "</div>")
    bands = ""
    for lo, label in VALUE_BANDS:
        xs = sorted(((mid, x) for mid, x in opened if value_band(x["ev"]) == lo), key=lambda y: -y[1]["ev"])
        if xs:
            bands += (f'<tbody><tr class="band"><td colspan="8">Value {label} <span data-band="{lo}">{len(xs)} pick{"" if len(xs) == 1 else "s"}</span></td></tr></tbody>'
                      f'<tbody>{"".join(row(mid, x, attrs=f" data-b=\"{lo}\"") for mid, x in xs)}</tbody>')
    open_html = (f'<section class="section" id="picks"><div class="section-head"><h2>Live test</h2></div>{tiles}'
                 f'<p class="desc">A pick is logged the first time the model gives {VALUE_BANDS[-1][0]}% value or more. It keeps that line and those odds, whatever the prices do later. One pick per game.</p>'
                 + (f'<div class="proj picks"><table><thead><tr>{head}</tr></thead>{bands}</table></div>' if bands else '<p class="desc">No open picks now.</p>') + "</section>")
    done = sorted(((mid, x) for mid, x in log.items() if x.get("result")), key=lambda y: (y[1]["ko"], y[1]["home"]), reverse=True)
    if not done:
        return open_html, ""
    by = ""
    for lo, label in VALUE_BANDS:
        b = cp.record(x for _, x in done if value_band(x["ev"]) == lo)
        if b["n"]:
            by += f'<tr><td>{label}</td><td class="n">{b["n"]}</td><td class="n">{b["won"]}–{b["lost"]}</td><td class="n">{roi(b)}</td></tr>'
    rows = "".join(row(mid, x, proj_cell("Cards", x.get("cards", "–"), " gs") + proj_cell("Result", f'<b class="{x["result"]}">{x["result"].capitalize()}</b>')) for mid, x in done)
    return open_html, (f'<section class="section" id="results"><div class="section-head"><h2>Settled picks</h2></div>'
                       + (f'<div class="scroll byv"><table><thead><tr><th>Value</th><th class="n">Picks</th><th class="n">Won–lost</th><th class="n">ROI</th></tr></thead><tbody>{by}</tbody></table></div>' if by else "")
                       + f'<div class="proj picks"><table><thead><tr>{head}<th class="n gs">Cards</th><th class="n">Result</th></tr></thead><tbody>{rows}</tbody></table></div></section>')


def projections_page(upcoming, slugs, updated):
    trs, ncomp = [], {}
    cell, value, pct0, odds = proj_cell, proj_value, proj_pct, proj_odds

    def exp_cells(name, model, market, flag):
        arrow = "" if not flag else " ▲" if model > market else " ▼"
        return (cell(f"{name}, model", "–" if model is None else f1(model), " gs")
                + cell(f"{name}, market", "–" if market is None else f1(market) + arrow, " hot" if flag else ""))
    for ko, m, ref in upcoming:
        r = projection_row(m["id"]) if ref else None      # only games with a referee named (owner, 9 Dec 2026)
        if not r:
            continue
        mkt = market_chance(r["main_over"], r["main_under"]) if r["main_line"] else None
        ncomp[m["comp"]] = ncomp.get(m["comp"], 0) + 1
        # one total line per game (owner, 9 Dec 2026): the book's most even one, 4.5 when there are no prices
        lead = proj_lead(ko, m["id"], m["home"]["name"], m["away"]["name"], ref["id"], ref["name"], slugs)
        trs.append(f'<tr data-c="{m["comp"]}" data-end="{int((ko + KEEP_AFTER).timestamp())}">{lead}'
                   + exp_cells("Total", r["mu"], r["mkt_mu"], r["flag_total"]) + exp_cells("Home", r["home_mu"], r["mkt_home"], r["flag_home"])
                   + exp_cells("Away", r["away_mu"], r["mkt_away"], r["flag_away"])
                   + cell("Line", f'<b>{r["main_line"] or "4.5"}</b>', " gs ln") + cell("Over, odds", odds(r["main_over"])) + cell("Under, odds", odds(r["main_under"]))
                   + cell("Over, model", pct0(r["main_p"] if r["main_line"] else r["p45"]), " gs") + cell("Over, market", pct0(mkt))
                   + cell("Value, over", value(r["ev_over"]), " gs val" if value_band(r["ev_over"]) else " gs")
                   + cell("Value, under", value(r["ev_under"]), " val" if value_band(r["ev_under"]) else "") + '</tr>')

    def th(label, tip="", cls="n"):
        return f'<th{f' class="{cls}"' if cls else ""}{f' title="{esc(tip)}"' if tip else ""}>{label}</th>'
    tip_m, tip_k = "The model's expected card points", "The market's expected card points; highlighted when the model is more than 20% away (▲ model higher, ▼ model lower)"
    lead2 = "".join(f'<th rowspan="2">{x}</th>' for x in ("Kick-off (GR)", "Game", "Referee"))
    grp = lambda label, n: f'<th class="grp gs" colspan="{n}">{label}</th>'
    head = (f'<thead><tr>{lead2}{grp("Total cards", 2)}{grp("Home cards", 2)}{grp("Away cards", 2)}{grp("Total line", 3)}{grp("Over chance", 2)}{grp("Value", 2)}</tr><tr>'
            + (th("Model", tip_m, "n gs") + th("Market", tip_k)) * 3
            + th("Line", "The total-cards line whose over and under prices are closest to even", "n gs") + th("Over") + th("Under")
            + th("Model", "The model's chance of over the line", "n gs") + th("Market", "The market's chance of over the line, margin taken out")
            + th("Over", "Model chance × odds − 1; highlighted from 15%", "n gs") + th("Under", "Model chance × odds − 1; highlighted from 15%") + '</tr></thead>')
    none = "No upcoming game has a referee named yet. UEFA usually names them two or three days before kick-off."
    table = (f'<p class="desc" id="none" hidden>{none}</p><div class="proj all"><table>{head}<tbody>{"".join(trs)}</tbody></table></div>' if trs else
             f'<p class="desc">{none}</p>')
    # one pill per competition that has a game in the table (owner, 9 Dec 2026)
    pills = ('<div class="controls"><div class="seg" role="group" aria-label="Competition">'
             f'<button class="chip on" data-pc="all" aria-pressed="true">All {len(trs)}</button>'
             + "".join(f'<button class="chip" data-pc="{c}" aria-pressed="false">{COMPS[c]} {ncomp[c]}</button>' for c in COMP_ORDER if c in ncomp)
             + '</div></div>') if trs else ""
    open_html, results_html = picks_sections(slugs)
    body = f"""{PROJ_CSS}<section class="intro"><p class="eyebrow">Updated {updated}</p><h2>Card projections</h2>{pills}</section>
{open_html}
<section class="section"><div class="section-head"><h2>All games</h2></div>{table}</section>
{results_html}
{PROJ_METHOD}
<p class="foot">Card counts: yellow 1, red 2, a second yellow counts only as its red. Normal time only. These are estimates, not advice.</p>"""
    return write("projections", page(path=URL + "projections/", title="UEFA card projections: expected cards and over/under chances",
                                      h1="Projections", desc="Expected card points and the total-cards line for upcoming Champions League, Europa League and Conference League games.",
                                      body=body, tab="projections", script=STATIC_SORT_JS + PROJ_JS))


# ---------------------------------------------------------------- clubs by country

def team_games(rows):
    """One row per team per game, with what an average team would get in the same spot: same competition and season,
    home or away, favourite or underdog (market odds, Elo when there are none). Strong-league clubs are mostly
    favourites and favourites get fewer cards, so the raw rate alone would flatter them."""
    out = []
    for r in rows:
        for k, o in (("h", "a"), ("a", "h")):
            sd = r["sides"][k]
            out.append({"comp": r["comp"], "season": r["season"], "side": k, "role": "f" if r["fav"] == k else "u",
                        "country": sd["country"], "club": sd["club"], "pts": r[k + "p"], "opp": r[o + "p"],
                        "yc": sd["yc"], "rc": sd["rc"], "fouls": sd["fouls"], "ofouls": r["sides"][o]["fouls"], "oside": o, "orole": "f" if r["fav"] == o else "u"})
    acc = defaultdict(lambda: [0, 0])
    for t in out:
        a = acc[(t["comp"], t["season"], t["side"], t["role"])]
        a[0] += t["pts"]; a[1] += 1
    exp = {k: v[0] / v[1] for k, v in acc.items()}
    for t in out:
        t["exp"] = exp[(t["comp"], t["season"], t["side"], t["role"])]
        t["oexp"] = exp[(t["comp"], t["season"], t["oside"], t["orole"])]
    return out


# Regions for the Countries page and referee profiles (8 Dec 2026, the owner's three-region split; Kosovo and Gibraltar,
# not in the owner's list, placed in Southern-Mediterranean). A country not listed falls under "Other".
REGIONS = {
    "Southern-Mediterranean": ["Albania", "Andorra", "Bosnia and Herzegovina", "Bulgaria", "Croatia", "Cyprus", "Greece", "Israel",
                               "Italy", "North Macedonia", "Malta", "Montenegro", "Portugal", "Romania", "San Marino", "Serbia",
                               "Slovenia", "Spain", "Türkiye", "Kosovo", "Gibraltar"],
    "Central-East": ["Armenia", "Austria", "Azerbaijan", "Belarus", "Czechia", "France", "Georgia", "Germany", "Hungary", "Kazakhstan",
                     "Liechtenstein", "Moldova", "Poland", "Russia", "Slovakia", "Switzerland", "Ukraine"],
    "Northern": ["Belgium", "Denmark", "England", "Estonia", "Faroe Islands", "Finland", "Iceland", "Republic of Ireland", "Latvia",
                 "Lithuania", "Luxembourg", "Netherlands", "Northern Ireland", "Norway", "Scotland", "Sweden", "Wales"],
}
REGION_OF = {c: i for i, (_, cs) in enumerate(REGIONS.items()) for c in cs}

# UEFA association ranking (five-season country coefficient) as of late Nov 2026, in order; tiers by rank (8 Dec 2026, on request).
# Refresh at the end of each season.
UEFA_RANK = ["England", "Italy", "Spain", "Germany", "France", "Portugal", "Belgium", "Netherlands", "Türkiye", "Greece",
             "Czechia", "Poland", "Denmark", "Norway", "Cyprus", "Switzerland", "Austria", "Hungary", "Croatia", "Scotland",
             "Sweden", "Romania", "Ukraine", "Azerbaijan", "Israel", "Slovenia", "Slovakia", "Bulgaria", "Serbia", "Russia",
             "Iceland", "Republic of Ireland", "Armenia", "Latvia", "Bosnia and Herzegovina", "Kosovo", "Finland", "Kazakhstan",
             "Liechtenstein", "Moldova", "Albania", "Faroe Islands", "North Macedonia", "Belarus", "Lithuania", "Andorra",
             "Gibraltar", "Malta", "Georgia", "Estonia", "Northern Ireland", "Luxembourg", "Montenegro", "Wales", "San Marino"]
TIERS = [("Top 5 (ranked 1–5)", 5), ("High (6–15)", 15), ("Middle (16–30)", 30), ("Low (31–55)", 55)]


def tier_of(c):
    rank = UEFA_RANK.index(c) + 1 if c in UEFA_RANK else 99
    return next((i for i, (_, top) in enumerate(TIERS) if rank <= top), len(TIERS))


COUNTRY_JS = r"""
<script>
(() => {
const D = window.UEFA_C;
let season = 'all', comp = 'main', minN = 20, sortKey = 'avg', sortDir = -1, group = 'region';
const open = new Set();
const $ = s => document.querySelector(s), f1 = x => x == null || isNaN(x) ? '–' : x.toFixed(1), f2 = x => x == null || isNaN(x) ? '–' : x.toFixed(2);
const inComp = r => comp === 'all' || (comp === 'main' ? r[2] !== 'QUAL' : r[2] === comp);
const pick = () => D.t.filter(r => (season === 'all' || r[3] === season) && inComp(r));
// row: country, club, comp, season, cards, expected, opponents' cards, opponents' expected, fouls, yellows, reds, opponents' fouls
function agg(rs) {
  const n = rs.length; if (!n) return null;
  let p = 0, e = 0, o = 0, oe = 0, f = 0, fn = 0, of = 0, ofn = 0, tf = 0, tfn = 0, y = 0, rd = 0;
  rs.forEach(r => { p += r[4]; e += r[5]; o += r[6]; oe += r[7]; if (r[8] != null) { f += r[8]; fn++; } if (r[11] != null) { of += r[11]; ofn++; } if (r[8] != null && r[11] != null) { tf += r[8] + r[11]; tfn++; } y += r[9]; rd += r[10]; });
  return {n, avg: p / n, exp: e / n, idx: e ? p / e : null, opp: o / n, tot: (p + o) / n, oidx: oe ? o / oe : null, fouls: fn ? f / fn : null, ofouls: ofn ? of / ofn : null, tfouls: tfn ? tf / tfn : null, yc: y / n, rc: 10 * rd / n,
          clubs: new Set(rs.map(r => r[1])).size};
}
function render() {
  const rs = pick(), all = agg(rs) || {};
  const by = {}; rs.forEach(r => (by[r[0]] = by[r[0]] || []).push(r));
  const list = Object.entries(by).map(([c, xs]) => ({c: +c, xs, ...agg(xs)})).filter(x => x.n >= minN && D.c[x.c]);
  list.sort((x, y) => sortKey === 'name' ? sortDir * D.c[x.c].localeCompare(D.c[y.c]) : sortDir * ((x[sortKey] ?? -1) - (y[sortKey] ?? -1)));
  const ranked = [...list].sort((a, b) => b.avg - a.avg), hi = ranked[0], lo = ranked[ranked.length - 1];
  $('#k-n').textContent = list.length; $('#k-g').textContent = all.n ? all.n.toLocaleString('en') : '0';
  $('#k-avg').textContent = f2(all.avg);
  $('#k-hi').textContent = hi ? D.c[hi.c] : '–'; $('#k-his').textContent = hi ? `${f2(hi.avg)} cards per game · ${hi.n} games` : '';
  $('#k-lo').textContent = lo ? D.c[lo.c] : '–'; $('#k-los').textContent = lo ? `${f2(lo.avg)} cards per game · ${lo.n} games` : '';
  const cmp = (x, y, nm) => sortKey === 'name' ? sortDir * nm(x).localeCompare(nm(y)) : sortDir * ((x[sortKey] ?? -1) - (y[sortKey] ?? -1));
  const cells = x => `<td class="n">${x.n}</td><td class="n">${f2(x.avg)}</td><td class="n">${f2(x.opp)}</td><td class="n">${f2(x.tot)}</td><td class="n">${f2(x.yc)}</td><td class="n">${f1(x.fouls)}</td><td class="n">${f1(x.ofouls)}</td><td class="n">${f1(x.tfouls)}</td>`;
  const crow = x => {
    const isOpen = open.has(x.c);
    let h = `<tr class="crow" data-c="${x.c}"><td><button class="exp" aria-expanded="${isOpen}">${isOpen ? '▾' : '▸'} ${D.c[x.c]}</button>${group === 'tier' && D.rk[x.c] ? ` <span class="muted small">#${D.rk[x.c]}</span>` : ''}</td><td class="n">${x.clubs}</td>${cells(x)}</tr>`;
    if (isOpen) {
      const bc = {}; x.xs.forEach(r => (bc[r[1]] = bc[r[1]] || []).push(r));
      h += Object.entries(bc).map(([k, ys]) => ({k: +k, ...agg(ys)})).sort((a, b) => b.n - a.n)
        .map(y => `<tr class="club"><td>${D.ks[y.k] ? `<a href="${D.url}teams/${D.ks[y.k]}/">${D.k[y.k]}</a>` : D.k[y.k]}</td><td class="n"></td>${cells(y)}</tr>`).join('');
    }
    return h;
  };
  let html;
  if (group !== 'off') {
    const gi = group === 'tier' ? D.tr : D.r, gn = group === 'tier' ? D.tn : D.rn;
    const reg = {}; list.forEach(x => (reg[gi[x.c]] = reg[gi[x.c]] || []).push(x));
    const rl = Object.entries(reg).map(([r, cs]) => ({r: +r, cs, ...agg(cs.flatMap(x => x.xs))}));
    if (group === 'tier' && sortKey === 'name') rl.sort((a, b) => sortDir * (a.r - b.r)); else rl.sort((a, b) => cmp(a, b, z => gn[z.r]));
    html = rl.map(g => `<tr class="rrow"><td>${gn[g.r]} <span class="muted">· ${g.cs.length}</span></td><td class="n">${g.clubs}</td>${cells(g)}</tr>` + g.cs.map(crow).join('')).join('');
  } else html = list.map(crow).join('');
  $('#ct tbody').innerHTML = html || '<tr><td colspan="10" class="muted">No country has that many team games in this selection.</td></tr>';
  $('#ct-note').textContent = `${list.length} countr${list.length === 1 ? 'y' : 'ies'} with ${minN}+ team game${minN === 1 ? '' : 's'} · ${season === 'all' ? 'all seasons' : season.replace('-', '–')} · ${comp === 'all' ? 'main competitions and qualifying' : comp === 'main' ? 'main competitions' : D.comps[comp]}`;
  document.querySelectorAll('#ct th.sort').forEach(th => th.dataset.k === sortKey ? th.setAttribute('aria-sort', sortDir < 0 ? 'descending' : 'ascending') : th.removeAttribute('aria-sort'));
  document.querySelectorAll('#ct .crow').forEach(tr => tr.addEventListener('click', () => { const c = +tr.dataset.c; open.has(c) ? open.delete(c) : open.add(c); render(); }));
}
document.querySelectorAll('[data-season]').forEach(b => b.addEventListener('click', () => { season = b.dataset.season; document.querySelectorAll('[data-season]').forEach(x => x.classList.toggle('on', x === b)); render(); }));
document.querySelectorAll('[data-comp]').forEach(b => b.addEventListener('click', () => { comp = b.dataset.comp; document.querySelectorAll('[data-comp]').forEach(x => x.classList.toggle('on', x === b)); render(); }));
document.querySelectorAll('[data-group]').forEach(b => b.addEventListener('click', () => { group = b.dataset.group; document.querySelectorAll('[data-group]').forEach(x => x.classList.toggle('on', x === b)); render(); }));
$('#minn').addEventListener('input', e => { minN = Math.max(1, +e.target.value || 1); render(); });
document.querySelectorAll('#ct th.sort').forEach(th => th.addEventListener('click', () => { const k = th.dataset.k; sortDir = sortKey === k ? -sortDir : (k === 'name' ? 1 : -1); sortKey = k; render(); }));
render();
})();
</script>"""


def countries_page(rows, seasons, updated):
    tg = team_games(rows)
    ctys = sorted({t["country"] for t in tg if t["country"]})
    clubs = sorted({t["club"] for t in tg})
    ci, ki = {c: i for i, c in enumerate(ctys)}, {c: i for i, c in enumerate(clubs)}
    r3 = lambda x: round(x, 3)
    club_slug = {r["sides"][k]["club"]: TEAM_SLUG.get(r["sides"][k]["id"]) for r in rows for k in "ha"}
    data = {"c": ctys, "k": clubs, "ks": [club_slug.get(c) for c in clubs], "url": URL, "comps": COMPS,
            "r": [REGION_OF.get(c, len(REGIONS)) for c in ctys], "rn": list(REGIONS) + ["Other"],
            "tr": [tier_of(c) for c in ctys], "tn": [t for t, _ in TIERS] + ["Unranked"],
            "rk": [UEFA_RANK.index(c) + 1 if c in UEFA_RANK else None for c in ctys],
            "t": [[ci.get(t["country"], -1), ki[t["club"]], t["comp"], t["season"], t["pts"], r3(t["exp"]), t["opp"], r3(t["oexp"]),
                   t["fouls"], t["yc"], t["rc"], t["ofouls"]] for t in tg]}
    season_btns = "".join(f'<button class="chip" data-season="{s}">{s.replace("-", "–")}</button>' for s in seasons) + \
        '<button class="chip on" data-season="all">All seasons</button>'
    comp_btns = ('<button class="chip on" data-comp="main">Main competitions</button>' + "".join(
        f'<button class="chip" data-comp="{c}">{COMPS[c]}</button>' for c in COMP_ORDER) +
        '<button class="chip" data-comp="all">Everything</button>')

    def th(k, label, n=True, tip=""):
        t = f' title="{esc(tip)}"' if tip else ""
        return f'<th class="sort{" n" if n else ""}" data-k="{k}"{t}>{label}</th>'
    head = (th("name", "Country", False) + th("clubs", "Clubs") + th("n", "Games", tip="Team games: one per club per match") +
            th("avg", "Cards for", tip="Cards the country's clubs got per game: yellow 1, red 2") +
            th("opp", "Cards against", tip="Cards their opponents got per game") + th("tot", "Total cards", tip="Cards for plus cards against, per game") +
            th("yc", "Yellow", tip="Yellow cards per game") +
            th("fouls", "Fouls for", tip="Fouls the country's clubs committed per game") +
            th("ofouls", "Fouls against", tip="Fouls their opponents committed per game") + th("tfouls", "Total fouls", tip="Fouls for plus fouls against, per game"))
    region_text = "; ".join(f"{r}: {', '.join(cs)}" for r, cs in REGIONS.items())
    body = f"""<section class="intro"><p class="eyebrow">Updated {updated} · {len(ctys)} countries · {len(clubs)} clubs</p><h2>Cards by club country</h2>
<p class="lede">Do clubs from some countries pick up more cards in European games? Every club's cards in UEFA club competitions since 2024–25, grouped by the country it plays in.</p></section>

<section class="section"><div class="controls"><div class="seg" role="group" aria-label="Season">{season_btns}</div><div class="seg" role="group" aria-label="Competition">{comp_btns}</div></div>
<div class="metric-grid">
<div class="metric"><span class="eyebrow">Most carded</span><strong id="k-hi">–</strong><small id="k-his"></small></div>
<div class="metric"><span class="eyebrow">Least carded</span><strong id="k-lo">–</strong><small id="k-los"></small></div>
<div class="metric"><span class="eyebrow">Cards per team game</span><strong id="k-avg">–</strong><small>yellow 1, red 2</small></div>
<div class="metric"><span class="eyebrow">Countries shown</span><strong id="k-n">–</strong><small><span id="k-g">–</span> team games in the selection</small></div>
</div></section>

<section class="section"><div class="section-head"><h2>Countries</h2><label class="small muted">Min. team games <input id="minn" type="number" min="1" value="20" style="width:76px"></label></div>
<div class="controls"><div class="seg" role="group" aria-label="Layout"><button class="chip on" data-group="region">By region</button><button class="chip" data-group="tier">By UEFA ranking</button><button class="chip" data-group="off">All countries</button></div></div>
<p class="desc">Cards for = cards the country's clubs got; cards against = cards their opponents got; total = both. By region or by UEFA ranking, each group's row adds up the countries listed under it. Click a country to see its clubs.</p>
<div class="scroll"><table id="ct"><thead><tr>{head}</tr></thead><tbody></tbody></table></div>
<p class="note" id="ct-note"></p>
</section>

<section class="section method"><div class="section-head"><h2>How it is counted</h2></div>
<p>Cards follow the same rule as the rest of this section: a yellow counts 1, a red 2, a second yellow only as its red (so 3 at most per player), only cards to players on the pitch, and only in the 90 minutes plus stoppage time. Extra time and cards after the final whistle are left out.</p>
<p>A club's country is the country its league is in. Raw cards per game do not allow for the games a country's clubs play: clubs from the bigger leagues are usually favourites, and favourites get fewer cards (see How evenly matched on the overview). Fouls for are the fouls a country's clubs committed, fouls against those their opponents committed. Cards against shows whether a country's clubs draw cards from the other side.</p>
<p>The regions: {region_text}.</p>
<p>The UEFA ranking is the current association ranking (the five-season country coefficient), grouped as Top 5 (ranked 1–5), High (6–15), Middle (16–30) and Low (31–55); the rank shows next to each country.</p>
<p>Small samples swing a lot: the default view shows countries with 20 or more team games, and the minimum can be changed above the table.</p></section>"""
    script = f"<script>window.UEFA_C={json.dumps(data, separators=(',', ':'), ensure_ascii=False)}</script>" + COUNTRY_JS
    return write("countries", page(path=URL + "countries/", title="Cards by Club Country – Cards and Referees",
                                   h1="Cards by club country", tab="countries", script=script, body=body,
                                   desc="Do Spanish, Turkish or English clubs get more cards in European games? Cards and fouls per club country "
                                        "in UEFA club competitions since 2024-25."))


# ---------------------------------------------------------------- teams (CR-04, 28 Nov 2026)
# A page per club and a Teams index, all static HTML (the numbers are in the page, not filled in by a script).
# Two separate tendencies, as the brief asks: cards a club RECEIVES (its own discipline) and cards its OPPONENTS
# receive (what it draws). Raw rates only for now; adjusted team effects wait for the validation work (CR-07) and for
# the decision on adjusted measures (PROJECT_STATUS D3).

TEAM_SLUG = {}      # Opta contestant id -> slug, filled by assign_slugs() before any page links to it
TEAM_GAMES = {}     # Opta contestant id -> the club's team games (team_rows), filled by team_pages()

STATIC_SORT_JS = r"""<script>
// every table on the page sorts by a click on any heading (numbers as numbers)
(() => {
const num = t => { const m = t.replace(/−/g, '-').replace(/,/g, '').match(/[-+]?\d+(?:\.\d+)?/); return m ? parseFloat(m[0]) : null; };
document.querySelectorAll('main table').forEach(t => {
  if (!t.tHead || !t.tBodies[0] || t.id === 'ct' || t.classList.contains('calc')) return;
  t.tHead.querySelectorAll('th:not(.grp)').forEach((th, i) => {
    th.classList.add('sort'); th.title = th.title || 'Click to sort';
    th.addEventListener('click', () => {
      const d = th.getAttribute('aria-sort') === 'descending' ? 1 : (th.getAttribute('aria-sort') === 'ascending' ? -1 : (i === 0 ? 1 : -1));
      [...t.tBodies].forEach(tb => {
        const subs = [...tb.rows].filter(r => r.classList.contains('sub'));
        const rows = [...tb.rows].filter(r => !r.classList.contains('sub')), vals = rows.map(r => (r.cells[i] ? (r.cells[i].dataset.v ?? r.cells[i].textContent.trim()) : ''));
        const numeric = vals.every(v => v === '–' || v === '' || num(v) != null);
        rows.map((r, k) => [r, vals[k]]).sort((a, b) => numeric ? d * ((num(a[1]) ?? -Infinity) - (num(b[1]) ?? -Infinity)) : d * a[1].localeCompare(b[1]))
          .forEach(([r]) => { tb.appendChild(r); subs.filter(x => x.dataset.of === r.dataset.id).forEach(x => tb.appendChild(x)); });
      });
      t.tHead.querySelectorAll('th').forEach(x => x === th ? x.setAttribute('aria-sort', d < 0 ? 'descending' : 'ascending') : x.removeAttribute('aria-sort'));
    });
  });
});
})();
</script>"""


def team_rows(rows):
    """One row per club per played game, from the club's side."""
    out = defaultdict(list)
    for r in rows:
        h, a = r["score"].split("–") if "–" in r["score"] else ("", "")
        for k, o in (("h", "a"), ("a", "h")):
            me, op = r["sides"][k], r["sides"][o]
            out[me["id"]].append({
                "r": r, "venue": k, "opp_id": op["id"], "opp": op["club"], "opp_country": op["country"],
                "score": f"{h}–{a}" if k == "h" else f"{a}–{h}",
                "for": r[k + "p"], "against": r[o + "p"], "yc": me["yc"], "rc": me["rc"],
                "fouls_for": me["fouls"], "fouls_against": op["fouls"],
                "h_for": me["halves"], "h_against": op["halves"],
                "fav": (r["fav"] == k) if r["band"] is not None else None})
    return out


def team_summary(gs):
    n = len(gs)
    if not n:
        return None
    ff = [g for g in gs if g["fouls_for"] is not None and g["fouls_against"] is not None]
    fouls_for = sum(g["fouls_for"] for g in ff)
    yc = sum(g["yc"] for g in ff)
    return {"n": n, "for": sum(g["for"] for g in gs) / n, "against": sum(g["against"] for g in gs) / n,
            "total": sum(g["for"] + g["against"] for g in gs) / n,
            "yc": sum(g["yc"] for g in gs) / n, "rc": sum(g["rc"] for g in gs) / n,
            "fouls_for": fouls_for / len(ff) if ff else None,
            "fouls_against": sum(g["fouls_against"] for g in ff) / len(ff) if ff else None,
            "yc_per100": 100 * yc / fouls_for if fouls_for else None, "n_fouls": len(ff),
            "both2": sum(g["for"] >= 2 and g["against"] >= 2 for g in gs) / n,
            "p1_for": sum(g["h_for"][0] for g in gs) / n, "p2_for": sum(g["h_for"][1] for g in gs) / n,
            "p1_against": sum(g["h_against"][0] for g in gs) / n, "p2_against": sum(g["h_against"][1] for g in gs) / n}


def _split_row(label, gs):
    s = team_summary(gs)
    if not s:
        return ""
    return (f'<tr><td>{label}</td><td class="n">{s["n"]}</td><td class="n">{f2(s["for"])}</td><td class="n">{f2(s["against"])}</td>'
            f'<td class="n">{f2(s["total"])}</td><td class="n">{f1(s["fouls_for"])}</td><td class="n">{f1(s["fouls_against"])}</td>'
            f'<td class="n">{pct(s["both2"])}</td></tr>')


SPLIT_HEAD = ('<thead><tr><th><span class="vh">Split</span></th><th class="n">Games</th><th class="n" title="Cards the club received per game">Cards for</th>'
              '<th class="n" title="Cards its opponents received per game">Cards against</th><th class="n">Total</th>'
              '<th class="n" title="Fouls the club committed per game">Fouls for</th><th class="n" title="Fouls committed against the club per game">Fouls against</th>'
              '<th class="n" title="Both sides received 2 or more cards">Both 2+</th></tr></thead>')


def team_pages(rows, matches, ref_slugs, names, updated):
    """A page per club, and the Teams index."""
    by_team = team_rows(rows)
    info = {}
    for m in sorted(matches, key=lambda m: day(m)):
        for side in ("home", "away"):
            c = m.get(side) or {}
            if c.get("id"):
                info[c["id"]] = (c["name"], club_country((c.get("country") or {}).get("name") or ""))
    TEAM_GAMES.update(by_team)
    now = datetime.now(timezone.utc)
    upcoming = defaultdict(list)
    for m in matches:
        ko = kickoff(m)
        if m.get("status") in ("Fixture", "Playing") and ko and ko >= now.replace(hour=0, minute=0, second=0):
            for side in ("home", "away"):
                upcoming[m[side]["id"]].append((ko, m))
    tlink = lambda tid, nm: f'<a href="{URL}teams/{TEAM_SLUG[tid]}/">{esc(nm)}</a>' if tid in TEAM_SLUG else esc(nm)
    rlink = lambda rid, nm: f'<a href="{URL}{ref_slugs[rid]}/">{esc(nm)}</a>' if rid in ref_slugs else esc(nm)
    written = []
    index_rows = []
    for tid, gs in by_team.items():
        name, ctry = info.get(tid, (gs[0]["r"]["home"], ""))
        slug = TEAM_SLUG[tid]
        s = team_summary(gs)
        main = [g for g in gs if g["r"]["comp"] != "QUAL"]
        index_rows.append(
            f'<tr><td>{tlink(tid, name)}</td><td>{esc(ctry)}</td><td class="n">{s["n"]}</td><td class="n">{len(main)}</td>'
            f'<td class="n">{f2(s["for"])}</td><td class="n">{f2(s["against"])}</td><td class="n">{f2(s["total"])}</td>'
            f'<td class="n">{f1(s["fouls_for"])}</td><td class="n">{f1(s["fouls_against"])}</td>'
            f'<td class="n">{f1(s["yc_per100"])}</td><td class="n">{pct(s["both2"])}</td></tr>')
        splits = _split_row("<b>All games</b>", gs) + _split_row("Home", [g for g in gs if g["venue"] == "h"]) + \
            _split_row("Away", [g for g in gs if g["venue"] == "a"]) + \
            _split_row("As favourite", [g for g in gs if g["fav"] is True]) + _split_row("As underdog", [g for g in gs if g["fav"] is False])
        comps = "".join(_split_row(COMPS[c], [g for g in gs if g["r"]["comp"] == c]) for c in COMP_ORDER)
        seasons = "".join(_split_row(se.replace("-", "–"), [g for g in gs if g["r"]["season"] == se])
                          for se in sorted({g["r"]["season"] for g in gs}))
        hist = "".join(
            f'<tr><td class="n" style="text-align:left" data-v="{g["r"]["date"][:10].replace('-', '')}">{fdate_short(g["r"]["date"])}</td><td><span class="tag">{"Q" if g["r"]["comp"] == "QUAL" else g["r"]["comp"]}</span></td>'
            f'<td>{"H" if g["venue"] == "h" else "A"}</td><td>{tlink(g["opp_id"], g["opp"])}</td><td class="n"><a href="{match_url(g["r"]["id"])}">{esc(g["score"])}</a></td>'
            f'<td class="n"><b>{g["for"]}</b></td><td class="n">{g["against"]}</td><td class="n">{g["for"] + g["against"]}</td>'
            f'<td class="n">{"–" if g["fouls_for"] is None else g["fouls_for"]}</td><td class="n">{"–" if g["fouls_against"] is None else g["fouls_against"]}</td>'
            f'<td>{rlink(g["r"]["ref_id"], g["r"]["ref"])}</td></tr>'
            for g in sorted(gs, key=lambda g: g["r"]["date"], reverse=True))
        nxt = ""
        for ko, m in sorted(upcoming.get(tid, []), key=lambda x: x[0])[:4]:
            ref = main_ref(m)
            opp_side = "away" if m["home"]["id"] == tid else "home"
            nxt += (f'<li>{greek(ko)} · {COMPS.get(m["comp"], m["comp"])} · '
                    f'{"home" if opp_side == "away" else "away"} v {tlink(m[opp_side]["id"], m[opp_side]["name"])} · '
                    f'{("referee " + rlink(ref["id"], ref["name"])) if ref else "referee not announced yet"}</li>')
        nxt_html = f'<section class="section"><div class="section-head"><h2>Next games</h2></div><ul class="nextlist">{nxt}</ul></section>' if nxt else ""
        small = "" if s["n"] >= 10 else '<p class="note">Fewer than 10 games: treat these numbers as a first impression.</p>'
        n_q = s["n"] - len(main)
        body = f"""<section class="intro"><p class="eyebrow">Club profile · Updated {updated}</p><h2>{esc(name)}{f' <span class="ctry">{esc(ctry)}</span>' if ctry else ''}</h2>
<p class="lede">{esc(name)}'s cards and fouls in UEFA club competitions since 2024–25: {s["n"]} game{"s" if s["n"] != 1 else ""}{f" ({len(main)} in the main competitions, {n_q} in qualifying)" if n_q and main else (" in qualifying" if n_q else "")}. Cards count a yellow as 1 and a red as 2, in the 90 minutes, players on the pitch only.</p></section>

<section class="section"><div class="metric-grid">
<div class="metric"><span class="eyebrow">Cards received</span><strong>{f2(s["for"])}</strong><small>per game · yellows {f2(s["yc"])}, reds {f2(s["rc"])}</small></div>
<div class="metric"><span class="eyebrow">Cards drawn</span><strong>{f2(s["against"])}</strong><small>opponents' cards per game</small></div>
<div class="metric"><span class="eyebrow">Fouls</span><strong>{f1(s["fouls_for"])} · {f1(s["fouls_against"])}</strong><small>committed · suffered per game{f" ({s['n_fouls']} games with fouls)" if s["n_fouls"] < s["n"] else ""}</small></div>
<div class="metric"><span class="eyebrow">Yellows per 100 fouls</span><strong>{f1(s["yc_per100"])}</strong><small>both sides 2+ cards in {pct(s["both2"])} of games</small></div>
</div>{small}</section>
{nxt_html}
<section class="section"><div class="section-head"><h2>Splits</h2></div>
<div class="scroll"><table>{SPLIT_HEAD}<tbody>{splits}</tbody></table></div>
<p class="note">Favourite and underdog come from the closing match odds with the margin taken out.</p></section>

<section class="section"><div class="cols">
<div class="panel"><h3>By competition</h3><div class="scroll"><table>{SPLIT_HEAD}<tbody>{comps}</tbody></table></div></div>
<div class="panel"><h3>By season</h3><div class="scroll"><table>{SPLIT_HEAD}<tbody>{seasons}</tbody></table></div></div>
</div></section>

<section class="section"><div class="section-head"><h2>By half</h2></div>
<div class="scroll"><table><thead><tr><th><span class="vh">Cards</span></th><th class="n">1st half</th><th class="n">2nd half</th></tr></thead><tbody>
<tr><td>Cards received</td><td class="n">{f2(s["p1_for"])}</td><td class="n">{f2(s["p2_for"])}</td></tr>
<tr><td>Cards drawn</td><td class="n">{f2(s["p1_against"])}</td><td class="n">{f2(s["p2_against"])}</td></tr></tbody></table></div></section>

<section class="section"><div class="section-head"><h2>Every game</h2></div>
<div class="scroll"><table><thead><tr><th>Date</th><th><span class="vh">Competition</span></th><th><span class="vh">Venue</span></th><th>Opponent</th><th class="n">Score</th><th class="n">Cards for</th><th class="n">Against</th><th class="n">Total</th><th class="n">Fouls for</th><th class="n">Against</th><th>Referee</th></tr></thead><tbody>{hist}</tbody></table></div></section>
<p class="foot"><a href="{URL}teams/">← All teams</a> · <a href="{URL}method/">How the numbers are made</a></p>"""
        nat = f" ({ctry})" if ctry else ""
        written.append(write(f"teams/{slug}", page(
            path=f"{URL}teams/{slug}/", title=fit(f"{name}{nat}: cards and fouls in Europe", f"{name}: cards and fouls in Europe", f"{name}: cards and fouls"), h1=name, tab="teams",
            body=body, script=STATIC_SORT_JS,
            desc=f"{name}{nat} in UEFA club competitions since 2024-25: {s['n']} games, "
                 f"{s['for']:.2f} cards received and {s['against']:.2f} drawn per game, fouls, splits and every game.")))
    body = f"""<section class="intro"><p class="eyebrow">Updated {updated} · {len(by_team)} clubs</p><h2>Teams</h2>
<p class="lede">Every club in the Champions League, Europa League and Conference League since 2024–25, qualifying included: the cards it receives, the cards its opponents receive, and fouls both ways. Click a heading to sort, a club for its page.</p></section>
<section class="section"><div class="scroll"><table><thead><tr><th>Club</th><th>Country</th><th class="n">Games</th><th class="n" title="Games in the main competitions">Main</th>
<th class="n" title="Cards the club received per game">Cards for</th><th class="n" title="Cards its opponents received per game">Cards against</th><th class="n">Total</th>
<th class="n" title="Fouls the club committed per game">Fouls for</th><th class="n" title="Fouls committed against the club per game">Fouls against</th>
<th class="n" title="The club's yellow cards per 100 fouls it committed">YC per 100 fouls</th><th class="n" title="Both sides received 2 or more cards">Both 2+</th></tr></thead>
<tbody>{"".join(sorted(index_rows, key=lambda x: re.sub("<[^>]+>", "", x).lower()))}</tbody></table></div>
<p class="note">Cards: yellow 1, red 2, 90 minutes, players on the pitch. Fouls are missing for most qualifying games and are averaged over the games that have them. Raw rates: a club that plays mostly as an underdog, or mostly in one competition, will differ for those reasons too; each club page splits them out.</p></section>"""
    written.append(write("teams", page(path=URL + "teams/", title="Teams – Cards and Referees", h1="Teams", tab="teams", body=body,
                                       script=STATIC_SORT_JS,
                                       desc=f"Cards and fouls of all {len(by_team)} clubs in the Champions League, Europa League and Conference "
                                            "League since 2024-25: cards received, cards drawn, fouls committed and suffered.")))
    return written


# ---------------------------------------------------------------- competitions (CR-06)
# A page per competition (the three main ones, and the qualifying rounds of each), and an index comparing them.
# Raw counts and averages only (PROJECT_STATUS D3).

COMP_PAGES = [("UCL", "UCL", "champions-league", "Champions League"), ("UEL", "UEL", "europa-league", "Europa League"),
              ("UECL", "UECL", "conference-league", "Conference League"),
              ("QUAL", "UCL", "champions-league-qualifying", "Champions League qualifying"),
              ("QUAL", "UEL", "europa-league-qualifying", "Europa League qualifying"),
              ("QUAL", "UECL", "conference-league-qualifying", "Conference League qualifying")]

COMP_HEAD = ('<thead><tr><th><span class="vh">Group</span></th><th class="n">Games</th><th class="n" title="Cards per game: yellow 1, red 2">Cards/g</th>'
             '<th class="n">Over 3.5</th><th class="n">Over 4.5</th><th class="n">Over 5.5</th>'
             '<th class="n" title="Yellow cards per game">Yellows</th><th class="n" title="Red cards per game, second yellows included">Reds</th>'
             '<th class="n" title="Cards received by the home side per game">Home</th><th class="n" title="Cards received by the away side per game">Away</th>'
             '<th class="n" title="Fouls by both sides per game, over the games that have fouls">Fouls</th></tr></thead>')


def comp_row(label, rs, base):
    s = summary(rs, base)
    if not s:
        return ""
    return (f'<tr><td>{label}</td><td class="n">{s["n"]:,}</td><td class="n"><b>{f2(s["avg"])}</b></td>'
            f'<td class="n">{pct(s["over"][3.5])}</td><td class="n">{pct(s["over"][4.5])}</td><td class="n">{pct(s["over"][5.5])}</td>'
            f'<td class="n">{f2(s["yc"])}</td><td class="n">{f2(s["rc"])}</td><td class="n">{f2(s["hp"])}</td><td class="n">{f2(s["ap"])}</td>'
            f'<td class="n">{f1(s["fouls"])}</td></tr>')


def linked(href, text):
    return f'<a href="{href}">{text}</a>' if href else text


def comp_pages(rows, matches, ref_slugs, base, updated):
    written, index = [], []
    now = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    tlink = lambda tid, nm: f'<a href="{URL}teams/{TEAM_SLUG[tid]}/">{esc(nm)}</a>' if tid in TEAM_SLUG else esc(nm)
    rlink = lambda rid, nm: f'<a href="{URL}{ref_slugs[rid]}/">{with_country(nm, rid)}</a>' if rid in ref_slugs else with_country(nm, rid)
    seasons_all = sorted({r["season"] for r in rows})
    by_season_idx = defaultdict(dict)
    for comp, frm, slug, name in COMP_PAGES:
        rs = [r for r in rows if r["comp"] == comp and r["comp_from"] == frm]
        if not rs:
            continue
        s = summary(rs, base)
        link = f'<a href="{URL}competitions/{slug}/">{esc(name)}</a>'
        index.append(comp_row(link, rs, base))
        for se in seasons_all:
            x = [r for r in rs if r["season"] == se]
            by_season_idx[slug][se] = (len(x), sum(r["pts"] for r in x) / len(x)) if x else None
        seasons = "".join(comp_row(se.replace("-", "–"), [r for r in rs if r["season"] == se], base)
                          for se in sorted({r["season"] for r in rs}))
        stages = "".join(comp_row(esc(STAGES[c]), [r for r in rs if r["stage_code"] == c], base)
                         for c in sorted({r["stage_code"] for r in rs}))
        bands = "".join(comp_row(f'{BANDS[b]} <span class="muted small">{BAND_CHANCE[b]}, odds {BAND_ODDS[b]}</span>',
                                 [r for r in rs if r["band"] == b], base)
                        for b in reversed(range(len(BANDS))) if any(r["band"] == b for r in rs))
        n_band = sum(r["band"] is not None for r in rs)
        # referees in this competition
        by_ref = defaultdict(list)
        for r in rs:
            by_ref[r["ref_id"]].append(r)
        ref_rows = "".join(
            f'<tr><td>{rlink(rid, g[0]["ref"])}</td><td class="n">{len(g)}</td><td class="n">{f2(sr["avg"])}</td>'
            f'<td class="n">{pct(sr["over"][4.5])}</td><td class="n">{f2(sr["yc"])}</td><td class="n">{f2(sr["rc"])}</td><td class="n">{f1(sr["fouls"])}</td></tr>'
            for rid, g in sorted(by_ref.items(), key=lambda kv: (-len(kv[1]), kv[1][0]["ref"])) for sr in [summary(g, base)])
        # clubs in this competition
        ids = {r["id"] for r in rs}
        club_rows = []
        for tid, gs in TEAM_GAMES.items():
            g = [x for x in gs if x["r"]["id"] in ids]
            if not g:
                continue
            ts = team_summary(g)
            club_rows.append((-ts["n"], g[0]["r"]["sides"][g[0]["venue"]]["club"],
                              f'<tr><td>{tlink(tid, g[0]["r"]["sides"][g[0]["venue"]]["club"])}</td><td>{esc(g[0]["r"]["sides"][g[0]["venue"]]["country"])}</td>'
                              f'<td class="n">{ts["n"]}</td><td class="n">{f2(ts["for"])}</td><td class="n">{f2(ts["against"])}</td><td class="n">{f2(ts["total"])}</td>'
                              f'<td class="n">{f1(ts["fouls_for"])}</td><td class="n">{f1(ts["fouls_against"])}</td></tr>'))
        clubs = "".join(x[2] for x in sorted(club_rows))
        # latest results and next games
        latest = "".join(
            f'<tr><td class="n" style="text-align:left" data-v="{r["date"][:10].replace('-', '')}">{fdate_short(r["date"])}</td><td>{esc(STAGES[r["stage_code"]])}</td>'
            f'<td>{tlink(r["sides"]["h"]["id"], r["home"])} – {tlink(r["sides"]["a"]["id"], r["away"])}</td>'
            f'<td class="n">{linked(match_url(r["id"]), esc(r["score"]))}</td>'
            f'<td class="n"><b>{r["pts"]}</b></td><td class="n">{r["hp"]}–{r["ap"]}</td><td>{rlink(r["ref_id"], r["ref"])}</td></tr>'
            for r in sorted(rs, key=lambda r: (r["date"], r["home"]), reverse=True)[:15])
        nxt = []
        for m in matches:
            ko = kickoff(m)
            if (m.get("status") in ("Fixture", "Playing") and ko and ko >= now and m["comp"] == frm
                    and is_qualifying(m.get("stage")) == (comp == "QUAL")):
                nxt.append((ko, m))
        nxt_html = ""
        if nxt:
            items = ""
            for ko, m in sorted(nxt, key=lambda x: x[0])[:12]:
                ref = main_ref(m)
                mu = match_url(m["id"])
                fixture = f'{esc(m["home"]["name"])} v {esc(m["away"]["name"])}'
                items += (f'<li>{greek(ko)} · '
                          f'{linked(mu, fixture)} · '
                          f'{("referee " + rlink(ref["id"], ref["name"])) if ref else "referee not announced yet"}</li>')
            nxt_html = f'<section class="section"><div class="section-head"><h2>Next games</h2></div><ul class="nextlist">{items}</ul></section>'
        n_seasons = len({r["season"] for r in rs})
        fouled = sum(r["fouls"] is not None for r in rs)
        foul_note = "" if fouled == len(rs) else f" Fouls are known for {fouled:,} of the {len(rs):,} games and are averaged over those."
        body = f"""<section class="intro"><p class="eyebrow">Competition · Updated {updated}</p><h2>{esc(name)}</h2>
<p class="lede">Cards in the {esc(name) + (" rounds" if comp == "QUAL" else "")} since 2024–25: {s["n"]:,} games over {n_seasons} season{"s" if n_seasons != 1 else ""}, {len(by_ref)} referees and {len(club_rows)} clubs. Cards count a yellow as 1 and a red as 2, in the 90 minutes, players on the pitch only.</p></section>

<section class="section"><div class="metric-grid">
<div class="metric"><span class="eyebrow">Cards per game</span><strong>{f2(s["avg"])}</strong><small>yellows {f2(s["yc"])} · reds {f2(s["rc"])}</small></div>
<div class="metric"><span class="eyebrow">Over 4.5 cards</span><strong>{pct(s["over"][4.5])}</strong><small>over 3.5 {pct(s["over"][3.5])} · over 5.5 {pct(s["over"][5.5])}</small></div>
<div class="metric"><span class="eyebrow">Home · away</span><strong>{f2(s["hp"])} · {f2(s["ap"])}</strong><small>cards received per game</small></div>
<div class="metric"><span class="eyebrow">1st half · 2nd half</span><strong>{f2(s["p1"])} · {f2(s["p2"])}</strong><small>cards per game</small></div>
</div></section>

<section class="section"><div class="section-head"><h2>By season</h2></div>
<div class="scroll"><table>{COMP_HEAD}<tbody>{seasons}</tbody></table></div></section>

<section class="section"><div class="section-head"><h2>By round</h2></div>
<div class="scroll"><table>{COMP_HEAD}<tbody>{stages}</tbody></table></div></section>

<section class="section"><div class="section-head"><h2>How evenly matched</h2></div>
<div class="scroll"><table>{COMP_HEAD}<tbody>{bands}</tbody></table></div>
<p class="note">The favourite's win chance from the closing match odds with the margin taken out; odds cover {n_band:,} of the {len(rs):,} games.</p></section>

<section class="section"><div class="cols">
<div class="panel"><h3>When the cards come</h3>{bars(s["b"], BUCKETS, fmt=f2, title="Cards per game, minutes ")}</div>
<div class="panel"><h3>Cards in a game</h3>{columns(s["dist"], [str(i) for i in range(9)] + ["9+"])}</div>
</div></section>
{nxt_html}
<section class="section"><div class="section-head"><h2>Referees</h2></div>
<div class="scroll"><table><thead><tr><th>Referee</th><th class="n">Games</th><th class="n">Cards/g</th><th class="n">Over 4.5</th><th class="n">Yellows</th><th class="n">Reds</th><th class="n">Fouls</th></tr></thead><tbody>{ref_rows}</tbody></table></div>
<p class="note">Games in this competition only; each referee's page has the full record.</p></section>

<section class="section"><div class="section-head"><h2>Clubs</h2></div>
<div class="scroll"><table><thead><tr><th>Club</th><th>Country</th><th class="n">Games</th><th class="n" title="Cards the club received per game">Cards for</th><th class="n" title="Cards its opponents received per game">Cards against</th><th class="n">Total</th><th class="n" title="Fouls the club committed per game">Fouls for</th><th class="n" title="Fouls committed against the club per game">Fouls against</th></tr></thead><tbody>{clubs}</tbody></table></div></section>

<section class="section"><div class="section-head"><h2>Latest games</h2></div>
<div class="scroll"><table><thead><tr><th>Date</th><th>Round</th><th>Game</th><th class="n">Score</th><th class="n">Cards</th><th class="n" title="Home side – away side">Split</th><th>Referee</th></tr></thead><tbody>{latest}</tbody></table></div>
<p class="note">Click a heading to sort any table.{foul_note}</p></section>
<p class="foot"><a href="{URL}competitions/">← All competitions</a> · <a href="{URL}method/">How the numbers are made</a></p>"""
        written.append(write(f"competitions/{slug}", page(
            path=f"{URL}competitions/{slug}/", title=f"{name}: cards and referees since 2024-25", h1=name, tab="competitions",
            body=body, script=STATIC_SORT_JS,
            desc=f"Cards in the {name}{' rounds' if comp == 'QUAL' else ''} since 2024-25: {s['n']:,} games, {s['avg']:.2f} cards per game, over 4.5 in "
                 f"{round(100 * s['over'][4.5])}%, by season, round and match balance.")))
    head_se = "".join(f'<th class="n">{se.replace("-", "–")}</th>' for se in seasons_all)
    season_rows = ""
    for comp, frm, slug, name in COMP_PAGES:
        if slug not in by_season_idx:
            continue
        cells = "".join(f'<td class="n">{"–" if v is None else f"{v[1]:.2f} <span class=\"muted small\">({v[0]})</span>"}</td>'
                        for se in seasons_all for v in [by_season_idx[slug][se]])
        season_rows += f'<tr><td><a href="{URL}competitions/{slug}/">{esc(name)}</a></td>{cells}</tr>'
    body = f"""<section class="intro"><p class="eyebrow">Updated {updated}</p><h2>Competitions</h2>
<p class="lede">The Champions League, Europa League and Conference League since 2024–25, and the qualifying rounds of each, side by side. Click a competition for its page, a heading to sort.</p></section>
<section class="section"><div class="scroll"><table>{COMP_HEAD.replace('<th><span class="vh">Group</span></th>', "<th>Competition</th>", 1)}<tbody>{"".join(index)}</tbody></table></div></section>
<section class="section"><div class="section-head"><h2>Cards per game by season</h2></div>
<div class="scroll"><table><thead><tr><th>Competition</th>{head_se}</tr></thead><tbody>{season_rows}</tbody></table></div>
<p class="note">Games in brackets. Cards: yellow 1, red 2, 90 minutes, players on the pitch. Fouls are missing for many qualifying games and are averaged over the games that have them.</p></section>"""
    written.append(write("competitions", page(path=URL + "competitions/", title="Competitions – Cards and Referees", h1="Competitions",
                                              tab="competitions", body=body, script=STATIC_SORT_JS,
                                              desc="Cards per game in the Champions League, Europa League, Conference League and their qualifying rounds "
                                                   "since 2024-25: by season, overs, yellows, reds and fouls.")))
    return written


# ---------------------------------------------------------------- Match Centre (CR-05, 28 Nov 2026)
# A static page per game, played or upcoming: the fixture, referee (and when this site first saw him named), the
# market's match balance, and for played games the settled cards by side and half, fouls, and every card event with
# whether it counts. No model estimate is shown (PROJECT_STATUS D3); predictions are kept privately (uefa_forecast.py).

MATCH_SLUG = {}     # Opta match id -> slug


def assign_slugs(matches):
    """Club and match slugs, before any page links to them."""
    info = {}
    for m in sorted(matches, key=lambda m: day(m)):
        for side in ("home", "away"):
            c = m.get(side) or {}
            if c.get("id"):
                info[c["id"]] = (c["name"], club_country((c.get("country") or {}).get("name") or ""))
    used = defaultdict(list)
    for tid, (nm, _) in info.items():
        used[slugify(nm)].append(tid)
    for s, ids in used.items():
        for tid in ids:
            TEAM_SLUG[tid] = s if len(ids) == 1 else f"{s}-{slugify(info[tid][1]) or tid[:5]}"
    seen = defaultdict(int)
    for m in sorted(matches, key=lambda m: (day(m), m["id"])):
        if not (m.get("home") and m.get("away")) or m["home"].get("id") not in TEAM_SLUG or m["away"].get("id") not in TEAM_SLUG:
            continue
        s = f'{day(m)}-{TEAM_SLUG[m["home"]["id"]]}-{TEAM_SLUG[m["away"]["id"]]}'
        seen[s] += 1
        MATCH_SLUG[m["id"]] = s if seen[s] == 1 else f"{s}-{seen[s]}"
    return info


def match_url(mid):
    return f"{URL}matches/{MATCH_SLUG[mid]}/" if mid in MATCH_SLUG else None


CARD_NAMES = {"YC": "Yellow", "Y2C": "Second yellow (red)", "RC": "Red"}


def match_pages(rows, matches, ref_slugs, updated):
    by_id = {r["id"]: r for r in rows}
    tlink = lambda c: (f'<a href="{URL}teams/{TEAM_SLUG[c["id"]]}/">{esc(c["name"])}</a>' if c.get("id") in TEAM_SLUG else esc(c.get("name") or ""))
    rlink = lambda o: (f'<a href="{URL}{ref_slugs[o["id"]]}/">{esc(o["name"])}</a>' if o["id"] in ref_slugs else esc(o["name"]))
    written = []
    now = datetime.now(timezone.utc)
    for m in matches:
        if m["id"] not in MATCH_SLUG or m.get("status") not in ("Played", "Fixture", "Playing"):
            continue
        r = by_id.get(m["id"])
        ko = kickoff(m)
        when = greek(ko, year=True) if ko else day(m)
        comp = COMPS.get("QUAL" if is_qualifying(m.get("stage")) else m["comp"], m["comp"])
        if is_qualifying(m.get("stage")):
            comp = f'{COMPS[m["comp"]]} qualifying'
        ref = main_ref(m)
        ref_html = (f'Referee {rlink(ref)}{f" <span class=ctry>{esc(country(ref["id"]))}</span>" if country(ref["id"]) else ""}'
                    if ref else "Referee not announced yet")
        seen = appt_seen(m["id"]) if ref else ""
        mk = market(m["id"])
        mk_html = ""
        if mk:
            bd = band(max(mk[0], mk[2]))
            mk_html = (f'<div class="metric"><span class="eyebrow">Market</span><strong>{pct(mk[0])} · {pct(mk[1])} · {pct(mk[2])}</strong>'
                       f'<small>home · draw · away, margin out · {BANDS[bd]} ({BAND_CHANCE[bd]})</small></div>')
        score = ""
        ft = (m.get("scores") or {}).get("ft") or {}
        if m.get("status") == "Played" and ft:
            score = f' <span class="muted">{ft.get("home")}–{ft.get("away")}</span>'
        body_played = ""
        if r:
            sh, sa = r["sides"]["h"], r["sides"]["a"]
            ev = ""
            for c in sorted(m.get("cards") or [], key=_key):
                side = "h" if c.get("contestantId") == m["home"]["id"] else "a"
                if c.get("periodId") not in NORMAL_TIME:
                    status = "extra time: not counted"
                elif after_whistle(m, c):
                    status = "after the final whistle: not counted"
                else:
                    ok = on_pitch(m, c)
                    status = "counted" if ok is not False else "not counted: not on the pitch"
                pts = POINTS.get(c.get("type"), 0)
                ev += (f'<tr><td class="n">{esc(str(c.get("timeMin", "")))}\'</td><td>{esc((m["home"] if side == "h" else m["away"])["name"])}</td>'
                       f'<td>{esc(c.get("playerName") or c.get("officialName") or "staff")}</td><td>{CARD_NAMES.get(c.get("type"), esc(c.get("type") or ""))}</td>'
                       f'<td class="n">{pts if status == "counted" else 0}</td><td class="muted small">{status}</td></tr>')
            body_played = f"""<section class="section"><div class="metric-grid">
<div class="metric"><span class="eyebrow">Cards</span><strong>{r["pts"]}</strong><small>{esc(m["home"]["name"])} {r["hp"]} · {esc(m["away"]["name"])} {r["ap"]}</small></div>
<div class="metric"><span class="eyebrow">Halves</span><strong>{r["p1"]} · {r["p2"]}</strong><small>1st half · 2nd half</small></div>
<div class="metric"><span class="eyebrow">Yellows · reds</span><strong>{r["yc"]} · {r["rc"]}</strong><small>a second yellow counts as its red</small></div>
<div class="metric"><span class="eyebrow">Fouls</span><strong>{"–" if sh["fouls"] is None else sh["fouls"]} · {"–" if sa["fouls"] is None else sa["fouls"]}</strong><small>home · away</small></div>
{mk_html}</div></section>
<section class="section"><div class="section-head"><h2>Every card</h2></div>
<div class="scroll"><table><thead><tr><th class="n">Min</th><th>Team</th><th>Player</th><th>Card</th><th class="n">Counts</th><th><span class="vh">Note</span></th></tr></thead><tbody>{ev or '<tr><td colspan="6" class="muted">No cards.</td></tr>'}</tbody></table></div>
<p class="note">Settled as on the rest of the section: yellow 1, red 2, a second yellow only as its red, 90 minutes and stoppage time only, players on the pitch only.</p></section>"""
        else:
            body_played = (calculation_html(m["id"], m["home"]["name"], m["away"]["name"], ref["name"], extra_tile=mk_html.replace(">Market<", ">Match result<")) if ref else "") or (
                f'<section class="section"><div class="metric-grid">{mk_html}</div></section>' if mk_html else "")
        # the two clubs' records in the data (all their games, not only before this one)
        ctx = ""
        for side in ("home", "away"):
            c = m[side]
            gs = TEAM_GAMES.get(c["id"], [])
            s = team_summary(gs)
            if s:
                ctx += (f'<tr><td>{tlink(c)}</td><td class="n">{s["n"]}</td><td class="n">{f2(s["for"])}</td><td class="n">{f2(s["against"])}</td>'
                        f'<td class="n">{f1(s["fouls_for"])}</td><td class="n">{f1(s["fouls_against"])}</td></tr>')
        ctx_html = (f'<section class="section"><div class="section-head"><h2>The two clubs</h2></div><div class="scroll"><table><thead><tr><th>Club</th>'
                    f'<th class="n">Games</th><th class="n">Cards for</th><th class="n">Cards against</th><th class="n">Fouls for</th><th class="n">Fouls against</th></tr></thead>'
                    f'<tbody>{ctx}</tbody></table></div><p class="note">Per game over all their games in the data, this one included where played.</p></section>') if ctx else ""
        h1 = f'{m["home"]["name"]} – {m["away"]["name"]}'
        body = f"""<section class="intro"><p class="eyebrow">{esc(comp)} · {esc(m.get("stage") or "")} · {when}</p><h2>{tlink(m["home"])} – {tlink(m["away"])}{score}</h2>
<p class="lede">{ref_html}.{(" " + seen + ".") if seen else ""}{(" Venue: " + esc(m["venue"]) + ".") if m.get("venue") else ""}</p></section>
{body_played}{ctx_html}
<p class="foot"><a href="{URL}competitions/">← All competitions</a> · <a href="{URL}method/">How the numbers are made</a></p>"""
        title = fit(f'{h1}: cards and referee, {fdate_short(day(m))}', f'{h1}: cards, {fdate_short(day(m))}', f'{h1} cards')
        desc = (f'{h1}, {comp}, {day(m)}: ' + (f'{r["pts"]} cards ({r["hp"]}–{r["ap"]}), referee {ref["name"]}, every card and fouls.' if r
                                                 else f'referee {"and" if ref else "(not announced yet),"} both clubs\' card records.'))
        written.append(write(f"matches/{MATCH_SLUG[m['id']]}", page(path=match_url(m["id"]), title=title, h1=h1, tab="competitions",
                                                                   body=body, script=STATIC_SORT_JS, desc=desc)))
    return written


SITUATIONS = [("Balanced or slight favourite (favourite under 60%, odds over 1.67)", lambda r: r["band"] is not None and r["band"] <= 1),
              ("Strong or heavy favourite (70% or more, odds up to 1.43)", lambda r: r["band"] is not None and r["band"] >= 3),
              ("First legs", lambda r: r["leg"] == 1),
              ("Second legs", lambda r: r["leg"] == 2)]


def red_stability(rows, min_games=16):
    """Do referees' red-card rates repeat? Correlation of the share of games with a red in each referee's odd and even
    games (by date), referees with min_games or more. Near 0 or below: no."""
    by = defaultdict(list)
    for r in sorted(rows, key=lambda r: r["date"]):
        by[r["ref_id"]].append(r["rc"] > 0)
    pairs = [(sum(v[0::2]) / len(v[0::2]), sum(v[1::2]) / len(v[1::2])) for v in by.values() if len(v) >= min_games]
    if len(pairs) < 3:
        return len(pairs), None
    mx, my = sum(a for a, _ in pairs) / len(pairs), sum(b for _, b in pairs) / len(pairs)
    sxy = sum((a - mx) * (b - my) for a, b in pairs)
    sxx, syy = sum((a - mx) ** 2 for a, _ in pairs), sum((b - my) ** 2 for _, b in pairs)
    return len(pairs), (sxy / math.sqrt(sxx * syy) if sxx and syy else None)


def situation_averages(rows):
    """Average cards per game in each situation and competition, over every referee: what a referee's games in that
    situation are compared with."""
    out = {}
    for label, test in SITUATIONS:
        acc = defaultdict(list)
        for r in rows:
            if test(r):
                acc[r["comp"]].append(r["pts"])
        out[label] = {c: sum(v) / len(v) for c, v in acc.items()}
    return out


def sides(rs):
    """Shares of games in which the home side / the underdog got more cards, level, the other side more."""
    n = len(rs) or 1
    home = [sum(r["hp"] > r["ap"] for r in rs) / n, sum(r["hp"] == r["ap"] for r in rs) / n, sum(r["hp"] < r["ap"] for r in rs) / n]
    dog = lambda r: (r["ap"], r["hp"]) if r["fav"] == "h" else (r["hp"], r["ap"])
    under = [sum(dog(r)[0] > dog(r)[1] for r in rs) / n, sum(dog(r)[0] == dog(r)[1] for r in rs) / n, sum(dog(r)[0] < dog(r)[1] for r in rs) / n]
    return {"home": home, "dog": under}


def situations_panel(rs, sit_avg, sides_all):
    rows_html = ""
    for label, test in SITUATIONS:
        xs = [r for r in rs if test(r)]
        if not xs:
            continue
        mine = sum(r["pts"] for r in xs) / len(xs)
        exp = sum(sit_avg[label].get(r["comp"], mine) for r in xs) / len(xs)
        rows_html += (f'<tr><td>{label}</td><td class="n">{len(xs)}</td><td class="n">{f1(mine)}</td><td class="n">{f1(exp)}</td></tr>')
    me = sides(rs)
    side_rows = "".join(
        f'<tr><td>{lab}</td><td class="n">{pct(me[k][0])}</td><td class="n">{pct(me[k][1])}</td><td class="n">{pct(me[k][2])}</td>'
        f'<td class="n muted">{pct(sides_all[k][0])}</td></tr>'
        for k, lab in (("home", "Home side"), ("dog", "Underdog")))
    return f"""<section class="section"><div class="section-head"><h2>Game situations</h2><a class="small" href="{URL}#drivers">What drives the cards →</a></div><div class="cols">
<div class="panel"><h3>Cards by situation</h3><p class="desc">This referee's cards per game, against every referee's games in the same situations and competitions.</p>
<div class="scroll"><table><thead><tr><th>Situation</th><th class="n">Games</th><th class="n">Cards/g</th><th class="n">All refs</th></tr></thead><tbody>{rows_html}</tbody></table></div></div>
<div class="panel"><h3>Which side gets more cards</h3><p class="desc">Share of this referee's games in which each side got more cards; the last column is every referee.</p>
<div class="scroll"><table><thead><tr><th><span class="vh">Side</span></th><th class="n">More</th><th class="n">Level</th><th class="n">Other more</th><th class="n">All refs</th></tr></thead><tbody>{side_rows}</tbody></table></div></div>
</div></section>
"""


PROFILE_JS = """<script>
document.querySelectorAll('button[data-ps]').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('button[data-ps]').forEach(x => x.classList.toggle('on', x === b));
  document.querySelectorAll('#ps-table tbody[data-ps]').forEach(t => t.hidden = t.dataset.ps !== b.dataset.ps);
}));
</script>"""


def season_table(rs, base):
    """Roadmap Step 13 (29 Nov 2026): the referee's record season by season, all competitions together, each season
    against its own weighted benchmark."""
    def row(label, xs):
        t = summary(xs, base)
        if not t:
            return ""
        idx = round(100 * t["avg"] / t["exp"]) if t["exp"] else None
        return (f'<tr><td>{label}</td><td class="n">{t["n"]}</td><td class="n">{f2(t["avg"])}</td><td class="n">{f2(t["exp"])}</td>'
                f'<td class="n">{"–" if idx is None else idx}</td><td class="n">{f2(t["yc"])}</td><td class="n">{f2(t["rc"])}</td>'
                f'<td class="n">{f1(t["fouls"])}</td><td class="n">{f1(t["units_per100"])}</td></tr>')
    seasons = sorted({r["season"] for r in rs})
    body = "".join(row(se.replace("-", "–"), [r for r in rs if r["season"] == se]) for se in seasons)
    if len(seasons) > 1:
        body += row("<b>All seasons</b>", rs)
    return (f'<section class="section"><div class="section-head"><h2>By season</h2></div>'
            f'<div class="scroll"><table><thead><tr><th>Season</th><th class="n">Games</th><th class="n">Cards/g</th>'
            f'<th class="n" title="The average game of the same competitions and seasons, weighted by the referee\'s games">Benchmark</th>'
            f'<th class="n" title="100 x cards per game / benchmark">Card Index</th><th class="n">YC/g</th><th class="n">RC/g</th>'
            f'<th class="n">Fouls/g</th><th class="n" title="Card units per 100 fouls, games with fouls for both teams">Cards/100 fouls</th></tr></thead>'
            f'<tbody>{body}</tbody></table></div>'
            f'<p class="note">All competitions of each season together, qualifying included. One season of a referee is a small sample: '
            f'season-to-season changes are mostly noise until a referee has many games in both.</p></section>')


# ---------------------------------------------------------------- the domestic leagues, seen from the UEFA pages

LEAGUE_GAMES = ROOT / "_leagues" / "games.json"      # written by scripts/leagues_data.py
LEAGUE_NAMES = {"PL": "Premier League", "LL": "LaLiga", "SA": "Serie A", "BL": "Bundesliga"}
_league = None


def unique_slugs(names):
    """id -> slug from id -> name; two ids with one name get the id's start (the rule of the UEFA referee slugs)."""
    used = defaultdict(list)
    for i, nm in names.items():
        used[slugify(nm)].append(i)
    return {i: (sl if len(ids) == 1 else f"{sl}-{i[:5]}") for sl, ids in used.items() for i in ids}


def league_data():
    """The league games by referee, the league-season averages and the league referee slugs (one place for both
    builders: scripts/build_league_cards.py uses the same slugs)."""
    global _league
    if _league is None:
        gs = json.loads(LEAGUE_GAMES.read_text(encoding="utf-8")) if LEAGUE_GAMES.exists() else {}
        acc = defaultdict(lambda: [0, 0])
        by_ref = defaultdict(list)
        for g in gs.values():
            a = acc[(g["league"], g["season"])]
            a[0] += sum(g["units"]); a[1] += 1
            by_ref[g["ref"]].append(g)
        _league = {"by_ref": by_ref, "base": {k: v[0] / v[1] for k, v in acc.items()},
                   "slugs": unique_slugs({g["ref"]: g["ref_name"] for g in gs.values()})}
    return _league


def league_block(rid):
    """A UEFA referee profile's block on the referee's domestic-league games, against the league's own average."""
    d = league_data()
    gs = d["by_ref"].get(rid)
    if not gs:
        return ""
    n = len(gs)
    pts = sum(sum(g["units"]) for g in gs)
    exp = sum(d["base"][(g["league"], g["season"])] for g in gs)
    lgs = Counter(g["league"] for g in gs)
    rc = sum(sum(g["rc"]) for g in gs)
    yc = sum(sum(g["yc"]) for g in gs)
    over = sum(sum(g["units"]) > 4.5 for g in gs)
    return (f'<section class="section"><div class="section-head"><h2>In the domestic league</h2></div>'
            f"<p class=\"desc\">The same referee's games in the {' and '.join(LEAGUE_NAMES[k] for k, _ in lgs.most_common())}, counted the same way "
            f"and set against the league's own average, never mixed with the UEFA games above.</p>"
            f'<div class="metric-grid"><div class="metric"><span class="eyebrow">League games</span><strong>{n}</strong><small>since 2024–25</small></div>'
            f'<div class="metric"><span class="eyebrow">Cards per game</span><strong>{f1(pts / n)}</strong><small>league average {f1(exp / n)}</small></div>'
            f'<div class="metric"><span class="eyebrow">Referee Card Index</span><strong>{round(100 * pts / exp)}</strong><small>100 = league average</small></div>'
            f'<div class="metric"><span class="eyebrow">Yellows · reds</span><strong>{f2(yc / n)} · {f2(rc / n)}</strong><small>per game · over 4.5 in {pct(over / n)}</small></div></div>'
            f'<p class="note"><a href="{URL}leagues/referees/{d["slugs"][rid]}/">The full domestic-league record →</a></p></section>')


def team_link(side):
    tid = side.get("id")
    return f'<a href="{URL}teams/{TEAM_SLUG[tid]}/">{esc(side["club"])}</a>' if tid in TEAM_SLUG else esc(side["club"])


def score_link(r):
    mu = match_url(r["id"])
    return f'<a class="muted small" href="{mu}">{esc(r["score"])}</a>' if mu else esc(r["score"])


# opens a region's or tier's games under its row (8 Dec 2026, on request); one listener per page however many tables
REGION_JS = """<script>
if (!window.REGION_OPEN) { window.REGION_OPEN = 1; document.addEventListener('click', e => {
  const b = e.target.closest('button[data-rg]'); if (!b) return;
  const open = b.getAttribute('aria-expanded') !== 'true'; b.setAttribute('aria-expanded', open);
  b.textContent = (open ? '▾' : '▸') + b.textContent.slice(1);
  b.closest('table').querySelectorAll(`tr[data-of="${b.dataset.rg}"]`).forEach(tr => tr.hidden = !open);
}); }
</script>"""


def region_panel(rs, base, tiers=False):
    """Referee profile (8 Dec 2026, on request): the referee's games by the region of the clubs, regions as on the
    Countries page; with tiers=True the same by UEFA association ranking tier. A game counts for every group one of its
    clubs is in; the group's clubs' cards are per team game."""
    names = [t for t, _ in TIERS] if tiers else list(REGIONS)
    group_of = tier_of if tiers else REGION_OF.get
    rows = []
    for i, rname in enumerate(names):
        xs, own, opp, tg = [], 0, 0, 0
        for r in rs:
            hit = False
            for k, o in (("h", "a"), ("a", "h")):
                if group_of(r["sides"][k]["country"]) == i:
                    own += r[k + "p"]; opp += r[o + "p"]; tg += 1; hit = True
            if hit:
                xs.append(r)
        if xs:
            g = summary(xs, base)
            key = f'{"t" if tiers else "r"}{i}'
            games = "".join(
                f'<tr class="club sub" data-of="{key}" hidden><td class="n" style="text-align:left" data-v="{r["date"][:10].replace("-", "")}">{fdate_short(r["date"])}</td>'
                f'<td colspan="7">{team_link(r["sides"]["h"])} – {team_link(r["sides"]["a"])} '
                f'{score_link(r)}'
                f' <span class="muted small">· {COMPS[r["comp"]]} · cards {r["hp"]}–{r["ap"]}, total</span> <b>{r["pts"]}</b></td></tr>'
                for r in sorted(xs, key=lambda r: r["date"], reverse=True))
            rows.append((i if tiers else -len(xs), f'<tr data-id="{key}"><td><button class="exp" data-rg="{key}" aria-expanded="false">▸ {rname}</button></td><td class="n">{len(xs)}</td><td class="n"><b>{f1(g["avg"])}</b></td><td class="n">{f1(g["exp"])}</td>'
                                  f'<td class="n">{f2(own / tg)}</td><td class="n">{f2(opp / tg)}</td><td class="n">{f2(g["yc"])}</td><td class="n">{f2(g["rc"])}</td></tr>' + games))
    if not rows:
        return ""
    body = "".join(h for _, h in sorted(rows, key=lambda x: x[0]))
    if tiers:
        head = ("By the clubs' UEFA ranking", "Countries by UEFA ranking →",
                "The referee's games with a club from each tier of the UEFA association ranking (the five-season country coefficient): "
                "Top 5 (ranked 1–5), High (6–15), Middle (16–30), Low (31–55). A game between two tiers counts in both rows. Cards per game "
                "are for the whole game; the tier's clubs and their opponents are per club per game.", "Tier", "Tier's clubs")
    else:
        head = ("By the clubs' region", "Countries by region →",
                "The referee's games with a club from each region. A game between two regions counts in both rows. Cards per game are for "
                "the whole game; the region's clubs and their opponents are per club per game. Regions as on the Countries page.", "Region", "Region's clubs")
    return REGION_JS + f"""<section class="section"><div class="section-head"><h2>{head[0]}</h2><a class="small" href="{URL}countries/">{head[1]}</a></div>
<p class="desc">{head[2]} Click a row to see its games.</p>
<div class="scroll"><table><thead><tr><th>{head[3]}</th><th class="n">Games</th><th class="n">Cards/g</th><th class="n">Comp. avg</th><th class="n" title="Cards to these clubs, per club per game">{head[4]}</th><th class="n" title="Cards to their opponents, per game">Opponents</th><th class="n">YC/g</th><th class="n">RC/g</th></tr></thead><tbody>{body}</tbody></table></div></section>"""


def profile(rid, name, slug, rs, base, nxt, seasons, updated, sit_avg, sides_all, red_all):
    s = summary(rs, base)
    comps = {r["comp"] for r in rs}
    n_q = sum(r["comp"] == "QUAL" for r in rs)
    n_split = f" ({s['n'] - n_q} in the main competitions, {n_q} in qualifying)" if n_q and n_q < s["n"] else (" in qualifying" if n_q else "")
    # by competition, one table per season chosen with pills (user, 28 Nov 2026)
    ref_seasons = sorted({r["season"] for r in rs})
    split_bodies, split_pills = "", ""
    for key in ref_seasons + ["all"]:
        xs = rs if key == "all" else [r for r in rs if r["season"] == key]
        body_rows = ""
        for comp in COMP_ORDER:
            cx = [r for r in xs if r["comp"] == comp]
            if cx:
                g = summary(cx, base)
                body_rows += (f'<tr><td>{COMPS[comp]}</td><td class="n">{g["n"]}</td><td class="n">{f1(g["avg"])}</td>'
                              f'<td class="n">{f1(g["exp"])}</td><td class="n">{f2(g["yc"])}</td><td class="n">{f2(g["rc"])}</td>'
                              f'<td class="n">{f1(g["fouls"])}</td></tr>')
        if len({r["comp"] for r in xs}) > 1:
            g = summary(xs, base)
            body_rows += (f'<tr><td><b>All competitions</b></td><td class="n"><b>{g["n"]}</b></td><td class="n"><b>{f1(g["avg"])}</b></td>'
                          f'<td class="n">{f1(g["exp"])}</td><td class="n">{f2(g["yc"])}</td><td class="n">{f2(g["rc"])}</td>'
                          f'<td class="n">{f1(g["fouls"])}</td></tr>')
        split_bodies += f'<tbody data-ps="{key}"{"" if key == "all" else " hidden"}>{body_rows}</tbody>'
        split_pills += (f'<button class="chip{" on" if key == "all" else ""}" data-ps="{key}">'
                        f'{"All seasons" if key == "all" else key.replace("-", "–")}</button>')
    # match history
    hist = ""
    for r in sorted(rs, key=lambda r: r["date"], reverse=True):
        ex = f' title="Not counted: {esc(", ".join(r["excluded"]))}"' if r["excluded"] else ""
        hist += (f'<tr><td class="n" style="text-align:left" data-v="{r["date"][:10].replace('-', '')}">{fdate_short(r["date"])}</td><td><span class="tag">{r["comp"]}</span></td>'
                 f'<td>{team_link(r["sides"]["h"])} – {team_link(r["sides"]["a"])} <a class="muted small" href="{match_url(r["id"])}">{esc(r["score"])}</a></td>'
                 f'<td class="n">{r["hp"]}</td><td class="n">{r["ap"]}</td><td class="n"{ex}><b>{r["pts"]}</b>{"*" if r["excluded"] else ""}</td>'
                 f'<td class="n">{r["yc"]}</td><td class="n">{r["rc"]}</td><td class="n">{r["p1"]}–{r["p2"]}</td><td class="n">{"–" if r["fouls"] is None else r["fouls"]}</td></tr>')
    last10 = summary(sorted(rs, key=lambda r: r["date"])[-10:], base)
    se = s["sd"] / math.sqrt(s["n"]) if s["n"] > 1 else None
    rng = f'{f1(max(0, s["avg"] - t95(s["n"] - 1) * se))}–{f1(s["avg"] + t95(s["n"] - 1) * se)}' if se else "–"
    # Referee Card Index (user, 29 Nov 2026: D8 "just want one index"): 100 x cards per game / the weighted
    # competition-season benchmark, with the same 90% range scaled to it; competition and season are the only adjustment
    idx = round(100 * s["avg"] / s["exp"]) if s["exp"] else None
    idx_rng = (f'{round(100 * max(0, s["avg"] - t95(s["n"] - 1) * se) / s["exp"])}–{round(100 * (s["avg"] + t95(s["n"] - 1) * se) / s["exp"])}'
               if se and s["exp"] else None)
    nxt_html = ""
    if nxt:
        ko, m = nxt
        nxt_html = (f'<div class="panel" style="margin-top:18px"><p class="eyebrow">Next appointment</p><h3>{esc(m["home"]["name"])} – {esc(m["away"]["name"])}</h3>'
                    f'<p class="muted" style="margin:0">{COMPS[m["comp"]]} · {esc(m.get("stage") or "")} · {greek(ko, year=True)}</p>{lines_html(m["id"])}</div>')
    first = s["first"]
    med_first = first[len(first) // 2] if first else None
    body = f"""<section class="intro"><p class="eyebrow">Referee profile · Updated {updated}</p><h2>{with_country(name, rid)}</h2>
<p class="lede">{esc(name)}'s card and foul record in UEFA club competitions since 2024–25: {s["n"]} game{'s' if s['n'] != 1 else ''}{n_split} {comp_tags(comps)}</p></section>
{nxt_html}
<section class="section"><div class="metric-grid m5">
<div class="metric"><span class="eyebrow">Cards per game</span><strong>{f1(s["avg"])}</strong><small>competition average {f1(s["exp"])}</small></div>
<div class="metric"><span class="eyebrow">Referee Card Index</span><strong>{"–" if idx is None else idx}</strong><small>100 = competition average{f" · 90% range {idx_rng}" if idx_rng else ""}</small></div>
<div class="metric"><span class="eyebrow">Over 4.5 cards</span><strong>{pct(s["over"][4.5])}</strong><small>of the referee's games</small></div>
<div class="metric"><span class="eyebrow">Yellows · reds</span><strong>{f2(s["yc"])} · {f2(s["rc"])}</strong><small>per game</small></div>
<div class="metric"><span class="eyebrow">Fouls per game</span><strong>{f1(s["fouls"])}</strong><small>{f1(s["units_per100"])} cards per 100 fouls</small></div>
</div>
<p class="note">{esc(name)}'s games averaged {f1(s["avg"])} cards; the average game in the same competitions and seasons had {f1(s["exp"])}. Last 10 games: {f1(last10["avg"])} cards a game. {reliability(s["n"])} A 90% range for the true average: {rng} cards. A red card in {sum(r["rc"] > 0 for r in rs)} of {s["n"]} games ({pct(sum(r["rc"] > 0 for r in rs) / s["n"])}); every referee {pct(red_all)}, and red-card rates hardly carry over from game to game.</p></section>

<section class="section"><div class="section-head"><h2>Card record</h2></div><div class="cols">
<div class="panel"><h3>Match card totals</h3><p class="desc">How many cards the referee's games produced (yellow 1, red 2).</p>{columns(s["dist"], [str(i) for i in range(9)] + ["9+"])}
<p class="note">Over 3.5 in {pct(s["over"][3.5])} · over 4.5 in {pct(s["over"][4.5])} · over 5.5 in {pct(s["over"][5.5])} of the referee's games.</p></div>
<div class="panel"><h3>When the cards come</h3><p class="desc">Cards per game by quarter-hour, stoppage time in the last block of each half.</p>{bars(s["b"], BUCKETS, f2)}
<p class="note">First half {f1(s["p1"])} · second half {f1(s["p2"])} per game{f" · median first card in minute {med_first}" if med_first is not None else ""}.</p></div>
</div></section>

<section class="section"><div class="cols">
<div class="panel"><h3>Home and away</h3><p class="desc">Cards per game to each side.</p>{bars([s["hp"], s["ap"]], ["Home", "Away"], f2)}</div>
<div class="panel"><h3>Fouls and sanctions</h3><p class="desc">The referee's games, from the {s["n_fouls"]} of {s["n"]} with fouls recorded for both teams.</p>
<div class="metric-grid" style="grid-template-columns:repeat(2,minmax(0,1fr))"><div class="metric"><span class="eyebrow">Fouls per game</span><strong>{f1(s["fouls"])}</strong><small>home {f1(s["home_fouls"])} · away {f1(s["away_fouls"])}</small></div>
<div class="metric"><span class="eyebrow">Cards per 100 fouls</span><strong>{f1(s["units_per100"])}</strong><small>yellow 1, red 2</small></div>
<div class="metric"><span class="eyebrow">Yellows per 100 fouls</span><strong>{f1(s["yc_per100"])}</strong><small>yellow cards only</small></div>
<div class="metric"><span class="eyebrow">Every referee</span><strong>{f1(FOUL_ALL["units_per100"])}</strong><small>cards per 100 fouls · {f1(FOUL_ALL["fouls"])} fouls a game</small></div></div>
<p class="note">Totals over totals. Cards also come for dissent, time-wasting and other offences, so this is not the chance that a foul is carded.</p></div>
</div></section>

{situations_panel(rs, sit_avg, sides_all)}
{region_panel(rs, base)}
{region_panel(rs, base, tiers=True)}
{season_table(rs, base)}
{league_block(rid)}
<section class="section"><div class="section-head"><h2>By competition</h2></div>
<div class="controls"><div class="seg" role="group" aria-label="Season">{split_pills}</div></div>
<div class="scroll"><table id="ps-table"><thead><tr><th>Competition</th><th class="n">Games</th><th class="n">Cards/g</th><th class="n">Comp. avg</th><th class="n">YC/g</th><th class="n">RC/g</th><th class="n">Fouls/g</th></tr></thead>{split_bodies}</table></div></section>

<section class="section"><div class="section-head"><h2>Every game</h2><span class="muted small">Cards: home · away · total · YC · RC · 1st–2nd half</span></div>
<div class="scroll"><table class="sortable"><thead><tr><th>Date</th><th><span class="vh">Competition</span></th><th>Game</th><th class="n">Home</th><th class="n">Away</th><th class="n">Cards</th><th class="n">YC</th><th class="n">RC</th><th class="n">Halves</th><th class="n">Fouls</th></tr></thead><tbody>{hist}</tbody></table></div>
<p class="note">* in the Cards column: the game had a card that is not counted, because it went to a manager or staff member, a substitute who never came on or a player already substituted off, or came after the final whistle. Hover the total to see whose. Click any heading to sort.</p></section>
<p class="foot"><a href="{URL}">← Cards and Referees</a> · <a href="{URL}method/">How the numbers are made</a></p>"""
    nat = f" ({country(rid)})" if country(rid) else ""
    title = fit(f"{name}{nat}: referee cards and stats", f"{name}: referee cards and stats", f"{name}: referee stats")
    desc = f"{name}{nat}: UEFA referee record since 2024-25: {s['n']} games, {s['avg']:.1f} cards per game, card timing, home and away, fouls and every game."
    return write(slug, page(path=f"{URL}{slug}/", title=title, h1=name, desc=desc, body=body, tab="referees", script=PROFILE_JS + STATIC_SORT_JS))


DASH_JS = r"""
<script>
(() => {
const D = window.UEFA, C = {UCL:'Champions League', UEL:'Europa League', UECL:'Conference League', QUAL:'Qualifying'};
let season = 'all', comp = 'main', minN = 3, sortKey = 'n', sortDir = -1, query = '', stComp = 'sel';   // stComp: the By stage pills ('sel' = the selection above)
const fold = t => (t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
// one script for the overview and the rankings page: a missing element takes writes and listeners silently
const NONE = {set textContent(v) {}, set innerHTML(v) {}, addEventListener() {}};
const $ = s => document.querySelector(s) || NONE, f1 = x => x == null || isNaN(x) ? '–' : x.toFixed(1), f2 = x => x == null || isNaN(x) ? '–' : x.toFixed(2);
const inComp = r => comp === 'all' || (comp === 'main' ? r[0] !== 'QUAL' : r[0] === comp);
const pick = () => D.m.filter(r => (season === 'all' || r[1] === season) && inComp(r));
const base = {}; { const a = {}; D.m.forEach(r => { const k = r[0] + r[1]; (a[k] = a[k] || [0, 0]); a[k][0] += r[3] + r[4]; a[k][1]++; }); for (const k in a) base[k] = a[k][0] / a[k][1]; }
function agg(rs) {
  const n = rs.length; if (!n) return null;
  let p = 0, e = 0, hp = 0, ap = 0, p1 = 0, p2 = 0, yc = 0, rc = 0, f = 0, fn = 0, o45 = 0;
  rs.forEach(r => { const t = r[3] + r[4]; p += t; e += base[r[0] + r[1]]; hp += r[3]; ap += r[4]; p1 += r[5]; p2 += r[6]; yc += r[7]; rc += r[8]; if (r[9] != null) { f += r[9]; fn++; } if (t > 4.5) o45++; });
  return {n, avg: p / n, exp: e / n, idx: (p + D.shrink * e / n) / (e + D.shrink * e / n), hp: hp / n, ap: ap / n, p1: p1 / n, p2: p2 / n, yc: yc / n, rc: rc / n, fouls: fn ? f / fn : null, o45: o45 / n};
}
function render() {
  const rs = pick(), a = agg(rs) || {};
  const refs = new Set(rs.map(r => r[2]));
  $('#k-m').textContent = rs.length; $('#k-r').textContent = refs.size; $('#k-c').textContent = f1(a.avg); $('#k-f').textContent = f1(a.fouls);
  $('#k-cs').textContent = a.n ? `home ${f1(a.hp)} · away ${f1(a.ap)} · reds ${f2(a.rc)}` : '';
  $('#k-fs').textContent = a.n && a.fouls ? `one card every ${f1(a.fouls / (a.yc + a.rc))} fouls` : '';
  // rankings
  const by = {}; rs.forEach(r => (by[r[2]] = by[r[2]] || []).push(r));
  const qq = fold(query);
  let list = Object.entries(by).map(([i, xs]) => ({i: +i, ...agg(xs)})).filter(x => x.n >= minN && (!qq || fold(D.refs[x.i][0] + ' ' + (D.refs[x.i][2] || '')).includes(qq)));
  list.sort((x, y) => sortKey === 'name' ? sortDir * D.refs[x.i][0].localeCompare(D.refs[y.i][0]) : sortDir * ((x[sortKey] ?? -1) - (y[sortKey] ?? -1)));
  $('#rank tbody').innerHTML = list.map(x => `<tr><td><a href="${D.url}${D.refs[x.i][1]}/">${D.refs[x.i][0]}</a>${D.refs[x.i][2] ? ` <span class="ctry">${D.refs[x.i][2]}</span>` : ''}</td><td class="n">${x.n}</td><td class="n">${f1(x.avg)}</td><td class="n">${f2(x.yc)}</td><td class="n">${f2(x.rc)}</td><td class="n">${f1(x.hp)}</td><td class="n">${f1(x.ap)}</td><td class="n">${f1(x.p1)}</td><td class="n">${f1(x.p2)}</td><td class="n">${f1(x.fouls)}</td><td class="n">${Math.round(100 * x.o45)}%</td></tr>`).join('') || `<tr><td colspan="11" class="muted">${qq ? 'No referee matches that search in this selection.' : 'No referee has that many games in this selection.'}</td></tr>`;
  $('#rank-note').textContent = `${list.length} referee${list.length === 1 ? '' : 's'} with ${minN}+ game${minN === 1 ? '' : 's'} · ${season === 'all' ? 'all seasons' : season.replace('-', '–')} · ${comp === 'all' ? 'main competitions and qualifying' : comp === 'main' ? 'main competitions' : C[comp]}`;
  document.querySelectorAll('#rank th.sort').forEach(th => th.dataset.k === sortKey ? th.setAttribute('aria-sort', sortDir < 0 ? 'descending' : 'ascending') : th.removeAttribute('aria-sort'));
  // competitions
  const cs = season === 'all' ? D.m : D.m.filter(r => r[1] === season);
  $('#comp tbody').innerHTML = [['UCL'], ['UEL'], ['UECL'], ['QUAL', 'UCL'], ['QUAL', 'UEL'], ['QUAL', 'UECL']].map(([c, f]) => { const x = agg(cs.filter(r => r[0] === c && (!f || r[16] === f))); return x ? `<tr><td>${f ? C[f] + ' qualifying' : C[c]}</td><td class="n">${x.n}</td><td class="n">${f1(x.avg)}</td><td class="n">${f2(x.yc)}</td><td class="n">${f2(x.rc)}</td><td class="n">${f1(x.hp)}–${f1(x.ap)}</td><td class="n">${f1(x.p1)}–${f1(x.p2)}</td><td class="n">${f1(x.fouls)}</td><td class="n">${Math.round(100 * x.o45)}%</td></tr>` : ''; }).join('');
  // distribution and timing
  const dist = Array(10).fill(0); rs.forEach(r => dist[Math.min(r[3] + r[4], 9)]++); const top = Math.max(...dist, 1);
  $('#dist').innerHTML = dist.map((c, i) => { const p = rs.length ? Math.round(100 * c / rs.length) : 0; return `<span style="height:${100 * c / top}%" title="${i === 9 ? '9+' : i} cards: ${c} games (${p}%)"><i>${p}%</i></span>`; }).join('');
  const b = [0, 0, 0, 0, 0, 0]; rs.forEach(r => r[10].forEach((v, i) => b[i] += v)); const bt = Math.max(...b, 1);
  $('#timing').innerHTML = b.map((v, i) => `<div class="row" title="${D.buckets[i]}: ${f2(v / (rs.length || 1))} cards per game"><span>${D.buckets[i]}</span><span class="track"><span class="fill" style="width:${100 * v / bt}%"></span></span><span class="v">${f2(v / (rs.length || 1))}</span></div>`).join('');
  // what drives the cards
  const pc = x => Math.round(100 * x) + '%', bandName = (i) => `${D.bands[i]}</td><td class="n">${D.bandChance[i]}</td><td class="n">${D.bandOdds[i]}`;
  // heavy favourite first (user, 28 Nov 2026)
  $('#drv-band tbody').innerHTML = D.bands.map((_, k) => D.bands.length - 1 - k).map(k => { const xs = rs.filter(r => r[11] === k), n = xs.length; if (!n) return '';
    let f = 0, u = 0, um = 0, lv = 0, fm = 0; xs.forEach(r => { const fv = r[12] ? r[3] : r[4], dg = r[12] ? r[4] : r[3]; f += fv; u += dg; if (dg > fv) um++; else if (dg === fv) lv++; else fm++; });
    return `<tr><td>${bandName(k)}</td><td class="n">${n}</td><td class="n">${f1((f + u) / n)}</td><td class="n">${f2(f / n)}</td><td class="n">${f2(u / n)}</td><td class="n">${pc(um / n)}</td><td class="n">${pc(lv / n)}</td><td class="n">${pc(fm / n)}</td><td class="n">${pc(xs.filter(r => r[8] > 0).length / n)}</td></tr>`; }).join('');
  const sideRow = (label, xs, mine) => { const n = xs.length; if (!n) return ''; let m = 0, l = 0, o = 0; xs.forEach(r => { const [a, b] = mine(r); if (a > b) m++; else if (a === b) l++; else o++; });
    return `<tr><td>${label}</td><td class="n">${pc(m / n)}</td><td class="n">${pc(l / n)}</td><td class="n">${pc(o / n)}</td></tr>`; };
  $('#drv-side tbody').innerHTML = sideRow('Home side', rs, r => [r[3], r[4]]) + sideRow('Underdog', rs, r => r[12] ? [r[4], r[3]] : [r[3], r[4]]);
  const legRow = (label, xs) => xs.length ? `<tr><td>${label}</td><td class="n">${xs.length}</td><td class="n">${f1(xs.reduce((s, r) => s + r[3] + r[4], 0) / xs.length)}</td><td class="n">${f2(xs.reduce((s, r) => s + r[3], 0) / xs.length)}</td><td class="n">${f2(xs.reduce((s, r) => s + r[4], 0) / xs.length)}</td></tr>` : '';
  $('#drv-legs tbody').innerHTML = (legRow('First legs', rs.filter(r => r[13] === 1)) + legRow('Second leg, home side leading', rs.filter(r => r[13] === 2 && r[14] === 1)) +
    legRow('Second leg, level', rs.filter(r => r[13] === 2 && r[14] === 0)) + legRow('Second leg, home side trailing', rs.filter(r => r[13] === 2 && r[14] === -1))) ||
    '<tr><td colspan="5" class="muted">No two-legged ties in this selection yet.</td></tr>';
  // more patterns
  const rel = xs => { const p = xs.reduce((t, r) => t + r[3] + r[4], 0), e = xs.reduce((t, r) => t + base[r[0] + r[1]], 0); return e ? p / e : null; };
  const rsSt = stComp === 'sel' ? rs : D.m.filter(r => (season === 'all' || r[1] === season) && r[0] === stComp);
  $('#pat-stage tbody').innerHTML = D.stages.map((st, k) => { const xs = rsSt.filter(r => r[15] === k); if (!xs.length) return '';
    const x = rel(xs); return `<tr><td>${st}</td><td class="n">${xs.length}</td><td class="n">${f1(xs.reduce((t, r) => t + r[3] + r[4], 0) / xs.length)}</td><td class="n">${x == null ? '–' : (x >= 1 ? '+' : '−') + Math.abs(Math.round(100 * (x - 1))) + '%'}</td></tr>`; }).join('');
  $('#pat-red tbody').innerHTML = [['UCL', 'Champions League'], ['UEL', 'Europa League'], ['UECL', 'Conference League'], ['QUAL', 'Qualifying'], ['all', 'All selected']].map(([c, nm]) => {
    const xs = rs.filter(r => c === 'all' || r[0] === c); if (!xs.length) return '';
    return `<tr><td>${nm}</td><td class="n">${xs.length}</td><td class="n">${Math.round(100 * xs.filter(r => r[8] > 0).length / xs.length)}%</td><td class="n">${f2(xs.reduce((t, r) => t + r[8], 0) / xs.length)}</td></tr>`; }).join('');
  const byC = {}; rs.forEach(r => { const c = D.refs[r[2]][2] || '?'; (byC[c] = byC[c] || []).push(r); });
  $('#pat-country tbody').innerHTML = Object.entries(byC).filter(([c, xs]) => c !== '?' && xs.length >= 15).sort((a, b) => b[1].length - a[1].length).map(([c, xs]) => {
    const a = agg(xs); return `<tr><td>${c}</td><td class="n">${new Set(xs.map(r => r[2])).size}</td><td class="n">${xs.length}</td><td class="n">${f1(a.avg)}</td></tr>`; }).join('') ||
    '<tr><td colspan="4" class="muted">No country has 15 games in this selection.</td></tr>';
  const hb = [[], [], [], [], []]; rs.forEach(r => hb[Math.min(r[5], 4)].push(r[6]));
  $('#pat-halves tbody').innerHTML = hb.map((xs, k) => xs.length ? `<tr><td>${k === 4 ? '4 or more' : k} card${k === 1 ? '' : 's'}</td><td class="n">${xs.length}</td><td class="n">${f2(xs.reduce((t, v) => t + v, 0) / xs.length)}</td></tr>` : '').join('');
  { const n = rs.length, mx = rs.reduce((t, r) => t + r[5], 0) / (n || 1), my = rs.reduce((t, r) => t + r[6], 0) / (n || 1);
    let sxy = 0, sxx = 0, syy = 0; rs.forEach(r => { sxy += (r[5] - mx) * (r[6] - my); sxx += (r[5] - mx) ** 2; syy += (r[6] - my) ** 2; });
    const c = sxx && syy ? sxy / Math.sqrt(sxx * syy) : 0;
    $('#pat-halves-note').textContent = n ? `Correlation between first-half and second-half cards: ${c.toFixed(2)} (0 = none). A busy first half says almost nothing about the second.` : ''; }
  // same-country games against other knockout games
  { const ko = r => r[15] >= 8 && r[15] <= 12;
    const row = (lb, xs) => { const n = xs.length; if (!n) return ''; const x = rel(xs);
      return `<tr><td>${lb}</td><td class="n">${n}</td><td class="n">${f1(xs.reduce((t, r) => t + r[3] + r[4], 0) / n)}</td><td class="n">${x == null ? '–' : (x >= 1 ? '+' : '−') + Math.abs(Math.round(100 * (x - 1))) + '%'}</td><td class="n">${pc(xs.filter(r => r[8] > 0).length / n)}</td></tr>`; };
    $('#pat-same tbody').innerHTML = (row('Same-country games', rs.filter(r => r[17] === 1)) + row('Other knockout games', rs.filter(r => r[17] !== 1 && ko(r))) + row('All other games', rs.filter(r => r[17] !== 1))) ||
      '<tr><td colspan="5" class="muted">No games in this selection.</td></tr>';
    const n = rs.filter(r => r[17] === 1).length;
    $('#pat-same-note').textContent = n ? (n < 40 ? `Only ${n} same-country game${n === 1 ? '' : 's'} in this selection: too few to call a pattern either way.` : '') : 'No same-country games in this selection: clubs from one country cannot meet before the knockout rounds.'; }
  // seasons trend
  $('#trend tbody').innerHTML = D.seasons.map(s => { const x = agg(D.m.filter(r => r[1] === s && inComp(r))); return x ? `<tr><td>${s.replace('-', '–')}</td><td class="n">${x.n}</td><td class="n">${f1(x.avg)}</td><td class="n">${f1(x.hp)}–${f1(x.ap)}</td><td class="n">${f1(x.p1)}–${f1(x.p2)}</td><td class="n">${f1(x.fouls)}</td></tr>` : ''; }).join('');
  document.querySelectorAll('main table').forEach(applySort);
}
document.querySelectorAll('[data-season]').forEach(b => b.addEventListener('click', () => { season = b.dataset.season; document.querySelectorAll('[data-season]').forEach(x => x.classList.toggle('on', x === b)); render(); }));
document.querySelectorAll('[data-comp]').forEach(b => b.addEventListener('click', () => { comp = b.dataset.comp; document.querySelectorAll('[data-comp]').forEach(x => x.classList.toggle('on', x === b)); render(); }));
document.querySelectorAll('[data-stc]').forEach(b => b.addEventListener('click', () => { stComp = b.dataset.stc; document.querySelectorAll('[data-stc]').forEach(x => x.classList.toggle('on', x === b)); render(); }));
$('#minn').addEventListener('input', e => { minN = Math.max(1, +e.target.value || 1); render(); });
// referee search (user, 28 Nov 2026, D2): name or country, accents ignored
$('#q').addEventListener('input', e => { query = e.target.value; render(); });
document.querySelectorAll('#rank th.sort').forEach(th => th.addEventListener('click', () => { const k = th.dataset.k; sortDir = sortKey === k ? -sortDir : (k === 'name' ? 1 : -1); sortKey = k; render(); }));
// every table on the page sorts by a click on any heading (user, 28 Nov 2026); the choice survives a filter change
const SORT = new Map();
const num = t => { const m = t.replace(/−/g, '-').replace(/,/g, '').match(/[-+]?\d+(?:\.\d+)?/); return m ? parseFloat(m[0]) : null; };
function applySort(t) {
  const st = SORT.get(t), tb = t.tBodies[0]; if (!st || !tb) return;
  const rows = [...tb.rows].filter(r => r.cells.length > 1); if (rows.length < 2) return;
  const vals = rows.map(r => (r.cells[st.i] ? r.cells[st.i].textContent.trim() : ''));
  const numeric = vals.every(v => v === '–' || v === '' || num(v) != null);
  rows.map((r, k) => [r, vals[k]]).sort((a, b) => numeric ? st.d * ((num(a[1]) ?? -Infinity) - (num(b[1]) ?? -Infinity)) : st.d * a[1].localeCompare(b[1]))
    .forEach(([r]) => tb.appendChild(r));
  t.tHead.querySelectorAll('th').forEach((th, k) => k === st.i ? th.setAttribute('aria-sort', st.d < 0 ? 'descending' : 'ascending') : th.removeAttribute('aria-sort'));
}
document.querySelectorAll('main table').forEach(t => {
  if (t.id === 'rank' || !t.tHead) return;
  t.tHead.querySelectorAll('th:not(.grp)').forEach((th, i) => {
    th.classList.add('sort'); th.title = th.title || 'Click to sort';
    th.addEventListener('click', () => { const st = SORT.get(t); SORT.set(t, {i, d: st && st.i === i ? -st.d : (i === 0 ? 1 : -1)}); applySort(t); });
  });
});
render();
})();
</script>"""


INFLUENCE = ROOT / "_uefa" / "ref_influence.json"     # written by scripts/uefa_ref_influence.py


def influence_section():
    """Off the overview since 28 Nov 2026 (user: "it is confusing. We will continue the research and come back"); kept
    for when the research section returns. How much of a game's card total is down to the referee: the variance split and the out-of-sample test."""
    if not INFLUENCE.exists():
        return ""
    d = json.loads(INFLUENCE.read_text(encoding="utf-8"))
    a, m, o, t = d["all"], d["main"], d["oos"], d["refs10"]
    syst = lambda g: g["parts"]["context"] + g["parts"]["referee"] + g["parts"]["clubs"]
    share = lambda g, k: 100 * g["parts"][k] / syst(g)
    chance = 100 * a["floor"] / a["var"]
    rows = "".join(f'<tr><td>{lb}</td><td class="n">{share(a, k):.0f}%</td><td class="n">{share(m, k):.0f}%</td></tr>'
                   for k, lb in (("referee", "The referee"), ("clubs", "The two clubs"), ("context", "Competition and how evenly matched")))
    # plain wording (user, 28 Nov 2026: "Tested on unseen games what is this do not get it"): the later-games test only,
    # each ingredient shown as what it adds to the guess
    plain = ["The competition's average", "+ how evenly matched the teams are", "+ the two clubs", "+ the referee"]
    tm = [x[1] for x in o["time"]]
    oos = (f'<tr><td>{plain[0]}</td><td class="n">starting point</td></tr>' +
           "".join(f'<tr><td>{plain[i]}</td><td class="n">{100 * (tm[i] - tm[i - 1]):+.1f} points</td></tr>' for i in range(1, 4)) +
           f'<tr><td><b>All together</b></td><td class="n"><b>{100 * (tm[3] - tm[0]):.1f}%</b></td></tr>')
    return f"""<section class="section" id="influence"><div class="section-head"><h2>How much does the referee matter?</h2></div>
<p class="desc">One model for every game's card total at once, with the referee, the two clubs, the competition and how evenly matched the teams were all in it, so no one gets credit for another's games. All {a["n"]:,} games, qualifying included; main competitions alongside.</p>
<div class="metric-grid">
<div class="metric"><span class="eyebrow">Count noise</span><strong>{chance:.0f}%</strong><small>of the game-to-game variation: what card counts would vary by even with each game's expected cards known</small></div>
<div class="metric"><span class="eyebrow">Referee's share</span><strong>{share(a, "referee"):.0f}%</strong><small>of the predictable part ({share(m, "referee"):.0f}% in the main competitions)</small></div>
<div class="metric"><span class="eyebrow">One referee step</span><strong>±{a["ref_sd"]:.1f}</strong><small>cards a game for one standard deviation, on {a["mean"]:.1f} average</small></div>
<div class="metric"><span class="eyebrow">Typical spread</span><strong>{t["p10"]:+.1f} to {t["p90"]:+.1f}</strong><small>cards a game, 10th to 90th percentile of the {t["n"]} referees with 10+ games</small></div>
</div>
<div class="cols" style="margin-top:14px">
<div class="panel"><h3>Who moves the card total</h3><p class="desc">Shares of the predictable part of a game's card total.</p>
<div class="scroll"><table><thead><tr><th><span class="vh">Measure</span></th><th class="n">All games</th><th class="n">Main competitions</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="note">Count noise is an estimate: at these card rates a Poisson count (yellows, plus reds counted twice) has a variance of {a["floor"]:.2f} around its expected value, {chance:.0f}% of the observed variance of {a["var"]:.2f}. The model's unexplained residual, {a["parts"]["chance"]:.2f}, is about the same, so little systematic variation is left unexplained at this sample size. What can be predicted is the rest, and the referee is about a quarter to a third of it.</p></div>
<div class="panel"><h3>Can a game's cards be guessed in advance?</h3><p class="desc">We guessed each game's cards using only the games played before it, then checked the guesses against what really happened, adding one piece of information at a time.</p>
<div class="scroll"><table><thead><tr><th>Guess based on</th><th class="n">Better by</th></tr></thead><tbody>{oos}</tbody></table></div>
<p class="note">"Better by" is how much more of the game-to-game difference in cards the guess gets right. Even the best guess gets only a few percent right: most of the difference between a 2-card game and a 7-card game is chance. Knowing the referee helps about as much as knowing the two clubs: a real effect, but a small one. (Guesses learned from the {o["time_fit"]:,} games before July 2025 and checked on the {o["time_test"]:,} since.)</p></div>
</div></section>
"""


METHOD_CSS = """<style>
.method .section{margin-top:44px}.method table{width:100%}.method .tb{max-width:820px;margin:14px 0}
.method .tb td,.method .tb th{vertical-align:top;white-space:normal}.method .tb td:first-child{font-weight:600}
.toc{display:flex;flex-wrap:wrap;gap:8px;margin-top:18px}.toc a{text-decoration:none}
</style>"""


def method_page(rows, updated):
    """The Method, on a page of its own (owner, 9 Dec 2026): short sections and small tables, the fine print folded away.
    Weights, bands, labels and regions come from the code that uses them."""
    from uefa_parts import MIN_N, WEIGHTS

    def tb(head, body, num=()):
        cl = lambda i: ' class="n"' if i in num else ""
        return ('<div class="tb"><table><thead><tr>' + "".join(f"<th{cl(i)}>{h}</th>" for i, h in enumerate(head)) + "</tr></thead><tbody>"
                + "".join("<tr>" + "".join(f"<td{cl(i)}>{x}</td>" for i, x in enumerate(r)) + "</tr>" for r in body) + "</tbody></table></div>")
    w = lambda k: f"{100 * WEIGHTS[k] // sum(WEIGHTS.values())}%"
    mk_n = sum(1 for r in rows if r["mk"])
    lows = [x for x, _ in SAMPLE_LABELS]
    samples = [(lab, f"{lo} or more" if i == 0 else f"{lo} to {lows[i - 1] - 1}") for i, (lo, lab) in enumerate(SAMPLE_LABELS)][::-1]
    secs = [
        ("cards", "How cards are counted", "<p>Every card figure on the site is in card points.</p>"
         + tb(("Card", "Points"), [("Yellow", "1"), ("Red", "2"), ("Second yellow", "2, as a red. With the first yellow the player adds 3")], )
         + tb(("Counts", "Does not count"), [("Players on the pitch", "Managers, staff and players already taken off"),
                                             ("A substitute booked on the bench who later comes on", "A substitute who never comes on"),
                                             ("The 90 minutes, stoppage time and half-time", "Extra time, shoot-outs and cards after the final whistle")])
         + "<p>Markets settle cards differently, so check the rules of any market you compare with.</p>"),
        ("projections", "How projections are made", "<p>The expected card points of a game are a weighted average of four plain averages, multiplied by a factor for what is at stake. Nothing is pulled toward the average game.</p>"
         + tb(("Part", "Weight", "What it is"), [
             ("Team cards", w("team"), f"Cards each club gets and its opponents get. Needs {MIN_N['team']} games from both clubs"),
             ("Team countries' cards", w("country"), "The same, for all clubs from each club's country"),
             ("Referee cards", w("ref"), f"The referee's cards per game. Needs {MIN_N['ref']} games"),
             ("Referee with the same countries", w("ref_same"), f"The referee's games with clubs from either country. Needs {MIN_N['ref_same']} games"),
             ("What is at stake", "Multiplier", "League-phase race or settled place, first or single game, second leg open or decided")])
         + f'<p>A part with too few games is left out and the others share its weight. <a href="{URL}projections/#how">Full explanation and test results →</a></p>'),
        ("value", "Value and picks", "<p><b>Value</b> is the model's chance × the odds − 1. A 60% chance at odds of 2.00 is 0.60 × 2.00 − 1 = +20%.</p>"
         f'<p><a href="{URL}projections/#picks">The Live test</a> logs a pick the first time an over or under is worth {VALUE_BANDS[-1][0]}% or more, at the total-cards line whose two prices are closest to even. Only games with a named referee count, with one pick per game. A pick is never changed or removed: it keeps its line and odds until the game is played, then is graded on this site\'s card count. ROI is the profit divided by the total staked, with the same stake on every pick. Games that are awarded, abandoned or cancelled are left out.</p><p>A very large value can mean that the model is wrong. The book\'s counting rule is not confirmed yet either. These are estimates, not advice.</p>'),
        ("referees", "Referee figures", "<p><b>Referee Card Index</b> = 100 × the referee's cards per game ÷ the average of the competitions and seasons the referee worked in. 100 is average, 110 is 10% above. It does not allow for which teams played, so it describes the referee's games and does not prove a referee strict or lenient.</p>"
         "<p><b>90% range</b>: where the referee's true average probably lies. The fewer the games, the wider it is. Two referees a few tenths of a card apart are not meaningfully different.</p>"
         + tb(("Sample label", "Games"), samples)
         + "<p><b>Cards per 100 fouls</b> uses only games with fouls recorded for both teams. Cards also come for dissent and time-wasting, so it is not the chance that a foul is carded.</p>"),
        ("balance", "Favourites and match balance", f"<p>The closing odds, with the margin taken out, give each side's chance. The favourite's chance puts the game in a band. {mk_n:,} of the {len(rows):,} games have odds; the rest are left out of the bands.</p>"
         + tb(("Band", "Favourite's chance", "Favourite's odds"), list(zip(BANDS, BAND_CHANCE, BAND_ODDS)))
         + "<p>In a two-legged tie, the second leg is grouped by the first-leg score: hosts leading, level or trailing.</p>"),
        ("countries", "Regions and UEFA ranking", "<p>A club counts for the country whose league it plays in, so Monaco is French.</p>"
         + tb(("Region", "Countries"), [(esc(k), esc(", ".join(sorted(v)))) for k, v in REGIONS.items()])
         + "<p>The ranking groups follow the UEFA association ranking: " + ", ".join(esc(x) for x, _ in TIERS) + ".</p>"),
        ("games", "Games and updates", f"<p>All Champions League, Europa League and Conference League games since 2024–25. Qualifying is kept apart, with its own averages; only the projections use both together. Awarded games are left out. The Premier League, LaLiga, Serie A and Bundesliga are under <a href=\"{URL}leagues/\">Leagues</a> and are never mixed into the UEFA averages.</p>"
         "<p>Results and referee appointments are checked every three hours. UEFA usually names the referee two or three days before kick-off.</p>"
         f"<details><summary>Data coverage: how many games have each kind of data</summary>{coverage_html()}</details>"
         "<details><summary>Checks on the card counts</summary><p>Each card is checked against the line-ups, the substitutions and the time of the final whistle. Automatic tests of the counting rules run before every update, which stops if one fails. A second, independent source agreed with the count for 98.5% of team-sides; most differences are in qualifying.</p></details>"
         "<details><summary>How the 90% range and the Card Index were checked</summary><p>The range is a Student-t interval on the referee's game totals. Resampling real games showed it holds the true average about 90% of the time at every sample size. Splitting each referee's games in two, the halves agree moderately on cards per game (correlation 0.4 to 0.5) and hardly at all on red cards. A fuller index that also allows for the odds and the state of the tie ranks referees almost the same way (correlation 0.98), so only the simple one is shown.</p></details>"),
    ]
    toc = "".join(f'<a class="chip" href="#{k}">{t}</a>' for k, t, _ in secs)
    body = (f'{METHOD_CSS}<section class="intro"><p class="eyebrow">Updated {updated}</p><h2>Method</h2><p class="lede">How the cards are counted, the projections made and the referees compared.</p>'
            f'<nav class="toc" aria-label="On this page">{toc}</nav></section><div class="method">'
            + "".join(f'<section class="section" id="{k}"><div class="section-head"><h2>{t}</h2></div>{h}</section>' for k, t, h in secs) + "</div>")
    return write("method", page(path=URL + "method/", title="Method – Cards and Referees", h1="Method", tab="method", body=body,
                                desc="How cards are counted, how the card projections are made and how referees are compared in UEFA club competitions."))


def dashboard(rows, base, by_ref, names, slugs, seasons, upcoming, updated):
    ref_ids = sorted(by_ref, key=lambda r: names[r])
    idx = {rid: i for i, rid in enumerate(ref_ids)}
    data = {
        "url": URL, "seasons": seasons, "buckets": BUCKETS,
        "refs": [[names[r], slugs[r], country(r)] for r in ref_ids],
        # comp, season, referee, home cards, away cards, 1st half, 2nd half, yellows, reds, fouls, quarter-hours,
        # mismatch band, home side favourite (1/0), leg (0 none, 1, 2), second-leg home lead (1, 0, -1 or null), stage, competition entered (qualifying split), same-country game (1/0)
        "m": [[r["comp"], r["season"], idx[r["ref_id"]], r["hp"], r["ap"], r["p1"], r["p2"], r["yc"], r["rc"], r["fouls"], r["b"],
               r["band"], 1 if r["fav"] == "h" else 0, r["leg"], r["tie"], r["stage_code"], r["comp_from"],
               1 if r["sides"]["h"]["country"] and r["sides"]["h"]["country"] == r["sides"]["a"]["country"] else 0] for r in rows],
        "bands": BANDS, "bandChance": BAND_CHANCE, "bandOdds": BAND_ODDS, "stages": STAGES, "shrink": SHRINK,
    }
    season_btns = "".join(f'<button class="chip" data-season="{s}">{s.replace("-", "–")}</button>' for s in seasons) + \
        '<button class="chip on" data-season="all">All seasons</button>'
    comp_btns = ('<button class="chip on" data-comp="main">Main competitions</button>' + "".join(
        f'<button class="chip" data-comp="{c}">{COMPS[c]}</button>' for c in COMP_ORDER) +
        '<button class="chip" data-comp="all">Everything</button>')
    n_st, c_st = red_stability(rows)
    red_note = (f"Does a referee's red-card rate carry over? Across the {n_st} referees with 16 or more games, the rates in alternate "
                f"games correlate at {c_st:.2f} (0 = none, 1 = fully): " +
                ("treat any one referee's red-card share as mostly chance." if c_st < .3 else "there is some carry-over.")) if c_st is not None else ""
    total_pts = sum(r["pts"] for r in rows)
    body = f"""<section class="intro"><p class="eyebrow">Updated {updated} · {len(rows):,} games · {len(by_ref)} referees</p><h2>Cards and Referees</h2>
<p class="lede">Cards and referees in European club football: every game, referee and club in the Champions League, Europa League and Conference League since 2024–25, from the league phase on, with the qualifying rounds as a category of their own.</p></section>

<section class="section"><div class="controls"><div class="seg" role="group" aria-label="Season">{season_btns}</div><div class="seg" role="group" aria-label="Competition">{comp_btns}</div></div>
</section>

<section class="section" id="drivers"><div class="section-head"><h2>What drives the cards</h2></div>
<p class="desc">Two things that move card counts in these games, each tested on them first. How evenly matched the teams were comes from the betting market: the favourite's closing odds, with the market's margin taken out.</p>
<div class="panel"><h3>How evenly matched</h3><p class="desc">Close games produce the most cards, and the underdog collects more of them. Red cards are a little rarer once the favourite's chance passes 70%.</p>
<div class="scroll"><table id="drv-band"><thead><tr><th>Game</th><th class="n" title="The favourite's win chance, margin out">Chance</th><th class="n" title="The favourite's fair odds (1 / chance)">Odds</th><th class="n">Games</th><th class="n">Cards/g</th><th class="n">Favourite</th><th class="n">Underdog</th><th class="n">Underdog more</th><th class="n">Level</th><th class="n">Favourite more</th><th class="n" title="Share of games with at least one red card">Red card</th></tr></thead><tbody></tbody></table></div></div>
<div style="margin-top:14px">
<div class="panel"><h3>Two-legged ties</h3><p class="desc">Second legs by the first-leg score, from the second-leg hosts' side.</p>
<div class="scroll"><table id="drv-legs"><thead><tr><th>Game</th><th class="n">Games</th><th class="n">Cards/g</th><th class="n">Home</th><th class="n">Away</th></tr></thead><tbody></tbody></table></div></div>
</div></section>

<section class="section" id="patterns"><div class="section-head"><h2>More patterns</h2></div>
<div class="cols">
<div class="panel"><h3>By stage</h3><p class="desc">Cards per game at each stage, and against the average game in the same competition and season.</p>
<div class="seg" role="group" aria-label="Competition for By stage" style="margin-bottom:10px"><button class="chip on" data-stc="sel">As selected above</button><button class="chip" data-stc="UCL">Champions League</button><button class="chip" data-stc="UEL">Europa League</button><button class="chip" data-stc="UECL">Conference League</button><button class="chip" data-stc="QUAL">Qualifying</button></div>
<div class="scroll"><table id="pat-stage"><thead><tr><th>Stage</th><th class="n">Games</th><th class="n">Cards/g</th><th class="n">v average</th></tr></thead><tbody></tbody></table></div></div>
<div class="panel"><h3>Red cards</h3><p class="desc">Games with at least one red card (a second yellow included).</p>
<div class="scroll"><table id="pat-red"><thead><tr><th>Competition</th><th class="n">Games</th><th class="n">With a red</th><th class="n">Reds/g</th></tr></thead><tbody></tbody></table></div>
<p class="note">{red_note}</p></div>
</div>
<div class="cols" style="margin-top:14px">
<div class="panel"><h3>By the referee's country</h3><p class="desc">Cards per game of each association's referees together, countries with 15 or more games in this selection.</p>
<div class="scroll"><table id="pat-country"><thead><tr><th>Country</th><th class="n">Referees</th><th class="n">Games</th><th class="n">Cards/g</th></tr></thead><tbody></tbody></table></div></div>
<div class="panel"><h3>Do early cards mean more later?</h3><p class="desc">Second-half cards per game by the number of first-half cards.</p>
<div class="scroll"><table id="pat-halves"><thead><tr><th>First half</th><th class="n">Games</th><th class="n">Second half</th></tr></thead><tbody></tbody></table></div>
<p class="note" id="pat-halves-note"></p></div>
</div>
<div style="margin-top:14px">
<div class="panel"><h3>Same-country games</h3><p class="desc">Two clubs from one country meeting in Europe, the nearest thing to a derby here, against other games. v average compares with the average game in the same competition and season.</p>
<div class="scroll"><table id="pat-same"><thead><tr><th><span class="vh">Situation</span></th><th class="n">Games</th><th class="n">Cards/g</th><th class="n">v average</th><th class="n">Red card</th></tr></thead><tbody></tbody></table></div>
<p class="note" id="pat-same-note"></p></div>
</div></section>

<section class="section"><div class="section-head"><h2>Statistics and trends</h2></div><div class="cols">
<div class="panel"><h3>Cards per game</h3><p class="desc">Share of games that ended with each card count.</p><div class="cols-chart" id="dist" role="img" aria-label="Distribution of match card counts"></div><div class="cols-x">{"".join(f"<span>{x}</span>" for x in [str(i) for i in range(9)] + ["9+"])}</div></div>
<div class="panel"><h3>When the cards come</h3><p class="desc">Cards per game by quarter-hour; stoppage time sits in the last block of each half.</p><div class="bars" id="timing"></div></div>
</div>
<div class="panel" style="margin-top:14px"><h3>Season by season</h3><div class="scroll"><table id="trend"><thead><tr><th>Season</th><th class="n">Games</th><th class="n">Cards/g</th><th class="n">Home–away</th><th class="n">1st–2nd half</th><th class="n">Fouls/g</th></tr></thead><tbody></tbody></table></div></div></section>

<p class="foot">Updated {updated} · {len(rows):,} games, {total_pts:,} counted cards</p>"""
    script = f"<script>window.UEFA={json.dumps(data, separators=(',', ':'), ensure_ascii=False)}</script>" + DASH_JS + f'<script>if (location.hash === "#method") location.replace("{URL}method/")</script>'
    rank_body = f"""<section class="intro"><p class="eyebrow">Updated {updated} · {len(by_ref)} referees</p><h2>Referees Rankings</h2>
<p class="lede">Every referee's card and foul record in UEFA club competitions since 2024–25, for any season and competition.</p></section>

<section class="section"><div class="controls"><div class="seg" role="group" aria-label="Season">{season_btns}</div><div class="seg" role="group" aria-label="Competition">{comp_btns}</div></div></section>

<section class="section" id="rankings"><div class="section-head"><h2>All referees</h2><div class="controls" style="margin:0"><input id="q" type="search" placeholder="Search a referee or country" aria-label="Search referees"><label class="small muted">Min. games <input id="minn" type="number" min="1" value="3" style="width:76px"></label></div></div>
<p class="desc">Cards per game count a yellow as 1 and a red as 2. Click a heading to sort. One referee's average is noisy: two referees a few tenths of a card apart are not meaningfully different, and each referee's page gives a 90% range for their average.</p>
<div class="scroll"><table id="rank"><thead><tr><th class="sort" data-k="name">Referee</th><th class="n sort" data-k="n">Games</th><th class="n sort" data-k="avg">Cards/g</th><th class="n sort" data-k="yc">YC/g</th><th class="n sort" data-k="rc">RC/g</th><th class="n sort" data-k="hp" title="Home side's cards per game">Home</th><th class="n sort" data-k="ap" title="Away side's cards per game">Away</th><th class="n sort" data-k="p1" title="Cards per game in the first half">1st half</th><th class="n sort" data-k="p2" title="Cards per game in the second half">2nd half</th><th class="n sort" data-k="fouls">Fouls/g</th><th class="n sort" data-k="o45">Over 4.5</th></tr></thead><tbody></tbody></table></div>
<p class="note" id="rank-note"></p></section>
"""
    write("rankings", page(path=URL + "rankings/", title="Referees Rankings – Cards and Referees", h1="Referees Rankings", tab="rankings",
                           body=rank_body, script=script,
                           desc="Every referee in the Champions League, Europa League and Conference League since 2024-25, ranked by cards "
                                "per game, yellows, reds, fouls and over 4.5."))
    return write("", page(path=URL, title="Cards and Referees: Champions League, Europa League, Conference League",
                          h1="Cards and Referees",
                          desc="Cards and referees in the Champions League, Europa League and Conference League since 2024-25.",
                          body=body, tab="overview", script=script))


LIVE = re.compile(r"(<!-- live:uefa-referees:start -->).*?(<!-- live:uefa-referees:end -->)", re.S)
SITEMAP_URL = re.compile(r"<url><loc>" + re.escape(SITE) + "(?:" + re.escape(URL) + "|" + re.escape(OLD_URL) + r")[^<]*</loc>(?:<lastmod>[^<]*</lastmod>)?</url>")


def update_home(rows, n_refs, upcoming):
    """The project card's stats line (between its live markers) on /projects/ (the homepage until 13 Dec 2026) and this
    section's entries in the root sitemap. scripts/build_edge.py rebuilds the sitemap with every page of this folder too;
    this keeps it right in between."""
    home = ROOT / "projects" / "index.html"
    text = home.read_text(encoding="utf-8")
    last = max(r["date"] for r in rows)
    nxt = next((ko for ko, m, ref in upcoming), None)
    # the domestic leagues too (user, 29 Nov 2026: "Update the homepage card with league numbers")
    lg = [g for gs in league_data()["by_ref"].values() for g in gs]
    refs = {r["ref_id"] for r in rows} | {g["ref"] for g in lg}
    if lg:
        last = max(last, max(g["date"] for g in lg))
    spans = [f"Last: {fdate_short(last)}", f"{len(rows):,} UEFA games"] + ([f"{len(lg):,} league games"] if lg else []) + [f"{len(refs)} referees"]
    if nxt:
        spans.append(f"Next UEFA: {greek(nxt, time=False)}")      # the leagues play every week
    meta = '<div class="meta">' + "".join(f"<span>{esc(s)}</span>" for s in spans) + "</div>"
    new = LIVE.sub(lambda m: m.group(1) + meta + m.group(2), text)
    if new != text:
        home.write_text(new, encoding="utf-8", newline="")
    sm = ROOT / "sitemap.xml"
    if sm.exists():
        s = sm.read_text(encoding="utf-8")
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        pages = sorted("/" + f.parent.relative_to(ROOT).as_posix() + "/" for f in OUT.rglob("index.html")
                       if REFRESH not in f.read_text(encoding="utf-8")[:1500])
        urls = "".join(f"<url><loc>{SITE}{p}</loc><lastmod>{today}</lastmod></url>" for p in pages)
        s = SITEMAP_URL.sub("", s)
        anchor = f"<url><loc>{SITE}/football/greek-cup/</loc>"
        at = s.find(anchor)
        at = s.find("</url>", at) + len("</url>") if at >= 0 else s.rfind("</urlset>")
        sm.write_text(s[:at] + urls + s[at:], encoding="utf-8", newline="")


# pages taken off the section, and where their address now leads (user, 28 Nov 2026: "remove the Referees section")
GONE = {"referees": "rankings", "matches": "competitions"}      # matches: the list only (owner, 9 Dec 2026); each game keeps its page
NEW_SINCE_MOVE = {"method", "teams", "matches", "competitions", "leagues"}          # sections added after the move: no redirect pages at the old address
REFRESH = 'http-equiv="refresh"'


def stub(at, target, title):
    """A redirect page at `at` (a folder) to `target` (a URL), written only when it changes."""
    text = (f'<!doctype html><meta charset="utf-8"><title>{title}</title><link rel="canonical" href="{target}">'
            f'<meta name="robots" content="noindex"><meta http-equiv="refresh" content="0; url={target}">'
            f'<script>location.replace("{target}" + location.hash)</script><a href="{target}">{title}</a>\n')
    f = at / "index.html"
    f.parent.mkdir(parents=True, exist_ok=True)
    if not f.exists() or f.read_text(encoding="utf-8") != text:
        f.write_text(text, encoding="utf-8", newline="\n")


def redirects():
    """A redirect page at the old address of every page (the pattern of the site's other moved pages), and at the
    addresses of pages taken off the section."""
    n = 0
    for f in OUT.rglob("index.html"):
        text = f.read_text(encoding="utf-8")
        if REFRESH in text[:1500]:
            continue
        rel = f.parent.relative_to(OUT).as_posix()
        if rel.split("/")[0] in NEW_SINCE_MOVE:      # never had an old address
            continue
        title = re.search(r"<title>(.*?)</title>", text, re.S)
        stub(OLD / (rel if rel != "." else ""), URL + (rel + "/" if rel != "." else ""), title.group(1) if title else "Cards and Referees")
        n += 1
    for gone, now in GONE.items():
        for base in (OUT,) if gone in NEW_SINCE_MOVE else (OUT, OLD):
            stub(base / gone, URL + now + "/", "Cards and Referees")
            n += 1
    return n


def main():
    matches = load()
    if not matches:
        sys.exit(f"no data in {RAW}")
    if "--check" in sys.argv:
        rows = build_rows(matches)
        base = baselines(rows)
        print(len(matches), "matches,", len(rows), "settled,", len({r['ref_id'] for r in rows}), "referees")
        for k, v in sorted(base.items()):
            print(k, f"{v:.2f}")
        print("excluded cards:", sum(len(r["excluded"]) for r in rows), "· unchecked:", sum(r["unchecked"] for r in rows),
              "· games with extra-time cards:", sum(1 for r in rows if r["et"]))
        return
    rows, written = build(matches)
    print(f"{len(rows)} games, {len(written)} pages written to {OUT.relative_to(ROOT)}; {redirects()} redirects at {OLD.relative_to(ROOT)}")
    if "--no-home" not in sys.argv:
        now = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        upcoming = sorted(((kickoff(m), m) for m in matches
                           if m.get("status") in ("Fixture", "Playing") and kickoff(m) and kickoff(m) >= now), key=lambda x: x[0])
        update_home(rows, len({r["ref_id"] for r in rows}), [(k, m, main_ref(m)) for k, m in upcoming])
        print("homepage card and sitemap updated")


if __name__ == "__main__":
    main()
