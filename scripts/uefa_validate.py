"""Cards and Referees, CR-07: rolling chronological validation of match card-total predictions (28 Nov 2026).

Every game is predicted from games played BEFORE its date only (the training set grows date by date). Hyperparameters
(how hard team and referee records are pulled to the average, the GLM penalty) are chosen on a validation window
(2025-01-01 to 2025-06-30) and then frozen; the test window is every game from 2025-07-01 on. Nothing from the test
window is used to choose anything.

Models (cards: yellow 1, red 2, as on the site):
  M0  competition average: the mean card total of earlier games in the same competition (qualifying of each
      competition apart from its main draw)
  M1  + match balance and venue: each side's expected cards from earlier games of that competition, by home/away and
      favourite/underdog (favourite from the closing 1X2 odds, Elo where there are none)
  M2  + teams: each side's expected cards times its own card-receiving factor and its opponent's card-drawing factor,
      both pulled toward 1 by k_team average games
  M3  + referee: M2 times the referee's factor, pulled toward 1 by k_ref average games  (the full additive model)
  M1R M1 + referee, no teams (how much the referee adds on its own)
  GLM Poisson regression (log link, L2 penalty) on competition, balance band, home club, away club and referee,
      refitted at the start of every month on all earlier games

Predictive distribution for the log score, the over/under Brier scores and the interval coverage: cards = Y + 2R,
Y yellows and R reds independent Poisson (or negative-binomial yellows, "NB"), with the red share and the NB
dispersion estimated from earlier games only.

Leakage notes: the balance band uses CLOSING odds, so these are kick-off predictions (fine for research on closing
markets, not for predictions made days earlier); the referee is used as appointed, which is known 2-3 days before
kick-off; no future game enters any average (asserted).

    python scripts/uefa_validate.py         # writes _uefa/validation.json and prints the tables
"""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_uefa_referees as b  # noqa: E402

VAL = ("2025-01-01", "2025-06-30")
TEST_FROM = "2025-07-01"
LINES = (3.5, 4.5, 5.5)
MAXN = 30


def games():
    rows = b.build_rows(b.load())
    out = []
    for r in rows:
        comp = r["comp"] if r["comp"] != "QUAL" else "Q" + r["comp_from"]
        out.append({"id": r["id"], "date": r["date"], "comp": comp, "season": r["season"], "y": r["pts"], "yc": r["yc"],
                    "rc": r["rc"], "hp": r["hp"], "ap": r["ap"], "ref": r["ref_id"], "band": r["band"],
                    "fav": r["fav"], "home": r["sides"]["h"]["id"], "away": r["sides"]["a"]["id"],
                    "stage": "qualifying" if r["comp"] == "QUAL" else ("league phase" if (r["stage_code"] or 0) < 8 else "knockout")})
    return sorted(out, key=lambda g: (g["date"], g["id"]))


# ------------------------------------------------------------------ distributions

def pois(lam, n=MAXN):
    p = [math.exp(-lam)]
    for k in range(1, n + 1):
        p.append(p[-1] * lam / k)
    return p


def negbin(mean, size, n=MAXN):
    if size is None or size <= 0 or size > 1e6:
        return pois(mean, n)
    p0 = size / (size + mean)
    out = [p0 ** size]
    for k in range(1, n + 1):
        out.append(out[-1] * (k - 1 + size) / k * (1 - p0))
    return out


def points_dist(mu, q, size=None):
    """P(cards = n), cards = Y + 2R, E = mu, reds per yellow q."""
    ly = mu / (1 + 2 * q)
    py, pr = negbin(ly, size), pois(q * ly)
    out = [0.0] * (MAXN + 1)
    for y, a in enumerate(py):
        for r, c in enumerate(pr):
            if y + 2 * r <= MAXN:
                out[y + 2 * r] += a * c
    s = sum(out)
    return [x / s for x in out]


# ------------------------------------------------------------------ the additive model, rolling

