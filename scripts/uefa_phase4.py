"""Cards and Referees, roadmap Phase 4 (29 Nov 2026): a level-trend fix for the expected-cards model, then Step 10,
how to weight a referee's record when predicting unseen games.

Part 1  The Step 8 model D (competition-season + market chances + tie state, Poisson, refitted monthly on earlier games
        only) predicts 0.2-0.3 cards too many on 2026-27: card levels fall each season. Candidates, all from earlier
        games only:
          half-life weighting of training games (365, 180, 90 days)
          a looser competition-season term (its column scaled x3, so the L2 penalty pulls it less to the competition)
        Rule (fixed before the run): a candidate replaces D only if its tuning-window log score beats D's by more than
        2 paired standard errors AND it lowers the tuning-window absolute bias. Penalty grid as in Step 8.
Part 2  Step 10. Prediction = expected cards (the Part 1 winner) x a referee factor from the referee's EARLIER games
        (updated after each day, never including the game predicted):
          none          factor 1
          raw           observed / expected, no shrinkage
          fixed k       (O + k e) / (E + k e), e = the referee's mean expected, k in 5, 10, 20, 40, 80 (k chosen on tuning)
          empirical Bayes  1 + w (O/E - 1), w = tau2 / (tau2 + s2 / n): between-referee variance tau2 and per-game
                        variance s2 re-estimated at each month start from earlier games (method of moments)
          current season fixed k, the referee's games of the same season only
          decay         fixed k with each earlier game weighted 0.5^(age / half-life), half-life 180 or 365 days
        Rule: the referee adds predictive value only if the best method beats "none" by more than 2 paired standard
        errors on the tuning window; it is then reported on 2026-27.

    python scripts/uefa_phase4.py      # writes _uefa/phase4.json
"""
import datetime as dt
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import uefa_cax as cx  # noqa: E402

OUT = ROOT / "_uefa" / "phase4.json"
ALPHAS = (0.1, 0.3, 1.0)
D = 3            # block index of model D in uefa_cax.feats


def run(gs, alpha, half_life=None, cs_scale=1.0):
    """Model D, refitted monthly on earlier games, with optional recency weights and a looser competition-season term."""
    from scipy import sparse
    from sklearn.linear_model import PoissonRegressor
    F = []
    for g in gs:
        f = cx.feats(g, D)
        F.append({k: (x * cs_scale if k.startswith("cs:") else x) for k, x in f.items()})
    vocab = {}
    for f in F:
        for k in f:
            vocab.setdefault(k, len(vocab))

    def X(idx):
        r, c, v = [], [], []
        for n, i in enumerate(idx):
            for k, x in F[i].items():
                r.append(n); c.append(vocab[k]); v.append(x)
        return sparse.csr_matrix((v, (r, c)), shape=(len(idx), len(vocab)))

    out, month, model = {}, None, None
    for i, g in enumerate(gs):
        m = g["date"][:7]
        if m != month:
            month = m
            start = dt.date.fromisoformat(m + "-01")
            train = [j for j in range(i) if gs[j]["date"] < m + "-01"]
            assert all(gs[j]["date"] < g["date"] for j in train)
            w = None
            if half_life:
                w = [0.5 ** ((start - dt.date.fromisoformat(gs[j]["date"])).days / half_life) for j in train]
            model = (PoissonRegressor(alpha=alpha, max_iter=500).fit(X(train), [gs[j]["y"] for j in train], sample_weight=w)
                     if len(train) >= 150 else None)
        if model is not None:
            out[g["id"]] = float(model.predict(X([i]))[0])
    return out


def bias(sub, p):
    return sum(p[g["id"]] - g["y"] for g in sub) / len(sub)


def part1(gs, q, tune, rep):
    cands = {}
    for hl in (None, 365, 180, 90):
        for cs in (1.0, 3.0):
            best = None
            for a in ALPHAS:
                p = run(gs, a, hl, cs)
                ls = sum(cx.logs(tune, p, q).values()) / len(tune)
                if best is None or ls > best[0]:
                    best = (ls, a, p)
            name = f"D hl={hl or 'none'} cs={cs:g}"
            cands[name] = {"alpha": best[1], "pred": best[2]}
            print(f"  {name}: alpha {best[1]} tune logS {best[0]:.4f} bias {bias(tune, best[2]):+.3f}")
    base = "D hl=none cs=1"
    bl = cx.logs(tune, cands[base]["pred"], q)
    eligible = []
    for name, c in cands.items():
        if name == base:
            continue
        m, se = cx.paired(cx.logs(tune, c["pred"], q), bl)
        c.update(tune_gain=m, tune_se=se, tune_bias=bias(tune, c["pred"]))
        if m > 2 * se and abs(c["tune_bias"]) < abs(bias(tune, cands[base]["pred"])):
            eligible.append((m, name))
    chosen = max(eligible)[1] if eligible else base
    print(f"chosen expected-cards model: {chosen}")
    res = {}
    for label, sub in (("tune", tune), ("report", rep)):
        b0 = cx.logs(sub, cands[base]["pred"], q)
        res[label] = {}
        for name, c in cands.items():
            s = cx.metrics(sub, c["pred"], q)
            m, se = cx.paired(cx.logs(sub, c["pred"], q), b0) if name != base else (0.0, 0.0)
            s.update(gain_v_D=m, se=se, alpha=c["alpha"])
            res[label][name] = s
    for label in ("tune", "report"):
        print(f" {label}:")
        for name in (base, chosen) if chosen != base else (base,):
            s = res[label][name]
            print(f"   {name}: RMSE {s['rmse']:.3f} bias {s['bias']:+.3f} logS {s['log_score']:.4f} gain v D {s['gain_v_D']:+.4f} ({s['se']:.4f})")
    return chosen, cands[chosen]["pred"], res


