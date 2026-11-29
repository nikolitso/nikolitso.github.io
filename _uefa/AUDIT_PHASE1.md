# Cards and Referees: Phase 1 audit (methodology brief, 29 Nov 2026)

The brief "UEFA Cards & Referees: Methodology, Statistical Improvements and Development Roadmap" (pasted 29 Nov 2026) asks for an audit of the existing implementation first, then the safe corrections. This file is that audit. It is checked against the code as it runs (`scripts/build_uefa_referees.py` and the files it reads), not against the methodology text.

Data at audit time:
- 2,724 matches in the raw feed files: 2,578 played with a referee, 144 fixtures and 2 awarded.
- 11,916 card events, 11,415 settled card units.

## 1. Component audit

| Component | How it works now | Verdict |
|---|---|---|
| Card units | YC 1, Y2C 2, RC 2 (`POINTS`). The feed records a second yellow as YC then Y2C, so one player adds at most 3. A yellow then a straight red is also 3. | Correct |
| Player eligibility | `on_pitch()`: a starter not yet substituted off, or a substitute who comes on at any point (user rule, 29 Nov). Staff cards (no player id) are excluded. | Correct |
| Half-time cards | Period 10 counts. No half-time card exists in the data yet. | Correct, now documented |
| Extra time and shoot-outs | Periods 3, 4 and 5 are excluded (439 events). | Correct |
| After the final whistle | A period-2 card later than period 2's end time is excluded (63 cards). Every played game has the end time since the 29 Nov re-collection. | Correct |
| Same-second card and substitution | The card counts: a player goes off only if the substitution is strictly earlier. 7 events. | Was undocumented; now flagged and documented |
| Booked on the bench, came on only in extra time | Counts, because the player came on. Whether that is a "subsequent part" under a book's rules is ambiguous. 2 events. | Was undocumented; now flagged and documented |
| Abandoned or awarded games | Only status Played is settled. 2 awarded games are left out. | Correct, now shown under Data coverage |
| Missing line-ups or timestamps | Cards count and are flagged. No played game lacks line-ups or period times now. | Correct |
| Competition classes | UCL, UEL and UECL main draws. The qualifying rounds of each form one Qualifying category, split by entered competition where needed (Competitions tab). | Correct |
| Competition-season averages | `baselines()`: the mean card units per (competition, season), with qualifying separate. | Correct |
| Referee benchmark | `summary()["exp"]`: the mean of the competition-season averages over the referee's own games. This is exactly the appointment-weighted benchmark the brief describes. It includes the referee's own games. | Correct; was insufficiently documented |
| Leave-one-referee-out | Tested. It moves a benchmark by 0.006 cards on average and by at most 0.038, because the smallest competition-season has 72 games. | Not needed; documented on the site |
| 90% intervals | Mean ± 1.645 × sd/√n, a normal approximation. Resampled from the real game distribution, it covered the true mean in 77% of cases at n = 3, 81% at n = 5 and 86% at n = 10. | **Corrected** to Student t (about 90% at every n; bootstrap percentile intervals did worse: 64–84% for n ≤ 10) |
| Sample labels | Three hand-written texts (under 10, under 25, 25+). | **Improved**: the brief's five labels, presented as reading guides |
| Closing-odds chances | Average closing 1X2 odds turned into chances, with the margin removed in proportion (`uefa_market_match.py`, kept outside the repo). Only the fair chances are stored publicly. Favourite = the higher of the home and away chances. Coverage is 2,577 of 2,578 games. | Correct. The overround, book count and timestamp are not stored (see 3) |
| Match-balance bands | Cut at 50/60/70/80% of the favourite's chance. The continuous chances are kept. | Correct. Band names differ from the brief (see decisions) |
| Two-legged ties | Legs paired by competition, season, stage and teams. Second legs are grouped as leading, level or trailing. | Correct; exact detail **now stored** |
| Fouls | Opta team fouls, known for 1,723 of 2,578 games (67%). Averages use games with fouls only; cards per 100 fouls is pooled (total ÷ total). | Correct |
| Referee nationality | `_uefa/referee_countries.json`: Wikidata, set to the association UEFA lists. | Correct |
| Upcoming appointments | 3-hourly headless collect. The log keeps the first time each referee was seen named, plus any changes. | Correct |
| Data corrections | `load()` lets the newest copy of a match win, ordered by collection time. No file is ever overwritten. | Correct; conflict reporting **now added** |
| Automated updates | `cards-referees.yml` every 3 hours, and `card-odds.yml` hourly (private card prices). | Correct |
| **Collection completeness** | The feed list call read **one page of 400 games**. UECL 2024–25 and 2025–26 have more than 400 games, so 9 early qualifying first legs per season were missing. UECL 2026–27 (366 so far) would have been cut off in the spring. | **Bug, fixed** (all pages read; backfill run needed, see 4) |

