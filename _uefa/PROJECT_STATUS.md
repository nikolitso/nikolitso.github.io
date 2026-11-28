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
| CR-01 | Historical card odds collection | P0 | Ready for review (collector built and tested; goes live when both PRs are merged) | – |
| CR-02 | Overview and navigation | P1 | Blocked: decisions D1, D2 | D1, D2 |
| CR-03 | Referee rankings and profiles | P1 | Blocked: decision D3; expected-cards needs CR-07 | D3, CR-07 |
| CR-04 | Teams database and profiles | P1 | Not started | – |
| CR-05 | Match Centre and appointments | P1 | Not started; automation probe first | Automation probe |
| CR-06 | Competition and country analytics | P2 | Not started | – |
| CR-07 | Research and model validation | P2 | Not started | – |
| CR-08 | Private forecasting and performance archive | P2 | Not started | CR-07, CR-05 |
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

## Files modified in this batch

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

## Next development step

Merge the two CR-01 PRs, one here and one in BettingSignal, so the hourly archive starts before the 8 Dec matchday. Then the automation probe (headless Opta collection on Actions), then CR-04 Teams.
