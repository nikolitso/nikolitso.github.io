"""Cards and Referees, roadmap Phase 2 research (29 Nov 2026): Step 6 (second legs) and Step 7 (foul profiles).

Descriptive only: no model is fitted for publication. Writes _uefa/phase2.json; findings in _uefa/ANALYSIS_PHASE2.md.

Step 6  second-leg card units by the hosts' goal difference before kick-off (_uefa/match_context.json), against each
        game's competition-season average and its match-balance band average (so a band or competition mix does not
        pass for a tie effect), with bootstrap 90% intervals; trailing hosts v trailing visitors; first-leg cards v
        second-leg cards.
Step 7  per-referee foul measures, pooled (totals over totals, games with fouls for both teams only): fouls per game,
        card units and yellows per 100 fouls, home share of card units. Persistence: split-half reliability (each
        referee's games in date order, alternate games into two halves) at several minimum-game thresholds,
        Pearson and Spearman with bootstrap 90% intervals over referees; the Spearman-Brown figure is the reliability
        of the full record.

    python scripts/uefa_phase2.py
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

OUT = ROOT / "_uefa" / "phase2.json"
B = 2000
rng = random.Random(7)


def mean(xs):
    return sum(xs) / len(xs) if xs else None


def boot_ci(xs, stat=mean, n=B):
    if len(xs) < 3:
        return None
    vals = sorted(stat([xs[rng.randrange(len(xs))] for _ in xs]) for _ in range(n))
    return [vals[int(.05 * n)], vals[int(.95 * n) - 1]]


def ranks(v):
    o = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
            j += 1
        for k in range(i, j + 1):
            r[o[k]] = (i + j) / 2
        i = j + 1
    return r


def pearson(x, y):
    mx, my = mean(x), mean(y)
    sxy = sum((a - mx) * (b_ - my) for a, b_ in zip(x, y))
    sx = math.sqrt(sum((a - mx) ** 2 for a in x))
    sy = math.sqrt(sum((b_ - my) ** 2 for b_ in y))
    return sxy / (sx * sy) if sx and sy else None


def corr_ci(pairs, spearman=False):
    f = (lambda p: pearson(ranks([a for a, _ in p]), ranks([b_ for _, b_ in p]))) if spearman else \
        (lambda p: pearson([a for a, _ in p], [b_ for _, b_ in p]))
    est = f(pairs)
    vals = []
    for _ in range(B):
        s = [pairs[rng.randrange(len(pairs))] for _ in pairs]
        r = f(s)
        if r is not None:
            vals.append(r)
    vals.sort()
    return est, [vals[int(.05 * len(vals))], vals[int(.95 * len(vals)) - 1]]


def step6(rows, ctx, base):
    band_avg = defaultdict(list)
    for r in rows:
        band_avg[(r["comp"], r["band"])].append(r["pts"])
    band_avg = {k: mean(v) for k, v in band_avg.items()}
    groups = defaultdict(list)
    out = {"by_situation": {}, "notes": []}
    second = [(r, ctx[r["id"]]) for r in rows if ctx.get(r["id"], {}).get("leg") == 2]
    firsts = [r for r in rows if ctx.get(r["id"], {}).get("leg") == 1]
    for r, c in second:
        groups[c["home_situation"]].append(r)
    order = ["leading by 3+", "leading by 2", "leading by 1", "level", "trailing by 1", "trailing by 2", "trailing by 3+"]

    def summ(rs):
        d_comp = [r["pts"] - base[(r["comp"], r["season"])] for r in rs]
        d_band = [r["pts"] - band_avg[(r["comp"], r["band"])] for r in rs if r["band"] is not None]
        return {"games": len(rs), "cards": mean([r["pts"] for r in rs]), "v_comp_season": mean(d_comp),
                "v_comp_season_ci90": boot_ci(d_comp), "v_band": mean(d_band), "v_band_ci90": boot_ci(d_band),
                "home": mean([r["hp"] for r in rs]), "away": mean([r["ap"] for r in rs])}
    for k in order:
        out["by_situation"][k] = summ(groups[k])
    out["all_second_legs"] = summ([r for r, _ in second])
    out["all_first_legs"] = summ(firsts)
    # by margin of the tie, either side ahead
    marg = defaultdict(list)
    for r, c in second:
        marg[min(abs(c["home_gd_before"]), 3)].append(r)
    out["by_margin"] = {("3+" if k == 3 else str(k)): summ(v) for k, v in sorted(marg.items())}
    # stage: qualifying v knockout rounds of the main draw
    st = defaultdict(list)
    for r, c in second:
        st["qualifying" if r["comp"] == "QUAL" else "main draw knockout"].append((r, c))
    out["by_stage_margin"] = {}
    for s, xs in st.items():
        out["by_stage_margin"][s] = {("close (0-1)" if m == 0 else "2+"): summ([r for r, c in xs if (abs(c["home_gd_before"]) >= 2) == bool(m)])
                                     for m in (0, 1)}
    # first-leg cards v second-leg cards (same tie)
    by_id = {r["id"]: r for r in rows}
    pairs = []
    for r, c in second:
        f = by_id.get(c["other_leg"])
        if f:
            pairs.append((f["pts"] - base[(f["comp"], f["season"])], r["pts"] - base[(r["comp"], r["season"])]))
    est, ci = corr_ci(pairs)
    out["first_v_second_leg_cards"] = {"ties": len(pairs), "pearson": est, "ci90": ci}
    return out


def ref_measures(rs):
    """Pooled foul measures for one set of a referee's games (games with fouls for both teams only)."""
    f = [r for r in rs if r["fouls"] is not None]
    fouls = sum(r["fouls"] for r in f)
    units = sum(r["pts"] for r in f)
    yc = sum(r["yc"] for r in f)
    hf = [r for r in f if r["sides"]["h"]["fouls"] is not None]
    tot = sum(r["pts"] for r in rs)
    return {"games": len(rs), "games_fouls": len(f), "cards": mean([r["pts"] for r in rs]),
            "fouls": fouls / len(f) if f else None,
            "home_fouls": mean([r["sides"]["h"]["fouls"] for r in hf]), "away_fouls": mean([r["sides"]["a"]["fouls"] for r in hf]),
            "units_per100": 100 * units / fouls if fouls else None, "yc_per100": 100 * yc / fouls if fouls else None,
            "home_share": sum(r["hp"] for r in rs) / tot if tot else None,
            "red_per100": 100 * sum(r["rc"] for r in rs) / len(rs)}


