# Cards and Referees — CR-00 audit (28 Nov 2026)

This audit compares the repository, as it stands on 28 Nov 2026, with the project brief, *Cards & Referees — Project Development Brief*. It is kept with the data in `_uefa/`, which the site does not serve. The live status of each work package is in `PROJECT_STATUS.md` in the same folder.

## 1. Technical and statistical audit

### Data

| Item | State |
|---|---|
| Source | Opta match feed, read in a browser on its public scoreboard site. The script is `scripts/uefa_referees_collect.js`. The feed key is never stored in the repo. |
| Raw files | Three files in `_uefa/raw/`, 16.5 MB in total. When two files hold the same match, the newer file wins. |
| Matches | 2,724: 2,578 played, 144 fixtures, 2 awarded. No duplicate match ids. Every played match has a main referee. |
| Coverage | 2024–25 to 2026–27, main competitions and qualifying. UCL: 189 + 189 + 90 games. UEL: 189 + 189 + 90. UECL: 153 + 153 + 72. Qualifying: 415 + 421 + 428. |
| Raw events kept | Every card with type (YC, Y2C, RC), minute, period, player id, team. Substitutions, line-ups and fouls by team and half. Officials. Score. |
| Settlement | Yellow 1, red 2. A second yellow counts as its red only. Cards in extra time or after the whistle are left out, as are cards to anyone not on the pitch. Calculated in `settle()` from the raw events, so another settlement convention can be rebuilt without collecting again. |
| Exclusions | 538 cards left out as not on the pitch; 0 unchecked. 144 games had extra-time cards, which are left out. |
| Fouls | Missing for 855 games, all of them qualifying (68% of qualifying games). The pages show fouls per game only where they are known; a missing value is never treated as zero. |
| Referee countries | `_uefa/referee_countries.json`: 330 of 330 referees. Built from Wikidata and from the shared association of each referee's crew; 70 of 70 agreed. Checked: no referee ever has a club from their own country. |
| Market odds | `_uefa/market.json` holds average closing 1X2 odds for 2,577 of 2,578 games, with the margin taken out. `market_upcoming.json` holds the latest pre-match read for upcoming games. |
| Card-market odds | None collected before this batch. See section 5. |

### Pipeline

- **Builder:** `scripts/build_uefa_referees.py`, 1,227 lines, standard library only. It writes 335 pages and a redirect page at every old address.
- **Other scripts:**
  - `uefa_market_match.py`: matches the collected odds to Opta games.
  - The upcoming-odds script: upcoming 1X2 odds.
  - `uefa_ref_influence.py`: variance split and out-of-sample test. Needs numpy, pandas, statsmodels and scikit-learn.
- **No automation:** there is no GitHub Actions workflow. Every update runs by hand or from the two scheduled Claude tasks before the December matchdays. Collecting from Opta needs a real browser page.
- **Checks:** a settlement check by hand against Opta team totals and outside sources. A second-source cross-check of every game's cards is running; it is not part of the repo and its results are not in yet.

### Statistical methods

| Method | Assessment |
|---|---|
| Card index (referee) | Observed ÷ expected per competition-season, pulled toward 1 by 20 average games. The 20 was chosen in a rolling test that predicted each game from the referee's earlier games only. Sound. The test found that a referee's record improves predictions by only about 1%. |
| How evenly matched | Closing 1X2 odds with the margin taken out, then the favourite's chance in 10-point bands. Closing odds are pre-match information, so this is fine for describing games and for pre-match models. Elo is used only as a fallback for the 1 game without odds; it is built from earlier results only (checked in `context()`). |
| Two-legged ties | Legs paired from all knockout games, scheduled ones included. Correct. |
| Referee influence | Crossed random effects fitted by REML. The decomposition is in-sample, and that is stated. The out-of-sample test uses random 10-fold splits, which can let later games inform earlier ones, plus one chronological split, which does not. The chronological result (referee +1.3 points of R²) is the one to quote; rolling validation is still missing. |
| Variance wording | "Pure chance" is now "count noise" in this batch, labelled as a Poisson estimate and set beside the model's residual (4.85 against 4.81). |
| Countries | Club-country index against expected cards by competition-season, venue and favourite/underdog. On the page it now shows raw rates only: the index columns were removed on request. |
| Leakage risks | Market bands use closing odds: fine before kick-off, but not usable for anything predicted earlier than the close. Referee influence random CV: see above. Card index: tested chronologically. No referee appointment is used before it was announced, because the site describes past games only. |

### Site

- **Tabs:** Overview, Appointments, Countries, Referees Rankings, Method.
- **Pages:** 330 referee profiles. The old `/football/uefa-referees/` addresses redirect, and the old `/referees/` list page redirects to the rankings.
- **Overview:** what drives the cards (match balance, two-legged ties), referee influence, more patterns (stage, reds, referee country, early cards, strict and lenient referees, same-country games), statistics and trends, and the methodology.
- **Sorting:** every overview table sorts.
- **JavaScript:** the core numbers on the overview, rankings and countries pages are filled in by JavaScript from embedded data, so search engines see little of them without running it. The profile pages are static HTML.
- **SEO:** sitemap entries; a canonical, title, description and structured data on every page; redirect pages kept out of the sitemap.

## 2. Inventory of existing functionality, against the brief

