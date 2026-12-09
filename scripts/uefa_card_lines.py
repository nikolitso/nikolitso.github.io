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


def calculation_html(match_id, home, away, ref, model=None):
    """"How we get to 3.8 cards" on an upcoming game's page (owner, 9 Dec 2026): every step of the projection, for the
    total and for each team. "" when the model has no row for the game or no referee is named yet."""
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

    # 1. the total
    rows = []
    for k, name in PART_NAMES.items():
        p = c["parts"].get(k)
        if not p:
            rows.append(td(name, "–", "0", "left out", "–"))
            continue
        out = f'left out, needs {MIN_N[k]}'
        rows.append(td(name, f2(p["v"]), str(p["n"]), f'{100 * p["w"]:.0f}%' if p["w"] else out, f2(p["w"] * p["v"]) if p["w"] else "–"))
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
    return (f'<style>.calcs .scroll{{max-width:820px}}.calc td,.calc th{{white-space:normal}}@media(max-width:600px){{.calc td,.calc th{{padding-left:3px;padding-right:3px}}.calc th{{font-size:11px;letter-spacing:0}}}}.calcs h3{{margin:26px 0 6px}}.calcs p,.calcs li{{max-width:78ch}}</style>'
            f'<section class="section calcs" id="calculation"><div class="section-head"><h2>How we get to {f1(c["mu"])} cards</h2></div>'
            f'<p>{home} {f1(c["home"])}, {away} {f1(c["away"])}. Cards are card points: yellow 1, red 2.</p>'
            f'<h3>The total</h3>{total}<h3>Where the averages come from</h3>{source}<ul>{"".join(sums)}</ul>{split}'
            '<p class="note">UEFA games since 2024–25, qualifying included. Figures are rounded, so the last digit may differ. '
            '<a href="/football/cards-and-referees/projections/#how">How the projection is made</a></p></section>')
