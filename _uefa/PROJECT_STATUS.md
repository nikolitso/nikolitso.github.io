# Cards and Referees — project status

- **Site:** https://antonisnikolitsopoulos.com/football/cards-and-referees/
- **Code:** `scripts/build_uefa_referees.py` and `scripts/uefa_*.py` in this repo.
- **Private side:** `nikolitso/BettingSignal` `cards-referees/`.
- **Audits:** `_uefa/AUDIT_CR00.md` (first brief) and `_uefa/AUDIT_PHASE1.md` (methodology brief, 29 Nov 2026).

Status labels: Not started · In progress · Blocked · Ready for review · Completed.

## Objectives

An independent, reproducible research resource on cards and referees in European club football: accurate settled card data, honest statistics with uncertainty, automated updates, and an archive of card-market prices for research from about 2028.

## Work packages

| ID | Package | Priority | Status | Depends on |
|---|---|---|---|---|
| CR-00 | Repository and methodology audit | P0 | Completed (28 Nov 2026) | – |
| CR-01 | Historical card odds collection | P0 | Completed (live since 28 Nov 2026, hourly; first run passed) | – |
| CR-02 | Overview and navigation | P1 | Completed: D1 keeps the overview as is; D2 search added | – |
| CR-03 | Referee rankings and profiles | P1 | Completed for now: raw figures only (D3); search added (D2) | – |
| CR-04 | Teams database and profiles | P1 | Ready for review (raw rates; adjusted effects wait for CR-07 and D3) | – |
| CR-05 | Match Centre and appointments | P1 | Ready for review: automatic refresh and appointment log live; Match Centre pages (2,722) in batch 5 | – |
| CR-06 | Competition and country analytics | P2 | Ready for review: Competitions tab with 6 competition pages (29 Nov 2026); Countries page already live | – |
| CR-07 | Research and model validation | P2 | Round 3 done (29 Nov 2026): separate home/away and yellow/red models tested, none adopted; recheck on the prospective archive | CR-08 |
| CR-08 | Private forecasting and performance archive | P2 | In progress: pre-match predictions archived privately from batch 5; scoring of played games started 16 Dec 2026 (`scripts/uefa_cr08.py`, `_uefa/CR08.md`), rerun at every refresh. Since 9 Dec (D11) the line chances of upcoming games are also public on the Appointments page | – |
| CR-09 | SEO, accessibility and final QA | P2 | Ready for review: audit of all 3,418 pages clean (29 Nov 2026) | – |

## Methodology brief phases (pasted 29 Nov 2026)

| Phase | Content | Status |
|---|---|---|
| 1 | Data integrity and methodological corrections | Ready for review: audit `AUDIT_PHASE1.md`; card ledger, match context, settlement tests, integrity checks, Student-t ranges, sample labels, Data coverage, collector paging fix. Backfill of 18 missing UECL qualifying games after merge |
| 2 | Enhanced descriptive analytics (benchmark gap or index, foul profiles, season by season) | Waiting on D8 and D9 |
| 3 | Statistical research (persistence, reliability, Cards Above Expected) | Partly done by CR-07 rounds 1–3 (rolling validation, referee shrinkage tuned, red-card stability) |
| 4 | Predictive research (shrinkage, weighting, hierarchical) | Partly done by CR-07 (k_ref shrinkage and recency tested); prospective scoring after 8 Dec (CR-08) |
| 5 | Market intelligence | Collection live since 28 Nov (CR-01, private); analysis needs months of prices |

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
- **CR-07 round 3 (29 Nov 2026):** `scripts/uefa_validate_r3.py`. Home/away club factors and separate yellow and red models, alone and together, all slightly better than production but none clears the fixed rule (best: HA + YR, +0.0051 log score at 1.8 standard errors). Production unchanged. Reds show no predictable club pattern. Details in `VALIDATION.md`.
- **CR-08:** `scripts/uefa_forecast.py`, model `m3c-r2-2026-11-28`.
  - A pre-match prediction for every upcoming game, appended to the private archive whenever it changes. It is part of the 3-hourly refresh.
  - The first rows are saved before the 8 Dec matchday, so they form the clean prospective test.
