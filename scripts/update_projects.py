"""Refresh the pills on the Projects page's "Data & models" cards (/projects/; on the homepage until 13 Dec 2026) from the live project sites.

Each card gets up to three short pills (when the data was last updated, what's next, a running
record), read from the data the project pages themselves use. Everything between
<!-- live:SLUG:start --> and <!-- live:SLUG:end --> in projects/index.html is rewritten. A site that can't
be read keeps its current pills. Runs every two hours (.github/workflows/update-projects.yml).

Usage:  python scripts/update_projects.py [--dry-run]
"""
import html
import json
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "projects" / "index.html"
SITE = "https://antonisnikolitsopoulos.com"

try:
    from zoneinfo import ZoneInfo
    ATHENS = ZoneInfo("Europe/Athens")
except Exception:                                        # no tz database (e.g. bare Windows Python)
    ATHENS = timezone(timedelta(hours=2))
NOW = datetime.now(ATHENS)


def get(path):
    # past the CDN's 10-minute cache, as the pages read their data (no-cache): a stale copy made the Open picks card
    # disagree with the Open picks page (user, 13 Dec 2026)
    sep = "&" if "?" in path else "?"
    req = urllib.request.Request(f"{SITE}{path}{sep}v={int(datetime.now().timestamp())}",
                                 headers={"User-Agent": "antonisnikolitsopoulos.com project pills", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def js_object(path, start):
    """The JSON object that follows `start` (e.g. 'window.PROJ =') in a page or script."""
    s = get(path)
    m = re.search(start, s)
    return json.JSONDecoder().raw_decode(s[m.end():].lstrip())[0]


def page_data(section, page):
    """A section's `const D = {...}`: in its data.js (since 19 Nov 2026), or in the page itself before that."""
    try:
        return js_object(f"/{section}/data.js", r"const D\s*=")
    except Exception:
        return js_object(page, r"const D\s*=")


def when(dt, time=False):
    dt = dt.astimezone(ATHENS) if dt.tzinfo else dt
    day = f"{dt:%a} {dt.day} {dt:%b}"
    return f"{day}, {dt:%H:%M}" if time and (dt.hour or dt.minute) else day


def nxt(home, away, dt):
    """The 'Next' pill every card shares: 'Next: A – B, Sat 7 Nov'."""
    return f"Next: {home} – {away}, {when(dt)}"


def parse(s):
    """'2026-10-27 18:00', '2026-10-27T18:00', '...Z' -> datetime (naive = Athens time)."""
    s = s.strip().replace("T", " ")
    if s.endswith("Z"):
        return datetime.fromisoformat(s[:-1]).replace(tzinfo=timezone.utc).astimezone(ATHENS)
    return datetime.fromisoformat(s[:16]).replace(tzinfo=ATHENS)


def updated(s):
    dt = parse(s)
    return f"Updated {dt.day} {dt:%b}"


def upcoming(items, key):
    return sorted((it for it in items if parse(key(it)) >= NOW - timedelta(hours=2)), key=lambda it: parse(key(it)))


def record(won, lost, profit, n_open, word="pick", show_units=False):
    """The three pills every card with picks shares, in this order: past record, its ROI (flat stakes), open picks.
    show_units is kept for the callers but adds nothing: no profit in units on the cards (user, 7 Dec 2026).
    profit None = the page gives no ROI, so the card shows none."""
    n = won + lost
    pills = [f"Record {won}–{lost} · n={n}"] if n else [f"No settled {word}s yet"]
    if n and profit is not None:
        pills.append(f"ROI {profit / n * 100:+.1f}%")
    return pills + [f"{n_open} open {word}{'s' if n_open != 1 else ''}" if n_open else f"No open {word}s"]


def short(team):
    return team.replace("PAOK Thessaloniki FC", "PAOK").strip()


# ---- one function per card: returns a list of pill texts ------------------------------------------
# Cards with picks read the same way: past record, ROI in its own pill, then open picks (record()). The other cards:
# what comes next and one number. No "Updated" pill (user, 3 Nov 2026).

def paok_hub():
    s = get("/paok-hub/fixtures.html")
    games = []
    for card in re.findall(r'<div class="match-card">(.*?)</div>\s*</div>\s*</div>', s, re.S):
        teams = re.search(r'class="teams">(.*?)</div>', card, re.S)
        comp = re.search(r'class="comp-badge">(.*?)</span>', card, re.S)
        day = re.search(r'class="match-meta">\s*<span>(.*?)</span>', card, re.S)
        if not (teams and day):
            continue
        d = re.match(r"\w+ (\d+ \w+ \d{4})(?:, (\d\d:\d\d))?", html.unescape(day.group(1)).strip())
        if not d:
            continue
        dt = datetime.strptime(d.group(1) + " " + (d.group(2) or "00:00"), "%d %B %Y %H:%M").replace(tzinfo=ATHENS)
        if dt < NOW - timedelta(hours=2):
            continue
        home, away = [short(x) for x in html.unescape(teams.group(1)).split(" vs ")]
        games.append((dt, home, away, html.unescape(comp.group(1)).strip() if comp else ""))
    stamp = re.search(r'meta-pill">(After matchday \d+)', get("/paok-hub/league-standings.html"))
    pills = [stamp.group(1)] if stamp else []
    if games:
        dt, home, away, comp = min(games)
        pills.append(nxt(home, away, dt))
        if comp:
            pills.append(comp.replace("SL · ", "Super League ").replace("MD", "MD "))
    return pills


def paok_basketball():
    games, records, stamps = [], {}, []
    for name, f in (("Basket League", "gbl"), ("EuroCup", "eurocup")):
        d = json.loads(get(f"/paok-basketball/data/{f}.json"))
        if d.get("updated"):
            stamps.append(d["updated"])
        for g in d.get("games", []):
            if not g.get("played"):
                games.append((parse(g["date"]), g["home"], g["opp"], name))
        me = next((t for t in d.get("standings", []) if t.get("paok")), None)
        if me:
            records[name] = f"{name} {me['w']}–{me['l']}"
    pills = []
    coming = [g for g in games if g[0] >= NOW - timedelta(hours=2)]
    if coming:
        dt, home, opp, comp = min(coming)
        pills.append(nxt("PAOK", opp, dt) if home else nxt(opp, "PAOK", dt))
        if comp in records:                                 # the record in the competition of the next game
            pills.append(records[comp])
    else:
        pills += list(records.values())
    return pills


def superleague():
    d = js_object("/superleague/data.js", r"window\.SL\s*=")
    fx = upcoming(d.get("fixtures", []), lambda f: f["kickoff"])
    v = d.get("value") or {}
    # the page's rule: only picks at EV 10% or more (user, 23 Nov 2026); the pipeline logs from 5%
    st = [b for b in (v.get("record") or {}).get("settled", []) if b.get("ev", 0) >= 0.10 - 1e-9]
    won = sum(b.get("result") == "won" for b in st)
    pills = record(won, len(st) - won, sum(b.get("profit", 0) for b in st),
                   sum(b.get("ev", 0) >= 0.10 - 1e-9 for b in v.get("bets") or []), show_units=True)
    if fx:
        pills.append(nxt(fx[0]["home"], fx[0]["away"], parse(fx[0]["kickoff"])))
    return pills


def greek_cup():
    d = js_object("/football/greek-cup/data.js", r"window\.CUP\s*=")
    g = max(d["games"], key=lambda g: g["date"])
    return [f"Last: {g['home']} {g['goals'][0]}–{g['goals'][1]} {g['away']}",
            f"{len(d['games'])} games"]


def basketball_cup(folder):
    d = js_object(f"/{folder}/projections.js", r"window\.PROJ\s*=")
    games = upcoming(d.get("list", []), lambda g: g["when"])
    pills = []
    if games:
        rnd = games[0]["round"]
        n = sum(1 for g in games if g["round"] == rnd)
        pills += [f"Next: {rnd}, from {when(parse(games[0]['when']))}", f"{n} game{'' if n == 1 else 's'} projected"]
    return pills


def handball():
    d = page_data("handball", "/handball/live-test/overs/")
    sig = d["sig"]["signals"]
    done = [x for x in sig if x.get("status") in ("won", "lost")]
    pl = sum(x.get("profit") or 0 for x in done)
    pills = record(sum(x["status"] == "won" for x in done), sum(x["status"] == "lost" for x in done),
                   pl, sum(x.get("status") == "open" for x in sig))
    return pills   # no profit in units next to the ROI (user, 7 Dec 2026; added 21 Nov 2026)


def basketball():
    """The Greek League page's own picks (user, 10 Dec 2026): model's side 70%+ to cover at the opening AND the closing
    line, same side. Won or lost at the opening line, as its "Covered at opening" tile; the page gives no ROI."""
    h = js_object("/basketball/handicap/live.js", r"(?:const|window\.)\s*LIVE\s*=")
    done = []
    for g in h.get("played", []):
        side = g.get("so")
        if (g["lg"] == "greece-basket-league" and side and side == g.get("sc") and g.get("co") is not None
                and all(g.get(k) is not None and (g[k] if side == "home" else 1 - g[k]) >= 0.7 for k in ("p", "po_"))):
            done.append(g["co"])
    return record(sum(map(bool, done)), sum(not c for c in done), None, len(greek_league_picks(h)))


def basketball_totals(folder):
    d = js_object(f"/basketball/{folder}/live.js", r"window\.LIVE\s*=")
    picks = d.get("picks", [])
    season = js_object(f"/basketball/{folder}/data.js", r"(?:const|window\.)\s*DATA\s*=").get("cur", {}).get("bets", [])    # the page's 2026-27 record
    done = season + [p for p in picks if p.get("done") and p.get("ret") is not None]
    pills = record(sum(p["ret"] > 0 for p in done), sum(p["ret"] < 0 for p in done),
                   sum(p["ret"] for p in done), sum(not p.get("done") for p in picks), show_units=True)
    h1 = d.get("h1") or {}                                      # the 1H test (14 Nov 2026), totals page only
    if folder == "women":                                       # Women Basketball: match winners are the page's picks (owner, 21 Dec 2026); 1H runs as a test, no pills
        ml = (h1.get("ml") or {}).get("picks") or []
        mld = [p for p in ml if p.get("done") and p.get("ret") is not None]
        return record(sum(p["ret"] > 0 for p in mld), sum(p["ret"] < 0 for p in mld), sum(p["ret"] for p in mld), sum(not p.get("done") for p in ml)) \
            + ([LOGGED_LATE_BB] if any(p.get("late") for p in mld) else [])        # this season's games from before the live test (owner, 21 Dec 2026)
    if h1.get("rows") is not None:
        n1 = sum(not p.get("done") for p in h1.get("picks") or [])
        pills.append(f"{n1} open 1H pick{'s' if n1 != 1 else ''}" if n1 else "No open 1H picks")
        pills.append(f"{len(h1['rows'])} first halves projected")
    return pills

# a record that holds picks logged after kick-off says so on its card (owner, 15 Dec 2026; audit A006, A010)
LOGGED_LATE = "Logged after kick-off"
LOGGED_LATE_BB = "Some logged after tip-off"


def women_football():
    """Women Football live test (9 Dec 2026): every logged pick, as the page's Overview counts them."""
    picks = js_object("/football/women/live.js", r"window\.WFL\s*=").get("picks", [])
    done = [p for p in picks if p.get("w") is not None]
    return record(sum(bool(p["w"]) for p in done), sum(not p["w"] for p in done),
                  sum(p["po"] - 1 if p["w"] else -1 for p in done), sum(p.get("st") == "sched" for p in picks)) \
        + ([LOGGED_LATE] if any(p.get("after") for p in done) else [])


def conference_league():
    """Conference League (European Cups on 11 Dec 2026 only): the picks of every competition on the page, record at the
    opening price and open picks, the pills every model card shares."""
    d = js_object("/football/conference-league/data.js", r"window\.EC\s*=")
    picks = [p for c in d["cups"].values() for p in c.get("picks", [])]
    done = [p for p in picks if p.get("r")]
    return record(sum(p["r"] == "W" for p in done), sum(p["r"] == "L" for p in done),
                  sum(p["po"] for p in done), sum(not p.get("r") for p in picks)) \
        + ([LOGGED_LATE] if any(p.get("before") is False for p in done) else [])


def outrights():
    """Outrights picks (rule set 12 Dec 2026: win chance over 60%, edge 10%+): record and ROI at the picked price,
    open picks, the pills every model card shares; then the backtest's favourite, won v said. Before the first picks run: the leagues shown."""
    d = js_object("/football/outrights/data.js", r"window\.OUT\s*=")
    if "picks" not in d:
        ready = sum(l.get("status") == "ready" for l in d["leagues"])
        return [f"{ready} league{'s' if ready != 1 else ''}", "No picks yet"]
    rows = d["picks"]["rows"]
    done = [p for p in rows if p.get("result")]
    pills = record(sum(p["result"] == "W" for p in done), sum(p["result"] == "L" for p in done),
                   sum(p["price"] - 1 if p["result"] == "W" else -1 for p in done), sum(not p.get("result") for p in rows))
    fav = (d.get("backtest") or {}).get("fav")              # the Backtest tab's headline (owner, 12 Dec 2026)
    if fav and fav.get("n"):
        pills.append(f"Backtest: favourite won {fav['won'] * 100:.0f}% · model said {fav['said'] * 100:.0f}%")
    return pills


def greek_league_picks(h):
    """The Greek League page's Next games: the model's side 70%+ to cover at the opening and the current line, same side."""
    done, now, out = {g["id"] for g in h.get("played", [])}, datetime.now(timezone.utc).timestamp(), []
    for g in h.get("fixtures", []):
        if (g["lg"] != "greece-basket-league" or g["id"] in done or (g.get("ts") and g["ts"] < now - 5400) or not g.get("ok")
                or any(g.get(k) is None for k in ("mu", "line", "open", "p", "po_")) or g["mu"] in (g["line"], g["open"])):
            continue
        home = g["mu"] > g["line"]
        if home == (g["mu"] > g["open"]) and all((g[k] if home else 1 - g[k]) >= 0.7 for k in ("p", "po_")):
            out.append(g)
    return out


def water_polo():
    """Greek Water Polo (22 Dec 2026): projections only, so how many winners were right this season and the next game."""
    d = js_object("/waterpolo/data.js", r"window\.WP\s*=")
    fx = upcoming([g for g in d["fixtures"] if not g["dt"].endswith("00:00")], lambda g: g["dt"])
    done = [g for g in d["played"] if g["s"][0] != g["s"][1] and g["c"][0] != g["c"][2]]   # no favourite, no call
    right = sum((g["c"][0] >= g["c"][2]) == (g["s"][0] > g["s"][1]) for g in done)
    return ([f"Winners right {right} of {len(done)}"] if done else []) + \
        ([nxt(fx[0]["h"], fx[0]["a"], parse(fx[0]["dt"]))] if fx else [])


def open_picks_counts():
    """every sport's open picks, counted as each page counts them (the same rules as /open-picks/, which reads the same
    files in the browser). Handball: main leagues only."""
    n = {}
    sl = js_object("/superleague/data.js", r"window\.SL\s*=").get("value") or {}
    n["Super League"] = sum(b.get("ev", 0) >= 0.10 - 1e-9 for b in (sl.get("bets") or [])
                            + ((sl.get("record") or {}).get("started") or []))   # started, waiting for the result
    n["Greek Basketball League"] = len(greek_league_picks(js_object("/basketball/handicap/live.js", r"(?:const|window\.)\s*LIVE\s*=")))
    live = js_object("/basketball/overs/live.js", r"window\.LIVE\s*=")
    open_ = [p for p in live.get("picks", []) if not p.get("done")]
    if open_:                                                   # the page keeps the leagues on its list
        keys = {l["key"] for l in js_object("/basketball/overs/data.js", r"(?:const|window\.)\s*DATA\s*=").get("leagues", [])}
        open_ = [p for p in open_ if p.get("lg") in keys]
    n["Men Basketball"] = len(open_)
    women = js_object("/basketball/women/live.js", r"window\.LIVE\s*=")
    n["Women Basketball"] = sum(not p.get("done") for p in ((women.get("h1") or {}).get("ml") or {}).get("picks") or [])   # match winners, as the page (owner, 21 Dec 2026)
    wf = js_object("/football/women/live.js", r"window\.WFL\s*=")
    n["Women Football"] = sum(p.get("st") == "sched" for p in wf.get("picks") or [])
    ec = js_object("/football/conference-league/data.js", r"window\.EC\s*=")   # the page's Open picks: rule picks not settled (audit A004)
    n["Conference League"] = sum(not p.get("r") for c in (ec.get("cups") or {}).values() for p in c.get("picks") or [])
    v = js_object("/volleyball/data.js", r"(?:const|window\.)\s*DATA\s*=")
    t = v.get("test") or {}                                     # women's leagues the page adds to its own lists when it loads
    n["Volleyball"] = sum("won" not in p for p in (v.get("picks") or []) + ((v.get("hcap") or {}).get("picks") or [])
                          + (t.get("hpicks") or []) + ((v.get("hcapx") or {}).get("picks") or []) + (v.get("mlshadow") or [])
                          + ((v.get("sets") or {}).get("picks") or []))         + sum(bool(g.get("pick")) and g.get("line") is not None and "profit" not in g for g in t.get("games") or [])
    n["Handball"] = sum(x.get("status") == "open" for x in page_data("handball", "/handball/live-test/overs/")["sig"]["signals"])
    out = js_object("/football/outrights/data.js", r"window\.OUT\s*=")       # league-winner picks (12 Dec 2026)
    n["Outrights"] = sum(not p.get("result") for p in (out.get("picks") or {}).get("rows") or [])
    return n


def open_picks():
    """The Open picks card (user, 8 Dec 2026): every open pick of the sports models, the four sports with most first."""
    n = open_picks_counts()
    total = sum(n.values())
    top = [(k, c) for k, c in sorted(n.items(), key=lambda kv: -kv[1]) if c][:4]
    top = [kc for kc in top if kc[0] != "Outrights"] + [kc for kc in top if kc[0] == "Outrights"]   # Outrights last (user, 13 Dec 2026)
    return [f"{total} open pick{'s' if total != 1 else ''}" if total else "No open picks"] + [f"{k} {c}" for k, c in top]


CARDS = {                    # slug -> (card href on the homepage, reader)
    "open-picks": ("/open-picks/", open_picks),
    "superleague": ("/superleague/", superleague),
    "greek-cup": ("/football/greek-cup/", greek_cup),
    # EuroCup and FIBA Europe Cup: cards taken off the homepage on 22 Nov 2026 (sections hidden, still online).
    # To bring them back, restore the cards in index.html and these two lines:
    # "eurocup": ("/eurocup/", lambda: basketball_cup("eurocup")),
    # "fibaeuropecup": ("/fibaeuropecup/", lambda: basketball_cup("fibaeuropecup")),
    "handball": ("/handball/live-test/overs/", handball),
    "basketball": ("/basketball/", basketball),
    "basketball-overs": ("/basketball/overs/", lambda: basketball_totals("overs")),
    "basketball-women": ("/basketball/women/", lambda: basketball_totals("women")),
    "women-football": ("/football/women/", women_football),
    "conference-league": ("/football/conference-league/", conference_league),
    "outrights": ("/football/outrights/", outrights),
    "waterpolo": ("/waterpolo/", water_polo),
    "paok-hub": ("/paok-hub/", paok_hub),
    "paok-basketball": ("/paok-basketball/", paok_basketball),
}


def render(slug, pills):
    def span(p):                                        # the ROI pill stands out, in the accent (red when negative)
        cls = ' class="roi neg"' if p.startswith("ROI -") else ' class="roi"' if p.startswith("ROI ") else ""
        return f"<span{cls}>{html.escape(p)}</span>"
    spans = "".join(span(p) for p in pills[:5])
    return (f"<!-- live:{slug}:start --><div class=\"meta\">{spans}</div><!-- live:{slug}:end -->\n")


CARD_TAG = re.compile(r'<[a-z]+\b[^>]*\bclass="(?:[^"]*\s)?card(?:\s[^"]*)?"[^>]*>')
CHIP = re.compile(r'(<button[^>]*\bclass="proj-chip[^"]*"[^>]*\bdata-g="([^"]*)"[^>]*>[^<]*<b>)\d+(</b>)')


def chip_counts(page):
    """the filter buttons' counts written from the project cards (audit A001, 15 Dec 2026): the page's script counts
    them again when it loads, but a reader without scripts saw the numbers of an older page"""
    groups = [m.group(1) for t in CARD_TAG.findall(page) for m in [re.search(r'\bdata-g="([^"]+)"', t)] if m]
    return CHIP.sub(lambda m: f"{m.group(1)}{len(groups) if not m.group(2) else groups.count(m.group(2))}{m.group(3)}", page)


def main():
    dry = "--dry-run" in sys.argv
    s = INDEX.read_text(encoding="utf-8")
    out = chip_counts(s)
    for slug, (href, reader) in CARDS.items():
        try:
            pills = reader()
        except Exception as e:                           # one broken site never blocks the others
            print(f"{slug}: skipped ({type(e).__name__}: {e})")
            continue
        if not pills:
            print(f"{slug}: nothing to show, left as is")
            continue
        print(f"{slug}: " + " | ".join(pills[:4]))
        block = render(slug, pills)
        marked = re.compile(rf"<!-- live:{re.escape(slug)}:start -->.*?<!-- live:{re.escape(slug)}:end -->\n", re.S)
        if marked.search(out):
            out = marked.sub(lambda m: block, out, count=1)
        else:                                            # first run: add the pills above the card's "Open →"
            card = re.compile(rf'(<a class="card" href="{re.escape(href)}"[^>]*>.*?)(\s*<span class="go">)', re.S)
            out, n = card.subn(lambda m: m.group(1) + "\n          " + block.rstrip("\n") + m.group(2), out, count=1)
            if not n:
                print(f"{slug}: card not found on the Projects page")
    if out == s:
        print("no change")
    elif dry:
        print("dry run: projects/index.html not written")
    else:
        INDEX.write_text(out, encoding="utf-8")
        print("projects/index.html updated")


if __name__ == "__main__":
    main()
