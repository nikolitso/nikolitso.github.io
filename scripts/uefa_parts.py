"""Cards and Referees: the owner's projection model (9 Dec 2026). Five parts, plain averages, no pull to an average:

  team      cards: each club's own cards and the cards its opponents get, in its earlier UEFA games
  country   the same two averages for every club of the club's league country
  ref       the referee's average card points a game
  ref_same  the referee's average in games with a club from either of the two countries
  stakes    what is at stake: a multiplier for the game's situation (league phase open or with a club whose place is
            settled, single game or first leg, second leg still open or already decided), observed / expected cards in
            earlier games of the same situation

The projection is the weighted average of the first four, times the fifth. A part with fewer than MIN_N earlier games is
left out and its weight goes to the others in proportion, instead of filling the gap with an average game.
The home and away halves follow the clubs' and countries' averages, set to how earlier games split between hosts and
visitors (hosts get fewer cards); this moves cards between the two sides and never changes the total.
Everything is learned from games on earlier dates only.
"""
from collections import defaultdict

PARTS = ("team", "country", "ref", "ref_same")
# chosen on 2025-01-01 to 2026-06-30 (uefa_validate_r5.py): the best weights in steps of 10% with every part at 20% or more
WEIGHTS = {"team": 3, "country": 3, "ref": 2, "ref_same": 2}
MIN_N = {"team": 4, "country": 1, "ref": 3, "ref_same": 4}      # team: 4 games per club, owner, 10 Dec 2026 (was 8)
MIN_STAKES = 30


def situation(g):
    """What is at stake, as a key: leg and first-leg gap come from build_uefa_referees.tie_detail, settled clubs from
    uefa_stakes. None for a second leg whose first leg is still to be played."""
    if g.get("leg") == "waiting":
        return None
    if g.get("stk") is not None:
        return "league, a club settled" if g["stk"] else "league, both racing"
    if g.get("leg") == 2 and g.get("gd") is not None:
        return "second leg, open" if abs(g["gd"]) <= 2 else "second leg, decided"
    return "first leg or single game"


