---
published: false
---

# Football Outrights Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A live `/football/outrights/` page that rates European league teams from their match prices, simulates the rest of each season from the current table, and compares each team's chance of winning the league with the bookmakers' winner outright prices.

**Architecture:** A Python pipeline in the private repo nikolitso/BettingSignal, folder `outrights/` (local clone `E:\BettingSignal`), run every 3 hours by a site workflow through the shared `.github/actions/pipeline` action; it fetches games, match prices and winner prices from the odds feed, fits per-league Poisson attack/defence ratings to the market's implied goals, simulates 10,000 seasons, logs outright prices per completed round and writes `football/outrights/data.js`. A hand-written `football/outrights/index.html` renders it.

**Tech Stack:** Python 3.14, numpy, scipy, pytest; static HTML/JS on GitHub Pages; GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-11-football-outrights-design.md` (read it first).

## Global Constraints

- Market: league winner only. Leagues: European top + second divisions, champion decided by the regular table, no split / championship round / title play-off; promotion play-offs after the table are fine.
- Odds feed geo `GB` (`geoIpSubdivisionCode=GBENG` for the winner query); a price needs 2+ books; only `isActive` winner prices count; drop any book named 1xBet.
- Never name the data source or any bookmaker on the page, in `data.js`, or in site commit messages. Write "market price" (average of books) and "best price".
- One model chance per team everywhere (no second number). Greek time for every time shown. No units, no dates in page text, no half-season splits, no "makes money" (write "makes a profit").
- Won green, lost red: `--win:var(--an-positive); --loss:var(--an-negative)`.
- Opening and closing shown together wherever the live test scores anything.
- Recency half-life 8 games (fixed); 10,000 simulation runs; a league shows once every team has 5+ played games with prices.
- Tables fit ~1200px wide with no sideways scroll.
- Site changes: a fresh worktree from `origin/main`, one PR; check the commit stat for stray deletions; wait for the Codex review before calling the PR ready.
- Stage files by name in the BettingSignal clone (it is shared by other pipelines); commit only `outrights/`.

## Review Focus

1. A postponed game from an earlier round: the round still counts as complete, and the game stays in the remaining fixtures (test in Task 4).
2. Points deductions: the simulation starts from published points, not points counted from results (test in Task 5).
3. Two teams level on points: the order follows the league's tie-break list, including head-to-head where the league uses it (test in Task 5).
4. A team with no winner price from 2+ books: shown with model chance and no edge, excluded from the market's margin-free chances (test in Task 6).
5. A logged opening or closing row is never rewritten by a later run (test in Task 6).

---

### Task 1: Market maths (prices → expected goals)

**Files:**
- Create: `E:\BettingSignal\outrights\market.py`, `E:\BettingSignal\outrights\tests\test_market.py`
- Copy: `E:\BettingSignal\women-football\fsfb.py` → `E:\BettingSignal\outrights\fsfb.py` (unchanged in this task)

**Interfaces:**
- Produces: `devig(prices: list[float]) -> list[float]` (proportional); `poisson_probs(lh: float, la: float, max_goals=15) -> dict` with keys `H, D, A, over25`; `solve_means(h: float, d: float, a: float, over: float, under: float) -> tuple[float, float]`.

- [ ] **Step 1: Write the failing tests**

```python
def test_devig_sums_to_one():
    p = devig([2.0, 3.4, 4.0]); assert abs(sum(p) - 1) < 1e-9 and p[0] > p[1] > p[2]

def test_solve_means_round_trip():
    q = poisson_probs(1.6, 1.1)
    lh, la = solve_means(1 / q['H'], 1 / q['D'], 1 / q['A'], 1 / q['over25'], 1 / (1 - q['over25']))
    assert abs(lh - 1.6) < 0.02 and abs(la - 1.1) < 0.02

def test_solve_means_with_margin():
    lh, la = solve_means(1.80, 3.80, 4.50, 1.85, 2.00)   # ~5% margins
    assert 1.4 < lh < 2.0 and 0.7 < la < 1.2 and lh > la