class State:
    """Everything learned from earlier games."""

    def __init__(self):
        self.comp = defaultdict(lambda: [0.0, 0])                  # comp -> [cards, games]
        self.side = defaultdict(lambda: [0.0, 0])                  # (comp, venue, fav) -> [side cards, sides]
        self.recv = defaultdict(lambda: [0.0, 0.0, 0])             # team -> [observed, expected(M1), games]
        self.drawn = defaultdict(lambda: [0.0, 0.0, 0])            # team -> [opp observed, opp expected, games]
        self.refs = defaultdict(lambda: [0.0, 0.0, 0])             # ref -> [observed, expected(M2), games]
        self.yc = self.rc = 0
        self.resid = []                                             # (y, mu M3) for the NB dispersion
        self.all = [0.0, 0]
        self.band = defaultdict(lambda: [0.0, 0.0, 0])            # band -> [observed, M0 expected, games]

    def decay(self, f):
        """Down-weight everything learned so far by f (recency weighting, round 2)."""
        for table in (self.comp, self.side, self.recv, self.drawn, self.refs, self.band):
            for a in table.values():
                for i in range(len(a)):
                    a[i] *= f
        self.all = [self.all[0] * f, self.all[1] * f]
        self.yc *= f
        self.rc *= f

    def comp_mean(self, c):
        a = self.comp[c]
        if a[1] >= 10:
            return a[0] / a[1]
        return self.all[0] / self.all[1] if self.all[1] else 4.4

    def side_mean(self, c, venue, fav):
        a = self.side[(c, venue, fav)]
        if a[1] >= 10:
            return a[0] / a[1]
        return self.comp_mean(c) / 2

    @staticmethod
    def factor(a, k):
        o, e, n = a
        if not n or not e:
            return 1.0
        ebar = e / n
        return (o + k * ebar) / (e + k * ebar)

    @staticmethod
    def factor_with_prior(a, k, prior):
        """factor() pulled toward prior instead of 1 (round 4: the club's country as the starting point)."""
        o, e, n = a
        if not n or not e:
            return prior
        ebar = e / n
        return (o + k * ebar * prior) / (e + k * ebar)

    def predict(self, g, k_team, k_ref):
        c = g["comp"]
        m0 = self.comp_mean(c)
        hf, af = (g["fav"] == "h"), (g["fav"] == "a")
        # sides by venue and role; the match-balance band scales the total (one favourite and one underdog per game,
        # so the role split alone cannot move the total)
        bf = self.band_factor(g["band"])
        eh, ea = self.side_mean(c, "h", hf) * bf, self.side_mean(c, "a", af) * bf
        m1 = eh + ea
        th = eh * self.factor(self.recv[g["home"]], k_team) * self.factor(self.drawn[g["away"]], k_team)
        ta = ea * self.factor(self.recv[g["away"]], k_team) * self.factor(self.drawn[g["home"]], k_team)
        m2 = th + ta
        fr = self.factor(self.refs[g["ref"]], k_ref)
        return {"M0": m0, "M1": m1, "M2": m2, "M3": m2 * fr, "M1R": m1 * fr, "_eh": eh, "_ea": ea, "_m2": m2, "_m0": m0, "_th": th, "_ta": ta}

    def band_factor(self, band):
        a = self.band[band]
        return a[0] / a[1] if a[2] >= 30 and a[1] else 1.0

    def learn(self, g, p):
        c = g["comp"]
        self.comp[c][0] += g["y"]; self.comp[c][1] += 1
        self.all[0] += g["y"]; self.all[1] += 1
        for venue, pts, team, opp, e in (("h", g["hp"], g["home"], g["away"], p["_eh"]), ("a", g["ap"], g["away"], g["home"], p["_ea"])):
            s = self.side[(c, venue, g["fav"] == venue)]
            s[0] += pts; s[1] += 1
            r = self.recv[team]; r[0] += pts; r[1] += e; r[2] += 1
            d = self.drawn[opp]; d[0] += pts; d[1] += e; d[2] += 1
        f = self.refs[g["ref"]]; f[0] += g["y"]; f[1] += p["_m2"]; f[2] += 1
        bd = self.band[g["band"]]; bd[0] += g["y"]; bd[1] += p["_m0"]; bd[2] += 1
        self.yc += g["yc"]; self.rc += g["rc"]


