"""Cards and Referees, CR-08: pre-match card-total predictions for every upcoming UEFA game, for a PRIVATE archive
(28 Nov 2026). The archive stays private; the line chances are public since 9 Dec 2026 (--public).

The published model (owner, 9 Dec 2026) is the five-part one in scripts/uefa_parts.py: the clubs' cards, their countries'
cards, the referee's cards, the referee's cards in games with clubs of the same countries, and what is at stake.
The model it replaced (m3c-r2, round 2 of the validation) is still predicted for the private archive only, so the two can
be compared on games neither has seen.

Each run appends a row per upcoming game to <out>/forecasts/YYYY-MM.jsonl, but only when its prediction changed since
the last row for that game (a referee named, odds moved, new results learned), so the first row is the earliest
prediction and the last row before kick-off is the final one. Rows are never rewritten. Each row carries its time,
model version, the inputs it used (referee or none, balance band) and the probabilities of over 3.5, 4.5 and 5.5.

    python scripts/uefa_forecast.py <archive folder>      # the refresh workflow passes BettingSignal's card-odds branch
    python scripts/uefa_forecast.py --public              # _uefa/card_model_upcoming.json for the Projections page

Since 9 Dec 2026 (decision D11) the line chances of upcoming games are also published, on the
Projections page and in each referee's next appointment.
"""
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_uefa_referees as b  # noqa: E402
import uefa_parts  # noqa: E402
import uefa_stakes  # noqa: E402
import uefa_validate as v  # noqa: E402

MODEL = "parts-2026-12-10"
OLD = "m3c-r2-2026-11-28"
K_TEAM, K_REF, LAM = 40, 20, 0.8


def comp_key(m):
    return ("Q" + m["comp"]) if b.is_qualifying(m.get("stage")) else m["comp"]


def trained():
    st = v.State()
    gs = v.games()
    i, last = 0, None
    while i < len(gs):
        j = i
        while j < len(gs) and gs[j]["date"] == gs[i]["date"]:
            j += 1
        day = gs[i:j]
        preds = [(g, st.predict(g, K_TEAM, K_REF)) for g in day]
        for g, p in preds:
            st.learn(g, p)
        i = j
    return st, gs[-1]["date"] if gs else None


PUBLIC = ROOT / "_uefa" / "card_model_upcoming.json"


def country(side):
    return b.LEAGUE_COUNTRY.get(side["name"], (side.get("country") or {}).get("name"))


def add_context(gs, ms):
    """The five-part model's inputs on top of uefa_validate.games(): club countries, settled clubs, leg and first-leg gap."""
    raw, st, ties = {m["id"]: m for m in ms}, uefa_stakes.stakes_for_games(ms), b.tie_detail(ms)
    legs = {}
    for m in ms:
        if m.get("stage") not in ("League Stage", "Final") and m.get("home") and m.get("away"):
            legs.setdefault((m["comp"], m["season"], m.get("stage"), frozenset((m["home"]["id"], m["away"]["id"]))), []).append(m)
    waiting = set()
    for x in legs.values():
        x.sort(key=lambda m: (b.day(m), m.get("time") or ""))
        if len(x) == 2 and x[0].get("status") == "Fixture":
            waiting.add(x[1]["id"])
    for g in gs:
        m, s, t = raw[g["id"]], st.get(g["id"], ("na", "na")), ties.get(g["id"], {})
        g["hc"], g["ac"] = country(m["home"]), country(m["away"])
        g["stk"] = None if "na" in s else sum(x == "settled" for x in s)
        g["leg"], g["gd"] = "waiting" if g["id"] in waiting else t.get("leg"), t.get("home_gd_before")
    return gs


def rounded(x, n=4):
    """The same structure with every float rounded."""
    if isinstance(x, dict):
        return {k: rounded(y, n) for k, y in x.items()}
    if isinstance(x, (list, tuple)):
        return [rounded(y, n) for y in x]
    return round(x, n) if isinstance(x, float) else x