class Parts:
    def __init__(self):
        z = lambda: [0.0, 0.0, 0]                  # own cards, opponents' cards, games
        self.team, self.ctry = defaultdict(z), defaultdict(z)
        self.ref = defaultdict(lambda: [0.0, 0])
        self.ref_ctry = defaultdict(dict)          # (ref, country) -> {match id: card points}
        self.stk = defaultdict(lambda: [0.0, 0.0, 0])
        self.yc = self.rc = 0
        self.split = [0.0, 0.0, 0.0, 0.0]          # home and away cards, observed then expected
        self.all = [0.0, 0]                        # only for a game none of the parts can say anything about

    @staticmethod
    def sides(a, b):
        """(home, away) expectation: a side's own cards averaged with the cards its opponent's opponents get."""
        return (a[0] / a[2] + b[1] / b[2]) / 2, (b[0] / b[2] + a[1] / a[2]) / 2

    def parts(self, g):
        """{part: (value, games behind it)}; team and country also give the home and away halves under "_sides"."""
        out, halves = {}, {}
        for name, t, ks in (("team", self.team, (g["home"], g["away"])), ("country", self.ctry, (g["hc"], g["ac"]))):
            a, b = (t[k] if k in t else [0, 0, 0] for k in ks)
            n = min(a[2], b[2])
            if n:
                h, w = self.sides(a, b)
                out[name], halves[name] = (h + w, n), (h, w)
        r = self.ref.get(g["ref"])
        if r:
            out["ref"] = (r[0] / r[1], r[1])
        same = {**self.ref_ctry.get((g["ref"], g["hc"]), {}), **self.ref_ctry.get((g["ref"], g["ac"]), {})}
        if same:
            out["ref_same"] = (sum(same.values()) / len(same), len(same))
        out["_sides"] = halves
        return out

    def factor(self, key):
        o, e, n = self.stk[key] if key in self.stk else (0, 0, 0)
        return o / e if n >= MIN_STAKES and e else 1.0

    def project(self, g, weights=WEIGHTS, min_n=MIN_N, stakes=True):
        """{"mu", "base" (before the stakes), "share" (home part of the total), "parts", "stakes"}"""
        p = self.parts(g)
        base = blend(p, weights, min_n)
        if base is None:
            base = self.all[0] / self.all[1] if self.all[1] else 4.4
        f = self.factor(situation(g)) if stakes else 1.0
        side = [(weights[k], *p["_sides"][k]) for k in ("team", "country") if k in p and p[k][1] >= min_n[k]]
        h, a = sum(w * x for w, x, _ in side), sum(w * x for w, _, x in side)
        o = self.split
        if min(o) > 0:
            h *= o[0] / o[2]
            a *= o[1] / o[3]
        return {"mu": max(base * f, 0.3), "base": base, "share": min(max(h / (h + a), 0.1), 0.9) if h + a else 0.5, "parts": p, "stakes": f,
                "raw": (sum(w * x for w, x, _ in side), sum(w * x for w, _, x in side), sum(w for w, *_ in side))}

    def explain(self, g, p, weights=WEIGHTS, min_n=MIN_N):
        """Every step from the averages to the projection p = project(g), for the game's page. w is the weight each part
        ends up with (0 when it is left out), so that the sum of w x v is the base."""
        use = [k for k in PARTS if k in p["parts"] and p["parts"][k][1] >= min_n[k]]
        tot = sum(weights[k] for k in use)
        out = {"parts": {k: {"v": p["parts"][k][0], "n": p["parts"][k][1], "w": weights[k] / tot if k in use else 0}
                         for k in PARTS if k in p["parts"]}}
        for name, t, ks in (("team", self.team, (g["home"], g["away"])), ("country", self.ctry, (g["hc"], g["ac"]))):
            # [cards it gets, cards its opponents get, games] a side
            out[name] = [[t[k][0] / t[k][2], t[k][1] / t[k][2], t[k][2]] if k in t else None for k in ks]
        h, a, w = p["raw"]
        o = self.split
        out["sides"] = [h / w, a / w] if w else None
        out["venue"] = [o[0] / o[2], o[1] / o[3]] if min(o) > 0 else [1, 1]
        out.update(base=p["base"], situation=situation(g), stakes=p["stakes"], mu=p["mu"], home=p["mu"] * p["share"], away=p["mu"] * (1 - p["share"]),
                   countries=[g["hc"], g["ac"]])
        return out

    def learn(self, g, p):
        base, (h, a, w) = p["base"], p["raw"]
        if w:
            for i, x in enumerate((g["hp"], g["ap"], h / w, a / w)):
                self.split[i] += x
        self.all[0] += g["y"]; self.all[1] += 1
        for t, o, pts, opp in ((g["home"], g["hc"], g["hp"], g["ap"]), (g["away"], g["ac"], g["ap"], g["hp"])):
            for a in (self.team[t], self.ctry[o]):
                a[0] += pts; a[1] += opp; a[2] += 1
        r = self.ref[g["ref"]]; r[0] += g["y"]; r[1] += 1
        for c in {g["hc"], g["ac"]}:
            self.ref_ctry[(g["ref"], c)][g["id"]] = g["y"]
        if base:
            s = self.stk[situation(g)]; s[0] += g["y"]; s[1] += base; s[2] += 1
        self.yc += g["yc"]; self.rc += g["rc"]


def blend(parts, weights, min_n):
    """The weighted average of the parts that have min_n games behind them (None when none has)."""
    use = [(weights[k], parts[k][0]) for k in PARTS if k in parts and parts[k][1] >= min_n[k] and weights[k] > 0]
    w = sum(x for x, _ in use)
    return sum(x * v for x, v in use) / w if w else None


def walk(gs, weights=WEIGHTS, min_n=MIN_N, stakes=True):
    """(state after every game, {id: (mu, red share, home share)}): each game projected from earlier dates only."""
    st, out, i = Parts(), {}, 0
    while i < len(gs):
        j = i
        while j < len(gs) and gs[j]["date"] == gs[i]["date"]:
            j += 1
        day = [(g, st.project(g, weights, min_n, stakes)) for g in gs[i:j]]
        for g, p in day:
            out[g["id"]] = (p["mu"], st.rc / st.yc if st.yc else 0.05, p["share"])
        for g, p in day:
            st.learn(g, p)
        i = j
    return st, out
