# Cards and Referees — card counts checked against a second source (29 Nov 2026)

Every game's cards were read from a second, independent match-data source and compared with the site's settled counts. Cards count yellow 1 and red 2; a second yellow counts as its red; 90 minutes and stoppage time only; players on the pitch only; nothing after the final whistle. The source and the checking scripts are kept outside this public repo.

## First comparison (before the fixes)

- **Pairing:** 2,567 of 2,578 settled games were paired by competition, season and team names. Eleven were not, because their club names are written too differently in the two sources.
- **Team totals:** the settled total for a side agreed for 98.5% of team-sides (5,057 of 5,134).
- **Card by card, normal time:**

  | | Second source counts it | Second source doesn't count it | Card missing in the second source |
  |---|---|---|---|
  | We count it | 10,801 | 70 | 26 |
  | We don't count it | 27 | 452 | 59 |

  - Both sources excluded 452 cards, mostly to coaches and staff.
  - Most of the 59 cards we exclude that the second source lacks are staff cards.

## Two errors found in the site's settlement, and fixed

1. **Cards after the final whistle were being counted.** The rule leaves them out, but the data did not record when the second half ended.
   - The collector now saves each period's start and end. A second-half card timed after the end of period 2 is left out.
   - All three seasons were collected again to get these times: 63 cards are now excluded.
   - Example: Bayern München – Paris Saint-Germain, 6 May 2026. The second half ended at 20:59:08 and J. Kimmich was booked at 20:59:09.
2. **A substitute booked on the bench who then came on was left out.** By the rule, only substitutes "who play no subsequent part" are excluded, so these cards now count.
   - Example: Paris Saint-Germain – Monaco, 25 Feb 2026. S. Nibombé was booked 20 seconds before coming on.

**Effect:** the settled total over 2,578 games goes from 11,463 to 11,415 cards.

## What remains: genuine disagreements between the sources

After the fixes, the settled total differs for 75 of 5,134 team-sides (1.5%), in 74 games. 45 of the 75 are qualifying games, where the data is thinner. The causes:

- **Who was on the pitch** when a card was shown: a substitute or a player already substituted off.
- **A card present in one source only.**
- **Cards within seconds of the final whistle.**
  - Of the 59 second-half cards the site's data times after the whistle, the second source also leaves out 37 and counts 22. Most come within 15 seconds of the whistle.
  - The site keeps its rule: the card's own timestamp against the referee's final whistle, both from the same feed.

The site's data is kept as the reference. This check is a quality measure, not a correction source.
