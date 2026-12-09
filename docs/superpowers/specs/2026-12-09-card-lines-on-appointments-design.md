---
published: false
---

# Card lines on the Appointments page: design

Approved by the owner on 9 Dec 2026 (chat). Project size: a project (model change, new public block, method text, decision change).

## Intent

Each upcoming UEFA game on `/football/cards-and-referees/appointments/` shows the model's chance and fair odds for the
total-cards lines next to the market's prices, the way the Superleague game pages show goals lines
(e.g. `/superleague/games/2026-12-14-kifisia-ofi/`). The owner wants to share it publicly and use it to find
card-market prices that are wrong. The projection uses the referee, the clubs' countries and what is at stake.

## Goals

- Per game, lines 3.5, 4.5 and 5.5: model chance of over, fair odds (1 ÷ chance), market over and under odds,
  market chance with the margin removed, and one sentence naming the widest gap.
- The same block in a referee profile's "Next appointment" panel.
- Model's side only when the market has no card prices yet (card markets open about a day before kick-off).
- Two candidate inputs, each kept only if it passes the existing adoption rule:
  - **Stakes**, from the league-phase table and matchdays left: each club still in the race, already through, or out.
  - **Club country**, the club's domestic league card level, as the prior for clubs with few UEFA games.

## Non-goals

- No pick list, staking or "bet this" wording. The page shows numbers; it does not recommend bets.
- No player, half-time, team-total or handicap card markets in this project.
- No new odds source.

## Anti-goals (a failure even if it works)

- Comparing prices whose settlement rule differs from the model's count.
- Publishing a model change that did not pass the rule fixed before the run.
- Naming the bookmaker or the data source anywhere on the site or in public code.

## Constraints and decisions

- **D11 (new, owner, 9 Dec 2026):** predictions for upcoming games and card-market prices are published.
  This amends D3 (predictions private) for the Appointments page and referee "Next appointment" panels only.
  The roadmap rule "do not publish predictive metrics before validation" is met by the CR-07 walk-forward validation
  of the production model (`m3c-r2-2026-11-28`); the page says the figures are model estimates and links to the method.
- Settlement: the site counts yellow 1, red 2, second yellow as its red only, normal time. The book tags its markets
  "Cards (BLENDED)" and its rule is `unverified` (`SETTLEMENT` in `card_odds.py`). **Gate:** the comparison is shown
  only for markets whose rule is confirmed to match, or the page states the difference. Until confirmed, the build
  shows the model side only. Confirming it is the owner's call from the book's rules page (task in the plan).
- The odds reader stays in the private repo (D5). It writes a public file holding only game id, line, over price,
  under price and observed time; no book name.
- Model changes are adopted only by the rule: better log score in both windows and a report gain over 2 se.
- One PR per request; the owner merges.

## Approaches considered

- **A. Referee average only:** dropped; ignores teams, countries and stakes.
- **B. Hand-weighted multipliers:** dropped; weights would be guesses.
- **C. The fitted, walk-forward-validated model (chosen):** reuse `uefa_forecast.py` (`m3c-r2`), test stakes and
  country as new blocks with the existing harness (`uefa_validate.py`), publish its line chances.

## Findings that shape the build (9 Dec 2026)

- 153 line comparisons on 8–10 Dec games: model minus market chance averages −0.016, so the levels agree.
  Large gaps exist (e.g. Lech Poznań – Ferencváros 4.5: model 50%, market 32%); per the model rules these are
  investigated, not treated as value.
- The production model runs 0.2–0.3 card points high on 2026–27 (known limitation); the level-bias fixes did not
  pass the rule. The page states the model's recent bias in the method note.

## Left to the builder

- Exact table markup (reuse the Superleague goals-lines table styles where the CSS is shared).
- How the stakes state is computed from standings (points needed against points still available).
- Public file name for the prices (suggested `_uefa/card_lines_upcoming.json`).
