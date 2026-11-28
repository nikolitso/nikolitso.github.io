# Cards and Referees — project status

- **Site:** https://antonisnikolitsopoulos.com/football/cards-and-referees/
- **Code:** `scripts/build_uefa_referees.py` and `scripts/uefa_*.py` in this repo.
- **Private side:** `nikolitso/BettingSignal` `cards-referees/`.
- **Audit:** `_uefa/AUDIT_CR00.md`.

Status labels: Not started · In progress · Blocked · Ready for review · Completed.

## Objectives

An independent, reproducible research resource on cards and referees in European club football: accurate settled card data, honest statistics with uncertainty, automated updates, and an archive of card-market prices for research from about 2028.

## Work packages

| ID | Package | Priority | Status | Depends on |
|---|---|---|---|---|
| CR-00 | Repository and methodology audit | P0 | Completed (28 Nov 2026) | – |
| CR-01 | Historical card odds collection | P0 | Completed (live since 28 Nov 2026, hourly; first run passed) | – |
| CR-02 | Overview and navigation | P1 | Blocked: decisions D1, D2 | D1, D2 |
| CR-03 | Referee rankings and profiles | P1 | Blocked: decision D3; expected-cards needs CR-07 | D3, CR-07 |
| CR-04 | Teams database and profiles | P1 | Ready for review (raw rates; adjusted effects wait for CR-07 and D3) | – |
| CR-05 | Match Centre and appointments | P1 | Ready for review: automatic refresh and appointment log live; Match Centre pages (2,722) in batch 5 | – |
| CR-06 | Competition and country analytics | P2 | Not started | – |
| CR-07 | Research and model validation | P2 | In progress: rolling validation harness and first results ready for review (`_uefa/VALIDATION.md`) | – |
| CR-08 | Private forecasting and performance archive | P2 | In progress: pre-match predictions archived privately from batch 5; scoring of played games not started | – |
| CR-09 | SEO, accessibility and final QA | P2 | Not started | CR-02 to CR-06 |

## Completed work

### CR-00 audit (28 Nov 2026)

- Audit, inventory, gap analysis, plan, card-odds feasibility, and risks: `_uefa/AUDIT_CR00.md`.
- **Site fix:** the referee-influence panel no longer calls the count noise "pure chance". It now states that this is a Poisson estimate (variance 4.85) and sets it beside the model's residual (4.81), as the brief asks.

### CR-01 collector (28 Nov 2026)

- **Collector:** `BettingSignal/cards-referees/card_odds.py`, private.
  - Every card market of each UCL, UEL and UECL game kicking off in the next 14 days: all lines, all selections.
  - Append-only daily JSONL on the private `card-odds` branch.
  - An `event` row per game per run, and a `price` row whenever a selection's price, status or display changes, with the first observed price flagged.
  - Ids kept for joining later (event, Betradar, market, line, outcome).
- **Workflow:** `.github/workflows/card-odds.yml` in this repo runs it hourly at :07 on Actions. The data never enters this public repo.
- **Tests:**
  - `test_card_odds.py`: market filter, append-only, nothing rewritten, unchanged prices add nothing.
  - Live run against a league with markets up: 663 card prices in 3 games; an immediate second run added 0 new rows.
  - UEFA dry run: 54 games listed, no card markets yet (first kick-off 8 Dec).

### Batch 2 (28 Nov 2026)

- **Automation probe:**
  - Local result: a headless Chromium read the Opta feed from the scoreboard site's page. It got 234 Champions League matches, and matchstats came back 200.
  - Files: `scripts/uefa_opta_probe.py`, and `.github/workflows/cards-opta-probe.yml` (run by hand; prints counts only, commits nothing).
  - Waiting for the `OPTA_KEY` repository secret (D6).
- **CR-04 Teams:**
  - 353 static club pages at `/teams/<club>/`, plus a sortable Teams index.
  - Club pages show cards received and cards drawn (kept separate), fouls committed and suffered, yellows per 100 fouls, and both sides 2+.
  - Splits: home and away, favourite and underdog, competition, season and half. Each page also has next games (with the referee once named) and every game.
  - Cross-links: referee profiles and the Countries club rows link to club pages, and club pages link to referees and opponents.
  - Builder: `settle()` now keeps cards per half for each side.
- **Validation:**
  - Cards received over all clubs = cards drawn = first-half plus second-half cards = 11,463, the settled match total.
  - Fouls committed = fouls suffered.
  - 5,156 team games = 2 × 2,578.
  - Preview: no console errors, no sideways scroll at 1200px or phone width.

### Batch 3 (28 Nov 2026)

- **Automation:**
  - **D6 done:** the `OPTA_KEY` secret was added, and the headless probe passed on Actions (234 UCL matches, matchstats 200).
  - `scripts/uefa_refresh.py` collects the current season (all three competitions, qualifying included) in a headless browser. It writes `_uefa/raw/uefa_opta_live.json` only when a match changed, and keeps the appointment log `_uefa/appointments.json`: the first time each referee was seen named, and every change.
  - `.github/workflows/cards-referees.yml` runs every 3 hours. It refreshes the data, the upcoming market chances and the referee-influence figures, rebuilds the section, and commits only on change.
- **Builder fixes:**
  - `load()` now orders raw files by the collection times inside them. File dates on a fresh checkout are all equal, so before this the copy that won was arbitrary.
  - Appointment cards show "Named by …" from the log. The time is when this site first saw the name; the log's very first run is not shown.
