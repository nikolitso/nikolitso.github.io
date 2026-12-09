---
published: false
---

# Card lines on the Appointments page: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show, for every upcoming UEFA game on the Appointments page, the model's over/under 3.5, 4.5 and 5.5 card chances, fair odds, the market's prices and margin-free chances, and the widest gap; then test stakes and club country as model inputs.

**Architecture:** A private reader (BettingSignal) writes the market's total-cards prices into a public JSON keyed by Opta match id, with no book name. `uefa_forecast.py` gains a `--public` mode that writes the model's line chances to another public JSON. The stdlib-only builder reads both and renders the table. Stakes and country are new blocks in the CR-07 harness, adopted only by the fixed rule.

**Tech Stack:** Python 3.12 (stdlib in the builder; numpy/scipy only in research scripts), `unittest`, GitHub Actions (`cards-referees.yml`).

**Spec:** `docs/superpowers/specs/2026-12-09-card-lines-on-appointments-design.md`

## Global Constraints

- Lines: 3.5, 4.5, 5.5 (`uefa_validate.LINES`).
- Fair odds = 1 ÷ model chance, two decimals. Market chance = (1/over) ÷ (1/over + 1/under).
- Model count: yellow 1, red 2, second yellow only as its red, normal time.
- Market columns are shown only when the price file's `settlement` for the game is `"matches"`; otherwise the model side only, with the note "Market card prices are left out until the book's counting rule is confirmed to match ours."
- Never named on the site or in public code: the bookmaker, the feed, Flashscore, the data source.
- Model changes adopted only by the rule: better log score in both windows and a report gain over 2 se.
- No pick, stake or "bet" wording on any page.
- `docs/referee-project/*.md` and these docs keep `published: false`.
- One PR per repo per request; the owner merges.

## Review Focus

1. A line offered at only some lines (e.g. only 4.5): rows without prices show the model side and "–" for the market.
2. A suspended or hidden selection (`status != 1` or `display` false): treated as no price, never as a stale price.
3. Two same-day games with similar names (e.g. "Celje" / "Celtic"): a price must never land on the wrong game; matching needs both sides ≥ 0.6 similarity and the same competition.
4. A game whose kick-off passed or was postponed: no table (the builder already lists only `Fixture` games after now).
5. Referee not named: the model still predicts (M2, no referee factor) and the table says "before the referee is known".

---

### Task 1: Private reader for total-cards prices

**Files:**
- Create: `BettingSignal/cards-referees/card_lines.py`
- Create: `BettingSignal/cards-referees/test_card_lines.py`
- Modify: `BettingSignal/cards-referees/card_odds.py:51` (`SETTLEMENT` stays `{}` until Task 2)

**Interfaces:**
- Consumes: `FEED`, `_get`, `sim` and the fixture-matching rule of `upcoming_odds.py` (import them; do not copy).
- Produces: `parse_total_cards(event: dict) -> dict[str, tuple[float, float]]` (line → (over, under), active and displayed selections only); `main(site_root)` writing `<site_root>/_uefa/card_lines_upcoming.json` as `{match_id: {"read": "YYYY-MM-DDTHH:MMZ", "lines": {"3.5": [over, under], ...}, "settlement": "matches" | "unverified" | "differs"}}`. Keys sorted, no book or feed name anywhere in the file.

- [ ] **Step 1: Write failing tests** in `test_card_lines.py` with an inline event dict holding a "Total Cards" market:
  - `test_parses_lines`: lines 3.5 and 4.5 with both sides → `{"3.5": (1.6, 2.2), "4.5": (2.22, 1.58)}`.
  - `test_drops_suspended`: an over with `status: 0` → that line absent.
  - `test_drops_one_sided`: a line with only "Over" → absent.
  - `test_ignores_other_markets`: "1st Half - Total Cards" and "Celje - Total Cards" never parsed.
  - `test_output_has_no_book_name`: the written JSON text contains none of the feed's source strings.
