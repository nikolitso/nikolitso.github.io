"""CR-08: score the archived pre-match card predictions on games played after they were made (16 Dec 2026).

The private archive (BettingSignal, card-odds branch, forecasts/*.jsonl) holds every pre-match prediction the refresh
made: the model's expected card points and its chances of over 3.5, 4.5 and 5.5, appended whenever they changed. This
script takes, for every game since played, each model's FIRST row and its LAST row before kick-off, and scores them on
the site's own card points (yellow 1, red 2). Two model families are scored: the published five-part model ("parts",
since 9 Dec) and the model it replaced ("m3c-r2", archived since 28 Nov).

The market side is the site's own record of the total-cards prices it read (_uefa/cr08_market.json): for each game the
first prices read (opening) and the latest read so far (closing once the game has started; only reads before kick-off
are used). The record is seeded once from the history of _uefa/card_lines_upcoming.json (--seed, needs the full git
history) and then extended by every run from the current file, because the refresh workflow checks out one commit only. The market's expected card points are the
mean that best reproduces its margin-free over chances (uefa_card_lines.implied_mean).

Only aggregates are written (_uefa/cr08.json, _uefa/CR08.md); no book is named.

    python scripts/uefa_cr08.py <archive folder> [--seed]
"""
import datetime as dt
import json
import math
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import uefa_validate as v  # noqa: E402
from build_uefa_referees import value_band  # noqa: E402  the Live test's own value rule
from uefa_card_lines import implied_mean, market_chance, points_dist  # noqa: E402

PRICES = "_uefa/card_lines_upcoming.json"
Q = 0.066           # reds per yellow, as in the published chances
LINES = ("3.5", "4.5", "5.5")


def ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def family(model):
    return "parts" if model.startswith("parts") else "old" if model.startswith("m3c") else None


