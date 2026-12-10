"""Cards and Referees, CR-07 round 4: stakes and club country as model inputs (card lines design, 9 Dec 2026).

Compared with the production model (m3c-r2-2026-11-28: k_team 40, k_ref 20, lam 0.8, no recency weighting) on the
round-2 windows: tuned on 2025-01-01 to 2026-06-30, reported on 2026-07-01 on. Every game is predicted from earlier
dates only, as in uefa_validate.py.

Variants:
  ST  stakes: in league-phase games, a multiplier for games with one or two "settled" clubs (uefa_stakes.py), learned
      as observed / predicted cards of earlier such games once there are 30 of them (1 before that)
  CY  country: each club's card-receiving and card-drawing factors pulled toward its country's pooled factor (earlier
      UEFA games of clubs from the same league country, itself pulled to 1 by k_country) instead of toward 1;
      k_country chosen from 10, 40, 160 on the tuning window
  ST+CY both

Decision rule (fixed before the run, as in rounds 2 and 3): a variant replaces production only if it beats it on the
log score in BOTH the tuning window and the report window, and the report-window gain is larger than twice its paired
standard error.

    python scripts/uefa_validate_r4.py      # writes _uefa/validation_round4.json and prints the tables
"""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import uefa_stakes  # noqa: E402
import uefa_validate as v  # noqa: E402

TUNE, REPORT_FROM = v.TUNE2, v.REPORT2_FROM
PROD = {"k_team": 40, "k_ref": 20, "lam": 0.8}
MIN_STAKES = 30


def games():
    """uefa_validate.games() plus each club's league country and the stakes key (settled clubs: 0, 1, 2; None outside
    the league phase)."""
    gs = v.games()
    ms = v.b.load()
    raw = {m["id"]: m for m in ms}
    st = uefa_stakes.stakes_for_games(ms)
    for g in gs:
        m = raw[g["id"]]
        for side in ("home", "away"):
            g[side[0] + "c"] = v.b.LEAGUE_COUNTRY.get(m[side]["name"], (m[side].get("country") or {}).get("name"))
        s = st.get(g["id"], ("na", "na"))
        g["stk"] = None if "na" in s else sum(x == "settled" for x in s)
    return gs


class R4State(v.State):
    def __init__(self, stakes=False, k_country=None):
        super().__init__()
        self.use_stakes, self.k_country = stakes, k_country
        self.c_recv = defaultdict(lambda: [0.0, 0.0, 0])
        self.c_drawn = defaultdict(lambda: [0.0, 0.0, 0])
        self.stk = defaultdict(lambda: [0.0, 0.0, 0])

    def club(self, table, ctable, team, country, k_team):
        if self.k_country is None:
            return self.factor(table[team], k_team)
        return self.factor_with_prior(table[team], k_team, self.factor(ctable[country], self.k_country))

    def stakes_factor(self, key):
        a = self.stk[key]
        return a[0] / a[1] if self.use_stakes and key and a[2] >= MIN_STAKES and a[1] else 1.0

    def predict(self, g, k_team, k_ref):
        c = g["comp"]
        m0 = self.comp_mean(c)
        hf, af = (g["fav"] == "h"), (g["fav"] == "a")
        bf = self.band_factor(g["band"])
        eh, ea = self.side_mean(c, "h", hf) * bf, self.side_mean(c, "a", af) * bf
        th = eh * self.club(self.recv, self.c_recv, g["home"], g["hc"], k_team) * self.club(self.drawn, self.c_drawn, g["away"], g["ac"], k_team)
        ta = ea * self.club(self.recv, self.c_recv, g["away"], g["ac"], k_team) * self.club(self.drawn, self.c_drawn, g["home"], g["hc"], k_team)
        m2 = th + ta
        m3 = m2 * self.factor(self.refs[g["ref"]], k_ref)
        return {"M0": m0, "M3": m3 * self.stakes_factor(g["stk"]), "_m3": m3, "_eh": eh, "_ea": ea, "_m2": m2, "_m0": m0}

    def learn(self, g, p):
        super().learn(g, p)
        for pts, team, opp, e, tc, oc in ((g["hp"], g["home"], g["away"], p["_eh"], g["hc"], g["ac"]),
                                          (g["ap"], g["away"], g["home"], p["_ea"], g["ac"], g["hc"])):
            r = self.c_recv[tc]; r[0] += pts; r[1] += e; r[2] += 1
            d = self.c_drawn[oc]; d[0] += pts; d[1] += e; d[2] += 1
        if g["stk"]:
            s = self.stk[g["stk"]]; s[0] += g["y"]; s[1] += p["_m3"]; s[2] += 1


