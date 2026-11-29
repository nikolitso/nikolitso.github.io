"""Cards and Referees, CR-07 round 3: separate home/away and yellow/red models (29 Nov 2026).

Compared with the production model (m3c-r2-2026-11-28: k_team 40, k_ref 20, lam 0.8, no recency weighting) on the
round-2 windows: tuned on 2025-01-01 to 2026-06-30, reported on 2026-27 (seen before, so not a clean test; the clean
test is the prospective archive, CR-08). Every game is predicted from earlier dates only, as in uefa_validate.py.

Variants:
  HA  home/away: each club's card-receiving and card-drawing factors split by venue, each venue factor pulled toward
      the club's all-venue factor by k_venue average games
  YR  yellow/red: the same additive model run twice, once on yellow cards and once on red cards (with their own
      k_team and k_ref), total = yellows + 2 x reds; the per-game red share feeds the distribution
  HA+YR both

Decision rule (fixed before the run): a variant replaces production only if it beats it on the log score in BOTH the
tuning window and the report window, and the report-window gain is larger than twice its paired standard error.

    python scripts/uefa_validate_r3.py      # writes _uefa/validation_round3.json and prints the tables
"""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import uefa_validate as v  # noqa: E402

TUNE, REPORT_FROM = v.TUNE2, v.REPORT2_FROM
PROD = {"k_team": 40, "k_ref": 20, "lam": 0.8}
BIG = 10 ** 9


def games():
    """uefa_validate.games() plus yellows and reds per side."""
    gs = v.games()
    rows = {r["id"]: r for r in v.b.build_rows(v.b.load())}
    for g in gs:
        s = rows[g["id"]]["sides"]
        g["hy"], g["ay"], g["hr"], g["ar"] = s["h"]["yc"], s["a"]["yc"], s["h"]["rc"], s["a"]["rc"]
        g["ty"], g["tr"] = g["hy"] + g["ay"], g["hr"] + g["ar"]
    return gs


class GState(v.State):
    """The production State on any target (total, side home, side away), with optional venue-split team factors."""

    def __init__(self, tot="y", hs="hp", as_="ap", k_venue=None):
        super().__init__()
        self.tot, self.hs, self.as_, self.k_venue = tot, hs, as_, k_venue
        self.recv_v = defaultdict(lambda: [0.0, 0.0, 0])      # (team, venue) -> [observed, expected, games]
        self.drawn_v = defaultdict(lambda: [0.0, 0.0, 0])     # (team, venue the TEAM played at) -> opponents' cards

    def comp_mean(self, c):
        a = self.comp[c]
        if a[1] >= 10:
            return a[0] / a[1]
        return self.all[0] / self.all[1] if self.all[1] else 0.1

    def vfactor(self, a_all, a_v, k):
        f_all = self.factor(a_all, k)
        if self.k_venue is None:
            return f_all
        o, e, n = a_v
        if not n or not e:
            return f_all
        ebar = e / n
        return (o + self.k_venue * f_all * ebar) / (e + self.k_venue * ebar)

    def predict(self, g, k_team, k_ref):
        c = g["comp"]
        m0 = self.comp_mean(c)
        hf, af = (g["fav"] == "h"), (g["fav"] == "a")
        bf = self.band_factor(g["band"])
        eh, ea = self.side_mean(c, "h", hf) * bf, self.side_mean(c, "a", af) * bf
        th = eh * self.vfactor(self.recv[g["home"]], self.recv_v[(g["home"], "h")], k_team) * \
            self.vfactor(self.drawn[g["away"]], self.drawn_v[(g["away"], "a")], k_team)
        ta = ea * self.vfactor(self.recv[g["away"]], self.recv_v[(g["away"], "a")], k_team) * \
            self.vfactor(self.drawn[g["home"]], self.drawn_v[(g["home"], "h")], k_team)
        m2 = th + ta
        fr = self.factor(self.refs[g["ref"]], k_ref)
        return {"M0": m0, "M3": m2 * fr, "_eh": eh, "_ea": ea, "_m2": m2, "_m0": m0}

    def learn(self, g, p):
        c = g["comp"]
        y, hp, ap = g[self.tot], g[self.hs], g[self.as_]
        self.comp[c][0] += y; self.comp[c][1] += 1
        self.all[0] += y; self.all[1] += 1
        for venue, pts, team, opp, e in (("h", hp, g["home"], g["away"], p["_eh"]), ("a", ap, g["away"], g["home"], p["_ea"])):
            s = self.side[(c, venue, g["fav"] == venue)]
            s[0] += pts; s[1] += 1
            for tab, key in ((self.recv, team), (self.recv_v, (team, venue))):
                r = tab[key]; r[0] += pts; r[1] += e; r[2] += 1
            other = "a" if venue == "h" else "h"
            for tab, key in ((self.drawn, opp), (self.drawn_v, (opp, other))):
                d = tab[key]; d[0] += pts; d[1] += e; d[2] += 1
        f = self.refs[g["ref"]]; f[0] += y; f[1] += p["_m2"]; f[2] += 1
        bd = self.band[g["band"]]; bd[0] += y; bd[1] += p["_m0"]; bd[2] += 1
        self.yc += g["yc"]; self.rc += g["rc"]


