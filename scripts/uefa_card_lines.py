"""Card lines for upcoming UEFA games: the Projections page and each referee's "Next appointment" panel (decision D11;
taken off the Appointments page on 9 Dec 2026, on request).

The model's chance of over 3.5, 4.5 and 5.5 card points (_uefa/card_model_upcoming.json, written by
uefa_forecast.py --public) beside the market's total-cards prices (_uefa/card_lines_upcoming.json). The market side is
shown unless the book's counting rule is known to differ from ours ("settlement": "differs"); while it is
"unverified" the page says so (owner, 9 Dec 2026: show the prices, flagged, rather than hide them).
Standard library only, like the builder.
"""
import json
from html import escape as esc
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL_FILE = ROOT / "_uefa" / "card_model_upcoming.json"
PRICES_FILE = ROOT / "_uefa" / "card_lines_upcoming.json"
LINES = ("3.5", "4.5", "5.5")
HIDDEN_NOTE = "Market card prices are left out: the book counts cards differently from this site."
UNCONFIRMED_NOTE = "The book's counting rule is not confirmed yet, so its prices may count cards slightly differently."


MAXN = 30
LIMIT = 0.20          # model and market expectations further apart than this share of the market's are flagged


def _pois(lam, n=MAXN):
    import math
    p = [math.exp(-lam)]
    for k in range(1, n + 1):
        p.append(p[-1] * lam / k)
    return p


def points_dist(mu, q):
    """P(card points = n): yellows and reds as independent Poisson counts, points = yellows + 2 reds, mean mu, q reds
    per yellow (the same distribution as uefa_validate.points_dist without the negative-binomial option)."""
    ly = mu / (1 + 2 * q)
    py, pr = _pois(ly), _pois(q * ly)
    out = [0.0] * (MAXN + 1)
    for y, a in enumerate(py):
        for r, c in enumerate(pr):
            if y + 2 * r <= MAXN:
                out[y + 2 * r] += a * c
    s = sum(out)
    return [x / s for x in out]


def implied_mean(lines, q):
    """The mean card points that best reproduce the market's margin-free over chances on its lines (least squares)."""
    pts = [(int(float(ln) + .5), market_chance(o, u)) for ln, (o, u) in (lines or {}).items()]
    if not pts:
        return None

    def err(mu):
        d = points_dist(mu, q)
        return sum((sum(d[k:]) - p) ** 2 for k, p in pts)

    lo, hi = 0.05, 15.0
    for _ in range(80):
        a, b = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        if err(a) < err(b):
            hi = b
        else:
            lo = a
    return (lo + hi) / 2


def differs(model, market, limit=LIMIT):
    return model is not None and market is not None and market > 0 and abs(model / market - 1) > limit


def market_chance(over, under):
    """The over's chance with the margin taken out."""
    io, iu = 1 / over, 1 / under
    return io / (io + iu)


def line_rows(p_over, prices, show_market):
    rows = []
    for ln in LINES:
        if ln not in p_over:
            continue
        p = p_over[ln]
        pr = (prices or {}).get(ln) if show_market else None
        rows.append({"line": ln, "p": p, "fair": round(1 / p, 2) if p > 0 else None,
                     "over": pr[0] if pr else None, "under": pr[1] if pr else None,
                     "mkt": market_chance(*pr) if pr else None})
    return rows


def _pct(x):
    return f"{round(100 * x)}%"


def widest_gap(rows):
    priced = [r for r in rows if r["mkt"] is not None]
    if not priced:
        return None
    r = max(priced, key=lambda r: abs(r["p"] - r["mkt"]))
    return f"The widest gap: over {r['line']}, {_pct(r['p'])} for the model against the market's {_pct(r['mkt'])}."


def _load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


_cache = {}


