"""Roadmap Step 9: referee tendencies and season-to-season persistence (user, 29 Nov 2026: "Yes, start Step 9").

The UEFA data starts in 2024-25, too few seasons to measure carry-over. The four domestic leagues (Premier League, LaLiga,
Serie A, Bundesliga) are read from the same feed back to 2018-19 (_leagues/history/ plus _leagues/raw/) and settled by
the site's one rule (build_uefa_referees.settle), so they give hundreds of referee-season pairs.

RULES, fixed before the first run (29 Nov 2026):

Units. A referee-season = one referee's games in one season (leagues pooled; adjusted figures remove league-season
levels). Thresholds of games in BOTH seasons of a pair: 8, 12, 16, 20; every result is shown at each.
Per referee-season:
  raw      cards per game (yellow 1, red 2, the site's settlement);
  adj_ls   mean of (cards - the league-season average);
  adj_mk   mean of (cards - expected cards), expected from a Poisson model of league-season + the market's favourite
           chance (linear term, roadmap Step 5), fitted on all games (descriptive, no forecasting here);
  per100   cards per 100 fouls (games with fouls for both teams, totals over totals);
  fouls    fouls per game;
  home     home side's share of the cards;
  red      share of games with a red card.
Season-to-season: Pearson and Spearman over consecutive-season pairs (s, s+1), 95% bootstrap interval resampling
pairs (2,000 draws, seed 9). Split-half: alternate games in date order within a referee-season, Pearson, Spearman-Brown
corrected, same thresholds.

Prediction (the key question). Every game from 2019-20 on is predicted from earlier games only:
  A   baseline: the league's season-to-date average blended with its previous season (50 games' weight), times the
      market term fitted on earlier seasons only;
  B*  A times a referee factor (P + k E/n) / (E + k E/n) from the referee's earlier games (P cards, E baseline
      expectation, n games), k chosen on the TUNING window from {5, 10, 20, 40, 80}; variants: all earlier games,
      previous seasons only, current season only, and a 365-day half-life.
Scored by Poisson log score and RMSE. Tuning window 2019-20 to 2022-23, report window 2023-24 on. Adoption rule (as
CR-07 and Step 10): referee history "improves predictions" only if the report-window log-score gain over A exceeds 2
paired standard errors. Also reported: the gain by the referee's number of earlier games (0-9, 10-29, 30-59, 60+).
Cross-competition (items 9 and 10): Card Index (cards / benchmark) of referees with 10+ league games and 6+ UEFA games,
league v UEFA; UEFA qualifying (3+) v main competitions (6+). Pearson, Spearman, bootstrap intervals.

    python scripts/leagues_step9.py <folder of collected match-odds files>     -> _uefa/step9.json
"""
import json
import math
import random
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_uefa_referees as b  # noqa: E402
import leagues_market_match as lm  # noqa: E402
import uefa_market_match as um  # noqa: E402

OUT = ROOT / "_uefa" / "step9.json"
THRESHOLDS = (8, 12, 16, 20)
KS = (5, 10, 20, 40, 80)
TUNE = ("2019-20", "2022-23")
REPORT_FROM = "2023-24"
random.seed(9)


# ---------------------------------------------------------------- data

def load_games(folder):
    seen = {}
    for raw in (ROOT / "_leagues" / "history", ROOT / "_leagues" / "raw"):
        for m in b.load(raw):
            seen[m["id"]] = m
    matches = [m for m in seen.values() if m.get("status") == "Played" and b.main_ref(m) and m.get("home") and m.get("away")]
    # market chances: the closing average (else the pre-closing) of the collected files, matched as for the pages
    by = defaultdict(list)
    for g in lm.rows(folder):
        by[(g["lg"], g["d"])].append(g)
    used, mk = set(), {}
    for m in matches:
        d = date.fromisoformat(b.day(m))
        hs, as_ = um.total(m)
        best, best_s = None, 0.0
        for dd in (d, d - timedelta(days=1), d + timedelta(days=1)):
            for g in by.get((m["comp"], dd), []):
                if id(g) in used:
                    continue
                s = min(um.sim(g["home"], m["home"]), um.sim(g["away"], m["away"])) + (.25 if (g["hs"], g["as"]) == (hs, as_) else 0) - (.1 if dd != d else 0)
                if s > best_s:
                    best, best_s = g, s
        if best and best_s >= .75 and best["odds"]:
            used.add(id(best))
            inv = [1 / o for o in best["odds"]]
            mk[m["id"]] = [x / sum(inv) for x in inv]
    games = []
    for m in matches:
        r = b.settle(m)
        ref = b.main_ref(m)
        p = mk.get(m["id"])
        games.append({"id": m["id"], "lg": m["comp"], "season": m["season"], "date": b.day(m), "ref": ref["id"], "ref_name": ref["name"],
                      "y": r["pts"]["h"] + r["pts"]["a"], "hp": r["pts"]["h"], "ap": r["pts"]["a"], "red": int(r["rc"]["h"] + r["rc"]["a"] > 0),
                      "fouls": (r["fouls"]["h"] + r["fouls"]["a"]) if r["fouls"]["h"] is not None and r["fouls"]["a"] is not None else None,
                      "pfav": max(p[0], p[2]) if p else None})
    games.sort(key=lambda g: (g["date"], g["id"]))
    return games


