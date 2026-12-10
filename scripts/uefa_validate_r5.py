"""Cards and Referees, round 5 (9 Dec 2026): the owner's five-part projection (scripts/uefa_parts.py) against the model it
replaces (m3c-r2). Windows as in rounds 2 to 4: weights chosen on 2025-01-01 to 2026-06-30, reported on 2026-07-01 on.
Every game is projected from earlier dates only.

Weights in steps of 10%, and the fewest earlier games a part needs, by the lowest RMSE on the first window, with every
part at 20% or more so that all of them count (owner's design).

    python scripts/uefa_validate_r5.py            # scores the model in use; writes _uefa/validation_round5.json
    python scripts/uefa_validate_r5.py --tune     # also repeats the search for the weights (some minutes)
"""
import itertools
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import uefa_forecast as f  # noqa: E402
import uefa_parts as P  # noqa: E402
import uefa_validate as v  # noqa: E402
import uefa_validate_r4 as r4  # noqa: E402


def rmse(sub, p):
    return math.sqrt(sum((p[g["id"]][0] - g["y"]) ** 2 for g in sub) / len(sub))


def main():
    gs = f.add_context(v.games(), v.b.load())
    tune = [g for g in gs if v.TUNE2[0] <= g["date"] <= v.TUNE2[1]]
    rep = [g for g in gs if g["date"] >= v.REPORT2_FROM]
    for g in gs:
        g.setdefault("stk", None)
    if "--tune" in sys.argv:
        best = []
        for a, b_, c in itertools.product(range(2, 5), repeat=3):
            d = 10 - a - b_ - c
            if d < 2:
                continue
            for mn in itertools.product((3, 8), (1,), (3, 8, 12), (2, 4)):
                w, n = dict(zip(P.PARTS, (a, b_, c, d))), dict(zip(P.PARTS, mn))
                best.append((rmse(tune, P.walk(gs, w, n)[1]), list(w.values()), list(n.values())))
        best.sort()
        print("best weights:", *best[:5], sep="\n  ")
    old = r4.run(gs)
    full = {k: x[:2] for k, x in P.walk(gs)[1].items()}
    share = {k: x[2] for k, x in P.walk(gs)[1].items()}
    models = {"m3c-r2": old, "five parts": full, "five parts, no stakes": {k: x[:2] for k, x in P.walk(gs, stakes=False)[1].items()}}
    for k in P.PARTS:
        models[f"without {k}"] = {i: x[:2] for i, x in P.walk(gs, {**P.WEIGHTS, k: 0})[1].items()}
    out = {"weights": P.WEIGHTS, "min_games": P.MIN_N, "models": {}}
    for name, p in models.items():
        for lab, sub in (("tune", tune), ("report", rep)):
            s = v.score(sub, {g["id"]: p[g["id"]][0] for g in sub}, name, lambda g: p[g["id"]][1])
            d, se = r4.gain(sub, p, old)
            out["models"].setdefault(name, {})[lab] = {"games": len(sub), "rmse": s["rmse"], "bias": s["bias"], "brier45": s["brier"]["4.5"],
                                                       "calib45": s["calib45"], "log_gain": d, "log_gain_se": se}
            print(f"{name:24s}{lab:7s} n {len(sub)} RMSE {s['rmse']:.3f} bias {s['bias']:+.2f} Brier 4.5 {s['brier']['4.5']:.4f}  log gain {d:+.4f} (se {se:.4f})")
    # home and away halves
    st = v.State(); oshare = {}
    for _, day in itertools.groupby(gs, key=lambda g: g["date"]):
        day = [(g, st.predict(g, 40, 20)) for g in day]
        for g, p in day:
            oshare[g["id"]] = p["_th"] / (p["_th"] + p["_ta"])
        for g, p in day:
            st.learn(g, p)
    for name, p, sh in (("m3c-r2", old, oshare), ("five parts", full, share)):
        for lab, sub in (("tune", tune), ("report", rep)):
            x = [(p[g["id"]][0] * sh[g["id"]] - g["hp"], p[g["id"]][0] * (1 - sh[g["id"]]) - g["ap"]) for g in sub]
            r = math.sqrt(sum(a * a + b_ * b_ for a, b_ in x) / len(x) / 2)
            hb, ab = sum(a for a, _ in x) / len(x), sum(b_ for _, b_ in x) / len(x)
            out["models"][name][lab].update(side_rmse=r, home_bias=hb, away_bias=ab)
            print(f"sides  {name:12s}{lab:7s} RMSE {r:.3f} home bias {hb:+.2f} away bias {ab:+.2f}")
    (ROOT / "_uefa" / "validation_round5.json").write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