def archive(folder):
    rows = []
    for f in sorted(Path(folder, "forecasts").glob("*.jsonl")):
        rows += [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    out = defaultdict(lambda: defaultdict(list))         # match -> family -> rows before kick-off, oldest first
    for r in rows:
        fam = family(r.get("model", ""))
        if fam and ts(r["predicted_utc"]) < ts(r["kickoff_utc"]):
            out[r["match_id"]][fam].append(r)
    for m in out.values():
        for fam in m:
            m[fam].sort(key=lambda r: r["predicted_utc"])
    return out


MARKET = ROOT / "_uefa" / "cr08_market.json"


def add_prices(rec, d, kickoffs):
    """Fold one version of the prices file into the record: opening = first read, close = latest read before kick-off."""
    for mid, pr in (d or {}).items():
        if not (isinstance(pr, dict) and pr.get("lines") and pr.get("read")):
            continue
        ko = kickoffs.get(mid)
        if ko and ts(pr["read"]) >= ko:
            continue
        r = rec.setdefault(mid, {"open": [pr["read"], pr["lines"]], "close": [pr["read"], pr["lines"]]})
        if pr.get("settlement"):
            r["settlement"] = pr["settlement"]      # the latest word on the book's counting rule for this game
        if pr["read"] < r["open"][0]:
            r["open"] = [pr["read"], pr["lines"]]
        if pr["read"] > r["close"][0]:
            r["close"] = [pr["read"], pr["lines"]]


def market_record(kickoffs, seed=False):
    rec = {} if seed else (json.loads(MARKET.read_text(encoding="utf-8")) if MARKET.exists() else {})
    if seed:
        shas = subprocess.run(["git", "log", "--reverse", "--format=%H", "--", PRICES], cwd=ROOT, capture_output=True,
                              text=True, check=True).stdout.split()
        for sha in shas:
            txt = subprocess.run(["git", "show", f"{sha}:{PRICES}"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout
            try:
                add_prices(rec, json.loads(txt), kickoffs)
            except ValueError:
                continue
    try:
        add_prices(rec, json.loads((ROOT / PRICES).read_text(encoding="utf-8")), kickoffs)
    except (OSError, ValueError):
        pass
    MARKET.write_text(json.dumps(rec, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    return rec


def p_over(row, line):
    """The archived chance of over the line when the row has it; otherwise from the row's own mean and red share."""
    if line in row.get("p_over", {}):
        return row["p_over"][line]
    return sum(points_dist(row["mu"], row.get("q", Q))[int(float(line) + .5):])


def even_line(lines):
    return min(lines.items(), key=lambda x: abs(1 / x[1][0] - 1 / x[1][1])) if lines else None


def stats(errs):
    n = len(errs)
    if not n:
        return {"n": 0}
    mean = sum(errs) / n
    rmse = math.sqrt(sum(e * e for e in errs) / n)
    sd = math.sqrt(sum((e - mean) ** 2 for e in errs) / (n - 1)) if n > 1 else 0
    return {"n": n, "bias": round(mean, 3), "bias_se": round(sd / math.sqrt(n), 3), "rmse": round(rmse, 3),
            "mae": round(sum(abs(e) for e in errs) / n, 3)}


def brier(pairs):
    return round(sum((p - y) ** 2 for p, y in pairs) / len(pairs), 4) if pairs else None


def logloss(pairs):
    eps = 1e-6
    return round(-sum(math.log(max(eps, p if y else 1 - p)) for p, y in pairs) / len(pairs), 4) if pairs else None


def bets(picks):
    """Flat stakes: ROI and its standard error."""
    if not picks:
        return {"n": 0}
    prof = [(o - 1) if won else -1.0 for o, won in picks]
    n = len(prof)
    mean = sum(prof) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in prof) / (n - 1)) if n > 1 else 0
    return {"n": n, "won": sum(1 for _, w in picks if w), "roi": round(mean, 4), "roi_se": round(sd / math.sqrt(n), 4)}


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    arch = archive(sys.argv[1])
    played = {g["id"]: g for g in v.games()}
    kickoffs = {mid: ts(next(iter(f.values()))[-1]["kickoff_utc"]) for mid, f in arch.items()}
    mkt = market_record(kickoffs, seed="--seed" in sys.argv)
    games = []
    for mid, fams in arch.items():
        g = played.get(mid)
        if not g:
            continue
        any_row = next(iter(fams.values()))[-1]
        ko = ts(any_row["kickoff_utc"])
        rec = {"id": mid, "ko": any_row["kickoff_utc"], "comp": any_row["comp"], "y": g["y"]}
        for fam, rs in fams.items():
            rec[fam] = {"first": rs[0], "last": rs[-1], "ref": bool(rs[-1].get("ref_id"))}
        m = mkt.get(mid)
        # prices whose counting rule is known to differ from the site's are left out, as on the Projections page
        if m and m.get("settlement") != "differs" and ts(m["close"][0]) < ko:
            rec["open"], rec["close"] = m["open"][1], m["close"][1]
        games.append(rec)
    games.sort(key=lambda r: r["ko"])

    res = {"made": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "games": len(games),
           "first_ko": games[0]["ko"] if games else None, "last_ko": games[-1]["ko"] if games else None}

    # 1. each family on every game it predicted (first and last pre-kick-off row)
    for fam in ("parts", "old"):
        for which in ("first", "last"):
            gs = [r for r in games if fam in r]
            res[f"{fam}_{which}"] = {
                **stats([r[fam][which]["mu"] - r["y"] for r in gs]),
                **{f"brier_{ln}": brier([(r[fam][which]["p_over"][ln], r["y"] > float(ln)) for r in gs if ln in r[fam][which]["p_over"]]) for ln in LINES}}

    # 2. head to head on the games all four have: parts last, old last, market opening, market closing
    common = [r for r in games if "parts" in r and "old" in r and "open" in r]
    h2h = {}
    for name, mu_of in (("parts", lambda r: r["parts"]["last"]["mu"]), ("old", lambda r: r["old"]["last"]["mu"]),
                        ("market_open", lambda r: implied_mean(r["open"], Q)), ("market_close", lambda r: implied_mean(r["close"], Q))):
        h2h[name] = stats([mu_of(r) - r["y"] for r in common])
    # chances at the closing even line: model chance v the market's margin-free chance
    pairs = defaultdict(list)
    for r in common:
        ln, (o, u) = even_line(r["close"])
        y = r["y"] > float(ln)
        pairs["parts"].append((p_over(r["parts"]["last"], ln), y))
        pairs["old"].append((p_over(r["old"]["last"], ln), y))
        pairs["market_close"].append((market_chance(o, u), y))
        ol = r["open"].get(ln)
        if ol:
            pairs["market_open_same_line"].append((market_chance(*ol), y))
    for k, ps in pairs.items():
        h2h[k] = {**(h2h.get(k) or {}), "even_line_n": len(ps), "even_line_brier": brier(ps), "even_line_logloss": logloss(ps),
                  "even_line_over_rate": round(sum(y for _, y in ps) / len(ps), 3), "even_line_mean_p": round(sum(p for p, _ in ps) / len(ps), 3)}
    # paired differences against the market's closing figures (negative = the model closer); se of the mean difference
    def paired(d):
        n = len(d)
        if not n:
            return {"n": 0}
        m = sum(d) / n
        sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1)) if n > 1 else 0
        return {"mean": round(m, 4), "se": round(sd / math.sqrt(n), 4)}
    se_close = [(implied_mean(r["close"], Q) - r["y"]) ** 2 for r in common]
    for name in ("parts", "old"):
        h2h[name]["sq_err_minus_market_close"] = paired([(r[name]["last"]["mu"] - r["y"]) ** 2 - c for r, c in zip(common, se_close)])
        h2h[name]["brier_minus_market_close"] = paired([(p - y) ** 2 - (q - y) ** 2 for (p, y), (q, _) in zip(pairs[name], pairs["market_close"])])
    res["head_to_head"] = {"n": len(common), **h2h}

    # 3. calibration of the published model's last pre-kick-off chance of over 4.5
    bins = defaultdict(lambda: [0, 0, 0.0])
    for r in games:
        if "parts" in r:
            p = r["parts"]["last"]["p_over"]["4.5"]
            b = min(int(p * 10), 9)
            bins[b][0] += 1
            bins[b][1] += r["y"] > 4.5
            bins[b][2] += p
    res["calibration_parts_4.5"] = [{"band": f"{b * 10}-{b * 10 + 9}%", "n": n, "mean_p": round(s / n, 3), "over_rate": round(k / n, 3)}
                                    for b, (n, k, s) in sorted(bins.items())]

    # 4. the Live test's value rule replayed on every priced game with a referee named: the published model's last
    #    pre-kick-off chance at the even closing line, bet at the opening price of that line and at the closing price
    for when in ("open", "close"):
        picks = []
        for r in games:
            if "parts" not in r or "close" not in r or not r["parts"]["ref"]:
                continue
            ln, _ = even_line(r["close"])
            pr = r[when].get(ln)
            if not pr:
                continue
            p = p_over(r["parts"]["last"], ln)
            y = r["y"]
            if y == float(ln):
                continue
            for side, chance, odds, won in (("over", p, pr[0], y > float(ln)), ("under", 1 - p, pr[1], y < float(ln))):
                if value_band(chance * odds - 1) is not None:
                    picks.append((odds, won))
        res[f"value_rule_{when}"] = bets(picks)

    by_comp = defaultdict(list)
    for r in games:
        if "parts" in r:
            by_comp[r["comp"]].append(r["parts"]["last"]["mu"] - r["y"])
    res["parts_last_by_comp"] = {c: stats(e) for c, e in sorted(by_comp.items())}

    out = ROOT / "_uefa" / "cr08.json"
    out.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