def run_additive(gs, k_team, k_ref, half_life=None, lam=1.0):
    """Predictions for every game from strictly earlier dates. Round 2 options: half_life (days) weights recent games
    more; lam pulls each prediction toward the competition average (lam 1 = no pull), for over-confident spreads."""
    import datetime as _dt
    st, out, i, last = State(), {}, 0, None
    while i < len(gs):
        d = _dt.date.fromisoformat(gs[i]["date"])
        if half_life and last is not None:
            st.decay(0.5 ** ((d - last).days / half_life))
        last = d
        j = i
        while j < len(gs) and gs[j]["date"] == gs[i]["date"]:
            j += 1
        day = gs[i:j]
        preds = []
        for g in day:
            p = st.predict(g, k_team, k_ref)
            p["_q"] = st.rc / st.yc if st.yc else 0.05
            p["_ref_n"] = st.refs[g["ref"]][2]
            for k in ("M2", "M3"):
                p[k + "c"] = p["_m0"] + lam * (p[k] - p["_m0"])
            out[g["id"]] = p
            preds.append((g, p))
        for g, p in preds:                       # learn only after the whole day is predicted
            st.learn(g, p)
        i = j
    return out


# ------------------------------------------------------------------ GLM, refitted monthly

def run_glm(gs, alpha):
    from scipy import sparse
    from sklearn.linear_model import PoissonRegressor
    vocab = {}

    def feats(g):
        # a club's effect on the total whichever end it plays at (both clubs share one set of columns)
        return [f"c:{g['comp']}", f"b:{g['band']}", f"t:{g['home']}", f"t:{g['away']}", f"r:{g['ref']}"]

    for g in gs:
        for k in feats(g):
            vocab.setdefault(k, len(vocab))

    def X(sub):
        rows, cols = [], []
        for i, g in enumerate(sub):
            for k in feats(g):
                rows.append(i); cols.append(vocab[k])
        return sparse.csr_matrix(([1.0] * len(rows), (rows, cols)), shape=(len(sub), len(vocab)))

    out, model, month = {}, None, None
    for idx, g in enumerate(gs):
        m = g["date"][:7]
        if m != month:
            month = m
            train = [x for x in gs if x["date"] < g["date"]]
            assert all(x["date"] < g["date"] for x in train)
            model = PoissonRegressor(alpha=alpha, max_iter=300).fit(X(train), [x["y"] for x in train]) if len(train) >= 200 else None
        if model is not None:
            out[g["id"]] = float(model.predict(X([g]))[0])
    return out


# ------------------------------------------------------------------ scoring

def score(gs, preds, name, q_of, size=None):
    xs = [(g, preds[g["id"]]) for g in gs if g["id"] in preds]
    n = len(xs)
    if not n:
        return None
    err = [p - g["y"] for g, p in xs]
    mae = sum(abs(e) for e in err) / n
    rmse = math.sqrt(sum(e * e for e in err) / n)
    bias = sum(err) / n
    ll, brier, cover80 = 0.0, {ln: 0.0 for ln in LINES}, 0
    calib = defaultdict(lambda: [0, 0.0, 0])
    for g, p in xs:
        d = points_dist(p, q_of(g), size)
        ll += math.log(max(d[min(g["y"], MAXN)], 1e-12))
        for ln in LINES:
            po = sum(d[k] for k in range(int(ln + .5), MAXN + 1))
            brier[ln] += (po - (g["y"] > ln)) ** 2
            if ln == 4.5:
                bucket = min(int(po * 10), 9)
                calib[bucket][0] += 1; calib[bucket][1] += po; calib[bucket][2] += g["y"] > ln
        cdf, lo, hi = 0.0, None, None
        for k, v in enumerate(d):
            cdf += v
            if lo is None and cdf >= .1:
                lo = k
            if hi is None and cdf >= .9:
                hi = k
        cover80 += lo <= g["y"] <= hi
    return {"model": name, "n": n, "mae": mae, "rmse": rmse, "bias": bias, "log_score": ll / n,
            "brier": {str(k): v / n for k, v in brier.items()}, "cover80": cover80 / n,
            "calib45": {f"{k / 10:.1f}-{(k + 1) / 10:.1f}": [c[0], c[1] / c[0], c[2] / c[0]] for k, c in sorted(calib.items()) if c[0]}}


def r2(s, base):
    return 1 - s["rmse"] ** 2 / base["rmse"] ** 2


