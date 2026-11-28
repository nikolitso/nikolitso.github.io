"""How much of a UEFA game's card total is down to the referee (user, 28 Nov 2026: "I want to prove the referee
influence on total cards, how much of the total cards count should be allocated to the ref, based on data").

Cards settled as on the rest of the section (yellow 1, red 2, regular time, players on the pitch). Two measures:
1. Variance decomposition: crossed random effects for referee, home club and away club, on top of fixed effects for
   competition-season and how evenly matched (market band), fitted by REML. Plus the pure-chance floor: the variance
   card counts would have if every game had the same expected yellows and reds (Poisson: yellows + 4 x reds).
2. Out of sample: ridge models adding one block at a time, scored on games they were not fitted on (10-fold CV,
   3 repeats, and a time split at 1 Jul 2025).

Writes _uefa/ref_influence.json, which scripts/build_uefa_referees.py shows on the overview. Run it before the
builder whenever new results are added:  python scripts/uefa_ref_influence.py
Needs numpy, pandas, scipy, statsmodels and scikit-learn.
"""
import json
import warnings
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import sparse
from sklearn.linear_model import Ridge
from sklearn.model_selection import KFold

import build_uefa_referees as b

OUT = b.ROOT / "_uefa" / "ref_influence.json"
TIME_SPLIT = "2025-07-01"
warnings.filterwarnings("ignore")


def frame(rows):
    return pd.DataFrame([{
        "y": r["pts"], "yc": r["yc"], "rc": r["rc"], "cs": f'{r["comp"]}_{r["comp_from"]}_{r["season"]}',
        "band": "none" if r["band"] is None else str(r["band"]), "ref": r["ref_id"],
        "home": r["sides"]["h"]["club"], "away": r["sides"]["a"]["club"], "date": r["date"], "main": r["comp"] != "QUAL"}
        for r in rows])


def decompose(d):
    d = d.copy()
    d["one"] = 1
    m = smf.mixedlm("y ~ C(cs) + C(band)", d, groups="one", re_formula="0",
                    vc_formula={"ref": "0 + C(ref)", "home": "0 + C(home)", "away": "0 + C(away)"})
    f = m.fit(reml=True, method="lbfgs")
    vc = dict(zip(m.exog_vc.names, f.vcomp))
    parts = {"context": float(np.var(m.exog @ f.fe_params)), "referee": float(vc["ref"]),
             "clubs": float(vc["home"] + vc["away"]), "chance": float(f.scale)}
    effects = list(f.random_effects.values())[0]
    ref_eff = {k[len("ref[C(ref)["):-2]: float(v) for k, v in effects.items() if k.startswith("ref[")}
    return {"n": len(d), "mean": float(d.y.mean()), "var": float(d.y.var()),
            "floor": float(d.yc.mean() + 4 * d.rc.mean()), "parts": parts, "ref_sd": float(np.sqrt(vc["ref"]))}, ref_eff


def onehot(col):
    cats = {c: i for i, c in enumerate(sorted(set(col)))}
    m = sparse.lil_matrix((len(col), len(cats)))
    for i, c in enumerate(col):
        m[i, cats[c]] = 1
    return m.tocsr()


MODELS = [("Competition and season", ["cs"]), ("+ how evenly matched", ["cs", "band"]), ("+ the two clubs", ["cs", "band", "club"]),
          ("+ the referee", ["cs", "band", "club", "ref"])]
ALPHAS = [1, 3, 10, 30, 100]


def out_of_sample(d):
    blocks = {"cs": onehot(d.cs), "band": onehot(d.band), "ref": onehot(d.ref)}
    clubs = sorted(set(d.home) | set(d.away))
    ci = {c: i for i, c in enumerate(clubs)}
    cm = sparse.lil_matrix((len(d), len(clubs)))
    for i, (h, a) in enumerate(zip(d.home, d.away)):
        cm[i, ci[h]] += 1
        cm[i, ci[a]] += 1
    blocks["club"] = cm.tocsr()
    y = d.y.values.astype(float)
    X = lambda keys, idx: sparse.hstack([blocks[k][idx] for k in keys]).tocsr()

    def predict(keys, tr, te):
        # one penalty, chosen on an inner split of the training games
        inner = np.random.default_rng(0).permutation(tr)
        cut = int(len(inner) * .8)
        best = min(ALPHAS, key=lambda a: np.mean((Ridge(alpha=a).fit(X(keys, inner[:cut]), y[inner[:cut]])
                                                  .predict(X(keys, inner[cut:])) - y[inner[cut:]]) ** 2))
        return Ridge(alpha=best).fit(X(keys, tr), y[tr]).predict(X(keys, te))

    def score(splits):
        mse, base = defaultdict(list), []
        for tr, te in splits:
            base.append(np.mean((y[te] - y[tr].mean()) ** 2))
            for name, keys in MODELS:
                mse[name].append(np.mean((predict(keys, tr, te) - y[te]) ** 2))
        return [[name, float(1 - np.mean(mse[name]) / np.mean(base))] for name, _ in MODELS]

    idx = np.arange(len(d))
    cv = [(tr, te) for seed in range(3) for tr, te in KFold(10, shuffle=True, random_state=seed).split(idx)]
    early, late = idx[d.date.values < TIME_SPLIT], idx[d.date.values >= TIME_SPLIT]
    return {"cv": score(cv), "time": score([(early, late)]), "time_fit": int(len(early)), "time_test": int(len(late))}


def main():
    rows = b.build_rows(b.load())
    d = frame(rows)
    allg, ref_eff = decompose(d)
    main_g, _ = decompose(d[d.main])
    n_by = d.ref.value_counts()
    big = pd.Series({k: v for k, v in ref_eff.items() if n_by.get(k, 0) >= 10})
    out = {"all": allg, "main": main_g, "oos": out_of_sample(d),
           "refs10": {"n": int(len(big)), "p10": float(big.quantile(.1)), "p90": float(big.quantile(.9))},
           # each referee's estimated effect in cards per game, pulled toward 0 for short records
           "effects": {k: round(v, 3) for k, v in ref_eff.items()}}
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
    p = allg["parts"]
    syst = p["context"] + p["referee"] + p["clubs"]
    print(f"{allg['n']} games: referee {100 * p['referee'] / syst:.0f}% of the predictable part, sd {allg['ref_sd']:.2f} cards;"
          f" out of sample +{100 * (out['oos']['cv'][3][1] - out['oos']['cv'][2][1]):.1f} pts. Wrote {OUT.relative_to(b.ROOT)}")


if __name__ == "__main__":
    main()