```

- [ ] **Step 2:** Run `python -m pytest tests/test_market.py -v` in `E:\BettingSignal\outrights`. Expected: FAIL (module missing).
- [ ] **Step 3:** Implement in `market.py`. `solve_means` de-vigs 1X2 and O/U separately, then minimises the squared error over (H, D, A, over25) with `scipy.optimize.minimize` on log means, start (log 1.4, log 1.1).
- [ ] **Step 4:** Run the tests. Expected: 3 passed.
- [ ] **Step 5:** Commit: `git add outrights/market.py outrights/tests/test_market.py outrights/fsfb.py` then `git commit -m "Outrights: market maths"`.

### Task 2: League list and winner-price reader

**Files:**
- Create: `outrights/leagues.py`, `outrights/tests/test_winner.py`
- Modify: `outrights/fsfb.py` (add `winner_odds`)

**Interfaces:**
- Produces: `LEAGUES: dict[str, dict]`, each `{'country', 'slug', 'name', 'tier': 1|2, 'tiebreak': list[str]}` with tiebreak items from `'gd', 'gf', 'h2h_pts', 'h2h_gd', 'h2h_gf', 'wins'` (points always first, implied);
  `fsfb.winner_odds(tournament_id: str) -> dict[str, dict] | None` → `{team_name: {'avg': float, 'best': float, 'books': int}}` over active prices, 1xBet dropped, teams with under 2 books kept with `'avg': None`; `None` if the request failed.
  `fsfb.parse_winner(pages: list[dict]) -> same` (pure, for tests).

- [ ] **Step 1: Write the failing tests** using a saved payload. First save one real reply: fetch `https://global.ds.lsapp.eu/odds/pq_graphql?_hash=lwo&tournamentId=Q74g9dNP&projectId=2&geoIpCode=GB&geoIpSubdivisionCode=GBENG&page=1` (and further pages while `hasNextPage`) into `tests/fixtures/winner_championship.json` as a list of the `getLeagueWinnerOdds` objects.

```python
def test_parse_winner_all_teams_and_books():
    W = fsfb.parse_winner(json.load(open(FIX, encoding='utf-8')))
    assert len(W) == 24
    assert all(v['best'] >= (v['avg'] or 0) for v in W.values())
    assert all(v['avg'] is None for v in W.values() if v['books'] < 2)

def test_parse_winner_ignores_inactive_and_1xbet():
    pages = [{'settings': {'bookmakers': [{'bookmaker': {'id': 1, 'name': '1xBet'}}, {'bookmaker': {'id': 2, 'name': 'B'}}, {'bookmaker': {'id': 3, 'name': 'C'}}]},
              'participants': [{'id': 'x', 'name': 'Team X'}],
              'odds': [{'bookmakerId': 1, 'participantId': 'x', 'value': '9.0', 'isActive': True},
                       {'bookmakerId': 2, 'participantId': 'x', 'value': '3.0', 'isActive': True},
                       {'bookmakerId': 3, 'participantId': 'x', 'value': '5.0', 'isActive': False}]}]
    assert fsfb.parse_winner(pages)['Team X'] == {'avg': None, 'best': 3.0, 'books': 1}
```

(Check the real payload for where book names live under `settings.bookmakers`; adjust the stub to match.)

- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement `parse_winner` and `winner_odds` (pages until `hasNextPage` is false, max 10).
- [ ] **Step 4:** Build `LEAGUES`: for every European country in the feed, top and second divisions that pass the format rule in the spec, and whose winner query returns 2+ books for most teams. Write the excluded leagues and the reason into a comment block at the top of `leagues.py`. Each league's tie-break order from its competition rules (default `['gd', 'gf']`; head-to-head leagues such as Spain, Italy, Portugal, Turkey, Cyprus list `h2h_*` first).
- [ ] **Step 5:** Run the tests. Expected: PASS. Print `len(LEAGUES)` and the list for the PR description.
- [ ] **Step 6:** Commit: `git add outrights/leagues.py outrights/fsfb.py outrights/tests/test_winner.py outrights/tests/fixtures/winner_championship.json` then `git commit -m "Outrights: leagues and winner prices"`.

### Task 3: Ratings fit

**Files:**
- Create: `outrights/ratings.py`, `outrights/tests/test_ratings.py`