def run(gs, k_team, k_ref, lam, tot="y", hs="hp", as_="ap", k_venue=None):
    """{id: (pulled prediction, red share q from earlier games)}, every game from strictly earlier dates."""
    st, out, i = GState(tot, hs, as_, k_venue), {}, 0
    while i < len(gs):
        j = i
        while j < len(gs) and gs[j]["date"] == gs[i]["date"]:
            j += 1
        preds = []
        for g in gs[i:j]:
            p = st.predict(g, k_team, k_ref)
            out[g["id"]] = (p["_m0"] + lam * (p["M3"] - p["_m0"]), st.rc / st.yc if st.yc else 0.05)
            preds.append((g, p))
        for g, p in preds:
            st.learn(g, p)
        i = j
    return out


def total_model(gs, kt, kr, lam, k_venue=None):
    return run(gs, kt, kr, lam, k_venue=k_venue)


def yr_model(gs, y_par, r_par, k_venue=None):
    py = run(gs, *y_par, tot="ty", hs="hy", as_="ay", k_venue=k_venue)
    pr = run(gs, *r_par, tot="tr", hs="hr", as_="ar", k_venue=k_venue)
    return {i: (py[i][0] + 2 * pr[i][0], pr[i][0] / py[i][0] if py[i][0] > 0 else py[i][1]) for i in py}


def per_game_logs(sub, p):
    out = {}
    for g in sub:
        mu, q = p[g["id"]]
        d = v.points_dist(mu, q)
        out[g["id"]] = math.log(max(d[min(g["y"], v.MAXN)], 1e-12))
    return out


def score(sub, p, name):
    return v.score(sub, {g["id"]: p[g["id"]][0] for g in sub}, name, lambda g: p[g["id"]][1])


def mean_ls(sub, p):
    return sum(per_game_logs(sub, p).values()) / len(sub)


