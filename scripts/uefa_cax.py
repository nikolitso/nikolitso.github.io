"""Cards and Referees, roadmap Step 8: Cards Above Expected (CAx), a reference model WITHOUT the referee (29 Nov 2026).

Every game's expected card units come from a Poisson regression refitted at the start of each month on games played
strictly before that month (asserted), so no game's own result, fouls, reds or later information enters its estimate.
Feature blocks, added one at a time:

  A  competition (qualifying of each competition apart) and competition-season, L2-pulled toward the competition
  B  A + stage group (league phase matchdays 1-6, 7-8, knockout rounds, final, each qualifying round)
  C  B + market: favourite's fair win chance (linear and squared) and the draw chance, centred
  D  C + tie state: first leg, second leg by the hosts' goal difference before kick-off (level, -1, -2, +1, +2, settled 3+)
  E  D + the two clubs: log of each game's club factor from earlier games only (uefa_validate.State with no referee,
     k_team 40), i.e. how many cards the clubs' earlier games produced beyond expectation

Rule (fixed before the run): a block is kept only if it beats the model before it on the mean log score of the tuning
window (2025-01-01 to 2026-06-30) by more than 2 paired standard errors; the L2 penalty is chosen per model on the
tuning window. The chosen model is then reported on 2026-27 (seen in earlier work, so not a clean test). The predictive
distribution is the site's: cards = Y + 2R, Y and R Poisson with the red share of earlier games; a negative-binomial
yellow count is tested as well.

Per referee: CAx = mean(actual - expected) over the referee's games, with a Student-t 90% interval; persistence of
CAx by split-half (alternate games in date order) at 10/16/20 games.

    python scripts/uefa_cax.py          # writes _uefa/cax.json (per-game expected cards and the referee CAx table)
"""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_uefa_referees as b  # noqa: E402
import uefa_validate as v  # noqa: E402
import uefa_phase2 as p2  # noqa: E402

OUT = ROOT / "_uefa" / "cax.json"
TUNE = ("2025-01-01", "2026-06-30")
REPORT_FROM = "2026-07-01"
ALPHAS = (0.03, 0.1, 0.3, 1.0, 3.0)
BLOCKS = ["A", "B", "C", "D", "E"]


def stage_group(r):
    c = r["stage_code"]
    if r["comp"] == "QUAL":
        return {13: "prelim", 14: "q1", 15: "q2", 16: "q3", 17: "qpo"}.get(c, "q?")
    return "md1-6" if c < 6 else "md7-8" if c < 8 else "final" if c == 12 else "ko"


def tie_state(c):
    if c.get("leg") == 1:
        return "leg1"
    if c.get("leg") == 2:
        gd = c["home_gd_before"]
        return "leg2 settled" if abs(gd) >= 3 else f"leg2 {gd:+d}" if gd else "leg2 level"
    return "single"


def games():
    rows = b.build_rows(b.load())
    ctx = json.loads((ROOT / "_uefa" / "match_context.json").read_text(encoding="utf-8"))
    vg = {g["id"]: g for g in v.games()}
    # club factor from earlier games only, no referee (k_ref huge): M2 / M1 of the round-1 additive model
    add = v.run_additive(sorted(vg.values(), key=lambda g: (g["date"], g["id"])), 40, 10 ** 9)
    out = []
    for r in rows:
        c = ctx.get(r["id"], {})
        mk = r["mk"]
        a = add.get(r["id"])
        out.append({"id": r["id"], "date": r["date"], "season": r["season"], "y": r["pts"], "yc": r["yc"], "rc": r["rc"],
                    "ref": r["ref_id"], "ref_name": r["ref"], "comp": r["comp"] if r["comp"] != "QUAL" else "Q" + r["comp_from"],
                    "stage": stage_group(r), "tie": tie_state(c), "band": r["band"],
                    "pfav": max(mk[0], mk[2]) if mk else None, "pdraw": mk[1] if mk else None,
                    "club": math.log(a["M2"] / a["M1"]) if a and a["M1"] > 0 and a["M2"] > 0 else 0.0})
    return sorted(out, key=lambda g: (g["date"], g["id"]))


def feats(g, block):
    f = {f"c:{g['comp']}": 1.0, f"cs:{g['comp']}:{g['season']}": 1.0}
    if block >= 1:
        f[f"s:{g['comp'][0] == 'Q'}:{g['stage']}"] = 1.0
    if block >= 2:
        pf = (g["pfav"] if g["pfav"] is not None else .6) - .6
        f["pfav"] = pf * 5
        f["pfav2"] = (pf * 5) ** 2
        f["pdraw"] = ((g["pdraw"] if g["pdraw"] is not None else .25) - .25) * 10
        f["nomarket"] = 1.0 if g["pfav"] is None else 0.0
    if block >= 3:
        f[f"t:{g['tie']}"] = 1.0
    if block >= 4:
        f["club"] = g["club"] * 3
    return f