- **CR-05 Match Centre:**
  - 2,722 static match pages (`/matches/<date>-<home>-<away>/`) and a Matches tab with all upcoming games and the latest 150 results.
  - Each page shows the fixture, the referee and when he was first seen named, the market balance (margin out), the settled cards by side and half, yellows and reds, fouls, every card event with whether it counts, and both clubs' records.
  - Team, referee and appointment pages link to the match pages.
  - Check: the 2025 final shows 6 cards, the coach's yellow marked not counted, total 5, the same as the settled data.

### Batch 6 (28 Nov 2026)

- **D2:** a search box (referee name or country, accents ignored) above the Referees Rankings table.
- **D5:** the upcoming-odds reader moved to the private repo; the public file is removed and the refresh workflow runs it from BettingSignal.
- Decisions D1–D7 recorded.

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

- **Second-source card cross-check:** done 29 Nov 2026 (`_uefa/CROSSCHECK.md`). Two settlement errors were fixed: cards after the final whistle, and substitutes booked before coming on. 1.5% of team-sides still differ between the sources.
- **Hernández Hernández:** closed 29 Nov 2026. He has 19 games as referee in every source; 20 was a miscount.
- **Missing UECL qualifying games (Phase 1):** the collector read only the first 400 games per competition-season, so 9 first legs each of UECL 2024–25 and 2025–26 were missing. Fixed; run the workflow with `backfill = UECL_2024-25,UECL_2025-26` once.
- **Card-odds settlement rule:** not stated by the feed. Confirm it before any research use.
- **Fouls:** missing for about a third of all games, mostly qualifying (Data coverage on the Method section).

## Decisions (answered 28 Nov 2026)

- **D1. Overview:** keep it as it is, with no dashboard tiles or appointments block.
- **D2. Referee search:** a name or country search box above the Referees Rankings table (done in batch 6).
- **D3. Adjusted figures:** raw numbers only on the site. Adjusted figures and predictions stay private.
- **D4. Card-odds sources:** the free source only for now; revisit if the research needs more.
- **D5. Upcoming-odds script:** moved to the private repo (`cards-referees/upcoming_odds.py`); the refresh runs it from there (batch 6). The old file is still in this public repo's git history.
- **D6. Opta key secret:** added.
- **D7. Scheduled Claude appointment tasks:** disabled.

Open (29 Nov 2026, methodology brief):
- **D8. Referee benchmark on the site:** show the gap to the benchmark (cards and %) or a 100-scale Referee Card Index? D3 and the removed index columns say raw only.
- **D9. Match-balance band names:** keep Toss-up / Narrow / Favourite / Clear / Heavy, or use the brief's Balanced / Slight / Clear / Strong / Heavy favourite.

- **CR-06 Competitions (29 Nov 2026):**
  - A Competitions tab: an index comparing the Champions League, Europa League, Conference League and the qualifying rounds of each, plus cards per game by season.
  - Six competition pages at `/competitions/<slug>/`: cards per game, overs 3.5/4.5/5.5, home and away, halves; tables by season, round and match balance (heavy favourite first); when the cards come; the distribution; next games; every referee and club in the competition; the latest 15 games.
  - Raw counts and averages only (D3). Builder: `comp_pages()` in `scripts/build_uefa_referees.py`.

- **CR-09 SEO and QA (29 Nov 2026):** an audit of every page (titles, descriptions, canonicals, headings, labels, JSON-LD, internal links, sitemap, orphan pages).
  - Found and fixed: no h1 on any subpage (the intro title is now the h1), 2,381 titles over 70 characters, 359 descriptions over 170, blank table headings (now labelled for screen readers), a skipped heading level on referee pages (new "Card record" heading), and sortable headings that only worked with a mouse (now Enter or Space).
  - Already clean: no broken internal links, every page in the sitemap, no orphan pages, valid JSON-LD, one canonical per page matching its address.

## Next development step

After the Phase 1 merge: run the UECL backfill and check `_uefa/integrity.json` shows no unpaired ties. Then Phase 2 once D8 and D9 are answered. Score the archived predictions as games are played (CR-08), and join them to the card-market prices for the first market-efficiency checks. Recheck the home/away + yellow/red variant on the archive once a few hundred games are scored (CR-07). Adjusted figures go on the site only with your answer to D3.
