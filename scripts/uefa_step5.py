"""Cards and Referees, roadmap Step 5 (29 Nov 2026): how card counts relate to the favourite's fair win chance.

Part 1, descriptive: card units per game (total, favourite's side, underdog's side) by 5-point bucket of the
favourite's chance, all games and main draw v qualifying, with 90% bootstrap intervals for the total.

Part 2, which shape: forms of the market term added to the competition-season model (Step 8 model A), each refitted
monthly on earlier games only (as uefa_cax.py):
  bands      the five site bands (one-hot)
  linear     the favourite's chance
  quadratic  chance and chance squared (the Step 8 form)
  spline     piecewise linear with knots at 50, 60, 70 and 80%
  +draw      the chosen shape plus the draw chance
  +by comp   the chosen shape with a separate slope for qualifying
Rule (fixed before the run): start from linear; a more complex form replaces the current one only if it beats it on the
tuning-window log score by more than 2 paired standard errors. Reported on 2026-27 as before.

    python scripts/uefa_step5.py        # writes _uefa/step5.json
"""
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_uefa_referees as b  # noqa: E402
import uefa_cax as cx  # noqa: E402

OUT = ROOT / "_uefa" / "step5.json"
ALPHAS = (0.1, 0.3, 1.0)
rng = random.Random(5)


def base_feats(g):
    return {f"c:{g['comp']}": 1.0, f"cs:{g['comp']}:{g['season']}": 1.0}


def market_feats(g, form, draw=False, by_comp=False):
    pf = g["pfav"]
    f = {}
    if pf is None:
        return {"nomarket": 1.0}
    x = (pf - .6) * 5
    if form == "bands":
        f[f"band:{g['band']}"] = 1.0
    elif form == "linear":
        f["pfav"] = x
    elif form == "quadratic":
        f["pfav"] = x
        f["pfav2"] = x * x
    elif form == "spline":
        f["pfav"] = x
        for k in (.5, .6, .7, .8):
            f[f"knot{k}"] = max(0.0, pf - k) * 5
    if by_comp and g["comp"].startswith("Q"):
        f = {**f, **{f"q_{k}": v for k, v in f.items()}}
    if draw and g["pdraw"] is not None:
        f["pdraw"] = (g["pdraw"] - .25) * 10
    return f


def run(gs, fn, alpha):
    from scipy import sparse
    from sklearn.linear_model import PoissonRegressor
    F = [fn(g) for g in gs]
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
            train = [j for j in range(i) if gs[j]["date"] < m + "-01"]
            model = PoissonRegressor(alpha=alpha, max_iter=500).fit(X(train), [gs[j]["y"] for j in train]) if len(train) >= 150 else None
        if model is not None:
            out[g["id"]] = float(model.predict(X([i]))[0])
    return out


def best_alpha(gs, fn, q, tune):
    best = None
    for a in ALPHAS:
        p = run(gs, fn, a)
        ls = sum(cx.logs(tune, p, q).values()) / len(tune)
        if best is None or ls > best[0]:
            best = (ls, a, p)
    return best[1], best[2]


def describe(rows):
    out = {}
    for label, sel in (("all", lambda r: True), ("main draw", lambda r: r["comp"] != "QUAL"), ("qualifying", lambda r: r["comp"] == "QUAL")):
        buckets = defaultdict(list)
        for r in rows:
            if r["mk"] and sel(r):
                pf = max(r["mk"][0], r["mk"][2])
                lo = min(int(pf * 20) * 5, 85)
                buckets[lo].append(r)
        out[label] = {}
        for lo in sorted(buckets):
            rs = buckets[lo]
            tot = [r["pts"] for r in rs]
            fav = [r["hp"] if r["fav"] == "h" else r["ap"] for r in rs]
            dog = [r["ap"] if r["fav"] == "h" else r["hp"] for r in rs]
            bs = sorted(sum(tot[rng.randrange(len(tot))] for _ in tot) / len(tot) for _ in range(1000)) if len(tot) >= 10 else None
            out[label][f"{lo}-{lo + 5}%" if lo < 85 else "85%+"] = {
                "games": len(rs), "cards": sum(tot) / len(tot), "ci90": [bs[50], bs[949]] if bs else None,
                "favourite": sum(fav) / len(fav), "underdog": sum(dog) / len(dog)}
    return out


def main():
    rows = b.build_rows(b.load())
    desc = describe(rows)
    for label, d in desc.items():
        print(label)
        for k, v in d.items():
            ci = f"[{v['ci90'][0]:.2f}, {v['ci90'][1]:.2f}]" if v["ci90"] else ""
            print(f"  {k:8s} n={v['games']:4d} cards {v['cards']:.2f} {ci:15s} favourite {v['favourite']:.2f} underdog {v['underdog']:.2f}")
    gs = cx.games()
    q = cx.red_share(gs)
    tune = [g for g in gs if cx.TUNE[0] <= g["date"] <= cx.TUNE[1]]
    rep = [g for g in gs if g["date"] >= cx.REPORT_FROM]
    forms = {}
    for form in ("bands", "linear", "quadratic", "spline"):
        fn = (lambda f: (lambda g: {**base_feats(g), **market_feats(g, f)}))(form)
        a, p = best_alpha(gs, fn, q, tune)
        forms[form] = {"alpha": a, "pred": p}
    a, p = best_alpha(gs, base_feats, q, tune)
    forms["none (model A)"] = {"alpha": a, "pred": p}
    # selection from linear, simplest first, by the fixed rule
    cur = "linear"
    steps = []
    for form in ("quadratic", "spline", "bands"):
        m, se = cx.paired(cx.logs(tune, forms[form]["pred"], q), cx.logs(tune, forms[cur]["pred"], q))
        ok = m > 2 * se
        steps.append({"form": form, "against": cur, "gain": m, "se": se, "replaces": ok})
        print(f"  {form} v {cur}: {m:+.4f} (se {se:.4f}) {'replaces' if ok else 'no'}")
        if ok:
            cur = form
    for extra, kw in (("+draw", {"draw": True}), ("+by comp", {"by_comp": True})):
        fn = (lambda kw_: (lambda g: {**base_feats(g), **market_feats(g, cur, **kw_)}))(kw)
        a, p = best_alpha(gs, fn, q, tune)
        name = cur + " " + extra
        forms[name] = {"alpha": a, "pred": p}
        m, se = cx.paired(cx.logs(tune, p, q), cx.logs(tune, forms[cur]["pred"], q))
        steps.append({"form": name, "against": cur, "gain": m, "se": se, "replaces": m > 2 * se})
        print(f"  {name} v {cur}: {m:+.4f} (se {se:.4f}) {'kept' if m > 2 * se else 'no'}")
    chosen = cur
    for s in steps[-2:]:
        if s["replaces"]:
            chosen = s["form"]
    res = {"describe": desc, "selection": steps, "chosen": chosen, "results": {}}
    for label, sub in (("tune", tune), ("report", rep)):
        b0 = cx.logs(sub, forms["none (model A)"]["pred"], q)
        res["results"][label] = {}
        print(f"{label}: {len(sub)} games")
        for name, f in forms.items():
            s = cx.metrics(sub, f["pred"], q)
            m, se = cx.paired(cx.logs(sub, f["pred"], q), b0) if name != "none (model A)" else (0.0, 0.0)
            s.update(gain_v_A=m, se=se, alpha=f["alpha"])
            res["results"][label][name] = s
            print(f"  {name:22s} RMSE {s['rmse']:.3f} logS {s['log_score']:.4f} gain v A {m:+.4f} ({se:.4f})")
    print("chosen form:", chosen)
    OUT.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