def run(gs, block, alpha):
    from scipy import sparse
    from sklearn.linear_model import PoissonRegressor
    vocab = {}
    F = [feats(g, block) for g in gs]
    for f in F:
        for k in f:
            vocab.setdefault(k, len(vocab))

    def X(idx):
        rows, cols, vals = [], [], []
        for n, i in enumerate(idx):
            for k, x in F[i].items():
                rows.append(n); cols.append(vocab[k]); vals.append(x)
        return sparse.csr_matrix((vals, (rows, cols)), shape=(len(idx), len(vocab)))

    out, month, model = {}, None, None
    for i, g in enumerate(gs):
        m = g["date"][:7]
        if m != month:
            month = m
            train = [j for j in range(i) if gs[j]["date"] < m + "-01"]
            assert all(gs[j]["date"] < g["date"] for j in train)
            model = PoissonRegressor(alpha=alpha, max_iter=500).fit(X(train), [gs[j]["y"] for j in train]) if len(train) >= 150 else None
        if model is not None:
            out[g["id"]] = float(model.predict(X([i]))[0])
    return out


def red_share(gs):
    """Reds per yellow from earlier games only, per game."""
    yc = rc = 0
    q = {}
    for g in gs:
        q[g["id"]] = rc / yc if yc else .05
    acc = defaultdict(lambda: [0, 0])
    days = sorted({g["date"] for g in gs})
    by_day = defaultdict(list)
    for g in gs:
        by_day[g["date"]].append(g)
    for d in days:
        for g in by_day[d]:
            q[g["id"]] = rc / yc if yc else .05
        for g in by_day[d]:
            yc += g["yc"]; rc += g["rc"]
    return q


def logs(sub, pred, q, size=None):
    return {g["id"]: math.log(max(v.points_dist(pred[g["id"]], q[g["id"]], size)[min(g["y"], v.MAXN)], 1e-12)) for g in sub}


def paired(a, base):
    d = [a[i] - base[i] for i in a]
    m = sum(d) / len(d)
    se = math.sqrt(sum((x - m) ** 2 for x in d) / (len(d) - 1) / len(d))
    return m, se


def metrics(sub, pred, q, size=None):
    err = [pred[g["id"]] - g["y"] for g in sub]
    lg = logs(sub, pred, q, size)
    return {"games": len(sub), "mae": sum(map(abs, err)) / len(err), "rmse": math.sqrt(sum(e * e for e in err) / len(err)),
            "bias": sum(err) / len(err), "log_score": sum(lg.values()) / len(lg)}