def lines_html(match_id, model=None, prices=None):
    """The card-lines table for one game ("" when the model has no row for it)."""
    if model is None:
        model = _cache.setdefault("model", _load(MODEL_FILE))
    if prices is None:
        prices = _cache.setdefault("prices", _load(PRICES_FILE))
    m = model.get(match_id)
    if not m:
        return ""
    pr = prices.get(match_id) or {}
    show = bool(pr.get("lines")) and pr.get("settlement") != "differs"
    rows = line_rows(m["p_over"], pr.get("lines"), show)
    if not rows:
        return ""
    f2 = lambda x: "–" if x is None else f"{x:.2f}"
    pc = lambda x: "–" if x is None else _pct(x)
    trs = "".join(f'<tr><td>Over / under {r["line"]}</td><td class="n">{pc(r["p"])}</td><td class="n">{f2(r["fair"])}</td>'
                  + (f'<td class="n">{f2(r["over"])}</td><td class="n">{f2(r["under"])}</td><td class="n">{pc(r["mkt"])}</td>' if show else "")
                  + "</tr>" for r in rows)
    head = ('<th>Total cards</th><th class="n">Model\'s over chance</th><th class="n">Fair odds</th>'
            + ('<th class="n">Over, odds</th><th class="n">Under, odds</th><th class="n">Market\'s over chance</th>' if show else ""))
    gap = widest_gap(rows) if show else None
    when = "" if m.get("ref") else " The model's figures are from before the referee is known."
    notes = ("Card points: yellow 1, red 2. Fair odds are 1 ÷ the model's chance."
             + (" The market's chance is its price with the margin taken out (each side's 1 ÷ odds, scaled to add up to 100%)."
                + ("" if pr.get("settlement") == "matches" else " " + UNCONFIRMED_NOTE)
                if show else (" " + HIDDEN_NOTE if pr.get("settlement") == "differs" else "")) + when)
    return (f'<div class="card-lines">{f"<p><b>{esc(gap, quote=False)}</b></p>" if gap else ""}'
            f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{trs}</tbody></table></div>'
            f'<p class="note">{esc(notes, quote=False)}</p></div>')


def projection_row(match_id, model=None, prices=None):
    """One game's row for the Projections tab (None when the model has no row for it)."""
    if model is None:
        model = _cache.setdefault("model", _load(MODEL_FILE))
    if prices is None:
        prices = _cache.setdefault("prices", _load(PRICES_FILE))
    m = model.get(match_id)
    if not m:
        return None
    pr = prices.get(match_id) or {}
    p = m["p_over"]
    lines = (pr.get("lines") or {}) if pr.get("settlement") != "differs" else {}
    q = lines.get("4.5")
    mkt = market_chance(*q) if q else None
    even = [(ln, ou) for ln, ou in lines.items() if ln in p]
    main = min(even, key=lambda x: abs(1 / x[1][0] - 1 / x[1][1])) if even else None
    mp = p[main[0]] if main else None
    return {"mu": m["mu"], "ref": bool(m.get("ref")), "p35": p.get("3.5"), "p45": p.get("4.5"), "p55": p.get("5.5"),
            "fair45": round(1 / p["4.5"], 2) if p.get("4.5") else None, "mkt45": mkt,
            "gap45": p["4.5"] - mkt if mkt is not None and p.get("4.5") is not None else None,
            "confirmed": pr.get("settlement") == "matches",
            "main_line": main[0] if main else None, "main_over": main[1][0] if main else None,
            "main_under": main[1][1] if main else None, "main_p": mp,
            "ev_over": mp * main[1][0] - 1 if main else None, "ev_under": (1 - mp) * main[1][1] - 1 if main else None,
            **expectations(m, pr)}


def expectations(m, pr):
    """Model and market expected card points: whole game and each team, and which differ by more than LIMIT."""
    q = m.get("q", 0.066)
    ok = pr.get("settlement") != "differs"
    mk = {k: implied_mean(pr.get(src), q) if ok else None for k, src in (("mkt_mu", "lines"), ("mkt_home", "home"), ("mkt_away", "away"))}
    out = {"home_mu": m.get("home_mu"), "away_mu": m.get("away_mu"), **mk}
    out.update(flag_total=differs(m["mu"], mk["mkt_mu"]), flag_home=differs(m.get("home_mu"), mk["mkt_home"]),
               flag_away=differs(m.get("away_mu"), mk["mkt_away"]))
    return out


PART_NAMES = {"team": "Team cards", "country": "Team countries' cards", "ref": "Referee cards", "ref_same": "Referee with the same countries"}
SITUATION_TEXT = {"league, both racing": "league phase, both clubs still racing for a place",
                  "league, a club settled": "league phase, at least one club's place is settled",
                  "second leg, open": "second leg, tie still open", "second leg, decided": "second leg, tie already decided",
                  "first leg or single game": "first leg or single game"}