- [ ] **Step 2:** `python test_card_lines.py` → FAIL (module missing).
- [ ] **Step 3:** Implement. Market name must equal `"Total Cards"` exactly; settlement comes from `card_odds.SETTLEMENT.get("Total Cards", "unverified")`.
- [ ] **Step 4:** `python test_card_lines.py` → all pass; `python card_lines.py <site clone>` prints "N games with card lines; M not matched".
- [ ] **Step 5:** Add to `cards-referees.yml` step "Market chances for upcoming games": `python -u _bs/cards-referees/card_lines.py "$PWD" || echo "card lines not refreshed this run"`; add `_uefa/card_lines_upcoming.json` to the Save step's `git add`. Commit in each repo.

### Task 2: Settlement gate (owner decision, then one-line change)

**Files:** Modify `BettingSignal/cards-referees/card_odds.py:51`; `docs/referee-project/PROGRESS.md`.

- [ ] **Step 1:** Owner reads the book's rules for "Total Cards" and records the rule in PROGRESS.md (Step 12).
- [ ] **Step 2:** Check: join the last price before kick-off of 8–10 Dec games to their settled `pts` and their plain card count (`yc + rc`); report how often the line result differs between the two counts. Paste the table in PROGRESS.md.
- [ ] **Step 3:** Set `SETTLEMENT = {"Total Cards": "matches"}` only if the rule is yellow 1 / red 2 (second yellow as red only), normal time, players only; else `"differs"`. Commit.

### Task 3: Public model line chances

**Files:** Modify `scripts/uefa_forecast.py`; Create `tests/test_uefa_forecast.py`.

**Interfaces:**
- Produces: `predict_upcoming(now: datetime) -> list[dict]` (the rows `main()` already builds: `match_id`, `mu`, `p_over`, `ref_id`, `model`); `--public` flag writing `_uefa/card_model_upcoming.json` as `{match_id: {"mu": float, "p_over": {"3.5": p, "4.5": p, "5.5": p}, "ref": bool, "model": str}}`.

- [ ] **Step 1:** Test `test_public_file_shape`: on a two-fixture stub, keys and value types as above, probabilities decreasing with the line.
- [ ] **Step 2:** Run `python -m unittest tests.test_uefa_forecast` → FAIL.
- [ ] **Step 3:** Refactor the row loop of `main()` into `predict_upcoming`; `main()` keeps its archive behaviour unchanged.
- [ ] **Step 4:** Tests pass; `python scripts/uefa_forecast.py --public` writes the file and its 4.5 chances equal the private archive's last rows for the same games.
- [ ] **Step 5:** Workflow: run `--public` in the Build step before `build_uefa_referees.py`; add the file to Save. Commit.

### Task 4: Line table on the page

**Files:**
- Create: `scripts/uefa_card_lines.py` (stdlib), `tests/test_uefa_card_lines.py`
- Modify: `scripts/build_uefa_referees.py` (`appt_card`, the "Next appointment" panel in `profile`, the method section text)

**Interfaces:**
- Consumes: the two JSON files of Tasks 1 and 3.
- Produces: `market_chance(over: float, under: float) -> float`; `line_rows(p_over: dict, prices: dict | None, show_market: bool) -> list[dict]` with keys `line, p, fair, over, under, mkt`; `widest_gap(rows) -> str | None`; `lines_html(match_id: str) -> str` ("" when no model row).

- [ ] **Step 1:** Tests:
  - `market_chance(1.6, 2.2)` → `0.5789` (4 d.p.).
  - `line_rows({"4.5": 0.35}, {"4.5": [2.22, 1.58]}, True)[0]` → `p 0.35, fair 2.86, over 2.22, under 1.58, mkt 0.4157`.
  - `show_market=False` → `over/under/mkt` are `None`.
  - Missing line in prices → that row's market fields `None` (Review Focus 1).
  - `widest_gap` returns "The widest gap: over 4.5, 50% for the model against the market's 32%." for a 0.50/0.32 row and `None` when no market.
  - `lines_html` for a game without a named referee contains "before the referee is known" (Review Focus 5).