def add_expectations(games):
    """exp_ls: league-season average; exp_mk: Poisson league-season + linear favourite chance, fitted on all games."""
    import statsmodels.api as sm
    acc = defaultdict(list)
    for g in games:
        acc[(g["lg"], g["season"])].append(g["y"])
    ls = {k: sum(v) / len(v) for k, v in acc.items()}
    keys = sorted(ls)
    with_mk = [g for g in games if g["pfav"] is not None]
    X = np.zeros((len(with_mk), len(keys) + 1))
    for i, g in enumerate(with_mk):
        X[i, keys.index((g["lg"], g["season"]))] = 1
        X[i, -1] = g["pfav"]
    y = np.array([g["y"] for g in with_mk])
    fit = sm.GLM(y, X, family=sm.families.Poisson()).fit()
    for g in games:
        g["exp_ls"] = ls[(g["lg"], g["season"])]
        if g["pfav"] is None:
            g["exp_mk"] = g["exp_ls"]
        else:
            g["exp_mk"] = float(math.exp(fit.params[keys.index((g["lg"], g["season"]))] + fit.params[-1] * g["pfav"]))
    return {"market_slope": float(fit.params[-1]), "market_slope_se": float(fit.bse[-1]), "games_with_market": len(with_mk)}


# ---------------------------------------------------------------- persistence

def metrics(gs):
    n = len(gs)
    fouled = [g for g in gs if g["fouls"] is not None]
    tf = sum(g["fouls"] for g in fouled)
    hp, ap = sum(g["hp"] for g in gs), sum(g["ap"] for g in gs)
    return {"raw": sum(g["y"] for g in gs) / n, "adj_ls": sum(g["y"] - g["exp_ls"] for g in gs) / n,
            "adj_mk": sum(g["y"] - g["exp_mk"] for g in gs) / n,
            "per100": 100 * sum(g["y"] for g in fouled) / tf if tf else None, "fouls": tf / len(fouled) if fouled else None,
            "home": hp / (hp + ap) if hp + ap else None, "red": sum(g["red"] for g in gs) / n}


def corr(xs, ys):
    pairs = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if len(pairs) < 8:
        return None
    a, c = np.array([p[0] for p in pairs]), np.array([p[1] for p in pairs])
    pe, sp = stats.pearsonr(a, c)[0], stats.spearmanr(a, c)[0]
    boot = []
    idx = list(range(len(pairs)))
    for _ in range(2000):
        s = [random.choice(idx) for _ in idx]
        aa, cc = a[s], c[s]
        if aa.std() and cc.std():
            boot.append(np.corrcoef(aa, cc)[0, 1])
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return {"n": len(pairs), "pearson": round(float(pe), 3), "ci": [round(float(lo), 3), round(float(hi), 3)], "spearman": round(float(sp), 3)}


METRICS = ("raw", "adj_ls", "adj_mk", "per100", "fouls", "home", "red")


def season_pairs(games):
    by = defaultdict(list)
    for g in games:
        by[(g["ref"], g["season"])].append(g)
    seasons = sorted({g["season"] for g in games})
    # consecutive seasons only: 2020-21 pairs with 2021-22, never across a missing season
    nxt = {s: f"{int(s[:4]) + 1}-{(int(s[:4]) + 2) % 100:02d}" for s in seasons}
    out = {}
    for t in THRESHOLDS:
        pairs = [(by[(r, s)], by[(r, nxt[s])]) for (r, s) in by if s in nxt and (r, nxt[s]) in by
                 and len(by[(r, s)]) >= t and len(by[(r, nxt[s])]) >= t]
        res = {"pairs": len(pairs), "referees": len({a[0]["ref"] for a, _ in pairs}), "games": sum(len(a) + len(c) for a, c in pairs)}
        ma, mc = [metrics(a) for a, _ in pairs], [metrics(c) for _, c in pairs]
        for k in METRICS:
            res[k] = corr([x[k] for x in ma], [x[k] for x in mc])
        out[t] = res
    return out