def ref_predictions(gs, exp, method, k=20, half_life=None):
    """Expected x referee factor from the referee's earlier games only (learned after each whole day)."""
    hist = defaultdict(list)            # ref -> [(date, season, y, e)]
    out = {}
    tau2, s2 = 0.0, 1.0
    month = None
    days = defaultdict(list)
    for g in gs:
        if g["id"] in exp:
            days[g["date"]].append(g)
    for d in sorted(days):
        if method == "eb" and d[:7] != month:
            month = d[:7]
            per_game = [(y - e) ** 2 / e ** 2 for h in hist.values() for _, _, y, e in h if e > 0]
            s2 = sum(per_game) / len(per_game) if per_game else 1.0
            rs = [(sum(y for _, _, y, _ in h) / sum(e for _, _, _, e in h), len(h)) for h in hist.values() if len(h) >= 5]
            if len(rs) >= 10:
                mr = sum(r for r, _ in rs) / len(rs)
                tau2 = max(0.0, sum((r - mr) ** 2 for r, _ in rs) / (len(rs) - 1) - sum(s2 / n for _, n in rs) / len(rs))
        for g in days[d]:
            e0 = exp[g["id"]]
            h = hist[g["ref"]]
            if method == "season":
                h = [x for x in h if x[1] == g["season"]]
            f = 1.0
            if h and method != "none":
                if half_life:
                    w = [0.5 ** ((dt.date.fromisoformat(d) - dt.date.fromisoformat(x[0])).days / half_life) for x in h]
                else:
                    w = [1.0] * len(h)
                O = sum(wi * x[2] for wi, x in zip(w, h))
                E = sum(wi * x[3] for wi, x in zip(w, h))
                n = sum(w)
                if method == "raw":
                    f = O / E if E else 1.0
                elif method == "eb":
                    wt = tau2 / (tau2 + s2 / n) if tau2 > 0 else 0.0
                    f = 1 + wt * (O / E - 1) if E else 1.0
                else:                                   # fixed k, season, decay
                    ebar = E / n
                    f = (O + k * ebar) / (E + k * ebar)
            out[g["id"]] = e0 * f
        for g in days[d]:
            hist[g["ref"]].append((d, g["season"], g["y"], exp[g["id"]]))
    return out, tau2


def part2(gs, exp, q, tune, rep):
    variants = {"none": ref_predictions(gs, exp, "none")[0], "raw": ref_predictions(gs, exp, "raw")[0]}
    best_k = max((sum(cx.logs(tune, p, q).values()), k, p) for k in (5, 10, 20, 40, 80)
                 for p in [ref_predictions(gs, exp, "fixed", k)[0]])
    variants[f"fixed k={best_k[1]}"] = best_k[2]
    eb, tau2 = ref_predictions(gs, exp, "eb")
    variants["empirical Bayes"] = eb
    variants[f"current season k={best_k[1]}"] = ref_predictions(gs, exp, "season", best_k[1])[0]
    for hl in (180, 365):
        variants[f"decay {hl}d k={best_k[1]}"] = ref_predictions(gs, exp, "decay", best_k[1], hl)[0]
    res = {"tau2_last": tau2, "chosen_fixed_k": best_k[1]}
    for label, sub in (("tune", tune), ("report", rep)):
        b0 = cx.logs(sub, variants["none"], q)
        res[label] = {}
        print(f" {label}: {len(sub)} games")
        for name, p in variants.items():
            s = cx.metrics(sub, p, q)
            m, se = cx.paired(cx.logs(sub, p, q), b0) if name != "none" else (0.0, 0.0)
            s.update(gain_v_none=m, se=se)
            res[label][name] = s
            print(f"   {name:24s} RMSE {s['rmse']:.3f} bias {s['bias']:+.3f} logS {s['log_score']:.4f} gain v none {m:+.4f} ({se:.4f})")
    best = max((v["gain_v_none"], k) for k, v in res["tune"].items() if k != "none")
    t = res["tune"][best[1]]
    res["best_method"] = best[1]
    res["referee_adds_value"] = bool(t["gain_v_none"] > 2 * t["se"])
    print(f"best on tuning: {best[1]}; referee adds value by the rule: {res['referee_adds_value']}")
    return res


def main():
    gs = cx.games()
    q = cx.red_share(gs)
    tune = [g for g in gs if cx.TUNE[0] <= g["date"] <= cx.TUNE[1]]
    rep = [g for g in gs if g["date"] >= cx.REPORT_FROM]
    print(f"{len(gs)} games; tune {len(tune)}; report {len(rep)}")
    print("PART 1: level trend")
    chosen, exp, r1 = part1(gs, q, tune, rep)
    print("PART 2: referee weighting on top of", chosen)
    r2 = part2(gs, exp, q, tune, rep)
    OUT.write_text(json.dumps({"part1": {"chosen": chosen, "results": r1}, "part2": r2}, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