CALC_CSS = """<style>
.calcs .parts{display:grid;gap:10px}
.calcs .part{display:grid;grid-template-columns:minmax(210px,1.3fr) minmax(0,2fr) 74px 74px;gap:6px 20px;align-items:center;background:var(--an-soft);border:1px solid var(--an-rule);border-radius:10px;padding:13px 18px}
.calcs .part b{display:block;font-size:17px}.calcs small{display:block;color:var(--an-muted);font-size:14.5px;line-height:1.35}
.calcs .bar{display:flex;align-items:center;gap:12px;font:500 17px var(--an-mono)}
.calcs .bar i{display:block;height:12px;border-radius:6px;background:var(--an-accent);min-width:3px}.calcs .bar span{flex:1;min-width:0}
.calcs .num{text-align:right;font:500 17px var(--an-mono)}.calcs .num small{font-family:var(--an-body)}
.calcs .off{background:none;border-style:dashed}.calcs .off b,.calcs .off .bar{color:var(--an-muted)}.calcs .off .bar i{background:var(--an-bar)}.calcs .off .why{grid-column:3/-1;text-align:right}
.calcs .eq{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr) auto minmax(0,1fr);gap:14px;align-items:center;margin:18px 0 0}
.calcs .eq>div{text-align:center;padding:14px 10px;border:1px solid var(--an-rule);border-radius:10px;align-self:stretch}
.calcs .eq strong{display:block;font:400 34px/1.1 var(--an-display);margin-bottom:4px}.calcs .eq>span{font:400 28px var(--an-display);color:var(--an-muted)}
.calcs .eq .res{border-color:var(--an-accent);background:var(--an-accent-soft)}
.calcs .share{display:flex;gap:4px;margin:12px 0 6px}.calcs .share i{display:block;height:16px;border-radius:5px;background:var(--an-accent)}.calcs .share i+i{background:var(--an-muted)}
.calcs .ends{display:flex;justify-content:space-between;gap:20px}.calcs .ends div+div{text-align:right}.calcs .ends strong{font:400 28px/1.1 var(--an-display);display:block}
.calcs h3{margin:32px 0 10px;font:400 25px var(--an-display)}.calcs p,.calcs li{max-width:78ch}
.calcs details{margin-top:28px;border-top:1px solid var(--an-rule);padding-top:14px}.calcs summary{cursor:pointer;font-weight:600}.calcs details h3{font-size:21px;margin-top:22px}
.calcs .scroll{max-width:820px}.calc td,.calc th{white-space:normal}
@media(max-width:760px){.calcs .part{grid-template-columns:minmax(0,1fr) auto auto;padding:12px 14px}.calcs .part>.bar{grid-column:1/-1;grid-row:2}.calcs .off .why{grid-column:2/-1}
.metric-grid.m5 .metric:last-child{grid-column:1/-1}
.calcs .eq{grid-template-columns:minmax(0,1fr);gap:4px;text-align:center}.calcs .eq>div{padding:10px}
.calc td,.calc th{padding-left:3px;padding-right:3px}.calc th{font-size:11px;letter-spacing:0}}
</style>"""


def projection_tiles(match_id, home, away, c, model, prices=None):
    """The projection at the top of the page: total and each team against the market, and the total line with its value."""
    r = projection_row(match_id, model, prices)
    f1 = lambda x: f"{x:.1f}"
    tile = lambda label, big, small: f'<div class="metric"><span class="eyebrow">{label}</span><strong>{big}</strong><small>{small}</small></div>'
    mk = lambda x: "no market price yet" if x is None else f"market {f1(x)}"
    out = tile("Projected cards", f1(c["mu"]), mk(r["mkt_mu"])) + tile(home, f1(c["home"]), mk(r["mkt_home"])) + tile(away, f1(c["away"]), mk(r["mkt_away"]))
    if r["main_line"]:
        ev = lambda x: f'{"+" if x > 0 else "−" if x < 0 else ""}{abs(round(100 * x))}%'
        side, odds, x = max((("Over", r["main_over"], r["ev_over"]), ("Under", r["main_under"], r["ev_under"])), key=lambda y: y[2])
        out += (tile("Best value", f'{side} {r["main_line"]}', f"odds {odds:.2f} · value {ev(x)}") if round(100 * x) > 0
                else tile("Total line", r["main_line"], "no value on either side"))
    return out