def split_half(games):
    by = defaultdict(list)
    for g in games:
        by[(g["ref"], g["season"])].append(g)
    out = {}
    for t in THRESHOLDS:
        cells = [gs for gs in by.values() if len(gs) >= t]
        ha = [metrics(gs[0::2]) for gs in cells]
        hb = [metrics(gs[1::2]) for gs in cells]
        res = {"referee_seasons": len(cells)}
        for k in METRICS:
            c = corr([x[k] for x in ha], [x[k] for x in hb])
            if c:
                r = c["pearson"]
                c["spearman_brown"] = round(2 * r / (1 + r), 3) if r > -1 else None
            res[k] = c
        out[t] = res
    return out


# ---------------------------------------------------------------- prediction

def predict(games):
    """Baseline A and the referee variants, every game from earlier games only. Returns per-game predictions."""
    import statsmodels.api as sm
    seasons = sorted({g["season"] for g in games})
    # market slope refitted at the start of each season on all earlier seasons (league-season fixed effects)
    slope = {}
    for s in seasons[1:]:
        prior = [g for g in games if g["season"] < s and g["pfav"] is not None]
        keys = sorted({(g["lg"], g["season"]) for g in prior})
        X = np.zeros((len(prior), len(keys) + 1))
        for i, g in enumerate(prior):
            X[i, keys.index((g["lg"], g["season"]))] = 1
            X[i, -1] = g["pfav"]
        slope[s] = float(sm.GLM(np.array([g["y"] for g in prior]), X, family=sm.families.Poisson()).fit().params[-1])
    mean_pfav = {}
    for g in games:
        if g["pfav"] is not None:
            mean_pfav.setdefault(g["season"], []).append(g["pfav"])
    mean_pfav = {k: sum(v) / len(v) for k, v in mean_pfav.items()}
    prev = {s: f"{int(s[:4]) - 1}-{int(s[:4]) % 100:02d}" for s in seasons if f"{int(s[:4]) - 1}-{int(s[:4]) % 100:02d}" in seasons}
    ls_total = defaultdict(lambda: [0, 0])          # (lg, season) -> [cards, games] so far
    final = defaultdict(lambda: [0, 0])
    for g in games:
        final[(g["lg"], g["season"])][0] += g["y"]
        final[(g["lg"], g["season"])][1] += 1
    hist = defaultdict(list)                         # referee -> [(date, season, y, base)]
    out = []
    for day_, grp in _by_day(games):
        preds = []
        for g in grp:
            if g["season"] not in prev:
                continue
            pv = final[(g["lg"], prev[g["season"]])]
            prev_mean = pv[0] / pv[1] if pv[1] else None
            if prev_mean is None:
                continue
            so = ls_total[(g["lg"], g["season"])]
            base = (so[0] + 50 * prev_mean) / (so[1] + 50)
            if g["pfav"] is not None:
                base *= math.exp(slope[g["season"]] * (g["pfav"] - mean_pfav.get(prev[g["season"]], g["pfav"])))
            h = hist[g["ref"]]
            rec = {"season": g["season"], "y": g["y"], "A": base, "n_hist": len(h)}
            d0 = date.fromisoformat(g["date"])
            for name, sel in (("all", lambda x: True), ("prev_seasons", lambda x: x[1] < g["season"]),
                              ("this_season", lambda x: x[1] == g["season"])):
                xs = [x for x in h if sel(x)]
                P, E, n = sum(x[2] for x in xs), sum(x[3] for x in xs), len(xs)
                for k in KS:
                    f = (P + k * (E / n)) / (E + k * (E / n)) if n else 1.0
                    rec[f"{name}_k{k}"] = base * f
            ws = [0.5 ** ((d0 - date.fromisoformat(x[0])).days / 365) for x in h]
            P, E = sum(w * x[2] for w, x in zip(ws, h)), sum(w * x[3] for w, x in zip(ws, h))
            n = sum(ws)
            for k in KS:
                f = (P + k * (E / n)) / (E + k * (E / n)) if n else 1.0
                rec[f"decay365_k{k}"] = base * f
            preds.append((g, rec, base))
        for g, rec, base in preds:            # games of the same day never see each other
            out.append(rec)
        for g in grp:
            ls_total[(g["lg"], g["season"])][0] += g["y"]
            ls_total[(g["lg"], g["season"])][1] += 1
        for g, rec, base in preds:
            hist[g["ref"]].append((g["date"], g["season"], g["y"], base))
        for g in grp:
            if not any(p[0] is g for p in preds):
                hist[g["ref"]].append((g["date"], g["season"], g["y"], g["exp_ls"]))
    return out


def _by_day(games):
    cur, grp = None, []
    for g in games:
        if g["date"] != cur and grp:
            yield cur, grp
            grp = []
        cur = g["date"]
        grp.append(g)
    if grp:
        yield cur, grp


def logs(y, mu):
    return y * math.log(mu) - mu - math.lgamma(y + 1)


