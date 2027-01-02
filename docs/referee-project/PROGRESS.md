---
# kept in the repo, never published on the website (Jekyll skips files marked published: false)
published: false
---

# UEFA Cards & Referees: progress against the roadmap

The master plan is [ROADMAP.md](ROADMAP.md). This file is the state of the work. It is updated at the end of every development session, and a box is ticked only when the item is implemented **and** validated.

- **Last updated:** 29 Dec 2026
- **Current phase:** all roadmap work that could be done before new data existed is done (12 of 15 steps ticked). CR-08 prospective scoring started on 16 Dec and reruns at every refresh: 72 games are scored, 8–17 Dec (below). Steps 12 and 15 wait for more scored games. The UEFA season-to-season recheck of Step 9 waits for the end of 2026–27. The card-projection Live test is running (18 settled picks, none open, below). Winter break: the next UEFA games are on 19 January 2027.
- **Site:** https://antonisnikolitsopoulos.com/football/cards-and-referees/
- **Code:**
  - `scripts/build_uefa_referees.py` (the builder)
  - `scripts/uefa_*.py` and `scripts/uefa_referees_collect.js`
  - `tests/test_uefa_settlement.py`
  - `.github/workflows/cards-referees.yml`
- **Other records in the repo:**
  - `_uefa/PROJECT_STATUS.md`: the earlier CR-00 to CR-09 brief.
  - `_uefa/AUDIT_PHASE1.md`: the Step 1 audit.
  - `_uefa/VALIDATION.md`: model tests.
  - `_uefa/CROSSCHECK.md`: the second-source card check.
- **Private side:** `nikolitso/BettingSignal` `cards-referees/` (card-odds collector, upcoming 1X2 reader) and its `card-odds` branch (prices and pre-match forecasts).

## The 15 roadmap steps

A ticked box means implemented and validated. "Partly" lists exactly what exists.