def predict_upcoming(now, old=False):
    """The model's prediction for every UEFA fixture kicking off after now (one dict per game); old: the replaced model."""
    ms, up = b.load(), []
    for m in ms:
        ko = b.kickoff(m)
        if m.get("status") not in ("Fixture",) or not ko or ko <= now:
            continue
        mk = b.market(m["id"])
        ref = b.main_ref(m)
        g = {"id": m["id"], "comp": comp_key(m), "fav": ("h" if mk[0] >= mk[2] else "a") if mk else None,
             "band": b.band(max(mk[0], mk[2])) if mk else None, "home": m["home"]["id"], "away": m["away"]["id"],
             "ref": ref["id"] if ref else None}
        up.append((m, ko, mk, ref, g))
    if old:
        st, through = trained()
    else:
        gs = add_context(v.games(), ms)
        add_context([x[4] for x in up], ms)
        st, _ = uefa_parts.walk(gs)
        through = gs[-1]["date"] if gs else None
    q = st.rc / st.yc if st.yc else 0.05
    rows = []
    for m, ko, mk, ref, g in up:
        if old:
            p = st.predict(g, K_TEAM, K_REF)
            mu = p["_m0"] + LAM * ((p["M3"] if ref else p["M2"]) - p["_m0"])
            share = p["_th"] / (p["_th"] + p["_ta"]) if p["_th"] + p["_ta"] > 0 else 0.5
        else:
            p = st.project(g)
            mu, share = p["mu"], p["share"]
        d = v.points_dist(mu, q)
        over = {str(ln): round(sum(d[k] for k in range(int(ln + .5), v.MAXN + 1)), 4) for ln in v.LINES}
        rows.append({"match_id": m["id"], "comp": g["comp"], "kickoff_utc": ko.strftime("%Y-%m-%dT%H:%MZ"),
                     "home": m["home"]["name"], "away": m["away"]["name"], "ref_id": g["ref"], "ref": ref["name"] if ref else None,
                     "band": g["band"], "fair_1x2": mk, "model": OLD if old else MODEL, "trained_through": through,
                     "mu": round(mu, 3), "home_mu": round(mu * share, 3), "away_mu": round(mu * (1 - share), 3), "q": round(q, 4),
                     "p_over": over})
        if not old:
            rows[-1]["parts"] = {k: [round(p["parts"][k][0], 2), p["parts"][k][1]] for k in uefa_parts.PARTS if k in p["parts"]}
            rows[-1]["calc"] = rounded(st.explain(g, p))
            rows[-1]["stakes"] = [uefa_parts.situation(g), round(p["stakes"], 3)]
    return rows


def started(now, matches=None):
    """Ids of the games that kicked off in the last two hours: their projections stay online (owner, 10 Dec 2026)."""
    return {m["id"] for m in (b.load() if matches is None else matches) if b.kickoff(m) and b.kickoff(m) <= now < b.kickoff(m) + b.KEEP_AFTER}


def write_public(rows, out=PUBLIC, keep=()):
    """The public file for the Projections page (decision D11) and each game's calculation for its own page. keep: started
    games whose row stays as it was last written before kick-off."""
    old = json.loads(out.read_text(encoding="utf-8")) if keep and out.exists() else {}
    data = {r["match_id"]: {"mu": r["mu"], "home_mu": r["home_mu"], "away_mu": r["away_mu"], "q": r["q"],
                            "p_over": r["p_over"], "ref": bool(r["ref_id"]), "model": r["model"], "calc": r["calc"]}
            for r in rows}
    data = {**{k: x for k, x in old.items() if k in keep}, **data}
    out.write_text(json.dumps(data, separators=(",", ":"), sort_keys=True), encoding="utf-8", newline="\n")


def main():
    now = dt.datetime.now(dt.timezone.utc)
    rows = predict_upcoming(now)
    if "--public" in sys.argv:
        write_public(rows, keep=started(now))
        print(f"{len(rows)} upcoming games: line chances written to {PUBLIC.relative_to(ROOT)}")
        return
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "_forecasts_local"
    stamp = now.strftime("%Y-%m-%dT%H:%MZ")
    state_f = out_dir / "forecasts" / "state.json"
    state = json.loads(state_f.read_text(encoding="utf-8")) if state_f.exists() else {}
    new = []
    for r in predict_upcoming(now, old=True) + rows:
        key = r["match_id"] if r["model"] == OLD else f'{r["match_id"]}|{r["model"]}'      # the old model keeps its keys
        sig = [r["mu"], r["ref_id"], r["band"], r["model"]]
        if state.get(key) != sig:
            new.append({"predicted_utc": stamp, "first": key not in state, **{k: x for k, x in r.items() if k != "calc"}})
            state[key] = sig
    if new:
        f = out_dir / "forecasts" / f"{now:%Y-%m}.jsonl"
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a", encoding="utf-8", newline="\n") as fh:
            for r in new:
                fh.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
        state_f.write_text(json.dumps(state, separators=(",", ":"), sort_keys=True), encoding="utf-8", newline="\n")
    print(f"{len(rows)} upcoming games predicted ({sum(1 for r in rows if r['ref_id'])} with a referee); {len(new)} new or changed rows")


if __name__ == "__main__":
    main()