- **Tests:**
  - Local end-to-end run: 824 current-season matches collected; a second run found no change; the build is unchanged at 2,578 settled games.
  - Appointment log, simulated: a newly named referee is logged once; a change is appended; played games are never logged.

### Batch 4 (28 Nov 2026)

- **CR-07 rolling validation:** `scripts/uefa_validate.py` and `_uefa/validation.json`. Results and findings in `_uefa/VALIDATION.md`.
- **Design:**
  - Every game is predicted from earlier dates only (asserted).
  - Tuned on 1 Jan – 30 Jun 2025 (207 games); tested on every game from 1 Jul 2025 (1,632 games).
  - Six models: competition average, balance and venue, teams, referee, balance + referee, and a penalised Poisson regression.
  - Scores: MAE, RMSE, bias, R², log score, Brier at 3.5/4.5/5.5, 80% interval coverage, and calibration. Breakdowns by stage, season and referee sample size.
- **Results:**
  - The best model is balance + venue + teams: R² 3.3% on unseen games.
  - The referee adds about 0.3 points of R² with the site's shrinkage of 20 games, and makes predictions worse with the weak shrinkage the short validation window chose.
  - Every model predicts too many cards on recent seasons (bias +0.1 to +0.3).
  - The over/under probabilities are too confident.
- **The site is unchanged.** The test supports the card index's shrinkage of 20.

### Batch 5 (28 Nov 2026)

- **CR-07 round 2:** tuned on Jan 2025 – Jun 2026, reported on 2026–27 (not a clean test; see `VALIDATION.md`).
  - Settings chosen: no recency weighting, k_team 40, k_ref 20, a 20% pull to the competition average.
  - R² 4.6%, the best log score and Brier, and much better calibration.
- **CR-08:** `scripts/uefa_forecast.py`, model `m3c-r2-2026-11-28`.
  - A pre-match prediction for every upcoming game, appended to the private archive whenever it changes. It is part of the 3-hourly refresh.
  - The first rows are saved before the 8 Dec matchday, so they form the clean prospective test.
- **CR-05 Match Centre:**
  - 2,722 static match pages (`/matches/<date>-<home>-<away>/`) and a Matches tab with all upcoming games and the latest 150 results.
  - Each page shows the fixture, the referee and when he was first seen named, the market balance (margin out), the settled cards by side and half, yellows and reds, fouls, every card event with whether it counts, and both clubs' records.
  - Team, referee and appointment pages link to the match pages.
  - Check: the 2025 final shows 6 cards, the coach's yellow marked not counted, total 5, the same as the settled data.

## Files modified in batch 1

- `.github/workflows/card-odds.yml` (new)
- `_uefa/AUDIT_CR00.md` and `_uefa/PROJECT_STATUS.md` (new)
- `scripts/build_uefa_referees.py` and the overview page: "Count noise" wording
- Private repo: `cards-referees/card_odds.py`, `test_card_odds.py`, `README.md` (new)

## Statistical results on record

- **Referee share of the predictable part of the card-total variance:** 26% for all games, 31% for main competitions. Clubs 46%, competition and match balance 27%.
- **Out of sample:**

  | Validation | R², without referee | R², with referee | Gain |
  |---|---|---|---|
  | Random 10-fold CV | 5.4% | 7.0% | +1.6 pts |
  | Chronological split | 2.6% | 3.8% | +1.3 pts |

- **Card-index shrinkage:** 20 games, from a rolling test. A referee's record improves predictions by about 1%.
- **Club-country index:** split-half reliability 0.43 across 37 countries.

## Outstanding issues

- **Second-source card cross-check:** running in a browser, 1,360 of 2,598 games read so far. Discrepancies get reported when it finishes.
- **Hernández Hernández:** one game is missing for him (19 shown, 20 expected). Check it against the cross-check.
- **Card-odds settlement rule:** not stated by the feed. Confirm it before any research use.
- **No automation:** results and appointments need a browser session.
- **Fouls:** missing for 68% of qualifying games.
- **Scheduled task (6 Dec, Champions League appointments):** its prompt still uses the old address. The update was blocked by the permission check, so the user must paste the new prompt or allow the update.

## Decisions requiring input

- **D1. Overview content.** The brief wants a dashboard with coverage indicators, upcoming appointments and a competition overview. On 28 Nov you removed the tiles, Upcoming appointments and Competition comparison from the overview. Keep your removal, or bring back a compact dashboard?
- **D2. Referees section.** The brief wants a Referees section with search. On 28 Nov you removed the Referees list page and renamed Rankings to Referees Rankings. Add a name search box to Referees Rankings instead of a separate page?
- **D3. Adjusted Card Index columns.** The brief prioritises adjusted measures in the rankings. You removed the Index columns from every table on 28 Nov. Show "Expected" and "Observed − expected" as card counts instead of an index, or keep raw only?
- **D4. Card-odds sources.** The free feed gives about one day of card prices before kick-off and no prices before the referee is named. A paid odds API would add more books and longer histories, at a monthly cost. Stay free-only for now?
- **D5. The public upcoming-odds script** names the book in its file name. Move it to the private repo?
- **D6. Opta key as a repository secret.** Done 28 Nov 2026, on your OK.
- **D7. The two scheduled Claude tasks for the 6 and 8 Dec appointments** would duplicate the automatic refresh, and open PRs that conflict with it. Disable them once the refresh has run on Actions?

## Next development step

Score the archived predictions as games are played (CR-08), and join them to the card-market prices for the first market-efficiency checks. Then CR-06: competition pages. Separate yellow/red and home/away models remain open (CR-07). Adjusted figures go on the site only with your answer to D3.