def score(recs, key):
    ls = [logs(r["y"], r[key]) - logs(r["y"], r["A"]) for r in recs]
    n = len(ls)
    m = sum(ls) / n
    se = math.sqrt(sum((x - m) ** 2 for x in ls) / (n - 1) / n)
    rmse = math.sqrt(sum((r["y"] - r[key]) ** 2 for r in recs) / n)
    return {"n": n, "gain": round(m, 5), "se": round(se, 5), "rmse": round(rmse, 4)}


def prediction_report(recs):
    tune = [r for r in recs if TUNE[0] <= r["season"] <= TUNE[1]]
    rep = [r for r in recs if r["season"] >= REPORT_FROM]
    variants = ("all", "prev_seasons", "this_season", "decay365")
    res = {"tune_games": len(tune), "report_games": len(rep), "A_rmse_tune": score(tune, "A")["rmse"], "A_rmse_report": score(rep, "A")["rmse"],
           "tune": {}, "report": {}}
    best = {}
    for v in variants:
        res["tune"][v] = {k: score(tune, f"{v}_k{k}") for k in KS}
        best[v] = max(KS, key=lambda k: res["tune"][v][k]["gain"])
        res["report"][v] = {"k": best[v], **score(rep, f"{v}_k{best[v]}")}
    top = max(variants, key=lambda v: res["tune"][v][best[v]]["gain"])
    r = res["report"][top]
    res["chosen"] = {"variant": top, "k": best[top], "report_gain": r["gain"], "report_se": r["se"],
                     "improves_by_rule": r["gain"] > 2 * r["se"]}
    bins = [(0, 9), (10, 29), (30, 59), (60, 10 ** 6)]
    res["by_history"] = {f"{lo}-{hi if hi < 10 ** 6 else ''}": score([x for x in rep if lo <= x["n_hist"] <= hi], f"{top}_k{best[top]}")
                         for lo, hi in bins if any(lo <= x["n_hist"] <= hi for x in rep)}
    return res


# ---------------------------------------------------------------- across competitions

def cross(games):
    lg = defaultdict(lambda: [0, 0, 0])
    for g in games:
        if g["season"] >= "2024-25":
            x = lg[g["ref"]]
            x[0] += g["y"]; x[1] += g["exp_ls"]; x[2] += 1
    rows = b.build_rows(b.load())
    base = b.baselines(rows)
    ue, q, mn = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in rows:
        ue[r["ref_id"]].append(r)
        (q if r["comp"] == "QUAL" else mn)[r["ref_id"]].append(r)
    idx = lambda rs: sum(r["pts"] for r in rs) / sum(base[(r["comp"], r["season"])] for r in rs)
    both = [rid for rid in ue if lg[rid][2] >= 10 and len(ue[rid]) >= 6]
    qm = [rid for rid in ue if len(q[rid]) >= 3 and len(mn[rid]) >= 6]
    return {"league_v_uefa": {"min_games": "10 league (2024-25 on), 6 UEFA", **(corr([lg[r][0] / lg[r][1] for r in both], [idx(ue[r]) for r in both]) or {"n": len(both)})},
            "qualifying_v_main": {"min_games": "3 qualifying, 6 main", **(corr([idx(q[r]) for r in qm], [idx(mn[r]) for r in qm]) or {"n": len(qm)})}}


def main(folder):
    games = load_games(folder)
    model = add_expectations(games)
    seasons = sorted({g["season"] for g in games})
    out = {"games": len(games), "referees": len({g["ref"] for g in games}), "seasons": seasons,
           "games_by_season": {s: sum(g["season"] == s for g in games) for s in seasons}, "expected_model": model,
           "season_to_season": season_pairs(games), "split_half": split_half(games),
           "prediction": prediction_report(predict(games)), "across": cross(games)}
    OUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: out[k] for k in ("games", "referees", "games_by_season", "expected_model")}, indent=1))
    for t in THRESHOLDS:
        x = out["season_to_season"][t]
        print(f"season-to-season, {t}+ games in both: {x['pairs']} pairs, {x['referees']} referees")
        for k in METRICS:
            print(f"   {k:7} {x[k]}")
    for t in THRESHOLDS:
        x = out["split_half"][t]
        print(f"split-half, {t}+ games: {x['referee_seasons']} referee-seasons; " + "; ".join(f"{k} {x[k]['pearson'] if x[k] else None}" for k in METRICS))
    print("prediction:", json.dumps(out["prediction"]["chosen"]), "\n report:", json.dumps(out["prediction"]["report"]),
          "\n by history:", json.dumps(out["prediction"]["by_history"]))
    print("across:", json.dumps(out["across"]))


if __name__ == "__main__":
    main(sys.argv[1])