def main():
    gs = games()
    tune = [g for g in gs if TUNE[0] <= g["date"] <= TUNE[1]]
    rep = [g for g in gs if g["date"] >= REPORT_FROM]
    print(f"{len(gs)} games; tune {len(tune)} ({TUNE[0]} to {TUNE[1]}); report {len(rep)} (from {REPORT_FROM})")
    prod = total_model(gs, PROD["k_team"], PROD["k_ref"], PROD["lam"])

    # HA: tune k_venue on the tuning window (log score), production settings otherwise
    best = max(((mean_ls(tune, p), kv, p) for kv in (5, 10, 20, 40, 80)
                for p in [total_model(gs, PROD["k_team"], PROD["k_ref"], PROD["lam"], kv)]), key=lambda x: x[0])
    _, KV, ha = best
    print(f"HA tuned: k_venue {KV}")

    # YR: yellows tuned like round 2 (k_team, k_ref, lam), then reds (k_team, k_ref), on the tuning window
    def tune_part(tot, hs, as_, grid_t, grid_r, lams):
        best_ = None
        for kt in grid_t:
            for kr in grid_r:
                for lam in lams:
                    p = run(gs, kt, kr, lam, tot, hs, as_)
                    e = math.sqrt(sum((p[g["id"]][0] - g[tot]) ** 2 for g in tune) / len(tune))
                    if best_ is None or e < best_[0]:
                        best_ = (e, (kt, kr, lam))
        return best_[1]
    YP = tune_part("ty", "hy", "ay", (20, 40, 80, 160), (10, 20, 40, 80), (0.6, 0.8, 1.0))
    RP = tune_part("tr", "hr", "ar", (40, 160, 640, BIG), (20, 80, 320, BIG), (0.4, 0.7, 1.0))
    print(f"YR tuned: yellows k_team {YP[0]}, k_ref {YP[1]}, lam {YP[2]}; reds k_team {RP[0]}, k_ref {RP[1]}, lam {RP[2]}")
    yr = yr_model(gs, YP, RP)
    both = yr_model(gs, YP, RP, KV)

    models = [("Production (m3c-r2)", prod), ("HA home/away", ha), ("YR yellow/red", yr), ("HA + YR", both)]
    report = {"tuned": {"k_venue": KV, "yellow": YP, "red": RP}, "production": PROD,
              "windows": {"tune": TUNE, "report_from": REPORT_FROM}, "results": {}}
    for label, sub in (("tune", tune), ("report", rep)):
        print(f"\n{label}: {len(sub)} games")
        base = per_game_logs(sub, prod)
        report["results"][label] = []
        for name, p in models:
            s = score(sub, p, name)
            lg = per_game_logs(sub, p)
            diff = [lg[i] - base[i] for i in lg]
            md = sum(diff) / len(diff)
            se = math.sqrt(sum((x - md) ** 2 for x in diff) / (len(diff) - 1) / len(diff)) if name != models[0][0] else 0.0
            s.update(ls_gain=md, ls_gain_se=se)
            report["results"][label].append(s)
            print(f"  {name:22s} MAE {s['mae']:.3f} RMSE {s['rmse']:.3f} bias {s['bias']:+.3f} logS {s['log_score']:.4f} "
                  f"gain {md:+.4f} (se {se:.4f}) B4.5 {s['brier']['4.5']:.4f} cov80 {100 * s['cover80']:.1f}%")
    # red-card calibration: does YR's per-game red share separate games with more reds?
    print("\nreds per game on the report window by YR's predicted reds (fifths):")
    pr = run(gs, *RP, tot="tr", hs="hr", as_="ar")
    xs = sorted(rep, key=lambda g: pr[g["id"]][0])
    k = len(xs) // 5
    report["red_fifths"] = []
    for i in range(5):
        part = xs[i * k:(i + 1) * k if i < 4 else len(xs)]
        a = (sum(pr[g["id"]][0] for g in part) / len(part), sum(g["tr"] for g in part) / len(part))
        report["red_fifths"].append({"games": len(part), "predicted": a[0], "observed": a[1]})
        print(f"  {len(part):4d} games  predicted {a[0]:.3f}  observed {a[1]:.3f}")
    verdict = {}
    for i, (name, _) in enumerate(models[1:], 1):
        t, r = report["results"]["tune"][i], report["results"]["report"][i]
        verdict[name] = bool(t["ls_gain"] > 0 and r["ls_gain"] > 0 and r["ls_gain"] > 2 * r["ls_gain_se"])
    report["adopt"] = verdict
    print("\nadopt (beats production on log score in both windows, report gain > 2 se):", verdict)
    (ROOT / "_uefa" / "validation_round3.json").write_text(json.dumps(report, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
