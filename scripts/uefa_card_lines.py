"""Card lines for upcoming UEFA games on the Appointments page (design of 9 Dec 2026, decision D11).

The model's chance of over 3.5, 4.5 and 5.5 card points (_uefa/card_model_upcoming.json, written by
uefa_forecast.py --public) beside the market's total-cards prices (_uefa/card_lines_upcoming.json). The market side is
shown only when the book's counting rule for the market is confirmed to match ours ("settlement": "matches").
Standard library only, like the builder.
"""
import json
from html import escape as esc
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL_FILE = ROOT / "_uefa" / "card_model_upcoming.json"
PRICES_FILE = ROOT / "_uefa" / "card_lines_upcoming.json"
LINES = ("3.5", "4.5", "5.5")
HIDDEN_NOTE = "Market card prices are left out until the book's counting rule is confirmed to match ours."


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
    show = pr.get("settlement") == "matches"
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
                if show else " " + HIDDEN_NOTE) + when)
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
    q = (pr.get("lines") or {}).get("4.5") if pr.get("settlement") == "matches" else None
    mkt = market_chance(*q) if q else None
    return {"mu": m["mu"], "ref": bool(m.get("ref")), "p35": p.get("3.5"), "p45": p.get("4.5"), "p55": p.get("5.5"),
            "fair45": round(1 / p["4.5"], 2) if p.get("4.5") else None, "mkt45": mkt,
            "gap45": p["4.5"] - mkt if mkt is not None and p.get("4.5") is not None else None}
