"""Cards and Referees, round 6 (10 Dec 2026): how many earlier games each part of the five-part model (uefa_parts.py) should
need. The weights stay as they are. Windows and scoring as in round 5.

Rule, fixed before the run: the minimums with the lowest RMSE on the first window (2025-01-01 to 2026-06-30) replace the
current ones only if they also beat them on RMSE in the second (2026-07-01 on).

    python scripts/uefa_validate_r6.py      # writes _uefa/validation_round6.json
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
from uefa_validate_r5 import rmse  # noqa: E402

BASE = {"team": 8, "country": 1, "ref": 3, "ref_same": 4}      # the minimums in use when the round was run
TEAM, REF, SAME = (1, 3, 4, 5, 6, 8, 10, 12), (1, 3, 5, 8, 10, 12, 15, 20), (2, 3, 4, 6, 8, 10)


def paired(sub, a, b):
    """Mean squared-error difference a - b (negative: a better) and its standard error."""
    d = [(a[g["id"]][0] - g["y"]) ** 2 - (b[g["id"]][0] - g["y"]) ** 2 for g in sub]
    m = sum(d) / len(d)
    return m, math.sqrt(sum((x - m) ** 2 for x in d) / (len(d) - 1) / len(d))


def main():
    gs = f.add_context(v.games(), v.b.load())
    tune = [g for g in gs if v.TUNE2[0] <= g["date"] <= v.TUNE2[1]]
    rep = [g for g in gs if g["date"] >= v.REPORT2_FROM]
    league = [g for g in rep if g["stage"] == "league phase"]
    run = lambda t, r, s: P.walk(gs, min_n={"team": t, "country": 1, "ref": r, "ref_same": s})[1]
    cur = P.walk(gs, min_n=BASE)[1]
    res = []
    for t, r, s in itertools.product(TEAM, REF, SAME):
        p = run(t, r, s)
        res.append((rmse(tune, p), rmse(rep, p), rmse(league, p), t, r, s))
    res.sort()
    show = lambda x: f"team {x[3]:2d} ref {x[4]:2d} same {x[5]:2d}   tune {x[0]:.4f}  2026-27 {x[1]:.4f}  league phase {x[2]:.4f}"
    print(len(tune), len(rep), len(league), "games; best ten of", len(res))
    print(*map(show, res[:10]), sep="\n")
    now = next(x for x in res if x[3:] == (8, 3, 4))
    print("current:", show(now), "rank", res.index(now) + 1)
    pick = lambda **k: [x for x in res if all(x[{"t": 3, "r": 4, "s": 5}[a]] == b for a, b in k.items())]
    print("team minimum alone:", *map(show, sorted(pick(r=3, s=4), key=lambda x: x[3])), sep="\n  ")
    print("referee minimum alone:", *map(show, sorted(pick(t=8, s=4), key=lambda x: x[4])), sep="\n  ")
    print("same-countries minimum alone:", *map(show, sorted(pick(t=8, r=3), key=lambda x: x[5])), sep="\n  ")
    b = res[0]
    p = run(*b[3:])
    out = {"rule": "best on the first window, adopted only if also better on the second", "current": now, "best": b, "adopt": b[1] < now[1], "columns": ["rmse_tune", "rmse_report", "rmse_report_league_phase", "team", "ref", "ref_same"]}
    for lab, sub in (("tune", tune), ("report", rep), ("report, league phase", league)):
        m, se = paired(sub, p, cur)
        d, dse = r4.gain(sub, {k: x[:2] for k, x in p.items()}, {k: x[:2] for k, x in cur.items()})
        n = sum(abs(p[g["id"]][0] - cur[g["id"]][0]) > 0.005 for g in sub)
        bias = [sum(q[g["id"]][0] - g["y"] for g in sub) / len(sub) for q in (cur, p)]
        out[lab] = {"games": len(sub), "changed": n, "mse_diff": m, "mse_diff_se": se, "log_gain": d, "log_gain_se": dse, "bias_current": bias[0], "bias_best": bias[1]}
        print(f"{lab}: {n} of {len(sub)} projections change; squared error {m:+.4f} (se {se:.4f}), log gain {d:+.4f} (se {dse:.4f}), bias {bias[0]:+.2f} -> {bias[1]:+.2f}")
    print("adopt:", out["adopt"])
    (ROOT / "_uefa" / "validation_round6.json").write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