def main():
    gs = games()
    val = [g for g in gs if VAL[0] <= g["date"] <= VAL[1]]
    test = [g for g in gs if g["date"] >= TEST_FROM]
    print(f"{len(gs)} games; validation {len(val)} ({VAL[0]} to {VAL[1]}); test {len(test)} (from {TEST_FROM})")

    # tune k_team, k_ref on the validation window (RMSE of M3), then freeze
    grid = (5, 10, 20, 40, 80)
    best = None
    for kt in grid:
        for kr in grid:
            p = run_additive(gs, kt, kr)
            e = math.sqrt(sum((p[g["id"]]["M3"] - g["y"]) ** 2 for g in val) / len(val))
            if best is None or e < best[0]:
                best = (e, kt, kr)
    _, KT, KR = best
    print(f"tuned on validation: k_team={KT}, k_ref={KR}")
    add = run_additive(gs, KT, KR)
    q = lambda g: add[g["id"]]["_q"]
    # NB dispersion of yellows from the validation window only
    ly = [(g["yc"], add[g["id"]]["M3"] / (1 + 2 * add[g["id"]]["_q"])) for g in val]
    m = sum(x for _, x in ly) / len(ly)
    v = sum((y - x) ** 2 for y, x in ly) / len(ly)
    size = m * m / (v - m) if v > m else None
    print(f"yellow over-dispersion on validation: variance {v:.2f} v mean {m:.2f} -> NB size {size if size else 'none (Poisson)'}")
    alphas = (0.1, 0.3, 1.0, 3.0)
    glm_best = min(((math.sqrt(sum((pg[g["id"]] - g["y"]) ** 2 for g in val if g["id"] in pg) / len(val)), a, pg)
                    for a in alphas for pg in [run_glm(gs, a / 100)]), key=lambda x: x[0])
    _, ALPHA, glm = glm_best
    print(f"GLM penalty tuned on validation: alpha={ALPHA / 100}")

    def table(sub, label):
        preds = {k: {g["id"]: add[g["id"]][k] for g in sub} for k in ("M0", "M1", "M2", "M3", "M1R")}
        preds["GLM"] = {g["id"]: glm[g["id"]] for g in sub if g["id"] in glm}
        res = [score(sub, preds[k], k, q) for k in preds]
        res.append(score(sub, preds["M3"], "M3 NB", q, size))
        base = res[0]
        print(f"\n{label}: {len(sub)} games")
        print(f"{'model':7s} {'MAE':>6s} {'RMSE':>6s} {'bias':>6s} {'R2':>6s} {'logS':>7s} {'B3.5':>6s} {'B4.5':>6s} {'B5.5':>6s} {'cov80':>6s}")
        for s in res:
            print(f"{s['model']:7s} {s['mae']:6.3f} {s['rmse']:6.3f} {s['bias']:+6.3f} {100 * r2(s, base):5.1f}% {s['log_score']:7.4f} "
                  f"{s['brier']['3.5']:6.4f} {s['brier']['4.5']:6.4f} {s['brier']['5.5']:6.4f} {100 * s['cover80']:5.1f}%")
        return res

    report = {"tuned": {"k_team": KT, "k_ref": KR, "glm_alpha": ALPHA / 100, "nb_size": size},
              "windows": {"validation": VAL, "test_from": TEST_FROM}, "test": table(test, "TEST (all)")}
    for key, f in (("by_stage", lambda g: g["stage"]), ("by_season", lambda g: g["season"]),
                   ("by_ref_games", lambda g: "0" if add[g["id"]]["_ref_n"] == 0 else "1-4" if add[g["id"]]["_ref_n"] < 5 else "5-9" if add[g["id"]]["_ref_n"] < 10 else "10+")):
        report[key] = {}
        for val_ in sorted({f(g) for g in test}):
            sub = [g for g in test if f(g) == val_]
            report[key][val_] = table(sub, f"test, {key[3:]} = {val_}")
    print("\nsensitivity on test (reported, NOT used to choose): M3 RMSE and log score by k_ref, k_team fixed")
    report["sensitivity_k_ref"] = {}
    for kr in (5, 20, 80, 10 ** 9):
        pk = run_additive(gs, KT, kr)
        s_ = score(test, {g["id"]: pk[g["id"]]["M3"] for g in test}, f"k_ref={kr}", lambda g: pk[g["id"]]["_q"])
        report["sensitivity_k_ref"][str(kr)] = s_
        print(f"  k_ref={'none (no referee)' if kr == 10 ** 9 else kr}: RMSE {s_['rmse']:.3f}  log score {s_['log_score']:.4f}  bias {s_['bias']:+.3f}")
    m3 = report["test"][3]
    print("\ncalibration of P(over 4.5), M3, test: bucket -> games, mean predicted, observed")
    for k, (n, pp, ob) in m3["calib45"].items():
        print(f"  {k}: {n:4d}  {pp:.2f}  {ob:.2f}")
    (ROOT / "_uefa" / "validation.json").write_text(json.dumps(report, indent=1), encoding="utf-8", newline="\n")