## 2. What changed in this batch

1. **One settlement rule in one place.** `card_status(m, card)` returns the units, the exclusion reason and data-quality flags. `settle()` and the new ledger both use it. All 2,578 games settle identically to before.
2. **Card ledger** `_uefa/card_ledger.json`: every card event as recorded (match, team, player or official, type, period, minute, clock, timestamp, reason). Each event also carries:
   - its role: starter, substitute or staff;
   - the minutes the player came on or went off;
   - whether it is eligible, its units, why it was excluded, and its flags.

   Other settlement conventions can be rebuilt from this without collecting again. The raw files stay untouched.
3. **Match context** `_uefa/match_context.json`: for every played game, the continuous fair home, draw and away chances, the favourite and its chance, the band, and the Elo home expectation. For ties it also holds the leg, the other leg's id, the first-leg score, and the second-leg hosts' exact goal difference before kick-off (from leading by 3+ to trailing by 3+).
4. **Settlement tests** `tests/test_uefa_settlement.py`: 17 tests covering scenarios 1–10 of the brief, plus unit values, the second yellow, a yellow then a red, staff cards, extra time and the shoot-out, and ledger/settlement agreement. They run before every build, and a failure stops publication.
5. **Integrity checks** `scripts/uefa_integrity.py` write `_uefa/integrity.json` after every build. They check for:
   - duplicate matches and duplicate card events;
   - missing referees, and referee ids with several names (or names with several ids);
   - unknown competitions or stages, and ties without two legs;
   - ledger versus settlement, implausible market chances, settled games dated in the future;
   - raw copies that disagree.

   Only a ledger/settlement mismatch fails the run.
6. **Intervals and labels**: Student-t 90% range on referee profiles (clipped at 0) and the five sample labels.
7. **Method section**:
   - The settlement text no longer claims every bookmaker settles the same way.
   - The weighted benchmark and the leave-one-out result are explained, and so is the interval (it is the range of the average, not of one game).
   - The ambiguous cases are listed.
   - A new **Data coverage** block is recounted at every build: games by competition and season, plus odds, fouls, line-ups, whistle times, exclusions, flags, missing referees and awarded games.
8. **Collector paging fix** and a **backfill mode**: `uefa_refresh.py --backfill TAGS`, and a `backfill` input on the workflow. A backfill writes a new raw file and never overwrites one.

Validation:
- Settlement before and after is identical on all 2,578 games.
- The ledger's units equal the settled total (11,415).
- 17 of 17 tests pass, and 11 of 12 integrity checks are clean. The one flag is the 18 unpaired ties caused by the paging bug.

## 3. Limits found

- **Overround, book count and odds timestamp** for the historical closing 1X2 odds were never stored in the repo. Only the fair chances were, by design, so that no bookmaker is named. Upcoming games keep a read time (`market_upcoming.json`). Keeping these fields for future games would mean changing the private reader (`BettingSignal/cards-referees/upcoming_odds.py`). That can be done there without publishing book names.
- **Fouls** are missing for a third of games, mostly qualifying. Every foul figure states its own sample.
- **Seasons**: there are only two complete season transitions (2024–25 to 2025–26, and 2025–26 to 2026–27 in progress). Persistence research (Phase 3) is limited to within-season and rolling tests, as CR-07 already does.

## 4. Next steps

1. After this PR is merged, dispatch `cards-referees.yml` with `backfill = UECL_2024-25,UECL_2025-26`. That collects the 18 missing qualifying first legs, and the integrity check should then show 0 unpaired ties.
2. Phase 2, pending decisions D8 and D9 below.

## 5. Decisions needed (material, public presentation)

- **D8 Referee Card Index (100 × actual ÷ benchmark) on the site.** The brief asks for it, but D3 (28 Nov: raw numbers only) and your removal of the index columns go against it. The benchmark is already shown next to the average on each profile. Should the gap (+0.5 cards, +12%) or the 100-scale index be shown as well?
- **D9 Match-balance band names.** The site uses Toss-up / Narrow favourite / Favourite / Clear favourite / Heavy favourite. The brief uses Balanced / Slight / Clear / Strong / Heavy favourite. The cut points are the same.