| Brief section | Exists | Partly | Missing |
|---|---|---|---|
| Overview | Filters, research tables | | Search, coverage indicators, latest matches. Appointments, tiles and competition comparison were taken off on request. |
| Appointments | Page with upcoming games, referee, market line | | First-seen and announcement timestamps, changes, archive, filters, match links |
| Referees | Rankings (sortable, season, competition, minimum games), 330 profiles | Profile splits: season, competition, situation, sides, timing, distribution, match list | Expected cards, uncertainty, lines 3.5 to 6.5, both teams 2+, recent against history, search and nationality filter. Index columns were taken off on request. |
| Teams | | Club rows inside the Countries tab | Club pages, adjusted team effects, both tendencies |
| Countries | Club country (raw rates, clubs per country), referee association table | | |
| Competitions | | Comparison table (taken off the overview) | Competition pages |
| Match Centre | | Match lists on profiles | Match pages, pre-match estimates archive |
| Research | Six-plus panels, referee influence | | Brief's high-priority list (team for/against, match importance, score state, stability, conversion, ...) |
| Methodology | Method section, card counting, index, market bands | | Validation report, variance-attribution derivation page |
| Card-odds archive | | | All of it (started in this batch, see 5) |
| Data engineering | Raw events kept, stable Opta ids, newest-file-wins merge | | Schema validation, integrity checks, update log, automated failure detection |

## 3. Gap analysis: what matters most

1. **Card-odds archive (CR-01).** Nothing existed, and every week without it loses prices for good. Started now.
2. **Automation of results and appointments.** Every refresh needs a browser session, so nothing updates on its own. Appointment first-seen times cannot be recorded, which the market-reaction question needs. Test next whether a headless browser on Actions can read the feed.
3. **Teams.** The data supports it fully. The referee-influence model says clubs carry about 46% of the predictable variation, against 26% for referees, so the site describes the smaller effect in far more detail.
4. **Validation framework.** Rolling chronological evaluation with MAE, RMSE, log score, Brier and calibration for over/under lines. Needed before any expected-cards figure goes on a page.
5. **Static HTML for the core numbers on the overview, rankings and countries pages** (SEO).

## 4. Prioritised plan

| Order | Package | First deliverable |
|---|---|---|
| 1 | CR-01 card-odds archive | Hourly private collector (done in this batch). Then: confirm the settlement rule, and join to Opta ids after the first UEFA matchday. |
| 2 | CR-00/CR-05 automation probe | Headless collection of the Opta feed on Actions. If it works, results and appointments refresh themselves and appointment first-seen times are logged. |
| 3 | CR-04 Teams | Club pages: received and drawn cards, fouls for and against, venue, favourite/underdog, matches. Adjusted effects with partial pooling. |
| 4 | CR-07 validation | Rolling chronological backtest harness; reproduce the current figures; Poisson and negative binomial baselines. |
| 5 | CR-03 rankings and profiles | Expected against observed cards, uncertainty, over lines, both teams 2+ (each needs your decision on the index, see the status file). |
| 6 | CR-06 competitions, CR-09 SEO | Competition pages; static HTML for the core numbers. |

## 5. Card-odds collection feasibility (CR-01)

- **Source:** the book's public offer feed, the one the site already reads for 1X2, and with the same access terms. It lists card markets for top-league games about a day before kick-off.
- **Markets seen on 28 Nov 2026** (56 games kicking off within 30 hours):
  - Total Cards and 1st Half Total Cards, all lines
  - 2nd Half Total Cards
  - Exact Number of Cards
  - Most Cards (1X2)
  - Cards Handicap
  - Each Team Over X Cards (both teams 1+, 2+, ...)
  - Total Red Cards
  - Player card markets
- **Not seen:** team-total card markets as separate markets. "Each Team Over X" covers the both-teams-2+ market.
- **UEFA games:** none of the 54 UEFA games in the next 14 days had card markets yet (the first kicks off 8 Dec), which fits the one-day pattern. The collector records each game every hour from now on and picks up its card markets as soon as they appear. That gives the first observed price, prices 24, 6 and 1 hours before kick-off, and the last observed price.
- **Before or after the referee announcement:** UEFA names referees two or three days before a game, and card markets appear about one day before. So the "before appointment" snapshot will usually not exist with this source. This is a structural limit of the source, not of the collector.
- **Settlement rule:** not published in the feed (the markets are tagged "Cards (BLENDED)"). Confirm it from the book's terms, and check it against settled results, before any research uses these prices.
- **Other sources:** paid odds APIs with card markets and history exist, but they cost money and need your decision. The free odds-comparison sites seen earlier do not carry card markets for these games.

## 6. Risks and blockers

| Risk | Effect | Mitigation |
|---|---|---|
| Opta feed needs a browser | No automatic refresh; no appointment timestamps | Test a headless browser on Actions (next batch) |
| One card-odds source, one-day window | No "before appointment" prices; history depends on one feed staying open | Keep the collector source-agnostic (schema v1); look at a paid API if you approve the cost |
| Card settlement rule of the book unknown | Prices may not match our yellow 1, red 2 count | Confirm from its terms and from settled results |
| Fouls missing for 68% of qualifying games | Foul-based measures are main-competition only | Shown only where known (already the case) |
| Small samples | Most referees have fewer than 10 games | Pooling toward the average, sample labels, minimum-game filters |
| The upcoming-odds script's file name and source URL name the book, in a public repo | Clashes with the no-book-names rule | Move it to the private repo (your decision) |
| Brief against recent requests | See "Decisions" in PROJECT_STATUS.md | Nothing reverted without your answer |
