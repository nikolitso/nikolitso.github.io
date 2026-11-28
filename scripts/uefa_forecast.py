"""Cards and Referees, CR-08: pre-match card-total predictions for every upcoming UEFA game, for a PRIVATE archive
(28 Nov 2026). Nothing here is published on the site.

The model is the one round 2 of the validation chose (scripts/uefa_validate.py --round2, _uefa/VALIDATION.md):
side averages by competition, venue and favourite/underdog, scaled by the match-balance band; team card-receiving and
card-drawing factors pulled to 1 by 40 games; the referee's factor pulled to 1 by 20 games (left out until a referee
is named); the result pulled 20% toward the competition average. Learned from every played game.

Each run appends a row per upcoming game to <out>/forecasts/YYYY-MM.jsonl, but only when its prediction changed since
the last row for that game (a referee named, odds moved, new results learned), so the first row is the earliest
prediction and the last row before kick-off is the final one. Rows are never rewritten. Each row carries its time,
model version, the inputs it used (referee or none, balance band) and the probabilities of over 3.5, 4.5 and 5.5.

    python scripts/uefa_forecast.py <archive folder>      # the refresh workflow passes BettingSignal's card-odds branch
"""
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_uefa_referees as b  # noqa: E402
import uefa_validate as v  # noqa: E402

MODEL = "m3c-r2-2026-11-28"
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


def main():
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "_forecasts_local"
    now = dt.datetime.now(dt.timezone.utc)
    stamp = now.strftime("%Y-%m-%dT%H:%MZ")
    st, through = trained()
    q = st.rc / st.yc if st.yc else 0.05
    rows = []
    for m in b.load():
        ko = b.kickoff(m)
        if m.get("status") not in ("Fixture",) or not ko or ko <= now:
            continue
        mk = b.market(m["id"])
        band = b.band(max(mk[0], mk[2])) if mk else None
        fav = ("h" if mk[0] >= mk[2] else "a") if mk else None
        ref = b.main_ref(m)
        g = {"comp": comp_key(m), "fav": fav, "band": band, "home": m["home"]["id"], "away": m["away"]["id"],
             "ref": ref["id"] if ref else None}
        p = st.predict(g, K_TEAM, K_REF)
        raw = p["M3"] if ref else p["M2"]
        mu = p["_m0"] + LAM * (raw - p["_m0"])
        d = v.points_dist(mu, q)
        over = {str(ln): round(sum(d[k] for k in range(int(ln + .5), v.MAXN + 1)), 4) for ln in v.LINES}
        rows.append({"match_id": m["id"], "comp": g["comp"], "kickoff_utc": ko.strftime("%Y-%m-%dT%H:%MZ"),
                     "home": m["home"]["name"], "away": m["away"]["name"], "ref_id": g["ref"], "ref": ref["name"] if ref else None,
                     "band": band, "fair_1x2": mk, "model": MODEL, "trained_through": through, "mu": round(mu, 3),
                     "p_over": over})
    state_f = out_dir / "forecasts" / "state.json"
    state = json.loads(state_f.read_text(encoding="utf-8")) if state_f.exists() else {}
    new = []
    for r in rows:
        sig = [r["mu"], r["ref_id"], r["band"], r["model"]]
        if state.get(r["match_id"]) != sig:
            new.append({"predicted_utc": stamp, "first": r["match_id"] not in state, **r})
            state[r["match_id"]] = sig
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