def calculation_html(match_id, home, away, ref, model=None, extra_tile="", prices=None):
    """An upcoming game's projection (owner, 9 and 10 Dec 2026): the figures first, then "How we get to 3.8 cards" as four
    bars, one equation and the split between the teams, with every sum folded away below. extra_tile joins the tiles at the
    top. "" when the model has no row for the game or no referee is named yet."""
    from uefa_parts import MIN_N
    if model is None:
        model = _cache.setdefault("model", _load(MODEL_FILE))
    m = model.get(match_id) or {}
    c = m.get("calc")
    if not c or not m.get("ref"):
        return ""
    f2, f1 = (lambda x: f"{x:.2f}"), (lambda x: f"{x:.1f}")
    home, away, ref = esc(home), esc(away), esc(ref)
    hc, ac = (esc(x or "–") for x in c["countries"])
    td = lambda *x: "<tr><td>" + x[0] + "</td>" + "".join(f'<td class="n">{y}</td>' for y in x[1:]) + "</tr>"
    line = lambda label, x: f'<tr><td colspan="4">{label}</td><td class="n">{x}</td></tr>'
    table = lambda head, rows: ('<div class="scroll"><table class="calc"><thead><tr><th>' + head[0] + "</th>" + "".join(f'<th class="n">{h}</th>' for h in head[1:])
                                + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")

    def count(k):
        """The games behind a part: both sides' for the clubs and the countries."""
        if k in ("team", "country"):
            a, b = (x[2] if x else 0 for x in c[k])
            return f"{a:,}" if k == "country" and hc == ac else f"{a:,} and {b:,}"
        return f'{c["parts"][k]["n"]:,}' if k in c["parts"] else "0"

    # 1. the total
    rows = []
    for k, name in PART_NAMES.items():
        p = c["parts"].get(k)
        if not p:
            rows.append(td(name, "–", count(k), "left out", "–"))
            continue
        out = f'left out, needs {MIN_N[k]}{" per team" if k == "team" else ""}'
        rows.append(td(name, f2(p["v"]), count(k), f'{100 * p["w"]:.0f}%' if p["w"] else out, f2(p["w"] * p["v"]) if p["w"] else "–"))
    used = [p for p in c["parts"].values() if p["w"]]
    rows.append(line("<b>Weighted average</b>" if used else "<b>Average of all games</b> (no part has enough games)", f'<b>{f2(c["base"])}</b>'))
    rows.append(line(f'What is at stake: {SITUATION_TEXT.get(c["situation"], "first leg still to be played")}', f'× {c["stakes"]:.3f}'))
    rows.append(line("<b>Projected total</b>", f'<b>{f2(c["mu"])}</b>'))
    total = table(("Part", "Average", "Games", "Weight", "Adds"), rows)
    if used and len(used) < len(PART_NAMES):
        total += "<p>A part without enough games is left out, and the others share its weight.</p>"

    # 2. where the team and country averages come from
    rows, sums = [], []
    for key, names in (("team", (home, away)), ("country", (f"All clubs from {hc}", f"All clubs from {ac}"))):
        a, b = c[key]
        for n, x in zip(names, (a, b)):
            rows.append(td(n, *((f2(x[0]), f2(x[1]), f"{x[2]:,}") if x else ("–", "–", "0"))))
        if a and b:
            sums.append(f'<li><b>{PART_NAMES[key]}</b>: {home} ({f2(a[0])} + {f2(b[1])}) ÷ 2 = {f2((a[0] + b[1]) / 2)}; '
                        f'{away} ({f2(b[0])} + {f2(a[1])}) ÷ 2 = {f2((b[0] + a[1]) / 2)}; together {f2(c["parts"][key]["v"])}.</li>')
    source = table(("Club or country", "Cards they get", "Cards opponents get", "Games"), rows)
    refs = [f"{f2(c['parts'][k]['v'])} cards a game in {c['parts'][k]['n']} game{'' if c['parts'][k]['n'] == 1 else 's'}{t}"
            for k, t in (("ref", ""), ("ref_same", f" with clubs from {hc}" + (f" or {ac}" if ac != hc else ""))) if k in c["parts"]]
    if refs:
        sums.append(f'<li><b>Referee {ref}</b>: {", and ".join(refs)}.</li>')

    # 3. the split between the teams
    split = ""
    if c["sides"]:
        s, v = c["sides"], c["venue"]
        adj = [s[0] * v[0], s[1] * v[1]]
        rows = [td(n, f2(s[i]), f"× {v[i]:.3f}", f"{100 * adj[i] / sum(adj):.0f}%", f"<b>{f2(x)}</b>") for i, (n, x) in enumerate(((home, c["home"]), (away, c["away"])))]
        split = ("<h3>Each team's cards</h3><p>The team and country averages above, in the same weights, give each side a figure. It is adjusted for playing at home or away, "
                 f'and each side then gets its share of the {f2(c["mu"])}.</p>'
                 + table(("Team", "From the averages", "Home or away", "Share", "Projected"), rows))
    # what the reader sees first: bars, one equation, the split
    top = max([p["v"] for p in c["parts"].values()] + [1])
    same = f"{hc} or {ac}" if ac != hc else hc
    about = {"team": f"{home} and {away}, with their opponents", "country": f"All clubs from {hc} and {ac}" if ac != hc else f"All clubs from {hc}",
             "ref": f"{ref}, all games", "ref_same": f"{ref}, games with clubs from {same}"}
    bars = ""
    for k, name in PART_NAMES.items():
        p = c["parts"].get(k)
        games = f"{count(k)} game{'' if count(k) == '1' else 's'}"
        bar = f'<div class="bar"><span><i style="width:{100 * p["v"] / top:.0f}%"></i></span>{f2(p["v"])}</div>' if p else '<div class="bar"><span></span>–</div>'
        if p and p["w"]:
            end = f'<div class="num">{100 * p["w"]:.0f}%<small>weight</small></div><div class="num">{f2(p["w"] * p["v"])}<small>adds</small></div>'
        else:
            end = f'<small class="why">Left out: needs {MIN_N[k]} games{" per team" if k == "team" else ""}<br>has {games}</small>'
        bars += f'<div class="part{"" if p and p["w"] else " off"}"><div><b>{name}</b><small>{about[k]}{f" · {games}" if p and p["w"] else ""}</small></div>{bar}{end}</div>'
    eq = (f'<div class="eq"><div><strong>{f2(c["base"])}</strong><small>{"weighted average" if used else "average of all games"}</small></div><span>×</span>'
          f'<div><strong>{c["stakes"]:.3f}</strong><small>what is at stake: {SITUATION_TEXT.get(c["situation"], "first leg still to be played")}</small></div><span>=</span>'
          f'<div class="res"><strong>{f2(c["mu"])}</strong><small>projected cards</small></div></div>')
    hs = 100 * c["home"] / c["mu"]
    share = (f'<h3>How they split between the teams</h3><div class="share" aria-hidden="true"><i style="width:{hs:.0f}%"></i><i style="width:{100 - hs:.0f}%"></i></div>'
             f'<div class="ends"><div><strong>{f2(c["home"])}</strong><small>{home} · {hs:.0f}%</small></div><div><strong>{f2(c["away"])}</strong><small>{away} · {100 - hs:.0f}%</small></div></div>')
    return (f'{CALC_CSS}<section class="section"><div class="metric-grid{" m5" if extra_tile else ""}">{projection_tiles(match_id, home, away, c, model, prices)}{extra_tile}</div></section>'
            f'<section class="section calcs" id="calculation"><div class="section-head"><h2>How we get to {f1(c["mu"])} cards</h2></div>'
            '<p class="desc">Average cards per game from each part. Yellow counts 1, red 2.</p>'
            f'<div class="parts">{bars}</div>{eq}{share}'
            f'<details><summary>See every sum</summary><h3>The total</h3>{total}<h3>Where the averages come from</h3>{source}<ul>{"".join(sums)}</ul>{split}'
            '<p class="note">UEFA games since 2024–25, qualifying included. Figures are rounded, so the last digit may differ. '
            '<a href="/football/cards-and-referees/projections/#how">How the projection is made</a></p></details></section>')
