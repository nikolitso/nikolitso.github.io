# Cards and Referees: Phase 3, Step 8, Cards Above Expected (29 Nov 2026)

`scripts/uefa_cax.py`, results in `_uefa/cax.json`, which holds each game's expected cards and the referee CAx table.

## Design (fixed before the run)

Expected card units per game come from a Poisson regression **without the referee**:
- it is refitted at the start of each month on games played strictly before that month (asserted in the code);
- no game's own result, fouls or cards enters its estimate;
- the feature blocks are added one at a time:

| Model | Adds |
|---|---|
| A | Competition (qualifying of each competition apart) and competition-season, the latter pulled toward the competition |
| B | Stage group (league phase matchdays 1–6 and 7–8, knockouts, final, each qualifying round) |
| C | Market: the favourite's fair win chance (linear and squared) and the draw chance |
| D | Tie state: first leg; second leg level, ±1, ±2, or settled (3+) |
| E | The two clubs: each game's club factor from earlier games only |

The rule for keeping a block:
- the block must beat the model before it on the mean log score of the tuning window (1,168 games, Jan 2025 to Jun 2026) by more than 2 paired standard errors;
- the L2 penalty is chosen per model on the tuning window, from 0.03 to 3; the chosen values (0.1–0.3) lie inside that grid;
- the chosen model is reported on 2026–27 (680 games). This season has been seen in earlier work, so it is not a clean test.

## Results

| Model | Tune log score gain v A (se) | Report gain v A (se) | Report RMSE | Report bias |
|---|---|---|---|---|
| A competition-season | – | – | 2.195 | +0.22 |
| B + stage | −0.0023 (0.0036) | −0.0007 (0.0041) | 2.196 | +0.32 |
| C + market | +0.0124 (0.0060) | +0.0163 (0.0090) | 2.165 | +0.29 |
| **D + tie state (chosen)** | **+0.0189 (0.0063)** | **+0.0267 (0.0095)** | **2.142** | **+0.29** |
| E + clubs | +0.0227 (0.0074) | +0.0309 (0.0106) | 2.134 | +0.24 |

How the rule played out:
- **B (stage) was dropped.** It hurts both windows, because once the competition is known the stage adds nothing.
- **C (market) and D (tie state) were kept:** C beat A at 2.1 se, and D beat C at 2.3 se.
- **E (clubs) was dropped:** it beat D by only 1.5 se on the tuning window. It is better again on the report window, so it should be rechecked with more data.

Other checks:
- **Distribution:** a negative-binomial yellow count does not help (size about 1,000, meaning no extra spread beyond Poisson).
- **Calibration:** P(over 4.5) on the report window is close but a little high in every bucket (predicted 0.46 against 0.44 observed, 0.54 against 0.49).

By group, on the report window (model D against model A):
- **Competition:** better in the three qualifying categories, the Champions League and the Europa League. Worse in the Conference League (72 games, log score −0.034).
- **Match balance:** the biggest gain is for heavy favourites (log score +0.145, RMSE 2.51 down to 2.25).

**Bias.** Every model predicts too many cards: +0.22 to +0.32 on 2026–27, and +0.4 in the qualifying rounds. Card counts have fallen each season (Champions League 3.93, 3.69, 3.66), so the competition-season term inherits a level that is too high until a new season's games arrive. A trend or recency term is the obvious next step. It would also be needed before any of this is used for prices.

## Referee CAx

CAx = mean(actual − expected) over the referee's games, using model D, with a Student-t 90% interval.
- **92 referees have 10+ games, and 24 of them have an interval that excludes 0.**
- **Split-half persistence** (alternate games in date order):

  | Games | Referees | r [90% CI] |
  |---|---|---|
  | 10+ | 92 | 0.41 [0.27, 0.54] |
  | 16+ | 51 | 0.47 [0.26, 0.63] |
  | 20+ | 29 | 0.38 [0.11, 0.62] |

  This is the same as the plain competition-season gap (0.41 / 0.46 / 0.32 in Phase 2).
- **CAx against the competition-season gap**, the basis of the Referee Card Index: r = 0.98 [0.98, 0.99] over the 92 referees. Allowing for the market, the tie state and the clubs hardly changes any referee's standing. Each referee's games are a mix of balanced and one-sided ties, and of first and second legs, so the context averages out over 10 or more games.

## Conclusion and decision for the user

- At game level, the context model is a real improvement. Market chances and tie state together beat the competition-season average on both windows, so it is the basis for Layer 3 and the private forecasts. Its level bias must be fixed first.
- At referee level, CAx adds nothing over the Referee Card Index already on the profiles (r 0.98). Publishing it would be a second number saying the same thing.
- **Decision D10 (user, 29 Nov 2026): CAx is not published** (roadmap Step 8: "defer publication rather than introducing a misleading metric"). Keep it in `_uefa/cax.json` and revisit when club effects (model E) or a trend term change the picture.