- [x] **1. Audit the existing implementation.** `_uefa/AUDIT_PHASE1.md` classifies every component (PR #100, merged 29 Nov 2026).
- [x] **2. Card settlement accuracy:**
  - `card_status()` holds the rule in one place. All 2,578 games settled identically before and after (11,415 units).
  - `_uefa/card_ledger.json` keeps every card event with its eligibility, units, exclusion reason and quality flags. The raw files are never changed.
  - 17 settlement tests cover the brief's scenarios 1–10 and run before every build.
  - Ambiguous cases are flagged, not guessed: 7 cards at the same second as a substitution, and 2 bench bookings of players who came on only in extra time.
- [x] **3. Referee comparison benchmark:**
  - The appointment-weighted competition-season benchmark existed and is now documented.
  - Leave-one-referee-out was tested: it moves a benchmark by 0.006 on average and never by more than 0.038, so it was not adopted.
  - Referee Card Index (D8): live on every referee profile, with its 90% range (PR #102, merged 29 Nov 2026). It is described as competition-season-adjusted only.
- [x] **4. Uncertainty and sample reliability:**
  - The Student-t 90% range replaced the normal range. In resampling, the normal range covered the true mean only 77–86% of the time with 10 or fewer games; t covers about 90% at every n, and bootstrap did worse.
  - The five sample labels are live, and the Card Index carries the same range on its own scale.
  - CAx intervals are computed (`_uefa/cax.json`) but not published (D10).
  - The rankings page says that a few tenths of a card apart is not a meaningful difference (29 Nov 2026).
- [x] **5. Match balance classification:**
  - Margin-free 1X2 chances, with the favourite taken as the higher win chance, were already correct. The continuous chances are stored (`_uefa/match_context.json`), and the bands are renamed (D9).
  - Upcoming games now also keep the margin, the number of books and the price status (BettingSignal PR #18). Past games have the fair chances only.
  - Relationship (`_uefa/ANALYSIS_STEP5.md`): cards stay level at about 4.5–4.9 until the favourite's chance reaches about 65%, then fall to 3.3 at 85%+. Most of the fall is the favourite's own cards (2.3 to 1.3).
  - By the fixed rule, a linear term predicts as well as the quadratic, spline or band forms. The draw chance and a separate qualifying slope add nothing.
- [x] **6. Two-legged tie analysis:**
  - The exact first-leg score, the second-leg hosts' goal difference (from leading by 3+ to trailing by 3+) and the other leg's id are stored.
  - All ties are paired since the backfill (0 unpaired).
  - Analysis done (`_uefa/ANALYSIS_PHASE2.md`): second legs +0.65 card units on first legs; live ties (hosts level or trailing by 1–2) +0.45 to +0.69 over the competition × band average; settled ties (3+) no lift or below; first-leg cards do not predict second-leg cards (r 0.04 over 773 ties). The public table keeps leading / level / trailing, as the roadmap asks.
- [x] **7. Officiating profiles from fouls:**
  - Profiles show fouls per game (home and away), card units and yellows per 100 fouls (totals over totals, with the number of games behind them) and the all-referee figure.
  - Persistence: split-half r 0.3–0.5 for cards, fouls and cards per foul; about 0 for home share and reds. Season to season is not measurable yet (17–21 referee-seasons, intervals ±0.4).
- [ ] **8. Cards Above Expected (CAx).** Built and validated, not published:
  - The model (`scripts/uefa_cax.py`) is refitted monthly on earlier games only; blocks were kept by a fixed rule (gain over 2 se on the tuning window). Chosen: competition-season + market chances + tie state (model D).
  - On 2026–27: log score +0.0267 over the competition-season average (2.8 se), RMSE 2.195 down to 2.142. Stage adds nothing. Clubs are just short of the rule (1.5 se).
  - Open: every model over-predicts by 0.2–0.3 cards (falling card levels), so a trend term is next.
  - Referee CAx correlates 0.98 with the competition-season gap behind the Card Index, so it stays off the site (D10, user, 29 Nov).
- [x] **9. Persistence research.** Done 29 Nov 2026 on the four domestic leagues, 2018–19 on (`_uefa/ANALYSIS_STEP9.md`, `scripts/leagues_step9.py`, rules fixed before the run):
  - 12,044 games, 191 referees, 527 season pairs at 8+ games (72 at 20+).
  - Season to season, Pearson r:
    - card level against the league-season average: 0.34–0.44;
    - against league-season plus market: 0.35–0.44;
    - raw: 0.52–0.61, inflated by league differences;
    - fouls per game: 0.70–0.77;
    - cards per 100 fouls: 0.34–0.38;
    - games with a red: 0.21–0.31;
    - home share: about 0.
  - Prediction of unseen games: the referee's history improves the log score by +0.0127 (se 0.0020, 6.5 se) on 4,815 report games. The best form is a 365-day half-life with k 20. There is no gain with fewer than 10 earlier games.
  - Domestic league v UEFA Card Index: r −0.01 (28 referees, interval ±0.45), so no evidence of carry-over. UEFA qualifying v main: r 0.38.
  - Earlier UEFA-only work (Phase 2–4) stands: split-half for cards, fouls and ratios; CAx split-half 0.41 / 0.47 / 0.38; red-card split-half 0.28.
  - Still open, as a recheck: UEFA season-to-season pairs when 2026–27 ends.
- [x] **10. Statistical shrinkage:**
  - The Phase 4 comparison on top of model D covers no referee, raw, fixed k, empirical Bayes, current season and recency decay (`_uefa/ANALYSIS_PHASE4.md`).
  - The raw average hurts (log score −0.16). All shrunk methods give about +0.005 to +0.007 (RMSE −0.013).
  - By the fixed rule the referee does not add value: the best method, fixed k = 20, reached 1.75 se. The recency-weighted versions pass 2 se in both windows. CR-08 should decide between them.
  - Empirical Bayes puts the true spread between referees at about ±9% (τ² 0.0086).
- [x] **11. Data transparency and quality assurance:**
  - A Data coverage block on the Method section is recounted every build.
  - `scripts/uefa_integrity.py` runs after every build and writes `_uefa/integrity.json`: 12 checks, all clean after the backfill.
  - Raw files are never overwritten; the newest copy of a match wins, and disagreeing copies are reported.
- [ ] **12. Card-market odds foundation.** Structure done, validation waits for data:
  - Collection is live: every card market for UCL, UEL and UECL games in the next 14 days, hourly, append-only, with the first price flagged, on the private `card-odds` branch (CR-01).
  - Schema 2 (BettingSignal PR #18) puts a `settlement` field on every price row, "unverified" until the book's rules are checked for that market; nothing is guessed.
  - Open: the book had not opened card markets for the 9–11 Dec games by 29 Nov (162 event rows, 0 card prices). Then: check the book's settlement rules and join prices to settled results.
- [x] **13. Public pages:**
  - Competitions tab, team and match pages, SEO and accessibility pass, Data coverage, Card Index, foul profile.
  - A By season table on every referee profile: games, cards, benchmark, Card Index, yellows, reds, fouls and cards per 100 fouls.
  - Match-context breakdowns (balance bands, first and second legs) were already in Game situations.
  - Not added: uncertainty charts and rolling averages beyond the last 10 games. A plain range and labels were judged clearer.
- [x] **14. Methodology page:** rewritten 29 Nov 2026.
  - Three kinds of numbers: descriptive, context-adjusted (the Card Index only) and predictive (none published).
  - Sections: games, counting, comparing referees, reading the numbers, match balance, two-legged ties, fouls, data and updates, coverage.
  - Three expandable technical notes: edge cases and checks; why only competition and season; the range and persistence.
  - It describes the real code, and nothing unpublished is presented as live.
- [ ] **15. Backtesting and acceptance criteria.** Partly done:
  - CR-07 rounds 1–3: chronological, earlier-dates-only predictions; MAE, RMSE, bias, log score, Brier and calibration; a paired standard error and a rule fixed before each run.
  - Open: the brief's model table (overall average to shrunk referee), by competition, season, band and stage, plus prospective scoring after 8 Dec (CR-08).

## Completed tasks (29 Nov 2026)

- **Collector paging bug fixed (PR #100).** The feed was read one page of 400 games per competition-season, so 18 UECL qualifying first legs (2024–25 and 2025–26) were missing. The backfill run on 29 Nov collected 818 games, and the site now has 2,596 games.
- Card ledger, match context, settlement tests, integrity checks, Student-t ranges, sample labels and Data coverage (PR #100).
- Second-source card cross-check: after two fixes (cards after the final whistle, and bench bookings of players who came on), the sources agree on 98.5% of team-sides (`_uefa/CROSSCHECK.md`).
- Closing odds re-matched from the 28 Nov odds file: the 18 backfilled UECL qualifying games now have odds (coverage 2,595 of 2,596); no existing game changed.
- Steps 4, 5 and 12 (structure): Step 5 relationship and shape test (`_uefa/ANALYSIS_STEP5.md`), the rankings noise note, the card-price settlement field and 1X2 margin storage (BettingSignal PR #18).
- Steps 13 and 14: By season table on referee profiles, Method section rewritten (three kinds of numbers, technical notes).
- Phase 4 batch 1: level-bias fixes tested (none adopted by the rule) and the Step 10 referee weighting comparison (`scripts/uefa_phase4.py`, `_uefa/ANALYSIS_PHASE4.md`).
- Phase 3 batch 1: Step 8 CAx reference model, chronological and with a fixed selection rule (`scripts/uefa_cax.py`, `_uefa/ANALYSIS_PHASE3.md`, `_uefa/cax.json`).
- Phase 2 batch 1: Step 6 tie analysis and Step 7 foul profiles (`scripts/uefa_phase2.py`, `_uefa/ANALYSIS_PHASE2.md`).
- PR #101 (band names, D9), PR #102 (Referee Card Index, D8) and PR #103 (these documents and `.claude/CLAUDE.md`), merged.
- CR-06 competition pages, CR-09 SEO and accessibility pass, CR-07 round 3 (home/away and yellow/red variants tested, none adopted).

## Presentation change (3 Dec 2026, outside the 15 steps)

The sports website redesign (shared menu with a phone version, new wording on the landing pages) is in the same
pull request as this note. For this section it changes presentation only:

- every page gets the new shared menu (`scripts/head_nav.py`), written again at each build by `scripts/seo_meta.py`;
- on the UEFA landing page, `scripts/sports_copy.py` rewords the first heading, the intro and two labels
  ("What is linked to more cards?", "Referee rankings");
- no data, settlement rule, model or page address changes. Settlement tests: 17 of 17 pass.

Checked in a local preview at 320, 390 and 1280 px: no sideways scroll added, no text under 14px.

## Presentation changes (1-8 Dec 2026, outside the 15 steps)

- **Stopped referees** (1 Dec, `scripts/build_league_cards.py`): the domestic league rankings and referee profiles mark a
  referee "Stopped" when he has no league game this season and no appointment, and every league he worked in has 50+
  played games this season. 32 referees marked at the time.
- **Countries page by region** (8 Dec, on request, `scripts/build_uefa_referees.py`): the country table is grouped into
  seven regions (British Isles, Northern Europe, Western Europe, Central Europe, Balkans, Mediterranean, Eastern Europe
  and Caucasus), each with a row adding up its listed countries; an "All countries" button gives the flat table back.
  The region list is written out in the page's method text. Grouping only; no figures change.
- **Monaco counts as French** (8 Dec, on request): a club's country is the country of its league, so Monaco's games now
  count for France on the Countries page, team pages and the same-country flag (`LEAGUE_COUNTRY` in the builder).

- **Referee profiles by the clubs' region** (8 Dec, on request): a table of the referee's games with a club from each
  region (cards per game, competition average, cards to the region's clubs and to their opponents, YC and RC). A game
  between two regions counts in both rows (`region_panel`).
- **Sortable referee tables and the * note** (8 Dec, on request): every table on a referee profile sorts by a click on
  its heading (dates sort as dates through `data-v`; the shared sort script now sorts every tbody). The note under
  "Every game" now explains the * fully: a card not counted (staff, unused or substituted player, after the whistle).
- **Countries page by UEFA ranking** (8 Dec, on request): a third layout groups countries by the UEFA association
  ranking (five-season coefficient): Top 5, High (6–15), Middle (16–30), Low (31–55), rank shown by each country.
  `UEFA_RANK` is a fixed list taken from the ranking of late Nov 2026; refresh it at the end of each season.

- **Referee profiles by the clubs' UEFA ranking** (8 Dec, on request): a second table next to the region one, the same
  figures by UEFA association ranking tier (Top 5, High 6–15, Middle 16–30, Low 31–55); `region_panel(..., tiers=True)`.

- **Three regions** (8 Dec, the owner's split): the seven regions are replaced by Southern-Mediterranean, Central-East
  and Northern, on the Countries page and referee profiles. Kosovo and Gibraltar, not in the owner's list, are placed in
  Southern-Mediterranean.

- **League referees: In Europe by region** (8 Dec, on request, `scripts/build_league_cards.py`): the In Europe block on a
  domestic league referee's page gets the same region table for the referee's UEFA games (47 of 135 league referees
  have UEFA games). League games are not split by region: both clubs are from one country. Method updated.

- **Clickable region and tier rows** (8 Dec, on request): on UEFA and league referee pages a click on a region or tier row
  opens that group's games (date, clubs, score link, cards) under it; sorting keeps them under their row (`REGION_JS`).

Settlement tests pass. Checked in a local preview at 1200 and 375 px: no sideways scroll, no console errors from the page.

## Font sizes to 14px (15 Dec 2026, site check, outside the 15 steps)

The site check (`scripts/qc.py`) found text under the site's 14px floor on every page of this section (about
14,400 reports). Presentation only, no data, rule or model change:

- `scripts/build_uefa_referees.py`: table headers 13.5px, country names .9em, bar labels 13px (10.5px on phones),
  chart axis 13.5px, tags 13px, projections table headers 12px and 11px, its numbers 13.5px and its phone labels 12px,
  all now 14px (`max(14px, .9em)` for the country names);
- `scripts/build_league_cards.py`: the "stopped" pill 12px to 14px;
- `scripts/uefa_card_lines.py`: the card-line table headers on phones 11px to 14px.

Validated: all pages rebuilt locally, then checked: no text under 14px left (the remaining reports are 3 wording
items, kept for a separate change). Referee, match, league referee, projections and card-line pages checked at
1200, 830, 740 and 375 px: no sideways scroll added; phone tables still scroll inside their own box as before.
The live pages change at the section's next build.

## Wording: "the market" (16 Dec 2026, site check, outside the 15 steps)

The three wording items the site check kept from the font change, with the owner's approved text. Presentation only,
no data, rule or model change:

- `scripts/build_uefa_referees.py`: "with the bookmaker margin taken out" is now "with the market's margin taken
  out" (main page); "Bookmakers' rules differ, so check..." is now "Markets settle cards differently, so check..."
  (How it works);
- `scripts/build_league_cards.py`: the same margin sentence, twice on the Leagues page.

Validated: the three built pages carry the same text as the builders; the site check finds no problem on them; site
tests pass (147). The section's next build writes the same text.

## Conference League market ratings (page 10 Dec 2026; European Cups on 11 Dec only, Conference League again the same day; on request, outside the 15 steps)

A page of its own, `/football/conference-league/`, that reuses this project's games and 1X2 chances. Nothing in the Cards
and Referees section, its settlement or its models changes.

- **Code:** `scripts/uecl_ratings.py` writes `football/conference-league/data.js`; `index.html` there is kept by hand.
  `cards-referees.yml` runs it after the build (`continue-on-error`, so it can never stop this section's refresh).
  Tests: `tests/test_uecl_ratings.py`.
- **What it shows:** each team's season rating (least squares on the goal margins in earlier prices) against the rating in
  the round shown, and model odds next to the opening and the latest or closing odds, all without the margin.
- **Opening prices:** `_uefa/uecl_open.json` keeps the first price read for each game and never overwrites it. Matchday 5
  was recovered from the site's history (first read 28 Nov, two days after matchday 4).
- **Validation** (`uecl_ratings.py --backtest`): 828 UCL, UEL and UECL games, each from earlier rounds only. Log loss: model
  0.9549, average closing price 0.9222. 468 picks at 10%+ value: ROI −19.1% (5% margin assumed). No picks are published.
- **Closing prices (10 Dec, on request):** `uefa-closing.yml` reads the 1X2 chances of every UCL, UEL and UECL game five
  minutes before kick-off into `_uefa/market_close.json` (`scripts/uefa_closing.py`). It starts after each hourly card odds
  run. `last_reads()` in the builder gives the newer of this and the three-hourly reading, so the Cards and Referees
  section uses the closer price too. Tests: `tests/test_uefa_closing.py`.
- **Limitations:** from matchday 5 on there is one price source. If the reading before kick-off fails, the closing price is the
  last three-hourly one. No opening prices exist for past seasons.
- **Tabs, edge and picks (10 Dec, on request):** the page has Rating, Projections, Picks, Live test and How it works tabs.
  Projections shows home and away edge v opening = model chance x opening odds with a 5% margin put back - 1. Picks: home
  or away at 10%+ (the backtest's cut-off, so the owner can change it). The model for a game uses only the rounds before
  its own, so a pick shows as soon as its opening price is read. Picks are logged once in `_uefa/uecl_picks.json`
  (saved by cards-referees.yml) and never changed; the Live test settles them on the 90-minute score at the opening and the
  closing price, both with the 5% margin. Picks first worked out after kick-off (matchday 5) are marked. Tests: 15 pass.
  Unproven: the closing-price backtest was −19%, and the opening-price test has 18 games so far.
- **Pick rule changed (10 Dec, owner, after the PropsData-style drift test):** the FAVOURITE of a price reading with 10%+
  edge at the opening or any later reading before kick-off; first qualifying reading = price taken. Live test shows CLV
  (fair odds taken / fair close - 1) with ROI at price taken and at close. Drift test on the git history of
  `_uefa/market_upcoming.json` (54 UCL/UEL/UECL games, one matchday): favourites at 10%+ edge CLV +2.2% (se 2.0%), underdogs
  priced 0.2+ goals below form −5.4% (se 2.5%): direction only. The matchday 5 log was rescored from every saved reading
  (all marked "worked out after kick-off"): KuPS, Lugano and Pafos dropped (not favourites), Gent kept; Craiova, Red
  Star, Trabzonspor, Brighton and Twente added. Tests: 17 pass.
- **Pick rule revised the same evening (owner):** the favourite at the OPENING price with 5%+ edge at that price; later
  readings never make or change a pick. Matchday 5 rescored: Craiova, Freiburg, Red Star, Brighton, Twente, Gent (all
  marked after kick-off); CLV +3.4% on 6. `data.js` is committed with the change (Codex on PR 318), so the page never shows
  picks of an old rule. Tests: 17 pass.
- **Match cards (10 Dec, owner, after the PropsData screenshots):** on Projections, one card per game, favourite first:
  each team's rating in each earlier game (price margin with the opponent's season rating and home advantage taken out),
  season rating, rating now; matchup gap at season level and in the price now; a "check team news" note when they differ
  by more than normal movement. Checked against the screenshot: Atalanta MD1-4 0.80/1.10/1.12/1.06, season 1.02 (theirs
  0.87/1.14/1.05/0.99, 1.00). Tests: 18 pass.
- **Clearer tables (10 Dec, owner):** Rating table = season rating, expected goal margin in this game (season level, price,
  difference) and chance to win (season level, price), with a worked example; Projections = Model, Opening, Closing and
  Edge v opening, home and away only. Match-card note names the favourite and the direction (Codex). PRs 321, 322.
- **Model v opening line scoreboard (10 Dec, owner: "check if the model beats the opening line"):** top of the Live test;
  every played UCL/UEL/UECL game with an opening price read before kick-off, log loss of model, opening and closing; model
  minus opening per game with its standard error. `_uefa/uefa_open.json` keeps UCL and UEL opening prices (back-filled
  from git history since 28 Nov). First reading: 37 games, model 1.025, opening 1.007, closing 0.972, model v opening
  −0.018 ± 0.026: no clear winner; Conference League alone +0.060 ± 0.028 on 10 games. PR 323. Tests: 20 pass.
- **Renamed European Cups (11 Dec, owner: "rename the site to European Cups and have 3 pills"):** `/football/european-cups/`,
  with Champions League, Europa League and Conference League pills that switch every tab (`#cup=ucl|uel|uecl&view=…`);
  each competition rated on its own games, with its own picks log (`_uefa/ucl_picks.json`, `uel_picks.json`,
  `uecl_picks.json`). `/football/conference-league/` redirects to the Conference League pill. Menu, homepage card
  (Record · ROI · open picks over all three), sitemap, llms.txt and the workflow step renamed. First build: UCL and UEL
  matchday 6, 5 picks each, all worked out after kick-off from opening prices read before it. PR 324.
- **Odds cap (11 Dec, owner: "Picks are favs at opening line under 2.00 with edge 5% plus"):** a pick must also be priced
  under 2.00 at opening (5% margin put back). Logged picks rescored once: dropped Feyenoord (2.38, UCL); Milan (2.02),
  Salzburg (2.03), Lech Poznań (2.59) (UEL); Craiova (2.43), Gent (2.19) (UECL). Kept 4 UCL, 2 UEL, 4 UECL. Tests: 21 pass.
- **Conference League only again (11 Dec, owner: "remove Champions League and Europa and test Conference League from the
  first year"):** UCL and UEL pills, picks logs and `uefa_open.json` removed; name and address stay European Cups. History
  test from the odds-history site's results pages (all six seasons, average closing odds, file kept outside the repo): 447
  main-competition games since 2021-22, model from earlier rounds only (group stage rated per group). Log loss model 0.983 v
  closing 0.955; 2021-22 the only season the model was better (0.954 v 0.981). Favourites 5%+ edge at close: under 2.00
  55 bets +0.1%, 2.00-2.50 42 bets +9.4% (se 17%), 2.50-3.00 17 bets -8.2%; every favourite under 2.00 -7.2%. Nothing
  significant; rule unchanged (under 2.00). Live scoreboard, Conference League: 18 games, model v opening +0.036 ± 0.027.
- **Opening-price research (11 Dec, owner: test the PropsData idea "across seasons", "in singles"; data only, nothing on
  the page):** opening and closing prices of each book were read from the odds-history site's game pages for 726 of the
  744 main-competition games, 2021-22 to 2025-26 (files kept outside the repo; 1xBet removed on the owner's request, never
  used). Season level from earlier weeks' closing prices; a favourite the opening price rates 0.15+ goals below its season
  level gains CLV of +6% to +10% (every favourite +2% to +3%), positive in every season, and the close takes back about a
  fifth to two fifths of the opening gap. At the best opening price of bet365, BetInAsia and Unibet: 164 bets, close-implied
  ROI +5.0%, actual ROI −4.6% (se 7.3%), every favourite −1.6%; profit only in 2025-26. Season-low favourites and fading an
  opponent that rose on recent results add nothing that holds. Verdict: the move to the close is real; five seasons of
  results do not confirm a profit. No rule change.
- **Renamed Conference League (11 Dec, owner: "rename it to Conference League"):** back at `/football/conference-league/`
  (`data.js` moved there); `/football/european-cups/` redirects to it with the hash kept. The pill bar is hidden while one
  competition is shown. Menu, homepage card and live marker (`conference-league`), sitemap, llms.txt, workflow step and
  scripts renamed; the shared menus are rewritten by Site · Person sync after the merge. Tests: 21 pass.
- **Rating tab one column (11 Dec, PR 331, owner: "market rating just one column, no next match nothing more"):** Team and Market rating only.
- **Team chart on match cards (11 Dec, owner: "per team estimation like in the SS with our model based on our odds"):** SVG per card on Projections: rating per earlier game, dashed season level, price now, model diamond (= season level); table kept on phones.
- **Backtest tab, every season (11 Dec, owner: "the most important part"):** `scripts/uecl_backtest.py` replays 2021-22 to 2025-26 week by week with the live rule (favourite at opening, under 2.00 with 5% margin back, 5%+ edge), model from earlier weeks' closing prices only, groups rated separately before 2024-25. History `_uefa/uecl_history.json` (727 games after 4 misdated copies were removed, 723 with opening = average of three books' first prices, no book names; fixed file; extra-time and penalty games settled on their 90-minute score, Codex review). Result: 67 singles, 38-29, ROI -6.8% at opening (se 10.2%), -14.5% at closing, CLV +9.6%; log loss model 0.967 v opening 0.952 v closing 0.937 (opening beats the model). Profit only in 2022-23 (+7.9%) and 2025-26 (+20.9%). Tests `tests/test_uecl_backtest.py`. Partial: rule unchanged; the 5% margin assumption makes the edge stricter than at a best price (Trabzonspor MD5: +3.3% at 1.51, about +7.5% at a 1.57 best price).
- **Best opening price (11 Dec, owner: "yes, use the best opening price", option 1 after Novibet was found unreadable):** Novibet is behind bot protection (403 to plain requests even from Greece, scrambled odds calls) and Oddsportal blocks Greece and never listed it, so no Novibet prices. MARGIN is now 1.036, the median margin of the best of three books' opening prices over 726 games (was a typical 5%); the live feed has one book (~5.3%), so live it stays an estimate. Backtest takes the actual best opening odds (history field b): 65 picks, 36-29, ROI -8.9% at opening (se 10.3%), -15.9% at closing, CLV +8.1%; profit only 2022-23 (+21.4%). Live: the next workflow run adds Getafe v Inter d'Escaldes MD5 (+6.4%, marked after kick-off); Trabzonspor MD5 still short (+4.7%).
- **Backtest first (11 Dec, owner: "The backtest in the most important"):** PRs 329-334 merged; the Backtest tab is now the first tab and the page opens on it (Rating second; #view=rating links still work). The 11 Dec 09:07 UTC run rebuilt data.js at the 3.6% margin.
- **Start after four games (11 Dec, owner: "Start after 4 matches"):** a pick needs both teams to have played four games of the season (PICK_GAMES = 4, counted per team, so a postponed game played alone in its own week, e.g. Maccabi Tel Aviv v Zorya 2023-24, no longer counts as a round; Europa League drop-ins wait for four Conference League games). The model and the Rating tab still start after three rounds. Backtest: 51 picks, 28-23, ROI -9.5% at opening (se 11.7%), -15.7% at closing, CLV +7.8%; profit only 2022-23 (+27.5%). Live: no logged pick affected (all matchday 5-6); local run keeps the 9 picks.
- **Backtest becomes the rule-setting study (11 Dec, owner: "Let start from 2024-25 ... projection on all matches in Round 5,6 and then in the knockouts ... section per odds range, per round, per edge ... drop 10,11,12 for now and we will set them later"):** rules 10 (favourite only), 11 (under 2.00) and 12 (5%+ edge) are dropped from the Backtest; the live Picks tab keeps them until the new rules are set (no live round until the February knockout play-off). The study covers 2024-25 and 2025-26: 162 games (matchdays 5-6 and every knockout game, both teams 4+ games played), every side (home, draw, away) a bet at the best opening odds. Page: Bets filter (favourites and underdogs / favourites / underdogs / draws) and Edge-at-least filter (any / 0 / 5 / 10%), tables by odds range, round and edge, log loss, every game with model, opening, closing odds and edge. Rijeka v Sparta Prague (24 Oct 2025, no prices on record) added to the history as played only. First read: favourites +9.3% at opening (162, se 7.7%), +2.0% at closing, CLV +3.8%; underdogs +3.2%, CLV -6.9%; draws -13.5%; favourites with 5%+ edge 53 bets +14.2%, +0.5% at closing, CLV +6.0%. Small samples: rules still to be set by the owner.
- **Positive edge only (11 Dec, owner: "By edge for sure we have to go with positive only so please i want bands from 0%"):** PRs 335-337 merged and live. The study now counts only bets with 0%+ edge: Edge-at-least filter 0 (default) / 5 / 10 / 15 / 20%, edge bands 0-5, 5-10, 10-15, 15-20, 20-30, 30%+. Favourites and underdogs at 0%+: 142 bets, +14.5% at opening (se 14.8%), +5.4% at closing, CLV +5.2%; favourites 83, +8.1%, -3.6% at closing, CLV +7.4%; draws 42, -27.8%.
- **No draws (11 Dec, owner: "Draws should be dropped, I never bet on the draw"):** PR 338 merged. The study has home and away bets only (2 per game, 324 in all); the Draws filter is gone; Every game still shows the draw price but edge only for home and away. Totals at 0%+ unchanged: 142 bets, +14.5% at opening, +5.4% at closing, CLV +5.2%.
- **Knockout legs (11 Dec, owner: "break into first leg and 2nd leg, so Knockout play-off Leg 1, Knockout play-off Leg 2 and so on"):** PR 339 merged. The By round table and Every game list each knockout leg on its own: Knockout play-off, Round of 16, Quarter-finals and Semi-finals Leg 1 and Leg 2, then the Final (one week per leg in the history).
- **In-play closing prices fixed (11 Dec):** PRs 339-340 merged. Found while adding average closing odds: 12 games of 12 Dec 2024 (2024-25 matchday 5) had 'closing' prices read during the match (e.g. Omonia v Rapid away win 39% at opening, 1% at 'closing'). Replaced in _uefa/uecl_history.json by the three books' average closing price without the margin; the other 711 priced games agree with the books' closing (within a ratio of 1.6). This also fed the model's ratings for 2024-25 matchday 6 on. After the fix: model log loss 0.956 v opening 0.957 v closing 0.946 (was 0.975 / 0.957 / 0.905); at 0%+ edge 135 bets, +19.9% at opening (se 18.9%), +15.7% at closing, CLV +4.9%; favourites 74, +16.7%, +8.5% at closing, CLV +5.2%. Test: no outcome with a 10%+ opening chance closes below 30% of it.
- **Average closing odds (11 Dec, owner: "avg odds are opening? I want also a column with closing"):** the odds-range, round and edge tables show Average opening odds and Average closing odds (closing price with the 3.6% margin put back); both hidden on phones under 480px. At 0%+: all 3.92 opening v 3.69 closing.
- **Bet lists (11 Dec, owner: "Link on number of bets should lead to the bets list"):** every bet count in the odds-range, round and edge tables is a link to a new **The bets** section (below By edge), which lists those bets: game, bet (team, home/away, favourite/underdog), opening and closing odds, edge, result. It follows the side and edge buttons; "Show every bet" goes back to all of them. Checked: 2.00 to 2.99 lists 39 bets, 25 won, as the table says.
- **Odds buttons (11 Dec, owner: "Odds range to be in pills below bets pills and above edge pills"):** a third filter row, **Odds** (All odds, Under 1.50, 1.50 to 1.99, 2.00 to 2.99, 3.00 to 4.99, 5.00 and over), sits between Bets and Edge at least. It filters the pills, By round, By edge and the bets list; By odds range keeps every range, as By edge keeps every edge. Checked: 2.00 to 2.99 gives 39 bets, 25-14, +57.0% at opening, +41.7% at closing.
- **Live edge floor 0% (11 Dec, owner: "Bring matches with edge 0% +. Check for the opening lines"):** `EDGE` 0.05 -> 0.0; the other live rules stay (both teams 4 games, the favourite at the opening price, under 2.00 with the margin put back). Page: `C.edge??.1` (with `||` a 0 floor would have read as 10%), Picks rule line and How it works say "an edge of 0% or more". Opening lines checked: all 34 games of matchdays 5 and 6 have an opening price read before kick-off (matchday 5 on 28 Nov, matchday 6 on 11 Dec). New picks: matchday 5 Trabzonspor v Jablonec (+4.7%, won 2-0) and Lincoln v Midtjylland (+2.6%, won 0-4), both marked as worked out after kick-off; matchday 6 Atalanta, Jablonec, Monaco (+1.0% to +1.3%). Riga v Atalanta stays out (-0.1%). Local rebuild: 14 picks, matchday 5 record 5-2 (+7.7% at opening, +0.3% at closing, CLV +3.2%). Data files left to the workflow.
- **Live test first (11 Dec, owner: "First section should be the live test"):** Live test is the first tab and the page's default view; Backtest second. Inside the tab, the Live test table comes before Model v opening line.
- **Live test like the Backtest (11 Dec, owner: "In live test I want the same pills and tables with backtest"):** the Live test tab has the study's pills (bets and record, ROI at opening and closing, CLV, open picks), Odds and Edge at least buttons, By odds range / By round / By edge tables (settled picks; average opening and closing odds, ROI with its standard error, CLV) and bet counts that list those picks in **The picks**. No Bets (favourite/underdog) row: the rule only picks favourites. Backtest buttons now scoped to their own tab. Checked: 7 settled picks, 5-2, +7.7% at opening, +0.3% at closing, CLV +3.2%.
- **Teams with no price yet (11 Dec, owner: "4 teams have no rating"):** the Rating table listed only teams of priced games, so Twente, Kairat, Borac and Riga (matchday 6 games Twente v Kairat and Borac v Riga, no price yet) were missing. Every team of the round with a season rating is now listed; the price fields stay empty. Local rebuild: 36 teams (Twente +1.05, Riga -0.53, Borac -0.69, Kairat -0.79). Test added.
- **Overview table: model odds and Edge (16 Dec, owner: "model in odds and add a column edge"):** on the Overview tab the Model column of Open picks now shows the model's odds (it showed the chance in %), and an Edge column follows it; Latest settled picks get the same two columns. Page only (`Overview.html` already takes `edge` and `settledCols`); checked at 1200px and on a phone, no sideways scroll.
- **Team Ratings name (11 Dec, owner: "rename this to Team Ratings"):** the Rating tab and its heading are now Team Ratings; the How it works mentions follow. The link #view=rating is unchanged.
- **Live rule: favourites at 2.00 or more (16 Dec, owner after the test of favourites at 2.00 or more, noted further down: "Yes, change it"):** the price cap is turned round. A pick is now the favourite at the opening price, priced 2.00 or more there (3.6% margin put back, the price as shown), edge 0%+, both teams with four games played (`MIN_ODDS` replaces `MAX_ODDS`; data.js carries `min`). The pick log was rescored once: all 15 logged picks were under 2.00 and were taken out (7 settled on matchday 5, record 5–2; 8 open on matchday 6). New log: Craiova (2.47) and Gent (2.22) on matchday 5, both won and marked as worked out after kick-off; CSKA Sofia (2.03), Lugano (2.30), Brighton (2.11) and Red Star (2.68) open on matchday 6, logged before kick-off. Page: rule text, rule card (its backtest now 32 picks, 21–11, ROI +56.3% at opening, +41.0% at closing), How it works with a "Why 2.00 or more" paragraph, and the Overview idea text (`assets/overview.js`). Tests updated (33 pass). The Backtest tab is unchanged: it applies no rule.
- **Three ideas tested (16 Dec, owner: "Yes, test 1 to 3"; research only, no rule or page change):** on `_uefa/uecl_history.json` (five seasons, best opening odds, equal stakes, 90 minutes), model replayed from 2021-22 (298 games where both teams had 4+ games).
  - **1. The model says where the price goes: the price move holds, the profit does not.** The closing price moves 36% of the way from the opening price to the model (slope +0.36, se 0.05; positive in each of the five seasons, +0.09 in 2023-24). Favourite with 5%+ edge: 93 bets, return if the closing price is right +4.8% (every favourite -0.9%), but ROI +3.9% at opening (se 10.7%) against +4.7% for every favourite, and a loss in three of five seasons. The live rule (favourite under 2.00, edge 0%+) over five seasons: 85 bets, ROI -12.8% at opening (se 8.5%), -15.5% at closing. Favourites at 2.00 or more: 123 bets, +17.3% at opening (se 10.6%), +11.9% at closing, a profit in three of five seasons: a lead, not proven.
  - **2. Second legs, the first-leg loser: strong in the Conference League, not confirmed elsewhere.** Conference League, 84 second legs: won 38 against 29.7 expected by the closing price (z +2.1), ROI +52.6% at opening (se 27.0%), +53.0% at closing; all of it from first legs lost by two or more (won 17 of 33, 9.2 expected, z +3.3); +16.5% without the three longest winners. Independent check at closing prices on the 567 other UEFA second legs on file (Champions League, Europa League and all qualifying rounds, 2024-25 to now): first-leg loser won 204 against 185.4 expected (z +1.85), ROI -2.2%; lost by two or more: 83 of 279 against 78.3 expected (z +0.7), ROI -10.6%. Verdict: at most a small tendency, below the margin; no rule.
  - **3. Last matchday, teams with nothing left to play for: fails.** A team is settled when its place (through or out) cannot change, from points only. Conference League, five seasons: the live team against a settled team won 12 of 29 against 16.3 expected (z -1.95), ROI -38.8% at opening (se 15.4%), the opposite of the idea. Check on the Champions League and Europa League last matchdays (2024-25, 2025-26): the live team won 15 of 23 against 12.5 expected (z +1.2). All three league phases together: 16 of 32 against 16.5 expected. The price already carries it; no rule either way.
  - About 60 cuts were read in all, so one or two results beyond two standard errors are expected by chance.
- **Favourites at 2.00 or more (16 Dec, owner: "Test favourites at 2.00 or more"; research only, no rule or page change):** the lead from the test above, now on every Conference League game with prices and with an independent check. The model is not needed for it.
  - **Conference League, five seasons, 723 games (favourite by the opening price, best opening odds, equal stakes):** favourite at 2.00 or more: 318 bets, won 156 against 138.0 expected by the closing price (z +2.06), ROI +13.8% at opening (se 6.6%), +10.0% at closing (se 6.5%); a profit in four of five seasons (+12.4%, -10.4%, +9.3%, +27.2%, +29.0%). Favourite under 2.00: 405 bets, -3.0% at opening, -5.0% at closing. In the 2.00+ games the underdog made -11.9% and the draw -16.5%.
  - **Independent check, closing prices only:** the 2,290 other UEFA games on file (Champions League and Europa League main rounds, every qualifying round, this season's Conference League; 2024-25 to now), closing favourite at 2.00 or more with the 3.6% margin put back: 782 bets, won 357 against 327.1 expected (z +2.17), ROI +5.5% (se 4.1%). Positive in each group: Champions League +8.1% (142), Europa League +8.5% (178), Conference League this season +16.5% (23), qualifying +2.9% (439). By season +15.6%, -0.2%, -0.4%. Favourite under 2.00: 1,508 bets, -1.3%.
  - **Where it comes from:** the draw is priced too high in even games. Draws in the 2.00+ games: Conference League 77 of 318 against 87.7 expected, the other games 189 of 782 against 215.5 expected (z -2.13), ROI -15.7%.
  - **Splits that do not hold:** in the Conference League all of it is in the knockouts (126 bets, +32.3%; group stage or league phase 192, +1.6%), in the other games it is the reverse (league phase 267, +12.6%; main-round knockouts 76, -4.3%), so no round rule. With the model (both teams 4+ games): 2.00+ and edge 0%+ 56 bets, +34.2% at opening (se 15.8%); edge below 0% 67 bets, +3.2%: the same direction, too few bets to tell apart.
  - **Verdict:** the one lead that passed an independent check. The effect is about three to four points of win rate over the closing price; the return is +5% to +14% with wide error, and flat in the last two seasons of the check. The live rule still has the price cap the other way (under 2.00): the owner decides.
- **Backtest picks list: Model odds column (16 Dec, owner: "Yes, add it", after asking why Rijeka v Omonia showed +9.8% edge with the price drifting from 2.23 to 2.31):** the list now shows the model's own odds (no margin) between the closing odds and the edge, and its note says the edge is the model's chance times the opening odds minus 1, so a pick can have an edge when the price drifts out. Rijeka: model 2.03, opening 2.23, edge +9.8%. Preview at 1200px and phone: no sideways scroll, no page console errors.
- **Ideas 1 and 2 of the second idea list tested (16 Dec, owner: "Test ideas 1 and 2"; research only, no rule or page change).** Cuts fixed before reading; equal stakes, 90 minutes.
  - **Idea 1, hosts playing abroad** (Ukrainian and Belarusian clubs from 2022-23, Israeli clubs from 7 Oct 2023; the venues on file confirm every such home game from 2024-25 is abroad). Back the away side. **Not confirmed.** Conference League, five seasons, 24 games: away side 10 wins against 8.7 expected, ROI +4.7% at opening (se 28.8%), -12.9% at closing; the hosts beat the price's goal margin by +0.43 goals (se 0.35), the wrong way. Other UEFA games, 95: away side 45 wins against 33.7 (z +2.7), ROI +59.7% at closing (se 26.4%), hosts -0.32 goals against the price (se 0.19); but by season z +3.4, +1.1, 0.0 (2024-25, 2025-26, 2026-27 so far): the market seems to have caught up, and most of the return is long-priced underdogs (52 bets +95.6%). The model keeps its home advantage for these hosts.
  - **Idea 2, the live rule in the Champions League and Europa League:** `uecl_backtest.replay` run on their main rounds 2024-25 to 2026-27 (504 games with both teams on four games), at closing prices only (no opening prices on file there; 2026-27 matchday 6 has no prices yet). **Leans the same way, not proven.** The rule (favourite 2.00 or more, edge 0%+): 75 picks, 37 wins against 30.7 expected (z +1.5), ROI +17.0% at closing (se 13.9%); Champions League 35 picks +16.4%, Europa League 41 picks +19.5%; 2024-25 +11.2%, 2025-26 +24.9%. Favourites 2.00 or more at any edge: 183 bets +10.7% (se 8.8%). Draws in those games: 35 against 51.0 expected (z -2.6), ROI -34.4%. The edge filter helped in the Europa League (+19.5% v -3.8% below 0%) but not in the Champions League (+16.4% v +17.5%). Same replay at closing on the Conference League 2024-25 and 2025-26 for comparison: 27 picks +39.9%. A live test would need opening prices for the two competitions (`uecl_ratings.COMPS` is the Conference League only since 11 Dec 2026).
- **Backtest on five seasons tested; page kept on two (16 Dec, owner: "Test five seasons in the backtest too", then "merge but only for the last 2 seasons"):** with `uecl_backtest.FIRST_SEASON` at 2021-22 the replay covers 2021-22 to 2025-26 (298 games). After seeing the result the owner kept the Backtest tab on 2024-25 and 2025-26 (FIRST_SEASON stays 2024-25); the five-season numbers are recorded here only. In the group-stage seasons a team is rated within its own group until the knockouts link the groups, and the knockout play-off drops out there (the Europa League's third-placed teams had no Conference League games yet). A week of one moved game (Maccabi Tel Aviv v Zorya, 2023-24 matchday 3, played in November) is now "Moved games", not a matchday of its own. Kept on the page: the new By season table (two rows) and the moved-game naming; tests 35 pass.
  - **The pick rule, five seasons:** 54 picks, 30-24, ROI +29.5% at opening (se 16.1%), +16.1% at closing, CLV +7.5%. By season: 2021-22 9 picks +2.8% / -9.9%; 2022-23 4 picks +8.8% / -8.4%; 2023-24 10 picks -5.6% / -8.2%; 2024-25 11 picks +32.7% / +19.5%; 2025-26 20 picks +61.3% / +43.1% (opening / closing).
  - **Read with care:** the three group-stage seasons together, 23 picks, 10-13, about +0.2% at opening and -8.9% at closing, are the part the edge filter was not set on (the model filter was set on 2024-25 and 2025-26). The profit sits in the two seasons the rule was set from. CLV is positive in every season (+2.4% to +10.5%), so the market did move towards the picks. The live test decides.
  - The study (every home and away win at 0%+ edge): 248 picks, ROI +10.5% at opening, +3.9% at closing; 2021-22 -39.5%. Model v opening log loss over the five seasons: no clear winner (-0.0016, se 0.0089).
- **Backtest tab applies the pick rule (16 Dec, owner: "This idea should be applied in back testing also"):** the Backtest tab opened on the rule-free study (every home and away win at 0%+ edge, 135 picks, +19.9%). `scripts/uecl_backtest.py` now flags each side with `"rule": 1` when `uecl_ratings.qualifies` (the live function) takes it; the tab opens on a new first choice, "The pick rule", and the study stays under the other choices. The rule card's backtest line now counts those flagged picks instead of an approximation at the best odds (was 32 picks 21-11, now 31 picks 20-11: the rule's price and edge are at the opening price with the 3.6% margin put back, not at the best odds). Backtest of the rule, 2024-25 and 2025-26: 31 picks, 20-11, ROI +51.2% at opening, +34.7% at closing, CLV +8.2%. One pick (Drita v Celje, away, 19 Feb 2026) has opening price 2.00 by the rule but best odds 1.95; one pick has a best-odds edge of -0.1%, so the edge table's first row reads "Under 5%" on the rule. New test `Rule` in tests/test_uecl_backtest.py; 34 tests pass. Preview at 1200px: no sideways scroll, no page console errors.
- **Higher-ranked league tested (16 Dec, owner: "Test the higher-ranked league idea"; research only, no rule or page change):** the lead from the badge test (back the team from the higher-ranked group of leagues: top five, 6-15, 16-30, 31-55) retested with the UEFA association ranking as it stood before each season (kassiesa.net five-year tables, end of 2020-21 to end of 2025-26), not today's. Cuts fixed before reading. Equal stakes, 90 minutes.
  - **The idea fails.** Conference League, five seasons, 555 games between groups: the higher-ranked team won 302 against 300.4 expected by the closing price (z +0.1), ROI +0.4% at opening (se 4.4%), -2.0% at closing. With today's ranking the same games gave 321 against 308.8 and +5.1%: the earlier lead was mostly look-ahead, since today's ranking rewards the leagues whose clubs did well in those very games. No season above +6.4%; no rank-gap band, home or away, or favourite/underdog split stands out.
  - **Other UEFA games (1,257 between groups, closing prices):** the higher-ranked team won 756 against 716.3 expected (z +2.5), but ROI only +1.4% (se 2.8%): the extra wins sit on short prices and do not clear the margin. By season +9.0%, -5.3%, +0.4%. The excess comes from too few draws (227 against 270.2 expected, z -3.0), the same draw shortage seen before, mostly in 2024-25.
  - **Side finding on the live rule (after the fact, a lead only):** among favourites priced 2.00 or more, the return came from games where both teams' leagues are in the same group: Conference League 105 bets, ROI +24.8% at opening (se 11.6%), other games 428 bets, 207 wins against 179.4 expected (z +2.7), ROI +11.5% at closing (se 5.6%). When the favourite's league is ranked higher: +10.0% and +1.7%. This fits the rule's idea (closely matched teams, draw priced too high), but it was not a pre-set cut and is not a rule.
- **Big-league badge tested (16 Dec, owner: "Test the big-league badge idea"; research only, no rule or page change):** is a team from the top five leagues (England, Italy, Spain, Germany, France) priced too short against a team from another league? Countries from the match data, 49 older teams by hand; league groups by the UEFA ranking as it stands now. Equal stakes, 90 minutes.
  - **The idea fails.** Conference League, five seasons, 210 such games: the big-five team won 124 against 126.1 expected by the closing price (z -0.3), ROI -1.3% at opening, -2.9% at closing; the other team won 42 against 38.1 (z +0.7), ROI +8.5% at opening (se 18.1%). Independent check on 487 such games in the other UEFA competitions at closing prices: the big-five team won 292 against 282.5 expected (z +0.9), ROI -1.3%; the other team 119 against 101.3 (z +2.1) but ROI +2.2% (se 9.9%). The big team is priced about right. By season the big team lost only in 2023-24 (-35.0%).
  - **Splits that do not hold:** home or away (Conference League: other team +21.4% when the big team is at home; other games: +19.6% when the big team is away, -15.7% at home), and the big team's price band; neither repeats across the two samples. Against leagues ranked 6-15 the other team did well in both (116 bets +49.8% at opening, se 27.9%; 314 bets +20.0% at closing, se 13.5%), against leagues ranked 16-30 badly in both (-22.7%; -32.3%): a lead only.
  - **The reverse, seen in both samples:** the team from the higher-ranked group of leagues won more than its price said. Every game between two different groups: Conference League 554 bets, 321 wins against 308.8 expected (z +1.1), ROI +5.1% at opening (se 4.3%); other games 1,322 bets, 788 against 745.5 (z +2.6), ROI +2.0% at closing (se 2.8%). With no big-five team in the game: 344 bets, +9.0% at opening (se 5.9%), +5.9% at closing; other games 835 bets, 496 wins against 463.0 (z +2.5), ROI +4.0% (se 3.6%). The lower-ranked side lost 20.2% and 13.9%. A lead, small beside its error.
  - **Draws, a caution for the live rule:** draws against the closing price by season. Conference League: at the price in 2021-22 to 2023-24 (z +0.1, +0.1, -0.3), below it in 2024-25 and 2025-26 (z -1.1, -0.7). Other games: 2024-25 z -2.7, 2025-26 z -1.5, this season z +0.5 (155 draws against 149.9 expected). The shortage of draws behind the 2.00-or-more rule is not there this season so far, which fits that rule's flat return in the check since 2025-26.
- **Next:** check the switch to the next matchday when its prices appear, and to the knockout play-offs in February. Judge
  the rule on CLV first, ROI later; the scoreboard decides whether the model beats the opening line.

## Card lines and projections (9 Dec 2026, on request, outside the 15 steps)

**Taken off the Appointments page the same day, on request.** The projections are on the Projections tab and in each
referee's "Next appointment" panel; the Appointments page shows the game, the referee's record and the 1X2 market
chances only. The notes below describe the first version. Method text updated.

Design `docs/superpowers/specs/2026-12-09-card-lines-on-appointments-design.md`, plan
`docs/superpowers/plans/2026-12-09-card-lines-on-appointments.md`.

- **D11 (owner, 9 Dec):** predictions for upcoming games and card-market prices are published, on the Appointments
  page and each referee's "Next appointment" panel. Amends D3 for those two places only. No book is named; no pick,
  stake or bet wording.
- **Done and tested:**
  - `BettingSignal/cards-referees/card_lines.py` (private) writes `_uefa/card_lines_upcoming.json`: the "Total Cards"
    over/under prices per game, keyed by match id, with the book's counting rule status and no book name. Offline
    check on the archived 9–10 Dec prices: 45 of 45 UEFA games matched to the right fixture. The live feed could not
    be reached from the build sandbox, so the first Actions run is the live test.
  - `scripts/uefa_forecast.py --public` writes `_uefa/card_model_upcoming.json` (over 3.5, 4.5, 5.5 chances of the
    production model `m3c-r2-2026-11-28`); identical to the private archive on 81 shared games.
  - `scripts/uefa_card_lines.py` renders the table (model chance, fair odds; over, under and margin-free market chance;
    the widest gap). Tests: `tests/test_uefa_card_lines.py`, `tests/test_uefa_forecast.py`.
  - **Projections tab** (on request, 9 Dec): `/football/cards-and-referees/projections/`, one sortable table of every
    upcoming game (expected card points, over 3.5/4.5/5.5, fair odds and market at 4.5, gap in points) with a plain
    "How the projection is made" section. Rows from `projection_row()` in `scripts/uefa_card_lines.py`.
  - **Competition pills on the Projections tab** (on request, 9 Dec): All and one pill per competition with a game in
    the table, each with its number of games; the two counts in the text follow the pill (`PROJ_JS`). Checked in a
    local preview at 1200 and 375 px: filter, counts and sorting work together, no sideways scroll of the page.
  - **Projections table simplified** (owner, 9 Dec): the whole table fits the page (no scrolling; on narrow screens each
    game is a block), one total line per game (the book's most even one, 4.5 without prices) instead of 3.5/4.5/5.5, the
    Largest gap and Comp. columns and the text above the table gone, the update time (UTC) shown. What the columns mean,
    and the note that the book's counting rule is unconfirmed (D12), moved to "How the projection is made". Kick-off is the first column (owner).
  - **Value highlight and picks** (owner, 9 Dec): value of 15% or more is highlighted, and "Picks by value" above the table
    lists those overs and unders in four bands (15, 20, 25, 30%+, by the rounded figure shown). The competition pills filter
    both. Since 10 Dec the picks are logged and kept (live test, below).
  - **Live test** (owner, 10 Dec: "we keep the picks in our live test"): `scripts/uefa_card_picks.py` logs a pick in
    `_uefa/card_picks.json` the first time a game reaches 15% value, at least 15 minutes before kick-off. Line, side, odds and chance are
    then fixed; one pick per game. Graded on our card count; awarded, abandoned and cancelled games are void. The last price
    read before kick-off is stored for a later closing-price check and not shown. The log starts with the 11 picks the page
    published for 10 Dec, at their first published odds (read from the site's history); 5 of them had dropped off the page.
    The Projections page shows the record, ROI and open picks first, and the settled picks below the games. Tests:
    `tests/test_uefa_card_picks.py`, run before every build. Limitations: the book's counting rule is unconfirmed, so a pick
    may be graded differently from the book; picks are not on the homepage card, Open picks or Track record.
  - **Live test status (16 Dec, after the 11:13 Greek-time refresh):** 11 settled picks, all from 10 Dec: 8 won, 3 lost,
    ROI +38.3% at the logged odds, equal stakes. Against the stored last pre-kick-off price (not shown on the page), 7 of the
    11 were taken at a better price and 4 at the same price, none worse; at those closing prices the same picks give about
    +29.8%. Overs 7 (4–3), unders 4 (4–0). Three picks are open for 17 Dec at 22:00 Greek time: Pafos – Heart of Midlothian
    under 5.5 at 1.90 (+38%), Crvena zvezda – Trabzonspor under 5.5 at 1.68 (+22%), Midtjylland – Hajduk Split under 4.5
    at 1.95 (+15%). Eleven picks from one matchday say almost nothing yet: the 90% range of ROI on 11 even-money bets is
    roughly ±50 points. Validated: the page's figures match a recount from `_uefa/card_picks.json`.
  - **Live test status (29 Dec, latest reading):** 18 settled picks, 12 won, 6 lost, ROI +25.7% at the logged odds, equal
    stakes (se about 22 points), none open. The seven picks of 17 Dec (the six listed below plus Jablonec – Iberia 1999 under
    5.5 at 1.83, +18%, logged on the morning of the game), all unders, went 4–3, +5.9%. Overs 7 (4–3, +8.3%), unders 11
    (8–3, +36.7%). Against the stored last pre-kick-off price: 9 taken at a better price, 4 at the same, 5 at a worse one;
    at those closing prices the same picks give +21.5%. All five worse prices are from 17 Dec, where the market moved away from
    the model on five of the seven picks: a warning sign to watch, not a finding. Still far too few picks to judge.
    Validated: the page's record and ROI match a recount from `_uefa/card_picks.json`.
  - **Open picks (16 Dec, after the 21:05 Greek-time refresh; all settled since, above):** six, all Conference League on 17 Dec at 22:00 Greek time,
    all unders: the three above, plus Panathinaikos – Brighton under 4.5 at 1.78 (+20%), Ajax – Getafe under 5.5 at 1.80
    (+29%) and Inter Club d'Escaldes – AGF under 4.5 at 2.00 (+18%), logged at the 12:05, 15:03 and 18:04 Greek-time
    refreshes. Six unders on one night are one bet on the night's card level more than six separate bets.
  - **Track record in Greek time** (owner, 10 Dec; BettingSignal PR 26, merged): the "Updated" line and the times in
    `picks.csv` (`start_greek_time`, `first_published_greek_time`) are Greek time.
  - **Projections stay two hours after kick-off** (owner, 10 Dec): `uefa_forecast.py --public` keeps a started game's row as
    last written before kick-off (`KEEP_AFTER`), so the Projections table and the game's own page keep it. The page hides the
    row itself at two hours, because the refresh runs only every three. Open picks stay until they are graded.
  - **Matches tab removed** (owner, 9 Dec): the UEFA matches list is gone and its address leads to Competitions. Every game
    keeps its own page, linked from the referee, club, competition and Projections pages. The Leagues section is unchanged.
  - **Method rebuilt** (owner, 9 Dec): its own page, `/football/cards-and-referees/method/` (`method_page()`), instead of the
    long section under the Overview: seven short sections with small tables, checks and data coverage folded away. New: value
    and picks, regions and ranking groups. Weights, bands, labels and regions are read from the code. `#method` on the Overview
    leads there. The Leagues section keeps its own Method.
  - **Team cards count from 4 games per club** (owner's rule, 10 Dec; was 8). Model version `parts-2026-12-10`. On 2026–27 the RMSE is
    2.132 against 2.129 with 8 games, and on the tuning window 2.334 against 2.335: no real difference, so the owner's choice stands.
    This supersedes the team minimum in the round 6 note below.
  - **Projections look and Greek time** (owner, 10 Dec): the Projections page is wider (1560px) with grouped headings, so each game
    stays on one line from 1366px up. Every time shown in the section, Leagues included, is Greek time (`greek()` in
    `build_uefa_referees.py`); the stored data stays in UTC.
  - **Game page presentation** (owner, 10 Dec): the projection comes first (total and each team against the market, the side
    of the line with the best value), then bars for the four parts, one equation and the split between the teams. The tables with every sum
    are folded away under "See every sum".
  - **Minimum games tested** (10 Dec, validation round 6): 384 combinations, none adopted; the minimums stay at 8 for teams,
    3 for the referee and 4 for the referee with the same countries. The differences are within noise.
  - **Calculation on each game's page** (owner, 9 Dec): "How we get to N cards" on upcoming games with a referee named: the
    parts with their weights, where the averages come from, the stakes factor and the split between the teams
    (`calculation_html()`, from `calc` in `_uefa/card_model_upcoming.json`). A test checks that the steps add up for every
    game. Limitation: the section goes once the game is played.
  - **New projection model** (owner's design, 9 Dec): `parts-2026-12-09` in `scripts/uefa_parts.py` replaces `m3c-r2` in the
    published projections. Team cards 30%, team countries 30%, referee 20%, referee with the same countries 20%, times a
    stakes factor; no pull to the average. Validation round 5 (`_uefa/VALIDATION.md`): report RMSE 2.130 against 2.166, tuning
    window 2.335 against 2.325, differences within noise; better in qualifying, slightly behind in the league phase.
    Limitations: settled-club games are few (44); the match odds are not used. Both models go to the private archive.
    Next: compare them on new games once a few hundred are scored. Tests: `tests/test_uefa_parts.py`.
  - Method section: the "Three kinds of numbers" note now describes the one published prediction, its validation and
    its recent bias (0.2–0.3 card points high on 2026–27).
- **Partial: the market side is hidden.** The book's "Total Cards" rule is still `unverified` (`SETTLEMENT` in
  `card_odds.py`). It matters: of 9 games played 8–9 Dec, 2 differ between our points and a plain card count
  (AEK–Galatasaray 8 v 7, Villarreal–Sabah 7 v 5). Betting guides describe this book's rule as yellow 1, red 2, at most
  3 per player (ours), but its own rules page has not been checked for staff cards and timing. When it is, set
  `SETTLEMENT = {"Total Cards": "matches"}` and the market columns appear.
- **Round 4 (`_uefa/VALIDATION.md`):** stakes (`scripts/uefa_stakes.py`: a club "settled" when it can no longer cross
  8th or 24th place) and a country prior for club factors were tested. Neither adopted. Stakes is not testable yet:
  41 games with a settled club in the tuning window, none in 2026–27 so far.
- Not checked: a browser preview of the page (the session refused the local screenshot); the table uses the existing
  `.scroll` wrapper.

## CR-08 prospective scoring (started 16 Dec 2026)

- **Built:** `scripts/uefa_cr08.py` scores every archived prediction on games played after it was made: each model's first
  archived row and its last row before kick-off, on the site's card points, for the published five-part model and the old
  m3c-r2. The market's expected cards come from its total-cards lines (`implied_mean`), at the first prices this site read
  and at the latest read before kick-off, kept in `_uefa/cr08_market.json` (seeded from the history of
  `card_lines_upcoming.json`, then extended each run because Actions checks out one commit). Output: `_uefa/cr08.json`,
  aggregates only, no book named. It runs in the "Pre-match predictions" step of `cards-referees.yml` after the archive is
  written; a failure never stops the refresh. Tests: `tests/test_uefa_cr08.py`, run before every build.
- **Validated:** the stored price record gives exactly the same results as reading the full git history (checked locally).
  On Actions (PR 506, merged 16 Dec): the test step runs `tests.test_uefa_cr08`, and the five refreshes from 10:47 to
  19:05 UTC on 16 Dec each rewrote `_uefa/cr08.json` and `_uefa/cr08_market.json` (63 games priced). The results match
  the local run (54 games, 36 head to head, value rule 7 bets 5–2 at opening). No game was played since, so the numbers
  had not moved that day.
- **First reading (`_uefa/CR08.md`), 54 games, 8–10 Dec:** on the 36 Europa and Conference League games that have every
  source, RMSE 2.35 for the published model, 2.38 for the old one, 2.45 for the closing market and 2.51 for the opening
  market. Brier at the even closing line: 0.231 model, 0.242 closing market, 0.259 opening market. The model is ahead of
  the closing market by about one standard error only (squared error −0.50, se 0.40; Brier −0.011, se 0.014): **no
  conclusion yet**. All sources ran high (model bias +0.30, market +0.40). The Live test's value rule replayed on these
  games: 7 bets at opening prices, 5–2, +39% (se 36%); 6 at closing prices, 3–3, −8% (se 41%).
- **Second reading (29 Dec), 72 games, 8–17 Dec:** 17 Dec added 18 Conference League games (an earlier note here expected 36;
  the Europa League did not play that day). On the 54 games that have every source, RMSE 2.42 for the published model, 2.41
  for the old one, 2.45 for the closing market and 2.53 for the opening market. Brier at the even closing line: 0.236 model,
  0.236 old model, 0.241 closing market, 0.255 opening market. The lead over the closing market shrank and is well inside the
  noise (squared error −0.12, se 0.40, was −0.50; Brier −0.005, se 0.014, was −0.011): **still no conclusion**, and the
  published model is no better than the old one so far. Bias is close to zero: model +0.04 (se 0.33), closing market +0.28.
  Calibration at over 4.5: 30–39% band 37% predicted v 33% actual (18 games), 40–49% band 44% v 37% (30), 50–59% band 53% v
  67% (6). Value rule replayed: 10 bets at opening prices, 7–3, +34% (se 30%); 13 at closing prices, 7–6, +1% (se 27%).
  `_uefa/CR08.md` still holds the first reading only.
- **Partial:** the Champions League games of 8 Dec have no card prices on record and no five-part prediction (it was
  first archived on 9 Dec). Roughly 600 scored games were
  needed to separate model and market at the first reading's gap; at the second reading's smaller gap it is nearer 2,000.

## Outstanding tasks

1. CR-08: scoring is built and running (29 Dec, 72 games so far). Read it again as games accumulate; the comparisons below need a few hundred games.
2. On those games and against card-market lines: flat (k 20) v recency-weighted referee factors (Step 10), the level-bias fixes, and a linear market term (Step 5) for the expected-cards model.
3. Step 12: when card markets open, check the book's settlement rules and fill the `SETTLEMENT` table in `card_odds.py`.
4. Recheck the club block (model E) of the expected-cards model with more data.
5. Step 9 recheck on UEFA season pairs when 2026–27 ends (the domestic test is done).
6. Step 15: the roadmap's full model table by competition, season, band and stage, on the prospective games.
7. Card lines: confirm the book's "Total Cards" counting rule (staff cards, timing, second yellow) and set
   `SETTLEMENT` in `card_odds.py`; until then the page shows the model side only.
8. Card lines: rerun `scripts/uefa_validate_r4.py` after the 2026–27 league phase (January 2027) for the stakes input.
9. One game has no closing 1X2 odds (Rijeka v Sparta Praha, 24 Oct 2025, not in the collected odds file): coverage 2,595 of 2,596.

## Domestic leagues (added 29 Nov 2026, outside the 15 steps)

The Premier League, LaLiga, Serie A and Bundesliga, for bigger referee samples and card markets. Planned in three PRs: 1 collector and data (this one), 2 the pages with a League pill, 3 referee profiles with a Europe block and a domestic-league block, each against its own benchmark.

- **PR 1 (data, not published):** `scripts/leagues_refresh.py` (current season every 3 hours in `cards-referees.yml`; finished seasons once with the `leagues_backfill` input), `scripts/leagues_data.py` (same settlement rule, writes `_leagues/card_ledger.json`, `games.json`, `integrity.json`), `scripts/leagues_market_match.py` (closing 1X2 chances, `_leagues/market.json`, and the second-source card check, `_leagues/crosscheck.json`).
- **Validated:**
  - 3,363 played games with a referee over 2024–25, 2025–26 and 2026–27 so far, 132 referees.
  - Every played game has its referee, line-ups, fouls for both teams and the final-whistle time. One 2024–25 Bundesliga game was not played out and is left out.
  - Ledger and settled totals agree in every game. No duplicate fixtures, no copies that disagree on cards.
  - Closing odds: 3,340 of 3,363. The 23 missing games are the latest weekend's, not yet in the odds files.
  - A second source agrees with the feed's own card events on 96.1% of team-sides (93.5% of games, all four counts). The UEFA check was 98.5%.
- **PR 2 (pages):** `scripts/build_league_cards.py` writes /football/cards-and-referees/leagues/ (Overview with Method, Appointments, Matches, Teams, Referees Rankings) with League and Season pills; one shared `leagues/data.js`. UEFA tab bar gains Leagues; UEFA Method links to it. The private `upcoming_odds.py` (BettingSignal PR #19) writes `_leagues/market_upcoming.json` for new league games (91 of 91 matched on test).
- **League prices (private, 29 Nov 2026):** BettingSignal `card_odds.py` also collects the leagues' card markets every hour (they are open; UEFA's were not yet). `league_prices.py` stores each league game's Bet365 1X2 and over/under 2.5 goals prices, pre-closing and closing, on the `card-odds` branch (`league_prices/bet365.json`); it runs every 3 hours from `cards-referees.yml`. 3,340 of 3,369 games matched on the first run. The site's bands still use the average closing odds.
- **History (research only):** 2018–19 to 2023–24 for the four leagues in `_leagues/history/`, read by no page (Step 9).
- **PR 3 (profiles):** league referee pages (/leagues/referees/<slug>/: Card Index v league-season average with t range, timing, home/away, fouls, card reasons v same leagues, by season, In Europe block, every game), club pages (/leagues/teams/<slug>/, link to the UEFA club page where one exists), match pages (/leagues/matches/<slug>/, every card with its reason; played pages use only earlier games and are written only when changed). UEFA profiles gain an "In the domestic league" block from `_leagues/games.json` (47 referees work in both). League data step now runs before the build. `.scroll` is now `position:relative` (a hidden column label escaped its scroll box on phones).

## Methodological decisions

- **Settlement:**
  - Yellow 1, red 2; a second yellow counts only as its red (3 at most per player).
  - Players on the pitch only. A substitute booked on the bench who then comes on counts.
  - The 90 minutes and stoppage time count, and so does the half-time break. Cards after the full-time whistle, in extra time or in the shoot-out do not.
  - Ambiguous cases count and are flagged.
- **Qualifying** is its own category, with its own competition-season averages.
- **D3** (28 Nov): raw numbers only on the site; adjusted figures and predictions stay private. Amended by **D8** (29 Nov): one index, the Referee Card Index, is allowed on profiles.
- **D9** (29 Nov): band names are Balanced, Slight, Clear, Strong and Heavy favourite (cut points 50/60/70/80%).
- **Benchmark:** inclusive of the referee's own games (leave-one-out tested and rejected as immaterial).
- **Intervals:** Student t on game-level card units.
- **Model changes** are adopted only by a rule fixed before the run: better log score in both windows, and a report gain over 2 standard errors.
- **Never named on the site:** the data source, Flashscore, any bookmaker. No rule-change dates in page text.
- **Expected cards, model v market** (on request, 9 Dec): the Projections tab shows the market's expected card points,
  in total and for each team, read from the book's total-cards and team total-cards lines (least-squares fit of the
  model's card-point distribution to the margin-free over chances), beside the model's. A difference of more than 20%
  of the market's figure is highlighted. Team totals come from `card_lines.py` (private, "home" and "away").
- **D13** (9 Dec, owner): the published projection is the five-part model without pulls to the average, adopted by the
  owner's choice although it does not meet the rounds 2–4 adoption rule.
- **D12** (owner, 9 Dec): the book's card prices are shown even while its counting rule is unverified, flagged as
  unconfirmed on the page; hidden only if the rule is found to differ. The Projections tab compares the model with the
  book's most even total-cards line and shows the value on the over and the under (model chance × odds − 1).
- **D11** (9 Dec): the card lines (model chances, fair odds and, once the book's rule is confirmed, its prices) are
  published on the Appointments page and referee "Next appointment" panels. Amends D3 there only. Changed the same day
  (owner): off the Appointments page; on the Projections tab and the "Next appointment" panels.
- **D10** (29 Nov): referee CAx stays off the site, because it duplicates the Card Index (r 0.98). It is kept in `_uefa/cax.json`.
- **Workflow:** one PR per request, and the user merges.

## Backtesting and validation results

| Test | Result |
|---|---|
| Settlement refactor | Identical on 2,578 games (11,415 units) |
| Settlement tests | 17 of 17 pass, in every refresh |
| Integrity checks | 12 of 12 clean after the backfill |
| Interval coverage (resampled, nominal 90%) | Normal: 77% (n=3), 81% (5), 86% (10). Student t: about 90% at every n. Bootstrap: 64–84% (n ≤ 10) |
| Leave-one-out benchmark | Shift 0.006 on average, 0.038 at most |
| Second-source cross-check | 98.5% of team-sides agree |
| CR-07 round 2 production model | R² 4.6% on 2026–27; k_team 40, k_ref 20, pull 0.8 |
| CR-07 round 3 (home/away + yellow/red) | +0.0051 log score at 1.8 se: not adopted |
| Second legs v first legs | 4.82 v 4.17 card units (773 each); band gaps +0.28 [+0.13, +0.42] v −0.38 [−0.52, −0.25] |
| Live ties (hosts level, or trailing by 1–2) | +0.45 to +0.69 over the competition × band average, all intervals above 0 |
| Split-half reliability, 16+ games (54 referees) | cards r 0.51, benchmark gap 0.46, fouls 0.31, cards per 100 fouls 0.31, home share −0.11, reds 0.25 |
| CAx model D v competition-season average, 2026–27 | log score +0.0267 (se 0.0095), RMSE 2.195 to 2.142, bias +0.29 |
| CAx v competition-season gap, 92 referees with 10+ games | r 0.98 |
| Referee weighting on model D, 2026–27 | raw −0.175; fixed k=20 +0.0064 (1.4 se); decay 365d +0.0059 (2.2 se); rule verdict: no added value |
| Level-bias fixes, 2026–27 | bias +0.29 down to +0.01–0.06, log score unchanged: not adopted |
| Market term shape (Step 5), tuning | linear +0.0116 v A; quadratic, spline, bands, +draw and +qualifying slope all within 2 se of linear |
| Round 4: stakes | not testable yet: 41 settled-club games (tune), 0 (report); observed 4.07 v model 4.38 |
| Round 4: country prior (k 160) | report gain +0.0013 (se 0.0023): not adopted |
| Season to season, 8+ games each | benchmark gap r −0.02 [−0.38, +0.36] over 21 referee-seasons: not measurable yet |

## Known limitations

- Only two complete season transitions (from 2024–25), so persistence findings are provisional.
- Fouls are missing for about a third of games, mostly qualifying.
- Overround, book count and odds timestamps were not kept for past 1X2 odds; only fair chances are stored, so that no book is named.
- The Card Index adjusts for competition and season only, not for teams or match balance. It describes the games a referee had, not how strict the referee is.
- Red cards and the home/away card split show no persistence at this sample size.
- Expected-cards models run 0.2–0.3 cards high on 2026–27, because card levels fall each season.
- Season-to-season persistence is measured on the domestic leagues, not yet on UEFA games. Domestic records do not carry over to UEFA (r about 0, small sample).

## Next recommended actions

1. **17–19 January:** referee appointments for the next matchday (Champions League 19–20 January, Europa League 21 January).
   Run the match research check on the Appointments page then; a reminder is set for 17 January at 11:00 Greek time. On
   29 Dec the page rightly showed no named referees: UEFA's calendar has no Champions League or Europa League matchday
   before 19 January, and the Conference League resumes with the play-offs on 18 and 25 February.
2. CR-08: reread `_uefa/cr08.json` after each matchday (next: 19–21 January); decide on the referee-factor and bias questions (outstanding task 2) only once a few hundred games are scored.
3. Keep the Live test running unchanged and judge it on ROI and the closing-price comparison once it has a few hundred picks, not on the first matchdays.
4. When 2026–27 ends: the UEFA season-to-season recheck (Step 9), and recheck the CAx decision (D10).
5. CR-08: score the referee factor as a 365-day half-life with k 20 (Step 9), with the flat k 20–40 as the alternative; do not use domestic records as a UEFA prior.