def step7(rows, base):
    by = defaultdict(list)
    for r in rows:
        by[r["ref_id"]].append(r)
    out = {"split_half": {}}
    keys = ["cards", "cards_v_benchmark", "fouls", "units_per100", "yc_per100", "home_share", "red_per100"]
    for thr in (10, 16, 20, 30):
        res = {}
        for k in keys:
            pairs = []
            for rid, rs in by.items():
                rs = sorted(rs, key=lambda r: (r["date"], r["id"]))
                if k in ("fouls", "units_per100", "yc_per100"):
                    rs = [r for r in rs if r["fouls"] is not None]
                if len(rs) < thr:
                    continue
                a, c = rs[0::2], rs[1::2]
                if k == "cards_v_benchmark":
                    va = mean([r["pts"] - base[(r["comp"], r["season"])] for r in a])
                    vc = mean([r["pts"] - base[(r["comp"], r["season"])] for r in c])
                else:
                    va, vc = ref_measures(a)[k], ref_measures(c)[k]
                if va is not None and vc is not None:
                    pairs.append((va, vc))
            if len(pairs) < 8:
                res[k] = {"referees": len(pairs)}
                continue
            p, pci = corr_ci(pairs)
            s, sci = corr_ci(pairs, spearman=True)
            res[k] = {"referees": len(pairs), "pearson": p, "pearson_ci90": pci, "spearman": s, "spearman_ci90": sci,
                      "full_record_reliability": 2 * p / (1 + p) if p is not None and p > -1 else None}
        out["split_half"][str(thr)] = res
    # season to season (referees with 8+ games in both of two consecutive complete or current seasons)
    out["season_to_season"] = {}
    seasons = sorted({r["season"] for r in rows})
    for k in ("cards_v_benchmark", "fouls", "units_per100", "home_share"):
        pairs = []
        for rid, rs in by.items():
            for s1, s2 in zip(seasons, seasons[1:]):
                a = [r for r in rs if r["season"] == s1]
                c = [r for r in rs if r["season"] == s2]
                if k in ("fouls", "units_per100"):
                    a, c = [r for r in a if r["fouls"] is not None], [r for r in c if r["fouls"] is not None]
                if len(a) < 8 or len(c) < 8:
                    continue
                if k == "cards_v_benchmark":
                    va = mean([r["pts"] - base[(r["comp"], r["season"])] for r in a])
                    vc = mean([r["pts"] - base[(r["comp"], r["season"])] for r in c])
                else:
                    va, vc = ref_measures(a)[k], ref_measures(c)[k]
                pairs.append((va, vc))
        if len(pairs) >= 8:
            p, pci = corr_ci(pairs)
            s, sci = corr_ci(pairs, spearman=True)
            out["season_to_season"][k] = {"referee_seasons": len(pairs), "pearson": p, "pearson_ci90": pci, "spearman": s, "spearman_ci90": sci}
        else:
            out["season_to_season"][k] = {"referee_seasons": len(pairs)}
    return out