# ------------------------------------------------------------------ round 2 (28 Nov 2026)
# Round 1's test window (from 1 Jul 2025) has been looked at, so round 2 tunes on everything up to 30 Jun 2026 and
# reports on the 2026-27 season (seen in round 1's per-season breakdown: not a clean test). The clean test is prospective:
# the pre-match predictions saved from now on (scripts/uefa_forecast.py), scored once the games are played.
TUNE2 = ("2025-01-01", "2026-06-30")
REPORT2_FROM = "2026-07-01"


def round2():
    gs = games()
    tune = [g for g in gs if TUNE2[0] <= g["date"] <= TUNE2[1]]
    rep_ = [g for g in gs if g["date"] >= REPORT2_FROM]
    print(f"round 2: tune on {len(tune)} games ({TUNE2[0]} to {TUNE2[1]}), report on {len(rep_)} (from {REPORT2_FROM})")
    rmse = lambda p, sub, k: math.sqrt(sum((p[g["id"]][k] - g["y"]) ** 2 for g in sub) / len(sub))
    best = None
    for hl in (None, 730, 365, 180):
        for kt in (20, 40, 80, 160):
            for kr in (20, 80, 10 ** 9):
                p = run_additive(gs, kt, kr, hl)
                e = rmse(p, tune, "M3")
                if best is None or e < best[0]:
                    best = (e, hl, kt, kr)
    _, HL, KT, KR = best
    print(f"tuned: half-life {HL} days, k_team {KT}, k_ref {'none' if KR == 10 ** 9 else KR}")
    # the pull toward the competition average, by log score on the tuning window
    best_l = None
    for lam in (0.4, 0.6, 0.8, 1.0):
        p = run_additive(gs, KT, KR, HL, lam)
        s_ = score(tune, {g["id"]: p[g["id"]]["M3c"] for g in tune}, "M3c", lambda g: p[g["id"]]["_q"])
        if best_l is None or s_["log_score"] > best_l[0]:
            best_l = (s_["log_score"], lam)
    LAM = best_l[1]
    print(f"tuned: pull to the competition average lam = {LAM}")
    p2 = run_additive(gs, KT, KR, HL, LAM)
    p1 = run_additive(gs, 80, 5)            # round 1's frozen settings, for comparison
    q2, q1 = (lambda g: p2[g["id"]]["_q"]), (lambda g: p1[g["id"]]["_q"])
    rows = [score(rep_, {g["id"]: p1[g["id"]]["M0"] for g in rep_}, "M0 competition average", q1),
            score(rep_, {g["id"]: p1[g["id"]]["M2"] for g in rep_}, "M2 teams, round 1", q1),
            score(rep_, {g["id"]: p1[g["id"]]["M3"] for g in rep_}, "M3 + referee, round 1", q1),
            score(rep_, {g["id"]: p2[g["id"]]["M2"] for g in rep_}, "M2 teams, round 2 weights", q2),
            score(rep_, {g["id"]: p2[g["id"]]["M3"] for g in rep_}, "M3 + referee, round 2 weights", q2),
            score(rep_, {g["id"]: p2[g["id"]]["M3c"] for g in rep_}, "M3 round 2, recalibrated", q2)]
    base = rows[0]
    print(f"\nreport window: {len(rep_)} games")
    for s_ in rows:
        print(f"  {s_['model']:32s} MAE {s_['mae']:.3f} RMSE {s_['rmse']:.3f} bias {s_['bias']:+.3f} R2 {100 * r2(s_, base):5.1f}% "
              f"logS {s_['log_score']:.4f} B4.5 {s_['brier']['4.5']:.4f} cov80 {100 * s_['cover80']:.1f}%")
    print("  calibration P(over 4.5), round 2 recalibrated: bucket games predicted observed")
    for k, (n, pp, ob) in rows[-1]["calib45"].items():
        print(f"    {k}: {n:4d} {pp:.2f} {ob:.2f}")
    out = {"tuned": {"half_life_days": HL, "k_team": KT, "k_ref": None if KR == 10 ** 9 else KR, "lam": LAM},
           "windows": {"tune": TUNE2, "report_from": REPORT2_FROM}, "report": rows}
    (ROOT / "_uefa" / "validation_round2.json").write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    round2() if "--round2" in sys.argv else main()
