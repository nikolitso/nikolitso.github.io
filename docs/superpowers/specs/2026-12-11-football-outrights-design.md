---
published: false
---

# Football Outrights (11 Dec 2026)

## Intent and why
A new football page, **Outrights**, at `/football/outrights/`. For every European league whose champion is decided
by a plain league table, the page rates every team from the **match prices** of its games this season (the market,
game by game), plays out the rest of the season from the **current table + remaining schedule**, and reports each
team's chance of **winning the league**. That chance is compared with the bookmakers' **league-winner outright
prices**, to find where the outright market disagrees with the match market.

## Decided by the user (11 Dec 2026)
- Purpose: compare the model's winner chances with the bookmakers' outright prices.
- Leagues: European, top divisions and second divisions, classic format, no play-offs deciding the title.
- Market: **main outright only (league winner)**. No Top 4, relegation, promotion.
- Simulation starts from the current table and the remaining schedule; reruns after every completed round.
- Approach 1, the goals model (below).

## Goals, non-goals, anti-goals
- **Goals:** per league, per round: model winner chance, fair price, market (average) price, best price, edge at
  both; a live log of outright prices at opening and closing of each round, judged at season end.
- **Non-goals (v1):** other outright markets; leagues with a split, championship round or title play-off; pick rules
  (the owner sets them later); a backtest against past outright prices (the feed shows only current prices).
- **Anti-goals:** any bookmaker or data-source name on the page or in public data files; a logged price that later
  changes; a second "side" number for a team's chance (one model chance everywhere); times other than Greek time;
  units; half-season splits.

## Constraints (house rules that apply)
- Odds feed = the same feed as football-lines / women-football (`fsfb.py`), UK pricing (`geoIpCode=GB`). Never named.
- Winner outright prices: `https://global.ds.lsapp.eu/odds/pq_graphql?_hash=lwo&tournamentId=<id>&projectId=2&geoIpCode=GB&geoIpSubdivisionCode=GBENG&page=<n>`
  returns `getLeagueWinnerOdds { odds[{bookmakerId, participantId, value, isActive}], participants[{id,name}], hasNextPage }`;
  page until `hasNextPage` is false (checked 11 Dec 2026 on the Championship: all 24 teams, several UK books).
  Only active prices count; a team needs 2+ books for a market price.
- Every backtest/edge shown at opening and at closing (two pills); won green, lost red; no 1xBet prices (drop
  that book id if it appears); no dates in page text; tables fit ~1200px with no sideways scroll; How it works
  updated in the same push as any rule change; one PR per request, opened from a fresh worktree of origin/main.

## Approaches considered
1. **Goals model from match prices (chosen).** Each played game's closing 1X2 + Over/Under 2.5 prices → the
   market's expected goals for each side → per-team attack and defence ratings + home advantage → 10,000 Poisson
   simulations of the remaining fixtures with full final tables (points, goal difference, goals), so ties are split
   the way the league splits them. Needs O/U prices too (the feed has them for nearly every priced league).
2. **One strength number per team** from 1X2 only, each remaining game drawn as W/D/L. Simpler, but no goal
   difference, so ties on points are coin flips: worst exactly in tight title races. Rejected for that reason.

## The design
**League list.** European top and second divisions where the champion is decided by the regular table on a fixed
round-robin schedule (double, triple or quadruple round-robin all count). Promotion/relegation play-offs after the
table do not exclude a league; a split, championship round or title play-off does (e.g. Greece, Scotland, Belgium,
Denmark, Austria, Switzerland are out). A league is shown only if the feed has winner prices for it from 2+ books.
Calendar-year leagues (Nordics, Ireland, Baltics...) appear while their season runs.

**Ratings, per league, rebuilt after each completed round.**
- Inputs: every played game this season with both closing 1X2 and closing O/U 2.5 (2+ books averaged, margin
  removed proportionally). Fallback to opening prices when closing is missing; skip games with neither market.
- Per game: solve for the home and away Poisson means whose 1X2 and O/U 2.5 probabilities best match the market's.
- Fit per team attack and defence plus one home advantage per league to the log of those means (weighted least
  squares, recent games weighted more). Opponent strength is in the fit by construction.
- Shown once every team has 5+ played games with prices.

**Simulation.** Start from the official current table (points as published, so deductions carry through).
Remaining fixtures = every scheduled league game not yet played, postponed games included. 10,000 runs, Poisson goals
from the ratings. Final table ordered by the league's own tie-break rules (points, then goal difference / goals /
head-to-head as that league uses). Output per team: winner chance; also mean final points and position (for display).

**Rating uncertainty (my call).** Each simulation run first draws the ratings from their fit uncertainty, then plays
the games. Fixed ratings would make leaders look surer than they are and show them as value against an outright
market that prices that uncertainty in. Its size comes from the rating fit's own standard errors (no tuning).

**Live only (user, 11 Dec 2026: "I want to run this live, not a back test").** No replay of past seasons, no backtest
tab, no settings tuned on history. Recency weighting is a fixed half-life of 8 games (my call, stated on How it works).

**Between rounds (my call).** The model and the table it was built from stay as of the last completed round, and the
page says "after round N". Every run reads the latest outright prices and shows edge against them; the logged
opening and closing readings are separate and never change.

**Round completed.** A round is complete when every game in it is played or has been moved to a later date
(postponed). The run then rebuilds ratings, simulation and the opening outright reading for that league.

**Outright price log.** For each league and each completed round:
- **Opening** = the first winner-price reading after the round completes (2+ books per team), never overwritten.
- **Closing** = the last reading before the first kick-off of the next round.
- Stored per team: model chance, market price (average of books), best price, both at opening and at closing.
- At season end each logged row settles (champion = won). The Live test tab shows, per league and overall, the
  model-v-market comparison: log loss of the model's winner chances v the outright prices' margin-free chances, at
  opening and at closing, over every logged round. No picks and no ROI until the owner sets a pick rule (my call
  from "run this live"); a rule added later is scored on the logged rows at opening and closing.

**Page.** Tabs: **Projections** (league selector; table: position, team, played, points, GD, model win chance,
fair price, market price, best price, edge v market, edge v best; teams with under 0.1% grouped or hidden), **Live
test** (logged rounds, settled at season end), **How it works**. Football menu entry; landing-page wording through
`scripts/sports_copy.py`. No homepage card until the owner sets a pick rule.

**Where it runs.** New folder **`outrights/`** in the private nikolitso/BettingSignal repo (copy of `fsfb.py`,
`outrights.py`, `data/`), and a site workflow `.github/workflows/outrights.yml` every 3 hours using the shared
`.github/actions/pipeline` action with the existing `SITES_TOKEN`, exactly as `women-football.yml` does; it publishes
`football/outrights/data.js`. No new repo or secret. A cron-job.org timer can be added later by the user (GitHub skips scheduled slots).

## Left to the builder
- The exact league list (from the feed's European leagues, checked against the format rule above) and each league's
  tie-break order.
- Any shrink for the rating fit; check that the fitted ratings reproduce the
  played games' market 1X2 chances closely (report the gap).
- Whether a draw adjustment on top of Poisson is needed (check simulated v market draw rate on played games).
- Mapping feed team ids between results, standings and outright participants.
- Handling of a team that leaves mid-season (excluded/expunged results) as the league's own table does.