def run(gs, stakes=False, k_country=None):
    """{id: (pulled prediction, red share)}, every game from strictly earlier dates, production settings."""
    st, out, i = R4State(stakes, k_country), {}, 0
    while i < len(gs):
        j = i
        while j < len(gs) and gs[j]["date"] == gs[i]["date"]:
            j += 1
        preds = []
        for g in gs[i:j]:
            p = st.predict(g, PROD["k_team"], PROD["k_ref"])
            out[g["id"]] = (p["_m0"] + PROD["lam"] * (p["M3"] - p["_m0"]), st.rc / st.yc if st.yc else 0.05)
            preds.append((g, p))
        for g, p in preds:
            st.learn(g, p)
        i = j
    return out


def logs(sub, p):
    out = {}
    for g in sub:
        mu, q = p[g["id"]]
        out[g["id"]] = math.log(max(v.points_dist(mu, q)[min(g["y"], v.MAXN)], 1e-12))
    return out


def gain(sub, p, base):
    a, b = logs(sub, p), logs(sub, base)
    d = [a[i] - b[i] for i in a]
    m = sum(d) / len(d)
    se = math.sqrt(sum((x - m) ** 2 for x in d) / (len(d) - 1) / len(d)) if len(d) > 1 else 0.0
    return m, se


def main():
    gs = games()
    tune = [g for g in gs if TUNE[0] <= g["date"] <= TUNE[1]]
    rep = [g for g in gs if g["date"] >= REPORT_FROM]
    prod = run(gs)
    check = v.run_additive(gs, PROD["k_team"], PROD["k_ref"], lam=PROD["lam"])
    assert all(abs(prod[g["id"]][0] - check[g["id"]]["M3c"]) < 1e-9 for g in gs), "R4State without options must equal production"
    kc = max((10, 40, 160), key=lambda k: gain(tune, run(gs, k_country=k), prod)[0])
    print(f"tune {len(tune)} games, report {len(rep)}; k_country tuned: {kc}")
    settled = lambda sub: [g for g in sub if g["stk"]]
    print(f"games with a settled club: tune {len(settled(tune))}, report {len(settled(rep))}")
    variants = {"ST": run(gs, stakes=True), "CY": run(gs, k_country=kc), "ST+CY": run(gs, stakes=True, k_country=kc)}
    report = {"rule": "adopt only if log-score gain > 0 in both windows and report gain > 2 paired se",
              "windows": {"tune": TUNE, "report_from": REPORT_FROM}, "k_country": kc, "variants": {}}
    for name, p in variants.items():
        t, r = gain(tune, p, prod), gain(rep, p, prod)
        s = v.score(rep, {g["id"]: p[g["id"]][0] for g in rep}, name, lambda g: p[g["id"]][1])
        ok = bool(t[0] > 0 and r[0] > 0 and r[0] > 2 * r[1])
        report["variants"][name] = {"tune_gain": t[0], "tune_se": t[1], "report_gain": r[0], "report_se": r[1],
                                    "report_mae": s["mae"], "report_rmse": s["rmse"], "report_bias": s["bias"],
                                    "report_brier": s["brier"], "calib45": s["calib45"], "adopt": ok}
        print(f"  {name:6s} tune {t[0]:+.4f} (se {t[1]:.4f})  report {r[0]:+.4f} (se {r[1]:.4f})  "
              f"MAE {s['mae']:.3f} RMSE {s['rmse']:.3f} bias {s['bias']:+.3f} B4.5 {s['brier']['4.5']:.4f}  adopt: {ok}")
    sub = settled(tune)
    if sub:
        obs = sum(g["y"] for g in sub) / len(sub)
        exp = sum(prod[g["id"]][0] for g in sub) / len(sub)
        report["settled_tune"] = {"games": len(sub), "observed": obs, "production_predicted": exp}
        print(f"settled-club games in the tuning window: {len(sub)}, observed {obs:.2f} v production {exp:.2f}")
    (ROOT / "_uefa" / "validation_round4.json").write_text(json.dumps(report, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