def main():
    gs = games()
    q = red_share(gs)
    tune = [g for g in gs if TUNE[0] <= g["date"] <= TUNE[1]]
    rep = [g for g in gs if g["date"] >= REPORT_FROM]
    print(f"{len(gs)} games; tune {len(tune)}; report {len(rep)}")
    preds, chosen_alpha = {}, {}
    for k, name in enumerate(BLOCKS):
        best = None
        for a in ALPHAS:
            p = run(gs, k, a)
            if any(g["id"] not in p for g in tune):
                continue
            ls = sum(logs(tune, p, q).values()) / len(tune)
            if best is None or ls > best[0]:
                best = (ls, a, p)
        _, chosen_alpha[name], preds[name] = best
        print(f"  model {name}: alpha {chosen_alpha[name]}, tune log score {best[0]:.4f}")
    # forward selection by the fixed rule
    kept, steps = "A", []
    for name in BLOCKS[1:]:
        m, se = paired(logs(tune, preds[name], q), logs(tune, preds[kept], q))
        ok = m > 2 * se
        steps.append({"block": name, "against": kept, "gain": m, "se": se, "kept": ok})
        print(f"  {name} v {kept}: gain {m:+.4f} (se {se:.4f}) -> {'kept' if ok else 'dropped'}")
        if ok:
            kept = name
    print(f"chosen model: {kept}")
    # NB yellows: dispersion from the tuning window
    ly = [(g["yc"], preds[kept][g["id"]] / (1 + 2 * q[g["id"]])) for g in tune]
    mu = sum(x for _, x in ly) / len(ly)
    var = sum((y - x) ** 2 for y, x in ly) / len(ly)
    size = mu * mu / (var - mu) if var > mu else None
    report = {"rule": "block kept if tuning log-score gain > 2 paired se over the model before it",
              "windows": {"tune": TUNE, "report_from": REPORT_FROM}, "alpha": chosen_alpha, "selection": steps,
              "chosen": kept, "nb_size_yellows": size, "results": {}}
    for label, sub in (("tune", tune), ("report", rep)):
        print(f"\n{label}: {len(sub)} games")
        base = logs(sub, preds["A"], q)
        report["results"][label] = {}
        for name in BLOCKS:
            s = metrics(sub, preds[name], q)
            m, se = paired(logs(sub, preds[name], q), base) if name != "A" else (0.0, 0.0)
            s.update(gain_v_A=m, gain_se=se)
            report["results"][label][name] = s
            print(f"  {name}: MAE {s['mae']:.3f} RMSE {s['rmse']:.3f} bias {s['bias']:+.3f} logS {s['log_score']:.4f} gain v A {m:+.4f} (se {se:.4f})")
        s = metrics(sub, preds[kept], q, size)
        report["results"][label][kept + " NB"] = s
        print(f"  {kept} with NB yellows (size {size if size else 'none'}): logS {s['log_score']:.4f}")
    # report window by competition, stage, band
    report["report_by"] = {}
    for key, f in (("competition", lambda g: g["comp"]), ("stage", lambda g: g["stage"]), ("band", lambda g: str(g["band"]))):
        report["report_by"][key] = {}
        for val in sorted({f(g) for g in rep}):
            sub = [g for g in rep if f(g) == val]
            if len(sub) < 20:
                continue
            a_, k_ = metrics(sub, preds["A"], q), metrics(sub, preds[kept], q)
            report["report_by"][key][val] = {"games": len(sub), "A_rmse": a_["rmse"], "chosen_rmse": k_["rmse"], "chosen_bias": k_["bias"],
                                             "A_log": a_["log_score"], "chosen_log": k_["log_score"]}
    # calibration of P(over 4.5) on the report window
    cal = defaultdict(lambda: [0, 0.0, 0])
    for g in rep:
        d = v.points_dist(preds[kept][g["id"]], q[g["id"]])
        po = sum(d[5:])
        k = min(int(po * 10), 9)
        cal[k][0] += 1; cal[k][1] += po; cal[k][2] += g["y"] > 4.5
    report["calibration_over45_report"] = {f"{k / 10:.1f}": [n, s / n, o / n] for k, (n, s, o) in sorted(cal.items())}
    # referee CAx, all games, chosen model
    exp = preds[kept]
    by = defaultdict(list)
    for g in gs:
        if g["id"] in exp:
            by[g["ref"]].append(g)
    table = []
    for rid, xs in by.items():
        d = [g["y"] - exp[g["id"]] for g in xs]
        n = len(d)
        m = sum(d) / n
        sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1)) if n > 1 else None
        half = b.t95(n - 1) * sd / math.sqrt(n) if sd else None
        table.append({"ref": rid, "name": xs[0]["ref_name"], "games": n, "cax": m,
                      "ci90": [m - half, m + half] if half is not None else None,
                      "actual": sum(g["y"] for g in xs) / n, "expected": sum(exp[g["id"]] for g in xs) / n})
    table.sort(key=lambda t: -t["games"])
    report["referees"] = table
    sig = [t for t in table if t["games"] >= 10 and t["ci90"] and (t["ci90"][0] > 0 or t["ci90"][1] < 0)]
    report["referees_10plus"] = sum(t["games"] >= 10 for t in table)
    report["referees_10plus_interval_excludes_0"] = len(sig)
    print(f"\nreferees with 10+ games: {report['referees_10plus']}; CAx interval excludes 0: {len(sig)}")
    # split-half persistence of CAx
    report["cax_split_half"] = {}
    for thr in (10, 16, 20):
        pairs = []
        for rid, xs in by.items():
            xs = sorted(xs, key=lambda g: (g["date"], g["id"]))
            if len(xs) < thr:
                continue
            a_, c_ = xs[0::2], xs[1::2]
            pairs.append((sum(g["y"] - exp[g["id"]] for g in a_) / len(a_), sum(g["y"] - exp[g["id"]] for g in c_) / len(c_)))
        if len(pairs) >= 8:
            r, ci = p2.corr_ci(pairs)
            rho, rci = p2.corr_ci(pairs, spearman=True)
            report["cax_split_half"][str(thr)] = {"referees": len(pairs), "pearson": r, "ci90": ci, "spearman": rho, "spearman_ci90": rci,
                                                  "full_record_reliability": 2 * r / (1 + r) if r > -1 else None}
            print(f"  CAx split-half {thr}+: {len(pairs)} refs r {r:+.2f} [{ci[0]:+.2f}, {ci[1]:+.2f}] rho {rho:+.2f}")
    # how far CAx moves a referee's standing compared with the competition-season gap (the Card Index basis)
    base = defaultdict(lambda: [0, 0])
    for g in gs:
        a_ = base[(g["comp"], g["season"])]; a_[0] += g["y"]; a_[1] += 1
    pairs = []
    for t in table:
        if t["games"] >= 10:
            xs = by[t["ref"]]
            gap = sum(g["y"] - base[(g["comp"], g["season"])][0] / base[(g["comp"], g["season"])][1] for g in xs) / len(xs)
            pairs.append((gap, t["cax"]))
    r, ci = p2.corr_ci(pairs)
    report["cax_v_benchmark_gap"] = {"referees": len(pairs), "pearson": r, "ci90": ci}
    print(f"  CAx v competition-season gap (10+ games): r {r:.2f} [{ci[0]:.2f}, {ci[1]:.2f}]")
    report["games"] = [{"id": g["id"], "expected": round(exp[g["id"]], 3)} for g in gs if g["id"] in exp]
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