- [ ] **Step 2:** `python -m unittest tests.test_uefa_card_lines` → FAIL.
- [ ] **Step 3:** Implement; table markup copies the Superleague "Goals lines" table (columns: Total cards, Model's over chance, Fair odds, Over, odds, Under, odds, Market's over chance) and its footnote wording on fair odds and the margin.
- [ ] **Step 4:** Insert `lines_html(m["id"])` in `appt_card` after `mk_html` and in the profile's next-appointment panel. Method section: replace "predictive (none published)" with a paragraph on the card lines (model `m3c-r2`, walk-forward validated, runs 0.2–0.3 cards high on 2026–27, not advice). Tests pass, plus `python -m unittest tests.test_uefa_settlement`.
- [ ] **Step 5:** Local build; check the Appointments page at 375 and 1280 px (no sideways scroll, table scrolls inside `.scroll`). Commit; open the site PR with Tasks 1–4.

### Task 5: Stakes state

**Files:** Create `scripts/uefa_stakes.py`, `tests/test_uefa_stakes.py`.

**Interfaces:**
- Produces: `stakes(table: list[tuple[str, int]], left: int, cuts: tuple[int, ...]) -> dict[str, str]` mapping team id → `"race" | "settled"`; `stakes_for_games(matches) -> dict[match_id, tuple[str, str]]` using only results before each game's date. League-phase games only; other stages get `("na", "na")`.
- Rule: a team is `settled` when no reachable points total (its points + 3 × games left) can move it across any cut, judged against the current points of the teams at each cut position (cuts 8 and 24 for all three competitions). Otherwise `race`.

- [ ] **Step 1:** Tests: a 36-team table with 1 game left: 9th on 13 pts, 8th on 16 → 9th is `race` when 13+3 ≥ 16, `settled` when 13+3 < 16 and 13 > 24th's pts + 3; team on 0 pts with 24th on 8 → `settled`; with 2 games left the same team → `race`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Pass; print the share of `settled` sides by matchday for 2024–25 and 2025–26 (expect near 0 before matchday 5). **Step 5:** Commit.

### Task 6: Country prior for clubs

**Files:** Modify `scripts/uefa_validate.py` (`State`).

**Interfaces:** `State.factor_with_prior(a, k, prior: float) -> float` = `(o + k·ebar·prior) / (e + k·ebar)`; country prior = pooled receiving (and drawing) factor of earlier games by clubs of the same country (`b.club_country`), itself pulled to 1 by `k_country`.

- [ ] **Step 1:** Test: a club with 0 games gets exactly the country prior; with prior 1 the result equals `State.factor`.
- [ ] **Step 2–4:** FAIL, implement, pass. **Step 5:** Commit.

### Task 7: Round 4 validation and adoption

**Files:** Modify `scripts/uefa_validate.py` (`--round4`), `_uefa/VALIDATION.md`; Create `_uefa/validation_round4.json`.

- [ ] **Step 1:** Fix the rule in VALIDATION.md before running: windows as round 2, candidates M3c+stakes (multiplier per state learned like `band_factor`, ≥ 30 games), M3c+country (k_country from {10, 40, 160} on the tuning window), M3c+both; adopt only on better log score in both windows and report gain > 2 se.
- [ ] **Step 2:** Run `python scripts/uefa_validate.py --round4`; record MAE, RMSE, bias, log score, Brier at 3.5/4.5/5.5, calibration of P(over 4.5).
- [ ] **Step 3:** If a candidate passes: bump `MODEL` in `uefa_forecast.py`, use it in `predict_upcoming`, and state on the page which inputs are in the model. If none passes, record "not adopted" and change nothing.
- [ ] **Step 4:** All tests pass. Commit; second site PR.

### Task 8: Records

- [ ] Update `docs/referee-project/PROGRESS.md` (D11, Step 12 settlement result, Task 7 results, outstanding items, last-updated date) and `_uefa/PROJECT_STATUS.md`. Commit with the PR it describes.