**Interfaces:**
- Consumes: `market.solve_means`.
- Produces: `Ratings` dataclass `{teams: list[str], mu: float, home: float, att: np.ndarray, dfn: np.ndarray, cov: np.ndarray}`; `fit(games: list[dict], half_life: float = 8) -> Ratings`, where each game is `{'home', 'away', 'lh', 'la', 'n'}` and `n` = how many games ago (0 = newest, counted in the league's played rounds); `means(r: Ratings, home: str, away: str) -> tuple[float, float]`; `draw(r: Ratings, rng) -> Ratings` (one sample from `cov`).

- [ ] **Step 1: Write the failing tests**

```python
def test_fit_recovers_known_ratings():
    # 6 teams, double round robin, means generated from known att/dfn/home; fit must return them within 0.03
def test_recent_games_weigh_more():
    # same pairing twice: old game lh 1.0, new game lh 2.0 -> fitted home mean for that pairing > 1.5
def test_draw_varies_and_centres():
    # 2,000 draws: mean att within 0.02 of r.att, std > 0
```

- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement weighted least squares on `log lh = mu + home + att[h] - dfn[a]`, `log la = mu + att[a] - dfn[h]`, weights `0.5 ** (n / half_life)`, sum-to-zero on `att` and on `dfn`; `cov = s² (XᵀWX)⁻¹` with `s²` the weighted residual variance.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `ratings.py` + test: `"Outrights: ratings fit"`.

### Task 4: Rounds and fixtures

**Files:**
- Create: `outrights/rounds.py`, `outrights/tests/test_rounds.py`

**Interfaces:**
- Produces: `status(g: dict) -> 'done'|'sched'|'void'` (copy of women-football `live.py:status`); `completed_round(games: list[dict]) -> int | None` = highest round R such that every game in rounds ≤ R is done, void, or scheduled after the first kick-off of round R+1 (postponed); `remaining(games) -> list[dict]` = every `sched` game; `next_kickoff(games, after_round: int) -> datetime | None` (Greek time).

- [ ] **Step 1: Write the failing tests**

```python
def test_round_complete_with_postponed_game():
    # round 5: 9 done + 1 sched dated after round 6's first game -> completed_round == 5, and that game is in remaining()
def test_round_not_complete_when_a_game_is_still_to_play():
    # round 6: 8 done, 2 sched on round-6 dates -> completed_round == 5
def test_no_rounds_done():  # -> None
```

- [ ] **Step 2:** Run. FAIL. **Step 3:** Implement. **Step 4:** Run. PASS.
- [ ] **Step 5:** Commit: `"Outrights: rounds"`.

### Task 5: Season simulation

**Files:**
- Create: `outrights/sim.py`, `outrights/tests/test_sim.py`

**Interfaces:**
- Consumes: `Ratings`, `ratings.means`, `ratings.draw`.
- Produces: `simulate(table: dict[str, dict], fixtures: list[dict], r: Ratings, tiebreak: list[str], played: list[dict], n: int = 10000, seed: int = 0) -> dict[str, dict]` → `{team: {'win': float, 'pts': float, 'pos': float}}`. `table[team] = {'pts', 'gf', 'ga', 'w'}` from the published standings; `played` = done games (for head-to-head); `fixtures` = `remaining()`.
  `order(final: dict, tiebreak, h2h_games) -> list[str]` (pure, for tests).

- [ ] **Step 1: Write the failing tests**

```python
def test_win_chances_sum_to_one(): ...
def test_published_points_used_not_results():
    # table gives team A 3 points fewer than its results imply (deduction); with 0 fixtures left, A finishes below B as the table says
def test_tiebreak_goal_difference():
    # level on points, A better GD -> order() puts A first under ['gd','gf']
def test_tiebreak_head_to_head_first():
    # level on points, B better GD but A won both meetings -> A first under ['h2h_pts','h2h_gd','gd']
def test_clear_leader_near_certain():
    # leader 15 points clear with 2 games left -> win > 0.99
```

- [ ] **Step 2:** Run. FAIL.
- [ ] **Step 3:** Implement: each run draws ratings once (`draw`), then Poisson goals for every fixture with numpy (vectorised over runs), adds to the table, orders by `order`. Seeded `numpy.random.default_rng(seed)`.
- [ ] **Step 4:** Run. PASS. Also time one 24-team league with 200 fixtures left: under 20 s.
- [ ] **Step 5:** Commit: `"Outrights: season simulation"`.

### Task 6: Pipeline, price log and data.js

**Files:**
- Create: `outrights/outrights.py`, `outrights/requirements.txt` (`numpy`, `scipy`), `outrights/tests/test_log.py`
- Data (written by runs): `outrights/data/games.json`, `odds.json`, `state.json` (per league: last completed round, model output), `log.json` (opening/closing rows)

**Interfaces:**
- Consumes: everything above.
- Produces: `log_open(log, league, rnd, rows, now)` and `log_close(log, league, rnd, rows, now)` (pure, mutate `log`); `market_chances(prices: dict) -> dict[str, float]` (margin-free over teams with `avg`); `build(out_path: str)` writes `window.OUT = {...}` to `$SITE_REPO/football/outrights/data.js` (`--out` overrides).
  `data.js` shape: `{updated, leagues: [{key, name, tier, round, after_round, teams: [{team, p, w, d, l, gf, ga, pts, win, fair, avg, best, edge_avg, edge_best}], status}], live: {rows: [...], score: {open: {model, market, n}, close: {...}}}}` (no book or source names).

- [ ] **Step 1: Write the failing tests**

```python
def test_open_logged_once():
    log = {}; log_open(log, 'eng2', 18, rows1, t1); log_open(log, 'eng2', 18, rows2, t2)
    assert log['eng2']['18']['open'] == rows1
def test_close_updates_until_next_kickoff_then_freezes():
    # log_close before next kick-off replaces the close; a call with now >= next kick-off does nothing
def test_market_chances_skip_unpriced():
    assert set(market_chances({'A': {'avg': 2.0}, 'B': {'avg': 3.0}, 'C': {'avg': None}})) == {'A', 'B'}
def test_league_waits_for_five_priced_games():
    assert ready(priced_games_per_team={'A': 5, 'B': 4}) is False and ready({'A': 5, 'B': 5}) is True
```

(`ready(priced_games_per_team: dict[str, int], min_games: int = 5) -> bool`; a league not ready is listed with status "waiting for 5 games" and nothing is simulated or logged.)

- [ ] **Step 2:** Run. FAIL.
- [ ] **Step 3:** Implement `outrights.py` main, per league: fetch the live season's games (results + fixtures feeds, as women-football `fetch_league`); fetch 1X2 + O/U 2.5 for done games not yet in `odds.json` (one request per game via a combined helper modelled on `fsfb.odds_all`); read published standings from the league's standings page (if unreadable, count from results and log a warning); when `completed_round` is newer than `state.json`: fit ratings (n = rounds ago), simulate, store, read winner prices, `log_open`; every run: read winner prices, update edges, `log_close` while before the next kick-off; settle rows when the season's last game is done (champion = top of the final table). Model-v-market score = mean log loss of the champion's chance, per league and overall, at opening and at closing.
- [ ] **Step 4:** Run the tests. PASS. Then a full local run: `python -u outrights.py --out E:\scratch\data.js` (scratchpad path). Check: every league in `LEAGUES` either appears or has a printed reason; for 3 leagues compare the fitted 1X2 chances of played games with the market's (print mean absolute gap; expect under 2 pts) and the simulated draw rate with the market draw rate (print the gap; if over 2 pts, report it in the PR, do not tune).
- [ ] **Step 5:** Commit only `outrights/` (by name) and push to BettingSignal main: `"Outrights: live pipeline"`.

### Task 7: Page, workflow and site wiring (one site PR)

**Files (site repo, fresh worktree from `origin/main`):**
- Create: `football/outrights/index.html`, `football/outrights/data.js` (from the Task 6 run), `.github/workflows/outrights.yml`
- Modify: the same nav/menu, landing-card and `scripts/sports_copy.py` entries that PR 253 (Women Football) added for `/football/women/` — read that PR's diff and mirror it for `/football/outrights/` "Outrights" (no homepage card, per the spec).
- Add: `docs/superpowers/specs/2026-12-11-football-outrights-design.md` and this plan.

**Interfaces:**
- Consumes: `window.OUT` from `data.js`.

- [ ] **Step 1:** Workflow: copy `women-football.yml`; `name: Site · Outrights`, cron `"15 */3 * * *"`, concurrency `outrights`, `dir: outrights`, `requirements: -r _bs/outrights/requirements.txt`, `run: python -u outrights.py`, `pages: football/outrights`, `label: Outrights`.
- [ ] **Step 2:** Page in the site's existing football page style (copy the shell of `football/women/index.html`). Tabs `#view=projections|live|method`, league selector (top divisions first, then second divisions), "after round N" line. Projections table columns: #, Team, P, Pts, GD, Win chance, Fair price, Market price, Best price, Edge v market, Edge v best; teams under 0.1% folded under "Others". Live test: two pills (model v market at opening, at closing), table by league, then logged rounds. How it works: data, rating fit (half-life 8 games), uncertainty, simulation (10,000 seasons, tie-breaks), round rule, opening/closing rule, edge formula, "no picks until a rule is set".
- [ ] **Step 3:** Preview locally (`.claude/launch.json` static server), open `/football/outrights/`, check the console has no errors, each tab renders, and the table fits at 1200px with no sideways scroll; screenshot.
- [ ] **Step 4:** `git diff --stat origin/main` shows only the files above; commit, push branch, open the PR; wait for the Codex review and read its inline comments.
- [ ] **Step 5:** After the user merges: run the workflow once by `workflow_dispatch`, confirm `data.js` updated and the live page loads.

### Task 8: Record the work

- [ ] Write a memory file `project_football_outrights.md` (what, where, rules, open items) and its `MEMORY.md` line.
- [ ] Tell the user the cron-job.org timer is optional (GitHub skips scheduled slots); offer to describe the clone of an existing job if they want it.
