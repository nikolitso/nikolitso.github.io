"""The live test of the card projections (owner, 10 Dec 2026: "we keep the picks in our live test"): _uefa/card_picks.json.

A pick is logged the first time a game with a named referee has an over or under worth 15% or more (the Projections page's
rule, at its total-cards line). It then keeps that line, side, odds and chance: a later price, projection or referee never
changes or removes it, and the game gets no second pick. After the game it is graded on the site's own card count.

    {match_id: {logged, ko, comp, home, away, ref, ref_id, side, line, odds, p, mkt, ev, model,   fixed when logged
                close, close_read,          the same line's last [over, under] prices read before kick-off
                cards, result, ret}}        after the game; ret is the return on a stake of 1

    python scripts/uefa_card_picks.py      # in the refresh, after uefa_forecast.py --public and before the build
"""
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from uefa_card_lines import MODEL_FILE, PRICES_FILE, market_chance, projection_row  # noqa: E402

LOG = ROOT / "_uefa" / "card_picks.json"
LEAD = dt.timedelta(minutes=15)      # the run needs a few minutes to publish: a pick must be on the site before kick-off
STAMP = "%Y-%m-%dT%H:%MZ"


def load():
    """The log; {} only when there is none. A file that does not parse stops the run instead of starting a new log."""
    return json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else {}


def best_side(r):
    """(side, odds, model chance, market chance, value) of the better side of the game's line; None without prices."""
    if not r or not r["main_line"]:
        return None
    k = market_chance(r["main_over"], r["main_under"])
    return max(("over", r["main_over"], r["main_p"], k, r["ev_over"]), ("under", r["main_under"], 1 - r["main_p"], 1 - k, r["ev_under"]), key=lambda x: x[4])


def add(log, games, model, prices, now, is_pick):
    """Logs the new picks and follows the logged ones' prices until kick-off. games: (kick-off, match, referee)."""
    new = []
    for ko, m, ref in games:
        if ko <= now:
            continue
        mid, pr = m["id"], prices.get(m["id"]) or {}
        if mid not in log and ref and ko - now >= LEAD:
            s = best_side(projection_row(mid, model, prices))
            if s and is_pick(s[4]):
                side, odds, p, k, ev = s
                line = projection_row(mid, model, prices)["main_line"]
                log[mid] = {"logged": now.strftime(STAMP), "ko": ko.strftime(STAMP), "comp": m["comp"], "home": m["home"]["name"], "away": m["away"]["name"],
                            "ref": ref["name"], "ref_id": ref["id"], "side": side, "line": line, "odds": odds, "p": round(p, 4), "mkt": round(k, 4),
                            "ev": round(ev, 4), "model": model[mid].get("model")}
                new.append(mid)
        if mid in log:
            log[mid]["ko"] = ko.strftime(STAMP)      # a moved kick-off
            q = (pr.get("lines") or {}).get(log[mid]["line"])
            if q:
                log[mid].update(close=list(q), close_read=pr.get("read"))
    return new


def grade(log, cards, off=()):
    """cards: {match_id: card points} of the played games; off: ids of games awarded, abandoned or cancelled (void). Graded again every run, so a corrected card corrects the result."""
    for mid, x in log.items():
        if mid in cards:
            won = (cards[mid] > float(x["line"])) == (x["side"] == "over")
            x.update(cards=cards[mid], result="won" if won else "lost", ret=round(x["odds"] - 1, 4) if won else -1)
        elif mid in off:
            x.update(result="void", ret=0)


def record(picks):
    """Won, lost and ROI at equal stakes (None before the first result); void picks are left out."""
    done = [x for x in picks if x.get("result") in ("won", "lost")]
    won = sum(x["result"] == "won" for x in done)
    return {"n": len(done), "won": won, "lost": len(done) - won, "roi": sum(x["ret"] for x in done) / len(done) if done else None}


def main():
    import build_uefa_referees as b
    now = dt.datetime.now(dt.timezone.utc)
    log, matches = load(), b.load()
    read = lambda f: json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    games = [(b.kickoff(m), m, b.main_ref(m)) for m in matches if m.get("status") == "Fixture" and b.kickoff(m)]
    new = add(log, games, read(MODEL_FILE), read(PRICES_FILE), now, lambda ev: b.value_band(ev) is not None)
    grade(log, {m["id"]: sum(b.settle(m)["pts"].values()) for m in matches if m["id"] in log and m.get("status") == "Played"},
          {m["id"] for m in matches if m.get("status") in ("Awarded", "Abandoned", "Cancelled")})
    LOG.write_text(json.dumps(log, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    r = record(log.values())
    print(f'{len(new)} new picks, {sum(1 for x in log.values() if not x.get("result"))} open, record {r["won"]}-{r["lost"]}')


if __name__ == "__main__":
    main()
