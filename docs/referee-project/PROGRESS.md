---
# kept in the repo, never published on the website (Jekyll skips files marked published: false)
published: false
---

# UEFA Cards & Referees: progress against the roadmap

The master plan is [ROADMAP.md](ROADMAP.md). This file is the state of the work. It is updated at the end of every development session, and a box is ticked only when the item is implemented **and** validated.

- **Last updated:** 29 Nov 2026
- **Current phase:** Phase 1 (data integrity and methodological corrections) is merged and live. Phase 2 (enhanced descriptive analytics) has started.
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
- [ ] **4. Uncertainty and sample reliability.** Mostly done:
  - The Student-t 90% range replaced the normal range. In resampling, the normal range covered the true mean only 77–86% of the time with 10 or fewer games; t covers about 90% at every n, and bootstrap did worse.
  - The five sample labels are live.
  - The Card Index carries the same range, scaled. Open: intervals for context-adjusted measures (after Step 8).
- [ ] **5. Match balance classification.** Partly done:
  - Margin-free 1X2 chances, with the favourite taken as the higher win chance, were already correct.
  - The continuous chances are now stored in `_uefa/match_context.json`.
  - The bands are renamed Balanced to Heavy favourite (D9, PR #101, merged).
  - Open: a formal test of linear versus non-linear effects, by competition. Also, overround, book count and timestamp are not stored for past games (see limitations).
- [ ] **6. Two-legged tie analysis.** Data done, analysis not:
  - The exact first-leg score, the second-leg hosts' goal difference (from leading by 3+ to trailing by 3+) and the other leg's id are stored.
  - All ties are paired since the backfill (0 unpaired).
  - Open: the second-leg card analysis by goal difference, balance and stage.
- [ ] **7. Officiating profiles from fouls.** Partly done:
  - Fouls per game and pooled cards per foul are on the profiles.
  - Open: home and away fouls, yellows per 100 fouls on the profiles, the home share of card units, and persistence of foul and ratio measures.
- [ ] **8. Cards Above Expected (CAx).** Not started as a published measure. The CR-07 models (M0 to M3) already give rolling, earlier-dates-only expected cards, with and without the referee. That is the basis for the reference model.
- [ ] **9. Persistence research.** Partly done:
  - Red-card stability: split-half correlation of red-card rates, 0.28 for 54 referees with 16+ games.
  - Rolling chronological validation shows the referee adds about 1% of explained variance at most.
  - Open: season-to-season correlations of raw, adjusted and CAx averages at several game thresholds.
- [ ] **10. Statistical shrinkage.** Partly done:
  - Referee and team factors are shrunk toward 1 by k games (k_ref 20, k_team 40), with k tuned on earlier games only (CR-07 rounds 1–2).
  - Open: comparing this with empirical Bayes, current-season-only and decay weighting for the referee alone.
- [x] **11. Data transparency and quality assurance:**
  - A Data coverage block on the Method section is recounted every build.
  - `scripts/uefa_integrity.py` runs after every build and writes `_uefa/integrity.json`: 12 checks, all clean after the backfill.
  - Raw files are never overwritten; the newest copy of a match wins, and disagreeing copies are reported.
- [ ] **12. Card-market odds foundation.** Collection is live: every card market for UCL, UEL and UECL games in the next 14 days, hourly, append-only, with the first price flagged, on the private `card-odds` branch (CR-01). Open: the explicit settlement-convention field, and joining prices to settled results (needs weeks of games).
- [ ] **13. Public pages.** Partly done: Competitions tab, team and match pages, SEO and accessibility pass, Data coverage, Card Index. Open: season-by-season referee comparison and match-context breakdowns on profiles (Phase 2).
- [ ] **14. Methodology page.** Updated for Phase 1: the settlement convention without claiming all books agree, the weighted benchmark, the interval, sample labels, ambiguous cases and coverage. A full rewrite is due once Phase 2 and 3 measures are final.
- [ ] **15. Backtesting and acceptance criteria.** Partly done:
  - CR-07 rounds 1–3: chronological, earlier-dates-only predictions; MAE, RMSE, bias, log score, Brier and calibration; a paired standard error and a rule fixed before each run.
  - Open: the brief's model table (overall average to shrunk referee), by competition, season, band and stage, plus prospective scoring after 8 Dec (CR-08).

## Completed tasks (29 Nov 2026)

- **Collector paging bug fixed (PR #100).** The feed was read one page of 400 games per competition-season, so 18 UECL qualifying first legs (2024–25 and 2025–26) were missing. The backfill run on 29 Nov collected 818 games, and the site now has 2,596 games.
- Card ledger, match context, settlement tests, integrity checks, Student-t ranges, sample labels and Data coverage (PR #100).
- Second-source card cross-check: after two fixes (cards after the final whistle, and bench bookings of players who came on), the sources agree on 98.5% of team-sides (`_uefa/CROSSCHECK.md`).
- PR #101 (band names, D9), PR #102 (Referee Card Index, D8) and PR #103 (these documents and `.claude/CLAUDE.md`), merged.
- CR-06 competition pages, CR-09 SEO and accessibility pass, CR-07 round 3 (home/away and yellow/red variants tested, none adopted).

## Outstanding tasks

1. Step 6 analysis: second-leg cards by first-leg goal difference.
2. Step 7: the full foul profile on referee pages.
3. Step 9: season-to-season and split-half persistence at several thresholds.
4. Step 8: a CAx reference model without the referee, chronologically validated, published only if it beats the competition-season benchmark.
5. CR-08: score the archived pre-match predictions after the 8 Dec matchday, and join card prices to results.
6. The 18 backfilled games have no 1X2 odds yet (the market file was matched before they existed), so odds coverage is 2,577 of 2,596.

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

## Known limitations

- Only two complete season transitions (from 2024–25), so persistence findings are provisional.
- Fouls are missing for about a third of games, mostly qualifying.
- Overround, book count and odds timestamps were not kept for past 1X2 odds; only fair chances are stored, so that no book is named.
- The Card Index adjusts for competition and season only, not for teams or match balance. It describes the games a referee had, not how strict the referee is.
- Red cards show little predictable pattern at this sample size.

## Next recommended actions

1. Step 6 and Step 7 analyses (descriptive, Phase 2).
2. Step 9 persistence research, then Step 8 CAx with chronological validation (Phase 3).
3. After 8 Dec: CR-08 prospective scoring.