def main():
    ms = b.load()
    rows = b.build_rows(ms)
    base = b.baselines(rows)
    ctx = json.loads((ROOT / "_uefa" / "match_context.json").read_text(encoding="utf-8"))
    res = {"games": len(rows), "step6": step6(rows, ctx, base), "step7": step7(rows, base)}
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    s6 = res["step6"]
    print("STEP 6: second legs, cards and gap to the competition-season and band averages (90% CI)")
    f = lambda x: "–" if x is None else f"{x:+.2f}"
    ci = lambda c: "" if not c else f" [{c[0]:+.2f}, {c[1]:+.2f}]"
    for k, v in [*s6["by_situation"].items(), ("ALL second legs", s6["all_second_legs"]), ("ALL first legs", s6["all_first_legs"])]:
        print(f"  {k:16s} n={v['games']:4d} cards {v['cards']:.2f}  v comp {f(v['v_comp_season'])}{ci(v['v_comp_season_ci90'])}  v band {f(v['v_band'])}{ci(v['v_band_ci90'])}  home {v['home']:.2f} away {v['away']:.2f}")
    print("  by margin:", {k: (v["games"], round(v["v_band"], 2)) for k, v in s6["by_margin"].items()})
    print("  by stage and margin:", {s: {m: (v["games"], round(v["v_band"], 2) if v["v_band"] is not None else None) for m, v in d.items()} for s, d in s6["by_stage_margin"].items()})
    print("  first-leg v second-leg cards (gap to average):", s6["first_v_second_leg_cards"])
    print("STEP 7: split-half reliability by minimum games (Pearson [90% CI]; Spearman)")
    for thr, d in res["step7"]["split_half"].items():
        print(f"  {thr}+ games:")
        for k, v in d.items():
            if "pearson" in v:
                print(f"    {k:18s} refs {v['referees']:3d}  r {v['pearson']:+.2f} [{v['pearson_ci90'][0]:+.2f}, {v['pearson_ci90'][1]:+.2f}]  rho {v['spearman']:+.2f}  full-record reliability {v['full_record_reliability']:.2f}")
            else:
                print(f"    {k:18s} refs {v['referees']:3d}  too few")
    print("  season to season:", json.dumps(res["step7"]["season_to_season"], default=lambda x: round(x, 2)))


if __name__ == "__main__":
    main()
